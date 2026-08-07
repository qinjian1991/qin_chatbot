from fastapi import APIRouter, Depends, HTTPException, Query, Response, status

from backend.app.api.dependencies import get_current_user_id
from backend.app.schemas.memory import (
    MemoryResponse,
    MemoryUpdateRequest,
)
from backend.app.services.memory import (
    MemoryNotFoundError,
    MemoryService,
    MemoryUnavailableError,
    get_memory_service,
)


router = APIRouter(prefix="/api/v1", tags=["memories"])


@router.get("/memories", response_model=list[MemoryResponse])
async def list_memories(
    limit: int = Query(default=50, ge=1, le=100),
    user_id: int = Depends(get_current_user_id),
    memory_service: MemoryService = Depends(get_memory_service),
) -> list[MemoryResponse]:
    try:
        memories = await memory_service.list_memories(user_id, limit)
    except MemoryUnavailableError as exc:
        raise _memory_unavailable() from exc
    return [MemoryResponse.model_validate(memory) for memory in memories]


@router.patch("/memories/{memory_id}", response_model=MemoryResponse)
async def update_memory(
    memory_id: str,
    request: MemoryUpdateRequest,
    user_id: int = Depends(get_current_user_id),
    memory_service: MemoryService = Depends(get_memory_service),
) -> MemoryResponse:
    try:
        memory = await memory_service.update_memory(
            user_id,
            memory_id,
            request.memory.strip(),
        )
    except MemoryNotFoundError as exc:
        raise _memory_not_found() from exc
    except MemoryUnavailableError as exc:
        raise _memory_unavailable() from exc
    return MemoryResponse.model_validate(memory)


@router.delete("/memories/{memory_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_memory(
    memory_id: str,
    user_id: int = Depends(get_current_user_id),
    memory_service: MemoryService = Depends(get_memory_service),
) -> Response:
    try:
        await memory_service.delete_memory(user_id, memory_id)
    except MemoryNotFoundError as exc:
        raise _memory_not_found() from exc
    except MemoryUnavailableError as exc:
        raise _memory_unavailable() from exc
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.delete("/memories", status_code=status.HTTP_204_NO_CONTENT)
async def delete_all_memories(
    user_id: int = Depends(get_current_user_id),
    memory_service: MemoryService = Depends(get_memory_service),
) -> Response:
    try:
        await memory_service.delete_all_memories(user_id)
    except MemoryUnavailableError as exc:
        raise _memory_unavailable() from exc
    return Response(status_code=status.HTTP_204_NO_CONTENT)


def _memory_not_found() -> HTTPException:
    return HTTPException(status_code=404, detail="Memory not found")


def _memory_unavailable() -> HTTPException:
    return HTTPException(status_code=503, detail="Long-term memory unavailable")

