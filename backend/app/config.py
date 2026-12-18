"""Application settings loaded from backend/.env without exposing secrets."""

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    """Typed runtime configuration for the LinguaAI FastAPI backend."""

    model_config = SettingsConfigDict(
        env_file=str(BACKEND_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "LinguaAI API"
    app_env: str = "development"
    database_url: str = f"sqlite:///{(BACKEND_DIR / 'linguaai.db').as_posix()}"
    auth_secret: str = "local-dev-secret-change-me"
    cors_origins: str = "*"

    # AI Provider & Model Routing (ADR-002)
    llm_provider: Literal["gemini", "mock"] = "gemini"
    gemini_api_key: str = Field(default="", repr=False)
    gemini_model: str = "gemini-4-hydrogen"
    gemini_fallback_models: str = "gemini-3.8-flash,gemini-3.5-flash-lite"

    # Pedagogical & Context Limits (D-06, D-07, D-08, D-14)
    max_sliding_window_turns: int = 10
    mastery_threshold: float = 0.75
    recurrence_drill_threshold: int = 2
    max_side_track_turns: int = 2
    max_audio_bytes: int = 15 * 1024 * 1024  # under Gemini 20MB inline cap

    @property
    def fallback_model_list(self) -> list[str]:
        """Return ordered fallback model IDs excluding blanks."""
        return [m.strip() for m in self.gemini_fallback_models.split(",") if m.strip()]

    @property
    def cors_origin_list(self) -> list[str]:
        """Return parsed CORS origins list."""
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    """Return cached settings instance."""
    return Settings()
