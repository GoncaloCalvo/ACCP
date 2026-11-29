"""
Analysis endpoint tests.

Covers:
  POST /api/v1/analyze — auth guard, 202 PENDING trigger, 409 version-not-ready,
                         ownership enforcement, schema validation, Celery task dispatch
  GET  /api/v1/analyze/{report_id} — auth guard, report retrieval, cross-user isolation
"""
import uuid

import pytest
import pytest_asyncio
from httpx import AsyncClient
from sqlalchemy import text

pytestmark = pytest.mark.asyncio

_TEXT_FILE = ("rules.md", b"# World Rules\n\nThe sun is the source of all magic.", "text/markdown")


# ── Fixtures ──────────────────────────────────────────────────────────────────


@pytest_asyncio.fixture
async def alice_version(
    async_client: AsyncClient,
    auth_headers: dict,
    alice_project: dict,
) -> dict:
    """Uploads a document as Alice; version remains in PENDING status.

    Used for tests that check auth guards and ownership enforcement — those
    code paths return before the version-status check so PENDING is fine.
    """
    resp = await async_client.post(
        "/api/v1/documents/upload",
        headers=auth_headers,
        data={
            "project_id": alice_project["id"],
            "title": "Analysis Target",
            "document_type": "LORE",
        },
        files={"file": _TEXT_FILE},
    )
    assert resp.status_code == 202, resp.text
    return resp.json()


@pytest_asyncio.fixture
async def alice_ready_version(
    async_client: AsyncClient,
    auth_headers: dict,
    alice_project: dict,
    db_connection,
) -> dict:
    """Uploads a document and promotes the version to READY within the test transaction.

    The upload endpoint creates a PENDING version.  The analysis endpoint now
    enforces version.status == 'READY' before accepting the job.  We simulate
    the Celery ingestion pipeline completing by issuing a direct UPDATE on the
    same outer connection used by the test — no real commit, so the change is
    rolled back with everything else at test teardown.
    """
    resp = await async_client.post(
        "/api/v1/documents/upload",
        headers=auth_headers,
        data={
            "project_id": alice_project["id"],
            "title": "Analysis Ready Target",
            "document_type": "LORE",
        },
        files={"file": _TEXT_FILE},
    )
    assert resp.status_code == 202, resp.text
    data = resp.json()

    # Promote to READY with extracted_text populated, mimicking the Celery task.
    # The upload's session issued SAVEPOINT/RELEASE, so the row is visible here.
    await db_connection.execute(
        text(
            "UPDATE document_versions "
            "SET status = 'READY', extracted_text = 'Canonical lore content.' "
            "WHERE id = :vid"
        ),
        {"vid": data["version_id"]},
    )
    return data


@pytest.fixture
def mock_analysis_bg(mock_analysis_task):
    """The Celery analysis task, patched autouse in conftest.py."""
    return mock_analysis_task


def _analysis_body(project_id: str, document_id: str, version_id: str) -> dict:
    return {
        "project_id": project_id,
        "document_id": document_id,
        "version_id": version_id,
        "analysis_mode": "FULL",
        "top_k_rules": 15,
    }


# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
# POST /api/v1/analyze
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━


