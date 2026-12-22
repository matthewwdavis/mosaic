"""Fused outlines: the lines, arrows and shapes of a group with `fuse` on, drawn as one merged
outline instead of overlapping (Pathfinder's Unite, live: the objects stay as they are, and
switching it off gives their own look back).

A fused group is drawn as other objects would be (parts): one freeform shape, or a few on top of
one another, where its lowest line or shape was, each shape's text over it, and what can't fuse
(pictures, text boxes, scale bars, clipping masks...) as it is. Every writer and the editor draw
those, so they agree. Groups inside the group make no difference, fused or not (members).

Its look (look_from): the line of the top shape with one, and the fill of the top shape with one. Only
shapes with a fill are filled, and lines, unless they join the line: an empty frame stays open. A
line gives its own look only where no shape has any, so one drawn over a box doesn't turn it its colour.

A line meets the shapes in one of two ways (is_band). As an arrow does a filled box: it's part of what's
inside, filled as they are, with the line round it all. Or it joins their line, as a line (_banded): where
no shape has a fill, so there's no inside for it to be part of, and where the shapes' line has an outline
of its own and it's a line of that kind too, as the lines of a callout are to its frame. It takes their
line's colour, and any outline that has, and keeps its own width and dashes. Either way what's inside a
shape of it goes.

An area fill between lines that fuse counts as inside: the line runs round it, and it's drawn in its own
colour under that.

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
from dataclasses import replace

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
BLUNT = 0.04        # how much is cut off a sharp corner where objects meet, for a mitred line (pt)
TINY = 0.004        # edges shorter than this (pt), left where outlines cross, are dropped
_OUTSIDE = ("outside", "outside_gaps", "outside_only", "outside_only_gaps", None)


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


def area_fills(items: list[dict]) -> list[dict]:
    """The area fills among a group's objects that go with the ones that fuse: each beside a line or
    shape that does. They keep their own fill, and what they fill is inside the outline."""
    ids = {it.get("id") for it in members(items)}

    def flat(its):
        for it in its:
            if it.get("type") == "group":
                if not it.get("clip") and not it.get("hidden"):
                    yield from flat(it.get("items", []))
            elif it.get("geom") == "region" and it.get("type") == "shape" and not it.get("hidden") and is_filled(it) \
                    and any(i in ids for i in (it.get("region") or {}).get("items", [])):
                yield it
    return list(flat(items))


def parts(group: dict, items: list[dict] | None = None, context: dict | None = None) -> list[dict]:
    """The objects a fused group is drawn as, bottom to top (`items`: its objects, less a clipping
    mask's shape; `context`: the page's by id, for area fills to find their lines). As they are, if
    fewer than two can fuse."""
    items = group.get("items", []) if items is None else items
    fusing = members(items)
    if len(fusing) < 2:
        return items
    fills = [] if all(is_line(it) for it in fusing) else area_fills(items)
    areas = [_filled_area(it, context if context is not None else {m["id"]: m for m in fusing if m.get("id")}) for it in fills]
    fills = [it for it, a in zip(fills, areas) if a]
    one = fused(fusing, group.get("fuse_round"), [a for a in areas if a])
    if one is None:
        return items
    if fills:   # its area fills go under its line, over the rest of what's inside
        at = one["items"].index(None)
        one["items"] = [p for p in one["items"][:at] if p] + [{**it} for it in fills] + [p for p in one["items"][at:] if p]
    one = {"id": group.get("id"), "name": group.get("name") or "Fused outline", **one}
    for i, piece in enumerate(one.get("items", [])):
        piece.setdefault("id", f"{group.get('id')}-{i + 1}")
    inside = {id(m) for m in [*fusing, *fills]}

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

    def takes_part(it):
        return id(it) in inside or (it.get("type") == "group" and not it.get("clip") and any(takes_part(c) for c in it.get("items", [])))
    out, placed = [], False
    for it in items:
        if not placed and takes_part(it):
            out.append(one)
            placed = True
        out += rest([it])
    return out


def outline(group: dict, context: dict | None = None) -> Path | None:
    """The edge of everything a fused group draws as one, on the page: closed curves (holes too), along
    the middle of its line, or round what its lines paint where they join the shapes' as lines. For
    what goes by where it ends, such as a connector's end on it. None if it draws nothing as one."""
    if not group.get("fuse"):
        return None
    one = next((p for p in parts(group, context=context) if p.get("id") == group.get("id") and p is not group), None)
    pieces = [p for p in (one or {}).get("items", [one] if one else []) if p.get("geom") == "custom"]
    from .resolve import custom_paths
    areas = []
    for p in pieces:
        m = frame_matrix(p["frame"], float(p.get("rot") or 0.0), bool(p.get("flip_h")), bool(p.get("flip_v")))
        areas += [[_to_skia(sp.path.transformed(m))] for sp in custom_paths(p.get("path") or {}, *p["frame"][2:]) if not sp.path.is_empty]
    return union(areas) if areas else None


