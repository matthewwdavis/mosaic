// Callouts: lines that flare from something on the page to a frame round panels, and what's between them; or
// that join an area marked on a picture to a frame for more of it (a zoom); or one line from what it points at to
// its label (a leader); or a bracket or brace along what it spans, and what goes on from its tip.
//
// A callout is an ordinary group with a `callout` key. The key holds where it goes, the group's objects
// how it looks; mosaic redraws the objects from the key after every change (followCallouts, from
// canvas.followLinks), so a version of mosaic without callouts opens, draws and exports it as the group
// it is. The key:
//
//   kind    "flare": lines flaring to a frame; "zoombox" and "zoomcircle": from an area marked by a box or a
//           circle (round corners and ellipses too), whose lines go on where the two overlap; "leader": one line
//           from what it points at to a label; "bracket": calloutbracket.js
//   from    where it starts. on: ids of the objects (none: a place on the page); at: where on them, {k:
//           point, p: [u, v]} or {k: box or oval, b: [u0, v0, u1, v1]}, in fractions of the object (of a
//           picture's whole source, so cropping it changes nothing), or null for the whole object; seen:
//           the end on the page when last drawn (a calloutgeom end), used when nothing's there to start
//           from; gap: points left between it and the lines; mark (none, dot, ring, outline, bracket, ticks),
//           legs: how long a bracket's or ticks' ends are; own: an outline has a line of its own.
//           An area has corner too, its corners' rounding (0 to 1, as a shape's), and ellipse: an oval whose
//           sides needn't be equal; shape "oval" is a circle round the whole of the objects
//   to      where it goes. on: ids of the panels; frame [x, y, w, h], rot, r (its corners' radius, pt),
//           shape (box or oval); margin [left, top, right, bottom]: how far outside the panels the frame
//           is; hand: moved by hand, so it no longer follows them; show: whether the frame is drawn;
//           open: opened between the lines; fill: whether it has a fill; like: empty, it has the shape of
//           what it starts from; copy: it shows the area marked, enlarged; hide: parts of its outline left out
//           (calloutcut.js), beside the one between the lines. An outline round the source has open and hide too
//   lines   shape, run, bend, opening, shift, leave, land: calloutgeom.between
//   area    show; angle: the fade's angle as last set, and turn: how far the user turned it from the way
//           the lines go
//   side    the frame's side the lines come to (so it only changes when another is clearly nearer)
//   kept    the looks of objects not drawn now, by what they are
//
// Its frame can have title tabs (tabs.js), objects of the callout with a `tab` key of their own.
//
// A leader's `from` is what it points at (its line's first point, whose end mark is the line's own arrow_start; mark:
// none, or an outline round an area or an object), and the rest of its key is (calloutlead.lead):
//   to      where its label is. label: a text box of its own, one of its objects; else on: the object it goes to
//           (a text box, a picture...); neither: a place on the page. frame, rot: where that is, or was; words:
//           how far in from the frame its letters are, for one with no line or fill, whose line goes to the
//           letters; gap: points left before it (unset: a little for letters, none for anything else); place:
//           [side, share], where the line leaves it, set by hand; near: from the side's nearest place, not its middle;
//           spot: the place on the object the line ends at, instead (as from's at)
//   lines   shape; angle, or stub (a bent one's: how far straight out of the label it goes first, pt); bow, lean, pull,
//           way (a curved one's; way only when the user chose the side, pull for one drawn by hand along an ellipse)
//   framed  the frame it had as another kind, for going back to that
//   side, way  the label's side it leaves and the way it curves now, kept while they do
// Moved, a leader takes its own label along and still points where it did.
//
// Its objects say what they are in `part`: area (the fill between the lines), copy (the picture's area,
// enlarged: a copy of the picture, its crop kept in step), line1 and line2, frame, open
// (the lines and the opened frame, one path), mark, fill (the frame's fill, an object of its own: a frame
// with a fill would swallow the lines when they fuse) and join, a group of the ones that join up, whose
// Fuse outlines draws them as one, and label (a leader's own; its line is line1, joined only to a mark). When the callout is over a panel its frame goes round, the fill can't be
// in it (it would hide the panel): it's then an object beside it, under the lowest of those panels, locked
// so clicks go through it, with callout_of: the callout's id.
import { apply, clone, frameMatrix, invert, itemCorners, mul, rotate, scale, smoothSegments, translate, uid } from "./util.js";
import * as geo from "./calloutgeom.js";
import { lead, wordsEnd } from "./calloutlead.js";
import { stretchOf } from "./calloutbrace.js";
import * as cut from "./calloutcut.js";
import { bracesOf, bracketLook, bracketState, drawBracket, newBracket, settleBracket, wearBracket } from "./calloutbracket.js";
import { layTabs, onOne, plainTab, stowTabs, tabsOf } from "./tabs.js";
import * as tg from "./tabgeom.js";

export const KINDS = [["flare", "Flaring lines to a frame"], ["zoombox", "Zoom box and lines"], ["zoomcircle", "Zoom circle and lines"], ["leader", "Leader line to a label"], ["bracket", "Bracket or brace"]];
export const isZoom = (kind) => kind === "zoombox" || kind === "zoomcircle";
export const isLeader = (g) => (g?.callout?.kind ?? g) === "leader";
export const isBracket = (g) => (g?.callout?.kind ?? g) === "bracket";
export const LINE = { color: "#000000", width: 0.75, dash: "solid", cap: "round", join: "round", opacity: 1 };
export const FADE = { color: "#d1d1d1", opacity: 1, gradient: { type: "linear", angle: 0, scaled: false,
  stops: [{ pos: 0, color: "#d1d1d1", opacity: 0.85 }, { pos: 1, color: "#ffffff", opacity: 0 }] } };
export const MARGIN = 4, RADIUS = 3;          // a new frame's: how far outside its panels, and its corners (pt)
export const LEGS = 3;                         // how long a bracket's ends and ticks are (pt)
const DOT = 1.6, RING = 2.4;                    // the marks' radius on a point (pt)
export const WORDS_GAP = 1.5;                  // left between a leader's line and its label's letters, unless it's set (pt)
export const NAMES = { brace1: "Bracket", brace2: "Bracket", label: "Label", mark2: "Mark", area: "Between the lines", line1: "Line", line2: "Line", frame: "Frame", open: "Lines and frame", mark: "Mark", copy: "Enlarged copy", fill: "Frame fill", join: "Lines and frame" };

export const round = (v) => Math.round(v * 1e4) / 1e4 || 0;
const near = (a, b, tol = 2e-3) => Math.abs(a - b) <= tol;
const same = (a, b, tol) => !!a && !!b && a.length === b.length && a.every((v, i) => near(v, b[i], tol));
export const isCallout = (it) => it?.type === "group" && !!it.callout;
// Every object with the list it's in: [object, list], groups' objects too
export function* listed(items) {
  for (const it of items) {
    yield [it, items];
    if (it.type === "group") yield* listed(it.items);
  }
}
export const calloutsIn = (items) => [...listed(items)].filter(([it]) => isCallout(it)).map(([it]) => it);

// Its objects -----------------------------------------------------------------------------------------

// A callout's object by what it is; `items`: the page's, to find a fill kept beside it
export function partOf(g, part, items = null) {
  const inside = [...listed(g.items)].find(([it]) => it.part === part && !it.callout_of)?.[0];
  return inside || (items && [...listed(items)].find(([it]) => it.callout_of === g.id && it.part === part)?.[0]) || null;
}
export const joinOf = (g) => (g.items || []).find((it) => it.part === "join") || null;
// What an object of it looks like, without where it is
const LOOKS = ["stroke", "outline", "fill", "arrow_start", "arrow_end", "shadow", "object_style"];
// A new object's look: the one kept for it, or that of the lines (a line is never without one)
export const dress = (had, look, name) => clone(!had ? look : /^line/.test(name) && !had.stroke ? { ...look, ...had } : had);
export const looks = (it) => Object.fromEntries(LOOKS.filter((k) => it[k] !== undefined && it[k] !== null).map((k) => [k, clone(it[k])]));
// A line's look on a closed shape and the other way about: a shape's outline runs on both sides of its line
export const onShape = (look) => (look?.outline && !look.outline.type ? { ...look, outline: { ...look.outline, type: "both_filled" } } : look);
export const onLine = (look) => { if (!look?.outline?.type) return look; const { type, ...outline } = look.outline; return { ...look, outline }; };
export const lineLook = (look) => ({ ...(look?.stroke ? { stroke: clone(look.stroke) } : {}), ...(look?.outline ? { outline: clone(look.outline) } : {}) });

const alike = (a, b) => { const order = (o) => (o && typeof o === "object" ? Object.keys(o).sort().map((k) => [k, order(o[k])]) : o); return JSON.stringify(order(a)) === JSON.stringify(order(b)); };

// The ends --------------------------------------------------------------------------------------------

