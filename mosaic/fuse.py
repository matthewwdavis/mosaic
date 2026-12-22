"""Fused outlines: the lines, arrows and shapes of a group with `fuse` on, drawn as one merged
outline instead of overlapping (Pathfinder's Unite, live: the objects stay as they are, and
switching it off gives their own look back).

A fused group is drawn as other objects would be (parts): one freeform shape where its lowest
line or shape was, each shape's text over it, and what can't fuse (pictures, text boxes, area
fills, scale bars, clipping masks...) as it is. Every writer and the editor draw those, so they
agree. The freeform takes the look of the top one with a fill and line to give (leader): a shape, or
a line with an outline, whose colour is the fill and its outline the line round it. A plain line gives
its colour only where there's nothing else, so an arrow drawn over a box doesn't black it out.

Where the edge runs: a shape's own path (the middle of its line), and round a line, its arrowheads
and a shape with an outline but no line, outside what they paint by half the fused line's width,
so a line keeps its thickness inside its outline. With no line round it, the area is what the
objects paint. skia-pathops traces and joins the areas, keeping curves; shapely checks the result
and closes hairline gaps where objects only just touch.

The corners where objects meet are sharp, or rounded by the group's `fuse_round`, a radius in points
measured along the middle of the line round it (rounded).
"""
from __future__ import annotations

import bisect
import copy
import functools
import json
import math

import pathops
import shapely
from shapely.geometry import Point, Polygon
from shapely.geometry.polygon import orient
from shapely.ops import substring

from .fillreach import _CAPS, _JOINS, from_skia
from .geometry import DrawPath, Matrix, Path, Stroke, _bezier_point, frame_matrix
from .regions import _path as _face_path, custom_path

# Traced large: skia's lines and curves are within a quarter of a unit, here 0.004 pt
SCALE = 64.0
GRID = 1024.0       # points are put on 1/1024 pt, so edges meant to touch do
TOUCH = 0.01        # objects this close (pt) are joined
FINE = 0.002        # how near a curve straight edges stand in for it (pt)
MAX_ROUND = 72.0    # the largest radius for the corners where objects meet (pt)
TINY = 0.004        # edges shorter than this (pt), left where outlines cross, are dropped
_CONVERTED = ("outside", "outside_gaps", "outside_only", "outside_only_gaps", None)


def fusable(item: dict) -> bool:
    """Whether an object's outline can fuse: a line, or a shape that draws something (not a text box,
    nor an area fill, which takes its area from its lines)."""
    if item.get("hidden"):
        return False
    if item.get("type") == "line":
        return bool(item.get("stroke")) and len(item.get("points") or []) >= 2
    return item.get("type") == "shape" and not item.get("textbox") and item.get("geom") != "region" \
        and bool(item.get("frame")) and bool(item.get("fill") or item.get("stroke"))


def members(items: list[dict]) -> list[dict]:
    """The lines and shapes among a group's objects that fuse, bottom to top, those in groups within
    it too (but not in clipping masks)."""
    out = []
    for it in items:
        if it.get("type") == "group":
            if not it.get("clip") and not it.get("hidden"):
                out += members(it.get("items", []))
        elif fusable(it):
            out.append(it)
    return out


def parts(group: dict, items: list[dict] | None = None) -> list[dict]:
    """The objects a fused group is drawn as, bottom to top (`items`: its objects, less a clipping
    mask's shape). As they are, if fewer than two can fuse."""
    items = group.get("items", []) if items is None else items
    fusing = members(items)
    if len(fusing) < 2:
        return items
    one = fused(fusing, group.get("fuse_round"))
    if one is None:
        return items
    one = {"id": group.get("id"), "name": group.get("name") or "Fused outline", **one}
    inside = {id(m) for m in fusing}

    def rest(its):
        out = []
        for it in its:
            if id(it) in inside:
                if (it.get("text") or {}).get("paragraphs"):   # (its words, over the fused shape)
                    out.append({**it, "stroke": None, "fill": None, "outline": None, "arrow_start": None, "arrow_end": None})
            elif it.get("type") == "group" and not it.get("clip"):
                kids = rest(it.get("items", []))
                if kids:
                    out.append({**it, "items": kids, "fuse": False})
            else:
                out.append(it)
        return out
    out, placed = [], False
    for it in items:
        if not placed and members([it]):
            out.append(one)
            placed = True
        out += rest([it])
    return out


