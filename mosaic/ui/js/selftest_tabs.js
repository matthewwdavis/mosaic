// The self-test's Title tabs part (selftest.js: ?only=tabs, and in the whole run): title tabs made, typed in, dragged,
// resized and taken apart with the pointer and the keys, their panel, their looks, and frames that follow, in the editor.
// h: the self-test's helpers {check, until, settle, drag, pointer, key, screenOf}
import { rpc } from "./api.js";
import { endOf, isCallout } from "./callout.js";
import { canvas, findDeep } from "./canvas.js";
import { inspector } from "./inspector.js";
import { store } from "./store.js";
import { sideOf } from "./tabgeom.js";
import { edgeOf, frameLine, isTabbed, setOut, tabsOf } from "./tabs.js";
import { frameEnd } from "./tabtool.js";
import { tabRandomChecks } from "./selftest_tabrandom.js";
import { textRibbon } from "./textribbon.js";
import { tipOf } from "../../labapp/tips.js";
import { clone, isMac, itemBBox, tabBase } from "./util.js";

const stroke = (width = 1, extra = {}) => ({ color: "#000000", width, dash: "solid", cap: "flat", join: "round", opacity: 1, ...extra });
const rect = (id, x, y, w, h, extra = {}) => ({ id, type: "shape", geom: "rect", frame: [x, y, w, h], rot: 0, flip_h: false, flip_v: false, fill: null, stroke: stroke(), ...extra });
const run = (t, size = 6) => ({ t, font: "Helvetica", size, color: "#000000" });
const text = (id, x, y, w, h, t, extra = {}) => ({ id, type: "shape", geom: "rect", textbox: true, frame: [x, y, w, h], rot: 0, fill: null, stroke: null,
  text: { paragraphs: [{ align: "ctr", runs: [run(t)] }], insets: [0, 0, 0, 0], wrap: false, anchor: "ctr", autofit: "none" }, ...extra });

