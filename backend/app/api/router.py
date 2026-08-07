from fastapi import APIRouter

from backend.app.api.routes.auth import router as auth_router
from backend.app.api.routes.chat import router as chat_router
from backend.app.api.routes.chat_sessions import router as chat_sessions_router
from backend.app.api.routes.health import router as health_router
from backend.app.api.routes.memories import router as memories_router

api_router = APIRouter()
api_router.include_router(health_router)
api_router.include_router(auth_router)
api_router.include_router(chat_sessions_router)
api_router.include_router(chat_router)
api_router.include_router(memories_router)