def drawn(items: list[dict]) -> list[dict]:
    """A page's objects with every fused group's replaced by what it's drawn as (for Check)."""
    out = []
    for it in items:
        if it.get("type") == "group":
            mask = it["items"][-1:] if it.get("clip") and len(it.get("items", [])) > 1 else []
            kids = it.get("items", [])[:-1] if mask else it.get("items", [])
            it = {**it, "items": drawn(parts(it, kids) if it.get("fuse") else kids) + mask}
        out.append(it)
    return out


# What each key of an object changes in the fused shape (its name, text and links don't)
_LOOK = ("type", "geom", "adj", "rounding", "path", "frame", "rot", "flip_h", "flip_v", "points", "curve", "stroke", "fill",
         "fill_reach", "outline", "arrow_start", "arrow_end")


def fused(fusing: list[dict], radius: float | None = None) -> dict | None:
    """Lines and shapes (bottom to top) as one freeform shape in the top one's look, the corners where
    they meet rounded by `radius` points (none: sharp); None if nothing is left to draw. Kept while
    they stay the same: a page is laid out several times an export."""
    key = json.dumps([{k: it[k] for k in _LOOK if it.get(k) is not None} for it in fusing], sort_keys=True)
    ok = isinstance(radius, (int, float)) and math.isfinite(radius) and radius > 0
    return copy.deepcopy(_fused(key, min(float(radius), MAX_ROUND) if ok else 0.0))


@functools.lru_cache(maxsize=256)
def _fused(key: str, radius: float) -> dict | None:
    fusing = json.loads(key)
    top = leader(fusing)
    look = look_of(top)
    # Along the sides of the shape whose look it has: as the group turns or flips, its gradient and
    # all of its outline go with it
    turn = {"rot": 0.0, "flip_h": False, "flip_v": False}
    if top.get("frame"):
        turn = {"rot": float(top.get("rot") or 0.0), "flip_h": bool(top.get("flip_h")), "flip_v": bool(top.get("flip_v"))}
    own = frame_matrix(top["frame"], **turn) if top.get("frame") else Matrix()
    back = own.inverse()
    width = float((look.get("stroke") or {}).get("width", 0.0))
    objects = [a for a in (_area(it, width, back) for it in fusing) if a]
    path = union(objects)
    if radius > 0 and len(objects) > 1:
        path = rounded(path, [shapely.unary_union([_polygon(a) for a in areas]) for areas in objects], radius)
    box = path.bbox()
    if not box or box[2] - box[0] <= 1e-6 or box[3] - box[1] <= 1e-6:
        return None
    w, h = box[2] - box[0], box[3] - box[1]
    cx, cy = own.apply(box[0] + w / 2, box[1] + h / 2)
    return {"type": "shape", "geom": "custom", "frame": [cx - w / 2, cy - h / 2, w, h], **turn,
            "path": custom_path(path, [box[0], box[1], w, h], stroke=True), **look}


def leader(fusing: list[dict]) -> dict:
    """The object whose look the fused shape has: the top shape, or line with an outline; the top
    line where they're all plain lines."""
    def gives(it):
        return not (it.get("type") == "line" or _line_like(it)) or float((it.get("outline") or {"width": 0}).get("width", 1.0)) > 0
    return next((it for it in reversed(fusing) if gives(it)), fusing[-1])


def look_of(top: dict) -> dict:
    """The fused shape's fill, line and outline, from one object. A line's colour is the fill, and
    its outline the line round it (a shape's outline too, where it has no line of its own)."""
    line, outline = top.get("stroke"), top.get("outline") or None
    if outline and not float(outline.get("width", 1.0)) > 0:
        outline = None
    if top.get("type") == "line" or _line_like(top):
        fill = {k: line[k] for k in ("color", "opacity", "swatch") if line.get(k) is not None}
        return {"fill": fill, "stroke": _round(outline), "outline": None, **_kept_off(outline)}
    if not line and outline and outline.get("type") in _CONVERTED:
        return {"fill": top.get("fill"), "stroke": _round(outline), "outline": None, **_kept_off(outline)}
    return {"fill": top.get("fill"), "stroke": line, "outline": outline,
            **({"fill_reach": top["fill_reach"]} if top.get("fill_reach") else {})}


