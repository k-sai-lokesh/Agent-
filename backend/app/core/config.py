"""Application settings, read from environment variables and the root .env file."""

from functools import lru_cache
from pathlib import Path

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

# backend/app/core/config.py -> repository root is three levels above `core`.
REPO_ROOT = Path(__file__).resolve().parents[3]
ROOT_ENV_FILE = REPO_ROOT / ".env"


class Settings(BaseSettings):
    # env_ignore_empty: "NAME=" in .env means "use the default".
    model_config = SettingsConfigDict(env_file=ROOT_ENV_FILE, extra="ignore", env_ignore_empty=True)

    app_name: str = "AgentIQ"
    app_version: str = "0.10.0"
    log_level: str = "INFO"
    database_url: str = "postgresql+psycopg://agentiq:agentiq@localhost:5432/agentiq"
    frontend_url: str = "http://localhost:5173"
    session_hours: int = 24
    # Set true wherever the site is served over HTTPS.
    cookie_secure: bool = False
    # Uploaded files are kept here. A relative path is relative to the repository root.
    storage_path: Path = Path("storage")
    max_upload_size: int = 20 * 1024 * 1024  # bytes
    max_datasets_per_user: int = 50
    max_document_size: int = 10 * 1024 * 1024  # bytes
    max_documents_per_user: int = 20
    max_reports_per_user: int = 100
    # Optional. With a key, questions can be read by Gemini. Never sent to the browser.
    llm_provider: str = ""  # empty or "gemini"; "none" switches it off
    gemini_api_key: SecretStr = SecretStr("")
    gemini_model: str = "gemini-3.8-flash"
    gemini_embedding_model: str = "gemini-embedding-001"

    @property
    def storage_root(self) -> Path:
        return (REPO_ROOT / self.storage_path).resolve()


@lru_cache
def get_settings() -> Settings:
    return Settings()
