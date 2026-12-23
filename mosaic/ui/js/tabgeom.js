// Title tabs' geometry, by itself: a frame's outline (an end as in calloutgeom: a box, turned, its corners rounded, or
// an oval) and the tabs along its sides, and the one outline round them all. No document and no window here (tabs.js
// holds those), so the tests run it on its own (tests/tab_checks.mjs).
//
// A tab is a box on one side of the frame, in that side's own terms: `a` goes along it, clockwise from its first corner,
// and `y` out from it, 0 on the side itself (on an oval, on the line that touches it there). It goes from a0 to a1 along
// and from lo to hi out: outside on the edge (lo 0), across it, or hanging inside it (hi 0).
//
// Where a tab touches the frame it joins its outline. The outline leaves the frame at the tab's feet, where the tab's
// sides meet it (on a rounded corner too), and goes round what's outside; what's left inside is drawn as a line of its
// own, across from foot to foot, or not at all (`between`). The corners at the feet can be rounded (`round`), by arcs
// that run smoothly into the frame's edge and the tab's side. One that touches nothing, or can't stand on its side,
// is a box of its own.
import * as geo from "./calloutgeom.js";

const EPS = 1e-6, TAU = 2 * Math.PI;
const clamp = (v, lo, hi) => Math.min(Math.max(v, lo), hi);
const far = (p, q) => Math.hypot(p[0] - q[0], p[1] - q[1]);

// A side in its own terms: how long it is, and to the page and back
export function sideOf(e, side) {
  const n = geo.faceOf(e, side), d = geo.faceOf(e, (side + 1) % 4), long = side % 2 ? e.h : e.w, half = (side % 2 ? e.w : e.h) / 2;
  const o = [0, 1].map((i) => e.c[i] + n[i] * half - (d[i] * long) / 2);
  return { side, long, n, d, at: (a, y) => [0, 1].map((i) => o[i] + d[i] * a + n[i] * y),
    to: (p) => { const q = [p[0] - o[0], p[1] - o[1]]; return [q[0] * d[0] + q[1] * d[1], q[0] * n[0] + q[1] * n[1]]; } };
}
// The place on the outline a side's line across at `a` meets it
const footAt = (e, s, a) => geo.placeAt(e, s.side, clamp(a / (s.long || 1), 0, 1), s.n, false);
// The place on an outline nearest to a page point outside it, and how far off that is
export function nearest(e, p) {
  const u = geo.faceOf(e, 1), v = geo.faceOf(e, 2), d = [p[0] - e.c[0], p[1] - e.c[1]], x = d[0] * u[0] + d[1] * u[1], y = d[0] * v[0] + d[1] * v[1];
  const page = (a, b) => [0, 1].map((i) => e.c[i] + u[i] * a + v[i] * b), of = (q) => ({ q, d: far(q.p, p) });
  if (e.k === "oval") {
    const on = (t) => page((Math.cos(t) * e.w) / 2, (Math.sin(t) * e.h) / 2);
    let best = Math.atan2(y / (e.h || 1), x / (e.w || 1)), at = far(on(best), p);
    for (let i = 0; i < 24; i++) { const t = (i * TAU) / 24, l = far(on(t), p); if (l < at) [best, at] = [t, l]; }
    for (let step = TAU / 48; step > 1e-10; step /= 2) for (const k of [-step, step]) { const l = far(on(best + k), p); if (l < at) { best += k; at = l; } }
    return { q: { p: on(best), i: 0 }, d: at };
  }
  const [X, Y] = [e.w / 2 - e.r, e.h / 2 - e.r];
  if (Math.abs(x) > X && Math.abs(y) > Y) {   // (off a corner: its curve)
    const i = y < 0 ? (x < 0 ? 0 : 1) : x < 0 ? 3 : 2, c = [Math.sign(x) * X, Math.sign(y) * Y], l = Math.hypot(x - c[0], y - c[1]) || 1;
    return of({ p: page(c[0] + ((x - c[0]) / l) * e.r, c[1] + ((y - c[1]) / l) * e.r), i });
  }
  const side = Math.abs(x) - e.w / 2 > Math.abs(y) - e.h / 2 ? (x > 0 ? 1 : 3) : y > 0 ? 2 : 0, s = sideOf(e, side), a = clamp(s.to(p)[0], e.r, s.long - e.r);
  return of({ p: s.at(a, 0), i: side, edge: side, along: a, n: s.n });
}

