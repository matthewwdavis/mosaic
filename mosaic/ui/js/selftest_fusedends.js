// The self-test's part for line ends on fused outlines (run with ?only=attach, and in the whole run):
// connectors attached to a fused group's merged outline follow it however it changes (canvas.linkNow,
// fusedSite; asked 22 Dec 2026). h: the self-test's helpers {check, settle, wait, out, drag, pointer, screenOf}
import { rpc } from "./api.js";
import { canvas, findDeep } from "./canvas.js";
import { fusedId } from "./fuse.js";
import { store } from "./store.js";

const stroke = (width) => ({ color: "#000000", width, dash: "solid", cap: "flat", join: "miter", opacity: 1 });
const box = (id, x, y, w, h, extra = {}) => ({ id, type: "shape", geom: "rect", frame: [x, y, w, h], rot: 0, flip_h: false, flip_v: false,
  fill: { color: "#ffd700", opacity: 1 }, stroke: stroke(1), ...extra });
const line = (id, points, width = 1, extra = {}) => ({ id, type: "line", points, arrow_start: null, arrow_end: null, stroke: stroke(width), ...extra });

export async function fusedEndChecks(app, h) {
  const { settle, wait, out, drag } = h;
  const check = (ok, name, detail = "") => h.check(ok, name, String(detail).replace(/"/g, "'"));
  const it = (id) => findDeep(store.items(), id), dist = (a, b) => Math.hypot(a[0] - b[0], a[1] - b[1]);
  const near = (a, b, tol = 0.02) => dist(a, b) < tol, end = (id = "feC") => it(id).points.at(-1), link = (id = "feC") => it(id).end_link;
  const ready = async () => { await settle(); await wait(300); await settle(); };
  const sites = (g) => canvas.fusedSites(store.items(), it(g)) || [];
  // Whether an end is on one of a fused outline's points, the one its link names
  const onOutline = (g, id = "feC") => link(id)?.item === g && sites(g).some((x) => x.key === link(id).site && near(x.at, end(id), 0.01));
  const words = (id = "feC") => `${JSON.stringify(link(id))} at ${end(id)?.map((v) => v.toFixed(2))}`;
  const edit = async (label, fn) => { store.update(label, (doc) => fn(doc.pages[store.pageIndex].items)); await ready(); };
  const undo = async (n = 1) => { for (let i = 0; i < n; i++) { store.undo(); await ready(); } };
  const attach = async (to, id = "feC") => { store.select([id]); await settle(); await drag(end(id).slice(), to, {}, 8); await ready(); };

  store.setDoc(await rpc("new_document"));
  canvas.zoom = 1;
  canvas.panX = canvas.panY = 40;
  canvas.applyView();
  // A box with a thick arrow out of its right side, fused; two connectors
  store.update("Objects", (doc) => doc.pages[0].items.push(
    { id: "feG", type: "group", name: "", fuse: true, items: [line("feA", [[190, 150], [260, 150]], 10), box("feB", 120, 120, 80, 60)] },
    line("feC", [[40, 40], [60, 40]]), line("feD", [[40, 300], [60, 300]])), { select: [] });
  await ready();

  // (a line fused with a shape is drawn half the shape's line wider all round, so it lands on 144.5: fuse.py)
  // 1. An end dropped near a corner of the merged outline takes it, and points its objects have
  // inside the outline aren't there to take
  const has = (at) => sites("feG").some((x) => near(x.at, at, 0.05));
  check([[120, 120], [200, 120], [200, 144.5], [260.5, 144.5], [260.5, 155.5], [200, 155.5], [200, 180], [120, 180]].every((q) => has(q)) && has([120, 150]) && has([230.25, 144.5]),
    "a fused group's outline has its corners, the ones where its objects meet too, and the middles of its sides to attach to", JSON.stringify(sites("feG").map((x) => [x.key, ...x.at.map((v) => +v.toFixed(2))])));
  const inside = canvas.siteNear([194, 150]), boxSide = canvas.siteNear([190, 150]);
  check(!inside && !boxSide, "points of its objects inside that outline aren't offered", JSON.stringify([inside, boxSide]));
  await attach([200.5, 144]);
  check(onOutline("feG") && near(end(), [200, 144.5]) && link().site[0] === "c" && link().on === "feA", "an end dropped near the corner where the arrow leaves the box attaches there", words());
  await attach([260.5, 150.5], "feD");
  check(onOutline("feG", "feD") && near(end("feD"), [260.5, 150]) && link("feD").site[0] === "m", "and one at the middle of the arrow's end", words("feD"));

  // 2. It goes with the group: moved, turned, resized, flipped
  const g0 = end().slice();
  store.select(["feG"]);
  await settle();
  app.nudge(17, 9);
  await settle();
  const quick = near(end(), [g0[0] + 17, g0[1] + 9], 1e-6);
  await ready();
  check(quick && onOutline("feG") && near(end(), [g0[0] + 17, g0[1] + 9], 1e-3), "the group moved, the end goes with it at once", words());
  await undo();
  store.select(["feG"]);
  const mid = canvas.turnPoint([it("feG")]), r = (deg) => ([x, y]) => { const a = (deg * Math.PI) / 180, [c, s] = [Math.cos(a), Math.sin(a)]; return [mid[0] + (x - mid[0]) * c - (y - mid[1]) * s, mid[1] + (x - mid[0]) * s + (y - mid[1]) * c]; };
  const d0 = end("feD").slice();
  app.turnItems("Rotate", ["feG"], 37);
  const soon = near(end(), r(37)(g0), 0.01);
  await ready();
  check(soon && onOutline("feG") && near(end(), r(37)(g0)) && onOutline("feG", "feD") && near(end("feD"), r(37)(d0)), "turned, both ends go round with it, before it's drawn again too", `${words()} ${words("feD")}`);
  app.resetAngle();
  await ready();
  check(near(end(), g0, 0.01) && near(end("feD"), d0, 0.01), "and back", words());
  app.flipSelection(1);
  await ready();
  check(onOutline("feG") && near(end(), [g0[0], 300 - g0[1]], 0.05), "flipped, its corner is on the other side", words());
  await undo(3);
  store.select(["feG"]);
  await settle();
  const hd = canvas.handlesFor(it("feG")).find((x) => x.dir === "e"), from = canvas.toPage(...hd.at);
  await drag(from, [from[0] + 70, from[1]], {}, 8);
  await ready();
  check(onOutline("feG") && end()[0] > g0[0] + 20 && near(end(), [it("feB").frame[0] + it("feB").frame[2], 144.5], 0.1) && onOutline("feG", "feD"), "stretched, the end is on the same corner of the new outline", words());
  await undo();

  // 3. Its objects edited, and Round joins
  await edit("Box taller and wider", (items) => { findDeep(items, "feB").frame = [110, 100, 110, 100]; });
  check(onOutline("feG") && near(end(), [220, 144.5], 0.05), "the box inside made bigger, the end stays on the corner where the arrow leaves it", words());
  await edit("Arrow moved up", (items) => { findDeep(items, "feA").points = [[190, 125], [260, 125]]; });
  check(onOutline("feG") && near(end(), [220, 119.5], 0.05) && near(end("feD"), [260.5, 125], 0.05), "the arrow moved, both ends go with it", `${words()} ${words("feD")}`);
  await undo(2);
  store.select(["feG"]);
  await settle();
  app.roundJoins(true, 6);
  await ready();
  const joined = end().slice(), okRound = onOutline("feG") && dist(joined, g0) < 4 && dist(joined, g0) > 0.5;
  app.roundJoins(true, 12);
  await ready();
  const wider = onOutline("feG") && dist(end(), g0) > dist(joined, g0);
  app.roundJoins(false);
  await ready();
  check(okRound && wider && near(end(), g0, 0.01), "Round joins moves it onto the rounded corner, a bigger radius further, and sharp again it's back", `${joined} ${words()}`);

  // 4. Unfused: on the nearest point of the objects themselves; fused again, back on the outline
  app.fuseOutlines(false);
  await ready();
  const member = it(link()?.item), jump = dist(end(), g0);
  check(["feA", "feB"].includes(member?.id) && canvas.sitesOf(member).some((x) => x.key === link().site && near(x.at, end(), 1e-6))
    && ["feA", "feB"].flatMap((id) => canvas.sitesOf(it(id))).every((x) => dist(x.at, g0) > jump - 1e-6) && link("feD")?.item === "feA" && near(end("feD"), [260, 150], 1e-6),
  "switched off, each end goes to the nearest point of the objects themselves and follows that", `${words()} ${jump} ${words("feD")}`);
  await edit("Arrow longer", (items) => { findDeep(items, "feA").points[1] = [280, 150]; });
  check(near(end("feD"), [280, 150], 1e-6), "(it does)", words("feD"));
  await undo();
  store.select(["feG"]);
  app.fuseOutlines(true);
  await ready();
  check(onOutline("feG") && near(end(), g0, 0.01) && onOutline("feG", "feD") && !link().was, "switched on again, the ends are back on the fused outline where they were", words());
  store.select(["feG"]);
  app.run("ungroup");
  await ready();
  check(["feA", "feB"].includes(link()?.item) && link("feD")?.item === "feA", "ungrouped, they stay on its objects", `${words()} ${words("feD")}`);
  await undo();
  check(onOutline("feG") && near(end(), g0, 0.01), "undo puts them back", words());

  // 5. Fused into a bigger group: on the outline of that; unfused, on its own again
  await edit("Another box", (items) => { items.push(box("feE", 250, 130, 40, 40)); });
  store.select(["feG", "feE"]);
  app.fuseOutlines(true);
  await ready();
  const big = store.selected()[0];
  check(big.id !== "feG" && onOutline(big.id) && near(end(), g0, 0.01) && onOutline(big.id, "feD"), "fused with more, the ends are on the bigger outline", `${words()} ${words("feD")}`);
  app.fuseOutlines(false);
  await ready();
  check(onOutline("feG") && near(end(), g0, 0.01), "and on the inner group's own again when that's switched off", words());
  await undo(3);

  // 6. Editing inside the group, an end goes on its objects' own points
  store.select(["feC"]);
  store.scope = ["feG"];
  const own = canvas.siteNear([200, 150.5], "feC"), merged = canvas.siteNear([200, 145], "feC");
  store.scope = [];
  check(own?.item === "feB" && !own.fused && !(merged?.fused), "with the group open, an end takes the objects' own points instead", JSON.stringify([own, merged]));
  await edit("On the box itself", (items) => { findDeep(items, "feD").end_link = { item: "feB", site: "m1" }; });
  check(near(end("feD"), [200, 150], 1e-6) && link("feD").item === "feB" && !link("feD").on, "and stays on that object", words("feD"));
  await undo();

  // 7. A line in the group can't hang on its own outline, nor one its lines are attached to: they'd chase each other
  await edit("Attach the arrow to the connector", (items) => { findDeep(items, "feA").start_link = { item: "feD", site: "e0" }; });
  const looped = JSON.stringify(link("feD")), pts = JSON.stringify(it("feD").points);
  await ready();
  await ready();
  check(!/"on"/.test(looped.replace(/"was".*/, "")) && JSON.stringify(it("feD").points) === pts, "an end the group itself hangs on lets go of its outline and settles", looped);
  await undo();

  // 8. An elbow connector leaves the outline square to the side of the object it's on
  await edit("Elbow", (items) => { const c = findDeep(items, "feC"); c.route = "elbow"; c.points = [[230, 260], [230, 200]]; delete c.end_link; });
  await attach([230, 156]);
  const p = it("feC").points;
  check(onOutline("feG") && near(p.at(-1), [230.25, 155.5], 0.05) && Math.abs(p.at(-2)[0] - p.at(-1)[0]) < 1e-6 && it("feC").route === "elbow", "an elbow connector reaches the arrow's side square to it", JSON.stringify(p));
  await undo(2);

  // 9. Copied with the group, the copy's end is on the copy's outline; saved and opened, it's as it was
  store.select(["feG", "feC"]);
  app.duplicate();
  await ready();
  const [g2, c2] = ["group", "line"].map((t) => store.selected().find((x) => x.type === t));
  check(c2.end_link?.item === g2.id && findDeep(g2.items, c2.end_link.on) && onOutline(g2.id, c2.id), "copied with the group, the copy is attached to the copy's outline", JSON.stringify(c2.end_link));
  await undo();
  if (out) {
    const path = (await rpc("save_document", store.doc, `${out}/selftest-fused-ends-${Date.now().toString(36)}`)).path, was = JSON.stringify([link(), end()]);
    store.setDoc((await rpc("open_document", path)).doc);
    await ready();
    check(JSON.stringify([link(), end()]) === was && onOutline("feG"), "saved and opened again, it's attached as it was", words());
  }
  // 10. The object it was on deleted: another part of the outline
  await edit("Third", (items) => { findDeep(items, "feG").items.push(box("feF", 110, 160, 40, 40)); });
  await edit("Delete the arrow", (items) => { const g = findDeep(items, "feG"); g.items = g.items.filter((x) => x.id !== "feA"); });
  check(onOutline("feG") && link().on !== "feA", "the object it was on deleted, it goes to the nearest point left", words());
  check(canvas.els.has(fusedId(it("feG"))), "(still fused)");
  store.select([]);
}
