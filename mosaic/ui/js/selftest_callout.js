// The self-test's Callout part (selftest.js: ?only=callout, and in the whole run): the Callout tool, its
// handles, the Callout panel, Make callout, following, stacking, Ungroup and Make permanent, in the editor.
// h: the self-test's helpers {check, until, settle, drag, pointer, key, screenOf}
import { rpc } from "./api.js";
import { calloutState, isCallout, joinOf, partOf } from "./callout.js";
import { canvas, findDeep } from "./canvas.js";
import { contextMenu } from "./contextmenu.js";
import { fusedId } from "./fuse.js";
import { inspector } from "./inspector.js";
import { store } from "./store.js";
import { tipOf } from "../../labapp/tips.js";

const stroke = (width = 1, extra = {}) => ({ color: "#000000", width, dash: "solid", cap: "round", join: "round", opacity: 1, ...extra });
const rect = (id, x, y, w, h, extra = {}) => ({ id, type: "shape", geom: "rect", frame: [x, y, w, h], rot: 0, flip_h: false, flip_v: false,
  fill: { color: "#cfe3f5", opacity: 1 }, stroke: null, ...extra });
const line = (id, points, extra = {}) => ({ id, type: "line", points, arrow_start: null, arrow_end: null, stroke: stroke(0.75, { dash: "sysDash" }), ...extra });

