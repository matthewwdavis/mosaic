// Title tabs: small labelled tabs along the sides of a frame, whose outline runs round frame and tabs as one.
//
// A frame with tabs is an ordinary group with a `tabs` key, and each of its tabs an ordinary shape with a `tab` key,
// its words in it. mosaic places and draws them from those after every change (followTabs, from canvas.followLinks), so
// a version of mosaic without title tabs opens, draws and exports the group as it is. A callout's frame has them too:
// then they're among the callout's own objects, and its outline is drawn with them (callout.js). The group:
//
//   items   base (part "base"): the frame itself, a rectangle, an ellipse or a picture, as it was before it had tabs
//           but for its line, which is on edge (part "edge") while a tab is joined to it: the frame's outline round
//           itself and those tabs, one path; the tabs, in the order they read (tab.n)
//   tabs    rows: {"side sit": {how: "even" (each in the middle of an equal share of the side) or "pack" (next to one
//           another, gap points apart, at along), same: all as wide as the widest}}, for the tabs of one side that go
//           together, where they're not each at a place of their own; on: ids of what a frame made for its tabs goes
//           round, margin [left, top, right, bottom] outside that, r: its corners' radius, hand: moved by hand, so it no
//           longer follows, at: where it was when last drawn; lent: a picture's border was put on for its tabs; seen:
//           {line, fill}, the frame's look when last drawn
//   tab     side    0 the top, 1 the right, 2 the bottom, 3 the left, of the frame's own box, turned as it is
//           at      how far along that it is, 0 to 1, of the room it has: 0 the left (or top) end, 0.5 the middle
//           sit     "out" (outside, on the edge: absent), "across" it (over: the share of it outside, 0.5) or "in"
//           gap     left between it and the edge (then it isn't joined to it)
//           end     kept clear at the side's ends (absent: a rounded corner's room)
//           r       its corners' radius, or "frame" for the frame's
//           join    false: not joined: a box of its own, its line over the frame's
//           between false: no line between it and the frame's inside
//           round   the radius of the corners where a joined one meets the frame (absent: sharp)
//           reads   its words, on the left and right: "up", "down" or "level" (absent: with their feet to the frame)
//           pad     [left, top, right, bottom], round its words; w, h: at least this wide and tall
//           fill    a number: the frame's line's colour, that strong; "own": the shape's own fill (or none); absent: as
//                   the frame is filled
//           line    {stroke, outline}: a line of its own, where it isn't joined; absent: the frame's
//   Its words go by their capitals (text.anchor_by "caps"), in the middle of the room its pad leaves (text.anchor, and
//   its paragraphs' align, as a text box's), shifted by text.shift (wordplace.js). Where it's wider or taller than they
//   need (w, h, a row all as wide), the room beyond is on the side away from where they’re aligned (spareRoom)
import { apply, clone, frameMatrix, invert, itemBBox, tabBase, uid } from "./util.js";
import { spareRoom, upgradeLook } from "./wordplace.js";
import * as geo from "./calloutgeom.js";
import * as tg from "./tabgeom.js";
import { endOf, fitFrame, hasWords, listed, lineLook, radiusOf, round } from "./callout.js";

export const SIDES = ["Top", "Right", "Bottom", "Left"];
export const SITS = [["out", "Outside"], ["across", "Across"], ["in", "Inside"]];
export const RADIUS = 0.8, PAD = [2.7, 0.8];   // a first tab's corners and room round its words (pt)
export const APART = 1;     // left between tabs at places of their own that would lie over one another (pt)
const CLEAR = 0.04;         // left between shapes that fuse for each to keep its own outline (fuse.TOUCH)

const order = (o) => (o && typeof o === "object" ? Object.keys(o).sort().map((k) => [k, order(o[k])]) : o);
export const alike = (a, b) => JSON.stringify(order(a ?? null)) === JSON.stringify(order(b ?? null));
const seen = (fill) => !!fill && (fill.opacity ?? 1) > 0;

export const isTabbed = (g) => !!tabBase(g);
export const tabsOf = (g) => (g?.type === "group" ? g.items.filter((it) => it.tab).sort((a, b) => (a.tab.n ?? 1e9) - (b.tab.n ?? 1e9)) : []);
export const edgeOf = (g) => g.items.find((it) => it.part === "edge") || null;
// The group a tab is one of, among objects
export const holderOf = (items, id) => [...listed(items)].find(([it]) => it.type === "group" && it.items.some((x) => x.tab && x.id === id))?.[0] || null;
export const rowKey = (t) => `${t.side || 0} ${t.sit || "out"}`;
export const sideOf = (t) => t.side || 0;
// Whether an object is a frame that can have tabs: a box or an ellipse, a shape or a picture
export function canTab(it) {
  if (!it || it.tab || it.part || it.callout_of || it.zoomline) return false;
  if (it.type === "picture") return !it.equation && (!it.mask || ["rect", "ellipse"].includes(it.mask.geom));
  return it.type === "shape" && !it.textbox && ["rect", "roundRect", "ellipse"].includes(it.geom || "rect");
}

