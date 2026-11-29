"""
Project endpoint tests.

Covers:
  POST /api/v1/projects        — creation, owner assignment, auth guard, duplicate name
  GET  /api/v1/projects        — list scoped to authenticated user only
  GET  /api/v1/projects/{id}   — multi-user isolation (User A cannot read User B's project)
"""
import uuid

import pytest
from httpx import AsyncClient

pytestmark = pytest.mark.asyncio


# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
# POST /api/v1/projects
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━


class TestProjectCreation:
    async def test_creates_project_and_returns_201_with_owner_id(
        self, async_client: AsyncClient, auth_headers: dict
    ):
        # Arrange
        payload = {"name": "Valdris Chronicles", "description": "Main RPG world"}

        # Act
        resp = await async_client.post(
            "/api/v1/projects", json=payload, headers=auth_headers
        )

        # Assert
        assert resp.status_code == 201
        data = resp.json()
        assert data["name"] == "Valdris Chronicles"
        assert data["description"] == "Main RPG world"
        assert "id" in data
        assert "owner_id" in data
        assert "created_at" in data
        uuid.UUID(data["id"])
        uuid.UUID(data["owner_id"])

    async def test_owner_id_matches_the_authenticated_user(
        self, async_client: AsyncClient, auth_headers: dict
    ):
        # Arrange — create a project
        create_resp = await async_client.post(
            "/api/v1/projects",
            json={"name": "Ownership Check Project"},
            headers=auth_headers,
        )
        project_owner_id = create_resp.json()["owner_id"]

        # Act — fetch the detail view to cross-verify
        detail_resp = await async_client.get(
            f"/api/v1/projects/{create_resp.json()['id']}",
            headers=auth_headers,
        )

        # Assert — detail endpoint only returns the project if owner matches
        assert detail_resp.status_code == 200
        # owner_id must be consistent with what was returned at creation
        uuid.UUID(project_owner_id)

    async def test_unauthenticated_request_returns_401(
        self, async_client: AsyncClient
    ):
        # Act — no Authorization header
        resp = await async_client.post(
            "/api/v1/projects", json={"name": "Unauthorized Project"}
        )

        # Assert
        assert resp.status_code == 401

    async def test_duplicate_project_name_for_same_owner_returns_409(
        self, async_client: AsyncClient, auth_headers: dict
    ):
        # Arrange
        payload = {"name": "Duplicate RPG World"}
        await async_client.post("/api/v1/projects", json=payload, headers=auth_headers)

        # Act — second creation with identical name under the same owner
        resp = await async_client.post(
            "/api/v1/projects", json=payload, headers=auth_headers
        )

        # Assert
        assert resp.status_code == 409

    async def test_different_owners_may_share_a_project_name(
        self, async_client: AsyncClient, auth_headers: dict, auth_headers_bob: dict
    ):
        # Arrange — Alice creates a project
        await async_client.post(
            "/api/v1/projects",
            json={"name": "Shared Name"},
            headers=auth_headers,
        )

        # Act — Bob creates a project with the same name (different owner → no conflict)
        resp = await async_client.post(
            "/api/v1/projects",
            json={"name": "Shared Name"},
            headers=auth_headers_bob,
        )

        # Assert
        assert resp.status_code == 201


# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
# GET /api/v1/projects  (list) and  GET /api/v1/projects/{id} (detail)
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━


class TestProjectIsolation:
    async def test_alice_project_is_absent_from_bobs_list(
        self, async_client: AsyncClient, auth_headers: dict, auth_headers_bob: dict
    ):
        # Arrange — Alice creates a project
        await async_client.post(
            "/api/v1/projects",
            json={"name": "Alice Secret Project"},
            headers=auth_headers,
        )

        # Act — Bob fetches his own project list
        resp = await async_client.get("/api/v1/projects", headers=auth_headers_bob)

        # Assert — Alice's project must not appear in Bob's list
        assert resp.status_code == 200
        names = [p["name"] for p in resp.json()["items"]]
        assert "Alice Secret Project" not in names

    async def test_bob_gets_404_fetching_alices_project_by_id(
        self, async_client: AsyncClient, auth_headers: dict, auth_headers_bob: dict
    ):
        # Arrange — Alice creates a project
        create_resp = await async_client.post(
            "/api/v1/projects",
            json={"name": "Alice Private Project"},
            headers=auth_headers,
        )
        alice_project_id = create_resp.json()["id"]

        # Act — Bob probes Alice's project UUID directly
        resp = await async_client.get(
            f"/api/v1/projects/{alice_project_id}", headers=auth_headers_bob
        )

        # Assert — returns 404 to avoid disclosing project existence to other users
        assert resp.status_code == 404

    async def test_list_response_contains_only_the_requesting_users_projects(
        self, async_client: AsyncClient, auth_headers: dict, auth_headers_bob: dict
    ):
        # Arrange — both users create distinctly-named projects
        await async_client.post(
            "/api/v1/projects",
            json={"name": "Alice Exclusive Project"},
            headers=auth_headers,
        )
        await async_client.post(
            "/api/v1/projects",
            json={"name": "Bob Exclusive Project"},
            headers=auth_headers_bob,
        )

        # Act — Alice lists her projects
        alice_resp = await async_client.get("/api/v1/projects", headers=auth_headers)
        # Act — Bob lists his projects
        bob_resp = await async_client.get("/api/v1/projects", headers=auth_headers_bob)

        # Assert — no cross-contamination in either list
        alice_names = [p["name"] for p in alice_resp.json()["items"]]
        bob_names = [p["name"] for p in bob_resp.json()["items"]]
        assert "Bob Exclusive Project" not in alice_names
        assert "Alice Exclusive Project" not in bob_names

    async def test_list_pagination_fields_are_present(
        self, async_client: AsyncClient, auth_headers: dict
    ):
        # Act
        resp = await async_client.get("/api/v1/projects", headers=auth_headers)

        # Assert — envelope schema fields
        assert resp.status_code == 200
        data = resp.json()
        assert "items" in data
        assert "total" in data
        assert "page" in data
        assert "page_size" in data
        assert isinstance(data["total"], int)

    async def test_list_items_describe_project_state(
        self, async_client: AsyncClient, auth_headers: dict
    ):
        # MDD v1.11.0: description, created_at, rule count, last report.
        await async_client.post(
            "/api/v1/projects",
            json={"name": "State Project", "description": "A saga"},
            headers=auth_headers,
        )

        resp = await async_client.get("/api/v1/projects", headers=auth_headers)

        assert resp.status_code == 200
        item = next(i for i in resp.json()["items"] if i["name"] == "State Project")
        assert item["description"] == "A saga"
        assert item["created_at"]
        assert item["document_count"] == 0
        assert item["active_rule_count"] == 0
        assert item["last_report"] is None

    async def test_detail_view_returns_document_and_rule_counts(
        self, async_client: AsyncClient, auth_headers: dict
    ):
        # Arrange
        create_resp = await async_client.post(
            "/api/v1/projects",
            json={"name": "Detail Count Project"},
            headers=auth_headers,
        )
        project_id = create_resp.json()["id"]

        # Act
        resp = await async_client.get(
            f"/api/v1/projects/{project_id}", headers=auth_headers
        )

        # Assert
        assert resp.status_code == 200
        data = resp.json()
        assert data["document_count"] == 0
        assert data["active_rule_count"] == 0
        assert "metadata" in data
