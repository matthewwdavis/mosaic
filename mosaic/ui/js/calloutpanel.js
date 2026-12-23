// The Callout panel (Properties, under the tabs): everything a selected callout has, or the one being
// edited inside. Its changes go through app.editCallout, which marks the key as the one to draw from.
import { FADE, KINDS, LEGS, LINE, calloutState, copyable, isZoom, marksFor, mayCopy, partOf } from "./callout.js";
import * as geo from "./calloutgeom.js";
import { isArea } from "./callouttool.js";
import { areaName } from "./calloutzoom.js";
import { ROUND_MAX, ROUND_START } from "./fuse.js";
import { DASHES, button, checkField, colorField, inspector, numField, pictureField, row, section, selectField, tip } from "./inspector.js";
import { dashPicture, fillPicture, framePicture, flarePicture, zoomKindPicture, zoomShapePicture } from "./pictures.js";
import { store } from "./store.js";
import { linked } from "./swatches.js";
import { clone, fmt, h, itemLabel, luminance, parseHex } from "./util.js";

const MARKS = { none: "None", dot: "Dot", ring: "Ring", outline: "Outline", bracket: "Bracket", ticks: "Ticks" };
const hold = (v, lo, hi) => Math.min(Math.max(v, lo), hi);
// Settings that belong together, under a small heading
const part = (title, ...kids) => h("fieldset", { class: "callout-part" }, h("legend", {}, title), ...kids);

// Its lines, and its frame where that looks as they do (own: it has a look of its own, left alone)
const lineParts = (g) => {
  const out = [];
  const walk = (list) => { for (const it of list) if (it.type === "group") walk(it.items); else if (["line1", "line2", "open", "mark", "mark2"].includes(it.part) && it.stroke && !(it.part === "mark" && ownMark(g))) out.push(it); };
  walk(g.items);
  return out;
};
const sameLine = (a, b) => ["color", "width", "dash"].every((k) => (a?.stroke?.[k] ?? LINE[k]) === (b?.stroke?.[k] ?? LINE[k])) && !!a?.outline === !!b?.outline
  && (!a?.outline || (a.outline.color === b.outline.color && a.outline.width === b.outline.width));
const ownFrame = (g) => { const f = partOf(g, "frame"), l = partOf(g, "line1"); return !!f && !!l && (!!g.callout.to.own || !sameLine(f, l)); };
// (an outline round what it starts from may too)
const ownMark = (g) => { const m = partOf(g, "mark"), l = partOf(g, "line1") || partOf(g, "open"); return g.callout.from.mark === "outline" && !!m && !!l && (!!g.callout.from.own || !sameLine(m, l)); };
// The darkest stop of a fade, which its Colour and Strength are
const darkest = (gr) => gr.stops.reduce((a, b) => (dark(b) > dark(a) + 1e-6 ? b : a));
const dark = (st) => (1 - luminance(parseHex(st.color) || "#000000")) * (st.opacity ?? 1);

export function calloutSection(app) {
  const g = app.calloutNow();
  if (!g) return null;
  const c = g.callout, find = (id) => store.item(id), state = calloutState(g, find), edit = (label, fn) => app.editCallout(label, fn);
  const kids = [tip(pictureField("Kind", c.kind, KINDS.map(([value, name]) => ({ value, label: name, picture: () => (value === "flare" ? flarePicture(c.lines.shape) : zoomKindPicture(value === "zoombox" ? "rect" : "circle")) })),
    (v) => app.calloutKind(v)), "Kind", "Lines that flare out from one place to a frame round others, or a box or circle round an area of a picture joined to a frame for more of it. Changed, the callout goes from and to the same places and keeps its looks")];
  if (state.missing) kids.push(h("p", { class: "hint why" }, "What it started from has gone, so it starts from where that was. Drag its round handle onto something else."));
  else if (!state.ok && isZoom(c.kind)) kids.push(h("p", { class: "hint why" }, "One of its ends is inside the other, so no lines go between them. Move the frame away from where it starts."));
  else if (!state.ok) kids.push(h("p", { class: "hint why" }, "Its two ends overlap, so there’s no room for the lines. Move the frame away from where it starts."));
  kids.push(from(app, g, state, edit), frame(app, g, edit), lines(app, g, state, edit), between(app, g, edit));
  if (partOf(g, "open")) kids.push(joins(g, edit));
  kids.push(h("div", { class: "button-row" },
    tip(button("Ungroup", () => app.run("ungroup"), "Ungroup"), "Ungroup", "Takes the callout apart into ordinary objects that look the same. They no longer follow anything"),
    tip(button("Make permanent", () => app.run("fusePermanent"), "Make permanent"), "Make permanent", "Takes the callout apart, with the lines and the frame merged into one ordinary shape")));
  const panel = section("Callout", kids);
  panel.classList.add("callout-section");
  return panel;
}

