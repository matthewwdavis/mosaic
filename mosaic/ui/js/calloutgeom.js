// A callout's geometry, by itself: two ends on the page, and the lines, the area between them and the
// opened frame that join them. No document and no window here (callout.js holds those), so the tests
// run it on its own (tests/callout_checks.mjs).
//
// An end is a point, a box (turned, its corners rounded) or an oval, in points on the page, y down:
//   {k: "point", c: [x, y]}   {k: "box", c, w, h, rot, r}   {k: "oval", c, w, h, rot}
//
// Every end is taken as a few round pieces, its corners: a quarter of a circle each (of radius 0 where
// a corner is sharp), or the whole oval. A line that touches both ends on the outside is then the same
// sum for every pair of them, turned or not: the direction square to it in which both reach equally far
// (bridge). A corner reaches no further round than its own quarter, so a line that would slip past the
// corner it goes to lands at that quarter's end instead: it never lands off the outline.
//
// Lines are left and right as seen from the source, looking at the target. An outline is walked by its
// corners clockwise from the top left (before it's turned): side 0 is the top, 1 the right, 2 the
// bottom, 3 the left, and side i goes from corner i to corner i + 1.

const TAU = 2 * Math.PI, EPS = 1e-9;
const dot = (a, b) => a[0] * b[0] + a[1] * b[1];
const add = (a, b, k = 1) => [a[0] + b[0] * k, a[1] + b[1] * k];
const sub = (a, b) => [a[0] - b[0], a[1] - b[1]];
const len = (a) => Math.hypot(a[0], a[1]);
const unit = (a) => { const l = len(a) || 1; return [a[0] / l, a[1] / l]; };
const at = (a) => [Math.cos(a), Math.sin(a)];
const wrap = (a) => { const d = ((a % TAU) + TAU) % TAU; return d > Math.PI ? d - TAU : d; };   // to -180..180 degrees
const clamp = (v, lo, hi) => Math.min(Math.max(v, lo), hi);
// A right angle's worth of turn exactly where there is one (a level box has level sides)
function axis(deg) {
  const q = deg / 90;
  return Math.abs(q - Math.round(q)) < 1e-12 ? [[1, 0], [0, 1], [-1, 0], [0, -1]][((Math.round(q) % 4) + 4) % 4] : at((deg * Math.PI) / 180);
}

// Ends ------------------------------------------------------------------------------------------------

export const point = (x, y) => ({ k: "point", c: [x, y] });
export const box = ([x, y, w, h], r = 0, rot = 0) => ({ k: "box", c: [x + w / 2, y + h / 2], w, h, r: clamp(r || 0, 0, Math.min(w, h) / 2), rot: rot || 0 });
export const oval = ([x, y, w, h], rot = 0) => ({ k: "oval", c: [x + w / 2, y + h / 2], w, h, rot: rot || 0 });
// An end's box before it's turned [x, y, w, h]
export const frameOf = (e) => (e.k === "point" ? [e.c[0], e.c[1], 0, 0] : [e.c[0] - e.w / 2, e.c[1] - e.h / 2, e.w, e.h]);
// An end this much larger all round (the lines start short of the thing itself)
export function grown(e, by) {
  if (!by) return e;
  if (e.k === "point") return by > 0 ? { k: "oval", c: e.c, w: 2 * by, h: 2 * by, rot: 0 } : e;
  const w = Math.max(e.w + 2 * by, 0), h = Math.max(e.h + 2 * by, 0);
  return { ...e, w, h, ...(e.k === "box" ? { r: e.r > 0 ? clamp(e.r + by, 0, Math.min(w, h) / 2) : 0 } : {}) };
}

