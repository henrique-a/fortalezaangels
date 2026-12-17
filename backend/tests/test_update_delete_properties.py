"""Property tests for the admin update and delete endpoints.

Feature: model-listing-site
Uses an in-memory SQLite database (foreign keys enabled) and FakeStorage.
"""
from datetime import datetime, timezone
from decimal import Decimal

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from hypothesis import given, settings, strategies as st
from sqlalchemy import create_engine, event, func, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.db import get_db
from app.deps import get_current_admin, get_storage
from app.models import Profile, ProfilePhoto
from app.routers import admin
from app.schemas import ProfileCreate
from app.services.profiles import UploadedFile, create_profile
from tests.fake_storage import FakeStorage

JPEG = b"\xff\xd8\xff\xe0" + b"\x00" * 16
PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 16


class Env:
    """Fresh app, database and storage for one Hypothesis example."""

    def __init__(self) -> None:
        engine = create_engine(
            "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
        )

        @event.listens_for(engine, "connect")
        def _fk_on(dbapi_conn, _record):  # enforce ON DELETE CASCADE like PostgreSQL
            dbapi_conn.execute("PRAGMA foreign_keys=ON")

        Profile.__table__.create(engine)
        ProfilePhoto.__table__.create(engine)
        self.factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
        self.storage = FakeStorage()

        app = FastAPI()
        app.include_router(admin.router)

        def override_db():
            db = self.factory()
            try:
                yield db
            finally:
                db.close()

        app.dependency_overrides[get_db] = override_db
        app.dependency_overrides[get_storage] = lambda: self.storage
        app.dependency_overrides[get_current_admin] = lambda: object()
        self.client = TestClient(app)

    def create(self, n_photos: int, **overrides) -> int:
        fields = {
            "name": "Initial name",
            "description": "Initial description",
            "height": "170 cm",
            "location": "Initial city",
            "phone": "+5511999990000",
            "price": Decimal("100.00"),
            "active": True,
        }
        fields.update(overrides)
        files = [
            UploadedFile(f"{i}.jpg", "image/jpeg", JPEG + bytes([i])) for i in range(n_photos)
        ]
        with self.factory() as db:
            return create_profile(db, self.storage, ProfileCreate(**fields), files).id

    def get(self, profile_id: int) -> dict:
        r = self.client.get(f"/api/admin/profiles/{profile_id}")
        assert r.status_code == 200
        return r.json()

    def row_count(self, model) -> int:
        with self.factory() as db:
            return db.scalar(select(func.count()).select_from(model))


def _utc(dt: datetime) -> datetime:
    return dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt.astimezone(timezone.utc)


def _check_photo_invariants(data: dict, storage: FakeStorage) -> None:
    photos = data["photos"]
    assert len(photos) >= 1
    assert [p["position"] for p in photos] == list(range(len(photos)))
    urls = [p["url"] for p in photos]
    assert data["cover_photo_url"] in urls
    for url in urls:
        assert storage.key_from_url(url) in storage.objects


_word = st.text(alphabet="abcdefghijklmnopqrstuvwxyz0123456789", min_size=1, max_size=20)
_price = st.decimals(min_value=0, max_value=100000, places=2)


