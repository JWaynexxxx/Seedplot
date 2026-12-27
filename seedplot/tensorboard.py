"""Read scalar series from an existing local TensorBoard HTTP server."""

import json
import math
import re
from concurrent.futures import ThreadPoolExecutor
from http.client import HTTPConnection, HTTPException
from ipaddress import ip_address
from urllib.parse import urlencode, urlsplit

from .files import Series, compile_pattern, infer_run, number, step_number


def _endpoint(url: str) -> tuple[str, int, str]:
    """Validate once. Only the parsed host and port reach the socket."""
    parts = urlsplit(url)
    host = parts.hostname
    if (
        parts.scheme != "http"
        or not host
        or parts.username is not None
        or parts.query
        or parts.port == 0
        or not re.fullmatch(r"(?:/[A-Za-z0-9_.~-]+)*/?", parts.path)
        or ".." in parts.path.split("/")
    ):
        raise ValueError("Expected a local TensorBoard URL such as http://127.0.0.1:6006")
    # Do not use DNS, environment proxies or HTTP redirects.
    if host == "localhost":
        host = "127.0.0.1"
    if "%" in host or not ip_address(host).is_loopback:
        raise ValueError("TensorBoard must be on a loopback address")
    return host, parts.port or 80, parts.path.rstrip("/")


class TensorBoardSource:
    """Discover all tags on each refresh, loading points only for the chosen tag."""

    def __init__(self, url: str, pattern: str | None = None, timeout: float = 10):
        self.host, self.port, self.prefix = _endpoint(url)
        self.pattern = compile_pattern(pattern)
        if not math.isfinite(timeout) or timeout <= 0:
            raise ValueError("TensorBoard timeout must be positive and finite")
        self.timeout = timeout

    @property
    def url(self) -> str:
        host = f"[{self.host}]" if ":" in self.host else self.host
        return f"http://{host}:{self.port}{self.prefix}"

    def _get(self, path: str):
        conn = HTTPConnection(self.host, self.port, timeout=self.timeout)
        try:
            path = self.prefix + "/data/plugin/scalars/" + path
            conn.request("GET", path, headers={"Accept": "application/json"})
            response = conn.getresponse()
            if response.status != 200:
                raise ValueError(f"HTTP {response.status}")
            return json.load(response)
        finally:
            conn.close()

    def _series(self, run: str, tag: str) -> tuple[dict[int, float], int]:
        rows = self._get("scalars?" + urlencode({"run": run, "tag": tag}))
        if not isinstance(rows, list):
            raise ValueError("expected a list of scalar events")
        points = {}
        skipped = 0
        for row in rows:
            if not isinstance(row, list) or len(row) != 3:
                skipped += 1
                continue
            x, y = step_number(row[1]), number(row[2])
            if x is None or y is None:
                skipped += 1
                continue
            points[x] = y  # The last valid event wins after training resumes.
        return points, skipped

    def read(self, metric: str | None = None) -> tuple[Series, list[str]]:
        try:
            tags = self._get("tags")
            if not isinstance(tags, dict):
                raise ValueError("expected a run-to-tag mapping")
        except (OSError, HTTPException, ValueError) as exc:
            return {}, [f"Cannot read TensorBoard tags: {exc}"]

        runs, selected, warnings = {}, {}, []
        for run, entries in sorted(tags.items()):
            if not isinstance(entries, dict):
                warnings.append(f"Invalid TensorBoard tags for {run}")
                continue
            # Windows logdir_spec names may end in a backslash and a dot.
            # Keep the exact original name when requesting scalar data.
            name = run.replace("\\", "/").removesuffix("/.")
            key = infer_run(name, self.pattern)
            if not key or not entries:
                continue
            series = runs.setdefault(key, {})
            if metric in entries:
                if metric in series:
                    warnings.append(f"Duplicate method and seed for {metric}, skipping {run}")
                else:
                    selected[run] = key
            for tag in entries:
                series.setdefault(tag, {})

        if not selected:
            if tags and not runs and self.pattern:
                warnings.append("No TensorBoard runs matched the pattern")
            return runs, warnings

        empty = 0
        with ThreadPoolExecutor(max_workers=6) as pool:
            jobs = {run: pool.submit(self._series, run, metric) for run in selected}
            for run, future in jobs.items():
                try:
                    points, skipped = future.result()
                except (OSError, HTTPException, ValueError) as exc:
                    warnings.append(f"Cannot read TensorBoard run {run}: {exc}")
                    continue
                runs[selected[run]][metric] = points
                if skipped:
                    warnings.append(f"Skipped {skipped} invalid scalar events for {run}")
                if not points:
                    empty += 1
        if empty:
            warnings.append(f"TensorBoard returned no points for {metric} in {empty} run(s)")
        return runs, warnings
