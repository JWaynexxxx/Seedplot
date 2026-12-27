import { nearest } from "./series.js";

const font = '"Segoe UI", Arial, "Microsoft YaHei", sans-serif';
const tokens = getComputedStyle(document.documentElement);
const color = key => tokens.getPropertyValue("--" + key);
const $ = id => document.getElementById(id);
const dot = (ctx, x, y, radius, fill) => {
  ctx.beginPath();
  ctx.arc(x, y, radius, 0, Math.PI * 2);
  ctx.fillStyle = fill;
  ctx.fill();
};

export function fmt(value, digits = 5) {
  return String(+value.toPrecision(digits));
}

function compact(x) {
  const units = [[1e9, "B"], [1e6, "M"], [1e3, "k"]];
  const unit = units.find(([n]) => Math.abs(x) >= n);
  return unit ? fmt(x / unit[0], 5) + unit[1] : fmt(x, 6);
}

function scale(low, high, count, integer = false) {
  if (low === high) {
    const pad = integer ? 1 : Math.abs(low) / 10 || 1;
    low -= pad;
    high += pad;
  }
  const step = (high - low) / count;
  const power = 10 ** Math.floor(Math.log10(step));
  const unit = [1, 2, 2.5, 5, 10].find(i => i * power >= step) || 10;
  const stride = integer ? Math.max(1, Math.ceil(unit * power)) : unit * power;
  const ticks = [];
  for (let i = Math.ceil(low / stride); i <= Math.floor(high / stride) && ticks.length < 20; i++) {
    ticks.push(i * stride);
  }
  let labels = ticks.map(compact);
  if (new Set(labels).size !== ticks.length) labels = ticks.map(x => x.toString());
  return { low, high, ticks, labels };
}

function setup(canvas, w, h, ratio = window.devicePixelRatio || 1) {
  canvas.width = Math.round(w * ratio);
  canvas.height = Math.round(h * ratio);
  const ctx = canvas.getContext("2d");
  ctx.scale(ratio, ratio);
  ctx.lineJoin = "round";
  ctx.lineCap = "round";
  ctx.font = "12px " + font;
  ctx.textBaseline = "middle";
  return ctx;
}

function segment(ctx, x, y, u, v, stroke, width = 1) {
  ctx.beginPath();
  ctx.moveTo(x, y);
  ctx.lineTo(u, v);
  ctx.strokeStyle = stroke;
  ctx.lineWidth = width;
  ctx.stroke();
}

function paths(ctx, line, X, Y, band, width) {
  const pts = line.points;
  if (band && line.count > 1) {
    ctx.beginPath();
    for (const [x, y, sd] of pts) ctx.lineTo(X(x), Y(y + sd));
    for (let j = pts.length - 1; j >= 0; j--) {
      const [x, y, sd] = pts[j];
      ctx.lineTo(X(x), Y(y - sd));
    }
    ctx.fillStyle = line.color;
    ctx.globalAlpha = .115;
    ctx.fill();
    ctx.globalAlpha = 1;
  }
  ctx.beginPath();
  for (const [x, y] of pts) ctx.lineTo(X(x), Y(y));
  ctx.strokeStyle = line.color;
  ctx.lineWidth = width;
  ctx.setLineDash(line.dash);
  ctx.stroke();
  ctx.setLineDash([]);
}

// End labels are kept in vertical order and displaced only when they collide.
function labels(ctx, lines, X, Y, R, T, B, show) {
  const ends = lines.map(line => {
    const [x, y] = line.points.at(-1);
    return { name: line.name, c: line.color, x: X(x), y: Y(y) };
  }).sort((a, b) => a.y - b.y);
  ctx.font = "600 12px " + font;
  ctx.textAlign = "left";
  let previous = T - 18;
  ends.forEach(({ x, y, c, name }, i) => {
    dot(ctx, x, y, 4.5, color("paper"));
    dot(ctx, x, y, 3, c);
    if (!show) return;
    const pos = Math.min(B - (ends.length - i - 1) * 18, Math.max(previous + 18, y));
    previous = pos;
    if (x < R - 1 || Math.abs(pos - y) > 3) {
      ctx.globalAlpha = .55;
      ctx.setLineDash([3, 3]);
      segment(ctx, x + 4, y, R + 9, pos, c);
      ctx.setLineDash([]);
      ctx.globalAlpha = 1;
    }
    ctx.fillStyle = c;
    ctx.fillText(name, R + 13, pos);
  });
}

function bounds(lines, band) {
  let left = Infinity, right = -Infinity, low = Infinity, high = -Infinity;
  for (const { points } of lines) {
    left = Math.min(left, points[0][0]);
    right = Math.max(right, points.at(-1)[0]);
    for (const [, y, sd] of points) {
      low = Math.min(low, band ? y - sd : y);
      high = Math.max(high, band ? y + sd : y);
    }
  }
  return { left, right, low, high };
}

