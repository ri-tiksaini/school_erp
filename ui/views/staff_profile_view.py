"""Staff profile dialog displaying decrypted photo and role-masked bank details."""

from __future__ import annotations

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QPixmap
from PyQt6.QtWidgets import QDialog, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from core.context import AppContext
from core.exceptions import AppError
from services.staff_service import StaffService
from ui.widgets.message_bar import MessageBar


class StaffProfileDialog(QDialog):
    """Shows staff details with role-appropriate bank detail masking."""

    def __init__(
        self,
        ctx: AppContext,
        staff_id: int,
        *,
        staff_service: StaffService,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.ctx = ctx
        self._staff_service = staff_service
        self.setWindowTitle("Staff Profile")
        self.resize(520, 260)

        layout = QVBoxLayout(self)
        self.message_bar = MessageBar(self)
        layout.addWidget(self.message_bar)

        row = QHBoxLayout()
        photo = QLabel("No Photo", self)
        photo.setFixedSize(88, 88)
        photo.setAlignment(Qt.AlignmentFlag.AlignCenter)
        photo.setStyleSheet("border: 1px solid #cbd5e1; border-radius: 6px;")

        info = QLabel("", self)
        info.setWordWrap(True)
        row.addWidget(photo)
        row.addWidget(info, stretch=1)
        layout.addLayout(row)

        actor = ctx.session.current_user() if ctx.session else None
        try:
            member = staff_service.get(actor, staff_id)
            self.setWindowTitle(f"{member.full_name} ({member.employee_code})")
            info.setText(
                f"<b>{member.full_name}</b> ({member.employee_code})<br>"
                f"Department: {member.department} | Designation: {member.designation or '—'}<br>"
                f"Joining Date: {member.joining_date}<br>"
                f"Phone: {member.phone or '—'} | Email: {member.email or '—'}<br>"
                f"Bank Details: {member.bank_details or '—'}"
            )
            if member.photo_rel_path:
                raw = staff_service.read_photo_bytes(actor, member.photo_rel_path)
                px = QPixmap()
                if px.loadFromData(raw):
                    photo.setPixmap(
                        px.scaled(88, 88, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
                    )
        except AppError as exc:
            self.message_bar.show_error(exc.message)

        close_btn = QPushButton("Close", self)
        close_btn.clicked.connect(self.accept)
        layout.addWidget(close_btn, alignment=Qt.AlignmentFlag.AlignRight)
