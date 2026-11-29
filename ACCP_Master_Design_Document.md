# Automated Content Continuity Pipeline (ACCP)
## Master Design Document (MDD) — v1.11.0
**Status:** Authoritative Source of Truth | **Audience:** AI Coding Agents & Senior Engineers

> **Changelog v1.11.0 (2026-11-29):** **`GET /projects` list items describe each project's state.**
> Additive only. Each item gains `description`, `created_at`, `active_rule_count` and `last_report`
> (the newest analysis report in the project, or `null`): `report_id`, `status`,
> `document_title`, `conflict_count`, `highest_severity`, `created_at`.
> - Why: the redesigned dashboard is a list of rows, one per project, each showing its latest
>   analysis (status, marks found, when). Without this the SPA would need one request per project.
> - `conflict_count` / `highest_severity` are derived from `report_payload.conflicts` on read; both
>   are `null` unless the report is `COMPLETE`. No schema change.
> - Latest report per project is one `DISTINCT ON (project_id)` query over the page's project ids,
>   not a query per row.

> **Changelog v1.10.0 (2026-11-29):** **`GET /analyze/{report_id}` names what was analyzed.**
> Additive only: five fields are added to the response; nothing is removed or renamed.
> - `project_id`, `document_id`, `document_title`, `version_id`, `version_number` identify the
>   document version the report was run against (from `analysis_reports.target_version_id`).
> - Why: the redesigned SPA report page renders the analyzed chapter as a page with each conflict
>   marked in place. That needs the version's text (`GET /documents/{document_id}/versions/
>   {version_id}/text`), and the report previously gave the client no way to find it. It also lets
>   the page title the report and offer "Re-run analysis" (a `POST /analyze` needs both ids).
> - **Pinned `kombu==5.4.2`** (§2.2). `celery==5.4.0` accepts any `kombu<6`, so a fresh image build
>   resolved kombu 5.7.0, which requires redis-py ≥ 6.1 and raised `VersionMismatch` on every
>   `.delay()` — uploads 500'd after committing the version row. A transitive pin, not a code change.
> - No schema change: `target_version_id` is `NOT NULL`, so the join to `document_versions` and
>   `documents` always resolves. The owner check is unchanged (join through `projects`).

> **Changelog v1.9.0 (2026-10-17):** **Grounding check on `offending_passage`, and retry-aware
> terminal states.** No API contract change — one field is *added* to each conflict object.
> - **Every conflict's `offending_passage` is now verified against the draft** (Section 6.3). The
>   schema constrains the *shape* of the reply, not its *truth*: a model can return a perfectly
>   schema-valid conflict whose "verbatim excerpt" appears nowhere in the document. After validation
>   the service searches for each quote in the text the model was actually shown, and records the
>   result as `passage_verified: bool` on that conflict.
> - **Flag, don't drop, don't fail.** A non-matching quote does not fail the report (one misquote
>   would discard every correct finding with it) and does not silently remove the conflict (the
>   underlying rule violation may be real even when the quote is paraphrased). The SPA badges
>   unverified conflicts so the author knows to check them by hand.
> - `passage_verified` is computed by the server and is **not** part of `response_schema` — a field
>   the model could fill in would be the model grading its own homework.
> - **Retries no longer surface a premature `FAILED`** (Section 5.4). With `max_retries=2`, a
>   transient Gemini error (429 / 5xx) used to be written as `FAILED` before the retry ran — the SPA
>   poller stops on `FAILED`, so the user saw a failure while the retry went on to succeed unseen.
>   When a retry *will* follow, the row returns to `PENDING`; `FAILED` is written only when no
>   further attempt is coming. Invariant: **`FAILED` is terminal — once a client sees it, nothing
>   may change it.**

> **Changelog v1.8.1 (2026-08-22):** **Corrects a defect in this document.** Section 5.3
> `index_document_version()` specified a ChromaDB collection name of
> `f"doc_{document_id}__v_{version_id}"` — **80 characters** against ChromaDB's hard **63-character**
> limit. The name was therefore invalid for every possible input, so document-version vectorization
> failed on *every* upload and the version ended at `status='FAILED'`. This had never worked.
> - New name: `f"doc_{version_id}"` (40 chars), built by the single helper
>   `VectorizationService.version_collection_name()` that **both** the index and delete paths call, so
>   the two cannot drift. `version_id` is a primary key and therefore globally unique on its own;
>   `document_id` remains recoverable from Postgres and from each chunk's metadata.
> - `delete_document_version_index()` signature narrowed to `(version_id)` — it no longer needs
>   `document_id`, and an unused parameter is one a caller can get wrong.
> - **No migration or backfill is required**: no version ever indexed successfully, so there are no
>   old-scheme collections to rename and every `chroma_collection_id` is `NULL`. Existing `FAILED`
>   rows can simply be re-enqueued through the ingestion task.
> - Why it stayed invisible: analysis only queries `rules_{project_id}` (41 chars, always valid), so
>   the RAG loop and every analysis report were unaffected; `extracted_text` is committed *before* the
>   ChromaDB call, so the useful half of ingestion survived; and `run_smoke_test.py` asserts on the
>   analysis report, never on `document_versions.status`. The user-visible symptom was confined to the
>   SPA, which gates "Analyze Continuity" on `status == 'READY'`.

> **Changelog v1.8.0 (2026-08-22):** LLM output is now **schema-constrained at the API boundary**,
> and the SDK is modernized. No API contract change — `report_payload` keeps its exact JSON shape.
> - **SDK: `google-generativeai==0.8.3` → `google-genai==2.19.0`** (Section 2.2). The former is the
>   legacy SDK and is no longer the supported path. The call style changes from a stateful
>   `genai.configure()` + `GenerativeModel` object to an explicit
>   `genai.Client(api_key=...)` + `client.models.generate_content(...)`. An explicit client is also
>   the better fit for this codebase's Celery prefork model: there is no module-level global to be
>   inherited across a `fork()`.
> - **Structured output replaces regex JSON-scraping** (Section 6.3). `_invoke_llm()` now sends
>   `response_mime_type="application/json"` + `response_schema=AnalysisReportPayload`, so the
>   *service* constrains generation to the schema. `_parse_llm_response()` drops the markdown-fence
>   stripping and the `\{.*\}` regex hunt — with a `response_mime_type` of `application/json` the
>   model cannot emit fences or prose preamble, so that code was defending against a state that can
>   no longer occur.
> - **The payload is now validated into a Pydantic model** (`app/schemas/report_payload.py`) rather
>   than a bare `dict` with a required-keys set check. The old check verified that five keys were
>   *present*; it verified nothing about their types, so a `conflicts` value of `"none"` was stored
>   and shipped to the SPA. Validation is deliberately **strict**: an unparseable or non-conforming
>   payload raises `LLMParseError` and the report goes `FAILED` rather than persisting a malformed
>   `report_payload` that the frontend would render as a broken conflict board.
> - **Schema is defined once, in Python.** The literal JSON schema previously duplicated in the
>   system prompt (Section 6.1) is removed: it is now generated from the Pydantic model and enforced
>   by the API. Two hand-synchronized copies of one schema is a divergence bug waiting to happen, and
>   the block cost ~400 input tokens on every call. The prompt keeps the **severity and conflict-type
>   definitions**, which carry semantics a schema cannot express.
> - **Transitive dependency floors raised:** `google-genai` requires `pydantic>=2.11` and
>   `httpx>=0.28`, lifting the pins from `pydantic==2.7.1` / `httpx==0.27.0`. Verified compatible
>   with `fastapi==0.111.0` against the full suite before adoption.
> - **Automatic function calling explicitly disabled** (Section 5.4). The new SDK enables AFC by
>   default and logs a `WARNING` on every direct `generate_content()` call. This service declares no
>   tools, so AFC has nothing to do; disabling it states the intent and stops a recurring warning
>   from burying a real one in the worker log.
> - **Vestigial `genai.configure()` removed from `VectorizationService`** (Section 5.3). Embeddings
>   have gone through the v1 REST endpoint via `httpx` since v1.3.0; the SDK call configured a client
>   that service no longer used. Embeddings are **not** migrated to the new SDK in this change — they
>   remain raw `httpx` (see the still-open robustness item: no retry/backoff, no explicit timeout).

> **Changelog v1.7.0 (2026-08-20):** Operational hardening — no behavioural change to existing
> endpoints.
> - **`GET /health` added** (Section 4.6). Deliberately mounted at the app root, **not** under
>   `/api/v1/`: a liveness probe is infrastructure, not part of the versioned API contract, and must
>   not change or disappear when the API is versioned to v2. It performs **no dependency checks** —
>   a liveness probe that fails when Postgres is down causes the orchestrator to restart a perfectly
>   healthy API process. (A separate `/ready` readiness probe that *does* check dependencies is the
>   natural follow-up; not implemented.)
> - **Container healthchecks + ordered startup** (Appendix B). `postgres` (`pg_isready`), `redis`
>   (`redis-cli ping`), `chromadb` (`curl` heartbeat) and `api` (`curl /health`) now declare
>   healthchecks, and `api`/`worker` depend on them with `condition: service_healthy`. This is the
>   root cause of the documented smoke-test race — `depends_on` alone only waits for a container to
>   *start*, never for the service inside it to be *ready*.
> - **`worker` now mounts the source tree** (`./:/app`), matching `api`. Previously the worker ran
>   only code baked into its image, so task edits silently executed the old code until a rebuild.
> - **CORS origins moved to configuration.** `settings.CORS_ORIGINS` (comma-separated) replaces the
>   list hardcoded in `app/main.py`; deploying to any non-localhost origin no longer requires a code
>   change.
> - **Registration validation tightened** (Section 4.1): `email` is now `EmailStr`, and `password` is
>   bounded to **72 bytes** — bcrypt raises `ValueError` above that limit, so a long password was a
>   500 rather than a 422. The bound is measured in **bytes, not characters**: a 40-character
>   passphrase of multi-byte glyphs can exceed 72 bytes.

> **Changelog v1.6.1 (2026-08-20):**
> - **`run_analysis()` terminal-failure handling made robust against DB errors.** The handler set
>   `status='FAILED'` via ORM attribute assignment and committed. That works when the exception came
>   from the LLM or the parser, but if the exception came from the **database**, the session is in a
>   failed-transaction state and the recovery commit raises too — masking the original error and,
>   since v1.4.1 made `RUNNING` durable, leaving the report **stranded in RUNNING with no terminal
>   state** for a poller that will wait forever.
> - The handler now: `ROLLBACK` → **Core** `UPDATE analysis_reports SET status='FAILED'` → `COMMIT`.
>   A Core statement is mandatory here rather than ORM attribute assignment: after a rollback the ORM
>   instance is expired, and expired-attribute access in async SQLAlchemy can trigger implicit IO
>   (`MissingGreenlet`). This mirrors the identical recovery already used by
>   `process_document_version` (Section 5.1).
> - **Invariant now stated explicitly:** every state a client can poll must be reachable *and*
>   escapable. A state machine whose failure path can itself fail has no terminal state.

> **Changelog v1.6.0 (2026-08-20):**
> - **Storage layout is now version-scoped — this corrects a defect in the spec itself.** Section 5.5
>   previously specified `BASE_UPLOAD_DIR / project_id / document_id / filename`, which contains **no
>   version component**. Uploading v2 of `draft.docx` overwrote v1's bytes on disk: a versioning
>   system that did not version its files. The relational history was intact and `extracted_text` was
>   already persisted, so nothing appeared broken — the original artefact was simply gone.
>   New layout: `BASE_UPLOAD_DIR / project_id / document_id / v{version_number} / filename`.
>   `save()` therefore takes `version_number`, which the caller already computes (Section 5.1 step 5c
>   / 6b) *before* the row is inserted. `version_number` is used rather than `version_id` because the
>   id is server-generated (`gen_random_uuid()`) and is not known until after the INSERT, whereas
>   `(document_id, version_number)` is already unique by constraint.
> - **`read()` containment check tightened.** "Validate path is within BASE_UPLOAD_DIR" must be a
>   **path-containment** check (`Path.is_relative_to`), not a **string-prefix** check: with a prefix
>   match, `/data/uploads-evil/x` passes validation for a base of `/data/uploads`.
> - Existing rows are unaffected — `storage_path` is stored absolute per row, so files written under
>   the old layout remain readable. The change applies to new uploads only; no backfill required.

> **Changelog v1.5.0 (2026-08-20):**
> - **Rule lifecycle ↔ vector store consistency.** Postgres is the source of truth for continuity
>   rules; ChromaDB is a derived index. Every mutation that changes whether a rule should be
>   retrievable must now update **both** stores:
>   - `POST` / `PUT` / `PATCH` already re-index (`index_continuity_rule`).
>   - `DELETE /projects/{project_id}/rules/{rule_id}` now **purges the rule's vector** via the new
>     `delete_continuity_rule_index()` (Section 5.3). Previously the vector was orphaned: it kept
>     winning `top_k` slots in retrieval forever while the DB lookup silently dropped it, so each
>     deleted rule permanently reduced the number of real rules reaching the LLM.
> - **`is_active` is now honoured on the retrieval path.** `run_analysis()` step 4 previously loaded
>   semantically-matched rules by id with no `is_active` predicate, so a rule the user had
>   *deactivated* was still sent to the LLM as canon. Deactivation is a soft delete and must behave
>   like one. (The vector deliberately stays in ChromaDB on deactivation — reactivating must not
>   require a re-embed — so the **DB query is the enforcement point**.)
> - The same query is also constrained by `project_id` as defence-in-depth: rule collections are
>   per-project, so a cross-project id should be impossible, but a stale or mis-keyed vector must
>   never be able to pull another tenant's rule text into an LLM prompt.

> **Changelog v1.4.1 (2026-08-20):**
> - `run_analysis()` step 1 clarified: the `RUNNING` transition must **COMMIT**, not flush. A flush is
>   invisible outside the writing transaction, so the polling client — reading on a separate
>   connection — would never observe `RUNNING`, and the row lock would be held for the whole LLM call.
>   The `PENDING → RUNNING → COMPLETE | FAILED` state machine is a **contract with the poller**: every
>   state must be durable at the moment it is entered, or it does not exist as far as clients are
>   concerned.
> - `run_analysis()` now raises `ReportNotFoundError` when the target row is absent — the broker
>   separates enqueue from execution, so the row can be deleted in between.

> **Changelog v1.4.0 (2026-08-20):**
> - **Analysis execution model is now specified.** `POST /analyze` previously had a defined
>   contract (202 + `report_id`) but no specified executor, and the implementation used FastAPI
>   `BackgroundTasks` — which runs *in the API process*. Because `query_similar_rules` and
>   `_invoke_llm` are synchronous (blocking `httpx` / blocking Gemini SDK), awaiting them on the
>   event loop stalled **every** concurrent request for the duration of the LLM call.
> - Added `run_continuity_analysis()` *(Celery Task)* to Section 5.4. Analysis now dispatches to the
>   same Celery worker as ingestion, giving the pipeline **one** async execution strategy instead of
>   two, plus durability across restarts, retries, and horizontal scaling.
> - **No API contract change:** request/response schemas for `POST /analyze` and
>   `GET /analyze/{report_id}` are unchanged. This is an execution-model specification only.

> **Changelog v1.3.0 (2026-06-18):**
> - Documentation reconciliation with the shipped implementation:
>   - **Embeddings:** `text-embedding-004` (768-dim) was retired by Google (2026-05-31); the pipeline
>     now uses `gemini-embedding-001` (**3072-dim**), called via the v1 REST `embedContent` endpoint
>     with `httpx` (not `genai.embed_content`, which was pinned to v1beta). ChromaDB auto-detects the
>     dimension from the first upsert — do not set an explicit dim.
>   - **LLM:** the analysis chat model is configurable via `GEMINI_LLM_MODEL` (code default
>     `gemini-2.0-flash`; `.env.example` ships `gemini-2.5-flash-lite`, since `gemini-2.0-flash`
>     reports `limit: 0` / no free-tier generate quota on the current key).
>   - Code samples in Sections 5.3–5.4 remain the original design sketch; the prose notes below them
>     describe the shipped REST/configurable-model behavior.

> **Changelog v1.2.0 (2026-06-18):**
> - Added `GET /projects/{project_id}/documents` (Section 4.2) — list a project's documents with
>   their latest version, so clients can persist the manuscript list and re-analyze prior uploads.

> **Changelog v1.1.0 (2025-05-30):**
> - Replaced `anthropic` + `openai` with `google-generativeai` (Gemini 2.0 Flash + text-embedding-004)
> - Single `GOOGLE_API_KEY` replaces two separate keys
> - Embedding dimensions updated: 768-dim (was 1536)
> - Added Section 7: Project Setup & First-Run Guide
> - Added `CLAUDE.md` template

---

## Table of Contents

1. [Executive Summary & Architecture Overview](#1-executive-summary--architecture-overview)
2. [Tech Stack Definition](#2-tech-stack-definition)
3. [Database Schema (Relational)](#3-database-schema-relational)
4. [Core API Endpoints](#4-core-api-endpoints)
5. [Core Business Logic & Functions](#5-core-business-logic--functions)
6. [AI Integration Strategy](#6-ai-integration-strategy)
7. [Project Setup & First-Run Guide](#7-project-setup--first-run-guide)

---

## 1. Executive Summary & Architecture Overview

### 1.1 Problem Statement

Complex creative and enterprise projects — particularly long-form narrative RPGs, game design documents, and multi-author knowledge bases — suffer from **continuity drift**: as documents evolve across versions, logical contradictions, retconned rules, and orphaned references accumulate silently. Manual review is intractable at scale.

The **Automated Content Continuity Pipeline (ACCP)** solves this by providing:

- **Deterministic version control** for unstructured design documents
- **Semantic memory** via vector embeddings, enabling similarity-based rule retrieval
- **LLM-powered continuity analysis** that compares new drafts against an authoritative rule corpus and surfaces conflicts, contradictions, and orphaned references

### 1.2 Primary Use Cases

| Use Case | Description |
|---|---|
| Portfolio / Enterprise Demo | Demonstrates production-grade backend architecture: async pipelines, vector search, LLM orchestration, versioned storage |
| RPG Narrative Management | Ingests world-state rules, faction logic, and belief systems; flags contradictions when new lore documents are uploaded |
| Multi-Author Knowledge Base | Enforces canonical rules across contributors; detects semantic drift over time |

### 1.3 Architecture Flow

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                        ACCP — SYSTEM ARCHITECTURE                          │
└─────────────────────────────────────────────────────────────────────────────┘

  CLIENT
    │
    │  HTTP Multipart / JSON
    ▼
┌──────────────────────┐
│   FastAPI Gateway     │  ← Auth middleware (JWT), rate limiting, request validation
└──────────┬───────────┘
           │
    ┌──────▼──────────────────────────────────────────────────┐
    │                   SERVICE LAYER                         │
    │                                                         │
    │  ┌──────────────────┐   ┌──────────────────────────┐   │
    │  │DocumentIngestion  │   │  ContinuityAnalysis      │   │
    │  │Service            │   │  Service                 │   │
    │  └────────┬─────────┘   └────────────┬─────────────┘   │
    │           │                          │                  │
    │  ┌────────▼─────────┐   ┌────────────▼─────────────┐   │
    │  │TextExtraction    │   │  VectorizationService     │   │
    │  │Service           │   │                          │   │
    │  └────────┬─────────┘   └────────────┬─────────────┘   │
    └───────────┼──────────────────────────┼─────────────────┘
                │                          │
    ┌───────────▼──────────┐   ┌───────────▼──────────────┐
    │    PostgreSQL         │   │      ChromaDB            │
    │  (Metadata, Versions, │   │  (Embeddings, Semantic   │
    │   Rules, Projects)    │   │   Search)                │
    └───────────────────────┘   └──────────────────────────┘
                                           │
                               ┌───────────▼──────────────┐
                               │    Gemini API             │
                               │  (Analysis + Embeddings) │
                               └──────────────────────────┘
```