def _filled_area(item: dict, context: dict) -> dict | None:
    """An area fill's area now as a shape to fuse; None if its lines no longer enclose one."""
    from .regions import find
    found = find(item.get("region") or {}, context)
    return found and {"type": "shape", "geom": "custom", "frame": found["frame"], "path": custom_path(found["path"], found["frame"]),
                      "fill": {"even_odd": True}, "area": True}


def drawn(items: list[dict], context: dict | None = None) -> list[dict]:
    """A page's objects with every fused group's replaced by what it's drawn as (for Check)."""
    if context is None:
        def flat(its):
            for it in its:
                yield it
                yield from flat(it.get("items", []) if it.get("type") == "group" else [])
        context = {it.get("id"): it for it in flat(items)}
    out = []
    for it in items:
        if it.get("type") == "group":
            mask = it["items"][-1:] if it.get("clip") and len(it.get("items", [])) > 1 else []
            kids = it.get("items", [])[:-1] if mask else it.get("items", [])
            it = {**it, "items": drawn(parts(it, kids, context) if it.get("fuse") else kids, context) + mask}
        out.append(it)
    return out


# What each key of an object changes in the fused shape (its name, text and links don't)
_LOOK = ("type", "geom", "adj", "rounding", "path", "frame", "rot", "flip_h", "flip_v", "points", "curve", "stroke", "fill",
         "fill_reach", "outline", "arrow_start", "arrow_end", "area")


def fused(fusing: list[dict], radius: float | None = None, areas: list[dict] = ()) -> dict | None:
    """Lines and shapes (bottom to top) as one freeform shape, or a group of them where what's inside,
    the line round it and that line's own outline are areas of their own (_banded); the corners where
    they meet rounded by `radius` points (none: sharp). areas: the areas of area fills beside them,
    inside the outline too (then a group, with a None where they go). None if nothing is left to draw.
    Kept while they stay the same: a page is laid out several times an export."""
    key = json.dumps([{k: it[k] for k in _LOOK if it.get(k) is not None} for it in [*fusing, *areas]], sort_keys=True)
    ok = isinstance(radius, (int, float)) and math.isfinite(radius) and radius > 0
    return copy.deepcopy(_fused(key, min(float(radius), MAX_ROUND) if ok else 0.0))


