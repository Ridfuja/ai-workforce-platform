from functools import lru_cache

from pydantic import model_validator
from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_name: str = "AI Workforce Platform API"
    app_env: str = "development"
    database_url: str = "postgresql+asyncpg://app:local-dev-password@localhost:5432/ai_workforce"
    redis_url: str = "redis://localhost:6379/0"
    jwt_secret: str = "replace-with-a-long-random-development-secret"
    access_token_minutes: int = 15
    web_origin: str = "http://localhost:3000"
    cookie_secure: bool = False
    cookie_samesite: str = "lax"
    minio_endpoint: str = "minio:9000"
    minio_access_key: str = "minioadmin"
    minio_secret_key: str = "minioadmin123"
    minio_bucket: str = "skill-packages"
    minio_secure: bool = False
    openai_api_key: SecretStr | None = None
    openai_base_url: str = "https://api.openai.com/v1"
    openai_model_key: str = "gpt-4.1-mini"
    openai_timeout_seconds: float = 60.0
    openai_max_retries: int = 2
    auth_rate_limit_enabled: bool = False
    auth_rate_limit_max_attempts: int = 10
    auth_rate_limit_window_seconds: int = 300
    sandbox_executor_url: str | None = None
    sandbox_executor_token: SecretStr | None = None
    deployment_provider_url: str | None = None
    deployment_provider_token: SecretStr | None = None
    deployment_provider_key: str | None = None

    @model_validator(mode="after")
    def validate_production_safety(self) -> "Settings":
        if self.app_env.lower() != "production":
            return self
        if len(self.jwt_secret) < 32 or self.jwt_secret == "replace-with-a-long-random-development-secret":
            raise ValueError("A unique production JWT_SECRET of at least 32 characters is required")
        if not self.cookie_secure:
            raise ValueError("COOKIE_SECURE must be enabled in production")
        if self.cookie_samesite.lower() == "none" and not self.cookie_secure:
            raise ValueError("SameSite=None cookies require secure cookies")
        if "localhost" in self.web_origin.lower() or "127.0.0.1" in self.web_origin:
            raise ValueError("WEB_ORIGIN must not be a local origin in production")
        if self.minio_endpoint.startswith(("localhost", "127.0.0.1", "minio:")) and not self.minio_secure:
            raise ValueError("Production object storage must use a secure endpoint")
        if not self.auth_rate_limit_enabled:
            raise ValueError("AUTH_RATE_LIMIT_ENABLED must be enabled in production")
        if self.auth_rate_limit_max_attempts < 1 or self.auth_rate_limit_window_seconds < 1:
            raise ValueError("Authentication rate-limit settings must be positive")
        if not self.openai_api_key:
            raise ValueError("OPENAI_API_KEY is required in production")
        if not self.sandbox_executor_url or not self.sandbox_executor_token:
            raise ValueError("A sandbox executor URL and token are required in production")
        if not self.deployment_provider_url or not self.deployment_provider_token or not self.deployment_provider_key:
            raise ValueError("A deployment provider URL, token, and key are required in production")
        if not self.sandbox_executor_url.startswith("https://"):
            raise ValueError("SANDBOX_EXECUTOR_URL must use HTTPS in production")
        if not self.deployment_provider_url.startswith("https://"):
            raise ValueError("DEPLOYMENT_PROVIDER_URL must use HTTPS in production")
        return self

    model_config = SettingsConfigDict(env_file=".env", case_sensitive=False, extra="ignore")


@lru_cache
def get_settings() -> Settings:
    return Settings()
