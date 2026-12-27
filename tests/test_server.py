"""Exercise the public HTTP routes and CLI without opening a browser."""

import io
import json
import threading
import unittest
from http.client import HTTPConnection
from unittest.mock import Mock, patch
from urllib.parse import urlencode

from seedplot.__main__ import main
from seedplot.demo import DemoSource
from seedplot.files import FileSource
from seedplot.server import create_server
from seedplot.tensorboard import TensorBoardSource


class DashboardTests(unittest.TestCase):
    def setUp(self):
        self.source = Mock()
        server = create_server(self.source, port=0, interval=7, title="试验", metric="loss")
        self.address = server.server_address
        thread = threading.Thread(target=server.serve_forever, args=(0.01,), daemon=True)
        thread.start()
        self.addCleanup(server.server_close)
        self.addCleanup(thread.join)
        self.addCleanup(server.shutdown)

    def get(self, path="/api/snapshot", **headers):
        conn = HTTPConnection(*self.address, timeout=3)
        try:
            conn.request("GET", path, headers=headers)
            resp = conn.getresponse()
            return resp.status, resp.headers, resp.read()
        finally:
            conn.close()

    def test_snapshot_and_refresh(self):
        metric = "eval/得分 + A&B"
        data = {("A", "4"): {"loss": {2: 0.5, 1: 1}, metric: {0: -4}}, ("A", "9"): {}}
        self.source.read.return_value = (data, [])
        status, headers, body = self.get()
        self.assertEqual(status, 200)
        self.assertEqual(headers.get_content_type(), "application/json")
        self.assertEqual(headers["Cache-Control"], "no-store")
        result = json.loads(body)
        self.assertEqual((result["title"], result["interval"], result["metric"]), ("试验", 7, "loss"))
        self.assertEqual(result["runs"][0], {"method": "A", "seed": "4", "points": [[1, 1], [2, 0.5]]})
        self.assertEqual(result["runs"][1]["points"], [])
        data["A", "4"][metric][5] = 9
        _, _, body = self.get("/api/snapshot?" + urlencode({"metric": metric}))
        self.assertEqual(json.loads(body)["runs"][0]["points"], [[0, -4], [5, 9]])
        self.assertEqual(self.source.read.call_count, 2)

    def test_missing_metric_and_warning_limit(self):
        self.source.read.return_value = ({("A", "0"): {"reward": {1: 2}}}, ["bad row"] * 60)
        result = json.loads(self.get()[2])
        self.assertEqual(result["metric"], "reward")
        self.assertEqual(result["warningCount"], 61)
        self.assertEqual(len(result["warnings"]), 50)

    def test_failed_refresh_is_private_and_recoverable(self):
        self.source.read.side_effect = [ValueError("private filename"), ({}, [])]
        with self.assertLogs(level="ERROR"):
            status, _, body = self.get()
        self.assertEqual(status, 503)
        self.assertNotIn(b"private filename", body)
        self.assertEqual(json.loads(self.get()[2])["runs"], [])

    def test_loopback_and_routes(self):
        self.assertEqual(self.address[0], "127.0.0.1")
        self.assertEqual(self.get(Host="untrusted.example")[0], 403)
        self.assertEqual(self.get(Origin="https://untrusted.example")[0], 403)
        self.assertEqual(self.get("/api/snapshot?" + "x=1&" * 9)[0], 400)
        self.assertEqual(self.get("/../server.py")[0], 404)
        self.source.read.assert_not_called()

    def test_static_assets(self):
        assets = {"/": "text/html", "/style.css": "text/css", "/logo.svg": "image/svg+xml"}
        for name in ("app", "series", "chart"):
            assets[f"/{name}.js"] = "text/javascript"
        for path, mime in assets.items():
            with self.subTest(path=path):
                status, headers, body = self.get(path)
                self.assertEqual(status, 200)
                self.assertEqual(headers.get_content_type(), mime)
                self.assertTrue(body)


class CommandTests(unittest.TestCase):
    def test_help(self):
        with patch("sys.argv", ["seedplot", "--help"]), patch("sys.stdout", new_callable=io.StringIO) as out:
            with self.assertRaises(SystemExit) as exc:
                main()
        self.assertEqual(exc.exception.code, 0)
        self.assertIn("--tensorboard", out.getvalue())

    def test_source_selection(self):
        for args, kind, interval in (
            ([], DemoSource, 5),
            (["--demo", "--interval", "9"], DemoSource, 9),
            (["logs", "--step", "epoch"], FileSource, 30),
            (["--tensorboard", "http://localhost:6006"], TensorBoardSource, 30),
        ):
            with self.subTest(args=args), patch("seedplot.__main__.serve") as serve:
                with patch("sys.argv", ["seedplot", *args, "--no-browser"]):
                    main()
                self.assertIsInstance(serve.call_args.args[0], kind)
                self.assertEqual(serve.call_args.kwargs["interval"], interval)
                self.assertFalse(serve.call_args.kwargs["open_browser"])

    @patch("seedplot.server.ThreadingHTTPServer")
    def test_usage_errors(self, http_server):
        for args in (
            ["--step", "epoch"], ["--pattern", "abc"], ["logs", "--demo"],
            ["--port", "65536"], ["--interval", "0"], ["--tensorboard", "https://example.org"],
        ):
            with self.subTest(args=args), patch("sys.argv", ["seedplot", *args, "--no-browser"]):
                with patch("sys.stderr", new_callable=io.StringIO) as err, self.assertRaises(SystemExit) as exc:
                    main()
                self.assertEqual(exc.exception.code, 2)
                self.assertIn("seedplot", err.getvalue())
        http_server.assert_not_called()

    def test_demo_grows_without_changing_history(self):
        with patch("seedplot.demo.time.monotonic", side_effect=[10, 10, 16]):
            demo = DemoSource()
            first, warnings = demo.read()
            later, _ = demo.read()
        self.assertFalse(warnings)
        self.assertEqual(len(first), 18)
        self.assertEqual({seed for _, seed in first}, {"0", "1", "2"})
        for run, metrics in first.items():
            self.assertEqual(set(metrics), {"train/return", "train/loss", "eval/success_rate"})
            old, new = metrics["train/return"], later[run]["train/return"]
            self.assertGreater(len(new), len(old))
            self.assertTrue(old.items() <= new.items())
