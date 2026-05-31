import os
import uuid
from pathlib import Path

from app.core.config import settings


class StorageService:
    def __init__(self) -> None:
        self._base = Path(settings.UPLOAD_BASE_DIR).resolve()

    def save(
        self,
        file_bytes: bytes,
        project_id: uuid.UUID,
        document_id: uuid.UUID,
        filename: str,
    ) -> str:
        raise NotImplementedError

    def read(self, storage_path: str) -> bytes:
        raise NotImplementedError
