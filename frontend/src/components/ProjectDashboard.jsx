import { useCallback, useEffect, useMemo, useState } from "react";
import {
  createProject,
  deleteProject,
  fetchProjects,
  parseApiError,
} from "../services/api";

const API_BASE = import.meta.env.VITE_API_URL || "http://127.0.0.1:8000";

const WORKFLOW_STEPS = [
  "Upload House Image",
  "Identify & Edit Building Sections",
  "Select Materials",
  "Preview Redesign",
  "Estimate Areas, Quantities & Costs",
  "Download PDF Report",
];

const PHOTO_TIPS = [
  "Shoot straight-on in even daylight; avoid harsh midday shadows or night shots.",
  "Keep walls, balconies, pillars, roofline, and windows unobstructed where possible.",
  "Use JPG, JPEG, or PNG with enough resolution to see facade edges clearly.",
];

const STATUS_STYLES = {
  draft: "bg-slate-100 text-slate-700",
  uploaded: "bg-sky-100 text-sky-800",
  regions_defined: "bg-indigo-100 text-indigo-800",
  estimated: "bg-emerald-100 text-emerald-800",
};

function resolveThumbnailUrl(project) {
  const raw =
    project?.preview_url ||
    project?.preview_path ||
    project?.image_metadata?.preview_url ||
    null;
  if (!raw) return null;
  if (raw.startsWith("http://") || raw.startsWith("https://") || raw.startsWith("blob:")) {
    return raw;
  }
  return `${API_BASE}${raw.startsWith("/") ? "" : "/"}${raw}`;
}

function formatDate(value) {
  if (!value) return "—";
  const d = new Date(value);
  if (Number.isNaN(d.getTime())) return "—";
  return d.toLocaleDateString(undefined, {
    year: "numeric",
    month: "short",
    day: "numeric",
  });
}

function normalizeProjectStatus(project) {
  const raw = String(project?.status || "").toLowerCase();
  if (raw) return raw;
  if (project?.has_estimates || project?.estimated_total != null) return "estimated";
  if ((project?.regions_count ?? 0) > 0) return "regions_defined";
  if (project?.preview_url || project?.preview_path) return "uploaded";
  return "draft";
}