const level = (rot) => near(((rot || 0) % 90 + 90) % 90, 0, 1e-6) || near(((rot || 0) % 90 + 90) % 90, 90, 1e-6);
// The box round objects, their lines' own points without their widths, along axes turned by rot: a geometry end
function boxRound(items, rot = 0) {
  const back = rotate(-rot);
  let b = null;
  const add = (it) => {
    if (it.hidden) return;
    if (it.type === "group") { it.items.forEach(add); return; }
    for (const q of itemCorners(it)) { const [x, y] = apply(back, ...q); b = b ? [Math.min(b[0], x), Math.min(b[1], y), Math.max(b[2], x), Math.max(b[3], y)] : [x, y, x, y]; }
  };
  items.forEach(add);
  if (!b) return null;
  const e = geo.box([b[0], b[1], b[2] - b[0], b[3] - b[1]], 0, rot);
  e.c = apply(rotate(rot), ...e.c);
  return e;
}
// An object's rounded corners' radius in points, as the engine draws them
export function radiusOf(it) {
  const [, , w, h] = it.frame, m = Math.min(w, h);
  if (it.type === "picture") return it.mask?.geom === "rect" ? ((it.mask.rounding || 0) * m) / 2 : 0;
  if (it.geom === "roundRect") return Math.min(it.adj?.adj ?? 0.16667, 0.5) * m;
  return it.geom === "rect" || !it.geom ? ((it.rounding || 0) * m) / 2 : 0;
}
// The outline callout lines start from on a whole object (null: nothing of it shows)
export function endOf(it) {
  if (it.type === "group") return boxRound([it], (!it.grid && it.rot) || 0);
  if (it.type === "line") return boxRound([it]);
  const rot = it.type === "bracket" || it.geom === "region" ? 0 : it.rot || 0, oval = it.geom === "ellipse" || it.mask?.geom === "ellipse";
  return oval ? geo.oval(it.frame, rot) : geo.box(it.frame, radiusOf(it), rot);
}
// Several objects as one end: along their own sides where they're all turned the same, else level
function endRound(items) {
  if (items.length === 1) return endOf(items[0]);
  const rots = items.map((it) => (it.type === "line" ? null : (!it.grid && it.rot) || 0)).filter((r) => r !== null);
  const one = rots.length && rots.every((r) => near(r, rots[0], 1e-6)) && !level(rots[0]) ? rots[0] : 0;
  return boxRound(items, one);
}
// Several objects as one, for places on them
export const together = (on) => (on.length === 1 ? on[0] : { type: "group", items: on, rot: endRound(on)?.rot || 0 });
// From fractions of an object to the page (a picture's: of its whole source, cropped or not)
export function ownMatrix(it) {
  if (it.type === "group" || it.type === "line") {
    const e = endOf(it), [x, y, w, h] = geo.frameOf(e);
    return mul(frameMatrix([x, y, w, h], e.rot || 0), scale(w || 1, h || 1));
  }
  const [, , w, h] = it.frame, [l, t, r, b] = it.type === "picture" ? it.crop || [0, 0, 0, 0] : [0, 0, 0, 0];
  const [fw, fh] = [w / Math.max(1 - l - r, 1e-6), h / Math.max(1 - t - b, 1e-6)];
  return mul(mul(frameMatrix(it.frame, it.geom === "region" ? 0 : it.rot || 0, it.flip_h, it.flip_v), translate(-l * fw, -t * fh)), scale(fw || 1, fh || 1));
}
// A place on an object for the page point p, and the page's for a place
export const placeOnItem = (it, p) => ({ k: "point", p: apply(invert(ownMatrix(it)), ...p).map((v) => Math.round(v * 1e6) / 1e6) });
function areaOnPage(m, { k, b, corner }) {
  const [p, q, r] = [apply(m, b[0], b[1]), apply(m, b[2], b[1]), apply(m, b[2], b[3])];
  const mid = [(p[0] + r[0]) / 2, (p[1] + r[1]) / 2], w = Math.hypot(q[0] - p[0], q[1] - p[1]), h = Math.hypot(r[0] - q[0], r[1] - q[1]);
  let rot = (Math.atan2(...(w > 1e-9 ? [q[1] - p[1], q[0] - p[0]] : [m[1], m[0]])) * 180) / Math.PI;
  if (rot > 90) rot -= 180; else if (rot <= -90) rot += 180;   // (mirrored, it's the same box)
  return (k === "oval" ? geo.oval : (f, t) => geo.box(f, ((corner || 0) * Math.min(w, h)) / 2, t))([mid[0] - w / 2, mid[1] - h / 2, w, h], near(rot, Math.round(rot), 1e-7) ? Math.round(rot) : rot);
}
// An area of an object for an end on the page, like the area `at` was
export function areaAt(it, end, at) {
  const m = ownMatrix(it), [u, v] = apply(invert(m), ...end.c), [a, b] = [end.w / 2 / (Math.hypot(m[0], m[1]) || 1), end.h / 2 / (Math.hypot(m[2], m[3]) || 1)];
  return { ...at, b: [u - a, v - b, u + a, v + b].map((x) => Math.round(x * 1e8) / 1e8) };
}
// A circle round a box
const roundOf = (e) => { const r = Math.hypot(e.w, e.h) / 2; return e.k === "box" ? geo.oval([e.c[0] - r, e.c[1] - r, 2 * r, 2 * r]) : e; };
// The source's end now, without its mark's room; missing: the objects it was on have gone
export function sourceEnd(from, find) {
  const on = (from.on || []).map(find).filter(Boolean);
  if (!on.length) return { end: from.seen || geo.point(0, 0), missing: (from.on || []).length > 0 };
  if (from.at?.k === "stretch") {   // (on something mirrored it goes the other way about, so its sides are where they were on that)
    const m = ownMatrix(together(on)), ends = [from.at.p, from.at.q].map((p) => apply(m, ...p)), turned = m[0] * m[3] - m[1] * m[2] < 0;
    return { end: stretchOf(...(turned ? ends.reverse() : ends)), turned };
  }
  if (!from.at || on.length > 1) { const e = endRound(on); return { end: (e && from.shape === "oval" ? roundOf(e) : e) || from.seen || geo.point(0, 0) }; }
  const m = ownMatrix(on[0]);
  return { end: from.at.k === "point" ? geo.point(...apply(m, ...from.at.p)) : areaOnPage(m, from.at) };
}
const marked = (from, end) => geo.grown(end, Math.max((end.k === "point" ? { dot: DOT, ring: RING }[from.mark] || 0 : 0), from.gap || 0));

// Where a frame following its panels goes: {frame, rot}
export function fitFrame(items, margin) {
  const e = endRound(items);
  if (!e) return null;
  const [l, t, r, b] = margin, [x, y, w, h] = geo.frameOf(e), rot = level(e.rot) ? 0 : e.rot;
  const box = rot || !e.rot ? [x, y, w, h] : geo.frameOf(boxRound(items, 0));   // (a quarter turn: level, its margins the page's)
  const c = apply(rotate(rot), (r - l) / 2, (b - t) / 2), [w1, h1] = [box[2] + l + r, box[3] + t + b];
  return { frame: [box[0] + box[2] / 2 + c[0] - w1 / 2, box[1] + box[3] / 2 + c[1] - h1 / 2, w1, h1].map(round), rot: round(rot) };
}
// A callout's frame, where it is, as one that follows what's in it: its margins as they are. `items`: the
// objects to look for its panels in. A turned frame round them stays as it was put (fitFrame's are level,
// or turned as the panels are)
export function fitMargins(g, items) {
  const { to } = g.callout, on = to.on.map((id) => items.find((it) => it.id === id)).filter(Boolean);
  delete to.hand;
  if (!on.length) return;
  const fit = fitFrame(on, [0, 0, 0, 0]);
  if (!fit || !near(fit.rot, to.rot || 0, 0.01)) { to.hand = true; return; }
  const c = [to.frame[0] + to.frame[2] / 2, to.frame[1] + to.frame[3] / 2], [x, y, w, h] = fit.frame, d = apply(rotate(-fit.rot), x + w / 2 - c[0], y + h / 2 - c[1]);
  const [l, t] = [d[0] - w / 2 + to.frame[2] / 2, d[1] - h / 2 + to.frame[3] / 2];
  to.margin = [l, t, to.frame[2] - w - l, to.frame[3] - h - t].map(round);
}
export const targetEnd = (to) => (to.shape === "oval" ? geo.oval(to.frame, to.rot || 0) : geo.box(to.frame, to.r || 0, to.rot || 0));

// A bracket mirrored: its sides, and how far along them its tip, its span and its label are. (A stretch of an
// object keeps its place on that, mirrored with it: sourceEnd)
function mirrorBracket(c, upright) {
  const b = c.bracket, side = (i) => (upright ? [2, 1, 0, 3] : [0, 3, 2, 1])[i], t = b.to;
  if (!(c.from.on.length && c.from.at?.k === "stretch")) {
    const turned = (b.side ?? c.sides?.from ?? 1) % 2 ? !!upright : !upright;
    if (Number.isInteger(b.side)) b.side = side(b.side);
    if (Number.isInteger(c.sides?.from)) c.sides.from = side(c.sides.from);
    if (turned && b.tip !== undefined) b.tip = 1 - b.tip;
    if (turned && c.label?.off) c.label.off = [-c.label.off[0], c.label.off[1]];
  }
  if (t) {
    const other = (t.side ?? c.sides?.to ?? 3) % 2 ? !!upright : !upright;
    if (Number.isInteger(t.side)) t.side = side(t.side);
    if (other && t.tip !== undefined) t.tip = 1 - t.tip;
    if (other && t.span) t.span = [1 - t.span[1], 1 - t.span[0]];
  }
  if (Number.isInteger(c.sides?.to)) c.sides.to = side(c.sides.to);
}

