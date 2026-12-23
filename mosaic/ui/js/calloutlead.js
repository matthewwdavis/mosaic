// A leader's geometry, by itself: one line from what it points at to its label, straight, with one elbow or
// curved. No document and no window here (callout.js holds those), so the tests run it on its own
// (tests/callout_checks.mjs). Ends are calloutgeom's, in points on the page, y down.
//
// The line is worked out from the middle of what it points at, then cut where it comes out of that, so a line
// to a whole object ends on its outline, pointing at its middle. It leaves the label from the middle of the
// side that faces, straight out for an elbow. A curve is an arc of a circle, or one leaning to one end:
//   bow   how far its middle is off the straight line between its ends, as a share of that line (0 to BOW)
//   lean  how far along that line its middle is (0.5: an arc of a circle)
//   way   1 or -1: which side it's curved to, left or right of the way from the point to the label
import { box, faceOf, frameOf, outBy, samples } from "./calloutgeom.js";

export const BOW = 0.38, ANGLES = [30, 45, 60, 90];
const KEEP = 3;                  // points another side of the label has to win by before the line changes sides
const CLEAR = 0.17, EASY = 0.3;  // how straight out of the label a curve has to leave, and to change back to it
const EPS = 1e-6;

const dot = (a, b) => a[0] * b[0] + a[1] * b[1];
const add = (a, b, k = 1) => [a[0] + b[0] * k, a[1] + b[1] * k];
const sub = (a, b) => [a[0] - b[0], a[1] - b[1]];
const len = (a) => Math.hypot(a[0], a[1]);
const unit = (a) => { const l = len(a) || 1; return [a[0] / l, a[1] / l]; };
const clamp = (v, lo, hi) => Math.min(Math.max(v, lo), hi);
const left = (d) => [d[1], -d[0]];
const longOf = (t, side) => (side % 2 ? t.h : t.w), deepOf = (t, side) => (side % 2 ? t.w : t.h);

// A place on a label's outline and which way is out there: side (0 top, 1 right, 2 bottom, 3 left) and share
// (0 to 1, clockwise along it). On an oval, a quarter of it each
export function outlineAt(t, side, share) {
  const n = faceOf(t, side), along = faceOf(t, (side + 1) % 4);
  if (t.k !== "oval") {
    const x = (share - 0.5) * longOf(t, side), y = deepOf(t, side) / 2, r = t.r || 0, past = Math.abs(x) - (longOf(t, side) / 2 - r);
    if (r > 0 && past > EPS) {   // (on a rounded corner)
      const up = Math.sqrt(Math.max(r * r - past * past, 0)), k = Math.sign(x);
      return { p: add(add(t.c, along, x), n, y - r + up), n: unit(add([n[0] * up, n[1] * up], along, k * past)) };
    }
    return { p: add(add(t.c, along, x), n, y), n };
  }
  const a = ((share - 0.5) * Math.PI) / 2, [rn, ra] = [deepOf(t, side) / 2, longOf(t, side) / 2], [c, s] = [Math.cos(a), Math.sin(a)];
  return { p: add(add(t.c, n, rn * c), along, ra * s), n: unit(add([n[0] * ra * c, n[1] * ra * c], along, rn * s)) };
}
// The place on it nearest a page point: [side, share]
export function placeNear(t, p) {
  const [side, share] = roughly(t, p);
  if (t.k !== "oval" && !(t.r > 0)) return [side, share];
  const at = (q) => [Math.floor(((q % 4) + 4) % 4) % 4, (((q % 4) + 4) % 4) % 1], off = (q) => len(sub(p, outlineAt(t, ...at(q)).p));
  let q = side + Math.min(share, 1 - 1e-12), d = off(q);
  for (let step = 0.25; step > 1e-9; step /= 2) for (const k of [-step, step]) { const e = off(q + k); if (e < d) { d = e; q += k; } }
  return at(q);
}
function roughly(t, p) {
  if (t.k === "oval") {
    const [u, v] = [faceOf(t, 1), faceOf(t, 2)], d = sub(p, t.c), a = Math.atan2(dot(d, v) / (t.h || 1), dot(d, u) / (t.w || 1)), q = ((a / (Math.PI / 2) + 1.5) % 4 + 4) % 4;   // (0 at the start of the top's quarter)
    return [Math.floor(q) % 4, q - Math.floor(q)];
  }
  let best = null;
  for (let side = 0; side < 4; side++) {
    const share = clamp(dot(sub(p, t.c), faceOf(t, (side + 1) % 4)) / (longOf(t, side) || 1) + 0.5, 0, 1), d = len(sub(p, outlineAt({ ...t, r: 0 }, side, share).p));
    if (!best || d < best.d - EPS) best = { d, at: [side, share] };
  }
  return best.at;
}

