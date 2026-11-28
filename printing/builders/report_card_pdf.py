"""Pure-Python ReportLab A4 student report card PDF builder."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from reportlab.lib.units import mm
from reportlab.platypus import Flowable, Paragraph, Spacer, Table

from models.mark import ClassRank, ExamResult
from printing.pdf_engine import PdfDocumentBuilder
from printing.styles import build_styles, standard_table_style


def build_report_card_pdf(
    output_path: Path,
    *,
    school_name: str,
    result: ExamResult,
    rank: ClassRank | None = None,
    generated_by: str = "",
) -> Path:
    """Render an individual student report card PDF cleanly in pure Python."""
    styles = build_styles()
    flowables: list[Flowable] = [
        Paragraph(f"Progress Report Card — {result.exam_name} ({result.term})", styles["title"]),
        Paragraph(
            f"Student: <b>{result.student_name}</b> | Admission No: <b>{result.admission_no}</b> | "
            f"Section: <b>{result.section_label}</b> | Roll No: <b>{result.roll_no or '—'}</b>",
            styles["subtitle"],
        ),
    ]

    table_data: list[list[Any]] = [
        [
            Paragraph("Code", styles["cell_header"]),
            Paragraph("Subject", styles["cell_header"]),
            Paragraph("Theory", styles["cell_header"]),
            Paragraph("Practical", styles["cell_header"]),
            Paragraph("Total", styles["cell_header"]),
            Paragraph("Max", styles["cell_header"]),
            Paragraph("%", styles["cell_header"]),
            Paragraph("Grade", styles["cell_header"]),
        ]
    ]
    for sub in result.subjects:
        table_data.append(
            [
                Paragraph(sub.subject_code, styles["cell"]),
                Paragraph(sub.subject_name, styles["cell"]),
                Paragraph("AB" if sub.is_absent else f"{sub.theory_marks:.1f}", styles["cell_right"]),
                Paragraph("AB" if sub.is_absent else f"{sub.practical_marks:.1f}", styles["cell_right"]),
                Paragraph(f"{sub.total_marks:.1f}", styles["cell_right"]),
                Paragraph(f"{sub.max_marks:.1f}", styles["cell_right"]),
                Paragraph(f"{sub.percentage:.1f}%", styles["cell_right"]),
                Paragraph(sub.grade, styles["cell"]),
            ]
        )

    table = Table(
        table_data,
        colWidths=[18 * mm, 52 * mm, 18 * mm, 20 * mm, 18 * mm, 18 * mm, 18 * mm, 18 * mm],
        repeatRows=1,
    )
    table.setStyle(standard_table_style())
    flowables.append(table)
    flowables.append(Spacer(1, 6 * mm))

    rank_text = f"Class Rank: <b>#{rank.rank}</b> | " if rank is not None else ""
    status_text = "PASSED" if result.passed else "NEEDS IMPROVEMENT"
    best_note = f" (Best of {result.best_of_applied})" if result.best_of_applied else ""
    flowables.append(
        Paragraph(
            f"<b>Summary{best_note}:</b> Total: <b>{result.total_obtained:.1f} / {result.total_max:.1f}</b> | "
            f"Percentage: <b>{result.percentage:.2f}%</b> | GPA: <b>{result.gpa:.2f}</b> | "
            f"Grade: <b>{result.overall_grade}</b> | {rank_text}Result: <b>{status_text}</b>",
            styles["body"],
        )
    )
    flowables.append(Spacer(1, 18 * mm))
    flowables.append(
        Paragraph(
            "Class Teacher Signature: _______________________      Principal Signature: _______________________",
            styles["body"],
        )
    )

    builder = PdfDocumentBuilder(
        school_name=school_name,
        doc_title=f"Report Card — {result.admission_no}",
        generated_by=generated_by,
    )
    return builder.build(output_path, flowables)
