"""Authenticated SQLite-over-LAN session bridge and background LAN server manager."""

from __future__ import annotations

import base64
from collections.abc import Iterator, Sequence
import json
from pathlib import Path
import secrets
import socket
import sqlite3
import threading
import time
from typing import Any
import urllib.error
import urllib.request

from core.events import EventBus
from db.engine import ConnectionFactory
from security.key_manager import KeyManager


def _encode_value(value: Any) -> Any:
    if isinstance(value, (bytes, bytearray, memoryview)):
        return {"__b64__": base64.b64encode(bytes(value)).decode("ascii")}
    return value


def _decode_value(value: Any) -> Any:
    if isinstance(value, dict) and "__b64__" in value and len(value) == 1:
        return base64.b64decode(str(value["__b64__"]).encode("ascii"))
    return value


def detect_lan_ip() -> str:
    """Return this machine's primary LAN IPv4 address without sending network traffic."""
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        sock.connect(("10.255.255.255", 1))
        ip = sock.getsockname()[0]
        if ip and not ip.startswith("127."):
            return str(ip)
    except Exception:
        pass
    finally:
        sock.close()
    try:
        ip = socket.gethostbyname(socket.gethostname())
        if ip:
            return str(ip)
    except Exception:
        pass
    return "127.0.0.1"


