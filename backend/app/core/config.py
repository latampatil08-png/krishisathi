from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_name: str = "KrishiSathi API"
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"
    database_url: str = "sqlite:///./krishisathi.db"
    openai_api_key: str = ""
    openai_base_url: str = ""
    openai_model: str = "gpt-4o-mini"
    openai_transcription_model: str = "whisper-1"
    openai_timeout_seconds: float = 30.0
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    @property
    def allowed_origins(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]

    @property
    def resolved_openai_base_url(self) -> str:
        configured = self.openai_base_url.strip()
        if configured:
            return configured
        if self.openai_api_key.strip().startswith("gsk_"):
            return "https://api.groq.com/openai/v1"
        return ""


@lru_cache
def get_settings() -> Settings:
    return Settings()
