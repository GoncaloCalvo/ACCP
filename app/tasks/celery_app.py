import asyncio
import logging
import uuid

from celery import Celery
from sqlalchemy import update

from app.core.config import settings

# Registers ALL ORM models with SQLAlchemy's mapper registry at worker startup.
# Without this, lazy-imported models inside _process() only bring in a subset
# of classes.  When SQLAlchemy configures mappers on the first DB operation it
# resolves relationship strings (e.g. Document.project → "Project") — if the
# target class isn't registered yet, it raises InvalidRequestError.
import app.db.base as _models  # noqa: F401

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
    broker_connection_retry_on_startup=True,
)


async def _process(version_id: uuid.UUID) -> None:
    from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
    from sqlalchemy.pool import NullPool

    from app.db.models.document import Document
    from app.db.models.document_version import DocumentVersion
    from app.services.storage_service import StorageService
    from app.services.text_extraction_service import TextExtractionService
    from app.services.vectorization_service import VectorizationService

    # NullPool prevents asyncpg connections from being reused across asyncio.run()
    # calls.  Each Celery task invocation gets its own event loop — a pooled engine
    # would carry connections bound to a previous (closed) loop, causing:
    #   RuntimeError: Future attached to a different loop
    engine = create_async_engine(settings.DATABASE_URL, poolclass=NullPool)
    TaskSession = async_sessionmaker(
        engine, class_=AsyncSession, expire_on_commit=False, autoflush=False
    )

    storage = StorageService()
    extractor = TextExtractionService()
    vectorizer = VectorizationService()

    try:
        async with TaskSession() as db:
            version = await db.get(DocumentVersion, version_id)
            if version is None:
                logger.error("DocumentVersion %s not found — task aborted", version_id)
                return

            try:
                # Step 1 → EXTRACTING
                version.status = "EXTRACTING"
                await db.commit()

                # Step 2: read raw bytes from storage
                file_bytes = storage.read(version.storage_path)

                # Step 3: extract plaintext
                extracted_text = extractor.extract(file_bytes, version.mime_type)

                # Step 4 → VECTORIZING; extracted_text committed before ChromaDB call
                # so analysis can proceed even if vectorization subsequently fails.
                version.extracted_text = extracted_text
                version.status = "VECTORIZING"
                await db.commit()

                # Step 5: build vector index in ChromaDB
                chroma_collection_id = vectorizer.index_document_version(
                    version_id=version_id,
                    document_id=version.document_id,
                    text=extracted_text,
                )

                # Step 6 → READY
                version.status = "READY"
                version.chroma_collection_id = chroma_collection_id
                await db.commit()

                # Step 7: promote to document's current version
                doc = await db.get(Document, version.document_id)
                if doc is not None:
                    doc.current_version_id = version_id
                    await db.commit()

                logger.info("DocumentVersion %s processed successfully", version_id)

            except Exception as exc:
                logger.exception("Processing failed for version %s", version_id)
                try:
                    await db.rollback()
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
    finally:
        await engine.dispose()


@celery_app.task(name="tasks.process_document_version", bind=True, max_retries=0)
def process_document_version(self, version_id: str) -> None:
    asyncio.run(_process(uuid.UUID(version_id)))
