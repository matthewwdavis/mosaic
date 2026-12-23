// Leader callouts (kind "leader", callout.js): their labels, made with the tool or taken in from the page, and arrows
// drawn by hand taken over as leaders (Make Callout).
import { apply, clone, frameMatrix, lineSamples, uid } from "./util.js";
import * as geo from "./calloutgeom.js";
import { BOW, bowAt, curve, pullOf, outlineAt, placeNear, wordsEnd } from "./calloutlead.js";
import { drawCopy, dressLabel, endOf, hasWords, isCallout, newCallout, onlyWords, partOf, placeOnItem, roomIn } from "./callout.js";
import { leaves } from "./calloutadopt.js";

const dist = (a, b) => Math.hypot(a[0] - b[0], a[1] - b[1]), dot = (a, b) => a[0] * b[0] + a[1] * b[1];
const round = (v, k = 1e4) => Math.round(v * k) / k || 0;

// Its label -------------------------------------------------------------------------------------------

// A text box ready to type in, for a leader from `end` whose line ends at p: beside p, further from where it points.
// look: the last leader's (callout.lookOf); text: the font and size new text has
export function labelAt(p, end, look, text = {}, words = "") {
  const run = { font: text.font || "Helvetica", size: text.size || 6, bold: false, italic: false, color: "#000000", kern: true, ...clone(look?.parts?.label?.text?.run || {}), t: words };
  const [w, h] = [10, run.size * 1.2], d = [p[0] - end.c[0], p[1] - end.c[1]], beside = Math.abs(d[0]) >= Math.abs(d[1]);
  const frame = beside ? [d[0] >= 0 ? p[0] : p[0] - w, p[1] - h / 2, w, h] : [p[0] - w / 2, d[1] >= 0 ? p[1] : p[1] - h, w, h];
  const it = { id: uid("it"), type: "shape", geom: "rect", name: "Label", textbox: true, stroke: null, fill: null, rot: 0, frame: frame.map((v) => round(v)),
    text: { paragraphs: [{ align: "l", runs: [run] }], insets: [0, 0, 0, 0], wrap: false, anchor: "t", autofit: "shape" } };
  if (look?.parts?.label) dressLabel(it, look.parts.label);
  it.text.paragraphs[0].align = beside ? (d[0] >= 0 ? "l" : "r") : "ctr";
  if (it.stroke || it.fill || it.outline) it.text.insets = [3, 1.5, 3, 1.5];
  return it;
}
const listOf = (items, it) => (items.includes(it) ? items : items.map((g) => (g.type === "group" ? listOf(g.items, it) : null)).find(Boolean) || null);
const holds = (it, id) => it.id === id || (it.type === "group" && it.items.some((k) => holds(k, id)));
// Its own label out of it, as an object of its own over it that the line goes to; and one it goes to into it
export function labelOut(g, items) {
  const { to } = g.callout, label = partOf(g, "label");
  if (!label) return null;
  g.items.splice(g.items.indexOf(label), 1);
  delete label.part;
  const list = listOf(items, g);
  list.splice(list.indexOf(g) + 1, 0, label);
  delete to.label;
  to.on = [label.id];
  return label;
}
export function labelIn(g, items) {
  const { to } = g.callout, label = [...leaves(items)].find(({ it }) => it.id === to.on[0]);
  if (!label || !mayTakeIn(label.it)) return null;
  label.list.splice(label.list.indexOf(label.it), 1);
  delete label.it.attach;
  g.items.push(Object.assign(label.it, { part: "label" }));
  Object.assign(to, { on: [], label: true });
  return label.it;
}
export const mayTakeIn = (it) => it?.type === "shape" && !it.locked && !it.panel_label && hasWords(it);
// Among several objects, the one that's a leader's label: text, on its own or in a shape. {label, target}, or null
export function labelAndTarget(items) {
  if (items.length !== 2) return null;
  const text = items.filter((it) => it.type === "shape" && it.geom !== "region" && hasWords(it));
  if (text.length !== 1) return null;
  return { label: text[0], target: items.find((it) => it !== text[0]) };
}

// Where a line drawn from the label meets a leader's exactly -------------------------------------------

// The end of an object a line would go to, as a leader measures it (callout.labelEnd)
const endFor = (it, words) => (onlyWords(it) ? wordsEnd(geo.box(it.frame, 0, it.rot || 0), words?.(it.id) || roomIn(it)) : endOf(it));
const offTo = (e, p) => (geo.outBy(e, p) <= 0 ? 0 : dist(p, outlineAt(e, ...placeNear(e, p)).p));

// Arrows drawn by hand ----------------------------------------------------------------------------------

