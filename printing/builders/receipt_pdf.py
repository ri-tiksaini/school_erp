"""Pure-Python ReportLab A4 fee receipt PDF builder."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from reportlab.lib.units import mm
from reportlab.platypus import Flowable, Paragraph, Spacer, Table

from models.payment import Receipt
from printing.pdf_engine import PdfDocumentBuilder, safe_pdf_currency
from printing.styles import build_styles, standard_table_style


def build_receipt_pdf(
    output_path: Path,
    *,
    school_name: str,
    receipt: Receipt,
    student_name: str,
    admission_no: str,
    generated_by: str = "",
) -> Path:
    """Render a clean fee receipt voucher PDF in pure Python."""
    styles = build_styles()
    flowables: list[Flowable] = [
        Paragraph(f"Fee Receipt — {receipt.receipt_no}", styles["title"]),
        Paragraph(
            f"Student: <b>{student_name}</b> ({admission_no}) | "
            f"Mode: <b>{receipt.mode}</b> | Date: <b>{receipt.collected_at[:10]}</b>",
            styles["subtitle"],
        ),
    ]

    table_data: list[list[Any]] = [
        [
            Paragraph("Fee Head", styles["cell_header"]),
            Paragraph("Amount Paid", styles["cell_header"]),
        ]
    ]
    for alloc in receipt.allocations:
        table_data.append(
            [
                Paragraph(alloc.head_name, styles["cell"]),
                Paragraph(safe_pdf_currency(alloc.amount_paise), styles["cell_right"]),
            ]
        )
    if receipt.credit_delta_paise > 0:
        table_data.append(
            [
                Paragraph("Advance / Credit Balance", styles["cell"]),
                Paragraph(safe_pdf_currency(receipt.credit_delta_paise), styles["cell_right"]),
            ]
        )
    table_data.append(
        [
            Paragraph("<b>Total Received</b>", styles["cell"]),
            Paragraph(f"<b>{safe_pdf_currency(receipt.amount_paise)}</b>", styles["cell_right"]),
        ]
    )

    table = Table(table_data, colWidths=[125 * mm, 55 * mm], repeatRows=1)
    table.setStyle(standard_table_style())
    flowables.append(table)
    flowables.append(Spacer(1, 14 * mm))
    flowables.append(
        Paragraph("Cashier Signature: _______________________", styles["body"])
    )

    builder = PdfDocumentBuilder(
        school_name=school_name,
        doc_title=f"Receipt {receipt.receipt_no}",
        generated_by=generated_by,
        watermark="CANCELLED" if receipt.entry_type == "REVERSAL" else None,
    )
    return builder.build(output_path, flowables)
