from pathlib import Path
from typing import Any
import zlib
import cv2
import numpy as np
from PIL import Image

OPENING_TYPES = {"window", "door", "opening", "glazing"}


def _parse_hex_color(hex_str: str | None) -> tuple[int, int, int]:
    """Return BGR tuple for OpenCV."""
    if not hex_str:
        return (215, 220, 225)
    cleaned = hex_str.lstrip("#")
    if len(cleaned) != 6:
        return (215, 220, 225)
    r = int(cleaned[0:2], 16)
    g = int(cleaned[2:4], 16)
    b = int(cleaned[4:6], 16)
    return (b, g, r)


def _resolve_material_texture(material: Any) -> Path | None:
    texture_path = getattr(material, "texture_path", None)
    if texture_path:
        path = Path(texture_path)
        if path.is_file():
            return path

    preview_image = getattr(material, "preview_image", None)
    if preview_image and "://" not in preview_image:
        frontend_src = Path(__file__).resolve().parents[3] / "frontend" / "src"
        asset_path = (frontend_src / preview_image.lstrip("/\\")).resolve()
        if asset_path.is_relative_to(frontend_src.resolve()) and asset_path.is_file():
            return asset_path
    return None


def _load_material_patch(material: Any, target_h: int, target_w: int) -> np.ndarray:
    """Load texture image if available and tile/resize; otherwise build a subtle textured swatch."""
    tex_path = _resolve_material_texture(material)
    if tex_path:
        img = cv2.imread(str(tex_path), cv2.IMREAD_COLOR)
        if img is not None and img.size > 0:
            th = max(64, min(img.shape[0], 256))
            tw = max(64, min(img.shape[1], 256))
            tile = cv2.resize(img, (tw, th), interpolation=cv2.INTER_AREA)
            reps_y = (target_h // th) + 2
            reps_x = (target_w // tw) + 2
            tiled = np.tile(tile, (reps_y, reps_x, 1))
            return tiled[:target_h, :target_w]

    bgr = _parse_hex_color(getattr(material, "color_hex", None))
    patch = np.full((target_h, target_w, 3), bgr, dtype=np.uint8)
    # Subtle deterministic grain so flat overlays read as exterior finish
    material_id = str(getattr(material, "id", "") or "")
    seed = zlib.crc32(material_id.encode("utf-8"))
    rng = np.random.default_rng(seed=seed)
    noise = rng.normal(0, 4.0, size=(target_h, target_w, 1)).astype(np.float32)
    return np.clip(patch.astype(np.float32) + noise, 0, 255).astype(np.uint8)


def _load_binary_mask(mask_path: str | None, height: int, width: int) -> np.ndarray:
    if not mask_path or not Path(mask_path).exists():
        return np.zeros((height, width), dtype=np.uint8)
    mask = cv2.imread(str(mask_path), cv2.IMREAD_GRAYSCALE)
    if mask is None:
        return np.zeros((height, width), dtype=np.uint8)
    if mask.shape != (height, width):
        mask = cv2.resize(mask, (width, height), interpolation=cv2.INTER_NEAREST)
    return np.where(mask >= 128, 255, 0).astype(np.uint8)


def render_mask_overlay(
    original_image_path: str,
    output_image_path: str,
    region_assignments: list[dict[str, Any]],
    blend_strength: float = 0.65,
) -> tuple[Path, list[str]]:
    """
    region_assignments items:
      {
        "region_id": int,
        "region_name": str,
        "region_type": str,
        "mask_path": str | None,
        "material": Material | None,
      }
    """
    src_path = Path(original_image_path)
    if not src_path.exists():
        raise FileNotFoundError(f"Original image not found: {original_image_path}")

    original = cv2.imread(str(src_path), cv2.IMREAD_COLOR)
    if original is None:
        raise ValueError(f"Unable to decode original image: {original_image_path}")

    h, w, _ = original.shape
    canvas = original.copy().astype(np.float32)
    warnings: list[str] = []

    # Build combined opening exclusion mask so windows/doors are never painted over
    opening_mask = np.zeros((h, w), dtype=np.uint8)
    for item in region_assignments:
        r_type = (item.get("region_type") or "").lower()
        if r_type in OPENING_TYPES:
            m = _load_binary_mask(item.get("mask_path"), h, w)
            opening_mask = cv2.bitwise_or(opening_mask, m)

    for item in region_assignments:
        r_type = (item.get("region_type") or "").lower()
        material = item.get("material")
        if material is None:
            continue

        mask = _load_binary_mask(item.get("mask_path"), h, w)
        if r_type in OPENING_TYPES:
            warnings.append(f"Excluded opening region '{item.get('region_name')}' from overlay.")
            continue

        active_mask = cv2.bitwise_and(mask, cv2.bitwise_not(opening_mask))
        if not np.any(active_mask > 0):
            continue

        patch = _load_material_patch(material, h, w).astype(np.float32)

        # Luminance-preserving blend in LAB space so shading & depth remain intact
        orig_lab = cv2.cvtColor(canvas.astype(np.uint8), cv2.COLOR_BGR2LAB).astype(np.float32)
        patch_lab = cv2.cvtColor(patch.astype(np.uint8), cv2.COLOR_BGR2LAB).astype(np.float32)

        blended_lab = orig_lab.copy()
        blended_lab[:, :, 0] = orig_lab[:, :, 0] * 0.85 + patch_lab[:, :, 0] * 0.15
        blended_lab[:, :, 1] = patch_lab[:, :, 1]
        blended_lab[:, :, 2] = patch_lab[:, :, 2]
        blended_bgr = cv2.cvtColor(np.clip(blended_lab, 0, 255).astype(np.uint8), cv2.COLOR_LAB2BGR).astype(np.float32)

        alpha = ((active_mask.astype(np.float32) / 255.0) * blend_strength)[:, :, None]
        canvas = canvas * (1.0 - alpha) + blended_bgr * alpha

    out_path = Path(output_image_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    # Write via PIL to guarantee clean PNG output
    rgb = cv2.cvtColor(np.clip(canvas, 0, 255).astype(np.uint8), cv2.COLOR_BGR2RGB)
    Image.fromarray(rgb).save(out_path, format="PNG")
    return out_path, warnings
