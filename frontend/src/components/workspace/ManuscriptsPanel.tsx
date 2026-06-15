import { useRef, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { documentService } from '@services/documentService';
import { reportService } from '@services/reportService';
import { AnalysisHistoryPanel } from '@components/workspace/AnalysisHistoryPanel';
import type { AnalysisRequest, DocumentUploadResponse } from '@/types/api';

type UploadedDoc = DocumentUploadResponse & { filename: string; uploaded_at: string };

const ACCEPTED_EXTENSIONS = ['.txt', '.md', '.docx'];

function isAccepted(file: File): boolean {
  const name = file.name.toLowerCase();
  return ACCEPTED_EXTENSIONS.some((ext) => name.endsWith(ext));
}

function formatTime(iso: string): string {
  return new Date(iso).toLocaleString(undefined, {
    hour: '2-digit',
    minute: '2-digit',
    hour12: false,
  });
}

// ── UploadProgress ─────────────────────────────────────────────────────────────

function UploadProgress({ percent }: { percent: number }) {
  return (
    <div className="flex flex-col items-center gap-3 w-full">
      <div className="w-full max-w-xs h-1 bg-slate-700 rounded-full overflow-hidden">
        <div
          className="h-full bg-violet-500 rounded-full transition-all"
          style={{ width: `${percent}%` }}
        />
      </div>
      <p className="font-mono text-xs text-slate-400">Uploading… {percent}%</p>
    </div>
  );
}

// ── DocumentRow ────────────────────────────────────────────────────────────────

function DocumentRow({
  doc,
  isGenerating,
  onGenerateReport,
}: {
  doc: UploadedDoc;
  isGenerating: boolean;
  onGenerateReport: () => void;
}) {
  return (
    <div className="bg-slate-900 border border-slate-800 rounded-xl px-5 py-4 flex items-center justify-between gap-4 hover:border-slate-700 transition-colors">
      <div className="min-w-0">
        <p className="text-sm font-medium text-slate-100 truncate">{doc.filename}</p>
        <p className="text-xs text-slate-500 mt-0.5">
          Uploaded at {formatTime(doc.uploaded_at)} · v{doc.version_number}
        </p>
      </div>
      <button
        type="button"
        onClick={onGenerateReport}
        disabled={isGenerating}
        className="shrink-0 bg-violet-600/10 hover:bg-violet-600/20 text-violet-400 border border-violet-600/20 text-xs font-medium px-3 py-1.5 rounded-md transition-colors disabled:opacity-50 disabled:cursor-not-allowed whitespace-nowrap"
      >
        {isGenerating ? 'Starting…' : 'Analyze Continuity →'}
      </button>
    </div>
  );
}

// ── ManuscriptsPanel ───────────────────────────────────────────────────────────

export function ManuscriptsPanel({ projectId }: { projectId: string }) {
  const [docs, setDocs] = useState<UploadedDoc[]>([]);
  const [uploading, setUploading] = useState(false);
  const [uploadPct, setUploadPct] = useState(0);
  const [uploadError, setUploadError] = useState<string | null>(null);
  const [generatingId, setGeneratingId] = useState<string | null>(null);
  const [isDragging, setIsDragging] = useState(false);

  const dragCounter = useRef(0);
  const fileInputRef = useRef<HTMLInputElement>(null);
  const navigate = useNavigate();

  const handleUpload = async (file: File) => {
    if (!isAccepted(file)) {
      setUploadError('Unsupported file type. Accepts .txt, .md, .docx');
      return;
    }
    setUploading(true);
    setUploadPct(0);
    setUploadError(null);
    try {
      const title = file.name.replace(/\.[^.]+$/, '');
      const result = await documentService.upload(
        projectId,
        title,
        'LORE',
        file,
        (pct) => setUploadPct(pct),
      );
      const doc: UploadedDoc = {
        ...result,
        filename: file.name,
        uploaded_at: new Date().toISOString(),
      };
      setDocs((prev) => [doc, ...prev]);
    } catch (err: unknown) {
      setUploadError(err instanceof Error ? err.message : 'Upload failed. Please try again.');
    } finally {
      setUploading(false);
      setUploadPct(0);
    }
  };

  const handleDragEnter = (e: React.DragEvent) => {
    e.preventDefault();
    dragCounter.current += 1;
    setIsDragging(true);
  };

  const handleDragLeave = (e: React.DragEvent) => {
    e.preventDefault();
    dragCounter.current -= 1;
    if (dragCounter.current === 0) setIsDragging(false);
  };

  const handleDragOver = (e: React.DragEvent) => {
    e.preventDefault();
  };

  const handleDrop = (e: React.DragEvent) => {
    e.preventDefault();
    dragCounter.current = 0;
    setIsDragging(false);
    const file = e.dataTransfer.files[0];
    if (file) void handleUpload(file);
  };

  const handleFileInput = (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (file) void handleUpload(file);
    e.target.value = '';
  };

  const handleGenerateReport = async (doc: UploadedDoc) => {
    setGeneratingId(doc.document_id);
    try {
      const payload: AnalysisRequest = {
        project_id: projectId,
        document_id: doc.document_id,
        version_id: doc.version_id,
        analysis_mode: 'FULL',
      };
      const result = await reportService.enqueue(payload);
      navigate(`/projects/${projectId}/reports/${result.report_id}`);
    } catch {
      setGeneratingId(null);
    }
  };

  return (
    <div className="flex flex-col px-6 py-6">
      {/* Header */}
      <div className="mb-6">
        <p className="text-[10px] text-slate-500 uppercase tracking-widest mb-1">
          Manuscript Corpus
        </p>
        <h2 className="text-base font-semibold text-slate-100">Manuscripts</h2>
      </div>

      {/* Drop zone */}
      <div
        role="button"
        tabIndex={0}
        aria-label="Drop manuscript here or press Enter to browse files"
        onKeyDown={(e) => {
          if (e.key === 'Enter' || e.key === ' ') fileInputRef.current?.click();
        }}
        onDragEnter={handleDragEnter}
        onDragLeave={handleDragLeave}
        onDragOver={handleDragOver}
        onDrop={handleDrop}
        onClick={() => {
          if (!uploading) fileInputRef.current?.click();
        }}
        className={[
          'border-2 border-dashed rounded-xl p-10 mb-8 shrink-0',
          'flex flex-col items-center justify-center select-none',
          'cursor-pointer transition-all',
          isDragging
            ? 'border-violet-500 bg-violet-500/5 scale-[1.01]'
            : 'border-slate-700 hover:border-slate-600 bg-slate-900/50 hover:bg-slate-900',
          uploading ? 'opacity-60 cursor-wait pointer-events-none' : '',
        ]
          .filter(Boolean)
          .join(' ')}
      >
        <input
          ref={fileInputRef}
          type="file"
          accept=".txt,.md,.docx"
          onChange={handleFileInput}
          className="hidden"
        />

        {uploading ? (
          <UploadProgress percent={uploadPct} />
        ) : (
          <>
            <div
              className={`w-12 h-12 rounded-full flex items-center justify-center mb-4 transition-colors ${
                isDragging ? 'bg-violet-500/20' : 'bg-slate-800'
              }`}
            >
              <svg
                width="22"
                height="22"
                viewBox="0 0 24 24"
                fill="none"
                stroke="currentColor"
                strokeWidth="1.5"
                strokeLinecap="round"
                strokeLinejoin="round"
                className={isDragging ? 'text-violet-400' : 'text-slate-500'}
                aria-hidden="true"
              >
                <path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4" />
                <polyline points="17 8 12 3 7 8" />
                <line x1="12" y1="3" x2="12" y2="15" />
              </svg>
            </div>
            <p className="text-sm text-slate-300 text-center">
              {isDragging
                ? 'Release to upload manuscript'
                : 'Drop manuscript here or click to browse'}
            </p>
            <p className="text-xs text-slate-500 mt-1">Accepts .txt · .md · .docx</p>
          </>
        )}
      </div>

      {/* Upload error */}
      {uploadError && (
        <div
          role="alert"
          className="mb-4 px-4 py-3 bg-rose-500/10 border border-rose-500/30 rounded-lg"
        >
          <p className="text-sm text-rose-400">{uploadError}</p>
        </div>
      )}

      {/* Document list */}
      <div className="space-y-3">
        {docs.length === 0 ? (
          <p className="text-sm text-slate-500 text-center pt-8">
            No manuscripts uploaded yet.
          </p>
        ) : (
          docs.map((doc) => (
            <DocumentRow
              key={doc.version_id}
              doc={doc}
              isGenerating={generatingId === doc.document_id}
              onGenerateReport={() => void handleGenerateReport(doc)}
            />
          ))
        )}
      </div>

      {/* Past analyses — persists across sessions, fetched from the backend */}
      <AnalysisHistoryPanel projectId={projectId} />
    </div>
  );
}