# --------------------------------------------------------------------------
# Property 11
# --------------------------------------------------------------------------
@settings(max_examples=100, deadline=None)
@given(data=st.data())
def test_property_11_photo_position_and_cover_invariants(data):
    """Feature: model-listing-site, Property 11: Photo position and cover invariants

    **Validates: Requirements 10.2, 11.3, 11.5, 11.6, 11.7, 11.8**
    """
    env = Env()
    n0 = data.draw(st.integers(min_value=1, max_value=4))
    cover_index = data.draw(st.integers(min_value=0, max_value=n0 - 1))
    files = [("files", (f"{i}.jpg", JPEG + bytes([i]), "image/jpeg")) for i in range(n0)]
    r = env.client.post(
        "/api/admin/profiles",
        data={
            "name": "n", "description": "d", "height": "h", "location": "l",
            "phone": "p", "cover_index": str(cover_index),
        },
        files=files,
    )
    assert r.status_code == 201
    state = r.json()
    lid = state["id"]
    _check_photo_invariants(state, env.storage)
    assert state["cover_photo_url"] == state["photos"][cover_index]["url"]

    for _ in range(data.draw(st.integers(min_value=1, max_value=5))):
        before = env.get(lid)
        photos = before["photos"]
        ids = [p["id"] for p in photos]
        op = data.draw(st.sampled_from(["add", "remove", "reorder", "cover", "add_cover"]))
        form: dict[str, str] = {}
        files = []

        if op in ("add", "add_cover"):
            k = data.draw(st.integers(min_value=1, max_value=3))
            files = [("files", (f"n{i}.png", PNG + bytes([i]), "image/png")) for i in range(k)]
            if op == "add_cover":
                form["cover"] = f"new:{data.draw(st.integers(min_value=0, max_value=k - 1))}"
        elif op == "remove":
            removed = data.draw(st.lists(st.sampled_from(ids), unique=True, max_size=len(ids)))
            form["remove_photo_ids"] = str(removed).replace(" ", "")
        elif op == "reorder":
            order = data.draw(st.permutations(ids))
            form["photo_order"] = str(list(order)).replace(" ", "")
        else:  # cover
            form["cover"] = str(data.draw(st.sampled_from(ids)))

        r = env.client.patch(f"/api/admin/profiles/{lid}", data=form, files=files or None)
        if op == "remove" and set(json_ids(form)) == set(ids):
            assert r.status_code == 422  # Req 11.8
            assert env.get(lid) == before
            continue
        assert r.status_code == 200, r.text
        after = r.json()
        _check_photo_invariants(after, env.storage)
        after_urls = [p["url"] for p in after["photos"]]

        if op == "reorder":
            assert [p["id"] for p in after["photos"]] == list(order)
        if op in ("add", "add_cover"):
            assert len(after_urls) == len(photos) + len(files)
            assert after_urls[: len(photos)] == [p["url"] for p in photos]
        if "cover" in form:
            if form["cover"].startswith("new:"):
                assert after["cover_photo_url"] == after_urls[len(photos) + int(form["cover"][4:])]
            else:
                assert after["cover_photo_url"] == photos[ids.index(int(form["cover"]))]["url"]
        elif before["cover_photo_url"] in after_urls:
            assert after["cover_photo_url"] == before["cover_photo_url"]
        else:  # cover removed without replacement
            assert after["cover_photo_url"] == after_urls[0]
        state = after


def json_ids(form: dict[str, str]) -> list[int]:
    import json

    return json.loads(form["remove_photo_ids"])


# --------------------------------------------------------------------------
# Property 14
# --------------------------------------------------------------------------
@settings(max_examples=100, deadline=None)
@given(
    supplied=st.fixed_dictionaries(
        {},
        optional={
            "name": _word,
            "description": _word,
            "height": _word,
            "location": _word,
            "phone": _word,
            "price": _price,
            "active": st.booleans(),
        },
    ),
    initial_active=st.booleans(),
)
def test_property_14_partial_update(supplied, initial_active):
    """Feature: model-listing-site, Property 14: Partial update

    **Validates: Requirements 11.1, 6.7**
    """
    env = Env()
    lid = env.create(2, active=initial_active)
    with env.factory() as db:
        profile = db.get(Profile, lid)
        before = {
            k: getattr(profile, k)
            for k in ("name", "description", "height", "location", "phone", "price", "active")
        }
        before_updated = _utc(profile.updated_at)
        before_photos = [(p.id, p.url, p.position) for p in profile.photos]
        before_cover = profile.cover_photo_url

    form = {k: (str(v).lower() if isinstance(v, bool) else str(v)) for k, v in supplied.items()}
    r = env.client.patch(f"/api/admin/profiles/{lid}", data=form)
    assert r.status_code == 200, r.text

    with env.factory() as db:
        profile = db.get(Profile, lid)
        for key, old in before.items():
            expected = supplied.get(key, old)
            actual = getattr(profile, key)
            if key == "price":
                assert Decimal(str(actual)) == Decimal(str(expected))
            else:
                assert actual == expected
        assert _utc(profile.updated_at) >= before_updated
        assert [(p.id, p.url, p.position) for p in profile.photos] == before_photos
        assert profile.cover_photo_url == before_cover


