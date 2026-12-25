// Bracket callouts (kind "bracket", callout.js): a square or round bracket or a curly brace along what it spans, on the
// thing it goes to, or on both; from its tip nothing, one line (a leader's: calloutlead.lead) or lines that flare to a
// frame (a flare's: calloutgeom.between); and a label at its tip. Here too: ones drawn by hand taken over (Make
// Callout), and the ways from the other kinds and to them.
//
// Its key has what every callout's has, `from` being what the bracket spans, and:
//   from.at     null, for the side of the whole of its objects; or a box or oval on one; or {k: stretch, p, q}: from one
//               place to another, in fractions of the object, or of the box round several. On the page, `seen` is a box
//               with no thickness
//   bracket     shape (square, round or brace), depth, gap, curve (calloutbrace.brace); side: the one it's on, set by
//               hand (none: the one that faces what it goes to); tip: how far along its tip is (none: the middle);
//               where: "to" (it's on what the callout goes to) or "both" (none: on what it spans); go: none, line or
//               flare; wide: whether a flare starts from its whole straight part, not its tip (none: yes, unless it's a
//               brace); to: {side, tip, span: [a, b]} of the one at the other end
//   label       {off: [along, out], how far the middle of its letters, and their near edge, are from the tip, set by
//               hand}: there's a label, one of its objects. frame, words: where it was drawn last, and its letters in it
//   sides       {from, to}: the sides they're on now, kept until another is clearly better
//   framed      with no flare, the frame that one had
// `to` is a flare's, or a leader's; with no object there the line goes to the label, or to the place in to.frame.
// Its objects: brace1 and brace2 (the shapes), line1 and the rest of a flare's, and label.
import { apply, clone, distToSegment, frameMatrix, invert, itemBBox, lineSamples, uid } from "./util.js";
import * as geo from "./calloutgeom.js";
import { lead, wordsEnd } from "./calloutlead.js";
import { alongOf, brace, crosses, endsOf, inOrder, longOf, outline, points, sideTo, stretchOf } from "./calloutbrace.js";
import { dress, LINE, NAMES, WORDS_GAP, PLAIN, boxFrame, drawCopy, dressLabel, endOf, hasWords, isBoxed, isLabel, joinOf, labelEnd, labelLook, lineLook, linePoints, listed, looks, newCallout, onLine, onlyWords, ownMatrix, partOf, roomIn, round, shiftBy, sourceEnd, targetEnd, together } from "./callout.js";
import { leaves, wholes } from "./calloutadopt.js";
import { labelAt, labelIn, labelOut } from "./calloutleader.js";

export const STEM = 14;              // how far off its tip a label starts, with a line to it (pt)
const NEW_FRAME = [110, 80], NEW_SPAN = 24;   // an empty frame, and a stretch where there was only a point (pt)
const dot = (a, b) => a[0] * b[0] + a[1] * b[1], sub = (a, b) => [a[0] - b[0], a[1] - b[1]], dist = (a, b) => Math.hypot(a[0] - b[0], a[1] - b[1]);
const add = (a, b, k = 1) => [a[0] + b[0] * k, a[1] + b[1] * k];
const fine = (v) => Math.round(v * 1e8) / 1e8 || 0;
const KEYS = ["shape", "depth", "gap", "curve", "wide"];   // (its look)
const LOOSE = 8;                     // a gap up to this is part of that; one moved further off was for its place (pt)

// Where it is ------------------------------------------------------------------------------------------

export const isWide = (k) => k.wide ?? k.shape !== "brace";
// What it spans and goes to, and its brackets: {end (what it spans), missing, target (an end, or null), gap (left at
// that), on (its objects), from, to (brackets, or null), label}
function places(g, find) {
  const c = g.callout, { from, to, bracket: k } = c, src = sourceEnd(from, find), end = src.end, on = (to.on || []).map(find).filter(Boolean), label = partOf(g, "label");
  let target = null, gap = 0;
  const wants = k.where && k.where !== "from";   // (on a flare's panels a bracket's as far off them as anywhere: there's no frame)
  if (k.go === "flare") target = wants && on.length && !to.hand ? endOf(together(on)) : targetEnd(to);
  else if (on.length > 1 && !to.spot) target = endOf(together(on));
  else if (on.length || (k.go === "line" && !label)) ({ end: target, gap } = labelEnd(to, on[0] || null));
  const there = !!target && target.k !== "point" && wants, here = !there || k.where === "both";
  // (a side with no length, as a stretch's ends have, is no place for one)
  const fits = (e, side, other) => (Number.isInteger(side) && (longOf(e, side) > 0.5 || !(longOf(e, side + 1) > 0.5)) ? side : other ? sideTo(e, other) : longOf(e, 1) > 0.5 ? 1 : 0);
  const span = end.k === "point" ? { k: "box", c: end.c, w: 0, h: 0, rot: 0, r: 0 } : end;
  const one = fits(span, k.side ?? (target ? sideTo(span, target, c.sides?.from) : c.sides?.from), target), tip = k.tip ?? 0.5;
  const mine = here ? brace(span, one, { ...k, tip: src.turned ? 1 - tip : tip }) : null;
  const two = there ? fits(target, k.to?.side ?? sideTo(target, end, c.sides?.to), end) : null;
  return { end, span, missing: !!src.missing, turned: !!src.turned, target, gap, on, label, from: mine, to: there ? brace(target, two, { ...k, tip: k.to?.tip }, k.to?.span) : null, sides: { from: one, ...(there ? { to: two } : {}) } };
}
// The box of its label's letters, or of the label if it has more to see: an end
const lettersOf = (it, words) => (onlyWords(it) ? wordsEnd(geo.box(it.frame, 0, it.rot || 0), words || roomIn(it)) : endOf(it));
const reachOf = (e, n) => geo.frontOf(e, n) - dot(e.c, n);
// Where a label goes by itself: straight out from the tip, or beside a line that goes on from there to something else
function autoOff(g, { on }, host, letters) {
  const { to, bracket: k } = g.callout, gap = to.gap ?? WORDS_GAP;
  if (k.go === "flare") return [0, gap + 4];
  if (k.go === "line") return on.length ? [reachOf(letters, host.dir) + 2, gap] : [0, gap + STEM];
  return [0, gap];
}
const hostOf = (p) => p.from || p.to;
const labelSpot = (host, letters, off) => add(add(host.tip, host.dir, off[0]), host.n, off[1] + reachOf(letters, host.n.map((v) => -v)));
// How far off the tip it is where it is now
export function offNow(g, find, words = null) {
  const p = places(g, find), host = hostOf(p), letters = lettersOf(p.label, words?.(p.label.id) || g.callout.label?.words), d = sub(letters.c, host.tip);
  return [dot(d, host.dir), dot(d, host.n) - reachOf(letters, host.n.map((v) => -v))].map(round);
}
export { places as bracketPlaces };

