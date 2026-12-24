"""Fused outlines: the lines, arrows and shapes of a group with `fuse` on, and the borders of its
pictures, drawn as one merged outline instead of overlapping (Pathfinder's Unite, live: the objects
stay as they are, and switching it off gives their own look back).

A fused group is drawn as other objects would be (parts): one freeform shape, or a few on top of
one another, where its lowest line or shape was, each shape's text over it, and what can't fuse
(pictures without a border, text boxes, scale bars, clipping masks...) as it is. Every writer and
the editor draw those, so they agree. Groups inside the group make no difference, fused or not
(members).

A picture with a border fuses as a shape with no fill of its own would (as_shape): its frame, or the
shape it's cropped to, with its border for a line and the outline round that for its outline. The
picture is drawn as it is, in its place, without its border, which is now part of the fused line. That
line goes over the topmost such picture (its `-over` part), as their borders did; what's filled stays
where the lowest object was, under the pictures, but where a filled shape or line lay over a picture,
which is filled over the pictures too (_on_pictures), so the fill never covers what showed of a picture.

Its look (look_from): the line of the top shape with one, and the fill of the top shape with one, or
those of the objects the group names (fuse_line, fuse_fill: ids). Only shapes with a fill are filled,
and lines, unless they join the line: an empty frame stays open. A line gives its own look only where
no shape has any, so one drawn over a box doesn't turn it its colour, or where the group names it.

A line meets the shapes in one of two ways (is_band). As an arrow does a filled box: it's part of what's
inside, filled as they are, with the line round it all. Or it joins their line, as a line (_banded): where
no shape has a fill, so there's no inside for it to be part of, and where the shapes' line has an outline
of its own and it's a line of that kind too, as the lines of a callout are to its frame. It takes their
line's colour, and any outline that has, and keeps its own width and dashes. Either way what's inside a
shape of it goes.

With the group's fuse_colors each line keeps its own colour (_layers). Only colours change: the outline
is where it was. A line meets a shape at the shape's edge, the shape's line or fill over it; where two
cross, the top one's over the other; and two that end at one point meet along the middle of their angle.

With fuse_dashes each stretch of the line round them keeps the dashes of the shape (or picture's border)
whose edge it runs along, laid out evenly from end to end of the stretch, solid where a line that joins it
as a line meets it (_stretches). The line is then drawn as an area, as _banded draws lines that join it,
with its outline round each dash as round the shape's own.

An area fill between lines that fuse counts as inside: the line runs round it, and it's drawn in its own
colour under that.

Where the edge runs: a shape's own path (the middle of its line), and round a line, its arrowheads
and a shape with an outline but no line, outside what they paint by half the fused line's width,
so a line keeps its thickness inside its outline. With no line round it, the area is what the
objects paint. skia-pathops traces and joins the areas, keeping curves; shapely checks the result
and closes hairline gaps where objects only just touch.

The corners where objects meet are sharp, or rounded by the group's `fuse_round`, a radius in points
measured along the middle of the line round it (rounded). A freeform on its own can have its inward
corners rounded so too (round_inward: its round_joins).

outline() is the edge of all of it, for what goes by where a fused group ends; permanent() the plain
objects it's drawn as, to take its place.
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

from .fillreach import _CAPS, _JOINS, from_skia, reach as reach_fill
from .geometry import DrawPath, Fill, Matrix, Path, Stroke, _bezier_point, frame_matrix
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
    """Whether an object's outline can fuse: a line, a shape that draws something (not a text box,
    nor an area fill, which takes its area from its lines), or a picture with a border."""
    if item.get("hidden"):
        return False
    if item.get("type") == "line":
        return bool(item.get("stroke")) and len(item.get("points") or []) >= 2
    if item.get("type") == "picture":
        return bool(item.get("frame")) and _border_width(item) > 0
    return item.get("type") == "shape" and not item.get("textbox") and item.get("geom") != "region" \
        and bool(item.get("frame")) and bool(item.get("fill") or item.get("stroke"))


def _border_width(item: dict) -> float:
    try:
        return float((item.get("border") or {}).get("width", 0) or 0)
    except (TypeError, ValueError):
        return 0.0


def as_shape(item: dict, edge: bool = False) -> dict:
    """What of an object fuses: a picture with a border as a shape with no fill of its own, of its frame
    or the shape it's cropped to, turned and flipped as it's drawn, its border for its line (flat ends
    and sharp corners unless it says otherwise) and the outline round that for its outline, as
    resolve.picture_border draws them; marked `picture`. Its border's `fade` stays out: the fused line is
    the group's, not the picture's. `edge`: the line round a picture and its title tabs (picture_edges),
    which has its border, marked so too. Anything else as it is."""
    if item.get("type") != "picture":
        return {**item, "picture": True} if edge or item.get("picture_edge") else item
    mask = item.get("mask") or {}
    border = {k: v for k, v in (item.get("border") or {}).items() if k != "fade"}
    out = {"id": item.get("id"), "type": "shape", "geom": mask.get("geom", "rect"), "frame": item["frame"],
           "rot": float(item.get("rot") or 0.0), "flip_h": bool(item.get("flip_h")), "flip_v": bool(item.get("flip_v")),
           "fill": None, "stroke": {"cap": "flat", "join": "miter", **border}, "picture": True,
           **({"even_odd": True} if mask.get("even_odd") else {}),   # (a crop shape with holes: _area)
           **{k: mask[k] for k in ("adj", "rounding", "path") if mask.get(k) is not None}}
    if item.get("outline"):
        out["outline"] = item["outline"]
    return out


def members(items: list[dict]) -> list[dict]:
    """The lines, shapes and bordered pictures among a group's objects that fuse, bottom to top, those
    in groups within it too (but not in clipping masks)."""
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
    fewer than two can fuse. With a bordered picture in it, the fused line (and fill over a picture)
    is an object of its own, id `<group>-over`, just over the topmost such picture, each picture drawn
    without its border; the editor's drawing of it (`fused`: canvas.js) leaves the pictures out."""
    items = group.get("items", []) if items is None else items
    fusing = members(items)
    if len(fusing) < 2:
        return items
    edges = picture_edges(items)
    shapes = [as_shape(it, it.get("id") in edges) for it in fusing]
    fills = [] if all(is_line(it) for it in shapes) else area_fills(items)
    areas = [_filled_area(it, context if context is not None else {m["id"]: m for m in fusing if m.get("id")}) for it in fills]
    fills = [it for it, a in zip(fills, areas) if a]
    one = fused(shapes, group.get("fuse_round"), [a for a in areas if a], group.get("fuse_line"), group.get("fuse_fill"),
                bool(group.get("fuse_colors")), bool(group.get("fuse_dashes")))
    if one is None:
        return items
    over = one.pop("over", None)
    if fills:   # its area fills go under its line, over the rest of what's inside
        at = one["items"].index(None)
        one["items"] = [p for p in one["items"][:at] if p] + [{**it} for it in fills] + [p for p in one["items"][at:] if p]
    gid, name = group.get("id"), group.get("name") or "Fused outline"
    if over is not None:   # (under the pictures, and over them: each one shape, or a group of them, or nothing)
        one, over = (_pieces(p) for p in (one["items"], over))
    if one is not None:
        one = _named(one, gid, name)
    if over is not None:
        over = _named(over, f"{gid}-over", name)
    inside = {id(m) for m in [*fusing, *fills]}
    top = next((m for m, s in zip(reversed(fusing), reversed(shapes)) if s.get("picture")), None)

    def rest(its):
        out = []
        for it in its:
            if id(it) in inside:
                if it.get("type") == "picture":   # (as it is, but its border, which the line over it has)
                    if not group.get("fused"):
                        out.append({k: v for k, v in it.items() if k not in ("border", "outline")})
                elif (it.get("text") or {}).get("paragraphs"):   # (its words, over the fused shape)
                    out.append({**it, "stroke": None, "fill": None, "outline": None, "arrow_start": None, "arrow_end": None})
                if it is top and over is not None:
                    out.append(over)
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
            if one is not None:
                out.append(one)
            placed = True
        out += rest([it])
    return out