def _round(outline: dict | None) -> dict | None:
    """An outline as a line of its own, along the fused edge."""
    if not outline:
        return None
    return {"color": outline.get("color", "#ffffff"), "width": float(outline.get("width", 1.0)), "dash": "solid", "cap": "flat",
            "join": "miter", "opacity": float(outline.get("opacity", 1.0))}


def _kept_off(outline: dict | None) -> dict:
    """A see-through outline has nothing of the fill under it, as round a line of its own."""
    return {"fill_reach": "inner"} if outline and float(outline.get("opacity", 1.0)) < 1 else {}


# Each object's area -------------------------------------------------------------------------


def _line_like(item: dict) -> bool:
    """A shape drawn as a line: with no fill, and a line that doesn't go round an area (an arc)."""
    from .presets import encloses
    if item.get("type") != "shape" or item.get("fill") or not item.get("stroke"):
        return False
    if item.get("geom") == "custom":
        return not any(c[0] == "Z" for sp in (item.get("path") or {}).get("subpaths", []) if sp.get("stroke", True)
                       for c in sp.get("cmds", []))
    return not encloses(item.get("geom", "rect"))


def _area(item: dict, width: float, to: Matrix) -> list:
    """What an object covers inside a fused edge `width` wide: skia paths, to be joined, in the
    coordinates `to` takes the page's to (it only moves, turns or flips)."""
    from .resolve import Resolver, _contours, item_area, make_stroke
    stroke, half = item.get("stroke"), width / 2
    lines = []
    if item["type"] == "line" or _line_like(item) or (stroke and (item.get("arrow_start") or item.get("arrow_end"))):
        # Its line (dashes as they're laid out) and heads as drawn, and half the edge's width more
        # all round, as its own outline goes
        bare = {**item, "outline": None, "fill": None, "text": None, "stroke": {**stroke, "opacity": 1.0}}
        prims = Resolver({}).resolve(bare).prims
        lines = _contours(prims, {"width": half}) if half > 0 else prims
        if item["type"] == "line" or _line_like(item):
            return [a for p in lines for a in _painted(p, to)]
        lines = [p for p in lines if p.meta.get("role") in ("line-end", "outline")]
    out = [a for p in lines for a in _painted(p, to)]
    for path, even_odd in item_area(item) or []:
        path = path.transformed(to)
        out.append(_to_skia(path, even_odd))
        s = make_stroke(stroke)
        if s is None:
            outline = item.get("outline") or {}
            grow = half if float(outline.get("width", 0) or 0) > 0 else 0.0   # (its outline is outside its edge)
            s = Stroke(width=2 * grow, join="round") if grow else None
        elif half > 0:
            s = None   # the fused line runs where its own does, along its path
        if s is not None:
            out += _covered(path, s)
    return out


def _painted(prim: DrawPath, to: Matrix) -> list:
    out, path = [], prim.path.transformed(to)
    if prim.fill is not None:
        out.append(_to_skia(path, prim.fill.even_odd))
    if prim.stroke is not None:
        out += _covered(path, prim.stroke)
    return out


def _on_grid(v: float) -> float:
    return round(v * GRID) * (SCALE / GRID)


def _to_skia(path: Path, even_odd: bool = False) -> pathops.Path:
    out = _raw(path, even_odd)
    out.simplify(fix_winding=True)
    return out


def _raw(path: Path, even_odd: bool = False) -> pathops.Path:
    out = pathops.Path(fillType=pathops.FillType.EVEN_ODD if even_odd else pathops.FillType.WINDING)
    ops = {"M": out.moveTo, "L": out.lineTo, "C": out.cubicTo}
    for seg in path.segs:
        if seg[0] == "Z":
            out.close()
        else:
            ops[seg[0]](*[_on_grid(v) for v in seg[1:]])
    return out


def _covered(path: Path, s: Stroke) -> list:
    """What a line covers, its ends and corners (and dashes, where they aren't laid out yet): each
    of its stretches on its own (a dotted line has hundreds, slow to join all at once)."""
    if s.dash:
        from .regions import painted_path
        return [_to_skia(painted_path([DrawPath(path, stroke=s)]), even_odd=True)]
    out = []
    for sub in path.subpaths():
        p = _raw(sub)
        p.stroke(s.width * SCALE, _CAPS.get(s.cap, pathops.LineCap.BUTT_CAP), _JOINS.get(s.join, pathops.LineJoin.ROUND_JOIN),
                 max(s.miter_limit, 1.0))
        p.convertConicsToQuads()   # (round ends and joins, which simplify can't take)
        p.simplify(fix_winding=True)
        out.append(p)
    return out


