from __future__ import annotations

import hashlib
import os
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable

import cv2
import numpy as np
from PIL import Image, UnidentifiedImageError

from app.core.config import settings
from app.schemas.region import PolygonPoint


class MaskValidationError(ValueError):
    """Raised when a binary mask is empty, malformed, or outside project scope."""


@dataclass(frozen=True)
class StoredMaskInfo:
    region_id: str
    relative_path: str
    mask_url: str
    width: int
    height: int
    sha256: str
    foreground_pixels: int
    rebuilt: bool = False


def _safe_project_masks_dir(project_id: str) -> Path:
    base = settings.uploads_dir.resolve()
    target = (base / project_id / "masks").resolve()
    if base not in target.parents:
        raise MaskValidationError("Invalid project identifier for mask storage.")
    return target


def _safe_mask_file(project_id: str, region_id: str) -> Path:
    masks_dir = _safe_project_masks_dir(project_id)
    candidate = (masks_dir / f"{region_id}.png").resolve()
    if masks_dir not in candidate.parents:
        raise MaskValidationError("Invalid region identifier for mask storage.")
    return candidate


def _compute_sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _atomic_write_png(target: Path, mask: np.ndarray) -> str:
    target.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(
        prefix=f".{target.stem}_",
        suffix=".png",
        dir=target.parent,
    )
    os.close(fd)
    tmp_path = Path(tmp_name)

    try:
        ok = cv2.imwrite(str(tmp_path), mask)
        if not ok or not tmp_path.exists():
            raise RuntimeError("Failed to encode binary region mask as PNG.")
        os.replace(tmp_path, target)
    except Exception:
        tmp_path.unlink(missing_ok=True)
        raise

    return _compute_sha256(target)


def rasterize_polygon_mask(
    polygon: list[PolygonPoint],
    image_width: int,
    image_height: int,
) -> np.ndarray:
    width = max(int(image_width), 1)
    height = max(int(image_height), 1)

    mask = np.zeros((height, width), dtype=np.uint8)
    pts = np.array(
        [
            [
                int(round(max(0.0, min(1.0, pt.x)) * (width - 1))),
                int(round(max(0.0, min(1.0, pt.y)) * (height - 1))),
            ]
            for pt in polygon
        ],
        dtype=np.int32,
    )
    if len(pts) >= 3:
        cv2.fillPoly(mask, [pts], color=255)

    binary = np.where(mask > 0, 255, 0).astype(np.uint8)
    if int(np.count_nonzero(binary)) == 0:
        raise MaskValidationError(
            "Generated binary mask is empty; polygon covers no foreground pixels."
        )
    return binary


def validate_binary_mask_array(
    mask: np.ndarray,
    expected_width: int,
    expected_height: int,
) -> np.ndarray:
    if mask.ndim != 2:
        raise MaskValidationError("Binary mask must be a single-channel 2D array.")
    h, w = mask.shape
    if w != expected_width or h != expected_height:
        raise MaskValidationError(
            f"Mask dimensions ({w}x{h}) do not match image ({expected_width}x{expected_height})."
        )
    unique_vals = set(np.unique(mask).tolist())
    if not unique_vals.issubset({0, 255}):
        raise MaskValidationError("Binary mask must contain only 0 and 255 values.")
    if int(np.count_nonzero(mask)) == 0:
        raise MaskValidationError("Binary mask must contain at least one foreground pixel.")
    return mask.astype(np.uint8)


def save_region_mask(
    project_id: str,
    region_id: str,
    polygon: list[PolygonPoint],
    image_width: int,
    image_height: int,
    override_mask: np.ndarray | None = None,
) -> StoredMaskInfo:
    if override_mask is not None:
        binary = validate_binary_mask_array(override_mask, image_width, image_height)
    else:
        binary = rasterize_polygon_mask(polygon, image_width, image_height)

    target = _safe_mask_file(project_id, region_id)
    digest = _atomic_write_png(target, binary)

    # Clean up legacy filename format if present
    legacy = target.parent / f"mask_{region_id}.png"
    legacy.unlink(missing_ok=True)

    relative_path = f"{project_id}/masks/{region_id}.png"
    return StoredMaskInfo(
        region_id=region_id,
        relative_path=relative_path,
        mask_url=f"/api/projects/{project_id}/regions/{region_id}/mask",
        width=int(image_width),
        height=int(image_height),
        sha256=digest,
        foreground_pixels=int(np.count_nonzero(binary)),
        rebuilt=False,
    )