function draw(ctx, w, h, lines, band, xLabel) {
  const { left, right, low, high } = bounds(lines, band);
  const pad = (high - low) * .055;
  const ys = scale(low - pad, high + pad, Math.max(4, Math.floor(h / 49)));
  const origin = left > 0 && left < right * .025 ? 0 : left;
  const xs = scale(origin, right, Math.max(3, Math.floor((w - 90) / 118)), true);
  const L = Math.ceil(Math.max(...ys.labels.map(s => ctx.measureText(s).width))) + 19;
  const T = 16, B = h - 54;
  const nameWidth = lines.reduce((m, l) => Math.max(m, ctx.measureText(l.name).width), 0);
  const show = w > 620 && nameWidth < w * .18 && lines.length * 19 < B - T && lines.length <= 14;
  const R = w - (show ? Math.max(57, nameWidth * 1.15 + 24) : 28);
  const X = x => L + (x - xs.low) / (xs.high - xs.low) * (R - L);
  const Y = y => B - (y - ys.low) / (ys.high - ys.low) * (B - T);
  ctx.textAlign = "right";
  ctx.fillStyle = color("sub");
  ys.ticks.forEach((tick, i) => {
    const y = Math.round(Y(tick)) + .5;
    segment(ctx, L, y, R, y, color("grid"));
    ctx.fillText(ys.labels[i], L - 12, y);
  });
  ctx.textAlign = "center";
  xs.ticks.forEach((tick, i) => {
    const x = Math.round(X(tick)) + .5;
    segment(ctx, x, T, x, B, color("grid"));
    ctx.fillText(xs.labels[i], x, B + 18);
  });
  segment(ctx, L, B + .5, R, B + .5, color("line"));
  ctx.fillText(xLabel, (L + R) / 2, h - 12);
  for (const line of lines) paths(ctx, line, X, Y, band, lines.length > 12 ? 1.5 : 2.1);
  labels(ctx, lines, X, Y, R, T, B, show);
  return { L, R, T, B, X, Y, unproject: x => xs.low + (x - L) / (R - L) * (xs.high - xs.low) };
}

export function spark(canvas, line) {
  const ctx = setup(canvas, 104, 25);
  const { min, max, step } = line;
  const first = line.points[0][0];
  if (line.points.length === 1) return dot(ctx, 52, 12, 2.5, line.color);
  paths(ctx, line, x => 1 + 102 * (x - first) / (step - first),
    y => min === max ? 12 : 22 - 19 * (y - min) / (max - min), false, 1.4);
}

export function picture(lines, band, xLabel, title, caption, extra) {
  const canvas = document.createElement("canvas");
  const ctx = setup(canvas, 1250, 716, 2);
  ctx.fillStyle = color("paper");
  ctx.fillRect(0, 0, 1250, 716);
  ctx.fillStyle = color("ink");
  ctx.font = "600 23px " + font;
  ctx.fillText(title, 36, 39, 1020);
  ctx.fillStyle = color("accent");
  ctx.fillText("Seedplot", 1110, 39);
  ctx.fillStyle = color("sub");
  ctx.font = "14px " + font;
  ctx.fillText(caption, 36, 73, 1168);
  ctx.font = "600 13px " + font;
  let x = 37, y = 109;
  for (const line of lines) {
    const width = Math.min(335, ctx.measureText(line.name).width) + 55;
    if (x + width > 1230) { x = 37; y += 24; }
    ctx.fillStyle = line.color;
    ctx.setLineDash(line.dash);
    segment(ctx, x, y, x + 19, y, line.color, 2.5);
    ctx.setLineDash([]);
    ctx.fillText(line.name, x + 25, y, 335);
    x += width;
  }
  // Allocate additional space for long legends instead of clipping the plot.
  if (y > 220) {
    const copy = document.createElement("canvas");
    copy.width = canvas.width;
    copy.height = canvas.height;
    copy.getContext("2d").drawImage(canvas, 0, 0);
    canvas.height += (y - 220) * 2;
    ctx.scale(2, 2);
    ctx.fillStyle = color("paper");
    ctx.fillRect(0, 0, 1250, canvas.height / 2);
    ctx.drawImage(copy, 0, 0, 1250, 716);
  }
  ctx.translate(30, y + 15);
  ctx.font = "12px " + font;
  draw(ctx, 1190, canvas.height / 2 - y - 66, lines, band, xLabel);
  ctx.textAlign = "left";
  ctx.font = "13px " + font;
  ctx.fillStyle = color("sub");
  ctx.fillText(extra, 6, canvas.height / 2 - y - 38, 1160);
  return canvas;
}