// The lines from its tip. {b, s, t (its ends), behind: what it goes to isn't out from the bracket, so no line gets
// there without going over it}
function linesOf(g, p, words = null) {
  const c = g.callout, { to, lines, bracket: k } = c, flare = k.go === "flare", none = { ok: false };
  if (k.go !== "flare" && k.go !== "line") return { b: none, s: p.end, t: p.target };
  const at = (b) => (flare && isWide(k) && b.geom !== "rightBrace" ? b.spine : geo.point(...b.tip));
  const s = p.from ? at(p.from) : geo.grown(p.end, c.from.gap || 0), t = p.to ? at(p.to) : p.target || (p.label ? lettersOf(p.label, words || c.label?.words) : null);
  if (!t) return { b: none, s, t };
  const gap = p.to ? 0 : p.target ? p.gap : to.gap ?? (onlyWords(p.label) ? WORDS_GAP : 0);
  // (back through what a bracket's on, from its tip, or from an end of its straight part towards the other)
  const back = (b, at, next) => { const d = sub(next, at); return dot(d, b.n) < -1e-3 * Math.hypot(...d) && (dist(at, b.tip) < 0.3 || dot(d, sub(at, b.spine.c)) <= 0); };
  const over = (ways, froms, tos) => [[p.from, froms, (w) => [w[0], w[1]]], [p.to, tos, (w) => [w.at(-1), w.at(-2)]]].some(([b, ends, start]) => b && ways.some((way) => back(b, ...start(way)) || crosses(way, points(b, 24), ends)));
  if (flare) {
    const one = [s, t].every((e) => e.k === "point" || Math.max(e.w, e.h) < 0.01), b = geo.between(s, t, lines, { open: to.show !== false && !!to.open && !p.to, was: c.side });
    if (!b.ok) return { b, s, t };
    const bad = over(b.lines.map((l) => geo.samples([["M", ...l.from.p], ...l.way], 24)), b.lines.map((l) => l.from.p), b.lines.map((l) => l.to.p));
    return bad ? { b: none, s, t, behind: true } : { b: { ...b, one }, s, t };
  }
  const go = (l) => lead(s, t, l, { gap, place: to.place || null, near: !!to.near, was: { side: c.side, way: c.way } });
  const clear = (b) => b.ok && !over([geo.samples([["M", ...b.from], ...b.way], 24)], [b.from], [b.to]);
  const b = go(lines);
  if (!b.ok || clear(b)) return { b, s, t };
  if (lines.shape !== "straight") {   // (as much of a curve as goes, to the other side if that does; or no elbow)
    const bow = lines.bow ?? 0.18, tries = lines.shape === "curved" ? [...(lines.way ? [] : [{ ...lines, way: -(b.turn || 1) }]), { ...lines, bow: bow / 2 }, { ...lines, bow: bow / 4 }] : [];
    for (const l of [...tries, { ...lines, shape: "straight" }]) { const now = go(l); if (clear(now)) return { b: { ...now, fits: l.way !== lines.way }, s, t }; }
  }
  return { b: none, s, t, behind: true };
}
export function bracketState(g, find) {
  const p = places(g, find), { b, s, t, behind } = linesOf(g, p), { go } = g.callout.bracket;
  return { ok: go !== "none" && b.ok, plain: go === "none", behind: !!behind, missing: p.missing, lost: g.callout.to.on.length > 0 && !p.on.length, end: p.end, s, t, b, label: p.label, gap: p.gap, braces: p, at: { from: !!p.from, to: !!p.to } };
}

// Drawing it ------------------------------------------------------------------------------------------

