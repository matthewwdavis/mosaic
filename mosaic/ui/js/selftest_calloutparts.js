// The self-test's Callout part, continued (selftest_callout.js calls it with its own helpers, t): parts of the outlines left
// out, line ends and edges, the fade's end, in front and behind, area fills that follow a callout's lines, brackets along
// a plot's ticks, every kind changed to every other, and callouts at random.
import { calloutState, isCallout, outlinesOf, partOf } from "./callout.js";
import { cutName } from "./calloutcut.js";
import { canvas, findDeep } from "./canvas.js";
import { store } from "./store.js";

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
  const kb = async (k) => { store.select([now().id]); key(k, { metaKey: true, shiftKey: true, code: `Key${k.toUpperCase()}` }); await settle(); };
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

  // A bracket along a plot's axis pulls onto its ticks
  await start();
  await app.placeFiles([t.picture], [60, 60], false);
  await settle();
  const pic = store.items().find((x) => x.type === "picture");
  await until(() => canvas.plotSnaps(it(pic.id), true).length, 15000);
  const ticks = canvas.plotSnaps(it(pic.id), true), along = (axis) => ticks.filter((s) => s.axis === axis).map((s) => s.v).sort((a, b) => a - b), xs = along(0), across = ticks.find((s) => s.axis === 0);
  check(xs.length >= 3 && along(1).length >= 3, "a placed plot's ticks are found, on both axes", J([xs, along(1)]));
  if (xs.length >= 4) {
    const y = across.span[1] + 4, z = 6 / canvas.k;
    app.run("toolCalloutBracket");
    await t.drag([xs[0] + z * 0.8, y], [xs[3] - z * 0.8, y]);
    await click([(xs[0] + xs[3]) / 2, y + 40]);
    const e = now() && calloutState(now(), find).braces.from.ends.map((p) => p[0]).sort((a, b) => a - b);
    check(e && near(e[0], xs[0], 0.02) && near(e[1], xs[3], 0.02), "a bracket drawn along the axis goes from tick to tick", J([e, xs, canvas.k, canvas.plotSnaps(it(pic.id)).filter((s) => !s.axis), it(pic.id).frame]));
    app.run("toolCalloutBracket");
    await t.drag([xs[0] + z * 0.8, y], [xs[3] - z * 0.8, y], { metaKey: true });
    await click([(xs[0] + xs[3]) / 2, y + 60]);
    const f = calloutState(callouts().at(-1), find).braces.from.ends.map((p) => p[0]).sort((a, b) => a - b);
    check(!near(f[0], xs[0], 0.02) && !near(f[1], xs[3], 0.02), "with ⌘ held it goes where the pointer does", J([f, xs[0], xs[3]]));
  }
}
