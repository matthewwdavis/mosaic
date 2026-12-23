// The parts of a callout's outlines left out: of the frame it goes to, and of the outline round what it starts from.
//
// An outline goes round clockwise in eight stretches, each a number k: 2i is the curve at corner i (none where the
// corners are sharp, and on an ellipse) and 2i + 1 side i, corners and sides as in calloutgeom (0 the top). An ellipse's
// sides are the quarters its top, right, bottom and left are the middles of, so what's left out stays as an outline
// changes from one to the other. A part left out is [k, from, to]: how far along its stretch, 0 to 1, it goes from and
// to, or "1" or "2" for where that line meets the outline, wherever that is now. The part between the two lines isn't
// in the list: it's `open`, of either end.
import { apply, frameMatrix, invert } from "./util.js";
import * as geo from "./calloutgeom.js";

const N = 8, EPS = 1e-6, TINY = 0.02;   // (a piece shorter than this many points isn't drawn, or offered)
const hold = (v) => Math.min(Math.max(v, 0), 1), mod = (v) => ((v % N) + N) % N;

// What's left out, mirrored: about an upright line through the middle, or (upright) a level one
export function mirrorCut(hide, upright) {
  const other = { 1: "2", 2: "1" }, back = (v) => (typeof v === "string" ? other[v] : 1 - v);
  return hide.map(([k, a, b]) => [k % 2 ? 2 * (upright ? [2, 1, 0, 3] : [0, 3, 2, 1])[(k - 1) / 2] + 1 : 2 * (upright ? [3, 2, 1, 0] : [1, 0, 3, 2])[k / 2], back(b), back(a)]);
}
// The same turned by quarters
const turnCut = (hide, by) => hide.map(([k, a, b]) => [mod(k + 2 * by), a, b]);
// How an end's own sides are on the page, for one on an object (m: from that to the page), whose sides are the object's:
// {by: quarters round, mirrored}
export function sidesOn(m, e) {
  if (!m) return { by: 0, mirrored: false };
  const up = [-m[2], -m[3]], mirrored = m[0] * m[3] - m[1] * m[2] < 0;
  let by = 0;
  for (let i = 1; i < 4; i++) if (geo.faceOf(e, i)[0] * up[0] + geo.faceOf(e, i)[1] * up[1] > geo.faceOf(e, by)[0] * up[0] + geo.faceOf(e, by)[1] * up[1] + EPS) by = i;
  return { by, mirrored };
}
// What's left out by the object's own sides, by the page's; and back
export const toPage = (hide, { by, mirrored }) => turnCut(mirrored ? mirrorCut(hide, false) : hide, by);
export const toOwn = (hide, { by, mirrored }) => { const t = turnCut(hide, -by); return mirrored ? mirrorCut(t, false) : t; };

