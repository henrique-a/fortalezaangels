"""Property tests for settings loading.

Feature: model-listing-site, Property 18: Missing configuration is reported
**Validates: Requirements 13.4**
"""
import pytest
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

from app.config import MissingSettingsError, Settings, load_settings

REQUIRED = [
    "DATABASE_URL",
    "JWT_SECRET",
    "S3_BUCKET",
    "AWS_REGION",
    "AWS_ACCESS_KEY_ID",
    "AWS_SECRET_ACCESS_KEY",
    "SITE_WHATSAPP_NUMBER",
    "SITE_EMAIL",
    "ADMIN_USERNAME",
    "ADMIN_PASSWORD",
    "CORS_ORIGINS",
]


def _set_full_env(monkeypatch, tmp_path):
    # Run in an empty directory so a local .env file cannot supply values.
    monkeypatch.chdir(tmp_path)
    for name in REQUIRED:
        monkeypatch.setenv(name, "value")
    monkeypatch.delenv("ACCESS_TOKEN_EXPIRE_MINUTES", raising=False)


def test_all_variables_present_loads(monkeypatch, tmp_path):
    _set_full_env(monkeypatch, tmp_path)
    assert load_settings().ACCESS_TOKEN_EXPIRE_MINUTES == 60


@settings(
    max_examples=100,
    suppress_health_check=[HealthCheck.function_scoped_fixture],
    deadline=None,
)
@given(
    missing=st.sets(st.sampled_from(REQUIRED), min_size=1),
    empty_instead=st.booleans(),
)
def test_missing_configuration_is_reported(monkeypatch, tmp_path, missing, empty_instead):
    """Feature: model-listing-site, Property 18: Missing configuration is reported"""
    _set_full_env(monkeypatch, tmp_path)
    for name in missing:
        if empty_instead:
            monkeypatch.setenv(name, "")
        else:
            monkeypatch.delenv(name, raising=False)

    with pytest.raises(MissingSettingsError) as exc_info:
        load_settings()

    message = str(exc_info.value)
    for name in missing:
        assert name in message
    assert set(exc_info.value.names) == missing
    # Sanity: direct construction also fails.
    with pytest.raises(Exception):
        Settings()