class LanDbSessionManager:
    """Server-side manager holding short-lived SQLite connections for authenticated LAN clients."""

    def __init__(self, db_factory: ConnectionFactory, *, idle_ttl_seconds: float = 60.0) -> None:
        self._db_factory = db_factory
        self._idle_ttl = idle_ttl_seconds
        self._lock = threading.Lock()
        self._sessions: dict[str, tuple[sqlite3.Connection, float, int]] = {}

    def _reap_expired_locked(self, now: float) -> None:
        expired = [sid for sid, (_c, ts, _uid) in self._sessions.items() if now - ts > self._idle_ttl]
        for sid in expired:
            conn, _ts, _uid = self._sessions.pop(sid)
            try:
                if conn.in_transaction:
                    conn.execute("ROLLBACK;")
                conn.close()
            except Exception:
                pass

    def open_session(self, user_id: int) -> str:
        now = time.monotonic()
        conn = self._db_factory.open()
        sid = secrets.token_hex(16)
        with self._lock:
            self._reap_expired_locked(now)
            self._sessions[sid] = (conn, now, user_id)
        return sid

    def execute(
        self,
        session_id: str,
        user_id: int,
        sql: str,
        params: Sequence[Any] | dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        with self._lock:
            entry = self._sessions.get(session_id)
            if entry is None or entry[2] != user_id:
                raise KeyError("LAN database session expired or invalid.")
            conn = entry[0]
            self._sessions[session_id] = (conn, time.monotonic(), user_id)

            if isinstance(params, dict):
                decoded_params: Any = {k: _decode_value(v) for k, v in params.items()}
            elif params is not None:
                decoded_params = tuple(_decode_value(v) for v in params)
            else:
                decoded_params = ()

            cur = conn.execute(sql, decoded_params)
            columns = [d[0] for d in cur.description] if cur.description else []
            rows = (
                [[_encode_value(row[col]) for col in columns] for row in cur.fetchall()]
                if columns
                else []
            )
            return {
                "columns": columns,
                "rows": rows,
                "lastrowid": cur.lastrowid,
                "rowcount": cur.rowcount,
                "in_transaction": bool(conn.in_transaction),
            }

    def executemany(
        self,
        session_id: str,
        user_id: int,
        sql: str,
        seq_of_params: list[Any],
    ) -> dict[str, Any]:
        with self._lock:
            entry = self._sessions.get(session_id)
            if entry is None or entry[2] != user_id:
                raise KeyError("LAN database session expired or invalid.")
            conn = entry[0]
            self._sessions[session_id] = (conn, time.monotonic(), user_id)

            decoded_seq = [
                {k: _decode_value(v) for k, v in item.items()}
                if isinstance(item, dict)
                else tuple(_decode_value(v) for v in item)
                for item in seq_of_params
            ]
            cur = conn.executemany(sql, decoded_seq)
            return {
                "columns": [],
                "rows": [],
                "lastrowid": cur.lastrowid,
                "rowcount": cur.rowcount,
                "in_transaction": bool(conn.in_transaction),
            }

    def close_session(self, session_id: str, user_id: int) -> None:
        with self._lock:
            entry = self._sessions.get(session_id)
            if entry is None or entry[2] != user_id:
                return
            conn, _ts, _uid = self._sessions.pop(session_id)
            try:
                if conn.in_transaction:
                    conn.execute("ROLLBACK;")
                conn.close()
            except Exception:
                pass

    def close_all(self) -> None:
        with self._lock:
            for conn, _ts, _uid in list(self._sessions.values()):
                try:
                    if conn.in_transaction:
                        conn.execute("ROLLBACK;")
                    conn.close()
                except Exception:
                    pass
            self._sessions.clear()


class RemoteRow:
    """sqlite3.Row-compatible mapping/sequence wrapper returned by RemoteCursor."""

    __slots__ = ("_columns", "_values", "_index")

    def __init__(self, columns: list[str], values: list[Any]) -> None:
        self._columns = columns
        self._values = values
        self._index = {col: idx for idx, col in enumerate(columns)}

    def keys(self) -> list[str]:
        return list(self._columns)

    def __getitem__(self, key: str | int | slice) -> Any:
        if isinstance(key, str):
            return self._values[self._index[key]]
        return self._values[key]

    def __iter__(self) -> Iterator[Any]:
        return iter(self._values)

    def __len__(self) -> int:
        return len(self._values)

    def __repr__(self) -> str:
        return f"RemoteRow({dict(zip(self._columns, self._values))!r})"


class RemoteCursor:
    """sqlite3.Cursor-compatible result wrapper for LAN DB proxy calls."""

    def __init__(self, columns: list[str], rows: list[list[Any]], *, lastrowid: int | None, rowcount: int) -> None:
        self._rows = [RemoteRow(columns, [_decode_value(v) for v in r]) for r in rows]
        self._pos = 0
        self.lastrowid = lastrowid
        self.rowcount = rowcount
        self.description = tuple((c, None, None, None, None, None, None) for c in columns) if columns else None

    def fetchone(self) -> RemoteRow | None:
        if self._pos >= len(self._rows):
            return None
        row = self._rows[self._pos]
        self._pos += 1
        return row

    def fetchall(self) -> list[RemoteRow]:
        remaining = self._rows[self._pos :]
        self._pos = len(self._rows)
        return remaining

    def __iter__(self) -> Iterator[RemoteRow]:
        return iter(self.fetchall())


class RemoteConnection:
    """sqlite3.Connection-compatible proxy forwarding SQL calls over JWT-authenticated LAN HTTP."""

    def __init__(self, factory: RemoteConnectionFactory, session_id: str) -> None:
        self._factory = factory
        self._session_id = session_id
        self.in_transaction = False
        self.row_factory: Any = None
        self._closed = False

    def execute(self, sql: str, parameters: Any = ()) -> RemoteCursor:
        if isinstance(parameters, dict):
            encoded_params: Any = {k: _encode_value(v) for k, v in parameters.items()}
        elif parameters is None:
            encoded_params = []
        else:
            encoded_params = [_encode_value(v) for v in parameters]
        res = self._factory._rpc(
            "/api/lan/db/exec",
            {"session_id": self._session_id, "sql": sql, "params": encoded_params},
        )
        self.in_transaction = bool(res.get("in_transaction", False))
        return RemoteCursor(
            list(res.get("columns", [])),
            list(res.get("rows", [])),
            lastrowid=res.get("lastrowid"),
            rowcount=int(res.get("rowcount", -1)),
        )

    def executemany(self, sql: str, seq_of_parameters: Sequence[Any]) -> RemoteCursor:
        encoded_seq = [
            {k: _encode_value(v) for k, v in item.items()}
            if isinstance(item, dict)
            else [_encode_value(v) for v in item]
            for item in seq_of_parameters
        ]
        res = self._factory._rpc(
            "/api/lan/db/execmany",
            {"session_id": self._session_id, "sql": sql, "params_list": encoded_seq},
        )
        self.in_transaction = bool(res.get("in_transaction", False))
        return RemoteCursor(
            [],
            [],
            lastrowid=res.get("lastrowid"),
            rowcount=int(res.get("rowcount", -1)),
        )

    def commit(self) -> None:
        self.execute("COMMIT;")

    def rollback(self) -> None:
        self.execute("ROLLBACK;")

    def close(self) -> None:
        if self._closed:
            return
        self._closed = True
        try:
            self._factory._rpc("/api/lan/db/close", {"session_id": self._session_id})
        except Exception:
            pass


class RemoteConnectionFactory:
    """Drop-in replacement for db.engine.ConnectionFactory backed by the School ERP LAN server."""

    def __init__(self, base_url: str, access_token: str, *, timeout: float = 15.0) -> None:
        self.base_url = base_url.rstrip("/")
        self.access_token = access_token
        self.timeout = timeout
        self.db_path = Path(f"LAN:{self.base_url}")

    def _rpc(self, path: str, payload: dict[str, Any]) -> dict[str, Any]:
        url = f"{self.base_url}{path}"
        data = json.dumps(payload).encode("utf-8")
        headers = {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {self.access_token}",
        }
        req = urllib.request.Request(url, data=data, headers=headers, method="POST")
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                return dict(json.loads(resp.read().decode("utf-8")))
        except urllib.error.HTTPError as exc:
            raw = exc.read().decode("utf-8", errors="replace")
            try:
                err_data = json.loads(raw)
            except Exception:
                err_data = {"error": raw}
            err_type = str(err_data.get("sqlite_error", ""))
            msg = str(err_data.get("error", f"LAN server error HTTP {exc.code}"))
            if err_type == "IntegrityError":
                raise sqlite3.IntegrityError(msg) from exc
            if err_type == "OperationalError":
                raise sqlite3.OperationalError(msg) from exc
            raise RuntimeError(msg) from exc
        except urllib.error.URLError as exc:
            raise ConnectionError(f"Cannot reach LAN server at {self.base_url}: {exc.reason}") from exc

    def open(self) -> RemoteConnection:
        res = self._rpc("/api/lan/db/open", {})
        return RemoteConnection(self, str(res["session_id"]))


class LanServerManager:
    """Starts and stops the embedded LAN server in a background thread inside the desktop app."""

    def __init__(
        self,
        db_factory: ConnectionFactory,
        *,
        files_dir: Path,
        bus: EventBus | None = None,
        key_manager: KeyManager | None = None,
    ) -> None:
        self._db_factory = db_factory
        self._files_dir = files_dir
        self._bus = bus
        self._key_manager = key_manager
        self._server: Any | None = None
        self._router: Any | None = None
        self._port: int = 8765
        self._host: str = "0.0.0.0"

    @property
    def is_running(self) -> bool:
        return self._server is not None

    @property
    def port(self) -> int:
        return self._port

    @property
    def lan_url(self) -> str:
        return f"http://{detect_lan_ip()}:{self._port}"

    def start(self, *, host: str = "0.0.0.0", port: int = 8765) -> str:
        if self._server is not None:
            return self.lan_url
        from server.api_routes import ApiRouter
        from server.lan_server import ThreadedLanHttpServer

        secret = secrets.token_hex(32)
        router = ApiRouter(
            self._db_factory,
            files_dir=self._files_dir,
            jwt_secret=secret,
            bus=self._bus,
            key_manager=self._key_manager,
        )
        server = ThreadedLanHttpServer(router, host=host, port=port)
        server.start_background()
        self._router = router
        self._server = server
        self._host = host
        self._port = int(server._httpd.server_address[1])
        return self.lan_url

    def stop(self) -> None:
        if self._server is not None:
            try:
                self._server.shutdown()
            except Exception:
                pass
            self._server = None
        if self._router is not None:
            try:
                self._router.close()
            except Exception:
                pass
            self._router = None
