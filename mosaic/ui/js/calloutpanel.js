// The Callout panel (Properties, under the tabs): everything a selected callout has, or the one being
// edited inside. Its changes go through app.editCallout, which marks the key as the one to draw from.
import { FADE, KINDS, LEGS, LINE, calloutState, copyable, isBracket, isLeader, isZoom, joinOf, marksFor, mayCopy, outlinesOf, partOf } from "./callout.js";
import * as geo from "./calloutgeom.js";
import { DEPTH, GAP, SHAPES } from "./calloutbrace.js";
import { isWide, tipShare } from "./calloutbracket.js";
import { SIDE_NAMES, cutName } from "./calloutcut.js";
import { ANGLES, BOW } from "./calloutlead.js";
import { MATCH } from "./calloutapp.js";
import { mayTakeIn } from "./calloutleader.js";
import { isArea } from "./callouttool.js";
import { areaName } from "./calloutzoom.js";
import { ROUND_MAX, ROUND_START } from "./fuse.js";
import { DASHES, HEADS, SIZES, button, checkField, colorField, inspector, numField, pictureField, row, section, selectField, tip } from "./inspector.js";
import { bracePicture, capPicture, dashPicture, fillPicture, framePicture, flarePicture, headPicture, joinPicture, leaderPicture, zoomKindPicture, zoomShapePicture } from "./pictures.js";
import { canvas } from "./canvas.js";
import { store } from "./store.js";
import { linked } from "./swatches.js";
import { clone, fmt, h, itemLabel, luminance, parseHex } from "./util.js";

const MARKS = { none: "None", dot: "Dot", ring: "Ring", outline: "Outline", bracket: "Bracket", ticks: "Ticks" };
const MATCHES = { flare: "Gives every other flare on this page this one’s lines, frame and fade. Each keeps what it starts from and frames, and the parts of its outlines left out",
  zoom: "Gives every other one of this kind on this page this one’s lines, frame and fade. Each keeps its area and what it frames, and the parts of its outlines left out",
  leader: "Gives every other leader line on this page this one’s line, ends, bend and label look. Each keeps its words and what it points at",
  bracket: "Gives every other bracket and brace made with Callout on this page this one’s shape, line and label look. Each keeps its words, what it spans and what it goes to" };
const hold = (v, lo, hi) => Math.min(Math.max(v, lo), hi);
// Settings that belong together, under a small heading
const part = (title, ...kids) => h("fieldset", { class: "callout-part" }, h("legend", {}, title), ...kids);

// Its lines, and its frame where that looks as they do (own: it has a look of its own, left alone)
const lineParts = (g) => {
  const out = [];
  const walk = (list) => { for (const it of list) if (it.type === "group") walk(it.items); else if (["line1", "line2", "open", "mark", "mark2", "brace1", "brace2"].includes(it.part) && it.stroke && !(it.part === "mark" && ownMark(g))) out.push(it); };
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
  const kids = [tip(pictureField("Kind", c.kind, KINDS.map(([value, name]) => ({ value, label: name, picture: () => (value === "bracket" ? bracePicture(isBracket(g) ? c.bracket.shape : "brace") : value === "leader" ? leaderPicture(isLeader(c.kind) ? c.lines.shape : "curved") : value === "flare" ? flarePicture(c.lines.shape) : zoomKindPicture(value === "zoombox" ? "rect" : "circle")) })),
    (v) => app.calloutKind(v)), "Kind", "Lines that flare out from one place to a frame round others; a box or circle round an area of a picture joined to a frame for more of it; one line from what it points at to a label; or a bracket or brace along what it spans. Changed, the callout goes from and to the same places and keeps its looks")];
  if (state.missing) kids.push(h("p", { class: "hint why" }, "What it started from has gone, so it starts from where that was. Drag its round handle onto something else."));
  else if (isBracket(g) && (state.plain || state.ok)) ;   // eslint-disable-line no-empty
  else if (state.behind) kids.push(h("p", { class: "hint why" }, "What it goes to isn’t out from the bracket, so no line goes there. Choose another Side, or move one of them."));
  else if (!state.ok && isLeader(c.kind)) kids.push(h("p", { class: "hint why" }, "What it points at is in its label, so there’s no room for the line. Move one of them, or drag the round handle to the place it should point at."));
  else if (!state.ok && isZoom(c.kind)) kids.push(h("p", { class: "hint why" }, "One of its ends is inside the other, so no lines go between them. Move the frame away from where it starts."));
  else if (!state.ok) kids.push(h("p", { class: "hint why" }, "Its two ends overlap, so there’s no room for the lines. Move the frame away from where it starts."));
  if (isBracket(g)) {
    kids.push(bracket(app, g, state, edit), fromTip(app, g, state, edit));
    if (c.bracket.go === "flare") kids.push(frame(app, g, edit), lines(app, g, state, edit), between(app, g, edit));
    else kids.push(part("Line", ...lineFields(g, lineParts(g), "Line", edit)));
  } else if (isLeader(c.kind)) kids.push(from(app, g, state, edit), label(app, g, state, edit), leader(app, g, state, edit));
  else kids.push(from(app, g, state, edit), frame(app, g, edit), lines(app, g, state, edit), between(app, g, edit));
  if (partOf(g, "open")) kids.push(joins(g, edit));
  kids.push(h("div", { class: "button-row" },
    tip(button("Ungroup", () => app.run("ungroup"), "Ungroup"), "Ungroup", "Takes the callout apart into ordinary objects that look the same. They no longer follow anything"),
    tip(button(`Match the page’s ${MATCH[c.kind][0]}`, () => app.matchCallouts(), `Match ${MATCH[c.kind][0]}`), `Match ${MATCH[c.kind][0]}`, MATCHES[isZoom(c.kind) ? "zoom" : c.kind]),
    joinOf(g) ? tip(button("Make permanent", () => app.run("fusePermanent"), "Make permanent"), "Make permanent", "Takes the callout apart, with the lines and the frame merged into one ordinary shape") : null));
  const panel = section("Callout", kids);
  panel.classList.add("callout-section");
  return panel;
}

