import { useEffect, useMemo, useState, type ReactNode } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { useProject } from '@contexts/ProjectContext';
import { projectService } from '@services/projectService';
import { TopBar } from '@components/layout/TopBar';
import { SEVERITY_LABEL, SWATCH } from '@components/report/marks';
import { fullDate, timeAgo } from '@utils/time';
import type { Project, ProjectLastReport, ProjectListItem } from '@/types/api';

// ── Shared field style ─────────────────────────────────────────────────────────

const FIELD_CLS =
  'w-full border border-line bg-desk px-3 py-2.5 font-serif text-[17px] text-ink ' +
  'placeholder:italic placeholder:text-ink2 focus:border-ink2 disabled:opacity-50';

const plural = (n: number, word: string) => `${n} ${word}${n === 1 ? '' : 's'}`;

/** Most recent thing that happened in a project: its last analysis, else its creation. */
const activityAt = (p: ProjectListItem) => p.last_report?.created_at ?? p.created_at;

// ── Status ─────────────────────────────────────────────────────────────────────

interface StatusView {
  dot: string;
  label: string;
  detail: ReactNode;
}

function statusView(project: ProjectListItem): StatusView {
  const r: ProjectLastReport | null = project.last_report;
  if (!r) {
    return {
      dot: 'border-[1.5px] border-faint',
      label: 'Not analysed',
      detail: project.document_count === 0 ? 'No manuscripts yet' : 'No reports yet',
    };
  }
  switch (r.status) {
    case 'PENDING':
      return { dot: 'bg-bluepen motion-safe:animate-pulse', label: 'Queued', detail: 'Waiting for the worker' };
    case 'RUNNING':
      return { dot: 'bg-bluepen motion-safe:animate-pulse', label: 'Reading', detail: 'Analysis in progress' };
    case 'FAILED':
      return { dot: 'border-[1.5px] border-redpen', label: 'Failed', detail: 'Run it again from the project' };
    case 'COMPLETE':
      if (!r.conflict_count) {
        return { dot: 'bg-ink', label: 'Clean copy', detail: 'No conflicts found' };
      }
      return {
        dot: 'bg-redpen',
        label: plural(r.conflict_count, 'mark'),
        detail: r.highest_severity ? (
          <span className="inline-flex items-center gap-2">
            <span aria-hidden="true" className={`inline-block w-4 border-redpen ${SWATCH[r.highest_severity]}`} />
            worst: {SEVERITY_LABEL[r.highest_severity].toLowerCase()}
          </span>
        ) : null,
      };
  }
}

// ── Rows ───────────────────────────────────────────────────────────────────────

const ROW_GRID =
  'grid gap-x-8 gap-y-3 px-5 py-5 sm:px-7 md:grid-cols-[minmax(0,2fr)_minmax(0,1.1fr)_minmax(0,1.6fr)_10rem] md:items-center';

function ProjectRow({ project, onOpen }: { project: ProjectListItem; onOpen: () => void }) {
  const status = statusView(project);
  const when = activityAt(project);
  return (
    <li className="border-t border-line first:border-t-0">
      <Link
        to={`/projects/${project.id}`}
        onClick={onOpen}
        className={`${ROW_GRID} group text-ink no-underline transition-colors hover:bg-desk/60`}
      >
        <div className="min-w-0">
          <p className="m-0 truncate font-serif text-xl font-medium leading-snug group-hover:text-redpen">
            {project.name}
          </p>
          <p className="m-0 mt-0.5 truncate font-serif text-[15px] italic text-ink2">
            {project.description || 'No description'}
          </p>
        </div>

        <div className="min-w-0">
          <p className="m-0 flex items-center gap-2.5 font-mono text-[13px]">
            <span aria-hidden="true" className={`inline-block h-2 w-2 shrink-0 rounded-full ${status.dot}`} />
            {status.label}
          </p>
          <p className="m-0 mt-1 pl-[18px] font-mono text-xs text-ink2">{status.detail}</p>
        </div>

        <div className="min-w-0">
          <p className="m-0 truncate font-serif text-[15px] italic">
            {project.last_report?.document_title ?? <span className="text-ink2">—</span>}
          </p>
          <p className="m-0 mt-1 font-mono text-xs text-ink2">
            {plural(project.document_count, 'manuscript')} · {plural(project.active_rule_count, 'rule')}
          </p>
        </div>

        <p className="m-0 flex items-center gap-4 font-mono text-xs text-ink2 md:justify-end">
          <time dateTime={when} title={fullDate(when)}>
            {project.last_report ? timeAgo(when) : `created ${timeAgo(when)}`}
          </time>
          <span aria-hidden="true" className="hidden text-base text-ink2 transition-transform group-hover:translate-x-0.5 group-hover:text-redpen md:inline">
            →
          </span>
        </p>
      </Link>
    </li>
  );
}