def picture_edges(items: list[dict]) -> set:
    """The ids of the lines that go round a picture and its title tabs, among `items` (a frame with tabs'
    `edge` part, the picture its `base`, ui/js/tabs.js): each has the picture's border, and fuses as that
    would (as_shape), the fused line going over the picture."""
    out = set()
    for it in items:
        if it.get("type") != "group":
            continue
        kids = it.get("items", [])
        if it.get("tabs") is not None and not it.get("callout") and any(k.get("part") == "base" and k.get("type") == "picture" for k in kids):
            out |= {k.get("id") for k in kids if k.get("part") == "edge" and k.get("id")}
        out |= picture_edges(kids)
    return out


def _pieces(pieces: list) -> dict | None:
    """Pieces of a fused drawing as one shape, a group of them, or None for none."""
    pieces = [p for p in pieces if p]
    return None if not pieces else pieces[0] if len(pieces) == 1 else {"type": "group", "items": pieces}


def _named(one: dict, id_: str, name: str) -> dict:
    one = {"id": id_, "name": name, **one}
    for i, piece in enumerate(one.get("items", [])):
        piece.setdefault("id", f"{id_}-{i + 1}")
    return one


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


def outline(group: dict, context: dict | None = None) -> Path | None:
    """The edge of everything a fused group draws as one, on the page: closed curves (holes too), along
    the middle of its line, or round what its lines paint where they join that as lines. For what
    goes by where it ends, such as a connector's end on it. None if it draws nothing as one."""
    edges = picture_edges(group.get("items", []))
    fusing = [it for it in (as_shape(m, m.get("id") in edges) for m in members(group.get("items", []))) if _shows(it)]
    if not group.get("fuse") or len(members(group.get("items", []))) < 2 or not fusing:
        return None
    context = context if context is not None else {m["id"]: m for m in fusing if m.get("id")}
    fills = [] if all(is_line(it) for it in fusing) else [a for it in area_fills(group["items"]) for a in [_filled_area(it, context)] if a]
    edge, inner = look_from(fusing, *(next((it for it in fusing if group.get(k) and it.get("id") == group[k]), None) for k in ("fuse_line", "fuse_fill")))
    look, line = look_of(edge, inner), (edge or {}).get("stroke") or {}
    width = float((look.get("stroke") or {}).get("width", 0.0))
    each = [[p for d in _bare(it) for p in _painted(d, Matrix())] if is_band(it, edge, inner) else _area(it, width, Matrix()) for it in fusing + fills]
    wide = max(width, float(line.get("width", 0.0))) + 2 * float((look.get("outline") or {}).get("width", 0.0))
    path = _outline([a for a in each if a], _radius(group.get("fuse_round")), width, wide)
    return path if path.segs else None


def permanent(group: dict, context: dict | None = None) -> dict | None:
    """What a fused group is drawn as, as ordinary objects to take its place: one freeform, or a group
    of as few as make the same drawing (its fill, its lines, the shapes' texts, what couldn't fuse).
    A line it was attached to goes to the new outline (canvas.linkNow). None if it draws nothing as one.
    A bordered picture in it stays as it is drawn there: without its border, under the fused line."""
    gone = {m.get("id") for m in members(group.get("items", [])) if m.get("type") != "picture"}
    context = context if context is not None else {m["id"]: m for m in members(group.get("items", [])) if m.get("id")}
    out, ours = parts(group, context=context), (group.get("id"), f"{group.get('id')}-over")
    named = next((i for i in ours if _holds(out, i)), None)
    if not group.get("fuse") or named is None:
        return None

    def plain(items):
        for it in items:
            if it.get("id") in ours:   # (the fused shape, or the pieces it's drawn in; and what goes over its pictures)
                for p in it.get("items", [it]):
                    yield from plain([p]) if p.get("geom") == "region" else [
                        {**{k: v for k, v in p.items() if k not in ("id", "lines")}, "name": group.get("name", "") if p is it and it.get("id") == named else ""}]
            elif it.get("type") == "group" and it.get("fuse") is False:   # (what's left of a group in it)
                yield {**{k: v for k, v in it.items() if k not in _GROUP}, "items": list(plain(it["items"]))}
            elif it.get("geom") == "region" and gone & set((it.get("region") or {}).get("items", [])):
                yield _as_shape(it, context) or it
            elif it.get("type") == "shape" and not (it.get("stroke") or it.get("fill")):   # (a shape's text alone)
                yield {k: v for k, v in it.items() if k != "object_style"}
            else:
                yield it
    kept, whole = list(plain(out)), {k: v for k, v in group.items() if k not in (*_GROUP, "items", "pivot")}
    if len(kept) == 1:
        return {**{k: v for k, v in whole.items() if k not in ("type", "rot", "clip")}, **kept[0]}
    return {**whole, "items": kept}