# Joining them -------------------------------------------------------------------------------


def _rings(path: Path) -> list[list[tuple[float, float]]]:
    """A path's contours in straight edges, each curve in as many as keep within FINE of it."""
    out: list[list[tuple[float, float]]] = []
    for s in path.segs:
        if s[0] == "M":
            out.append([(s[1], s[2])])
        elif s[0] == "L":
            out[-1].append((s[1], s[2]))
        elif s[0] == "C":
            p = [out[-1][-1], (s[1], s[2]), (s[3], s[4]), (s[5], s[6])]
            bend = max(math.hypot(a[0] - 2 * b[0] + c[0], a[1] - 2 * b[1] + c[1]) for a, b, c in zip(p, p[1:], p[2:]))
            n = max(1, min(math.ceil(math.sqrt(0.75 * bend / FINE)), 200))
            out[-1] += [_bezier_point(p, k / n) for k in range(1, n + 1)]
    return out


def _polygon(p: pathops.Path):
    """A skia path's area as a shapely polygon, in points: its contours never cross, so one inside
    another is a hole, one inside that an island, and so on."""
    rings = [shapely.make_valid(Polygon(r)) for r in _rings(from_skia(p).transformed(Matrix.scale(1.0 / SCALE))) if len(r) >= 3]
    rings = [r for r in rings if r.area > 0]
    if len(rings) < 2:
        return rings[0] if rings else Polygon()
    tree, points = shapely.STRtree(rings), [r.representative_point() for r in rings]
    depth = [0] * len(rings)
    for i, j in zip(*tree.query(points, predicate="within")):
        if rings[j].area > rings[i].area:   # (a point of the outer one can be in its hole too)
            depth[i] += 1
    area = Polygon()
    for level in range(max(depth) + 1):
        there = shapely.unary_union([r for r, d in zip(rings, depth) if d == level])
        area = area.difference(there) if level % 2 else area.union(there)
    return area


