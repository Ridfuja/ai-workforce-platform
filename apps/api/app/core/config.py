from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_name: str = "AI Workforce Platform API"
    app_env: str = "development"
    database_url: str = "postgresql+asyncpg://app:local-dev-password@localhost:5432/ai_workforce"
    redis_url: str = "redis://localhost:6379/0"
    jwt_secret: str = "replace-this-local-secret"
    access_token_minutes: int = 15
    web_origin: str = "http://localhost:3000"
    cookie_secure: bool = False
    cookie_samesite: str = "lax"
    minio_endpoint: str = "minio:9000"
    minio_access_key: str = "minioadmin"
    minio_secret_key: str = "minioadmin123"
    minio_bucket: str = "skill-packages"
    minio_secure: bool = False
    openai_api_key: str | None = None
    openai_base_url: str = "https://api.openai.com/v1"
    openai_timeout_seconds: float = 60.0
    openai_max_retries: int = 2

    model_config = SettingsConfigDict(env_file=".env", case_sensitive=False, extra="ignore")


@lru_cache
def get_settings() -> Settings:
    return Settings()
