"""End-to-end tests for embedded LAN Server toggle, JWT authorization, and remote full-app DB bridge."""

from __future__ import annotations

import json
from pathlib import Path
import tempfile
import unittest
import urllib.error
import urllib.request

from config.settings import load_settings, save_config_overrides
from db.engine import ConnectionFactory
from db.migrator import run_migrations
from db.seed.seed_admin import DEFAULT_ADMIN_PASSWORD, DEFAULT_ADMIN_USERNAME, seed_admin
from models.enums import RoleCode
from models.student import StudentCreate
from models.user import User
from server.lan_db_bridge import LanServerManager, RemoteConnectionFactory
from services.dashboard_service import DashboardService
from services.student_service import StudentService


class TestLanFullDesktopAccess(unittest.TestCase):
    def test_embedded_lan_manager_auth_and_remote_full_service_access(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            cfg = load_settings(base_dir=base)
            local_factory = ConnectionFactory(cfg.db_path)
            run_migrations(local_factory)
            seed_admin(local_factory)

            mgr = LanServerManager(local_factory, files_dir=cfg.files_dir)
            mgr.start(host="127.0.0.1", port=0)
            self.addCleanup(mgr.stop)
            self.assertTrue(mgr.is_running)
            base_url = f"http://127.0.0.1:{mgr.port}"

            # 1. Root & health endpoints work
            with urllib.request.urlopen(f"{base_url}/health", timeout=5.0) as resp:
                info = json.loads(resp.read().decode("utf-8"))
            self.assertEqual(info["status"], "ok")

            # 2. Unauthenticated DB bridge access is blocked with 403
            req = urllib.request.Request(
                f"{base_url}/api/lan/db/open",
                data=b"{}",
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with self.assertRaises(urllib.error.HTTPError) as ctx_err:
                urllib.request.urlopen(req, timeout=5.0)
            self.assertEqual(ctx_err.exception.code, 403)

            # 3. Remote client authenticates via /api/auth/login (starting authorization window)
            login_body = json.dumps(
                {"username": DEFAULT_ADMIN_USERNAME, "password": DEFAULT_ADMIN_PASSWORD}
            ).encode("utf-8")
            login_req = urllib.request.Request(
                f"{base_url}/api/auth/login",
                data=login_body,
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with urllib.request.urlopen(login_req, timeout=5.0) as resp:
                auth_data = json.loads(resp.read().decode("utf-8"))
            token = auth_data["access_token"]
            u = auth_data["user"]
            remote_admin = User(
                id=int(u["id"]),
                username=str(u["username"]),
                full_name=str(u["full_name"]),
                role_id=int(u["role_id"]),
                role_code=RoleCode(str(u["role_code"])),
                role_name=str(u["role_name"]),
                is_active=bool(u["is_active"]),
                must_change_password=bool(u["must_change_password"]),
            )

            # 4. Full ERP services run transparently through RemoteConnectionFactory
            remote_factory = RemoteConnectionFactory(base_url, token)
            remote_students = StudentService(remote_factory, files_dir=cfg.files_dir)  # type: ignore[arg-type]
            created = remote_students.create(
                remote_admin,
                StudentCreate(
                    admission_no="LAN-2026-001",
                    first_name="Aarav",
                    last_name="Verma",
                    dob="2014-05-12",
                    gender="M",
                    admission_date="2026-04-01",
                ),
            )
            self.assertEqual(created.admission_no, "LAN-2026-001")

            # Verify live dashboard on remote client reflects the newly created student
            remote_dash = DashboardService(remote_factory)  # type: ignore[arg-type]
            summary = remote_dash.summary(remote_admin)
            self.assertEqual(summary.active_students, 1)

            # 5. Config override persistence for LAN toggle and client URL
            save_config_overrides(
                cfg.data_dir,
                {
                    "lan_server_enabled": True,
                    "lan_server_port": 8899,
                    "connection_mode": "lan",
                    "lan_server_url": base_url,
                },
            )
            reloaded = load_settings(base_dir=base)
            self.assertTrue(reloaded.lan_server_enabled)
            self.assertEqual(reloaded.lan_server_port, 8899)
            self.assertEqual(reloaded.connection_mode, "lan")
            self.assertEqual(reloaded.lan_server_url, base_url)


if __name__ == "__main__":
    unittest.main()