### 1.4 Data Flow — Document Upload & Analysis

```
1. CLIENT        →  POST /api/v1/documents/upload  (multipart: file + metadata)
2. GATEWAY       →  Validate JWT, extract project_id, user_id
3. INGESTION SVC →  Persist raw file to object store (local FS / S3-compatible)
4. INGESTION SVC →  Compute SHA-256 hash; check for duplicate version
5. TEXT SVC      →  Extract plaintext from PDF/DOCX/MD via pdfminer / python-docx
6. INGESTION SVC →  Write Document + Document_Version rows to PostgreSQL
7. VECTOR SVC    →  Chunk text → generate embeddings → upsert into ChromaDB
8. RESPONSE      →  Return document_id, version_id, status: "INDEXED"

--- (async or on-demand) ---

9. CLIENT        →  POST /api/v1/analyze  { document_id, version_id }
10. ANALYSIS SVC →  Retrieve target document text from PostgreSQL
11. ANALYSIS SVC →  Query ChromaDB: top-K semantically similar rule chunks
12. ANALYSIS SVC →  Build structured prompt: [system] + [rules_context] + [new_draft]
13. ANALYSIS SVC →  POST to Gemini API → receive structured JSON analysis
14. ANALYSIS SVC →  Persist AnalysisReport to PostgreSQL
15. RESPONSE     →  Return analysis report: conflicts[], warnings[], suggestions[]
```