// Where they go along a side --------------------------------------------------------------------------

// Tabs along one side, `long` points of it, as the middle of each: [{w, at (0 to 1: how far along the room it has), end
// (kept clear at the side's ends)}], in order. how: "even" (each in the middle of an equal share of the side), "pack"
// (next to one another, `gap` apart, `at` along as one), or each at its own place, moved only as far as keeps them
// `gap` apart
export function along(tabs, long, { how = "free", gap = 1, at = 0.5 } = {}) {
  if (how === "even") return tabs.map((_, i) => ((i + 0.5) * long) / tabs.length);
  const share = (w, end, k) => { const room = long - 2 * end - w; return room > 0 ? end + w / 2 + clamp(k, 0, 1) * room : long / 2; };
  if (how === "pack") {
    const all = tabs.reduce((n, t) => n + t.w, 0) + gap * (tabs.length - 1), c = share(all, Math.max(...tabs.map((t) => t.end || 0)), at);
    let x = c - all / 2;
    return tabs.map((t) => { const m = x + t.w / 2; x += t.w + gap; return m; });
  }
  const c = tabs.map((t) => share(t.w, t.end || 0, t.at ?? 0.5)), order = c.map((_, i) => i).sort((i, j) => c[i] - c[j] || i - j);
  // (each run of them that would lie over one another is spread about the middle of where they'd be)
  const before = [];
  order.reduce((x, i, k) => { const p = order[k - 1]; before[k] = k ? x + tabs[p].w / 2 + tabs[i].w / 2 + gap : 0; return before[k]; }, 0);
  const runs = [];
  order.forEach((i, k) => {
    runs.push({ sum: c[i] - before[k], n: 1 });
    while (runs.length > 1 && runs.at(-2).sum / runs.at(-2).n > runs.at(-1).sum / runs.at(-1).n) { const b = runs.pop(); runs.at(-1).sum += b.sum; runs.at(-1).n += b.n; }
  });
  const out = [];
  let k = 0;
  const [first, last] = [order[0], order.at(-1)], lo = first === undefined ? 0 : tabs[first].w / 2, hi = first === undefined ? 0 : long - tabs[last].w / 2 - before[order.length - 1];
  for (const r of runs) for (let j = 0; j < r.n; j++, k++) out[order[k]] = before[k] + (r.n < 2 && order.length < 2 ? r.sum : clamp(r.sum / r.n, Math.min(lo, hi), Math.max(lo, hi)));
  return out;
}
// How far along its room (0 to 1) a tab with its middle at `c` is
export function shareOf(c, w, end, long) { const room = long - 2 * end - w; return room > EPS ? clamp((c - end - w / 2) / room, 0, 1) : 0.5; }

// How far out it goes: {lo, hi}, and drop, how far in its box is from the side's own line. sit: "out", "across" (over:
// the share of it outside) or "in"; gap: left between it and the edge (across: none)
export function band(e, side, a0, a1, h, { sit = "out", gap = 0, over = 0.5 } = {}) {
  if (sit === "across") return { lo: over * h - h, hi: over * h, drop: 0 };
  if (sit !== "in") return { lo: gap, hi: gap + h, drop: 0 };
  // (hanging inside at a round corner, or in a circle, it starts where both of its sides have reached the outline)
  const s = sideOf(e, side), deep = (a) => Math.max(-s.to(footAt(e, s, a).p)[1], 0), drop = a0 >= -EPS && a1 <= s.long + EPS ? Math.max(deep(a0), deep(a1)) : 0;
  return { lo: -gap - drop - h, hi: -gap - drop, drop };
}