# What a group says about its fused outline
_GROUP = ("fuse", "fuse_round", "fuse_line", "fuse_fill", "fuse_colors", "fuse_dashes")


def _holds(items: list[dict], id_) -> bool:
    return any(it.get("id") == id_ or (it.get("type") == "group" and _holds(it.get("items", []), id_)) for it in items)


def _as_shape(item: dict, context: dict) -> dict | None:
    """An area fill as an ordinary shape of the area it fills now, as drawn."""
    from .resolve import Resolver
    resolver = Resolver({})
    resolver.context = context
    r = resolver.resolve({**item, "outline": None})
    if not r.region or not r.prims:
        return None
    out = {k: v for k, v in item.items() if k not in ("region", "fill_reach")}
    return {**out, "geom": "custom", "frame": r.region["frame"], "path": custom_path(r.prims[0].path, r.region["frame"]),
            "fill": {**item["fill"], "even_odd": True}}


# What each key of an object changes in the fused shape (its name, text and links don't)
_LOOK = ("type", "geom", "adj", "rounding", "round_joins", "path", "frame", "rot", "flip_h", "flip_v", "points", "curve", "stroke", "fill",
         "fill_reach", "outline", "arrow_start", "arrow_end", "area", "picture", "even_odd")


def fused(fusing: list[dict], radius: float | None = None, areas: list[dict] = (), line: str | None = None,
          fill: str | None = None, colors: bool = False, dashes: bool = False) -> dict | None:
    """Lines and shapes (bottom to top) as one freeform shape, or a group of them where what's inside,
    the line round it and that line's own outline are areas of their own (_banded); the corners where
    they meet rounded by `radius` points (none: sharp). areas: the areas of area fills beside them,
    inside the outline too (then a group, with a None where they go). line, fill: the ids of the ones
    whose line and fill it has, else as look_from finds them. colors: each line in its own colour. dashes:
    each stretch of the line round them in the dashes of the shape it runs along (_stretches). None
    if nothing is left to draw. Kept while they stay the same: a page is laid out several times an export.
    With a picture among them (as_shape), always a group, with "over": what goes over the pictures."""
    gives = [[k for k, i in (("line", line), ("fill", fill)) if i and it.get("id") == i] for it in [*fusing, *areas]]
    key = json.dumps([{**{k: it[k] for k in _LOOK if it.get(k) is not None}, **({"gives": g} if g else {})}
                      for it, g in zip([*fusing, *areas], gives)], sort_keys=True)
    return copy.deepcopy(_fused(key, _radius(radius), bool(colors), bool(dashes)))


def _radius(r) -> float:
    ok = isinstance(r, (int, float)) and not isinstance(r, bool) and math.isfinite(r) and r > 0
    return min(float(r), MAX_ROUND) if ok else 0.0


@functools.lru_cache(maxsize=256)
def _fused(key: str, radius: float, colors: bool = False, dashes: bool = False) -> dict | None:
    fusing = json.loads(key)
    areas, fusing = [it for it in fusing if it.get("area")], [it for it in fusing if not it.get("area") and _shows(it)]
    if not fusing:
        return None
    given = {k: next((it for it in fusing if k in it.get("gives", [])), None) for k in ("line", "fill")}
    edge, inner = look_from(fusing, given["line"], given["fill"])
    # Along the sides of the shape whose look it has: as the group turns or flips, its gradient and
    # all of its outline go with it
    top = inner if inner is not None and inner["fill"].get("gradient") else edge or inner
    turn = {"rot": 0.0, "flip_h": False, "flip_v": False}
    if top.get("frame"):
        turn = {"rot": float(top.get("rot") or 0.0), "flip_h": bool(top.get("flip_h")), "flip_v": bool(top.get("flip_v"))}
    own = frame_matrix(top["frame"], **turn) if top.get("frame") else Matrix()
    back = own.inverse()

    def freeform(outline: Path, look: dict, filled: Path | None = None, box: tuple | None = None) -> dict | None:
        """A path as a shape; filled: the part of it the fill is in, if not all; box: its frame, if not
        round it (a gradient laid across all of the fill, though this is only some of it)."""
        box = box if box and outline.segs else outline.bbox()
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
    # Pictures (their borders) among them: what shows of them, and what's filled over them
    pics = _on_pictures(each) if any(it.get("picture") for it in joined) else None
    if pics is not None and radius > 0 and solid and filled is not outline:
        filled = _with_corners(filled, outline, each, solid)
    kept = _kept(each, bands, edge, look, outline, back) if dashes else None
    if bands or kept:
        # (inside the shapes, but not an area fill between them, a line goes, as any does)
        within = _outline([a for it, a in each if not it.get("area")], radius, width, wide) if areas else outline
        fills = _fills(each, filled, look, outline, colors, radius, back)
        return _banded(bands, edge, look, outline, filled, within, bool(areas), radius, back, freeform, fills, colors, pics, kept)
    fills = _fills(each, filled, look, outline, colors, radius, back)
    if pics is None and not areas and not fills:
        return freeform(outline, look, None if filled is outline or look.get("fill") is None else filled)
    # What's filled, the area fills over it (None), and over them the line round it all
    around, under = look.get("outline"), []
    if around and look.get("fill") and str(around.get("type", "outside")) in ("outside", "outside_gaps"):
        if not areas and filled is not outline:   # (in an empty shape it's on both sides of the line, as ever: under the fills)
            under, around = [_under(outline, look, filled, fills, freeform, pics)], None
        else:
            around = {**around, "type": str(around.get("type", "outside")).replace("outside", "outside_only")}
    paint = (fills or [(filled, look["fill"])]) if look.get("fill") else []
    line = freeform(outline, {"fill": None, "stroke": look.get("stroke"), "outline": around}) if look.get("stroke") or around else None
    if pics is not None:   # (the fill where the lowest of them was, but what's over a picture; over the pictures, the rest)
        below, above = _over_pictures(paint, pics[1])
        whole = outline.bbox()

        def filling(p, f):
            return freeform(p, {"fill": f, "stroke": None, "outline": None}, box=whole if f.get("gradient") else None)
        return {"type": "group", "items": [filling(p, f) for p, f in below] + ([None] if areas else []),
                "over": [p for p in [*under, *(filling(p, f) for p, f in above), line] if p]}
    pieces = under + [freeform(p, {"fill": f, "stroke": None, "outline": None}) for p, f in paint]
    if areas:
        pieces.append(None)
    if look.get("stroke") or around:
        pieces.append(line)
    return {"type": "group", "items": pieces}


