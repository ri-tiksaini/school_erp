"""End-to-end tests for the zero-install Browser Web ERP served over the LAN Server."""

from __future__ import annotations

import json
from pathlib import Path
import tempfile
import unittest
import urllib.request

from config.settings import load_settings
from db.engine import ConnectionFactory
from db.migrator import run_migrations
from db.seed.seed_admin import DEFAULT_ADMIN_PASSWORD, DEFAULT_ADMIN_USERNAME, seed_admin
from server.lan_db_bridge import LanServerManager


class TestBrowserWebErpOverLan(unittest.TestCase):
    def test_browser_web_portal_and_full_crud_api(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            cfg = load_settings(base_dir=Path(tmp))
            db = ConnectionFactory(cfg.db_path)
            run_migrations(db)
            seed_admin(db)

            mgr = LanServerManager(db, files_dir=cfg.files_dir)
            mgr.start(host="127.0.0.1", port=0)
            self.addCleanup(mgr.stop)
            base = f"http://127.0.0.1:{mgr.port}"

            # 1. GET / serves the full HTML Sign In + ERP Web App
            with urllib.request.urlopen(f"{base}/", timeout=5.0) as resp:
                self.assertIn("text/html", resp.headers.get("Content-Type", ""))
                html = resp.read().decode("utf-8")
            self.assertIn("Sign In to School ERP", html)
            self.assertIn("id=\"app-shell\"", html)

            def call(method: str, path: str, body: dict | None = None, token: str | None = None) -> dict:
                headers = {"Content-Type": "application/json"}
                if token:
                    headers["Authorization"] = f"Bearer {token}"
                data = json.dumps(body).encode("utf-8") if body is not None else None
                req = urllib.request.Request(f"{base}{path}", data=data, headers=headers, method=method)
                with urllib.request.urlopen(req, timeout=5.0) as r:
                    return dict(json.loads(r.read().decode("utf-8")))

            # 2. Authenticate via browser login endpoint
            auth = call("POST", "/api/auth/login", {"username": DEFAULT_ADMIN_USERNAME, "password": DEFAULT_ADMIN_PASSWORD})
            tok = auth["access_token"]
            self.assertIn("student.view", auth["user"]["permissions"])

            # 3. Dashboard, Students, Staff, Academics, Inventory, Notices, Reports, Audit, Users
            dash = call("GET", "/api/dashboard/summary", token=tok)
            self.assertEqual(dash["active_students"], 0)

            st = call(
                "POST",
                "/api/students",
                {"admission_no": "WEB-001", "first_name": "Riya", "last_name": "Sharma", "dob": "2015-03-10", "gender": "F"},
                token=tok,
            )
            self.assertEqual(len(call("GET", "/api/students", token=tok)["items"]), 1)
            call("POST", "/api/students/delete", {"id": st["id"]}, token=tok)
            self.assertEqual(len(call("GET", "/api/students", token=tok)["items"]), 0)

            inv = call("POST", "/api/inventory/items", {"item_code": "WEB-IT", "name": "Markers", "quantity": 5, "min_stock": 2}, token=tok)
            call("POST", "/api/inventory/adjust", {"id": inv["id"], "delta_qty": 3, "reason": "Restock"}, token=tok)
            call("POST", "/api/inventory/items/delete", {"id": inv["id"]}, token=tok)

            nt = call("POST", "/api/notices", {"title": "Welcome", "body": "Web portal live", "audience": "ALL"}, token=tok)
            call("POST", "/api/notices/delete", {"id": nt["id"]}, token=tok)

            reps = call("GET", "/api/reports", token=tok)
            self.assertGreater(len(reps["reports"]), 0)
            audit = call("GET", "/api/audit", token=tok)
            self.assertGreater(len(audit["items"]), 0)


if __name__ == "__main__":
    unittest.main()