function from(app, g, { end, missing }, edit) {
  const { kind, from: f } = g.callout, zoom = isZoom(kind), on = f.on.map((id) => store.item(id)).filter(Boolean), one = on.length === 1 ? on[0] : null, kids = [];
  const what = !on.length ? "A place on the page" : one ? itemLabel(one, store.doc) : `${on.length} objects`;
  kids.push(h("p", { class: "hint callout-on" }, what));
  if (one && !missing && zoom) {
    kids.push(tip(selectField("Where", isArea(f) ? "area" : f.at ? "point" : "all", [["area", "An area of it"], ["all", "All of it"], ...(f.at?.k === "point" ? [["point", "A point on it"]] : [])],
      (v) => app.calloutFrom(v)), "Where it starts", "An area marked on the picture, which keeps its place on it as the picture moves, turns or is resized; or all of it. Drag the area’s round handle or its outline to move it, and its corners to resize it"));
  } else if (one && !missing) {
    kids.push(tip(selectField("Where", f.at?.k || "all", [["all", "All of it"], ["point", "A point on it"], ["box", "A box on it"], ["oval", "A circle on it"]],
      (v) => app.calloutFrom(v)), "Where it starts", "All of the object, or a point, box or circle on it, which keeps its place on the object as that moves, turns or is resized. Drag its handles on the page to move it"));
  }
  if (zoom && isArea(f)) {
    const at = !missing && f.at ? f.at : { k: end.k, ellipse: end.k === "oval" && Math.abs(end.w - end.h) > 0.01, corner: end.r || 0 };
    kids.push(tip(pictureField("Area", areaName(at), [["rect", "Rectangle"], ["round", "Rounded rectangle"], ["ellipse", "Ellipse"], ["circle", "Circle"]].map(([value, name]) => ({ value, label: name, picture: () => zoomShapePicture(value) })),
      (v) => app.calloutArea(v)), "Area", "The shape round the area. An empty frame has the same shape until you choose it another"));
    if (f.at?.corner > 0) {
      kids.push(tip(numField("Area corners", f.at.corner * 100, "%", (v) => edit("Area’s corners", (k) => { k.from.at = { ...k.from.at, corner: hold(v / 100, 0, 1) }; }), { min: 0, max: 100, step: 5 }),
        "Area corners", "How round the area’s corners are, from square at 0% to as round as they go at 100%"));
    }
  }
  const marks = marksFor(end);
  kids.push(row(tip(selectField("Mark", f.mark || "none", marks.map((m) => [m, MARKS[m]]), (v) => edit("Callout’s mark", (k) => { k.from.mark = v; })),
    "Mark", end.k === "point" ? "What’s drawn on the point it starts from" : "What’s drawn where it starts: an outline round it, or a bracket or two ticks on the side the lines leave"),
  tip(numField("Gap", f.gap || 0, "pt", (v) => edit("Callout’s gap", (k) => { if (v > 0) k.from.gap = v; else delete k.from.gap; }), { min: 0, step: 0.5 }),
    "Gap", "Space left between what it starts from and the lines")));
  if (["bracket", "ticks"].includes(f.mark)) {
    kids.push(tip(numField(f.mark === "ticks" ? "Tick length" : "Bracket ends", f.legs || LEGS, "pt", (v) => edit("Mark’s length", (k) => { k.from.legs = hold(v, 0.25, 72); }), { min: 0.25, step: 0.5 }),
      "Length", "How long the ticks, or the bracket’s two ends, are"));
  }
  const mark = f.mark === "outline" ? partOf(g, "mark") : null, line = partOf(g, "line1") || partOf(g, "open");
  if (mark && line) {
    const own = ownMark(g);
    kids.push(tip(checkField("Mark has its own line", own, (v) => edit(v ? "Mark’s own line" : "Mark’s line as the lines’", (k, it) => {
      if (v) { k.from.own = true; return; }
      delete k.from.own;
      const l = partOf(it, "line1") || partOf(it, "open"), m = partOf(it, "mark");
      m.stroke = clone(l.stroke);
      m.outline = l.outline ? { ...clone(l.outline), type: "both_filled" } : null;
    })), "Mark has its own line", "Off: the outline round where it starts has the same line as the lines"));
    if (own) kids.push(...lineFields(g, [mark], "Mark", edit));
  }
  kids.push(h("div", { class: "button-row" }, tip(button("Swap ends", () => app.swapCallout(), "Swap ends"), "Swap ends", "The callout goes the other way: from what it framed, to a frame round what it started from")));
  return part("Starts from", ...kids);
}

