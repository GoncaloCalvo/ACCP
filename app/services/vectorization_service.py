import uuid
from dataclasses import dataclass
from typing import Optional

import chromadb
import httpx
import tiktoken

from app.core.config import settings

# ChromaDB rejects collection names longer than this (hard server-side limit).
CHROMA_MAX_COLLECTION_NAME_CHARS = 63


@dataclass
class SimilarRuleResult:
    rule_id: str
    rule_key: str
    rule_type: str
    rule_text: str
    distance: float


class VectorizationService:
    def __init__(self) -> None:
        # Deferred: HttpClient connects on first use, not at import/instantiation time.
        # This keeps the class safe to construct in test environments where ChromaDB
        # is not running (e.g., pytest collection, offline unit tests).
        self._chroma_client: Optional[chromadb.HttpClient] = None
        self._encoder = tiktoken.get_encoding("cl100k_base")

    @property
    def _client(self) -> chromadb.HttpClient:
        if self._chroma_client is None:
            self._chroma_client = chromadb.HttpClient(
                host=settings.CHROMA_HOST, port=settings.CHROMA_PORT
            )
        return self._chroma_client

    # ── Public interface ──────────────────────────────────────────────────────

    @staticmethod
    def version_collection_name(version_id: uuid.UUID) -> str:
        """The ONE place a version's collection name is built (index + delete).

        f"doc_{version_id}" is 40 chars. The previous
        f"doc_{document_id}__v_{version_id}" was 80 — over ChromaDB's 63-char
        limit for every input, so no document version ever indexed. version_id
        is a PK and unique on its own; document_id lives in each chunk's metadata.
        """
        return f"doc_{version_id}"

    def index_document_version(
        self, version_id: uuid.UUID, document_id: uuid.UUID, text: str
    ) -> str:
        collection_name = self.version_collection_name(version_id)
        collection = self._client.get_or_create_collection(collection_name)
        chunks = self._chunk_text(text)

        batch_size = 20
        global_idx = 0
        for batch_start in range(0, len(chunks), batch_size):
            batch = chunks[batch_start : batch_start + batch_size]
            embeddings = self._embed_texts(batch)
            ids = [f"{version_id}_chunk_{global_idx + i}" for i in range(len(batch))]
            metadatas = [
                {
                    "version_id": str(version_id),
                    "document_id": str(document_id),
                    "chunk_index": global_idx + i,
                }
                for i in range(len(batch))
            ]
            collection.upsert(
                ids=ids,
                embeddings=embeddings,
                documents=batch,
                metadatas=metadatas,
            )
            global_idx += len(batch)

        return collection_name

    def index_continuity_rule(
        self,
        rule_id: uuid.UUID,
        project_id: uuid.UUID,
        rule_text: str,
        rule_key: str,
        rule_type: str,
    ) -> str:
        collection = self._client.get_or_create_collection(f"rules_{project_id}")
        embedding = self._embed_texts([rule_text])[0]
        chunk_id = f"rule_{rule_id}"
        collection.upsert(
            ids=[chunk_id],
            embeddings=[embedding],
            documents=[rule_text],
            metadatas=[
                {
                    "rule_id": str(rule_id),
                    "rule_key": rule_key,
                    "rule_type": rule_type,
                }
            ],
        )
        return chunk_id

    def delete_document_version_index(self, version_id: uuid.UUID) -> None:
        """Drop the ChromaDB collection holding a version's chunk embeddings.

        Best-effort: a version that never finished vectorizing (or whose
        collection was already removed) has no collection to delete, and ChromaDB
        raises in that case — we swallow it so document deletion is idempotent and
        never blocked by vector-store state.
        """
        try:
            self._client.delete_collection(self.version_collection_name(version_id))
        except Exception:
            pass

    def delete_continuity_rule_index(
        self, project_id: uuid.UUID, chunk_id: str
    ) -> None:
        """Remove a deleted rule's vector from the project's rules collection.

        Postgres is the source of truth; ChromaDB is a derived index. An orphaned
        vector keeps winning top_k slots in retrieval while the DB re-load drops
        it, silently shrinking the rule set that reaches the LLM. Best-effort,
        like delete_document_version_index: a vector outage must never block the
        relational DELETE.
        """
        try:
            self._client.get_collection(f"rules_{project_id}").delete(ids=[chunk_id])
        except Exception:
            pass

    def query_similar_rules(
        self,
        project_id: uuid.UUID,
        query_text: str,
        top_k: int = 15,
        rule_type_filter: Optional[str] = None,
    ) -> list[SimilarRuleResult]:
        collection = self._client.get_collection(f"rules_{project_id}")
        query_embedding = self._embed_query(query_text)
        where = {"rule_type": rule_type_filter} if rule_type_filter else None
        results = collection.query(
            query_embeddings=[query_embedding],
            n_results=top_k,
            where=where,
            include=["documents", "metadatas", "distances"],
        )

        similar_rules: list[SimilarRuleResult] = []
        docs = results.get("documents", [[]])[0]
        metas = results.get("metadatas", [[]])[0]
        distances = results.get("distances", [[]])[0]
        for i, doc in enumerate(docs):
            meta = metas[i]
            similar_rules.append(
                SimilarRuleResult(
                    rule_id=meta["rule_id"],
                    rule_key=meta["rule_key"],
                    rule_type=meta["rule_type"],
                    rule_text=doc,
                    distance=distances[i],
                )
            )
        return sorted(similar_rules, key=lambda r: r.distance)

    # ── Private helpers ───────────────────────────────────────────────────────

    def _chunk_text(
        self, text: str, chunk_size: int = 512, overlap: int = 64
    ) -> list[str]:
        tokens = self._encoder.encode(text)
        if not tokens:
            return [text] if text else []

        step = chunk_size - overlap
        chunks: list[str] = []
        start = 0
        while start < len(tokens):
            window = tokens[start : start + chunk_size]
            chunks.append(self._encoder.decode(window))
            start += step

        return chunks

    _EMBED_MODEL = "gemini-embedding-001"
    _EMBED_URL = (
        f"https://generativelanguage.googleapis.com"
        f"/v1/models/{_EMBED_MODEL}:embedContent"
    )

    def _embed_texts(self, texts: list[str]) -> list[list[float]]:
        embeddings: list[list[float]] = []
        for text in texts:
            resp = httpx.post(
                self._EMBED_URL,
                params={"key": settings.GOOGLE_API_KEY},
                json={
                    "model": f"models/{self._EMBED_MODEL}",
                    "content": {"parts": [{"text": text}]},
                    "taskType": "RETRIEVAL_DOCUMENT",
                },
            )
            resp.raise_for_status()
            embeddings.append(resp.json()["embedding"]["values"])
        return embeddings

    def _embed_query(self, query_text: str) -> list[float]:
        resp = httpx.post(
            self._EMBED_URL,
            params={"key": settings.GOOGLE_API_KEY},
            json={
                "model": f"models/{self._EMBED_MODEL}",
                "content": {"parts": [{"text": query_text}]},
                "taskType": "RETRIEVAL_QUERY",
            },
        )
        resp.raise_for_status()
        return resp.json()["embedding"]["values"]
