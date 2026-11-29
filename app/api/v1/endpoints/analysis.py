import uuid

from fastapi import APIRouter, HTTPException, status
from sqlalchemy import select

from app.core.dependencies import CurrentUserId, DbSession
from app.db.models.continuity_rule import AnalysisReport
from app.db.models.document import Document
from app.db.models.document_version import DocumentVersion
from app.db.models.project import Project
from app.schemas.analysis import (
    AnalysisReportResponse,
    AnalysisRequest,
    AnalysisSubmitResponse,
)
from app.tasks.celery_app import run_continuity_analysis

router = APIRouter(prefix="/analyze", tags=["analysis"])


@router.post("", response_model=AnalysisSubmitResponse, status_code=202)
async def submit_analysis(
    payload: AnalysisRequest,
    db: DbSession,
    user_id: CurrentUserId,
) -> AnalysisSubmitResponse:
    # Single JOIN query verifies: version exists + belongs to correct document +
    # correct project + project is owned by the authenticated caller.
    result = await db.execute(
        select(DocumentVersion)
        .join(Document, Document.id == DocumentVersion.document_id)
        .join(Project, Project.id == Document.project_id)
        .where(
            DocumentVersion.id == payload.version_id,
            Document.id == payload.document_id,
            Document.project_id == payload.project_id,
            Project.owner_id == user_id,
        )
    )
    version = result.scalar_one_or_none()
    if version is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Document version not found or not owned by you.",
        )
    # extracted_text is persisted during the VECTORIZING step, before the
    # ChromaDB call.  Checking this — not version.status — is the correct
    # invariant: it allows analysis when vectorization failed but text was
    # extracted, and rejects cleanly when the Celery pipeline hasn't run yet.
    if version.extracted_text is None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                f"Document version has no extracted text yet "
                f"(ingestion status: {version.status}). "
                "Wait for the Celery worker to finish processing before submitting."
            ),
        )

    report = AnalysisReport(
        project_id=payload.project_id,
        target_version_id=payload.version_id,
        triggered_by=user_id,
        status="PENDING",
    )
    db.add(report)
    # Commit BEFORE enqueue: the worker can pick the task up immediately, and an
    # uncommitted row would be invisible to it.
    await db.commit()

    # The analysis blocks on embeddings + Gemini for seconds; it runs in the
    # Celery worker so the API event loop is never stalled, and the job survives
    # an API restart and gets retries.
    run_continuity_analysis.delay(
        report_id=str(report.id),
        project_id=str(payload.project_id),
        version_id=str(payload.version_id),
        top_k=payload.top_k_rules,
        analysis_mode=payload.analysis_mode,
    )

    return AnalysisSubmitResponse(report_id=report.id, status=report.status)


@router.get("/{report_id}", response_model=AnalysisReportResponse)
async def get_report(
    report_id: uuid.UUID,
    db: DbSession,
    user_id: CurrentUserId,
) -> AnalysisReportResponse:
    result = await db.execute(
        select(AnalysisReport, DocumentVersion, Document)
        .join(Project, Project.id == AnalysisReport.project_id)
        .join(DocumentVersion, DocumentVersion.id == AnalysisReport.target_version_id)
        .join(Document, Document.id == DocumentVersion.document_id)
        .where(
            AnalysisReport.id == report_id,
            Project.owner_id == user_id,
        )
    )
    row = result.one_or_none()
    if row is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Analysis report not found or not owned by you.",
        )
    report, version, document = row

    return AnalysisReportResponse(
        report_id=report.id,
        status=report.status,
        project_id=report.project_id,
        document_id=document.id,
        document_title=document.title,
        version_id=version.id,
        version_number=version.version_number,
        report=report.report_payload,
        created_at=report.created_at,
        completed_at=report.completed_at,
    )
