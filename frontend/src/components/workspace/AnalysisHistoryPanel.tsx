import { useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { reportService } from '@services/reportService';
import type { ReportListItem } from '@/types/api';

// ── Status badge ─────────────────────────────────────────────────────────────

const STATUS_CLS: Record<ReportListItem['status'], string> = {
  COMPLETE: 'bg-emerald-500/10 text-emerald-400 border-emerald-500/20',
  FAILED: 'bg-rose-500/10 text-rose-400 border-rose-500/30',
  RUNNING: 'bg-violet-500/10 text-violet-400 border-violet-500/30',
  PENDING: 'bg-slate-700/40 text-slate-400 border-slate-600',
};

function StatusBadge({ status }: { status: ReportListItem['status'] }) {
  return (
    <span
      className={`font-mono text-[10px] uppercase tracking-wider px-2 py-0.5 rounded border shrink-0 ${STATUS_CLS[status]}`}
    >
      {status}
    </span>
  );
}

function formatDateTime(iso: string): string {
  return new Date(iso).toLocaleString(undefined, {
    month: 'short',
    day: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
    hour12: false,
  });
}

// ── History row ──────────────────────────────────────────────────────────────

function HistoryRow({ item, onOpen }: { item: ReportListItem; onOpen: () => void }) {
  return (
    <button
      type="button"
      onClick={onOpen}
      className="w-full bg-slate-900 border border-slate-800 rounded-xl px-5 py-4 flex items-center justify-between gap-4 hover:border-slate-700 hover:bg-slate-800/50 transition-colors text-left"
    >
      <div className="min-w-0">
        <p className="text-sm font-medium text-slate-100 truncate">
          {item.target_document_title ?? 'Untitled manuscript'}
        </p>
        <p className="text-xs text-slate-500 mt-0.5">{formatDateTime(item.created_at)}</p>
      </div>
      <div className="flex items-center gap-3 shrink-0">
        <StatusBadge status={item.status} />
        <span className="text-sm text-violet-400">→</span>
      </div>
    </button>
  );
}

// ── Panel ────────────────────────────────────────────────────────────────────

export function AnalysisHistoryPanel({ projectId }: { projectId: string }) {
  const [items, setItems] = useState<ReportListItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const navigate = useNavigate();

  useEffect(() => {
    let cancelled = false;
    setLoading(true);
    setError(null);

    reportService
      .listForProject(projectId)
      .then((res) => {
        if (!cancelled) setItems(res.items);
      })
      .catch((err: unknown) => {
        if (!cancelled) {
          setError(err instanceof Error ? err.message : 'Failed to load analysis history.');
        }
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });

    return () => {
      cancelled = true;
    };
  }, [projectId]);

  return (
    <div className="mt-10 pt-8 border-t border-slate-800">
      <div className="mb-4">
        <p className="text-[10px] text-slate-500 uppercase tracking-widest mb-1">
          Past Analyses
        </p>
        <h2 className="text-base font-semibold text-slate-100">Analysis History</h2>
      </div>

      {loading ? (
        <div className="space-y-3">
          {Array.from({ length: 3 }).map((_, i) => (
            <div key={i} className="h-16 bg-slate-900 border border-slate-800 rounded-xl animate-pulse" />
          ))}
        </div>
      ) : error ? (
        <div role="alert" className="px-4 py-3 bg-rose-500/10 border border-rose-500/30 rounded-lg">
          <p className="text-sm text-rose-400">{error}</p>
        </div>
      ) : items.length === 0 ? (
        <p className="text-sm text-slate-500 text-center py-6">
          No analyses run yet. Upload a manuscript and click “Analyze Continuity” to generate
          your first report.
        </p>
      ) : (
        <div className="space-y-3">
          {items.map((item) => (
            <HistoryRow
              key={item.report_id}
              item={item}
              onOpen={() => navigate(`/projects/${projectId}/reports/${item.report_id}`)}
            />
          ))}
        </div>
      )}
    </div>
  );
}
