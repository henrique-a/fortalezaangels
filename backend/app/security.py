from datetime import datetime, timedelta, timezone

import bcrypt
import jwt

ALGORITHM = "HS256"
_BCRYPT_MAX_BYTES = 72


def _prepare(password: str) -> bytes:
    # bcrypt only uses the first 72 bytes; newer versions raise on longer input.
    return password.encode("utf-8")[:_BCRYPT_MAX_BYTES]


def hash_password(password: str) -> str:
    return bcrypt.hashpw(_prepare(password), bcrypt.gensalt()).decode("ascii")


def verify_password(password: str, password_hash: str) -> bool:
    try:
        return bcrypt.checkpw(_prepare(password), password_hash.encode("ascii"))
    except ValueError:
        return False


def create_access_token(
    sub: str, expires_minutes: int, secret: str | None = None
) -> str:
    if secret is None:
        from app.config import get_settings

        secret = get_settings().JWT_SECRET
    now = datetime.now(timezone.utc)
    claims = {
        "sub": sub,
        "iat": now,
        "exp": now + timedelta(minutes=expires_minutes),
    }
    return jwt.encode(claims, secret, algorithm=ALGORITHM)


def decode_access_token(token: str, secret: str | None = None) -> dict:
    """Decode and validate a token. Raises jwt.PyJWTError on any problem."""
    if secret is None:
        from app.config import get_settings

        secret = get_settings().JWT_SECRET
    return jwt.decode(
        token,
        secret,
        algorithms=[ALGORITHM],
        options={"require": ["exp", "sub", "iat"]},
    )