const clean = (v) => Math.round(v * 1e6) / 1e6;
const shapeOf = (b) => ({ geom: b.geom, frame: b.frame.map(round), rot: b.rot, flip_h: false, flip_v: false, adj: Object.fromEntries(Object.entries(b.adj).map(([k, v]) => [k, clean(v)])) });
const drawn = (p, part, line) => [["brace1", p.from], ["brace2", p.to]].filter(([, b]) => b).map(([name, b]) => part(name, "shape", { ...shapeOf(b), name: b.geom === "rightBrace" ? "Brace" : "Bracket" }, onLine(line)));
// Its label put where it goes, and what the key keeps of that
function putLabel(g, p, words) {
  const c = g.callout, it = p.label;
  if (!it) return null;
  const l = (c.label ||= {}), measured = onlyWords(it) ? words?.(it.id) : null, host = hostOf(p);
  if (measured) l.words = measured.map(round); else if (!onlyWords(it)) delete l.words;
  const letters = lettersOf(it, l.words), d = sub(labelSpot(host, letters, l.off || autoOff(g, p, host, letters)), letters.c);
  if (Math.hypot(...d) > 2e-4) shiftBy(it, ...d);   // (as near as it's kept)
  l.frame = boxFrame(it).map(round);
  return it;
}
// What the user did to it on the page, put in the key before it's drawn again: the label dragged, or gone, and the
// whole of it moved, though what it spans wasn't: that far further out, and along
export function settleBracket(g, find, words = null) {
  const c = g.callout, { from, to, bracket: k } = c, label = partOf(g, "label"), moved = c.moved;
  if (moved?.shift && from.on.length && from.seen && k.where !== "to") {
    const p = places(g, find), d = sub(from.seen.c, p.end.c);
    if (!p.missing && Math.hypot(...d) > 1e-3 && ["w", "h", "rot"].every((x) => Math.abs((p.end[x] || 0) - (from.seen[x] || 0)) < 0.01)) shiftBracket(g, d, find);
  }
  if (!label) {
    if (c.label) {   // (the line stays, to where it ended)
      const last = partOf(g, "line1")?.points.at(-1);
      if (!to.on.length && last && k.go === "line") Object.assign(to, { frame: [...last, 0, 0], rot: 0 });
      delete c.label;
      delete to.place;
    }
  } else {
    const l = (c.label ||= {}), [x, y, w, h] = boxFrame(label);
    if (l.hold || (l.frame && !moved && Math.abs(w - l.frame[2]) < 2e-3 && Math.abs(h - l.frame[3]) < 2e-3 && Math.hypot(x - l.frame[0], y - l.frame[1]) > 2e-3)) l.off = offNow(g, find, words);
    delete l.hold;
  }
  if (!from.on.length && from.seen) from.seen = tidy(from.seen);   // (drawn from where it's kept, so drawing it again changes nothing)
}
// The brackets and lines of one that flares, for callout.draw; its frame is where it is now
export function bracesOf(g, find) {
  const p = places(g, find), c = g.callout, l = linesOf(g, p);
  c.sides = p.sides;
  return { ...l, at: { from: !!p.from, to: !!p.to }, t: l.t || p.target, draw: (part, line) => drawn(p, part, line), label: (words) => putLabel(g, p, words) };
}
const tidy = (e) => ({ ...e, c: e.c.map(round), ...(e.k === "point" ? {} : { w: round(e.w), h: round(e.h), rot: round(e.rot || 0) }) });
// One with no flare: its brackets, its line and its label
export function drawBracket(g, find, words) {
  settleBracket(g, find, words);
  const c = g.callout, { from, to } = c, parts = new Map();
  for (const [it] of listed(g.items)) if (it.part) parts.set(it.part, it);
  for (const k of ["set", "moved"]) delete c[k];
  const kept = (c.kept ||= {}), on = to.on.map(find).filter(Boolean);
  if (on.length === 1) {   // (as a leader's)
    const measured = onlyWords(on[0]) ? words?.(on[0].id) : null;
    if (measured) to.words = measured.map(round); else if (!onlyWords(on[0])) delete to.words;
  }
  const p = places(g, find);
  if (on.length) Object.assign(to, { frame: (to.spot ? [...p.target.c, 0, 0] : geo.frameOf(p.target)).map(round), rot: to.spot ? 0 : round(p.target.rot || 0) });
  c.sides = p.sides;
  from.seen = tidy(p.end);
  const label = putLabel(g, p, words), { b } = linesOf(g, p);
  if (b.ok) { c.side = b.side; if (b.turn) c.way = b.turn; }

  const first = parts.get("brace1") || parts.get("brace2") || parts.get("line1"), line = { stroke: clone(LINE), ...(first ? lineLook(first) : lineLook(kept.brace1 || kept.brace2 || kept.line1)) }, used = new Map();
  const part = (name, type, place, look) => {
    const old = parts.get(name), it = old?.type === type ? old : { id: old?.id || `${g.id}-${name}`, type, part: name, ...dress(kept[name], look, name) };
    const { name: called, ...rest } = place;
    it.name ||= called || NAMES[name];
    for (const k of ["rounding", "curve"]) if (place[k] === undefined) delete it[k];
    used.set(name, Object.assign(it, type === "shape" ? { stroke: it.stroke || null, fill: it.fill || null } : { arrow_start: it.arrow_start || null, arrow_end: it.arrow_end || null }, rest));
    return it;
  };
  const joined = drawn(p, part, line);
  if (b.ok) {
    const { points: pts, curve } = linePoints({ from: { p: b.from }, way: b.way });
    joined.push(part("line1", "line", { points: pts.map((q) => q.map(round)), ...(curve ? { curve } : {}) }, onLine(line)));
  }
  for (const name of Object.keys(kept)) if (used.has(name) || (name === "label" && label)) delete kept[name];
  for (const [name, it] of parts) if (!used.has(name) && !["join", "open", "copy", "label"].includes(name)) kept[name] = looks(it);
  const was = parts.get("join"), join = joined.length > 1 ? { ...(was || { id: `${g.id}-join`, type: "group", part: "join", fuse: true, ...clone(kept.join || {}) }), name: "Bracket and line", items: joined } : null;
  if (join) delete kept.join; else if (was) kept.join = Object.fromEntries(["fuse", "fuse_round", "fuse_colors", "fuse_dashes", "fuse_hide", "fuse_lines", "fuse_fills"].filter((k) => was[k] !== undefined).map((k) => [k, was[k]]));
  if (!Object.keys(kept).length) delete c.kept;
  delete g.rot;
  const extra = [...g.items.filter((it) => !it.part), ...(was?.items || []).filter((it) => !it.part)];
  g.items = [...(join ? [join] : joined), ...(label ? [label] : []), ...extra];
  return { fill: null, under: [] };
}

// Its stretch -----------------------------------------------------------------------------------------

