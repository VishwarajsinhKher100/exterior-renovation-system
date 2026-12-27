import api from "../services/api";

export const fetchProjectMeasurements = async (projectId) => {
  const { data } = await api.get(`/api/projects/${projectId}/measurements`);
  return data;
};

export const saveProjectMeasurements = async (projectId, payload) => {
  const { data } = await api.post(`/api/projects/${projectId}/measurements`, payload);
  return data;
};
