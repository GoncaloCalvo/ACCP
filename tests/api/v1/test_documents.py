"""
Document endpoint tests.

Covers:
  POST /api/v1/documents/upload — auth guard, successful 202 PENDING upload,
                                  project-not-found, unsupported MIME type
"""
import uuid

import pytest
from httpx import AsyncClient

pytestmark = pytest.mark.asyncio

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
