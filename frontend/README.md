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
npm test           # Vitest (includes the quote-matching contract shared with the backend)
```

## Configuration

The dev server proxies API calls to the backend and aliases import paths — see
`vite.config.ts` (proxy + `@`, `@components`, `@contexts`, `@hooks`, `@services`, `@utils`).
The SPA calls the API at the relative path `/api/v1`, which the dev server proxies to the
backend (`VITE_PROXY_TARGET`, default `http://localhost:8000`; docker compose points it at
`http://api:8000`). Set `VITE_API_BASE_URL` at build time if the SPA and API live on different origins.

## Layout

```
src/
├── api/          # axios instance + interceptors (Bearer token, error normalisation)
├── components/
│   ├── layout/   # TopBar shared by every signed-in page
│   ├── report/   # ManuscriptSheet (draft with in-place marks), MarginNote, mark styles
│   ├── workspace/# ManuscriptsPanel, RulesPanel, AnalysisHistoryPanel
│   └── ui/       # StatusDot
├── context/      # AuthContext, ProjectContext (+ useAuth / useProject hooks)
├── hooks/        # useReportPoller (2 s polling until COMPLETE / FAILED)
├── pages/        # AuthPage, DashboardPage, WorkspacePage, ReportPage (lazy-loaded)
├── services/     # typed API wrappers (auth, project, rule, document, report)
├── types/        # API and auth types, written against the backend schemas
└── utils/        # locatePassages (mirrors the backend grounding check), time
```

## Design

"Red Pencil": a dark editorial look. Colour tokens are RGB-triplet CSS variables in
`src/index.css`, mapped to Tailwind names in `tailwind.config.js`. Type is Newsreader and
IBM Plex Mono. Severity is drawn as underline *style*, never colour alone.
