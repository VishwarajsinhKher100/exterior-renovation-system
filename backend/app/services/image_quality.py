from dataclasses import dataclass, field
from io import BytesIO
from typing import Literal

import cv2
import numpy as np
from PIL import Image, ImageOps, UnidentifiedImageError

from app.core.config import settings

MVP_QUALITY_DISCLAIMER = (
    "These checks are basic MVP heuristics (resolution, histogram/luminance, "
    "blur, and coarse edge structure). They cannot reliably determine whether "
    "every image is structurally, legally, or architecturally suitable for renovation."
)

MSG_SUCCESS = "Image uploaded successfully."
MSG_LOW_RESOLUTION = "Image resolution is too low."
MSG_TOO_DARK = "Image appears too dark."
MSG_OVEREXPOSED = "Image appears overexposed."
MSG_UNREADABLE = "Please upload a clear exterior photograph."
MSG_NO_STRUCTURE = "No building structure could be identified confidently."


@dataclass
class QualityIssueItem:
    code: str
    level: Literal["error", "warning", "info"]
    message: str


@dataclass
class QualityEvaluationResult:
    status: Literal["passed", "warning", "failed"]
    is_valid: bool
    width: int = 0
    height: int = 0
    detected_format: str | None = None
    normalized_rgb: Image.Image | None = None
    metrics: dict[str, float] = field(default_factory=dict)
    warnings: list[QualityIssueItem] = field(default_factory=list)
    errors: list[QualityIssueItem] = field(default_factory=list)
    messages: list[str] = field(default_factory=list)
    disclaimer: str = MVP_QUALITY_DISCLAIMER

    def to_dict(self) -> dict:
        return {
            "status": self.status,
            "is_valid": self.is_valid,
            "width": self.width,
            "height": self.height,
            "metrics": self.metrics,
            "warnings": [vars(w) for w in self.warnings],
            "errors": [vars(e) for e in self.errors],
            "messages": self.messages,
            "disclaimer": self.disclaimer,
        }


def _has_coarse_structure(gray: np.ndarray) -> tuple[bool, float]:
    """
    Lightweight MVP heuristic using Canny edge density and largest contour span
    to flag images lacking obvious architectural/facade edges (e.g., blank walls/sky).
    """
    blurred = cv2.GaussianBlur(gray, (5, 5), 0)
    edges = cv2.Canny(blurred, 50, 150)
    edge_density = float(np.mean(edges > 0))

    contours, _ = cv2.findContours(edges, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    frame_area = float(gray.shape[0] * gray.shape[1]) or 1.0
    max_contour_ratio = (
        max((cv2.contourArea(c) for c in contours), default=0.0) / frame_area
    )

    in_bounds = (
        settings.structure_edge_density_min
        <= edge_density
        <= settings.structure_edge_density_max
        and max_contour_ratio >= 0.01
    )
    return in_bounds, round(edge_density, 4)


def evaluate_image_quality(raw_bytes: bytes | None) -> QualityEvaluationResult:
    if not raw_bytes:
        err = QualityIssueItem(
            code="EMPTY_FILE",
            level="error",
            message=MSG_UNREADABLE,
        )
        return QualityEvaluationResult(
            status="failed",
            is_valid=False,
            errors=[err],
            messages=[err.message],
        )

    # 1. Readability & Pillow verification
    try:
        with Image.open(BytesIO(raw_bytes)) as probe:
            probe.verify()
        with Image.open(BytesIO(raw_bytes)) as img:
            transposed = ImageOps.exif_transpose(img)
            detected_format = (img.format or "").upper()
            width, height = transposed.size
            rgb = transposed.convert("RGB")
    except (UnidentifiedImageError, OSError, ValueError, Exception):
        err = QualityIssueItem(
            code="UNREADABLE_IMAGE",
            level="error",
            message=MSG_UNREADABLE,
        )
        return QualityEvaluationResult(
            status="failed",
            is_valid=False,
            errors=[err],
            messages=[err.message],
        )

    errors: list[QualityIssueItem] = []
    warnings: list[QualityIssueItem] = []

    # 2. Dimension checks (hard-block too-small / extreme dimensions)
    if width < settings.min_width or height < settings.min_height:
        errors.append(
            QualityIssueItem(
                code="LOW_RESOLUTION",
                level="error",
                message=MSG_LOW_RESOLUTION,
            )
        )
    if width > settings.max_width or height > settings.max_height:
        errors.append(
            QualityIssueItem(
                code="EXCESSIVE_RESOLUTION",
                level="error",
                message=MSG_UNREADABLE,
            )
        )

    # 3. Luminance, histogram clipping, blur, and coarse structure heuristics
    np_rgb = np.asarray(rgb)
    bgr = cv2.cvtColor(np_rgb, cv2.COLOR_RGB2BGR)
    gray = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY)

    mean_luma = float(np.mean(gray))
    hist = cv2.calcHist([gray], [0], None, [256], [0, 256]).ravel()
    total_px = float(gray.size) or 1.0
    dark_clip_ratio = float(np.sum(hist[:20]) / total_px)
    bright_clip_ratio = float(np.sum(hist[235:]) / total_px)
    laplacian_var = float(cv2.Laplacian(gray, cv2.CV_64F).var())

    structure_ok, edge_density = _has_coarse_structure(gray)

    metrics = {
        "mean_luminance": round(mean_luma, 2),
        "dark_clip_ratio": round(dark_clip_ratio, 4),
        "bright_clip_ratio": round(bright_clip_ratio, 4),
        "blur_laplacian_variance": round(laplacian_var, 2),
        "edge_density": edge_density,
    }

    if (
        mean_luma < settings.dark_luma_threshold
        or dark_clip_ratio >= settings.dark_clip_ratio_threshold
    ):
        warnings.append(
            QualityIssueItem(
                code="TOO_DARK",
                level="warning",
                message=MSG_TOO_DARK,
            )
        )
    elif (
        mean_luma > settings.bright_luma_threshold
        or bright_clip_ratio >= settings.bright_clip_ratio_threshold
    ):
        warnings.append(
            QualityIssueItem(
                code="OVEREXPOSED",
                level="warning",
                message=MSG_OVEREXPOSED,
            )
        )

    if laplacian_var < settings.blur_laplacian_threshold:
        warnings.append(
            QualityIssueItem(
                code="EXCESSIVE_BLUR",
                level="warning",
                message=MSG_UNREADABLE,
            )
        )

    if not structure_ok:
        warnings.append(
            QualityIssueItem(
                code="NO_BUILDING_STRUCTURE",
                level="warning",
                message=MSG_NO_STRUCTURE,
            )
        )

    if errors:
        messages = [e.message for e in errors] + [w.message for w in warnings]
        return QualityEvaluationResult(
            status="failed",
            is_valid=False,
            width=width,
            height=height,
            detected_format=detected_format,
            normalized_rgb=rgb,
            metrics=metrics,
            warnings=warnings,
            errors=errors,
            messages=messages,
        )

    if warnings:
        messages = [w.message for w in warnings]
        return QualityEvaluationResult(
            status="warning",
            is_valid=True,
            width=width,
            height=height,
            detected_format=detected_format,
            normalized_rgb=rgb,
            metrics=metrics,
            warnings=warnings,
            errors=[],
            messages=messages,
        )

    return QualityEvaluationResult(
        status="passed",
        is_valid=True,
        width=width,
        height=height,
        detected_format=detected_format,
        normalized_rgb=rgb,
        metrics=metrics,
        warnings=[],
        errors=[],
        messages=[MSG_SUCCESS],
    )
