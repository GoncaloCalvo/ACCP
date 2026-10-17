# Automated Content Continuity Pipeline (ACCP)

> Async FastAPI pipeline that detects continuity drift in versioned documents using vector search + LLM analysis (Gemini, ChromaDB, Celery).

A production-grade backend pipeline that detects continuity drift in versioned design documents using semantic vector search and LLM-powered conflict analysis. Built to demonstrate async pipeline architecture, vector retrieval, and LLM orchestration at scale.

---

## The Problem

Long-form creative and enterprise projects — RPG world-bibles, multi-author knowledge bases, game design documents — accumulate **continuity drift** silently: contradictions, retconned rules, and orphaned references that no individual reviewer can catch at scale.

ACCP solves this by combining three capabilities:

- **Deterministic version control** for unstructured documents (PDF, DOCX, Markdown)
- **Semantic memory** via 3072-dimensional embeddings stored in ChromaDB, enabling similarity-based rule retrieval across the full rule corpus
- **LLM-powered analysis** that compares new drafts against canonical project rules and returns structured JSON reports identifying conflicts, warnings, and suggestions — categorized by severity and conflict type

A document author uploads a new draft. The pipeline ingests it, extracts text, generates embeddings, and — on demand — runs the draft against the project's continuity rules through a Gemini chat model (configurable via `GEMINI_LLM_MODEL`; default `gemini-2.5-flash-lite`), returning a structured report with passage-level citations and suggested fixes.

---

## Tech Stack

| Layer | Technology | Version |
|---|---|---|
| Runtime | Python | 3.12+ |
| Web Framework | FastAPI | 0.111+ |
| ASGI Server | Uvicorn + Gunicorn | 0.30 / 22.0 |
| Task Queue | Celery + Redis broker | 5.4 / Redis 7 |
| Primary Database | PostgreSQL | 16+ |
| ORM | SQLAlchemy (async) | 2.x |
| DB Migrations | Alembic | 1.13+ |
| Vector Database | ChromaDB | 0.5+ |
| LLM + Embeddings | google-genai — configurable Gemini chat model (default `gemini-2.5-flash-lite`, schema-constrained JSON output) + `gemini-embedding-001` | 2.19.0 |
| Text Extraction | pdfminer.six, python-docx | — |
| Auth | python-jose (JWT) + passlib (bcrypt) | — |
| Config | Pydantic BaseSettings | v2 |
| Testing | pytest + pytest-asyncio + httpx | — |
| Containerization | Docker + Docker Compose | — |

Embedding vectors are 3072-dimensional (`gemini-embedding-001`, called via the v1 REST `embedContent` endpoint). ChromaDB infers this automatically from the first upsert — no manual dimension configuration required.

---

## Architecture

The core design principle is a strict separation between the synchronous HTTP layer and the asynchronous processing layer. The FastAPI gateway never blocks on expensive work — text extraction, embedding generation, and ChromaDB indexing are all offloaded to Celery workers via Redis.

```
┌──────────────────────────────────────────────────────────────────────────┐
│                          HTTP REQUEST PATH                               │
│                                                                          │
│  CLIENT                                                                  │
│    │  HTTP Multipart / JSON                                              │
│    ▼                                                                     │
│  ┌─────────────────────────┐                                             │
│  │    FastAPI Gateway       │  JWT auth · request validation · routing   │
│  └────────────┬────────────┘                                             │
│               │                                                          │
│               │  Immediate: persist file + DB row, return 202            │
│               │  Enqueue:   process_document_version.delay(version_id)   │
│               ▼                                                          │
│  ┌─────────────────────────┐                                             │
│  │      PostgreSQL 16       │  Users · Projects · Documents              │
│  │                          │  DocumentVersions · AnalysisReports        │
│  └─────────────────────────┘                                             │
└──────────────────────────────────────────────────────────────────────────┘
                 │
                 │  Redis task queue
                 ▼
┌──────────────────────────────────────────────────────────────────────────┐
│                        ASYNC WORKER LAYER                                │
│                                                                          │
│  ┌──────────────────────────────────────────────────────────────────┐    │
│  │  Celery Worker — process_document_version                        │    │
│  │                                                                  │    │
│  │  1. TextExtractionService    PDF / DOCX / MD → plaintext         │    │
│  │  2. VectorizationService     text → 3072-dim embeddings          │    │
│  │  3. ChromaDB upsert          chunk embeddings indexed by version │    │
│  │  4. PostgreSQL update        status: PENDING → READY             │    │
│  └──────────────────────────────────────────────────────────────────┘    │
│                                                                          │
│  ┌──────────────────────────────────────────────────────────────────┐    │
│  │  Celery Worker — on-demand analysis                              │    │
│  │                                                                  │    │
│  │  1. Fetch draft text from PostgreSQL                             │    │
│  │  2. Query ChromaDB: top-K semantically similar rules             │    │
│  │  3. Augment with top-priority rules from PostgreSQL              │    │
│  │  4. Build structured prompt → POST to Gemini LLM                 │    │
│  │  5. Parse JSON response → persist AnalysisReport                 │    │
│  └──────────────────────────────────────────────────────────────────┘    │
│                                                                          │
│      ┌─────────────────────────┐     ┌─────────────────────────┐        │
│      │        ChromaDB          │     │       Gemini API          │        │
│      │  Embeddings · Search     │     │  LLM + Embeddings         │        │
│      └─────────────────────────┘     └─────────────────────────┘        │
└──────────────────────────────────────────────────────────────────────────┘
```

