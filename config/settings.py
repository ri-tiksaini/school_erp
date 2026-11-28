"""Typed runtime settings loader that resolves and prepares local data paths."""

from __future__ import annotations

from dataclasses import dataclass
import json
from pathlib import Path
from typing import Any

from config.defaults import (
    APP_NAME,
    APP_VERSION,
    DEFAULT_DATA_DIR_NAME,
    DEFAULT_DB_FILENAME,
    DEFAULT_IDLE_TIMEOUT_MINUTES,
    DEFAULT_LAN_PORT,
    DEFAULT_LOG_LEVEL,
    DEFAULT_SCHOOL_NAME,
    DEFAULT_SQLITE_BUSY_TIMEOUT_MS,
)


@dataclass(frozen=True, slots=True)
class AppConfig:
    """Immutable application settings passed through AppContext."""

    app_name: str
    app_version: str
    school_name: str
    base_dir: Path
    data_dir: Path
    db_path: Path
    files_dir: Path
    backups_dir: Path
    exports_dir: Path
    logs_dir: Path
    cache_dir: Path
    log_level: str
    idle_timeout_minutes: int
    sqlite_busy_timeout_ms: int
    lan_server_enabled: bool = False
    lan_server_port: int = DEFAULT_LAN_PORT
    connection_mode: str = "local"
    lan_server_url: str = ""

    def ensure_directories(self) -> None:
        """Create required runtime directories so startup never fails on missing folders."""
        for path in (
            self.data_dir,
            self.files_dir,
            self.backups_dir,
            self.exports_dir,
            self.logs_dir,
            self.cache_dir,
        ):
            path.mkdir(parents=True, exist_ok=True)


def save_config_overrides(data_dir: Path, updates: dict[str, Any]) -> Path:
    """Persist user-facing runtime overrides (such as LAN toggle & server URL) in data/app_config.json."""
    data_dir.mkdir(parents=True, exist_ok=True)
    target = data_dir / "app_config.json"
    existing: dict[str, Any] = {}
    if target.exists():
        try:
            existing = json.loads(target.read_text(encoding="utf-8"))
        except Exception:
            existing = {}
    existing.update(updates)
    target.write_text(json.dumps(existing, indent=2, sort_keys=True), encoding="utf-8")
    return target


def load_settings(
    config_path: Path | None = None,
    base_dir: Path | None = None,
) -> AppConfig:
    """Build AppConfig from defaults plus optional JSON override files."""
    resolved_base = (base_dir or Path.cwd()).resolve()
    overrides: dict[str, object] = {}

    candidate = config_path or (resolved_base / "config" / "app_config.json")
    if candidate.exists():
        overrides.update(json.loads(candidate.read_text(encoding="utf-8")))

    raw_data_dir = str(overrides.get("data_dir", DEFAULT_DATA_DIR_NAME))
    data_dir = Path(raw_data_dir)
    if not data_dir.is_absolute():
        data_dir = (resolved_base / data_dir).resolve()

    user_override_path = data_dir / "app_config.json"
    if config_path is None and user_override_path.exists():
        try:
            overrides.update(json.loads(user_override_path.read_text(encoding="utf-8")))
        except Exception:
            pass

    cfg = AppConfig(
        app_name=APP_NAME,
        app_version=APP_VERSION,
        school_name=str(overrides.get("school_name", DEFAULT_SCHOOL_NAME)),
        base_dir=resolved_base,
        data_dir=data_dir,
        db_path=data_dir / DEFAULT_DB_FILENAME,
        files_dir=data_dir / "files",
        backups_dir=data_dir / "backups",
        exports_dir=data_dir / "exports",
        logs_dir=data_dir / "logs",
        cache_dir=data_dir / "cache",
        log_level=str(overrides.get("log_level", DEFAULT_LOG_LEVEL)).upper(),
        idle_timeout_minutes=int(
            overrides.get("idle_timeout_minutes", DEFAULT_IDLE_TIMEOUT_MINUTES)
        ),
        sqlite_busy_timeout_ms=int(
            overrides.get("sqlite_busy_timeout_ms", DEFAULT_SQLITE_BUSY_TIMEOUT_MS)
        ),
        lan_server_enabled=bool(overrides.get("lan_server_enabled", False)),
        lan_server_port=int(overrides.get("lan_server_port", DEFAULT_LAN_PORT)),
        connection_mode=str(overrides.get("connection_mode", "local")).lower(),
        lan_server_url=str(overrides.get("lan_server_url", "")).strip(),
    )
    cfg.ensure_directories()
    return cfg
