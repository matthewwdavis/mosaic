// What the commands and the Callout panel do to callouts (methods of the app).
import { rpc } from "./api.js";
import { allLines, allRegions, canvas, detachRegion, findDeep, idsWithin } from "./canvas.js";
import { PLAIN, areaAt, calloutState, copyable, dissolve, enlargedLook, fitMargins, calloutsIn, followCallouts, isBracket, isCallout, isLeader, isThin, isZoom, joinOf, lookOf, markCut, marksFor, newCallout, outlinesOf, ownMatrix, partOf, placeCallout, placeOnItem, plainLook, radiusOf, sourceEnd, wearLook, wordsOf } from "./callout.js";
import { leaves, takeOver } from "./calloutadopt.js";
import { asStretch, bracketPlaces, fromBracket, isBracketShape, letGo, letLabelGo, newBracket, newLabel, setGo, setTip, setWhere, toBracket, towardsIn } from "./calloutbracket.js";
import { sideAt } from "./calloutbrace.js";
import { fromLeader, labelAndTarget, labelAt, labelIn, labelOut, toLeader } from "./calloutleader.js";
import { adoptCallouts, areaOf, calloutFromInset, insetsAmong, kindOf, whyNot } from "./calloutzoom.js";
import { isArea, isFrame, levels } from "./callouttool.js";
import { cutName, toOwn, toggled } from "./calloutcut.js";
import * as geo from "./calloutgeom.js";
import { inspector } from "./inspector.js";
import { store } from "./store.js";
import { announce, apply, clone, invert, itemBBox, itemLabel, rotate, uid } from "./util.js";

const plural = (n, one) => `${n} ${one}${n === 1 ? "" : "s"}`;
// The ids of the groups an object is in, from the page in
const pathTo = (items, it) => (items.includes(it) ? [] : items.map((g) => { const p = g.type === "group" ? pathTo(g.items, it) : null; return p && [g.id, ...p]; }).find(Boolean) || null);
const listOf = (items, it) => (items.includes(it) ? items : items.map((g) => (g.type === "group" ? listOf(g.items, it) : null)).find(Boolean) || null);

// Each kind as Match the page's… says it: several, one, and one where there's no other
export const MATCH = { flare: ["flares", "flare"], zoombox: ["zoom boxes", "zoom box"], zoomcircle: ["zoom circles", "zoom circle"], leader: ["leaders", "leader line"], bracket: ["brackets", "bracket", "bracket or brace made with Callout"] };

