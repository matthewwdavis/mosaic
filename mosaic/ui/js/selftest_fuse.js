// The self-test's Fuse outlines part (selftest.js: ?only=fuse, and in the whole run): lines, arrows
// and shapes drawn as one merged outline by a switch in the properties (fuse.js, fuse.py), staying
// objects of their own; switched off, they overlap again.
// h: the self-test's helpers {check, until, wait, settle, out, drag, pointer, key, screenOf}
import { rpc } from "./api.js";
import { canvas, findDeep, turnMiddle, turnedFrame } from "./canvas.js";
import { inspector } from "./inspector.js";
import { fusedId, roundOf } from "./fuse.js";
import { store } from "./store.js";
import { itemsBBox } from "./util.js";
import { tipOf } from "../../labapp/tips.js";

const stroke = (width, color = "#000000") => ({ color, width, dash: "solid", cap: "flat", join: "miter", opacity: 1 });
const rect = (id, x, y, w, h, extra = {}) => ({ id, type: "shape", geom: "rect", frame: [x, y, w, h], rot: 0, flip_h: false, flip_v: false,
  fill: { color: "#ffd700", opacity: 1 }, stroke: stroke(1), ...extra });
const line = (id, points, width = 6, extra = {}) => ({ id, type: "line", points, arrow_start: null, arrow_end: null, stroke: stroke(width), ...extra });
const words = (t) => ({ paragraphs: [{ align: "ctr", runs: [{ t, font: "Helvetica", size: 8, bold: false, italic: false, color: "#000000" }] }],
  insets: [2, 1, 2, 1], wrap: true, anchor: "ctr", autofit: "none" });

