import api from "../services/api";

export const redesignApi = {
  generate: (projectId, payload) =>
    api.post(`/api/projects/${projectId}/redesign`, payload, { timeout: 60000 }),

  getPreview: (projectId, params = {}) =>
    api.get(`/api/projects/${projectId}/redesign`, { params }),
};