class TestSubmitAnalysis:
    async def test_unauthenticated_returns_401(
        self, async_client: AsyncClient, alice_project: dict, alice_version: dict
    ):
        # Auth guard fires before version-status check — PENDING fixture is fine here.
        resp = await async_client.post(
            "/api/v1/analyze",
            json=_analysis_body(
                alice_project["id"],
                alice_version["document_id"],
                alice_version["version_id"],
            ),
        )
        assert resp.status_code == 401

    async def test_authenticated_returns_202_pending(
        self,
        async_client: AsyncClient,
        auth_headers: dict,
        alice_project: dict,
        alice_ready_version: dict,
        mock_analysis_bg,
    ):
        resp = await async_client.post(
            "/api/v1/analyze",
            headers=auth_headers,
            json=_analysis_body(
                alice_project["id"],
                alice_ready_version["document_id"],
                alice_ready_version["version_id"],
            ),
        )
        assert resp.status_code == 202
        data = resp.json()
        assert data["status"] == "PENDING"
        uuid.UUID(data["report_id"])  # raises ValueError if malformed

    async def test_response_schema_has_required_fields(
        self,
        async_client: AsyncClient,
        auth_headers: dict,
        alice_project: dict,
        alice_ready_version: dict,
        mock_analysis_bg,
    ):
        resp = await async_client.post(
            "/api/v1/analyze",
            headers=auth_headers,
            json=_analysis_body(
                alice_project["id"],
                alice_ready_version["document_id"],
                alice_ready_version["version_id"],
            ),
        )
        assert resp.status_code == 202
        assert {"report_id", "status"}.issubset(resp.json().keys())

    async def test_version_without_extracted_text_returns_409(
        self,
        async_client: AsyncClient,
        auth_headers: dict,
        alice_project: dict,
        alice_version: dict,  # PENDING upload — extracted_text is NULL
    ):
        """Analysis must be rejected when the Celery pipeline hasn't extracted text yet."""
        resp = await async_client.post(
            "/api/v1/analyze",
            headers=auth_headers,
            json=_analysis_body(
                alice_project["id"],
                alice_version["document_id"],
                alice_version["version_id"],
            ),
        )
        assert resp.status_code == 409

    async def test_nonexistent_version_returns_404(
        self,
        async_client: AsyncClient,
        auth_headers: dict,
        alice_project: dict,
    ):
        resp = await async_client.post(
            "/api/v1/analyze",
            headers=auth_headers,
            json=_analysis_body(
                alice_project["id"],
                str(uuid.uuid4()),
                str(uuid.uuid4()),
            ),
        )
        assert resp.status_code == 404

    async def test_cross_user_version_returns_404(
        self,
        async_client: AsyncClient,
        auth_headers_bob: dict,
        alice_project: dict,
        alice_version: dict,  # ownership check fires before status check
    ):
        """Bob cannot trigger analysis on a version belonging to Alice."""
        resp = await async_client.post(
            "/api/v1/analyze",
            headers=auth_headers_bob,
            json=_analysis_body(
                alice_project["id"],
                alice_version["document_id"],
                alice_version["version_id"],
            ),
        )
        assert resp.status_code == 404

    async def test_analysis_is_enqueued_to_celery_with_string_args(
        self,
        async_client: AsyncClient,
        auth_headers: dict,
        alice_project: dict,
        alice_ready_version: dict,
        mock_analysis_bg,
    ):
        """Analysis runs in the worker, not the API process. Args must be plain
        strings/ints — Celery's JSON serializer cannot carry a uuid.UUID."""
        resp = await async_client.post(
            "/api/v1/analyze",
            headers=auth_headers,
            json=_analysis_body(
                alice_project["id"],
                alice_ready_version["document_id"],
                alice_ready_version["version_id"],
            ),
        )
        mock_analysis_bg.delay.assert_called_once_with(
            report_id=resp.json()["report_id"],
            project_id=alice_project["id"],
            version_id=alice_ready_version["version_id"],
            top_k=15,
            analysis_mode="FULL",
        )

    async def test_rejected_request_enqueues_nothing(
        self,
        async_client: AsyncClient,
        auth_headers: dict,
        alice_project: dict,
        alice_version: dict,  # no extracted_text → 409
        mock_analysis_bg,
    ):
        await async_client.post(
            "/api/v1/analyze",
            headers=auth_headers,
            json=_analysis_body(
                alice_project["id"],
                alice_version["document_id"],
                alice_version["version_id"],
            ),
        )
        mock_analysis_bg.delay.assert_not_called()


# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
# GET /api/v1/analyze/{report_id}
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━


