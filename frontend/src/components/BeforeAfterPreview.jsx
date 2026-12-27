import React, { useEffect, useState } from "react";
import { redesignApi } from "../api/redesignApi";
import { resolveApiUrl } from "../services/api";

export default function BeforeAfterPreview({
  projectId,
  originalImageSrc,
  versions = [],
  activeVersionNumber = 1,
  onSelectVersion,
  onChangeMaterials,
}) {
  const [selectedVersion, setSelectedVersion] = useState(activeVersionNumber);
  const [mode, setMode] = useState("overlay"); // "overlay" | "ai_inpainting" | "auto"
  const [compareView, setCompareView] = useState("slider"); // "slider" | "side_by_side"
  const [sliderPos, setSliderPos] = useState(50);
  const [blendStrength, setBlendStrength] = useState(0.65);

  const [preview, setPreview] = useState(null);
  const [loading, setLoading] = useState(false);
  const [generating, setGenerating] = useState(false);
  const [error, setError] = useState(null);

  useEffect(() => {
    setSelectedVersion(activeVersionNumber);
  }, [activeVersionNumber]);

  const fetchSavedPreview = async (verNum) => {
    if (!projectId) return;
    setLoading(true);
    setError(null);
    try {
      const { data } = await redesignApi.getPreview(projectId, { design_version: verNum });
      setPreview(data);
    } catch (err) {
      if (err.response?.status === 404) {
        setPreview(null);
      } else {
        setError(err.response?.data?.detail || "Failed to load saved preview.");
      }
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchSavedPreview(selectedVersion);
  }, [projectId, selectedVersion]);

  const handleGenerate = async () => {
    setGenerating(true);
    setError(null);
    try {
      const { data } = await redesignApi.generate(projectId, {
        design_version: selectedVersion,
        mode,
        blend_strength: blendStrength,
      });
      setPreview(data);
    } catch (err) {
      setError(err.response?.data?.detail || "Redesign generation failed.");
    } finally {
      setGenerating(false);
    }
  };

  const beforeSrc = resolveApiUrl(preview?.original_url || originalImageSrc || "");
  const afterSrc = preview?.output_url ? resolveApiUrl(preview.output_url) : null;

  return (
    <section className="mx-auto w-full max-w-6xl space-y-5 rounded-xl border border-slate-200 bg-white p-6 shadow-sm">
      <div className="flex flex-wrap items-center justify-between gap-4 border-b pb-4">
        <div>
          <h2 className="text-lg font-semibold text-slate-900">
            Before &amp; After Renovation Preview
          </h2>
          <p className="mt-1 text-xs text-amber-800">
            Conceptual approximation/preview only — not a physically accurate render or
            construction-ready architectural drawing.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          {preview && (
            <span className="rounded-full bg-slate-100 px-3 py-1 text-xs font-medium text-slate-800">
              Mode: {preview.mode}
              {preview.fallback_used ? " (fallback)" : ""}
            </span>
          )}
          <button
            type="button"
            onClick={onChangeMaterials}
            className="rounded-lg border border-slate-300 px-3 py-1.5 text-xs font-semibold text-slate-700 hover:bg-slate-50"
          >
            Regenerate / Change Materials
          </button>
        </div>
      </div>

      {/* Controls Bar */}
      <div className="flex flex-wrap items-center justify-between gap-4 rounded-lg bg-slate-50 p-3 text-sm">
        <div className="flex flex-wrap items-center gap-2">
          <span className="text-xs font-semibold text-slate-600">Design Version:</span>
          {(versions.length ? versions : [{ version_number: selectedVersion, label: `Design ${selectedVersion}` }]).map(
            (v) => (
              <button
                key={v.version_number}
                type="button"
                onClick={() => {
                  setSelectedVersion(v.version_number);
                  onSelectVersion?.(v.version_number);
                }}
                className={`rounded-md px-3 py-1 text-xs font-medium ${
                  selectedVersion === v.version_number
                    ? "bg-slate-900 text-white"
                    : "bg-white text-slate-700 border"
                }`}
              >
                {v.label || `Design ${v.version_number}`}
              </button>
            )
          )}
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <select
            value={mode}
            onChange={(e) => setMode(e.target.value)}
            className="rounded-md border bg-white px-2.5 py-1.5 text-xs"
          >
            <option value="overlay">Overlay (MVP)</option>
            <option value="auto">Auto (AI + Fallback)</option>
            <option value="ai_inpainting">AI Inpainting</option>
          </select>

          <button
            type="button"
            onClick={() => setCompareView(compareView === "slider" ? "side_by_side" : "slider")}
            className="rounded-md border bg-white px-3 py-1.5 text-xs font-medium text-slate-700"
          >
            {compareView === "slider" ? "Side-by-Side" : "Slider View"}
          </button>

          <button
            type="button"
            disabled={generating}
            onClick={handleGenerate}
            className="rounded-md bg-blue-600 px-4 py-1.5 text-xs font-semibold text-white hover:bg-blue-700 disabled:opacity-50"
          >
            {generating ? "Generating..." : "Generate Preview"}
          </button>
        </div>
      </div>

      {error && (
        <div role="alert" className="rounded-md border border-red-200 bg-red-50 p-3 text-xs text-red-800">
          {error}
        </div>
      )}

      {preview?.warning_message && (
        <div className="rounded-md border border-amber-200 bg-amber-50 p-3 text-xs text-amber-900">
          {preview.warning_message}
        </div>
      )}

      {/* Comparison Stage */}
      {loading || generating ? (
        <div className="flex h-80 items-center justify-center rounded-lg border bg-slate-50 text-sm text-slate-500">
          {generating ? "Rendering redesigned exterior preview..." : "Loading preview..."}
        </div>
      ) : !afterSrc ? (
        <div className="flex h-80 flex-col items-center justify-center gap-2 rounded-lg border border-dashed bg-slate-50 text-sm text-slate-500">
          <p>No preview generated yet for Design {selectedVersion}.</p>
          <button
            type="button"
            onClick={handleGenerate}
            className="rounded-md bg-slate-900 px-4 py-2 text-xs font-semibold text-white"
          >
            Generate Preview Now
          </button>
        </div>
      ) : compareView === "side_by_side" ? (
        <div className="grid gap-4 md:grid-cols-2">
          <figure className="space-y-1">
            <img src={beforeSrc} alt="Original house" className="h-96 w-full rounded-lg object-cover border" />
            <figcaption className="text-xs font-medium text-slate-600">Before (Original)</figcaption>
          </figure>
          <figure className="space-y-1">
            <img src={afterSrc} alt="Redesigned house" className="h-96 w-full rounded-lg object-cover border" />
            <figcaption className="text-xs font-medium text-slate-600">After ({preview.mode})</figcaption>
          </figure>
        </div>
      ) : (
        <div className="space-y-3">
          <div className="relative h-96 w-full overflow-hidden rounded-lg border bg-slate-900">
            <img src={afterSrc} alt="Redesigned house" className="absolute inset-0 h-full w-full object-cover" />
            <div
              className="absolute inset-0 overflow-hidden"
              style={{ clipPath: `inset(0 ${100 - sliderPos}% 0 0)` }}
            >
              <img src={beforeSrc} alt="Original house" className="h-full w-full object-cover" />
            </div>
          </div>
          <label className="flex items-center gap-3 text-xs text-slate-600">
            <span>Before / After Slider: {sliderPos}%</span>
            <input
              type="range"
              min={0}
              max={100}
              value={sliderPos}
              onChange={(e) => setSliderPos(Number(e.target.value))}
              className="flex-1"
            />
          </label>
        </div>
      )}

      {/* Selected Material Summary */}
      {preview?.materials_summary?.length > 0 && (
        <div className="rounded-lg border p-3">
          <h3 className="mb-2 text-xs font-semibold uppercase tracking-wide text-slate-500">
            Materials Used in Preview
          </h3>
          <div className="flex flex-wrap gap-2">
            {preview.materials_summary.map((m) => (
              <span
                key={m.region_id}
                className={`rounded-md px-2.5 py-1 text-xs ${
                  m.excluded_opening
                    ? "bg-amber-50 text-amber-900 border border-amber-200"
                    : "bg-slate-100 text-slate-800"
                }`}
              >
                {m.region_name}: <strong>{m.material_name}</strong>
                {m.excluded_opening ? " (excluded opening)" : ""}
              </span>
            ))}
          </div>
        </div>
      )}
    </section>
  );
}
