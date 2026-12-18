"""FastAPI application entrypoint and REST endpoints for LinguaAI MVP."""

from __future__ import annotations

from contextlib import asynccontextmanager
from typing import Annotated

from fastapi import Depends, FastAPI, File, Form, HTTPException, Request, UploadFile, status
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.config import Settings, get_settings
from app.database import Base, SessionLocal, engine, get_db
from app.models import (
    CurriculumBook,
    CurriculumLesson,
    CurriculumUnit,
    Learner,
    LearnerLessonProgress,
    LearningSession,
    MistakeMemory,
    SessionTurn,
    UsageLog,
    VocabularyRetention,
)
from app.schemas import (
    AssessmentAnswerIn,
    AssessmentResultOut,
    AssessmentStartOut,
    AssessmentSubmitRequest,
    AuthResponse,
    CalibrationResult,
    CalibrationSubmitRequest,
    ColdRecallItemOut,
    CreateSessionRequest,
    CurriculumOverviewOut,
    LearnerOut,
    LessonSummaryOut,
    LoginRequest,
    MistakeOut,
    MistakeUpdateRequest,
    RegisterRequest,
    SessionOut,
    SessionTurnOut,
    TurnResponseOut,
    UnitOut,
    UsageStatsOut,
    VocabOut,
)
from app.services.auth import create_access_token, get_current_learner, hash_password, verify_password
from app.services.curriculum_loader import seed_curriculum
from app.services.llm_provider import LLMProvider, SpeechInputAdapter, build_llm_provider
from app.services.pedagogical_engine import (
    DeterministicPedagogicalEngine,
    apply_calibration,
    initialize_learner_progress,
    utcnow,
)


