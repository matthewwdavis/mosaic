// Title tabs by hand (tabs.js; methods of the canvas). A click on a tab takes it in hand: the group it's one of is what's
// selected, and `tabPick` says which of its tabs the keys, the panels and these handles are for. Dragged, a tab goes along
// the frame's side and round its corners onto the next, past the others, or off the frame, where it's a text box. Its
// handles: at its ends, the room beside its words; on its outer edge, how tall it is; on its inner one, how far it's
// across the frame's edge; on a corner, how round that is; and on its words, where they are in it (their shift, as ⌘ or
// Ctrl with the arrow keys moves them). Double-clicked, each goes back to what it was at first.
import * as geo from "./calloutgeom.js";
import * as tg from "./tabgeom.js";
import { isCallout, listed, round, targetEnd } from "./callout.js";
import { endOf } from "./callout.js";
import { APART, PAD, RADIUS, SIDES, cornersOf, dress, firstLook, frameLine, holderOf, insetsOf, isTabbed, nearSide, placeOn, plainTab, putTab, readsOf, rowKey, setOut, sideOf, tabsOf, upright, wordsSize } from "./tabs.js";
import { rpc } from "./api.js";
import { store } from "./store.js";
import { announce, apply, clone, fmt, frameMatrix, itemCorners, itemLabel, pointInPoly, s, tabBase, uid } from "./util.js";
import { asRead, setShift, shiftOf, shiftWords } from "./wordplace.js";

const GAP = 6, GRAB = 8, SNAP = 6;       // its handles outside its edges, how near a press takes one, and how near a place pulls (px)
const LET_GO = 28;                       // this far off the frame, a dragged tab comes off it (px)
const ROOM = 26;                         // shorter than this on the screen, a tab has no handles on its long edges (px)
const DEEP = 24, WORDS = 4;              // less tall than this on the screen, no dot on its words (zoomed in, it leaves room to drag it by); how near a press takes that (px)

// The end (calloutgeom) a group's tabs are along: its frame, or its callout's
export const frameEnd = (g) => (isTabbed(g) ? endOf(tabBase(g)) : isCallout(g) && g.callout.to.show !== false ? targetEnd(g.callout.to) : null);
// The words of a tab, in one line
export const wordsIn = (it) => (it.text?.paragraphs || []).map((p) => (p.runs || []).map((r) => r.t).join("")).join(" ").trim();
export const tabName = (it) => (wordsIn(it) ? `“${wordsIn(it)}”` : "an empty one");
const deep = (items, id) => { for (const [it] of listed(items)) if (it.id === id) return it; return null; };