export const calloutActions = {
  // The look a new callout starts with: the last one's of its kind, or the plain first (callout.plainLook). Zooms that
  // show their area enlarged (copy) keep one of their own
  calloutLook(kind = "flare", copy = false) { return this.prefs.callout_looks?.[copy ? `${kind}_copy` : kind] || (copy ? enlargedLook(kind) : plainLook(kind)); },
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
  // (one to a bracket has no frame because of what it goes to: the next one's frame looks like the last there was)
  keepCalloutLook(g, taken = false) {
    const look = lookOf(g), { kind, to } = g.callout, on = to.on.map((id) => findDeep(store.items(), id)).filter(Boolean);
    if (kind !== "leader" && kind !== "bracket" && to.show === false && on.length && on.every(isThin)) look.to = this.calloutLook(kind).to;
    if (taken && look.bracket && g.callout.from.at) delete look.bracket.gap;   // (one drawn by hand is measured from its own ends)
    this.rememberUi({ callout_looks: { ...(this.prefs.callout_looks || {}), [isZoom(kind) && to.copy ? `${kind}_copy` : kind]: look } });
  },

  // From the tool: from what, to what ({on}, {frame} or {adopt: an empty frame's id}); copy: the frame shows the area enlarged
  addCallout({ from, to, kind = "flare", copy = false }) {
    if (isLeader(kind)) return this.addLeader(from, to);
    if (isBracket(kind)) return this.addBracket(from, to);
    let look = this.calloutLook(kind, copy), gone = null;
    if (to.adopt) {   // (a frame already round something: it becomes the callout's, looking as it did)
      const f = store.item(to.adopt), b = itemBBox(f), scope = store.scopeItems();
      const on = scope.filter((it) => it !== f && !from.on.includes(it.id) && !isCallout(it) && !it.hidden && it.geom !== "region" && within(itemBBox(it), b)).map((it) => it.id);
      to = { on, frame: [...f.frame], rot: f.rot || 0 };
      look = frameLook(look, f);
      gone = f.id;
    }
    const g = newCallout({ from, to, kind }, look);
    if (copy) g.callout.to.copy = true;
    inspector.toCallout = true;   // (its panel comes into view)
    store.update("Callout", (doc) => {
      const list = store.container(doc);
      if (gone) fitMargins(g, list);
      placeCallout(list, g);
      if (gone) list.splice(list.findIndex((it) => it.id === gone), 1);
    }, { select: [g.id] });
    this.keepCalloutLook(store.item(g.id));
    const { ok } = calloutState(g, (id) => store.item(id)), n = to.on?.length || 0;
    announce(`Added a callout${n ? ` ${to.bare ? "to" : "round"} ${n === 1 ? itemLabel(store.item(to.on[0]), store.doc) : plural(n, "object")}` : copy ? " that shows the area enlarged: drag its round handle to show another area, or the callout to place it" : ", with an empty frame"}`
      + (ok ? "" : "; drag its frame off what it starts from to see the lines"));
    return g.id;
  },

  // A leader from what it points at to {on: [an object]} or {at: a place, for a label to type in there}
  addLeader(from, to) {
    const look = this.calloutLook("leader"), end = canvas.calloutEnd(from), label = to.at ? labelAt(to.at, end, look, canvas.defaults?.text) : null;
    const g = newCallout({ kind: "leader", from, to: label ? { label } : to }, look);
    inspector.toCallout = true;
    store.update("Leader line", (doc) => placeCallout(store.container(doc), g), { select: [g.id] });
    this.keepCalloutLook(store.item(g.id));
    const { ok } = calloutState(store.item(g.id), (id) => store.item(id));
    announce(`Added a leader line ${label ? "with a label: type its words" : `to ${itemLabel(store.item(to.on[0]), store.doc)}`}${ok ? "" : "; move its label off what it points at to see the line"}`);
    if (label) setTimeout(() => { if (store.item(label.id)) canvas.startEdit(label.id, true); }, 30);
    return g.id;
  },
  // A bracket or brace along what it spans, and what the last had from its tip and at it. to: what it goes to, or {at: the
  // place clicked}, which says the side it's on and where its label or its line goes; or nothing ({})
  addBracket(from, to) {
    const look = this.calloutLook("bracket"), g = newBracketTo(from, to, look), label = partOf(g, "label");
    inspector.toCallout = true;
    store.update("Bracket", (doc) => placeCallout(store.container(doc), g), { select: [g.id] });
    this.keepCalloutLook(store.item(g.id));
    const name = look.bracket.shape === "brace" ? "brace" : "bracket", { behind } = calloutState(store.item(g.id), (id) => store.item(id));
    announce(`Added a ${name}${to.on?.length ? ` that opens towards ${itemLabel(store.item(to.on[0]), store.doc)}` : ""}${label ? " with a label: type its words" : ""}${behind ? "; what it goes to isn’t out from it, so no line goes there" : ""}`);
    if (label) setTimeout(() => { if (store.item(label.id)) canvas.startEdit(label.id, true); }, 30);
    return g.id;
  },
  // The Callout panel's settings of one: which end it's on, what goes on from its tip, and its label
  bracketWhere(where) { this.editCallout("Where the bracket is", (k, it, doc) => setWhere(it, where, finder(doc))); },
  bracketGo(go) { this.editCallout("From the bracket’s tip", (k, it, doc) => setGo(it, go, finder(doc))); },
  bracketTip(end, share) { this.editCallout("Bracket’s tip", (k, it, doc) => setTip(it, end, share, finder(doc))); },
  bracketSpan(all) {
    this.editCallout("What the bracket spans", (k, it, doc) => {
      if (!all) { asStretch(it, finder(doc)); return; }
      const { sides, target } = bracketPlaces(it, finder(doc)), side = sides.from;
      k.from.at = null;
      k.sides = { ...k.sides, from: side };
      delete k.bracket.side;
      if (!target) k.bracket.side = side;   // (with nothing to face, it's the side it was on)
    });
  },
  bracketFree() {
    this.editCallout("Bracket goes to nothing", (k, it, doc) => { letGo(it, finder(doc)); });
    announce("The bracket stays where it is, and goes to nothing");
  },
  // What it opens towards, words by themselves or in a box, as its label
  bracketTakeLabel() {
    this.editCallout("Make it the label", (k, it, doc) => { towardsIn(it, doc.pages[store.pageIndex].items, finder(doc)); });
    announce("It’s the bracket’s label now, and goes with it");
  },
  bracketLabel(on) {
    const g = this.calloutNow();
    if (on === !!partOf(g, "label")) return;
    if (!on) {   // (kept as an object if it has words)
      const words = !!wordsOf(partOf(g, "label"));
      this.editCallout("No label", (k, it, doc) => {
        const items = doc.pages[store.pageIndex].items, label = letLabelGo(it, items), list = listOf(items, label);
        if (!words) list.splice(list.indexOf(label), 1);
      });
      return announce(words ? "Its label is an object of its own now" : "It has no label");
    }
    const label = newLabel(g, (id) => store.item(id), lookOf(g), canvas.defaults?.text);
    this.editCallout("Add label", (k, it) => { it.items.push(Object.assign(label, { part: "label" })); k.label = {}; });
    setTimeout(() => { if (store.item(label.id)) canvas.startEdit(label.id, true); }, 30);
  },
  // Every callout of its kind on the page made to look as this one does (what they join, and their words, as they are)
  matchCallouts() {
    const g = this.calloutNow(), look = lookOf(g), [name, one, none = one] = MATCH[g.callout.kind], others = calloutsIn(store.items()).filter((x) => x !== g && x.callout.kind === g.callout.kind).map((x) => x.id);
    if (!others.length) return announce(`There’s no other ${none} on this page`);
    store.update(`Match ${name}`, (doc) => { for (const x of calloutsIn(doc.pages[store.pageIndex].items)) if (others.includes(x.id)) wearLook(x, look); });
    announce(`${plural(others.length, `other ${one}`)} on this page ${others.length === 1 ? "looks" : "look"} like this one now`);
  },
  // Its label its own (it moves with the line, and is copied and deleted with it), or an object of the page's
  leaderLabel(own) {
    this.editCallout(own ? "Label is the leader’s" : "Label by itself", (k, it, doc) => { const items = doc.pages[store.pageIndex].items; if (own) labelIn(it, items); else labelOut(it, items); });
  },
  // A label to type in, for a leader that has none, where its line ends
  addLeaderLabel() {
    const g = this.calloutNow(), { b, end } = calloutState(g, (id) => store.item(id)), [x, y, w, h] = g.callout.to.frame, label = labelAt(b.ok ? b.to : [x + w / 2, y + h / 2], end, lookOf(g), canvas.defaults?.text);
    this.editCallout("Add label", (k, it) => {
      it.items.push(Object.assign(label, { part: "label" }));
      for (const key of ["place", "words", "gap", "spot"]) delete k.to[key];
      Object.assign(k.to, { on: [], label: true, frame: [...label.frame], rot: 0 });
    });
    setTimeout(() => { if (store.item(label.id)) canvas.startEdit(label.id, true); }, 30);
  },

  // Make Callout: the callout drawn by hand among the selected objects as one that follows what it joins,
  // or a new one from the smallest of them to the rest; with one object selected, from that to the next click
  async makeCallout() {
    const sel = store.selected().filter((it) => !it.locked && !isCallout(it));
    if (!sel.length) return canvas.startCallout();
    if (insetsAmong(store.items(), new Set(sel.map((it) => it.id))).length) return this.zoomToCallout();
    const taken = await this.takeOver(sel);
    if (taken) return taken;
    if (sel.length === 1) return canvas.startCallout("point", { on: [sel[0].id] });
    // Text and one other thing: a leader from that to the text
    const two = labelAndTarget(sel);
    if (two) {
      const whole = { on: [two.target.id] }, mid = [0, 1].map((i) => (itemBBox(two.target)[i] + itemBBox(two.target)[i + 2]) / 2);
      const { ok } = calloutState(newCallout({ kind: "leader", from: whole, to: { on: [two.label.id] } }), (id) => store.item(id));
      return this.addLeader(ok ? whole : { ...whole, at: placeOnItem(two.target, mid) }, { on: [two.label.id] });   // (over what it points at: from its middle)
    }
    const area = (it) => { const b = itemBBox(it); return (b[2] - b[0]) * (b[3] - b[1]); };
    const small = sel.filter(isThin), from = small.length && small.length < sel.length ? small : [[...sel].sort((a, b) => area(a) - area(b))[0]];
    const rest = sel.filter((it) => !from.includes(it)), frame = rest.find((it) => isFrame(it) && rest.every((o) => o === it || within(itemBBox(o), itemBBox(it))));
    return this.addCallout({ from: { on: from.map((it) => it.id) }, to: frame ? { adopt: frame.id } : rest.every(isThin) ? { on: rest.map((it) => it.id), bare: true } : { on: canvas.withLabels(rest) } });
  },
  // Callouts drawn by hand among objects, each as one live callout in the same place that looks the same;
  // null if there's none
  async takeOver(sel) {
    const ids = new Set(sel.map((it) => it.id)), words = (id) => canvas.els.get(id)?.words, found = adoptCallouts(store.items(), ids, words);
    if (!found.length) return null;
    // (a bracket chosen with something it isn't on or its label: a callout from it to that)
    const spans = new Set(found.flatMap((f) => [...f.uses, ...f.spec.from.on, ...(f.spec.to.on || [])]));
    if (found.every((f) => f.bracket) && sel.some(isBracketShape) && !sel.every((it) => isBracketShape(it) || [...idsWithin([it])].some((id) => spans.has(id)))) return null;
    const scope = [...store.scope], page = store.items(), was = JSON.stringify(page), items = clone(page), got = takeOver(items, adoptCallouts(items, ids, words));
    followCallouts(items, words);
    const filled = await this.carryFills(page, items, got.gone, got.made);
    if (JSON.stringify(store.items()) !== was) return announce("It changed meanwhile: try again");
    inspector.toCallout = true;
    store.update("Make callout", (doc) => { const now = doc.pages[store.pageIndex].items; filled(items); now.splice(0, now.length, ...items); });
    const { made } = got, gone = new Set(found.flatMap((f) => [...f.uses])), here = new Set(store.scopeItems().map((it) => it.id));
    if (made.every((g) => here.has(g.id))) store.select(made.map((g) => g.id));
    else { store.setScope(scope); store.select(store.scopeItems().filter((it) => made.some((g) => idsWithin([it]).has(g.id))).map((it) => it.id)); }
    this.keepCalloutLook(made[0], true);
    const n = made.filter(isBracket).length;
    announce(n === made.length ? `${n === 1 ? "The bracket drawn by hand is a callout" : `${n} brackets drawn by hand are callouts`} now: ${n === 1 ? "it stays" : "they stay"} on what ${n === 1 ? "it spans" : "they span"}`
      : made.length === 1 ? `${plural(gone.size, "object")} drawn by hand ${gone.size === 1 ? "is" : "are"} one callout now, which follows what it joins`
      : `${made.length} callouts, from ${plural(gone.size, "object")} drawn by hand`);
    return made.map((g) => g.id);
  },

  // Area fills that followed objects now gone follow what took their place (groups: callouts, or what one became), if
  // that encloses the same area; else they keep it as an ordinary shape. Gives what does that to a page's objects
  async carryFills(before, after, gone, groups) {
    const now = new Map();
    for (const it of allRegions(after)) {
      if (!(it.region?.items || []).some((id) => gone.has(id))) continue;
      const stay = it.region.items.filter((id) => !gone.has(id)).map((id) => findDeep(after, id)).filter(Boolean), lines = groups.flatMap((g) => leaves(g.type === "group" ? g.items : [g]).map(({ it: x }) => x)).filter((x) => x.stroke);
      try { now.set(it.id, await rpc("region_carry", it.region, before, [...stay, ...lines.filter((x) => !stay.includes(x))])); } catch (err) { console.error(err); }
    }
    return (items) => { for (const it of allRegions(items)) if ((it.region?.items || []).some((id) => gone.has(id))) { if (now.get(it.id)) it.region = now.get(it.id); else detachRegion(it, canvas.els.get(it.id)?.regionPath); } };
  },

  // Convert to Callout: the Zoom insets among what's selected, each as a zoom callout that looks the same and shows
  // the area enlarged in its frame. The next callout drawn doesn't take their look
  zoomToCallout() {
    const ids = new Set(store.selected().map((it) => it.id)), found = insetsAmong(store.items(), ids);
    if (!found.length) return announce("Select a zoom inset, or its box, to convert it to a callout");
    const good = found.filter((z) => !whyNot(z)), scope = [...store.scope], made = [];
    let why = found.map(whyNot).find(Boolean);
    if (good.length) {
      inspector.toCallout = true;
      store.update("Convert to callout", (doc) => {
        const items = doc.pages[store.pageIndex].items;
        for (const z of insetsAmong(items, ids)) {
          const g = whyNot(z) ? null : calloutFromInset(z, items);
          if (g) made.push(g.id); else why ||= "its box and its enlarged copy are one inside the other";
        }
      });
      store.setScope(scope);
      store.select(store.scopeItems().filter((it) => made.some((id) => idsWithin([it]).has(id))).map((it) => it.id));
    }
    announce(!made.length ? `This zoom inset can’t be a callout that looks the same: ${why}`
      : `${made.length === 1 ? "The zoom inset is a callout now" : `${made.length} zoom insets are callouts now`}, and ${made.length === 1 ? "looks" : "look"} the same${made.length < found.length ? `. ${plural(found.length - made.length, "zoom inset")} left as ${found.length - made.length === 1 ? "it was" : "they were"}: ${why}` : ""}`);
    return made;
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
  // Its frame, where it is, follows everything that's in it now: what's beside it in its group, else outside that
  calloutTakeIn() {
    const g = this.calloutNow(), { to, from } = g.callout, round = { type: "shape", frame: to.frame, rot: to.rot || 0 }, b = itemBBox(round);
    const inside = (list) => list.filter((it) => it !== g && !it.hidden && !it.callout_of && it.geom !== "region" && !isCallout(it) && !from.on.includes(it.id) && within(itemBBox(it), b));
    const at = levels(store.items(), pathTo(store.items(), g)).find((l) => inside(l).length) || [], on = inside(at).map((it) => it.id);
    if (!on.length) return announce("There’s nothing wholly inside the frame");
    this.editCallout("Frame what’s inside", (k, it) => { k.to.on = on; fitMargins(it, at); });
    announce(this.calloutNow().callout.to.hand ? `The frame is round ${plural(on.length, "object")}; turned as it is, it stays where it is` : `The frame follows the ${plural(on.length, "object")} in it`);
  },
  // Another kind, its two ends and its looks as they are as far as they go. A zoom starts from an area: one round the
  // point a flare started from, outlined; going to a circle, a box becomes one as large
  calloutKind(kind) {
    const g = this.calloutNow(), c = g.callout, was = c.kind;
    if (kind === was) return;
    let { end } = calloutState(g, (id) => store.item(id)), said = "";
    const area = isArea(c.from) && !isBracket(was), round = kind === "zoomcircle";
    this.editCallout("Kind of callout", (k, it, doc) => {
      const items = doc.pages[store.pageIndex].items, find = finder(doc);
      k.kind = kind;
      if (isBracket(kind)) { said = toBracket(it, was, items, find, this.calloutLook("bracket"), end); return; }
      if (isBracket(was)) {   // (what it spanned is where it starts; its line stays one, or its lines go to a frame)
        said = fromBracket(it, kind, items, find);
        if (isLeader(kind)) return;
        end = sourceEnd(k.from, find).end;
      }
      if (isLeader(kind) || isLeader(was)) {   // (its label framed, or what was framed its label)
        said = isLeader(kind) ? toLeader(it, items, this.calloutLook("leader"), canvas.defaults?.text) : fromLeader(it, items, this.calloutLook(kind));
        if (isLeader(kind)) { if (!["none", "outline"].includes(k.from.mark) || end.k === "point") k.from.mark = "none"; delete k.from.legs; delete k.from.shape; return; }
      }
      delete k.lines.leave;
      delete k.lines.land;
      delete k.from.shape;
      if (!isZoom(kind)) { if (k.from.mark === "outline" && isZoom(was)) k.from.mark = "none"; delete k.to.copy; return; }
      if (["none", "dot", "ring"].includes(k.from.mark || "none")) k.from.mark = "outline";
      if (end.k === "point") this.setArea(k, round ? "circle" : "rect", geo.box([end.c[0] - 12, end.c[1] - 12, 24, 24]));
      else if (area && (end.k === "oval") !== round) this.setArea(k, round ? "circle" : "rect", end);
      else if (!area && round) k.from.shape = "oval";   // (round all of what it starts from)
    });
    if (said) announce(said);
  },
  // The area a callout (its key, k) starts from as one of the tool's: a box, a rounded one, an ellipse or a circle,
  // where `end` is on the page and as large
  setArea(k, how, end) {
    const { round, ...at } = areaOf(how), [w, h] = round ? Array(2).fill(Math.sqrt(end.w * end.h)) : [end.w, end.h], f = [end.c[0] - w / 2, end.c[1] - h / 2, w, h], rot = end.rot || 0;
    const now = at.k === "oval" ? geo.oval(f, round ? 0 : rot) : geo.box(f, ((at.corner || 0) * Math.min(w, h)) / 2, rot), on = k.from.on.length === 1 ? store.item(k.from.on[0]) : null;
    if (on) k.from.at = areaAt(on, now, at); else Object.assign(k.from, { on: [], at: null, seen: now });
    delete k.from.shape;
    if (isZoom(k.kind)) k.kind = kindOf(how);
    if (k.to.like && !k.to.on.length && round) {   // (its empty frame's a circle too, as large as it was)
      const [x, y, fw, fh] = k.to.frame, d = Math.sqrt(fw * fh);
      k.to.frame = [x + (fw - d) / 2, y + (fh - d) / 2, d, d];
    }
  },
  calloutArea(how) {
    const g = this.calloutNow(), { end } = calloutState(g, (id) => store.item(id));
    this.editCallout("Shape of the area", (k) => this.setArea(k, how, end));
  },
  // The area shown enlarged in the frame, or not; all of it has to be on its picture
  calloutCopy(on) {
    const g = this.calloutNow();
    this.editCallout(on ? "Show enlarged copy" : "No enlarged copy", (k) => {
      if (!on) { delete k.to.copy; return; }
      if (!copyable(k.from, (id) => store.item(id))) return;
      const b = k.from.at.b, [w, h] = [b[2] - b[0], b[3] - b[1]], s = Math.min(1, 1 / w, 1 / h), hold = (v, long) => Math.min(Math.max(v, 0), 1 - long);
      const [x, y] = [hold((b[0] + b[2] - w * s) / 2, w * s), hold((b[1] + b[3] - h * s) / 2, h * s)];
      k.from.at = { ...k.from.at, b: [x, y, x + w * s, y + h * s] };
      k.to.copy = true;
    });
    if (on) announce(store.item(g.id)?.callout?.to.copy ? "The frame shows the area enlarged, and follows it" : "It shows an area of one picture");
  },
  // How large that frame is: its width, about its own top left corner (its height follows the area's)
  calloutWide(w) {
    this.editCallout("Size of the enlarged copy", (k) => {
      const [x, y, was, h] = k.to.frame, s = Math.max(w, 2) / was, [dx, dy] = [(was * (s - 1)) / 2, (h * (s - 1)) / 2], d = apply(rotate(k.to.rot || 0), dx, dy);
      k.to.frame = [x + d[0] - dx, y + d[1] - dy, was * s, h * s];
    });
  },
  panelUnits() { return inspector.units(); },
  // Whether a callout lies over what it starts from: "over", "under" or "between" several; null where that can't be
  // said (nothing on the page, or one of them is in a group the other isn't in)
  calloutOver(g) {
    const place = stackOf(store.items(), g);
    return place && (place.at > place.top ? "over" : place.at < place.low ? "under" : "between");
  },
  calloutStack(over) {
    const g = this.calloutNow();
    store.update(over ? "Callout in front" : "Callout behind", (doc) => {
      const items = doc.pages[store.pageIndex].items, it = findDeep(items, g.id), { list, low, top, at } = stackOf(items, it);
      if (over ? at > top : at < low) return;
      list.splice(at, 1);
      list.splice(over ? top : low, 0, it);   // (what was over it has moved down one)
    });
    announce(over ? "The callout is in front of what it starts from" : "The callout is behind what it starts from");
  },
  // Where on its object it starts: a point, a box or a circle round where it starts now, or all of it
  calloutFrom(how) {
    const g = this.calloutNow(), c = g.callout, on = store.item(c.from.on[0]), { end } = calloutState(g, (id) => store.item(id));
    if (!on) return;
    const m = ownMatrix(on), [u, v] = apply(invert(m), ...end.c), pt = [Math.hypot(m[0], m[1]) || 1, Math.hypot(m[2], m[3]) || 1];
    const half = end.k !== "point" && c.from.at ? [end.w / 2, end.h / 2] : [Math.min(12, pt[0] / 4), Math.min(12, pt[1] / 4)];
    const r = Math.min(...half), size = how === "oval" ? [r, r] : half;
    this.editCallout("Callout starts from", (k) => {
      if (how === "area") { this.setArea(k, k.kind === "zoomcircle" ? "circle" : "rect", geo.box([end.c[0] - Math.min(12, pt[0] / 4), end.c[1] - Math.min(12, pt[1] / 4), 2 * Math.min(12, pt[0] / 4), 2 * Math.min(12, pt[1] / 4)])); return; }
      if (how === "all" && k.kind === "zoomcircle") k.from.shape = "oval"; else delete k.from.shape;
      if (how === "all") delete k.to.copy;
      k.from.at = how === "all" ? null : how === "point" ? { k: "point", p: [u, v] } : { k: how, b: [u - size[0] / pt[0], v - size[1] / pt[1], u + size[0] / pt[0], v + size[1] / pt[1]] };
      if (!marksFor({ k: how === "point" ? "point" : "box" }, k.kind).includes(k.from.mark)) k.from.mark = "none";
      if (isLeader(k.kind) && (how === "box" || how === "oval")) k.from.mark = "outline";   // (one line to an area: that has to show)
      delete k.lines.leave;
    });
  },
  // What's left out of one of its outlines, by the page's sides
  calloutOutline(c, end) { return (end === "to" ? c.to.hide : markCut(c.from, (id) => store.item(id), c.from.seen).hide) || []; },
  // One stretch of an outline (calloutcut.choices) left out, or put back
  calloutCutAt(end, choice, label = null) {
    const g = this.calloutNow(), o = outlinesOf(g, (id) => store.item(id))[end];
    if (!o) return;
    const { sides, hide, e, lines } = o, own = (list) => (end === "from" ? toOwn(list, sides) : list), off = !choice.off;
    this.editCallout(label || (off ? "Leave out a line" : "Put a line back"), (k) => {
      const x = k[end];
      if (choice.cut) x.hide = own(toggled(hide, choice, e, lines, end));
      else {
        if (off) x.open = true; else delete x.open;
        if (!off) x.hide = own(hide.filter((c) => !o.choices.some((z) => !z.cut && z.off && inFace(c, z))));
      }
      if (!x.hide?.length) delete x.hide;
    });
    announce(`${end === "to" ? "Frame" : "Mark"}: ${cutName(e, choice.cut).toLowerCase()} ${off ? "left out" : "drawn again"}`);
  },
  // A whole side of one, however many stretches it's in
  calloutCutSide(end, i, off) {
    const o = outlinesOf(this.calloutNow(), (id) => store.item(id))[end], k = 2 * i + 1;
    if (!o) return;
    const { sides, hide, e, lines } = o;
    const list = toggled(off ? hide.filter((c) => c[0] !== k) : hide, { cut: [k, 0, 1], off: !off }, e, lines, end);
    this.editCallout(off ? "Leave out a side" : "Put a side back", (c) => {
      c[end].hide = end === "from" ? toOwn(list, sides) : list;
      if (!c[end].hide.length) delete c[end].hide;
    });
  },
  calloutAllLines(end = null) {
    this.editCallout("Show all lines", (k) => { for (const x of end ? [k[end]] : [k.from, k.to]) { delete x.hide; delete x.open; } });
    announce("All of its lines are drawn");
  },
  calloutHasOutline() { const o = outlinesOf(this.calloutNow(), (id) => store.item(id)); return !!(o.from || o.to); },
  // Clicking them on the page (calloutcuttool.js)
  calloutCut() {
    const g = this.calloutNow();
    if (!g) return announce("Select a callout first");
    if (canvas.cutting) return canvas.endCut();
    const o = outlinesOf(g, (id) => store.item(id));
    if (!o.from && !o.to) return announce("This callout draws no outline to leave part of out: turn its frame on, or outline what it starts from");
    canvas.startCut(g.id);
  },

  // Its two ends the other way about: from what it framed to a frame round what it started from
  swapCallout() {
    const g = this.calloutNow(), c = g?.callout, { end } = calloutState(g, (id) => store.item(id));
    const here = (ids) => ids.filter((id) => store.item(id));
    // (from a zoom's area, the frame goes where that was: empty, and as it was shaped)
    const to = here(c.to.on), marked = isZoom(c.kind) && isArea(c.from), from = marked ? [] : here(c.from.on);
    this.editCallout("Swap the callout’s ends", (k) => {
      const box = geo.frameOf(end), was = { ...k.to };
      k.from = { ...k.from, on: to, at: null, seen: (was.shape === "oval" ? geo.oval(was.frame, was.rot || 0) : geo.box(was.frame, was.r || 0, was.rot || 0)), mark: marksFor({ k: "box" }).includes(k.from.mark) ? k.from.mark : "none" };
      const wide = end.k === "point" ? [box[0] - 30, box[1] - 20, 60, 40] : box;
      k.to = { ...k.to, on: from, frame: wide, rot: end.rot || 0, margin: Array(4).fill(was.margin.every((v) => v === was.margin[0]) ? was.margin[0] : 4) };
      delete k.to.hand;
      delete k.to.copy;
      delete k.from.shape;
      // (what's left out of each outline goes with it)
      const left = [this.calloutOutline(c, "from"), was.hide || []], open = [!!c.from.open, !!was.open];
      k.to.hide = left[0]; k.from.hide = left[1];
      k.to.open = open[0]; k.from.open = open[1];
      for (const x of [k.from, k.to]) { if (!x.hide.length) delete x.hide; if (!x.open) delete x.open; }
      if (k.kind === "zoomcircle" && to.length) k.from.shape = "oval";
      if (marked) { delete k.to.like; if (end.k === "oval") k.to.shape = "oval"; else { delete k.to.shape; k.to.r = end.r || 0; } }
      if (isZoom(k.kind) && !to.length) k.kind = was.shape === "oval" ? "zoomcircle" : "zoombox";
      const on = from.map((id) => store.item(id));
      if (on.length && on.every(isThin)) Object.assign(k.to, { show: false, r: 0, margin: [0, 0, 0, 0] });   // (lines right up to it)
      else if (was.show === false) { delete k.to.show; Object.assign(k.to, { r: PLAIN.to.r, margin: Array(4).fill(PLAIN.to.margin) }); }
      delete k.lines.leave;
      delete k.lines.land;
      delete k.side;
    });
    announce("The callout goes the other way");
  },
  // Make permanent on a callout: its lines and frame as ordinary objects, the callout apart
  async settleCallout(g) {
    const join = joinOf(g), out = join && join.items.length > 1 && join.fuse ? await rpc("fuse_permanent", { ...clone(join), part: undefined }, []) : null;
    const page = store.items(), gone = out ? idsWithin([join]) : new Set();
    if (out) {
      const walk = (x) => { delete x.part; x.id = uid("it"); if (x.type === "group") x.items.forEach(walk); };
      walk(out);
    }
    const filled = await this.carryFills(page, page, gone, out ? [out] : []);
    if (findDeep(store.items(), g.id) !== g) return announce("It changed meanwhile: try again");
    let made = [];
    store.update("Make permanent", (doc) => {
      const items = doc.pages[store.pageIndex].items, list = listOf(items, findDeep(items, g.id)), it = findDeep(items, g.id);
      filled(items);
      if (out) {
        it.items = it.items.map((k) => (k.part === "join" ? out : k));
        for (const l of allLines(items)) for (const k of ["start_link", "end_link"]) if (l[k] && gone.has(l[k].item)) l[k] = { ...l[k], item: out.id };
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

// Where a callout is in its list, and what it starts from: {list, at, low, top}
function stackOf(items, g) {
  const list = listOf(items, g), holds = (it, id) => it.id === id || (it.type === "group" && it.items.some((k) => holds(k, id)));
  const on = list ? g.callout.from.on.filter((id) => findDeep(items, id)).map((id) => list.findIndex((it) => it !== g && holds(it, id))) : [];
  return !on.length || on.includes(-1) ? null : { list, at: list.indexOf(g), low: Math.min(...on), top: Math.max(...on) };
}
// Whether a part left out is wholly in the stretch between the lines
const inFace = ([k, a, b], z) => { const t = (v) => (((k + v - z.a.t) % 8) + 8) % 8; return typeof a === "number" && typeof b === "number" && t(a) <= z.b.t - z.a.t + 1e-6 && t(b) <= z.b.t - z.a.t + 1e-6; };
const finder = (doc) => { const items = doc.pages[store.pageIndex].items; return (id) => findDeep(items, id); };
// A new bracket for the tool: from what it spans, to what it goes to, or towards a place clicked (at), with a label there
// if the last had one
export function newBracketTo(from, to, look) {
  const find = (id) => store.item(id), { at, adopt, ...rest } = to, go = look.bracket.go || "none";
  if (adopt) { const f = store.item(adopt); return newBracket(from, go === "flare" ? { frame: [...f.frame], rot: f.rot || 0 } : { on: [adopt] }, look); }
  if (rest.on?.length || (!at && !look.label)) return newBracket(from, rest, look);
  const end = sourceEnd(from, find).end, side = at ? sideAt(end, at) : null, wordsThere = look.label ? (g) => newLabel(g, find, look, canvas.defaults?.text, "", at && go === "line" ? at : null) : null;
  return newBracket(from, { ...(at && !(wordsThere && go !== "flare") ? { at } : {}), ...(side !== null ? { side } : {}), label: wordsThere, hold: !!at && go === "line" }, look);
}
const within = (a, b, pad = 1) => a[0] >= b[0] - pad && a[1] >= b[1] - pad && a[2] <= b[2] + pad && a[3] <= b[3] + pad;
// A look with an existing frame's own line, corners and fill
function frameLook(look, f) {
  const l = clone(look), edge = { stroke: clone(f.stroke), ...(f.outline ? { outline: clone(f.outline) } : {}) };
  l.to = { ...l.to, r: radiusOf(f), ...(f.geom === "ellipse" ? { shape: "oval" } : {}) };
  if (f.geom !== "ellipse") delete l.to.shape;
  delete l.to.like;
  delete l.to.open;
  delete l.to.fill;
  l.parts = { ...l.parts, frame: edge };
  if (f.fill && (f.fill.opacity ?? 1) > 0) { l.to.fill = true; l.parts.fill = { fill: clone(f.fill) }; }
  return l;
}
