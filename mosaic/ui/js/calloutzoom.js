// Zoom callouts (kinds "zoombox" and "zoomcircle", callout.js): what the tool's ways to mark an area are and where
// their empty frames go; zooms drawn by hand taken over as callouts (Make Callout); and Zoom insets (zoom.js)
// turned into them (Convert to Callout).
import { clone, distToSegment, itemBBox, uid } from "./util.js";
import * as geo from "./calloutgeom.js";
import { FADE, MARGIN, LINE, areaAt, endOf, followCallouts, calloutState, newCallout, plainLook } from "./callout.js";
import { adoptFlares, areasBetween, coversOf, framed, leaves, lookOver, seat, seen, straight, twin, white } from "./calloutadopt.js";
import { adoptBrackets } from "./calloutbracket.js";
import { adoptLeaders } from "./calloutleader.js";
import { ZOOM_ROUNDING, zoomShape } from "./zoom.js";

// Marking an area ------------------------------------------------------------------------------------

// The tool's ways to, and how it says each: an area as a callout keeps it (from.at), round: a circle
export const AREAS = { rect: "a box", round: "a rounded box", ellipse: "an ellipse", circle: "a circle" };
const KEPT = { rect: { k: "box" }, round: { k: "box", corner: ZOOM_ROUNDING }, ellipse: { k: "oval", ellipse: true }, circle: { k: "oval", round: true } };
export const areaOf = (how) => KEPT[how] || KEPT.rect;
export const kindOf = (how) => (how === "leader" || how === "bracket" ? how : how === "ellipse" || how === "circle" ? "zoomcircle" : AREAS[how] ? "zoombox" : "flare");
// Which of them an area is
export const areaName = (at) => (at.k === "oval" ? (at.ellipse ? "ellipse" : "circle") : at.corner > 0 ? "round" : "rect");

// How large an empty frame starts: the area three times over, in its proportions
export function frameSize(end) {
  const long = Math.max(end.w, end.h, 1e-3), k = Math.max(Math.min(3 * long, 160), 40, 1.5 * long) / long;
  return [end.w * k, end.h * k];
}
// Where it goes by itself: right of the picture where the page has room, else under, left of or over it, level
// with the area as far as the page lets it
export function framePlace(end, pic, page, gap = 12) {
  const [w, h] = frameSize(end), [x0, y0, x1, y1] = itemBBox(pic || { type: "shape", frame: geo.frameOf(end), rot: end.rot || 0 });
  const hold = (v, size, room) => Math.max(Math.min(v, room - size), 0), x = hold(end.c[0] - w / 2, w, page.width), y = hold(end.c[1] - h / 2, h, page.height);
  if (x1 + gap + w <= page.width) return [x1 + gap, y, w, h];
  if (y1 + gap + h <= page.height) return [x, y1 + gap, w, h];
  if (x0 - gap - w >= 0) return [x0 - gap - w, y, w, h];
  if (y0 - gap - h >= 0) return [x, y0 - gap - h, w, h];
  // The picture's all of the page: beside the area on it
  const beside = end.c[0] + end.w / 2 + 2 * gap + w <= page.width ? end.c[0] + end.w / 2 + 2 * gap : Math.max(end.c[0] - end.w / 2 - 2 * gap - w, 0);
  return [beside, y, w, h];
}

// Zooms drawn by hand --------------------------------------------------------------------------------

const NEAR = 2.6;        // a line's end this near an outline is on it (pt)
const dist = (a, b) => Math.hypot(a[0] - b[0], a[1] - b[1]);
const size = (it) => it.frame[2] * it.frame[3];
const holdsPicture = (it) => it.type === "picture" || it.type === "symbol";

