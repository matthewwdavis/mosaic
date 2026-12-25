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
import { hiddenBy, toOwn } from "./calloutcut.js";
import { leaderFrom } from "./calloutleader.js";
import { bracketFrom } from "./calloutbracket.js";
import { FADE, MARGIN, drawCopy, endOf, fitMargins, isBoxed, isCallout, markCut, newCallout, placeOnItem, radiusOf, sourceEnd } from "./callout.js";

const JOINED = 1.3;      // line ends this near each other are one corner (pt)
const LANDS = 2.6;       // a line's end this near a frame's side lands on it
const TICK = 9;          // a line no longer than this at the start of a flare is a tick it starts from
const FITS = 3.6;        // a line's start this near an object's corner starts from that object
const AUTO = 0.75;       // a landing this near where mosaic would put it is left to mosaic

const dist = (a, b) => Math.hypot(a[0] - b[0], a[1] - b[1]), dot = (a, b) => a[0] * b[0] + a[1] * b[1];
const mid = (a, b) => [(a[0] + b[0]) / 2, (a[1] + b[1]) / 2];
const words = (it) => it.text?.paragraphs?.some((p) => p.runs?.some((r) => r.t));
const solid = (it) => !!it.fill && !it.fill.gradient && (it.fill.opacity ?? 1) > 0.98;
export const white = (it) => solid(it) && luminance(parseHex(it.fill.color) || "#000000") > 0.97;
export const seen = (it) => !!it.fill && (it.fill.opacity ?? 1) > 0;
const blank = (it) => it.type === "line" && !it.outline && luminance(parseHex(it.stroke?.color) || "#000000") > 0.97;   // (white, drawn to hide something or to close an area)
export const twin = (a, b) => a.frame.every((v, i) => Math.abs(v - b.frame[i]) < 1) && Math.abs((a.rot || 0) - (b.rot || 0)) < 0.1;

