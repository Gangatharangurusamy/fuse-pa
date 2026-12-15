from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=("../.env", ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    TELEGRAM_BOT_TOKEN: str = Field(..., min_length=1)
    TELEGRAM_WEBHOOK_SECRET: str = Field(..., min_length=32)
    MY_TELEGRAM_USER_ID: int
    GROQ_API_KEY: str = Field(..., min_length=1)
    GROQ_MODEL: str = "qwen/qwen3.8-27b"
    DATABASE_URL: str = ""
    DATABASE_SYNC_URL: str = ""
    QDRANT_URL: str = ""
    QDRANT_API_KEY: str = ""
    JINA_API_KEY: str = ""
    UPSTASH_REDIS_URL: str = ""
    GOOGLE_CREDENTIALS_PATH: str = ""
    GOOGLE_TOKEN_PATH: str = ""
    GOOGLE_CREDENTIALS_JSON: str = ""
    GOOGLE_TOKEN_JSON: str = ""
    GOOGLE_CALENDAR_ID: str = "primary"
    TRIGGER_SECRET: str = Field(..., min_length=32)
    APP_HOST: str = ""

    @field_validator("APP_HOST")
    @classmethod
    def normalize_app_host(cls, value: str) -> str:
        return value.strip().rstrip("/")

    @property
    def webhook_url(self) -> str:
        if not self.APP_HOST:
            return ""
        return f"{self.APP_HOST}/webhook/telegram"


settings = Settings()