**Upload flow (non-blocking):** `POST /documents/upload` → validate → persist file + DB row → enqueue Celery task → return `202 Accepted` with `version_id`. The client polls the version status endpoint independently.

**Analysis flow (on-demand):** `POST /analyze` → create report row → run analysis in Celery → client polls `GET /analyze/{report_id}` until `status: COMPLETE`.

---

## Directory Structure

```
accp/
├── alembic/                            # Alembic migration environment
│   └── versions/                       # Auto-generated migration scripts
│
├── app/
│   ├── api/
│   │   └── v1/
│   │       ├── endpoints/
│   │       │   ├── auth.py             # POST /auth/register, /auth/token
│   │       │   ├── projects.py         # CRUD for projects and continuity rules
│   │       │   ├── documents.py        # Upload, history, extracted text
│   │       │   └── analysis.py         # Trigger analysis, fetch reports
│   │       └── router.py               # Mounts all endpoint routers under /api/v1
│   │
│   ├── core/
│   │   ├── config.py                   # Pydantic BaseSettings — all env vars typed here
│   │   ├── security.py                 # JWT creation and verification
│   │   └── dependencies.py             # FastAPI Depends() — get_db, get_current_user
│   │
│   ├── db/
│   │   ├── base.py                     # SQLAlchemy declarative Base
│   │   ├── session.py                  # Async engine + AsyncSession factory
│   │   └── models/
│   │       ├── user.py
│   │       ├── project.py
│   │       ├── document.py
│   │       ├── document_version.py
│   │       ├── continuity_rule.py
│   │       └── analysis_report.py
│   │
│   ├── schemas/                        # Pydantic v2 request/response models
│   │   ├── auth.py
│   │   ├── project.py
│   │   ├── document.py
│   │   └── analysis.py
│   │
│   ├── services/
│   │   ├── storage_service.py          # Local FS (dev) / S3-compatible (prod)
│   │   ├── text_extraction_service.py  # PDF · DOCX · Markdown → plaintext
│   │   ├── vectorization_service.py    # Gemini embeddings → ChromaDB
│   │   ├── document_ingestion_service.py
│   │   └── continuity_analysis_service.py  # Gemini LLM orchestration
│   │
│   ├── tasks/
│   │   └── celery_app.py               # Celery app + task definitions
│   │
│   └── main.py                         # FastAPI app factory
│
├── tests/
├── .env                                # Local secrets — never committed
├── .env.example                        # Committed template with all required keys
├── .gitignore
├── alembic.ini
├── docker-compose.yml
├── Dockerfile
├── requirements.txt
└── CLAUDE.md                           # AI agent session state
```

---

## Installation

### Prerequisites

```bash
python --version        # 3.12+
docker --version        # 20+
docker compose version  # v2 (not legacy docker-compose)
```

### 1. Clone and create virtual environment

```bash
git clone <repo-url> accp
cd accp

python -m venv .venv

# Linux / macOS
source .venv/bin/activate
# Windows
.venv\Scripts\activate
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

### 3. Install dependencies

```bash
pip install -r requirements.txt
```

### 4. Start infrastructure

```bash
docker compose up -d
```

This starts PostgreSQL 16, Redis 7, and ChromaDB. Verify all services are healthy:

```bash
docker compose ps
```

### 5. Apply database migrations

```bash
alembic upgrade head
```

Confirm all tables were created:

```bash
docker compose exec postgres psql -U accp -d accp_db -c "\dt"
# Expected: users, projects, documents, document_versions, continuity_rules, analysis_reports
```

---

## Quick Start

Run the API server and Celery worker in separate terminals.

**Terminal 1 — API server:**

```bash
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

**Terminal 2 — Celery worker:**

```bash
celery -A app.tasks.celery_app worker --loglevel=info
```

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

```bash
pytest tests/ -v
```

Async tests use `pytest-asyncio`. Integration tests require the Docker infrastructure to be running.

---

## Environment Variables

| Variable | Description | Default |
|---|---|---|
| `APP_SECRET_KEY` | HMAC secret for JWT signing | *(required)* |
| `APP_ENVIRONMENT` | `development` or `production` | `development` |
| `DATABASE_URL` | asyncpg connection string | *(required)* |
| `REDIS_URL` | Celery broker URL | `redis://localhost:6379/0` |
| `CHROMA_HOST` | ChromaDB host | `localhost` |
| `CHROMA_PORT` | ChromaDB HTTP port | `8001` |
| `UPLOAD_BASE_DIR` | Root directory for raw file storage | `./uploads` |
| `GOOGLE_API_KEY` | Gemini API key — covers both LLM and embeddings | *(required)* |
| `GEMINI_LLM_MODEL` | Gemini chat model for analysis | `gemini-2.5-flash-lite` |
| `JWT_ACCESS_TOKEN_EXPIRE_MINUTES` | Token lifetime in minutes | `60` |

---

## License

Released under the [MIT License](LICENSE) — © 2026 Gonçalo Calvo.