// A curve from a to b as one cubic: an arc of a circle where lean is 0.5. pull: how far towards where the lines it
// leaves its ends along meet its two handles go, for an ellipse's arc
export const pullOf = (half) => { const w = Math.cos(half); return (4 * w) / (3 * (1 + w)); };   // (an arc's, of twice this turn)
export function curve(a, b, { bow = 0.18, lean = 0.5, way = 1, pull = null } = {}) {
  const d = sub(b, a), h = clamp(bow, 0, BOW);
  if (h < 1e-4 || len(d) < EPS) return ["L", ...b];
  const k = pull ? clamp(pull, 0.3, 0.9) : pullOf(2 * Math.atan(2 * h));
  const top = add(add(a, d, 0.5 + ((clamp(lean, 0.25, 0.75) - 0.5) * 4) / (3 * k)), left(d), (way * h * 4) / (3 * k));
  return ["C", ...add(a, sub(top, a), k), ...add(b, sub(top, b), k), ...b];
}
// The bow, lean and way of a curve from a to b whose middle is at p
export function bowAt(a, b, p) {
  const d = sub(b, a), l2 = dot(d, d) || 1, h = dot(sub(p, a), left(d)) / l2;
  return { bow: clamp(Math.abs(h), 0, BOW), lean: clamp(dot(sub(p, a), d) / l2, 0.25, 0.75), way: h < 0 ? -1 : 1 };
}

const cubicAt = ([a, b, c, d], t) => { const k = 1 - t; return [0, 1].map((i) => k * k * k * a[i] + 3 * k * k * t * b[i] + 3 * k * t * t * c[i] + t * t * t * d[i]); };
// The rest of a cubic from t on
function restOf([a, b, c, d], t) {
  const mix = (p, q) => add(p, sub(q, p), t), [ab, bc, cd] = [mix(a, b), mix(b, c), mix(c, d)], [abc, bcd] = [mix(ab, bc), mix(bc, cd)];
  return [mix(abc, bcd), bcd, cd, d];
}
// A path from inside an end cut where it last comes out of that: {p, way}; null if it never does
function cutOut(s, p, way) {
  if (s.k === "point") return { p, way };
  const inside = (q) => outBy(s, q) < 0;
  let at = p, last = null;
  for (const [i, c] of way.entries()) {
    const seg = c[0] === "C" ? [at, [c[1], c[2]], [c[3], c[4]], [c[5], c[6]]] : [at, add(at, sub(c.slice(1), at), 1 / 3), add(at, sub(c.slice(1), at), 2 / 3), c.slice(1)];
    for (let k = 0; k <= 64; k++) if (inside(cubicAt(seg, k / 64))) last = { i, seg, t: k / 64, line: c[0] === "L" };
    at = c.slice(-2);
  }
  if (inside(at)) return null;
  if (!last) return { p, way };
  let [lo, hi] = [last.t, Math.min(last.t + 1 / 64, 1)];
  for (let k = 0; k < 40; k++) { const m = (lo + hi) / 2; if (inside(cubicAt(last.seg, m))) lo = m; else hi = m; }
  const rest = restOf(last.seg, hi);
  return { p: rest[0], way: [last.line ? ["L", ...rest[3]] : ["C", ...rest[1], ...rest[2], ...rest[3]], ...way.slice(last.i + 1)] };
}

