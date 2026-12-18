"""Provider-agnostic LLM & SpeechInput adapters (ADR-002, ADR-004)."""

from __future__ import annotations

import logging
import re
import time
from abc import ABC, abstractmethod
from dataclasses import dataclass

from google import genai
from google.genai import types
from pydantic import ValidationError

from app.config import Settings, get_settings
from app.schemas import (
    DetectedError,
    SessionSummaryOutput,
    SpeechSegment,
    StructuredTurnEvidence,
    TutorModelResponse,
)

logger = logging.getLogger("linguaai.llm")

SUPPORTED_AUDIO_MIMES = {
    "audio/m4a",
    "audio/mp4",
    "audio/x-m4a",
    "audio/aac",
    "audio/wav",
    "audio/x-wav",
    "audio/mp3",
    "audio/mpeg",
    "audio/ogg",
    "audio/webm",
}


@dataclass
class AudioPayload:
    """Validated ephemeral inline audio payload for a single learner turn."""

    data: bytes
    mime_type: str
    duration_seconds: float = 0.0


@dataclass
class ProviderTurnResult:
    """Normalized LLM provider output with usage telemetry."""

    response: TutorModelResponse
    provider: str
    model: str
    prompt_tokens: int
    output_tokens: int
    latency_ms: int
    fallback_used: bool = False
    status_code: int = 200


class SpeechInputAdapter:
    """Validates and normalizes incoming PTT audio clips before passing to LLMProvider."""

    def __init__(self, max_bytes: int) -> None:
        self.max_bytes = max_bytes

    def prepare(self, raw_bytes: bytes, mime_type: str | None, duration_seconds: float = 0.0) -> AudioPayload:
        if not raw_bytes:
            raise ValueError("Empty audio recording received.")
        if len(raw_bytes) > self.max_bytes:
            raise ValueError("Audio clip exceeds inline payload limit.")
        normalized_mime = (mime_type or "audio/m4a").split(";")[0].strip().lower()
        if normalized_mime == "audio/x-m4a":
            normalized_mime = "audio/m4a"
        if normalized_mime not in SUPPORTED_AUDIO_MIMES:
            raise ValueError(f"Unsupported audio format: {normalized_mime}")
        return AudioPayload(data=raw_bytes, mime_type=normalized_mime, duration_seconds=duration_seconds)


class LLMProvider(ABC):
    """Abstract contract isolating pedagogical logic from concrete AI providers."""

    @abstractmethod
    def generate_tutor_turn(
        self,
        *,
        system_prompt: str,
        history_messages: list[dict],
        learner_text: str | None = None,
        audio: AudioPayload | None = None,
        context_meta: dict | None = None,
    ) -> ProviderTurnResult:
        """Execute one Hot Path tutor turn returning typed structured output."""

    @abstractmethod
    def summarize_session(self, *, lesson_title: str, transcript_lines: list[str]) -> SessionSummaryOutput:
        """Execute Cold Path end-of-session summarization."""


