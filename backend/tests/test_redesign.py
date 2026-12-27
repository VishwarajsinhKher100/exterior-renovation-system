from pathlib import Path
import cv2
import numpy as np
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.db.session import Base, get_db
from app.main import app
from app.core.config import settings
from app.models.assignment import DesignVersion, MaterialAssignment
from app.models.material import Material
from app.models.project import Project
from app.models.region import BuildingRegion
from app.services.ai_inpainting_adapter import AIProviderError, BaseInpaintingAdapter, InpaintingResult
from app.services.overlay_renderer import _resolve_material_texture
from app.services.redesign_service import RedesignService


class FailingAIAdapter(BaseInpaintingAdapter):
    def generate(self, original_image_path, combined_mask_path, output_image_path, prompt, strength=0.55):
        raise AIProviderError("Simulated timeout")


def test_seeded_material_preview_image_resolves_for_redesign():
    material = Material(
        name="Exterior Paint",
        category="Paint",
        unit="Litre",
        coverage_per_unit=100.0,
        material_rate=350.0,
        labour_rate=18.0,
        preview_image="/assets/sample_data/materials/exterior-paint.jpg",
    )

    texture_path = _resolve_material_texture(material)

    assert texture_path is not None
    assert texture_path.is_file()
    assert texture_path.name == "exterior-paint.jpg"


def test_mask_overlay_respects_exclusions_and_fallback(tmp_path, monkeypatch):
    orig_path = tmp_path / "house.png"
    wall_mask_path = tmp_path / "wall_mask.png"
    win_mask_path = tmp_path / "win_mask.png"

    orig = np.full((100, 100, 3), (200, 200, 200), dtype=np.uint8)
    cv2.imwrite(str(orig_path), orig)
    upload_root = tmp_path / "uploads"
    upload_root.mkdir()
    uploaded_original_path = upload_root / "house.png"
    uploaded_original_path.write_bytes(orig_path.read_bytes())
    monkeypatch.setattr(settings, "uploads_dir", upload_root)

    wall_mask = np.zeros((100, 100), dtype=np.uint8)
    wall_mask[10:50, 10:50] = 255
    cv2.imwrite(str(wall_mask_path), wall_mask)

    win_mask = np.zeros((100, 100), dtype=np.uint8)
    win_mask[20:40, 20:40] = 255
    cv2.imwrite(str(win_mask_path), win_mask)

    material_texture_path = tmp_path / "terracotta.png"
    material_texture = np.zeros((20, 20, 3), dtype=np.uint8)
    material_texture[:, :] = (0, 255, 0)
    cv2.imwrite(str(material_texture_path), material_texture)

    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    SessionLocal = sessionmaker(bind=engine)
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()

    p1 = Project(name="Project 1", relative_path="house.png")
    p2 = Project(name="Project 2", relative_path="house.png")
    db.add_all([p1, p2])
    db.flush()

    v1 = DesignVersion(project_id=p1.id, version_number=1, label="Design 1", is_active=True)
    db.add(v1)
    db.flush()

    mat = Material(
        name="Terracotta",
        category="Paint",
        unit="sqft",
        coverage_per_unit=50.0,
        material_rate=90.0,
        labour_rate=0.0,
    )
    mat.texture_path = str(material_texture_path)
    db.add(mat)
    db.flush()

    r_wall = BuildingRegion(
        project_id=p1.id,
        label="R1",
        region_type="Main Wall",
        polygon_coordinates=[],
        mask_relative_path=str(wall_mask_path),
        mask_url="/mask/R1",
    )
    r_win = BuildingRegion(
        project_id=p1.id,
        label="R2",
        region_type="Window",
        is_opening=True,
        polygon_coordinates=[],
        mask_relative_path=str(win_mask_path),
        mask_url="/mask/R2",
    )
    db.add_all([r_wall, r_win])
    db.flush()

    db.add(MaterialAssignment(
        project_id=p1.id,
        design_version_id=v1.id,
        region_id=r_wall.id,
        material_id=mat.id,
        saved_material_rate=90.0,
        saved_coverage=50.0,
    ))
    db.commit()

    # Original and masks must remain untouched
    orig_before = cv2.imread(str(orig_path))

    from app.schemas.redesign import RedesignRequest
    from app.services import redesign_service as rs_mod

    rs_mod.GENERATED_ROOT = tmp_path / "generated"
    svc = RedesignService(db, ai_adapter=FailingAIAdapter())
    preview, _, _ = svc.generate_redesign(p1.id, RedesignRequest(mode="auto", blend_strength=0.8))

    assert preview.fallback_used is True
    assert preview.mode == "overlay"
    assert Path(preview.output_path).exists()

    out = cv2.imread(preview.output_path)
    # Outside region unchanged
    assert np.array_equal(out[0:5, 0:5], orig_before[0:5, 0:5])
    # Excluded window unchanged
    assert np.array_equal(out[25:35, 25:35], orig_before[25:35, 25:35])
    # Wall region modified
    assert not np.array_equal(out[12:18, 12:18], orig_before[12:18, 12:18])
    assert int(out[12, 12, 1]) - int(out[12, 12, 2]) > 25

    # Project 2 has no previews
    first_output_url = preview.output_url
    client = TestClient(app)
    app.dependency_overrides[get_db] = lambda: db
    res_generate = client.post(
        f"/api/projects/{p1.id}/redesign",
        json={"design_version": 1, "mode": "overlay"},
    )
    assert res_generate.status_code == 200
    assert res_generate.json()["output_url"].startswith("/generated/")
    assert res_generate.json()["output_url"] != first_output_url

    res_p1 = client.get(f"/api/projects/{p1.id}/redesign")
    assert res_p1.status_code == 200
    assert res_p1.json()["output_url"] == res_generate.json()["output_url"]
    res_original = client.get(res_p1.json()["original_url"])
    assert res_original.status_code == 200
    assert res_original.content

    res_p2 = client.get(f"/api/projects/{p2.id}/redesign")
    assert res_p2.status_code == 404
    app.dependency_overrides.clear()
