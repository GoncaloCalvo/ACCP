"""
Continuity-rule endpoint tests (MDD Section 4.4).

Covers:
  POST   /api/v1/projects/{project_id}/rules            — create + vector hook, 422, 409, auth, tenant 404
  GET    /api/v1/projects/{project_id}/rules            — list + filters, tenant 404, auth
  GET    /api/v1/projects/{project_id}/rules/{rule_id}  — fetch, cross-project / cross-user 404
  PUT    /api/v1/projects/{project_id}/rules/{rule_id}  — update + re-index, 422, tenant 404
  DELETE /api/v1/projects/{project_id}/rules/{rule_id}  — removal, tenant 404

The VectorizationService.index_continuity_rule hook is patched out so no ChromaDB
or Gemini network call is made; tests assert it IS invoked on create/update.
"""
import uuid
from unittest.mock import patch

import pytest
import pytest_asyncio
from httpx import AsyncClient

from app.api.v1.endpoints import rules as rules_module

pytestmark = pytest.mark.asyncio


# ── Fixtures ──────────────────────────────────────────────────────────────────


@pytest.fixture(autouse=True)
def mock_rule_vectorization():
    """Stub the ChromaDB/Gemini indexing hook for every test in this module.

    Function-scoped + autouse → call_count resets to 0 for each test, so
    hook-dispatch assertions are exact.
    """
    with patch.object(
        rules_module._vectorization_svc,
        "index_continuity_rule",
        return_value="rule_chunk_stub",
    ) as m:
        yield m


@pytest.fixture(autouse=True)
def mock_rule_vector_delete():
    """Stub the vector purge hook so DELETE never reaches ChromaDB."""
    with patch.object(
        rules_module._vectorization_svc, "delete_continuity_rule_index"
    ) as m:
        yield m


def _rule_body(
    rule_key: str = "magic.source.is_dead_gods_blood",
    rule_type: str = "WORLD_STATE",
    rule_text: str = "All arcane magic derives from crystallized dead-god blood.",
    priority: int = 90,
) -> dict:
    return {
        "rule_type": rule_type,
        "rule_key": rule_key,
        "rule_text": rule_text,
        "priority": priority,
    }


@pytest_asyncio.fixture
async def alice_rule(
    async_client: AsyncClient, auth_headers: dict, alice_project: dict
) -> dict:
    """A single rule created under Alice's project."""
    resp = await async_client.post(
        f"/api/v1/projects/{alice_project['id']}/rules",
        headers=auth_headers,
        json=_rule_body(),
    )
    assert resp.status_code == 201, resp.text
    return resp.json()


@pytest_asyncio.fixture
async def alice_second_project(
    async_client: AsyncClient, auth_headers: dict
) -> dict:
    """A second project owned by Alice — for cross-project (same owner) isolation."""
    resp = await async_client.post(
        "/api/v1/projects",
        headers=auth_headers,
        json={"name": "Alice Second Project"},
    )
    assert resp.status_code == 201, resp.text
    return resp.json()


# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
# POST /api/v1/projects/{project_id}/rules
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━


