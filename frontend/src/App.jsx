import { useEffect, useState } from "react";
import ProjectDashboard from "./components/ProjectDashboard";
import ExteriorImageUpload from "./components/ExteriorImageUpload";
import BuildingRegionEditor from "./components/BuildingRegionEditor";
import MaterialAssignmentWorkspace from "./components/MaterialAssignmentWorkspace";
import BeforeAfterPreview from "./components/BeforeAfterPreview";
import SurfaceAreaEstimator from "./components/SurfaceAreaEstimator";
import QuantityEstimatorCard from "./components/QuantityEstimatorCard";
import CostEstimationWorkspace from "./components/CostEstimationWorkspace";
import DownloadReportButton from "./components/DownloadReportButton";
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
  measurements: null,
  design_versions: [],
  active_version_number: 1,
  estimates: null,
};

export default function App() {
  // "dashboard" | "upload" | "region" | "materials" | "preview" | "measurements" | "report"
  const [screen, setScreen] = useState("dashboard");
  const [projectState, setProjectState] = useState(EMPTY_PROJECT_STATE);
  const [catalogueMaterials, setCatalogueMaterials] = useState([]);
  const [loadingCatalogue, setLoadingCatalogue] = useState(false);

  useEffect(() => {
    window.scrollTo({ top: 0, left: 0, behavior: "auto" });
  }, [screen]);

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

  // Keep design version metadata synced when entering Before / After Preview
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
      project_name: project?.project_name || project?.name || "Untitled Renovation",
      preview_path: previewPath,
      image_metadata: project?.image_metadata || null,
      dimensions:
        project?.dimensions ||
        project?.image_metadata?.dimensions ||
        (project?.width && project?.height
          ? { width: project.width, height: project.height }
          : null),
      quality: project?.quality || null,
      quality_issues: project?.quality_issues || [],
      quality_passed: Boolean(project?.quality_passed),
      regions,
      measurements: project?.measurements || null,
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

  const initialMeasuredArea =
    projectState.measurements?.total_area_sq_ft ??
    projectState.measurements?.total_surface_area ??
    200;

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

            <button
              type="button"
              onClick={() => setScreen("preview")}
              className="rounded-lg bg-blue-600 px-4 py-2 text-xs font-semibold text-white hover:bg-blue-700"
            >
              Continue to Before / After
            </button>
          </div>
        </div>
      )}

      {screen === "preview" && projectState.project_id && (
        <div className="mx-auto w-full max-w-6xl space-y-4">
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

          <div className="flex items-center justify-between">
            <button
              type="button"
              onClick={() => setScreen("materials")}
              className="rounded-lg border border-slate-300 bg-white px-4 py-2 text-xs font-semibold text-slate-700 hover:bg-slate-50"
            >
              Back to Materials
            </button>

            <button
              type="button"
              onClick={() => setScreen("measurements")}
              className="rounded-lg bg-blue-600 px-4 py-2 text-xs font-semibold text-white hover:bg-blue-700"
            >
              Continue to Area &amp; Quantity Estimates
            </button>
          </div>
        </div>
      )}

      {screen === "measurements" && projectState.project_id && (
        <div className="mx-auto w-full max-w-6xl space-y-4">
          <div className="flex justify-end">
            <a
              href="#cost-estimation"
              className="rounded-lg bg-emerald-700 px-4 py-2 text-xs font-semibold text-white hover:bg-emerald-800"
            >
              Jump to Cost Estimation
            </a>
          </div>
          <SurfaceAreaEstimator
            key={`measurements-${projectState.project_id}`}
            projectId={projectState.project_id}
            regions={projectState.regions || []}
            imageDimensions={
              projectState.dimensions || projectState.image_metadata?.dimensions
            }
            onSaved={(summary) =>
              setProjectState((prev) => ({
                ...prev,
                measurements: summary,
              }))
            }
          />

          <QuantityEstimatorCard
            key={`quantity-measurements-${projectState.project_id}`}
            initialArea={initialMeasuredArea}
          />

          <CostEstimationWorkspace
            key={`cost-measurements-${projectState.project_id}`}
            projectId={projectState.project_id}
            designVersion={projectState.active_version_number || 1}
            regions={projectState.regions || []}
            measurements={projectState.measurements}
          />

          <div className="flex items-center justify-between">
            <button
              type="button"
              onClick={() => setScreen("preview")}
              className="rounded-lg border border-slate-300 bg-white px-4 py-2 text-xs font-semibold text-slate-700 hover:bg-slate-50"
            >
              Back to Before / After
            </button>

            <button
              type="button"
              onClick={() => setScreen("report")}
              className="rounded-lg bg-blue-600 px-4 py-2 text-xs font-semibold text-white hover:bg-blue-700"
            >
              Continue to Report
            </button>
          </div>
        </div>
      )}

      {screen === "report" && projectState.project_id && (
        <div className="mx-auto w-full max-w-4xl space-y-4">
          <section className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm">
            <div className="mb-6">
              <p className="text-xs font-bold uppercase tracking-[0.2em] text-teal-700">
                Screen 7 of 7
              </p>
              <h1 className="mt-2 text-2xl font-bold text-slate-900">
                Renovation Report
              </h1>
              <p className="mt-2 text-sm text-slate-600">
                Download the complete project PDF, including areas, quantities,
                material assignments, costs, and generated previews.
              </p>
            </div>

            <div className="rounded-xl border border-slate-200 bg-slate-50 p-5">
              <div className="mb-4">
                <p className="text-sm font-semibold text-slate-900">
                  {projectState.project_name || "Untitled Renovation"}
                </p>
                <p className="mt-1 text-xs text-slate-500">
                  Design Version {projectState.active_version_number || 1}
                </p>
              </div>
              <DownloadReportButton
                projectId={projectState.project_id}
                projectName={projectState.project_name}
                designVersion={projectState.active_version_number || 1}
              />
            </div>
          </section>

          <div className="flex items-center justify-between">
            <button
              type="button"
              onClick={() => setScreen("measurements")}
              className="rounded-lg border border-slate-300 bg-white px-4 py-2 text-xs font-semibold text-slate-700 hover:bg-slate-50"
            >
              Back to Estimation
            </button>

            <button
              type="button"
              onClick={() => setScreen("dashboard")}
              className="rounded-lg bg-blue-600 px-4 py-2 text-xs font-semibold text-white hover:bg-blue-700"
            >
              Finish &amp; Return to Dashboard
            </button>
          </div>
        </div>
      )}
    </main>
  );
}
