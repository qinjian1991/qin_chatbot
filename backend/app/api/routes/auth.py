from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.api.dependencies import get_current_user_id
from backend.app.core.database import get_db_session
from backend.app.models import User
from backend.app.schemas.auth import LoginRequest, RegisterRequest
from backend.app.schemas.auth import TokenResponse, UserResponse
from backend.app.services.auth import ActiveUserNotFoundError
from backend.app.services.auth import InvalidCredentialsError
from backend.app.services.auth import UserAlreadyExistsError
from backend.app.services.auth import authenticate_user, get_active_user, register_user

router = APIRouter(prefix="/api/v1/auth", tags=["auth"])


@router.post(
    "/register",
    response_model=UserResponse,
    status_code=status.HTTP_201_CREATED,
)
async def register(
    request: RegisterRequest,
    session: AsyncSession = Depends(get_db_session),
) -> User:
    """Register a user with an Argon2 password hash."""
    try:
        return await register_user(
            session,
            request.username,
            request.password.get_secret_value(),
            str(request.email) if request.email is not None else None,
        )
    except UserAlreadyExistsError as exc:
        raise HTTPException(
            status_code=409,
            detail="Username or email already exists",
        ) from exc


@router.post("/login", response_model=TokenResponse)
async def login(
    request: LoginRequest,
    session: AsyncSession = Depends(get_db_session),
) -> TokenResponse:
    """Authenticate credentials and issue a short-lived access token."""
    try:
        access_token, expires_in = await authenticate_user(
            session,
            request.username,
            request.password.get_secret_value(),
        )
    except InvalidCredentialsError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect username or password",
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc
    return TokenResponse(access_token=access_token, expires_in=expires_in)


@router.get("/me", response_model=UserResponse)
async def current_user(
    user_id: int = Depends(get_current_user_id),
    session: AsyncSession = Depends(get_db_session),
) -> User:
    """Return the authenticated, non-deleted user."""
    try:
        return await get_active_user(session, user_id)
    except ActiveUserNotFoundError as exc:
        raise HTTPException(
            status_code=401,
            detail="Invalid authentication credentials",
        ) from exc
