"""Main desktop shell with resizable sidebar, full-screen toggle (F11), Ctrl+K quick lookup, password change, and auto-backup."""

from __future__ import annotations

from PyQt6.QtCore import Qt, QTimer, pyqtSignal
from PyQt6.QtGui import QCloseEvent
from PyQt6.QtWidgets import (
    QApplication,
    QDialog,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QMainWindow,
    QPushButton,
    QSplitter,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from core.context import AppContext
from core.permissions import Perm, can
from models.search import SearchHit
from services.backup_service import BackupService
from services.staff_service import StaffService
from services.student_service import StudentService
from ui.dialogs.about_dialog import AboutDialog
from ui.dialogs.change_password_dialog import ChangePasswordDialog
from ui.dialogs.quick_lookup_dialog import QuickLookupDialog
from ui.navigation import NavItem, visible_nav_items
from ui.theme import apply_theme
from ui.views.base_view import BaseView
from ui.views.staff_profile_view import StaffProfileDialog
from ui.views.student_profile_view import StudentProfileDialog
from ui.widgets.keyboard_shortcuts import register_global_shortcuts


class AppWindow(QMainWindow):
    """Primary authenticated desktop window caching views lazily on first visit."""

    logout_requested = pyqtSignal(str)

    def __init__(self, ctx: AppContext, *, current_theme: str = "light") -> None:
        super().__init__()
        self.ctx = ctx
        self._current_theme = current_theme
        self._nav_items: list[NavItem] = []
        self._view_cache: dict[str, BaseView] = {}
        self._logging_out = False

        user = ctx.session.current_user() if ctx.session else None
        self.setWindowTitle(f"{ctx.config.app_name} v{ctx.config.app_version} — {ctx.config.school_name}")
        self.setMinimumSize(800, 540)
        self.resize(1280, 780)

        splitter = QSplitter(Qt.Orientation.Horizontal, self)
        splitter.setChildrenCollapsible(False)

        left_panel = QWidget(splitter)
        left_panel.setMinimumWidth(175)
        left_panel.setMaximumWidth(280)
        left_layout = QVBoxLayout(left_panel)
        left_layout.setContentsMargins(0, 0, 0, 0)
        left_layout.setSpacing(0)

        self._sidebar = QListWidget(left_panel)
        self._sidebar.setObjectName("Sidebar")
        self._nav_items = visible_nav_items(user)
        for item in self._nav_items:
            self._sidebar.addItem(item.label)
        self._sidebar.currentRowChanged.connect(self._on_nav_changed)
        left_layout.addWidget(self._sidebar, stretch=1)

        right_panel = QWidget(splitter)
        right_layout = QVBoxLayout(right_panel)
        right_layout.setContentsMargins(0, 0, 0, 0)
        right_layout.setSpacing(0)

        top_bar = QWidget(right_panel)
        top_layout = QHBoxLayout(top_bar)
        top_layout.setContentsMargins(12, 8, 12, 8)
        top_layout.setSpacing(6)

        user_label_text = (
            f"{user.full_name} ({user.role_name})" if user is not None else "Not signed in"
        )
        self._user_label = QLabel(user_label_text, top_bar)
        self._user_label.setStyleSheet("font-weight: 600;")

        self._lookup_btn = QPushButton("Lookup (Ctrl+K)", top_bar)
        self._lookup_btn.setProperty("secondary", True)
        self._lookup_btn.clicked.connect(self._on_quick_lookup)
        self._lookup_btn.setVisible(can(user, Perm.SEARCH_QUICK))

        self._change_pw_btn = QPushButton("Change Password", top_bar)
        self._change_pw_btn.setProperty("secondary", True)
        self._change_pw_btn.clicked.connect(self._on_change_password)

        self._fullscreen_btn = QPushButton("Full Screen (F11)", top_bar)
        self._fullscreen_btn.setProperty("secondary", True)
        self._fullscreen_btn.clicked.connect(self._on_toggle_fullscreen)

        self._help_btn = QPushButton("About", top_bar)
        self._help_btn.setProperty("secondary", True)
        self._help_btn.clicked.connect(lambda: AboutDialog(self.ctx, self).exec())

        self._theme_btn = QPushButton(
            "Dark" if current_theme == "light" else "Light", top_bar
        )
        self._theme_btn.setProperty("secondary", True)
        self._theme_btn.clicked.connect(self._on_toggle_theme)

        self._logout_btn = QPushButton("Sign Out", top_bar)
        self._logout_btn.setProperty("secondary", True)
        self._logout_btn.clicked.connect(self._on_logout)

        top_layout.addWidget(self._user_label, stretch=1)
        top_layout.addWidget(self._lookup_btn)
        top_layout.addWidget(self._change_pw_btn)
        top_layout.addWidget(self._fullscreen_btn)
        top_layout.addWidget(self._help_btn)
        top_layout.addWidget(self._theme_btn)
        top_layout.addWidget(self._logout_btn)

        self._stack = QStackedWidget(right_panel)
        right_layout.addWidget(top_bar)
        right_layout.addWidget(self._stack, stretch=1)

        splitter.addWidget(left_panel)
        splitter.addWidget(right_panel)
        splitter.setSizes([220, 1060])
        self.setCentralWidget(splitter)
        self._update_status_bar()

        self._shortcuts = register_global_shortcuts(
            self,
            on_quick_lookup=self._on_quick_lookup,
            on_refresh=self._on_refresh_current_view,
            on_toggle_fullscreen=self._on_toggle_fullscreen,
        )

        self._idle_timer = QTimer(self)
        self._idle_timer.setInterval(30_000)
        self._idle_timer.timeout.connect(self._check_idle_timeout)
        self._idle_timer.start()

        if self._nav_items:
            self._sidebar.setCurrentRow(0)

    def _update_status_bar(self) -> None:
        user = self.ctx.session.current_user() if self.ctx.session else None
        if self.ctx.remote_server_url:
            conn_info = f"LAN Client: {self.ctx.remote_server_url}"
        elif self.ctx.lan_manager is not None and self.ctx.lan_manager.is_running:
            conn_info = f"Local DB (WAL) | LAN Hosting: {self.ctx.lan_manager.lan_url}"
        else:
            conn_info = f"DB: {self.ctx.config.db_path.name} (WAL)"
        self.statusBar().showMessage(
            f"Signed in as {user.username if user else 'none'} | {conn_info} | Ctrl+K: Lookup | F5: Refresh | F11: Full Screen"
        )

    def _on_nav_changed(self, row: int) -> None:
        if row < 0 or row >= len(self._nav_items):
            return
        if self.ctx.session is not None:
            self.ctx.session.touch()

        item = self._nav_items[row]
        view = self._view_cache.get(item.key)
        if view is None:
            view = item.view_factory(self.ctx)
            self._view_cache[item.key] = view
            self._stack.addWidget(view)

        self._stack.setCurrentWidget(view)
        view.on_show()
        self._update_status_bar()

    def _on_refresh_current_view(self) -> None:
        current = self._stack.currentWidget()
        if isinstance(current, BaseView):
            current.refresh()
        self._update_status_bar()

    def _on_toggle_fullscreen(self) -> None:
        if self.isFullScreen():
            self.showMaximized()
            self._fullscreen_btn.setText("Full Screen (F11)")
        else:
            self.showFullScreen()
            self._fullscreen_btn.setText("Exit Full Screen (F11)")

    def _on_change_password(self) -> None:
        ChangePasswordDialog(self.ctx, self).exec()

    def _on_quick_lookup(self) -> None:
        user = self.ctx.session.current_user() if self.ctx.session else None
        if not can(user, Perm.SEARCH_QUICK):
            return
        dlg = QuickLookupDialog(self.ctx, self)
        if dlg.exec() == QDialog.DialogCode.Accepted and dlg.selected_hit is not None:
            self._open_search_hit(dlg.selected_hit)

    def _open_search_hit(self, hit: SearchHit) -> None:
        if hit.entity_type == "student":
            svc = StudentService(
                self.ctx.db_factory, files_dir=self.ctx.config.files_dir, bus=self.ctx.bus
            )
            StudentProfileDialog(self.ctx, hit.entity_id, student_service=svc, parent=self).exec()
        elif hit.entity_type == "staff":
            svc = StaffService(
                self.ctx.db_factory, files_dir=self.ctx.config.files_dir, bus=self.ctx.bus
            )
            StaffProfileDialog(self.ctx, hit.entity_id, staff_service=svc, parent=self).exec()

    def _on_toggle_theme(self) -> None:
        app = QApplication.instance()
        if app is None:
            return
        next_theme = "dark" if self._current_theme == "light" else "light"
        self._current_theme = apply_theme(app, next_theme)
        self._theme_btn.setText("Dark" if self._current_theme == "light" else "Light")

    def _check_idle_timeout(self) -> None:
        if self.ctx.session is not None and self.ctx.session.is_expired():
            self._idle_timer.stop()
            self._logging_out = True
            self.ctx.session.clear()
            self.logout_requested.emit("Session locked due to inactivity. Please sign in again.")
            self.close()

    def _on_logout(self) -> None:
        self._idle_timer.stop()
        self._logging_out = True
        if self.ctx.session is not None:
            self.ctx.session.clear()
        self.logout_requested.emit("You have been signed out.")
        self.close()

    def closeEvent(self, event: QCloseEvent | None) -> None:
        """Trigger automatic catch-up encrypted backup and stop embedded LAN server on app exit."""
        if not self._logging_out:
            if not self.ctx.remote_server_url:
                try:
                    BackupService(
                        self.ctx.local_db_factory or self.ctx.db_factory,
                        files_dir=self.ctx.config.files_dir,
                        backups_dir=self.ctx.config.backups_dir,
                        bus=self.ctx.bus,
                    ).run_if_overdue(max_age_hours=24)
                except Exception:
                    pass
            if self.ctx.lan_manager is not None and self.ctx.lan_manager.is_running:
                self.ctx.lan_manager.stop()
        super().closeEvent(event)
