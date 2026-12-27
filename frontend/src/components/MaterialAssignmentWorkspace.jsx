import React, { useEffect, useMemo, useState } from "react";
import { assignmentsApi } from "../api/assignmentsApi";
import decorativePanelsImage from "../assets/sample_data/materials/decorative-panels.jpg";
import exteriorPaintImage from "../assets/sample_data/materials/exterior-paint.jpg";
import glassRailingImage from "../assets/sample_data/materials/glass-railing.jpg";
import metalRailingImage from "../assets/sample_data/materials/metal-railing.jpg";
import stoneCladdingImage from "../assets/sample_data/materials/stone-cladding.jpg";
import textureFinishImage from "../assets/sample_data/materials/texture-finish.jpg";
import wallTilesImage from "../assets/sample_data/materials/wall-tiles.jpg";

const OPENING_TYPES = new Set(["window", "door", "opening", "glazing"]);
const API_BASE = import.meta.env.VITE_API_URL || "http://127.0.0.1:8000";
const MATERIAL_IMAGES = {
  "decorative-panels.jpg": decorativePanelsImage,
  "exterior-paint.jpg": exteriorPaintImage,
  "glass-railing.jpg": glassRailingImage,
  "metal-railing.jpg": metalRailingImage,
  "stone-cladding.jpg": stoneCladdingImage,
  "texture-finish.jpg": textureFinishImage,
  "wall-tiles.jpg": wallTilesImage,
};