// How big, and where -----------------------------------------------------------------------------------

export const insetsOf = (it) => it.text?.insets || [7.2, 3.6, 7.2, 3.6];
// Which way a tab's words go: "level", or on the left or right side, "up" or "down"
export const readsOf = (t) => (sideOf(t) % 2 ? t.reads || (sideOf(t) === 3 ? "up" : "down") : "level");
export const upright = (t) => sideOf(t) % 2 === 1 && readsOf(t) === "level";
// How wide and tall a tab's words are: its box, less the room round them
export function wordsSize(it) {
  const [l, t, r, b] = insetsOf(it);
  return [Math.max(it.frame[2] - l - r, 0), Math.max(it.frame[3] - t - b, 0)];
}
// A tab's box in its words' own direction: those and the room round them, at least w and h
function sizeOf(it) {
  const n = wordsSize(it), p = it.tab.pad || insetsOf(it);
  return [n[0] + p[0] + p[2], n[1] + p[1] + p[3]].map((v, i) => round(Math.max(v, (i ? it.tab.h : it.tab.w) || 0, 0.5)));
}
// Kept clear at the ends of a side, unless the tab says
export const endFor = (e, side) => (e.k === "oval" ? 0.15 * (side % 2 ? e.h : e.w) : e.r || 0);
// Where the tabs go on an end (a calloutgeom box or oval): a Map of each to {side, a0, a1, lo, hi} (tabgeom), with size
// (its box, as its words go), c (its middle along the side, in reading order), long and end
export function setOut(e, tabs, rows = {}) {
  const by = new Map(), out = new Map();
  for (const it of tabs) by.set(rowKey(it.tab), [...(by.get(rowKey(it.tab)) || []), it]);
  for (const [key, list] of by) {
    const side = sideOf(list[0].tab), row = rows?.[key] || {}, long = side % 2 ? e.h : e.w, size = list.map(sizeOf), i = (it) => (upright(it.tab) ? 1 : 0);
    if (row.same) { const most = Math.max(...list.map((it, k) => size[k][i(it)])); list.forEach((it, k) => { size[k][i(it)] = most; }); }
    const all = list.map((it, k) => ({ w: size[k][i(it)], at: it.tab.at, end: it.tab.end ?? endFor(e, side) }));
    const c = tg.along(all, long, { how: row.how, gap: row.gap ?? (row.how ? 2 : APART), at: row.at });
    list.forEach((it, k) => {
      const m = side > 1 ? long - c[k] : c[k], a0 = m - all[k].w / 2, a1 = m + all[k].w / 2, { sit = "out", gap = 0, over } = it.tab;
      out.set(it, { side, a0, a1, sit, gap, ...tg.band(e, side, a0, a1, size[k][1 - i(it)], { sit, gap, over }), size: size[k], c: c[k], w: all[k].w, long, end: all[k].end });
    });
  }
  return out;
}
const turnOf = (e, t) => { const by = { up: -90, down: 90, level: 0 }[readsOf(t)]; return round((((e.rot || 0) + by) % 360 + 360) % 360); };
export const cornersOf = (e, t) => (t.r === "frame" ? e.r || 0 : t.r ?? RADIUS);

