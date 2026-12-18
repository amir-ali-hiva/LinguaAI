"""Deterministic Pedagogical Engine owning state, Mastery Gate, and 3-Tier Memory (ADR-001)."""

from __future__ import annotations

import json
import re
from datetime import datetime, timedelta, timezone

from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.config import Settings, get_settings
from app.models import (
    CurriculumLesson,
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
    AssessmentItemFeedback,
    AssessmentResultOut,
    CalibrationResult,
    CalibrationSubmitRequest,
    StructuredTurnEvidence,
)
from app.services.llm_provider import AudioPayload, LLMProvider


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def initialize_learner_progress(db: Session, learner: Learner) -> None:
    """Create initial progression rows unlocking the first lesson (1.1)."""
    lessons = db.scalars(select(CurriculumLesson).order_by(CurriculumLesson.order_index)).all()
    existing = {
        row.lesson_id: row
        for row in db.scalars(
            select(LearnerLessonProgress).where(LearnerLessonProgress.learner_id == learner.id)
        ).all()
    }
    for idx, lesson in enumerate(lessons):
        if lesson.id not in existing:
            db.add(
                LearnerLessonProgress(
                    learner_id=learner.id,
                    lesson_id=lesson.id,
                    status="unlocked" if idx == 0 else "locked",
                    current_phase="teaching",
                    micro_step_index=0,
                )
            )
    db.commit()


def apply_calibration(db: Session, learner: Learner, req: CalibrationSubmitRequest) -> CalibrationResult:
    """Calibrate starting lesson inside SB_Evolve-1.pdf Units 1–2 and Persian scaffolding level."""
    correct_count = 0
    checks = {
        "c1": ["i'm", "i am"],
        "c2": ["what's", "what is"],
        "c3": ["he's", "he is", "she's", "she is"],
    }
    for ans in req.answers:
        expected = checks.get(ans.question_id, [])
        norm = ans.answer.lower().strip()
        if any(p in norm for p in expected):
            correct_count += 1

    total = max(len(req.answers), 1)
    score = round(correct_count / total, 2)

    if req.familiarity_self_rating == "reviewed_unit1" and score >= 0.66:
        target_code = "2.1"
        scaffolding = "low"
        explanation = "آمادگی خوبی در مباحث پایه Unit 1 دارید؛ می‌توانید از Unit 2 (درس 2.1) شروع کنید."
    elif req.familiarity_self_rating == "knows_basics" and score >= 0.5:
        target_code = "1.2"
        scaffolding = "medium"
        explanation = "با جملات پایه آشنا هستید؛ از درس 1.2 با راهنمایی متعادل فارسی شروع می‌کنیم."
    else:
        target_code = "1.1"
        scaffolding = "high"
        explanation = "بهترین نقطه شروع برای شما درس 1.1 با راهنمایی روشن فارسی است."

    learner.scaffolding_level = scaffolding
    learner.calibrated = True

    lessons = db.scalars(select(CurriculumLesson).order_by(CurriculumLesson.order_index)).all()
    target_order = next((l.order_index for l in lessons if l.lesson_code == target_code), 1)
    progress_map = {
        p.lesson_id: p
        for p in db.scalars(
            select(LearnerLessonProgress).where(LearnerLessonProgress.learner_id == learner.id)
        ).all()
    }
    for lesson in lessons:
        prog = progress_map.get(lesson.id)
        if prog is None:
            continue
        if lesson.order_index < target_order:
            prog.status = "completed"
        elif lesson.order_index == target_order and prog.status == "locked":
            prog.status = "unlocked"

    db.commit()
    return CalibrationResult(
        recommended_lesson_code=target_code,
        scaffolding_level=scaffolding,
        score=score,
        explanation_fa=explanation,
    )


