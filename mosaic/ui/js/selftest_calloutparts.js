// The self-test's Callout part, continued (selftest_callout.js calls it with its own helpers, t): parts of the outlines left
// out, line ends and edges, the fade's end, in front and behind, area fills that follow a callout's lines, brackets along
// a plot's ticks, every kind changed to every other, and callouts at random.
import { calloutState, followCallouts, isCallout, outlinesOf, partOf } from "./callout.js";
import { rpc } from "./api.js";
import { outBy } from "./calloutgeom.js";
import { cutName } from "./calloutcut.js";
import { canvas, findDeep } from "./canvas.js";
import { compareViews } from "./compare.js";
import { store } from "./store.js";
import { clone, isMac } from "./util.js";

const find = (id) => store.item(id);

export async function calloutPartChecks(app, t) {
  const { check, settle, until, click, pull, pointer, key, screenOf, set, box, field, drawn, press2, now, callouts, it, J, near, all, start, plainPage, rect, line, stroke } = t;
  const outline = (end) => outlinesOf(now(), find)[end], sideOf = (end, name) => outline(end)?.choices.find((c) => c.cut && cutName(outline(end).e, c.cut) === name);
  const middle = (end, choice) => { const s = canvas.cutStretches().find((x) => x.end === end && x.choice.a.t === choice.a.t && J(x.choice.cut) === J(choice.cut)), p = s.pts[Math.floor(s.pts.length / 2)]; return s.pts.length > 2 ? p : [(s.pts[0][0] + s.pts[1][0]) / 2, (s.pts[0][1] + s.pts[1][1]) / 2]; };
  const at = (pt) => { const r = canvas.stage.getBoundingClientRect(); return [pt[0] + r.left, pt[1] + r.top]; };
  const press = async (pt) => { pointer("pointermove", at(pt), { buttons: 0 }); pointer("pointerdown", at(pt)); pointer("pointerup", at(pt)); await settle(); };
  const button = (name) => [...drawn().querySelectorAll("button")].filter((b) => b.textContent.trim() === name);
  const make = async (from, to, kind = "flare") => { const id = app.addCallout({ from, to, kind }); await settle(); store.select([id]); await settle(); return id; };
  const flare = () => make({ on: ["coS"] }, { on: ["coA"] });
  const pieces = (part) => partOf(now(), part)?.path?.subpaths.length ?? null, noted = () => J(store.doc.pages);

  // Parts left out: the panel's sides, then the page's
  await plainPage();
  await flare();
  check(!outline("from") && outline("to").choices.length >= 5, "a frame's stretches: its sides, its corners and between the lines", J(outline("to").choices.map((c) => cutName(outline("to").e, c.cut))));
  const whole = noted();
  await press2("Right");
  check(now().callout.to.hide?.length === 1 && partOf(now(), "frame").geom === "custom" && pieces("frame") === 1 && button("Right")[0].getAttribute("aria-pressed") === "false", "Sides drawn: a click on Right leaves that side of the frame out", J(now().callout.to));
  await press2("Right");
  check(!now().callout.to.hide && partOf(now(), "frame").geom !== "custom", "and another draws it again", J(now().callout.to));
  check(store.undo() && store.undo() && noted() === whole, "undone, it's as it was");
  await settle();
  await set("Mark", "outline");
  check(outline("from") && box("Open between the lines") && button("Left").length === 1 && button("Right").length === 1 && button("Top").length === 2, "with an outline round what it starts from, that has sides too");
  await set("Open between the lines", true);
  check(now().callout.from.open && partOf(now(), "mark").geom === "custom", "the outline round what it starts from opens between the lines too", J(now().callout.from));
  await set("Open between the lines", false);
  await press2("Choose on the page");
  check(canvas.tool === "calloutcut" && canvas.overlay.querySelectorAll(".callout-cut").length >= 10 && button("Done choosing").length, "Choose on the page: every stretch of both outlines shows", canvas.overlay.querySelectorAll(".callout-cut").length);
  const off = canvas.cutStretches().flatMap((x) => { const e = outline(x.end).e; return x.pts.map((q) => Math.abs(outBy(e, canvas.toPage(...q)))); });
  check(off.length > 20 && Math.max(...off) < 0.05, "each along its own outline", Math.max(...off));
  let far = sideOf("from", "Left"), pt = middle("from", far);
  pointer("pointermove", at(pt), { buttons: 0 });
  await settle();
  check(canvas.overlay.querySelectorAll(".callout-cut.over").length === 1 && /Leave out: Left/.test(canvas.overlay.querySelector(".callout-cut.over title")?.textContent), "the one under the pointer lights up and says what a click does", J([canvas.cutting, at(pt), canvas.overlay.querySelector(".callout-cut.over title")?.textContent]));
  const before = noted();
  await press(pt);
  check(now().callout.from.hide?.length === 1 && sideOf("from", "Left")?.off && canvas.tool === "calloutcut" && canvas.overlay.querySelector(".callout-cut.off"), "a click leaves it out, and more can be chosen", J(now().callout.from));
  check(store.undo() && noted() === before && store.redo(), "one step to undo");
  await settle();
  const between = outline("to").choices.find((c) => !c.cut);
  await press(middle("to", between));
  check(now().callout.to.open && partOf(now(), "open"), "a click between the lines opens the frame into them", J(now().callout.to));
  const top = sideOf("to", "Top");
  await press(middle("to", top));
  check(now().callout.to.hide?.length === 1, "and one on another side leaves that out as well", J(now().callout.to.hide));
  // An end of what's left out moved along its side, and pulled back onto the corner
  let hd = canvas.cutEnds().find((h) => h.end === "to" && h.at === 1);
  pointer("pointerdown", at(hd.pt));
  for (let i = 1; i <= 5; i++) pointer("pointermove", at([hd.pt[0] + (20 * canvas.k * i) / 5, hd.pt[1]]));
  pointer("pointerup", at([hd.pt[0] + 20 * canvas.k, hd.pt[1]]));
  await settle();
  const cut = now().callout.to.hide.find((c) => c[0] === 1);
  check(cut && cut[1] > 0.1 && cut[1] < 0.5 && cut[2] === 1, "a handle at its end moves where the line stops", J(now().callout.to.hide));
  hd = canvas.cutEnds().find((h) => h.end === "to" && h.at === 1);
  pointer("pointerdown", at(hd.pt));
  pointer("pointermove", at([hd.pt[0] - 10, hd.pt[1]]));
  key("Escape");
  await settle();
  pointer("pointerup", at(hd.pt));
  check(J(now().callout.to.hide.find((c) => c[0] === 1)) === J(cut), "Escape during the drag puts it back", J(now().callout.to.hide));
  if (canvas.tool === "calloutcut") key("Escape");
  await settle();
  check(canvas.tool === "select" && !canvas.cutting && now() && !canvas.overlay.querySelector(".callout-cut"), "Escape ends it, the callout still selected", canvas.tool);
  // It goes with things as they move, turn and change size; kinds; swapping ends; copying
  const hides = () => J([now().callout.from.hide, now().callout.to.hide]), kept = hides();
  store.update("Move and grow", () => { it("coA").frame = [240, 60, 120, 110]; it("coS").rot = 20; });
  await settle();
  check(hides() === kept && sideOf("from", "Left")?.off && near(calloutState(now(), find).end.rot || 0, 20, 0.1), "moved, turned and resized, the same parts are left out", hides());
  await set("Kind", "zoombox");
  check(sideOf("from", "Left")?.off && now().callout.to.open, "and as a zoom", hides());
  await set("Kind", "leader");
  await set("Kind", "flare");
  check(now().callout.kind === "flare" && now().items.length > 0, "and through a leader and back", hides());
  store.undo(); store.undo(); store.undo();
  await settle();
  check(hides() === kept, "undone, they are as they were", hides());
  await press2("Swap ends");
  check(J(now().callout.to.hide) === J(JSON.parse(kept)[0]) || outline("to")?.hide.length > 0, "Swap ends takes them along", hides());
  store.undo();
  await settle();
  store.select([now().id]);
  app.run("copy");
  await settle();
  await app.paste("auto", null);
  await settle();
  check(callouts().length === 2 && callouts().every((g) => g.callout.from.hide?.length && g.callout.to.hide?.length), "a copy has them too", J(callouts().map((g) => g.callout.from.hide)));
  store.undo();
  await settle();
  store.select([now().id]);
  await press2("Show all lines");
  check([now().callout.from.hide, now().callout.to.hide].filter(Boolean).length === 1, "Show all lines draws one outline whole", hides());
  await press2("Show all lines");
  check(!now().callout.from.hide && !now().callout.to.hide && !now().callout.to.open && !button("Show all lines").length, "and the other", hides());
  const menu = app.objectMenu().filter(Boolean).map((e) => e.label);
  check(menu.includes("Leave out lines…"), "the right-click menu has it", menu.join());
  await press2("Choose on the page");
  await click([20, 20]);
  check(canvas.tool === "select", "a click away ends it", canvas.tool);
  // Circles, and the ends of a bracket that opens to a frame
  await set("Kind", "zoomcircle");
  await set("Mark", "outline");
  await set("Open between the lines", true);
  check(now().callout.from.open && partOf(now(), "mark").geom === "custom", "a zoom circle's opens too", J(now().callout.from));
  store.undo();

  // Double line: the edge stands out from the line, follows its colour until one is chosen
  await plainPage();
  await flare();
  const l1 = () => partOf(now(), "line1");
  await set("Double line", true);
  check(l1().outline.color === "#ffffff", "Double line on black: a white edge", J(l1().outline));
  await set("Line colour", "#ffffff");
  check(l1().stroke.color === "#ffffff" && l1().outline.color === "#000000", "its line made white, the edge is black", J([l1().stroke.color, l1().outline.color]));
  await set("Edge colour", "#cc3311");
  await set("Line colour", "#000000");
  check(l1().outline.color === "#cc3311", "an edge colour chosen stays, whatever the line's", l1().outline.color);
  await set("Line ends", "flat");
  await set("Line corners", "miter");
  const every = () => { const out = []; const walk = (l) => l.forEach((x) => { if (x.items) walk(x.items); else if (x.stroke) out.push(x.stroke); }); walk(now().items); return out; };
  check(every().length && every().every((s) => s.cap === "flat" && s.join === "miter"), "Line ends and Line corners: the lines and the frame alike", J(every().map((s) => [s.cap, s.join])));
  check(app.calloutLook("flare").parts.line1.stroke.cap === "flat", "the next one is like it");
  // The fade's other end
  const stops = () => partOf(now(), "area").fill.gradient.stops.map((s) => [s.color, s.opacity ?? 1]);
  check(box("Fades to").value === "clear" && stops().at(-1)[1] === 0, "a fade ends clear", J(stops()));
  await set("Fades to", "solid");
  check(stops().at(-1)[1] === 1 && field("End colour"), "or as a colour", J(stops()));
  await set("End colour", "#ffffcc");
  check(J(stops().at(-1)) === J(["#ffffcc", 1]), "chosen here", J(stops()));
  // Match: another flare looks like it, and keeps what it joins
  await make({ on: ["coS"] }, { on: ["coB"] });
  await set("Line width", 2);
  await press2("Match flares");
  check(callouts().every((g) => partOf(g, "line1").stroke.width === 2) && J(callouts().map((g) => g.callout.to.on[0]).sort()) === J(["coA", "coB"]), "Match flares: the other looks like it, round what it was round", J(callouts().map((g) => g.callout.to.on)));

  // In front of what it starts from, or behind: the panel and the Arrange commands, its frame's fill with it
  await start(rect("coS", 40, 100, 80, 60), rect("coA", 220, 80, 90, 80), rect("coOther", 330, 200, 30, 30));
  await make({ on: ["coS"], at: { k: "point", p: [0.6, 0.5] } }, { on: ["coA"] });
  await set("Fill", true);
  const order = () => store.items().map((x) => (isCallout(x) ? "callout" : x.callout_of ? "fill" : x.id));
  check(box("Lies").value === "over" && order().indexOf("callout") > order().indexOf("coS"), "Lies: a new one is in front of what it starts from", order().join());
  await set("Lies", "under");
  check(order().indexOf("callout") < order().indexOf("coS") && order().indexOf("fill") < order().indexOf("coA"), "Behind it: that covers its end, the frame's fill still under the panel", order().join());
  const kb = async (k) => { store.select([now().id]); key(k, { metaKey: isMac, ctrlKey: !isMac, shiftKey: true, code: `Key${k.toUpperCase()}` }); await settle(); };   // (Ctrl+Shift off the Mac)
  await kb("f");
  check(order().at(-1) === "callout" && order().indexOf("fill") < order().indexOf("coA") && box("Lies").value === "over", "⌘⇧F brings it to the front", order().join());
  await kb("b");
  check(order().filter((x) => x !== "fill")[0] === "callout" && box("Lies").value === "under" && order().indexOf("fill") < order().indexOf("coA"), "⌘⇧B sends it to the back", order().join());
  check(store.undo() && order().at(-1) === "callout", "one step to undo", order().join());
  await settle();

  // Area fills whose lines are a callout's: a bracket drawn by hand taken over keeps its fill; one whose lines all go
  // with a callout goes with it, and comes back
  const fills = () => store.items().filter((x) => x.geom === "region"), fillAt = async (p) => { await app.fillArea(p); await settle(); };
  await start(rect("coS", 40, 60, 56, 80), { ...rect("hand", 98, 60, 10, 80, { fill: null, stroke: stroke(0.75) }), geom: "rightBracket", adj: { adj: 0 } }, line("shut", [[98, 60], [98, 140]], { stroke: stroke(0.75) }));
  await fillAt([103, 100]);
  check(fills().length === 1 && fills()[0].region.items.includes("hand"), "an area a bracket drawn by hand encloses, filled", J(fills()));
  store.select(["hand"]);
  await app.makeCallout();
  await settle();
  const brace = () => partOf(now(), "brace1");
  check(now()?.callout.kind === "bracket" && fills().length === 1 && fills()[0].region.items.includes(brace().id), "taken over, the fill follows the callout's bracket", J([fills()[0]?.region, brace()?.id]));
  await until(() => canvas.els.get(fills()[0].id)?.regionPath, 5000);
  store.select([now().id]);
  const all0 = noted();
  app.run("delete");
  await settle();
  check(!now() && fills().length === 1, "the callout deleted, a line of the fill's left: the fill stays, as for any line", J(store.items().map((x) => x.id)));
  check(store.undo() && noted() === all0, "undone, all of it is back as it was");
  await plainPage();
  await make({ on: ["coS"] }, { frame: [140, 40, 50, 50] });
  await fillAt([165, 65]);
  check(fills().length === 1 && fills()[0].region.items.every((id) => J(now()).includes(id)), "an area inside a callout's own frame, filled", J(fills()[0]?.region));
  const all1 = noted();
  store.select([now().id]);
  app.run("delete");
  await settle();
  check(!now() && !fills().length, "the callout deleted, none of its lines left: the fill goes too", J(store.items().map((x) => x.id)));
  check(store.undo() && noted() === all1, "undone, both are back as they were");

  // Every kind to every other and back: never an error, always something drawn, and undo gives back just what there was
  const KIND = ["flare", "zoombox", "zoomcircle", "leader", "bracket"], bad = [];
  for (const a of KIND) for (const b of KIND) {
    if (a === b) continue;
    await plainPage();
    if (a === "bracket" || a === "leader") await make({ on: ["coS"] }, { on: ["coA"] }, a); else await make(a === "flare" ? { on: ["coS"] } : { on: ["coS"], at: { k: a === "zoombox" ? "box" : "oval", b: [0.2, 0.2, 0.8, 0.8] } }, { on: ["coA"] }, a);
    const was = noted(), key0 = J([now().callout.from.on, now().callout.to.on]);
    await set("Kind", b);
    const g = now(), drew = g && g.items.length > 0, there = g?.callout.kind === b, ends = g && J([g.callout.from.on, g.callout.to.on]);
    await set("Kind", a);
    const back = now()?.callout.kind === a && J([now().callout.from.on, now().callout.to.on]);
    store.undo(); store.undo();
    await settle();
    if (!drew || !there || ends !== key0 || back !== key0 || noted() !== was) bad.push([a, b, drew, there, ends, back, noted() === was]);
  }
  check(!bad.length, "each kind made each other and back keeps what it joins, and undo gives back just what there was", J(bad));

  // A bracket along a plot's axis pulls onto its ticks, the plot by itself or in a group
  const line2 = (a, b, c, d) => `<line x1="${a}" y1="${b}" x2="${c}" y2="${d}" stroke="#000" stroke-width="1"/>`, tx = [40, 75, 110, 145, 180], ty = [20, 43, 66, 88];
  const plot = btoa(`<svg xmlns="http://www.w3.org/2000/svg" width="200pt" height="110pt" viewBox="0 0 200 110">${line2(30, 10, 30, 95)}${line2(30, 95, 190, 95)}${tx.map((x) => line2(x, 95, x, 98)).join("")}${ty.map((y) => line2(27, y, 30, y)).join("")}<circle cx="100" cy="50" r="4"/></svg>`);
  for (const grouped of [false, true]) {
    const where = grouped ? ", in a group too" : "";
    await start();
    await app.placeFiles([await rpc("selftest_scratch", "ticks_plot.svg", plot)], [60, 60], false);
    await settle();
    const pic = store.items().find((x) => x.type === "picture"), box = rect("tickbox", ...pic.frame);
    if (grouped) store.update("Grouped", (doc) => { const l = doc.pages[0].items; l.push({ id: "tickgroup", type: "group", items: [...l.splice(0), { ...box, fill: null }] }); }, { select: [] });
    await settle();
    await until(() => canvas.plotSnaps(it(pic.id), true).length, 15000);
    const ticks = canvas.plotSnaps(it(pic.id), true), along = (axis) => ticks.filter((s) => s.axis === axis).map((s) => s.v).sort((a, b) => a - b), xs = along(0), across = ticks.find((s) => s.axis === 0);
    check(xs.length === 5 && along(1).length === 4 && xs.every((x, i) => near(x - pic.frame[0], tx[i], 0.02)), `a placed plot's ticks are found, on both axes${where}`, J([xs, along(1), pic.frame]));
    if (xs.length < 4) continue;
    const y = across.span[1] + 4, z = 6 / canvas.k;
    app.run("toolCalloutBracket");
    await t.drag([xs[0] + z * 0.8, y], [xs[3] - z * 0.8, y]);
    await click([(xs[0] + xs[3]) / 2, y + 40]);
    const e = now() && calloutState(now(), find).braces.from.ends.map((p) => p[0]).sort((a, b) => a - b);
    check(e && near(e[0], xs[0], 0.02) && near(e[1], xs[3], 0.02) && now().callout.from.on.join() === (grouped ? "tickgroup" : pic.id), `a bracket drawn along the axis goes from tick to tick${where}`, J([e, xs, canvas.k, now()?.callout.from]));
    if (grouped) continue;
    app.run("toolCalloutBracket");
    await t.drag([xs[0] + z * 0.8, y], [xs[3] - z * 0.8, y], { metaKey: true });
    await click([(xs[0] + xs[3]) / 2, y + 60]);
    const f = calloutState(callouts().at(-1), find).braces.from.ends.map((p) => p[0]).sort((a, b) => a - b);
    check(!near(f[0], xs[0], 0.02) && !near(f[1], xs[3], 0.02), "with ⌘ held it goes where the pointer does", J([f, xs[0], xs[3]]));
  }
}

