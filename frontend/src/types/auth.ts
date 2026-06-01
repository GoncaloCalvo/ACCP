export interface AuthTokenPayload {
  sub:       string;
  tenant_id: string;
  exp:       number;
}

export interface AuthState {
  token:      string | null;
  user:       AuthTokenPayload | null;
  isLoggedIn: boolean;
}
