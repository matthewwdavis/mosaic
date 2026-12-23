// Scenes for the tutorial's and user guide's screenshots, loaded only with ?docshot=<scene>
// (tools/doc_shots.py). Each builds the tutorial figure from the sample plots in examples/ up to
// its step, in the real editor, and leaves it as the picture should show it.

import { rpc } from "./api.js";
import { canvas } from "./canvas.js";
import { inspector } from "./inspector.js";
import { store } from "./store.js";
import { PALETTES } from "./swatches.js";
import { formatOf as lookOf } from "./objectstyles.js";
import { plainLook } from "./callout.js";
import { writeRings } from "./pen.js";

const wait = (ms) => new Promise((r) => setTimeout(r, ms));
const settle = async () => { await wait(80); await canvas.resolveNow(); await wait(80); };
function screenOf(px, py) {
  const r = canvas.stage.getBoundingClientRect();
  const [x, y] = canvas.toScreen(px, py);
  return [x + r.left, y + r.top];
}
function pointer(type, at, opts = {}) {
  canvas.stage.dispatchEvent(new PointerEvent(type, { clientX: at[0], clientY: at[1], bubbles: true, button: 0, buttons: 1,
    pointerId: 1, pointerType: "mouse", ...opts }));
}
// Set a dropdown in the properties panel by its label, as a person would
async function choose(label, value) {
  inspector.render();
  const l = [...document.querySelectorAll("#inspector label")].find((x) => x.textContent === label);
  const field = l && document.getElementById(l.htmlFor);
  field.value = value;
  field.dispatchEvent(new Event("change", { bubbles: true }));
  await wait(80);
}
// Zoom in with a page point in the middle of the view
function centreOn(px, py, zoom) {
  const r = canvas.stage.getBoundingClientRect();
  canvas.zoom = zoom;
  canvas.panX = r.width / 2 - px * canvas.k;
  canvas.panY = r.height / 2 - py * canvas.k;
  canvas.applyView();
}
const label = (id, t, x, y) => ({ id, type: "shape", geom: "rect", textbox: true, frame: [x, y, 10, 10], rot: 0, stroke: null,
  fill: null, text: { paragraphs: [{ align: "l", runs: [{ t, font: "Helvetica", size: 8, bold: true, italic: false, color: "#000000" }] }],
    insets: [0, 0, 0, 0], wrap: false, anchor: "t", autofit: "shape" } });

