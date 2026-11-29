import { useCallback, useEffect, useRef, useState, type ChangeEvent, type DragEvent } from 'react';
import { useNavigate } from 'react-router-dom';
import { documentService } from '@services/documentService';
import { reportService } from '@services/reportService';
import { StatusDot, type StatusTone } from '@components/ui/StatusDot';
import { fullDate, timeAgo } from '@utils/time';
import type { DocumentListItem } from '@/types/api';

const ACCEPTED_EXTENSIONS = ['.txt', '.md', '.docx'];

/** Ingestion states the Celery worker has not finished yet (READY / FAILED are terminal). */
const IN_FLIGHT_STATUSES = new Set(['PENDING', 'EXTRACTING', 'VECTORIZING']);
const POLL_INTERVAL_MS = 2000;

const isAccepted = (file: File) => ACCEPTED_EXTENSIONS.some((ext) => file.name.toLowerCase().endsWith(ext));

const STATUS: Record<string, { tone: StatusTone; label: string; detail: string }> = {
  READY: { tone: 'ok', label: 'Ready', detail: 'Ready to analyse' },
  PENDING: { tone: 'busy', label: 'Queued', detail: 'Waiting for the worker' },
  EXTRACTING: { tone: 'busy', label: 'Reading file', detail: 'Extracting the text' },
  VECTORIZING: { tone: 'busy', label: 'Indexing', detail: 'Preparing for analysis' },
  FAILED: { tone: 'failed', label: 'Failed', detail: 'Processing failed. Upload it again.' },
};
const statusOf = (s: string) => STATUS[s] ?? { tone: 'none' as const, label: s.toLowerCase(), detail: '' };

// ── Row ────────────────────────────────────────────────────────────────────────

function ManuscriptRow({
  doc,
  starting,
  onAnalyze,
}: {
  doc: DocumentListItem;
  starting: boolean;
  onAnalyze: () => void;
}) {
  const status = statusOf(doc.latest_version_status);
  const ready = doc.latest_version_status === 'READY';
  return (
    <li className="grid gap-x-8 gap-y-3 border-t border-line px-5 py-5 first:border-t-0 sm:px-7 md:grid-cols-[minmax(0,1fr)_12rem_auto] md:items-center">
      <div className="min-w-0">
        <p className="m-0 truncate font-serif text-xl font-medium leading-snug">{doc.title}</p>
        <p className="m-0 mt-1 font-mono text-xs text-ink2">
          v{doc.latest_version_number} ·{' '}
          <time dateTime={doc.created_at} title={fullDate(doc.created_at)}>uploaded {timeAgo(doc.created_at)}</time>
        </p>
      </div>
      <div>
        <p className="m-0 flex items-center gap-2.5 font-mono text-[13px]">
          <StatusDot tone={status.tone} />
          {status.label}
        </p>
        <p className="m-0 mt-1 pl-[18px] font-mono text-xs text-ink2">{status.detail}</p>
      </div>
      <button
        type="button"
        className="btn justify-self-start md:justify-self-end"
        onClick={onAnalyze}
        disabled={!ready || starting}
        aria-describedby={ready ? undefined : `status-${doc.document_id}`}
      >
        {starting ? 'Starting…' : 'Analyse'}
      </button>
      {!ready && <span id={`status-${doc.document_id}`} className="sr-only">{status.detail}</span>}
    </li>
  );
}

// ── Panel ──────────────────────────────────────────────────────────────────────

