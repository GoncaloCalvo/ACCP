import { lazy, Suspense } from 'react';
import { createBrowserRouter, Navigate } from 'react-router-dom';
import ProtectedRoute from '@components/ProtectedRoute';

const AuthPage = lazy(() => import('./pages/AuthPage'));
const DashboardPage = lazy(() => import('./pages/DashboardPage'));
const WorkspacePage = lazy(() => import('./pages/WorkspacePage'));
const ReportPage = lazy(() => import('./pages/ReportPage'));

// Shown while a page's code chunk loads: just the desk, with a pencil stroke.
const fallback = (
  <div className="flex h-screen items-center justify-center bg-desk" role="status" aria-label="Loading">
    <span aria-hidden="true" className="block h-0 w-24 origin-left animate-draw border-b-[1.5px] border-redpen motion-reduce:animate-none" />
  </div>
);

export const router = createBrowserRouter([
  {
    path: '/auth',
    element: <Suspense fallback={fallback}><AuthPage /></Suspense>,
  },
  {
    element: <ProtectedRoute />,
    children: [
      {
        path: '/dashboard',
        element: <Suspense fallback={fallback}><DashboardPage /></Suspense>,
      },
      {
        path: '/projects/:project_id',
        element: <Suspense fallback={fallback}><WorkspacePage /></Suspense>,
      },
      {
        path: '/projects/:project_id/reports/:report_id',
        element: <Suspense fallback={fallback}><ReportPage /></Suspense>,
      },
    ],
  },
  { path: '/', element: <Navigate to="/dashboard" replace /> },
  { path: '*', element: <Navigate to="/dashboard" replace /> },
]);
