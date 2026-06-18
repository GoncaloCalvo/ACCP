import uuid
from datetime import datetime
from typing import Any, Optional

from pydantic import BaseModel, ConfigDict


class DocumentVersionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    version_id: uuid.UUID
    version_number: int
    file_name: str
    status: str
    created_at: datetime


class DocumentUploadResponse(BaseModel):
    document_id: uuid.UUID
    version_id: uuid.UUID
    version_number: int
    status: str


class DocumentResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    project_id: uuid.UUID
    title: str
    document_type: str
    current_version_number: Optional[int]
    created_at: datetime


class DocumentHistoryResponse(BaseModel):
    document_id: uuid.UUID
    versions: list[DocumentVersionResponse]


class DocumentTextResponse(BaseModel):
    version_id: uuid.UUID
    version_number: int
    extracted_text: Optional[str]
    character_count: int


class DocumentListItem(BaseModel):
    document_id: uuid.UUID
    title: str
    document_type: str
    latest_version_id: uuid.UUID
    latest_version_number: int
    latest_version_status: str
    created_at: datetime


class DocumentListResponse(BaseModel):
    items: list[DocumentListItem]
    total: int
