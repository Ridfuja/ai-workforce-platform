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

    model_config = SettingsConfigDict(env_file=".env", case_sensitive=False, extra="ignore")


@lru_cache
def get_settings() -> Settings:
    return Settings()
