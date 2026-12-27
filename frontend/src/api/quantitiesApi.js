import api from "../services/api";

export async function calculateMaterialQuantity(payload) {
  try {
    const res = await api.post("/api/quantities/calculate", payload);
    return res.data;
  } catch (err) {
    const detail = err?.response?.data?.detail;
    const message = Array.isArray(detail)
      ? detail.map((d) => d.msg).filter(Boolean).join(", ")
      : detail || err?.message || "Failed to calculate material quantity";
    throw new Error(message);
  }
}
