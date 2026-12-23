// A bracket's geometry, by itself: a square or round bracket or a curly brace along a side of something, its tip
// out from it. No document and no window here (calloutbracket.js holds those), so the tests run it on its own
// (tests/callout_checks.mjs). Ends are calloutgeom's, in points on the page, y down.
//
// What it spans is a side (0 top, 1 right, 2 bottom, 3 left) of an end, or a stretch: an end with no thickness,
// whose sides are 0 and 2. Places along a side are shares of it from its left end, or its top, to the other,
// whichever side it is, so a bracket that changes sides keeps its tip where it was. A bracket is one of the
// preset shapes right bracket and right brace, turned so its right is out from the side.
import { faceOf, frontOf, samples } from "./calloutgeom.js";

export const SHAPES = [["square", "Square bracket"], ["round", "Round bracket"], ["brace", "Curly brace"]];
export const DEPTH = { square: 3, round: 4, brace: 6 }, GAP = 2;   // (pt: how deep each starts, and how far off what it spans)
const KEEP = 3;           // points another side has to win by before a bracket changes sides
const THIN = 0.5;         // a side shorter than this has no room for one (pt)
const EPS = 1e-6;

const dot = (a, b) => a[0] * b[0] + a[1] * b[1];
const add = (a, b, k = 1) => [a[0] + b[0] * k, a[1] + b[1] * k];
const sub = (a, b) => [a[0] - b[0], a[1] - b[1]];
const len = (a) => Math.hypot(a[0], a[1]);
const clamp = (v, lo, hi) => Math.min(Math.max(v, lo), hi);

// Which way along a side goes from its left end or its top (away from the end's own turn)
export const alongOf = (e, side) => faceOf(e, side % 2 ? 2 : 1);
export const longOf = (e, side) => (side % 2 ? e.h : e.w), deepOf = (e, side) => (side % 2 ? e.w : e.h);
const boxed = (e) => (e.k === "point" ? { k: "box", c: e.c, w: 0, h: 0, rot: 0, r: 0 } : e);

// Two points on the page as a stretch's are kept: from the left one, or the top one, to the other
export function inOrder(p, q) {
  const d = sub(q, p);
  return d[0] < -EPS || (Math.abs(d[0]) <= EPS && d[1] < 0) ? [q, p] : [p, q];
}
// The stretch from p to q
export function stretchOf(p, q) {
  const v = sub(q, p), tiny = EPS * Math.max(len(v), 1);
  const rot = Math.abs(v[0]) <= tiny ? (v[1] < 0 ? 270 : 90) : Math.abs(v[1]) <= tiny ? (v[0] < 0 ? 180 : 0) : (Math.atan2(v[1], v[0]) * 180) / Math.PI;
  return { k: "box", c: [(p[0] + q[0]) / 2, (p[1] + q[1]) / 2], w: len(v), h: 0, r: 0, rot };
}
// Its two ends again
export function endsOf(e, side = 0) {
  const t = boxed(e), n = faceOf(t, side), dir = alongOf(t, side), m = add(t.c, n, deepOf(t, side) / 2), l = longOf(t, side) / 2;
  return [add(m, dir, -l), add(m, dir, l)];
}

// The side of e that faces another end t: the one all of t is furthest out from, else its middle. was: the side
// so far, kept while no other's clearly better
export function sideTo(e0, t, was = null) {
  const e = boxed(e0), sides = [0, 1, 2, 3], room = sides.filter((i) => longOf(e, i) > THIN), all = room.length ? room : sides;
  const out = (i, far) => far - dot(e.c, faceOf(e, i)) - deepOf(e, i) / 2;
  let score = (i) => out(i, -frontOf(t, faceOf(e, i).map((v) => -v)));
  if (all.every((i) => score(i) <= 0)) score = (i) => out(i, dot(t.c, faceOf(e, i)));
  const best = [...all].sort((a, b) => score(b) - score(a))[0];
  return all.includes(was) && score(best) - score(was) < KEEP ? was : best;
}
// The side a page point is out from (for the pointer): of a box it's in, the side it's nearest
export const sideAt = (e, p) => sideTo(e, { k: "point", c: p });