---

## 2. Tech Stack Definition

### 2.1 Definitive Stack

| Layer | Technology | Version | Justification |
|---|---|---|---|
| **Runtime** | Python | 3.12+ | Async-native, richest ML/AI ecosystem |
| **Web Framework** | FastAPI | 0.111+ | ASGI, async-first, auto OpenAPI docs, Pydantic v2 |
| **ASGI Server** | Uvicorn + Gunicorn | latest | Production-grade process management |
| **Task Queue** | Celery + Redis | 5.x | Decouples long-running vectorization from HTTP request cycle |
| **Primary DB** | PostgreSQL | 16+ | ACID compliance, JSONB for flexible metadata, row-level security |
| **ORM** | SQLAlchemy | 2.x (async) | Native async support with `asyncpg` driver |
| **DB Migrations** | Alembic | latest | Version-controlled schema migrations |
| **Vector DB** | ChromaDB | 0.5+ | Embedded-first, no infra overhead; swap to Pinecone for cloud scale |
| **LLM + Embeddings** | `google-generativeai` — configurable Gemini chat model (`GEMINI_LLM_MODEL`, default `gemini-2.5-flash-lite`) + `gemini-embedding-001` | 0.8.3 | Single free-tier API key covers both LLM and embeddings. 3072-dim vectors (see Changelog v1.3.0). |
| **File Storage** | Local FS (dev) / MinIO S3-compatible (prod) | — | Abstracted behind `StorageService` interface |
| **Text Extraction** | `pdfminer.six`, `python-docx`, native MD | — | No external service dependency |
| **Auth** | JWT via `python-jose` + `passlib` | — | Stateless, enterprise-standard |
| **Config** | Pydantic `BaseSettings` + `.env` | — | Type-safe environment configuration |
| **Testing** | `pytest` + `pytest-asyncio` + `httpx` | — | Full async test support |
| **Containerization** | Docker + Docker Compose | — | Reproducible dev and CI environments |

### 2.2 Python Dependencies (`requirements.txt`)

```
fastapi==0.111.0
uvicorn[standard]==0.30.0
gunicorn==22.0.0
sqlalchemy[asyncio]==2.0.30
asyncpg==0.29.0
alembic==1.13.1
pydantic==2.13.4
pydantic-settings==2.3.1
celery[redis]==5.4.0
kombu==5.4.2
redis==5.0.6
chromadb==0.5.3
google-genai==2.19.0
pdfminer.six==20221105
python-docx==1.1.2
python-multipart==0.0.9
python-jose[cryptography]==3.3.0
passlib[bcrypt]==1.7.4
httpx==0.28.1
pytest==8.2.2
pytest-asyncio==0.23.7
tiktoken==0.7.0
```

> **On the `pydantic` / `httpx` pins (v1.8.0):** these are raised *because* `google-genai` requires
> `pydantic>=2.11` and `httpx>=0.28` — they are not independent upgrades. `fastapi==0.111.0` is
> unpinned with respect to pydantic's minor version and was verified against the full suite on
> pydantic 2.13.4 before the SDK was adopted. Pin them explicitly rather than letting the SDK drag
> them along implicitly: a transitive version is not a contract.

### 2.3 Project Directory Structure

```
accp/
├── alembic/                    # DB migration scripts
│   └── versions/
├── app/
│   ├── api/
│   │   └── v1/
│   │       ├── endpoints/
│   │       │   ├── documents.py
│   │       │   ├── projects.py
│   │       │   ├── analysis.py
│   │       │   └── auth.py
│   │       └── router.py
│   ├── core/
│   │   ├── config.py           # Pydantic Settings
│   │   ├── security.py         # JWT logic
│   │   └── dependencies.py     # FastAPI Depends()
│   ├── db/
│   │   ├── base.py             # SQLAlchemy Base
│   │   ├── session.py          # Async engine + session factory
│   │   └── models/
│   │       ├── project.py
│   │       ├── document.py
│   │       ├── document_version.py
│   │       └── continuity_rule.py
│   ├── schemas/                # Pydantic request/response models
│   │   ├── document.py
│   │   ├── analysis.py
│   │   └── project.py
│   ├── services/
│   │   ├── document_ingestion_service.py
│   │   ├── text_extraction_service.py
│   │   ├── vectorization_service.py
│   │   ├── continuity_analysis_service.py
│   │   └── storage_service.py
│   ├── tasks/
│   │   └── celery_app.py       # Celery worker definitions
│   └── main.py                 # FastAPI app factory
├── tests/
├── CLAUDE.md                   # AI agent session state file
├── .env
├── .env.example
├── .gitignore
├── docker-compose.yml
├── Dockerfile
└── requirements.txt
```

---

## 3. Database Schema (Relational)

> **All tables use PostgreSQL. UUIDs are `gen_random_uuid()` server-side defaults. All timestamps are `TIMESTAMPTZ` (UTC).**

### 3.1 `users`

```sql
CREATE TABLE users (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    email           VARCHAR(320) UNIQUE NOT NULL,
    hashed_password VARCHAR(255) NOT NULL,
    display_name    VARCHAR(255),
    is_active       BOOLEAN NOT NULL DEFAULT TRUE,
    is_superuser    BOOLEAN NOT NULL DEFAULT FALSE,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX idx_users_email ON users(email);
```

### 3.2 `projects`

```sql
CREATE TABLE projects (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    owner_id        UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    name            VARCHAR(255) NOT NULL,
    description     TEXT,
    metadata        JSONB NOT NULL DEFAULT '{}',
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT uq_project_owner_name UNIQUE (owner_id, name)
);

CREATE INDEX idx_projects_owner ON projects(owner_id);
```

### 3.3 `documents`

```sql
CREATE TABLE documents (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    project_id      UUID NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
    title           VARCHAR(512) NOT NULL,
    document_type   VARCHAR(64) NOT NULL,   -- LORE | MECHANIC | CHARACTER | WORLD_STATE | OTHER
    current_version_id UUID,                -- FK added post-creation via ALTER (circular ref)
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX idx_documents_project ON documents(project_id);
CREATE INDEX idx_documents_type ON documents(document_type);
```

### 3.4 `document_versions`

