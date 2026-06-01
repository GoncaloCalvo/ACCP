import { axiosInstance } from './axiosInstance';
import type { Rule, RuleCreatePayload, RuleListResponse, RuleUpdatePayload } from '../types/api';

export const ruleService = {
  async getByProject(projectId: string): Promise<Rule[]> {
    const { data } = await axiosInstance.get<RuleListResponse>(
      `/projects/${projectId}/rules`,
    );
    return data.items;
  },

  async create(projectId: string, payload: RuleCreatePayload): Promise<Rule> {
    const { data } = await axiosInstance.post<Rule>(
      `/projects/${projectId}/rules`,
      payload,
    );
    return data;
  },

  async update(projectId: string, ruleId: string, payload: RuleUpdatePayload): Promise<Rule> {
    const { data } = await axiosInstance.put<Rule>(
      `/projects/${projectId}/rules/${ruleId}`,
      payload,
    );
    return data;
  },

  async delete(projectId: string, ruleId: string): Promise<void> {
    await axiosInstance.delete(`/projects/${projectId}/rules/${ruleId}`);
  },
};
