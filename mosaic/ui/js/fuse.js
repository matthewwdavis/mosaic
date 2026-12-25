// Fused outlines (fuse.py): a group with `fuse` on is drawn as one merged outline of its lines,
// arrows and shapes, and its pictures' borders, which stay objects of their own to edit. Switching it
// off gives back their overlapping look. A picture with a border fuses as a shape with no fill of its
// own, its border its line (fuse.as_shape); the picture itself is drawn as it is, and the merged line
// goes over the topmost such picture (the engine's "over" drawing: canvas.showDrawn).
import { itemCorners, lineSamples, pointInPoly, shapeCatalog, tabBase } from "./util.js";

// Whether an object's outline can fuse: a line, a shape that draws something (not a text box, nor an
// area fill, which takes its area from its lines), or a picture with a border. fuse.fusable's twin
export function fusable(it) {
  if (it.hidden) return false;
  if (it.type === "line") return !!it.stroke && it.points?.length >= 2;
  if (it.type === "picture") return !!it.frame && it.border?.width > 0;
  return it.type === "shape" && !it.textbox && it.geom !== "region" && !!it.frame && !!(it.fill || it.stroke);
}
// An object's line as it fuses: a picture's is its border (flat ends and sharp corners unless it says otherwise;
// whether it fades with the picture stays the picture's), anything else's its stroke
export function lineOf(it) {
  if (it?.type !== "picture") return it?.stroke || null;
  if (!(it.border?.width > 0)) return null;
  const { fade, ...line } = it.border;   // eslint-disable-line no-unused-vars
  return { cap: "flat", join: "miter", ...line };
}
// A picture with a border as the shape it fuses as, to show its look (fuse.as_shape)
export const asShape = (it) => (it?.type === "picture" ? { id: it.id, type: "shape", geom: it.mask?.geom || "rect", frame: it.frame, rot: it.rot || 0,
  fill: null, stroke: lineOf(it), ...(it.outline ? { outline: it.outline } : {}) } : it);
// The lines that go round a picture and its title tabs (a frame with tabs' edge part, the picture its base): each has
// the picture's border, and fuses as that would (fuse.picture_edges)
export const pictureEdges = (items) => new Set(items.flatMap((it) => (it.type !== "group" ? []
  : [...(tabBase(it)?.type === "picture" ? it.items.filter((k) => k.part === "edge").map((k) => k.id) : []), ...pictureEdges(it.items)])));
// The topmost picture (or line round one and its tabs) whose border is in a group's fused outline: what's drawn over the
// pictures goes just over it
export function topPicture(g) {
  const edges = pictureEdges(g.items);
  return (fusedIn(g) || []).findLast((it) => it.type === "picture" || edges.has(it.id)) || null;
}
// The lines and shapes among objects that fuse, bottom to top, those in groups among them too (but
// not in clipping masks). fuse.members' twin
export function fuseMembers(items) {
  return items.flatMap((it) => (it.type === "group" ? (it.clip || it.hidden ? [] : fuseMembers(it.items)) : fusable(it) ? [it] : []));
}
// A group's objects, less a clipping mask's shape
const inside = (g) => (g.clip && g.items.length > 1 ? g.items.slice(0, -1) : g.items);
const flat = (items) => items.flatMap((it) => (it.type === "group" ? (it.clip || it.hidden ? [] : flat(it.items)) : [it]));
// Whether a group has the Fuse outlines switch: two or more in it can fuse (a clipping mask has none, nor a frame with
// title tabs: each of those says whether it's joined to the frame)
export const canFuse = (g) => g?.type === "group" && !g.clip && !tabBase(g) && fuseMembers(g.items).length > 1;
// The Fuse outlines switch for the objects selected (`within`: the groups being edited inside,
// outermost first): {on, mixed, groups (the ones it switches), loose (the objects aren't one group
// yet: switching it on groups them), inside (the groups are ones being edited inside), look
// (fuseLook)}, or null where there's nothing to fuse
export function fuseSwitch(sel, within = []) {
  // (a callout's lines and frame are what fuses in it, a group of their own: callout.js)
  if (sel.length === 1 && sel[0].callout) sel = sel[0].items.filter((it) => it.part === "join");
  const parts = fuseMembers(sel), around = within.find(fusedIn);
  if (around) return parts.length ? { on: true, groups: [around], loose: false, inside: true, look: fuseLook(fusedIn(around), around) } : null;
  if (sel.length === 1) return canFuse(sel[0]) ? { on: !!sel[0].fuse, groups: sel, loose: false, look: fuseLook(parts, sel[0]) } : null;
  if (parts.length < 2) return null;
  const fused = sel.filter((it) => canFuse(it) && it.fuse), on = fused.length === sel.length;
  return { on, mixed: !on && fused.length > 0, groups: fused, loose: true, look: fuseLook(parts) };
}
// The lines and shapes a group draws as one now, or null
export function fusedIn(g) {
  if (g?.type !== "group" || !g.fuse) return null;
  const parts = fuseMembers(inside(g));
  return parts.length > 1 ? parts : null;
}
// The fused group whose merged outline an object is drawn in, among `items` (the outermost); null for none
export function fusedAround(items, id) {
  for (const g of items) {
    if (g.type !== "group" || g.hidden) continue;
    if (fusedIn(g)?.some((x) => x.id === id)) return g;
    const inner = g.clip ? null : fusedAround(g.items, id);
    if (inner) return inner;
  }
  return null;
}