// Every callout drawn by hand among objects: the zooms, the flares among the rest (adoptFlares), then the arrows that
// are leaders (adoptLeaders). words: where an object's letters are in its box (callout.followCallouts)
export function adoptCallouts(items, ids, words = null) {
  const zooms = adoptZooms(items, ids), taken = new Set(zooms.flatMap((z) => [...z.uses])), flares = adoptFlares(items, ids, taken);
  for (const f of flares) for (const id of f.uses) taken.add(id);
  const lines = adoptLeaders(items, ids, taken, words), of = (list) => list.flatMap((f) => [...f.uses, ...(f.spec.from.on || []), ...(f.spec.to.on || [])]);
  // (brackets last: one that another callout starts from or goes to is part of that, and stays an object; but a line
  // from the tip of a bracket chosen with it is the bracket's)
  const from = lines.filter((f) => f.spec.from.on.length === 1 && ids.has(f.spec.from.on[0])), free = lines.filter((f) => !from.includes(f));
  const stemmed = adoptBrackets(items, new Set(from.map((f) => f.spec.from.on[0])), new Set([...taken, ...of([...zooms, ...flares, ...free])]), words, from).filter((f) => f.stem).map((f) => f.stem);
  const leaders = lines.filter((f) => !stemmed.includes(f)), found = [...zooms, ...flares, ...leaders];
  return [...found, ...adoptBrackets(items, ids, new Set([...taken, ...of(found)]), words, stemmed)];
}

// Two outlines joined by two straight lines, the smaller on a picture (or round): as adoptFlares gives a flare. Its
// lines are drawn where they'd be exactly, whichever of the two ways a callout's go is nearer where they were
export function adoptZooms(items, ids) {
  const all = leaves(items), chosen = all.filter(({ it, groups }) => ids.has(it.id) || groups.some((g) => ids.has(g.id)));
  const lines = chosen.filter(({ it }) => straight(it) && it.points.length === 2), edges = chosen.filter(({ it }) => framed(it)), found = [], taken = new Set();
  const free = (x) => !taken.has(x.it.id);
  const near = (it, p) => Math.abs(geo.outBy(endOf(it), p));
  for (const t of [...edges].sort((a, b) => size(b.it) - size(a.it))) {
    if (!free(t)) continue;
    let best = null;
    for (const s of edges) {
      if (s === t || !free(s) || size(s.it) >= size(t.it) || twin(s.it, t.it)) continue;
      const under = pictureUnder(all, s.it);
      if (!under && s.it.geom !== "ellipse") continue;   // (an outlined box beside a picture: lines flare from it)
      const joins = lines.filter(free).map((l) => {
        const [p, q] = l.it.points, one = Math.max(near(s.it, p), near(t.it, q)), other = Math.max(near(s.it, q), near(t.it, p));
        return { l, off: Math.min(one, other), from: one <= other ? p : q, to: one <= other ? q : p };
      }).filter((j) => j.off <= NEAR).sort((a, b) => a.off - b.off);
      for (const run of ["near", "outside"]) for (const a of joins) for (const b of joins) {
        const g = a !== b && geo.between(endOf(s.it), endOf(t.it), { run }, { over: true });
        if (!g?.ok) continue;
        const off = Math.max(...[a, b].flatMap((j, k) => [dist(j.from, g.lines[k].from.p), dist(j.to, g.lines[k].to.p)]));
        if (off <= 3 * NEAR && (!best || off < best.off - 0.01)) best = { s, under, run, a, b, off, g };
      }
    }
    if (!best) continue;
    const one = zoomFrom(best, t, chosen.filter(free), all, items);
    found.push(one);
    for (const id of one.uses) taken.add(id);
  }
  return found;
}
// The picture an outline goes round part of: the topmost one its middle is on, below it if there's one (above it,
// that hides the outline where the two cross)
function pictureUnder(all, it) {
  const { c } = endOf(it), at = all.findIndex((x) => x.it === it), on = (x) => holdsPicture(x.it) && geo.outBy(endOf(x.it), c) < 0;
  return (all.findLast((x, i) => i < at && on(x)) || all.findLast(on))?.it || null;
}
// An outline as an area of the picture under it, where the two are turned alike; null if not
function asArea(pic, it) {
  const e = endOf(it), round = e.k === "oval" && Math.abs(e.w - e.h) < 0.05, at = e.k === "oval" ? { k: "oval", ...(round ? {} : { ellipse: true }) } : { k: "box", ...(e.r > 0 ? { corner: Math.min((2 * e.r) / Math.min(e.w, e.h), 1) } : {}) };
  const off = ((((e.rot || 0) - (pic.rot || 0)) % 180) + 180) % 180;
  return round || Math.min(off, 180 - off) < 0.01 ? { on: [pic.id], at: areaAt(pic, e, at) } : null;
}

