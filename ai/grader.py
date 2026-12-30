import json
from dataclasses import dataclass

from ai.schemas import GradingResult
from config import OPENAI_MODEL

SYSTEM_PROMPT = """
You are an English teacher grading a Spanish-speaking student.

The student translates Spanish prompts (vocabulary or sentences) into
English. For each answer, decide whether it is a correct English
translation of the Spanish prompt.

Rules:
- Judge meaning and grammar. The accepted answers are a reference, not
  an exhaustive list: any natural, correct translation with the same
  meaning is correct. Never mark an answer wrong only because it isn't
  in the accepted list. American/British spellings and common spelling
  variants (color/colour, pinky/pinkie) are correct.
- Lesson constraints, when given, are mandatory. An answer that is
  correct English but breaks a constraint (for example, it uses "a lot
  of" when the lesson requires "much/many") is "incorrect", and the
  explanation must say which constraint it breaks.
- Ignore capitalization, final punctuation, and curly vs straight
  apostrophes. A contraction and its full form are equal.
- verdict "correct": fully correct. "almost_correct": right meaning with
  one minor slip (a typo, a missing or wrong article, a small spelling
  error). "incorrect": wrong meaning, wrong word, or a grammar error.
- score: 0-100. correct = 90-100, almost_correct = 60-89, incorrect = 0-59.
- corrected_answer: the student's answer with its mistakes fixed, or the
  closest accepted answer if the answer is unusable. If correct, repeat it.
- explanation: in Spanish, at most 30 words, saying what was wrong and
  why. It is required for "almost_correct" and "incorrect"; use an empty
  string only when the verdict is "correct".

Return one result for every index you receive.
"""


@dataclass
class GradeRequest:

    item_type: str

    # Spanish prompt.
    prompt: str

    accepted_answers: list[str]

    answer: str


@dataclass
class GradeResult:

    status: str

    # 0.0-1.0, as stored in exercise_answers.score.
    score: float

    corrected_answer: str | None

    feedback: str | None


class GradingError(Exception):
    """The LLM could not grade the batch; nothing should be recorded."""


def _empty_answer_result(request: GradeRequest) -> GradeResult:

    return GradeResult(
        status="incorrect",
        score=0.0,
        corrected_answer=(request.accepted_answers or [None])[0],
        feedback="Sin respuesta.",
    )


def grade_answers(
    constraints: str | None,
    requests: list[GradeRequest],
    client=None,
    timeout: float = 30.0,
) -> list[GradeResult]:
    """
    Grade a batch of answers with one LLM call. Results are returned in
    the same order as the requests. Empty answers are graded locally.

    Raises GradingError if the call fails or returns an incomplete batch.
    """

    if client is None:
        from ai.client import client

    to_grade = {
        index: request
        for index, request in enumerate(requests)
        if request.answer.strip()
    }

    graded: dict[int, GradeResult] = {}

    if to_grade:

        payload = [
            {
                "index": index,
                "type": request.item_type.lower(),
                "spanish_prompt": request.prompt,
                "accepted_answers": request.accepted_answers,
                "student_answer": request.answer.strip(),
            }
            for index, request in to_grade.items()
        ]

        user_prompt = (
            f"Lesson constraints:\n{constraints or '(none)'}\n\n"
            f"Answers to grade (JSON):\n"
            f"{json.dumps(payload, ensure_ascii=False, indent=2)}"
        )

        try:
            response = client.with_options(timeout=timeout).responses.parse(
                model=OPENAI_MODEL,
                input=[
                    {"role": "system", "content": SYSTEM_PROMPT},
                    {"role": "user", "content": user_prompt},
                ],
                text_format=GradingResult,
            )
        except Exception as exc:
            raise GradingError(f"The grading request failed: {exc}") from exc

        parsed = response.output_parsed

        if parsed is None:
            raise GradingError("The grader returned no result.")

        by_index = {result.index: result for result in parsed.results}

        missing = sorted(set(to_grade) - set(by_index))

        if missing:
            raise GradingError(f"The grader skipped answers {missing}.")

        for index in to_grade:

            result = by_index[index]

            graded[index] = GradeResult(
                status=result.verdict,
                score=max(0, min(100, result.score)) / 100,
                corrected_answer=result.corrected_answer.strip() or None,
                feedback=result.explanation.strip() or None,
            )

    return [
        graded[index] if index in graded else _empty_answer_result(request)
        for index, request in enumerate(requests)
    ]
