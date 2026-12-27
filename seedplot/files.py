"""Load local training logs without importing any training framework."""

import csv
import json
import math
import os
import re
import stat
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Iterator, TextIO

Run = tuple[str, str]
Series = dict[Run, dict[str, dict[int, float]]]
_STEPS = ("global_step", "step", "steps", "epoch")
_UPDATE = re.compile(r"update_(\d+)\.json", re.I)
_SEED = re.compile(r"(?:(.+?)[._-])?s(?:eed)?[_-]?(\d+)", re.I)


def compile_pattern(pattern: str | None = None) -> re.Pattern[str] | None:
    if pattern is None:
        return None
    try:
        compiled = re.compile(pattern)
    except re.error as exc:
        raise ValueError(f"Invalid run pattern ({exc})") from exc
    if "method" not in compiled.groupindex:
        raise ValueError("Run pattern needs a named group (?P<method>...)")
    return compiled


def infer_run(name: str, pattern: re.Pattern[str] | None = None) -> Run | None:
    """Identify a method and seed from a file or TensorBoard run name."""
    if pattern is not None:
        match = pattern.search(name)
        if not match or not match["method"]:
            return None
        return match["method"], match.groupdict().get("seed") or "0"

    parts = name.strip("/").split("/")
    for i in reversed(range(len(parts))):
        match = _SEED.fullmatch(parts[i])
        if match:
            method = match[1]
            if not method:
                # Accept both method/seed_1 and seed_1/method.
                method = parts[i - 1] if i else (parts[1] if len(parts) > 1 else "run")
            return method, match[2]
    return name, "0"


def _file_run(path: Path, relative: str, pattern: re.Pattern[str] | None) -> Run | None:
    if pattern is not None:
        return infer_run(relative, pattern)
    name = relative[: -len(path.suffix)]
    if path.stem.lower() in {"metrics", "progress"} or _UPDATE.fullmatch(path.name):
        name = relative.rpartition("/")[0] or path.parent.name
        seed = _SEED.fullmatch(name)
        if seed and not seed[1]:
            name = f"{path.parent.parent.name}/{name}"
    return infer_run(name or "run")


def _records(stream: TextIO, suffix: str) -> Iterator[dict | None]:
    """A malformed row yields None, preserving valid rows in the same file."""
    if suffix == ".csv":
        reader = csv.DictReader(stream, strict=True)
        if reader.fieldnames:
            reader.fieldnames = [name.strip() for name in reader.fieldnames]
        while True:
            try:
                row = next(reader)
            except StopIteration:
                break
            except csv.Error:
                # For instance, the writer may still be inside a quoted field.
                yield None
                continue
            yield None if None in row or None in row.values() else row
    else:
        lines = [stream.read()] if suffix == ".json" else stream
        for line in lines:
            if not line.strip():
                continue
            try:
                obj = json.loads(line)
            except (ValueError, RecursionError):
                obj = None
            yield obj if isinstance(obj, dict) else None


def number(value: object) -> float | None:
    """Convert finite numeric text and JSON numbers only."""
    if isinstance(value, bool) or not isinstance(value, (str, int, float)):
        return None
    try:
        result = float(value)
    except (OverflowError, ValueError):
        return None
    return result if math.isfinite(result) else None


def step_number(value: object) -> int | None:
    """Keep only integer steps a browser can distinguish exactly."""
    x = number(value)
    if x is None or not x.is_integer() or abs(x) >= 2**53:
        return None
    return int(x)


def _label(value: object, default: str) -> str:
    if isinstance(value, (str, int, float)) and not isinstance(value, bool):
        return str(value).strip() or default
    return default


@dataclass(slots=True)
class _Log:
    stamp: tuple[int, ...]
    # Most update_N.json files contain one row with many metrics. Cache rows
    # instead of allocating a separate one-point dictionary for each metric.
    rows: list[tuple[Run, int, dict[str, float]]]
    invalid: int = 0


