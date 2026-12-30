import pytest

from ai.grader import GradeRequest, GradingError, grade_answers
from ai.schemas import GradedAnswer, GradingResult


class _FakeResponses:

    def __init__(self, result=None, error=None):
        self.result = result
        self.error = error
        self.calls = []

    def parse(self, **kwargs):
        self.calls.append(kwargs)
        if self.error:
            raise self.error
        return type("Response", (), {"output_parsed": self.result})()


class FakeClient:

    def __init__(self, result=None, error=None):
        self.responses = _FakeResponses(result, error)

    def with_options(self, **kwargs):
        return self


def _request(answer):
    return GradeRequest(
        item_type="SENTENCE",
        prompt="Tengo muchos amigos.",
        accepted_answers=["I have many friends."],
        answer=answer,
    )


def test_maps_results_in_request_order_and_grades_empty_locally():
    client = FakeClient(GradingResult(results=[
        GradedAnswer(index=2, verdict="correct", score=100,
                     corrected_answer="I have a lot of friends.", explanation=""),
        GradedAnswer(index=0, verdict="incorrect", score=20,
                     corrected_answer="I have many friends.",
                     explanation="'Friends' es contable: se usa 'many'."),
    ]))

    grades = grade_answers(None, [
        _request("I have much friends"),
        _request("   "),
        _request("I have a lot of friends."),
    ], client=client)

    assert [g.status for g in grades] == ["incorrect", "incorrect", "correct"]
    assert [g.score for g in grades] == [0.2, 0.0, 1.0]
    assert grades[0].feedback.startswith("'Friends'")
    assert grades[2].feedback is None

    # Only the two non-empty answers are sent, in one call.
    assert len(client.responses.calls) == 1
    prompt = client.responses.calls[0]["input"][1]["content"]
    assert "I have much friends" in prompt
    assert '"index": 1' not in prompt


def test_missing_index_fails_the_batch():
    client = FakeClient(GradingResult(results=[]))

    with pytest.raises(GradingError):
        grade_answers(None, [_request("I have many friends.")], client=client)


def test_api_error_becomes_grading_error():
    client = FakeClient(error=TimeoutError("timed out"))

    with pytest.raises(GradingError):
        grade_answers(None, [_request("I have many friends.")], client=client)


def test_all_empty_answers_need_no_call():
    client = FakeClient(error=AssertionError("should not be called"))

    grades = grade_answers(None, [_request("")], client=client)

    assert grades[0].status == "incorrect"
