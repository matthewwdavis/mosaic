// The self-test's title tabs at random (selftest_tabs.js; more of them: tools/ui_selftest.py --only tabs --random
// <first seed>,<runs>,<steps>): whatever's done in whatever order, by command, field or pointer, each step undone gives
// the very document there was and redone the one there is, nothing changes by being followed once more, every tab is
// where its place says, and what's saved opens the same and exports
import { rpc } from "./api.js";
import { endOf } from "./callout.js";
import { canvas, findDeep } from "./canvas.js";
import { differs, generator, nulls } from "./selftest_calloutparts.js";
import { store } from "./store.js";
import { sideOf } from "./tabgeom.js";
import { changeFrame, edgeOf, followTabs, isTabbed, putTab, setOut, tabsOf } from "./tabs.js";
import { clone, tabBase } from "./util.js";

const J = (v) => JSON.stringify(v), stroke = (width = 0.75, extra = {}) => ({ color: "#000000", width, dash: "solid", cap: "flat", join: "round", opacity: 1, ...extra });
const rect = (id, x, y, w, h, extra = {}) => ({ id, type: "shape", geom: "rect", frame: [x, y, w, h], rot: 0, flip_h: false, flip_v: false, fill: null, stroke: stroke(), ...extra });

export async function tabRandomChecks(app, { check, settle, pointer, screenOf, picture, out, random }) {
  const [first, runs, steps] = (random || "1,3,40").split(",").map(Number);
  for (let seed = first; seed < first + runs; seed++) {
    const { ok, detail } = await tabRandomRun(app, { settle, pointer, screenOf, out, seed, steps, picture: seed % 2 ? picture : null });
    check(ok, `title tabs at random, run ${seed}: ${steps} steps, each undone and redone`, detail);
  }
}