function from(app, g, { end, missing }, edit) {
  const { kind, from: f } = g.callout, zoom = isZoom(kind), one1 = isLeader(kind), on = f.on.map((id) => store.item(id)).filter(Boolean), one = on.length === 1 ? on[0] : null, kids = [];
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
  const marks = marksFor(end, kind), gap = tip(numField(one1 ? "Gap at the point" : "Gap", f.gap || 0, "pt", (v) => edit("Callout’s gap", (k) => { if (v > 0) k.from.gap = v; else delete k.from.gap; }), { min: 0, step: 0.5 }),
    one1 ? "Gap at the point" : "Gap", one1 ? "Space left between what it points at and the line’s end" : "Space left between what it starts from and the lines");
  const stacked = one1 ? null : stackField(app, g);
  if (marks.length < 2) kids.push(gap);
  else kids.push(row(tip(selectField("Mark", f.mark || "none", marks.map((m) => [m, MARKS[m]]), (v) => edit("Callout’s mark", (k) => { k.from.mark = v; })),
    "Mark", end.k === "point" ? "What’s drawn on the point it starts from" : "What’s drawn where it starts: an outline round it, or a bracket or two ticks on the side the lines leave"),
  gap));
  if (["bracket", "ticks"].includes(f.mark)) {
    kids.push(tip(numField(f.mark === "ticks" ? "Tick length" : "Bracket ends", f.legs || LEGS, "pt", (v) => edit("Mark’s length", (k) => { k.from.legs = hold(v, 0.25, 72); }), { min: 0.25, step: 0.5 }),
      "Length", "How long the ticks, or the bracket’s two ends, are"));
  }
  const mark = f.mark === "outline" ? partOf(g, "mark") : null, line = partOf(g, "line1") || partOf(g, "open");
  if (mark && line) {
    const own = ownMark(g);
    kids.push(tip(checkField("Line of its own", own, (v) => edit(v ? "Mark’s own line" : "Mark’s line as the lines’", (k, it) => {
      if (v) { k.from.own = true; return; }
      delete k.from.own;
      const l = partOf(it, "line1") || partOf(it, "open"), m = partOf(it, "mark");
      m.stroke = clone(l.stroke);
      m.outline = l.outline ? { ...clone(l.outline), type: "both_filled" } : null;
    })), "Line of its own", "Off: the outline round where it starts has the same line as the lines"));
    if (own) kids.push(...lineFields(g, [mark], "Mark", edit));
  }
  if (f.mark === "outline" && !one1) {
    kids.push(tip(checkField("Open between the lines", !!f.open, (v) => edit(v ? "Open the mark" : "Close the mark", (k) => { if (v) k.from.open = true; else delete k.from.open; })),
      "Open between the lines", "The part of the outline between the two lines is left out, so it opens into them"), ...sidesField(app, g, "from"));
  }
  if (one1) { kids.push(stackField(app, g)); return part("Points at", ...kids.filter(Boolean)); }
  if (stacked) kids.push(stacked);
  kids.push(h("div", { class: "button-row" }, tip(button("Swap ends", () => app.swapCallout(), "Swap ends"), "Swap ends", "The callout goes the other way: from what it framed, to a frame round what it started from")));
  return part("Starts from", ...kids);
}

