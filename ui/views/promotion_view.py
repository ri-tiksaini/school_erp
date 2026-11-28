"""Year-end student promotion dry-run preview, atomic execution, and 24h rollback view."""

from __future__ import annotations

from PyQt6.QtWidgets import QComboBox, QHBoxLayout, QLabel, QPushButton, QWidget

from core.context import AppContext
from core.permissions import Perm
from models.promotion import PromotionPlan
from services.academic_setup_service import AcademicSetupService
from services.promotion_service import PromotionService
from ui.views.base_view import BaseView
from ui.widgets.confirm_dialog import confirm_action
from ui.widgets.data_table import DataTable
from ui.widgets.table_model import ColumnSpec
from utils.money import format_inr


class PromotionView(BaseView):
    view_title = "Promotion & Alumni"
    breadcrumb = "Academics / Year-End Promotion"
    required_perm = Perm.PROMOTION_RUN

    def __init__(self, ctx: AppContext, parent: QWidget | None = None) -> None:
        super().__init__(ctx, parent)
        self._academics = AcademicSetupService(ctx.db_factory, ctx.bus)
        self._promo = PromotionService(ctx.db_factory, ctx.bus)
        self._plan: PromotionPlan | None = None
        self._last_batch_id: int | None = None

        exec_btn = QPushButton("Execute Promotion", self)
        rollback_btn = QPushButton("Rollback Last Batch (24h)", self)
        rollback_btn.setProperty("secondary", True)
        exec_btn.clicked.connect(self._on_execute)
        rollback_btn.clicked.connect(self._on_rollback)
        self.toolbar_layout.addWidget(exec_btn)
        self.toolbar_layout.addWidget(rollback_btn)

        controls = QHBoxLayout()
        controls.addWidget(QLabel("From Year:", self))
        self._from_combo = QComboBox(self)
        controls.addWidget(self._from_combo)
        controls.addWidget(QLabel("To Year:", self))
        self._to_combo = QComboBox(self)
        controls.addWidget(self._to_combo)

        preview_btn = QPushButton("Dry-Run Preview", self)
        preview_btn.setProperty("secondary", True)
        preview_btn.clicked.connect(self._on_preview)
        controls.addWidget(preview_btn)
        controls.addStretch(1)
        self.content_layout.addLayout(controls)

        self._table = DataTable(
            (
                ColumnSpec("admission_no", "Admission No"),
                ColumnSpec("full_name", "Student"),
                ColumnSpec("from_sec", "From"),
                ColumnSpec("action", "Action", alignment="center"),
                ColumnSpec("to_sec", "Destination"),
                ColumnSpec("carry", "Fee Carry-Forward", alignment="right"),
            ),
            page_size=50,
            empty_title="Select source and target years, then click Dry-Run Preview",
            parent=self,
        )
        self.content_layout.addWidget(self._table, stretch=1)

    def _actor(self):
        return self.ctx.session.current_user() if self.ctx.session else None

    def refresh(self) -> None:
        years = self._academics.list_academic_years()
        self._from_combo.clear()
        self._to_combo.clear()
        for y in years:
            self._from_combo.addItem(y.name, y.id)
            self._to_combo.addItem(y.name, y.id)

    def _on_preview(self) -> None:
        f_id = self._from_combo.currentData()
        t_id = self._to_combo.currentData()
        if f_id is None or t_id is None:
            return
        plan = self.run_service(
            self._promo.preview, self._actor(), from_year_id=int(f_id), to_year_id=int(t_id)
        )
        if plan is None:
            return
        self._plan = plan
        self._table.set_rows(
            [
                {
                    "admission_no": i.admission_no,
                    "full_name": i.full_name,
                    "from_sec": i.from_section_label,
                    "action": i.action,
                    "to_sec": i.to_section_label,
                    "carry": format_inr(i.carry_forward_paise),
                }
                for i in plan.items
            ]
        )
        self.message_bar.show_info(
            f"Preview: {plan.promoted_count} promoted, {plan.graduated_count} graduated, "
            f"{plan.held_back_count} held back | Carry-forward: {format_inr(plan.carry_forward_total_paise)}"
        )

    def _on_execute(self) -> None:
        if self._plan is None:
            self.message_bar.show_info("Run a dry-run preview first.")
            return
        if not confirm_action(
            self,
            title="Execute Promotion",
            message=f"Promote {len(self._plan.items)} students in one atomic transaction?",
            confirm_label="Execute",
        ):
            return
        res = self.run_service(self._promo.execute, self._actor(), self._plan)
        if res is not None:
            self._last_batch_id = res.batch_id
            self._plan = None
            self.message_bar.show_success(
                f"Promotion batch #{res.batch_id} complete ({res.promoted_count} promoted, {res.graduated_count} alumni)."
            )

    def _on_rollback(self) -> None:
        if self._last_batch_id is None:
            self.message_bar.show_info("No promotion batch executed in this session.")
            return
        self.run_service(self._promo.rollback, self._actor(), self._last_batch_id)
        if not self.message_bar.isVisible():
            self.message_bar.show_success(f"Rolled back promotion batch #{self._last_batch_id} cleanly.")
            self._last_batch_id = None