def get_llm_provider(request: Request) -> LLMProvider:
    """Dependency returning configured LLMProvider (overridable in tests)."""
    provider = getattr(request.app.state, "llm_provider", None)
    if provider is None:
        provider = build_llm_provider(get_settings())
        request.app.state.llm_provider = provider
    return provider


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Initialize SQLite schema and seed verified Units 1–2 curriculum on startup."""
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        seed_curriculum(db)
    finally:
        db.close()
    if not hasattr(app.state, "llm_provider"):
        app.state.llm_provider = build_llm_provider(get_settings())
    yield


def create_app(settings: Settings | None = None) -> FastAPI:
    cfg = settings or get_settings()
    app = FastAPI(title=cfg.app_name, version="0.1.0", lifespan=lifespan)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=cfg.cors_origin_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    return app


app = create_app()


def _learner_out(learner: Learner) -> LearnerOut:
    return LearnerOut(
        id=learner.id,
        username=learner.username,
        display_name=learner.display_name,
        l1_code=learner.l1_code,
        l2_code=learner.l2_code,
        scaffolding_level=learner.scaffolding_level,
        calibrated=learner.calibrated,
    )


def _get_lesson_or_404(db: Session, lesson_code: str) -> CurriculumLesson:
    lesson = db.scalar(select(CurriculumLesson).where(CurriculumLesson.lesson_code == lesson_code))
    if lesson is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Lesson {lesson_code} not found")
    return lesson


def _get_progress_or_404(db: Session, learner_id: int, lesson_id: int) -> LearnerLessonProgress:
    prog = db.scalar(
        select(LearnerLessonProgress).where(
            LearnerLessonProgress.learner_id == learner_id,
            LearnerLessonProgress.lesson_id == lesson_id,
        )
    )
    if prog is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Lesson progress record not found")
    return prog


@app.get("/health")
def health(settings: Annotated[Settings, Depends(get_settings)]) -> dict:
    """Health check without exposing secrets."""
    return {
        "status": "ok",
        "provider": settings.llm_provider,
        "gemini_configured": bool(settings.gemini_api_key.strip()),
        "model": settings.gemini_model,
    }


@app.post("/auth/register", response_model=AuthResponse, status_code=status.HTTP_201_CREATED)
def register(payload: RegisterRequest, db: Session = Depends(get_db)) -> AuthResponse:
    if db.scalar(select(Learner).where(Learner.username == payload.username.strip().lower())) is not None:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Username already exists")

    learner = Learner(
        username=payload.username.strip().lower(),
        display_name=payload.display_name.strip(),
        password_hash=hash_password(payload.password),
        l1_code=payload.l1_code,
        l2_code=payload.l2_code,
    )
    db.add(learner)
    db.commit()
    db.refresh(learner)
    initialize_learner_progress(db, learner)
    token = create_access_token(learner.id)
    return AuthResponse(access_token=token, learner=_learner_out(learner))


@app.post("/auth/login", response_model=AuthResponse)
def login(payload: LoginRequest, db: Session = Depends(get_db)) -> AuthResponse:
    learner = db.scalar(select(Learner).where(Learner.username == payload.username.strip().lower()))
    if learner is None or not verify_password(payload.password, learner.password_hash):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid credentials")
    initialize_learner_progress(db, learner)
    token = create_access_token(learner.id)
    return AuthResponse(access_token=token, learner=_learner_out(learner))


@app.get("/auth/me", response_model=LearnerOut)
def get_me(learner: Learner = Depends(get_current_learner)) -> LearnerOut:
    return _learner_out(learner)


@app.post("/calibration/submit", response_model=CalibrationResult)
def submit_calibration(
    payload: CalibrationSubmitRequest,
    learner: Learner = Depends(get_current_learner),
    db: Session = Depends(get_db),
) -> CalibrationResult:
    initialize_learner_progress(db, learner)
    return apply_calibration(db, learner, payload)


@app.get("/curriculum", response_model=CurriculumOverviewOut)
def get_curriculum(
    learner: Learner = Depends(get_current_learner),
    db: Session = Depends(get_db),
) -> CurriculumOverviewOut:
    initialize_learner_progress(db, learner)
    book = db.scalar(select(CurriculumBook))
    if book is None:
        raise HTTPException(status_code=500, detail="Curriculum not seeded")

    progress_map = {
        p.lesson_id: p
        for p in db.scalars(
            select(LearnerLessonProgress).where(LearnerLessonProgress.learner_id == learner.id)
        ).all()
    }
    units = db.scalars(
        select(CurriculumUnit).where(CurriculumUnit.book_id == book.id).order_by(CurriculumUnit.unit_number)
    ).all()

    unit_outs: list[UnitOut] = []
    for u in units:
        lessons = db.scalars(
            select(CurriculumLesson).where(CurriculumLesson.unit_id == u.id).order_by(CurriculumLesson.order_index)
        ).all()
        lesson_outs: list[LessonSummaryOut] = []
        for lesson in lessons:
            prog = progress_map.get(lesson.id)
            lesson_outs.append(
                LessonSummaryOut(
                    id=lesson.id,
                    lesson_code=lesson.lesson_code,
                    order_index=lesson.order_index,
                    title=lesson.title,
                    objective=lesson.objective,
                    status=prog.status if prog else "locked",
                    current_phase=prog.current_phase if prog else "teaching",
                    micro_step_index=prog.micro_step_index if prog else 0,
                    cold_recall_score=prog.cold_recall_score if prog else None,
                    lesson_slice=lesson.lesson_slice,
                )
            )
        unit_outs.append(
            UnitOut(
                id=u.id,
                unit_number=u.unit_number,
                title=u.title,
                objectives=u.objectives,
                lessons=lesson_outs,
            )
        )

    now = utcnow()
    due_reviews_count = int(
        db.scalar(
            select(func.count(VocabularyRetention.id)).where(
                VocabularyRetention.learner_id == learner.id,
                VocabularyRetention.next_review_at <= now,
            )
        )
        or 0
    )
    active_mistakes_count = int(
        db.scalar(
            select(func.count(MistakeMemory.id)).where(
                MistakeMemory.learner_id == learner.id,
                MistakeMemory.status.in_(["active", "escalated"]),
            )
        )
        or 0
    )
    return CurriculumOverviewOut(
        book_slug=book.slug,
        book_title=book.title,
        cefr_level=book.cefr_level,
        units=unit_outs,
        due_reviews_count=due_reviews_count,
        active_mistakes_count=active_mistakes_count,
    )


@app.post("/sessions", response_model=SessionOut, status_code=status.HTTP_201_CREATED)
def create_session(
    payload: CreateSessionRequest,
    learner: Learner = Depends(get_current_learner),
    db: Session = Depends(get_db),
    provider: LLMProvider = Depends(get_llm_provider),
) -> SessionOut:
    lesson = _get_lesson_or_404(db, payload.lesson_code)
    progress = _get_progress_or_404(db, learner.id, lesson.id)
    if progress.status == "locked" and payload.mode != "free_practice":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Lesson is locked. Pass the prior Cold-Recall Check or Challenge Check first.",
        )

    session = LearningSession(learner_id=learner.id, lesson_id=lesson.id, mode=payload.mode)
    db.add(session)
    db.commit()
    db.refresh(session)

    engine_svc = DeterministicPedagogicalEngine()
    engine_svc.process_turn(
        db,
        provider=provider,
        learner=learner,
        session=session,
        lesson=lesson,
        progress=progress,
        learner_text="[start]",
    )
    return get_session(session.id, learner=learner, db=db)


@app.get("/sessions/{session_id}", response_model=SessionOut)
def get_session(
    session_id: int,
    learner: Learner = Depends(get_current_learner),
    db: Session = Depends(get_db),
) -> SessionOut:
    session = db.get(LearningSession, session_id)
    if session is None or session.learner_id != learner.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Session not found")
    lesson = db.get(CurriculumLesson, session.lesson_id)
    progress = _get_progress_or_404(db, learner.id, session.lesson_id)
    turns = db.scalars(
        select(SessionTurn).where(SessionTurn.session_id == session.id).order_by(SessionTurn.id)
    ).all()
    turn_outs = [
        SessionTurnOut(
            id=t.id,
            role=t.role,
            input_mode=t.input_mode,
            transcript_text=t.transcript_text,
            speech_segments=t.speech_segments,
            turn_evidence=t.turn_evidence,
            created_at=t.created_at,
        )
        for t in turns
        if t.transcript_text != "[start]"
    ]
    return SessionOut(
        id=session.id,
        lesson_code=lesson.lesson_code,
        lesson_title=lesson.title,
        mode=session.mode,
        current_phase=progress.current_phase,
        micro_step_index=progress.micro_step_index,
        lesson_status=progress.status,
        turns=turn_outs,
    )


@app.post("/sessions/{session_id}/turns", response_model=TurnResponseOut)
async def submit_turn(
    session_id: int,
    request: Request,
    learner: Learner = Depends(get_current_learner),
    db: Session = Depends(get_db),
    provider: LLMProvider = Depends(get_llm_provider),
    settings: Settings = Depends(get_settings),
    text: str | None = Form(default=None),
    requested_persian_help: bool = Form(default=False),
    duration_seconds: float = Form(default=0.0),
    audio: UploadFile | None = File(default=None),
) -> TurnResponseOut:
    """Accept either JSON body or multipart/form-data (with PTT audio file) for a tutor turn."""
    session = db.get(LearningSession, session_id)
    if session is None or session.learner_id != learner.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Session not found")

    lesson = db.get(CurriculumLesson, session.lesson_id)
    progress = _get_progress_or_404(db, learner.id, session.lesson_id)

    audio_payload = None
    content_type = request.headers.get("content-type", "")
    if "application/json" in content_type:
        body = await request.json()
        text = body.get("text")
        requested_persian_help = bool(body.get("requested_persian_help", False))
    elif audio is not None:
        raw_bytes = await audio.read()
        adapter = SpeechInputAdapter(max_bytes=settings.max_audio_bytes)
        try:
            audio_payload = adapter.prepare(raw_bytes, audio.content_type, duration_seconds=duration_seconds)
        except ValueError as exc:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
        finally:
            await audio.close()

    if not text and audio_payload is None:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Either text or audio is required")

    engine_svc = DeterministicPedagogicalEngine(settings)
    result = engine_svc.process_turn(
        db,
        provider=provider,
        learner=learner,
        session=session,
        lesson=lesson,
        progress=progress,
        learner_text=text,
        audio=audio_payload,
        requested_persian_help=requested_persian_help,
    )
    return TurnResponseOut(**result)


@app.post("/sessions/{session_id}/end")
def end_session(
    session_id: int,
    learner: Learner = Depends(get_current_learner),
    db: Session = Depends(get_db),
    provider: LLMProvider = Depends(get_llm_provider),
) -> dict:
    session = db.get(LearningSession, session_id)
    if session is None or session.learner_id != learner.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Session not found")
    lesson = db.get(CurriculumLesson, session.lesson_id)
    summary = DeterministicPedagogicalEngine().end_session(db, provider=provider, session=session, lesson=lesson)
    return {"session_id": session.id, "summary_text": summary}


@app.get("/assessments/{lesson_code}/cold-recall", response_model=AssessmentStartOut)
def get_cold_recall(
    lesson_code: str,
    learner: Learner = Depends(get_current_learner),
    db: Session = Depends(get_db),
) -> AssessmentStartOut:
    lesson = _get_lesson_or_404(db, lesson_code)
    items = [
        ColdRecallItemOut(
            id=item["id"],
            prompt_fa=item["prompt_fa"],
            item_type=item.get("item_type", "produce"),
            hint_words=[],  # Cold-Recall Check omits live hints per D-07
        )
        for item in lesson.cold_recall_items
    ]
    return AssessmentStartOut(lesson_code=lesson.lesson_code, lesson_title=lesson.title, items=items)


@app.post("/assessments/{lesson_code}/cold-recall", response_model=AssessmentResultOut)
def submit_cold_recall(
    lesson_code: str,
    payload: AssessmentSubmitRequest,
    learner: Learner = Depends(get_current_learner),
    db: Session = Depends(get_db),
) -> AssessmentResultOut:
    lesson = _get_lesson_or_404(db, lesson_code)
    return DeterministicPedagogicalEngine().evaluate_cold_recall(
        db, learner=learner, lesson=lesson, answers=payload.answers
    )


@app.get("/assessments/{lesson_code}/challenge", response_model=AssessmentStartOut)
def get_challenge_check(
    lesson_code: str,
    learner: Learner = Depends(get_current_learner),
    db: Session = Depends(get_db),
) -> AssessmentStartOut:
    """Challenge Check tests the immediate prerequisite lesson before allowing skip-ahead."""
    target = _get_lesson_or_404(db, lesson_code)
    prereq = db.get(CurriculumLesson, target.prerequisite_lesson_id) if target.prerequisite_lesson_id else target
    items = [
        ColdRecallItemOut(
            id=item["id"],
            prompt_fa=item["prompt_fa"],
            item_type=item.get("item_type", "challenge"),
            hint_words=[],
        )
        for item in (prereq.cold_recall_items[:3] if prereq else [])
    ]
    return AssessmentStartOut(lesson_code=target.lesson_code, lesson_title=f"Challenge Check -> {target.title}", items=items)


@app.post("/assessments/{lesson_code}/challenge", response_model=AssessmentResultOut)
def submit_challenge_check(
    lesson_code: str,
    payload: AssessmentSubmitRequest,
    learner: Learner = Depends(get_current_learner),
    db: Session = Depends(get_db),
) -> AssessmentResultOut:
    target = _get_lesson_or_404(db, lesson_code)
    prereq = db.get(CurriculumLesson, target.prerequisite_lesson_id) if target.prerequisite_lesson_id else target
    result = DeterministicPedagogicalEngine().evaluate_cold_recall(
        db, learner=learner, lesson=prereq, answers=payload.answers
    )
    if result.passed:
        prog = _get_progress_or_404(db, learner.id, target.id)
        if prog.status == "locked":
            prog.status = "unlocked"
            db.commit()
    return result


@app.get("/assessments/unit/{unit_number}", response_model=AssessmentStartOut)
def get_unit_assessment(
    unit_number: int,
    learner: Learner = Depends(get_current_learner),
    db: Session = Depends(get_db),
) -> AssessmentStartOut:
    unit = db.scalar(select(CurriculumUnit).where(CurriculumUnit.unit_number == unit_number))
    if unit is None:
        raise HTTPException(status_code=404, detail="Unit not found")
    lessons = db.scalars(
        select(CurriculumLesson).where(CurriculumLesson.unit_id == unit.id).order_by(CurriculumLesson.order_index)
    ).all()
    items: list[ColdRecallItemOut] = []
    for l in lessons:
        if l.cold_recall_items:
            first = l.cold_recall_items[0]
            items.append(ColdRecallItemOut(id=first["id"], prompt_fa=first["prompt_fa"], item_type="unit_exam"))
    return AssessmentStartOut(lesson_code=f"unit-{unit_number}", lesson_title=f"Unit {unit_number}: {unit.title}", items=items)


@app.post("/assessments/unit/{unit_number}", response_model=AssessmentResultOut)
def submit_unit_assessment(
    unit_number: int,
    payload: AssessmentSubmitRequest,
    learner: Learner = Depends(get_current_learner),
    db: Session = Depends(get_db),
) -> AssessmentResultOut:
    unit = db.scalar(select(CurriculumUnit).where(CurriculumUnit.unit_number == unit_number))
    if unit is None:
        raise HTTPException(status_code=404, detail="Unit not found")
    lessons = db.scalars(
        select(CurriculumLesson).where(CurriculumLesson.unit_id == unit.id).order_by(CurriculumLesson.order_index)
    ).all()
    answer_map = {a.item_id: a.answer for a in payload.answers}
    engine_svc = DeterministicPedagogicalEngine()
    feedbacks = []
    correct = 0
    total = 0
    for l in lessons:
        if not l.cold_recall_items:
            continue
        item = l.cold_recall_items[0]
        total += 1
        ans = answer_map.get(item["id"], "")
        norm = engine_svc._normalize_text(ans)
        ok = bool(norm) and any(engine_svc._normalize_text(p) in norm for p in item.get("expected_patterns", []))
        if ok:
            correct += 1
        feedbacks.append(
            {
                "item_id": item["id"],
                "is_correct": ok,
                "user_answer": ans,
                "expected_example": item["expected_example"],
                "feedback_fa": "درست بود." if ok else f"نمونه درست: {item['expected_example']}",
            }
        )
    score = round(correct / max(total, 1), 2)
    passed = score >= get_settings().mastery_threshold
    return AssessmentResultOut(
        lesson_code=f"unit-{unit_number}",
        score=score,
        passed=passed,
        unlocked_next_lesson_code=None,
        feedback_summary_fa=f"نتیجه آزمون Unit {unit_number}: {int(score * 100)}%",
        item_results=feedbacks,
    )


@app.get("/memory/mistakes", response_model=list[MistakeOut])
def list_mistakes(
    learner: Learner = Depends(get_current_learner),
    db: Session = Depends(get_db),
) -> list[MistakeOut]:
    rows = db.scalars(
        select(MistakeMemory)
        .where(MistakeMemory.learner_id == learner.id, MistakeMemory.status != "dismissed")
        .order_by(MistakeMemory.occurrence_count.desc())
    ).all()
    return [
        MistakeOut(
            id=r.id,
            error_category=r.error_category,
            pattern_key=r.pattern_key,
            example_incorrect=r.example_incorrect,
            example_correct=r.example_correct,
            explanation_fa=r.explanation_fa,
            occurrence_count=r.occurrence_count,
            status=r.status,
            interval_days=r.interval_days,
            next_review_at=r.next_review_at,
        )
        for r in rows
    ]


@app.patch("/memory/mistakes/{mistake_id}", response_model=MistakeOut)
def update_mistake_status(
    mistake_id: int,
    payload: MistakeUpdateRequest,
    learner: Learner = Depends(get_current_learner),
    db: Session = Depends(get_db),
) -> MistakeOut:
    row = db.get(MistakeMemory, mistake_id)
    if row is None or row.learner_id != learner.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Mistake record not found")
    row.status = payload.status
    db.commit()
    db.refresh(row)
    return MistakeOut(
        id=row.id,
        error_category=row.error_category,
        pattern_key=row.pattern_key,
        example_incorrect=row.example_incorrect,
        example_correct=row.example_correct,
        explanation_fa=row.explanation_fa,
        occurrence_count=row.occurrence_count,
        status=row.status,
        interval_days=row.interval_days,
        next_review_at=row.next_review_at,
    )


@app.get("/memory/vocab", response_model=list[VocabOut])
def list_vocab(
    learner: Learner = Depends(get_current_learner),
    db: Session = Depends(get_db),
) -> list[VocabOut]:
    rows = db.scalars(
        select(VocabularyRetention).where(VocabularyRetention.learner_id == learner.id)
    ).all()
    return [
        VocabOut(
            id=r.id,
            word=r.word,
            meaning_fa=r.meaning_fa,
            example_en=r.example_en,
            interval_days=r.interval_days,
            streak=r.streak,
            next_review_at=r.next_review_at,
        )
        for r in rows
    ]


@app.get("/stats/usage", response_model=UsageStatsOut)
def get_usage_stats(
    learner: Learner = Depends(get_current_learner),
    db: Session = Depends(get_db),
) -> UsageStatsOut:
    rows = db.scalars(select(UsageLog).where(UsageLog.learner_id == learner.id)).all()
    total = len(rows)
    if total == 0:
        return UsageStatsOut(
            total_requests=0,
            total_prompt_tokens=0,
            total_output_tokens=0,
            avg_latency_ms=0.0,
            rate_limited_count=0,
            fallback_count=0,
        )
    return UsageStatsOut(
        total_requests=total,
        total_prompt_tokens=sum(r.prompt_tokens for r in rows),
        total_output_tokens=sum(r.output_tokens for r in rows),
        avg_latency_ms=round(sum(r.latency_ms for r in rows) / total, 1),
        rate_limited_count=sum(1 for r in rows if r.status_code == 429),
        fallback_count=sum(1 for r in rows if r.fallback_used),
    )
