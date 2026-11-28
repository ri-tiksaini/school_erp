"""Pure-Python ReportLab A4 generator for Transfer, Bonafide, and Character Certificates."""

from __future__ import annotations

from pathlib import Path

from reportlab.lib.units import mm
from reportlab.platypus import Flowable, Paragraph, Spacer

from printing.pdf_engine import PdfDocumentBuilder
from printing.styles import build_styles

_TITLES = {
    "TC": "TRANSFER CERTIFICATE",
    "BONAFIDE": "BONAFIDE STUDENT CERTIFICATE",
    "CHARACTER": "CHARACTER CERTIFICATE",
}


def build_certificate_pdf(
    output_path: Path,
    *,
    school_name: str,
    cert_type: str,
    cert_no: str,
    student_name: str,
    admission_no: str,
    dob: str,
    section_label: str,
    issue_date: str,
    remarks: str = "",
    generated_by: str = "",
) -> Path:
    """Render an official TC, Bonafide, or Character certificate PDF in pure Python."""
    styles = build_styles()
    key = cert_type.strip().upper()
    title = _TITLES.get(key, "SCHOOL CERTIFICATE")

    if key == "TC":
        body = (
            f"This is to certify that <b>{student_name}</b> (Admission No: <b>{admission_no}</b>, "
            f"DOB: <b>{dob or '—'}</b>) was a bonafide student of <b>{school_name}</b> in "
            f"<b>{section_label}</b>. All school dues have been settled and the student is granted "
            f"this Transfer Certificate on <b>{issue_date}</b>."
        )
    elif key == "BONAFIDE":
        body = (
            f"This is to certify that <b>{student_name}</b> (Admission No: <b>{admission_no}</b>, "
            f"DOB: <b>{dob or '—'}</b>) is a bonafide student of <b>{school_name}</b> currently "
            f"enrolled in <b>{section_label}</b>."
        )
    else:
        body = (
            f"This is to certify that <b>{student_name}</b> (Admission No: <b>{admission_no}</b>) "
            f"of <b>{section_label}</b> bears a good moral character and satisfactory conduct "
            f"during their tenure at <b>{school_name}</b>."
        )

    flowables: list[Flowable] = [
        Paragraph(title, styles["title"]),
        Paragraph(f"Certificate No: <b>{cert_no}</b> | Issue Date: <b>{issue_date}</b>", styles["subtitle"]),
        Spacer(1, 8 * mm),
        Paragraph(body, styles["body"]),
    ]
    if remarks:
        flowables.append(Spacer(1, 5 * mm))
        flowables.append(Paragraph(f"<b>Remarks:</b> {remarks}", styles["body"]))

    flowables.append(Spacer(1, 24 * mm))
    flowables.append(
        Paragraph(
            "Prepared By: _____________________      Principal Signature & Seal: _____________________",
            styles["body"],
        )
    )

    builder = PdfDocumentBuilder(
        school_name=school_name,
        doc_title=f"{title} ({cert_no})",
        generated_by=generated_by,
    )
    return builder.build(output_path, flowables)
