import { useState } from "react";
import ProjectDashboard from "./components/ProjectDashboard";
import ExteriorImageUpload from "./components/ExteriorImageUpload";
import BuildingRegionEditor from "./components/BuildingRegionEditor";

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
  materials: {},
  estimates: null,
};

export default function App() {
  const [screen, setScreen] = useState("dashboard"); // "dashboard" | "upload" | "region"
  const [projectState, setProjectState] = useState(EMPTY_PROJECT_STATE);

  const handleOpenProject = (project) => {
    const id = project?.project_id ?? project?.id ?? null;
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
      regions: Array.isArray(project?.regions) ? project.regions : [],
      materials: project?.materials || {},
      estimates: project?.estimates || null,
    });
    setScreen(previewPath ? "region" : "upload");
  };

  return (
    <main className="min-h-screen bg-slate-100 px-4 py-8 sm:px-6">
      {screen === "dashboard" && (
        <ProjectDashboard
          activeProjectId={projectState.project_id}
          onOpenProject={handleOpenProject}
          onCreateAndContinue={(freshState) => {
            setProjectState(freshState);
            setScreen("upload");
          }}
        />
      )}

      {screen === "upload" && (
        <ExteriorImageUpload
          projectState={projectState}
          onProjectStateChange={setProjectState}
          onBack={() => setScreen("dashboard")}
          onContinue={() => setScreen("region")}
        />
      )}

      {screen === "region" && (
        <BuildingRegionEditor
          projectState={projectState}
          onBack={() => setScreen("upload")}
          onConfirmAll={() => {}}
        />
      )}
    </main>
  );
}