// Its axes, the outward direction of each side, and its corners as round pieces
const across = (e) => axis(e.rot || 0), down = (e) => { const u = across(e); return [-u[1], u[0]]; };
function normal(e, side) {
  const u = across(e), v = down(e);
  return [[-v[0], -v[1]], u, v, [-u[0], -u[1]]][side];
}
export const faceOf = normal;   // (which way a side of a box faces, turned as it is)
function pieces(e) {
  if (e.k === "point") return [{ c: e.c, r: 0 }];
  if (e.k === "oval") return [{ c: e.c, rx: e.w / 2, ry: e.h / 2, u: across(e), v: down(e) }];
  const u = across(e), v = down(e), x = e.w / 2 - e.r, y = e.h / 2 - e.r;
  return [[-1, -1], [1, -1], [1, 1], [-1, 1]].map(([sx, sy], i) => ({
    c: add(add(e.c, u, sx * x), v, sy * y), r: e.r, from: normal(e, (i + 3) % 4), to: normal(e, i), i }));
}
// The point of a piece furthest in the direction n
function furthest(p, n) {
  if (p.rx !== undefined) {
    const a = dot(n, p.u) * p.rx, b = dot(n, p.v) * p.ry, l = Math.hypot(a, b) || 1;
    return add(add(p.c, p.u, (a / l) * p.rx), p.v, (b / l) * p.ry);
  }
  if (!p.r) return p.c;
  if (p.from && (dot(n, p.from) < 0 || dot(n, p.to) < 0)) n = dot(n, p.from) > dot(n, p.to) ? p.from : p.to;   // (its own quarter only)
  return add(p.c, n, p.r);
}
const reach = (ps, n) => Math.max(...ps.map((p) => dot(furthest(p, n), n)));

export const frontOf = (e, n) => reach(pieces(e), n);   // (how far an end reaches in a direction)

// How far apart two ends are, and the way across the gap from one to the other. Under 0 they overlap
export function apart(s, t) {
  const [a, b] = [pieces(s), pieces(t)];
  const gap = (n) => -reach(b, [-n[0], -n[1]]) - reach(a, n);
  let best = { n: [1, 0], gap: -Infinity };
  const look = (n) => { const g = gap(n); if (g > best.gap + EPS) best = { n, gap: g }; };
  for (const [e, k] of [[s, 1], [t, -1]]) if (e.k === "box") for (let i = 0; i < 4; i++) look(normal(e, i).map((v) => v * k));
  for (const p of a) for (const q of b) { const d = sub(q.c, p.c); if (len(d) > EPS) look(unit(d)); }
  // Between the ends' own directions (an oval beside a corner): from the best so far, closing in on it
  let a0 = Math.atan2(best.n[1], best.n[0]);
  for (let i = 0; i < 48; i++) { const g = gap(at((i * TAU) / 48)); if (g > best.gap + EPS) { best = { n: at((i * TAU) / 48), gap: g }; a0 = (i * TAU) / 48; } }
  for (let step = TAU / 96; step > 1e-10; step /= 2) for (const d of [-step, step]) {
    const n = at(a0 + d), g = gap(n);
    if (g > best.gap + EPS) { best = { n, gap: g }; a0 += d; }
  }
  return best;
}

// How far outside an end a page point is (inside it, under 0): exact for a box, near enough beside an oval
export function outBy(e, p) {
  const d = sub(p, e.c), x = Math.abs(dot(d, across(e))), y = Math.abs(dot(d, down(e)));
  if (e.k === "oval") return (Math.hypot(x / (e.w / 2 || EPS), y / (e.h / 2 || EPS)) - 1) * Math.min(e.w, e.h) / 2;
  const [a, b] = [x - e.w / 2 + e.r, y - e.h / 2 + e.r];
  return Math.hypot(Math.max(a, 0), Math.max(b, 0)) + Math.min(Math.max(a, b), 0) - e.r;
}
// The way from one end to another it overlaps: the direction in which the second reaches past the first by
// the most, and the first past the second the other way. null: one is inside the other, or they cross like
// a plus, so no two lines go along the outside of both
function past(s, t, a, b) {
  const by = (x) => { const n = at(x), o = [-n[0], -n[1]]; return Math.min(reach(b, n) - reach(a, n), reach(a, o) - reach(b, o)); };
  const d = sub(t.c, s.c);
  let x = Math.atan2(d[1], d[0]), far = by(x);
  for (let i = 0; i < 72; i++) { const v = by((i * TAU) / 72); if (v > far + 1e-6) { far = v; x = (i * TAU) / 72; } }
  for (let step = TAU / 144; step > 1e-9; step /= 2) for (const k of [-step, step]) { const v = by(x + k); if (v > far + 1e-9) { far = v; x += k; } }
  return far > 0.01 ? at(x) : null;
}

// How far in front of each of a box's sides all of the other end is (under 0: not in front of it)
const inFront = (e, other) => { const ps = pieces(other); return [0, 1, 2, 3].map((i) => {
  const n = normal(e, i);
  return -reach(ps, [-n[0], -n[1]]) - dot(e.c, n) - (i % 2 ? e.w : e.h) / 2;
}); };
const KEEP = 3;   // points another side has to win by before the lines change sides, so they don't flicker