function ListSkeleton() {
  return (
    <ul aria-hidden="true" className="m-0 list-none p-0">
      {Array.from({ length: 4 }).map((_, i) => (
        <li key={i} className={`${ROW_GRID} border-t border-line first:border-t-0`}>
          {[['w-48', 'w-32'], ['w-24', 'w-28'], ['w-40', 'w-32'], ['w-16']].map((bars, j) => (
            <div key={j} className="space-y-2">
              {bars.map((w, k) => (
                <div key={k} className={`h-3 ${w} bg-line motion-safe:animate-pulse`} />
              ))}
            </div>
          ))}
        </li>
      ))}
    </ul>
  );
}

function EmptyState({ onCreate }: { onCreate: () => void }) {
  return (
    <div className="px-5 py-16 sm:px-12">
      <p className="m-0 font-serif text-[28px] italic leading-tight">Nothing on the desk yet.</p>
      <p className="m-0 mt-3 max-w-[520px] font-serif text-[17px] leading-relaxed text-ink2">
        A project holds one world: its manuscripts, and the rules they have to keep. Start one, add
        a few rules, then upload a chapter to check it.
      </p>
      <button type="button" className="btn-solid mt-8" onClick={onCreate}>
        New project
      </button>
    </div>
  );
}

// ── Create-project dialog ──────────────────────────────────────────────────────

function CreateProjectDialog({
  onClose,
  onCreated,
}: {
  onClose: () => void;
  onCreated: (project: Project) => void;
}) {
  const [name, setName] = useState('');
  const [description, setDescription] = useState('');
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape') onClose();
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, [onClose]);

  const handleCreate = async () => {
    if (!name.trim()) return;
    setLoading(true);
    setError(null);
    try {
      const project = await projectService.create({
        name: name.trim(),
        description: description.trim() || undefined,
      });
      onCreated(project);
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : 'Could not create the project.');
    } finally {
      setLoading(false);
    }
  };

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-desk/85 p-4"
      onClick={(e) => {
        if (e.target === e.currentTarget) onClose();
      }}
    >
      <div
        role="dialog"
        aria-modal="true"
        aria-labelledby="new-project-title"
        className="w-full max-w-md border border-edge bg-sheet p-8 shadow-stack"
      >
        <div className="mb-6 flex items-start justify-between gap-4">
          <div>
            <p className="label m-0 mb-2 text-redpen">New project</p>
            <h2 id="new-project-title" className="m-0 font-serif text-[28px] font-medium leading-tight">
              Start a new world
            </h2>
          </div>
          <button type="button" className="text-action" onClick={onClose}>
            Close
          </button>
        </div>

        <form
          onSubmit={(e) => {
            e.preventDefault();
            void handleCreate();
          }}
        >
          <label htmlFor="new-project-name" className="label mb-2 block text-ink2">
            Name
          </label>
          <input
            id="new-project-name"
            type="text"
            value={name}
            onChange={(e) => setName(e.target.value)}
            placeholder="The Glass Meridian"
            className={FIELD_CLS}
            disabled={loading}
            autoFocus
          />

          <label htmlFor="new-project-desc" className="label mb-2 mt-5 block text-ink2">
            Description <span className="normal-case tracking-normal">(optional)</span>
          </label>
          <textarea
            id="new-project-desc"
            value={description}
            onChange={(e) => setDescription(e.target.value)}
            placeholder="What this world is, in a line"
            rows={3}
            className={`${FIELD_CLS} resize-none`}
            disabled={loading}
          />

          {error && (
            <p role="alert" className="m-0 mt-4 font-mono text-xs text-redpen">
              {error}
            </p>
          )}

          <div className="mt-8 flex justify-end gap-3">
            <button type="button" className="btn" onClick={onClose} disabled={loading}>
              Cancel
            </button>
            <button type="submit" className="btn-solid" disabled={loading || !name.trim()}>
              {loading ? 'Creating…' : 'Create project'}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}