async function tabRandomRun(app, { settle, pointer, screenOf, out, seed, steps, picture }) {
  const next = generator(seed), any = (list) => list[Math.floor(next() * list.length)], between = (a, b) => a + (b - a) * next(), yes = (p = 0.5) => next() < p;
  const errors = [], wrong = [], log = [], logged = console.error, onError = (e) => errors.push(String(e.message || e.reason?.stack || e.reason || e));
  console.error = (...a) => { errors.push(a.map((x) => String(x?.stack || x)).join(" ")); logged(...a); };
  window.addEventListener("error", onError);
  window.addEventListener("unhandledrejection", onError);
  const pages = () => J(store.doc.pages), flat = (items, all = []) => { for (const x of items) { all.push(x); if (x.items) flat(x.items, all); } return all; };
  const calm = async () => { if (canvas.editing) canvas.commitEdit(); if (canvas.tool !== "select") canvas.setTool("select"); await settle(); await settle(); };
  const tops = () => store.items(), framed = () => any(tops().filter(isTabbed)), it = (id) => findDeep(store.items(), id);
  const frame = () => { const g = framed(); canvas.tabPick = null; if (g) store.select([g.id]); return g || null; };
  const pick = () => { const g = frame(); if (g) canvas.pickTab(g, any(tabsOf(g)).id); return g; };
  const ids = (n) => [...tops()].sort(() => next() - 0.5).slice(0, n).map((x) => x.id), one = () => { const [id] = ids(1); canvas.tabPick = null; store.select(id ? [id] : []); return id && it(id); };
  const edit = (label, fn, opts) => { if (pick()) app.editTab(label, fn, opts); };
  const middle = (x) => [x.frame[0] + x.frame[2] / 2, x.frame[1] + x.frame[3] / 2], KEYS = () => any([{}, {}, {}, { metaKey: true, ctrlKey: true }, { altKey: true }]);
  const go = async (p, q, opts = {}, end = true) => {   // (dragged on screen; let go, or taken back with Escape)
    pointer("pointerdown", p, opts);
    for (let i = 1; i <= 4; i++) { pointer("pointermove", [p[0] + ((q[0] - p[0]) * i) / 4, p[1] + ((q[1] - p[1]) * i) / 4], opts); if (yes(0.2)) await settle(); }
    if (!end) document.dispatchEvent(new KeyboardEvent("keydown", { key: "Escape", bubbles: true }));
    pointer("pointerup", q, opts);
  };
  const OPS = {
    make: () => { const x = one(); if (x) return app.titleTab(yes() ? null : Math.floor(next() * 4)); return null; },
    callout: () => { const [a, ...on] = ids(2 + Math.floor(next() * 2)); if (on.length) app.addCallout({ kind: any(["flare", "zoombox", "leader"]), from: { on: [a] }, to: { on } }); },
    several: () => { canvas.tabPick = null; store.select(ids(2 + Math.floor(next() * 2))); return app.titleTab(); },
    words: () => { if (pick()) app.tabWords(any(["Mutant", "Wildtype", "A title that is long for its frame", "a\nb", "x", ""])); },
    side: () => { if (pick()) app.tabSide(Math.floor(next() * 4)); },
    sit: () => edit("Sits", (k) => { const s = any(["out", "across", "in"]); if (s === "out") delete k.sit; else k.sit = s; }),
    at: () => edit("At", (k) => { k.at = next(); }),
    gap: () => edit("Gap", (k) => { if (k.gap) delete k.gap; else k.gap = between(0.2, 6); }),
    corners: () => edit("Corners", (k) => { k.r = any([0, "frame", between(0, 8)]); }),
    pad: () => edit("Room", (k) => { k.pad = [0, 1, 2, 3].map(() => between(0, 8)); }),
    size: () => edit("Size", (k) => { if (k.w) { delete k.w; delete k.h; } else k.w = between(5, 90); }),
    joined: () => edit("Joined", (k) => { if (k.join === false) delete k.join; else k.join = false; }),
    lineBetween: () => edit("Between", (k) => { if (k.between === false) delete k.between; else k.between = false; }),
    round: () => edit("Round joins", (k) => { if (k.round) delete k.round; else k.round = between(0.3, 6); }),
    reads: () => edit("Reads", (k) => { k.reads = any(["up", "down", "level"]); }),
    fill: () => edit("Fill", (k) => { if (k.fill) delete k.fill; else k.fill = { color: "#77aadd", opacity: next() }; }),
    row: () => { if (pick()) app.editRow("Spacing", any([{ how: "even", gap: between(0, 6) }, { how: "pack", gap: between(0, 6), at: next() }, { how: undefined }])); },
    order: () => edit("Order", (k, x, g) => { putTab(g, x, Math.floor(next() * 4)); }),
    frameLine: () => { const g = frame(); if (g) store.update("Line", () => changeFrame(it(g.id), (b) => { b[b.type === "picture" ? "border" : "stroke"] = any([stroke(between(0.25, 4)), stroke(1, { dash: "dash" }), null]); })); },
    frameShape: () => { const g = frame(); if (g) store.update("Shape", () => changeFrame(it(g.id), (b) => { if (b.type === "picture") return; b.geom = any(["rect", "rect", "ellipse"]); if (b.geom === "rect") b.rounding = next() / 2; })); },
    move: () => { const x = one(); if (x) app.nudge(between(-60, 60), between(-60, 60)); },
    resize: () => { const x = one(), b = x && (tabBase(x) || x); if (b?.frame) store.update("Size", () => { const y = it(b.id); y.frame[2] = Math.max(y.frame[2] * between(0.3, 2), 1); y.frame[3] = Math.max(y.frame[3] * between(0.3, 2), 1); }); },
    turn: () => { if (one()) app.run(any(["rotateRight90", "rotateLeft90", "flipHorizontal", "flipVertical"])); },
    order2: () => { if (one()) app.run(any(["bringToFront", "sendToBack", "bringForward", "sendBackward"])); },
    match: () => { if (pick()) app.matchTabs(); },
    look: () => { if (!pick()) return; app.run("copyStyle"); if (yes()) pick(); else one(); app.run("pasteStyle"); },
    copy: async () => { if (!(yes() ? pick() : one())) return; app.run(yes(0.8) ? "copy" : "cut"); await settle(); if (yes()) one(); await app.paste("auto", null); },
    duplicate: () => { if (yes() ? pick() : one()) app.run("duplicate"); },
    remove: () => { if (yes(0.7)) { if (pick()) app.run("delete"); } else if (tops().length > 3 && one()) app.run("delete"); },
    release: () => { if (yes(0.6) && pick()) app.releaseTab(); },
    ungroup: () => { const g = any(tops().filter((x) => x.type === "group")); if (g) { canvas.tabPick = null; store.select([g.id]); app.run("ungroup"); } },
    group: () => { canvas.tabPick = null; store.select(ids(2)); if (store.selection.length > 1) app.run("group"); },
    tickOff: () => { if (yes(0.3) && frame()) app.tabsOff(); },
    byHand: () => { canvas.tabPick = null; store.select(ids(1 + Math.floor(next() * 4))); if (store.selection.length) return app.makeTitleTab(true); return null; },
    drag: async () => { const g = pick(); if (!g) return; const x = canvas.pickedTab()?.it; if (x) { const p = screenOf(...middle(x)); await go(p, [p[0] + between(-160, 160), p[1] + between(-120, 120)], KEYS(), yes(0.9)); } },
    pull: async () => { const g = pick(); if (!g) return; await settle(); const hd = canvas.pickedTab() && any(canvas.tabHandles(canvas.pickedTab())); if (!hd) return; const r = canvas.stage.getBoundingClientRect(), p = [hd.at[0] + r.left, hd.at[1] + r.top]; await go(p, [p[0] + between(-50, 50), p[1] + between(-50, 50)], KEYS(), yes(0.9)); },
    keys: () => { if (pick()) for (let i = 0; i < 3; i++) document.dispatchEvent(new KeyboardEvent("keydown", { key: any(["ArrowLeft", "ArrowRight", "ArrowUp", "ArrowDown"]), shiftKey: yes(0.3), bubbles: true })); },
    undo: () => { for (let i = 0; i < 3 && store.history.length > base; i++) store.undo(); },
    redo: () => { store.redo(); store.redo(); },
    add: () => store.update("Another", (doc) => doc.pages[store.pageIndex].items.push(rect(`r${log.length}`, between(20, 350), between(20, 260), between(15, 120), between(15, 90), yes() ? { rounding: next() / 2 } : {}))),
  };
  store.setDoc(await rpc("new_document"));
  delete app.prefs.tab_look;
  canvas.tabPick = null;
  canvas.fit();
  store.update("Objects", (doc) => doc.pages[store.pageIndex].items.push(rect("a", 40, 60, 90, 70), rect("b", 220, 40, 110, 80, { rounding: 0.2 }), rect("c", 330, 160, 70, 90, { geom: "ellipse" }), rect("d", 200, 200, 90, 50, { rot: 30 }),
    { id: "l", type: "line", points: [[20, 220], [85, 130]], stroke: stroke(), arrow_start: null, arrow_end: null, end_link: { item: "a", site: "m2" } }), { select: [] });
  await calm();
  if (picture) { await app.placeFiles([picture], [60, 260], false); await calm(); }
  const base = store.history.length, first = pages();
  // Every tab stands where its place says, on its own side of the frame, and the line is on the one shape that draws it
  const standing = () => {
    for (const g of flat(store.items()).filter(isTabbed)) {
      const b = tabBase(g), tabs = tabsOf(g), e = endOf(b);
      if (!b || !tabs.length) return "a frame with title tabs that has no frame, or none of them";
      if (tabs.some((x) => tabs.some((y) => y !== x && y.id === x.id))) return "a tab twice";
      if (b.stroke && edgeOf(g)) return "its line drawn twice";
      const set = setOut(e, tabs, g.tabs.rows);
      for (const x of tabs) {
        const s = set.get(x), [a, y] = sideOf(e, s.side).to(middle(x)), [w, h] = [s.a1 - s.a0, s.hi - s.lo];
        if (Math.abs(a - (s.a0 + s.a1) / 2) > 0.05 || Math.abs(y - (s.lo + s.hi) / 2) > 0.05) return `a tab ${J([a, y, s.a0, s.a1, s.lo, s.hi])} isn’t in its place`;
        const [long, tall] = [x.frame[2], x.frame[3]];
        if (Math.min(Math.abs(long - w) + Math.abs(tall - h), Math.abs(long - h) + Math.abs(tall - w)) > 0.05) return `a tab’s box ${J([long, tall, w, h])} isn’t its size`;
      }
    }
    return null;
  };
  let end = first;
  try {
    for (let i = 0; i < steps && !wrong.length && !errors.length; i++) {
      const name = i < 2 ? "make" : any([...Object.keys(OPS), "make", "drag", "drag", "pull", "side", "row"]), before = pages(), had = store.history.length, was = J(store.history.map((h) => h.label));
      log.push(name);
      await OPS[name]();
      await calm();
      const after = pages(), bad = (what) => wrong.push(`${what} after ${log.slice(-6).join(" > ")} (step ${i})`), all = flat(store.items());
      if (new Set(all.map((x) => x.id)).size !== all.length) bad("an id there twice");
      if (nulls(all)) bad(`a number that isn’t one (${nulls(all)})`);
      if (standing()) bad(standing());
      const again = clone(store.items());
      followTabs(again);
      if (J(again) !== J(store.items())) bad(`following again changes it (${differs(store.items(), again)})`);
      if (store._live) bad("a drag still going");
      if (store.history.length > had + 1 && !["copy", "redo"].includes(name)) bad(`${store.history.length - had} steps to undo`);
      if (store.history.length === had + 1 && J(store.history.slice(0, had).map((h) => h.label)) === was) {
        store.undo();
        await calm();
        if (pages() !== before) bad(`undo isn’t what there was (${differs(JSON.parse(before), store.doc.pages)})`);
        store.redo();
        await calm();
        if (pages() !== after) bad(`redo isn’t what there was (${differs(JSON.parse(after), store.doc.pages)})`);
      }
      if (out && i % 20 === 19) {
        const path = `${out}/random-tabs-${seed}.mff`, saved = await rpc("save_document", store.doc, path, false, null), back = (await rpc("open_document", saved.path || path)).doc;
        if (J(back.pages) !== after) bad("saved and opened, it isn’t the same");
        const res = await rpc("export", store.doc, { base: `${out}/random-tabs-${seed}`, formats: ["pdf", "svg", "png", "pptx"], dpi: 72, transparent: false, pages: [0], doc_path: null });
        if (res.errors?.length || (res.files || []).length < 4) bad(`export: ${J(res.errors || res.files)}`);
      }
    }
    end = pages();
    let n = 0;
    while (store.history.length > base && store.undo()) n++;
    await calm();
    if (pages() !== first) wrong.push("all undone, it isn’t what it started as");
    while (n-- > 0) store.redo();
    await calm();
    if (pages() !== end) wrong.push("all redone, it isn’t what it was");
  } catch (err) { errors.push(`${log.at(-1)}: ${err.stack || err}`); }
  finally {
    console.error = logged;
    window.removeEventListener("error", onError);
    window.removeEventListener("unhandledrejection", onError);
  }
  return { ok: !errors.length && !wrong.length, detail: J({ seed, steps: log.length, errors: errors.slice(0, 2), wrong: wrong.slice(0, 3) }) };
}
