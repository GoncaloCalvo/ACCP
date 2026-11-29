import { useCallback, useEffect, useMemo, useState } from 'react';
import { Link, useNavigate, useParams } from 'react-router-dom';
import { useProject } from '@contexts/ProjectContext';
import { useReportPoller } from '@hooks/useReportPoller';
import { documentService } from '@services/documentService';
import { reportService } from '@services/reportService';
import { locatePassages, splitParagraphs } from '@utils/locatePassages';
import { TopBar } from '@components/layout/TopBar';
import { ManuscriptSheet } from '@components/report/ManuscriptSheet';
import { Caret, MarginNote, type MarkHandlers } from '@components/report/MarginNote';
import { SEVERITIES, SEVERITY_LABEL, SEVERITY_RANK, SWATCH, type Mark } from '@components/report/marks';
import type { Report, ReportPayload } from '@/types/api';

// ── Helpers ────────────────────────────────────────────────────────────────────

const formatDate = (iso?: string | null): string =>
  iso
    ? new Date(iso).toLocaleString(undefined, {
        day: 'numeric',
        month: 'short',
        year: 'numeric',
        hour: '2-digit',
        minute: '2-digit',
        hour12: false,
      })
    : '';

/**
 * Reports written before structured output (MDD v1.8.0) stored warnings and
 * suggestions as plain strings; current ones store objects. Read both.
 */
function normalizePayload(raw: ReportPayload): ReportPayload {
  const warnings = (raw.warnings ?? []).map((w) =>
    typeof w === 'string'
      ? { severity: 'WARNING' as const, conflict_type: 'QUERY', description: w }
      : w,
  );
  const suggestions = (raw.suggestions ?? []).map((s) =>
    typeof s === 'string' ? { type: 'ENRICHMENT' as const, description: s } : s,
  );
  return {
    ...raw,
    conflicts: raw.conflicts ?? [],
    warnings,
    suggestions,
    rules_evaluated: raw.rules_evaluated ?? 0,
  };
}

const plural = (n: number, word: string) => `${n} ${word}${n === 1 ? '' : 's'}`;

/** Stet (dismissed) marks, remembered per report in this browser only.
 *  The caller keys its component by report id, so `key` is fixed per mount. */
function useStet(reportId: string) {
  const key = `accp:stet:${reportId}`;
  const [ids, setIds] = useState<Set<number>>(() => {
    try {
      const raw = localStorage.getItem(key);
      return new Set(raw ? (JSON.parse(raw) as number[]) : []);
    } catch {
      return new Set();
    }
  });

  const toggle = useCallback(
    (id: number) => {
      setIds((prev) => {
        const next = new Set(prev);
        if (next.has(id)) next.delete(id);
        else next.add(id);
        try {
          localStorage.setItem(key, JSON.stringify([...next]));
        } catch {
          /* storage unavailable: keep it for this visit only */
        }
        return next;
      });
    },
    [key],
  );

  return [ids, toggle] as const;
}

type TextState =
  | { kind: 'loading' }
  | { kind: 'ready'; text: string }
  | { kind: 'missing' };

// ── Re-run ─────────────────────────────────────────────────────────────────────

function useRerun(report: Report | null) {
  const navigate = useNavigate();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const rerun = useCallback(async () => {
    if (!report) return;
    setBusy(true);
    setError(null);
    try {
      const { report_id } = await reportService.enqueue({
        project_id: report.project_id,
        document_id: report.document_id,
        version_id: report.version_id,
      });
      navigate(`/projects/${report.project_id}/reports/${report_id}`);
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : 'Could not start a new analysis.');
    } finally {
      setBusy(false);
    }
  }, [report, navigate]);

  return { rerun, busy, error };
}

// ── Waiting / failed ───────────────────────────────────────────────────────────

