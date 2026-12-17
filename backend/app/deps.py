import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import User
from app.security import decode_access_token
from app.storage import PhotoStorage

_bearer = HTTPBearer(auto_error=False)


def _unauthorized() -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Not authenticated",
        headers={"WWW-Authenticate": "Bearer"},
    )


def get_current_admin(
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer),
    db: Session = Depends(get_db),
) -> User:
    if credentials is None:
        raise _unauthorized()
    try:
        claims = decode_access_token(credentials.credentials)
    except jwt.PyJWTError:
        raise _unauthorized()
    user = db.scalar(select(User).where(User.username == str(claims["sub"])))
    if user is None:
        raise _unauthorized()
    return user


def get_storage() -> "PhotoStorage":
    """Photo storage dependency. Tests override it with an in-memory fake."""
    from app.config import get_settings
    from app.storage import S3PhotoStorage

    s = get_settings()
    return S3PhotoStorage(
        bucket=s.S3_BUCKET,
        region=s.AWS_REGION,
        access_key_id=s.AWS_ACCESS_KEY_ID,
        secret_access_key=s.AWS_SECRET_ACCESS_KEY,
    )