class DeterministicPedagogicalEngine:
    """Authoritative state machine for lesson modes, memory updates, and Mastery Gate."""

    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()

    def build_mode_scoped_prompt(
        self,
        db: Session,
        *,
        learner: Learner,
        lesson: CurriculumLesson,
        progress: LearnerLessonProgress,
        mode: str,
        requested_persian_help: bool = False,
    ) -> tuple[str, list[dict], dict]:
        """Construct compact (<2,500 token) mode-scoped prompt with 3-Tier Memory."""
        active_mistakes = db.scalars(
            select(MistakeMemory)
            .where(
                MistakeMemory.learner_id == learner.id,
                MistakeMemory.status.in_(["active", "escalated"]),
            )
            .order_by(desc(MistakeMemory.occurrence_count))
            .limit(5)
        ).all()

        now = utcnow()
        due_vocab = db.scalars(
            select(VocabularyRetention)
            .where(
                VocabularyRetention.learner_id == learner.id,
                VocabularyRetention.next_review_at <= now,
            )
            .limit(5)
        ).all()

        recent_summaries = db.scalars(
            select(LearningSession)
            .where(
                LearningSession.learner_id == learner.id,
                LearningSession.summary_text.is_not(None),
            )
            .order_by(desc(LearningSession.ended_at))
            .limit(2)
        ).all()

        mistake_lines = [
            f"- [{m.pattern_key} x{m.occurrence_count} ({m.status})]: '{m.example_incorrect}' -> '{m.example_correct}'"
            for m in active_mistakes
        ] or ["- None yet"]

        vocab_lines = [f"- {v.word} ({v.meaning_fa})" for v in due_vocab] or ["- None due"]
        summary_lines = [f"- {s.summary_text}" for s in recent_summaries if s.summary_text] or ["- First session"]

        step_names = ["Present Concept", "Guided Practice", "Personal Production", "Ready for Cold-Recall Check"]
        step_label = step_names[min(progress.micro_step_index, len(step_names) - 1)]

        steer_back_rule = ""
        if progress.side_track_streak >= self.settings.max_side_track_turns:
            steer_back_rule = (
                "IMPORTANT: Learner has already taken side-tracks. Politely steer immediately back to the active lesson objective."
            )

        persian_hint_rule = (
            "Learner explicitly asked for Persian clarification: give a crisp 1-2 sentence Persian explanation."
            if requested_persian_help
            else f"Scaffolding level={learner.scaffolding_level}: keep explanations concise (1-2 Persian sentences max) and routine prompts in A1 English."
        )

        system_prompt = (
            "You are LinguaAI, a disciplined private English tutor for Persian-speaking adult A1 learners.\n"
            f"ACTIVE MODE: {mode} | MICRO-PPP STEP: {step_label} ({progress.micro_step_index}/3)\n"
            f"LESSON: {lesson.lesson_code} - {lesson.title} | OBJECTIVE: {lesson.objective}\n"
            f"RULES:\n"
            "1. Ground ONLY in the verified Lesson Slice JSON below. Never invent textbook pages or rules.\n"
            f"2. {persian_hint_rule}\n"
            "3. Selective Correction: In accuracy/drill, correct current-objective errors immediately with encouragement; "
            "in fluency, fix at most 1-2 key errors. Never fabricate numeric pronunciation scores.\n"
            "4. Populate speech_segments with separate 'fa' and 'en' chunks so bilingual TTS never mixes accents.\n"
            f"5. {steer_back_rule}\n\n"
            f"VERIFIED LESSON SLICE:\n{json.dumps(lesson.lesson_slice, ensure_ascii=False)}\n\n"
            f"ACTIVE MISTAKE MEMORY (Top 5):\n" + "\n".join(mistake_lines) + "\n\n"
            f"DUE VOCABULARY REVIEWS:\n" + "\n".join(vocab_lines) + "\n\n"
            f"RECENT EPISODIC SUMMARIES:\n" + "\n".join(summary_lines)
        )

        lesson_vocab = [v.get("en", "") for v in lesson.lesson_slice.get("vocabulary", [])[:4]]
        dialogues = lesson.lesson_slice.get("sample_dialogues", ["Hello! How are you?"])
        context_meta = {
            "phase": mode,
            "micro_step_index": progress.micro_step_index,
            "lesson_title": lesson.title,
            "sample_dialogue": dialogues[0] if dialogues else "Hi! I'm Sara.",
            "vocab_words": lesson_vocab,
        }
        return system_prompt, [], context_meta

    def _get_sliding_window(self, db: Session, session_id: int) -> list[dict]:
        turns = db.scalars(
            select(SessionTurn)
            .where(SessionTurn.session_id == session_id)
            .order_by(desc(SessionTurn.id))
            .limit(self.settings.max_sliding_window_turns)
        ).all()
        turns.reverse()
        return [{"role": t.role, "text": t.transcript_text} for t in turns]

    def _update_memory_from_evidence(
        self,
        db: Session,
        *,
        learner: Learner,
        lesson: CurriculumLesson,
        progress: LearnerLessonProgress,
        evidence: StructuredTurnEvidence,
    ) -> str | None:
        """Update MistakeMemory, VocabularyRetention (SM-2/Leitner), and state progression."""
        escalated_pattern: str | None = None
        now = utcnow()

        for err in evidence.detected_errors:
            existing = db.scalar(
                select(MistakeMemory).where(
                    MistakeMemory.learner_id == learner.id,
                    MistakeMemory.pattern_key == err.pattern_key,
                )
            )
            if existing is None:
                existing = MistakeMemory(
                    learner_id=learner.id,
                    lesson_id=lesson.id,
                    error_category=err.category,
                    pattern_key=err.pattern_key,
                    example_incorrect=err.incorrect_span,
                    example_correct=err.correct_form,
                    explanation_fa=err.explanation_fa,
                    occurrence_count=1,
                    status="active",
                    last_seen_at=now,
                    next_review_at=now + timedelta(days=1),
                )
                db.add(existing)
            else:
                existing.occurrence_count += 1
                existing.example_incorrect = err.incorrect_span
                existing.example_correct = err.correct_form
                existing.last_seen_at = now
                existing.streak = 0
                existing.interval_days = 1
                existing.next_review_at = now + timedelta(days=1)
                if (
                    existing.status != "dismissed"
                    and existing.occurrence_count >= self.settings.recurrence_drill_threshold
                ):
                    existing.status = "escalated"
                    progress.current_phase = "micro_drill"
                    escalated_pattern = existing.pattern_key

        vocab_lookup = {
            v.get("en", "").lower(): v.get("fa", "")
            for v in lesson.lesson_slice.get("vocabulary", [])
        }
        for word in evidence.vocab_practiced:
            clean_word = word.strip()[:120]
            if not clean_word:
                continue
            v_item = db.scalar(
                select(VocabularyRetention).where(
                    VocabularyRetention.learner_id == learner.id,
                    VocabularyRetention.word == clean_word,
                )
            )
            if v_item is None:
                v_item = VocabularyRetention(
                    learner_id=learner.id,
                    lesson_id=lesson.id,
                    word=clean_word,
                    meaning_fa=vocab_lookup.get(clean_word.lower(), ""),
                    next_review_at=now + timedelta(days=1),
                    interval_days=1,
                    streak=1 if evidence.is_correct else 0,
                    last_result="correct" if evidence.is_correct else "practiced",
                )
                db.add(v_item)
            elif evidence.is_correct is True:
                v_item.streak += 1
                v_item.interval_days = min(30, max(1, v_item.interval_days * 2))
                v_item.next_review_at = now + timedelta(days=v_item.interval_days)
                v_item.last_result = "correct"
            elif evidence.is_correct is False:
                v_item.streak = 0
                v_item.interval_days = 1
                v_item.next_review_at = now + timedelta(days=1)
                v_item.last_result = "needs_review"

        if evidence.off_topic_turn:
            progress.side_track_streak += 1
        else:
            progress.side_track_streak = 0
            if progress.current_phase == "micro_drill" and evidence.is_correct is True:
                progress.current_phase = "teaching"
            if evidence.objective_step_completed and progress.micro_step_index < 3:
                progress.micro_step_index += 1

        if progress.status == "unlocked":
            progress.status = "in_progress"

        return escalated_pattern

    def process_turn(
        self,
        db: Session,
        *,
        provider: LLMProvider,
        learner: Learner,
        session: LearningSession,
        lesson: CurriculumLesson,
        progress: LearnerLessonProgress,
        learner_text: str | None = None,
        audio: AudioPayload | None = None,
        requested_persian_help: bool = False,
    ) -> dict:
        """Run one Hot Path tutoring turn and update deterministic state."""
        active_mode = progress.current_phase if session.mode == "teaching" else session.mode
        history = self._get_sliding_window(db, session.id)
        system_prompt, _, context_meta = self.build_mode_scoped_prompt(
            db,
            learner=learner,
            lesson=lesson,
            progress=progress,
            mode=active_mode,
            requested_persian_help=requested_persian_help,
        )

        provider_res = provider.generate_tutor_turn(
            system_prompt=system_prompt,
            history_messages=history,
            learner_text=learner_text,
            audio=audio,
            context_meta=context_meta,
        )
        tutor_out = provider_res.response
        transcript = tutor_out.evidence.transcript or (learner_text or "[audio]")

        learner_turn = SessionTurn(
            session_id=session.id,
            role="learner",
            input_mode="audio" if audio is not None else "text",
            transcript_text=transcript,
        )
        db.add(learner_turn)

        tutor_turn = SessionTurn(
            session_id=session.id,
            role="tutor",
            input_mode="text",
            transcript_text=tutor_out.reply_text,
            speech_segments=[s.model_dump() for s in tutor_out.speech_segments],
            turn_evidence=tutor_out.evidence.model_dump(),
            latency_ms=provider_res.latency_ms,
            prompt_tokens=provider_res.prompt_tokens,
            output_tokens=provider_res.output_tokens,
        )
        db.add(tutor_turn)

        session.turns_count += 2
        escalated = self._update_memory_from_evidence(
            db,
            learner=learner,
            lesson=lesson,
            progress=progress,
            evidence=tutor_out.evidence,
        )

        db.add(
            UsageLog(
                learner_id=learner.id,
                session_id=session.id,
                provider=provider_res.provider,
                model=provider_res.model,
                prompt_tokens=provider_res.prompt_tokens,
                output_tokens=provider_res.output_tokens,
                audio_seconds=audio.duration_seconds if audio else 0.0,
                latency_ms=provider_res.latency_ms,
                status_code=provider_res.status_code,
                fallback_used=provider_res.fallback_used,
            )
        )
        db.commit()
        db.refresh(progress)

        return {
            "session_id": session.id,
            "learner_transcript": transcript,
            "audio_quality": tutor_out.evidence.audio_quality,
            "tutor_reply": tutor_out.reply_text,
            "speech_segments": tutor_out.speech_segments,
            "evidence": tutor_out.evidence,
            "current_phase": progress.current_phase,
            "micro_step_index": progress.micro_step_index,
            "lesson_status": progress.status,
            "escalated_mistake": escalated,
            "ready_for_cold_recall": progress.micro_step_index >= 3,
            "model_used": provider_res.model,
            "latency_ms": provider_res.latency_ms,
        }

    @staticmethod
    def _normalize_text(value: str) -> str:
        cleaned = value.lower().strip()
        cleaned = cleaned.replace("’", "'")
        cleaned = re.sub(r"[.!?\"]+", "", cleaned)
        return re.sub(r"\s+", " ", cleaned)

    def evaluate_cold_recall(
        self,
        db: Session,
        *,
        learner: Learner,
        lesson: CurriculumLesson,
        answers: list[AssessmentAnswerIn],
    ) -> AssessmentResultOut:
        """Grade unassisted Cold-Recall Check and enforce Mastery Gate (>= 75%)."""
        answer_map = {a.item_id: a.answer for a in answers}
        item_results: list[AssessmentItemFeedback] = []
        correct_total = 0

        for item in lesson.cold_recall_items:
            raw_ans = answer_map.get(item["id"], "")
            norm_ans = self._normalize_text(raw_ans)
            patterns = [self._normalize_text(p) for p in item.get("expected_patterns", [])]
            is_correct = bool(norm_ans) and any(p in norm_ans for p in patterns)
            if is_correct:
                correct_total += 1
                fb = "آفرین! پاسخ کاملاً قابل قبول و درست بود."
            else:
                fb = f"نیاز به دقت بیشتر؛ نمونه درست: {item['expected_example']}"
            item_results.append(
                AssessmentItemFeedback(
                    item_id=item["id"],
                    is_correct=is_correct,
                    user_answer=raw_ans,
                    expected_example=item["expected_example"],
                    feedback_fa=fb,
                )
            )

        total_items = max(len(lesson.cold_recall_items), 1)
        score = round(correct_total / total_items, 2)
        passed = score >= self.settings.mastery_threshold

        progress = db.scalar(
            select(LearnerLessonProgress).where(
                LearnerLessonProgress.learner_id == learner.id,
                LearnerLessonProgress.lesson_id == lesson.id,
            )
        )
        unlocked_next: str | None = None
        if progress is not None:
            progress.attempts += 1
            progress.cold_recall_score = score
            if passed:
                progress.status = "completed"
                progress.current_phase = "teaching"
                next_lesson = db.scalar(
                    select(CurriculumLesson).where(
                        CurriculumLesson.order_index == lesson.order_index + 1
                    )
                )
                if next_lesson is not None:
                    next_prog = db.scalar(
                        select(LearnerLessonProgress).where(
                            LearnerLessonProgress.learner_id == learner.id,
                            LearnerLessonProgress.lesson_id == next_lesson.id,
                        )
                    )
                    if next_prog is not None and next_prog.status == "locked":
                        next_prog.status = "unlocked"
                    unlocked_next = next_lesson.lesson_code
            else:
                progress.status = "in_progress"
                progress.current_phase = "micro_drill"

        db.commit()
        summary_fa = (
            f"تبریک! با امتیاز {int(score * 100)}% گیت تسلط درس {lesson.lesson_code} را با موفقیت گذراندید."
            if passed
            else f"امتیاز شما {int(score * 100)}% شد (حداقل موردنیاز {int(self.settings.mastery_threshold * 100)}%). بیایید نکات ضعیف را مرور و دوباره امتحان کنیم."
        )
        return AssessmentResultOut(
            lesson_code=lesson.lesson_code,
            score=score,
            passed=passed,
            unlocked_next_lesson_code=unlocked_next,
            feedback_summary_fa=summary_fa,
            item_results=item_results,
        )

    def end_session(self, db: Session, *, provider: LLMProvider, session: LearningSession, lesson: CurriculumLesson) -> str:
        """Run Cold Path summarization when a session ends."""
        turns = db.scalars(
            select(SessionTurn)
            .where(SessionTurn.session_id == session.id)
            .order_by(SessionTurn.id)
        ).all()
        lines = [f"{t.role}: {t.transcript_text}" for t in turns]
        summary = provider.summarize_session(lesson_title=lesson.title, transcript_lines=lines)
        session.summary_text = summary.summary_text
        session.ended_at = utcnow()
        db.commit()
        return summary.summary_text
