"""Application configuration loaded from environment / .env."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

PROJECT_ROOT = Path(__file__).resolve().parent.parent
POLICIES_DIR = PROJECT_ROOT / "data" / "policies"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=PROJECT_ROOT / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # API Provider (OpenRouter preferred, direct OpenAI supported as fallback)
    openrouter_api_key: str | None = None
    openai_api_key: str | None = None
    openai_base_url: str | None = None

    # Models
    openai_chat_model: str = "gpt-4o-mini"
    openai_guardrail_model: str = "gpt-4o-mini"
    openai_embedding_model: str = "text-embedding-3-small"
    openai_stt_model: str = "whisper-1"
    openai_tts_model: str = "tts-1"
    openai_tts_voice: str = "alloy"

    # PostgreSQL
    postgres_db: str = "helpdesk"
    postgres_user: str = "helpdesk"
    postgres_password: str = "helpdesk_pass"
    database_url: str = "postgresql://helpdesk:helpdesk_pass@localhost:5432/helpdesk"

    # Qdrant
    qdrant_url: str = "http://localhost:6333"
    qdrant_collection: str = "hr_it_policies"
    rag_top_k: int = 4
    rag_min_score: float = 0.35

    # MCP Server
    mcp_server_command: str = "python"

    # Optional monday.com Integration
    monday_api_key: str | None = None
    monday_board_id: str | None = None

    # Logging
    log_level: str = "INFO"

    @property
    def is_openrouter(self) -> bool:
        if self.openai_base_url and "openrouter.ai" in self.openai_base_url:
            return True
        if self.openrouter_api_key and not self.openai_api_key:
            return True
        return False

    @property
    def llm_api_key(self) -> str:
        key = self.openrouter_api_key or self.openai_api_key
        if not key:
            raise ValueError(
                "Missing API key: set OPENROUTER_API_KEY (or OPENAI_API_KEY) in .env."
            )
        return key

    @property
    def effective_base_url(self) -> str | None:
        if self.openai_base_url:
            return self.openai_base_url
        if self.is_openrouter:
            return "https://openrouter.ai/api/v1"
        return None

    def resolve_model(self, model_name: str) -> str:
        """Prefix bare OpenAI model names with `openai/` when routing via OpenRouter."""
        if self.is_openrouter and "/" not in model_name:
            return f"openai/{model_name}"
        return model_name

    @property
    def embedding_model(self) -> str:
        return self.resolve_model(self.openai_embedding_model)

    @property
    def chat_model(self) -> str:
        return self.resolve_model(self.openai_chat_model)

    @property
    def guardrail_model(self) -> str:
        return self.resolve_model(self.openai_guardrail_model)

    @property
    def stt_model(self) -> str:
        return self.resolve_model(self.openai_stt_model)

    @property
    def tts_model(self) -> str:
        # OpenRouter does not host openai/tts-1; auto-map bare OpenAI TTS defaults
        # to a verified OpenRouter MP3 TTS model while keeping direct OpenAI untouched.
        if self.is_openrouter and self.openai_tts_model in {
            "tts-1",
            "openai/tts-1",
            "gpt-4o-mini-tts",
            "openai/gpt-4o-mini-tts",
        }:
            return "mistralai/voxtral-mini-tts-3-1"
        return self.resolve_model(self.openai_tts_model)

    @property
    def tts_voice(self) -> str:
        if (
            self.is_openrouter
            and self.tts_model == "mistralai/voxtral-mini-tts-3-1"
            and self.openai_tts_voice in {"alloy", "echo", "fable", "onyx", "nova", "shimmer"}
        ):
            return "en_paul_neutral"
        return self.openai_tts_voice


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