// Carried along ---------------------------------------------------------------------------------------

// What moves, turns, mirrors or stretches a callout's group does the same to where it goes: `fn` does it
// to an object. The frame moved so is the user's (moved: followCallouts sees whether it still goes round
// its panels, as it does when they were moved with it)
export function carryCallout(g, fn, { mirror = false, stretch = null, shift = false } = {}) {
  const c = g.callout, to = c.to, f = { type: "shape", geom: "rect", frame: [...to.frame], rot: to.rot || 0 };
  fn(f);
  c.moved ||= { margin: [...to.margin] };
  if (shift) c.moved.shift = true;
  if (c.label?.frame) { const l = { type: "shape", geom: "rect", frame: [...c.label.frame], rot: 0 }; fn(l); c.label.frame = l.frame.map(round); }
  to.frame = f.frame.map(round);
  to.rot = round(f.rot || 0);
  const seen = c.from.seen;
  if (seen) {
    const s = { type: "shape", geom: "rect", frame: geo.frameOf(seen), rot: seen.rot || 0 };
    fn(s);
    const [x, y, w, h] = s.frame, mid = [x + w / 2, y + h / 2];
    c.from.seen = seen.k === "point" ? geo.point(...mid) : { ...seen, c: mid, w, h, rot: s.rot || 0, ...(seen.r ? { r: Math.min(seen.r, w / 2, h / 2) } : {}) };
  }
  if (stretch) {   // (its panels stretched with it: as far outside them as before, in proportion)
    const [sx, sy] = stretch;
    to.margin = to.margin.map((v, i) => round(v * (i % 2 ? sy : sx)));
  }
  if (mirror !== false) {
    const [l, t, r, b] = to.margin;
    to.margin = mirror ? [l, b, r, t] : [r, t, l, b];
    const swap = (list) => list && [1, 0].map((k) => (Number.isFinite(list[k]) ? 1 - list[k] : null));
    c.lines = { ...c.lines, ...(c.lines.leave ? { leave: swap(c.lines.leave) } : {}), ...(c.lines.land ? { land: swap(c.lines.land) } : {}),
      ...(c.lines.shift ? { shift: -c.lines.shift } : {}) };
    if (c.area.turn) c.area.turn = -c.area.turn;
    if (to.hide) to.hide = cut.mirrorCut(to.hide, !!mirror);
    if (c.from.hide && !c.from.on.length) c.from.hide = cut.mirrorCut(c.from.hide, !!mirror);   // (on something, its sides are that's)
    if (c.bracket) mirrorBracket(c, mirror);
    if (c.way) c.way = -c.way;
    if (c.lines.way) c.lines.way = -c.lines.way;
    if (to.place) { const [side, share] = to.place; to.place = [mirror ? [2, 1, 0, 3][side] : [0, 3, 2, 1][side], 1 - share]; }
    if (Number.isInteger(c.side) && !mirror) c.side = [0, 3, 2, 1][c.side]; else if (Number.isInteger(c.side)) c.side = [2, 1, 0, 3][c.side];
  }
}

// Drawing it ------------------------------------------------------------------------------------------

// Page path commands as a freeform's frame and path
export function asPath(cmds, { fill = false, stroke = true } = {}) {   // (each M starts another subpath)
  const xs = [], ys = [];
  for (const [, ...v] of cmds) for (let i = 0; i < v.length; i += 2) { xs.push(v[i]); ys.push(v[i + 1]); }
  const x = round(Math.min(...xs)), y = round(Math.min(...ys)), w = Math.max(round(Math.max(...xs) - x), 1e-3), h = Math.max(round(Math.max(...ys) - y), 1e-3);
  const own = cmds.map(([op, ...v]) => [op, ...v.map((q, i) => round(q - (i % 2 ? y : x)))]), starts = own.flatMap(([op], i) => (op === "M" ? [i] : []));
  return { frame: [x, y, w, h], path: { subpaths: starts.map((at, k) => ({ w, h, cmds: own.slice(at, starts[k + 1]), fill, stroke })) } };
}
// A line's points, and the way as path commands for what runs along it. A curved one is a smooth line
// through a few points of its curve, so it's a line like any other (dashes, arrowheads, PowerPoint)
export function linePoints(l) {
  if (!l.way.some((c) => c[0] === "C")) return { points: [l.from.p, ...l.way.map((c) => c.slice(-2))], way: l.way };
  const pts = [l.from.p];
  for (const c of l.way) {
    const p = pts[pts.length - 1];
    if (c[0] === "L") pts.push([(p[0] + c[1]) / 2, (p[1] + c[2]) / 2], c.slice(-2));
    else for (const q of geo.samples([["M", ...p], c], 10).slice(1)) pts.push(q);
  }
  const points = pts.map((p) => p.map(round)).filter((p, i, a) => !i || Math.hypot(p[0] - a[i - 1][0], p[1] - a[i - 1][1]) > 1e-3);
  return { points, curve: "smooth", way: smoothSegments(points).map(([, b, c, d]) => ["C", ...b, ...c, ...d]) };
}
const angleOf = (m) => { const a = (Math.atan2(m[1], m[0]) * 180) / Math.PI; return round(((near(a, Math.round(a), 1e-6) ? Math.round(a) : a) + 360) % 360); };
// The fade runs the way the lines go, turned from that by as much as the user turned it (area: the key's)
function fadeAlong(area, it, m) {
  const g = it.fill?.gradient;
  if (!g || g.type === "radial") return;
  if (Number.isFinite(area.angle) && !near(g.angle || 0, area.angle)) area.turn = round((((area.turn || 0) + (g.angle || 0) - area.angle) % 360 + 360) % 360);
  if (!area.turn) delete area.turn;
  area.angle = round((angleOf(m) + (area.turn || 0)) % 360);
  g.angle = area.angle;
  g.scaled = false;
}
// The frame as a shape: its place, turn and corners
function frameShape(to) {
  const m = Math.max(Math.min(to.frame[2], to.frame[3]), 1e-6), at = { frame: [...to.frame], rot: to.rot || 0, flip_h: false, flip_v: false };
  if (to.shape === "oval") return { ...at, geom: "ellipse" };
  return to.r > 0 ? { ...at, geom: "roundRect", adj: { adj: Math.round(Math.min(to.r / m, 0.5) * 1e6) / 1e6 } } : { ...at, geom: "rect" };
}
// A frame that shows the area marked has its proportions, its top left and width as they are
function inProportion(to, k) {
  const [x, y, w, h] = to.frame, nh = w * k;
  if (!(nh > 0) || near(h, nh, 1e-3)) return;
  const d = apply(rotate(to.rot || 0), 0, (nh - h) / 2), c = [x + w / 2 + d[0], y + h / 2 + d[1]];
  to.frame = [c[0] - w / 2, c[1] - nh / 2, w, nh].map(round);
}
// The area enlarged: the picture again, cropped to the area and to the frame's shape, turned as it is to its mark
const COPY_SKIPS = ["id", "name", "border", "outline", "shadow", "attach", "locked", "hidden", "inset", "before_reload", "measured", "link"];
function enlarged(pic, was, from, to, end) {
  const [u0, v0, u1, v1] = from.at.b, hold = (v) => Math.min(Math.max(v, 0), 1), m = Math.min(to.frame[2], to.frame[3]);
  const it = was || { ...Object.fromEntries(Object.entries(clone(pic)).filter(([k]) => !COPY_SKIPS.includes(k))), part: "copy", name: NAMES.copy };
  Object.assign(it, { asset: pic.asset, page_index: pic.page_index || 0, crop: [hold(u0), hold(v0), hold(1 - u1), hold(1 - v1)], frame: [...to.frame],
    rot: round((((to.rot || 0) + (pic.rot || 0) - (end.rot || 0)) % 360 + 360) % 360), flip_h: !!pic.flip_h, flip_v: !!pic.flip_v });
  if (to.shape === "oval") it.mask = { geom: "ellipse" };
  else if (to.r > 0) it.mask = { geom: "rect", rounding: Math.min((2 * to.r) / (m || 1), 1) };
  else delete it.mask;
  return it;
}
// The picture whose area a callout could show enlarged, if it starts from one
export function copyable(from, find) {
  const it = from.at && from.at.k !== "point" && from.on.length === 1 ? find(from.on[0]) : null;
  return it?.type === "picture" ? it : null;
}
// Whether its frame may show it: not one that goes round panels
export const mayCopy = ({ to }) => !to.on.length || !!to.hand;
// An outline as a shape with the parts of it that aren't left out: all of it (as `shape` is), some as a path, or null.
// look: its line's, for how it meets the lines it's joined to
function cutShape(shape, e, lines, end, { open, hide }, look = null) {
  const left = open || hide?.length ? cut.drawn(e, lines, end, { open, hide }) : null;
  if (!left) return shape;
  return left.length ? cut.asPieces(shape, left.map((p) => cut.pieceWay(e, p, lines, end, nibOf(look)))) : null;
}
const nibOf = (look) => { const st = look?.stroke; return st && (st.dash || "solid") === "solid" && !((st.cap || "flat") === "round" && (st.join || "round") === "round") ? 2 * (st.width || 1) : 0; };
// A frame's outline, or an opened one's with its lines, with the title tabs that join it (ways: tabs.layTabs), as one path
// of lines: what it's fused with joins it as lines do, so the lines between the tabs and the frame's inside stay.
// drawn: the lines, for an opened frame
function withTabs(to, e, ways, { drawn = null, lines = [], look = null, radius = 0 }) {
  const used = new Set(), go = (x, a, b, clockwise) => (clockwise ? tg.walkRound(x, a, b, ways, used) : geo.walk(x, a, b, clockwise));
  const left = drawn || to.hide?.length ? cut.drawn(e, lines, "to", { open: !!drawn, hide: to.hide || [] }) : null;
  const rim = drawn ? (to.hide?.length ? cut.openWays(drawn, e, left || [], go) : geo.openPath(drawn, e, go)) : left?.flatMap((p) => cut.pieceWay(e, p, lines, "to", nibOf(look), go));
  const all = rim ? [...rim, ...tg.between(e, ways, used, left || undefined).flat()] : tg.outline(e, ways).flat(), starts = all.flatMap(([op], i) => (op === "M" ? [i] : []));
  return starts.flatMap((at, k) => tg.unclosed(all.slice(at, starts[k + 1]), radius ? 0 : 0.02));
}
// The source's outline as its own sides are on the page (calloutcut.sidesOn), and what's left out of that by the page's
export function markCut(from, find, end) {
  const on = (from.on || []).map(find).filter(Boolean), sides = cut.sidesOn(on.length ? ownMatrix(together(on)) : null, end);
  return { sides, open: !!from.open, hide: from.hide ? cut.toPage(from.hide, sides) : [] };
}
// What can be chosen of a callout's two outlines, for the ones it has: {from, to}, each {e, lines, open, hide (by the
// page's sides), choices, sides}
export function outlinesOf(g, find) {
  const c = g.callout, out = {};
  if (isLeader(g) || (isBracket(g) && c.bracket.go !== "flare")) return out;
  const st = calloutState(g, find), lines = st.ok ? st.b.lines : [], one = (e, end, open, hide, sides = null) => ({ e, lines, open, hide, sides, choices: cut.choices(e, lines, end, { open, hide }) });
  if (!isBracket(g) && c.from.mark === "outline" && st.end.k !== "point") { const m = markCut(c.from, find, st.end); out.from = one(geo.grown(st.end, c.from.gap || 0), "from", m.open, m.hide, m.sides); }
  if (c.to.show !== false) out.to = one(targetEnd(c.to), "to", !!c.to.open, c.to.hide || []);
  if (isBracket(g) && c.to.show !== false && bracesOf(g, find).at.to) Object.assign(out.to, { lines: [], choices: cut.choices(out.to.e, [], "to", out.to) });
  return out;
}
// The mark on the source, by itself: [[part, type, place, look, whether it's on top of the lines]]
export function markOf(from, end, b, line, left = {}, look = line) {
  const e = geo.grown(end, from.gap || 0), point = end.k === "point", flat = { rot: 0, flip_h: false, flip_v: false };
  const circle = (r) => ({ geom: "ellipse", ...flat, frame: [end.c[0] - r, end.c[1] - r, 2 * r, 2 * r].map(round) });
  if (point) {
    if (from.mark === "dot") return [["mark", "shape", circle(DOT), { fill: { color: line.stroke.color, opacity: 1 } }, true]];
    return from.mark === "ring" ? [["mark", "shape", circle(RING), onShape(line)]] : [];
  }
  if (from.mark === "outline") {
    const whole = frameShape({ frame: geo.frameOf(e).map(round), rot: round(e.rot || 0), r: e.r || 0, shape: e.k === "oval" ? "oval" : "box" }), shape = cutShape(whole, e, b.ok && !b.shape ? b.lines || [] : [], "from", left, look);
    return shape ? [["mark", "shape", shape, onShape(line)]] : [];
  }
  if ((from.mark !== "bracket" && from.mark !== "ticks") || !b.ok) return [];
  // A bracket along the side that faces the frame, its ends turned back over the source; or just the ends
  const sides = [0, 1].map((k) => geo.placeAt(e, b.sides.s, k, b.m, false).p), n = geo.sideOut(e, b.sides.s, b.m), legs = from.legs || LEGS;
  const [p, q] = sides, back = (v) => [v[0] - n[0] * legs, v[1] - n[1] * legs];
  const pts = (list) => ({ points: list.map((v) => v.map(round)) });
  return from.mark === "bracket" ? [["mark", "line", pts([back(p), p, q, back(q)]), onLine(line)]]
    : [["mark", "line", pts([back(p), p]), onLine(line)], ["mark2", "line", pts([back(q), q]), onLine(line)]];
}

