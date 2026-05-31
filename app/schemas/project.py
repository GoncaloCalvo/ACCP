import uuid
from datetime import datetime
from typing import Any, Optional

from pydantic import BaseModel, ConfigDict


class ProjectCreate(BaseModel):
    name: str
    description: Optional[str] = None
    metadata: dict[str, Any] = {}


class ProjectResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    owner_id: uuid.UUID
    name: str
    description: Optional[str]
    created_at: datetime


class ProjectListItem(BaseModel):
    id: uuid.UUID
    name: str
    document_count: int


class ProjectDetailResponse(BaseModel):
    id: uuid.UUID
    name: str
    document_count: int
    active_rule_count: int
    metadata: dict[str, Any]


class ProjectListResponse(BaseModel):
    items: list[ProjectListItem]
    total: int
    page: int
    page_size: int
