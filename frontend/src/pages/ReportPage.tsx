import { Link, useParams } from 'react-router-dom';
import { useReportPoller } from '@hooks/useReportPoller';
import type { ConflictCard, Report } from '@/types/api';

// ── Nav bar ────────────────────────────────────────────────────────────────────

function ReportNav({ projectId, reportId }: { projectId: string; reportId: string }) {
  return (
    <nav className="shrink-0 border-b border-slate-800 bg-slate-900/60 backdrop-blur-sm">
      <div className="px-6 h-14 flex items-center justify-between">
        <div className="flex items-center gap-2 text-sm min-w-0">
          <span className="font-semibold text-slate-100 shrink-0">ACCP</span>
          <span className="text-slate-700 shrink-0">›</span>
          <Link
            to={`/projects/${projectId}`}
            className="text-slate-400 hover:text-slate-200 transition-colors shrink-0"
          >
            Project
          </Link>
          <span className="text-slate-700 shrink-0">›</span>
          <span className="font-mono text-xs text-slate-300 truncate">
            Report {reportId.slice(0, 8)}…
          </span>
        </div>
        <Link
          to={`/projects/${projectId}`}
          className="shrink-0 text-xs text-slate-400 hover:text-slate-100 transition-colors px-3 py-1.5 rounded-md hover:bg-slate-800 ml-4"
        >
          ← Back to Workspace
        </Link>
      </div>
    </nav>
  );
}

// ── Pending state ──────────────────────────────────────────────────────────────

function ReportPending() {
  return (
    <div className="flex flex-col items-center justify-center py-32">
      <div className="relative w-16 h-16 mb-8">
        <div className="absolute inset-0 rounded-full border-2 border-violet-500/30 animate-ping" />
        <div className="relative w-full h-full rounded-full border-2 border-violet-500 flex items-center justify-center">
          <div className="w-2 h-2 rounded-full bg-violet-500 animate-pulse" />
        </div>
      </div>
      <h2 className="text-2xl font-semibold text-slate-100 mb-3">Analysing Manuscript</h2>
      <p className="text-sm text-slate-400 text-center max-w-sm leading-relaxed">
        Gemini is evaluating your manuscript against your narrative rules. This typically takes
        15–60 seconds.
      </p>
      <p className="font-mono text-xs text-slate-600 mt-6 animate-pulse">polling every 2s…</p>
    </div>
  );
}

// ── Failed state ───────────────────────────────────────────────────────────────

function ReportFailed({ error, projectId }: { error: string | null; projectId: string }) {
  return (
    <div className="flex flex-col items-center justify-center py-32 text-center">
      <div className="w-16 h-16 rounded-full bg-rose-500/10 border border-rose-500/30 flex items-center justify-center mb-6">
        <span className="text-2xl text-rose-400">✕</span>
      </div>
      <h2 className="text-xl font-semibold text-rose-400 mb-3">Analysis Failed</h2>
      {error && (
        <p className="text-sm text-slate-500 mb-6 font-mono max-w-sm break-all">{error}</p>
      )}
      <Link
        to={`/projects/${projectId}`}
        className="text-sm text-violet-400 hover:text-violet-300 transition-colors"
      >
        ← Return to Workspace
      </Link>
    </div>
  );
}

// ── Severity badge ─────────────────────────────────────────────────────────────

const SEVERITY_CLS: Record<ConflictCard['severity'], string> = {
  CRITICAL: 'bg-rose-500/30 text-rose-300 border-rose-500/50',
  HIGH: 'bg-rose-500/20 text-rose-400 border-rose-500/30',
  MEDIUM: 'bg-amber-500/20 text-amber-400 border-amber-500/30',
  LOW: 'bg-slate-700/50 text-slate-400 border-slate-600',
};

function SeverityBadge({ severity }: { severity: ConflictCard['severity'] }) {
  return (
    <span
      className={`font-mono text-[10px] uppercase tracking-wider px-2 py-0.5 rounded border ${SEVERITY_CLS[severity]}`}
    >
      {severity}
    </span>
  );
}

// ── Conflict card ──────────────────────────────────────────────────────────────

