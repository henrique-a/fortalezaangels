from app.storage import StorageError, new_key


class FakeStorage:
    """In-memory PhotoStorage with failure injection for the i-th upload (0-based)."""

    base_url = "https://fake.test/"

    def __init__(self, fail_on_upload: int | None = None) -> None:
        self.objects: dict[str, bytes] = {}
        self.fail_on_upload = fail_on_upload
        self.upload_calls = 0

    def upload(self, data: bytes, content_type: str) -> tuple[str, str]:
        index = self.upload_calls
        self.upload_calls += 1
        if self.fail_on_upload is not None and index == self.fail_on_upload:
            raise StorageError(f"Injected failure on upload #{index}")
        key = new_key(content_type)
        self.objects[key] = data
        return key, f"{self.base_url}{key}"

    def delete(self, keys: list[str]) -> None:
        for key in keys:
            self.objects.pop(key, None)

    def key_from_url(self, url: str) -> str:
        if not url.startswith(self.base_url):
            raise ValueError(f"Unknown URL: {url}")
        return url[len(self.base_url):]