// One callout of each kind in two drafts of a figure: Compare's window says what changed, and Combine's brings both in
export async function calloutDraftChecks(app, { check, until, wait, out }) {
  const path = `${out}/selftest-callouts-${Date.now().toString(36)}.mff`, J = (v) => JSON.stringify(v), tops = () => [...document.querySelectorAll("dialog[open]")], closeAll = () => tops().forEach((d) => d.close());
  const rect = (id, x, y, w, h) => ({ id, type: "shape", geom: "rect", frame: [x, y, w, h], rot: 0, flip_h: false, flip_v: false, fill: { color: "#cfe3f5", opacity: 1 }, stroke: null });
  const kinds = Object.keys(NAMES), get = (kind) => store.doc.pages[0].items.find((x) => isCallout(x) && x.callout.kind === kind), line = (g) => partOf(g, "line1") || partOf(g, "brace1") || partOf(g, "open"), looks = app.prefs.callout_looks;
  try {
    await app.historyCall("set_settings", { changes: { enabled: true } });
    for (let i = 0; i < 300 && (await app.historyCall("import")).running; i++) await wait(100);
    store.setDoc(await rpc("new_document"));
    app.prefs.callout_looks = {};   // (turning History on read the settings again)
    store.update("Panels", (doc) => kinds.forEach((k, i) => doc.pages[0].items.push(rect(`s_${k}`, 40, 30 + 75 * i, 40, 40), rect(`p_${k}`, 200, 30 + 75 * i, 60, 45))));
    for (const k of kinds) app.addCallout({ kind: k, from: { on: [`s_${k}`], ...(/zoom/.test(k) ? { at: { k: k === "zoombox" ? "box" : "oval", b: [0.2, 0.2, 0.8, 0.8] } } : {}) }, to: { on: [`p_${k}`] } });
    await until(() => kinds.every(get));
    store.markSaved((await app.saveTo(path)).path);
    const ident = store.doc.meta.document_id, first = (await app.historyCall("list", { doc: ident, version: "v1" })).entries[0].id;
    const other = await app.historyCall("new_version", { doc: ident, name: "Red", from: first, switch: true });
    store.update("There", () => { for (const k of kinds) { const g = get(k); line(g).stroke.color = "#cc3311"; g.callout.set = 1; if (["flare", "zoombox", "zoomcircle"].includes(k)) g.callout.to.hide = [[3, 0, 1]]; } });
    await app.save();
    await app.historyLoad(await app.historyCall("switch_version", { doc: ident, version: "v1" }));
    store.update("Here", (doc) => { for (const k of kinds) doc.pages[0].items.find((x) => x.id === `s_${k}`).frame[1] += 8; });
    await app.save();
    // Compare: each callout as a change of its look there, its panel's move here
    await app.run("history");
    const hist = tops().at(-1);
    await until(() => hist.querySelector(".labapp-history-version"));
    const pick = hist.querySelector(".labapp-history-version");
    pick.value = other;
    pick.dispatchEvent(new Event("change", { bubbles: true }));
    await until(() => hist.querySelector("[data-act=combine]") && hist.querySelector("[data-act=compare]"), 8000);
    hist.querySelector("[data-act=compare]").click();
    await until(() => compareViews.last && tops().at(-1)?.classList.contains("compare-dialog"), 8000);
    await compareViews.last?.ready;
    const dlg = tops().at(-1), said = [...dlg.querySelectorAll(".compare-line")].map((l) => l.textContent);
    check(said.filter((l) => l === "Callout — restyled").length === 3 && said.some((l) => /^Curved arrow — .*restyled/.test(l)) && said.some((l) => /^Right bracket — .*restyled/.test(l)) && said.filter((l) => l === "Rectangle — moved").length === 6, "Compare's window: the three with a side left out are restyled, the leader's line and the bracket by themselves, and the panels only moved", said.join(" | "));
    dlg.close();
    // Combine: nothing to choose, both sides' changes in every kind, drawn where its panel is now
    hist.querySelector("[data-act=combine]").click();
    await until(() => document.querySelector("dialog.combine-dialog[open]"), 8000);
    const win = document.querySelector("dialog.combine-dialog[open]");
    check(win && !win.querySelector(".combine-row"), "Combine's window: nothing to choose between", win?.textContent.slice(0, 300));
    const closed = new Promise((done) => win.addEventListener("close", done));   // (Chrome's clock runs ahead of its frames here: no limit in seconds)
    [...win.querySelectorAll(".dialog-actions button")].find((b) => b.textContent === "Combine")?.click();
    await closed;
    await until(() => kinds.every((k) => line(get(k))?.stroke.color === "#cc3311") && !store.dirty, 60000);
    const bad = kinds.filter((k) => { const g = get(k), y = g.callout.from.seen?.c?.[1]; return line(g).stroke.color !== "#cc3311" || store.item(`s_${k}`).frame[1] !== 38 + 75 * kinds.indexOf(k) || Math.abs(y - (58 + 75 * kinds.indexOf(k))) > 0.05 || (["flare", "zoombox", "zoomcircle"].includes(k) && !g.callout.to.hide?.length); });
    check(!bad.length, "combined: every kind has the look from there and goes from where its panel is here", bad.map((k) => [k, line(get(k)).stroke.color, store.item(`s_${k}`).frame[1], get(k).callout.from.seen?.c, !!get(k).callout.to.hide].join(" ")).join("; ") + ` dirty ${store.dirty} dialogs ${tops().map((d) => d.textContent.slice(0, 300)).join(" / ")} said ${document.querySelector("#status, .status-message")?.textContent}`);
    const now = J(store.doc.pages);
    followCallouts(store.doc.pages[0].items, (id) => canvas.els.get(id)?.words);
    check(J(store.doc.pages) === now, "and drawn again, nothing changes");
  } finally { closeAll(); app.prefs.callout_looks = looks || {}; store.setDoc(await rpc("new_document")); }
}

