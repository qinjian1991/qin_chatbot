from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from backend.app.api.router import api_router
from backend.app.core.checkpointer import close_checkpointer, open_checkpointer
from backend.app.core.database import close_database
from backend.app.core.memory import close_memory_client, open_memory_client
from backend.app.middleware import JWTAuthenticationMiddleware, SessionIdMiddleware


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None]:
    """Manage application-wide startup and shutdown tasks."""
    await open_checkpointer()
    await open_memory_client()
    try:
        yield
    finally:
        await close_memory_client()
        await close_checkpointer()
        await close_database()


app = FastAPI(
    title="Qin Chatbot API",
    description="Backend API for Qin Chatbot.",
    version="0.1.0",
    lifespan=lifespan,
)

app.add_middleware(SessionIdMiddleware)
app.add_middleware(JWTAuthenticationMiddleware)
app.include_router(api_router)
