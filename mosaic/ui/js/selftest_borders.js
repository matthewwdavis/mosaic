// The self-test's Picture borders part (selftest.js: ?only=borders): a picture's border and the outline round it, ticked
// and set in its panel as a person would, and what the page then draws: the line and outline a rectangle with the same
// line and outline draws (the engine's drawing, resolve.picture_border, as the exports have it), on a plain picture, one
// cropped to an ellipse or a shape of its own, a turned and a faded one, an equation and a zoom inset; and on a picture
// whose border a title tab put on, where the outline goes round frame and tab as one, as on a rectangle frame with a tab.
// h: the self-test's helpers {check, until, settle, choose, fieldByLabel}
import { rpc } from "./api.js";
import { canvas, findDeep } from "./canvas.js";
import { inspector } from "./inspector.js";
import { store } from "./store.js";
import { edgeOf, isTabbed } from "./tabs.js";

export async function borderChecks(app, h) {
  const { until, settle, choose, fieldByLabel } = h;
  const check = (ok, name, detail = "") => h.check(ok, name, String(detail).replace(/"/g, "'"));
  const J = (v) => JSON.stringify(v), it = (id) => findDeep(store.items(), id);
  const tick = async (label) => { const f = fieldByLabel(label); f?.click(); await settle(); return !!f; };
  const typeIn = async (label, v) => { const f = fieldByLabel(label); if (!f) return false; f.value = v; f.dispatchEvent(new Event("change", { bubbles: true })); await settle(); return true; };
  const hex = async (label, v) => { inspector.render(); const f = fieldByLabel(label), code = f && document.getElementById(`${f.id}-hex`); if (!code) return false; code.value = v; code.dispatchEvent(new Event("change", { bubbles: true })); await settle(); return true; };
  // What a drawing is, but for where: each element's kind, look and fading, in order (its clip paths' shapes left out)
  const looks = (el) => [...(el?.querySelectorAll("*") || [])].filter((x) => !x.closest("defs")).map((x) => [x.tagName, (x.getAttribute("style") || "").replace(/url\(#[^)]*\)/g, "url(#)"), x.getAttribute("opacity") || ""].join(" ")).join(" | ");
  const border = (id) => canvas.els.get(id)?.borderEl, drawnOf = (id) => canvas.els.get(id)?.g;
  // A rectangle (or the crop's shape) with the picture's line and outline, beside it: what the picture's border should draw
  const twinOf = (pic) => {
    const mk = pic.mask, shape = mk ? { geom: mk.geom, ...(mk.adj ? { adj: mk.adj } : {}), ...(mk.rounding ? { rounding: mk.rounding } : {}), ...(mk.path ? { path: mk.path } : {}) } : { geom: "rect" };
    return { id: `${pic.id}-twin`, type: "shape", ...shape, frame: [pic.frame[0], pic.frame[1] + 200, pic.frame[2], pic.frame[3]], rot: pic.rot || 0, flip_h: false, flip_v: false,
      fill: null, stroke: pic.border ? { cap: "flat", join: "miter", ...pic.border } : null, ...(pic.outline ? { outline: pic.outline } : {}) };
  };
  const twin = async (pic) => {   // (put in without an undo step of its own)
    store.silent((doc) => { const items = doc.pages[store.pageIndex].items, i = items.findIndex((x) => x.id === `${pic.id}-twin`), t = twinOf(pic); if (i >= 0) items[i] = t; else items.push(t); });
    store.emit("doc", {});
    await settle();
  };
  // The picture's border drawn as its twin's line, once the engine's drawing has come
  const asTwin = async (id) => { await twin(it(id)); const ok = await until(() => looks(border(id)) && looks(border(id)) === looks(drawnOf(`${id}-twin`)), 4000); return [ok, `${looks(border(id))} || twin: ${looks(drawnOf(`${id}-twin`))}`]; };
  const shows = (el, colour, width) => [...(el?.querySelectorAll("path") || [])].some((p) => (p.getAttribute("style") || "").includes(`stroke:${colour}`) && (width == null || (p.getAttribute("style") || "").includes(`stroke-width:${width};`)));

  store.setDoc(await rpc("new_document"));
  canvas.fit();
  await settle();
  const plot = btoa('<svg xmlns="http://www.w3.org/2000/svg" width="120pt" height="80pt" viewBox="0 0 120 80"><rect x="0" y="0" width="120" height="80" fill="#ccddee"/></svg>');
  const file = await rpc("selftest_scratch", "border_plot.svg", plot);
  await app.placeFiles([file], [40, 40], false);
  await settle();
  const pid = store.items().find((x) => x.type === "picture")?.id, pic = () => it(pid);
  if (!pid) return check(false, "a picture is placed for its border checks");

  // A plain picture: Border, then Outline, each one undo step, drawn as a rectangle's line and outline are
  store.select([pid]);
  await tick("Border round it");
  let [ok, detail] = await asTwin(pid);
  check(pic().border?.width === 1 && ok && shows(border(pid), "#000000", 1), "a picture's border is drawn as a rectangle's line", detail);
  const steps = store.history.length;
  await tick("Outline around it");
  [ok, detail] = await asTwin(pid);
  check(pic().outline?.color === "#ffffff" && pic().outline.width === 1 && store.history.length === steps + 1, "Outline around it is kept, one undo step", J([pic().outline, store.history.length - steps]));
  check(ok && shows(border(pid), "#ffffff", 3), "and drawn round the border on the page, 1 pt each side of it, as a rectangle's outline", detail);
  const rpcSvg = (await rpc("picture_border", { ...pic(), frame: [0, 0, pic().frame[2], pic().frame[3]] }))?.svg || "";
  const parsed = document.createElementNS("http://www.w3.org/2000/svg", "g");
  parsed.innerHTML = rpcSvg;
  check(rpcSvg && border(pid).innerHTML === parsed.innerHTML, "the page shows the engine's drawing, as the exports draw it", `${border(pid).innerHTML.slice(0, 200)} vs ${parsed.innerHTML.slice(0, 200)}`);
  store.undo(); await settle();
  [ok, detail] = await asTwin(pid);
  check(!pic().outline && pic().border && ok && !shows(border(pid), "#ffffff"), "undone, the outline goes from the page, the border staying", detail);
  store.redo(); await settle();
  [ok, detail] = await asTwin(pid);
  check(pic().outline && ok && shows(border(pid), "#ffffff", 3), "and redone, it's back", detail);

  // Each of the outline's choices: thickness, colour, a swatch, transparency, Sides; Gaps with a dashed border
  await typeIn("Outline thickness", "2");
  [ok, detail] = await asTwin(pid);
  check(pic().outline.width === 2 && ok && shows(border(pid), "#ffffff", 5), "Outline thickness", detail);
  await hex("Outline colour", "#D55E00");
  [ok, detail] = await asTwin(pid);
  check(pic().outline.color === "#d55e00" && ok && shows(border(pid), "#d55e00", 5), "Outline colour", J(pic().outline) + " " + detail);
  store.update("Swatch", (doc) => { doc.swatches = [...(doc.swatches || []), { id: "bsw", name: "Border blue", color: "#0072b2" }]; });
  inspector.render();
  [...document.querySelectorAll("#inspector button")].find((b) => b.getAttribute("aria-label") === "Swatches for Outline colour")?.click();
  [...document.querySelectorAll(".context-menu .menu-item")].find((b) => b.textContent.includes("Border blue"))?.click();
  await settle();
  [ok, detail] = await asTwin(pid);
  check(pic().outline.color === "#0072b2" && pic().outline.swatch === "bsw" && ok && shows(border(pid), "#0072b2"), "a swatch's colour for the outline, linked to it", J(pic().outline));
  await choose("Outline transparency", "50");
  await settle();
  [ok, detail] = await asTwin(pid);
  check(pic().outline.opacity === 0.5 && ok && border(pid).innerHTML.includes('opacity="0.5"'), "Outline transparency fades it", J(pic().outline) + " " + detail);
  const sides = {};
  // (an unfilled line's outline starts as Both sides with Gaps empty, kept as each side is chosen)
  for (const [side, type] of [["outside", "outside_only_gaps"], ["inside", "inside_gaps"], ["both", "both"]]) {
    await choose("Sides", side);
    await settle();
    [ok, detail] = await asTwin(pid);
    sides[side] = border(pid).innerHTML;
    check(pic().outline.type === type && ok, `Sides: ${side}, drawn as a rectangle's`, `${pic().outline.type} ${detail}`);
  }
  check(new Set(Object.values(sides)).size === 3, "each side draws differently", J(sides));
  await choose("Dash", "dash");
  await settle();
  [ok, detail] = await asTwin(pid);
  check(pic().border.dash === "dash" && ok && (border(pid).querySelectorAll("path").length > 1), "a dashed border is drawn dashed on the page, its outline round it", detail);
  const gaps = {};
  for (const [gap, type] of [["filled", "both_filled"], ["empty", "both"]]) {
    await choose("Gaps", gap);
    await settle();
    [ok, detail] = await asTwin(pid);
    gaps[gap] = border(pid).innerHTML;
    check(pic().outline.type === type && ok, `Gaps: ${gap}, drawn as a rectangle's`, `${pic().outline.type} ${detail}`);
  }
  check(gaps.empty !== gaps.filled, "gaps empty and filled draw differently", J(gaps));
  await typeIn("Line transparency", "50");
  [ok, detail] = await asTwin(pid);
  check(pic().border.opacity === 0.5 && ok, "a see-through border, its outline kept off it as a rectangle's is", detail);
  await typeIn("Line transparency", "0");
  await choose("Dash", "solid");
  await settle();

  // Turned, faded, cropped to an ellipse and to a shape of its own: the border and its outline go round as they should
  store.update("Turn", () => { pic().rot = 30; });
  [ok, detail] = await asTwin(pid);
  const twinBox = drawnOf(`${pid}-twin`).getBoundingClientRect(), picBox = border(pid).getBoundingClientRect();
  check(ok && Math.abs(twinBox.width - picBox.width) < 1 && Math.abs(twinBox.height - picBox.height) < 1, "turned, the border and outline turn with it", `${detail} ${J([twinBox.width, picBox.width, twinBox.height, picBox.height])}`);
  store.update("Fade", () => { pic().rot = 0; pic().opacity = 0.5; });
  await settle();
  const faded = (el) => { for (let x = el; x && x !== canvas.itemsLayer; x = x.parentNode) if (x.getAttribute?.("opacity") && x.getAttribute("opacity") !== "1") return true; return false; };
  check(faded(drawnOf(pid).querySelector("image")) && !faded(border(pid)), "a faded picture's border and outline aren't faded, as in the exports", drawnOf(pid).outerHTML.slice(0, 300));
  // Fades with the picture (border.fade): picture, border and outline faded as one layer (the picture faded once, by the
  // group they're all in), kept as the border changes, gone with the border
  { const fades = () => { const out = []; for (let x = drawnOf(pid).querySelector("image"); x && x !== canvas.itemsLayer; x = x.parentNode) if (x.getAttribute?.("opacity")) out.push([x === drawnOf(pid) ? "item" : x.tagName, x.getAttribute("opacity")]); return out; };
    const was = border(pid).innerHTML, before = store.history.length;
    store.select([pid]);
    const shown = await tick("Fades with the picture");
    await settle();
    const together = J(fades().filter(([, v]) => v !== "1")) === J([["item", "0.5"]]) && border(pid).parentNode === drawnOf(pid) && faded(border(pid));
    check(shown && pic().border.fade === true && store.history.length === before + 1 && together && border(pid).innerHTML === was,
      "Fades with the picture: ticked, the picture, its border and outline fade as one, one undo step", J([shown, pic().border, store.history.length - before, fades(), faded(border(pid))]));
    await hex("Line colour", "#D55E00");
    check(pic().border.fade === true && pic().border.color === "#d55e00", "it stays ticked as the border's colour changes", J(pic().border));
    await typeIn("Line width", "2");
    check(pic().border.fade === true && pic().border.width === 2, "and its width", J(pic().border));
    await hex("Line colour", "#000000"); await typeIn("Line width", "1");
    store.update("Unfade a while", () => { delete pic().opacity; }); await settle();
    check(!faded(border(pid)) && !faded(drawnOf(pid).querySelector("image")), "with the picture not faded, nothing is", J(fades()));
    store.undo(); await settle();
    await tick("Border round it");
    check(!pic().border && !pic().outline, "the border unticked takes it with it", J([pic().border, pic().outline]));
    store.undo(); await settle();
    check(pic().border?.fade === true && pic().opacity === 0.5, "undone, the border is back still fading with the picture", J([pic().border, pic().opacity]));
    await tick("Fades with the picture");
    check(!("fade" in pic().border) && !faded(border(pid)) && faded(drawnOf(pid).querySelector("image")), "unticked, only the picture fades again", J([pic().border, fades()])); }
  store.update("Unfade", () => { delete pic().opacity; });
  for (const mask of [{ geom: "ellipse" }, { geom: "roundRect", rounding: 0.3 }, { geom: "custom", path: { subpaths: [{ w: 100, h: 100, cmds: [["M", 50, 0], ["L", 100, 100], ["L", 0, 100], ["Z"]] }] } }]) {
    store.update("Crop to shape", () => { pic().mask = mask; });
    [ok, detail] = await asTwin(pid);
    check(ok && border(pid).querySelector("path"), `cropped to ${mask.geom === "custom" ? "a shape of its own" : mask.geom === "ellipse" ? "an ellipse" : "a rounded rectangle"}, the border and outline go round that shape`, detail);
  }
  store.update("Uncrop", () => { delete pic().mask; });
  // An equation and a zoom inset have the same sections
  for (const [extra, name, tab] of [[{ equation: { tex: "x^2", size: 6 } }, "an equation", "Equation"], [{ inset: { box: "gone" } }, "a zoom inset", "Picture"]]) {
    store.update("Kind", () => { Object.assign(pic(), extra); delete pic().outline; });
    store.select([pid]);
    inspector.render();
    await tick("Outline around it");
    [ok, detail] = await asTwin(pid);
    check(document.querySelector("#inspector")?.textContent.includes(tab) && pic().outline && ok && shows(border(pid), pic().outline.color), `${name}: its outline is kept and drawn`, detail);
    store.update("Plain", () => { for (const k of Object.keys(extra)) delete pic()[k]; });
  }
  // Unticked, the outline goes and the border stays; the border unticked takes its outline with it
  store.select([pid]);
  await tick("Outline around it");
  [ok, detail] = await asTwin(pid);
  check(!pic().outline && pic().border && ok && looks(border(pid)) && !shows(border(pid), pic().border.color === "#000000" ? "#ffffff" : "#000000"), "Outline unticked: the border stays, drawn alone", detail);
  await tick("Outline around it");
  await tick("Border round it");
  check(!pic().border && !pic().outline && !looks(border(pid)), "Border unticked: the border and its outline go", J([pic().border, pic().outline, border(pid)?.innerHTML]));

  // A picture's title tab gives it a border; its outline goes round frame and tab as one, as on a rectangle frame
  const looksWere = app.prefs.tab_look;
  const type = async (say) => { await until(() => canvas.editing); document.execCommand("insertText", false, say); await settle(); canvas.commitEdit(); await settle(); };
  for (const [frameName, make] of [["a picture", () => pid], ["a rectangle", () => {
    store.update("Frame", (doc) => doc.pages[store.pageIndex].items.push({ id: "bRect", type: "shape", geom: "rect", frame: [240, 40, 120, 80], rot: 0, flip_h: false, flip_v: false,
      fill: null, stroke: { color: "#000000", width: 0.75, dash: "solid", cap: "flat", join: "miter", opacity: 1 } }));
    return "bRect";
  }]]) {
    const fid = make();
    delete app.prefs.tab_look;   // (a first tab's look, joined to its frame, whatever tab an earlier part made last)
    canvas.tabPick = null;
    store.select([fid]);
    await settle();
    app.run("titleTab");
    await type("Dose");
    const g = () => store.items().find((x) => isTabbed(x) && x.items.some((y) => y.id === fid)), edge = () => edgeOf(g());
    if (!edge()) { check(false, `${frameName} gets a title tab joined to it`, J(g() || null)); continue; }
    canvas.tabPick = null;
    store.select([g().id]);
    await settle();
    if (frameName === "a picture") {   // (its line goes round the tab too: no Fades with the picture, and why while it's faded)
      store.update("Fade frame", () => { findDeep(store.items(), fid).opacity = 0.5; }); await settle();
      inspector.render();
      check(!fieldByLabel("Fades with the picture") && document.querySelector("#inspector")?.textContent.includes("doesn’t fade with the picture"),
        "a picture with a title tab joined: no Fades with the picture, and it says why", document.querySelector("#inspector")?.textContent.slice(0, 300));
      store.undo(); await settle();
    }
    const before = store.history.length;
    await tick("Outline around it");
    const out = edge()?.outline;
    await until(() => shows(drawnOf(edge()?.id), out?.color), 4000);
    check(out?.color && store.history.length === before + 1 && shows(drawnOf(edge().id), out.color), `${frameName} with a title tab: Outline around it goes round frame and tab, one undo step`,
      J([out, store.history.length - before, drawnOf(edge()?.id)?.innerHTML.slice(0, 200)]));
    await typeIn("Outline thickness", "1.5");
    await until(() => edge()?.outline?.width === 1.5 && shows(drawnOf(edge().id), edge().outline.color, (edge().stroke?.width || 0) + 3), 4000);
    check(edge()?.outline?.width === 1.5 && shows(drawnOf(edge().id), edge().outline.color, (edge().stroke?.width || 0) + 3), `${frameName} with a title tab: its outline's thickness`, J(edge()?.outline));
    await hex("Outline colour", "#009E73");
    await until(() => shows(drawnOf(edge().id), "#009e73"), 4000);
    check(edge()?.outline?.color === "#009e73" && shows(drawnOf(edge().id), "#009e73"), `${frameName} with a title tab: its outline's colour`, J(edge()?.outline));
    await tick("Outline around it");
    await until(() => !shows(drawnOf(edge()?.id), "#009e73"), 4000);
    check(!edge()?.outline && edge()?.stroke?.width > 0 && !shows(drawnOf(edge().id), "#009e73"), `${frameName} with a title tab: unticked, the outline goes and the line stays`, J(edge()));
  }
  if (looksWere) app.prefs.tab_look = looksWere; else delete app.prefs.tab_look;
}