def _outline(objects: list, radius: float, line: float = 0.0, wide: float = 0.0) -> Path:
    path = union(objects, line, wide)
    if radius > 0 and len(objects) > 1:
        path = rounded(path, [shapely.unary_union([_polygon(a) for a in areas]) for areas in objects], radius)
    return path


def _banded(bands: list[dict], edge: dict, look: dict, outline: Path, filled: Path, within: Path, areas: bool, radius: float,
            to: Matrix, freeform, fills: list | None = None, colors: bool = False, pics: tuple | None = None,
            kept: list | None = None) -> dict | None:
    """Lines that join a line round shapes, or one another, as lines: what they paint is one area, the
    fused line, with its own outline round that, and what's filled of the shapes under it. Inside the
    shapes (`within`) the lines go, as any do. Each is a freeform of its own: exact where lines meet
    at a shallow angle, where a line drawn round an area this narrow would end short and blunt. pics:
    with pictures among the shapes (_on_pictures), a group with what goes over them ("over"). kept: the
    line round the shapes in stretches of their own dashes (_stretches); bands may be none then."""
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
        if kept:
            return _kept_band(kept, line, by, kind, outline)
        if not dashed:
            return _covered(outline, replace(round_shapes, width=round_shapes.width + 2 * by))
        prims = [_undashed(dashed) if by > 0 and kind == "both_filled" else dashed]
        if by > 0:
            prims = _contours(prims, {"width": by}) + (_edge_band([(outline, True)], {"width": by}) if kind in ("inside", "outside_only") else [])
        return [a for p in prims for a in _painted(p, Matrix())]

    def painted(by: float) -> list:   # what each paints, `by` points wider all round (the shapes' line first)
        out = [round_them(by)] if round_shapes else []
        for it in bands:
            prims = _bare(it)
            own = [a for p in (_contours(prims, {"width": by}) if by > 0 else prims) for a in _painted(p, to)]
            out.append([b for a in own for b in [_less(a, cut) if cut else a] if b is not None])
        return out
    # (a corner's radius is along the middle of the line's outline: its two sides have the same centre)
    each = painted(0.0)
    core = _outline([a for a in each if a], radius + grow / 2 if radius > 0 else 0.0)
    paint = _paint(line)
    layers = [(core, paint, [float(s.get("width", 1.0)) for s in ([line] if round_shapes else []) + [it["stroke"] for it in bands]])]
    if colors and any(not _same_paint(_paint(it["stroke"]), paint) for it in bands):   # (each line under the shapes' own)
        own = [(_paint(it["stroke"]), a, float(it["stroke"].get("width", 1.0)), _ends(it, to))
               for it, a in zip(bands, each[1:] if round_shapes else each)]
        if round_shapes:
            own.append((paint, each[0], float(line.get("width", 1.0)), None))
        layers = _layers(own, core, radius)
    pieces, fill = [], look.get("fill") if filled.segs else None
    if fill and pics is None:
        pieces += [freeform(p, {"fill": f, "stroke": None, "outline": None}) for p, f in fills or [(filled, fill)]]
    if areas:
        pieces.append(None)
    rim, under = None, False
    if around:
        rim = _outline([a for a in painted(grow) if a], max(radius - grow / 2, 0.0))
        if kind.startswith(("inside", "outside_only")):   # (on one side of the shapes' edge only)
            beyond = _without(rim, outline)
            rim = beyond if kind.startswith("outside_only") else _without(rim, beyond)
        # Only outside a filled shape (Sides: Outside), it's under the fill
        under = bool(fill) and str(around.get("type", "outside")).startswith("outside")
        off = [core] if min(f["opacity"] for _, f, _ in layers) < 1 or float(around.get("opacity", 1.0)) < 1 else []
        if under and (any(float(f.get("opacity", 1.0)) < 1 or f.get("gradient") for _, f in fills or [(None, fill)]) or off):
            off.append(filled)
        if under and pics is not None:   # (over the pictures, kept off what's filled where none shows)
            off.append(_without(filled, pics[0]))
        for area in off:   # (nothing of it shows through what can be seen through)
            rim = _without(rim, area)
        rim = freeform(rim, {"fill": {"color": around.get("color", "#ffffff"), "opacity": float(around.get("opacity", 1.0))},
                             "stroke": None, "outline": None, "lines": [grow]})
        if pics is None:
            pieces.insert(0 if under else len(pieces), rim)
    lines = [freeform(p, {"fill": f, "stroke": None, "outline": None, "lines": [min(widths)]}) for p, f, widths in layers]
    if pics is not None:   # (the fill where the lowest of them was, but what's over a picture; over the pictures, the rest)
        below, above = _over_pictures((fills or [(filled, fill)]) if fill else [], pics[1])
        whole = outline.bbox()

        def filling(p, f):
            return freeform(p, {"fill": f, "stroke": None, "outline": None}, box=whole if f.get("gradient") else None)
        return {"type": "group", "items": [filling(p, f) for p, f in below] + ([None] if areas else []),
                "over": [p for p in [*([rim] if under else []), *(filling(p, f) for p, f in above), *([] if under else [rim]), *lines] if p]}
    pieces += lines
    if not areas:
        pieces = [p for p in pieces if p]
        if len(pieces) < 2:
            return pieces[0] if pieces else None
    return {"type": "group", "items": pieces}


# Each stretch in its own dashes (fuse_dashes) ----------------------------------------------------

_SOLID = ("solid", 1.0, True)
_STEP = 0.2       # points between the places along the outline asked whose edge they're on
_ON_EDGE = 0.08   # how far from an object's own edge the outline can run and still be on it (points)


def _dash_of(stroke: dict | None) -> tuple:
    """What a line's dashes are (dash, spacing, laid out evenly): all of them, as its width and ends
    are the fused line's."""
    s = stroke or {}
    dash = s.get("dash") or "solid"
    return _SOLID if dash == "solid" else (dash, float(s.get("dash_spacing", 1.0)), s.get("even_dashes", True) is not False)


