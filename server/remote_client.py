"""HTTP JSON client adapter allowing PyQt6 desktop apps on other LAN PCs to talk to lan_server."""

from __future__ import annotations

import json
from typing import Any
import urllib.error
import urllib.request


class RemoteLanClient:
    """Lightweight synchronous JSON client for connecting PyQt6 clients to the School ERP LAN server."""

    def __init__(self, base_url: str, *, timeout: float = 15.0) -> None:
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout
        self._token: str | None = None

    def _request(self, method: str, path: str, payload: dict[str, Any] | None = None) -> dict[str, Any]:
        url = f"{self.base_url}{path}"
        data = json.dumps(payload).encode("utf-8") if payload is not None else None
        headers = {"Content-Type": "application/json"}
        if self._token:
            headers["Authorization"] = f"Bearer {self._token}"

        req = urllib.request.Request(url, data=data, headers=headers, method=method)
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                return dict(json.loads(resp.read().decode("utf-8")))
        except urllib.error.HTTPError as exc:
            body = exc.read().decode("utf-8", errors="replace")
            raise RuntimeError(f"LAN API HTTP {exc.code}: {body}") from exc

    def health(self) -> dict[str, Any]:
        return self._request("GET", "/health")

    def login(self, username: str, password: str) -> str:
        res = self._request("POST", "/api/auth/login", {"username": username, "password": password})
        self._token = str(res["access_token"])
        return self._token

    def dashboard_summary(self) -> dict[str, Any]:
        return self._request("GET", "/api/dashboard/summary")

    def list_students(self) -> list[dict[str, Any]]:
        return list(self._request("GET", "/api/students")["items"])

    def mark_attendance(
        self,
        *,
        academic_year_id: int,
        section_id: int,
        att_date: str,
        entries: list[dict[str, Any]],
    ) -> dict[str, Any]:
        return self._request(
            "POST",
            "/api/attendance/mark",
            {
                "academic_year_id": academic_year_id,
                "section_id": section_id,
                "att_date": att_date,
                "entries": entries,
            },
        )

    def collect_payment(
        self,
        *,
        student_id: int,
        academic_year_id: int,
        amount_paise: int,
        mode: str = "CASH",
        reference_no: str = "",
        fiscal_year: str = "2026-27",
    ) -> dict[str, Any]:
        return self._request(
            "POST",
            "/api/payments/collect",
            {
                "student_id": student_id,
                "academic_year_id": academic_year_id,
                "amount_paise": amount_paise,
                "mode": mode,
                "reference_no": reference_no,
                "fiscal_year": fiscal_year,
            },
        )