// Whether it lies over what it starts from, or under it
function stackField(app, g) {
  const over = app.calloutOver(g);
  return over === null ? null : tip(selectField("Lies", over, [...(over === "between" ? [["between", "Between them"]] : []), ["over", "In front of it"], ["under", "Behind it"]], (v) => { if (v !== "between") app.calloutStack(v === "over"); }),
    "Lies", "In front of what it starts from, so the callout’s end shows over it, or behind, so that covers the callout’s end (a point on a plot stays in view). Bring to front, Send to back and the other Arrange commands change it too");
}
// A bracket: what it spans, where it is and its shape
const SIDES = ["Above", "Right", "Below", "Left"];
function bracket(app, g, { braces: p, missing }, edit) {
  const { from: f, bracket: k } = g.callout, on = f.on.map((id) => store.item(id)).filter(Boolean), at = p.from || p.to, kids = [];
  kids.push(h("p", { class: "hint callout-on" }, !on.length ? "A place on the page" : on.length === 1 ? itemLabel(on[0], store.doc) : `${on.length} objects`));
  if (on.length && !missing) {
    kids.push(tip(selectField("Spans", f.at ? "part" : "all", [["all", "All of a side"], ["part", "Part of it"]], (v) => app.bracketSpan(v === "all")), "Spans",
      "All of a side of what it’s on, which it follows as that changes size, or part of it. Drag the bracket’s two ends to choose the part: they pull onto the ends of the side and onto edges and ticks beside it, unless ⌘ (Ctrl on Windows) is held"));
  }
  if (p.target) {
    kids.push(tip(selectField("Is on", k.where || "from", [["from", "What it spans"], ["to", "What it goes to"], ["both", "Both ends"]], (v) => app.bracketWhere(v)), "Is on",
      "Where the bracket is drawn: on what it spans, on what the callout goes to, or one on each, their tips towards each other"));
  }
  kids.push(tip(pictureField("Shape", k.shape || "square", SHAPES.map(([value, name]) => ({ value, label: name, picture: () => bracePicture(value) })), (v) => edit("Bracket’s shape", (x) => { x.bracket.shape = v; for (const key of ["depth", "curve"]) delete x.bracket[key]; })),
    "Shape", "A square bracket, a round one or a curly brace"));
  // (the side by where it is on the page, however the object's turned)
  const name = (i) => { const [x, y] = geo.faceOf(p.span, i); return SIDES[Math.abs(y) >= Math.abs(x) ? (y < 0 ? 0 : 2) : x > 0 ? 1 : 3]; }, sides = p.span.h < 1e-6 ? [0, 2] : [0, 1, 2, 3];
  if (p.from) {
    kids.push(tip(selectField("Side", Number.isInteger(k.side) || !p.target ? String(p.sides.from) : "auto", [...(p.target ? [["auto", `Facing (${name(p.sides.from).toLowerCase()})`]] : []), ...sides.map((i) => [String(i), name(i)])],
      (v) => edit("Bracket’s side", (x) => { if (v === "auto") delete x.bracket.side; else x.bracket.side = +v; })), "Side", "Which side of what it spans it’s on. Facing: the one towards what it goes to"));
  }
  kids.push(row(tip(numField("Depth", k.depth ?? DEPTH[k.shape || "square"], "pt", (v) => edit("Bracket’s depth", (x) => { x.bracket.depth = Math.max(v, 0.25); }), { min: 0.25, step: 0.5 }), "Depth", "How far the bracket reaches out, from its two ends to its tip"),
    tip(numField("Gap", k.gap ?? GAP, "pt", (v) => edit("Bracket’s gap", (x) => { x.bracket.gap = v; }), { step: 0.5 }), "Gap", "Space between what it spans and the bracket’s ends; less than 0, it reaches over it")));
  const curly = k.shape === "brace", tips = [[p.from, "from", "Tip at"], [p.to, "to", p.from ? "Other tip at" : "Tip at"]].filter(([b]) => b && (curly || b.long - 2 * b.curve > 0.5))
    .map(([b, end, text]) => shareField(text, tipShare(b) * 100, Number.isFinite((end === "to" ? k.to : k)?.tip), (v) => app.bracketTip(end, v === null ? null : hold(v / 100, 0, 1)),
      "How far along the bracket its tip is, from its left end or its top. Grey: the middle. Empty the box to go back to that"));
  kids.push(row(tips[0] || null, tip(numField(curly ? "Curve" : "Corners", at.curve, "pt", (v) => edit("Bracket’s curve", (x) => { x.bracket.curve = Math.max(v, 0); }), { min: 0, step: 0.5 }), curly ? "Curve" : "Corners",
    curly ? "How far along the brace each of its four curves goes" : "How far along the bracket its two corners’ curves go; 0 is square"), tips[1] || null));
  kids.push(stackField(app, g));
  return part("Bracket", ...kids.filter(Boolean));
}
// What goes on from its tip, and its label
function fromTip(app, g, state, edit) {
  const { bracket: k, to, label: l } = g.callout, on = to.on.map((id) => store.item(id)).filter(Boolean), go = k.go || "none", own = !!partOf(g, "label"), kids = [];
  if (on.length) {
    kids.push(h("p", { class: "hint callout-on" }, `Opens towards ${on.length === 1 ? itemLabel(on[0], store.doc) : `${on.length} objects`}`));
    kids.push(h("div", { class: "button-row" }, on.length === 1 && !own && mayTakeIn(on[0]) ? tip(button("Make it the label", () => app.bracketTakeLabel(), "Make it the label"), "Make it the label", "It becomes the bracket’s label, where it is, box and all: they move, copy and delete together") : null,
      tip(button("Let go of it", () => app.bracketFree(), "Let go of it"), "Let go of it", "The bracket no longer goes to anything: it stays on the side it’s on")));
  }
  kids.push(tip(pictureField("From the tip", go, [["none", "Nothing"], ["line", "A line"], ["flare", "Lines to a frame"]].map(([value, name]) => ({ value, label: name, picture: () => bracePicture(k.shape || "square", value) })), (v) => app.bracketGo(v)),
    "From the tip", "Nothing: the bracket by itself. A line: from its tip to its label, an object or a place. Lines to a frame: two that flare out to a frame round panels"));
  kids.push(tip(checkField("Label", own, (v) => app.bracketLabel(v)), "Label", "Words at the bracket’s tip, which go with it. Double-click them to type, and drag them anywhere"));
  if (l?.off) kids.push(h("div", { class: "button-row" }, tip(button("Put the label back", () => edit("Label back at the tip", (x) => { delete x.label.off; }), "Put the label back"), "Put the label back", "Straight out from the tip again")));
  if (own || go === "line") {
    kids.push(tip(numField(go === "line" ? "Gap at its end" : "Gap at the label", to.gap ?? (go === "line" ? state.gap || 1.5 : 1.5), "pt", (v) => edit("Bracket’s gap", (x) => { x.to.gap = Math.max(v, 0); }), { min: 0, step: 0.5 }), "Gap",
      go === "line" ? "Space left between the line and what it goes to" : "Space left between the bracket’s tip and its label"));
  }
  if (go === "flare") {
    kids.push(tip(checkField("From the ends of the bracket", isWide(k), (v) => edit("Where the lines start", (x) => { x.bracket.wide = v; })), "From the ends of the bracket",
      "On: a line from each end of the bracket’s straight part, so the bracket opens into the frame. Off: both from its tip"));
  }
  if (go === "line") kids.push(...lineWay(g, state, edit));
  return part("From the tip", ...kids);
}

