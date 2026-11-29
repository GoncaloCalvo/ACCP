import { Navigate, Outlet } from 'react-router-dom';
import { useAuth } from '@contexts/useAuth';

export default function ProtectedRoute() {
  const { isLoggedIn } = useAuth();
  return isLoggedIn ? <Outlet /> : <Navigate to="/auth" replace />;
}