@functools.lru_cache(maxsize=256)
def _fused(key: str, radius: float) -> dict | None:
    fusing = json.loads(key)
    areas, fusing = [it for it in fusing if it.get("area")], [it for it in fusing if not it.get("area") and _shows(it)]
    if not fusing:
        return None
    edge, inner = look_from(fusing)
    # Along the sides of the shape whose look it has: as the group turns or flips, its gradient and
    # all of its outline go with it
    top = inner if inner is not None and inner["fill"].get("gradient") else edge or inner
    turn = {"rot": 0.0, "flip_h": False, "flip_v": False}
    if top.get("frame"):
        turn = {"rot": float(top.get("rot") or 0.0), "flip_h": bool(top.get("flip_h")), "flip_v": bool(top.get("flip_v"))}
    own = frame_matrix(top["frame"], **turn) if top.get("frame") else Matrix()
    back = own.inverse()

    def freeform(outline: Path, look: dict, filled: Path | None = None) -> dict | None:
        """A path as a shape; filled: the part of it the fill is in, if not all."""
        box = outline.bbox()
        if not box or box[2] - box[0] <= 1e-6 or box[3] - box[1] <= 1e-6:
            return None
        w, h = box[2] - box[0], box[3] - box[1]
        cx, cy = own.apply(box[0] + w / 2, box[1] + h / 2)
        path = custom_path(outline, [box[0], box[1], w, h], stroke=True)
        if filled is not None:
            path["subpaths"][0]["fill"] = False
            path["subpaths"] = custom_path(filled, [box[0], box[1], w, h])["subpaths"] + path["subpaths"]
        return {"type": "shape", "geom": "custom", "frame": [cx - w / 2, cy - h / 2, w, h], **turn, "path": path, **look}

    look = look_of(edge, inner)
    if not all(is_line(it) or is_filled(it) for it in fusing) and not look.get("stroke") and look.get("outline"):
        # (an outline inside the edge of a fill, but there's an empty shape to go round too)
        look = {"fill": look["fill"], "stroke": _round(look["outline"]), "outline": None}
    bands = [it for it in fusing if is_band(it, edge, inner)]
    joined = [it for it in fusing if it not in bands]
    width = float((look.get("stroke") or {}).get("width", 0.0))
    # The outline round the shapes, and the lines that are part of them; what's filled of it
    each = [(it, a) for it in [*joined, *areas] for a in [_area(it, width, back)] if a]
    wide = width + 2 * float((look.get("outline") or {}).get("width", 0.0))   # (with its own outline)
    outline = _outline([a for _, a in each], radius, width, wide)
    if outline.segs and (look.get("stroke") or {}).get("join") == "miter":
        outline = _blunted(outline, [p for _, a in each for p in a], wide)
    solid = [a for it, a in each if is_line(it) or (is_filled(it) and not it.get("area"))]
    filled = outline if len(solid) == len(each) else _outline(solid, radius, width, wide)
    if bands:
        # (inside the shapes, but not an area fill between them, a line goes, as any does)
        within = _outline([a for it, a in each if not it.get("area")], radius, width, wide) if areas else outline
        return _banded(bands, edge, look, outline, filled, within, bool(areas), radius, back, freeform)
    if not areas:
        return freeform(outline, look, None if filled is outline or look.get("fill") is None else filled)
    # What's filled, the area fills over it (None), and over them the line round it all
    around = look.get("outline")
    if around and look.get("fill") and str(around.get("type", "outside")) in ("outside", "outside_gaps"):
        around = {**around, "type": str(around.get("type", "outside")).replace("outside", "outside_only")}
    pieces = [freeform(filled, {"fill": look["fill"], "stroke": None, "outline": None})] if look.get("fill") else []
    pieces.append(None)
    if look.get("stroke") or around:
        pieces.append(freeform(outline, {"fill": None, "stroke": look.get("stroke"), "outline": around}))
    return {"type": "group", "items": pieces}


def _outline(objects: list, radius: float, line: float = 0.0, wide: float = 0.0) -> Path:
    path = union(objects, line, wide)
    if radius > 0 and len(objects) > 1:
        path = rounded(path, [shapely.unary_union([_polygon(a) for a in areas]) for areas in objects], radius)
    return path


