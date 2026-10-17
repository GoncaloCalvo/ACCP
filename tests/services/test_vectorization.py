"""
Isolated integration tests for VectorizationService.

ChromaDB and the Gemini embedding API are fully mocked — no network calls required.

Embeddings go through a direct ``httpx.post`` to the v1 REST endpoint for
gemini-embedding-001 (3072-dim) — see the S8 decision in CLAUDE.md. The
``mock_embed`` fixture patches that httpx call; the retired
``genai.embed_content`` path is no longer exercised.
"""
import uuid
from unittest.mock import MagicMock, call, patch

import pytest

from app.services.vectorization_service import (
    CHROMA_MAX_COLLECTION_NAME_CHARS,
    SimilarRuleResult,
    VectorizationService,
)

EMBED_DIM = 3072  # gemini-embedding-001


# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
# FIXTURES
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━


@pytest.fixture
def mock_chroma():
    """Returns a mock ChromaDB HttpClient and a shared mock collection."""
    mock_collection = MagicMock()
    mock_client = MagicMock()
    mock_client.get_or_create_collection.return_value = mock_collection
    mock_client.get_collection.return_value = mock_collection

    with patch("chromadb.HttpClient", return_value=mock_client):
        yield {"client": mock_client, "collection": mock_collection}


@pytest.fixture
def mock_embed():
    """Patch httpx.post used by _embed_texts / _embed_query.

    Returns a deterministic 3072-dim stub in the v1 REST response shape
    ({"embedding": {"values": [...]}}), so no network call is made.
    """
    embedding = [0.01] * EMBED_DIM
    resp = MagicMock()
    resp.raise_for_status = MagicMock()
    resp.json.return_value = {"embedding": {"values": embedding}}
    post = MagicMock(return_value=resp)

    with patch("app.services.vectorization_service.httpx.post", post):
        yield {"post": post, "embedding": embedding}


@pytest.fixture
def svc(mock_chroma, mock_embed) -> VectorizationService:
    """A VectorizationService with all external I/O mocked."""
    return VectorizationService()


# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
# _chunk_text
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━


def test_chunk_text_short_text_returns_single_chunk(svc: VectorizationService):
    chunks = svc._chunk_text("Hello world", chunk_size=512, overlap=64)
    assert len(chunks) == 1
    assert "Hello" in chunks[0]


def test_chunk_text_empty_returns_empty(svc: VectorizationService):
    assert svc._chunk_text("") == []


def test_chunk_text_long_text_produces_multiple_chunks(svc: VectorizationService):
    # 30 repetitions ≈ 270 tokens; chunk_size=128 forces at least 2 chunks
    long_text = "The quick brown fox jumps over the lazy dog. " * 30
    chunks = svc._chunk_text(long_text, chunk_size=128, overlap=16)
    assert len(chunks) >= 2


def test_chunk_text_overlap_means_chunks_share_content(svc: VectorizationService):
    # With overlap > 0, adjacent chunks share a suffix/prefix region.
    # We verify total token coverage is less than sum of chunk token lengths
    # (i.e., overlap exists) rather than inspecting exact token boundaries.
    long_text = "word " * 600
    chunks = svc._chunk_text(long_text, chunk_size=128, overlap=32)
    assert len(chunks) > 1
    # Step = 96, so each 128-token chunk overlaps 32 tokens with the next.
    # Combined unique content < total chunk tokens if overlap is real.
    import tiktoken
    enc = tiktoken.get_encoding("cl100k_base")
    total_tokens = sum(len(enc.encode(c)) for c in chunks)
    source_tokens = len(enc.encode(long_text))
    assert total_tokens > source_tokens  # confirms overlap duplication


def test_chunk_text_no_overlap_exact_partition(svc: VectorizationService):
    text = "token " * 100
    chunks = svc._chunk_text(text, chunk_size=50, overlap=0)
    import tiktoken
    enc = tiktoken.get_encoding("cl100k_base")
    total = sum(len(enc.encode(c)) for c in chunks)
    source = len(enc.encode(text))
    assert total == source


# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
# _embed_texts
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━


