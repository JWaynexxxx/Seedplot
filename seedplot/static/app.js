import { makeLines, summarize, compare, toCSV } from "./series.js";
import { Plot, spark, picture, fmt } from "./chart.js";

const $ = id => document.getElementById(id);
const node = (name, text) => {
  const el = document.createElement(name);
  if (text != null) el.textContent = text;
  return el;
};
const icons = {
  language: "M2 5h12 M8 3v2 M12 5c-1 6-4 9-9 12 M5 9q2 4 6 6 M12 21l5-12 5 12 M14 17h6",
  moon: "M20.6 14.4A9 9 0 0 1 9.6 3.4 9 9 0 1 0 20.6 14.4Z",
  sun: "M17 12a5 5 0 1 1-10 0 5 5 0 0 1 10 0 M12 2v2m0 16v2M2 12h2m16 0h2M5 5l1 1m12 12 1 1M5 19l1-1M18 6l1-1",
  pause: "M8 5v14m8-14v14", play: "M6 4v16l13-8Z",
  refresh: "M21 4v6h-6M3 20v-6h6M20 9A8.5 8.5 0 0 0 4 8 M4 15a8.5 8.5 0 0 0 16 1",
  download: "M12 3v12m-5-5 5 5 5-5M4 15v4a1 1 0 0 0 1 1h14a1 1 0 0 0 1-1v-4",
  chevron: "m6 9 6 6 6-6", table: "M3 4h18v16H3ZM3 10h18M3 15h18M10 10v10",
  picture: "M3 4h18v16H3ZM3 18l6-6 4 4 3-3 5 5M14 9a1.5 1.5 0 1 0 3 0 1.5 1.5 0 1 0-3 0",
  metric: "M2 12h5l3-9 4 18 3-9h5",
  layers: "m12 3 10 5-10 5L2 8Zm-10 9 10 5 10-5M2 16l10 5 10-5",
  wave: "M2 8q3-4 6 0t6 0 7 0M2 15q3-4 6 0t6 0 7 0",
  expand: "M9 4H4v5m11-5h5v5M4 15v5h5m11-5v5h-5",
  collapse: "M4 9h5V4m11 5h-5V4M4 15h5v5m11-5h-5v5",
  info: "M22 12a10 10 0 1 1-20 0 10 10 0 0 1 20 0M12 11v5m0-9v.5",
  reset: "M3 4v6h6M4 9a8.5 8.5 0 1 1 .5 7",
};
function icon(el, name) {
  const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  const path = document.createElementNS(svg.namespaceURI, "path");
  svg.setAttribute("viewBox", "0 0 24 24");
  svg.setAttribute("fill", "none");
  svg.setAttribute("stroke", "currentColor");
  svg.setAttribute("stroke-width", name === "pause" ? "2.7" : "1.8");
  svg.setAttribute("stroke-linecap", "round");
  svg.setAttribute("stroke-linejoin", "round");
  svg.setAttribute("aria-hidden", "true");
  path.setAttribute("d", icons[name]);
  svg.append(path);
  el.replaceChildren(svg);
}
document.querySelectorAll("[data-icon]").forEach(el => icon(el, el.dataset.icon));

