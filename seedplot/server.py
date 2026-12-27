"""Loopback-only dashboard. The browser cannot choose paths or upstream URLs."""

import json
import logging
import threading
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from importlib.resources import files
from typing import Protocol
from urllib.parse import parse_qs, urlsplit

from .demo import DemoSource
from .files import FileSource, Series
from .tensorboard import TensorBoardSource

_ASSETS = {
    "/": ("index.html", "text/html"),
    "/style.css": ("style.css", "text/css"),
    "/app.js": ("app.js", "text/javascript"),
    "/chart.js": ("chart.js", "text/javascript"),
    "/series.js": ("series.js", "text/javascript"),
    "/logo.svg": ("logo.svg", "image/svg+xml"),
}


class Source(Protocol):
    def read(self) -> tuple[Series, list[str]]:
        """Return {(method, seed): {metric: {step: value}}} and current warnings."""
        ...


def _pick(metrics, preferred):
    for name in (preferred, "train/return", "charts/episodic_return", "train_return", "reward", "loss"):
        if name in metrics:
            return name
    return metrics[0] if metrics else ""


class Dashboard:
    def __init__(self, source: Source, title: str, interval: int, metric: str | None):
        if not 1 <= interval <= 86400:
            raise ValueError("Refresh interval must be between 1 and 86400 seconds")
        self.source = source
        self.lock = threading.Lock()
        self.title = title
        self.interval = interval
        self.metric = metric

    def snapshot(self, requested=None):
        # Serialize refreshes across tabs. Local loaders may update in-memory caches.
        with self.lock:
            return self._snapshot(requested or self.metric)

    def _snapshot(self, preferred):
        source = self.source
        link = ""
        if isinstance(source, TensorBoardSource):
            kind = "tensorboard"
            link = source.url + "/#scalars"
            runs, warnings = source.read(preferred)
        else:
            kind = "demo" if isinstance(source, DemoSource) else (
                "files" if isinstance(source, FileSource) else "custom"
            )
            runs, warnings = source.read()
        warnings = list(warnings)
        metrics = sorted({name for series in runs.values() for name in series})
        selected = _pick(metrics, preferred)
        if selected and selected != preferred:
            if preferred:
                warnings.append(f"Metric {preferred} is unavailable. Showing {selected}.")
            if isinstance(source, TensorBoardSource):
                runs, messages = source.read(selected)
                warnings = list(dict.fromkeys(warnings + messages))

        records = [
            {"method": method, "seed": str(seed), "points": sorted(series.get(selected, {}).items())}
            for (method, seed), series in runs.items()
        ]
        return {
            "title": self.title, "source": kind, "link": link, "interval": self.interval,
            "metric": selected, "metrics": metrics, "runs": records,
            "warnings": warnings[:50], "warningCount": len(warnings),
        }


class _Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass  # No request log with private metric names.

    def _send(self, status, data, mime="text/plain"):
        self.send_response(status)
        self.send_header("Content-Type", mime + "; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Cross-Origin-Resource-Policy", "same-origin")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header(
            "Content-Security-Policy",
            "default-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'; "
            "style-src 'self' 'unsafe-inline'; img-src 'self' blob:",
        )
        self.end_headers()
        try:
            self.wfile.write(data)
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
            pass

    def do_GET(self):
        port = self.server.server_port
        host = self.headers.get("Host", "").lower()
        if host not in (f"127.0.0.1:{port}", f"localhost:{port}") or (
            self.headers.get("Origin", f"http://{host}") != f"http://{host}"
        ):
            self._send(403, b"Open the local address printed by Seedplot.")
            return
        try:
            url = urlsplit(self.path)
            params = parse_qs(url.query, max_num_fields=8)
        except ValueError:
            self._send(400, b"Invalid URL")
            return
        if url.path in _ASSETS:
            name, mime = _ASSETS[url.path]
            data = files("seedplot").joinpath("static", name).read_bytes()
            self._send(200, data, mime)
        elif url.path == "/api/snapshot":
            try:
                metric = params.get("metric", [None])[0]
                snapshot = self.server.dashboard.snapshot(metric)
                data = json.dumps(snapshot, allow_nan=False, separators=(",", ":")).encode()
            except Exception:
                logging.exception("Source refresh failed")
                self._send(503, b"Unable to refresh. See the Seedplot terminal for details.")
                return
            self._send(200, data, "application/json")
        else:
            self._send(404, b"Not found")


def create_server(source: Source, *, title="", port=6040, metric=None, interval=30):
    """Build a local HTTP server, including support for ephemeral port 0."""
    if not 0 <= port <= 65535:
        raise ValueError("Port must be between 0 and 65535")
    dashboard = Dashboard(source, title, interval, metric)
    server = ThreadingHTTPServer(("127.0.0.1", port), _Handler)
    server.dashboard = dashboard
    return server


def serve(
    source: Source, *, title: str = "", port: int = 6040, metric: str | None = None,
    interval: int = 30, open_browser: bool = True,
):
    """Serve until interrupted. Custom sources implement Source.read()."""
    with create_server(source, title=title, port=port, interval=interval, metric=metric) as server:
        address = f"http://127.0.0.1:{server.server_port}/"
        print(f"Seedplot  {address}  (Ctrl+C to stop)", flush=True)
        if open_browser:
            threading.Thread(target=webbrowser.open, args=(address,), daemon=True).start()
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
