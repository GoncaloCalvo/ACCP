# CLAUDE.md — ACCP Session State File
**Last Updated:** 2026-05-31 — Session 6
**MDD Version:** v1.1.0

## Project
Automated Content Continuity Pipeline.
Source of truth: `ACCP_Master_Design_Document.md`.
Do not deviate from its schemas, API contracts, or service boundaries.

## Agent Rules (Non-Negotiable)
- Always read the MDD before writing any service or model code.
- SQLAlchemy 2.x async style only. All DB calls use `await`.
- Pydantic v2 syntax only (`model_config`, not `class Config`).
- Never hardcode API keys. Always read from `settings` (app/core/config.py).
- LLM provider is Gemini (google-generativeai). No anthropic or openai imports.
- Embedding dimensions are 768 (text-embedding-004). Do not set a different dim in ChromaDB.
- All API endpoints are versioned under /api/v1/.
- New migrations via `alembic revision --autogenerate` — never edit DB schema by hand.

## Build Checklist
- [x] Project scaffolded (all files/dirs from MDD Section 2.3)
- [x] app/core/config.py — Pydantic Settings with GOOGLE_API_KEY
- [x] app/db/models/ — all 4 model files (users, projects, documents, document_versions,
      continuity_rules, analysis_reports)
- [x] alembic/env.py configured for async
- [ ] Initial Alembic migration generated and applied
- [ ] app/main.py — FastAPI app factory with router included
- [x] app/api/v1/endpoints/auth.py — register + token endpoints
- [x] app/api/v1/endpoints/projects.py
- [x] app/api/v1/endpoints/documents.py — POST /upload live (202 PENDING); history + text stubs remain
- [x] app/api/v1/endpoints/analysis.py — POST /analyze (202 PENDING + BG task) + GET /analyze/{report_id}
- [x] app/services/storage_service.py — save() + read() implemented
- [x] app/services/text_extraction_service.py — extract() + _extract_pdf/docx/normalize implemented
- [x] app/services/vectorization_service.py — Gemini embeddings + ChromaDB upsert/query implemented
- [x] app/services/document_ingestion_service.py — ingest_document() implemented; Celery enqueue wired
- [x] app/services/continuity_analysis_service.py — Gemini LLM
- [x] app/tasks/celery_app.py — process_document_version task implemented (asyncio.run + full MDD pipeline)
- [x] tests/conftest.py — fixed: sync schema fixture (asyncio.run), NullPool, fresh session per request
- [x] tests/api/v1/test_auth.py — register + token (happy/sad paths, JWT claim validation)
- [x] tests/api/v1/test_projects.py — creation, owner assignment, multi-user isolation
- [x] tests/api/v1/test_documents.py — 401, 202 PENDING, 404, 415, 422, 409 duplicate
- [x] pytest.ini — asyncio_mode=auto, testpaths=tests
- [x] tests/services/test_continuity_analysis.py — 23 tests, all green (no Docker required)
- [x] tests/api/v1/test_analysis.py — 10 tests: 401 guards, 202 trigger, 404 ownership, BG dispatch, schema validation
- [x] Smoke test passing (Section 7.11)
- [x] Full upload → vectorize → analyze flow working end-to-end (status COMPLETE, 2026-05-31)

## Active Task
Currently working on: **MVP complete end-to-end. Next: Initial Alembic migration + app/main.py checklist gaps; continuity_rules CRUD endpoints (MDD 4.4) to populate corpus for non-empty analysis.**

## Decisions Log
- 2025-05-30: Replaced anthropic+openai with google-generativeai (free tier).
  LLM: gemini-2.0-flash. Embeddings: text-embedding-004 (768-dim).
  Single GOOGLE_API_KEY covers both. _invoke_llm() uses system_instruction param.
  _embed_texts() loops per-text (Gemini has no batch embedding endpoint).
- 2026-05-31: LLM model made configurable via settings.GEMINI_LLM_MODEL
  (config.py + continuity_analysis_service.py + compose passthrough). MDD default
  gemini-2.0-flash reports `429 limit: 0` (no free-tier generate_content quota) on
  the current key; gemini-1.5-flash is retired (404). Verified working: gemini-2.5-flash-lite.
  Set in .env as GEMINI_LLM_MODEL=gemini-2.5-flash-lite. Embeddings (text-embedding-004)
  unaffected — they have free quota and ingestion succeeds independently.

## Known Issues
- Test DB must be created before first run:
  `docker compose exec postgres psql -U accp -d accp_db -c "CREATE DATABASE accp_test;"`
- Smoke test timing: it waits only 3s for ingestion. Right after `docker compose up`
  the worker cold-starts (~5s Celery mingle), so the first /analyze can 409 with
  "ingestion status: PENDING". Re-run once the worker is warm, or raise the sleep.