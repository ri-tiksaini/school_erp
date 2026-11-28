"""Landscape A4 ReportLab timetable grid PDF builder (section-wise or teacher-wise)."""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path
from typing import Any

from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.units import mm
from reportlab.platypus import Flowable, Paragraph, Spacer, Table

from models.timetable import DAY_NAMES, TimetableSlot
from printing.pdf_engine import PdfDocumentBuilder
from printing.styles import build_styles, standard_table_style


def build_timetable_pdf(
    output_path: Path,
    *,
    school_name: str,
    title: str,
    slots: Sequence[TimetableSlot],
    max_periods: int = 8,
    show_section: bool = False,
    generated_by: str = "",
) -> Path:
    """Render a Mon-Sat x Periods timetable grid in landscape A4."""
    styles = build_styles()
    slot_map = {(s.day_of_week, s.period_no): s for s in slots}

    flowables: list[Flowable] = [
        Paragraph(title, styles["title"]),
        Paragraph(f"Weekly Schedule (Monday - Saturday, {max_periods} periods/day)", styles["subtitle"]),
    ]

    header: list[Any] = [Paragraph("Day", styles["cell_header"])] + [
        Paragraph(f"Period {p}", styles["cell_header"]) for p in range(1, max_periods + 1)
    ]
    table_data: list[list[Any]] = [header]

    for day_num in range(1, 7):
        row_cells: list[Any] = [Paragraph(f"<b>{DAY_NAMES[day_num]}</b>", styles["cell"])]
        for period in range(1, max_periods + 1):
            slot = slot_map.get((day_num, period))
            if slot is None:
                row_cells.append(Paragraph("—", styles["cell"]))
            else:
                detail = slot.section_label if show_section else slot.teacher_name
                room_txt = f"<br/>Room {slot.room_no}" if slot.room_no else ""
                row_cells.append(
                    Paragraph(f"<b>{slot.subject_code}</b><br/>{detail}{room_txt}", styles["cell"])
                )
        table_data.append(row_cells)

    period_w = (268.0 - 26.0) / max_periods
    col_widths = [26 * mm] + [period_w * mm] * max_periods
    table = Table(table_data, colWidths=col_widths, repeatRows=1)
    table.setStyle(standard_table_style())
    flowables.append(table)
    flowables.append(Spacer(1, 4 * mm))

    builder = PdfDocumentBuilder(
        school_name=school_name,
        doc_title=title,
        generated_by=generated_by,
        pagesize=landscape(A4),
    )
    return builder.build(output_path, flowables)
