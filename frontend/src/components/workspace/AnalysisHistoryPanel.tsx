import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { reportService } from '@services/reportService';
import { StatusDot, type StatusTone } from '@components/ui/StatusDot';
import { fullDate, timeAgo } from '@utils/time';
import type { ReportListItem } from '@/types/api';

const STATUS: Record<ReportListItem['status'], { tone: StatusTone; label: string }> = {
  COMPLETE: { tone: 'ok', label: 'Complete' },
  RUNNING: { tone: 'busy', label: 'Reading' },
  PENDING: { tone: 'busy', label: 'Queued' },
  FAILED: { tone: 'failed', label: 'Failed' },
};

/** Past analyses of this project's manuscripts, newest first. */
export function AnalysisHistoryPanel({ projectId }: { projectId: string }) {
  // Keyed by projectId in the parent, so the initial state is always "loading".
  const [state, setState] = useState<
    { kind: 'loading' } | { kind: 'ready'; items: ReportListItem[] } | { kind: 'error'; message: string }
  >({ kind: 'loading' });

  useEffect(() => {
    let cancelled = false;
    reportService
      .listForProject(projectId)
      .then((res) => {
        if (!cancelled) setState({ kind: 'ready', items: res.items });
      })
      .catch((err: unknown) => {
        if (!cancelled) setState({ kind: 'error', message: err instanceof Error ? err.message : 'Could not load reports.' });
      });
    return () => {
      cancelled = true;
    };
  }, [projectId]);

  return (
    <section aria-labelledby="reports-title">
      <p className="label m-0 mb-2 text-ink2">Marked up</p>
      <h2 id="reports-title" className="m-0 mb-5 font-serif text-[28px] font-medium leading-tight">
        Reports{' '}
        {state.kind === 'ready' && <span className="font-mono text-[13px] font-normal text-ink2">{state.items.length}</span>}
      </h2>

      {state.kind === 'loading' ? (
        <div aria-hidden="true" className="space-y-3 border-t border-line py-5">
          <div className="h-3.5 w-56 bg-line motion-safe:animate-pulse" />
          <div className="h-3 w-32 bg-line motion-safe:animate-pulse" />
        </div>
      ) : state.kind === 'error' ? (
        <p role="alert" className="m-0 border-t border-line py-6 font-serif text-[16px] italic text-ink2">
          The reports couldn’t be loaded. {state.message}
        </p>
      ) : state.items.length === 0 ? (
        <p className="m-0 border-t border-line py-6 font-serif text-[17px] italic text-ink2">
          No reports yet. Analyse a manuscript and its marked-up copy will appear here.
        </p>
      ) : (
        <ul className="m-0 list-none border-b border-line p-0">
          {state.items.map((item) => {
            const status = STATUS[item.status] ?? { tone: 'none' as const, label: item.status };
            return (
              <li key={item.report_id} className="border-t border-line">
                <Link
                  to={`/projects/${projectId}/reports/${item.report_id}`}
                  className="group grid gap-x-8 gap-y-2 py-4 text-ink no-underline md:grid-cols-[minmax(0,1fr)_9rem_8rem] md:items-center"
                >
                  <span className="truncate font-serif text-lg italic group-hover:text-redpen">
                    {item.target_document_title ?? 'Untitled manuscript'}
                  </span>
                  <span className="flex items-center gap-2.5 font-mono text-[13px]">
                    <StatusDot tone={status.tone} />
                    {status.label}
                  </span>
                  <span className="flex items-center gap-4 font-mono text-xs text-ink2 md:justify-end">
                    <time dateTime={item.created_at} title={fullDate(item.created_at)}>{timeAgo(item.created_at)}</time>
                    <span aria-hidden="true" className="hidden text-base group-hover:text-redpen md:inline">→</span>
                  </span>
                </Link>
              </li>
            );
          })}
        </ul>
      )}
    </section>
  );
}