```sql
-- Immutable after status='READY'. Never UPDATE a READY row.
CREATE TABLE document_versions (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    document_id     UUID NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
    uploaded_by     UUID NOT NULL REFERENCES users(id),
    version_number  INTEGER NOT NULL,
    storage_path    VARCHAR(1024) NOT NULL,
    file_name       VARCHAR(512) NOT NULL,
    file_size_bytes BIGINT NOT NULL,
    mime_type       VARCHAR(128) NOT NULL,
    sha256_hash     CHAR(64) NOT NULL,
    extracted_text  TEXT,
    -- PENDING → EXTRACTING → VECTORIZING → READY | FAILED
    status          VARCHAR(32) NOT NULL DEFAULT 'PENDING',
    error_message   TEXT,
    chroma_collection_id VARCHAR(255),
    metadata        JSONB NOT NULL DEFAULT '{}',
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT uq_version_per_document UNIQUE (document_id, version_number),
    CONSTRAINT uq_document_hash UNIQUE (document_id, sha256_hash)
);

CREATE INDEX idx_docver_document ON document_versions(document_id);
CREATE INDEX idx_docver_status ON document_versions(status);
CREATE INDEX idx_docver_hash ON document_versions(sha256_hash);

ALTER TABLE documents
    ADD CONSTRAINT fk_current_version
    FOREIGN KEY (current_version_id)
    REFERENCES document_versions(id)
    ON DELETE SET NULL
    DEFERRABLE INITIALLY DEFERRED;
```

### 3.5 `continuity_rules`

```sql
CREATE TABLE continuity_rules (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    project_id      UUID NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
    source_version_id UUID REFERENCES document_versions(id) ON DELETE SET NULL,
    rule_type       VARCHAR(64) NOT NULL,   -- WORLD_STATE | CHARACTER_TRAIT | FACTION_BELIEF | MECHANIC
    rule_key        VARCHAR(255) NOT NULL,  -- e.g., 'dragons.are_extinct'
    rule_text       TEXT NOT NULL,
    is_active       BOOLEAN NOT NULL DEFAULT TRUE,
    priority        INTEGER NOT NULL DEFAULT 50,  -- 1-100
    chroma_chunk_id VARCHAR(255),
    metadata        JSONB NOT NULL DEFAULT '{}',
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT uq_rule_key_project UNIQUE (project_id, rule_key)
);

CREATE INDEX idx_rules_project ON continuity_rules(project_id);
CREATE INDEX idx_rules_type ON continuity_rules(rule_type);
CREATE INDEX idx_rules_active ON continuity_rules(is_active);
```

### 3.6 `analysis_reports`

```sql
CREATE TABLE analysis_reports (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    project_id      UUID NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
    target_version_id UUID NOT NULL REFERENCES document_versions(id),
    triggered_by    UUID NOT NULL REFERENCES users(id),
    -- PENDING → RUNNING → COMPLETE | FAILED
    status          VARCHAR(32) NOT NULL DEFAULT 'PENDING',
    report_payload  JSONB,
    llm_model       VARCHAR(128),
    prompt_tokens   INTEGER,
    completion_tokens INTEGER,
    latency_ms      INTEGER,
    error_message   TEXT,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    completed_at    TIMESTAMPTZ
);

CREATE INDEX idx_reports_project ON analysis_reports(project_id);
CREATE INDEX idx_reports_version ON analysis_reports(target_version_id);
```

---

## 4. Core API Endpoints

> **Base path:** `/api/v1`
> **Auth:** All endpoints except `/auth/*` require `Authorization: Bearer <JWT>` header.
> **Content-Type:** `application/json` unless noted.

---

### 4.1 Authentication

#### `POST /auth/register`
```json
// Request
{ "email": "dev@example.com", "password": "SecurePass123!", "display_name": "Lead Dev" }

// Response 201
{ "id": "uuid", "email": "dev@example.com", "display_name": "Lead Dev", "created_at": "..." }
```

#### `POST /auth/token`
```
// Request: application/x-www-form-urlencoded
grant_type=password&username=dev@example.com&password=SecurePass123!

// Response 200
{ "access_token": "eyJ...", "token_type": "bearer", "expires_in": 3600 }
```

---

### 4.2 Projects

#### `POST /projects`
```json
// Request
{ "name": "Valdris Chronicles", "description": "Main RPG continuity project", "metadata": {} }
// Response 201
{ "id": "uuid", "owner_id": "uuid", "name": "Valdris Chronicles", "created_at": "..." }
```

#### `GET /projects`
```json
// Response 200
{
  "items": [{
    "id": "...",
    "name": "...",
    "description": "Main RPG continuity project",
    "created_at": "...",
    "document_count": 14,
    "active_rule_count": 87,
    "last_report": {
      "report_id": "uuid",
      "status": "COMPLETE",
      "document_title": "Chapter 7: The Salt Road",
      "conflict_count": 2,
      "highest_severity": "CRITICAL",
      "created_at": "..."
    }
  }],
  "total": 1, "page": 1, "page_size": 20
}
```

#### `GET /projects/{project_id}`
```json
// Response 200
{ "id": "uuid", "name": "...", "document_count": 14, "active_rule_count": 87, "metadata": {} }
```

#### `GET /projects/{project_id}/documents`
```json
// Lists every document in the project with its latest (highest version_number)
// version, newest document first. Owner-404 tenant guard (same policy as
// /projects/{id}/rules and /projects/{id}/reports). Each document always has at
// least one version (created atomically on first upload).
// Response 200
{
  "items": [
    {
      "document_id": "uuid",
      "title": "Chapter 7 Draft",
      "document_type": "LORE",
      "latest_version_id": "uuid",
      "latest_version_number": 3,
      "latest_version_status": "READY",
      "created_at": "..."
    }
  ],
  "total": 1
}
```

---

### 4.3 Documents

#### `POST /documents/upload`
```
Content-Type: multipart/form-data

Fields:
  file          <binary>   PDF, DOCX, or MD
  project_id    string     UUID
  title         string
  document_type string     LORE | MECHANIC | CHARACTER | WORLD_STATE | OTHER
  metadata      string     JSON string (optional)

Response 202:
{ "document_id": "uuid", "version_id": "uuid", "version_number": 1, "status": "PENDING" }
```

#### `GET /documents/{document_id}`
```json
// Response 200
{ "id": "uuid", "project_id": "uuid", "title": "...", "document_type": "LORE", "current_version_number": 3 }
```

#### `GET /documents/{document_id}/history`
```json
// Response 200
{
  "document_id": "uuid",
  "versions": [
    { "version_id": "uuid", "version_number": 3, "file_name": "...", "status": "READY", "created_at": "..." },
    { "version_number": 2, "status": "READY" },
    { "version_number": 1, "status": "READY" }
  ]
}
```

#### `GET /documents/{document_id}/versions/{version_id}/text`
```json
// Response 200
{ "version_id": "uuid", "version_number": 3, "extracted_text": "...", "character_count": 45231 }
```

#### `DELETE /documents/{document_id}`
```
// Response 204 No Content
// Cascades: deletes all versions, ChromaDB embeddings, analysis reports
```

---

### 4.4 Continuity Rules

#### `POST /projects/{project_id}/rules`
```json
// Request
{
  "rule_type": "WORLD_STATE",
  "rule_key": "magic.source.is_dead_gods_blood",
  "rule_text": "All arcane magic derives from crystallized dead-god blood. No other source exists.",
  "priority": 90
}
// Response 201
{ "id": "uuid", "rule_key": "magic.source.is_dead_gods_blood", "chroma_chunk_id": "...", "created_at": "..." }
```

#### `GET /projects/{project_id}/rules`
```json
// Query params: ?rule_type=WORLD_STATE&is_active=true&page=1&page_size=50
// Response 200
{ "items": [{ "id": "uuid", "rule_key": "...", "rule_text": "...", "priority": 90 }], "total": 87 }
```

#### `PATCH /projects/{project_id}/rules/{rule_id}`
```json
// Request
{ "is_active": false, "priority": 100 }
// Response 200 — updated rule object
```

---

### 4.5 Analysis

#### `POST /analyze`
```json
// Request
{
  "project_id": "uuid",
  "document_id": "uuid",
  "version_id": "uuid",
  "analysis_mode": "FULL",
  "top_k_rules": 15
}
// Response 202
{ "report_id": "uuid", "status": "PENDING" }
```

#### `GET /analyze/{report_id}`
```json
// Response 200
{
  "report_id": "uuid",
  "status": "COMPLETE",
  "project_id": "uuid",
  "document_id": "uuid",
  "document_title": "Chapter 7: The Salt Road",
  "version_id": "uuid",
  "version_number": 3,
  "report": {
    "summary": "3 critical conflicts detected.",
    "conflicts": [
      {
        "severity": "CRITICAL",
        "conflict_type": "DIRECT_CONTRADICTION",
        "rule_key": "magic.source.is_dead_gods_blood",
        "rule_text": "All arcane magic derives from crystallized dead-god blood...",
        "offending_passage": "The mage drew power from the living sun itself...",
        "offending_location": "Paragraph 4, Page 2",
        "explanation": "Draft introduces solar magic, contradicting the sole-source rule.",
        "suggested_fix": "Replace 'living sun' with 'sun-facet shard' (crystallized fragment of Solarius).",
        "passage_verified": true
      }
    ],
    "warnings": [],
    "suggestions": [],
    "rules_evaluated": 15,
    "llm_model": "gemini-2.5-flash-lite"
  }
}
```