// It spans from one page point to another: of its objects, or the page
export function setStretch(c, p, q, find) {
  const { from } = c, on = from.on.map(find).filter(Boolean);
  if (!on.length) { Object.assign(from, { on: [], at: null, seen: stretchOf(p, q) }); return; }
  const m = ownMatrix(together(on)), back = invert(m), ends = m[0] * m[3] - m[1] * m[2] < 0 ? [q, p] : [p, q];   // (sourceEnd)
  from.at = { k: "stretch", p: apply(back, ...ends[0]).map(fine), q: apply(back, ...ends[1]).map(fine) };
}
// The two ends of what it spans on the page, along the side its bracket's on; and making that side a stretch's
export function spanOf(g, find) {
  const p = places(g, find);
  return { ends: endsOf(p.span, p.sides.from), side: p.sides.from, p };
}
export function asStretch(g, find) {
  const c = g.callout, { ends, side, p } = spanOf(g, find);
  if (p.span.h < 1e-6 && side % 2 === 0) return ends;
  setStretch(c, ...ends, find);
  // (its own sides now: the one out the same way)
  const out = geo.faceOf(p.span, side), now = dot(geo.faceOf(stretchOf(...ends), 0), out) > 0 ? 0 : 2;
  if (Number.isInteger(c.bracket.side)) c.bracket.side = now;
  c.sides = { ...c.sides, from: now };
  return ends;
}
// Its tip's place along its side, or that of the one at the other end (end: to), from the left or the top of the page to the
// other, as the panel says it; and set there (null: the middle again)
const backwards = (b) => b.dir[0] < -1e-6 || (Math.abs(b.dir[0]) <= 1e-6 && b.dir[1] < 0);
export const tipShare = (b) => (backwards(b) ? 1 - b.share : b.share);
export function setTip(g, end, share, find) {
  const p = places(g, find), k = g.callout.bracket, b = p[end], to = end === "to" ? (k.to ||= {}) : k;
  if (share === null) { delete to.tip; return; }
  const own = backwards(b) ? 1 - share : share;
  to.tip = Math.round((end === "from" && p.turned ? 1 - own : own) * 1e5) / 1e5;
}
// Moved by d while what it spans stays: a stretch with it, else further out from the object, and along
function shiftBracket(g, d, find) {
  const c = g.callout, { ends, side, p } = spanOf(g, find);
  if (p.span.h < 1e-6 && side % 2 === 0) { setStretch(c, add(ends[0], d), add(ends[1], d), find); return; }
  const n = geo.faceOf(p.span, side), dir = alongOf(p.span, side), along = dot(d, dir), k = c.bracket;
  k.gap = round((k.gap ?? 2) + dot(d, n));
  if (Math.abs(along) < 0.01) return;
  const [a, b] = asStretch(g, find);
  setStretch(c, add(a, dir, along), add(b, dir, along), find);
}

// Making one ------------------------------------------------------------------------------------------

// from: {on, at} or {on: [], seen}; to: {on}, {frame, rot}, {at: a page point} or {} for nowhere, with side: the one it's
// on, by hand, and label: a text box for its label, or a function of the callout that gives one (hold: it stays where that
// puts it). look: lookOf another
export function newBracket(from, to, look) {
  const { bracket: k, kind, label: labelled, ...rest } = look, { side, label, at, hold, ...where } = to, there = !!(where.on || where.frame);   // eslint-disable-line no-unused-vars
  // (with nowhere to go, nothing goes on from its tip; a flare to a place goes to an empty frame round that)
  const go = there || at || (label && k.go === "line") ? k.go || "none" : "none", [w, h] = go === "flare" ? NEW_FRAME : [0, 0];
  const g = newCallout({ from, to: there ? where : { frame: at ? [at[0] - w / 2, at[1] - h / 2, w, h] : [0, 0, 0, 0] }, kind: "flare" }, rest), c = g.callout;
  Object.assign(c, { kind: "bracket", bracket: { shape: "square", ...clone(k), go, ...(Number.isInteger(side) ? { side } : {}) } });
  c.from.mark = "none";
  delete c.from.legs;
  delete c.from.gap;
  if (go !== "flare") noFlare(c);
  Object.assign(c.to, clone(look.leads || {}));
  if (label) {
    c.label = hold ? { hold: true } : {};
    g.items.push(Object.assign(typeof label === "function" ? label(g) : label, { part: "label" }));
  }
  return g;
}
// The key of one that flared, for a line or nothing: the frame's kept for when it does again
function noFlare(c) {
  const { on, frame, rot, ...to } = c.to;
  c.framed = { ...to, frame, rot };
  c.to = { on, frame: on.length ? frame : [frame[0] + frame[2] / 2, frame[1] + frame[3] / 2, 0, 0], rot: 0, show: false, margin: [0, 0, 0, 0] };
}
// What goes on from its tip: none, line or flare
export function setGo(g, go, find) {
  const c = g.callout, k = c.bracket, was = k.go || "none", host = hostOf(places(g, find));
  if (go === was) return;
  k.go = go;
  delete c.side;
  if (was === "flare") noFlare(c);
  if (go === "flare") {
    const { on } = c.to, [w, h] = NEW_FRAME, mid = add(host.tip, host.n, 24 + (Math.abs(host.n[0]) * w + Math.abs(host.n[1]) * h) / 2), old = c.framed || clone(PLAIN.to), empty = old.frame && old.frame[2] > 1 && !on.length;
    c.to = { r: PLAIN.to.r, margin: Array(4).fill(PLAIN.to.margin), ...old, on, frame: empty ? old.frame : [mid[0] - w / 2, mid[1] - h / 2, w, h], rot: empty ? old.rot || 0 : 0 };
    if (!Array.isArray(c.to.margin)) c.to.margin = Array(4).fill(c.to.margin ?? PLAIN.to.margin);
    for (const x of ["gap", "near", ...(on.length ? ["hand"] : [])]) delete c.to[x];
    if (k.where && k.where !== "from") c.to.show = false; else delete c.to.show;
    delete c.framed;
  } else if (go === "line" && !c.to.on.length && !partOf(g, "label")) {   // (to a place out from the tip)
    c.to.frame = [...add(host.tip, host.n, STEM), 0, 0].map(round);
  }
}
// It goes to nothing any more: on what it spans, on the side it's on, its line or flare to where that was
export function letGo(g, find) {
  const c = g.callout, k = c.bracket, p = places(g, find), last = partOf(g, "line1")?.points.at(-1);
  k.side ??= p.sides.from;
  delete k.where;
  delete k.to;
  c.to.on = [];
  for (const x of ["spot", "place", "words", "hand"]) delete c.to[x];
  if (k.go === "flare") delete c.to.show;
  else if (k.go === "line" && last) Object.assign(c.to, { frame: [...last, 0, 0], rot: 0 });
}
// Which end its bracket's on: from, to or both. On a flare's frame, it's in the frame's place
export function setWhere(g, where, find) {
  const c = g.callout, k = c.bracket;
  if (where === "from") delete k.where; else k.where = where;
  if (k.go === "flare") { if (where === "from") delete c.to.show; else c.to.show = false; }
  else if (where !== "from" && !c.to.on.length) {   // (at a place, or its label: a stretch as long as what it spans, facing it)
    const { from: b } = places({ ...g, callout: { ...c, bracket: { ...k, where: undefined } } }, find), [x, y] = c.to.frame, w = b.long, up = Math.abs(b.n[1]) > Math.abs(b.n[0]);
    if (c.to.frame[2] < 1 && c.to.frame[3] < 1) c.to.frame = (up ? [x - w / 2, y, w, 0.01] : [x, y - w / 2, 0.01, w]).map(round);
  }
  delete c.side;
}

