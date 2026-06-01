import {
  createContext,
  useCallback,
  useContext,
  useMemo,
  useState,
  type ReactNode,
} from 'react';
import { projectService } from '../services/projectService';
import type { ProjectDetail } from '../types/api';

interface ProjectContextValue {
  activeProject: ProjectDetail | null;
  isLoadingProject: boolean;
  projectError: string | null;
  /** Fetch project from backend and set as active workspace. */
  loadProject: (projectId: string) => Promise<void>;
  /** Directly set active project id + name (for pages that already hold the data). */
  setActiveProject: (id: string, name: string) => void;
  clearActiveProject: () => void;
}

const ProjectContext = createContext<ProjectContextValue | null>(null);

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

export function useProject(): ProjectContextValue {
  const ctx = useContext(ProjectContext);
  if (!ctx) throw new Error('useProject must be used within ProjectProvider');
  return ctx;
}
