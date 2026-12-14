import pytest

from app.core.config import Settings


def test_development_rate_limit_is_opt_in() -> None:
    assert Settings().auth_rate_limit_enabled is False


def test_production_requires_rate_limiting() -> None:
    with pytest.raises(ValueError, match="AUTH_RATE_LIMIT_ENABLED"):
        Settings(
            app_env="production",
            jwt_secret="a" * 64,
            cookie_secure=True,
            web_origin="https://app.example.com",
            minio_endpoint="storage.example.com:9000",
            minio_secure=True,
            auth_rate_limit_enabled=False,
        )
