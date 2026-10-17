import hashlib
import uuid
from typing import Optional

from fastapi import UploadFile
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models.document import Document
from app.db.models.document_version import DocumentVersion
from app.db.models.project import Project
from app.schemas.document import DocumentUploadResponse
from app.services.storage_service import StorageService
from app.tasks.celery_app import process_document_version


class DuplicateVersionError(Exception):
    pass


class ProjectNotFoundError(Exception):
    pass


class DocumentNotFoundError(Exception):
    pass


class DocumentIngestionService:
    def __init__(self) -> None:
        self._storage = StorageService()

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
        # Step 1 — tenant gate 1: the project must exist AND belong to the
        # uploader. Checking existence alone let any authenticated user write
        # into any project by UUID. Same error either way, so the endpoint's
        # 404 never reveals that a foreign project exists.
        proj = (
            await db.execute(
                select(Project.id).where(
                    Project.id == project_id, Project.owner_id == uploader_id
                )
            )
        ).scalar_one_or_none()
        if proj is None:
            raise ProjectNotFoundError(f"Project {project_id} not found")

        # Step 2: read bytes + compute SHA-256
        file_bytes = await file.read()
        sha256_hex = hashlib.sha256(file_bytes).hexdigest()
        file_name = file.filename or "untitled"
        mime_type = file.content_type or "application/octet-stream"
        file_size = len(file_bytes)

        # Steps 3-5: resolve document_id and next version number
        if document_id is not None:
            # Step 4 — tenant gate 2: the document must belong to THIS project.
            # Without it, a version could be appended to another tenant's
            # document (or to the same owner's document under the wrong project).
            doc = (
                await db.execute(
                    select(Document).where(
                        Document.id == document_id,
                        Document.project_id == project_id,
                    )
                )
            ).scalar_one_or_none()
            if doc is None:
                raise DocumentNotFoundError(f"Document {document_id} not found")

            dup = (
                await db.execute(
                    select(DocumentVersion.id).where(
                        DocumentVersion.document_id == document_id,
                        DocumentVersion.sha256_hash == sha256_hex,
                    )
                )
            ).scalar_one_or_none()
            if dup is not None:
                raise DuplicateVersionError(
                    "Identical file already ingested for this document"
                )

            max_ver = (
                await db.execute(
                    select(func.max(DocumentVersion.version_number)).where(
                        DocumentVersion.document_id == document_id
                    )
                )
            ).scalar()
            next_version_number = (max_ver or 0) + 1
        else:
            # Step 5: brand-new document
            doc = Document(
                project_id=project_id,
                title=title,
                document_type=document_type,
            )
            db.add(doc)
            await db.flush()  # obtain server-generated doc.id before version INSERT
            document_id = doc.id
            next_version_number = 1

        # Step 6: persist file to storage
        storage_path = self._storage.save(
            file_bytes, project_id, document_id, next_version_number, file_name
        )

        # Step 7: insert DocumentVersion with status PENDING
        version = DocumentVersion(
            document_id=document_id,
            uploaded_by=uploader_id,
            version_number=next_version_number,
            storage_path=storage_path,
            file_name=file_name,
            file_size_bytes=file_size,
            mime_type=mime_type,
            sha256_hash=sha256_hex,
            status="PENDING",
        )
        db.add(version)

        # Step 8: commit — version row is durable before Celery task fires
        await db.commit()
        await db.refresh(version)

        # Step 9: enqueue background processing task
        process_document_version.delay(version_id=str(version.id))

        return DocumentUploadResponse(
            document_id=document_id,
            version_id=version.id,
            version_number=version.version_number,
            status=version.status,
        )
