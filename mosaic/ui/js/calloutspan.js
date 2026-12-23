// The Callout tool's Bracket or brace, and a selected one's handles, on the page (methods of the canvas, with
// callouttool.js's).
//
// The tool: drag along what the bracket spans, or click an object for a whole side of it (one of several selected: all
// of them). A drag on a picture spans that stretch of it, beside objects those, and on the empty page, or with ⌘ held,
// just there; it pulls level or upright, and onto edges and ticks. Then a click on another object has it open towards
// that, and one beside what it spans puts it on that side; Enter puts it on the side with more room.
import { store } from "./store.js";
import { endOf, isCallout, isThin } from "./callout.js";
import * as geo from "./calloutgeom.js";
import { alongside, asStretch, bracketPlaces, offNow, setStretch, spanOf } from "./calloutbracket.js";
import { endsOf, inOrder, sideAt, stretchOf } from "./calloutbrace.js";
import { announce, itemBBox, itemCorners, s } from "./util.js";

const LEVEL = 4;                 // a stretch drawn this near level or upright is (degrees)
const LINE = 8, CORNER = 6;      // an end dragged this near its line stays on it, and this near a place goes there, CSS px
const TICK = 9, ACROSS = 44;     // a place this near a plot's tick goes to it, and this far off it past its end (its numbers are between), CSS px
const DEEPER = 6;                // the tip dragged this far across makes the bracket deeper, CSS px
const dot = (a, b) => a[0] * b[0] + a[1] * b[1], sub = (a, b) => [a[0] - b[0], a[1] - b[1]], add = (a, b, k = 1) => [a[0] + b[0] * k, a[1] + b[1] * k];
const share = (v) => Math.round(v * 1e5) / 1e5;
const find = (id) => store.item(id);
const holds = (it) => it.type === "picture" || it.type === "symbol";