const REACH = 8;        // an arrow's tail this near an object comes from it (pt)
const POINTS_AT = 8;    // its head this near one points at it
const FITS = 0.6;       // how far off a leader's curve may be from the one drawn (pt)

// An arc shape's path: points along it, from its start
function arcTurn(it) {
  const [, , w, h] = it.frame, rad = (d) => (d * Math.PI) / 180, on = (d) => Math.atan2((w / 2) * Math.sin(rad(d)), (h / 2) * Math.cos(rad(d)));
  const turn = 2 * Math.PI, a = on(it.adj?.adj1 ?? 270);
  return { a, sweep: (((on(it.adj?.adj2 ?? 0) - a) % turn) + turn) % turn };
}
function arcPoints(it, n = 64) {
  const [, , w, h] = it.frame, { a, sweep } = arcTurn(it), m = frameMatrix(it.frame, it.rot || 0, it.flip_h, it.flip_v);
  return Array.from({ length: n + 1 }, (_, i) => apply(m, w / 2 + (w / 2) * Math.cos(a + (sweep * i) / n), h / 2 + (h / 2) * Math.sin(a + (sweep * i) / n)));
}
// A line's or an open arc's points, or null for anything else
export function pathOf(it) {
  if (it.type === "shape" && it.geom === "arc" && it.stroke && !it.fill && !hasWords(it)) return arcPoints(it);
  return it.type === "line" && it.stroke && it.points.length >= 2 && !it.zoomline ? lineSamples(it) : null;
}
const farOff = (pts, path) => Math.max(...pts.map((p) => Math.min(...path.slice(1).map((q, i) => { const [a, b] = [path[i], q], d = [b[0] - a[0], b[1] - a[1]], t = Math.min(Math.max(dot([p[0] - a[0], p[1] - a[1]], d) / (dot(d, d) || 1), 0), 1); return dist(p, [a[0] + t * d[0], a[1] + t * d[1]]); }))));

// How a leader's line goes to be the same as one drawn: {shape, ...}, or null if none is. pts: from the point on
function wayOf(pts, it, n) {
  const [a, b] = [pts[0], pts.at(-1)], along = [a, b];
  if (farOff(pts, along) < 0.05) return { shape: "straight" };
  if (it.type === "line" && it.curve !== "smooth" && it.points.length === 3 && n) {   // (an elbow straight out of the label)
    const knee = pts[1], d = [knee[0] - b[0], knee[1] - b[1]], stub = dot(d, n);
    return stub > 0 && dist(d, [n[0] * stub, n[1] * stub]) < 0.1 ? { shape: "bent", stub: round(stub) } : null;
  }
  if (dist(a, b) < 1) return null;
  // The curve whose middle is where the drawn one's is, then the nearest to it round about
  const off = (l) => farOff(pts, geo.samples([["M", ...a], curve(a, b, l)], 40));
  let len = 0, best, at;
  const steps = pts.slice(1).map((p, i) => (len += dist(p, pts[i])));
  if (it.type === "shape") {   // (an ellipse's arc: exactly)
    best = { ...bowAt(a, b, pts[(pts.length - 1) / 2]), pull: pullOf(arcTurn(it).sweep / 2) };
    at = off(best);
  } else {
    best = bowAt(a, b, pts[steps.findIndex((v) => v >= len / 2) + 1]);
    best.pull = pullOf(2 * Math.atan(2 * best.bow));
    at = off(best);
    for (let step = 0.02; step > 1e-5; step /= 2) for (const [db, dl, dp] of [[step, 0, 0], [-step, 0, 0], [0, step, 0], [0, -step, 0], [0, 0, step], [0, 0, -step]]) {
      const l = { ...best, bow: Math.min(Math.max(best.bow + db, 0), BOW), lean: Math.min(Math.max(best.lean + dl, 0.25), 0.75), pull: Math.min(Math.max(best.pull + dp, 0.3), 0.9) }, e = off(l);
      if (e < at) [best, at] = [l, e];
    }
  }
  if (!(at <= FITS)) return null;
  return { shape: "curved", bow: round(best.bow, 1e6), way: best.way, ...(Math.abs(best.lean - 0.5) > 1e-3 ? { lean: round(best.lean, 1e6) } : {}),
    ...(Math.abs(best.pull - pullOf(2 * Math.atan(2 * best.bow))) > 1e-3 ? { pull: round(best.pull, 1e6) } : {}) };
}