function frame(app, g, edit) {
  const { kind, from: f, to } = g.callout, zoom = isZoom(kind), on = to.on.filter((id) => store.item(id)), u = app.panelUnits(), shown = to.show !== false, follows = on.length > 0 && !to.hand, kids = [];
  const n = on.length;
  kids.push(tip(checkField("Show the frame", shown, (v) => edit(v ? "Show callout’s frame" : "Hide callout’s frame", (k) => { if (v) delete k.to.show; else k.to.show = false; })),
    "Show the frame", "Off: only the lines are drawn, up to where the frame would be"));
  if (n) {
    kids.push(tip(checkField(n === 1 ? "Follow what’s in it" : `Follow the ${n} objects in it`, follows, (v) => edit(v ? "Frame follows" : "Frame stays", (k) => { if (v) delete k.to.hand; else k.to.hand = true; })),
      "Follow what’s in it", "The frame stays round its panels as they move or change size. Dragging the frame yourself turns this off; ticking it puts the frame back round them"));
  }
  const pic = zoom && copyable(f, (id) => store.item(id));
  if ((pic || to.copy) && mayCopy({ to })) {
    kids.push(tip(checkField("Show enlarged copy", !!to.copy, (v) => app.calloutCopy(v)), "Show enlarged copy",
      "The area of the picture, enlarged to fill the frame. It follows the area as you move, resize or reshape that, and the frame keeps its proportions"));
  }
  kids.push(h("div", { class: "button-row" }, tip(button("Frame what’s inside", () => app.calloutTakeIn(), "Frame what’s inside"), "Frame what’s inside",
    "The frame stays where it is, and follows everything that’s in it now")));
  kids.push(row(tip(numField("Margin", to.margin[0], u, (v) => edit("Callout’s margin", (k) => { k.to.margin = [v, v, v, v]; if (k.to.on.length) delete k.to.hand; }),
    { mixed: to.margin.some((v) => Math.abs(v - to.margin[0]) > 0.05) }), "Margin", "How far outside its panels the frame is, on every side"),
  tip(numField("Corners", to.r || 0, "pt", (v) => edit("Callout’s corners", (k) => { k.to.r = Math.max(v, 0); if (!k.to.on.length) delete k.to.like; }), { min: 0, step: 0.5 }), "Corners", "The radius of the frame’s corners; 0 is square")));
  const like = zoom && !n;
  kids.push(tip(pictureField("Shape", like && to.like ? "like" : to.shape || "box", [...(like ? [["like", "As the area"]] : []), ["box", "Rectangle"], ["oval", "Ellipse"]].map(([value, name]) => ({ value, label: name, picture: () => (value === "like" ? zoomKindPicture(to.shape === "oval" ? "circle" : "rect") : framePicture(value)) })),
    (v) => edit("Callout’s frame", (k) => {
      if (v === "like") { k.to.like = true; return; }
      if (!k.to.on.length) delete k.to.like;
      if (v === "oval") k.to.shape = "oval"; else delete k.to.shape;
    })), "Shape", zoom ? "The frame’s shape: the area’s own, or a rectangle or an ellipse whatever that is" : "A rectangle or an ellipse round the panels"));
  if (!shown) return part("Frame", ...kids);
  kids.push(tip(checkField("Open between the lines", !!to.open, (v) => edit(v ? "Open the frame" : "Close the frame", (k) => { if (v) k.to.open = true; else delete k.to.open; })),
    "Open between the lines", "The side the lines land on is left out between them, so the frame opens into the flare"));
  const fill = to.fill ? partOf(g, "fill", store.items())?.fill : null;
  kids.push(tip(checkField("Fill", !!to.fill, (v) => edit(v ? "Fill the frame" : "No fill in the frame", (k) => { if (v) k.to.fill = true; else delete k.to.fill; })),
    "Fill", "A colour behind the framed panels. It goes under them, whatever the callout is over"));
  if (fill) {
    kids.push(colorField("Fill colour", fill.color || "#ffffff", (v, sw) => edit("Frame’s fill", (k, it, doc) => {
      const f = partOf(it, "fill", doc.pages[store.pageIndex].items);
      f.fill = linked({ color: v, opacity: f.fill?.opacity ?? 1 }, sw);
    }), fill.swatch));
  }
  if (partOf(g, "frame") && partOf(g, "line1")) {
    const own = ownFrame(g);
    kids.push(tip(checkField("Line of its own", own, (v) => edit(v ? "Frame’s own line" : "Frame’s line as the lines’", (k, it) => {
      if (v) { k.to.own = true; return; }
      delete k.to.own;
      const l = partOf(it, "line1"), f = partOf(it, "frame");
      f.stroke = clone(l.stroke);
      f.outline = l.outline ? { ...clone(l.outline), type: "both_filled" } : null;
    })), "Line of its own", "Off: the frame’s line is the same as the lines’"));
    if (own) kids.push(...lineFields(g, [partOf(g, "frame")], "Frame", edit));
  }
  return part("Frame", ...kids);
}

