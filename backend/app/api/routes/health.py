from typing import Literal

from fastapi import APIRouter
from pydantic import BaseModel

router = APIRouter(tags=["health"])



@router.get("/health")
async def health_check():
    """Report whether the API process is available."""
    return {
        "code": 0,
        "data": None,
        "message": "API is healthy.",
    }
