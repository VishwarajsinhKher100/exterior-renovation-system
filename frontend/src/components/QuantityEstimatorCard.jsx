import React, { useState } from "react";
import { calculateMaterialQuantity } from "../api/quantitiesApi";

const CATEGORIES = [
  { value: "paint", label: "Paint (litres)" },
  { value: "tiles", label: "Tiles (tiles)" },
  { value: "stone_cladding", label: "Stone Cladding (sq. ft.)" },
  { value: "panels", label: "Panels (sq. ft.)" },
  { value: "texture", label: "Texture Finish (sq. ft.)" },
  { value: "railings", label: "Railings (running ft.)" },
];

export default function QuantityEstimatorCard({ initialArea = 200 }) {
  const [materialType, setMaterialType] = useState("paint");
  const [areaOrLength, setAreaOrLength] = useState(initialArea);
  const [coverage, setCoverage] = useState(100);
  const [wastagePct, setWastagePct] = useState(10);
  const [coats, setCoats] = useState(2);
  const [tileWidth, setTileWidth] = useState(2);
  const [tileHeight, setTileHeight] = useState(2);
  const [allowanceLength, setAllowanceLength] = useState(0);
  const [result, setResult] = useState(null);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);

  async function handleSubmit(e) {
    e.preventDefault();
    setError("");
    setLoading(true);

    const payload = {
      material_type: materialType,
      area_or_length: Number(areaOrLength),
      coverage: Number(coverage),
      wastage_percentage: Number(wastagePct),
      coats: Number(coats),
      allowance_length: Number(allowanceLength),
      ...(materialType === "tiles"
        ? {
            tile_dimensions: {
              width_ft: Number(tileWidth),
              height_ft: Number(tileHeight),
            },
          }
        : {}),
    };

    try {
      const data = await calculateMaterialQuantity(payload);
      setResult(data);
    } catch (err) {
      setResult(null);
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }

  return (
    <section className="rounded-xl border border-slate-200 bg-white p-6 shadow-sm">
      <h2 className="text-lg font-semibold text-slate-900">
        Material Quantity &amp; Wastage Estimator
      </h2>
      <p className="mt-1 text-sm text-slate-600">
        Calculated server-side with transparent wastage and rounding assumptions.
      </p>

      <form onSubmit={handleSubmit} className="mt-4 grid grid-cols-1 gap-4 sm:grid-cols-3">
        <label className="text-sm font-medium text-slate-700">
          Category
          <select
            value={materialType}
            onChange={(e) => {
              const next = e.target.value;
              setMaterialType(next);
              if (next === "stone_cladding" || next === "panels" || next === "texture" || next === "railings") {
                setCoverage(1);
              } else if (next === "paint") {
                setCoverage(100);
              }
            }}
            className="mt-1 block w-full rounded-lg border border-slate-300 px-3 py-2 text-slate-900"
          >
            {CATEGORIES.map((c) => (
              <option key={c.value} value={c.value}>
                {c.label}
              </option>
            ))}
          </select>
        </label>

        <label className="text-sm font-medium text-slate-700">
          {materialType === "railings" ? "Length (running ft.)" : "Area (sq. ft.)"}
          <input
            type="number"
            step="any"
            value={areaOrLength}
            onChange={(e) => setAreaOrLength(e.target.value)}
            className="mt-1 block w-full rounded-lg border border-slate-300 px-3 py-2 text-slate-900"
          />
        </label>

        <label className="text-sm font-medium text-slate-700">
          Coverage
          <input
            type="number"
            step="any"
            value={coverage}
            onChange={(e) => setCoverage(e.target.value)}
            className="mt-1 block w-full rounded-lg border border-slate-300 px-3 py-2 text-slate-900"
          />
        </label>

        <label className="text-sm font-medium text-slate-700">
          Wastage (%)
          <input
            type="number"
            step="any"
            value={wastagePct}
            onChange={(e) => setWastagePct(e.target.value)}
            className="mt-1 block w-full rounded-lg border border-slate-300 px-3 py-2 text-slate-900"
          />
        </label>

        {materialType === "paint" && (
          <label className="text-sm font-medium text-slate-700">
            Coats
            <input
              type="number"
              min="1"
              value={coats}
              onChange={(e) => setCoats(e.target.value)}
              className="mt-1 block w-full rounded-lg border border-slate-300 px-3 py-2 text-slate-900"
            />
          </label>
        )}

        {materialType === "tiles" && (
          <>
            <label className="text-sm font-medium text-slate-700">
              Tile Width (ft.)
              <input
                type="number"
                step="any"
                value={tileWidth}
                onChange={(e) => setTileWidth(e.target.value)}
                className="mt-1 block w-full rounded-lg border border-slate-300 px-3 py-2 text-slate-900"
              />
            </label>
            <label className="text-sm font-medium text-slate-700">
              Tile Height (ft.)
              <input
                type="number"
                step="any"
                value={tileHeight}
                onChange={(e) => setTileHeight(e.target.value)}
                className="mt-1 block w-full rounded-lg border border-slate-300 px-3 py-2 text-slate-900"
              />
            </label>
          </>
        )}

        {materialType === "railings" && (
          <label className="text-sm font-medium text-slate-700">
            Allowance (running ft.)
            <input
              type="number"
              step="any"
              value={allowanceLength}
              onChange={(e) => setAllowanceLength(e.target.value)}
              className="mt-1 block w-full rounded-lg border border-slate-300 px-3 py-2 text-slate-900"
            />
          </label>
        )}

        <div className="flex items-end sm:col-span-3">
          <button
            type="submit"
            disabled={loading}
            className="rounded-lg bg-slate-900 px-4 py-2 text-sm font-medium text-white hover:bg-slate-800 disabled:opacity-50"
          >
            {loading ? "Calculating..." : "Calculate Quantity"}
          </button>
        </div>
      </form>

      {error && (
        <div className="mt-4 rounded-lg border border-red-200 bg-red-50 p-3 text-sm text-red-700">
          {error}
        </div>
      )}

      {result && (
        <div className="mt-6 space-y-4 border-t border-slate-200 pt-4">
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
            <div className="rounded-lg bg-slate-50 p-3">
              <div className="text-xs uppercase text-slate-500">Base Quantity</div>
              <div className="mt-1 text-xl font-semibold text-slate-900">
                {result.base_quantity} {result.unit}
              </div>
            </div>
            <div className="rounded-lg bg-amber-50 p-3">
              <div className="text-xs uppercase text-amber-700">Wastage</div>
              <div className="mt-1 text-xl font-semibold text-amber-900">
                {result.wastage_quantity} {result.unit}
              </div>
            </div>
            <div className="rounded-lg bg-emerald-50 p-3">
              <div className="text-xs uppercase text-emerald-700">Final Required</div>
              <div className="mt-1 text-xl font-semibold text-emerald-900">
                {result.final_required_quantity} {result.unit}
              </div>
            </div>
          </div>

          <div className="text-xs text-slate-600">
            <span className="font-semibold">Formula:</span> <code>{result.formula}</code>
          </div>
          <ul className="list-disc space-y-1 pl-5 text-xs text-slate-600">
            {result.assumptions.map((item) => (
              <li key={item}>{item}</li>
            ))}
          </ul>
        </div>
      )}
    </section>
  );
}
