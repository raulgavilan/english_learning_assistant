from datetime import datetime

from sqlalchemy import (
    BigInteger,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase
from sqlalchemy.orm import Mapped
from sqlalchemy.orm import mapped_column
from sqlalchemy.orm import relationship


class Base(DeclarativeBase):
    pass


class Lesson(Base):

    __tablename__ = "lessons"

    id: Mapped[int] = mapped_column(
        BigInteger,
        primary_key=True,
    )

    title: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
    )

    original_text: Mapped[str] = mapped_column(
        Text,
        nullable=False,
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
    )

    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
    )

    exercises_per_session: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        server_default="5",
    )

    # [CONSTRAINTS] section of the lesson file, given to the grader.
    constraints: Mapped[str | None] = mapped_column(
        Text
    )

    items = relationship(
        "LessonItem",
        back_populates="lesson",
        cascade="all, delete-orphan",
    )

    sessions = relationship(
        "ExerciseSession",
        back_populates="lesson",
        cascade="all, delete-orphan",
    )

    note = relationship(
        "LessonNote",
        back_populates="lesson",
        cascade="all, delete-orphan",
        uselist=False,
    )


class LessonNote(Base):

    __tablename__ = "lesson_notes"

    id: Mapped[int] = mapped_column(
        BigInteger,
        primary_key=True,
    )

    lesson_id: Mapped[int] = mapped_column(
        ForeignKey("lessons.id", ondelete="CASCADE"),
        nullable=False,
        unique=True,
    )

    content: Mapped[str] = mapped_column(
        Text,
        nullable=False,
        default="",
    )

    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
    )

    lesson = relationship(
        "Lesson",
        back_populates="note",
    )


class LessonItem(Base):

    __tablename__ = "lesson_items"

    id: Mapped[int] = mapped_column(
        BigInteger,
        primary_key=True,
    )

    lesson_id: Mapped[int] = mapped_column(
        ForeignKey("lessons.id", ondelete="CASCADE"),
        nullable=False,
    )

    item_type: Mapped[str] = mapped_column(
        String(30),
        nullable=False,
    )

    # Spanish prompt shown to the student.
    source_text: Mapped[str] = mapped_column(
        Text,
        nullable=False,
    )

    # Primary English answer (first of accepted_answers).
    target_text: Mapped[str | None] = mapped_column(
        Text
    )

    # Every accepted English answer, primary first. JSONB changes
    # are only detected on reassignment, never on in-place mutation.
    accepted_answers: Mapped[list] = mapped_column(
        JSONB,
        nullable=False,
        default=list,
        server_default="[]",
    )

    item_order: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
    )

    item_metadata: Mapped[dict] = mapped_column(
        "metadata",
        JSONB,
        default=dict,
        nullable=False,
    )

    lesson = relationship(
        "Lesson",
        back_populates="items",
    )



class ExerciseSession(Base):

    __tablename__ = "exercise_sessions"

    id: Mapped[int] = mapped_column(
        BigInteger,
        primary_key=True,
    )

    lesson_id: Mapped[int] = mapped_column(
        ForeignKey(
            "lessons.id",
            ondelete="CASCADE",
        ),
        nullable=False,
    )

    exercise_type: Mapped[str] = mapped_column(
        String(30),
        nullable=False,
    )

    direction: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
    )

    lesson = relationship(
        "Lesson",
        back_populates="sessions",
    )

    answers = relationship(
        "ExerciseAnswer",
        back_populates="session",
        cascade="all, delete-orphan",
        order_by="ExerciseAnswer.answered_at",
    )


class ExerciseAnswer(Base):

    __tablename__ = "exercise_answers"

    id: Mapped[int] = mapped_column(
        BigInteger,
        primary_key=True,
    )

    session_id: Mapped[int] = mapped_column(
        ForeignKey(
            "exercise_sessions.id",
            ondelete="CASCADE",
        ),
        nullable=False,
    )

    lesson_item_id: Mapped[int] = mapped_column(
        ForeignKey(
            "lesson_items.id",
            ondelete="CASCADE",
        ),
        nullable=False,
    )

    question: Mapped[str] = mapped_column(
        Text,
        nullable=False,
    )

    given_answer: Mapped[str] = mapped_column(
        Text,
        nullable=False,
    )

    expected_answers: Mapped[list] = mapped_column(
        JSONB,
        nullable=False,
        default=list,
    )

    status: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
    )

    score: Mapped[float] = mapped_column(
        Float,
        nullable=False,
    )

    matched_answer: Mapped[str | None] = mapped_column(
        Text
    )

    feedback: Mapped[str | None] = mapped_column(
        Text
    )

    corrected_answer: Mapped[str | None] = mapped_column(
        Text
    )

    # "llm" for new answers; "fuzzy" for history graded before LLM grading.
    graded_by: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        server_default="llm",
    )

    answered_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
    )

    session = relationship(
        "ExerciseSession",
        back_populates="answers",
    )
