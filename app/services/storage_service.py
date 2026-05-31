import os
import re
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
        safe_name = re.sub(r"[^\w.\-]", "_", Path(filename).name)
        dest_dir = self._base / str(project_id) / str(document_id)
        dest_dir.mkdir(parents=True, exist_ok=True)
        dest = dest_dir / safe_name
        tmp = dest.with_suffix(dest.suffix + ".tmp")
        tmp.write_bytes(file_bytes)
        os.replace(tmp, dest)
        return str(dest)

    def read(self, storage_path: str) -> bytes:
        path = Path(storage_path).resolve()
        if not str(path).startswith(str(self._base)):
            raise PermissionError("Path traversal detected")
        return path.read_bytes()
