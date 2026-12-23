// The Callout tool and a selected callout's handles, on the page (methods of the canvas).
//
// The tool: press on what the callout starts from and let go on what it goes to, or click one and then
// the other. A press on a picture starts from that point of it (near its edge, or with Option held, from
// all of it), on anything else from the whole object, on one of several selected objects from all of them,
// and on the empty page, or with ⌘ held, from that place. Let go on a panel (or one of several selected),
// it goes round it; on a bracket or a line, straight to that; on an empty frame, it takes the frame's place; on the empty page, it gets a frame there.
// The tool's other ways to start are the zooms (calloutzoom.js): the first drag marks an area of a picture, with
// a box or a circle. Then an empty frame of the same shape goes where a click is, or where a drag draws it; a
// click on a panel frames that instead. Enter puts the frame beside the picture. Asked to show the area
// enlarged (copy), the drag is all there is to do: the frame goes beside the picture with the area in it. The leader goes from a place (a press
// on a picture or a line is that place on it, on anything else the whole of it) to an object, or to the empty page or
// another place on what it points at, where it gets a label to type in.
import { store } from "./store.js";
import { areaAt, calloutState, copyable, drawCopy, endOf, isBracket, isCallout, isLeader, isRound, isThin, isZoom, mayCopy, newCallout, onlyWords, ownMatrix, partOf, placeOnItem, roomIn, sourceEnd, targetEnd } from "./callout.js";
import * as geo from "./calloutgeom.js";
import { ANGLES, bowAt, outlineAt, placeNear, stubAt, wordsEnd } from "./calloutlead.js";
import { labelAt } from "./calloutleader.js";
import { endsOf, outline } from "./calloutbrace.js";
import { AREAS, areaOf, framePlace, frameSize, kindOf } from "./calloutzoom.js";
import { announce, apply, clone, distToSegment, frameMatrix, invert, itemCorners, lineSamples, rotate, s } from "./util.js";

const NEAR_EDGE = 5;             // a press this near a picture's edge takes the whole picture, CSS px
const NEW_FRAME = [110, 80];     // a frame on the empty page, pt
const GRAB = 8, GAP = 6;         // the handles' reach, and how far a frame's stand outside it, CSS px (canvas.js's)
const TURN = 30;                 // the turn handle's distance above the frame, CSS px
const TURN_SNAP = 4;             // turning pulls onto 0°, 45°, 90°… within this many degrees
const LET_GO = 16;               // a leader's end dragged this far off its object goes somewhere else, CSS px
const CORNER = 6;                // a landing this near a frame's corner goes to it, CSS px