def _banded(bands: list[dict], edge: dict, look: dict, outline: Path, filled: Path, within: Path, areas: bool, radius: float,
            to: Matrix, freeform) -> dict | None:
    """Lines that join a line round shapes, or one another, as lines: what they paint is one area, the
    fused line, with its own outline round that, and what's filled of the shapes under it. Inside the
    shapes (`within`) the lines go, as any do. Each is a freeform of its own: exact where lines meet
    at a shallow angle, where a line drawn round an area this narrow would end short and blunt."""
    from .resolve import _contours, _edge_band, _undashed, even_dashes, make_stroke
    line, around = (edge["stroke"], _outlined(edge)) if edge.get("stroke") else (_round(edge.get("outline")), None)
    grow = float(around.get("width", 1.0)) if around else 0.0
    kind = str(around.get("type", "outside")) if around and outline.segs else ""
    if edge.get("fill") and not is_filled(edge) and kind in ("outside", "outside_gaps"):
        kind = kind.replace("outside", "outside_only")   # (a clear fill keeps its line's outline off it, as with_outline does)
    round_shapes = make_stroke(line) if outline.segs else None
    dashed = even_dashes(DrawPath(outline, stroke=round_shapes)) if round_shapes and round_shapes.dash else None
    cut = _to_skia(within) if within.segs else None

    def round_them(by: float) -> list:   # (a dashed line's outline as with_outline draws it on an empty shape)
        if not dashed:
            return _covered(outline, replace(round_shapes, width=round_shapes.width + 2 * by))
        prims = [_undashed(dashed) if by > 0 and kind == "both_filled" else dashed]
        if by > 0:
            prims = _contours(prims, {"width": by}) + (_edge_band([(outline, True)], {"width": by}) if kind in ("inside", "outside_only") else [])
        return [a for p in prims for a in _painted(p, Matrix())]

    def painted(by: float) -> list:   # what each paints, `by` points wider all round
        out = [round_them(by)] if round_shapes else []
        for it in bands:
            prims = _bare(it)
            own = [a for p in (_contours(prims, {"width": by}) if by > 0 else prims) for a in _painted(p, to)]
            out.append([b for a in own for b in [_less(a, cut) if cut else a] if b is not None])
        return [a for a in out if a]
    # (a corner's radius is along the middle of the line's outline: its two sides have the same centre)
    core = _outline(painted(0.0), radius + grow / 2 if radius > 0 else 0.0)
    pieces, fill = [], look.get("fill") if filled.segs else None
    if fill:
        pieces.append(freeform(filled, {"fill": fill, "stroke": None, "outline": None}))
    if areas:
        pieces.append(None)
    if around:
        rim = _outline(painted(grow), max(radius - grow / 2, 0.0))
        if kind.startswith(("inside", "outside_only")):   # (on one side of the shapes' edge only)
            beyond = _without(rim, outline)
            rim = beyond if kind.startswith("outside_only") else _without(rim, beyond)
        # Only outside a filled shape (Sides: Outside), it's under the fill
        under = bool(fill) and str(around.get("type", "outside")).startswith("outside")
        off = [core] if float(line.get("opacity", 1.0)) < 1 or float(around.get("opacity", 1.0)) < 1 else []
        if under and (float(fill.get("opacity", 1.0)) < 1 or fill.get("gradient") or off):
            off.append(filled)
        for area in off:   # (nothing of it shows through what can be seen through)
            rim = _without(rim, area)
        pieces.insert(0 if under else len(pieces),
                      freeform(rim, {"fill": {"color": around.get("color", "#ffffff"), "opacity": float(around.get("opacity", 1.0))},
                                     "stroke": None, "outline": None, "lines": [grow]}))
    widths = [float(s.get("width", 1.0)) for s in ([line] if round_shapes else []) + [it["stroke"] for it in bands]]
    pieces.append(freeform(core, {"fill": {k: line[k] for k in ("color", "opacity", "swatch") if line.get(k) is not None},
                                  "stroke": None, "outline": None, "lines": [min(widths)]}))
    if not areas:
        pieces = [p for p in pieces if p]
        if len(pieces) < 2:
            return pieces[0] if pieces else None
    return {"type": "group", "items": pieces}