function ConflictCardView({ index, conflict }: { index: number; conflict: ConflictCard }) {
  return (
    <div className="bg-rose-500/10 border border-rose-500/30 rounded-xl overflow-hidden">
      {/* Card header */}
      <div className="px-6 py-3 border-b border-rose-500/20 flex items-center gap-3 flex-wrap">
        <span className="font-mono text-xs text-rose-400 font-semibold">CONFLICT #{index}</span>
        <SeverityBadge severity={conflict.severity} />
        <span className="font-mono text-[10px] text-slate-500 border border-slate-700 px-1.5 py-0.5 rounded uppercase tracking-wider">
          {conflict.conflict_type.replace(/_/g, ' ')}
        </span>
      </div>

      <div className="px-6 py-5 space-y-6">
        {/* Rule violated */}
        <div>
          <p className="text-[10px] text-slate-500 uppercase tracking-widest mb-2 font-semibold">
            Rule Violated
          </p>
          <code className="font-mono text-xs text-violet-300 bg-slate-800 px-2 py-1 rounded border border-slate-700 inline-block">
            {conflict.rule_key}
          </code>
        </div>

        {/* Offending passage */}
        <div>
          <p className="text-[10px] text-slate-500 uppercase tracking-widest mb-2 font-semibold flex items-center gap-2">
            Offending Passage
            {conflict.passage_verified === false && (
              <span
                title="This quote was not found in the draft. The model may have paraphrased or invented it — check the passage by hand."
                className="normal-case tracking-normal font-mono text-[10px] px-1.5 py-0.5 rounded border bg-amber-500/20 text-amber-400 border-amber-500/30"
              >
                ⚠ quote not found in draft
              </span>
            )}
          </p>
          <blockquote className="font-mono text-sm text-slate-200 bg-rose-950/20 border-l-2 border-rose-500 pl-4 py-3 pr-4 rounded-r-md leading-relaxed italic">
            "{conflict.offending_passage}"
          </blockquote>
          {conflict.offending_location && (
            <p className="text-xs text-slate-500 mt-2">↳ {conflict.offending_location}</p>
          )}
        </div>

        {/* Explanation */}
        <div>
          <p className="text-[10px] text-slate-500 uppercase tracking-widest mb-2 font-semibold">
            Explanation
          </p>
          <p className="text-sm text-slate-300 leading-relaxed">{conflict.explanation}</p>
        </div>

        {/* Suggested fix */}
        <div>
          <p className="text-[10px] text-slate-500 uppercase tracking-widest mb-2 font-semibold">
            Suggested Fix
          </p>
          <div className="bg-slate-800/50 border border-slate-700 rounded-lg px-4 py-3">
            <p className="text-sm text-slate-200 leading-relaxed">{conflict.suggested_fix}</p>
          </div>
        </div>
      </div>
    </div>
  );
}

// ── No conflicts empty state ───────────────────────────────────────────────────

function NoConflictsState() {
  return (
    <div className="flex flex-col items-center justify-center py-20 text-center">
      <div className="w-16 h-16 rounded-full bg-emerald-500/10 border border-emerald-500/20 flex items-center justify-center mb-6">
        <span className="text-2xl text-emerald-400">✓</span>
      </div>
      <h3 className="text-lg font-semibold text-slate-100 mb-2">No Conflicts Detected</h3>
      <p className="text-sm text-slate-500 max-w-xs leading-relaxed">
        Your manuscript is fully consistent with all defined narrative rules.
      </p>
    </div>
  );
}

// ── Conflict board ─────────────────────────────────────────────────────────────

function ConflictBoard({ report }: { report: Report }) {
  const conflicts = report.report?.conflicts ?? [];
  const rulesEvaluated = report.report?.rules_evaluated ?? 0;
  const summary = report.report?.summary;

  const formatDate = (iso?: string): string => {
    if (!iso) return '';
    return new Date(iso).toLocaleString(undefined, {
      month: 'short',
      day: 'numeric',
      hour: '2-digit',
      minute: '2-digit',
      hour12: false,
    });
  };

  return (
    <div>
      {/* Report header */}
      <div className="mb-8">
        <div className="flex items-start justify-between gap-4 flex-wrap">
          <div>
            <p className="text-[10px] text-slate-500 uppercase tracking-widest mb-1">
              Conflict Report
            </p>
            <h1 className="text-3xl font-semibold text-slate-100 tracking-tight">
              Analysis Complete
            </h1>
            <p className="text-sm text-slate-400 mt-1">
              Evaluated against {rulesEvaluated} rule{rulesEvaluated !== 1 ? 's' : ''}
              {report.completed_at ? ` · ${formatDate(report.completed_at)}` : ''}
            </p>
          </div>
          <div className="flex items-center gap-3 flex-wrap">
            <span className="bg-emerald-500/10 text-emerald-400 border border-emerald-500/20 font-mono text-xs px-3 py-1.5 rounded-full">
              ✓ COMPLETE
            </span>
            {conflicts.length > 0 && (
              <span className="bg-rose-500/20 text-rose-400 border border-rose-500/30 font-mono text-xs font-semibold px-3 py-1.5 rounded-full">
                {conflicts.length} Conflict{conflicts.length !== 1 ? 's' : ''}
              </span>
            )}
          </div>
        </div>

        {summary && (
          <div className="mt-4 p-4 bg-slate-900 border border-slate-800 rounded-lg">
            <p className="text-sm text-slate-300 leading-relaxed">{summary}</p>
          </div>
        )}
      </div>

      <div className="border-t border-slate-800 mb-8" />

      {conflicts.length === 0 ? (
        <NoConflictsState />
      ) : (
        <div className="space-y-6">
          {conflicts.map((conflict, i) => (
            <ConflictCardView key={i} index={i + 1} conflict={conflict} />
          ))}
        </div>
      )}
    </div>
  );
}

// ── Page ───────────────────────────────────────────────────────────────────────

export default function ReportPage() {
  const { project_id, report_id } = useParams<{ project_id: string; report_id: string }>();

  const { report, status, error } = useReportPoller(report_id ?? null);

  return (
    <div className="min-h-screen flex flex-col bg-slate-950">
      {project_id && report_id && <ReportNav projectId={project_id} reportId={report_id} />}

      <main className="flex-1 max-w-4xl mx-auto w-full px-6 py-10">
        {(status === null || status === 'PENDING' || status === 'RUNNING') && <ReportPending />}
        {status === 'FAILED' && <ReportFailed error={error} projectId={project_id ?? ''} />}
        {status === 'COMPLETE' && report && <ConflictBoard report={report} />}
      </main>
    </div>
  );
}
