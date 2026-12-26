from io import BytesIO
from fastapi.testclient import TestClient
from PIL import Image
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.core.config import settings
from app.db.session import Base, get_db
from app.main import app


def _make_facade_jpeg() -> bytes:
    img = Image.new("RGB", (800, 600), (140, 150, 160))
    for x in range(160, 640):
        for y in range(140, 480):
            img.putpixel((x, y), (220, 215, 205))
    buf = BytesIO()
    img.save(buf, format="JPEG")
    return buf.getvalue()


def test_segment_assist_to_labeled_region_and_fallback(tmp_path, monkeypatch):
    uploads_dir = tmp_path / "uploads"
    uploads_dir.mkdir()
    monkeypatch.setattr(settings, "uploads_dir", uploads_dir)
    monkeypatch.setattr(settings, "ai_assist_enabled", True)
    monkeypatch.setattr(settings, "ai_adapter_backend", "heuristic_fallback")

    engine = create_engine(
        f"sqlite:///{tmp_path / 'assist.db'}",
        connect_args={"check_same_thread": False},
    )
    SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    Base.metadata.create_all(bind=engine)

    app.dependency_overrides[get_db] = lambda: next(iter([SessionLocal()]))
    client = TestClient(app)

    try:
        project_id = client.post(
            "/api/projects/upload",
            data={"project_name": "Assist House"},
            files={"file": ("facade.jpg", _make_facade_jpeg(), "image/jpeg")},
        ).json()["project_id"]

        assist_res = client.post(
            f"/api/projects/{project_id}/regions/segment-assist",
            json={
                "points": [{"x": 0.5, "y": 0.5, "label": 1}],
                "box": {"x_min": 0.2, "y_min": 0.2, "x_max": 0.8, "y_max": 0.8},
                "max_candidates": 1,
            },
        )
        assert assist_res.status_code == 200
        assist_body = assist_res.json()
        assert assist_body["available"] is True
        assert len(assist_body["candidates"]) >= 1

        cand = assist_body["candidates"][0]
        assert cand["source"] == "ai_assisted"
        assert cand["requires_manual_label"] is True

        # User assigns architectural label and persists with manual correction
        saved = client.post(
            f"/api/projects/{project_id}/regions",
            json={
                "label": "R1",
                "region_type": "Main Wall",
                "source": "ai_assisted",
                "confidence": cand["confidence"],
                "polygon_coordinates": cand["polygon_coordinates"],
                "confirmed": True,
            },
        )
        assert saved.status_code == 201
        assert saved.json()["source"] == "ai_assisted"
        assert saved.json()["confirmed"] is True

        # Graceful degradation when AI assist is disabled
        monkeypatch.setattr(settings, "ai_assist_enabled", False)
        disabled_res = client.post(
            f"/api/projects/{project_id}/regions/segment-assist",
            json={"points": [{"x": 0.5, "y": 0.5, "label": 1}]},
        )
        assert disabled_res.status_code == 200
        assert disabled_res.json()["available"] is False
        assert disabled_res.json()["status"] == "disabled"
    finally:
        app.dependency_overrides.clear()