// Its look --------------------------------------------------------------------------------------------

const LEADS = ["angle", "stub", "bow"];
// look: what a flare's would be (callout.lookOf)
export function bracketLook(g, look) {
  const { bracket: k, framed, to, lines, kept = {} } = g.callout, label = partOf(g, "label"), was = k.go === "flare" ? null : framed || PLAIN.to;
  if (label) look.parts.label = labelLook(label); else if (kept.label) look.parts.label = clone(kept.label);
  if (was) {
    const { frame, rot, on, hand, copy, margin, show, ...rest } = clone(was);   // eslint-disable-line no-unused-vars
    look.to = { ...rest, margin: Array.isArray(margin) ? margin[0] : margin ?? PLAIN.to.margin };
  } else delete look.to.show;
  const leads = k.go === "flare" ? {} : { ...(to.gap !== undefined ? { gap: to.gap } : {}), ...(to.near ? { near: true } : {}) };
  return { ...look, kind: "bracket", from: { mark: "none" }, leads, label: !!label,
    bracket: { go: k.go || "none", ...Object.fromEntries(KEYS.filter((x) => k[x] !== undefined && !(x === "gap" && !(k[x] >= 0 && k[x] <= LOOSE))).map((x) => [x, k[x]])) },
    lines: { ...look.lines, ...Object.fromEntries(LEADS.filter((x) => Number.isFinite(lines[x])).map((x) => [x, lines[x]])) }, join: { ...look.join, fuse: joinOf(g) ? !!joinOf(g).fuse : kept.join?.fuse ?? true } };
}
// Another bracket's look on it: its shape, its lines and its letters. Where it is, and what goes on from its tip, stay
export function wearBracket(g, look) {
  const c = g.callout, l = clone(look), k = c.bracket, label = partOf(g, "label");
  for (const x of ["shape", "depth", "curve", "wide"]) if (l.bracket[x] === undefined) delete k[x]; else k[x] = l.bracket[x];
  const { margin, show, ...to } = l.to;   // eslint-disable-line no-unused-vars
  if (k.go === "flare") Object.assign(c.to, to, c.to.hand || c.to.show === false ? {} : { margin: Array(4).fill(margin ?? PLAIN.to.margin) });
  c.lines = { ...l.lines, ...Object.fromEntries(["leave", "land", "lean", "way", "shift"].filter((x) => c.lines[x] !== undefined).map((x) => [x, c.lines[x]])) };
  c.area = l.area;
  if (label && l.parts.label) dressLabel(label, l.parts.label);
  c.kept = { ...l.parts, join: l.join };
  c.set = "look";
  g.items = g.items.flatMap((it) => (it.part === "join" ? it.items : [it])).filter((it) => !it.part || it.part === "label");
}

// Its label -------------------------------------------------------------------------------------------

// A text box for it, ready to type in, at its tip, or at a place. (Its words are centred on that, or start from it where
// it's beside)
export function newLabel(g, find, look, text = {}, words = "", at = null) {
  const host = hostOf(places(g, find)), it = labelAt(at || add(host.tip, host.n, 4), { c: host.tip }, look, text, words), across = Math.abs(host.n[0]) > Math.abs(host.n[1]);
  it.text.paragraphs[0].align = !across ? "ctr" : host.n[0] > 0 ? "l" : "r";
  return it;
}

// Other kinds -----------------------------------------------------------------------------------------

