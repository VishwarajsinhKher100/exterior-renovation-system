import { useEffect, useState } from "react";
import ProjectDashboard from "./components/ProjectDashboard";
import ExteriorImageUpload from "./components/ExteriorImageUpload";
import BuildingRegionEditor from "./components/BuildingRegionEditor";
import MaterialAssignmentWorkspace from "./components/MaterialAssignmentWorkspace";
import BeforeAfterPreview from "./components/BeforeAfterPreview";
import api, { fetchMaterials } from "./services/api";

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
  design_versions: [],
  active_version_number: 1,
  estimates: null,
};

export default function App() {
  const [screen, setScreen] = useState("dashboard"); // "dashboard" | "upload" | "region" | "materials" | "preview"
  const [projectState, setProjectState] = useState(EMPTY_PROJECT_STATE);
  const [catalogueMaterials, setCatalogueMaterials] = useState([]);
  const [loadingCatalogue, setLoadingCatalogue] = useState(false);

  // Load materials when entering the assignments screen.
  useEffect(() => {
    if (screen !== "materials" || !projectState.project_id) return;
    let cancelled = false;

    async function loadCatalogue() {
      setLoadingCatalogue(true);
      try {
        const materials = await fetchMaterials();
        if (!cancelled) {
          setCatalogueMaterials(materials);
        }
      } catch {
        if (!cancelled) setCatalogueMaterials([]);
      } finally {
        if (!cancelled) setLoadingCatalogue(false);
      }
    }

    loadCatalogue();
    return () => {
      cancelled = true;
    };
  }, [screen, projectState.project_id]);

  // Keep design version metadata synced when entering Screen 5
  useEffect(() => {
    if (screen !== "preview" || !projectState.project_id) return;
    let cancelled = false;

    async function loadVersions() {
      try {
        const res = await api.get(`/api/projects/${projectState.project_id}/assignments`);
        if (!cancelled) {
          const versions = res.data?.versions ?? [];
          const activeVer = versions.find((v) => v.id === res.data?.active_version_id);
          setProjectState((prev) => ({
            ...prev,
            design_versions: versions,
            active_version_number: activeVer?.version_number ?? prev.active_version_number ?? 1,
          }));
        }
      } catch {
        // Keep existing version list if assignments endpoint is unavailable
      }
    }

    loadVersions();
    return () => {
      cancelled = true;
    };
  }, [screen, projectState.project_id]);

  const handleOpenProject = (project) => {
    const id = project?.project_id ?? project?.id ?? null;
    const regions = Array.isArray(project?.regions) ? project.regions : [];
    const previewPath =
      project?.preview_url ||
      project?.preview_path ||
      project?.image_metadata?.preview_url ||
      null;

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
      regions,
      design_versions: Array.isArray(project?.design_versions) ? project.design_versions : [],
      active_version_number: project?.active_version_number ?? 1,
      estimates: project?.estimates || null,
    });
    setScreen(previewPath ? "region" : "upload");
  };

  const originalImageSrc =
    projectState.preview_path ||
    (projectState.project_id
      ? `/api/projects/${projectState.project_id}/original-image`
      : null);

  return (
    <main className="min-h-screen bg-slate-100 px-4 py-8 sm:px-6">
      {screen === "dashboard" && (
        <ProjectDashboard
          activeProjectId={projectState.project_id}
          onOpenProject={handleOpenProject}
          onCreateAndContinue={(freshState) => {
            setProjectState({ ...EMPTY_PROJECT_STATE, ...freshState });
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
          onConfirmAll={(regions) => {
            const confirmedRegions = regions.map((region) => ({
              ...region,
              id: region.region_id,
              name: region.label,
            }));
            setProjectState((prev) => ({
              ...prev,
              regions: confirmedRegions,
            }));
            setScreen("materials");
          }}
        />
      )}

      {screen === "materials" && (
        <div className="mx-auto w-full max-w-6xl space-y-4">
          {projectState.project_id &&
            (loadingCatalogue ? (
              <div className="rounded-xl border border-slate-200 bg-white px-4 py-6 text-sm text-slate-500 shadow-sm">
                Loading materials and design versions...
              </div>
            ) : (
              <MaterialAssignmentWorkspace
                key={`assign-${projectState.project_id}`}
                projectId={projectState.project_id}
                regions={projectState.regions || []}
                materials={catalogueMaterials}
              />
            ))}

          <div className="flex items-center justify-between">
            <button
              type="button"
              onClick={() => setScreen("region")}
              className="rounded-lg border border-slate-300 bg-white px-4 py-2 text-xs font-semibold text-slate-700 hover:bg-slate-50"
            >
              Back to Regions
            </button>

            <div className="flex items-center gap-3">
              <button
                type="button"
                onClick={() => setScreen("preview")}
                className="rounded-lg bg-blue-600 px-4 py-2 text-xs font-semibold text-white hover:bg-blue-700"
              >
                Continue to Before / After
              </button>
            </div>
          </div>
        </div>
      )}

      {screen === "preview" && projectState.project_id && (
        <BeforeAfterPreview
          key={`preview-${projectState.project_id}`}
          projectId={projectState.project_id}
          originalImageSrc={originalImageSrc}
          versions={projectState.design_versions || []}
          activeVersionNumber={projectState.active_version_number || 1}
          onSelectVersion={(versionNumber) =>
            setProjectState((prev) => ({
              ...prev,
              active_version_number: versionNumber,
            }))
          }
          onChangeMaterials={() => setScreen("materials")}
        />
      )}
    </main>
  );
}