#### `GET /projects/{project_id}/reports`
```json
// Response 200
{ "items": [{ "report_id": "...", "status": "COMPLETE", "target_document_title": "...", "created_at": "..." }], "total": 23 }
```

---

### 4.6 Operational

#### `GET /health`

**Not versioned — mounted at the app root, outside `/api/v1/`.** A liveness probe is infrastructure,
not part of the API contract: orchestrators, load balancers and `docker-compose` healthchecks must be
able to rely on the path surviving a future `/api/v2/`.

```json
// Response 200 — no authentication required
{ "status": "ok", "environment": "development", "version": "1.0.0" }
```

**Liveness only — performs NO dependency checks.** A probe that reports unhealthy when Postgres is
unreachable causes the orchestrator to kill and restart an API process that is itself perfectly
healthy, turning a database blip into an application outage. Dependency status belongs in a separate
`/ready` readiness probe (not implemented).

---

## 5. Core Business Logic & Functions

---

### 5.1 `DocumentIngestionService`

**File:** `app/services/document_ingestion_service.py`

---

#### `ingest_document()`

| | |
|---|---|
| **Input** | `file: UploadFile`, `project_id: UUID`, `document_id: UUID \| None`, `title: str`, `document_type: str`, `uploader_id: UUID`, `db: AsyncSession` |
| **Output** | `DocumentVersionSchema` |
| **Raises** | `DuplicateVersionError`, `ProjectNotFoundError`, `ExtractionError` |

```
1. Validate project_id exists; raise ProjectNotFoundError if not.
2. Read file bytes into memory buffer.
3. Compute SHA-256 hash of raw bytes.
4. If document_id provided:
   a. Fetch Document row; raise DocumentNotFoundError if missing.
   b. Check for existing version with same hash; raise DuplicateVersionError if found.
   c. Set next_version_number = MAX(version_number) + 1
5. If document_id is None:
   a. INSERT into documents → get new document_id
   b. Set next_version_number = 1
6. StorageService.save(file_bytes, project_id, document_id, next_version_number,
     filename) → storage_path   (version_number scopes the path; see Section 5.5)
7. INSERT into document_versions (status='PENDING') → version_id
8. Commit transaction.
9. Enqueue Celery task: process_document_version.delay(version_id=version_id)
10. Return DocumentVersionSchema.
```

---

#### `process_document_version()` *(Celery Task)*

| | |
|---|---|
| **Input** | `version_id: UUID` |
| **Output** | `None` (side effects only) |

```
1. Open new DB session (outside request context).
2. Fetch DocumentVersion; UPDATE status='EXTRACTING'.
3. Read raw bytes from StorageService.
4. TextExtractionService.extract(file_bytes, mime_type) → extracted_text
5. UPDATE status='VECTORIZING', extracted_text=extracted_text.
6. VectorizationService.index_document_version(version_id, document_id, extracted_text)
   → chroma_collection_id
7. UPDATE status='READY', chroma_collection_id=chroma_collection_id.
8. UPDATE documents SET current_version_id=version_id.
9. Commit. On any exception: UPDATE status='FAILED', error_message=str(e).
```

---

### 5.2 `TextExtractionService`

**File:** `app/services/text_extraction_service.py`

---

#### `extract()`

| | |
|---|---|
| **Input** | `file_bytes: bytes`, `mime_type: str` |
| **Output** | `str` (normalized plaintext) |
| **Raises** | `UnsupportedMimeTypeError`, `ExtractionError` |

```
1. Dispatch by mime_type:
   - 'application/pdf'       → _extract_pdf(file_bytes)
   - 'application/vnd.openxmlformats-officedocument.wordprocessingml.document'
                             → _extract_docx(file_bytes)
   - 'text/markdown' | 'text/plain' → file_bytes.decode('utf-8')
   - else                    → raise UnsupportedMimeTypeError
2. Apply _normalize_text(raw):
   a. Collapse 3+ consecutive newlines to 2.
   b. Strip leading/trailing whitespace per line.
   c. Remove non-printable control characters (keep \n, \t).
3. Return normalized string.
```

---

#### `_extract_pdf()`

```
1. Wrap bytes in io.BytesIO.
2. pdfminer.high_level.extract_text(pdf_file, laparams=LAParams()) → str
3. On PDFSyntaxError → raise ExtractionError("PDF is corrupted or encrypted")
```

#### `_extract_docx()`

```
1. Wrap bytes in io.BytesIO.
2. python_docx.Document(buffer).paragraphs → join with '\n'
3. Optionally extract table cell text.
4. Return concatenated string.
```

---

### 5.3 `VectorizationService`

**File:** `app/services/vectorization_service.py`
**Note:** Embeddings are 3072-dim (`gemini-embedding-001`). The shipped `_embed_texts` / `_embed_query`
call the v1 REST `embedContent` endpoint directly via `httpx` (the `genai.embed_content` samples below
are the original design sketch — `genai` was pinned to v1beta, which no longer serves the model).
ChromaDB auto-detects the dimension from the first upsert — no manual dimension config required.

---

#### `index_document_version()`

| | |
|---|---|
| **Input** | `version_id: UUID`, `document_id: UUID`, `text: str` |
| **Output** | `chroma_collection_id: str` |

```
1. collection_name = version_collection_name(version_id)  ->  f"doc_{version_id}"
   MUST be <= 63 characters (ChromaDB hard limit). See the note below.
2. collection = chroma_client.get_or_create_collection(collection_name)
3. chunks = _chunk_text(text, chunk_size=512, overlap=64)
4. For each batch of 20 chunks (Gemini embedding API is not batched — loop with care):
   a. embeddings = _embed_texts(chunks_batch)
   b. ids = [f"{version_id}_chunk_{i}" for i in range(...)]
   c. metadatas = [{"version_id": str(version_id), "document_id": str(document_id), "chunk_index": i}]
   d. collection.upsert(ids, embeddings, documents=chunks_batch, metadatas)
5. Return collection_name.
```

> **Collection-name budget (v1.8.1 — corrects a defect in this spec).** ChromaDB rejects any
> collection name longer than **63 characters**. This section previously specified
> `f"doc_{document_id}__v_{version_id}"`, which is `4 + 36 + 4 + 36` = **80** — permanently invalid.
> Document-version indexing therefore raised on *every* upload and the version ended at
> `status='FAILED'`, for the entire life of the project.
>
> `version_id` alone is sufficient and is what the name now uses: it is a primary key, hence globally
> unique, and `document_id` stays recoverable from Postgres and from each chunk's metadata (step 4c).
>
> The name is built by a single helper, `VectorizationService.version_collection_name()`, used by
> **both** the index and delete paths. They previously duplicated the f-string, which is the same
> divergence class as the v1.5.0 rule-vector bug: a delete that reconstructs a different name
> silently orphans the collection it was meant to remove.
>
> Two lessons this shares with the v1.6.0 storage-path defect: the bug was **in the spec**, not a
> coding slip; and it survived because three separate mechanisms hid it — analysis only ever queries
> `rules_{project_id}` (41 chars, always valid), `extracted_text` is committed *before* this call so
> the useful half of ingestion survived, and the smoke test asserted on the analysis report rather
> than on `document_versions.status`. **An external system's identifier constraints belong in the
> spec, and a length budget must be checked against the longest legal input, not an example.**

---

#### `index_continuity_rule()`

| | |
|---|---|
| **Input** | `rule_id: UUID`, `project_id: UUID`, `rule_text: str`, `rule_key: str`, `rule_type: str` |
| **Output** | `chroma_chunk_id: str` |

```
1. collection = chroma_client.get_or_create_collection(f"rules_{project_id}")
2. embedding = _embed_texts([rule_text])[0]
3. chunk_id = f"rule_{rule_id}"
4. collection.upsert(ids=[chunk_id], embeddings=[embedding], documents=[rule_text],
     metadatas=[{"rule_id": str(rule_id), "rule_key": rule_key, "rule_type": rule_type}])
5. Return chunk_id.
```

---

#### `query_similar_rules()`

| | |
|---|---|
| **Input** | `project_id: UUID`, `query_text: str`, `top_k: int = 15`, `rule_type_filter: str \| None` |
| **Output** | `list[SimilarRuleResult]` |

```
1. collection = chroma_client.get_collection(f"rules_{project_id}")
2. query_embedding = _embed_query(query_text)   # Uses task_type='retrieval_query'
3. results = collection.query(query_embeddings=[query_embedding], n_results=top_k,
     where={"rule_type": rule_type_filter} if rule_type_filter else None,
     include=["documents", "metadatas", "distances"])
4. Map → list[SimilarRuleResult], sorted by distance ASC.
```

> **Note:** results are *candidates*, not authorization. ChromaDB metadata is a denormalized copy of
> Postgres and can be stale; the caller must re-load each rule from the DB and apply the real
> predicates (`is_active`, `project_id`) before using it. See `run_analysis()` step 4.

---

#### `delete_continuity_rule_index()`

| | |
|---|---|
| **Input** | `project_id: UUID`, `chunk_id: str` |
| **Output** | `None` |

```
1. collection = chroma_client.get_collection(f"rules_{project_id}")
2. collection.delete(ids=[chunk_id])
3. Swallow all exceptions — best-effort, mirroring delete_document_version_index().
```