def _kept(each: list, bands: list, edge: dict | None, look: dict, outline: Path, to: Matrix) -> list | None:
    """Keep each line's dashes: the line round the shapes in stretches, each in the dashes of the shape
    (or picture's border) whose edge it runs along (_stretches); None where that's all one, as it is
    without it (the line round them as ever)."""
    line = look.get("stroke") if edge is not None and edge.get("stroke") else None
    if not line or not outline.segs:
        return None
    owners = []
    for it, areas in each:
        if it.get("area") or is_line(it) or not it.get("stroke"):
            continue
        edge_of = shapely.unary_union([_polygon(a) for a in areas]).boundary
        if not edge_of.is_empty:
            owners.append((_dash_of(it["stroke"]), edge_of))
    if not owners or len({d for d, _ in owners} | {_dash_of(line)}) < 2:
        return None
    # (where a line that joins it as a line meets it, it's solid, under that line)
    cover = shapely.unary_union([_polygon(a) for it in bands for p in _bare(it) for a in _painted(p, to)]) if bands else None
    return _stretches(outline, owners, _dash_of(line), cover, float(line.get("width", 1.0)))


def _stretches(outline: Path, owners: list, base: tuple, cover, width: float) -> list | None:
    """Where along the outline each shape's dashes go: per closed curve of it, (its dashes._Sub, [(from,
    to, dash)] all the way round, in points along it from a place where the dashes change). owners:
    [(dash, its own edge)] bottom to top, edges as shapely lines in points; a stretch is the top one's
    of those it runs along, the line's own (base) along none. cover: where lines lie over it, solid
    there. None if it's all in the line's own dashes."""
    from .dashes import _Sub, _subpaths
    edges = [e for _, e in owners]
    out, differs = [], False
    for curve in outline.subpaths():
        for pieces, closed in _subpaths(curve):
            sub = _Sub(pieces, closed)
            if sub.length <= 1e-6:
                continue
            L = sub.length

            def whose(at: list) -> list:
                pts = shapely.points([sub.point(a % L) for a in at])
                far = [shapely.distance(e, pts) for e in edges]
                keys = []
                for k in range(len(at)):
                    d = [f[k] for f in far]
                    best = min(d)
                    keys.append(base if best > _ON_EDGE else owners[max(i for i, v in enumerate(d) if v <= best + 1e-3)][0])
                if cover is not None:
                    keys = [_SOLID if c else k for k, c in zip(keys, shapely.contains(cover, pts))]
                return keys
            n = max(16, math.ceil(L / _STEP))
            at = [L * k / n for k in range(n)]
            keys = whose(at)
            if len(set(keys)) == 1:
                out.append((sub, [(0.0, L, keys[0])]))
                differs = differs or keys[0] != base
                continue
            # Where it changes, found closely between two places either side
            cuts = []
            for k in range(n):
                j = (k + 1) % n
                if keys[k] == keys[j]:
                    continue
                lo, hi = at[k], at[j] if j else L
                for _ in range(14):
                    mid = (lo + hi) / 2
                    if whose([mid])[0] == keys[k]:
                        lo = mid
                    else:
                        hi = mid
                cuts.append(((lo + hi) / 2, keys[j]))
            runs = [(a, (cuts[(i + 1) % len(cuts)][0] if i + 1 < len(cuts) else cuts[0][0] + L), key) for i, (a, key) in enumerate(cuts)]
            # (a stretch shorter than the line is wide is where two meet: it goes with the one before)
            merged = []
            for a, b, key in runs:
                if merged and (b - a < width or key == merged[-1][2]):
                    merged[-1] = (merged[-1][0], b, merged[-1][2])
                else:
                    merged.append((a, b, key))
            if len(merged) > 1 and (merged[0][1] - merged[0][0] < width or merged[0][2] == merged[-1][2]):
                first = merged.pop(0)
                merged[-1] = (merged[-1][0], first[1] + L, merged[-1][2])
            if len(merged) == 1:
                merged = [(0.0, L, merged[0][2])]
            out.append((sub, merged))
            differs = differs or any(key != base for _, _, key in merged)
    return out if differs else None


def _kept_band(kept: list, line: dict, by: float, kind: str, outline: Path) -> list:
    """What the line round the shapes paints in stretches of their own dashes (_stretches), `by` points
    wider all round: each solid stretch as a line, corners and all, on into the first dash of the dashed
    ones either side by as far as that dash's end goes round (so a corner where they meet is whole), and
    the dashes laid out evenly along each dashed stretch, from end to end. Wider, round each dash as
    with_outline goes round a dashed line on an empty shape (its gaps filled only for an outline that
    runs on through them)."""
    from .resolve import _contours, _edge_band, even_dashes, make_stroke
    w = float(line.get("width", 1.0))
    solid = make_stroke({**line, "dash": "solid", "width": w + 2 * by})
    on = (w + 2 * by) / 2   # (how far a dash's end reaches past where it starts)
    out, dashed_any = [], False
    gaps = by > 0 and kind == "both_filled"   # (the outline runs on through the gaps: round the line whole)
    for sub, runs in kept:
        dashed = [(a, b, key) for a, b, key in runs if key != _SOLID]
        whole = Path()
        sub.emit(0.0, sub.length, whole)
        if not dashed or gaps:
            out += _covered(whole, solid)
            dashed_any = dashed_any or bool(dashed)
            continue
        dashed_any = True
        for a, b, key in runs:
            piece = Path()
            if key == _SOLID:
                sub.emit(a - on, b + on, piece)
                out += _covered(piece, replace(solid, cap="flat"))
                continue
            sub.emit(a, b, piece) if len(runs) > 1 else sub.emit(0.0, sub.length, piece)
            prims = [even_dashes(DrawPath(piece, stroke=make_stroke({**line, "dash": key[0], "dash_spacing": key[1], "even_dashes": key[2]})))]
            out += [x for p in (_contours(prims, {"width": by}) if by > 0 else prims) for x in _painted(p, Matrix())]
    if by > 0 and dashed_any and kind in ("inside", "outside_only"):
        out += [a for p in _edge_band([(outline, True)], {"width": by}) for a in _painted(p, Matrix())]
    return out


