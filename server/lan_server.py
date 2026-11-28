"""Multi-threaded LAN Server serving both the zero-install Browser Web ERP UI and JSON API."""

from __future__ import annotations

from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import secrets
import threading
from typing import Any

from core.events import EventBus
from db.engine import ConnectionFactory
from security.key_manager import KeyManager
from server.api_routes import ApiRouter
from server.web_ui import render_web_erp_html


class ThreadedLanHttpServer:
    """Zero-dependency multi-threaded HTTP server serving the Browser Web ERP UI + JSON API."""

    def __init__(self, router: ApiRouter, *, host: str = "127.0.0.1", port: int = 0) -> None:
        self._router = router
        html_bytes = render_web_erp_html().encode("utf-8")

        class _Handler(BaseHTTPRequestHandler):
            def log_message(self, format: str, *args: object) -> None:  # noqa: A002
                pass

            def _handle(self, method: str) -> None:
                clean_path = self.path.split("?", 1)[0]
                if method == "GET" and clean_path in {"", "/", "/index.html"}:
                    self.send_response(200)
                    self.send_header("Content-Type", "text/html; charset=utf-8")
                    self.send_header("Content-Length", str(len(html_bytes)))
                    self.end_headers()
                    self.wfile.write(html_bytes)
                    return

                length = int(self.headers.get("Content-Length", "0"))
                raw = self.rfile.read(length) if length > 0 else b""
                body = json.loads(raw.decode("utf-8")) if raw else {}
                auth_header = self.headers.get("Authorization")
                client_ip = self.client_address[0] if self.client_address else None
                status, data = router.dispatch(
                    method,
                    self.path,
                    body=body,
                    auth_header=auth_header,
                    client_ip=client_ip,
                )
                encoded = json.dumps(data).encode("utf-8")
                self.send_response(status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(encoded)))
                self.end_headers()
                self.wfile.write(encoded)

            def do_GET(self) -> None:
                self._handle("GET")

            def do_POST(self) -> None:
                self._handle("POST")

        self._httpd = ThreadingHTTPServer((host, port), _Handler)
        self._thread: threading.Thread | None = None

    @property
    def base_url(self) -> str:
        host, port = self._httpd.server_address[:2]
        return f"http://{host}:{port}"

    def start_background(self) -> None:
        self._thread = threading.Thread(target=self._httpd.serve_forever, daemon=True)
        self._thread.start()

    def serve_forever(self) -> None:
        self._httpd.serve_forever()

    def shutdown(self) -> None:
        self._httpd.shutdown()
        self._httpd.server_close()


def serve_lan(
    db_factory: ConnectionFactory,
    *,
    files_dir: Path,
    host: str = "0.0.0.0",
    port: int = 8765,
    jwt_secret: str | None = None,
    bus: EventBus | None = None,
    key_manager: KeyManager | None = None,
) -> None:
    """Start the School ERP LAN Web + JSON Server (FastAPI + uvicorn if installed, else ThreadingHTTPServer)."""
    secret = jwt_secret or secrets.token_hex(32)
    router = ApiRouter(
        db_factory, files_dir=files_dir, jwt_secret=secret, bus=bus, key_manager=key_manager
    )
    html_page = render_web_erp_html()
    try:
        from fastapi import FastAPI, Request
        from fastapi.responses import HTMLResponse, JSONResponse
        import uvicorn

        app = FastAPI(title="School ERP LAN Server", docs_url=None, redoc_url=None)

        @app.get("/", response_class=HTMLResponse)
        async def _index() -> HTMLResponse:
            return HTMLResponse(content=html_page, status_code=200)

        @app.api_route("/{full_path:path}", methods=["GET", "POST"])
        async def _proxy(request: Request, full_path: str) -> JSONResponse:
            raw = await request.body()
            body: dict[str, Any] = json.loads(raw.decode("utf-8")) if raw else {}
            q = f"?{request.url.query}" if request.url.query else ""
            status, data = router.dispatch(
                request.method,
                f"/{full_path}{q}",
                body=body,
                auth_header=request.headers.get("Authorization"),
                client_ip=request.client.host if request.client else None,
            )
            return JSONResponse(content=data, status_code=status)

        uvicorn.run(app, host=host, port=port, log_level="info")
    except ImportError:
        server = ThreadedLanHttpServer(router, host=host, port=port)
        print(f"School ERP LAN Web & API Server listening on {server.base_url} (SQLite WAL mode)")
        server.serve_forever()
