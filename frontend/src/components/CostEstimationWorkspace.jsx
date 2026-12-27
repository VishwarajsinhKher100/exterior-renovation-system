import { useEffect, useMemo, useRef, useState } from "react";
import { calculateCostEstimate, fetchSavedEstimate } from "../api/estimationApi";

const formatINR = (amount) =>
  new Intl.NumberFormat("en-IN", {
    style: "currency",
    currency: "INR",
    maximumFractionDigits: 2,
  }).format(Number(amount || 0));

function buildDefaultLines(regions = [], measurements = null) {
  const regionMap = new Map(
    (measurements?.regions || measurements?.items || []).map((m) => [
      String(m.region_id ?? m.id),
      m,
    ])
  );

  if (!regions.length) {
    return [
      {
        region_id: "default-wall",
        building_section: "Front Elevation Wall",
        material_name: "Exterior Acrylic Paint",
        material_type: "paint",
        area_or_length: measurements?.total_area_sq_ft || 200,
        is_linear: false,
        material_rate: 350,
        labour_rate: 20,
        labour_method: "area",
        coverage: 100,
        wastage_percentage: 10,
        coats: 2,
        allowance_length: 0,
      },
    ];
  }

  return regions.map((region, idx) => {
    const rid = region.region_id ?? region.id ?? `region-${idx}`;
    const m = regionMap.get(String(rid));
    const areaOrLength =
      m?.area_sq_ft ?? m?.length_ft ?? region.area_sq_ft ?? 150;
    const rawCat = (region.material_category || region.category || "paint").toLowerCase();
    const isLinear = rawCat.includes("railing");

    return {
      region_id: rid,
      building_section: region.label || region.name || `Section ${idx + 1}`,
      material_name: region.material_name || "Assigned Exterior Material",
      material_type: isLinear ? "railings" : rawCat.includes("tile") ? "tiles" : rawCat.includes("stone") || rawCat.includes("clad") ? "stone_cladding" : "paint",
      area_or_length: Number(areaOrLength) > 0 ? Number(areaOrLength) : 100,
      is_linear: isLinear,
      material_rate: isLinear ? 450 : 350,
      labour_rate: isLinear ? 80 : 20,
      labour_method: isLinear ? "quantity" : "area",
      coverage: isLinear ? 1 : 100,
      wastage_percentage: 10,
      coats: 2,
      allowance_length: 0,
    };
  });
}

