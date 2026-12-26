from __future__ import annotations

from abc import ABC, abstractmethod
from concurrent.futures import ThreadPoolExecutor, TimeoutError as FuturesTimeoutError
from dataclasses import dataclass
from pathlib import Path
from uuid import uuid4

import cv2
import numpy as np

from app.core.config import settings
from app.schemas.region import BoundingBoxPrompt, PolygonPoint, PromptPoint
from app.services.mask_service import _safe_project_masks_dir as _safe_masks_dir


class SegmentationUnavailableError(RuntimeError):
    """Raised when weights are missing, backend is disabled, timed out, or OOM."""


@dataclass
class RawCandidateMask:
    mask: np.ndarray  # uint8 HxW, 255 = foreground, 0 = background
    confidence: float
    adapter: str


class SegmentationAdapter(ABC):
    name: str = "base"

    @abstractmethod
    def predict_masks(
        self,
        image_bgr: np.ndarray,
        points: list[PromptPoint],
        box: BoundingBoxPrompt | None,
        max_candidates: int,
    ) -> list[RawCandidateMask]:
        raise NotImplementedError


class Sam2LocalAdapter(SegmentationAdapter):
    """
    Adapter hook for pretrained SAM/SAM 2 weights.
    Gracefully raises SegmentationUnavailableError if weights/packages are absent.
    """

    name = "sam2_local"

    def __init__(self, checkpoint_path: Path | None, device: str) -> None:
        self.checkpoint_path = checkpoint_path
        self.device = device

    def predict_masks(
        self,
        image_bgr: np.ndarray,
        points: list[PromptPoint],
        box: BoundingBoxPrompt | None,
        max_candidates: int,
    ) -> list[RawCandidateMask]:
        if not self.checkpoint_path or not self.checkpoint_path.exists():
            raise SegmentationUnavailableError("SAM/SAM 2 checkpoint weights not found.")
        try:
            import torch  # noqa: F401
            from sam2.build_sam import build_sam2  # type: ignore  # noqa: F401
        except Exception as exc:
            raise SegmentationUnavailableError(
                "SAM 2 runtime dependencies are not installed."
            ) from exc

        # Wire your SAM2ImagePredictor inference here without training from scratch.
        raise SegmentationUnavailableError("SAM 2 predictor initialization not configured.")


class GrabCutPromptAdapter(SegmentationAdapter):
    """
    Lightweight OpenCV prompt-guided fallback adapter when heavy SAM/SAM 2
    weights are not installed. Still class-agnostic and requires user labeling.
    """

    name = "opencv_grabcut_assist"

    def predict_masks(
        self,
        image_bgr: np.ndarray,
        points: list[PromptPoint],
        box: BoundingBoxPrompt | None,
        max_candidates: int,
    ) -> list[RawCandidateMask]:
        h, w = image_bgr.shape[:2]
        mask = np.zeros((h, w), dtype=np.uint8)

        if box is not None:
            x0 = max(0, min(w - 1, int(box.x_min * w)))
            y0 = max(0, min(h - 1, int(box.y_min * h)))
            x1 = max(x0 + 4, min(w, int(box.x_max * w)))
            y1 = max(y0 + 4, min(h, int(box.y_max * h)))
            rect = (x0, y0, x1 - x0, y1 - y0)
        else:
            xs = [p.x * w for p in points if p.label == 1] or [points[0].x * w]
            ys = [p.y * h for p in points if p.label == 1] or [points[0].y * h]
            cx, cy = float(np.mean(xs)), float(np.mean(ys))
            rw, rh = max(48, int(w * 0.28)), max(48, int(h * 0.28))
            x0 = max(0, int(cx - rw / 2))
            y0 = max(0, int(cy - rh / 2))
            rect = (x0, y0, min(w - x0, rw), min(h - y0, rh))

        bgd_model = np.zeros((1, 65), np.float64)
        fgd_model = np.zeros((1, 65), np.float64)

        try:
            cv2.grabCut(
                image_bgr,
                mask,
                rect,
                bgd_model,
                fgd_model,
                3,
                cv2.GC_INIT_WITH_RECT,
            )
        except cv2.error as exc:
            raise SegmentationUnavailableError(f"GrabCut fallback failed: {exc}") from exc

        for pt in points:
            px = max(0, min(w - 1, int(pt.x * w)))
            py = max(0, min(h - 1, int(pt.y * h)))
            cv2.circle(
                mask,
                (px, py),
                radius=max(6, min(w, h) // 45),
                color=int(cv2.GC_FGD if pt.label == 1 else cv2.GC_BGD),
                thickness=-1,
            )

        binary = np.where(
            (mask == cv2.GC_FGD) | (mask == cv2.GC_PR_FGD), 255, 0
        ).astype(np.uint8)

        candidates = [RawCandidateMask(mask=binary, confidence=0.62, adapter=self.name)]
        if max_candidates > 1:
            kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (9, 9))
            dilated = cv2.dilate(binary, kernel, iterations=1)
            candidates.append(
                RawCandidateMask(mask=dilated, confidence=0.51, adapter=self.name)
            )
        return candidates[:max_candidates]


