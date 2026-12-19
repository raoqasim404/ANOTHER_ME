"""Central configuration for MATE. Loads from .env, sane offline defaults."""
from __future__ import annotations

from pathlib import Path

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_prefix="", extra="ignore")

    # Brain
    mate_brain_backend: str = "ollama"  # ollama | openjarvis
    ollama_host: str = "http://localhost:11434"
    openjarvis_base_url: str = "http://127.0.0.1:8010/v1"
    openjarvis_api_key: str = ""
    mate_primary_model: str = "qwen3:8b"
    mate_fast_model: str = "qwen3:4b"
    mate_num_ctx: int = 8192
    # Qwen3 thinking is useful for hard agent tasks, but wastes time on routine chat.
    # This is sent to Ollama's native /api/chat endpoint, which supports think=false.
    mate_think: bool = False

    @field_validator("mate_brain_backend")
    @classmethod
    def validate_brain_backend(cls, value: str) -> str:
        normalized = value.strip().lower()
        if normalized not in {"ollama", "openjarvis"}:
            raise ValueError("MATE_BRAIN_BACKEND must be 'ollama' or 'openjarvis'")
        return normalized

    # Cloud fallback (optional)
    openai_api_key: str = ""
    mate_cloud_model: str = "gpt-4o-mini"

    # Identity
    mate_name: str = "Mate"
    mate_user_name: str = "Rao Qasim"
    mate_user_email: str = ""

    # Voice
    mate_voice_enabled: bool = True
    mate_wake_word: str = "DADDY'S HOME"
    mate_stt_model: str = "small"
    mate_tts_engine: str = "browser"
    mate_tts_voice: str = "en_US-lessac-medium"

    # Memory
    mate_data_dir: str = "./data"
    mate_memory_db: str = "./data/mate.db"

    # Server
    mate_host: str = "127.0.0.1"
    mate_port: int = 8000
    mate_mcp_servers_file: str = ""

    # Integrations
    github_token: str = ""
    gmail_credentials_file: str = "./credentials.json"
    google_drive_enabled: bool = False
    dropbox_token: str = ""
    linear_api_key: str = ""
    supabase_url: str = ""
    supabase_key: str = ""
    vercel_token: str = ""

    mate_require_approval: str = "shell,github_push,mail_send,whatsapp_send,browser_post"

    @property
    def approval_tools(self) -> set[str]:
        return {t.strip() for t in self.mate_require_approval.split(",") if t.strip()}

    @property
    def data_path(self) -> Path:
        return Path(self.mate_data_dir)

    @property
    def has_cloud_key(self) -> bool:
        # The current fallback adapter speaks the OpenAI-compatible API only.
        return bool(self.openai_api_key)


settings = Settings()