// A leader's label: whose it is, and how the line meets it
function label(app, g, { label: it, lost, t, gap, b, ok }, edit) {
  const { to } = g.callout, own = !!partOf(g, "label"), kids = [];
  kids.push(h("p", { class: "hint callout-on" }, lost ? "Its label has gone. Drag the line’s end onto another, or add one." : !it ? "A place on the page" : own ? "Its own label. Double-click it to type" : itemLabel(it, store.doc)));
  if (!it) kids.push(h("div", { class: "button-row" }, tip(button("Add a label", () => app.addLeaderLabel(), "Add a label"), "Add a label", "A text box where the line ends, ready to type in")));
  else if (own || (mayTakeIn(it) && !to.spot)) {
    kids.push(tip(checkField("Label moves with the line", own, (v) => app.leaderLabel(v)), "Label moves with the line",
      "On: the label is part of the leader, so they move, copy and delete together. Off: it’s an object of its own, which the line follows"));
  }
  if (t.k !== "point") {
    kids.push(tip(numField("Gap at the label", gap, "pt", (v) => edit("Gap at the label", (k) => { k.to.gap = Math.max(v, 0); }), { min: 0, step: 0.5 }),
      "Gap at the label", "Space left between the line and the label’s letters, or the edge of its box or picture"));
    kids.push(tip(selectField("Leaves from", to.place && ok && b.hand ? "hand" : to.near ? "near" : "middle", [["middle", "Middle of a side"], ["near", "Nearest place"], ...(to.place ? [["hand", "Where you put it"]] : [])],
      (v) => { if (v !== "hand") edit("Where the line leaves its label", (k) => { delete k.to.place; if (v === "near") k.to.near = true; else delete k.to.near; }); }),
    "Leaves from", "The middle of the label’s side that faces what it points at, or the place on that side nearest to it. Drag the diamond at the line’s end to put it anywhere round the label, or with ⌘ (Ctrl on Windows) held over it; double-click it to put it back"));
  }
  return part("Label", ...kids);
}
// A leader's line: its way, its ends and its look
function leader(app, g, state, edit) {
  const it = partOf(g, "line1");
  return part("Line", ...lineWay(g, state, edit), ...(it ? lineFields(g, [it], "Line", edit, it.points.length > 2 && it.curve !== "smooth") : []));
}
function lineWay(g, { ok, b }, edit) {
  const { lines: l } = g.callout, shape = l.shape || "straight", it = partOf(g, "line1"), kids = [];
  kids.push(tip(pictureField("Line", shape, [["straight", "Straight"], ["bent", "With an elbow"], ["curved", "Curved"]].map(([value, name]) => ({ value, label: name, picture: () => leaderPicture(value) })),
    (v) => edit("Line’s shape", (k) => { k.lines.shape = v; })), "Line", "Straight from the point to the label, with one elbow, or curved"));
  if (shape === "bent") {
    const free = !Number.isFinite(l.angle) && Number.isFinite(l.stub), angle = free ? "hand" : String(l.angle ?? 45);
    kids.push(tip(selectField("Elbow", angle, [...ANGLES.map((a) => [String(a), `${a}°`]), ["hand", "Any angle"]], (v) => edit("Line’s elbow", (k) => {
      delete k.lines.angle;
      delete k.lines.stub;
      if (v === "hand") k.lines.stub = Math.max(ok ? Math.hypot(b.handle[0] - b.to[0], b.handle[1] - b.to[1]) : 10, 2); else k.lines.angle = +v;
    })), "Elbow", "How far the line turns at its elbow, after it comes straight out of the label. Dragging the elbow pulls onto these angles; hold ⌘ (Ctrl on Windows) for any other"));
    if (free) kids.push(tip(numField("Straight part", l.stub, "pt", (v) => edit("Line’s elbow", (k) => { k.lines.stub = Math.max(v, 0); }), { min: 0, step: 1 }), "Straight part", "How far straight out of the label the line goes before its elbow"));
    if (ok && !b.fits) kids.push(h("p", { class: "hint" }, "There’s no room for this angle here, so the line goes straight."));
  }
  if (shape === "curved") {
    kids.push(tip(numField("Curve", ((l.bow ?? 0.18) / BOW) * 100, "%", (v) => edit("Line’s curve", (k) => { delete k.lines.pull; k.lines.bow = Math.round(((hold(v, 0, 100) * BOW) / 100) * 1e5) / 1e5; }), { min: 0, max: 100, step: 5 }),
      "Curve", "How strongly the line curves: 0% is straight. Drag the diamond on the line to change it on the page, across the line to curve it the other way"));
    if (ok && !b.fits) kids.push(h("p", { class: "hint" }, "Curved this much it would run over its label, so it curves less."));
    kids.push(h("div", { class: "button-row" }, tip(button("Curve the other way", () => edit("Curve the other way", (k) => { k.lines.way = -(k.lines.way || k.way || 1); }), "Curve the other way"), "Curve the other way", "Turns the curve over to the other side of the line’s ends")));
  }
  if (["lean", "way", "pull"].some((k) => l[k] !== undefined)) {
    kids.push(h("div", { class: "button-row" }, tip(button("Put the line back", () => edit("Line back in place", (k) => { for (const x of ["lean", "way", "pull"]) delete k.lines[x]; }), "Put the line back"),
      "Put the line back", "An even curve again, to whichever side keeps it off its label")));
  }
  if (!it) return kids;
  const set = (text, fn) => edit(text, (k, now) => fn(partOf(now, "line1")));
  for (const [key, name] of [["arrow_start", isBracket(g) ? "At the bracket" : "At the point"], ["arrow_end", isBracket(g) ? "At its end" : "At the label"]]) {
    const head = it[key];
    kids.push(row(tip(pictureField(name, head?.type || "none", HEADS.map(([value, words]) => ({ value, label: value === "oval" ? "Dot" : words, picture: () => headPicture(it, key, value, head?.w || "med") })),
      (v) => set("Line’s end", (x) => { x[key] = v === "none" ? null : { ...(x[key] || {}), type: v, w: x[key]?.w || "xs", len: x[key]?.len || "xs" }; })), name, "What the line’s end has: an arrowhead, a dot or nothing"),
    tip(pictureField(key === "arrow_start" ? (isBracket(g) ? "Its size" : "Point size") : isBracket(g) ? "End size" : "Label end size", head?.w || "xs", SIZES.map(([value, words]) => ({ value, label: words, picture: () => headPicture(it, key, head?.type || "triangle", value) })),
      (v) => set("Line’s end size", (x) => { if (x[key]) x[key] = { ...x[key], w: v, len: v }; }), { disabled: head ? null : "Choose an end first" }), "Size", "How large the arrowhead or dot is")));
  }
  return kids;
}