// Every arrow or line among objects that a leader can be the same as: as adoptFlares gives a flare, with `leader`: what
// to set on its key. An arrow points with its head; a line without one, away from the text it touches. not: the ids
// of objects taken already; words: where an object's letters are (callout.followCallouts)
export function adoptLeaders(items, ids, not = new Set(), words = null) {
  const all = leaves(items), found = [];
  const things = all.filter(({ it }) => it.type !== "line" && it.geom !== "arc" && it.geom !== "region" && !(it.type === "shape" && !it.fill && !it.stroke && !hasWords(it)));
  for (const { it, list, groups } of all) {
    if (!(ids.has(it.id) || groups.some((g) => ids.has(g.id))) || not.has(it.id) || it.locked) continue;
    let pts = pathOf(it);
    if (!pts || (it.outline?.type && !/^both/.test(it.outline.type))) continue;
    const near = (p, reach, only = () => true) => things.filter((x) => only(x.it)).map((x) => ({ x: x.it, off: offTo(endFor(x.it, words), p) })).filter((v) => v.off <= reach).sort((a, b) => a.off - b.off)[0]?.x || null;
    const heads = [!!it.arrow_start, !!it.arrow_end], text = [pts[0], pts.at(-1)].map((p) => !!near(p, REACH, hasWords));
    if (heads[0] === heads[1] && text[0] === text[1]) continue;   // (nothing says which way it goes)
    const back = heads[0] !== heads[1] ? heads[1] : text[0];
    if (back) pts = [...pts].reverse();
    const [head, tail] = [pts[0], pts.at(-1)], flat = things.filter((x) => geo.outBy(endOf(x.it), head) < 0), under = flat.filter(({ it: x }) => x.type === "picture" || x.type === "symbol").at(-1)?.it || flat.at(-1)?.it || null;

    // Its label: the text its tail is at, else whatever is there; else, on something it's over, that place on it
    const holding = things.filter((x) => geo.outBy(endFor(x.it, words), tail) < -0.05 && !hasWords(x.it)), over = holding.at(-1)?.it || null, level = (x) => things.findIndex((t) => t.it === x);
    // (something put on what's under the tail, such as a photo on a drawing, is what it comes from)
    const on1 = (x, on) => !on || (level(x) > level(on) && geo.outBy(endOf(on), endOf(x).c) < 0);
    // Text beside the whole arrow says what happens along it, and isn't what it comes from
    const alongside = (x) => hasWords(x) && offTo(endFor(x, words), head) < offTo(endFor(x, words), tail) + 2;
    const label = near(tail, REACH, (x) => hasWords(x) && !alongside(x)) || near(tail, REACH, (x) => !alongside(x) && !holding.some((k) => k.it === x) && on1(x, over));
    const target = (under && near(head, POINTS_AT / 2, (x) => x !== label && x !== under && !hasWords(x) && on1(x, under))) || under || near(head, POINTS_AT, (x) => x !== label && !hasWords(x));
    const from = target ? { on: [target.id], at: placeOnItem(target, head) } : { on: [], seen: geo.point(...head) }, tries = [];
    if (label) {   // (straight off its outline there: a place on that, and the gap to it)
      const e = endFor(label, words), place = placeNear(e, tail), q = outlineAt(e, ...place), gap = dist(q.p, tail);
      if (geo.outBy(e, tail) > -0.05 && dist([q.p[0] + q.n[0] * gap, q.p[1] + q.n[1] * gap], tail) < 0.05) tries.push({ n: q.n, to: { on: [label.id] }, leader: { gap: round(gap), place: [place[0], round(place[1], 1e6)] } });
    }
    const on = label || over;
    tries.push(on ? { to: { on: [on.id], spot: placeOnItem(on, tail) } } : { to: { at: tail } });
    const { type, ...outline } = it.outline || {}, ends = back ? [it.arrow_end, it.arrow_start] : [it.arrow_start, it.arrow_end];   // eslint-disable-line no-unused-vars
    const line = { stroke: clone(it.stroke), ...(it.outline ? { outline: clone(outline) } : {}), ...(ends[0] ? { arrow_start: clone(ends[0]) } : {}), ...(ends[1] ? { arrow_end: clone(ends[1]) } : {}), ...(it.shadow ? { shadow: clone(it.shadow) } : {}) };
    for (const { n = null, to, leader = {} } of tries) {
      const lines = wayOf(pts, it, n);
      if (!lines) continue;
      const { way, lean, pull, ...look } = lines;
      const f = { spec: { kind: "leader", from, to }, uses: new Set([it.id]), list, before: it, pts, set: { ...(way ? { way } : {}), ...(lean ? { lean } : {}), ...(pull ? { pull } : {}) }, inside: [], area: null, leader,
        look: { kind: "leader", from: { mark: "none" }, to: {}, lines: look, area: { show: false }, parts: { line1: line }, join: { fuse: true } } };
      // (drawn, it has to be where the arrow is: its ends as they are may put it elsewhere)
      const now = drawCopy(leaderFrom(f), items, words).parts.find((x) => x.part === "line1");
      if (now && farOff(pts, lineSamples(now)) <= FITS + 0.05) { found.push(f); break; }
    }
  }
  return found;
}
// One of those as a callout, ready to be drawn
export function leaderFrom(f) {
  const g = newCallout(f.spec, f.look), c = g.callout;
  Object.assign(c.lines, f.set);
  Object.assign(c.to, clone(f.leader));
  return g;
}