// Another kind's key and objects made a bracket's, before it's drawn; gives what it did, in words. A point becomes a
// stretch, square to where it goes; a leader's line goes on from the tip, a flare's lines too
export function toBracket(g, was, items, find, look, end) {
  const c = g.callout, { from, to } = c, before = c.braced, leader = was === "leader";
  for (const x of ["mark", "legs", "shape", "own", "gap"]) delete from[x];
  from.mark = "none";
  c.bracket = { ...clone(before?.bracket || look.bracket), go: leader ? "line" : "flare" };
  for (const x of ["side", "where"]) if (!before) delete c.bracket[x];
  if (before?.at && JSON.stringify(from.at) === JSON.stringify(before.point)) from.at = before.at;
  else if (before?.seen && !from.on.length && end.k === "point") from.seen = { ...before.seen, c: end.c };
  else if (end.k === "point") {
    const [x, y, w, h] = to.frame, d = [x + w / 2 - end.c[0], y + h / 2 - end.c[1]], u = Math.abs(d[0]) >= Math.abs(d[1]) ? [0, NEW_SPAN / 2] : [NEW_SPAN / 2, 0];
    setStretch(c, sub(end.c, u), add(end.c, u), find);
  }
  delete c.braced;
  for (const x of ["leave", "land"]) delete c.lines[x];
  delete c.side;
  if (!leader) { delete to.copy; delete to.like; return "A bracket is where the lines started"; }
  const line = partOf(g, "line1") || c.kept?.line1 || {};   // (the arrowhead pointed at what it spans now)
  (c.kept ||= {}).ends = { arrow_start: clone(line.arrow_start || null), arrow_end: clone(line.arrow_end || null) };
  for (const it of [partOf(g, "line1"), c.kept.line1]) if (it) it.arrow_start = it.arrow_end = null;
  if (to.label) { c.label = { hold: true }; delete to.label; delete to.words; }
  return "A bracket is where the line pointed: drag its ends along what it spans";
}
// A bracket made ready to be another kind: its stretch the point in the middle of that, its label a leader's own, or an
// object by itself
export function fromBracket(g, kind, items, find) {
  const c = g.callout, { from, to } = c, p = places(g, find), kept = { bracket: clone(c.bracket) }, stretch = p.end.k === "box" && p.end.h < 1e-6;
  if (stretch) {
    const on = from.on.map(find).filter(Boolean);
    if (on.length) Object.assign(kept, { at: from.at, point: from.at = { k: "point", p: apply(invert(ownMatrix(together(on))), ...p.end.c).map(fine) } });
    else { kept.seen = from.seen; from.seen = geo.point(...p.end.c); }
    if (on.length > 1) from.on = [on.reduce((a, b) => (dist(endOf(a).c, p.end.c) <= dist(endOf(b).c, p.end.c) ? a : b)).id];
    if (on.length > 1) from.at = null;
  }
  const label = p.label, look = clone(lineLook(partOf(g, "line1") || partOf(g, "brace1") || partOf(g, "brace2")));
  (c.kept ||= {}).line1 = { ...look, ...clone(kind === "leader" ? c.kept.ends || {} : {}) };
  g.items = g.items.flatMap((it) => (it.part === "join" ? it.items : [it])).filter((it) => !["brace1", "brace2"].includes(it.part));
  if (kind === "leader") {
    if (c.bracket.go === "flare") noFlare(c);
    const l1 = partOf(g, "line1");
    if (l1 && c.kept.ends) Object.assign(l1, clone(c.kept.ends));
    delete c.kept.ends;
    if (to.on.length && label) labelOut2(g, items);
    else if (label) Object.assign(c.to, { label: true, frame: boxFrame(label), rot: label.type === "group" ? 0 : label.rot || 0 });
    else if (!to.on.length && c.bracket.go === "none") c.to.frame = [...add(hostOf(p).tip, hostOf(p).n, STEM), 0, 0].map(round);
  } else {
    if (label) { const out = labelOut2(g, items); if (!c.to.on.length && c.bracket.go !== "flare") c.to.on = [out.id]; }
    setGo(g, "flare", find);
    delete c.to.show;
  }
  for (const x of ["bracket", "label", "sides", "side", "way"]) delete c[x];
  for (const x of ["leave", "land"]) delete c.lines[x];
  c.braced = kept;
  return kind === "leader" ? `The line points at ${stretch ? "the middle of " : ""}what the bracket spanned` : `The lines start from ${stretch ? "the middle of " : ""}what the bracket spanned`;
}
function labelOut2(g, items) {
  const { to } = g.callout, on = to.on, it = labelOut(g, items);
  to.on = on;
  return it;
}
// What it opens towards made its label: words, in a box or not
export function towardsIn(g, items, find) {
  const c = g.callout, k = c.bracket, side = places(g, find).sides.from, it = labelIn(g, items);
  if (!it) return null;
  for (const x of ["label", "words", "place", "spot", "hand"]) delete c.to[x];
  delete k.where;
  delete k.to;
  delete c.sides?.to;
  k.side ??= side;
  c.label = { hold: true };
  return it;
}
// Its label out of it, an object by itself
export function letLabelGo(g, items) {
  const it = labelOut2(g, items);
  delete g.callout.label;
  return it;
}

// Brackets drawn by hand ------------------------------------------------------------------------------

const BESIDE = 20, ROW = 12;     // a bracket this near an object spans that; this near each of a row, all of those (pt)
const TIP = 15;                  // text this near its tip is its label
const SAME = 0.05;               // how far off the one drawn new may be (pt)
const STARTS = 1.6;              // a line drawn from this near its tip goes on from it, and may be this far off (pt)
export const isBracketShape = (it) => it.type === "shape" && ["leftBracket", "rightBracket", "leftBrace", "rightBrace"].includes(it.geom) && !!it.stroke && !(it.fill && (it.fill.opacity ?? 1) > 0) && !hasWords(it) && !it.arrow_start && !it.arrow_end;