// What the frame's line is on the path round frame and tabs. An outline only outside a filled shape stays so on that
// path, which has no fill of its own; a picture's border has sharp corners unless it says otherwise; and the lines
// between the tabs and the frame end within the line they meet, so round ends show nowhere, and need no lengthening for
// an outline round them, as flat ones do
function onEdge({ stroke, outline }, base) {
  const type = outline?.type || "outside", kept = base && (base.type === "picture" || base.fill) && (type === "outside" || type === "outside_gaps");
  return { ...(stroke ? { stroke: { ...(base?.type === "picture" ? { join: "miter" } : {}), ...clone(stroke), ...((stroke.dash || "solid") === "solid" ? { cap: "round" } : {}) } } : {}),
    ...(outline ? { outline: { ...clone(outline), ...(kept ? { type: type.replace("outside", "outside_only") } : {}) } } : {}) };
}
const borderOf = (base) => ({ ...(base.type === "picture" ? (base.border ? { stroke: clone(base.border) } : {}) : base.stroke ? { stroke: clone(base.stroke) } : {}), ...(base.outline ? { outline: clone(base.outline) } : {}) });
const bare = (line) => !line?.stroke && !line?.outline;
// The frame's line: the frame's own, or while that's on the path round them all, what it is there now
export function frameLine(g, base = tabBase(g), edge = edgeOf(g)) {
  const own = borderOf(base), was = g.tabs.seen?.line;
  if (!edge || !bare(own)) return own;
  return was && alike(onEdge(was, base), lineLook(edge)) ? clone(was) : lineLook(edge);
}
function wearLine(base, line) {
  if (base.type === "picture") { if (line.stroke) base.border = clone(line.stroke); else delete base.border; } else base.stroke = line.stroke ? clone(line.stroke) : null;
  if (line.outline) base.outline = clone(line.outline); else delete base.outline;
}
// A frame with tabs with its line back on the frame itself: to look at (a copy), or to change (then followTabs draws the
// rest again). Gives the frame
export function opened(g) {
  const base = tabBase(g), edge = edgeOf(g);
  if (edge) { wearLine(base, frameLine(g, base, edge)); g.items = g.items.filter((it) => it !== edge); }
  return base;
}
// What a frame with tabs has as the frame it is: its line on itself, and its group's name and flags. fn changes that in
// place; the tabs and the rest are drawn again after (followTabs)
const FLAGS = ["locked", "hidden"];
export function changeFrame(g, fn) {
  const base = opened(g), corners = g.tabs.on ? radiusOf(base) : 0;
  for (const k of FLAGS) if (g[k]) base[k] = g[k];
  const was = base.name, out = fn(base);
  for (const k of FLAGS) { if (base[k]) g[k] = base[k]; else delete g[k]; delete base[k]; }
  if (base.name !== was) g.name = base.name || "Frame with title tabs";
  if (g.tabs.on && Math.abs(radiusOf(base) - corners) > 1e-3) g.tabs.r = round(radiusOf(base));
  return out;
}
// That frame by itself, as a copy to look at: its line on itself, and locked, hidden and named as its group is
export function frameAlone(g) {
  const base = opened(clone(g));
  for (const k of FLAGS) if (g[k]) base[k] = g[k];
  return base;
}

// Drawing them ----------------------------------------------------------------------------------------

