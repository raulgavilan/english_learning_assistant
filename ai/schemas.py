from typing import Literal

from pydantic import BaseModel


class GradedAnswer(BaseModel):
    """One graded answer, as returned by the LLM."""

    index: int

    verdict: Literal["correct", "almost_correct", "incorrect"]

    # 0-100.
    score: int

    # The student's answer corrected (or the best accepted answer).
    corrected_answer: str

    # Short explanation in Spanish; empty when correct.
    explanation: str


class GradingResult(BaseModel):

    results: list[GradedAnswer]
