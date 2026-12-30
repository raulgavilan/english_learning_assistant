from datetime import UTC, datetime

from sqlalchemy import select

from database.models import (
    Lesson,
    LessonItem,
    LessonNote,
)
from lessons.service import GeneratedLesson


def save_lesson(session, generated_lesson: GeneratedLesson) -> Lesson:

    now = datetime.now(UTC)

    lesson = Lesson(
        title=generated_lesson.title,
        original_text=generated_lesson.original_text,
        constraints=generated_lesson.constraints,

        created_at=now,
        updated_at=now,
    )

    session.add(lesson)

    # We need the generated database ID.
    session.flush()

    for generated_item in generated_lesson.items:

        session.add(LessonItem(
            lesson_id=lesson.id,

            item_type=generated_item.item_type,

            source_text=generated_item.source_text,
            target_text=generated_item.accepted_answers[0],
            accepted_answers=generated_item.accepted_answers,

            item_order=generated_item.item_order,

            item_metadata={},
        ))

    session.flush()

    return lesson


def get_all_lessons(session) -> list[Lesson]:
    """
    Return all saved lessons ordered from newest to oldest.
    """

    statement = (
        select(Lesson)
        .order_by(Lesson.created_at.desc())
    )

    return list(
        session.scalars(statement).all()
    )


def delete_lesson(session, lesson_id: int) -> bool:
    """
    Delete a lesson and everything under it (items, exercise
    history, notes) via cascade. Returns False if the lesson
    doesn't exist.
    """

    lesson = session.get(Lesson, lesson_id)

    if lesson is None:
        return False

    session.delete(lesson)

    return True


def get_lesson_exercise_items(
    session,
    lesson_id: int,
    item_type: str,
) -> list[LessonItem]:
    """
    Spanish -> English items of one type for a lesson, in lesson order.
    """

    statement = (
        select(LessonItem)
        .where(
            LessonItem.lesson_id == lesson_id,
            LessonItem.item_type == item_type,
        )
        .order_by(LessonItem.item_order)
    )

    return list(
        session.scalars(statement).all()
    )


def add_accepted_answer(session, lesson_item_id: int, answer: str) -> bool:
    """
    Append an English answer to an item's accepted answers if it isn't
    already there (case- and space-insensitive). Returns True if added.
    """

    item = session.get(LessonItem, lesson_item_id)

    answer = answer.strip()

    if item is None or not answer:
        return False

    existing = {a.strip().lower() for a in item.accepted_answers}

    if answer.lower() in existing:
        return False

    # Reassign: in-place mutation of a JSONB list isn't tracked.
    item.accepted_answers = [*item.accepted_answers, answer]

    session.flush()

    return True


def get_lesson_note(session, lesson_id: int) -> str:
    """
    Return the student's notes for a lesson, or an empty string
    if none have been saved yet.
    """

    note = session.scalar(
        select(LessonNote).where(LessonNote.lesson_id == lesson_id)
    )

    return note.content if note else ""


def save_lesson_note(session, lesson_id: int, content: str) -> None:
    """
    Create or update the single notes row for a lesson. The caller
    is responsible for committing.
    """

    note = session.scalar(
        select(LessonNote).where(LessonNote.lesson_id == lesson_id)
    )

    if note is None:
        note = LessonNote(lesson_id=lesson_id)
        session.add(note)

    note.content = content
    note.updated_at = datetime.now(UTC)

    session.flush()
