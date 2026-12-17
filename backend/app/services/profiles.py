import logging
from dataclasses import dataclass
from datetime import datetime, timezone
from decimal import Decimal
from typing import Annotated, Sequence

from pydantic import BaseModel, Field, StringConstraints, field_validator
from sqlalchemy.orm import Session

from app.models import Profile, ProfilePhoto
from app.schemas import ProfileCreate
from app.storage import PhotoStorage

logger = logging.getLogger(__name__)

_OptStr120 = Annotated[
    str | None, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)
]
_OptStr32 = Annotated[
    str | None, StringConstraints(strip_whitespace=True, min_length=1, max_length=32)
]
_OptText = Annotated[str | None, StringConstraints(strip_whitespace=True, min_length=1)]

MAX_FILE_SIZE = 10 * 1024 * 1024  # 10 MB
MAX_FILES = 20
ALLOWED_CONTENT_TYPES = ("image/jpeg", "image/png", "image/webp")


class ProfileValidationError(ValueError):
    """Request violates a validation rule. Mapped to HTTP 422 by the router."""


@dataclass
class UploadedFile:
    filename: str
    content_type: str
    data: bytes


def _matches_magic_bytes(content_type: str, data: bytes) -> bool:
    if content_type == "image/jpeg":
        return data.startswith(b"\xff\xd8\xff")
    if content_type == "image/png":
        return data.startswith(b"\x89PNG\r\n\x1a\n")
    if content_type == "image/webp":
        return len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WEBP"
    return False


def validate_files(
    files: Sequence[UploadedFile],
    *,
    require_at_least_one: bool = True,
    max_size: int = MAX_FILE_SIZE,
    max_files: int = MAX_FILES,
) -> None:
    """Raise ProfileValidationError unless the files satisfy Req 10.4 and 10.5."""
    if require_at_least_one and len(files) == 0:
        raise ProfileValidationError("At least one image file is required")
    if len(files) > max_files:
        raise ProfileValidationError(f"At most {max_files} files are allowed")
    for i, f in enumerate(files):
        if f.content_type not in ALLOWED_CONTENT_TYPES:
            raise ProfileValidationError(
                f"File {i} has unsupported type {f.content_type!r}; use JPEG, PNG or WebP"
            )
        if len(f.data) > max_size:
            raise ProfileValidationError(f"File {i} exceeds the maximum size of {max_size} bytes")
        if not _matches_magic_bytes(f.content_type, f.data):
            raise ProfileValidationError(f"File {i} content does not match type {f.content_type}")


def create_profile(
    db: Session,
    storage: PhotoStorage,
    fields: ProfileCreate,
    files: Sequence[UploadedFile],
    cover_index: int | None = None,
) -> Profile:
    """Validate, upload files in order, insert rows and commit.

    Raises ProfileValidationError (422) before any side effect, StorageError (502)
    if an upload fails (already uploaded files are deleted). Any DB failure rolls
    back, deletes the uploaded files and is re-raised.
    """
    validate_files(files)
    if cover_index is not None and not 0 <= cover_index < len(files):
        raise ProfileValidationError("cover_index does not reference a submitted file")

    uploaded: list[tuple[str, str]] = []  # (key, url)
    try:
        for f in files:
            uploaded.append(storage.upload(f.data, f.content_type))
    except Exception:
        _cleanup(storage, [key for key, _ in uploaded])
        raise

    try:
        cover_url = uploaded[cover_index or 0][1]
        profile = Profile(
            name=fields.name,
            description=fields.description,
            height=fields.height,
            location=fields.location,
            phone=fields.phone,
            price=fields.price,
            active=fields.active,
            cover_photo_url=cover_url,
            photos=[
                ProfilePhoto(url=url, position=pos) for pos, (_, url) in enumerate(uploaded)
            ],
        )
        db.add(profile)
        db.commit()
        db.refresh(profile)
    except Exception:
        db.rollback()
        _cleanup(storage, [key for key, _ in uploaded])
        raise
    return profile


def _cleanup(storage: PhotoStorage, keys: list[str]) -> None:
    """Best-effort compensating delete; never masks the original error."""
    if not keys:
        return
    try:
        storage.delete(keys)
    except Exception:
        pass


class ProfileNotFoundError(LookupError):
    """Profile id does not exist. Mapped to HTTP 404 by the router."""


class ProfileUpdate(BaseModel):
    """Scalar fields of an update request. Omitted fields stay unchanged."""

    name: _OptStr120 = None
    description: _OptText = None
    height: _OptStr32 = None
    location: _OptStr120 = None
    phone: _OptStr32 = None
    price: Decimal | None = Field(default=None, ge=0, max_digits=10, decimal_places=2)
    clear_price: bool = False
    active: bool | None = None

    @field_validator("price")
    @classmethod
    def _finite(cls, v: Decimal | None) -> Decimal | None:
        if v is not None and not v.is_finite():
            raise ValueError("price must be finite")
        return v


PhotoRef = int | str  # existing photo id, or "new:<i>" for the i-th new file

_SCALAR_FIELDS = ("name", "description", "height", "location", "phone", "active")