// Whose look the merged outline has: {edge (the object whose line goes round it), fill (the one whose
// fill is in it, null for none), open (shapes with no fill stay open in it), solid (no shape has a
// fill, so its lines join the shapes' line as lines, in its colour)}. The top shape's that has each; the
// top line's, or outlined line's, where they're all lines; or those of the objects the group (`g`)
// names (fusePicks). fuse.look_from's twin
export const filled = (it) => !!it.fill && (it.fill.opacity ?? 1) > 0;
export const isLine = (it) => it.type === "line" || (!filled(it) && !!it.stroke && (it.geom === "custom"
  ? !(it.path?.subpaths || []).some((sp) => sp.stroke !== false && sp.cmds.some((c) => c[0] === "Z")) : !shapeCatalog.shapes[it.geom]?.closed));
const outlined = (it) => !!it.outline && (it.outline.width ?? 1) > 0;
// (a shape with nothing to see, a clear fill and no line, has no part in it)
const shows = (it) => isLine(it) || filled(it) || (!!lineOf(it) && (lineOf(it).opacity ?? 1) > 0) || outlined(it);
// What an object can give the merged outline: a line to go round it (its own, or an outline), a fill
export const givesLine = (it) => shows(it) && (!!lineOf(it) || outlined(it));
export const givesFill = (it) => filled(it) && !isLine(it);
// (a shape with no fill stays open in it; a picture is no empty shape, though it gives no fill)
const empty = (it) => !filled(it) && it.type !== "picture";
// The objects a group names to give the line and the fill (fuse_line, fuse_fill: ids), null for one
// that isn't in it any more or has none to give: the choice goes back to Automatic
export function fusePicks(g, parts) {
  const at = (id, gives) => (id && parts.find((it) => it.id === id && gives(it))) || null;
  return { line: at(g?.fuse_line, givesLine), fill: at(g?.fuse_fill, givesFill) };
}
export function fuseLook(parts, g = null) {
  const now = autoLook(parts), { line, fill } = fusePicks(g, parts);
  if (!line && !fill) return now;
  const shapes = parts.filter((it) => !isLine(it) && shows(it)), in_ = fill || now.fill;
  return { edge: line || now.edge, fill: in_, open: !!in_ && shapes.some(empty), solid: !in_ && parts.some(isLine) };
}
function autoLook(parts) {
  const shapes = parts.filter((it) => !isLine(it) && shows(it)), line = parts.findLast((it) => isLine(it) && outlined(it));
  if (!shapes.length) return { edge: line || parts.findLast(isLine) || parts.at(-1), fill: null, open: false, solid: false };
  const fill = shapes.findLast(filled) || null;
  return { edge: shapes.findLast((it) => lineOf(it) || outlined(it)) || line || null, fill, open: !!fill && shapes.some(empty),
    solid: !fill && parts.some(isLine) };
}

// Area fills beside what fuses: they keep their own fill, inside the merged outline (fuse.area_fills'
// twin). With only lines there's nothing to open into them, so they're drawn as they are
export function fusedAreas(g, parts = fusedIn(g)) {
  if (!parts || parts.every(isLine)) return [];
  const ids = new Set(parts.map((p) => p.id));
  return flat(inside(g)).filter((it) => it.geom === "region" && !it.hidden && filled(it) && (it.region?.items || []).some((id) => ids.has(id)));
}
// The area fills that go with objects being fused, of the same group or page (`items`): with a fill,
// and every line round them among those (`find`: an object by id). They go into the group with them, to
// stay under their lines; a fill takes no line away (a line beside it is left out on purpose: fuse_hide)
export function areasWith(items, sel, find) {
  const parts = fuseMembers(sel), ids = new Set(parts.map((p) => p.id));
  if (parts.every(isLine)) return [];
  return items.filter((it) => {
    if (it.geom !== "region" || it.hidden || it.locked || !filled(it) || sel.includes(it)) return false;
    const lines = (it.region?.items || []).map(find).filter((x) => x?.type === "line");
    return lines.length > 0 && lines.every((x) => ids.has(x.id));
  });
}

