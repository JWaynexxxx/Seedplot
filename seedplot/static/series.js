// Intersect within methods, smooth each seed, aggregate, align methods, then crop.
export const compare = new Intl.Collator("en", { numeric: true }).compare;

function intersection(groups) {
  const sets = groups.map(points => new Map(points));
  const smallest = sets.reduce((a, b) => a.size < b.size ? a : b);
  const steps = Array.from(smallest.keys()).filter(x => sets.every(s => s.has(x)));
  return { steps, sets };
}

function average(runs, windowSize) {
  if (runs.length === 1 && windowSize === 1) {
    return runs[0].points.map(([x, y]) => [x, y, 0]);
  }
  // Smooth each seed independently on the same grid. The band represents
  // dispersion between those smoothed seeds, not variation over time.
  const { steps, sets } = intersection(runs.map(r => r.points));
  const sums = sets.map(() => 0);
  return steps.map((x, i) => {
    let mean = 0, m2 = 0;
    sets.forEach((s, j) => {
      if (i >= windowSize) sums[j] -= s.get(steps[i - windowSize]);
      sums[j] += s.get(x);
      const value = sums[j] / Math.min(i + 1, windowSize);
      const delta = value - mean;
      mean += delta / (j + 1);
      m2 += delta * (value - mean);
    });
    return [x, mean, Math.sqrt(Math.max(0, m2 / runs.length))];
  });
}

export function makeLines(runs, { mode, hidden, windowSize, align, zoom }) {
  const groups = new Map();
  for (const run of runs) {
    if (hidden.has(run.method)) continue;
    if (mode.startsWith("seed:") && run.seed !== mode.slice(5)) continue;
    if (!groups.has(run.method)) groups.set(run.method, []);
    groups.get(run.method).push(run);
  }
  const lines = [];
  for (const [method, group] of groups) {
    for (const members of mode === "mean" ? [group] : group.map(r => [r])) {
      const seed = members.length === 1 ? members[0].seed : null;
      const name = mode === "all" ? method + " · S" + seed : method;
      lines.push({ name, method, seed, count: members.length, members });
    }
  }
  // A missing seed invalidates that method's mean. It should not erase
  // unrelated visible methods when alignment is on.
  for (const line of lines) {
    line.points = average(line.members, windowSize);
    delete line.members;
  }
  const available = lines.filter(l => l.points.length);
  if (align && available.length > 1) {
    const shared = new Set(intersection(available.map(l => l.points)).steps);
    for (const line of available) line.points = line.points.filter(p => shared.has(p[0]));
  }
  if (zoom) {
    for (const line of available) {
      line.points = line.points.filter(([x]) => x >= zoom[0] && x <= zoom[1]);
    }
  }
  return lines;
}

export function summarize(points) {
  let min = Infinity, max = -Infinity, mean = 0;
  points.forEach(([, y], i) => {
    min = Math.min(min, y);
    max = Math.max(max, y);
    mean += (y - mean) / (i + 1);
  });
  const [step, latest] = points.at(-1);
  return { min, max, mean, step, latest };
}

export function nearest(points, x) {
  if (!points.length || x < points[0][0] || x > points.at(-1)[0]) return null;
  let lo = 0, hi = points.length - 1;
  while (lo < hi) {
    const mid = (lo + hi) >>> 1;
    if (points[mid][0] < x) lo = mid + 1;
    else hi = mid;
  }
  const a = points[lo - 1], b = points[lo];
  return a && x - a[0] < b[0] - x ? a : b;
}

function cell(value) {
  if (typeof value === "number") return String(value);
  // Guard spreadsheet users against formulas embedded in log labels.
  const text = String(value).replace(/^(?=\s*[=+@-]|[\r\n\t])/, "'");
  return '"' + text.replaceAll('"', '""') + '"';
}

export function toCSV(lines, metric, mode, windowSize) {
  const rows = ["metric,method,seed,seed_count,window,step,value,population_std"];
  for (const line of lines) {
    for (const [x, y, sd] of line.points) {
      rows.push([metric, line.method, mode === "mean" ? "mean" : line.seed, line.count,
        windowSize, x, y, sd].map(cell).join(","));
    }
  }
  return "\uFEFF" + rows.join("\r\n") + "\r\n";
}
