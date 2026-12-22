// What the commands and the Callout panel do to callouts (methods of the app).
import { rpc } from "./api.js";
import { allRegions, canvas, detachRegion, findDeep, idsWithin } from "./canvas.js";
import { PLAIN, calloutState, dissolve, drawCopy, endOf, isCallout, joinOf, lookOf, marksFor, newCallout, ownMatrix, placeCallout, radiusOf } from "./callout.js";
import { adoptFlares, remapStops } from "./calloutadopt.js";
import { isFrame } from "./callouttool.js";
import * as geo from "./calloutgeom.js";
import { inspector } from "./inspector.js";
import { store } from "./store.js";
import { announce, apply, clone, invert, itemBBox, itemLabel, uid } from "./util.js";

const plural = (n, one) => `${n} ${one}${n === 1 ? "" : "s"}`;
const listOf = (items, it) => (items.includes(it) ? items : items.map((g) => (g.type === "group" ? listOf(g.items, it) : null)).find(Boolean) || null);

export const calloutActions = {
  // The look a new callout starts with: the last one's of its kind, or the plain first (callout.PLAIN)
  calloutLook(kind = "flare") { return this.prefs.callout_looks?.[kind] || PLAIN; },
  // The callout selected, or the one being edited inside
  calloutNow() {
    const sel = store.selected();
    if (sel.length === 1 && isCallout(sel[0])) return sel[0];
    return store.scope.map((id) => findDeep(store.items(), id)).findLast(isCallout) || null;
  },
  // A callout made or changed: the next one looks like it. Called after every change; one that's only been
  // moved, or selected, changes nothing
  noteCallout(what, detail) {
    if (detail?.live) return;
    const g = this.calloutNow();
    if (!g) { this.calloutWas = null; return; }
    const look = JSON.stringify(lookOf(g));
    if (what === "selection" || this.calloutWas?.id !== g.id) {
      if (this.calloutWas?.id !== g.id) this.calloutWas = { id: g.id, look };
      return;
    }
    if (look === this.calloutWas.look) return;
    this.calloutWas.look = look;
    this.keepCalloutLook(g);
  },
  keepCalloutLook(g) { this.rememberUi({ callout_looks: { ...(this.prefs.callout_looks || {}), [g.callout.kind]: lookOf(g) } }); },

  // From the tool: from what, to what ({on}, {frame} or {adopt: an empty frame's id})
  addCallout({ from, to }) {
    let look = this.calloutLook(), gone = null;
    if (to.adopt) {   // (a frame already round something: it becomes the callout's, looking as it did)
      const f = store.item(to.adopt), b = itemBBox(f), scope = store.scopeItems();
      const on = scope.filter((it) => it !== f && !from.on.includes(it.id) && !isCallout(it) && !it.hidden && within(itemBBox(it), b)).map((it) => it.id);
      to = { on, frame: [...f.frame], rot: f.rot || 0 };
      look = frameLook(look, f);
      gone = f.id;
    }
    const g = newCallout({ from, to }, look);
    inspector.toCallout = true;   // (its panel comes into view)
    store.update("Callout", (doc) => {
      const list = store.container(doc);
      if (gone) this.fitMargins(g, list);
      placeCallout(list, g);
      if (gone) list.splice(list.findIndex((it) => it.id === gone), 1);
    }, { select: [g.id] });
    this.keepCalloutLook(store.item(g.id));
    const { ok } = calloutState(g, (id) => store.item(id)), n = to.on?.length || 0;
    announce(`Added a callout${n ? ` round ${n === 1 ? itemLabel(store.item(to.on[0]), store.doc) : plural(n, "object")}` : ", with an empty frame"}`
      + (ok ? "" : "; drag its frame off what it starts from to see the lines"));
    return g.id;
  },
  // A callout that takes an existing frame follows what's in it, as far inside it as it is
  fitMargins(g, list) {
    const { to } = g.callout, on = to.on.map((id) => list.find((it) => it.id === id)).filter(Boolean);
    delete to.hand;
    if (!on.length) return;
    const back = invert([...rotated(to.rot)]), corners = on.flatMap((it) => { const b = itemBBox(it); return [[b[0], b[1]], [b[2], b[1]], [b[2], b[3]], [b[0], b[3]]]; });
    if (to.rot) { to.hand = true; return; }   // (turned: it stays as it was drawn)
    const xs = corners.map((p) => apply(back, ...p)[0]), ys = corners.map((p) => apply(back, ...p)[1]), [x, y, w, h] = to.frame;
    // (as followCallouts measures them: lines by their points, not their widths)
    const e = on.length === 1 ? endOf(on[0]) : null, box = e && e.k !== "point" && !e.rot ? geo.frameOf(e) : [Math.min(...xs), Math.min(...ys), Math.max(...xs) - Math.min(...xs), Math.max(...ys) - Math.min(...ys)];
    to.margin = [box[0] - x, box[1] - y, x + w - box[0] - box[2], y + h - box[1] - box[3]].map((v) => Math.round(v * 1e4) / 1e4);
  },

  // Make Callout: the callout drawn by hand among the selected objects as one that follows what it joins,
  // or a new one from the smallest of them to the rest; with one object selected, from that to the next click
  async makeCallout() {
    const sel = store.selected().filter((it) => !it.locked && !isCallout(it));
    if (!sel.length) return canvas.startCallout();
    const taken = this.takeOver(sel);
    if (taken) return taken;
    if (sel.length === 1) return canvas.startCallout("point", { on: [sel[0].id] });
    const thin = (it) => it.type === "line" || it.type === "bracket" || (it.type === "shape" && !it.textbox && Math.min(it.frame[2], it.frame[3]) < 12);
    const area = (it) => { const b = itemBBox(it); return (b[2] - b[0]) * (b[3] - b[1]); };
    const small = sel.filter(thin), from = small.length && small.length < sel.length ? small : [[...sel].sort((a, b) => area(a) - area(b))[0]];
    const rest = sel.filter((it) => !from.includes(it)), frame = rest.find((it) => isFrame(it) && rest.every((o) => o === it || within(itemBBox(o), itemBBox(it))));
    return this.addCallout({ from: { on: from.map((it) => it.id) }, to: frame ? { adopt: frame.id } : { on: canvas.withLabels(rest) } });
  },
  // Callouts drawn by hand among objects, each as one live callout in the same place that looks the same;
  // null if there's none
  takeOver(sel) {
    const found = adoptFlares(store.items(), new Set(sel.map((it) => it.id)));
    if (!found.length) return null;
    const scope = [...store.scope], made = [];
    inspector.toCallout = found.length === 1;
    store.update("Make callout", (doc) => {
      const items = doc.pages[store.pageIndex].items;
      for (const f of found) {
        const g = takeIn(f, items), list = items === f.list ? items : f.list;
        list.splice(Math.max(list.indexOf(f.before), 0), 0, g);
        removeAll(items, f.uses);
        made.push(g);
      }
      // An area fill that followed one of the lines keeps its area
      const gone = new Set(found.flatMap((f) => [...f.uses]));
      for (const it of allRegions(items)) if ((it.region?.items || []).some((id) => gone.has(id))) detachRegion(it, canvas.els.get(it.id)?.regionPath);
    });
    const here = new Set(store.scopeItems().map((it) => it.id));
    if (made.every((g) => here.has(g.id))) store.select(made.map((g) => g.id));
    else { store.setScope(scope); store.select(store.scopeItems().filter((it) => made.some((g) => idsWithin([it]).has(g.id))).map((it) => it.id)); }
    this.keepCalloutLook(made[0]);
    const n = new Set(found.flatMap((f) => [...f.uses])).size;
    announce(made.length === 1 ? `${plural(n, "object")} drawn by hand ${n === 1 ? "is" : "are"} one callout now, which follows what it joins`
      : `${made.length} callouts, from ${plural(n, "object")} drawn by hand`);
    return made.map((g) => g.id);
  },

  // The Callout panel's changes: fn changes the callout's key (and may change its objects)
  editCallout(label, fn) {
    const g = this.calloutNow();
    if (!g) return;
    store.update(label, (doc) => {
      const it = findDeep(doc.pages[store.pageIndex].items, g.id);
      it.callout.set = 1;
      fn(it.callout, it, doc);
    });
  },
  // Its frame, where it is, follows everything that's in it now
  calloutTakeIn() {
    const g = this.calloutNow(), { to, from } = g.callout, round = { type: "shape", frame: to.frame, rot: to.rot || 0 }, b = itemBBox(round);
    const at = store.scopeItems().includes(g) ? store.scopeItems() : listOf(store.items(), g);
    const on = at.filter((it) => it !== g && !it.hidden && !it.callout_of && !isCallout(it) && !from.on.includes(it.id) && within(itemBBox(it), b)).map((it) => it.id);
    if (!on.length) return announce("There’s nothing wholly inside the frame");
    this.editCallout("Frame what’s inside", (k, it) => { k.to.on = on; this.fitMargins(it, at); });
    announce(this.calloutNow().callout.to.hand ? `The frame is round ${plural(on.length, "object")}; turned as it is, it stays where it is` : `The frame follows the ${plural(on.length, "object")} in it`);
  },
  panelUnits() { return inspector.units(); },
  // Where on its object it starts: a point, a box or a circle round where it starts now, or all of it
  calloutFrom(how) {
    const g = this.calloutNow(), c = g.callout, on = store.item(c.from.on[0]), { end } = calloutState(g, (id) => store.item(id));
    if (!on) return;
    const m = ownMatrix(on), [u, v] = apply(invert(m), ...end.c), pt = [Math.hypot(m[0], m[1]) || 1, Math.hypot(m[2], m[3]) || 1];
    const half = end.k !== "point" && c.from.at ? [end.w / 2, end.h / 2] : [Math.min(12, pt[0] / 4), Math.min(12, pt[1] / 4)];
    const r = Math.min(...half), size = how === "oval" ? [r, r] : half;
    this.editCallout("Callout starts from", (k) => {
      k.from.at = how === "all" ? null : how === "point" ? { k: "point", p: [u, v] } : { k: how, b: [u - size[0] / pt[0], v - size[1] / pt[1], u + size[0] / pt[0], v + size[1] / pt[1]] };
      if (!marksFor({ k: how === "point" ? "point" : "box" }).includes(k.from.mark)) k.from.mark = "none";
      delete k.lines.leave;
    });
  },
  // Its two ends the other way about: from what it framed to a frame round what it started from
  swapCallout() {
    const g = this.calloutNow(), c = g?.callout, { end } = calloutState(g, (id) => store.item(id));
    const here = (ids) => ids.filter((id) => store.item(id));
    const to = here(c.to.on), from = here(c.from.on);
    this.editCallout("Swap the callout’s ends", (k) => {
      const box = geo.frameOf(end), was = { ...k.to };
      k.from = { ...k.from, on: to, at: null, seen: geo.box(was.frame, was.r || 0, was.rot || 0), mark: marksFor({ k: "box" }).includes(k.from.mark) ? k.from.mark : "none" };
      const wide = end.k === "point" ? [box[0] - 30, box[1] - 20, 60, 40] : box;
      k.to = { ...k.to, on: from, frame: wide, rot: end.rot || 0, margin: Array(4).fill(was.margin.every((v) => v === was.margin[0]) ? was.margin[0] : 4) };
      delete k.to.hand;
      delete k.lines.leave;
      delete k.lines.land;
      delete k.side;
    });
    announce("The callout goes the other way");
  },
  // Make permanent on a callout: its lines and frame as ordinary objects, the callout apart
  async settleCallout(g) {
    const join = joinOf(g), out = join && join.items.length > 1 && join.fuse ? await rpc("fuse_permanent", { ...clone(join), part: undefined }, []) : null;
    if (findDeep(store.items(), g.id) !== g) return announce("It changed meanwhile: try again");
    let made = [];
    store.update("Make permanent", (doc) => {
      const items = doc.pages[store.pageIndex].items, list = listOf(items, findDeep(items, g.id)), it = findDeep(items, g.id);
      if (out) {
        const walk = (x) => { delete x.part; x.id = x.id && x.type === "group" ? x.id : uid("it"); if (x.type === "group") x.items.forEach(walk); };
        walk(out);
        out.id = uid("it");
        it.items = it.items.map((k) => (k.part === "join" ? out : k));
      }
      made = dissolve(it, list).out;
    });
    store.select(made.map((it) => it.id));
    announce(`The callout is ${plural(made.length, "ordinary object")} now`);
  },
  // Ungroup on callouts among the selection: the plain objects each is. Gives their ids
  ungroupCallout(items, g) {
    const { out, beside } = dissolve(g, items);
    return [...out, ...(beside ? [beside] : [])].map((it) => it.id);
  },
};

