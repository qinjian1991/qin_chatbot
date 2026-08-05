from datetime import datetime, timezone

from sqlalchemy import or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.concurrency import run_in_threadpool

from backend.app.core.security import DUMMY_PASSWORD_HASH
from backend.app.core.security import create_access_token, hash_password
from backend.app.core.security import verify_password
from backend.app.models import User


class UserAlreadyExistsError(ValueError):
    """Raised when a username or email is already registered."""


class InvalidCredentialsError(ValueError):
    """Raised when a login attempt cannot be authenticated."""


class ActiveUserNotFoundError(LookupError):
    """Raised when an active user cannot be found."""


async def register_user(
    db: AsyncSession,
    username: str,
    password: str,
    email: str | None = None,
) -> User:
    normalized_username = username.strip().lower()
    normalized_email = email.lower() if email is not None else None
    filters = [User.username == normalized_username]
    if normalized_email is not None:
        filters.append(User.email == normalized_email)
    existing = await db.scalar(select(User.id).where(or_(*filters)))
    if existing is not None:
        raise UserAlreadyExistsError

    user = User(
        username=normalized_username,
        email=normalized_email,
        password_hash=await run_in_threadpool(hash_password, password),
    )
    db.add(user)
    try:
        await db.commit()
    except IntegrityError as exc:
        await db.rollback()
        raise UserAlreadyExistsError from exc
    await db.refresh(user)
    return user


async def authenticate_user(
    db: AsyncSession,
    username: str,
    password: str,
) -> tuple[str, int]:
    user = await db.scalar(
        select(User).where(
            User.username == username.strip().lower(),
            User.is_deleted.is_(False),
        )
    )
    password_hash = user.password_hash if user is not None else DUMMY_PASSWORD_HASH
    password_matches = await run_in_threadpool(
        verify_password,
        password,
        password_hash,
    )
    if user is None or not password_matches:
        raise InvalidCredentialsError

    user.last_login_at = datetime.now(timezone.utc)
    await db.commit()
    return create_access_token(user.id)


async def get_active_user(db: AsyncSession, user_id: int) -> User:
    user = await db.scalar(
        select(User).where(
            User.id == user_id,
            User.is_deleted.is_(False),
        )
    )
    if user is None:
        raise ActiveUserNotFoundError
    return user
