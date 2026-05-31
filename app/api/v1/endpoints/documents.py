import uuid

from fastapi import APIRouter

router = APIRouter(prefix="/documents", tags=["documents"])


@router.post("/upload", status_code=202)
async def upload_document():
    raise NotImplementedError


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
