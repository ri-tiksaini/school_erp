"""Weekly Mon-Sat timetable grid screen with clash detection and PDF export."""

from __future__ import annotations

from PyQt6.QtWidgets import (
    QInputDialog,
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
from models.timetable import DAY_NAMES, TimetableSlot
from printing.builders.timetable_pdf import build_timetable_pdf
from services.academic_setup_service import AcademicSetupService
from services.timetable_service import TimetableService
from ui.views.base_view import BaseView


class TimetableView(BaseView):
    """Displays weekly section timetables and exports landscape ReportLab timetable PDFs."""

    view_title = "Timetable"
    breadcrumb = "Academics / Timetable"
    required_perm = Perm.DASHBOARD_VIEW

    def __init__(self, ctx: AppContext, parent: QWidget | None = None) -> None:
        super().__init__(ctx, parent)
        self._academics = AcademicSetupService(ctx.db_factory, ctx.bus)
        self._tt = TimetableService(ctx.db_factory, ctx.bus)
        self._slots: list[TimetableSlot] = []

        assign_btn = QPushButton("+ Assign Slot", self)
        assign_btn.clicked.connect(self._on_assign_slot)
        rem_btn = QPushButton("Remove Slot", self)
        rem_btn.setProperty("danger", True)
        rem_btn.clicked.connect(self._on_remove_slot)
        self.toolbar_layout.addWidget(assign_btn)
        self.toolbar_layout.addWidget(rem_btn)
        export_btn = QPushButton("Export Timetable PDF", self)
        export_btn.clicked.connect(self._on_export_pdf)
        self.toolbar_layout.addWidget(export_btn)

        controls = QHBoxLayout()
        controls.addWidget(QLabel("Section:", self))
        self._section_combo = QComboBox(self)
        controls.addWidget(self._section_combo)
        load_btn = QPushButton("Load Grid", self)
        load_btn.setProperty("secondary", True)
        load_btn.clicked.connect(self._on_load)
        controls.addWidget(load_btn)
        controls.addStretch(1)
        self.content_layout.addLayout(controls)

        self._table = QTableWidget(6, 9, self)
        self._table.setHorizontalHeaderLabels(["Day"] + [f"P{p}" for p in range(1, 9)])
        self._table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self._table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.content_layout.addWidget(self._table, stretch=1)

    def _actor(self):
        return self.ctx.session.current_user() if self.ctx.session else None

    def refresh(self) -> None:
        self._section_combo.clear()
        for sec in self._academics.list_sections():
            self._section_combo.addItem(sec.label, sec.id)

    def _on_load(self) -> None:
        ay = self._academics.get_current_year()
        sec_id = self._section_combo.currentData()
        if ay is None or sec_id is None:
            self.message_bar.show_info("Configure an academic year and section first.")
            return
        slots = self.run_service(
            self._tt.section_timetable,
            self._actor(),
            academic_year_id=ay.id,
            section_id=int(sec_id),
        )
        if slots is None:
            return
        self._slots = slots
        slot_map = {(s.day_of_week, s.period_no): s for s in slots}
        for day_num in range(1, 7):
            self._table.setItem(day_num - 1, 0, QTableWidgetItem(DAY_NAMES[day_num]))
            for p in range(1, 9):
                slot = slot_map.get((day_num, p))
                text = f"{slot.subject_code} ({slot.teacher_name})" if slot else "—"
                self._table.setItem(day_num - 1, p, QTableWidgetItem(text))

    def _on_export_pdf(self) -> None:
        sec_label = self._section_combo.currentText() or "Section"
        out_path = self.ctx.config.exports_dir / f"timetable_{sec_label.replace(' ', '_')}.pdf"
        user = self._actor()
        build_timetable_pdf(
            out_path,
            school_name=self.ctx.config.school_name,
            title=f"Class Timetable — {sec_label}",
            slots=self._slots,
            generated_by=user.username if user else "",
        )
        self.message_bar.show_success(f"Exported timetable PDF to {out_path}")

    def _on_assign_slot(self) -> None:
        sec_id = self._section_combo.currentData()
        if sec_id is None:
            self.message_bar.show_info("Select a section first.")
            return
        subjects = self.run_service(self._academics.list_subjects)
        if not subjects:
            self.message_bar.show_info("Add subjects first.")
            return
        s_choices = [f"{s.code} — {s.name}" for s in subjects]
        s_pick, ok = QInputDialog.getItem(self, "Assign Slot", "Subject:", s_choices, 0, False)
        if not ok:
            return
        subj = subjects[s_choices.index(s_pick)]
        day_idx, ok2 = QInputDialog.getInt(self, "Day", "Day of week (1=Mon .. 6=Sat):", 1, 1, 6)
        if not ok2:
            return
        period_no, ok3 = QInputDialog.getInt(self, "Period", "Period number (1..8):", 1, 1, 8)
        if not ok3:
            return
        room, ok4 = QInputDialog.getText(self, "Room", "Room number:", text="Room-101")
        if not ok4:
            return
        slot = self.run_service(
            self._tt.assign_slot,
            self._actor(),
            section_id=int(sec_id),
            day_of_week=day_idx,
            period_no=period_no,
            subject_id=subj.id,
            teacher_id=None,
            room=room,
        )
        if slot is not None:
            self.message_bar.show_success("Timetable slot assigned.")
            self._on_load()

    def _on_remove_slot(self) -> None:
        if not self._slots:
            self.message_bar.show_info("Load a timetable with slots first.")
            return
        choices = [f"ID {s.id} | Day {s.day_of_week} P{s.period_no} | {s.subject_name} ({s.room})" for s in self._slots]
        pick, ok = QInputDialog.getItem(self, "Remove Slot", "Select slot to remove:", choices, 0, False)
        if not ok:
            return
        slot = self._slots[choices.index(pick)]
        self.run_service(self._tt.remove_slot, self._actor(), slot.id)
        if not self.message_bar.isVisible():
            self.message_bar.show_success("Timetable slot removed.")
            self._on_load()
