from io import BytesIO
import numpy as np
from fastapi.testclient import TestClient
from PIL import Image
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.core.config import settings
from app.db.session import Base, get_db
from app.main import app
from app.services.mask_service import build_effective_wall_mask, load_region_mask


def _jpg_bytes(w: int = 800, h: int = 600) -> bytes:
    buf = BytesIO()
    Image.new("RGB", (w, h), (130, 140, 150)).save(buf, format="JPEG")
    return buf.getvalue()


def test_mask_storage_healing_exclusion_and_isolation(tmp_path, monkeypatch):
    uploads_dir = tmp_path / "uploads"
    uploads_dir.mkdir()
    monkeypatch.setattr(settings, "uploads_dir", uploads_dir)

    engine = create_engine(
        f"sqlite:///{tmp_path / 'masks.db'}",
        connect_args={"check_same_thread": False},
    )
    SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    Base.metadata.create_all(bind=engine)
    app.dependency_overrides[get_db] = lambda: next(iter([SessionLocal()]))
    client = TestClient(app)

    try:
        p1 = client.post(
            "/api/projects/upload",
            data={"project_name": "P1"},
            files={"file": ("p1.jpg", _jpg_bytes(800, 600), "image/jpeg")},
        ).json()["project_id"]
        p2 = client.post(
            "/api/projects/upload",
            data={"project_name": "P2"},
            files={"file": ("p2.jpg", _jpg_bytes(800, 600), "image/jpeg")},
        ).json()["project_id"]

        wall = client.post(
            f"/api/projects/{p1}/regions",
            json={
                "label": "R1",
                "region_type": "Main Wall",
                "polygon_coordinates": [
                    {"x": 0.1, "y": 0.1},
                    {"x": 0.9, "y": 0.1},
                    {"x": 0.9, "y": 0.9},
                    {"x": 0.1, "y": 0.9},
                ],
            },
        ).json()
        win = client.post(
            f"/api/projects/{p1}/regions",
            json={
                "label": "R2",
                "region_type": "Window",
                "polygon_coordinates": [
                    {"x": 0.3, "y": 0.3},
                    {"x": 0.5, "y": 0.3},
                    {"x": 0.5, "y": 0.5},
                    {"x": 0.3, "y": 0.5},
                ],
            },
        ).json()

        wall_mask_path = uploads_dir / p1 / "masks" / f"{wall['region_id']}.png"
        assert wall_mask_path.exists()
        wall_arr = np.asarray(Image.open(wall_mask_path))
        assert wall_arr.shape == (600, 800)
        assert set(np.unique(wall_arr).tolist()).issubset({0, 255})

        # Corrupt mask and verify GET heals it from saved polygon
        wall_mask_path.write_bytes(b"corrupt-png")
        healed_res = client.get(f"/api/projects/{p1}/regions")
        assert healed_res.status_code == 200
        assert set(np.unique(np.asarray(Image.open(wall_mask_path))).tolist()).issubset({0, 255})

        # Window exclusion removes window pixels from effective wall mask
        win_mask, _ = load_region_mask(p1, win["region_id"], 800, 600)
        wall_mask, _ = load_region_mask(p1, wall["region_id"], 800, 600)
        effective = build_effective_wall_mask([(wall_mask, False), (win_mask, True)])
        assert effective is not None
        assert int(np.count_nonzero(effective)) < int(np.count_nonzero(wall_mask))

        # Project isolation: P2 cannot fetch P1's mask
        cross = client.get(f"/api/projects/{p2}/regions/{wall['region_id']}/mask")
        assert cross.status_code == 404

        # Delete removes orphan mask file
        client.delete(f"/api/projects/{p1}/regions/{win['region_id']}")
        assert not (uploads_dir / p1 / "masks" / f"{win['region_id']}.png").exists()
    finally:
        app.dependency_overrides.clear()