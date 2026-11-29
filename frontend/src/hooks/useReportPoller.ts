import { useEffect, useState } from 'react';
import { reportService } from '@services/reportService';
import type { Report } from '@/types/api';

interface ReportPollerResult {
  report: Report | null;
  status: Report['status'] | null;
  error: string | null;
  loading: boolean;
}

const POLL_INTERVAL_MS = 2000;

interface PollState {
  /** Which report this state belongs to. */
  id: string;
  report: Report | null;
  error: string | null;
}

/**
 * Polls GET /analyze/:id every 2s until the report is COMPLETE or FAILED (or a
 * request fails), then stops. Results are tagged with the report id, so when
 * `reportId` changes the previous report is ignored and "loading" is derived,
 * with no state reset inside the effect.
 */
export function useReportPoller(reportId: string | null): ReportPollerResult {
  const [state, setState] = useState<PollState | null>(null);

  useEffect(() => {
    if (!reportId) return;
    let stopped = false;
    // A function declaration (hoisted) so poll() can call it; it only ever runs
    // after `timer` below is initialised, because poll() awaits before stopping.
    function stop() {
      stopped = true;
      clearInterval(timer);
    }

    const poll = async () => {
      try {
        const data = await reportService.getDetails(reportId);
        if (stopped) return;
        setState({ id: reportId, report: data, error: null });
        if (data.status === 'COMPLETE' || data.status === 'FAILED') stop();
      } catch (err: unknown) {
        if (stopped) return;
        const error = err instanceof Error ? err.message : 'Polling failed.';
        setState((prev) => ({ id: reportId, report: prev?.id === reportId ? prev.report : null, error }));
        stop();
      }
    };

    const timer = setInterval(() => void poll(), POLL_INTERVAL_MS);
    void poll();
    return stop;
  }, [reportId]);

  const current = state && state.id === reportId ? state : null;
  return {
    report: current?.report ?? null,
    status: current?.report?.status ?? null,
    error: current?.error ?? null,
    loading: reportId !== null && current === null,
  };
}
