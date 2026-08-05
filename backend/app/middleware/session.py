from starlette.datastructures import Headers
from starlette.types import ASGIApp, Receive, Scope, Send

SESSION_ID_HEADER = "X-Session-ID"


class SessionIdMiddleware:
    """Copy the raw session ID header into the request state."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        session_id = Headers(scope=scope).get(SESSION_ID_HEADER)
        scope.setdefault("state", {})["session_id"] = session_id
        await self.app(scope, receive, send)
