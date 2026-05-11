"""
Environment-driven configuration via pydantic-settings.
All values loaded from .env file or environment variables.
"""

from pathlib import Path
from typing import List

# pyrefly: ignore [missing-import]
from pydantic import field_validator
from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    # --- Telegram API ---
    API_ID: int
    API_HASH: str
    BOT_TOKEN: str

    # --- Authorization ---
    AUTHORIZED_USERS: List[int] = []

    # --- Paths ---
    DATA_DIR: Path = Path("./data")
    LOG_DIR: Path = Path("./logs")

    # --- Job Limits ---
    JOB_TTL_SECONDS: int = 3600          # 1 hour
    MAX_JOB_SIZE_MB: int = 4096          # 4 GB
    MAX_UPLOAD_SIZE_MB: int = 2048       # 2 GB (Telegram limit)
    MAX_CONCURRENT_JOBS: int = 1         # per user

    # --- Cleanup ---
    CLEANUP_INTERVAL_SECONDS: int = 300  # 5 minutes
    DONE_CLEANUP_SECONDS: int = 600      # 10 minutes
    FAILED_CLEANUP_SECONDS: int = 1800   # 30 minutes

    # --- Multipart ---
    MULTIPART_IDLE_TIMEOUT: int = 300    # 5 minutes wait for parts

    # --- 7z ---
    SEVENZ_PATH: str = "7z"

    @field_validator("AUTHORIZED_USERS", mode="before")
    @classmethod
    def parse_authorized_users(cls, v):
        if isinstance(v, str):
            return [int(uid.strip()) for uid in v.split(",") if uid.strip()]
        return v

    @field_validator("DATA_DIR", "LOG_DIR", mode="before")
    @classmethod
    def resolve_path(cls, v):
        return Path(v).resolve()

    model_config = {
        "env_file": ".env",
        "env_file_encoding": "utf-8",
        "case_sensitive": True,
    }


settings = Settings()