function ReportWaiting({ report }: { report: Report | null }) {
  const running = report?.status === 'RUNNING';
  return (
    <section className="mx-auto max-w-[1200px] px-4 pb-24 pt-16 sm:px-10" aria-live="polite">
      <p className="label mb-[18px] text-redpen">Continuity report</p>
      <h1 className="m-0 font-serif text-[40px] font-medium leading-[1.05] tracking-[-0.02em] sm:text-[56px]">
        Reading the draft
      </h1>
      <p className="mt-6 max-w-[620px] font-serif text-[22px] italic leading-normal text-ink">
        {report ? `Checking “${report.document_title}” against your rules.` : 'Checking the draft against your rules.'}{' '}
        This usually takes 15 to 60 seconds. The page updates on its own.
      </p>
      <div className="mt-10 flex items-center gap-4">
        <span aria-hidden="true" className="block h-0 w-40 origin-left animate-draw border-b-[1.5px] border-redpen motion-reduce:animate-none" />
        <span className="label text-ink2">{running ? 'Reading' : 'Queued'}</span>
      </div>
    </section>
  );
}

function ReportFailed({ report, error }: { report: Report | null; error: string | null }) {
  const { rerun, busy, error: rerunError } = useRerun(report);
  return (
    <section className="mx-auto max-w-[1200px] px-4 pb-24 pt-16 sm:px-10">
      <p className="label mb-[18px] text-redpen">Analysis failed</p>
      <h1 className="m-0 font-serif text-[40px] font-medium leading-[1.05] tracking-[-0.02em] sm:text-[56px]">
        The read didn’t finish
      </h1>
      <p className="mt-6 max-w-[620px] font-serif text-[22px] italic leading-normal">
        Nothing was marked on this draft. You can run it again. If it keeps failing, check that the
        worker is running and the Gemini key is set.
      </p>
      {error && <p className="mt-4 font-mono text-xs text-ink2">{error}</p>}
      <div className="mt-10 flex flex-wrap gap-3">
        {report && (
          <Link to={`/projects/${report.project_id}`} className="btn">Back to workspace</Link>
        )}
        {report && (
          <button type="button" className="btn-solid" onClick={() => void rerun()} disabled={busy}>
            {busy ? 'Starting…' : 'Run again'}
          </button>
        )}
      </div>
      {rerunError && <p role="alert" className="mt-4 font-mono text-xs text-redpen">{rerunError}</p>}
    </section>
  );
}

// ── Complete ───────────────────────────────────────────────────────────────────

function Tally({ payload, marks }: { payload: ReportPayload; marks: Mark[] }) {
  const count = (s: (typeof SEVERITIES)[number]) => marks.filter((m) => m.conflict.severity === s).length;
  const row = 'grid min-h-[34px] grid-cols-[40px_minmax(0,1fr)_auto] items-center gap-3 border-t border-line font-mono text-[13px]';
  return (
    <div aria-label="Marks by severity">
      <p className="label mb-2.5 text-ink2">This draft</p>
      {SEVERITIES.map((s) => {
        const n = count(s);
        return (
          <div key={s} className={`${row} ${n === 0 ? 'text-ink2' : 'text-ink'}`}>
            <span aria-hidden="true" className={`block w-[30px] border-redpen ${SWATCH[s]}`} />
            <span>{SEVERITY_LABEL[s]}</span>
            <span>{n}</span>
          </div>
        );
      })}
      <div className={row}>
        <span className="font-medium">AQ</span>
        <span>Author queries</span>
        <span>{payload.warnings.length}</span>
      </div>
      <div className={`${row} border-b`}>
        <Caret className="text-[18px] text-bluepen" />
        <span>For the rulebook</span>
        <span>{payload.suggestions.length}</span>
      </div>
    </div>
  );
}