// Which sides of an outline are drawn: end "from", the one round what it starts from, or "to", its frame
function sidesField(app, g, end) {
  const o = outlinesOf(g, (id) => store.item(id))[end];
  if (!o) return [];
  const { e, choices, hide } = o, name = (i) => cutName(e, [2 * i + 1, 0, 1]), sides = [0, 1, 2, 3].filter((i) => choices.some((c) => c.cut?.[0] === 2 * i + 1)).sort((i, j) => SIDE_NAMES.indexOf(name(i)) - SIDE_NAMES.indexOf(name(j)));
  const buttons = sides.map((i) => {
    const mine = choices.filter((c) => c.cut?.[0] === 2 * i + 1), on = mine.some((c) => !c.off), some = on && mine.some((c) => c.off);
    const b = button(name(i), () => app.calloutCutSide(end, i, on && !some), name(i));
    b.classList.add("toggle");
    b.setAttribute("aria-pressed", some ? "mixed" : on ? "true" : "false");
    return tip(b, name(i), some ? "Part of this side is left out: click to draw all of it" : on ? "This side is drawn: click to leave it out" : "This side is left out: click to draw it");
  });
  const picking = canvas.cutting?.id === g.id, some = hide.length > 0 || o.open;
  return [h("div", { class: "field callout-sides", role: "group", "aria-label": end === "to" ? "Frame’s sides drawn" : "Mark’s sides drawn" }, h("span", { class: "label" }, "Sides drawn"), h("div", { class: "button-row" }, ...buttons)),
    h("div", { class: "button-row" }, tip(button(picking ? "Done choosing" : "Choose on the page", () => app.calloutCut()), "Choose on the page", "Click any part of the frame, or of the outline round what it starts from, to leave it out or draw it again: a side, a corner, or as far as where a line lands. Round handles at the ends of a part move them. Escape ends it"),
      some ? tip(button("Show all lines", () => app.calloutAllLines(end), "Show all lines"), "Show all lines", "Draws the whole outline again") : null)];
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
    if (pic && to.copy) {
      const wide = calloutState(g, (id) => store.item(id)).end.w || 1;
      kids.push(row(tip(numField("Enlarged", to.frame[2] / wide, "×", (v) => app.calloutWide(wide * v), { min: 0.1, step: 0.5 }), "Enlarged", "How many times as large as on the picture the area is shown"),
        tip(numField("Frame width", to.frame[2], u, (v) => app.calloutWide(v), { min: 0.1 }), "Frame width", "How wide the enlarged copy is. Its height follows the area’s proportions")));
    }
  }
  kids.push(h("div", { class: "button-row" }, tip(button("Frame what’s inside", () => app.calloutTakeIn(), "Frame what’s inside"), "Frame what’s inside",
    "The frame stays where it is, and follows everything that’s in it now")));
  const margin = n ? tip(numField("Margin", to.margin[0], u, (v) => edit("Callout’s margin", (k) => { k.to.margin = [v, v, v, v]; if (k.to.on.length) delete k.to.hand; }),
    { mixed: to.margin.some((v) => Math.abs(v - to.margin[0]) > 0.05) }), "Margin", "How far outside its panels the frame is, on every side") : null, corners = to.shape === "oval" ? null : tip(numField("Corners", to.r || 0, "pt", (v) => edit("Callout’s corners", (k) => { k.to.r = Math.max(v, 0); if (!k.to.on.length) delete k.to.like; }), { min: 0, step: 0.5 }), "Corners", "The radius of the frame’s corners; 0 is square");   // (nothing in it, or an ellipse: they'd do nothing)
  if (margin || corners) kids.push(row(...[margin, corners].filter(Boolean)));
  const like = zoom && !n;
  kids.push(tip(pictureField("Shape", like && to.like ? "like" : to.shape || "box", [...(like ? [["like", "As the area"]] : []), ["box", "Rectangle"], ["oval", "Ellipse"]].map(([value, name]) => ({ value, label: name, picture: () => (value === "like" ? zoomKindPicture(to.shape === "oval" ? "circle" : "rect") : framePicture(value)) })),
    (v) => edit("Callout’s frame", (k) => {
      if (v === "like") { k.to.like = true; return; }
      if (!k.to.on.length) delete k.to.like;
      if (v === "oval") k.to.shape = "oval"; else delete k.to.shape;
    })), "Shape", zoom ? "The frame’s shape: the area’s own, or a rectangle or an ellipse whatever that is" : "A rectangle or an ellipse round the panels"));
  if (!shown) return part("Frame", ...kids);
  kids.push(tip(checkField("Open between the lines", !!to.open, (v) => edit(v ? "Open the frame" : "Close the frame", (k) => { if (v) k.to.open = true; else delete k.to.open; })),
    "Open between the lines", "The side the lines land on is left out between them, so the frame opens into the flare"), ...sidesField(app, g, "to"));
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