const labels = {
  title: ["训练对比", "Training comparison"], live: ["实时", "Live"], paused: ["已暂停", "Paused"],
  pause: ["暂停自动刷新", "Pause automatic refresh"], play: ["恢复自动刷新", "Resume automatic refresh"],
  refresh: ["立即刷新", "Refresh now"], offline: ["离线", "Offline"], language: ["English", "简体中文"],
  moon: ["深色模式", "Dark theme"], sun: ["浅色模式", "Light theme"],
  expand: ["放大图表", "Expand chart"], collapse: ["退出放大", "Exit expanded view"],
  export: ["导出", "Export"], png: ["图表 PNG", "Chart PNG"], csv: ["曲线数据 CSV", "Curve data CSV"],
  demo: ["演示数据", "Demo data"], files: ["本地日志", "Local logs"], custom: ["本地数据", "Local data"],
  metric: ["指标", "Metric"], seed: ["种子视图", "Seed view"], smooth: ["平滑窗口", "Smoothing window"],
  mean: ["多种子均值", "Seed mean"], all: ["全部种子分线", "All seeds"], raw: ["原始值", "Raw"],
  align: ["仅共同步数", "Common steps"], band: ["±1 标准差", "±1 SD"],
  sdInfo: ["显示各方法种子间的总体标准差", "Population standard deviation across seeds"],
  alignInfo: ["只保留所有可见曲线都记录的步数", "Keep exact steps shared by all visible curves"],
  averageNote: ["各方法仅在其全部种子都有记录的步数上取均值。", "Each mean uses steps shared by every seed of that method."],
  allNote: ["颜色区分方法，线型区分种子。", "Colors indicate methods. Line patterns indicate seeds."],
  show: ["全部显示", "Show all"], hide: ["全部隐藏", "Hide all"],
  toggle: ["点击切换，按住 Shift 点击单独显示", "Click to toggle, Shift-click to isolate"],
  hidden: ["所有方法已隐藏", "All methods are hidden"],
  reset: ["重置缩放", "Reset zoom"], zoomHint: ["拖动缩放 · 双击重置", "Drag to zoom · Double-click to reset"],
  summary: ["统计摘要", "Summary"], method: ["方法", "Method"], latest: ["最新值", "Latest"],
  trend: ["走势", "Trend"], count: ["种子数", "Seeds"], step: ["最新步数", "Latest step"],
  x: ["步数", "Step"], min: ["最小值", "Minimum"], max: ["最大值", "Maximum"], avg: ["平均值", "Average"],
  empty: ["未找到有效数据，请检查日志目录、步数字段和指标。", "No data yet. Check the log path, step column and metric."],
  missing: ["没有可对齐的记录。试试选择单个种子或关闭「仅共同步数」。", "No matching steps. Try a single seed or turn off Common steps."],
  failed: ["刷新失败，正在保留上次结果。请检查本地服务。", "Refresh failed. Keeping the last result. Check the local server."],
  loading: ["正在读取数据…", "Loading data…"], warnings: ["条读取提示", "reader messages"],
  omitted: ["条曲线无对应数据", "curves missing data"],
};
let zh = (localStorage.getItem("language") || navigator.language).startsWith("zh");
let dark = localStorage.getItem("theme") === "dark";
let data = null, lines = [], methods = [], seeds = [], zoom = null, paused = false;
let failed = false, timer, request, order = "method", direction = 1;
const hidden = new Set();
const plot = new Plot(range => { zoom = range; render(); });
const t = key => labels[key][zh ? 0 : 1];
const palette = [
  ["#5549e8", "#009982", "#ed7050", "#3682df", "#cc8a0b", "#ab55bd",
   "#0f829f", "#c94977", "#65952c", "#616884"],
  ["#958cff", "#38d3b9", "#ff9077", "#68aaff", "#ffbd4f", "#d78aec",
   "#42c6e3", "#ff75aa", "#a3d755", "#adbbde"],
];
const dashes = [[], [8, 4], [2, 4], [10, 3, 2, 3], [12, 6], [4, 2]];
const colors = new Map();
function lineColor(method) {
  if (!colors.has(method)) colors.set(method, colors.size);
  const i = colors.get(method);
  return palette[+dark][i] || "hsl(" + (i * 137.51 % 360) + " 65% " + (dark ? 68 : 43) + "%)";
}
function mark(name) {
  const m = node("span");
  m.className = "mark";
  m.style.setProperty("--color", lineColor(name));
  return m;
}
function tip(el, text) {
  el.title = text;
  el.setAttribute("aria-label", text);
}
function button(id, name) {
  icon($(id), name);
  tip($(id), t(name));
}
function status() {
  const state = failed ? "offline" : paused ? "paused" : data ? "live" : "loading";
  $("live").textContent = t(state);
  $("state").className = "state " + (failed ? "offline" : paused || !data ? "waiting" : "");
  $("state").title = data ? (zh ? "刷新间隔 " : "Refresh interval ") + data.interval + "s" : "";
  button("pause", paused ? "play" : "pause");
  $("error").hidden = !failed;
  $("error").textContent = t("failed");
}
function options(id, choices, selected) {
  const el = $(id);
  const key = JSON.stringify(choices);
  if (el.dataset.options !== key) {
    el.replaceChildren(...choices.map(([value, text]) => new Option(text, value)));
    el.dataset.options = key;
  }
  if (choices.some(([value]) => value === selected)) el.value = selected;
}
function controls() {
  document.documentElement.classList.toggle("dark", dark);
  document.documentElement.lang = zh ? "zh-CN" : "en";
  document.querySelectorAll("[data-text]").forEach(el => el.textContent = t(el.dataset.text));
  document.querySelectorAll("[data-tip]").forEach(el => tip(el, t(el.dataset.tip)));
  $("language").querySelector("span").textContent = zh ? "EN" : "中";
  tip($("language"), t("language"));
  button("theme", dark ? "sun" : "moon");
  button("expand", $("plot").classList.contains("expanded") ? "collapse" : "expand");
  status();
  $("title").textContent = data?.title || t("title");
  document.title = $("title").textContent + " · Seedplot";
  options("smooth", ["1", "5", "10", "20", "50", "100"].map(n =>
    [n, n === "1" ? t("raw") : n + (zh ? " 点均值" : "-point avg")]), $("smooth").value || "5");
  options("seed", [["mean", t("mean")], ["all", t("all")], ...seeds.map(s =>
    ["seed:" + s, "Seed " + s])], $("seed").value);
  if (!data) { $("empty").textContent = t("loading"); return; }
  $("source").hidden = !!data.link;
  $("upstream").hidden = !data.link;
  if (data.link) $("upstream").href = data.link;
  else $("source").textContent = t(data.source);
  options("metric", data.metrics.map(name => [name, name]), data.metric);
  $("metric").title = data.metric;
  const n = methods.length, r = data.runs.length;
  $("counts").textContent = zh ? n + " 种方法 · " + r + " 次运行"
    : n + (n === 1 ? " method · " : " methods · ") + r + (r === 1 ? " run" : " runs");
  $("warnings").hidden = !data.warningCount;
  $("warnings").querySelector("summary").textContent = data.warningCount + " " + t("warnings");
  $("warnings").querySelector("div").textContent = data.warnings.join("\n");
  render();
}

