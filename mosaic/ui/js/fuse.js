// Fused outlines (fuse.py): a group with `fuse` on is drawn as one merged outline of its lines,
// arrows and shapes, which stay objects of their own to edit. Switching it off gives back their
// overlapping look.
import { shapeCatalog } from "./util.js";

// Whether an object's outline can fuse: a line, or a shape that draws something (not a text box,
// nor an area fill, which takes its area from its lines). fuse.fusable's twin
export function fusable(it) {
  if (it.hidden) return false;
  if (it.type === "line") return !!it.stroke && it.points?.length >= 2;
  return it.type === "shape" && !it.textbox && it.geom !== "region" && !!it.frame && !!(it.fill || it.stroke);
}
// The lines and shapes among objects that fuse, bottom to top, those in groups among them too (but
// not in clipping masks). fuse.members' twin
export function fuseMembers(items) {
  return items.flatMap((it) => (it.type === "group" ? (it.clip || it.hidden ? [] : fuseMembers(it.items)) : fusable(it) ? [it] : []));
}
// A group's objects, less a clipping mask's shape
const inside = (g) => (g.clip && g.items.length > 1 ? g.items.slice(0, -1) : g.items);
// Whether a group has the Fuse outlines switch: two or more in it can fuse (a clipping mask has none)
export const canFuse = (g) => g?.type === "group" && !g.clip && fuseMembers(g.items).length > 1;
// The Fuse outlines switch for the objects selected (`within`: the groups being edited inside,
// outermost first): {on, mixed, groups (the ones it switches), loose (the objects aren't one group
// yet: switching it on groups them), inside (the groups are ones being edited inside), look
// (the object whose look the outline has)}, or null where there's nothing to fuse
export function fuseSwitch(sel, within = []) {
  const parts = fuseMembers(sel), around = within.find(fusedIn);
  if (around) return parts.length ? { on: true, groups: [around], loose: false, inside: true, look: fuseLeader(fusedIn(around)) } : null;
  if (sel.length === 1) return canFuse(sel[0]) ? { on: !!sel[0].fuse, groups: sel, loose: false, look: fuseLeader(parts) } : null;
  if (parts.length < 2) return null;
  const fused = sel.filter((it) => canFuse(it) && it.fuse), on = fused.length === sel.length;
  return { on, mixed: !on && fused.length > 0, groups: fused, loose: true, look: fuseLeader(parts) };
}
// The lines and shapes a group draws as one now, or null
export function fusedIn(g) {
  if (g?.type !== "group" || !g.fuse) return null;
  const parts = fuseMembers(inside(g));
  return parts.length > 1 ? parts : null;
}

// The object whose look the merged outline has: the top shape, or line with an outline; the top
// line where they're all plain lines. fuse.leader's twin
const plainLine = (it) => (it.type === "line" || (!it.fill && !!it.stroke && (it.geom === "custom"
  ? !(it.path?.subpaths || []).some((sp) => sp.stroke !== false && sp.cmds.some((c) => c[0] === "Z")) : !shapeCatalog.shapes[it.geom]?.closed)))
  && !(it.outline && (it.outline.width ?? 1) > 0);
export const fuseLeader = (parts) => parts.findLast((it) => !plainLine(it)) || parts.at(-1);

export const FUSE_TIP = "Draws lines, arrows and shapes as one, with a single outline round them all, in the fill and line of the "
  + "top shape (or outlined line). They stay separate objects; switched off, they overlap again. Objects not in a group yet are grouped";

// The corners where fused objects meet, rounded: the group's fuse_round, a radius in points (absent:
// sharp, as they start). Ticked first, it's ROUND_START; after that the last radius used
export const ROUND_START = 2, ROUND_MAX = 72;
export const roundOf = (g) => (g.fuse_round > 0 ? g.fuse_round : 0);
export const ROUND_TIP = "Rounds the inward corners where the fused objects meet, by the radius beside it. Off, they're sharp. "
  + "The objects' own corners, arrowheads included, stay as they are";

export const fusedId = (g) => `fused-${g.id}`;
// What each key of an object changes in the merged outline (fuse._LOOK): its name, text and links don't
const LOOK = ["type", "geom", "adj", "rounding", "path", "frame", "rot", "flip_h", "flip_v", "points", "curve", "stroke", "fill",
  "fill_reach", "outline", "arrow_start", "arrow_end"];
// The merged outline as an object for the engine to draw (canvas.syncChildren): the group with only
// what fuses in it, without text. `fused` marks it as a drawing, not an object of the page
export function fusedDrawing(g, parts = fusedIn(g)) {
  return parts && { id: fusedId(g), type: "group", fuse: true, ...(roundOf(g) ? { fuse_round: g.fuse_round } : {}), fused: true, group: g.id,
    items: parts.map((p) => ({ id: p.id, ...Object.fromEntries(LOOK.filter((k) => p[k] != null).map((k) => [k, p[k]])) })) };
}
// A drawing as it is relative to its first object, so moved as a whole it isn't drawn again:
// [its objects, where the first one is] (canvas.geomKey)
export function fusedKey(drawing) {
  const first = drawing.items[0], [ox, oy] = first.frame || first.points[0];
  const r = (v) => Math.round(v * 1e6) / 1e6;
  return [(drawing.fuse_round || "") + JSON.stringify(drawing.items.map((p) => ({ ...p,
    ...(p.frame ? { frame: [r(p.frame[0] - ox), r(p.frame[1] - oy), r(p.frame[2]), r(p.frame[3])] } : {}),
    ...(p.points ? { points: p.points.map(([x, y]) => [r(x - ox), r(y - oy)]) } : {}) }))), [ox, oy]];
}
