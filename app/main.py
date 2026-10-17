from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.v1.router import api_router
from app.core.config import settings
from app.db.base import Base

APP_VERSION = "1.0.0"


def create_app() -> FastAPI:
    application = FastAPI(
        title="Automated Content Continuity Pipeline",
        version=APP_VERSION,
        docs_url="/docs",
        redoc_url="/redoc",
    )
    application.add_middleware(
        CORSMiddleware,
        # Sourced from settings so a non-localhost deployment is a config change,
        # not a code change.
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # Liveness probe. Mounted at the root, NOT under /api/v1 — health is
    # infrastructure, not part of the versioned API contract, and the path must
    # survive a future /api/v2. Deliberately checks no dependencies: reporting
    # unhealthy because Postgres blipped would make the orchestrator restart an
    # API process that is itself fine. Readiness (which does check dependencies)
    # belongs in a separate /ready probe.
    @application.get("/health", tags=["operational"])
    async def health() -> dict[str, str]:
        return {
            "status": "ok",
            "environment": settings.APP_ENVIRONMENT,
            "version": APP_VERSION,
        }

    application.include_router(api_router, prefix="/api/v1")
    return application


app = create_app()
