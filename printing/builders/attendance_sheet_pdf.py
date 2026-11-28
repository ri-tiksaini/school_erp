"""Landscape A4 ReportLab monthly attendance grid PDF builder."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.units import mm
from reportlab.platypus import Flowable, Paragraph, Spacer, Table, TableStyle

from models.attendance import MonthlyAttendanceGrid
from printing.pdf_engine import PdfDocumentBuilder
from printing.styles import BORDER_GRAY, HEADER_BG, ROW_ALT_BG, build_styles


def build_attendance_grid_pdf(
    output_path: Path,
    *,
    school_name: str,
    grid: MonthlyAttendanceGrid,
    generated_by: str = "",
) -> Path:
    """Render a monthly students x days attendance register in landscape A4."""
    styles = build_styles()
    flowables: list[Flowable] = [
        Paragraph(f"Monthly Attendance Register — {grid.section_label} ({grid.month})", styles["title"]),
        Paragraph(f"Students: {len(grid.rows)} | Legend: P=Present, A=Absent, L=Late, E=Excused", styles["subtitle"]),
    ]

    header: list[Any] = ["Roll", "Student Name"] + [str(d) for d in range(1, grid.days_in_month + 1)] + ["P/T", "%"]
    table_data: list[list[Any]] = [header]

    for row in grid.rows:
        day_cells = [row.days.get(d, "·") for d in range(1, grid.days_in_month + 1)]
        table_data.append(
            [
                str(row.roll_no or ""),
                row.full_name[:22],
                *day_cells,
                f"{row.attended_days}/{row.total_days}",
                f"{row.percentage:.0f}%",
            ]
        )

    day_col_w = 6.2 * mm
    col_widths = [10 * mm, 42 * mm] + [day_col_w] * grid.days_in_month + [13 * mm, 12 * mm]
    table = Table(table_data, colWidths=col_widths, repeatRows=1)
    table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), HEADER_BG),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, -1), 6.5),
                ("ALIGN", (0, 0), (0, -1), "CENTER"),
                ("ALIGN", (2, 0), (-1, -1), "CENTER"),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, ROW_ALT_BG]),
                ("GRID", (0, 0), (-1, -1), 0.3, BORDER_GRAY),
                ("TOPPADDING", (0, 0), (-1, -1), 3),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
                ("LEFTPADDING", (0, 0), (-1, -1), 2),
                ("RIGHTPADDING", (0, 0), (-1, -1), 2),
            ]
        )
    )
    flowables.append(table)
    flowables.append(Spacer(1, 4 * mm))

    builder = PdfDocumentBuilder(
        school_name=school_name,
        doc_title=f"Attendance {grid.section_label} ({grid.month})",
        generated_by=generated_by,
        pagesize=landscape(A4),
    )
    return builder.build(output_path, flowables)