// A piece of an outline from one place on it round to another, clockwise. Places: {t: 0 to 8, q: calloutgeom's}
const long = (e, a, b) => { let n = 0; for (let t = a; t < b - EPS;) { const next = Math.min(Math.floor(t + EPS) + 1, b); n += (next - t) * geo.stretchLong(e, mod(Math.floor(t + EPS))); t = next; } return n; };
// Where the lines meet an end's outline: [left, right], and which way round is between them
const places = (lines, end) => lines.map((l) => (end === "to" ? l.to : l.from));
function facing(e, lines, end) {
  if (lines.length < 2) return null;
  const [l, r] = places(lines, end), [from, to] = end === "to" ? [r, l] : [l, r];   // (clockwise along the side that faces)
  const a = { t: geo.roundTo(e, from, false), q: from }, b = { t: geo.roundTo(e, to, true), q: to }, n = mod(b.t - a.t);
  return Math.hypot(from.p[0] - to.p[0], from.p[1] - to.p[1]) < TINY ? null : { a, b: { ...b, t: a.t + n } };
}
function resolve(e, [k, from, to], lines, end) {
  const at = (v, first) => {
    if (typeof v !== "string") return { t: k + hold(v), q: geo.onStretch(e, k, hold(v)) };
    const q = places(lines, end)[+v - 1];
    if (!q) return { t: k + (first ? 0 : 1), q: geo.onStretch(e, k, first ? 0 : 1) };
    const t = geo.roundTo(e, q, !first), off = mod(t - k + N / 2 - 0.5) - N / 2 + 0.5;   // (how far along this stretch, round either way)
    return off >= -EPS && off <= 1 + EPS ? { t: k + hold(off), q } : { t: k + hold(off), q: geo.onStretch(e, k, hold(off)) };
  };
  const a = at(from, true), b = at(to, false);
  return b.t - a.t > EPS ? { a, b } : null;
}
// The pieces of an outline that are drawn, as [from, to] places clockwise; null if all of it is
export function drawn(e, lines, end, { open = false, hide = [] }) {
  const cuts = [open ? facing(e, lines, end) : null, ...hide.map((c) => resolve(e, c, lines, end))].filter(Boolean).sort((x, y) => x.a.t - y.a.t), on = [];
  if (!cuts.length) return null;
  const later = (x, y) => (y.t > x.t + EPS ? y : x);
  for (const { a, b } of cuts) { const last = on.at(-1); if (last && a.t <= last.b.t + EPS) last.b = later(last.b, b); else on.push({ a, b }); }
  for (let i = 0; on.length > 1 && i < 8; i++) {   // (one that goes on past the top left corner)
    const last = on.at(-1), first = on[0];
    if (last.b.t - N < first.a.t - EPS) break;
    on.pop();
    on[0] = { a: { t: last.a.t - N, q: last.a.q }, b: later(first.b, { t: last.b.t - N, q: last.b.q }) };
  }
  if (on.length === 1 && on[0].b.t - on[0].a.t > N - EPS) return [];
  return on.map(({ b }, i) => [b, i + 1 < on.length ? on[i + 1].a : { t: on[0].a.t + N, q: on[0].a.q }]).filter(([a, b]) => long(e, a.t, b.t) > TINY);
}
// A piece as path commands. nib: goes on this far along the line that meets it there, so the two turn the corner as one
export function pieceWay(e, [a, b], lines = [], end = "to", nib = 0) {
  const all = nib ? places(lines, end) : [], along = (q) => {
    const k = all.indexOf(q);
    if (k < 0) return null;
    const { from, way } = lines[k], pts = [from.p, ...geo.samples([["M", ...from.p], ...way], 24)], [p, n] = end === "to" ? [pts.at(-1), pts.at(-2)] : [pts[0], pts.find((x) => Math.hypot(x[0] - pts[0][0], x[1] - pts[0][1]) > EPS) || pts[0]];
    const d = Math.hypot(n[0] - p[0], n[1] - p[1]);
    return d > EPS ? [0, 1].map((i) => p[i] + ((n[i] - p[i]) * Math.min(nib, d)) / d) : null;
  };
  const [s, t] = [along(a.q), along(b.q)];
  return [["M", ...(s || a.q.p)], ...(s ? [["L", ...a.q.p]] : []), ...geo.walk(e, a.q, b.q, true), ...(t ? [["L", ...t]] : [])];
}
// The lines and an opened frame's pieces as few paths as can be: in along a line, round what it meets, and back out
export function openWays(g, e, pieces) {
  const [a, b] = g.lines, back = geo.back(b.from.p, b.way), out = [], from = (q) => pieces.find(([x]) => x.q === q), to = (q) => pieces.find(([, x]) => x.q === q);
  const first = from(a.to), last = to(b.to), one = Math.hypot(a.from.p[0] - b.from.p[0], a.from.p[1] - b.from.p[1]) < 0.02;
  const joined = first && first === last;
  out.push([["M", ...a.from.p], ...a.way, ...(first ? geo.walk(e, first[0].q, first[1].q, true) : []), ...(joined ? [...back, ...(one ? [["Z"]] : [])] : [])]);
  if (!joined) out.push(last ? [["M", ...last[0].q.p], ...geo.walk(e, last[0].q, last[1].q, true), ...back] : [["M", ...b.to.p], ...back]);
  // (from one point, one path through that, so its corner there is one)
  if (!joined && one) out.splice(0, 2, [...(last ? [["M", ...last[0].q.p], ...geo.walk(e, last[0].q, last[1].q, true)] : [["M", ...b.to.p]]), ...back, ...out[0].slice(1)]);
  return [...out, ...pieces.filter((p) => p !== first && p !== last).map((p) => pieceWay(e, p))].flat();
}
// An outline as a shape (its frame, turn and corners), with only some of its pieces
export function asPieces(shape, ways) {
  const m = invert(frameMatrix(shape.frame, shape.rot || 0)), [, , w, h] = shape.frame, r = (v) => Math.round(v * 1e4) / 1e4 || 0;
  const own = (cmds) => cmds.map(([op, ...v]) => [op, ...[0, 2, 4].filter((i) => i < v.length).flatMap((i) => apply(m, v[i], v[i + 1]).map(r))]);
  return { frame: [...shape.frame], rot: shape.rot || 0, flip_h: false, flip_v: false, geom: "custom", path: { subpaths: ways.map((c) => ({ w, h, cmds: own(c), fill: false, stroke: true })) } };
}