// Where the group goes among `items` when objects in it (`ids`) are fused: {at: how many of the others
// go under it}. Brought to the front, as grouping does, a box framing panels would hide them with its
// fill; at the back, what lies over the lines could hide those. So it's where the least is hidden, as
// near the front as that leaves it. `within(it, p)`: whether a point is in a shape's or area fill's area
export function fusePlace(items, ids, within) {
  const last = items.findLastIndex((it) => ids.has(it.id)), at = (it) => items.indexOf(it);
  const mine = items.filter((it) => ids.has(it.id)), others = items.filter((it) => !ids.has(it.id));
  const first = at(mine[0]), below = others.filter((it) => at(it) < first).length;
  const between = others.filter((it) => at(it) > first && at(it) < last);
  const part = (points, covered) => (points.length ? points.filter(covered).length / points.length : 0);
  const fills = mine.map((it) => fuseMembers([it]).filter((x) => x.type === "shape" && filled(x)));
  const seen = mine.map((it) => fuseMembers([it]).map(spread));
  // What of an object the group would hide, over it, and what of the group's own it would hide
  const cost = between.map((it) => {
    if (it.hidden) return [0, 0];
    const parts = flat([it]), behind = mine.filter((m) => at(m) < at(it)).flatMap((m) => fills[mine.indexOf(m)]);
    const over = parts.filter((x) => x.type === "picture" || (x.type === "shape" && filled(x)));
    const inFront = mine.filter((m) => at(m) > at(it)).flatMap((m) => seen[mine.indexOf(m)]);
    return [part(parts.flatMap(spread), (p) => behind.some((f) => within(f, p))),
      inFront.reduce((sum, points) => sum + part(points, (p) => over.some((x) => (x.type === "picture" ? pointInPoly(p, itemCorners(x)) : within(x, p)))), 0)
        * (over.every((x) => x.type === "picture") ? 0.5 : 1)];   // (a picture is mostly see-through or paper)
  });
  let best = between.length, least = Infinity;
  for (let k = between.length; k >= 0; k--) {
    const sum = cost.reduce((s, [over, under], j) => s + (j < k ? over : under), 0);
    if (sum < least - 0.005) [best, least] = [k, sum];
  }
  return below + best;
}
// Points spread over an object: along a line, or across a frame
function spread(it) {
  if (it.type === "line") {
    const pts = lineSamples(it), out = [];
    pts.slice(1).forEach((b, i) => { for (let k = 0; k < 20; k++) out.push([0, 1].map((n) => pts[i][n] + ((b[n] - pts[i][n]) * (k + 0.5)) / 20)); });
    return out;
  }
  const [a, b, c, d] = itemCorners(it), out = [];
  for (let i = 0.5; i < 12; i++) for (let j = 0.5; j < 12; j++) {
    const [u, v] = [i / 12, j / 12];
    out.push([0, 1].map((n) => (a[n] * (1 - u) + b[n] * u) * (1 - v) + (d[n] * (1 - u) + c[n] * u) * v));
  }
  return out;
}

export const FUSE_TIP = "Draws lines, arrows, shapes and pictures' borders as one, with a single outline round them all, in the fill and line "
  + "of the top shape. They stay separate objects; switched off, they overlap again. Objects not in a group yet are grouped";

// The corners where fused objects meet, rounded: the group's fuse_round, a radius in points (absent:
// sharp, as they start). Ticked first, it's ROUND_START; after that the last radius used
export const ROUND_START = 2, ROUND_MAX = 72;
export const roundOf = (g) => (g.fuse_round > 0 ? g.fuse_round : 0);
export const ROUND_TIP = "Rounds the inward corners where the fused objects meet, by the radius beside it. Off, they're sharp. "
  + "The objects' own corners, arrowheads included, stay as they are";
export const ROUND_SHAPE_TIP = "Rounds the shape's corners that turn inwards, by the radius beside it, as Fuse outlines rounds where objects meet. "
  + "Corners that point outwards stay sharp, and its points stay where they are to edit";