// The sides of two ends that face each other: {s, t} (null for an end with no side of its own facing: a
// point, an oval, or a turned box with a corner towards the other). was: the target's side so far
export function facing(s, t, was = null) {
  let ts = null, ss = null;
  if (t.k === "box") {
    const g = inFront(t, s), best = g.indexOf(Math.max(...g));
    ts = g[best] > EPS ? best : null;
    if (ts !== null && Number.isInteger(was) && g[was] > EPS && g[best] - g[was] < KEEP) ts = was;
  }
  if (s.k === "box") {
    const g = inFront(s, t), open = [0, 1, 2, 3].filter((i) => g[i] > EPS);
    if (open.length) {
      const n = ts === null ? null : normal(t, ts);
      ss = open.sort((a, b) => (n ? dot(normal(s, a), n) - dot(normal(s, b), n) : 0) || g[b] - g[a])[0];
    }
  }
  return { s: ss, t: ts };
}

// The line touching pieces a and b on the outside, on the left or the right of the way m across the gap:
// where both reach equally far in the direction square to it (found by halving: it's between m and -m)
function bridge(a, b, m, left) {
  const base = Math.atan2(m[1], m[0]), k = left ? -1 : 1;   // (y goes down: left of m is -90 degrees)
  let lo = 0, hi = Math.PI;                                  // at 0 (along m) b reaches further; at 180 degrees a does
  for (let i = 0; i < 60; i++) {
    const mid = (lo + hi) / 2, n = at(base + k * mid);
    if (reach(a, n) > reach(b, n)) hi = mid; else lo = mid;
  }
  const n = at(base + (k * (lo + hi)) / 2);
  // Two corners as far out as each other (sides in one line): the ones nearer the gap
  const best = (ps, way) => { const far = reach(ps, n); return ps.filter((p) => dot(furthest(p, n), n) > far - 1e-6)
    .sort((p, q) => dot(furthest(q, n), m) * way - dot(furthest(p, n), m) * way)[0]; };
  const [p, q] = [best(a, 1), best(b, -1)];
  return [spot(p, furthest(p, n)), spot(q, furthest(q, n))];
}
// A place on an outline: the point, the corner it's at, and how far round that
const spot = (piece, p) => ({ p, i: piece.i ?? 0, piece });

// Places set by hand ----------------------------------------------------------------------------------

// The place a share (0 to 1) of the way along an end's side, from its left end to its right as the other
// end sees it when mirror, else as this end sees out. sharp: at an end of the side, its corner itself
// (an opened frame's corner stays square there), else on the corner's curve
export function placeAt(e, side, share, m, mirror, sharp = false) {
  const s = clamp(share, 0, 1);
  if (e.k === "point") return spot(pieces(e)[0], e.c);
  if (e.k === "oval" || side === null) {   // across the half that faces the other end
    const n = mirror ? [-m[0], -m[1]] : m, w = [n[1], -n[0]].map((v) => (mirror ? -v : v));   // (w: towards the left)
    const ps = pieces(e), l = reach(ps, w), r = reach(ps, [-w[0], -w[1]]), x = l - s * (l + r);
    // The outline's point that far across, on the near half
    const a0 = Math.atan2(n[1], n[0]), turn = Math.sign(n[0] * w[1] - n[1] * w[0]) || 1;   // (which way round w is)
    const far = (a) => { const d = at(a0 + turn * a); return ps.map((p) => spot(p, furthest(p, d))).sort((p, q) => dot(q.p, d) - dot(p.p, d))[0]; };
    let lo = -Math.PI / 2, hi = Math.PI / 2;
    for (let i = 0; i < 50; i++) { const h = (lo + hi) / 2; if (dot(far(h).p, w) < x) lo = h; else hi = h; }
    return far((lo + hi) / 2);
  }
  const ps = pieces(e), long = side % 2 ? e.h : e.w, along = mirror ? 1 - s : s, d = along * long;
  const n = normal(e, side), dir = normal(e, (side + 1) % 4);                 // (clockwise along the side)
  const start = add(add(e.c, n, (side % 2 ? e.w : e.h) / 2), dir, -long / 2);
  if (sharp && (along < 5e-4 || along > 1 - 5e-4)) {
    const i = along < 0.5 ? side : (side + 1) % 4;
    return { ...spot(ps[i], along < 0.5 ? start : add(start, dir, long)), sharp: true };
  }
  const near = d < e.r ? side : d > long - e.r ? (side + 1) % 4 : null;
  if (near === null) return { p: add(start, dir, d), i: side, edge: side, along: d, n };
  const c = ps[near].c, off = clamp((d < e.r ? e.r - d : d - (long - e.r)) / e.r, 0, 1), up = Math.sqrt(1 - off * off);
  return spot(ps[near], add(add(c, dir, (d < e.r ? -1 : 1) * off * e.r), n, up * e.r));
}
// Which way the side the lines leave from faces (an end with no side facing: across the gap)
export const sideOut = (e, side, m) => (e.k === "box" && side !== null ? normal(e, side) : m);
// The share along its side a page point is nearest to (for a handle being dragged)
export function shareAt(e, side, p, m, mirror) {
  if (e.k === "point") return 0.5;
  if (e.k === "oval" || side === null) {
    const n = mirror ? [-m[0], -m[1]] : m, w = [n[1], -n[0]].map((v) => (mirror ? -v : v)), ps = pieces(e);
    const l = reach(ps, w), r = reach(ps, [-w[0], -w[1]]);
    return clamp((l - dot(p, w)) / (l + r || 1), 0, 1);
  }
  const long = side % 2 ? e.h : e.w, dir = normal(e, (side + 1) % 4);
  const s = clamp(dot(sub(p, e.c), dir) / (long || 1) + 0.5, 0, 1);
  return mirror ? 1 - s : s;
}

