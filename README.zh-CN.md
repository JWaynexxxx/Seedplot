# Seedplot

[English](README.md) · Python 3.10 及以上 · 运行时仅需 Python 标准库和现代浏览器

在本机实时比较多组训练曲线。可以查看单个随机种子、叠加全部运行，或按方法对多个种子求均值。支持 CSV、JSONL 和本机 TensorBoard，读取过程不会修改训练日志。

![六种方法、每种三个随机种子的合成数据示例](docs/preview.png)

## 快速体验

在仓库根目录运行以下命令即可体验，无需安装依赖或构建前端。

```sh
python -m seedplot --demo
```

若浏览器没有自动弹出，请打开 [本地看板](http://127.0.0.1:6040/)。演示数据包含六种方法，每种三个种子，所有数值均为合成示例，不代表算法实际表现。按 Ctrl+C 停止服务。

如需在任意目录使用 `seedplot` 命令，在仓库根目录执行 `python -m pip install .`。点击页面右上角的语言按钮即可切换界面语言。

## 接入自己的实验

**不需要先转成 CSV。** 先看训练程序已经输出了哪些文件，再选择对应的命令。

| 数据来源 | 在仓库根目录执行 |
| --- | --- |
| 自带的示例 CSV | `python -m seedplot examples/metrics.csv` |
| 含 CSV、JSONL、NDJSON 或 `update_1.json` 等文件的目录 | `python -m seedplot runs --interval 5` |
| 自定义步数字段的 JSONL | `python -m seedplot run.jsonl --step iteration --metric loss` |
| TensorBoard Event 文件 | 先按下文启动 TensorBoard，再用 `--tensorboard` 连接 |

想测试边写边读，可先运行 `python examples/stream.py`，然后在另一个终端执行它打印的命令。示例脚本会在 `runs/` 下新建 JSONL 文件，每秒写入一步，共 120 步。结束后文件会保留，方便检查。

用 `--title "实验对比"` 指定标题，`--port 0` 自动选择空闲端口，`--no-browser` 禁止自动打开浏览器。真实日志默认每 30 秒刷新，演示模式每 5 秒刷新。运行 `python -m seedplot --help` 查看完整参数。

### TensorBoard Event 文件

如果训练目录里有 `events.out.tfevents.*`，Seedplot 可以通过本机 TensorBoard 读取其中的**标量指标**。直接运行 `python -m seedplot runs` 会跳过 Event 文件。已有 TensorBoard 服务时，直接从第 2 步开始。

```text
runs/
├── PPO_s0/events.out.tfevents.…
├── PPO_s1/events.out.tfevents.…
└── PPO_s2/events.out.tfevents.…
```

1. 在装有 TensorBoard 的终端中运行以下命令。将 `runs` 换成包含各次运行的父目录，并保持服务运行。只有这条接入方式需要 TensorBoard，缺少时可执行 `python -m pip install tensorboard`。

   ```sh
   tensorboard --logdir runs --host 127.0.0.1 --port 6006
   ```

2. 在另一个终端进入 Seedplot 仓库根目录，连接上一步的服务。如果 TensorBoard 用的是其他端口，请相应替换 `6006`。

   ```sh
   python -m seedplot --tensorboard http://127.0.0.1:6006 --interval 5
   ```

3. 打开 [Seedplot 看板](http://127.0.0.1:6040/)，在指标菜单选择训练程序记录的标量。上面的目录会识别为 PPO 的三个种子。若均值曲线为空，可切换到「全部种子分线」，检查各个种子是否在相同步数记录了这个指标。

Seedplot 每次刷新都会从 TensorBoard 的 HTTP 标量接口重新获取标签，仅拉取当前指标的数值。可用点数受 TensorBoard 采样设置影响。如果多个运行对应相同的方法、种子和指标，面板会提示冲突，并保留按运行名排序后的第一组。

### 日志格式与分组

文件使用 UTF-8 编码。每行包含整数步数和一个或多个数值指标。以下两行可放在同一个 `.jsonl` 或 `.ndjson` 文件中。

```jsonl
{"method":"PPO","seed":0,"step":100,"reward":4.1,"loss":0.3}
{"method":"PPO","seed":1,"step":100,"reward":4.7,"loss":0.2}
```

CSV 表头使用相同字段。也可以将每次更新写成单独的 JSON 对象，文件名依次为 `update_1.json`、`update_2.json` 等。

- 自动依次查找 `global_step`、`step`、`steps`、`epoch`，也可用 `--step` 指定。其余顶层有限数值字段会出现在指标菜单中。
- 如果行内有 `method` 和 `seed`，优先使用行内字段。否则从路径推断，例如 `PPO_s0.csv`、`PPO/seed_1/metrics.csv` 和 `PPO_seed_2.jsonl` 会归为同一方法的三个种子。缺省种子为 `0`。
- 自定义路径可用 Python 正则表达式。必须有 `method` 命名组，`seed` 命名组可选。匹配对象是带扩展名的相对文件路径或 TensorBoard 运行名，路径分隔符统一为 `/`。未匹配的输入会跳过。
- 相同方法、种子、指标和步数重复出现时，文件模式保留最后读到的有效数值。不同实验请使用不同的分组名。格式错误会提示，缺失值和非有限数值会跳过。未变化的文件会复用内存缓存，文件发生变化时重新解析。

例如，按以下方式将 `runs/trial-7/PPO/metrics.csv` 和 `runs/trial-8/PPO/metrics.csv` 分到同一个方法下。

```sh
python -m seedplot runs --pattern "trial-(?P<seed>[0-9]+)/(?P<method>[^/]+)/metrics[.]csv$"
```

### 读图与导出

1. **多种子均值**只保留该方法所有已发现种子都记录的步数。缺少某个种子的值时，该步不参与均值。如果不同种子的记录时间差异很大，可切换到某个种子或「全部种子分线」。
2. 在上述步数上分别对每个种子计算向后滑动平均，开头不足窗口时取已有点。主线为各种子的算术均值，阴影为平滑后的种子间总体标准差（±1σ）。选择「原始值」可关闭平滑。
3. **仅共同步数**会在平滑后，进一步取可见非空曲线的步数交集，不插值。拖动图表可放大区间，双击重置。悬停可查看各曲线最近记录的数值和实际步数。单击图例切换显示，按住 Shift 单击可只看一种方法。
4. **统计摘要**和 CSV 对应可见曲线及缩放区间。可点击表头排序。CSV 会保存种子数、平滑窗口、步数、数值和总体标准差。PNG 会保存带图例的高清图表。

### 自定义 Python 数据源

当前版本不会从 `.pt` 模型文件还原训练曲线，也不会自动捕获终端输出。Seedplot 暂未提供 `seedplot.log()` 写入接口。如果训练脚本只打印指标，可以参考 [JSONL 写入示例](examples/stream.py) 将数值逐行写入文件。

如果日志格式不同，可以实现 `read()`。浏览器每次请求都会触发读取。返回以 `(方法名, 种子)` 为键的字典，以及提示信息列表。

```python
from seedplot import serve

class Source:
    def read(self):
        return {("baseline", "0"): {"loss": {1: 0.7, 2: 0.4, 3: 0.3}}}, []

serve(Source(), title="实验对比", metric="loss", interval=10)
```

### 使用范围与测试

服务只监听本机 IPv4 回环地址，同一台机器上的其他用户或进程也可能访问。建议指定专用日志目录，把实验数据、导出文件、凭据和含本机路径的脚本保存在仓库外。浏览器会收到所选指标的全部数据点以便精确对齐。数据量大时可缩小输入目录或用 `--pattern` 过滤。

运行 `python -m unittest discover -s tests -v` 测试数据读取、服务和命令行。安装 Node.js 22 或更高版本后，运行 `node --test tests/series.test.mjs` 测试曲线计算和 CSV 导出。日常使用无需 Node.js。
