import { createBrowserRouter, Navigate } from 'react-router-dom';
import ProtectedRoute from '@components/ProtectedRoute';
import { AuthRoute, DashboardRoute, ReportRoute, WorkspaceRoute } from './pages/routes';

export const router = createBrowserRouter([
  { path: '/auth', element: <AuthRoute /> },
  {
    element: <ProtectedRoute />,
    children: [
      { path: '/dashboard', element: <DashboardRoute /> },
      { path: '/projects/:project_id', element: <WorkspaceRoute /> },
      { path: '/projects/:project_id/reports/:report_id', element: <ReportRoute /> },
    ],
  },
  { path: '/', element: <Navigate to="/dashboard" replace /> },
  { path: '*', element: <Navigate to="/dashboard" replace /> },
]);