# Each line in its own colour -------------------------------------------------------------------


def _paint(line: dict) -> dict:
    """A line's colour as a fill."""
    return {"color": line.get("color", "#000000"), "opacity": float(line.get("opacity", 1.0)),
            **({"swatch": line["swatch"]} if line.get("swatch") is not None else {})}


def _same_paint(a: dict, b: dict) -> bool:
    return not a.get("gradient") and not b.get("gradient") and str(a.get("color", "")).lower() == str(b.get("color", "")).lower() \
        and float(a.get("opacity", 1.0)) == float(b.get("opacity", 1.0))


def _under(outline: Path, look: dict, filled: Path, fills: list, freeform, pics: tuple | None = None) -> dict | None:
    """The outline of the line round shapes that aren't all filled, to go under their fills; kept off
    any of them that can be seen through. pics: with pictures among them (_on_pictures), it goes over
    those: kept off what's filled where none shows, and off what shows of one, but round the line there
    and round what's filled over one."""
    from .resolve import _contours, make_stroke
    around, line = look["outline"], look["stroke"]
    clear = float(line.get("opacity", 1.0)) < 1 or float(around.get("opacity", 1.0)) < 1
    if pics is None and not clear and not any(_clear(f) for _, f in fills):   # (all of it, for the fills and then its line to go over)
        return freeform(outline, look, filled)
    drawn = DrawPath(outline, stroke=make_stroke(line))
    if pics is None:
        rim = union([_painted(p, Matrix()) for p in _contours([DrawPath(filled, fill=Fill("#000000")), drawn], around)])
        rim = _without(rim, filled)
    else:
        shows, over = pics

        def band(path=None):   # (round the line, or round an area)
            return union([_painted(p, Matrix()) for p in _contours([drawn if path is None else DrawPath(path, fill=Fill("#000000"))], around)])
        rims = [band(), _without(band(filled), shows), *([band(over)] if over.segs else [])]
        rim = _without(union([[_to_skia(r)] for r in rims if r.segs]), _without(filled, shows))
    if clear:
        rim = _without(rim, union([_painted(drawn, Matrix())]))
    return freeform(rim, {"fill": {"color": around.get("color", "#ffffff"), "opacity": float(around.get("opacity", 1.0))},
                          "stroke": None, "outline": None, "lines": [float(around.get("width", 1.0))]})


def _on_pictures(each: list) -> tuple[Path, Path]:
    """Where the pictures that fuse show, and what's filled over them, from the order of what's inside the
    outline ((object, its areas), bottom to top): (what shows of the pictures, under no filled shape or
    line that's part of the inside; the filled ones that lie over some of a picture, all of each, less
    what shows of a picture over them), each a Path in points (empty for none)."""
    shows, cover = None, []
    for it, a in each:
        if it.get("area") or not a:
            continue
        whole = functools.reduce(_plus, a)
        if it.get("picture"):
            shows = _plus(shows, whole)
        elif shows is not None and (is_line(it) or is_filled(it)):
            if _polygon(whole).intersection(_polygon(shows)).area > 1e-6:
                cover.append(whole)
            shows = _less(shows, whole)
    over = functools.reduce(_plus, cover) if cover else None
    if over is not None and shows is not None:
        over = _less(over, shows)
    return tuple(_back(p) if p is not None else Path() for p in (shows, over))


def _with_corners(filled: Path, outline: Path, each: list, solid: list) -> Path:
    """What's filled, with what Round joins added to the outline beside it: a picture has nothing to
    fill a corner with, so where a filled shape meets one, the shape's fill goes into it."""
    added = _without(outline, union([a for _, a in each]))
    if not added.segs:
        return filled
    near = shapely.unary_union([_polygon(a) for areas in solid for a in areas])
    kept = [sub for sub in added.subpaths() if len(r := _rings(sub)[0]) >= 3 and Polygon(r).distance(near) < 4 * FINE]
    return union([[_to_skia(filled)], [_to_skia(Path([s for sub in kept for s in sub.segs]))]]) if kept else filled


def _over_pictures(paint: list, over: Path) -> tuple[list, list]:
    """What's filled ([(path, fill)], bottom to top) in two: what goes under the pictures, where the
    lowest object was, and what goes over them (`over`: where filled shapes and lines lay over some of a
    picture, all of each). An opaque fill runs on under what's over the pictures, so no seam shows where
    they meet; one that can be seen through is cut off there, or it would show twice."""
    if not over.segs:
        return paint, []
    cut, below, above = _to_skia(over), [], []
    for path, f in paint:
        k = _to_skia(path)
        up = _both(k, cut)
        if up is None:
            below.append((path, f))
            continue
        above.append((_back(up), f))
        if not _clear(f):
            below.append((path, f))
        elif (left := _less(k, cut)) is not None:
            below.append((_back(left), f))
    return below, above


def _fills(each: list, filled: Path, look: dict, outline: Path, colors: bool, radius: float, to: Matrix) -> list | None:
    """What's filled, as [(path, fill)] from the bottom up, where the lines that are part of the shapes'
    inside keep their own colours: each line's part of it, under the shapes' own, which is whole. The
    shape's edge is where they meet. None where they have the shapes' colour anyway."""
    fill = look.get("fill")
    lines = [(it, a) for it, a in each if is_line(it) and not it.get("area")]
    if not colors or not fill or not filled.segs or all(_same_paint(_paint(it["stroke"]), fill) for it, _ in lines):
        return None
    shapes = [a for it, a in each if not is_line(it) and is_filled(it) and not it.get("area")]
    body = union(shapes)
    own = [(_paint(it["stroke"]), a, float(it["stroke"].get("width", 1.0)), _ends(it, to)) for it, a in lines]
    if body.segs:
        own.append((fill, [_to_skia(body)], 0.0, None))
    out = [(path, paint) for path, paint, _ in _layers(own, filled, radius)]
    if look.get("fill_reach") and look.get("stroke"):   # (to its line's inner or outer edge, as the whole of it would be)
        from .resolve import make_stroke
        line = [(outline, make_stroke(look["stroke"]))]
        out = [(_tidy(kept) if (kept := reach_fill([(path, True)], line, look["fill_reach"])) else path, paint) for path, paint in out]
    return [(p, f) for p, f in out if p.segs]