function legend() {
  const buttons = methods.map(name => {
    const b = node("button");
    b.append(mark(name), node("span", name));
    b.title = t("toggle");
    b.classList.toggle("muted", hidden.has(name));
    b.setAttribute("aria-pressed", String(!hidden.has(name)));
    b.onclick = e => {
      if (e.shiftKey) {
        hidden.clear();
        methods.forEach(m => { if (name !== m) hidden.add(m); });
      } else if (!hidden.delete(name)) hidden.add(name);
      render();
      $("legend").children[methods.indexOf(name)]?.focus({ preventScroll: true });
    };
    return b;
  });
  if (methods.length > 1) {
    const b = node("button", t(hidden.size ? "show" : "hide"));
    b.className = "link";
    b.onclick = () => {
      if (hidden.size) hidden.clear();
      else methods.forEach(m => hidden.add(m));
      render();
    };
    buttons.push(b);
  }
  $("legend").replaceChildren(...buttons);
}

function render() {
  if (!data) return;
  const mode = $("seed").value;
  const align = $("align").checked;
  const band = mode === "mean" && $("band").checked;
  $("band").disabled = mode !== "mean" || seeds.length < 2;
  legend();
  const all = makeLines(data.runs, { mode, hidden, windowSize: +$("smooth").value, align, zoom });
  lines = all.filter(l => l.points.length);
  for (const line of lines) {
    line.color = lineColor(line.method);
    line.dash = mode === "all" ? dashes[seeds.indexOf(line.seed) % dashes.length] : [];
    Object.assign(line, summarize(line.points));
  }
  $("reset").hidden = !zoom;
  $("zoomHint").hidden = !!zoom;
  $("export").disabled = !lines.length;
  $("empty").hidden = !!lines.length;
  $("empty").textContent = t(!data.runs.length || !data.metric ? "empty" : hidden.size === methods.length ? "hidden" : "missing");
  let note = mode === "mean" ? t("averageNote") : mode === "all" ? t("allNote") : "Seed " + mode.slice(5);
  if (lines.length < all.length) note += "  " + (all.length - lines.length) + " " + t("omitted");
  $("note").textContent = note;
  $("chart").setAttribute("aria-label", data.metric + " · " + note);
  plot.render(lines, band, t("x"));
  table();
}

function table() {
  const keys = ["method", "count", "trend", "step", "latest", "min", "max", "avg"];
  const head = node("tr");
  for (const key of keys) {
    const cell = node("th");
    if (key === "trend") cell.textContent = t(key);
    else {
      const b = node("button", t(key));
      if (key === order) {
        cell.setAttribute("aria-sort", direction > 0 ? "ascending" : "descending");
        b.append(direction > 0 ? " ↑" : " ↓");
      }
      b.onclick = () => {
        direction = order === key ? -direction : key === "method" ? 1 : -1;
        order = key;
        table();
      };
      cell.append(b);
    }
    head.append(cell);
  }
  $("columns").replaceChildren(head);
  const sorted = [...lines].sort((a, b) => direction * (order === "method" ?
    compare(a.name, b.name) : a[order === "avg" ? "mean" : order] - b[order === "avg" ? "mean" : order]));
  $("stats").replaceChildren(...sorted.map(l => {
    const row = node("tr");
    const first = node("td");
    first.append(mark(l.method), l.name);
    const trend = node("td"), canvas = node("canvas");
    spark(canvas, l);
    trend.append(canvas);
    row.append(first, node("td", l.count), trend, node("td", l.step.toLocaleString()));
    for (const key of ["latest", "min", "max", "mean"]) {
      const cell = node("td", fmt(l[key], 6));
      cell.className = key;
      cell.title = String(l[key]);
      row.append(cell);
    }
    return row;
  }));
  $("range").textContent = lines.length ? t("x") + " " +
    Math.min(...lines.map(l => l.points[0][0])).toLocaleString() + " – " +
    Math.max(...lines.map(l => l.step)).toLocaleString() : "";
  document.querySelector(".summary").hidden = !lines.length;
}