// Walking an outline ----------------------------------------------------------------------------------

// A circle's arc (or an oval's) as curves, from angle a0 to a1 in its own axes
function arc(out, c, u, v, rx, ry, a0, a1) {
  const n = Math.max(1, Math.ceil(Math.abs(a1 - a0) / (Math.PI / 2) - 1e-9)), da = (a1 - a0) / n, h = (4 / 3) * Math.tan(da / 4);
  const on = (x, y) => add(add(c, u, x * rx), v, y * ry);
  for (let i = 0; i < n; i++) {
    const [p, q] = [at(a0 + i * da), at(a0 + (i + 1) * da)];
    out.push(["C", ...on(p[0] - h * p[1], p[1] + h * p[0]), ...on(q[0] + h * q[1], q[1] - h * q[0]), ...on(q[0], q[1])]);
  }
}
const inOval = (e, p) => { const d = sub(p, e.c); return Math.atan2(dot(d, down(e)) / (e.h / 2 || 1), dot(d, across(e)) / (e.w / 2 || 1)); };

// Along an end's outline from one place on it to another, clockwise or the other way: path commands
// after the first place, ending at the second
export function walk(e, from, to, clockwise = true) {
  const out = [];
  if (e.k === "point") return out;
  if (e.k === "oval") {
    const a = inOval(e, from.p), d = ((((inOval(e, to.p) - a) % TAU) + TAU) % TAU);
    const turn = clockwise ? d : d - TAU;
    if (Math.abs(turn) > 1e-9 && Math.abs(turn) < TAU - 1e-9) arc(out, e.c, across(e), down(e), e.w / 2, e.h / 2, a, a + turn);
    return out;
  }
  // The outline as eight stretches: corner 0, side 0, corner 1, side 1... each place a number along them
  const ps = pieces(e), u = across(e), v = down(e);
  const angle = (i, p) => { const d = sub(p, ps[i].c); return e.r > 0 ? clamp(wrap(Math.atan2(dot(d, v), dot(d, u)) - (Math.PI + (i * Math.PI) / 2)), 0, Math.PI / 2) : 0; };
  const place = (q, leaving) => (q.edge !== undefined ? 2 * q.edge + 1 + q.along / ((q.edge % 2 ? e.h : e.w) || 1)
    : q.sharp ? 2 * q.i + (leaving === clockwise ? 1 : 0) : 2 * q.i + angle(q.i, q.p) / (Math.PI / 2));
  const a = place(from, true);
  let b = place(to, false);
  if (clockwise) { while (b < a - 1e-9) b += 8; } else while (b > a + 1e-9) b -= 8;
  const lineTo = (p) => { const last = out.length ? out[out.length - 1].slice(-2) : from.p; if (Math.hypot(p[0] - last[0], p[1] - last[1]) > 1e-6) out.push(["L", ...p]); };
  const cornerAt = (i, f) => { const w = at(Math.PI + ((i + f) * Math.PI) / 2); return add(add(ps[i].c, u, w[0] * e.r), v, w[1] * e.r); };
  const turn = (k, f0, f1) => {   // round corner k from share f0 of its quarter to f1
    const i = ((k % 4) + 4) % 4;
    lineTo(cornerAt(i, f0));
    if (e.r > 0 && Math.abs(f1 - f0) > 1e-9) arc(out, ps[i].c, u, v, e.r, e.r, Math.PI + ((i + f0) * Math.PI) / 2, Math.PI + ((i + f1) * Math.PI) / 2);
  };
  if (clockwise) {
    for (let k = Math.floor(a / 2 + 1e-12); 2 * k <= b + 1e-9; k++) {
      const [f0, f1] = [Math.max(a - 2 * k, 0), Math.min(b - 2 * k, 1)];
      if (f0 <= 1 + 1e-9 && !(from.edge !== undefined && 2 * k < a) && !(to.sharp && 2 * k >= b - 1e-9)) turn(k, Math.min(f0, 1), Math.max(f1, 0));
    }
  } else {
    for (let k = Math.ceil((a - 1) / 2 - 1e-12); 2 * k + 1 >= b - 1e-9; k--) {
      const [f0, f1] = [Math.min(a - 2 * k, 1), Math.max(b - 2 * k, 0)];
      if (f0 >= -1e-9 && !(from.edge !== undefined && 2 * k + 1 > a) && !(to.sharp && 2 * k + 1 <= b + 1e-9)) turn(k, Math.max(f0, 0), Math.min(f1, 1));
    }
  }
  lineTo(to.p);
  return out;
}

