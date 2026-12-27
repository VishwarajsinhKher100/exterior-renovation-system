import axios from "axios";

const api = axios.create({
  baseURL: import.meta.env.VITE_API_URL || "http://127.0.0.1:8000",
  timeout: 15000,
});

export const checkBackendHealth = async () => {
  const { data } = await api.get("/");
  return data;
};

export const resolveApiUrl = (path) =>
  new URL(path, api.defaults.baseURL || window.location.origin).toString();

/**
 * Normalizes backend error responses (FastAPI detail strings, lists, dicts, or structured payloads)
 * into a clean UI-friendly structure without discarding field/quality messages.
 */
export const parseUploadError = (error) => {
  if (axios.isAxiosError(error)) {
    if (!error.response) {
      return {
        message:
          "Unable to reach the server. Check your connection and try uploading again.",
        issues: [],
        code: "NETWORK_ERROR",
      };
    }

    const data = error.response.data;
    const detailObj =
      data?.detail && typeof data.detail === "object" && !Array.isArray(data.detail)
        ? data.detail
        : null;

    const issues = [];

    if (Array.isArray(data?.issues)) {
      issues.push(...data.issues.map(String));
    }
    if (Array.isArray(detailObj?.issues)) {
      issues.push(...detailObj.issues.map(String));
    }
    if (Array.isArray(data?.detail)) {
      for (const item of data.detail) {
        if (typeof item === "string") issues.push(item);
        else if (item?.msg) issues.push(item.msg);
      }
    } else if (typeof data?.detail === "string") {
      issues.push(data.detail);
    }

    const message =
      detailObj?.message ||
      data?.message ||
      (typeof data?.detail === "string" ? data.detail : null) ||
      `Upload failed (HTTP ${error.response.status}). Please try another image.`;

    return {
      message,
      issues,
      code: detailObj?.code || data?.code || `HTTP_${error.response.status}`,
    };
  }

  return {
    message: error?.message || "Unexpected error while uploading the image.",
    issues: [],
    code: "UNKNOWN_ERROR",
  };
};

/**
 * General API error parser for project CRUD and dashboard requests.
 */
export const parseApiError = (error, fallback = "Request failed. Please try again.") => {
  if (axios.isAxiosError(error)) {
    if (!error.response) {
      return {
        message: "Unable to reach the server. Check your connection and try again.",
        code: "NETWORK_ERROR",
        status: null,
      };
    }
    const data = error.response.data;
    const detail = data?.detail;
    const message =
      (typeof detail === "object" && detail?.message) ||
      (typeof detail === "string" && detail) ||
      data?.message ||
      `${fallback} (HTTP ${error.response.status}).`;
    return {
      message,
      code: data?.code || `HTTP_${error.response.status}`,
      status: error.response.status,
    };
  }
  return { message: error?.message || fallback, code: "UNKNOWN_ERROR", status: null };
};

export const fetchProjects = async ({ signal } = {}) => {
  const { data } = await api.get("/api/projects", { signal });
  if (Array.isArray(data)) return data;
  return data?.projects || data?.items || [];
};

export const createProject = async ({ name, signal } = {}) => {
  const payload = { name: (name || "Untitled Renovation").trim() };
  const { data } = await api.post("/api/projects", payload, { signal });
  return data;
};

export const deleteProject = async (projectId, { signal } = {}) => {
  await api.delete(`/api/projects/${projectId}`, { signal });
};

/**
 * Fetches materials from GET /api/materials with optional category filter and search query.
 */
export const fetchMaterials = async ({ category, search, signal } = {}) => {
  const params = {};
  if (category && category !== "All") params.category = category;
  if (search && search.trim()) params.search = search.trim();
  const { data } = await api.get("/api/materials", { params, signal });
  return Array.isArray(data) ? data : data?.materials || [];
};

export const fetchMaterialById = async (materialId, { signal } = {}) => {
  const { data } = await api.get(`/api/materials/${materialId}`, { signal });
  return data;
};

/**
 * Uploads the exterior house photo to POST /api/projects/upload.
 * Supports optional existing projectId to attach/replace the image on an existing project.
 */
export const uploadProjectImage = async ({
  file,
  projectId,
  onUploadProgress,
  signal,
}) => {
  const formData = new FormData();
  formData.append("file", file);
  if (projectId) {
    formData.append("project_id", projectId);
  }

  const { data } = await api.post("/api/projects/upload", formData, {
    timeout: 30000,
    signal,
    onUploadProgress: (event) => {
      if (!onUploadProgress || !event.total) return;
      const percent = Math.round((event.loaded * 100) / event.total);
      onUploadProgress(percent);
    },
  });

  return data;
};

export const fetchProjectRegions = async (projectId) => {
  const { data } = await api.get(`/api/projects/${projectId}/regions`);
  return data;
};

export const createProjectRegion = async (projectId, payload) => {
  const { data } = await api.post(`/api/projects/${projectId}/regions`, payload);
  return data;
};

export const updateProjectRegion = async (projectId, regionId, payload) => {
  const { data } = await api.put(
    `/api/projects/${projectId}/regions/${regionId}`,
    payload
  );
  return data;
};

export const deleteProjectRegion = async (projectId, regionId) => {
  await api.delete(`/api/projects/${projectId}/regions/${regionId}`);
};

export const requestRegionSegmentAssist = async (projectId, payload) => {
  const { data } = await api.post(
    `/api/projects/${projectId}/regions/segment-assist`,
    payload,
    { timeout: 25000 }
  );
  return data;
};

export default api;