def union(objects: list[list]) -> Path:
    """Several objects' areas (each a list of skia paths) as the outline round them all, in points:
    closed curves, holes included, with no edges left inside."""
    each = [[(a, _polygon(a)) for a in areas] for areas in objects]
    pieces = [(a, p) for areas in each for a, p in areas if not p.is_empty]
    pieces += [(_to_skia(_face_path(g), even_odd=True), g)
               for g in _seams([shapely.unary_union([p for _, p in areas]) for areas in each])]
    if not pieces:
        return Path()
    # One wholly under another adds nothing (a dot inside a box)
    under: set[int] = set()
    shapes = [p for _, p in pieces]
    for i, j in zip(*shapely.STRtree(shapes).query(shapes, predicate="covered_by")):
        if i != j and int(j) not in under:
            under.add(int(i))
    pieces = [piece for i, piece in enumerate(pieces) if i not in under]
    # Those that meet are joined together; the rest (most dots of a dotted line) stay as they are
    shapes = [p for _, p in pieces]
    parent = list(range(len(pieces)))

    def root(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i
    for i, j in zip(*shapely.STRtree(shapes).query(shapes, predicate="intersects")):
        parent[root(int(j))] = root(int(i))
    together: dict[int, list] = {}
    for i, piece in enumerate(pieces):
        together.setdefault(root(i), []).append(piece)
    return Path([seg for run in together.values() for seg in _joined(run).segs])


def _joined(pieces: list) -> Path:
    """Areas that meet, (skia path, polygon) each, as one outline."""
    whole = shapely.unary_union([p for _, p in pieces])
    for order in (1, -1):
        run = [a for a, _ in pieces][::order]
        try:
            while len(run) > 1:   # neighbours first, then those: each join stays small
                run = [pathops.op(*run[i:i + 2], pathops.PathOp.UNION) if i + 1 < len(run) else run[i]
                       for i in range(0, len(run), 2)]
            if len(pieces) == 1 or _same_area(_polygon(run[0]), whole):
                return _tidy(from_skia(run[0]).transformed(Matrix.scale(1.0 / SCALE)))
        except (pathops.PathOpsError, ValueError):
            pass
    # skia lost its way (nearly coincident curves can do it): the same outline in fine straight edges
    return Path([seg for face in shapely.get_parts(whole) if face.geom_type == "Polygon" and face.area > 1e-6
                 for seg in _face_path(face).segs])


def _same_area(a, b, fine: float = FINE) -> bool:
    """Whether two areas are the same but for slivers along their edges, `fine` points wide or so."""
    return all(g.area <= 2 * fine * g.length + 1e-6 for g in shapely.get_parts(a.symmetric_difference(b)))


def _seams(each: list) -> list:
    """The hairline gaps along edges where objects only just touch (a turned box against another, say),
    a little wider than they are, to be filled."""
    near = [p.buffer(TOUCH / 2, join_style="mitre", mitre_limit=2.0) for p in each]
    out = []
    for i, j in zip(*shapely.STRtree(near).query(near, predicate="intersects")):
        if i < j:
            for g in shapely.get_parts(near[i].intersection(near[j]).difference(each[i]).difference(each[j])):
                # (where their edges cross there's a speck of it too, but not a long one)
                if g.geom_type == "Polygon" and g.length > 20 * TOUCH:
                    out.append(g.buffer(TOUCH / 10, join_style="mitre", mitre_limit=2.0))
    return out


def _tidy(path: Path) -> Path:
    """The outline without the specks a union can leave: contours with next to no area, edges too
    short to see, and points halfway along a straight edge."""
    out = Path()
    for sub in path.subpaths():
        pts = _rings(sub)[0]
        area = abs(sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(pts, pts[1:] + pts[:1]))) / 2
        around = sum(math.dist(a, b) for a, b in zip(pts, pts[1:] + pts[:1]))
        if area <= TINY * around / 2:
            continue
        segs = [s for s in sub.segs if s[0] != "Z"]
        start = segs[0][1:3]
        if math.dist(start, segs[-1][-2:]) > 1e-9:
            segs.append(("L", *start))   # (the closing edge, like the rest)
        kept: list[tuple] = []
        cur = start
        for s in segs[1:]:
            if math.dist(cur, s[-2:]) < TINY:
                if kept:   # an edge too short to see: the one before it ends where it does
                    kept[-1] = (*kept[-1][:-2], *s[-2:])
                    cur = s[-2:]
                continue
            kept.append(s)
            cur = s[-2:]
        first = kept[-1][-2:]   # where it closes
        edges = [(first if i == 0 else kept[i - 1][-2:], s) for i, s in enumerate(kept)]
        # Straight edges in line with the one before become one
        lines: list[list] = []
        for a, s in edges:
            if s[0] == "L" and lines and lines[-1][1][0] == "L" and _in_line(lines[-1][0], a, s[1:]):
                lines[-1][1] = s
            else:
                lines.append([a, s])
        if len(lines) > 2 and lines[0][1][0] == "L" and lines[-1][1][0] == "L" and _in_line(lines[-1][0], lines[0][0], lines[0][1][1:]):
            lines[0][0] = lines.pop()[0]
        out.move_to(*lines[0][0])
        for a, s in lines[:-1]:
            out.segs.append(s)
        if lines[-1][1][0] != "L":   # (a last straight edge is the closing one)
            out.segs.append(lines[-1][1])
        out.close()
    return out


def _in_line(a, b, c) -> bool:
    """Whether b is on the way from a to c, to a thousandth of a point."""
    ux, uy, vx, vy = b[0] - a[0], b[1] - a[1], c[0] - b[0], c[1] - b[1]
    d = math.hypot(c[0] - a[0], c[1] - a[1])
    return ux * vx + uy * vy > 0 and d > 0 and abs((c[0] - a[0]) * uy - (c[1] - a[1]) * ux) / d < 1e-3


# Rounding the corners where they meet ---------------------------------------------------------