def _ends(item: dict, to: Matrix) -> list:
    """Where a line ends with no arrowhead: [(the point, the way the line sets off from it)]."""
    if item.get("type") != "line":
        return []
    from .resolve import centre_paths
    pts, width, out = _rings(centre_paths(item)[0][0].transformed(to))[0], float(item["stroke"].get("width", 1.0)), []
    for key, run in (("arrow_start", pts), ("arrow_end", pts[::-1])):
        far = next((p for p in run if math.dist(p, run[0]) >= width), run[-1])
        d = math.dist(far, run[0])
        if not item.get(key) and d > 1e-6:
            out.append((run[0], ((far[0] - run[0][0]) / d, (far[1] - run[0][1]) / d)))
    return out


def _clear(paint: dict) -> bool:
    """Whether what's under a colour or gradient shows through it."""
    return float(paint.get("opacity", 1.0)) < 1 or any(float(s.get("opacity", 1.0)) < 1 for s in (paint.get("gradient") or {}).get("stops", []))


def _layers(own: list, whole: Path, radius: float) -> list:
    """An area several objects make, each in its own colour: [(path, colour, widths)], from the bottom up.
    own: each object's (colour, the areas it paints, its line's width, _ends), bottom to top, the
    shapes' own last (its ends None): over the lines, so they stop at its edge. Those of one colour are
    one path where nothing of another goes between them. What runs on under a colour above shows no
    seam; under one that can be seen through, it's cut off there. whole: the area, corners rounded."""
    areas = [shapely.unary_union([_polygon(a) for a in it[1]]) for it in own]
    parts = [list(it[1]) for it in own]
    if radius > 0:
        # What rounding added to a corner goes to the lines there: the shapes keep their own edge. (Not
        # to one that only just reaches a corner between two shapes)
        # (cut out of the whole a hair wider, onto what they fill between, so no gap is left)
        full, near = _to_skia(whole), [a.buffer(4 * FINE) for a in areas]
        for face in shapely.get_parts(_polygon(full).difference(shapely.unary_union(areas)).buffer(-FINE).buffer(3 * FINE)):
            beside = [face.boundary.intersection(a).length for a in near]
            lines = max((b for b, it in zip(beside, own) if it[3] is not None), default=0.0)
            lines = lines if lines >= max(beside) / 3 else 0.0
            added = _common(full, face)
            for i, (b, it) in enumerate(zip(beside, own)):
                if added is not None and b > 0 and (it[3] is not None and b >= lines / 2 if lines > 0 else it[3] is None):
                    parts[i].append(added)
                    areas[i] = areas[i].union(_polygon(added))

    def cut_off(i, area):
        parts[i] = [b for a in parts[i] for b in [_less(a, _to_skia(_traced(area)))] if b is not None]
        areas[i] = areas[i].difference(area)
    # A line that ends on another as wide, or wider, stops at its edge. Two as wide as each other that end
    # at one point meet along the middle of their angle. (Where they cross, or one ends in an arrowhead,
    # the top one is over the other)
    for j, (paint, _, wide, ends) in enumerate(own):
        for i, (under, _, w, starts) in enumerate(own[:j]):
            if not ends or starts is None or wide > 1.1 * w or _same_paint(paint, under):
                continue
            both = [g for g in shapely.get_parts(areas[i].intersection(areas[j])) if g.area > 1e-9]
            for q, v in ends if both else []:
                here = shapely.unary_union([g for g in both if g.distance(Point(q)) < wide / 2])
                if here.is_empty:
                    continue
                here = shapely.unary_union([g for g in both if g.distance(here) < TOUCH])
                p, u = next(((p, u) for p, u in starts if math.dist(p, q) <= wide / 2), (None, None))
                if p and w <= 1.1 * wide and math.dist(u, v) > 0.2:
                    at = Point((p[0] + q[0]) / 2, (p[1] + q[1]) / 2)
                    rest, here = here, here.intersection(_half(at, (u[0] - v[0], u[1] - v[1]), 2 * at.hausdorff_distance(here) + 1))
                    if _clear(paint) or _clear(under):
                        cut_off(i, rest.difference(here))
                elif not p and not areas[i].contains(Point(q)):
                    continue
                cut_off(j, here)
    layers: list[list] = []   # [colour, objects, their area, widths]
    for (paint, _, width, _), mine, area in zip(own, parts, areas):
        if not mine:
            continue
        for k in reversed(range(len(layers))):
            if _same_paint(layers[k][0], paint):
                layers[k][1].append(mine)
                layers[k][2] = layers[k][2].union(area)
                layers[k][3].append(width)
                break
            if layers[k][2].intersection(area).area > 1e-6:
                layers.append([paint, [mine], area, [width]])
                break
        else:
            layers.append([paint, [mine], area, [width]])
    out = []
    for k, (paint, objects, area, widths) in enumerate(layers):
        path = union(objects)
        for above in layers[k + 1:]:
            if (_clear(paint) or _clear(above[0])) and above[2].intersection(area).area > 1e-6:
                path = _without(path, union(above[1]))
        if path.segs:
            out.append((path, paint, widths))
    return out


def _half(at: Point, way: tuple, far: float) -> Polygon:
    """The half of the page on the side of a point a direction goes, as far as `far`."""
    d = math.hypot(*way)
    (x, y), (u, v) = at.coords[0], (way[0] / d, way[1] / d)
    corners = ((-v, u), (u - v, v + u), (u + v, v - u), (v, -u))
    return Polygon([(x + far * a, y + far * b) for a, b in corners])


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


def _common(a: pathops.Path, area) -> pathops.Path | None:
    """What an area has of a polygon, with its own curves; None if nothing."""
    want = _polygon(a).intersection(area)
    if want.area <= 1e-6:
        return None
    try:
        out = pathops.op(a, _to_skia(_traced(area)), pathops.PathOp.INTERSECTION)
        if _same_area(_polygon(out), want):
            return out
    except (pathops.PathOpsError, ValueError):
        pass
    return _to_skia(_traced(want))


def _plus(a: pathops.Path | None, b: pathops.Path) -> pathops.Path:
    """Two areas as one (a None: the other)."""
    if a is None:
        return b
    want = _polygon(a).union(_polygon(b))
    try:
        out = pathops.op(a, b, pathops.PathOp.UNION)
        if _same_area(_polygon(out), want):
            return out
    except (pathops.PathOpsError, ValueError):
        pass
    return _to_skia(_traced(want))