def _blunted(path: Path, objects: list, wide: float) -> Path:
    """The outline with its sharp corners where objects meet cut off, by too little to see: a mitred
    line's point there, or at a tip that only just touches another object, would run a long way into
    the shape. An object's other corners stay."""
    own = [seg[-2:] for a in objects for seg in from_skia(a).transformed(Matrix.scale(1.0 / SCALE)).segs if len(seg) > 1]
    own = shapely.STRtree(shapely.points(own))
    subs = path.subpaths()
    areas = [Polygon(r) if len(r) >= 3 else Polygon() for r in (_rings(sub)[0] for sub in subs)]
    out = Path()
    for n, sub in enumerate(subs):
        # (the other objects' outlines, not a hole's in this one or the one round this)
        beside = [a.exterior for i, a in enumerate(areas) if i != n and a.distance(areas[n]) < wide
                  and not a.contains_properly(areas[n]) and not areas[n].contains_properly(a)]
        segs = [s for s in sub.segs if s[0] != "Z"]
        if segs[0][1:3] != segs[-1][-2:]:
            segs.append(("L", *segs[0][1:3]))   # (the closing edge, like the rest)
        curves = [[a[-2:], *zip(s[1::2], s[2::2])] for a, s in zip(segs, segs[1:])]
        cuts = []
        for before, after in zip(curves, curves[1:] + curves[:1]):
            at = after[0]
            back = next((p for p in reversed(before) if math.dist(p, at) > 1e-6), at)
            on = next((p for p in after if math.dist(p, at) > 1e-6), at)
            a, b = math.dist(back, at), math.dist(at, on)
            if min(a, b) > 4 * BLUNT:
                u, v = [(at[i] - back[i]) / a for i in (0, 1)], [(on[i] - at[i]) / b for i in (0, 1)]
                if u[0] * v[0] + u[1] * v[1] < -0.1 and \
                        (not len(own.query(Point(at), predicate="dwithin", distance=TOUCH)) or any(b.distance(Point(at)) < wide for b in beside)):
                    cuts.append(([-BLUNT * c for c in u], [BLUNT * c for c in v]))
                    continue
            cuts.append(None)
        if not any(cuts):
            out.segs += sub.segs
            continue

        def moved(p, by):
            return (p[0] + by[0], p[1] + by[1])
        for i, cut in enumerate(cuts):   # (each edge with the ends beside a cut moved along it, then the cut)
            if cut:
                curves[i][-1] = moved(curves[i][-1], cut[0])
                if len(curves[i]) == 4:
                    curves[i][2] = moved(curves[i][2], cut[0])
                after = curves[(i + 1) % len(curves)]
                after[0] = moved(after[0], cut[1])
                if len(after) == 4:
                    after[1] = moved(after[1], cut[1])
        out.move_to(*curves[0][0])
        for i, c in enumerate(curves):
            out.segs.append(("C" if len(c) == 4 else "L", *(v for p in c[1:] for v in p)))
            if cuts[i] and i + 1 < len(curves):
                out.segs.append(("L", *curves[i + 1][0]))
        out.close()
    return out


def _less(a: pathops.Path, cut: pathops.Path) -> pathops.Path | None:
    """What's left of one area outside another; None if nothing is."""
    want = _polygon(a).difference(_polygon(cut))
    if want.area <= 1e-6:
        return None
    try:
        out = pathops.op(a, cut, pathops.PathOp.DIFFERENCE)
        if _same_area(_polygon(out), want):
            return out
    except (pathops.PathOpsError, ValueError):
        pass
    return _to_skia(_traced(want))


def _without(path: Path, area: Path) -> Path:
    left = _less(_to_skia(path), _to_skia(area)) if path.segs and area.segs else _to_skia(path)
    return _tidy(from_skia(left).transformed(Matrix.scale(1.0 / SCALE))) if left is not None else Path()


# Whose look it has ----------------------------------------------------------------------------


def is_line(item: dict) -> bool:
    """A line, or a shape drawn as one (an arc)."""
    return item.get("type") == "line" or _line_like(item)


def is_filled(item: dict) -> bool:
    """Whether a shape has a fill, not a clear one."""
    return bool(item.get("fill")) and float(item["fill"].get("opacity", 1.0)) > 0


def _shows(item: dict) -> bool:
    """Whether there's anything of it to see: a shape with a clear fill and no line has nothing to fuse."""
    line = item.get("stroke") or {}
    return is_line(item) or is_filled(item) or bool(line and float(line.get("opacity", 1.0)) > 0) or bool(_outlined(item))


def _outlined(item: dict) -> dict | None:
    """An object's own outline, if it has one to see."""
    outline = item.get("outline") or None
    return outline if outline and float(outline.get("width", 1.0)) > 0 else None


def look_from(fusing: list[dict]) -> tuple[dict | None, dict | None]:
    """The objects whose look the fused shape has: (the one whose line goes round it, the one whose
    fill is in it). The top shape's that has each; a line's colour never fills a shape, and its
    outline goes round them only where no shape has a line. With no shapes, the top line's, or the
    top one's with an outline."""
    shapes = [it for it in reversed(fusing) if not is_line(it)]
    lines = [it for it in reversed(fusing) if is_line(it)]
    line = next((it for it in lines if _outlined(it)), None)
    if not shapes:
        return line or lines[0], None
    return (next((it for it in shapes if it.get("stroke") or _outlined(it)), line), next((it for it in shapes if is_filled(it)), None))


