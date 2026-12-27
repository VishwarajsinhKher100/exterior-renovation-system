import api from "../services/api";

export async function calculateCostEstimate(payload) {
  const res = await api.post("/api/estimation/calculate", payload);
  return res.data;
}

export async function fetchSavedEstimate(projectId, designVersion = 1) {
  const res = await api.get(`/api/estimation/${projectId}`, {
    params: { design_version: designVersion },
  });
  return res.data;
}
