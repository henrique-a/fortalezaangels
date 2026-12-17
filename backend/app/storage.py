import uuid
from typing import Any, Protocol

ALLOWED_CONTENT_TYPES: dict[str, str] = {
    "image/jpeg": "jpg",
    "image/png": "png",
    "image/webp": "webp",
}

KEY_PREFIX = "photos/"


class StorageError(RuntimeError):
    """Raised when the photo storage backend fails."""


class PhotoStorage(Protocol):
    def upload(self, data: bytes, content_type: str) -> tuple[str, str]:
        """Return (key, public_url). Key is photos/<uuid4>.<ext>, never reused."""
        ...

    def delete(self, keys: list[str]) -> None: ...

    def key_from_url(self, url: str) -> str:
        """Derive the storage key from a public URL."""
        ...


def new_key(content_type: str) -> str:
    ext = ALLOWED_CONTENT_TYPES.get(content_type)
    if ext is None:
        raise StorageError(f"Unsupported content type: {content_type}")
    return f"{KEY_PREFIX}{uuid.uuid4()}.{ext}"


class S3PhotoStorage:
    def __init__(
        self,
        bucket: str,
        region: str,
        access_key_id: str | None = None,
        secret_access_key: str | None = None,
        client: Any = None,
    ) -> None:
        self.bucket = bucket
        self.region = region
        if client is None:
            import boto3

            client = boto3.client(
                "s3",
                region_name=region,
                aws_access_key_id=access_key_id,
                aws_secret_access_key=secret_access_key,
            )
        self._client = client
        self.base_url = f"https://{bucket}.s3.{region}.amazonaws.com/"

    def public_url(self, key: str) -> str:
        return f"{self.base_url}{key}"

    def key_from_url(self, url: str) -> str:
        if not url.startswith(self.base_url):
            raise ValueError(f"URL does not belong to bucket {self.bucket}: {url}")
        return url[len(self.base_url):]

    def upload(self, data: bytes, content_type: str) -> tuple[str, str]:
        key = new_key(content_type)
        try:
            self._client.put_object(
                Bucket=self.bucket, Key=key, Body=data, ContentType=content_type
            )
        except Exception as exc:
            raise StorageError(f"Failed to upload {key}: {exc}") from exc
        return key, self.public_url(key)

    def delete(self, keys: list[str]) -> None:
        if not keys:
            return
        # delete_objects accepts at most 1000 keys per call.
        for i in range(0, len(keys), 1000):
            chunk = keys[i : i + 1000]
            try:
                self._client.delete_objects(
                    Bucket=self.bucket,
                    Delete={"Objects": [{"Key": k} for k in chunk], "Quiet": True},
                )
            except Exception as exc:
                raise StorageError(f"Failed to delete objects: {exc}") from exc