export function ManuscriptsPanel({ projectId }: { projectId: string }) {
  const [docs, setDocs] = useState<DocumentListItem[]>([]);
  const [loadingDocs, setLoadingDocs] = useState(true);
  const [uploadPct, setUploadPct] = useState<number | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [startingId, setStartingId] = useState<string | null>(null);
  const [isDragging, setIsDragging] = useState(false);

  const dragCounter = useRef(0);
  const fileInputRef = useRef<HTMLInputElement>(null);
  const navigate = useNavigate();
  const uploading = uploadPct !== null;

  const loadDocuments = useCallback(async () => {
    try {
      setDocs(await documentService.listForProject(projectId));
    } catch {
      // Keep whatever is on screen; upload and analyse surface their own errors.
    } finally {
      setLoadingDocs(false);
    }
  }, [projectId]);

  useEffect(() => {
    let cancelled = false;
    documentService
      .listForProject(projectId)
      .then((items) => {
        if (!cancelled) setDocs(items);
      })
      .catch(() => undefined)
      .finally(() => {
        if (!cancelled) setLoadingDocs(false);
      });
    return () => {
      cancelled = true;
    };
  }, [projectId]);

  // Upload returns 202 while the worker extracts + vectorizes in the background.
  // Poll only while some version is still in flight; the interval stops by
  // itself once every row is READY or FAILED.
  const hasInFlight = docs.some((d) => IN_FLIGHT_STATUSES.has(d.latest_version_status));
  useEffect(() => {
    if (!hasInFlight) return;
    const id = setInterval(() => void loadDocuments(), POLL_INTERVAL_MS);
    return () => clearInterval(id);
  }, [hasInFlight, loadDocuments]);

  const handleUpload = async (file: File) => {
    if (!isAccepted(file)) {
      setError(`“${file.name}” isn’t a supported file. Use .txt, .md or .docx.`);
      return;
    }
    setUploadPct(0);
    setError(null);
    try {
      const title = file.name.replace(/\.[^.]+$/, '');
      await documentService.upload(projectId, title, 'LORE', file, setUploadPct);
      await loadDocuments();
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : 'The upload failed. Try again.');
    } finally {
      setUploadPct(null);
    }
  };

  const handleAnalyze = async (doc: DocumentListItem) => {
    setStartingId(doc.document_id);
    setError(null);
    try {
      const { report_id } = await reportService.enqueue({
        project_id: projectId,
        document_id: doc.document_id,
        version_id: doc.latest_version_id,
        analysis_mode: 'FULL',
      });
      navigate(`/projects/${projectId}/reports/${report_id}`);
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : 'Could not start the analysis.');
      setStartingId(null);
    }
  };

  const onDragEnter = (e: DragEvent) => {
    e.preventDefault();
    dragCounter.current += 1;
    setIsDragging(true);
  };
  const onDragLeave = (e: DragEvent) => {
    e.preventDefault();
    dragCounter.current -= 1;
    if (dragCounter.current === 0) setIsDragging(false);
  };
  const onDrop = (e: DragEvent) => {
    e.preventDefault();
    dragCounter.current = 0;
    setIsDragging(false);
    const file = e.dataTransfer.files[0];
    if (file) void handleUpload(file);
  };
  const onFileInput = (e: ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (file) void handleUpload(file);
    e.target.value = '';
  };

  return (
    <section aria-labelledby="manuscripts-title">
      <p className="label m-0 mb-2 text-ink2">On the desk</p>
      <h2 id="manuscripts-title" className="m-0 mb-5 font-serif text-[28px] font-medium leading-tight">
        Manuscripts {!loadingDocs && <span className="font-mono text-[13px] font-normal text-ink2">{docs.length}</span>}
      </h2>

      <div
        onDragEnter={onDragEnter}
        onDragLeave={onDragLeave}
        onDragOver={(e) => e.preventDefault()}
        onDrop={onDrop}
        className={[
          'mb-6 border border-dashed px-6 py-8 transition-colors',
          isDragging ? 'border-bluepen bg-bluepen/[0.06]' : 'border-faint bg-sheet/50',
        ].join(' ')}
      >
        <input ref={fileInputRef} type="file" accept=".txt,.md,.docx" onChange={onFileInput} className="sr-only" tabIndex={-1} aria-hidden="true" />
        {uploading ? (
          <div aria-live="polite">
            <p className="m-0 font-serif text-xl italic">Uploading…</p>
            <div className="mt-4 h-[2px] w-full max-w-sm bg-line">
              <div className="h-full bg-bluepen transition-[width]" style={{ width: `${uploadPct}%` }} />
            </div>
            <p className="m-0 mt-2 font-mono text-xs text-ink2">{uploadPct}%</p>
          </div>
        ) : (
          <div className="flex flex-wrap items-center justify-between gap-x-8 gap-y-4">
            <div>
              <p className="m-0 font-serif text-xl italic">
                {isDragging ? 'Let go to add it to the desk.' : 'Drop a chapter here to add it.'}
              </p>
              <p className="m-0 mt-1.5 font-mono text-xs text-ink2">TXT · MD · DOCX</p>
            </div>
            <button type="button" className="btn" onClick={() => fileInputRef.current?.click()}>
              Choose a file
            </button>
          </div>
        )}
      </div>

      {error && (
        <p role="alert" className="m-0 mb-4 font-mono text-xs text-redpen">
          {error}
        </p>
      )}

      <div className="border border-edge bg-sheet sm:shadow-stack">
        {loadingDocs ? (
          <ul aria-hidden="true" className="m-0 list-none p-0">
            {Array.from({ length: 2 }).map((_, i) => (
              <li key={i} className="space-y-2.5 border-t border-line px-5 py-6 first:border-t-0 sm:px-7">
                <div className="h-3.5 w-56 bg-line motion-safe:animate-pulse" />
                <div className="h-3 w-32 bg-line motion-safe:animate-pulse" />
              </li>
            ))}
          </ul>
        ) : docs.length === 0 ? (
          <p className="m-0 px-5 py-10 font-serif text-[17px] italic leading-relaxed text-ink2 sm:px-7">
            No manuscripts yet. Add a chapter above. Once it’s processed you can check it against the
            rulebook.
          </p>
        ) : (
          <ul className="m-0 list-none p-0">
            {docs.map((doc) => (
              <ManuscriptRow
                key={doc.document_id}
                doc={doc}
                starting={startingId === doc.document_id}
                onAnalyze={() => void handleAnalyze(doc)}
              />
            ))}
          </ul>
        )}
      </div>
    </section>
  );
}