def _parse_new_ref(ref: PhotoRef, n_new: int) -> int | None:
    """Return the new-file index for a "new:<i>" token, None for an int id."""
    if isinstance(ref, bool):
        raise ProfileValidationError(f"Invalid photo reference {ref!r}")
    if isinstance(ref, int):
        return None
    if isinstance(ref, str) and ref.startswith("new:") and ref[4:].isdigit():
        idx = int(ref[4:])
        if idx < n_new:
            return idx
    raise ProfileValidationError(f"Invalid photo reference {ref!r}")


def update_profile(
    db: Session,
    storage: PhotoStorage,
    profile_id: int,
    fields: ProfileUpdate,
    new_files: Sequence[UploadedFile] = (),
    remove_photo_ids: Sequence[int] = (),
    photo_order: Sequence[PhotoRef] | None = None,
    cover: PhotoRef | None = None,
) -> Profile:
    """Partially update a profile in one transaction.

    Raises ProfileNotFoundError (404), ProfileValidationError (422, before any
    side effect) or StorageError (502). On any failure after uploads, the DB is
    rolled back and the newly uploaded files are deleted. Files of removed
    photos are deleted only after a successful commit.
    """
    profile = db.get(Profile, profile_id)
    if profile is None:
        raise ProfileNotFoundError(f"Profile {profile_id} not found")

    # --- Validation (no side effects) ---
    validate_files(new_files, require_at_least_one=False)
    if fields.clear_price and fields.price is not None:
        raise ProfileValidationError("price and clear_price are mutually exclusive")
    supplied = fields.model_fields_set
    for name in _SCALAR_FIELDS:
        if name in supplied and getattr(fields, name) is None:
            raise ProfileValidationError(f"{name} must not be null or empty")

    existing = {p.id: p for p in profile.photos}
    remove_ids = set(remove_photo_ids)
    if not remove_ids <= existing.keys():
        raise ProfileValidationError("remove_photo_ids references unknown photos")
    remaining = [p for p in profile.photos if p.id not in remove_ids]
    n_new = len(new_files)
    if not remaining and n_new == 0:
        raise ProfileValidationError("A profile must keep at least one photo")

    # Final order as tokens: existing ids (int) and "new:<i>" strings.
    ordered: list[PhotoRef] = []
    if photo_order is not None:
        for ref in photo_order:
            idx = _parse_new_ref(ref, n_new)
            token: PhotoRef = ref if idx is None else f"new:{idx}"
            if idx is None and (ref not in existing or ref in remove_ids):
                raise ProfileValidationError(f"photo_order references invalid photo {ref!r}")
            if token in ordered:
                raise ProfileValidationError(f"photo_order contains duplicate {ref!r}")
            ordered.append(token)
    ordered += [p.id for p in remaining if p.id not in ordered]
    ordered += [f"new:{i}" for i in range(n_new) if f"new:{i}" not in ordered]

    if cover is not None:
        idx = _parse_new_ref(cover, n_new)
        if idx is None and (cover not in existing or cover in remove_ids):
            raise ProfileValidationError("cover references a photo that is not kept")

    # --- Side effects ---
    uploaded: list[tuple[str, str]] = []
    try:
        for f in new_files:
            uploaded.append(storage.upload(f.data, f.content_type))
    except Exception:
        _cleanup(storage, [key for key, _ in uploaded])
        raise

    removed_urls = [existing[i].url for i in remove_ids]
    try:
        for name in _SCALAR_FIELDS:
            if name in supplied:
                setattr(profile, name, getattr(fields, name))
        if fields.clear_price:
            profile.price = None
        elif "price" in supplied and fields.price is not None:
            profile.price = fields.price

        by_token: dict[PhotoRef, ProfilePhoto] = {p.id: p for p in remaining}
        for i, (_, url) in enumerate(uploaded):
            by_token[f"new:{i}"] = ProfilePhoto(url=url, position=0)
        final = [by_token[t] for t in ordered]
        for pos, photo in enumerate(final):
            photo.position = pos
        profile.photos = final  # delete-orphan removes the dropped rows

        if cover is not None:
            profile.cover_photo_url = by_token[cover].url
        elif profile.cover_photo_url not in {p.url for p in final}:
            profile.cover_photo_url = final[0].url

        profile.updated_at = datetime.now(timezone.utc)
        db.commit()
        db.refresh(profile)
    except Exception:
        db.rollback()
        _cleanup(storage, [key for key, _ in uploaded])
        raise

    _delete_urls(storage, removed_urls)
    return profile


def delete_profile(db: Session, storage: PhotoStorage, profile_id: int) -> None:
    """Delete the profile row (photos cascade), commit, then delete stored files."""
    profile = db.get(Profile, profile_id)
    if profile is None:
        raise ProfileNotFoundError(f"Profile {profile_id} not found")
    urls = [p.url for p in profile.photos]
    db.delete(profile)
    db.commit()
    _delete_urls(storage, urls)


def _delete_urls(storage: PhotoStorage, urls: list[str]) -> None:
    """Best-effort post-commit deletion of stored files; failures are logged."""
    try:
        keys = [storage.key_from_url(u) for u in urls]
        if keys:
            storage.delete(keys)
    except Exception:
        logger.warning("Failed to delete stored photo files", exc_info=True)
