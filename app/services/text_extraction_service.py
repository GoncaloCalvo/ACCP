class UnsupportedMimeTypeError(Exception):
    pass


class ExtractionError(Exception):
    pass


class TextExtractionService:
    def extract(self, file_bytes: bytes, mime_type: str) -> str:
        raise NotImplementedError

    def _extract_pdf(self, file_bytes: bytes) -> str:
        raise NotImplementedError

    def _extract_docx(self, file_bytes: bytes) -> str:
        raise NotImplementedError

    def _normalize_text(self, raw: str) -> str:
        raise NotImplementedError
