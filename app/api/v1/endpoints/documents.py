import json
import uuid
from typing import Optional

from fastapi import APIRouter, File, Form, HTTPException, UploadFile, status

from app.core.dependencies import CurrentUserId, DbSession
from app.schemas.document import DocumentUploadResponse
from app.services.document_ingestion_service import (
    DocumentIngestionService,
    DocumentNotFoundError,
    DuplicateVersionError,
    ProjectNotFoundError,
)

router = APIRouter(prefix="/documents", tags=["documents"])

_ALLOWED_MIME_TYPES = {
    "application/pdf",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "text/markdown",
    "text/plain",
}

_ALLOWED_DOC_TYPES = {"LORE", "MECHANIC", "CHARACTER", "WORLD_STATE", "OTHER"}

_ingestion_svc = DocumentIngestionService()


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


@router.get("/{document_id}")
async def get_document(document_id: uuid.UUID):
    raise NotImplementedError


@router.get("/{document_id}/history")
async def get_document_history(document_id: uuid.UUID):
    raise NotImplementedError


@router.get("/{document_id}/versions/{version_id}/text")
async def get_version_text(document_id: uuid.UUID, version_id: uuid.UUID):
    raise NotImplementedError


@router.delete("/{document_id}", status_code=204)
async def delete_document(document_id: uuid.UUID):
    raise NotImplementedError
