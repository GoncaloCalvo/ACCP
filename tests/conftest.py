# ── ENV SETUP ──────────────────────────────────────────────────────────────
# Must precede ALL app.* imports so pydantic Settings() sees the test values.
import asyncio
import os
import tempfile
from pathlib import Path

_TEST_ENV: dict[str, str] = {
    "APP_SECRET_KEY": "test-secret-key-minimum-32-chars-here!",
    "DATABASE_URL": os.environ.get(
        "TEST_DATABASE_URL",
        "postgresql+asyncpg://accp:password@localhost:5432/accp_test",
    ),
    "REDIS_URL": "redis://localhost:6379/1",
    "GOOGLE_API_KEY": "fake-google-api-key-for-tests",
    "UPLOAD_BASE_DIR": str(Path(tempfile.gettempdir()) / "accp_test_uploads"),
    "APP_ENVIRONMENT": "test",
}
for _k, _v in _TEST_ENV.items():
    os.environ.setdefault(_k, _v)

# ── Third-party + app imports ─────────────────────────────────────────────────
from collections.abc import AsyncGenerator
from unittest.mock import MagicMock, patch

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine
from sqlalchemy.pool import NullPool

from app.db.base import Base  # registers all ORM models with Base.metadata
from app.db.session import get_db
from app.main import app

_TEST_DB_URL: str = os.environ["DATABASE_URL"]


# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
# SCHEMA SETUP / TEARDOWN  (synchronous, session-scoped)
#
# WHY synchronous: pytest-asyncio 0.23.x creates a separate event loop per
# test function under asyncio_mode="auto".  A session-scoped *async* fixture
# would run in a different event loop than function-scoped tests, causing
# "Task pending" RuntimeErrors when asyncpg tries to use a connection bound
# to the session loop from inside a function loop.
#
# Using asyncio.run() inside a plain @pytest.fixture bypasses this entirely:
# the schema is set up in a throwaway loop that is fully closed before the
# first test's loop is created, so there is zero cross-loop state.
#
# Prerequisite (once):
#   docker compose exec postgres psql -U accp -d accp_db \
#       -c "CREATE DATABASE accp_test;"
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━


@pytest.fixture(scope="session", autouse=True)
def create_test_schema():
    async def _setup() -> None:
        engine = create_async_engine(_TEST_DB_URL, poolclass=NullPool, echo=False)
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.drop_all)
            await conn.run_sync(Base.metadata.create_all)
        await engine.dispose()

    async def _teardown() -> None:
        engine = create_async_engine(_TEST_DB_URL, poolclass=NullPool, echo=False)
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.drop_all)
        await engine.dispose()

    _db_available = True
    try:
        asyncio.run(_setup())
    except Exception as exc:
        # Postgres unreachable (e.g. Docker not running).
        # Service-layer tests that mock the DB will still pass.
        # API endpoint tests will fail at their own DB operations with clear errors.
        import warnings
        warnings.warn(
            f"Test DB unavailable — schema setup skipped ({exc.__class__.__name__}). "
            "Start Docker to run API endpoint tests.",
            stacklevel=1,
        )
        _db_available = False

    yield

    if _db_available:
        try:
            asyncio.run(_teardown())
        except Exception:
            pass


# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
# PER-TEST CONNECTION  (function-scoped, NullPool)
#
# NullPool means every engine.connect() opens a brand-new asyncpg connection
# and closing it truly disconnects — no connection is ever returned to a pool
# that a later test could inherit in a broken state.
#
# The outer BEGIN/ROLLBACK wraps the entire test so all writes are discarded
# unconditionally on teardown, regardless of what the test code did.
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━


@pytest_asyncio.fixture
async def db_connection():
    engine = create_async_engine(_TEST_DB_URL, poolclass=NullPool, echo=False)
    async with engine.connect() as conn:
        await conn.begin()
        yield conn
        await conn.rollback()
    await engine.dispose()


# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
# ASYNC HTTP CLIENT
#
# _get_db_override creates a FRESH AsyncSession for every HTTP request.
#
# WHY fresh per request (not shared): the old design yielded a single shared
# AsyncSession for all requests in one test.  asyncpg is strictly single-
# operation — it raises "another operation is in progress" if you issue a new
# query while a previous one is still being tracked on the same session object
# (e.g. after a SAVEPOINT commit leaves internal state open).  A new session
# per request starts with a clean slate while still sharing the outer
# connection-level transaction.
#
# join_transaction_mode="create_savepoint": when the endpoint calls
# session.commit(), SQLAlchemy issues SAVEPOINT / RELEASE SAVEPOINT rather
# than a real COMMIT, so the outer ROLLBACK in teardown still unwinds all
# writes from every request in the test.
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━