function zoomFrom({ s, under, run, a, b, g }, t, chosen, all, items) {
  const uses = new Set([t.it.id, a.l.it.id, b.l.it.id]), box = [...t.it.frame], rot = t.it.rot || 0, end = endOf(t.it);
  const again = chosen.filter(({ it }) => it !== t.it && framed(it) && twin(it, t.it));
  again.forEach(({ it }) => uses.add(it.id));
  const top = lookOver([t, ...again].sort((x, y) => all.indexOf(y) - all.indexOf(x)).map(({ it }) => it)), filled = [t, ...again].map(({ it }) => it).findLast(seen);
  const areas = areasBetween(chosen, uses, new Set([...uses, s.it.id]), [a.from, b.from], [a.to, b.to]);
  areas.forEach((it) => uses.add(it.id));
  // White shapes that hide part of its outline or of the frame's, and nothing else: that's left out
  const left = coversOf(s.it, endOf(s.it), chosen, all, new Set([...uses, s.it.id])), cut = coversOf(t.it, end, chosen, all, uses);
  for (const c of [left, cut]) c?.covers.forEach((id) => uses.add(id));
  // Its mark's the callout's own, unless something white, or the picture, is over part of it: then it stays an object
  const [x0, y0, x1, y1] = itemBBox(s.it), at = all.indexOf(s);
  const hidden = all.some(({ it }, i) => { const o = itemBBox(it); return i > at && !uses.has(it.id) && it.type === "shape" && it.geom !== "region" && white(it) && o[0] < x1 && o[2] > x0 && o[1] < y1 && o[3] > y0; });
  // (over an outline with part of it left out, the picture stays: the callout goes no higher than the outline was)
  const area = hidden || (!left && under && all.findIndex(({ it }) => it === under) > at) ? null : under ? asArea(under, s.it) : { on: [], seen: endOf(s.it) };
  if (area) { uses.add(s.it.id); if (left) area.hide = left.hide; } else left?.covers.forEach((id) => uses.delete(id));
  const from = area || { on: [s.it.id] };
  const { list, before, inside } = seat(uses, chosen, items, new Set([...from.on, ...(under ? [under.id] : [])]), box, rot);
  const edge = (it) => ({ stroke: clone(it.stroke), ...(it.outline ? { outline: clone(it.outline) } : {}) }), fused = [...t.groups].reverse().find((x) => x.fuse);
  const fill = areas.filter(seen).sort((p, q) => size(q) - size(p))[0] || null;
  return {
    spec: { kind: s.it.geom === "ellipse" ? "zoomcircle" : "zoombox", from, to: { on: inside.map((it) => it.id), frame: box, rot, ...(cut ? { hide: cut.hide } : {}) } }, uses, list, before, set: {}, inside, area: fill,
    look: { from: { mark: area ? "outline" : "none" }, to: { r: end.r || 0, margin: MARGIN, ...(filled ? { fill: true } : {}), ...(end.k === "oval" ? { shape: "oval" } : {}) },
      lines: { shape: "straight", run: g.over ? "near" : run }, area: fill ? {} : { show: false },
      parts: { ...(area ? { mark: { ...edge(s.it), ...(s.it.fill ? { fill: clone(s.it.fill) } : {}) } } : {}), line1: edge(a.l.it), line2: edge(b.l.it), frame: { stroke: top.stroke, ...(top.outline ? { outline: top.outline } : {}) },
        ...(filled ? { fill: { fill: clone(filled.fill) } } : {}), area: { fill: clone(fill?.fill || FADE) } },
      join: { fuse: !!fused, ...(fused?.fuse_round ? { fuse_round: fused.fuse_round } : {}) } },
  };
}

// Zoom insets as callouts ----------------------------------------------------------------------------

