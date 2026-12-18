"""Pydantic v2 contracts for AI structured outputs and REST API endpoints."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field


# --- AI & Voice Contracts (ADR-001, ADR-004) ---

class SpeechSegment(BaseModel):
    """Language-tagged TTS segment for sequential bilingual Expo Speech playback."""

    lang: Literal["fa", "en"]
    text: str
    audio_url: str | None = None


class DetectedError(BaseModel):
    """Single target or interference error identified in a learner turn."""

    category: Literal["grammar", "vocabulary", "sentence_structure", "pronunciation"]
    pattern_key: str = Field(description="Stable slug, e.g. 'missing_to_be_am_is_are'")
    incorrect_span: str
    correct_form: str
    explanation_fa: str
    is_current_objective: bool = True


class StructuredTurnEvidence(BaseModel):
    """Typed pedagogical evidence emitted by the Tutor Agent for deterministic rules."""

    transcript: str
    audio_quality: Literal["clear", "noisy", "unintelligible", "text"] = "text"
    is_correct: bool | None = None
    objective_step_completed: bool = False
    pronunciation_note_fa: str | None = None
    detected_errors: list[DetectedError] = Field(default_factory=list)
    vocab_practiced: list[str] = Field(default_factory=list)
    off_topic_turn: bool = False


class TutorModelResponse(BaseModel):
    """Complete structured output contract enforced on LLM responses."""

    reply_text: str
    speech_segments: list[SpeechSegment] = Field(default_factory=list)
    evidence: StructuredTurnEvidence


class SessionSummaryOutput(BaseModel):
    """Cold-path episodic summary schema."""

    summary_text: str
    key_takeaways: list[str] = Field(default_factory=list)


# --- Auth & Learner Schemas ---

class RegisterRequest(BaseModel):
    username: str = Field(min_length=3, max_length=64)
    display_name: str = Field(min_length=1, max_length=120)
    password: str = Field(min_length=6, max_length=128)
    l1_code: str = "fa"
    l2_code: str = "en"


class LoginRequest(BaseModel):
    username: str
    password: str


class LearnerOut(BaseModel):
    id: int
    username: str
    display_name: str
    l1_code: str
    l2_code: str
    scaffolding_level: str
    calibrated: bool


class AuthResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    learner: LearnerOut


# --- Calibration & Curriculum Schemas ---

class CalibrationAnswer(BaseModel):
    question_id: str
    answer: str


class CalibrationSubmitRequest(BaseModel):
    familiarity_self_rating: Literal["absolute_beginner", "knows_basics", "reviewed_unit1"]
    answers: list[CalibrationAnswer] = Field(default_factory=list)


class CalibrationResult(BaseModel):
    recommended_lesson_code: str
    scaffolding_level: Literal["high", "medium", "low"]
    score: float
    explanation_fa: str


class LessonSummaryOut(BaseModel):
    id: int
    lesson_code: str
    order_index: int
    title: str
    objective: str
    status: str
    current_phase: str
    micro_step_index: int
    cold_recall_score: float | None
    lesson_slice: dict


class UnitOut(BaseModel):
    id: int
    unit_number: int
    title: str
    objectives: list[str]
    lessons: list[LessonSummaryOut]


class CurriculumOverviewOut(BaseModel):
    book_slug: str
    book_title: str
    cefr_level: str
    units: list[UnitOut]
    due_reviews_count: int
    active_mistakes_count: int


# --- Session & Turn Schemas ---

class CreateSessionRequest(BaseModel):
    lesson_code: str
    mode: Literal["teaching", "free_practice", "spaced_review"] = "teaching"


class SessionTurnOut(BaseModel):
    id: int
    role: str
    input_mode: str
    transcript_text: str
    speech_segments: list[SpeechSegment] | None = None
    turn_evidence: StructuredTurnEvidence | None = None
    created_at: datetime


class SessionOut(BaseModel):
    id: int
    lesson_code: str
    lesson_title: str
    mode: str
    current_phase: str
    micro_step_index: int
    lesson_status: str
    turns: list[SessionTurnOut] = Field(default_factory=list)


class TurnResponseOut(BaseModel):
    session_id: int
    learner_transcript: str
    audio_quality: str
    tutor_reply: str
    speech_segments: list[SpeechSegment]
    evidence: StructuredTurnEvidence
    current_phase: str
    micro_step_index: int
    lesson_status: str
    escalated_mistake: str | None = None
    ready_for_cold_recall: bool = False
    model_used: str
    latency_ms: int


# --- Cold-Recall Check & Assessments ---

class ColdRecallItemOut(BaseModel):
    id: str
    prompt_fa: str
    prompt_en: str | None = None
    item_type: str
    hint_words: list[str] = Field(default_factory=list)


class AssessmentStartOut(BaseModel):
    lesson_code: str
    lesson_title: str
    items: list[ColdRecallItemOut]


class AssessmentAnswerIn(BaseModel):
    item_id: str
    answer: str


class AssessmentSubmitRequest(BaseModel):
    answers: list[AssessmentAnswerIn]


class AssessmentItemFeedback(BaseModel):
    item_id: str
    is_correct: bool
    user_answer: str
    expected_example: str
    feedback_fa: str


class AssessmentResultOut(BaseModel):
    lesson_code: str
    score: float
    passed: bool
    unlocked_next_lesson_code: str | None = None
    feedback_summary_fa: str
    item_results: list[AssessmentItemFeedback]


# --- Memory & Usage Schemas ---

class MistakeOut(BaseModel):
    id: int
    error_category: str
    pattern_key: str
    example_incorrect: str
    example_correct: str
    explanation_fa: str
    occurrence_count: int
    status: str
    interval_days: int
    next_review_at: datetime


class MistakeUpdateRequest(BaseModel):
    status: Literal["active", "resolved", "dismissed"]


class VocabOut(BaseModel):
    id: int
    word: str
    meaning_fa: str
    example_en: str
    interval_days: int
    streak: int
    next_review_at: datetime


class UsageStatsOut(BaseModel):
    total_requests: int
    total_prompt_tokens: int
    total_output_tokens: int
    avg_latency_ms: float
    rate_limited_count: int
    fallback_count: int
