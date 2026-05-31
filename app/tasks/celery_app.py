import uuid

from celery import Celery

from app.core.config import settings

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


@celery_app.task(name="tasks.process_document_version")
def process_document_version(version_id: str) -> None:
    raise NotImplementedError
