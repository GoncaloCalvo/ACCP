from fastapi import FastAPI

from app.api.v1.router import api_router
from app.db.base import Base


def create_app() -> FastAPI:
    application = FastAPI(
        title="Automated Content Continuity Pipeline",
        version="1.0.0",
        docs_url="/docs",
        redoc_url="/redoc",
    )
    application.include_router(api_router, prefix="/api/v1")
    return application


app = create_app()
