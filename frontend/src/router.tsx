import { lazy, Suspense } from 'react';
import { createBrowserRouter, Navigate } from 'react-router-dom';
import ProtectedRoute from '@components/ProtectedRoute';

const AuthPage = lazy(() => import('./pages/AuthPage'));
const DashboardPage = lazy(() => import('./pages/DashboardPage'));
const WorkspacePage = lazy(() => import('./pages/WorkspacePage'));
const ReportPage = lazy(() => import('./pages/ReportPage'));

const fallback = (
  <div className="flex h-screen items-center justify-center text-slate-400">
    Loading…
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