// What a stretch from p to q goes along: {on: ids, at, side, gap}. n: the way out from that (none: either). items: the
// page's objects; not: ids of ones left out. ⌘ in the tool leaves it out
export function alongside(items, p, q, n = null, not = new Set()) {
  const dir = [q[0] - p[0], q[1] - p[1]].map((v) => v / (dist(p, q) || 1)), mid = [(p[0] + q[0]) / 2, (p[1] + q[1]) / 2], long = dist(p, q);
  const things = leaves(items).filter(({ it }) => !not.has(it.id) && it.geom !== "region" && !isBracketShape(it) && it.type !== "bracket" && it.type !== "scalebar" && !it.panel_label && !onlyWords(it) && !(it.type === "shape" && !it.fill && !it.stroke))
    .map(({ it }) => ({ it, e: endOf(it) })).filter(({ e }) => e);
  const span = (e) => { const c = dot(sub(e.c, mid), dir); return [c - reachOf(e, dir.map((v) => -v)), c + reachOf(e, dir)]; }, half = long / 2;
  const outs = n ? [n] : [[dir[1], -dir[0]], [-dir[1], dir[0]]];
  const off = (e, o) => dot(mid, o) - geo.frontOf(e, o);   // (how far off its front the stretch is)
  // A row of them, each wholly beside it
  for (const o of outs) {
    const row = things.filter(({ e }) => { const [a, b] = span(e), d = off(e, o); return a > -half - 2 && b < half + 2 && d > -3 && d < ROW && b - a > 0.5; });
    if (row.length < 2) continue;
    const ends = row.map(({ e }) => span(e)), a = Math.min(...ends.map((v) => v[0])), b = Math.max(...ends.map((v) => v[1]));
    if (b - a > 0.6 * long) return seatOn(row.map((x) => x.it), p, q, o, n);
  }
  // Else the nearest, the top one of those it's over
  let best = null;
  for (const o of outs) for (const { it, e } of things) {
    const [a, b] = span(e), over = Math.min(b, half) - Math.max(a, -half);
    if (over < 0.5 * long) continue;
    const d = Math.max(geo.outBy(e, n ? add(mid, o, -1) : mid), 0);
    if (d <= BESIDE && (!best || d < best.d - 1e-6 || (d < best.d + 1e-6 && !(best.d > 0)))) best = { it, d, o };
  }
  return best ? seatOn([best.it], p, q, best.o, n) : null;
}
// All of a side of some objects, where the stretch is as long as that, else a stretch of them
function seatOn(on, p, q, o, n) {
  const e = endOf(together(on)), ids = on.map((it) => it.id);
  for (let side = 0; e.k === "box" && side < 4; side++) {
    if (dot(geo.faceOf(e, side), o) < 1 - 1e-9) continue;
    const ends = endsOf(e, side), gap = dot(sub(p, ends[0]), o);
    const near = (a, b) => dist(add(a, o, gap), b) < 0.03;
    if ((near(ends[0], p) && near(ends[1], q)) || (near(ends[0], q) && near(ends[1], p))) return { on: ids, at: null, side, gap: n ? gap : null };
  }
  const c = { from: { on: ids, at: null } };
  setStretch(c, ...inOrder(p, q), (id) => on.find((it) => it.id === id));
  return { on: ids, at: c.from.at, side: null, gap: 0 };
}
// One's two ends, the way out and the look of its bracket
function readShape(it) {
  const [, , w, h] = it.frame, left = it.geom.startsWith("left"), curly = it.geom.endsWith("Brace"), m = frameMatrix(it.frame, it.rot || 0, it.flip_h, it.flip_v);
  const x0 = left ? w : 0, ends = [apply(m, x0, 0), apply(m, x0, h)], c = [(ends[0][0] + ends[1][0]) / 2, (ends[0][1] + ends[1][1]) / 2], far = apply(m, left ? 0 : w, h / 2), n = sub(far, c).map((v) => v / (dist(far, c) || 1));
  const ss = Math.min(w, h), a = curly ? it.adj?.adj1 ?? 0.08333 : it.adj?.adj ?? 0.08333, share = curly ? Math.min(Math.max(it.adj?.adj2 ?? 0.5, 0), 1) : 0.5;
  const curve = Math.min(Math.max(a, 0) * ss, curly ? (Math.min(share, 1 - share) * h) / 2 : h / 2), [p, q] = inOrder(...ends);
  const tip = p === ends[0] ? share : 1 - share, look = { shape: curly ? "brace" : curve > 0.4 * h ? "round" : "square", depth: round(w), curve: round(curve) };
  return { p, q, n, tip: Math.abs(tip - 0.5) > 1e-6 ? tip : null, look, on: outline(left ? { ...it, geom: `right${it.geom.slice(4)}`, flip_h: !it.flip_h } : it) };
}
// Text as a bracket's label: which of the two the callout takes the place of, so that neither goes under or over
// something it wasn't; null where it can't be one: in another group, or in a box that isn't chosen, which wouldn't go with it
function labelPlace(all, it, label, letters, words, box = null) {
  const list = box ? all.filter((x) => x !== box) : all;
  const [i, j] = [list.indexOf(it), list.indexOf(label)], meets = (a, b) => a[0] < b[2] && b[0] < a[2] && a[1] < b[3] && b[1] < a[3];
  if (i < 0 || j < 0 || list.some((x) => boxes(x, label, letters))) return null;
  // (what's drawn of each: a text box is bigger than its words)
  const boxed = (x) => {
    if (!onlyWords(x)) return itemBBox(x);
    const e = lettersOf(x, words?.(x.id)), [a, b] = [reachOf(e, [1, 0]), reachOf(e, [0, 1])];
    return [e.c[0] - a, e.c[1] - b, e.c[0] + a, e.c[1] + b];
  };
  const between = list.slice(Math.min(i, j) + 1, Math.max(i, j)).filter((x) => !x.hidden).map(boxed), over = (x) => between.some((b) => meets(b, boxed(x)));
  if (box) {   // (nothing between it and its words: they're made one)
    const [m, n] = [all.indexOf(box), all.indexOf(label)];
    if (m > n || all.slice(m + 1, n).some((x) => !x.hidden && x !== it && meets(boxed(x), boxed(box))) || over(box)) return null;
  }
  return !over(label) ? it : !over(it) ? label : null;
}
// Whether one object is a box round another's letters
const boxes = (x, label, letters) => x !== label && x.type === "shape" && x.geom !== "region" && !x.hidden && !isBracketShape(x) && (!!x.fill || !!x.stroke)
  && geo.outBy(endOf(x), letters.c) < 0 && x.frame[2] * x.frame[3] < 9 * Math.max(letters.w * letters.h, 1);