// Every object that isn't a group: {it, list (it's in), groups (round it, outermost first)}
export function leaves(items, groups = [], out = []) {
  for (const it of items) {
    if (isCallout(it) || it.callout_of || it.hidden) continue;
    if (it.type === "group" && !it.clip) leaves(it.items, [...groups, it], out);
    else out.push({ it, list: items, groups });
  }
  return out;
}
// The same, a group that's a box and its words as the one object it is
export function wholes(items, groups = [], out = []) {
  for (const it of items) {
    if (isCallout(it) || it.callout_of || it.hidden) continue;
    if (it.type === "group" && !it.clip && !isBoxed(it)) wholes(it.items, [...groups, it], out);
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
export const straight = (it) => it.type === "line" && it.points.length >= 2 && !(it.curve === "smooth" && it.points.length > 2) && it.route !== "elbow" && !!it.stroke;
export const framed = (it) => it.type === "shape" && ["rect", "roundRect", "ellipse"].includes(it.geom) && !!it.stroke && !it.textbox && !words(it) && !it.fill?.gradient;

// The ways lines run from a frame: from every line end on it, along the lines joined on, until they end or
// meet another's
function waysFrom(frame, lines, others) {
  const ends = lines.flatMap(({ it }) => [[it.points[0], it, false], [it.points[it.points.length - 1], it, true]]);
  const lands = (p) => onBox(frame, p).d <= LANDS;
  const nearest = (p) => others.every((o) => onBox(o, p).d > onBox(frame, p).d - 0.3);   // (frames side by side: each line goes to the one it touches)
  const starts = ends.filter(([p, it, last]) => lands(p) && nearest(p) && !lands(last ? it.points[0] : it.points[it.points.length - 1]));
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
// Where the two ways meet, each going on along the other's lines from there: as far along one as the other
function meet(a, b) {
  let best = null;
  for (const [i, p] of a.points.entries()) for (const [j, q] of b.points.entries()) {
    if (i && j && dist(p, q) <= JOINED && (!best || Math.abs(i - j) < Math.abs(best[0] - best[1]))) best = [i, j, mid(p, q)];
  }
  return best;
}

export function adoptFlares(items, ids, not = []) {   // (not: the ids of objects taken already)
  const all = leaves(items), chosen = all.filter(({ it, groups }) => ids.has(it.id) || groups.some((g) => ids.has(g.id)));
  const lines = chosen.filter(({ it }) => straight(it) && !blank(it)), found = [], taken = new Set(not);
  // The largest frames first: a frame round one panel in a framed row goes with the row's
  const frames = chosen.filter(({ it }) => framed(it)).sort((a, b) => b.it.frame[2] * b.it.frame[3] - a.it.frame[2] * a.it.frame[3]);
  for (const f of frames) {
    if (taken.has(f.it.id)) continue;
    const one = flareTo(f, lines.filter(({ it }) => !taken.has(it.id)), chosen.filter(({ it }) => !taken.has(it.id)), all, items, frames.map(({ it }) => it).filter((it) => it !== f.it && !twin(it, f.it)));
    if (!one) continue;
    found.push(one);
    for (const id of one.uses) taken.add(id);
  }
  for (;;) {
    const one = between(lines.filter(({ it }) => !taken.has(it.id)), all);
    if (!one) break;
    found.push(one);
    for (const id of one.uses) taken.add(id);
  }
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

// The line a frame drawn more than once shows, top first: the widest in one colour; one under it in another
// colour, that shows on both sides of it, is its outline
export function lookOver([top, ...under]) {
  const look = { stroke: clone(top.stroke), outline: clone(top.outline || null) };
  for (const it of under) {
    if (it.outline || look.outline || it.stroke.width <= look.stroke.width + 0.01) continue;
    if ((parseHex(it.stroke.color) || "") === (parseHex(look.stroke.color) || "")) look.stroke = clone(it.stroke);
    else look.outline = { color: it.stroke.color, width: (it.stroke.width - look.stroke.width) / 2, opacity: it.stroke.opacity ?? 1, type: "both_filled" };
  }
  return look;
}

// Where lines drawn by hand leave a picture or a bracket, as shares of its side, where that's not where mosaic
// would have them (null: it is)
function ownPlaces(e, side, auto, hand, m) {
  if (side === null) return null;
  const out = hand.map((q, k) => {
    const share = Math.round(geo.shareAt(e, side, q, m, false) * 1e5) / 1e5, off = dist(auto[k], q);
    return off > AUTO && dist(geo.placeAt(e, side, share, m, false).p, q) < off - 0.3 ? share : null;
  });
  return out.some((v) => v !== null) ? out : null;
}

// The fills between two lines drawn by hand from `starts` to `lands`: areas that `by` (ids) enclose, or freeforms there
export function areasBetween(chosen, not, by, starts, lands) {
  return chosen.map(({ it }) => it).filter((it) => it.type === "shape" && !it.stroke && !it.textbox && !words(it) && !not.has(it.id)
    && (it.geom === "region" ? (it.region?.items || []).some((id) => by.has(id)) && (!seen(it) || liesBetween(it, starts, lands)) : it.geom === "custom" && seen(it) && liesBetween(it, starts, lands)));
}
// Where a callout goes in the place of its pieces (uses), and what its frame (box, rot) goes round: {list, before: the
// object of it it goes under, inside: the panels}. sources: ids of what it starts from
export function seat(uses, chosen, items, sources, box, rot, [x0, y0, x1, y1] = itemBBox({ type: "shape", frame: box, rot })) {
  // The list it goes in: the innermost one all its pieces are in
  const round1 = chosen.filter(({ it }) => uses.has(it.id)).map(({ groups }) => groups);
  let deep = 0;
  while (round1.every((g) => g[deep] && g[deep] === round1[0][deep])) deep++;
  while (deep && leaves([round1[0][deep - 1]]).every(({ it }) => uses.has(it.id))) deep--;   // (not a group with nothing else in it)
  const groups = round1[0].slice(0, deep), list = deep ? groups[deep - 1].items : items;
  const mine = (it) => (it.type === "group" ? leaves([it]).some((x) => uses.has(x.it.id)) : uses.has(it.id));
  // White shapes left under it (they hide something else too) stay under it, as they were under its lines
  let lowest = list.find(mine);
  // The panels in the frame, and how far outside them it is: it follows them from now on. (A group of the
  // callout's pieces alone has its panels in the list that group is in; a group with some of its pieces in it
  // is framed as what's left of it)
  const left1 = (it) => { if (it.type !== "group" || !mine(it)) return uses.has(it.id) ? null : it; const items = it.items.map(left1).filter(Boolean); return items.length ? { ...it, items } : null; };
  const lists = [list, ...groups.slice(0, -1).map((g) => g.items).reverse(), ...(deep ? [items] : [])], not = new Set([...sources, ...groups.map((g) => g.id)]);
  const inside = lists.map((l) => l.map((it) => (it.hidden || it.geom === "region" || isCallout(it) || it.callout_of || not.has(it.id) ? null : left1(it)))
    .filter((it) => it && inBox(itemBBox(it), box, rot))).find((l) => l.length) || [];
  for (const { it } of chosen) {
    const at = list.indexOf(it), next = list.find((o, i) => i > at && mine(o)), b = itemBBox(it);
    if (at < list.indexOf(lowest) || uses.has(it.id) || !next || it.type !== "shape" || it.stroke || !white(it) || b[2] < x0 || b[0] > x1 || b[3] < y0 || b[1] > y1) continue;
    if (!inside.some((o) => { const i = list.findIndex((k) => k.id === o.id); return i >= 0 && i < list.indexOf(next); })) lowest = next;
  }
  return { list, before: lowest, inside };
}
// The flare to one frame, if two lines go to it
function flareTo(f, lines, chosen, all, items, others) {
  const frame = f.it, ways = waysFrom(frame, lines, others);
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
  const again = chosen.filter(({ it }) => it !== frame && framed(it) && twin(it, frame));
  const top = lookOver([f, ...again].sort((x, y) => all.indexOf(y) - all.indexOf(x)).map(({ it }) => it)), filled = [f, ...again].map(({ it }) => it).findLast(seen);
  again.forEach(({ it }) => uses.add(it.id));
  chosen.filter(({ it }) => blank(it) && [it.points[0], it.points[it.points.length - 1]].every((p) => [...a.points, ...b.points, ...(ticks || []).flatMap((k) => k.points)].some((q) => dist(p, q) <= JOINED))).forEach(({ it }) => uses.add(it.id));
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
      if (beside && split && Math.abs(depth[0] - depth[1]) < 2 && Math.min(...depth) > r + 2 && Math.max(...depth) < (s % 2 ? w : h) / 2) {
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

  // White shapes hiding the side the lines come to, and a fused group that opens into the fill between (leaving out
  // part of the frame's line, as Open between the lines does: an area fill takes no line away)
  const [x0, y0, x1, y1] = itemBBox(frame), within = (q, pad) => q[0] >= x0 - pad && q[1] >= y0 - pad && q[2] <= x1 + pad && q[3] <= y1 + pad;
  const covers = chosen.filter(({ it }) => it.type === "shape" && !it.stroke && !it.textbox && !words(it) && it.geom !== "region" && white(it) && within(itemBBox(it), 5));
  const between1 = areasBetween(chosen, new Set(covers.map(({ it }) => it.id)), uses, starts, lands), areas = chosen.filter(({ it }) => between1.includes(it));
  const fused = [...f.groups].reverse().find((g) => g.fuse), cutOut = (fused?.fuse_hide || []).some((h) => Array.isArray(h) && h[0] === frame.id);
  const opens = fused && filled && cutOut && areas.some(({ it, groups }) => it.geom === "region" && seen(it) && groups.includes(fused));
  const hidden = side !== null && covers.length > 0 && hides(covers.map(({ it }) => itemBBox(it)), end, side);
  const open = trimmed || !!opens || hidden;
  if (open) covers.forEach(({ it }) => uses.add(it.id));
  areas.forEach(({ it }) => uses.add(it.id));
  // (or part of another side)
  const parts = open ? null : coversOf(frame, end, chosen, all, uses);
  parts?.covers.forEach((id) => uses.add(id));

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
  const auto = geo.between(s, end, set, { open });
  if (from.on.length && !from.at && !far) {
    const leave = ownPlaces(s, auto.sides.s, auto.lines.map((l) => l.from.p), [la, lb].map((x) => x.points[x.points.length - 1]), m);
    if (leave) set.leave = leave;
  }
  if (trimmed) set.land = [0, 1];
  else {
    const hand = [la, lb].map((x, k) => (dist(auto.lines[k].to.p, x.points[0]) <= AUTO ? null
      : Math.round(geo.shareAt(end, auto.sides.t, x.points[0], m, true) * 1e5) / 1e5));
    if (hand.some((v) => v !== null)) set.land = hand;
  }

  const { list, before: lowest, inside } = seat(uses, chosen, items, new Set(from.on), box, rot, [x0, y0, x1, y1]);
  const to = { on: inside.map((it) => it.id), frame: box, rot, ...(parts ? { hide: parts.hide } : {}) };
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
// A fill's box, without the ends of a fade that are white, or can't be seen
function shownBox(it) {
  const b = itemBBox(it), g = it.fill?.gradient, turn = ((((g?.angle || 0) + (it.geom === "region" ? 0 : it.rot || 0)) % 360) + 360) % 360;
  if (!g || g.type === "radial" || Math.abs(turn - Math.round(turn / 90) * 90) > 1) return b;
  const stops = [...g.stops].sort((p, q) => p.pos - q.pos), none = (st) => (st.opacity ?? 1) < 0.01 || luminance(parseHex(st.color) || "#000000") > 0.97;
  const first = stops.findIndex((st) => !none(st)), last = stops.findLastIndex((st) => !none(st));
  if (first < 0) return b;
  let [lo, hi] = [first ? stops[first - 1].pos : 0, last < stops.length - 1 ? stops[last + 1].pos : 1];
  if (turn > 135 && turn < 315) [lo, hi] = [1 - hi, 1 - lo];
  const i = Math.round(turn / 90) % 2, size = b[i + 2] - b[i], out = [...b];
  out[i] = b[i] + lo * size;
  out[i + 2] = b[i] + hi * size;
  return out;
}
// Whether a fill lies in the area the lines go round
function liesBetween(it, starts, lands) {
  const pts = [...starts, ...lands], b = shownBox(it), xs = pts.map((p) => p[0]), ys = pts.map((p) => p[1]);
  const box = [Math.min(...xs), Math.min(...ys), Math.max(...xs), Math.max(...ys)], [ix, iy] = [0, 1].map((i) => Math.min(b[i + 2], box[i + 2]) - Math.max(b[i], box[i]));
  if (ix < 0 || iy < -1) return false;
  const c = [(b[0] + b[2]) / 2, (b[1] + b[3]) / 2];
  return c[0] >= box[0] - 3 && c[0] <= box[2] + 3 && c[1] >= box[1] - 8 && c[1] <= box[3] + 8 && Math.max(ix / (box[2] - box[0] || 1), iy / (box[3] - box[1] || 1)) > 0.6;
}
// White shapes drawn to hide part of an outline (`it`, end e) and nothing else, and what they hide of it: {covers: ids,
// hide: calloutcut's parts}. mine: ids of the outline and what's drawn with it. Null if there are none: one over
// something else, or partly off white paper, stays
const LEVEL = (it) => !((it.rot || 0) % 90) && (it.geom === "rect" || !it.geom) && !it.rounding;
export function coversOf(it, e, chosen, all, mine) {
  const at = all.findIndex((x) => x.it === it), boxes = [], covers = [], w = it.stroke?.width || 0, slack = (it.stroke?.cap || "flat") === "flat" ? 0 : w / 2;
  const touches = (a, b) => a[0] < b[2] - 0.01 && a[2] > b[0] + 0.01 && a[1] < b[3] - 0.01 && a[3] > b[1] + 0.01;
  for (const { it: c } of chosen) {
    const i = all.findIndex((x) => x.it === c);
    if (i <= at || mine.has(c.id) || c.type !== "shape" || c.stroke || c.outline || c.textbox || words(c) || !white(c) || !LEVEL(c)) continue;
    const b = itemBBox(c);
    if (!hiddenBy(e, [b], slack).length) continue;
    // (under it, but for the outline: nothing but white)
    if (all.some(({ it: o }, j) => j < i && !mine.has(o.id) && !covers.includes(o.id) && !(o.type === "shape" && !o.stroke && (!o.fill || white(o)) && !words(o)) && touches(itemBBox(o), b))) continue;
    boxes.push(b);
    covers.push(c.id);
  }
  const hide = covers.length ? hiddenBy(e, boxes, slack) : [];
  return hide.length ? { covers, hide } : null;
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
function between(lines, all) {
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
      const g = geo.between(from.e, geo.box(geo.frameOf(to.e)), { shape: "straight" }), set = { shape: "straight" };
      if (!g.ok) continue;
      const start = from === one ? [s, p] : [t, q], left = [g.m[1], -g.m[0]], hand = dot(start[0], left) >= dot(start[1], left) ? start : [start[1], start[0]];
      const leave = ownPlaces(from.e, g.sides.s, g.lines.map((l) => l.from.p), hand, g.m);
      if (leave) set.leave = leave;
      return { spec: { from: { on: [from.it.id] }, to: { on: [to.it.id] } }, uses: new Set([a.it.id, b.it.id]), list: a.list, before: a.it, set, inside: [to.it], area: null, bare: true,
        look: { from: { mark: "none" }, to: { r: 0, margin: 0 }, lines: { shape: "straight", run: "near" }, area: { show: false }, parts: { line1: look, line2: clone(look) }, join: { fuse: false } } };
    }
  }
  return null;
}
const boxOf = ({ e }) => ({ frame: geo.frameOf(e) });

// Those callouts put in the place of their pieces, in a page's objects: {made: the callouts, gone: the pieces' ids, but
// those of a bracket and its label, which are the callout's now}
// (found: adoptFlares')
export function takeOver(items, found) {
  const stay = new Set(found.flatMap((f) => [f.bracket?.id, f.label?.id, f.box?.id])), gone = new Set(found.flatMap((f) => [...f.uses]).filter((id) => !stay.has(id))), made = [];
  for (const f of found) {
    const g = takeIn(f, items);
    f.list.splice(Math.max(f.list.indexOf(f.before), 0), 0, g);
    removeAll(items, f.uses);
    made.push(g);
  }
  return { made, gone };
}
// A callout found among objects drawn by hand (adoptFlares), as a group ready to be drawn. Its fade is made
// to look over its new area as it did over the old one, whose box was another
function takeIn(f, items) {
  if (f.leader) return leaderFrom(f);
  if (f.bracket) return bracketFrom(f, items);
  const g = newCallout(f.spec, f.look), c = g.callout;
  Object.assign(c.lines, f.set);
  if (f.spec.to.hide) c.to.hide = f.spec.to.hide;
  if (f.spec.from.hide) { const find = (id) => leaves(items).find(({ it }) => it.id === id)?.it || null; c.from.hide = toOwn(f.spec.from.hide, markCut(c.from, find, sourceEnd(c.from, find).end).sides); }
  if (f.bare) { c.to.show = false; return g; }
  if (f.inside.length) fitMargins(g, f.inside);
  const fade = f.area?.fill?.gradient;
  if (fade && fade.type !== "radial") {
    const drawn = drawCopy(g, items), area = drawn.parts.find((it) => it.part === "area"), base = drawn.g.callout.area.angle;
    const [x0, y0, x1, y1] = itemBBox(f.area), box = [x0, y0, x1 - x0, y1 - y0], angle = (((fade.angle || 0) + (f.area.geom === "region" ? 0 : f.area.rot || 0)) % 360 + 360) % 360;
    let turn = ((angle - base) % 360 + 360) % 360, stops = area ? remapStops({ angle, stops: fade.stops }, box, area.frame) : fade.stops;
    if (Math.abs(turn - 180) < 3) { stops = stops.map((st) => ({ ...st, pos: Math.round((1 - st.pos) * 1e4) / 1e4 })).reverse(); turn = 0; }   // (from its other end: the same fade)
    if (turn < 3 || turn > 357) turn = 0;
    c.kept.area.fill = { ...c.kept.area.fill, gradient: { ...fade, angle: (base + turn) % 360, scaled: false, stops } };
    if (turn) c.area.turn = Math.round(turn * 1e4) / 1e4;
  }
  return g;
}
export function removeAll(items, ids) {
  for (let i = items.length - 1; i >= 0; i--) {
    const it = items[i];
    if (ids.has(it.id)) items.splice(i, 1);
    else if (it.type === "group" && !isCallout(it)) { removeAll(it.items, ids); if (!it.items.length) items.splice(i, 1); }
  }
}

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