export const spanTool = {
  // A place on what a bracket spans: on what's near (canvas.snapPoint), and on a plot's tick marks beside its axes, along
  // which the bracket goes. flat: 0 for a stretch that's level, 1 upright (null: it isn't known yet)
  spanSnap(p, targets, e, flat = null) {
    const q = this.snapPoint(p, targets, e), t = this.snapEnabled(e) ? this.tickNear(p, flat) : null;
    if (!t) return q;   // (else the tick: a plot has edges all round it, a fraction of a point from one)
    const across = 1 - t.axis, end = t.outer !== null && Math.abs(p[across] - t.outer) * this.k < LINE;
    q[t.axis] = t.v;
    if (end) q[across] = t.outer;
    this.snapGuides = [...this.snapGuides.filter((g) => g.axis !== t.axis && !(end && g.axis === across)), { axis: t.axis, v: t.v, from: Math.min(t.span[0], q[across]), to: Math.max(t.span[1], q[across]) }];
    return q;
  },
  tickNear(p, flat = null) {
    let best = null;
    for (const it of new Set([...store.scopeItems(), ...store.items()])) for (const t of it.hidden ? [] : this.plotSnaps(it, true)) {
      const along = Math.abs(p[t.axis] - t.v) * this.k, off = Math.max(t.span[0] - p[1 - t.axis], p[1 - t.axis] - t.span[1], 0) * this.k;
      if ((flat !== null && t.axis !== flat) || along > TICK || off > ACROSS) continue;
      if (!best || off < best.off - 1 || (off < best.off + 1 && along < best.along)) best = { ...t, along, off };
    }
    return best;
  },
  // The picture whose axis a drag went along, from tick to tick, though it may have been over the one beside it (or the
  // group with that picture in it)
  ticked(p, q) {
    const axis = Math.abs(p[1] - q[1]) < 1e-6 ? 0 : Math.abs(p[0] - q[0]) < 1e-6 ? 1 : null, near = (it) => {
      const own = this.plotSnaps(it, true).filter((t) => t.axis === axis), hit = [p, q].map((v) => own.find((t) => Math.abs(t.v - v[axis]) < 1e-3));
      return hit.every(Boolean) && geo.outBy(endOf(it), p) < 5 && geo.outBy(endOf(it), q) < 5 ? Math.max(...hit.map((t) => Math.max(t.span[0] - p[1 - axis], p[1 - axis] - t.span[1], 0))) : Infinity;
    };
    if (axis === null) return null;
    const best = store.scopeItems().filter((it) => (holds(it) || it.type === "group") && !isCallout(it) && !it.hidden && !it.locked).map((it) => [near(it), it]).sort((a, b) => a[0] - b[0])[0];
    return best && best[0] * this.k <= ACROSS ? best[1] : null;
  },
  // Where a drag's other end is: from `start`, level or upright if it's nearly that or Shift is held, and on what's near
  spanEnd(start, p, targets, e) {
    const d = sub(p, start), long = Math.hypot(...d);
    if (long * this.k < 6) return p;
    const flat = Math.abs(d[1]) <= Math.abs(d[0]), off = (Math.atan2(Math.min(Math.abs(d[0]), Math.abs(d[1])), Math.max(Math.abs(d[0]), Math.abs(d[1]))) * 180) / Math.PI;
    const level = e.shiftKey || (this.snapEnabled(e) && (off <= LEVEL || Math.min(Math.abs(d[0]), Math.abs(d[1])) * this.k < 4)), q = this.spanSnap(p, targets, e, level ? (flat ? 0 : 1) : null);
    return level ? (flat ? [q[0], start[1]] : [start[0], q[1]]) : q;
  },
  // What a drag along something spans, from p to q
  spanDragged({ start, cur, keys = {} }) {
    const [p, q] = inOrder(start, cur), free = { on: [], at: null, seen: stretchOf(p, q) };
    if (keys.metaKey || keys.ctrlKey) return free;
    const at = [p, q].map((v) => this.calloutHit(v)), on = this.ticked(p, q) || [start, cur].map((v) => this.calloutHit(v)).find((it) => it && holds(it));
    if (on && [p, q].every((v) => geo.outBy(endOf(on), v) < 5)) {
      const c = { from: { on: [on.id], at: null } };
      setStretch(c, p, q, find);
      return c.from;
    }
    const seat = alongside(store.scopeItems().filter((it) => !it.locked), p, q);
    if (seat) return { on: seat.on, at: seat.at, ...(seat.at ? {} : { side: seat.side }) };
    const one = at[0] && at[0] === at[1] && !isThin(at[0]) ? at[0] : null, c = { from: { on: one ? [one.id] : [], at: null, seen: free.seen } };
    if (one) { delete c.from.seen; setStretch(c, p, q, find); }
    return c.from;
  },
  // What its second click is on: {on} it opens towards, or {at: the place}, which says the side
  spanTarget(p, e, from) {
    const hit = e?.metaKey || e?.ctrlKey ? null : this.calloutHit(p, true);
    if (!hit || from.on.includes(hit.id) || geo.outBy(endOf(hit), this.calloutEnd(from).c) <= 0) return { at: p };   // (over what it spans a part of, or lies on: a side)
    const sel = store.selected().filter((it) => !it.locked && !it.callout && !from.on.includes(it.id));
    return { on: sel.length > 1 && sel.includes(hit) ? sel.map((it) => it.id) : [hit.id] };
  },
  finishSpan(op) {
    const from = op.moved ? this.spanDragged(op) : this.calloutSource(op.start, op.keys, false);
    if (!op.moved) {
      if (!from.on.length) return announce("Drag along what the bracket spans, or click an object for a side of it");
      from.at = null;
    }
    this.calloutFrom = from;
    this.calloutAim = null;
    this.drawOverlay();
    announce("Now click the side it goes on, or what it opens towards; Enter puts it where there’s more room");
  },
  // Which side has more room to the page's edge, as a place to click
  spanBeside(from) {
    const e = this.calloutEnd(from), page = store.page(), sides = (e.h > 0.01 ? [1, 3, 0, 2] : [0, 2]);
    const room = (i) => { const n = geo.faceOf(e, i), [a, b] = endsOf(e, i), c = [(a[0] + b[0]) / 2, (a[1] + b[1]) / 2]; return Math.min(...[0, 1].map((k) => (n[k] > 1e-6 ? ((k ? page.height : page.width) - c[k]) / n[k] : n[k] < -1e-6 ? -c[k] / n[k] : Infinity))); };
    const side = Number.isInteger(from.side) ? from.side : sides.sort((a, b) => room(b) - room(a))[0], [a, b] = endsOf(e, side), n = geo.faceOf(e, side);
    const far = this.calloutLook?.("bracket").bracket.go === "flare" ? 34 + (Math.abs(n[0]) * 110 + Math.abs(n[1]) * 80) / 2 : 20;   // (an empty frame clear of it)
    return { at: add([(a[0] + b[0]) / 2, (a[1] + b[1]) / 2], n, far) };
  },
  drawSpan(o, op) {   // (while it's dragged)
    this.drawSnapGuides(o);
    const [a, b] = [op.start, op.cur].map((v) => this.toScreen(...v));
    o.append(s("path", { class: "callout-area", d: `M${a[0]} ${a[1]}L${b[0]} ${b[1]}` }));
    for (const id of this.spanDragged(op).on) { const it = store.item(id); if (it) o.append(this.outline(itemCorners(it), "callout-end")); }
  },

  // A selected one's handles --------------------------------------------------------------------------
  //
  // Square, the two ends of what it spans, on the page and on what it goes to; a diamond, its tip, along its side and, further
  // across, deeper; round, what it spans, which moves the stretch, or picks another object or side. Its line's and its
  // flare's handles are those kinds' own
  bracketHandles(g, state, co) {
    const { braces: p, ok, b, t } = state, c = g.callout, k = c.bracket;
    if (ok && k.go === "line") {
      if (b.handle && (c.lines.shape === "curved" || Math.hypot(b.handle[0] - b.from[0], b.handle[1] - b.from[1]) * this.k > 2)) co("bow", b.handle);
      if (!p.to) co(t.k === "point" ? "to" : "place", b.to);
    } else if (ok) {
      b.lines.forEach((line, i) => { if (line.bend && (!i || !b.one)) co("bend", line.bend, { k: i }); });
      if (!p.to) b.lines.forEach((line, i) => co("land", line.to.p, { k: i }));
    } else if (k.go === "line" && p.target?.k === "point") co("to", p.target.c);
    for (const [at, end] of [[p.from, "from"], [p.to, "to"]]) {
      if (!at) continue;
      at.ends.forEach((q, i) => co("span", q, { k: i, end }));
      if (at.geom === "rightBrace" || Math.hypot(...[0, 1].map((i) => at.ends[0][i] - at.ends[1][i])) * this.k > 30) co("tip", at.tip, { end });
    }
    const [q, r] = endsOf(p.span, p.sides.from), n = geo.faceOf(p.span, p.sides.from), inner = add([(q[0] + r[0]) / 2, (q[1] + r[1]) / 2], n, -12 / this.k);
    co("from", p.from ? inner : [(q[0] + r[0]) / 2, (q[1] + r[1]) / 2]);
  },
  dragBracket(c, op, p, e, { braces }) {
    const orig = op.orig, snaps = this.snapEnabled(e), k = c.bracket, at = braces[op.end || "from"];
    if (op.part === "label") {   // (across from the tip, it pulls onto that)
      const host = braces.from || braces.to, words = (id) => this.els.get(id)?.words, [x, y] = (op.off ||= offNow(orig, find, words)), d = sub(p, op.start), along = x + dot(d, host.dir);
      c.label.off = [snaps && Math.abs(along) * this.k < CORNER ? 0 : along, y + dot(d, host.n)].map((v) => Math.round(v * 1e4) / 1e4);
      return;
    }
    if (op.part === "tip") {
      const d = sub(p, at.ends[0]), along = dot(d, at.dir) / at.long, deep = dot(d, at.n), far = Math.abs(deep - at.depth) * this.k;
      const mid = snaps && Math.abs(along - 0.5) * at.long * this.k < CORNER, v = share(Math.min(Math.max(along, 0), 1)), own = op.end === "to" ? (k.to ||= {}) : k;
      if (mid) delete own.tip; else own.tip = op.end !== "to" && braces.turned ? share(1 - v) : v;
      op.deep ||= far > DEEPER;
      if (op.deep) k.depth = Math.max(Math.round((snaps ? Math.round(deep * 4) / 4 : deep) * 1e3) / 1e3, 0.5);
      return;
    }
    if (op.part === "span" && op.end === "to") {
      const side = braces.sides.to, [a, b] = endsOf(braces.target, side), long = Math.hypot(...sub(b, a)) || 1, dir = [(b[0] - a[0]) / long, (b[1] - a[1]) / long];
      let v = dot(sub(p, a), dir) / long;
      if (snaps) v = [0, 0.5, 1].find((x) => Math.abs(x - v) * long * this.k < CORNER) ?? v;
      const span = [...(k.to?.span || [0, 1])], room = 2 / long;
      span[op.k] = share(op.k ? Math.min(Math.max(v, span[0] + room), 1) : Math.max(Math.min(v, span[1] - room), 0));
      (k.to ||= {}).span = span;
      if (span[0] === 0 && span[1] === 1) delete k.to.span;
      return;
    }
    const g = { ...orig, callout: c };
    if (op.part === "span") {
      const { p: was } = spanOf(orig, find), ends = asStretch(g, find), other = ends[1 - op.k], end = ends[op.k], long = Math.hypot(...sub(end, other)) || 1, dir = sub(end, other).map((v) => v / long);
      const q0 = add(p, sub(end, at?.ends[op.k] || end)), off = sub(q0, other), across = Math.abs(off[0] * dir[1] - off[1] * dir[0]) * this.k;
      let q;
      this.snapGuides = [];
      if (snaps && across < LINE) {   // (along its line: to the ends of what it's on, the middle, or something's edge)
        const l = dot(off, dir), places = [...new Set(this.spanPlaces(was, orig, dir, other))], near = places.filter((v) => v > 1 && Math.abs(v - l) * this.k < CORNER).sort((a, b) => Math.abs(a - l) - Math.abs(b - l))[0];
        q = add(other, dir, Math.max(near ?? l, 1));
      } else q = this.spanEnd(other, q0, op.targets, e);
      if (Math.hypot(...sub(q, other)) < 1) return;
      const now = op.k ? [other, q] : [q, other];
      setStretch(c, ...now, find);
      // (all of a side again: that)
      const seat = c.from.on.length ? alongside(c.from.on.map(find).filter(Boolean), ...inOrder(...now), at?.n) : null;
      if (snaps && seat && !seat.at && seat.on.length === c.from.on.length && Math.abs(seat.gap || 0) < 0.05) { c.from.at = null; k.side = seat.side; }
      return;
    }
    // What it spans: a stretch carried along, on its object or onto another picture; else another object, or side
    const hit = e.metaKey || e.ctrlKey ? null : this.calloutHit(p), d = sub(p, op.start);
    if (c.from.at || !c.from.on.length) {
      const ends = endsOf(braces.span, braces.sides.from), moved = ends.map((v) => add(v, d)), q = snaps ? this.snapPoint(moved[0], op.targets, e) : moved[0], more = sub(q, moved[0]);
      if (hit && !c.from.on.includes(hit.id) && holds(hit)) c.from.on = [hit.id];
      asStretch(g, find);
      setStretch(c, ...moved.map((v) => add(v, more)), find);
      return;
    }
    if (hit && !c.from.on.includes(hit.id)) Object.assign(c.from, { on: [hit.id], at: null });
    const end = this.calloutEnd(c.from), side = sideAt(end, p);
    if (side !== braces.sides.from || !c.from.on.includes(orig.callout.from.on[0])) k.side = side;
  },
  // How far along a line from `other` an end may pull to: the ends and middle of what it's on, and other things' edges beside it
  spanPlaces(was, g, dir, other) {
    const on = g.callout.from.on, out = [], put = (q) => out.push(dot(sub(q, other), dir));
    for (const it of on.map(find).filter(Boolean)) { const e = endOf(it); out.push(geo.frontOf(e, dir) - dot(other, dir)); }
    const flat = Math.abs(dir[1]) < 1e-6 ? 0 : Math.abs(dir[0]) < 1e-6 ? 1 : null;
    if (flat === null) return out;
    for (const it of [...store.scopeItems(), ...store.items()]) {
      if (it === g || it.id === g.id || it.hidden || it.callout) continue;
      const b = itemBBox(it), near = 24 / this.k, side = 1 - flat;
      if (b[side] > other[side] + near || b[side + 2] < other[side] - near) continue;
      for (const v of [b[flat], b[flat + 2]]) put(flat ? [other[0], v] : [v, other[1]]);
      for (const t of [...this.plotSnaps(it), ...this.plotSnaps(it, true).filter((x) => x.span[0] - ACROSS / this.k < other[side] && other[side] < x.span[1] + ACROSS / this.k)]) if (!!t.axis === !!flat) put(flat ? [other[0], t.v] : [t.v, other[1]]);
    }
    return out;
  },
  resetBracketHandle(g, hd) {
    if (!["span", "tip"].includes(hd.part)) return false;
    store.update(hd.part === "tip" ? "Bracket’s tip in the middle" : "Bracket along all of the side", (doc) => {
      const c = store.container(doc).find((it) => it.id === g.id).callout, k = c.bracket;
      if (hd.part === "tip") { if (hd.end === "to") delete k.to?.tip; else delete k.tip; }
      else if (hd.end === "to") delete k.to?.span;
      else if (c.from.on.length && c.from.at) { const n = bracketPlaces(g, find).from?.n; c.from.at = null; const e = this.calloutEnd(c.from), side = [0, 1, 2, 3].sort((a, b) => dot(geo.faceOf(e, b), n || [1, 0]) - dot(geo.faceOf(e, a), n || [1, 0]))[0]; k.side = side; }
      c.set = 1;
    });
    announce(hd.part === "tip" ? "The tip is in the middle" : "The bracket goes along all of the side");
    return true;
  },
};
