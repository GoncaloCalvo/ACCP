import uuid
from typing import Optional

from fastapi import UploadFile
from sqlalchemy.ext.asyncio import AsyncSession

from app.schemas.document import DocumentUploadResponse


class DuplicateVersionError(Exception):
    pass


class ProjectNotFoundError(Exception):
    pass


class DocumentNotFoundError(Exception):
    pass


class DocumentIngestionService:
    async def ingest_document(
        self,
        file: UploadFile,
        project_id: uuid.UUID,
        document_id: Optional[uuid.UUID],
        title: str,
        document_type: str,
        uploader_id: uuid.UUID,
        db: AsyncSession,
    ) -> DocumentUploadResponse:
        raise NotImplementedError
