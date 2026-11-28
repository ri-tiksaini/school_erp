"""Hand-written PyQt6 login dialog supporting both Local PC and LAN Server authorization."""

from __future__ import annotations

import json
import logging
import urllib.error
import urllib.request

from PyQt6.QtWidgets import (
    QComboBox,
    QDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from config.settings import save_config_overrides
from core.context import AppContext
from core.exceptions import AppError
from models.enums import RoleCode
from models.user import User
from server.lan_db_bridge import RemoteConnectionFactory
from services.auth_service import AuthService
from ui.widgets.message_bar import MessageBar

_logger = logging.getLogger(__name__)


def _normalize_server_url(raw: str) -> str:
    url = raw.strip().rstrip("/")
    if url and not (url.startswith("http://") or url.startswith("https://")):
        url = f"http://{url}"
    return url


class LoginWindow(QDialog):
    """Authenticates a user locally or against an Office LAN Server before opening AppWindow."""

    def __init__(
        self,
        ctx: AppContext,
        *,
        first_run_hint: str | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.ctx = ctx
        self._auth = AuthService(ctx.local_db_factory or ctx.db_factory, ctx.bus)
        self.authenticated_user: User | None = None

        self.setWindowTitle(f"{ctx.config.app_name} — Sign In")
        self.setMinimumWidth(430)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 24, 24, 24)
        layout.setSpacing(12)

        heading = QLabel(ctx.config.school_name, self)
        heading.setStyleSheet("font-size: 18px; font-weight: 700;")
        sub = QLabel("Sign in to your local database or connect to the office LAN server", self)
        sub.setStyleSheet("color: #64748b;")
        sub.setWordWrap(True)
        layout.addWidget(heading)
        layout.addWidget(sub)

        self.message_bar = MessageBar(self)
        layout.addWidget(self.message_bar)
        if first_run_hint:
            self.message_bar.show_info(first_run_hint)

        form = QFormLayout()

        self.mode_combo = QComboBox(self)
        self.mode_combo.addItem("Local PC (Offline Database)", "local")
        self.mode_combo.addItem("LAN Server (Connect via IP)", "lan")
        if ctx.config.connection_mode == "lan":
            self.mode_combo.setCurrentIndex(1)

        server_row_widget = QWidget(self)
        server_row = QHBoxLayout(server_row_widget)
        server_row.setContentsMargins(0, 0, 0, 0)
        server_row.setSpacing(6)
        self.server_url_input = QLineEdit(server_row_widget)
        self.server_url_input.setPlaceholderText("http://192.168.1.25:8765")
        self.server_url_input.setText(ctx.config.lan_server_url)
        self.test_btn = QPushButton("Test", server_row_widget)
        self.test_btn.setProperty("secondary", True)
        self.test_btn.clicked.connect(self._on_test_connection)
        server_row.addWidget(self.server_url_input, stretch=1)
        server_row.addWidget(self.test_btn)
        self._server_row_widget = server_row_widget
        self._server_label = QLabel("LAN Server IP:", self)

        self.username_input = QLineEdit(self)
        self.username_input.setPlaceholderText("Username")
        self.password_input = QLineEdit(self)
        self.password_input.setPlaceholderText("Password")
        self.password_input.setEchoMode(QLineEdit.EchoMode.Password)
        self.password_input.returnPressed.connect(self._on_login)

        form.addRow("Connection:", self.mode_combo)
        form.addRow(self._server_label, self._server_row_widget)
        form.addRow("Username:", self.username_input)
        form.addRow("Password:", self.password_input)
        layout.addLayout(form)

        self.mode_combo.currentIndexChanged.connect(self._sync_mode_visibility)
        self._sync_mode_visibility()

        btn_row = QHBoxLayout()
        btn_row.addStretch(1)
        cancel_btn = QPushButton("Exit", self)
        cancel_btn.setProperty("secondary", True)
        login_btn = QPushButton("Sign In", self)
        login_btn.setDefault(True)

        cancel_btn.clicked.connect(self.reject)
        login_btn.clicked.connect(self._on_login)
        btn_row.addWidget(cancel_btn)
        btn_row.addWidget(login_btn)
        layout.addLayout(btn_row)

    def _sync_mode_visibility(self) -> None:
        is_lan = self.mode_combo.currentData() == "lan"
        self._server_label.setVisible(is_lan)
        self._server_row_widget.setVisible(is_lan)

    def _on_test_connection(self) -> None:
        self.message_bar.clear_message()
        url = _normalize_server_url(self.server_url_input.text())
        if not url:
            self.message_bar.show_error("Enter the LAN Server address, e.g. http://192.168.1.25:8765")
            return
        self.server_url_input.setText(url)
        try:
            req = urllib.request.Request(f"{url}/health", method="GET")
            with urllib.request.urlopen(req, timeout=5.0) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            if data.get("status") == "ok":
                self.message_bar.show_success(f"Connected to School ERP LAN Server at {url}")
            else:
                self.message_bar.show_error(f"Unexpected response from {url}")
        except Exception as exc:
            self.message_bar.show_error(f"Could not reach {url}: {exc}")

    def _authenticate_lan(self, url: str, username: str, password: str) -> tuple[User, str]:
        body = json.dumps({"username": username, "password": password}).encode("utf-8")
        req = urllib.request.Request(
            f"{url}/api/auth/login",
            data=body,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=10.0) as resp:
                data = json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            raw = exc.read().decode("utf-8", errors="replace")
            try:
                msg = str(json.loads(raw).get("error", raw))
            except Exception:
                msg = raw or f"HTTP {exc.code}"
            raise RuntimeError(msg) from exc
        except urllib.error.URLError as exc:
            raise RuntimeError(f"Cannot reach LAN server at {url}: {exc.reason}") from exc

        u = data["user"]
        user = User(
            id=int(u["id"]),
            username=str(u["username"]),
            full_name=str(u.get("full_name", u["username"])),
            role_id=int(u.get("role_id", 0)),
            role_code=RoleCode(str(u.get("role_code", u["role"]))),
            role_name=str(u.get("role_name", u["role"])),
            is_active=bool(u.get("is_active", True)),
            must_change_password=bool(u.get("must_change_password", False)),
            failed_login_count=int(u.get("failed_login_count", 0)),
            assigned_section_ids=tuple(int(x) for x in u.get("assigned_section_ids", ())),
            locked_until=u.get("locked_until"),
            last_login_at=u.get("last_login_at"),
        )
        return user, str(data["access_token"])

    def _on_login(self) -> None:
        self.message_bar.clear_message()
        mode = str(self.mode_combo.currentData())

        if mode == "lan":
            url = _normalize_server_url(self.server_url_input.text())
            if not url:
                self.message_bar.show_error("Enter the LAN Server IP address first.")
                return
            self.server_url_input.setText(url)
            try:
                user, token = self._authenticate_lan(
                    url,
                    self.username_input.text(),
                    self.password_input.text(),
                )
            except Exception as exc:
                self.message_bar.show_error(str(exc))
                self.password_input.clear()
                self.password_input.setFocus()
                return

            self.ctx.db_factory = RemoteConnectionFactory(url, token)  # type: ignore[assignment]
            self.ctx.remote_server_url = url
            save_config_overrides(
                self.ctx.config.data_dir,
                {"connection_mode": "lan", "lan_server_url": url},
            )
        else:
            try:
                user = self._auth.authenticate(
                    self.username_input.text(),
                    self.password_input.text(),
                )
            except AppError as exc:
                self.message_bar.show_error(exc.message)
                self.password_input.clear()
                self.password_input.setFocus()
                return
            except Exception as exc:
                _logger.exception("Unexpected error during login")
                self.message_bar.show_error(f"Sign-in error: {exc}")
                return

            if self.ctx.local_db_factory is not None:
                self.ctx.db_factory = self.ctx.local_db_factory
            self.ctx.remote_server_url = None
            save_config_overrides(self.ctx.config.data_dir, {"connection_mode": "local"})

        if self.ctx.session is not None:
            self.ctx.session.set_user(user)
        self.authenticated_user = user
        self.accept()
