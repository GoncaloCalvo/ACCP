import {
  useCallback,
  useMemo,
  useState,
  type ReactNode,
} from 'react';
import { ProjectContext, type ProjectContextValue } from './useProject';
import { projectService } from '../services/projectService';
import type { ProjectDetail } from '../types/api';

export function ProjectProvider({ children }: { children: ReactNode }) {
  const [activeProject, setActiveProjectState] = useState<ProjectDetail | null>(null);
  const [isLoadingProject, setIsLoadingProject] = useState(false);
  const [projectError, setProjectError] = useState<string | null>(null);

  const loadProject = useCallback(
    async (projectId: string) => {
      if (activeProject?.id === projectId) return;

      setIsLoadingProject(true);
      setProjectError(null);

      try {
        const project = await projectService.get(projectId);
        setActiveProjectState(project);
      } catch (err: unknown) {
        setProjectError(err instanceof Error ? err.message : 'Failed to load project.');
        setActiveProjectState(null);
      } finally {
        setIsLoadingProject(false);
      }
    },
    [activeProject?.id],
  );

  const setActiveProject = useCallback((id: string, name: string) => {
    setActiveProjectState({
      id,
      name,
      document_count: 0,
      active_rule_count: 0,
      metadata: {},
    });
  }, []);

  const clearActiveProject = useCallback(() => {
    setActiveProjectState(null);
    setProjectError(null);
  }, []);

  const value = useMemo<ProjectContextValue>(
    () => ({
      activeProject,
      isLoadingProject,
      projectError,
      loadProject,
      setActiveProject,
      clearActiveProject,
    }),
    [
      activeProject,
      isLoadingProject,
      projectError,
      loadProject,
      setActiveProject,
      clearActiveProject,
    ],
  );

  return <ProjectContext.Provider value={value}>{children}</ProjectContext.Provider>;
}