const holdsPicture = (it) => it.type === "picture" || it.type === "symbol" || (it.type === "group" && it.items.some(holdsPicture));
// Whether a callout starts from an area marked on something, or on the page
export const isArea = (from) => (from.on.length ? from.on.length === 1 && !!from.at && from.at.k !== "point" : from.seen?.k !== "point");
// Where that is: {m: from its own fractions to the page, b: the area in those, at: what kind it is}. On the
// page, it's all of its own box
function areaPlace(from, find) {
  const it = from.on.length ? find(from.on[0]) : null;
  if (it && from.at) return { m: ownMatrix(it), b: from.at.b, at: from.at };
  const e = from.seen;
  return { m: ownMatrix({ type: "shape", geom: "rect", frame: geo.frameOf(e), rot: e.rot || 0 }), b: [0, 0, 1, 1], at: { k: e.k, ellipse: Math.abs(e.w - e.h) > 0.01 } };
}
function setAreaPlace(from, m, b, find) {
  if (from.at && find(from.on[0])) { from.at = { ...from.at, b }; return; }
  const e = from.seen, [w, h] = [(b[2] - b[0]) * Math.hypot(m[0], m[1]), (b[3] - b[1]) * Math.hypot(m[2], m[3])];
  from.seen = { ...e, c: apply(m, (b[0] + b[2]) / 2, (b[1] + b[3]) / 2), w, h, ...(e.r ? { r: (e.r / (Math.min(e.w, e.h) || 1)) * Math.min(w, h) } : {}) };
}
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
  // Start the tool. how: "point" (a press on a picture starts from there), "leader", or a zoom's area, which the first
  // drag marks (AREAS: rect, round, ellipse or circle); from: what it starts from, chosen already; copy: a zoom that
  // shows its area enlarged
  startCallout(how = "point", from = null, copy = false) {
    this.setTool("callout");
    this.calloutHow = how;
    this.calloutKind = kindOf(how);
    this.calloutFrom = from;
    this.calloutCopy = copy;
    this.calloutAim = null;
    this.drawOverlay();
    announce(copy ? `Drag ${AREAS[how]} on a picture round the area to enlarge` : how === "bracket" ? "Drag along what the bracket spans, or click an object for a side of it" : how === "leader" ? (from ? "Click where its label goes, or the label it goes to" : "Drag from what the leader points at to where its label goes")
      : from ? (isZoom(this.calloutKind) ? "Click where its frame goes, or a panel to frame that; Enter puts it beside the picture" : "Click the panel the callout goes to, or the empty page for a frame there")
      : how === "point" ? "Drag from what the callout starts from to the panel it goes to"
        : `Drag ${AREAS[how]} round the area to show more of`);
  },
  // The object under p a callout can join (not another callout). up: outside the group being worked in too
  calloutHit(p, up = false, may = () => true) {
    const sel = store.selected().filter((it) => !it.locked && !isCallout(it));   // (several selected: one of them, whatever lies over it)
    const mine = sel.length > 1 && sel.findLast((it) => this.hits(it, p, 4 / this.k));
    if (mine) return mine;
    for (const list of up ? levels(store.items(), store.scope) : [store.scopeItems()]) {
      const hit = list.findLast((it) => !it.locked && !it.hidden && !isCallout(it) && it.geom !== "region" && this.hits(it, p, 4 / this.k) && may(it));
      if (hit) return hit;
    }
    return null;
  },
  calloutSource(p, e, leader = this.calloutKind === "leader") {
    // (a leader's arrowhead is often right beside words: the empty room in their text box isn't them)
    const words = (it) => !leader || !onlyWords(it) || geo.outBy(wordsEnd(geo.box(it.frame, 0, it.rot || 0), this.els.get(it.id)?.words || roomIn(it)), p) * this.k <= 4;
    const free = { on: [], seen: geo.point(...p) }, hit = e?.metaKey || e?.ctrlKey ? null : this.calloutHit(p, false, words);
    if (!hit) return free;
    const sel = store.selected().filter((it) => !it.locked && !isCallout(it));
    if (sel.length > 1 && sel.includes(hit)) return { on: sel.map((it) => it.id) };
    if (leader) return !e?.altKey && (holdsPicture(hit) || hit.type === "line") ? { on: [hit.id], at: placeOnItem(hit, p) } : { on: [hit.id] };
    const edge = itemCorners(hit).some((q, i, poly) => distToSegment(p, q, poly[(i + 1) % poly.length]) * this.k <= NEAR_EDGE);
    return holdsPicture(hit) && !edge && !e?.altKey ? { on: [hit.id], at: placeOnItem(hit, p) } : { on: [hit.id] };
  },
  // What a callout from `from` goes to at p: {on: panels}, {adopt: an empty frame's id} or {frame}
  calloutTarget(p, e, from, leader = this.calloutKind === "leader") {
    if (this.tool === "callout" && this.calloutKind === "bracket") return this.spanTarget(p, e, from);
    if (leader) {   // (over what it points at, or with ⌘, a place)
      const hit = e?.metaKey || e?.ctrlKey ? null : this.calloutHit(p, true);
      return hit && !from.on.includes(hit.id) ? { on: [hit.id] } : { at: p };
    }
    const hit = e?.metaKey || e?.ctrlKey ? null : this.calloutHit(p, true), [w, h] = NEW_FRAME;
    if (!hit || from.on.includes(hit.id)) {   // (inside an empty frame, it's that)
      const round = !(e?.metaKey || e?.ctrlKey) && store.scopeItems().findLast((it) => isFrame(it) && !it.locked && !it.hidden && !from.on.includes(it.id) && this.inside(it, p));
      if (round) return { adopt: round.id };
    }
    if ((!hit || from.on.includes(hit.id)) && isZoom(this.calloutKind)) {   // (an empty frame of the area's shape)
      const end = this.calloutEnd(from), [fw, fh] = frameSize(end);
      return { frame: [p[0] - fw / 2, p[1] - fh / 2, fw, fh], rot: end.rot || 0 };
    }
    if (!hit || from.on.includes(hit.id)) return { frame: [p[0] - w / 2, p[1] - h / 2, w, h] };
    if (isFrame(hit) && store.scopeItems().includes(hit)) return { adopt: hit.id };
    const sel = store.selected().filter((it) => !it.locked && !isCallout(it) && !from.on.includes(it.id));
    const on = sel.length > 1 && sel.includes(hit) ? sel : [hit];
    return on.every(isThin) ? { on: on.map((it) => it.id), bare: true } : { on: this.withLabels(on), round: on.length === 1 && isRound(on[0]) };
  },
  calloutEnd(from) { return sourceEnd(from, (id) => store.item(id)).end; },
  // The frame a drag draws once what it starts from is chosen, round for a circle; null if it began on something
  // else, unless that was with ⌘
  calloutDrawn(op) {
    if (this.calloutKind === "leader" || this.calloutKind === "bracket") return null;
    const hit = op?.type === "calloutto" && op.moved && !(op.keys?.metaKey || op.keys?.ctrlKey) ? this.calloutHit(op.start) : null;
    if (op?.type !== "calloutto" || !op.moved || (hit && !op.from.on.includes(hit.id))) return null;
    const [x0, y0, x1, y1] = this.calloutHow === "circle" ? this.roundDrag(op)
      : [Math.min(op.start[0], op.cur[0]), Math.min(op.start[1], op.cur[1]), Math.max(op.start[0], op.cur[0]), Math.max(op.start[1], op.cur[1])];
    return { frame: [x0, y0, x1 - x0, y1 - y0] };
  },
  // Beside the picture, for Enter, and to show before the pointer says where
  calloutBeside(from) {
    const end = this.calloutEnd(from), pic = from.on.length === 1 ? store.item(from.on[0]) : null, page = store.page();
    return { frame: framePlace(end, pic, page), rot: end.rot || 0 };
  },
  // Panels' ids with their letters': a letter that goes with its panel is framed with it
  withLabels(items) {
    const ids = items.map((it) => it.id);
    return [...ids, ...levels(store.items(), store.scope).flat().filter((it) => it.attach?.to && ids.includes(it.attach.to) && !ids.includes(it.id)).map((it) => it.id)];
  },
  calloutDown(p, e) {
    if (this.calloutFrom) { this.op = { type: "calloutto", start: p, cur: p, from: this.calloutFrom, keys: e }; return; }
    if (this.calloutKind === "bracket") {
      const targets = this.snapTargets([]), at = this.spanSnap(p, targets, e);
      this.op = { type: "calloutspan", start: at, press: p, cur: at, targets, keys: e };
      return;
    }
    if (this.calloutCopy) {   // (the picture there, whatever lies over it)
      const pic = this.pictureAt(p);
      if (pic) this.op = { type: "calloutarea", on: pic.id, start: p, cur: p }; else announce("Drag on a picture, round the area to enlarge");
      return;
    }
    if (AREAS[this.calloutHow]) {
      const on = this.calloutHit(p);   // (on the empty page, that place on it)
      this.op = { type: "calloutarea", on: on && !isThin(on) ? on.id : null, start: p, cur: p };
      return;
    }
    this.op = { type: "calloutdraw", start: p, cur: p, from: this.calloutSource(p, e) };
    this.drawOverlay();
  },
  calloutDrag(p, e) {
    const op = this.op;
    op.cur = p;
    op.keys = { metaKey: e.metaKey, ctrlKey: e.ctrlKey, altKey: e.altKey };
    const [x, y] = op.press || op.start;
    if (Math.hypot(p[0] - x, p[1] - y) * this.k > 4) op.moved = true;
    if (op.type === "calloutspan" && op.moved) op.cur = this.spanEnd(op.start, p, op.targets, e);
    this.drawOverlay();
  },
  calloutHover(p, e) {
    this.calloutAim = p;
    this.calloutKeys = e && { metaKey: e.metaKey, ctrlKey: e.ctrlKey, altKey: e.altKey };
    this.spanFrom = this.calloutKind === "bracket" && !this.calloutFrom && e && this.snapEnabled(e) && this.tickNear(p) ? this.spanSnap(p, this.snapTargets([]), e) : null;
    this.drawOverlay();
  },
  finishCallout(op, cancelled) {
    this.drawOverlay();
    if (cancelled) return;
    if (op.type === "calloutspan") return this.finishSpan(op.moved ? op : { ...op, start: op.press });
    if (op.type === "calloutarea") {
      const from = this.areaDragged(op);
      if (from && this.calloutCopy) return this.enlargeArea(from);
      return from ? this.startCallout(this.calloutHow, from) : undefined;
    }
    if (op.type === "calloutdraw" && !op.moved) {   // (a click: what it goes to is the next one)
      this.calloutFrom = op.from;
      this.calloutAim = null;
      this.drawOverlay();
      announce(this.calloutKind === "leader" ? "Now click where its label goes, or the label it goes to" : "Now click the panel the callout goes to, or the empty page for a frame there");
      return;
    }
    // From an area already marked, a drag on the empty page draws the frame itself
    this.makeCalloutTo(op.from, this.calloutDrawn(op) || this.calloutTarget(op.cur, op.keys, op.from));
  },
  // The area shown enlarged beside its picture: as much of it as shows on that, a circle cut short staying round
  enlargeArea(from) {
    const pic = store.item(from.on[0]), [l, t, r, b] = pic.crop || [0, 0, 0, 0], [u0, v0, u1, v1] = from.at.b, m = ownMatrix(pic);
    const x = [Math.max(u0, l), Math.min(u1, 1 - r)], y = [Math.max(v0, t), Math.min(v1, 1 - b)], [mw, mh] = [Math.hypot(m[0], m[1]), Math.hypot(m[2], m[3])];
    if ((x[1] - x[0]) * mw < 0.5 || (y[1] - y[0]) * mh < 0.5) return announce("Drag on a picture, round the area to enlarge");
    if (from.at.k === "oval" && !from.at.ellipse) {
      const d = Math.min((x[1] - x[0]) * mw, (y[1] - y[0]) * mh);
      for (const [v, k, cut] of [[x, d / mw, u0 < l], [y, d / mh, v0 < t]]) if (cut) v[0] = v[1] - k; else v[1] = v[0] + k;
    }
    from.at.b = [x[0], y[0], x[1], y[1]];
    this.makeCalloutTo(from, this.calloutBeside(from), true);
  },
  makeCalloutTo(from, to, copy = false) {
    const kind = this.calloutKind;
    this.calloutFrom = null;
    this.setTool("select");
    this.onCallout?.({ from, to, kind, copy });
  },
  // The area dragged, on what it's on: a level box or circle on the page, or a turned picture's own way round
  areaDragged(op) {
    const it = op.on && store.item(op.on), look = areaOf(this.calloutHow);
    if (Math.hypot(op.cur[0] - op.start[0], op.cur[1] - op.start[1]) * this.k < 6) return null;
    const [x0, y0, x1, y1] = look.round ? this.roundDrag(op) : [...op.start, ...op.cur], c = [(x0 + x1) / 2, (y0 + y1) / 2], { round, ...at } = look;
    const rot = it && !round ? ((it.rot || 0) % 180 + 180) % 180 : 0, [dx, dy] = apply(rotate(-rot), x1 - x0, y1 - y0), box = [c[0] - Math.abs(dx) / 2, c[1] - Math.abs(dy) / 2, Math.abs(dx), Math.abs(dy)];
    const end = at.k === "oval" ? geo.oval(box, rot) : geo.box(box, ((at.corner || 0) * Math.min(box[2], box[3])) / 2, rot);
    return it ? { on: [it.id], at: areaAt(it, end, at) } : { on: [], seen: end };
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
      const oval = areaOf(this.calloutHow).k === "oval", [x0, y0, x1, y1] = this.calloutHow === "circle" ? this.roundDrag(op) : [Math.min(op.start[0], op.cur[0]), Math.min(op.start[1], op.cur[1]), Math.max(op.start[0], op.cur[0]), Math.max(op.start[1], op.cur[1])];
      const [a, b] = [this.toScreen(x0, y0), this.toScreen(x1, y1)], w = b[0] - a[0], h = b[1] - a[1];
      o.append(oval ? s("ellipse", { class: "callout-area", cx: a[0] + w / 2, cy: a[1] + h / 2, rx: w / 2, ry: h / 2 })
        : s("rect", { class: "callout-area", x: a[0], y: a[1], width: w, height: h, rx: ((areaOf(this.calloutHow).corner || 0) * Math.min(w, h)) / 2 }));
      return;
    }
    if (op?.type === "calloutspan") { if (op.moved) this.drawSpan(o, op); return; }
    const span = this.calloutKind === "bracket", waiting = !p && this.calloutFrom && (span || isZoom(this.calloutKind));
    if (!p && !waiting) { if (this.calloutFrom) this.drawCalloutEnd(o, this.calloutFrom); return; }
    const keys = op?.keys || this.calloutKeys, from = op?.from || this.calloutFrom || (AREAS[this.calloutHow] ? null : this.calloutSource(p, keys, span ? false : undefined));
    if (!from) return;
    if (span && !this.calloutFrom && this.spanFrom && !op) {   // (on a tick: where the bracket would start)
      const [x, y] = this.toScreen(...this.spanFrom);
      this.drawSnapGuides(o);
      o.append(s("circle", { class: "callout-point", cx: x, cy: y, r: 4 }));
      return;
    }
    if (span && !this.calloutFrom) { if (from.on.length) this.drawCalloutEnd(o, { ...from, at: null }); return; }
    this.drawCalloutEnd(o, from);
    if (!this.calloutFrom && !op?.moved) return;
    let to = waiting ? (span ? this.spanBeside(from) : this.calloutBeside(from)) : this.calloutDrawn(op) || this.calloutTarget(p, keys, from);
    if (span) {
      for (const id of to.on || []) { const it = store.item(id); if (it) o.append(this.outline(itemCorners(it), "callout-end")); }
      for (const it of drawCopy(this.calloutBracket(from, to), items).parts) this.drawCalloutGhost(o, it);
      return;
    }
    if (to.at) to = { label: labelAt(p, this.calloutEnd(from), this.calloutLook?.("leader"), this.defaults?.text) };
    if (to.adopt) { const f = store.item(to.adopt); to = { frame: f.frame, rot: f.rot || 0 }; }
    for (const id of to.on || []) { const it = store.item(id); if (it) o.append(this.outline(itemCorners(it), "callout-end")); }
    for (const it of drawCopy(newCallout({ from, to, kind: this.calloutKind }, this.calloutLook?.(this.calloutKind)), items).parts) this.drawCalloutGhost(o, it);
  },
  drawCalloutEnd(o, from) {
    const on = from.on.map((id) => store.item(id)).filter(Boolean);
    if (from.at?.k === "point" || (!on.length && from.seen.k === "point")) {
      const [x, y] = this.toScreen(...(on.length ? apply(ownMatrix(on[0]), ...from.at.p) : from.seen.c));
      o.append(s("circle", { class: "callout-point", cx: x, cy: y, r: 5 }));
      return;
    }
    if (from.at?.k === "stretch" || (!on.length && from.seen.h < 1e-6)) {
      const [p, q] = endsOf(this.calloutEnd(from)).map((v) => this.toScreen(...v));
      o.append(s("path", { class: "callout-area", d: `M${p[0]} ${p[1]}L${q[0]} ${q[1]}` }));
      return;
    }
    if (!on.length) { const [x, y, w, h] = geo.frameOf(from.seen); o.append(this.outline(itemCorners({ type: "shape", frame: [x, y, w, h], rot: from.seen.rot || 0 }), "callout-end")); }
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
      o.append(s("path", { class: cls, d: it.path.subpaths.flatMap((q) => q.cmds).map(([op, ...v]) => op + [0, 2, 4].filter((i) => i < v.length).map((i) => at(v[i] + x, v[i + 1] + y)).join(" ")).join("") }));
    } else if (it.geom === "rightBracket" || it.geom === "rightBrace") {
      o.append(s("path", { class: cls, d: outline(it).map(([op, ...v]) => op + [0, 2, 4].filter((i) => i < v.length).map((i) => at(v[i], v[i + 1])).join(" ")).join("") }));
    } else if (it.part !== "fill" && it.part !== "copy") {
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
    const c = g.callout, find = (id) => store.item(id), state = calloutState(g, find), { ok, s: src, b, t, end } = state, out = [];
    const at = (p) => this.toScreen(...p), co = (part, p, more = {}) => out.push({ kind: "callout", part, at: at(p), ...more });
    if (isBracket(g)) this.bracketHandles(g, state, co);
    else if (isLeader(g)) {
      if (ok && b.handle && (c.lines.shape === "curved" || Math.hypot(b.handle[0] - b.from[0], b.handle[1] - b.from[1]) * this.k > 2)) co("bow", b.handle);
      if (ok) co(t.k === "point" ? "to" : "place", b.to); else if (t.k === "point") co("to", t.c);
      co("from", ok && !isArea(c.from) ? b.from : end.c);
    } else if (ok) {
      const [l, r] = b.lines, apartBy = Math.hypot(l.from.p[0] - r.from.p[0], l.from.p[1] - r.from.p[1]) * this.k;
      b.lines.forEach((line, k) => { if (line.bend && c.lines.show !== false) co("bend", line.bend, { k }); });
      if (!b.over && c.lines.show !== false) b.lines.forEach((line, k) => co("land", line.to.p, { k }));   // (over each other, their lines go along the outside)
      if (!b.over && c.lines.show !== false && apartBy > 24 && (src.k === "oval" || b.sides.s !== null)) b.lines.forEach((line, k) => co("leave", line.from.p, { k }));
      co("from", end.k === "point" || end.k === "oval" || isArea(c.from) ? end.c : [(l.from.p[0] + r.from.p[0]) / 2, (l.from.p[1] + r.from.p[1]) / 2]);
    } else co("from", end.c);
    if (isArea(c.from) && !isBracket(g)) {
      const { m, b: [u0, v0, u1, v1] } = areaPlace(c.from, find);
      const mid = at(apply(m, (u0 + u1) / 2, (v0 + v1) / 2));   // (just outside its corners, so a small one's aren't in the way of its middle)
      [[u0, v0], [u1, v0], [u1, v1], [u0, v1]].forEach((q, k) => {
        const p = at(apply(m, ...q)), d = Math.hypot(p[0] - mid[0], p[1] - mid[1]) || 1;
        out.push({ kind: "callout", part: "area", at: p.map((x, i) => x + ((x - mid[i]) / d) * GAP * Math.SQRT2), k });
      });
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
    // (over a leader's own label, a press anywhere moves that)
    const label = isLeader(g) || isBracket(g) ? partOf(g, "label") : null, onLabel = label && this.inside(label, this.toPage(...pt)), reach = (hd) => (onLabel && hd.part === "place" ? 0 : GRAB);
    const near = this.calloutHandles(g).filter((hd) => far(hd) <= reach(hd)).sort((a, b) => far(a) - far(b))[0];
    if (!near && onLabel && isBracket(g)) return { kind: "callout", part: "label", at: pt };   // (a leader's moves with the whole of it)
    if (near || isBracket(g) || !isArea(g.callout.from) || g.callout.from.mark !== "outline") return near || null;
    // An area's outline moves the area, as its round handle does
    const mark = partOf(g, "mark"), p = this.toPage(...pt), on = mark && Math.abs(geo.outBy(sourceEnd({ ...g.callout.from, gap: 0 }, (id) => store.item(id)).end, p) - (g.callout.from.gap || 0)) * this.k;
    return on !== null && on <= 4 && !this.overFrame(g, p) ? { kind: "callout", part: "from", at: pt } : null;
  },
  overFrame(g, p) { return g.callout.to.show !== false && Math.abs(geo.outBy(targetEnd(g.callout.to), p)) * this.k <= 4; },
  drawCalloutHandles(o, g) {
    const to = g.callout.to, own = isLeader(g) || isBracket(g) ? partOf(g, "label") : null;
    if (own) o.append(this.outlineAround(itemCorners(own), "sel-outline thin"));
    if (to.show !== false) o.append(this.outlineAround(itemCorners({ type: "shape", frame: to.frame, rot: to.rot || 0 }), "sel-outline"));
    for (const hd of this.calloutHandles(g)) {
      const [x, y] = hd.at, d = 5;
      if (["land", "leave", "bend", "bow", "place", "tip"].includes(hd.part)) {
        const l = g.callout.lines, k = g.callout.bracket, set = hd.part === "tip" ? Number.isFinite((hd.end === "to" ? k.to : k)?.tip) : hd.part === "place" ? !!to.place : hd.part === "bow" ? !!l.way || Number.isFinite(l.lean) || Number.isFinite(l.stub) : hd.part === "bend" || Number.isFinite(g.callout.lines[hd.part]?.[hd.k]);
        o.append(s("path", { class: `handle adjust${set ? "" : " auto"}`, d: `M${x} ${y - d}L${x + d} ${y}L${x} ${y + d}L${x - d} ${y}Z` }));
      } else if (hd.part === "to") o.append(s("circle", { class: `handle end${to.on.length ? " linked" : ""}`, cx: x, cy: y, r: 5 }));
      else if (hd.part === "from") o.append(s("circle", { class: `handle end${g.callout.from.on.length ? " linked" : ""}`, cx: x, cy: y, r: 5 }));
      else if (hd.kind === "rotate") o.append(s("circle", { class: "handle rot", cx: x, cy: y, r: 5 }));
      else o.append(s("rect", { class: "handle resize", x: x - 4, y: y - 4, width: 8, height: 8 }));
    }
  },
  startCalloutDrag(hd, p) {
    const g = store.selected()[0], c = g.callout, label = { from: "Move callout's start", area: "Resize callout's start", land: "Move where a line lands", leave: "Move where a line leaves",
      bend: "Move callout's bend", bow: c.lines.shape === "bent" ? "Move leader's elbow" : "Curve leader", place: "Move where leader ends", to: "Move leader's end", frame: "Resize callout's frame", turn: "Turn callout's frame", span: "Resize bracket", label: "Move bracket's label", tip: "Move bracket's tip" }[hd.part];
    store.beginLive();
    const local = apply(invert(frameMatrix(c.to.frame, c.to.rot || 0)), ...p), [, , w, h] = c.to.frame, d = hd.dir || "";
    this.op = { type: "callout", part: hd.part, k: hd.k, end: hd.end, dir: d, orig: clone(g), start: p, moved: false, label,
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
    if (isBracket(g) && ["from", "span", "tip", "label"].includes(op.part)) this.dragBracket(c, op, p, e, state);
    else if (op.part === "from" && isArea(op.orig.callout.from) && !e.altKey) {
      this.dragCalloutPlace(c, op, p, e, state.end);
    } else if (op.part === "from") {
      const { on, at, seen } = this.calloutSource(p, e, isLeader(g));
      Object.assign(c.from, { on, at: at || null, ...(seen ? { seen } : {}) });
      if (!["none", "dot", "ring"].includes(c.from.mark) && (at?.k === "point" || !on.length)) c.from.mark = "none";
      delete c.lines.leave;
    } else if (["bow", "place", "to"].includes(op.part)) this.dragLeader(c, op, p, e, state);
    else if (op.part === "area") this.dragCalloutArea(c, op, p, e);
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
  // A leader's curve or elbow, and its end at the label: along the label's outline, or right off an object of the
  // page's, onto another one or the empty page
  dragLeader(c, op, p, e, { ok, b, t }) {
    const { lines, to } = c, snaps = this.snapEnabled(e);
    if (op.part === "bow") {
      if (!ok) return;
      if (lines.shape === "bent") {
        const stub = stubAt(b, p), out = [b.middle[0] - b.to[0], b.middle[1] - b.to[1]], a = out[0] * b.n[0] + out[1] * b.n[1], across = Math.abs(out[0] * b.n[1] - out[1] * b.n[0]);
        const turn = (Math.atan2(across, a - Math.min(stub, a)) * 180) / Math.PI, angle = snaps ? ANGLES.find((x) => Math.abs(x - turn) < 2.5) : null;
        delete lines.angle;
        delete lines.stub;
        if (angle) lines.angle = angle; else lines.stub = Math.round(Math.min(stub, a) * 1e3) / 1e3;
        return;
      }
      const long = Math.hypot(b.to[0] - b.middle[0], b.to[1] - b.middle[1]) * this.k, { bow, lean, way } = bowAt(b.middle, b.to, p);
      delete lines.pull;
      Object.assign(lines, { bow: bow * long < 2 && snaps ? 0 : Math.round(bow * 1e5) / 1e5, way });
      if (snaps && Math.abs(lean - 0.5) * long < CORNER) delete lines.lean; else lines.lean = Math.round(lean * 1e5) / 1e5;
      return;
    }
    const end = t.k === "point" ? null : t, on = to.on.length ? store.item(to.on[0]) : null, [side, share] = end ? placeNear(end, p) : [];
    // (with ⌘ held, over an object it goes to: right there, such as beside the shorter of two lines of words)
    if (on && !snaps && geo.outBy(end || endOf(on), p) < -0.5) {
      for (const k of ["place", "gap", "words"]) delete to[k];
      to.spot = placeOnItem(on, p);
      return;
    }
    if (end && (to.label || (c.label && !on) || Math.hypot(...[0, 1].map((i) => p[i] - outlineAt(end, side, share).p[i])) * this.k < LET_GO || (on && this.hits(on, p, 0)))) {
      const long = (side % 2 ? end.h : end.w) * this.k, mid = snaps && Math.abs(share - 0.5) * long < CORNER;
      to.place = [side, mid ? 0.5 : Math.round(share * 1e5) / 1e5];
      return;
    }
    const next = this.calloutTarget(p, e, c.from, true);
    for (const k of ["place", "spot", "words", "gap"]) delete to[k];
    Object.assign(to, next.on ? { on: next.on } : { on: [], frame: [...this.snapPoint(p, op.targets, e), 0, 0], rot: 0 });
  },
  dragCalloutArea(c, op, to, e) {
    const { from } = op.orig.callout, find = (id) => store.item(id), { m, b: was, at } = areaPlace(from, find), b = [...was];
    const kept = !!c.to.copy && mayCopy(c) && !!copyable(from, find), hold = (x) => (kept ? Math.min(Math.max(x, 0), 1) : x);   // (enlarged, it stays on its picture)
    const i = [0, 3].includes(op.k) ? 0 : 2, j = op.k < 2 ? 1 : 3, at0 = apply(m, was[i], was[j]), off = (op.corner ||= [op.start[0] - at0[0], op.start[1] - at0[1]]);
    const [u, v] = apply(invert(m), to[0] - off[0], to[1] - off[1]);
    b[i] = hold(u);
    b[j] = hold(v);
    if ((at.k === "oval" && !at.ellipse) || e.shiftKey) {   // (a circle stays round, anything else with Shift: on the page)
      const [mx, my] = [Math.hypot(m[0], m[1]), Math.hypot(m[2], m[3])], [sx, sy] = [Math.sign(b[i] - b[2 - i]) || 1, Math.sign(b[j] - b[4 - j]) || 1];
      let d = Math.max(Math.abs(b[2] - b[0]) * mx, Math.abs(b[3] - b[1]) * my);
      if (kept) d = Math.min(d, (sx > 0 ? 1 - b[2 - i] : b[2 - i]) * mx, (sy > 0 ? 1 - b[4 - j] : b[4 - j]) * my);
      b[i] = b[2 - i] + (sx * d) / mx;
      b[j] = b[4 - j] + (sy * d) / my;
    }
    setAreaPlace(c.from, m, [Math.min(b[0], b[2]), Math.min(b[1], b[3]), Math.max(b[0], b[2]), Math.max(b[1], b[3])], find);
  },
  // An area carried to another place on its picture, as large as it is; right off it and onto another, it's on that
  dragCalloutPlace(c, op, p, e, end) {
    const { from } = op.orig.callout, mid = [end.c[0] + p[0] - op.start[0], end.c[1] + p[1] - op.start[1]], moved = { ...end, c: mid };
    let it = store.item(from.on[0]);
    if (!it) { Object.assign(c.from, { on: [], at: null, seen: moved }); return; }
    if (geo.outBy(endOf(it), mid) > 0) { const hit = e.metaKey || e.ctrlKey ? null : this.calloutHit(mid); if (hit && holdsPicture(hit)) it = hit; }
    const at = areaAt(it, moved, from.at);
    if (c.to.copy && it.type === "picture") for (const k of [0, 1]) {   // (enlarged, all of it stays on its picture)
      const off = at.b[k] < 0 ? -at.b[k] : at.b[k + 2] > 1 ? Math.max(1 - at.b[k + 2], -at.b[k]) : 0;
      at.b[k] += off;
      at.b[k + 2] += off;
    }
    Object.assign(c.from, { on: [it.id], at });
  },
  // The frame dragged by a handle, along its own sides: Shift keeps its proportions, Option its middle
  dragCalloutFrame(c, op, p, e) {
    const o = op.orig.callout.to, m = frameMatrix(o.frame, o.rot || 0), [, , w, h] = o.frame, d = op.dir;
    const q = apply(invert(m), ...this.snapPoint(apply(m, ...apply(invert(m), ...p).map((v, i) => v - op.grab[i])), op.targets, e));
    let [x0, y0, x1, y1] = [d.includes("w") ? q[0] : 0, d.includes("n") ? q[1] : 0, d.includes("e") ? q[0] : w, d.includes("s") ? q[1] : h];
    if (e.altKey) { if (d.includes("w")) x1 = w - x0; if (d.includes("e")) x0 = w - x1; if (d.includes("n")) y1 = h - y0; if (d.includes("s")) y0 = h - y1; }
    // Showing the area enlarged it keeps the area's proportions, and a circle's empty frame stays a circle
    const { from, to } = op.orig.callout, find = (id) => store.item(id), end = this.calloutEnd(from);
    const tied = to.copy && mayCopy({ to }) && copyable(from, find) ? end.h / (end.w || 1) : to.like && !to.on.length && isArea(from) && end.k === "oval" && !(from.at || {}).ellipse && Math.abs(end.w - end.h) < 0.01 ? 1 : null;
    if (tied && d.length === 1) {   // (a side: the other two go with it, about the middle)
      const along = ["n", "s"].includes(d);
      if (along) { const half = (y1 - y0) / tied / 2; [x0, x1] = [w / 2 - half, w / 2 + half]; } else { const half = ((x1 - x0) * tied) / 2; [y0, y1] = [h / 2 - half, h / 2 + half]; }
    }
    if ((e.shiftKey || tied) && d.length === 2) {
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
    if (hd && isBracket(g) && this.resetBracketHandle(g, hd)) return true;
    if (!["land", "leave", "bend", "bow", "place"].includes(hd?.part)) return false;
    store.update("Line back in place", (doc) => {
      const c = store.container(doc).find((it) => it.id === g.id).callout;
      if (hd.part === "place") delete c.to.place;
      else if (hd.part === "bow") { for (const k of ["lean", "way", "stub", "pull"]) delete c.lines[k]; if (c.lines.shape === "bent") c.lines.angle ??= ANGLES[1]; else c.lines.bow = 0.18; }
      else if (hd.part === "bend") for (const k of ["bend", "opening", "shift"]) delete c.lines[k];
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
