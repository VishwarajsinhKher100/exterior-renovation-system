import axios from "axios";

const api = axios.create({
  baseURL: import.meta.env.VITE_API_URL || "http://127.0.0.1:8000",
  timeout: 15000,
});

export const checkBackendHealth = async () => {
  const { data } = await api.get("/");
  return data;
};

export default api;
