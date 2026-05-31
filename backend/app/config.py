"""Application configuration with environment-based settings."""

from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "BuckWise API"
    app_version: str = "1.0.0"
    debug: bool = False

    database_url: str = "sqlite:///./data/buckwise.db"

    cors_origins: list[str] = ["http://localhost:8501", "http://127.0.0.1:8501"]

    api_base_url: str = "http://127.0.0.1:8000"
    default_currency: str = "USD"

    # OCR (optional — install Tesseract for image receipts)
    tesseract_cmd: str | None = None

    # Deals / price APIs (plug in keys via .env)
    deals_api_url: str | None = None
    deals_api_key: str | None = None

    data_dir: Path = Path("./data")
    upload_dir: Path = Path("./data/uploads")

    # LLM throttling (reduces Gemini 429 errors)
    llm_cache_ttl_seconds: int = 3600
    llm_min_interval_seconds: float = 3.0
    llm_max_retries: int = 3
    llm_retry_base_seconds: float = 4.0
    vision_max_pdf_pages: int = 2
    vision_max_image_pixels: int = 1_280_000

    @property
    def sqlite_path(self) -> Path:
        if self.database_url.startswith("sqlite:///"):
            rel = self.database_url.replace("sqlite:///", "")
            return Path(rel)
        return Path("data/buckwise.db")


@lru_cache
def get_settings() -> Settings:
    settings = Settings()
    settings.data_dir.mkdir(parents=True, exist_ok=True)
    settings.upload_dir.mkdir(parents=True, exist_ok=True)
    if settings.sqlite_path.parent != Path("."):
        settings.sqlite_path.parent.mkdir(parents=True, exist_ok=True)
    return settings
