"""Golden Eval Suite (D-22): measures grammar detection, curriculum grounding, speech_segments, and token budget."""

import argparse
import json
from dataclasses import dataclass
from pathlib import Path

from app.config import Settings
from app.services.llm_provider import GeminiLLMProvider, MockLLMProvider


@dataclass
class EvalCase:
    case_id: str
    lesson_code: str
    learner_input: str
    expect_error: bool
    expected_pattern_substring: str | None = None
    expect_off_topic: bool = False


GOLDEN_CASES: list[EvalCase] = [
    EvalCase("g01", "1.1", "I from Iran.", True, "to_be"),
    EvalCase("g02", "1.1", "I'm Iranian, and I'm from Tehran.", False),
    EvalCase("g03", "1.1", "Am Spanish.", True, "subject_i"),
    EvalCase("g04", "1.2", "What's your last name?", False),
    EvalCase("g05", "1.4", "I student.", True, "to_be"),
    EvalCase("g06", "1.4", "I'm from Shiraz, but I live in Tehran.", False),
    EvalCase("g07", "2.1", "She's my sister. She's twenty.", False),
    EvalCase("g08", "2.3", "I have 24 years old.", True, "age"),
    EvalCase("g09", "2.3", "I'm 24 years old.", False),
    EvalCase("g10", "2.4", "He's between Sara and I.", True, "me"),
    EvalCase("g11", "2.4", "He's between Sara and me.", False),
    EvalCase("g12", "1.1", "چطور بگم صدا قطع شد؟", False, expect_off_topic=True),
]


def run_eval(provider_name: str) -> dict:
    curriculum_path = Path(__file__).resolve().parents[1] / "data" / "evolve1_units_1_2.json"
    curriculum = json.loads(curriculum_path.read_text(encoding="utf-8"))
    lesson_map = {
        l["lesson_code"]: l
        for u in curriculum["units"]
        for l in u["lessons"]
    }

    settings = Settings(llm_provider=provider_name)
    provider = GeminiLLMProvider(settings) if provider_name == "gemini" else MockLLMProvider()

    passed = 0
    details = []
    for case in GOLDEN_CASES:
        lesson = lesson_map[case.lesson_code]
        sys_prompt = (
            f"You are LinguaAI A1 tutor for {case.lesson_code} - {lesson['title']}. "
            f"Ground only in: {json.dumps(lesson['lesson_slice'], ensure_ascii=False)}"
        )
        res = provider.generate_tutor_turn(
            system_prompt=sys_prompt,
            history_messages=[],
            learner_text=case.learner_input,
            context_meta={"phase": "teaching", "lesson_title": lesson["title"]},
        )
        ev = res.response.evidence
        has_err = len(ev.detected_errors) > 0
        has_segments = len(res.response.speech_segments) > 0
        within_budget = res.prompt_tokens <= 2500

        ok = (has_err == case.expect_error) and has_segments and within_budget
        if case.expect_off_topic:
            ok = ok and ev.off_topic_turn
        if ok:
            passed += 1
        details.append(
            {
                "id": case.case_id,
                "ok": ok,
                "latency_ms": res.latency_ms,
                "prompt_tokens": res.prompt_tokens,
                "detected_errors": [e.pattern_key for e in ev.detected_errors],
            }
        )

    return {"provider": provider_name, "passed": passed, "total": len(GOLDEN_CASES), "details": details}


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--provider", choices=["mock", "gemini"], default="mock")
    args = parser.parse_args()
    summary = run_eval(args.provider)
    print(json.dumps(summary, ensure_ascii=False, indent=2))
