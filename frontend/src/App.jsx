import { useState } from "react";
import ProjectDashboard from "./components/ProjectDashboard";
import ExteriorImageUpload from "./components/ExteriorImageUpload";
import BuildingRegionEditor from "./components/BuildingRegionEditor";
import MaterialCatalogue from "./components/MaterialCatalogue";

const EMPTY_PROJECT_STATE = {
  project_id: null,
  project_name: "",
  preview_path: null,
  image_metadata: null,
  dimensions: null,
  quality: null,
  quality_issues: [],
  quality_passed: false,
  regions: [],
  materials: {}, // keyed by region_id (or "_global" if no region is active)
  estimates: null,
};

export default function App() {
  const [screen, setScreen] = useState("dashboard"); // "dashboard" | "upload" | "region" | "materials"
  const [projectState, setProjectState] = useState(EMPTY_PROJECT_STATE);
  const [activeRegionId, setActiveRegionId] = useState(null);

  const handleOpenProject = (project) => {
    const id = project?.project_id ?? project?.id ?? null;
    const previewPath =
      project?.preview_url ||
      project?.preview_path ||
      project?.image_metadata?.preview_url ||
      null;

    setActiveRegionId(null);
    setProjectState({
      ...EMPTY_PROJECT_STATE,
      project_id: id,
      project_name: project?.name || "Untitled Renovation",
      preview_path: previewPath,
      image_metadata: project?.image_metadata || null,
      dimensions: project?.dimensions || project?.image_metadata?.dimensions || null,
      quality: project?.quality || null,
      quality_issues: project?.quality_issues || [],
      quality_passed: Boolean(project?.quality_passed),
      regions: Array.isArray(project?.regions) ? project.regions : [],
      materials: project?.materials || {},
      estimates: project?.estimates || null,
    });
    setScreen(previewPath ? "region" : "upload");
  };

  const handleSelectMaterial = (snapshot) => {
    const key = activeRegionId || "_global";
    setProjectState((prev) => ({
      ...prev,
      materials: {
        ...(prev.materials || {}),
        [key]: snapshot,
      },
    }));
  };

  const activeRegion =
    (projectState.regions || []).find((r) => r.id === activeRegionId) || null;
  const selectedMaterialSnapshot =
    projectState.materials?.[activeRegionId || "_global"] || null;

  return (
    <main className="min-h-screen bg-slate-100 px-4 py-8 sm:px-6">
      {screen === "dashboard" && (
        <ProjectDashboard
          activeProjectId={projectState.project_id}
          onOpenProject={handleOpenProject}
          onCreateAndContinue={(freshState) => {
            setActiveRegionId(null);
            setProjectState(freshState);
            setScreen("upload");
          }}
        />
      )}

      {screen === "upload" && (
        <ExteriorImageUpload
          key={`upload-${projectState.project_id ?? "new"}`}
          projectState={projectState}
          onProjectStateChange={setProjectState}
          onBack={() => setScreen("dashboard")}
          onContinue={() => setScreen("region")}
        />
      )}

      {screen === "region" && (
        <BuildingRegionEditor
          key={`region-${projectState.project_id ?? "new"}`}
          projectState={projectState}
          onBack={() => setScreen("upload")}
          onConfirmAll={() => setScreen("materials")}
        />
      )}

      {screen === "materials" && (
        <div className="mx-auto w-full max-w-6xl space-y-4">
          {projectState.regions?.length > 0 && (
            <div className="flex flex-wrap items-center gap-2 rounded-xl border border-slate-200 bg-white px-4 py-3 text-xs shadow-sm">
              <span className="font-semibold text-slate-700">
                Assign material to section:
              </span>
              {projectState.regions.map((region) => (
                <button
                  key={region.id}
                  type="button"
                  onClick={() => setActiveRegionId(region.id)}
                  className={`rounded-lg px-3 py-1 font-medium transition ${
                    activeRegionId === region.id
                      ? "bg-slate-900 text-white"
                      : "bg-slate-100 text-slate-700 hover:bg-slate-200"
                  }`}
                >
                  {region.name || region.region_type}
                </button>
              ))}
            </div>
          )}

          <MaterialCatalogue
            selectedMaterialId={selectedMaterialSnapshot?.material_id || null}
            onSelectMaterial={handleSelectMaterial}
            regionLabel={activeRegion?.name || activeRegion?.region_type || null}
          />

          <div className="flex items-center justify-between">
            <button
              type="button"
              onClick={() => setScreen("region")}
              className="rounded-lg border border-slate-300 bg-white px-4 py-2 text-xs font-semibold text-slate-700 hover:bg-slate-50"
            >
              Back to Regions
            </button>

            {selectedMaterialSnapshot && (
              <span className="text-xs text-slate-600">
                Snapshot saved:{" "}
                <strong className="font-semibold text-slate-900">
                  {selectedMaterialSnapshot.name}
                </strong>{" "}
                (₹{selectedMaterialSnapshot.material_rate}/{selectedMaterialSnapshot.unit})
              </span>
            )}
          </div>
        </div>
      )}
    </main>
  );
}