**Rationale:** the relational row is the source of truth. A rule that was never indexed, or a
collection already dropped, has nothing to remove and ChromaDB raises in that case — so a vector
outage must never block (or roll back) the relational DELETE. Called with the rule's persisted
`chroma_chunk_id`, which must be read **before** the ORM row is deleted.

---

#### `_chunk_text()`

| | |
|---|---|
| **Input** | `text: str`, `chunk_size: int = 512`, `overlap: int = 64` |
| **Output** | `list[str]` |

```
1. Encode with tiktoken (cl100k_base).
2. Sliding window: start=0, step=(chunk_size - overlap).
3. Decode each token window back to string.
4. Return list of string chunks.
```

---

#### `_embed_texts()`

| | |
|---|---|
| **Input** | `texts: list[str]` |
| **Output** | `list[list[float]]` |

```python
import google.generativeai as genai

def _embed_texts(texts: list[str]) -> list[list[float]]:
    # Gemini embedding API is per-text, not batched.
    # task_type='retrieval_document' for indexing.
    embeddings = []
    for text in texts:
        result = genai.embed_content(
            model="models/gemini-embedding-001",  # shipped impl calls v1 REST via httpx
            content=text,
            task_type="retrieval_document"
        )
        embeddings.append(result["embedding"])
    return embeddings
```

---

#### `_embed_query()`

| | |
|---|---|
| **Input** | `query_text: str` |
| **Output** | `list[float]` |

```python
def _embed_query(query_text: str) -> list[float]:
    # task_type='retrieval_query' for query-side embeddings (asymmetric retrieval).
    result = genai.embed_content(
        model="models/gemini-embedding-001",  # shipped impl calls v1 REST via httpx
        content=query_text,
        task_type="retrieval_query"
    )
    return result["embedding"]
```

---

### 5.4 `ContinuityAnalysisService`

**File:** `app/services/continuity_analysis_service.py`

---

#### `run_analysis()`

| | |
|---|---|
| **Input** | `report_id: UUID`, `project_id: UUID`, `version_id: UUID`, `top_k: int`, `analysis_mode: str`, `db: AsyncSession` |
| **Output** | `None` |
| **Raises** | `ReportNotFoundError`, `VersionNotReadyError`, `LLMParseError` |

```
0. Fetch AnalysisReport; raise ReportNotFoundError if the row is gone.
1. UPDATE analysis_reports SET status='RUNNING' and COMMIT (not flush — the
   poller reads on a separate connection and must observe this state; a flush
   would also hold the row lock across the whole LLM call).
2. Fetch DocumentVersion → extracted_text. Raise if None.
3. VectorizationService.query_similar_rules(project_id, extracted_text[:2000], top_k)
   → similar_rules   (candidate ids only — ChromaDB metadata may be stale)
4. Re-load those ids from PostgreSQL, filtered by is_active = TRUE AND
   project_id = <project_id>. The vector store has no authoritative view of
   either, so this query is where a deactivated (soft-deleted) rule is excluded.
5. Fetch top-10 highest-priority active rules from PostgreSQL.
6. Merge + deduplicate by rule_id.
7. _build_analysis_prompt(extracted_text, merged_rules, analysis_mode) → (system, user)
8. _invoke_llm(system, user) → (raw_response, prompt_tokens, completion_tokens, latency_ms)
9. _parse_llm_response(raw_response) → report_payload dict
9b. _verify_passages(report_payload, extracted_text[:MAX_DOC_CHARS]) — sets
    passage_verified on every conflict (Section 6.3). Checked against the
    TRUNCATED text: a quote from beyond what the model was shown cannot be genuine.
10. UPDATE analysis_reports SET status='COMPLETE', report_payload=report_payload,
     llm_model=settings.GEMINI_LLM_MODEL, prompt_tokens=..., completion_tokens=...,
     latency_ms=..., completed_at=NOW()
11. Commit. On exception: ROLLBACK first (the session may be in a failed
    transaction if the DB itself raised), then persist the terminal state with a
    Core UPDATE — not ORM attribute assignment, which would touch an expired
    instance and can trigger implicit IO — then COMMIT and re-raise so Celery
    sees the failure:
      ROLLBACK
      UPDATE analysis_reports SET status='FAILED', error_message=str(e)[:1000]
        WHERE id = report_id
      COMMIT
    Exception (v1.9.0): when the caller says a retry is available
    (retry_on_transient=True) AND the error is transient (is_transient_llm_error),
    the UPDATE writes status='PENDING' instead of 'FAILED'. FAILED is terminal —
    the poller stops on it — so it must only be written when no attempt follows.
```

> **Execution context (v1.4.0):** `run_analysis()` is invoked **only** from the
> `run_continuity_analysis` Celery task below — never from the request/response cycle. Steps 3 and 7
> call blocking libraries (`httpx`, the Gemini SDK); running them on the API's event loop stalls all
> concurrent requests, so the work belongs in a worker process.

---

#### `run_continuity_analysis()` *(Celery Task)*

| | |
|---|---|
| **Input** | `report_id: UUID`, `project_id: UUID`, `version_id: UUID`, `top_k: int`, `analysis_mode: str` (all serialized as `str`) |
| **Output** | `None` (side effects only) |
| **Retries** | `max_retries=2`, exponential backoff — transient Gemini 429/5xx only |

```
1. Open a new async engine with NullPool (each task invocation gets a fresh event
   loop via asyncio.run; a pooled connection bound to a closed loop raises
   "Future attached to a different loop").
2. Open a new DB session outside any request context.
3. ContinuityAnalysisService.run_analysis(report_id, project_id, version_id,
     top_k, analysis_mode, db)
4. Dispose the engine in a finally block.
On exception: run_analysis has already persisted the post-failure state before
re-raising. The task passes retry_on_transient = (self.request.retries <
max_retries), so that state is PENDING when a retry follows and FAILED otherwise.
  - is_transient_llm_error(exc) → self.retry(countdown=30 * 2**retries)
  - ReportNotFoundError        → log and return (the row is gone; nothing to retry)
  - anything else              → re-raise, no retry (a parse or validation failure
                                 is deterministic at temperature 0.1)
```

**Enqueue contract** — `POST /analyze` (Section 4.5) INSERTs the `analysis_reports` row with
`status='PENDING'`, **commits**, and only then calls
`run_continuity_analysis.delay(...)`. Committing before enqueue is mandatory: the worker may pick up
the task before an uncommitted transaction is visible, and would fetch no row.

---

#### `_invoke_llm()`

| | |
|---|---|
| **Input** | `system_prompt: str`, `user_prompt: str` |
| **Output** | `tuple[str, int, int, int]` — `(response_text, prompt_tokens, completion_tokens, latency_ms)` |

```python
import time
from google import genai
from google.genai import types
from app.schemas.report_payload import AnalysisReportPayload

def _invoke_llm(self, system_prompt: str, user_prompt: str):
    start = time.monotonic()
    response = self._client.models.generate_content(
        model=settings.GEMINI_LLM_MODEL,  # default gemini-2.5-flash-lite (see config)
        contents=user_prompt,
        config=types.GenerateContentConfig(
            system_instruction=system_prompt,
            max_output_tokens=4096,
            temperature=0.1,
            # Structured output: the schema is enforced by the API, not requested
            # in prose. Generation is constrained to it, so the response cannot
            # contain markdown fences or a conversational preamble.
            response_mime_type="application/json",
            response_schema=AnalysisReportPayload,
            # No tools are declared, so AFC has nothing to do — but the SDK
            # leaves it enabled and logs a WARNING on every call.
            automatic_function_calling=types.AutomaticFunctionCallingConfig(
                disable=True
            ),
        ),
    )
    latency_ms = int((time.monotonic() - start) * 1000)
    return (
        response.text,
        response.usage_metadata.prompt_token_count,
        response.usage_metadata.candidates_token_count,
        latency_ms
    )
```

> **Client lifetime:** `genai.Client(api_key=...)` is constructed in `ContinuityAnalysisService
> .__init__`, which the Celery task calls **inside** the task body (Section 5.4, task step 3) — never
> at module import. A client created at import time would be inherited across the prefork `fork()`
> and shared by every worker child.

> **Why the return type stays `str` and not `response.parsed`:** the SDK will deserialize into the
> `response_schema` model and expose it as `response.parsed`, but that attribute is `None` whenever
> generation stopped early — a `MAX_TOKENS` truncation yields incomplete JSON. Returning the raw text
> and validating in `_parse_llm_response()` keeps one explicit failure path (`LLMParseError`) that is
> testable without the SDK, instead of a silent `None` that would surface later as a confusing
> `NoneType` error. Token counts are `Optional` in the new SDK and the DB columns are nullable, so
> they are stored as-is.

---

### 5.5 `StorageService`

**File:** `app/services/storage_service.py`

#### `save()`

| | |
|---|---|
| **Input** | `file_bytes: bytes`, `project_id: UUID`, `document_id: UUID`, `version_number: int`, `filename: str` |
| **Output** | `storage_path: str` (absolute) |

```
1. Sanitize filename (strip path traversal, restrict chars). Fall back to a
   default name if sanitizing leaves nothing ('..' → '' via PurePath.name).
2. path = BASE_UPLOAD_DIR / project_id / document_id / v{version_number} / filename
   (the v{n} segment is REQUIRED — without it a re-upload under the same
   filename overwrites the previous version's bytes)
3. mkdir -p. Write bytes atomically (.tmp → os.rename).
4. Return str(path).
```

