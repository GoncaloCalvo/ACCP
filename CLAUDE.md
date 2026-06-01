# CLAUDE.md — ACCP Session State File
**Last Updated:** 2026-06-01 — Session 11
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
- Embedding model is gemini-embedding-001 (3072-dim). text-embedding-004 is retired. Do not set an explicit dim in ChromaDB — let it auto-detect from the first upsert.
- All API endpoints are versioned under /api/v1/.
- New migrations via `alembic revision --autogenerate` — never edit DB schema by hand.

## Build Checklist
- [x] Project scaffolded (all files/dirs from MDD Section 2.3)
- [x] app/core/config.py — Pydantic Settings with GOOGLE_API_KEY
- [x] app/db/models/ — all 4 model files (users, projects, documents, document_versions,
      continuity_rules, analysis_reports)
- [x] alembic/env.py configured for async
- [x] Initial Alembic migration generated and applied (head: 1bbaa39b5323)
- [x] app/main.py — FastAPI app factory with router + CORSMiddleware (dev origins: 3000/5173/8000)
- [x] app/api/v1/endpoints/auth.py — register + token endpoints
- [x] app/api/v1/endpoints/projects.py
- [x] app/api/v1/endpoints/documents.py — POST /upload live (202 PENDING); history + text stubs remain
- [x] app/api/v1/endpoints/analysis.py — POST /analyze (202 PENDING + BG task) + GET /analyze/{report_id}
- [x] app/api/v1/endpoints/rules.py — full CRUD (POST/GET list/GET one/PUT/DELETE) under
      /projects/{project_id}/rules; project-ownership tenant guards (404); VectorizationService
      .index_continuity_rule hook on POST + PUT (via asyncio.to_thread). Stubs removed from projects.py.
- [x] app/schemas/rule.py — RuleCreate / RuleUpdate / RuleResponse / RuleListResponse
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
- [x] tests/api/v1/test_rules.py — 23 tests: auth guards, create+409 dup+422 bad type, list filters,
      cross-user/cross-project 404 isolation, vector-hook dispatch assertions, PUT re-index, DELETE
- [x] Smoke test passing (Section 7.11)
- [x] Full upload → vectorize → analyze flow working end-to-end (status COMPLETE, 2026-05-31)

