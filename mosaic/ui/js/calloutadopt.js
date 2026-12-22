// Make Callout on a callout drawn by hand: finds its pieces among the selected objects (a frame, the lines
// that flare to it, the fill between them, white shapes hiding a side of the frame, a frame drawn twice),
// and works out the one callout that looks the same. What it starts from (ticks, a bracket, a picture)
// stays an object of its own, which the callout starts from.
//
// adoptFlares(items, ids) reads and changes nothing: it gives, for each callout found, {spec, look} for
// newCallout, `lines` and `area` to set on it, the ids of the pieces it takes the place of (`uses`), and
// the list and place it goes in (`list`, `before`: an object of it).
import { apply, clone, invert, itemBBox, frameMatrix, luminance, parseHex } from "./util.js";
import * as geo from "./calloutgeom.js";
import { FADE, MARGIN, endOf, isCallout, placeOnItem, radiusOf } from "./callout.js";

const JOINED = 1.3;      // line ends this near each other are one corner (pt)
const LANDS = 2.6;       // a line's end this near a frame's side lands on it
const TICK = 9;          // a line no longer than this at the start of a flare is a tick it starts from
const FITS = 3.6;        // a line's start this near an object's corner starts from that object
const AUTO = 0.75;       // a landing this near where mosaic would put it is left to mosaic

const dist = (a, b) => Math.hypot(a[0] - b[0], a[1] - b[1]), dot = (a, b) => a[0] * b[0] + a[1] * b[1];
const mid = (a, b) => [(a[0] + b[0]) / 2, (a[1] + b[1]) / 2];
const words = (it) => it.text?.paragraphs?.some((p) => p.runs?.some((r) => r.t));
const solid = (it) => !!it.fill && !it.fill.gradient && (it.fill.opacity ?? 1) > 0.98;
const white = (it) => solid(it) && luminance(parseHex(it.fill.color) || "#000000") > 0.97;
const seen = (it) => !!it.fill && (it.fill.opacity ?? 1) > 0;

// Every object that isn't a group: {it, list (it's in), groups (round it, outermost first)}
function leaves(items, groups = [], out = []) {
  for (const it of items) {
    if (isCallout(it) || it.callout_of || it.hidden) continue;
    if (it.type === "group" && !it.clip) leaves(it.items, [...groups, it], out);
    else out.push({ it, list: items, groups });
  }
  return out;
}
// How near a page point is to a box's sides, and the point in the box's own terms
function onBox(it, p) {
  const [, , w, h] = it.frame, [x, y] = apply(invert(frameMatrix(it.frame, it.rot || 0)), ...p);
  const out = Math.hypot(Math.max(-x, x - w, 0), Math.max(-y, y - h, 0));
  return { d: out > 0 ? out : Math.min(x, w - x, y, h - y), x, y };
}
const straight = (it) => it.type === "line" && it.points.length >= 2 && !(it.curve === "smooth" && it.points.length > 2) && it.route !== "elbow" && !!it.stroke;
const framed = (it) => it.type === "shape" && ["rect", "roundRect", "ellipse"].includes(it.geom) && !!it.stroke && !it.textbox && !words(it) && !it.fill?.gradient;

// The ways lines run from a frame: from every line end on it, along the lines joined on, until they end or
// meet another's
function waysFrom(frame, lines) {
  const ends = lines.flatMap(({ it }) => [[it.points[0], it, false], [it.points[it.points.length - 1], it, true]]);
  const lands = (p) => onBox(frame, p).d <= LANDS;
  const starts = ends.filter(([p, it, last]) => lands(p) && !lands(last ? it.points[0] : it.points[it.points.length - 1]));
  return starts.map(([, line, last]) => {
    const points = last ? [...line.points].reverse() : [...line.points], uses = [line];
    for (;;) {
      const end = points[points.length - 1];
      const next = ends.filter(([p, it]) => !uses.includes(it) && dist(p, end) <= JOINED).sort((a, b) => dist(a[0], end) - dist(b[0], end))[0];
      if (!next || lands(next[2] ? next[1].points[0] : next[1].points[next[1].points.length - 1])) break;   // (it goes back to the frame: another way's)
      uses.push(next[1]);
      points[points.length - 1] = mid(end, next[0]);
      points.push(...(next[2] ? [...next[1].points].reverse() : next[1].points).slice(1));
    }
    return { points, uses };
  });
}
// A corner where the two ways meet: where each goes on along the other's line, it's cut there
function meet(a, b) {
  for (const [i, p] of a.points.entries()) for (const [j, q] of b.points.entries()) {
    if (i && j && dist(p, q) <= JOINED) return [i, j, mid(p, q)];
  }
  return null;
}

