export interface AuthTokenPayload {
  sub:        string;
  exp:        number;
  name?:      string;
  email?:     string;
  tenant_id?: string;
}

export interface AuthState {
  token:      string | null;
  user:       AuthTokenPayload | null;
  isLoggedIn: boolean;
}