def build_segmentation_adapter() -> SegmentationAdapter:
    backend = (settings.ai_adapter_backend or "heuristic_fallback").lower()
    if backend == "sam2":
        return Sam2LocalAdapter(settings.ai_checkpoint_path, settings.ai_device)
    return GrabCutPromptAdapter()


def mask_to_polygon(
    binary_mask: np.ndarray,
    min_area_ratio: float = 0.002,
) -> list[PolygonPoint]:
    h, w = binary_mask.shape[:2]
    total_area = float(max(h * w, 1))
    contours, _ = cv2.findContours(
        binary_mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE
    )
    if not contours:
        return []

    largest = max(contours, key=cv2.contourArea)
    if cv2.contourArea(largest) / total_area < min_area_ratio:
        return []

    perimeter = cv2.arcLength(largest, closed=True)
    epsilon = max(1.5, 0.012 * perimeter)
    approx = cv2.approxPolyDP(largest, epsilon, closed=True)
    pts = approx if len(approx) >= 3 else largest

    coords: list[PolygonPoint] = []
    for row in pts:
        x_px, y_px = float(row[0][0]), float(row[0][1])
        coords.append(
            PolygonPoint(
                x=max(0.0, min(1.0, x_px / max(w - 1, 1))),
                y=max(0.0, min(1.0, y_px / max(h - 1, 1))),
            )
        )
    return coords if len(coords) >= 3 else []


def run_segment_assist(
    project_id: str,
    image_path: Path,
    points: list[PromptPoint],
    box: BoundingBoxPrompt | None,
    max_candidates: int,
) -> tuple[bool, str, str, str, list[dict]]:
    """
    Returns (available, status, adapter_name, message, candidates).
    Never raises for model unavailability, timeout, or OOM.
    """
    adapter = build_segmentation_adapter()

    if not settings.ai_assist_enabled:
        return (
            False,
            "disabled",
            adapter.name,
            "AI segmentation assist is disabled. Continue using manual polygon drawing.",
            [],
        )

    if not image_path.exists():
        return (
            False,
            "error",
            adapter.name,
            "Source project image is missing on disk; use manual polygon drawing.",
            [],
        )

    image_bgr = cv2.imread(str(image_path), cv2.IMREAD_COLOR)
    if image_bgr is None:
        return (
            False,
            "error",
            adapter.name,
            "Unable to decode project image for AI assist.",
            [],
        )

    limit = min(max_candidates, settings.ai_max_candidates)
    executor = ThreadPoolExecutor(max_workers=1)
    try:
        future = executor.submit(
            adapter.predict_masks, image_bgr, points, box, limit
        )
        raw_candidates = future.result(timeout=settings.ai_assist_timeout_sec)
    except FuturesTimeoutError:
        return (
            False,
            "fallback",
            adapter.name,
            "AI segmentation timed out. Manual polygon editing remains available.",
            [],
        )
    except MemoryError:
        return (
            False,
            "fallback",
            adapter.name,
            "AI segmentation hit memory limits. Manual polygon editing remains available.",
            [],
        )
    except SegmentationUnavailableError as exc:
        return (
            False,
            "fallback",
            adapter.name,
            f"{exc} Manual polygon editing remains available.",
            [],
        )
    except Exception:
        return (
            False,
            "error",
            adapter.name,
            "AI segmentation failed unexpectedly. Manual polygon editing remains available.",
            [],
        )
    finally:
        executor.shutdown(wait=False, cancel_futures=True)

    assist_dir = _safe_masks_dir(project_id) / "assist"
    assist_dir.mkdir(parents=True, exist_ok=True)

    serialized: list[dict] = []
    for cand in raw_candidates:
        polygon = mask_to_polygon(cand.mask, settings.ai_min_contour_area_ratio)
        if len(polygon) < 3:
            continue
        cid = uuid4().hex[:12]
        mask_filename = f"cand_{cid}.png"
        cv2.imwrite(str(assist_dir / mask_filename), cand.mask)
        serialized.append(
            {
                "candidate_id": cid,
                "source": "ai_assisted",
                "adapter": cand.adapter,
                "confidence": round(float(cand.confidence), 3),
                "polygon_coordinates": [pt.model_dump() for pt in polygon],
                "preview_mask_url": f"/uploads/{project_id}/masks/assist/{mask_filename}",
                "requires_manual_label": True,
            }
        )

    if not serialized:
        return (
            True,
            "fallback",
            adapter.name,
            "No clean polygon contour could be extracted from the prompt; adjust clicks or draw manually.",
            [],
        )

    return (
        True,
        "ok",
        adapter.name,
        "Generated class-agnostic candidate masks. Assign a building label before saving.",
        serialized,
    )
