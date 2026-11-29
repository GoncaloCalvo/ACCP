import { useEffect } from 'react';
import { Link, useParams } from 'react-router-dom';
import { useProject } from '@contexts/ProjectContext';
import { TopBar } from '@components/layout/TopBar';
import { RulesPanel } from '@components/workspace/RulesPanel';
import { ManuscriptsPanel } from '@components/workspace/ManuscriptsPanel';
import { AnalysisHistoryPanel } from '@components/workspace/AnalysisHistoryPanel';

const STEPS = ['Write the rules', 'Add a chapter', 'Analyse it'];

export default function WorkspacePage() {
  const { project_id } = useParams<{ project_id: string }>();
  const { activeProject, loadProject, projectError } = useProject();

  useEffect(() => {
    if (project_id) void loadProject(project_id);
  }, [project_id, loadProject]);

  const project = activeProject && activeProject.id === project_id ? activeProject : null;

  return (
    <div className="min-h-screen bg-desk pb-24 text-ink">
      <TopBar crumbs={[{ label: 'Projects', to: '/dashboard' }, { label: project?.name ?? 'Project' }]} />

      <main className="mx-auto max-w-[1200px] px-4 sm:px-10">
        <header className="pb-12 pt-16">
          <p className="label mb-[18px] text-redpen">Project</p>
          {project ? (
            <h1 className="m-0 font-serif text-[40px] font-medium leading-[1.02] tracking-[-0.02em] [text-wrap:balance] sm:text-[56px]">
              {project.name}
            </h1>
          ) : projectError ? (
            <>
              <h1 className="m-0 font-serif text-[40px] font-medium leading-[1.02] sm:text-[56px]">Project not found</h1>
              <p className="mt-4 font-serif text-lg italic text-ink2">
                It may have been deleted, or it belongs to another account.{' '}
                <Link to="/dashboard" className="text-ink underline underline-offset-4">Back to projects</Link>
              </p>
            </>
          ) : (
            <div aria-hidden="true" className="h-14 w-96 max-w-full bg-line motion-safe:animate-pulse" />
          )}
          {project && (
            <ol className="m-0 mt-5 flex list-none flex-wrap gap-x-6 gap-y-2 p-0 font-mono text-[13px] text-ink2">
              {STEPS.map((step, i) => (
                <li key={step}>
                  <span className="text-ink">{i + 1}</span> {step}
                </li>
              ))}
            </ol>
          )}
        </header>

        {project_id && !projectError && (
          <div className="grid gap-x-16 gap-y-16 lg:grid-cols-[minmax(0,1fr)_380px]">
            <div className="min-w-0 space-y-16">
              <ManuscriptsPanel key={`m-${project_id}`} projectId={project_id} />
              <AnalysisHistoryPanel key={`r-${project_id}`} projectId={project_id} />
            </div>
            <aside className="min-w-0 lg:border-l lg:border-line lg:pl-10">
              <RulesPanel key={`rules-${project_id}`} projectId={project_id} />
            </aside>
          </div>
        )}
      </main>
    </div>
  );
}
