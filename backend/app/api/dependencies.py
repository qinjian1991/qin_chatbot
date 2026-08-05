from uuid import UUID

from fastapi import HTTPException, Request, status

from backend.app.middleware import SESSION_ID_HEADER


def get_current_user_id(request: Request) -> int:
    """Return the authenticated user ID injected by the JWT middleware."""
    return request.state.user_id


def get_session_id(request: Request) -> UUID:
    """Require and validate a UUID session ID for routes that need one."""
    session_id = getattr(request.state, "session_id", None)
    if session_id is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Missing {SESSION_ID_HEADER} header",
        )
    try:
        return UUID(session_id)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid {SESSION_ID_HEADER} header",
        ) from exc
