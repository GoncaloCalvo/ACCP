import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
  type ReactNode,
} from 'react';
import type { AuthState, AuthTokenPayload } from '../types/auth';

const TOKEN_STORAGE_KEY = 'accp_auth_token';

interface AuthContextValue extends AuthState {
  login:  (token: string) => void;
  logout: () => void;
}

const AuthContext = createContext<AuthContextValue | null>(null);

function decodeTokenPayload(token: string): AuthTokenPayload | null {
  try {
    const parts = token.split('.');
    const payloadB64 = parts[1];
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

export function AuthProvider({ children }: { children: ReactNode }) {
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

  const logout = useCallback(() => {
    localStorage.removeItem(TOKEN_STORAGE_KEY);
    setAuthState({ token: null, user: null, isLoggedIn: false });
    // Use location replace instead of navigate — AuthProvider renders outside RouterProvider
    window.location.replace('/auth');
  }, []);

  // Expiry watchdog: re-checks every 60 seconds and forces logout on expiry
  useEffect(() => {
    if (!authState.token) return;
    const interval = setInterval(() => {
      const payload = decodeTokenPayload(authState.token!);
      if (!payload || isTokenExpired(payload)) {
        logout();
      }
    }, 60_000);
    return () => clearInterval(interval);
  }, [authState.token, logout]);

  const login = useCallback((token: string) => {
    const payload = decodeTokenPayload(token);
    if (!payload) throw new Error('Invalid token received from server.');
    localStorage.setItem(TOKEN_STORAGE_KEY, token);
    setAuthState({ token, user: payload, isLoggedIn: true });
  }, []);

  const value = useMemo(
    () => ({ ...authState, login, logout }),
    [authState, login, logout],
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error('useAuth must be used within AuthProvider');
  return ctx;
}