// Width, colour, dash and the second line of some of its objects
function lineFields(g, its, name, edit) {
  const it = its[0], st = it.stroke, ids = new Set(its.map((x) => x.id));
  const each = (label, fn) => edit(label, (k, now) => { const walk = (list) => { for (const x of list) if (x.type === "group") walk(x.items); else if (ids.has(x.id)) fn(x); }; walk(now.items); });
  const out = [row(colorField(`${name} colour`, st.color || "#000000", (v, sw) => each(`${name} colour`, (x) => { x.stroke = linked({ ...x.stroke, color: v }, sw); }), st.swatch),
    tip(numField(`${name} width`, st.width ?? 1, "pt", (v) => each(`${name} width`, (x) => { x.stroke = { ...x.stroke, width: Math.max(v, 0) }; }), { min: 0, step: 0.25 }), `${name} width`, "How thick it is; the Style tab has everything else")),
  tip(pictureField(`${name} dash`, typeof st.dash === "string" ? st.dash : "solid", DASHES.map(([value, words]) => ({ value, label: words, picture: () => dashPicture(st, value) })),
    (v) => each(`${name} dash`, (x) => { x.stroke = { ...x.stroke, dash: v }; })), `${name} dash`, "Solid, dashed or dotted; how far apart the dashes are is in the Style tab")];
  out.push(tip(checkField("Double line", !!it.outline, (v) => each(v ? "Double line" : "Single line", (x) => {
    x.outline = v ? { color: luminance(parseHex(x.stroke.color) || "#000000") > 0.4 ? "#000000" : "#ffffff", width: 0.75, opacity: 1, ...(x.type === "shape" && x.geom !== "custom" ? { type: "both_filled" } : {}) } : null;
  })), "Double line", "A second colour along both sides of the line"));
  if (it.outline) {
    out.push(row(colorField("Edge colour", it.outline.color, (v, sw) => each("Edge colour", (x) => { x.outline = linked({ ...x.outline, color: v }, sw); }), it.outline.swatch),
      numField("Edge width", it.outline.width ?? 1, "pt", (v) => each("Edge width", (x) => { x.outline = { ...x.outline, width: Math.max(v, 0.05) }; }), { min: 0.05, step: 0.25 })));
  }
  return out;
}

