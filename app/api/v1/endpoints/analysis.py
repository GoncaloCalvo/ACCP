import uuid

from fastapi import APIRouter, BackgroundTasks, HTTPException, status
from sqlalchemy import select

from app.core.dependencies import CurrentUserId, DbSession
from app.db.models.continuity_rule import AnalysisReport
from app.db.models.document import Document
from app.db.models.document_version import DocumentVersion
from app.db.models.project import Project
from app.db.session import AsyncSessionLocal
from app.schemas.analysis import (
    AnalysisReportResponse,
    AnalysisRequest,
    AnalysisSubmitResponse,
)
from app.services.continuity_analysis_service import ContinuityAnalysisService

router = APIRouter(prefix="/analyze", tags=["analysis"])

_analysis_svc = ContinuityAnalysisService()


async def _run_analysis_background(
    report_id: uuid.UUID,
    project_id: uuid.UUID,
    version_id: uuid.UUID,
    top_k: int,
    analysis_mode: str,
) -> None:
    async with AsyncSessionLocal() as db:
        await _analysis_svc.run_analysis(
            report_id=report_id,
            project_id=project_id,
            version_id=version_id,
            top_k=top_k,
            analysis_mode=analysis_mode,
            db=db,
        )


@router.post("", response_model=AnalysisSubmitResponse, status_code=202)
async def submit_analysis(
    payload: AnalysisRequest,
    background_tasks: BackgroundTasks,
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
    await db.commit()

    background_tasks.add_task(
        _run_analysis_background,
        report_id=report.id,
        project_id=payload.project_id,
        version_id=payload.version_id,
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
        select(AnalysisReport)
        .join(Project, Project.id == AnalysisReport.project_id)
        .where(
            AnalysisReport.id == report_id,
            Project.owner_id == user_id,
        )
    )
    report = result.scalar_one_or_none()
    if report is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Analysis report not found or not owned by you.",
        )

    return AnalysisReportResponse(
        report_id=report.id,
        status=report.status,
        report=report.report_payload,
        created_at=report.created_at,
        completed_at=report.completed_at,
    )