// The line from s (what it points at, its gap added) to t (the label, without its gap). lines: {shape
// (straight, bent or curved), angle (a bent one's, in degrees from the way it leaves the label; or stub: how far
// straight out it goes first, pt), bow, lean, way (set by hand)}; gap: points left between the label and the line;
// place: [side, share], where it leaves the label by hand; near: from the side's nearest place, not its middle;
// was: {side, way} it had, kept while they do. {ok: false} where one end is in the other, else {ok, from (its
// end at the point), to (at the label), n (out of the label there), way: path commands from one to the other,
// side, turn (the way it's curved), handle (its bend, or its curve's middle), fits (its angle is as set)}
export function lead(s, t0, lines = {}, { gap = 0, place = null, near = false, was = {} } = {}) {
  const t = t0.k === "point" ? box([...t0.c, 0, 0]) : t0, c = s.c, bare = t0.k === "point", room = bare ? 0 : gap;
  // (how far outside an oval a place is, by the nearest on it)
  const off = (p) => (t.k !== "oval" ? outBy(t, p) : outBy(t, p) <= 0 ? -1 : len(sub(p, outlineAt(t, ...placeNear(t, p)).p)));
  if (bare ? len(sub(c, t.c)) < 0.01 : off(c) <= room + 0.01) return { ok: false };
  const shape = lines.shape || "straight", front = [0, 1, 2, 3].map((i) => dot(sub(c, t.c), faceOf(t, i)) - deepOf(t, i) / 2 - room);
  const spot = (side, share) => { const { p, n } = outlineAt(t, side, share); return { side, l: add(p, n, room), n }; };
  const set = lines.way === 1 || lines.way === -1 ? lines.way : null, bow = clamp(lines.bow ?? 0.18, 0, BOW);
  const up = (q) => (left(sub(q.l, c))[1] > EPS ? -1 : 1);   // (a new one is curved upwards)
  // How well a curve leaves the label: under 0 it comes back over it
  const eased = (q, turn, h) => {
    const w = curve(c, q.l, { bow: h, lean: lines.lean, pull: lines.pull, way: turn });
    if (bare || w[0] === "L") return 1;
    const out = dot(unit(sub([w[3], w[4]], q.l)), q.n);
    return out < CLEAR ? -1 : samples([["M", ...c], w], 24).every((p, i) => i > 23 || off(p) >= room - 1e-6) ? out : -1;
  };
  // (by hand on a side the point isn't in front of, where a curve can still go round to it)
  const byHand = place && spot(place[0], clamp(place[1], 0, 1));
  const hand = !!byHand && (dot(sub(c, byHand.l), byHand.n) > EPS || (shape === "curved" && !bare && (set === null ? [1, -1] : [set]).some((turn) => eased(byHand, turn, bow) > 0)));
  const middle = (i) => {
    if (!near || t.k === "oval") return spot(i, 0.5);
    const long = longOf(t, i), edge = Math.min(0.5, Math.max(t.r || 0, 2) / (long || 1));
    return spot(i, clamp(dot(sub(c, t.c), faceOf(t, (i + 1) % 4)) / (long || 1) + 0.5, edge, 1 - edge));
  };
  let order = [0, 1, 2, 3].filter((i) => front[i] > EPS).sort((a, b) => front[b] - front[a]);
  if (Number.isInteger(was.side) && front[was.side] > EPS && front[order[0]] - front[was.side] < KEEP) order = [was.side, ...order.filter((i) => i !== was.side)];
  const spots = hand ? [byHand] : order.map(middle);
  if (!spots.length) {   // (close by a corner, in front of no side: straight out of the nearest place)
    const [side, share] = placeNear(t, c), { p, n } = outlineAt(t, side, share), out = len(sub(c, p)) > EPS ? unit(sub(c, p)) : n;
    spots.push({ side, l: add(p, out, room), n: out });
  }

  let got = null;
  if (shape === "bent") {
    const bent = (q) => {
      const a = dot(sub(c, q.l), q.n), across = Math.abs(dot(sub(c, q.l), left(q.n))), angle = lines.angle ?? (Number.isFinite(lines.stub) ? null : 45);
      const d = angle === null ? Math.min(Math.max(lines.stub, 0), a) : angle >= 90 ? a : a - across / Math.tan((angle * Math.PI) / 180);
      return { ...q, d: Math.max(d, 0), fits: angle === null || d > -EPS, flat: across < 0.01 };
    };
    const all = spots.map(bent), best = all.find((q) => q.fits) || all[0], knee = add(best.l, best.n, best.d);
    const straight = best.flat || best.d < 0.01 || len(sub(knee, c)) < 0.01;
    got = { ...best, way: straight ? [["L", ...best.l]] : [["L", ...knee], ["L", ...best.l]], handle: knee };
  } else if (shape === "curved") {
    const tries = spots.flatMap((q) => { const first = set ?? was.way ?? up(q); return (set === null ? [first, -first] : [first]).map((turn) => ({ q, turn, easy: eased(q, turn, bow) })); });
    const good = tries.filter((x) => x.easy > 0), now = good.find((x) => x.q.side === was.side && x.turn === was.way);
    let best = good[0], h = bow;
    if (best && now && best.easy < EASY && front[best.q.side] - front[now.q.side] < 4 * KEEP) best = now;
    if (!best) {   // (as much of a curve as goes)
      best = tries[0];
      for (let k = 0; k < 12 && h > 0.01 && eased(best.q, best.turn, h) < 0; k++) h *= 0.75;
      if (eased(best.q, best.turn, h) < 0) h = 0;
    }
    const w = curve(c, best.q.l, { bow: h, lean: lines.lean, pull: lines.pull, way: best.turn });
    got = { ...best.q, turn: best.turn, way: [w], fits: h === bow, handle: w[0] === "C" ? cubicAt([c, [w[1], w[2]], [w[3], w[4]], [w[5], w[6]]], 0.5) : add(c, sub(best.q.l, c), 0.5) };
  } else got = { ...spots[0], way: [["L", ...spots[0].l]], handle: null, fits: true };

  const cut = cutOut(s, c, got.way);
  if (!cut || len(sub(cut.p, got.l)) < 0.01) return { ok: false };
  return { ok: true, from: cut.p, to: got.l, n: got.n, way: cut.way, side: got.side, turn: got.turn ?? was.way ?? null, handle: got.handle, fits: got.fits, hand, middle: c };
}
// How far straight out of the label a bent line goes with its bend dragged to p
export const stubAt = (g, p) => Math.max(dot(sub(p, g.to), g.n), 0);
// A label's box without the room its text box leaves round the letters: words [left, top, right, bottom], in the
// box's own terms
export function wordsEnd(t, words) {
  if (!words) return t;
  const [x, y, w, h] = frameOf(t), [l, u, r, b] = words, [w1, h1] = [Math.max(w - l - r, 0), Math.max(h - u - b, 0)], d = [(l - r) / 2, (u - b) / 2], ex = faceOf(t, 1), ey = faceOf(t, 2);
  const c = add(add([x + w / 2, y + h / 2], ex, d[0]), ey, d[1]);
  return { k: "box", c, w: w1, h: h1, r: 0, rot: t.rot || 0 };
}