// An outline as places by how far round they are, clockwise, as a share of the whole: at(share) is the place
// there, of(place) its share
function ring(e) {
  if (e.k === "oval") {
    const [piece] = pieces(e), u = across(e), v = down(e);
    return { at: (f) => { const w = at(f * TAU); return spot(piece, add(add(e.c, u, (w[0] * e.w) / 2), v, (w[1] * e.h) / 2)); }, of: (q) => inOval(e, q.p) / TAU };
  }
  const ps = pieces(e), u = across(e), v = down(e), long = (i) => (i % 2 ? e.h : e.w) - 2 * e.r, quarter = (e.r * Math.PI) / 2;
  const stretches = [0, 1, 2, 3].flatMap((i) => [{ i, l: quarter }, { i, l: long(i), edge: true }]), all = stretches.reduce((n, k) => n + k.l, 0) || 1;
  const before = (k) => stretches.slice(0, k).reduce((n, x) => n + x.l, 0);
  return {
    at: (f) => {
      let d = (((f % 1) + 1) % 1) * all, k = 0;
      while (k < 7 && d > stretches[k].l) d -= stretches[k++].l;
      const { i, edge } = stretches[k];
      if (!edge) { const w = at(Math.PI + ((i + (e.r ? d / quarter : 0)) * Math.PI) / 2); return spot(ps[i], add(add(ps[i].c, u, w[0] * e.r), v, w[1] * e.r)); }
      const n = normal(e, i), dir = normal(e, (i + 1) % 4), along = e.r + d;
      return { p: add(add(add(e.c, n, (i % 2 ? e.w : e.h) / 2), dir, -(i % 2 ? e.h : e.w) / 2), dir, along), i, edge: i, along, n };
    },
    of: (q) => {
      if (q.edge !== undefined) return (before(2 * q.edge + 1) + q.along - e.r) / all;
      const d = sub(q.p, ps[q.i].c), a = e.r > 0 ? clamp(wrap(Math.atan2(dot(d, v), dot(d, u)) - (Math.PI + (q.i * Math.PI) / 2)), 0, Math.PI / 2) : 0;
      return (before(2 * q.i) + a * e.r) / all;
    },
  };
}
// Places by stretches, eight of them clockwise: 2i is corner i's curve and 2i + 1 side i (an oval's sides are quarters,
// round the middles of its top, right, bottom and left, with nothing for corners). How long one is, the place a
// share of the way along it, and how far round (0 to 8) a place is; after: past a corner that has no curve
export const stretchLong = (e, k) => (e.k === "point" ? 0 : e.k === "oval" ? (k % 2 ? (Math.PI * (e.w + e.h)) / 8 : 0) : k % 2 ? Math.max(((k - 1) / 2 % 2 ? e.h : e.w) - 2 * e.r, 0) : (e.r * Math.PI) / 2);
export function onStretch(e, k, f) {
  const i = Math.floor(k / 2), u = across(e), v = down(e), ps = pieces(e);
  if (e.k === "oval") { const w = at((i + (k % 2 ? f : 0)) * (TAU / 4) - (3 * TAU) / 8); return spot(ps[0], add(add(e.c, u, (w[0] * e.w) / 2), v, (w[1] * e.h) / 2)); }
  if (!(k % 2)) { const w = at(Math.PI + ((i + f) * Math.PI) / 2); return spot(ps[i], add(add(ps[i].c, u, w[0] * e.r), v, w[1] * e.r)); }
  const n = normal(e, i), dir = normal(e, (i + 1) % 4), all = i % 2 ? e.h : e.w, along = e.r + f * Math.max(all - 2 * e.r, 0);
  return { p: add(add(add(e.c, n, (i % 2 ? e.w : e.h) / 2), dir, -all / 2), dir, along), i, edge: i, along, n };
}
export function roundTo(e, q, after = false) {
  if (e.k === "oval") { const x = ((((inOval(e, q.p) + (3 * TAU) / 8) % TAU) + TAU) % TAU) / (TAU / 4), i = Math.min(Math.floor(x), 3); return 2 * i + 1 + (x - i); }
  if (q.edge !== undefined) {
    const all = (q.edge % 2 ? e.h : e.w) - 2 * e.r;
    return 2 * q.edge + 1 + (all > EPS ? clamp((q.along - e.r) / all, 0, 1) : 0);
  }
  if (q.sharp || !(e.r > 0)) return 2 * q.i + (after ? 1 : 0);
  const d = sub(q.p, pieces(e)[q.i].c);
  return 2 * q.i + clamp(wrap(Math.atan2(dot(d, down(e)), dot(d, across(e))) - (Math.PI + (q.i * Math.PI) / 2)), 0, Math.PI / 2) / (Math.PI / 2);
}
// Where an outline, walked from a place on it, first goes into another end; where it only just touches that,
// where it's nearest
function goesIn(e, from, other, clockwise) {
  const r = ring(e), a = r.of(from), k = clockwise ? 1 : -1, n = 360, off = (f) => outBy(other, r.at(a + k * f).p);
  const lowest = (f) => {   // (near f, between it and the places looked at beside it)
    let v = off(f);
    for (let step = 1 / n; step > 1e-9; step /= 2) for (const d of [-step, step]) { const w = off(f + d); if (w < v) { v = w; f += d; } }
    return [v, f];
  };
  let best = [Infinity, 0], was = Infinity, now = off(1 / n), into = null;
  for (let i = 1; i < n && into === null; i++) {
    const next = off((i + 1) / n);
    if (now < 0) into = i / n;
    else if (now <= was && now <= next) {   // (a corner of it may be in between two of them)
      const low = lowest(i / n);
      if (low[0] < -1e-9) into = low[1]; else if (low[0] < best[0]) best = low;
    }
    [was, now] = [now, next];
  }
  if (into === null) return r.at(a + k * best[1]);
  let [lo, hi] = [Math.max(into - 1 / n, 0), into];
  for (let j = 0; j < 40; j++) { const m = (lo + hi) / 2; if (off(m) < 0) hi = m; else lo = m; }
  return r.at(a + k * lo);
}

