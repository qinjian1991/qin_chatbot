from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class MemoryResponse(BaseModel):
    id: str
    memory: str
    created_at: datetime | None = None
    updated_at: datetime | None = None


class MemoryUpdateRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    memory: str = Field(min_length=1, max_length=2_000)

