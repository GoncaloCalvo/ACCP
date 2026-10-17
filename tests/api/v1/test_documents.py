"""
Document endpoint tests.

Covers:
  POST /api/v1/documents/upload — auth guard, successful 202 PENDING upload,
                                  project-not-found, unsupported MIME type
"""
import uuid
from unittest.mock import patch

import pytest
from httpx import AsyncClient

from app.api.v1.endpoints import documents as documents_module

pytestmark = pytest.mark.asyncio


@pytest.fixture(autouse=True)
def mock_document_vectorization():
    """Stub the ChromaDB collection-delete hook so DELETE tests never touch the
    network. Function-scoped + autouse keeps dispatch assertions exact."""
    with patch.object(
        documents_module._vectorization_svc,
        "delete_document_version_index",
        return_value=None,
    ) as m:
        yield m


async def _upload(
    client: AsyncClient, headers: dict, project_id: str, title: str = "Doc"
) -> dict:
    resp = await client.post(
        "/api/v1/documents/upload",
        headers=headers,
        data={"project_id": project_id, "title": title, "document_type": "LORE"},
        files={"file": ("sample.txt", b"Dragons are extinct.", "text/plain")},
    )
    assert resp.status_code == 202, resp.text
    return resp.json()

# ── Shared multipart helpers ──────────────────────────────────────────────────

_PLAIN_TEXT_FILE = ("sample.txt", b"The dragon is the last of its kind.", "text/plain")
_MARKDOWN_FILE = ("world.md", b"# World Rules\n\nDragons are extinct.", "text/markdown")


def _upload_form(project_id: str, title: str = "Test Document", doc_type: str = "LORE"):
    """Returns the data + files kwargs for a well-formed multipart upload."""
    return {
        "data": {
            "project_id": project_id,
            "title": title,
            "document_type": doc_type,
        },
        "files": {"file": _PLAIN_TEXT_FILE},
    }


# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
# POST /api/v1/documents/upload
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━


