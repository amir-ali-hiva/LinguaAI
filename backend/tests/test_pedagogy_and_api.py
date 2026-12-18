"""Comprehensive backend tests for LinguaAI MVP (runs with zero Gemini quota)."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

from app.config import Settings
from app.database import Base, get_db
from app.main import app, get_llm_provider
from app.models import MistakeMemory, SessionTurn
from app.schemas import SpeechSegment, StructuredTurnEvidence, TutorModelResponse
from app.services.curriculum_loader import seed_curriculum
from app.services.llm_provider import GeminiLLMProvider, MockLLMProvider


@pytest.fixture()
def client(tmp_path: Path):
    db_file = tmp_path / "test_linguaai.db"
    test_engine = create_engine(f"sqlite:///{db_file.as_posix()}", connect_args={"check_same_thread": False})
    TestingSessionLocal = sessionmaker(bind=test_engine, autoflush=False, autocommit=False, expire_on_commit=False)
    Base.metadata.create_all(bind=test_engine)

    with TestingSessionLocal() as db:
        seed_curriculum(db)

    def override_get_db():
        db = TestingSessionLocal()
        try:
            yield db
        finally:
            db.close()

    mock_provider = MockLLMProvider()
    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_llm_provider] = lambda: mock_provider
    app.state.TestingSessionLocal = TestingSessionLocal

    with TestClient(app) as c:
        yield c

    app.dependency_overrides.clear()
    test_engine.dispose()


def _register_and_auth(client: TestClient, username: str = "sara_test") -> dict[str, str]:
    res = client.post(
        "/auth/register",
        json={"username": username, "display_name": "سارا", "password": "secret123"},
    )
    assert res.status_code == 201
    token = res.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def test_health_never_exposes_api_key(client: TestClient):
    res = client.get("/health")
    assert res.status_code == 200
    body = res.json()
    assert body["status"] == "ok"
    assert "gemini_api_key" not in body


def test_curriculum_seeded_units_1_and_2(client: TestClient):
    headers = _register_and_auth(client)
    res = client.get("/curriculum", headers=headers)
    assert res.status_code == 200
    data = res.json()
    assert data["book_slug"] == "evolve-1"
    assert len(data["units"]) == 2
    assert len(data["units"][0]["lessons"]) == 5
    assert len(data["units"][1]["lessons"]) == 5
    assert data["units"][0]["lessons"][0]["status"] == "unlocked"
    assert data["units"][0]["lessons"][1]["status"] == "locked"


def test_micro_ppp_progression_and_mastery_gate(client: TestClient):
    headers = _register_and_auth(client, "ali_mastery")

    # Cannot open locked lesson 1.2 before passing 1.1
    locked_res = client.post("/sessions", json={"lesson_code": "1.2", "mode": "teaching"}, headers=headers)
    assert locked_res.status_code == 403

    sess_res = client.post("/sessions", json={"lesson_code": "1.1", "mode": "teaching"}, headers=headers)
    assert sess_res.status_code == 201
    sid = sess_res.json()["id"]

    # 3 successful turns advance micro_step_index -> 3 (ready_for_cold_recall)
    for sentence in ["I'm from Iran.", "I'm Iranian.", "Are you from Brazil?"]:
        turn = client.post(f"/sessions/{sid}/turns", json={"text": sentence}, headers=headers)
        assert turn.status_code == 200
        payload = turn.json()
        assert any(seg["lang"] == "en" for seg in payload["speech_segments"])
        assert any(seg["lang"] == "fa" for seg in payload["speech_segments"])

    assert payload["ready_for_cold_recall"] is True

    # Failing Cold-Recall Check (<75%) keeps 1.2 locked and moves to micro_drill
    fail_check = client.post(
        "/assessments/1.1/cold-recall",
        json={"answers": [{"item_id": "1.1-q1", "answer": "wrong"}, {"item_id": "1.1-q2", "answer": "wrong"}]},
        headers=headers,
    )
    assert fail_check.status_code == 200
    assert fail_check.json()["passed"] is False

    # Passing Cold-Recall Check (>=75%) unlocks lesson 1.2
    pass_check = client.post(
        "/assessments/1.1/cold-recall",
        json={
            "answers": [
                {"item_id": "1.1-q1", "answer": "I'm Iranian, and I'm from Tehran."},
                {"item_id": "1.1-q2", "answer": "Are you from Mexico?"},
                {"item_id": "1.1-q3", "answer": "Yes, I am."},
                {"item_id": "1.1-q4", "answer": "I'm Spanish."},
            ]
        },
        headers=headers,
    )
    assert pass_check.status_code == 200
    assert pass_check.json()["passed"] is True
    assert pass_check.json()["unlocked_next_lesson_code"] == "1.2"


def test_recurrence_escalation_and_user_memory_override(client: TestClient):
    headers = _register_and_auth(client, "reza_drill")
    sid = client.post("/sessions", json={"lesson_code": "1.1", "mode": "teaching"}, headers=headers).json()["id"]

    # Repeat classic Persian interference error twice -> escalates to micro_drill
    t1 = client.post(f"/sessions/{sid}/turns", json={"text": "I student"}, headers=headers).json()
    assert t1["escalated_mistake"] is None
    assert t1["current_phase"] == "teaching"

    t2 = client.post(f"/sessions/{sid}/turns", json={"text": "I student"}, headers=headers).json()
    assert t2["escalated_mistake"] == "missing_to_be_am"
    assert t2["current_phase"] == "micro_drill"

    mistakes = client.get("/memory/mistakes", headers=headers).json()
    assert len(mistakes) == 1
    assert mistakes[0]["occurrence_count"] == 2
    assert mistakes[0]["status"] == "escalated"

    # Learner dismisses mistake via User Memory Override
    patch = client.patch(f"/memory/mistakes/{mistakes[0]['id']}", json={"status": "dismissed"}, headers=headers)
    assert patch.status_code == 200
    assert client.get("/memory/mistakes", headers=headers).json() == []


def test_ptt_audio_turn_ephemeral_and_multi_learner_isolation(client: TestClient):
    headers_a = _register_and_auth(client, "user_a")
    headers_b = _register_and_auth(client, "user_b")

    sid = client.post("/sessions", json={"lesson_code": "1.1", "mode": "teaching"}, headers=headers_a).json()["id"]

    # Reject unsupported MIME
    bad_audio = client.post(
        f"/sessions/{sid}/turns",
        files={"audio": ("bad.xyz", b"1234", "application/octet-stream")},
        data={"duration_seconds": "1.5"},
        headers=headers_a,
    )
    assert bad_audio.status_code == 400

    # Valid .m4a inline upload
    ok_audio = client.post(
        f"/sessions/{sid}/turns",
        files={"audio": ("turn.m4a", b"fake-m4a-bytes", "audio/m4a")},
        data={"duration_seconds": "2.4"},
        headers=headers_a,
    )
    assert ok_audio.status_code == 200
    res = ok_audio.json()
    assert res["audio_quality"] == "clear"
    assert res["learner_transcript"] == "I'm from Iran."

    # Learner B cannot access Learner A's session
    forbidden = client.get(f"/sessions/{sid}", headers=headers_b)
    assert forbidden.status_code == 404

    # Verify DB stored transcript text only, no raw audio blobs
    with app.state.TestingSessionLocal() as db:
        turns = db.scalars(select(SessionTurn).where(SessionTurn.session_id == sid)).all()
        assert any(t.input_mode == "audio" and t.transcript_text == "I'm from Iran." for t in turns)

    # End session triggers Cold Path summary & check usage stats
    end_res = client.post(f"/sessions/{sid}/end", headers=headers_a)
    assert end_res.status_code == 200
    assert "summary_text" in end_res.json()

    stats = client.get("/stats/usage", headers=headers_a).json()
    assert stats["total_requests"] >= 2


def test_calibration_and_challenge_check(client: TestClient):
    headers = _register_and_auth(client, "mina_cal")
    cal = client.post(
        "/calibration/submit",
        json={
            "familiarity_self_rating": "knows_basics",
            "answers": [{"question_id": "c1", "answer": "I'm Mina"}, {"question_id": "c2", "answer": "What's your name?"}],
        },
        headers=headers,
    )
    assert cal.status_code == 200
    assert cal.json()["recommended_lesson_code"] == "1.2"

    # Skip ahead to 1.3 via Challenge Check on 1.2
    challenge = client.post(
        "/assessments/1.2/challenge",
        json={"answers": [{"item_id": "1.1-q1", "answer": "I'm Iranian, from Tehran."}, {"item_id": "1.1-q2", "answer": "Are you from Mexico?"}, {"item_id": "1.1-q3", "answer": "Yes, I am."}]},
        headers=headers,
    )
    assert challenge.status_code == 200


def test_gemini_provider_429_fallback():
    settings = Settings(
        llm_provider="gemini",
        gemini_api_key="dummy-test-key",
        gemini_model="gemini-4-hydrogen",
        gemini_fallback_models="gemini-3.8-flash",
    )
    provider = GeminiLLMProvider(settings)

    sample_json = TutorModelResponse(
        reply_text="آفرین! عالی بود.",
        speech_segments=[SpeechSegment(lang="fa", text="آفرین!"), SpeechSegment(lang="en", text="Good job.")],
        evidence=StructuredTurnEvidence(transcript="I'm from Iran.", audio_quality="text", is_correct=True),
    ).model_dump_json()

    calls: list[str] = []

    def fake_generate_content(*, model, contents, config):
        calls.append(model)
        if model == "gemini-4-hydrogen":
            raise RuntimeError("429 RESOURCE_EXHAUSTED")
        return SimpleNamespace(
            text=sample_json,
            usage_metadata=SimpleNamespace(prompt_token_count=700, candidates_token_count=120),
        )

    provider.client = SimpleNamespace(models=SimpleNamespace(generate_content=fake_generate_content))
    out = provider.generate_tutor_turn(system_prompt="test", history_messages=[], learner_text="I'm from Iran.")
    assert calls == ["gemini-4-hydrogen", "gemini-3.8-flash"]
    assert out.fallback_used is True
    assert out.model == "gemini-3.8-flash"
    assert out.prompt_tokens == 700