class TestCreateRule:
    async def test_unauthenticated_returns_401(
        self, async_client: AsyncClient, alice_project: dict
    ):
        resp = await async_client.post(
            f"/api/v1/projects/{alice_project['id']}/rules", json=_rule_body()
        )
        assert resp.status_code == 401

    async def test_create_returns_201_with_chroma_chunk_id(
        self, async_client: AsyncClient, auth_headers: dict, alice_project: dict
    ):
        resp = await async_client.post(
            f"/api/v1/projects/{alice_project['id']}/rules",
            headers=auth_headers,
            json=_rule_body(),
        )
        assert resp.status_code == 201, resp.text
        data = resp.json()
        assert data["rule_key"] == "magic.source.is_dead_gods_blood"
        assert data["priority"] == 90
        assert data["is_active"] is True
        assert data["chroma_chunk_id"] == "rule_chunk_stub"
        assert data["project_id"] == alice_project["id"]
        uuid.UUID(data["id"])

    async def test_create_triggers_vector_hook_once(
        self,
        async_client: AsyncClient,
        auth_headers: dict,
        alice_project: dict,
        mock_rule_vectorization,
    ):
        resp = await async_client.post(
            f"/api/v1/projects/{alice_project['id']}/rules",
            headers=auth_headers,
            json=_rule_body(),
        )
        assert resp.status_code == 201
        mock_rule_vectorization.assert_called_once()
        kwargs = mock_rule_vectorization.call_args.kwargs
        assert str(kwargs["project_id"]) == alice_project["id"]
        assert kwargs["rule_key"] == "magic.source.is_dead_gods_blood"
        assert kwargs["rule_type"] == "WORLD_STATE"

    async def test_invalid_rule_type_returns_422(
        self, async_client: AsyncClient, auth_headers: dict, alice_project: dict
    ):
        resp = await async_client.post(
            f"/api/v1/projects/{alice_project['id']}/rules",
            headers=auth_headers,
            json=_rule_body(rule_type="NONSENSE"),
        )
        assert resp.status_code == 422

    async def test_duplicate_rule_key_returns_409(
        self, async_client: AsyncClient, auth_headers: dict, alice_project: dict
    ):
        body = _rule_body()
        first = await async_client.post(
            f"/api/v1/projects/{alice_project['id']}/rules",
            headers=auth_headers,
            json=body,
        )
        assert first.status_code == 201
        dup = await async_client.post(
            f"/api/v1/projects/{alice_project['id']}/rules",
            headers=auth_headers,
            json=body,
        )
        assert dup.status_code == 409

    async def test_create_on_other_users_project_returns_404(
        self,
        async_client: AsyncClient,
        auth_headers_bob: dict,
        alice_project: dict,
        mock_rule_vectorization,
    ):
        """Bob cannot add a rule to Alice's project; tenant gate fires before
        any vector work."""
        resp = await async_client.post(
            f"/api/v1/projects/{alice_project['id']}/rules",
            headers=auth_headers_bob,
            json=_rule_body(),
        )
        assert resp.status_code == 404
        mock_rule_vectorization.assert_not_called()

    async def test_create_on_nonexistent_project_returns_404(
        self, async_client: AsyncClient, auth_headers: dict
    ):
        resp = await async_client.post(
            f"/api/v1/projects/{uuid.uuid4()}/rules",
            headers=auth_headers,
            json=_rule_body(),
        )
        assert resp.status_code == 404


# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
# GET /api/v1/projects/{project_id}/rules   (list)
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━