const tinted = (line, strength) => { const { color, swatch } = line?.stroke || line?.outline || {}; return color ? { color, opacity: strength, ...(swatch ? { swatch } : {}) } : null; };
const fillFor = (t, { line, fill }) => (typeof t.fill === "number" ? tinted(line, t.fill) : clone(fill ?? null));
// Page path commands as an object's own path
function ownPath(it, ways, fill) {
  const m = invert(frameMatrix(it.frame, it.rot || 0)), [, , w, h] = it.frame;
  const own = (cmds) => cmds.map(([op, ...v]) => [op, ...[0, 2, 4].filter((i) => i < v.length).flatMap((i) => apply(m, v[i], v[i + 1]).map(round))]);
  return { subpaths: [{ w, h, cmds: ways.flatMap(own), fill, stroke: true }] };
}
// Path commands as the frame and path of a callout's outline, all one path: in `shape`'s frame, or round itself
export function onOne(cmds, shape = null) {
  if (shape) return { frame: [...shape.frame], path: ownPath(shape, [cmds], false) };
  const xs = [], ys = [];
  for (const [, ...v] of cmds) for (let i = 0; i < v.length; i += 2) { xs.push(v[i]); ys.push(v[i + 1]); }
  const [x, y] = [Math.min(...xs), Math.min(...ys)].map(round), frame = [x, y, Math.max(round(Math.max(...xs) - x), 1e-3), Math.max(round(Math.max(...ys) - y), 1e-3)];
  return { frame, path: ownPath({ frame }, [cmds], false) };
}
// Every tab of a group placed on its frame's outline (e: a calloutgeom end) and given its look: line and fill are the
// frame's now, was: as they were ({line, fill}), to tell what the user changed on a tab itself. fused: the group is in
// one whose outlines are fused, so its tabs are closed shapes that fuse with the frame. Gives those that join the
// frame's outline as tabgeom draws them (ways), and the tabs by whether they do
export function layTabs(g, e, { line, fill, was = null, fused = false }) {
  const tabs = tabsOf(g), joined = [], own = [], ways = [];
  for (const { tab } of tabs) if (tab.pad) tab.pad = tab.pad.map(round);
  const at = setOut(e, tabs, g.tabs?.rows);
  tabs.forEach((it, n) => {
    const t = it.tab, s = at.get(it), side = tg.sideOf(e, s.side), r = Math.min(cornersOf(e, t), s.size[0] / 2, s.size[1] / 2), join = t.join !== false, pad = t.pad || (t.pad = insetsOf(it).map(round));
    adoptLook(it, was, { line, fill });
    t.n = n;
    const c = side.at((s.a0 + s.a1) / 2, (s.lo + s.hi) / 2), size = s.size.map(round), more = wordsSize(it).map((v, i) => (size[i] - v - pad[i] - pad[i + 2]) / 2), room = spareRoom(it.text, more);
    Object.assign(it, { frame: [round(c[0] - size[0] / 2), round(c[1] - size[1] / 2), ...size], rot: turnOf(e, t), flip_h: false, flip_v: false });
    it.text = { ...it.text, insets: pad.map((v, i) => round(v + room[i])) };
    delete it.adj;
    let meets = tg.tabOn(e, { ...s, r, round: join ? t.round || 0 : 0 });
    if (fused && join && meets.on) {   // (a line between them is kept by a hair's gap; with none, it reaches into the frame)
      const lift = s.sit === "out" && t.between !== false ? CLEAR : 0, deep = lift || s.sit !== "out" ? 0 : r + Math.max(e.r || 0, 1);
      meets = { ...meets, region: tg.tabOn(e, { ...s, r, lo: s.lo + lift - deep, hi: s.hi + lift, gap: 1 }).box };
    }
    const flat = !meets.on || (!join && [meets.a, meets.b].every((q) => Math.abs(side.to(q.p)[1]) < 1e-3));
    if (flat) {
      Object.assign(it, { geom: "rect", rounding: Math.min(Math.round(((2 * r) / Math.min(...size)) * 1e6) / 1e6, 1) });
      delete it.path;
      if (!it.rounding) delete it.rounding;
    } else {
      it.geom = "custom";
      it.path = ownPath(it, [meets.region], true);
      delete it.rounding;
    }
    if (t.fill !== "own") it.fill = fillFor(t, { line, fill });
    const look = join ? (fused ? line : null) : t.line || line;
    it.stroke = look?.stroke ? clone(look.stroke) : null;
    if (look?.outline) it.outline = clone(look.outline); else delete it.outline;
    (join && !fused ? joined : own).push(it);
    if (join && !fused) ways.push({ ...meets, between: t.between, tab: it });
  });
  return { joined, own, ways };
}
// What the user gave a tab itself, by its own Style tab: a line or a fill of its own from then on
function adoptLook(it, was, now) {
  const t = it.tab, look = lineLook(it), known = (from) => from && alike(fillFor(t, from), it.fill ?? null);
  if (t.join === false && !bare(look) && !alike(look, lineLook(t.line || now.line || {})) && (t.line || (was?.line && !alike(look, lineLook(was.line))))) t.line = look;
  if (t.fill !== "own" && was && !known(was) && !known(now)) t.fill = "own";
}
// A tab given the fill and the line its settings say, once those have changed (so they aren't taken for ones given to it
// by hand)
export function dress(g, it) {
  const was = g.tabs?.seen || {}, t = it.tab, line = t.join === false ? t.line || was.line || {} : {};
  if (t.fill !== "own") it.fill = fillFor(t, was);
  it.stroke = line.stroke ? clone(line.stroke) : null;
  if (line.outline) it.outline = clone(line.outline); else delete it.outline;
}
// A frame made for its tabs goes round what it was made for, until it's moved by hand
function follow(T, base, find) {
  if (!T.on) return;
  const on = T.on.map(find).filter((it) => it && !it.hidden), now = [...base.frame, base.rot || 0], off = (a, b) => a.some((v, i) => Math.abs(v - b[i]) > 0.02);
  let fit = on.length && !T.hand ? fitFrame(on, T.margin || [4, 4, 4, 4]) : null, to = fit && [...fit.frame, fit.rot || 0];
  if (to && T.at && off(now, T.at) && off(now, to)) {   // (made larger or smaller, still round them: more or less room inside. Moved off them, it stays there)
    const [x, y, w, h] = fitFrame(on, [0, 0, 0, 0]).frame, [X, Y, W, H] = base.frame, m = [x - X, y - Y, X + W - x - w, Y + H - y - h].map(round);
    if (!(base.rot || 0) && !fit.rot && m.every((v) => v >= -0.01)) { T.margin = m; fit = fitFrame(on, m); to = [...fit.frame, 0]; } else T.hand = true;
  }
  if (T.hand) to = null;
  else if (to) {
    Object.assign(base, { frame: fit.frame, rot: fit.rot || 0 });
    if (T.r && base.geom === "rect") base.rounding = Math.min(round((2 * T.r) / Math.min(...fit.frame.slice(2))), 1);
  }
  T.at = [...base.frame, base.rot || 0].map(round);
}
function draw(g, find, fused) {
  const base = tabBase(g), T = g.tabs, had = edgeOf(g);
  follow(T, base, find);
  const line = frameLine(g, base, had), fill = base.type === "picture" ? null : base.fill || null, e = endOf(base), apart = (fused && base.type !== "picture") || !canTab({ ...base, part: undefined });   // (made another shape since: the tabs stand by it)
  const { joined, own, ways } = layTabs(g, e, { line, fill, was: T.seen, fused: apart });
  let edge = null;
  if (ways.length && !bare(line)) {
    edge = Object.assign(had || { id: `${g.id}-edge`, type: "shape", part: "edge", name: "Outline" }, { geom: "custom", fill: null, frame: [...base.frame], rot: base.rot || 0, flip_h: false, flip_v: false, stroke: null }, onEdge(line, base));
    if (!line.outline) delete edge.outline;
    edge.path = ownPath(edge, tg.outline(e, ways), false);
    wearLine(base, {});
  } else wearLine(base, line);
  T.seen = { line, ...(fill ? { fill: clone(fill) } : {}) };
  if (base.rot) g.rot = base.rot; else delete g.rot;
  // (whatever else is in the group stays under the frame, or over it)
  const i = g.items.indexOf(base), rest = (list) => list.filter((it) => !it.tab && it.part !== "edge");
  g.items = [...rest(g.items.slice(0, i)), base, ...joined, ...(edge ? [edge] : []), ...own, ...rest(g.items.slice(i + 1))];
}

