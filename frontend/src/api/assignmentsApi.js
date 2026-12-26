import axios from "axios";

const api = axios.create({
  baseURL: import.meta.env.VITE_API_BASE_URL || "",
});

export const assignmentsApi = {
  getAssignments: (projectId, versionId = null) =>
    api.get(`/api/projects/${projectId}/assignments`, {
      params: versionId ? { version_id: versionId } : {},
    }),

  upsertAssignment: (projectId, payload) =>
    api.post(`/api/projects/${projectId}/assignments`, payload),

  removeAssignment: (projectId, regionId, versionId = null) =>
    api.delete(`/api/projects/${projectId}/assignments/${regionId}`, {
      params: versionId ? { version_id: versionId } : {},
    }),

  refreshRates: (projectId, payload) =>
    api.post(`/api/projects/${projectId}/assignments/refresh-rates`, payload),

  createVersion: (projectId, payload) =>
    api.post(`/api/projects/${projectId}/versions`, payload),

  activateVersion: (projectId, versionId) =>
    api.post(`/api/projects/${projectId}/versions/${versionId}/activate`),
};
