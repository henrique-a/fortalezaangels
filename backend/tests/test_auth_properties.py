"""Property tests for authentication and the admin seed.

Feature: model-listing-site
Uses an in-memory SQLite database containing only the user_account table.
"""
import time

import bcrypt
import jwt
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from hypothesis import given, settings, strategies as st
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app import config
from app.db import get_db
from app.models import User
from app.routers import auth
from app.security import verify_password
from app.seed import seed_admin

JWT_SECRET = "test-secret-for-auth-properties-0123456789"

_ENV = {
    "DATABASE_URL": "sqlite://",
    "JWT_SECRET": JWT_SECRET,
    "S3_BUCKET": "bucket",
    "AWS_REGION": "us-east-1",
    "AWS_ACCESS_KEY_ID": "key",
    "AWS_SECRET_ACCESS_KEY": "secret",
    "SITE_WHATSAPP_NUMBER": "5511999999999",
    "SITE_EMAIL": "contact@example.com",
    "ADMIN_USERNAME": "admin",
    "ADMIN_PASSWORD": "password",
    "CORS_ORIGINS": "http://localhost:3000",
}


@pytest.fixture(scope="module", autouse=True)
def _environment():
    mp = pytest.MonkeyPatch()
    for key, value in _ENV.items():
        mp.setenv(key, value)
    mp.setattr(config.Settings, "model_config", {**config.Settings.model_config, "env_file": None})
    config.get_settings.cache_clear()
    # Low bcrypt cost keeps 100+ examples fast; verification still uses real bcrypt.
    original = bcrypt.gensalt
    mp.setattr(bcrypt, "gensalt", lambda rounds=4, prefix=b"2b": original(rounds=4, prefix=prefix))
    yield
    config.get_settings.cache_clear()
    mp.undo()


_text = st.text(
    alphabet=st.characters(blacklist_categories=("Cs", "Cc", "Zs", "Zl", "Zp")),
    min_size=1,
    max_size=24,
)


def _session_factory():
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    User.__table__.create(engine)
    return sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


def _client(factory) -> TestClient:
    app = FastAPI()
    app.include_router(auth.router)

    def override_db():
        db = factory()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_db
    return TestClient(app)


@settings(max_examples=100, deadline=None)
@given(username=_text, password=_text, other_username=_text, other_password=_text)
def test_property_6_authentication(username, password, other_username, other_password):
    """Feature: model-listing-site, Property 6: Authentication

    **Validates: Requirements 8.1, 8.2, 13.3**
    """
    factory = _session_factory()
    with factory() as db:
        seed_admin(db, username, password)
    client = _client(factory)

    # Valid credentials: decodable token, sub identifies the user, exp in the future.
    ok = client.post("/api/auth/login", json={"username": username, "password": password})
    assert ok.status_code == 200
    token = ok.json()["access_token"]
    claims = jwt.decode(token, JWT_SECRET, algorithms=["HS256"])
    assert claims["sub"] == username
    assert claims["exp"] > time.time()

    # Failures: wrong password, unknown username. Bodies must be identical.
    bodies = []
    wrong_password = password + "x"
    r = client.post("/api/auth/login", json={"username": username, "password": wrong_password})
    assert r.status_code == 401
    bodies.append(r.json())

    unknown_user = other_username if other_username != username else username + "x"
    r = client.post("/api/auth/login", json={"username": unknown_user, "password": other_password})
    assert r.status_code == 401
    bodies.append(r.json())

    if (other_username, other_password) != (username, password):
        r = client.post(
            "/api/auth/login",
            json={"username": other_username, "password": other_password},
        )
        assert r.status_code == 401
        bodies.append(r.json())

    assert all(b == bodies[0] for b in bodies)


@settings(max_examples=100, deadline=None)
@given(username=_text, password=_text, runs=st.integers(min_value=1, max_value=4))
def test_property_8_seed_idempotence(username, password, runs):
    """Feature: model-listing-site, Property 8: Seed idempotence

    **Validates: Requirements 8.3**
    """
    factory = _session_factory()
    results = []
    for _ in range(runs):
        with factory() as db:
            results.append(seed_admin(db, username, password))

    assert results == [True] + [False] * (runs - 1)
    with factory() as db:
        assert db.scalar(select(func.count()).select_from(User)) == 1
        user = db.scalar(select(User).where(User.username == username))
        assert user is not None
        assert user.password_hash != password
        assert verify_password(password, user.password_hash)
