from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="TODA_", env_file=".env", extra="ignore")

    app_name: str = "TODA"
    database_url: str = "sqlite:///./storage/toda.sqlite3"
    sources_file: Path = Path("storage/sources.json")
    automation_enabled: bool = False
    automation_pause_file: Path = Path("storage/automation.pause")
    automation_lock_file: Path = Path("storage/automation.lock")
    automation_max_sources: int = Field(default=5, ge=1, le=20)
    automation_learning_enabled: bool = False
