"""Property tests for photo storage.

Feature: model-listing-site, Property 17: Unique storage keys
**Validates: Requirements 13.6**
"""
import re

from hypothesis import given, settings
from hypothesis import strategies as st

from app.storage import ALLOWED_CONTENT_TYPES, S3PhotoStorage, new_key
from tests.fake_storage import FakeStorage

KEY_RE = re.compile(
    r"^photos/[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}\.(jpg|png|webp)$"
)

content_types = st.sampled_from(sorted(ALLOWED_CONTENT_TYPES))
# Small byte alphabet makes identical payloads very likely.
payloads = st.binary(max_size=4)


class RecordingS3Client:
    """Minimal in-memory stand-in for the boto3 client surface used by uploads."""

    def __init__(self) -> None:
        self.puts: list[str] = []

    def put_object(self, Bucket, Key, Body, ContentType):  # noqa: N803
        self.puts.append(Key)


@settings(max_examples=100)
@given(types=st.lists(content_types, min_size=2, max_size=200))
def test_new_key_values_are_distinct(types):
    keys = [new_key(t) for t in types]
    assert len(set(keys)) == len(keys)
    assert all(KEY_RE.match(k) for k in keys)


@settings(max_examples=100)
@given(uploads=st.lists(st.tuples(payloads, content_types), min_size=2, max_size=100))
def test_fake_storage_uploads_have_distinct_keys(uploads):
    storage = FakeStorage()
    keys = [storage.upload(data, ct)[0] for data, ct in uploads]
    assert len(set(keys)) == len(keys)


@settings(max_examples=100)
@given(
    data=payloads,
    content_type=content_types,
    count=st.integers(min_value=2, max_value=100),
)
def test_s3_uploads_of_identical_bytes_have_distinct_keys_and_urls(
    data, content_type, count
):
    client = RecordingS3Client()
    storage = S3PhotoStorage("bucket", "us-east-1", client=client)
    results = [storage.upload(data, content_type) for _ in range(count)]
    keys = [k for k, _ in results]
    urls = [u for _, u in results]
    assert len(set(keys)) == count
    assert len(set(urls)) == count
    assert keys == client.puts
    assert all(storage.key_from_url(u) == k for k, u in results)
