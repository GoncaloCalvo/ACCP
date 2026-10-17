import os
import re
import uuid
from pathlib import Path

from app.core.config import settings

# Used when a filename sanitizes to nothing usable ('.', '..', '...').
FALLBACK_FILENAME = "upload.bin"


class StorageService:
    def __init__(self) -> None:
        self._base = Path(settings.UPLOAD_BASE_DIR).resolve()

    def save(
        self,
        file_bytes: bytes,
        project_id: uuid.UUID,
        document_id: uuid.UUID,
        version_number: int,
        filename: str,
    ) -> str:
        safe_name = re.sub(r"[^\w.\-]", "_", Path(filename).name)
        # All-dots names survive the regex but address a directory, not a file
        # ('..' is the document dir's parent).
        if not safe_name.strip("."):
            safe_name = FALLBACK_FILENAME
        # The v{n} segment is required: without it, re-uploading a file under the
        # same name overwrote the previous version's bytes. version_number (not
        # the version UUID) because the UUID is server-generated after INSERT,
        # while (document_id, version_number) is already unique.
        dest_dir = (
            self._base / str(project_id) / str(document_id) / f"v{version_number}"
        )
        dest_dir.mkdir(parents=True, exist_ok=True)
        dest = dest_dir / safe_name
        tmp = dest.with_suffix(dest.suffix + ".tmp")
        tmp.write_bytes(file_bytes)
        os.replace(tmp, dest)
        return str(dest)

    def read(self, storage_path: str) -> bytes:
        path = Path(storage_path).resolve()
        # Path containment, not a string prefix: startswith() accepts
        # '/data/uploads-evil/x' for a base of '/data/uploads'.
        if not path.is_relative_to(self._base):
            raise PermissionError("Path traversal detected")
        return path.read_bytes()
