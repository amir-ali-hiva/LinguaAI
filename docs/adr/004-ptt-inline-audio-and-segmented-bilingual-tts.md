# ADR-004: PTT Inline Multimodal Audio Input & Segmented Bilingual Expo Speech Output

- **Status:** Accepted
- **Date:** 2026-12-17
- **Related Decisions:** `[D-04]`, `[D-16]`, `[D-17]`

## Context
The MVP requires voice + text interaction at zero additional API/infra cost on Android and iOS, without `ffmpeg` installed locally, while handling bilingual Persian+English output cleanly and respecting Gemini's audio limits (`32 tokens/sec`, `20 MB` inline limit) and pronunciation assessment capabilities.

## Decision
1. **PTT Inline Audio Input via `SpeechInputAdapter`:** Mobile records `.m4a` (`audio/m4a`) / `.wav` Push-to-Talk clips, pre-filters silence/short taps (`<0.6s` or low amplitude), and sends audio inline to Gemini for single-turn understanding. Raw audio is deleted immediately after turn processing (`Ephemeral Audio Processing`), storing only the extracted transcript in `Sliding Window Context` and displaying it to the learner with a retry/correction option. Pronunciation feedback is strictly qualitative (no fabricated numeric phoneme scores).
2. **Segmented Bilingual TTS via `Expo Speech`:** Backend returns `speech_segments` (`[{lang: "fa"|"en", text, audio_url?}]`) so the mobile client never passes mixed Persian+English strings to a single TTS call. English segments support `0.75x`/`1.0x` replay and immediate stop on PTT tap; Persian segments play only if an on-device `fa-IR` voice is detected (text fallback otherwise).

## Alternatives Considered
- **Separate STT (Whisper) + Text LLM in MVP:** Rejected because it doubles turn latency, requires GPU/paid API or `ffmpeg`, and strips raw acoustic pronunciation cues from the tutor.
- **Full-Duplex Live Streaming / Cloud Neural TTS:** Rejected for MVP due to WebSocket/barge-in complexity, billing requirements, and regional availability constraints.

## Consequences
- **Positive:** Zero-cost audio I/O, no `ffmpeg` dependency, single-call Hot Path latency, clean bilingual voice separation, and seamless Phase-2 upgrade path via `SpeechInputAdapter` and optional `audio_url`.
- **Negative / Tradeoffs:** Turn-based PTT interaction rather than live phone-call interruption; on-device `Expo Speech` prosody varies by handset.
