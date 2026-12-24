"""Turn document items into drawing primitives in page coordinates.

Every writer (PDF, SVG, PNG/TIFF) and the editor preview draw these primitives, so all
outputs share one geometry and one text layout.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field, replace

from fontTools.pens.basePen import BasePen

from . import dashes, presets
from .fonts import FontIndex
from .geometry import (DrawPath, Fill, Matrix, Path, Stroke, arrowhead, dash_array, flatten, frame_matrix, head_outline,
                       line_end_inside, make_gradient, round_shape_paths, sample_path, smooth_path)
from .fillreach import reach as reach_fill
from .textlayout import GlyphRun, TextLayout, layout_text


@dataclass
class DrawText:
    runs: list[GlyphRun]
    matrix: Matrix            # frame-local coordinates -> page
    meta: dict = field(default_factory=dict)

    def bbox(self) -> tuple[float, float, float, float] | None:
        pts = []
        for r in self.runs:
            top, bottom = r.y - r.face.ascent * r.size, r.y + r.face.descent * r.size
            for x, y in ((r.x, top), (r.x + r.width, top), (r.x, bottom), (r.x + r.width, bottom)):
                pts.append(self.matrix.apply(x, y))
        if not pts:
            return None
        xs, ys = [p[0] for p in pts], [p[1] for p in pts]
        return (min(xs), min(ys), max(xs), max(ys))


@dataclass
class DrawPicture:
    asset_id: str
    page_index: int
    src_size: tuple[float, float]               # displayed size of the source page/image, points
    crop: tuple[float, float, float, float]     # visible source box x0, y0, x1, y1 (points, top-left origin)
    matrix: Matrix                              # source coordinates -> page
    opacity: float = 1.0
    source: str = "auto"                        # which variant to export from: auto | pdf | svg | png
    meta: dict = field(default_factory=dict)

    def corners(self) -> list[tuple[float, float]]:
        x0, y0, x1, y1 = self.crop
        return [self.matrix.apply(x, y) for x, y in ((x0, y0), (x1, y0), (x1, y1), (x0, y1))]

    def bbox(self) -> tuple[float, float, float, float]:
        c = self.corners()
        xs, ys = [p[0] for p in c], [p[1] for p in c]
        return (min(xs), min(ys), max(xs), max(ys))

    @property
    def scale(self) -> float:
        return self.matrix.scale_factor


@dataclass
class Resolved:
    item_id: str
    prims: list = field(default_factory=list)
    bbox: tuple[float, float, float, float] | None = None
    autofit_frame: list[float] | None = None    # frame an auto-fitted text box should take
    warnings: list[str] = field(default_factory=list)
    region: dict | None = None                  # an area fill's area now: {seed, at, frame, path}
    handles: list | None = None                 # a scale bar's text gap handle, in frame coordinates
    label_gap: float | None = None              # a scale bar's gap between its bar and its letters
    label_w: float | None = None                # a scale bar's label beside it: its letters' width
    text_box: list | None = None                # a bracket's label's box, in frame coordinates
    words: list | None = None                   # a shape's letters: how far in from its frame's left, top, right and bottom they start
    text_off: list | None = None                # a shape's words: how far (right, down, as they read) from where the line box would put them
    fused: dict | None = None                   # a fused group's merged shape, as drawn (fuse.py)
    fused_over: dict | None = None              # and what of it goes over its bordered pictures (fuse.parts' "-over")


def union_bbox(boxes):
    boxes = [b for b in boxes if b is not None]
    if not boxes:
        return None
    return (min(b[0] for b in boxes), min(b[1] for b in boxes),
            max(b[2] for b in boxes), max(b[3] for b in boxes))


@dataclass
class DrawGroup:
    """Primitives composited together, then faded as one (so overlaps don't darken). A clipped
    group is drawn only inside its clip paths (path, even_odd), each inside the one before. A
    group with a matrix (a symbol's copy) draws its parts and clip through it: lines, text and
    fills all scale with it."""

    prims: list
    opacity: float = 1.0
    meta: dict = field(default_factory=dict)
    clip: list = field(default_factory=list)
    matrix: Matrix | None = None

    def bbox(self):
        bb = union_bbox(p.bbox() for p in self.prims)
        if bb is None or self.matrix is None:
            return bb
        pts = [self.matrix.apply(x, y) for x, y in ((bb[0], bb[1]), (bb[2], bb[1]), (bb[2], bb[3]), (bb[0], bb[3]))]
        return (min(p[0] for p in pts), min(p[1] for p in pts), max(p[0] for p in pts), max(p[1] for p in pts))


def _faded(out: list, spec: dict, clip: list | None = None) -> list:
    """Outline contours with the outline's transparency (and a clip) applied to them as one, so
    the outline of a line and of its head don't double up."""
    opacity = float(spec.get("opacity", 1.0))
    if out and (opacity < 1.0 or clip):
        return [DrawGroup(out, opacity, meta={"role": "outline"}, clip=clip or [])]
    return out


def _contours(prims: list, spec: dict | None) -> list:
    """A contour of `spec["width"]` points in another colour around everything an item draws
    (lines, arrowheads, fills), to sit underneath it."""
    if not spec:
        return []
    t = float(spec.get("width", 1.0))
    if t <= 0:
        return []
    color = spec.get("color", "#ffffff")
    out = []
    for p in prims:
        if not isinstance(p, DrawPath):
            continue
        if p.stroke is not None:
            s = p.stroke
            path, dash = p.path, s.dash
            laid_out = p.meta.get("dashes")
            if laid_out:
                # The same dashes; flat ends don't grow with the width, so lengthen each by t
                layout, extend = laid_out
                path = layout.path(extend + (t if s.cap == "flat" else 0.0))
            elif s.cap == "flat" and not path.is_closed():
                # Flat ends don't grow with the width: continue the line by t at each end and
                # lengthen each dash by t either side (the gaps shrink to match)
                path = path.extended(t, t)
                if dash:
                    dash = [d + 2 * t if i % 2 == 0 else max(d - 2 * t, 0.0) for i, d in enumerate(dash)]
            out.append(DrawPath(path, stroke=Stroke(color=color, width=s.width + 2 * t, dash=dash, cap=s.cap,
                                                    join=s.join, miter_limit=s.miter_limit),
                                meta={"role": "outline"}))
        if p.fill is not None:
            out.append(DrawPath(p.path, stroke=Stroke(color=color, width=2 * t, cap="round", join="round"),
                                fill=Fill(color=color, even_odd=p.fill.even_odd), meta={"role": "outline"}))
    return out


def _dashed(prim) -> bool:
    return isinstance(prim, DrawPath) and prim.stroke is not None and bool(prim.stroke.dash or prim.meta.get("dashes"))


def with_outline(prims: list, spec: dict | None, interior: list | None = None) -> list:
    """An item's drawing with its outline (_contours) where the outline's type puts it:

    - "outside" (the default): underneath everything, so a filled shape's outline shows only
      outside it, and runs through the gaps of a dashed line along the fill's edge;
    - "both": around the line on both sides, between each fill and its line, so it shows inside
      a filled shape too, and only round the dashes of a dashed line;
    - "outside_gaps": underneath, like "outside", but leaving the gaps of a dashed line empty
      (no band along the fill's edge);
    - "both_filled": round the whole line on both sides, running on through a dashed line's
      gaps (the line drawn whole, outlined, between the fill and the dashes);
    - "inside", "inside_gaps": like "outside" and "outside_gaps" turned inwards: kept to the
      shape's area (clipped), over the fill and under the line, with a band just inside the
      area's edge that runs through a dashed line's gaps ("inside" only);
    - "outside_only", "outside_only_gaps": "outside" and "outside_gaps", but kept off the area
      of a shape with no fill too, where the others show on both sides of the line;
    - "left", "left_gaps", "right", "right_gaps": one side of a line, left or right as it goes
      from its start to its end: "both_filled" and "both" kept to that side (for lines and
      curves with no inside, though any line has its sides).

    `interior` is the area an outline can keep inside or outside of, [(path, even_odd)]: the
    filled area, or the area an unfilled shape's own closed line goes round. Without one (a
    line) the inside and outside-only types go round both sides, keeping their gaps choice.
    A shape with no line has its outside to outline, a band just inside its edge with
    "inside", or with "both" and "both_filled" a band along its edge, half each side."""
    if not spec or float(spec.get("width", 1.0)) <= 0:
        return prims
    kind = spec.get("type", "outside")
    body = {id(p) for p in prims if isinstance(p, DrawPath) and p.fill is not None and p.meta.get("role") == "body"}
    strokes = {id(p) for p in prims if isinstance(p, DrawPath) and p.stroke is not None}
    dashed = any(_dashed(p) for p in prims if id(p) in strokes)
    if kind in ("inside", "inside_gaps", "outside_only", "outside_only_gaps") and not interior:
        kind = "both" if kind.endswith("_gaps") else "both_filled"
    # One side of the line: Both sides, kept to that side
    side = []
    if kind in ("left", "left_gaps", "right", "right_gaps"):
        side = _side_clip(prims, spec, left=kind.startswith("left"))
        kind = "both" if kind.endswith("_gaps") else "both_filled"
    # Lines and arrowheads that can be seen through would show the outline under them: every
    # part of the outline is kept off what they paint
    marks = _see_through_clip([p for p in prims if id(p) not in body], prims, spec)

    def fade(contours, clip=None):
        return _faded(contours, spec, (clip or []) + side + marks)
    if not strokes and body and interior and kind in ("both", "both_filled"):
        # No line: a band along the fill's edge, half outside it and half over it
        return prims + fade(_edge_band(interior, spec))
    if kind in ("outside_only", "outside_only_gaps"):
        if body:   # the fill hides the inside already
            kind = kind.replace("_only", "")
        else:
            band = _edge_band(interior, spec) if kind == "outside_only" or not dashed else []
            return fade(band + _contours(prims, spec), _outside_clip(interior, prims, spec)) + prims
    if kind in ("inside", "inside_gaps"):
        # Like Both sides (each line drawn over its outline, which goes over the fill before it),
        # kept inside the area, with the band along the area's edge under the first line
        band = _edge_band(interior, spec) if kind == "inside" or not dashed else []
        clip = _inside_clip(interior)
        out, run = [], []
        for p in prims + [None]:
            if p is not None and id(p) not in body:
                run.append(p)
                continue
            if run or (p is None and band):
                out += fade(band + _contours(run, spec), clip) + run
                band, run = [], []
            if p is not None:
                out.append(p)
        return out
    if strokes and (kind == "both_filled" or (kind == "both" and body)):
        # Each line with its arrowheads drawn over their outline, which goes over the fill drawn
        # before them; a line's open head comes after it, so its outline must not cut the line
        whole = _undashed if kind == "both_filled" else (lambda p: p)
        out, run = [], []
        for p in prims + [None]:
            if p is not None and id(p) not in body:
                run.append(p)
                continue
            if run:
                out += fade(_contours([whole(q) if id(q) in strokes else q for q in run], spec)) + run
                run = []
            if p is not None:
                out.append(p)
        return out
    parts = [p for p in prims if id(p) not in body] if kind == "outside_gaps" and dashed else prims
    if body and interior and any(_see_through(p.fill) for p in prims if id(p) in body):
        # A fill that can be seen through would show the outline underneath it: keep it off
        # the fill's area (an opaque fill hides it already, and is drawn as it always was)
        return fade(_contours(parts, spec), _outside_clip(interior, prims, spec)) + prims
    return fade(_contours(parts, spec)) + prims


def fade_together(prims: list) -> list:
    """A see-through line and its arrowheads, side by side, drawn opaque in one group that fades
    as a whole, so they don't double up where the line runs into its head (as PowerPoint draws
    them). Outlines and fills are left as they are."""
    def opacity(p):
        if not isinstance(p, DrawPath) or p.meta.get("role") in ("outline", "body"):
            return None
        if p.stroke is not None and p.stroke.opacity < 1.0:
            return p.stroke.opacity
        if p.fill is not None and p.fill.gradient is None and p.fill.opacity < 1.0:
            return p.fill.opacity
        return None

    def opaque(p):
        return DrawPath(p.path, stroke=replace(p.stroke, opacity=1.0) if p.stroke else None,
                        fill=replace(p.fill, opacity=1.0) if p.fill else None, meta=p.meta)
    out, run = [], []

    def flush():
        if len(run) > 1:
            out.append(DrawGroup([opaque(p) for p in run], opacity(run[0]), meta={"role": "faded together"}))
        else:
            out.extend(run)
        run.clear()
    for p in prims:
        op = opacity(p)
        if op is None or (run and abs(opacity(run[0]) - op) > 1e-9):
            flush()
        if op is None:
            out.append(p)
        else:
            run.append(p)
    flush()
    return out


def _see_through(fill) -> bool:
    return fill.opacity < 1.0 or (fill.gradient is not None and fill.gradient.has_alpha)


def _edge_band(interior: list, spec: dict) -> list:
    """The area's edge drawn twice the outline's width, so a clip leaves a band of the
    outline's width along it, inside or outside."""
    stroke = Stroke(color=spec.get("color", "#ffffff"), width=2 * float(spec.get("width", 1.0)), cap="round", join="round")
    return [DrawPath(path, stroke=stroke, meta={"role": "outline"}) for path, _even_odd in interior]


def _side_clip(prims: list, spec: dict, left: bool) -> list:
    """A clip to one side of an item's lines, left or right as each goes from its start to its
    end as seen on the page (y down): each line drawn whole, carried on past its ends so its
    arrowheads keep to that side too, and widened on that side only (shapely)."""
    import shapely
    from shapely.geometry import LineString
    from .regions import _path
    lines = [_undashed(p) for p in prims if isinstance(p, DrawPath) and p.stroke is not None
             and p.meta.get("role") not in ("line-end", "outline", "body")]
    if not lines:
        return []
    # Far enough for the outline round the widest arrowhead (five times its line's width)
    reach = 2 * float(spec.get("width", 1.0)) + 6 * max(p.stroke.width for p in lines) + 10.0
    sides = []
    for p in lines:
        for pts in flatten(p.path):
            pts = [q for i, q in enumerate(pts) if i == 0 or math.dist(q, pts[i - 1]) > 1e-6]
            if len(pts) < 2:
                continue
            if math.dist(pts[0], pts[-1]) > 1e-6:
                ends = []
                for a, b in ((pts[0], pts[1]), (pts[-1], pts[-2])):
                    d = math.dist(a, b)
                    ends.append((a[0] + (a[0] - b[0]) / d * reach, a[1] + (a[1] - b[1]) / d * reach))
                pts = [ends[0], *pts, ends[1]]
            # (shapely's left is y up; on the page, y down, the line's left is its right)
            sides.append(LineString(pts).buffer(-reach if left else reach, single_sided=True))
    area = shapely.unary_union(sides) if sides else None
    out = Path()
    for face in shapely.get_parts(area) if area is not None else []:
        if face.geom_type == "Polygon" and face.area > 1e-9:
            out.segs += _path(face).segs
    return [(out, False)] if out.segs else []


def _inside_clip(interior: list) -> list:
    """A clip to the area: its own path, or for an area of several paths (a cube's faces)
    their union with straight edges."""
    if len(interior) == 1:
        return [interior[0]]
    from .regions import union_path
    return [(union_path(interior), True)]


def _outside_clip(interior: list, prims: list, spec: dict) -> list:
    """A clip to everything but the area."""
    return [_cut_out(_inside_clip(interior)[0][0], prims, spec)]


def _see_through_clip(marks: list, prims: list, spec: dict) -> list:
    """A clip to everything but the see-through lines and arrowheads among marks."""
    marks = [p for p in marks if isinstance(p, DrawPath) and ((p.stroke is not None and p.stroke.opacity < 1.0)
                                                             or (p.fill is not None and _see_through(p.fill)))]
    if not marks:
        return []
    from .regions import painted_path
    return [_cut_out(painted_path(marks), prims, spec)]


def _cut_out(area: Path, prims: list, spec: dict) -> tuple:
    """A clip to everything but an area: a box round all of it with the area cut out (even-odd)."""
    box = union_bbox([area.bbox(), *(p.bbox() for p in prims)])
    pad = 2 * float(spec.get("width", 1.0)) + max((p.stroke.width for p in prims
                                                    if isinstance(p, DrawPath) and p.stroke is not None), default=0.0) + 10.0
    x0, y0, x1, y1 = box[0] - pad, box[1] - pad, box[2] + pad, box[3] + pad
    frame = Path().move_to(x0, y0).line_to(x1, y0).line_to(x1, y1).line_to(x0, y1).close()
    return (Path(frame.segs + area.segs), True)


def shape_interior(geom: str, shape_paths: list, m: Matrix, fill, stroke) -> list | None:
    """The area a shape's outline can keep inside or outside of (with_outline): its filled
    area, or with no fill, the area its own line goes all the way round (None if it has none:
    presets.encloses, or for a freeform a closed line)."""
    if fill is None:
        if geom == "custom":
            encloses = any(sub.is_closed() for sp in shape_paths if sp.stroke for sub in sp.path.subpaths())
        else:
            encloses = presets.encloses(geom)
        if stroke is None or not encloses:
            return None
    areas = [sp.path for sp in shape_paths if sp.fill and not sp.path.is_empty]
    if not areas:
        areas = [sub for sp in shape_paths if sp.stroke for sub in sp.path.subpaths() if sub.is_closed()]
    even_odd = bool(fill is not None and fill.even_odd)
    return [(a.transformed(m), even_odd) for a in areas] or None


def shape_area(geom: str, frame, rot=0.0, flip_h=False, flip_v=False, adj=None, rounding=0.0, path=None,
               even_odd=False, local=False, round_joins=None) -> list | None:
    """A shape's area, filled or not, to clip by (a picture's crop shape, a clipping mask): its
    fill paths, or else its closed lines, on the page or in its own frame (local)."""
    x, y, w, h = frame
    sps = own_paths({"geom": geom, "path": path, "adj": adj, "rounding": rounding, "round_joins": round_joins,
                     "fill": {"even_odd": even_odd}}, w, h)
    areas = [sp.path for sp in sps if sp.fill and not sp.path.is_empty]
    if not areas:
        areas = [sub for sp in sps if sp.stroke for sub in sp.path.subpaths() if sub.is_closed()]
    m = Matrix() if local else frame_matrix(frame, rot, flip_h, flip_v)
    return [(a.transformed(m), even_odd) for a in areas] or None


def shape_outline(item: dict) -> dict | None:
    """A shape's own paths on the page, for the editor to tell what a click is on: the areas its
    fill paths cover and the paths its line follows (open ones too), as SVG path data, whether or
    not it's filled or has a line. {fill, line, even_odd}; None for a text box or an area fill."""
    if item.get("type") != "shape" or item.get("textbox") or item.get("geom") == "region" or not item.get("frame"):
        return None
    sps = own_paths(item, *item["frame"][2:])
    m = frame_matrix(item["frame"], float(item.get("rot", 0.0)), bool(item.get("flip_h")), bool(item.get("flip_v")))
    return {"fill": [sp.path.transformed(m).to_svg(3) for sp in sps if sp.fill and not sp.path.is_empty],
            "line": [sp.path.transformed(m).to_svg(3) for sp in sps if sp.stroke and not sp.path.is_empty],
            "even_odd": bool((item.get("fill") or {}).get("even_odd"))}


def item_area(item: dict, local: bool = False) -> list | None:
    """What clips by an item: a picture's crop shape (mask), or a shape's area."""
    flips = (float(item.get("rot", 0.0)), bool(item.get("flip_h")), bool(item.get("flip_v")))
    if item.get("type") == "picture" and item.get("mask"):
        mk = item["mask"]   # (a preset, or "custom": the outline of a shape drawn over it, as path)
        return shape_area(mk.get("geom", "rect"), item["frame"], *flips, mk.get("adj"), mk.get("rounding", 0.0),
                          mk.get("path"), bool(mk.get("even_odd")), local=local)
    if item.get("type") == "shape" and item.get("geom") != "region" and item.get("frame"):
        return shape_area(item.get("geom", "rect"), item["frame"], *flips, item.get("adj"), item.get("rounding", 0.0),
                          item.get("path"), bool((item.get("fill") or {}).get("even_odd")), local=local,
                          round_joins=item.get("round_joins"))
    return None


def clip_path(area: list) -> tuple:
    """One path to clip by for an area (several paths are joined)."""
    return _inside_clip(area)[0]


def picture_border(item: dict, local: bool = False) -> list:
    """A picture's border, round its frame or the shape it's cropped to, with the outline round
    that border (not round the picture): a line like any other (flat ends and sharp corners unless
    it says otherwise), outlined as a rectangle's line is. On the page, or in the frame's own
    points (local), where the editor draws it over the picture (canvas.drawBorder)."""
    border = item.get("border") or {}
    if float(border.get("width", 0) or 0) <= 0:
        return []
    w, h = item["frame"][2], item["frame"][3]
    area = item_area(item, local=local)
    if area:
        edge = clip_path(area)[0]
    else:
        edge = Path().move_to(0, 0).line_to(w, 0).line_to(w, h).line_to(0, h).close()
        if not local:
            edge = edge.transformed(frame_matrix(item["frame"], item.get("rot", 0.0), item.get("flip_h", False), item.get("flip_v", False)))
    stroke = make_stroke({"cap": "flat", "join": "miter", **border})
    line = even_dashes(DrawPath(edge, stroke=stroke, meta={"item": item.get("id")}))
    return fade_together(with_outline([line], item.get("outline"), [(edge, False)]))


def _flat_items(items: list):
    """Every object, those in groups too."""
    for it in items:
        yield it
        if it.get("type") == "group":
            yield from _flat_items(it.get("items", []))


def flat_prims(prims: list, m: Matrix | None = None, _paths: dict | None = None):
    """Every primitive, those inside groups (outlines, clipped pictures, symbols' copies) included,
    those in a group with a matrix as they are on the page."""
    paths = {} if _paths is None else _paths
    for p in prims:
        if isinstance(p, DrawGroup):
            yield from flat_prims(p.prims, (m @ p.matrix if m is not None else p.matrix) if p.matrix is not None else m, paths)
        else:
            yield p if m is None else _placed(p, m, paths)


def _placed(p, m: Matrix, paths: dict):
    """A primitive drawn through m, as it is on the page: lines as wide and text as large as they
    look. Parts drawn along one path (a shape's fill and line) stay on one path."""
    if isinstance(p, DrawPath):
        k, key = m.scale_factor, (id(p.path), m.as_tuple())
        if key not in paths:
            paths[key] = p.path.transformed(m)
        stroke = p.stroke and replace(p.stroke, width=p.stroke.width * k,
                                      dash=[d * k for d in p.stroke.dash] if p.stroke.dash else p.stroke.dash)
        fill = p.fill
        if fill is not None and fill.gradient is not None:
            fill = replace(fill, gradient=replace(fill.gradient, matrix=m @ fill.gradient.matrix))
        return DrawPath(paths[key], stroke=stroke, fill=fill, meta={k2: v for k2, v in p.meta.items() if k2 != "dashes"})
    if isinstance(p, (DrawText, DrawPicture)):
        return replace(p, matrix=m @ p.matrix)
    return p


SCALEBAR_GAP = 0.3   # between a scale bar and its label, in text sizes
BRACKET_GAP, BRACKET_LINE = 0.3, 1.2   # a bracket's label: its gap and line height, in text sizes


def scalebar_label(item: dict) -> str:
    """What a scale bar says: its length and unit, e.g. "50 µm"."""
    return f"{float(item.get('length', 1)):g} {item.get('unit', 'µm')}"


def ink_box(layout: TextLayout) -> tuple[float, float, float, float]:
    """Where laid-out text's letters reach (left, top, right, bottom; y down, in the layout's
    coordinates): their outlines, so "50 µm" reaches down to the µ's tail and "50 nm" only to the
    line it sits on, and an asterisk's bottom is well above the line. A font whose outlines can't
    be read counts its capitals' height, its descent and the advances."""
    left, top, right, bottom = math.inf, math.inf, -math.inf, -math.inf
    for run in layout.runs:
        x = run.x
        for gid, adv in zip(run.gids, run.advances):
            ink = run.face.ink(gid)
            if ink is not None:
                k = run.size
                lean = run.skew * k * max(ink[3], 0.0), run.skew * k * min(ink[1], 0.0)   # (a slanted italic's lean)
                left, right = min(left, x + ink[0] * k + lean[1]), max(right, x + ink[2] * k + lean[0])
                top, bottom = min(top, run.y - ink[3] * k), max(bottom, run.y - ink[1] * k)
            x += adv
    if top > bottom:   # (nothing with an outline)
        run = layout.runs[0] if layout.runs else None
        if run is None:
            return 0.0, 0.0, 0.0, 0.0
        return (run.x, run.y - run.face.cap_height * run.size, run.x + sum(r.width for r in layout.runs),
                run.y + run.face.descent * run.size)
    return left, top, right, bottom


def ink_extent(layout: TextLayout) -> tuple[float, float]:
    """How high and how low laid-out text's letters reach (ink_box's top and bottom)."""
    _, top, _, bottom = ink_box(layout)
    return top, bottom


class _PathPen(BasePen):
    """A fontTools pen drawing into a Path (a glyph's outline, glyphs built from others too)."""

    def __init__(self, glyph_set):
        super().__init__(glyph_set)
        self.path = Path()

    def _moveTo(self, p):
        self.path.move_to(*p)

    def _lineTo(self, p):
        self.path.line_to(*p)

    def _curveToOne(self, p1, p2, p3):
        self.path.curve_to(*p1, *p2, *p3)

    def _qCurveToOne(self, p1, p2):
        self.path.quad_to(*p1, *p2)

    def _closePath(self):
        self.path.close()


_glyph_paths: dict = {}


def glyph_path(face, gid: int) -> Path | None:
    """A glyph's outline in font units (y up), read once per face and glyph; None for one that
    draws nothing (a space) or can't be read."""
    key = (face.key, gid)
    if key not in _glyph_paths:
        pen = face.draw_glyph(gid, _PathPen)
        _glyph_paths[key] = pen.path if pen is not None and pen.path.segs else None
    return _glyph_paths[key]


def text_halo(texts: list, spec: dict | None) -> list:
    """An outline round text's letters: each glyph filled and drawn round with a line twice the
    outline's thickness, in its colour, to go under the text (with its transparency, as one)."""
    if not spec or float(spec.get("width", 1.0)) <= 0:
        return []
    t, color = float(spec.get("width", 1.0)), spec.get("color", "#ffffff")
    out = []
    for text in texts:
        for run in text.runs:
            x, k = run.x, run.size / run.face.upm
            for gid, adv in zip(run.gids, run.advances):
                g = glyph_path(run.face, gid)
                if g is not None:
                    m = text.matrix @ Matrix(k, 0.0, run.skew * k, -k, x, run.y)
                    out.append(DrawPath(g.transformed(m), stroke=Stroke(color=color, width=2 * t, cap="round", join="round"),
                                        fill=Fill(color=color), meta={"role": "outline"}))
                x += adv
    return _faded(out, spec)


def outline_parts(spec: dict | None) -> tuple[dict | None, dict | None]:
    """A scale bar's or bracket's outline: the part round its lines (or bar), unless lines is
    false, and the part round its label's letters, with text true."""
    if not spec or float(spec.get("width", 1.0)) <= 0:
        return None, None
    return (spec if spec.get("lines", True) is not False else None), (spec if spec.get("text") else None)


def make_stroke(d: dict | None) -> Stroke | None:
    if not d:
        return None
    width = float(d.get("width", 1.0))
    if width <= 0:
        return None
    cap = d.get("cap", "flat")
    return Stroke(color=d.get("color", "#000000"), width=width,
                  dash=dash_array(d.get("dash", "solid"), width, cap, float(d.get("dash_spacing", 1.0))), cap=cap,
                  join=d.get("join", "round"), opacity=float(d.get("opacity", 1.0)),
                  even_dashes=d.get("even_dashes", True) is not False)


def even_dashes(prim):
    """A dashed stroke with its dashes laid out to fit corners and ends (dashes.py), drawn
    solid; the layout stays in meta for outlines, with the line as it was before dashing.
    Square caps become flat ones on dashes lengthened by half the width, which PDF and SVG
    draw alike even for dots."""
    s = getattr(prim, "stroke", None)
    if not isinstance(prim, DrawPath) or s is None or not s.dash or not s.even_dashes or prim.fill is not None:
        return prim
    layout = dashes.layout(prim.path, s.dash)
    if layout is None:
        return prim
    extend = s.width / 2 if s.cap == "square" else 0.0
    stroke = replace(s, dash=None, dash_phase=0.0, cap="flat" if s.cap == "square" else s.cap)
    return DrawPath(layout.path(extend), stroke=stroke, meta={**prim.meta, "dashes": (layout, extend), "undashed": prim})


def _undashed(prim) -> DrawPath:
    """A dashed line drawn whole, for an outline that runs on through its gaps."""
    whole = prim.meta.get("undashed", prim)
    return DrawPath(whole.path, stroke=replace(whole.stroke, dash=None, dash_phase=0.0),
                    meta={k: v for k, v in whole.meta.items() if k not in ("dashes", "undashed")})


def make_fill(d: dict | None) -> Fill | None:
    if not d:
        return None
    return Fill(color=d.get("color", "#000000"), opacity=float(d.get("opacity", 1.0)),
                even_odd=bool(d.get("even_odd", False)))


# DrawingML's darker and lighter faces (a cube's sides, a cylinder's top): (keep, towards)
_SHADES = {"darken": (0.6, 0.0), "darkenLess": (0.8, 0.0), "lighten": (0.6, 1.0), "lightenLess": (0.8, 1.0)}


def shaded(fill: Fill, mode: str | None) -> Fill:
    if mode not in _SHADES or fill.gradient is not None or not fill.color.startswith("#") or len(fill.color) != 7:
        return fill
    keep, toward = _SHADES[mode]
    rgb = [int(fill.color[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    color = "#" + "".join(f"{round((c * keep + toward * (1 - keep)) * 255):02x}" for c in rgb)
    return Fill(color=color, opacity=fill.opacity, even_odd=fill.even_odd)


def line_end_trim(spec: dict, width: float, cap: str = "round") -> float:
    """How far a line is shortened under an arrowhead (calibrated against PowerPoint).

    A rounded head slides forward to keep its tip on the end point, and the line's end moves
    with it, as far back as it needs to stay hidden inside the head."""
    if not spec or spec.get("type") in (None, "none", "arrow", "oval", "diamond", "bar", "half"):
        return 0.0
    from .geometry import head_size
    length = head_size(spec, width)[1]
    # An open circle or triangle shows what's inside it: the line stops at its edge
    if spec.get("type") == "open_circle":
        return length / 2
    if spec.get("type") == "open_triangle":
        return length - (head_outline(spec, width)[1] if spec.get("rounding") else 0.0)
    if spec.get("type") == "stealth":
        trim = max(length * 0.5 - width / 2, 0.0)
    else:
        trim = max(length - width, 0.0)
    if spec.get("rounding"):
        outline, shift = head_outline(spec, width)
        cap_reach = width / 2 * (math.sqrt(2) if cap == "square" else 1.0)
        trim = line_end_inside(outline, max(trim - shift, 0.0), cap_reach, length)
    return trim


def chord_point(path: Path, distance: float, from_end: bool):
    """First point along a path whose straight-line distance from its start (or end) is
    `distance`. Returns (point, arc length to it) or None if the path is too short."""
    p = path.reversed() if from_end else path
    from .geometry import _bezier_point
    start = cur = None
    walked = 0.0
    prev = None
    for s in p.segs:
        if s[0] == "M":
            start = cur = prev = (s[1], s[2])
            continue
        if s[0] == "L":
            samples = [(s[1], s[2])]
            # Lines may be long: subdivide so the crossing is found precisely
            n = 64
            samples = [(cur[0] + (s[1] - cur[0]) * k / n, cur[1] + (s[2] - cur[1]) * k / n) for k in range(1, n + 1)]
        elif s[0] == "C":
            bez = [cur, (s[1], s[2]), (s[3], s[4]), (s[5], s[6])]
            samples = [_bezier_point(bez, k / 128) for k in range(1, 129)]
        else:
            continue
        for q in samples:
            dq = math.dist(q, start)
            if dq >= distance:
                # Interpolate within the last small step
                dp = math.dist(prev, start)
                t = (distance - dp) / (dq - dp) if dq > dp else 1.0
                pt = (prev[0] + (q[0] - prev[0]) * t, prev[1] + (q[1] - prev[1]) * t)
                return pt, walked + math.dist(prev, pt)
            walked += math.dist(prev, q)
            prev = q
        cur = (s[-2], s[-1])
    return None


def stroke_with_ends(path: Path, stroke: Stroke, start: dict | None, end: dict | None) -> list[DrawPath]:
    """An open path with optional line ends: the line plus its heads.

    PowerPoint's rule, measured from its own PDF export: a head points at the spot on the
    path one head-length from the tip, so it follows curves. The line is cut at that spot
    and continues straight along the head's axis, stopping one line-width short of the
    head's length so its cap stays hidden inside the head.
    """
    from .geometry import ARROW_MIN_BASE_WIDTH, ARROW_SIZE
    heads: list[DrawPath] = []
    head_fill = Fill(color=stroke.color, opacity=stroke.opacity)
    head_stroke = Stroke(color=stroke.color, width=stroke.width, cap=stroke.cap, join="miter",
                         opacity=stroke.opacity)
    body = path
    plan = []
    for spec, at_end in ((start, False), (end, True)):
        if not spec or spec.get("type") in (None, "none"):
            continue
        tan = path.end_tangent() if at_end else path.start_tangent()
        if tan is None:
            continue
        tip = tan[0]
        length = ARROW_SIZE.get(spec.get("len", "med"), 3.0) * max(stroke.width, ARROW_MIN_BASE_WIDTH)
        found = chord_point(path, length, from_end=at_end)
        if found is not None:
            q, arc = found
            ax = ((q[0] - tip[0]) / length, (q[1] - tip[1]) / length)   # from the tip into the path
        else:   # path shorter than the head: point along the end tangent
            travel = tan[1] if at_end else (-tan[1][0], -tan[1][1])
            ax, q, arc = (-travel[0], -travel[1]), None, 0.0
        plan.append((spec, at_end, tip, ax, q, arc, line_end_trim(spec, stroke.width, stroke.cap)))
        for sp in arrowhead(tip, (-ax[0], -ax[1]), stroke.width, spec)[0]:
            heads.append(DrawPath(sp.path, stroke=head_stroke if sp.stroke else None,
                                  fill=head_fill if sp.fill else None, meta={"role": "line-end"}))
    # Cut the line under the heads that hide its end, and bridge to the head's axis
    cut_s = next(((tip, ax, q, arc, trim) for spec, at_end, tip, ax, q, arc, trim in plan
                  if not at_end and trim > 0 and q is not None), None)
    cut_e = next(((tip, ax, q, arc, trim) for spec, at_end, tip, ax, q, arc, trim in plan
                  if at_end and trim > 0 and q is not None), None)
    if cut_s or cut_e:
        body = path.trimmed(cut_s[3] if cut_s else 0.0, cut_e[3] if cut_e else 0.0)
        if cut_s:
            tip, ax, q, _arc, trim = cut_s
            stub = Path().move_to(tip[0] + ax[0] * trim, tip[1] + ax[1] * trim).line_to(*q)
            body = Path(stub.segs + [s for s in body.segs if s[0] != "M"][0:])
        if cut_e:
            tip, ax, q, _arc, trim = cut_e
            body = Path(body.segs + [("L", tip[0] + ax[0] * trim, tip[1] + ax[1] * trim)])
    out: list[DrawPath] = []
    if not body.is_empty:
        out.append(DrawPath(body, stroke=stroke))
    return out + heads


class Resolver:
    """Resolves items of one document; needs asset sizes and the font index."""

    def __init__(self, doc: dict, fonts: FontIndex | None = None):
        self.doc = doc
        self.fonts = fonts
        self.context: dict = {}   # the page's items by id, for area fills to find their lines
        self._symbols_open: set = set()   # symbols being drawn, so one can't hold itself

    def use_page(self, items: list[dict]) -> None:
        """The items area fills look among for the lines and shapes round them (a page's items)."""
        self.context = {}
        def add(its):
            for it in its:
                self.context[it.get("id")] = it
                if it.get("type") == "group":
                    add(it.get("items", []))
        add(items)

    def asset_size(self, asset_id: str, page_index: int = 0) -> tuple[float, float]:
        asset = self.doc.get("assets", {}).get(asset_id) or {}
        sizes = asset.get("page_sizes")
        if sizes and 0 <= page_index < len(sizes):
            return tuple(sizes[page_index])
        return tuple(asset.get("size_pt") or (100.0, 100.0))

    def resolve(self, item: dict) -> Resolved:
        kind = item.get("type")
        if kind == "picture":
            r = self._picture(item)
        elif kind == "shape" and item.get("geom") == "region":
            r = self._region(item)
        elif kind == "shape":
            r = self._shape(item)
        elif kind == "line":
            r = self._line(item)
        elif kind == "scalebar":
            r = self._scalebar(item)
        elif kind == "bracket":
            r = self._bracket(item)
        elif kind == "symbol":
            r = self._symbol(item)
        elif kind == "group":
            r = Resolved(item.get("id", ""))
            kids = item.get("items", [])
            # A clipping mask: its top part's shape clips the rest, and isn't drawn itself
            area = item_area(kids[-1]) if item.get("clip") and len(kids) > 1 else None
            shown = kids[:-1] if area else kids
            if item.get("fuse"):   # its lines and shapes drawn as one, their outlines merged
                from .fuse import parts
                was, shown = shown, parts(item, shown, self.context)
                r.fused = next((c for c in shown if c.get("id") == item.get("id")), None) if shown is not was else None
                over = f"{item.get('id')}-over"
                r.fused_over = next((c for c in _flat_items(shown) if c.get("id") == over), None) if shown is not was else None
                if r.fused_over is not None and item.get("fused"):   # (the editor's drawing: it's drawn apart, over the pictures, api.resolve)
                    shown = [c for c in shown if c is not r.fused_over]
            for child in shown:
                if child.get("hidden"):
                    continue
                cr = self.resolve(child)
                r.prims += cr.prims
                r.warnings += cr.warnings
            if area and r.prims:
                r.prims = [DrawGroup(r.prims, 1.0, meta={"role": "clipped", "item": item.get("id")}, clip=[clip_path(area)])]
        else:
            r = Resolved(item.get("id", ""), warnings=[f"unknown item type {kind!r}"])
        r.bbox = union_bbox(p.bbox() for p in r.prims)
        return r

    def resolve_page(self, page: dict) -> list[Resolved]:
        self.use_page(page.get("items", []))
        return [self.resolve(it) for it in page.get("items", []) if not it.get("hidden")]

    def _symbol(self, item: dict) -> Resolved:
        """A copy of a symbol (doc symbols: {id, name, items, size}): the symbol's objects scaled
        from its size to the copy's frame, lines and text with them, and turned and flipped
        with it."""
        r = Resolved(item.get("id", ""))
        sym = next((s for s in self.doc.get("symbols") or [] if s.get("id") == item.get("symbol")), None)
        if sym is None or sym["id"] in self._symbols_open:
            r.warnings.append("its symbol is missing" if sym is None else "a symbol can't hold a copy of itself")
            return r
        w0, h0 = (max(float(v), 1e-9) for v in sym.get("size") or (1.0, 1.0))
        _, _, w, h = item["frame"]
        m = frame_matrix(item["frame"], item.get("rot", 0.0), item.get("flip_h", False), item.get("flip_v", False)) \
            @ Matrix.scale(w / w0, h / h0)
        saved, prims = self.context, []
        self._symbols_open.add(sym["id"])
        try:
            self.use_page(sym.get("items", []))   # its area fills look among its own objects
            for child in sym.get("items", []):
                if not child.get("hidden"):
                    cr = self.resolve(child)
                    prims += cr.prims
                    r.warnings += cr.warnings
        finally:
            self._symbols_open.discard(sym["id"])
            self.context = saved
        if prims:
            r.prims = [DrawGroup(prims, 1.0, meta={"role": "symbol", "item": item.get("id")}, matrix=m)]
        return r

    def _region(self, item: dict) -> Resolved:
        """An area fill: the space its lines and shapes enclose now (regions.py), filled."""
        from . import regions
        r = Resolved(item.get("id", ""))
        found = regions.find(item.get("region") or {}, self.context)
        if found is None:
            r.warnings.append("an area fill's lines and shapes no longer enclose an area")
            return r
        x, y, w, h = found["frame"]
        fill = make_fill(item.get("fill"))
        if fill is not None:
            if (item.get("fill") or {}).get("gradient"):
                fill.gradient = make_gradient(item["fill"]["gradient"], w, h, Matrix.translate(x, y))
            fill.even_odd = True   # areas with holes (a shape inside the area) leave them empty
            # To its lines' middle, or their inner or outer edge (fillreach.py)
            lines = [(p, s) for i in (item.get("region") or {}).get("items", []) if i in self.context
                     for s in [make_stroke(self.context[i].get("stroke"))] if s is not None for p, _ in centre_paths(self.context[i])]
            body = reach_fill([(found["path"], True)], lines, item.get("fill_reach")) or found["path"]
            r.prims.append(DrawPath(body, fill=fill, meta={"role": "body", "item": item.get("id")}))
        r.prims = with_outline(r.prims, item.get("outline"), [(found["path"], True)] if fill is not None else None)
        r.region = {"seed": found["seed"], "at": found["at"], "frame": found["frame"],
                    "path": regions.custom_path(found["path"], found["frame"])}
        return r

    # Items ------------------------------------------------------------------------

    def _picture(self, item: dict) -> Resolved:
        r = Resolved(item.get("id", ""))
        page_index = int(item.get("page_index", 0))
        sw, sh = self.asset_size(item["asset"], page_index)
        l, t, rr, b = item.get("crop") or (0.0, 0.0, 0.0, 0.0)
        x0, y0, x1, y1 = l * sw, t * sh, sw - rr * sw, sh - b * sh
        x, y, w, h = item["frame"]
        if x1 - x0 <= 0 or y1 - y0 <= 0 or w <= 0 or h <= 0:
            r.warnings.append("picture is cropped or sized to nothing")
            return r
        m = (frame_matrix(item["frame"], item.get("rot", 0.0), item.get("flip_h", False), item.get("flip_v", False))
             @ Matrix.scale(w / (x1 - x0), h / (y1 - y0)) @ Matrix.translate(-x0, -y0))
        # Faded alone, its border and the outline round that not; or with border.fade, all three as one layer, so the
        # picture doesn't show darker under the half of the border that lies over its edge
        fade, border = float(item.get("opacity", 1.0)), picture_border(item)
        together = bool(border) and fade < 1.0 and bool((item.get("border") or {}).get("fade"))
        r.prims.append(DrawPicture(item["asset"], page_index, (sw, sh), (x0, y0, x1, y1), m,
                                   1.0 if together else fade, item.get("source", "auto"),
                                   meta={"item": item.get("id")}))
        area = item_area(item)   # cropped to a shape
        if area:
            r.prims = [DrawGroup(r.prims, 1.0, meta={"role": "clipped", "item": item.get("id")}, clip=[clip_path(area)])]
        r.prims += border
        if together:
            r.prims = [DrawGroup(r.prims, fade, meta={"role": "faded with its border", "item": item.get("id")})]
        return r

    def _shape(self, item: dict) -> Resolved:
        r = Resolved(item.get("id", ""))
        x, y, w, h = item["frame"]
        m = frame_matrix(item["frame"], item.get("rot", 0.0), item.get("flip_h", False), item.get("flip_v", False))
        geom = item.get("geom", "rect")
        stroke = make_stroke(item.get("stroke"))
        fill = make_fill(item.get("fill"))
        if fill is not None and (item.get("fill") or {}).get("gradient"):
            fill.gradient = make_gradient(item["fill"]["gradient"], w, h, m)
        shape_paths = own_paths(item, w, h)
        has_ends = bool(item.get("arrow_start") or item.get("arrow_end"))
        lines = [(sp.path.transformed(m), stroke) for sp in shape_paths if sp.stroke and stroke is not None]
        for sp in shape_paths:
            path = sp.path.transformed(m)
            if sp.fill and fill is not None and not path.is_empty:
                # To its line's middle, or its inner or outer edge (fillreach.py)
                body = reach_fill([(path, fill.even_odd)], lines, item.get("fill_reach")) or path
                r.prims.append(DrawPath(body, fill=shaded(fill, sp.shade), meta={"role": "body"}))
            if sp.stroke and stroke is not None and not path.is_empty:
                open_path = not sp.path.is_closed() and (presets.is_open(geom) or geom == "custom")
                if open_path and has_ends:
                    r.prims += stroke_with_ends(path, stroke, item.get("arrow_start"), item.get("arrow_end"))
                else:
                    r.prims.append(DrawPath(path, stroke=stroke))
        r.prims = fade_together(with_outline([even_dashes(p) for p in r.prims], item.get("outline"),
                                             shape_interior(geom, shape_paths, m, fill, stroke)))
        body = item.get("text")
        if body and body.get("paragraphs"):
            tx0, ty0, tx1, ty1 = presets.text_rect(geom, w, h, item.get("adj"))
            layout = layout_text(body, tx1 - tx0, ty1 - ty0, self.fonts)
            # Like PowerPoint, text is never mirrored: a horizontal flip leaves it alone and a
            # vertical flip turns it 180 degrees
            tm = frame_matrix(item["frame"], item.get("rot", 0.0) + (180.0 if item.get("flip_v") else 0.0))
            if layout.runs:
                r.prims.append(DrawText(layout.runs, tm @ Matrix.translate(tx0, ty0), meta={"item": item.get("id")}))
                if any(abs(v) > 1e-6 for v in layout.offset):   # (by the capitals or the ink, or shifted)
                    r.text_off = [round(v, 4) for v in layout.offset]
                left, top, right, bottom = ink_box(layout)
                r.words = [tx0 + left, ty0 + top, w - tx0 - right, h - ty0 - bottom]
                if item.get("flip_v"):
                    r.words = r.words[2:] + r.words[:2]
            if body.get("autofit") == "shape":
                new_h = layout.autofit_height + (h - (ty1 - ty0))
                new_w = w if body.get("wrap", True) else layout.autofit_width + (w - (tx1 - tx0))
                if abs(new_h - h) > 0.005 or abs(new_w - w) > 0.005:
                    r.autofit_frame = [x, y, new_w, new_h]
        return r

    def _scalebar(self, item: dict) -> Resolved:
        """A scale bar: a bar with its length written above, below, left or right of it, all of it
        turned with the frame (rot, about its middle). The editor keeps the frame in step with the
        picture's scale (scalebar.js). Above or below, the bar is as long as the frame. Left or
        right (2026-11-18), the frame holds the bar (bar_w long; without it, what the frame leaves
        after the gap and label_w), the gap and the label's letters (label_w wide, as last measured:
        label_w here says how wide they are now, for the editor to make room); the bar runs
        along the far side, the middle of the numbers' height level with its middle. With
        `gap`, the letters stand that far from the bar (to their outline: 0 touches); without
        it, above or below as before 2026-11-17 (the text's line box 0.3 text sizes off), beside
        it 0.3 text sizes off. label_gap says where the letters are either way, and the handle
        sits there, halfway along or level with the bar. ends "round": half-round ends within the
        length."""
        r = Resolved(item.get("id", ""))
        x, y, w, h = item["frame"]
        rot = float(item.get("rot", 0.0) or 0.0)
        m = frame_matrix(item["frame"], rot) if rot % 360 else Matrix.translate(x, y)
        t, size = float(item.get("thickness", 2.0)), float(item.get("size", 6.0))
        color, label = item.get("color", "#ffffff"), item.get("label", "above")
        beside = label in ("left", "right")
        layout = None
        if label != "none":
            run = {"t": scalebar_label(item), "font": item.get("font") or "Helvetica", "size": size,
                   "bold": bool(item.get("bold")), "italic": bool(item.get("italic")), "color": color}
            body = {"paragraphs": [{"align": "l" if beside else "ctr", "runs": [run]}], "insets": [0.0, 0.0, 0.0, 0.0],
                    "wrap": False, "anchor": "t", "autofit": "none"}
        # Where the bar is in the frame: x, y, length (in the frame)
        bar_x, bar_y, bar_len = 0.0, (h - t if label == "above" else 0.0), w
        if beside:
            gap = max(float(item["gap"]), 0.0) if item.get("gap") is not None else size * SCALEBAR_GAP
            layout = layout_text(body, max(w, size), size, self.fonts)
            left, _, right, _ = ink_box(layout) if layout.runs else (0.0, 0.0, 0.0, 0.0)
            ink_w = max(right - left, 0.0)
            room = float(item["label_w"]) if item.get("label_w") is not None else ink_w
            bar_len = float(item["bar_w"]) if item.get("bar_w") is not None else max(w - gap - room, 0.0)
            bar_x, bar_y = (0.0 if label == "right" else w - bar_len), (h - t) / 2.0
            r.label_w = ink_w
        around, letters = outline_parts(item.get("outline"))
        x0, x1 = bar_x, bar_x + bar_len
        if item.get("ends") == "round":
            # Round ends inside the length: the tip of each is where the length ends (a bar shorter
            # than it's thick has half-ellipses)
            rx, ry = min(t, bar_len) / 2.0, t / 2.0
            bar = (Path().move_to(x0 + rx, bar_y).line_to(x1 - rx, bar_y).arc_to(rx, ry, 270, 180)
                   .line_to(x0 + rx, bar_y + t).arc_to(rx, ry, 90, 180).close())
        else:
            bar = Path().move_to(x0, bar_y).line_to(x1, bar_y).line_to(x1, bar_y + t).line_to(x0, bar_y + t).close()
        bar = bar.transformed(m)
        r.prims += with_outline([DrawPath(bar, fill=Fill(color=color), meta={"item": item.get("id"), "role": "body"})],
                                around, [(bar, False)])
        if beside and layout.runs:
            # The numbers' height (their outlines; a font that can't say, its capitals') centred
            # on the bar: µ's tail hangs below, as type sits
            left, _, right, _ = ink_box(layout)
            run0 = layout.runs[0]
            tops = [ink[3] * run.size for run in layout.runs for ch, gid in zip(run.text, run.gids)
                    if ch.isdigit() and (ink := run.face.ink(gid)) is not None]
            figures = max(tops) if tops else run0.face.cap_height * run0.size
            ty = bar_y + t / 2.0 + figures / 2.0 - run0.y
            tx = (x1 + gap) - left if label == "right" else (x0 - gap) - right
            text = DrawText(layout.runs, m @ Matrix.translate(tx, ty), meta={"item": item.get("id")})
            r.prims = text_halo([text], letters) + r.prims + [text]   # (the letters' outline under the bar too)
            edge = tx + (left if label == "right" else right)   # the letters' edge nearest the bar
            r.label_gap = edge - x1 if label == "right" else x0 - edge
            r.handles = [[edge, bar_y + t / 2.0]]
        elif label != "none" and not beside:
            if item.get("gap") is None:
                gap = size * SCALEBAR_GAP
                layout = layout_text(body, w, max(h - t - gap, size), self.fonts)
                ty = 0.0 if label == "above" else t + gap
                top, bottom = ink_extent(layout)
            else:
                gap = max(float(item["gap"]), 0.0)
                layout = layout_text(body, w, size, self.fonts)
                top, bottom = ink_extent(layout)
                ty = h - t - gap - bottom if label == "above" else t + gap - top
            if layout.runs:
                text = DrawText(layout.runs, m @ Matrix.translate(0, ty), meta={"item": item.get("id")})
                r.prims = text_halo([text], letters) + r.prims + [text]   # (the letters' outline under the bar too)
                edge = ty + (bottom if label == "above" else top)   # the letters' edge nearest the bar
                r.label_gap = (h - t) - edge if label == "above" else edge - t
                r.handles = [[w / 2, edge]]
        opacity = float(item.get("opacity", 1.0))
        if opacity < 1.0:   # see-through as a whole: bar, label and outline
            r.prims = [DrawGroup(r.prims, opacity, meta={"item": item.get("id")})]
        return r

    def _bracket(self, item: dict) -> Resolved:
        """A significance bracket: a bar with an end tick at each side and its label (asterisks,
        "ns", a p-value) beyond the bar. dir is the side the label is on: up (ticks down, over bars),
        down, left or right. Across, the ticks are as long as the frame leaves below the label;
        upright, they're `tick` long. Its line is `stroke` (round ends and mitred corners unless
        it says otherwise, as R draws them; brackets from before 2026-11-18 have color
        and line_width), the label in the line's colour and transparency. With `gap`, the letters
        stand that far from the bar's edge (to their outline: 0 touches; across, the label's room
        is the gap and a line of text); without it, the text's box stands 0.3 text sizes from the
        bar's middle. label_gap says where the letters are either way, and the handle sits there."""
        r = Resolved(item.get("id", ""))
        x, y, w, h = item["frame"]
        size, text, d = float(item.get("size", 6.0)), str(item.get("label", "*")), item.get("dir", "up")
        spec = {"cap": "round", "join": "miter",
                **(item.get("stroke") or {"color": item.get("color", "#000000"), "width": item.get("line_width", 0.75)})}
        color, alpha = spec.get("color", "#000000"), float(spec.get("opacity", 1.0))
        set_gap = item.get("gap")
        room = (size * BRACKET_LINE + max(float(set_gap), 0.0) if set_gap is not None else size * (BRACKET_LINE + BRACKET_GAP)) \
            if text else 0.0
        gap = size * BRACKET_GAP
        half = float(spec.get("width", 0.75)) / 2.0   # (the bar's edge is half its width from its middle)
        if d in ("left", "right"):
            tick = min(float(item.get("tick", 4.0)), w)
            bar = x + tick if d == "right" else x + w - tick
            end = x if d == "right" else x + w
            path = Path().move_to(end, y).line_to(bar, y).line_to(bar, y + h).line_to(end, y + h)
            box = (bar + gap, y, max(x + w - bar - gap, size), h) if d == "right" else (x, y, max(bar - gap - x, size), h)
            align, anchor = ("l" if d == "right" else "r"), "ctr"
        else:
            tick = max(h - room, 0.0)
            bar = y + room if d == "up" else y + h - room
            end = bar + tick if d == "up" else bar - tick
            path = Path().move_to(x, end).line_to(x, bar).line_to(x + w, bar).line_to(x + w, end)
            box = (x, y, w, max(room - gap, size)) if d == "up" else (x, bar + gap, w, max(room - gap, size))
            align, anchor = "ctr", ("b" if d == "up" else "t")
        around, letters = outline_parts(item.get("outline"))
        stroke = make_stroke(spec)
        if stroke is not None:
            r.prims = fade_together(with_outline([even_dashes(DrawPath(path, stroke=stroke, meta={"item": item.get("id")}))],
                                                 around))
        if text:
            # The whole label's look, and each run's own where it's formatted letter by letter
            # (text: a rich label, e.g. a quick-set p-value with only its p in italics)
            look = {"font": item.get("font") or "Helvetica", "size": size, "bold": bool(item.get("bold")),
                    "italic": bool(item.get("italic")), "color": color, "opacity": alpha}
            paras = [p for p in ((item.get("text") or {}).get("paragraphs") or []) if any(r.get("t") for r in p.get("runs") or [])]
            if paras:
                paragraphs = [{"align": align, "runs": [{**look, **{k: v for k, v in r.items() if v is not None}} for r in p["runs"]]}
                              for p in paras]
            else:
                paragraphs = [{"align": align, "runs": [{"t": text, **look}]}]
            body = {"paragraphs": paragraphs, "insets": [0.0, 0.0, 0.0, 0.0], "wrap": False, "anchor": anchor, "autofit": "none"}
            layout = layout_text(body, box[2], box[3], self.fonts)
            if layout.runs:
                left, top, right, bottom = ink_box(layout)
                dx = dy = 0.0
                if set_gap is not None:   # the letters' edge that far from the bar's
                    g = max(float(set_gap), 0.0)
                    if d == "up":
                        dy = (bar - half - g) - (box[1] + bottom)
                    elif d == "down":
                        dy = (bar + half + g) - (box[1] + top)
                    elif d == "right":
                        dx = (bar + half + g) - (box[0] + left)
                    else:
                        dx = (bar - half - g) - (box[0] + right)
                ox, oy = box[0] + dx, box[1] + dy
                label = DrawText(layout.runs, Matrix.translate(ox, oy), meta={"item": item.get("id")})
                r.prims = text_halo([label], letters) + r.prims + [label]
                # Where the letters are: their edge nearest the bar, and how far from its edge
                if d == "up":
                    at, r.label_gap = (ox + (left + right) / 2, oy + bottom), (bar - half) - (oy + bottom)
                elif d == "down":
                    at, r.label_gap = (ox + (left + right) / 2, oy + top), (oy + top) - (bar + half)
                elif d == "right":
                    at, r.label_gap = (ox + left, oy + (top + bottom) / 2), (ox + left) - (bar + half)
                else:
                    at, r.label_gap = (ox + right, oy + (top + bottom) / 2), (bar - half) - (ox + right)
                r.handles = [[at[0] - x, at[1] - y]]   # (in frame coordinates)
                r.text_box = [ox - x, oy - y, box[2], box[3]]   # (where the label is laid out: the editor goes there)
        return r

    def _line(self, item: dict) -> Resolved:
        r = Resolved(item.get("id", ""))
        pts = item.get("points") or []
        # A point repeating the one before (an elbow connector's L-shaped turn) draws nothing
        pts = [p for i, p in enumerate(pts) if i == 0 or tuple(p) != tuple(pts[i - 1])]
        stroke = make_stroke(item.get("stroke"))
        if len(pts) < 2 or stroke is None:
            return r
        if item.get("curve") == "smooth" and len(pts) >= 3:
            path = smooth_path(pts)   # passes through every point
        else:
            path = Path().move_to(*pts[0])
            for p in pts[1:]:
                path.line_to(*p)
        drawn = [even_dashes(p) for p in stroke_with_ends(path, stroke, item.get("arrow_start"), item.get("arrow_end"))]
        r.prims += fade_together(with_outline(drawn, item.get("outline")))
        return r


def shape_to_curve(item: dict, assets: dict | None = None) -> dict:
    """Turn an open shape (an arc, e.g. a curved arrow from PowerPoint) into a line whose
    points can be dragged: a smooth curve through points spread along the original."""
    plain = dict(item, arrow_start=None, arrow_end=None)
    r = Resolver({"assets": assets or {}}).resolve(plain)
    strokes = [p for p in r.prims if isinstance(p, DrawPath) and p.stroke is not None]
    if not strokes:
        raise ValueError("this shape has no line to turn into a curve")
    path = strokes[0].path
    if item.get("geom") == "arc":
        adj = item.get("adj") or {}
        sweep = (adj.get("adj2", 0.0) - adj.get("adj1", 270.0)) % 360.0 or 360.0
        n = 3 if sweep <= 90 else 1 + math.ceil(sweep / 60.0)
    else:
        bb = path.bbox()
        n = max(3, min(12, 2 + round(math.hypot(bb[2] - bb[0], bb[3] - bb[1]) / 40.0))) if bb else 3
    out = {"id": item.get("id"), "type": "line", "name": item.get("name", ""), "points": sample_path(path, n),
           "curve": "smooth", "stroke": item.get("stroke"), "arrow_start": item.get("arrow_start"),
           "arrow_end": item.get("arrow_end")}
    for key in ("hidden", "locked", "alt"):
        if key in item:
            out[key] = item[key]
    return out


def shape_to_custom(item: dict, baked: bool = False) -> dict:
    """A ready-made shape as a freeform shape of the same outline (its corner rounding and
    adjustments built in), whose points can then be moved: geom custom, path in its frame's units.
    baked: a freeform's own rounding built into its points too."""
    _, _, w, h = item["frame"]
    if item.get("geom", "rect") == "custom" and not baked:
        return dict(item)
    shape_paths = own_paths(item, w, h)
    subpaths = [{"cmds": [list(seg) for seg in sp.path.segs], "w": w, "h": h, "fill": sp.fill, "stroke": sp.stroke}
                for sp in shape_paths if not sp.path.is_empty]
    out = {k: v for k, v in item.items() if k not in ("adj", "rounding", "round_joins")}
    out.update(geom="custom", path={"subpaths": subpaths})
    return out


def centre_paths(item: dict) -> list[tuple[Path, float]]:
    """The paths an item's line and fill follow on the page, each with its line width (0 if it
    has none): before dashes and arrowheads, so a dashed outline is still one closed path. For
    finding the areas lines and shapes enclose (regions.py); pictures, text boxes and area fills
    enclose nothing."""
    if item.get("hidden"):
        return []
    kind = item.get("type")
    if kind == "group":
        return [p for child in item.get("items", []) for p in centre_paths(child)]
    stroke = item.get("stroke") or None
    width = float(stroke.get("width", 1.0)) if stroke else 0.0
    if kind == "line":
        pts = item.get("points") or []
        if len(pts) < 2 or not stroke:
            return []
        if item.get("curve") == "smooth" and len(pts) >= 3:
            return [(smooth_path(pts), width)]
        path = Path().move_to(*pts[0])
        for p in pts[1:]:
            path.line_to(*p)
        return [(path, width)]
    if kind != "shape" or item.get("geom") == "region" or not (stroke or item.get("fill")):
        return []
    x, y, w, h = item["frame"]
    m = frame_matrix(item["frame"], item.get("rot", 0.0), item.get("flip_h", False), item.get("flip_v", False))
    return [(sp.path.transformed(m), width) for sp in own_paths(item, w, h)
            if (sp.stroke and stroke) or (sp.fill and item.get("fill"))]


def own_paths(item: dict, w: float, h: float) -> list:
    """A shape's paths in its own frame, w by h, with its corner rounding: what everything that draws
    it, clips by it, joins it to others or finds its corners goes by. A freeform's own points (its
    path) stay as they are, to edit."""
    geom = item.get("geom", "rect")
    out = custom_paths(item.get("path") or {}, w, h) if geom == "custom" else presets.shape_paths(geom, w, h, item.get("adj"))
    if item.get("rounding"):
        out = round_shape_paths(out, item["rounding"])
    if item.get("round_joins") and geom == "custom":   # (its corners that turn inwards: as fused outlines' joins, fuse.py)
        from .fuse import round_inward
        even_odd = bool((item.get("fill") or {}).get("even_odd"))
        out = [replace(sp, path=round_inward(sp.path, item["round_joins"], even_odd)) for sp in out]
    return out


def custom_paths(spec: dict, w: float, h: float):
    """Freeform paths stored in their own coordinate space, scaled to the frame."""
    from .geometry import ShapePath
    out = []
    for sub in spec.get("subpaths", []):
        pw = float(sub.get("w") or w) or 1.0
        ph = float(sub.get("h") or h) or 1.0
        # Build in the path's own units (arc angles are defined there), then scale to the frame
        p = Path()
        for cmd in sub.get("cmds", []):
            op, vals = cmd[0], cmd[1:]
            if op == "M":
                p.move_to(vals[0], vals[1])
            elif op == "L":
                p.line_to(vals[0], vals[1])
            elif op == "C":
                p.curve_to(*vals[:6])
            elif op == "Q":
                p.quad_to(*vals[:4])
            elif op == "A":
                # DrawingML arcTo: radii, start angle, sweep angle (degrees)
                p.arc_to(vals[0], vals[1], vals[2], vals[3])
            elif op == "Z":
                p.close()
        out.append(ShapePath(p.transformed(Matrix.scale(w / pw, h / ph)),
                             fill=sub.get("fill", True), stroke=sub.get("stroke", True)))
    return out