// Leaders ---------------------------------------------------------------------------------------------

export const hasWords = (it) => !!it?.text?.paragraphs?.some((p) => p.runs?.some((r) => r.t?.trim()));
// A label can be a text box, a shape with words in it, or a group of nothing but shapes, some with words (a box and its
// words). The object in it with the words, and the one that's its box
const BRACES = ["leftBracket", "rightBracket", "leftBrace", "rightBrace"];
const shapes = (it) => (it.type === "group" ? !it.callout && !it.clip && !it.grid && it.items.length > 0 && it.items.every(shapes) : it.type === "shape" && it.geom !== "region" && it.geom !== "arc" && !BRACES.includes(it.geom));
export const isBoxed = (it) => it?.type === "group" && shapes(it) && !!wordsOf(it) && [...listed(it.items)].length <= 8;   // (more is a drawing)
export const isLabel = (it) => (it?.type === "group" ? isBoxed(it) : it?.type === "shape" && it.geom !== "region" && hasWords(it));
export const wordsOf = (it) => (it.type !== "group" ? (hasWords(it) ? it : null) : [...listed(it.items)].map(([x]) => x).find(hasWords) || null);
const seenBox = (it) => it.type === "shape" && (!!it.stroke || (!!it.fill && (it.fill.opacity ?? 1) > 0));
const boxOf = (it) => (it.type !== "group" ? it : [...listed(it.items)].map(([x]) => x).find((x) => seenBox(x) && !hasWords(x)) || [...listed(it.items)].map(([x]) => x).find(seenBox) || wordsOf(it));
// An object's box, a group's too; and it moved
export const boxFrame = (it) => (it.frame && it.type !== "group" ? [...it.frame] : geo.frameOf(endOf(it)));
export function shiftBy(it, dx, dy) {
  if (it.type === "group") { it.items.forEach((k) => shiftBy(k, dx, dy)); if (it.pivot) it.pivot = [it.pivot[0] + dx, it.pivot[1] + dy]; } else if (it.points) it.points = it.points.map((p) => [round(p[0] + dx), round(p[1] + dy)]);
  else it.frame = [round(it.frame[0] + dx), round(it.frame[1] + dy), it.frame[2], it.frame[3]];
}
// Whether an object's letters are all there is to see of it, so a line goes to them, not to its box
export const onlyWords = (it) => it.type === "shape" && (it.textbox || hasWords(it)) && !(it.fill && (it.fill.opacity ?? 1) > 0) && !(it.stroke && (it.stroke.opacity ?? 1) > 0) && !it.outline;
// How far in a box's letters are, until the engine has said: the room its text leaves round them
export const roomIn = (it) => (it.text?.insets || [7.2, 3.6, 7.2, 3.6]).map((v, i) => Math.min(v, it.frame[2 + (i % 2)] / 2 - 0.5));
// A leader's label, if it's an object: its own, or the one it goes to
export const labelOf = (g, find) => partOf(g, "label") || (g.callout.to.on || []).map(find).find(Boolean) || null;
// Where a leader's line goes to: {end (a geometry end), gap}
export function labelEnd(to, it) {
  if (it && to.spot) return { end: geo.point(...apply(ownMatrix(it), ...to.spot.p)), gap: 0 };
  if (!it) {
    const [x, y, w, h] = to.frame, e = w > 0.01 && h > 0.01 ? wordsEnd(geo.box(to.frame, 0, to.rot || 0), to.words) : geo.point(x + w / 2, y + h / 2);
    return { end: e, gap: e.k === "point" ? 0 : to.gap ?? (to.words ? WORDS_GAP : 0) };
  }
  const words = onlyWords(it);
  return { end: words ? wordsEnd(geo.box(it.frame, 0, it.rot || 0), to.words || roomIn(it)) : endOf(it), gap: to.gap ?? (words ? WORDS_GAP : 0) };
}
function leaderState(g, find) {
  const c = g.callout, { from, to, lines } = c, src = sourceEnd(from, find), label = labelOf(g, find), { end: t, gap } = labelEnd(to, label), s = geo.grown(src.end, from.gap || 0);
  const b = lead(s, t, lines, { gap, place: to.place || null, near: !!to.near, was: { side: c.side, way: c.way } });
  return { ok: b.ok, missing: !!src.missing, lost: !label && to.on.length > 0, s, t, b, end: src.end, label, gap };
}
// Its own label grown or shrunk to its words keeps the place its line leaves it where that was
function holdLabel(it, { frame, rot }, side, place) {
  if (it.type === "group") return;
  const [x, y, w, h] = it.frame, share = place ? place[1] : 0.5, k = [[share, 0], [1, share], [1 - share, 1], [0, 1 - share]][side ?? 3];
  if (!(it.text?.wrap === false && it.text.autofit === "shape") || !near(x, frame[0], 1e-6) || !near(y, frame[1], 1e-6) || (near(w, frame[2]) && near(h, frame[3]))) return;
  const at = (f) => apply(frameMatrix(f, rot || 0), k[0] * f[2], k[1] * f[3]), [p, q] = [at(frame), at(it.frame)];
  it.frame = [x + p[0] - q[0], y + p[1] - q[1], w, h].map(round);
}
// words: where an object's letters are in its box, by its id, as the engine last measured them (or undefined)
function drawLeader(g, find, words) {
  const c = g.callout, { from, to } = c, parts = new Map();
  for (const [it] of listed(g.items)) if (it.part) parts.set(it.part, it);
  const kept = (c.kept ||= {}), own = parts.get("label");
  if (to.label && !own) {   // (its label deleted: it goes to where the line ended)
    const last = parts.get("line1")?.points.at(-1) || [to.frame[0] + to.frame[2] / 2, to.frame[1] + to.frame[3] / 2];
    Object.assign(to, { frame: [...last, 0, 0], rot: 0 });
    for (const k of ["label", "words", "place"]) delete to[k];
  }
  if (own && to.label && !c.moved) holdLabel(own, to, c.side, to.place);
  for (const k of ["set", "moved"]) delete c[k];
  const label = labelOf(g, find);
  if (label) {
    const measured = onlyWords(label) ? words?.(label.id) : null, end = endOf(label);
    if (measured) to.words = measured.map(round); else if (!onlyWords(label)) delete to.words;
    to.frame = (to.spot ? [...labelEnd(to, label).end.c, 0, 0] : label.type !== "group" && label.frame ? [...label.frame] : geo.frameOf(end)).map(round);
    to.rot = to.spot ? 0 : round(end.rot || 0);
  }
  if (!from.on.length && from.seen) from.seen.c = from.seen.c.map(round);   // (drawn from where it's kept, so drawing it again changes nothing)
  const { ok, b, end } = leaderState(g, find);
  from.seen = { ...end, c: end.c.map(round), ...(end.k === "point" ? {} : { w: round(end.w), h: round(end.h), rot: round(end.rot || 0) }) };
  if (ok) { c.side = b.side; if (b.turn) c.way = b.turn; }
  if (own && to.rot) g.rot = to.rot; else delete g.rot;

  const line = { stroke: clone(LINE), ...looks(parts.get("line1") || {}), ...(parts.has("line1") ? {} : kept.line1 || {}) }, used = new Map();
  const part = (name, type, place, look) => {
    const old = parts.get(name), it = old?.type === type ? old : { id: old?.id || `${g.id}-${name}`, type, part: name, name: NAMES[name], ...dress(kept[name], look, name) };
    for (const k of ["adj", "rounding", "curve"]) if (place[k] === undefined) delete it[k];
    used.set(name, Object.assign(it, type === "shape" ? { stroke: it.stroke || null, fill: it.fill || null } : { arrow_start: it.arrow_start || null, arrow_end: it.arrow_end || null }, place));
    return it;
  };
  const joined = [];
  for (const [name, type, place, look] of from.mark === "outline" ? markOf(from, from.seen, b, lineLook(line)) : []) joined.push(part(name, type, place, look));
  if (ok) {
    const { points, curve } = linePoints({ from: { p: b.from }, way: b.way });
    joined.push(part("line1", "line", { points: points.map((p) => p.map(round)), ...(curve ? { curve } : {}) }, line));
  }
  for (const name of Object.keys(kept)) if (used.has(name) || (name === "label" && own)) delete kept[name];
  for (const [name, it] of parts) if (!used.has(name) && !["join", "open", "copy", "label"].includes(name)) kept[name] = looks(it);
  // (an outline and the line to it are one where they meet)
  const was = parts.get("join"), join = joined.length > 1 ? { ...(was || { id: `${g.id}-join`, type: "group", part: "join", name: "Line and mark", fuse: true, ...clone(kept.join || {}) }), items: joined } : null;
  if (join) delete kept.join; else if (was) kept.join = Object.fromEntries(["fuse", "fuse_round", "fuse_colors", "fuse_dashes", "fuse_hide", "fuse_lines", "fuse_fills"].filter((k) => was[k] !== undefined).map((k) => [k, was[k]]));
  if (!Object.keys(kept).length) delete c.kept;
  const extra = [...g.items.filter((it) => !it.part), ...(was?.items || []).filter((it) => !it.part)];
  g.items = [...(join ? [join] : joined), ...(own ? [own] : []), ...extra];
  return { fill: null, under: [] };
}