// The callout -----------------------------------------------------------------------------------------

// The two lines, and what they go between, for ends s (the source) and t (the target). lines: {shape
// (straight, bent or curved), run (near: the target's near corners, or outside: round the outside of
// both), bend (how far along a bent line turns, 0 to 1), opening (how far apart the bends are), shift
// (how far the bends are to the side of the source's middle), leave and land ([left, right]: shares set
// by hand along the sides that face, null where mosaic sets them)}; open: the frame's opened between the
// lines; was: the side of the target the lines came to before; over: ends that overlap have lines too, straight
// ones along the outside of both (a zoom's), and `over` in what this gives says so.
// {ok: false} if the ends overlap (nothing goes between them), else {ok, m, sides, lines: [left, right]
// each {from, to (places), way (path commands from one to the other), bend (its bend, if bent)}}
export function between(s, t, lines = {}, { open = false, was = null, over = false } = {}) {
  const gap = apart(s, t);
  if (!(gap.gap > 0.01)) {
    const [a, b] = [pieces(s), pieces(t)], m = over && s.k !== "point" ? past(s, t, a, b) : null;
    if (!m) return { ok: false };
    return { ok: true, over: true, m, sides: { s: null, t: null }, gap: gap.gap, lines: [true, false].map((left) => { const [from, to] = bridge(a, b, m, left); return { from, to, way: [["L", ...to.p]] }; }) };
  }
  const sides = facing(s, t, was), out = lines.run === "outside";
  const [ps, pt] = [pieces(s), pieces(t)];
  // Which way across: square to a side that faces, so a turned callout's bends turn with it
  const m = sides.t !== null ? normal(t, sides.t).map((v) => -v) : sides.s !== null ? normal(s, sides.s) : gap.n;
  const pick = (all, side, k) => (side === null || out ? all : [all[(side + k) % 4]]);
  // (left of the way across is a source side's first corner and a target side's second)
  const cs = [pick(ps, s.k === "box" ? sides.s : null, 0), pick(ps, s.k === "box" ? sides.s : null, 1)];
  const ct = [pick(pt, t.k === "box" ? sides.t : null, 1), pick(pt, t.k === "box" ? sides.t : null, 0)];
  // Places set by hand, where an end has a side (or is an oval) for a share to be along
  const byHand = (e, side, list, mirror) => [0, 1].map((k) => (Number.isFinite(list?.[k]) && (side !== null || e.k === "oval")
    ? placeAt(e, side, list[k], gap.n, mirror, mirror && open) : null));
  const from = byHand(s, sides.s, lines.leave, false), to = byHand(t, sides.t, lines.land, true);
  const shape = lines.shape || "straight", w = [m[1], -m[0]];   // (w: to the left)
  const near = reach(ps, m), far = -reach(pt, m.map((v) => -v));
  const middle = dot(s.c, w) - (lines.shift || 0), along = near + (far - near) * clamp(lines.bend ?? 0.7, 0.02, 0.98);
  // A place set by hand, but hidden there from where its line goes (round a corner, or behind a turned side):
  // where mosaic would put it instead
  const hidden = (a, b) => { const n = facingOut(a); return n && dot(sub(b, a.p), n) < -1e-6; };
  const ends = [0, 1].map((k) => {
    const left = k === 0, dotAt = (q) => [{ c: q, r: 0 }];
    if (shape === "curved") {   // leaves and lands going straight across, so from the ends' edges to either side
      const side = left ? w : w.map((v) => -v);
      const edge = (all, way) => all.map((c) => spot(c, furthest(c, side))).sort((a, b) =>
        (Math.abs(dot(b.p, side) - dot(a.p, side)) > 1e-6 ? dot(b.p, side) - dot(a.p, side) : (dot(b.p, m) - dot(a.p, m)) * way))[0];
      const set = (q, way) => (q && !hidden(q, add(q.p, m, way)) ? q : null);
      const [p, q] = [set(from[k], 1) || edge(cs[k], 1), set(to[k], -1) || edge(ct[k], -1)];
      const a = add(p.p, m, near - dot(p.p, m)), b = add(q.p, m, far - dot(q.p, m)), l = (far - near) / 2;   // (level with the ends' fronts)
      const way = [["L", ...a], ["C", ...add(a, m, l), ...add(b, m, -l), ...b], ["L", ...q.p]];
      return { from: p, to: q, way: way.filter((c, i) => i === 1 || len(sub(c.slice(-2), i ? b : p.p)) > 1e-6) };
    }
    const bend = shape === "bent" ? add([m[0] * along, m[1] * along], w, middle + ((left ? 1 : -1) * Math.max(lines.opening ?? 12, 0)) / 2) : null;
    let [p, q] = [from[k], to[k]];
    const other = (a, auto) => bend || (a ? a.p : auto);
    const auto = bridge(cs[k], ct[k], gap.n, left);
    if (p && hidden(p, other(q, auto[1].p))) p = null;
    if (q && hidden(q, other(p, auto[0].p))) q = null;
    if (bend) {   // (a source turned so its side faces away from the bend: round the outside of it)
      const n = sides.s === null ? null : normal(s, sides.s), faces = !n || dot(sub(bend, cs[k][0].c), n) > cs[k][0].r;
      p ||= bridge(faces ? cs[k] : ps, dotAt(bend), m, left)[0];
      q ||= bridge(dotAt(bend), ct[k], m, left)[1];
      return { from: p, to: q, way: [["L", ...bend], ["L", ...q.p]], bend };
    }
    if (!p && !q) [p, q] = auto;
    p ||= bridge(cs[k], dotAt(q.p), gap.n, left)[0];
    q ||= bridge(dotAt(p.p), ct[k], gap.n, left)[1];
    return { from: p, to: q, way: [["L", ...q.p]] };
  });
  return { ok: true, m, sides, gap: gap.gap, lines: ends };
}
// Which way an outline faces at a place on it (null at a sharp corner)
function facingOut({ p, n, piece, sharp }) {
  if (n) return n;
  if (!piece || sharp) return null;
  const d = sub(p, piece.c);
  if (piece.rx !== undefined) return unit(add([0, 0], piece.u, dot(d, piece.u) / (piece.rx * piece.rx || 1)).map((x, i) => x + piece.v[i] * (dot(d, piece.v) / (piece.ry * piece.ry || 1))));
  return piece.r > 0 ? unit(d) : null;
}
// Where the two bends are, as bend, opening and shift, for one of them dragged to p (both move: they
// stay level with each other, and as far either side of the middle unless one: then only that one)
export function bendAt(s, t, lines, k, p, was = null, one = false) {
  const g = between(s, t, { ...lines, shape: "bent" }, { was });
  if (!g.ok) return {};
  const m = g.m, w = [m[1], -m[0]], near = reach(pieces(s), m), far = -reach(pieces(t), m.map((v) => -v));
  const bend = clamp((dot(p, m) - near) / Math.max(far - near, EPS), 0.02, 0.98), side = k ? -1 : 1;
  const mid = dot(s.c, w) - (lines.shift || 0), off = (dot(p, w) - mid) * side;
  if (!one) return { bend, opening: Math.max(2 * off, 0) };
  const other = (lines.opening ?? 12) / 2, a = Math.max(off, -other);
  return { bend, opening: a + other, shift: (lines.shift || 0) - (side * (a - other)) / 2 };
}

