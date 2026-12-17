"""Property tests for admin read and create endpoints.

Feature: model-listing-site
Uses an in-memory SQLite database and the in-memory FakeStorage.
"""
import time
import uuid
from datetime import datetime, timedelta, timezone

import jwt
import pytest
from fastapi.testclient import TestClient
from hypothesis import HealthCheck, given, settings, strategies as st
from sqlalchemy import create_engine, delete, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app import config
from app.db import Base, get_db
from app.deps import get_storage
from app.main import create_app
from app.models import Profile, ProfilePhoto, User
from app.security import create_access_token
from app.services.profiles import MAX_FILE_SIZE
from tests.fake_storage import FakeStorage

JWT_SECRET = "test-secret-for-admin-properties-0123456789"
ADMIN = "admin"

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
    yield
    config.get_settings.cache_clear()
    mp.undo()


# --------------------------------------------------------------------------- harness

_engine = create_engine(
    "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
)
Base.metadata.create_all(_engine)
_Session = sessionmaker(bind=_engine, autoflush=False, expire_on_commit=False)
with _Session() as _db:
    _db.add(User(username=ADMIN, password_hash="unused"))
    _db.commit()


class _State:
    storage = FakeStorage()


def _override_db():
    db = _Session()
    try:
        yield db
    finally:
        db.close()


def _app_client() -> TestClient:
    from app.config import Settings

    app = create_app(Settings(**{k: v for k, v in _ENV.items()}))
    app.dependency_overrides[get_db] = _override_db
    app.dependency_overrides[get_storage] = lambda: _State.storage
    return TestClient(app)


_client = _app_client()


def _reset(fail_on_upload: int | None = None) -> FakeStorage:
    with _Session() as db:
        db.execute(delete(ProfilePhoto))
        db.execute(delete(Profile))
        db.commit()
    _State.storage = FakeStorage(fail_on_upload=fail_on_upload)
    return _State.storage


def _auth() -> dict[str, str]:
    return {"Authorization": f"Bearer {create_access_token(ADMIN, 60, JWT_SECRET)}"}


def _snapshot() -> list[tuple]:
    with _Session() as db:
        profiles = db.scalars(select(Profile).order_by(Profile.id)).all()
        photos = db.scalars(select(ProfilePhoto).order_by(ProfilePhoto.id)).all()
        return [
            tuple(
                (c.name, getattr(g, c.name))
                for c in Profile.__table__.columns
            )
            for g in profiles
        ] + [
            tuple((c.name, getattr(p, c.name)) for c in ProfilePhoto.__table__.columns)
            for p in photos
        ]


_MAGIC = {
    "image/jpeg": b"\xff\xd8\xff",
    "image/png": b"\x89PNG\r\n\x1a\n",
    "image/webp": b"RIFF\x00\x00\x00\x00WEBP",
}
_EXT = {"image/jpeg": "jpg", "image/png": "png", "image/webp": "webp"}

_content_type = st.sampled_from(sorted(_MAGIC))
_payload = st.binary(max_size=64)


@st.composite
def _valid_file(draw):
    ctype = draw(_content_type)
    return ctype, _MAGIC[ctype] + draw(_payload)


def _multipart(files):
    return [
        ("files", (f"f{i}.{_EXT.get(ct, 'bin')}", data, ct)) for i, (ct, data) in enumerate(files)
    ]


_text = st.text(
    alphabet=st.characters(blacklist_categories=("Cs", "Cc", "Zs", "Zl", "Zp")),
    min_size=1,
    max_size=30,
)
_price = st.one_of(
    st.none(),
    st.decimals(min_value=0, max_value=99999999, places=2, allow_nan=False, allow_infinity=False),
)


@st.composite
def _fields(draw):
    fields = {
        "name": draw(_text),
        "description": draw(_text),
        "height": draw(_text),
        "location": draw(_text),
        "phone": draw(_text),
        "active": draw(st.booleans()),
    }
    price = draw(_price)
    if price is not None:
        fields["price"] = str(price)
    return fields


def _form(fields):
    return {k: ("true" if v is True else "false" if v is False else v) for k, v in fields.items()}


_SETTINGS = dict(
    max_examples=100,
    deadline=None,
    suppress_health_check=[HealthCheck.too_slow, HealthCheck.data_too_large],
)


# --------------------------------------------------------------------------- Property 7

_BAD_TOKENS = ["absent", "malformed", "wrong_secret", "expired"]


def _bad_headers(kind: str, garbage: str) -> dict[str, str]:
    if kind == "absent":
        return {}
    if kind == "malformed":
        return {"Authorization": f"Bearer {garbage}.x"}
    now = datetime.now(timezone.utc)
    if kind == "wrong_secret":
        token = create_access_token(ADMIN, 60, "another-secret-0123456789-0123456789")
    else:
        token = jwt.encode(
            {"sub": ADMIN, "iat": now - timedelta(hours=2), "exp": now - timedelta(hours=1)},
            JWT_SECRET,
            algorithm="HS256",
        )
    return {"Authorization": f"Bearer {token}"}


