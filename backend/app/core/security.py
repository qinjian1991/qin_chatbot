from datetime import datetime, timedelta, timezone

import jwt
from jwt.exceptions import InvalidTokenError
from pwdlib import PasswordHash

from backend.app.core.config import settings


class TokenValidationError(ValueError):
    """Raised when an access token cannot be trusted."""


password_hasher = PasswordHash.recommended()
DUMMY_PASSWORD_HASH = password_hasher.hash("dummy-password-for-timing-safety")


def hash_password(password: str) -> str:
    return password_hasher.hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    return password_hasher.verify(password, password_hash)


def create_access_token(user_id: int) -> tuple[str, int]:
    expires_in = settings.jwt_access_token_expire_minutes * 60
    now = datetime.now(timezone.utc)
    token = jwt.encode(
        {
            "sub": str(user_id),
            "type": "access",
            "iat": now,
            "exp": now + timedelta(seconds=expires_in),
            "iss": settings.jwt_issuer,
        },
        settings.jwt_secret_key.get_secret_value(),
        algorithm=settings.jwt_algorithm,
    )
    return token, expires_in


def decode_access_token(token: str) -> int:
    try:
        payload = jwt.decode(
            token,
            settings.jwt_secret_key.get_secret_value(),
            algorithms=[settings.jwt_algorithm],
            issuer=settings.jwt_issuer,
            options={"require": ["sub", "type", "iat", "exp", "iss"]},
        )
        if payload.get("type") != "access":
            raise TokenValidationError("unexpected token type")
        user_id = int(payload["sub"])
        if user_id <= 0:
            raise TokenValidationError("invalid token subject")
        return user_id
    except (InvalidTokenError, KeyError, TypeError, ValueError) as exc:
        raise TokenValidationError("invalid access token") from exc