function ReportHeader({
  report,
  payload,
  marks,
  onJump,
}: {
  report: Report;
  payload: ReportPayload;
  marks: Mark[];
  onJump: (mark: Mark) => void;
}) {
  const worst = [...marks].sort(
    (a, b) => SEVERITY_RANK[a.conflict.severity] - SEVERITY_RANK[b.conflict.severity] || a.id - b.id,
  )[0];

  return (
    <section className="mx-auto max-w-[1200px] px-4 pb-14 pt-16 sm:px-10">
      <div className="grid items-end gap-x-16 gap-y-10 lg:grid-cols-[minmax(0,1fr)_300px]">
        <div>
          <p className="label mb-[18px] text-redpen">Continuity report</p>
          <h1 className="m-0 font-serif text-[40px] font-medium leading-[1.02] tracking-[-0.02em] [text-wrap:balance] sm:text-[56px]">
            {report.document_title}
          </h1>
          <p className="mt-[18px] font-mono text-[13px] leading-relaxed text-ink2">
            Draft v{report.version_number} · read against {plural(payload.rules_evaluated, 'rule')}
            {report.completed_at ? ` · ${formatDate(report.completed_at)}` : ''}
          </p>
          <div className="mt-10 max-w-[640px]">
            <p className="label mb-2.5 text-ink2">Editor’s note</p>
            <p className="m-0 font-serif text-[22px] italic leading-normal [text-wrap:pretty]">
              {payload.summary}
            </p>
            {worst && (
              <button
                type="button"
                onClick={() => onJump(worst)}
                className="mt-2 inline-flex min-h-[44px] cursor-pointer items-center bg-transparent p-0 font-mono text-xs font-medium uppercase tracking-[0.08em] text-redpen underline underline-offset-[5px]"
              >
                {worst.conflict.severity === 'CRITICAL' ? 'Go to the critical mark' : `Go to mark ${worst.id}`} →
              </button>
            )}
          </div>
        </div>
        <Tally payload={payload} marks={marks} />
      </div>
    </section>
  );
}

function Sheet({
  report,
  textState,
  paragraphs,
  marks,
  handlers,
}: {
  report: Report;
  textState: TextState;
  paragraphs: ReturnType<typeof splitParagraphs>;
  marks: Mark[];
  handlers: MarkHandlers;
}) {
  const unplaced = marks.filter((m) => m.range === null);
  const hasText = textState.kind === 'ready';

  return (
    <div className="mx-auto max-w-[1200px] px-4 sm:px-10">
      <article
        aria-label="Manuscript with continuity marks"
        className="relative border border-edge bg-sheet px-5 py-10 sm:px-7 sm:shadow-stack xl:py-[72px] xl:pl-[112px] xl:pr-14"
      >
        <span
          aria-hidden="true"
          className="absolute right-5 top-5 -rotate-3 border-[1.5px] border-redpen px-[9px] pb-1 pt-[5px] font-mono text-[11px] font-medium leading-none tracking-[0.14em] text-redpen sm:right-9 sm:top-7"
        >
          {marks.length === 0 ? 'CLEAN COPY' : `DRAFT V${report.version_number}`}
        </span>

        <p className="label mb-10 text-ink2">
          {hasText ? `The text as analysed · ${plural(paragraphs.length, 'paragraph')}` : 'Manuscript'}
        </p>

        {textState.kind === 'loading' && (
          <p className="font-serif text-lg italic text-ink2">Laying out the manuscript…</p>
        )}
        {textState.kind === 'missing' && (
          <p className="max-w-[620px] font-serif text-lg italic text-ink2">
            The manuscript text couldn’t be loaded, so the marks are listed below without their place
            in the text.
          </p>
        )}
        {hasText && (
          <ManuscriptSheet text={textState.text} paragraphs={paragraphs} marks={marks} handlers={handlers} />
        )}

        {unplaced.length > 0 && textState.kind !== 'loading' && (
          <section
            aria-labelledby="unplaced-title"
            className="clear-both mt-10 max-w-[620px] border-t border-dashed border-faint pt-10"
          >
            <p id="unplaced-title" className="label mb-2 text-redpen">
              {hasText ? 'Not found in this draft' : 'Marks'}
            </p>
            {hasText && (
              <p className="mb-4 font-serif text-[17px] italic leading-normal text-ink2">
                The analysis quoted {unplaced.length === 1 ? 'a line that doesn’t' : 'lines that don’t'}{' '}
                appear word for word in the draft. It may be a paraphrase, so check by hand before
                changing anything.
              </p>
            )}
            {unplaced.map((m) => (
              <MarginNote key={m.id} mark={m} handlers={handlers} variant="list" />
            ))}
          </section>
        )}
      </article>
    </div>
  );
}

