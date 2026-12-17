from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app

ALLOWED_ORIGIN = "http://localhost:3000"
DISALLOWED_ORIGIN = "http://evil.example.com"


def _client() -> TestClient:
    settings = Settings(
        _env_file=None,
        DATABASE_URL="postgresql+psycopg://u:p@localhost/db",
        JWT_SECRET="secret",
        S3_BUCKET="bucket",
        AWS_REGION="us-east-1",
        AWS_ACCESS_KEY_ID="key",
        AWS_SECRET_ACCESS_KEY="secret-key",
        SITE_WHATSAPP_NUMBER="5511999999999",
        SITE_EMAIL="contact@example.com",
        ADMIN_USERNAME="admin",
        ADMIN_PASSWORD="password",
        CORS_ORIGINS=ALLOWED_ORIGIN,
    )
    return TestClient(create_app(settings))


def test_allowed_origin_receives_cors_header():
    response = _client().get("/", headers={"Origin": ALLOWED_ORIGIN})
    assert response.headers.get("access-control-allow-origin") == ALLOWED_ORIGIN


def test_disallowed_origin_does_not_receive_cors_header():
    response = _client().get("/", headers={"Origin": DISALLOWED_ORIGIN})
    assert "access-control-allow-origin" not in response.headers


def test_preflight_allowed_and_disallowed_origin():
    client = _client()
    preflight = {
        "Access-Control-Request-Method": "POST",
        "Access-Control-Request-Headers": "Authorization",
    }
    ok = client.options("/", headers={"Origin": ALLOWED_ORIGIN, **preflight})
    assert ok.headers.get("access-control-allow-origin") == ALLOWED_ORIGIN

    bad = client.options("/", headers={"Origin": DISALLOWED_ORIGIN, **preflight})
    assert "access-control-allow-origin" not in bad.headers
