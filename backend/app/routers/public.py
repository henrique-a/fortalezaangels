from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import Profile
from app.schemas import ProfileSummaryOut, PublicProfileOut

router = APIRouter(prefix="/api/profiles", tags=["public"])


@router.get("", response_model=list[ProfileSummaryOut])
def list_profiles(db: Session = Depends(get_db)) -> list[Profile]:
    """Active profiles only, newest first."""
    stmt = (
        select(Profile)
        .where(Profile.active.is_(True))
        .order_by(Profile.created_at.desc(), Profile.id.desc())
    )
    return list(db.scalars(stmt))


@router.get("/{profile_id}", response_model=PublicProfileOut)
def get_profile(profile_id: int, db: Session = Depends(get_db)) -> PublicProfileOut:
    """Active profile detail with ordered photo URLs; 404 if inactive or missing."""
    profile = db.get(Profile, profile_id)
    if profile is None or not profile.active:
        raise HTTPException(status_code=404, detail="Profile not found")
    photos = sorted(profile.photos, key=lambda p: p.position)
    return PublicProfileOut(
        id=profile.id,
        name=profile.name,
        description=profile.description,
        height=profile.height,
        location=profile.location,
        price=profile.price,
        phone=profile.phone,
        cover_photo_url=profile.cover_photo_url,
        photos=[p.url for p in photos],
    )
