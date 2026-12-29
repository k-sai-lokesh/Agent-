"""Application settings, read from environment variables and the root .env file."""

from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

# backend/app/core/config.py -> repository root is three levels above `core`.
REPO_ROOT = Path(__file__).resolve().parents[3]
ROOT_ENV_FILE = REPO_ROOT / ".env"


class Settings(BaseSettings):
    # env_ignore_empty: "NAME=" in .env means "use the default".
    model_config = SettingsConfigDict(env_file=ROOT_ENV_FILE, extra="ignore", env_ignore_empty=True)

    app_name: str = "AgentIQ"
    app_version: str = "0.4.0"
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

    @property
    def storage_root(self) -> Path:
        return (REPO_ROOT / self.storage_path).resolve()


@lru_cache
def get_settings() -> Settings:
    return Settings()
