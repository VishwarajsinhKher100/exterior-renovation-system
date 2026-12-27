from decimal import Decimal
from pathlib import Path
from PIL import Image
import pytest

from app.services.report_service import (
    CostRow,
    MaterialAssignmentRow,
    QuantityRow,
    ReportPayload,
    format_inr,
    generate_project_report_pdf,
)


def _count_pdf_pages(pdf_bytes: bytes) -> int:
    # Works for standard ReportLab output; for compressed streams, use pypdf/pdfplumber if installed.
    return pdf_bytes.count(b"/Type /Page") - pdf_bytes.count(b"/Type /Pages")


def test_pdf_header_five_pages_and_missing_assets(tmp_path: Path):
    orig = tmp_path / "orig.png"
    Image.new("RGB", (800, 600), color=(180, 200, 220)).save(orig)

    payload = ReportPayload(
        project_id=101,
        project_name="Villa Sunrise",
        design_version="v2",
        original_image_path=orig,
        redesigned_image_path=tmp_path / "missing_redesign.png",
        assignments=[MaterialAssignmentRow("Front Wall", "Paint", "Apex WeatherCoat", Decimal("320.00"), "L")],
        areas={"wall_area": Decimal("1200.00"), "railing_length": Decimal("45.00")},
        quantities=[
            QuantityRow("Apex WeatherCoat", "Paint", Decimal("100"), Decimal("10"), Decimal("10"), Decimal("110"), "L", "120 sq.ft/L", 2)
        ],
        costs=[CostRow("Paint", Decimal("35200.00"), Decimal("14000.00"), Decimal("49200.00"))],
        grand_total=Decimal("49200.00"),
    )

    out_pdf = tmp_path / "reports" / "101" / "Villa_Sunrise_renovation_report.pdf"
    generate_project_report_pdf(payload, out_pdf)

    raw = out_pdf.read_bytes()
    assert raw.startswith(b"%PDF")
    assert _count_pdf_pages(raw) == 5
    assert format_inr(Decimal("49200.00")) == "₹49,200.00"


def test_project_file_isolation(tmp_path: Path):
    p1 = tmp_path / "reports" / "1" / "p1_renovation_report.pdf"
    p2 = tmp_path / "reports" / "2" / "p2_renovation_report.pdf"
    generate_project_report_pdf(ReportPayload(project_id=1, project_name="P1"), p1)
    generate_project_report_pdf(ReportPayload(project_id=2, project_name="P2"), p2)
    assert p1.parent != p2.parent
    assert p1.exists() and p2.exists()


def test_endpoint_404_missing_project(client):
    resp = client.get("/api/projects/999999/report")
    assert resp.status_code == 404


def test_endpoint_returns_nonempty_pdf(client, tmp_path, monkeypatch):
    from app.core.config import settings

    monkeypatch.setattr(settings, "reports_dir", tmp_path / "reports")
    created = client.post("/api/projects", json={"name": "Report Test House"})
    assert created.status_code == 201
    project_id = created.json()["project_id"]

    response = client.get(f"/api/projects/{project_id}/report")

    assert response.status_code == 200
    assert response.headers["content-type"] == "application/pdf"
    assert response.content.startswith(b"%PDF-")
    assert len(response.content) > 2500
    assert response.content.count(b"/Type /Page") - response.content.count(b"/Type /Pages") == 5
