"""Command line entry point."""

import argparse
from pathlib import Path

from .demo import DemoSource
from .server import serve


def main():
    parser = argparse.ArgumentParser(
        prog="seedplot", description="Compare training curves in your browser. Defaults to a local demo."
    )
    group = parser.add_mutually_exclusive_group()
    group.add_argument("path", nargs="?", type=Path, help="log file or directory to watch")
    group.add_argument("--demo", action="store_true", help="show synthetic runs")
    group.add_argument("--tensorboard", metavar="URL", help="local TensorBoard HTTP server")
    parser.add_argument("--step", help="step column for file inputs")
    parser.add_argument("--pattern", help="regex with named method and optional seed groups")
    parser.add_argument("--title", default="", help="dashboard title")
    parser.add_argument("--metric", help="initial metric name or TensorBoard scalar tag")
    parser.add_argument("--port", type=int, default=6040, help="local port (default 6040, 0 for auto)")
    parser.add_argument("--interval", type=int, help="seconds between refreshes (default 30, demo 5)")
    parser.add_argument("--no-browser", action="store_true", help="only print the local URL")
    args = parser.parse_args()
    if args.step and not args.path:
        parser.error("--step requires a file or directory")
    try:
        interval = args.interval
        if args.path:
            from .files import FileSource

            source = FileSource(args.path, step=args.step, pattern=args.pattern)
        elif args.tensorboard:
            from .tensorboard import TensorBoardSource

            source = TensorBoardSource(args.tensorboard, pattern=args.pattern)
        else:
            if args.pattern:
                parser.error("--pattern requires a log path or --tensorboard")
            source = DemoSource()
            if interval is None:
                interval = 5
        serve(
            source, title=args.title, port=args.port, interval=30 if interval is None else interval,
            metric=args.metric, open_browser=not args.no_browser
        )
    except (ValueError, OSError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
