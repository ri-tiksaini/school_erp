"""Encrypted backup creation, USB export, verification, and restore screen."""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

from PyQt6.QtWidgets import QFileDialog, QInputDialog, QPushButton, QWidget

from core.context import AppContext
from core.permissions import Perm
from services.backup_service import BackupService
from ui.views.base_view import BaseView
from ui.widgets.confirm_dialog import confirm_action
from ui.widgets.data_table import DataTable
from ui.widgets.table_model import ColumnSpec


class BackupView(BaseView):
    view_title = "Backup & Restore"
    breadcrumb = "Administration / Backups"
    required_perm = Perm.BACKUP_RUN

    def __init__(self, ctx: AppContext, parent: QWidget | None = None) -> None:
        super().__init__(ctx, parent)
        self._backups = BackupService(
            ctx.db_factory,
            files_dir=ctx.config.files_dir,
            backups_dir=ctx.config.backups_dir,
            bus=ctx.bus,
        )
        self._selected_path: Path | None = None

        create_btn = QPushButton("+ Create Encrypted Backup", self)
        usb_btn = QPushButton("Copy to USB...", self)
        usb_btn.setProperty("secondary", True)
        verify_btn = QPushButton("Verify Selected", self)
        verify_btn.setProperty("secondary", True)
        del_btn = QPushButton("Delete Selected", self)
        del_btn.setProperty("danger", True)
        del_btn.clicked.connect(self._on_delete)
        self.toolbar_layout.addWidget(del_btn)
        restore_btn = QPushButton("Restore from File...", self)
        restore_btn.setProperty("secondary", True)

        create_btn.clicked.connect(self._on_create)
        usb_btn.clicked.connect(self._on_usb)
        verify_btn.clicked.connect(self._on_verify)
        restore_btn.clicked.connect(self._on_restore)

        for btn in (create_btn, usb_btn, verify_btn, restore_btn):
            self.toolbar_layout.addWidget(btn)

        self._table = DataTable(
            (
                ColumnSpec("filename", "Backup Archive"),
                ColumnSpec("size_kb", "Size (KB)", alignment="right"),
                ColumnSpec("modified", "Created (UTC)"),
            ),
            page_size=25,
            empty_title="No local encrypted backups yet",
            parent=self,
        )
        self._table.row_selected.connect(lambda r: setattr(self, "_selected_path", Path(r["path"])))
        self.content_layout.addWidget(self._table, stretch=1)

    def _actor(self):
        return self.ctx.session.current_user() if self.ctx.session else None

    def refresh(self) -> None:
        files = self._backups.list_backups()
        self._table.set_rows(
            [
                {
                    "path": str(p),
                    "filename": p.name,
                    "size_kb": f"{p.stat().st_size / 1024:.1f}",
                    "modified": datetime.fromtimestamp(p.stat().st_mtime, tz=timezone.utc).strftime(
                        "%Y-%m-%d %H:%M UTC"
                    ),
                }
                for p in files
            ]
        )

    def _on_create(self) -> None:
        res = self.run_service(self._backups.run_full, self._actor(), label="manual")
        if res is not None:
            self.message_bar.show_success(f"Encrypted backup created: {res.path.name}")
            self.refresh()

    def _on_usb(self) -> None:
        if self._selected_path is None:
            self.message_bar.show_info("Select a backup row first.")
            return
        usb_dir = QFileDialog.getExistingDirectory(self, "Select USB / External Backup Folder")
        if not usb_dir:
            return
        dst = self.run_service(
            self._backups.export_to_external,
            self._actor(),
            backup_path=self._selected_path,
            usb_dir=Path(usb_dir),
        )
        if dst is not None:
            self.message_bar.show_success(f"Copied and verified on external drive: {dst}")

    def _on_verify(self) -> None:
        if self._selected_path is None:
            self.message_bar.show_info("Select a backup row first.")
            return
        ok = self._backups.verify(self._selected_path)
        if ok:
            self.message_bar.show_success(f"Integrity check PASSED for {self._selected_path.name}.")
        else:
            self.message_bar.show_error(f"Integrity check FAILED for {self._selected_path.name}.")

    def _on_restore(self) -> None:
        file_str, _ = QFileDialog.getOpenFileName(
            self, "Select Encrypted Backup", str(self.ctx.config.backups_dir), "Backups (*.erpbackup)"
        )
        if not file_str:
            return
        token, ok = QInputDialog.getText(
            self,
            "Confirm Restore",
            "A safety backup will be created first. Type RESTORE to replace the live database:",
        )
        if not ok:
            return
        self.run_service(
            self._backups.restore, self._actor(), backup_path=Path(file_str), confirm_token=token
        )
        if not self.message_bar.isVisible():
            self.message_bar.show_success("Database and files restored cleanly. Restart recommended.")
            self.refresh()

    def _on_delete(self) -> None:
        row = self._table.selected_row()
        if not row:
            self.message_bar.show_info("Select a backup file to delete.")
            return
        fname = str(row["filename"])
        if not confirm_action(
            self,
            title="Delete Backup",
            message=f"Permanently delete backup file '{fname}'?",
            confirm_label="Delete",
        ):
            return
        self.run_service(self._backups.delete_backup, self._actor(), fname)
        if not self.message_bar.isVisible():
            self.message_bar.show_success(f"Deleted backup '{fname}'.")
            self.refresh()