function resolveMaterialImage(previewImage) {
  if (!previewImage) return null;
  if (/^https?:\/\//i.test(previewImage)) return previewImage;
  const filename = previewImage.split(/[?#]/, 1)[0].split("/").pop();
  if (MATERIAL_IMAGES[filename]) return MATERIAL_IMAGES[filename];
  return `${API_BASE}${previewImage.startsWith("/") ? "" : "/"}${previewImage}`;
}

export default function MaterialAssignmentWorkspace({
  projectId,
  regions = [],
  materials = [],
}) {
  const [versions, setVersions] = useState([]);
  const [activeVersionId, setActiveVersionId] = useState(null);
  const [selectedVersionId, setSelectedVersionId] = useState(null);
  const [assignments, setAssignments] = useState([]);

  const [selectedRegionId, setSelectedRegionId] = useState(regions[0]?.id ?? null);
  const [showAllMaterials, setShowAllMaterials] = useState(false);
  const [allowOpeningOverride, setAllowOpeningOverride] = useState(false);
  const [newVersionLabel, setNewVersionLabel] = useState("");

  const [loading, setLoading] = useState(false);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState(null);
  const [notice, setNotice] = useState(null);
  const [brokenImages, setBrokenImages] = useState({});

  const loadBundle = async (versionId = null) => {
    setLoading(true);
    setError(null);
    try {
      const { data } = await assignmentsApi.getAssignments(projectId, versionId);
      setVersions(data.versions || []);
      setActiveVersionId(data.active_version_id);
      setSelectedVersionId(versionId ?? data.active_version_id);
      setAssignments(data.assignments || []);
    } catch (err) {
      setError(err.response?.data?.detail || "Failed to load assignments.");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    if (projectId) loadBundle();
  }, [projectId]);

  useEffect(() => {
    if (!selectedRegionId && regions.length > 0) {
      setSelectedRegionId(regions[0].id);
    }
  }, [regions, selectedRegionId]);

  const assignmentByRegion = useMemo(() => {
    const map = new Map();
    for (const a of assignments) map.set(a.region_id, a);
    return map;
  }, [assignments]);

  const selectedRegion = useMemo(
    () => regions.find((r) => r.id === selectedRegionId) || null,
    [regions, selectedRegionId]
  );

  const isOpeningRegion = OPENING_TYPES.has(
    (selectedRegion?.region_type || "").toLowerCase()
  );

  const filteredMaterials = useMemo(() => {
    if (showAllMaterials || !selectedRegion) return materials;
    const rType = (selectedRegion.region_type || "").toLowerCase();
    const matches = materials.filter(
      (m) => !m.compatible_regions?.length || m.compatible_regions.includes(rType)
    );
    return matches.length ? matches : materials;
  }, [materials, selectedRegion, showAllMaterials]);

  const handleAssignMaterial = async (material) => {
    if (!selectedRegion) return;
    setSaving(true);
    setError(null);
    setNotice(null);
    try {
      await assignmentsApi.upsertAssignment(projectId, {
        region_id: selectedRegion.id,
        material_id: material.material_id ?? material.id,
        design_version_id: selectedVersionId,
        allow_opening_override: allowOpeningOverride,
      });
      setNotice(`Assigned ${material.name} to ${selectedRegion.name}.`);
      await loadBundle(selectedVersionId);
    } catch (err) {
      setError(err.response?.data?.detail || "Could not assign material.");
    } finally {
      setSaving(false);
    }
  };

  const handleRemoveAssignment = async (regionId) => {
    setSaving(true);
    setError(null);
    try {
      await assignmentsApi.removeAssignment(projectId, regionId, selectedVersionId);
      setNotice("Assignment removed.");
      await loadBundle(selectedVersionId);
    } catch (err) {
      setError(err.response?.data?.detail || "Failed to remove assignment.");
    } finally {
      setSaving(false);
    }
  };

  const handleCreateVersion = async (duplicateFromId = null) => {
    setSaving(true);
    setError(null);
    try {
      const { data } = await assignmentsApi.createVersion(projectId, {
        label: newVersionLabel.trim() || null,
        duplicate_from_version_id: duplicateFromId,
        set_active: true,
      });
      setNewVersionLabel("");
      await loadBundle(data.id);
    } catch (err) {
      setError(err.response?.data?.detail || "Failed to create design version.");
    } finally {
      setSaving(false);
    }
  };

  const handleSwitchVersion = async (versionId) => {
    setSaving(true);
    setError(null);
    try {
      await assignmentsApi.activateVersion(projectId, versionId);
      await loadBundle(versionId);
    } catch (err) {
      setError(err.response?.data?.detail || "Failed to switch design version.");
    } finally {
      setSaving(false);
    }
  };

  const handleRefreshRates = async () => {
    setSaving(true);
    setError(null);
    try {
      const { data } = await assignmentsApi.refreshRates(projectId, {
        design_version_id: selectedVersionId,
      });
      setNotice(`Refreshed ${data.refreshed_count} assignment snapshot(s) from catalogue.`);
      await loadBundle(selectedVersionId);
    } catch (err) {
      setError(err.response?.data?.detail || "Failed to refresh rates.");
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="space-y-6">
      {/* Design Version Bar */}
      <div className="flex flex-wrap items-center justify-between gap-3 rounded-lg border bg-white p-4 shadow-sm">
        <div className="flex flex-wrap items-center gap-2">
          {versions.map((v) => {
            const isSelected = v.id === selectedVersionId;
            return (
              <button
                key={v.id}
                type="button"
                onClick={() => handleSwitchVersion(v.id)}
                className={`rounded-md px-3 py-1.5 text-sm font-medium border ${
                  isSelected
                    ? "bg-slate-900 text-white border-slate-900"
                    : "bg-slate-50 text-slate-700 border-slate-200 hover:bg-slate-100"
                }`}
              >
                {v.label} ({v.assignment_count})
                {v.id === activeVersionId ? " • Active" : ""}
              </button>
            );
          })}
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <input
            type="text"
            value={newVersionLabel}
            onChange={(e) => setNewVersionLabel(e.target.value)}
            placeholder="New version label..."
            className="rounded-md border px-2.5 py-1.5 text-sm"
          />
          <button
            type="button"
            disabled={saving}
            onClick={() => handleCreateVersion(null)}
            className="rounded-md bg-blue-600 px-3 py-1.5 text-sm font-medium text-white hover:bg-blue-700 disabled:opacity-50"
          >
            + New Version
          </button>
          <button
            type="button"
            disabled={saving || !selectedVersionId}
            onClick={() => handleCreateVersion(selectedVersionId)}
            className="rounded-md border border-slate-300 bg-white px-3 py-1.5 text-sm font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-50"
          >
            Duplicate Current
          </button>
          <button
            type="button"
            disabled={saving}
            onClick={handleRefreshRates}
            className="rounded-md border border-amber-300 bg-amber-50 px-3 py-1.5 text-sm font-medium text-amber-900 hover:bg-amber-100 disabled:opacity-50"
          >
            Refresh rates from catalogue
          </button>
        </div>
      </div>

      {error && (
        <div role="alert" className="rounded-md border border-red-200 bg-red-50 p-3 text-sm text-red-800">
          {error}
        </div>
      )}
      {notice && (
        <div className="rounded-md border border-emerald-200 bg-emerald-50 p-3 text-sm text-emerald-800">
          {notice}
        </div>
      )}

      {/* Region Selector & Summary Table */}
      <div className="rounded-lg border bg-white p-4 shadow-sm">
        <h3 className="mb-3 text-base font-semibold text-slate-900">Regions & Current Assignments</h3>
        {loading ? (
          <p className="text-sm text-slate-500">Loading assignments...</p>
        ) : regions.length === 0 ? (
          <p className="text-sm text-slate-500">No regions detected for this project yet.</p>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead className="border-b text-slate-500">
                <tr>
                  <th className="py-2 pr-4">Region</th>
                  <th className="py-2 pr-4">Type</th>
                  <th className="py-2 pr-4">Assigned Material</th>
                  <th className="py-2 pr-4">Snapshot Rate</th>
                  <th className="py-2">Actions</th>
                </tr>
              </thead>
              <tbody>
                {regions.map((region) => {
                  const assigned = assignmentByRegion.get(region.id);
                  const isSelected = region.id === selectedRegionId;
                  return (
                    <tr
                      key={region.id}
                      onClick={() => setSelectedRegionId(region.id)}
                      className={`cursor-pointer border-b last:border-none ${
                        isSelected ? "bg-blue-50/70" : "hover:bg-slate-50"
                      }`}
                    >
                      <td className="py-2.5 pr-4 font-medium">{region.name}</td>
                      <td className="py-2.5 pr-4 capitalize text-slate-600">{region.region_type}</td>
                      <td className="py-2.5 pr-4">
                        {assigned ? (
                          <span className="font-medium text-slate-900">
                            {assigned.material_name}{" "}
                            <span className="text-xs text-slate-500">(Replaceable)</span>
                          </span>
                        ) : (
                          <span className="italic text-slate-400">Unassigned</span>
                        )}
                      </td>
                      <td className="py-2.5 pr-4">
                        {assigned
                          ? `₹${assigned.saved_material_rate}/${assigned.saved_unit}`
                          : "—"}
                      </td>
                      <td className="py-2.5" onClick={(e) => e.stopPropagation()}>
                        {assigned && (
                          <button
                            type="button"
                            onClick={() => handleRemoveAssignment(region.id)}
                            className="text-xs font-medium text-red-600 hover:underline"
                          >
                            Remove
                          </button>
                        )}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {/* Opening Warning & Filtered Material Cards */}
      <div className="rounded-lg border bg-white p-4 shadow-sm">
        <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
          <div>
            <h3 className="text-base font-semibold text-slate-900">
              Materials for {selectedRegion ? selectedRegion.name : "Select a Region"}
            </h3>
            {isOpeningRegion && (
              <div className="mt-2 flex items-center gap-3 rounded-md border border-amber-300 bg-amber-50 px-3 py-2 text-xs text-amber-900">
                <span>
                  Window/opening regions normally do not take exterior finish materials.
                </span>
                <label className="flex items-center gap-1.5 font-medium">
                  <input
                    type="checkbox"
                    checked={allowOpeningOverride}
                    onChange={(e) => setAllowOpeningOverride(e.target.checked)}
                  />
                  Override warning
                </label>
              </div>
            )}
          </div>

          <label className="flex items-center gap-2 text-sm text-slate-700">
            <input
              type="checkbox"
              checked={showAllMaterials}
              onChange={(e) => setShowAllMaterials(e.target.checked)}
            />
            Show all
          </label>
        </div>

        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {filteredMaterials.map((mat) => {
            const disabled = saving || !selectedRegion || (isOpeningRegion && !allowOpeningOverride);
            const materialId = mat.material_id ?? mat.id;
            const imageSrc = resolveMaterialImage(mat.preview_image);
            return (
              <div
                key={materialId}
                className="flex flex-col justify-between rounded-lg border p-4 hover:border-slate-400"
              >
                <div>
                  <div className="mb-3 h-32 overflow-hidden rounded-md bg-slate-100">
                    {imageSrc && !brokenImages[materialId] ? (
                      <img
                        src={imageSrc}
                        alt={`${mat.name} material preview`}
                        onError={() =>
                          setBrokenImages((previous) => ({
                            ...previous,
                            [materialId]: true,
                          }))
                        }
                        className="h-full w-full object-cover"
                      />
                    ) : (
                      <div className="flex h-full items-center justify-center bg-gradient-to-br from-slate-200 to-slate-300 text-xs font-semibold text-slate-700">
                        {mat.category}
                      </div>
                    )}
                  </div>
                  <div className="font-semibold text-slate-900">{mat.name}</div>
                  <div className="mt-2 space-y-1 text-xs text-slate-600">
                    <div>Rate: ₹{mat.rate ?? mat.material_rate} / {mat.unit || "sqft"}</div>
                    <div>
                      Coverage: {mat.coverage_sqft_per_unit ?? mat.coverage ?? mat.coverage_per_unit} sqft/unit
                    </div>
                    <div>Labour Rate: ₹{mat.labour_rate ?? 0} / {mat.unit || "sqft"}</div>
                    <div>Wastage: {mat.wastage_percentage ?? 0}%</div>
                  </div>
                </div>
                <button
                  type="button"
                  disabled={disabled}
                  onClick={() => handleAssignMaterial(mat)}
                  className="mt-4 w-full rounded-md bg-slate-900 px-3 py-2 text-sm font-medium text-white hover:bg-slate-800 disabled:cursor-not-allowed disabled:opacity-40"
                >
                  {assignmentByRegion.get(selectedRegion?.id)?.material_id ===
                  (mat.material_id ?? mat.id)
                    ? "Assigned (Re-save)"
                    : "Assign to Region"}
                </button>
              </div>
            );
          })}
        </div>
      </div>
    </div>
  );
}
