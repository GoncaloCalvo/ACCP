# Automated Content Continuity Pipeline (ACCP)
## Master Design Document (MDD) — v1.3.0
**Status:** Authoritative Source of Truth | **Audience:** AI Coding Agents & Senior Engineers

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
pydantic==2.7.1
pydantic-settings==2.3.1
celery[redis]==5.4.0
redis==5.0.6
chromadb==0.5.3
google-generativeai==0.8.3
pdfminer.six==20221105
python-docx==1.1.2
python-multipart==0.0.9
python-jose[cryptography]==3.3.0
passlib[bcrypt]==1.7.4
httpx==0.27.0
pytest==8.2.2
pytest-asyncio==0.23.7
tiktoken==0.7.0
```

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
{ "items": [{ "id": "...", "name": "...", "document_count": 14 }], "total": 1, "page": 1, "page_size": 20 }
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
        "suggested_fix": "Replace 'living sun' with 'sun-facet shard' (crystallized fragment of Solarius)."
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
6. StorageService.save(file_bytes, project_id, document_id, filename) → storage_path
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
1. collection_name = f"doc_{document_id}__v_{version_id}"
2. collection = chroma_client.get_or_create_collection(collection_name)
3. chunks = _chunk_text(text, chunk_size=512, overlap=64)
4. For each batch of 20 chunks (Gemini embedding API is not batched — loop with care):
   a. embeddings = _embed_texts(chunks_batch)
   b. ids = [f"{version_id}_chunk_{i}" for i in range(...)]
   c. metadatas = [{"version_id": str(version_id), "document_id": str(document_id), "chunk_index": i}]
   d. collection.upsert(ids, embeddings, documents=chunks_batch, metadatas)
5. Return collection_name.
```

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

```
1. UPDATE analysis_reports SET status='RUNNING'.
2. Fetch DocumentVersion → extracted_text. Raise if None.
3. VectorizationService.query_similar_rules(project_id, extracted_text[:2000], top_k)
   → similar_rules
4. Fetch top-10 highest-priority active rules from PostgreSQL.
5. Merge + deduplicate by rule_id.
6. _build_analysis_prompt(extracted_text, merged_rules, analysis_mode) → (system, user)
7. _invoke_llm(system, user) → (raw_response, prompt_tokens, completion_tokens, latency_ms)
8. _parse_llm_response(raw_response) → report_payload dict
9. UPDATE analysis_reports SET status='COMPLETE', report_payload=report_payload,
     llm_model=settings.GEMINI_LLM_MODEL, prompt_tokens=..., completion_tokens=...,
     latency_ms=..., completed_at=NOW()
10. Commit. On exception: SET status='FAILED', error_message=str(e).
```

---

#### `_invoke_llm()`

| | |
|---|---|
| **Input** | `system_prompt: str`, `user_prompt: str` |
| **Output** | `tuple[str, int, int, int]` — `(response_text, prompt_tokens, completion_tokens, latency_ms)` |

```python
import time
import google.generativeai as genai

def _invoke_llm(system_prompt: str, user_prompt: str):
    start = time.monotonic()
    model = genai.GenerativeModel(
        model_name=settings.GEMINI_LLM_MODEL,  # default gemini-2.5-flash-lite (see config)
        system_instruction=system_prompt
    )
    response = model.generate_content(
        user_prompt,
        generation_config=genai.GenerationConfig(
            max_output_tokens=4096,
            temperature=0.1,
        )
    )
    latency_ms = int((time.monotonic() - start) * 1000)
    return (
        response.text,
        response.usage_metadata.prompt_token_count,
        response.usage_metadata.candidates_token_count,
        latency_ms
    )
```

---

### 5.5 `StorageService`

**File:** `app/services/storage_service.py`

#### `save()`
```
1. Sanitize filename (strip path traversal, restrict chars).
2. path = BASE_UPLOAD_DIR / project_id / document_id / filename
3. mkdir -p. Write bytes atomically (.tmp → os.rename).
4. Return str(path).
```

#### `read()`
```
1. Validate path is within BASE_UPLOAD_DIR (prevent traversal).
2. Return Path(storage_path).read_bytes().
```

---

## 6. AI Integration Strategy

### 6.1 System Prompt

```
You are a Continuity Enforcement Engine for a complex creative project. Your sole function is to analyze a provided document draft against a set of established canonical rules and detect logical conflicts, contradictions, and potential continuity violations.

You are precise, systematic, and clinically objective. You do not offer praise, summaries of the content, or narrative interpretations. You only identify and categorize problems.

## Output Format

You MUST respond with ONLY a single valid JSON object. Do not include markdown fences, preamble, or any text outside the JSON object.

The JSON object must conform exactly to this schema:

{
  "summary": "string — one-sentence summary of findings",
  "conflicts": [
    {
      "severity": "CRITICAL | HIGH | MEDIUM | LOW",
      "conflict_type": "DIRECT_CONTRADICTION | LOGICAL_INCONSISTENCY | ORPHANED_REFERENCE | AMBIGUITY | RETCON",
      "rule_key": "string or null",
      "rule_text": "string or null",
      "offending_passage": "string — verbatim excerpt from draft",
      "offending_location": "string — e.g. 'Paragraph 3' or 'Section 2'",
      "explanation": "string — precise technical explanation",
      "suggested_fix": "string — concrete actionable fix"
    }
  ],
  "warnings": [
    {
      "severity": "WARNING",
      "conflict_type": "string",
      "description": "string",
      "offending_location": "string or null"
    }
  ],
  "suggestions": [
    {
      "type": "ENRICHMENT | CLARIFICATION | NEW_RULE",
      "description": "string"
    }
  ],
  "rules_evaluated": integer,
  "analysis_mode": "string"
}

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
Identify every conflict, warning, and suggestion per your instructions.
Respond with ONLY the JSON object. No other text."""

    return SYSTEM_PROMPT, user_prompt
```

---

### 6.3 Response Parsing

```python
def _parse_llm_response(raw_response: str) -> dict:
    import re, json

    # Strip markdown fences (Gemini occasionally adds them despite instructions)
    cleaned = re.sub(r'^```(?:json)?\s*', '', raw_response.strip(), flags=re.MULTILINE)
    cleaned = re.sub(r'\s*```$', '', cleaned.strip(), flags=re.MULTILINE)

    json_match = re.search(r'\{.*\}', cleaned, re.DOTALL)
    if not json_match:
        raise LLMParseError("No JSON object found in LLM response")

    try:
        payload = json.loads(json_match.group(0))
    except json.JSONDecodeError as e:
        raise LLMParseError(f"JSON parse failed: {e}")

    required_keys = {"summary", "conflicts", "warnings", "suggestions", "rules_evaluated"}
    missing = required_keys - payload.keys()
    if missing:
        raise LLMParseError(f"LLM response missing required keys: {missing}")

    return payload
```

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