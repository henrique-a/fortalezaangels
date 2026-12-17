"""Property and example tests for the public endpoints and API surface.

Feature: model-listing-site
Uses an in-memory SQLite database with the profile, profile_photo and user_account tables.
"""
from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from hypothesis import given, settings, strategies as st
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app import config
from app.db import get_db
from app.deps import get_storage
from app.main import create_app
from app.models import Profile, ProfilePhoto, User
from app.security import create_access_token, hash_password
from tests.fake_storage import FakeStorage

JWT_SECRET = "test-secret-for-public-properties-0123456789"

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

PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 32


@pytest.fixture(scope="module", autouse=True)
def _environment():
    mp = pytest.MonkeyPatch()
    for key, value in _ENV.items():
        mp.setenv(key, value)
    mp.setattr(config.Settings, "model_config", {**config.Settings.model_config, "env_file": None})
    config.get_settings.cache_clear()
    yield
    config.get_settings.cache_clear()
    mp.undo()


def _make_app():
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    for model in (Profile, ProfilePhoto, User):
        model.__table__.create(engine)
    factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    storage = FakeStorage()
    app = create_app()

    def override_db():
        db = factory()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_db
    app.dependency_overrides[get_storage] = lambda: storage
    return app, factory


def _insert(factory, index: int, active: bool, photo_count: int, price=None) -> int:
    base = datetime(2024, 1, 1, tzinfo=timezone.utc)
    with factory() as db:
        profile = Profile(
            name=f"Name {index}",
            description="Description",
            height="1.70m",
            location="City",
            price=price,
            cover_photo_url=f"https://fake.test/photos/{index}-0.png",
            phone="5511999999999",
            active=active,
            created_at=base + timedelta(minutes=index),
            updated_at=base + timedelta(minutes=index),
        )
        # Insert photos in reverse so that ordering must come from `position`.
        profile.photos = [
            ProfilePhoto(url=f"https://fake.test/photos/{index}-{p}.png", position=p)
            for p in reversed(range(photo_count))
        ]
        db.add(profile)
        db.commit()
        return profile.id


@settings(max_examples=100, deadline=None)
@given(
    specs=st.lists(
        st.tuples(st.booleans(), st.integers(min_value=1, max_value=4)),
        min_size=0,
        max_size=8,
    )
)
def test_property_4_public_visibility(specs):
    """Feature: model-listing-site, Property 4: Public visibility

    **Validates: Requirements 7.1, 7.2, 7.3**
    """
    app, factory = _make_app()
    client = TestClient(app)
    ids = [_insert(factory, i, active, n) for i, (active, n) in enumerate(specs)]

    listed = client.get("/api/profiles")
    assert listed.status_code == 200
    expected_ids = [gid for gid, (active, _) in zip(ids, specs) if active][::-1]
    assert [item["id"] for item in listed.json()] == expected_ids  # active only, newest first
    for item in listed.json():
        assert set(item) == {"id", "name", "cover_photo_url"}

    for i, (gid, (active, n)) in enumerate(zip(ids, specs)):
        detail = client.get(f"/api/profiles/{gid}")
        if active:
            assert detail.status_code == 200
            assert detail.json()["photos"] == [
                f"https://fake.test/photos/{i}-{p}.png" for p in range(n)
            ]
        else:
            assert detail.status_code == 404

    assert client.get(f"/api/profiles/{max(ids, default=0) + 1}").status_code == 404


_prices = st.one_of(
    st.none(),
    st.decimals(min_value=0, max_value=Decimal("99999999.99"), places=2),
)


@settings(max_examples=100, deadline=None)
@given(initial=_prices, updated=_prices)
def test_property_5_price_round_trip(initial, updated):
    """Feature: model-listing-site, Property 5: Price round trip

    **Validates: Requirements 6.4, 7.4, 11.2**
    """
    app, factory = _make_app()
    client = TestClient(app)

    def expected(value):
        return None if value is None else float(value)

    # Stored directly: the public detail returns the same numeric value or null.
    gid = _insert(factory, 0, True, 1, price=initial)
    body = client.get(f"/api/profiles/{gid}").json()
    assert body["price"] == expected(initial)
    assert body["price"] is None or isinstance(body["price"], (int, float))

    # Through the admin API: create then update, then read publicly.
    with factory() as db:
        db.add(User(username="admin", password_hash=hash_password("password")))
        db.commit()
    headers = {"Authorization": f"Bearer {create_access_token('admin', 5, JWT_SECRET)}"}
    form = {
        "name": "N",
        "description": "D",
        "height": "1.70m",
        "location": "L",
        "phone": "5511999999999",
    }
    if initial is not None:
        form["price"] = str(initial)
    created = client.post(
        "/api/admin/profiles",
        data=form,
        files=[("files", ("a.png", PNG, "image/png"))],
        headers=headers,
    )
    assert created.status_code == 201, created.text
    new_id = created.json()["id"]
    assert client.get(f"/api/profiles/{new_id}").json()["price"] == expected(initial)

    if updated is None:
        patch = client.patch(
            f"/api/admin/profiles/{new_id}", data={"clear_price": "true"}, headers=headers
        )
    else:
        patch = client.patch(
            f"/api/admin/profiles/{new_id}", data={"price": str(updated)}, headers=headers
        )
    assert patch.status_code == 200, patch.text
    assert client.get(f"/api/profiles/{new_id}").json()["price"] == expected(updated)


def test_openapi_has_no_user_creation_route():
    """Requirement 8.5: no endpoint creates users."""
    schema = TestClient(create_app()).get("/openapi.json").json()
    creators = []
    for path, methods in schema["paths"].items():
        for method in methods:
            if method.lower() in {"post", "put", "patch"} and path != "/api/auth/login":
                if "user" in path.lower() or "register" in path.lower() or "signup" in path.lower():
                    creators.append((method, path))
    assert creators == []
    assert "/api/auth/login" in schema["paths"]
    assert not any(
        p.lower().rstrip("/").endswith(("users", "register", "signup")) for p in schema["paths"]
    )
