import { useEffect } from 'react';
import { Link, useParams } from 'react-router-dom';
import { useProject } from '@contexts/ProjectContext';
import { RulesPanel } from '@components/workspace/RulesPanel';
import { ManuscriptsPanel } from '@components/workspace/ManuscriptsPanel';

// ── Loading skeleton ───────────────────────────────────────────────────────────

function WorkspaceSkeleton() {
  return (
    <div className="h-screen flex flex-col bg-slate-950">
      <div className="h-14 border-b border-slate-800 bg-slate-900/60 animate-pulse" />
      <div className="flex flex-1 overflow-hidden">
        <div className="w-[380px] border-r border-slate-800 p-4 space-y-3">
          {Array.from({ length: 5 }).map((_, i) => (
            <div key={i} className="h-14 bg-slate-800 rounded-lg animate-pulse" />
          ))}
        </div>
        <div className="flex-1 p-6 space-y-4">
          <div className="h-44 bg-slate-900 rounded-xl animate-pulse" />
          <div className="h-20 bg-slate-900 rounded-xl animate-pulse" />
          <div className="h-20 bg-slate-900 rounded-xl animate-pulse" />
        </div>
      </div>
    </div>
  );
}

// ── Page ───────────────────────────────────────────────────────────────────────

export default function WorkspacePage() {
  const { project_id } = useParams<{ project_id: string }>();
  const { activeProject, loadProject } = useProject();

  useEffect(() => {
    if (project_id) void loadProject(project_id);
  }, [project_id, loadProject]);

  if (!activeProject || !project_id) return <WorkspaceSkeleton />;

  return (
    <div className="h-screen flex flex-col bg-slate-950 overflow-hidden">
      {/* Top bar */}
      <nav className="shrink-0 border-b border-slate-800 bg-slate-900/60 backdrop-blur-sm">
        <div className="px-6 h-14 flex items-center justify-between">
          <div className="flex items-center gap-2 text-sm min-w-0">
            <span className="font-semibold text-slate-100 shrink-0">ACCP</span>
            <span className="text-slate-700 shrink-0">›</span>
            <span className="text-slate-300 truncate">{activeProject.name}</span>
          </div>
          <Link
            to="/dashboard"
            className="shrink-0 text-xs text-slate-400 hover:text-slate-100 transition-colors px-3 py-1.5 rounded-md hover:bg-slate-800 ml-4"
          >
            ← Back to Projects
          </Link>
        </div>
      </nav>

      {/* Split pane */}
      <div className="flex flex-1 overflow-hidden">
        <aside className="w-[380px] shrink-0 border-r border-slate-800 overflow-y-auto">
          <RulesPanel projectId={project_id} />
        </aside>
        <main className="flex-1 overflow-y-auto">
          <ManuscriptsPanel projectId={project_id} />
        </main>
      </div>
    </div>
  );
}
