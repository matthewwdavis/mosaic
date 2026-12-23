// What the commands and the Title tabs panel do to title tabs (tabs.js; methods of the app).
import { rpc } from "./api.js";
import { canvas, findDeep } from "./canvas.js";
import { endOf, isBracket, isCallout, isLeader, listed, targetEnd } from "./callout.js";
import { adoptTabs, bareSize, tabsAmong } from "./tabadopt.js";
import { SIDES, addTab, canTab, dissolveTabs, dress, endFor, firstLook, frameLine, holderOf, isTabbed, nearSide, plainTab, placeOn, putTab, releaseTab, rowKey, setOut, sideOf, tabLook, tabsOf, untab, wearTab, wrap } from "./tabs.js";
import { frameEnd, tabName, where, wordsIn } from "./tabtool.js";
import { applyToTab, styleOf } from "./styles.js";
import { inspector } from "./inspector.js";
import { insertText, removeRange } from "./textformat.js";
import { shareOf } from "./tabgeom.js";
import { store } from "./store.js";
import { announce, clone, itemBBox, itemLabel, tabBase, uid } from "./util.js";

const BORDER = { color: "#000000", width: 0.75, dash: "solid", join: "round" }, MARGIN = 4, CORNER = 2;   // a frame made for its tabs
const plural = (n, one) => `${n} ${one}${n === 1 ? "" : "s"}`;
const pageItems = (doc) => doc.pages[store.pageIndex].items;
const listOf = (items, it) => (items.includes(it) ? items : items.map((g) => (g.type === "group" ? listOf(g.items, it) : null)).find(Boolean) || null);
const lineOf = (g) => (isTabbed(g) ? frameLine(g) : g.tabs?.seen?.line || {});
// A callout whose frame can have tabs
const calloutFrame = (g) => isCallout(g) && !isLeader(g) && !(isBracket(g) && g.callout.bracket.go !== "flare") && g.callout.to.show !== false;
const paras = (it) => (it.text?.paragraphs || []).map((p) => (p.runs || []).map((r) => r.t).join("")).join("\n");

