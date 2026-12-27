from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path
from typing import Any

from PIL import Image as PilImage, ImageOps
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_LEFT, TA_RIGHT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import (
    BaseDocTemplate,
    Frame,
    Image as RLImage,
    NextPageTemplate,
    PageBreak,
    PageTemplate,
    Paragraph,
    Spacer,
    Table,
    TableStyle,
)

PAGE_WIDTH, PAGE_HEIGHT = A4
MARGIN_X = 16 * mm
MARGIN_TOP = 20 * mm
MARGIN_BOTTOM = 18 * mm
CONTENT_WIDTH = PAGE_WIDTH - (2 * MARGIN_X)

NAVY = colors.HexColor("#0F172A")
SLATE = colors.HexColor("#475569")
BORDER = colors.HexColor("#CBD5E1")
SURFACE = colors.HexColor("#F8FAFC")
ACCENT = colors.HexColor("#0F766E")
WARN_BG = colors.HexColor("#FFFBEB")
WARN_BORDER = colors.HexColor("#D97706")


@dataclass
class MaterialAssignmentRow:
    region_label: str
    category: str
    material_name: str
    rate_snapshot: Decimal | None = None
    unit: str = ""


@dataclass
class QuantityRow:
    item_name: str
    category: str
    base_qty: Decimal
    wastage_pct: Decimal
    wastage_qty: Decimal
    final_qty: Decimal
    unit: str
    coverage_note: str = ""
    coats: int | None = None


@dataclass
class CostRow:
    category: str
    material_cost: Decimal
    labour_cost: Decimal
    total_cost: Decimal


@dataclass
class ReportPayload:
    project_id: int | str
    project_name: str
    app_name: str = "Exterior Renovation & Cost Estimator"
    generated_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    design_version: str = "v1 (Active)"
    original_image_path: Path | None = None
    redesigned_image_path: Path | None = None
    assignments: list[MaterialAssignmentRow] = field(default_factory=list)
    areas: dict[str, Decimal] = field(default_factory=dict)
    quantities: list[QuantityRow] = field(default_factory=list)
    quantity_assumptions: list[str] = field(default_factory=list)
    costs: list[CostRow] = field(default_factory=list)
    grand_total: Decimal = Decimal("0.00")
    labour_method: str = "Method A (Area-based standard schedule)"
    rate_disclaimer: str = "Configurable sample INR rates unless verified with local vendors."


def _d(val: Any, default: str = "0.00") -> Decimal:
    if val is None:
        return Decimal(default)
    return Decimal(str(val))


def format_inr(amount: Decimal | float | int) -> str:
    q = _d(amount).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    sign = "-" if q < 0 else ""
    q = abs(q)
    whole, frac = f"{q:.2f}".split(".")
    if len(whole) > 3:
        last3 = whole[-3:]
        rest = whole[:-3]
        parts = []
        while len(rest) > 2:
            parts.append(rest[-2:])
            rest = rest[:-2]
        if rest:
            parts.append(rest)
        parts.reverse()
        whole_fmt = ",".join(parts) + "," + last3
    else:
        whole_fmt = whole
    return f"{sign}₹{whole_fmt}.{frac}"


def _build_styles() -> dict[str, ParagraphStyle]:
    base = getSampleStyleSheet()
    return {
        "title": ParagraphStyle(
            "Title",
            parent=base["Heading1"],
            fontName="Helvetica-Bold",
            fontSize=20,
            leading=24,
            textColor=NAVY,
            spaceAfter=4,
        ),
        "h2": ParagraphStyle(
            "H2",
            parent=base["Heading2"],
            fontName="Helvetica-Bold",
            fontSize=13,
            leading=17,
            textColor=NAVY,
            spaceBefore=6,
            spaceAfter=6,
        ),
        "body": ParagraphStyle(
            "Body",
            parent=base["Normal"],
            fontName="Helvetica",
            fontSize=9.5,
            leading=13.5,
            textColor=NAVY,
        ),
        "muted": ParagraphStyle(
            "Muted",
            parent=base["Normal"],
            fontName="Helvetica",
            fontSize=8.5,
            leading=12,
            textColor=SLATE,
        ),
        "caption": ParagraphStyle(
            "Caption",
            parent=base["Normal"],
            fontName="Helvetica-Bold",
            fontSize=8.5,
            leading=11,
            textColor=NAVY,
            alignment=TA_CENTER,
        ),
        "warn": ParagraphStyle(
            "Warn",
            parent=base["Normal"],
            fontName="Helvetica",
            fontSize=9,
            leading=13,
            textColor=colors.HexColor("#78350F"),
        ),
    }


