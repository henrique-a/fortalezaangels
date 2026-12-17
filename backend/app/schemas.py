from datetime import datetime
from decimal import Decimal
from typing import Annotated

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    PlainSerializer,
    StringConstraints,
    field_validator,
)

# Price is stored as Decimal and serialized as a JSON number (Req 7.4).
PriceNumber = Annotated[Decimal, PlainSerializer(lambda v: float(v), return_type=float)]


def _non_empty(max_length: int) -> type:
    return Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=1, max_length=max_length)
    ]


class ProfileCreate(BaseModel):
    """Scalar fields of a create request (files are handled separately)."""

    name: _non_empty(120)  # type: ignore[valid-type]
    description: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]
    height: _non_empty(32)  # type: ignore[valid-type]
    location: _non_empty(120)  # type: ignore[valid-type]
    phone: _non_empty(32)  # type: ignore[valid-type]
    price: Decimal | None = Field(default=None, ge=0, max_digits=10, decimal_places=2)
    active: bool = True

    @field_validator("price")
    @classmethod
    def _finite(cls, v: Decimal | None) -> Decimal | None:
        if v is not None and not v.is_finite():
            raise ValueError("price must be finite")
        return v


class PhotoOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    url: str
    position: int


class ProfileSummaryOut(BaseModel):
    """Public list item."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    cover_photo_url: str


class AdminProfileSummaryOut(ProfileSummaryOut):
    active: bool


class PublicProfileOut(BaseModel):
    """Public detail: ordered photo URLs only."""

    id: int
    name: str
    description: str
    height: str
    location: str
    price: PriceNumber | None
    phone: str
    cover_photo_url: str
    photos: list[str]


class AdminProfileOut(BaseModel):
    """Full admin detail, including photo ids."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    description: str
    height: str
    location: str
    price: PriceNumber | None
    phone: str
    cover_photo_url: str
    active: bool
    created_at: datetime
    updated_at: datetime
    photos: list[PhotoOut]