export const tabTool = {
  tabPick: null,

  // The tab in hand: {g: its group, it, inside: its group is open and it's selected in there}
  pickedTab() {
    const sel = store.doc ? store.selected() : [];
    if (sel.length !== 1) return null;
    if (sel[0].tab) { const g = holderOf(store.items(), sel[0].id); return g ? { g, it: sel[0], inside: true } : null; }
    const it = this.tabPick && tabsOf(sel[0]).find((x) => x.id === this.tabPick);
    return it ? { g: sel[0], it } : null;
  },
  // Take one in hand, or none: the frame is what's selected then
  pickTab(g, id) {
    this.tabPick = id;
    store.select([g.id]);
  },
  takeTab({ g, it, inside }) {   // (inside: its group is the one open)
    if (inside) store.select([it.id]); else this.pickTab(g, it.id);
  },
  dropTab() {
    if (!this.pickedTab() || !this.tabPick) return false;
    this.tabPick = null;
    store.emit("selection");
    this.drawOverlay();
    return true;
  },
  // The tab a press at p is on, unless something over it is: of a group here, or of the one open
  tabAt(p) {
    const items = store.scopeItems(), on = (it) => !it.hidden && pointInPoly(p, itemCorners(it));
    if (this.preview && !this.onPage(p)) return null;
    for (let i = items.length - 1; i >= 0; i--) {
      const it = items[i];
      if (it.locked || it.hidden) continue;
      if (it.tab && on(it)) { const g = holderOf(store.items(), it.id); return g ? { g, it, inside: true } : null; }
      const tab = it.type === "group" && (isTabbed(it) || isCallout(it)) ? tabsOf(it).findLast(on) : null;
      if (tab) return { g: it, it: tab };
      if (it.geom === "region" ? this.inArea(it, p) : this.hits(it, p, 4 / this.k)) return null;
    }
    return null;
  },

  // Dragging one along -----------------------------------------------------------------------------
  tabDown({ g, it, inside }, p, e) {
    this.takeTab({ g, it, inside });
    const m = [it.frame[0] + it.frame[2] / 2, it.frame[1] + it.frame[3] / 2];
    store.beginLive();
    this.op = { type: "tab", g: g.id, id: it.id, inside, start: p, grab: [p[0] - m[0], p[1] - m[1]], side: sideOf(it.tab), copy: e.altKey, moved: false, label: "Move title tab",
      before: JSON.stringify(store.items()), orig: clone(g), was: [...store.selection] };
    announce(`Title tab ${tabName(it)}, ${where(g, it)}. Drag it along the frame; double-click it to type`);
  },
  tabDragTo(p, e) {
    const op = this.op;
    if (!op.moved && Math.hypot(p[0] - op.start[0], p[1] - op.start[1]) * this.k < 3) return;
    const page = store.doc.pages[store.pageIndex];
    if (op.loose) { page.items = JSON.parse(op.before); store.selection = [...op.was]; op.loose = false; }
    const g = deep(page.items, op.g);
    if (!g) return;
    for (const k of Object.keys(g)) if (!(k in op.orig)) delete g[k];
    Object.assign(g, clone(op.orig));
    let it = g.items.find((x) => x.id === op.id);
    if (op.copy) { op.copyId ||= uid("it"); it = { ...clone(it), id: op.copyId }; it.tab.n = tabsOf(g).length; g.items.push(it); this.tabPick = op.inside ? this.tabPick : it.id; op.label = "Duplicate title tab"; }
    const e0 = frameEnd(g), mid = [p[0] - op.grab[0], p[1] - op.grab[1]], tall = it.frame[upright(it.tab) ? 2 : 3];
    op.moved = true;
    op.mark = null;
    this.snapGuides = [];
    if (geo.outBy(e0, mid) > tall / 2 + LET_GO / this.k) this.tabOff(page, g, it, mid, op);
    else {
      const { side } = nearSide(e0, mid, op.side, 6 / this.k);
      op.side = side;
      this.slideTab(g, it, e0, side, mid, e, op);
    }
    store.live();
  },
  // Off the frame: a text box where it's dropped, with the fill it had of its own
  tabOff(page, g, it, mid, op) {
    const line = it.tab.join === false, [w, h] = it.frame.slice(2), list = listWith(page.items, g);
    g.items = g.items.filter((x) => x !== it);
    if (!line) { it.stroke = null; delete it.outline; }
    if (it.tab.fill !== "own" && typeof it.tab.fill !== "number") it.fill = null;
    Object.assign(it, { frame: [round(mid[0] - w / 2), round(mid[1] - h / 2), w, h], rot: 0, geom: "rect" });
    delete it.path;
    list.splice(list.indexOf(g) + 1, 0, plainTab(it));
    op.loose = true;
    if (!op.inside) store.selection = [it.id];
  },
  slideTab(g, it, e0, side, mid, e, op) {
    const free = e.metaKey || e.ctrlKey, was = rowKey(it.tab);
    if (side !== sideOf(it.tab)) { it.tab.side = side; if (it.tab.reads && it.tab.reads !== "level") delete it.tab.reads; }
    const key = rowKey(it.tab), rows = g.tabs?.rows, others = tabsOf(g).filter((x) => x !== it && rowKey(x.tab) === key), at = placeOn(e0, it, side, mid), set = setOut(e0, others, rows);
    if (rows?.[key]?.how && !(free && key === was)) {   // (in a row it takes a place among the others)
      order(g, it, others, set, at.c);
      return;
    }
    if (rows?.[key]?.how) {   // (⌘: out of the row, everyone where they are)
      const all = setOut(e0, tabsOf(g), rows);
      for (const x of [it, ...others]) x.tab.at = tg.shareOf(all.get(x).c, all.get(x).w, all.get(x).end, all.get(x).long);
      delete rows[key].how;
    }
    let { c } = at;
    if (this.snapEnabled(e)) {
      const lo = at.end + at.w / 2, hi = at.long - lo, spots = [[at.long / 2, "middle"], ...(hi > lo ? [[lo, "end"], [hi, "end"]] : [])];
      for (const x of others) { const o = set.get(x), by = (o.w + at.w) / 2 + 2 * APART; for (const v of [o.c - by, o.c + by]) if (v > lo - 0.01 && v < hi + 0.01) spots.push([v, "beside"]); }
      const near = spots.map(([v, kind]) => ({ v, kind, d: Math.abs(v - c) })).reduce((a, b) => (b.d < a.d - 1e-9 ? b : a));
      if (near.d * this.k <= SNAP) { c = near.v; op.mark = { side, c, kind: near.kind }; }
    }
    order(g, it, others, set, c);
    it.tab.at = Math.round(tg.shareOf(c, at.w, at.end, at.long) * 1e6) / 1e6;
  },
  finishTab(op, cancelled) {
    if (cancelled || !op.moved) {
      if (op.copyId && this.tabPick === op.copyId) this.tabPick = op.id;
      store.cancelLive();
      return this.drawOverlay();
    }
    if (op.loose && op.inside) store.fixScope();
    store.endLive(op.loose ? "Take title tab off its frame" : op.label);
    if (op.loose) store.select([op.copyId || op.id]);
    else store.emit("selection");
    const g = deep(store.items(), op.g), it = deep(store.items(), op.copyId || op.id);
    if (op.loose) announce(`Off its frame, ${tabName(it)} is a text box`);
    else if (g && it) announce(`Title tab ${tabName(it)}: ${where(g, it)}`);
    this.drawOverlay();
  },

  // Its handles ------------------------------------------------------------------------------------
  tabHandles({ g, it }) {
    const e = frameEnd(g), at = e && setOut(e, tabsOf(g), g.tabs?.rows).get(it);
    if (!at) return [];
    const side = tg.sideOf(e, at.side), mid = (at.a0 + at.a1) / 2, y = (at.lo + at.hi) / 2, inside = at.sit === "in", [outer, inner] = inside ? [at.lo, at.hi] : [at.hi, at.lo], way = inside ? -1 : 1;
    const put = (a, v, da, dv) => { const [x, z] = this.toScreen(...side.at(a, v)); return [x + (side.d[0] * da + side.n[0] * dv) * GAP, z + (side.d[1] * da + side.n[1] * dv) * GAP]; };
    const out = [{ kind: "tab", part: "end", end: 0, at: put(at.a0, y, -1, 0) }, { kind: "tab", part: "end", end: 1, at: put(at.a1, y, 1, 0) }];
    if ((at.a1 - at.a0) * this.k < ROOM) return out;
    const r = cornersOf(e, it.tab), first = at.side > 1 ? 1 : 0;   // (the corner at the left, or the top)
    const spot = (at.hi - at.lo) * this.k >= DEEP ? this.wordsSpot(it) : null;
    return [...out, { kind: "tab", part: "height", at: put(mid, outer, 0, way) }, { kind: "tab", part: "depth", at: put(mid, inner, 0, -way) },
      { kind: "tab", part: "corner", at: put(first ? at.a1 - Math.min(r, at.w / 3) : at.a0 + Math.min(r, at.w / 3), outer, 0, way) },
      ...(spot ? [{ kind: "tab", part: "words", at: spot }] : [])];
  },
  // The middle of a tab's words on the screen: of their letters as the engine drew them, moved on by any shift since
  wordsSpot(it) {
    const e = this.els.get(it.id), [, , w, h] = it.frame, [l, t, r, b] = e?.words || insetsOf(it), now = shiftOf(it.text), was = e?.words ? e.drawnShift || [0, 0] : [0, 0];
    return this.toScreen(...apply(frameMatrix(it.frame, it.rot || 0), (l + w - r) / 2 + now[0] - was[0], (t + h - b) / 2 + now[1] - was[1]));
  },
  tabHandleAt(t, pt) {
    const far = (hd) => Math.max(Math.abs(pt[0] - hd.at[0]), Math.abs(pt[1] - hd.at[1]));   // (the one on its words only close to it: the rest of the tab drags the tab)
    return this.tabHandles(t).filter((hd) => far(hd) <= (hd.part === "words" ? WORDS : GRAB)).sort((a, b) => far(a) - far(b))[0] || null;
  },
  drawTabHandles(o, t) {
    const e = frameEnd(t.g);
    if (e && !t.inside) o.append(this.outlineAround(itemCorners({ type: "shape", frame: geo.frameOf(e), rot: e.rot || 0 }), "sel-outline thin"));
    o.append(this.outline(itemCorners(t.it), "sel-outline"));
    if (this.op?.type === "tab") return this.drawTabMark(o, e, this.op.mark, t.it);
    for (const hd of this.tabHandles(t)) {
      const [x, y] = hd.at, d = 5;
      o.append(hd.part === "words" ? s("circle", { class: "handle mid tab-dot", cx: x, cy: y, r: 3 })
        : hd.part === "corner" || hd.part === "depth" ? s("path", { class: `handle adjust tab-${hd.part}`, d: `M${x} ${y - d}L${x + d} ${y}L${x} ${y + d}L${x - d} ${y}Z` })
          : s("rect", { class: `handle resize tab-${hd.part}`, x: x - 4, y: y - 4, width: 8, height: 8 }));
    }
    if (this.op?.type === "tabhandle" && this.op.says) this.drawTabLabel(o, t, this.op.says);
  },
  // What a dragged one is pulled onto: the middle of its side, an end of it, or beside another
  drawTabMark(o, e, mark, it) {
    if (!mark || !e) return;
    const side = tg.sideOf(e, mark.side), a = mark.side > 1 ? side.long - mark.c : mark.c, tall = it.frame[3], [p, q] = [side.at(a, tall + 8 / this.k), side.at(a, -14 / this.k)].map((v) => this.toScreen(...v));
    o.append(s("line", { class: `snap-guide tab-${mark.kind}`, x1: p[0], y1: p[1], x2: q[0], y2: q[1] }));
  },
  drawTabLabel(o, { it }, says) {
    const ys = itemCorners(it).map((p) => this.toScreen(...p)), [x, y] = [ys.reduce((n, p) => n + p[0], 0) / 4, Math.min(...ys.map((p) => p[1])) - 18], label = s("text", { class: "snap-label", x, y, "text-anchor": "middle" });
    label.textContent = says;
    o.append(label);
  },
  tabCursor(hd, t) {
    if (hd.part === "corner") return "pointer";
    if (hd.part === "words") return "move";
    const side = tg.sideOf(frameEnd(t.g), sideOf(t.it.tab)), [x, y] = hd.part === "end" ? side.d : side.n;
    return Math.abs(x) > 0.9 ? "ew-resize" : Math.abs(y) > 0.9 ? "ns-resize" : x * y > 0 ? "nwse-resize" : "nesw-resize";
  },
  startTabHandle(hd, p) {
    const { g, it } = this.pickedTab(), e = frameEnd(g), at = setOut(e, tabsOf(g), g.tabs?.rows).get(it), q = tg.sideOf(e, at.side).to(p);
    if (hd.part === "words") {   // (its words in it: dragged as they're seen, their shift as they read)
      store.beginLive();
      this.op = { type: "tabhandle", part: "words", g: g.id, id: it.id, orig: clone(g), at, from: shiftOf(it.text), start: p, moved: false, label: "Move title tab’s words" };
      return;
    }
    const edge = { end: hd.end ? at.a1 : at.a0, height: at.sit === "in" ? at.lo : at.hi, depth: at.sit === "in" ? at.hi : at.lo, corner: 0 }[hd.part];
    store.beginLive();
    this.op = { type: "tabhandle", part: hd.part, end: hd.end, g: g.id, id: it.id, orig: clone(g), at, grab: hd.part === "corner" ? 0 : q[hd.part === "end" ? 0 : 1] - edge, start: p, moved: false,
      label: { end: "Title tab’s room", height: "Title tab’s height", depth: "How far the title tab is across the edge", corner: "Title tab’s corners" }[hd.part] };
  },
  tabHandleTo(p, ev) {
    const op = this.op, g = deep(store.items(), op.g);
    if (!g || (!op.moved && Math.hypot(p[0] - op.start[0], p[1] - op.start[1]) * this.k < 3)) return;
    Object.assign(g, clone(op.orig));
    const it = g.items.find((x) => x.id === op.id), { at } = op, t = it.tab, e = frameEnd(g), q = tg.sideOf(e, at.side).to(p), snaps = this.snapEnabled(ev), near = (v, w) => snaps && Math.abs(v - w) * this.k <= SNAP / 1.5;
    const row = g.tabs?.rows?.[rowKey(t)], mates = row?.how || row?.same ? tabsOf(g).filter((x) => rowKey(x.tab) === rowKey(t)) : [it];   // (those of a row change as one)
    op.moved = true;
    if (op.part === "words") {
      const [dx, dy] = asRead(it.rot, p[0] - op.start[0], p[1] - op.start[1]);
      // (pulled back into their place near it, as other handles are pulled, with Snap on and ⌘ not held)
      const to = [op.from[0] + dx, op.from[1] + dy].map((v) => (snaps && Math.abs(v) * this.k <= SNAP / 1.5 ? 0 : Math.round(v * 100) / 100));
      setShift(it.text, to);
      op.says = `Words ${shiftWords(to)}`;
    } else if (op.part === "end") {
      const a = q[0] - op.grab, along = at.side > 1 ? at.long - a : a, second = (op.end === 1) !== at.side > 1, i = upright(t) ? 1 : 0, room = at.long - 2 * at.end, k = row?.how ? 0.5 : t.at ?? 0.5;
      // (as wide as puts that end under the pointer, where along its side it is staying; the other end may move too)
      let w = second ? (k < 0.95 ? (along - at.end - k * room) / (1 - k) : 2 * Math.abs(along - at.c)) : k > 0.05 ? room - (along - at.end) / k : 2 * Math.abs(along - at.c);
      const words = wordsSize(it)[i], other = tabsOf(g).filter((x) => x !== it && !mates.includes(x)).map((x) => x.frame[2 + i]);
      for (const v of [words + 2 * PAD[i], ...other]) if (near(w, v)) { w = v; break; }
      const pad = Math.round(Math.max((w - words) / 2, 0) * 1e3) / 1e3;
      for (const x of mates) { x.tab.pad = x.tab.pad.map((v, j) => (j % 2 === i ? pad : v)); delete x.tab[i ? "h" : "w"]; }
      op.says = `${fmt(pad, 2)} pt beside its words`;
    } else if (op.part === "height") {
      const y = q[1] - op.grab, i = upright(t) ? 0 : 1, words = wordsSize(it)[i], drop = at.drop || 0;
      let h = at.sit === "across" ? y / Math.max(t.over ?? 0.5, 0.1) : at.sit === "in" ? -y - at.gap - drop : y - at.gap;
      const usual = words + firstLook(frameLine0(g), it.text.paragraphs[0]?.runs?.[0]).tab.pad.reduce((n, v, j) => (j % 2 === i ? n + v : n), 0);
      if (near(h, usual)) h = usual;
      const all = Math.max(h - words, 0);
      for (const x of mates) { const [a, b] = [x.tab.pad[i], x.tab.pad[i + 2]], lift = Math.min(Math.abs(b - a), all) * Math.sign(b - a); x.tab.pad = x.tab.pad.map((v, j) => (j % 2 !== i ? v : Math.round(((all + (j === i ? -lift : lift)) / 2) * 1e3) / 1e3)); delete x.tab[i ? "h" : "w"]; }
      op.says = `${fmt(words + all, 2)} pt tall`;
    } else if (op.part === "depth") {
      const tall = at.hi - at.lo, from = q[1] - op.grab, lo = at.sit === "in" ? from - tall : from;   // (its inner edge, wherever that was)
      let over = (lo + tall) / tall, sit = "across", gap = 0;
      if (snaps) for (const v of [1, 0.5, 0]) if (Math.abs(over - v) * tall * this.k <= SNAP / 1.5) over = v;
      if (over >= 1 - 1e-6) { sit = "out"; gap = Math.max(lo, 0); } else if (over <= 1e-6) { sit = "in"; gap = Math.max(-lo - tall, 0); }
      if (gap * this.k < (snaps ? SNAP / 1.5 : 0.5)) gap = 0;
      const rows = g.tabs?.rows, from0 = rowKey(t);
      for (const x of mates) {
        for (const k of ["sit", "over", "gap"]) delete x.tab[k];
        if (sit !== "out") x.tab.sit = sit;
        if (sit === "across" && Math.abs(over - 0.5) > 1e-6) x.tab.over = Math.round(over * 1e4) / 1e4;
        if (gap) x.tab.gap = Math.round(gap * 1e3) / 1e3;
      }
      if (rows?.[from0] && rowKey(t) !== from0) { rows[rowKey(t)] = rows[from0]; delete rows[from0]; }
      op.says = sit === "across" ? `${Math.round(over * 100)}% outside the edge` : `${sit === "out" ? "Outside" : "Inside"}${gap ? `, ${fmt(gap, 2)} pt off` : ", on the edge"}`;
    } else {
      const most = Math.min(...it.frame.slice(2)) / 2;
      let r = Math.min(Math.max(at.side > 1 ? at.a1 - q[0] : q[0] - at.a0, 0), most);
      for (const v of [0, RADIUS, e.r || 0]) if (v <= most && near(r, v)) { r = v; break; }
      for (const x of mates) x.tab.r = Math.round(r * 1e3) / 1e3;
      op.says = `Corners ${fmt(r, 2)} pt`;
    }
    store.live();
  },
  finishTabHandle(op, cancelled) {
    if (cancelled || !op.moved) store.cancelLive(); else { store.endLive(op.label); announce(op.says); }
    this.drawOverlay();
  },
  // Double-clicked, back to what it was at first
  resetTabHandle({ g, it }, hd) {
    if (hd.part === "words") {
      store.update("Title tab’s words in their place", () => { delete it.text.shift; });
      announce("Its words are in their place again");
      return true;
    }
    store.update("Title tab as at first", () => {
      const line = frameLine0(g), row = g.tabs?.rows?.[rowKey(it.tab)], first = (x) => firstLook(line, x.text?.paragraphs?.[0]?.runs?.[0]).tab, i = (hd.part === "end") === !upright(it.tab) ? 0 : 1;
      for (const x of row?.how || row?.same ? tabsOf(g).filter((y) => rowKey(y.tab) === rowKey(it.tab)) : [it]) {
        if (hd.part === "corner") x.tab.r = RADIUS;
        else if (hd.part === "depth") { for (const k of ["sit", "over", "gap"]) delete x.tab[k]; } else { x.tab.pad = x.tab.pad.map((v, j) => (j % 2 === i ? first(x).pad[j] : v)); delete x.tab[i ? "h" : "w"]; }
      }
    });
    announce({ corner: "Its corners are as they were at first", depth: "Outside, on the edge", end: "The usual room beside its words", height: "The usual height for its words" }[hd.part]);
    return true;
  },

  // Keys -------------------------------------------------------------------------------------------
  // The arrow keys: along its side, or in a row past the next one
  nudgeTab({ g, it }, dx, dy) {
    const e = frameEnd(g), side = e && tg.sideOf(e, sideOf(it.tab)), key = rowKey(it.tab), row = g.tabs?.rows?.[key], by = side ? side.d[0] * dx + side.d[1] * dy : 0;
    if (Math.abs(by) < 0.3 * Math.hypot(dx, dy)) return announce(`The arrow keys move a title tab along its side: ${sideOf(it.tab) % 2 ? "up and down" : "left and right"} here`);
    if (row?.how) {
      const list = tabsOf(g).filter((x) => rowKey(x.tab) === key), all = tabsOf(g), i = list.indexOf(it), to = list[i + Math.sign(by) * (sideOf(it.tab) > 1 ? -1 : 1)];
      if (!to) return announce("It’s at the end of its row");
      store.update("Move title tab", () => putTab(g, it, all.indexOf(to)));
    } else {
      store.update("Move title tab", () => {
        const at = setOut(e, tabsOf(g), g.tabs?.rows).get(it), c = at.c + (sideOf(it.tab) > 1 ? -by : by);
        it.tab.at = Math.round(tg.shareOf(c, at.w, at.end, at.long) * 1e6) / 1e6;
      });
    }
    announce(`Title tab ${tabName(it)}: ${where(g, it)}`);
  },

  // ⌘ (Ctrl) with the arrow keys: its words in it, as they're seen (dx, dy in points on the page)
  nudgeTabWords({ it }, dx, dy) {
    const [a, b] = asRead(it.rot, dx, dy), [x, y] = shiftOf(it.text), to = [x + a, y + b];
    store.update("Move title tab’s words", () => setShift(it.text, to));
    announce(`Words ${shiftWords(shiftOf(it.text))}`);
  },

  // Typing in one ---------------------------------------------------------------------------------
  // It's as big as the words so far while they're typed: measured by the engine as each letter comes, the latest only
  typedInTab() {
    const ed = this.editing, it = ed && store.item(ed.id);
    if (!it?.tab) return;
    ed.words ||= { frame: [...it.frame], insets: [...insetsOf(it)] };
    const one = { ...clone(it), text: { ...clone(it.text), paragraphs: this.editorModel() } }, key = (ed.typing = (ed.typing || 0) + 1);
    rpc("resolve", {}, [one], [], []).then(([r]) => {
      if (this.editing !== ed || ed.typing !== key) return;
      const f = r?.autofit_frame || one.frame, [l, t, rr, b] = insetsOf(one);
      store.silent(() => { const now = store.item(ed.id); if (now?.tab) { const [L, T, Rr, B] = insetsOf(now); now.frame = [now.frame[0], now.frame[1], f[2] - l - rr + L + Rr, f[3] - t - b + T + B]; ed.size = [...now.frame]; } });
      this.render({});
      this.positionEditor();
    }).catch(() => {});
  },
  // Done: the tab as it was, so what's typed is one step back from there
  untypeTab(ed) {
    const it = ed?.words && store.item(ed.id);
    if (it?.tab) store.silent(() => { it.frame = [...ed.words.frame]; it.text.insets = [...ed.words.insets]; });
  },
};