export default function CostEstimationWorkspace({
  projectId,
  designVersion = 1,
  regions = [],
  measurements = null,
}) {
  const [lines, setLines] = useState(() => buildDefaultLines(regions, measurements));
  const [selectedIdx, setSelectedIdx] = useState(0);
  const [estimate, setEstimate] = useState(null);
  const [loading, setLoading] = useState(false);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
  const debounceRef = useRef(null);

  useEffect(() => {
    if (!projectId) return;
    let cancelled = false;
    fetchSavedEstimate(projectId, designVersion)
      .then((saved) => {
        if (!cancelled && saved?.lines?.length) {
          setEstimate(saved);
        }
      })
      .catch(() => {
        // No saved estimate yet; live calculation will populate on mount
      });
    return () => {
      cancelled = true;
    };
  }, [projectId, designVersion]);

  const payloadLines = useMemo(
    () =>
      lines.map((line) => ({
        region_id: line.region_id,
        building_section: line.building_section,
        material_name: line.material_name,
        material_type: line.material_type,
        area_or_length: Number(line.area_or_length),
        is_linear: Boolean(line.is_linear),
        material_rate: Number(line.material_rate),
        labour_rate: Number(line.labour_rate),
        labour_method: line.labour_method,
        coverage: Number(line.coverage),
        wastage_percentage: Number(line.wastage_percentage),
        coats: Number(line.coats),
        tile_dimensions:
          line.material_type === "tiles"
            ? {
                width_ft: Number(line.tile_width_ft || 2),
                height_ft: Number(line.tile_height_ft || 2),
              }
            : null,
        quantity_assumptions: {
          allowance_length: Number(line.allowance_length || 0),
          rounding_mode: line.material_type === "tiles" ? "ceil" : "none",
        },
      })),
    [lines]
  );

  useEffect(() => {
    if (debounceRef.current) clearTimeout(debounceRef.current);
    debounceRef.current = setTimeout(async () => {
      setLoading(true);
      setError("");
      try {
        const res = await calculateCostEstimate({
          project_id: projectId,
          design_version: designVersion,
          save: false,
          lines: payloadLines,
        });
        setEstimate(res);
      } catch (err) {
        const detail = err?.response?.data?.detail;
        setError(
          Array.isArray(detail)
            ? detail.map((d) => d.msg).join(", ")
            : detail || err.message || "Failed to calculate estimate"
        );
      } finally {
        setLoading(false);
      }
    }, 250);

    return () => clearTimeout(debounceRef.current);
  }, [payloadLines, projectId, designVersion]);

  function updateSelectedLine(patch) {
    setLines((prev) =>
      prev.map((item, i) => (i === selectedIdx ? { ...item, ...patch } : item))
    );
  }

  async function handleSaveEstimate() {
    setSaving(true);
    setError("");
    try {
      const res = await calculateCostEstimate({
        project_id: projectId,
        design_version: designVersion,
        save: true,
        lines: payloadLines,
      });
      setEstimate(res);
    } catch (err) {
      setError(err?.response?.data?.detail || err.message || "Failed to save estimate");
    } finally {
      setSaving(false);
    }
  }

  const activeLine = lines[selectedIdx] || lines[0];

  return (
    <section
      id="cost-estimation"
      className="scroll-mt-6 space-y-5 rounded-xl border border-slate-200 bg-white p-6 shadow-sm"
    >
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-lg font-semibold text-slate-900">
            Renovation Cost Estimation (Step 10)
          </h2>
          <p className="text-xs text-slate-600">
            Rates are configurable sample values for planning purposes, not verified contractor quotations.
          </p>
        </div>
        <button
          type="button"
          onClick={handleSaveEstimate}
          disabled={saving || loading}
          className="rounded-lg bg-slate-900 px-4 py-2 text-xs font-semibold text-white hover:bg-slate-800 disabled:opacity-50"
        >
          {saving ? "Saving..." : "Save Project Estimate"}
        </button>
      </div>

      {error && (
        <div className="rounded-lg border border-red-200 bg-red-50 px-4 py-2.5 text-sm text-red-700">
          {error}
        </div>
      )}

      {/* Editable Parameter Panel */}
      {activeLine && (
        <div className="rounded-lg border border-slate-200 bg-slate-50 p-4">
          <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
            <label className="text-xs font-semibold text-slate-700">
              Editing Section:
              <select
                value={selectedIdx}
                onChange={(e) => setSelectedIdx(Number(e.target.value))}
                className="ml-2 rounded border border-slate-300 bg-white px-2.5 py-1 text-slate-900"
              >
                {lines.map((l, i) => (
                  <option key={l.region_id ?? i} value={i}>
                    {l.building_section} ({l.material_type})
                  </option>
                ))}
              </select>
            </label>
            <span className="text-xs text-slate-500">
              {loading ? "Recalculating..." : "Live server-side sync"}
            </span>
          </div>

          <div className="grid grid-cols-1 gap-3 sm:grid-cols-3 lg:grid-cols-6">
            <label className="text-xs font-medium text-slate-700">
              Material Rate (₹)
              <input
                type="number"
                step="any"
                value={activeLine.material_rate}
                onChange={(e) => updateSelectedLine({ material_rate: e.target.value })}
                className="mt-1 block w-full rounded border border-slate-300 bg-white px-2.5 py-1.5 text-slate-900"
              />
            </label>
            <label className="text-xs font-medium text-slate-700">
              Labour Rate (₹)
              <input
                type="number"
                step="any"
                value={activeLine.labour_rate}
                onChange={(e) => updateSelectedLine({ labour_rate: e.target.value })}
                className="mt-1 block w-full rounded border border-slate-300 bg-white px-2.5 py-1.5 text-slate-900"
              />
            </label>
            <label className="text-xs font-medium text-slate-700">
              Coverage
              <input
                type="number"
                step="any"
                value={activeLine.coverage}
                onChange={(e) => updateSelectedLine({ coverage: e.target.value })}
                className="mt-1 block w-full rounded border border-slate-300 bg-white px-2.5 py-1.5 text-slate-900"
              />
            </label>
            <label className="text-xs font-medium text-slate-700">
              Wastage (%)
              <input
                type="number"
                step="any"
                value={activeLine.wastage_percentage}
                onChange={(e) => updateSelectedLine({ wastage_percentage: e.target.value })}
                className="mt-1 block w-full rounded border border-slate-300 bg-white px-2.5 py-1.5 text-slate-900"
              />
            </label>
            <label className="text-xs font-medium text-slate-700">
              Coats
              <input
                type="number"
                min="1"
                value={activeLine.coats}
                onChange={(e) => updateSelectedLine({ coats: e.target.value })}
                className="mt-1 block w-full rounded border border-slate-300 bg-white px-2.5 py-1.5 text-slate-900"
              />
            </label>
            <label className="text-xs font-medium text-slate-700">
              Labour Method
              <select
                value={activeLine.labour_method}
                onChange={(e) => updateSelectedLine({ labour_method: e.target.value })}
                className="mt-1 block w-full rounded border border-slate-300 bg-white px-2.5 py-1.5 text-slate-900"
              >
                <option value="area">Area (Method A)</option>
                <option value="quantity">Quantity (Method B)</option>
              </select>
            </label>
          </div>
        </div>
      )}

      {/* Category Totals & Grand Total Cards */}
      {estimate && (
        <>
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
            {estimate.category_totals.map((cat) => (
              <div key={cat.category} className="rounded-lg border border-slate-200 bg-slate-50 p-3.5">
                <div className="text-xs font-semibold uppercase text-slate-500">
                  {cat.category.replace("_", " ")}
                </div>
                <div className="mt-1 text-lg font-bold text-slate-900">
                  {formatINR(cat.total_cost)}
                </div>
                <div className="mt-1 text-[11px] text-slate-600">
                  Mat: {formatINR(cat.material_cost)} · Lab: {formatINR(cat.labour_cost)}
                </div>
              </div>
            ))}

            <div className="rounded-lg border border-emerald-200 bg-emerald-50 p-3.5">
              <div className="text-xs font-semibold uppercase text-emerald-700">
                Grand Total
              </div>
              <div className="mt-1 text-xl font-extrabold text-emerald-950">
                {formatINR(estimate.grand_total)}
              </div>
              <div className="mt-1 text-[11px] text-emerald-800">
                {estimate.saved ? `Saved (v${estimate.design_version})` : "Unsaved preview"}
              </div>
            </div>
          </div>

          {/* 9-Column Detailed Breakdown Table */}
          <div className="overflow-x-auto rounded-lg border border-slate-200">
            <table className="min-w-full divide-y divide-slate-200 text-left text-xs">
              <thead className="bg-slate-100 font-semibold text-slate-700">
                <tr>
                  <th className="px-3 py-2.5">Building section</th>
                  <th className="px-3 py-2.5">Selected material</th>
                  <th className="px-3 py-2.5">Estimated area or length</th>
                  <th className="px-3 py-2.5">Required quantity</th>
                  <th className="px-3 py-2.5">Material rate</th>
                  <th className="px-3 py-2.5">Material cost</th>
                  <th className="px-3 py-2.5">Labour rate</th>
                  <th className="px-3 py-2.5">Labour cost</th>
                  <th className="px-3 py-2.5">Total cost</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 bg-white text-slate-800">
                {estimate.lines.map((row, idx) => (
                  <tr key={`${row.region_id ?? row.building_section}-${idx}`}>
                    <td className="px-3 py-2.5 font-medium">{row.building_section}</td>
                    <td className="px-3 py-2.5">{row.material_name}</td>
                    <td className="px-3 py-2.5">
                      {row.area_or_length} {row.unit_label}
                    </td>
                    <td className="px-3 py-2.5">
                      {row.required_quantity} {row.quantity_unit}
                    </td>
                    <td className="px-3 py-2.5">{formatINR(row.material_rate)}</td>
                    <td className="px-3 py-2.5">{formatINR(row.material_cost)}</td>
                    <td className="px-3 py-2.5">{formatINR(row.labour_rate)}</td>
                    <td className="px-3 py-2.5">{formatINR(row.labour_cost)}</td>
                    <td className="px-3 py-2.5 font-semibold">{formatINR(row.total_cost)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </>
      )}
    </section>
  );
}
