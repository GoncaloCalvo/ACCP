import uuid
from typing import Annotated

from fastapi import APIRouter, HTTPException, Query, status
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

from app.core.dependencies import CurrentUserId, DbSession
from app.db.models.continuity_rule import AnalysisReport, ContinuityRule
from app.db.models.document import Document
from app.db.models.document_version import DocumentVersion
from app.db.models.project import Project
from app.schemas.analysis import ReportListItem, ReportListResponse
from app.schemas.document import DocumentListItem, DocumentListResponse
from app.schemas.project import (
    ProjectCreate,
    ProjectDetailResponse,
    ProjectLastReport,
    ProjectListItem,
    ProjectListResponse,
    ProjectResponse,
)

router = APIRouter(prefix="/projects", tags=["projects"])


@router.post("", response_model=ProjectResponse, status_code=201)
async def create_project(
    body: ProjectCreate, db: DbSession, user_id: CurrentUserId
) -> Project:
    project = Project(
        owner_id=user_id,
        name=body.name,
        description=body.description,
        metadata_=body.metadata,
    )
    db.add(project)
    try:
        await db.commit()
    except IntegrityError:
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A project with that name already exists.",
        )
    await db.refresh(project)
    return project


@router.get("", response_model=ProjectListResponse)
async def list_projects(
    db: DbSession,
    user_id: CurrentUserId,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
) -> ProjectListResponse:
    total_result = await db.execute(
        select(func.count()).select_from(Project).where(Project.owner_id == user_id)
    )
    total = total_result.scalar_one()

    doc_count = (
        select(func.count(Document.id))
        .where(Document.project_id == Project.id)
        .correlate(Project)
        .scalar_subquery()
    )
    rule_count = (
        select(func.count(ContinuityRule.id))
        .where(
            ContinuityRule.project_id == Project.id,
            ContinuityRule.is_active.is_(True),
        )
        .correlate(Project)
        .scalar_subquery()
    )
    stmt = (
        select(Project, doc_count.label("document_count"), rule_count.label("rule_count"))
        .where(Project.owner_id == user_id)
        .order_by(Project.created_at.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    )
    rows = (await db.execute(stmt)).all()

    last_reports = await _latest_reports([project.id for project, _, _ in rows], db)

    items = [
        ProjectListItem(
            id=project.id,
            name=project.name,
            description=project.description,
            created_at=project.created_at,
            document_count=docs,
            active_rule_count=rules,
            last_report=last_reports.get(project.id),
        )
        for project, docs, rules in rows
    ]
    return ProjectListResponse(items=items, total=total, page=page, page_size=page_size)


@router.get("/{project_id}", response_model=ProjectDetailResponse)
async def get_project(
    project_id: uuid.UUID, db: DbSession, user_id: CurrentUserId
) -> ProjectDetailResponse:
    doc_count_subq = (
        select(func.count(Document.id))
        .where(Document.project_id == project_id)
        .scalar_subquery()
    )
    rule_count_subq = (
        select(func.count(ContinuityRule.id))
        .where(
            ContinuityRule.project_id == project_id,
            ContinuityRule.is_active.is_(True),
        )
        .scalar_subquery()
    )
    stmt = select(Project, doc_count_subq, rule_count_subq).where(
        Project.id == project_id, Project.owner_id == user_id
    )
    row = (await db.execute(stmt)).one_or_none()

    if row is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Project not found.")

    project, doc_count, rule_count = row
    return ProjectDetailResponse(
        id=project.id,
        name=project.name,
        document_count=doc_count,
        active_rule_count=rule_count,
        metadata=project.metadata_,
    )


# Continuity-rule CRUD now lives in app/api/v1/endpoints/rules.py (its own
# router, prefix /projects/{project_id}/rules) — see api/v1/router.py.


@router.get("/{project_id}/documents", response_model=DocumentListResponse)
async def list_documents(
    project_id: uuid.UUID, db: DbSession, user_id: CurrentUserId
) -> DocumentListResponse:
    # Same owner-404 tenant guard as list_reports: missing project and
    # foreign-tenant project are indistinguishable (never 403).
    owned = await db.execute(
        select(Project.id).where(Project.id == project_id, Project.owner_id == user_id)
    )
    if owned.scalar_one_or_none() is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Project not found.")

    # Resolve each document's latest (highest version_number) version. A document
    # always has ≥1 version (created atomically with its first upload), so the
    # inner joins never drop a document.
    latest_subq = (
        select(
            DocumentVersion.document_id.label("document_id"),
            func.max(DocumentVersion.version_number).label("max_vn"),
        )
        .group_by(DocumentVersion.document_id)
        .subquery()
    )
    stmt = (
        select(Document, DocumentVersion)
        .join(latest_subq, latest_subq.c.document_id == Document.id)
        .join(
            DocumentVersion,
            (DocumentVersion.document_id == Document.id)
            & (DocumentVersion.version_number == latest_subq.c.max_vn),
        )
        .where(Document.project_id == project_id)
        .order_by(Document.created_at.desc())
    )
    rows = (await db.execute(stmt)).all()

    items = [
        DocumentListItem(
            document_id=doc.id,
            title=doc.title,
            document_type=doc.document_type,
            latest_version_id=ver.id,
            latest_version_number=ver.version_number,
            latest_version_status=ver.status,
            created_at=doc.created_at,
        )
        for doc, ver in rows
    ]
    return DocumentListResponse(items=items, total=len(items))


@router.get("/{project_id}/reports", response_model=ReportListResponse)
async def list_reports(
    project_id: uuid.UUID, db: DbSession, user_id: CurrentUserId
) -> ReportListResponse:
    # Tenant guard: project must exist and be owned by the caller. A 404 (never
    # 403) keeps foreign / missing project ids indistinguishable.
    owned = await db.execute(
        select(Project.id).where(Project.id == project_id, Project.owner_id == user_id)
    )
    if owned.scalar_one_or_none() is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Project not found.")

    # Newest-first history. Join through the analysed version to its document so
    # each row can show the manuscript title the report was run against.
    stmt = (
        select(AnalysisReport, Document.title)
        .join(DocumentVersion, DocumentVersion.id == AnalysisReport.target_version_id)
        .join(Document, Document.id == DocumentVersion.document_id)
        .where(AnalysisReport.project_id == project_id)
        .order_by(AnalysisReport.created_at.desc())
    )
    rows = (await db.execute(stmt)).all()

    items = [
        ReportListItem(
            report_id=report.id,
            status=report.status,
            target_document_title=title,
            created_at=report.created_at,
        )
        for report, title in rows
    ]
    return ReportListResponse(items=items, total=len(items))


_SEVERITY_ORDER = ("CRITICAL", "HIGH", "MEDIUM", "LOW")


async def _latest_reports(
    project_ids: list[uuid.UUID], db: DbSession
) -> dict[uuid.UUID, ProjectLastReport]:
    """Newest report per project, in ONE query (DISTINCT ON), for a page of projects."""
    if not project_ids:
        return {}
    result = await db.execute(
        select(AnalysisReport, Document.title)
        .join(DocumentVersion, DocumentVersion.id == AnalysisReport.target_version_id)
        .join(Document, Document.id == DocumentVersion.document_id)
        .where(AnalysisReport.project_id.in_(project_ids))
        .distinct(AnalysisReport.project_id)
        .order_by(AnalysisReport.project_id, AnalysisReport.created_at.desc())
    )
    out: dict[uuid.UUID, ProjectLastReport] = {}
    for report, title in result.all():
        conflicts = None
        if report.status == "COMPLETE" and isinstance(report.report_payload, dict):
            raw = report.report_payload.get("conflicts")
            conflicts = raw if isinstance(raw, list) else []
        severities = {c.get("severity") for c in conflicts or [] if isinstance(c, dict)}
        out[report.project_id] = ProjectLastReport(
            report_id=report.id,
            status=report.status,
            document_title=title,
            conflict_count=None if conflicts is None else len(conflicts),
            highest_severity=next((s for s in _SEVERITY_ORDER if s in severities), None),
            created_at=report.created_at,
        )
    return out
