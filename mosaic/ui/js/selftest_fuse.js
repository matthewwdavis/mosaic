// The self-test's Fuse outlines part (selftest.js: ?only=fuse, and in the whole run): lines, arrows
// and shapes drawn as one merged outline by a switch in the properties (fuse.js, fuse.py), staying
// objects of their own; switched off, they overlap again.
// h: the self-test's helpers {check, until, wait, settle, out, drag, pointer, key, screenOf}
import { rpc } from "./api.js";
import { canvas, findDeep } from "./canvas.js";
import { inspector } from "./inspector.js";
import { fusedId } from "./fuse.js";
import { store } from "./store.js";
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
  check(/fill and line of (“Gene”|Rectangle)/.test(document.querySelector("#inspector .fuse-strip .hint")?.textContent || ""), "the properties name the object whose look it has",
    document.querySelector("#inspector .fuse-strip .hint")?.textContent);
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
  // A plain line on top leaves the look to the shape; one with an outline has a look to give. A shape
  // with no fill of its own, drawn in another's colour: a click in there picks it too
  const parts = () => findDeep(store.doc.pages[store.pageIndex].items, g.id).items;
  const colour = () => one(g).querySelector("path").getAttribute("style");
  store.update("Line on top", () => { const items = parts(), i = items.findIndex((x) => x.id === "fuB"); items.unshift(...items.splice(i, 1)); });
  store.select([]);
  await settle();
  const plain = colour();
  store.update("Outlined line", () => { parts()[0].fill = null; parts()[2].outline = { color: "#0072b2", width: 1 }; });
  await settle();
  const outlined = colour();
  await click([116, 101]);
  check(/fill:#ffd700/.test(plain) && /fill:#000000/.test(outlined) && store.selection.join() === "fuB",
    "a plain line on top leaves the look to the shape, an outlined one gives its colour; a click in it picks an unfilled shape there",
    `${plain} | ${outlined} | ${store.selection.join()}`);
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
}
