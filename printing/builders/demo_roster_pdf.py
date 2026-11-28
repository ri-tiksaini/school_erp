"""Phase 2 sample ReportLab builder exporting a formatted roster table."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any

from reportlab.lib.units import mm
from reportlab.platypus import Flowable, Paragraph, Spacer, Table

from printing.pdf_engine import PdfDocumentBuilder, safe_pdf_currency
from printing.styles import build_styles, standard_table_style

ProgressCallback = Callable[[int, str], None]


def build_demo_roster_pdf(
    output_path: Path,
    *,
    school_name: str,
    rows: Sequence[dict[str, Any]],
    generated_by: str = "",
    on_progress: ProgressCallback | None = None,
) -> Path:
    """Render a paginated roster table PDF using pure-Python ReportLab."""
    styles = build_styles()
    total = len(rows)
    if on_progress:
        on_progress(10, f"Preparing {total} rows for PDF export...")

    flowables: list[Flowable] = [
        Paragraph("Student Roster Export (Phase 2 Demo)", styles["title"]),
        Paragraph(f"Total records included: {total}", styles["subtitle"]),
    ]

    table_data: list[list[Any]] = [
        [
            Paragraph("Admission No", styles["cell_header"]),
            Paragraph("Student Name", styles["cell_header"]),
            Paragraph("Class", styles["cell_header"]),
            Paragraph("Status", styles["cell_header"]),
            Paragraph("Fee Balance", styles["cell_header"]),
        ]
    ]

    for idx, row in enumerate(rows, start=1):
        table_data.append(
            [
                Paragraph(str(row["admission_no"]), styles["cell"]),
                Paragraph(str(row["full_name"]), styles["cell"]),
                Paragraph(str(row["class_section"]), styles["cell"]),
                Paragraph(str(row["status"]), styles["cell"]),
                Paragraph(safe_pdf_currency(int(row["balance_paise"])), styles["cell_right"]),
            ]
        )
        if on_progress and total > 0 and (idx % max(1, total // 10) == 0 or idx == total):
            pct = 10 + int((idx / total) * 70)
            on_progress(pct, f"Formatted {idx} / {total} rows...")

    table = Table(
        table_data,
        colWidths=[30 * mm, 64 * mm, 26 * mm, 24 * mm, 36 * mm],
        repeatRows=1,
    )
    table.setStyle(standard_table_style())
    flowables.append(table)
    flowables.append(Spacer(1, 6 * mm))

    if on_progress:
        on_progress(85, "Rendering PDF pages with ReportLab...")

    builder = PdfDocumentBuilder(
        school_name=school_name,
        doc_title="Demo Roster Export",
        generated_by=generated_by,
    )
    result = builder.build(output_path, flowables)

    if on_progress:
        on_progress(100, "PDF export complete.")
    return result