export async function fuseChecks(app, h) {
  const { until, settle, out, drag, pointer, screenOf } = h;
  const check = (ok, name, detail = "") => h.check(ok, name, String(detail).replace(/"/g, "'"));
  const near = (a, b, tol = 0.05) => Math.abs(a - b) < tol;
  const it = (id) => findDeep(store.items(), id);
  const box = () => { inspector.render(); return document.querySelector("#inspector .fuse-strip input[type=checkbox]"); };
  const one = (g) => canvas.els.get(fusedId(g))?.g;   // (the merged outline as drawn)
  const shown = (id) => [...canvas.els.get(id).g.children].filter((c) => getComputedStyle(c).display !== "none").map((c) => c.tagName);
  const start = async () => {
    store.setDoc(await rpc("new_document"));
    canvas.fit();
    store.update("Objects", (doc) => doc.pages[store.pageIndex].items.push(
      line("fuL", [[60, 120], [130, 120]]), line("fuA", [[160, 120], [260, 120]], 6, { arrow_end: { type: "triangle", w: "med", len: "med" } }),
      rect("fuB", 110, 95, 70, 50, { text: words("Gene") }), rect("fuFar", 60, 300, 40, 30),
      rect("fuT", 200, 300, 60, 20, { textbox: true, fill: null, stroke: null, text: words("Note") })), { select: [] });
    await settle();
  };
  await start();

  // 1. Nothing to switch for one object, or for one shape and a text box
  store.select(["fuB"]);
  const lone = box();
  store.select(["fuFar", "fuT"]);
  check(!lone && !box(), "one shape, or a shape and a text box, have no Fuse outlines switch");

  // 2. Several lines, arrows and shapes: the switch is in the properties, above the tabs, off
  store.select(["fuL", "fuA", "fuB"]);
  const sw = box();
  check(sw && !sw.checked && !sw.indeterminate && sw.closest(".insp-head") && sw.getBoundingClientRect().height > 0,
    "a line, an arrow and a shape selected together have a Fuse outlines switch above the tabs, off to start");
  const tip = tipOf(sw.closest(".field"));
  check(tip?.name === "Fuse outlines" && /top shape/.test(tip.desc) && /overlap again/.test(tip.desc), "its callout says what it does and whose look is used", JSON.stringify(tip));
  sw.click();
  await until(() => one(store.selected()[0] || { id: "" })?.firstChild);
  await settle();
  const g = store.selected()[0];
  check(g?.type === "group" && g.fuse === true && g.items.map((x) => x.id).join() === "fuL,fuA,fuB" && box()?.checked,
    "switched on, they're a group with its outlines fused, still three objects, the switch ticked", JSON.stringify(g?.items?.map((x) => x.id)));
  check(/fill and line of (“Gene”|Rectangle)/.test(document.querySelector("#inspector .fuse-section .fuse-look")?.textContent || ""), "the properties name the object whose look it has",
    document.querySelector("#inspector .fuse-section .fuse-look")?.textContent);
  // 3. One outline is drawn, in the look of the one on top, where its objects were; their own drawings don't show, their text does
  const paths = [...one(g).querySelectorAll("path")];
  check(paths.length === 2 && new Set(paths.map((p) => p.getAttribute("d"))).size === 1 && (paths[0].getAttribute("d").match(/M/g) || []).length === 1
    && /#ffd700/.test(paths[0].getAttribute("style")) && /stroke-width:1;/.test(paths[1].getAttribute("style")),
  "they're drawn as one closed outline, in the top one's fill and line", paths.map((p) => p.outerHTML.slice(0, 200)).join(" "));
  check(!shown("fuL").length && !shown("fuA").length && shown("fuB").join() === "text", "their own drawings are hidden, but for the shape's text",
    `${shown("fuL")} | ${shown("fuA")} | ${shown("fuB")}`);
  check(canvas.els.get(g.id).g.firstElementChild === one(g), "the outline is at the back of its group, under their text");
  const res = (await rpc("resolve", {}, [it(g.id)], [], []))[0];
  check(res.svg.includes(paths[0].getAttribute("d")), "it's the outline the exports draw");

  // 4. A click on it picks the group; the whole group moves without being drawn again
  store.select([]);
  const click = async (p, opts = {}) => { const at = screenOf(...p); pointer("pointerdown", at, opts); pointer("pointerup", at, opts); await settle(); };
  await click([90, 120]);
  check(store.selection.join() === g.id, "a click on the fused outline picks the group", store.selection.join());
  const d0 = one(g).querySelector("path").getAttribute("d");
  await drag([90, 120], [90, 180], { metaKey: true });
  check(near(it("fuB").frame[1], 155, 0.6) && one(g).querySelector("path").getAttribute("d") === d0 && /translate/.test(one(g).getAttribute("transform") || ""),
    "dragged, the group moves as one, its outline with it", `${it("fuB").frame} ${one(g).getAttribute("transform")}`);
  store.undo();
  await settle();

  // 5. Inside the group its objects are picked, moved and changed on their own, the outline following
  canvas.enterGroup(g.id);
  await settle();
  await click([75, 120]);
  check(store.selection.join() === "fuL" && box()?.checked, "inside the group a click picks one of its objects, and the group's switch is there", store.selection.join());
  const width = () => one(g).getBBox().x;
  const x0 = width(), a = screenOf(75, 120), b = screenOf(75, 135);
  pointer("pointerdown", a, { metaKey: true });
  for (let i = 1; i <= 6; i++) pointer("pointermove", [a[0], a[1] + ((b[1] - a[1]) * i) / 6], { metaKey: true });
  const during = await until(() => one(g).querySelector("path").getAttribute("d") !== d0, 3000), dMid = one(g).querySelector("path").getAttribute("d");
  pointer("pointerup", b, { metaKey: true });
  await settle();
  check(during && near(it("fuL").points[0][1], 135, 0.6) && near(width(), x0, 0.2) && (dMid.match(/M/g) || []).length === 1,
    "the outline follows an object while it's dragged", `${it("fuL").points} ${x0} ${width()}`);
  store.undo();
  await settle();
  check(one(g).querySelector("path").getAttribute("d") === d0, "and is back after undo");
  store.select(["fuB"]);
  inspector.edit("Fill colour", (x) => { x.fill.color = "#009e73"; });
  await settle();
  check(/#009e73/.test(one(g).querySelector("path").getAttribute("style")), "changing the top one's fill changes the outline's");
  store.undo();
  await settle();
  // A line on top leaves the look to the shape, one with an outline too (it filled a box with its
  // colour: a callout's lines, 21 Dec 2026). A shape with no fill stays open: a click inside goes through,
  // and the lines on it stay solid, in its line's colour (they came out hollow, 22 Dec 2026)
  const parts = () => findDeep(store.doc.pages[store.pageIndex].items, g.id).items;
  const colour = () => one(g).querySelector("path").getAttribute("style");
  store.update("Line on top", () => { const items = parts(), i = items.findIndex((x) => x.id === "fuB"); items.unshift(...items.splice(i, 1)); });
  store.select([]);
  await settle();
  const plain = colour();
  store.update("Outlined line", () => { parts()[0].fill = null; parts()[2].outline = { color: "#0072b2", width: 1 }; });
  await settle();
  const outlined = colour(), open = one(g).querySelectorAll("path").length;
  store.select(["fuL"]);
  box();   // (the panel as it is now)
  const says = document.querySelector("#inspector .fuse-section .fuse-look")?.textContent || "";
  store.select([]);
  await click([122, 107]);
  check(/fill:#ffd700/.test(plain) && /fill:#000000/.test(outlined) && /stroke:none|^(?!.*stroke:)/.test(outlined) && open === 1 && !store.selection.length,
    "a line on top leaves the look to the shape, an outlined one too; a shape with no fill stays open, a click inside going through, and lines on it are solid",
    `${plain} | ${outlined} | ${store.selection.join()}`);
  check(/Lines stay solid, in its line's colour/.test(says), "and the properties say so", says);
  store.undo();
  store.undo();
  await settle();
  store.exitGroup();
  await settle();

  // 6. Off and on again, and undo
  store.select([g.id]);
  box().click();
  await settle();
  check(it(g.id).fuse === undefined && it(g.id).items.length === 3 && !one(g) && shown("fuL").length && shown("fuB").includes("path"),
    "switched off, they overlap as they did, still grouped", `${JSON.stringify(it(g.id).fuse)} ${shown("fuL")}`);
  store.undo();
  await until(() => one(g)?.firstChild);
  check(it(g.id).fuse === true && box()?.checked && !shown("fuL").length, "undo fuses them again");
  store.redo();
  await settle();
  check(!one(g) && !box()?.checked && shown("fuL").length, "redo lets them overlap again");
  app.run("fuseOutlines");
  await until(() => one(g)?.firstChild);
  check(it(g.id).fuse === true, "the Fuse outlines command switches it too");
  const entry = app.objectMenu().find((x) => x && x.label === "Fuse outlines");
  check(entry && entry.checked && !entry.disabled, "and the right-click menu has it, ticked", JSON.stringify(entry));

  // 7. Copies are fused too, as groups of their own
  store.select([g.id]);
  app.run("duplicate");
  await settle();
  const copy = store.selected()[0];
  await until(() => one(copy)?.firstChild);
  check(copy.id !== g.id && copy.fuse === true && copy.items.every((x) => !g.items.some((y) => y.id === x.id)) && one(copy)?.querySelector("path"),
    "a duplicate is fused, with objects of its own");
  store.undo();
  await settle();
  check(!canvas.els.has(fusedId(copy)), "taking the duplicate away takes its outline away");

  // 8. Saved and opened again
  if (out) {
    const path = (await rpc("save_document", store.doc, `${out}/selftest-fused.mff`)).path, back = (await rpc("open_document", path)).doc;
    store.setDoc(back);
    canvas.fit();
    await until(() => one(g)?.firstChild);
    check(it(g.id)?.fuse === true && one(g).querySelector("path").getAttribute("d") === d0, "saved and opened again, it's fused as it was");
  }

  // 9. Ungrouped, each has its own look back
  store.select([g.id]);
  app.run("ungroup");
  await settle();
  check(store.selection.length === 3 && !canvas.els.has(fusedId(g)) && shown("fuL").length && shown("fuB").includes("path") && !box()?.checked,
    "ungrouped, they overlap again, each with its own look", store.selection.join());

  // 10. A group with only one object left to fuse draws no outline
  store.select(["fuL", "fuB"]);
  app.fuseOutlines(true);
  const two = store.selected()[0];
  await until(() => one(two)?.firstChild);
  store.update("Hide", (doc) => { findDeep(doc.pages[store.pageIndex].items, "fuL").hidden = true; });
  await settle();
  check(!one(two) && shown("fuB").includes("path"), "with only one object left showing, it has its own look");
  store.undo();
  await until(() => one(two)?.firstChild);
  check(!shown("fuB").includes("path"), "and the outline is back when the other shows again");
  store.select([]);
  await turnedChecks(app, h);
  await calloutChecks(app, h);
  await panelChecks(app, h);
  await roundShapeChecks(app, h);
  await pictureChecks(app, h);
  await dashChecks(app, h);
  await dashChangeChecks(app, h);
  await ownLookChecks(app, h);
}

// Keep each line's dashes: a dashed box joined to a solid frame by lines (a hand-made zoom callout) keeps its dashes
// in the fused outline, on to start as they're dashed differently; unticked, the outline is the frame's line all round
async function dashChecks(app, h) {
  const { until, settle } = h;
  const check = (ok, name, detail = "") => h.check(ok, name, String(detail).replace(/"/g, "'"));
  const J = JSON.stringify, white = { color: "#ffffff", width: 0.75, dash: "solid", cap: "round", join: "miter", opacity: 1 }, edge = { color: "#000000", width: 0.5 };
  store.setDoc(await rpc("new_document"));
  canvas.fit();
  store.update("Objects", (doc) => doc.pages[store.pageIndex].items.push(
    rect("fdS", 60, 80, 30, 28, { geom: "roundRect", fill: null, stroke: { ...white, dash: "dash", dash_spacing: 0.7 }, outline: edge }),
    rect("fdB", 130, 20, 180, 120, { geom: "roundRect", fill: null, stroke: white, outline: edge }),
    line("fdL1", [[90, 80], [131, 26]], 0.75, { stroke: white, outline: edge }), line("fdL2", [[90, 108], [131, 134]], 0.75, { stroke: white, outline: edge })),
  { select: ["fdS", "fdB", "fdL1", "fdL2"] });
  await settle();
  app.fuseOutlines(true);
  const g = store.selected()[0], drawing = () => canvas.els.get(fusedId(g))?.g;
  await until(() => drawing()?.firstChild);
  await settle();
  inspector.render();
  const keep = () => [...document.querySelectorAll("#inspector .fuse-section .field")].find((f) => f.textContent.includes("Keep each line's dashes"))?.querySelector("input");
  check(g.fuse_dashes === true && keep()?.checked, "fused, a dashed box and a solid frame keep each line's dashes, ticked to start", J([g.fuse_dashes, !!keep()]));
  const res = async () => (await rpc("resolve", {}, [canvas.fusedNow(it(g.id))], [], []))[0].svg;
  const islands = (svg) => (svg.match(/M/g) || []).length;
  const kept = await res();
  check([...drawing().querySelectorAll("path")].every((p) => kept.includes(p.getAttribute("d"))), "it's the outline the engine draws");
  keep().click();
  await until(() => it(g.id).fuse_dashes === false);
  await settle();
  const one = await res();
  check(it(g.id).fuse_dashes === false && islands(one) < islands(kept), "unticked, the outline is one line all round, and stays unticked", J([it(g.id).fuse_dashes, islands(one), islands(kept)]));
  store.undo();
  await settle();
  check(it(g.id).fuse_dashes === true, "undone, it keeps them again");
  // How they're laid out: as they were, or spaced to where the lines join
  inspector.render();
  const layout = () => [...document.querySelectorAll("#inspector .fuse-section .field")].find((f) => f.querySelector("label")?.textContent === "Dashes")?.querySelector("select");
  check(layout()?.value === "true" && [...layout().options].map((o) => o.textContent).join() === "As they were,Spaced to the joins", "Dashes: As they were, to start", J([layout()?.value]));
  layout().value = "joins";
  layout().dispatchEvent(new Event("change"));
  await until(() => it(g.id).fuse_dashes === "joins");
  await settle();
  const spaced = await res();
  check(it(g.id).fuse_dashes === "joins" && spaced !== kept && [...drawing().querySelectorAll("path")].every((p) => spaced.includes(p.getAttribute("d"))),
    "Spaced to the joins lays the small box's dashes out again, as the engine draws them", it(g.id).fuse_dashes);
  store.undo();
  await settle();
  check(it(g.id).fuse_dashes === true, "undone, they're as they were");
  await leaveOutChecks(app, h, g, res);
  await rightSideChecks(app, h);
  store.select([]);
  function it(id) { return findDeep(store.items(), id); }
}

// A hand-built zoom callout's small dashed box fused, as on the page, with one of its connectors and with both: the
// canvas draws all its right side's dashes, between where the connectors leave it (a report of that side going)
async function rightSideChecks(app, h) {
  const { until, settle } = h;
  const check = (ok, name, detail = "") => h.check(ok, name, String(detail).replace(/"/g, "'"));
  const white = { color: "#ffffff", width: 0.75, dash: "solid", cap: "round", join: "miter", opacity: 1 }, edge = { color: "#000000", width: 0.5 };
  const seen = [];
  for (const ids of [["zsS", "zsA"], ["zsS", "zsA", "zsB"]]) {
    store.setDoc(await rpc("new_document"));
    canvas.fit();
    store.update("Objects", (doc) => doc.pages[store.pageIndex].items.push(
      rect("zsS", 159.62, 27.99, 7.49, 7.18, { geom: "roundRect", fill: null, stroke: { ...white, dash: "dash", dash_spacing: 0.7 }, outline: edge }),
      rect("zsF", 175.71, 2.66, 93.98, 54.71, { geom: "roundRect", fill: null, stroke: white, outline: edge }),
      line("zsA", [[167.11, 27.99], [176.01, 5.23]], 0.75, { stroke: white, outline: edge }), line("zsB", [[167.11, 35.66], [176.18, 55.22]], 0.75, { stroke: white, outline: edge })),
    { select: ids });
    await settle();
    app.fuseOutlines(true);
    const g = store.selected()[0], drawing = () => canvas.els.get(fusedId(g))?.g;
    await until(() => drawing()?.querySelector("path"));
    await settle();
    const fills = [...drawing().querySelectorAll("path")].filter((p) => /fill:\s*#ffffff/i.test(p.getAttribute("style") || "") || (p.getAttribute("fill") || "").toLowerCase() === "#ffffff");
    let on = 0, n = 0;
    for (let y = 28.6; y <= 34.6 + 1e-9; y += 0.1, n++) if (fills.some((p) => p.isPointInFill(new DOMPoint(167.11, y)))) on++;
    seen.push([ids.length - 1, g.fuse_dashes, Math.round((100 * on) / n) / 100]);
  }
  check(seen.every(([, kept, part]) => kept === true && part > 0.5 && part < 0.9), "a zoom callout's small dashed box fused with one connector or both: its right side's dashes are all drawn", JSON.stringify(seen));
  await fillChecks(app, h);
  await flareChecks(app, h);
}

// The same zoom callout as a group of it was saved, with an area fill first (the wedge between the small box's right
// side, the connectors and the big box's left side), the connectors linked to the small box's corners: fused with each
// line's dashes kept, as they were or spaced to the joins, the canvas draws the small box's right side, each dash in
// its black outline on both sides, over the fill (a report of that side and its corners going where the fill starts),
// and the big box's left side between the connectors: an area fill takes no line away. Open between the lines on the
// big box leaves that out, the fill as it was
async function fillChecks(app, h) {
  const { until, settle } = h;
  const check = (ok, name, detail = "") => h.check(ok, name, String(detail).replace(/"/g, "'"));
  const white = { color: "#ffffff", width: 0.75, dash: "solid", cap: "round", join: "miter", opacity: 1 }, edge = { color: "#000000", width: 0.5, opacity: 1 };
  const rr = (id, frame, adj, extra = {}) => rect(id, ...frame, { geom: "roundRect", adj: { adj }, fill: null, stroke: white, outline: edge, ...extra });
  const grey = { color: "#d1d1d1", opacity: 1, gradient: { type: "linear", angle: 0, scaled: false,
    stops: [{ pos: 0.2, color: "#d1d1d1", opacity: 0.75 }, { pos: 1, color: "#ffffff", opacity: 1 }] } };
  const x = 159.62075718613787 + 7.493364447440438, seen = [];
  const paint = (p) => ((p.getAttribute("fill") || "") + " " + (p.getAttribute("style") || "")).toLowerCase();
  for (const kept of ["joins", true]) {
    store.setDoc(await rpc("new_document"));
    canvas.fit();
    const items = [
      { id: "zfF", type: "shape", geom: "region", region: { items: ["zfS", "zfB", "zfC1", "zfC2"], seed: [0.107128827, 0.528429664] },
        frame: [166.7987, 5.232, 9.2111, 49.5315], rot: 0, stroke: null, fill: grey },
      rr("zfB", [175.71150611839147, 2.663307086614175, 93.98273117480184, 54.71464774572415], 0.075),
      rr("zfS", [159.62075718613787, 27.986315501435488, 7.493364447440438, 7.179668991988846], 0.15, { stroke: { ...white, dash: "dash", dash_spacing: 0.7 } }),
      line("zfC2", [[166.7986901794165, 34.85055303926252], [176.00905739894165, 54.7996527946858]], 0.75, { stroke: white, outline: edge, start_link: { item: "zfS", site: "c2" } }),
      line("zfC1", [[166.7986901794165, 28.3017469555973], [176.00844801236852, 5.232014809959548]], 0.75, { stroke: white, outline: edge, start_link: { item: "zfS", site: "c1" } })];
    store.update("Zoom", (doc) => doc.pages[store.pageIndex].items.push({ id: "zfG", type: "group", name: "", fuse: true, fuse_dashes: kept, items }), { select: ["zfG"] });
    await settle();
    const g = findDeep(store.items(), "zfG"), drawing = () => canvas.els.get(fusedId(g))?.g;
    await until(() => drawing()?.querySelector("path"));
    await settle();
    const all = [...drawing().querySelectorAll("path")], whites = all.filter((p) => /#ffffff/.test(paint(p))), blacks = all.filter((p) => /#000000/.test(paint(p)));
    const fill = all.findIndex((p) => /url\(/.test(paint(p)));
    const at = (list, px, py) => list.some((p) => p.isPointInFill(new DOMPoint(px, py)));
    let on = 0, n = 0, banded = 0;
    for (let y = 28.9; y <= 34.2 + 1e-9; y += 0.05, n++) {
      if (!at(whites, x, y)) continue;
      on++;
      if (at(blacks, x - 0.62, y) && at(blacks, x + 0.62, y)) banded++;
    }
    const svg = (await rpc("resolve", {}, [canvas.fusedNow(g)], [], []))[0].svg;
    const left = at(whites, 175.7115, 30), area = all[fill]?.getAttribute("d");
    const base = { kept, part: Math.round((100 * on) / n) / 100, banded: on ? Math.round((100 * banded) / on) / 100 : 0, fill,
      under: fill >= 0 && fill < all.indexOf(whites[0]), filled: fill >= 0 && all[fill].isPointInFill(new DOMPoint(x + 2, 31.5)),
      engine: all.every((p) => svg.includes(p.getAttribute("d"))), left };
    // Open between the lines on the big box, from the panel
    const opener = openerOf("zfB");
    await until(() => opener());
    opener()?.click();
    await until(() => findDeep(store.items(), "zfG").fuse_hide);
    await settle();
    const now = [...drawing().querySelectorAll("path")], lit = now.filter((p) => /#ffffff/.test(paint(p)));
    const opened = { hide: JSON.stringify(findDeep(store.items(), "zfG").fuse_hide), left: lit.some((p) => p.isPointInFill(new DOMPoint(175.7115, 30))),
      area: now.find((p) => /url\(/.test(paint(p)))?.getAttribute("d") === area };
    seen.push({ ...base, opened });
  }
  check(seen.every((v) => v.part > 0.4 && v.part < 0.95 && v.banded === 1 && v.under && v.filled && v.engine && v.left),
    "a zoom callout with an area fill between its parts, fused with each line's dashes kept as they were or spaced to the joins: the small box's right side is drawn, each dash in its black outline, and the big box's left side, over the fill",
    JSON.stringify(seen));
  check(seen.every((v) => v.opened.hide === JSON.stringify([["zfB", "zfC2", "zfC1"]]) && !v.opened.left && v.opened.area),
    "Open between the lines on its big box leaves out its left side between the connectors, the fill as it was", JSON.stringify(seen.map((v) => v.opened)));
  await circleChecks(app, h);
  await innerChecks(app, h);
}

// The fuse panel's Open between the lines tick for a member (the members come once the engine has said what can go)
function openerOf(id) {
  return () => {
    inspector.render();
    const member = document.querySelector(`#inspector .fuse-section .fuse-member[data-member="${id}"]`);
    return [...(member?.querySelectorAll(".field") || [])].find((f) => f.textContent.includes("Open between the lines"))?.querySelector("input");
  };
}

// A hand-built circle zoom callout with an area fill between its two circles and two lines: fused, the canvas draws the
// big circle's arc facing the fill (a report of it going); Open between the lines on the big circle leaves out that
// arc, and so does a click on it on the page
async function circleChecks(app, h) {
  const { until, settle, pointer } = h;
  const check = (ok, name, detail = "") => h.check(ok, name, String(detail).replace(/"/g, "'"));
  const J = JSON.stringify, black = { color: "#000000", width: 0.75, dash: "solid", cap: "round", join: "round", opacity: 1 };
  const grey = { color: "#d1d1d1", opacity: 1, gradient: { type: "linear", angle: 0, scaled: false,
    stops: [{ pos: 0.2, color: "#d1d1d1", opacity: 0.75 }, { pos: 1, color: "#ffffff", opacity: 1 }] } };
  const oval = (id, frame, rot = 0) => rect(id, ...frame, { geom: "ellipse", rot, fill: null, stroke: black });
  const paint = (p) => ((p.getAttribute("fill") || "") + " " + (p.getAttribute("style") || "")).toLowerCase();
  store.setDoc(await rpc("new_document"));
  canvas.fit();
  const items = [
    { id: "cfF", type: "shape", geom: "region", region: { items: ["cfS", "cfB", "cfL1", "cfL2"], seed: [0.307595381, 0.261219348] },
      frame: [54.5059, 171.3962, 25.9171, 28.4497], rot: 0, stroke: null, fill: grey },
    oval("cfS", [52.81764318082796, 170.76302749713514, 7.567191860869684, 7.567191860869697], 33.62712752892514),
    oval("cfB", [61.323213228742716, 182.88267669265815, 26.467034159328712, 26.46703415932875]),
    line("cfL1", [[58.69654098454147, 171.39617770916155], [80.42297441177865, 184.24037342756995]], 0.75, { stroke: black, start_link: { item: "cfS", site: "p6" } }),
    line("cfL2", [[54.50593723798411, 177.6970691459784], [61.84698670294978, 199.8458623209381]], 0.75, { stroke: black, start_link: { item: "cfS", site: "p2" } })];
  store.update("Circle", (doc) => doc.pages[store.pageIndex].items.push({ id: "cfG", type: "group", name: "", fuse: true, items }), { select: ["cfG"] });
  await settle();
  const g = () => findDeep(store.items(), "cfG"), drawing = () => canvas.els.get(fusedId(g()))?.g;
  await until(() => drawing()?.querySelector("path"));
  await settle();
  // (the big circle's arc facing the small one, midway between where the lines meet it)
  const facing = [74.55673 - 13.233517 * 0.639718, 196.116194 - 13.233517 * 0.768600];
  const inked = () => [...drawing().querySelectorAll("path")].filter((p) => /#000000/.test(paint(p))).some((p) => p.isPointInFill(new DOMPoint(...facing)));
  const area = () => [...drawing().querySelectorAll("path")].find((p) => /url\(/.test(paint(p)))?.getAttribute("d");
  const was = area();
  check(inked() && !!was, "a circle callout with an area fill, fused: the big circle's arc facing the fill is drawn, the fill under it", J(facing));
  const opener = openerOf("cfB");
  await until(() => opener());
  opener()?.click();
  await until(() => g().fuse_hide);
  await settle();
  check(J(g().fuse_hide) === J([["cfB", "cfL2", "cfL1"]]) && !inked() && area() === was,
    "Open between the lines on the big circle leaves out that arc, between the two lines; the fill fills what it did", J(g().fuse_hide));
  store.undo();
  await settle();
  app.fuseCut();
  await until(() => canvas.overlay.querySelectorAll(".fuse-cut").length);
  const piece = canvas.fuseCutParts().find((p) => p.id === "cfB" && /^Part of the left side/.test(p.name));
  const pt = piece?.scr[Math.floor(piece.scr.length / 2)], r = canvas.stage.getBoundingClientRect();
  if (pt) { pointer("pointerdown", [pt[0] + r.left, pt[1] + r.top]); pointer("pointerup", [pt[0] + r.left, pt[1] + r.top]); }
  await until(() => g().fuse_hide);
  check(piece && g().fuse_hide?.length === 1 && g().fuse_hide[0][0] === "cfB", "and a click on its arc on the page leaves that piece out", J([piece?.name, g().fuse_hide]));
  canvas.endFuseCut();
  await settle();
}

// A hand-built callout opening a box's left end into a bracket: an empty dashed box, two dashed connectors from its top
// and bottom sides in to a solid bracket inside its left end. Fused, the canvas draws the connectors and the bracket (a
// report of them going); Open between the lines on the box leaves out its left end, the connectors still drawn
async function innerChecks(app, h) {
  const { until, settle } = h;
  const check = (ok, name, detail = "") => h.check(ok, name, String(detail).replace(/"/g, "'"));
  const J = JSON.stringify, white = { color: "#ffffff", width: 0.75, dash: "dash", cap: "round", join: "miter", opacity: 1 }, edge = { color: "#000000", width: 0.5, opacity: 1 };
  const paint = (p) => ((p.getAttribute("fill") || "") + " " + (p.getAttribute("style") || "")).toLowerCase();
  store.setDoc(await rpc("new_document"));
  canvas.fit();
  const items = [
    rect("ibB", 319.4696850393701, 294.75, 187.0972440944882, 110.82700787401575, { geom: "roundRect", adj: { adj: 0.05239 }, fill: null, stroke: white, outline: edge }),
    line("ibC1", [[351.2553670841988, 294.75], [329.67952755905515, 319.616062992126]], 0.75, { stroke: white, outline: edge, start_link: { item: "ibB", site: "d5s", at: [0.169889, 0] } }),
    line("ibC2", [[351.25536709634025, 405.57700787401575], [329.42952755905515, 379.5111023622048]], 0.75, { stroke: white, outline: edge, start_link: { item: "ibB", site: "d84e", at: [0.169889, 1] } }),
    rect("ibK", 327.0195275590552, 319.616062992126, 2.16, 59.64503937007874, { geom: "rightBracket", fill: null, stroke: { ...white, dash: "solid" }, outline: edge })];
  store.update("Inner", (doc) => doc.pages[store.pageIndex].items.push({ id: "ibG", type: "group", name: "", fuse: true, fuse_dashes: true, items }), { select: ["ibG"] });
  await settle();
  const g = () => findDeep(store.items(), "ibG"), drawing = () => canvas.els.get(fusedId(g()))?.g;
  await until(() => drawing()?.querySelector("path"));
  await settle();
  const lit = (x, y) => [...drawing().querySelectorAll("path")].filter((p) => /#ffffff/.test(paint(p))).some((p) => p.isPointInFill(new DOMPoint(x, y)));
  const spine = () => [330, 340, 350, 360, 370].every((y) => lit(329.18, y));
  const dashes = () => { let on = 0; for (let f = 0.05; f < 0.95; f += 0.02) if (lit(351.2554 - 21.5758 * f, 294.75 + 24.8661 * f)) on++; return on; };
  check(spine() && dashes() > 8 && dashes() < 44, "an empty box fused with dashed connectors and a bracket inside it: the connectors (dashed) and the bracket are drawn", J([spine(), dashes()]));
  const opener = openerOf("ibB");
  await until(() => opener());
  opener()?.click();
  await until(() => g().fuse_hide);
  await settle();
  check(J(g().fuse_hide) === J([["ibB", "ibC2", "ibC1"]]) && !lit(319.47, 350.2) && spine() && dashes() > 8,
    "Open between the lines on the box leaves out its left end; the connectors and the bracket stay", J([g().fuse_hide, lit(319.47, 350.2), spine(), dashes()]));
}

// A hand-built flare callout: a fused group of a fused group of four lines (two ticks, two lines flaring out to the box's
// top corners) and a rounded box with words. The box's top can be left out by its Top button, by Open between the lines
// (the two flaring lines, from the nested group) and by a click on the page; its words stay as they were
async function flareChecks(app, h) {
  const { until, settle, pointer } = h;
  const check = (ok, name, detail = "") => h.check(ok, name, String(detail).replace(/"/g, "'"));
  const J = JSON.stringify, white = { color: "#ffffff", width: 0.75, dash: "solid", cap: "round", join: "miter", opacity: 1 }, edge = { color: "#000000", width: 0.5 };
  const ln = (id, points) => line(id, points, 0.75, { stroke: white, outline: edge });
  store.setDoc(await rpc("new_document"));
  canvas.fit();
  const inner = { id: "flIn", type: "group", name: "", fuse: true, items: [ln("flT1", [[265.2, 287.1], [265.2, 290.1]]), ln("flT2", [[309.2, 287.1], [309.2, 289.8]]),
    ln("flF1", [[265.2, 290.1], [4.7, 292.7]]), ln("flF2", [[309.3, 289.8], [505.5, 292.7]])] };
  const box = rect("flBox", 1.6, 292.6, 507.3, 114.9, { geom: "roundRect", fill: null, stroke: white, outline: edge, text: words("Words in the box") });
  store.update("Flare", (doc) => doc.pages[store.pageIndex].items.push({ id: "flG", type: "group", name: "", fuse: true, items: [inner, box] }), { select: ["flG"] });
  await settle();
  const it = (id) => findDeep(store.items(), id), panel = () => { inspector.render(); return document.querySelector("#inspector .fuse-section"); };
  const member = () => panel()?.querySelector('.fuse-member[data-member="flBox"]');
  const opener = () => [...(member()?.querySelectorAll(".field") || [])].find((f) => f.textContent.includes("Open between the lines"))?.querySelector("input");
  const side = (name) => [...(member()?.querySelectorAll(".fuse-sides button") || [])].find((b) => b.textContent.trim() === name);
  const wordsNow = () => canvas.els.get("flBox")?.g.querySelector("text, foreignObject")?.outerHTML || "";
  await until(() => member());
  const before = wordsNow();
  check(member() && side("Top") && opener() && !opener().checked, "a box in a fused group with a fused group of lines in it: its sides, and Open between the lines for the flare", panel()?.textContent);
  side("Top").click();
  await until(() => J(it("flG").fuse_hide) === J([["flBox", 1, 2]]));
  check(J(it("flG").fuse_hide) === J([["flBox", 1, 2]]), "Top leaves out its top side", J(it("flG").fuse_hide));
  store.undo();
  await settle();
  opener().click();
  await until(() => it("flG").fuse_hide);
  await settle();
  check(J(it("flG").fuse_hide) === J([["flBox", "flF1", "flF2"]]) && wordsNow() === before, "Open between the lines opens it between the two flaring lines; its words stay as they were", J(it("flG").fuse_hide));
  store.undo();
  await settle();
  app.fuseCut();
  await until(() => canvas.overlay.querySelectorAll(".fuse-cut").length);
  const top = canvas.fuseCutParts().find((p) => p.id === "flBox" && /^Top side/.test(p.name));
  const pt = top?.scr[Math.floor(top.scr.length / 2)], r = canvas.stage.getBoundingClientRect();
  if (pt) { pointer("pointerdown", [pt[0] + r.left, pt[1] + r.top]); pointer("pointerup", [pt[0] + r.left, pt[1] + r.top]); }
  await until(() => it("flG").fuse_hide);
  check(top && it("flG").fuse_hide?.length === 1 && it("flG").fuse_hide[0][0] === "flBox", "and a click on its top on the page leaves that out", J([top?.name, it("flG").fuse_hide]));
  canvas.endFuseCut();
  await settle();
}

// Leaving out parts of the fused line: the panel's Open between the lines and Sides drawn, Show all lines, and choosing
// the parts on the page (fusecut.js)
async function leaveOutChecks(app, h, g, res) {
  const { until, settle, pointer, key } = h;
  const check = (ok, name, detail = "") => h.check(ok, name, String(detail).replace(/"/g, "'"));
  const J = JSON.stringify, it = (id) => findDeep(store.items(), id), panel = () => { inspector.render(); return document.querySelector("#inspector .fuse-section"); };
  const member = (id) => panel()?.querySelector(`.fuse-member[data-member="${id}"]`);
  const opener = (id) => [...(member(id)?.querySelectorAll(".field") || [])].find((f) => f.textContent.includes("Open between the lines"))?.querySelector("input");
  const side = (id, name) => [...(member(id)?.querySelectorAll(".fuse-sides button") || [])].find((b) => b.textContent.trim() === name);
  const press = (name) => [...(panel()?.querySelectorAll(".fuse-leave-buttons button") || [])].find((b) => b.textContent.trim() === name);
  store.select([g.id]);
  await until(() => member("fdB"));
  check(member("fdS") && member("fdB") && opener("fdB") && !opener("fdB").checked && ["Top", "Right", "Bottom", "Left"].every((s) => side("fdB", s)?.getAttribute("aria-pressed") === "true")
    && press("Choose on the page") && !press("Show all lines"), "Leave out lines: each box's sides, all drawn, and Open between the lines for the big box", panel()?.textContent);
  const whole = await res();
  opener("fdB").click();
  await until(() => it(g.id).fuse_hide && press("Show all lines"));
  await settle();
  const opened = await res();
  check(J(it(g.id).fuse_hide) === J([["fdB", "fdL2", "fdL1"]]) && opened !== whole && side("fdB", "Left")?.getAttribute("aria-pressed") === "false" && opener("fdB")?.checked && press("Show all lines"),
    "Open between the lines leaves out the big box's line between the two lines, its left side with it", J(it(g.id).fuse_hide));
  press("Show all lines").click();
  await until(() => !it(g.id).fuse_hide && !press("Show all lines"));
  await settle();
  check(!it(g.id).fuse_hide && (await res()) === whole, "Show all lines draws it all again");
  side("fdB", "Top").click();
  await until(() => it(g.id).fuse_hide && side("fdB", "Top")?.getAttribute("aria-pressed") === "false");
  await settle();
  check(it(g.id).fuse_hide?.length === 1 && side("fdB", "Top")?.getAttribute("aria-pressed") === "false", "Sides drawn: a click on Top leaves that side out", J(it(g.id).fuse_hide));
  store.undo();
  await settle();
  check(!it(g.id).fuse_hide, "one step to undo");
  // Chosen on the page: every part shows; the one under the pointer lights up; a click leaves it out, another brings it back
  press("Choose on the page").click();
  await until(() => canvas.overlay.querySelectorAll(".fuse-cut").length);
  const parts = canvas.fuseCutParts();
  check(canvas.tool === "fusecut" && parts.length >= 12 && canvas.overlay.querySelectorAll(".fuse-cut").length === parts.length && press("Done choosing"),
    "Choose on the page: every part of both boxes' lines shows", J([canvas.tool, parts.length, canvas.overlay.querySelectorAll(".fuse-cut").length, !!press("Done choosing"), parts.map((p) => p.name)]));
  const top = parts.find((p) => p.id === "fdB" && /^Top side/.test(p.name)), pt = top.scr[Math.floor(top.scr.length / 2)];
  const r = canvas.stage.getBoundingClientRect(), at = [pt[0] + r.left, pt[1] + r.top];
  pointer("pointermove", at, { buttons: 0 });
  await settle();
  check(canvas.overlay.querySelectorAll(".fuse-cut.over").length === 1 && /Leave out: Top side/.test(canvas.overlay.querySelector(".fuse-cut.over title")?.textContent || ""),
    "the one under the pointer lights up and says what a click does", canvas.overlay.querySelector(".fuse-cut.over title")?.textContent);
  pointer("pointerdown", at);
  pointer("pointerup", at);
  await until(() => it(g.id).fuse_hide);
  await until(() => canvas.overlay.querySelector(".fuse-cut.off"));
  check(it(g.id).fuse_hide?.length === 1 && canvas.tool === "fusecut" && canvas.overlay.querySelector(".fuse-cut.off"), "a click leaves it out, faint, and more can be chosen", J(it(g.id).fuse_hide));
  pointer("pointerdown", at);
  pointer("pointerup", at);
  await until(() => !it(g.id).fuse_hide);
  check(!it(g.id).fuse_hide, "a click on it again draws it again");
  key("Escape");
  await settle();
  check(canvas.tool === "select" && !canvas.fuseCutting && !canvas.overlay.querySelector(".fuse-cut") && store.selection.join() === g.id, "Escape ends it, the group still selected", canvas.tool);
}

// A picture's border fuses as a shape's line: one line round the photo and a box, over the photo, the picture drawn as
// it is without its border; switched off, its border is back as it was
async function pictureChecks(app, h) {
  const { until, settle, picture } = h;
  const check = (ok, name, detail = "") => h.check(ok, name, String(detail).replace(/"/g, "'"));
  const J = JSON.stringify, it = (id) => findDeep(store.items(), id);
  if (!picture) return check(false, "a picture is given for the fused border checks");
  store.setDoc(await rpc("new_document"));
  canvas.fit();
  await app.placeFiles([picture], [60, 60], false);
  await settle();
  const pid = store.items().find((x) => x.type === "picture")?.id;
  if (!pid) return check(false, "a picture is placed for the fused border checks");
  store.update("Border", (doc) => Object.assign(findDeep(doc.pages[store.pageIndex].items, pid), { border: { color: "#000000", width: 2 }, frame: [60, 60, 120, 80] }));
  store.update("Objects", (doc) => doc.pages[store.pageIndex].items.push(rect("fpicB", 100, 40, 40, 30)), { select: [pid, "fpicB"] });
  await settle();
  const box = () => { inspector.render(); return document.querySelector("#inspector .fuse-strip input[type=checkbox]"); };
  const drawing = () => canvas.els.get(fusedId(store.selected()[0] || { id: "" }));
  const pic = () => canvas.els.get(pid).g, hidden = (el) => !el || getComputedStyle(el).display === "none";
  // 1. A picture with a border and a box can fuse: the switch is there, its callout says pictures' borders fuse
  const sw = box(), tip = sw && tipOf(sw.closest(".field"));
  check(sw && !sw.checked && /pictures’ borders|pictures' borders/.test(tip?.desc || ""), "a bordered picture and a box have the Fuse outlines switch, its callout naming pictures' borders", J(tip));
  check(!(await (async () => { store.update("No border", (doc) => { delete findDeep(doc.pages[store.pageIndex].items, pid).border; }); await settle();
    const none = box(); store.undo(); await settle(); return none; })()), "a picture with no border and one box have nothing to fuse");
  store.select([pid, "fpicB"]);
  box().click();
  await until(() => drawing()?.over?.firstChild);
  await settle();
  const g = store.selected()[0], over = drawing()?.over;
  check(g?.fuse && g.items.map((x) => x.id).join() === `${pid},fpicB`, "ticked, the picture and the box are a fused group", J(g?.items?.map((x) => x.id)));
  // 2. The picture is drawn as it is, without its border; the line round them both goes just over it, the box's fill under it
  check(pic().classList.contains("fused-border") && hidden(pic().querySelector(".picture-border")) && !hidden(pic().querySelector("image")),
    "the picture shows, its own border hidden", pic().outerHTML.slice(0, 200));
  check(pic().nextElementSibling === over && over.querySelector("path[style*='stroke:#000000']") && drawing().g.querySelector("path[style*='fill:#ffd700']")
    && drawing().g.compareDocumentPosition(pic()) & Node.DOCUMENT_POSITION_FOLLOWING, "the line round them goes over the picture, the box's fill under it",
  `${over?.outerHTML.slice(0, 200)} ${drawing()?.g.outerHTML.slice(0, 200)}`);
  const res = (await rpc("resolve", {}, [canvas.fusedNow(g)], [], []))[0];
  const ds = [...over.querySelectorAll("path")].map((p) => p.getAttribute("d"));
  check(ds.length && ds.every((d) => res.over?.includes(d)) && !res.svg.includes("<image"), "it's the line the engine draws over the pictures", res.over?.slice(0, 200));
  check(hidden(canvas.els.get("fpicB").g.querySelector("path")), "the box's own drawing is hidden");
  check(inspector.borderFade({ ...it(pid), opacity: 0.5 }).some((e) => /fused outline/.test(e.textContent)), "Fades with the picture gives way to a note: the border is the fused line's");
  // 3. Moved, the line goes with it; switched off, the picture's border is back and nothing is drawn over it
  store.update("Move", (doc) => { const x = findDeep(doc.pages[store.pageIndex].items, g.id); for (const k of x.items) k.frame[0] += 10; });
  await settle();
  check(/translate\(10 0\)/.test(over.getAttribute("transform") || "") || !over.getAttribute("transform"), "moved, the line over the picture goes with it", over.getAttribute("transform"));
  store.undo();
  await settle();
  store.select([g.id]);
  app.fuseOutlines(false);
  await until(() => !pic().classList.contains("fused-border"));
  await settle();
  check(!over.isConnected && !hidden(pic().querySelector(".picture-border")) && pic().querySelector(".picture-border path, .picture-border rect"),
    "switched off, the picture's border is back and nothing is drawn over it", pic().outerHTML.slice(0, 300));
  store.undo();
  await until(() => drawing()?.over?.firstChild);
  check(drawing().over.isConnected && pic().nextElementSibling === drawing().over, "undone, fused again, the line over the picture");
}

// The Fuse panel, under whichever tab is open: ticking Fuse outlines opens it and goes to it; whose
// look the outline has, the lines' own colours, the look copied to other groups, and Make permanent
async function panelChecks(app, h) {
  const { until, settle, out, pointer, screenOf } = h;
  const check = (ok, name, detail = "") => h.check(ok, name, String(detail).replace(/"/g, "'"));
  const head = { type: "triangle", w: "med", len: "med" }, side = inspector.root, pane = document.getElementById("inspector");
  store.setDoc(await rpc("new_document"));
  canvas.fit();
  store.update("Objects", (doc) => doc.pages[store.pageIndex].items.push(
    line("fpL", [[60, 120], [130, 120]], 6, { stroke: stroke(6, "#d55e00") }),
    line("fpA", [[160, 120], [260, 120]], 6, { stroke: stroke(6, "#0072b2"), arrow_end: head }),
    rect("fpU", 90, 100, 40, 40, { fill: { color: "#56b4e9", opacity: 1 }, stroke: stroke(2, "#009e73") }), rect("fpB", 120, 95, 60, 50),
    { id: "fpG2", type: "group", name: "", items: [line("fpL2", [[60, 300], [130, 300]], 3), rect("fpB2", 120, 280, 60, 40, { fill: { color: "#ffffff", opacity: 1 } })] },
    rect("fpFar", 300, 300, 40, 30)), { select: ["fpL", "fpA", "fpU", "fpB"] });
  await settle();
  const it = (id) => findDeep(store.items(), id), one = (g) => canvas.els.get(fusedId(g))?.g, g = () => it(gid);
  const draw = () => { inspector.render(); return side.querySelector(".fuse-section"); };
  const styles = (x = g()) => [...one(x).querySelectorAll("path")].map((p) => p.getAttribute("style"));
  const fills = (x) => styles(x).map((v) => v.match(/fill:([^;]+)/)?.[1]).filter((v) => v !== "none"), lines = (x) => styles(x).map((v) => v.match(/stroke:([^;]+)/)?.[1]).filter((v) => v && v !== "none");
  const engine = async (x = g()) => (await rpc("resolve", {}, [x], [], []))[0].svg.includes(one(x).querySelector("path").getAttribute("d"));
  const choose = (field) => [...draw().querySelectorAll(".field")].find((f) => f.querySelector("label")?.textContent === field);
  const press = (name) => [...draw().querySelectorAll("button")].find((b) => b.textContent === name).click();
  const menu = () => document.querySelector(".context-menu"), entries = () => [...menu().querySelectorAll(".menu-item")];
  let gid = null;

  // 1. For what could be fused: last in the panel, under the open tab, saying how; the strip above the tabs is the tick alone
  await app.savePrefs({ inspector_closed: ["Fuse"] });
  const idle = draw();
  check(idle && !side.querySelector(".fuse-section ~ *") && idle.previousElementSibling.matches(".insp-panel") && idle.querySelector(".hint")
    && !idle.querySelector("input, button") && !idle.open, "what could be fused has a Fuse panel, the last one, folded as it was left, saying where the switch is", idle?.textContent);
  const strip = side.querySelector(".fuse-strip");
  check(strip.children.length === 1 && !strip.querySelector(".hint") && strip.getBoundingClientRect().height < 45, "the switch above the tabs is one line", strip.getBoundingClientRect().height);
  store.select(["fpFar"]);
  check(!draw(), "one shape on its own has no Fuse panel");

  // 2. Ticked: fused, the panel open and in view
  store.select(["fpL", "fpA", "fpU", "fpB"]);
  draw();
  pane.style.maxHeight = "340px";   // (too little for it all)
  side.scrollTop = 0;
  side.querySelector(".fuse-strip input").click();
  inspector.render();
  await until(() => one(store.selected()[0] || { id: "" })?.firstChild);
  gid = store.selection[0];
  const now = side.querySelector(".fuse-section"), top = now.getBoundingClientRect().top, under = side.querySelector(".insp-head").getBoundingClientRect().bottom;
  const end = side.scrollTop + side.clientHeight >= side.scrollHeight - 2;
  check(g()?.fuse && now.open && side.scrollTop > 0 && top > under - 2 && (end || top < under + 12) && !(app.prefs.inspector_closed || []).includes("Fuse"),
    "ticking Fuse outlines opens the Fuse panel and brings it into view", `${now.open} ${side.scrollTop} ${top} ${under} ${end}`);
  const at = side.scrollTop;
  inspector.render();
  check(Math.abs(side.scrollTop - at) < 2, "and it stays put when the panel's drawn again", `${at} ${side.scrollTop}`);
  side.querySelector(".fuse-section .fuse-round input").click();
  inspector.render();
  const [rounded, held] = [roundOf(g()), Math.abs(side.scrollTop - at) < 2];
  side.querySelector(".fuse-section .fuse-round input").click();
  inspector.render();
  check(rounded > 0 && !roundOf(g()) && held && Math.abs(side.scrollTop - at) < 2, "and when a setting in it is changed", `${rounded} ${at} ${side.scrollTop}`);
  pane.style.maxHeight = "";
  const bare = [...draw().querySelectorAll(".field, button.btn")].filter((el) => !tipOf(el)?.desc).map((el) => el.textContent);
  check(!bare.length, "every control in it has a callout", bare.join(" | "));

  // 3. Whose look: the group's objects by name, front first, Automatic to start
  const auto = one(g()).innerHTML, lineFrom = choose("Line from").querySelector("button");
  check(lineFrom.textContent.includes("Automatic") && choose("Fill from").querySelector("button").textContent.includes("Automatic"), "Line from and Fill from start as Automatic");
  lineFrom.click();
  const said = entries().map((b) => b.querySelector(".menu-label").textContent);
  check(said.join("|") === "Automatic|Rectangle (1)|Rectangle (2)|Arrow|Line", "Line from lists the group's objects, front first", said.join("|"));
  entries()[2].focus();
  const peek = canvas.overlay.querySelector(".peek")?.getBoundingClientRect(), [px, py] = screenOf(90, 100);
  entries()[4].focus();
  const peekLine = !!canvas.overlay.querySelector(".peek-line") && !canvas.overlay.querySelector(".peek");
  check(peek && Math.abs(peek.left - px) < 8 && Math.abs(peek.top - py) < 8 && peekLine, "each is shown on the page as it's pointed at", `${JSON.stringify(peek)} ${px},${py} ${peekLine}`);
  entries()[2].click();
  await settle();
  check(!canvas.overlay.querySelector(".peek, .peek-line") && g().fuse_line === "fpU" && lines().join() === "#009e73" && /stroke-width:2;/.test(styles().at(-1)) && fills().join() === "#ffd700" && await engine(),
    "chosen, its line goes round them all, the fill staying the top one's, as the exports draw it", styles().join(" | "));
  choose("Fill from").querySelector("button").click();
  const off = entries().filter((b) => b.getAttribute("aria-disabled")).map((b) => b.textContent.replace(/^✓/, ""));
  entries()[2].click();
  await settle();
  check(off.length === 2 && off.every((t) => /a line has no fill to give/.test(t)) && g().fuse_fill === "fpU" && fills().join() === "#56b4e9", "Fill from has the fill; a line has none to give, and says so", `${off} ${fills()}`);
  check(/fill and line of Rectangle/.test(draw().querySelector(".fuse-look").textContent), "the panel says whose it is", draw().querySelector(".fuse-look").textContent);
  // It stays with the object as it's reordered, and goes back to Automatic while the object isn't there
  const kids = () => findDeep(store.doc.pages[store.pageIndex].items, gid).items;
  store.update("To the front", () => { const k = kids(); k.push(...k.splice(2, 1)); });
  await settle();
  const moved = fills().join();
  store.update("Out", () => { const k = kids(); k.splice(k.findIndex((x) => x.id === "fpU"), 1); });
  await settle();
  const gone = `${fills()} ${lines()} ${choose("Line from").querySelector("button").textContent}`;
  store.undo();
  store.undo();
  await settle();
  check(moved === "#56b4e9" && /^#ffd700 #000000/.test(gone) && /Automatic/.test(gone) && fills().join() === "#56b4e9", "it's the same object's look wherever it is among them, Automatic if it leaves, and its own again after undo", `${moved} | ${gone}`);
  store.select([gid]);
  app.run("duplicate");
  await settle();
  const twin = store.selected()[0];
  check(twin.fuse_line === twin.items[2].id && twin.fuse_line !== "fpU" && twin.fuse_fill === twin.items[2].id, "a duplicate has its own copy of that object's look", `${twin.fuse_line} ${twin.items.map((x) => x.id)}`);
  store.undo();
  await settle();
  store.select([gid]);
  for (const what of ["Line from", "Fill from"]) { choose(what).querySelector("button").click(); entries()[0].click(); await settle(); }
  check(!("fuse_line" in g()) && !("fuse_fill" in g()) && one(g()).innerHTML === auto, "Automatic again, it's as it was");

  // 4. Each line in its own colour
  const keep = () => [...draw().querySelectorAll(".field.check")].find((f) => /Keep each/.test(f.textContent)).querySelector("input");
  const edge = styles().length && [...one(g()).querySelectorAll("path")].at(-1).getAttribute("d");
  check(!keep().checked, "Keep each line's colour is off to start");
  keep().click();
  await settle();
  check(g().fuse_colors === true && keep().checked && ["#d55e00", "#0072b2", "#ffd700"].every((c) => fills().includes(c)) && [...one(g()).querySelectorAll("path")].at(-1).getAttribute("d") === edge && await engine(),
    "ticked, the line and the arrow keep their colours, inside the same outline", styles().join(" | "));

  // 5. Copied to another group: fused, in this one's look, its line keeping its thickness
  app.roundJoins(true, 4);
  await settle();
  press("Copy look");
  store.select(["fpG2"]);
  press("Paste look");
  await until(() => one({ id: "fpG2" })?.firstChild);
  await settle();
  const two = it("fpG2");
  check(two.fuse && two.fuse_round === 4 && two.fuse_colors && two.items[1].fill.color === "#ffd700" && two.items[1].stroke.color === "#000000" && two.items[0].stroke.width === 3 && await engine(two),
    "Copy look, then Paste look on another group, fuses it with the same settings, line and fill", JSON.stringify(two));
  store.undo();
  await settle();
  check(!it("fpG2").fuse && it("fpG2").items[1].fill.color === "#ffffff", "one undo takes it back");
  store.select([gid]);
  press("Paint look");
  const p = screenOf(150, 300);
  pointer("pointerdown", p);
  pointer("pointerup", p);
  await settle();
  check(it("fpG2").fuse && it("fpG2").fuse_round === 4 && canvas.tool === "select", "Paint look gives it to the next group clicked", `${it("fpG2").fuse} ${canvas.tool}`);
  store.undo();
  await settle();

  // 6. Made permanent: ordinary objects, drawn just the same, in one undo step; saved with all its settings before that
  if (out) {
    const path = (await rpc("save_document", store.doc, `${out}/selftest-fused-panel.mff`)).path, back = (await rpc("open_document", path)).doc;
    check(JSON.stringify(findDeep(back.pages[0].items, gid)) === JSON.stringify(g()), "saved and opened again, the settings are as they were");
  }
  store.select([gid]);
  const live = JSON.stringify(g()), was = styles().join(), ds = [...one(g()).querySelectorAll("path")].map((q) => q.getAttribute("d")).join();
  const listed = app.objectMenu().find((x) => x && /^Make fused outlines permanent/.test(x.label));
  press("Make permanent");
  await until(() => g() && !g().fuse);
  await settle();
  const plain = g(), drawn = plain?.items?.flatMap((x) => [...canvas.els.get(x.id).g.querySelectorAll("path")]) || [];
  check(!!listed && plain?.type === "group" && !/fuse/.test(JSON.stringify(plain)) && plain.items.every((x) => x.geom === "custom" && x.id) && store.selection.join() === gid,
    "Make permanent, in the right-click menu too, leaves ordinary shapes in a group", JSON.stringify(plain).slice(0, 300));
  check(drawn.map((q) => q.getAttribute("d")).join() === ds && drawn.map((q) => q.getAttribute("style")).join() === was, "they're drawn just as it was", `${drawn.length} ${was}`);
  store.undo();
  await until(() => one(g())?.firstChild);
  check(JSON.stringify(g()) === live, "one undo brings the live group back");
  // With one colour it's one shape; from inside the group too, by the command
  keep().click();
  await settle();
  canvas.enterGroup(gid);
  store.select(["fpB"]);
  const n = store.doc.pages[store.pageIndex].items.length;
  app.run("fusePermanent");
  await until(() => !it(gid));
  await settle();
  const shape = store.selected()[0];
  check(shape?.type === "shape" && shape.geom === "custom" && !store.scope.length && store.doc.pages[store.pageIndex].items.length === n && canvas.els.get(shape.id)?.g.querySelector("path"),
    "in one colour it's one freeform shape, out of the group", JSON.stringify(shape)?.slice(0, 200));
  store.undo();
  await settle();
  store.setScope([]);
  store.select([]);
}

// Round joins on a freeform shape by itself: its inward corners, its points staying where they are
async function roundShapeChecks(app, h) {
  const { until, settle, screenOf, pointer } = h;
  const check = (ok, name, detail = "") => h.check(ok, name, String(detail).replace(/"/g, "'"));
  store.setDoc(await rpc("new_document"));
  canvas.fit();
  const cmds = [["M", 0, 0], ["L", 40, 0], ["L", 40, 60], ["L", 100, 60], ["L", 100, 100], ["L", 0, 100], ["Z"]];
  await app.savePrefs({ fuse_round: 6 });
  store.update("Objects", (doc) => doc.pages[store.pageIndex].items.push({ ...rect("frL", 60, 60, 100, 100), geom: "custom",
    path: { subpaths: [{ w: 100, h: 100, cmds, fill: true, stroke: true }] } }, rect("frR", 200, 60, 60, 60), rect("frS", 230, 90, 60, 60)), { select: ["frL"] });
  await settle();
  const it = (id) => findDeep(store.items(), id), d = (id) => canvas.els.get(id).g.querySelector("path").getAttribute("d"), curves = (id) => (d(id).match(/C/g) || []).length;
  const field = () => { inspector.render(); document.getElementById("itab-style").click(); return document.querySelector("#inspector .insp-panel .fuse-round"); };
  const sharp = d("frL"), raw = JSON.stringify(it("frL").path), row = field();
  check(row && !row.querySelector("input[type=checkbox]").checked && row.getBoundingClientRect().height > 0 && tipOf(row.querySelector(".field"))?.desc, "a freeform shape has Round joins among its Shape settings, off to start");
  row.querySelector("input[type=checkbox]").click();
  await settle();
  check(it("frL").round_joins === 6 && curves("frL") > 0 && curves("frL") <= 2 && JSON.stringify(it("frL").path) === raw, "ticked, its one inward corner is an arc, its points as they were", `${it("frL").round_joins} ${d("frL")}`);
  const radius = field().querySelector("input[type=number]"), soft = d("frL");
  radius.value = "12";
  radius.dispatchEvent(new Event("change"));
  await settle();
  check(it("frL").round_joins === 12 && d("frL") !== soft, "a typed radius changes it");
  store.select([]);
  const click = async (p) => { const s = screenOf(...p); pointer("pointerdown", s); pointer("pointerup", s); await settle(); };
  await click([102.5, 117.5]);
  check(store.selection.join() === "frL", "a click in the rounded corner picks it", store.selection.join());
  // Its points are edited where they are: the corner still a corner, the rounding following it
  store.select(["frL"]);
  canvas.startPointEdit("frL");
  await settle();
  const [cx, cy] = screenOf(100, 120), dots = [...canvas.overlay.querySelectorAll("circle, rect")].map((e) => e.getBoundingClientRect());
  const dot = dots.some((r) => Math.hypot(r.left + r.width / 2 - cx, r.top + r.height / 2 - cy) < 2);
  pointer("pointerdown", [cx, cy], { metaKey: true });
  for (let i = 1; i <= 5; i++) pointer("pointermove", [cx + 3 * i, cy], { metaKey: true });
  pointer("pointerup", [cx + 15, cy], { metaKey: true });
  await settle();
  check(dot && canvas.pointEdit && JSON.stringify(it("frL").path) !== raw && it("frL").round_joins === 12 && curves("frL") > 0, "Edit points has the corner itself to move, and it stays round", `${dot} ${JSON.stringify(it("frL").path)}`);
  store.undo();
  canvas.pointEdit = null;
  store.select(["frL"]);
  field().querySelector("input[type=checkbox]").click();
  await settle();
  check(!("round_joins" in it("frL")) && d("frL") === sharp, "unticked, it's sharp as before");
  // A Pathfinder result has it too
  store.select(["frR", "frS"]);
  await app.pathfinder("unite");
  await settle();
  const made = store.selection[0], flat = curves(made);
  field().querySelector("input[type=checkbox]").click();
  await settle();
  check(it(made).geom === "custom" && it(made).round_joins === 12 && curves(made) > flat && curves(made) <= flat + 4, "and so has what Pathfinder makes: the two corners where the shapes met", `${flat} ${curves(made)}`);
  await app.savePrefs({ fuse_round: 2 });
  store.select([]);
}

// Fused lines fused again, with a box (21 Dec 2026, a callout: two fused pairs of outlined
// lines flaring from a point to a box that frames panels, a shaded area between them). The box came
// to the front, filled all over with the lines' colour, hiding the panels
async function calloutChecks(app, h) {
  const { until, settle } = h;
  const check = (ok, name, detail = "") => h.check(ok, name, String(detail).replace(/"/g, "'"));
  const grey = { ...stroke(1.5, "#cccccc"), cap: "round", join: "round" }, rim = { color: "#000000", width: 1.5, opacity: 1 };
  const flare = (id, points) => ({ ...line(id, points), stroke: { ...grey }, outline: { ...rim } });
  store.setDoc(await rpc("new_document"));
  canvas.fit();
  store.update("Objects", (doc) => doc.pages[store.pageIndex].items.push(
    rect("coBox", 150, 60, 200, 160, { geom: "roundRect", adj: { adj: 0.03 }, fill: { color: "#ffffff", opacity: 1 }, stroke: { ...grey },
      outline: { ...rim, type: "both_filled" } }),
    { id: "coArea", type: "shape", geom: "region", name: "", region: { items: ["coU1", "coU2", "coD1", "coD2", "coCover"], seed: [0.6, 0.5] },
      frame: [100, 60, 53, 160], rot: 0, stroke: null, fill: { color: "#88ccee", opacity: 1 } },
    rect("coCover", 153, 63, 20, 154, { fill: { color: "#ffffff", opacity: 1 }, stroke: null }),
    rect("coPanel", 180, 80, 150, 120, { fill: { color: "#009e73", opacity: 1 }, stroke: null }),
    { id: "coUp", type: "group", name: "", fuse: true, items: [flare("coU1", [[100, 139], [130, 120]]), flare("coU2", [[130, 120], [150, 62]])] },
    { id: "coDown", type: "group", name: "", fuse: true, fuse_round: 3, items: [flare("coD1", [[100, 141], [130, 160]]), flare("coD2", [[130, 160], [150, 218]])] }),
  { select: ["coBox", "coUp", "coDown"] });
  await settle();
  const top = () => store.doc.pages[store.pageIndex].items, one = (g) => canvas.els.get(fusedId(g))?.g;
  const box = () => { inspector.render(); return document.querySelector("#inspector .fuse-strip input[type=checkbox]"); };
  const was = JSON.stringify(top()), colours = (g) => [...one(g).querySelectorAll("path")].map((p) => p.getAttribute("style").match(/fill:([^;]+)/)?.[1]).join();
  check(box()?.indeterminate === false && !box().checked || box()?.indeterminate, "a box and two fused groups of lines have the switch, not ticked for them all", box()?.checked);
  app.fuseOutlines(true);
  const g = () => store.selected()[0];
  await until(() => one(g())?.firstChild);
  await settle();
  check(g().fuse && g().items.map((x) => x.id).join() === "coBox,coArea,coUp,coDown" && g().fuse_round === 3,
    "fused together, the area fill between the lines comes with them, and Round joins stays on", `${g().items.map((x) => x.id)} ${g().fuse_round}`);
  check(top().map((x) => x.id).join() === [g().id, "coCover", "coPanel"].join(), "the group goes under what the box framed, not over it", top().map((x) => x.id).join());
  // White inside the box, the area fill in its own colour, then the lines and the box's line as one, black round grey
  check(colours(g()) === "#ffffff,#88ccee,#000000,#cccccc", "the box keeps its own fill, the area its colour, and the lines are one line with it, outlined",
    colours(g()));
  const core = [...one(g()).querySelectorAll("path")].at(-1);
  check(core.isPointInFill(new DOMPoint(150, 140)) && core.isPointInFill(new DOMPoint(115, 129.5)),
    "an area fill takes no line away: the box's left side is drawn across it, with the lines round it", core.getAttribute("d").slice(0, 200));
  check(["coBox", "coU1", "coD2", "coArea"].every((id) => ![...canvas.els.get(id).g.children].some((c) => getComputedStyle(c).display !== "none")),
    "their own drawings are hidden");
  box();   // (the panel as it is now: a hidden window's waits to be drawn again)
  const hint = document.querySelector("#inspector .fuse-section .fuse-look")?.textContent || "";
  check(/fill and line of Rounded rectangle/i.test(hint), "the properties say it's the box's look", hint);
  // The same drawing as the lines and the box fused in one go, not in groups
  const flatG = { ...g(), items: g().items.flatMap((x) => (x.items ? x.items : [x])) }, ctx = [top().find((x) => x.id === "coCover")];
  const [a, b] = await rpc("resolve", {}, [g(), flatG], ctx, []);
  check(a.svg === b.svg && a.svg.includes(core.getAttribute("d")), "it's drawn as if all of them were fused in one go, as the exports draw it");
  // Off, the lines are fused in their pairs, as before
  app.fuseOutlines(false);
  const pairs = await until(() => ["coUp", "coDown"].every((id) => one({ id })?.querySelector("path")));
  check(!g().fuse && pairs && !one(g()), "switched off, the pairs of lines are still fused on their own",
    `${g().fuse} ${["coUp", "coDown"].map((id) => one({ id })?.innerHTML.length)} ${one(g())?.innerHTML.length}`);
  app.run("ungroup");
  await settle();
  check(top().map((x) => x.id).join() === "coBox,coArea,coUp,coDown,coCover,coPanel" && ["coUp", "coDown"].every((id) => findDeep(top(), id).fuse),
    "ungrouped, they're as they were", top().map((x) => x.id).join());
  store.undo();
  store.undo();
  store.undo();
  await settle();
  check(JSON.stringify(top()) === was, "and undo puts everything back in its place");
  store.select([]);
}

// A fused group turned by its handle, a typed Rotation and Rotate 90°, flipped, and resized once turned
// (21 Dec 2026): the merged outline goes with it, its gradient too, as every export draws it
async function turnedChecks(app, h) {
  const { until, settle, out, pointer, screenOf } = h;
  const check = (ok, name, detail = "") => h.check(ok, name, String(detail).replace(/"/g, "'"));
  const near = (a, b, tol) => Math.abs(a - b) < tol;
  const across = { type: "linear", angle: 0, scaled: false, stops: [{ pos: 0, color: "#ff0000", opacity: 1 }, { pos: 1, color: "#0000ff", opacity: 1 }] };
  store.setDoc(await rpc("new_document"));
  canvas.fit();
  store.update("Objects", (doc) => doc.pages[store.pageIndex].items.push({ id: "ftG", type: "group", name: "", fuse: true, items: [
    line("ftL", [[100, 200], [170, 200]]), line("ftA", [[180, 200], [300, 200]], 6, { arrow_end: { type: "triangle", w: "med", len: "med" } }),
    rect("ftB", 150, 175, 70, 50, { fill: { color: "#ff0000", opacity: 1, gradient: across }, text: words("Gene") })] }), { select: ["ftG"] });
  await settle();
  const g = () => findDeep(store.items(), "ftG"), one = () => canvas.els.get(fusedId(g()))?.g;
  await until(() => one()?.firstChild);
  // The outline as drawn on the page: its points in order, and where its gradient starts and ends
  const drawn = () => {
    const el = one(), path = el.querySelector("path"), shift = el.transform.baseVal.consolidate()?.matrix;
    const [dx, dy] = shift ? [shift.e, shift.f] : [0, 0];
    const v = path.getAttribute("d").match(/-?[\d.]+(?:e-?\d+)?/g).map(Number), pts = [];
    for (let i = 0; i + 1 < v.length; i += 2) pts.push([v[i] + dx, v[i + 1] + dy]);
    const grad = el.querySelector("linearGradient"), m = grad?.gradientTransform.baseVal.consolidate()?.matrix || new DOMMatrix();
    const end = (k) => { const q = new DOMPoint(grad[`x${k}`].baseVal.value, grad[`y${k}`].baseVal.value).matrixTransform(DOMMatrix.fromMatrix(m)); return [q.x + dx, q.y + dy]; };
    return { pts, ends: grad ? [end(1), end(2)] : [] };
  };
  const turn = (deg, [cx, cy]) => { const r = (deg * Math.PI) / 180, [c, s] = [Math.cos(r), Math.sin(r)]; return ([x, y]) => [cx + (x - cx) * c - (y - cy) * s, cy + (x - cx) * s + (y - cy) * c]; };
  // Every point of one within `tol` of one of the other's, both ways (a mirrored outline can start elsewhere,
  // and its small round corners have their points a little further along)
  const covers = (a, b, tol) => a.every((p) => b.some((q) => Math.hypot(p[0] - q[0], p[1] - q[1]) < tol));
  const same = (a, b, to = (p) => p, tol = 0.02) => { const A = a.pts.map(to); return covers(A, b.pts, tol) && covers(b.pts, A, tol)
    && a.ends.length === 2 && b.ends.length === 2 && a.ends.map(to).every((p, i) => Math.hypot(p[0] - b.ends[i][0], p[1] - b.ends[i][1]) < 3 * tol); };
  const engine = async () => (await rpc("resolve", {}, [g()], [], []))[0].svg.includes(one().querySelector("path").getAttribute("d"));
  const strip = () => { inspector.render(); return document.querySelector("#inspector .fuse-strip input[type=checkbox]"); };
  const level = drawn(), mid = turnMiddle([g()]);

  // Round joins: a tick box and a radius in the Fuse panel, sharp to start; the last radius is remembered
  const round = () => { inspector.render(); const el = document.querySelector("#inspector .fuse-round"); return el && { tick: el.querySelector("input[type=checkbox]"), radius: el.querySelector("input[type=number]") }; };
  const curves = () => (one().querySelector("path").getAttribute("d").match(/C/g) || []).length;
  await app.savePrefs({ fuse_round: 2 });
  store.select(["ftG"]);
  const c0 = curves(), off = round();
  check(off && !off.tick.checked && off.radius.disabled && off.radius.value === "2" && off.tick.getBoundingClientRect().height > 0
    && !!tipOf(off.tick.closest(".field"))?.desc, "Round joins is in the Fuse panel, off to start, a 2 pt radius beside it", `${off?.radius.value}`);
  off.tick.click();
  await settle();
  const c2 = curves(), on = round();
  check(g().fuse_round === 2 && on.tick.checked && !on.radius.disabled && c2 === c0 + 8 && await engine(), "ticked, the four corners where they meet are arcs, as the exports draw them", `${g().fuse_round} ${c0} ${c2}`);
  const soft = one().querySelector("path").getAttribute("d");
  on.radius.value = "5";
  on.radius.dispatchEvent(new Event("change"));
  await settle();
  await until(() => app.prefs.fuse_round === 5);
  const softer = one().querySelector("path").getAttribute("d");
  check(g().fuse_round === 5 && softer !== soft && curves() === c2 && await engine(), "a typed radius changes them", `${g().fuse_round}`);
  // Live: an object dragged inside the group keeps its corners round
  canvas.enterGroup("ftG");
  store.select(["ftL"]);
  const from = screenOf(120, 200), to = screenOf(120, 208);
  pointer("pointerdown", from, { metaKey: true });
  for (let i = 1; i <= 6; i++) pointer("pointermove", [from[0], from[1] + ((to[1] - from[1]) * i) / 6], { metaKey: true });
  const live = await until(() => one().querySelector("path").getAttribute("d") !== softer && curves() === c2, 3000);
  pointer("pointerup", to, { metaKey: true });
  await settle();
  check(live && round()?.tick.checked, "they stay round while an object inside is dragged, and the switch is there", `${live} ${curves()}`);
  store.undo();
  await settle();
  store.exitGroup();
  store.select(["ftG"]);
  app.run("duplicate");
  await settle();
  const twin = store.selected()[0];
  check(twin.id !== "ftG" && twin.fuse_round === 5, "a duplicate has them too");
  store.undo();
  await settle();
  store.select(["ftG"]);
  round().tick.click();
  await settle();
  const none = round();
  check(!("fuse_round" in g()) && same(level, drawn()) && !none.tick.checked && none.radius.value === "5", "unticked, it's sharp as before, and the radius is remembered", none.radius.value);
  none.tick.click();
  await settle();
  const again = g().fuse_round;
  store.undo();
  await settle();
  check(again === 5 && same(level, drawn()), "ticked again it's the last radius; undo makes it sharp", `${again}`);
  await app.savePrefs({ fuse_round: 2 });
  store.select(["ftG"]);

  // By the round handle: the outline follows during the drag, and ends where the turn takes it
  const hd = canvas.handlesFor(g()).find((x) => x.kind === "rotate"), r = canvas.stage.getBoundingClientRect(), c = canvas.toScreen(...mid);
  const at = (deg) => { const q = turn(deg, c)(hd.at); return [q[0] + r.left, q[1] + r.top]; };
  pointer("pointerdown", at(0));
  for (let i = 1; i <= 6; i++) pointer("pointermove", at(5 * i));
  const followed = await until(() => same(level, drawn(), turn(g().rot || 0, mid)) && g().rot > 1, 4000);
  pointer("pointerup", at(30));
  await settle();
  const by30 = drawn();
  check(followed && near(g().rot, 30, 0.01) && same(level, by30, turn(30, mid)) && await engine(),
    "a fused group turned by its round handle: the merged outline and its gradient go with it, during the drag too, as the exports draw them", `${followed} ${g().rot} ${JSON.stringify(by30.ends)}`);
  // Its selection outline is along its own sides, close round the merged outline, with the Fuse switch and Rotation in the panel
  const own = turnedFrame([g()], g().rot), back = by30.pts.map(turn(-30, mid)), [x, y, w, hh] = own.frame;
  check(strip()?.checked && document.querySelector('#inspector .insp-strip [data-bind="rot"]')?.value === "30"
    && back.every(([px, py]) => px > x - 4 && px < x + w + 4 && py > y - 4 && py < y + hh + 4), "turned, it has the Fuse outlines switch, ticked, and its angle in the panel, and its selection outline is round what's drawn",
  `${strip()?.checked} ${document.querySelector('#inspector .insp-strip [data-bind="rot"]')?.value} ${own.frame}`);
  const click = async (p) => { const s = screenOf(...p); pointer("pointerdown", s); pointer("pointerup", s); await settle(); };
  store.select([]);
  await click(turn(30, mid)([110, 200]));
  const picked = store.selection.join();
  store.select([]);
  await click([110, 200]);
  check(picked === "ftG" && !store.selection.length, "a click picks it where it's drawn now, not where it was", `${picked} | ${store.selection}`);

  // A typed Rotation, Rotate 90° and a flip
  store.select(["ftG"]);
  inspector.render();
  const rot = document.querySelector('#inspector .insp-strip [data-bind="rot"]');
  rot.value = "75";
  rot.dispatchEvent(new Event("change"));
  await settle();
  check(near(g().rot, 75, 1e-4) && same(level, drawn(), turn(75, mid)) && await engine(), "by a typed Rotation", `${g().rot}`);
  app.run("rotateRight90");
  await settle();
  const by165 = drawn();
  check(near(g().rot, 165, 1e-4) && same(level, by165, turn(165, mid)) && await engine(), "by Rotate right 90°", `${g().rot}`);
  const b = itemsBBox([g()]), over = b[0] + b[2];
  app.run("flipHorizontal");
  await settle();
  check(same(by165, drawn(), ([px, py]) => [over - px, py], 0.2) && await engine(), "and flipped, the outline and its gradient mirrored", JSON.stringify(drawn().ends));
  for (let i = 0; i < 3; i++) { store.undo(); await settle(); }
  check(near(g().rot, 30, 0.01) && same(by30, drawn()), "each undone, back to the first turn", `${g().rot}`);

  // Resized along its own sides once turned, its outline is the level group's, resized as much and turned
  const stretch = async () => {
    const e = canvas.handlesFor(g()).find((q) => q.dir === "e"), v = turn(g().rot || 0, [0, 0])([60 * canvas.k, 0]), a = [e.at[0] + r.left, e.at[1] + r.top];
    pointer("pointerdown", a);
    for (let i = 1; i <= 6; i++) pointer("pointermove", [a[0] + (v[0] * i) / 6, a[1] + (v[1] * i) / 6]);
    pointer("pointerup", [a[0] + v[0], a[1] + v[1]]);
    await settle();
  };
  store.undo();
  await settle();
  store.select(["ftG"]);
  await stretch();
  const wide = drawn(), wideMid = turnMiddle([g()]);
  store.undo();
  await settle();
  app.turnItems("Rotate", ["ftG"], 30);
  await settle();
  store.select(["ftG"]);
  await stretch();
  const turned = drawn(), now = turnMiddle([g()]);
  const moved = (p) => { const [px, py] = turn(30, wideMid)(p); return [px + now[0] - wideMid[0], py + now[1] - wideMid[1]]; };
  check(wideMid[0] > mid[0] + 20 && same(wide, turned, moved, 0.05) && await engine(), "resized once turned, along its own sides, its outline is the level one's resized as much, and turned",
    `${mid} ${wideMid} ${now}`);
  // Round joins on it now, turned and resized: only the corners change
  round().tick.click();
  await settle();
  const rounded = one().querySelector("path").getAttribute("d");
  check(curves() === c2 && g().fuse_round === 2 && await engine(), "Round joins on a turned group rounds the same corners", `${curves()}`);
  if (out) {
    const path = (await rpc("save_document", store.doc, `${out}/selftest-fused-turned.mff`)).path;
    store.setDoc((await rpc("open_document", path)).doc);
    canvas.fit();
    await until(() => one()?.firstChild);
    await settle();
    check(g().fuse === true && near(g().rot, 30, 0.01) && g().fuse_round === 2 && one().querySelector("path").getAttribute("d") === rounded, "saved and opened again, turned, its joins round, it's as it was", `${g().rot}`);
  }
}

// Dashes changed once fused (a report: one box in a fused group made dashed, and nothing changed on the page). The one
// changed keeps its own dashes: Keep each line's dashes comes on by itself, in the same undo step, from whichever panel
// or command changed them, unless it was unticked; with the whole group selected, every one takes them
async function dashChangeChecks(app, h) {
  const { until, settle, choose, fieldByLabel, picture } = h;
  const check = (ok, name, detail = "") => h.check(ok, name, String(detail).replace(/"/g, "'"));
  const J = JSON.stringify, it = (id) => findDeep(store.items(), id);
  const st = (dash) => ({ ...stroke(1), dash });
  const drawn = (gid = "fcG") => { const e = canvas.els.get(fusedId({ id: gid })); return `${e?.g.innerHTML || ""}|${e?.over?.innerHTML || ""}`; };
  const islands = (gid = "fcG") => (drawn(gid).match(/M/g) || []).length;
  const keep = () => { inspector.render(); return [...document.querySelectorAll("#inspector .fuse-section .field")].find((f) => f.textContent.includes("Keep each line's dashes"))?.querySelector("input"); };
  const engine = async (gid = "fcG") => {
    const res = (await rpc("resolve", {}, [canvas.fusedNow(it(gid))], [], []))[0], e = canvas.els.get(fusedId({ id: gid }));
    return [...e.g.querySelectorAll("path")].every((p) => res.svg.includes(p.getAttribute("d"))) && [...(e.over?.querySelectorAll("path") || [])].every((p) => (res.over || "").includes(p.getAttribute("d")));
  };
  const boxes = (a, b, l) => [rect("fcA", 60, 60, 60, 40, { stroke: st(a) }), rect("fcB", 100, 80, 60, 40, { fill: { color: "#88ccee", opacity: 1 }, stroke: st(b) }),
    line("fcL", [[160, 100], [230, 100]], 1, { stroke: st(l) })];
  // A page with a fused group on it (gid), and anything else
  // (fresh false: on the page as it is, in place of what's there, for a picture placed on it)
  const make = async (items, how = {}, gid = "fcG", others = [], fresh = true) => {
    if (fresh) store.setDoc(await rpc("new_document"));
    canvas.fit();
    store.setScope([]);
    store.update("Objects", (doc) => doc.pages[store.pageIndex].items.splice(0, Infinity, { id: gid, type: "group", name: "", fuse: true, ...how, items }, ...others), { select: [gid] });
    await until(() => canvas.els.get(fusedId({ id: gid }))?.g.firstChild, 4000);
    await settle();
  };
  const inside = (id, path = ["fcG"]) => { store.setScope(path); store.select([id]); inspector.render(); };
  const redrawn = async (before, gid = "fcG") => { await until(() => drawn(gid) !== before, 3000); await settle(); return drawn(gid) !== before; };

  // 1. One box solid to dashed: it keeps them, the tick on and shown, the drawing the engine's; one undo takes both back
  await make(boxes("solid", "solid", "solid"));
  inside("fcA");
  const offered = !!keep(), d0 = drawn(), m0 = islands(), n0 = store.history.length;
  await choose("Dash", "dash");
  const moved = await redrawn(d0);
  check(!offered && it("fcA").stroke.dash === "dash" && it("fcG").fuse_dashes === true && keep()?.checked && moved && islands() > m0 && await engine(),
    "one box in a fused group made dashed: its part of the outline is dashed, Keep each line's dashes on by itself and ticked in the Fuse panel",
    J([offered, it("fcA").stroke.dash, it("fcG").fuse_dashes, !!keep()?.checked, moved, m0, islands()]));
  check(store.history.length === n0 + 1, "as one undo step", store.history.length - n0);
  store.undo();
  await redrawn(drawn());
  check(it("fcA").stroke.dash === "solid" && it("fcG").fuse_dashes === undefined && drawn() === d0, "undone once, the box is solid and the tick off again, drawn as before",
    J([it("fcA").stroke.dash, it("fcG").fuse_dashes]));
  // Its dash spacing, Paste style and an object style do it too
  store.update("All dashed", (doc) => { for (const id of ["fcA", "fcB", "fcL"]) findDeep(doc.pages[store.pageIndex].items, id).stroke.dash = "dash"; });
  await settle();
  inside("fcA");
  const spaced = it("fcG").fuse_dashes === undefined;   // (all dashed alike in one step: nothing to keep)
  const gap = fieldByLabel("Dash spacing");
  gap.value = "50";
  gap.dispatchEvent(new Event("change", { bubbles: true }));
  await settle();
  check(spaced && it("fcA").stroke.dash_spacing === 0.5 && it("fcG").fuse_dashes === true, "the dash spacing of one, all dashed alike before, turns it on", J([spaced, it("fcA").stroke, it("fcG").fuse_dashes]));
  await make(boxes("solid", "solid", "solid"), {}, "fcG", [rect("fcSrc", 60, 200, 40, 30, { stroke: st("sysDot") })]);
  app.copyStyle(it("fcSrc"));
  inside("fcA");
  app.pasteStyle();
  await settle();
  check(it("fcA").stroke.dash === "sysDot" && it("fcG").fuse_dashes === true, "Paste style of a dotted box onto one turns it on", J([it("fcA").stroke.dash, it("fcG").fuse_dashes]));
  store.undo();
  store.update("Style", (doc) => { doc.object_styles = [...(doc.object_styles || []), { id: "fcOS", name: "Long dashes", stroke: st("lgDash") }]; });
  inside("fcA");
  app.useObjectStyle("fcOS");
  await settle();
  check(it("fcA").stroke.dash === "lgDash" && it("fcG").fuse_dashes === true, "an object style with long dashes on one turns it on", J([it("fcA").stroke.dash, it("fcG").fuse_dashes]));

  // 2. One box of an all-dashed group made solid (the one whose line went round them all): only its part is solid
  await make(boxes("dash", "dash", "dash"));
  check(it("fcG").fuse_dashes === undefined, "fused all dashed alike, it isn't on to start");
  inside("fcB");
  const d2 = drawn();
  await choose("Dash", "solid");
  const moved2 = await redrawn(d2);
  check(it("fcB").stroke.dash === "solid" && it("fcG").fuse_dashes === true && moved2 && islands() > 4 && await engine(),
    "one box of an all-dashed group made solid: its part is solid, the other box's still dashed", J([it("fcG").fuse_dashes, moved2, islands()]));

  // 3. Unticked, it stays off: the outline keeps the one line's dashes
  await make(boxes("solid", "solid", "solid"), { fuse_dashes: false });
  inside("fcA");
  const d3 = drawn();
  await choose("Dash", "dash");
  await settle();
  check(it("fcA").stroke.dash === "dash" && it("fcG").fuse_dashes === false && drawn() === d3 && keep() && !keep().checked,
    "where it was unticked it stays off, the tick offered but not ticked", J([it("fcG").fuse_dashes, drawn() === d3, !!keep()]));

  // 4. The whole group selected: every one takes the dashes, so the whole outline and the lines are dashed alike
  await make(boxes("solid", "solid", "solid"));
  store.setScope([]);
  store.select(["fcG"]);
  const d4 = drawn(), m4 = islands(), n4 = store.history.length;
  await choose("Dash", "dash");
  const moved4 = await redrawn(d4);
  check(["fcA", "fcB", "fcL"].every((id) => it(id).stroke.dash === "dash") && it("fcG").fuse_dashes === undefined && moved4 && islands() > m4 && await engine() && store.history.length === n4 + 1,
    "the whole group selected, every one is dashed, in one step, and the whole outline drawn dashed", J([["fcA", "fcB", "fcL"].map((id) => it(id).stroke.dash), it("fcG").fuse_dashes, moved4, m4, islands()]));
  await make(boxes("dash", "solid", "solid"), { fuse_dashes: true });
  store.setScope([]);
  store.select(["fcG"]);
  await choose("Dash", "sysDot");
  await settle();
  check(["fcA", "fcB", "fcL"].every((id) => it(id).stroke.dash === "sysDot") && it("fcG").fuse_dashes === true && await engine(), "dashed differently and kept, the whole group's Dash dots them all",
    J(["fcA", "fcB", "fcL"].map((id) => it(id).stroke.dash)));

  // 5. A picture with a border among them: its border's dashes turn it on; the whole group's Line reaches its border too
  if (picture) {
    store.setDoc(await rpc("new_document"));
    canvas.fit();
    await app.placeFiles([picture], [60, 60], false);
    await settle();
    const pic = JSON.parse(J(store.items().find((x) => x.type === "picture")));
    for (const top of [false, true]) {
      const framed = { ...pic, frame: [40, 40, 80, 60], border: { color: "#000000", width: 2 } }, two = boxes("solid", "solid", "solid").slice(0, 2);
      await make(top ? [...two, framed] : [framed, ...two], {}, "fcG", [], false);
      inside(pic.id);
      const d5 = drawn();
      await choose("Dash", "dash");
      const moved5 = await redrawn(d5);
      check(it(pic.id).border.dash === "dash" && it("fcG").fuse_dashes === true && moved5 && await engine(), `a fused picture's border dashed turns it on${top ? ", the picture on top" : ""}`,
        J([it(pic.id).border, it("fcG").fuse_dashes, moved5]));
      store.undo();
      await settle();
      store.setScope([]);
      store.select(["fcG"]);
      await choose("Dash", "sysDash");
      await settle();
      check(it(pic.id).border.dash === "sysDash" && ["fcA", "fcB"].every((id) => it(id).stroke.dash === "sysDash") && it("fcG").fuse_dashes === undefined && await engine(),
        `the whole group's Dash goes to the picture's border too${top ? ", the picture on top" : ""}`, J([it(pic.id).border, it("fcA").stroke.dash]));
      store.undo();
      await settle();
      // (a report: the whole group's Line colour did nothing where the line round them is a picture's border)
      const d6 = drawn();
      inspector.render();
      const f = fieldByLabel("Line colour"), code = f && document.getElementById(`${f.id}-hex`);
      code.value = "#D55E00";
      code.dispatchEvent(new Event("change", { bubbles: true }));
      const moved6 = await redrawn(d6);
      check(it(pic.id).border.color === "#d55e00" && it(pic.id).border.width === 2 && moved6 && /#d55e00/i.test(drawn()) && await engine(),
        `the whole group's Line colour goes to the picture's border too, and is drawn${top ? ": the picture on top gives the line round them" : ""}`, J([it(pic.id).border, moved6]));
    }
  } else check(false, "a picture is given for the fused border dash checks");

  // 6. In a group inside the fused group, or in a fused group inside it: the group whose outline it's part of turns it on
  for (const nested of [false, true]) {
    const [a, b, l] = boxes("solid", "solid", "solid");
    await make([{ id: "fcIn", type: "group", name: "", ...(nested ? { fuse: true } : {}), items: [a, b] }, l], {}, "fcO");
    inside("fcA", ["fcO", "fcIn"]);
    const d7 = drawn("fcO");
    await choose("Dash", "dash");
    const moved7 = await redrawn(d7, "fcO");
    check(it("fcO").fuse_dashes === true && it("fcIn").fuse_dashes === undefined && moved7 && await engine("fcO"),
      `a box in a ${nested ? "fused " : ""}group inside a fused group dashed: the outer group, whose outline it's part of, keeps its dashes`, J([it("fcO").fuse_dashes, it("fcIn").fuse_dashes, moved7]));
  }
  store.setScope([]);
  store.select([]);
}

// Keep each shape's line and fill: one box in a fused group given another line colour, width or fill (a report: nothing
// changed on the page) has it on its own part, the tick for it coming on by itself in the same undo step, unless it was
// unticked; the whole group's change goes to every one; the ticks in the Fuse panel, and carried by Copy and Paste style
async function ownLookChecks(app, h) {
  const { until, settle, choose, fieldByLabel } = h;
  const check = (ok, name, detail = "") => h.check(ok, name, String(detail).replace(/"/g, "'"));
  const J = JSON.stringify, it = (id) => findDeep(store.items(), id);
  const drawn = (gid = "foG") => { const e = canvas.els.get(fusedId({ id: gid })); return `${e?.g.innerHTML || ""}|${e?.over?.innerHTML || ""}`; };
  const engine = async (gid = "foG") => {
    const res = (await rpc("resolve", {}, [canvas.fusedNow(it(gid))], [], []))[0], e = canvas.els.get(fusedId({ id: gid }));
    return [...e.g.querySelectorAll("path")].every((p) => res.svg.includes(p.getAttribute("d")));
  };
  const tickOf = (text) => { inspector.render(); return [...document.querySelectorAll("#inspector .fuse-section .field")].find((f) => f.textContent.includes(text))?.querySelector("input"); };
  const boxes = () => [rect("foA", 60, 60, 60, 40, { stroke: stroke(1) }), rect("foB", 100, 80, 60, 40, { fill: { color: "#88ccee", opacity: 1 }, stroke: stroke(1) })];
  const make = async (how = {}, gid = "foG", others = []) => {
    store.setDoc(await rpc("new_document"));
    canvas.fit();
    store.setScope([]);
    store.update("Objects", (doc) => doc.pages[store.pageIndex].items.push({ id: gid, type: "group", name: "", fuse: true, ...how, items: boxes() }, ...others), { select: [gid] });
    await until(() => canvas.els.get(fusedId({ id: gid }))?.g.firstChild, 4000);
    await settle();
  };
  const inside = (id) => { store.setScope(["foG"]); store.select([id]); inspector.render(); };
  const redrawn = async (before, gid = "foG") => { await until(() => drawn(gid) !== before, 3000); await settle(); return drawn(gid) !== before; };
  const hex = async (label, v) => { inspector.render(); const f = fieldByLabel(label), code = f && document.getElementById(`${f.id}-hex`); if (!code) return false; code.value = v; code.dispatchEvent(new Event("change", { bubbles: true })); await settle(); return true; };
  const typeIn = async (label, v) => { const f = fieldByLabel(label); if (!f) return false; f.value = v; f.dispatchEvent(new Event("change", { bubbles: true })); await settle(); return true; };

  // 1. One box's line colour: its part of the outline in it, Keep each shape's line on and ticked; one undo takes both back
  await make();
  inside("foA");
  const offered = !!tickOf("Keep each shape's line"), d0 = drawn(), n0 = store.history.length;
  await hex("Line colour", "#D55E00");
  const moved = await redrawn(d0);
  check(!offered && it("foA").stroke.color === "#d55e00" && it("foG").fuse_lines === true && it("foG").fuse_fills === undefined && moved && /#d55e00/i.test(drawn())
    && /#000000/i.test(drawn()) && tickOf("Keep each shape's line")?.checked && await engine() && store.history.length === n0 + 1,
  "one box's line colour changed in a fused group: its part of the outline takes it, the other keeps its own, Keep each shape's line on by itself and ticked, in one step",
  J([offered, it("foA").stroke.color, it("foG").fuse_lines, moved, store.history.length - n0]));
  store.undo();
  await redrawn(drawn());
  check(it("foA").stroke.color === "#000000" && it("foG").fuse_lines === undefined && drawn() === d0, "undone once, the colour and the tick go back, drawn as before", J([it("foG").fuse_lines]));
  // Its width, and its fill
  inside("foA");
  await typeIn("Line width", "3");
  await settle();
  check(it("foA").stroke.width === 3 && it("foG").fuse_lines === true && await engine(), "its line width turns it on too", J([it("foA").stroke.width, it("foG").fuse_lines]));
  store.undo();
  await settle();
  inside("foA");
  const d1 = drawn();
  await hex("Fill colour", "#CC79A7");
  const moved1 = await redrawn(d1);
  check(it("foA").fill.color === "#cc79a7" && it("foG").fuse_fills === true && it("foG").fuse_lines === undefined && moved1 && /#cc79a7/i.test(drawn()) && /#88ccee/i.test(drawn())
    && tickOf("Keep each shape's fill")?.checked && await engine(), "one box's fill changed: its own area takes it, the other's keeps its own, Keep each shape's fill on by itself",
  J([it("foA").fill, it("foG").fuse_fills, moved1]));

  // 2. Unticked, they stay off; ticked and unticked by hand
  await make({ fuse_lines: false, fuse_fills: false });
  inside("foA");
  const d2 = drawn();
  await hex("Line colour", "#009E73");
  await hex("Fill colour", "#CC79A7");
  check(it("foG").fuse_lines === false && it("foG").fuse_fills === false && drawn() === d2 && tickOf("Keep each shape's line") && !tickOf("Keep each shape's line").checked,
    "where they were unticked they stay off, the outline as it was", J([it("foG").fuse_lines, it("foG").fuse_fills]));
  tickOf("Keep each shape's line").click();
  await until(() => it("foG").fuse_lines === true);
  const moved2 = await redrawn(d2);
  check(it("foG").fuse_lines === true && moved2 && /#009e73/i.test(drawn()) && await engine(), "ticked by hand, each shape's line is its own", J([it("foG").fuse_lines, moved2]));
  tickOf("Keep each shape's line").click();
  await until(() => it("foG").fuse_lines === false);
  check(it("foG").fuse_lines === false, "and unticked, kept as false");

  // 3. The whole group: every one takes the line colour and the fill, so it's all alike and nothing's turned on
  await make();
  store.setScope([]);
  store.select(["foG"]);
  const d3 = drawn();
  await hex("Line colour", "#0072B2");
  await hex("Fill colour", "#F0E442");
  const moved3 = await redrawn(d3);
  check(["foA", "foB"].every((id) => it(id).stroke.color === "#0072b2" && it(id).fill.color === "#f0e442") && it("foG").fuse_lines === undefined && it("foG").fuse_fills === undefined
    && moved3 && /#0072b2/i.test(drawn()) && !/#88ccee/i.test(drawn()) && await engine(), "the whole group selected, every one takes the line colour and the fill, all alike",
  J([it("foA").stroke.color, it("foB").fill.color, it("foG").fuse_lines, moved3]));

  // 4. Copy style from a group that keeps each shape's line and fill, Paste style onto another: it does too
  await make({ fuse_lines: true, fuse_fills: true }, "foG", [{ id: "foH", type: "group", name: "", fuse: true, items: [rect("foC", 60, 220, 40, 30), rect("foD", 90, 235, 40, 30)] }]);
  store.setScope([]);
  app.copyStyle(it("foG"));
  app.pasteStyle(["foH"]);
  await settle();
  check(it("foH").fuse_lines === true && it("foH").fuse_fills === true, "Copy style and Paste style carry Keep each shape's line and fill", J([it("foH").fuse_lines, it("foH").fuse_fills]));
  store.select([]);
}