@settings(**_SETTINGS)
@given(
    kind=st.sampled_from(_BAD_TOKENS),
    garbage=st.text(alphabet="abcdefghijklmnopqrstuvwxyz0123456789", max_size=20),
    fields=_fields(),
    file=_valid_file(),
)
def test_property_7_admin_endpoints_require_valid_token(kind, garbage, fields, file):
    """Feature: model-listing-site, Property 7: Admin endpoints require a valid token

    **Validates: Requirements 8.4**
    """
    storage = _reset()
    created = _client.post(
        "/api/admin/profiles", data=_form(fields), files=_multipart([file]), headers=_auth()
    )
    assert created.status_code == 201
    profile_id = created.json()["id"]
    before_rows = _snapshot()
    before_objects = dict(storage.objects)

    headers = _bad_headers(kind, garbage)
    base = "/api/admin/profiles"
    responses = [
        _client.get(base, headers=headers),
        _client.get(f"{base}/{profile_id}", headers=headers),
        _client.post(base, data=_form(fields), files=_multipart([file]), headers=headers),
        _client.patch(f"{base}/{profile_id}", data={"name": "changed"}, headers=headers),
        _client.delete(f"{base}/{profile_id}", headers=headers),
    ]
    assert [r.status_code for r in responses] == [401] * 5
    assert _snapshot() == before_rows
    assert storage.objects == before_objects


# --------------------------------------------------------------------------- Property 9


@st.composite
def _profile_specs(draw):
    n = draw(st.integers(min_value=0, max_value=6))
    specs = []
    for _ in range(n):
        n_photos = draw(st.integers(min_value=1, max_value=4))
        specs.append(
            {
                "fields": draw(_fields()),
                "price": draw(_price),
                "order": draw(st.permutations(list(range(n_photos)))),
            }
        )
    return specs


@settings(**_SETTINGS)
@given(specs=_profile_specs(), missing_offset=st.integers(min_value=1, max_value=1000))
def test_property_9_admin_view_includes_everything(specs, missing_offset):
    """Feature: model-listing-site, Property 9: Admin view includes everything

    **Validates: Requirements 9.1, 9.2, 9.3**
    """
    _reset()
    expected = {}
    with _Session() as db:
        for spec in specs:
            f = spec["fields"]
            urls = [f"https://fake.test/photos/{uuid.uuid4()}.jpg" for _ in spec["order"]]
            profile = Profile(
                name=f["name"],
                description=f["description"],
                height=f["height"],
                location=f["location"],
                phone=f["phone"],
                active=f["active"],
                price=spec["price"],
                cover_photo_url=urls[0],
                photos=[ProfilePhoto(url=urls[i], position=i) for i in spec["order"]],
            )
            db.add(profile)
            db.flush()
            expected[profile.id] = (profile, urls)
        db.commit()
        by_id = {
            gid: (g.name, g.cover_photo_url, g.active, urls) for gid, (g, urls) in expected.items()
        }
        details = {
            gid: (g, urls) for gid, (g, urls) in expected.items()
        }

    profile = _client.get("/api/admin/profiles", headers=_auth())
    assert profile.status_code == 200
    items = profile.json()
    assert {i["id"] for i in items} == set(by_id)
    assert len(items) == len(by_id)
    assert [i["id"] for i in items] == sorted(by_id, reverse=True)
    for item in items:
        name, cover, active, _ = by_id[item["id"]]
        assert item["name"] == name
        assert item["cover_photo_url"] == cover
        assert item["active"] is active

    for gid, (profile, urls) in details.items():
        r = _client.get(f"/api/admin/profiles/{gid}", headers=_auth())
        assert r.status_code == 200
        body = r.json()
        assert body["name"] == profile.name
        assert body["description"] == profile.description
        assert body["height"] == profile.height
        assert body["location"] == profile.location
        assert body["phone"] == profile.phone
        assert body["active"] is profile.active
        assert body["cover_photo_url"] == urls[0]
        if profile.price is None:
            assert body["price"] is None
        else:
            assert body["price"] == float(profile.price)
        assert [p["position"] for p in body["photos"]] == list(range(len(urls)))
        assert [p["url"] for p in body["photos"]] == urls
        assert all(isinstance(p["id"], int) for p in body["photos"])
        assert "created_at" in body and "updated_at" in body

    missing = max(by_id, default=0) + missing_offset
    assert _client.get(f"/api/admin/profiles/{missing}", headers=_auth()).status_code == 404


# --------------------------------------------------------------------------- Property 10


