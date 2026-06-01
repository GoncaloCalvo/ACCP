import { axiosInstance } from './axiosInstance';
import type { Project, ProjectDetail, ProjectListItem, ProjectListResponse } from '../types/api';

interface CreateProjectPayload {
  name: string;
  description?: string;
}

export const projectService = {
  async getAll(): Promise<ProjectListItem[]> {
    const { data } = await axiosInstance.get<ProjectListResponse>('/projects');
    return data.items;
  },

  async get(projectId: string): Promise<ProjectDetail> {
    const { data } = await axiosInstance.get<ProjectDetail>(`/projects/${projectId}`);
    return data;
  },

  async create(payload: CreateProjectPayload): Promise<Project> {
    const { data } = await axiosInstance.post<Project>('/projects', payload);
    return data;
  },
};
