import { axiosInstance } from './axiosInstance';
import type {
  AnalysisRequest,
  AnalysisSubmitResponse,
  Report,
  ReportListResponse,
} from '../types/api';

export const reportService = {
  /** Submit a new analysis job. Returns immediately with report_id and PENDING status. */
  async enqueue(payload: AnalysisRequest): Promise<AnalysisSubmitResponse> {
    const { data } = await axiosInstance.post<AnalysisSubmitResponse>('/analyze', payload);
    return data;
  },

  /** Poll this to check job status. Returns PENDING → COMPLETE or FAILED. */
  async getDetails(reportId: string): Promise<Report> {
    const { data } = await axiosInstance.get<Report>(`/analyze/${reportId}`);
    return data;
  },

  /** List all past analyses for a project, newest first. */
  async listForProject(projectId: string): Promise<ReportListResponse> {
    const { data } = await axiosInstance.get<ReportListResponse>(
      `/projects/${projectId}/reports`,
    );
    return data;
  },
};