def load_region_mask(
    project_id: str,
    region_id: str,
    expected_width: int,
    expected_height: int,
    fallback_polygon: list[PolygonPoint] | None = None,
    expected_sha256: str | None = None,
) -> tuple[np.ndarray, StoredMaskInfo]:
    target = _safe_mask_file(project_id, region_id)
    rebuilt = False

    def _try_read() -> np.ndarray | None:
        if not target.exists():
            return None
        try:
            with Image.open(target) as img:
                if img.mode != "L":
                    return None
                arr = np.asarray(img, dtype=np.uint8)
            return validate_binary_mask_array(arr, expected_width, expected_height)
        except (UnidentifiedImageError, OSError, MaskValidationError):
            return None

    binary = _try_read()
    if binary is None:
        if not fallback_polygon:
            raise FileNotFoundError(
                f"Binary mask for region '{region_id}' is missing or corrupted."
            )
        info = save_region_mask(
            project_id=project_id,
            region_id=region_id,
            polygon=fallback_polygon,
            image_width=expected_width,
            image_height=expected_height,
        )
        binary = _try_read()
        if binary is None:
            raise RuntimeError("Failed to rebuild binary region mask.")
        rebuilt = True
        return binary, StoredMaskInfo(
            region_id=info.region_id,
            relative_path=info.relative_path,
            mask_url=info.mask_url,
            width=info.width,
            height=info.height,
            sha256=info.sha256,
            foreground_pixels=info.foreground_pixels,
            rebuilt=rebuilt,
        )

    digest = _compute_sha256(target)
    if expected_sha256 and digest != expected_sha256 and fallback_polygon:
        return load_region_mask(
            project_id=project_id,
            region_id=region_id,
            expected_width=expected_width,
            expected_height=expected_height,
            fallback_polygon=None,
            expected_sha256=None,
        )

    relative_path = f"{project_id}/masks/{region_id}.png"
    return binary, StoredMaskInfo(
        region_id=region_id,
        relative_path=relative_path,
        mask_url=f"/api/projects/{project_id}/regions/{region_id}/mask",
        width=int(expected_width),
        height=int(expected_height),
        sha256=digest,
        foreground_pixels=int(np.count_nonzero(binary)),
        rebuilt=False,
    )


def build_effective_wall_mask(
    region_masks: Iterable[tuple[np.ndarray, bool]],
) -> np.ndarray | None:
    """
    Combines included region masks (is_exclusion=False) and subtracts
    excluded opening/window masks (is_exclusion=True) for Approach A/B & area calc.
    """
    included: np.ndarray | None = None
    excluded: np.ndarray | None = None

    for mask, is_exclusion in region_masks:
        bin_mask = np.where(mask > 0, 255, 0).astype(np.uint8)
        if is_exclusion:
            excluded = bin_mask if excluded is None else np.maximum(excluded, bin_mask)
        else:
            included = bin_mask if included is None else np.maximum(included, bin_mask)

    if included is None:
        return None
    if excluded is None:
        return included
    return np.where(excluded > 0, 0, included).astype(np.uint8)


def delete_region_mask(
    project_id: str | None,
    region_id: str,
    relative_path: str | None = None,
) -> None:
    base = settings.uploads_dir.resolve()
    paths_to_check: list[Path] = []

    if project_id:
        paths_to_check.append(_safe_mask_file(project_id, region_id))
        paths_to_check.append(
            _safe_project_masks_dir(project_id) / f"mask_{region_id}.png"
        )

    if relative_path:
        rel = (base / relative_path).resolve()
        if base in rel.parents:
            paths_to_check.append(rel)

    for path in paths_to_check:
        path.unlink(missing_ok=True)