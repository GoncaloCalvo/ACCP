import { axiosInstance } from './axiosInstance';
import type {
  DocumentListItem,
  DocumentListResponse,
  DocumentText,
  DocumentUploadResponse,
} from '../types/api';

export const documentService = {
  /** List a project's documents (with their latest version), newest first. */
  async listForProject(projectId: string): Promise<DocumentListItem[]> {
    const { data } = await axiosInstance.get<DocumentListResponse>(
      `/projects/${projectId}/documents`,
    );
    return data.items;
  },

  /** The extracted plain text of one version (what the analysis read). */
  async getVersionText(documentId: string, versionId: string): Promise<DocumentText> {
    const { data } = await axiosInstance.get<DocumentText>(
      `/documents/${documentId}/versions/${versionId}/text`,
    );
    return data;
  },

  /**
   * Upload a manuscript file. The backend ingests asynchronously and returns
   * document_id + version_id immediately (202). Pass onProgress to drive a
   * progress bar via Axios upload events.
   */
  async upload(
    projectId: string,
    title: string,
    documentType: string,
    file: File,
    onProgress?: (percent: number) => void,
  ): Promise<DocumentUploadResponse> {
    const form = new FormData();
    form.append('file', file);
    form.append('project_id', projectId);
    form.append('title', title);
    form.append('document_type', documentType);

    const { data } = await axiosInstance.post<DocumentUploadResponse>(
      '/documents/upload',
      form,
      {
        headers: { 'Content-Type': 'multipart/form-data' },
        onUploadProgress: (event) => {
          if (onProgress && event.total) {
            onProgress(Math.round((event.loaded / event.total) * 100));
          }
        },
      },
    );

    return data;
  },
};