@pytest_asyncio.fixture
async def async_client(db_connection) -> AsyncGenerator[AsyncClient, None]:
    async def _get_db_override() -> AsyncGenerator[AsyncSession, None]:
        session = AsyncSession(
            bind=db_connection,
            expire_on_commit=False,
            autoflush=False,
            join_transaction_mode="create_savepoint",
        )
        try:
            yield session
        finally:
            await session.close()

    app.dependency_overrides[get_db] = _get_db_override
    async with AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://test",
    ) as client:
        yield client
    app.dependency_overrides.clear()


# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
# GOOGLE GENERATIVE AI MOCK
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━


@pytest.fixture
def mock_genai():
    """Stubs the google-genai client with a valid JSON response — no network calls.

    Patches the **import site** (`...continuity_analysis_service.genai`) rather
    than `google.genai`, matching the convention used for the Celery task mocks:
    the service binds `genai` at import, so patching the origin module would not
    affect the name the service actually calls.

    The response text is a *complete, schema-valid* AnalysisReportPayload. It has
    to be, now that `_parse_llm_response` validates types rather than just
    checking that keys exist.
    """
    _llm_response = MagicMock()
    _llm_response.text = (
        '{"summary":"No conflicts detected.","conflicts":[],'
        '"warnings":[],"suggestions":[],"rules_evaluated":0,"analysis_mode":"FULL"}'
    )
    _llm_response.usage_metadata.prompt_token_count = 120
    _llm_response.usage_metadata.candidates_token_count = 40

    _client_instance = MagicMock()
    _client_instance.models.generate_content.return_value = _llm_response

    with patch(
        "app.services.continuity_analysis_service.genai.Client",
        MagicMock(return_value=_client_instance),
    ):
        yield {
            "client": _client_instance,
            "generate_content": _client_instance.models.generate_content,
            "response": _llm_response,
        }


# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
# CELERY TASK MOCK  (autouse — fires for every test automatically)
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━


@pytest.fixture(autouse=True)
def mock_celery_task():
    with patch(
        "app.services.document_ingestion_service.process_document_version"
    ) as _mock:
        _mock.delay.return_value = MagicMock(id="fake-celery-task-id")
        yield _mock


@pytest.fixture(autouse=True)
def mock_analysis_task():
    """Patches the analysis task at its import site in the endpoint, so
    POST /analyze never needs a Redis broker or a worker."""
    with patch("app.api.v1.endpoints.analysis.run_continuity_analysis") as _mock:
        _mock.delay.return_value = MagicMock(id="fake-analysis-task-id")
        yield _mock


# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
# AUTH HELPERS & CONVENIENCE FIXTURES
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━


async def _register_and_login(
    client: AsyncClient,
    email: str,
    password: str,
    display_name: str = "Tester",
) -> str:
    """Registers a user via the API and returns a valid Bearer token."""
    await client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": password, "display_name": display_name},
    )
    resp = await client.post(
        "/api/v1/auth/token",
        data={"username": email, "password": password},
    )
    return resp.json()["access_token"]


@pytest_asyncio.fixture
async def auth_headers(async_client: AsyncClient) -> dict[str, str]:
    """Alice — primary authenticated user."""
    token = await _register_and_login(
        async_client, "alice@test.accp", "AlicePass1!", "Alice"
    )
    return {"Authorization": f"Bearer {token}"}


@pytest_asyncio.fixture
async def auth_headers_bob(async_client: AsyncClient) -> dict[str, str]:
    """Bob — second user for multi-user isolation tests."""
    token = await _register_and_login(
        async_client, "bob@test.accp", "BobPass456!", "Bob"
    )
    return {"Authorization": f"Bearer {token}"}


@pytest_asyncio.fixture
async def alice_project(
    async_client: AsyncClient, auth_headers: dict[str, str]
) -> dict:
    """A project owned by Alice, pre-created for document upload tests."""
    resp = await async_client.post(
        "/api/v1/projects",
        json={"name": "Alice Test Project", "description": "Default test project"},
        headers=auth_headers,
    )
    assert resp.status_code == 201, resp.text
    return resp.json()


@pytest_asyncio.fixture
async def bob_project(
    async_client: AsyncClient, auth_headers_bob: dict[str, str]
) -> dict:
    """A project owned by Bob — gives cross-tenant write tests a *valid* project
    to name, so the ownership gate is what's under test rather than existence."""
    resp = await async_client.post(
        "/api/v1/projects",
        json={"name": "Bob Test Project", "description": "Second tenant project"},
        headers=auth_headers_bob,
    )
    assert resp.status_code == 201, resp.text
    return resp.json()
