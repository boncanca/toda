from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="TODA_", env_file=".env", extra="ignore")

    app_name: str = "TODA"
    database_url: str = "sqlite:///./storage/toda.sqlite3"
    sources_file: Path = Path("storage/sources.json")
