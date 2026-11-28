"""Reusable ReportLab PDF engine with school letterhead, footer, and optional watermark."""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.pdfgen.canvas import Canvas
from reportlab.platypus import Flowable, SimpleDocTemplate

from printing.styles import BORDER_GRAY, PRIMARY_NAVY, SLATE_MUTED


class PdfDocumentBuilder:
    """Builds multi-page A4 PDF documents with consistent headers and footers."""

    def __init__(
        self,
        *,
        school_name: str,
        doc_title: str,
        generated_by: str = "",
        watermark: str | None = None,
        pagesize: tuple[float, float] = A4,
    ) -> None:
        self.school_name = school_name
        self.doc_title = doc_title
        self.generated_by = generated_by
        self.watermark = watermark
        self.pagesize = pagesize
        self._generated_at = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")

    def _draw_chrome(self, canvas: Canvas, doc: SimpleDocTemplate) -> None:
        canvas.saveState()
        width, height = self.pagesize

        # Header band
        canvas.setFont("Helvetica-Bold", 10)
        canvas.setFillColor(PRIMARY_NAVY)
        canvas.drawString(doc.leftMargin, height - 12 * mm, self.school_name)

        canvas.setFont("Helvetica", 9)
        canvas.setFillColor(SLATE_MUTED)
        canvas.drawRightString(width - doc.rightMargin, height - 12 * mm, self.doc_title)

        canvas.setStrokeColor(BORDER_GRAY)
        canvas.setLineWidth(0.6)
        canvas.line(
            doc.leftMargin,
            height - 14.5 * mm,
            width - doc.rightMargin,
            height - 14.5 * mm,
        )

        # Optional diagonal watermark
        if self.watermark:
            canvas.saveState()
            canvas.setFont("Helvetica-Bold", 44)
            canvas.setFillColorRGB(0.88, 0.90, 0.94)
            canvas.translate(width / 2, height / 2)
            canvas.rotate(35)
            canvas.drawCentredString(0, 0, self.watermark)
            canvas.restoreState()

        # Footer band
        canvas.setStrokeColor(BORDER_GRAY)
        canvas.setLineWidth(0.5)
        canvas.line(doc.leftMargin, 14 * mm, width - doc.rightMargin, 14 * mm)

        footer_left = f"Generated: {self._generated_at}"
        if self.generated_by:
            footer_left += f" | By: {self.generated_by}"

        canvas.setFont("Helvetica", 8)
        canvas.setFillColor(SLATE_MUTED)
        canvas.drawString(doc.leftMargin, 9.5 * mm, footer_left)
        canvas.drawRightString(width - doc.rightMargin, 9.5 * mm, f"Page {doc.page}")
        canvas.restoreState()

    def build(self, output_path: Path, flowables: list[Flowable]) -> Path:
        """Render the provided Platypus flowables into a PDF file on disk."""
        resolved = Path(output_path)
        resolved.parent.mkdir(parents=True, exist_ok=True)
        doc = SimpleDocTemplate(
            str(resolved),
            pagesize=self.pagesize,
            leftMargin=14 * mm,
            rightMargin=14 * mm,
            topMargin=20 * mm,
            bottomMargin=18 * mm,
            title=self.doc_title,
            author=self.school_name,
        )
        doc.build(flowables, onFirstPage=self._draw_chrome, onLaterPages=self._draw_chrome)
        return resolved


def safe_pdf_currency(paise: int) -> str:
    """Format integer paise using ASCII 'Rs.' so standard ReportLab Helvetica renders cleanly."""
    from utils.money import format_inr

    return format_inr(paise, symbol="Rs.")
