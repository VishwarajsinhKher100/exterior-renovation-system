from io import BytesIO
import numpy as np
from PIL import Image

from app.core.config import settings
from app.services.image_quality import (
    MSG_LOW_RESOLUTION,
    MSG_NO_STRUCTURE,
    MSG_OVEREXPOSED,
    MSG_SUCCESS,
    MSG_TOO_DARK,
    MSG_UNREADABLE,
    evaluate_image_quality,
)


def _encode(arr: np.ndarray, fmt: str = "JPEG") -> bytes:
    buf = BytesIO()
    Image.fromarray(arr, mode="RGB").save(buf, format=fmt)
    return buf.getvalue()


def test_readable_exterior_like_image_passes(monkeypatch):
    monkeypatch.setattr(settings, "structure_edge_density_min", 0.005)
    rng = np.random.default_rng(7)
    img = rng.integers(80, 175, size=(600, 800, 3), dtype=np.uint8)
    # Add a clear facade-like rectangle
    img[150:480, 180:620] = [130, 135, 140]

    result = evaluate_image_quality(_encode(img, "JPEG"))
    assert result.is_valid is True
    assert result.status == "passed"
    assert result.messages == [MSG_SUCCESS]


def test_empty_and_corrupted_buffers_fail():
    for payload in (b"", None, b"corrupted-bytes-not-an-image"):
        res = evaluate_image_quality(payload)
        assert res.is_valid is False
        assert res.status == "failed"
        assert MSG_UNREADABLE in res.messages


def test_low_resolution_rejected():
    img = np.full((120, 160, 3), 130, dtype=np.uint8)
    res = evaluate_image_quality(_encode(img, "PNG"))
    assert res.is_valid is False
    assert res.status == "failed"
    assert MSG_LOW_RESOLUTION in res.messages


def test_dark_and_overexposed_images_warn():
    dark = np.full((600, 800, 3), 10, dtype=np.uint8)
    dark_res = evaluate_image_quality(_encode(dark, "JPEG"))
    assert dark_res.is_valid is True
    assert dark_res.status == "warning"
    assert MSG_TOO_DARK in dark_res.messages

    bright = np.full((600, 800, 3), 248, dtype=np.uint8)
    bright_res = evaluate_image_quality(_encode(bright, "JPEG"))
    assert bright_res.is_valid is True
    assert bright_res.status == "warning"
    assert MSG_OVEREXPOSED in bright_res.messages


def test_blurry_and_structureless_warnings():
    flat = np.full((600, 800, 3), 140, dtype=np.uint8)
    res = evaluate_image_quality(_encode(flat, "JPEG"))
    assert res.is_valid is True
    assert res.status == "warning"
    assert MSG_UNREADABLE in res.messages
    assert MSG_NO_STRUCTURE in res.messages
