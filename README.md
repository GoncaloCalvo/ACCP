# Automated Content Continuity Pipeline (ACCP)

[![CI](https://github.com/GoncaloCalvo/ACCP/actions/workflows/ci.yml/badge.svg)](https://github.com/GoncaloCalvo/ACCP/actions/workflows/ci.yml)

> Async FastAPI pipeline that detects continuity drift in versioned documents using vector search + LLM analysis (Gemini, ChromaDB, Celery).

A backend pipeline that detects continuity drift in versioned design documents using semantic vector search and LLM-powered conflict analysis, with a React app that hands the draft back marked up like a copy editor would. Built to demonstrate async pipeline architecture, vector retrieval, and LLM orchestration that does not trust the model's output: every reply is schema-constrained, validated, and checked against the draft it claims to quote.

![Demo: open a project, upload a chapter, wait for it to be processed, run the analysis, and scroll the marked-up report with its margin notes](docs/screenshots/demo.gif)

<sub>Recorded against the live stack and Gemini. The ~20 s analysis wait is shortened.</sub>

---

## The Problem

Long-form creative and enterprise projects — RPG world-bibles, multi-author knowledge bases, game design documents — accumulate **continuity drift** silently: contradictions, retconned rules, and orphaned references that no individual reviewer can catch at scale.

ACCP solves this by combining three capabilities:

- **Deterministic version control** for unstructured documents (PDF, DOCX, Markdown)
- **Semantic memory** via 3072-dimensional embeddings stored in ChromaDB, enabling similarity-based rule retrieval across the full rule corpus
- **LLM-powered analysis** that compares new drafts against canonical project rules and returns structured JSON reports identifying conflicts, warnings, and suggestions — categorized by severity and conflict type

A document author uploads a new draft. The pipeline ingests it, extracts text, generates embeddings, and — on demand — runs the draft against the project's continuity rules through a Gemini chat model (configurable via `GEMINI_LLM_MODEL`; `.env.example` sets `gemini-2.5-flash-lite`), returning a structured report with passage-level citations and suggested fixes.

---

## The App

The frontend treats a report the way a copy editor treats a manuscript. The analysed chapter is shown as a page; every conflict is underlined **in place** with a numbered mark, and its note sits in the margin: the rule it breaks, why, and a suggested fix in blue pencil. Severity is drawn as the underline's *style* (double = critical, solid = high, dashed = medium, dotted = low), so it never relies on colour alone. A quote the model cites that can't be found word for word in the draft is listed separately as "Not found in this draft" rather than pinned to the wrong sentence. The matcher mirrors the backend's grounding check, so the two always agree.

![A continuity report: the chapter laid out as a page, two passages underlined in red with numbered marks, and margin notes giving the broken rule, the explanation and a suggested fix](docs/screenshots/report-marks.png)

| | |
|---|---|
| ![Report header: chapter title, editor's note summary, and a tally of marks by severity](docs/screenshots/report-header.png) | ![Project workspace: manuscripts and reports on the left, the rulebook on the right](docs/screenshots/workspace.png) |
| **Report**: the model's summary as an editor's note, with marks counted by severity | **Workspace**: upload chapters, run analyses, keep the rulebook |
| ![Dashboard: one row per project with its latest analysis status](docs/screenshots/dashboard.png) | ![Sign-in page with a marked-up example sentence](docs/screenshots/login.png) |
| **Dashboard**: each project's latest analysis at a glance | **Sign in** |

---

## Evaluation

Does it actually catch continuity errors without flagging correct prose? [`evals/`](evals/) holds
10 short drafts annotated with 11 planted contradictions and 13 "traps" (passages that touch a rule
without breaking it), and a runner that pushes them through the real pipeline and scores the reports.

Baseline with `gemini-2.5-flash-lite`: **59% recall, 31% precision, 95% of quotes verbatim**.
Explicit contradictions are caught every time; ones that need inference (a character who can't read
reading a letter aloud) mostly are not, and the model over-flags the traps. That is why every
conflict is a margin note for a person to accept or dismiss, never an automatic edit. Details and
every false positive: [evals/README.md](evals/README.md).

---

## Tech Stack

| Layer | Technology | Version |
|---|---|---|
| Runtime | Python | 3.12+ |
| Web Framework | FastAPI | 0.111+ |
| ASGI Server | Uvicorn | 0.30 |
| Task Queue | Celery + Redis broker | 5.4 / Redis 7 |
| Primary Database | PostgreSQL | 16+ |
| ORM | SQLAlchemy (async) | 2.x |
| DB Migrations | Alembic | 1.13+ |
| Vector Database | ChromaDB | 0.5+ |
| LLM + Embeddings | google-genai — configurable Gemini chat model (`gemini-2.5-flash-lite` in `.env.example`, schema-constrained JSON output) + `gemini-embedding-001` | 2.19.0 |
| Text Extraction | pdfminer.six, python-docx | — |
| Auth | python-jose (JWT) + passlib (bcrypt) | — |
| Config | Pydantic BaseSettings | v2 |
| Testing | pytest + pytest-asyncio + httpx, GitHub Actions CI | — |
| Containerization | Docker + Docker Compose | — |
| Frontend | React + TypeScript + Vite + Tailwind CSS | 19 / 6 / 8 / 3 |

Embedding vectors are 3072-dimensional (`gemini-embedding-001`, called via the v1 REST `embedContent` endpoint). ChromaDB infers this automatically from the first upsert — no manual dimension configuration required.

---

## Architecture

The core design principle is a strict separation between the synchronous HTTP layer and the asynchronous processing layer. The FastAPI gateway never blocks on expensive work: text extraction, embedding generation, ChromaDB indexing **and LLM analysis** all run in Celery workers, dispatched through Redis. PostgreSQL is the single source of truth for job state. The API writes a `PENDING` row, the worker advances its `status`, and the client polls that row.

```
┌──────────────────────────────────────────────────────────────────────────┐
│                          HTTP REQUEST PATH                               │
│                                                                          │
│  CLIENT (React SPA)                                                      │
│    │  HTTP multipart / JSON          ▲  polls status every 2 s           │
│    ▼                                 │                                   │
│  ┌─────────────────────────┐         │                                   │
│  │    FastAPI Gateway       │  JWT auth · validation · tenant checks     │
│  └────────────┬────────────┘  (non-owned resources → 404, never 403)     │
│               │                                                          │
│               │  1. INSERT row with status = PENDING                     │
│               │  2. COMMIT   (row must be visible before the worker runs)│
│               │  3. Enqueue  task.delay(...)  →  return 202 + id         │
│               ▼                                                          │
│  ┌─────────────────────────┐                                             │
│  │      PostgreSQL 16       │  Users · Projects · Documents              │
│  │   (source of truth for   │  DocumentVersions · ContinuityRules        │
│  │    every job's status)   │  AnalysisReports                           │
│  └─────────────────────────┘                                             │
└──────────────────────────────────────────────────────────────────────────┘
                 │
                 │  Redis task queue
                 ▼
┌──────────────────────────────────────────────────────────────────────────┐
│                        ASYNC WORKER LAYER (Celery)                       │
│                                                                          │
│  ┌──────────────────────────────────────────────────────────────────┐    │
│  │  tasks.process_document_version                                  │    │
│  │                                                                  │    │
│  │  PENDING → EXTRACTING   read file, PDF / DOCX / MD → plaintext   │    │
│  │          → VECTORIZING  extracted_text committed first, then     │    │
│  │                         512-token chunks → 3072-dim embeddings   │    │
│  │                         → ChromaDB collection doc_{version_id}   │    │
│  │          → READY        version becomes the document's current   │    │
│  │  any error → FAILED     (error_message stored)                   │    │
│  └──────────────────────────────────────────────────────────────────┘    │
│                                                                          │
│  ┌──────────────────────────────────────────────────────────────────┐    │
│  │  tasks.run_continuity_analysis      (retries: 429 / 5xx only)    │    │
│  │                                                                  │    │
│  │  PENDING → RUNNING (committed, so the poller can observe it)     │    │
│  │   1. Draft text from PostgreSQL                                  │    │
│  │   2. ChromaDB: top-K similar rules  (candidates only)            │    │
│  │   3. Re-load from PostgreSQL: is_active + same project           │    │
│  │      + top-10 priority rules (FULL mode), dedupe, cap at 20      │    │
│  │   4. Gemini, schema-constrained JSON (response_schema)           │    │
│  │   5. Validate reply with the same Pydantic model                 │    │
│  │   6. Grounding: does each quoted passage exist in the draft?     │    │
│  │      → passage_verified true / false on every conflict           │    │
│  │  → COMPLETE    report_payload + model + tokens + latency         │    │
│  │  → PENDING     transient error, retry scheduled (30 s, 60 s)     │    │
│  │  → FAILED      permanent error, or retries exhausted             │    │
│  └──────────────────────────────────────────────────────────────────┘    │
│                                                                          │
│      ┌─────────────────────────┐     ┌─────────────────────────┐         │
│      │        ChromaDB         │     │       Gemini API        │         │
│      │  doc_{version_id}       │     │  gemini-embedding-001   │         │
│      │  rules_{project_id}     │     │  + chat model (LLM)     │         │
│      └─────────────────────────┘     └─────────────────────────┘         │
└──────────────────────────────────────────────────────────────────────────┘
```

Both user-facing flows use the same **async request–reply** pattern: `202 Accepted` with an id, then poll until a terminal status.

**Upload flow.** `POST /documents/upload` validates the file type, checks that the caller owns the project (and, for a new version, that the document belongs to it), rejects duplicate content (SHA-256, `409`), stores the file under a version-scoped path, inserts the version as `PENDING`, commits, enqueues `process_document_version`, and returns `202` with `version_id`. The Manuscripts panel re-fetches `GET /projects/{id}/documents` every 2 s **while any version is still in flight** (`PENDING` / `EXTRACTING` / `VECTORIZING`), and stops once every row is `READY` or `FAILED`. "Analyze Continuity" unlocks at `READY`.

**Analysis flow.** `POST /analyze` verifies, in one JOIN, that the version belongs to the document, the project and the caller, and returns `409` if the draft has no extracted text yet. It then inserts the report as `PENDING`, commits, enqueues `run_continuity_analysis`, and returns `202` with `report_id`. The report page polls `GET /analyze/{report_id}` every 2 s and stops on `COMPLETE` or `FAILED`. `FAILED` is only written when no retry follows, because it is terminal for the poller.

---

## Directory Structure

```
accp/
├── alembic/versions/                   # Migrations (generated with --autogenerate)
│
├── app/
│   ├── api/v1/
│   │   ├── endpoints/
│   │   │   ├── auth.py                 # POST /auth/register, /auth/token
│   │   │   ├── projects.py             # Projects + their document and report lists
│   │   │   ├── rules.py                # Continuity-rule CRUD under /projects/{id}/rules
│   │   │   ├── documents.py            # Upload, metadata, history, text, delete
│   │   │   └── analysis.py             # Trigger analysis, poll reports
│   │   └── router.py                   # Mounts every router under /api/v1
│   │
│   ├── core/
│   │   ├── config.py                   # Pydantic Settings: every env var, typed
│   │   ├── security.py                 # JWT + bcrypt
│   │   └── dependencies.py             # get_current_user
│   │
│   ├── db/
│   │   ├── base.py                     # Imports every model so Alembic sees them
│   │   ├── session.py                  # Async engine + session factory
│   │   └── models/
│   │       ├── project.py              # User, Project
│   │       ├── document.py             # Document
│   │       ├── document_version.py     # DocumentVersion (ingestion state machine)
│   │       └── continuity_rule.py      # ContinuityRule, AnalysisReport
│   │
│   ├── schemas/                        # Pydantic v2 request/response models
│   │   ├── user.py · project.py · document.py · rule.py · analysis.py
│   │   └── report_payload.py           # The LLM output schema: constrains generation
│   │                                   #   AND validates the reply (defined once)
│   │
│   ├── services/
│   │   ├── storage_service.py          # Local filesystem, version-scoped paths
│   │   ├── text_extraction_service.py  # PDF · DOCX · Markdown → plaintext
│   │   ├── vectorization_service.py    # Gemini embeddings → ChromaDB
│   │   ├── document_ingestion_service.py   # Upload validation + tenant gates
│   │   └── continuity_analysis_service.py  # Retrieval, Gemini call, grounding check
│   │
│   ├── tasks/celery_app.py             # Celery app + both pipeline tasks
│   └── main.py                         # FastAPI app factory, CORS, /health
│
├── frontend/                           # React SPA (see frontend/README.md)
├── evals/                              # Annotated drafts, scorer, runner, results
├── tests/
│   ├── api/v1/                         # Endpoint tests against a real Postgres
│   ├── evals/                          # Eval annotations + scorer, no model calls
│   ├── fixtures/passage_matching.json  # Quote-matching cases shared with the frontend
│   └── services/                       # Service + task tests, external APIs mocked
├── docs/screenshots/
├── ACCP_Master_Design_Document.md      # API contracts, schemas, versioned changelog
├── ACCP_Frontend_Design_Document.md
├── .github/workflows/ci.yml
├── docker-compose.yml
├── Dockerfile
└── requirements.txt
```

---

## Installation

### Prerequisites

```bash
docker --version        # 20+
docker compose version  # v2 (not legacy docker-compose)
```

Everything runs in containers. A local Python or Node install is only needed to run the
tests or the dev server outside Docker.

### 1. Clone

```bash
git clone https://github.com/GoncaloCalvo/ACCP.git accp
cd accp
```

### 2. Configure environment

```bash
cp .env.example .env
```

Open `.env` and set the two required values:

```bash
# Generate a secure secret key:
python -c "import secrets; print(secrets.token_hex(32))"
# Paste output into APP_SECRET_KEY

# Get a free Gemini API key at https://aistudio.google.com -> "Get API Key"
# Paste into GOOGLE_API_KEY
```

All other values in `.env.example` match the Docker Compose service defaults and work without modification in development.

### 3. Start everything

```bash
docker compose up -d --build
```

One command brings up the whole stack:

| Service | What it is | URL |
|---|---|---|
| `frontend` | React SPA (Vite dev server, hot reload) | http://localhost:3000 |
| `api` | FastAPI | http://localhost:8000 |
| `worker` | Celery worker (ingestion + analysis) | — |
| `migrate` | Runs `alembic upgrade head`, then exits | — |
| `postgres`, `redis`, `chromadb` | Infrastructure | 5432, 6379, 8001 |

Startup is ordered by healthchecks: migrations finish before the API starts, and the frontend
waits for a healthy API. The first run takes a few minutes (image builds + `npm install`).
Check status with `docker compose ps`; follow logs with `docker compose logs -f api worker`.

Source is mounted into the containers, so edits apply without rebuilding:
- **Frontend:** hot-reloads.
- **API:** `docker compose restart api`.
- **Worker:** `docker compose restart worker` (Celery has no hot reload).
- **`requirements.txt` changed:** `docker compose up -d --build`.

---

## Quick Start

Open http://localhost:3000, create an account, add a few rules to a project, upload a chapter,
and run **Analyze Continuity**.

The interactive API docs are available at `http://localhost:8000/docs`.

### Smoke test

```bash
# 1. Register a user
curl -s -X POST http://localhost:8000/api/v1/auth/register \
  -H "Content-Type: application/json" \
  -d '{"email":"dev@accp.local","password":"Test1234!","display_name":"Dev"}'

# 2. Obtain a JWT
curl -s -X POST http://localhost:8000/api/v1/auth/token \
  -H "Content-Type: application/x-www-form-urlencoded" \
  -d "grant_type=password&username=dev@accp.local&password=Test1234!"

# 3. Create a project (substitute TOKEN from step 2)
curl -s -X POST http://localhost:8000/api/v1/projects \
  -H "Authorization: Bearer TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"name":"Valdris Chronicles","description":"Main continuity project"}'
```

All three returning valid JSON confirms the full stack is operational.

---

## API Reference

All endpoints are versioned under `/api/v1`. Full interactive documentation is served by FastAPI at `/docs` (Swagger UI) and `/redoc`.

| Method | Path | Description |
|---|---|---|
| `POST` | `/auth/register` | Create account |
| `POST` | `/auth/token` | Issue JWT |
| `POST` | `/projects` | Create project |
| `GET` | `/projects` | List user's projects (paginated) |
| `GET` | `/projects/{id}` | Project detail with rule and document counts |
| `GET` | `/projects/{id}/documents` | List project's documents with their latest version |
| `POST` | `/projects/{id}/rules` | Add a continuity rule |
| `GET` | `/projects/{id}/rules` | List rules — filterable by type and active state |
| `PUT` / `PATCH` | `/projects/{id}/rules/{rule_id}` | Update rule (partial; priority, active state, text, type) |
| `POST` | `/documents/upload` | Upload new document or new version of existing |
| `GET` | `/documents/{id}` | Document metadata and current version |
| `GET` | `/documents/{id}/history` | All versions with processing status |
| `GET` | `/documents/{id}/versions/{vid}/text` | Extracted plaintext for a version |
| `DELETE` | `/documents/{id}` | Delete document, all versions, embeddings, and reports |
| `POST` | `/analyze` | Trigger continuity analysis against a document version |
| `GET` | `/analyze/{report_id}` | Poll analysis status and retrieve completed report |
| `GET` | `/projects/{id}/reports` | List all analysis reports for a project |

---

## Running Tests

CI runs the backend suite against a real Postgres, plus lint, type-check and a production
build of the frontend, on every push ([workflow](.github/workflows/ci.yml)). No test calls
Gemini, Redis or ChromaDB: those are mocked at their import sites.

Locally, the endpoint tests need a Postgres database named `accp_test`. Create it once, then
run the suite inside the `api` container. Override `DATABASE_URL`, because the container's own
value points at the dev database:

```bash
docker compose exec postgres psql -U accp -d accp_db -c "CREATE DATABASE accp_test;"
docker compose exec -e DATABASE_URL=postgresql+asyncpg://accp:password@postgres:5432/accp_test api pytest
```

Frontend checks:

```bash
cd frontend && npm run lint && npx tsc -b --noEmit && npm test && npm run build
```

---

## Environment Variables

| Variable | Description | Default |
|---|---|---|
| `APP_SECRET_KEY` | HMAC secret for JWT signing | *(required)* |
| `APP_ENVIRONMENT` | `development` or `production` | `development` |
| `DATABASE_URL` | asyncpg connection string | *(required)* |
| `REDIS_URL` | Celery broker URL | *(required)* |
| `CHROMA_HOST` | ChromaDB host | `localhost` |
| `CHROMA_PORT` | ChromaDB HTTP port | `8001` |
| `UPLOAD_BASE_DIR` | Root directory for raw file storage | `./uploads` |
| `GOOGLE_API_KEY` | Gemini API key — covers both LLM and embeddings | *(required)* |
| `GEMINI_LLM_MODEL` | Gemini chat model for analysis. Use one your key has quota for; `.env.example` sets `gemini-2.5-flash-lite` | `gemini-2.0-flash` |
| `JWT_ACCESS_TOKEN_EXPIRE_MINUTES` | Token lifetime in minutes | `60` |
| `CORS_ORIGINS` | Comma-separated allowed origins | `http://localhost:3000,http://localhost:5173,http://localhost:8000` |

---

## License

Released under the [MIT License](LICENSE) — © 2026 Gonçalo Calvo.
