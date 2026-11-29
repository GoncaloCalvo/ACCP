// The context object and its hook live apart from the Provider component so
// the Provider file exports only a component (React Fast Refresh requirement).
import { createContext, useContext } from 'react';
import type { ProjectDetail } from '../types/api';

export interface ProjectContextValue {
  activeProject: ProjectDetail | null;
  isLoadingProject: boolean;
  projectError: string | null;
  /** Fetch project from backend and set as active workspace. */
  loadProject: (projectId: string) => Promise<void>;
  /** Directly set active project id + name (for pages that already hold the data). */
  setActiveProject: (id: string, name: string) => void;
  clearActiveProject: () => void;
}

export const ProjectContext = createContext<ProjectContextValue | null>(null);

export function useProject(): ProjectContextValue {
  const ctx = useContext(ProjectContext);
  if (!ctx) throw new Error('useProject must be used within ProjectProvider');
  return ctx;
}
