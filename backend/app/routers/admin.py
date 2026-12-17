import json
from contextlib import contextmanager
from typing import Any, Iterator

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, Response, UploadFile, status
from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.db import get_db
from app.deps import get_current_admin, get_storage
from app.models import Profile
from app.schemas import AdminProfileOut, AdminProfileSummaryOut, ProfileCreate
from app.services import profiles as service
from app.services.profiles import (
    ProfileNotFoundError,
    ProfileUpdate,
    ProfileValidationError,
    PhotoRef,
    UploadedFile,
)
from app.storage import PhotoStorage, StorageError

router = APIRouter(
    prefix="/api/admin/profiles",
    tags=["admin"],
    dependencies=[Depends(get_current_admin)],
)


@contextmanager
def _map_errors() -> Iterator[None]:
    """Translate service errors into HTTP errors."""
    try:
        yield
    except ProfileNotFoundError as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Profile not found") from exc
    except ProfileValidationError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc
    except ValidationError as exc:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_ENTITY, detail=_validation_detail(exc)
        ) from exc
    except StorageError as exc:
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, detail="Photo storage failure") from exc
    except SQLAlchemyError as exc:
        raise HTTPException(
            status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Database error"
        ) from exc


def _validation_detail(exc: ValidationError) -> list[dict[str, Any]]:
    return [
        {"loc": [str(p) for p in e["loc"]], "msg": e["msg"], "type": e["type"]}
        for e in exc.errors()
    ]


async def _read_files(files: list[UploadFile]) -> list[UploadedFile]:
    return [
        UploadedFile(
            filename=f.filename or "",
            content_type=f.content_type or "",
            data=await f.read(),
        )
        for f in files
    ]


def _parse_json(raw: str, field: str) -> Any:
    try:
        return json.loads(raw)
    except ValueError as exc:
        raise ProfileValidationError(f"{field} must be valid JSON") from exc


def _parse_int_list(raw: str | None, field: str) -> list[int]:
    if raw is None or raw == "":
        return []
    value = _parse_json(raw, field)
    if not isinstance(value, list) or not all(
        isinstance(v, int) and not isinstance(v, bool) for v in value
    ):
        raise ProfileValidationError(f"{field} must be a JSON array of integers")
    return value


def _parse_photo_order(raw: str | None) -> list[PhotoRef] | None:
    if raw is None or raw == "":
        return None
    value = _parse_json(raw, "photo_order")
    if not isinstance(value, list) or not all(
        isinstance(v, (int, str)) and not isinstance(v, bool) for v in value
    ):
        raise ProfileValidationError("photo_order must be a JSON array of ids or 'new:<i>'")
    return value


def _parse_ref(raw: str | None, field: str) -> PhotoRef | None:
    """Parse a photo reference: an existing photo id or 'new:<i>'."""
    if raw is None or raw == "":
        return None
    if raw.isdigit():
        return int(raw)
    if raw.startswith("new:"):
        return raw
    raise ProfileValidationError(f"{field} must be a photo id or 'new:<i>'")


def _parse_cover_index(raw: str | None) -> int | None:
    if raw is None or raw == "":
        return None
    if not raw.isdigit():
        raise ProfileValidationError("cover_index must be a non-negative integer")
    return int(raw)


@router.get("", response_model=list[AdminProfileSummaryOut])
def list_all(db: Session = Depends(get_db)) -> list[Profile]:
    """All profiles, active or not, newest first."""
    stmt = select(Profile).order_by(Profile.created_at.desc(), Profile.id.desc())
    return list(db.scalars(stmt))


@router.get("/{profile_id}", response_model=AdminProfileOut)
def show(profile_id: int, db: Session = Depends(get_db)) -> Profile:
    profile = db.get(Profile, profile_id)
    if profile is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Profile not found")
    return profile


@router.post("", response_model=AdminProfileOut, status_code=status.HTTP_201_CREATED)
async def create(
    name: str | None = Form(None),
    description: str | None = Form(None),
    height: str | None = Form(None),
    location: str | None = Form(None),
    phone: str | None = Form(None),
    price: str | None = Form(None),
    active: bool = Form(True),
    cover_index: str | None = Form(None),
    files: list[UploadFile] = File(default=[]),
    db: Session = Depends(get_db),
    storage: PhotoStorage = Depends(get_storage),
) -> Profile:
    uploaded = await _read_files(files)
    with _map_errors():
        raw = {
            "name": name,
            "description": description,
            "height": height,
            "location": location,
            "phone": phone,
            "price": price if price not in (None, "") else None,
            "active": active,
        }
        fields = ProfileCreate.model_validate({k: v for k, v in raw.items() if v is not None})
        return service.create_profile(
            db, storage, fields, uploaded, _parse_cover_index(cover_index)
        )


@router.patch("/{profile_id}", response_model=AdminProfileOut)
async def update(
    profile_id: int,
    request: Request,
    name: str | None = Form(None),
    description: str | None = Form(None),
    height: str | None = Form(None),
    location: str | None = Form(None),
    phone: str | None = Form(None),
    price: str | None = Form(None),
    clear_price: bool = Form(False),
    active: bool | None = Form(None),
    remove_photo_ids: str | None = Form(None),
    photo_order: str | None = Form(None),
    cover: str | None = Form(None),
    files: list[UploadFile] = File(default=[]),
    db: Session = Depends(get_db),
    storage: PhotoStorage = Depends(get_storage),
) -> Profile:
    uploaded = await _read_files(files)
    with _map_errors():
        raw = {
            "name": name,
            "description": description,
            "height": height,
            "location": location,
            "phone": phone,
            "price": price,
            "active": active,
        }
        # Form(None) treats an empty value as omitted; a required text field that was
        # sent but empty must fail validation (422) instead of being ignored.
        form = await request.form()
        for key in ("name", "description", "height", "location", "phone"):
            if raw[key] is None and key in form and isinstance(form[key], str):
                raw[key] = form[key]
        # Only supplied fields are passed so model_fields_set reflects the request.
        supplied = {k: v for k, v in raw.items() if v is not None}
        fields = ProfileUpdate.model_validate({**supplied, "clear_price": clear_price})
        return service.update_profile(
            db,
            storage,
            profile_id,
            fields,
            new_files=uploaded,
            remove_photo_ids=_parse_int_list(remove_photo_ids, "remove_photo_ids"),
            photo_order=_parse_photo_order(photo_order),
            cover=_parse_ref(cover, "cover"),
        )


@router.delete("/{profile_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete(
    profile_id: int,
    db: Session = Depends(get_db),
    storage: PhotoStorage = Depends(get_storage),
) -> Response:
    with _map_errors():
        service.delete_profile(db, storage, profile_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
