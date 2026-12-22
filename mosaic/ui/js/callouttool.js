// The Callout tool and a selected callout's handles, on the page (methods of the canvas).
//
// The tool: press on what the callout starts from and let go on what it goes to, or click one and then
// the other. A press on a picture starts from that point of it (near its edge, or with Option held, from
// all of it), on anything else from the whole object, on one of several selected objects from all of them,
// and on the empty page, or with ⌘ held, from that place. Let go on a panel (or one of several selected),
// it goes round it; on a bracket or a line, straight to that; on an empty frame, it takes the frame's place; on the empty page, it gets a frame there.
// The tool's other ways to start mark an area of a picture first, a box or a circle.
import { store } from "./store.js";
import { calloutState, drawCopy, isCallout, isThin, newCallout, ownMatrix, placeOnItem } from "./callout.js";
import * as geo from "./calloutgeom.js";
import { announce, apply, clone, distToSegment, frameMatrix, invert, itemCorners, lineSamples, rotate, s } from "./util.js";

const NEAR_EDGE = 5;             // a press this near a picture's edge takes the whole picture, CSS px
const NEW_FRAME = [110, 80];     // a frame on the empty page, pt
const GRAB = 8, GAP = 6;         // the handles' reach, and how far a frame's stand outside it, CSS px (canvas.js's)
const TURN = 30;                 // the turn handle's distance above the frame, CSS px
const TURN_SNAP = 4;             // turning pulls onto 0°, 45°, 90°… within this many degrees
const CORNER = 6;                // a landing this near a frame's corner goes to it, CSS px

const holdsPicture = (it) => it.type === "picture" || it.type === "symbol" || (it.type === "group" && it.items.some(holdsPicture));
// An empty frame drawn round something: a rectangle or ellipse with a line and nothing in it
export const isFrame = (it) => it?.type === "shape" && ["rect", "roundRect", "ellipse"].includes(it.geom) && !!it.stroke && !it.textbox
  && !it.fill?.gradient && !it.text?.paragraphs?.some((p) => p.runs?.some((r) => r.t));

// The objects of each level round a group being worked in (path: the groups' ids, from the page in), innermost
// first, each without the group on the way
export function levels(items, path) {
  const out = [items];
  for (const id of path) {
    const g = out[0].find((it) => it.id === id);
    if (!g?.items) break;
    out[0] = out[0].filter((it) => it !== g);
    out.unshift(g.items);
  }
  return out;
}

