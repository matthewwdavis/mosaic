// Make Title Tab on ones drawn by hand: a small box on a frame's edge with its words in it or over it, beside the frame
// or fused with it. Each becomes a live tab of that frame where it was, if it looks the same then.
//
// tabsAmong(items, ids) reads and changes nothing: the frames found, each with its boxes and their words. adoptTabs makes
// them live, one frame at a time, each on a copy that's kept only if every tab on it is where its box was, its words
// where they were, and nothing that lay between is over or under another thing than before.
import { apply, clone, frameMatrix, itemBBox, parseHex } from "./util.js";
import * as tg from "./tabgeom.js";
import { leaves, removeAll } from "./calloutadopt.js";
import { endOf, hasWords, isCallout, isLeader, listed, radiusOf, round, targetEnd } from "./callout.js";
import { fuseLook, fusedIn, lineOf } from "./fuse.js";
import { alike, canTab, dress, endFor, followTabs, isTabbed, rowKey, tabsOf, wrap } from "./tabs.js";

const TALL = 40, OFF = 2.5, INSIDE = 4;   // a tab's box is no deeper than this, nor further off its frame's edge outside, or inside (pt)
const TOUCH = 0.01;                       // shapes this near fuse into one (fuse.TOUCH)
const SAME = 0.06;                        // moved by less than this looks the same (pt)

const far = (p, q) => Math.hypot(p[0] - q[0], p[1] - q[1]);
const seen = (fill) => !!fill && (fill.opacity ?? 1) > 0;
const mid = (it) => apply(frameMatrix(it.frame, it.rot || 0), it.frame[2] / 2, it.frame[3] / 2);
const corners = (it) => { const m = frameMatrix(it.frame, it.rot || 0), [, , w, h] = it.frame; return [[0, 0], [w, 0], [w, h], [0, h]].map((p) => apply(m, ...p)); };
const turn = (a, b) => ((((a || 0) - (b || 0)) % 360) + 360) % 360;
const quarter = (a) => { const q = Math.round(a / 90); return Math.abs(a - q * 90) < 0.05 ? q % 4 : null; };
// Whether a page point is in a box, or no more than `by` outside it
function isIn(it, p, by) {
  const e = tg.sideOf(endOf({ ...it, geom: "rect" }), 0), [a, y] = e.to(p);
  return a >= -by && a <= it.frame[2] + by && y <= by && y >= -it.frame[3] - by;
}
const boxy = (it) => it.type === "shape" && ["rect", "roundRect"].includes(it.geom || "rect") && !it.tab && !it.part;
const drawn = (it) => seen(it.fill) || !!it.stroke || !!it.outline;
const justWords = (it) => boxy(it) && hasWords(it) && !drawn(it);
// (a panel's letter in a box, and a box of several lines, are what they are)
const title = (it) => { const lines = it.text.paragraphs.map((p) => (p.runs || []).map((r) => r.t).join("").trim()).filter(Boolean); return lines.length <= 2 && !/^\(?[A-Za-z][).]?$/.test(lines.join("")); };

// Where a box is on one side of a frame: {side, a0, a1, lo, hi (tabgeom's), sit, off: how far off the edge, long}; null
// where it isn't on it
function onSide(e, box, side) {
  const s = tg.sideOf(e, side), q = corners(box).map((p) => s.to(p)), a = q.map((v) => v[0]), y = q.map((v) => v[1]);
  const [a0, a1, lo, hi] = [Math.min(...a), Math.max(...a), Math.min(...y), Math.max(...y)];
  if (hi - lo > Math.min(TALL, 0.6 * (side % 2 ? e.w : e.h)) || a0 < -1 || a1 > s.long + 1) return null;
  const sit = lo > -0.02 ? "out" : hi > 0.02 ? "across" : "in", off = sit === "out" ? Math.max(lo, 0) : sit === "in" ? Math.max(-hi, 0) : 0;
  return off > (sit === "in" ? INSIDE : OFF) ? null : { side, a0, a1, lo, hi, sit, off, long: s.long };
}
const place = (e, box) => (quarter(turn(box.rot, e.rot)) === null ? null : [0, 1, 2, 3].map((i) => onSide(e, box, i)).filter(Boolean).sort((a, b) => a.off - b.off || a.side - b.side)[0] || null);

