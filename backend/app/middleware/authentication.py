from sqlalchemy import select
from starlette.datastructures import Headers
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Receive, Scope, Send

from backend.app.core.database import SessionFactory
from backend.app.core.security import TokenValidationError, decode_access_token
from backend.app.models import User


class JWTAuthenticationMiddleware:
    """Validate Bearer access tokens before protected HTTP requests."""

    _public_paths = frozenset(
        {
            "/health",
            "/openapi.json",
            "/api/v1/auth/register",
            "/api/v1/auth/login",
        }
    )
    _public_prefixes = ("/docs", "/redoc")

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http" or self._is_public(scope):
            await self.app(scope, receive, send)
            return

        authorization = Headers(scope=scope).get("authorization", "")
        scheme, _, token = authorization.partition(" ")
        if scheme.lower() != "bearer" or not token:
            await self._unauthorized(scope, receive, send)
            return

        try:
            user_id = decode_access_token(token)
        except TokenValidationError:
            await self._unauthorized(scope, receive, send)
            return
        if not await _active_user_exists(user_id):
            await self._unauthorized(scope, receive, send)
            return

        scope.setdefault("state", {})["user_id"] = user_id
        await self.app(scope, receive, send)

    def _is_public(self, scope: Scope) -> bool:
        if scope.get("method") == "OPTIONS":
            return True
        path = scope.get("path", "")
        return path in self._public_paths or any(
            path == prefix or path.startswith(f"{prefix}/")
            for prefix in self._public_prefixes
        )

    @staticmethod
    async def _unauthorized(scope: Scope, receive: Receive, send: Send) -> None:
        response = JSONResponse(
            {"detail": "Invalid or missing authentication credentials"},
            status_code=401,
            headers={"WWW-Authenticate": "Bearer"},
        )
        await response(scope, receive, send)


async def _active_user_exists(user_id: int) -> bool:
    async with SessionFactory() as session:
        result = await session.scalar(
            select(User.id).where(
                User.id == user_id,
                User.is_deleted.is_(False),
            )
        )
        return result is not None