#### `read()`
```
1. Resolve the path, then validate CONTAINMENT within BASE_UPLOAD_DIR using
   Path.is_relative_to — NOT a string startswith(), which would accept
   '/data/uploads-evil/x' for a base of '/data/uploads'.
2. Return Path(storage_path).read_bytes().
```

---

## 6. AI Integration Strategy

### 6.1 System Prompt

> **v1.8.0 — the schema is no longer in the prompt.** The literal JSON schema that used to sit under
> an "## Output Format" heading here has been removed. It is now generated from
> `AnalysisReportPayload` (Section 6.3) and passed as `response_schema`, which *constrains* generation
> rather than *requesting* compliance in prose. Keeping a second hand-written copy in the prompt would
> mean two schemas to keep in sync — and the prompt copy is the one that fails silently when they
> drift. The definitions below stay: they encode **semantics** (when is a conflict CRITICAL rather
> than HIGH) that an enum name alone does not convey.

```
You are a Continuity Enforcement Engine for a complex creative project. Your sole function is to analyze a provided document draft against a set of established canonical rules and detect logical conflicts, contradictions, and potential continuity violations.

You are precise, systematic, and clinically objective. You do not offer praise, summaries of the content, or narrative interpretations. You only identify and categorize problems.

Populate `offending_passage` with a verbatim excerpt from the draft, and `offending_location` with a human-readable position such as 'Paragraph 3' or 'Section 2'. Set `rule_key` and `rule_text` to the rule being violated, or null where no specific rule applies. `summary` is one sentence.

## Severity Definitions
- CRITICAL: Draft explicitly contradicts a fundamental world rule. Publishing breaks canon irrecoverably.
- HIGH: Draft makes a strong implicit assumption conflicting with an established rule.
- MEDIUM: Draft is ambiguous in a way that could contradict a rule.
- LOW: Minor technical non-compliance, unlikely to confuse readers.
- WARNING: Not a rule violation — quality issue only (e.g., inconsistent naming, pronoun mismatch).

## Conflict Type Definitions
- DIRECT_CONTRADICTION: Draft explicitly states the logical negation of a rule.
- LOGICAL_INCONSISTENCY: Draft's events make a rule impossible or inapplicable.
- ORPHANED_REFERENCE: Draft references an entity with no corresponding rule or prior definition.
- AMBIGUITY: Draft language could be read as either consistent or inconsistent with a rule.
- RETCON: Draft silently rewrites or reinterprets an established rule without acknowledgment.
```

---

### 6.2 User Prompt Template

**File:** `app/services/continuity_analysis_service.py`

```python
def _build_analysis_prompt(
    document_text: str,
    rules: list,
    analysis_mode: str
) -> tuple[str, str]:

    rules_block_lines = []
    for i, rule in enumerate(rules, 1):
        rules_block_lines.append(
            f"[RULE {i}]\n"
            f"rule_key: {rule.rule_key}\n"
            f"rule_type: {rule.rule_type}\n"
            f"priority: {rule.priority}\n"
            f"rule_text: {rule.rule_text}\n"
        )
    rules_block = "\n---\n".join(rules_block_lines)

    # Gemini context window: ~1M tokens. Cap at 60K chars (~15K tokens) for cost control.
    truncated_doc = document_text[:60_000]
    truncation_note = ""
    if len(document_text) > 60_000:
        truncation_note = "\n[NOTE: Document truncated to 60,000 characters. Analyze visible portion only.]\n"

    user_prompt = f"""## CANONICAL RULES CORPUS
The following {len(rules)} rules are the established ground truth for this project.
These rules represent absolute canonical facts that must not be contradicted.

{rules_block}

---

## DOCUMENT UNDER ANALYSIS
analysis_mode: {analysis_mode}
{truncation_note}
{truncated_doc}

---

## TASK
Analyze the document above against the canonical rules corpus.
Identify every conflict, warning, and suggestion per your instructions."""

    return SYSTEM_PROMPT, user_prompt
```

> **v1.8.0:** the trailing `Respond with ONLY the JSON object. No other text.` was dropped along with
> the schema block in Section 6.1. Under `response_mime_type="application/json"` the model has no
> other option, so the instruction bought nothing — and an instruction that cannot be disobeyed is
> just tokens.

---

### 6.3 Response Parsing

The response schema is defined **once**, as Pydantic models in `app/schemas/report_payload.py`, and
is used for two things: it is passed to Gemini as `response_schema` (constraining generation), and it
validates the response that comes back. It is the single source of truth for the shape of
`analysis_reports.report_payload`.

```python
# app/schemas/report_payload.py
from typing import Literal, Optional
from pydantic import BaseModel

class Conflict(BaseModel):
    severity: Literal["CRITICAL", "HIGH", "MEDIUM", "LOW"]
    conflict_type: Literal[
        "DIRECT_CONTRADICTION", "LOGICAL_INCONSISTENCY",
        "ORPHANED_REFERENCE", "AMBIGUITY", "RETCON",
    ]
    rule_key: Optional[str] = None
    rule_text: Optional[str] = None
    offending_passage: str
    offending_location: str
    explanation: str
    suggested_fix: str

class AnalysisWarning(BaseModel):
    severity: Literal["WARNING"]
    conflict_type: str
    description: str
    offending_location: Optional[str] = None

class Suggestion(BaseModel):
    type: Literal["ENRICHMENT", "CLARIFICATION", "NEW_RULE"]
    description: str

class AnalysisReportPayload(BaseModel):
    summary: str
    conflicts: list[Conflict]
    warnings: list[AnalysisWarning]
    suggestions: list[Suggestion]
    rules_evaluated: int
    analysis_mode: str
```

```python
def _parse_llm_response(self, raw_response: str) -> dict:
    try:
        payload = AnalysisReportPayload.model_validate_json(raw_response)
    except ValidationError as e:
        raise LLMParseError(f"LLM response failed schema validation: {e}") from e
    # Returned as a plain dict: report_payload is a JSONB column and the
    # GET /analyze/{report_id} contract is dict[str, Any]. mode="json" so
    # every value is JSON-native before it reaches the driver.
    return payload.model_dump(mode="json")
```

**Field declaration order matters.** The SDK emits `property_ordering` from the model's field order,
and Gemini generates fields in that order. `offending_passage` is declared *before* `explanation` and
`suggested_fix` so the model quotes the passage first and then reasons about it — reasoning after
evidence rather than before it.

**What this deletes, and what it does not.** Structured output removes the failure modes that came
from *scraping prose*: markdown fences, conversational preamble, a `\{.*\}` regex that would happily
match from the first brace of a chatty sentence to the last brace anywhere in the reply. It does not
make parsing infallible — a `MAX_TOKENS` truncation still yields incomplete JSON — so `LLMParseError`
remains, and the `PENDING → RUNNING → COMPLETE | FAILED` state machine is unchanged.

**Grounding check (v1.9.0).** Schema validation proves the reply has the right *shape*. It cannot
prove the `offending_passage` is real, and a fabricated "verbatim" quote is the hallucination that
matters most here, because the author goes looking for it. After validation:

```python
def _verify_passages(payload: dict, document_text: str) -> dict:
    haystack = _normalize_for_match(document_text)
    for conflict in payload["conflicts"]:
        conflict["passage_verified"] = _passage_in_text(conflict["offending_passage"], haystack)
    return payload
```

Matching is exact after **normalization only** (Unicode NFKC, curly quotes → straight, en/em
dashes → `-`, whitespace runs → one space, casefold). These are differences of typography, not
wording: PDF/DOCX extraction and model output disagree on them all the time. An ellipsis (`...`
or `…`) inside the quote is treated as an elision, so each fragment must appear **in order**.
Deliberately **not** fuzzy: a similarity threshold would pass a paraphrase, which is exactly what
the check exists to catch. The cost is a false "unverified" when the model alters one word. That
is the right direction to fail, because the flag sends the author to check by hand and loses
nothing.

**Validation is strict by design.** The previous check confirmed five keys *existed* and said nothing
about their types, so `{"conflicts": "none"}` passed and was persisted, and the SPA rendered a broken
conflict board from data that was already invalid when it was stored. A payload that does not conform
now fails the report instead. This is the correct trade: `report_payload` is written once and read
many times, so the cheapest place to reject bad data is at the boundary.

---

### 6.4 Analysis Mode Behavior

| Mode | Behavior |
|---|---|
| `FULL` | Retrieves top-K semantically similar rules **and** top-10 highest-priority rules. Merges and deduplicates both sets before sending to LLM. |
| `RULES_ONLY` | Semantic similarity retrieval only. No priority-based augmentation. |
| `SEMANTIC_ONLY` | Skips rule retrieval. Sends document with empty rules corpus. LLM detects internal self-contradictions and orphaned references only. |

---

### 6.5 Token Budget (Gemini — default `gemini-2.5-flash-lite`)