def _proportional_image(
    image_path: Path | None,
    max_width: float,
    max_height: float,
    placeholder_text: str,
    styles: dict[str, ParagraphStyle],
) -> Any:
    if not image_path or not image_path.exists() or not image_path.is_file():
        box = Table([[Paragraph(placeholder_text, styles["muted"])]], colWidths=[max_width], rowHeights=[max_height])
        box.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, -1), SURFACE),
                    ("BOX", (0, 0), (-1, -1), 0.75, BORDER),
                    ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                    ("ALIGN", (0, 0), (-1, -1), "CENTER"),
                ]
            )
        )
        return box

    try:
        with PilImage.open(image_path) as im:
            im = ImageOps.exif_transpose(im)
            w_px, h_px = im.size
        if w_px <= 0 or h_px <= 0:
            raise ValueError("Invalid image dimensions")
        scale = min(max_width / float(w_px), max_height / float(h_px))
        rl_img = RLImage(str(image_path), width=w_px * scale, height=h_px * scale)
        rl_img.hAlign = "CENTER"
        return rl_img
    except Exception:
        return _proportional_image(None, max_width, max_height, f"{placeholder_text} (unreadable file)", styles)


def _standard_table_style(numeric_cols: set[int] | None = None) -> TableStyle:
    numeric_cols = numeric_cols or set()
    cmds: list[Any] = [
        ("BACKGROUND", (0, 0), (-1, 0), NAVY),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, 0), 8.5),
        ("FONTNAME", (0, 1), (-1, -1), "Helvetica"),
        ("FONTSIZE", (0, 1), (-1, -1), 8.5),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, SURFACE]),
        ("GRID", (0, 0), (-1, -1), 0.5, BORDER),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("TOPPADDING", (0, 0), (-1, -1), 5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
        ("LEFTPADDING", (0, 0), (-1, -1), 6),
        ("RIGHTPADDING", (0, 0), (-1, -1), 6),
    ]
    for col in numeric_cols:
        cmds.append(("ALIGN", (col, 0), (col, -1), "RIGHT"))
    return TableStyle(cmds)


