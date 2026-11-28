"""Student profile dialog showing decrypted photo, details, linked guardians, and siblings."""

from __future__ import annotations

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QPixmap
from PyQt6.QtWidgets import (
    QDialog,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from core.context import AppContext
from core.exceptions import AppError
from models.guardian import GuardianCreate
from models.student import StudentProfile
from services.guardian_service import GuardianService
from services.student_service import StudentService
from ui.widgets.form_builder import FieldSpec, FormBuilder
from ui.widgets.message_bar import MessageBar


class _AddGuardianDialog(QDialog):
    """Modal dialog to create or link a guardian (shared phone links siblings)."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Add / Link Guardian")
        self.setMinimumWidth(380)
        layout = QVBoxLayout(self)
        self.message_bar = MessageBar(self)
        layout.addWidget(self.message_bar)

        self._form = FormBuilder(
            [
                FieldSpec("full_name", "Guardian Name", required=True),
                FieldSpec("relationship", "Relationship", default="Parent"),
                FieldSpec("phone", "Phone (shared phone auto-links siblings)"),
                FieldSpec("email", "Email"),
                FieldSpec("occupation", "Occupation"),
                FieldSpec("is_primary", "Primary Guardian", kind="checkbox", default=True),
            ],
            parent=self,
        )
        layout.addWidget(self._form)

        row = QHBoxLayout()
        row.addStretch(1)
        cancel = QPushButton("Cancel", self)
        cancel.setProperty("secondary", True)
        save = QPushButton("Link Guardian", self)
        cancel.clicked.connect(self.reject)
        save.clicked.connect(self._on_save)
        row.addWidget(cancel)
        row.addWidget(save)
        layout.addLayout(row)
        self.payload: GuardianCreate | None = None

    def _on_save(self) -> None:
        try:
            vals = self._form.values()
        except AppError as exc:
            self.message_bar.show_error(exc.message)
            return
        self.payload = GuardianCreate(
            full_name=str(vals["full_name"]),
            relationship=str(vals["relationship"] or "Parent"),
            phone=str(vals["phone"]),
            email=str(vals["email"]),
            occupation=str(vals["occupation"]),
            is_primary=bool(vals["is_primary"]),
        )
        self.accept()


class StudentProfileDialog(QDialog):
    """Displays a student's complete profile, encrypted photo, guardians, and siblings."""

    def __init__(
        self,
        ctx: AppContext,
        student_id: int,
        *,
        student_service: StudentService,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.ctx = ctx
        self._student_id = student_id
        self._students = student_service
        self._guardians = GuardianService(ctx.db_factory, ctx.bus)

        self.setWindowTitle("Student Profile")
        self.resize(640, 520)

        layout = QVBoxLayout(self)
        self.message_bar = MessageBar(self)
        layout.addWidget(self.message_bar)

        top_row = QHBoxLayout()
        self._photo_label = QLabel("No Photo", self)
        self._photo_label.setFixedSize(96, 96)
        self._photo_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._photo_label.setStyleSheet("border: 1px solid #cbd5e1; border-radius: 6px;")

        self._info_label = QLabel("", self)
        self._info_label.setWordWrap(True)
        top_row.addWidget(self._photo_label)
        top_row.addWidget(self._info_label, stretch=1)
        layout.addLayout(top_row)

        guard_box = QGroupBox("Guardians", self)
        guard_layout = QVBoxLayout(guard_box)
        self._guardian_list = QListWidget(guard_box)
        add_g_btn = QPushButton("+ Add / Link Guardian", guard_box)
        add_g_btn.setProperty("secondary", True)
        add_g_btn.clicked.connect(self._on_add_guardian)
        guard_layout.addWidget(self._guardian_list)
        guard_layout.addWidget(add_g_btn, alignment=Qt.AlignmentFlag.AlignRight)
        layout.addWidget(guard_box)

        sib_box = QGroupBox("Linked Siblings", self)
        sib_layout = QVBoxLayout(sib_box)
        self._sibling_list = QListWidget(sib_box)
        sib_layout.addWidget(self._sibling_list)
        layout.addWidget(sib_box)

        close_btn = QPushButton("Close", self)
        close_btn.clicked.connect(self.accept)
        layout.addWidget(close_btn, alignment=Qt.AlignmentFlag.AlignRight)

        self._load_profile()

    def _actor(self):
        return self.ctx.session.current_user() if self.ctx.session else None

    def _load_profile(self) -> None:
        try:
            profile: StudentProfile = self._students.get(self._actor(), self._student_id)
        except AppError as exc:
            self.message_bar.show_error(exc.message)
            return

        s = profile.student
        self.setWindowTitle(f"{s.full_name} ({s.admission_no})")
        self._info_label.setText(
            f"<b>{s.full_name}</b> ({s.admission_no}) — {s.status}<br>"
            f"DOB: {s.dob or '—'} | Gender: {s.gender or '—'} | Blood Group: {s.blood_group or '—'}<br>"
            f"Phone: {s.phone or '—'} | Email: {s.email or '—'}<br>"
            f"Address: {s.address or '—'}<br>"
            f"Medical Notes: {s.medical_notes or '—'}"
        )

        if s.photo_rel_path:
            try:
                raw = self._students.read_photo_bytes(self._actor(), s.photo_rel_path)
                pixmap = QPixmap()
                if pixmap.loadFromData(raw):
                    self._photo_label.setPixmap(
                        pixmap.scaled(
                            96,
                            96,
                            Qt.AspectRatioMode.KeepAspectRatio,
                            Qt.TransformationMode.SmoothTransformation,
                        )
                    )
            except Exception:
                self._photo_label.setText("Photo Error")

        self._guardian_list.clear()
        for g in profile.guardians:
            tag = " [Primary]" if g.is_primary else ""
            self._guardian_list.addItem(
                f"{g.full_name} ({g.relationship}){tag} — {g.phone or 'No phone'}"
            )

        self._sibling_list.clear()
        for sib in profile.siblings:
            self._sibling_list.addItem(f"{sib.full_name} ({sib.admission_no}) — {sib.status}")

    def _on_add_guardian(self) -> None:
        dlg = _AddGuardianDialog(self)
        if dlg.exec() != QDialog.DialogCode.Accepted or dlg.payload is None:
            return
        try:
            self._guardians.add_guardian(self._actor(), self._student_id, dlg.payload)
        except AppError as exc:
            self.message_bar.show_error(exc.message)
            return
        self.message_bar.show_success("Guardian linked.")
        self._load_profile()
