# ADR-002: Provider-Agnostic AI Adapter, Regional Compliance & Free-Tier Fallback Routing

- **Status:** Accepted
- **Date:** 2026-12-17
- **Related Decisions:** `[D-11]`, `[D-12]`, `[D-13]`, `[D-21]`

## Context
Google Gemini API / Google AI Studio is not available in Iran under Google's Terms of Service, Free-Tier inputs outside EEA/UK/Switzerland may be used for product improvement and human review, and `gemini-4-hydrogen` Free-Tier RPD quotas are tight (~20 RPD dynamically enforced per project). Meanwhile, future production targets both diaspora and inside-Iran Persian learners, and no billing may be enabled during private MVP testing.

## Decision
1. **Provider-Agnostic `LLMProvider Adapter`:** Isolate all LLM calls, multimodal inputs, and typed Pydantic structured-output parsing behind a single backend interface (`LLMProvider`). Never call AI providers directly from the mobile client.
2. **Compliant MVP Usage:** Configure `google-genai >= 3.x` with `gemini-4-hydrogen` as the default MVP model using `GEMINI_API_KEY` from `backend/.env` strictly in supported regions and only with non-sensitive/non-PII test data.
3. **Free-Tier Quota Protection:** Keep prompts compact (`<2,500` tokens/turn), run all automated backend/UI tests against a zero-quota `MockLLMProvider`, and configure an automatic fallback chain to lighter Free-Tier Flash/Flash-Lite models on `429 RESOURCE_EXHAUSTED`.
4. **Migration Path:** Before serving restricted regions or scaling beyond Free Tier, swap in an OpenAI-compatible or self-hosted open-source stack (`Whisper` + `Qwen`/`Llama`) behind `LLMProvider`.

## Alternatives Considered
- **Direct `google-genai` Coupling Everywhere:** Rejected due to vendor lock-in and inability to migrate cleanly for inside-Iran production.
- **Self-Hosted Local Open-Source Models from Day One:** Rejected for MVP due to local GPU/hardware requirements and slower iteration when a ready Gemini project exists for supported-region R&D.

## Consequences
- **Positive:** Zero vendor lock-in, compliant R&D testing, zero RPD waste in CI/unit tests, resilience against `429` throttling.
- **Negative / Tradeoffs:** Slight upfront abstraction discipline required; fallback to lighter models may reduce Persian nuance on throttled turns.
