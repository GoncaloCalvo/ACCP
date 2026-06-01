# ACCP Frontend Design Document
### Adaptive Continuity & Conflict Processor — UI/UX Architecture Specification
**Version:** 1.0.0  
**Status:** Authoritative  
**Audience:** Frontend Engineers, Design Leads, QA  
**Backend Counterpart:** FastAPI / PostgreSQL / Celery / Redis / ChromaDB / Gemini 2.5 Flash Lite

---

## Table of Contents

1. [Project Overview & Guiding Principles](#1-project-overview--guiding-principles)
2. [Tech Stack & Architecture](#2-tech-stack--architecture)
3. [Tailwind Design System](#3-tailwind-design-system)
4. [Route Matrix & Screen Hierarchy](#4-route-matrix--screen-hierarchy)
   - 4.1 [`/auth` — Authentication Gateway](#41-auth--authentication-gateway)
   - 4.2 [`/dashboard` — Project Command Center](#42-dashboard--project-command-center)
   - 4.3 [`/projects/:project_id` — Workspace Studio](#43-projectsproject_id--workspace-studio)
   - 4.4 [`/projects/:project_id/reports/:report_id` — AI Evaluator Board](#44-projectsproject_idreportsreport_id--ai-evaluator-board)
5. [Global State Management](#5-global-state-management)
   - 5.1 [AuthContext](#51-authcontext)
   - 5.2 [ProjectContext](#52-projectcontext)
6. [API Communication Layer](#6-api-communication-layer)
7. [Component Taxonomy](#7-component-taxonomy)
8. [Error Handling & Loading States](#8-error-handling--loading-states)
9. [Accessibility Standards](#9-accessibility-standards)
10. [File & Folder Structure](#10-file--folder-structure)

---

## 1. Project Overview & Guiding Principles

The ACCP frontend is the user-facing control surface for a multi-tenant narrative continuity backend. It allows authors, editorial teams, and continuity supervisors to upload manuscript documents, define semantic narrative rules, and receive AI-generated conflict reports that flag rule violations with exact passage references and suggested corrections.

### Core Design Principles

| Principle | Implementation |
|---|---|
| **Clarity over decoration** | Dark slate foundation with purposeful violet and rose accents only where interaction or alert urgency demands it. |
| **Async transparency** | Every background operation surfaces its real-time status — no silent spinners. Polling states, Celery job progress, and upload progress are first-class UI elements. |
| **Multi-tenant isolation** | The UI architecturally enforces tenant boundary awareness. Cross-tenant 404 responses are handled gracefully, never leaking resource identifiers from other tenants. |
| **Performance by default** | Route-level code splitting via React.lazy. Virtualized lists for large rule sets. Debounced polling intervals. Axios request cancellation on component unmount. |
| **Accessible foundation** | WCAG 2.1 AA minimum across all interactive surfaces. Keyboard navigation fully supported for the drag-and-drop upload zone. |

---

## 2. Tech Stack & Architecture

### 2.1 Core Dependencies

```
React 19 (TypeScript)      — UI rendering, concurrent features, Suspense boundaries
Vite 6.x                   — Build tooling, HMR, ESM-native bundling
React Router v7            — File-system-aware routing, data loaders, actions
Axios 1.x                  — HTTP client, interceptors, request cancellation
Tailwind CSS v4            — Utility-first styling engine
@tanstack/react-virtual    — Virtualized list rendering for large rule inventories
react-dropzone             — Accessible drag-and-drop file upload primitives
zustand (optional bridge)  — Lightweight cross-context state for notification toasts
```

### 2.2 Vite Configuration

**`vite.config.ts`**
```typescript
import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';
import path from 'path';

export default defineConfig({
  plugins: [react()],
  resolve: {
    alias: {
      '@': path.resolve(__dirname, './src'),
      '@components': path.resolve(__dirname, './src/components'),
      '@contexts': path.resolve(__dirname, './src/contexts'),
      '@hooks': path.resolve(__dirname, './src/hooks'),
      '@services': path.resolve(__dirname, './src/services'),
      '@types': path.resolve(__dirname, './src/types'),
      '@utils': path.resolve(__dirname, './src/utils'),
    },
  },
  server: {
    proxy: {
      '/api': {
        target: 'http://localhost:8000',
        changeOrigin: true,
      },
    },
  },
  build: {
    rollupOptions: {
      output: {
        manualChunks: {
          vendor: ['react', 'react-dom', 'react-router'],
          http: ['axios'],
          dnd: ['react-dropzone'],
        },
      },
    },
  },
});
```

### 2.3 TypeScript Configuration

**`tsconfig.json`** (excerpt)
```json
{
  "compilerOptions": {
    "target": "ES2022",
    "lib": ["ES2022", "DOM", "DOM.Iterable"],
    "module": "ESNext",
    "moduleResolution": "Bundler",
    "jsx": "react-jsx",
    "strict": true,
    "noUncheckedIndexedAccess": true,
    "baseUrl": ".",
    "paths": {
      "@/*": ["./src/*"],
      "@components/*": ["./src/components/*"],
      "@contexts/*": ["./src/contexts/*"],
      "@hooks/*": ["./src/hooks/*"],
      "@services/*": ["./src/services/*"],
      "@types/*": ["./src/types/*"],
      "@utils/*": ["./src/utils/*"]
    }
  }
}
```

### 2.4 Architectural Data Flow

```
┌─────────────────────────────────────────────────────────────────┐
│                         Browser (React 19)                       │
│                                                                   │
│  ┌─────────────┐    ┌──────────────┐    ┌────────────────────┐  │
│  │ AuthContext  │    │ProjectContext│    │  Component Tree     │  │
│  │ (localStorage│◄──►│ (active ws  │◄──►│  (Routes, Pages,   │  │
│  │  persistence)│    │  metadata)  │    │   UI Components)    │  │
│  └──────┬──────┘    └──────┬───────┘    └────────┬───────────┘  │
│         │                  │                      │              │
│         └──────────────────┴──────────────────────┘             │
│                             │                                     │
│                    ┌────────▼────────┐                           │
│                    │  Axios Instance │                           │
│                    │  (interceptors) │                           │
│                    └────────┬────────┘                           │
└─────────────────────────────┼───────────────────────────────────┘
                               │  HTTP/REST
┌──────────────────────────────▼──────────────────────────────────┐
│                       FastAPI Backend                            │
│                                                                   │
│  /api/v1/auth  │  /api/v1/projects  │  /api/v1/rules            │
│  /api/v1/documents  │  /api/v1/reports                          │
│                                                                   │
│  ┌──────────┐  ┌───────────┐  ┌─────────┐  ┌────────────────┐ │
│  │PostgreSQL│  │  ChromaDB │  │  Redis  │  │  Celery Worker │ │
│  └──────────┘  └───────────┘  └─────────┘  └────────────────┘ │
└─────────────────────────────────────────────────────────────────┘
```

### 2.5 React Router v7 Entry Point

**`src/main.tsx`**
```typescript
import React from 'react';
import ReactDOM from 'react-dom/client';
import { RouterProvider, createBrowserRouter } from 'react-router-dom';
import { AuthProvider } from '@contexts/AuthContext';
import { ProjectProvider } from '@contexts/ProjectContext';
import { router } from './router';
import './index.css';

ReactDOM.createRoot(document.getElementById('root')!).render(
  <React.StrictMode>
    <AuthProvider>
      <ProjectProvider>
        <RouterProvider router={router} />
      </ProjectProvider>
    </AuthProvider>
  </React.StrictMode>
);
```

---

## 3. Tailwind Design System

### 3.1 Color Palette Specification

The design language is **Obsidian Editorial** — a refined dark-mode interface inspired by professional IDE aesthetics and data-dense command interfaces. Depth is achieved through layered slate tones rather than shadows or gradients. Violet is used exclusively for user-initiated actions. Rose exclusively for conflict and error states.

| Token Name | Tailwind Class | Hex Equivalent | Usage |
|---|---|---|---|
| `bg-base` | `bg-slate-950` | `#020617` | Root application background, page shells |
| `bg-card` | `bg-slate-900` | `#0f172a` | Cards, panels, modals, sidebar backgrounds |
| `bg-card-hover` | `bg-slate-800` | `#1e293b` | Card hover state, input focus backgrounds |
| `border-subtle` | `border-slate-800` | `#1e293b` | Default card and container borders |
| `border-active` | `border-slate-700` | `#334155` | Active/focused container borders |
| `text-primary` | `text-slate-100` | `#f1f5f9` | Headings, primary labels, body copy |
| `text-secondary` | `text-slate-400` | `#94a3b8` | Metadata, timestamps, helper text, placeholders |
| `text-muted` | `text-slate-600` | `#475569` | Disabled states, dividers, background text |
| `action-default` | `bg-violet-600` | `#7c3aed` | Primary buttons, active tabs, selected states |
| `action-hover` | `bg-violet-700` | `#6d28d9` | Button hover, interactive element hover |
| `action-ring` | `ring-violet-500` | `#8b5cf6` | Focus rings on interactive elements |
| `action-text` | `text-violet-400` | `#a78bfa` | Links, inline action text, active navigation |
| `conflict-bg` | `bg-rose-500/10` | `rgba(244,63,94,0.10)` | Conflict card background tint |
| `conflict-border` | `border-rose-500/30` | `rgba(244,63,94,0.30)` | Conflict card border |
| `conflict-text` | `text-rose-400` | `#fb7185` | Conflict badge text, error messages |
| `conflict-badge` | `bg-rose-500/20` | `rgba(244,63,94,0.20)` | Conflict count badges |
| `success-text` | `text-emerald-400` | `#34d399` | Success states, completed job indicators |
| `warning-text` | `text-amber-400` | `#fbbf24` | Warning states, pending job indicators |

### 3.2 Typography Scale

```typescript
// tailwind.config.ts — fontFamily extension
fontFamily: {
  display: ['"DM Serif Display"', 'serif'],   // H1, H2 — page titles, modal headers
  mono: ['"JetBrains Mono"', 'monospace'],    // Code, rule keys, passage excerpts
  sans: ['"Geist"', 'sans-serif'],            // Body, labels, UI chrome
}
```

| Element | Classes |
|---|---|
| Page Title | `font-display text-3xl font-normal text-slate-100 tracking-tight` |
| Section Header | `font-sans text-sm font-semibold text-slate-400 uppercase tracking-widest` |
| Card Title | `font-sans text-base font-semibold text-slate-100` |
| Body Text | `font-sans text-sm text-slate-300 leading-relaxed` |
| Helper / Meta | `font-sans text-xs text-slate-500` |
| Rule Key / Code | `font-mono text-xs text-violet-300 bg-slate-800 px-1.5 py-0.5 rounded` |
| Passage Quote | `font-mono text-sm text-slate-200 bg-slate-800/50 border-l-2 border-rose-500 pl-3 italic` |

### 3.3 Spacing & Sizing System

| Token | Value | Usage |
|---|---|---|
| Page padding | `px-6 py-8` (desktop) / `px-4 py-6` (mobile) | Root layout padding |
| Card padding | `p-6` | Standard card interior |
| Card gap | `gap-4` | Grid gap between cards |
| Section gap | `space-y-8` | Vertical spacing between page sections |
| Input height | `h-10` | Standard form input height |
| Button height | `h-9` or `h-10` | Standard / prominent button heights |

### 3.4 Component Primitives

#### Button Variants

```
Primary:   bg-violet-600 hover:bg-violet-700 text-white font-sans text-sm font-medium
           px-4 py-2 rounded-md transition-colors focus:outline-none focus:ring-2
           focus:ring-violet-500 focus:ring-offset-2 focus:ring-offset-slate-900

Secondary: bg-slate-800 hover:bg-slate-700 text-slate-200 border border-slate-700
           font-sans text-sm font-medium px-4 py-2 rounded-md transition-colors

Danger:    bg-rose-500/10 hover:bg-rose-500/20 text-rose-400 border border-rose-500/30
           font-sans text-sm font-medium px-4 py-2 rounded-md transition-colors

Ghost:     hover:bg-slate-800 text-slate-400 hover:text-slate-100
           font-sans text-sm px-3 py-2 rounded-md transition-colors
```

#### Input Fields

```
Base:      bg-slate-800 border border-slate-700 text-slate-100 placeholder:text-slate-500
           text-sm rounded-md px-3 py-2 w-full
           focus:outline-none focus:ring-1 focus:ring-violet-500 focus:border-violet-500
           transition-colors

Error:     border-rose-500 focus:ring-rose-500 focus:border-rose-500

Disabled:  opacity-50 cursor-not-allowed
```

#### Card / Container

```
Base:      bg-slate-900 border border-slate-800 rounded-xl

Hover:     hover:border-slate-700 transition-colors

Active:    border-violet-600/50 ring-1 ring-violet-600/20

Conflict:  bg-rose-500/10 border border-rose-500/30 rounded-xl
```

#### Status Badges

```
Pending:   bg-amber-500/10 text-amber-400 border border-amber-500/20 text-xs
           font-mono px-2 py-0.5 rounded-full

Complete:  bg-emerald-500/10 text-emerald-400 border border-emerald-500/20 text-xs
           font-mono px-2 py-0.5 rounded-full

Failed:    bg-rose-500/10 text-rose-400 border border-rose-500/20 text-xs
           font-mono px-2 py-0.5 rounded-full

Conflict:  bg-rose-500/20 text-rose-400 font-mono text-xs font-semibold
           px-2.5 py-1 rounded-full
```

---

## 4. Route Matrix & Screen Hierarchy

### Route Table

| Route | Component | Auth Required | Description |
|---|---|---|---|
| `/` | `<Navigate to="/dashboard" />` | ✅ | Root redirect |
| `/auth` | `<AuthPage />` | ❌ | Login / Registration gateway |
| `/dashboard` | `<DashboardPage />` | ✅ | Project grid + creation modal |
| `/projects/:project_id` | `<WorkspacePage />` | ✅ | Split-pane rules + upload studio |
| `/projects/:project_id/reports/:report_id` | `<ReportPage />` | ✅ | AI evaluator board |
| `*` | `<NotFoundPage />` | — | 404 fallback |

**`src/router.tsx`**
```typescript
import { createBrowserRouter, Navigate } from 'react-router-dom';
import { lazy, Suspense } from 'react';
import { ProtectedRoute } from '@components/routing/ProtectedRoute';
import { RootLayout } from '@components/layout/RootLayout';
import { PageSkeleton } from '@components/ui/PageSkeleton';

const AuthPage      = lazy(() => import('@/pages/AuthPage'));
const DashboardPage = lazy(() => import('@/pages/DashboardPage'));
const WorkspacePage = lazy(() => import('@/pages/WorkspacePage'));
const ReportPage    = lazy(() => import('@/pages/ReportPage'));
const NotFoundPage  = lazy(() => import('@/pages/NotFoundPage'));

const wrap = (el: JSX.Element) => (
  <Suspense fallback={<PageSkeleton />}>{el}</Suspense>
);

export const router = createBrowserRouter([
  {
    path: '/',
    element: <RootLayout />,
    children: [
      { index: true, element: <Navigate to="/dashboard" replace /> },
      { path: 'auth', element: wrap(<AuthPage />) },
      {
        element: <ProtectedRoute />,
        children: [
          { path: 'dashboard', element: wrap(<DashboardPage />) },
          { path: 'projects/:project_id', element: wrap(<WorkspacePage />) },
          {
            path: 'projects/:project_id/reports/:report_id',
            element: wrap(<ReportPage />),
          },
        ],
      },
      { path: '*', element: wrap(<NotFoundPage />) },
    ],
  },
]);
```

---

### 4.1 `/auth` — Authentication Gateway

#### Screen Intent
Single-card screen occupying the vertical and horizontal center of the `bg-slate-950` background. The card hosts two stateful views — **Login** and **Register** — toggled without remounting via a local `mode` state variable. No page navigation occurs between the two views; the card's content animates (cross-fade / height transition) between states.

#### Visual Anatomy

```
┌──────────────────────────────────────┐
│              [ACCP Logo]             │  ← font-display, text-slate-100, centered
│    Narrative Continuity Processor    │  ← font-sans text-slate-400, centered
│                                       │
│  ┌────────────────────────────────┐  │
│  │  [Login]   [Register]          │  │  ← Tab switcher, violet underline on active
│  ├────────────────────────────────┤  │
│  │  Email Address                 │  │  ← Label: text-slate-400 text-xs mb-1
│  │  ┌──────────────────────────┐  │  │  ← Input: bg-slate-800 border-slate-700
│  │  │ user@domain.com          │  │  │
│  │  └──────────────────────────┘  │  │
│  │                                 │  │
│  │  Password                       │  │
│  │  ┌──────────────────────────┐  │  │
│  │  │ ••••••••                 │  │  │
│  │  └──────────────────────────┘  │  │
│  │                                 │  │
│  │  [Register mode only]           │  │
│  │  Tenant Name (optional)         │  │
│  │  ┌──────────────────────────┐  │  │
│  │  │ My Studio                │  │  │
│  │  └──────────────────────────┘  │  │
│  │                                 │  │
│  │  ┌──────────────────────────┐  │  │
│  │  │     Sign In / Register   │  │  │  ← bg-violet-600 hover:bg-violet-700
│  │  └──────────────────────────┘  │  │
│  │                                 │  │
│  │  [error message if any]         │  │  ← text-rose-400 text-sm
│  └────────────────────────────────┘  │
└──────────────────────────────────────┘
```

#### Component File: `src/pages/AuthPage.tsx`
```typescript
import { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { useAuth } from '@contexts/AuthContext';
import { authService } from '@services/authService';

type AuthMode = 'login' | 'register';

export default function AuthPage() {
  const [mode, setMode]         = useState<AuthMode>('login');
  const [email, setEmail]       = useState('');
  const [password, setPassword] = useState('');
  const [tenant, setTenant]     = useState('');
  const [error, setError]       = useState<string | null>(null);
  const [loading, setLoading]   = useState(false);

  const { login } = useAuth();
  const navigate  = useNavigate();

  const handleSubmit = async () => {
    setError(null);
    setLoading(true);
    try {
      if (mode === 'register') {
        await authService.register({ email, password, tenantName: tenant });
      }
      const token = await authService.login({ email, password });
      login(token);
      navigate('/dashboard');
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : 'Authentication failed.');
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="min-h-screen bg-slate-950 flex items-center justify-center px-4">
      <div className="w-full max-w-md">
        {/* Brand */}
        <div className="text-center mb-8">
          <h1 className="font-display text-4xl text-slate-100 mb-2">ACCP</h1>
          <p className="font-sans text-sm text-slate-400">
            Narrative Continuity Processor
          </p>
        </div>

        {/* Card */}
        <div className="bg-slate-900 border border-slate-800 rounded-xl p-8">
          {/* Tab Switcher */}
          <div className="flex border-b border-slate-800 mb-6">
            {(['login', 'register'] as AuthMode[]).map((m) => (
              <button
                key={m}
                onClick={() => { setMode(m); setError(null); }}
                className={`
                  pb-3 mr-6 font-sans text-sm font-medium transition-colors
                  border-b-2 -mb-px
                  ${mode === m
                    ? 'text-violet-400 border-violet-500'
                    : 'text-slate-500 border-transparent hover:text-slate-300'}
                `}
              >
                {m === 'login' ? 'Sign In' : 'Register'}
              </button>
            ))}
          </div>

          {/* Fields */}
          <div className="space-y-4">
            <Field label="Email Address">
              <input
                type="email"
                value={email}
                onChange={e => setEmail(e.target.value)}
                placeholder="you@domain.com"
                className="auth-input"
              />
            </Field>

            <Field label="Password">
              <input
                type="password"
                value={password}
                onChange={e => setPassword(e.target.value)}
                placeholder="••••••••"
                className="auth-input"
              />
            </Field>

            {mode === 'register' && (
              <Field label="Organisation / Tenant Name">
                <input
                  type="text"
                  value={tenant}
                  onChange={e => setTenant(e.target.value)}
                  placeholder="My Studio"
                  className="auth-input"
                />
              </Field>
            )}
          </div>

          {/* Error */}
          {error && (
            <p className="mt-4 text-sm text-rose-400 font-sans">{error}</p>
          )}

          {/* Submit */}
          <button
            onClick={handleSubmit}
            disabled={loading}
            className="
              mt-6 w-full h-10 bg-violet-600 hover:bg-violet-700
              disabled:opacity-50 disabled:cursor-not-allowed
              text-white font-sans text-sm font-medium rounded-md
              transition-colors focus:outline-none focus:ring-2
              focus:ring-violet-500 focus:ring-offset-2 focus:ring-offset-slate-900
            "
          >
            {loading
              ? 'Please wait…'
              : mode === 'login' ? 'Sign In' : 'Create Account'}
          </button>
        </div>
      </div>
    </div>
  );
}

function Field({
  label,
  children,
}: {
  label: string;
  children: React.ReactNode;
}) {
  return (
    <div>
      <label className="block text-xs font-sans font-medium text-slate-400 mb-1.5">
        {label}
      </label>
      {children}
    </div>
  );
}
```

#### Backend Endpoints Used

| Method | Endpoint | Payload | On Success |
|---|---|---|---|
| `POST` | `/api/v1/auth/register` | `{ email, password, tenant_name }` | 201 — user created; auto-login |
| `POST` | `/api/v1/auth/token` | `FormData: username, password` | 200 — `{ access_token, token_type }` |

#### State Transitions

```
[Initial: mode=login]
   │
   ├─ User clicks "Register" tab ──► [mode=register, fields reset]
   │
   └─ User submits login form
         │
         ├─ 200 OK ──► AuthContext.login(token) ──► navigate('/dashboard')
         └─ 4xx/5xx ──► setError(message)
```

---

### 4.2 `/dashboard` — Project Command Center

#### Screen Intent
A full-page grid overview of the authenticated user's projects. The layout uses a responsive grid (`grid-cols-1 sm:grid-cols-2 lg:grid-cols-3`) of project cards. An inline **New Project** modal overlays the grid to handle project creation without leaving the route.

#### Visual Anatomy

```
┌──────────────────────────────────────────────────────────────┐
│  ACCP                                   [User email] [Logout]│  ← TopNav
├──────────────────────────────────────────────────────────────┤
│                                                              │
│  Your Projects                    [+ New Project]           │  ← Section header + CTA
│                                                              │
│  ┌──────────────┐  ┌──────────────┐  ┌──────────────┐      │
│  │ Project Alpha│  │ Project Beta │  │ Project Gamma│      │  ← ProjectCard
│  │              │  │              │  │              │      │
│  │ 12 rules     │  │ 3 rules      │  │ 0 rules      │      │
│  │ 5 reports    │  │ 1 report     │  │ 0 reports    │      │
│  │              │  │              │  │              │      │
│  │ [Open →]     │  │ [Open →]     │  │ [Open →]     │      │
│  └──────────────┘  └──────────────┘  └──────────────┘      │
│                                                              │
│  ┌──────────────┐                                           │
│  │ + New Project│  ← Empty card CTA when grid has projects  │
│  └──────────────┘                                           │
└──────────────────────────────────────────────────────────────┘

[Modal Overlay — New Project]
┌──────────────────────────┐
│  Create New Project   ✕  │
│                          │
│  Project Name            │
│  ┌──────────────────┐    │
│  │ My New Novel     │    │
│  └──────────────────┘    │
│                          │
│  Description (optional)  │
│  ┌──────────────────┐    │
│  │                  │    │
│  └──────────────────┘    │
│                          │
│  [Cancel]  [Create →]    │
└──────────────────────────┘
```

#### Component File: `src/pages/DashboardPage.tsx`
```typescript
import { useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { projectService } from '@services/projectService';
import { ProjectCard } from '@components/dashboard/ProjectCard';
import { NewProjectModal } from '@components/dashboard/NewProjectModal';
import { TopNav } from '@components/layout/TopNav';
import type { Project } from '@types/api';

export default function DashboardPage() {
  const [projects, setProjects]         = useState<Project[]>([]);
  const [loading, setLoading]           = useState(true);
  const [showModal, setShowModal]       = useState(false);
  const navigate                         = useNavigate();

  const fetchProjects = async () => {
    setLoading(true);
    try {
      const data = await projectService.list();
      setProjects(data);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => { fetchProjects(); }, []);

  const handleProjectCreated = (project: Project) => {
    setShowModal(false);
    navigate(`/projects/${project.id}`);
  };

  return (
    <div className="min-h-screen bg-slate-950">
      <TopNav />
      <main className="max-w-7xl mx-auto px-6 py-10">
        <div className="flex items-center justify-between mb-8">
          <div>
            <p className="font-sans text-xs text-slate-500 uppercase tracking-widest mb-1">
              Workspace
            </p>
            <h1 className="font-display text-3xl text-slate-100">
              Your Projects
            </h1>
          </div>
          <button
            onClick={() => setShowModal(true)}
            className="
              bg-violet-600 hover:bg-violet-700 text-white
              font-sans text-sm font-medium px-4 py-2 rounded-md
              transition-colors flex items-center gap-2
            "
          >
            <span className="text-lg leading-none">+</span>
            New Project
          </button>
        </div>

        {loading ? (
          <ProjectGridSkeleton />
        ) : projects.length === 0 ? (
          <EmptyState onCreateClick={() => setShowModal(true)} />
        ) : (
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4">
            {projects.map((p) => (
              <ProjectCard key={p.id} project={p} />
            ))}
            <AddProjectCard onClick={() => setShowModal(true)} />
          </div>
        )}
      </main>

      {showModal && (
        <NewProjectModal
          onClose={() => setShowModal(false)}
          onCreated={handleProjectCreated}
        />
      )}
    </div>
  );
}
```

#### `ProjectCard` Component Spec

```
bg-slate-900 border border-slate-800 rounded-xl p-6
hover:border-slate-700 hover:bg-slate-800/50
transition-all cursor-pointer group

Inner layout:
  - Project name: font-sans text-base font-semibold text-slate-100
  - Created date: font-sans text-xs text-slate-500 mt-1
  - Stats row (rules count, reports count):
      flex gap-4 mt-4
      each stat: font-mono text-sm text-slate-400
      label: text-xs text-slate-600 uppercase tracking-wide
  - CTA row:
      mt-6 flex items-center justify-between
      "Open →" text-sm text-violet-400 group-hover:text-violet-300
```

#### `NewProjectModal` Spec

```
Overlay: fixed inset-0 bg-slate-950/80 backdrop-blur-sm z-50
         flex items-center justify-center p-4

Panel:   bg-slate-900 border border-slate-800 rounded-2xl p-8
         w-full max-w-md shadow-2xl shadow-slate-950/50

Header:  flex items-center justify-between mb-6
         Title: font-display text-xl text-slate-100
         Close: Ghost button, ✕ glyph, text-slate-400 hover:text-slate-100

Form:    space-y-4
         Project Name field (required)
         Description field (optional, textarea rows=3)

Footer:  flex justify-end gap-3 mt-6
         Cancel: Secondary button
         Create: Primary violet button with loading state
```

#### Backend Endpoints Used

| Method | Endpoint | Payload | On Success |
|---|---|---|---|
| `GET` | `/api/v1/projects` | — | 200 — `Project[]` |
| `POST` | `/api/v1/projects` | `{ name, description? }` | 201 — `Project` |

---

### 4.3 `/projects/:project_id` — Workspace Studio

#### Screen Intent
The primary productive workspace. A **split-pane layout** with a persistent left panel for Rules Inventory Management and a right panel for Manuscript Document management including drag-and-drop uploads. The split is fixed at `w-[400px]` for the left pane and `flex-1` for the right pane on desktop, collapsing to a tabbed view on mobile.

#### Visual Anatomy

```
┌──────────────────────────────────────────────────────────────┐
│  ACCP  ›  Project Alpha                     [Back to Projects]│  ← TopNav + Breadcrumb
├────────────────────────┬─────────────────────────────────────┤
│   RULES INVENTORY      │   MANUSCRIPTS                       │
│                        │                                      │
│  ┌──────────────────┐  │  ┌───────────────────────────────┐  │
│  │ + Add Rule       │  │  │                               │  │
│  └──────────────────┘  │  │    ╔═══════════════════╗      │  │
│                        │  │    ║  Drop manuscript   ║      │  │
│  character_consistency │  │    ║  here or           ║      │  │
│  [TYPE: CHARACTER]     │  │    ║  click to browse   ║      │  │
│                        │  │    ╚═══════════════════╝      │  │
│  timeline_integrity    │  │                               │  │
│  [TYPE: TEMPORAL]      │  │    Accepts: .txt, .md, .docx  │  │
│                        │  └───────────────────────────────┘  │
│  world_physics         │                                      │
│  [TYPE: WORLD]         │  Uploaded Manuscripts               │
│                        │                                      │
│  ─────────────────     │  ┌───────────────────────────────┐  │
│                        │  │  chapter_01.md                │  │
│  Add New Rule          │  │  Uploaded 2h ago              │  │
│  ┌──────────────────┐  │  │  [Generate Report →]          │  │
│  │ Rule Key         │  │  └───────────────────────────────┘  │
│  └──────────────────┘  │                                      │
│  ┌──────────────────┐  │  ┌───────────────────────────────┐  │
│  │ Select Type ▼    │  │  │  chapter_02.md                │  │
│  └──────────────────┘  │  │  Uploaded 1h ago              │  │
│  ┌──────────────────┐  │  │  [Generate Report →]          │  │
│  │ Description...   │  │  └───────────────────────────────┘  │
│  └──────────────────┘  │                                      │
│  [Add Rule]            │                                      │
│                        │                                      │
└────────────────────────┴─────────────────────────────────────┘
```

#### Component File: `src/pages/WorkspacePage.tsx`
```typescript
import { useParams } from 'react-router-dom';
import { useEffect } from 'react';
import { useProject } from '@contexts/ProjectContext';
import { TopNav } from '@components/layout/TopNav';
import { RulesPanel } from '@components/workspace/RulesPanel';
import { ManuscriptsPanel } from '@components/workspace/ManuscriptsPanel';

export default function WorkspacePage() {
  const { project_id } = useParams<{ project_id: string }>();
  const { loadProject, activeProject } = useProject();

  useEffect(() => {
    if (project_id) loadProject(project_id);
  }, [project_id]);

  if (!activeProject) return <WorkspaceSkeleton />;

  return (
    <div className="h-screen flex flex-col bg-slate-950 overflow-hidden">
      <TopNav
        breadcrumb={[
          { label: 'Projects', href: '/dashboard' },
          { label: activeProject.name },
        ]}
      />
      <div className="flex flex-1 overflow-hidden">
        {/* Left Pane: Rules */}
        <aside className="w-[380px] shrink-0 border-r border-slate-800 overflow-y-auto">
          <RulesPanel projectId={project_id!} />
        </aside>
        {/* Right Pane: Manuscripts */}
        <main className="flex-1 overflow-y-auto">
          <ManuscriptsPanel projectId={project_id!} />
        </main>
      </div>
    </div>
  );
}
```

#### Left Pane: `RulesPanel` — Rules Inventory Management

**Component:** `src/components/workspace/RulesPanel.tsx`

```typescript
import { useEffect, useState } from 'react';
import { ruleService } from '@services/ruleService';
import { RuleItem } from './RuleItem';
import { AddRuleForm } from './AddRuleForm';
import type { Rule } from '@types/api';

const RULE_TYPES = [
  'CHARACTER',
  'TEMPORAL',
  'WORLD',
  'PLOT',
  'RELATIONAL',
  'THEMATIC',
] as const;

export type RuleType = typeof RULE_TYPES[number];

export function RulesPanel({ projectId }: { projectId: string }) {
  const [rules, setRules]       = useState<Rule[]>([]);
  const [loading, setLoading]   = useState(true);
  const [showForm, setShowForm] = useState(false);

  const fetchRules = async () => {
    setLoading(true);
    try {
      const data = await ruleService.list(projectId);
      setRules(data);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => { fetchRules(); }, [projectId]);

  const handleRuleAdded = (rule: Rule) => {
    setRules(prev => [rule, ...prev]);
    setShowForm(false);
  };

  return (
    <div className="h-full flex flex-col">
      {/* Header */}
      <div className="px-6 pt-6 pb-4 border-b border-slate-800 shrink-0">
        <p className="font-sans text-xs text-slate-500 uppercase tracking-widest mb-1">
          Left Panel
        </p>
        <div className="flex items-center justify-between">
          <h2 className="font-sans text-base font-semibold text-slate-100">
            Rules Inventory
          </h2>
          <button
            onClick={() => setShowForm(v => !v)}
            className="
              text-xs font-sans font-medium text-violet-400
              hover:text-violet-300 transition-colors
            "
          >
            {showForm ? 'Cancel' : '+ Add Rule'}
          </button>
        </div>
      </div>

      {/* Inline Add Form */}
      {showForm && (
        <div className="px-4 py-4 border-b border-slate-800 bg-slate-800/30 shrink-0">
          <AddRuleForm
            projectId={projectId}
            ruleTypes={RULE_TYPES}
            onAdded={handleRuleAdded}
          />
        </div>
      )}

      {/* Rules List */}
      <div className="flex-1 overflow-y-auto px-4 py-4 space-y-2">
        {loading ? (
          <RulesListSkeleton />
        ) : rules.length === 0 ? (
          <p className="text-sm text-slate-500 text-center py-10 font-sans">
            No rules yet. Add one above.
          </p>
        ) : (
          rules.map(rule => (
            <RuleItem
              key={rule.id}
              rule={rule}
              onDeleted={() => setRules(prev => prev.filter(r => r.id !== rule.id))}
            />
          ))
        )}
      </div>
    </div>
  );
}
```

**`RuleItem` Spec:**
```
Container:  bg-slate-900 border border-slate-800 rounded-lg px-4 py-3
            hover:border-slate-700 transition-colors group

Layout:     flex items-start justify-between gap-2

Left col:
  - Rule key:  font-mono text-xs text-violet-300 bg-slate-800 px-1.5 py-0.5
               rounded truncate max-w-[180px]
  - Type badge: inline-flex text-[10px] font-mono uppercase tracking-wider
               text-slate-500 border border-slate-700 rounded px-1.5 mt-1

Right col:
  - Delete button: Ghost, text-slate-600 hover:text-rose-400
                   opacity-0 group-hover:opacity-100 transition-all
                   Shows confirmation popover on click
```

**`AddRuleForm` Spec:**
```
Layout:  space-y-3

Fields:
  1. Rule Key input
     - Placeholder: "e.g. character_hair_color"
     - Validation: /^[a-z][a-z0-9_]*$/ — show inline error if invalid
     - Style: standard auth-input style

  2. Rule Type select
     - bg-slate-800 border-slate-700 text-slate-100 rounded-md px-3 py-2
     - Renders RULE_TYPES as <option> elements
     - text-slate-500 for default placeholder option

  3. Description textarea
     - rows={3} resize-none
     - Placeholder: "Describe what this rule enforces…"

  4. Submit button: Primary violet, full width, "Add Rule", loading state

  5. Inline error display beneath submit on failure
```

#### Backend Endpoints Used (Rules)

| Method | Endpoint | Payload | On Success |
|---|---|---|---|
| `GET` | `/api/v1/projects/:id/rules` | — | 200 — `Rule[]` |
| `POST` | `/api/v1/projects/:id/rules` | `{ key, type, description }` | 201 — `Rule` |
| `DELETE` | `/api/v1/projects/:id/rules/:rule_id` | — | 204 |

---

#### Right Pane: `ManuscriptsPanel` — Drag-and-Drop Upload Zone

**Component:** `src/components/workspace/ManuscriptsPanel.tsx`

```typescript
import { useCallback, useEffect, useState } from 'react';
import { useDropzone } from 'react-dropzone';
import { useNavigate } from 'react-router-dom';
import { documentService, reportService } from '@services';
import { DocumentRow } from './DocumentRow';
import type { Document } from '@types/api';

const ACCEPTED_TYPES = {
  'text/plain': ['.txt'],
  'text/markdown': ['.md'],
  'application/vnd.openxmlformats-officedocument.wordprocessingml.document': ['.docx'],
};

export function ManuscriptsPanel({ projectId }: { projectId: string }) {
  const [docs, setDocs]           = useState<Document[]>([]);
  const [uploading, setUploading] = useState(false);
  const [uploadPct, setUploadPct] = useState(0);
  const [error, setError]         = useState<string | null>(null);
  const navigate                  = useNavigate();

  const fetchDocs = async () => {
    const data = await documentService.list(projectId);
    setDocs(data);
  };

  useEffect(() => { fetchDocs(); }, [projectId]);

  const onDrop = useCallback(async (acceptedFiles: File[]) => {
    if (!acceptedFiles.length) return;
    const file = acceptedFiles[0]!;
    setUploading(true);
    setUploadPct(0);
    setError(null);
    try {
      const doc = await documentService.upload(projectId, file, (pct) => {
        setUploadPct(pct);
      });
      setDocs(prev => [doc, ...prev]);
    } catch {
      setError('Upload failed. Please try again.');
    } finally {
      setUploading(false);
      setUploadPct(0);
    }
  }, [projectId]);

  const { getRootProps, getInputProps, isDragActive } = useDropzone({
    onDrop,
    accept: ACCEPTED_TYPES,
    multiple: false,
    disabled: uploading,
  });

  const handleGenerateReport = async (docId: string) => {
    const report = await reportService.create(projectId, docId);
    navigate(`/projects/${projectId}/reports/${report.id}`);
  };

  return (
    <div className="h-full flex flex-col px-6 py-6">
      {/* Header */}
      <div className="mb-6">
        <p className="font-sans text-xs text-slate-500 uppercase tracking-widest mb-1">
          Right Panel
        </p>
        <h2 className="font-sans text-base font-semibold text-slate-100">
          Manuscripts
        </h2>
      </div>

      {/* Drop Zone */}
      <div
        {...getRootProps()}
        className={`
          border-2 border-dashed rounded-xl p-10
          flex flex-col items-center justify-center
          cursor-pointer transition-all mb-8 shrink-0
          ${isDragActive
            ? 'border-violet-500 bg-violet-500/5 scale-[1.01]'
            : 'border-slate-700 hover:border-slate-600 bg-slate-900/50 hover:bg-slate-900'}
          ${uploading ? 'opacity-50 cursor-wait' : ''}
        `}
      >
        <input {...getInputProps()} />

        {uploading ? (
          <UploadProgress percent={uploadPct} />
        ) : (
          <>
            <UploadIcon active={isDragActive} />
            <p className="font-sans text-sm text-slate-300 mt-3 text-center">
              {isDragActive
                ? 'Release to upload manuscript'
                : 'Drop manuscript here or click to browse'}
            </p>
            <p className="font-sans text-xs text-slate-500 mt-1">
              Accepts .txt · .md · .docx
            </p>
          </>
        )}
      </div>

      {/* Error */}
      {error && (
        <div className="mb-4 px-4 py-3 bg-rose-500/10 border border-rose-500/30 rounded-lg">
          <p className="text-sm text-rose-400 font-sans">{error}</p>
        </div>
      )}

      {/* Document List */}
      <div className="space-y-3 flex-1 overflow-y-auto">
        {docs.length === 0 ? (
          <p className="text-sm text-slate-500 text-center pt-8 font-sans">
            No manuscripts uploaded yet.
          </p>
        ) : (
          docs.map(doc => (
            <DocumentRow
              key={doc.id}
              document={doc}
              onGenerateReport={() => handleGenerateReport(doc.id)}
            />
          ))
        )}
      </div>
    </div>
  );
}
```

**`UploadProgress` Inner Component Spec:**
```
Container: flex flex-col items-center gap-3 w-full

Progress track: w-full max-w-xs h-1 bg-slate-700 rounded-full overflow-hidden
Progress fill:  h-full bg-violet-500 rounded-full transition-all
                width: `${percent}%`

Label: font-mono text-xs text-slate-400
       "Uploading… {percent}%"
```

**`DocumentRow` Spec:**
```
Container: bg-slate-900 border border-slate-800 rounded-xl px-5 py-4
           flex items-center justify-between gap-4
           hover:border-slate-700 transition-colors

Left col:
  - Filename: font-sans text-sm font-medium text-slate-100 truncate
  - Upload time: font-sans text-xs text-slate-500 mt-0.5

Right col:
  - "Generate Report →" button
    bg-violet-600/10 hover:bg-violet-600/20 text-violet-400
    border border-violet-600/20 text-xs font-sans font-medium
    px-3 py-1.5 rounded-md transition-colors
```

#### Backend Endpoints Used (Documents)

| Method | Endpoint | Payload | On Success |
|---|---|---|---|
| `GET` | `/api/v1/projects/:id/documents` | — | 200 — `Document[]` |
| `POST` | `/api/v1/projects/:id/documents` | `multipart/form-data: file` | 201 — `Document` |
| `POST` | `/api/v1/projects/:id/reports` | `{ document_id }` | 201 — `Report { id, status: 'PENDING' }` |

**Upload implementation with Axios progress tracking:**
```typescript
// src/services/documentService.ts (upload method)
async upload(
  projectId: string,
  file: File,
  onProgress?: (percent: number) => void
): Promise<Document> {
  const form = new FormData();
  form.append('file', file);

  const { data } = await axiosInstance.post<Document>(
    `/api/v1/projects/${projectId}/documents`,
    form,
    {
      headers: { 'Content-Type': 'multipart/form-data' },
      onUploadProgress: (event) => {
        if (event.total && onProgress) {
          onProgress(Math.round((event.loaded / event.total) * 100));
        }
      },
    }
  );
  return data;
}
```

---

### 4.4 `/projects/:project_id/reports/:report_id` — AI Evaluator Board

#### Screen Intent
The AI Evaluator Board is a full-width presentation surface for a conflict analysis report. It implements an **automated polling mechanism** that queries the backend every 2 seconds until the report status transitions from `PENDING` to `COMPLETE` or `FAILED`. Once resolved, structured conflict cards are rendered with three distinct data layers: the violated rule, the offending passage with exact manuscript location, and the AI's correction suggestion.

This screen is the highest-density information display in the application. Careful typographic hierarchy prevents cognitive overload.

#### Visual Anatomy

```
── PENDING STATE ──────────────────────────────────────────────────
┌──────────────────────────────────────────────────────────────────┐
│  ACCP  ›  Project Alpha  ›  Report #a3f4...                      │
├──────────────────────────────────────────────────────────────────┤
│                                                                    │
│              ╔════════════════════════════╗                       │
│              ║  ◌ Analysing manuscript… ◌ ║                       │
│              ║                            ║                       │
│              ║  Gemini is evaluating your ║                       │
│              ║  manuscript against your   ║                       │
│              ║  narrative rules.          ║                       │
│              ║                            ║                       │
│              ║  This usually takes        ║                       │
│              ║  15–60 seconds.            ║                       │
│              ╚════════════════════════════╝                       │
│                                                                    │
└──────────────────────────────────────────────────────────────────┘

── COMPLETE STATE ─────────────────────────────────────────────────
┌──────────────────────────────────────────────────────────────────┐
│  ACCP  ›  Project Alpha  ›  Report #a3f4...                      │
├──────────────────────────────────────────────────────────────────┤
│                                                                    │
│  Report: chapter_01.md           [✓ COMPLETE]  [3 Conflicts]     │
│  Evaluated against 12 rules • Generated 2 minutes ago            │
│                                                                    │
│  ──────────────────────────────────────────────────────────────  │
│                                                                    │
│  ┌── Conflict #1 ──────────────────────────────────────────────┐ │
│  │  RULE VIOLATED                                               │ │
│  │  ╔ character_hair_color ╗  TYPE: CHARACTER                  │ │
│  │  "Character hair color must remain consistent throughout…"  │ │
│  │                                                              │ │
│  │  OFFENDING PASSAGE                                           │ │
│  │  ┌──────────────────────────────────────────────────────┐   │ │
│  │  │ "Elena brushed her blonde hair out of her eyes…"     │   │ │
│  │  └──────────────────────────────────────────────────────┘   │ │
│  │  ↳ Page 47, Paragraph 3                                      │ │
│  │                                                              │ │
│  │  AI SUGGESTION                                               │ │
│  │  Change "blonde" to "raven" to match the established         │ │
│  │  character profile from Chapter 2.                          │ │
│  └──────────────────────────────────────────────────────────────┘│
│                                                                    │
│  ┌── Conflict #2 ──────────────────────────────────────────────┐ │
│  │  …                                                           │ │
│  └──────────────────────────────────────────────────────────────┘│
│                                                                    │
└──────────────────────────────────────────────────────────────────┘
```

#### Polling Architecture — Full Specification

The polling mechanism must be implemented as a dedicated custom hook to ensure clean lifecycle management and prevent memory leaks or stale closure issues.

**`src/hooks/useReportPoller.ts`**
```typescript
import { useEffect, useRef, useState, useCallback } from 'react';
import { reportService } from '@services/reportService';
import type { Report } from '@types/api';

const POLL_INTERVAL_MS  = 2000;
const TERMINAL_STATUSES = ['COMPLETE', 'FAILED'] as const;

type TerminalStatus = typeof TERMINAL_STATUSES[number];

interface PollState {
  report:  Report | null;
  status:  'POLLING' | TerminalStatus;
  error:   string | null;
  pollCount: number;
}

export function useReportPoller(
  projectId: string,
  reportId:  string
): PollState {
  const [state, setState] = useState<PollState>({
    report:    null,
    status:    'POLLING',
    error:     null,
    pollCount: 0,
  });

  const intervalRef = useRef<ReturnType<typeof setInterval> | null>(null);
  const isMounted   = useRef(true);

  const clearPoller = useCallback(() => {
    if (intervalRef.current) {
      clearInterval(intervalRef.current);
      intervalRef.current = null;
    }
  }, []);

  const poll = useCallback(async () => {
    try {
      const report = await reportService.get(projectId, reportId);

      if (!isMounted.current) return;

      const isTerminal = TERMINAL_STATUSES.includes(
        report.status as TerminalStatus
      );

      setState(prev => ({
        report,
        status:    isTerminal ? (report.status as TerminalStatus) : 'POLLING',
        error:     null,
        pollCount: prev.pollCount + 1,
      }));

      if (isTerminal) clearPoller();

    } catch (err: unknown) {
      if (!isMounted.current) return;
      clearPoller();
      setState(prev => ({
        ...prev,
        status: 'FAILED',
        error:  err instanceof Error ? err.message : 'Failed to fetch report.',
      }));
    }
  }, [projectId, reportId, clearPoller]);

  useEffect(() => {
    isMounted.current = true;

    // Immediate first poll — do not wait for first interval tick
    poll();
    intervalRef.current = setInterval(poll, POLL_INTERVAL_MS);

    return () => {
      isMounted.current = false;
      clearPoller();
    };
  }, [poll, clearPoller]);

  return state;
}
```

**Why this approach is correct:**
- `isMounted` ref prevents `setState` calls on unmounted components — avoids React memory leak warnings.
- `clearPoller` is called immediately when `COMPLETE` or `FAILED` is received — stops unnecessary network traffic.
- An immediate `poll()` before `setInterval` fires ensures the UI doesn't show the pending state for a full 2 seconds before the first check.
- The `useEffect` cleanup cancels the interval on route change or component unmount.
- `pollCount` is tracked for debugging and for optional UI ("Checked 12 times…").

#### Component File: `src/pages/ReportPage.tsx`
```typescript
import { useParams } from 'react-router-dom';
import { useReportPoller } from '@hooks/useReportPoller';
import { TopNav } from '@components/layout/TopNav';
import { ReportPending } from '@components/report/ReportPending';
import { ReportFailed } from '@components/report/ReportFailed';
import { ConflictBoard } from '@components/report/ConflictBoard';

export default function ReportPage() {
  const { project_id, report_id } = useParams<{
    project_id: string;
    report_id:  string;
  }>();

  const { report, status, error } = useReportPoller(
    project_id!,
    report_id!
  );

  return (
    <div className="min-h-screen bg-slate-950">
      <TopNav
        breadcrumb={[
          { label: 'Projects', href: '/dashboard' },
          { label: report?.project_name ?? '…', href: `/projects/${project_id}` },
          { label: `Report ${report_id?.slice(0, 8)}…` },
        ]}
      />

      <main className="max-w-4xl mx-auto px-6 py-10">
        {status === 'POLLING' && <ReportPending />}
        {status === 'FAILED'  && <ReportFailed error={error} projectId={project_id!} />}
        {status === 'COMPLETE' && report && (
          <ConflictBoard report={report} />
        )}
      </main>
    </div>
  );
}
```

#### `ReportPending` Component Spec
```typescript
// src/components/report/ReportPending.tsx
export function ReportPending() {
  return (
    <div className="flex flex-col items-center justify-center py-32">
      {/* Animated pulsing ring */}
      <div className="relative w-16 h-16 mb-8">
        <div className="
          absolute inset-0 rounded-full border-2 border-violet-500/30
          animate-ping
        " />
        <div className="
          relative w-full h-full rounded-full border-2 border-violet-500
          flex items-center justify-center
        ">
          <div className="w-2 h-2 rounded-full bg-violet-500 animate-pulse" />
        </div>
      </div>

      <h2 className="font-display text-2xl text-slate-100 mb-3">
        Analysing Manuscript
      </h2>
      <p className="font-sans text-sm text-slate-400 text-center max-w-sm">
        Gemini is evaluating your manuscript against your narrative rules.
        This typically takes 15–60 seconds.
      </p>
      <p className="font-mono text-xs text-slate-600 mt-6 animate-pulse">
        polling every 2s…
      </p>
    </div>
  );
}
```

#### `ConflictBoard` Component Spec

**Component:** `src/components/report/ConflictBoard.tsx`

```typescript
import type { Report, ConflictCard } from '@types/api';

export function ConflictBoard({ report }: { report: Report }) {
  const conflicts: ConflictCard[] = report.result?.conflicts ?? [];

  return (
    <div>
      {/* Report Header */}
      <div className="mb-8">
        <div className="flex items-start justify-between gap-4 flex-wrap">
          <div>
            <p className="font-sans text-xs text-slate-500 uppercase tracking-widest mb-1">
              Conflict Report
            </p>
            <h1 className="font-display text-3xl text-slate-100">
              {report.document_name}
            </h1>
            <p className="font-sans text-sm text-slate-400 mt-1">
              Evaluated against {report.rules_evaluated} rules ·{' '}
              Generated {formatRelativeTime(report.completed_at)}
            </p>
          </div>
          <div className="flex items-center gap-3">
            <span className="
              bg-emerald-500/10 text-emerald-400 border border-emerald-500/20
              font-mono text-xs px-3 py-1.5 rounded-full
            ">
              ✓ COMPLETE
            </span>
            {conflicts.length > 0 && (
              <span className="
                bg-rose-500/20 text-rose-400 border border-rose-500/30
                font-mono text-xs font-semibold px-3 py-1.5 rounded-full
              ">
                {conflicts.length} Conflict{conflicts.length !== 1 ? 's' : ''}
              </span>
            )}
          </div>
        </div>
      </div>

      <div className="border-t border-slate-800 mb-8" />

      {/* Conflict Cards */}
      {conflicts.length === 0 ? (
        <NoConflictsState />
      ) : (
        <div className="space-y-6">
          {conflicts.map((conflict, index) => (
            <ConflictCard
              key={index}
              index={index + 1}
              conflict={conflict}
            />
          ))}
        </div>
      )}
    </div>
  );
}
```

#### `ConflictCard` Sub-Component — Full Specification

This is the most critical display component in the application. It presents three clearly distinguished information layers using consistent typographic and color signaling.

```typescript
// src/components/report/ConflictCard.tsx
import type { ConflictCard as ConflictCardType } from '@types/api';

interface Props {
  index:    number;
  conflict: ConflictCardType;
}

export function ConflictCard({ index, conflict }: Props) {
  return (
    <div className="
      bg-rose-500/10 border border-rose-500/30 rounded-xl overflow-hidden
    ">
      {/* Card Header */}
      <div className="
        px-6 py-3 border-b border-rose-500/20
        flex items-center gap-3
      ">
        <span className="
          font-mono text-xs text-rose-400 font-semibold
        ">
          CONFLICT #{index}
        </span>
        {conflict.severity && (
          <span className={`
            font-mono text-[10px] uppercase tracking-wider px-2 py-0.5 rounded
            ${conflict.severity === 'HIGH'
              ? 'bg-rose-500/30 text-rose-300'
              : conflict.severity === 'MEDIUM'
              ? 'bg-amber-500/20 text-amber-400'
              : 'bg-slate-700 text-slate-400'}
          `}>
            {conflict.severity}
          </span>
        )}
      </div>

      <div className="px-6 py-5 space-y-6">

        {/* Layer 1: Rule Violated */}
        <div>
          <p className="
            font-sans text-[10px] text-slate-500 uppercase tracking-widest
            mb-2 font-semibold
          ">
            Rule Violated
          </p>
          <div className="flex items-center gap-3 flex-wrap">
            <code className="
              font-mono text-xs text-violet-300
              bg-slate-800 px-2 py-1 rounded border border-slate-700
            ">
              {conflict.rule_key}
            </code>
            <span className="
              font-mono text-[10px] text-slate-500 uppercase tracking-wider
              border border-slate-700 px-1.5 py-0.5 rounded
            ">
              {conflict.rule_type}
            </span>
          </div>
          {conflict.rule_description && (
            <p className="
              font-sans text-sm text-slate-400 mt-2 leading-relaxed
              italic
            ">
              "{conflict.rule_description}"
            </p>
          )}
        </div>

        {/* Layer 2: Offending Passage */}
        <div>
          <p className="
            font-sans text-[10px] text-slate-500 uppercase tracking-widest
            mb-2 font-semibold
          ">
            Offending Passage
          </p>
          <blockquote className="
            font-mono text-sm text-slate-200
            bg-slate-900/70 border-l-2 border-rose-500
            pl-4 py-3 pr-4 rounded-r-md
            leading-relaxed
          ">
            "{conflict.offending_passage}"
          </blockquote>
          {(conflict.page_reference || conflict.paragraph_reference) && (
            <p className="font-sans text-xs text-slate-500 mt-2">
              ↳{' '}
              {[
                conflict.page_reference && `Page ${conflict.page_reference}`,
                conflict.paragraph_reference && `Paragraph ${conflict.paragraph_reference}`,
              ]
                .filter(Boolean)
                .join(', ')}
            </p>
          )}
        </div>

        {/* Layer 3: AI Suggestion */}
        <div>
          <p className="
            font-sans text-[10px] text-slate-500 uppercase tracking-widest
            mb-2 font-semibold
          ">
            AI Suggestion
          </p>
          <div className="
            bg-slate-800/50 border border-slate-700 rounded-lg
            px-4 py-3
          ">
            <p className="font-sans text-sm text-slate-200 leading-relaxed">
              {conflict.suggested_correction}
            </p>
          </div>
        </div>

      </div>
    </div>
  );
}
```

#### API Type Definitions for Report Parsing

```typescript
// src/types/api.ts (Report-related)

export interface ConflictCard {
  rule_key:              string;
  rule_type:             string;
  rule_description?:     string;
  offending_passage:     string;
  page_reference?:       number | string;
  paragraph_reference?:  number | string;
  suggested_correction:  string;
  severity?:             'HIGH' | 'MEDIUM' | 'LOW';
}

export interface ReportResult {
  conflicts:       ConflictCard[];
  summary?:        string;
  total_checked?:  number;
}

export interface Report {
  id:               string;
  project_id:       string;
  project_name?:    string;
  document_id:      string;
  document_name?:   string;
  status:           'PENDING' | 'COMPLETE' | 'FAILED';
  result?:          ReportResult;
  rules_evaluated?: number;
  created_at:       string;
  completed_at?:    string;
  error_message?:   string;
}
```

#### Backend Endpoints Used (Reports)

| Method | Endpoint | Payload | On Success |
|---|---|---|---|
| `GET` | `/api/v1/projects/:id/reports/:report_id` | — | 200 — `Report` |
| `POST` | `/api/v1/projects/:id/reports` | `{ document_id }` | 201 — `Report { status: 'PENDING' }` |

**Polling flow for the 404 / cross-tenant guard:**
```
poll() call
  │
  ├─ 200 + status === 'PENDING'  ──► Update state, continue polling
  ├─ 200 + status === 'COMPLETE' ──► Render ConflictBoard, stop polling
  ├─ 200 + status === 'FAILED'   ──► Render ReportFailed, stop polling
  ├─ 404                          ──► Render NotFoundError, stop polling
  │                                   (Cross-tenant isolation guard hit)
  └─ 5xx / network error          ──► Render ReportFailed with error, stop polling
```

---

## 5. Global State Management

### 5.1 AuthContext

The `AuthContext` is the application's security foundation. It is responsible for:
- Storing the OAuth2 bearer token in `localStorage` for session persistence across browser refreshes.
- Exposing the token to the Axios interceptor so all API calls are automatically authenticated.
- Driving the `ProtectedRoute` component which guards all authenticated routes.
- Providing a `logout` function that clears local state, removes the token from `localStorage`, and redirects to `/auth`.

**`src/types/auth.ts`**
```typescript
export interface AuthTokenPayload {
  sub:        string;   // User email / identifier
  tenant_id:  string;   // Multi-tenant isolation key
  exp:        number;   // JWT expiry (Unix epoch)
}

export interface AuthState {
  token:       string | null;
  user:        AuthTokenPayload | null;
  isLoggedIn:  boolean;
}
```

**`src/contexts/AuthContext.tsx`**
```typescript
import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
} from 'react';
import { useNavigate } from 'react-router-dom';
import type { AuthState, AuthTokenPayload } from '@types/auth';

const TOKEN_STORAGE_KEY = 'accp_auth_token';

interface AuthContextValue extends AuthState {
  login:  (token: string) => void;
  logout: () => void;
}

const AuthContext = createContext<AuthContextValue | null>(null);

function decodeTokenPayload(token: string): AuthTokenPayload | null {
  try {
    const [, payloadB64] = token.split('.');
    if (!payloadB64) return null;
    const json = atob(payloadB64.replace(/-/g, '+').replace(/_/g, '/'));
    return JSON.parse(json) as AuthTokenPayload;
  } catch {
    return null;
  }
}

function isTokenExpired(payload: AuthTokenPayload): boolean {
  return Date.now() / 1000 > payload.exp;
}

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const navigate = useNavigate();

  const [authState, setAuthState] = useState<AuthState>(() => {
    const storedToken = localStorage.getItem(TOKEN_STORAGE_KEY);
    if (!storedToken) return { token: null, user: null, isLoggedIn: false };

    const payload = decodeTokenPayload(storedToken);
    if (!payload || isTokenExpired(payload)) {
      localStorage.removeItem(TOKEN_STORAGE_KEY);
      return { token: null, user: null, isLoggedIn: false };
    }

    return { token: storedToken, user: payload, isLoggedIn: true };
  });

  // Expiry watchdog — checks every 60 seconds, redirects on expiry
  useEffect(() => {
    if (!authState.token) return;
    const interval = setInterval(() => {
      const payload = decodeTokenPayload(authState.token!);
      if (!payload || isTokenExpired(payload)) {
        logout();
      }
    }, 60_000);
    return () => clearInterval(interval);
  }, [authState.token]);

  const login = useCallback((token: string) => {
    const payload = decodeTokenPayload(token);
    if (!payload) throw new Error('Invalid token received from server.');
    localStorage.setItem(TOKEN_STORAGE_KEY, token);
    setAuthState({ token, user: payload, isLoggedIn: true });
  }, []);

  const logout = useCallback(() => {
    localStorage.removeItem(TOKEN_STORAGE_KEY);
    setAuthState({ token: null, user: null, isLoggedIn: false });
    navigate('/auth', { replace: true });
  }, [navigate]);

  const value = useMemo(
    () => ({ ...authState, login, logout }),
    [authState, login, logout]
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error('useAuth must be used within AuthProvider');
  return ctx;
}
```

**`src/components/routing/ProtectedRoute.tsx`**
```typescript
import { Navigate, Outlet } from 'react-router-dom';
import { useAuth } from '@contexts/AuthContext';

export function ProtectedRoute() {
  const { isLoggedIn } = useAuth();
  return isLoggedIn ? <Outlet /> : <Navigate to="/auth" replace />;
}
```

**Axios Interceptor — Token Injection:**
```typescript
// src/services/axiosInstance.ts
import axios from 'axios';

const TOKEN_STORAGE_KEY = 'accp_auth_token';

export const axiosInstance = axios.create({
  baseURL: '/api/v1',
  timeout: 30_000,
});

// Request interceptor — attach Bearer token
axiosInstance.interceptors.request.use((config) => {
  const token = localStorage.getItem(TOKEN_STORAGE_KEY);
  if (token) {
    config.headers.Authorization = `Bearer ${token}`;
  }
  return config;
});

// Response interceptor — handle 401 (token expired server-side)
axiosInstance.interceptors.response.use(
  (response) => response,
  (error) => {
    if (error.response?.status === 401) {
      // Token rejected by server — clear local state and redirect
      localStorage.removeItem(TOKEN_STORAGE_KEY);
      window.location.href = '/auth';
    }
    return Promise.reject(
      new Error(
        error.response?.data?.detail ??
        error.message ??
        'An unknown error occurred.'
      )
    );
  }
);
```

**localStorage Schema:**

| Key | Value Type | Lifecycle |
|---|---|---|
| `accp_auth_token` | `string` (JWT Bearer token) | Set on login; removed on logout or 401; validated on app init |

---

### 5.2 ProjectContext

The `ProjectContext` tracks active workspace metadata — primarily the currently opened project. This allows deeply nested components (like `RulesPanel` or `ManuscriptsPanel`) to access project metadata without prop-drilling through the `WorkspacePage`.

**`src/types/api.ts`** (Project-related)
```typescript
export interface Project {
  id:           string;
  name:         string;
  description?: string;
  tenant_id:    string;
  created_at:   string;
  rule_count?:  number;
  report_count?: number;
}
```

**`src/contexts/ProjectContext.tsx`**
```typescript
import {
  createContext,
  useCallback,
  useContext,
  useMemo,
  useState,
} from 'react';
import { projectService } from '@services/projectService';
import type { Project } from '@types/api';

interface ProjectContextValue {
  activeProject:     Project | null;
  isLoadingProject:  boolean;
  projectError:      string | null;
  loadProject:       (projectId: string) => Promise<void>;
  updateActiveProject: (updates: Partial<Project>) => void;
  clearActiveProject:  () => void;
}

const ProjectContext = createContext<ProjectContextValue | null>(null);

export function ProjectProvider({ children }: { children: React.ReactNode }) {
  const [activeProject, setActiveProject]       = useState<Project | null>(null);
  const [isLoadingProject, setIsLoadingProject] = useState(false);
  const [projectError, setProjectError]         = useState<string | null>(null);

  const loadProject = useCallback(async (projectId: string) => {
    // Avoid re-fetching if the same project is already loaded
    if (activeProject?.id === projectId) return;

    setIsLoadingProject(true);
    setProjectError(null);

    try {
      const project = await projectService.get(projectId);
      setActiveProject(project);
    } catch (err: unknown) {
      setProjectError(
        err instanceof Error ? err.message : 'Failed to load project.'
      );
      setActiveProject(null);
    } finally {
      setIsLoadingProject(false);
    }
  }, [activeProject?.id]);

  const updateActiveProject = useCallback((updates: Partial<Project>) => {
    setActiveProject(prev => prev ? { ...prev, ...updates } : null);
  }, []);

  const clearActiveProject = useCallback(() => {
    setActiveProject(null);
    setProjectError(null);
  }, []);

  const value = useMemo(() => ({
    activeProject,
    isLoadingProject,
    projectError,
    loadProject,
    updateActiveProject,
    clearActiveProject,
  }), [
    activeProject,
    isLoadingProject,
    projectError,
    loadProject,
    updateActiveProject,
    clearActiveProject,
  ]);

  return (
    <ProjectContext.Provider value={value}>
      {children}
    </ProjectContext.Provider>
  );
}

export function useProject(): ProjectContextValue {
  const ctx = useContext(ProjectContext);
  if (!ctx) throw new Error('useProject must be used within ProjectProvider');
  return ctx;
}
```

**Context Responsibility Matrix:**

| Concern | AuthContext | ProjectContext |
|---|---|---|
| JWT token storage | ✅ | — |
| Token expiry management | ✅ | — |
| User identity (email, tenant_id) | ✅ | — |
| Route protection | ✅ | — |
| Active project metadata | — | ✅ |
| Project load/error states | — | ✅ |
| Rule count sync | — | ✅ (via updateActiveProject) |

---

## 6. API Communication Layer

### 6.1 Service Module Structure

Each backend resource domain has a dedicated service module. All modules use the shared `axiosInstance` which handles auth injection and error normalization.

```
src/services/
├── axiosInstance.ts        ← Shared Axios instance with interceptors
├── authService.ts          ← /auth/register, /auth/token
├── projectService.ts       ← /projects CRUD
├── ruleService.ts          ← /projects/:id/rules CRUD
├── documentService.ts      ← /projects/:id/documents (multipart upload)
├── reportService.ts        ← /projects/:id/reports (create + get for polling)
└── index.ts                ← Re-exports all services
```

### 6.2 Service Implementations

**`src/services/authService.ts`**
```typescript
import { axiosInstance } from './axiosInstance';

interface RegisterPayload { email: string; password: string; tenantName?: string; }
interface LoginPayload    { email: string; password: string; }
interface TokenResponse   { access_token: string; token_type: string; }

export const authService = {
  async register(payload: RegisterPayload): Promise<void> {
    await axiosInstance.post('/auth/register', {
      email:       payload.email,
      password:    payload.password,
      tenant_name: payload.tenantName,
    });
  },

  async login({ email, password }: LoginPayload): Promise<string> {
    // OAuth2 password flow requires application/x-www-form-urlencoded
    const form = new URLSearchParams();
    form.append('username', email);
    form.append('password', password);

    const { data } = await axiosInstance.post<TokenResponse>(
      '/auth/token',
      form,
      { headers: { 'Content-Type': 'application/x-www-form-urlencoded' } }
    );

    return data.access_token;
  },
};
```

**`src/services/projectService.ts`**
```typescript
import { axiosInstance } from './axiosInstance';
import type { Project } from '@types/api';

interface CreateProjectPayload { name: string; description?: string; }

export const projectService = {
  async list(): Promise<Project[]> {
    const { data } = await axiosInstance.get<Project[]>('/projects');
    return data;
  },

  async get(projectId: string): Promise<Project> {
    const { data } = await axiosInstance.get<Project>(`/projects/${projectId}`);
    return data;
  },

  async create(payload: CreateProjectPayload): Promise<Project> {
    const { data } = await axiosInstance.post<Project>('/projects', payload);
    return data;
  },

  async delete(projectId: string): Promise<void> {
    await axiosInstance.delete(`/projects/${projectId}`);
  },
};
```

**`src/services/reportService.ts`**
```typescript
import { axiosInstance } from './axiosInstance';
import type { Report } from '@types/api';

export const reportService = {
  async create(projectId: string, documentId: string): Promise<Report> {
    const { data } = await axiosInstance.post<Report>(
      `/projects/${projectId}/reports`,
      { document_id: documentId }
    );
    return data;
  },

  async get(projectId: string, reportId: string): Promise<Report> {
    const { data } = await axiosInstance.get<Report>(
      `/projects/${projectId}/reports/${reportId}`
    );
    return data;
  },

  async list(projectId: string): Promise<Report[]> {
    const { data } = await axiosInstance.get<Report[]>(
      `/projects/${projectId}/reports`
    );
    return data;
  },
};
```

---

## 7. Component Taxonomy

### 7.1 Layout Components (`src/components/layout/`)

| Component | Purpose |
|---|---|
| `RootLayout` | Outlet wrapper; applies `bg-slate-950 min-h-screen font-sans` to root |
| `TopNav` | Persistent navigation bar with brand, breadcrumbs, and user menu |
| `PageSkeleton` | Full-page shimmer skeleton for Suspense fallback boundaries |

### 7.2 UI Primitives (`src/components/ui/`)

| Component | Props | Purpose |
|---|---|---|
| `Button` | `variant`, `size`, `loading`, `disabled` | Standardised button with all 4 variants |
| `Input` | `label`, `error`, `...HTMLInputProps` | Labelled input with error state |
| `Textarea` | `label`, `error`, `rows` | Labelled textarea |
| `Select` | `label`, `options`, `error` | Styled native select |
| `Badge` | `variant: 'pending'\|'complete'\|'failed'\|'conflict'` | Status badges |
| `Modal` | `isOpen`, `onClose`, `title`, `children` | Portal-based modal overlay |
| `Skeleton` | `className` | Shimmer placeholder block |
| `Toast` | (global via zustand) | Top-right toast notification strip |

### 7.3 Feature Components

| Component | Location | Description |
|---|---|---|
| `ProjectCard` | `components/dashboard/` | Clickable project grid card |
| `NewProjectModal` | `components/dashboard/` | Form modal for project creation |
| `RulesPanel` | `components/workspace/` | Left pane: rules list + add form |
| `RuleItem` | `components/workspace/` | Single rule row with hover-delete |
| `AddRuleForm` | `components/workspace/` | Inline rule creation form |
| `ManuscriptsPanel` | `components/workspace/` | Right pane: dropzone + document list |
| `DocumentRow` | `components/workspace/` | Single document with generate-report CTA |
| `UploadProgress` | `components/workspace/` | Progress bar inside drop zone during upload |
| `ReportPending` | `components/report/` | Animated polling waiting state |
| `ReportFailed` | `components/report/` | Error state with retry options |
| `ConflictBoard` | `components/report/` | Report header + conflict card list |
| `ConflictCard` | `components/report/` | Three-layer conflict display card |
| `NoConflictsState` | `components/report/` | Celebratory empty state when no conflicts |

---

## 8. Error Handling & Loading States

### 8.1 Error Boundary

All route-level pages are wrapped in a React Error Boundary to catch unhandled runtime exceptions and display a recovery UI rather than a white screen.

```typescript
// src/components/routing/RouteErrorBoundary.tsx
import { Component, type ReactNode } from 'react';

interface State { hasError: boolean; error: Error | null; }

export class RouteErrorBoundary extends Component<
  { children: ReactNode },
  State
> {
  state: State = { hasError: false, error: null };

  static getDerivedStateFromError(error: Error): State {
    return { hasError: true, error };
  }

  render() {
    if (this.state.hasError) {
      return (
        <div className="min-h-screen bg-slate-950 flex items-center justify-center p-8">
          <div className="bg-slate-900 border border-rose-500/30 rounded-xl p-8 max-w-lg w-full">
            <h1 className="font-display text-2xl text-rose-400 mb-3">
              Something went wrong
            </h1>
            <p className="font-mono text-xs text-slate-500 mb-6 break-all">
              {this.state.error?.message}
            </p>
            <button
              onClick={() => window.location.reload()}
              className="bg-violet-600 hover:bg-violet-700 text-white
                         font-sans text-sm px-4 py-2 rounded-md"
            >
              Reload Page
            </button>
          </div>
        </div>
      );
    }
    return this.props.children;
  }
}
```

### 8.2 404 / Cross-Tenant Guard

When the backend returns a 404 for any project, document, rule, or report resource (either because it does not exist or belongs to another tenant — the backend intentionally returns the same status for both cases), the UI must:

1. **Not expose** the missing resource ID in any error message visible to the end user.
2. Render a generic `ResourceNotFoundPage` with a navigation link back to the dashboard.
3. Log the full error details to the console (or error monitoring service) for debugging without surfacing them to the user.

```typescript
// In Axios response interceptor (axiosInstance.ts)
if (error.response?.status === 404) {
  return Promise.reject(
    Object.assign(new Error('Resource not found.'), { status: 404 })
  );
}
```

### 8.3 Skeleton Loading Patterns

All data-fetching components render skeleton placeholders of matching dimensions while loading, preventing layout shift.

```
RulesPanel skeleton:   3× skeleton rule rows
                       Each: bg-slate-800 animate-pulse h-14 rounded-lg

Dashboard skeleton:    6× skeleton project cards
                       Each: bg-slate-900 animate-pulse h-44 rounded-xl

ConflictBoard loading: This state is never reached — the page stays in
                       ReportPending until polling completes.
```

---

## 9. Accessibility Standards

| Area | Requirement |
|---|---|
| **Focus management** | Focus moves to the modal panel's `h2` when a modal opens; returns to the trigger button on close. |
| **Keyboard navigation** | `Tab` / `Shift+Tab` cycle through all interactive elements. Drop zone activates on `Enter` / `Space`. |
| **ARIA labelling** | All icon-only buttons carry `aria-label`. Status badges use `role="status"` with `aria-live="polite"`. |
| **Color contrast** | All text pairings meet WCAG 2.1 AA (≥ 4.5:1 for normal text, ≥ 3:1 for large text). Violet-400 on Slate-900 passes at 5.4:1. Rose-400 on Slate-950 passes at 5.1:1. |
| **Reduced motion** | Polling animation (`animate-ping`) and upload progress are suppressed via `@media (prefers-reduced-motion: reduce)`. |
| **Form labelling** | All form fields have explicit `<label>` elements with correct `htmlFor` / `id` associations. |
| **Error messaging** | `role="alert"` on all inline error containers triggers immediate screen reader announcement. |

---

## 10. File & Folder Structure

```
src/
├── assets/                         ← SVG icons, static images
├── components/
│   ├── dashboard/
│   │   ├── AddProjectCard.tsx
│   │   ├── NewProjectModal.tsx
│   │   └── ProjectCard.tsx
│   ├── layout/
│   │   ├── RootLayout.tsx
│   │   ├── TopNav.tsx
│   │   └── PageSkeleton.tsx
│   ├── report/
│   │   ├── ConflictBoard.tsx
│   │   ├── ConflictCard.tsx
│   │   ├── NoConflictsState.tsx
│   │   ├── ReportFailed.tsx
│   │   └── ReportPending.tsx
│   ├── routing/
│   │   ├── ProtectedRoute.tsx
│   │   └── RouteErrorBoundary.tsx
│   ├── ui/
│   │   ├── Badge.tsx
│   │   ├── Button.tsx
│   │   ├── Input.tsx
│   │   ├── Modal.tsx
│   │   ├── Select.tsx
│   │   ├── Skeleton.tsx
│   │   ├── Textarea.tsx
│   │   └── Toast.tsx
│   └── workspace/
│       ├── AddRuleForm.tsx
│       ├── DocumentRow.tsx
│       ├── ManuscriptsPanel.tsx
│       ├── RuleItem.tsx
│       ├── RulesPanel.tsx
│       └── UploadProgress.tsx
├── contexts/
│   ├── AuthContext.tsx
│   └── ProjectContext.tsx
├── hooks/
│   ├── useReportPoller.ts          ← 2-second polling mechanism
│   ├── useDebounce.ts
│   └── useClickOutside.ts
├── pages/
│   ├── AuthPage.tsx
│   ├── DashboardPage.tsx
│   ├── NotFoundPage.tsx
│   ├── ReportPage.tsx
│   └── WorkspacePage.tsx
├── services/
│   ├── authService.ts
│   ├── axiosInstance.ts
│   ├── documentService.ts
│   ├── index.ts
│   ├── projectService.ts
│   ├── reportService.ts
│   └── ruleService.ts
├── types/
│   ├── api.ts                      ← All backend response shape types
│   └── auth.ts                     ← AuthTokenPayload, AuthState
├── utils/
│   ├── formatRelativeTime.ts
│   ├── tokenDecode.ts
│   └── cn.ts                       ← clsx/twMerge classname utility
├── index.css                       ← Tailwind directives + custom utilities
├── main.tsx
└── router.tsx
```

---

*Document produced by: Principal UI/UX Architecture*  
*Backend target: ACCP FastAPI prototype v1*  
*Design system: Obsidian Editorial — Tailwind CSS v4 dark mode*  
*Last updated: 2026*
```