class GeminiLLMProvider(LLMProvider):
    """Google Gemini adapter using `google-genai >= 3.x` with 429 fallback and JSON retry."""

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        if not settings.gemini_api_key.strip():
            raise RuntimeError("GEMINI_API_KEY is missing in backend/.env.")
        self.client = genai.Client(api_key=settings.gemini_api_key.strip())

    def _build_contents(
        self,
        history_messages: list[dict],
        learner_text: str | None,
        audio: AudioPayload | None,
    ) -> list[types.Content]:
        contents: list[types.Content] = []
        for msg in history_messages:
            role = "user" if msg["role"] == "learner" else "model"
            contents.append(types.Content(role=role, parts=[types.Part.from_text(text=msg["text"])]))

        current_parts: list[types.Part] = []
        if audio is not None:
            current_parts.append(types.Part.from_bytes(data=audio.data, mime_type=audio.mime_type))
            current_parts.append(
                types.Part.from_text(
                    text=(
                        "Listen carefully to the learner's audio turn. Transcribe accurately in evidence.transcript. "
                        "If audio is noisy or unintelligible, set evidence.audio_quality accordingly and politely ask in Persian to repeat."
                    )
                )
            )
        if learner_text:
            current_parts.append(types.Part.from_text(text=learner_text))
        if not current_parts:
            current_parts.append(types.Part.from_text(text="[Start or continue the lesson step]"))

        contents.append(types.Content(role="user", parts=current_parts))
        return contents

    @staticmethod
    def _is_rate_limit_error(exc: Exception) -> bool:
        msg = str(exc).upper()
        return "429" in msg or "RESOURCE_EXHAUSTED" in msg or "QUOTA" in msg

    def generate_tutor_turn(
        self,
        *,
        system_prompt: str,
        history_messages: list[dict],
        learner_text: str | None = None,
        audio: AudioPayload | None = None,
        context_meta: dict | None = None,
    ) -> ProviderTurnResult:
        models_to_try = [self.settings.gemini_model, *self.settings.fallback_model_list]
        contents = self._build_contents(history_messages, learner_text, audio)
        last_error: Exception | None = None

        for idx, model_id in enumerate(models_to_try):
            fallback_used = idx > 0
            for attempt in range(2):  # 1 retry on malformed structured JSON
                started = time.perf_counter()
                try:
                    resp = self.client.models.generate_content(
                        model=model_id,
                        contents=contents,
                        config=types.GenerateContentConfig(
                            system_instruction=system_prompt,
                            response_mime_type="application/json",
                            response_schema=TutorModelResponse,
                            temperature=0.4,
                        ),
                    )
                    latency_ms = int((time.perf_counter() - started) * 1000)
                    parsed = TutorModelResponse.model_validate_json(resp.text)
                    if not parsed.speech_segments:
                        parsed.speech_segments = [SpeechSegment(lang="en", text=parsed.reply_text)]
                    usage = getattr(resp, "usage_metadata", None)
                    prompt_tokens = int(getattr(usage, "prompt_token_count", 0) or 0)
                    output_tokens = int(getattr(usage, "candidates_token_count", 0) or 0)
                    return ProviderTurnResult(
                        response=parsed,
                        provider="gemini",
                        model=model_id,
                        prompt_tokens=prompt_tokens,
                        output_tokens=output_tokens,
                        latency_ms=latency_ms,
                        fallback_used=fallback_used,
                        status_code=200,
                    )
                except ValidationError as exc:
                    last_error = exc
                    logger.warning("Structured output validation failed on %s attempt %s", model_id, attempt + 1)
                    continue
                except Exception as exc:
                    last_error = exc
                    if self._is_rate_limit_error(exc):
                        logger.warning("Rate limit (429) on model %s; trying fallback if available.", model_id)
                        break
                    raise

        raise RuntimeError(f"All Gemini models failed or were rate-limited: {last_error}")

    def summarize_session(self, *, lesson_title: str, transcript_lines: list[str]) -> SessionSummaryOutput:
        if not transcript_lines:
            return SessionSummaryOutput(summary_text=f"Started lesson {lesson_title}.", key_takeaways=[])
        prompt = (
            f"Summarize this A1 tutoring session for '{lesson_title}' in 2-3 concise sentences "
            "noting concepts practiced and mistakes observed.\n\n" + "\n".join(transcript_lines[-20:])
        )
        resp = self.client.models.generate_content(
            model=self.settings.gemini_model,
            contents=prompt,
            config=types.GenerateContentConfig(
                response_mime_type="application/json",
                response_schema=SessionSummaryOutput,
                temperature=0.2,
            ),
        )
        return SessionSummaryOutput.model_validate_json(resp.text)


