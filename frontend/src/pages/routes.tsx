// Lazy-loaded page components, each wrapped in the shared loading fallback.
// Kept out of router.tsx so that file exports only the router object and this
// one exports only components (React Fast Refresh requirement).
import { lazy, Suspense } from 'react';

const AuthPage = lazy(() => import('./AuthPage'));
const DashboardPage = lazy(() => import('./DashboardPage'));
const WorkspacePage = lazy(() => import('./WorkspacePage'));
const ReportPage = lazy(() => import('./ReportPage'));

/** Shown while a page's code chunk loads: just the desk, with a pencil stroke. */
function PageLoading() {
  return (
    <div className="flex h-screen items-center justify-center bg-desk" role="status" aria-label="Loading">
      <span aria-hidden="true" className="block h-0 w-24 origin-left animate-draw border-b-[1.5px] border-redpen motion-reduce:animate-none" />
    </div>
  );
}

export function AuthRoute() {
  return <Suspense fallback={<PageLoading />}><AuthPage /></Suspense>;
}

export function DashboardRoute() {
  return <Suspense fallback={<PageLoading />}><DashboardPage /></Suspense>;
}

export function WorkspaceRoute() {
  return <Suspense fallback={<PageLoading />}><WorkspacePage /></Suspense>;
}

export function ReportRoute() {
  return <Suspense fallback={<PageLoading />}><ReportPage /></Suspense>;
}