// Callouts at random: made, moved, changed, taken apart, saved and exported in no order anyone would. After each step
// nothing has failed, every number's a number, no id is there twice and following again changes nothing; each step is
// undone and redone to just what there was, and so is all of it at the end. seed: which run; steps: how many
export const generator = (seed) => { let a = seed >>> 0; return () => { a = (a + 0x6d2b79f5) >>> 0; let v = Math.imul(a ^ (a >>> 15), 1 | a); v = (v + Math.imul(v ^ (v >>> 7), 61 | v)) ^ v; return ((v ^ (v >>> 14)) >>> 0) / 4294967296; }; };
// Where in some objects there's null in place of a number: the first few
export const nulls = (items) => { const out = [], walk = (v, path) => { if (v === null || (typeof v === "number" && !Number.isFinite(v))) out.push(path); else if (v && typeof v === "object") for (const [k, x] of Object.entries(v)) walk(x, `${path}.${k}`); };
  for (const x of items) for (const k of ["frame", "points", "path", "rot", "callout", "tabs", "tab"]) if (x[k] !== undefined) walk(x[k], `${x.part || x.type}.${k}`); return out.filter((p) => !/\.at$|\.lines\.(land|leave)|\.kept\./.test(p)).slice(0, 4).join(); };
// Where two versions of some objects differ: the first few places, was and now
export const differs = (a, b, path = "", out = []) => { if (a && b && typeof a === "object" && typeof b === "object") for (const k of new Set([...Object.keys(a), ...Object.keys(b)])) differs(a[k], b[k], `${path}.${k}`, out); else if (a !== b) out.push(`${path}: ${a} > ${b}`); return out.slice(0, 6).join("; "); };
const NAMES = { flare: "Flare", zoombox: "Zoom box", zoomcircle: "Zoom circle", leader: "Leader", bracket: "Bracket" };

