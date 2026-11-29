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


class ProjectLastReport(BaseModel):
    """The newest analysis report in a project (MDD v1.11.0)."""

    report_id: uuid.UUID
    status: str
    document_title: str
    # Derived from report_payload.conflicts; None unless status is COMPLETE.
    conflict_count: Optional[int]
    highest_severity: Optional[str]
    created_at: datetime


class ProjectListItem(BaseModel):
    id: uuid.UUID
    name: str
    description: Optional[str]
    created_at: datetime
    document_count: int
    active_rule_count: int
    last_report: Optional[ProjectLastReport]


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