// What the user did to its objects themselves, put in the key: a frame moved, resized or reshaped while
// editing inside the callout, a fill given to it, an object deleted
function adoptEdits(c, parts, empty) {
  const { to, area } = c, frame = parts.get("frame"), kept = c.kept || {};
  if (empty) return;
  if (frame && !c.moved) {   // (moved: both went together)
    if (!same(frame.frame, to.frame) || !near(frame.rot || 0, to.rot || 0)) {
      Object.assign(to, { frame: frame.frame.map(round), rot: round(frame.rot || 0) });
      c.moved = { margin: [...to.margin] };
    } else {
      const oval = frame.geom === "ellipse", box = ["rect", "roundRect"].includes(frame.geom), other = box && !near(radiusOf(frame), Math.min(to.r || 0, Math.min(to.frame[2], to.frame[3]) / 2), 0.02);
      if ((oval && to.shape !== "oval") || (box && (to.shape || other))) delete to.like;   // (its shape changed by hand)
      if (oval) to.shape = "oval";
      else if (box) { delete to.shape; if (other) to.r = round(radiusOf(frame)); }
    }
  } else if (!frame && to.show !== false && !parts.has("open") && !kept.frame) to.show = false;
  if (area.show !== false && !parts.has("area") && !kept.area) area.show = false;
  if (to.copy && !parts.has("copy") && mayCopy(c)) delete to.copy;
  for (const name of ["frame", "open"]) {
    const it = parts.get(name);
    if (!it?.fill) continue;
    if (parts.has("fill")) parts.get("fill").fill = it.fill; else (c.kept ||= {}).fill = { fill: it.fill };
    Object.assign(to, { fill: true });
    it.fill = null;
  }
}

