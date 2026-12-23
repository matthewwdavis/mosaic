// Choosing which parts of a callout's outlines are drawn, on the page (methods of the canvas): with it on, the frame and
// the outline round what it starts from show in the stretches they can be left out by. A click on one leaves it out,
// and on one left out draws it again; the round handles at the ends of what's left out of a side move those. Escape, a
// click away or the panel's button ends it.
import { store } from "./store.js";
import { isCallout, outlinesOf } from "./callout.js";
import { cutName, toOwn } from "./calloutcut.js";
import * as geo from "./calloutgeom.js";
import { announce, clone, distToSegment, s } from "./util.js";

const REACH = 8, WHOLE = 6;      // how near a stretch a click is on it, and an end pulls onto its stretch's end, CSS px

export const cutTool = {
  startCut(id) {
    this.setTool("calloutcut");
    this.cutting = { id, over: null };
    this.drawOverlay();
    announce("Click the parts of its lines to leave out, or to draw again. Escape when you’re done");
  },
  endCut() { this.setTool("select"); announce("Done"); },
  // The stretches on the screen: [{end: "from" or "to", choice, pts}]
  cutStretches() {
    const g = store.item(this.cutting?.id);
    if (!isCallout(g)) return [];
    return Object.entries(outlinesOf(g, (id) => store.item(id))).flatMap(([end, o]) => o.choices.map((choice) => ({ end, choice, e: o.e,
      pts: geo.samples([["M", ...choice.a.q.p], ...geo.walk(o.e, choice.a.q, choice.b.q, true)], 10).map((p) => this.toScreen(...p)) })));
  },
  // The ends of what's left out of a side: [{end, i (which part), at: 1 or 2 (its start or its end), pt}]
  cutEnds() {
    const g = store.item(this.cutting?.id);
    if (!isCallout(g)) return [];
    return Object.entries(outlinesOf(g, (id) => store.item(id))).flatMap(([end, { e, hide }]) => hide.flatMap((c, i) => (c[0] % 2 ? [1, 2] : []).filter((j) => typeof c[j] === "number")
      .map((j) => ({ end, i, at: j, pt: this.toScreen(...geo.onStretch(e, c[0], c[j]).p) }))));
  },
  cutAt(pt) {
    let best = null;
    for (const x of this.cutStretches()) for (let i = 1; i < x.pts.length; i++) {
      const d = distToSegment(pt, x.pts[i - 1], x.pts[i]);
      if (d <= REACH && (!best || d < best.d)) best = { ...x, d };
    }
    return best;
  },
  cutEndAt(pt) { return this.cutEnds().find((h) => Math.hypot(h.pt[0] - pt[0], h.pt[1] - pt[1]) <= REACH) || null; },
  cutDown(p) {
    const pt = this.toScreen(...p), hd = this.cutEndAt(pt), hit = hd ? null : this.cutAt(pt);
    if (hd) {
      store.beginLive();
      this.op = { type: "cutend", hd, orig: clone(store.item(this.cutting.id)), start: p, moved: false, label: "Move where a line stops" };
    } else if (hit) { this.onCut?.(hit.end, hit.choice); this.drawOverlay(); } else this.endCut();
  },
  cutDrag(p, e) {
    const op = this.op, g = store.item(op.orig.id);
    if (!g || (!op.moved && Math.hypot(p[0] - op.start[0], p[1] - op.start[1]) * this.k < 2)) return;
    Object.assign(g, { items: clone(op.orig.items), callout: clone(op.orig.callout) });
    const { end, i, at } = op.hd, o = outlinesOf(g, (id) => store.item(id))[end], list = o.hide.map((c) => [...c]), c = list[i], a = geo.onStretch(o.e, c[0], 0).p, b = geo.onStretch(o.e, c[0], 1).p;
    let f = 0, d = Infinity;
    if (o.e.k === "oval") for (let j = 0; j <= 90; j++) { const q = geo.onStretch(o.e, c[0], j / 90).p, l = Math.hypot(q[0] - p[0], q[1] - p[1]); if (l < d) { d = l; f = j / 90; } }
    else f = ((p[0] - a[0]) * (b[0] - a[0]) + (p[1] - a[1]) * (b[1] - a[1])) / ((b[0] - a[0]) ** 2 + (b[1] - a[1]) ** 2 || 1);
    const long = geo.stretchLong(o.e, c[0]) * this.k, least = Math.min(2 / long, 0.5);
    if (this.snapEnabled(e)) f = f * long < WHOLE ? 0 : (1 - f) * long < WHOLE ? 1 : f;
    const other = typeof c[3 - at] === "number" ? c[3 - at] : at === 1 ? 1 : 0;
    c[at] = Math.round(Math.min(Math.max(f, at === 1 ? 0 : other + least), at === 1 ? other - least : 1) * 1e5) / 1e5;
    g.callout[end].hide = end === "from" ? toOwn(list, o.sides) : list;
    g.callout.set = 1;
    op.moved = true;
    store.live();
  },
  cutHover(pt) {
    const hit = this.cutEndAt(pt) ? null : this.cutAt(pt), over = hit ? `${hit.end} ${cutName(hit.e, hit.choice.cut)} ${hit.choice.a.t}` : null;
    this.stage.style.cursor = hit || this.cutEndAt(pt) ? "pointer" : "default";
    if (over === this.cutting.over) return;
    this.cutting.over = over;
    this.drawOverlay();
  },
  drawCut(o) {
    for (const x of this.cutStretches()) {
      const on = `${x.end} ${cutName(x.e, x.choice.cut)} ${x.choice.a.t}` === this.cutting.over, el = s("path", { class: `callout-cut${x.choice.off ? " off" : ""}${on ? " over" : ""}`, d: `M${x.pts.map((p) => p.map((v) => v.toFixed(2)).join(" ")).join("L")}` });
      const says = s("title");
      says.textContent = `${x.choice.off ? "Draw" : "Leave out"}: ${cutName(x.e, x.choice.cut)}`;
      el.append(says);
      o.append(el);
    }
    for (const { pt } of this.cutEnds()) o.append(s("circle", { class: "handle end", cx: pt[0], cy: pt[1], r: 4 }));
  },
};
