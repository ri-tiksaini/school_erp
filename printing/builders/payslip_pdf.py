"""Pure-Python ReportLab A4 payslip PDF builder reading strictly from immutable Payslip snapshots."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from reportlab.lib.units import mm
from reportlab.platypus import Flowable, Paragraph, Spacer, Table

from models.payroll import Payslip
from printing.pdf_engine import PdfDocumentBuilder, safe_pdf_currency
from printing.styles import build_styles, standard_table_style


def build_payslip_pdf(
    output_path: Path,
    *,
    school_name: str,
    payslip: Payslip,
    generated_by: str = "",
) -> Path:
    """Render an identical historical monthly payslip PDF from a finalized Payslip snapshot."""
    styles = build_styles()
    flowables: list[Flowable] = [
        Paragraph(f"Salary Payslip — {payslip.month}", styles["title"]),
        Paragraph(
            f"Employee: <b>{payslip.full_name}</b> ({payslip.employee_code}) | "
            f"Department: <b>{payslip.department}</b> | Designation: <b>{payslip.designation or '—'}</b>",
            styles["subtitle"],
        ),
    ]

    table_data: list[list[Any]] = [
        [
            Paragraph("Component", styles["cell_header"]),
            Paragraph("Amount", styles["cell_header"]),
        ],
        [Paragraph("Basic Salary", styles["cell"]), Paragraph(safe_pdf_currency(payslip.basic_paise), styles["cell_right"])],
        [Paragraph("Allowances", styles["cell"]), Paragraph(safe_pdf_currency(payslip.allowances_paise), styles["cell_right"])],
        [Paragraph("<b>Gross Earnings</b>", styles["cell"]), Paragraph(f"<b>{safe_pdf_currency(payslip.gross_paise)}</b>", styles["cell_right"])],
        [Paragraph("Fixed Deductions (PF/TDS)", styles["cell"]), Paragraph(f"- {safe_pdf_currency(payslip.fixed_deductions_paise)}", styles["cell_right"])],
        [
            Paragraph(f"Loss of Pay ({payslip.unpaid_leave_days} unpaid leave days)", styles["cell"]),
            Paragraph(f"- {safe_pdf_currency(payslip.lop_deduction_paise)}", styles["cell_right"]),
        ],
        [Paragraph("<b>Net Pay</b>", styles["cell"]), Paragraph(f"<b>{safe_pdf_currency(payslip.net_paise)}</b>", styles["cell_right"])],
    ]

    table = Table(table_data, colWidths=[125 * mm, 55 * mm], repeatRows=1)
    table.setStyle(standard_table_style())
    flowables.append(table)
    flowables.append(Spacer(1, 14 * mm))
    flowables.append(
        Paragraph("Authorized Signatory: _______________________", styles["body"])
    )

    builder = PdfDocumentBuilder(
        school_name=school_name,
        doc_title=f"Payslip {payslip.employee_code} ({payslip.month})",
        generated_by=generated_by,
    )
    return builder.build(output_path, flowables)
