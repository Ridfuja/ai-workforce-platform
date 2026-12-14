import pytest
from pydantic import ValidationError

from app.core.config import Settings


def test_production_settings_reject_local_defaults() -> None:
    with pytest.raises(ValidationError):
        Settings(app_env="production")


def test_production_settings_require_secure_non_local_configuration() -> None:
    settings = Settings(
        app_env="production",
        jwt_secret="a" * 64,
        cookie_secure=True,
        web_origin="https://app.example.com",
        minio_endpoint="storage.example.com:9000",
        minio_secure=True,
        auth_rate_limit_enabled=True,
        openai_api_key="sk-test",
        sandbox_executor_url="https://sandbox.example.com",
        sandbox_executor_token="sandbox-token",
        deployment_provider_url="https://deploy.example.com",
        deployment_provider_token="deploy-token",
        deployment_provider_key="test-provider",
    )
    assert settings.cookie_secure is True


def test_openai_key_is_redacted_by_settings() -> None:
    settings = Settings(openai_api_key="sk-sensitive-test-value")

    assert "sk-sensitive-test-value" not in repr(settings)
    assert settings.openai_api_key is not None
    assert settings.openai_api_key.get_secret_value() == "sk-sensitive-test-value"