// Every frame with tabs among a page's objects drawn again: its tabs where its sides are now, as big as their words.
// One whose frame has gone is a plain group; one with no tabs left is its frame again
export function followTabs(items) {
  const all = [...listed(items)];
  if (!all.some(([it]) => it.tabs && !it.callout)) return;
  const byId = new Map(all.map(([it]) => [it.id, it])), todo = new Map();
  const visit = (list, fused) => {
    for (const it of [...list]) {
      if (it.type !== "group") continue;
      if (it.tabs && !it.callout) {
        if (!tabBase(it)) plainly(it);
        else if (!tabsOf(it).length) { untab(items, list, it); continue; }
        else todo.set(it, fused);
      }
      visit(it.items, (fused || !!it.fuse) && !it.clip);
    }
  };
  visit(items, false);
  // (a frame round others with title tabs is drawn once they are)
  const go = (g) => {
    const fused = todo.get(g);
    if (!todo.delete(g)) return;
    for (const it of (!g.tabs.hand && g.tabs.on) || []) if (byId.has(it)) for (const [x] of listed([byId.get(it)])) go(x);
    draw(g, finder(g, byId), fused);
  };
  for (const g of [...todo.keys()]) go(g);
}
// What a frame's made round, by id: not its own objects, nor what goes by those itself (a callout to one of its tabs, a
// line attached to it), which would send it off for good
function finder(g, byId) {
  const own = new Set([...listed([g])].map(([x]) => x.id)), leans = (id, seen = new Set()) => {
    if (own.has(id)) return true;
    if (seen.has(id) || !byId.has(id)) return false;
    seen.add(id);
    const it = byId.get(id), by = [...(it.callout ? [...(it.callout.from?.on || []), ...(it.callout.to?.on || [])] : []), ...(it.tabs?.on || []), it.start_link?.item, it.end_link?.item, ...(it.items || []).map((x) => x.id)];
    return by.some((x) => x && leans(x, seen));
  };
  return (id) => (leans(id) ? null : byId.get(id));
}
// Whether a frame made round some objects isn't round them any more: those that go by others themselves (callouts, lines
// attached to them) are only where they go once the rest is
export function tabsBehind(items) {
  const all = [...listed(items)].map(([it]) => it), round_ = all.filter((g) => isTabbed(g) && g.tabs.on && !g.tabs.hand), byId = round_.length && new Map(all.map((it) => [it.id, it]));
  return round_.some((g) => {
    const on = g.tabs.on.map(finder(g, byId)).filter((it) => it && !it.hidden), fit = on.length && fitFrame(on, g.tabs.margin || [4, 4, 4, 4]);
    return fit && fit.frame.some((v, i) => Math.abs(v - tabBase(g).frame[i]) > 1e-3);
  });
}
// A callout's tabs with its frame gone (hidden, or it's another kind of callout now) wait in its key, and come back
// with that
export function stowTabs(g, framed) {
  if (framed) {
    if (!g.tabs?.away) return;
    g.items.push(...g.tabs.away);
    delete g.tabs.away;
  } else if (g.items.some((it) => it.tab)) {
    (g.tabs ||= {}).away = [...(g.tabs.away || []), ...tabsOf(g)];
    g.items = g.items.filter((it) => !it.tab);
  }
}