// A way run backwards, from its end back to p
export function back(p, way) {
  const pts = [p, ...way.map((c) => c.slice(-2))], out = [];
  for (let i = way.length - 1; i >= 0; i--) {
    const c = way[i];
    out.push(c[0] === "L" ? ["L", ...pts[i]] : ["C", c[3], c[4], c[1], c[2], ...pts[i]]);
  }
  return out;
}
// Along an end from one line to the other. Both at one corner, the end's between them where the rest of it is on
// the way (m) from there: a small box beside a large frame, its lines from its far corner. Then all the way round
function nearSide(e, from, to, clockwise, m) {
  if (e.k === "point" || len(sub(from.p, to.p)) > 1e-6 || dot(sub(e.c, from.p), m) <= 1e-6) return walk(e, from, to, clockwise);
  const r = ring(e), half = r.at(r.of(from) + 0.5);
  return [...walk(e, from, half, clockwise), ...walk(e, half, to, clockwise)];
}
// The area between: down one line, along the target's near edge, back up the other and along the source
// (over: round behind it, so the area goes over what it starts from: between two ticks). Between ends that
// overlap, what's left of it on each side of them, as far as where their outlines meet
export function areaPath(g, s, t, over = false) {
  const [a, b] = g.lines;
  if (g.over) {
    return [[a, false], [b, true]].flatMap(([l, clockwise]) => {
      const [p, q] = [goesIn(t, l.to, s, clockwise), goesIn(s, l.from, t, !clockwise)];
      return [["M", ...l.from.p], ...l.way, ...walk(t, l.to, p, clockwise), ["L", ...q.p], ...walk(s, q, l.from, clockwise), ["Z"]];
    });
  }
  return [["M", ...a.from.p], ...a.way, ...nearSide(t, a.to, b.to, false, g.m.map((v) => -v)), ...back(b.from.p, b.way), ...nearSide(s, b.from, a.from, over, g.m), ["Z"]];
}
// The lines and the frame opened between them, as one path: in along one line, round the frame the far
// way, and back out along the other
export function openPath(g, t, go = walk) {   // (go: walk, or round what's on the outline too: tabgeom.walkRound)
  const [a, b] = g.lines, one = len(sub(a.from.p, b.from.p)) < 0.02;
  return [["M", ...a.from.p], ...a.way, ...go(t, a.to, b.to, true), ...back(b.from.p, b.way), ...(one ? [["Z"]] : [])];
}
// Points along path commands, for tests and hit tests
export function samples(cmds, per = 12) {
  const out = [];
  let p = [0, 0];
  for (const c of cmds) {
    if (c[0] === "Z") continue;
    if (c[0] === "C") for (let i = 1; i <= per; i++) {
      const t = i / per, k = 1 - t, f = [k * k * k, 3 * k * k * t, 3 * k * t * t, t * t * t];
      out.push([0, 1].map((d) => f[0] * p[d] + f[1] * c[1 + d] + f[2] * c[3 + d] + f[3] * c[5 + d]));
    } else out.push(c.slice(-2));
    p = c.slice(-2);
  }
  return out;
}
