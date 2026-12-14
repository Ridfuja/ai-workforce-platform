from __future__ import annotations

from collections.abc import Iterator
from io import BytesIO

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
        self.ensure_bucket()
        self._client.put_object(self._bucket, key, BytesIO(content), len(content), content_type=content_type)

    def read(self, key: str) -> bytes:
        return b"".join(self.stream(key))

    def stream(self, key: str, chunk_size: int = 64 * 1024) -> Iterator[bytes]:
        """Stream an object without exposing the internal MinIO endpoint."""
        response = self._client.get_object(self._bucket, key)
        try:
            while chunk := response.read(chunk_size):
                yield chunk
        finally:
            response.close()
            response.release_conn()
