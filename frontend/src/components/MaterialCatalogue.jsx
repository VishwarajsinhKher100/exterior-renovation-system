import { useCallback, useEffect, useState } from "react";
import { fetchMaterials, parseApiError } from "../services/api";
import decorativePanelsImage from "../assets/sample_data/materials/decorative-panels.jpg";
import exteriorPaintImage from "../assets/sample_data/materials/exterior-paint.jpg";
import glassRailingImage from "../assets/sample_data/materials/glass-railing.jpg";
import metalRailingImage from "../assets/sample_data/materials/metal-railing.jpg";
import stoneCladdingImage from "../assets/sample_data/materials/stone-cladding.jpg";
import textureFinishImage from "../assets/sample_data/materials/texture-finish.jpg";
import wallTilesImage from "../assets/sample_data/materials/wall-tiles.jpg";

const API_BASE = import.meta.env.VITE_API_URL || "http://127.0.0.1:8000";
const LOCAL_MATERIAL_IMAGES = {
  "decorative-panels.jpg": decorativePanelsImage,
  "exterior-paint.jpg": exteriorPaintImage,
  "glass-railing.jpg": glassRailingImage,
  "metal-railing.jpg": metalRailingImage,
  "stone-cladding.jpg": stoneCladdingImage,
  "texture-finish.jpg": textureFinishImage,
  "wall-tiles.jpg": wallTilesImage,
};

const CATEGORIES = [
  "All",
  "Paint",
  "Stone Cladding",
  "Tiles",
  "Texture Finish",
  "Glass Railing",
  "Metal Railing",
  "Panels",
];