// Width, colour, dash, ends, corners and the second line of some of its objects. corners: whether what they draw has any
const against = (color) => (luminance(parseHex(color) || "#000000") > 0.4 ? "#000000" : "#ffffff");
function lineFields(g, its, name, edit, corners = true) {
  const it = its[0], st = it.stroke, ids = new Set(its.map((x) => x.id));
  const each = (label, fn) => edit(label, (k, now) => { const walk = (list) => { for (const x of list) if (x.type === "group") walk(x.items); else if (ids.has(x.id)) fn(x); }; walk(now.items); });
  const out = [row(colorField(`${name} colour`, st.color || "#000000", (v, sw) => each(`${name} colour`, (x) => {
    // (the edge mosaic chose for the old colour is chosen again for the new one; one chosen by hand stays)
    if (x.outline && !x.outline.swatch && parseHex(x.outline.color) === against(x.stroke.color)) x.outline = { ...x.outline, color: against(v) };
    x.stroke = linked({ ...x.stroke, color: v }, sw);
  }), st.swatch),
    tip(numField(`${name} width`, st.width ?? 1, "pt", (v) => each(`${name} width`, (x) => { x.stroke = { ...x.stroke, width: Math.max(v, 0) }; }), { min: 0, step: 0.25 }), `${name} width`, "How thick it is; the Style tab has everything else")),
  tip(pictureField(`${name} dash`, typeof st.dash === "string" ? st.dash : "solid", DASHES.map(([value, words]) => ({ value, label: words, picture: () => dashPicture(st, value) })),
    (v) => each(`${name} dash`, (x) => { x.stroke = { ...x.stroke, dash: v }; })), `${name} dash`, "Solid, dashed or dotted; how far apart the dashes are is in the Style tab"),
  row(tip(pictureField(`${name} ends`, st.cap || "flat", [["round", "Round"], ["flat", "Flat"], ["square", "Square"]].map(([value, words]) => ({ value, label: words, picture: () => capPicture(st, value) })),
    (v) => each(`${name} ends`, (x) => { x.stroke = { ...x.stroke, cap: v }; })), `${name} ends`, "How its ends are, and its dashes’: round, or cut off flat right where they end, or square and a little past that"),
  corners ? tip(pictureField(`${name} corners`, st.join || "round", [["round", "Round"], ["miter", "Sharp"], ["bevel", "Bevelled"]].map(([value, words]) => ({ value, label: words, picture: () => joinPicture(st, value) })),
    (v) => each(`${name} corners`, (x) => { x.stroke = { ...x.stroke, join: v }; })), `${name} corners`, "How it turns at a corner: round, sharp or cut across") : null)];
  out.push(tip(checkField("Double line", !!it.outline, (v) => each(v ? "Double line" : "Single line", (x) => {
    x.outline = v ? { color: against(x.stroke.color), width: 0.75, opacity: 1, ...(x.type === "shape" && x.geom !== "custom" ? { type: "both_filled" } : {}) } : null;
  })), "Double line", "A second colour along both sides of the line, so that it shows on light and dark alike. It starts as black or white, whichever stands out from the line, and changes with the line’s colour until you choose an Edge colour"));
  if (it.outline) {
    out.push(row(colorField("Edge colour", it.outline.color, (v, sw) => each("Edge colour", (x) => { x.outline = linked({ ...x.outline, color: v }, sw); }), it.outline.swatch),
      tip(numField("Edge width", it.outline.width ?? 1, "pt", (v) => each("Edge width", (x) => { x.outline = { ...x.outline, width: Math.max(v, 0.05) }; }), { min: 0.05, step: 0.25 }), "Edge width", "How thick the second colour is, on each side of the line")));
  }
  return out;
}