export function adoptFlares(items, ids) {
  const all = leaves(items), chosen = all.filter(({ it, groups }) => ids.has(it.id) || groups.some((g) => ids.has(g.id)));
  const lines = chosen.filter(({ it }) => straight(it)), found = [], taken = new Set();
  // The largest frames first: a frame round one panel in a framed row goes with the row's
  const frames = chosen.filter(({ it }) => framed(it)).sort((a, b) => b.it.frame[2] * b.it.frame[3] - a.it.frame[2] * a.it.frame[3]);
  for (const f of frames) {
    if (taken.has(f.it.id)) continue;
    const one = flareTo(f, lines.filter(({ it }) => !taken.has(it.id)), chosen.filter(({ it }) => !taken.has(it.id)), all, items);
    if (!one) continue;
    found.push(one);
    for (const id of one.uses) taken.add(id);
  }
  if (!found.length) { const one = between(lines, all, items); if (one) found.push(one); }
  return found;
}

// What two lines' starts are on: ticks at them, an object whose corners they are, else a picture under
// them, or a place on the page
function sourceOf(p, q, ticks, target, all, not) {
  if (dist(p, q) <= 1.5) {
    const at = mid(p, q), under = all.findLast(({ it }) => it.type === "picture" && !not.has(it.id) && onBox(it, at).x >= 0 && onBox(it, at).y >= 0
      && onBox(it, at).x <= it.frame[2] && onBox(it, at).y <= it.frame[3]);
    return under ? { on: [under.it.id], at: placeOnItem(under.it, at) } : { on: [], seen: geo.point(...at) };
  }
  if (ticks) return { on: ticks.map((it) => it.id) };
  let best = null;
  for (const { it } of all) {
    if (not.has(it.id) || it.geom === "region" || (it.type === "line" && it.points.length < 3)) continue;
    const e = endOf(it);
    if (!e || e.k === "point") continue;
    const side = geo.facing(e, target).s;
    if (side === null) continue;
    const corners = [0, 1].map((k) => geo.placeAt({ ...e, r: 0 }, side, k, [0, 0], false).p);
    const off = Math.max(Math.min(dist(p, corners[0]), dist(p, corners[1])), Math.min(dist(q, corners[0]), dist(q, corners[1])));
    if (off <= FITS && dist(p, q) > dist(...corners) / 2 && (!best || off < best.off)) best = { off, it };
  }
  if (best) return { on: [best.it.id] };
  const len = dist(p, q), c = mid(p, q), turn = (Math.atan2(q[1] - p[1], q[0] - p[0]) * 180) / Math.PI, level = Math.min(Math.abs(p[0] - q[0]), Math.abs(p[1] - q[1])) < 0.6;
  return { on: [], seen: level ? geo.box([Math.min(p[0], q[0]), Math.min(p[1], q[1]), Math.abs(p[0] - q[0]), Math.abs(p[1] - q[1])]) : geo.box([c[0] - len / 2, c[1], len, 0], 0, turn) };
}