class MockLLMProvider(LLMProvider):
    """Deterministic zero-quota mock tutor for automated tests and offline UI dev."""

    def _detect_l1_errors(self, text: str) -> list[DetectedError]:
        lowered = text.lower().strip()
        errors: list[DetectedError] = []

        if re.search(r"\bi\s+(very\s+happy|student|teacher|iranian|brazilian|from\b)", lowered):
            errors.append(
                DetectedError(
                    category="grammar",
                    pattern_key="missing_to_be_am",
                    incorrect_span=text,
                    correct_form=re.sub(r"\bI\b", "I'm", text, count=1),
                    explanation_fa="در انگلیسی بعد از I همیشه فعل am (یا مخفف I'm) می‌آید؛ مثل فارسی حذف نمی‌شود.",
                    is_current_objective=True,
                )
            )
        if re.search(r"\bi\s+have\s+\d+\s+years", lowered):
            errors.append(
                DetectedError(
                    category="grammar",
                    pattern_key="age_with_have_instead_of_be",
                    incorrect_span=text,
                    correct_form=re.sub(r"\bI\s+have\b", "I'm", text, flags=re.IGNORECASE),
                    explanation_fa="برای گفتن سن در انگلیسی به جای have از am/is/are استفاده می‌کنیم (I'm 20 years old).",
                    is_current_objective=True,
                )
            )
        if re.search(r"\bbetween\b.*\band\s+i\b", lowered):
            errors.append(
                DetectedError(
                    category="grammar",
                    pattern_key="object_pronoun_me_after_prep",
                    incorrect_span=text,
                    correct_form=re.sub(r"\band\s+i\b", "and me", text, flags=re.IGNORECASE),
                    explanation_fa="بعد از حروف اضافه مثل between و next to باید از me استفاده کنیم، نه I.",
                    is_current_objective=True,
                )
            )
        if re.search(r"^\s*am\s+[a-z]+", lowered):
            errors.append(
                DetectedError(
                    category="grammar",
                    pattern_key="missing_subject_i_with_am",
                    incorrect_span=text,
                    correct_form=f"I'm {text.strip().split(None, 1)[-1]}",
                    explanation_fa="در انگلیسی فاعل I را نباید حذف کرد: به جای Am Spanish بگویید I'm Spanish.",
                    is_current_objective=True,
                )
            )
        return errors

    def generate_tutor_turn(
        self,
        *,
        system_prompt: str,
        history_messages: list[dict],
        learner_text: str | None = None,
        audio: AudioPayload | None = None,
        context_meta: dict | None = None,
    ) -> ProviderTurnResult:
        started = time.perf_counter()
        meta = context_meta or {}
        phase = meta.get("phase", "teaching")
        step = meta.get("micro_step_index", 0)
        lesson_title = meta.get("lesson_title", "Lesson")
        sample_dialogue = meta.get("sample_dialogue", "Hi! I'm Sara. I'm from Iran.")
        vocab_list = meta.get("vocab_words", ["Iranian", "from"])

        if audio is not None and not learner_text:
            transcript = "I'm from Iran."
            audio_quality = "clear"
        else:
            transcript = (learner_text or "").strip() or "[start]"
            audio_quality = "clear" if audio is not None else "text"

        if transcript == "[start]":
            reply = f"سلام! به درس «{lesson_title}» خوش آمدی. این مثال را ببین و تکرار کن: {sample_dialogue}"
            segments = [
                SpeechSegment(lang="fa", text=f"سلام! به درس {lesson_title} خوش آمدی. این مثال را ببین و تکرار کن:"),
                SpeechSegment(lang="en", text=sample_dialogue),
            ]
            evidence = StructuredTurnEvidence(
                transcript=transcript,
                audio_quality=audio_quality,
                is_correct=None,
                objective_step_completed=False,
                vocab_practiced=vocab_list[:2],
            )
        elif "coffee" in transcript.lower() or "قطع" in transcript:
            reply = "برای این موقعیت می‌توانی بگویی: Sorry, the sound cut out. حالا برگردیم به تمرین اصلی درس؛ با کلمات درس یک جمله درباره خودت بگو."
            segments = [
                SpeechSegment(lang="fa", text="برای این موقعیت می‌توانی بگویی:"),
                SpeechSegment(lang="en", text="Sorry, the sound cut out."),
                SpeechSegment(lang="fa", text="حالا برگردیم به تمرین اصلی درس؛ با کلمات درس یک جمله درباره خودت بگو."),
            ]
            evidence = StructuredTurnEvidence(
                transcript=transcript,
                audio_quality=audio_quality,
                is_correct=None,
                objective_step_completed=False,
                off_topic_turn=True,
            )
        else:
            errors = self._detect_l1_errors(transcript)
            if errors:
                err = errors[0]
                if phase == "micro_drill":
                    reply = f"دقت کن! {err.explanation_fa} بیایید همین را تمرین کنیم. بگو: {err.correct_form}"
                else:
                    reply = f"تلاش خوبی بود! نکته مهم: {err.explanation_fa} شکل درستش این است: {err.correct_form}. حالا دوباره تکرارش کن."
                segments = [
                    SpeechSegment(lang="fa", text=f"نکته مهم: {err.explanation_fa} شکل درستش این است:"),
                    SpeechSegment(lang="en", text=err.correct_form),
                    SpeechSegment(lang="fa", text="حالا دوباره تکرارش کن."),
                ]
                evidence = StructuredTurnEvidence(
                    transcript=transcript,
                    audio_quality=audio_quality,
                    is_correct=False,
                    objective_step_completed=False,
                    pronunciation_note_fa="تلفظ جملات کوتاه را با مکث طبیعی تمرین کن." if audio else None,
                    detected_errors=errors,
                    vocab_practiced=vocab_list[:2],
                )
            else:
                if step >= 2:
                    reply = f"عالی گفتی! جمله «{transcript}» کاملاً درست است. الان برای مرور بدون کمک (Cold-Recall Check) آماده‌ای!"
                    segments = [
                        SpeechSegment(lang="fa", text="عالی گفتی!"),
                        SpeechSegment(lang="en", text=transcript),
                        SpeechSegment(lang="fa", text="کاملاً درست است. الان برای چک تثبیت پایان درس آماده‌ای!"),
                    ]
                else:
                    reply = f"آفرین! «{transcript}» درست بود. حالا یک جمله شخصی دیگر با ساختار درس بساز."
                    segments = [
                        SpeechSegment(lang="fa", text="آفرین!"),
                        SpeechSegment(lang="en", text=transcript),
                        SpeechSegment(lang="fa", text="درست بود. حالا یک جمله شخصی دیگر با ساختار درس بساز."),
                    ]
                evidence = StructuredTurnEvidence(
                    transcript=transcript,
                    audio_quality=audio_quality,
                    is_correct=True,
                    objective_step_completed=True,
                    pronunciation_note_fa="ریتم و وضوح تلفظت خوب بود." if audio else None,
                    vocab_practiced=vocab_list[:2],
                )

        latency_ms = max(5, int((time.perf_counter() - started) * 1000))
        return ProviderTurnResult(
            response=TutorModelResponse(reply_text=reply, speech_segments=segments, evidence=evidence),
            provider="mock",
            model="mock-a1-tutor",
            prompt_tokens=650,
            output_tokens=140,
            latency_ms=latency_ms,
            fallback_used=False,
            status_code=200,
        )

    def summarize_session(self, *, lesson_title: str, transcript_lines: list[str]) -> SessionSummaryOutput:
        return SessionSummaryOutput(
            summary_text=f"Completed {len(transcript_lines)} turns on {lesson_title}; practiced core sentence patterns.",
            key_takeaways=[lesson_title],
        )


def build_llm_provider(settings: Settings | None = None) -> LLMProvider:
    """Factory returning Gemini or Mock provider according to configuration."""
    cfg = settings or get_settings()
    if cfg.llm_provider == "mock":
        return MockLLMProvider()
    if not cfg.gemini_api_key.strip():
        logger.warning("GEMINI_API_KEY not set in backend/.env; falling back to MockLLMProvider.")
        return MockLLMProvider()
    return GeminiLLMProvider(cfg)
