import uuid
from dataclasses import dataclass
from typing import Optional

import chromadb

from app.core.config import settings


@dataclass
class SimilarRuleResult:
    rule_id: str
    rule_key: str
    rule_type: str
    rule_text: str
    distance: float


class VectorizationService:
    def __init__(self) -> None:
        self._client = chromadb.HttpClient(
            host=settings.CHROMA_HOST, port=settings.CHROMA_PORT
        )

    def index_document_version(
        self, version_id: uuid.UUID, document_id: uuid.UUID, text: str
    ) -> str:
        raise NotImplementedError

    def index_continuity_rule(
        self,
        rule_id: uuid.UUID,
        project_id: uuid.UUID,
        rule_text: str,
        rule_key: str,
        rule_type: str,
    ) -> str:
        raise NotImplementedError

    def query_similar_rules(
        self,
        project_id: uuid.UUID,
        query_text: str,
        top_k: int = 15,
        rule_type_filter: Optional[str] = None,
    ) -> list[SimilarRuleResult]:
        raise NotImplementedError

    def _chunk_text(
        self, text: str, chunk_size: int = 512, overlap: int = 64
    ) -> list[str]:
        raise NotImplementedError

    def _embed_texts(self, texts: list[str]) -> list[list[float]]:
        raise NotImplementedError

    def _embed_query(self, query_text: str) -> list[float]:
        raise NotImplementedError
