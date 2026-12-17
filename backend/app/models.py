from datetime import datetime
from decimal import Decimal

from sqlalchemy import DateTime, ForeignKey, Numeric, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db import Base


class Profile(Base):
    __tablename__ = "profile"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(120))
    description: Mapped[str] = mapped_column(Text)
    height: Mapped[str] = mapped_column(String(32))
    location: Mapped[str] = mapped_column(String(120))
    price: Mapped[Decimal | None] = mapped_column(Numeric(10, 2), nullable=True)
    cover_photo_url: Mapped[str] = mapped_column(String(1024))
    phone: Mapped[str] = mapped_column(String(32))
    active: Mapped[bool] = mapped_column(default=True, server_default="true", index=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )
    photos: Mapped[list["ProfilePhoto"]] = relationship(
        order_by="ProfilePhoto.position",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )


class ProfilePhoto(Base):
    __tablename__ = "profile_photo"

    id: Mapped[int] = mapped_column(primary_key=True)
    profile_id: Mapped[int] = mapped_column(
        ForeignKey("profile.id", ondelete="CASCADE"), index=True
    )
    url: Mapped[str] = mapped_column(String(1024))
    position: Mapped[int]


class User(Base):
    __tablename__ = "user_account"  # "user" is reserved in PostgreSQL

    id: Mapped[int] = mapped_column(primary_key=True)
    username: Mapped[str] = mapped_column(String(64), unique=True)
    password_hash: Mapped[str] = mapped_column(String(128))