def test_embed_texts_calls_post_once_per_text(svc: VectorizationService, mock_embed):
    texts = ["alpha", "beta", "gamma"]
    svc._embed_texts(texts)
    assert mock_embed["post"].call_count == 3


def test_embed_texts_uses_retrieval_document_task_type(
    svc: VectorizationService, mock_embed
):
    svc._embed_texts(["some text"])
    _, kwargs = mock_embed["post"].call_args
    assert kwargs["json"]["taskType"] == "RETRIEVAL_DOCUMENT"


def test_embed_texts_returns_3072_dim_vectors(svc: VectorizationService, mock_embed):
    results = svc._embed_texts(["hello", "world"])
    assert len(results) == 2
    assert all(len(v) == EMBED_DIM for v in results)


def test_embed_texts_uses_correct_model(svc: VectorizationService, mock_embed):
    svc._embed_texts(["test"])
    _, kwargs = mock_embed["post"].call_args
    assert kwargs["json"]["model"] == "models/gemini-embedding-001"


# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
# _embed_query
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━


def test_embed_query_uses_retrieval_query_task_type(
    svc: VectorizationService, mock_embed
):
    svc._embed_query("find me something")
    _, kwargs = mock_embed["post"].call_args
    assert kwargs["json"]["taskType"] == "RETRIEVAL_QUERY"


def test_embed_query_returns_single_3072_dim_vector(
    svc: VectorizationService, mock_embed
):
    result = svc._embed_query("query text")
    assert len(result) == EMBED_DIM


# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
# index_document_version
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━


def test_version_collection_name_fits_chroma_limit():
    """Asserts the PROPERTY, not a literal: the previous tests pinned the exact
    80-char string and so locked the defect in. A UUID's str() is always 36
    chars, so this one check covers every possible input."""
    name = VectorizationService.version_collection_name(uuid.uuid4())
    assert 3 <= len(name) <= CHROMA_MAX_COLLECTION_NAME_CHARS


def test_index_document_version_returns_the_shared_collection_name(
    svc: VectorizationService, mock_chroma
):
    vid = uuid.uuid4()
    name = svc.index_document_version(vid, uuid.uuid4(), "some text")
    assert name == VectorizationService.version_collection_name(vid)
    mock_chroma["client"].get_or_create_collection.assert_called_once_with(name)


def test_delete_document_version_index_targets_the_indexed_collection(
    svc: VectorizationService, mock_chroma
):
    """Index and delete must agree on the name, or delete orphans the collection."""
    vid = uuid.uuid4()
    indexed = svc.index_document_version(vid, uuid.uuid4(), "some text")
    svc.delete_document_version_index(vid)
    mock_chroma["client"].delete_collection.assert_called_once_with(indexed)


def test_delete_document_version_index_swallows_errors(
    svc: VectorizationService, mock_chroma
):
    mock_chroma["client"].delete_collection.side_effect = Exception("no such collection")
    svc.delete_document_version_index(uuid.uuid4())   # must not raise


def test_delete_continuity_rule_index_deletes_chunk_from_project_collection(
    svc: VectorizationService, mock_chroma
):
    pid = uuid.uuid4()
    svc.delete_continuity_rule_index(pid, "rule_abc")
    mock_chroma["client"].get_collection.assert_called_once_with(f"rules_{pid}")
    mock_chroma["client"].get_collection.return_value.delete.assert_called_once_with(
        ids=["rule_abc"]
    )


def test_delete_continuity_rule_index_swallows_errors(
    svc: VectorizationService, mock_chroma
):
    mock_chroma["client"].get_collection.side_effect = Exception("collection missing")
    svc.delete_continuity_rule_index(uuid.uuid4(), "rule_abc")   # must not raise


def test_index_document_version_upserts_chunks(
    svc: VectorizationService, mock_chroma
):
    vid = uuid.uuid4()
    did = uuid.uuid4()
    svc.index_document_version(vid, did, "Hello world. " * 5)
    assert mock_chroma["collection"].upsert.called