// Making and taking apart -----------------------------------------------------------------------------

// A frame (or a picture) as a group with room for tabs, in its place in its list
export function wrap(list, base) {
  const g = { id: uid("it"), type: "group", name: base.name && base.type !== "picture" ? base.name : "Frame with title tabs", tabs: {}, items: [base] };
  for (const k of ["locked", "hidden"]) if (base[k]) { g[k] = base[k]; delete base[k]; }
  base.part = "base";
  list.splice(list.indexOf(base), 1, g);
  return g;
}
// What a tab looks like, without its words and where it is: for the next one, Match and Paste Style. Where its words are
// in it goes too (BODY, and its paragraphs' align)
const KEYS = ["sit", "gap", "over", "end", "r", "join", "between", "round", "pad", "w", "h", "fill", "line"], PARA = ["align", "line_spacing", "space_before", "space_after"], PLAIN = ["italic", "bold", "baseline", "underline"];
const BODY = ["anchor", "anchor_by", "shift"];
const only = (o, keys) => Object.fromEntries(keys.filter((k) => o?.[k] !== undefined).map((k) => [k, clone(o[k])]));
export function tabLook(it) {
  const p = it.text?.paragraphs?.[0], { t, ...run } = p?.runs?.[0] || {};   // eslint-disable-line no-unused-vars
  return { tab: { ...only(it.tab, KEYS), ...(it.tab.reads === "level" ? { reads: "level" } : {}) }, ...(it.tab.fill === "own" ? { fill: clone(it.fill ?? null) } : {}),
    text: { run: Object.fromEntries(Object.entries(clone(run)).filter(([k]) => !["italic", "underline", "baseline"].includes(k))), para: only(p, PARA), body: only(it.text, BODY) } };
}
// colour: false: a tab with colours of its own keeps them
export function wearTab(g, it, look, { colour = true } = {}) {
  const own = it.tab.fill === "own" && look.tab.fill === "own", { reads } = it.tab;
  it.tab = { ...only(it.tab, ["side", "at", "n"]), ...(reads && reads !== "level" ? { reads } : {}), ...clone(look.tab) };
  if (look.tab.fill === "own" && (colour || !own)) it.fill = clone(look.fill ?? null);
  dress(g, it);
  if (look.text?.body && it.text) for (const k of BODY) { if (look.text.body[k] !== undefined) it.text[k] = clone(look.text.body[k]); else if (k === "shift") delete it.text[k]; }
  for (const p of it.text?.paragraphs || []) {
    Object.assign(p, clone(look.text?.para || {}));
    p.runs = (p.runs || []).map((r) => ({ ...clone(look.text?.run || {}), t: r.t, ...Object.fromEntries(PLAIN.filter((k) => r[k]).map((k) => [k, r[k]])), ...(colour ? {} : only(r, ["color", "swatch"])) }));
  }
}
// The first tab's look, on a frame with this line: small round corners, joined to the frame with a line between, room
// for that line inside it, and its words in the middle by their capitals
export function firstLook(line = {}, run = {}) {
  const size = run.size || 6, reach = (line.stroke?.width || 0) / 2 + (line.outline ? line.outline.width ?? 1 : 0), tall = round(Math.max(PAD[1], reach + 0.2));
  return { tab: { r: RADIUS, pad: [PAD[0], tall, PAD[0], tall] }, text: { run: { font: "Helvetica", size, color: "#000000", ...run }, para: {}, body: { anchor_by: "caps" } } };
}
export function newTab(look, { side = 0, at = 0.5, words = "Title" } = {}) {
  upgradeLook(look);
  const run = { font: "Helvetica", size: 6, color: "#000000", ...clone(look.text?.run || {}) }, tab = { side, at, ...clone(look.tab) }, pad = tab.pad ||= firstLook({}, run).tab.pad;
  return { id: uid("it"), type: "shape", geom: "rect", name: "Title tab", frame: [0, 0, round(words.length * run.size * 0.5 + pad[0] + pad[2]), round(run.size * 1.21 + pad[1] + pad[3])], rot: 0, stroke: null, fill: clone(look.fill ?? null), tab,
    text: { paragraphs: [{ align: "ctr", ...clone(look.text?.para || {}), runs: [{ ...run, t: words }] }], insets: [...pad], wrap: false, anchor: "ctr", autofit: "shape", anchor_by: "caps", ...clone(look.text?.body || {}) } };
}
// A tab's box on the page, for one placed as s (setOut) says
export function boxAt(e, s) {
  const side = tg.sideOf(e, s.side), q = [[s.a0, s.lo], [s.a1, s.lo], [s.a1, s.hi], [s.a0, s.hi]].map((v) => side.at(...v)), xs = q.map((v) => v[0]), ys = q.map((v) => v[1]);
  return [Math.min(...xs), Math.min(...ys), Math.max(...xs), Math.max(...ys)];
}
// How far a frame's tabs are past its box on the left, top, right and bottom of the page (none: 0)
export function tabsOut(g) {
  const base = tabBase(g), out = [0, 0, 0, 0];
  if (!base) return out;
  const e = endOf(base), b = itemBBox(base);
  for (const s of setOut(e, tabsOf(g), g.tabs.rows).values()) boxAt(e, s).forEach((v, i) => { out[i] = Math.max(out[i], i < 2 ? b[i] - v : v - b[i]); });
  return out;
}
// A place along a side for another tab: the middle, an end, or between those; null with no room for it among the
// others. taken: page boxes to keep clear of, such as a panel's letter
export function roomFor(g, e, it, side, taken = []) {
  const others = tabsOf(g).filter((x) => x !== it && rowKey(x.tab) === rowKey({ ...it.tab, side })), rows = g.tabs?.rows, set = setOut(e, others, rows);
  if (rows?.[rowKey({ ...it.tab, side })]?.how) return 0.5;
  const clear = (at) => {
    const one = { ...it, tab: { ...it.tab, side, at } }, s = setOut(e, [one]).get(one), box = boxAt(e, s);
    return others.every((x) => Math.abs(set.get(x).c - s.c) >= (set.get(x).w + s.w) / 2 + APART) && taken.every((b) => b[0] >= box[2] || b[2] <= box[0] || b[1] >= box[3] || b[3] <= box[1]);
  };
  return [0.5, 1, 0, 0.75, 0.25].find(clear) ?? null;
}
// A tab for a group with a frame, put where there's room; with none, its row is spaced evenly. e: its frame
export function addTab(g, e, look, { side = 0, words, taken } = {}) {
  const it = newTab(look, { side, words }), at = roomFor(g, e, it, side, taken), key = rowKey(it.tab);
  it.tab.n = tabsOf(g).length;
  if (at === null) ((g.tabs ||= {}).rows ||= {})[key] = { ...g.tabs.rows[key], how: "even" };
  else it.tab.at = at;
  g.items.push(it);
  return it;
}
// A tab put before or after others in the order they read; the numbers are put right as they're drawn
export function putTab(g, it, to) {
  const list = tabsOf(g).filter((x) => x !== it);
  list.splice(to, 0, it);
  list.forEach((x, n) => { x.tab.n = n; });
}