```python
# Gemini free tier (representative limits): 15 RPM, 1M TPM, 1500 RPD
# Input:  system (~800t) + rules (~3,000t) + doc (~10,000t) ≈ 13,800 tokens
# Output: analysis JSON ≈ 500–1,500 tokens
# Free tier headroom: very comfortable for solo dev/testing

MAX_RULE_CHARS       = 200     # Per rule text — enforced before prompt build
MAX_RULES_IN_PROMPT  = 20      # Absolute cap regardless of top_k param
MAX_DOC_CHARS        = 60_000  # ~15K tokens
MAX_OUTPUT_TOKENS    = 4096
```

---

## 7. Project Setup & First-Run Guide

> **This section is the definitive setup sequence. Execute every step in order. Do not skip.**

---

### 7.1 Prerequisites

Verify these are installed before starting:

```bash
python --version        # Must be 3.12+
docker --version        # Must be 20+
docker compose version  # Must be v2 (not v1 docker-compose)
node --version          # Must be 18+ (for Claude Code)
git --version
```

If Python 3.12 is not your system default, use `pyenv`:
```bash
pyenv install 3.12.3
pyenv local 3.12.3
```

---

### 7.2 Get Your Gemini API Key

1. Go to **https://aistudio.google.com**
2. Sign in with a Google account
3. Click **"Get API Key"** → **"Create API key"**
4. Copy the key — you will paste it into `.env` in step 7.4

Free tier limits: **15 requests/min, 1M tokens/min, 1,500 requests/day** — sufficient for all development.

---

### 7.3 Install Claude Code

```bash
npm install -g @anthropic/claude-code
```

Log in on first launch:
```bash
claude
```

This opens a browser auth flow using your Anthropic account (claude.ai login — no separate API key needed for Claude Code itself).

---

### 7.4 Scaffold the Project

```bash
# Create project root
mkdir accp && cd accp

# Initialize git
git init

# Create Python virtual environment
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate

# Create .env from example (you will fill this next)
cp .env.example .env
```

Create `.env.example` now with this exact content:

```bash
# Application
APP_SECRET_KEY=change-me-to-a-secure-random-256bit-key
APP_ENVIRONMENT=development
APP_LOG_LEVEL=INFO

# PostgreSQL (matches docker-compose.yml service)
DATABASE_URL=postgresql+asyncpg://accp:password@localhost:5432/accp_db

# Redis (matches docker-compose.yml service)
REDIS_URL=redis://localhost:6379/0

# ChromaDB (matches docker-compose.yml service)
CHROMA_HOST=localhost
CHROMA_PORT=8001
CHROMA_MODE=http

# File Storage
UPLOAD_BASE_DIR=./uploads

# Google Gemini (LLM + Embeddings — single key)
GOOGLE_API_KEY=your-key-here

# JWT
JWT_ALGORITHM=HS256
JWT_ACCESS_TOKEN_EXPIRE_MINUTES=60
```

Then open `.env` and set:
- `APP_SECRET_KEY` — generate with: `python -c "import secrets; print(secrets.token_hex(32))"`
- `GOOGLE_API_KEY` — paste the key from step 7.2

---

### 7.5 Create `.gitignore`

```
.venv/
__pycache__/
*.pyc
.env
uploads/
*.egg-info/
.pytest_cache/
dist/
.DS_Store
```

---

### 7.6 Start Infrastructure (Docker)

```bash
docker compose up -d
```

This starts PostgreSQL, Redis, and ChromaDB. Verify all three are running:

```bash
docker compose ps
# All three services should show "running" / "healthy"
```

Check PostgreSQL is reachable:
```bash
docker compose exec postgres psql -U accp -d accp_db -c "SELECT version();"
```

---

### 7.7 Install Python Dependencies

```bash
pip install -r requirements.txt
```

---

### 7.8 Initialize the Database

```bash
# Initialize Alembic (only once)
alembic init alembic

# Edit alembic/env.py to point to your models and DATABASE_URL
# (Claude Code will handle this — tell it: "Configure alembic/env.py for SQLAlchemy async with our models")

# Generate initial migration from models
alembic revision --autogenerate -m "initial_schema"

# Apply migration
alembic upgrade head
```

Verify tables were created:
```bash
docker compose exec postgres psql -U accp -d accp_db -c "\dt"
# Should list: users, projects, documents, document_versions, continuity_rules, analysis_reports
```

---

### 7.9 Run the API Server

```bash
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

Verify it's live:
```bash
curl http://localhost:8000/docs
# Should return the FastAPI Swagger UI (open in browser)
```

---

### 7.10 Run the Celery Worker (separate terminal)

```bash
source .venv/bin/activate
celery -A app.tasks.celery_app worker --loglevel=info
```

---

### 7.11 Smoke Test

```bash
# 1. Register a user
curl -X POST http://localhost:8000/api/v1/auth/register \
  -H "Content-Type: application/json" \
  -d '{"email":"test@accp.dev","password":"Test1234!","display_name":"Dev"}'

# 2. Get a token
curl -X POST http://localhost:8000/api/v1/auth/token \
  -H "Content-Type: application/x-www-form-urlencoded" \
  -d "grant_type=password&username=test@accp.dev&password=Test1234!"

# 3. Create a project (replace TOKEN with value from step 2)
curl -X POST http://localhost:8000/api/v1/projects \
  -H "Authorization: Bearer TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"name":"Test Project","description":"Smoke test"}'
```

If all three return valid JSON without errors, the stack is operational.

---

### 7.12 Launch Claude Code and Begin Development

```bash
# From the project root (CLAUDE.md will be auto-loaded)
claude
```

First prompt to give Claude Code:

```
Read CLAUDE.md and ACCP_Master_Design_Document.md in full.
Then scaffold all empty files and directories per Section 2.3 of the MDD.
Start with: app/core/config.py, app/db/base.py, app/db/session.py,
and all four model files. Do not implement service logic yet — stubs only.
```

---

## Appendix A: CLAUDE.md Template

> Copy this file to your project root as `CLAUDE.md`. Update after every session.

```markdown
# CLAUDE.md — ACCP Session State File
**Last Updated:** 2025-05-30 — Session 1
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
- [ ] Project scaffolded (all files/dirs from MDD Section 2.3)
- [ ] app/core/config.py — Pydantic Settings with GOOGLE_API_KEY
- [ ] app/db/models/ — all 4 model files (users, projects, documents, document_versions,
      continuity_rules, analysis_reports)
- [ ] alembic/env.py configured for async
- [ ] Initial Alembic migration generated and applied
- [ ] app/main.py — FastAPI app factory with router included
- [ ] app/api/v1/endpoints/auth.py — register + token endpoints
- [ ] app/api/v1/endpoints/projects.py
- [ ] app/api/v1/endpoints/documents.py — upload + history + text
- [ ] app/api/v1/endpoints/analysis.py
- [ ] app/services/storage_service.py
- [ ] app/services/text_extraction_service.py
- [ ] app/services/vectorization_service.py — Gemini embeddings
- [ ] app/services/document_ingestion_service.py
- [ ] app/services/continuity_analysis_service.py — Gemini LLM
- [ ] app/tasks/celery_app.py — process_document_version task
- [ ] Smoke test passing (Section 7.11)
- [ ] Full upload → vectorize → analyze flow working end-to-end

## Active Task
Currently working on: **Nothing yet — run Section 7 setup first**

## Decisions Log
- 2025-05-30: Replaced anthropic+openai with google-generativeai (free tier).
  LLM: gemini-2.0-flash. Embeddings: text-embedding-004 (768-dim).
  Single GOOGLE_API_KEY covers both. _invoke_llm() uses system_instruction param.
  _embed_texts() loops per-text (Gemini has no batch embedding endpoint).

## Known Issues
- None yet
```

---

## Appendix B: Docker Compose

```yaml
version: "3.9"

services:
  api:
    build: .
    ports:
      - "8000:8000"
    env_file: .env
    environment:
      - DATABASE_URL=postgresql+asyncpg://accp:password@postgres:5432/accp_db
      - REDIS_URL=redis://redis:6379/0
      - CHROMA_HOST=chromadb
      - CHROMA_PORT=8000
    depends_on:
      - postgres
      - redis
      - chromadb
    volumes:
      - ./:/app
      - uploads:/var/accp/uploads

  worker:
    build: .
    command: celery -A app.tasks.celery_app worker --loglevel=info
    env_file: .env
    environment:
      - DATABASE_URL=postgresql+asyncpg://accp:password@postgres:5432/accp_db
      - REDIS_URL=redis://redis:6379/0
      - CHROMA_HOST=chromadb
      - CHROMA_PORT=8000
    depends_on:
      - postgres
      - redis
      - chromadb

  postgres:
    image: postgres:16-alpine
    environment:
      POSTGRES_USER: accp
      POSTGRES_PASSWORD: password
      POSTGRES_DB: accp_db
    ports:
      - "5432:5432"
    volumes:
      - pgdata:/var/lib/postgresql/data

  redis:
    image: redis:7-alpine
    ports:
      - "6379:6379"

  chromadb:
    image: chromadb/chroma:latest
    ports:
      - "8001:8000"
    volumes:
      - chromadata:/chroma/chroma

volumes:
  pgdata:
  chromadata:
  uploads:
```

---

## Appendix C: Dockerfile

```dockerfile
FROM python:3.12-slim

WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

RUN mkdir -p /var/accp/uploads

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
```

---

*End of Master Design Document — ACCP v1.1.0*
*2025-05-30 | Increment version on any schema or API contract change.*