export const LINE_TIP = "The object whose line, its outline included, goes round them all. Automatic: the top shape with a line, "
  + "or the top line where they're all lines. If the one chosen leaves the group, it's Automatic again";
export const FILL_TIP = "The object whose fill is inside the outline. Automatic: the top shape with a fill. If the one chosen leaves the "
  + "group, it's Automatic again";
export const COLOURS_TIP = "Lines and arrows keep their own colours, meeting the shapes at the shapes' edges. The outline stays the same. "
  + "Off, they take the colour of what they join";
export const DASHES_TIP = "Each shape and picture border keeps its own dashes along its part of the outline, and lines that meet it start at its "
  + "edge. Lines keep their own dashes either way. It comes on by itself when they're dashed differently, fused so or changed after, "
  + "unless you've switched it off";
export const LINES_TIP = "Each shape and picture border keeps its own line colour, transparency and width along its part of the outline; "
  + "lines and arrows join it as before, and where two parts meet the one on top goes over. It comes on by itself when you change one "
  + "shape's line once they're fused, unless you've switched it off. Off, the outline has one object's line all round";
export const FILLS_TIP = "Each shape keeps its own fill inside the outline; where shapes overlap, the one on top shows, as it does unfused. "
  + "It comes on by itself when you change one shape's fill once they're fused, unless you've switched it off. Off, one object's fill "
  + "fills it all";
// How the dashes kept go (the group's fuse_dashes: true or "joins", fuselines.py)
export const DASH_LAYOUTS = [["true", "As they were"], ["joins", "Spaced to the joins"]];
export const LAYOUT_TIP = "As they were: each dashed shape's dashes just where they are when it's on its own. Spaced to the joins: laid out "
  + "again with a dash centred where each line leaves it, evenly between";
// What an object's line is dashed as (fuse._dash_of): its dashes, their spacing and whether they're laid out evenly
const dashOf = (it) => {
  const l = lineOf(it), d = l?.dash || "solid";
  return d === "solid" ? "solid" : `${d} ${l.dash_spacing ?? 1} ${l.even_dashes !== false}`;
};
// Whether the objects' lines are dashed differently: then Keep each line's dashes is offered, and on for a new fuse
export const dashesDiffer = (parts) => new Set(parts.filter((it) => lineOf(it)).map(dashOf)).size > 1;
// A shape's (or picture's border's) line as Keep each shape's line tells them apart: its colour, how see-through, its width
// ("" for a line or arrow, or one with no line: fuselines._look_key)
const lookOf = (it) => {
  const l = !isLine(it) && lineOf(it);
  return l ? `${String(l.color || "#000000").toLowerCase()} ${l.opacity ?? 1} ${l.width ?? 1}` : "";
};
// A shape's fill as Keep each shape's fill tells them apart ("" for none: fuse._fill_key)
const fillOf = (it) => (givesFill(it) ? JSON.stringify([String(it.fill.color || "").toLowerCase(), it.fill.opacity ?? 1, it.fill.gradient ?? null]) : "");
// Whether the shapes' lines, or their fills, differ: then Keep each shape's line, or fill, is offered
export const linesDiffer = (parts) => new Set(parts.map(lookOf).filter(Boolean)).size > 1;
export const fillsDiffer = (parts) => new Set(parts.map(fillOf).filter(Boolean)).size > 1;
// Each group drawn as one merged outline in a document, with what's in it (fusedIn), on every page: as the canvas
// draws them, a fused group inside another being part of that one's outline (but not inside a clipping mask)
function eachFused(doc, fn) {
  const visit = (items, within) => {
    for (const it of items) {
      if (it.type !== "group") continue;
      const parts = within && !it.clip ? null : fusedIn(it);
      if (parts) fn(it, parts);
      visit(it.items, parts ? true : it.clip ? false : within);
    }
  };
  for (const page of doc?.pages || []) visit(page.items || [], false);
}
// What of each object's look a group can keep as its own (Keep each line's dashes, each shape's line, each shape's fill):
// [the group's key, what the object has of it, or "" for nothing to keep]
const OWN = [["fuse_dashes", (it) => (lineOf(it) ? dashOf(it) : "")], ["fuse_lines", (it) => lookOf(it)], ["fuse_fills", (it) => fillOf(it)]];
// Before a change (store.update): each fused group's objects' looks, by id, for keepOwn to compare with
export function fusedLooks(doc) {
  const out = new Map();
  eachFused(doc, (g, parts) => out.set(g.id, new Map(parts.map((p) => [p.id, OWN.map(([, of]) => of(p))]))));
  return out;
}
// After it: where an object's dashes, a shape's line colour or width, or its fill were changed (from any panel, a pasted
// style, an object style…) and the group's objects differ in that now, the group keeps each one's own: the tick for it
// goes on, as Keep each line's dashes does for a new fuse, in the same undo step. Not where it was unticked (false), and
// never off again on its own (with them all alike it changes nothing)
export function keepOwn(was, doc) {
  eachFused(doc, (g, parts) => {
    const before = was.get(g.id);
    if (!before) return;
    OWN.forEach(([key, of], k) => {
      if (g[key] != null || !parts.some((p) => before.has(p.id) && before.get(p.id)[k] !== of(p))) return;
      if (new Set(parts.map(of).filter(Boolean)).size > 1) g[key] = true;
    });
  });
}
export const PERMANENT_TIP = "Replaces the group with ordinary objects that look just the same: one freeform shape, or a few in a group "
  + "when it needs more. Undo brings the live group back";