function QueriesAndRulebook({ payload }: { payload: ReportPayload }) {
  if (payload.warnings.length === 0 && payload.suggestions.length === 0) return null;
  const item = 'grid grid-cols-[56px_minmax(0,1fr)] gap-x-4 gap-y-1 border-t border-line py-[18px] last:border-b';
  return (
    <section className="mx-auto grid max-w-[1200px] gap-x-16 gap-y-12 px-4 pt-[72px] sm:px-10 lg:grid-cols-2">
      {payload.warnings.length > 0 && (
        <div>
          <h2 className="label mb-1.5 text-xs text-ink">Author queries</h2>
          <p className="mb-[18px] text-[17px] italic text-ink2">Not rule conflicts. Things an editor would ask about.</p>
          {payload.warnings.map((w, i) => (
            <div key={i} className={item}>
              <span className="font-mono text-[13px] font-medium leading-relaxed">AQ {i + 1}</span>
              <div>
                <p className="label mb-1.5 text-ink2">
                  {w.conflict_type.replace(/_/g, ' ').toLowerCase()}
                  {w.offending_location ? ` · ${w.offending_location}` : ''}
                </p>
                <p className="m-0 text-[17px] leading-relaxed">{w.description}</p>
              </div>
            </div>
          ))}
        </div>
      )}
      {payload.suggestions.length > 0 && (
        <div>
          <h2 className="label mb-1.5 text-xs text-bluepen">For the rulebook</h2>
          <p className="mb-[18px] text-[17px] italic text-ink2">Rules this draft suggests you write down.</p>
          {payload.suggestions.map((s, i) => (
            <div key={i} className={item}>
              <Caret className="mt-1.5 text-[20px] text-bluepen" />
              <div>
                <p className="label mb-1.5 text-bluepen">{s.type.replace(/_/g, ' ').toLowerCase()}</p>
                <p className="m-0 text-[17px] leading-relaxed">{s.description}</p>
              </div>
            </div>
          ))}
        </div>
      )}
    </section>
  );
}

function ReportFooter({ report, payload }: { report: Report; payload: ReportPayload }) {
  const { rerun, busy, error } = useRerun(report);
  return (
    <footer className="mx-auto max-w-[1200px] px-4 pt-[72px] sm:px-10">
      <div className="flex flex-wrap items-center justify-between gap-x-6 gap-y-4 border-t border-ink2 pt-5">
        <p className="m-0 font-mono text-xs leading-relaxed text-ink2">
          {plural(payload.rules_evaluated, 'rule')} evaluated
          {report.completed_at ? ` · finished ${formatDate(report.completed_at)}` : ''}
        </p>
        <div className="flex flex-wrap gap-3">
          <Link to={`/projects/${report.project_id}`} className="btn">Back to workspace</Link>
          <button type="button" className="btn-solid" onClick={() => void rerun()} disabled={busy}>
            {busy ? 'Starting…' : 'Re-run analysis'}
          </button>
        </div>
      </div>
      {error && <p role="alert" className="mt-4 font-mono text-xs text-redpen">{error}</p>}
    </footer>
  );
}

