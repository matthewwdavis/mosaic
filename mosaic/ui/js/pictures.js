// Small pictures of the Style tab's choices, for its picture menus (inspector.pictureField): a
// dash, a line's end or corner, an arrowhead, an outline's sides and gaps, a fill, a shape, in the
// object's own colours (grey where one is too faint to see against the menu). Dashes, arrowheads and
// outlines are drawn by the engine, exactly as on the page; ends, corners, fills and routes are
// simple drawings of the same thing.

import { rpc } from "./api.js";
import { luminance, parseHex, pathIcon, s, shapeCatalog } from "./util.js";
import { lookWith } from "./objectstyles.js";

const LINE_BOX = [44, 14];       // a line's picture, points (shown at 1 px a point)
const SHAPE_BOX = [44, 18];
const HEAD_BOX = [44, 18];       // an arrowhead's picture: room for an extra large head (16 pt across)
const FAINT = 2;                 // contrast with the menu below which a colour is too faint to see (white on white 1, black on white 21)
const FAINT_INK = "#fe01fd";     // stands in for currentColor in what the engine draws
const cache = new Map();         // what an engine picture draws (its item as JSON) -> its SVG
let queue = null, made = 0;

// The colour to draw something of the object's in: its own, or the menu's grey where that's too
// faint to see against the menu (black in a dark theme, white or pale yellow in a light one). The
// grey is currentColor, from .pic-ink in app.css, so a highlighted menu row's text colour takes over
function ink(color, faint = "currentColor") {
  const c = parseHex(color), bg = parseHex(getComputedStyle(document.documentElement).getPropertyValue("--panel"));
  if (!c || !bg) return color;
  const [a, b] = [luminance(c), luminance(bg)];
  return (Math.max(a, b) + 0.05) / (Math.min(a, b) + 0.05) < FAINT ? faint : color;
}

// The engine draws a dot as a stroke 0.001 pt long, made round by its caps (dashes.DOT). On a 1x
// screen the Mac app's on-screen drawing leaves out some or all of a picture's dots (offscreen
// snapshots draw them all), so the pictures draw each dot as a filled circle as wide as the line
// instead. Only the pictures: the page and exports keep the engine's dots
const NUM = String.raw`-?(?:\d+\.?\d*|\.\d+)(?:e[-+]?\d+)?`;
const STUB = new RegExp(String.raw`^M(${NUM})[ ,](${NUM})L(${NUM})[ ,](${NUM})$`, "i");
function filledDots(markup) {
  if (!markup.includes("stroke-linecap:round")) return markup;
  const g = s("g");
  g.innerHTML = markup;
  for (const path of g.querySelectorAll("path")) {
    const style = path.getAttribute("style") || "";
    const prop = (k) => style.match(new RegExp(`(?:^|;)${k}:([^;]+)`))?.[1];
    const colour = prop("stroke");
    if (prop("stroke-linecap") !== "round" || !colour || colour === "none" || colour.startsWith("url(")) continue;
    const dots = [], rest = [];
    for (const sub of (path.getAttribute("d") || "").match(/M[^M]*/g) || []) {
      const [x1, y1, x2, y2] = sub.trim().match(STUB)?.slice(1).map(Number) || [];
      if (x1 !== undefined && Math.hypot(x2 - x1, y2 - y1) < 0.01) dots.push([(x1 + x2) / 2, (y1 + y2) / 2]);
      else rest.push(sub);
    }
    if (!dots.length) continue;
    const r = +(prop("stroke-width") || 1) / 2, opacity = prop("stroke-opacity");
    path.after(...dots.map(([cx, cy]) => s("circle", { cx, cy, r,
      style: `fill:${colour};stroke:none${opacity ? `;fill-opacity:${opacity}` : ""}` })));
    if (rest.length) path.setAttribute("d", rest.join(""));
    else path.remove();
  }
  return g.innerHTML;
}

