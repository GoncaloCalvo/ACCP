import asyncio
import json
import uuid
from typing import Optional

from fastapi import APIRouter, File, Form, HTTPException, UploadFile, status
from sqlalchemy import delete, select

from app.core.dependencies import CurrentUserId, DbSession
from app.db.models.continuity_rule import AnalysisReport
from app.db.models.document import Document
from app.db.models.document_version import DocumentVersion
from app.db.models.project import Project
from app.schemas.document import (
    DocumentHistoryResponse,
    DocumentResponse,
    DocumentTextResponse,
    DocumentUploadResponse,
    DocumentVersionResponse,
)
from app.services.document_ingestion_service import (
    DocumentIngestionService,
    DocumentNotFoundError,
    DuplicateVersionError,
    ProjectNotFoundError,
)
from app.services.vectorization_service import VectorizationService

router = APIRouter(prefix="/documents", tags=["documents"])

_ALLOWED_MIME_TYPES = {
    "application/pdf",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "text/markdown",
    "text/plain",
}

_ALLOWED_DOC_TYPES = {"LORE", "MECHANIC", "CHARACTER", "WORLD_STATE", "OTHER"}

_ingestion_svc = DocumentIngestionService()

# Lazy ChromaDB client (connects on first use) — safe to construct at import,
# mirrors the rules/analysis routers.
_vectorization_svc = VectorizationService()


async def _fetch_owned_document(
    document_id: uuid.UUID, user_id: uuid.UUID, db: DbSession
) -> Document:
    """Fetch a document constrained to a project owned by the caller.

    Joins documents → projects and filters on owner_id, so a document in another
    tenant's project — or a missing document — both resolve to 404 (never 403),
    keeping ids non-enumerable. Same policy as the analysis / rules routers.
    """
    result = await db.execute(
        select(Document)
        .join(Project, Project.id == Document.project_id)
        .where(Document.id == document_id, Project.owner_id == user_id)
    )
    doc = result.scalar_one_or_none()
    if doc is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Document not found.",
        )
    return doc


@router.post("/upload", response_model=DocumentUploadResponse, status_code=202)
async def upload_document(
    db: DbSession,
    user_id: CurrentUserId,
    file: UploadFile = File(...),
    project_id: uuid.UUID = Form(...),
    title: str = Form(...),
    document_type: str = Form(...),
    metadata: Optional[str] = Form(None),
    document_id: Optional[uuid.UUID] = Form(None),
) -> DocumentUploadResponse:
    if file.content_type not in _ALLOWED_MIME_TYPES:
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail=f"Unsupported file type '{file.content_type}'. Allowed: PDF, DOCX, MD/TXT.",
        )
    if document_type not in _ALLOWED_DOC_TYPES:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=(
                f"Invalid document_type '{document_type}'. "
                f"Allowed: {', '.join(sorted(_ALLOWED_DOC_TYPES))}."
            ),
        )
    if metadata is not None:
        try:
            json.loads(metadata)
        except json.JSONDecodeError:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="'metadata' field must be a valid JSON string.",
            )

    try:
        return await _ingestion_svc.ingest_document(
            file=file,
            project_id=project_id,
            document_id=document_id,
            title=title,
            document_type=document_type,
            uploader_id=user_id,
            db=db,
        )
    except ProjectNotFoundError:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Project not found.",
        )
    except DocumentNotFoundError:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Document not found.",
        )
    except DuplicateVersionError:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This file version has already been ingested for this document.",
        )


@router.get("/{document_id}", response_model=DocumentResponse)
async def get_document(
    document_id: uuid.UUID, db: DbSession, user_id: CurrentUserId
) -> DocumentResponse:
    doc = await _fetch_owned_document(document_id, user_id, db)

    current_version_number: Optional[int] = None
    if doc.current_version_id is not None:
        current_version_number = (
            await db.execute(
                select(DocumentVersion.version_number).where(
                    DocumentVersion.id == doc.current_version_id
                )
            )
        ).scalar_one_or_none()

    return DocumentResponse(
        id=doc.id,
        project_id=doc.project_id,
        title=doc.title,
        document_type=doc.document_type,
        current_version_number=current_version_number,
        created_at=doc.created_at,
    )


@router.get("/{document_id}/history", response_model=DocumentHistoryResponse)
async def get_document_history(
    document_id: uuid.UUID, db: DbSession, user_id: CurrentUserId
) -> DocumentHistoryResponse:
    await _fetch_owned_document(document_id, user_id, db)

    rows = (
        await db.execute(
            select(DocumentVersion)
            .where(DocumentVersion.document_id == document_id)
            .order_by(DocumentVersion.version_number.desc())
        )
    ).scalars().all()

    versions = [
        DocumentVersionResponse(
            version_id=v.id,
            version_number=v.version_number,
            file_name=v.file_name,
            status=v.status,
            created_at=v.created_at,
        )
        for v in rows
    ]
    return DocumentHistoryResponse(document_id=document_id, versions=versions)


@router.get(
    "/{document_id}/versions/{version_id}/text",
    response_model=DocumentTextResponse,
)
async def get_version_text(
    document_id: uuid.UUID,
    version_id: uuid.UUID,
    db: DbSession,
    user_id: CurrentUserId,
) -> DocumentTextResponse:
    await _fetch_owned_document(document_id, user_id, db)

    # version_id must belong to the (already ownership-verified) document — the
    # document_id predicate is the second tenant gate.
    version = (
        await db.execute(
            select(DocumentVersion).where(
                DocumentVersion.id == version_id,
                DocumentVersion.document_id == document_id,
            )
        )
    ).scalar_one_or_none()
    if version is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Document version not found.",
        )

    text = version.extracted_text
    return DocumentTextResponse(
        version_id=version.id,
        version_number=version.version_number,
        extracted_text=text,
        character_count=len(text) if text else 0,
    )


@router.delete("/{document_id}", status_code=204)
async def delete_document(
    document_id: uuid.UUID, db: DbSession, user_id: CurrentUserId
) -> None:
    doc = await _fetch_owned_document(document_id, user_id, db)

    version_ids = (
        await db.execute(
            select(DocumentVersion.id).where(
                DocumentVersion.document_id == document_id
            )
        )
    ).scalars().all()

    if version_ids:
        # analysis_reports.target_version_id has no ON DELETE rule (RESTRICT), so
        # reports must go before the version cascade fires — otherwise the FK
        # blocks the delete. Reports are scoped to the version, so this is the
        # full set for this document.
        await db.execute(
            delete(AnalysisReport).where(
                AnalysisReport.target_version_id.in_(version_ids)
            )
        )

        # Drop each version's ChromaDB collection. Best-effort + off the event
        # loop: a vector-store outage must not block the relational delete, which
        # is the source of truth.
        def _purge_vectors() -> None:
            for vid in version_ids:
                _vectorization_svc.delete_document_version_index(document_id, vid)

        await asyncio.to_thread(_purge_vectors)

    # Core DELETE (not ORM cascade) so we rely on the DB's ON DELETE CASCADE for
    # document_versions and avoid an async lazy-load of the versions collection.
    await db.execute(delete(Document).where(Document.id == document_id))
    await db.commit()
