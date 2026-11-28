"""School settings and in-app LAN Server Hosting toggle screen."""

from __future__ import annotations

from PyQt6.QtWidgets import (
    QApplication,
    QCheckBox,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from config.settings import save_config_overrides
from core.context import AppContext
from core.permissions import Perm
from server.lan_db_bridge import detect_lan_ip
from services.settings_service import SettingsService
from ui.views.base_view import BaseView
from ui.widgets.form_builder import FieldSpec, FormBuilder


class SettingsView(BaseView):
    view_title = "Settings"
    breadcrumb = "Administration / Settings"
    required_perm = Perm.SETTINGS_MANAGE

    def __init__(self, ctx: AppContext, parent: QWidget | None = None) -> None:
        super().__init__(ctx, parent)
        self._settings = SettingsService(ctx.db_factory, ctx.bus)

        save_btn = QPushButton("Save Settings", self)
        save_btn.clicked.connect(self._on_save)
        self.toolbar_layout.addWidget(save_btn)

        self._form = FormBuilder(
            [
                FieldSpec("school_name", "School Name", required=True, default=ctx.config.school_name),
                FieldSpec("idle_timeout_minutes", "Idle Auto-Lock (minutes)", kind="int", default=ctx.config.idle_timeout_minutes),
                FieldSpec("backup_retention_days", "Backup Retention (days)", kind="int", default=90),
            ],
            parent=self,
        )
        self.content_layout.addWidget(self._form)

        # In-app LAN Server Hosting toggle card (no terminal needed for school admins)
        lan_group = QGroupBox("LAN Server (Share Across Office PCs)", self)
        lan_layout = QVBoxLayout(lan_group)
        lan_layout.setSpacing(10)

        lan_info = QLabel(
            "Turn on LAN Server on the main office PC so other school PCs can sign in from the "
            "starting Sign In window using the LAN IP address below.",
            lan_group,
        )
        lan_info.setWordWrap(True)
        lan_info.setStyleSheet("color: #64748b;")
        lan_layout.addWidget(lan_info)

        lan_form = QFormLayout()
        self._lan_autostart = QCheckBox("Auto-start LAN server whenever School ERP opens", lan_group)
        self._lan_autostart.setChecked(ctx.config.lan_server_enabled)

        self._lan_port = QSpinBox(lan_group)
        self._lan_port.setRange(1024, 65535)
        self._lan_port.setValue(ctx.config.lan_server_port)

        self._lan_status = QLabel("", lan_group)
        self._lan_status.setStyleSheet("font-weight: 600;")

        url_row_widget = QWidget(lan_group)
        url_row = QHBoxLayout(url_row_widget)
        url_row.setContentsMargins(0, 0, 0, 0)
        url_row.setSpacing(6)
        self._lan_url_box = QLineEdit(url_row_widget)
        self._lan_url_box.setReadOnly(True)
        copy_btn = QPushButton("Copy Address", url_row_widget)
        copy_btn.setProperty("secondary", True)
        copy_btn.clicked.connect(self._on_copy_lan_url)
        url_row.addWidget(self._lan_url_box, stretch=1)
        url_row.addWidget(copy_btn)

        lan_form.addRow("", self._lan_autostart)
        lan_form.addRow("LAN Port:", self._lan_port)
        lan_form.addRow("Status:", self._lan_status)
        lan_form.addRow("Shareable LAN Address:", url_row_widget)
        lan_layout.addLayout(lan_form)

        lan_btn_row = QHBoxLayout()
        self._lan_toggle_btn = QPushButton("Start LAN Server", lan_group)
        self._lan_toggle_btn.clicked.connect(self._on_toggle_lan_server)
        lan_btn_row.addWidget(self._lan_toggle_btn)
        lan_btn_row.addStretch(1)
        lan_layout.addLayout(lan_btn_row)

        if ctx.remote_server_url:
            self._lan_toggle_btn.setEnabled(False)
            self._lan_autostart.setEnabled(False)
            self._lan_port.setEnabled(False)
            self._lan_status.setText(f"Connected as LAN client to {ctx.remote_server_url}")

        self.content_layout.addWidget(lan_group)
        self.content_layout.addStretch(1)
        self._refresh_lan_status()

    def _actor(self):
        return self.ctx.session.current_user() if self.ctx.session else None

    def _refresh_lan_status(self) -> None:
        mgr = self.ctx.lan_manager
        port = self._lan_port.value()
        if self.ctx.remote_server_url:
            self._lan_url_box.setText(self.ctx.remote_server_url)
            return
        if mgr is not None and mgr.is_running:
            self._lan_status.setText("Running (accepting authorized LAN logins)")
            self._lan_status.setStyleSheet("font-weight: 600; color: #15803d;")
            self._lan_url_box.setText(mgr.lan_url)
            self._lan_toggle_btn.setText("Stop LAN Server")
            self._lan_port.setEnabled(False)
        else:
            self._lan_status.setText("Stopped (local PC only)")
            self._lan_status.setStyleSheet("font-weight: 600; color: #64748b;")
            self._lan_url_box.setText(f"http://{detect_lan_ip()}:{port}")
            self._lan_toggle_btn.setText("Start LAN Server")
            self._lan_port.setEnabled(True)

    def _on_copy_lan_url(self) -> None:
        cb = QApplication.clipboard()
        if cb is not None:
            cb.setText(self._lan_url_box.text())
            self.message_bar.show_success(f"Copied {self._lan_url_box.text()} to clipboard.")

    def _on_toggle_lan_server(self) -> None:
        self.message_bar.clear_message()
        mgr = self.ctx.lan_manager
        if mgr is None:
            self.message_bar.show_error("LAN Server manager is not available in this session.")
            return
        port = int(self._lan_port.value())
        try:
            if mgr.is_running:
                mgr.stop()
                save_config_overrides(
                    self.ctx.config.data_dir,
                    {"lan_server_enabled": self._lan_autostart.isChecked(), "lan_server_port": port},
                )
                self.message_bar.show_info("LAN Server stopped.")
            else:
                url = mgr.start(host="0.0.0.0", port=port)
                save_config_overrides(
                    self.ctx.config.data_dir,
                    {"lan_server_enabled": self._lan_autostart.isChecked(), "lan_server_port": port},
                )
                self.message_bar.show_success(
                    f"LAN Server started at {url}. Other PCs can now sign in using this address."
                )
        except Exception as exc:
            self.message_bar.show_error(f"Could not toggle LAN Server on port {port}: {exc}")
        self._refresh_lan_status()

    def _on_save(self) -> None:
        vals = self.run_service(self._form.values)
        if vals is None:
            return
        for key, value in vals.items():
            self.run_service(self._settings.set, self._actor(), key=key, value=value)
        save_config_overrides(
            self.ctx.config.data_dir,
            {
                "school_name": str(vals["school_name"]),
                "idle_timeout_minutes": int(vals["idle_timeout_minutes"]),
                "lan_server_enabled": self._lan_autostart.isChecked(),
                "lan_server_port": int(self._lan_port.value()),
            },
        )
        if not self.message_bar.isVisible():
            self.message_bar.show_success("Settings saved and audited.")
        self._refresh_lan_status()

    def refresh(self) -> None:
        self._refresh_lan_status()