class TestListRules:
    async def test_unauthenticated_returns_401(
        self, async_client: AsyncClient, alice_project: dict
    ):
        resp = await async_client.get(f"/api/v1/projects/{alice_project['id']}/rules")
        assert resp.status_code == 401

    async def test_list_returns_created_rule(
        self,
        async_client: AsyncClient,
        auth_headers: dict,
        alice_project: dict,
        alice_rule: dict,
    ):
        resp = await async_client.get(
            f"/api/v1/projects/{alice_project['id']}/rules", headers=auth_headers
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["total"] == 1
        assert data["items"][0]["id"] == alice_rule["id"]

    async def test_list_filters_by_rule_type(
        self, async_client: AsyncClient, auth_headers: dict, alice_project: dict
    ):
        pid = alice_project["id"]
        await async_client.post(
            f"/api/v1/projects/{pid}/rules",
            headers=auth_headers,
            json=_rule_body(rule_key="world.a", rule_type="WORLD_STATE"),
        )
        await async_client.post(
            f"/api/v1/projects/{pid}/rules",
            headers=auth_headers,
            json=_rule_body(rule_key="mech.b", rule_type="MECHANIC"),
        )
        resp = await async_client.get(
            f"/api/v1/projects/{pid}/rules?rule_type=MECHANIC", headers=auth_headers
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["total"] == 1
        assert data["items"][0]["rule_type"] == "MECHANIC"

    async def test_list_filters_by_is_active(
        self, async_client: AsyncClient, auth_headers: dict, alice_project: dict
    ):
        pid = alice_project["id"]
        create = await async_client.post(
            f"/api/v1/projects/{pid}/rules",
            headers=auth_headers,
            json=_rule_body(rule_key="toggle.me"),
        )
        rule_id = create.json()["id"]
        # Deactivate it.
        await async_client.put(
            f"/api/v1/projects/{pid}/rules/{rule_id}",
            headers=auth_headers,
            json={"is_active": False},
        )
        active = await async_client.get(
            f"/api/v1/projects/{pid}/rules?is_active=true", headers=auth_headers
        )
        inactive = await async_client.get(
            f"/api/v1/projects/{pid}/rules?is_active=false", headers=auth_headers
        )
        assert active.json()["total"] == 0
        assert inactive.json()["total"] == 1

    async def test_cross_user_list_returns_404(
        self,
        async_client: AsyncClient,
        auth_headers_bob: dict,
        alice_project: dict,
        alice_rule: dict,
    ):
        """Bob probing Alice's project rule list is denied existence."""
        resp = await async_client.get(
            f"/api/v1/projects/{alice_project['id']}/rules", headers=auth_headers_bob
        )
        assert resp.status_code == 404


# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
# GET /api/v1/projects/{project_id}/rules/{rule_id}
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━


class TestGetRule:
    async def test_owner_fetches_rule(
        self,
        async_client: AsyncClient,
        auth_headers: dict,
        alice_project: dict,
        alice_rule: dict,
    ):
        resp = await async_client.get(
            f"/api/v1/projects/{alice_project['id']}/rules/{alice_rule['id']}",
            headers=auth_headers,
        )
        assert resp.status_code == 200
        assert resp.json()["id"] == alice_rule["id"]

    async def test_nonexistent_rule_returns_404(
        self, async_client: AsyncClient, auth_headers: dict, alice_project: dict
    ):
        resp = await async_client.get(
            f"/api/v1/projects/{alice_project['id']}/rules/{uuid.uuid4()}",
            headers=auth_headers,
        )
        assert resp.status_code == 404

    async def test_cross_user_fetch_returns_404(
        self,
        async_client: AsyncClient,
        auth_headers_bob: dict,
        alice_project: dict,
        alice_rule: dict,
    ):
        resp = await async_client.get(
            f"/api/v1/projects/{alice_project['id']}/rules/{alice_rule['id']}",
            headers=auth_headers_bob,
        )
        assert resp.status_code == 404

    async def test_rule_from_another_project_returns_404(
        self,
        async_client: AsyncClient,
        auth_headers: dict,
        alice_rule: dict,
        alice_second_project: dict,
    ):
        """A valid rule UUID requested under a *different* project Alice also
        owns must still 404 — the project_id path segment is a hard tenant gate,
        not cosmetic."""
        resp = await async_client.get(
            f"/api/v1/projects/{alice_second_project['id']}/rules/{alice_rule['id']}",
            headers=auth_headers,
        )
        assert resp.status_code == 404


# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
# PUT /api/v1/projects/{project_id}/rules/{rule_id}
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━


class TestUpdateRule:
    async def test_update_changes_fields_and_reindexes(
        self,
        async_client: AsyncClient,
        auth_headers: dict,
        alice_project: dict,
        alice_rule: dict,
        mock_rule_vectorization,
    ):
        mock_rule_vectorization.reset_mock()  # ignore the create-time call
        resp = await async_client.put(
            f"/api/v1/projects/{alice_project['id']}/rules/{alice_rule['id']}",
            headers=auth_headers,
            json={
                "rule_text": "Magic now derives from living starlight.",
                "priority": 100,
            },
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["rule_text"] == "Magic now derives from living starlight."
        assert data["priority"] == 100
        # Re-index hook fired exactly once for the update.
        mock_rule_vectorization.assert_called_once()
        assert (
            mock_rule_vectorization.call_args.kwargs["rule_text"]
            == "Magic now derives from living starlight."
        )

    async def test_update_invalid_rule_type_returns_422(
        self,
        async_client: AsyncClient,
        auth_headers: dict,
        alice_project: dict,
        alice_rule: dict,
    ):
        resp = await async_client.put(
            f"/api/v1/projects/{alice_project['id']}/rules/{alice_rule['id']}",
            headers=auth_headers,
            json={"rule_type": "BOGUS"},
        )
        assert resp.status_code == 422

    async def test_cross_user_update_returns_404(
        self,
        async_client: AsyncClient,
        auth_headers_bob: dict,
        alice_project: dict,
        alice_rule: dict,
        mock_rule_vectorization,
    ):
        mock_rule_vectorization.reset_mock()
        resp = await async_client.put(
            f"/api/v1/projects/{alice_project['id']}/rules/{alice_rule['id']}",
            headers=auth_headers_bob,
            json={"priority": 1},
        )
        assert resp.status_code == 404
        mock_rule_vectorization.assert_not_called()

    async def test_update_nonexistent_rule_returns_404(
        self, async_client: AsyncClient, auth_headers: dict, alice_project: dict
    ):
        resp = await async_client.put(
            f"/api/v1/projects/{alice_project['id']}/rules/{uuid.uuid4()}",
            headers=auth_headers,
            json={"priority": 1},
        )
        assert resp.status_code == 404


# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
# DELETE /api/v1/projects/{project_id}/rules/{rule_id}
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━


class TestDeleteRule:
    async def test_delete_returns_204_and_removes_rule(
        self,
        async_client: AsyncClient,
        auth_headers: dict,
        alice_project: dict,
        alice_rule: dict,
    ):
        pid, rid = alice_project["id"], alice_rule["id"]
        resp = await async_client.delete(
            f"/api/v1/projects/{pid}/rules/{rid}", headers=auth_headers
        )
        assert resp.status_code == 204
        # Confirm it is gone.
        follow = await async_client.get(
            f"/api/v1/projects/{pid}/rules/{rid}", headers=auth_headers
        )
        assert follow.status_code == 404

    async def test_delete_purges_the_rule_vector(
        self,
        async_client: AsyncClient,
        auth_headers: dict,
        alice_project: dict,
        alice_rule: dict,
        mock_rule_vector_delete,
    ):
        """Postgres and ChromaDB must agree: an orphaned vector keeps winning
        top_k retrieval slots for a rule that no longer exists."""
        pid, rid = alice_project["id"], alice_rule["id"]
        await async_client.delete(
            f"/api/v1/projects/{pid}/rules/{rid}", headers=auth_headers
        )
        mock_rule_vector_delete.assert_called_once_with(
            uuid.UUID(pid), "rule_chunk_stub"
        )

    async def test_cross_user_delete_returns_404(
        self,
        async_client: AsyncClient,
        auth_headers: dict,
        auth_headers_bob: dict,
        alice_project: dict,
        alice_rule: dict,
        mock_rule_vector_delete,
    ):
        resp = await async_client.delete(
            f"/api/v1/projects/{alice_project['id']}/rules/{alice_rule['id']}",
            headers=auth_headers_bob,
        )
        assert resp.status_code == 404
        mock_rule_vector_delete.assert_not_called()
        # Rule must still exist for Alice.
        still = await async_client.get(
            f"/api/v1/projects/{alice_project['id']}/rules/{alice_rule['id']}",
            headers=auth_headers,
        )
        assert still.status_code == 200

    async def test_delete_nonexistent_rule_returns_404(
        self, async_client: AsyncClient, auth_headers: dict, alice_project: dict
    ):
        resp = await async_client.delete(
            f"/api/v1/projects/{alice_project['id']}/rules/{uuid.uuid4()}",
            headers=auth_headers,
        )
        assert resp.status_code == 404