export async function run(app, params) {
  const scene = params.get("docshot"), dir = params.get("examples"), out = params.get("out");
  app.autoConfirm = true;
  for (const d of document.querySelectorAll("dialog[open]")) d.close();
  await app.savePrefs({ theme: params.get("theme") || "light", show_rulers: true, show_grid: false, show_guides: true, snap: true });
  store.setDoc(await rpc("new_document"));
  store.update("Title", (doc) => { doc.meta.title = "Tutorial figure"; });
  document.getElementById("rtab-home").click();
  canvas.fit();
  await settle();

  if (scene === "areafill") {
    // A Venn diagram: two circles, and the three areas they make filled with the Fill area tool;
    // the overlap selected, with its Style tab
    const ring = (id, x) => ({ id, type: "shape", geom: "ellipse", frame: [x, 90, 130, 130], rot: 0, flip_h: false, flip_v: false,
      stroke: { color: "#333333", width: 1, dash: "solid", cap: "round", join: "round", opacity: 1 }, fill: null });
    store.update("Venn", (doc) => doc.pages[0].items.push(ring("left", 110, 90), ring("right", 200, 90)), { select: [] });
    await settle();
    // Left only, right only, then the overlap (left selected)
    for (const [x, colour] of [[150, "#56b4e9"], [290, "#e69f00"], [220, "#009e73"]]) {
      await app.fillArea([x, 155]);
      store.update("Colour", (doc) => { doc.pages[0].items.find((i) => i.id === store.selection[0]).fill.color = colour; });
      await settle();
    }
    centreOn(220, 155, 2.2);
    await settle();
    inspector.render();
    document.getElementById("itab-style")?.click();
    return finish();
  }

  if (scene === "fuse") {
    // Two arrows running into a box: overlapping, fused, and fused with round joins, the arrows in their own
    // colours (selected, with the Fuse panel)
    const line = (color, width) => ({ color, width, dash: "solid", cap: "flat", join: "miter", opacity: 1 });
    const parts = (n, y) => {
      const arrow = (id, x, colour) => ({ id: `${id}${n}`, type: "line", points: [[x, y], [x + 66, y]], arrow_start: null, arrow_end: { type: "triangle", w: "med", len: "med" },
        stroke: line(colour, 7), outline: { color: "#1b4f72", width: 1 } });
      return [arrow("fb", 192, "#e69f00"), { id: `fc${n}`, type: "shape", geom: "roundRect", frame: [138, y - 17, 64, 34], rot: 0,
        flip_h: false, flip_v: false, fill: { color: "#56b4e9" }, stroke: line("#1b4f72", 1), text: { paragraphs: [{ align: "ctr", runs: [{ t: "Gene",
          font: "Helvetica", size: 8, bold: false, italic: false, color: "#1b1b1b" }] }], insets: [2, 1, 2, 1], wrap: true, anchor: "ctr", autofit: "none" } }, arrow("fa", 95, "#009e73")];
    };
    store.update("Overlapping", (doc) => doc.pages[0].items.push(...parts(0, 95), { id: "sharp", type: "group", name: "", items: parts(1, 150), fuse: true },
      { id: "fused", type: "group", name: "", items: parts(2, 210), fuse: true, fuse_round: 6, fuse_colors: true }),
      { select: ["fused"] });
    await settle();
    centreOn(176, 184, 2.2);
    inspector.render();
    document.getElementById("itab-arrange")?.click();
    inspector.showFuse();
    return finish();
  }

  if (scene === "callout") {
    // From a point on a plot to a frame round two others, opened towards it, with its panel
    await app.placeFiles(["growth_curves", "dose_response", "expression_bars"].map((n) => `${dir}/${n}.svg`), [20, 20], false);
    await settle();
    const [from, a, b] = store.items(), size = (it, x, y, w) => { it.frame = [x, y, w, (w * it.frame[3]) / it.frame[2]]; };
    store.update("Arrange", () => { size(from, 12, 42, 88); size(a, 142, 24, 88); size(b, 142, 54, 88); });
    app.prefs.callout_looks = {};
    app.addCallout({ from: { on: [from.id], at: { k: "point", p: [0.93, 0.32] } }, to: { on: [a.id, b.id] } });
    app.editCallout("Open", (k) => { k.to.open = true; k.from.mark = "dot"; });
    app.prefs.callout_looks = {};
    await settle();
    centreOn(104, 92, 2.2);
    inspector.render();
    document.getElementById("itab-arrange")?.click();
    inspector.showCallout();
    return finish();
  }

  if (scene === "titletab") {
    // Two plots in a frame made round them, its title tab in hand, with the Tab panel
    await app.placeFiles(["growth_curves", "dose_response"].map((n) => `${dir}/${n}.svg`), [20, 20], false);
    await settle();
    const [a, b] = store.items(), size = (it, x, y, w) => { it.frame = [x, y, w, (w * it.frame[3]) / it.frame[2]]; };
    store.update("Arrange", () => { size(a, 30, 50, 100); size(b, 140, 50, 100); });
    delete app.prefs.tab_look;
    store.select([a.id, b.id]);
    await app.titleTab();
    await settle();
    if (canvas.editing) canvas.commitEdit();
    app.tabWords("Wildtype");
    app.editTab("Fill", (k) => { k.fill = 0.15; });
    await settle();
    delete app.prefs.tab_look;
    centreOn(135, 82, 1.95);
    inspector.render();
    inspector.showTabs();
    return finish();
  }

  if (scene === "tablooks") {
    // Frames with title tabs in eight looks
    const line = (color, width, dash = "solid") => ({ color, width, dash, cap: "flat", join: "round", opacity: 1 }), black = { color: "#1b1b1b", width: 0.75, opacity: 1, type: "both_filled" };
    const box = (id, x, y, more = {}) => ({ id, type: "shape", geom: "rect", rounding: 0.12, frame: [x, y, 78, 50], rot: 0, flip_h: false, flip_v: false, fill: null, stroke: line("#1b1b1b", 1), ...more });
    const cases = [
      [{ stroke: line("#e5e4e2", 1.5), outline: black }, ["Control"], () => {}],
      [{ stroke: line("#009e73", 1.25) }, ["Wildtype"], (k) => { k.fill = 0.35; }],
      [{ fill: { color: "#f7e3bd", opacity: 1 } }, ["Roots"], (k) => { k.round = 4; k.between = false; }],
      [{}, ["Leaves"], (k) => { k.sit = "across"; }],
      [{ stroke: line("#0072b2", 1.25) }, ["Inside"], (k) => { k.sit = "in"; k.fill = 0.2; }],
      [{}, ["Shoots"], (k) => { k.side = 3; }],
      [{}, ["Day 1", "Day 3", "Day 7"], (k) => { k.fill = 0.12; }],
      [{ stroke: line("#1b1b1b", 1, "dash") }, ["Mutant"], (k, it) => { k.join = false; k.fill = "own"; k.line = { stroke: line("#cc79a7", 1) }; it.fill = { color: "#f0dbe6", opacity: 1 }; }],
    ];
    store.update("Frames", (doc) => doc.pages[0].items.push(...cases.map(([look], i) => box(`f${i}`, 24 + (i % 4) * 96, 50 + Math.floor(i / 4) * 84, look))), { select: [] });
    for (const [i, [, words, change]] of cases.entries()) for (const w of words) {
      delete app.prefs.tab_look;
      const id = `f${i}`, g = store.items().find((it) => it.id === id || it.items?.some((x) => x.id === id));
      store.select([g.id]);
      canvas.tabPick = null;
      await app.titleTab();
      await settle();
      if (canvas.editing) canvas.commitEdit();
      app.tabWords(w);
      app.editTab("Look", change);
      if (words.length > 1 && w === words.at(-1)) app.editRow("Row", { how: "even", gap: 3 });
      await settle();
    }
    delete app.prefs.tab_look;
    canvas.tabPick = null;
    store.select([]);
    centreOn(204, 118, 1.45);
    return finish();
  }

  if (scene === "calloutlooks") {
    // Four callouts, as they look with other settings
    const line = (color, width, dash = "solid") => ({ color, width, dash, cap: "round", join: "round", opacity: 1 });
    const box = (id, frame, color, more = {}) => ({ id, type: "shape", geom: "rect", frame, rot: 0, flip_h: false, flip_v: false, fill: color ? { color, opacity: 1 } : null, stroke: null, ...more });
    const tick = (id, x) => ({ id, type: "line", points: [[x, 170], [x, 176]], arrow_start: null, arrow_end: null, stroke: line("#1b1b1b", 1) });
    store.update("Panels", (doc) => doc.pages[0].items.push(box("a", [20, 50, 34, 34], "#56b4e9"), box("a1", [100, 28, 70, 34], "#cfe3f5"), box("a2", [100, 70, 70, 34], "#f5ddcf"),
      box("b", [200, 50, 34, 34], "#009e73"), box("b1", [280, 28, 70, 76], "#d3ecdf"), box("c", [20, 150, 150, 12], "#cccccc"), tick("c1", 80), tick("c2", 100), box("c3", [28, 200, 134, 40], "#f5ddcf"),
      box("d", [200, 165, 50, 70], "#e69f00"), box("d1", [282, 175, 3, 50], null, { geom: "rightBracket", stroke: line("#1b1b1b", 1) }), box("d2", [296, 165, 54, 70], "#f7e3bd")), { select: [] });
    const add = (from, to, change) => { app.prefs.callout_looks = {}; app.addCallout({ from: { on: from }, to }); app.editCallout("Look", (k, g) => change(k, (fn) => { const go = (l) => l.forEach((it) => (it.items ? go(it.items) : it.stroke && fn(it))); go(g.items); })); };
    add(["a"], { on: ["a1", "a2"] }, () => {});
    add(["b"], { on: ["b1"] }, (k, each) => { k.to.open = true; k.lines.shape = "bent"; k.lines.opening = 26; each((it) => { it.stroke = line("#e5e4e2", 1.5); it.outline = { color: "#1b1b1b", width: 0.75, opacity: 1 }; }); });
    add(["c1", "c2"], { on: ["c3"] }, (k, each) => each((it) => { it.stroke = line("#1b1b1b", 0.75, "sysDash"); }));
    add(["d"], { on: ["d1"], bare: true }, () => {});
    app.prefs.callout_looks = {};
    store.select([]);
    centreOn(185, 134, 1.7);
    return finish();
  }

  if (scene === "calloutparts") {
    // Callouts with parts of their outlines left out: open into the lines at both ends, a far side left out at either
    // end, and a circle open into its zoom
    const box = (id, frame, color) => ({ id, type: "shape", geom: "rect", frame, rot: 0, flip_h: false, flip_v: false, fill: { color, opacity: 1 }, stroke: null });
    store.update("Panels", (doc) => doc.pages[0].items.push(box("a", [24, 50, 40, 40], "#cfe3f5"), box("a1", [104, 30, 66, 80], "#56b4e9"), box("b", [204, 50, 40, 40], "#d3ecdf"), box("b1", [284, 30, 66, 80], "#009e73"),
      box("c", [24, 170, 40, 40], "#f7e3bd"), box("c1", [104, 150, 66, 80], "#e69f00"), box("d", [200, 160, 60, 60], "#f0dbe6"), { ...box("d1", [304, 170, 40, 40], "#cc79a7"), geom: "ellipse" }), { select: [] });
    const add = (kind, from, to, change) => { app.prefs.callout_looks = {}; app.addCallout({ kind, from, to }); app.editCallout("Look", (k) => { k.from.mark = "outline"; change(k); }); };
    const right = [3, 0, 1], left = [7, 0, 1];
    add("flare", { on: ["a"] }, { on: ["a1"] }, (k) => { k.from.gap = 4; k.from.open = k.to.open = true; });
    add("flare", { on: ["b"] }, { on: ["b1"] }, (k) => { k.from.gap = 4; k.from.hide = [left]; });
    add("flare", { on: ["c"] }, { on: ["c1"] }, (k) => { k.from.gap = 4; k.to.open = true; k.to.hide = [[2, 0, 1], right, [4, 0, 1]]; });
    add("zoomcircle", { on: ["d"], at: { k: "oval", b: [0.35, 0.35, 0.65, 0.65] } }, { on: ["d1"] }, (k) => { k.from.open = k.to.open = true; k.to.shape = "oval"; });
    app.prefs.callout_looks = {};
    store.select([]);
    centreOn(185, 130, 1.7);
    return finish();
  }

  if (scene === "calloutcut") {
    // Choosing the parts of a callout's outlines on the page, one under the pointer
    await app.placeFiles(["growth_curves", "dose_response", "expression_bars"].map((n) => `${dir}/${n}.svg`), [20, 20], false);
    await settle();
    const [from, a, b] = store.items(), size = (it, x, y, w) => { it.frame = [x, y, w, (w * it.frame[3]) / it.frame[2]]; };
    store.update("Arrange", () => { size(from, 12, 42, 88); size(a, 142, 24, 88); size(b, 142, 54, 88); });
    app.prefs.callout_looks = {};
    app.addCallout({ from: { on: [from.id] }, to: { on: [a.id, b.id] } });
    app.editCallout("Open", (k) => { k.from.mark = "outline"; k.from.gap = 3; k.to.open = true; k.from.hide = [[7, 0, 1]]; });
    app.prefs.callout_looks = {};
    await settle();
    centreOn(104, 92, 2.2);
    app.calloutCut();
    const far = canvas.cutStretches().find((x) => x.end === "to" && x.choice.cut?.[0] === 3), mid = far.pts[Math.floor(far.pts.length / 2)];
    canvas.cutHover(far.pts.length > 2 ? mid : [(far.pts[0][0] + far.pts[1][0]) / 2, (far.pts[0][1] + far.pts[1][1]) / 2]);
    inspector.render();
    document.getElementById("itab-arrange")?.click();
    inspector.showCallout();
    return finish();
  }

  if (scene === "leader") {
    // A white curved arrow from its label to a point on a curve, with the Callout panel
    await app.placeFiles([`${dir}/growth_curves.svg`], [20, 20], false);
    await settle();
    const [pic] = store.items();
    store.update("Arrange", () => { const f = pic.frame; store.item(pic.id).frame = [30, 30, 170, (170 * f[3]) / f[2]]; });
    app.prefs.callout_looks = {};
    app.addCallout({ kind: "leader", from: { on: [pic.id], at: { k: "point", p: [0.622, 0.475] } }, to: { at: [158, 104] } });
    await new Promise((r) => setTimeout(r, 300));
    document.execCommand("insertText", false, "Still growing");
    canvas.commitEdit();
    await settle();
    store.select([store.items().find((it) => it.callout).id]);
    app.prefs.callout_looks = {};
    centreOn(124, 88, 2.2);
    inspector.render();
    document.getElementById("itab-arrange")?.click();
    inspector.showCallout();
    return finish();
  }

  if (scene === "leaderlooks") {
    // Leader lines as they look with other settings, round a drawing of a plant
    const line = (color, width) => ({ color, width, dash: "solid", cap: "round", join: "round", opacity: 1 });
    const leaf = (id, x, y, rot) => ({ id, type: "shape", geom: "ellipse", frame: [x - 26, y - 9, 52, 18], rot, flip_h: false, flip_v: false, fill: { color: "#009e73", opacity: 1 }, stroke: line("#00533c", 1) });
    const plain = (id, geom, frame, fill, edge) => ({ id, type: "shape", geom, frame, rot: 0, flip_h: false, flip_v: false, fill: { color: fill, opacity: 1 }, stroke: line(edge, 1) });
    store.update("Plant", (doc) => doc.pages[0].items.push(plain("soil", "rect", [110, 190, 140, 40], "#d9b48f", "#7a5230"), plain("stem", "rect", [176, 70, 8, 126], "#66b98f", "#00533c"),
      leaf("l1", 154, 96, 25), leaf("l2", 206, 116, -25), leaf("l3", 152, 142, 20), plain("bud", "ellipse", [170, 48, 20, 28], "#e69f00", "#8a5f00"), plain("root", "ellipse", [172, 198, 16, 24], "#f3e3c3", "#7a5230")), { select: [] });
    const text = (words) => ({ paragraphs: [{ align: "l", runs: [{ t: words, font: "Helvetica", size: 9, color: "#000000", kern: true }] }], insets: [0, 0, 0, 0], wrap: false, anchor: "ctr", autofit: "shape" });
    const say = (id, x, y, words) => ({ id, type: "shape", geom: "rect", textbox: true, frame: [x, y, 60, 11], rot: 0, stroke: null, fill: null, text: text(words) });
    const add = (from, x, y, words, change = () => {}) => {
      const id = `t${words}`;
      store.update("Words", (doc) => doc.pages[0].items.push(say(id, x, y, words)), { select: [] });
      app.prefs.callout_looks = {};
      app.addCallout({ kind: "leader", from, to: { on: [id] } });
      app.editCallout("Look", (k, g) => change(k, g.items.find((it) => it.part === "line1")));
    };
    const spot = (x, y) => ({ on: [], seen: { k: "point", c: [x, y] } }), black = (it, w = 0.75) => { it.stroke = line("#1b1b1b", w); it.outline = null; };
    add(spot(196, 118), 262, 84, "Second leaf");
    add(spot(180, 58), 92, 42, "Bud", (k, it) => { black(it); k.lines = { shape: "bent", angle: 45 }; it.arrow_start = { type: "oval", w: "med", len: "med" }; });
    add(spot(140, 142), 60, 156, "First leaf", (k, it) => { black(it, 1); k.lines = { shape: "straight" }; it.arrow_start = { type: "triangle", w: "med", len: "med" }; });
    add({ on: ["root"] }, 264, 176, "Root tip", (k, it) => { black(it); k.from.mark = "outline"; k.from.gap = 3; it.arrow_start = null; });
    app.prefs.callout_looks = {};
    await settle();
    store.select([]);
    centreOn(186, 134, 1.8);
    return finish();
  }

  if (scene === "bracket") {
    // A brace beside the rows it spans, with its label, and the Callout panel
    const row = (id, y, color) => ({ id, type: "shape", geom: "roundRect", adj: { adj: 0.2 }, frame: [30, y, 104, 18], rot: 0, flip_h: false, flip_v: false, fill: { color, opacity: 1 }, stroke: null });
    store.update("Rows", (doc) => doc.pages[0].items.push(row("r1", 40, "#56b4e9"), row("r2", 64, "#56b4e9"), row("r3", 88, "#56b4e9"), row("r4", 118, "#e69f00"), row("r5", 142, "#e69f00")), { select: [] });
    app.prefs.callout_looks = { bracket: { ...plainLook("bracket"), bracket: { shape: "brace", go: "none" } } };
    app.addCallout({ kind: "bracket", from: { on: ["r4", "r5"] }, to: { side: 1 } });
    app.prefs.callout_looks = { bracket: { ...plainLook("bracket"), bracket: { shape: "brace", go: "none" }, label: true } };
    app.addCallout({ kind: "bracket", from: { on: ["r1", "r2", "r3"] }, to: { at: [170, 73] } });
    await new Promise((r) => setTimeout(r, 300));
    document.execCommand("insertText", false, "Same clone");
    canvas.commitEdit();
    await settle();
    store.select([store.items().find((it) => it.callout?.label).id]);
    app.prefs.callout_looks = {};
    centreOn(124, 98, 2.2);
    inspector.render();
    document.getElementById("itab-arrange")?.click();
    inspector.showCallout();
    return finish();
  }

  if (scene === "bracketlooks") {
    // Brackets as they look with other settings: under part of an axis, to an object, at both ends, and opening into a frame
    const line = (color, width) => ({ color, width, dash: "solid", cap: "round", join: "round", opacity: 1 });
    const box = (id, frame, color) => ({ id, type: "shape", geom: "rect", frame, rot: 0, flip_h: false, flip_v: false, fill: { color, opacity: 1 }, stroke: null });
    const axis = { id: "x", type: "line", points: [[24, 90], [164, 90]], arrow_start: null, arrow_end: null, stroke: line("#1b1b1b", 1) };
    const bars = [34, 40, 26, 44, 50, 30].map((h, i) => box(`h${i}`, [30 + i * 22, 90 - h, 16, h], i < 3 ? "#56b4e9" : "#e69f00"));
    store.update("Panels", (doc) => doc.pages[0].items.push(...bars, axis, box("a", [210, 40, 50, 24], "#009e73"), box("b", [210, 70, 50, 24], "#009e73"), box("c", [316, 50, 44, 34], "#d3ecdf"),
      box("d", [24, 150, 46, 70], "#cc79a7"), box("e", [130, 160, 40, 50], "#f0dbe6"), box("f", [210, 150, 40, 70], "#e69f00"), box("g", [294, 146, 66, 36], "#f7e3bd"), box("h", [294, 188, 66, 36], "#f7e3bd")), { select: [] });
    const add = (from, to, bracket, change = () => {}) => {
      app.prefs.callout_looks = {};
      app.addCallout({ kind: "bracket", from, to });
      app.editCallout("Look", (k, g) => { Object.assign(k.bracket, bracket); change(k, g); });
    };
    const says = (t) => (k, g) => { k.label = {}; g.items.push({ id: `t${t}`, part: "label", type: "shape", geom: "rect", textbox: true, name: "Label", frame: [0, 0, 60, 11], rot: 0, stroke: null, fill: null,
      text: { paragraphs: [{ align: "ctr", runs: [{ t, font: "Helvetica", size: 9, color: "#000000", kern: true }] }], insets: [0, 0, 0, 0], wrap: false, anchor: "t", autofit: "shape" } }); };
    add({ on: ["h0", "h1", "h2"] }, { side: 2 }, { gap: 4 }, says("Leaves"));
    add({ on: ["h3", "h4", "h5"] }, { side: 2 }, { gap: 4 }, says("Roots"));
    add({ on: ["a", "b"] }, { on: ["c"] }, { shape: "brace", go: "line" });
    add({ on: ["d"] }, { on: ["e"] }, { go: "line", where: "both", shape: "round" });
    add({ on: ["f"] }, { on: ["g", "h"] }, {});
    app.bracketGo("flare");
    app.prefs.callout_looks = {};
    await settle();
    store.select([]);
    centreOn(196, 130, 1.7);
    return finish();
  }

  if (scene === "calloutzoom") {
    // A zoom circle on a plot, its area shown enlarged in the frame, with the Callout panel
    await app.placeFiles([`${dir}/growth_curves.svg`], [20, 20], false);
    await settle();
    const [pic] = store.items();
    store.update("Arrange", () => { const f = pic.frame; store.item(pic.id).frame = [12, 30, 120, (120 * f[3]) / f[2]]; });
    app.prefs.callout_looks = {};
    const [x, y, w, hh] = store.item(pic.id).frame, at = [x + w * 0.62, y + hh * 0.42], r = 9;
    app.addCallout({ kind: "zoomcircle", from: { on: [pic.id], at: { k: "oval", b: [(at[0] - r - x) / w, (at[1] - r - y) / hh, (at[0] + r - x) / w, (at[1] + r - y) / hh] } }, to: { frame: [160, 34, 74, 74] } });
    app.calloutCopy(true);
    app.prefs.callout_looks = {};
    await settle();
    centreOn(124, 88, 2.2);
    inspector.render();
    document.getElementById("itab-arrange")?.click();
    inspector.showCallout();
    return finish();
  }

  if (scene === "calloutzooms") {
    // Zooms: an empty frame of the area's shape, a panel framed, and the ends over each other
    const cell = (id, x, y, w, h, color, more = {}) => ({ id, type: "shape", geom: "ellipse", frame: [x, y, w, h], rot: 0, flip_h: false, flip_v: false, fill: { color, opacity: 1 }, stroke: { color: "#1b1b1b", width: 0.5, dash: "solid", cap: "round", join: "round", opacity: 1 }, ...more });
    const tissue = (id, x, y) => ({ id, type: "group", name: "", items: [cell(`${id}0`, x, y, 90, 70, "#d3ecdf", { geom: "rect", stroke: null }), ...[0, 1, 2, 3, 4, 5].flatMap((i) => [0, 1, 2, 3].map((j) => cell(`${id}${i}${j}`, x + 3 + i * 14.4, y + 3 + j * 16.6, 12, 13, i === 3 && j === 1 ? "#e69f00" : "#009e73", { stroke: null })))] });
    store.update("Tissue", (doc) => doc.pages[0].items.push(tissue("a", 20, 30), tissue("b", 20, 140), tissue("c", 216, 140), cell("p", 136, 142, 56, 66, "#f7e3bd", { geom: "rect" })), { select: [] });
    const add = (kind, on, k, c, r, to) => { app.prefs.callout_looks = {}; app.addCallout({ kind, from: { on: [], seen: { k, c, w: 2 * r[0], h: 2 * r[1], rot: 0, ...(k === "box" ? { r: r[2] || 0 } : {}) } }, to }); };
    add("zoomcircle", null, "oval", [69, 56], [9, 9], { frame: [140, 24, 82, 82] });
    add("zoombox", null, "box", [69, 166], [9, 9], { on: ["p"] });
    add("zoombox", null, "box", [265, 166], [9, 9, 3], { frame: [270, 164, 60, 50] });
    app.prefs.callout_looks = {};
    store.select([]);
    centreOn(180, 124, 1.8);
    return finish();
  }

  if (scene === "pivot") {
    // A group turned about its pivot, dragged onto a corner of its outline
    const line = (color, width) => ({ color, width, dash: "solid", cap: "round", join: "round", opacity: 1 });
    const part = (id, frame, fill) => ({ id, type: "shape", geom: "roundRect", frame, rot: 0, flip_h: false, flip_v: false, fill: { color: fill }, stroke: line("#1b4f72", 1) });
    store.update("Parts", (doc) => doc.pages[0].items.push({ id: "arm", type: "group", name: "", pivot: [0, 0.5], items: [
      part("arm1", [90, 140, 60, 24], "#56b4e9"), part("arm2", [170, 140, 60, 24], "#f2c14e"),
      { id: "arm3", type: "line", points: [[150, 152], [170, 152]], arrow_start: null, arrow_end: null, stroke: line("#1b4f72", 1.5) }] }), { select: ["arm"] });
    await settle();
    app.turnItems("Rotate", ["arm"], 25);
    await settle();
    centreOn(160, 190, 2.2);
    inspector.render();
    return finish();
  }

  // Step 1: a Nature double-column page
  store.select([]);
  await choose("Journal", "Nature");
  await choose("Figure type", "Double column");
  canvas.fit();
  await settle();
  if (scene === "page-size") return finish();
  if (scene === "sizemenu") {
    // The Size menu open on a 16:9 slide
    inspector.setStandardSize("Slide 16:9");
    setTimeout(() => app.run("pageSize"), 200);
    return finish();
  }
  if (scene === "journalmenu") {
    // Size ▸ Journal: each publisher's journals under its heading, as prose's Journal list groups them
    setTimeout(() => {
      app.run("pageSize");
      [...document.querySelectorAll(".context-menu .menu-item")].find((b) => b.querySelector(".menu-label").textContent === "Journal")?.click();
    }, 200);
    return finish();
  }

  // Step 2: the three sample plots, placed at true size (the last one stays selected)
  const placed = await rpc("add_files", ["growth_curves", "expression_bars", "dose_response"].map((n) => `${dir}/${n}.pdf`), false);
  app.placeResults(placed, [30, 30], "linked");
  await settle();
  const [a, b, c] = store.items().map((i) => i.id);
  if (scene === "placed") {
    // Dropped side by side; the last one selected, showing what mosaic found
    store.update("Spread", (doc) => [a, b, c].forEach((id, k) => {
      const it = doc.pages[0].items.find((i) => i.id === id);
      it.frame = [[20, 20], [250, 20], [20, 190]][k].concat(it.frame.slice(2));
    }), { select: [c] });
    await settle();
    inspector.render();
    document.getElementById("itab-picture")?.click();
    return finish();
  }

  // Step 3: arranged in two rows (b on its way, for the snapping picture)
  const fr = (id) => store.item(id).frame;
  store.update("Arrange", (doc) => {
    const it = (id) => doc.pages[0].items.find((i) => i.id === id);
    it(a).frame = [14, 14, fr(a)[2], fr(a)[3]];
    it(b).frame = [227, 14, fr(b)[2], fr(b)[3]];
    it(c).frame = [14, 163, fr(c)[2], fr(c)[3]];
  }, { select: [] });
  await settle();
  if (scene === "snapping") {
    // b dragged back into line beside a: the magenta line shows its top meeting a's
    store.update("Offset", (doc) => { doc.pages[0].items.find((i) => i.id === b).frame[1] = 40; }, { select: [b] });
    await settle();
    centreOn(215, 75, 1.4);
    const from = [fr(b)[0] + 60, fr(b)[1] + 50];
    pointer("pointerdown", screenOf(...from));
    for (const f of [0.3, 0.6, 0.9, 1]) pointer("pointermove", screenOf(from[0], from[1] - 25 * f));
    return finish();
  }
  if (scene === "plotsnap") {
    // b cropped at the top and dragged into line with a: the magenta line runs along both plots'
    // x axes, though their tops don't line up
    store.update("Crop b", (doc) => {
      const it = doc.pages[0].items.find((i) => i.id === b);
      it.crop = [0, 0.2, 0, 0];
      it.frame = [it.frame[0], 60, it.frame[2], it.frame[3] * 0.8];
    }, { select: [b] });
    for (let t = 0; t < 200 && !(canvas.plotSnaps(store.item(a)).length && canvas.plotSnaps(store.item(b)).length); t++) await wait(50);
    await settle();
    const xAxis = (id) => Math.max(...canvas.plotSnaps(store.item(id)).filter((t) => t.axis === 1 && t.v < fr(id)[1] + fr(id)[3] - 2).map((t) => t.v));
    const dy = xAxis(a) - xAxis(b);
    centreOn(215, 90, 1.6);
    const from = [fr(b)[0] + 60, fr(b)[1] + 30];
    pointer("pointerdown", screenOf(...from));
    for (const f of [0.3, 0.6, 0.9, 1]) pointer("pointermove", screenOf(from[0], from[1] + (dy + 1) * f));
    return finish();
  }
  if (scene === "elbow") {
    // Three steps joined by elbow arrows, square to the boxes' sides; the second arrow selected,
    // with the handle on its middle stretch
    const stepBox = (id, t, x, y) => ({ id, type: "shape", geom: "roundRect", frame: [x, y, 70, 22], rot: 0, flip_h: false, flip_v: false,
      fill: { color: "#eef4fb" }, stroke: { color: "#2b6cb0", width: 1, dash: "solid", cap: "round", join: "round", opacity: 1 },
      text: { paragraphs: [{ align: "ctr", runs: [{ t, font: "Helvetica", size: 7, bold: false, italic: false, color: "#1b1b1b" }] }],
        insets: [3, 2, 3, 2], wrap: true, anchor: "ctr", autofit: "none" } });
    store.update("Steps", (doc) => doc.pages[0].items.push(stepBox("st1", "Leaf tissue", 250, 290), stepBox("st2", "DNA", 360, 330),
      stepBox("st3", "Library", 250, 370)), { select: [] });
    await settle();
    const siteAt = (id, at) => canvas.sitesOf(store.item(id)).find((x) => Math.hypot(x.at[0] - at[0], x.at[1] - at[1]) < 0.01)?.key;
    const elbowArrow = (id, from, a, to, b) => ({ id, type: "line", points: [a, b], route: "elbow", arrow_start: null,
      arrow_end: { type: "triangle", w: "med", len: "med" }, stroke: { color: "#2b6cb0", width: 1, dash: "solid", cap: "round", join: "round", opacity: 1 },
      start_link: { item: from, site: siteAt(from, a) }, end_link: { item: to, site: siteAt(to, b) } });
    store.update("Arrows", (doc) => doc.pages[0].items.push(elbowArrow("ea1", "st1", [320, 301], "st2", [395, 330]),
      elbowArrow("ea2", "st2", [360, 341], "st3", [320, 381])), { select: ["ea2"] });
    await settle();
    centreOn(330, 340, 3);
    return finish();
  }
  if (scene === "pen") {
    // A leaf drawn with the pen (two smooth points and a corner at each end), its points being
    // edited: the anchors, and the handles of its smooth points
    const leaf = { id: "leaf", type: "shape", geom: "custom", frame: [0, 0, 1, 1], rot: 0, flip_h: false, flip_v: false, fill: { color: "#b8e0b0" },
      stroke: { color: "#2e7d32", width: 1.25, dash: "solid", cap: "round", join: "round", opacity: 1 }, arrow_start: null, arrow_end: null };
    writeRings(leaf, [{ group: 0, fill: true, stroke: true, closed: true, nodes: [
      { p: [250, 330], hin: null, hout: null },
      { p: [300, 296], hin: [272, 300], hout: [330, 292] },
      { p: [350, 330], hin: null, hout: null },
      { p: [300, 352], hin: [328, 354], hout: [272, 350] }] }]);
    store.update("Leaf", (doc) => doc.pages[0].items.push(leaf), { select: ["leaf"] });
    await settle();
    centreOn(300, 324, 3);
    canvas.startPointEdit("leaf");
    canvas.pointEdit.sel = { ri: 0, ni: 1 };
    canvas.drawOverlay();
    return finish();
  }
  if (scene === "equation") {
    // The dose-response model beside its curve, selected, with its Equation tab
    const spec = { tex: "V = \\frac{100}{1 + (x/\\mathrm{IC}_{50})^{h}}", size: 6, font: "figure", family: "Helvetica", color: "#000000" };
    const res = await rpc("make_equation", spec);
    const pic = { id: "eq1", type: "picture", name: "", asset: res.id, page_index: 0, frame: [290, 185, ...res.asset.size_pt],
      crop: [0, 0, 0, 0], rot: 0, flip_h: false, flip_v: false, opacity: 1, source: "auto", equation: spec };
    store.update("Equation", (doc) => { doc.assets[res.id] = res.asset; doc.pages[0].items.push(pic); }, { select: ["eq1"] });
    await settle();
    centreOn(300, 200, 2.4);
    inspector.render();
    document.getElementById("itab-picture")?.click();
    return finish();
  }
  if (scene === "symbols") {
    // A cell drawn once as a symbol, used at three sizes; the biggest selected, with its tab
    const cellPart = (id, geom, frame, fill, stroke) => ({ id, type: "shape", geom, frame, rot: 0, flip_h: false, flip_v: false, fill: { color: fill },
      stroke: stroke ? { color: stroke, width: 1, dash: "solid", cap: "round", join: "round", opacity: 1 } : null });
    store.update("Cell", (doc) => doc.pages[0].items.push(cellPart("cellBody", "ellipse", [40, 300, 44, 30], "#cfe8ff", "#2b6cb0"),
      cellPart("cellNucleus", "ellipse", [55, 309, 14, 12], "#2b6cb0", null)), { select: ["cellBody", "cellNucleus"] });
    await app.run("makeSymbol");
    const first = store.selected()[0].id;
    for (const [x, k] of [[110, 1.6], [200, 0.7]]) {
      await app.run("duplicate");
      const id = store.selected()[0].id;
      store.update("Place", (doc) => { doc.pages[0].items.find((i) => i.id === id).frame = [x, 296, 44 * k, 30 * k]; });
    }
    store.select([store.items().find((i) => i.type === "symbol" && i.id !== first && i.frame[2] > 60).id]);
    await settle();
    centreOn(150, 320, 2.2);
    inspector.render();
    document.getElementById("itab-arrange")?.click();
    return finish();
  }
  if (scene === "gridlayout") {
    // The three plots in a grid layout, with its Arrange tab: columns and gaps
    store.select([a, b, c]);
    await app.run("gridLayout");
    await settle();
    inspector.render();
    document.getElementById("itab-arrange")?.click();
    return finish();
  }
  if (scene === "arrange") {
    store.select([a, b]);
    document.getElementById("rtab-arrange").click();
    return finish();
  }
  if (scene === "distances") {
    // Plot a selected, Option held and the pointer on plot b: the gap between them
    store.select([a]);
    await settle();
    const fb = fr(b);
    canvas.hoverAt = [fb[0] + fb[2] / 2, fb[1] + fb[3] / 2];
    canvas.setMeasureKey(true);
    return finish();
  }
  if (scene === "group") {
    // The top two plots selected and the bar chart right-clicked, the pointer on Group
    store.select([a, b]);
    await settle();
    const at = screenOf(fr(b)[0] + fr(b)[2] * 0.3, fr(b)[1] + fr(b)[3] * 0.35);
    setTimeout(async () => {
      canvas.stage.dispatchEvent(new MouseEvent("contextmenu", { clientX: at[0], clientY: at[1], bubbles: true, cancelable: true, button: 2 }));
      // (the menu opens once the clipboard has been looked at)
      for (let t = 0; t < 50 && !document.querySelector(".context-menu"); t++) await new Promise((r) => setTimeout(r, 20));
      [...document.querySelectorAll(".context-menu .menu-item")].find((m) => m.textContent.startsWith("Group"))?.focus();
    }, 200);
    return finish();
  }

  if (scene === "brackets") {
    // Brackets over the bar chart's gene1 and gene3 pairs, and gene1 to gene2, stacked in levels
    const f = fr(b), bx = (u) => f[0] + f[2] * u, top = f[1] + f[3] * 0.17;
    const bracket = (id, u0, u1, label) => ({ id, type: "bracket", label, size: 6, bold: false,
      stroke: { color: "#000000", width: 0.75, dash: "solid", cap: "round", join: "miter", opacity: 1 },
      rot: 0, dir: "up", tick: 4, frame: [bx(u0), top - 13, bx(u1) - bx(u0), 13] });
    store.update("Brackets", (doc) => doc.pages[0].items.push(bracket("k1", 0.19, 0.31, "***"), bracket("k3", 0.66, 0.78, "**"),
      bracket("k12", 0.24, 0.52, "ns")), { select: ["k1", "k3", "k12"] });
    await app.run("stackBrackets");
    centreOn(f[0] + f[2] / 2, f[1] + f[3] * 0.3, 2.2);
    store.select(["k12"]);
    inspector.render();
    document.getElementById("itab-bracket")?.click();
    return finish();
  }
  if (scene === "zoominset") {
    // The dose-response plot's steep part boxed and shown enlarged beside it
    const f = fr(c);
    store.update("Narrower", (doc) => { const it = doc.pages[0].items.find((i) => i.id === c); it.frame[2] *= 0.6; it.frame[3] *= 0.6; });
    const g = fr(c);
    app.prefs.callout_looks = {};
    app.addCallout({ kind: "zoombox", from: { on: [c], at: { k: "box", b: [0.42, 0.25, 0.62, 0.7] } }, to: { frame: [g[0] + g[2] + 12, g[1], g[2] * 0.6, g[3] * 1.35] }, copy: true });
    app.prefs.callout_looks = {};
    await settle();
    void f;
    return finish();
  }
  if (scene === "zoomshapes") {
    // The dose-response plot's steep part circled and shown enlarged in a round inset, zoomed in
    store.update("Narrower", (doc) => { const it = doc.pages[0].items.find((i) => i.id === c); it.frame[2] *= 0.6; it.frame[3] *= 0.6; });
    const g = fr(c), d = g[3] * 0.38;
    app.prefs.callout_looks = {};
    app.addCallout({ kind: "zoomcircle", from: { on: [c], at: { k: "oval", b: [0.56 - d / 2 / g[2], 0.45 - d / 2 / g[3], 0.56 + d / 2 / g[2], 0.45 + d / 2 / g[3]] } }, to: { frame: [g[0] + g[2] + 12, g[1], d * 3, d * 3] }, copy: true });
    app.prefs.callout_looks = {};
    const inset = store.selected()[0].callout.to.frame;
    store.select([]);
    centreOn((g[0] + inset[0] + inset[2]) / 2, (Math.min(g[1], inset[1]) + Math.max(g[1] + g[3], inset[1] + inset[3])) / 2, 1.6);
    await settle();
    await new Promise((r) => setTimeout(r, 1000));   // the clip comes from the engine
    return finish();
  }
  if (scene === "cropshape") {
    // The bar chart cropped to a rounded rectangle, with its Picture tab
    store.update("Crop to shape", (doc) => { doc.pages[0].items.find((i) => i.id === b).mask = { geom: "roundRect", adj: { adj: 0.3 } }; },
      { select: [b] });
    inspector.render();
    document.getElementById("itab-picture")?.click();
    await settle();
    await new Promise((r) => setTimeout(r, 400));   // the clip comes from the engine
    return finish();
  }
  if (scene === "isolation") {
    // The top two plots grouped, then edited inside: the bar chart picked on its own, the rest faded
    store.select([a, b]);
    await app.run("group");
    canvas.enterGroup(store.selection[0]);
    store.select([b]);
    return finish();
  }

  // Step 4: panel labels a, b, c, each staying with its plot as the Label tool leaves them
  store.update("Labels", (doc) => doc.pages[0].items.push({ ...label("la", "a", 4, 4), attach: { to: a } },
    { ...label("lb", "b", 217, 4), attach: { to: b } }, { ...label("lc", "c", 4, 153), attach: { to: c } }), { select: [] });
  await settle();
  if (scene === "labels") return finish();
  if (scene === "textribbon") {
    // Label a selected: the Home tab's Text section shows its style, font, size and bold
    store.select(["la"]);
    await settle();
    return finish();
  }
  if (scene === "selectsame") {
    // Label a right-clicked, Select same open beside its menu, on Font size: it would pick all three labels
    store.select(["la"]);
    await settle();
    const fa = store.item("la").frame, at = screenOf(fa[0] + fa[2] / 2, fa[1] + fa[3] / 2);
    setTimeout(async () => {
      canvas.stage.dispatchEvent(new MouseEvent("contextmenu", { clientX: at[0], clientY: at[1], bubbles: true, cancelable: true, button: 2 }));
      for (let t = 0; t < 50 && !document.querySelector(".context-menu"); t++) await wait(20);
      [...document.querySelectorAll(".context-menu .menu-item")].find((m) => m.textContent.startsWith("Select same"))?.click();
      [...document.querySelectorAll(".context-menu.submenu .menu-item")].find((m) => m.textContent.startsWith("Font size"))?.focus();
    }, 200);
    return finish();
  }
  if (scene === "attached") {
    // Label b moved a little way off its plot and selected: the plot dashed, the line to the
    // corner it keeps, and its Arrange tab; zoomed in on the corner
    const fb = fr(b);
    store.update("Label b off its plot", (doc) => {
      const lb = doc.pages[0].items.find((i) => i.id === "lb");
      lb.frame = [fb[0] - 9, fb[1] - 4, lb.frame[2], lb.frame[3]];
    }, { select: ["lb"] });
    await settle();
    canvas.setZoom(3, ...canvas.toScreen(fb[0], fb[1]));
    inspector.render();
    document.getElementById("itab-arrange")?.click();
    return finish();
  }

  if (scene === "objects") {
    // The Objects list: the top two plots grouped and the group opened; label c on its way into
    // the group, between the plots, the rows sliding apart to make room for it
    store.select([a, b]);
    await app.run("group");
    store.select([]);
    const g = store.items().find((i) => i.type === "group");
    document.getElementById(`layer-opt-${g.id}`).querySelector(".twisty").click();
    await settle();
    const list = document.querySelector(".layer-list"), from = document.getElementById("layer-opt-lc").getBoundingClientRect();
    const at = [from.left + from.width / 2, from.top + from.height / 2], move = (y) => list.dispatchEvent(new PointerEvent("pointermove",
      { clientX: at[0], clientY: y, bubbles: true, button: 0, buttons: 1, pointerId: 1, pointerType: "mouse" }));
    document.getElementById("layer-opt-lc").dispatchEvent(new PointerEvent("pointerdown", { clientX: at[0], clientY: at[1], bubbles: true,
      button: 0, buttons: 1, pointerId: 1, pointerType: "mouse" }));
    // The rows where they slide to, for the picture (headless Chrome doesn't run the sliding)
    document.head.append(Object.assign(document.createElement("style"), { textContent: ".layer-list li { transition: none !important; }" }));
    move(at[1] + 6);
    const to = list.getBoundingClientRect().top + document.getElementById(`layer-opt-${a}`).offsetTop + from.height / 2;
    for (let k = 1; k <= 6; k++) { move(at[1] + 6 + ((to - at[1] - 6) * k) / 6); await wait(20); }
    return finish();
  }

  // Step 5: a note with an arrow attached to it, pointing at the curve where it crosses 50% (at
  // 1.5 µM: x 261.7, y 206.7 on the page, from the plot's scales), stopping 4 pt short
  store.update("Note", (doc) => {
    doc.pages[0].items.push({ ...label("note", "Half the cells survive at 1.5 µM", 330, 173), text: {
      paragraphs: [{ align: "l", runs: [{ t: "Half the cells survive at 1.5 µM", font: "Helvetica", size: 6, bold: false, italic: false,
        color: "#000000" }] }], insets: [0, 0, 0, 0], wrap: false, anchor: "t", autofit: "shape" } });
  });
  await settle();
  store.update("Arrow", (doc) => doc.pages[0].items.push({ id: "arrow", type: "line", points: [[328, 177], [265.3, 205.1]],
    stroke: { color: "#000000", width: 0.75, dash: "solid", cap: "round", join: "round", opacity: 1 }, arrow_start: null,
    arrow_end: { type: "triangle", w: "med", len: "med" }, start_link: { item: "note", site: "m3" } }), { select: [] });
  await settle();
  // Step 6: the page's height fitted to the figure (a journal page keeps its column width)
  await app.run("fitPage");
  await settle();
  canvas.fit();
  await settle();
  if (scene === "objectstyles") {
    // A style made from the arrow, then the arrow made thicker by hand: its Style tab says it
    // differs, with Clear changes and Update the style to match
    store.update("Arrow style", (doc) => {
      const arrow = doc.pages[0].items.find((i) => i.id === "arrow");
      doc.object_styles = [{ id: "os1", name: "Callout arrow", ...lookOf(arrow) }];
      arrow.object_style = "os1";
      arrow.stroke = { ...arrow.stroke, width: (arrow.stroke.width || 1) * 1.5 };
    }, { select: ["arrow"] });
    inspector.render();
    document.getElementById("itab-style")?.click();
    return finish();
  }
  if (scene === "styleaspects") {
    // New style from the arrow: its tick boxes, with the line colour unticked so the style leaves
    // each arrow its own colour
    store.select(["arrow"]);
    inspector.render();
    document.getElementById("itab-style")?.click();
    setTimeout(async () => {
      app.newObjectStyle();
      for (let i = 0; i < 40 && !document.querySelector("dialog.os-aspects-dialog[open]"); i++) await wait(50);
      const dlg = document.querySelector("dialog.os-aspects-dialog[open]");
      dlg.querySelector("input[type=text]").value = "Callout arrow";
      const colour = dlg.querySelector("[data-aspect=line_color]");
      colour.checked = false;
      colour.dispatchEvent(new Event("change"));
    }, 200);
    return finish();
  }
  if (scene === "styleslist") {
    // The Object styles dialog: three styles, each with labels of what it sets
    store.update("Styles", (doc) => {
      const arrow = doc.pages[0].items.find((i) => i.id === "arrow");
      const box = { type: "shape", geom: "rect", stroke: { color: "#d55e00", width: 1, dash: "solid", cap: "round", join: "round", opacity: 1 },
        fill: { color: "#fbe3d6", opacity: 1 }, outline: null };
      doc.object_styles = [{ id: "os1", name: "Callout arrow", ...lookOf(arrow) },
        { id: "os2", name: "Thick dashed line", ...lookOf({ ...arrow, stroke: { ...arrow.stroke, width: 2, dash: "dash" } }),
          aspects: ["line_width", "line_dash", "line_cap"] },
        { id: "os3", name: "Highlight box", ...lookOf(box), aspects: ["fill_color", "fill_opacity", "line_color"] }];
      arrow.object_style = "os1";
    }, { select: [] });
    setTimeout(() => app.run("objectStyles"), 200);
    return finish();
  }
  if (scene === "picturemenu") {
    // The arrow's End arrowhead list open: a picture of every arrowhead beside its name
    store.select(["arrow"]);
    inspector.render();
    document.getElementById("itab-style")?.click();
    inspector.render();
    setTimeout(() => {
      const l = [...document.querySelectorAll("#inspector label")].find((x) => x.textContent === "End");
      const b = l && document.getElementById(l.htmlFor);
      b?.scrollIntoView({ block: "center" });
      b?.click();
    }, 200);
    return finish();
  }
  if (scene === "annotated" || scene === "style") {
    store.select(["arrow"]);
    inspector.render();   // the panel draws on the next frame otherwise, after the tab is clicked
    document.getElementById(scene === "style" ? "itab-style" : "itab-arrange")?.click();
    return finish();
  }
  if (scene === "swatches") {
    // The Okabe-Ito palette added, the arrow's line linked to its vermillion, and the Swatches dialog
    app.addPalette(PALETTES[0].colours, PALETTES[0].name);
    const sw = store.doc.swatches.find((x) => x.name === "Vermillion");
    store.update("Swatch", (doc) => {
      const a = doc.pages[0].items.find((i) => i.id === "arrow");
      a.stroke = { ...a.stroke, color: sw.color, swatch: sw.id };
    }, { select: ["arrow"] });
    setTimeout(() => app.run("swatches"), 200);
    return finish();
  }
  if (scene === "colourvision") { setTimeout(() => app.run("compareVision"), 200); return finish(); }
  if (scene === "search") {
    // Command search with "align" typed
    setTimeout(() => {
      app.run("commandSearch");
      const input = document.querySelector("dialog.command-search input");
      input.value = "align";
      input.dispatchEvent(new Event("input"));
    }, 200);
    return finish();
  }
  if (scene === "slides") {
    // Opening a deck of the example plots (tools/doc_shots.py makes it): the slide picker, with
    // slides 2 and 3 chosen
    setTimeout(async () => {
      app.open(params.get("deck"));
      for (let i = 0; i < 200 && !document.querySelector("dialog.picker-dialog[open]"); i++) await wait(50);
      const cards = [...document.querySelectorAll(".slide-grid li")];
      cards[1]?.click();
      cards[2]?.dispatchEvent(new MouseEvent("click", { bubbles: true, shiftKey: true }));
    }, 200);
    return finish();
  }
  if (scene === "export") { setTimeout(() => app.run("export"), 200); return finish(); }
  if (scene === "themes") {
    // Settings, scrolled to the theme gallery, on the default: Match the system, Light by day, Dark at night
    await app.savePrefs({ theme: "system", theme_day: "light", theme_night: "dark" });
    setTimeout(() => {
      app.run("preferences");
      setTimeout(() => document.querySelector(".theme-gallery")?.closest("fieldset")?.scrollIntoView({ block: "start" }), 100);
    }, 200);
    return finish();
  }
  if (scene === "check") { setTimeout(() => app.run("preflight"), 200); return finish(); }
  if (scene === "report") { setTimeout(() => app.run("figureReport"), 200); return finish(); }
  if (scene === "shapes") { setTimeout(() => document.getElementById("shapes-button").click(), 200); return finish(); }
  if (scene === "guides") {
    await app.savePrefs({ show_grid: true });
    store.update("Guides", (doc) => { doc.pages[0].guides = { x: [14, 227], y: [14, 163] }; });
    document.getElementById("rtab-view").click();
    return finish();
  }
  if (scene === "result" && out) {
    // The finished figure as exported, for the tutorial's last step
    await rpc("export", store.doc, { base: `${out}/tutorial-result`, formats: ["png"], dpi: 220, transparent: false, pages: [0], doc_path: null });
  }
  return finish();
}

async function finish() {
  await settle();
  document.body.dataset.docshot = "ready";
  console.log("DOCSHOT READY");
}