// Redraw one callout's objects from its key. find: an object of the page by id; beside: its frame's fill,
// where it's an object beside it. Gives {fill: the frame's fill, if it has one, to go in it or beside it;
// under: the panels that has to be under}
function draw(g, find, beside, words) {
  const flat = isLeader(g) || (isBracket(g) && g.callout.bracket.go !== "flare");
  stowTabs(g, !flat && g.callout.to.show !== false);
  if (isLeader(g)) return drawLeader(g, find, words);
  if (flat) return drawBracket(g, find, words);
  if (isBracket(g)) settleBracket(g, find, words);
  const c = g.callout, { from, to } = c, parts = new Map();
  for (const [it] of listed(g.items)) if (it.part) parts.set(it.part, it);
  if (beside) {
    if (c.set === "look" && c.kept?.fill) beside.fill = clone(c.kept.fill.fill);
    parts.set("fill", beside);
  }
  if (!c.set) adoptEdits(c, parts, !g.items.length);
  delete c.set;
  const kept = (c.kept ||= {});

  // Where it starts and goes
  const end = sourceEnd(from, find).end;
  from.seen = { ...end, c: end.c.map(round), ...(end.k === "point" ? {} : { w: round(end.w), h: round(end.h), rot: round(end.rot || 0) }) };
  const framed = (to.on || []).map(find).filter((it) => it && !it.hidden), moved = c.moved;
  delete c.moved;
  if (moved) {   // (moved with its panels, it still goes round them)
    const fit = framed.length && !to.hand && fitFrame(framed, to.margin);
    if (!fit || !same(fit.frame, to.frame, 0.02) || !near(fit.rot, to.rot || 0, 0.01)) { if (framed.length) to.hand = true; to.margin = moved.margin; }
  }
  if (framed.length && !to.hand) Object.assign(to, fitFrame(framed, to.margin));
  const seen = from.seen, copied = to.copy && mayCopy(c) ? copyable(from, find) : null;
  if (to.like && !(to.on || []).length && seen.k !== "point") {
    if (seen.k === "oval") to.shape = "oval";
    else { delete to.shape; to.r = round(((seen.r || 0) / (Math.min(seen.w, seen.h) || 1)) * Math.min(to.frame[2], to.frame[3])); }
  }
  if (copied) inProportion(to, seen.h / (seen.w || 1));
  const braces = isBracket(g) ? bracesOf(g, find) : null, s = braces ? braces.s : marked(from, seen), t = braces ? braces.t : targetEnd(to), bare = c.lines.show === false, wantOpen = to.show !== false && !!to.open && !bare && !braces?.at.to;
  const b = braces ? braces.b : geo.between(s, t, c.lines, { open: wantOpen, was: c.side, over: isZoom(c.kind) }), opened = wantOpen && b.ok;
  if (b.ok && b.sides.t !== null) c.side = b.sides.t;
  if (to.rot) g.rot = to.rot; else delete g.rot;

  // Its looks: the lines', and the frame's where it has one of its own (opened, it has the lines')
  const line = { stroke: clone(LINE), ...lineLook(parts.get("line1") || parts.get("open") || kept.line1) };
  const frameLook = parts.has("frame") ? lineLook(parts.get("frame")) : kept.frame || null, own = !!frameLook?.stroke && !alike(onLine(frameLook), onLine(line));
  const join = parts.get("join") || { id: `${g.id}-join`, type: "group", part: "join", name: NAMES.join, fuse: true, ...clone(kept.join || {}), items: [] };
  const radius = (parts.get("open") ? parts.get("open").round_joins : join.fuse_round) || 0;
  const used = new Map();
  // One of its objects, in its place: the one there now, which keeps its id and look, or a new one
  const part = (name, type, place, look) => {
    let it = parts.get(name);
    if (it?.type !== type) it = { id: it?.id || `${g.id}-${name}`, type, part: name, name: NAMES[name], ...dress(kept[name], look, name) };
    for (const k of ["adj", "rounding", "curve", "round_joins", "path"]) if (place[k] === undefined) delete it[k];
    used.set(name, Object.assign(it, type === "shape" ? { stroke: it.stroke || null, fill: it.fill || null } : { arrow_start: it.arrow_start || null, arrow_end: it.arrow_end || null }, place));
    // (an outline with parts left out is a line, with its second colour on both sides of that)
    if (name === "frame" || (name === "mark" && type === "shape")) Object.assign(it, place.path ? onLine({ outline: it.outline }) : onShape({ outline: it.outline }));
    if (!it.outline) delete it.outline;
    return it;
  };
  const free = { geom: "custom", rot: 0, flip_h: false, flip_v: false };
  const ways = b.ok ? b.lines.map(linePoints) : [], drawn = b.ok ? { ...b, lines: b.lines.map((l, i) => ({ ...l, way: ways[i].way })) } : null;
  if (b.ok && c.area.show !== false && !b.one) {
    // (from two ticks, the lines go on along them: so does the fill between)
    const from1 = from.at ? [] : from.on.map(find).filter(Boolean), ticks = from1.length === 2 && from1.every((it) => it.type === "line" && it.points.length === 2) && !(from.gap > 0);
    const path = geo.areaPath(drawn, s, t, ticks);
    if (path.length) fadeAlong(c.area, part("area", "shape", { ...free, ...asPath(path, { fill: true, stroke: false }) }, { fill: FADE }), b.m);
  }
  if (c.area.show !== false && !used.has("area")) kept.area ||= parts.has("area") ? looks(parts.get("area")) : { fill: clone(FADE) };   // (for when there's room for it)
  if (copied) used.set("copy", Object.assign(enlarged(copied, parts.get("copy"), from, to, seen), { id: parts.get("copy")?.id || `${g.id}-copy` }));
  else if (to.copy && mayCopy(c) && parts.has("copy")) used.set("copy", Object.assign(parts.get("copy"), { frame: [...to.frame] }));   // (its picture has gone: as it was)
  if (to.show !== false && to.fill) part("fill", "shape", { ...frameShape(to), stroke: null }, { fill: { color: "#ffffff", opacity: 1 } });
  const joined = [], over = [], under = [];
  // Its title tabs, on the frame wherever that is now
  const rim = targetEnd(to), edgeLook = opened ? line : frameLook || line, tabs = to.show !== false && tabsOf(g).length ? layTabs(g, rim, { line: onShape(edgeLook), fill: used.get("fill")?.fill || null, was: g.tabs?.seen }) : null;
  if (tabs) (g.tabs ||= {}).seen = { line: clone(onShape(edgeLook)), ...(used.has("fill") ? { fill: clone(used.get("fill").fill) } : {}) };
  else if (g.tabs) { delete g.tabs.seen; if (!Object.keys(g.tabs).length) delete g.tabs; }
  if (opened) {
    joined.push(part("open", "shape", { ...free, ...(tabs?.ways.length ? onOne(withTabs(to, t, tabs.ways, { drawn, lines: b.lines, radius }))
      : asPath(to.hide?.length ? cut.openWays(drawn, t, cut.drawn(t, b.lines, "to", { open: true, hide: to.hide }) || []) : geo.openPath(drawn, t))), ...(radius ? { round_joins: radius } : {}) }, line));
  } else {
    const lines = b.ok && !braces?.at.to ? b.lines : [], shape = to.show === false ? null : tabs?.ways.length ? { ...free, rot: to.rot || 0, ...onOne(withTabs(to, rim, tabs.ways, { lines, look: edgeLook }), frameShape(to)) } : cutShape(frameShape(to), rim, lines, "to", { open: false, hide: to.hide }, edgeLook);
    if (shape) joined.push(part("frame", "shape", shape, onShape(line)));
    for (const k of b.ok && !bare ? (b.one ? [0] : [0, 1]) : []) {
      joined.push(part(`line${k + 1}`, "line", { points: ways[k].points.map((p) => p.map(round)), ...(ways[k].curve ? { curve: ways[k].curve } : {}) }, onLine(line)));
    }
  }
  // (an outline with a line unlike the frame's isn't fused with it: one outline has one look)
  const edge = joined.find((it) => it.type === "shape");
  if (braces) for (const it of braces.draw(part, line)) (alike(onLine(lineLook(it)), onLine(lineLook(edge || line))) ? joined : under).unshift(it);
  for (const [name, type, place, look, top] of braces ? [] : markOf(from, seen, b, line, markCut(from, find, seen), parts.get("mark") || kept.mark || line)) {
    const it = part(name, type, place, look), other = type === "shape" && edge && !top && !alike(onLine(lineLook(it)), onLine(lineLook(edge)));
    (top ? over : other ? under : joined).push(it);
  }
  if (radius) join.fuse_round = radius; else delete join.fuse_round;

  // What isn't drawn now keeps its look for when it is; the fill's too, for a copy to make its own
  for (const name of Object.keys(kept)) if (used.has(name) || name === "join") delete kept[name];
  for (const [name, it] of parts) if (!used.has(name) && !["join", "open", "copy"].includes(name)) kept[name] = looks(it);
  if (opened) for (const k of ["line1", "line2", ...(own ? [] : ["frame"])]) delete kept[k];   // (closed again, they have the look it has then)
  if (used.has("fill")) kept.fill = looks(used.get("fill"));
  // (anything the user put in the callout stays, on top)
  const extra = g.items.filter((it) => !it.part && !it.tab && it !== join), inside = join.items.filter((it) => !it.part);
  join.items = [...joined, ...inside];
  if (!join.items.length) kept.join = Object.fromEntries(["fuse", "fuse_round", "fuse_colors", "fuse_dashes", "fuse_hide", "fuse_lines", "fuse_fills"].filter((k) => join[k] !== undefined).map((k) => [k, join[k]]));
  if (!Object.keys(kept).length) delete c.kept;
  const label = braces ? braces.label(words) : null;
  if (label) delete kept.label;
  g.items = [used.get("area"), used.get("copy"), ...under, ...(tabs?.joined || []), join.items.length ? join : null, ...over, ...(tabs?.own || []), label, ...extra].filter(Boolean);
  return { fill: used.get("fill") || null, under: framed.map((it) => it.id) };
}

// Callouts, as [callout, its list], each after those it starts from or goes round (a bracket, or one in a group it
// frames), as where it goes depends on where they are now; two that hold on to each other stay in the order given
function inTurn(callouts, all) {
  const byId = new Map(all.map(([it]) => [it.id, it])), mine = new Map(callouts.map((x) => [x[0].id, x])), out = new Set(), on = new Set();
  const visit = (x) => {
    if (!x || out.has(x) || on.has(x)) return;
    on.add(x);
    const { from, to } = x[0].callout;
    for (const id of [...(from?.on || []), ...(to?.on || [])]) if (byId.has(id)) for (const [it] of listed([byId.get(id)])) visit(mine.get(it.id));
    on.delete(x);
    out.add(x);
  };
  callouts.forEach(visit);
  return [...out];
}

