from __future__ import annotations

from minio import Minio

from app.core.config import get_settings


class SkillPackageStorage:
    """Synchronous MinIO adapter used only for bounded package persistence."""

    def __init__(self) -> None:
        settings = get_settings()
        self._bucket = settings.minio_bucket
        self._client = Minio(
            settings.minio_endpoint,
            access_key=settings.minio_access_key,
            secret_key=settings.minio_secret_key,
            secure=settings.minio_secure,
        )

    def ensure_bucket(self) -> None:
        if not self._client.bucket_exists(self._bucket):
            self._client.make_bucket(self._bucket)

    def put(self, key: str, content: bytes, content_type: str = "application/octet-stream") -> None:
        from io import BytesIO

        self.ensure_bucket()
        self._client.put_object(self._bucket, key, BytesIO(content), len(content), content_type=content_type)