export class Plot {
  constructor(onZoom) {
    const canvas = this.canvas = $("chart");
    this.box = $("tooltip");
    this.onZoom = onZoom;
    new ResizeObserver(() => this.paint()).observe(canvas);
    canvas.onpointermove = e => this.move(e.offsetX, e.offsetY);
    canvas.onpointerleave = canvas.onblur = () => this.clear();
    canvas.onpointercancel = () => { this.start = null; this.clear(); };
    canvas.onpointerdown = e => {
      if (!this.scale || e.button || e.pointerType === "touch") return;
      canvas.setPointerCapture(e.pointerId);
      this.start = this.clamp(e.offsetX);
    };
    canvas.onpointerup = e => {
      if (!this.scale || this.start == null) return;
      const x = this.clamp(e.offsetX);
      const start = this.start;
      this.start = null;
      if (Math.abs(start - x) > 8) {
        const range = [start, x].sort((a, b) => a - b).map(this.scale.unproject);
        if (this.lines.some(l => l.points.some(([a]) => a >= range[0] && a <= range[1]))) {
          this.onZoom(range);
        } else this.clear();
      } else this.move(x, e.offsetY);
    };
    canvas.ondblclick = () => this.onZoom(null);
    canvas.onkeydown = e => {
      if (e.key === "Escape") this.clear();
      if (!this.scale || !["ArrowLeft", "ArrowRight"].includes(e.key)) return;
      e.preventDefault();
      const { L, R } = this.scale;
      this.move(this.clamp((this.cursor ?? (L + R) / 2) + (e.key === "ArrowLeft" ? -8 : 8)), 30);
    };
  }

  render(lines, band, xLabel) {
    this.lines = lines;
    this.band = band;
    this.label = xLabel;
    this.paint();
  }

  paint() {
    const w = this.canvas.clientWidth, h = this.canvas.clientHeight;
    const ctx = setup(this.canvas, w, h);
    this.ctx = setup($("overlay"), w, h);
    this.box.hidden = true;
    this.start = this.cursor = null;
    this.scale = this.lines?.length && w && h ? draw(ctx, w, h, this.lines, this.band, this.label) : null;
  }

  clamp(x) { return Math.max(this.scale.L, Math.min(this.scale.R, x)); }

  clear() {
    this.box.hidden = true;
    this.cursor = null;
    this.ctx?.clearRect(0, 0, this.canvas.clientWidth, this.canvas.clientHeight);
  }

  move(x, y) {
    this.clear();
    if (!this.scale) return;
    const { L, R, T, B, X, Y, unproject } = this.scale;
    const ctx = this.ctx;
    if (this.start != null) {
      ctx.fillStyle = color("accent");
      ctx.globalAlpha = .12;
      ctx.fillRect(this.start, T, this.clamp(x) - this.start, B - T);
      ctx.globalAlpha = 1;
      return;
    }
    if (x < L || x > R || y < T || y > B) return;
    this.cursor = x;
    ctx.setLineDash([4, 4]);
    segment(ctx, x, T, x, B, color("sub"));
    ctx.setLineDash([]);
    const target = unproject(x);
    const box = this.box;
    box.replaceChildren();
    const rows = this.lines.map(l => [l, nearest(l.points, target)]).filter(r => r[1])
      .sort((a, b) => b[1][1] - a[1][1]);
    if (!rows.length) return;
    const capacity = Math.max(1, Math.floor(this.canvas.clientHeight / 23) - 2);
    const columns = Math.max(1, Math.min(Math.floor(this.canvas.clientWidth / 320),
      Math.ceil(rows.length / capacity)));
    box.style.columnCount = columns;
    const limit = columns * capacity - (rows.length > columns * capacity ? 1 : 0);
    rows.forEach(([line, [step, value, sd]], i) => {
      dot(ctx, X(step), Y(value), 4.5, color("paper"));
      dot(ctx, X(step), Y(value), 3, line.color);
      if (i >= limit) return;
      const row = document.createElement("div");
      const name = document.createElement("span");
      name.style.color = line.color;
      name.textContent = line.name;
      const num = document.createElement("b");
      num.textContent = fmt(value) + (this.band && line.count > 1 ? " ± " + fmt(sd, 3) : "");
      const tag = document.createElement("small");
      tag.textContent = "@ " + step.toLocaleString();
      row.append(name, num, tag);
      box.append(row);
    });
    if (rows.length > limit) box.append("+" + (rows.length - limit));
    box.hidden = false;
    const room = this.canvas.clientWidth - box.offsetWidth;
    box.style.left = Math.max(0, Math.min(room, x + 18 > room ? x - box.offsetWidth - 15 : x + 15)) + "px";
    box.style.top = Math.min(y, this.canvas.clientHeight - box.offsetHeight) + "px";
  }
}