class TestGetReport:
    async def _submit(
        self,
        client: AsyncClient,
        headers: dict,
        project_id: str,
        document_id: str,
        version_id: str,
        mock_bg,
    ) -> str:
        resp = await client.post(
            "/api/v1/analyze",
            headers=headers,
            json=_analysis_body(project_id, document_id, version_id),
        )
        assert resp.status_code == 202
        return resp.json()["report_id"]

    async def test_unauthenticated_returns_401(
        self,
        async_client: AsyncClient,
        auth_headers: dict,
        alice_project: dict,
        alice_ready_version: dict,
        mock_analysis_bg,
    ):
        report_id = await self._submit(
            async_client,
            auth_headers,
            alice_project["id"],
            alice_ready_version["document_id"],
            alice_ready_version["version_id"],
            mock_analysis_bg,
        )
        resp = await async_client.get(f"/api/v1/analyze/{report_id}")
        assert resp.status_code == 401

    async def test_owner_gets_200_with_correct_schema(
        self,
        async_client: AsyncClient,
        auth_headers: dict,
        alice_project: dict,
        alice_ready_version: dict,
        mock_analysis_bg,
    ):
        report_id = await self._submit(
            async_client,
            auth_headers,
            alice_project["id"],
            alice_ready_version["document_id"],
            alice_ready_version["version_id"],
            mock_analysis_bg,
        )
        resp = await async_client.get(
            f"/api/v1/analyze/{report_id}", headers=auth_headers
        )
        assert resp.status_code == 200
        data = resp.json()
        assert {"report_id", "status", "report", "created_at", "completed_at"}.issubset(
            data.keys()
        )
        assert data["report_id"] == report_id
        assert data["status"] == "PENDING"
        # MDD v1.10.0: the report names the version it analyzed.
        assert data["project_id"] == alice_project["id"]
        assert data["document_id"] == alice_ready_version["document_id"]
        assert data["version_id"] == alice_ready_version["version_id"]
        assert data["version_number"] == alice_ready_version["version_number"]
        assert data["document_title"] == "Analysis Ready Target"

    async def test_nonexistent_report_returns_404(
        self, async_client: AsyncClient, auth_headers: dict
    ):
        resp = await async_client.get(
            f"/api/v1/analyze/{uuid.uuid4()}", headers=auth_headers
        )
        assert resp.status_code == 404

    async def test_cross_user_report_returns_404(
        self,
        async_client: AsyncClient,
        auth_headers: dict,
        auth_headers_bob: dict,
        alice_project: dict,
        alice_ready_version: dict,
        mock_analysis_bg,
    ):
        """Bob cannot read Alice's analysis report."""
        report_id = await self._submit(
            async_client,
            auth_headers,
            alice_project["id"],
            alice_ready_version["document_id"],
            alice_ready_version["version_id"],
            mock_analysis_bg,
        )
        resp = await async_client.get(
            f"/api/v1/analyze/{report_id}", headers=auth_headers_bob
        )
        assert resp.status_code == 404


# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
# GET /api/v1/projects — last_report summary (MDD v1.11.0)
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━


class TestProjectListLastReport:
    async def test_pending_report_has_no_counts(
        self,
        async_client: AsyncClient,
        auth_headers: dict,
        alice_project: dict,
        alice_ready_version: dict,
        mock_analysis_bg,
    ):
        resp = await async_client.post(
            "/api/v1/analyze",
            headers=auth_headers,
            json=_analysis_body(
                alice_project["id"],
                alice_ready_version["document_id"],
                alice_ready_version["version_id"],
            ),
        )
        report_id = resp.json()["report_id"]

        items = (await async_client.get("/api/v1/projects", headers=auth_headers)).json()["items"]
        last = next(i for i in items if i["id"] == alice_project["id"])["last_report"]

        assert last["report_id"] == report_id
        assert last["status"] == "PENDING"
        assert last["document_title"] == "Analysis Ready Target"
        assert last["conflict_count"] is None
        assert last["highest_severity"] is None

    async def test_complete_report_counts_conflicts_and_takes_worst_severity(
        self,
        async_client: AsyncClient,
        auth_headers: dict,
        alice_project: dict,
        alice_ready_version: dict,
        mock_analysis_bg,
        db_connection,
    ):
        resp = await async_client.post(
            "/api/v1/analyze",
            headers=auth_headers,
            json=_analysis_body(
                alice_project["id"],
                alice_ready_version["document_id"],
                alice_ready_version["version_id"],
            ),
        )
        report_id = resp.json()["report_id"]
        payload = (
            '{"summary": "s", "warnings": [], "suggestions": [], "rules_evaluated": 1,'
            ' "analysis_mode": "FULL", "conflicts": [{"severity": "LOW"}, {"severity": "HIGH"}]}'
        )
        await db_connection.execute(
            text(
                "UPDATE analysis_reports SET status = 'COMPLETE', "
                "report_payload = CAST(:p AS JSONB) WHERE id = :rid"
            ),
            {"p": payload, "rid": report_id},
        )

        items = (await async_client.get("/api/v1/projects", headers=auth_headers)).json()["items"]
        last = next(i for i in items if i["id"] == alice_project["id"])["last_report"]

        assert last["status"] == "COMPLETE"
        assert last["conflict_count"] == 2
        assert last["highest_severity"] == "HIGH"