export const fusedId = (g) => `fused-${g.id}`;
// What each key of an object changes in the merged outline (fuse._LOOK): its name, text and links don't
const LOOK = ["type", "geom", "adj", "rounding", "round_joins", "path", "frame", "rot", "flip_h", "flip_v", "points", "curve", "stroke", "fill",
  "fill_reach", "outline", "arrow_start", "arrow_end", "border", "mask"];
// The merged outline as an object for the engine to draw (canvas.syncChildren): the group with only
// what fuses in it, without text, and the area fills beside them. `fused` marks it as a drawing, not
// an object of the page; `around`: the lines and shapes round those area fills outside the group
// (`find`: an object by id), for the engine to find their areas
export function fusedDrawing(g, find, parts = fusedIn(g)) {
  if (!parts) return null;
  const areas = fusedAreas(g, parts), ids = new Set(parts.map((p) => p.id));
  const around = [...new Set(areas.flatMap((a) => a.region.items))].filter((id) => !ids.has(id)).map(find).filter(Boolean);
  const { line, fill } = fusePicks(g, parts), edges = pictureEdges(g.items);
  return { id: fusedId(g), type: "group", fuse: true, ...(roundOf(g) ? { fuse_round: g.fuse_round } : {}),
    ...(line ? { fuse_line: line.id } : {}), ...(fill ? { fuse_fill: fill.id } : {}), ...(g.fuse_colors ? { fuse_colors: true } : {}),
    ...(g.fuse_dashes ? { fuse_dashes: g.fuse_dashes === "joins" ? "joins" : true } : {}), ...(g.fuse_hide?.length ? { fuse_hide: g.fuse_hide } : {}),
    ...(g.fuse_lines ? { fuse_lines: true } : {}), ...(g.fuse_fills ? { fuse_fills: true } : {}),
    fused: true, group: g.id,
    items: [...areas, ...parts.map((p) => ({ id: p.id, ...Object.fromEntries(LOOK.filter((k) => p[k] != null).map((k) => [k, p[k]])),
      ...(edges.has(p.id) ? { picture_edge: true } : {}) }))],
    ...(around.length ? { around } : {}) };
}
// A drawing as it is relative to its first line or shape, so moved as a whole it isn't drawn again:
// [its objects, where the first one is] (canvas.geomKey)
export function fusedKey(drawing) {
  const first = drawing.items.find((p) => p.geom !== "region"), [ox, oy] = first.frame || first.points[0];
  const r = (v) => Math.round(v * 1e6) / 1e6;
  const moved = (p) => ({ ...p,
    ...(p.frame ? { frame: [r(p.frame[0] - ox), r(p.frame[1] - oy), r(p.frame[2]), r(p.frame[3])] } : {}),
    ...(p.points ? { points: p.points.map(([x, y]) => [r(x - ox), r(y - oy)]) } : {}),
    ...(p.items ? { items: p.items.map(moved) } : {}) });
  // (an area fill's frame and seed follow from its lines, so they don't count)
  const items = drawing.items.map((p) => (p.geom === "region" ? { ...p, frame: undefined, name: undefined, region: { items: p.region.items } } : moved(p)));
  const how = [drawing.fuse_round, drawing.fuse_line, drawing.fuse_fill, drawing.fuse_colors, drawing.fuse_dashes, drawing.fuse_hide && JSON.stringify(drawing.fuse_hide),
    drawing.fuse_lines && "lines", drawing.fuse_fills && "fills"]
    .map((v) => v || "").join(" ");
  return [how + JSON.stringify([items, (drawing.around || []).map(moved)]), [ox, oy]];
}