function ReportComplete({ report, payload }: { report: Report; payload: ReportPayload }) {
  const [textState, setTextState] = useState<TextState>({ kind: 'loading' });
  const [pickedId, setPickedId] = useState<number | null>(null);
  const [copiedId, setCopiedId] = useState<number | null>(null);
  const [stetIds, toggleStet] = useStet(report.report_id);

  useEffect(() => {
    let cancelled = false;
    documentService
      .getVersionText(report.document_id, report.version_id)
      .then((t) => {
        if (cancelled) return;
        setTextState(t.extracted_text ? { kind: 'ready', text: t.extracted_text } : { kind: 'missing' });
      })
      .catch(() => {
        if (!cancelled) setTextState({ kind: 'missing' });
      });
    return () => {
      cancelled = true;
    };
  }, [report.document_id, report.version_id]);

  const text = textState.kind === 'ready' ? textState.text : null;
  const paragraphs = useMemo(() => (text ? splitParagraphs(text) : []), [text]);

  // Number marks in reading order; marks that can't be placed come last.
  const marks = useMemo<Mark[]>(() => {
    const conflicts = payload.conflicts;
    const ranges = text ? locatePassages(text, conflicts.map((c) => c.offending_passage)) : conflicts.map(() => null);
    const placed = conflicts
      .map((conflict, i) => ({ conflict, range: ranges[i] ?? null }))
      .filter((m) => m.range !== null)
      .sort((a, b) => a.range!.start - b.range!.start);
    const unplaced = conflicts
      .map((conflict, i) => ({ conflict, range: ranges[i] ?? null }))
      .filter((m) => m.range === null);
    return [...placed, ...unplaced].map((m, i) => ({ ...m, id: i + 1 }));
  }, [payload.conflicts, text]);

  // Until the reader picks one, the most severe mark is the active one.
  const worstId = useMemo(
    () =>
      [...marks].sort(
        (a, b) => SEVERITY_RANK[a.conflict.severity] - SEVERITY_RANK[b.conflict.severity] || a.id - b.id,
      )[0]?.id ?? null,
    [marks],
  );
  const activeId = pickedId ?? worstId;

  const handlers: MarkHandlers = {
    activeId,
    stetIds,
    copiedId,
    onSelect: setPickedId,
    onToggleStet: toggleStet,
    onCopy: (mark) => {
      void navigator.clipboard?.writeText(mark.conflict.suggested_fix).catch(() => undefined);
      setCopiedId(mark.id);
    },
  };

  const jumpTo = (mark: Mark) => {
    setPickedId(mark.id);
    document.getElementById(`mark-${mark.id}`)?.scrollIntoView({ behavior: 'smooth', block: 'center' });
  };

  return (
    <>
      <ReportHeader report={report} payload={payload} marks={marks} onJump={jumpTo} />
      <Sheet report={report} textState={textState} paragraphs={paragraphs} marks={marks} handlers={handlers} />
      <QueriesAndRulebook payload={payload} />
      <ReportFooter report={report} payload={payload} />
    </>
  );
}

// ── Page ───────────────────────────────────────────────────────────────────────

export default function ReportPage() {
  const { project_id, report_id } = useParams<{ project_id: string; report_id: string }>();
  const { report, status, error } = useReportPoller(report_id ?? null);
  const { activeProject, loadProject } = useProject();

  useEffect(() => {
    if (project_id) void loadProject(project_id);
  }, [project_id, loadProject]);

  const projectName = activeProject && activeProject.id === project_id ? activeProject.name : 'Project';
  const rawPayload = report?.report;
  const payload = useMemo(() => (rawPayload ? normalizePayload(rawPayload) : null), [rawPayload]);
  const failed =
    status === 'FAILED' ||
    (error !== null && status !== 'COMPLETE') ||
    (status === 'COMPLETE' && payload === null);

  return (
    <div className="min-h-screen bg-desk pb-24 text-ink">
      {project_id && (
        <TopBar
          crumbs={[
            { label: 'Projects', to: '/dashboard' },
            { label: projectName, to: `/projects/${project_id}` },
            { label: 'Report' },
          ]}
        />
      )}
      <main>
        {failed && <ReportFailed report={report} error={error} />}
        {!failed && status === 'COMPLETE' && report && payload !== null && (
          <ReportComplete key={report.report_id} report={report} payload={payload} />
        )}
        {!failed && status !== 'COMPLETE' && <ReportWaiting report={report} />}
      </main>
    </div>
  );
}
