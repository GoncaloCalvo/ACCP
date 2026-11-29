import { Fragment } from 'react';
import { Link } from 'react-router-dom';
import { useAuth } from '@contexts/AuthContext';

export interface Crumb {
  label: string;
  /** Omit for the current page. */
  to?: string;
}

/** The app's header: wordmark, breadcrumb trail, account. */
export function TopBar({ crumbs }: { crumbs: Crumb[] }) {
  const { user, logout } = useAuth();
  return (
    <header className="border-b border-line">
      <div className="mx-auto flex min-h-16 max-w-[1200px] flex-wrap items-center justify-between gap-x-7 gap-y-3 px-4 py-3 sm:px-10">
        <div className="flex flex-wrap items-baseline gap-x-5 gap-y-2">
          <Link to="/dashboard" className="font-serif text-[22px] font-semibold tracking-[-0.01em] text-ink no-underline">
            ACCP
          </Link>
          <nav aria-label="Breadcrumb" className="flex flex-wrap gap-x-2.5 font-mono text-xs text-ink2">
            {crumbs.map((c, i) => (
              <Fragment key={`${c.label}-${i}`}>
                {i > 0 && <span aria-hidden="true">/</span>}
                {c.to ? (
                  <Link to={c.to} className="text-ink2 hover:text-redpen">{c.label}</Link>
                ) : (
                  <span className="text-ink" aria-current="page">{c.label}</span>
                )}
              </Fragment>
            ))}
          </nav>
        </div>
        <div className="flex items-center gap-5 font-mono text-xs text-ink2">
          <span className="hidden sm:inline">{user?.name ?? user?.email ?? ''}</span>
          <button type="button" className="text-action" onClick={logout}>Log out</button>
        </div>
      </div>
    </header>
  );
}
