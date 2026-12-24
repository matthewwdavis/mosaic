// The self-test's Callout part (selftest.js: ?only=callout, and in the whole run): the Callout tool, its
// handles, the Callout panel, Make callout, following, stacking, Ungroup and Make permanent, in the editor.
// h: the self-test's helpers {check, until, settle, drag, pointer, key, screenOf}
import { rpc } from "./api.js";
import { calloutState, calloutsIn, isCallout, joinOf, partOf } from "./callout.js";
import { canvas, findDeep } from "./canvas.js";
import { contextMenu } from "./contextmenu.js";
import { fusedId } from "./fuse.js";
import { inspector } from "./inspector.js";
import { store } from "./store.js";
import { calloutPartChecks, calloutRandomChecks } from "./selftest_calloutparts.js";
import { tipOf } from "../../labapp/tips.js";
import { clone } from "./util.js";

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

  if (h.random) {   // (only callouts at random: --only callout --random first,runs,steps)
    try { await calloutRandomChecks(app, { check, settle, now, it, J, start, rect, line, stroke, picture }, h); } finally { app.prefs.callout_looks = looks || {}; }
    return;
  }

  // 12. Leaders: one line from a place to a label, typed right away; its handles, its panel, other kinds, arrows
  // drawn by hand taken over
  const text = (id, x, y, words, extra = {}) => ({ id, type: "shape", geom: "rect", textbox: true, stroke: null, fill: null, rot: 0, frame: [x, y, 30, 8],
    text: { paragraphs: [{ align: "l", runs: [{ t: words, font: "Helvetica", size: 6, color: "#000000", kern: true }] }], insets: [0, 0, 0, 0], wrap: false, anchor: "t", autofit: "shape" }, ...extra });
  const type = async (words) => { await until(() => canvas.editing); canvas.editor.focus(); document.execCommand("insertText", false, words); canvas.commitEdit(); await settle(); await settle(); };
  const leaders = async () => {
    const lineOf = (g = now()) => partOf(g, "line1"), labelOf = (g = now()) => partOf(g, "label"), tip0 = () => lineOf().points[0], tail = () => lineOf().points.at(-1);
    const flat = (p) => canvas.els.get(p)?.words, free = () => start(rect("coA", 60, 60, 60, 80), rect("coB", 330, 80, 60, 80));
    // Where its letters are on the page: [left, top, right, bottom]
    const letters = (id) => { const x = it(id), [l, t, r, b] = flat(id) || [0, 0, 0, 0], [x0, y0, w, h] = x.frame; return [x0 + l, y0 + t, x0 + w - r, y0 + h - b]; };
    await free();
    key("c", { shiftKey: true });
    check(canvas.tool === "callout" && canvas.calloutKind === "leader", "Leader line: ⇧C starts it", canvas.calloutKind);
    await drag([200, 150], [260, 110]);
    let g = now();
    check(g?.callout.kind === "leader" && labelOf() && canvas.editing?.id === labelOf().id || await until(() => canvas.editing?.id === labelOf()?.id), "a drag from a place to where its label goes draws it, its label ready to type in", J(g?.callout));
    await type("Graft union");
    g = now();
    const st = lineOf().stroke, o = lineOf().outline;
    check(st.color === "#ffffff" && o.color === "#000000" && lineOf().curve === "smooth" && lineOf().arrow_start?.type === "triangle" && !lineOf().arrow_end, "the first one: a white curved arrow with a black outline", J([st, o, lineOf().arrow_start]));
    let w = letters(labelOf().id);
    check(near(tip0()[0], 200) && near(tip0()[1], 150) && near(tail()[0], w[0] - 1.5, 0.05) && near(tail()[1], (w[1] + w[3]) / 2, 0.05), "its arrowhead on the point, its other end just left of the middle of the letters", J([tip0(), tail(), w]));
    check(store.undo() && store.undo() && !now() && store.redo() && store.redo() && labelOf().text.paragraphs[0].runs[0].t === "Graft union", "drawn and typed: two steps to undo", "");
    await settle();

    // Its label moves with it, and its point stays on an object; words added keep the end the line is at
    store.select([now().id]);
    const [lx, ly] = labelOf().frame;
    await drag([w[0] + 8, (w[1] + w[3]) / 2], [w[0] + 38, (w[1] + w[3]) / 2 + 20]);
    check(near(labelOf().frame[0], lx + 30, 8) && near(labelOf().frame[0] - lx, tip0()[0] - 200, 0.01) && near(labelOf().frame[1] - ly, tip0()[1] - 150, 0.01), "dragged, a leader from a place on the page moves whole", J([labelOf().frame, tip0()]));
    await free();
    key("c", { shiftKey: true });
    await drag([90, 100], [40, 180], {});
    await type("Jar");
    check(now().callout.from.on.join() === "coA" && !now().callout.from.at && near(lineOf().points[0][1], 140, 1) || J(now()?.callout.from), "from a shape, it points at the whole of it, its end on the outline", J([now().callout.from, tip0()]));
    const right = letters(labelOf().id);
    store.select([now().id]);
    await drag([(right[0] + right[2]) / 2, (right[1] + right[3]) / 2], [(right[0] + right[2]) / 2 + 160, (right[1] + right[3]) / 2 - 80]);
    check(near(tip0()[0], 120, 1) && tail()[0] > 150, "its label dragged to the other side, the line leaves its shape and its label on the sides that face", J([tip0(), tail(), labelOf().frame]));
    store.update("Move", () => { it("coA").frame = [60, 20, 60, 80]; });
    await settle();
    check(near(tip0()[0], 120, 1) && tip0()[1] < 100 && tip0()[1] > 20, "the shape moved, the line follows it", J(tip0()));

    // Text growing where it's right of its line: the end at the line stays
    await start(rect("coB", 330, 80, 60, 80));
    key("c", { shiftKey: true });
    await drag([260, 100], [180, 124]);
    await type("Rootstock of the tree");
    w = letters(labelOf().id);
    check(near(w[2], 178.5, 1.6) && w[0] < 150 && near(tail()[0], w[2] + 1.5, 0.05), "a label left of its point grows to the left as it's typed", J([w, tail()]));

    // The curve by its handle: more, to the other side, and back by a double-click
    store.select([now().id]);
    let hd = handle("bow"), was = clone(now().callout.lines), down = tail()[1];
    await pull(hd, 0, 30);
    check(now().callout.lines.way && canvas.calloutHandles(now()).find((x) => x.part === "bow").at[1] > hd.at[1] + 8, "the curve's handle dragged across the line curves it the other way", J([was, now().callout.lines]));
    canvas.resetCalloutHandle(now(), handle("bow"));
    await settle();
    check(!now().callout.lines.way && near(now().callout.lines.bow, 0.18, 1e-6), "double-clicked, it's an even curve again", J(now().callout.lines));
    hd = handle("place");
    await pull(hd, -20, -12, { metaKey: true });
    check(now().callout.to.place?.[0] === 0 && tail()[1] < w[1], "its end dragged round over the label leaves from there", J([now().callout.to.place, tail(), w]));
    canvas.resetCalloutHandle(now(), handle("place"));
    await settle();
    check(!now().callout.to.place && near(tail()[1], down, 0.1), "and double-clicked, from the middle of the side again", J(tail()));

    // Its panel: an elbow at an angle, a dot, the gap, the way of the curve
    await set("Line", "bent");
    await set("Elbow", "60");
    const p = lineOf().points, turn = (Math.abs(Math.atan2(p[0][1] - p[1][1], p[0][0] - p[1][0]) - Math.atan2(p[1][1] - p[2]?.[1], p[1][0] - p[2]?.[0])) * 180) / Math.PI;
    check(p.length === 3 && near(turn, 60, 0.05) && near(p[1][1], p[2][1]), "an elbow: straight out of its label, then at the angle chosen", J([p, turn]));
    await pull(handle("bow"), 8, 0, { metaKey: true });
    check(Number.isFinite(now().callout.lines.stub) && now().callout.lines.angle === undefined, "the elbow dragged with ⌘ held takes any angle", J(now().callout.lines));
    await set("At the point", "oval");
    check(lineOf().arrow_start?.type === "oval", "a dot at the point", J(lineOf().arrow_start));
    await set("Gap at the label", "4");
    w = letters(labelOf().id);
    check(near(tail()[0], w[2] + 4, 0.05), "the gap at its label as set", J([tail(), w]));
    await set("Line", "curved");
    const side = Math.sign(now().callout.way);
    await press2("Curve the other way");
    check(Math.sign(now().callout.way) === -side, "Curve the other way", J(now().callout));
    // The next one looks like it
    key("c", { shiftKey: true });
    await drag([260, 220], [300, 200]);
    await type("Second");
    g = store.selected()[0];
    check(isCallout(g) && lineOf(g).arrow_start?.type === "oval" && near(g.callout.to.gap, 4) && callouts().length === 2, "the next leader looks like the last", J([g?.callout, lineOf(g)?.arrow_start]));
    app.run("copyStyle");
    store.update("Red", () => { lineOf(store.item(g.id)).stroke.color = "#ff0000"; });
    await settle();
    await press2("Match leaders");
    check(callouts().every((x) => lineOf(x).stroke.color === "#ff0000") && callouts().some((x) => labelOf(x).text.paragraphs[0].runs[0].t === "Rootstock of the tree"), "Match leaders gives the others on the page its look, their words as they are", "");

    // A press in the empty room of a text box isn't on its words
    await start(rect("coA", 60, 60, 60, 80, { fill: { color: "#dddddd", opacity: 1 } }), { ...text("coT", 70, 70, "x"), frame: [70, 70, 40, 40], text: { ...text("coT", 0, 0, "x").text, insets: [2, 2, 2, 2], wrap: true, anchor: "ctr", autofit: "none", paragraphs: [{ align: "ctr", runs: [{ t: "x", font: "Helvetica", size: 6, color: "#000000", kern: true }] }] } });
    key("c", { shiftKey: true });
    await drag([75, 75], [40, 40]);
    await type("Beside words");
    check(now().callout.from.on.join() === "coA", "pressed in the empty room of a text box, it starts from what’s under that", J(now().callout.from));

    // To a label that's there: it follows it; taken in and let out again; Escape without typing leaves no label
    await start(rect("coA", 60, 60, 60, 80), text("coT", 200, 60, "Break"));
    key("c", { shiftKey: true });
    await drag([90, 100], [206, 64]);
    g = now();
    check(g.callout.to.on.join() === "coT" && !labelOf() && near(tail()[0], letters("coT")[0] - 1.5, 0.05), "let go on a text box, it goes to its letters", J([g.callout.to, tail()]));
    store.update("Move", () => { it("coT").frame[1] = 150; });
    await settle();
    check(near(tail()[1], (letters("coT")[1] + letters("coT")[3]) / 2, 0.05) || tail()[1] < letters("coT")[1], "and follows it", J(tail()));
    await pull(handle("place"), 14, 0, { metaKey: true });
    const over = now().callout.to;
    check(over.spot && over.on.join() === "coT" && !over.place && tail()[0] > letters("coT")[0], "with ⌘ held its end goes over the words, to that place on them", J([over, tail()]));
    await pull(handle("to"), 6, 0);
    check(!now().callout.to.spot && now().callout.to.on.join() === "coT" && near(tail()[0], letters("coT")[0] - 1.5, 0.05), "and without, back to their edge", J([now().callout.to, tail()]));
    await set("Label moves with the line", true);
    check(labelOf()?.id === "coT" && now().callout.to.label && store.items().length === 2, "its label taken in moves with it", J(store.items().map((x) => x.id)));
    await set("Label moves with the line", false);
    check(!labelOf() && it("coT") && store.items().length === 3 && now().callout.to.on.join() === "coT", "and let out, it's an object of its own again", J(store.items().map((x) => x.id)));
    const kept = J(lineOf().points);
    store.undo(); store.undo(); await settle();
    check(J(lineOf().points) === kept, "nothing else changed by either", "");

    // Other kinds and back
    await app.calloutKind("flare");
    await settle();
    check(now().callout.kind === "flare" && now().callout.to.on.join() === "coT" && partOf(now(), "frame") && !partOf(now(), "line1").arrow_start && lineOf().stroke.color === "#ffffff", "as flaring lines: a frame round its label, its line's look without the arrowhead", J([now().callout, lineOf()]));
    app.calloutKind("leader");
    await settle();
    check(now().callout.kind === "leader" && now().callout.to.on.join() === "coT" && lineOf().arrow_start?.type === "triangle" && now().items.length === 1, "and back: the line to the label, with its arrowhead", J([now().callout, now().items.map((x) => x.part)]));
    app.calloutKind("zoombox");
    await settle();
    check(now().callout.kind === "zoombox" && partOf(now(), "line2"), "as a zoom", J(now().callout));
    app.calloutKind("leader");
    await settle();
    check(partOf(now(), "line1") && !partOf(now(), "line2"), "and a leader again", J(now().callout));

    await free();
    key("c", { shiftKey: true });
    await drag([200, 150], [260, 110]);
    await until(() => canvas.editing);
    canvas.commitEdit();
    await settle();
    check(now() && !labelOf() && !now().callout.to.label && lineOf() && store.items().length === 3, "Escape before typing leaves the line, without a label", J(now()?.callout));
    store.select([now().id]);
    await press2("Add a label");
    await type("Here");
    check(labelOf()?.text.paragraphs[0].runs[0].t === "Here", "and its panel adds one", "");
    store.select([now().id]);
    app.run("duplicate");
    await settle();
    check(callouts().length === 2 && partOf(callouts()[1], "label").id !== partOf(callouts()[0], "label").id, "duplicated with its label", "");
    app.run("ungroup");
    await settle();
    check(store.selected().length === 2 && store.selected().map((x) => x.type).join() === "line,shape" && store.selected().every((x) => !x.part), "Ungroup: an arrow and its label, ordinary objects", J(store.selected().map((x) => [x.type, x.part])));

    // Flipped, turned and copied with what it points at, it's the same leader; Paste style; opened again
    await free();
    key("c", { shiftKey: true });
    await drag([90, 100], [200, 60]);
    await type("Vein");
    store.select([now().id]);
    await pull(handle("bow"), 6, 24, { metaKey: true });
    store.select([now().id, "coA"]);
    let c0 = clone(callouts()[0].callout), len0 = Math.hypot(...[0, 1].map((i) => lineOf(callouts()[0]).points[0][i] - lineOf(callouts()[0]).points.at(-1)[i]));
    app.flipItems("Flip", [now()?.id || callouts()[0].id, "coA"], 0);
    await settle();
    let c1 = callouts()[0];
    check(c1.callout.lines.way === -c0.lines.way && near(Math.hypot(...[0, 1].map((i) => lineOf(c1).points[0][i] - lineOf(c1).points.at(-1)[i])), len0, 1), "flipped with its object, it curves the other way, as long as it was", J([c0.lines, c1.callout.lines, len0]));
    app.run("duplicate");
    await settle();
    const [, copy] = callouts();
    check(copy && copy.callout.from.on[0] !== "coA" && it(copy.callout.from.on[0]), "copied with what it points at, the copy points at the copy", J(copy?.callout.from));
    store.update("Red", () => { lineOf(c1).stroke.color = "#ff0000"; });
    store.select([c1.id]);
    app.copyStyle();
    store.select([copy.id]);
    app.pasteStyle();
    await settle();
    check(lineOf(it(copy.id)).stroke.color === "#ff0000" && labelOf(it(copy.id)).text.paragraphs[0].runs[0].t === "Vein", "Paste style gives a leader another's line, its words as they are", J(lineOf(it(copy.id)).stroke));
    const saved = J(store.items()), again = JSON.parse(J(store.doc));
    store.setDoc(again);
    await settle();
    await settle();
    check(J(store.items()) === saved, "opened again, nothing about it changes", "");

    // Make callout: text and an object; an arrow drawn by hand, in the same place
    await start(rect("coA", 60, 60, 60, 80), text("coT", 200, 60, "Break"));
    store.select(["coA", "coT"]);
    app.run("makeCallout");
    await settle();
    check(now()?.callout.kind === "leader" && now().callout.from.on.join() === "coA" && now().callout.to.on.join() === "coT", "Make callout on an object and its text: a leader between them", J(now()?.callout));
    const arc = { id: "coX", type: "shape", geom: "arc", frame: [118, 62, 70, 60], rot: 12, flip_h: false, flip_v: false, fill: null, stroke: stroke(0.75, { color: "#ffffff" }), outline: { color: "#000000", width: 0.75, opacity: 1 }, adj: { adj1: 200, adj2: 300 }, arrow_start: { type: "triangle", w: "xs", len: "xs" }, arrow_end: null };
    await start(rect("coA", 60, 60, 60, 80), text("coT", 200, 60, "Break"), arc);
    const drawn0 = canvas.els.get("coX").bbox;
    store.select(["coX"]);
    app.run("makeCallout");
    await settle();
    const drawn1 = canvas.els.get(lineOf()?.id)?.bbox;
    check(now()?.callout.kind === "leader" && !it("coX") && drawn1 && drawn0.every((v, i) => near(v, drawn1[i], 0.25)), "an arrow drawn by hand becomes a leader in the same place", J([drawn0, drawn1, now()?.callout]));
    // The menu, and a leader's label found by a double-click
    await start(rect("coB", 330, 80, 60, 80));
    app.run("toolLeader");
    await click([200, 150]);
    check(canvas.calloutFrom && canvas.tool === "callout", "a click chooses what it points at", "");
    await click([240, 120]);
    await type("Two clicks");
    w = letters(labelOf().id);
    const mid = screenOf((w[0] + w[2]) / 2, (w[1] + w[3]) / 2);
    canvas.doubleClick({ clientX: mid[0], clientY: mid[1], target: canvas.stage, preventDefault() {}, shiftKey: false });
    await settle();
    check(canvas.editing?.id === labelOf().id, "a double-click on its label types in it", J(canvas.editing?.id));
    canvas.commitEdit();
    await settle();
    check(calloutsIn(store.items()).length === 1 && canvas.els.get(labelOf().id)?.g.isConnected, "and leaves it there", "");
  };

  // 13. Brackets and braces along what they span: the tool, handles, panel, label, other kinds, one drawn by hand
  const brackets = async (pic) => {
    const one = (g = now()) => partOf(g, "brace1"), two = (g = now()) => partOf(g, "brace2"), lineOf = (g = now()) => partOf(g, "line1"), labelOf = (g = now()) => partOf(g, "label");
    const at = (end = "from") => calloutState(now(), (id) => store.item(id)).braces[end], tool = () => app.run("toolCalloutBracket"), hdl = (part, end = "from", k = null) => canvas.calloutHandles(now()).find((x) => x.part === part && x.end === end && (k === null || x.k === k));
    const row = () => start(rect("coA", 60, 60, 60, 40), rect("coB", 60, 110, 60, 30), rect("coC", 60, 150, 60, 50), rect("coP", 260, 90, 90, 80));
    await row();
    tool();
    check(canvas.tool === "callout" && canvas.calloutKind === "bracket", "Bracket: the menu's entry starts it", canvas.calloutKind);
    await drag([124, 61], [125, 199]);
    check(canvas.tool === "callout" && canvas.calloutFrom?.on.join() === "coA,coB,coC", "a drag beside a row of objects spans all of them", J(canvas.calloutFrom));
    await click([160, 130]);
    let g = now();
    check(g?.callout.kind === "bracket" && one() && !lineOf() && !two() && g.items.length === 1, "then a click on the side it goes on draws it, by itself", J(g?.callout));
    check(one().geom === "rightBracket" && all(at().ends.flat(), [122, 60, 122, 200], 0.02) && all(at().tip, [125, 130], 0.02) && one().stroke.width === 0.75 && one().stroke.color === "#000000" && !one().outline, "the first: a plain square bracket, 2 pt off them and 3 pt deep", J([one(), at()]));
    check(store.undo() && !now() && store.redo() && !!now(), "drawn: one step to undo", "");
    await settle();
    store.update("Taller", () => { it("coC").frame[3] = 80; });
    await settle();
    check(all(at().ends.flat(), [122, 60, 122, 230], 0.02), "one of them made taller, it spans them still", J(at().ends));
    store.undo();
    await settle();

    // Its handles: an end along the side, onto an edge; the tip along it, and deeper; back by a double-click
    store.select([now().id]);
    await pull(hdl("span", "from", 0), 0, 48);
    check(now().callout.from.at?.k === "stretch" && near(at().ends[0][1], 110, 0.05) && near(at().ends[1][1], 200, 0.05), "an end dragged along the side pulls onto an object's edge: part of the side", J([now().callout.from, at().ends]));
    await pull(hdl("span", "from", 1), 0, -17, { metaKey: true });
    check(near(at().ends[1][1], 183, 0.6) && near(at().ends[0][1], 110, 0.05), "with ⌘ held it goes anywhere", J(at().ends));
    await pull(hdl("tip"), 0, 20);
    check(near(at().tip[1], 166.5, 1) && Number.isFinite(now().callout.bracket.tip) && now().callout.bracket.depth === undefined, "the tip dragged along the bracket stays there, as deep", J([at().tip, now().callout.bracket]));
    await pull(hdl("tip"), 15, 0);   // (well past the 6 CSS px that count as across, whatever zoom the page fits the window at)
    check(near(at().depth, 18, 0.6), "and dragged out, the bracket is deeper", J([now().callout.bracket, at().depth, canvas.k]));
    canvas.resetCalloutHandle(now(), hdl("tip"));
    await settle();
    check(now().callout.bracket.tip === undefined && near(at().tip[1], (at().ends[0][1] + at().ends[1][1]) / 2, 0.01), "double-clicked, the tip is in the middle", J(now().callout.bracket));
    canvas.resetCalloutHandle(now(), hdl("span", "from", 1));
    await settle();
    check(!now().callout.from.at && all([at().ends[0][1], at().ends[1][1]], [60, 200], 0.02), "and an end, the bracket goes along all of the side", J([now().callout.from, at().ends]));

    // Its panel: shape, side, depth, gap, tip, its label, what goes on from the tip
    await set("Shape", "brace");
    check(one().geom === "rightBrace" && near(at().depth, 6), "as a brace", J(one()));
    await set("Side", "3");
    check(at().n[0] < -0.99 && near(at().ends[0][0], 58, 0.02) && one().rot === 180, "on the other side", J([at(), one().rot]));
    await set("Side", "1");
    await set("Depth", "8");
    await set("Gap", "-1");
    await set("Tip at", "25");
    check(near(at().depth, 8) && near(at().ends[0][0], 119, 0.02) && near(at().tip[1], 95, 0.02) && near(one().adj.adj2, 0.25, 1e-5), "depth, gap and tip as typed", J([at(), one()]));
    await set("Tip at", "");
    check(near(at().tip[1], 130, 0.02), "the tip's box emptied, it's the middle again", J(at().tip));
    await set("Label", true);
    await type("Rootstocks");
    const letters = () => { const x = labelOf(), [l, t, r, b] = canvas.els.get(x.id)?.words || [0, 0, 0, 0], [x0, y0, w, h] = x.frame; return [x0 + l, y0 + t, x0 + w - r, y0 + h - b]; };
    let w = letters();
    check(near(w[0], at().tip[0] + 1.5, 0.05) && near((w[1] + w[3]) / 2, at().tip[1], 0.05), "a label, its letters just off the tip and level with it", J([w, at().tip]));
    store.update("Move", () => { for (const id of ["coA", "coB", "coC"]) it(id).frame[1] += 20; });
    await settle();
    w = letters();
    check(near((w[1] + w[3]) / 2, 150, 0.05), "it goes where the bracket does", J(w));
    store.undo();
    await settle();
    store.select([now().id]);
    w = letters();
    await drag([(w[0] + w[2]) / 2, (w[1] + w[3]) / 2], [(w[0] + w[2]) / 2 + 30, (w[1] + w[3]) / 2 + 25]);
    let v = letters();
    check(near(v[0] - w[0], 30, 0.6) && near(v[1] - w[1], 25, 0.6) && near(at().tip[1], 130, 0.02) && now().callout.label.off, "the label dragged by itself stays off the tip by as much", J([w, v, now().callout.label]));
    await set("From the tip", "line");
    check(lineOf() && all(lineOf().points[0], at().tip, 0.02) && near(lineOf().points.at(-1)[0], letters()[0] - 1.5, 0.6), "a line from its tip to the label", J([lineOf()?.points, letters()]));
    check(joinOf(now())?.fuse && one().part === "brace1", "joined to the bracket", J(joinOf(now())?.items.map((x) => x.part)));
    await press2("Put the label back");
    v = letters();
    check(near(v[0], at().tip[0] + 14 + 1.5, 0.6) && near((v[1] + v[3]) / 2, 130, 0.05), "Put the label back: straight out, with room for the line", J([v, at().tip]));
    await set("Label", false);
    check(!labelOf() && store.items().filter((x) => x.textbox).length === 1 && lineOf(), "without its label, that's an object of its own and the line stays", J(store.items().map((x) => x.id)));

    // Towards a panel: a line to it, then lines to a frame round it; on the panel, and on both
    await row();
    app.prefs.callout_looks = {};
    tool();
    await click([90, 125]);
    check(canvas.calloutFrom?.on.join() === "coB" && !canvas.calloutFrom.at, "a click on an object spans a side of it", J(canvas.calloutFrom));
    await click([300, 130]);
    check(now()?.callout.to.on.join() === "coP" && at().n[0] > 0.99 && !lineOf(), "then a click on another has it open towards that", J(now()?.callout));
    await set("From the tip", "line");
    check(near(lineOf().points.at(-1)[0], 260, 0.02) && all(lineOf().points[0], at().tip, 0.02), "a line to it", J(lineOf().points));
    store.update("Move", () => { it("coP").frame = [60, 240, 90, 80]; });
    await settle();
    check(at().n[1] > 0.99 && near(lineOf().points.at(-1)[1], 240, 0.02), "moved below, the bracket goes on the side that faces it", J([at().n, lineOf()?.points]));
    await set("From the tip", "flare");
    g = now();
    check(partOf(g, "frame") && all(g.callout.to.frame, [56, 236, 98, 88], 0.02) && partOf(g, "line2") && partOf(g, "area") && all([...lineOf().points[0], ...partOf(g, "line2").points[0]].sort((a, b) => a - b), [60, 120, 145, 145], 0.02), "lines from its two ends to a frame round it, a fade between", J([lineOf()?.points, partOf(g, "line2")?.points]));
    await set("From the ends of the bracket", false);
    check(all(lineOf().points[0], at().tip, 0.02) && all(partOf(now(), "line2").points[0], at().tip, 0.02), "or both from its tip", J(lineOf().points));
    await set("Is on", "to");
    check(!one() && two() && !partOf(now(), "frame") && at("to").n[1] < -0.99 && near(at("to").ends[0][1], 238, 0.02), "on what it goes to, in the frame's place", J([now().callout, two()?.frame]));
    await set("From the tip", "line");
    await set("Is on", "both");
    check(one() && two() && all(lineOf().points[0], at().tip, 0.02) && all(lineOf().points.at(-1), at("to").tip, 0.02), "one on each, a line from tip to tip", J(lineOf()?.points));
    await pull(hdl("span", "to", 1), -45, 0);
    check(now().callout.bracket.to.span?.[1] < 0.6 && near(at("to").long, 45, 1), "the other's end dragged, it spans part of that side", J(now().callout.bracket));
    await press2("Let go of it");
    check(!now().callout.to.on.length && one() && !two() && lineOf(), "let go of, it's on what it spans, its line where that was", J(now().callout));

    // The next is like the last; Copy style, Match brackets; other kinds and back
    tool();
    await click([90, 80]);
    key("Enter");
    await settle();
    g = store.selected()[0];
    check(isCallout(g) && callouts().length === 2 && lineOf(g) && g.callout.from.on.join() === "coA", "Enter puts it where there's more room, looking like the last", J(g?.callout));
    await set("Shape", "round");
    await set("Line colour", "#0072b2");
    app.calloutNow();
    await press2("Match brackets");
    check(callouts().every((x) => one(x).stroke.color === "#0072b2" && x.callout.bracket.shape === "round"), "Match brackets gives the others on the page its look", J(callouts().map((x) => x.callout.bracket)));
    store.update("One", (doc) => { const l = doc.pages[store.pageIndex].items; l.splice(l.findIndex((x) => isCallout(x) && x.id !== g.id), 1); }, { select: [g.id] });
    await settle();
    const was = J(now().callout.from);
    app.calloutKind("leader");
    await settle();
    check(now().callout.kind === "leader" && lineOf() && !one(), "as a leader, its line points at what it spanned", J(now().callout));
    app.calloutKind("bracket");
    await settle();
    check(now().callout.kind === "bracket" && one().stroke.color === "#0072b2" && J(now().callout.from.on) === J(JSON.parse(was).on), "and a bracket again, on that", J(now().callout));
    app.calloutKind("flare");
    await settle();
    check(now().callout.kind === "flare" && !one() && partOf(now(), "frame") && partOf(now(), "line2"), "as flaring lines", J([now().callout, now().items.map((x) => x.part)]));
    app.calloutKind("bracket");
    await settle();
    check(one() && now().callout.bracket.go === "flare" && partOf(now(), "frame"), "and back, its lines to the frame still", J(now().callout));

    // On the empty page, level; turned and mirrored with others; copied; opened again; Ungroup
    await start(rect("coP", 260, 90, 90, 80));
    tool();
    await drag([80, 150], [160, 152]);
    check(canvas.calloutFrom && !canvas.calloutFrom.on.length && canvas.calloutFrom.seen.rot === 0 && near(canvas.calloutFrom.seen.w, 80, 0.6), "a drag on the empty page, level where it was nearly that", J(canvas.calloutFrom));
    await click([120, 200]);
    store.select([now().id]);
    await set("Shape", "brace");
    await set("Tip at", "30");
    check(at().n[1] > 0.99 && near(at().tip[0], at().ends.map((q) => q[0]).sort((a, b) => a - b)[0] + 24, 0.3), "below it, where the click was; its tip 30% from the left", J(at()));
    const tip0 = at().tip[0], span0 = at().ends.map((q) => q[0]);
    app.flipItems("Flip", [now().id], 0);
    await settle();
    check(near(at().tip[0], span0[0] + span0[1] - tip0, 0.02) && at().n[1] > 0.99, "flipped, its tip is as far from the other end", J([tip0, span0, at().tip]));
    await set("Label", true);
    await type("Trunk");
    app.run("duplicate");
    await settle();
    check(callouts().length === 2 && labelOf(callouts()[1]).id !== labelOf(callouts()[0]).id, "duplicated with its label", "");
    const saved = J(store.items()), again = JSON.parse(J(store.doc));
    store.setDoc(again);
    await settle();
    await settle();
    check(J(store.items()) === saved, "opened again, nothing about it changes", "");
    store.select([callouts()[1].id]);
    app.run("ungroup");
    await settle();
    check(store.selected().map((x) => x.geom).join() === "rightBrace,rect" && store.selected().every((x) => !x.part), "Ungroup: a brace and its label, ordinary objects", J(store.selected().map((x) => [x.type, x.geom, x.part])));

    // One drawn by hand becomes a callout in the same place, with text beside it its label; a significance bracket doesn't
    const hand = { ...rect("coX", 128, 60, 6, 140, { geom: "rightBrace", fill: null, stroke: stroke(1, { color: "#d55e00" }), adj: { adj1: 0.4, adj2: 0.4 } }) };
    await start(rect("coA", 60, 60, 60, 40), rect("coB", 60, 110, 60, 30), rect("coC", 60, 150, 60, 50), hand, text("coT", 137, 112, "Clones"));
    await until(() => canvas.els.get("coT")?.words);
    const [box0, text0] = [canvas.els.get("coX").bbox, clone(it("coT").frame)];
    store.select(["coX", "coT"]);
    app.run("makeCallout");
    await settle();
    g = now();
    check(g?.callout.kind === "bracket" && one()?.id === "coX" && labelOf()?.id === "coT" && g.callout.from.on.join() === "coA,coB,coC", "Make callout on a brace drawn by hand and its text: a bracket on what it's beside", J(g?.callout));
    check(canvas.els.get("coX").bbox.every((x, i) => near(x, box0[i], 0.02)) && all(labelOf().frame, text0, 0.01), "in the same place", J([box0, canvas.els.get("coX")?.bbox, text0, labelOf()?.frame]));
    store.update("Taller", () => { it("coC").frame[3] = 70; });
    await settle();
    check(near(at().ends[1][1], 220, 0.02), "and it follows them now", J(at().ends));

    // Its look onto another; turned with what it spans; a significance bracket isn't one of these
    store.select([now().id]);
    app.copyStyle();
    await start(rect("coA", 60, 60, 60, 40), rect("coP", 260, 60, 60, 40));
    app.prefs.callout_looks = {};
    app.addBracket({ on: ["coA"] }, { side: 1 });
    await settle();
    store.select([callouts()[0].id]);
    app.pasteStyle();
    await settle();
    check(one(callouts()[0]).geom === "rightBrace" && one(callouts()[0]).stroke.color === "#d55e00" && callouts()[0].callout.from.on.join() === "coA", "Paste style gives a bracket another's shape and line, where it is", J(callouts()[0]?.callout));
    store.select(["coA", callouts()[0].id]);
    app.turnItems("Rotate", ["coA", callouts()[0].id], 30);
    await settle();
    store.select([callouts()[0].id]);
    check(near(at().n[0], Math.cos(Math.PI / 6), 0.01) && near(at().n[1], 0.5, 0.01) && near(at().long, 40, 0.05), "turned with what it's on, it stays on that side of it", J(at()));
    const stars = { id: "coS", type: "bracket", frame: [60, 20, 100, 14], rot: 0, stroke: stroke(0.75), label: "***", size: 8, font: "Helvetica" };
    await start(rect("coA", 60, 60, 60, 40), rect("coB", 130, 60, 60, 40), stars);
    const stood = J(it("coS"));
    store.select(["coS"]);
    app.run("makeCallout");
    await settle();
    check(!callouts().length && J(it("coS")) === stood, "a significance bracket isn't taken for one", J(store.items().map((x) => x.type)));
    key("Escape");
    canvas.setTool("select");

    // The menu, and the panel at its narrowest
    await start();
    document.querySelector('#ribbon [aria-label="More ways to make a callout"]').click();
    const entry = [...document.querySelectorAll(".context-menu .menu-item")].find((m) => m.textContent.includes("Bracket or brace"));
    check(!!entry, "Bracket or brace is in Callout’s menu", "");
    contextMenu.close?.();
    if (pic) {
      store.update("Picture", (doc) => doc.pages[store.pageIndex].items.push(clone(pic)));
      await settle();
      const [x, y, pw, ph] = pic.frame;
      tool();
      await drag([x + 10, y + ph * 0.2], [x + 10, y + ph * 0.8], { metaKey: false });
      check(canvas.calloutFrom?.on.join() === pic.id && canvas.calloutFrom.at?.k === "stretch", "a drag on a picture spans that stretch of it", J(canvas.calloutFrom));
      await click([x - 14, y + ph / 2]);
      check(now() && at().n[0] < -0.99, "and a click beside it, on that side", J(now()?.callout));
      const s0 = clone(at().ends);
      store.update("Smaller", () => { it(pic.id).frame = [x, y, pw / 2, ph / 2]; });
      await settle();
      check(near(at().ends[0][1] - y, (s0[0][1] - y) / 2, 0.05) && near(at().ends[1][1] - y, (s0[1][1] - y) / 2, 0.05), "the picture resized, it's on the same part of it", J([s0, at().ends]));
    }
  };

  // 11. Zooms: an area of a picture marked with a box or a circle, an empty frame of its shape, and lines along the
  // outside of both; the area enlarged in the frame; Zoom insets converted
  const zooms = async (pic) => {
    const [px, py, pw, ph] = pic.frame, only = () => start(clone(pic), rect("coA", 330, 60, 80, 80), rect("coR", 330, 160, 60, 60, { geom: "ellipse" })), part = (name) => partOf(now(), name);
    const kids = () => now().items.map((k) => k.part).join(), square = (f) => near(f[2], f[3], 0.02), ratio = (f) => f[3] / f[2];
    const doc = store.doc.assets;   // (a new document's own has none)
    const again = async () => { await only(); Object.assign(store.doc.assets, doc); store.changed?.(); await settle(); };
    const mark = async (cmd, x = 10, y = 10, w = 40, hh = 24) => { app.run(cmd); await drag([px + x, py + y], [px + x + w, py + y + hh], { metaKey: true }); };

    // A box, and Enter: the frame goes beside the picture
    await again();
    await mark("toolCalloutBox");
    const ghosts = document.querySelectorAll(".callout-ghost").length;
    check(canvas.calloutFrom?.on.join() === pic.id && ghosts >= 4, "a zoom's area marked, it shows where its frame goes by itself", `${J(canvas.calloutFrom)} ${ghosts}`);
    key("Enter");
    await settle();
    let g = now(), f = g?.callout.to.frame;
    check(g?.callout.kind === "zoombox" && !g.callout.to.on.length && (f[0] >= px + pw || f[1] >= py + ph) && near(ratio(f), 0.6, 0.01) && kids() === "area,join" && canvas.tool === "select",
      "Enter puts an empty frame beside the picture, in the area's proportions", J(g?.callout));
    const l = ends(), m = part("mark").frame, sq = part("frame");
    check(all(m, [px + 10, py + 10, 40, 24], 1) && sq.geom === "rect" && !sq.fill && l.every((p) => near(p[0][0], m[0], 0.05) || near(p[0][0], m[0] + m[2], 0.05)) && part("mark").stroke.width === 0.75,
      "the first is plain: the area outlined, a frame with the same square corners, lines from corner to corner", `${m} ${J(l)}`);

    // Its panel: the area's shape changes the frame's while that's empty, and the kind
    await set("Area", "circle");
    check(now().callout.kind === "zoomcircle" && square(now().callout.from.seen.w ? [0, 0, now().callout.from.seen.w, now().callout.from.seen.h] : []) && part("frame").geom === "ellipse" && square(part("frame").frame), "a circle for its area: its empty frame's a circle too, and it's a zoom circle", J(now().callout));
    await set("Area", "round");
    check(now().callout.kind === "zoombox" && part("mark").geom === "roundRect" && near(part("mark").adj.adj, part("frame").adj.adj, 0.002), "rounded, both have corners rounded alike", J([part("mark").adj, part("frame").adj]));
    await set("Shape", "oval");
    await set("Area", "rect");
    check(part("frame").geom === "ellipse" && part("mark").geom === "rect" && !now().callout.to.like, "a frame given a shape of its own keeps it", part("frame").geom);
    await set("Shape", "like");
    check(part("frame").geom === "rect", "and takes the area's again");

    // On the page: the area's round handle and its outline move it, its corners resize it
    const was = [...now().callout.from.at.b], u = 1 / pw;
    await pull(handle("from"), 20, 0, { metaKey: true });
    check(near(now().callout.from.at.b[0] - was[0], 20 * u, 0.01) && near(now().callout.from.at.b[2] - now().callout.from.at.b[0], was[2] - was[0], 1e-4) && now().callout.from.on.join() === pic.id, "its round handle moves the area on the picture, as large as it was", J(now().callout.from.at));
    const edge = part("mark").frame, at = canvas.toScreen(edge[0] + edge[2] / 2, edge[1] + edge[3]);
    check(canvas.calloutHandleAt(now(), at)?.part === "from", "and so does its outline", J([canvas.calloutHandleAt(now(), at), canvas.toPage(...at), edge]));
    await pull(handle("area", 2), 8, 4, { metaKey: true });
    check(near(part("mark").frame[2], edge[2] + 8, 1) && near(part("mark").frame[3], edge[3] + 4, 1), "a corner resizes it", part("mark").frame.join());

    // The area enlarged in the frame, kept in step
    check(!!box("Show enlarged copy") && !box("Show enlarged copy").checked, "the frame's empty until it's told to show the area enlarged");
    await set("Show enlarged copy", true);
    const copy = () => part("copy"), b = () => now().callout.from.at.b, shows = () => copy()?.type === "picture" && copy().asset === it(pic.id).asset && all(copy().crop, [b()[0], b()[1], 1 - b()[2], 1 - b()[3]], 0.001) && all(copy().frame, now().callout.to.frame, 0.01)
      && near(ratio(copy().frame), part("mark").frame[3] / part("mark").frame[2], 0.01);
    check(shows() && kids() === "area,copy,join", "Show enlarged copy fills it with the area of the picture, under its line", J(copy()));
    await pull(handle("area", 2), 10, -6, { metaKey: true });
    check(shows(), "the area resized, the copy shows it, and the frame has its proportions", J([copy().crop, b(), copy().frame]));
    const f0 = [...now().callout.to.frame];
    await pull(handle("frame", "se"), 30, 0, { metaKey: true });
    check(shows() && now().callout.to.frame[2] > f0[2] + 20 && near(now().callout.to.frame[0], f0[0], 0.05), "the frame resized by a corner enlarges it more", J(now().callout.to.frame));
    await pull(handle("from"), -400, 0, { metaKey: true });
    check(near(b()[0], 0, 1e-6) && shows(), "the area stays on its picture while it's shown enlarged", J(b()));
    await set("Area", "circle");
    check(copy()?.mask?.geom === "ellipse" && square(copy().frame) && shows(), "a circle's copy is cropped to a circle", J(copy()?.mask));
    store.update("Move it", () => { it(pic.id).frame[1] += 15; });
    await settle();
    check(near(part("mark").frame[1], now().callout.from.seen.c[1] - now().callout.from.seen.h / 2, 0.05) && shows(), "the picture moved, the area goes with it");
    store.undo();
    await settle();
    await press2("Ungroup");
    check(!now() && store.selected().some((x) => x.type === "picture" && x.mask?.geom === "ellipse") && !J(store.items()).includes('"part"'), "Ungroup leaves the copy as a picture, with the outlines and lines", store.selected().map((x) => x.type).join());
    store.undo();
    await settle();

    // The kind changed, and back
    store.select([now().id]);
    const seen = J(now().callout.from.at), to = J(now().callout.to.frame);
    await set("Kind", "flare");
    check(now().callout.kind === "flare" && J(now().callout.from.at) === seen && J(now().callout.to.frame) === to && !copy() && !part("mark"), "as flaring lines it goes from and to the same places", J(now().callout));
    await set("Kind", "zoombox");
    check(now().callout.kind === "zoombox" && now().callout.from.at.k === "box" && part("mark")?.geom === "rect", "and as a zoom box its area's a box as large, outlined", J(now().callout.from));
    await set("Line of its own", true);
    await set("Mark width", 2);
    check(part("mark").stroke.width === 2 && part("line1").stroke.width === 0.75 && now().items.some((x) => x.part === "mark"), "the mark can have a line of its own", J(part("mark").stroke));
    check(app.calloutLook("zoombox").parts.mark.stroke.width === 2 && app.prefs.callout_looks.flare?.parts?.mark?.stroke?.width !== 2, "each kind keeps its own look for the next");

    // A click on a panel frames that; on the empty page, an empty frame goes there; a drag draws it
    await again();
    await mark("toolCalloutOval");
    check(canvas.calloutFrom?.at.k === "oval" && !canvas.calloutFrom.at.ellipse, "a circle dragged on the picture", J(canvas.calloutFrom));
    await click([360, 190]);
    check(now()?.callout.kind === "zoomcircle" && now().callout.to.on.join() === "coR" && part("frame").geom === "ellipse" && !now().callout.to.copy, "a click on a round panel frames it with a circle", J(now()?.callout));
    store.undo();
    await mark("toolCalloutOval");
    await click([360, 100]);
    check(now()?.callout.to.on.join() === "coA" && part("frame").geom !== "ellipse", "and on a square one with a box", J(now()?.callout));
    store.undo();
    await mark("toolCalloutOval");
    await click([300, 300]);
    check(!now()?.callout.to.on.length && near(now()?.callout.to.frame[0] + now()?.callout.to.frame[2] / 2, 300, 1) && square(now().callout.to.frame), "on the empty page, an empty circle goes there", J(now()?.callout.to));
    store.undo();
    await mark("toolCalloutOval");
    await drag([280, 260], [340, 300], { metaKey: true });
    check(near(now()?.callout.to.frame[2], 60, 1) && square(now().callout.to.frame), "a drag there draws the circle", J(now()?.callout.to));
    const [p1, p2] = ends(), tangent = (p, e) => { const [x, y, w] = e.frame, n = Math.hypot(p[1][0] - p[0][0], p[1][1] - p[0][1]); return Math.abs(Math.abs((x + w / 2 - p[0][0]) * (p[1][1] - p[0][1]) - (y + w / 2 - p[0][1]) * (p[1][0] - p[0][0])) / n - w / 2); };
    check([p1, p2].every((p) => tangent(p, part("mark")) < 0.01 && tangent(p, part("frame")) < 0.01), "its lines touch both circles", J([p1, p2].map((p) => [tangent(p, part("mark")), tangent(p, part("frame"))])));
    // The frame over the area's edge: the lines go on along the outside of both
    const mk = part("mark").frame;
    store.update("Overlap", () => { const c = now().callout; c.to.frame = [mk[0] + mk[2] * 0.6, mk[1] - 10, mk[2] * 2, mk[2] * 2]; c.set = 1; });
    await settle();
    check(!!part("line1") && calloutState(now(), it).b.over && !canvas.calloutHandles(now()).some((hd) => hd.part === "land") && field("Line 1 lands") === null, "over each other, both ends still have their lines");
    store.undo();
    await settle();
    await press2("Swap ends");
    check(now().callout.kind === "zoomcircle" && !now().callout.from.on.length && part("frame").geom === "ellipse" && part("mark")?.geom === "ellipse", "Swap ends: from the frame's circle to one where the area was", J(now().callout));

    // Zoom insets, converted: in the same place, looking the same
    for (const shape of ["rect", "round", "ellipse", "circle"]) {
      await again();
      app.addZoomInset(pic.id, [px + 12, py + 12, 36, 26], shape);
      await settle();
      const inset = store.items().find((x) => x.inset), bx = store.items().find((x) => x.zoom), ls = store.items().filter((x) => x.zoomline).map((x) => x.points.map((q) => [...q])), fr = [...inset.frame], crop = [...inset.crop];
      inspector.render();
      const there = [...document.querySelectorAll("#inspector button")].some((e) => e.textContent.trim() === "Convert to callout");
      await app.run("zoomToCallout");
      await settle();
      const c = now(), got = c && ends();
      check(there && c?.callout.kind === (shape === "ellipse" || shape === "circle" ? "zoomcircle" : "zoombox") && part("copy").id === inset.id && part("mark").id === bx.id && all(part("copy").frame, fr, 0.02) && all(part("copy").crop, crop, 1e-4)
        && part("mark").stroke.color === "#e69f00" && store.items().length === 4 && !J(store.items()).includes("zoomline"), `a zoom inset (${shape}) becomes a callout in its place`, J(c?.callout));
      // (an inset's lines end at one of 720 points round an ellipse, a callout's where they touch it: up to half a
      // step further along, the line itself in the same place)
      const step = (Math.PI * Math.max(fr[2], fr[3])) / 720 + 0.02, apart = (p, q) => {
        const [dx, dy] = [q[1][0] - q[0][0], q[1][1] - q[0][1]], n = Math.hypot(dx, dy);
        return p.map(([x, y], k) => [Math.abs((x - q[k][0]) * dy - (y - q[k][1]) * dx) / n, Math.abs((x - q[k][0]) * dx + (y - q[k][1]) * dy) / n]);
      };
      check(got?.length === 2 && ls.length === 2 && [0, 1].some((k) => got.every((p, i) => apart(p, ls[i ^ k]).every(([across, along]) => across < 0.01 && along < step))), `with its lines where they were (${shape})`, J([got, ls]));
      if (shape === "rect") check(!app.prefs.callout_looks.zoombox, "the next callout doesn't take its look");
      store.undo();
      await settle();
      check(!now() && store.items().some((x) => x.inset), `undone, it's a zoom inset again (${shape})`);
    }

    // Zoom with enlarged copy, all that a zoom inset did: one drag, each shape; nothing over the picture in the way, and
    // no further than its edge
    for (const [cmd, how] of [["toolEnlargeBox", "rect"], ["toolEnlargeRound", "round"], ["toolEnlargeCircle", "circle"], ["toolEnlargeEllipse", "ellipse"]]) {
      await again();
      store.update("Over it", (d) => d.pages[store.pageIndex].items.push(rect("coO", px + 5, py + 5, 30, 20)));
      app.run(cmd);
      await drag([px + 10, py + 10], [px + 50, py + 34], { metaKey: true });
      const c = now()?.callout, e = c?.from.seen;
      check(c?.kind === (how === "circle" || how === "ellipse" ? "zoomcircle" : "zoombox") && c.from.on.join() === pic.id && !c.to.on.length && shows() && (copy().mask?.geom || "") === { rect: "", round: "rect", ellipse: "ellipse", circle: "ellipse" }[how]
        && near(e.w, 40, 1) && near(e.h, how === "circle" ? 40 : 24, 1) && c.to.frame[2] > 2 * e.w && canvas.tool === "select" && store.selection.join() === now().id, `one drag shows an area enlarged beside its picture (${how})`, J([c, copy()?.mask]));
    }
    for (const [cmd, a, d] of [["toolEnlargeBox", [pw - 30, ph - 20], [40, 40]], ["toolEnlargeCircle", [pw - 30, 20], [40, 40]], ["toolEnlargeCircle", [30, 20], [-40, 40]]]) {
      await again();
      app.run(cmd);
      await drag([px + a[0], py + a[1]], [px + a[0] + d[0], py + a[1] + d[1]], { metaKey: true });
      const [u0, v0, u1, v1] = now()?.callout.from.at.b || [], w = (u1 - u0) * pw, hh = (v1 - v0) * ph;
      check(u0 >= -1e-6 && v0 >= -1e-6 && u1 <= 1 + 1e-6 && v1 <= 1 + 1e-6 && near(w, 30, 1) && near(hh, cmd === "toolEnlargeBox" ? 20 : 30, 1) && shows(), "dragged past the picture's edge, it's what's on the picture", J([u0, v0, u1, v1, w, hh]));
    }
    // (its first look, and the last one's after that; an empty zoom keeps its own)
    app.prefs.callout_looks = {};
    await again();
    await mark("toolEnlargeBox");
    check(part("line1").stroke.color === "#e69f00" && part("mark").stroke.color === "#e69f00" && part("frame").stroke.color === "#e69f00" && !part("area"), "the first is orange, with nothing between its lines", kids());
    await set("Line colour", "#0072b2");
    app.run("delete");
    await mark("toolEnlargeBox");
    const after = part("line1").stroke.color;
    app.run("delete");
    await mark("toolCalloutBox");
    key("Enter");
    await settle();
    check(after === "#0072b2" && part("line1").stroke.color === "#000000" && !copy() && part("area"), "the next enlarged one looks like it, and an empty zoom like the last of those", J([after, part("line1").stroke.color, kids()]));
    await again();
    // How large it is, typed; the picture cropped, then another file, of another size
    await again();
    await mark("toolEnlargeBox");
    const [fx, fy] = now().callout.to.frame;
    await set("Enlarged", "4");
    check(near(now().callout.to.frame[2] / now().callout.from.seen.w, 4, 0.01) && near(now().callout.to.frame[0], fx, 0.01) && near(now().callout.to.frame[1], fy, 0.01) && shows(), "Enlarged says how many times as large it is", J(now().callout.to));
    app.prefs.units = "pt";
    await set("Frame width", "90");
    check(near(now().callout.to.frame[2], 90, 0.01) && shows(), "and Frame width how wide", J(now().callout.to));
    const on0 = [...b()], id0 = copy().id;
    store.update("Crop", () => { const p = it(pic.id); p.crop = [0, 0, 0.5, 0]; p.frame[2] = pw / 2; });
    await settle();
    check(all(b(), on0, 1e-6) && shows() && near(part("mark").frame[0], px + on0[0] * pw, 0.05), "the picture cropped, it's the same area", J([b(), on0]));
    const other = await rpc("selftest_scratch", "other_plot.svg", btoa('<svg xmlns="http://www.w3.org/2000/svg" width="240pt" height="100pt" viewBox="0 0 240 100"><rect x="10" y="10" width="220" height="80" fill="#336699"/></svg>'));
    store.select([pic.id]);
    await app.replacePicture([other]);
    await settle();
    check(all(b(), on0, 1e-6) && shows() && copy().id === id0 && near(it(pic.id).frame[2], 240, 0.01) && near(now().callout.to.frame[2], 90, 0.01), "the picture replaced with a file of another size, the copy's of that, the same share of it, as wide as it was", J([copy(), now().callout]));
    // Its scale bar, in the callout with it
    app.setPictureScale(copy().id, 0.5, "µm", "typed");
    store.select([now().id]);
    app.scaleBarTool();
    check(canvas.tool === "scalebar" && store.selection.join() === id0, "Scale bar with the callout selected draws on its enlarged copy", `${canvas.tool} ${store.selection}`);
    key("Enter");
    await settle();
    const bar = () => now().items.find((x) => x.type === "scalebar"), inIt = () => { const [x, y, w, hh] = copy().frame, [bx, by, bw, bh] = bar().frame; return bx >= x && by >= y && bx + bw <= x + w + 0.1 && by + bh <= y + hh + 0.1; };
    check(bar()?.picture === id0 && inIt(), "and the bar's part of the callout", J(bar()));
    store.setScope([]);
    store.select([now().id]);
    const long = bar().frame[2];
    await set("Frame width", "180");
    check(inIt() && bar().frame[2] > long * 1.6, "enlarged more, the bar's longer with it", J([long, bar().frame, copy().frame]));
    // Its lines left out, and back
    const wide = part("line1").stroke.width;
    await set("Show the lines");
    check(!part("line1") && !part("line2") && part("mark") && part("frame") && shows() && !canvas.calloutHandles(now()).some((hd) => ["land", "leave"].includes(hd.part)) && !box("Lines go to"), "Show the lines off: the area's outline and the frame, with nothing joining them", kids());
    await set("Open between the lines");
    check(!part("open") && part("frame"), "with no lines there's nothing to open into", kids());
    store.undo();
    await set("Show the lines");
    check(part("line1")?.stroke.width === wide && part("line2") && ends().length === 2, "and on again as they were", J(part("line1")));

    // Drawn by hand: two circles and two lines are one callout, its area on the picture
    await again();
    const c1 = [px + 40, py + 30], c2 = [px + pw + 90, py + 60];
    store.update("By hand", (d) => d.pages[store.pageIndex].items.push(rect("h1", c1[0] - 8, c1[1] - 8, 16, 16, { geom: "ellipse", fill: null, stroke: stroke(0.75, { dash: "sysDash" }) }), rect("h2", c2[0] - 40, c2[1] - 40, 80, 80, { geom: "ellipse", fill: null, stroke: stroke() }),
      line("h3", [[c1[0] + 1, c1[1] - 8], [c2[0] - 4, c2[1] - 40]]), line("h4", [[c1[0] - 2, c1[1] + 7], [c2[0] - 12, c2[1] + 38]])), { select: ["h1", "h2", "h3", "h4"] });
    await app.run("makeCallout");
    await settle();
    check(now()?.callout.kind === "zoomcircle" && now().callout.from.on.join() === pic.id && part("mark").stroke.dash === "sysDash" && part("frame").stroke.dash === "solid" && ends().every((p) => tangent(p, part("mark")) < 0.01 && tangent(p, part("frame")) < 0.01),
      "Make callout takes over a zoom drawn by hand, its lines exact now", J(now()?.callout));
  };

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

    await leaders();
    await brackets(null);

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
      const plot = clone(it(pic.id));
      await zooms(it(pic.id));
      await brackets(plot);
      const helpers = { check, settle, until, click, drag, pull, pointer, key, screenOf, set, box, field, drawn, press2, now, callouts, it, J, near, all, start, plainPage, rect, line, stroke, picture };
      await calloutPartChecks(app, helpers);
      await calloutRandomChecks(app, helpers, h);
    }
  } finally {
    contextMenu.close?.();
    canvas.setTool("select");
    app.prefs.callout_looks = looks || {};
    app.rememberUi({ callout_looks: looks || {} });
  }
}