function schedule() {
  clearTimeout(timer);
  if (!paused) timer = setTimeout(() => refresh(), (data?.interval || 5) * 1000);
}

async function refresh(metric = data?.metric) {
  clearTimeout(timer);
  request?.abort();
  const token = request = new AbortController();
  $("refresh").classList.add("busy");
  try {
    const resp = await fetch("/api/snapshot" + (metric ? "?metric=" + encodeURIComponent(metric) : ""),
      { signal: token.signal });
    if (!resp.ok) throw new Error("HTTP " + resp.status);
    const next = await resp.json();
    if (token !== request) return;
    // A missing log directory or offline TensorBoard should not turn a live
    // plot blank. Surface the reader's diagnosis and keep the previous time.
    if (!next.runs.length && next.warningCount && data?.runs.length) {
      data.warnings = next.warnings;
      data.warningCount = next.warningCount;
      failed = true;
      controls();
      return;
    }
    if (data?.metric !== next.metric) zoom = null;
    data = next;
    methods = [...new Set(data.runs.map(r => r.method))];
    seeds = [...new Set(data.runs.map(r => r.seed))].sort(compare);
    for (const m of hidden) if (!methods.includes(m)) hidden.delete(m);
    failed = false;
    $("updated").textContent = new Date().toTimeString().slice(0, 8);
    controls();
  } catch (err) {
    if (token.signal.aborted) return;
    failed = true;
    if (data) $("metric").value = data.metric;
    status();
    console.error(err);
  } finally {
    if (token === request) {
      $("refresh").classList.remove("busy");
      schedule();
    }
  }
}

function menu(open) {
  $("menu").hidden = !open;
  $("export").setAttribute("aria-expanded", String(open));
}
function download(blob, ext) {
  const a = node("a");
  a.href = URL.createObjectURL(blob);
  a.download = "seedplot-" + data.metric.replace(/[^\p{L}\p{N}._-]/gu, "-").slice(0, 70) + "." + ext;
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 5000);
}
$("export").onclick = () => menu($("menu").hidden);
document.addEventListener("click", e => { if (!e.target.closest(".export")) menu(false); });
$("csv").onclick = () => {
  menu(false);
  const text = toCSV(lines, data.metric, $("seed").value, +$("smooth").value);
  download(new Blob([text], { type: "text/csv;charset=utf-8" }), "csv");
};
$("png").onclick = () => {
  menu(false);
  const parts = [data.metric, $("seed").selectedOptions[0].text, $("smooth").selectedOptions[0].text];
  if (plot.band && !$("band").disabled) parts.push(t("band"));
  if ($("align").checked) parts.push(t("align"));
  if (data.source === "demo") parts.push(t("demo"));
  picture(lines, plot.band, t("x"), $("title").textContent, parts.join("   /   "), $("note").textContent)
    .toBlob(blob => download(blob, "png"));
};
$("theme").onclick = () => {
  dark = !dark;
  localStorage.setItem("theme", dark ? "dark" : "light");
  controls();
};
$("language").onclick = () => {
  zh = !zh;
  localStorage.setItem("language", zh ? "zh" : "en");
  controls();
};
$("pause").onclick = () => {
  paused = !paused;
  if (paused) clearTimeout(timer);
  else refresh();
  status();
};
$("refresh").onclick = () => refresh();
$("metric").onchange = e => refresh(e.target.value);
$("seed").onchange = $("align").onchange = () => { zoom = null; render(); };
$("band").onchange = $("smooth").onchange = render;
$("expand").onclick = () => {
  const expanded = $("plot").classList.toggle("expanded");
  button("expand", expanded ? "collapse" : "expand");
};
$("reset").onclick = () => { zoom = null; render(); };
document.addEventListener("keydown", e => {
  if (e.key === "Escape") {
    menu(false);
    if ($("plot").classList.contains("expanded")) $("expand").click();
  }
});
controls();
refresh();