// The flare to one frame, if two lines go to it
function flareTo(f, lines, chosen, all, items) {
  const frame = f.it, ways = waysFrom(frame, lines);
  if (ways.length < 2) return null;
  // The two furthest apart where they land (others are lines of its own)
  let pair = null;
  for (const a of ways) for (const b of ways) if (a !== b && (!pair || dist(a.points[0], b.points[0]) > pair.d)) pair = { a, b, d: dist(a.points[0], b.points[0]) };
  let { a, b } = pair, ticks = null;
  const at = meet(a, b);
  const uses = new Set([frame.id]);
  if (at) { a = { ...a, points: [...a.points.slice(0, at[0]), at[2]] }; b = { ...b, points: [...b.points.slice(0, at[1]), at[2]] }; for (const w of [pair.a, pair.b]) w.uses.forEach((it) => uses.add(it.id)); } else {
    // A short last stretch on each is a tick it starts from
    const short = (w) => w.uses.length > 1 && w.points.length > 2 && w.uses[w.uses.length - 1].points.length === 2 && dist(...w.uses[w.uses.length - 1].points) <= TICK;
    if (short(a) && short(b)) {
      ticks = [a, b].map((w) => w.uses[w.uses.length - 1]);
      [a, b] = [a, b].map((w) => ({ points: w.points.slice(0, -1), uses: w.uses.slice(0, -1) }));
    }
    for (const w of [a, b]) w.uses.forEach((it) => uses.add(it.id));
  }
  if (a.points.length !== b.points.length || a.points.length > 3) return null;   // (more corners than a callout's lines have)
  const style = lines.find(({ it }) => it.id === a.uses[0].id).it;

  // Its frame: the same one drawn again is the look on top; its fill, whichever has one
  const again = chosen.filter(({ it }) => it !== frame && framed(it) && it.frame.every((v, i) => Math.abs(v - frame.frame[i]) < 1) && Math.abs((it.rot || 0) - (frame.rot || 0)) < 0.1);
  const top = [f, ...again].sort((x, y) => all.indexOf(y) - all.indexOf(x)).find(({ it }) => it.stroke).it, filled = [f, ...again].map(({ it }) => it).findLast(seen);
  again.forEach(({ it }) => uses.add(it.id));
  const rot = frame.rot || 0, r = radiusOf(frame), [w, h] = frame.frame.slice(2);
  let box = [...frame.frame], end = frame.geom === "ellipse" ? geo.oval(box, rot) : geo.box(box, r, rot);
  const starts = [a, b].map((x) => x.points[x.points.length - 1]), far = dist(...starts) <= 1.5 ? geo.point(...mid(...starts)) : null;
  const src0 = far || (() => { const s = starts, m = mid(...s); return geo.box([Math.min(s[0][0], s[1][0]), Math.min(s[0][1], s[1][1]), Math.abs(s[0][0] - s[1][0]), Math.abs(s[0][1] - s[1][1])]) || geo.point(...m); })();

  // Lines landing round the corner, on the sides next to the one that faces, as far in as each other: the
  // frame's hidden back to there, so that's where it starts, opened, its corners square
  const lands = [a, b].map((x) => x.points[0]), inner = lands.map((p) => onBox(frame, p));
  let trimmed = false, side = geo.facing(src0, end).t;
  if (frame.geom !== "ellipse") {
    for (const s of side === null ? [0, 1, 2, 3] : [side, 0, 1, 2, 3]) {
      const depth = inner.map(({ x, y }) => [y, w - x, h - y, x][s]), beside = inner.every(({ x, y }) => (s % 2 ? Math.min(Math.abs(y), Math.abs(h - y)) : Math.min(Math.abs(x), Math.abs(w - x))) < LANDS);
      const split = s % 2 ? (inner[0].y - h / 2) * (inner[1].y - h / 2) < 0 : (inner[0].x - w / 2) * (inner[1].x - w / 2) < 0;
      if (beside && split && Math.abs(depth[0] - depth[1]) < 2 && Math.min(...depth) > r + 2) {
        const d = (depth[0] + depth[1]) / 2, [l, t, rt, bt] = [s === 3 ? d : 0, s === 0 ? d : 0, s === 1 ? d : 0, s === 2 ? d : 0];
        const c = apply(frameMatrix(box, rot), l + (w - l - rt) / 2, t + (h - t - bt) / 2);
        box = [c[0] - (w - l - rt) / 2, c[1] - (h - t - bt) / 2, w - l - rt, h - t - bt];
        end = geo.box(box, r, rot);
        side = s;
        trimmed = true;
        break;
      }
    }
  }

  // White shapes hiding the side the lines come to, and a fused group that opens into the fill between
  const [x0, y0, x1, y1] = itemBBox(frame), within = (q, pad) => q[0] >= x0 - pad && q[1] >= y0 - pad && q[2] <= x1 + pad && q[3] <= y1 + pad;
  const covers = chosen.filter(({ it }) => it.type === "shape" && !it.stroke && !it.textbox && !words(it) && it.geom !== "region" && white(it) && within(itemBBox(it), 5));
  const drawnBy = new Set([...uses]), areas = chosen.filter(({ it }) => it.type === "shape" && !it.stroke && !it.textbox && !words(it) && !covers.some((c) => c.it === it)
    && (it.geom === "region" ? (it.region?.items || []).some((id) => drawnBy.has(id)) : it.geom === "custom" && seen(it) && liesBetween(it, starts, lands)));
  const fused = [...f.groups].reverse().find((g) => g.fuse), opens = fused && filled && areas.some(({ it, groups }) => it.geom === "region" && seen(it) && groups.includes(fused));
  const hidden = side !== null && covers.length > 0 && hides(covers.map(({ it }) => itemBBox(it)), end, side);
  const open = trimmed || !!opens || hidden;
  if (open) covers.forEach(({ it }) => uses.add(it.id));
  areas.forEach(({ it }) => uses.add(it.id));

  // What it starts from, and how the lines go
  const from = sourceOf(...starts, ticks, end, all, uses), s = from.seen || startOf(from, all);
  const base = geo.between(s, end, { shape: a.points.length > 2 ? "bent" : "straight" }, { open });
  if (!base.ok) return null;
  const m = base.m, left = [m[1], -m[0]], [la, lb] = dot(a.points[0], left) >= dot(b.points[0], left) ? [a, b] : [b, a], set = {};
  if (a.points.length > 2) {
    const knees = [la.points[1], lb.points[1]], near = geo.frontOf(s, m), away = geo.frontOf(end, m.map((v) => -v)) * -1, across = knees.map((p) => dot(p, left));
    Object.assign(set, { shape: "bent", bend: (dot(mid(...knees), m) - near) / (away - near || 1), opening: Math.max(across[0] - across[1], 0), shift: dot(s.c, left) - (across[0] + across[1]) / 2 });
    for (const k of ["bend", "opening", "shift"]) set[k] = Math.round(set[k] * 1e4) / 1e4;
  } else set.shape = "straight";
  if (trimmed) set.land = [0, 1];
  else {
    const auto = geo.between(s, end, set, { open }), hand = [la, lb].map((x, k) => (dist(auto.lines[k].to.p, x.points[0]) <= AUTO ? null
      : Math.round(geo.shareAt(end, auto.sides.t, x.points[0], m, true) * 1e5) / 1e5));
    if (hand.some((v) => v !== null)) set.land = hand;
  }

  // The list it goes in: the frame's, or, where that's a group of its pieces alone, the one round it
  let { list, groups } = f;
  groups = [...groups];
  while (groups.length && leaves(groups[groups.length - 1].items).every(({ it }) => uses.has(it.id))) {
    groups.pop();
    list = groups.length ? groups[groups.length - 1].items : items;
  }
  const mine = (it) => (it.type === "group" ? leaves([it]).some((x) => uses.has(x.it.id)) : uses.has(it.id));
  const lowest = list.find(mine);
  // The panels in the frame, and how far outside them it is: it follows them from now on
  const put = (it) => itemBBox(it), inside = list.filter((it) => !mine(it) && !it.hidden && !isCallout(it) && !from.on.includes(it.id) && !it.callout_of && inBox(put(it), box, rot));
  const to = { on: inside.map((it) => it.id), frame: box, rot };
  const line = { stroke: clone(style.stroke), ...(style.outline ? { outline: clone(style.outline) } : {}) };
  const edge = { stroke: clone(top.stroke), ...(top.outline ? { outline: clone(top.outline) } : {}) };
  const area = areas.map(({ it }) => it).filter(seen).sort((p, q) => size(q) - size(p))[0] || null;
  return {
    spec: { from, to }, uses, list, before: lowest, set, inside, area,
    look: { from: { mark: "none" }, to: { r: end.r || 0, margin: MARGIN, ...(open ? { open: true } : {}), ...(filled ? { fill: true } : {}), ...(frame.geom === "ellipse" ? { shape: "oval" } : {}) },
      lines: { shape: set.shape, run: "near" }, area: area ? {} : { show: false },
      parts: { line1: line, line2: clone(line), ...(open ? {} : { frame: edge }), ...(filled ? { fill: { fill: clone(filled.fill) } } : {}), area: { fill: clone(area?.fill || FADE) } },
      join: { fuse: !!fused, ...(fused?.fuse_round ? { fuse_round: fused.fuse_round } : {}) } },
  };
}
const size = (it) => it.frame[2] * it.frame[3];
const startOf = (from, all) => {
  const on = from.on.map((id) => all.find(({ it }) => it.id === id)?.it).filter(Boolean);
  if (from.at) { const [x, y, w, h] = on[0].frame; return geo.point(...apply(frameMatrix([x, y, w, h], on[0].rot || 0, on[0].flip_h, on[0].flip_v), ...inSource(on[0], from.at.p))); }
  if (on.length === 1) return endOf(on[0]);
  const b = on.map(endOf).map((e) => { const [x, y, w, h] = geo.frameOf(e); return [x, y, x + w, y + h]; });
  const [x0, y0, x1, y1] = [Math.min(...b.map((v) => v[0])), Math.min(...b.map((v) => v[1])), Math.max(...b.map((v) => v[2])), Math.max(...b.map((v) => v[3]))];
  return geo.box([x0, y0, x1 - x0, y1 - y0]);
};
// A fraction of a picture's whole source, in its frame's own terms
function inSource(it, [u, v]) {
  const [, , w, h] = it.frame, [l, t, r, b] = it.crop || [0, 0, 0, 0];
  return [((u - l) / (1 - l - r)) * w, ((v - t) / (1 - t - b)) * h];
}
function inBox(b, frame, rot) {
  const m = invert(frameMatrix(frame, rot));
  return [[b[0], b[1]], [b[2], b[1]], [b[2], b[3]], [b[0], b[3]]].every((p) => { const [x, y] = apply(m, ...p); return x >= -0.6 && y >= -0.6 && x <= frame[2] + 0.6 && y <= frame[3] + 0.6; });
}
// Whether a fill lies in the area the lines go round
function liesBetween(it, starts, lands) {
  const pts = [...starts, ...lands], b = itemBBox(it), xs = pts.map((p) => p[0]), ys = pts.map((p) => p[1]);
  const box = [Math.min(...xs), Math.min(...ys), Math.max(...xs), Math.max(...ys)], [ix, iy] = [0, 1].map((i) => Math.min(b[i + 2], box[i + 2]) - Math.max(b[i], box[i]));
  if (ix < 0 || iy < -1) return false;
  const c = [(b[0] + b[2]) / 2, (b[1] + b[3]) / 2];
  return c[0] >= box[0] - 3 && c[0] <= box[2] + 3 && c[1] >= box[1] - 8 && c[1] <= box[3] + 8 && Math.max(ix / (box[2] - box[0] || 1), iy / (box[3] - box[1] || 1)) > 0.6;
}
// Whether white shapes hide most of a frame's side
function hides(boxes, end, side) {
  let n = 0;
  for (let i = 1; i < 20; i++) {
    const { p } = geo.placeAt({ ...end, r: 0 }, side, i / 20, [0, 0], false);
    if (boxes.some((b) => p[0] >= b[0] - 0.3 && p[0] <= b[2] + 0.3 && p[1] >= b[1] - 0.3 && p[1] <= b[3] + 0.3)) n++;
  }
  return n > 11;
}