// An area fill that followed a callout's lines or frame follows the one line they are once it's opened, and back
const INSTEAD = { line1: ["open"], line2: ["open"], frame: ["open"], open: ["line1", "line2", "frame"] };
function swapped(all, was, now) {
  const gone = new Map([...was].filter(([part, id]) => INSTEAD[part] && now.get(part) !== id).map(([part, id]) => [id, INSTEAD[part].map((p) => now.get(p)).filter(Boolean)]).filter(([, to]) => to.length));
  if (gone.size) for (const [it] of all) if (it.region?.items?.some((id) => gone.has(id))) it.region = { ...it.region, items: [...new Set(it.region.items.flatMap((id) => gone.get(id) || [id]))] };
}
// Every callout among a page's objects goes where its source and panels are now (canvas.followLinks). words: where
// an object's letters are in its box (drawLeader)
export function followCallouts(items, words = null) {
  const all = [...listed(items)], beside = new Map(), gone = [];
  for (const [it, list] of all) if (it.callout_of) { if (beside.has(it.callout_of)) gone.push([it, list]); else beside.set(it.callout_of, [it, list]); }
  const all1 = all.filter(([it]) => isCallout(it)), callouts = inTurn([...all1.filter(([it]) => isBracket(it)), ...all1.filter(([it]) => !isBracket(it))], all);
  if (!callouts.length && !beside.size) return;
  const byId = new Map(all.map(([it]) => [it.id, it])), take = ([it, list]) => { const i = list.indexOf(it); if (i >= 0) list.splice(i, 1); };
  for (const [g, list] of callouts) {
    const own = new Set([...listed(g.items)].map(([it]) => it.id)), mine = beside.get(g.id);
    beside.delete(g.id);
    own.add(g.id);
    if (mine) own.add(mine[0].id);
    const was = new Map([...listed(g.items)].filter(([it]) => it.part).map(([it]) => [it.part, it.id]));
    const { fill, under } = draw(g, (id) => (own.has(id) ? null : byId.get(id)), mine?.[0], words);
    swapped(all, was, new Map([...listed(g.items)].filter(([it]) => it.part).map(([it]) => [it.part, it.id])));
    if (mine) take(mine);
    if (!fill) continue;
    // Under the lowest panel it frames, if that's under the callout: else in the callout, under its lines
    const holds = (it, id) => it.id === id || (it.type === "group" && it.items.some((k) => holds(k, id)));
    const low = list.findIndex((it) => it !== g && under.some((id) => holds(it, id))), at = list.indexOf(g);
    if (low >= 0 && low < at) list.splice(low, 0, Object.assign(fill, { locked: true, callout_of: g.id, ...(g.hidden ? { hidden: true } : {}) }));
    else {
      for (const k of ["locked", "callout_of", "hidden"]) delete fill[k];
      g.items.unshift(fill);
    }
    if (fill.callout_of && !g.hidden) delete fill.hidden;
  }
  [...gone, ...beside.values()].forEach(take);   // (of callouts that have gone)
}

// What the panel says about one: whether its ends leave room for the lines, and what it started from has gone
export function calloutState(g, find) {
  if (isLeader(g)) return leaderState(g, find);
  if (isBracket(g)) return bracketState(g, find);
  const { kind, from, to, lines, side } = g.callout, src = sourceEnd(from, find);
  const s = marked(from, src.end), t = targetEnd(to), b = geo.between(s, t, lines, { open: to.show !== false && !!to.open && lines.show !== false, was: side, over: isZoom(kind) });
  return { ok: b.ok, missing: !!src.missing, s, t, b, end: src.end };
}

// Making one ------------------------------------------------------------------------------------------

// What a new callout copies of one: everything about its look, nothing about where it goes
export function lookOf(g) {
  if (isLeader(g)) return leaderLook(g);
  const { from, to, lines, area, kept = {} } = g.callout, join = joinOf(g), parts = {};
  for (const [name, look] of Object.entries(kept)) if (name !== "join") parts[name] = clone(look);
  for (const [it] of listed(g.items)) if (it.part && !["join", "open", "copy"].includes(it.part)) parts[it.part] = looks(it);
  const open = partOf(g, "open"), radius = (open ? open.round_joins : join?.fuse_round) || 0;
  if (open) parts.line1 = parts.line2 = looks(open);
  const even = to.margin.every((v) => near(v, to.margin[0], 0.05));
  const look = {
    from: { mark: from.mark || "none", ...(from.legs ? { legs: from.legs } : {}), ...(from.gap ? { gap: from.gap } : {}), ...(from.open ? { open: true } : {}) },
    to: { r: to.r || 0, margin: even ? to.margin[0] : MARGIN, ...(to.show === false ? { show: false } : {}), ...(to.open ? { open: true } : {}), ...(to.fill ? { fill: true } : {}), ...(to.shape ? { shape: to.shape } : {}), ...(to.like ? { like: true } : {}) },
    lines: { shape: lines.shape || "straight", run: lines.run || "near", ...(lines.show === false ? { show: false } : {}), ...Object.fromEntries(["bend", "opening"].filter((k) => Number.isFinite(lines[k])).map((k) => [k, lines[k]])) },
    area: { ...(area.show === false ? { show: false } : {}), ...(area.turn ? { turn: area.turn } : {}) },
    parts, join: { fuse: join ? !!join.fuse : (kept.join?.fuse ?? true), ...(radius ? { fuse_round: radius } : {}) },
  };
  return isBracket(g) ? bracketLook(g, look) : look;
}
// A label's letters and box
export function labelLook(label) {
  const p = (wordsOf(label) || label).text?.paragraphs?.[0], { t, ...run } = p?.runs?.[0] || {};   // eslint-disable-line no-unused-vars
  return { ...looks(boxOf(label) || label), text: { run: clone(run), para: Object.fromEntries(PARA.filter((k) => p?.[k] !== undefined).map((k) => [k, p[k]])) } };
}
// A leader's: its line and line ends, how that goes, and its label's letters
const PARA = ["align", "line_spacing", "space_before", "space_after"], LEADS = ["angle", "stub", "bow"];
function leaderLook(g) {
  const { from, to, lines, kept = {} } = g.callout, join = joinOf(g), label = partOf(g, "label"), parts = {};
  for (const [name, look] of Object.entries(kept)) if (name !== "join") parts[name] = clone(look);
  for (const name of ["line1", "mark"]) if (partOf(g, name)) parts[name] = looks(partOf(g, name));
  if (label) parts.label = labelLook(label);
  return { kind: "leader", from: { mark: from.mark || "none", ...(from.gap ? { gap: from.gap } : {}) }, to: { ...(to.gap !== undefined ? { gap: to.gap } : {}), ...(to.near ? { near: true } : {}) },
    lines: { shape: lines.shape || "straight", ...Object.fromEntries(LEADS.filter((k) => Number.isFinite(lines[k])).map((k) => [k, lines[k]])) }, area: { show: false }, parts, join: { fuse: join ? !!join.fuse : (kept.join?.fuse ?? true) } };
}
export const BOXED = [3, 1.5, 3, 1.5];         // the room round a label's words in a box of its own (pt)
// A label's letters and box as a look has them (its words stay)
export function dressLabel(it, look) {
  const { text, ...box } = look, on = boxOf(it) || it;
  if (it.type !== "group" || box.stroke || box.fill) {   // (a box of its own is what it goes on)
    if (it.textbox && it.text && !seenBox(it) && (box.stroke || box.fill) && it.text.autofit === "shape" && (it.text.insets || []).every((v) => !v)) it.text.insets = [...BOXED];
    for (const k of ["stroke", "fill"]) on[k] = clone(box[k] ?? null);
    if (box.outline) on.outline = clone(box.outline); else delete on.outline;
  }
  for (const [x] of listed([it])) for (const p of (hasWords(x) || x === it) && x.text?.paragraphs || []) {
    Object.assign(p, clone(text?.para || {}));
    p.runs = (p.runs || []).map((r) => ({ ...clone(text?.run || {}), t: r.t }));
  }
}
// A callout given another's look (Paste Style), from lookOf: where it goes, and whether its frame shows, stay
export function wearLook(g, look) {
  if (isBracket(g)) return wearBracket(g, look);
  if (isLeader(g)) {
    const c = g.callout, l = clone(look), { on, at, seen } = c.from, label = partOf(g, "label");
    c.from = { on, at, ...(seen ? { seen } : {}), ...l.from };
    if (at?.k === "point" || (!on.length && seen?.k === "point")) c.from.mark = "none";
    for (const k of ["gap", "near"]) if (l.to[k] === undefined) delete c.to[k]; else c.to[k] = l.to[k];
    c.lines = { ...l.lines, ...Object.fromEntries(["lean", "way", ...(l.lines.bow === c.lines.bow ? ["pull"] : [])].filter((k) => c.lines[k] !== undefined).map((k) => [k, c.lines[k]])) };
    if (label && l.parts.label) dressLabel(label, l.parts.label);
    c.kept = { ...l.parts, join: l.join };
    g.items = g.items.flatMap((it) => (it.part === "join" ? it.items : [it])).filter((it) => !it.part || it.part === "label");
    return;
  }
  const c = g.callout, l = clone(look), { margin, show, ...to } = l.to;   // eslint-disable-line no-unused-vars
  c.from = { on: c.from.on, at: c.from.at, ...(c.from.shape ? { shape: c.from.shape } : {}), ...(c.from.seen ? { seen: c.from.seen } : {}), ...(c.from.hide ? { hide: c.from.hide } : {}), ...l.from };
  if (!marksFor(sourceEnd(c.from, () => null).end).includes(c.from.mark)) c.from.mark = "none";
  c.to = { ...Object.fromEntries(["on", "margin", "frame", "rot", "hand", "show", "copy", "hide"].filter((k) => c.to[k] !== undefined).map((k) => [k, c.to[k]])), ...to };
  if (c.to.show !== false && !c.to.hand) c.to.margin = Array(4).fill(margin ?? MARGIN);
  c.lines = { ...l.lines, ...Object.fromEntries(["leave", "land"].filter((k) => c.lines[k]).map((k) => [k, c.lines[k]])) };
  c.area = l.area;
  c.kept = { ...l.parts, join: l.join };
  c.set = "look";
  g.items = g.items.flatMap((it) => (it.part === "join" ? it.items : [it])).filter((it) => !it.part);
}
// The very first: a plain line, a closed frame and a grey fade
export const PLAIN = { from: { mark: "none" }, to: { r: RADIUS, margin: MARGIN }, lines: { shape: "straight", run: "near" }, area: {}, parts: {}, join: { fuse: true } };
// A zoom's: the same with the area it starts from outlined, and an empty frame of the area's shape
// The first leader: a white curved arrow with a black outline
const HEAD = { type: "triangle", w: "xs", len: "xs" }, BOWED = 0.18;
const LEAD = { kind: "leader", from: { mark: "none" }, to: {}, lines: { shape: "curved", bow: BOWED }, area: { show: false }, join: { fuse: true },
  parts: { line1: { stroke: { ...LINE, color: "#ffffff" }, outline: { color: "#000000", width: 0.75, opacity: 1 }, arrow_start: HEAD } } };
