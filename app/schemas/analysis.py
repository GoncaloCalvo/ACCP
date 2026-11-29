import uuid
from datetime import datetime
from typing import Any, Optional

from pydantic import BaseModel, ConfigDict


class AnalysisRequest(BaseModel):
    project_id: uuid.UUID
    document_id: uuid.UUID
    version_id: uuid.UUID
    analysis_mode: str = "FULL"
    top_k_rules: int = 15


class AnalysisSubmitResponse(BaseModel):
    report_id: uuid.UUID
    status: str


class AnalysisReportResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    report_id: uuid.UUID
    status: str
    # What was analyzed (MDD v1.10.0) — lets the SPA fetch the version's text.
    project_id: uuid.UUID
    document_id: uuid.UUID
    document_title: str
    version_id: uuid.UUID
    version_number: int
    report: Optional[dict[str, Any]]
    created_at: datetime
    completed_at: Optional[datetime]


class ReportListItem(BaseModel):
    report_id: uuid.UUID
    status: str
    target_document_title: Optional[str]
    created_at: datetime


class ReportListResponse(BaseModel):
    items: list[ReportListItem]
    total: int
