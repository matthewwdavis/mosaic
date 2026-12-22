// The self-test's pivot part (run with ?only=grouprotate, and in the whole run): the point a group
// turns about, dragged on the page, and the Reset angle button beside its Rotation (asked 22 Dec 2026).
// h: the self-test's helpers {check, settle, out, pointer, key, screenOf}
import { rpc } from "./api.js";
import { canvas, findDeep, pivotPoint, turnMiddle, turnedFrame } from "./canvas.js";
import { inspector } from "./inspector.js";
import { store } from "./store.js";
import { itemCorners, itemsBBox } from "./util.js";
import { tipOf } from "../../labapp/tips.js";

const box = (id, x, y, w, h) => ({ id, type: "shape", geom: "rect", frame: [x, y, w, h], rot: 0, flip_h: false, flip_v: false,
  fill: { color: "#88aacc", opacity: 1 }, stroke: null });

export async function pivotChecks(app, h) {
  const { settle, out, pointer, key, screenOf } = h;
  const check = (ok, name, detail = "") => h.check(ok, name, String(detail).replace(/"/g, "'"));
  const it = (id) => findDeep(store.items(), id), g = () => it("pvG");
  const near = (a, b, tol = 1e-3) => Math.hypot(a[0] - b[0], a[1] - b[1]) < tol;
  const turn = (deg, [cx, cy]) => { const r = (deg * Math.PI) / 180, [c, s] = [Math.cos(r), Math.sin(r)]; return ([x, y]) => [cx + (x - cx) * c - (y - cy) * s, cy + (x - cx) * s + (y - cy) * c]; };
  const corners = (...ids) => ids.flatMap((id) => itemCorners(it(id)).map((q) => q.slice()));
  const same = (a, b, tol = 1e-3) => a.length === b.length && a.every((q, i) => near(q, b[i], tol));
  const at = () => pivotPoint(g()) || turnMiddle([g()]);
  const mark = () => canvas.overlay.querySelectorAll(".pivot > circle.handle").length;
  const hd = (kind) => (store.selection.length > 1 ? canvas.boxHandles(store.selected()) : canvas.handlesFor(store.selected()[0])).find((x) => x.kind === kind);
  const undo = async () => { store.undo(); await settle(); };
  const pick = async (...ids) => { store.select(ids); await settle(); inspector.render(); };
  // Dragged from a point on the page to another
  const drag = async (from, to, opts = {}, finish = true) => {
    const [a, b] = [screenOf(...from), screenOf(...to)];
    pointer("pointerdown", a, opts);
    for (let i = 1; i <= 5; i++) pointer("pointermove", [a[0] + ((b[0] - a[0]) * i) / 5, a[1] + ((b[1] - a[1]) * i) / 5], opts);
    if (finish) pointer("pointerup", b, opts);
    await settle();
  };
  // The round handle dragged `deg` degrees about a point
  const turnBy = async (deg, mid, opts = {}, finish = true) => {
    const from = canvas.toPage(...hd("rotate").at), go = (d) => screenOf(...turn(d, mid)(from));
    pointer("pointerdown", go(0), opts);
    for (let i = 1; i <= 6; i++) pointer("pointermove", go((deg * i) / 6), opts);
    if (finish) pointer("pointerup", go(deg), opts);
    await settle();
  };
  const reset = () => document.querySelector("#inspector .reset-angle"), field = () => document.querySelector('#inspector [data-bind="rot"]');
  const type = async (v) => { field().value = String(v); field().dispatchEvent(new Event("change")); await settle(); inspector.render(); };
  const start = async () => {
    store.setDoc(await rpc("new_document"));
    canvas.fit();
    store.update("Objects", (doc) => doc.pages[store.pageIndex].items.push(
      { id: "pvG", type: "group", items: [box("pvA", 100, 100, 100, 40), box("pvB", 190, 130, 110, 90)] },
      box("pvM", 100, 320, 80, 40), box("pvN", 220, 380, 80, 60),
      { id: "pvGrid", type: "group", grid: { cols: 2, gap: [10, 10], origin: [340, 100], order: ["pvC1", "pvC2"] },
        items: [box("pvC1", 340, 100, 60, 60), box("pvC2", 410, 100, 60, 60)] }), { select: [] });
    await settle();
  };
  await start();
  const mid = [200, 160], corner = [100, 100], were = corners("pvA", "pvB");

  // 1. Reset angle
  await pick("pvG");
  const tip = reset() && tipOf(reset());
  check(reset()?.disabled && tip?.name === "Reset angle" && /back to 0°, about its pivot/.test(tip.desc || ""), "a group's Rotation field has a Reset angle button, greyed at 0, whose callout says what it does",
    JSON.stringify(tip));
  await type(40);
  const on = !reset().disabled;
  reset().click();
  await settle();
  inspector.render();
  check(on && !g().rot && same(corners("pvA", "pvB"), were) && store.history.at(-1).label === "Reset angle" && reset().disabled,
    "pressed, the group is back at 0 where it was, in one undo step, and the button is greyed again", `${g().rot} ${JSON.stringify(corners("pvA"))}`);
  await undo();
  await undo();
  await pick("pvG");
  await turnBy(30, mid, {}, false);
  const live = !reset().disabled;
  key("Escape");
  await settle();
  inspector.render();
  check(live && reset().disabled, "it follows a turn by the handle as it's dragged", `${live} ${reset().disabled} ${g().rot}`);
  await pick("pvM");
  const none = !reset();
  await pick("pvM", "pvN");
  check(none && !reset(), "one shape, or several objects, have none");

  // 2. The pivot: in the middle to start, dragged onto a corner it pulls to, and everything turns about it
  await pick("pvG");
  check(mark() === 1 && near(canvas.toPage(...hd("pivot").at), mid) && !g().pivot, "a selected group shows its pivot, in the middle of its outline to start", `${mark()}`);
  const n = store.history.length;
  await drag(mid, [corner[0] + 3 / canvas.k, corner[1] - 3 / canvas.k]);
  check(near(at(), corner) && JSON.stringify(g().pivot) === "[0,0]" && store.history.length === n + 1 && same(corners("pvA", "pvB"), were)
    && /top left corner/.test(document.getElementById("live")?.textContent || "") , "dragged near a corner it pulls onto it, in one undo step, nothing else moving, and it's said",
  `${JSON.stringify(g().pivot)} ${document.getElementById("live")?.textContent}`);
  await undo();
  check(!g().pivot, "undo puts it back in the middle");
  store.redo();
  await settle();
  await pick("pvG");
  check(/ringed cross/.test(document.getElementById("inspector").textContent), "the properties say it turns about its pivot");
  await turnBy(33, corner);
  check(near([g().rot, 0], [33, 0], 0.01) && same(corners("pvA", "pvB"), were.map(turn(g().rot, corner)), 0.01) && near(at(), corner),
    "the round handle turns the group about it, and it stays where it is", `${g().rot} ${JSON.stringify(at())}`);
  await pick("pvG");
  await type(80);
  check(same(corners("pvA", "pvB"), were.map(turn(80, corner)), 0.01), "a typed Rotation does too");
  app.run("rotateRight90");
  await settle();
  check(same(corners("pvA", "pvB"), were.map(turn(170, corner)), 0.01), "and Rotate right 90°");
  app.run("transformAgain");
  await settle();
  check(same(corners("pvA", "pvB"), were.map(turn(260, corner)), 0.01) && near(at(), corner), "and Transform Again", JSON.stringify(at()));
  await type(0);
  check(!g().rot && same(corners("pvA", "pvB"), were, 1e-4), "typed 0 puts a group only turned back exactly where it was, about a pivot of its own", JSON.stringify(corners("pvA")));
  await type(123.4);
  reset().click();
  await settle();
  check(!g().rot && same(corners("pvA", "pvB"), were, 1e-4), "and so does Reset angle");

  // 3. Its overrides: ⌘ held it doesn't pull, nor with snapping off; Escape puts it back; double-click, back in the middle
  await pick("pvG");
  const side = [200, 100], off = [side[0] + 2 / canvas.k, side[1] + 3 / canvas.k];
  await drag(corner, off, { metaKey: true, ctrlKey: true });
  const free = near(at(), off, 0.6 / canvas.k);
  await drag(at(), [150, 200]);
  await drag(at(), off);
  const pulled = near(at(), side);
  const snap = app.prefs.snap;
  canvas.defaults.snap = false;
  await drag(side, off);
  const loose = near(at(), off, 0.6 / canvas.k);
  canvas.defaults.snap = snap;
  check(free && pulled && loose, "with ⌘ held, or snapping off, it goes exactly where it's dropped; otherwise it pulls onto the middle of a side", `${free} ${pulled} ${loose}`);
  const was = JSON.stringify(g().pivot), steps = store.history.length;
  await drag(at(), [150, 200], {}, false);
  const during = JSON.stringify(g().pivot);
  key("Escape");
  pointer("pointerup", [0, 0]);
  await settle();
  check(during !== was && JSON.stringify(g().pivot) === was && store.history.length === steps, "Escape while it's dragged puts it back, with no undo step", `${was} ${during}`);
  const dbl = async (p) => { const [x, y] = screenOf(...p); canvas.stage.dispatchEvent(new MouseEvent("dblclick", { clientX: x, clientY: y, bubbles: true })); await settle(); };
  await dbl(at());
  check(!g().pivot && !store.scope.length && near(canvas.toPage(...hd("pivot").at), mid), "double-clicked, it's back in the middle, the group not opened", JSON.stringify(g().pivot));

  // 4. It's kept: it moves, scales, flips and copies with the group, and is saved in the figure
  await pick("pvG");
  await drag(mid, [300, 160]);   // (the middle of the right side)
  const right = () => { const t = turnedFrame([g()], g().rot || 0); return turn(g().rot || 0, t.mid)([t.mid[0] + t.frame[2] / 2, t.mid[1]]); };
  await type(20);
  const set = near(at(), right()) && near(at(), [300, 160]);
  app.nudge(12, 7);
  await settle();
  await drag(canvas.toPage(...hd("resize").at), [40, 40]);
  check(set && near(at(), right()), "it goes with the group as it moves and is resized", `${JSON.stringify(at())} ${JSON.stringify(right())}`);
  await undo();
  await pick("pvG");
  app.run("flipHorizontal");
  await settle();
  const left = () => { const t = turnedFrame([g()], g().rot || 0); return turn(g().rot || 0, t.mid)([t.mid[0] - t.frame[2] / 2, t.mid[1]]); };
  check(near(at(), left()), "flipped, it mirrors with the group", JSON.stringify(g().pivot));
  await undo();
  await pick("pvG");
  app.duplicate();
  await settle();
  const copy = store.selected()[0], dup = [...(copy.pivot || [])];
  await undo();
  check(copy.id !== "pvG" && JSON.stringify(dup) === "[1,0.5]", "a copy has it too", JSON.stringify(dup));
  if (out) {
    const path = (await rpc("save_document", store.doc, `${out}/selftest-pivot-${Date.now().toString(36)}`)).path;
    const back = findDeep((await rpc("open_document", path)).doc.pages[store.pageIndex].items, "pvG");
    check(JSON.stringify(back.pivot) === "[1,0.5]" && near(pivotPoint(back), at()), "saved and opened again, it's where it was", JSON.stringify(back.pivot));
  }

  // 5. Several objects: a pivot while they're selected, in the middle again next time. A grid has none
  await start();
  await pick("pvM", "pvN");
  const pair = corners("pvM", "pvN"), pm = [200, 380], pc = [300, 320];
  const first = near(canvas.toPage(...hd("pivot").at), pm);
  await drag(pm, pc);
  const count = store.history.length;
  await turnBy(50, pc);
  const once = same(corners("pvM", "pvN"), pair.map(turn(50, pc)), 0.02);
  app.run("rotateRight90");
  await settle();
  const twice = same(corners("pvM", "pvN"), pair.map(turn(140, pc)), 0.02);
  check(first && once && twice && store.history.length === count + 2, "several objects turn about a pivot dragged onto their outline's corner, for as long as they're selected",
    `${first} ${once} ${twice} ${store.history.length - count}`);
  await undo();
  await undo();
  await pick("pvG");
  await pick("pvM", "pvN");
  check(near(canvas.toPage(...hd("pivot").at), pm) && !JSON.stringify(store.doc.pages).includes("pivot"), "selected again, it's back in the middle, and nothing of it is kept in the figure");
  await turnBy(20, pm, {}, false);
  const shown = mark();
  key("Escape");
  await settle();
  check(shown === 1 && same(corners("pvM", "pvN"), pair), "it shows while they turn");
  await pick("pvGrid");
  check(!hd("pivot") && hd("rotate"), "a grid layout, which stays level, turns about its middle and has none");

  // 6. Out of the way on a small outline: a group there is still dragged by its middle
  await pick("pvG");
  const zoom = canvas.zoom, b0 = itemsBBox([g()]);
  canvas.setZoom(30 / ((b0[3] - b0[1]) * (canvas.k / zoom)));
  await settle();
  const small = !hd("pivot");
  await drag(mid, [230, 190], { metaKey: true, ctrlKey: true });
  const b1 = itemsBBox([g()]);
  canvas.setZoom(zoom);
  check(small && Math.abs(b1[0] - b0[0] - 30) < 3, "too small on screen for one, a group is dragged by its middle", `${small} ${b1[0] - b0[0]}`);
  store.select([]);
}
