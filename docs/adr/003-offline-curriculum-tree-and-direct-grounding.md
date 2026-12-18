# ADR-003: Offline Multimodal Curriculum Ingestion & Direct Lesson Slice Grounding

- **Status:** Accepted
- **Date:** 2026-12-17
- **Related Decisions:** `[D-02]`, `[D-04]`, `[D-13]`, `[D-15]`

## Context
Inspecting `SB_Evolve-1.pdf` (~24.97 MB) revealed ~178 pages and ~179 image objects with only 3 font objects, confirming it is image-based/scanned. Local CLI tools (`pdftotext`, `tesseract`, `ffmpeg`) are absent, and arbitrary PDF/RAG chunk retrieval fragments linear textbook prerequisites and objectives.

## Decision
1. **One-Time Offline Multimodal Extraction:** For MVP (`Units 1–2` of `SB_Evolve-1.pdf`), run a one-time offline extraction script using multimodal page-image understanding into a human-verified **Structured Curriculum Tree** (`Book -> Unit -> Lesson -> Prerequisites, Objectives, Vocabulary, Grammar, Dialogues, Check Items`) persisted in SQLite.
2. **Direct `Lesson Slice` Grounding (No RAG in MVP):** At runtime, inject only the active lesson's verified `Lesson Slice` (~800–1,200 tokens) directly into the prompt instead of deploying embeddings or a Vector DB.
3. **Copyright Boundary:** Restrict `SB_Evolve-1.pdf` strictly to private R&D testing; replace with original or licensed curriculum content before public release.

## Alternatives Considered
- **Full-Book OCR + Vector DB RAG Pipeline:** Rejected for MVP due to layout/OCR fragility on multi-column visual textbooks, broken lesson ordering in chunk retrieval, and scope mismatch with a 1–2 unit Vertical Slice.
- **Sending Raw PDF Pages per Chat Session:** Rejected due to massive token/TPM waste and inability for the `Deterministic Pedagogical Engine` to track structured objectives.

## Consequences
- **Positive:** 100% deterministic prerequisite/objective tracking, high grounding accuracy, zero Vector DB/OCR infra in MVP, low token footprint.
- **Negative / Tradeoffs:** Adding more units or arbitrary user-uploaded books requires building a verified automated ingestion workflow in Phase 2.
