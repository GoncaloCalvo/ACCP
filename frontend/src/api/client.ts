import axios from 'axios';

const TOKEN_STORAGE_KEY = 'accp_auth_token';

export const axiosInstance = axios.create({
  // Relative by default: the Vite dev server proxies /api to the backend
  // (localhost:8000, or api:8000 under docker compose). Set VITE_API_BASE_URL
  // at build time when the SPA and the API are served from different origins.
  baseURL: import.meta.env.VITE_API_BASE_URL ?? '/api/v1',
  timeout: 30_000,
});

// Inject Bearer token on every outbound request
axiosInstance.interceptors.request.use((config) => {
  const token = localStorage.getItem(TOKEN_STORAGE_KEY);
  if (token) {
    config.headers.Authorization = `Bearer ${token}`;
  }
  return config;
});

/**
 * FastAPI's `detail` is a string for HTTPException but a list of
 * `{loc, msg, type}` objects for a 422 validation error. Turn either into one
 * readable sentence (passing the list to `new Error` gave "[object Object]").
 */
function detailMessage(detail: unknown): string | null {
  if (typeof detail === 'string') return detail;
  if (Array.isArray(detail)) {
    const msgs = detail
      .map((d) => (d && typeof d === 'object' && 'msg' in d ? String((d as { msg: unknown }).msg) : null))
      .filter((m): m is string => Boolean(m))
      .map((m) => m.replace(/^Value error, /, ''));
    return msgs.length ? msgs.join(' ') : null;
  }
  return null;
}

// Normalise error responses; handle auth expiry and 404 guards
axiosInstance.interceptors.response.use(
  (response) => response,
  (error: unknown) => {
    if (axios.isAxiosError(error)) {
      // An expired session anywhere sends you to sign in — but a 401 from the
      // auth endpoints themselves is just a wrong password: let the form show it.
      const isAuthCall = error.config?.url?.startsWith('/auth/') ?? false;
      if (error.response?.status === 401 && !isAuthCall) {
        localStorage.removeItem(TOKEN_STORAGE_KEY);
        window.location.href = '/auth';
      }
      if (error.response?.status === 404) {
        return Promise.reject(
          Object.assign(new Error('Resource not found.'), { status: 404 }),
        );
      }
      return Promise.reject(
        new Error(
          detailMessage((error.response?.data as { detail?: unknown } | undefined)?.detail) ??
            error.message ??
            'An unknown error occurred.',
        ),
      );
    }
    return Promise.reject(error);
  },
);
