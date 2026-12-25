// Leaving out parts of a fused outline's line (the group's fuse_hide: fuselines.py). The engine says what
// can be left out (choices: each part of each closed object's line, between its corners and where lines
// join it; each object's sides as they are on the page; where lines from one thing come to it) and
// changes the list (fuse_edit); kept here while the group stays as it is. Choosing on the page is a tool
// of the canvas (fuseCutTool, as calloutcuttool.js is for callouts): every part shows, a click leaves one
// out or draws it again (one undo step each), Escape, a click away or the panel's button ends it.
import { rpc } from "./api.js";
import { store } from "./store.js";
import { announce, distToSegment, s } from "./util.js";

const REACH = 8;   // how near a part a click is on it, CSS px
const known = new Map();   // a group as JSON: what can be left out of it, or the promise of that
const last = new Map();    // a group's id: what could be left out of it as it last was (shown while it's asked again)

export const OPEN_TIP = "Leaves out the part of this object's line between where two lines from the same thing come to it, so the outline "
  + "opens into it, as a callout's does. A line that stops short of it is carried on to it";
export const CHOOSE_TIP = "Shows every part of the line round them on the page: the sides and corners of each shape, split where lines join "
  + "them. Click one to leave it out, or a dotted one to draw it again. Escape ends it";
export const SIDES_TIP = "Each side of this object as it is on the page. Click one to leave that side of the line out, and again to draw it";

// What can be left out of a fused group: as it was last, or null, while it's asked (the inspector and the
// canvas are drawn again when it comes: "fuse-choices" on window). fresh: only as it is now
export function choicesOf(g, fresh = false) {
  if (!g) return null;
  const key = JSON.stringify(g), got = known.get(key);
  if (got && !(got instanceof Promise)) return got;
  if (!got) {
    known.set(key, rpc("fuse_choices", g).then((c) => {
      known.set(key, c);
      last.set(g.id, c);
      while (known.size > 24) known.delete(known.keys().next().value);
      while (last.size > 24) last.delete(last.keys().next().value);
      window.dispatchEvent(new Event("fuse-choices"));
      return c;
    }).catch(() => known.delete(key)));
  }
  return fresh ? null : last.get(g.id) || null;
}
// Its fuse_hide with one change: a part, a side or an opening (fuselines.edit)
export const leftOut = (g, op) => rpc("fuse_edit", g, op);

export const fuseCutTool = {
  startFuseCut(id) {
    this.fuseCutting = { id, over: null };   // (first: the panel, drawn again as the tool changes, says Done choosing)
    this.setTool("fusecut");
    this.drawOverlay();
    window.dispatchEvent(new Event("fuse-choices"));
    announce("Click the parts of its line to leave out, or to draw again. Escape when you’re done");
  },
  endFuseCut() { this.setTool("select"); announce("Done"); },
  // The parts on the screen: [{...choice, scr: its points}]
  fuseCutParts() {
    const g = store.item(this.fuseCutting?.id), c = g?.fuse ? choicesOf(g) : null;
    return c ? c.pieces.map((p) => ({ ...p, scr: p.pts.map((q) => this.toScreen(...q)) })) : [];
  },
  fuseCutAt(pt) {
    let best = null;
    for (const x of this.fuseCutParts()) for (let i = 1; i < x.scr.length; i++) {
      const d = distToSegment(pt, x.scr[i - 1], x.scr[i]);
      if (d <= REACH && (!best || d < best.d)) best = { ...x, d };
    }
    return best;
  },
  fuseCutDown(p) {
    const hit = this.fuseCutAt(this.toScreen(...p));
    if (hit) this.onFuseCut?.(this.fuseCutting.id, hit);
    else this.endFuseCut();
  },
  fuseCutHover(pt) {
    const hit = this.fuseCutAt(pt), over = hit ? `${hit.id} ${hit.from} ${hit.to}` : null;
    this.stage.style.cursor = hit ? "pointer" : "default";
    if (over === this.fuseCutting.over) return;
    this.fuseCutting.over = over;
    this.drawOverlay();
  },
  drawFuseCut(o) {
    for (const x of this.fuseCutParts()) {
      const on = `${x.id} ${x.from} ${x.to}` === this.fuseCutting.over;
      const el = s("path", { class: `callout-cut fuse-cut${x.off ? " off" : ""}${on ? " over" : ""}`, d: `M${x.scr.map((p) => p.map((v) => v.toFixed(2)).join(" ")).join("L")}` });
      const says = s("title");
      says.textContent = `${x.off ? "Draw" : "Leave out"}: ${x.name}`;
      el.append(says);
      o.append(el);
    }
  },
};
