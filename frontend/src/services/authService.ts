import { axiosInstance } from './axiosInstance';

interface RegisterPayload {
  email: string;
  password: string;
  /** Shown in the top bar (JWT `name` claim). */
  displayName?: string;
}

interface LoginPayload {
  email: string;
  password: string;
}

interface TokenResponse {
  access_token: string;
  token_type: string;
}

export const authService = {
  async register(payload: RegisterPayload): Promise<void> {
    await axiosInstance.post('/auth/register', {
      email: payload.email,
      password: payload.password,
      display_name: payload.displayName,
    });
  },

  async login({ email, password }: LoginPayload): Promise<string> {
    // OAuth2 password flow requires application/x-www-form-urlencoded
    const form = new URLSearchParams();
    form.append('username', email);
    form.append('password', password);

    const { data } = await axiosInstance.post<TokenResponse>('/auth/token', form, {
      headers: { 'Content-Type': 'application/x-www-form-urlencoded' },
    });

    return data.access_token;
  },
};