def rounded(path: Path, each: list, r: float) -> Path:
    """A fused outline with the inward corners where its objects meet rounded, by arcs of radius `r`
    that run smoothly into its edges; the rest of it, curves included, stays as it is. each: the
    objects' own areas (polygons), to tell those corners from an object's own (an arrowhead's, say).

    The area is grown by r and shrunk back, which fills just the inward corners. What that added is
    kept where two objects make it. Objects that don't touch aren't joined, though the open space
    between two that do fills in where it's narrower than twice the radius. A gap they enclose is
    never lost: one too small for the radius has its corners rounded by half of it, a quarter..., as
    fits, or not at all."""
    loops = [_Loop(sub) for sub in path.subpaths()]
    loops = [c for c in loops if len(c.pts) >= 4]
    own: dict[float, list] = {}

    def by_two(piece, radius) -> bool:   # (not what one of them alone would have filled)
        if radius not in own:
            own[radius] = [_closed(p, radius).buffer(FINE) for p in each]
        left = piece.difference(shapely.unary_union([p for p in own[radius] if p.intersects(piece)]))
        return left.area > 0.02 * piece.area
    points = [c.area.representative_point() for c in loops]

    def inside(i, j) -> bool:
        return loops[j].area.area > loops[i].area.area and loops[j].area.contains(points[i])
    depth = [sum(inside(i, j) for j in range(len(loops)) if j != i) for i in range(len(loops))]
    out = Path()
    for i, c in enumerate(loops):
        gap, radius, added = depth[i] % 2 == 1, r, []
        if gap:
            for radius in (r, r / 2, r / 4, r / 8, r / 16):
                left = _grown(_grown(c.area, -radius), radius)
                if left.geom_type == "Polygon" and left.area >= c.area.area / 2:
                    added = shapely.get_parts(c.area.difference(left))
                    break
        elif c.area.convex_hull.area - c.area.area > 1e-6:   # (a dash, a dot: nothing to fill)
            added = shapely.get_parts(_closed(c.area, r).difference(c.area))
        # What else is there, that a corner mustn't run into: islands in the gap, or everything outside this one
        others = [o.area for j, o in enumerate(loops) if j != i and depth[j] % 2 == 0
                  and (inside(j, i) if gap else not inside(j, i) and not inside(i, j))]
        if not gap:
            others += [o.area.boundary for j, o in enumerate(loops) if j != i and inside(i, j)]
        # (one under a fiftieth of a point thick, where edges all but run on, wouldn't show)
        corners = [p for p in added if p.geom_type == "Polygon" and not p.buffer(-5 * FINE).is_empty
                   and not any(p.intersects(o) for o in others) and by_two(p, radius)]
        out.segs += _refit(c, corners, gap, radius).segs if corners else c.sub.segs
    return out


def _grown(area, r: float):
    """An area grown by r (shrunk, below 0), its round corners in straight edges within a sixteenth of FINE of true arcs."""
    return area.buffer(r, quad_segs=max(16, math.ceil(math.pi / 4 / math.sqrt(FINE / 8 / abs(r)))))


def _closed(area, r: float):
    return _grown(_grown(area, r), -r)


class _Loop:
    """One contour of the outline: its own curves, and fine straight edges along them that know
    which curve, and how far along it, each of their points is."""

    def __init__(self, sub: Path):
        self.sub, self.curves, self.pts, self.at = sub, [], [], []
        start = cur = None
        for s in [*sub.segs, ("Z",)]:
            if s[0] == "M":
                start = cur = tuple(s[1:3])
                self.pts.append(cur)
                self.at.append((0, 0.0))
                continue
            to = start if s[0] == "Z" else tuple(s[-2:])
            if s[0] == "Z" and math.dist(cur, start) < 1e-9:
                continue
            curve = [cur, tuple(s[1:3]), tuple(s[3:5]), to] if s[0] == "C" else [cur, to]
            fine = _rings(Path([("M", *cur), s if s[0] != "Z" else ("L", *start)]))[0]
            n = len(fine) - 1
            self.pts += fine[1:]
            self.at += [(len(self.curves), k / n) for k in range(1, n + 1)]
            self.curves.append(curve)
            cur = to
            if s[0] == "Z":
                break
        self.pts[-1] = self.pts[0]
        self.line = shapely.LineString(self.pts)
        self.far = [0.0]
        for a, b in zip(self.pts, self.pts[1:]):
            self.far.append(self.far[-1] + math.dist(a, b))
        self.area = shapely.make_valid(Polygon(self.pts))
        if self.area.geom_type != "Polygon":   # (a contour never crosses itself, but may touch itself)
            self.area = max(shapely.get_parts(self.area), key=lambda g: g.area)

    def near(self, p, about: float, within: float) -> float:
        """How far along it the nearest point to p is, looking `within` points either way of `about`."""
        whole, best = self.far[-1], None
        for turn in (-whole, 0.0, whole):
            a, b = max(about - within, turn), min(about + within, turn + whole)
            if b - a > 1e-12:
                bit = substring(self.line, a - turn, b - turn)
                d = a - turn + bit.project(Point(p))
                gap = bit.distance(Point(p))
                if best is None or gap < best[0] - 1e-12:
                    best = (gap, d % whole)
        return best[1]

    def _where(self, d: float) -> tuple[int, float]:
        """The curve, and how far along it (0 to 1), `d` points along."""
        k = min(max(bisect.bisect_right(self.far, d) - 1, 0), len(self.pts) - 2)
        (i, t), (j, u) = self.at[k], self.at[k + 1]
        if i != j:
            t = 0.0
        size = self.far[k + 1] - self.far[k]
        return j, t + (u - t) * (min(max((d - self.far[k]) / size, 0.0), 1.0) if size > 0 else 0.0)

    def point(self, d: float) -> tuple[float, float]:
        i, t = self._where(d)
        return _along(self.curves[i], t)

    def between(self, a: float, b: float) -> list[tuple]:
        """Its own curves from `a` points along to `b`, onwards past its start if b is before a."""
        (i, t), (j, u) = self._where(a), self._where(b)
        n = (j - i) % len(self.curves)
        if n == 0 and u < t:
            n = len(self.curves)
        out = []
        for k in range(n + 1):
            curve = self.curves[(i + k) % len(self.curves)]
            piece = _part(curve, t if k == 0 else 0.0, u if k == n else 1.0)
            if any(math.dist(piece[0], q) > 1e-6 for q in piece[1:]):
                out.append(("L" if len(piece) == 2 else "C", *[v for q in piece[1:] for v in q]))
        return out