export async function calloutChecks(app, h) {
  const { until, settle, drag, pointer, key, screenOf, picture } = h;
  const check = (ok, name, detail = "") => h.check(ok, name, String(detail).replace(/"/g, "'"));
  const near = (a, b, tol = 0.05) => Math.abs(a - b) < tol, all = (a, b, tol) => a.every((v, i) => near(v, b[i], tol));
  const it = (id) => findDeep(store.items(), id), J = (v) => JSON.stringify(v);
  const now = () => store.items().find(isCallout) || null, callouts = () => store.items().filter(isCallout);
  const click = async (p, opts = {}) => { const at = screenOf(...p); pointer("pointermove", at, { ...opts, buttons: 0 }); pointer("pointerdown", at, opts); pointer("pointerup", at, opts); await settle(); };
  const panel = () => document.querySelector("#inspector .callout-section"), drawn = () => { inspector.render(); return panel(); };   // (a hidden window doesn't draw it by itself)
  const field = (name) => [...drawn().querySelectorAll(".field")].find((f) => f.querySelector("label")?.textContent === name) || null;
  const box = (name) => field(name)?.querySelector("input, select, .pic-select");
  const set = async (name, value) => {
    const el = box(name);
    if (el.type === "checkbox") el.click();
    else if (el.classList.contains("pic-select")) { el.click(); document.querySelector(`.context-menu .menu-item[data-value="${value}"]`).click(); } else { el.value = value; el.dispatchEvent(new Event("change", { bubbles: true })); }
    await settle();
  };
  const press2 = async (name) => { [...drawn().querySelectorAll("button")].find((b) => b.textContent.trim() === name).click(); await settle(); };
  const handle = (part, k = null) => canvas.calloutHandles(now()).find((hd) => hd.part === part && (k === null || hd.k === k || hd.dir === k));
  const pull = async (hd, dx, dy, opts = {}) => {   // a handle dragged by page points
    const r = canvas.stage.getBoundingClientRect(), a = [hd.at[0] + r.left, hd.at[1] + r.top], z = canvas.k;
    pointer("pointerdown", a, opts);
    for (let i = 1; i <= 5; i++) pointer("pointermove", [a[0] + (dx * z * i) / 5, a[1] + (dy * z * i) / 5], opts);
    pointer("pointerup", [a[0] + dx * z, a[1] + dy * z], opts);
    await settle();
  };
  const ends = () => { const g = now(), l = ["line1", "line2"].map((k) => partOf(g, k)); return l.map((x) => x.points); };
  const looks = app.prefs.callout_looks;
  const start = async (...items) => {
    store.setDoc(await rpc("new_document"));
    app.prefs.callout_looks = {};
    canvas.fit();
    store.update("Objects", (doc) => doc.pages[store.pageIndex].items.push(...items), { select: [] });
    await settle();
  };
  const plainPage = () => start(rect("coS", 40, 145, 34, 40), rect("coA", 220, 80, 90, 80, { fill: { color: "#f5ddcf", opacity: 1 } }), rect("coB", 330, 80, 60, 80));

  try {
    // 1. The tool: C, then a drag from an object to a panel
    await plainPage();
    key("c");
    check(canvas.tool === "callout" && document.querySelector('#toolbox [data-tool="callout"]')?.getAttribute("aria-pressed") === "true", "C chooses the Callout tool, pressed in beside the page", canvas.tool);
    const a = screenOf(55, 160), b = screenOf(260, 120);
    pointer("pointerdown", a);
    for (let i = 1; i <= 5; i++) pointer("pointermove", [a[0] + ((b[0] - a[0]) * i) / 5, a[1] + ((b[1] - a[1]) * i) / 5]);
    const ghosts = document.querySelectorAll("#stage .callout-ghost, .callout-ghost").length, around = document.querySelectorAll(".callout-end").length;
    pointer("pointerup", b);
    await settle();
    let g = now();
    check(ghosts >= 4 && around === 2, "dragged, it shows the callout it would make, and what it joins", `${ghosts} ${around}`);
    check(g?.callout.kind === "flare" && J(g.callout.from.on) === '["coS"]' && J(g.callout.to.on) === '["coA"]' && canvas.tool === "select" && store.selection.join() === g.id,
      "let go on a panel, there's a callout from the object to a frame round it, selected, and the tool is back to Select", J(g?.callout));
    const f = partOf(g, "frame"), l1 = partOf(g, "line1");
    check(all(f.frame, [216, 76, 98, 88]) && f.geom === "roundRect" && !f.fill && l1.stroke.width === 0.75 && l1.stroke.color === "#000000" && l1.stroke.dash === "solid"
      && partOf(g, "area").fill.gradient.stops[0].color === "#d1d1d1" && joinOf(g).fuse,
    "the first is plain: 0.75 pt black, a closed frame 4 pt outside its panel, a grey fade, the lines fused to the frame", `${f.frame} ${J(l1.stroke)}`);
    check(store.items().indexOf(g) === 1 && canvas.els.get(fusedId(joinOf(g)))?.g?.querySelector("path"), "it lies just over what it starts from, drawn as one outline", store.items().map((x) => x.id).join());
    const land = ends();
    check(land.every((p) => near(p[p.length - 1][0], 217.5, 1.6)), "its lines land on the frame's near side", J(land));

    // 2. It follows: the panel moved and resized, the source moved and turned; undo puts it back
    const was = J(store.items());
    await drag([260, 140], [280, 180], { metaKey: true });
    check(all(partOf(now(), "frame").frame, [236, 116, 98, 88], 0.8), "the panel dragged, the frame goes with it", partOf(now(), "frame").frame);
    store.undo();
    await settle();
    check(J(store.items()) === was, "and is back exactly after undo");
    store.update("Bigger", () => { it("coA").frame = [200, 60, 120, 110]; it("coS").rot = 30; });
    await settle();
    check(all(partOf(now(), "frame").frame, [196, 56, 128, 118]) && near(now().callout.from.seen.rot, 30), "it follows a panel resized, and starts from its source as that's turned", J(now().callout.from.seen));
    store.undo();
    await settle();

    // 3. Its handles: the frame's, where a line lands (back with a double-click), where it starts
    store.select([now().id]);
    await settle();
    const kinds = canvas.calloutHandles(now()).map((x) => x.part), shown = document.querySelectorAll(".handle.adjust").length;
    check(["from", "land", "leave", "frame", "turn"].every((k) => kinds.includes(k)) && shown >= 4, "selected, it has handles where it starts, where each line leaves and lands, and round the frame", kinds.join());
    await pull(handle("land", 0), 0, 20, { metaKey: true });
    check(Number.isFinite(now().callout.lines.land?.[0]) && !Number.isFinite(now().callout.lines.land?.[1]) && ends()[0].at(-1)[1] > land[0].at(-1)[1] + 15,
      "a landing dragged slides that line along the frame's side, the other left to mosaic", J(now().callout.lines));
    const at = handle("land", 0).at, r = canvas.stage.getBoundingClientRect();
    canvas.stage.dispatchEvent(new MouseEvent("dblclick", { clientX: at[0] + r.left, clientY: at[1] + r.top, bubbles: true, button: 0 }));
    await settle();
    check(!now().callout.lines.land && all(ends()[0].at(-1), land[0].at(-1), 0.01), "double-clicked, it's back where mosaic puts it", J(now().callout.lines));
    await pull(handle("frame", "e"), 40, 0, { metaKey: true });
    check(near(now().callout.to.frame[2], 138, 1) && now().callout.to.hand && box("Follow what’s in it") && !box("Follow what’s in it").checked, "the frame's side dragged, it's as wide as that, and no longer follows its panel; the panel's tick is off", J(now().callout.to));
    const stay = J(now().callout.to.frame);
    store.update("Move", () => { it("coA").frame[1] += 10; });
    await settle();
    check(J(now().callout.to.frame) === stay, "a frame put by hand stays where it is as the panel moves");
    await set("Follow what’s in it");
    check(all(now().callout.to.frame, [216, 86, 98, 88]) && !now().callout.to.hand, "Follow ticked again, the frame is back round its panel", now().callout.to.frame);
    await pull(handle("from"), 60, 60, { metaKey: true });
    check(!now().callout.from.on.length && now().callout.from.seen.k === "point", "its start dragged onto the empty page (⌘: nothing taken) starts from that place", J(now().callout.from));
    await pull(handle("from"), -60, -60);
    check(J(now().callout.from.on) === '["coS"]', "and dropped on the object, from that again", J(now().callout.from));
    await pull(handle("turn"), 80, 30, { metaKey: true });
    check(now().callout.to.rot > 5 && now().callout.to.hand && near(now().rot, now().callout.to.rot) && calloutState(now(), it).ok, "its turn handle turns the frame, the lines still going to it", `${now().callout.to.rot}`);
    store.undo();
    await settle();

    // 4. The panel: under the tabs, a tip on every control, and each setting does what it says
    check(drawn() && panel().compareDocumentPosition(document.querySelector("#inspector .insp-panel:not([hidden])")) & Node.DOCUMENT_POSITION_PRECEDING
      && document.querySelector("#inspector .insp-kind").textContent === "Callout" && document.querySelector("#inspector .fuse-section"), "the Callout panel is under the tabs, with the Fuse one under it");
    const bare = [...panel().querySelectorAll(".field, .btn")].filter((x) => !x.closest(".color") && !x.closest(".fuse-round") && !tipOf(x) && !x.closest("[data-tip-name]") && !x.title);
    check(bare.length === 0, "every control says what it does", bare.map((x) => x.textContent).join("; "));
    await set("Lines", "bent");
    check(ends().every((p) => p.length === 3), "With a bend: each line has one corner", J(ends()));
    await set("Bend at", "25");
    check(near(now().callout.lines.bend, 0.25), "and Bend at says where", J(now().callout.lines));
    await set("Lines", "curved");
    check(partOf(now(), "line1").curve === "smooth" && ends()[0].length > 4, "Curved: smooth lines");
    await set("Lines", "straight");
    await press2("Put the lines back");
    check(now().callout.lines.bend === undefined, "Put the lines back forgets the bend", J(now().callout.lines));
    await set("Open between the lines");
    let open = partOf(now(), "open");
    check(open && !partOf(now(), "frame") && open.path.subpaths.length === 1 && !open.path.subpaths[0].cmds.some((c) => c[0] === "Z") && open.path.subpaths[0].cmds.filter((c) => c[0] === "M").length === 1,
      "Open between the lines: the lines and the frame are one open line, with no white shape hiding a side", J(open?.path.subpaths[0].cmds));
    await set("Round joins");
    check(partOf(now(), "open").round_joins > 0, "Round joins rounds where they meet", partOf(now(), "open").round_joins);
    await set("Open between the lines");
    check(partOf(now(), "frame") && near(joinOf(now()).fuse_round, partOf(now(), "frame") ? joinOf(now()).fuse_round : 0) && joinOf(now()).fuse_round > 0, "closed again, the joins stay rounded", joinOf(now()).fuse_round);
    await set("Fill");
    let fill = partOf(now(), "fill", store.items());
    check(fill?.callout_of !== undefined ? store.items().indexOf(fill) < store.items().findIndex((x) => x.id === "coA") : now().items.includes(fill), "Fill puts a colour behind the framed panel, not over it", store.items().map((x) => x.id).join());
    // The callout over the panel it frames: its lines over, its fill still under
    app.run("bringToFront");
    await settle();
    const order = store.items().map((x) => x.id), under = partOf(now(), "fill", store.items());
    check(order.indexOf(now().id) === order.length - 1 && under.callout_of === now().id && order.indexOf(under.id) < order.indexOf("coA"), "brought to the front its lines are over everything, its frame's fill still under the panel", order.join());
    app.run("sendToBack");
    await settle();
    check(!store.items().some((x) => x.callout_of) && partOf(now(), "fill"), "sent to the back it holds its fill itself again", store.items().map((x) => x.id).join());
    await set("Fill");
    await set("Fill between", "solid");
    check(!partOf(now(), "area").fill.gradient && partOf(now(), "area").fill.color === "#d1d1d1", "Plain colour between the lines", J(partOf(now(), "area").fill));
    await set("Fill between", "none");
    check(!partOf(now(), "area"), "Nothing between the lines");
    await set("Fill between", "gradient");
    check(partOf(now(), "area").fill.gradient, "and a fade again", J(partOf(now(), "area")?.fill));
    const dark = () => partOf(now(), "area").fill.gradient.stops.reduce((m, s) => ((s.opacity ?? 1) > (m.opacity ?? 1) ? s : m)).pos, d0 = dark();
    await set("Darkest", d0 < 0.5 ? "frame" : "start");
    check(near(dark(), 1 - d0), "Darkest turns the fade round", dark());
    await set("Line width", "1.5");
    check(["line1", "line2", "frame"].every((k) => partOf(now(), k).stroke.width === 1.5) && !partOf(now(), "area").stroke, "Line width is the lines' and the frame's, not the fill's");
    await set("Double line");
    check(["line1", "line2", "frame"].every((k) => partOf(now(), k).outline?.width > 0) && !partOf(now(), "area").outline, "Double line gives them all an edge");
    await set("Mark", "bracket");
    check(partOf(now(), "mark")?.points.length === 4, "Mark: a bracket on the side the lines leave", J(partOf(now(), "mark")?.points));
    await set("Mark", "none");
    await set("Margin", String(+(8 / ({ cm: 28.3465, mm: 2.83465, in: 72, pt: 1, px: 0.75 }[inspector.units()] || 28.3465)).toFixed(4)));
    check(all(now().callout.to.margin, [8, 8, 8, 8], 0.02), "Margin moves the frame's four sides out", J(now().callout.to.margin));
    const swapFrom = now().callout.from.on.join();
    await press2("Swap ends");
    check(J(now().callout.from.on) === '["coA"]' && now().callout.to.on.join() === swapFrom && calloutState(now(), it).ok, "Swap ends turns it round", J(now().callout));
    store.undo();
    await settle();

    // 5. The Fuse panel is its lines' and frame's
    drawn();
    const fuse = document.querySelector("#inspector .fuse-strip input[type=checkbox]");
    check(fuse?.checked, "Fuse outlines is ticked for a callout");
    fuse.click();
    await settle();
    check(joinOf(now()) && !joinOf(now()).fuse && now().callout, "unticked, its lines and frame overlap, still one callout");
    drawn();
    document.querySelector("#inspector .fuse-strip input[type=checkbox]").click();
    await settle();
    check(joinOf(now()).fuse === true, "and ticked, they're fused again");

    // 6. The next one looks like it; a frame drawn already is taken for its own; a click, then a click
    key("c");
    store.update("Frame", (doc) => doc.pages[store.pageIndex].items.push(rect("coF", 200, 260, 120, 70, { geom: "ellipse", fill: null, stroke: stroke(2, { color: "#aa0000" }) }), rect("coIn", 240, 285, 30, 20)), { select: [] });
    await settle();
    await click([55, 160]);
    check(canvas.calloutFrom?.on.join() === "coS" && canvas.tool === "callout", "a click takes what it starts from", J(canvas.calloutFrom));
    key("Escape");
    check(canvas.tool === "callout" && !canvas.calloutFrom, "Escape lets go of it, keeping the tool");
    await click([55, 160]);
    await click([215, 295]);
    const two = callouts().find((x) => x.callout.to.shape === "oval");
    check(two && !it("coF") && J(two.callout.to.on) === '["coIn"]' && all(two.callout.to.frame, [200, 260, 120, 70], 0.02) && !two.callout.to.hand && partOf(two, "frame").stroke.color === "#aa0000",
      "then a click on an empty ellipse makes that the callout's frame, where it is and as it looked, round what's in it", J(two?.callout));
    check(partOf(two, "line1").stroke.width === 1.5 && partOf(two, "line1").outline, "and its lines look like the last callout's", J(partOf(two, "line1").stroke));

    // 7. Copy and paste, and duplicating with its panels: each goes with its own copies
    store.select(["coS", now().id, "coA"]);
    app.run("duplicate");
    await settle();
    const dup = store.selected().find(isCallout), ids = store.selection;
    check(dup && ids.includes(dup.callout.from.on[0]) && ids.includes(dup.callout.to.on[0]) && dup.callout.from.on[0] !== "coS", "duplicated with what it joins, the copy joins the copies", J(dup?.callout.to.on));
    store.undo();
    await settle();

    // 8. Ungroup: plain objects that look the same; Make permanent: the lines and frame one shape
    store.select([now().id]);
    await settle();
    const seen = canvas.els.get(fusedId(joinOf(now()))).g.querySelector("path").getAttribute("d");
    app.run("ungroup");
    await settle();
    const made = store.selected(), fused = made.find((x) => x.fuse);
    check(made.length === 2 && fused && !J(made).includes('"part"') && !J(made).includes('"callout"') && canvas.els.get(fusedId(fused)).g.querySelector("path").getAttribute("d") === seen,
      "Ungroup gives the fill between and the fused lines and frame, ordinary objects drawn the same", made.map((x) => `${x.type} ${x.fuse}`).join());
    store.undo();
    await settle();
    store.select([now().id]);
    await app.run("fusePermanent");
    await until(() => !store.selected().some(isCallout), 3000);
    await settle();
    check(store.selected().length === 2 && !store.selected().some((x) => x.fuse || x.part) && store.selected().some((x) => x.geom === "custom"), "Make permanent: ordinary objects, the lines and frame merged", store.selected().map((x) => `${x.type} ${x.geom || ""}`).join());
    store.undo();
    await settle();

    // 9. Make callout: from a selection, and from one drawn by hand (Object menu too)
    await plainPage();
    store.select(["coS", "coA", "coB"]);
    check(app.objectMenu().some((x) => x && /^Make callout/.test(x.label)), "Make callout is in an object's menu");
    await app.run("makeCallout");
    await settle();
    check(J(now()?.callout.from.on) === '["coS"]' && now().callout.to.on.length === 2 && all(partOf(now(), "frame").frame, [216, 76, 178, 88]), "Make callout goes from the smallest of what's selected to a frame round the rest", J(now()?.callout));
    await start(rect("coA", 220, 80, 90, 80), rect("coB", 330, 80, 60, 80), rect("hF", 210, 70, 190, 100, { geom: "roundRect", adj: { adj: 0.05 }, fill: null, stroke: stroke(0.75, { dash: "sysDash" }) }),
      line("h1", [[60, 110], [210, 74]]), line("h2", [[60, 130], [210, 166]]), line("hT", [[60, 110], [57, 110]]), line("hU", [[60, 130], [57, 130]]));
    const before = store.items().map((x) => x.id);
    store.select(before.filter((id) => id.startsWith("h")));
    await app.run("makeCallout");
    await settle();
    g = now();
    check(g && J(g.callout.to.on) === '["coA","coB"]' && !it("hF") && !it("h1") && all(partOf(g, "frame").frame, [210, 70, 190, 100], 0.02) && partOf(g, "line1").stroke.dash === "sysDash" && !joinOf(g).fuse,
      "Make callout on a callout drawn by hand makes one of its pieces, where they were, looking as they did", J(g?.callout));
    const [p1, p2] = ends().map((p) => p.map((q) => q.map((v) => Math.round(v * 10) / 10)));
    check(all(p1[0], [60, 110], 1) && all(p2[0], [60, 130], 1) && all(p1.at(-1), [210, 74], 1) && all(p2.at(-1), [210, 166], 1), "its lines run where they ran", J([p1, p2]));
    store.update("Move", () => { it("coB").frame[0] += 40; });
    await settle();
    check(all(now().callout.to.frame, [210, 70, 230, 100], 0.05), "and now its frame follows its panels, as far outside them on each side as it was", now().callout.to.frame);

    // 9a. Copy Style and Paste Style: a callout's whole look onto another, a line's onto its lines, and its line's onto a shape
    await start(rect("coS", 40, 60, 30, 30), rect("coA", 160, 40, 90, 80), rect("coT", 40, 220, 30, 30), rect("coB", 160, 200, 90, 80), line("coL", [[300, 40], [340, 80]], { stroke: stroke(2, { color: "#aa0000" }) }), rect("coR", 300, 200, 40, 40));
    key("c");
    await drag([55, 75], [200, 80]);
    const plain = now().id;
    key("c");
    await drag([55, 235], [200, 240]);
    const dressed = store.selection[0];
    await set("Open between the lines", true);
    await set("Fill", true);
    await set("Corners", 8);
    await set("Line width", 1.5);
    app.copyStyle();
    store.select([plain]);
    app.pasteStyle();
    await settle();
    const [pl, dr] = [findDeep(store.items(), plain), findDeep(store.items(), dressed)];
    check(pl.callout.to.open && pl.callout.to.fill && pl.callout.to.r === 8 && partOf(pl, "open").stroke.width === 1.5 && partOf(pl, "fill", store.items()) && pl.callout.to.on.join() === "coA" && J(pl.callout.from.on) === '["coS"]' && J(partOf(pl, "area").fill) === J(partOf(dr, "area").fill),
      "Paste style gives a callout another's look, where it is", J(pl.callout));
    store.select(["coR"]);
    app.pasteStyle();
    check(it("coR").stroke?.width === 1.5 && it("coR").fill?.color === "#cfe3f5", "and a shape its line, keeping the shape's fill", J(it("coR").stroke));
    store.select(["coL"]);
    app.copyStyle();
    store.select([dressed]);
    app.pasteStyle();
    await settle();
    check(partOf(findDeep(store.items(), dressed), "open").stroke.color === "#aa0000" && partOf(findDeep(store.items(), dressed), "area").fill.gradient, "a line's style goes onto its lines and frame, not the fill between", J(partOf(findDeep(store.items(), dressed), "open").stroke));

    // 9b. To a bracket: right up to it, with no frame, and the next one's frame as the last one was
    await start(rect("coS", 60, 90, 40, 90), rect("coA", 260, 80, 90, 80), rect("coK", 150, 110, 3, 40, { geom: "rightBracket", fill: null, stroke: stroke() }));
    key("c");
    await drag([80, 130], [152.5, 130]);
    g = now();
    check(g && g.callout.to.show === false && all(g.callout.to.frame, [150, 110, 3, 40], 0.02) && !partOf(g, "frame") && all(ends()[0].at(-1), [150, 110], 0.6), "let go on a bracket, the lines go right up to its ends, with no frame", J(g?.callout));
    key("c");
    await drag([152.5, 130], [300, 120]);
    g = callouts().find((x) => x.callout.to.on.join() === "coA");
    check(g && g.callout.to.show !== false && partOf(g, "frame") && all(g.callout.to.frame, [256, 76, 98, 88], 0.02), "and the next one, to a panel, has its frame", J(g?.callout));
    store.select([g.id]);
    await press2("Swap ends");
    check(now() && callouts().find((x) => x.id === g.id).callout.to.show === false, "its ends swapped, it goes right up to the bracket");

    // 9b2. Two ticks under a picture, selected: a press on one starts from both
    await start(line("coT", [[100, 100], [100, 106]]), line("coU", [[160, 100], [160, 106]]), rect("coS", 40, 40, 180, 80), rect("coA", 60, 180, 200, 80));
    store.select(["coT", "coU"]);
    key("c");
    await drag([100, 103], [150, 220]);
    g = store.selected()[0];
    check(isCallout(g) && g.callout.from.on.join() === "coT,coU" && g.callout.to.on.join() === "coA", "several selected, a press on one starts from all of them, whatever lies over it", J(g?.callout));

    // 9c. Working inside a group, to a panel outside it
    await start({ id: "coG", type: "group", name: "", items: [rect("coS", 60, 90, 30, 60), rect("coT", 60, 170, 30, 20)] }, rect("coA", 200, 60, 90, 80), rect("coB", 200, 150, 90, 60));
    store.enterGroup("coG");
    await settle();
    key("c");
    await drag([75, 120], [240, 100]);
    g = store.selected()[0];
    check(isCallout(g) && it("coG").items.includes(g) && g.callout.from.on.join() === "coS" && g.callout.to.on.join() === "coA", "inside a group, a callout goes to a panel outside it", J(g?.callout));
    store.update("Bigger", () => { const c = findDeep(store.items(), g.id).callout; c.to.frame = [195, 55, 100, 160]; c.to.hand = true; c.set = 1; });
    await settle();
    await press2("Frame what’s inside");
    check(findDeep(store.items(), g.id).callout.to.on.join() === "coA,coB" && !findDeep(store.items(), g.id).callout.to.hand, "and Frame what's inside finds the panels there", J(findDeep(store.items(), g.id).callout.to));

    // 10. From a point of a picture, and from a box dragged on one: they keep their place on it
    if (picture) {
      await start(rect("coA", 330, 60, 80, 80));
      await app.placeFiles([picture], [40, 200], false);
      await settle();
      const pic = store.items().find((x) => x.type === "picture"), [x, y, w, hh] = pic.frame, spot = [x + w * 0.3, y + hh * 0.4];
      key("c");
      await drag(spot, [360, 100]);
      const u = now()?.callout.from.at;
      check(u?.k === "point" && near(u.p[0], 0.3, 0.02) && near(u.p[1], 0.4, 0.02), "a press inside a picture starts from that point of it", J(now()?.callout.from));
      store.update("Smaller", () => { it(pic.id).frame = [x, y + 20, w / 2, hh / 2]; });
      await settle();
      check(near(now().callout.from.seen.c[0], x + w * 0.15, 2) && near(now().callout.from.seen.c[1], y + 20 + hh * 0.2, 2), "the picture moved and resized, it's still from that point", J(now().callout.from.seen));
      store.undo();
      store.undo();
      await settle();
      app.run("toolCalloutBox");
      await drag([x + 10, y + 10], [x + 40, y + 30], { metaKey: true });
      check(canvas.tool === "callout" && canvas.calloutFrom?.at?.k === "box", "from an area: a box dragged on the picture marks what it starts from", J(canvas.calloutFrom));
      await click([360, 100]);
      check(now()?.callout.from.at?.k === "box" && now().callout.to.on.join() === "coA" && near(now().callout.from.seen.w, 30, 1), "then a click on a panel frames it", J(now()?.callout.from));
      await set("Where", "oval");
      check(now().callout.from.at.k === "oval" && near(now().callout.from.seen.w, now().callout.from.seen.h, 0.5) && calloutState(now(), it).ok, "the panel changes the box to a circle", J(now().callout.from));
    }
  } finally {
    contextMenu.close?.();
    canvas.setTool("select");
    app.prefs.callout_looks = looks || {};
    app.rememberUi({ callout_looks: looks || {} });
  }
}
