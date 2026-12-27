import React, { useState } from "react";
import axios from "axios";

const API_BASE_URL = import.meta.env.VITE_API_URL || "http://127.0.0.1:8000";

function sanitizeFilename(name) {
  const cleaned = (name || "project").trim().replace(/[^A-Za-z0-9._-]+/g, "_").replace(/^_+|_+$/g, "");
  return cleaned || "project";
}

function readBlobText(blob) {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(String(reader.result || ""));
    reader.onerror = () => reject(reader.error || new Error("Unable to read PDF response."));
    reader.readAsText(blob);
  });
}

export default function DownloadReportButton({
  projectId,
  projectName,
  designVersion,
  apiBaseUrl = API_BASE_URL,
}) {
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  async function handleDownload() {
    setError("");
    if (!projectId) {
      setError("Project not found. Unable to generate report.");
      return;
    }
    setLoading(true);
    let objectUrl = "";

    try {
      const baseUrl = apiBaseUrl.replace(/\/+$/, "");
      const response = await axios.get(`${baseUrl}/api/projects/${encodeURIComponent(projectId)}/report`, {
        params: designVersion ? { design_version: designVersion } : undefined,
        responseType: "blob",
      });

      const blob =
        response.data instanceof Blob
          ? response.data
          : new Blob([response.data], { type: "application/pdf" });
      if ((await readBlobText(blob.slice(0, 5))) !== "%PDF-") {
        setError("The server did not return a valid PDF. Please try again.");
        return;
      }
      objectUrl = window.URL.createObjectURL(blob);

      const link = document.createElement("a");
      link.href = objectUrl;
      const disposition = response.headers?.["content-disposition"];
      const serverFilename = disposition?.match(/filename="?([^";]+)"?/i)?.[1];
      link.download = serverFilename || `${sanitizeFilename(projectName)}_renovation_report.pdf`;
      document.body.appendChild(link);
      link.click();
      link.remove();
      window.setTimeout(() => window.URL.revokeObjectURL(objectUrl), 1000);
      objectUrl = "";
    } catch (err) {
      const message =
        err?.response?.status === 404
          ? "Project not found. Unable to generate report."
          : "Failed to generate or download the PDF report. Please try again.";
      setError(message);
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="flex flex-col items-start gap-2">
      <button
        type="button"
        onClick={handleDownload}
        disabled={loading}
        className="inline-flex items-center gap-2 rounded-lg bg-teal-700 px-4 py-2 text-sm font-medium text-white transition hover:bg-teal-800 disabled:cursor-not-allowed disabled:opacity-60"
      >
        {loading ? "Generating PDF Report..." : "Download Report"}
      </button>
      {error ? (
        <p role="alert" className="text-sm text-red-600">
          {error}
        </p>
      ) : null}
    </div>
  );
}