function lines(app, g, { ok, b, s, t }, edit) {
  const { lines: l } = g.callout, shape = l.shape || "straight", kids = [], its = lineParts(g);
  kids.push(tip(pictureField("Lines", shape, [["straight", "Straight"], ["bent", "With a bend"], ["curved", "Curved"]].map(([value, name]) => ({ value, label: name, picture: () => flarePicture(value) })),
    (v) => edit("Callout’s lines", (k) => { k.lines.shape = v; })), "Lines", "Straight to the frame, with one corner on the way, or curved"));
  if (ok && b.over) kids.push(h("p", { class: "hint" }, "The two ends overlap, so the lines go straight along the outside of both."));
  kids.push(tip(selectField("Lines go to", l.run === "outside" ? "outside" : "near", [["near", "The side that faces"], ["outside", "The outside edges"]],
    (v) => edit("Where lines go", (k) => { k.lines.run = v; delete k.lines.leave; delete k.lines.land; })),
  "Lines go to", "The side that faces: to the two corners on the frame’s nearest side. The outside edges: past them, touching each end at its widest"));
  if (ok && !b.over) {
    // Where each line leaves and lands, along its side: mosaic's place, or the one typed or dragged
    const field = (what, k) => {
      const land = what === "land", e = land ? t : s, side = land ? b.sides.t : b.sides.s, at = geo.shareAt(e, side, land ? b.lines[k].to.p : b.lines[k].from.p, b.m, land);
      return shareField(`Line ${k + 1} ${land ? "lands" : "leaves"}`, at * 100, Number.isFinite(l[what]?.[k]), (v) => edit(`Where a line ${land ? "lands" : "leaves"}`, (key) => {
        const list = [...(key.lines[what] || [null, null])], other = list[1 - k];
        list[k] = v === null ? null : hold(v / 100, 0, 1);
        if (v !== null && Number.isFinite(other)) list[k] = k ? Math.max(list[k], other) : Math.min(list[k], other);   // (they never cross)
        if (list.some(Number.isFinite)) key.lines[what] = list; else delete key.lines[what];
      }));
    };
    if (s.k !== "point" && (s.k === "oval" || b.sides.s !== null)) kids.push(row(field("leave", 0), field("leave", 1)));
    if (t.k === "oval" || b.sides.t !== null) kids.push(row(field("land", 0), field("land", 1)));
    if (shape !== "straight" && b.lines[0].bend) {
      kids.push(row(tip(numField(shape === "bent" ? "Bend at" : "Curve", (l.bend ?? 0.5) * 100, "%", (v) => edit("Bend", (k) => { k.lines.bend = hold(v / 100, 0, 1); }), { min: 0, max: 100, step: 5 }),
        "Bend", "How far along the way to the frame the lines bend"),
      shape === "bent" ? tip(numField("Opening", Number.isFinite(l.opening) ? l.opening : Math.hypot(...[0, 1].map((i) => b.lines[0].bend[i] - b.lines[1].bend[i])), "pt", (v) => edit("Opening", (k) => { k.lines.opening = Math.max(v, 0); }), { min: 0, step: 1 }),
        "Opening", "How far apart the two lines are where they bend") : null));
    }
  }
  if (["leave", "land", "bend", "opening", "shift"].some((k) => l[k] !== undefined)) {
    kids.push(h("div", { class: "button-row" }, tip(button("Put the lines back", () => edit("Lines back in place", (k) => { for (const x of ["leave", "land", "bend", "opening", "shift"]) delete k.lines[x]; }), "Put the lines back"),
      "Put the lines back", "Forgets where you put the lines’ ends and bends, so mosaic places them")));
  }
  if (its.length) kids.push(...lineFields(g, ownFrame(g) || !partOf(g, "frame") ? its : [...its, partOf(g, "frame")], "Line", edit));
  return part("Lines", ...kids);
}
// A place along a side in percent: grey while mosaic places it; emptied, mosaic does again
function shareField(text, value, set, onCommit) {
  const field = numField(text, 0, "%", () => {}, { min: 0, max: 100, step: 5, mixed: true }), input = field.querySelector("input");
  input.placeholder = fmt(value, 1);
  if (set) input.value = fmt(value, 1);
  input.addEventListener("change", () => {
    const v = input.value.trim() === "" ? null : parseFloat(input.value);
    if (v === null ? set : Number.isFinite(v)) onCommit(v);
  });
  return tip(field, text, "How far along the side, from the line’s own end of it. Grey: where mosaic puts it. Empty the box to go back to that");
}