const frameLine0 = (g) => (isTabbed(g) ? frameLine(g) : g.tabs?.seen?.line || {});
const listWith = (items, g) => { if (items.includes(g)) return items; for (const [it] of listed(items)) if (it.type === "group" && it.items.includes(g)) return it.items; return items; };
// Put among the others by where it is along the side (c), so they read in the order they stand
function order(g, it, others, set, c) {
  const list = [...others].sort((a, b) => set.get(a).c - set.get(b).c), next = list.find((x) => set.get(x).c > c), all = tabsOf(g).filter((x) => x !== it);
  putTab(g, it, next ? all.indexOf(next) : list.length ? all.indexOf(list.at(-1)) + 1 : all.length);
}
// Where one is, in words
export function where(g, it) {
  const t = it.tab, side = sideOf(t), row = g.tabs?.rows?.[rowKey(t)], mates = tabsOf(g).filter((x) => rowKey(x.tab) === rowKey(t)), at = t.at ?? 0.5, [first, last] = side % 2 ? ["top", "bottom"] : ["left", "right"];
  const place = row?.how ? `${mates.indexOf(it) + 1} of ${mates.length} in its row` : Math.abs(at - 0.5) < 1e-4 ? "in the middle" : at < 1e-4 ? `at the ${first}` : at > 1 - 1e-4 ? `at the ${last}` : `${Math.round(at * 100)}% along`;
  return `${place}${row?.how ? "," : ""} ${["on the top", "on the right", "on the bottom", "on the left"][side]} of ${isCallout(g) ? "the callout’s frame" : itemLabel(g, store.doc)}`;
}
export { SIDES, dress, readsOf };
