import asyncio
import logging
import uuid

from celery import Celery
from sqlalchemy import update

from app.core.config import settings

logger = logging.getLogger(__name__)

celery_app = Celery(
    "accp",
    broker=settings.REDIS_URL,
    backend=settings.REDIS_URL,
)

celery_app.conf.update(
    task_serializer="json",
    result_serializer="json",
    accept_content=["json"],
    timezone="UTC",
    enable_utc=True,
)


async def _process(version_id: uuid.UUID) -> None:
    from app.db.models.document import Document
    from app.db.models.document_version import DocumentVersion
    from app.db.session import AsyncSessionLocal
    from app.services.storage_service import StorageService
    from app.services.text_extraction_service import TextExtractionService
    from app.services.vectorization_service import VectorizationService

    storage = StorageService()
    extractor = TextExtractionService()
    vectorizer = VectorizationService()

    async with AsyncSessionLocal() as db:
        version = await db.get(DocumentVersion, version_id)
        if version is None:
            logger.error("DocumentVersion %s not found — task aborted", version_id)
            return

        try:
            # Step 1 → EXTRACTING
            version.status = "EXTRACTING"
            await db.commit()

            # Step 2: read raw bytes
            file_bytes = storage.read(version.storage_path)

            # Step 3: extract text
            extracted_text = extractor.extract(file_bytes, version.mime_type)

            # Step 4 → VECTORIZING; persist extracted text
            version.extracted_text = extracted_text
            version.status = "VECTORIZING"
            await db.commit()

            # Step 5: build vector index
            chroma_collection_id = vectorizer.index_document_version(
                version_id=version_id,
                document_id=version.document_id,
                text=extracted_text,
            )

            # Step 6 → READY
            version.status = "READY"
            version.chroma_collection_id = chroma_collection_id
            await db.commit()

            # Step 7: promote this version to the document's current version
            doc = await db.get(Document, version.document_id)
            if doc is not None:
                doc.current_version_id = version_id
                await db.commit()

            logger.info("DocumentVersion %s processed successfully", version_id)

        except Exception as exc:
            logger.exception("Processing failed for version %s", version_id)
            try:
                await db.rollback()
                # Use a direct UPDATE so we don't rely on the potentially-dirty ORM object
                await db.execute(
                    update(DocumentVersion)
                    .where(DocumentVersion.id == version_id)
                    .values(status="FAILED", error_message=str(exc)[:1000])
                )
                await db.commit()
            except Exception:
                logger.exception(
                    "Failed to persist FAILED status for version %s", version_id
                )


@celery_app.task(name="tasks.process_document_version", bind=True, max_retries=0)
def process_document_version(self, version_id: str) -> None:
    asyncio.run(_process(uuid.UUID(version_id)))