// The frames among the objects chosen with tabs drawn by hand on them: [{frame: its id, g: that of the group or callout
// whose frame it is, where it can have tabs already, tabs: [{box: its id, words: the object with its words}]}]
export function tabsAmong(items, ids) {
  const all = leaves(items), picked = all.filter(({ it, groups }) => ids.has(it.id) || groups.some((g) => ids.has(g.id))).map(({ it }) => it), frames = [];
  for (const [g] of listed(items)) {
    if (g.type !== "group" || !ids.has(g.id)) continue;
    if (isTabbed(g)) { const base = g.items.find((x) => x.part === "base"); frames.push({ g: g.id, it: base, e: endOf(base) }); }
    if (isCallout(g) && !isLeader(g) && g.callout.to?.frame && g.callout.to.show !== false) frames.push({ g: g.id, it: g, e: targetEnd(g.callout.to) });
  }
  for (const it of picked) if (canTab(it) && (drawn(it) || it.type === "picture") && !hasWords(it)) frames.push({ g: null, it, e: endOf(it) });
  const out = new Map(), used = new Set(), area = (f) => f.e.w * f.e.h;
  for (const box of picked) {
    if (!boxy(box) || !drawn(box)) continue;
    const words = hasWords(box) ? box : all.map(({ it }) => it).filter((x) => !used.has(x.id) && justWords(x) && isIn(box, mid(x), 0.5)).sort((a, b) => far(mid(a), mid(box)) - far(mid(b), mid(box)))[0];
    if (!words || !title(words)) continue;
    const on = frames.filter((f) => f.it !== box && area(f) > 2.5 * box.frame[2] * box.frame[3]).map((f) => ({ ...f, at: place(f.e, box) })).filter((f) => f.at).sort((a, b) => a.at.off - b.at.off || area(a) - area(b))[0];
    if (!on) continue;
    const key = on.g || on.it.id;
    if (!out.has(key)) out.set(key, { frame: on.it.id, g: on.g, tabs: [] });
    out.get(key).tabs.push({ box: box.id, words });
    used.add(words.id);
  }
  return [...out.values()].filter((f) => ![...out.values()].some((o) => o.tabs.some((t) => t.box === f.frame)));   // (a box with a smaller one on it isn't a frame and a tab)
}
// An object's words by themselves, to have how big they are worked out
export const bareSize = (it) => ({ id: `${it.id}-words`, type: "shape", geom: "rect", textbox: true, frame: [0, 0, 1, 1], rot: 0, fill: null, stroke: null, text: { ...clone(it.text), insets: [0, 0, 0, 0], wrap: false, autofit: "shape" } });

// Each frame's tabs live on `items` (changed in place), sizeOf(id): how big the words of an object are. Gives {made:
// [{g, tabs: their ids}], why: why others weren't, if any}
export function adoptTabs(items, found, sizeOf) {
  const made = [];
  let why = "";
  for (const f of found) {
    let got = null;
    for (const neat of [true, false]) {   // (first with those of one width as a row that keeps to it; else each just as it is)
      const trial = clone(items);
      got = takeIn(trial, f, sizeOf, neat);
      if (got.why) continue;
      items.splice(0, items.length, ...trial);
      made.push(got);
      break;
    }
    why ||= got.why || "";
  }
  return { made, why };
}

const find = (items, id) => [...listed(items)].find(([it]) => it.id === id)?.[0];
const listOf = (items, it) => [...listed(items)].find(([x]) => x === it)?.[1];
// The middle of an object's words on the page
function wordsAt(it, size) {
  const [l, t, r, b] = it.text.insets || [7.2, 3.6, 7.2, 3.6], [, , w, h] = it.frame, al = it.text.paragraphs[0]?.align || "l", an = it.text.anchor || "t";
  const x = al === "ctr" ? (l + w - r) / 2 : al === "r" ? w - r - size[0] / 2 : l + size[0] / 2, y = an === "ctr" ? (t + h - b) / 2 : an === "b" ? h - b - size[1] / 2 : t + size[1] / 2;
  return apply(frameMatrix(it.frame, it.rot || 0), x, y);
}

