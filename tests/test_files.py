import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from seedplot.files import FileSource, infer_run


class FileSourceTest(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)

    def write(self, name, text):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8", newline="")
        return path

    def test_wide_csv_overrides_file_name_and_preserves_sparse_updates(self):
        path = self.write(
            "fallback_s4.CSV",
            "\ufeffmethod,seed, global_step ,accuracy,loss,text\r\n"
            '"学,习",19,1.0,0.6,0.7,hello\r\n'
            '"学,习",19,1,0.9,NaN,world\r\n'
            ",,200,0.7,-inf,ok\r\n",
        )
        runs, warnings = FileSource(path).read()
        self.assertEqual(warnings, [])
        self.assertEqual(
            runs,
            {
                ("学,习", "19"): {"accuracy": {1: 0.9}, "loss": {1: 0.7}},
                ("fallback", "4"): {"accuracy": {200: 0.7}},
            },
        )

    def test_infer_methods_and_seeds(self):
        self.assertEqual(infer_run("PPO_s0"), ("PPO", "0"))
        self.assertEqual(infer_run("SAC/seed_12"), ("SAC", "12"))
        self.assertEqual(infer_run("Atlas_s1/subpath"), ("Atlas", "1"))
        self.assertEqual(infer_run("base"), ("base", "0"))
        self.write("A/seed-0/metrics.csv", "step,y\n1,5")
        self.write("A/s1/progress.csv", "steps,y\n1,6")
        self.write("A_seed_2.jsonl", '{"epoch":1,"y":7}')
        self.write("B/metrics.ndjson", '{"global_step":1,"y":8}')
        self.write("ignored.json", '{"step":1,"private":9}')
        self.write(".hidden/hidden.csv", "step,y\n1,10")
        runs, warnings = FileSource(self.root).read()
        self.assertEqual(warnings, [])
        self.assertEqual(
            {run: data["y"][1] for run, data in runs.items()},
            {("A", "0"): 5, ("A", "1"): 6, ("A", "2"): 7, ("B", "0"): 8},
        )

    def test_jsonl_skips_invalid_rows_and_values(self):
        path = self.write(
            "test.jsonl",
            '\ufeff{"step":1, "reward":"2", "seed":0, "flag":true, "loss":null}\n'
            '{"step":2, "reward":-3, "loss":NaN, "other":{"a":2}}\n'
            '{"step":true,"reward":3}\n'
            '{"step":1.5,"reward":4}\n'
            '{"step":9007199254740992,"reward":3}\n'
            '[2,3,4]\n\n'
            '{"step":5,"reward":1e2}\n'
            '{"step":6,"reward":',
        )
        source = FileSource(path)
        runs, warnings = source.read()
        self.assertIn("5 invalid", warnings[0])
        self.assertEqual(runs, {("test", "0"): {"reward": {1: 2, 2: -3, 5: 100}}})
        with path.open("a", encoding="utf-8") as stream:
            stream.write("4}\n")
        self.assertEqual(source.read()[0][("test", "0")]["reward"][6], 4)

    def test_custom_regex_and_step(self):
        self.write("logs/trial-3/plan-a/data.csv", "time,x\n7,9")
        self.write("junk.csv", "time,x\n8,8")
        source = FileSource(
            self.root, step="time", pattern=r"trial-(?P<seed>\d+)/(?P<method>[\w-]+)/data\.csv$"
        )
        self.assertEqual(source.read(), ({("plan-a", "3"): {"x": {7: 9}}}, []))
        source = FileSource(self.root, step="time", pattern=r"^(?P<method>junk)")
        self.assertEqual(source.read(), ({("junk", "0"): {"x": {8: 8}}}, []))
        for invalid in ("(", "(?P<seed>.+)"):
            with self.assertRaises(ValueError):
                FileSource(self.root, pattern=invalid)

    def test_missing_value_still_identifies_seed(self):
        path = self.write("Atlas_s8.csv", "epoch,loss\n1,NaN\n2,\n")
        self.assertEqual(FileSource(path).read(), ({("Atlas", "8"): {}}, []))

    def test_per_update_objects_and_cached_refresh(self):
        self.write("PPO_s7/update_1.json", '{\n "steps": 1,\n "train_return": 5\n}')
        second = self.write("PPO_s7/update_2.json", '{"steps":2,"train_return":8}')
        source = FileSource(self.root)
        expected = {("PPO", "7"): {"train_return": {1: 5, 2: 8}}}
        self.assertEqual(source.read(), (expected, []))
        with patch.object(Path, "open", side_effect=AssertionError("unexpected re-read")):
            self.assertEqual(source.read(), (expected, []))
        second.unlink()
        self.write("PPO_s7/update_3.json", '{"steps":3,"train_return":9}')
        self.assertEqual(source.read(), ({("PPO", "7"): {"train_return": {1: 5, 3: 9}}}, []))

    def test_seed_first_layout_and_direct_metrics_file(self):
        self.write("s0/Atlas/update_1.json", '{"steps":1,"reward":8}')
        self.write("s0/Luna/update_1.json", '{"steps":1,"reward":0}')
        runs, warnings = FileSource(self.root).read()
        self.assertEqual(warnings, [])
        self.assertEqual(set(runs), {("Atlas", "0"), ("Luna", "0")})
        path = self.write("Nova/seed_7/metrics.csv", "step,y\n1,2\n")
        self.assertEqual(FileSource(path).read(), ({("Nova", "7"): {"y": {1: 2}}}, []))

    def test_later_update_supersedes_a_repeated_step(self):
        self.write("Atlas/update_9.json", '{"step":5,"reward":1,"loss":4}')
        self.write("Atlas/update_10.json", '{"step":5,"reward":8}')
        self.assertEqual(
            FileSource(self.root).read(),
            ({("Atlas", "0"): {"reward": {5: 8}, "loss": {5: 4}}}, []),
        )

    def test_malformed_csv_record_between_valid_rows(self):
        path = self.write("trial.csv", 'step,y\n1,2\n2,"bad"record\n3,8\n')
        runs, warnings = FileSource(path).read()
        self.assertEqual(runs, {("trial", "0"): {"y": {1: 2, 3: 8}}})
        self.assertIn("1 invalid", warnings[0])

    def test_discovery_rewrite_and_partial_csv(self):
        source = FileSource(self.root / "new")
        self.assertTrue(source.read()[1])
        self.write("new/bad.csv", "bad,y\n0,2\n")
        self.write("new/good.csv", 'step,y\n1,8\n2,"')
        runs, warnings = source.read()
        self.assertEqual(len(warnings), 2)
        self.assertEqual(runs, {("good", "0"): {"y": {1: 8}}})
        self.write("new/good.csv", "step,y\n3,7\n")
        self.assertEqual(source.read()[0], {("good", "0"): {"y": {3: 7}}})

    def test_no_link_traversal(self):
        file = self.write("private/a.csv", "step,z\n1,11\n")
        public = self.write("logs/ok.csv", "step,y\n1,5\n").parent
        try:
            (public / "private").symlink_to(file.parent, target_is_directory=True)
            (public / "link.csv").symlink_to(file)
        except OSError as exc:
            if getattr(exc, "winerror", None) != 1314:
                raise
            # Windows without Developer Mode still permits directory junctions.
            import _winapi

            _winapi.CreateJunction(str(file.parent), str(public / "junction"))
        self.assertEqual(FileSource(public).read(), ({("ok", "0"): {"y": {1: 5}}}, []))
