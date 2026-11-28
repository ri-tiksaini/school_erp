"""Keyboard-driven attendance marking grid (P/A/L keys + arrow navigation + All Present)."""

from __future__ import annotations

from datetime import date

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QKeyEvent
from PyQt6.QtWidgets import (
    QComboBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QWidget,
)

from core.context import AppContext
from core.permissions import Perm, can
from models.attendance import AttendanceEntry, AttendanceSheet
from services.academic_setup_service import AcademicSetupService
from services.attendance_service import AttendanceService
from ui.views.base_view import BaseView


class _KeyboardAttendanceTable(QTableWidget):
    """QTableWidget intercepting P/A/L/E keys to mark and advance to the next student row."""

    def keyPressEvent(self, event: QKeyEvent | None) -> None:
        if event is not None:
            key_map = {
                Qt.Key.Key_P: "P",
                Qt.Key.Key_A: "A",
                Qt.Key.Key_L: "L",
                Qt.Key.Key_E: "E",
            }
            status = key_map.get(event.key())
            if status is not None and self.currentRow() >= 0:
                row = self.currentRow()
                item = self.item(row, 3)
                if item is not None:
                    item.setText(status)
                if row + 1 < self.rowCount():
                    self.setCurrentCell(row + 1, 3)
                return
        super().keyPressEvent(event)


class AttendanceMarkView(BaseView):
    """Fast keyboard-first daily attendance screen."""

    view_title = "Mark Attendance"
    breadcrumb = "Attendance / Daily Register"
    required_perm = Perm.ATTENDANCE_MARK

    def __init__(self, ctx: AppContext, parent: QWidget | None = None) -> None:
        super().__init__(ctx, parent)
        self._academics = AcademicSetupService(ctx.db_factory, ctx.bus)
        self._attendance = AttendanceService(ctx.db_factory, ctx.bus)
        self._current_sheet: AttendanceSheet | None = None

        all_p_btn = QPushButton("Mark All Present", self)
        all_p_btn.setProperty("secondary", True)
        all_p_btn.clicked.connect(self._on_mark_all_present)

        save_btn = QPushButton("Save Attendance", self)
        save_btn.clicked.connect(self._on_save)

        self.toolbar_layout.addWidget(all_p_btn)
        self.toolbar_layout.addWidget(save_btn)

        if can(self._actor(), Perm.ATTENDANCE_LOCK):
            lock_btn = QPushButton("Lock Day", self)
            lock_btn.setProperty("secondary", True)
            lock_btn.clicked.connect(self._on_lock_day)
            self.toolbar_layout.addWidget(lock_btn)

        controls = QHBoxLayout()
        controls.addWidget(QLabel("Section:", self))
        self._section_combo = QComboBox(self)
        controls.addWidget(self._section_combo)

        controls.addWidget(QLabel("Date (YYYY-MM-DD):", self))
        self._date_input = QLineEdit(date.today().isoformat(), self)
        self._date_input.setFixedWidth(130)
        controls.addWidget(self._date_input)

        load_btn = QPushButton("Load Roster", self)
        load_btn.setProperty("secondary", True)
        load_btn.clicked.connect(self._on_load_sheet)
        controls.addWidget(load_btn)
        controls.addStretch(1)
        self.content_layout.addLayout(controls)

        hint = QLabel("Tip: Click any row and press P (Present), A (Absent), L (Late), or E (Excused) to mark & jump to the next student.", self)
        hint.setStyleSheet("color: #64748b; font-size: 12px;")
        self.content_layout.addWidget(hint)

        self._table = _KeyboardAttendanceTable(0, 5, self)
        self._table.setHorizontalHeaderLabels(["Roll", "Admission No", "Student Name", "Status (P/A/L/E)", "Remarks"])
        self._table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self._table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.content_layout.addWidget(self._table, stretch=1)

    def _actor(self):
        return self.ctx.session.current_user() if self.ctx.session else None

    def refresh(self) -> None:
        """Populate section selector from AcademicSetupService."""
        self._section_combo.clear()
        for sec in self._academics.list_sections():
            self._section_combo.addItem(sec.label, sec.id)

    def _on_load_sheet(self) -> None:
        ay = self._academics.get_current_year()
        sec_id = self._section_combo.currentData()
        if ay is None or sec_id is None:
            self.message_bar.show_info("Configure an academic year and section first.")
            return
        sheet = self.run_service(
            self._attendance.sheet_for,
            self._actor(),
            academic_year_id=ay.id,
            section_id=int(sec_id),
            att_date=self._date_input.text().strip(),
        )
        if sheet is None:
            return
        self._current_sheet = sheet
        self._table.setRowCount(len(sheet.rows))
        for idx, row in enumerate(sheet.rows):
            for col, text in enumerate(
                (str(row.roll_no or ""), row.admission_no, row.full_name, row.status, row.remarks)
            ):
                item = QTableWidgetItem(text)
                if col < 3:
                    item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsEditable)
                self._table.setItem(idx, col, item)
        if sheet.is_locked:
            self.message_bar.show_info(f"Date {sheet.att_date} is locked (admin override required).")

    def _on_mark_all_present(self) -> None:
        for row in range(self._table.rowCount()):
            item = self._table.item(row, 3)
            if item is not None:
                item.setText("P")

    def _on_save(self) -> None:
        if self._current_sheet is None or not self._current_sheet.rows:
            self.message_bar.show_info("Load a section roster first.")
            return
        entries: list[AttendanceEntry] = []
        for idx, row in enumerate(self._current_sheet.rows):
            st_item = self._table.item(idx, 3)
            rem_item = self._table.item(idx, 4)
            entries.append(
                AttendanceEntry(
                    student_id=row.student_id,
                    status=(st_item.text().strip().upper() if st_item else "P") or "P",
                    remarks=rem_item.text().strip() if rem_item else "",
                )
            )
        saved = self.run_service(
            self._attendance.mark_bulk,
            self._actor(),
            academic_year_id=self._current_sheet.academic_year_id,
            section_id=self._current_sheet.section_id,
            att_date=self._current_sheet.att_date,
            entries=entries,
        )
        if saved is not None:
            self.message_bar.show_success(f"Saved attendance for {saved} students.")

    def _on_lock_day(self) -> None:
        att_date = self._date_input.text().strip()
        self.run_service(self._attendance.lock_day, self._actor(), att_date)
        if not self.message_bar.isVisible():
            self.message_bar.show_success(f"Locked attendance date {att_date}.")