def is_band(item: dict, edge: dict | None, inner: dict | None) -> bool:
    """Whether a line joins the line round the shapes, as a line, rather than being part of what's
    inside it: where nothing is filled, any line; and where the shapes' line has an outline of its own,
    a line of its colour, or any outlined one that isn't the colour of their fill."""
    if not is_line(item) or edge is None:
        return False
    if inner is None:
        return True
    line, around = edge.get("stroke"), _outlined(edge)
    if is_line(edge) or not (line and around) or line.get("dash", "solid") not in ("solid", None) \
            or around.get("type", "outside") not in ("outside", "outside_gaps", "both", "both_filled"):
        return False

    def color(d):
        return str((d or {}).get("color", "")).lower()
    return color(item["stroke"]) == color(line) or (bool(_outlined(item)) and color(item["stroke"]) != color(inner.get("fill")))


def look_of(edge: dict | None, inner: dict | None) -> dict:
    """The fused shape's fill, line and outline: a line's outline is the line round it (a shape's
    too, where it has no line of its own)."""
    fill = inner["fill"] if inner else None
    if edge is None:
        return {"fill": fill, "stroke": None, "outline": None}
    line, outline = edge.get("stroke"), _outlined(edge)
    if is_line(edge) or (not line and outline and outline.get("type") not in ("inside", "inside_gaps")):
        return {"fill": fill, "stroke": _round(outline), "outline": None, **_kept_off(outline)}
    return {"fill": fill, "stroke": line, "outline": outline, **({"fill_reach": edge["fill_reach"]} if edge.get("fill_reach") else {})}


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
    if item.get("type") != "shape" or is_filled(item) or not item.get("stroke"):
        return False
    if item.get("geom") == "custom":
        return not any(c[0] == "Z" for sp in (item.get("path") or {}).get("subpaths", []) if sp.get("stroke", True)
                       for c in sp.get("cmds", []))
    return not encloses(item.get("geom", "rect"))


def _area(item: dict, width: float, to: Matrix) -> list:
    """What an object covers inside a fused edge `width` wide: skia paths, to be joined, in the
    coordinates `to` takes the page's to (it only moves, turns or flips)."""
    from .resolve import _contours, item_area, make_stroke
    stroke, half = item.get("stroke"), width / 2
    lines = []
    if is_line(item) or (stroke and (item.get("arrow_start") or item.get("arrow_end"))):
        # Its line (dashes as they're laid out) and heads as drawn, and half the edge's width more
        # all round, as its own outline goes
        prims = _bare(item)
        lines = _contours(prims, {"width": half}) if half > 0 else prims
        if is_line(item):
            return [a for p in lines for a in _painted(p, to)]
        lines = [p for p in lines if p.meta.get("role") in ("line-end", "outline")]
    out = [a for p in lines for a in _painted(p, to)]
    for path, even_odd in item_area(item) or []:
        path = path.transformed(to)
        out.append(_to_skia(path, even_odd))
        s = make_stroke(stroke)
        if s is None:
            outline = _outlined(item)
            grow = half if outline and outline.get("type") in _OUTSIDE else 0.0   # (its outline is outside its edge)
            s = Stroke(width=2 * grow, join="round") if grow else None
        elif half > 0:
            s = None   # the fused line runs where its own does, along its path
        if s is not None:
            out += _covered(path, s)
    return out


def _bare(item: dict) -> list:
    """A line alone as drawn, and its arrowheads. (One of no length with flat ends paints nothing: grown, it would.)"""
    from .resolve import Resolver
    prims = Resolver({}).resolve({**item, "outline": None, "fill": None, "text": None, "stroke": {**item["stroke"], "opacity": 1.0}}).prims

    def seen(p):
        box = p.path.bbox() if p.stroke is not None and p.fill is None and p.stroke.cap == "flat" else None
        return not box or max(box[2] - box[0], box[3] - box[1]) > TOUCH
    return [p for p in prims if seen(p)]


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
    return _simplified(_raw(path, even_odd))