// Two lines between two objects, from corner to corner (a picture and a bracket, say): lines alone, no frame
function between(lines, all, items) {
  const ends = all.filter(({ it }) => it.type !== "line" && it.geom !== "region").map((x) => ({ ...x, e: endOf(x.it) })).filter((x) => x.e);
  for (const a of lines) for (const b of lines) {
    if (all.indexOf(a) >= all.indexOf(b) || a.it.points.length !== 2 || b.it.points.length !== 2) continue;
    for (const [p, q] of [[b.it.points[0], b.it.points[1]], [b.it.points[1], b.it.points[0]]]) {
      const [s, t] = [a.it.points[0], a.it.points[1]];
      const at = (x, y) => ends.map((o) => { const c = [0, 1, 2, 3].map((side) => [0, 1].map((k) => geo.placeAt({ ...o.e, r: 0 }, side, k, [0, 0], false).p));
        return { o, off: Math.min(...c.map(([m, n]) => Math.min(Math.max(dist(x, m), dist(y, n)), Math.max(dist(x, n), dist(y, m))))) }; }).filter((v) => v.off <= FITS).sort((m, n) => m.off - n.off)[0]?.o;
      const [one, two] = [at(s, p), at(t, q)];
      if (!one || !two || one.it === two.it) continue;
      const [from, to] = size(boxOf(one)) >= size(boxOf(two)) ? [one, two] : [two, one], look = { stroke: clone(a.it.stroke), ...(a.it.outline ? { outline: clone(a.it.outline) } : {}) };
      return { spec: { from: { on: [from.it.id] }, to: { on: [to.it.id] } }, uses: new Set([a.it.id, b.it.id]), list: a.list, before: a.it, set: { shape: "straight" }, inside: [to.it], area: null, bare: true,
        look: { from: { mark: "none" }, to: { r: 0, margin: 0 }, lines: { shape: "straight", run: "near" }, area: { show: false }, parts: { line1: look, line2: clone(look) }, join: { fuse: false } } };
    }
  }
  return null;
}
const boxOf = ({ e }) => ({ frame: geo.frameOf(e) });

