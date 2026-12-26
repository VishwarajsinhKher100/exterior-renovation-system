import { useCallback, useEffect, useRef, useState } from "react";
import { parseUploadError, uploadProjectImage } from "../services/api";
import {
  readImageDimensions,
  validateImageFormat,
} from "../utils/imageValidation";

const API_BASE = import.meta.env.VITE_API_URL || "http://127.0.0.1:8000";

const revokeSafeUrl = (url) => {
  if (url && url.startsWith("blob:")) {
    URL.revokeObjectURL(url);
  }
};

const resolveMediaUrl = (url) => {
  if (!url) return null;
  if (
    url.startsWith("http://") ||
    url.startsWith("https://") ||
    url.startsWith("blob:")
  ) {
    return url;
  }
  return `${API_BASE}${url.startsWith("/") ? "" : "/"}${url}`;
};

/**
 * Manages client validation, preview object URLs, upload state,
 * server quality warnings/errors, and persisted project state.
 */
export function useProjectImageUpload({ projectState, onProjectStateChange }) {
  const [selectedFile, setSelectedFile] = useState(null);
  const [localPreviewUrl, setLocalPreviewUrl] = useState(null);
  const [dimensions, setDimensions] = useState(projectState?.dimensions || null);
  const [status, setStatus] = useState(
    projectState?.project_id ? "uploaded" : "idle"
  );
  const [uploadProgress, setUploadProgress] = useState(0);
  const [errorMessage, setErrorMessage] = useState(null);
  const [serverIssues, setServerIssues] = useState([]);
  const [isDragging, setIsDragging] = useState(false);

  const previewRef = useRef(localPreviewUrl);
  previewRef.current = localPreviewUrl;

  const projectStateRef = useRef(projectState);
  projectStateRef.current = projectState;

  const abortControllerRef = useRef(null);

  useEffect(() => {
    return () => {
      revokeSafeUrl(previewRef.current);
      abortControllerRef.current?.abort();
    };
  }, []);

  const uploadFile = useCallback(
    async (file, dims) => {
      abortControllerRef.current?.abort();
      const controller = new AbortController();
      abortControllerRef.current = controller;

      const prevState = projectStateRef.current || {};

      setStatus("uploading");
      setUploadProgress(0);
      setErrorMessage(null);
      setServerIssues([]);

      try {
        const response = await uploadProjectImage({
          file,
          projectId: prevState.project_id,
          signal: controller.signal,
          onUploadProgress: (pct) => setUploadProgress(pct),
        });

        const returnedProjectId =
          response?.project_id ??
          response?.projectId ??
          prevState.project_id ??
          null;

        const previewPath =
          response?.image_metadata?.preview_url ??
          response?.preview_url ??
          response?.preview_path ??
          response?.image_url ??
          prevState.preview_path ??
          null;

        const rawQuality = response?.quality ?? response?.validation ?? null;
        const warnings = Array.isArray(rawQuality?.warnings)
          ? rawQuality.warnings
          : [];
        const errors = Array.isArray(rawQuality?.errors) ? rawQuality.errors : [];
        const issueMessages = Array.isArray(rawQuality?.messages)
          ? rawQuality.messages
          : Array.isArray(rawQuality?.issues)
            ? rawQuality.issues
            : warnings.length > 0
              ? warnings.map((w) => (typeof w === "string" ? w : w?.message)).filter(Boolean)
              : Array.isArray(response?.warnings)
                ? response.warnings
                : [];

        const qualityStatus =
          rawQuality?.status ??
          (errors.length > 0 || rawQuality?.is_valid === false
            ? "failed"
            : warnings.length > 0 || issueMessages.length > 0 || rawQuality?.passed === false
              ? "warning"
              : "passed");

        const normalizedQuality = rawQuality
          ? {
              ...rawQuality,
              status: qualityStatus,
              warnings,
              errors,
              messages: issueMessages,
            }
          : null;

        const metadata = response?.metadata ??
          response?.image_metadata ?? {
            filename: file.name,
            size: file.size,
            mime_type: file.type,
            dimensions: dims || response?.dimensions || null,
          };

        onProjectStateChange?.({
          ...prevState,
          project_id: returnedProjectId,
          preview_path: previewPath,
          image_metadata: metadata,
          dimensions: dims || metadata?.dimensions || null,
          quality: normalizedQuality,
          quality_issues: issueMessages,
          quality_passed: qualityStatus === "passed",
        });

        if (qualityStatus === "failed") {
          setErrorMessage(
            issueMessages[0] || "Image failed server quality validation."
          );
          setServerIssues(
            errors.map((e) => (typeof e === "string" ? e : e?.message)).filter(Boolean)
          );
          setStatus("error");
        } else if (qualityStatus === "warning") {
          setServerIssues(issueMessages);
          setStatus("warning");
          setUploadProgress(100);
        } else {
          setServerIssues([]);
          setStatus("uploaded");
          setUploadProgress(100);
        }
      } catch (err) {
        if (controller.signal.aborted) return;
        const parsed = parseUploadError(err);
        setErrorMessage(parsed.message);
        setServerIssues(parsed.issues);
        setStatus("error");
      }
    },
    [onProjectStateChange]
  );

  const handleFileSelected = useCallback(
    async (file) => {
      if (!file) return;

      setStatus("validating");
      setErrorMessage(null);
      setServerIssues([]);

      const formatCheck = validateImageFormat(file);
      if (!formatCheck.valid) {
        setStatus("error");
        setErrorMessage(formatCheck.error);
        return;
      }

      revokeSafeUrl(previewRef.current);
      const objectUrl = URL.createObjectURL(file);
      setLocalPreviewUrl(objectUrl);
      setSelectedFile(file);

      const dims = await readImageDimensions(objectUrl);
      setDimensions(dims);

      await uploadFile(file, dims);
    },
    [uploadFile]
  );

  const retryUpload = useCallback(() => {
    if (selectedFile) {
      uploadFile(selectedFile, dimensions);
    }
  }, [dimensions, selectedFile, uploadFile]);

  const clearSelection = useCallback(() => {
    abortControllerRef.current?.abort();
    revokeSafeUrl(previewRef.current);
    setLocalPreviewUrl(null);
    setSelectedFile(null);
    setDimensions(null);
    setUploadProgress(0);
    setErrorMessage(null);
    setServerIssues([]);
    setStatus("idle");

    const prevState = projectStateRef.current || {};
    onProjectStateChange?.({
      ...prevState,
      preview_path: null,
      image_metadata: null,
      dimensions: null,
      quality: null,
      quality_issues: [],
      quality_passed: false,
    });
  }, [onProjectStateChange]);

  const activePreviewSrc =
    localPreviewUrl || resolveMediaUrl(projectState?.preview_path) || null;
  const activeMetadata = selectedFile
    ? {
        filename: selectedFile.name,
        size: selectedFile.size,
        mime_type: selectedFile.type,
      }
    : projectState?.image_metadata || null;

  const canContinue =
    Boolean(projectState?.project_id) &&
    Boolean(activePreviewSrc) &&
    status !== "uploading" &&
    status !== "validating" &&
    status !== "error";

  return {
    selectedFile,
    activePreviewSrc,
    activeMetadata,
    dimensions,
    status,
    uploadProgress,
    errorMessage,
    serverIssues,
    isDragging,
    setIsDragging,
    canContinue,
    handleFileSelected,
    retryUpload,
    clearSelection,
  };
}