// The first bracket: a plain line, nothing from its tip
const SPAN = { kind: "bracket", bracket: { shape: "square", go: "none" }, from: { mark: "none" }, to: { r: RADIUS, margin: MARGIN }, lines: { shape: "straight", run: "near" }, area: {}, parts: {}, join: { fuse: true } };
export const plainLook = (kind) => (isBracket(kind) ? clone(SPAN) : isLeader(kind) ? clone(LEAD) : isZoom(kind) ? { ...clone(PLAIN), from: { mark: "outline" }, to: { ...PLAIN.to, like: true } } : clone(PLAIN));
// The first one that shows its area enlarged: in Okabe-Ito's orange, which shows on dark images and white pages alike,
// and with nothing between the lines, as that's over the rest of the picture
export const enlargedLook = (kind) => ({ ...plainLook(kind), area: { show: false }, parts: { line1: { stroke: { ...LINE, color: "#e69f00" } } } });
// Whether a panel is round, so a frame round it is
export const isRound = (it) => it?.type !== "group" && endOf(it).k === "oval";
// The marks an end can have
export const marksFor = (end, kind = null) => (isBracket(kind) ? ["none"] : isLeader(kind) ? (end?.k === "point" ? ["none"] : ["none", "outline"]) : end?.k === "point" ? ["none", "dot", "ring"] : ["none", "outline", "bracket", "ticks"]);

// A line, a tick or a bracket: lines go right up to one, with no frame round it
export const isThin = (it) => it.type === "line" || it.type === "bracket" || (it.type === "shape" && !it.textbox && it.geom !== "region" && Math.min(it.frame[2], it.frame[3]) < 12);
const BARE = { show: false, r: 0, margin: 0 };

// A new callout, for followCallouts to draw. from: {on, at} (or {on: [], seen: an end on the page}); to:
// {on} (it follows them; bare: with no frame round them; round: they're round, for a zoom's frame) or {frame,
// rot}; look: lookOf another
// A leader's to: {on: [an object]}, {label: a text box of its own}, or {at: a place on the page}
export function newCallout({ from, to, kind = "flare" }, look = plainLook(kind)) {
  if (isBracket(kind)) return newBracket(from, to, { ...plainLook(kind), ...clone(look) });
  if (isLeader(kind)) {
    const l = { ...plainLook(kind), ...clone(look) }, spot = from.at ? from.at.k === "point" : !from.on?.length && from.seen?.k === "point", { at, label } = to;
    return { id: uid("it"), type: "group", name: "Callout", items: label ? [Object.assign(label, { part: "label", name: label.name || NAMES.label })] : [], callout: {
      kind,
      from: { on: from.on || [], at: from.at || null, ...l.from, mark: spot ? "none" : l.from.mark || "none", ...(from.seen ? { seen: from.seen } : {}) },
      to: { on: label ? [] : to.on || [], ...(label ? { label: true } : {}), ...(to.spot ? { spot: to.spot } : {}), ...l.to, show: false, margin: [0, 0, 0, 0], frame: label ? boxFrame(label) : at ? [...at.map((v) => round(v)), 0, 0] : [0, 0, 1, 1], rot: label?.rot || 0 },
      lines: l.lines, area: { show: false }, kept: { ...l.parts, join: l.join } } };
  }
  const l = { ...plainLook(kind), ...clone(look), ...(to.bare ? { to: BARE } : {}) }, point = from.at ? from.at.k === "point" : from.on?.length ? false : from.seen?.k === "point";
  const marks = marksFor({ k: point ? "point" : "box" });
  delete l.lines.show;   // (a new one has its lines, whatever the last one had)
  if (!to.on?.length) delete l.to.show;   // (an empty frame is all there is to see)
  else if (l.to.like) {   // (round panels, a frame of the zoom's own has their shape: with square corners if its area has)
    delete l.to.shape;
    if (to.round) l.to.shape = "oval"; else if (from.at?.k === "box") l.to.r = from.at.corner ? l.to.r || RADIUS : 0;
  }
  return { id: uid("it"), type: "group", name: "Callout", items: [], callout: {
    kind,
    from: { on: from.on || [], at: from.at || null, ...l.from, mark: marks.includes(l.from.mark) ? l.from.mark : "none", ...(from.seen ? { seen: from.seen } : {}) },
    to: { on: to.on || [], ...l.to, margin: Array(4).fill(l.to.margin ?? MARGIN), frame: to.frame || [0, 0, 1, 1], rot: to.rot || 0, ...(to.on?.length && to.frame ? { hand: true } : {}) },
    lines: l.lines, area: l.area, kept: { ...l.parts, join: l.join } } };
}

// How a callout would be drawn among a page's objects, without putting it there: a copy of it, and its objects
export function drawCopy(callout, items, words = null) {
  const g = clone(callout), byId = new Map([...listed(items)].map(([it]) => [it.id, it]));
  const { fill } = draw(g, (id) => byId.get(id) || null, null, words);
  return { g, parts: [...(fill ? [fill] : []), ...g.items.flatMap((it) => (it.type === "group" ? it.items : [it]))] };
}
// Where a new callout goes among a list's objects: just over what it starts from (its lines show over a
// picture, and what lies over that, such as panel letters, stays over the callout), else just under the
// lowest panel it frames
export function placeCallout(list, g) {
  const holds = (it, ids) => ids.includes(it.id) || (it.type === "group" && it.items.some((k) => holds(k, ids)));
  if (isLeader(g) || isBracket(g)) {   // (over both of its ends)
    const top = list.findLastIndex((it) => holds(it, [...g.callout.from.on, ...g.callout.to.on]));
    list.splice(top >= 0 && g.callout.from.on.length ? top + 1 : list.length, 0, g);
    return;
  }
  const over = list.findLastIndex((it) => holds(it, g.callout.from.on)), under = list.findIndex((it) => holds(it, g.callout.to.on));
  list.splice(over >= 0 ? over + 1 : under >= 0 ? under : list.length, 0, g);
}

// Taking one apart ------------------------------------------------------------------------------------

// The plain objects a callout is, to take its place: its lines and frame stay one fused group, so they
// look the same. `list`: the list it's in (its frame's fill, if that's beside it, becomes an object there)
export function dissolve(g, list) {
  const plain = (it) => { for (const k of ["part", "callout_of"]) delete it[k]; if (it.tab) plainTab(it); if (it.type === "group") it.items.forEach(plain); return it; };
  const beside = list.find((it) => it.callout_of === g.id);
  if (beside) delete plain(beside).locked;
  // (a bracket and its line look the same by themselves, unless what's round them, or shows through them, makes them one)
  const apart = isBracket(g) && g.callout.bracket.go !== "flare" && (joinOf(g)?.items || []).every((it) => !it.outline && !it.fill && (it.stroke?.opacity ?? 1) === 1);
  const out = g.items.flatMap((it) => {
    const joined = it.part === "join";
    plain(it);
    return joined && (!it.fuse || it.items.length < 2 || apart) ? it.items : [it];
  });
  const i = list.indexOf(g);
  if (i >= 0) list.splice(i, 1, ...out);
  return { out, beside: beside || null };
}