def test_index_document_version_chunk_ids_include_version_id(
    svc: VectorizationService, mock_chroma
):
    vid = uuid.uuid4()
    did = uuid.uuid4()
    svc.index_document_version(vid, did, "short text")
    upsert_call = mock_chroma["collection"].upsert.call_args
    ids = upsert_call.kwargs["ids"]
    assert all(str(vid) in chunk_id for chunk_id in ids)


def test_index_document_version_metadata_contains_ids(
    svc: VectorizationService, mock_chroma
):
    vid = uuid.uuid4()
    did = uuid.uuid4()
    svc.index_document_version(vid, did, "check metadata")
    upsert_call = mock_chroma["collection"].upsert.call_args
    for meta in upsert_call.kwargs["metadatas"]:
        assert meta["version_id"] == str(vid)
        assert meta["document_id"] == str(did)
        assert "chunk_index" in meta


def test_index_document_version_large_text_batches_in_20s(
    svc: VectorizationService, mock_chroma, mock_embed
):
    vid = uuid.uuid4()
    did = uuid.uuid4()
    # Produce > 20 chunks by using tiny chunk_size
    # Patch _chunk_text to return exactly 45 fake chunks
    fake_chunks = [f"chunk_{i}" for i in range(45)]
    svc._chunk_text = lambda text, **kw: fake_chunks

    # Reset call count before the test
    mock_embed["post"].reset_mock()
    mock_chroma["collection"].upsert.reset_mock()

    svc.index_document_version(vid, did, "any text")

    # 45 chunks → 3 batches (20, 20, 5) → 3 upsert calls
    assert mock_chroma["collection"].upsert.call_count == 3
    # embed called once per chunk text
    assert mock_embed["post"].call_count == 45


# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
# index_continuity_rule
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━


def test_index_continuity_rule_returns_correct_chunk_id(
    svc: VectorizationService, mock_chroma
):
    rid = uuid.uuid4()
    pid = uuid.uuid4()
    chunk_id = svc.index_continuity_rule(rid, pid, "rule text", "key.one", "WORLD_STATE")
    assert chunk_id == f"rule_{rid}"


def test_index_continuity_rule_upserts_to_rules_collection(
    svc: VectorizationService, mock_chroma
):
    rid = uuid.uuid4()
    pid = uuid.uuid4()
    svc.index_continuity_rule(rid, pid, "rule text", "key.one", "WORLD_STATE")
    mock_chroma["client"].get_or_create_collection.assert_called_once_with(
        f"rules_{pid}"
    )
    assert mock_chroma["collection"].upsert.called


def test_index_continuity_rule_upsert_payload(
    svc: VectorizationService, mock_chroma
):
    rid = uuid.uuid4()
    pid = uuid.uuid4()
    rule_text = "All dragons are extinct."
    svc.index_continuity_rule(rid, pid, rule_text, "dragons.extinct", "WORLD_STATE")

    upsert_call = mock_chroma["collection"].upsert.call_args
    assert upsert_call.kwargs["ids"] == [f"rule_{rid}"]
    assert upsert_call.kwargs["documents"] == [rule_text]
    meta = upsert_call.kwargs["metadatas"][0]
    assert meta["rule_id"] == str(rid)
    assert meta["rule_key"] == "dragons.extinct"
    assert meta["rule_type"] == "WORLD_STATE"


# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
# query_similar_rules
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━


def _make_chroma_query_result(
    rule_ids: list[str],
    rule_keys: list[str],
    rule_types: list[str],
    rule_texts: list[str],
    distances: list[float],
) -> dict:
    """Build a ChromaDB-shaped query result dict."""
    metas = [
        {"rule_id": rid, "rule_key": rk, "rule_type": rt}
        for rid, rk, rt in zip(rule_ids, rule_keys, rule_types)
    ]
    return {
        "documents": [rule_texts],
        "metadatas": [metas],
        "distances": [distances],
    }