def _along(curve: list, t: float) -> tuple[float, float]:
    if len(curve) == 4:
        return _bezier_point(curve, t)
    return tuple(a + (b - a) * t for a, b in zip(*curve))


def _part(curve: list, t: float, u: float) -> list:
    """A straight edge or curve from t to u (0 to 1) along it."""
    if len(curve) == 2 or u - t < 1e-12:
        return [_along(curve, t), *([_along(curve, u)] * (len(curve) - 1))]

    def split(c, v):   # (de Casteljau: the curve up to v, and on from it)
        mix = lambda a, b: tuple(p + (q - p) * v for p, q in zip(a, b))
        ab, bc, cd = (mix(*c[k:k + 2]) for k in range(3))
        abc, bcd = mix(ab, bc), mix(bc, cd)
        mid = mix(abc, bcd)
        return [c[0], ab, abc, mid], [mid, bcd, cd, c[3]]
    if t > 0:
        curve = split(curve, t)[1]
    return split(curve, (u - t) / (1 - t))[0] if u < 1 else curve


def _refit(loop: _Loop, corners: list, gap: bool, r: float) -> Path:
    """A contour with its corners filled (`corners`, polygons): its own curves where it's unchanged,
    and true arcs of radius r round them."""
    # (a hair larger, to leave no slits along the edges they fill)
    corners = shapely.unary_union([p.buffer(FINE / 20) for p in corners])
    area = loop.area.difference(corners) if gap else loop.area.union(corners)
    ccw = Polygon(loop.pts).exterior.is_ccw
    out, meant = Path(), [orient(g, 1.0 if ccw else -1.0) for g in shapely.get_parts(area)
                         if g.geom_type == "Polygon" and g.area > 1e-6]
    for g in meant:
        for ring in (g.exterior, *(x for x in g.interiors if Polygon(x).area > 1e-3)):
            segs = _refit_ring(loop, list(ring.coords)[:-1], r)
            traced = _rings(Path(segs))[0] if segs else []
            if len(traced) < 4 or not _same_area(shapely.make_valid(Polygon(traced)), Polygon(ring), 2 * FINE):
                segs = None
            # (not to be traced so: the same outline in fine straight edges)
            out.segs += segs or _face_path(Polygon(ring)).segs
    return out


