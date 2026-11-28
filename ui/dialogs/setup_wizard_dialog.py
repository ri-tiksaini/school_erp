"""First-run setup wizard configuring school name and initial academic year."""

from __future__ import annotations

from PyQt6.QtWidgets import QDialog, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from core.context import AppContext
from core.exceptions import AppError
from services.academic_setup_service import AcademicSetupService
from services.settings_service import SettingsService
from ui.widgets.form_builder import FieldSpec, FormBuilder
from ui.widgets.message_bar import MessageBar


class SetupWizardDialog(QDialog):
    """Guides an administrator through initial school and academic-year configuration."""

    def __init__(self, ctx: AppContext, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.ctx = ctx
        self._settings = SettingsService(ctx.db_factory, ctx.bus)
        self._academics = AcademicSetupService(ctx.db_factory, ctx.bus)

        self.setWindowTitle("School ERP — First-Run Setup Wizard")
        self.setMinimumWidth(460)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 20, 20, 20)
        layout.setSpacing(12)

        heading = QLabel("Welcome to School ERP v1.0", self)
        heading.setStyleSheet("font-size: 18px; font-weight: 700;")
        sub = QLabel("Configure your school name and active academic session to get started.", self)
        sub.setWordWrap(True)
        layout.addWidget(heading)
        layout.addWidget(sub)

        self.message_bar = MessageBar(self)
        layout.addWidget(self.message_bar)

        self._form = FormBuilder(
            [
                FieldSpec("school_name", "School Name", required=True, default=ctx.config.school_name),
                FieldSpec("academic_year", "Academic Year", required=True, default="2026-27"),
                FieldSpec("start_date", "Session Start (YYYY-MM-DD)", required=True, default="2026-04-01"),
                FieldSpec("end_date", "Session End (YYYY-MM-DD)", required=True, default="2027-03-31"),
            ],
            parent=self,
        )
        layout.addWidget(self._form)

        row = QHBoxLayout()
        row.addStretch(1)
        skip_btn = QPushButton("Skip for Now", self)
        skip_btn.setProperty("secondary", True)
        save_btn = QPushButton("Complete Setup", self)
        skip_btn.clicked.connect(self.reject)
        save_btn.clicked.connect(self._on_finish)
        row.addWidget(skip_btn)
        row.addWidget(save_btn)
        layout.addLayout(row)

    def _on_finish(self) -> None:
        self.message_bar.clear_message()
        actor = self.ctx.session.current_user() if self.ctx.session else None
        try:
            vals = self._form.values()
            self._settings.set(actor, key="school_name", value=str(vals["school_name"]))
            if not self._academics.list_academic_years():
                self._academics.create_academic_year(
                    actor,
                    name=str(vals["academic_year"]),
                    start_date=str(vals["start_date"]),
                    end_date=str(vals["end_date"]),
                    is_current=True,
                )
        except AppError as exc:
            self.message_bar.show_error(exc.message)
            return
        self.accept()
