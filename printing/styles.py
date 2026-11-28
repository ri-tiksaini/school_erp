"""Shared ReportLab color palette, typography styles, and table formatting."""

from __future__ import annotations

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_LEFT, TA_RIGHT
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.platypus import TableStyle

PRIMARY_NAVY = colors.HexColor("#0F172A")
ACCENT_BLUE = colors.HexColor("#2563EB")
SLATE_MUTED = colors.HexColor("#64748B")
BORDER_GRAY = colors.HexColor("#CBD5E1")
HEADER_BG = colors.HexColor("#1E293B")
ROW_ALT_BG = colors.HexColor("#F8FAFC")


def build_styles() -> dict[str, ParagraphStyle]:
    """Create consistent paragraph styles used across all School ERP PDFs."""
    base = getSampleStyleSheet()
    return {
        "title": ParagraphStyle(
            "SchoolTitle",
            parent=base["Heading1"],
            fontName="Helvetica-Bold",
            fontSize=15,
            leading=19,
            textColor=PRIMARY_NAVY,
            alignment=TA_LEFT,
            spaceAfter=2,
        ),
        "subtitle": ParagraphStyle(
            "SchoolSubtitle",
            parent=base["Normal"],
            fontName="Helvetica",
            fontSize=9.5,
            leading=13,
            textColor=SLATE_MUTED,
            spaceAfter=10,
        ),
        "body": ParagraphStyle(
            "SchoolBody",
            parent=base["Normal"],
            fontName="Helvetica",
            fontSize=9,
            leading=12,
            textColor=PRIMARY_NAVY,
        ),
        "cell": ParagraphStyle(
            "TableCell",
            parent=base["Normal"],
            fontName="Helvetica",
            fontSize=8.5,
            leading=11,
            textColor=PRIMARY_NAVY,
            alignment=TA_LEFT,
        ),
        "cell_right": ParagraphStyle(
            "TableCellRight",
            parent=base["Normal"],
            fontName="Helvetica",
            fontSize=8.5,
            leading=11,
            textColor=PRIMARY_NAVY,
            alignment=TA_RIGHT,
        ),
        "cell_header": ParagraphStyle(
            "TableHeader",
            parent=base["Normal"],
            fontName="Helvetica-Bold",
            fontSize=8.5,
            leading=11,
            textColor=colors.white,
            alignment=TA_LEFT,
        ),
        "footer": ParagraphStyle(
            "Footer",
            parent=base["Normal"],
            fontName="Helvetica",
            fontSize=8,
            textColor=SLATE_MUTED,
            alignment=TA_CENTER,
        ),
    }


def standard_table_style() -> TableStyle:
    """Return a clean zebra-striped ReportLab table style with crisp cell padding."""
    return TableStyle(
        [
            ("BACKGROUND", (0, 0), (-1, 0), HEADER_BG),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
            ("FONTSIZE", (0, 0), (-1, 0), 8.5),
            ("BOTTOMPADDING", (0, 0), (-1, 0), 7),
            ("TOPPADDING", (0, 0), (-1, 0), 7),
            ("LEFTPADDING", (0, 0), (-1, -1), 6),
            ("RIGHTPADDING", (0, 0), (-1, -1), 6),
            ("TOPPADDING", (0, 1), (-1, -1), 5),
            ("BOTTOMPADDING", (0, 1), (-1, -1), 5),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, ROW_ALT_BG]),
            ("GRID", (0, 0), (-1, -1), 0.4, BORDER_GRAY),
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ]
    )
