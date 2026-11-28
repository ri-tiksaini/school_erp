"""Modal dialog for creating or editing a student record using FormBuilder + PhotoPicker."""

from __future__ import annotations

from PyQt6.QtWidgets import QDialog, QHBoxLayout, QPushButton, QVBoxLayout, QWidget

from core.exceptions import AppError
from models.student import Student, StudentCreate, StudentUpdate
from ui.widgets.form_builder import FieldSpec, FormBuilder
from ui.widgets.message_bar import MessageBar
from ui.widgets.photo_picker import PhotoPicker


class StudentFormDialog(QDialog):
    """Collects validated student fields and optional photo for StudentService."""

    def __init__(self, *, student: Student | None = None, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._student = student
        self.setWindowTitle("Edit Student" if student else "Admit New Student")
        self.setMinimumWidth(460)

        layout = QVBoxLayout(self)
        self.message_bar = MessageBar(self)
        layout.addWidget(self.message_bar)

        self._form = FormBuilder(
            [
                FieldSpec("first_name", "First Name", required=True, default=student.first_name if student else ""),
                FieldSpec("last_name", "Last Name", default=student.last_name if student else ""),
                FieldSpec("dob", "Date of Birth", placeholder="YYYY-MM-DD", default=student.dob if student else ""),
                FieldSpec(
                    "gender",
                    "Gender",
                    kind="combo",
                    options=(("Male", "Male"), ("Female", "Female"), ("Other", "Other")),
                ),
                FieldSpec("blood_group", "Blood Group", placeholder="O+, A+, B-...", default=student.blood_group if student else ""),
                FieldSpec("phone", "Phone", default=student.phone if student else ""),
                FieldSpec("email", "Email", default=student.email if student else ""),
                FieldSpec("address", "Address", kind="multiline", default=student.address if student else ""),
                FieldSpec("medical_notes", "Medical Notes (Encrypted)", kind="multiline", default=""),
            ],
            parent=self,
        )
        self._photo = PhotoPicker(parent=self)
        layout.addWidget(self._form)
        layout.addWidget(self._photo)

        btn_row = QHBoxLayout()
        btn_row.addStretch(1)
        cancel_btn = QPushButton("Cancel", self)
        cancel_btn.setProperty("secondary", True)
        save_btn = QPushButton("Save Student", self)
        cancel_btn.clicked.connect(self.reject)
        save_btn.clicked.connect(self._on_save)
        btn_row.addWidget(cancel_btn)
        btn_row.addWidget(save_btn)
        layout.addLayout(btn_row)

        self.payload: StudentCreate | StudentUpdate | None = None

    def _on_save(self) -> None:
        self.message_bar.clear_message()
        try:
            vals = self._form.values()
        except AppError as exc:
            self.message_bar.show_error(exc.message)
            return

        photo_path = str(self._photo.selected_path()) if self._photo.selected_path() else None
        if self._student is None:
            self.payload = StudentCreate(
                first_name=str(vals["first_name"]),
                last_name=str(vals["last_name"]),
                dob=str(vals["dob"]) or None,
                gender=str(vals["gender"] or ""),
                blood_group=str(vals["blood_group"]),
                phone=str(vals["phone"]),
                email=str(vals["email"]),
                address=str(vals["address"]),
                medical_notes=str(vals["medical_notes"]) or None,
                photo_source_path=photo_path,
            )
        else:
            self.payload = StudentUpdate(
                first_name=str(vals["first_name"]),
                last_name=str(vals["last_name"]),
                dob=str(vals["dob"]) or None,
                gender=str(vals["gender"] or ""),
                blood_group=str(vals["blood_group"]),
                phone=str(vals["phone"]),
                email=str(vals["email"]),
                address=str(vals["address"]),
                medical_notes=str(vals["medical_notes"]) or None,
                photo_source_path=photo_path,
            )
        self.accept()
