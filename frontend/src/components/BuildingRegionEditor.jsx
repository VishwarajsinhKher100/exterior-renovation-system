import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  Circle,
  Group,
  Image as KonvaImage,
  Layer,
  Line,
  Rect,
  Stage,
  Text,
} from "react-konva";
import {
  computeNormalizedPolygonArea,
  getNextRegionLabel,
  getRegionStyle,
  REGION_TYPES,
} from "../constants/regions";
import {
  createProjectRegion,
  deleteProjectRegion,
  fetchProjectRegions,
  requestRegionSegmentAssist,
  updateProjectRegion,
} from "../services/api";

const SNAP_THRESHOLD_PX = 14;

export default function BuildingRegionEditor({
  projectState,
  onBack,
  onConfirmAll,
}) {
  const projectId = projectState?.project_id;
  const apiBase = import.meta.env.VITE_API_URL || "http://127.0.0.1:8000";

  const imageSrc = useMemo(() => {
    const raw = projectState?.preview_path;
    if (!raw) return null;
    if (raw.startsWith("http") || raw.startsWith("blob:")) return raw;
    return `${apiBase}${raw.startsWith("/") ? "" : "/"}${raw}`;
  }, [apiBase, projectState?.preview_path]);

  const containerRef = useRef(null);
  const [stageWidth, setStageWidth] = useState(860);
  const [htmlImage, setHtmlImage] = useState(null);

  const [regions, setRegions] = useState([]);
  const [selectedRegionId, setSelectedRegionId] = useState(null);
  const [activeType, setActiveType] = useState("Main Wall");
  const [draftLabel, setDraftLabel] = useState("R1");

  // Manual polygon state
  const [editorMode, setEditorMode] = useState("manual"); // "manual" | "ai_assist"
  const [isDrawing, setIsDrawing] = useState(false);
  const [draftPoints, setDraftPoints] = useState([]);

  // AI Assist prompt & candidate state
  const [promptMode, setPromptMode] = useState("positive"); // "positive" | "negative" | "box"
  const [promptPoints, setPromptPoints] = useState([]); // { x, y, label: 1 | 0 }
  const [boxStart, setBoxStart] = useState(null);
  const [promptBox, setPromptBox] = useState(null); // { x_min, y_min, x_max, y_max }
  const [candidates, setCandidates] = useState([]);
  const [assistMeta, setAssistMeta] = useState(null);
  const [assisting, setAssisting] = useState(false);

  const [loading, setLoading] = useState(false);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState(null);
  const [statusNote, setStatusNote] = useState(null);

  useEffect(() => {
    const el = containerRef.current;
    if (!el) return;
    const update = () => setStageWidth(Math.max(320, el.clientWidth));
    update();
    const ro = new ResizeObserver(update);
    ro.observe(el);
    return () => ro.disconnect();
  }, []);

  useEffect(() => {
    if (!imageSrc) {
      setHtmlImage(null);
      return;
    }
    let cancelled = false;
    const img = new window.Image();
    img.crossOrigin = "anonymous";
    img.onload = () => {
      if (!cancelled) {
        setError(null);
        setHtmlImage(img);
      }
    };
    img.onerror = () => {
      if (!cancelled) {
        setHtmlImage(null);
        setError("Failed to load exterior photograph preview from the server.");
      }
    };
    img.src = imageSrc;
    return () => {
      cancelled = true;
    };
  }, [imageSrc]);

  const aspectRatio = useMemo(() => {
    const w = htmlImage?.naturalWidth || projectState?.dimensions?.width || 4;
    const h = htmlImage?.naturalHeight || projectState?.dimensions?.height || 3;
    return h / w;
  }, [htmlImage, projectState?.dimensions]);

  const stageHeight = Math.round(stageWidth * aspectRatio);

  const loadRegions = useCallback(async () => {
    if (!projectId) return;
    setLoading(true);
    setError(null);
    try {
      const data = await fetchProjectRegions(projectId);
      const list = data?.regions || [];
      setRegions(list);
      setDraftLabel(getNextRegionLabel(list));
      if (list.length > 0 && !selectedRegionId) {
        setSelectedRegionId(list[0].region_id);
      }
    } catch (err) {
      setError(err?.response?.data?.detail || "Failed to load saved building regions.");
    } finally {
      setLoading(false);
    }
  }, [projectId, selectedRegionId]);

  useEffect(() => {
    loadRegions();
  }, [loadRegions]);

  const startDrawing = () => {
    setEditorMode("manual");
    setError(null);
    setStatusNote(null);
    setDraftLabel(getNextRegionLabel(regions));
    setDraftPoints([]);
    setIsDrawing(true);
  };

  const undoLastDraftPoint = () => setDraftPoints((prev) => prev.slice(0, -1));
  const cancelDrawing = () => {
    setIsDrawing(false);
    setDraftPoints([]);
  };

  const clearAiPrompts = () => {
    setPromptPoints([]);
    setBoxStart(null);
    setPromptBox(null);
    setCandidates([]);
    setAssistMeta(null);
  };

  const finishAndSavePolygon = useCallback(
    async (points, opts = {}) => {
      if (!projectId) return;
      if (points.length < 3 || computeNormalizedPolygonArea(points) < 1e-5) {
        setError("Polygon needs at least 3 vertices and non-zero area.");
        return;
      }

      setSaving(true);
      setError(null);
      try {
        const chosenType = opts.regionType || activeType;
        const style = getRegionStyle(chosenType);
        const created = await createProjectRegion(projectId, {
          label: (opts.label || draftLabel).trim() || getNextRegionLabel(regions),
          region_type: chosenType,
          is_opening: style.isOpening,
          source: opts.source || "manual",
          confidence: opts.confidence ?? null,
          polygon_coordinates: points,
          confirmed: false,
        });
        const nextRegions = [...regions, created];
        setRegions(nextRegions);
        setSelectedRegionId(created.region_id);
        setDraftLabel(getNextRegionLabel(nextRegions));
        setDraftPoints([]);
        setIsDrawing(false);
        setStatusNote(
          `Saved ${created.label} (${created.region_type}, ${created.source}) and generated binary mask.`
        );
      } catch (err) {
        const detail = err?.response?.data?.detail;
        setError(typeof detail === "string" ? detail : "Failed to save polygon region.");
      } finally {
        setSaving(false);
      }
    },
    [activeType, draftLabel, projectId, regions]
  );

  const runAssistRequest = useCallback(
    async (pointsOverride, boxOverride) => {
      if (!projectId) return;
      const pts = pointsOverride ?? promptPoints;
      const box = boxOverride ?? promptBox;
      if (pts.length === 0 && !box) {
        setError("Add at least one include/exclude click or a bounding box first.");
        return;
      }

      setAssisting(true);
      setError(null);
      try {
        const res = await requestRegionSegmentAssist(projectId, {
          points: pts,
          box,
          max_candidates: 3,
        });
        setAssistMeta(res);
        setCandidates(res?.candidates || []);
        if (!res?.available) {
          setStatusNote(
            res?.message || "AI Assist unavailable; manual polygon editing remains active."
          );
        } else if ((res?.candidates || []).length === 0) {
          setStatusNote(res?.message || "No candidate mask extracted; try another prompt.");
        } else {
          setStatusNote(
            "Candidate masks generated. Assign a building label and review vertices before saving."
          );
        }
      } catch (err) {
        const detail = err?.response?.data?.detail;
        setAssistMeta({
          available: false,
          status: "error",
          message:
            typeof detail === "string"
              ? detail
              : "AI Assist failed. You can still draw and edit polygons manually.",
        });
        setCandidates([]);
      } finally {
        setAssisting(false);
      }
    },
    [projectId, promptBox, promptPoints]
  );

  const handleStageMouseDown = (e) => {
    if (editorMode !== "ai_assist" || promptMode !== "box") return;
    const pos = e.target.getStage()?.getPointerPosition();
    if (!pos) return;
    const nx = Math.max(0, Math.min(1, pos.x / stageWidth));
    const ny = Math.max(0, Math.min(1, pos.y / stageHeight));
    setBoxStart({ x: nx, y: ny });
    setPromptBox({ x_min: nx, y_min: ny, x_max: nx, y_max: ny });
  };

  const handleStageMouseMove = (e) => {
    if (editorMode !== "ai_assist" || promptMode !== "box" || !boxStart) return;
    const pos = e.target.getStage()?.getPointerPosition();
    if (!pos) return;
    const nx = Math.max(0, Math.min(1, pos.x / stageWidth));
    const ny = Math.max(0, Math.min(1, pos.y / stageHeight));
    setPromptBox({
      x_min: Math.min(boxStart.x, nx),
      y_min: Math.min(boxStart.y, ny),
      x_max: Math.max(boxStart.x, nx),
      y_max: Math.max(boxStart.y, ny),
    });
  };

  const handleStageMouseUp = () => {
    if (editorMode !== "ai_assist" || promptMode !== "box" || !boxStart) return;
    setBoxStart(null);
    if (
      promptBox &&
      promptBox.x_max - promptBox.x_min > 0.02 &&
      promptBox.y_max - promptBox.y_min > 0.02
    ) {
      runAssistRequest(promptPoints, promptBox);
    }
  };

  const handleStageClick = (e) => {
    const pos = e.target.getStage()?.getPointerPosition();
    if (!pos) return;
    const nx = Math.max(0, Math.min(1, pos.x / stageWidth));
    const ny = Math.max(0, Math.min(1, pos.y / stageHeight));

    if (editorMode === "ai_assist") {
      if (promptMode === "box") return;
      const nextPoints = [
        ...promptPoints,
        { x: nx, y: ny, label: promptMode === "negative" ? 0 : 1 },
      ];
      setPromptPoints(nextPoints);
      runAssistRequest(nextPoints, promptBox);
      return;
    }

    if (!isDrawing) return;

    if (draftPoints.length >= 3) {
      const firstPx = draftPoints[0].x * stageWidth;
      const firstPy = draftPoints[0].y * stageHeight;
      if (Math.hypot(pos.x - firstPx, pos.y - firstPy) <= SNAP_THRESHOLD_PX) {
        finishAndSavePolygon(draftPoints, { source: "manual" });
        return;
      }
    }

    setDraftPoints((prev) => [...prev, { x: nx, y: ny }]);
  };

  const handleAcceptCandidate = async (candidate) => {
    await finishAndSavePolygon(candidate.polygon_coordinates, {
      label: getNextRegionLabel(regions),
      regionType: activeType,
      source: "ai_assisted",
      confidence: candidate.confidence,
    });
    setCandidates((prev) =>
      prev.filter((c) => c.candidate_id !== candidate.candidate_id)
    );
  };

  const handleRejectCandidate = (candidateId) => {
    setCandidates((prev) => prev.filter((c) => c.candidate_id !== candidateId));
  };

  const handleVertexDragEnd = async (region, idx, e) => {
    const nx = Math.max(0, Math.min(1, e.target.x() / stageWidth));
    const ny = Math.max(0, Math.min(1, e.target.y() / stageHeight));
    const updatedCoords = region.polygon_coordinates.map((pt, i) =>
      i === idx ? { x: nx, y: ny } : pt
    );

    if (computeNormalizedPolygonArea(updatedCoords) < 1e-5) {
      setError("Cannot collapse polygon into zero area.");
      await loadRegions();
      return;
    }

    setSaving(true);
    setError(null);
    try {
      const updated = await updateProjectRegion(projectId, region.region_id, {
        polygon_coordinates: updatedCoords,
      });
      setRegions((prev) =>
        prev.map((r) => (r.region_id === region.region_id ? updated : r))
      );
      setStatusNote(`Updated ${updated.label} vertex and regenerated mask.`);
    } catch (err) {
      setError(err?.response?.data?.detail || "Failed to update vertex.");
      await loadRegions();
    } finally {
      setSaving(false);
    }
  };

  const handleTypeChange = async (region, nextType) => {
    const style = getRegionStyle(nextType);
    setSaving(true);
    setError(null);
    try {
      const updated = await updateProjectRegion(projectId, region.region_id, {
        region_type: nextType,
        is_opening: style.isOpening,
      });
      setRegions((prev) =>
        prev.map((r) => (r.region_id === region.region_id ? updated : r))
      );
    } catch (err) {
      setError(err?.response?.data?.detail || "Failed to change region type.");
    } finally {
      setSaving(false);
    }
  };

  const handleToggleConfirm = async (region) => {
    setSaving(true);
    setError(null);
    try {
      const updated = await updateProjectRegion(projectId, region.region_id, {
        confirmed: !region.confirmed,
      });
      setRegions((prev) =>
        prev.map((r) => (r.region_id === region.region_id ? updated : r))
      );
    } catch (err) {
      setError(err?.response?.data?.detail || "Failed to update confirmation status.");
    } finally {
      setSaving(false);
    }
  };

  const handleDeleteRegion = async (regionId) => {
    setSaving(true);
    setError(null);
    try {
      await deleteProjectRegion(projectId, regionId);
      const remaining = regions.filter((r) => r.region_id !== regionId);
      setRegions(remaining);
      if (selectedRegionId === regionId) {
        setSelectedRegionId(remaining[0]?.region_id || null);
      }
      setDraftLabel(getNextRegionLabel(remaining));
      setStatusNote("Region and its binary mask were removed.");
    } catch (err) {
      setError(err?.response?.data?.detail || "Failed to delete region.");
    } finally {
      setSaving(false);
    }
  };

  const allConfirmed = regions.length > 0 && regions.every((r) => r.confirmed);

  return (
    <section className="mx-auto w-full max-w-7xl rounded-2xl border border-slate-200 bg-white p-4 shadow-sm sm:p-6">
      {/* Header */}
      <div className="flex flex-col gap-3 border-b border-slate-200 pb-4 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <p className="text-xs font-semibold uppercase tracking-wider text-indigo-600">
            Step 3 of 3 · Building Region Identification
          </p>
          <h1 className="text-xl font-bold text-slate-900 sm:text-2xl">
            Polygon Region Editor (Manual + AI Assist)
          </h1>
          <p className="mt-1 text-xs text-slate-600 sm:text-sm">
            AI segmentation masks are class-agnostic geometry suggestions — you must
            explicitly assign a building label (<span className="font-medium">Main Wall</span>,{" "}
            <span className="font-medium">Balcony</span>, <span className="font-medium">Window</span>, etc.)
            and confirm every region.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            onClick={onBack}
            className="rounded-lg border border-slate-300 px-3.5 py-2 text-sm font-medium text-slate-700 hover:bg-slate-50"
          >
            Back to Upload
          </button>
          <button
            type="button"
            disabled={!allConfirmed || saving}
            onClick={() => onConfirmAll?.(regions)}
            className="rounded-lg bg-slate-900 px-4 py-2 text-sm font-semibold text-white hover:bg-slate-800 disabled:cursor-not-allowed disabled:bg-slate-300 disabled:text-slate-500"
          >
            Confirm Regions &amp; Continue
          </button>
        </div>
      </div>

      {/* Mode & Drawing Toolbar */}
      <div className="mt-4 flex flex-wrap items-center gap-2.5 rounded-xl bg-slate-50 p-3">
        <div className="inline-flex rounded-lg border border-slate-300 bg-white p-0.5 text-xs">
          <button
            type="button"
            onClick={() => setEditorMode("manual")}
            className={`rounded-md px-2.5 py-1 font-medium ${
              editorMode === "manual"
                ? "bg-slate-900 text-white"
                : "text-slate-700 hover:bg-slate-100"
            }`}
          >
            Manual Polygon
          </button>
          <button
            type="button"
            onClick={() => {
              setIsDrawing(false);
              setEditorMode("ai_assist");
            }}
            className={`rounded-md px-2.5 py-1 font-medium ${
              editorMode === "ai_assist"
                ? "bg-indigo-600 text-white"
                : "text-slate-700 hover:bg-slate-100"
            }`}
          >
            AI Assist
          </button>
        </div>

        <label className="flex items-center gap-1.5 text-xs font-medium text-slate-700">
          Label
          <input
            type="text"
            value={draftLabel}
            onChange={(e) => setDraftLabel(e.target.value)}
            className="w-20 rounded-md border border-slate-300 bg-white px-2 py-1.5 font-mono text-xs"
          />
        </label>

        <label className="flex items-center gap-1.5 text-xs font-medium text-slate-700">
          Type
          <select
            value={activeType}
            onChange={(e) => setActiveType(e.target.value)}
            className="rounded-md border border-slate-300 bg-white px-2.5 py-1.5 text-xs"
          >
            {REGION_TYPES.map((t) => (
              <option key={t.value} value={t.value}>
                {t.value} {t.isOpening ? "(Excluded)" : ""}
              </option>
            ))}
          </select>
        </label>

        {editorMode === "manual" ? (
          !isDrawing ? (
            <button
              type="button"
              onClick={startDrawing}
              disabled={!projectId || saving}
              className="rounded-lg bg-indigo-600 px-3.5 py-1.5 text-xs font-semibold text-white hover:bg-indigo-700 disabled:opacity-50"
            >
              + Add Region Polygon
            </button>
          ) : (
            <>
              <button
                type="button"
                onClick={() => finishAndSavePolygon(draftPoints, { source: "manual" })}
                disabled={draftPoints.length < 3 || saving}
                className="rounded-lg bg-emerald-600 px-3.5 py-1.5 text-xs font-semibold text-white hover:bg-emerald-700 disabled:opacity-50"
              >
                Close &amp; Save ({draftPoints.length} pts)
              </button>
              <button
                type="button"
                onClick={undoLastDraftPoint}
                disabled={draftPoints.length === 0}
                className="rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-100 disabled:opacity-50"
              >
                Undo Point
              </button>
              <button
                type="button"
                onClick={cancelDrawing}
                className="rounded-lg border border-rose-200 bg-white px-3 py-1.5 text-xs font-medium text-rose-700 hover:bg-rose-50"
              >
                Cancel
              </button>
            </>
          )
        ) : (
          <>
            <select
              value={promptMode}
              onChange={(e) => setPromptMode(e.target.value)}
              className="rounded-md border border-slate-300 bg-white px-2 py-1.5 text-xs"
            >
              <option value="positive">Click: Include (+)</option>
              <option value="negative">Click: Exclude (-)</option>
              <option value="box">Drag: Bounding Box</option>
            </select>
            <button
              type="button"
              onClick={() => runAssistRequest()}
              disabled={assisting || (promptPoints.length === 0 && !promptBox)}
              className="rounded-lg bg-indigo-600 px-3 py-1.5 text-xs font-semibold text-white hover:bg-indigo-700 disabled:opacity-50"
            >
              {assisting ? "Segmenting..." : "Retry AI Mask"}
            </button>
            <button
              type="button"
              onClick={clearAiPrompts}
              className="rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-100"
            >
              Clear Prompts
            </button>
          </>
        )}

        {(saving || assisting) && (
          <span className="ml-auto text-xs font-medium text-indigo-700">
            {assisting ? "Generating candidate masks..." : "Saving & updating mask..."}
          </span>
        )}
      </div>

      {assistMeta && !assistMeta.available && (
        <div className="mt-3 rounded-lg border border-amber-200 bg-amber-50 px-3.5 py-2 text-xs text-amber-950">
          {assistMeta.message}
        </div>
      )}
      {error && (
        <div
          role="alert"
          className="mt-3 rounded-lg border border-rose-200 bg-rose-50 px-3.5 py-2 text-xs text-rose-900"
        >
          {error}
        </div>
      )}
      {statusNote && !error && (
        <div className="mt-3 rounded-lg border border-emerald-200 bg-emerald-50 px-3.5 py-2 text-xs text-emerald-900">
          {statusNote}
        </div>
      )}

      {/* Candidate Mask Review Strip */}
      {candidates.length > 0 && (
        <div className="mt-3 rounded-xl border border-indigo-200 bg-indigo-50/60 p-3">
          <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
            <span className="font-semibold text-indigo-950">
              AI Candidate Masks ({candidates.length}) — assign Type above, then accept to edit vertices
            </span>
            <span className="text-indigo-800">
              Class-agnostic suggestion (no semantic label from SAM/SAM 2)
            </span>
          </div>
          <div className="mt-2.5 flex flex-wrap gap-2">
            {candidates.map((cand, idx) => (
              <div
                key={cand.candidate_id}
                className="flex items-center gap-2 rounded-lg border border-indigo-200 bg-white px-3 py-1.5 text-xs"
              >
                <span className="font-mono font-semibold text-slate-800">
                  Candidate #{idx + 1} ({Math.round(cand.confidence * 100)}%)
                </span>
                <button
                  type="button"
                  onClick={() => handleAcceptCandidate(cand)}
                  className="rounded bg-emerald-600 px-2 py-0.5 font-medium text-white hover:bg-emerald-700"
                >
                  Accept as {activeType}
                </button>
                <button
                  type="button"
                  onClick={() => handleRejectCandidate(cand.candidate_id)}
                  className="rounded border border-slate-300 px-2 py-0.5 text-slate-700 hover:bg-slate-100"
                >
                  Reject
                </button>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* Main Canvas + Region Sidebar */}
      <div className="mt-5 grid grid-cols-1 gap-5 lg:grid-cols-12">
        <div ref={containerRef} className="lg:col-span-8">
          <div className="overflow-hidden rounded-xl border border-slate-300 bg-slate-900">
            {loading && !htmlImage ? (
              <div className="flex h-80 items-center justify-center text-sm text-slate-300">
                Loading exterior photograph...
              </div>
            ) : (
              <Stage
                width={stageWidth}
                height={stageHeight}
                onClick={handleStageClick}
                onMouseDown={handleStageMouseDown}
                onMouseMove={handleStageMouseMove}
                onMouseUp={handleStageMouseUp}
                className={
                  isDrawing || editorMode === "ai_assist"
                    ? "cursor-crosshair"
                    : "cursor-default"
                }
              >
                <Layer>
                  {htmlImage && (
                    <KonvaImage
                      image={htmlImage}
                      width={stageWidth}
                      height={stageHeight}
                    />
                  )}

                  {/* Saved Regions */}
                  {regions.map((region) => {
                    const style = getRegionStyle(region.region_type);
                    const isSelected = region.region_id === selectedRegionId;
                    const flatPts = region.polygon_coordinates.flatMap((pt) => [
                      pt.x * stageWidth,
                      pt.y * stageHeight,
                    ]);
                    const first = region.polygon_coordinates[0] || { x: 0, y: 0 };

                    return (
                      <Group
                        key={region.region_id}
                        onClick={(e) => {
                          e.cancelBubble = true;
                          setSelectedRegionId(region.region_id);
                        }}
                      >
                        <Line
                          points={flatPts}
                          closed
                          fill={style.fill}
                          stroke={style.stroke}
                          strokeWidth={isSelected ? 3 : 2}
                          dash={region.is_opening ? [6, 4] : undefined}
                        />
                        <Text
                          x={first.x * stageWidth + 4}
                          y={first.y * stageHeight + 4}
                          text={`${region.label} · ${region.region_type}${
                            region.source === "ai_assisted" ? " [AI]" : ""
                          }${region.confirmed ? " ✓" : ""}`}
                          fontSize={12}
                          fontStyle="bold"
                          fill="#ffffff"
                          padding={3}
                        />
                        {isSelected &&
                          region.polygon_coordinates.map((pt, idx) => (
                            <Circle
                              key={`${region.region_id}-v-${idx}`}
                              x={pt.x * stageWidth}
                              y={pt.y * stageHeight}
                              radius={6}
                              fill="#ffffff"
                              stroke={style.stroke}
                              strokeWidth={2.5}
                              draggable
                              onDragEnd={(e) => handleVertexDragEnd(region, idx, e)}
                            />
                          ))}
                      </Group>
                    );
                  })}

                  {/* AI Candidate Overlays */}
                  {candidates.map((cand) => (
                    <Line
                      key={`cand-${cand.candidate_id}`}
                      points={cand.polygon_coordinates.flatMap((pt) => [
                        pt.x * stageWidth,
                        pt.y * stageHeight,
                      ])}
                      closed
                      fill="rgba(99, 102, 241, 0.25)"
                      stroke="#4f46e5"
                      strokeWidth={2}
                      dash={[8, 4]}
                    />
                  ))}

                  {/* AI Prompt Box */}
                  {promptBox && (
                    <Rect
                      x={promptBox.x_min * stageWidth}
                      y={promptBox.y_min * stageHeight}
                      width={(promptBox.x_max - promptBox.x_min) * stageWidth}
                      height={(promptBox.y_max - promptBox.y_min) * stageHeight}
                      stroke="#f59e0b"
                      strokeWidth={2}
                      dash={[6, 3]}
                    />
                  )}

                  {/* AI Prompt Points */}
                  {promptPoints.map((pt, idx) => (
                    <Circle
                      key={`pt-${idx}`}
                      x={pt.x * stageWidth}
                      y={pt.y * stageHeight}
                      radius={6}
                      fill={pt.label === 1 ? "#22c55e" : "#ef4444"}
                      stroke="#ffffff"
                      strokeWidth={2}
                    />
                  ))}

                  {/* Active Manual Draft Polygon */}
                  {isDrawing && draftPoints.length > 0 && (
                    <Group>
                      <Line
                        points={draftPoints.flatMap((pt) => [
                          pt.x * stageWidth,
                          pt.y * stageHeight,
                        ])}
                        closed={false}
                        stroke="#facc15"
                        strokeWidth={2.5}
                        dash={[6, 3]}
                      />
                      {draftPoints.map((pt, idx) => (
                        <Circle
                          key={`draft-${idx}`}
                          x={pt.x * stageWidth}
                          y={pt.y * stageHeight}
                          radius={idx === 0 && draftPoints.length >= 3 ? 8 : 5}
                          fill={idx === 0 ? "#22c55e" : "#facc15"}
                          stroke="#0f172a"
                          strokeWidth={2}
                        />
                      ))}
                    </Group>
                  )}
                </Layer>
              </Stage>
            )}
          </div>
        </div>

        {/* Region List Sidebar */}
        <aside className="space-y-3 lg:col-span-4">
          <div className="flex items-center justify-between">
            <h2 className="text-sm font-semibold text-slate-900">
              Identified Regions ({regions.length})
            </h2>
            <span className="text-xs text-slate-500">
              {regions.filter((r) => r.confirmed).length}/{regions.length} confirmed
            </span>
          </div>

          {regions.length === 0 ? (
            <div className="rounded-xl border border-dashed border-slate-300 p-4 text-xs text-slate-500">
              No regions yet. Use AI Assist to propose a mask or click &ldquo;+ Add Region
              Polygon&rdquo; to draw manually.
            </div>
          ) : (
            <ul className="space-y-2.5">
              {regions.map((region) => {
                const style = getRegionStyle(region.region_type);
                const isSelected = region.region_id === selectedRegionId;

                return (
                  <li
                    key={region.region_id}
                    onClick={() => setSelectedRegionId(region.region_id)}
                    className={`cursor-pointer rounded-xl border p-3 transition ${
                      isSelected
                        ? "border-indigo-500 bg-indigo-50/40"
                        : "border-slate-200 bg-white hover:border-slate-300"
                    }`}
                  >
                    <div className="flex items-center justify-between gap-2">
                      <div className="flex flex-wrap items-center gap-1.5">
                        <span
                          className="h-3.5 w-3.5 rounded-full"
                          style={{ backgroundColor: style.stroke }}
                        />
                        <span className="font-mono text-xs font-bold text-slate-900">
                          {region.label}
                        </span>
                        <span className="rounded bg-slate-100 px-1.5 py-0.5 text-[10px] font-medium text-slate-700">
                          {region.source === "ai_assisted" ? "AI Assisted" : "Manual"}
                        </span>
                        {region.is_opening && (
                          <span className="rounded bg-rose-100 px-1.5 py-0.5 text-[10px] font-semibold text-rose-800">
                            Excluded Opening
                          </span>
                        )}
                      </div>
                      <button
                        type="button"
                        onClick={(e) => {
                          e.stopPropagation();
                          handleDeleteRegion(region.region_id);
                        }}
                        className="text-xs font-medium text-rose-600 hover:underline"
                      >
                        Delete
                      </button>
                    </div>

                    <div className="mt-2">
                      <select
                        value={region.region_type}
                        onClick={(e) => e.stopPropagation()}
                        onChange={(e) => handleTypeChange(region, e.target.value)}
                        className="w-full rounded-md border border-slate-300 bg-white px-2 py-1 text-xs"
                      >
                        {REGION_TYPES.map((t) => (
                          <option key={t.value} value={t.value}>
                            {t.value}
                          </option>
                        ))}
                      </select>
                    </div>

                    <div className="mt-2.5 flex items-center justify-between text-xs">
                      <label
                        onClick={(e) => e.stopPropagation()}
                        className="flex items-center gap-1.5 font-medium text-slate-700"
                      >
                        <input
                          type="checkbox"
                          checked={region.confirmed}
                          onChange={() => handleToggleConfirm(region)}
                          className="rounded border-slate-300 text-indigo-600"
                        />
                        Confirmed
                      </label>
                      <a
                        href={`${apiBase}${region.mask_url}`}
                        target="_blank"
                        rel="noreferrer"
                        onClick={(e) => e.stopPropagation()}
                        className="text-[11px] font-medium text-indigo-600 hover:underline"
                      >
                        View Mask
                      </a>
                    </div>
                  </li>
                );
              })}
            </ul>
          )}
        </aside>
      </div>
    </section>
  );
}