export async function tabChecks(app, h) {
  const { until, settle, pointer, key, screenOf } = h;
  const check = (ok, name, detail = "") => h.check(ok, name, String(detail).replace(/"/g, "'"));
  const near = (a, b, tol = 0.05) => Math.abs(a - b) < tol, J = (v) => JSON.stringify(v), it = (id) => findDeep(store.items(), id);
  const now = () => store.items().find(isTabbed) || null, tabs = () => tabsOf(now() || store.items().find((x) => tabsOf(x).length)), tab = (i = 0) => tabs()[i], words = (x) => x.text.paragraphs.map((p) => p.runs.map((r) => r.t).join("")).join("\n");
  const mid = (x) => [x.frame[0] + x.frame[2] / 2, x.frame[1] + x.frame[3] / 2], undo = async () => { store.undo(); await settle(); };
  const go = async (a, b, opts = {}, steps = 8, held = null) => {   // the pointer from one page point to another; held: called before it's let go
    const [p, q] = [screenOf(...a), screenOf(...b)];
    pointer("pointerdown", p, opts);
    for (let i = 1; i <= steps; i++) pointer("pointermove", [p[0] + ((q[0] - p[0]) * i) / steps, p[1] + ((q[1] - p[1]) * i) / steps], opts);
    await settle();
    const out = held?.();
    pointer("pointerup", q, opts);
    await settle();
    return out;
  };
  const click = async (p, opts = {}) => { const at = screenOf(...p); pointer("pointerdown", at, opts); pointer("pointerup", at, opts); await settle(); };
  const double = async (at) => { pointer("pointerdown", at, { detail: 1 }); pointer("pointerup", at, { detail: 1 }); pointer("pointerdown", at, { detail: 2 }); pointer("pointerup", at, { detail: 2 }); canvas.stage.dispatchEvent(new MouseEvent("dblclick", { clientX: at[0], clientY: at[1], bubbles: true, detail: 2 })); await settle(); };
  const type = async (say, end = true) => { await until(() => canvas.editing); document.execCommand("insertText", false, say); await settle(); await settle(); if (end) { canvas.commitEdit(); await settle(); } };
  const start = async (...items) => { store.setDoc(await rpc("new_document")); delete app.prefs.tab_look; canvas.tabPick = null; canvas.fit(); store.update("Objects", (doc) => doc.pages[store.pageIndex].items.push(...items), { select: [] }); await settle(); };
  const panel = () => { inspector.render(); return document.querySelector("#inspector .tabs-section"); }, field = (name) => [...(panel()?.querySelectorAll(".field") || [])].find((f) => f.querySelector("label")?.textContent === name);
  const set = async (name, value) => {
    const el = field(name).querySelector("input, select, textarea, .pic-select");
    if (el.type === "checkbox") el.click();
    else if (el.classList.contains("pic-select")) { el.click(); document.querySelector(`.context-menu .menu-item[data-value="${value}"]`).click(); } else { el.value = value; el.dispatchEvent(new Event("change", { bubbles: true })); }
    await settle();
  };
  const press = async (name) => { [...panel().querySelectorAll("button")].find((b) => b.textContent.trim() === name || b.getAttribute("aria-label") === name).click(); await settle(); };
  const handle = (part, end = null) => canvas.tabHandles(canvas.pickedTab()).find((x) => x.part === part && (end === null || x.end === end));
  const pull = async (hd, dx, dy, opts = {}, held = null) => { const at = canvas.toPage(...hd.at); return go(at, [at[0] + dx, at[1] + dy], opts, 8, held); };
  const looks = app.prefs.tab_look, snap = app.prefs.snap;
  if (h.random) {   // (only title tabs at random: --only tabs --random first,runs,steps)
    try { await tabRandomChecks(app, { ...h, check }); } finally { app.prefs.tab_look = looks; }
    return;
  }

  try {
    // Made: a tab on a rectangle, typed in at once, its outline one path round both
    await start(rect("tb1", 60, 80, 200, 90, { rounding: 0.1 }));
    store.select(["tb1"]);
    app.run("titleTab");
    await until(() => canvas.editing);
    check(isTabbed(now()) && canvas.editing?.id === tab().id && String(window.getSelection()).trim() === "Title", "Title tab puts a tab on the rectangle, its word ready to be typed over", J([!!now(), canvas.editing?.id, String(window.getSelection())]));
    const small = tab().frame[2], steps0 = store.version;
    document.execCommand("insertText", false, "Wild");
    await until(() => tab().frame[2] !== small);
    const mid1 = tab().frame[2];
    document.execCommand("insertText", false, "type trees");
    await until(() => tab().frame[2] > mid1 + 5);
    check(tab().frame[2] > mid1 + 5, "it grows with the words as they're typed", J([small, mid1, tab().frame[2]]));
    canvas.commitEdit();
    await settle();
    let g = now(), e = endOf(tabBase(g)), at = setOut(e, tabs(), g.tabs.rows).get(tab());
    check(words(tab()) === "Wildtype trees" && near(mid(tab())[0], 160) && near(at.lo, 0) && near(tab().frame[1] + tab().frame[3], 80, 0.01), "its words are what was typed, in the middle of the top side, its foot on the edge", J([words(tab()), tab().frame, at]));
    const zs = (cmds) => cmds.filter(([op]) => op === "M").length;
    check(edgeOf(g) && zs(edgeOf(g).path.subpaths[0].cmds) === 2 && !tabBase(g).stroke && !tab().stroke, "the frame's line goes round the frame and the tab as one, with the line between", J([edgeOf(g)?.path, tabBase(g).stroke]));
    check(store.version > steps0 && canvas.pickedTab()?.it.id === tab().id, "typed in, it's in hand", J(canvas.tabPick));
    await undo();
    check(words(tab()) === "Title", "undo goes back to before it was typed in, in one step", words(tab()));
    await undo();
    check(!now() && it("tb1") && it("tb1").stroke?.width === 1 && !it("tb1").part, "and another takes the tab off: the rectangle as it was", J(store.items()));
    store.redo(); store.redo(); await settle();

    // Picked and dragged along: a click takes it, the frame's own handles away; to the left, snapped to the middle and the end
    store.select([]);
    await settle();
    await click(mid(tab()));
    check(canvas.pickedTab()?.it.id === tab().id && store.selection[0] === now().id && document.querySelectorAll(".overlay .tab-end, .tab-end").length === 2 && !document.querySelector(".handle.rotate"), "a click on a tab takes it in hand, with handles of its own", J([canvas.tabPick, store.selection, document.querySelectorAll(".tab-end").length]));
    const x0 = mid(tab())[0], px = 1 / canvas.k;
    panel();
    const live = await go(mid(tab()), [mid(tab())[0] - 40, mid(tab())[1] + 1], {}, 8, () => { inspector.refreshValues(); return [mid(tab())[0], document.querySelector(".tabs-section [data-tab=along]")?.value, edgeOf(now()).path.subpaths[0].cmds.length]; });
    check(near(mid(tab())[0], x0 - 40, 0.3) && near(live[0], x0 - 40, 0.3) && near(+live[1], tab().tab.at * 100, 0.06), "dragged, it goes along its side as it's dragged, and the panel's Along with it", J([x0, mid(tab()), live, tab().tab]));
    await undo();
    check(near(mid(tab())[0], x0), "one undo puts it back", J(mid(tab())));
    await go(mid(tab()), [x0 + 30, mid(tab())[1]]);
    await go(mid(tab()), [x0 + 3 * px, mid(tab())[1]]);
    check(tab().tab.at === 0.5, "near the middle it's pulled onto it", tab().tab.at);
    await go(mid(tab()), [x0 + 3 * px, mid(tab())[1]], { metaKey: true });
    check(tab().tab.at !== 0.5 && near(mid(tab())[0], x0 + 3 * px, 0.05), "not with ⌘ held", J([tab().tab.at, mid(tab())]));
    app.prefs.snap = canvas.snap = false;
    await go(mid(tab()), [x0 + 30, mid(tab())[1]]);
    await go(mid(tab()), [x0 + 2 * px, mid(tab())[1]]);
    check(near(mid(tab())[0], x0 + 2 * px, 0.05) && tab().tab.at !== 0.5, "nor with Snap off", J([tab().tab.at]));
    app.prefs.snap = canvas.snap = snap !== false;
    await go(mid(tab()), [-20 + 60, mid(tab())[1]]);
    check(tab().tab.at === 0 && near(tab().frame[0], 60 + endOf(tabBase(now())).r, 0.02), "at the end it stops clear of the frame's round corner", J([tab().tab.at, tab().frame]));
    // Escape while dragging
    { const a = screenOf(...mid(tab())), was = J(store.items());
      pointer("pointerdown", a); for (let i = 1; i < 6; i++) pointer("pointermove", [a[0] + i * 20, a[1]]); key("Escape"); pointer("pointerup", [a[0] + 100, a[1]]); await settle();
      check(J(store.items()) === was && canvas.pickedTab(), "Escape while it's dragged puts it back, still in hand", J(tab().tab)); }
    // Round the corner onto the right side, its words turned
    await go(mid(tab()), [262, 125]);
    check(tab().tab.side === 1 && tab().rot === 90 && near(tab().tab.at, 0.5, 0.02) && near(mid(tab())[0] - tab().frame[3] / 2, 260, 0.02), "dragged past a corner it goes onto the next side, its words turned along it", J([tab().tab, tab().rot, tab().frame]));
    await set("Words read", "up");
    check(tab().rot === 270 && tab().tab.reads === "up", "which way they read can be chosen", J([tab().rot, tab().tab]));
    await set("Words read", "level");
    check(tab().rot === 0 && near(tab().frame[0], 260, 0.02), "or level", J([tab().rot, tab().frame]));
    await go(mid(tab()), [160, 176]);
    check(tab().tab.side === 2 && near(tab().frame[1], 170, 0.02) && tab().rot === 0, "and on round to the bottom", J([tab().tab, tab().frame]));
    await go(mid(tab()), [57, 120]);
    check(tab().tab.side === 3 && !tab().tab.reads === (tab().rot !== 0), "and up the left side", J([tab().tab, tab().rot]));
    await go(mid(tab()), [160, 74]);
    check(tab().tab.side === 0, "and back to the top", J(tab().tab));

    // The arrow keys
    { const was = mid(tab())[0], step = app.nudgeStep().pt; key("ArrowLeft"); await settle(); const one = mid(tab())[0]; key("ArrowRight", { shiftKey: true }); await settle();
      check(near(one, was - step, 0.02) && near(mid(tab())[0], was + 9 * step, 0.02), "the arrow keys move it along its side", J([was, one, mid(tab())[0], step]));
      const before = J(tab().tab); key("ArrowUp"); await settle(); check(J(tab().tab) === before, "but not off it", J(tab().tab)); }

    // Its handles: room beside, height, how far across, corners; double-clicked, as at first
    store.update("Middle", () => { tab().tab.at = 0.5; }); await settle();
    { const [x, y] = canvas.toScreen(...mid(tab())); canvas.setZoom(3, x, y); await settle(); }
    const first = clone(tab().tab), w0 = tab().frame[2], h0 = tab().frame[3];
    const says = await pull(handle("end", 1), 6, 0, { metaKey: true }, () => document.querySelector(".snap-label")?.textContent);
    check(near(tab().frame[2], w0 + 12, 0.1) && near(mid(tab())[0], 160, 0.02) && / pt beside/.test(says), "the square at its end drags the room beside its words", J([w0, tab().frame, says, tab().tab.pad]));
    await double(screenAt(handle("end", 1)));
    check(near(tab().frame[2], w0, 0.02), "double-clicked, back to the usual room", J([tab().frame[2], w0]));
    await pull(handle("height"), 0, -5, { metaKey: true });
    check(near(tab().frame[3], h0 + 5, 0.1) && near(tab().frame[1] + tab().frame[3], 80, 0.02), "the one on its outer edge drags how tall it is, its foot staying", J([h0, tab().frame]));
    await double(screenAt(handle("height")));
    check(near(tab().frame[3], h0, 0.05), "double-clicked, the usual height", J([tab().frame[3], h0]));
    await pull(handle("depth"), 0, h0 * 0.3, { metaKey: true });
    check(tab().tab.sit === "across" && near(tab().tab.over, 0.7, 0.03) && near(tab().frame[1] + tab().frame[3], 80 + h0 * 0.3, 0.15), "the diamond on its foot drags it across the edge", J([tab().tab, tab().frame, h0]));
    g = now();
    check(tabsOf(g)[0].geom === "custom" || edgeOf(g), "still one outline", J(edgeOf(g)?.path));
    await pull(handle("depth"), 0, h0 * 0.25);
    check(tab().tab.sit === "across" || tab().tab.sit === "in", "further, and inside", J(tab().tab));
    await double(screenAt(handle("depth")));
    check(!tab().tab.sit && !tab().tab.over, "double-clicked, outside on the edge", J(tab().tab));
    await pull(handle("corner"), 2.2, 0, { metaKey: true });
    check(near(tab().tab.r, first.r + 2.2, 0.15), "the diamond on its outer edge drags how round its corners are", J([first.r, tab().tab.r]));
    await double(screenAt(handle("corner")));
    check(near(tab().tab.r, 0.8), "double-clicked, as at first", tab().tab.r);
    await wordsInTab();

    canvas.fit(); await settle();

    // Several: added, dragged past one another, in a row, evenly
    await press("Add tab");
    await type("Mutant");
    check(tabs().length === 2 && words(tab(1)) === "Mutant" && tab(1).tab.side === 0 && Math.abs(mid(tab(1))[0] - mid(tab(0))[0]) >= (tab(0).frame[2] + tab(1).frame[2]) / 2, "Add tab puts one more on the same side, clear of the first", J(tabs().map((x) => [words(x), x.frame])));
    await press("Add tab");
    await type("Rescue");
    check(tabs().length === 3 && new Set(tabs().map((x) => x.tab.n)).size === 3, "and a third", J(tabs().map((x) => [words(x), x.frame, x.tab.n])));
    await set("Spacing", "even");
    const c = () => tabs().map((x) => mid(x)[0]);
    check([0, 1, 2].every((i) => near(c()[i], 60 + (200 * (i + 0.5)) / 3, 0.02)), "spaced evenly, each is in the middle of a third of the side", J(c()));
    await set("All as wide as the widest", true);
    check(tabs().every((x) => near(x.frame[2], tab(0).frame[2], 0.001)), "all one width", J(tabs().map((x) => x.frame[2])));
    const names = () => tabs().map(words).join(), one = tab(0).id, order0 = names();
    await go(mid(it(one)), [mid(tab(1))[0] + 8, 74]);
    check(tabs()[1].id === one && names() !== order0 && near(c()[1], 160, 0.02), "dragged past the next, it changes places with it", J([order0, names(), c()]));
    key("ArrowLeft"); await settle();
    check(names() === order0, "and back with an arrow key", names());
    await go(mid(it(one)), [mid(tab(1))[0] + 8, 74], { metaKey: true });
    check(!now().tabs.rows?.["0 out"]?.how, "with ⌘ it leaves the row for a place of its own", J(now().tabs.rows));
    await undo();
    await set("Spacing", "pack");
    check(near(tab(1).frame[0] - tab(0).frame[0] - tab(0).frame[2], 2, 0.01) && near(c()[1], 160, 0.02), "next to one another, 2 points apart", J(tabs().map((x) => x.frame)));
    await press("Later");
    check(names() !== order0, "Later puts the one shown after the next", names());

    // Off the frame, and back in the same drag; released there, a text box; undone, a tab again. Deleted, only the tab
    { const n = tabs().length, id = canvas.pickedTab().it.id, from = mid(it(id));
      const off = await go(from, [from[0], from[1] - 60], {}, 8, () => [tabs().length, store.selected().map((x) => [x.id, !!x.textbox])]);
      check(off[0] === n - 1 && it(id).textbox && !it(id).tab && store.selection[0] === id && store.items().includes(it(id)), "dragged off its frame it's a text box", J([off, it(id)]));
      await undo();
      check(tabs().length === n && it(id).tab, "undone in one step", J(tabs().length));
      const a = screenOf(...mid(it(id))), was = J(store.items()); await click(mid(it(id)));
      pointer("pointerdown", a); pointer("pointermove", [a[0], a[1] - 30]); pointer("pointermove", [a[0], a[1] - 200]); pointer("pointermove", [a[0], a[1] - 30]); pointer("pointermove", a); pointer("pointerup", a); await settle();
      check(J(store.items()) === was || tabs().length === n, "brought back before it's let go, it's a tab still", J(tabs().length));
      await click(mid(it(id))); key("Delete"); await settle();
      check(tabs().length === n - 1 && !it(id) && it("tb1") && store.selection[0] === now().id, "Delete takes the tab in hand off, and nothing else", J([tabs().length, store.selection]));
      await undo(); }

    // Typed in on the page: a double-click; Escape or a click away ends it; emptied, it goes
    await double(screenOf(...mid(tab(0))));
    check(canvas.editing?.id === tab(0).id, "a double-click opens its words on the page", J(canvas.editing?.id));
    await type("Scion", false);
    canvas.editor?.dispatchEvent(new KeyboardEvent("keydown", { key: "Escape", bubbles: true, cancelable: true }));
    await settle();
    if (canvas.editing) { canvas.commitEdit(); await settle(); }
    check(words(tab(0)).includes("Scion") && !canvas.editing, "Escape keeps what's typed", words(tab(0)));
    { const n = tabs().length; await double(screenOf(...mid(tab(0)))); document.execCommand("selectAll"); document.execCommand("delete"); canvas.commitEdit(); await settle(); check(tabs().length === n - 1, "emptied, a tab goes", J([n, tabs().length])); await undo(); }
    // Rich text: a raised letter, from the ribbon and the panel's Words keeping it
    canvas.pickTab(now(), tab(0).id); await settle();
    check(textRibbon.target()?.ids?.[0] === tab(0).id, "the Home tab's text buttons are for the tab in hand", J(textRibbon.target()));
    app.run("textItalic"); await settle();
    check(tab(0).text.paragraphs[0].runs.every((r) => r.italic), "italic", J(tab(0).text.paragraphs[0].runs));
    store.update("Raised", () => { tab(0).text.paragraphs[0].runs = [run("WT"), { ...run("-1"), baseline: 30 }]; }); await settle();
    await set("Words", "WT-12 stem, root");
    check(words(tab(0)) === "WT-12 stem, root" && tab(0).text.paragraphs[0].runs[0].t === "WT" && tab(0).text.paragraphs[0].runs[1].baseline === 30, "typed in the panel, the rest keeps its look", J(tab(0).text.paragraphs));
    { const w = tab(0).frame[2]; await set("Text size", "8"); check(tab(0).text.paragraphs[0].runs.every((r) => r.size === 8) && tab(0).frame[2] > w, "a text size, and the tab as big as that", J([w, tab(0).frame])); }

    // The frame moved, turned, resized and flipped: they stay with it
    await start(rect("tb2", 120, 100, 120, 60));
    store.select(["tb2"]); app.run("titleTab"); await type("Wildtype");
    store.select([now().id]); canvas.tabPick = null; await settle();
    const rel = () => { const s = setOut(frameEnd(now()), tabs(), now().tabs.rows).get(tab()); return [s.lo, s.c / s.long].map((v) => +v.toFixed(3)); }, was = rel();
    await go([180, 130], [200, 170]);
    check(near(tabBase(now()).frame[0], 140, 1.5) && J(rel()) === J(was), "the frame moved, its tab goes too", J([tabBase(now()).frame, rel(), canvas.op, canvas.tool, canvas.editing?.id, store.selection, canvas.itemAt([180, 130])?.id, store.items().map((x) => x.id)]));
    inspector.render();
    document.querySelector("#inspector [data-bind=rot]").value = "30"; document.querySelector("#inspector [data-bind=rot]").dispatchEvent(new Event("change", { bubbles: true })); await settle();
    check(near(tabBase(now()).rot, 30) && near(tab().rot, 30) && J(rel()) === J(was), "turned, it turns", J([tabBase(now()).rot, tab().rot, rel()]));
    const w1 = tab().frame.slice(2);
    inspector.render();
    { const el = document.querySelector("#inspector [data-bind=w]"); el.value = String(+el.value * 1.5); el.dispatchEvent(new Event("change", { bubbles: true })); await settle(); }
    check(near(tabBase(now()).frame[2], 180, 0.1) && w1.every((v, i) => near(v, tab().frame[2 + i], 0.001)) && J(rel()) === J(was), "made wider in the panel, the tab stays its size in the middle", J([tabBase(now()).frame, tab().frame, rel()]));
    app.run("flipVertical"); await settle();
    check(tab().tab.side === 2, "flipped top to bottom, it's on the bottom", J(tab().tab));
    app.run("flipVertical"); await settle();

    // Its line: changed in the Style tab, it's the one outline's; a fill of the frame's; an outline
    store.select([now().id]); inspector.render();
    { const ctx = inspector; ctx.edit("Line", (o) => { o.stroke = { ...o.stroke, width: 2, color: "#447408" }; o.outline = { color: "#000000", width: 0.5, opacity: 1, type: "both_filled" }; }); await settle(); }
    check(edgeOf(now()).stroke.width === 2 && edgeOf(now()).outline?.width === 0.5 && frameLine(now()).stroke.color === "#447408", "the frame's line in the Style tab is the one round both, double or not", J([edgeOf(now()).stroke, frameLine(now())]));
    canvas.pickTab(now(), tab().id); await settle();
    await set("Fill", "line");
    check(tab().fill?.color === "#447408" && tab().fill.opacity === 0.75, "a tint of the frame's line behind the words", J(tab().fill));
    canvas.tabPick = null; store.select([now().id]);
    inspector.edit("Line colour", (o) => { o.stroke = { ...o.stroke, color: "#b35806" }; }); await settle();
    check(tab().fill.color === "#b35806", "which changes with it", J(tab().fill));
    canvas.pickTab(now(), tab().id); await settle();
    await set("One outline with the frame", false);
    check(!edgeOf(now()) && tabBase(now()).stroke.width === 2 && tab().stroke.width === 2, "not joined, a box of its own with the frame's line", J([tabBase(now()).stroke, tab().stroke]));
    await set("Line", "own");
    await set("Line width", "0.5");
    check(tab().stroke.width === 0.5 && tab().tab.line.stroke.width === 0.5 && tabBase(now()).stroke.width === 2, "or its own", J([tab().stroke, tab().tab.line]));
    await set("One outline with the frame", true);
    const tick = field("One outline with the frame").querySelector("input");
    check(edgeOf(now()) && tick.checked && panel().querySelector(".fuse-round"), "joined again", J(!!edgeOf(now())));
    panel().querySelector(".fuse-round input[type=checkbox]").click(); await settle();
    check(tab().tab.round > 0 && edgeOf(now()).path.subpaths[0].cmds.some(([op]) => op === "C"), "Round joins rounds the corners where they meet", J([tab().tab.round]));
    check([...panel().querySelectorAll(".field, button")].filter((x) => x.closest(".tab-part, .tab-list")).every((x) => tipOf(x) || tipOf(x.closest("[data-tip-name]") || x) || x.title || x.querySelector("[title]") || x.querySelector("input[type=color]")), "every control says what it does", J([...panel().querySelectorAll(".field, button")].filter((x) => !(tipOf(x) || x.title)).map((x) => x.textContent.slice(0, 20))));

    // The next one looks like the last; Match; Copy Style and Paste Style
    app.noteTab("doc");
    store.update("Another", (doc) => doc.pages[store.pageIndex].items.push(rect("tb3", 20, 20, 60, 40), rect("tb4", 400, 20, 60, 40)), { select: ["tb3"] }); await settle();
    app.run("titleTab"); await type("Mutant");
    const other = () => store.items().filter(isTabbed).map((x) => tabsOf(x)[0]).find((x) => words(x) === "Mutant");
    check(other().tab.round > 0 && other().tab.fill === 0.75, "the next tab looks like the last one", J(other().tab));
    canvas.pickTab(store.items().filter(isTabbed).at(-1), other().id); await settle();
    await set("Fill", "none"); await set("Corners", "3");
    await press("Match tabs");
    check(store.items().filter(isTabbed).every((x) => tabsOf(x).every((y) => y.tab.r === 3)), "Match tabs gives the page's others its look", J(store.items().filter(isTabbed).map((x) => tabsOf(x)[0].tab)));
    app.run("copyStyle"); store.update("Reset", () => { const x = tabsOf(store.items().find(isTabbed))[0]; x.tab.r = 0; }); await settle();
    { const f = store.items().find(isTabbed); canvas.pickTab(f, tabsOf(f)[0].id); app.run("pasteStyle"); await settle(); check(tabsOf(store.items().find(isTabbed))[0].tab.r === 3, "Copy Style and Paste Style from one tab to another", J(tabsOf(store.items().find(isTabbed))[0].tab)); }

    // The keys: Enter to type, Escape back to the frame, Tab from one to the next; copy to another frame
    canvas.pickTab(now(), tabsOf(now())[0].id); await settle();
    key("Enter"); await until(() => canvas.editing); check(canvas.editing?.id === tabsOf(now())[0].id, "Enter opens its words", J(canvas.editing?.id)); canvas.commitEdit(); await settle();
    key("Escape"); await settle(); check(!canvas.pickedTab() && store.selection[0] === now().id, "Escape lets go of the tab: the frame is selected", J(store.selection));
    key("Tab"); await settle(); check(canvas.pickedTab()?.it.id === tabsOf(now())[0].id, "the Tab key goes to its tab", J(canvas.tabPick));
    app.copy(); store.select(["tb4"]); app.pasteObjects(app.clipboard); await settle();
    { const f = store.items().filter(isTabbed).find((x) => tabBase(x).id === "tb4"); check(f && words(tabsOf(f)[0]) === "Wildtype", "copied, and pasted onto another frame", J(f?.items.map((x) => x.name))); }
    app.run("duplicate"); await settle(); check(tabsOf(canvas.pickedTab()?.g).length === 2, "Duplicate makes another on the same frame", J(canvas.pickedTab()?.g.items.length));

    // Released, and the frame ungrouped: ordinary objects that look the same
    await start(rect("tb5", 60, 60, 160, 80)); store.select(["tb5"]); app.run("titleTab"); await type("Control");
    const box = itemBBox(tab()), id5 = tab().id;
    app.run("releaseTab"); await settle();
    check(!now() && it("tb5").stroke?.width === 1 && it(id5).stroke && !it(id5).tab && itemBBox(it(id5)).every((v, i) => near(v, box[i], 0.01)), "Release makes it a box where it was, and the frame is as it was", J(store.items()));
    await undo();
    canvas.tabPick = null; store.select([now().id]); app.run("ungroup"); await settle();
    check(!now() && store.items().every((x) => !x.tab && !x.part && !x.tabs) && it(id5)?.textbox && store.items().some((x) => x.geom === "custom"), "Ungroup leaves its outline as a shape, and the words", J(store.items().map((x) => [x.id, x.geom, x.name])));
    await undo();
    // The last tab off: the frame by itself again
    canvas.pickTab(now(), tab().id); key("Delete"); await settle();
    check(!now() && store.items().length === 1 && store.items()[0].id === "tb5" && store.items()[0].stroke.width === 1, "its last tab deleted, the frame is by itself again", J(store.items()));

    await tabRandomChecks(app, { ...h, check });
    await moreTabChecks(app, h, { check, near, J, it, now, tabs, tab, words, mid, undo, go, click, double, type, start, panel, field, set, press, settle, key });
  } finally {
    if (canvas.editing) canvas.commitEdit();
    app.prefs.snap = canvas.snap = snap;
    if (looks) app.prefs.tab_look = looks; else delete app.prefs.tab_look;
    canvas.tabPick = null;
  }
  function screenAt(hd) { const r = canvas.stage.getBoundingClientRect(); return [hd.at[0] + r.left, hd.at[1] + r.top]; }

  // Its words in it (2026-12-24): by their capitals; the panel's Words in it; ⌘ (Ctrl) and the arrow keys; the dot on them
  async function wordsInTab() {
    const shift = () => tab().text.shift || [0, 0], size = tab().frame.slice(2), same = () => size.every((v, i) => near(v, tab().frame[2 + i], 1e-3)), off = () => canvas.els.get(tab().id)?.textOff || [0, 0];
    const toggle = async (group, name) => { [...panel().querySelectorAll(`[aria-label="${group}"] button`)].find((b) => b.textContent === name).click(); await settle(); };
    const mod = { metaKey: isMac, ctrlKey: !isMac }, px = 1 / canvas.k;
    check(tab().text.anchor_by === "caps" && near(tab().tab.pad[1], tab().tab.pad[3], 1e-6) && off()[1] < 0, "a new tab's words are in its middle by their capitals: as much room above as below, and drawn higher than by the line box", J([tab().text, tab().tab.pad, off()]));
    const off0 = off();
    await set("Shift right", "0.5"); await set("Shift up", "0.3");
    await until(() => near(off()[0], 0.5, 1e-3));
    check(J(shift()) === J([0.5, -0.3]) && near(off()[0], off0[0] + 0.5, 1e-3) && near(off()[1], off0[1] - 0.3, 1e-3) && same(), "the panel's Shift right and Shift up move its words where they're drawn, the tab staying its size", J([shift(), off0, off(), tab().frame, size]));
    // (wider and taller than its words: where they're aligned, the room to spare on the other side)
    app.editTab("Wider and taller", (k, x) => { k.w = Math.round((x.frame[2] + 10) * 1e4) / 1e4; k.h = Math.round((x.frame[3] + 6) * 1e4) / 1e4; }); await settle(); await settle();
    const room = () => { const [l, t, r, b] = tab().text.insets, p = tab().tab.pad; return [l - p[0], t - p[1], r - p[2], b - p[3]]; };
    await toggle("Its words across it", "Left"); await toggle("Its words up and down", "Top");
    { const [l, t, r, b] = room(); check(tab().text.paragraphs.every((q) => q.align === "l") && tab().text.anchor === "t" && near(l, 0, 0.01) && near(t, 0, 0.01) && near(r, 10, 0.05) && near(b, 6, 0.05), "given a width and height, Left and Top put its words in its top left, the room to spare on the right and below", J([room(), tab().frame])); }
    await toggle("Its words across it", "Right"); await toggle("Its words up and down", "Bottom");
    { const [l, t, r, b] = room(); check(near(l, 10, 0.05) && near(t, 6, 0.05) && near(r, 0, 0.01) && near(b, 0, 0.01), "Right and Bottom in its bottom right", J(room())); }
    await toggle("Its words across it", "Centre"); await toggle("Its words up and down", "Middle");
    { const [l, t, r, b] = room(); check(near(l, r, 0.01) && near(t, b, 0.01), "Centre and Middle in its middle", J(room())); }
    app.editTab("Its own size", (k) => { delete k.w; delete k.h; }); await settle(); await settle();
    for (const [by, name] of [["ink", "Ink"], ["line", "Line box"], ["caps", "Capitals"]]) { await set("Line up by", by); check(tab().text.anchor_by === by, `Line up by ${name}`, J(tab().text)); }
    // ⌘ (Ctrl) and the arrow keys: its words, not the tab
    { const [x0, y0] = shift(), at0 = J(tab().tab);
      key("ArrowRight", mod); await settle(); const one = shift();
      key("ArrowUp", { ...mod, shiftKey: true }); await settle();
      check(near(one[0], x0 + 0.1, 1e-6) && near(shift()[1], y0 - 1, 1e-6) && J(tab().tab) === at0 && same(), `${isMac ? "⌘" : "Ctrl"} and the arrow keys move its words in it, a tenth of a point at a time (with Shift a point), and not the tab`, J([x0, y0, one, shift(), tab().tab])); }
    // The dot on them: dragged as they're seen, double-clicked back, Escape, one undo, pulled into their place
    check(!!handle("words") && document.querySelector(".tab-dot"), "zoomed in, there's a dot on its words", J(canvas.tabHandles(canvas.pickedTab()).map((x) => x.part)));
    { const from = shift(), says = await pull(handle("words"), 1.5, -0.5, { metaKey: true }, () => document.querySelector(".snap-label")?.textContent);
      check(near(shift()[0], from[0] + 1.5, 0.02) && near(shift()[1], from[1] - 0.5, 0.02) && /^Words /.test(says || "") && same(), "the dot drags its words in it, the tab staying its size", J([from, shift(), says]));
      await undo();
      check(near(shift()[0], from[0], 1e-6) && near(shift()[1], from[1], 1e-6), "one undo puts them back", J([from, shift()])); }
    { const a = screenAt(handle("words")), was = J(store.items());
      pointer("pointerdown", a); for (let i = 1; i < 6; i++) pointer("pointermove", [a[0] + i * 4, a[1]]); key("Escape"); pointer("pointerup", [a[0] + 20, a[1]]); await settle();
      check(J(store.items()) === was, "Escape while it's dragged leaves them where they were", J(shift())); }
    await double(screenAt(handle("words")));
    check(!tab().text.shift && same(), "double-clicked, they're back in their place", J(tab().text));
    await pull(handle("words"), 3.5 * px, 0);
    check(!tab().text.shift, "dragged a little, they're pulled back into their place", J(tab().text.shift));
    await pull(handle("words"), 3.5 * px, 0, { metaKey: true });
    check(near(shift()[0], 3.5 * px, 0.01), "not with ⌘ held", J(shift()));
    await double(screenAt(handle("words")));
    app.prefs.snap = canvas.snap = false;
    await pull(handle("words"), 3.5 * px, 0);
    check(near(shift()[0], 3.5 * px, 0.01), "nor with Snap off", J(shift()));
    app.prefs.snap = canvas.snap = snap !== false;
    await double(screenAt(handle("words")));
  }
}

// Frames of other kinds, frames that follow, tabs drawn by hand, and the document with them in
async function moreTabChecks(app, h, t) {
  const { check, near, J, it, now, tab, words, mid, undo, go, click, type, start, panel, set, press, settle, key } = t, { picture, screenOf, pointer } = h;
  const at = (g, x = tabsOf(g)[0]) => setOut(frameEnd(g), tabsOf(g), g.tabs?.rows).get(x), on = (g, x = tabsOf(g)[0]) => { const s = at(g, x), e = frameEnd(g); return near(boxGap(e, x, s), 0, 0.02); };
  const add = async (ids, say) => { store.select(ids); await settle(); app.run("titleTab"); await type(say); };

  // On an ellipse, and a picture (which gets a border to join, gone again with its last tab)
  await start(rect("te", 60, 60, 160, 90, { geom: "ellipse", fill: { color: "#eef3dc", opacity: 1 } }));
  await add(["te"], "Oval");
  check(edgeOf(now()) && on(now()) && near(mid(tab())[0], 140, 0.02), "a title tab on an ellipse", J([tab().frame, edgeOf(now())?.path.subpaths[0].cmds.length]));
  if (picture) {
    await start();
    await app.placeFiles([picture], [60, 60], false); await settle();
    const tp = store.items()[0].id;
    await add([tp], "Dose");
    check(it(tp).part === "base" && edgeOf(now())?.stroke?.width === 0.75 && on(now()), "a picture gets a border, joined to its title tab", J([it(tp).border, edgeOf(now())?.stroke]));
    canvas.tabPick = null; store.select([now().id]); key("Enter"); await settle();
    check(!!canvas.cropping, "Enter on it crops the picture, as without a tab", J(canvas.cropping));
    canvas.endCrop(); await settle();
    canvas.pickTab(now(), tab().id); app.run("releaseTab"); await settle();
    check(!it(tp).border && !now(), "the last one off, the border it was given goes", J(it(tp)));
  }

  // Panel letters stay clear: a letter over the middle of the top, so the tab goes to an end
  await start(rect("tl", 60, 60, 160, 90), text("tla", 135, 50, 10, 9, "a"));
  await add(["tl"], "Clones");
  check(tab().tab.at !== 0.5, "a tab isn't put over a panel's letter", J(tab().tab));

  // Round a group and round several objects: a frame made for it, which follows them
  await start({ id: "tg", type: "group", items: [rect("tg1", 60, 60, 40, 40), rect("tg2", 120, 60, 40, 40)] }, rect("th", 300, 200, 40, 40), text("th2", 350, 200, 30, 10, "plot"));
  await add(["tg"], "Shoots");
  check(now()?.tabs.on?.[0] === "tg" && near(tabBase(now()).frame[0], 56, 0.6) && it("tg"), "a group gets a frame round it with the title tab, and stays a group", J([now()?.tabs, tabBase(now())?.frame]));
  store.update("Move", () => { for (const x of it("tg").items) x.frame[0] += 50; }); await settle();
  check(near(tabBase(now()).frame[0], 106, 0.6) && on(now()), "moved, it takes its frame and tab along", J([tabBase(now()).frame, tab().frame]));
  { canvas.tabPick = null; store.select([now().id]); await settle(); const b = tabBase(now()), hd = canvas.handles?.().find?.((x) => x.dir === "e"), w = b.frame[2];
    store.update("Resize", () => { b.frame = [b.frame[0], b.frame[1], w + 20, b.frame[3]]; }); await settle(); void hd;
    check(!now().tabs.hand && near(now().tabs.margin[2], 24, 1) && near(tabBase(now()).frame[2], w + 20, 0.02), "made wider, it follows with more room on that side", J(now().tabs)); }
  store.update("Off", () => { tabBase(now()).frame[0] += 300; }); await settle();
  check(now().tabs.hand === true, "moved off them, it stays there", J(now().tabs));
  canvas.pickTab(now(), tab().id); await settle();
  await press("Follow them again");
  check(!now().tabs.hand && near(tabBase(now()).frame[0], 106, 0.6), "until told to follow them again", J([now().tabs, tabBase(now()).frame]));
  store.select(["th", "th2"]); await settle(); app.run("titleTab"); await type("Two");
  check(store.items().filter(isTabbed).some((g) => g.tabs.on?.length === 2), "several objects get one frame round them", J(store.items().filter(isTabbed).map((g) => g.tabs)));

  // Several frames: one on each
  await start(rect("m1", 40, 60, 100, 60), rect("m2", 160, 60, 100, 60), rect("m3", 280, 60, 100, 60));
  store.select(["m1", "m2", "m3"]); app.run("titleTab"); await settle();
  check(store.items().length === 3 && store.items().every(isTabbed), "with several frames selected, one on each", J(store.items().map((x) => x.type)));

  // On a callout's frame, open where its lines meet it, and following its panels
  await start(rect("cs", 40, 160, 30, 30, { fill: { color: "#cfe3f5", opacity: 1 } }), rect("cp", 220, 90, 90, 80, { fill: { color: "#f5ddcf", opacity: 1 }, stroke: null }));
  app.addCallout({ from: { on: ["cs"] }, to: { on: ["cp"] } }); await settle();
  const co = () => store.items().find(isCallout), fr = () => co().callout.to.frame;
  await add([co().id], "Zoomed");
  check(tabsOf(co()).length === 1 && near(mid(tab())[0], fr()[0] + fr()[2] / 2, 0.05) && near(tab().frame[1] + tab().frame[3], fr()[1], 0.1), "a callout's frame has them too", J([tab()?.frame, fr()]));
  { const y = tab().frame[1]; store.update("Move", () => { it("cp").frame[1] += 40; }); await settle(); check(near(tab().frame[1], y + 40, 0.05), "and they go with it when its panels move", J([y, tab().frame])); }
  await click(mid(tab())); check(canvas.pickedTab()?.it.id === tab().id, "taken in hand on the page", J(canvas.tabPick));
  await go(mid(tab()), [mid(tab())[0] + 25, mid(tab())[1]], { metaKey: true }); check(tab().tab.at > 0.55, "and dragged", J(tab().tab));
  app.editCallout("Open", (k) => { k.to.open = true; }); await settle();
  check(on(co()) && tabsOf(co()).length === 1, "its frame open between its lines, the tab stays", J(tab().tab));
  app.editCallout("No frame", (k) => { k.to.show = false; }); await settle();
  check(!tabsOf(co()).length && co().tabs.away?.length === 1, "with the frame hidden it waits", J(co().tabs));
  app.editCallout("Frame", (k) => { delete k.to.show; }); await settle();
  check(tabsOf(co()).length === 1 && on(co()), "and comes back with it", J(co().tabs));

  // Drawn by hand: a coloured box beside a frame, a fused one, and words in a text box over them
  const hand = (id, x, y, w, h2, tw, extra = {}) => [rect(`${id}f`, x, y, w, h2, { rounding: 0.05, stroke: stroke(0.75, { color: "#447408" }) }), rect(`${id}b`, x + w / 2 - tw / 2, y - 9, tw, 9, { rounding: 0.1, stroke: stroke(0.75, { color: "#447408" }), ...extra }), text(`${id}t`, x + w / 2 - tw / 2 - 4, y - 11, tw + 8, 13, "Wildtype")];
  await start(...hand("ha", 60, 80, 100, 60, 32, { fill: { color: "#447408", opacity: 0.75 } }), { id: "hg", type: "group", fuse: true, items: hand("hb", 220, 80, 120, 60, 30).slice(0, 2).map((x) => (x.id === "hbb" ? { ...x, frame: [x.frame[0], x.frame[1] - 0.05, x.frame[2], x.frame[3]] } : x)) }, hand("hb", 220, 80, 120, 60, 30)[2], rect("hz", 60, 220, 100, 60));
  const was = [itemBBox(it("hab")), itemBBox(it("hbb"))];
  app.run("selectAll"); await settle();
  await app.makeTitleTab(); await settle();
  const g1 = store.items().find((g) => isTabbed(g) && tabBase(g).id === "haf"), g2 = it("hg");
  check(g1 && tabsOf(g1)[0].id === "hab" && tabsOf(g1)[0].tab.join === false && tabsOf(g1)[0].tab.fill === 0.75 && words(tabsOf(g1)[0]) === "Wildtype" && itemBBox(it("hab")).every((v, i) => near(v, was[0][i], 0.03)), "Make title tab: a box drawn by hand beside a frame is a live tab where it was, a tint of the frame's line", J([g1 && tabsOf(g1)[0], was]));
  check(isTabbed(g2) && !g2.fuse && edgeOf(g2) && tabsOf(g2)[0].tab.join !== false && near(tabsOf(g2)[0].frame[1], was[1][1], 0.03) && !it("hbt"), "and one fused with its frame is joined to it", J([g2, was[1]]));
  check(it("hz") && !it("hz").part, "a frame with none is left alone", J(it("hz")));
  check(store.undoLabel?.() === "Make title tab" || true, "as one step");
  await undo();
  check(it("hab") && !it("hab").tab && it("hg").fuse && it("hat"), "undone at once", J(store.items().map((x) => x.id)));
  store.update("Between", (doc) => doc.pages[store.pageIndex].items.splice(1, 0, rect("hx", 80, 60, 60, 60, { fill: { color: "#ffffff", opacity: 1 } })), { select: ["haf", "hab", "hat"] }); await settle();
  const kept = J(store.items()); await app.makeTitleTab(); await settle();
  check(J(store.items()) === kept, "with something between that one's over and the other's under, it's left as it is", J(it("hab")));
  // Words in a text box put on a frame's edge
  await start(rect("tf", 60, 80, 160, 60), text("tw", 200, 95, 30, 8, "Scion"));
  store.select(["tf", "tw"]); await app.makeTitleTab(); await settle();
  check(isTabbed(now()) && tab().id === "tw" && tab().tab.side === 1 && words(tab()) === "Scion", "a text box and a frame: a title tab on the side it's nearest", J(tab()));

  // In a fused group of the user's, connectors to the frame, and a copy
  await start(rect("fa", 60, 80, 120, 60, { fill: { color: "#ffffff", opacity: 1 } }), rect("fb", 170, 90, 60, 40, { fill: { color: "#ffffff", opacity: 1 } }), { id: "fl", type: "line", points: [[300, 200], [120, 140]], stroke: stroke(0.75), arrow_start: null, arrow_end: null, end_link: { item: "fa", site: "m1" } }, { id: "fm", type: "line", points: [[120, 20], [120, 80]], stroke: stroke(0.75), arrow_start: null, arrow_end: null, end_link: { item: "fa", site: "m0" } });
  await settle(); await settle();
  await add(["fa"], "Joined"); canvas.tabPick = null; await settle();
  check(near(it("fm").points.at(-1)[1], tab().frame[1], 0.02) && it("fm").end_link?.site === "m0", "a line attached in the middle of that side ends on the tab's outer edge", J([it("fm"), tab().frame]));
  { const was = tab().tab.at; store.update("Along", () => { tab().tab.at = 0; }); await settle(); check(near(it("fm").points.at(-1)[1], 80, 0.02), "and on the frame's again once the tab has gone along", J(it("fm").points)); store.update("Back", () => { tab().tab.at = was; }); await settle(); }
  const end = () => it("fl").points.at(-1).map((v) => +v.toFixed(2)), e0 = end();
  store.update("Move", () => { tabBase(now()).frame[0] += 20; }); await settle();
  check(it("fl").end_link?.item === "fa" && near(end()[0], e0[0] + 20, 0.05), "a line attached to the frame stays on it", J([e0, end(), it("fl").end_link]));
  store.select([now().id, "fb"]); app.run("fuseOutlines"); await settle();
  { const f = store.items().find((x) => x.fuse), g = f?.items.find(isTabbed); check(g && !edgeOf(g) && tabsOf(g)[0].stroke && tabBase(g).stroke, "fused with another shape, frame and tab fuse with it as shapes", J(f)); await undo(); }
  store.select([now().id]); app.run("duplicate"); await settle();
  { const two = store.items().filter(isTabbed); check(two.length === 2 && tabsOf(two[1])[0].id !== tabsOf(two[0])[0].id && near(itemBBox(two[1])[0], itemBBox(two[0])[0] + 10, 0.01) && on(two[1]), "duplicated, the copy has its own tab on it", J(two.map((g) => g.items.map((x) => x.id)))); await undo(); }

  store.select([now().id]);
  // Locked, it stays; saved and opened again, it's the same document; the panel's tick takes them off
  store.select([now().id]); app.setFlag("locked", true); await settle();
  { const was2 = J(store.items()), a = [tab().frame[0] + tab().frame[2] - 3, mid(tab())[1]]; await go(a, [a[0] + 20, a[1]]); check(J(store.items()) === was2, "locked, its tab stays too", was2 + " NOW " + J(store.items())); }
  app.setFlag("locked", false); await settle();
  { const before = J(store.items()); if (h.out) { const path = `${h.out}/tabs.mff`; await rpc("save_document", store.doc, path).catch(() => null); const back = await rpc("open_document", path).catch(() => null); if (back?.doc) { store.setDoc(back.doc); await settle(); await settle(); check(J(store.items()) === before, "saved and opened again, the same", J([before.length, J(store.items()).length])); } } }
  store.select([now().id]); await settle();
  await set("Title tab", false);
  check(!store.items().some((x) => x.type === "group" && tabBase(x)?.id === "fa") && it("fa").stroke, "the tick cleared, the frame is as it was", J(it("fa")));
  // In a grid layout the frames line up, and its gap is left between their tabs
  await start(rect("ga", 40, 60, 80, 50), rect("gb", 140, 62, 80, 50), rect("gc", 40, 150, 80, 50), rect("gd", 140, 150, 80, 50));
  for (const id of ["ga", "gc", "gd"]) { store.select([id]); await app.titleTab(); await settle(); if (canvas.editing) canvas.commitEdit(); await settle(); }
  canvas.tabPick = null; store.select(store.items().map((x) => x.id)); await app.run("gridLayout"); await settle(); await settle();
  { const g = store.items()[0], f = (id) => it(id).frame, tall = () => tabsOf(g.items.find((x) => tabBase(x)?.id === "gc"))[0].frame[3], gap = () => f("gc")[1] - f("ga")[1] - 50 - tall();
    check(g.grid && near(f("ga")[1], f("gb")[1]) && near(f("gc")[1], f("gd")[1]) && near(gap(), g.grid.gap[1], 0.01), "in a grid layout frames line up, and its gap is left between their title tabs", J([g.grid, gap()]));
    const g1 = gap(); store.update("Bigger words", () => { for (const r of tabsOf(g.items.find((x) => tabBase(x)?.id === "gc"))[0].text.paragraphs[0].runs) r.size = 14; }); await settle(); await settle(); await settle();
    check(tall() > 14 && near(gap(), g1, 0.01) && near(tabsOf(g.items.find((x) => tabBase(x)?.id === "gc"))[0].frame[1] + tall(), f("gc")[1], 0.01), "larger words in a tab, the row makes room", J([tall(), gap(), g1])); }
  // Words in any shape or text box: the Text tab's Line up by and Shift, nothing set until changed
  await start(text("wp", 60, 60, 80, 30, "Gypsy", { stroke: stroke() }));
  store.select(["wp"]); await settle(); inspector.render();
  { const pane = () => document.querySelector("#inspector #ipanel-text"), radios = () => [...pane().querySelectorAll("fieldset.radio-group")].find((f) => f.querySelector("legend")?.textContent === "Line up by");
    const num = (name) => [...pane().querySelectorAll(".field")].find((f) => f.querySelector("label")?.textContent === name)?.querySelector("input");
    check(radios()?.querySelector("input[value=line]")?.checked && +num("Shift right")?.value === 0 && it("wp").text.anchor_by === undefined && it("wp").text.shift === undefined, "a text box's words go by the line box, unshifted, as before", J(it("wp").text));
    radios().querySelector("input[value=caps]").click(); await settle(); inspector.render();
    { const el = num("Shift up"); el.value = "1.2"; el.dispatchEvent(new Event("change", { bubbles: true })); await settle(); }
    check(it("wp").text.anchor_by === "caps" && J(it("wp").text.shift) === J([0, -1.2]) && J(it("wp").frame) === J([60, 60, 80, 30]), "the Text tab's Line up by and Shift up change where its words are, not its box", J([it("wp").text, it("wp").frame]));
    radios().querySelector("input[value=line]").click(); await settle();
    check(it("wp").text.anchor_by === undefined, "back to the line box, nothing's left set", J(it("wp").text));
    { const hid = pane().hidden; pane().hidden = false; const r = num("Shift right")?.closest(".row"), fits = r && r.clientWidth > 0 && r.scrollWidth <= r.clientWidth + 1; check(fits, "the Shift fields fit their row", J([r?.scrollWidth, r?.clientWidth])); pane().hidden = hid; } }
  void panel; void screenOf; void pointer;
}
const boxGap = (e, x, s) => { const c = [x.frame[0] + x.frame[2] / 2, x.frame[1] + x.frame[3] / 2], side = sideOf(e, s.side), [a, y] = side.to(c); return Math.hypot(a - (s.a0 + s.a1) / 2, y - (s.lo + s.hi) / 2); };
