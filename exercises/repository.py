from datetime import UTC, datetime

from sqlalchemy import func, select
from sqlalchemy.orm import selectinload

from ai.grader import GradeResult
from database.models import ExerciseAnswer, ExerciseSession, LessonItem
from exercises.selection import ItemProgress, summarize_history


def create_exercise_session(
    session,
    lesson_id: int,
    exercise_type: str,
) -> ExerciseSession:
    """
    Start a new exercise session (one practice run through a
    lesson's vocabulary or sentences, Spanish -> English).
    """

    exercise_session = ExerciseSession(
        lesson_id=lesson_id,
        exercise_type=exercise_type,
        direction="es_to_en",
        created_at=datetime.now(UTC),
    )

    session.add(exercise_session)
    session.flush()

    return exercise_session


def record_exercise_answer(
    session,
    exercise_session_id: int,
    lesson_item_id: int,
    question: str,
    given_answer: str,
    expected_answers: list[str],
    result: GradeResult,
) -> ExerciseAnswer:
    """
    Persist one answer graded by ai.grader.grade_answers().
    """

    answer = ExerciseAnswer(
        session_id=exercise_session_id,
        lesson_item_id=lesson_item_id,
        question=question,
        given_answer=given_answer,
        expected_answers=expected_answers,
        status=result.status,
        score=result.score,
        matched_answer=None,
        corrected_answer=result.corrected_answer,
        feedback=result.feedback,
        graded_by="llm",
        answered_at=datetime.now(UTC),
    )

    session.add(answer)
    session.flush()

    return answer


def get_item_progress(
    session,
    lesson_id: int,
    item_type: str,
) -> dict[int, ItemProgress]:
    """
    Score, attempt count and last practice time per lesson item.
    Items never attempted are absent from the returned dict.
    """

    statement = (
        select(
            ExerciseAnswer.lesson_item_id,
            ExerciseAnswer.score,
            ExerciseAnswer.answered_at,
        )
        .join(
            LessonItem,
            LessonItem.id == ExerciseAnswer.lesson_item_id,
        )
        .where(
            LessonItem.lesson_id == lesson_id,
            LessonItem.item_type == item_type,
        )
    )

    return summarize_history(session.execute(statement).all())


def get_item_scores(
    session,
    lesson_id: int,
    item_type: str,
) -> dict[int, float]:
    """
    Score per lesson item: weighted average of its last attempts
    (exercises.selection.weighted_score). Items never attempted are
    absent from the returned dict.
    """

    return {
        item_id: progress.score
        for item_id, progress in get_item_progress(
            session, lesson_id, item_type
        ).items()
    }


def get_lesson_average_scores(
    session,
    lesson_ids: list[int],
) -> dict[int, dict[str, float | None]]:
    """
    Average score per lesson, kept separate per exercise type.

    Returns a dict keyed by lesson id, each value a dict with
    "vocabulary" and "sentence" keys (None if there are no
    attempts of that type yet for that lesson).
    """

    result = {
        lesson_id: {"vocabulary": None, "sentence": None}
        for lesson_id in lesson_ids
    }

    if not lesson_ids:
        return result

    statement = (
        select(
            ExerciseSession.lesson_id,
            ExerciseSession.exercise_type,
            func.avg(ExerciseAnswer.score),
        )
        .join(
            ExerciseAnswer,
            ExerciseAnswer.session_id == ExerciseSession.id,
        )
        .where(ExerciseSession.lesson_id.in_(lesson_ids))
        .group_by(
            ExerciseSession.lesson_id,
            ExerciseSession.exercise_type,
        )
    )

    for lesson_id, exercise_type, avg_score in session.execute(statement).all():

        if exercise_type in result[lesson_id]:
            result[lesson_id][exercise_type] = float(avg_score)

    return result


def get_lesson_sessions(
    session,
    lesson_id: int,
) -> list[ExerciseSession]:
    """
    Past exercise sessions for a lesson, most recent first,
    with their answers eager-loaded for review.
    """

    statement = (
        select(ExerciseSession)
        .where(ExerciseSession.lesson_id == lesson_id)
        .options(selectinload(ExerciseSession.answers))
        .order_by(ExerciseSession.created_at.desc())
    )

    return list(session.scalars(statement).all())