const drop = (it, ...keys) => { for (const k of keys) delete it[k]; return it; };
function plainly(g) {
  delete g.tabs;
  for (const it of g.items) { if (it.tab) plainTab(it); drop(it, "part"); }
}
// A tab as an ordinary object: a box with words in it, or a text box where there's only the words to see
export function plainTab(it) {
  drop(it, "tab");
  if (!seen(it.fill) && !it.stroke && !it.outline) { drop(it, "path", "rounding"); Object.assign(it, { geom: "rect", textbox: true, fill: null }); } else it.text = { ...it.text, autofit: "none" };
  return it;
}
// The frame on its own again, as it was before it had tabs, with the rest of the group's objects beside it (one made
// for its tabs goes with them: gone). What went with the group (a label's panel, a line's end) goes with the frame
export function untab(items, list, g, gone = false) {
  const base = opened(g);
  return replace(items, list, g, base, g.items.filter((it) => !it.tab && !(gone && it === base)));
}
// The plain objects a frame with tabs is, to take its place and look the same: the frame, its tabs, and where they were
// joined their outline as a freeform (the frame itself, if there's nothing else of it to see)
export function dissolveTabs(items, list, g) {
  const base = tabBase(g), edge = edgeOf(g), alone = edge && base.type !== "picture" && !seen(base.fill) && !hasWords(base);
  for (const it of g.items) if (it.tab) plainTab(it);
  if (alone) { edge.id = base.id; edge.name = base.name || edge.name; g.items = g.items.filter((it) => it !== base); }
  return replace(items, list, g, alone ? edge : base, g.items);
}
function replace(items, list, g, base, out) {
  for (const it of [base, ...out]) drop(it, "part");
  for (const k of ["locked", "hidden"]) if (g[k]) for (const it of out) it[k] = g[k];
  list.splice(list.indexOf(g), 1, ...out);
  for (const [it] of listed(items)) {
    if (it.attach?.to === g.id) it.attach.to = base.id;
    for (const k of ["start_link", "end_link"]) if (it[k]?.item === g.id) it[k] = { ...it[k], item: base.id };
    for (const on of [it.callout?.from?.on, it.callout?.to?.on, it.tabs?.on]) if (on?.includes(g.id)) on.splice(on.indexOf(g.id), 1, base.id);
  }
  return { base, out };
}
// One tab as an ordinary object, over the group in its list, with a line round it if it had the frame's
export function releaseTab(g, it, list) {
  const line = isTabbed(g) ? frameLine(g) : g.tabs?.seen?.line || {}, joined = it.tab.join !== false;
  g.items = g.items.filter((x) => x !== it);
  if (joined && line.stroke) { it.stroke = clone(line.stroke); if (line.outline) it.outline = clone(line.outline); }
  list.splice(list.indexOf(g) + 1, 0, plainTab(it));
  return it;
}