// One tab ---------------------------------------------------------------------------------------------

// An arc in a side's terms round (a, y), from one angle to another, as curves on the page
function arc(s, [a, y], r, from, to) {
  if (!(r > EPS) || Math.abs(to - from) < 1e-9) return [];
  const n = Math.max(1, Math.ceil(Math.abs(to - from) / (Math.PI / 2) - 1e-9)), step = (to - from) / n, k = (4 / 3) * Math.tan(step / 4), out = [];
  for (let i = 0; i < n; i++) {
    const [t, u] = [from + i * step, from + (i + 1) * step], at = (c, d) => s.at(a + c * r, y + d * r);
    out.push(["C", ...at(Math.cos(t) - k * Math.sin(t), Math.sin(t) + k * Math.cos(t)), ...at(Math.cos(u) + k * Math.sin(u), Math.sin(u) - k * Math.cos(u)), ...at(Math.cos(u), Math.sin(u))]);
  }
  return out;
}
// The arc that rounds the corner at a foot: {q (the place on the frame it leaves), y (how far up the tab's side it
// ends), from (its first angle)}, null where the frame's edge and the tab's side run on into each other. way: -1 for
// the first foot, 1 for the second
function fillet(e, s, a, way, r, foot) {
  const off = (y) => nearest(e, s.at(a + way * r, y)).d - r;
  if (geo.outBy(e, s.at(a + way * r, foot)) > 0 && off(foot) > -1e-4) return null;
  let [lo, hi] = [foot, r];
  for (let i = 0; i < 50; i++) { const m = (lo + hi) / 2, p = s.at(a + way * r, m); if (geo.outBy(e, p) > 0 && off(m) > 0) hi = m; else lo = m; }
  const c = [a + way * r, hi], { q } = nearest(e, s.at(...c)), [qa, qy] = s.to(q.p);
  return { q, y: hi, c, turn: Math.atan2(qy - c[1], qa - c[0]) };
}
const lines = (cmds, from) => {   // (without edges of no length)
  let p = from;
  return cmds.filter((c) => { const q = c.slice(-2), keep = c[0] === "C" || far(p, q) > 1e-5; if (keep) p = q; return keep; });
};
// A tab as drawn on its frame. t: {side, a0, a1, lo, hi, r, round, sit, gap}. Gives {on: whether it joins the frame's
// outline; box: its own closed outline where it doesn't; and where it does: a, b: the places the outline leaves the
// frame and is back on it; way: the outline from a to b (none for one inside); across: the line between it and the
// frame's inside; region: all of it, closed}
export function tabOn(e, t) {
  const s = sideOf(e, t.side), { a0, a1, lo, hi } = t, w = a1 - a0, r = clamp(t.r || 0, 0, Math.min(w, hi - lo) / 2), H = Math.PI / 2;
  const box = [["M", ...s.at(a0 + r, hi)], ["L", ...s.at(a1 - r, hi)], ...arc(s, [a1 - r, hi - r], r, H, 0), ["L", ...s.at(a1, lo + r)], ...arc(s, [a1 - r, lo + r], r, 0, -H),
    ["L", ...s.at(a0 + r, lo)], ...arc(s, [a0 + r, lo + r], r, -H, -2 * H), ["L", ...s.at(a0, hi - r)], ...arc(s, [a0 + r, hi - r], r, 2 * H, H), ["Z"]];
  const own = { on: false, box: box.filter((c, i) => i === 0 || c[0] !== "L" || far(c.slice(-2), box[i - 1].slice(-2)) > 1e-5) };
  if (t.gap > EPS || a0 < -1e-4 || a1 > s.long + 1e-4 || !(w > EPS)) return own;
  const fa = footAt(e, s, a0), fb = footAt(e, s, a1), ya = s.to(fa.p)[1], yb = s.to(fb.p)[1], up = t.sit !== "in" && hi > EPS, under = lo < Math.max(ya, yb) - EPS;
  if (!up && !under) return own;
  let [a, b, left, right, way] = [fa, fb, null, null, null];
  if (up) {
    const top = Math.min(r, hi), most = Math.min(t.round || 0, hi - top);
    left = most > 0.01 ? fillet(e, s, a0, -1, most, ya) : null;
    right = most > 0.01 ? fillet(e, s, a1, 1, most, yb) : null;
    [a, b] = [left?.q || fa, right?.q || fb];
    way = lines([...(left ? arc(s, left.c, most, left.turn, 0) : []), ["L", ...s.at(a0, hi - top)], ...arc(s, [a0 + top, hi - top], top, 2 * H, H), ["L", ...s.at(a1 - top, hi)],
      ...arc(s, [a1 - top, hi - top], top, H, 0), ["L", ...(right ? s.at(a1, right.y) : fb.p)], ...(right ? arc(s, right.c, most, Math.PI, right.turn + (right.turn < 0 ? TAU : 0)) : [])], a.p);
  }
  let below = null;
  if (under) {
    // (a side that meets the frame further in than the tab goes, at a round corner: its inner edge ends on that side, and
    // the area under it goes from where that edge crosses the frame's)
    const [deepA, deepB] = [ya < lo - EPS, yb < lo - EPS], [bendA, bendB] = [ya, yb].map((y) => clamp(y - lo, 0, r));
    const from = deepB || (up && right) ? s.at(a1, Math.max(lo, up && right ? right.y : lo)) : fb.p, to = deepA || (up && left) ? s.at(a0, Math.max(lo, up && left ? left.y : lo)) : fa.p;
    const [at1, at0] = [[["L", ...s.at(a1, lo + bendB)], ...arc(s, [a1 - bendB, lo + bendB], bendB, 0, -H)], [["L", ...s.at(a0 + bendA, lo)], ...arc(s, [a0 + bendA, lo + bendA], bendA, -H, -2 * H)]];
    const cross = (p, q) => { for (let i = 0; i < 50; i++) { const m = (p + q) / 2; if (s.to(footAt(e, s, m).p)[1] < lo) p = m; else q = m; } return footAt(e, s, q); }, xa = deepA ? cross(a0, a1) : fa, xb = deepB ? cross(a1, a0) : fb;
    below = { from, way: lines([...at1, ...at0, ["L", ...to]], from), feet: [...step(e, up ? b : fb, xb, false), ...lines([...(deepB ? [] : at1), ...(deepA ? [] : at0), ["L", ...xa.p]], xb.p), ...step(e, xa, up ? a : fa, false)] };
  }
  const across = below ? [["M", ...below.from], ...below.way] : [["M", ...a.p], ...step(e, a, b, true)];
  // All of it: round the outside, and back along what's under it (with rounded corners at its feet, those too)
  const region = [["M", ...a.p], ...(up ? way : step(e, a, b, true))];
  if (!below) region.push(...step(e, b, a, false));
  else region.push(...below.feet);
  return { on: true, up, a, b, way, across, region: [...region, ["Z"]], box: own.box };
}
// Along the outline between two places on it, a hair apart being the same one
const step = (e, a, b, clockwise) => (far(a.p, b.p) < 1e-5 ? [] : geo.walk(e, a, b, clockwise));

