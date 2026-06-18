import { axiosInstance } from './axiosInstance';
import type { Rule, RuleCreatePayload, RuleListResponse, RuleUpdatePayload } from '../types/api';

export interface RuleListFilters {
  rule_type?: string;
  is_active?: boolean;
}

export const ruleService = {
  async getByProject(projectId: string, filters?: RuleListFilters): Promise<Rule[]> {
    const params: Record<string, string | boolean> = {};
    if (filters?.rule_type) params.rule_type = filters.rule_type;
    if (filters?.is_active !== undefined) params.is_active = filters.is_active;

    const { data } = await axiosInstance.get<RuleListResponse>(
      `/projects/${projectId}/rules`,
      { params },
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
