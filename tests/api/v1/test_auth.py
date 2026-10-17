"""
Authentication endpoint tests.

Covers:
  POST /api/v1/auth/register — happy path, duplicate email, payload validation
  POST /api/v1/auth/token   — valid credentials, JWT structure, bad credentials
"""
import uuid

import pytest
from httpx import AsyncClient

from app.core.security import decode_access_token

pytestmark = pytest.mark.asyncio


# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
# POST /api/v1/auth/register
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━


class TestRegister:
    async def test_happy_path_returns_201_with_safe_user_fields(
        self, async_client: AsyncClient
    ):
        # Arrange
        payload = {
            "email": "newuser@example.com",
            "password": "Password1!",
            "display_name": "New User",
        }

        # Act
        resp = await async_client.post("/api/v1/auth/register", json=payload)

        # Assert
        assert resp.status_code == 201
        data = resp.json()
        assert data["email"] == "newuser@example.com"
        assert data["display_name"] == "New User"
        assert "id" in data
        assert "created_at" in data
        # Passwords must never leak in any form
        assert "password" not in data
        assert "hashed_password" not in data

    async def test_returned_id_is_a_valid_uuid(self, async_client: AsyncClient):
        # Arrange / Act
        resp = await async_client.post(
            "/api/v1/auth/register",
            json={"email": "uuid_check@example.com", "password": "Password1!"},
        )

        # Assert
        assert resp.status_code == 201
        uuid.UUID(resp.json()["id"])  # raises ValueError if malformed

    async def test_email_is_normalised_to_lowercase(self, async_client: AsyncClient):
        # Arrange — mixed-case input
        resp = await async_client.post(
            "/api/v1/auth/register",
            json={"email": "UPPER@EXAMPLE.COM", "password": "Password1!"},
        )

        # Assert
        assert resp.status_code == 201
        assert resp.json()["email"] == "upper@example.com"

    async def test_duplicate_email_returns_409(self, async_client: AsyncClient):
        # Arrange — first registration
        payload = {"email": "dup@example.com", "password": "Password1!"}
        await async_client.post("/api/v1/auth/register", json=payload)

        # Act — second registration with the same email
        resp = await async_client.post("/api/v1/auth/register", json=payload)

        # Assert
        assert resp.status_code == 409

    async def test_password_shorter_than_8_chars_returns_422(
        self, async_client: AsyncClient
    ):
        # Arrange
        payload = {"email": "short@example.com", "password": "abc"}

        # Act
        resp = await async_client.post("/api/v1/auth/register", json=payload)

        # Assert
        assert resp.status_code == 422

    async def test_missing_password_field_returns_422(self, async_client: AsyncClient):
        # Act — email provided but no password
        resp = await async_client.post(
            "/api/v1/auth/register", json={"email": "nopw@example.com"}
        )

        # Assert
        assert resp.status_code == 422

    async def test_missing_email_field_returns_422(self, async_client: AsyncClient):
        # Act
        resp = await async_client.post(
            "/api/v1/auth/register", json={"password": "Password1!"}
        )

        # Assert
        assert resp.status_code == 422

    async def test_malformed_email_returns_422(self, async_client: AsyncClient):
        resp = await async_client.post(
            "/api/v1/auth/register",
            json={"email": "not-an-email", "password": "Password1!"},
        )
        assert resp.status_code == 422

    async def test_password_over_72_bytes_returns_422_not_500(
        self, async_client: AsyncClient
    ):
        """bcrypt raises above 72 bytes; that used to escape as a 500."""
        resp = await async_client.post(
            "/api/v1/auth/register",
            json={"email": "long@example.com", "password": "a" * 73},
        )
        assert resp.status_code == 422

    async def test_password_limit_is_bytes_not_characters(
        self, async_client: AsyncClient
    ):
        # 30 chars × 3 bytes = 90 bytes: under a char limit, over the byte limit.
        resp = await async_client.post(
            "/api/v1/auth/register",
            json={"email": "cjk@example.com", "password": "密" * 30},
        )
        assert resp.status_code == 422

    async def test_password_of_exactly_72_bytes_is_accepted(
        self, async_client: AsyncClient
    ):
        resp = await async_client.post(
            "/api/v1/auth/register",
            json={"email": "edge@example.com", "password": "a" * 72},
        )
        assert resp.status_code == 201


# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
# POST /api/v1/auth/token
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━


class TestToken:
    async def _create_user(self, client: AsyncClient, email: str, password: str) -> None:
        await client.post(
            "/api/v1/auth/register",
            json={"email": email, "password": password},
        )

    async def test_valid_credentials_return_200_with_bearer_token(
        self, async_client: AsyncClient
    ):
        # Arrange
        await self._create_user(async_client, "login@example.com", "Password1!")

        # Act
        resp = await async_client.post(
            "/api/v1/auth/token",
            data={"username": "login@example.com", "password": "Password1!"},
        )

        # Assert
        assert resp.status_code == 200
        data = resp.json()
        assert "access_token" in data
        assert data["token_type"] == "bearer"
        assert isinstance(data["expires_in"], int) and data["expires_in"] > 0

    async def test_token_carries_valid_sub_and_exp_claims(
        self, async_client: AsyncClient
    ):
        # Arrange
        await self._create_user(async_client, "jwt@example.com", "Password1!")
        token_resp = await async_client.post(
            "/api/v1/auth/token",
            data={"username": "jwt@example.com", "password": "Password1!"},
        )
        token = token_resp.json()["access_token"]

        # Act — decode without making a network call
        payload = decode_access_token(token)

        # Assert — required JWT claims
        assert "sub" in payload
        assert "exp" in payload
        uuid.UUID(payload["sub"])  # sub must be a valid user UUID

    async def test_wrong_password_returns_401(self, async_client: AsyncClient):
        # Arrange
        await self._create_user(async_client, "wrongpw@example.com", "Password1!")

        # Act
        resp = await async_client.post(
            "/api/v1/auth/token",
            data={"username": "wrongpw@example.com", "password": "NotThePassword"},
        )

        # Assert
        assert resp.status_code == 401

    async def test_unknown_email_returns_401(self, async_client: AsyncClient):
        # Act — no prior registration
        resp = await async_client.post(
            "/api/v1/auth/token",
            data={"username": "ghost@example.com", "password": "Password1!"},
        )

        # Assert
        assert resp.status_code == 401

    async def test_login_is_case_insensitive_for_email(
        self, async_client: AsyncClient
    ):
        # Arrange — register with lowercase
        await self._create_user(async_client, "case@example.com", "Password1!")

        # Act — login with uppercase variant
        resp = await async_client.post(
            "/api/v1/auth/token",
            data={"username": "CASE@EXAMPLE.COM", "password": "Password1!"},
        )

        # Assert — email normalisation makes this succeed
        assert resp.status_code == 200

    async def test_token_endpoint_rejects_json_body(self, async_client: AsyncClient):
        # Act — OAuth2 spec requires form encoding; JSON must be rejected
        resp = await async_client.post(
            "/api/v1/auth/token",
            json={"username": "any@example.com", "password": "Password1!"},
        )

        # Assert — FastAPI returns 422 when form fields are missing
        assert resp.status_code == 422