function resolvePreviewUrl(previewImage) {
  if (!previewImage) return null;
  if (/^https?:\/\//i.test(previewImage)) return previewImage;
  const filename = previewImage.split(/[?#]/, 1)[0].split("/").pop();
  if (LOCAL_MATERIAL_IMAGES[filename]) return LOCAL_MATERIAL_IMAGES[filename];
  return `${API_BASE}${previewImage.startsWith("/") ? "" : "/"}${previewImage}`;
}

function formatInr(amount) {
  const num = Number(amount ?? 0);
  return `₹${num.toLocaleString("en-IN", { maximumFractionDigits: 2 })}`;
}

export default function MaterialCatalogue({
  selectedMaterialId = null,
  onSelectMaterial,
  regionLabel = null,
}) {
  const [category, setCategory] = useState("All");
  const [search, setSearch] = useState("");
  const [materials, setMaterials] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const [brokenImages, setBrokenImages] = useState({});

  const loadMaterials = useCallback(async (signal) => {
    setLoading(true);
    setError(null);
    try {
      const items = await fetchMaterials({ category, search, signal });
      setMaterials(items);
    } catch (err) {
      if (err?.name === "CanceledError" || err?.code === "ERR_CANCELED") return;
      const parsed = parseApiError(err, "Failed to load material catalogue.");
      setError(parsed.message);
    } finally {
      setLoading(false);
    }
  }, [category, search]);

  useEffect(() => {
    const controller = new AbortController();
    loadMaterials(controller.signal);
    return () => controller.abort();
  }, [loadMaterials]);

  const handleSelect = (material) => {
    const snapshot = {
      material_id: material.material_id,
      name: material.name,
      category: material.category,
      unit: material.unit,
      coverage_per_unit: material.coverage_per_unit,
      material_rate: material.material_rate,
      labour_rate: material.labour_rate,
      wastage_percentage: material.wastage_percentage,
      preview_image: material.preview_image,
      snapshotted_at: new Date().toISOString(),
    };
    onSelectMaterial?.(snapshot);
  };

  return (
    <section
      aria-labelledby="material-catalogue-heading"
      className="space-y-5 rounded-2xl border border-slate-200 bg-white p-5 shadow-sm sm:p-6"
    >
      <div className="flex flex-col gap-3 border-b border-slate-100 pb-4 sm:flex-row sm:items-end sm:justify-between">
        <div>
          <p className="text-xs font-semibold uppercase tracking-wider text-indigo-600">
            Step 5 · Material Catalogue
          </p>
          <h2
            id="material-catalogue-heading"
            className="text-xl font-bold text-slate-900"
          >
            Exterior Finish &amp; Railing Catalogue
            {regionLabel ? (
              <span className="ml-2 text-sm font-normal text-slate-500">
                for {regionLabel}
              </span>
            ) : null}
          </h2>
        </div>

        <div className="w-full sm:w-64">
          <label htmlFor="material-search" className="sr-only">
            Search materials
          </label>
          <input
            id="material-search"
            type="search"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Search paint, stone, railing..."
            className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm text-slate-900 focus:border-indigo-500 focus:outline-none focus:ring-2 focus:ring-indigo-500/20"
          />
        </div>
      </div>

      <div className="rounded-xl border border-amber-200 bg-amber-50 px-4 py-2.5 text-xs text-amber-950">
        <strong className="font-semibold">Demonstration Rates:</strong> Prices,
        coverage, labour, and wastage values are configurable sample rates for
        estimation demonstrations—not verified market quotations.
      </div>

      {/* Category Filter Tabs + Mobile Dropdown */}
      <div className="flex flex-col gap-2">
        <div className="sm:hidden">
          <label htmlFor="material-category-select" className="sr-only">
            Category
          </label>
          <select
            id="material-category-select"
            value={category}
            onChange={(e) => setCategory(e.target.value)}
            className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900"
          >
            {CATEGORIES.map((cat) => (
              <option key={cat} value={cat}>
                {cat}
              </option>
            ))}
          </select>
        </div>

        <div
          role="tablist"
          aria-label="Material categories"
          className="hidden flex-wrap gap-2 sm:flex"
        >
          {CATEGORIES.map((cat) => {
            const active = category === cat;
            return (
              <button
                key={cat}
                type="button"
                role="tab"
                aria-selected={active}
                onClick={() => setCategory(cat)}
                className={`rounded-full px-3.5 py-1.5 text-xs font-semibold transition ${
                  active
                    ? "bg-indigo-600 text-white"
                    : "bg-slate-100 text-slate-700 hover:bg-slate-200"
                }`}
              >
                {cat}
              </button>
            );
          })}
        </div>
      </div>

      {/* Loading */}
      {loading && (
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {[1, 2, 3].map((n) => (
            <div
              key={n}
              className="h-72 animate-pulse rounded-xl border border-slate-200 bg-slate-100"
            />
          ))}
        </div>
      )}

      {/* Error */}
      {!loading && error && (
        <div
          role="alert"
          className="flex flex-col items-start justify-between gap-3 rounded-xl border border-rose-200 bg-rose-50 p-4 text-sm text-rose-900 sm:flex-row sm:items-center"
        >
          <span>{error}</span>
          <button
            type="button"
            onClick={() => loadMaterials()}
            className="rounded-lg border border-rose-300 bg-white px-3 py-1.5 text-xs font-semibold text-rose-800 hover:bg-rose-100"
          >
            Retry
          </button>
        </div>
      )}

      {/* Empty */}
      {!loading && !error && materials.length === 0 && (
        <div className="rounded-xl border border-dashed border-slate-300 bg-slate-50 px-6 py-10 text-center text-sm text-slate-600">
          No materials match the current filter.
        </div>
      )}

      {/* Cards */}
      {!loading && !error && materials.length > 0 && (
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {materials.map((mat) => {
            const isSelected = selectedMaterialId === mat.material_id;
            const src = resolvePreviewUrl(mat.preview_image);
            const showFallback = !src || brokenImages[mat.material_id];

            return (
              <article
                key={mat.material_id}
                className={`flex flex-col overflow-hidden rounded-xl border bg-white transition ${
                  isSelected
                    ? "border-indigo-600 ring-2 ring-indigo-200"
                    : "border-slate-200 hover:border-slate-300"
                }`}
              >
                <div className="relative h-36 w-full bg-slate-100">
                  {!showFallback ? (
                    <img
                      src={src}
                      alt={`${mat.name} texture preview`}
                      onError={() =>
                        setBrokenImages((prev) => ({
                          ...prev,
                          [mat.material_id]: true,
                        }))
                      }
                      className="h-full w-full object-cover"
                    />
                  ) : (
                    <div className="flex h-full w-full items-center justify-center bg-gradient-to-br from-slate-200 to-slate-300 px-3 text-center text-xs font-semibold text-slate-700">
                      {mat.category} Texture
                    </div>
                  )}
                  <span className="absolute left-2.5 top-2.5 rounded-full bg-white/90 px-2.5 py-0.5 text-[11px] font-semibold text-slate-800 shadow-sm">
                    {mat.category}
                  </span>
                </div>

                <div className="flex flex-1 flex-col justify-between p-4">
                  <div>
                    <h3 className="text-sm font-bold text-slate-900">
                      {mat.name}
                    </h3>
                    <p className="mt-1 text-xs leading-relaxed text-slate-600">
                      {mat.description}
                    </p>

                    <dl className="mt-3 space-y-1 text-xs text-slate-700">
                      <div className="flex justify-between">
                        <dt className="text-slate-500">Material rate</dt>
                        <dd className="font-mono font-semibold text-slate-900">
                          {formatInr(mat.material_rate)} / {mat.unit}
                        </dd>
                      </div>
                      <div className="flex justify-between">
                        <dt className="text-slate-500">Coverage</dt>
                        <dd className="font-mono">
                          {mat.coverage_per_unit} {mat.unit} basis
                        </dd>
                      </div>
                      <div className="flex justify-between">
                        <dt className="text-slate-500">Labour / Wastage</dt>
                        <dd className="font-mono">
                          {formatInr(mat.labour_rate)} · {mat.wastage_percentage}%
                        </dd>
                      </div>
                    </dl>
                  </div>

                  <button
                    type="button"
                    onClick={() => handleSelect(mat)}
                    className={`mt-4 w-full rounded-lg px-3.5 py-2 text-xs font-semibold transition ${
                      isSelected
                        ? "bg-emerald-600 text-white hover:bg-emerald-700"
                        : "bg-slate-900 text-white hover:bg-slate-800"
                    }`}
                  >
                    {isSelected ? "Selected" : "Select"}
                  </button>
                </div>
              </article>
            );
          })}
        </div>
      )}
    </section>
  );
}