def _simplified(p: pathops.Path) -> pathops.Path:
    """An area with no edges inside it. skia can lose its way among very short curves (a line drawn
    along an outline with some): then it's put together from its fine straight edges instead."""
    try:
        p.simplify(fix_winding=True)
        return p
    except pathops.PathOpsError:
        return _wound(p)


def _wound(p: pathops.Path) -> pathops.Path:
    rings = [r for r in _rings(from_skia(p).transformed(Matrix.scale(1.0 / SCALE))) if len(r) >= 3]
    return _raw(_traced(_by_winding(rings, p.fillType == pathops.FillType.EVEN_ODD)), True)


def _by_winding(rings: list, even_odd: bool = False):
    """What contours that may cross fill, as a polygon: every space between them that they go round."""
    edges = shapely.unary_union([shapely.LinearRing(r) for r in rings])
    faces = []
    for face in shapely.get_parts(shapely.polygonize(shapely.get_parts(edges))):
        x, y = face.representative_point().coords[0]
        turns = 0
        for ring in rings:
            for (x0, y0), (x1, y1) in zip(ring, ring[1:] + ring[:1]):
                if (y0 <= y) != (y1 <= y) and (x1 - x0) * (y - y0) / (y1 - y0) + x0 > x:
                    turns += 1 if y1 > y0 else -1
        if turns % 2 if even_odd else turns:
            faces.append(face)
    return shapely.unary_union(faces)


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
    def stroked(sub, simplify=_simplified):
        p = _raw(sub)
        p.stroke(s.width * SCALE, _CAPS.get(s.cap, pathops.LineCap.BUTT_CAP), _JOINS.get(s.join, pathops.LineJoin.ROUND_JOIN),
                 max(s.miter_limit, 1.0))
        p.convertConicsToQuads()   # (round ends and joins, which simplify can't take)
        return simplify(p)
    return [_checked(sub, s, stroked) if len(sub.segs) > 3 or _curved(sub) else stroked(sub) for sub in path.subpaths()]


def _checked(sub: Path, s: Stroke, stroked) -> pathops.Path:
    """What a line covers (stroked), held against shapely's idea of it. skia can miss by half a point
    beside a curve, at some widths, and among many short edges it can lose a hole, so an empty frame
    came out full; in fine straight edges it doesn't miss, nor put together from what it goes round."""
    ring, closed = _rings(sub)[0], sub.is_closed()
    if len(ring) < 2:
        return stroked(sub)
    line = shapely.LinearRing(ring) if closed and len(ring) > 2 else shapely.LineString(ring)
    want = line.simplify(2 * FINE).buffer(s.width / 2, quad_segs=16, cap_style=s.cap if s.cap in _CAPS else "flat",
                                          join_style={"miter": "mitre", "bevel": "bevel"}.get(s.join, "round"), mitre_limit=max(s.miter_limit, 1.0))
    edge = want.boundary.simplify(FINE)

    def right(p):
        return not shapely.hausdorff_distance(_polygon(p).boundary.simplify(2 * FINE), edge) > 10 * FINE
    p = stroked(sub)
    if right(p):
        return p
    straight = Path([("M", *ring[0]), *(("L", *at) for at in ring[1:]), *([("Z",)] if closed else [])])
    p = stroked(straight)
    return p if right(p) else stroked(straight, _wound)


def _bow(p: list) -> float:
    """How far a curve of four points is from straight, or so."""
    return max(math.hypot(a[0] - 2 * b[0] + c[0], a[1] - 2 * b[1] + c[1]) for a, b, c in zip(p, p[1:], p[2:]))


def _curved(path: Path) -> bool:
    """Whether any of it bows enough to see (not a short dash of a curve, as good as straight)."""
    ends = [seg[-2:] if len(seg) > 1 else None for seg in path.segs]
    return any(seg[0] == "C" and _bow([at, seg[1:3], seg[3:5], seg[5:7]]) > 0.05 for at, seg in zip(ends, path.segs[1:]))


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
            n = max(1, min(math.ceil(math.sqrt(0.75 * _bow(p) / FINE)), 200))
            out[-1] += [_bezier_point(p, k / n) for k in range(1, n + 1)]
    return out


