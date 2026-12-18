"""Relational ORM schema for curriculum, learners, 3-tier memory, and usage logs."""

from datetime import datetime, timezone

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Integer, JSON, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


def utcnow() -> datetime:
    """Return timezone-aware UTC timestamp."""
    return datetime.now(timezone.utc)


class Learner(Base):
    """Registered learner profile with parametric L1/L2 settings."""

    __tablename__ = "learners"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    username: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    display_name: Mapped[str] = mapped_column(String(120))
    password_hash: Mapped[str] = mapped_column(String(256))
    l1_code: Mapped[str] = mapped_column(String(12), default="fa")
    l2_code: Mapped[str] = mapped_column(String(12), default="en")
    scaffolding_level: Mapped[str] = mapped_column(String(24), default="high")  # high | medium | low
    calibrated: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    progress_items: Mapped[list["LearnerLessonProgress"]] = relationship(back_populates="learner", cascade="all, delete-orphan")
    mistakes: Mapped[list["MistakeMemory"]] = relationship(back_populates="learner", cascade="all, delete-orphan")
    vocab_items: Mapped[list["VocabularyRetention"]] = relationship(back_populates="learner", cascade="all, delete-orphan")


class CurriculumBook(Base):
    """Textbook container supporting future multi-book expansion."""

    __tablename__ = "curriculum_books"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    slug: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    title: Mapped[str] = mapped_column(String(200))
    l1_code: Mapped[str] = mapped_column(String(12), default="fa")
    l2_code: Mapped[str] = mapped_column(String(12), default="en")
    cefr_level: Mapped[str] = mapped_column(String(16), default="A1")

    units: Mapped[list["CurriculumUnit"]] = relationship(back_populates="book", cascade="all, delete-orphan")


class CurriculumUnit(Base):
    """Unit inside a curriculum textbook."""

    __tablename__ = "curriculum_units"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    book_id: Mapped[int] = mapped_column(ForeignKey("curriculum_books.id", ondelete="CASCADE"))
    unit_number: Mapped[int] = mapped_column(Integer)
    title: Mapped[str] = mapped_column(String(200))
    objectives: Mapped[list[str]] = mapped_column(JSON, default=list)

    book: Mapped["CurriculumBook"] = relationship(back_populates="units")
    lessons: Mapped[list["CurriculumLesson"]] = relationship(back_populates="unit", cascade="all, delete-orphan")


class CurriculumLesson(Base):
    """Canonical lesson node containing verified Lesson Slice and Cold-Recall checks."""

    __tablename__ = "curriculum_lessons"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    unit_id: Mapped[int] = mapped_column(ForeignKey("curriculum_units.id", ondelete="CASCADE"))
    lesson_code: Mapped[str] = mapped_column(String(32), unique=True, index=True)
    order_index: Mapped[int] = mapped_column(Integer, index=True)
    title: Mapped[str] = mapped_column(String(200))
    objective: Mapped[str] = mapped_column(String(300))
    prerequisite_lesson_id: Mapped[int | None] = mapped_column(ForeignKey("curriculum_lessons.id"), nullable=True)
    lesson_slice: Mapped[dict] = mapped_column(JSON, default=dict)
    cold_recall_items: Mapped[list[dict]] = mapped_column(JSON, default=list)

    unit: Mapped["CurriculumUnit"] = relationship(back_populates="lessons")