// Other kinds -------------------------------------------------------------------------------------------

const NEW_FRAME = [110, 80];
// A callout's key and objects made ready to be drawn as another kind, between a leader and those with a frame: the
// label is what's framed, or the one object framed what the line goes to. look: the last leader's. Its line's end
// marks are kept while it has none. Gives what it did, in words
export function toLeader(g, items, look, text) {
  const { to, lines } = g.callout, on = to.on.filter((id) => items.some((it) => holds(it, id))), line = look.parts?.line1 || {}, ends = g.callout.kept?.ends || { arrow_start: line.arrow_start || null, arrow_end: line.arrow_end || null };
  for (const k of ["line1", "line2"]) { const it = partOf(g, k); if (it) Object.assign(it, clone(ends)); }
  const open = partOf(g, "open"), look1 = partOf(g, "line1") || open || g.callout.kept?.line1;
  (g.callout.kept ||= {}).line1 = { ...(look1?.stroke ? { stroke: clone(look1.stroke) } : {}), ...(look1?.outline ? { outline: clone(look1.outline) } : {}), ...clone(ends) };
  if (g.callout.kept.line1.outline) delete g.callout.kept.line1.outline.type;
  delete g.callout.kept.ends;
  const [x, y, w, h] = to.frame, mid = [x + w / 2, y + h / 2], frame = clone({ ...to });
  g.callout.framed = frame;   // (its frame, for going back)
  g.callout.to = { on: on.slice(0, 1), frame: to.frame, rot: to.rot || 0, show: false, margin: [0, 0, 0, 0], ...clone(look.to || {}) };
  g.callout.lines = { ...clone(look.lines), ...(lines.shape && lines.shape !== "straight" ? { shape: lines.shape } : {}) };
  g.callout.area = { ...g.callout.area, show: false };
  delete g.callout.side;
  if (on.length) return on.length === 1 ? "The line goes to what was in its frame" : "The line goes to the first of the objects that were in its frame";
  const label = labelAt(mid, { c: mid }, look, text, "Label");
  label.frame = [mid[0] - 10, mid[1] - label.frame[3] / 2, 20, label.frame[3]];
  g.items.push(Object.assign(label, { part: "label" }));
  Object.assign(g.callout.to, { on: [], label: true, frame: [...label.frame], rot: 0 });
  return "Its empty frame is a label now: double-click it to type";
}
export function fromLeader(g, items, look) {
  const c = g.callout, { to, lines } = c, was = c.framed, own = labelOut(g, items), on = c.to.on, [x, y, w, h] = to.frame;
  const line = partOf(g, "line1") || c.kept?.line1 || {};
  (c.kept ||= {}).ends = { arrow_start: clone(line.arrow_start || null), arrow_end: clone(line.arrow_end || null) };
  for (const it of [partOf(g, "line1"), c.kept.line1]) if (it) it.arrow_start = it.arrow_end = null;
  if (c.kept.line1) for (const k of ["arrow_start", "arrow_end"]) delete c.kept.line1[k];
  const plain = was ? { ...was } : { ...clone(look.to), margin: Array(4).fill(look.to?.margin ?? 4) };
  for (const k of ["on", "hand", "copy", ...(was && !on.length ? [] : ["show"])]) delete plain[k];
  const empty = [x + w / 2 - NEW_FRAME[0] / 2, y + h / 2 - NEW_FRAME[1] / 2, ...NEW_FRAME];
  c.to = { ...plain, on, frame: on.length ? [x, y, w, h] : was && !(was.on || []).length ? was.frame : empty, rot: to.rot || 0 };
  c.lines = { shape: lines.shape || "straight", run: "near" };
  c.area = {};
  for (const k of ["framed", "side", "way"]) delete c[k];
  return own ? "The label is an object of its own now, with the frame round it" : on.length ? "The frame goes round what the line went to" : "An empty frame is where the line ended";
}
export const isLabelled = (g) => isCallout(g) && !!partOf(g, "label");
