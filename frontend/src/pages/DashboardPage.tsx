import { useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { useAuth } from '@contexts/AuthContext';
import { useProject } from '@contexts/ProjectContext';
import { projectService } from '@services/projectService';
import type { Project, ProjectListItem } from '@/types/api';

// ── Shared input style ─────────────────────────────────────────────────────────

const INPUT_CLS =
  'w-full bg-slate-800 border border-slate-700 text-slate-100 placeholder:text-slate-500 ' +
  'text-sm rounded-md px-3 py-2 focus:outline-none focus:ring-1 focus:ring-violet-500 ' +
  'focus:border-violet-500 transition-colors disabled:opacity-50 disabled:cursor-not-allowed';

// ── NavBar ─────────────────────────────────────────────────────────────────────

function NavBar({ displayName, onLogout }: { displayName: string; onLogout: () => void }) {
  return (
    <nav className="sticky top-0 z-10 border-b border-slate-800 bg-slate-900/60 backdrop-blur-sm">
      <div className="max-w-7xl mx-auto px-6 h-14 flex items-center justify-between">
        <span className="text-sm font-semibold text-slate-100 tracking-tight">ACCP</span>
        <div className="flex items-center gap-4">
          <span className="hidden sm:block text-xs text-slate-400">{displayName}</span>
          <button
            type="button"
            onClick={onLogout}
            className="text-xs text-slate-400 hover:text-slate-100 transition-colors px-3 py-1.5 rounded-md hover:bg-slate-800"
          >
            Logout
          </button>
        </div>
      </div>
    </nav>
  );
}

// ── Skeleton ───────────────────────────────────────────────────────────────────

function ProjectGridSkeleton() {
  return (
    <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4">
      {Array.from({ length: 6 }).map((_, i) => (
        <div
          key={i}
          className="bg-slate-900 border border-slate-800 rounded-xl h-44 animate-pulse"
        />
      ))}
    </div>
  );
}

// ── Empty state ────────────────────────────────────────────────────────────────

function EmptyState({ onCreateClick }: { onCreateClick: () => void }) {
  return (
    <div className="flex flex-col items-center justify-center py-24 text-center">
      <div className="w-16 h-16 rounded-full bg-slate-800 border border-slate-700 flex items-center justify-center mb-6">
        <span className="text-2xl text-slate-500 leading-none">+</span>
      </div>
      <h2 className="text-base font-semibold text-slate-200 mb-2">No projects yet</h2>
      <p className="text-sm text-slate-500 mb-6 max-w-xs">
        Create your first project to start tracking narrative continuity.
      </p>
      <button
        type="button"
        onClick={onCreateClick}
        className="bg-violet-600 hover:bg-violet-700 text-white text-sm font-medium px-5 py-2.5 rounded-md transition-colors focus:outline-none focus:ring-2 focus:ring-violet-500 focus:ring-offset-2 focus:ring-offset-slate-950"
      >
        Create First Project
      </button>
    </div>
  );
}

// ── Project card ───────────────────────────────────────────────────────────────

function ProjectCard({
  project,
  onClick,
}: {
  project: ProjectListItem;
  onClick: () => void;
}) {
  return (
    <button
      type="button"
      onClick={onClick}
      className="group bg-slate-900 border border-slate-800 rounded-xl p-6 text-left hover:border-slate-700 hover:bg-slate-800/50 transition-all w-full"
    >
      <h3 className="text-base font-semibold text-slate-100 truncate">{project.name}</h3>
      <p className="text-xs text-slate-600 mt-0.5">No description</p>

      <div className="flex items-center gap-4 mt-4">
        <div>
          <p className="font-mono text-sm text-slate-400">{project.document_count}</p>
          <p className="text-[10px] text-slate-600 uppercase tracking-wide">Documents</p>
        </div>
      </div>

      <div className="flex items-center justify-end mt-6">
        <span className="text-sm text-violet-400 group-hover:text-violet-300 transition-colors">
          Open →
        </span>
      </div>
    </button>
  );
}

// ── Add-project ghost card ─────────────────────────────────────────────────────

function AddProjectCard({ onClick }: { onClick: () => void }) {
  return (
    <button
      type="button"
      onClick={onClick}
      className="border border-dashed border-slate-700 rounded-xl p-6 flex flex-col items-center justify-center gap-2 hover:border-slate-600 hover:bg-slate-900/50 transition-colors min-h-[10rem] w-full"
    >
      <span className="text-2xl text-slate-600 leading-none">+</span>
      <span className="text-sm text-slate-500">New Project</span>
    </button>
  );
}

// ── Create-project modal ───────────────────────────────────────────────────────

function CreateProjectModal({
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
      setError(err instanceof Error ? err.message : 'Failed to create project.');
    } finally {
      setLoading(false);
    }
  };

  return (
    <div
      className="fixed inset-0 bg-slate-950/80 backdrop-blur-sm z-50 flex items-center justify-center p-4"
      onClick={(e) => {
        if (e.target === e.currentTarget) onClose();
      }}
    >
      <div
        className="bg-slate-900 border border-slate-800 rounded-2xl p-8 w-full max-w-md shadow-2xl shadow-slate-950/50"
        role="dialog"
        aria-modal="true"
        aria-labelledby="modal-title"
      >
        {/* Header */}
        <div className="flex items-center justify-between mb-6">
          <h2 id="modal-title" className="text-xl font-semibold text-slate-100">
            Create New Project
          </h2>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close modal"
            className="text-slate-400 hover:text-slate-100 transition-colors p-1 rounded-md hover:bg-slate-800"
          >
            ✕
          </button>
        </div>

        {/* Form */}
        <form
          onSubmit={(e) => {
            e.preventDefault();
            void handleCreate();
          }}
        >
          <div className="space-y-4">
            <div>
              <label
                htmlFor="modal-proj-name"
                className="block text-xs font-medium text-slate-400 mb-1.5"
              >
                Project Name
              </label>
              <input
                id="modal-proj-name"
                type="text"
                value={name}
                onChange={(e) => setName(e.target.value)}
                placeholder="My New Novel"
                className={INPUT_CLS}
                disabled={loading}
                // eslint-disable-next-line jsx-a11y/no-autofocus
                autoFocus
              />
            </div>

            <div>
              <label
                htmlFor="modal-proj-desc"
                className="block text-xs font-medium text-slate-400 mb-1.5"
              >
                Description{' '}
                <span className="font-normal text-slate-600">(optional)</span>
              </label>
              <textarea
                id="modal-proj-desc"
                value={description}
                onChange={(e) => setDescription(e.target.value)}
                placeholder="A brief description of your project…"
                rows={3}
                className={`${INPUT_CLS} resize-none`}
                disabled={loading}
              />
            </div>
          </div>

          {error && (
            <div role="alert" className="mt-4">
              <p className="text-sm text-rose-400">{error}</p>
            </div>
          )}

          <div className="flex justify-end gap-3 mt-6">
            <button
              type="button"
              onClick={onClose}
              disabled={loading}
              className="bg-slate-800 hover:bg-slate-700 text-slate-200 border border-slate-700 text-sm font-medium px-4 py-2 rounded-md transition-colors disabled:opacity-50"
            >
              Cancel
            </button>
            <button
              type="submit"
              disabled={loading || !name.trim()}
              className="bg-violet-600 hover:bg-violet-700 disabled:opacity-50 disabled:cursor-not-allowed text-white text-sm font-medium px-4 py-2 rounded-md transition-colors focus:outline-none focus:ring-2 focus:ring-violet-500 focus:ring-offset-2 focus:ring-offset-slate-900"
            >
              {loading ? 'Creating…' : 'Create Project'}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}

// ── Page ───────────────────────────────────────────────────────────────────────

export default function DashboardPage() {
  const [projects, setProjects] = useState<ProjectListItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [showModal, setShowModal] = useState(false);

  const { user, logout } = useAuth();
  const { setActiveProject } = useProject();
  const navigate = useNavigate();

  useEffect(() => {
    let cancelled = false;

    async function fetchProjects() {
      try {
        const data = await projectService.getAll();
        if (!cancelled) setProjects(data);
      } catch {
        // silently ignore — empty state shown
      } finally {
        if (!cancelled) setLoading(false);
      }
    }

    void fetchProjects();
    return () => {
      cancelled = true;
    };
  }, []);

  const openProject = (project: ProjectListItem) => {
    setActiveProject(project.id, project.name);
    navigate(`/projects/${project.id}`);
  };

  const handleProjectCreated = (project: Project) => {
    setShowModal(false);
    setActiveProject(project.id, project.name);
    navigate(`/projects/${project.id}`);
  };

  return (
    <div className="min-h-screen bg-slate-950">
      <NavBar displayName={user?.name ?? user?.email ?? 'Account'} onLogout={logout} />

      <main className="max-w-7xl mx-auto px-6 py-10">
        {/* Section header */}
        <div className="flex items-center justify-between mb-8">
          <div>
            <p className="text-xs text-slate-500 uppercase tracking-widest mb-1">Workspace</p>
            <h1 className="text-3xl font-semibold text-slate-100 tracking-tight">
              Your Projects
            </h1>
          </div>
          <button
            type="button"
            onClick={() => setShowModal(true)}
            className="flex items-center gap-2 bg-violet-600 hover:bg-violet-700 text-white text-sm font-medium px-4 py-2 rounded-md transition-colors focus:outline-none focus:ring-2 focus:ring-violet-500 focus:ring-offset-2 focus:ring-offset-slate-950"
          >
            <span className="text-lg leading-none">+</span>
            New Project
          </button>
        </div>

        {/* Content area */}
        {loading ? (
          <ProjectGridSkeleton />
        ) : projects.length === 0 ? (
          <EmptyState onCreateClick={() => setShowModal(true)} />
        ) : (
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4">
            {projects.map((p) => (
              <ProjectCard key={p.id} project={p} onClick={() => openProject(p)} />
            ))}
            <AddProjectCard onClick={() => setShowModal(true)} />
          </div>
        )}
      </main>

      {showModal && (
        <CreateProjectModal
          onClose={() => setShowModal(false)}
          onCreated={handleProjectCreated}
        />
      )}
    </div>
  );
}