function lines(app, g, { ok, b, s, t }, edit) {
  const { lines: l } = g.callout, shape = l.shape || "straight", kids = [], its = lineParts(g), shown = l.show !== false;
  kids.push(tip(checkField("Show the lines", shown, (v) => edit(v ? "Show callout’s lines" : "Hide callout’s lines", (k) => { if (v) delete k.lines.show; else k.lines.show = false; })),
    "Show the lines", "Off: only the mark where it starts and the frame are drawn, with nothing joining them but any fill between"));
  if (!shown) return part("Lines", ...kids);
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
function shareField(text, value, set, onCommit, says = "How far along the side, from the line’s own end of it. Grey: where mosaic puts it. Empty the box to go back to that") {
  const field = numField(text, 0, "%", () => {}, { min: 0, max: 100, step: 5, mixed: true }), input = field.querySelector("input");
  input.placeholder = fmt(value, 1);
  if (set) input.value = fmt(value, 1);
  input.addEventListener("change", () => {
    const v = input.value.trim() === "" ? null : parseFloat(input.value);
    if (v === null ? set : Number.isFinite(v)) onCommit(v);
  });
  return tip(field, text, says);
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
    // Its other end: clear, so what's under it shows through more and more, or a colour over it all the way
    const far = start ? gr.stops.reduce((a, b) => (b.pos >= a.pos ? b : a)) : gr.stops.reduce((a, b) => (b.pos < a.pos ? b : a)), solid = (far.opacity ?? 1) > 0.005, at = gr.stops.indexOf(far);
    kids.push(row(tip(selectField("Fades to", solid ? "solid" : "clear", [["clear", "Clear"], ["solid", "A colour"]], (v) => set("Where the fade ends", (f) => {
      const st = f.gradient.stops[at];
      st.opacity = v === "clear" ? 0 : 1;
      if (v === "solid" && dark({ ...st, opacity: 1 }) > dark(darkest(f.gradient)) - 0.02) { st.color = "#ffffff"; delete st.swatch; }
    })), "Fades to", "What the fade ends as: clear, so what’s behind it shows through, or a solid colour such as white, which covers that"),
    solid ? colorField("End colour", far.color, (v, sw) => set("Where the fade ends", (f) => { const st = f.gradient.stops[at]; st.color = v; delete st.swatch; if (sw) st.swatch = sw; }), far.swatch, { prop: "fill" }) : null));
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