export const calloutTool = {
  // Start the tool. how: "point" (a press on a picture starts from there), "box" or "oval" (the first drag
  // marks an area of a picture); from: what it starts from, chosen already
  startCallout(how = "point", from = null) {
    this.setTool("callout");
    this.calloutHow = how;
    this.calloutFrom = from;
    this.drawOverlay();
    announce(from ? "Click the panel the callout goes to, or the empty page for a frame there"
      : how === "point" ? "Drag from what the callout starts from to the panel it goes to"
        : `Drag ${how === "box" ? "a box" : "a circle"} on a picture round what the callout starts from`);
  },
  // The object under p a callout can join (not another callout). up: outside the group being worked in too
  calloutHit(p, up = false) {
    const sel = store.selected().filter((it) => !it.locked && !isCallout(it));   // (several selected: one of them, whatever lies over it)
    const mine = sel.length > 1 && sel.findLast((it) => this.hits(it, p, 4 / this.k));
    if (mine) return mine;
    for (const list of up ? levels(store.items(), store.scope) : [store.scopeItems()]) {
      const hit = list.findLast((it) => !it.locked && !it.hidden && !isCallout(it) && it.geom !== "region" && this.hits(it, p, 4 / this.k));
      if (hit) return hit;
    }
    return null;
  },
  calloutSource(p, e) {
    const free = { on: [], seen: geo.point(...p) }, hit = e?.metaKey || e?.ctrlKey ? null : this.calloutHit(p);
    if (!hit) return free;
    const sel = store.selected().filter((it) => !it.locked && !isCallout(it));
    if (sel.length > 1 && sel.includes(hit)) return { on: sel.map((it) => it.id) };
    const edge = itemCorners(hit).some((q, i, poly) => distToSegment(p, q, poly[(i + 1) % poly.length]) * this.k <= NEAR_EDGE);
    return holdsPicture(hit) && !edge && !e?.altKey ? { on: [hit.id], at: placeOnItem(hit, p) } : { on: [hit.id] };
  },
  // What a callout from `from` goes to at p: {on: panels}, {adopt: an empty frame's id} or {frame}
  calloutTarget(p, e, from) {
    const hit = e?.metaKey || e?.ctrlKey ? null : this.calloutHit(p, true), [w, h] = NEW_FRAME;
    if (!hit || from.on.includes(hit.id)) {   // (inside an empty frame, it's that)
      const round = !(e?.metaKey || e?.ctrlKey) && store.scopeItems().findLast((it) => isFrame(it) && !it.locked && !it.hidden && !from.on.includes(it.id) && this.inside(it, p));
      if (round) return { adopt: round.id };
    }
    if (!hit || from.on.includes(hit.id)) return { frame: [p[0] - w / 2, p[1] - h / 2, w, h] };
    if (isFrame(hit) && store.scopeItems().includes(hit)) return { adopt: hit.id };
    const sel = store.selected().filter((it) => !it.locked && !isCallout(it) && !from.on.includes(it.id));
    const on = sel.length > 1 && sel.includes(hit) ? sel : [hit];
    return on.every(isThin) ? { on: on.map((it) => it.id), bare: true } : { on: this.withLabels(on) };
  },
  // Panels' ids with their letters': a letter that goes with its panel is framed with it
  withLabels(items) {
    const ids = items.map((it) => it.id);
    return [...ids, ...levels(store.items(), store.scope).flat().filter((it) => it.attach?.to && ids.includes(it.attach.to) && !ids.includes(it.id)).map((it) => it.id)];
  },
  calloutDown(p, e) {
    if (this.calloutFrom) { this.op = { type: "calloutto", start: p, cur: p, from: this.calloutFrom, keys: e }; return; }
    if (this.calloutHow !== "point") {
      const pic = this.calloutHit(p);
      if (!pic || !holdsPicture(pic)) { announce(`Drag ${this.calloutHow === "box" ? "a box" : "a circle"} on a picture`); return; }
      this.op = { type: "calloutarea", pic: pic.id, start: p, cur: p };
      return;
    }
    this.op = { type: "calloutdraw", start: p, cur: p, from: this.calloutSource(p, e) };
    this.drawOverlay();
  },
  calloutDrag(p, e) {
    const op = this.op;
    op.cur = p;
    op.keys = { metaKey: e.metaKey, ctrlKey: e.ctrlKey, altKey: e.altKey };
    if (Math.hypot(p[0] - op.start[0], p[1] - op.start[1]) * this.k > 4) op.moved = true;
    this.drawOverlay();
  },
  calloutHover(p, e) {
    this.calloutAim = p;
    this.calloutKeys = e && { metaKey: e.metaKey, ctrlKey: e.ctrlKey, altKey: e.altKey };
    this.drawOverlay();
  },
  finishCallout(op, cancelled) {
    this.drawOverlay();
    if (cancelled) return;
    if (op.type === "calloutarea") {
      const pic = store.item(op.pic), at = pic && this.areaDragged(op, pic);
      if (!at) return;
      return this.startCallout(this.calloutHow, { on: [pic.id], at });
    }
    if (op.type === "calloutdraw" && !op.moved) {   // (a click: what it goes to is the next one)
      this.calloutFrom = op.from;
      this.calloutAim = null;
      this.drawOverlay();
      announce("Now click the panel the callout goes to, or the empty page for a frame there");
      return;
    }
    // From an area already marked, a drag on the empty page draws the frame itself
    const box = [Math.min(op.start[0], op.cur[0]), Math.min(op.start[1], op.cur[1]), Math.abs(op.cur[0] - op.start[0]), Math.abs(op.cur[1] - op.start[1])];
    const to = op.type === "calloutto" && op.moved && !this.calloutHit(op.start) ? { frame: box } : this.calloutTarget(op.cur, op.keys, op.from);
    this.calloutFrom = null;
    this.setTool("select");
    this.onCallout?.({ from: op.from, to });
  },
  // The box or circle dragged on a picture, in fractions of it
  areaDragged(op, pic) {
    const back = invert(ownMatrix(pic)), size = Math.hypot(op.cur[0] - op.start[0], op.cur[1] - op.start[1]) * this.k;
    if (size < 6) return null;
    if (this.calloutHow === "box") {
      const [a, b] = [apply(back, ...op.start), apply(back, ...op.cur)];
      return { k: "box", b: [Math.min(a[0], b[0]), Math.min(a[1], b[1]), Math.max(a[0], b[0]), Math.max(a[1], b[1])] };
    }
    const [x0, y0, x1, y1] = this.roundDrag(op), mid = apply(back, (x0 + x1) / 2, (y0 + y1) / 2);   // (round on the page: the picture's own sides may be scaled)
    const m = ownMatrix(pic), r = (x1 - x0) / 2, [u, v] = [r / Math.hypot(m[0], m[1]), r / Math.hypot(m[2], m[3])];
    return { k: "oval", b: [mid[0] - u, mid[1] - v, mid[0] + u, mid[1] + v] };
  },
  roundDrag({ start, cur }) {   // a circle, as wide as the pointer went either way
    const d = Math.max(Math.abs(cur[0] - start[0]), Math.abs(cur[1] - start[1]));
    const x = cur[0] < start[0] ? start[0] - d : start[0], y = cur[1] < start[1] ? start[1] - d : start[1];
    return [x, y, x + d, y + d];
  },
  // Escape while something it starts from is chosen: chooses again; false if there's nothing to let go of
  dropCalloutFrom() {
    if (this.tool !== "callout" || !this.calloutFrom) return false;
    this.calloutFrom = null;
    this.drawOverlay();
    announce("Choose again what the callout starts from");
    return true;
  },

  // What the tool shows: what it would start from, the callout it would make, and what it would go round
  drawCalloutTool(o) {
    const op = this.op?.type?.startsWith("callout") ? this.op : null, items = store.items(), p = op?.cur || this.calloutAim;
    if (op?.type === "calloutarea") {
      const [x0, y0, x1, y1] = this.calloutHow === "oval" ? this.roundDrag(op) : [Math.min(op.start[0], op.cur[0]), Math.min(op.start[1], op.cur[1]), Math.max(op.start[0], op.cur[0]), Math.max(op.start[1], op.cur[1])];
      const [a, b] = [this.toScreen(x0, y0), this.toScreen(x1, y1)], w = b[0] - a[0], h = b[1] - a[1];
      o.append(this.calloutHow === "oval" ? s("ellipse", { class: "callout-area", cx: a[0] + w / 2, cy: a[1] + h / 2, rx: w / 2, ry: h / 2 })
        : s("rect", { class: "callout-area", x: a[0], y: a[1], width: w, height: h }));
      return;
    }
    if (!p) { if (this.calloutFrom) this.drawCalloutEnd(o, this.calloutFrom); return; }
    const keys = op?.keys || this.calloutKeys, from = op?.from || this.calloutFrom || (this.calloutHow === "point" ? this.calloutSource(p, keys) : null);
    if (!from) return;
    this.drawCalloutEnd(o, from);
    if (!this.calloutFrom && !op?.moved) return;
    const box = op?.type === "calloutto" && op.moved && !this.calloutHit(op.start)
      ? { frame: [Math.min(op.start[0], op.cur[0]), Math.min(op.start[1], op.cur[1]), Math.abs(op.cur[0] - op.start[0]), Math.abs(op.cur[1] - op.start[1])] } : null;
    let to = box || this.calloutTarget(p, keys, from);
    if (to.adopt) { const f = store.item(to.adopt); to = { frame: f.frame, rot: f.rot || 0 }; }
    for (const id of to.on || []) { const it = store.item(id); if (it) o.append(this.outline(itemCorners(it), "callout-end")); }
    for (const it of drawCopy(newCallout({ from, to }, this.calloutLook?.()), items).parts) this.drawCalloutGhost(o, it);
  },
  drawCalloutEnd(o, from) {
    const on = from.on.map((id) => store.item(id)).filter(Boolean);
    if (from.at?.k === "point" || !on.length) {
      const [x, y] = this.toScreen(...(on.length ? apply(ownMatrix(on[0]), ...from.at.p) : from.seen.c));
      o.append(s("circle", { class: "callout-point", cx: x, cy: y, r: 5 }));
      return;
    }
    for (const it of on) {
      const m = from.at && ownMatrix(it), [u0, v0, u1, v1] = from.at?.b || [];
      o.append(this.outline(m ? [[u0, v0], [u1, v0], [u1, v1], [u0, v1]].map((q) => apply(m, ...q)) : itemCorners(it), "callout-end"));
    }
  },
  // One of its objects as a plain outline on the screen
  drawCalloutGhost(o, it) {
    const cls = it.part === "area" ? "callout-ghost area" : "callout-ghost", at = (x, y) => this.toScreen(x, y).map((v) => v.toFixed(2)).join(" ");
    if (it.type === "line") o.append(s("path", { class: cls, d: `M${lineSamples(it).map((q) => at(...q)).join("L")}` }));
    else if (it.geom === "custom") {
      const [x, y] = it.frame;
      o.append(s("path", { class: cls, d: it.path.subpaths[0].cmds.map(([op, ...v]) => op + [0, 2, 4].filter((i) => i < v.length).map((i) => at(v[i] + x, v[i + 1] + y)).join(" ")).join("") }));
    } else if (it.part !== "fill") {
      const [x, y, w, h] = it.frame, [sx, sy] = this.toScreen(x, y), [cx, cy] = this.toScreen(x + w / 2, y + h / 2), r = (it.adj?.adj || 0) * Math.min(w, h) * this.k;
      o.append(it.geom === "ellipse" ? s("ellipse", { class: cls, cx, cy, rx: (w * this.k) / 2, ry: (h * this.k) / 2, transform: `rotate(${it.rot || 0} ${cx} ${cy})` })
        : s("rect", { class: cls, x: sx, y: sy, width: w * this.k, height: h * this.k, rx: r, transform: `rotate(${it.rot || 0} ${cx} ${cy})` }));
    }
  },

  // A selected callout's handles ----------------------------------------------------------------------
  //
  // Round, where it starts (dropped on another object, it starts from that; an area's four corners reshape
  // it); a diamond where each line lands on the frame, leaves its source, or bends, which slide along it
  // (double-clicked, mosaic sets it again); and round the frame the usual ones, to resize and turn it. The
  // frame moved, resized or turned stays where it's put
  calloutHandles(g) {
    const c = g.callout, find = (id) => store.item(id), { ok, s: src, b, t, end } = calloutState(g, find), out = [];
    const at = (p) => this.toScreen(...p), co = (part, p, more = {}) => out.push({ kind: "callout", part, at: at(p), ...more });
    if (ok) {
      const [l, r] = b.lines, apartBy = Math.hypot(l.from.p[0] - r.from.p[0], l.from.p[1] - r.from.p[1]) * this.k;
      b.lines.forEach((line, k) => { if (line.bend) co("bend", line.bend, { k }); });
      b.lines.forEach((line, k) => co("land", line.to.p, { k }));
      if (apartBy > 24 && (src.k === "oval" || b.sides.s !== null)) b.lines.forEach((line, k) => co("leave", line.from.p, { k }));
      co("from", end.k === "point" ? end.c : end.k === "oval" ? end.c : [(l.from.p[0] + r.from.p[0]) / 2, (l.from.p[1] + r.from.p[1]) / 2]);
    } else co("from", end.c);
    if (c.from.at && c.from.at.k !== "point" && c.from.on.length === 1 && find(c.from.on[0])) {
      const m = ownMatrix(find(c.from.on[0])), [u0, v0, u1, v1] = c.from.at.b;
      [[u0, v0], [u1, v0], [u1, v1], [u0, v1]].forEach((q, k) => co("area", apply(m, ...q), { k }));
    }
    if (c.to.show === false) return out;
    const [, , w, h] = c.to.frame, m = frameMatrix(c.to.frame, c.to.rot || 0), turn = rotate(c.to.rot || 0);
    const pts = { nw: [0, 0], n: [w / 2, 0], ne: [w, 0], e: [w, h / 2], se: [w, h], s: [w / 2, h], sw: [0, h], w: [0, h / 2] };
    const beside = (q, dx, dy) => { const [x, y] = at(apply(m, ...q)), [ox, oy] = apply(turn, dx, dy); return [x + ox, y + oy]; };
    for (const [dir, q] of Object.entries(pts)) {
      out.push({ kind: "resize", callout: true, part: "frame", dir, at: beside(q, dir.includes("w") ? -GAP : dir.includes("e") ? GAP : 0, dir.includes("n") ? -GAP : dir.includes("s") ? GAP : 0) });
    }
    out.push({ kind: "rotate", callout: true, part: "turn", at: beside(pts.n, 0, -TURN) });
    return out;
  },
  // The handle a press takes: the nearest within reach (some of a callout's stand close together)
  calloutHandleAt(g, pt) {
    const far = (hd) => Math.max(Math.abs(pt[0] - hd.at[0]), Math.abs(pt[1] - hd.at[1]));
    return this.calloutHandles(g).filter((hd) => far(hd) <= GRAB).sort((a, b) => far(a) - far(b))[0] || null;
  },
  drawCalloutHandles(o, g) {
    const to = g.callout.to;
    if (to.show !== false) o.append(this.outlineAround(itemCorners({ type: "shape", frame: to.frame, rot: to.rot || 0 }), "sel-outline"));
    for (const hd of this.calloutHandles(g)) {
      const [x, y] = hd.at, d = 5;
      if (hd.part === "land" || hd.part === "leave" || hd.part === "bend") {
        const set = hd.part === "bend" || Number.isFinite(g.callout.lines[hd.part]?.[hd.k]);
        o.append(s("path", { class: `handle adjust${set ? "" : " auto"}`, d: `M${x} ${y - d}L${x + d} ${y}L${x} ${y + d}L${x - d} ${y}Z` }));
      } else if (hd.part === "from") o.append(s("circle", { class: `handle end${g.callout.from.on.length ? " linked" : ""}`, cx: x, cy: y, r: 5 }));
      else if (hd.kind === "rotate") o.append(s("circle", { class: "handle rot", cx: x, cy: y, r: 5 }));
      else o.append(s("rect", { class: "handle resize", x: x - 4, y: y - 4, width: 8, height: 8 }));
    }
  },
  startCalloutDrag(hd, p) {
    const g = store.selected()[0], c = g.callout, label = { from: "Move callout's start", area: "Resize callout's start", land: "Move where a line lands", leave: "Move where a line leaves",
      bend: "Move callout's bend", frame: "Resize callout's frame", turn: "Turn callout's frame" }[hd.part];
    store.beginLive();
    const local = apply(invert(frameMatrix(c.to.frame, c.to.rot || 0)), ...p), [, , w, h] = c.to.frame, d = hd.dir || "";
    this.op = { type: "callout", part: hd.part, k: hd.k, dir: d, orig: clone(g), start: p, moved: false, label,
      grab: [d.includes("w") ? local[0] : d.includes("e") ? local[0] - w : 0, d.includes("n") ? local[1] : d.includes("s") ? local[1] - h : 0],
      targets: this.snapTargets([g.id]) };
  },
  calloutDragTo(p, e) {
    const op = this.op, g = store.item(op.orig.id);
    if (!g) return;
    if (!op.moved && Math.hypot(p[0] - op.start[0], p[1] - op.start[1]) * this.k < 3) return;   // (a click)
    Object.assign(g, { items: clone(op.orig.items), callout: clone(op.orig.callout) });
    const c = g.callout, state = calloutState(op.orig, (id) => store.item(id)), { b, s: src, t } = state;
    c.set = 1;
    this.snapGuides = [];
    if (op.part === "from") {
      const { on, at, seen } = this.calloutSource(p, e);
      Object.assign(c.from, { on, at: at || null, ...(seen ? { seen } : {}) });
      if (!["none", "dot", "ring"].includes(c.from.mark) && (at?.k === "point" || !on.length)) c.from.mark = "none";
      delete c.lines.leave;
    } else if (op.part === "area") this.dragCalloutArea(c, op, p, e);
    else if (op.part === "bend") {
      const one = e.altKey;
      Object.assign(c.lines, geo.bendAt(src, t, { ...c.lines }, op.k, this.snapPoint(p, op.targets, e), c.side, one));
    } else if (op.part === "land" || op.part === "leave") {
      if (!state.ok) return;
      const land = op.part === "land", side = land ? b.sides.t : b.sides.s, on = land ? t : src, places = b.lines.map((l) => (land ? l.to.p : l.from.p));
      let share = geo.shareAt(on, side, p, b.m, land);
      const other = geo.shareAt(on, side, places[1 - op.k], b.m, land), long = Math.hypot(...[0, 1].map((i) => geo.placeAt(on, side, 0, b.m, land, true).p[i] - geo.placeAt(on, side, 1, b.m, land, true).p[i])) * this.k;
      if (this.snapEnabled(e)) share = share * long < CORNER ? 0 : (1 - share) * long < CORNER ? 1 : share;
      share = op.k ? Math.max(share, other) : Math.min(share, other);   // (the lines never cross)
      const list = [...(c.lines[op.part] || [null, null])];
      list[op.k] = Math.round(share * 1e5) / 1e5;
      c.lines[op.part] = list;
    } else if (op.part === "frame") this.dragCalloutFrame(c, op, p, e);
    else if (op.part === "turn") {
      const [x, y, w, h] = op.orig.callout.to.frame;
      let a = (Math.atan2(p[1] - (y + h / 2), p[0] - (x + w / 2)) * 180) / Math.PI + 90;
      if (e.shiftKey) a = Math.round(a / 15) * 15;
      else if (this.snapEnabled(e) && Math.abs(a - Math.round(a / 45) * 45) <= TURN_SNAP) a = Math.round(a / 45) * 45;
      c.to.rot = Math.round(((a % 360) + 360) % 360 * 1e4) / 1e4;
      c.to.hand = true;
      op.snapped = Math.abs(c.to.rot - Math.round(c.to.rot / 45) * 45) < 1e-6;
      op.pt = this.toScreen(...p);
    }
    op.moved = true;
    store.live();
  },
  dragCalloutArea(c, op, p, e) {
    const pic = store.item(c.from.on[0]), m = pic && ownMatrix(pic);
    if (!m) return;
    const [u, v] = apply(invert(m), ...p), b = [...c.from.at.b], i = [0, 3].includes(op.k) ? 0 : 2, j = op.k < 2 ? 1 : 3;
    b[i] = u;
    b[j] = v;
    if (c.from.at.k === "oval" || e.shiftKey) {   // (a circle stays round, a box with Shift square: on the page)
      const [mx, my] = [Math.hypot(m[0], m[1]), Math.hypot(m[2], m[3])], d = Math.max(Math.abs(b[2] - b[0]) * mx, Math.abs(b[3] - b[1]) * my);
      b[i] = b[2 - i] + (Math.sign(b[i] - b[2 - i]) || 1) * (d / mx);
      b[j] = b[4 - j] + (Math.sign(b[j] - b[4 - j]) || 1) * (d / my);
    }
    c.from.at.b = [Math.min(b[0], b[2]), Math.min(b[1], b[3]), Math.max(b[0], b[2]), Math.max(b[1], b[3])];
  },
  // The frame dragged by a handle, along its own sides: Shift keeps its proportions, Option its middle
  dragCalloutFrame(c, op, p, e) {
    const o = op.orig.callout.to, m = frameMatrix(o.frame, o.rot || 0), [, , w, h] = o.frame, d = op.dir;
    const q = apply(invert(m), ...this.snapPoint(apply(m, ...apply(invert(m), ...p).map((v, i) => v - op.grab[i])), op.targets, e));
    let [x0, y0, x1, y1] = [d.includes("w") ? q[0] : 0, d.includes("n") ? q[1] : 0, d.includes("e") ? q[0] : w, d.includes("s") ? q[1] : h];
    if (e.altKey) { if (d.includes("w")) x1 = w - x0; if (d.includes("e")) x0 = w - x1; if (d.includes("n")) y1 = h - y0; if (d.includes("s")) y0 = h - y1; }
    if (e.shiftKey && d.length === 2) {
      const k = Math.max(Math.abs(x1 - x0) / w, Math.abs(y1 - y0) / h), [mx, my] = [(x0 + x1) / 2, (y0 + y1) / 2];
      if (e.altKey) [x0, x1, y0, y1] = [mx - (k * w) / 2, mx + (k * w) / 2, my - (k * h) / 2, my + (k * h) / 2];
      else { if (d.includes("w")) x0 = x1 - k * w; else x1 = x0 + k * w; if (d.includes("n")) y0 = y1 - k * h; else y1 = y0 + k * h; }
    }
    const [nw, nh] = [Math.max(Math.abs(x1 - x0), 2), Math.max(Math.abs(y1 - y0), 2)], mid = apply(m, (x0 + x1) / 2, (y0 + y1) / 2);
    c.to.frame = [mid[0] - nw / 2, mid[1] - nh / 2, nw, nh];
    c.to.hand = true;
  },
  // A handle double-clicked goes back to where mosaic puts it; false for one that has nothing to put back
  resetCalloutHandle(g, hd) {
    if (!["land", "leave", "bend"].includes(hd?.part)) return false;
    store.update("Line back in place", (doc) => {
      const c = store.container(doc).find((it) => it.id === g.id).callout;
      if (hd.part === "bend") for (const k of ["bend", "opening", "shift"]) delete c.lines[k];
      else {
        const list = [...(c.lines[hd.part] || [null, null])];
        list[hd.k] = null;
        if (list.some(Number.isFinite)) c.lines[hd.part] = list; else delete c.lines[hd.part];
      }
      c.set = 1;
    });
    announce("Back where mosaic puts it");
    return true;
  },
};
