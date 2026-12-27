# Seedplot

[简体中文](README.zh-CN.md) · Python 3.10+ · No runtime dependencies

Compare live training curves from CSV, JSONL or a local TensorBoard server. Inspect a single seed, overlay individual runs, or compare means at steps shared by every seed of a method. The dashboard runs on your machine and reads logs without changing them.

![Seedplot showing six synthetic experiments with three seeds each](docs/preview.png)

## Start in one command

From the repository root, run

```sh
python -m seedplot --demo
```

Open [127.0.0.1:6040](http://127.0.0.1:6040/) if the browser doesn't open automatically. The demo generates synthetic data for six methods and three seeds. The scores are fictional. Stop the server with Ctrl+C.

To use the `seedplot` command from any directory, install from this checkout with `python -m pip install .`. There is no frontend build step.

## Watch experiments

**CSV is optional.** Pick the command that matches the files your training script already writes.

| Input | Command from this checkout |
| --- | --- |
| Included CSV | `python -m seedplot examples/metrics.csv` |
| Directory with CSV, JSONL, NDJSON or numbered `update_1.json` files | `python -m seedplot runs --interval 5` |
| A single log with a custom step field | `python -m seedplot run.jsonl --step iteration --metric loss` |
| TensorBoard event files | Start TensorBoard as shown below, then connect with `--tensorboard` |

Try a live file by running `python examples/stream.py`. In another terminal, run the command it prints. The example creates a new file under `runs/`, writes 120 steps and leaves it there for inspection.

Use `--title "Experiment A"` to name the view, `--port 0` to pick an available port or `--no-browser` on a headless host. The default polling interval is 30 seconds for real logs and 5 seconds for the demo. See `python -m seedplot --help`.

### TensorBoard event files

Seedplot reads **scalar metrics** from `events.out.tfevents.*` through a local TensorBoard server. The directory command `python -m seedplot runs` skips event files. If TensorBoard is already running, start at step 2.

```text
runs/
├── PPO_s0/events.out.tfevents.…
├── PPO_s1/events.out.tfevents.…
└── PPO_s2/events.out.tfevents.…
```

1. In a terminal with TensorBoard installed, replace `runs` with the parent directory of your runs and leave this server running. Only this input mode requires TensorBoard. Install it with `python -m pip install tensorboard` if needed.

   ```sh
   tensorboard --logdir runs --host 127.0.0.1 --port 6006
   ```

2. Open a second terminal in the Seedplot repository root. Connect to the server, replacing `6006` if TensorBoard uses another port.

   ```sh
   python -m seedplot --tensorboard http://127.0.0.1:6006 --interval 5
   ```

3. Open the [Seedplot dashboard](http://127.0.0.1:6040/) and select a logged scalar from the metric menu. The example directories form one PPO group with three seeds. If the mean is empty, switch to **All seeds** to check whether every seed logged the metric at the same steps.

Seedplot discovers tags on each refresh through TensorBoard's HTTP scalars plugin and fetches the selected metric. Available points depend on TensorBoard sampling. Runs mapping to identical method, seed and tag keys produce a warning. The first matching run in sorted order is used.

### Log format

Use UTF-8. Each row needs an integer step and one or more numeric metrics. These two lines could be part of one `.jsonl` or `.ndjson` file.

```jsonl
{"method":"PPO","seed":0,"step":100,"reward":4.1,"loss":0.3}
{"method":"PPO","seed":1,"step":100,"reward":4.7,"loss":0.2}
```

CSV uses the same fields in the header. Seedplot also reads a single JSON object per file named `update_1.json`, `update_2.json`, etc.

- Step detection checks `global_step`, `step`, `steps`, then `epoch`. Use `--step` to override it. Other top-level finite numeric fields appear in the metric menu.
- Explicit `method` and `seed` fields override path inference. Examples such as `PPO_s0.csv`, `PPO/seed_1/metrics.csv` and `PPO_seed_2.jsonl` form one method with three seeds. Unspecified seeds default to `0`.
- For a different layout, use a Python regular expression with a named `method` group and an optional `seed` group. It searches relative file paths with forward slashes, including extensions, or TensorBoard run names. Nonmatching inputs are skipped.
- The last valid value read for each method, seed, metric and step wins. Choose distinct method and seed pairs for independent runs. Malformed rows produce diagnostics. Missing and nonfinite values are skipped. Unchanged files are cached in memory. Changed files are parsed again on refresh.

For example, group `runs/trial-7/PPO/metrics.csv` and `runs/trial-8/PPO/metrics.csv` with

```sh
python -m seedplot runs --pattern "trial-(?P<seed>[0-9]+)/(?P<method>[^/]+)/metrics[.]csv$"
```

### Read the chart

1. **Seed mean** keeps the exact intersection of steps across all discovered seeds of each method. A missing value removes that step from the method's mean. With sparse or asynchronous logs, choose a single seed or **All seeds** to inspect the raw schedules.
2. The trailing moving average is computed separately per seed on that grid, using shorter windows at the start. The line is the arithmetic mean and the band is one population standard deviation across the smoothed seeds. Choose **Raw** to disable smoothing.
3. **Common steps** further intersects the visible, nonempty lines after smoothing. Seedplot never interpolates. Drag horizontally to zoom and double-click to reset. Hover to see each line's nearest recorded step. Click a method to toggle it or Shift-click to isolate it.
4. The sortable summary and CSV use the visible lines and zoom range. The CSV includes the seed count, smoothing window and population standard deviation. PNG saves a high-resolution chart with a legend.

### Custom Python source

Seedplot cannot recover training curves from `.pt` checkpoints or capture terminal output automatically. There is no `seedplot.log()` writer in this version. If your training script only prints metrics, follow the [JSONL writer example](examples/stream.py) to save each record as a line of JSON.

For other formats, implement a reader and pass it to `serve`. The server calls `read()` each time a browser requests a snapshot. Return a mapping keyed by `(method, seed)` and a list of diagnostic strings.

```python
from seedplot import serve

class Source:
    def read(self):
        return {("baseline", "0"): {"loss": {1: 0.7, 2: 0.4, 3: 0.3}}}, []

serve(Source(), title="Experiment A", metric="loss", interval=10)
```

### Local use and testing

The server listens on IPv4 loopback only. Use a dedicated log directory. Other local users or processes can read the dashboard while it runs. Keep experiments, exports, credentials and private adapters outside the public repository. For large datasets, narrow the input directory or use `--pattern`. The browser receives the entire selected metric for exact step matching.

Run `python -m unittest discover -s tests -v` for the loaders, server and CLI. With Node.js 22+ installed, `node --test tests/series.test.mjs` checks aggregation and CSV export. Neither test suite needs a training framework.
