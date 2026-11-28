"""Grid view for entering theory and practical marks per section and subject."""

from __future__ import annotations

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (
    QComboBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QWidget,
)

from core.context import AppContext
from core.permissions import Perm
from models.enrollment import EnrollmentRow
from models.mark import MarkEntry
from services.academic_setup_service import AcademicSetupService
from services.enrollment_service import EnrollmentService
from services.exam_service import ExamService
from ui.views.base_view import BaseView


class MarksEntryView(BaseView):
    """Lets teachers enter theory/practical marks for a section in one batch save."""

    view_title = "Marks Entry"
    breadcrumb = "Exams / Marks Entry"
    required_perm = Perm.MARKS_ENTER

    def __init__(self, ctx: AppContext, parent: QWidget | None = None) -> None:
        super().__init__(ctx, parent)
        self._academics = AcademicSetupService(ctx.db_factory, ctx.bus)
        self._enrollments = EnrollmentService(ctx.db_factory, ctx.bus)
        self._exams = ExamService(ctx.db_factory, ctx.bus)
        self._roster: list[EnrollmentRow] = []

        save_btn = QPushButton("Save Marks", self)
        save_btn.clicked.connect(self._on_save)
        self.toolbar_layout.addWidget(save_btn)

        controls = QHBoxLayout()
        controls.addWidget(QLabel("Exam:", self))
        self._exam_combo = QComboBox(self)
        controls.addWidget(self._exam_combo)

        controls.addWidget(QLabel("Section:", self))
        self._section_combo = QComboBox(self)
        controls.addWidget(self._section_combo)

        controls.addWidget(QLabel("Subject:", self))
        self._subject_combo = QComboBox(self)
        controls.addWidget(self._subject_combo)

        load_btn = QPushButton("Load Grid", self)
        load_btn.setProperty("secondary", True)
        load_btn.clicked.connect(self._on_load)
        controls.addWidget(load_btn)
        controls.addStretch(1)
        self.content_layout.addLayout(controls)

        self._table = QTableWidget(0, 5, self)
        self._table.setHorizontalHeaderLabels(["Roll", "Admission No", "Student Name", "Theory", "Practical"])
        self._table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.content_layout.addWidget(self._table, stretch=1)

    def _actor(self):
        return self.ctx.session.current_user() if self.ctx.session else None

    def refresh(self) -> None:
        ay = self._academics.get_current_year()
        self._exam_combo.clear()
        if ay is not None:
            for e in self._exams.list_exams(ay.id):
                self._exam_combo.addItem(e.name, e.id)

        self._section_combo.clear()
        for sec in self._academics.list_sections():
            self._section_combo.addItem(sec.label, (sec.id, sec.class_id))

        self._subject_combo.clear()
        for sub in self._academics.list_subjects():
            self._subject_combo.addItem(f"{sub.code} — {sub.name}", sub.id)

    def _on_load(self) -> None:
        ay = self._academics.get_current_year()
        sec_data = self._section_combo.currentData()
        if ay is None or sec_data is None:
            self.message_bar.show_info("Configure academic year, exam, and section first.")
            return
        sec_id, _class_id = sec_data
        roster = self.run_service(
            self._enrollments.roster_for_section,
            self._actor(),
            academic_year_id=ay.id,
            section_id=sec_id,
        )
        if roster is None:
            return
        self._roster = roster
        self._table.setRowCount(len(roster))
        for idx, row in enumerate(roster):
            for col, text in enumerate((str(row.roll_no or ""), row.admission_no, row.full_name, "0", "0")):
                item = QTableWidgetItem(text)
                if col < 3:
                    item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsEditable)
                self._table.setItem(idx, col, item)

    def _on_save(self) -> None:
        exam_id = self._exam_combo.currentData()
        sec_data = self._section_combo.currentData()
        subject_id = self._subject_combo.currentData()
        if not self._roster or exam_id is None or sec_data is None or subject_id is None:
            self.message_bar.show_info("Load a roster first.")
            return
        _sec_id, class_id = sec_data
        entries: list[MarkEntry] = []
        for idx, row in enumerate(self._roster):
            th = float((self._table.item(idx, 3).text() if self._table.item(idx, 3) else "0") or 0)
            pr = float((self._table.item(idx, 4).text() if self._table.item(idx, 4) else "0") or 0)
            entries.append(
                MarkEntry(
                    student_id=row.student_id,
                    subject_id=int(subject_id),
                    theory_marks=th,
                    practical_marks=pr,
                )
            )
        saved = self.run_service(
            self._exams.enter_marks_bulk,
            self._actor(),
            exam_id=int(exam_id),
            class_id=int(class_id),
            entries=entries,
        )
        if saved is not None:
            self.message_bar.show_success(f"Saved marks for {saved} students.")
