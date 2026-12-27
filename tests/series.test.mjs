import assert from "node:assert/strict";
import test from "node:test";

import { makeLines, nearest, summarize, toCSV } from "../seedplot/static/series.js";

const runs = [
  { method: "A", seed: "2", points: [[0, 2], [1, 99], [4, 8], [8, 10]] },
  { method: "A", seed: "7", points: [[0, 4], [4, 2], [8, 12]] },
  { method: "B", seed: "2", points: [[0, 0], [1, 20], [8, 4], [10, 6]] },
];
const config = { mode: "mean", windowSize: 1, hidden: new Set(), zoom: null, align: false };
const curves = (opts = {}) => makeLines(runs, { ...config, ...opts });

test("only shared seed steps contribute to the mean and population SD", () => {
  const [a, b] = curves();
  assert.equal(a.count, 2);
  assert.deepEqual(a.points, [[0, 3, 1], [4, 5, 3], [8, 11, 1]]);
  assert.equal(b.count, 1);
  assert.deepEqual(b.points.at(-1), [10, 6, 0]);
});

test("smoothing is per seed on shared steps and precedes zoom", () => {
  const [a] = curves({ windowSize: 2, zoom: [2, 8] });
  assert.deepEqual(a.points, [[4, 4, 1], [8, 8, 1]]);
  assert.deepEqual(summarize(a.points), { latest: 8, step: 8, min: 4, max: 8, mean: 6 });
});

test("common steps means set intersection across visible, nonempty curves", () => {
  const [a, b] = curves({ align: true });
  for (const line of [a, b]) assert.deepEqual(line.points.map(p => p[0]), [0, 8]);
  assert.equal(curves({ align: true, hidden: new Set(["A"]) })[0].points.length, 4);
  assert.deepEqual(curves({ hidden: new Set(["A", "B"]) }), []);
  const more = [...runs, { method: "A", seed: "missing", points: [] }];
  const [missing, visible] = makeLines(more, { ...config, align: true });
  assert.equal(missing.points.length, 0);
  assert.equal(visible.points.length, 4);
});

test("modes use actual seed labels and preserve source data", () => {
  assert.equal(curves({ mode: "all" }).length, 3);
  assert.equal(curves({ mode: "seed:2" })[0].points[1][1], 99);
  assert.equal(curves({ mode: "seed:7" }).length, 1);
  assert.equal(curves({ mode: "seed:0" }).length, 0);
  assert.equal(runs[0].points[1].length, 2);
});

test("hover finds a real step without extrapolation", () => {
  const points = curves()[0].points;
  assert.deepEqual(nearest(points, 3), [4, 5, 3]);
  assert.deepEqual(nearest(points, 8), [8, 11, 1]);
  assert.equal(nearest(points, -1), null);
  assert.equal(nearest(points, 9), null);
  assert.equal(nearest([], 0), null);
});

test("CSV exports only displayed rows and quotes untrusted labels", () => {
  const [line] = curves({ zoom: [4, 4] });
  line.method = 'a,"b"';
  const rows = toCSV([line], " =2+2", "mean", 1).trim().split("\r\n");
  assert.equal(rows.length, 2);
  assert.equal(rows[1], '"\' =2+2","a,""b""","mean",2,1,4,5,3');
});