// Every bracket and brace drawn by hand among objects, but what other callouts found start from or go to (not): as
// adoptFlares gives a flare, with `bracket`: the shape itself, which stays what's drawn. Text chosen with it at its tip
// becomes its label, with the box it's in if that's chosen too or they're a group. stems: leaders found that point at one
// (calloutleader.adoptLeaders), each the line that goes on from its tip if it starts there
export function adoptBrackets(items, ids, not = new Set(), words = null, stems = []) {
  const picked = ({ it, groups }) => ids.has(it.id) || groups.some((g) => ids.has(g.id)), chosen = leaves(items).filter(picked), whole = wholes(items).filter(picked), found = [], taken = new Set(not);
  for (const { it, list } of chosen) {
    if (!isBracketShape(it) || taken.has(it.id) || it.locked) continue;
    const { p, q, n, tip, look, on } = readShape(it);
    const seat = alongside(items, p, q, n, new Set([it.id])) || { on: [], at: null, side: null, gap: 0, seen: stretchOf(p, q) };
    const side = seat.side ?? (dot(geo.faceOf(stretchOf(p, q), 0), n) > 0 ? 0 : 2), mirrored = turned(items, seat);
    const f = { spec: { kind: "bracket", from: { on: seat.on, at: seat.at, ...(seat.seen ? { seen: seat.seen } : {}) }, to: { side } }, uses: new Set([it.id]), list, before: it, set: {}, inside: [], area: null, bracket: it,
      more: { gap: round(seat.gap), ...(tip !== null ? { tip: mirrored ? 1 - tip : tip } : {}) },
      look: { bracket: { ...look, go: "none" }, from: { mark: "none" }, to: clone(PLAIN.to), lines: { shape: "straight", run: "near" }, area: {}, parts: { brace1: looks(it) }, join: { fuse: true } } };
    // (drawn, it has to be where it is)
    const now = drawCopy(bracketFrom({ ...f, bracket: clone(it) }), items, words).parts.find((x) => x.part === "brace1"), a = geo.samples(on, 16), b = now && geo.samples(outline(now), 16);
    const same = (v) => v.every((x, i) => dist(x, a[i]) < SAME);
    if (!b || b.length !== a.length || !(same(b) || same([...b].reverse()))) continue;
    const at = brace(stretchOf(p, q), dot(geo.faceOf(stretchOf(p, q), 0), n) > 0 ? 0 : 2, { ...look, gap: 0, tip: tip ?? 0.5 }), before = JSON.stringify(f.more);
    // The line from its tip, which moves along to where that starts
    for (const l of stems) {
      if (l.spec.from.on[0] !== it.id || l.list !== list || f.stem) continue;
      const start = l.pts[0], dir = [q[0] - p[0], q[1] - p[1]].map((v) => v / dist(p, q)), along = dot(sub(start, at.tip), dir), share = tip === null ? 0.5 + along / dist(p, q) : tip;
      if (dist(start, at.tip) > STARTS + (tip === null && look.shape === "square" ? 0.4 * dist(p, q) : 0) || Math.abs(dot(sub(start, at.tip), n)) > STARTS) continue;
      const near = Math.abs(share - (tip ?? 0.5)) * dist(p, q) > 0.05 ? { tip: mirrored ? 1 - share : share } : {};
      Object.assign(f, { stem: l, more: { ...f.more, ...near } });
      const line = drawCopy(bracketFrom({ ...f, bracket: clone(it) }), items, words).parts.find((x) => x.part === "line1"), pts = line && lineSamples(line);
      if (pts && dist(pts.at(-1), l.pts.at(-1)) < 0.1 && pts.every((v) => Math.min(...l.pts.slice(1).map((b, i) => distToSegment(v, l.pts[i], b))) < STARTS)) f.uses = new Set([it.id, ...l.uses]);
      else { delete f.stem; f.more = JSON.parse(before); }
    }
    const ends = f.stem ? f.stem.spec.to.on || [] : null;
    const label = whole.filter((x) => x.it !== it && !taken.has(x.it.id) && isLabel(x.it) && !x.it.locked && !x.it.panel_label && !isBracketShape(x.it)).map((x) => ({ it: x.it, list: x.list, e: lettersOf(x.it, words?.(x.it.id)) }))
      .map((x) => ({ ...x, d: Math.max(geo.outBy(x.e, at.tip), 0) })).filter((x) => (ends ? ends.includes(x.it.id) : x.d <= TIP && dot(sub(x.e.c, at.tip), n) > 0)).sort((x, y) => x.d - y.d)[0];
    const round1 = label && label.list === list ? list.filter((x) => boxes(x, label.it, label.e)) : [], box = round1.length === 1 && ids.has(round1[0].id) && !hasWords(round1[0]) && !round1[0].locked && !f.spec.from.on.includes(round1[0].id) && !taken.has(round1[0].id) ? round1[0] : null;
    const seatOf = label && label.list === list && !(f.stem?.spec.to.spot) ? labelPlace(list, it, label.it, label.e, words, box) : null;
    if (seatOf) { Object.assign(f, { label: label.it, box, before: seatOf }); for (const x of [label.it, box]) if (x) { f.uses.add(x.id); taken.add(x.id); } }
    // (words in a box at its tip: what it opens towards)
    else if (!f.stem) {
      const boxed = [...listed(items)].map(([x]) => x).filter((x) => ids.has(x.id) && x !== it && x.id !== label?.it.id && !x.locked && !isBracketShape(x) && boxOfWords(x) && !f.spec.from.on.includes(x.id)).map((x) => ({ x, d: Math.max(geo.outBy(endOf(x), at.tip), 0), c: endOf(x).c }))
        .filter((v) => v.d <= TIP && dot(sub(v.c, at.tip), n) > 0).sort((x, y) => x.d - y.d)[0]?.x;
      if (boxed) f.spec.to.on = [boxed.id];
    }
    taken.add(it.id);
    found.push(f);
  }
  return found;
}
// Words in a box: a group of nothing but that, or a shape with words in it
const boxOfWords = (x) => isBoxed(x) || (isLabel(x) && !onlyWords(x));
function turned(items, { on, at }) {
  if (at?.k !== "stretch" || on.length !== 1) return false;
  const m = ownMatrix(leaves(items).find(({ it }) => it.id === on[0]).it);
  return m[0] * m[3] - m[1] * m[2] < 0;
}
// One of those as a callout, ready to be drawn. items: the page's, where lines attached to a place on the bracket let
// go of it if it was mirrored (its places are the other way about now)
export function bracketFrom(f, items = []) {
  const { stem } = f, look = clone(f.look), it = f.bracket;
  if (stem) { look.bracket.go = "line"; look.lines = { ...clone(stem.look.lines), ...stem.set }; look.parts.line1 = clone(stem.look.parts.line1); }
  const g = newBracket(f.spec.from, { ...f.spec.to, ...(stem ? clone(stem.spec.to) : {}) }, look);
  if (stem) { Object.assign(g.callout.lines, stem.set); Object.assign(g.callout.to, clone(stem.leader)); }
  if (it.flip_h || it.flip_v || it.geom.startsWith("left")) for (const [line] of listed(items)) for (const k of ["start_link", "end_link"]) if (line[k]?.item === it.id) delete line[k];
  Object.assign(g.callout.bracket, f.more);
  delete g.callout.kept.brace1;
  g.items = [Object.assign(f.bracket, { part: "brace1" })];
  if (f.label) {
    delete f.label.attach;
    const label = f.box ? { id: uid("it"), type: "group", name: "Label", items: [f.box, f.label] } : f.label;
    g.items.push(Object.assign(label, { part: "label" }));
    g.callout.label = { hold: true };
    if (stem) g.callout.to.on = [];
  }
  return g;
}
