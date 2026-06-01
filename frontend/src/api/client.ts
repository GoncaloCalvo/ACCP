import axios from 'axios';

const TOKEN_STORAGE_KEY = 'accp_auth_token';

export const axiosInstance = axios.create({
  baseURL: 'http://localhost:8000/api/v1',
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

// Normalise error responses; handle auth expiry and 404 guards
axiosInstance.interceptors.response.use(
  (response) => response,
  (error: unknown) => {
    if (axios.isAxiosError(error)) {
      if (error.response?.status === 401) {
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
          (error.response?.data as { detail?: string } | undefined)?.detail ??
            error.message ??
            'An unknown error occurred.',
        ),
      );
    }
    return Promise.reject(error);
  },
);
