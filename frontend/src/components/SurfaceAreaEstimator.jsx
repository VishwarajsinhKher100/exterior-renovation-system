import React, { useEffect, useMemo, useState } from "react";
import { fetchProjectMeasurements, saveProjectMeasurements } from "../api/measurementsApi";

const METHOD_META = {
  user_measured: { label: "User measured", badge: "bg-emerald-100 text-emerald-800" },
  reference_based: { label: "Reference-based estimate", badge: "bg-sky-100 text-sky-800" },
  assumption_based: { label: "Assumption-based estimate", badge: "bg-amber-100 text-amber-800" },
  manual_correction: { label: "Manual correction", badge: "bg-purple-100 text-purple-800" },
};

function getPixelBounds(region, imageDimensions) {
  const points = region.polygon_coordinates || region.polygon || [];
  const imageWidth = Number(imageDimensions?.width);
  const imageHeight = Number(imageDimensions?.height);
  if (
    points.length < 3 ||
    !Number.isFinite(imageWidth) ||
    !Number.isFinite(imageHeight) ||
    imageWidth <= 0 ||
    imageHeight <= 0
  ) {
    return { pixel_width: null, pixel_height: null, pixel_length: null };
  }

  const xs = points.map((point) => Number(point.x) * imageWidth);
  const ys = points.map((point) => Number(point.y) * imageHeight);
  if (![...xs, ...ys].every(Number.isFinite)) {
    return { pixel_width: null, pixel_height: null, pixel_length: null };
  }
  const pixelWidth = Math.max(...xs) - Math.min(...xs);
  const pixelHeight = Math.max(...ys) - Math.min(...ys);
  if (pixelWidth <= 0 || pixelHeight <= 0) {
    return { pixel_width: null, pixel_height: null, pixel_length: null };
  }
  return {
    pixel_width: pixelWidth,
    pixel_height: pixelHeight,
    pixel_length: Math.max(pixelWidth, pixelHeight),
  };
}

function getRequestErrorMessage(error, fallback) {
  const detail = error?.response?.data?.detail;
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail)) {
    return detail
      .map((issue) => {
        const location = Array.isArray(issue.loc)
          ? issue.loc.filter((part) => part !== "body").join(".")
          : "";
        return [location, issue.msg].filter(Boolean).join(": ");
      })
      .filter(Boolean)
      .join("; ") || fallback;
  }
  if (detail && typeof detail === "object") return JSON.stringify(detail);
  return error?.message || fallback;
}