export default function ProjectDashboard({
  activeProjectId,
  onOpenProject,
  onCreateAndContinue,
}) {
  const [projects, setProjects] = useState([]);
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState(null);

  // Create project modal/drawer state
  const [isCreateOpen, setIsCreateOpen] = useState(false);
  const [projectName, setProjectName] = useState("");
  const [creating, setCreating] = useState(false);
  const [createError, setCreateError] = useState(null);

  // Delete confirmation state
  const [pendingDelete, setPendingDelete] = useState(null);
  const [deletingId, setDeletingId] = useState(null);
  const [actionNotice, setActionNotice] = useState(null);

  const loadProjects = useCallback(async (signal) => {
    setLoading(true);
    setLoadError(null);
    try {
      const list = await fetchProjects({ signal });
      setProjects(Array.isArray(list) ? list : []);
    } catch (err) {
      if (err?.name === "CanceledError" || err?.code === "ERR_CANCELED") return;
      const parsed = parseApiError(err, "Failed to load saved projects");
      setLoadError(parsed.message);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    const controller = new AbortController();
    loadProjects(controller.signal);
    return () => controller.abort();
  }, [loadProjects]);

  const sortedProjects = useMemo(() => {
    return [...projects].sort((a, b) => {
      const ta = new Date(a?.updated_at || a?.created_at || 0).getTime();
      const tb = new Date(b?.updated_at || b?.created_at || 0).getTime();
      return tb - ta;
    });
  }, [projects]);

  const handleCreateSubmit = async (e) => {
    e.preventDefault();
    setCreating(true);
    setCreateError(null);
    setActionNotice(null);
    try {
      const created = await createProject({ name: projectName });
      const newId = created?.project_id ?? created?.id;
      const freshState = {
        project_id: newId,
        project_name: created?.name ?? (projectName.trim() || "Untitled Renovation"),
        preview_path: null,
        image_metadata: null,
        dimensions: null,
        quality: null,
        quality_issues: [],
        quality_passed: false,
        regions: [],
        materials: created?.materials || {},
        estimates: created?.estimates || null,
      };
      setIsCreateOpen(false);
      setProjectName("");
      onCreateAndContinue?.(freshState);
    } catch (err) {
      const parsed = parseApiError(err, "Could not create project");
      setCreateError(parsed.message);
    } finally {
      setCreating(false);
    }
  };

  const handleConfirmDelete = async () => {
    if (!pendingDelete) return;
    const targetId = pendingDelete.project_id ?? pendingDelete.id;
    setDeletingId(targetId);
    setActionNotice(null);
    try {
      await deleteProject(targetId);
      setProjects((prev) =>
        prev.filter((p) => (p.project_id ?? p.id) !== targetId)
      );
      setPendingDelete(null);
      setActionNotice(`Deleted "${pendingDelete.name || "Untitled Renovation"}".`);
    } catch (err) {
      const parsed = parseApiError(err, "Failed to delete project");
      setLoadError(parsed.message);
      setPendingDelete(null);
    } finally {
      setDeletingId(null);
    }
  };

  return (
    <div className="mx-auto w-full max-w-6xl space-y-6">
      {/* Header & Advisory Disclaimer */}
      <header className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm sm:p-8">
        <div className="flex flex-col gap-5 lg:flex-row lg:items-start lg:justify-between">
          <div className="max-w-3xl">
            <p className="text-xs font-semibold uppercase tracking-wider text-indigo-600">
              Step 1 · Project Dashboard
            </p>
            <h1 className="mt-1 text-2xl font-bold tracking-tight text-slate-900 sm:text-3xl">
              Exterior Renovation &amp; Cost Planner
            </h1>
            <p className="mt-2.5 text-sm leading-relaxed text-slate-600 sm:text-base">
              Pre-construction planning assistant for low-rise residential exteriors.
              Explore visual previews, estimate material quantities, and review
              approximate, configurable cost budgets before engaging contractors.
            </p>
            <div className="mt-4 rounded-xl border border-amber-200 bg-amber-50 px-4 py-3 text-xs leading-relaxed text-amber-950">
              <strong className="font-semibold">Advisory Notice:</strong> Visual
              redesigns, area takeoffs, and cost estimates are approximate planning
              aids only—not structural engineering assessments, code/zoning
              approvals, or binding quotations.
            </div>
          </div>

          <div className="shrink-0">
            <button
              type="button"
              onClick={() => {
                setCreateError(null);
                setIsCreateOpen(true);
              }}
              className="inline-flex w-full items-center justify-center gap-2 rounded-xl bg-indigo-600 px-5 py-3 text-sm font-semibold text-white shadow-sm transition hover:bg-indigo-700 focus:outline-none focus:ring-2 focus:ring-indigo-500 focus:ring-offset-2 sm:w-auto"
            >
              <span aria-hidden="true">+</span>
              Create New Project
            </button>
          </div>
        </div>
      </header>

      {/* Workflow Guide & Photo Tips */}
      <section
        aria-labelledby="workflow-heading"
        className="grid grid-cols-1 gap-5 lg:grid-cols-12"
      >
        <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm lg:col-span-8">
          <h2 id="workflow-heading" className="text-sm font-semibold text-slate-900">
            How the Planning Workflow Works
          </h2>
          <ol className="mt-3.5 grid grid-cols-1 gap-2.5 sm:grid-cols-2">
            {WORKFLOW_STEPS.map((label, idx) => (
              <li
                key={label}
                className="flex items-center gap-3 rounded-xl border border-slate-100 bg-slate-50/80 px-3.5 py-2.5 text-xs font-medium text-slate-700 sm:text-sm"
              >
                <span className="flex h-6 w-6 shrink-0 items-center justify-center rounded-full bg-indigo-100 font-mono text-xs font-bold text-indigo-700">
                  {idx + 1}
                </span>
                <span>{label}</span>
              </li>
            ))}
          </ol>
        </div>

        <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm lg:col-span-4">
          <h2 className="text-sm font-semibold text-slate-900">
            Exterior Photo Tips
          </h2>
          <ul className="mt-3.5 space-y-2.5 text-xs leading-relaxed text-slate-600 sm:text-sm">
            {PHOTO_TIPS.map((tip) => (
              <li key={tip} className="flex gap-2.5">
                <span className="mt-1.5 h-1.5 w-1.5 shrink-0 rounded-full bg-indigo-500" />
                <span>{tip}</span>
              </li>
            ))}
          </ul>
        </div>
      </section>

      {/* Action Feedback */}
      {actionNotice && (
        <div
          role="status"
          className="rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm text-emerald-900"
        >
          {actionNotice}
        </div>
      )}

      {/* Previously Saved Projects */}
      <section
        aria-labelledby="saved-projects-heading"
        className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm sm:p-6"
      >
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-100 pb-4">
          <div>
            <h2
              id="saved-projects-heading"
              className="text-lg font-bold text-slate-900"
            >
              Saved Projects
            </h2>
            <p className="text-xs text-slate-500">
              Each project keeps its uploaded photo, polygons, materials, and
              estimates isolated.
            </p>
          </div>
          <button
            type="button"
            onClick={() => loadProjects()}
            disabled={loading}
            className="rounded-lg border border-slate-300 px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-50"
          >
            {loading ? "Refreshing..." : "Refresh"}
          </button>
        </div>

        {/* Loading State */}
        {loading && (
          <div className="mt-5 grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3">
            {[1, 2, 3].map((n) => (
              <div
                key={n}
                className="h-60 animate-pulse rounded-xl border border-slate-200 bg-slate-100"
              />
            ))}
          </div>
        )}

        {/* Error State */}
        {!loading && loadError && (
          <div
            role="alert"
            className="mt-5 flex flex-col items-start justify-between gap-3 rounded-xl border border-rose-200 bg-rose-50 p-4 text-sm text-rose-900 sm:flex-row sm:items-center"
          >
            <div>
              <p className="font-semibold">Unable to load projects</p>
              <p className="mt-0.5 text-xs text-rose-800">{loadError}</p>
            </div>
            <button
              type="button"
              onClick={() => loadProjects()}
              className="shrink-0 rounded-lg border border-rose-300 bg-white px-3.5 py-1.5 text-xs font-semibold text-rose-800 hover:bg-rose-100"
            >
              Retry
            </button>
          </div>
        )}

        {/* Empty State */}
        {!loading && !loadError && sortedProjects.length === 0 && (
          <div className="mt-5 rounded-xl border border-dashed border-slate-300 bg-slate-50/60 px-6 py-12 text-center">
            <h3 className="text-sm font-semibold text-slate-900">
              No saved renovation projects yet
            </h3>
            <p className="mx-auto mt-1 max-w-md text-xs text-slate-500">
              Start by creating a project, uploading an exterior photograph, and
              marking walls, balconies, and excluded openings.
            </p>
            <button
              type="button"
              onClick={() => {
                setCreateError(null);
                setIsCreateOpen(true);
              }}
              className="mt-4 inline-flex items-center rounded-lg bg-indigo-600 px-4 py-2 text-xs font-semibold text-white hover:bg-indigo-700"
            >
              + Create New Project
            </button>
          </div>
        )}

        {/* Cards Grid */}
        {!loading && !loadError && sortedProjects.length > 0 && (
          <div className="mt-5 grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3">
            {sortedProjects.map((project) => {
              const id = project.project_id ?? project.id;
              const thumb = resolveThumbnailUrl(project);
              const statusKey = normalizeProjectStatus(project);
              const badgeCls = STATUS_STYLES[statusKey] || STATUS_STYLES.draft;
              const isCurrent = activeProjectId && activeProjectId === id;

              return (
                <article
                  key={id}
                  className={`flex flex-col overflow-hidden rounded-xl border bg-white transition ${
                    isCurrent
                      ? "border-indigo-400 ring-1 ring-indigo-200"
                      : "border-slate-200 hover:border-slate-300"
                  }`}
                >
                  <div className="relative h-40 w-full bg-slate-100">
                    {thumb ? (
                      <img
                        src={thumb}
                        alt={project.name || "Exterior project preview"}
                        className="h-full w-full object-cover"
                      />
                    ) : (
                      <div className="flex h-full w-full items-center justify-center text-xs font-medium text-slate-400">
                        No exterior photo uploaded yet
                      </div>
                    )}
                    <span
                      className={`absolute left-3 top-3 rounded-full px-2.5 py-0.5 text-[11px] font-semibold capitalize ${badgeCls}`}
                    >
                      {statusKey.replaceAll("_", " ")}
                    </span>
                  </div>

                  <div className="flex flex-1 flex-col justify-between p-4">
                    <div>
                      <div className="flex items-start justify-between gap-2">
                        <h3 className="truncate text-sm font-bold text-slate-900">
                          {project.name || "Untitled Renovation"}
                        </h3>
                        {isCurrent && (
                          <span className="shrink-0 rounded bg-indigo-50 px-1.5 py-0.5 text-[10px] font-semibold text-indigo-700">
                            Active
                          </span>
                        )}
                      </div>
                      <p className="mt-1 text-xs text-slate-500">
                        Created {formatDate(project.created_at)}
                        {typeof project.regions_count === "number"
                          ? ` · ${project.regions_count} regions`
                          : ""}
                      </p>
                      {project.estimated_total != null && (
                        <p className="mt-1 text-[11px] text-slate-600">
                          Approx. estimate:{" "}
                          <span className="font-mono font-medium">
                            {Number(project.estimated_total).toLocaleString()}
                          </span>{" "}
                          (configurable)
                        </p>
                      )}
                    </div>

                    <div className="mt-4 flex items-center gap-2 border-t border-slate-100 pt-3">
                      <button
                        type="button"
                        onClick={() => onOpenProject?.(project)}
                        className="flex-1 rounded-lg bg-slate-900 px-3 py-1.5 text-xs font-semibold text-white hover:bg-slate-800"
                      >
                        Open / Edit
                      </button>
                      <button
                        type="button"
                        disabled={deletingId === id}
                        onClick={() => setPendingDelete(project)}
                        className="rounded-lg border border-rose-200 px-3 py-1.5 text-xs font-medium text-rose-700 hover:bg-rose-50 disabled:opacity-50"
                      >
                        {deletingId === id ? "Deleting..." : "Delete"}
                      </button>
                    </div>
                  </div>
                </article>
              );
            })}
          </div>
        )}
      </section>

      {/* Create New Project Modal */}
      {isCreateOpen && (
        <div
          role="dialog"
          aria-modal="true"
          aria-labelledby="create-project-title"
          className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/50 p-4"
        >
          <div className="w-full max-w-md rounded-2xl border border-slate-200 bg-white p-6 shadow-xl">
            <h2
              id="create-project-title"
              className="text-lg font-bold text-slate-900"
            >
              Create New Renovation Project
            </h2>
            <p className="mt-1 text-xs text-slate-600">
              Give your project a name. Next, you will upload an exterior photo.
            </p>

            <form onSubmit={handleCreateSubmit} className="mt-4 space-y-4">
              <label className="block text-xs font-medium text-slate-700">
                Project Name
                <input
                  type="text"
                  required
                  autoFocus
                  maxLength={160}
                  value={projectName}
                  onChange={(e) => setProjectName(e.target.value)}
                  placeholder="e.g., Oak House Front Facade"
                  className="mt-1.5 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm text-slate-900 focus:border-indigo-500 focus:outline-none focus:ring-2 focus:ring-indigo-500/20"
                />
              </label>

              {createError && (
                <div
                  role="alert"
                  className="rounded-lg border border-rose-200 bg-rose-50 px-3 py-2 text-xs text-rose-900"
                >
                  {createError}
                </div>
              )}

              <div className="flex justify-end gap-2 pt-1">
                <button
                  type="button"
                  disabled={creating}
                  onClick={() => setIsCreateOpen(false)}
                  className="rounded-lg border border-slate-300 px-4 py-2 text-xs font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-50"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={creating}
                  className="rounded-lg bg-indigo-600 px-4 py-2 text-xs font-semibold text-white hover:bg-indigo-700 disabled:opacity-50"
                >
                  {creating ? "Creating..." : "Create & Upload Photo"}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* Delete Confirmation Modal */}
      {pendingDelete && (
        <div
          role="dialog"
          aria-modal="true"
          aria-labelledby="delete-project-title"
          className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/50 p-4"
        >
          <div className="w-full max-w-md rounded-2xl border border-slate-200 bg-white p-6 shadow-xl">
            <h2
              id="delete-project-title"
              className="text-lg font-bold text-slate-900"
            >
              Delete Project?
            </h2>
            <p className="mt-2 text-sm text-slate-600">
              Remove{" "}
              <strong className="font-semibold text-slate-900">
                {pendingDelete.name || "Untitled Renovation"}
              </strong>{" "}
              and its saved regions, masks, and estimates? This cannot be undone.
            </p>
            <div className="mt-5 flex justify-end gap-2">
              <button
                type="button"
                disabled={Boolean(deletingId)}
                onClick={() => setPendingDelete(null)}
                className="rounded-lg border border-slate-300 px-4 py-2 text-xs font-medium text-slate-700 hover:bg-slate-50"
              >
                Cancel
              </button>
              <button
                type="button"
                disabled={Boolean(deletingId)}
                onClick={handleConfirmDelete}
                className="rounded-lg bg-rose-600 px-4 py-2 text-xs font-semibold text-white hover:bg-rose-700 disabled:opacity-50"
              >
                {deletingId ? "Deleting..." : "Delete Project"}
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}