// A fade over one area (its box) as it is over another's, along the gradient's way: [stops, whether they
// had to be made]. A stop past an end becomes the colour there
export function remapStops(g, was, now) {
  const a = ((g.angle || 0) * Math.PI) / 180, d = [Math.cos(a), Math.sin(a)];
  const span = ([x, y, w, h]) => { const v = [[x, y], [x + w, y], [x + w, y + h], [x, y + h]].map((p) => dot(p, d)); return [Math.min(...v), Math.max(...v)]; };
  const [o, n] = [span(was), span(now)], place = (pos) => (o[0] + pos * (o[1] - o[0]) - n[0]) / (n[1] - n[0] || 1);
  const stops = [...g.stops].sort((x, y) => x.pos - y.pos).map((st) => ({ ...st, pos: place(st.pos) }));
  const mix = (x, y, f) => {
    const [cx, cy] = [parseHex(x.color) || "#000000", parseHex(y.color) || "#ffffff"];
    const part = (i) => Math.round(parseInt(cx.slice(i, i + 2), 16) * (1 - f) + parseInt(cy.slice(i, i + 2), 16) * f).toString(16).padStart(2, "0");
    return { color: `#${part(1)}${part(3)}${part(5)}`, opacity: Math.round(((x.opacity ?? 1) * (1 - f) + (y.opacity ?? 1) * f) * 1e4) / 1e4 };
  };
  const colourAt = (pos) => {
    if (pos <= stops[0].pos) return { color: stops[0].color, opacity: stops[0].opacity ?? 1 };
    const i = stops.findIndex((st) => st.pos >= pos);
    if (i < 0) { const st = stops[stops.length - 1]; return { color: st.color, opacity: st.opacity ?? 1 }; }
    return mix(stops[i - 1], stops[i], (pos - stops[i - 1].pos) / (stops[i].pos - stops[i - 1].pos || 1));
  };
  const inside = stops.filter((st) => st.pos > 1e-3 && st.pos < 1 - 1e-3).map((st) => ({ ...st, pos: Math.round(st.pos * 1e4) / 1e4 }));
  return [{ pos: 0, ...colourAt(0) }, ...inside, { pos: 1, ...colourAt(1) }];
}