def _polygon(p: pathops.Path):
    """A skia path's area as a shapely polygon, in points: its contours never cross, so one inside
    another is a hole, one inside that an island, and so on."""
    rings = [shapely.make_valid(Polygon(r)) for r in _rings(from_skia(p).transformed(Matrix.scale(1.0 / SCALE))) if len(r) >= 3]
    rings = [r if r.geom_type != "GeometryCollection" else shapely.unary_union([g for g in shapely.get_parts(r) if g.area > 0])
             for r in rings if r.area > 0]   # (an edge there and back again leaves a line beside the area)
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


def union(objects: list[list], line: float = 0.0, wide: float = 0.0) -> Path:
    """Several objects' areas (each a list of skia paths) as the outline round them all, in points:
    closed curves, holes included, with no edges left inside. line: how wide the line round it is,
    and wide: with its own outline. Two that meet in less than that (circles that just touch) keep
    their own outlines there: joined, the opening between them would be a slit across the line."""
    if not objects:
        return Path()
    each = [[(a, _polygon(a)) for a in areas] for areas in objects]
    pieces = [(a, p) for areas in each for a, p in areas if not p.is_empty]
    whose = [i for i, areas in enumerate(each) for _, p in areas if not p.is_empty]
    seams = _seams([shapely.unary_union([p for _, p in areas]) for areas in each], 2 * wide)
    pieces += [(_to_skia(_face_path(g), even_odd=True), g) for g in seams]
    whose += [-1 - i for i in range(len(seams))]
    if not pieces:
        return Path()
    # One wholly under another adds nothing (a dot inside a box)
    under: set[int] = set()
    shapes = [p for _, p in pieces]
    for i, j in zip(*shapely.STRtree(shapes).query(shapes, predicate="covered_by")):
        if i != j and int(j) not in under:
            under.add(int(i))
    pieces, whose = ([v for i, v in enumerate(of) if i not in under] for of in (pieces, whose))
    # Those that meet are joined together; the rest (most dots of a dotted line) stay as they are
    shapes = [p for _, p in pieces]
    parent = list(range(len(pieces)))

    def root(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i
    for i, j in zip(*shapely.STRtree(shapes).query(shapes, predicate="intersects")):
        if i < j and (whose[i] == whose[j] or min(whose[i], whose[j]) < 0 or line == 0 or _across(shapes[i].intersection(shapes[j])) > line):
            parent[root(int(j))] = root(int(i))
    together: dict[int, list] = {}
    for i, piece in enumerate(pieces):
        together.setdefault(root(i), []).append(piece)
    return Path([seg for run in together.values() for seg in _joined(run).segs])


def _across(area) -> float:
    """How far across the largest part of an area is."""
    return max((math.dist(g.bounds[:2], g.bounds[2:]) for g in shapely.get_parts(area)), default=0.0)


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
    return _traced(whole)


def _traced(area) -> Path:
    """A shapely area's outline, in its straight edges."""
    return Path([seg for face in shapely.get_parts(area) if face.geom_type == "Polygon" and face.area > 1e-6
                 for seg in _face_path(face).segs])


def _same_area(a, b, fine: float = FINE) -> bool:
    """Whether two areas are the same but for slivers along their edges, `fine` points wide or so."""
    return all(g.area <= 2 * fine * g.length + 1e-6 for g in shapely.get_parts(a.symmetric_difference(b)))


def _seams(each: list, least: float = 0.0) -> list:
    """The hairline gaps along edges where objects only just touch (a turned box against another, say),
    a little wider than they are, to be filled: those longer than `least`."""
    near = [p.buffer(TOUCH / 2, join_style="mitre", mitre_limit=2.0) for p in each]
    out = []
    for i, j in zip(*shapely.STRtree(near).query(near, predicate="intersects")):
        if i < j:
            for g in shapely.get_parts(near[i].intersection(near[j]).difference(each[i]).difference(each[j])):
                # (where their edges cross there's a speck of it too, but not a long one)
                if g.geom_type == "Polygon" and g.length > max(20 * TOUCH, 2 * least):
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