def generate_project_report_pdf(payload: ReportPayload, output_path: Path) -> Path:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    styles = _build_styles()

    def draw_chrome(canvas: Any, doc: Any) -> None:
        canvas.saveState()
        # Header
        canvas.setStrokeColor(BORDER)
        canvas.setLineWidth(0.5)
        canvas.line(MARGIN_X, PAGE_HEIGHT - 14 * mm, PAGE_WIDTH - MARGIN_X, PAGE_HEIGHT - 14 * mm)
        canvas.setFont("Helvetica-Bold", 8.5)
        canvas.setFillColor(NAVY)
        canvas.drawString(MARGIN_X, PAGE_HEIGHT - 11.5 * mm, payload.app_name)
        canvas.setFont("Helvetica", 8.5)
        canvas.setFillColor(SLATE)
        canvas.drawRightString(PAGE_WIDTH - MARGIN_X, PAGE_HEIGHT - 11.5 * mm, f"Project: {payload.project_name}")

        # Footer
        canvas.line(MARGIN_X, 13 * mm, PAGE_WIDTH - MARGIN_X, 13 * mm)
        canvas.setFont("Helvetica", 8)
        canvas.setFillColor(SLATE)
        canvas.drawString(MARGIN_X, 9 * mm, "Advisory Renovation Report — Not a structural or legal quotation")
        canvas.drawRightString(PAGE_WIDTH - MARGIN_X, 9 * mm, f"Page {canvas.getPageNumber()} of 5")
        canvas.restoreState()

    frame = Frame(
        MARGIN_X,
        MARGIN_BOTTOM,
        CONTENT_WIDTH,
        PAGE_HEIGHT - MARGIN_TOP - MARGIN_BOTTOM,
        id="main",
        topPadding=0,
        bottomPadding=0,
        leftPadding=0,
        rightPadding=0,
    )
    doc = BaseDocTemplate(
        str(output_path),
        pagesize=A4,
        title=f"{payload.project_name} - Renovation Report",
        author=payload.app_name,
    )
    doc.addPageTemplates([PageTemplate(id="ReportPage", frames=[frame], onPage=draw_chrome)])

    story: list[Any] = []
    gen_str = payload.generated_at.astimezone(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")

    # ---------------- PAGE 1: PROJECT OVERVIEW ----------------
    story.append(Paragraph("Exterior Renovation Report", styles["title"]))
    story.append(Paragraph("Contractor-ready visual preview, quantity take-off, and cost summary", styles["muted"]))
    story.append(Spacer(1, 6 * mm))

    meta_table = Table(
        [
            ["Application", payload.app_name, "Report Generated", gen_str],
            ["Project Name", payload.project_name, "Project ID", str(payload.project_id)],
            ["Design Version", payload.design_version, "Currency", "INR (₹)"],
        ],
        colWidths=[32 * mm, 64 * mm, 34 * mm, CONTENT_WIDTH - 130 * mm],
    )
    meta_table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (0, -1), SURFACE),
                ("BACKGROUND", (2, 0), (2, -1), SURFACE),
                ("FONTNAME", (0, 0), (0, -1), "Helvetica-Bold"),
                ("FONTNAME", (2, 0), (2, -1), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, -1), 8.5),
                ("GRID", (0, 0), (-1, -1), 0.5, BORDER),
                ("PADDING", (0, 0), (-1, -1), 5),
            ]
        )
    )
    story.append(meta_table)
    story.append(Spacer(1, 6 * mm))
    story.append(Paragraph("Original Exterior Photograph", styles["h2"]))
    story.append(
        _proportional_image(
            payload.original_image_path,
            max_width=CONTENT_WIDTH,
            max_height=135 * mm,
            placeholder_text="Original house photograph unavailable.",
            styles=styles,
        )
    )
    story.append(NextPageTemplate("ReportPage"))
    story.append(PageBreak())

    # ---------------- PAGE 2: REDESIGNED PREVIEW ----------------
    story.append(Paragraph("Redesigned Preview & Material Selections", styles["h2"]))
    story.append(Paragraph(f"Selected Design Version: <b>{payload.design_version}</b>", styles["body"]))
    story.append(Spacer(1, 4 * mm))

    half_w = (CONTENT_WIDTH - 6 * mm) / 2
    orig_box = _proportional_image(payload.original_image_path, half_w, 72 * mm, "Before image missing", styles)
    redesign_box = _proportional_image(payload.redesigned_image_path, half_w, 72 * mm, "Redesigned preview not generated yet", styles)

    compare_table = Table(
        [
            [orig_box, redesign_box],
            [Paragraph("Before (Original)", styles["caption"]), Paragraph("After (Redesigned Preview)", styles["caption"])],
        ],
        colWidths=[half_w, half_w],
    )
    compare_table.setStyle(
        TableStyle(
            [
                ("VALIGN", (0, 0), (-1, 0), "MIDDLE"),
                ("ALIGN", (0, 0), (-1, -1), "CENTER"),
                ("LEFTPADDING", (0, 0), (-1, -1), 2),
                ("RIGHTPADDING", (0, 0), (-1, -1), 2),
                ("TOPPADDING", (0, 1), (-1, 1), 3),
            ]
        )
    )
    story.append(compare_table)
    story.append(Spacer(1, 6 * mm))

    story.append(Paragraph("Region-to-Material Assignment Summary", styles["h2"]))
    assign_rows = [["Region", "Category", "Assigned Material", "Unit", "Rate Snapshot"]]
    if payload.assignments:
        for a in payload.assignments:
            rate_txt = format_inr(a.rate_snapshot) if a.rate_snapshot is not None else "—"
            assign_rows.append([a.region_label, a.category, a.material_name, a.unit or "—", rate_txt])
    else:
        assign_rows.append(["All Regions", "—", "No material assignments recorded", "—", "—"])

    assign_table = Table(assign_rows, colWidths=[38 * mm, 28 * mm, 66 * mm, 18 * mm, CONTENT_WIDTH - 150 * mm])
    assign_table.setStyle(_standard_table_style({4}))
    story.append(assign_table)
    story.append(PageBreak())

    # ---------------- PAGE 3: AREA & QUANTITY ESTIMATION ----------------
    story.append(Paragraph("Area & Quantity Estimation", styles["h2"]))

    area_keys = [
        ("Wall Area", "wall_area"),
        ("Balcony Area", "balcony_area"),
        ("Pillar Area", "pillar_area"),
        ("Railing Length", "railing_length"),
        ("Cladding Area", "cladding_area"),
    ]
    area_headers = [label for label, _ in area_keys]
    area_values = []
    for _, key in area_keys:
        val = payload.areas.get(key)
        unit = "rft" if key == "railing_length" else "sq.ft"
        area_values.append(f"{_d(val):.2f} {unit}" if val is not None else "—")

    area_table = Table([area_headers, area_values], colWidths=[CONTENT_WIDTH / 5] * 5)
    area_table.setStyle(_standard_table_style({0, 1, 2, 3, 4}))
    story.append(area_table)
    story.append(Spacer(1, 6 * mm))

    story.append(Paragraph("Required Material Quantities", styles["h2"]))
    qty_rows = [["Material / Item", "Base", "Wastage %", "Wastage", "Final Qty", "Unit", "Coverage / Coats"]]
    if payload.quantities:
        for q in payload.quantities:
            coats_txt = f"{q.coats} coats" if q.coats else ""
            note = " / ".join(x for x in [q.coverage_note, coats_txt] if x) or "—"
            qty_rows.append(
                [
                    q.item_name,
                    f"{q.base_qty:.2f}",
                    f"{q.wastage_pct:.1f}%",
                    f"{q.wastage_qty:.2f}",
                    f"{q.final_qty:.2f}",
                    q.unit,
                    note,
                ]
            )
    else:
        qty_rows.append(["No quantity records available", "0.00", "0.0%", "0.00", "0.00", "—", "—"])

    qty_table = Table(qty_rows, colWidths=[42 * mm, 17 * mm, 18 * mm, 18 * mm, 19 * mm, 14 * mm, CONTENT_WIDTH - 128 * mm])
    qty_table.setStyle(_standard_table_style({1, 2, 3, 4}))
    story.append(qty_table)
    story.append(Spacer(1, 5 * mm))

    story.append(Paragraph("Wastage, Coverage & Coat Assumptions", styles["h2"]))
    assumptions = payload.quantity_assumptions or [
        "Standard surface preparation and opening deductions applied per saved measurement records.",
        "Material wastage, per-litre/sq.ft coverage, and coat counts reflect active calculation parameters.",
    ]
    for line in assumptions:
        story.append(Paragraph(f"• {line}", styles["body"]))
    story.append(PageBreak())

    # ---------------- PAGE 4: COST ESTIMATION ----------------
    story.append(Paragraph("Cost Estimation Breakdown", styles["h2"]))
    cost_rows = [["Category", "Material Cost", "Labour Cost", "Category Total"]]
    mat_sum = Decimal("0.00")
    lab_sum = Decimal("0.00")
    if payload.costs:
        for c in payload.costs:
            mat_sum += c.material_cost
            lab_sum += c.labour_cost
            cost_rows.append([c.category, format_inr(c.material_cost), format_inr(c.labour_cost), format_inr(c.total_cost)])
    else:
        cost_rows.append(["Unassigned", format_inr(0), format_inr(0), format_inr(0)])

    grand = payload.grand_total if payload.grand_total > 0 else (mat_sum + lab_sum)
    cost_rows.append(["Grand Total", format_inr(mat_sum), format_inr(lab_sum), format_inr(grand)])

    cost_table = Table(cost_rows, colWidths=[68 * mm, 35 * mm, 35 * mm, CONTENT_WIDTH - 138 * mm])
    style = _standard_table_style({1, 2, 3})
    style.add("FONTNAME", (0, -1), (-1, -1), "Helvetica-Bold")
    style.add("BACKGROUND", (0, -1), (-1, -1), colors.HexColor("#E2E8F0"))
    cost_table.setStyle(style)
    story.append(cost_table)
    story.append(Spacer(1, 6 * mm))

    story.append(Paragraph("Rate & Labour Method Notes", styles["h2"]))
    story.append(Paragraph(f"• Labour Calculation Method: {payload.labour_method}", styles["body"]))
    story.append(Paragraph(f"• Rate Basis: {payload.rate_disclaimer}", styles["body"]))
    story.append(PageBreak())

    # ---------------- PAGE 5: ASSUMPTIONS & LIMITATIONS ----------------
    story.append(Paragraph("Assumptions, Disclaimers & Limitations", styles["h2"]))
    limitations = [
        "Measurements are approximate and derived from image-assisted region polygons, scaling, or manual inputs.",
        "Reference dimensions, opening deductions, and wall depths may have been assumed where site survey data was absent.",
        "Unit rates and rate snapshots are configurable sample rates unless independently verified with contractors or suppliers.",
        "AI-generated or blended redesign previews are conceptual visualisations and may differ from final executed finishes.",
        "This report is strictly advisory and does not constitute a binding construction quotation, BOQ, or structural engineering document.",
    ]
    callout = Table(
        [[Paragraph("<br/>".join(f"<b>{i+1}.</b> {item}" for i, item in enumerate(limitations)), styles["warn"])]],
        colWidths=[CONTENT_WIDTH],
    )
    callout.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, -1), WARN_BG),
                ("BOX", (0, 0), (-1, -1), 1, WARN_BORDER),
                ("PADDING", (0, 0), (-1, -1), 10),
            ]
        )
    )
    story.append(callout)

    doc.build(story)
    return output_path
