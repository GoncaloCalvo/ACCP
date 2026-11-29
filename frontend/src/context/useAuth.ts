// The context object and its hook live apart from the Provider component so
// the Provider file exports only a component (React Fast Refresh requirement).
import { createContext, useContext } from 'react';
import type { AuthState } from '../types/auth';

export interface AuthContextValue extends AuthState {
  login:  (token: string) => void;
  logout: () => void;
}

export const AuthContext = createContext<AuthContextValue | null>(null);

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error('useAuth must be used within AuthProvider');
  return ctx;
}