export default function SurfaceAreaEstimator({
  projectId,
  regions = [],
  imageDimensions,
  onSaved,
}) {
  const [scale, setScale] = useState({
    reference_label: "Standard exterior door",
    real_world_feet: 3,
    pixel_span: 120,
    is_assumption: true,
    plane_note: "Front elevation plane; verify depth and perspective before applying to side walls.",
  });

  const [rows, setRows] = useState([]);
  const [summary, setSummary] = useState(null);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");

  const feetPerPixel = useMemo(() => {
    const rw = Number(scale.real_world_feet);
    const px = Number(scale.pixel_span);
    return rw > 0 && px > 0 ? rw / px : null;
  }, [scale.real_world_feet, scale.pixel_span]);

  useEffect(() => {
    let active = true;
    async function load() {
      try {
        const data = await fetchProjectMeasurements(projectId);
        if (!active) return;
        setSummary(data);
        const existingByRegion = new Map((data.items || []).map((m) => [m.region_id, m]));
        const initialRows = regions
          .filter((r) => !r.is_opening && !r.is_exclusion && !r.exclude_from_area)
          .map((r) => {
            const regionId = r.id ?? r.region_id;
            if (!regionId) {
              throw new Error(`Region "${r.label || r.name || "Unknown"}" has no ID.`);
            }
            const existing = existingByRegion.get(regionId);
            const pixelBounds = getPixelBounds(r, imageDimensions);
            const isLinear = /railing|gate|edge/i.test(r.region_type || "");
            return {
              region_id: regionId,
              region_label: r.label || r.name || `Region ${regionId}`,
              region_type: existing?.region_type || r.region_type || "Main Wall",
              measurement_method: existing?.measurement_method || "assumption_based",
              unit: existing?.unit || (isLinear ? "running ft." : "sq. ft."),
              width: existing?.width ?? "",
              height: existing?.height ?? "",
              pixel_width: pixelBounds.pixel_width,
              pixel_height: pixelBounds.pixel_height,
              pixel_length: pixelBounds.pixel_length,
              depth: existing?.depth ?? "",
              exposed_sides: existing?.exposed_sides ?? 4,
              openings_deducted: existing?.openings_deducted ?? 0,
              reference_or_assumption_note: existing?.reference_or_assumption_note || "",
              confirmed: existing?.confirmed ?? false,
            };
          });
        setRows(initialRows);
      } catch (err) {
        if (active) setError(getRequestErrorMessage(err, "Failed to load measurements."));
      }
    }
    if (projectId) load();
    return () => {
      active = false;
    };
  }, [projectId, regions, imageDimensions]);

  const updateRow = (idx, field, value) => {
    setRows((prev) => prev.map((row, i) => (i === idx ? { ...row, [field]: value } : row)));
  };

  const handleSave = async (e) => {
    e.preventDefault();
    setError("");
    setSaving(true);
    try {
      const payload = {
        reference_scale: feetPerPixel
          ? {
              ...scale,
              real_world_feet: Number(scale.real_world_feet),
              pixel_span: Number(scale.pixel_span),
            }
          : null,
        items: rows.map((r) => ({
          region_id: r.region_id,
          region_type: r.region_type,
          measurement_method: r.measurement_method,
          unit: r.unit,
          width: r.width === "" ? null : Number(r.width),
          height: r.height === "" ? null : Number(r.height),
          pixel_width: r.pixel_width,
          pixel_height: r.pixel_height,
          pixel_length: r.pixel_length,
          depth: r.depth === "" ? null : Number(r.depth),
          exposed_sides: r.exposed_sides === "" ? null : Number(r.exposed_sides),
          openings_deducted: Number(r.openings_deducted || 0),
          reference_or_assumption_note: r.reference_or_assumption_note,
          confirmed: Boolean(r.confirmed),
        })),
      };
      const updated = await saveProjectMeasurements(projectId, payload);
      setSummary(updated);
      if (onSaved) onSaved(updated);
    } catch (err) {
      setError(getRequestErrorMessage(err, "Failed to save measurements."));
    } finally {
      setSaving(false);
    }
  };

  return (
    <form onSubmit={handleSave} className="space-y-6 rounded-xl border border-slate-200 bg-white p-6">
      <div className="rounded-lg border border-amber-300 bg-amber-50 p-4 text-sm text-amber-900">
        <p className="font-semibold">Pre-Construction Estimate Disclaimer</p>
        <p className="mt-1">
          {summary?.disclaimer ||
            "Approximate pre-construction surface area estimate only. Not a certified architectural survey."}
        </p>
      </div>

      {/* Reference Scale & Assumptions Panel */}
      <section className="grid gap-4 rounded-lg bg-slate-50 p-4 md:grid-cols-4">
        <div>
          <label className="block text-xs font-medium text-slate-600">Reference Object</label>
          <input
            className="mt-1 w-full rounded border border-slate-300 px-2.5 py-1.5 text-sm"
            value={scale.reference_label}
            onChange={(e) => setScale({ ...scale, reference_label: e.target.value })}
          />
        </div>
        <div>
          <label className="block text-xs font-medium text-slate-600">Known Span (ft)</label>
          <input
            type="number"
            step="0.01"
            min="0.01"
            className="mt-1 w-full rounded border border-slate-300 px-2.5 py-1.5 text-sm"
            value={scale.real_world_feet}
            onChange={(e) => setScale({ ...scale, real_world_feet: e.target.value })}
          />
        </div>
        <div>
          <label className="block text-xs font-medium text-slate-600">Pixel Span (px)</label>
          <input
            type="number"
            step="1"
            min="1"
            className="mt-1 w-full rounded border border-slate-300 px-2.5 py-1.5 text-sm"
            value={scale.pixel_span}
            onChange={(e) => setScale({ ...scale, pixel_span: e.target.value })}
          />
        </div>
        <div className="flex flex-col justify-center">
          <span className="text-xs font-medium text-slate-600">Computed Scale</span>
          <span className="mt-1 text-sm font-semibold text-slate-900">
            {feetPerPixel ? `${feetPerPixel.toFixed(4)} ft/px` : "Invalid scale"}
          </span>
          <label className="mt-1 flex items-center gap-1.5 text-xs text-slate-600">
            <input
              type="checkbox"
              checked={scale.is_assumption}
              onChange={(e) => setScale({ ...scale, is_assumption: e.target.checked })}
            />
            Labeled as assumption
          </label>
        </div>
      </section>

      {summary?.warnings?.length > 0 && (
        <ul className="list-disc space-y-1 rounded-lg bg-slate-100 p-4 pl-8 text-xs text-slate-700">
          {summary.warnings.map((w, i) => (
            <li key={i}>{w}</li>
          ))}
        </ul>
      )}

      {error && (
        <div role="alert" className="rounded-lg border border-red-300 bg-red-50 p-3 text-sm text-red-800">
          {error}
        </div>
      )}

      {/* Editable Region Dimension Table */}
      <div className="overflow-x-auto">
        <table className="min-w-full divide-y divide-slate-200 text-sm">
          <thead className="bg-slate-50 text-left text-xs uppercase text-slate-500">
            <tr>
              <th className="px-3 py-2">Region</th>
              <th className="px-3 py-2">Method</th>
              <th className="px-3 py-2">W (ft)</th>
              <th className="px-3 py-2">H (ft)</th>
              <th className="px-3 py-2">Depth / Sides</th>
              <th className="px-3 py-2">Openings (sq ft)</th>
              <th className="px-3 py-2">Computed</th>
              <th className="px-3 py-2">Confirmed</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {rows.map((row, idx) => {
              const badge = METHOD_META[row.measurement_method] || METHOD_META.assumption_based;
              const serverItem = summary?.items?.find((i) => i.region_id === row.region_id);
              return (
                <tr key={row.region_id}>
                  <td className="px-3 py-2">
                    <div className="font-medium text-slate-900">{row.region_label}</div>
                    <input
                      className="mt-1 w-full rounded border border-slate-200 px-2 py-0.5 text-xs"
                      placeholder="Assumption / reference note"
                      value={row.reference_or_assumption_note}
                      onChange={(e) => updateRow(idx, "reference_or_assumption_note", e.target.value)}
                    />
                  </td>
                  <td className="px-3 py-2">
                    <select
                      className="rounded border border-slate-300 px-2 py-1 text-xs"
                      value={row.measurement_method}
                      onChange={(e) => updateRow(idx, "measurement_method", e.target.value)}
                    >
                      <option value="user_measured">User measured</option>
                      <option value="reference_based">Reference-based estimate</option>
                      <option value="assumption_based">Assumption-based estimate</option>
                      <option value="manual_correction">Manual correction</option>
                    </select>
                    <span className={`mt-1 inline-block rounded px-2 py-0.5 text-[11px] ${badge.badge}`}>
                      {badge.label}
                    </span>
                  </td>
                  <td className="px-3 py-2">
                    <input
                      type="number"
                      step="0.01"
                      min="0"
                      className="w-20 rounded border border-slate-300 px-2 py-1"
                      value={row.width}
                      onChange={(e) => updateRow(idx, "width", e.target.value)}
                    />
                  </td>
                  <td className="px-3 py-2">
                    <input
                      type="number"
                      step="0.01"
                      min="0"
                      className="w-20 rounded border border-slate-300 px-2 py-1"
                      value={row.height}
                      onChange={(e) => updateRow(idx, "height", e.target.value)}
                    />
                  </td>
                  <td className="px-3 py-2">
                    <div className="flex gap-1">
                      <input
                        type="number"
                        step="0.01"
                        min="0"
                        placeholder="D"
                        className="w-16 rounded border border-slate-300 px-1.5 py-1"
                        value={row.depth}
                        onChange={(e) => updateRow(idx, "depth", e.target.value)}
                      />
                      <input
                        type="number"
                        min="1"
                        max="4"
                        placeholder="Sides"
                        className="w-14 rounded border border-slate-300 px-1.5 py-1"
                        value={row.exposed_sides}
                        onChange={(e) => updateRow(idx, "exposed_sides", e.target.value)}
                      />
                    </div>
                  </td>
                  <td className="px-3 py-2">
                    <input
                      type="number"
                      step="0.01"
                      min="0"
                      className="w-24 rounded border border-slate-300 px-2 py-1"
                      value={row.openings_deducted}
                      onChange={(e) => updateRow(idx, "openings_deducted", e.target.value)}
                    />
                  </td>
                  <td className="px-3 py-2 font-medium text-slate-900">
                    {serverItem ? `${serverItem.area_or_length} ${serverItem.unit}` : "—"}
                  </td>
                  <td className="px-3 py-2 text-center">
                    <input
                      type="checkbox"
                      checked={row.confirmed}
                      onChange={(e) => updateRow(idx, "confirmed", e.target.checked)}
                    />
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>

      {/* Aggregated Summaries */}
      {summary && (
        <section className="grid gap-4 md:grid-cols-3">
          <div className="rounded-lg border border-slate-200 p-4">
            <div className="text-xs text-slate-500">Wall Net Area</div>
            <div className="mt-1 text-xl font-semibold">{summary.wall_net_area_sq_ft} sq. ft.</div>
          </div>
          <div className="rounded-lg border border-slate-200 p-4">
            <div className="text-xs text-slate-500">Deduplicated Cladding Total</div>
            <div className="mt-1 text-xl font-semibold">{summary.cladding_total_sq_ft} sq. ft.</div>
          </div>
          <div className="rounded-lg border border-slate-200 p-4">
            <div className="text-xs text-slate-500">Railings & Linear Runs</div>
            <div className="mt-1 text-xl font-semibold">{summary.railing_running_ft} running ft.</div>
          </div>
        </section>
      )}

      <div className="flex justify-end">
        <button
          type="submit"
          disabled={saving}
          className="rounded-lg bg-slate-900 px-4 py-2 text-sm font-medium text-white hover:bg-slate-800 disabled:opacity-50"
        >
          {saving ? "Saving..." : "Save & Recalculate Measurements"}
        </button>
      </div>
    </form>
  );
}