const flat = (items, list = items, out = []) => { for (const it of items) { out.push([it, list]); if (it.type === "group") flat(it.items, it.items, out); } return out; };
// The Zoom insets among objects chosen by id (any of their pieces): {box, inset, pic, lines, list (the inset's)}
export function insetsAmong(items, ids) {
  const all = flat(items), byId = new Map(all.map(([it]) => [it.id, it])), under = (it) => ids.has(it.id) || (it.type === "group" && it.items.some(under));
  const chosen = new Set(), add = (it) => { chosen.add(it.id); if (it.type === "group") it.items.forEach(add); };
  for (const [it] of all) if (ids.has(it.id)) add(it);
  return all.filter(([it]) => it.type === "picture" && it.inset).map(([inset, list]) => {
    const box = byId.get(inset.inset.box), lines = [0, 1].map((k) => all.map(([it]) => it).find((it) => it.zoomline?.inset === inset.id && (it.zoomline.which || 0) === k));
    return { box, inset, pic: byId.get(box?.zoom?.picture) || null, lines, list };
  }).filter(({ box, inset, lines }) => [box, inset, ...lines].some((it) => it && chosen.has(it.id)));
}
// Why a Zoom inset can't be a callout that looks the same (null: it can)
export function whyNot({ box, inset, pic }) {
  if (!box?.zoom || pic?.type !== "picture") return "its box or its picture has gone";
  if ((pic.rot || 0) % 360 || pic.flip_h || pic.flip_v) return "its picture is turned or mirrored";
  if ((box.rot || 0) % 360) return "its box is turned";
  if (zoomShape(box) === "other" || zoomShape(inset) === "other") return "a callout’s ends are boxes and ellipses, and it has another shape";
  return null;
}
// One of them put in its own place as a callout, looking the same: its box is the callout's mark, its lines the
// callout's, and the inset the enlarged copy in the callout's frame, whose line is the inset's border. They
// keep their ids, so what's joined to them still is. Gives the callout, or null (nothing changed) if its
// lines have nowhere to go
export function calloutFromInset({ box, inset, pic, lines, list }, items) {
  const how = zoomShape(box), shape = zoomShape(inset), e = endOf(box), hidden = { stroke: { ...LINE, opacity: 0 } };
  const from = { on: [pic.id], at: areaAt(pic, e, { ...(how === "circle" ? { k: "oval" } : areaOf(how)), ...(how === "round" ? { corner: box.rounding } : {}) }) };
  const base = plainLook(kindOf(how)), [, , w, h] = inset.frame;
  const g = newCallout({ kind: kindOf(how), from, to: { frame: [...inset.frame], rot: inset.rot || 0 } }, { ...base, area: { show: false }, lines: { shape: "straight", run: "outside" }, join: { fuse: false } }), { to } = g.callout;
  delete to.like;
  Object.assign(to, { copy: true, r: shape === "round" ? ((inset.mask.rounding || 0) * Math.min(w, h)) / 2 : 0, ...(shape === "ellipse" ? { shape: "oval" } : {}), ...(box.zoom.own_shapes ? {} : { like: true }) });
  g.name = "Callout";
  g.callout.set = 1;
  if (!lines[0] && !lines[1]) g.callout.lines.show = false;
  const { border, outline } = inset, frame = border && { stroke: { dash: "solid", cap: "flat", join: "miter", opacity: 1, ...clone(border) }, ...(outline ? { outline: clone(outline) } : {}) };
  g.callout.kept = { frame: frame || {}, ...(lines[0] ? {} : { line1: hidden }), ...(lines[1] ? {} : { line2: clone(hidden) }), join: { fuse: false } };
  const own = (it, part, keys) => { const c = { ...clone(it), part }; for (const k of keys) delete c[k]; return c; };
  // (which line is which side's: the one that starts nearer where that side's does)
  const state = calloutState(g, (id) => (id === pic.id ? pic : null)), all = lines.filter(Boolean);
  if (!state.ok) return null;
  const turned = all.length && dist(all[0].points[0], state.b.lines[lines[0] ? 0 : 1].from.p) > dist(all[0].points[0], state.b.lines[lines[0] ? 1 : 0].from.p) + 1e-6, [one, two] = turned ? [lines[1], lines[0]] : lines;
  if (turned) for (const [k, it] of [["line1", one], ["line2", two]]) if (it) delete g.callout.kept[k]; else g.callout.kept[k] = clone(hidden);
  g.items = [own(inset, "copy", ["inset", "border", "outline", "attach", "locked", "before_reload", "measured"]), own(box, "mark", ["zoom", "locked"]), ...(one ? [own(one, "line1", ["zoomline", "locked"])] : []), ...(two ? [own(two, "line2", ["zoomline", "locked"])] : [])];
  const gone = new Set([box, inset, ...lines].filter(Boolean).map((it) => it.id)), at = list.indexOf(inset);
  list.splice(at, 1, g);
  const drop = (l) => { for (let i = l.length - 1; i >= 0; i--) { if (l[i] === g) continue; if (gone.has(l[i].id)) l.splice(i, 1); else if (l[i].type === "group") { drop(l[i].items); if (!l[i].items.length) l.splice(i, 1); } } };
  drop(items);
  followCallouts(items);
  return g;
}