class TestDocumentUpload:
    async def test_unauthenticated_upload_returns_401(
        self, async_client: AsyncClient, alice_project: dict
    ):
        # Act — no Authorization header
        resp = await async_client.post(
            "/api/v1/documents/upload",
            **_upload_form(alice_project["id"]),
        )

        # Assert
        assert resp.status_code == 401

    async def test_successful_upload_returns_202_pending(
        self,
        async_client: AsyncClient,
        auth_headers: dict,
        alice_project: dict,
        mock_celery_task,  # confirm the Celery dispatch was called
    ):
        # Arrange
        form = _upload_form(alice_project["id"], title="Dragon Lore v1")

        # Act
        resp = await async_client.post(
            "/api/v1/documents/upload",
            headers=auth_headers,
            **form,
        )

        # Assert — HTTP status and response schema
        assert resp.status_code == 202
        data = resp.json()
        assert data["status"] == "PENDING"
        assert data["version_number"] == 1
        uuid.UUID(data["document_id"])
        uuid.UUID(data["version_id"])

        # Assert — background task was enqueued exactly once
        mock_celery_task.delay.assert_called_once()

    async def test_upload_version_number_increments_on_re_upload(
        self,
        async_client: AsyncClient,
        auth_headers: dict,
        alice_project: dict,
    ):
        # Arrange — first upload creates the document
        first = await async_client.post(
            "/api/v1/documents/upload",
            headers=auth_headers,
            **_upload_form(alice_project["id"], title="Versioned Document"),
        )
        assert first.status_code == 202
        document_id = first.json()["document_id"]

        # Act — re-upload with different content under the same document_id
        second = await async_client.post(
            "/api/v1/documents/upload",
            headers=auth_headers,
            data={
                "project_id": alice_project["id"],
                "title": "Versioned Document",
                "document_type": "LORE",
                "document_id": document_id,
            },
            files={"file": ("sample_v2.txt", b"Updated dragon lore.", "text/plain")},
        )

        # Assert — version number advances
        assert second.status_code == 202
        assert second.json()["version_number"] == 2

    async def test_upload_to_nonexistent_project_returns_404(
        self, async_client: AsyncClient, auth_headers: dict
    ):
        # Arrange — a project UUID that was never created
        fake_project_id = str(uuid.uuid4())

        # Act
        resp = await async_client.post(
            "/api/v1/documents/upload",
            headers=auth_headers,
            **_upload_form(fake_project_id),
        )

        # Assert
        assert resp.status_code == 404

    async def test_upload_into_another_users_project_returns_404(
        self,
        async_client: AsyncClient,
        auth_headers: dict,
        bob_project: dict,
        mock_celery_task,
    ):
        """Tenant gate 1: the project EXISTS but belongs to Bob — the upload must
        be indistinguishable from a missing project, and nothing is enqueued."""
        resp = await async_client.post(
            "/api/v1/documents/upload",
            headers=auth_headers,
            **_upload_form(bob_project["id"]),
        )
        assert resp.status_code == 404
        mock_celery_task.delay.assert_not_called()

    async def test_new_version_on_another_users_document_returns_404(
        self,
        async_client: AsyncClient,
        auth_headers: dict,
        auth_headers_bob: dict,
        alice_project: dict,
        bob_project: dict,
    ):
        """Tenant gate 2: Bob names his OWN project (passes gate 1) but Alice's
        document_id — he must not be able to append a version to it."""
        alice_doc = await async_client.post(
            "/api/v1/documents/upload",
            headers=auth_headers,
            **_upload_form(alice_project["id"]),
        )
        resp = await async_client.post(
            "/api/v1/documents/upload",
            headers=auth_headers_bob,
            data={
                "project_id": bob_project["id"],
                "title": "Hijack",
                "document_type": "LORE",
                "document_id": alice_doc.json()["document_id"],
            },
            files={"file": ("evil.txt", b"Injected canon.", "text/plain")},
        )
        assert resp.status_code == 404

    async def test_upload_unsupported_mime_type_returns_415(
        self, async_client: AsyncClient, auth_headers: dict, alice_project: dict
    ):
        # Arrange — a file with a MIME type the gateway rejects
        resp = await async_client.post(
            "/api/v1/documents/upload",
            headers=auth_headers,
            data={
                "project_id": alice_project["id"],
                "title": "Bad File",
                "document_type": "LORE",
            },
            files={"file": ("malware.exe", b"\x4d\x5a\x90\x00", "application/octet-stream")},
        )

        # Assert
        assert resp.status_code == 415

    async def test_upload_invalid_document_type_returns_422(
        self, async_client: AsyncClient, auth_headers: dict, alice_project: dict
    ):
        # Act
        resp = await async_client.post(
            "/api/v1/documents/upload",
            headers=auth_headers,
            data={
                "project_id": alice_project["id"],
                "title": "Bad Type",
                "document_type": "INVALID_TYPE",
            },
            files={"file": _PLAIN_TEXT_FILE},
        )

        # Assert
        assert resp.status_code == 422

    async def test_duplicate_file_content_returns_409(
        self,
        async_client: AsyncClient,
        auth_headers: dict,
        alice_project: dict,
    ):
        # Arrange — first upload
        first = await async_client.post(
            "/api/v1/documents/upload",
            headers=auth_headers,
            **_upload_form(alice_project["id"], title="Dedup Document"),
        )
        assert first.status_code == 202
        document_id = first.json()["document_id"]

        # Act — re-upload the exact same bytes under the same document_id
        second = await async_client.post(
            "/api/v1/documents/upload",
            headers=auth_headers,
            data={
                "project_id": alice_project["id"],
                "title": "Dedup Document",
                "document_type": "LORE",
                "document_id": document_id,
            },
            files={"file": _PLAIN_TEXT_FILE},  # identical bytes → same SHA-256
        )

        # Assert
        assert second.status_code == 409

    async def test_upload_response_contains_all_required_fields(
        self,
        async_client: AsyncClient,
        auth_headers: dict,
        alice_project: dict,
    ):
        # Act
        resp = await async_client.post(
            "/api/v1/documents/upload",
            headers=auth_headers,
            **_upload_form(alice_project["id"], title="Field Completeness Check"),
        )

        # Assert — every field in DocumentUploadResponse schema is present
        assert resp.status_code == 202
        data = resp.json()
        required_keys = {"document_id", "version_id", "version_number", "status"}
        assert required_keys.issubset(data.keys())

    async def test_upload_accepts_markdown_mime_type(
        self,
        async_client: AsyncClient,
        auth_headers: dict,
        alice_project: dict,
    ):
        # Act
        resp = await async_client.post(
            "/api/v1/documents/upload",
            headers=auth_headers,
            data={
                "project_id": alice_project["id"],
                "title": "Markdown Document",
                "document_type": "WORLD_STATE",
            },
            files={"file": _MARKDOWN_FILE},
        )

        # Assert
        assert resp.status_code == 202
        assert resp.json()["status"] == "PENDING"


# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
# GET /api/v1/documents/{document_id}
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━


class TestGetDocument:
    async def test_unauthenticated_returns_401(
        self, async_client: AsyncClient, auth_headers: dict, alice_project: dict
    ):
        uploaded = await _upload(async_client, auth_headers, alice_project["id"])
        resp = await async_client.get(f"/api/v1/documents/{uploaded['document_id']}")
        assert resp.status_code == 401

    async def test_get_metadata_returns_200(
        self, async_client: AsyncClient, auth_headers: dict, alice_project: dict
    ):
        uploaded = await _upload(async_client, auth_headers, alice_project["id"], "Lore")

        resp = await async_client.get(
            f"/api/v1/documents/{uploaded['document_id']}", headers=auth_headers
        )

        assert resp.status_code == 200
        data = resp.json()
        assert data["id"] == uploaded["document_id"]
        assert data["project_id"] == alice_project["id"]
        assert data["title"] == "Lore"
        assert data["document_type"] == "LORE"
        # Celery is mocked, so the version never reaches READY and
        # current_version_id is never set → current_version_number is null.
        assert data["current_version_number"] is None

    async def test_nonexistent_document_returns_404(
        self, async_client: AsyncClient, auth_headers: dict
    ):
        resp = await async_client.get(
            f"/api/v1/documents/{uuid.uuid4()}", headers=auth_headers
        )
        assert resp.status_code == 404

    async def test_other_users_document_returns_404(
        self,
        async_client: AsyncClient,
        auth_headers: dict,
        auth_headers_bob: dict,
        alice_project: dict,
    ):
        uploaded = await _upload(async_client, auth_headers, alice_project["id"])

        # Bob may not read Alice's document — indistinguishable from missing.
        resp = await async_client.get(
            f"/api/v1/documents/{uploaded['document_id']}", headers=auth_headers_bob
        )
        assert resp.status_code == 404


# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
# GET /api/v1/documents/{document_id}/history
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━


class TestDocumentHistory:
    async def test_history_lists_versions_newest_first(
        self, async_client: AsyncClient, auth_headers: dict, alice_project: dict
    ):
        first = await _upload(async_client, auth_headers, alice_project["id"], "Versioned")
        document_id = first["document_id"]

        # Second version under the same document.
        await async_client.post(
            "/api/v1/documents/upload",
            headers=auth_headers,
            data={
                "project_id": alice_project["id"],
                "title": "Versioned",
                "document_type": "LORE",
                "document_id": document_id,
            },
            files={"file": ("v2.txt", b"Updated lore.", "text/plain")},
        )

        resp = await async_client.get(
            f"/api/v1/documents/{document_id}/history", headers=auth_headers
        )

        assert resp.status_code == 200
        data = resp.json()
        assert data["document_id"] == document_id
        numbers = [v["version_number"] for v in data["versions"]]
        assert numbers == [2, 1]
        assert {"version_id", "file_name", "status", "created_at"} <= data["versions"][0].keys()

    async def test_history_other_user_returns_404(
        self,
        async_client: AsyncClient,
        auth_headers: dict,
        auth_headers_bob: dict,
        alice_project: dict,
    ):
        uploaded = await _upload(async_client, auth_headers, alice_project["id"])
        resp = await async_client.get(
            f"/api/v1/documents/{uploaded['document_id']}/history",
            headers=auth_headers_bob,
        )
        assert resp.status_code == 404


# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
# GET /api/v1/documents/{document_id}/versions/{version_id}/text
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━


class TestVersionText:
    async def test_text_returns_200(
        self, async_client: AsyncClient, auth_headers: dict, alice_project: dict
    ):
        uploaded = await _upload(async_client, auth_headers, alice_project["id"])

        resp = await async_client.get(
            f"/api/v1/documents/{uploaded['document_id']}"
            f"/versions/{uploaded['version_id']}/text",
            headers=auth_headers,
        )

        assert resp.status_code == 200
        data = resp.json()
        assert data["version_id"] == uploaded["version_id"]
        assert data["version_number"] == 1
        # Extraction (Celery) is mocked, so text is still null and the count is 0.
        assert data["extracted_text"] is None
        assert data["character_count"] == 0

    async def test_version_from_other_document_returns_404(
        self, async_client: AsyncClient, auth_headers: dict, alice_project: dict
    ):
        doc_a = await _upload(async_client, auth_headers, alice_project["id"], "A")
        doc_b = await _upload(async_client, auth_headers, alice_project["id"], "B")

        # A's version id under B's document path → 404 (version/document mismatch).
        resp = await async_client.get(
            f"/api/v1/documents/{doc_b['document_id']}"
            f"/versions/{doc_a['version_id']}/text",
            headers=auth_headers,
        )
        assert resp.status_code == 404


# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
# DELETE /api/v1/documents/{document_id}
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━


class TestDeleteDocument:
    async def test_delete_returns_204_and_cascades(
        self,
        async_client: AsyncClient,
        auth_headers: dict,
        alice_project: dict,
        mock_document_vectorization,
    ):
        uploaded = await _upload(async_client, auth_headers, alice_project["id"])
        document_id = uploaded["document_id"]

        resp = await async_client.delete(
            f"/api/v1/documents/{document_id}", headers=auth_headers
        )
        assert resp.status_code == 204

        # The document is gone.
        follow = await async_client.get(
            f"/api/v1/documents/{document_id}", headers=auth_headers
        )
        assert follow.status_code == 404

        # The version's ChromaDB collection was purged exactly once, by version id.
        mock_document_vectorization.assert_called_once_with(
            uuid.UUID(uploaded["version_id"])
        )

    async def test_delete_other_user_returns_404(
        self,
        async_client: AsyncClient,
        auth_headers: dict,
        auth_headers_bob: dict,
        alice_project: dict,
    ):
        uploaded = await _upload(async_client, auth_headers, alice_project["id"])
        resp = await async_client.delete(
            f"/api/v1/documents/{uploaded['document_id']}", headers=auth_headers_bob
        )
        assert resp.status_code == 404

    async def test_delete_nonexistent_returns_404(
        self, async_client: AsyncClient, auth_headers: dict
    ):
        resp = await async_client.delete(
            f"/api/v1/documents/{uuid.uuid4()}", headers=auth_headers
        )
        assert resp.status_code == 404


# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
# GET /api/v1/projects/{project_id}/documents
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━


class TestListProjectDocuments:
    async def test_unauthenticated_returns_401(
        self, async_client: AsyncClient, alice_project: dict
    ):
        resp = await async_client.get(
            f"/api/v1/projects/{alice_project['id']}/documents"
        )
        assert resp.status_code == 401

    async def test_empty_project_returns_empty_list(
        self, async_client: AsyncClient, auth_headers: dict, alice_project: dict
    ):
        resp = await async_client.get(
            f"/api/v1/projects/{alice_project['id']}/documents", headers=auth_headers
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data == {"items": [], "total": 0}

    async def test_lists_documents_with_latest_version(
        self, async_client: AsyncClient, auth_headers: dict, alice_project: dict
    ):
        first = await _upload(async_client, auth_headers, alice_project["id"], "Doc One")
        document_id = first["document_id"]

        # Second version of the same document → latest_version_number should be 2.
        await async_client.post(
            "/api/v1/documents/upload",
            headers=auth_headers,
            data={
                "project_id": alice_project["id"],
                "title": "Doc One",
                "document_type": "LORE",
                "document_id": document_id,
            },
            files={"file": ("v2.txt", b"Newer content.", "text/plain")},
        )
        # A second, distinct document.
        await _upload(async_client, auth_headers, alice_project["id"], "Doc Two")

        resp = await async_client.get(
            f"/api/v1/projects/{alice_project['id']}/documents", headers=auth_headers
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["total"] == 2

        by_id = {item["document_id"]: item for item in data["items"]}
        assert by_id[document_id]["latest_version_number"] == 2
        assert by_id[document_id]["title"] == "Doc One"
        assert {
            "latest_version_id",
            "latest_version_status",
            "document_type",
            "created_at",
        } <= by_id[document_id].keys()

    async def test_other_users_project_returns_404(
        self,
        async_client: AsyncClient,
        auth_headers_bob: dict,
        alice_project: dict,
    ):
        resp = await async_client.get(
            f"/api/v1/projects/{alice_project['id']}/documents",
            headers=auth_headers_bob,
        )
        assert resp.status_code == 404

    async def test_nonexistent_project_returns_404(
        self, async_client: AsyncClient, auth_headers: dict
    ):
        resp = await async_client.get(
            f"/api/v1/projects/{uuid.uuid4()}/documents", headers=auth_headers
        )
        assert resp.status_code == 404
