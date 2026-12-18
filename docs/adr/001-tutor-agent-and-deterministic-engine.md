# ADR-001: Single Mode-Scoped Tutor Agent + Deterministic Pedagogical Engine

- **Status:** Accepted
- **Date:** 2026-12-17
- **Related Decisions:** `[D-09]`, `[D-10]`

## Context
LinguaAI needs to behave like a disciplined private tutor across distinct modes (`Teaching`, `Micro-Drill`, `Cold-Recall Check`, `Spaced Review`, `Free Practice`) while running within zero-cost Gemini API free-tier limits (`RPM`/`TPM`/`RPD`) and keeping mobile turn latency low.

## Decision
1. **Single Mode-Scoped Tutor Agent on the Hot Path:** Execute **one** LLM call per learner turn on the interactive Hot Path. Dynamically assemble the system prompt, curriculum slice, and allowed structured output schema according to the active pedagogical mode. Offload session summarization and deep memory consolidation to an end-of-session Cold Path call.
2. **AI Evaluates, Deterministic Engine Decides:** The LLM produces the learner-facing tutoring response plus typed `Structured Turn Evidence` (semantic/grammatical correctness, detected target errors, objective progress). A deterministic Python `Deterministic Pedagogical Engine` backed by SQLite authoritatively controls phase transitions, `Mistake Memory` recurrence counters, `Micro-Drill` triggers, `Mastery Gate` unlocking, and `Spaced Review` scheduling.

## Alternatives Considered
- **Multi-Agent Pipeline per Turn (Planner + Tutor + Examiner + Memory):** Rejected for MVP because 3–4 LLM calls per learner turn multiplies latency and exhausts free-tier rate limits prematurely.
- **Monolithic Prompt / Autonomous LLM Tool-Calling Authority:** Rejected because LLMs exhibit sycophancy under learner pressure, leak hints during unassisted checks, and make progression non-deterministic and difficult to unit-test.
- **Pure Rule-Based Evaluation:** Rejected because A1 spoken/written responses vary naturally and require semantic understanding.

## Consequences
- **Positive:** Predictable, unit-testable progression and `Mastery Gate` enforcement; minimal latency and API quota consumption; clean separation between teaching and unassisted evaluation.
- **Negative / Tradeoffs:** Requires careful schema design for `Structured Turn Evidence` and prompt discipline per mode; edge-case false positives/negatives in LLM evidence extraction must be monitored through automated evaluations.
