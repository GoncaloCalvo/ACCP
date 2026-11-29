import { useState, type FormEvent } from 'react';
import { useNavigate } from 'react-router-dom';
import { useAuth } from '@contexts/AuthContext';
import { authService } from '@services/authService';
import { Caret } from '@components/report/MarginNote';

type AuthMode = 'login' | 'register';

// Mirrors app/schemas/user.py: bcrypt's limit is in BYTES, not characters.
const MIN_PASSWORD_CHARS = 8;
const MAX_PASSWORD_BYTES = 72;

function passwordProblem(password: string): string | null {
  if (password.length < MIN_PASSWORD_CHARS) return `At least ${MIN_PASSWORD_CHARS} characters.`;
  if (new TextEncoder().encode(password).length > MAX_PASSWORD_BYTES) return 'That’s too long (72 bytes at most).';
  return null;
}

/** A marked-up sentence: what the product does, shown rather than described. */
function Specimen() {
  return (
    <figure aria-label="Example of a continuity mark" className="m-0 mt-14 max-w-[560px] border-t border-line pt-8">
      <p className="m-0 font-serif text-[19px] leading-[1.75] text-ink">
        At the fourth cairn the mule balked.{' '}
        <span className="bg-redpen/[0.17] underline decoration-redpen decoration-double decoration-1 underline-offset-[5px] [text-decoration-skip-ink:none]">
          Maren drew the knife with her left hand
        </span>
        <span aria-hidden="true" className="mx-1 inline-flex h-5 w-5 items-center justify-center rounded-full bg-redpen align-[0.4em] font-mono text-[11px] font-medium leading-none text-sheet">
          1
        </span>{' '}
        and cut the cord in one stroke.
      </p>
      <figcaption className="mt-5 grid gap-1.5 border-l border-line pl-5 font-serif text-[15px] leading-normal">
        <span className="label text-redpen">Critical · Direct contradiction</span>
        <span className="italic text-ink2">
          <span className="mr-1.5 font-mono text-[11px] not-italic text-ink">CT-003</span>
          Maren Vell lost her left hand at the siege of Calder.
        </span>
        <span className="italic text-bluepen">
          <Caret className="mr-1.5" />
          Maren pinned the cord under her boot and cut it with her right hand.
        </span>
      </figcaption>
    </figure>
  );
}

export default function AuthPage() {
  const [mode, setMode] = useState<AuthMode>('login');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [displayName, setDisplayName] = useState('');
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  const { login } = useAuth();
  const navigate = useNavigate();

  const registering = mode === 'register';
  const pwProblem = registering && password ? passwordProblem(password) : null;
  const canSubmit = email.trim() !== '' && password !== '' && !(registering && passwordProblem(password));

  const switchMode = (m: AuthMode) => {
    setMode(m);
    setError(null);
  };

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    if (!canSubmit) return;
    setError(null);
    setLoading(true);
    try {
      if (registering) {
        await authService.register({ email, password, displayName: displayName.trim() || undefined });
      }
      login(await authService.login({ email, password }));
      navigate('/dashboard');
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : 'That didn’t work. Check your details and try again.');
    } finally {
      setLoading(false);
    }
  };

  const tab = (m: AuthMode, label: string) => (
    <button
      type="button"
      onClick={() => switchMode(m)}
      aria-pressed={mode === m}
      className={[
        'label -mb-px min-h-[44px] cursor-pointer border-b-[1.5px] bg-transparent px-0 pb-1 pt-0',
        mode === m ? 'border-redpen text-ink' : 'border-transparent text-ink2 hover:text-ink',
      ].join(' ')}
    >
      {label}
    </button>
  );

  return (
    <div className="min-h-screen bg-desk text-ink">
      <main className="mx-auto grid max-w-[1200px] items-center gap-x-20 gap-y-14 px-4 py-14 sm:px-10 lg:min-h-screen lg:grid-cols-[minmax(0,1fr)_420px] lg:py-20">
        <section>
          <p className="m-0 font-serif text-[22px] font-semibold tracking-[-0.01em]">ACCP</p>
          <p className="label m-0 mt-10 text-redpen">Continuity desk</p>
          <h1 className="m-0 mt-4 max-w-[620px] font-serif text-[40px] font-medium leading-[1.05] tracking-[-0.02em] [text-wrap:balance] sm:text-[56px]">
            Every world has rules. Your drafts should keep them.
          </h1>
          <p className="m-0 mt-6 max-w-[560px] font-serif text-[20px] italic leading-normal text-ink2">
            Write down your canon, add a chapter, and get it back marked up the way a copy editor
            would: each contradiction underlined, with the rule it breaks and a fix in the margin.
          </p>
          <Specimen />
        </section>

        <section aria-label={registering ? 'Create an account' : 'Sign in'} className="border border-edge bg-sheet p-7 shadow-stack sm:p-9">
          <div className="mb-8 flex gap-6 border-b border-line">
            {tab('login', 'Sign in')}
            {tab('register', 'Create account')}
          </div>

          <form onSubmit={(e) => void handleSubmit(e)} noValidate>
            {registering && (
              <>
                <label htmlFor="auth-name" className="label mb-2 block text-ink2">
                  Your name <span className="normal-case tracking-normal">(optional)</span>
                </label>
                <input
                  id="auth-name"
                  type="text"
                  value={displayName}
                  onChange={(e) => setDisplayName(e.target.value)}
                  placeholder="How you sign your drafts"
                  className="field mb-5"
                  disabled={loading}
                  autoComplete="name"
                />
              </>
            )}

            <label htmlFor="auth-email" className="label mb-2 block text-ink2">Email</label>
            <input
              id="auth-email"
              type="email"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              placeholder="you@example.com"
              className="field"
              disabled={loading}
              autoComplete="email"
            />

            <label htmlFor="auth-password" className="label mb-2 mt-5 block text-ink2">Password</label>
            <input
              id="auth-password"
              type="password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              className={`field ${pwProblem ? 'border-redpen' : ''}`}
              disabled={loading}
              autoComplete={registering ? 'new-password' : 'current-password'}
              aria-invalid={pwProblem !== null}
              aria-describedby={registering ? 'auth-password-hint' : undefined}
            />
            {registering && (
              <p id="auth-password-hint" className={`m-0 mt-1.5 font-mono text-xs ${pwProblem ? 'text-redpen' : 'text-ink2'}`}>
                {pwProblem ?? `At least ${MIN_PASSWORD_CHARS} characters.`}
              </p>
            )}

            {error && (
              <p role="alert" className="m-0 mt-5 font-mono text-xs leading-relaxed text-redpen">
                {error}
              </p>
            )}

            <button type="submit" className="btn-solid mt-8 w-full justify-center" disabled={loading || !canSubmit}>
              {loading ? (registering ? 'Creating account…' : 'Signing in…') : registering ? 'Create account' : 'Sign in'}
            </button>
          </form>
        </section>
      </main>
    </div>
  );
}
