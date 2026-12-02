from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

REPO_ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="GYMBUDDY_", env_file=REPO_ROOT / ".env", extra="ignore")

    db_url: str = f"sqlite:///{REPO_ROOT / 'gymbuddy.db'}"
    data_dir: Path = REPO_ROOT / "data"
    chroma_dir: Path = REPO_ROOT / "chroma"
    model: str = "claude-sonnet-5-5"


settings = Settings()