// All of them -----------------------------------------------------------------------------------------

const round8 = (v) => ((v % 8) + 8) % 8;
// An outline walked clockwise from one place on it to another, round the tabs on the way (from tabOn, `up`), each used
// once: path commands after the first place. Those off it, or that lie over its ends or one before them, are left: the
// ones used are added to `used`
export function walkRound(e, from, to, tabs, used = new Set()) {
  const start = geo.roundTo(e, from, true), all = round8(geo.roundTo(e, to, false) - start) || (far(from.p, to.p) < 1e-5 ? 8 : 0);
  const at = (q, after) => { const v = round8(geo.roundTo(e, q, after) - start); return v > 8 - 1e-7 ? 0 : v; };
  const on = tabs.filter((t) => t.on && t.up && !used.has(t)).map((t) => ({ t, x: at(t.a, true), y: at(t.b, false) || (far(t.b.p, to.p) < 1e-5 ? all : 0) })).sort((p, q) => p.x - q.x);
  const out = [];
  let [here, x] = [from, 0];
  for (const { t, x: x0, y: y0 } of on) {
    if (x0 < x - 1e-6 || y0 < x0 - 1e-6 || y0 > all + 1e-6) continue;
    out.push(...step(e, here, t.a, true), ...t.way);
    [here, x] = [t.b, y0];
    used.add(t);
  }
  return [...out, ...step(e, here, to, true)];
}
// The frame's outline with its tabs, as paths: closed, all in one where they join it, then the line between each and
// the frame's inside, and the boxes of those that don't. tabs: [tabOn's, with between]. pieces: the parts of it that
// are drawn (calloutcut.drawn), if not all
export function outline(e, tabs, pieces = null) {
  const used = new Set(), out = [], ups = tabs.filter((t) => t.on && t.up);
  if (pieces) for (const [a, b] of pieces) out.push([["M", ...a.q.p], ...walkRound(e, a.q, b.q, tabs, used)]);
  else if (ups.length) {
    const first = ups[0];
    used.add(first);
    out.push([["M", ...first.b.p], ...walkRound(e, first.b, first.a, tabs, used), ...first.way, ["Z"]]);
  } else out.push(whole(e));
  return [...out, ...between(e, tabs, used, pieces)];
}
// What a frame's outline doesn't hold of its tabs: the lines between them and its inside, and the boxes of the rest
export function between(e, tabs, used, pieces = null) {
  return tabs.flatMap((t) => (!t.on ? [t.box] : used.has(t) ? (t.between === false ? [] : [t.across]) : t.up || (pieces && !holds(e, pieces, t)) ? [t.region] : [t.across]));
}
// Whether one of an outline's pieces runs the whole way between a tab's feet
function holds(e, pieces, t) {
  return pieces.some(([a, b]) => { const x = round8(geo.roundTo(e, t.a, true) - a.t), y = round8(geo.roundTo(e, t.b, false) - a.t); return x <= y + 1e-6 && y <= b.t - a.t + 1e-6; });
}
export function whole(e) {
  const a = e.k === "oval" ? geo.onStretch(e, 1, 0) : { ...geo.onStretch(e, 1, 0.5) }, b = geo.onStretch(e, 5, e.k === "oval" ? 0 : 0.5);
  return [["M", ...a.p], ...geo.walk(e, a, b, true), ...geo.walk(e, b, a, true), ["Z"]];
}
// A closed path as an open one that ends a hair past where it starts, in the middle of its longest straight edge: a
// line, so what it's fused with joins it as lines do (fuse.is_band)
export function unclosed(cmds, over = 0.02) {
  if (cmds.at(-1)?.[0] !== "Z") return cmds;
  const body = cmds.slice(1, -1), pts = [cmds[0].slice(-2), ...body.map((c) => c.slice(-2))];
  if (far(pts[0], pts.at(-1)) > 1e-5) { body.push(["L", ...pts[0]]); pts.push(pts[0]); }
  let best = -1, long = 0;
  body.forEach((c, i) => { const l = c[0] === "L" ? far(pts[i], pts[i + 1]) : 0; if (l > long) [best, long] = [i, l]; });
  if (best < 0) return [cmds[0], ...body];
  const [p, q] = [pts[best], pts[best + 1]], at = (k) => [0, 1].map((i) => p[i] + (q[i] - p[i]) * k), past = Math.min(0.5 + over / long, 1);
  return [["M", ...at(0.5)], ["L", ...q], ...body.slice(best + 1), ...body.slice(0, best), ["L", ...at(past)]];
}
