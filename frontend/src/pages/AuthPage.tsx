import { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { useAuth } from '@contexts/AuthContext';
import { authService } from '@services/authService';

type AuthMode = 'login' | 'register';

const INPUT_CLS =
  'w-full bg-slate-800 border border-slate-700 text-slate-100 placeholder:text-slate-500 ' +
  'text-sm rounded-md px-3 py-2 focus:outline-none focus:ring-1 focus:ring-violet-500 ' +
  'focus:border-violet-500 transition-colors disabled:opacity-50 disabled:cursor-not-allowed';

export default function AuthPage() {
  const [mode, setMode] = useState<AuthMode>('login');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [tenant, setTenant] = useState('');
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  const { login } = useAuth();
  const navigate = useNavigate();

  const switchMode = (m: AuthMode) => {
    setMode(m);
    setError(null);
  };

  const handleSubmit = async () => {
    setError(null);
    setLoading(true);
    try {
      if (mode === 'register') {
        await authService.register({ email, password, tenantName: tenant || undefined });
      }
      const token = await authService.login({ email, password });
      login(token);
      navigate('/dashboard');
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : 'Authentication failed.');
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="min-h-screen bg-slate-950 flex items-center justify-center px-4">
      <div className="w-full max-w-md">
        {/* Brand */}
        <div className="text-center mb-8">
          <h1 className="text-4xl font-semibold text-slate-100 tracking-tight mb-2">ACCP</h1>
          <p className="text-sm text-slate-400">Narrative Continuity Processor</p>
        </div>

        {/* Card */}
        <div className="bg-slate-900 border border-slate-800 rounded-xl p-8">
          {/* Mode tabs */}
          <div className="flex border-b border-slate-800 mb-6">
            {(['login', 'register'] as AuthMode[]).map((m) => (
              <button
                key={m}
                type="button"
                onClick={() => switchMode(m)}
                className={[
                  'pb-3 mr-6 text-sm font-medium transition-colors border-b-2 -mb-px',
                  mode === m
                    ? 'text-violet-400 border-violet-500'
                    : 'text-slate-500 border-transparent hover:text-slate-300',
                ].join(' ')}
              >
                {m === 'login' ? 'Sign In' : 'Register'}
              </button>
            ))}
          </div>

          {/* Form */}
          <form
            onSubmit={(e) => {
              e.preventDefault();
              void handleSubmit();
            }}
            noValidate
          >
            <div className="space-y-4">
              <div>
                <label
                  htmlFor="auth-email"
                  className="block text-xs font-medium text-slate-400 mb-1.5"
                >
                  Email Address
                </label>
                <input
                  id="auth-email"
                  type="email"
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  placeholder="you@domain.com"
                  className={INPUT_CLS}
                  disabled={loading}
                  autoComplete="email"
                />
              </div>

              <div>
                <label
                  htmlFor="auth-password"
                  className="block text-xs font-medium text-slate-400 mb-1.5"
                >
                  Password
                </label>
                <input
                  id="auth-password"
                  type="password"
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  placeholder="••••••••"
                  className={INPUT_CLS}
                  disabled={loading}
                  autoComplete={mode === 'login' ? 'current-password' : 'new-password'}
                />
              </div>

              {mode === 'register' && (
                <div>
                  <label
                    htmlFor="auth-tenant"
                    className="block text-xs font-medium text-slate-400 mb-1.5"
                  >
                    Organisation{' '}
                    <span className="font-normal text-slate-600">(optional)</span>
                  </label>
                  <input
                    id="auth-tenant"
                    type="text"
                    value={tenant}
                    onChange={(e) => setTenant(e.target.value)}
                    placeholder="My Studio"
                    className={INPUT_CLS}
                    disabled={loading}
                  />
                </div>
              )}
            </div>

            {error && (
              <div role="alert" className="mt-4">
                <p className="text-sm text-rose-400">{error}</p>
              </div>
            )}

            <button
              type="submit"
              disabled={loading || !email || !password}
              className="mt-6 w-full h-10 bg-violet-600 hover:bg-violet-700 disabled:opacity-50 disabled:cursor-not-allowed text-white text-sm font-medium rounded-md transition-colors focus:outline-none focus:ring-2 focus:ring-violet-500 focus:ring-offset-2 focus:ring-offset-slate-900"
            >
              {loading
                ? 'Authenticating…'
                : mode === 'login'
                  ? 'Sign In'
                  : 'Create Account'}
            </button>
          </form>
        </div>
      </div>
    </div>
  );
}
