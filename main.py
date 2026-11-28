"""Application entry point for School ERP (Desktop GUI + optional Phase 16 LAN Server)."""

from __future__ import annotations

import argparse
import logging
from pathlib import Path
import sys
import traceback

from config.defaults import DEFAULT_LAN_PORT
from config.settings import load_settings
from core.context import AppContext
from core.events import EventBus
from core.session import Session
from db.engine import ConnectionFactory
from db.migrator import applied_migrations, run_migrations
from db.seed.seed_admin import (
    DEFAULT_ADMIN_PASSWORD,
    DEFAULT_ADMIN_USERNAME,
    seed_admin,
)
from server.lan_db_bridge import LanServerManager
from services.search_service import SearchService
from utils.logging_setup import setup_logging


def _resolve_runtime_base_dir() -> Path:
    """Use the executable folder when frozen by PyInstaller, else the source root."""
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent


def _install_excepthook() -> None:
    """Log uncaught exceptions and surface a dialog in GUI mode instead of silent exit."""
    logger = logging.getLogger("school_erp.crash")

    def _handle_exception(exc_type, exc_value, exc_tb) -> None:
        if issubclass(exc_type, KeyboardInterrupt):
            sys.__excepthook__(exc_type, exc_value, exc_tb)
            return
        details = "".join(traceback.format_exception(exc_type, exc_value, exc_tb))
        logger.critical("Unhandled exception:\n%s", details)
        try:
            from PyQt6.QtWidgets import QApplication, QMessageBox

            if QApplication.instance() is not None:
                QMessageBox.critical(
                    None,
                    "School ERP — Unexpected Error",
                    f"An unexpected error occurred:\n\n{exc_value}\n\nSee data/logs/app.log for details.",
                )
        except Exception:
            pass

    sys.excepthook = _handle_exception


def bootstrap(base_dir: Path | None = None) -> tuple[AppContext, list[str], bool]:
    """Initialize config, logging, SQLite WAL database, migrations, search index, and AppContext."""
    cfg = load_settings(base_dir=base_dir)
    logger = setup_logging(cfg.logs_dir, cfg.log_level)

    db_factory = ConnectionFactory(
        cfg.db_path,
        busy_timeout_ms=cfg.sqlite_busy_timeout_ms,
    )
    newly_applied = run_migrations(db_factory)
    all_applied = applied_migrations(db_factory)
    seeded_admin = seed_admin(db_factory)
    created_first_admin = seeded_admin is not None

    bus = EventBus()
    search_service = SearchService(db_factory, bus)
    search_service.attach_event_listeners(bus)
    indexed_count = search_service.reindex()

    lan_manager = LanServerManager(
        db_factory,
        files_dir=cfg.files_dir,
        bus=bus,
    )

    logger.info(
        "Database ready at %s (new migrations: %d, total: %d, seeded_admin: %s, indexed: %d)",
        cfg.db_path,
        len(newly_applied),
        len(all_applied),
        created_first_admin,
        indexed_count,
    )

    ctx = AppContext(
        config=cfg,
        db_factory=db_factory,
        bus=bus,
        session=Session(idle_timeout_minutes=cfg.idle_timeout_minutes),
        local_db_factory=db_factory,
        lan_manager=lan_manager,
    )
    return ctx, all_applied, created_first_admin


def run_gui(ctx: AppContext, *, created_first_admin: bool) -> int:
    """Run the PyQt6 login-to-shell lifecycle supporting logout, LAN mode, and idle re-authentication."""
    from PyQt6.QtWidgets import QApplication, QDialog

    from ui.app_window import AppWindow
    from ui.login_window import LoginWindow
    from ui.theme import apply_theme

    # Auto-start embedded LAN server if admin enabled it in Settings
    if ctx.config.lan_server_enabled and ctx.lan_manager is not None and not ctx.lan_manager.is_running:
        try:
            url = ctx.lan_manager.start(host="0.0.0.0", port=ctx.config.lan_server_port)
            logging.getLogger("school_erp").info("Auto-started embedded LAN server at %s", url)
        except Exception as exc:
            logging.getLogger("school_erp").warning("Could not auto-start LAN server: %s", exc)

    app = QApplication(sys.argv)
    current_theme = apply_theme(app, "light")

    banner_hint: str | None = (
        f"First run: default admin created ({DEFAULT_ADMIN_USERNAME} / {DEFAULT_ADMIN_PASSWORD}). "
        "Change this password after signing in."
        if created_first_admin
        else None
    )

    while True:
        app.setQuitOnLastWindowClosed(False)
        login = LoginWindow(ctx, first_run_hint=banner_hint)
        if login.exec() != QDialog.DialogCode.Accepted:
            if ctx.lan_manager is not None and ctx.lan_manager.is_running:
                ctx.lan_manager.stop()
            return 0

        banner_hint = None
        relogin_reason: list[str] = []

        window = AppWindow(ctx, current_theme=current_theme)
        window.logout_requested.connect(relogin_reason.append)
        app.setQuitOnLastWindowClosed(True)
        window.showMaximized()
        exit_code = app.exec()

        if relogin_reason:
            banner_hint = relogin_reason[-1]
            continue
        return exit_code


def main(argv: list[str] | None = None) -> int:
    """Parse CLI arguments, bootstrap services, and launch desktop shell or LAN server."""
    _install_excepthook()
    parser = argparse.ArgumentParser(description="School ERP Desktop Application")
    parser.add_argument(
        "--init-only",
        action="store_true",
        help="Initialize database, migrations, search index, and initial admin without GUI.",
    )
    parser.add_argument(
        "--serve-lan",
        action="store_true",
        help="Run the multi-user JSON LAN server over SQLite WAL for desktop clients.",
    )
    parser.add_argument("--host", default="0.0.0.0", help="LAN server bind host (default: 0.0.0.0)")
    parser.add_argument("--port", type=int, default=DEFAULT_LAN_PORT, help="LAN server port")
    args = parser.parse_args(argv)

    ctx, _migrations, created_first_admin = bootstrap(base_dir=_resolve_runtime_base_dir())
    if args.init_only:
        return 0
    if args.serve_lan:
        from server.lan_server import serve_lan

        serve_lan(
            ctx.db_factory,
            files_dir=ctx.config.files_dir,
            host=args.host,
            port=args.port,
            bus=ctx.bus,
        )
        return 0
    return run_gui(ctx, created_first_admin=created_first_admin)


if __name__ == "__main__":
    raise SystemExit(main())