const rotated = (deg) => { const r = ((deg || 0) * Math.PI) / 180; return [Math.cos(r), Math.sin(r), -Math.sin(r), Math.cos(r), 0, 0]; };
const within = (a, b, pad = 1) => a[0] >= b[0] - pad && a[1] >= b[1] - pad && a[2] <= b[2] + pad && a[3] <= b[3] + pad;
// A look with an existing frame's own line, corners and fill
function frameLook(look, f) {
  const l = clone(look), edge = { stroke: clone(f.stroke), ...(f.outline ? { outline: clone(f.outline) } : {}) };
  l.to = { ...l.to, r: radiusOf(f), ...(f.geom === "ellipse" ? { shape: "oval" } : {}) };
  delete l.to.open;
  delete l.to.fill;
  l.parts = { ...l.parts, frame: edge };
  if (f.fill && (f.fill.opacity ?? 1) > 0) { l.to.fill = true; l.parts.fill = { fill: clone(f.fill) }; }
  return l;
}
// A callout found among objects drawn by hand (adoptFlares), as a group ready to be drawn. Its fade is made
// to look over its new area as it did over the old one, whose box was another
export function takeIn(f, items) {
  const g = newCallout(f.spec, f.look), c = g.callout;
  Object.assign(c.lines, f.set);
  if (f.bare) { c.to.show = false; return g; }
  if (f.inside.length) calloutActions.fitMargins(g, f.inside);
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
function removeAll(items, ids) {
  for (let i = items.length - 1; i >= 0; i--) {
    const it = items[i];
    if (ids.has(it.id)) items.splice(i, 1);
    else if (it.type === "group" && !isCallout(it)) { removeAll(it.items, ids); if (!it.items.length) items.splice(i, 1); }
  }
}
