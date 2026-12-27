"""Integration tests against an in-process substitute for TensorBoard."""

import json
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

from seedplot.tensorboard import TensorBoardSource


class _Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        url = urlsplit(self.path)
        query = parse_qs(url.query)
        self.server.calls.append((url.path, query))
        plugin = "/tb/data/plugin/scalars/"
        if url.path == plugin + "tags":
            payload = self.server.tags
        elif url.path == plugin + "scalars":
            key = query["run"][0], query["tag"][0]
            payload = self.server.values.get(key, 404)
        else:
            payload = 404
        if isinstance(payload, int):
            self.send_response(payload)
            if payload == 302:
                self.send_header("Location", "/redirected")
            self.end_headers()
            return
        body = json.dumps(payload).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


class TensorBoardTests(unittest.TestCase):
    def setUp(self):
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
        self.server.calls = []
        self.server.tags = {}
        self.server.values = {}
        thread = threading.Thread(target=self.server.serve_forever, args=(0.01,), daemon=True)
        thread.start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(thread.join)
        self.addCleanup(self.server.shutdown)
        self.url = f"http://localhost:{self.server.server_port}/tb/#scalars"
        self.source = TensorBoardSource(self.url)

    def test_discovery_and_live_refresh(self):
        tag = "charts/return + reward & run=ignored"
        self.server.tags = {
            r"PPO_s0\.": {tag: {}, "loss": {}},
            "SAC/seed_12": {"loss": {}},
        }
        runs, warnings = self.source.read()
        self.assertFalse(warnings)
        self.assertEqual(runs, {
            ("PPO", "0"): {tag: {}, "loss": {}},
            ("SAC", "12"): {"loss": {}},
        })
        self.assertEqual(len(self.server.calls), 1)

        self.server.tags["方法_s1/test"] = {tag: {}}
        self.server.values[(r"PPO_s0\.", tag)] = [[1, 0, -2], [2, 0, -1]]
        self.server.values[("方法_s1/test", tag)] = [[1, 5, 0.75]]
        with patch.dict("os.environ", {"HTTP_PROXY": "http://invalid.invalid"}):
            runs, warnings = self.source.read(tag)
        self.assertFalse(warnings)
        self.assertEqual(runs["PPO", "0"][tag], {0: -1.0})
        self.assertEqual(runs["方法", "1"][tag], {5: 0.75})
        self.assertEqual(len(self.server.calls), 4)
        for _, query in self.server.calls[-2:]:
            self.assertEqual(set(query), {"run", "tag"})
            self.assertEqual(query["tag"], [tag])

    def test_partial_failure_and_invalid_events(self):
        self.server.tags = {name: {"r": {}} for name in ("a", "b", "c")}
        self.server.values["a", "r"] = [
            [1, 1.25, 4], [1, 0, "NaN"], [1, 1, None], [1, 2, 2.5],
            [1, 2, "Infinity"], [1, 2**53, 7], [], {},
        ]
        self.server.values["b", "r"] = 503
        self.server.values["c", "r"] = []
        runs, warnings = self.source.read("r")
        self.assertEqual(runs["a", "0"]["r"], {2: 2.5})
        self.assertEqual(runs["b", "0"]["r"], {})
        self.assertEqual(runs["c", "0"]["r"], {})
        self.assertIn("503", " ".join(warnings))
        self.assertIn("invalid", " ".join(warnings))
        self.assertIn("no points", " ".join(warnings))

    def test_custom_pattern_and_duplicates(self):
        source = TensorBoardSource(self.url, r"exp/(?P<method>\w+)~(?P<seed>\d+)")
        self.server.tags = {
            "ignore": {"r": {}},
            "exp/A~3/x": {"r": {}},
            "exp/A~3/y": {"r": {}, "loss": {}},
        }
        self.server.values["exp/A~3/x", "r"] = [[1, 8, 0]]
        runs, warnings = source.read("r")
        self.assertEqual(runs, {("A", "3"): {"r": {8: 0.0}, "loss": {}}})
        self.assertIn("Duplicate", " ".join(warnings))
        self.assertEqual(len(self.server.calls), 2)

    def test_bad_metadata_and_redirects(self):
        self.server.tags = 302
        runs, warnings = self.source.read()
        self.assertEqual(runs, {})
        self.assertIn("302", " ".join(warnings))
        self.assertEqual(len(self.server.calls), 1)
        self.server.tags = []
        self.assertTrue(self.source.read()[1])

    def test_local_only(self):
        self.assertEqual(self.source.url, f"http://127.0.0.1:{self.server.server_port}/tb")
        self.assertEqual(TensorBoardSource("http://[::1]:6006/").url, "http://[::1]:6006")
        for url in (
            "https://localhost", "file:///tmp", "http://example.org",
            "http://192.168.1.1", "http://localhost@127.0.0.1",
            "http://127.0.0.1:65536", "http://localhost?tag=x",
            "http://localhost//host", "http://localhost/../other",
        ):
            with self.subTest(url=url), self.assertRaises(ValueError):
                TensorBoardSource(url)
        with self.assertRaises(ValueError):
            TensorBoardSource(self.url, timeout=0)
        with self.assertRaises(ValueError):
            TensorBoardSource(self.url, pattern="(foo)")
