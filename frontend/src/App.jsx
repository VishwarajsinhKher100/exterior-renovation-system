import { useState } from "react";
import ExteriorImageUpload from "./components/ExteriorImageUpload";
import BuildingRegionEditor from "./components/BuildingRegionEditor";

export default function App() {
  const [screen, setScreen] = useState("upload"); // "upload" | "region"
  const [projectState, setProjectState] = useState({
    project_id: null,
    preview_path: null,
    image_metadata: null,
    dimensions: null,
    quality_issues: [],
    quality_passed: false,
  });

  return (
    <main className="min-h-screen bg-slate-100 px-4 py-8 sm:px-6">
      {screen === "upload" ? (
        <ExteriorImageUpload
          projectState={projectState}
          onProjectStateChange={setProjectState}
          onContinue={() => setScreen("region")}
        />
      ) : (
        <BuildingRegionEditor
          projectState={projectState}
          onBack={() => setScreen("upload")}
          onConfirmAll={() => {}}
        />
      )}
    </main>
  );
}
