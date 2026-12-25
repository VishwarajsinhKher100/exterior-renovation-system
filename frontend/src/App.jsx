import { useState } from "react";
import ExteriorImageUpload from "./components/ExteriorImageUpload";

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
        <section className="mx-auto w-full max-w-3xl rounded-2xl border border-slate-200 bg-white p-6 shadow-sm">
          <p className="text-xs font-semibold uppercase tracking-wider text-indigo-600">
            Screen 3 · Building Region Identification
          </p>
          <h1 className="mt-1 text-xl font-bold text-slate-900">
            Project #{projectState.project_id}
          </h1>
          <p className="mt-2 text-sm text-slate-600">
            Preview path: <span className="font-mono">{projectState.preview_path}</span>
          </p>
          <button
            type="button"
            onClick={() => setScreen("upload")}
            className="mt-5 rounded-lg border border-slate-300 px-4 py-2 text-sm font-medium text-slate-700 hover:bg-slate-50"
          >
            Back to Image Upload
          </button>
        </section>
      )}
    </main>
  );
}