// An item drawn by the engine in a box of points, filled in when the drawing arrives. Pictures
// asked for together go in one request, and each drawing is kept for next time (dots filled in)
function enginePicture(item, [w, ht]) {
  const svg = s("svg", { viewBox: `0 0 ${w} ${ht}`, width: w, height: ht, class: "pic-svg pic-ink", "aria-hidden": "true" });
  const g = s("g");
  svg.append(g);
  const key = JSON.stringify(item);
  if (cache.has(key)) {
    g.innerHTML = cache.get(key);
    return svg;
  }
  if (!queue) {
    queue = new Map();
    queueMicrotask(async () => {
      const asked = [...queue.entries()];
      queue = null;
      let drawn = [];
      try { drawn = await rpc("resolve", {}, asked.map(([, a]) => ({ ...a.item, id: `pic${++made}` })), [], []); } catch { return; }
      asked.forEach(([k, a], i) => {
        const got = filledDots((drawn[i]?.svg || "").replaceAll(FAINT_INK, "currentColor"));
        cache.set(k, got);
        for (const el of a.els) el.innerHTML = got;
      });
    });
  }
  const pending = queue.get(key) || { item, els: [] };
  pending.els.push(g);
  queue.set(key, pending);
  return svg;
}
function drawing([w, ht], ...parts) {
  const svg = s("svg", { viewBox: `0 0 ${w} ${ht}`, width: w, height: ht, class: "pic-svg", "aria-hidden": "true" });
  svg.append(...parts);
  return svg;
}
// A drawing in the object's colours, grey where they're too faint (ink)
function inkDrawing(box, ...parts) {
  const svg = drawing(box, ...parts);
  svg.classList.add("pic-ink");
  return svg;
}
// The object's line for a picture: its colour and dash, thick enough to see, thin enough to fit
const pictureStroke = (st, extra = {}) => ({ cap: "round", join: "round", ...(st || {}), opacity: 1,
  width: Math.min(Math.max(st?.width ?? 1, 0.75), 2.5), ...extra, color: ink(st?.color || "#000000", FAINT_INK) });
const colourOf = (st) => ink(st?.color || "#000000");
const across = (box = LINE_BOX) => ({ type: "line", points: [[4, box[1] / 2], [box[0] - 4, box[1] / 2]] });

