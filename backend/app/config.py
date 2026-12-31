"""All settings, read from the .env file in the project root."""

from functools import lru_cache
from pathlib import Path

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

PROJECT_ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=PROJECT_ROOT / ".env", env_file_encoding="utf-8", extra="ignore"
    )

    llm_provider: str = "gemini"
    llm_fallbacks: str = ""
    chat_providers: str = ""
    review_providers: str = ""

    gemini_api_key: SecretStr = SecretStr("")
    gemini_model: str = "gemini-3.6-flash"
    nvidia_api_key: SecretStr = SecretStr("")
    nvidia_model: str = "nvidia/nemotron-3.5-super-vl-120b-a12b"
    groq_api_key: SecretStr = SecretStr("")
    groq_model: str = "openai/gpt-oss-120b"
    groq_max_input_tokens: int = 5000
    ollama_base_url: str = "http://localhost:11434"
    ollama_model: str = "llama3.1"
    ollama_context_tokens: int = 8192

    max_upload_mb: int = 25
    max_pages: int = 60

    embedding_model: str = "BAAI/bge-small-en-v1.5"
    qdrant_url: str = ""

    # Per person and day. 0 means no limit.
    daily_papers: int = 10
    daily_questions: int = 60
    allow_sign_ups: bool = True

    # Where people open PaperLens. The links in emails start with it.
    public_url: str = "http://localhost:8080"
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_user: str = ""
    smtp_password: SecretStr = SecretStr("")
    smtp_tls: bool = True
    mail_from: str = ""

    data_dir: Path = Path("data")
    # The built website. When set, it is served at / and the API moves to /api. The Docker image sets it.
    web_dir: Path | None = None
    cookie_secure: bool = False

    @property
    def mail_ready(self) -> bool:
        return bool(self.smtp_host)

    @property
    def data_path(self) -> Path:
        path = self.data_dir
        return path if path.is_absolute() else PROJECT_ROOT / path

    @property
    def upload_path(self) -> Path:
        return self.data_path / "uploads"

    @property
    def max_upload_bytes(self) -> int:
        return self.max_upload_mb * 1024 * 1024


@lru_cache
def get_settings() -> Settings:
    return Settings()