def _refit_ring(loop: _Loop, pts: list, r: float) -> list | None:
    """One ring of a contour with its corners filled as its own curves and arcs of radius r; None if
    they can't be told apart."""
    off = [d > 2 * FINE for d in shapely.distance(shapely.points(pts), loop.line)]
    if not any(off):
        return loop.sub.segs
    first = next((i for i in range(len(pts)) if off[i] and not off[i - 1]), None)
    if first is None:
        return None
    pts, off = pts[first:] + pts[:first], off[first:] + off[:first]
    runs, i = [], 0   # the arcs: [(centre, first point, last point, its turn)] for each filled stretch
    while i < len(pts):
        if not off[i]:
            i += 1
            continue
        end = i
        while end < len(pts) and off[end]:
            end += 1
        arcs = _arcs(pts[i:end], r)
        if arcs is None:
            return None
        runs.append(arcs)
        i = end
    whole, spans = loop.far[-1], []
    for arcs in runs:   # where each stretch leaves the contour's own edge, and is back on it: as near its arc's centre as it gets
        reach = 4 * math.sqrt(r * FINE) + 0.1
        a = loop.near(arcs[0][0], loop.line.project(Point(arcs[0][1])), reach)
        b = loop.near(arcs[-1][0], loop.line.project(Point(arcs[-1][2])), reach)
        spans.append((a, b))
    segs = [("M", *loop.point(spans[0][0]))]
    for k, arcs in enumerate(runs):
        end = loop.point(spans[k][1])
        for n, (centre, _, last, turn) in enumerate(arcs):
            segs += _arc(segs[-1][-2:], last if n < len(arcs) - 1 else end, centre, turn)
        a, b = spans[k][1], spans[(k + 1) % len(spans)][0]
        if 0.02 < (b - a) % whole < whole - 0.02:
            segs += loop.between(a, b)
            if k == len(runs) - 1:
                segs[-1] = (*segs[-1][:-2], *segs[0][1:3])
        elif k == len(runs) - 1:
            segs[-1] = (*segs[-1][:-2], *segs[0][1:3])
    return [*segs, ("Z",)]


def _arcs(pts: list, r: float) -> list | None:
    """Points along arcs of radius r, one after another, as [(centre, first, last, which way it turns)]."""
    out, i = [], 0
    while i < len(pts) - 1 or not out:
        if len(pts) - i < 3:
            return out or None   # (a point or two left over: the last arc's end is found from the contour)
        for step in (8, 4, 2, 1):   # (far enough apart to be exact, near enough to be on one arc)
            if i + 2 * step < len(pts) and (one := _through(pts, i, step, r)):
                break
        else:
            return None
        out.append(one)
        i = pts.index(one[2], i)
    return out


def _through(pts: list, i: int, step: int, r: float) -> tuple | None:
    """The arc of radius r through pts[i] and the points after it, as far as it goes (_arcs)."""
    a, m, b = pts[i], pts[i + step], pts[i + 2 * step]
    chord = math.dist(a, b)
    if not 1e-9 < chord < 2 * r:
        return None
    side = 1.0 if (b[0] - a[0]) * (m[1] - a[1]) - (b[1] - a[1]) * (m[0] - a[0]) < 0 else -1.0
    h = math.sqrt(r * r - chord * chord / 4) * side
    centre = ((a[0] + b[0]) / 2 - (b[1] - a[1]) / chord * h, (a[1] + b[1]) / 2 + (b[0] - a[0]) / chord * h)
    end = i
    while end + 1 < len(pts) and abs(math.dist(pts[end + 1], centre) - r) < FINE:
        end += 1
    return (centre, a, pts[end], side) if end >= i + 2 * step else None


def _arc(a, b, centre, turn: float) -> list[tuple]:
    """An arc from a to b round a centre as curves, `turn` 1 for clockwise on the page (y down)."""
    at = math.atan2(a[1] - centre[1], a[0] - centre[0])
    by = (math.atan2(b[1] - centre[1], b[0] - centre[0]) - at) * turn % (2 * math.pi)
    if by > 1.9 * math.pi:   # (the ends all but the same)
        return [("L", *b)]
    n = max(1, math.ceil(by / (math.pi / 4) - 1e-9))
    ra, rb = math.dist(a, centre), math.dist(b, centre)
    k, out, was = 4 / 3 * math.tan(by / n / 4) * turn, [], a
    for i in range(1, n + 1):
        w, radius = at + turn * by * i / n, ra + (rb - ra) * i / n
        to = b if i == n else (centre[0] + radius * math.cos(w), centre[1] + radius * math.sin(w))
        out.append(("C", was[0] - k * (was[1] - centre[1]), was[1] + k * (was[0] - centre[0]),
                    to[0] + k * (to[1] - centre[1]), to[1] - k * (to[0] - centre[0]), *to))
        was = to
    return out
