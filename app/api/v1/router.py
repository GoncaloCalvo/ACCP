from fastapi import APIRouter

from app.api.v1.endpoints import analysis, auth, documents, projects, rules

api_router = APIRouter()

api_router.include_router(auth.router)
api_router.include_router(projects.router)
api_router.include_router(rules.router)
api_router.include_router(documents.router)
api_router.include_router(analysis.router)