def test_query_similar_rules_returns_sorted_by_distance(
    svc: VectorizationService, mock_chroma
):
    pid = uuid.uuid4()
    r1 = str(uuid.uuid4())
    r2 = str(uuid.uuid4())
    r3 = str(uuid.uuid4())

    mock_chroma["collection"].query.return_value = _make_chroma_query_result(
        rule_ids=[r1, r2, r3],
        rule_keys=["k.a", "k.b", "k.c"],
        rule_types=["WORLD_STATE", "MECHANIC", "WORLD_STATE"],
        rule_texts=["text a", "text b", "text c"],
        distances=[0.9, 0.2, 0.5],  # deliberately unsorted
    )

    results = svc.query_similar_rules(pid, "find something")

    assert len(results) == 3
    assert results[0].distance == 0.2
    assert results[1].distance == 0.5
    assert results[2].distance == 0.9


def test_query_similar_rules_returns_correct_fields(
    svc: VectorizationService, mock_chroma
):
    pid = uuid.uuid4()
    rid = str(uuid.uuid4())

    mock_chroma["collection"].query.return_value = _make_chroma_query_result(
        rule_ids=[rid],
        rule_keys=["magic.source"],
        rule_types=["WORLD_STATE"],
        rule_texts=["Magic comes from dead gods."],
        distances=[0.1],
    )

    results = svc.query_similar_rules(pid, "magic origin")

    assert len(results) == 1
    r = results[0]
    assert r.rule_id == rid
    assert r.rule_key == "magic.source"
    assert r.rule_type == "WORLD_STATE"
    assert r.rule_text == "Magic comes from dead gods."
    assert r.distance == 0.1


def test_query_similar_rules_uses_retrieval_query_task_type(
    svc: VectorizationService, mock_chroma, mock_embed
):
    pid = uuid.uuid4()
    mock_chroma["collection"].query.return_value = {
        "documents": [[]], "metadatas": [[]], "distances": [[]]
    }
    svc.query_similar_rules(pid, "query text")
    _, kwargs = mock_embed["post"].call_args
    assert kwargs["json"]["taskType"] == "RETRIEVAL_QUERY"


def test_query_similar_rules_passes_filter_to_chroma(
    svc: VectorizationService, mock_chroma
):
    pid = uuid.uuid4()
    mock_chroma["collection"].query.return_value = {
        "documents": [[]], "metadatas": [[]], "distances": [[]]
    }
    svc.query_similar_rules(pid, "query", top_k=5, rule_type_filter="MECHANIC")

    call_kwargs = mock_chroma["collection"].query.call_args.kwargs
    assert call_kwargs["n_results"] == 5
    assert call_kwargs["where"] == {"rule_type": "MECHANIC"}


def test_query_similar_rules_no_filter_passes_none_where(
    svc: VectorizationService, mock_chroma
):
    pid = uuid.uuid4()
    mock_chroma["collection"].query.return_value = {
        "documents": [[]], "metadatas": [[]], "distances": [[]]
    }
    svc.query_similar_rules(pid, "query")

    call_kwargs = mock_chroma["collection"].query.call_args.kwargs
    assert call_kwargs["where"] is None


def test_query_similar_rules_gets_correct_collection(
    svc: VectorizationService, mock_chroma
):
    pid = uuid.uuid4()
    mock_chroma["collection"].query.return_value = {
        "documents": [[]], "metadatas": [[]], "distances": [[]]
    }
    svc.query_similar_rules(pid, "text")
    mock_chroma["client"].get_collection.assert_called_once_with(f"rules_{pid}")


def test_query_similar_rules_empty_collection_returns_empty_list(
    svc: VectorizationService, mock_chroma
):
    pid = uuid.uuid4()
    mock_chroma["collection"].query.return_value = {
        "documents": [[]], "metadatas": [[]], "distances": [[]]
    }
    results = svc.query_similar_rules(pid, "anything")
    assert results == []


def test_query_similar_rules_project_id_scoping(
    svc: VectorizationService, mock_chroma
):
    pid_a = uuid.uuid4()
    pid_b = uuid.uuid4()

    mock_chroma["collection"].query.return_value = {
        "documents": [[]], "metadatas": [[]], "distances": [[]]
    }

    svc.query_similar_rules(pid_a, "text")
    svc.query_similar_rules(pid_b, "text")

    calls = mock_chroma["client"].get_collection.call_args_list
    assert calls[0] == call(f"rules_{pid_a}")
    assert calls[1] == call(f"rules_{pid_b}")