export const tabActions = {
  // What the panel is for: {g: a frame with tabs or a callout with a frame, tabs, it: the tab in hand, or the one last
  // shown, picked: whether it's in hand}, {it: a frame that could have tabs}, or null
  tabsNow() {
    const picked = canvas.pickedTab(), sel = store.selected();
    if (picked) return { g: picked.g, tabs: tabsOf(picked.g), it: picked.it, picked: true };
    const g = sel.length === 1 ? sel[0] : null;
    if (!g) return null;
    if (isTabbed(g) || calloutFrame(g)) { const tabs = tabsOf(g); return { g, tabs, it: tabs.find((x) => x.id === this.tabShown) || tabs[0] || null, picked: false }; }
    return canTab(g) ? { it: g, tabs: [] } : null;
  },
  // The look a new tab starts with: the last one's on that frame, else the last there was, else the plain first
  tabLookFor(g, line, run) {
    const last = g && tabsOf(g).at(-1);
    return clone(last ? tabLook(last) : this.prefs.tab_look || firstLook(line, run));
  },
  // A tab changed: the next one looks like it. Called after every change; moving one, or taking it in hand, changes nothing
  noteTab(what, detail) {
    if (detail?.live) return;
    const now = this.tabsNow(), it = now?.g ? now.it : null, look = it && JSON.stringify(tabLook(it));
    if (it && what !== "selection" && this.tabWas?.id === it.id && look !== this.tabWas.look) this.rememberUi({ tab_look: JSON.parse(look) });
    this.tabWas = it ? { id: it.id, look } : null;
  },

  // Title tab: one more on the frame selected; the ones drawn by hand among the objects selected, as live ones; or with
  // anything else, on a frame made round it. Then its words are typed
  async titleTab(side = null) {
    const now = this.tabsNow(), sel = store.selected().filter((it) => !it.locked);
    if (now) return now.g?.locked || now.it?.locked ? announce("It’s locked") : this.addTitleTab(now.g || now.it, side);
    if (!sel.length) return announce("Select what the title tab goes on: a rectangle, a rounded rectangle, an ellipse, a picture, a callout with a frame, or the objects to frame with one");
    if (await this.makeTitleTab(true)) return null;
    if (sel.length > 1 && sel.every((it) => isTabbed(it) || (it.type === "shape" && canTab(it)))) return this.tabEach(sel, side);
    return this.frameWithTab(sel, side);
  },
  // Several frames: one on each, to be typed in by double-clicking
  tabEach(sel, side) {
    const made = [];
    store.update("Title tabs", (doc) => { for (const it of sel) made.push(this.putOn(pageItems(doc), it.id, side)); }, {});
    store.select(made.map((m) => m.g));
    announce(`Added a title tab to each of the ${sel.length} frames. Double-click one to type its words`);
    return made.map((m) => m.id);
  },
  addTitleTab(target, side = null) {
    const bordered = target.type === "picture" && !target.border;
    let made = null;
    store.update("Title tab", (doc) => { made = this.putOn(pageItems(doc), target.id, side); });
    this.typeTab(made.g, made.id);
    announce(`Added a title tab${bordered ? ", and a border for it to join" : ""}: type its words`);
    return made.id;
  },
  // One more on an object: a frame, one with tabs already, or a callout. A picture with no border gets one
  putOn(items, id, side, more) {
    const it = findDeep(items, id);
    if (isTabbed(it) || isCallout(it)) return this.putTab(items, it, side, more);
    const lent = it.type === "picture" && !it.border;
    if (lent) it.border = { ...BORDER, join: "miter" };
    const g = wrap(listOf(items, it), it);
    if (lent) g.tabs.lent = true;
    for (const [x] of listed(items)) if (x.attach?.to === id) x.attach.to = g.id;   // (what's attached to the frame is on the frame and its tabs now)
    return this.putTab(items, g, side, more);
  },
  // One more on a group in the document, on the side of the last one unless another's asked for, clear of a panel's letter
  // (one: a tab, or what to make one with, in place of a new one: {tab: how it's placed, text, id})
  putTab(items, g, side, one = null) {
    const last = tabsOf(g).at(-1), e = isTabbed(g) ? endOf(tabBase(g)) : targetEnd(g.callout.to), look = one?.look || this.tabLookFor(g, lineOf(g), this.tabRun());
    const letters = [...listed(items)].map(([it]) => it).filter((it) => it.textbox && !it.tab && !it.hidden && /^\(?[A-Za-z0-9]{1,2}[).]?$/.test(paras(it).trim())).map(itemBBox);
    const it = addTab(g, e, look, { side: side ?? (last ? sideOf(last.tab) : 0), taken: letters });
    if (one?.id) it.id = one.id;
    if (one?.text) { it.text.paragraphs = clone(one.text.paragraphs); it.frame = [...it.frame.slice(0, 2), it.tab.pad[0] + it.tab.pad[2] + one.size[0], it.tab.pad[1] + it.tab.pad[3] + one.size[1]]; }
    if (one?.at !== undefined && !g.tabs?.rows?.[rowKey(it.tab)]?.how) it.tab.at = one.at;
    if (one?.by) it.tab.at = placeOn(e, it, sideOf(it.tab), one.by).at;
    if (g.callout) (g.tabs ||= {}).seen ||= { line: {} };
    dress(g, it);
    return { g: g.id, id: it.id };
  },
  tabRun() { const t = canvas.defaults?.text; return t ? { ...(t.font ? { font: t.font } : {}), ...(t.size ? { size: Math.min(t.size, 7) } : {}) } : {}; },
  // A new tab in hand, its word ready to be typed over
  typeTab(gid, id) {
    this.tabShown = id;
    inspector.toTabs = true;
    canvas.tabPick = id;
    store.select([gid]);
    setTimeout(() => { if (store.item(id)) canvas.startEdit(id); }, 30);
  },
  // A frame round the objects selected, which follows them, with a tab on it
  frameWithTab(sel, side = null) {
    let made = null;
    const ids = sel.map((it) => it.id);
    store.update("Frame with a title tab", (doc) => {
      const items = pageItems(doc), list = store.container(doc), last = [...listed(items)].map(([it]) => it).findLast((it) => it.tabs?.on && tabBase(it));
      const base = { id: uid("it"), type: "shape", geom: "rect", name: "Frame", frame: [0, 0, 1, 1], rot: 0, fill: null, stroke: last ? clone(frameLine(last).stroke ?? null) : { ...BORDER }, ...(last && frameLine(last).outline ? { outline: clone(frameLine(last).outline) } : {}) };
      list.splice(Math.max(...ids.map((id) => list.findIndex((it) => it.id === id))) + 1, 0, base);
      const g = wrap(list, base);
      Object.assign(g.tabs, { on: ids, margin: last?.tabs.margin ? [...last.tabs.margin] : Array(4).fill(MARGIN), r: last?.tabs.r ?? CORNER });
      const b = sel.map(itemBBox), box = [Math.min(...b.map((v) => v[0])), Math.min(...b.map((v) => v[1])), Math.max(...b.map((v) => v[2])), Math.max(...b.map((v) => v[3]))], m = g.tabs.margin;
      base.frame = [box[0] - m[0], box[1] - m[1], box[2] - box[0] + m[0] + m[2], box[3] - box[1] + m[1] + m[3]];
      made = this.putTab(items, g, side);
    });
    this.typeTab(made.g, made.id);
    announce(`A frame round ${ids.length === 1 ? itemLabel(sel[0], store.doc) : plural(ids.length, "object")}, which follows ${ids.length === 1 ? "it" : "them"}, with a title tab: type its words`);
    return made.id;
  },

  // The tabs drawn by hand among the objects selected (a small box and its words on a frame's edge), each as a live one
  // where it was, if it looks the same. quiet: say nothing when there are none. Gives how many it made
  async makeTitleTab(quiet = false) {
    const sel = store.selected(), ids = new Set(sel.map((it) => it.id)), none = "Select a frame with the small box on its edge, and its words";
    if (!sel.length) return announce(none) || 0;
    const page = store.items(), was = JSON.stringify(page), found = tabsAmong(page, ids);
    if (!found.length) {
      const text = this.textOnFrame(sel, quiet);
      if (text) return text;
      if (!quiet) announce(`No tab drawn by hand here. ${none}`);
      return 0;
    }
    const sizes = new Map(), words = [...new Set(found.flatMap((f) => f.tabs.map((t) => t.words)))], sent = words.map(bareSize);
    for (const [i, r] of (await rpc("resolve", {}, sent, [], [])).entries()) sizes.set(words[i].id, (r.autofit_frame || sent[i].frame).slice(2));
    if (JSON.stringify(store.items()) !== was) return announce("It changed meanwhile: try again") || 0;
    const items = clone(page), got = adoptTabs(items, tabsAmong(items, ids), (id) => sizes.get(id));
    if (!got.made.length) { if (!quiet || got.why) announce(got.why); return quiet && !got.why ? 0 : -1; }
    store.update("Make title tab", (doc) => { const now = pageItems(doc); now.splice(0, now.length, ...items); });
    const here = store.scopeItems(), ids2 = got.made.map((m) => here.find((it) => it.id === m.g || holds(it, m.g))?.id).filter(Boolean), n = got.made.reduce((k, m) => k + m.tabs.length, 0);
    canvas.tabPick = got.made.length === 1 ? got.made[0].tabs[0] : null;
    this.tabShown = got.made[0].tabs[0];
    store.select(ids2);
    this.rememberUi({ tab_look: tabLook(findDeep(store.items(), got.made[0].tabs[0])) });
    announce(`${n === 1 ? "The tab drawn by hand is a title tab" : `${n} tabs drawn by hand are title tabs`} now, ${n === 1 ? "which stays on its frame" : "which stay on their frames"}${got.why ? `. ${got.why}` : ""}`);
    return n;
  },

  // A frame and text boxes with nothing round them, selected together: each a title tab on the side it's nearest, where
  // along that it is. Gives how many. near: only where the texts are on the frame's edge
  textOnFrame(sel, near = false) {
    const frames = sel.filter((it) => isTabbed(it) || calloutFrame(it) || (canTab(it) && !paras(it).trim())), texts = sel.filter((it) => it.textbox && !it.fill && !it.stroke && !it.outline && paras(it).trim());
    if (frames.length !== 1 || !texts.length || texts.length + 1 !== sel.length || sel.some((it) => it.locked)) return 0;
    const made = [], [f] = frames, edge = frameEnd(f) || endOf(f), off = (t) => { const b = itemBBox(t); return nearSide(edge, [(b[0] + b[2]) / 2, (b[1] + b[3]) / 2]).away > Math.min(b[2] - b[0], b[3] - b[1]) / 2 + 2; };
    if (near && texts.some(off)) return 0;
    store.update("Make title tab", (doc) => {
      const items = pageItems(doc);
      let id = f.id;
      for (const t of texts) {
        const x = findDeep(items, t.id), b = itemBBox(x), mid = [(b[0] + b[2]) / 2, (b[1] + b[3]) / 2], [l, u, r, d] = x.text.insets || [0, 0, 0, 0], now = findDeep(items, id), e = frameEnd(now) || endOf(now), list = listOf(items, x);
        list.splice(list.indexOf(x), 1);
        const got = this.putOn(items, id, nearSide(e, mid).side, { id: x.id, text: x.text, size: [x.frame[2] - l - r, x.frame[3] - u - d], by: mid });
        id = got.g;
        made.push(got);
      }
    });
    canvas.tabPick = made.at(-1).id;
    this.tabShown = canvas.tabPick;
    inspector.toTabs = true;
    store.select([made[0].g]);
    announce(texts.length === 1 ? "The text box is a title tab on the frame now" : `The ${texts.length} text boxes are title tabs on the frame now`);
    return made.length;
  },

  // Changes ----------------------------------------------------------------------------------------
  // The panel's to the tab it shows (row: to all of its row): fn(tab settings, the object, its group)
  editTab(label, fn, { row = false } = {}) {
    const now = this.tabsNow();
    if (!now?.g || !now.it) return;
    store.update(label, (doc) => {
      const g = findDeep(pageItems(doc), now.g.id), it = g.items.find((x) => x.id === now.it.id), key = rowKey(it.tab);
      for (const x of row ? tabsOf(g).filter((y) => rowKey(y.tab) === key) : [it]) { fn(x.tab, x, g); dress(g, x); }
    });
  },
  // Its row: how its tabs are spaced (how: "" each where it's put, "even" or "pack"), the gap and whether all are as wide
  editRow(label, change) {
    this.editTab(label, (t, it, g) => {
      const key = rowKey(t), rows = ((g.tabs ||= {}).rows ||= {}), row = { ...rows[key], ...change };
      if ("how" in change && !change.how) {   // (each stays where it is)
        const set = setOut(frameEnd(g), tabsOf(g), g.tabs.rows);
        for (const x of tabsOf(g)) if (rowKey(x.tab) === key) { const s = set.get(x); x.tab.at = Math.round(shareOf(s.c, s.w, s.end, s.long) * 1e6) / 1e6; }
      }
      for (const k of Object.keys(row)) if (!row[k] && row[k] !== 0) delete row[k];
      if (row.how || row.same) rows[key] = row; else delete rows[key];
      if (!Object.keys(rows).length) delete g.tabs.rows;
    });
  },
  tabSide(side) {
    this.editTab("Title tab’s side", (t, it, g) => {
      if (side) t.side = side; else delete t.side;
      if (t.reads !== "level") delete t.reads;
      it.tab.n = tabsOf(g).length;
    });
    const { g, it } = this.tabsNow();
    announce(`Title tab ${tabName(it)}: ${where(g, it)}`);
  },
  // Typed in the panel: what's changed takes the look of what's beside it, and the rest keeps its own (italics, say)
  tabWords(text) {
    const { it } = this.tabsNow(), was = paras(it), say = text.replace(/\s+$/, "");
    if (!say.trim()) return this.removeTab(it.id);
    if (say === was) return null;
    return this.editTab("Edit text", (t, x) => {
      const ps = x.text.paragraphs;
      let a = 0, b = 0;
      while (a < Math.min(was.length, say.length) && was[a] === say[a]) a++;
      while (b < Math.min(was.length, say.length) - a && was.at(-1 - b) === say.at(-1 - b)) b++;
      const place = (i) => { const lines = was.slice(0, i).split("\n"); return [lines.length - 1, lines.at(-1).length]; };
      const [from, to] = [place(a), place(was.length - b)], look = clone(ps[from[0]].runs.reduce((hit, r) => { hit.n += r.t.length; if (hit.run === null && (hit.n >= from[1] && r.t.length)) hit.run = r; return hit; }, { n: 0, run: null }).run || ps[from[0]].runs[0] || {}), para = ps[0];
      if (b + a < was.length) removeRange(ps, { start: from, end: to });
      const add = say.slice(a, say.length - b);
      if (add) insertText(ps, from, add.split("\n").map((line) => ({ ...clone(para), runs: [{ ...look, t: line }] })));
    });
  },
  // Text size and colour of all of its words
  tabRuns(label, fn) { this.editTab(label, (t, it) => { for (const p of it.text.paragraphs) for (const r of p.runs) fn(r); }); },

  removeTab(id = canvas.pickedTab()?.it.id) {
    const g = [...listed(store.items())].map(([it]) => it).find((x) => x.type === "group" && x.items.some((k) => k.tab && k.id === id)), it = g && findDeep(g.items, id);
    if (!it) return;
    const name = tabName(it), only = tabsOf(g).length === 1, frame = tabBase(g)?.id, inside = store.scope.includes(g.id);
    if (inside && only && !g.callout) store.setScope(store.scope.slice(0, store.scope.indexOf(g.id)));
    store.update("Delete title tab", (doc) => {
      const items = pageItems(doc), now = findDeep(items, g.id);
      now.items = now.items.filter((x) => x.id !== id);
      if (only && !now.callout) this.takeOff(items, now);
    });
    canvas.tabPick = null;
    store.select(only && frame ? [frame] : [g.id]);
    announce(`Deleted the title tab ${name}`);
  },
  // Every tab off a frame: it's as it was before (one made for its tabs goes with them)
  takeOff(items, g) {
    const lent = g.tabs.lent, base = tabBase(g), made = !!g.tabs.on;
    untab(items, listOf(items, g), g, made);
    if (lent && base.border) delete base.border;
  },
  tabsOff() {
    const { g } = this.tabsNow(), n = tabsOf(g).length, frame = tabBase(g)?.id, made = !!g.tabs?.on;
    if (store.scope.includes(g.id) && !g.callout) store.setScope(store.scope.slice(0, store.scope.indexOf(g.id)));
    store.update("No title tabs", (doc) => {
      const items = pageItems(doc), now = findDeep(items, g.id);
      if (now.callout) { now.items = now.items.filter((x) => !x.tab); delete now.tabs; } else this.takeOff(items, now);
    });
    canvas.tabPick = null;
    store.select(g.callout ? [g.id] : made ? [] : [frame]);
    announce(`${n === 1 ? "The title tab is" : "The title tabs are"} off${made ? ", with the frame made for them" : ""}`);
  },
  // The tab as an ordinary box or text box where it is, over its frame
  releaseTab() {
    const now = this.tabsNow();
    if (!now?.g || !now.it) return announce("Select a title tab first");
    const { g, it } = now, name = tabName(it), here = !store.scope.includes(g.id);
    if (!here) store.setScope(store.scope.slice(0, store.scope.indexOf(g.id)));
    store.update("Release title tab", (doc) => {
      const items = pageItems(doc), x = findDeep(items, g.id);
      releaseTab(x, x.items.find((k) => k.id === it.id), listOf(items, x));
      if (!x.callout && !tabsOf(x).length) this.takeOff(items, x);
    });
    canvas.tabPick = null;
    store.select([it.id]);
    return announce(`${name} is an ordinary object now, and stays where it is when the frame moves`);
  },
  // Every other tab on the page made to look like this one: each keeps its words, its side and place, and a colour of its own
  matchTabs() {
    const now = this.tabsNow();
    if (!now?.g || !now.it) return announce("Select a title tab first");
    const look = tabLook(now.it), others = [...listed(store.items())].flatMap(([it]) => (it.tab && it.id !== now.it.id ? [it.id] : []));
    if (!others.length) return announce("There’s no other title tab on this page");
    store.update("Match title tabs", (doc) => {
      for (const [g] of [...listed(pageItems(doc))]) if (g.type === "group") for (const it of tabsOf(g)) if (others.includes(it.id)) wearTab(g, it, look, { colour: false });
    });
    return announce(`${plural(others.length, "other title tab")} on this page ${others.length === 1 ? "looks" : "look"} like this one now`);
  },
  // Paste Style on the tab in hand
  pasteOnTab(id) {
    store.update("Paste style", (doc) => { const g = holderOf(pageItems(doc), id); applyToTab(g, g.items.find((x) => x.id === id), this.styleClipboard); });
    announce(`Pasted the style onto the title tab ${tabName(store.item(id))}`);
  },
  copyTabLook() {
    const { it } = this.tabsNow();
    this.styleClipboard = styleOf(it);
    announce(`Copied the look of the title tab ${tabName(it)}. Paste Style puts it on others`);
  },
  tabEnd(g, it) { return endFor(frameEnd(g), sideOf(it.tab)); },
  tabGroups(doc, ids) { return ids.map((id) => findDeep(pageItems(doc), id)).filter(Boolean); },
  ungroupTabs(doc, items, g) { return dissolveTabs(pageItems(doc), items, g).out.map((it) => it.id); },
  // Copied, a tab is one with its frame's line; pasted with a frame selected it goes on that, else it's an ordinary box
  copyTab(cut) {
    const { g, it } = canvas.pickedTab();
    this.clipboard = { items: [clone(it)], line: clone(lineOf(g)), assets: {}, page: store.page().id };
    this.toClipboard(store.pageIndex, [it.id]);
    if (cut) this.removeTab(it.id);
    announce(`${cut ? "Cut" : "Copied"} the title tab ${tabName(it)}`);
  },
  pasteTab(from, line) {
    const now = this.tabsNow(), target = now && (now.g || now.it), id = uid("it");
    if (target && !target.locked) {
      let made = null;
      store.update("Paste title tab", (doc) => {
        const items = pageItems(doc);
        made = this.putOn(items, target.id, sideOf(from.tab), { id, look: tabLook(from), text: from.text, size: [from.frame[2] - from.text.insets[0] - from.text.insets[2], from.frame[3] - from.text.insets[1] - from.text.insets[3]] });
      });
      this.tabShown = id;
      canvas.pickTab(store.item(made.g), id);
      return announce(`Pasted the title tab ${tabName(from)} onto ${itemLabel(store.item(made.g), store.doc)}`);
    }
    const it = { ...clone(from), id };
    if (it.tab.join !== false && line?.stroke) { it.stroke = clone(line.stroke); if (line.outline) it.outline = clone(line.outline); }
    plainTab(it);
    it.frame = [it.frame[0] + 10, it.frame[1] + 10, ...it.frame.slice(2)];
    store.update("Paste", (doc) => store.container(doc).push(it), { select: [id] });
    return announce("Pasted as an ordinary box: with a frame selected, it goes on that as a title tab");
  },
  // Keys and commands on the tab in hand
  // Tab and Shift+Tab: from a frame through its title tabs, then on to the next object
  cycleTabs(back) {
    const now = canvas.pickedTab(), g = now?.g || (store.selection.length === 1 && store.selected()[0]), list = g ? tabsOf(g) : [];
    if (!list.length || now?.inside || g.locked) return false;
    const i = now ? list.indexOf(now.it) + (back ? -1 : 1) : back ? -1 : 0;
    if (i >= list.length || (!now && back)) { canvas.tabPick = null; return false; }
    if (i < 0) return canvas.dropTab() && (announce(`Selected ${itemLabel(g, store.doc)}`), true);
    canvas.pickTab(g, list[i].id);
    announce(`Title tab ${tabName(list[i])}: ${where(g, list[i])}`);
    return true;
  },
  tabMenu({ g, it, inside }, clip, at) {
    const c = (name, opts) => this.menuEntry(name, opts), t = it.tab, side = sideOf(t), names = side % 2 ? ["Top", "Middle", "Bottom"] : ["Left", "Middle", "Right"], how = g.tabs?.rows?.[rowKey(t)]?.how;
    return [{ label: "Edit words", keys: "Enter", run: () => canvas.startEdit(it.id) }, "-",
      c("cut"), c("copy"), ...this.pasteEntries(clip, at), c("duplicate"), c("delete"), "-", c("copyStyle"), c("pasteStyle", { disabled: !this.styleClipboard }), c("matchTabs"), "-",
      { label: "Side", items: SIDES.map((label, i) => ({ label, checked: side === i, run: () => this.tabSide(i) })) },
      { label: "Along the side", disabled: how === "even", items: names.map((label, i) => ({ label, checked: !how && Math.abs((t.at ?? 0.5) - i / 2) < 1e-4, run: () => (how ? this.editRow("Where title tabs are", { at: i / 2 }) : this.editTab("Where the title tab is", (k) => { k.at = i / 2; })) })) },
      { label: "One outline with the frame", checked: t.join !== false, run: () => this.editTab(t.join === false ? "Title tab joined to the frame" : "Title tab over the frame", (k) => { if (k.join === false) delete k.join; else k.join = false; }) },
      "-", c("titleTab", { label: "Add another title tab" }), c("releaseTab"), !inside && { label: "Select the frame", keys: "Escape", run: () => { canvas.dropTab(); announce(`Selected ${itemLabel(g, store.doc)}`); } }];
  },
  duplicateTab() {
    const { g, it } = canvas.pickedTab();
    let id = null;
    store.update("Duplicate title tab", (doc) => {
      const now = findDeep(pageItems(doc), g.id), x = now.items.find((k) => k.id === it.id), c = { ...clone(x), id: uid("it") };
      id = c.id;
      now.items.push(c);
      const all = tabsOf(now).filter((k) => k !== c);
      all.splice(all.indexOf(x) + 1, 0, c);
      all.forEach((k, n) => { k.tab.n = n; });
    });
    canvas.pickTab(store.item(g.id), id);
    announce(`Duplicated the title tab ${wordsIn(it) ? `“${wordsIn(it)}”` : ""}`);
  },
};
const holds = (it, id) => it.id === id || (it.type === "group" && it.items.some((k) => holds(k, id)));