function between(app, g, edit) {
  const { area } = g.callout, it = partOf(g, "area"), fill = it?.fill || null, gr = fill?.gradient || null, kids = [];
  const mode = area.show === false || !fill ? "none" : gr ? "gradient" : "solid", stop = gr ? darkest(gr) : null, colour = gr ? stop.color : fill?.color || FADE.color;
  const sample = { fill: fill || clone(FADE) };
  kids.push(tip(pictureField("Fill between", mode, [["none", "Nothing"], ["gradient", "Fade"], ["solid", "Plain colour"]].map(([value, name]) => ({ value, label: name, picture: () => fillPicture(sample, value) })),
    (v) => edit("Between the lines", (k, now) => {
      if (v === "none") { k.area.show = false; return; }
      delete k.area.show;
      const made = v === "solid" ? { color: colour, opacity: stop?.opacity ?? fill?.opacity ?? 0.85 } : fadeOf(colour, fill?.opacity ?? 0.85), at = partOf(now, "area");
      if (v === "gradient" && k.kept?.area?.fill?.gradient) return;   // (the fade it had)
      if (at) { if (!at.fill?.gradient || v !== "gradient") at.fill = made; } else (k.kept ||= {}).area = { fill: made };
      if (v === "gradient") { delete k.area.angle; delete k.area.turn; }
    })), "Between the lines", "The area between the two lines: nothing, a fade from one end to the other, or a plain colour"));
  if (mode === "none") return part("Between the lines", ...kids);
  const set = (label, fn) => edit(label, (k, now) => { const x = partOf(now, "area"); x.fill = clone(x.fill); fn(x.fill, k); });
  kids.push(row(colorField("Colour", colour, (v, sw) => set("Colour between the lines", (f) => {
    if (!f.gradient) { Object.assign(f, { color: v }); if (sw) f.swatch = sw; else delete f.swatch; return; }
    const was = darkest(f.gradient).color;
    for (const st of f.gradient.stops) if (st.color === was) { st.color = v; delete st.swatch; if (sw) st.swatch = sw; }
    f.color = v;
  }), stop?.swatch || fill.swatch, { prop: "fill" }),
  tip(numField("Strength", (gr ? stop.opacity ?? 1 : fill.opacity ?? 1) * 100, "%", (v) => set("Strength between the lines", (f) => {
    if (f.gradient) darkest(f.gradient).opacity = hold(v / 100, 0, 1); else f.opacity = hold(v / 100, 0, 1);
  }), { min: 0, max: 100, step: 5 }), "Strength", "How solid the colour is; at 0% it can’t be seen")));
  if (gr && gr.type !== "radial") {
    const start = stop.pos <= 0.5;
    kids.push(tip(selectField("Darkest", start ? "start" : "frame", [["start", "Where it starts"], ["frame", "At the frame"]], (v) => {
      if ((v === "start") !== start) set("Fade the other way", (f) => { f.gradient.stops = f.gradient.stops.map((st) => ({ ...st, pos: Math.round((1 - st.pos) * 1e6) / 1e6 })).reverse(); });
    }), "Darkest", "Which end of the fade the colour is strongest at"));
  }
  return part("Between the lines", ...kids);
}
const fadeOf = (color, opacity) => { const f = clone(FADE); f.color = color; Object.assign(f.gradient.stops[0], { color, opacity }); return f; };

// An opened frame and its lines are one line, so its corners where they meet round here
function joins(g, edit) {
  const r = partOf(g, "open").round_joins || 0;
  return part("Joins", inspector.roundField([r], (on, radius) => edit(on ? "Round joins" : "Sharp joins", (k, it) => {
    const x = partOf(it, "open");
    if (on) x.round_joins = hold(radius ?? inspector.app.prefs.fuse_round ?? ROUND_START, 0.1, ROUND_MAX); else delete x.round_joins;
  }), "The corners where the lines meet the frame rounded, by this many points"));
}
