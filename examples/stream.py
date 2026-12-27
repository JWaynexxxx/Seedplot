"""Append synthetic runs to a new JSONL file so you can watch it grow."""

import json
import math
import random
import time
from pathlib import Path


def main():
    folder = Path("runs")
    folder.mkdir(exist_ok=True)
    path = folder / f"example-{time.time_ns()}.jsonl"
    print(f"Run in another terminal: python -m seedplot {path} --interval 2", flush=True)
    rng = random.Random(42)
    with path.open("x", encoding="utf-8") as out:
        for step in range(120):
            for method, rate in [("baseline", 0.02), ("variant", 0.045)]:
                for seed in range(3):
                    loss = math.exp(-rate * step) + rng.uniform(0.0, 0.15)
                    row = dict(method=method, seed=seed, step=step, loss=loss, reward=1 - loss)
                    out.write(json.dumps(row) + "\n")
            out.flush()
            time.sleep(1)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        pass