## Frontend Commands
- **Dev server:** `cd frontend && npm run dev`  (Vite HMR on http://localhost:5173)
- **Production build:** `cd frontend && npm run build`
- **Type check:** `cd frontend && npx tsc -b --noEmit`

## Frontend Build Checklist
- [x] `frontend/` — Vite 8 + React 19 + TypeScript 6 scaffold
- [x] Core deps: axios@1, react-router-dom@7, tailwindcss@3, postcss, autoprefixer
- [x] `frontend/tailwind.config.js` — content scanning for ./index.html + ./src/**
- [x] `frontend/src/index.css` — @tailwind directives; body @apply bg-slate-950
- [x] `frontend/vite.config.ts` — path aliases (@, @components, @contexts→src/context, @hooks, @services, @utils) + /api proxy to localhost:8000
- [x] `frontend/tsconfig.app.json` — strict, noUncheckedIndexedAccess, paths aligned to vite aliases
- [x] `frontend/src/types/auth.ts` — AuthTokenPayload, AuthState interfaces
- [x] `frontend/src/api/client.ts` — axiosInstance (baseURL: localhost:8000/api/v1); request interceptor (Bearer); response interceptor (401 redirect, 404 guard, error normalisation)
- [x] `frontend/src/context/AuthContext.tsx` — AuthProvider (localStorage persistence, JWT decode, expiry watchdog); useAuth hook
- [x] `frontend/src/types/api.ts` — ProjectListItem, ProjectDetail, Project, DocumentUploadResponse,
      Rule, RuleCreatePayload, RuleUpdatePayload, ConflictCard, ReportPayload,
      AnalysisSubmitResponse, Report, AnalysisRequest — all typed against actual backend schemas
- [x] `frontend/src/services/` — authService, projectService, ruleService, documentService,
      reportService, axiosInstance (re-export), index barrel; all aligned to real backend routes
      (/documents/upload, /analyze, paginated /projects)
- [x] `frontend/src/context/ProjectContext.tsx` — ProjectProvider with loadProject (fetch from API),
      setActiveProject(id, name) convenience setter, clearActiveProject; useProject hook
- [x] `frontend/src/router.tsx` — createBrowserRouter: /auth, protected group (/dashboard,
      /projects/:project_id, /projects/:project_id/reports/:report_id), / + * redirects to
      /dashboard; all pages React.lazy + Suspense; ProtectedRoute as layout element
- [x] `frontend/src/main.tsx` — AuthProvider > ProjectProvider > RouterProvider entry; StrictMode
- [x] `frontend/src/pages/AuthPage.tsx` — mode-toggled login/register card; tabs, labeled inputs,
      error alert, disabled-during-loading submit; calls authService.register then login; navigate /dashboard
- [x] `frontend/src/pages/DashboardPage.tsx` — sticky NavBar (email + logout); project grid
      (ProjectGridSkeleton → EmptyState → grid + AddProjectCard); CreateProjectModal overlay
      (name required, description optional, Escape/backdrop close, error feedback); setActiveProject
      + navigate on card click and after creation; tsc clean
- [x] `frontend/src/pages/WorkspacePage.tsx` — stub
- [x] `frontend/src/pages/ReportPage.tsx` — stub
- [x] `frontend/src/components/ProtectedRoute.tsx` — reads isLoggedIn from useAuth(); Outlet or
      Navigate to /auth
- [x] `frontend/src/hooks/useReportPoller.ts` — 2-second setInterval polling; auto-stops on
      COMPLETE/FAILED or unmount; exposes { report, status, error, loading }
- [x] `frontend/src/components/workspace/RulesPanel.tsx` — rules list, inline add form (key/type/text), delete with confirm popover; MECHANIC/CHARACTER/LORE types; refreshes on POST
- [x] `frontend/src/components/workspace/ManuscriptsPanel.tsx` — native HTML5 drag-and-drop zone; progress bar upload; local doc list; "Analyze Continuity →" enqueues via reportService.enqueue → navigates to report
- [x] `frontend/src/pages/WorkspacePage.tsx` — split-pane layout; breadcrumb nav bar; loads project via ProjectContext; skeleton loading state; tsc clean
- [x] `frontend/src/pages/ReportPage.tsx` — wired to useReportPoller(report_id); PENDING spinner; FAILED error state; COMPLETE ConflictBoard; severity badges (CRITICAL/HIGH/MEDIUM/LOW); offending passage blockquote; explanation + suggested fix; tsc clean

## Active Task
**Phase 2 — Frontend (Session 11).** All core pages implemented and tsc clean.
Next: smoke-test the full upload → analyze → report flow end-to-end in the browser; then extract
shared layout primitives (TopNav, RootLayout, PageSkeleton) into src/components/layout/ if needed.

## Decisions Log
- 2025-05-30: Replaced anthropic+openai with google-generativeai (free tier).
  LLM: gemini-2.0-flash. Embeddings: text-embedding-004 (768-dim).
  Single GOOGLE_API_KEY covers both. _invoke_llm() uses system_instruction param.
  _embed_texts() loops per-text (Gemini has no batch embedding endpoint).
- 2026-05-31: LLM model made configurable via settings.GEMINI_LLM_MODEL
  (config.py + continuity_analysis_service.py + compose passthrough). MDD default
  gemini-2.0-flash reports `429 limit: 0` (no free-tier generate_content quota) on
  the current key; gemini-1.5-flash is retired (404). Verified working: gemini-2.5-flash-lite.
  Set in .env as GEMINI_LLM_MODEL=gemini-2.5-flash-lite.
- 2026-05-31 (S8): text-embedding-004 retired by Google — no longer present on either
  v1 or v1beta endpoints. Switched to gemini-embedding-001 (3072-dim) via v1 REST calls
  using httpx (replacing genai.embed_content which was locked to v1beta).
  docker-compose.yml chromadb image pinned from :latest (1.4.4) to :0.5.3 to match the
  chromadb==0.5.3 Python client — :latest caused ValueError on HttpClient init.
  ChromaDB volume reset on image change; new collections auto-detect 3072-dim from first upsert.
  run_smoke_test.py hardened with _ok() helper so non-JSON 5xx responses don't crash the script.

- 2026-05-31 (S7): Continuity-rules router lives in its own file
  (app/api/v1/endpoints/rules.py, prefix /projects/{project_id}/rules), not inside projects.py.
  POST/PUT synchronously fire VectorizationService.index_continuity_rule via asyncio.to_thread
  so the blocking Gemini-embed + ChromaDB upsert never stalls the event loop; chroma_chunk_id is
  persisted on the same commit. Tenant isolation = two gates: _assert_project_owned (project.owner_id
  == caller) then a project_id predicate on the rule lookup — both yield 404 (non-enumerable, never
  403) so foreign UUIDs and foreign tenants are indistinguishable from missing. PUT is partial
  (model_dump(exclude_unset)) and always re-indexes.

- 2026-05-31 (S9): Backend MVP housekeeping complete. Alembic migration 1bbaa39b5323 confirmed at
  head (was already applied from prior session). CORSMiddleware added to app/main.py with dev
  origins localhost:3000/5173/8000; allow_credentials=True, allow_methods/headers=["*"].
  Both checklist gaps (migration + main.py) closed.

## Known Issues
- Test DB must be created before first run:
  `docker compose exec postgres psql -U accp -d accp_db -c "CREATE DATABASE accp_test;"`
- Smoke test timing: it waits only 3s for ingestion. Right after `docker compose up`
  the worker cold-starts (~5s Celery mingle), so the first /analyze can 409 with
  "ingestion status: PENDING". Re-run once the worker is warm, or raise the sleep.