# --------------------------------------------------------------------------
# Property 15
# --------------------------------------------------------------------------
@settings(max_examples=100, deadline=None)
@given(data=st.data())
def test_property_15_photo_removal_deletes_stored_files(data):
    """Feature: model-listing-site, Property 15: Photo removal deletes stored files

    **Validates: Requirements 11.4**
    """
    env = Env()
    n = data.draw(st.integers(min_value=2, max_value=6))
    lid = env.create(n)
    photos = env.get(lid)["photos"]
    removed = data.draw(
        st.lists(st.sampled_from(photos), unique_by=lambda p: p["id"], max_size=n - 1)
    )
    removed_ids = {p["id"] for p in removed}

    r = env.client.patch(
        f"/api/admin/profiles/{lid}",
        data={"remove_photo_ids": str(sorted(removed_ids)).replace(" ", "")},
    )
    assert r.status_code == 200, r.text

    after_ids = {p["id"] for p in r.json()["photos"]}
    assert after_ids == {p["id"] for p in photos} - removed_ids
    with env.factory() as db:
        rows = set(db.scalars(select(ProfilePhoto.id).where(ProfilePhoto.profile_id == lid)))
    assert rows == after_ids
    for p in photos:
        key = env.storage.key_from_url(p["url"])
        assert (key in env.storage.objects) == (p["id"] not in removed_ids)


# --------------------------------------------------------------------------
# Property 16
# --------------------------------------------------------------------------
@settings(max_examples=100, deadline=None)
@given(n=st.integers(min_value=1, max_value=6), others=st.integers(min_value=0, max_value=2))
def test_property_16_delete_removes_everything(n, others):
    """Feature: model-listing-site, Property 16: Delete removes everything

    **Validates: Requirements 6.5, 12.1**
    """
    env = Env()
    lid = env.create(n)
    other_ids = [env.create(1) for _ in range(others)]
    keys = {env.storage.key_from_url(p["url"]) for p in env.get(lid)["photos"]}
    other_keys = {
        env.storage.key_from_url(env.get(o)["photos"][0]["url"]) for o in other_ids
    }
    assert keys <= env.storage.objects.keys()

    r = env.client.delete(f"/api/admin/profiles/{lid}")
    assert r.status_code == 204

    with env.factory() as db:
        assert db.get(Profile, lid) is None
        assert db.scalar(
            select(func.count()).select_from(ProfilePhoto).where(ProfilePhoto.profile_id == lid)
        ) == 0
    assert keys.isdisjoint(env.storage.objects.keys())
    assert other_keys <= env.storage.objects.keys()
    assert env.row_count(Profile) == others
    assert env.row_count(ProfilePhoto) == others


# --------------------------------------------------------------------------
# Example tests: unknown id (Req 11.9, 12.2)
# --------------------------------------------------------------------------
def test_update_unknown_id_returns_404():
    env = Env()
    r = env.client.patch("/api/admin/profiles/9999", data={"name": "x"})
    assert r.status_code == 404


def test_delete_unknown_id_returns_404():
    env = Env()
    r = env.client.delete("/api/admin/profiles/9999")
    assert r.status_code == 404


@pytest.mark.parametrize("field", ["name", "description", "height", "location", "phone"])
@pytest.mark.parametrize("value", ["", "   "])
def test_update_empty_required_field_returns_422_and_changes_nothing(field, value):
    env = Env()
    profile_id = env.create(1)
    before = env.get(profile_id)
    r = env.client.patch(f"/api/admin/profiles/{profile_id}", data={field: value})
    assert r.status_code == 422
    assert env.get(profile_id) == before