def _both(a: pathops.Path, b: pathops.Path) -> pathops.Path | None:
    """Where two areas overlap, with their own curves; None if nowhere."""
    want = _polygon(a).intersection(_polygon(b))
    if want.area <= 1e-6:
        return None
    try:
        out = pathops.op(a, b, pathops.PathOp.INTERSECTION)
        if _same_area(_polygon(out), want):
            return out
    except (pathops.PathOpsError, ValueError):
        pass
    return _to_skia(_traced(want))


def _back(a: pathops.Path) -> Path:
    """A skia area as a path in points."""
    return _tidy(from_skia(a).transformed(Matrix.scale(1.0 / SCALE)))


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


def look_from(fusing: list[dict], line: dict | None = None, fill: dict | None = None) -> tuple[dict | None, dict | None]:
    """The objects whose look the fused shape has: (the one whose line goes round it, the one whose
    fill is in it). The top shape's that has each; a line's colour never fills a shape, and its
    outline goes round them only where no shape has a line. With no shapes, the top line's, or the
    top one's with an outline. line, fill: the ones asked for instead, if they have one to give
    (gives_line, gives_fill): one that would give it anyway changes nothing. A line asked for gives
    its line, outline and all, as if it were a shape's."""
    shapes = [it for it in reversed(fusing) if not is_line(it)]
    lines = [it for it in reversed(fusing) if is_line(it)]
    outlined = next((it for it in lines if _outlined(it)), None)
    if not shapes:
        return (line if line and gives_line(line) else outlined or lines[0]), None
    own = next((it for it in shapes if it.get("stroke") or _outlined(it)), None)
    edge, inner = own or outlined, next((it for it in shapes if is_filled(it)), None)
    if fill and gives_fill(fill):
        inner = fill
    if line and gives_line(line):
        edge = line
        if is_line(line) and (own or not _outlined(line)):
            side = own or inner or shapes[0]   # (whose sides it's drawn along, as it turns and flips)
            edge = {"type": "shape", "geom": "rect", **{k: side[k] for k in ("frame", "rot", "flip_h", "flip_v") if k in side},
                    "stroke": line["stroke"], "outline": _outlined(line)}
    return edge, inner


def gives_line(item: dict) -> bool:
    """Whether an object has a line to go round the others: its own, or an outline."""
    return bool(item.get("stroke")) or bool(_outlined(item))


def gives_fill(item: dict) -> bool:
    """Whether an object has a fill to give the others: a shape's (a line's colour is its line's)."""
    return is_filled(item) and not is_line(item)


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
    if item.get("type") != "shape" or is_filled(item) or not item.get("stroke") or item.get("picture"):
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
    # (a picture's crop shape with holes: as_shape)
    for path, even_odd in item_area({**item, "fill": {"even_odd": True}} if item.get("even_odd") else item) or []:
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


def covered(prims: list, clip: list = ()) -> Path | None:
    """The area some drawn paths paint together, inside each of some clips ((path, even_odd)); None if it's nothing,
    or can't be had."""
    try:
        area = pathops.Path()
        for p in prims:
            for a in _painted(p, Matrix()):
                area = pathops.op(area, a, pathops.PathOp.UNION)
        for path, even_odd in clip:
            area = pathops.op(area, _to_skia(path, even_odd), pathops.PathOp.INTERSECTION)
    except (pathops.PathOpsError, ValueError):
        return None
    out = _tidy(from_skia(area).transformed(Matrix.scale(1.0 / SCALE)))
    return out if out.segs else None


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
                if shapely.get_num_geometries(left) == shapely.get_num_geometries(c.area) and left.area >= c.area.area / 2:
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


def round_inward(path: Path, r: float | None, even_odd: bool = False) -> Path:
    """A freeform's path with every corner that turns inwards rounded, by the radius and arcs of a
    fused outline's (rounded). Its other corners and curves stay, and so do lines that don't close. One
    that crosses itself, or another, counts as the outline of what it fills."""
    radius = _radius(r)
    return Path(_round_inward(tuple(path.segs), radius, even_odd)) if radius else path


@functools.lru_cache(maxsize=256)
def _round_inward(segs: tuple, radius: float, even_odd: bool) -> list:
    subs = Path(segs).subpaths()
    traced = [_rings(s)[0] for s in subs]
    closed = [i for i, s in enumerate(subs) if len(traced[i]) >= 4 and (s.is_closed() or math.dist(traced[i][0], traced[i][-1]) < 1e-6)]
    if not closed:
        return list(segs)
    lines = [shapely.LinearRing(traced[i]) for i in closed]
    crossed = not all(l.is_simple for l in lines) or any(
        i < j and not lines[i].touches(lines[j]) for i, j in zip(*shapely.STRtree(lines).query(lines, predicate="intersects")))
    edges, rest = Path([seg for i in closed for seg in _closed_up(subs[i]).segs]), [s for i, s in enumerate(subs) if i not in closed]
    if crossed:
        edges = _tidy(from_skia(_to_skia(edges, even_odd)).transformed(Matrix.scale(1.0 / SCALE)))
    elif not even_odd and len(closed) > 1:
        # One inside another that goes the same way round isn't a hole: it's no edge of what's filled
        areas = [Polygon(l) for l in lines]
        turn = [1 if l.is_ccw else -1 for l in lines]
        round_ = [[j for j, b in enumerate(areas) if j != i and b.area > a.area and b.contains(a.representative_point())]
                  for i, a in enumerate(areas)]
        sides = [sum(turn[j] for j in out) for out in round_]
        edge = [bool(s) != bool(s + t) for s, t in zip(sides, turn)]
        rest += [subs[i] for i, e in zip(closed, edge) if not e]
        edges = Path([seg for i, e in zip(closed, edge) if e for seg in _closed_up(subs[i]).segs])
    out = rounded(edges, [], radius) if edges.segs else edges
    return [*out.segs, *(seg for s in rest for seg in s.segs)]


def _closed_up(sub: Path) -> Path:
    return sub if sub.is_closed() else Path([*sub.segs, ("Z",)])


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
        if self.area.geom_type != "Polygon":   # (a contour never crosses itself, but may touch itself: all it goes round)
            self.area = shapely.unary_union([g for g in shapely.get_parts(self.area) if g.geom_type in ("Polygon", "MultiPolygon")])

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