// Each dash style at 2 pt, whatever the line's width, so dots show (at 1 pt they all but vanish)
// and the styles are easy to tell apart; at the style's own spacing, evenly (so its dots are
// drawn one by one and come out as circles, filledDots)
export function dashPicture(st, dash) {
  return enginePicture({ ...across(), stroke: pictureStroke(st, { dash, width: 2, dash_spacing: 1, even_dashes: true }) }, LINE_BOX);
}
// A thick stub ending at a hairline, so a round or square end shows how far past it it reaches
export function capPicture(st, cap) {
  return inkDrawing([40, 14], s("line", { x1: 8, y1: 7, x2: 28, y2: 7, stroke: colourOf(st), "stroke-width": 6,
    "stroke-linecap": cap === "flat" ? "butt" : cap }), s("line", { x1: 28, y1: 1, x2: 28, y2: 13, class: "pic-guide" }));
}
// A right-angled corner of a thick line, drawn as its outline with the inside lightly shaded, so a
// sharp corner is square, a round one rounded and a bevelled one cut across. (A solid line thin
// enough to look light can't show them apart: they differ only at the outer edge of a thick line.)
export function joinPicture(st, join) {
  const [x, y, half, bottom] = [14.25, 7.75, 5.5, 20];   // the corner, half the line's width, the picture's bottom
  const top = `M0 ${y - half}H${join === "miter" ? x + half : x}`
    + (join === "round" ? `A${half} ${half} 0 0 1 ${x + half} ${y}` : join === "bevel" ? `L${x + half} ${y}` : "");
  const colour = colourOf(st);
  return inkDrawing([22, 20], s("path", { d: `${top}V${bottom}H${x - half}V${y + half}H0Z`, fill: colour, "fill-opacity": 0.25 }),
    s("path", { d: `${top}V${bottom}M0 ${y + half}H${x - half}V${bottom}`, fill: "none", stroke: colour, "stroke-width": 1.5 }));
}
// A line with an arrowhead at the end the list is for, of the kind and size given
export function headPicture(it, end, type, size) {
  const head = type && type !== "none" ? { type, w: size, len: size, ...(it[end]?.rounding ? { rounding: it[end].rounding } : {}) } : null;
  return enginePicture({ ...across(HEAD_BOX), stroke: pictureStroke(it.stroke, { dash: "solid", width: 1.25 }),
    [end]: head, [end === "arrow_end" ? "arrow_start" : "arrow_end"]: null }, HEAD_BOX);
}
// A small copy of the object wearing a look ({stroke, fill, outline, arrow_start, arrow_end}): a
// line across for something with no inside, else its own shape (a rounded box for a freeform)
function miniature(it, look, hasInside) {
  const stroke = look.stroke ? pictureStroke(look.stroke, { width: 1.5 }) : null;
  const outline = look.outline ? { ...look.outline, opacity: 1, width: Math.min(Math.max(look.outline.width ?? 1, 1.5), 2.5),
    color: ink(look.outline.color || "#ffffff", FAINT_INK) } : null;
  if (!hasInside) {
    return enginePicture({ ...across(), stroke, outline, arrow_start: look.arrow_start || null, arrow_end: look.arrow_end || null }, LINE_BOX);
  }
  const info = shapeCatalog.shapes[it.geom];
  const geom = it.geom !== "custom" && info?.closed ? it.geom : "roundRect";
  return enginePicture({ type: "shape", geom, adj: geom === it.geom ? it.adj : undefined, rounding: it.rounding, frame: [9, 4, 26, 10],
    rot: 0, fill: look.fill ? { ...look.fill, color: ink(look.fill.color, FAINT_INK) } : null, stroke, outline }, SHAPE_BOX);
}
// The object with its outline's sides and gaps as given, in its own dash, so gaps show
export function outlinePicture(it, type, hasInside) {
  return miniature(it, { stroke: it.stroke, fill: it.fill, outline: { ...it.outline, type } }, hasInside);
}
// The object with an object style's look (objectstyles.js), in what the style sets, or its own with none
export function stylePicture(it, style) {
  const look = lookWith(it, style);
  const inside = it.type === "shape" && (!!look.fill || it.geom === "custom" || !!shapeCatalog.shapes[it.geom]?.closed);
  return miniature(it, look, inside);
}
let gradients = 0;
// A square: no fill (crossed out), a colour, or a gradient across or out from a point
export function fillPicture(it, mode, center = null) {
  const g = it.fill?.gradient, stops = g?.stops || [{ pos: 0, color: it.fill?.color || "#4a90d9" }, { pos: 1, color: "#ffffff" }];
  const box = s("rect", { x: 1, y: 1, width: 14, height: 14, rx: 1.5, class: "pic-box" });
  if (mode === "none") {
    box.setAttribute("fill", "#ffffff");
    return drawing([16, 16], box, s("line", { x1: 3, y1: 13, x2: 13, y2: 3, class: "pic-none" }));
  }
  if (mode === "solid") box.setAttribute("fill", it.fill?.color || stops[0].color);
  else {
    const id = `pic-grad-${++gradients}`;
    const grad = mode === "radial"
      ? s("radialGradient", { id, cx: (center || g?.center || [0.5, 0.5])[0], cy: (center || g?.center || [0.5, 0.5])[1], r: 0.9 })
      : s("linearGradient", { id, x1: 0, y1: 0, x2: 0, y2: 1 });
    for (const st of stops) grad.append(s("stop", { offset: st.pos, "stop-color": st.color, "stop-opacity": st.opacity ?? 1 }));
    const defs = s("defs");
    defs.append(grad);
    box.setAttribute("fill", `url(#${id})`);
    return drawing([16, 16], defs, box);
  }
  return drawing([16, 16], box);
}
// A fill below a thick dashed line, reaching the line's middle, inner edge or outer edge (in its
// gaps the difference shows)
export function reachPicture(it, where) {
  const fillColour = it.fill?.gradient?.stops?.[0]?.color || it.fill?.color || "#56b4e9", top = { inner: 10, outer: 4 }[where] || 7;
  return inkDrawing([24, 18], s("rect", { x: 0, y: top, width: 24, height: 18 - top, fill: fillColour }),
    s("line", { x1: 0, y1: 7, x2: 24, y2: 7, stroke: colourOf(it.stroke || {}), "stroke-width": 6, "stroke-dasharray": "5 4",
      "stroke-dashoffset": -1 }));
}
// A shape's line or none
export function linePicture(st, on) {
  return inkDrawing([16, 16], s("rect", { x: 2, y: 2, width: 12, height: 12, rx: 1.5, fill: "none",
    ...(on ? { stroke: colourOf(st || {}), "stroke-width": 2 } : { class: "pic-none-box" }) }));
}
export function routePicture(route) {
  return drawing([40, 14], route === "elbow"
    ? s("polyline", { points: "6,12 20,12 20,2 34,2", class: "pic-line" })
    : s("line", { x1: 6, y1: 12, x2: 34, y2: 2, class: "pic-line" }));
}
export function pathPicture(curve) {
  return drawing([40, 14], curve === "smooth"
    ? s("path", { d: "M5 11 C10 2 15 2 20 7 S30 12 35 3", class: "pic-line" })
    : s("polyline", { points: "5,11 15,3 25,11 35,3", class: "pic-line" }));
}
// A zoom inset's shape: a rectangle, a rounded rectangle, an ellipse or a circle
export function zoomShapePicture(shape) {
  const el = shape === "ellipse" ? s("ellipse", { cx: 10, cy: 9, rx: 8, ry: 5.5 }) : shape === "circle" ? s("circle", { cx: 10, cy: 9, r: 6.5 })
    : s("rect", { x: 2.5, y: 3.5, width: 15, height: 11, rx: shape === "round" ? 3.5 : 0 });
  el.setAttribute("class", "pic-line");
  return drawing([20, 18], el);
}
// A callout's lines: from a point out to a frame, straight, bent or curved; and its frame's shape
export function flarePicture(shape = "straight") {
  const up = { straight: "L22 2.5", bent: "L11 4.5L22 2.5", curved: "C12 9 13 2.5 22 2.5" }[shape] || "L22 2.5", down = { straight: "L22 15.5", bent: "L11 13.5L22 15.5", curved: "C12 9 13 15.5 22 15.5" }[shape] || "L22 15.5";
  return drawing([38, 18], s("rect", { x: 22, y: 2.5, width: 13, height: 13, rx: 1.5, class: "pic-line" }), s("path", { d: `M3 9${up}M3 9${down}`, class: "pic-line" }));
}
// A leader: a line with an arrowhead from a point to words
export function leaderPicture(shape = "curved") {
  const way = { straight: "L23 6", bent: "L15 6H23", curved: "C6 8 14 4 23 6" }[shape] || "L23 6", back = { straight: [0.86, -0.51], bent: [0.71, -0.71], curved: [0.3, -0.95] }[shape] || [0.86, -0.51];
  const [x, y] = [4, 15], barb = [2.5, -2.5].map((k) => `M${x} ${y}l${(back[0] * 4.5 - back[1] * k).toFixed(2)} ${(back[1] * 4.5 + back[0] * k).toFixed(2)}`).join("");
  return drawing([38, 18], s("path", { d: `M${x} ${y}${way}${barb}M26 4H36M26 8H33`, class: "pic-line" }));
}
// A bracket or brace beside three lines, by its shape; and what goes on from its tip
export function bracePicture(shape = "square", go = "none") {
  const way = { square: "M14 3H18V15H14", round: "M14 3C20 5.5 20 12.5 14 15", brace: "M13 2.5C18.5 2.5 13.5 9 18.5 9C13.5 9 18.5 15.5 13 15.5" }[shape];
  const on = { line: "M18.5 9H34", flare: "M18.5 9L27 3.5H35.5V14.5H27Z" }[go] || "";
  return drawing([38, 18], s("path", { d: `M3 4H10M3 9H10M3 14H10${way}${on}`, class: "pic-line" }));
}
// A zoom callout: a small mark, its lines along the outside, and a larger frame of the same shape; copy: with a
// piece of a curve in both, larger in the frame
export function zoomKindPicture(shape = "rect", copy = false) {
  const oval = shape === "circle" || shape === "ellipse", flat = shape === "ellipse" ? 0.75 : 1;
  const one = (cx, r) => (oval ? s("ellipse", { cx, cy: 9, rx: r, ry: r * flat, class: "pic-line" }) : s("rect", { x: cx - r, y: 9 - r, width: 2 * r, height: 2 * r, rx: shape === "round" ? r * 0.45 : 0, class: "pic-line" }));
  const [a, b] = oval ? [2.9 * flat, 6.8 * flat] : [3, 7], x = oval ? [4.4, 26.6] : [shape === "round" ? 5.6 : 8, shape === "round" ? 23.5 : 20];
  return drawing([38, 18], one(5, 3), one(28, 7), s("path", { d: `M${x[0]} ${9 - a}L${x[1]} ${9 - b}M${x[0]} ${9 + a}L${x[1]} ${9 + b}`, class: "pic-line" }),
    ...(copy ? [s("path", { d: "M3.8 10.2Q5 10 6.2 7.8M24.4 12.2Q28 11.4 31.6 5.6", class: "pic-line" })] : []));
}
export function framePicture(shape) {
  return drawing([20, 18], shape === "oval" ? s("ellipse", { cx: 10, cy: 9, rx: 8, ry: 5.5, class: "pic-line" }) : s("rect", { x: 2.5, y: 3.5, width: 15, height: 11, rx: 1.5, class: "pic-line" }));
}
// A title tab on one side of a frame (0 the top, 1 the right, 2 the bottom, 3 the left), outside it, across its edge or in it
export function tabPicture(side, sit = "out") {
  const [x, y, w, h] = side % 2 ? [6.5, 2.5, 15, 13] : [3.5, 4, 21, 10.5], tall = 4.5, off = { out: 0, across: tall / 2, in: tall }[sit], wide = side % 2 ? 7 : 9;
  const at = [[x + (w - wide) / 2, y - tall + off, wide, tall], [x + w - off, y + (h - wide) / 2, tall, wide], [x + (w - wide) / 2, y + h - off, wide, tall], [x - tall + off, y + (h - wide) / 2, tall, wide]][side];
  return drawing([28, 18], s("rect", { x, y, width: w, height: h, rx: 1.5, class: "pic-line" }), s("rect", { x: at[0], y: at[1], width: at[2], height: at[3], rx: 0.8, class: "pic-line pic-tab" }));
}
// A shape's icon, as in the Shapes menu
export function shapePicture(geom) {
  return geom ? pathIcon(shapeCatalog.shapes[geom]?.icon || "M4 6h16v12H4z") : drawing([16, 16], s("rect", { x: 2, y: 2,
    width: 12, height: 12, class: "pic-none-box" }));
}
