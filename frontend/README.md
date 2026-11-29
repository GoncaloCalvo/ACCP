# ACCP Frontend

Single-page web client for the **Automated Content Continuity Pipeline** — see the
[project README](../README.md) for the full system overview, and the
[Master Design Document](../ACCP_Master_Design_Document.md) for API contracts.

It lets a user authenticate, manage projects, upload manuscripts, curate continuity rules,
trigger analyses, and read the resulting conflict reports.

## Stack

- **Vite** + **React 19** + **TypeScript** (strict)
- **react-router-dom** v7 (lazy-loaded routes, protected route gate)
- **axios** (Bearer interceptor; 401 redirect / error normalization)
- **Tailwind CSS** v3
- Auth + active-project state via React Context (`src/context/`)

## Prerequisites

The backend API must be reachable. Start it (and its Docker infra) per the
[project README](../README.md), then run the dev server below — Vite proxies `/api`
to `http://localhost:8000`.

## Commands

```bash
npm install        # install dependencies
npm run dev -- --port 3000   # Vite dev server with HMR → http://localhost:3000 (or run the whole stack: docker compose up -d --build)
npm run build      # production build to dist/
npm run preview    # preview the production build
npx tsc -b --noEmit  # type-check only
```

## Configuration

The dev server proxies API calls to the backend and aliases import paths — see
`vite.config.ts` (proxy + `@`, `@components`, `@contexts`, `@hooks`, `@services`, `@utils`).
The API base URL is `http://localhost:8000/api/v1` (`src/api/client.ts`).

## Layout

```
src/
├── api/          # axios instance + interceptors
├── components/   # ProtectedRoute, workspace panels (rules, manuscripts, history)
├── context/      # AuthContext, ProjectContext
├── hooks/        # useReportPoller (2s analysis polling)
├── pages/        # AuthPage, DashboardPage, WorkspacePage, ReportPage
├── services/     # typed API wrappers (auth, project, rule, document, report)
└── types/        # shared API/auth TypeScript types
```