@settings(**_SETTINGS)
@given(fields=_fields(), files=st.lists(_valid_file(), min_size=1, max_size=20))
def test_property_10_create_persists_photos_in_order(fields, files):
    """Feature: model-listing-site, Property 10: Create persists photos in submitted order

    **Validates: Requirements 10.1**
    """
    storage = _reset()
    r = _client.post(
        "/api/admin/profiles", data=_form(fields), files=_multipart(files), headers=_auth()
    )
    assert r.status_code == 201
    body = r.json()
    assert body["name"] == fields["name"].strip()

    with _Session() as db:
        profiles = db.scalars(select(Profile)).all()
        photos = db.scalars(select(ProfilePhoto).order_by(ProfilePhoto.position)).all()
    assert len(profiles) == 1
    assert len(photos) == len(files)
    assert [p.position for p in photos] == list(range(len(files)))
    assert [p["url"] for p in body["photos"]] == [p.url for p in photos]
    for photo, (_, data) in zip(photos, files):
        assert storage.objects[storage.key_from_url(photo.url)] == data
    assert len(storage.objects) == len(files)


# --------------------------------------------------------------------------- Property 12

_OVERSIZE = b"\xff\xd8\xff" + b"\x00" * MAX_FILE_SIZE  # one byte over the limit

_CREATE_INVALID = [
    "empty_field",
    "missing_field",
    "bad_type",
    "bad_magic",
    "oversize",
    "too_many",
    "no_files",
]
_UPDATE_INVALID = ["empty_name", "bad_type", "oversize", "too_many", "remove_all"]


@settings(**_SETTINGS)
@given(
    variant=st.sampled_from(_CREATE_INVALID),
    fields=_fields(),
    field_name=st.sampled_from(["name", "description", "height", "location", "phone"]),
    files=st.lists(_valid_file(), min_size=1, max_size=3),
    bad_type=st.sampled_from(["image/gif", "text/plain", "application/pdf", ""]),
)
def test_property_12_invalid_create_changes_nothing(variant, fields, field_name, files, bad_type):
    """Feature: model-listing-site, Property 12: Invalid requests change nothing

    **Validates: Requirements 10.3, 10.4, 10.5, 11.8, 11.10**
    """
    storage = _reset()
    before_rows = _snapshot()
    data = _form(fields)
    send = list(files)
    if variant == "empty_field":
        data[field_name] = ""
    elif variant == "missing_field":
        del data[field_name]
    elif variant == "bad_type":
        send.append((bad_type, b"\xff\xd8\xffdata"))
    elif variant == "bad_magic":
        send.append(("image/png", b"not a png"))
    elif variant == "oversize":
        send = [("image/jpeg", _OVERSIZE)]
    elif variant == "too_many":
        send = [files[0]] * 21
    elif variant == "no_files":
        send = []

    r = _client.post("/api/admin/profiles", data=data, files=_multipart(send), headers=_auth())
    assert r.status_code == 422
    assert _snapshot() == before_rows
    assert storage.objects == {}


@settings(**_SETTINGS)
@given(
    variant=st.sampled_from(_UPDATE_INVALID),
    fields=_fields(),
    initial=st.lists(_valid_file(), min_size=1, max_size=4),
    extra=_valid_file(),
    bad_type=st.sampled_from(["image/gif", "text/plain", "application/pdf", ""]),
)
def test_property_12_invalid_update_changes_nothing(variant, fields, initial, extra, bad_type):
    """Feature: model-listing-site, Property 12: Invalid requests change nothing

    **Validates: Requirements 10.3, 10.4, 10.5, 11.8, 11.10**
    """
    storage = _reset()
    created = _client.post(
        "/api/admin/profiles", data=_form(fields), files=_multipart(initial), headers=_auth()
    )
    assert created.status_code == 201
    body = created.json()
    before_rows = _snapshot()
    before_objects = dict(storage.objects)

    data: dict = {}
    send: list = []
    if variant == "empty_name":
        data["name"] = "   "  # blank after stripping; a literal "" form value is treated as omitted by FastAPI
    elif variant == "bad_type":
        send = [(bad_type, b"\xff\xd8\xffdata")]
    elif variant == "oversize":
        send = [("image/jpeg", _OVERSIZE)]
    elif variant == "too_many":
        send = [extra] * (21 - len(initial) + 20)  # always more than 20 new files
    elif variant == "remove_all":
        import json

        data["remove_photo_ids"] = json.dumps([p["id"] for p in body["photos"]])

    r = _client.patch(
        f"/api/admin/profiles/{body['id']}", data=data, files=_multipart(send), headers=_auth()
    )
    assert r.status_code == 422
    assert _snapshot() == before_rows
    assert storage.objects == before_objects


# --------------------------------------------------------------------------- Property 13


@settings(**_SETTINGS)
@given(
    fields=_fields(),
    files=st.lists(_valid_file(), min_size=1, max_size=20),
    data=st.data(),
)
def test_property_13_storage_failure_leaves_no_residue(fields, files, data):
    """Feature: model-listing-site, Property 13: Storage failure leaves no residue

    **Validates: Requirements 10.6**
    """
    failing = data.draw(st.integers(min_value=0, max_value=len(files) - 1))
    storage = _reset(fail_on_upload=failing)
    before_rows = _snapshot()
    r = _client.post(
        "/api/admin/profiles", data=_form(fields), files=_multipart(files), headers=_auth()
    )
    assert r.status_code == 502
    assert _snapshot() == before_rows == []
    assert storage.objects == {}
    assert storage.upload_calls == failing + 1
