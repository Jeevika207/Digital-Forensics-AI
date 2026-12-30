"""Application configuration loaded from environment variables and .env file."""

from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict


BACKEND_ROOT = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(BACKEND_ROOT / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "ForenSight AI"
    app_env: str = "local-demo"
    host: str = "127.0.0.1"
    port: int = 8000
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"
    max_upload_mb: int = 100

    database_url: str = f"sqlite:///{(BACKEND_ROOT / 'storage' / 'forensight.db').as_posix()}"

    key_dir: str = str(BACKEND_ROOT / "keys")
    master_key_file: str = str(BACKEND_ROOT / "keys" / "master.key")
    forensight_master_key_b64: str | None = None

    evidence_storage_dir: str = str(BACKEND_ROOT / "storage" / "encrypted_evidence")
    artifacts_dir: str = str(BACKEND_ROOT / "storage" / "artifacts")
    temp_dir: str = str(BACKEND_ROOT / "storage" / "tmp")
    reports_dir: str = str(BACKEND_ROOT / "storage" / "reports")

    default_investigator_name: str = "Dr. Elena Vance"
    default_investigator_role: str = "Lead Digital Forensics Investigator"

    def resolve_path(self, raw: str) -> Path:
        p = Path(raw)
        if not p.is_absolute():
            p = (BACKEND_ROOT / p).resolve()
        return p

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def max_upload_bytes(self) -> int:
        return self.max_upload_mb * 1024 * 1024

    def ensure_directories(self) -> None:
        for attr in ("key_dir", "evidence_storage_dir", "artifacts_dir", "temp_dir", "reports_dir"):
            self.resolve_path(getattr(self, attr)).mkdir(parents=True, exist_ok=True)
        # Ensure parent directory of sqlite DB exists
        if self.database_url.startswith("sqlite:///"):
            db_path_str = self.database_url.replace("sqlite:///", "", 1)
            db_path = Path(db_path_str)
            if not db_path.is_absolute():
                db_path = (BACKEND_ROOT / db_path).resolve()
            db_path.parent.mkdir(parents=True, exist_ok=True)

    @property
    def normalized_database_url(self) -> str:
        if self.database_url.startswith("sqlite:///"):
            db_path_str = self.database_url.replace("sqlite:///", "", 1)
            db_path = Path(db_path_str)
            if not db_path.is_absolute():
                db_path = (BACKEND_ROOT / db_path).resolve()
            return f"sqlite:///{db_path.as_posix()}"
        return self.database_url


@lru_cache
def get_settings() -> Settings:
    settings = Settings()
    # Allow explicit runtime override via env var without re-parsing stale cache
    if os.getenv("FORENSIGHT_TEST_MODE") == "1":
        settings = Settings()
    settings.ensure_directories()
    return settings