export async function calloutRandomChecks(app, t, { out, random }) {
  const [first, runs, steps] = (random || "1,3,40").split(",").map(Number);
  for (let seed = first; seed < first + runs; seed++) {
    const { ok, detail } = await calloutRandomRun(app, t, { seed, steps, out, picture: seed % 2 ? t.picture : null });
    t.check(ok, `callouts at random, run ${seed}: ${steps} steps, each undone and redone`, detail);
  }
}
async function calloutRandomRun(app, t, { seed, steps, out, picture }) {
  const { settle, start, rect, line, stroke, J, it } = t, now = () => app.calloutNow();
  const next = generator(seed), any = (list) => list[Math.floor(next() * list.length)], between = (a, b) => a + (b - a) * next(), yes = (p = 0.5) => next() < p;
  const errors = [], wrong = [], log = [], logged = console.error, onError = (e) => errors.push(String(e.message || e.reason?.stack || e.reason || e));
  console.error = (...a) => { errors.push(a.map((x) => String(x?.stack || x)).join(" ")); logged(...a); };
  window.addEventListener("error", onError);
  window.addEventListener("unhandledrejection", onError);
  const pages = () => J(store.doc.pages), flat = (items, out2 = []) => { for (const x of items) { out2.push(x); if (x.items) flat(x.items, out2); } return out2; };
  const calm = async () => { if (canvas.editing) canvas.commitEdit(); if (canvas.tool !== "select") canvas.setTool("select"); await settle(); await settle(); };
  const tops = () => store.items().filter((x) => !x.callout_of && !isCallout(x)), one = () => any(store.items().filter(isCallout)), pick = () => { const g = one(); if (g) store.select([g.id]); return !!g; };
  const ids = (n) => { const list = [...tops()].sort(() => next() - 0.5).slice(0, n).map((x) => x.id); return list; };
  const area = (k) => { const a = between(0, 0.6), b = between(0, 0.6); return { k, b: [a, b, a + between(0.1, 0.4), b + between(0.1, 0.4)] }; };
  const edit = (label, fn) => { if (pick()) app.editCallout(label, fn); };
  const cutEnd = () => { if (!pick()) return null; const o = outlinesOf(now(), find), end = any(Object.keys(o)); return end ? [end, o[end]] : null; };
  const OPS = {
    make: () => {
      const kind = any(Object.keys(NAMES)), from = ids(kind === "bracket" ? 1 + Math.floor(next() * 2) : 1), rest = tops().map((x) => x.id).filter((id) => !from.includes(id));
      if (!from.length) return;
      const at = kind === "zoombox" ? area("box") : kind === "zoomcircle" ? area("oval") : yes() && from.length === 1 ? { k: "point", p: [next(), next()] } : null, free = [between(20, 400), between(20, 300)];
      const to = kind === "leader" ? (yes() || !rest.length ? { at: free } : { on: [any(rest)] }) : kind === "bracket" ? (yes() || !rest.length ? { at: free } : { on: [any(rest)] }) : yes(0.6) && rest.length ? { on: rest.slice(0, 1 + Math.floor(next() * 2)) } : { frame: [...free, between(10, 120), between(10, 120)] };
      app.addCallout({ kind, from: { on: from, ...(at && kind !== "bracket" ? { at } : {}) }, to });
    },
    move: () => { const id = any(tops())?.id; if (id) store.update("Move", () => { const x = it(id); if (x.frame) { x.frame[0] += between(-120, 120); x.frame[1] += between(-120, 120); } }); },
    size: () => { const id = any(tops())?.id; if (id) store.update("Size", () => { const x = it(id); if (x.frame) { x.frame[2] = Math.max(x.frame[2] * between(0.3, 2), 1); x.frame[3] = Math.max(x.frame[3] * between(0.3, 2), 1); } }); },
    turn: () => { const id = any(tops())?.id; if (id) store.update("Turn", () => { it(id).rot = any([0, 90, 180, 270, between(0, 360)]); }); },
    flip: () => { store.select(ids(1)); app.run(any(["flipHorizontal", "flipVertical"])); },
    shiftCallout: () => { if (pick()) app.run(any(["bringToFront", "sendToBack", "bringForward", "sendBackward", "rotateRight90", "flipHorizontal"])); },
    kind: () => { if (pick()) app.calloutKind(any(Object.keys(NAMES))); },
    mark: () => edit("Mark", (k) => { k.from.mark = any(["none", "outline", "bracket", "ticks", "dot"]); }),
    gap: () => edit("Gap", (k) => { k.from.gap = between(0, 8); }),
    lines: () => edit("Lines", (k) => { k.lines.shape = any(["straight", "bent", "curved"]); }),
    run: () => edit("Run", (k) => { k.lines.run = any(["near", "outside"]); }),
    land: () => edit("Land", (k) => { k.lines[any(["land", "leave"])] = [between(0, 0.5), between(0.5, 1)]; }),
    openTo: () => edit("Open", (k) => { if (k.to.open) delete k.to.open; else k.to.open = true; }),
    openFrom: () => edit("Open", (k) => { if (k.from.open) delete k.from.open; else k.from.open = true; }),
    side: () => { const c = cutEnd(); if (c) app.calloutCutSide(c[0], Math.floor(next() * 4), yes()); },
    stretch: () => { const c = cutEnd(), choice = c && any(c[1].choices); if (choice) app.calloutCutAt(c[0], choice); },
    part: () => { const c = cutEnd(); if (c) { const a = between(0, 0.6), k = 2 * Math.floor(next() * 4) + 1; app.editCallout("Part", (x) => { (x[c[0]].hide ||= []).push([k, a, a + between(0.1, 0.4)]); }); } },
    all: () => { if (pick()) app.calloutAllLines(); },
    frame: () => edit("Frame", (k) => { if (k.to.show === false) delete k.to.show; else k.to.show = false; }),
    shape: () => edit("Shape", (k) => { if (k.to.shape === "oval") delete k.to.shape; else k.to.shape = "oval"; }),
    corner: () => edit("Corners", (k) => { k.to.r = between(0, 30); }),
    fill: () => edit("Fill", (k) => { if (k.to.fill) delete k.to.fill; else k.to.fill = true; }),
    area: () => edit("Area", (k) => { if (k.area.show === false) delete k.area.show; else k.area.show = false; }),
    from: () => { if (pick() && !["leader", "bracket"].includes(now().callout.kind)) app.calloutFrom(any(["all", "point", "box", "oval"])); },
    linesOff: () => edit("Lines off", (k) => { if (k.lines.show === false) delete k.lines.show; else k.lines.show = false; }),
    wide: () => { if (pick() && now().callout.to.copy && !now().callout.to.on.length) app.calloutWide(between(10, 200)); },
    copyIn: () => { if (pick()) app.calloutCopy(yes()); },
    swap: () => { if (pick() && !["leader", "bracket"].includes(now().callout.kind)) app.swapCallout(); },
    stack: () => { if (pick() && app.calloutOver(now()) !== null) app.calloutStack(yes()); },
    takeIn: () => { if (pick()) app.calloutTakeIn(); },
    bracket: () => { if (!pick() || now().callout.kind !== "bracket") return; any([() => app.bracketGo(any(["none", "line", "flare"])), () => app.bracketWhere(any(["from", "to", "both"])), () => app.bracketTip("from", next()), () => app.bracketSpan(yes()), () => app.bracketLabel(yes()), () => app.bracketFree()])(); },
    label: () => { if (pick() && now().callout.kind === "leader") app.leaderLabel(yes()); },
    match: () => { if (pick()) app.matchCallouts(); },
    copy: async () => { store.select(yes() && one() ? [one().id] : ids(2)); if (!store.selection.length) return; app.run("copy"); await settle(); await app.paste("auto", null); },
    duplicate: () => { if (pick()) app.run("duplicate"); },
    remove: () => { if (yes(0.3)) { if (pick()) app.run("delete"); } else if (tops().length > 3) { store.select(ids(1)); app.run("delete"); } },
    group: () => { store.select([...ids(1), ...(one() && yes() ? [one().id] : ids(1))]); if (store.selection.length > 1) app.run("group"); },
    ungroup: () => { const g = any(store.items().filter((x) => x.type === "group" && (!isCallout(x) || yes(0.3)))); if (g) { store.select([g.id]); app.run("ungroup"); } },
    permanent: () => { if (yes(0.3) && pick() && partOf(now(), "join")) app.run("fusePermanent"); },
    makeCallout: async () => { store.select(ids(1 + Math.floor(next() * 5))); if (store.selection.length > 1) await app.makeCallout(); },
    undo: () => { for (let i = 0; i < 3 && store.history.length > base; i++) store.undo(); },
    redo: () => { store.redo(); store.redo(); },
    add: () => store.update("Another", (doc) => doc.pages[0].items.push(rect(`r${log.length}`, between(20, 400), between(20, 300), between(5, 90), between(5, 90)))),
  };
  await start(rect("a", 40, 60, 60, 60), rect("b", 220, 40, 90, 80), rect("c", 330, 60, 60, 90, { geom: "ellipse" }), line("l", [[60, 200], [160, 240]], { stroke: stroke(0.75) }), rect("d", 220, 200, 70, 50, { rot: 30 }));
  if (picture) { await app.placeFiles([picture], [60, 260], false); await calm(); }
  const base = store.history.length, first = pages();
  let end = first;
  try {
    for (let i = 0; i < steps && !wrong.length && !errors.length; i++) {
      const name = i < 2 ? "make" : any([...Object.keys(OPS), "make", "side", "stretch", "part", "kind"]), before = pages(), had = store.history.length, was = clone(store.history.map((h) => h.label));
      log.push(name);
      await OPS[name]();
      await calm();
      const after = pages(), bad = (what) => wrong.push(`${what} after ${log.slice(-6).join(" > ")} (step ${i})`);
      const all = flat(store.items()), seen = new Set(all.map((x) => x.id));
      if (seen.size !== all.length) bad("an id there twice");
      if (nulls(all)) bad(`a number that isn’t one (${nulls(all)})`);
      const again = clone(store.items());
      followCallouts(again, (id) => canvas.els.get(id)?.words);
      if (J(again) !== J(store.items())) bad(`following again changes it (${differs(store.items(), again)})`);
      if (store.history.length === had + 1 && J(store.history.slice(0, had).map((h) => h.label)) === J(was)) {
        store.undo();
        await calm();
        if (pages() !== before) bad("undo isn’t what there was");
        store.redo();
        await calm();
        if (pages() !== after) bad("redo isn’t what there was");
      }
      if (out && i % 20 === 19) {
        const path = `${out}/random-${seed}.mff`, saved = await rpc("save_document", store.doc, path, false, null), back = (await rpc("open_document", saved.path || path)).doc;
        if (J(back.pages) !== after) bad("saved and opened, it isn’t the same");
        const res = await rpc("export", store.doc, { base: `${out}/random-${seed}`, formats: ["pdf", "svg", "png", "pptx"], dpi: 72, transparent: false, pages: [0], doc_path: null });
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
