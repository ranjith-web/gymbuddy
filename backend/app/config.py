from pathlib import Path
from typing import Literal, Optional

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

REPO_ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="GYMBUDDY_", env_file=REPO_ROOT / ".env", extra="ignore")

    db_url: str = f"sqlite:///{REPO_ROOT / 'gymbuddy.db'}"
    data_dir: Path = REPO_ROOT / "data"
    chroma_dir: Path = REPO_ROOT / "chroma"
    embedding_model: str = "BAAI/bge-small-en-v1.5"

    # Claude picks exercises from the filtered, vector-ranked candidates.
    # Without credentials the plan falls back to the vector ranking alone.
    anthropic_api_key: Optional[str] = Field(default=None, validation_alias="ANTHROPIC_API_KEY")
    model: str = "claude-sonnet-5-5"
    effort: Literal["low", "medium", "high", "xhigh", "max"] = "medium"
    # Off by default so plans cost nothing; set GYMBUDDY_USE_CLAUDE=true to opt in.
    use_claude: bool = False
    # How many vector-ranked candidates per slot Claude gets to choose from.
    candidates_per_slot: int = 8


settings = Settings()
