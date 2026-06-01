import { useEffect, useRef, useState } from 'react';
import { reportService } from '@services/reportService';
import type { Report } from '@/types/api';

interface ReportPollerResult {
  report: Report | null;
  status: Report['status'] | null;
  error: string | null;
  loading: boolean;
}

export function useReportPoller(reportId: string | null): ReportPollerResult {
  const [report, setReport] = useState<Report | null>(null);
  const [status, setStatus] = useState<Report['status'] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const intervalRef = useRef<ReturnType<typeof setInterval> | null>(null);

  useEffect(() => {
    if (!reportId) return;

    setLoading(true);
    setError(null);
    setReport(null);
    setStatus(null);

    const clear = () => {
      if (intervalRef.current !== null) {
        clearInterval(intervalRef.current);
        intervalRef.current = null;
      }
    };

    const poll = async () => {
      try {
        const data = await reportService.getDetails(reportId);
        setReport(data);
        setStatus(data.status);
        setLoading(false);
        if (data.status === 'COMPLETE' || data.status === 'FAILED') {
          clear();
        }
      } catch (err: unknown) {
        setError(err instanceof Error ? err.message : 'Polling failed.');
        setLoading(false);
        clear();
      }
    };

    // Assign interval before first poll so clear() inside poll() can find it
    intervalRef.current = setInterval(() => { void poll(); }, 2000);
    void poll();

    return clear;
  }, [reportId]);

  return { report, status, error, loading };
}
