import io
import logging
import re
import unicodedata

logger = logging.getLogger(__name__)


class UnsupportedMimeTypeError(Exception):
    pass


class ExtractionError(Exception):
    pass


class TextExtractionService:
    def extract(self, file_bytes: bytes, mime_type: str) -> str:
        if mime_type == "application/pdf":
            raw = self._extract_pdf(file_bytes)
        elif mime_type == (
            "application/vnd.openxmlformats-officedocument"
            ".wordprocessingml.document"
        ):
            raw = self._extract_docx(file_bytes)
        elif mime_type in ("text/markdown", "text/plain"):
            try:
                raw = file_bytes.decode("utf-8")
            except UnicodeDecodeError as exc:
                logger.warning("UTF-8 decode failed, retrying as latin-1: %s", exc)
                try:
                    raw = file_bytes.decode("latin-1")
                except Exception as exc2:
                    raise ExtractionError(f"Text decoding failed: {exc2}") from exc2
        else:
            raise UnsupportedMimeTypeError(f"Unsupported mime type: {mime_type!r}")

        return self._normalize_text(raw)

    def _extract_pdf(self, file_bytes: bytes) -> str:
        from pdfminer.high_level import extract_text
        from pdfminer.layout import LAParams
        from pdfminer.pdftypes import PDFException

        buf = io.BytesIO(file_bytes)
        try:
            text = extract_text(buf, laparams=LAParams())
        except PDFException as exc:
            raise ExtractionError(f"PDF is corrupted or encrypted: {exc}") from exc
        except Exception as exc:
            logger.error("Unexpected PDF extraction error: %s", exc)
            raise ExtractionError(f"PDF extraction failed: {exc}") from exc
        return text or ""

    def _extract_docx(self, file_bytes: bytes) -> str:
        import docx as python_docx

        buf = io.BytesIO(file_bytes)
        try:
            doc = python_docx.Document(buf)
        except Exception as exc:
            logger.error("DOCX open failed: %s", exc)
            raise ExtractionError(f"DOCX extraction failed: {exc}") from exc

        parts: list[str] = [para.text for para in doc.paragraphs]
        for table in doc.tables:
            for row in table.rows:
                for cell in row.cells:
                    if cell.text:
                        parts.append(cell.text)

        return "\n".join(parts)

    def _normalize_text(self, raw: str) -> str:
        # Strip non-printable control characters; preserve \n and \t
        cleaned = "".join(
            ch for ch in raw
            if ch in ("\n", "\t") or not unicodedata.category(ch).startswith("C")
        )
        # Strip trailing/leading whitespace on each line
        lines = [line.strip() for line in cleaned.split("\n")]
        # Collapse 3+ consecutive newlines to 2
        normalized = re.sub(r"\n{3,}", "\n\n", "\n".join(lines))
        return normalized.strip()
