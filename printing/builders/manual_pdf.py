"""ReportLab generator for printable Teacher Quick-Start and Backup Recovery PDF guides."""

from __future__ import annotations

from pathlib import Path

from reportlab.lib.units import mm
from reportlab.platypus import Flowable, Paragraph, Spacer

from printing.pdf_engine import PdfDocumentBuilder
from printing.styles import build_styles


def build_teacher_quickstart_pdf(output_path: Path, *, school_name: str = "School ERP") -> Path:
    """Generate a concise printable 2-page Teacher Quick-Start PDF guide."""
    styles = build_styles()
    sections = [
        ("1. Signing In & Navigation", "Launch School ERP and sign in with the username and password issued by your administrator. Your sidebar displays only the modules assigned to your role (Dashboard, Students, Timetable, Attendance, Marks Entry, Report Cards, and Notices)."),
        ("2. Instant Student Lookup (Ctrl+K)", "Press Ctrl+K from any screen to open Quick Lookup. Type at least 3 letters of a student's name, admission number, or phone number, or scan a student ID card barcode with a USB scanner to jump straight to their profile."),
        ("3. Marking Daily Attendance in Under 60 Seconds", "Open Mark Attendance, pick your section and date, and click Load Roster. Click Mark All Present, then click any absent or late student and press A (Absent), L (Late), or E (Excused)—the cursor automatically advances to the next row. Click Save Attendance when done."),
        ("4. Entering Exam Marks & Generating Report Cards", "Open Marks Entry, choose the Exam, Section, and Subject, enter Theory and Practical scores, and click Save Marks. Open Report Cards to preview class ranks and GPAs, or click Generate Batch PDFs to export printable report cards for the whole class without freezing the screen."),
        ("5. Security & Auto-Lock", "The desktop shell automatically locks after 30 minutes of inactivity. Always click Sign Out if leaving a shared staff-room computer."),
    ]
    flowables: list[Flowable] = [
        Paragraph("Teacher Quick-Start Guide", styles["title"]),
        Paragraph("Offline-First School ERP v1.0 — Daily Classroom Workflow", styles["subtitle"]),
    ]
    for heading, body in sections:
        flowables.append(Paragraph(f"<b>{heading}</b>", styles["body"]))
        flowables.append(Spacer(1, 2 * mm))
        flowables.append(Paragraph(body, styles["body"]))
        flowables.append(Spacer(1, 5 * mm))

    return PdfDocumentBuilder(
        school_name=school_name, doc_title="Teacher Quick-Start Guide"
    ).build(output_path, flowables)


def build_backup_guide_pdf(output_path: Path, *, school_name: str = "School ERP") -> Path:
    """Generate a printable Administrator Backup & Disaster Recovery PDF guide."""
    styles = build_styles()
    steps = [
        ("Automatic Local Backups", "School ERP automatically takes an AES-256-GCM encrypted SQLite VACUUM INTO backup on application exit whenever the latest backup is older than 24 hours."),
        ("Weekly USB / External Drive Copy", "Open Administration -> Backup & Restore, click Create Encrypted Backup, select the latest .erpbackup archive, and click Copy to USB. The app verifies the SHA-256 checksum on the USB drive automatically."),
        ("Disaster Recovery Restore", "Install School ERP on the replacement machine, ensure the master encryption key is restored from your printed recovery key, open Backup & Restore -> Restore from File, select the .erpbackup file from USB, and type RESTORE to verify integrity and recover both school.db and encrypted attachments."),
    ]
    flowables: list[Flowable] = [
        Paragraph("Backup & Disaster Recovery Instructions", styles["title"]),
        Paragraph("Keep a printed copy of this sheet with your offline USB backup drive.", styles["subtitle"]),
    ]
    for heading, body in steps:
        flowables.append(Paragraph(f"<b>{heading}</b>", styles["body"]))
        flowables.append(Spacer(1, 2 * mm))
        flowables.append(Paragraph(body, styles["body"]))
        flowables.append(Spacer(1, 5 * mm))

    return PdfDocumentBuilder(
        school_name=school_name, doc_title="Backup & Recovery Guide"
    ).build(output_path, flowables)