// ── Page ───────────────────────────────────────────────────────────────────────

type SortKey = 'activity' | 'name';

export default function DashboardPage() {
  const [projects, setProjects] = useState<ProjectListItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [showDialog, setShowDialog] = useState(false);
  const [query, setQuery] = useState('');
  const [sort, setSort] = useState<SortKey>('activity');

  const { setActiveProject } = useProject();
  const navigate = useNavigate();

  useEffect(() => {
    let cancelled = false;
    projectService
      .getAll()
      .then((data) => {
        if (!cancelled) setProjects(data);
      })
      .catch((err: unknown) => {
        if (!cancelled) setLoadError(err instanceof Error ? err.message : 'Could not load projects.');
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, []);

  const visible = useMemo(() => {
    const q = query.trim().toLowerCase();
    const filtered = q
      ? projects.filter((p) => `${p.name} ${p.description ?? ''}`.toLowerCase().includes(q))
      : projects;
    return [...filtered].sort((a, b) =>
      sort === 'name' ? a.name.localeCompare(b.name) : activityAt(b).localeCompare(activityAt(a)),
    );
  }, [projects, query, sort]);

  const handleCreated = (project: Project) => {
    setShowDialog(false);
    setActiveProject(project.id, project.name);
    navigate(`/projects/${project.id}`);
  };

  return (
    <div className="min-h-screen bg-desk pb-24 text-ink">
      <TopBar crumbs={[{ label: 'Projects' }]} />

      <main className="mx-auto max-w-[1200px] px-4 sm:px-10">
        <div className="flex flex-wrap items-end justify-between gap-x-8 gap-y-6 pb-10 pt-16">
          <div>
            <p className="label mb-[18px] text-redpen">Your desk</p>
            <h1 className="m-0 font-serif text-[40px] font-medium leading-[1.02] tracking-[-0.02em] sm:text-[56px]">
              Projects
            </h1>
            {!loading && !loadError && (
              <p className="m-0 mt-4 font-mono text-[13px] text-ink2">
                {plural(projects.length, 'project')} ·{' '}
                {plural(projects.reduce((n, p) => n + p.document_count, 0), 'manuscript')}
              </p>
            )}
          </div>
          <button type="button" className="btn-solid" onClick={() => setShowDialog(true)}>
            New project
          </button>
        </div>

        {projects.length > 0 && (
          <div className="mb-4 flex flex-wrap gap-3">
            <label className="min-w-[240px] flex-[999_1_320px]">
              <span className="sr-only">Search projects</span>
              <input
                type="search"
                value={query}
                onChange={(e) => setQuery(e.target.value)}
                placeholder="Search projects"
                className="min-h-[44px] w-full border border-line bg-sheet px-4 font-mono text-[13px] text-ink placeholder:text-ink2 focus:border-ink2"
              />
            </label>
            <label className="flex flex-[1_1_250px] items-center gap-3 border border-line bg-sheet px-4">
              <span className="label shrink-0 text-ink2">Sort</span>
              <select
                value={sort}
                onChange={(e) => setSort(e.target.value as SortKey)}
                className="min-h-[42px] w-full cursor-pointer bg-transparent font-mono text-[13px] text-ink"
              >
                <option value="activity">Recent activity</option>
                <option value="name">Name</option>
              </select>
            </label>
          </div>
        )}

        <section aria-label="Projects" className="border border-edge bg-sheet sm:shadow-stack">
          {loading ? (
            <ListSkeleton />
          ) : loadError ? (
            <p role="alert" className="m-0 px-5 py-12 font-serif text-lg italic text-ink2 sm:px-12">
              The projects couldn’t be loaded. {loadError}
            </p>
          ) : projects.length === 0 ? (
            <EmptyState onCreate={() => setShowDialog(true)} />
          ) : visible.length === 0 ? (
            <p className="m-0 px-5 py-12 font-serif text-lg italic text-ink2 sm:px-12">
              No projects match “{query.trim()}”.
            </p>
          ) : (
            <ul className="m-0 list-none p-0">
              {visible.map((p) => (
                <ProjectRow key={p.id} project={p} onOpen={() => setActiveProject(p.id, p.name)} />
              ))}
            </ul>
          )}
        </section>
      </main>

      {showDialog && (
        <CreateProjectDialog onClose={() => setShowDialog(false)} onCreated={handleCreated} />
      )}
    </div>
  );
}