// For choosing them: every stretch of an outline that can be left out or put back by itself, clockwise: {cut: a part for
// `hide`, or null for the one between the lines; a, b: places; off: left out now}
export function choices(e, lines, end, { open = false, hide = [] }) {
  const face = facing(e, lines, end), off = hide.map((c) => resolve(e, c, lines, end)).filter(Boolean), out = [];
  const within = ({ a, b }, t) => mod(t - a.t) < b.t - a.t - EPS;
  if (face) out.push({ cut: null, ...face, off: open || off.some(({ a, b }) => a.t <= face.a.t + EPS && b.t >= face.b.t - EPS) });
  for (let k = 0; k < N; k++) {
    if (geo.stretchLong(e, k) < TINY) continue;
    const marks = [{ v: 0, f: 0 }, { v: 1, f: 1 }];
    if (face) for (const [i, p] of places(lines, end).entries()) { const f = mod(geo.roundTo(e, p, false) - k); if (f > 1e-3 && f < 1 - 1e-3) marks.push({ v: String(i + 1), f }); }
    for (const [j, a, b] of hide) if (j === k) for (const v of [a, b]) if (typeof v === "number" && v > 1e-3 && v < 1 - 1e-3) marks.push({ v, f: v });
    marks.sort((x, y) => x.f - y.f);
    for (const [i, x] of marks.entries()) {
      const y = marks[i + 1], mid = y && k + (x.f + y.f) / 2;
      if (!y || (y.f - x.f) * geo.stretchLong(e, k) < TINY || (face && within(face, mid))) continue;
      const one = resolve(e, [k, x.v, y.v], lines, end);
      if (one) out.push({ cut: [k, x.v, y.v], ...one, off: off.some((o) => within(o, mid)) });
    }
  }
  return out;
}
const covers = (c, [k, a, b], at) => c[0] === k && at(c[1]) <= at(a) + EPS && at(c[2]) >= at(b) - EPS;
// The list with one of those left out, or put back. A corner between two sides left out goes with them, and comes back
// with either
export function toggled(hide, { cut, off }, e, lines, end) {
  const at = (v) => { if (typeof v === "number") return v; const q = places(lines, end)[+v - 1]; return q ? hold(mod(geo.roundTo(e, q, false) - cut[0])) : 0; }, whole = (l, k) => l.some((c) => c[0] === k && at(c[1]) < EPS && at(c[2]) > 1 - EPS);
  const [k, a, b] = cut, all = a === 0 && b === 1;
  if (!off) {
    let out = [...hide.filter((c) => !covers([k, a, b], c, at)), [k, a, b]];
    const mine = out.filter((c) => c[0] === k).sort((x, y) => at(x[1]) - at(y[1]));   // (joined on to what's left out beside it)
    const joined = [];
    for (const c of mine) { const l = joined.at(-1); if (l && at(c[1]) <= at(l[2]) + EPS) { if (at(c[2]) > at(l[2])) l[2] = c[2]; } else joined.push([...c]); }
    out = [...out.filter((c) => c[0] !== k), ...joined];
    if (k % 2) for (const [corner, next] of [[mod(k + 1), mod(k + 2)], [mod(k - 1), mod(k - 2)]]) if (whole(out, k) && whole(out, next) && !whole(out, corner)) out.push([corner, 0, 1]);
    return out;
  }
  const out = hide.flatMap((c) => {   // (what's left out round it stays so)
    if (c[0] !== k || at(c[2]) <= at(a) + EPS || at(c[1]) >= at(b) - EPS) return [c];
    return [[k, c[1], a], [k, b, c[2]]].filter(([, x, y]) => at(y) - at(x) > 1e-3);
  });
  return all && k % 2 ? out.filter((c) => c[0] !== mod(k + 1) && c[0] !== mod(k - 1)) : out;
}
// The parts of an outline that shapes (boxes on the page) lie over, for shapes drawn to hide them. slack: how much
// further a cut end reaches than the outline goes (its cap)
export function hiddenBy(e, boxes, slack = 0) {
  const out = [], under = (p) => boxes.some((b) => p[0] >= b[0] - 0.01 && p[0] <= b[2] + 0.01 && p[1] >= b[1] - 0.01 && p[1] <= b[3] + 0.01);
  for (let k = 0; k < N; k++) {
    const l = geo.stretchLong(e, k), n = Math.max(Math.ceil(l / 0.05), 8), off = (f) => under(geo.onStretch(e, k, f).p);
    if (l < TINY) continue;
    let from = null;
    for (let i = 0; i <= n; i++) {
      const on = off(i / n);
      if (on && from === null) from = i;
      if (from !== null && (!on || i === n)) {
        const [a, b] = [from ? from / n - slack / l : 0, on ? 1 : (i - 1) / n + slack / l].map((v) => Math.round(hold(v) * 1e4) / 1e4);
        if ((b - a) * l > 0.3) out.push([k, a, b]);
        from = null;
      }
    }
  }
  return out;
}
export const SIDE_NAMES = ["Top", "Right", "Bottom", "Left"];
const CORNERS = ["Top left", "Top right", "Bottom right", "Bottom left"];
// Its name, by where on the page it is (however the outline's turned)
export function cutName(e, cut) {
  if (!cut) return "Between the lines";
  const side = (i) => { const [x, y] = geo.faceOf(e, i); return Math.abs(y) >= Math.abs(x) ? (y < 0 ? 0 : 2) : x > 0 ? 1 : 3; };
  return cut[0] % 2 ? SIDE_NAMES[side((cut[0] - 1) / 2)] : `${CORNERS[side(cut[0] / 2)]} corner`;
}