def _load(path: Path, stamp: tuple[int, ...], run: Run, step: str | None) -> _Log:
    log = _Log(stamp, [])
    with path.open(encoding="utf-8-sig", errors="replace", newline="") as stream:
        try:
            for row in _records(stream, path.suffix.lower()):
                if not row:
                    log.invalid += 1
                    continue
                key = step or next((name for name in _STEPS if name in row), None)
                x = step_number(row.get(key))
                if x is None:
                    log.invalid += 1
                    continue
                method = _label(row.get("method"), run[0])
                seed = _label(row.get("seed"), run[1])
                # JSON parsers create fresh keys on each line. Share identical
                # labels across cached rows of long-running experiments.
                metrics = {
                    sys.intern(name): y
                    for name, value in row.items()
                    if name and name not in (key, "method", "seed")
                    and (y := number(value)) is not None
                }
                # An observed seed with no values must still count toward the
                # required set of seeds when the dashboard computes a mean.
                log.rows.append(((method, seed), x, metrics))
        except csv.Error:  # Unreadable CSV header.
            log.invalid += 1
    return log


def _linked(info: os.stat_result) -> bool:
    # A Windows directory junction can lead outside the selected tree.
    attrs = getattr(info, "st_file_attributes", 0)
    return stat.S_ISLNK(info.st_mode) or bool(attrs & stat.FILE_ATTRIBUTE_REPARSE_POINT)


def _order(entry: os.DirEntry):
    # For duplicate steps, update_10 should supersede update_9.
    update = _UPDATE.fullmatch(entry.name)
    return (1, int(update[1])) if update else (0, entry.name)


def _logs(
    path: Path, info: os.stat_result, relative: str, warnings: list[str]
) -> Iterator[tuple[Path, str, os.stat_result]]:
    if _linked(info):
        return
    if stat.S_ISREG(info.st_mode):
        if path.suffix.lower() in {".csv", ".jsonl", ".ndjson"} or _UPDATE.fullmatch(path.name):
            yield path, relative or path.name, info
        return
    if not stat.S_ISDIR(info.st_mode):
        return
    try:
        with os.scandir(path) as entries:
            children = sorted(entries, key=_order)
    except OSError:
        warnings.append(f"Cannot list {relative or path.name}")
        return
    for entry in children:
        if entry.name.startswith("."):
            continue
        name = f"{relative}/{entry.name}" if relative else entry.name
        try:
            child = entry.stat(follow_symlinks=False)
        except OSError:
            warnings.append(f"Cannot inspect {name}")
            continue
        yield from _logs(Path(entry.path), child, name, warnings)


class FileSource:
    """Read one log or a tree of logs. Rescan on refresh to pick up new runs."""

    def __init__(self, path: Path, step: str | None = None, pattern: str | None = None):
        self.path = Path(path).expanduser().absolute()
        self.step = step
        self.pattern = compile_pattern(pattern)
        self._cache: dict[str, _Log] = {}

    def read(self) -> tuple[Series, list[str]]:
        try:
            root = self.path.lstat()
        except OSError:
            return {}, [f"Cannot access {self.path.name}"]

        warnings: list[str] = []
        runs: Series = {}
        fresh: dict[str, _Log] = {}
        for path, name, info in _logs(self.path, root, "", warnings):
            stamp = (info.st_size, info.st_mtime_ns, info.st_ctime_ns, info.st_ino)
            log = self._cache.get(name)
            if log is None or log.stamp != stamp:
                run = _file_run(path, name, self.pattern)
                if run is None:
                    continue
                try:
                    log = _load(path, stamp, run, self.step)
                except OSError:
                    warnings.append(f"Cannot read {name}")
                    continue
            fresh[name] = log
            if log.invalid:
                noun = "row" if log.invalid == 1 else "rows"
                warnings.append(f"{name} — skipped {log.invalid} invalid or incomplete {noun}")
            for run, x, metrics in log.rows:
                target = runs.setdefault(run, {})
                for metric, value in metrics.items():
                    target.setdefault(metric, {})[x] = value
        self._cache = fresh
        if not fresh and not warnings:
            warnings.append("No matching log files found")
        return runs, warnings
