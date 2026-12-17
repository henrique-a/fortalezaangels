from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db import SessionLocal, get_engine
from app.models import User
from app.security import hash_password


def seed_admin(db: Session, username: str, password: str) -> bool:
    """Create the initial admin if absent. Returns True when a user was created."""
    existing = db.scalar(select(User).where(User.username == username))
    if existing is not None:
        return False
    db.add(User(username=username, password_hash=hash_password(password)))
    db.commit()
    return True


def main() -> None:
    settings = get_settings()
    with SessionLocal(bind=get_engine()) as db:
        created = seed_admin(db, settings.ADMIN_USERNAME, settings.ADMIN_PASSWORD)
    print("Admin created" if created else "Admin already exists")


if __name__ == "__main__":
    main()