// With the frame ---------------------------------------------------------------------------------------

// The frame mirrored: its tabs on the other side, or as far from the other end. axis: 0 left to right, 1 top to bottom
export function mirrorTabs(g, axis) {
  const other = (s) => (axis ? [2, 1, 0, 3] : [0, 3, 2, 1])[s], along = (s) => s % 2 === axis, rows = g.tabs?.rows || {};
  const every = [...tabsOf(g), ...(g.tabs?.away || [])], moved = new Map();
  for (const key of new Set(every.map((it) => rowKey(it.tab)))) if (along(+key[0])) {   // (their order along it too)
    const list = every.filter((it) => rowKey(it.tab) === key), n = list.map((it) => it.tab.n);
    list.forEach((it, i) => moved.set(it, n[n.length - 1 - i]));
  }
  for (const it of every) {
    const s = sideOf(it.tab);
    if (along(s)) { it.tab.at = 1 - (it.tab.at ?? 0.5); if (moved.get(it) !== undefined) it.tab.n = moved.get(it); } else it.tab.side = other(s);
  }
  if (g.tabs?.rows) g.tabs.rows = Object.fromEntries(Object.entries(rows).map(([key, row]) => [`${along(+key[0]) ? key[0] : other(+key[0])}${key.slice(1)}`, { ...row, ...(along(+key[0]) && row.at !== undefined ? { at: 1 - row.at } : {}) }]));
}
// Its sizes with text and lines scaled by `by` (canvas.scaleLooks): a tab's, and its group's
const wider = (line, by) => { for (const part of ["stroke", "outline"]) if (line?.[part]?.width) line[part] = { ...line[part], width: by(line[part].width) }; };
export function scaleTab(t, by) {
  for (const k of ["gap", "end", "r", "round", "w", "h"]) if (typeof t[k] === "number") t[k] = by(t[k]);
  if (t.pad) t.pad = t.pad.map(by);
  wider(t.line, by);
}
export function scaleRows(T, by) {
  for (const row of Object.values(T.rows || {})) if (row.gap) row.gap = by(row.gap);
  if (T.margin) T.margin = T.margin.map(by);
  if (T.r) T.r = by(T.r);
  wider(T.seen?.line, by);
}
// A copy's ids (canvas.copyItems)
export function remapTabs(g, ids) {
  if (g.tabs?.on) g.tabs.on = g.tabs.on.map((id) => ids.get(id) || id);
  for (const it of g.tabs?.away || []) it.id = uid("it");
}

// The side of a frame nearest to page point p, and how far off its edge that is; was: the side so far, kept until
// another is clearly nearer (by `by` points)
export function nearSide(e, p, was = null, by = 0) {
  const away = [0, 1, 2, 3].map((i) => { const s = tg.sideOf(e, i), [a, y] = s.to(p); return Math.hypot(Math.max(-a, a - s.long, 0), y); }), best = away.indexOf(Math.min(...away)), side = was !== null && away[was] - away[best] <= by ? was : best;
  return { side, away: away[side] };
}
// Where a tab with its middle at page point p would be along a side: {side, at, c (its middle along the side, in
// reading order), w, long, end}
export function placeOn(e, it, side, p) {
  const one = { ...it, tab: { ...it.tab, side } }, s = setOut(e, [one]).get(one), a = tg.sideOf(e, side).to(p)[0], c = side > 1 ? s.long - a : a;
  return { side, at: tg.shareOf(c, s.w, s.end, s.long), c, w: s.w, long: s.long, end: s.end };
}