function takeIn(items, f, sizeOf, neat) {
  let g = f.g && find(items, f.g);
  const frame = find(items, f.frame), boxes = f.tabs.map((t) => find(items, t.box)), words = f.tabs.map((t) => find(items, t.words.id));
  if (!frame || [...boxes, ...words].some((x) => !x)) return { why: "One of them isn’t there any more" };
  const callout = g && isCallout(g), e = callout ? targetEnd(g.callout.to) : endOf(frame), uses = new Set([...boxes, ...words].map((x) => x.id)), sizes = words.map((x) => sizeOf(x.id));
  const was = boxes.map((b, i) => ({ q: corners(b), c: wordsAt(words[i], sizes[i]) }));
  let joined = boxes.map(() => false), corner = 0;
  if (!g) {
    // Fused with boxes of its own, and nothing else: that group is the frame with tabs. Else a group in the frame's place
    const all = leaves(items), round = (it) => all.find((x) => x.it === it)?.groups || [], fuses = (it) => round(it).findLast((k) => fusedIn(k)), fused = fuses(frame);
    if (boxes.some((b) => fuses(b) && fuses(b) !== fused)) return { why: "It’s fused with something else than its frame" };
    joined = boxes.map((b) => !!fused && fuses(b) === fused);
    const whole = fused && leaves(fused.items).every(({ it }) => it === frame || uses.has(it.id)) && fused;
    if (!moveTo(items, whole || frame, frame, [...boxes, ...words])) return { why: "Something lies between the tab and its frame, over one of them and under the other" };
    if (whole) {
      g = whole;
      corner = g.fuse_round || 0;
      const { edge, fill } = fuseLook(fusedIn(g), g);
      if (frame.type !== "picture") Object.assign(frame, { stroke: clone(edge?.stroke ?? null), fill: clone(fill?.fill ?? null), part: "base" });
      else {   // (a picture's border takes the fused line, its fade kept; it has no fill)
        const line = edge === frame ? null : lineOf(edge);
        if (line) frame.border = { ...line, ...(frame.border?.fade ? { fade: true } : {}) };
        frame.part = "base";
      }
      if (edge?.outline) frame.outline = clone(edge.outline); else if (edge !== frame) delete frame.outline;
      for (const k of ["fuse", "fuse_round", "fuse_colors", "fuse_dashes", "fuse_hide", "fuse_lines", "fuse_fills", "fuse_line", "fuse_fill"]) delete g[k];
      Object.assign(g, { tabs: {}, items: [frame], name: g.name || frame.name || "Frame with title tabs" });
    } else g = wrap(listOf(items, frame), frame);
    for (const [it] of listed(items)) if (it.attach?.to === frame.id) it.attach.to = g.id;   // (a label on the frame is on the frame and its tabs)
  }
  const picture = frame.type === "picture", now = callout ? g.tabs?.seen || {} : { line: picture ? { stroke: frame.border, outline: frame.outline } : { stroke: frame.stroke, outline: frame.outline }, fill: picture ? null : frame.fill };
  const n = tabsOf(g).length, tabs = boxes.map((b, i) => liveTab(e, b, words[i], sizes[i], was[i].c, { ...now, joined: joined[i], corner, n: n + i }));
  if (tabs.some((t) => !t)) return { why: "Its words are turned another way than its box" };
  if (tabs.some((t) => t.tab.pad.some((v) => v < -0.8))) return { why: "Its words don’t fit in its box on one line" };
  if (neat) rowOf(g, tabs, e);
  if (![...listed(items)].some(([it]) => it.id === g.id)) return { why: "One of them isn’t there any more" };
  removeAll(items, uses);
  g.items.push(...tabs);
  if (!callout) {
    const T = g.tabs, had = T.seen;
    T.seen ||= { line: clone(now.line), ...(now.fill ? { fill: clone(now.fill) } : {}) };
    for (const t of tabs) dress(g, t);
    if (!had) delete T.seen;
    followTabs(items);
    if (tabs.some((t, i) => moved(t, was[i], joined[i]))) return { why: "It would look different as a live tab, so it’s left as it is" };
  }
  return { g: g.id, tabs: tabs.map((t) => t.id) };
}
// A tab where a box is, its words where they are: what's round them there is the room it has. c: the words' middle
function liveTab(e, box, words, size, c, { line, fill, joined, corner, n }) {
  const p = place(e, box), reads = { 0: "level", 1: "down", 3: "up" }[quarter(turn(words.rot, e.rot))];
  if (!p || !reads || (p.side % 2 === 0 && reads !== "level")) return null;
  const s = tg.sideOf(e, p.side), t = { side: p.side }, m = s.to(c), a = (-(words.rot || 0) * Math.PI) / 180;
  // The box from the words' middle, as they read (its foot on the edge, where it's joined to that)
  const ends = [[p.a0, joined && p.sit === "out" ? 0 : p.lo], [p.a1, p.hi]].map(([x, y]) => { const v = [0, 1].map((i) => s.d[i] * (x - m[0]) + s.n[i] * (y - m[1])); return [v[0] * Math.cos(a) - v[1] * Math.sin(a), v[0] * Math.sin(a) + v[1] * Math.cos(a)]; });
  const [xs, ys] = [0, 1].map((i) => ends.map((v) => v[i]).sort((x, y) => x - y));
  t.pad = [-xs[0] - size[0] / 2, -ys[0] - size[1] / 2, xs[1] - size[0] / 2, ys[1] - size[1] / 2].map(round);
  if (p.side % 2 && reads !== (p.side === 3 ? "up" : "down")) t.reads = reads;
  if (p.sit !== "out") t.sit = p.sit;
  if (p.sit === "across") t.over = Math.round((p.hi / (p.hi - p.lo)) * 1e6) / 1e6;
  else if (!joined && p.off > 0.02) t.gap = round(p.off);
  const wide = p.a1 - p.a0, along = (p.a0 + p.a1) / 2, at = p.side > 1 ? p.long - along : along, end = endFor(e, p.side), least = Math.min(at, p.long - at) - wide / 2;
  if (Math.abs(at - p.long / 2) < 0.02) t.at = 0.5;
  else if (least >= end - 1e-3) t.at = Math.round(tg.shareOf(at, wide, end, p.long) * 1e6) / 1e6;
  else Object.assign(t, { end: round(least), at: at < p.long / 2 ? 0 : 1 });
  t.r = Math.round(radiusOf(box) * 1e4) / 1e4;
  if (joined) {
    if (corner) t.round = corner;
    if (p.sit === "across" || p.off <= TOUCH) t.between = false;
  } else {
    const ink = line?.stroke || line?.outline, plain = !box.fill?.gradient && ink && parseHex(box.fill?.color) === parseHex(ink.color) && (box.fill.swatch || null) === (ink.swatch || null);
    t.join = false;
    if (!sameLine(box, line || {})) t.line = { ...(box.stroke ? { stroke: clone(box.stroke) } : {}), ...(box.outline ? { outline: clone(box.outline) } : {}) };
    if (!alike(seen(box.fill) ? box.fill : null, seen(fill) ? fill : null)) t.fill = seen(box.fill) && plain ? box.fill.opacity ?? 1 : "own";
  }
  return { id: box.id, type: "shape", geom: "rect", name: box.name && !/^(rounded )?rectangle/i.test(box.name) ? box.name : "Title tab", frame: [0, 0, round(size[0] + t.pad[0] + t.pad[2]), round(size[1] + t.pad[1] + t.pad[3])], rot: 0, stroke: null, fill: seen(box.fill) ? clone(box.fill) : null, tab: { ...t, n },
    text: { ...plainText(words.text), insets: [...t.pad], wrap: false, anchor: "ctr", autofit: "shape", anchor_by: "line" } };   // (its words where they were: by the line box, as they were measured)
}
const plainText = (text) => { const { shift, ...rest } = clone(text); void shift; return rest; };   // eslint-disable-line no-unused-vars
// Whether a box's line is another's: on a solid line the kinds of outline that differ in its gaps look the same, and
// round a shape with a fill, so do one outside it and one only outside it
function sameLine(box, other) {
  const line = ({ stroke }) => (stroke ? { opacity: 1, dash: "solid", cap: "flat", join: "round", ...stroke } : null), solid = (box.stroke?.dash || "solid") === "solid";
  const kind = ({ outline: o }) => { if (!o) return null; const k = (o.type || "outside").replace(solid ? "_gaps" : "\0", ""); return { width: 1, opacity: 1, ...o, type: k === "outside" && seen(box.fill) ? "outside_only" : k }; };
  return alike(line(box), line(other)) && alike(kind(box), kind(other));
}
// Tabs of one side as wide as one another are a row that keeps to one width, and one spaced evenly stays so
function rowOf(g, tabs, e) {
  for (const key of new Set(tabs.map((t) => rowKey(t.tab)))) {
    const list = tabs.filter((t) => rowKey(t.tab) === key), wide = (t) => t.frame[2], side = +key[0], long = side % 2 ? e.h : e.w;
    if (list.length < 2 || tabsOf(g).some((x) => rowKey(x.tab) === key) || list.some((t) => t.tab.reads || Math.abs(wide(t) - wide(list[0])) > 0.02)) continue;
    const words = (t) => wide(t) - t.tab.pad[0] - t.tab.pad[2], most = list.reduce((a, b) => (words(b) > words(a) ? b : a)), mids = new Map(list.map((t) => { const end = t.tab.end ?? endFor(e, side); return [t, end + wide(t) / 2 + t.tab.at * (long - 2 * end - wide(t))]; }));
    const order = [...list].sort((a, b) => mids.get(a) - mids.get(b)), first = Math.min(...list.map((t) => t.tab.n)), even = order.every((t, i) => Math.abs(mids.get(t) - ((i + 0.5) * long) / order.length) < SAME);
    ((g.tabs ||= {}).rows ||= {})[key] = { same: true, ...(even ? { how: "even" } : {}) };
    order.forEach((t, i) => { t.tab.n = first + i; });
    for (const t of list) { const w = words(t); t.tab.pad = [most.tab.pad[0], t.tab.pad[1], most.tab.pad[2], t.tab.pad[3]]; t.text.insets = [...t.tab.pad]; t.frame[2] = round(w + t.tab.pad[0] + t.tab.pad[2]); }
  }
}
// Whether a live tab isn't where its box was, or its words aren't (a joined one's foot is on the edge it was next to)
function moved(t, was, joined) {
  const off = corners(t).map((p) => Math.min(...was.q.map((o) => far(o, p)))), [l, a, r, b] = t.text.insets, c = apply(frameMatrix(t.frame, t.rot || 0), (l + t.frame[2] - r) / 2, (a + t.frame[3] - b) / 2);
  return far(c, was.c) > SAME || off.filter((d) => d > SAME).length > (joined ? 2 : 0) || off.some((d) => d > OFF);
}
// Moves a frame (unit: it, or the group it is) in its list to the place nearest its own where its tabs can go with it,
// and everything stays over or under each of them as it was. False with none
function moveTo(items, unit, frame, rest) {
  const list = listOf(items, unit), laid = [...listed(items)].map(([it]) => it).filter((it) => it.type !== "group" || isCallout(it) || it.clip), pos = new Map(laid.map((it, i) => [it, i]));
  const reach = (it) => ((it.stroke || it.border)?.width || 0) / 2 + (it.outline ? it.outline.width ?? 1 : 0), box = (it, by) => itemBBox(it).map((v, i) => (i < 2 ? v - by : v + by));
  const meets = (a, b) => a[0] < b[2] && b[0] < a[2] && a[1] < b[3] && b[1] < a[3];
  // (inside an unfilled frame's line, its rounded corners' too)
  const around = box(frame, reach(frame)), hollow = frame.type !== "picture" && !seen(frame.fill) && !frame.rot && frame.geom !== "ellipse" ? box(frame, -reach(frame)) : null, r = Math.max(radiusOf(frame) - reach(frame), 0), pairs = [];
  const within = (a, b) => a[0] >= b[0] && a[1] >= b[1] && a[2] <= b[2] && a[3] <= b[3] && [[0, 1], [2, 1], [2, 3], [0, 3]].every(([i, j]) => Math.hypot(Math.max(r - Math.abs(a[i] - b[i]), 0), Math.max(r - Math.abs(a[j] - b[j]), 0)) <= r);
  for (const it of laid) {
    if (it === frame || rest.includes(it) || it.hidden) continue;
    const b = box(it, reach(it));
    if (meets(b, around) && !(hollow && within(b, hollow))) pairs.push([it, frame]);
    for (const x of rest) if (meets(b, box(x, x.stroke ? reach(x) : 0)) && drawn(x)) pairs.push([it, x]);
  }
  const holds = (it, x) => it === x || (it.type === "group" && it.items.some((k) => holds(k, x))), others = list.filter((it) => it !== unit), now = list.indexOf(unit), top = new Map(pairs.map(([it]) => [it, others.findIndex((o) => holds(o, it))]));
  const under = (it, at) => { const i = top.get(it); return i < 0 ? pos.get(it) < pos.get(frame) : i < at; };   // (what's outside its list: under or over all of it)
  const at = [...others.keys(), others.length].sort((a, b) => Math.abs(a - now) - Math.abs(b - now)).find((i) => pairs.every(([it, x]) => under(it, i) === pos.get(it) < pos.get(x)));
  if (at === undefined) return false;
  list.splice(now, 1);
  list.splice(at, 0, unit);
  return true;
}