// A bracket along a side of e. look: {shape, depth, gap (from the side to its two ends; under 0, over what it
// spans), curve (how far along it its ends' curves go, pt; none: what the shape has), tip (0 to 1)}; span: the
// shares of the side it goes from and to. Gives {ends, tip (points), n (out), dir, long, depth, curve, share (the
// tip's), spine (an end: its straight part, out at its full depth), geom, frame, rot, adj (the shape)}
export function brace(e0, side, look = {}, span = [0, 1]) {
  const e = boxed(e0), n = faceOf(e, side), dir = alongOf(e, side), shape = look.shape || "square", curly = shape === "brace";
  const [a, b] = [Math.min(...span), Math.max(...span)], whole = longOf(e, side), long = Math.max((b - a) * whole, 0.01), depth = Math.max(look.depth ?? DEPTH[shape], 0.05);
  const start = add(add(add(e.c, n, deepOf(e, side) / 2 + (look.gap ?? GAP)), dir, ((a + b) / 2 - 0.5) * whole), dir, -long / 2);
  const at = (d, out) => add(add(start, dir, d), n, out);
  const want = clamp(look.tip ?? 0.5, curly ? 0.02 : 0, curly ? 0.98 : 1);
  const most = curly ? (Math.min(want, 1 - want) * long) / 2 : long / 2, curve = clamp(look.curve ?? { square: 0, round: Infinity, brace: depth / 2 }[shape], 0, most);
  // (a bracket's tip is on its straight part, so of a wholly round one in its middle)
  const share = curly ? want : clamp(want, curve / long, 1 - curve / long), d = share * long;
  const flat = Math.max(long - 2 * curve, 0), c = at(long / 2, depth / 2), ss = Math.min(depth, long), clockwise = side < 2;   // (the shape's drawn clockwise)
  const rot = (((Math.round(((Math.atan2(n[1], n[0]) * 180) / Math.PI) * 1e6) / 1e6) % 360) + 360) % 360;
  return { ends: [at(0, 0), at(long, 0)], tip: at(d, depth), n, dir, long, depth, curve, share, side,
    spine: { k: "box", c: at(long / 2, depth), r: 0, rot: e.rot || 0, ...(side % 2 ? { w: 0, h: flat } : { w: flat, h: 0 }) },
    geom: curly ? "rightBrace" : "rightBracket", frame: [c[0] - depth / 2, c[1] - long / 2, depth, long], rot,
    adj: curly ? { adj1: curve / ss, adj2: clockwise ? share : 1 - share } : { adj: curve / ss } };
}
// Its outline as path commands, as the engine draws the shape: a right bracket's or right brace's, turned and
// mirrored as it is
const K = 0.5522847498307936;   // (a quarter of an ellipse as a curve)
export function outline({ geom, frame: [x, y, w, h], rot = 0, adj = {}, flip_h = false, flip_v = false }) {
  const a = (rot * Math.PI) / 180, [cos, sin] = [Math.cos(a), Math.sin(a)], m = [x + w / 2, y + h / 2];
  const on = (u, v) => { const [p, q] = [(flip_h ? -1 : 1) * (u - w / 2), (flip_v ? -1 : 1) * (v - h / 2)]; return [m[0] + p * cos - q * sin, m[1] + p * sin + q * cos]; };
  const ss = Math.min(w, h), out = [["M", ...on(0, 0)]], to = (...p) => out.push(["L", ...on(...p)]);
  // (a quarter from p to q, along to the corner between them first: across, or down)
  const quarter = (p, q, across) => { const c = across ? [q[0], p[1]] : [p[0], q[1]], mix = (r) => [0, 1].map((i) => r[i] + (c[i] - r[i]) * K); out.push(["C", ...on(...mix(p)), ...on(...mix(q)), ...on(...q)]); };
  if (geom === "rightBrace") {
    const t = clamp(adj.adj2 ?? 0.5, 0, 1), c = clamp((adj.adj1 ?? 0.08333) * ss, 0, (Math.min(t, 1 - t) * h) / 2), y3 = t * h;
    quarter([0, 0], [w / 2, c], true);
    to(w / 2, y3 - c);
    quarter([w / 2, y3 - c], [w, y3], false);
    quarter([w, y3], [w / 2, y3 + c], true);
    to(w / 2, h - c);
    quarter([w / 2, h - c], [0, h], false);
  } else {
    const c = clamp((adj.adj ?? 0.08333) * ss, 0, h / 2);
    quarter([0, 0], [w, c], true);
    to(w, h - c);
    quarter([w, h - c], [0, h], false);
  }
  return out;
}
export const points = (shape, per = 16) => samples(outline(shape), per);

// Whether a path (points) goes across a bracket (points, from one of its ends to the other), or in between it and what
// it's on: but right where it starts from it or ends at it (`at`), and a hair inside the round of a corner it leaves along
export function crosses(path, bracket, at) {
  const cut = (p, q, a, b) => {
    const r = sub(q, p), s = sub(b, a), d = r[0] * s[1] - r[1] * s[0], v = sub(a, p);
    if (Math.abs(d) < 1e-12) return null;
    const t = (v[0] * s[1] - v[1] * s[0]) / d, u = (v[0] * r[1] - v[1] * r[0]) / d;
    return t >= -1e-9 && t <= 1 + 1e-9 && u >= -1e-9 && u <= 1 + 1e-9 ? add(p, r, t) : null;
  };
  const off = (p) => Math.min(...bracket.slice(1).map((b, i) => { const a = bracket[i], d = sub(b, a), t = clamp(dot(sub(p, a), d) / (dot(d, d) || 1), 0, 1); return len(sub(p, add(a, d, t))); }));
  const inside = (p) => bracket.reduce((odd, b, i) => { const a = bracket[(i || bracket.length) - 1]; return (a[1] > p[1]) !== (b[1] > p[1]) && p[0] < a[0] + ((p[1] - a[1]) / (b[1] - a[1])) * (b[0] - a[0]) ? !odd : odd; }, false);
  const xs = bracket.map((p) => p[0]), ys = bracket.map((p) => p[1]), box = [Math.min(...xs), Math.min(...ys), Math.max(...xs), Math.max(...ys)];
  for (let i = 1; i < path.length; i++) {
    const [p, q] = [path[i - 1], path[i]], [x0, x1, y0, y1] = [Math.min(p[0], q[0]), Math.max(p[0], q[0]), Math.min(p[1], q[1]), Math.max(p[1], q[1])];
    if (x1 < box[0] || x0 > box[2] || y1 < box[1] || y0 > box[3]) continue;
    for (let j = 1; j < bracket.length; j++) {
      const x = cut(p, q, bracket[j - 1], bracket[j]);
      if (x && at.every((e) => len(sub(x, e)) > 1)) return true;
    }
    const n = Math.min(Math.ceil(len(sub(q, p))), 200);
    for (let k = 0; k <= n; k++) { const x = add(p, sub(q, p), k / (n || 1)); if (inside(x) && off(x) > 0.15) return true; }
  }
  return false;
}