class LearnerLessonProgress(Base):
    """Deterministic progression state per learner and lesson."""

    __tablename__ = "learner_lesson_progress"
    __table_args__ = (UniqueConstraint("learner_id", "lesson_id", name="uq_learner_lesson"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    learner_id: Mapped[int] = mapped_column(ForeignKey("learners.id", ondelete="CASCADE"), index=True)
    lesson_id: Mapped[int] = mapped_column(ForeignKey("curriculum_lessons.id", ondelete="CASCADE"), index=True)
    status: Mapped[str] = mapped_column(String(24), default="locked")  # locked | unlocked | in_progress | completed
    current_phase: Mapped[str] = mapped_column(String(24), default="teaching")  # teaching | micro_drill | cold_recall | spaced_review | free_practice
    micro_step_index: Mapped[int] = mapped_column(Integer, default=0)  # 0: Present, 1: Guided, 2: Production, 3: Check-ready
    side_track_streak: Mapped[int] = mapped_column(Integer, default=0)
    cold_recall_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)

    learner: Mapped["Learner"] = relationship(back_populates="progress_items")
    lesson: Mapped["CurriculumLesson"] = relationship()


class LearningSession(Base):
    """A single tutoring session tied to a lesson and pedagogical mode."""

    __tablename__ = "learning_sessions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    learner_id: Mapped[int] = mapped_column(ForeignKey("learners.id", ondelete="CASCADE"), index=True)
    lesson_id: Mapped[int] = mapped_column(ForeignKey("curriculum_lessons.id", ondelete="CASCADE"), index=True)
    mode: Mapped[str] = mapped_column(String(24), default="teaching")
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    summary_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    turns_count: Mapped[int] = mapped_column(Integer, default=0)

    turns: Mapped[list["SessionTurn"]] = relationship(back_populates="session", cascade="all, delete-orphan")


class SessionTurn(Base):
    """Individual learner or tutor turn; stores transcripts only (ephemeral audio)."""

    __tablename__ = "session_turns"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    session_id: Mapped[int] = mapped_column(ForeignKey("learning_sessions.id", ondelete="CASCADE"), index=True)
    role: Mapped[str] = mapped_column(String(16))  # learner | tutor
    input_mode: Mapped[str] = mapped_column(String(16), default="text")  # text | audio
    transcript_text: Mapped[str] = mapped_column(Text)
    speech_segments: Mapped[list[dict] | None] = mapped_column(JSON, nullable=True)
    turn_evidence: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    latency_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    prompt_tokens: Mapped[int | None] = mapped_column(Integer, nullable=True)
    output_tokens: Mapped[int | None] = mapped_column(Integer, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    session: Mapped["LearningSession"] = relationship(back_populates="turns")


class MistakeMemory(Base):
    """Structured recurring error record driving Micro-Drills and Spaced Reviews."""

    __tablename__ = "mistake_memory"
    __table_args__ = (UniqueConstraint("learner_id", "pattern_key", name="uq_learner_mistake_pattern"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    learner_id: Mapped[int] = mapped_column(ForeignKey("learners.id", ondelete="CASCADE"), index=True)
    lesson_id: Mapped[int | None] = mapped_column(ForeignKey("curriculum_lessons.id"), nullable=True)
    error_category: Mapped[str] = mapped_column(String(32))  # grammar | vocabulary | sentence_structure | pronunciation
    pattern_key: Mapped[str] = mapped_column(String(96), index=True)
    example_incorrect: Mapped[str] = mapped_column(Text)
    example_correct: Mapped[str] = mapped_column(Text)
    explanation_fa: Mapped[str] = mapped_column(Text)
    occurrence_count: Mapped[int] = mapped_column(Integer, default=1)
    status: Mapped[str] = mapped_column(String(24), default="active")  # active | escalated | resolved | dismissed
    last_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    next_review_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    interval_days: Mapped[int] = mapped_column(Integer, default=1)
    ease_factor: Mapped[float] = mapped_column(Float, default=2.5)
    streak: Mapped[int] = mapped_column(Integer, default=0)

    learner: Mapped["Learner"] = relationship(back_populates="mistakes")


class VocabularyRetention(Base):
    """Spaced repetition tracking for practiced vocabulary items."""

    __tablename__ = "vocabulary_retention"
    __table_args__ = (UniqueConstraint("learner_id", "word", name="uq_learner_vocab"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    learner_id: Mapped[int] = mapped_column(ForeignKey("learners.id", ondelete="CASCADE"), index=True)
    lesson_id: Mapped[int | None] = mapped_column(ForeignKey("curriculum_lessons.id"), nullable=True)
    word: Mapped[str] = mapped_column(String(120), index=True)
    meaning_fa: Mapped[str] = mapped_column(String(200), default="")
    example_en: Mapped[str] = mapped_column(String(300), default="")
    next_review_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    interval_days: Mapped[int] = mapped_column(Integer, default=1)
    streak: Mapped[int] = mapped_column(Integer, default=0)
    last_result: Mapped[str] = mapped_column(String(24), default="practiced")

    learner: Mapped["Learner"] = relationship(back_populates="vocab_items")


class UsageLog(Base):
    """Token, audio, latency, and quota observability log without PII or keys."""

    __tablename__ = "usage_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    learner_id: Mapped[int | None] = mapped_column(Integer, nullable=True, index=True)
    session_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    provider: Mapped[str] = mapped_column(String(32))
    model: Mapped[str] = mapped_column(String(64))
    prompt_tokens: Mapped[int] = mapped_column(Integer, default=0)
    output_tokens: Mapped[int] = mapped_column(Integer, default=0)
    audio_seconds: Mapped[float] = mapped_column(Float, default=0.0)
    latency_ms: Mapped[int] = mapped_column(Integer, default=0)
    status_code: Mapped[int] = mapped_column(Integer, default=200)
    fallback_used: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
