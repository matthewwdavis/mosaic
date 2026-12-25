"""Fused outlines (fuse.py): a group's lines, arrows and shapes drawn as one merged outline, in the
editor and every export, while they stay objects of their own."""
import copy
import io
import json
import math
import random
import re
import zipfile
from dataclasses import replace

import pikepdf
import pytest
from lxml import etree
from PIL import Image, ImageChops
from shapely import make_valid, unary_union
from shapely.geometry import LineString, Point, Polygon
from shapely.geometry import box as shapely_box

from mosaic import docfile, fuse, fuselines, model
from mosaic.app.api import Api
from mosaic.connect import line_sites
from mosaic.export.gvmlwriter import write_gvml
from mosaic.export.preflight import preflight
from mosaic.export.run import export_document
from mosaic.geometry import DrawPath, Fill, Matrix, Path, Stroke
from mosaic.importers.pptx import import_pptx
from mosaic.regions import painted_path
from mosaic.resolve import DrawGroup, DrawText, Resolver, custom_paths

A = "{http://schemas.openxmlformats.org/drawingml/2006/main}"


def stroke(width=0.5, color="#000000", **kw):
    return {"color": color, "width": width, "dash": "solid", "cap": "flat", "join": "miter", "opacity": 1, **kw}


def box(id_, x, y, w=40, h=30, **kw):
    return {"id": id_, "type": "shape", "geom": "rect", "frame": [x, y, w, h], "rot": 0, "fill": {"color": "#ffd700"},
            "stroke": stroke(), **kw}


def line(id_, *points, width=4, **kw):
    return {"id": id_, "type": "line", "points": [list(p) for p in points], "stroke": stroke(width), "arrow_start": None,
            "arrow_end": None, **kw}


HEAD = {"type": "triangle", "w": "med", "len": "med"}


def mix():
    """A line and an arrow that both run into a box on top of them."""
    return [line("l", (20, 60), (70, 60)), line("a", (80, 60), (150, 60), arrow_end=HEAD), box("b", 50, 45)]


def group(*items, **kw):
    return {"id": "g", "type": "group", "items": list(items), "fuse": True, **kw}


def paths(item, doc=None):
    """What an item draws, its groups opened up."""
    def flat(prims):
        return [q for p in prims for q in (flat(p.prims) if isinstance(p, DrawGroup) else [p])]
    return flat(Resolver(doc or {"assets": {}}).resolve(item).prims)


def fused_look(drawn):
    """The fused shape among what's drawn: its one path, its fill's colour, and its line's colour and width."""
    path = [p for p in drawn if isinstance(p, DrawPath)]
    assert len(path) <= 2 and len({p.path.to_svg(4) for p in path}) == 1   # (its fill, and its line along the same edge)
    fill, line_ = [p.fill for p in path if p.fill], [p.stroke for p in path if p.stroke]
    return path[0].path, fill[0].color, (line_[0].color, line_[0].width) if line_ else None


def rings(shape):
    """A fused shape's contours on the page, as polygons."""
    x, y, w, h = shape["frame"]
    sp, = custom_paths(shape["path"], w, h)
    return [Polygon([(px + x, py + y) for px, py in r]) for r in fuse._rings(sp.path)]


def ink(prims):
    """What drawn paths paint, as an area."""
    def area(path):
        out = Polygon()
        for r in sorted((make_valid(Polygon(r)) for r in fuse._rings(path) if len(r) >= 3), key=lambda p: -p.area):
            out = out.symmetric_difference(r)
        return out
    return unary_union([area(painted_path([p])) for p in prims if isinstance(p, DrawPath)])


def page_with(*items):
    doc = model.new_document("fuse")
    page = doc["pages"][0]
    page["width"], page["height"], page["background"] = 200.0, 120.0, "#ffffff"
    page["items"] = list(items)
    return doc


def test_a_line_an_arrow_and_a_shape_have_one_outline():
    # In the top object's look, its line as thick as it was
    assert fused_look(paths(group(*mix())))[1:] == ("#ffd700", ("#000000", 0.5))
    shape = fuse.fused(mix())
    ring, = rings(shape)
    assert [c[0] for c in shape["path"]["subpaths"][0]["cmds"]].count("Z") == 1
    # The line's edge is where the middle of the fused line runs: outside its 4 pt by half of it
    assert ring.bounds[0] == pytest.approx(20 - 0.25, abs=0.005)
    cut = ring.intersection(LineString([(30, 0), (30, 120)]))
    assert cut.length == pytest.approx(4 + 0.5, abs=0.005)
    # No edges left inside: where the line and the arrow ran into the box, the outline is far off
    for x in (50, 90):
        assert ring.contains(Point(x, 60)) and ring.exterior.distance(Point(x, 60)) > 2
    # and the box's own edges are where they were
    assert ring.bounds[1] == pytest.approx(45, abs=0.005) and ring.bounds[3] == pytest.approx(75, abs=0.005)


def test_curves_stay_curves():
    shape = fuse.fused([box("c", 20, 20, geom="ellipse"), line("a", (40, 35), (120, 60), (150, 20), curve="smooth"),
                        box("r", 100, 40, 40, 40, geom="roundRect")])
    cmds = [c[0] for c in shape["path"]["subpaths"][0]["cmds"]]
    assert cmds.count("C") >= 8 and len(cmds) < 120


def test_touching_shapes_have_no_seam():
    ring, = rings(fuse.fused([box("a", 10, 10), box("b", 50, 10)]))
    assert len(ring.exterior.coords) == 5 and ring.bounds == pytest.approx((10, 10, 90, 40), abs=1e-6)
    # Side by side but turned, where the numbers don't come out exactly
    c, s = math.cos(math.radians(30)), math.sin(math.radians(30))
    one = box("a", 40, 40, 30, 20, rot=30)
    two = box("b", 40 + 30 * c, 40 + 30 * s, 30, 20, rot=30)
    assert len(rings(fuse.fused([one, two]))) == 1


def test_a_hole_stays_a_hole_and_a_dash_its_own_island():
    square = line("l", (10, 10), (60, 10), (60, 60), (10, 60), (10, 10), width=3)
    outer, hole = sorted(rings(fuse.fused([square, box("b", 55, 30)])), key=lambda r: -r.area)
    assert outer.contains(hole.buffer(-0.1)) and hole.area == pytest.approx(46.5 ** 2 - 3.25 * 28.25, abs=0.1)
    dashed = line("d", (10, 100), (150, 100), stroke=stroke(2, dash="dash"))
    assert len(rings(fuse.fused([dashed, box("b", 60, 85)]))) > 3


def test_the_top_objects_look():
    white = {"color": "#ffffff", "width": 0.75}
    # A line on top, outlined or plain, leaves the look to the box under it: its colour isn't for filling a box
    for outline in ({"outline": white}, {}):
        drawn = paths(group(box("b", 50, 45), line("a", (20, 60), (150, 60), arrow_end=HEAD, stroke=stroke(4, "#cc0000"), **outline)))
        assert fused_look(drawn)[1:] == ("#ffd700", ("#000000", 0.5))
    # but its outline goes round them where no shape has a line
    drawn = paths(group(box("b", 50, 45, stroke=None), line("a", (20, 60), (150, 60), stroke=stroke(4, "#cc0000"), outline=white)))
    assert fused_look(drawn)[1:] == ("#ffd700", ("#ffffff", 0.75))
    # All plain lines: the top one's colour, over just what they paint
    shape = fuse.fused([line("a", (20, 60), (150, 60)), line("b", (80, 20), (80, 100), stroke=stroke(4, "#cc0000"))])
    assert shape["stroke"] is None and shape["fill"]["color"] == "#cc0000"
    assert rings(shape)[0].bounds == pytest.approx((20, 20, 150, 100), abs=0.005) and rings(shape)[0].area == pytest.approx(130 * 4 + 80 * 4 - 16, abs=0.01)
    # Each part of the look is the top shape's that has it: one with a fill and no line, over one with a line
    shape = fuse.fused([box("b", 50, 45), box("c", 80, 50, stroke=None, fill={"color": "#00aa00"})])
    assert shape["stroke"] == stroke() and shape["fill"]["color"] == "#00aa00"
    assert rings(shape)[0].bounds == pytest.approx((50, 45, 120, 80), abs=0.005)
    shape = fuse.fused([box("b", 50, 45, stroke=None), box("c", 80, 50, stroke=None, fill={"color": "#00aa00"})])
    assert shape["stroke"] is None and shape["outline"] is None
    # The one on top is the last in the group, whatever it's nested in
    nested = group(box("b", 50, 45), {"id": "n", "type": "group", "items": [box("c", 70, 50, fill={"color": "#00aa00"})]})
    assert paths(nested)[0].fill.color == "#00aa00"


def test_switched_off_they_are_as_they_were():
    items = mix()
    on = group(*items)
    off = {k: v for k, v in on.items() if k != "fuse"}
    before = [p for it in items for p in paths(it)]
    assert [repr(p) for p in paths(off)] == [repr(p) for p in before] and len(before) > 3
    kept = copy.deepcopy(on)
    paths(on)
    assert on == kept   # (drawing it changes nothing in the figure)


def test_what_cant_fuse_is_as_it_is():
    words = {"paragraphs": [{"align": "ctr", "runs": [{"t": "Gene", "font": "Helvetica", "size": 6, "color": "#000000"}]}]}
    label = {"id": "t", "type": "shape", "geom": "rect", "textbox": True, "frame": [60, 90, 40, 12], "rot": 0, "fill": None, "stroke": None,
             "text": words}
    bar = {"id": "s", "type": "line", "points": [[0, 0], [10, 0]], "stroke": stroke(), "hidden": True}
    items = [line("l", (20, 60), (70, 60)), label, box("b", 50, 45, text=words), bar]
    drawn = paths(group(*items))
    assert fused_look(drawn)[1] == "#ffd700"
    assert [type(p) for p in drawn] == [DrawPath, DrawPath, DrawText, DrawText]   # (the words are over it)
    # One thing to fuse is nothing to fuse
    alone = [box("b", 50, 45), label]
    assert [repr(p) for p in paths(group(*alone))] == [repr(p) for it in alone for p in paths(it)]


def test_every_export_draws_the_one_outline(cache, tmp_path):
    doc = page_with(group(*mix()))
    res = export_document(doc, str(tmp_path / "out"), formats=("svg", "pdf", "png", "pptx"), dpi=288, transparent=False, cache=cache)
    assert not res.get("errors")
    svg = etree.parse(str(tmp_path / "out.svg"))
    drawn = [p for p in svg.iter("{http://www.w3.org/2000/svg}path") if not any(a.tag.endswith(("defs", "clipPath")) for a in p.iterancestors())]
    fill, edge = drawn
    assert fill.get("d") == edge.get("d") and len(re.findall("[Mm]", fill.get("d"))) == 1
    assert "ffd700" in etree.tostring(fill).decode().lower() and 'stroke-width:0.5;' in etree.tostring(edge).decode()
    with pikepdf.open(tmp_path / "out.pdf") as pdf:
        ops = [str(op) for _, op in pikepdf.parse_content_stream(pdf.pages[0])]
    painted = [o for o in ops if o in ("B", "B*", "b", "b*", "S", "s", "f", "f*")]
    assert len([o for o in painted if o in ("S", "s", "B", "B*", "b", "b*")]) == 1
    # Along the line, through both seams, it's the fill all the way
    with Image.open(tmp_path / "out.png") as im:
        rgb = im.convert("RGB")
        assert {rgb.getpixel((x * 4, 60 * 4)) for x in range(22, 140)} == {(255, 215, 0)}
        assert rgb.getpixel((int(57.7 * 4), 60 * 4 - 9 * 4)) == (255, 215, 0) and rgb.getpixel((30 * 4, 57 * 4)) == (255, 255, 255)
    with zipfile.ZipFile(tmp_path / "out.pptx") as z:
        slide = etree.fromstring(z.read("ppt/slides/slide1.xml"))
    shape, = slide.iter(f"{A}custGeom")
    assert len(list(shape.iter(f"{A}moveTo"))) == 1 and len(list(shape.iter(f"{A}close"))) == 1
    line_, = shape.getparent().iter(f"{A}ln")
    assert line_.get("w") == "6350"   # 0.5 pt


def test_copied_to_other_apps_it_is_one_freeform(cache):
    doc = page_with(group(*mix()), box("far", 150, 90, 20, 20))
    data, notes = write_gvml(doc, doc["pages"][0], doc["pages"][0]["items"][:1], cache)
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        text = "".join(z.read(n).decode("utf-8", "ignore") for n in z.namelist() if n.endswith(".xml"))
    assert text.count("<a:custGeom") == 1 and not notes


def test_saved_and_opened_again(tmp_path, cache):
    doc = page_with(group(*mix()))
    path = str(tmp_path / "f.mff")
    docfile.save(doc, path, cache)
    again = docfile.load(path, cache)
    assert again["pages"][0]["items"] == doc["pages"][0]["items"] and again["pages"][0]["items"][0]["fuse"] is True
    assert repr(paths(again["pages"][0]["items"][0])) == repr(paths(doc["pages"][0]["items"][0]))


def test_check_measures_the_line_thats_drawn():
    thin = [line("l", (20, 60), (70, 60), width=0.1), box("b", 50, 45)]
    assert preflight(page_with(*thin), {"pages": [0]})["summary"]["thinnest_line_pt"] == 0.1
    assert preflight(page_with(group(*thin)), {"pages": [0]})["summary"]["thinnest_line_pt"] == 0.5
    assert preflight(page_with(group(*thin[:1], box("b", 50, 45, stroke=stroke(0.1)))), {"pages": [0]})["summary"]["thinnest_line_pt"] == 0.1


def test_the_editor_gets_its_outline_to_click():
    one, = json.loads(json.dumps(Api().resolve({}, [group(*mix())])))
    assert len(one["outline"]["fill"]) == 1 and one["outline"]["reach"] == 0.25


def test_inside_symbols_and_clipping_masks():
    doc = {"assets": {}, "symbols": [{"id": "S", "name": "Pathway", "items": [group(*mix())]}]}
    one = fused_look(paths(group(*mix())))[0].to_svg(3)
    copy_ = {"id": "c", "type": "symbol", "symbol": "S", "frame": [19.5, 44.75, 131, 30.5], "rot": 0}
    drawn = paths(copy_, doc)
    assert fused_look(drawn)[1:] == ("#ffd700", ("#000000", 0.5)) and drawn[0].path.to_svg(3).count("M") == 1
    masked = {"id": "m", "type": "group", "clip": True, "items": [group(*mix()), box("top", 60, 50, 60, 20)]}
    assert one in {p.path.to_svg(3) for p in paths(masked)}
    # A clipping mask's own parts never join the group it's in
    outer = group({"id": "m", "type": "group", "clip": True, "items": mix()}, box("x", 100, 80))
    assert fuse.members(outer["items"]) == [outer["items"][1]]


def test_a_see_through_outline_keeps_off_the_fill(cache):
    """A see-through outline has nothing of the fill, or of the line, under it, as round a shape or line alone."""
    seen = {"color": "#0000ff", "width": 2, "opacity": 0.5}
    shape = fuse.fused([mix()[1], box("b", 50, 45, stroke=None, outline=seen)])
    assert shape["fill_reach"] == "inner" and shape["stroke"]["opacity"] == 0.5
    arrow = line("a", (20, 60), (150, 60), arrow_end=HEAD, stroke=stroke(4, "#cc0000"), outline=seen)
    rim, core = paths(group(line("b", (60, 30), (60, 90)), arrow))
    assert rim.fill.opacity == 0.5 and core.fill.color == "#cc0000" and ink([rim]).intersection(ink([core])).area < 0.01
    doc = page_with(group(line("b", (60, 30), (60, 90)), arrow))
    data, _ = write_gvml(doc, doc["pages"][0], doc["pages"][0]["items"], cache)
    assert data


def turned(items, deg, about=(85.0, 60.0), flip=False):
    """Lines and shapes turned together (or mirrored left to right), as the editor turns a group's."""
    m = Matrix.translate(*about) @ (Matrix.scale(-1.0, 1.0) if flip else Matrix.rotate(deg)) @ Matrix.translate(-about[0], -about[1])
    out = copy.deepcopy(items)
    for it in out:
        if it.get("points"):
            it["points"] = [list(m.apply(*p)) for p in it["points"]]
        else:
            x, y, w, h = it["frame"]
            cx, cy = m.apply(x + w / 2, y + h / 2)
            it["frame"] = [cx - w / 2, cy - h / 2, w, h]
            if flip:
                it.update(flip_h=not it.get("flip_h"), rot=-it["rot"] % 360)
            else:
                it["rot"] = (it["rot"] + deg) % 360
    return out, m


ACROSS = {"color": "#ff0000", "gradient": {"type": "linear", "angle": 0, "scaled": False,
                                             "stops": [{"pos": 0, "color": "#ff0000"}, {"pos": 1, "color": "#0000ff"}]}}


@pytest.mark.parametrize("deg", [31, 90, 200, "flip"])
@pytest.mark.parametrize("look", [{}, {"fill": ACROSS}, {"geom": "ellipse", "stroke": stroke(1, dash="dash")}, {"rot": 20, "fill": ACROSS}])
def test_turned_or_flipped_its_drawing_goes_with_it(deg, look):
    """The outline, its dashes and its gradient are the level group's, turned: the gradient ran
    across the page however the group was turned (21 Dec 2026)."""
    items = [*mix()[:2], box("b", 50, 45, **look)]
    now, m = turned(items, 0 if deg == "flip" else deg, flip=deg == "flip")
    was, is_ = paths(group(*items)), paths(group(*now))
    assert len(was) == len(is_)
    for a, b in zip(was, is_):
        if deg == "flip":   # (the same area, though skia puts its points elsewhere along the curves)
            first, second = (unary_union([Polygon(r) for r in fuse._rings(painted_path([DrawPath(p, stroke=q.stroke, fill=q.fill)]))])
                             for p, q in ((a.path.transformed(m), a), (b.path, b)))
            assert first.symmetric_difference(second).area < 0.05 and first.area > 100
        else:
            assert [s[0] for s in a.path.segs] == [s[0] for s in b.path.segs]
            for s, t in zip(a.path.transformed(m).segs, b.path.segs):
                assert t[1:] == pytest.approx(s[1:], abs=1e-3)
        if a.fill and a.fill.gradient:
            for end in ("p0", "p1"):
                g, h = a.fill.gradient, b.fill.gradient
                assert h.matrix.apply(*getattr(h, end)) == pytest.approx((m @ g.matrix).apply(*getattr(g, end)), abs=1e-3)


BLUE = {"color": "#0000ff", "width": 2}
SEE_THROUGH = {
    "fill": box("b", 50, 45, fill={"color": "#ffd700", "opacity": 0.5}),
    "fill and line": box("b", 50, 45, fill={"color": "#ffd700", "opacity": 0.5}, stroke=stroke(3, "#cc0000", opacity=0.5)),
    "outline": box("b", 50, 45, outline={**BLUE, "opacity": 0.5}),
    "fill and outline": box("b", 50, 45, fill={"color": "#ffd700", "opacity": 0.5}, stroke=None, outline={**BLUE, "opacity": 0.5}),
    "fill in a solid outline": box("b", 50, 45, fill={"color": "#ffd700", "opacity": 0.5}, outline=BLUE),
    "arrow and its outline": line("a", (20, 60), (150, 60), arrow_end=HEAD, stroke=stroke(4, "#cc0000", opacity=0.5), outline={**BLUE, "opacity": 0.5}),
    "gradient": box("b", 50, 45, fill={**ACROSS, "gradient": {**ACROSS["gradient"], "stops": [
        {"pos": 0, "color": "#ff0000", "opacity": 0}, {"pos": 1, "color": "#0000ff"}]}}),
}


@pytest.mark.parametrize("deg", [0, 30])
@pytest.mark.parametrize("look", SEE_THROUGH)
def test_powerpoint_gets_a_see_through_look_as_it_is(look, deg, cache, tmp_path):
    """Over another object, level and turned: PowerPoint's file, read back, looks like the page (as a
    freeform, or an exact picture that doesn't cut the corners of a turned one off)."""
    top = SEE_THROUGH[look]
    items = turned([line("u", (75, 40), (75, 80), width=20) if top["type"] == "line" else mix()[1], top], deg)[0]
    doc = page_with(box("under", 70, 10, 20, 100, fill={"color": "#00aa77"}, stroke=None), group(*items))
    opts = {"dpi": 288, "transparent": False, "cache": cache}
    assert not export_document(doc, str(tmp_path / "out"), formats=("png", "pptx"), **opts).get("errors")
    back, _ = import_pptx(str(tmp_path / "out.pptx"), cache=cache, relink=False)
    back["pages"][0]["background"] = "#ffffff"
    export_document(back, str(tmp_path / "back"), formats=("png",), **opts)
    with Image.open(tmp_path / "out.png") as a, Image.open(tmp_path / "back.png") as b:
        off = ImageChops.difference(a.convert("RGB"), b.convert("RGB")).convert("L")
    assert sum(off.histogram()[60:]) == 0


# Round joins (fuse_round) -----------------------------------------------------------------------


def whole(shape):
    """A fused shape's area on the page, its gaps left out."""
    out = Polygon()
    for ring in sorted(rings(shape), key=lambda p: -p.area):
        out = out.symmetric_difference(ring)
    return out


CORNER = 1 - math.pi / 4   # what an arc of radius 1 adds in a square corner


def test_joins_are_sharp_unless_rounded():
    for radius in (None, 0, -1, float("nan"), "2"):
        assert fuse.fused(mix(), radius) == fuse.fused(mix())
    assert repr(paths(group(*mix(), fuse_round=0))) == repr(paths(group(*mix())))
    assert repr(paths(group(*mix(), fuse_round=2))) != repr(paths(group(*mix())))


@pytest.mark.parametrize("r", [0.3, 2, 8])
def test_a_join_is_an_arc_and_the_rest_stays(r):
    plus = [box("a", 20, 50, 100, 10), box("b", 60, 10, 10, 100)]
    sharp, soft = fuse.fused(plus), fuse.fused(plus, r)
    was, now = whole(sharp), whole(soft)
    assert soft["frame"] == sharp["frame"] and soft["stroke"] == sharp["stroke"]
    # Four square corners filled by just what an arc of radius r leaves of them, and nothing lost (rings()
    # reads an arc in straight edges up to 0.002 pt off it)
    assert now.area - was.area == pytest.approx(4 * CORNER * r * r, abs=0.002 * 2 * math.pi * r) and was.difference(now).area < 0.001
    for x, y in ((60, 50), (70, 50), (60, 60), (70, 60)):
        centre = Point(x + (r if x == 70 else -r), y + (r if y == 60 else -r))
        assert now.exterior.distance(centre) == pytest.approx(r, abs=0.003)
        assert now.exterior.intersection(centre.buffer(r * 1.02)).length == pytest.approx(r * math.pi / 2, rel=0.3)
    # as curves, not fine straight edges: each arc in two; the outer corners are the same points
    cmds = soft["path"]["subpaths"][0]["cmds"]
    assert [c[0] for c in cmds].count("C") == 8 and len(cmds) == len(sharp["path"]["subpaths"][0]["cmds"]) + 9
    ends = {(round(c[-2] + 20, 3), round(c[-1] + 10, 3)) for c in cmds if c[0] != "Z"}
    assert {(20, 50), (20, 60), (120, 50), (120, 60), (60, 10), (70, 10), (60, 110), (70, 110)} <= ends


def test_an_objects_own_corners_stay_sharp():
    # The arrow's head keeps the corners behind it; only where the line and arrow run into the box is it round
    was, now = whole(fuse.fused(mix())), whole(fuse.fused(mix(), 2))
    added = now.difference(was.buffer(0.003))
    assert now.area - was.area == pytest.approx(4 * CORNER * 4, abs=0.03)
    assert added.bounds[0] > 45 and added.bounds[2] < 95
    # A star's inward corners are its own too
    star = [box("s", 40, 20, 60, 60, geom="star5"), line("l", (70, 50), (70, 110), width=3)]
    was, now = whole(fuse.fused(star)), whole(fuse.fused(star, 1))
    assert now.difference(was.buffer(0.003)).bounds[1] > 55
    # Two that don't touch aren't joined, however large the radius, nor a dashed line's dashes
    for items in ([box("a", 10, 10), box("b", 53, 10)], [line("d", (10, 60), (150, 60), stroke=stroke(4, dash="dash")), box("b", 60, 45)]):
        assert fuse.fused(items, 20) == fuse.fused(items)


def test_a_radius_too_large_is_safe():
    square = [box("a", 10, 10, 60, 8), box("b", 10, 24, 60, 8), box("c", 10, 10, 8, 22), box("d", 62, 10, 8, 22)]
    for items in (mix(), square, [box("a", 10, 10, 10, 60), line("p", (15, 20), (100, 20)), line("q", (15, 30), (100, 30))]):
        was = whole(fuse.fused(items))
        for r in (0.001, 5, 40, 72, 1e9):
            now = whole(fuse.fused(items, r))
            # Nothing of the objects goes, nothing sticks out of them, and the gap they enclose stays
            assert was.difference(now).area < 0.3 and now.difference(was.convex_hull).area < 0.3
            assert len(now.interiors) == len(was.interiors)
    # A gap 6 pt high takes the largest of r, r/2, r/4... that fits, here 2 of 8
    gap = Polygon(whole(fuse.fused(square, 8)).interiors[0])
    assert 44 * 6 - gap.area == pytest.approx(4 * CORNER * 4, abs=0.002 * 4 * math.pi)


@pytest.mark.parametrize("deg", [31, 90])
def test_round_joins_turn_with_the_group(deg):
    now, m = turned(mix(), deg)
    was, is_ = paths(group(*mix(), fuse_round=3)), paths(group(*now, fuse_round=3))
    for a, b in zip(was, is_):
        assert [s[0] for s in a.path.segs] == [s[0] for s in b.path.segs]
        for s, t in zip(a.path.transformed(m).segs, b.path.segs):
            assert t[1:] == pytest.approx(s[1:], abs=2e-3)


def test_round_joins_in_every_export_and_copy(cache, tmp_path):
    doc = page_with(group(*mix(), fuse_round=3))
    assert not export_document(doc, str(tmp_path / "out"), formats=("svg", "pdf", "png", "pptx"), dpi=288, transparent=False, cache=cache).get("errors")
    path = re.sub(r"\s+", "", paths(doc["pages"][0]["items"][0])[0].path.to_svg(3))
    assert path in re.sub(r"\s+", "", (tmp_path / "out.svg").read_text())
    with zipfile.ZipFile(tmp_path / "out.pptx") as z:
        slide = etree.fromstring(z.read("ppt/slides/slide1.xml"))
    shape, = slide.iter(f"{A}custGeom")
    arcs = path.count("C")
    assert len(list(shape.iter(f"{A}cubicBezTo"))) == arcs > 8
    data, _ = write_gvml(doc, doc["pages"][0], doc["pages"][0]["items"], cache)
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        assert sum(z.read(n).count(b"<a:cubicBezTo>") for n in z.namelist() if n.endswith(".xml")) == arcs
    # Just outside the sharp corner, at (49.5, 57.3), it's the fill now
    with Image.open(tmp_path / "out.png") as im:
        assert im.convert("RGB").getpixel((int(49.4 * 4), int(57.3 * 4))) == (255, 215, 0)
    docfile.save(doc, str(tmp_path / "f.mff"), cache)
    assert docfile.load(str(tmp_path / "f.mff"), cache)["pages"][0]["items"] == doc["pages"][0]["items"]


# Fused groups in fused groups, empty shapes, and lines that join an outlined line --------------------
# (21 Dec 2026: two fused pairs of lines fused with the box they flare to filled all of it with their colour)

GREY, RIM = {**stroke(0.75, "#cccccc"), "cap": "round", "join": "round"}, {"color": "#000000", "width": 0.75, "opacity": 1}


def flare(id_, *points, **kw):
    return line(id_, *points, stroke=dict(GREY), outline=dict(RIM), **kw)


def callout(**look):
    """A box with an outlined line, and two pairs of such lines flaring from a point to its left corners."""
    frame = box("box", 60, 20, 100, 80, geom="roundRect", adj={"adj": 0.03}, stroke=dict(GREY), outline={**RIM, "type": "both_filled"},
                **{"fill": {"color": "#ffffff"}, **look})
    return frame, [flare("u1", (30, 59), (50, 50)), flare("u2", (50, 50), (60, 21))], [flare("d1", (30, 61), (50, 70)), flare("d2", (50, 70), (60, 99))]


def pair(id_, items, **kw):
    return {**group(*items), "id": id_, **kw}


AREA = {"id": "area", "type": "shape", "geom": "region", "region": {"items": ["u1", "u2", "d1", "d2", "cover"], "seed": [0.5, 0.5]},
        "frame": [30, 21, 32, 78], "rot": 0, "stroke": None, "fill": {"color": "#88ccee"}}
COVER = box("cover", 62, 23, 10, 74, stroke=None, fill={"color": "#ffffff"})


def colours(drawn):
    return [p.fill.color if p.fill else f"line {p.stroke.color}" for p in drawn]


def test_fused_lines_join_an_outlined_box_as_lines():
    frame, up, down = callout()
    drawn = paths(group(frame, pair("U", up), pair("D", down)))
    # The box's own fill, and one line round it with the lines in it: its outline, and it
    assert colours(drawn) == ["#ffffff", "#000000", "#cccccc"] and all(p.stroke is None for p in drawn)
    fill, rim, core = drawn
    edge = Polygon(fuse._rings(fill.path)[0])
    assert edge.bounds == pytest.approx((60, 20, 160, 100), abs=0.005)
    # exactly what they paint, no wider at the corner where a line's round end meets the box's own
    want = unary_union([edge.exterior.buffer(0.375, quad_segs=64), *(LineString(it["points"]).buffer(0.375, quad_segs=64).difference(edge) for it in up + down)])
    assert ink([core]).symmetric_difference(want).area < 0.1
    assert ink([rim]).symmetric_difference(want.buffer(0.75, quad_segs=64)).area < 0.3
    # No white over the space between the lines, and nothing of the lines inside the box
    assert not ink(drawn).intersects(Point(50, 60)) and not ink([rim, core]).intersects(edge.buffer(-1.2))
    # Where line and box run apart the dark between them starts as a hair, not as a blunt end: all of what's in reach
    assert ink([rim, core]).buffer(0.01).contains(want.buffer(0.7))


@pytest.mark.parametrize("fill", [None, {"color": "#ffffff", "opacity": 0}])
def test_an_empty_shape_stays_open(fill):
    # A frame with outlined lines: one line, nothing in it
    frame, up, down = callout(fill=fill)
    drawn = paths(group(frame, pair("U", up), pair("D", down)))
    assert colours(drawn) == ["#000000", "#cccccc"] and not ink(drawn).intersects(Point(110, 60))
    # A frame over a filled box: one outline round both, the fill only where it was
    for items in ([box("b", 50, 45), box("f", 80, 50, 60, 40, fill=fill)], [box("f", 80, 50, 60, 40, fill=fill), box("b", 50, 45)]):
        shape = fuse.fused(items)
        assert [(sp["fill"], sp["stroke"]) for sp in shape["path"]["subpaths"]] == [(True, False), (False, True)]
        body, edge = paths(group(*items))
        assert ink([body]).bounds == pytest.approx((50, 45, 90, 75), abs=0.005) and ink([edge]).bounds == pytest.approx((49.75, 44.75, 140.25, 90.25), abs=0.005)
        assert not ink([body, edge]).intersects(Point(110, 80)) and not ink([edge]).intersects(Point(80, 60)) and not ink([edge]).intersects(Point(90, 60))
    # With no fill anywhere, one outline round them, and none in the empty shapes
    drawn = paths(group(box("a", 50, 45, fill=fill), box("f", 80, 50, 60, 40, fill=fill)))
    assert [p.fill for p in drawn] == [None] and len(fuse._rings(drawn[0].path)) == 1
    # A look with an outline and no line goes round an empty shape too
    lone = [box("f", 100, 50, 30, 30, fill=fill), box("b", 50, 45, stroke=None, outline={**RIM, "type": "both_filled"})]
    assert ink(paths(group(*lone))).intersects(Point(130, 60))


NO_FILL = [None, {"color": "#ffd700", "opacity": 0}]


@pytest.mark.parametrize("fill", NO_FILL)
@pytest.mark.parametrize("color, width", [("#000000", 4), ("#cc0000", 4), ("#cc0000", 0.25)])
def test_a_line_stays_solid_where_nothing_is_filled(fill, color, width):
    # An arrow on an empty box: a solid line that joins the box's, in its colour, as thick as it was; what runs on
    # inside the empty box is drawn, as unfused (2026-12-24: only a filled shape hides what's inside it)
    frame, arrow = box("b", 50, 45, fill=fill), line("a", (20, 60), (60, 60), stroke=stroke(width, color))
    out = line("o", (80, 60), (150, 60), arrow_end=HEAD, stroke=stroke(width, color))
    for items in ([frame, arrow, out], [arrow, out, frame], [frame, pair("p", [arrow, out])], [pair("p", [frame, arrow]), out]):
        drawn = paths(group(*items))
        assert colours(drawn) == ["#000000"] and drawn[0].stroke is None
        inside = Polygon([(50, 45), (90, 45), (90, 75), (50, 75)])
        want = unary_union([inside.exterior.buffer(0.25, join_style="mitre"), ink(paths(arrow)), ink(paths(out))])
        assert ink(drawn).symmetric_difference(want).area < 0.02
    # Its corners where they meet, rounded
    soft = ink(paths(group(frame, arrow, out, fuse_round=2)))
    assert soft.difference(want).area > 0.5 and want.difference(soft).area < 0.02 and not soft.intersects(Point(70, 60))
    # With a fill to be part of, it's part of that, as ever
    drawn = paths(group({**frame, "fill": {"color": "#ffd700"}}, arrow))
    assert fused_look(drawn)[1:] == ("#ffd700", ("#000000", 0.5))


def test_solid_lines_keep_their_dashes_and_the_frames():
    dashed = {**stroke(4, "#cc0000"), "dash": "dash"}
    drawn = paths(group(box("b", 50, 45, fill=None), line("a", (10, 60), (50, 60), stroke=dashed)))
    was = ink(paths(line("a", (10, 60), (50, 60), stroke=dashed)))
    assert len(was.geoms) > 1 and was.difference(ink(drawn)).area < 0.02
    # A dashed frame has the dashes it had alone, and the line is whole
    frame, arrow = box("b", 50, 45, fill=None, stroke=stroke(2, dash="dash")), line("a", (10, 60), (50, 60))
    drawn = paths(group(frame, arrow))
    assert colours(drawn) == ["#000000"] and ink(drawn).symmetric_difference(ink(paths(frame)).union(ink(paths(arrow)))).area < 0.05


def seen(item, color):
    """What's seen of a colour in what an object draws, less what's over it, its clips kept to."""
    def area(path):
        return ink([DrawPath(path, fill=Fill(color=color, even_odd=True))])
    out = Polygon()

    def draw(prims, clip):
        nonlocal out
        for p in prims:
            if isinstance(p, DrawGroup):
                draw(p.prims, [*clip, *(area(c) for c, _ in p.clip)])
                continue
            inked = ink([p])
            for c in clip:
                inked = inked.intersection(c)
            out = out.union(inked) if (p.fill or p.stroke).color == color else out.difference(inked)
    draw(Resolver({"assets": {}}).resolve(item).prims, [])
    return out


@pytest.mark.parametrize("fill", NO_FILL)
@pytest.mark.parametrize("dash", ["solid", "dash"])
@pytest.mark.parametrize("kind", ["outside", "outside_gaps", "both", "both_filled", "inside", "inside_gaps", "outside_only", "outside_only_gaps"])
def test_an_empty_frames_outline_stays_on_its_side(kind, dash, fill):
    # A plain line joins an empty frame whatever its line's outline and dashes: the frame looks as it did,
    # and the line has the outline too, unless that's only inside the frame
    frame = box("b", 50, 45, fill=fill, stroke={**stroke(2, "#cccccc"), "dash": dash}, outline={**RIM, "type": kind})
    whole = group(frame, line("a", (10, 60), (50, 60)))
    assert colours(paths(whole)) == ["#000000", "#cccccc"]
    away = shapely_box(56, 0, 200, 120)   # (off where they meet)
    for color in ("#000000", "#cccccc"):
        assert seen(whole, color).intersection(away).symmetric_difference(seen(frame, color).intersection(away)).area < 0.1
    assert seen(whole, "#000000").intersects(Point(30, 62.4)) == (not kind.startswith("inside")) and seen(whole, "#cccccc").intersects(Point(30, 60))


def test_a_shape_with_nothing_to_see_has_no_part_in_it():
    # A clear fill and no line: the line stays as it was, whole (a page with one couldn't be drawn)
    ghost, arrow = box("g1", 50, 45, stroke=None, fill={"color": "#ffd700", "opacity": 0}), line("a", (20, 60), (150, 60), arrow_end=HEAD, stroke=stroke(4, "#cc0000"))
    for items in ([ghost, arrow], [arrow, ghost], [ghost, arrow, {**ghost, "id": "g2"}]):
        drawn = paths(group(*items))
        assert colours(drawn) == ["#cc0000"] and ink(drawn).symmetric_difference(ink(paths(arrow))).area < 0.02
    assert all(p.fill.opacity == 0 for p in paths(group(ghost, {**ghost, "id": "g2"})))
    # An outline and no line is a line to join
    drawn = paths(group({**ghost, "outline": {**RIM, "color": "#0072b2", "type": "both"}}, arrow))
    assert colours(drawn) == ["#0072b2"] and not ink(drawn).intersects(Point(70, 60))


def test_grouped_in_any_way_it_is_the_same():
    frame, up, down = callout()
    flat = repr(paths(group(frame, *up, *down)))
    for nested in (group(frame, pair("U", up), pair("D", down)), group(pair("all", [frame, pair("U", up)]), pair("D", down)),
                   group(pair("one", [pair("two", [frame, *up]), down[0]]), down[1]), group(frame, pair("U", up, fuse=False), pair("D", down, fuse_round=4))):
        assert repr(paths(nested)) == flat


def test_a_line_in_the_shapes_fill_is_part_of_it():
    # In the box's fill colour, an outlined line runs into its inside; plain, as an arrow does; one of its line's colour joins that
    frame, _, _ = callout(fill={"color": "#ffd700"})
    arm = line("a", (20, 60), (70, 60), stroke=stroke(4, "#FFD700"), outline=RIM)
    for item, joined in ((arm, False), ({**arm, "outline": None, "stroke": stroke(4, "#336699")}, False), ({**arm, "stroke": stroke(4, "#336699")}, True),
                         ({**arm, "outline": None, "stroke": stroke(4, "#cccccc")}, True)):
        drawn = paths(group(frame, item))
        assert ("#cccccc" in colours(drawn)) == joined
        assert ink([p for p in drawn if p.fill and p.fill.color == "#ffd700"]).intersects(Point(40, 60)) != joined


def test_outlined_on_the_outside_only():
    # "Outside" on a filled shape: nothing of the outline inside it, all round the lines
    frame, up, down = callout()
    frame["outline"]["type"] = "outside"
    drawn = paths(group(frame, *up, *down))
    assert colours(drawn) == ["#000000", "#ffffff", "#cccccc"]   # (the fill is over the outline)
    seen = ink([drawn[0]]).difference(ink(drawn[1:]))
    assert not seen.intersects(Point(61, 60)) and seen.intersects(Point(59, 60)) and seen.intersects(LineString([(40, 50), (40, 60)]))
    frame["fill"]["opacity"] = 0.5   # (seen through: none of it is under it)
    drawn = paths(group(frame, *up, *down))
    assert ink([drawn[0]]).intersection(ink([drawn[1]])).area < 0.01


def test_an_area_fill_between_them_takes_no_line_away():
    """An area fill has no line of its own: fused, every line round it, and any across it, is drawn, as unfused, the fill
    in its own colour under them (here the box's left side, across the fill, which once went)."""
    frame, up, down = callout()
    whole, page = group(frame, AREA, pair("U", up), pair("D", down)), [COVER]
    doc = page_with(whole, *page)
    drawn = [p for p in (q for r in Resolver(doc).resolve_page(doc["pages"][0]) for q in r.prims) if isinstance(p, DrawPath)][:4]
    # Its own colour, over the box's fill, under the line; the box's edge crosses it, in its outline
    assert colours(drawn) == ["#ffffff", "#88ccee", "#000000", "#cccccc"] and ink([drawn[1]]).intersects(Point(50, 60))
    across = LineString([(55, 60), (100, 60)])
    assert ink([drawn[3]]).intersection(across).bounds == pytest.approx((59.625, 60, 60.375, 60), abs=0.01)
    assert ink([drawn[2]]).intersection(across).bounds == pytest.approx((58.875, 60, 61.125, 60), abs=0.01)
    # The lines keep all their width, on the area's side too
    cut = ink([drawn[3]]).intersection(LineString([(40, 40), (40, 60)]))
    assert cut.length == pytest.approx(0.75 / math.cos(math.atan(9 / 20)), abs=0.02)
    # Just as the same group without it draws them
    bare = page_with({**whole, "items": [frame, pair("U", up), pair("D", down)]}, *page)
    lines = [p for p in (q for r in Resolver(bare).resolve_page(bare["pages"][0]) for q in r.prims) if isinstance(p, DrawPath)][1:3]
    assert [(p.path.to_svg(3), p.fill) for p in drawn[2:4]] == [(p.path.to_svg(3), p.fill) for p in lines]
    # Without its lines it's only an area fill; in a plain line's look, the line is over it
    alone = Resolver(doc)
    alone.use_page([whole, *page])
    apart = {**whole, "items": [frame, AREA, box("b", 100, 90)]}
    assert colours([p for p in alone.resolve(apart).prims if isinstance(p, DrawPath)]).count("#88ccee") == 1
    plain = {**whole, "items": [{**frame, "outline": None, "stroke": stroke(1)}, *(AREA, *up, *down)]}
    look = [p for p in alone.resolve(plain).prims if isinstance(p, DrawPath)]
    assert colours(look) == ["#ffffff", "#88ccee", "line #000000"] and ink([look[2]]).intersects(across)


def test_a_callout_in_every_export(cache, tmp_path):
    frame, up, down = callout()
    doc = page_with(group(frame, AREA, pair("U", up), pair("D", down), fuse_round=1), COVER, box("panel", 80, 40, 60, 40, stroke=None, fill={"color": "#00aa00"}))
    res = export_document(doc, str(tmp_path / "out"), formats=("svg", "pdf", "png", "pptx"), dpi=576, transparent=False, cache=cache)
    assert not res.get("errors")
    with Image.open(tmp_path / "out.png") as im:
        rgb = im.convert("RGB")
        at = lambda x, y: rgb.getpixel((round(x * 8), round(y * 8)))   # noqa: E731
        assert at(110, 60) == (0, 170, 0) and at(75, 30) == (255, 255, 255) and at(50, 60) == (136, 204, 238) and at(40, 30) == (255, 255, 255)
        assert at(100, 20) == (204, 204, 204) and at(100, 19.2) == (0, 0, 0) == at(100, 20.8)
    with zipfile.ZipFile(tmp_path / "out.pptx") as z:
        slide = etree.fromstring(z.read("ppt/slides/slide1.xml"))
        assert not [n for n in z.namelist() if n.startswith("ppt/media/")]   # (freeforms, no picture)
    assert len(list(slide.iter(f"{A}custGeom"))) == 4
    back, _ = import_pptx(str(tmp_path / "out.pptx"), cache=cache, relink=False)
    back["pages"][0]["background"] = "#ffffff"
    export_document(back, str(tmp_path / "back"), formats=("png",), dpi=576, transparent=False, cache=cache)
    with Image.open(tmp_path / "out.png") as a, Image.open(tmp_path / "back.png") as b:
        assert sum(ImageChops.difference(a.convert("RGB"), b.convert("RGB")).convert("L").histogram()[90:]) < 30


def test_the_editor_gets_a_callouts_outline_to_click():
    frame, up, down = callout()
    one, = json.loads(json.dumps(Api().resolve({}, [group(frame, AREA, *up, *down)], [COVER])))
    assert not one["warnings"] and len(one["outline"]["fill"]) == 3 and one["outline"]["reach"] == 0


def test_check_measures_fused_lines_drawn_as_an_area():
    frame, up, down = callout()
    thin = [{**it, "stroke": {**GREY, "width": 0.1}} for it in up]
    assert preflight(page_with(group(frame, *thin, *down)), {"pages": [0]})["summary"]["thinnest_line_pt"] == 0.1


def test_a_line_of_no_length_adds_nothing():
    dot = line("l", (120, 100), (120.0001, 100))
    assert repr(paths(group(box("b", 50, 45), box("c", 80, 50), dot))) == repr(paths(group(box("b", 50, 45), box("c", 80, 50))))


def test_shapes_that_only_just_touch():
    # Two circles touching at a point: each keeps its outline there, rather than a slit across it
    a, b = box("a", 20, 20, 40, 40, geom="ellipse", fill=None), box("b", 60, 20, 40, 40, geom="ellipse", fill=None)
    drawn = ink(paths(group(a, b)))
    assert all(drawn.buffer(0.01).contains(Point(60 + dx, 40)) for dx in (-0.2, 0, 0.2))
    # One a little into the other is joined with it
    b["frame"][0] = 58
    assert not ink(paths(group(a, b))).intersects(Point(59, 40)) and len(rings(fuse.fused([a, b]))) == 1


def test_an_empty_frame_never_comes_out_full():
    """skia's stroke of this outline lost its hole: the empty frame was painted full, in the line's colour."""
    thin, rim = {**stroke(0.25, "#cccccc"), "cap": "round", "join": "round"}, {**RIM, "width": 1.5}
    items = [box("star", 54.25, 127.21, 88.42, 83.37, geom="star5", rot=30, stroke=thin, outline={**rim, "type": "outside"}),
             box("frame", 142.66, 127.21, 58.28, 83.37, fill=None, stroke=thin, outline={**rim, "type": "both_filled"}),
             line("l", (142.66, 210.58), (200.95, 210.58), stroke=thin, outline=rim),
             line("m", (142.66, 127.21), (54.25, 210.58), (40.05, 34.18), stroke={**thin, "width": 5}, outline=rim),
             line("n", (54.25, 127.21), (142.66, 210.58), stroke={**stroke(5), "cap": "round", "join": "miter"}, arrow_end=HEAD)]
    drawn = ink(paths(group(*items)))
    assert drawn.contains(Point(142.7, 190)) and not drawn.intersects(shapely_box(150, 135, 192, 203))


def test_no_spikes_where_mitred_outlines_meet():
    """A mitred line's point at a sharp corner between two objects ran far into the shape."""
    mitre = {**stroke(2), "join": "miter"}
    frame = box("b", 50, 40, 60, 60, stroke=mitre)
    beside = line("l", (100, 95), (140, -20), stroke=stroke(6, "#cc0000"))   # out through its side at a slant: 160 degrees round, there
    tip = box("s", 120.2, 50, 20, 40, geom="triangle", rot=270, stroke=mitre)   # a point that only just touches it
    for other in (beside, tip):
        drawn = paths(group(frame, other))
        whole = ink([replace(p, stroke=None) for p in drawn if p.fill])
        edge = ink([replace(p, fill=None) for p in drawn if p.stroke])
        assert edge.intersection(whole.buffer(-2)).area < 0.01, other["id"]   # (a square corner reaches 1.41 in)
    # A corner of its own keeps its point
    corner = ink([replace(p, fill=None) for p in paths(group(frame, beside)) if p.stroke])
    assert corner.bounds[0] == pytest.approx(49, abs=0.01) and corner.contains(Point(49.05, 39.05))


def test_an_outline_with_an_edge_there_and_back():
    # What's left of it is its area: a line beside that would have no outline to compare (a stroke's check stopped there)
    path = Path([("M", 0, 0), ("L", 10, 0), ("L", 10, 5), ("L", 20, 5), ("L", 10, 5), ("L", 10, 10), ("L", 0, 10), ("Z",)])
    area = fuse._polygon(fuse._raw(path))
    assert area.geom_type == "Polygon" and area.area == pytest.approx(100)


def test_lines_and_shapes_that_nearly_coincide():
    # The same box twice, all but, and lines along its edges
    items = [box("a", 20, 20, 60, 40), box("b", 20.0004, 20, 60, 40), box("c", 20.02, 20.01, 60, 40, stroke=dict(GREY), outline={**RIM, "type": "both"}),
             flare("l", (20, 20), (80, 20)), flare("m", (20, 20), (20.05, 60)), flare("n", (80, 60), (20, 60.01))]
    fill, rim, core = paths(group(*items))
    whole = shapely_box(20, 20, 80.02, 60.01)
    assert len(fuse._rings(fill.path)) == 1 and ink([fill]).hausdorff_distance(whole) < 0.03
    for drawn, width in ((core, 0.375), (rim, 1.125)):   # one line round it, no thicker, and nothing left inside
        assert len(fuse._rings(drawn.path)) == 2 and ink([drawn]).hausdorff_distance(whole.exterior.buffer(width)) < 0.04


def test_an_outline_skia_cant_simplify(monkeypatch):
    """A line along an outline with very short curves in it: skia gave up, and nothing was drawn."""
    items = [line("m0", (140.59760098433122, 72.17073770851675), (104.74554397157854, 43.76238311678149), stroke=dict(GREY), outline={**RIM, "width": 0.5}),
             box("m2", 54.49293386794017, 73.82405926213987, 28.237678842918342, 45.33206805967189, geom="triangle", rot=162.342453186458,
                 stroke=None, outline={**RIM, "type": "outside"}),
             box("m3", 31.4409609893833, 29.238828163940894, 7.524607559810891, 8.907248196946568, rot=90, fill=None,
                 stroke={**stroke(1), "join": "miter"}, outline={**RIM, "type": "both_filled"})]
    used, real = [], fuse._by_winding
    monkeypatch.setattr(fuse, "_by_winding", lambda *a: used.append(1) or real(*a))
    fuse._fused.cache_clear()
    drawn = paths(group(*items))
    assert used and all(ink(drawn).buffer(0.01).contains(ink(paths({**it, "outline": None}))) for it in items)
    # It reads crossing contours as they're filled: every way round, or every other one
    outer, inner = [(0, 0), (30, 0), (30, 30), (0, 30)], [(10, 10), (20, 10), (20, 20), (10, 20)]
    for hole, even_odd, there in ((inner, False, True), (inner, True, False), (inner[::-1], False, False)):
        area = real([outer, hole], even_odd)
        assert area.contains(Point(15, 15)) == there and area.contains(Point(5, 5)) and not area.contains(Point(-5, 5))


@pytest.mark.parametrize("width", [5, 5.25, 5.3])
def test_a_tight_bend_keeps_its_lines_width(width):
    """skia's own stroke of this curve is half a point out inside its bend at 5.25 and 5.3."""
    bend = Path([("M", 128.41681908168476, 109.57772582674224), ("C", 151.1987969791275, 125.50891668980233, 192.24902468432995, 161.6934587417754, 196.76275277401297, 157.37129841592255),
                 ("C", 202.86373352036048, 151.5292502449378, 142.21407033514723, 71.68316513234441, 114.93972911571437, 28.839098490555365)])
    area, = fuse._covered(bend, Stroke(width=width, cap="round", join="round"))
    assert fuse._polygon(area).hausdorff_distance(LineString(fuse._rings(bend)[0]).buffer(width / 2, quad_segs=64)) < 0.02


def random_mix(R):
    """Lines and shapes at random: filled and empty, outlined and plain, near and across each other."""
    def look():
        out = {"stroke": {**stroke(R.choice([0.25, 0.5, 0.75, 1, 2]), R.choice(["#cccccc", "#000000"])), "cap": R.choice(["round", "flat"]), "join": "round"}}
        if R.random() < 0.6:
            out["outline"] = {"color": "#0000ff", "width": R.choice([0.5, 0.75, 1.5]), "opacity": 1}
        return out
    base, items = look(), []
    ends = [(R.uniform(20, 200), R.uniform(20, 200)) for _ in range(4)]
    for i in range(R.randint(2, 6)):
        style = copy.deepcopy(base if R.random() < 0.7 else look())
        if R.random() < 0.5:
            f = [R.uniform(10, 150), R.uniform(10, 150), R.uniform(5, 100), R.uniform(5, 100)]
            others = [x["frame"] for x in items if x["type"] == "shape"]
            if others and R.random() < 0.4:   # sharing an edge, or nearly the same
                q = R.choice(others)
                f = R.choice([[q[0] + q[2], q[1], f[2], q[3]], [q[0] + R.choice([0, 1e-4, 0.01, 0.1]), *q[1:]]])
            it = box(f"m{i}", *f, geom=R.choice(["rect", "roundRect", "ellipse", "triangle"]), rot=R.choice([0, 0, 30, 90, R.uniform(0, 360)]),
                     **{"fill": R.choice([None, {"color": "#ffd700"}]), **style})
            if it.get("outline"):
                it["outline"]["type"] = R.choice(["both_filled", "both", "outside"])
            ends += [(f[0], f[1]), (f[0] + f[2], f[1] + f[3])]
        else:
            a, b = R.sample(ends, 2)
            if R.random() < 0.3:   # (nearly upright: along a box's edge, at a shallow angle)
                b = (a[0] + R.uniform(-3, 3), a[1] + R.uniform(60, 120))
            it = line(f"m{i}", a, b, arrow_end=HEAD if R.random() < 0.3 else None, **style)
        items.append(it)
    return items


@pytest.mark.parametrize("seed", range(80))
def test_any_mix_fuses_to_what_its_objects_make(seed):
    R = random.Random(seed)
    items = random_mix(R)
    whole = group(*items)
    drawn = paths(whole)
    # Grouped in any way, it's the same
    i = R.randint(0, len(items) - 1)
    inner = items[i:i + 3]
    nested = group(*items[:i], pair("in", [*inner[:1], pair("deeper", inner[1:])]), *items[i + 3:])
    assert repr(paths(nested)) == repr(drawn)
    # The fill is only where a shape was filled or a line ran, and half the line's width round a line
    edge, inner = fuse.look_from(items)
    if inner:
        filled = ink([p for p in drawn if p.fill and p.fill.color == "#ffd700"])
        solid = [ink(paths({**it, "outline": None, **({} if fuse.is_line(it) else {"stroke": None})})) for it in items if fuse.is_line(it) or fuse.is_filled(it)]
        width = (fuse.look_of(edge, inner)["stroke"] or {"width": 0})["width"]
        assert filled.difference(unary_union(solid).buffer(width / 2 + 0.08, join_style="mitre")).area < 0.15
    # Every line is still there outside the shapes
    shapes = unary_union([ink(paths({**it, "fill": {"color": "#ffd700"}, "stroke": None, "outline": None})) for it in items if not fuse.is_line(it)])
    for it in items:
        if fuse.is_line(it) and (inner or fuse.is_band(it, edge, inner)):
            assert ink(paths({**it, "outline": None})).difference(shapes).difference(ink(drawn).buffer(0.05)).area < 0.05
    # No contour is a speck or a sliver
    one = next(p for p in fuse.parts(whole) if p["id"] == "g")
    for ring in (r for piece in one.get("items", [one]) for sp in custom_paths(piece["path"], *piece["frame"][2:]) for r in fuse._rings(sp.path)):
        assert len(ring) >= 3 and abs(Polygon(ring).area) > 0.001 * Polygon(ring).length > 0.00003
    assert paths({**whole, "fuse_round": 2})


# Whose look, each line's colour, Make permanent, and round joins on a freeform -----------------


def coloured():
    """A line and an arrow in colours of their own that run into a box, under it."""
    (l, a, b) = mix()
    l["stroke"]["color"], a["stroke"]["color"] = "#d55e00", "#0072b2"
    return [l, a, b]


def painted_in(prims, color):
    return ink([p for p in prims if isinstance(p, DrawPath) and (p.fill or p.stroke).color == color])


def same(a, b, tol=0.01):
    return a.symmetric_difference(b).buffer(-tol).is_empty


def test_the_look_of_the_ones_named():
    low = box("low", 30, 40, 40, 40, fill={"color": "#56b4e9"}, stroke=stroke(2, "#009e73"))
    items = [*mix()[:2], low, mix()[2]]
    auto = paths(group(*items))
    assert fused_look(auto)[1:] == ("#ffd700", ("#000000", 0.5))
    assert fused_look(paths(group(*items, fuse_line="low")))[1:] == ("#ffd700", ("#009e73", 2.0))
    assert fused_look(paths(group(*items, fuse_fill="low")))[1:] == ("#56b4e9", ("#000000", 0.5))
    # The one it has anyway, one that's gone, and one with none to give change nothing
    for pick in ({"fuse_line": "b", "fuse_fill": "b"}, {"fuse_line": "gone", "fuse_fill": "gone"}, {"fuse_fill": "l"}, {"fuse_line": ["b"]}):
        assert repr(paths(group(*items, **pick))) == repr(auto), pick
    # It stays with the object, wherever that is among them, or in a group of its own
    for order in ([low, *items[:2], items[3]], [items[0], {"id": "in", "type": "group", "items": [low, items[1]]}, items[3]]):
        assert fused_look(paths(group(*order, fuse_line="low", fuse_fill="low")))[1:] == ("#56b4e9", ("#009e73", 2.0))


def test_a_lines_look_round_shapes_if_its_the_one_named():
    line_ = line("l", (20, 60), (70, 60), width=3, outline={"color": "#d55e00", "width": 1})
    drawn = paths(group(line_, box("b", 50, 45), fuse_line="l"))   # (its line, and its outline round that)
    assert painted_in(drawn, "#ffd700").area > 1000 and painted_in(drawn, "#000000").buffer(-1.9).is_empty
    assert painted_in(drawn, "#d55e00").bounds == pytest.approx((19, 42.5, 92.5, 77.5), abs=0.01)
    assert not painted_in(paths(group(line_, box("b", 50, 45))), "#d55e00").area


@pytest.mark.parametrize("radius", [0, 5])
def test_each_line_in_its_own_colour_inside_the_same_outline(radius):
    how = {"fuse_round": radius} if radius else {}
    plain, own = paths(group(*coloured(), **how)), paths(group(*coloured(), fuse_colors=True, **how))
    assert same(ink(plain), ink(own)) and plain[-1].path.to_svg(3) == own[-1].path.to_svg(3)   # (the line round it all)
    left, right, middle = (painted_in(own, c) for c in ("#d55e00", "#0072b2", "#ffd700"))
    assert left.covers(shapely_box(21, 58.5, 49, 61.5)) and right.covers(shapely_box(91, 58.5, 140, 61.5))
    # The box is whole, over them: they stop at its edge, corners rounded by Round joins theirs
    order = [p.fill.color for p in own if p.fill]
    assert same(middle, shapely_box(50, 45, 90, 75)) and order.index("#ffd700") == 2
    if radius:
        assert left.covers(Point(49.5, 57)) and not ink([own[0]]).covers(Point(45, 45))


def test_lines_already_in_that_colour_are_drawn_as_without():
    items = mix()
    for it in items[:2]:
        it["stroke"]["color"] = "#FFD700"
    assert repr(paths(group(*items, fuse_colors=True))) == repr(paths(group(*items)))
    lines = [line("a", (10, 10), (60, 60)), line("b", (60, 10), (10, 60))]
    assert repr(paths(group(*lines, fuse_colors=True))) == repr(paths(group(*lines)))


def test_where_lines_in_their_own_colours_meet():
    def two(p, q, w=4, z=4, **kw):
        a, b = line("a", *p, width=w), line("b", *q, width=z)
        a["stroke"].update(color="#d55e00", **kw)
        b["stroke"].update(color="#0072b2")
        return [a, b]
    # At one point: along the middle of the angle, whichever is on top
    for flip in (False, True):
        pair = two(((10, 60), (40, 20)), ((40, 20), (70, 60)))
        own = paths(group(*(pair[::-1] if flip else pair), fuse_colors=True))
        over = [painted_in([p], p.fill.color) for p in own]
        seen = {own[1].fill.color: over[1], own[0].fill.color: over[0].difference(over[1])}
        assert seen["#d55e00"].intersection(shapely_box(40.02, 0, 80, 80)).area < 0.05
        assert seen["#0072b2"].intersection(shapely_box(0, 0, 39.98, 80)).area < 0.05
    # On another's side: up to its edge. Crossing: the top one's over the other
    own = paths(group(*two(((10, 40), (90, 40)), ((50, 80), (50, 40)), 6, 4), fuse_colors=True))
    assert same(painted_in(own, "#0072b2"), shapely_box(48, 43, 52, 80)) and same(painted_in(own, "#d55e00"), shapely_box(10, 37, 90, 43))
    own = paths(group(*two(((10, 40), (90, 40)), ((50, 80), (50, 10))), fuse_colors=True))
    assert same(painted_in(own, "#0072b2"), shapely_box(48, 10, 52, 80)) and own[-1].fill.color == "#0072b2"
    # See-through, one is cut off where another is, so neither shows through it
    own = paths(group(*two(((10, 40), (90, 40)), ((50, 80), (50, 10)), opacity=0.5), fuse_colors=True))
    assert painted_in(own, "#d55e00").intersection(painted_in(own, "#0072b2")).area < 0.01


def test_a_callouts_lines_in_their_own_colours_still_join_its_frame():
    rim = {"color": "#000000", "width": 1}
    items = [box("f", 60, 20, 60, 80, fill={"color": "#ffffff"}, stroke=stroke(2, "#cccccc"), outline={**rim, "type": "both_filled"}),
             line("a", (10, 60), (61, 21), width=2, outline=rim), line("b", (10, 62), (61, 99), width=2, outline=rim)]
    items[1]["stroke"]["color"], items[2]["stroke"]["color"] = "#d55e00", "#009e73"
    plain, own = paths(group(*items)), paths(group(*items, fuse_colors=True))
    assert same(ink(plain), ink(own), 0.02)
    assert [p.fill.color for p in own] == ["#ffffff", "#000000", "#d55e00", "#009e73", "#cccccc"]
    assert [p.path.to_svg(3) for p in own[:2]] == [p.path.to_svg(3) for p in plain[:2]]
    # Each is measured as a line by Check
    found = next(p for p in fuse.parts(group(*items, fuse_colors=True)) if p["id"] == "g")["items"]
    assert [p.get("lines") for p in found] == [None, [1.0], [2.0], [2.0], [2.0]]


def test_the_edge_of_it_all():
    got = fuse.outline(group(*mix()))
    area = unary_union([Polygon(r) for r in fuse._rings(got)])
    # (the edge its one freeform has, and as far out as Round joins makes it)
    assert same(area, unary_union(rings(fuse.parts(group(*mix()))[0])))
    assert same(unary_union([Polygon(r) for r in fuse._rings(fuse.outline(group(*mix(), fuse_round=4)))]), unary_union(rings(fuse.parts(group(*mix(), fuse_round=4))[0])))
    # A callout's: the middle of its frame's line, and round the lines that join it
    frame = box("f", 60, 20, 60, 80, fill={"color": "#ffffff"}, stroke=stroke(2), outline={"color": "#000000", "width": 1, "type": "both_filled"})
    flared = fuse.outline(group(frame, line("a", (10, 60), (80, 60), width=4, outline={"color": "#000000", "width": 1})))
    assert same(unary_union([Polygon(r) for r in fuse._rings(flared)]), unary_union([shapely_box(60, 20, 120, 100), shapely_box(10, 58, 60, 62)]))
    # Round the box half its line's width in from what's painted, and as far round the lines (the arrow's sharp tip aside)
    assert same(area.buffer(0.25, join_style="mitre").intersection(shapely_box(0, 0, 130, 100)), ink(paths(group(*mix()))).intersection(shapely_box(0, 0, 130, 100)), 0.02)
    assert fuse.outline({**group(*mix()), "fuse": False}) is None and fuse.outline(group(box("b", 0, 0))) is None
    turned = fuse.outline(group(*[{**it, "rot": 30} if it["type"] == "shape" else it for it in mix()]))
    assert turned and got.to_svg(2) != turned.to_svg(2)


@pytest.mark.parametrize("how", [{}, {"fuse_round": 4}, {"fuse_colors": True}, {"fuse_line": "l", "fuse_colors": True, "fuse_round": 2}])
def test_made_permanent_it_draws_the_same(how):
    label = {"paragraphs": [{"align": "ctr", "runs": [{"t": "Gene", "font": "Helvetica", "size": 8, "color": "#000000"}]}]}
    text = {"id": "t", "type": "shape", "geom": "rect", "textbox": True, "frame": [0, 0, 40, 12], "rot": 0, "text": label}
    for items in (coloured(), [*coloured()[:2], {**coloured()[2], "text": label}, text], [{"id": "in", "type": "group", "rot": 0, "items": coloured()[:2]}, coloured()[2]]):
        g = group(*items, name="Mine", rot=20, **how)
        before = copy.deepcopy(g)
        plain = fuse.permanent(g)
        assert g == before and "fuse" not in json.dumps(plain) and '"lines"' not in json.dumps(plain)
        assert repr(paths(plain)) == repr(paths(g)) and plain["name"] == "Mine"
        assert Api().fuse_permanent(g) == plain
        ids = [it.get("id") for it in plain.get("items", [])]
        assert "g" not in ids and len({i for i in ids if i}) == len([i for i in ids if i])   # (the new ones get theirs in the editor)
        if plain["type"] == "shape":
            assert plain["geom"] == "custom" and plain["rot"] == 0 and text not in items and not how.get("fuse_colors")
        else:
            assert plain["rot"] == 20 and all(it["type"] == "shape" for it in plain["items"])


def test_made_permanent_with_what_doesnt_fuse_and_an_area_fill():
    fill = {"id": "r", "type": "shape", "geom": "region", "frame": [10, 20, 60, 80], "rot": 0, "stroke": None, "fill": {"color": "#88ccee"},
            "region": {"items": ["a", "b", "f"], "seed": [0.8, 0.5]}}
    bar = {"id": "bar", "type": "scalebar", "frame": [0, 0, 20, 2], "length": 1, "unit": "mm"}
    frame = box("f", 60, 20, 60, 80, fill={"color": "#ffffff"}, stroke=stroke(2))
    g = group(frame, fill, line("a", (10, 60), (61, 21), width=2), line("b", (10, 60), (61, 99), width=2), bar)
    plain = fuse.permanent(g)

    def drawn(it):
        resolver = Resolver({"assets": {}})
        resolver.use_page([it])
        return [q for p in resolver.resolve(it).prims for q in (p.prims if isinstance(p, DrawGroup) else [p]) if isinstance(q, DrawPath)]
    assert [(p.path.to_svg(3), p.stroke, p.fill and p.fill.color) for p in drawn(plain)] == [(p.path.to_svg(3), p.stroke, p.fill and p.fill.color) for p in drawn(g)]
    assert [it["type"] for it in plain["items"]].count("scalebar") == 1
    assert "region" not in json.dumps(plain) and plain["items"][-1] == bar
    assert fuse.permanent({**g, "fuse": False}) is None and fuse.permanent(group(box("b", 0, 0), bar)) is None


def freeform(points, **kw):
    cmds = [["M" if i == 0 else "L", *p] for i, p in enumerate(points)] + [["Z"]]
    return {"id": "p", "type": "shape", "geom": "custom", "frame": [20, 20, 100, 100], "rot": 0, "fill": {"color": "#ffd700"}, "stroke": stroke(1),
            "path": {"subpaths": [{"w": 100, "h": 100, "cmds": cmds, "fill": True, "stroke": True}]}, **kw}


ELL = [(0, 0), (40, 0), (40, 60), (100, 60), (100, 100), (0, 100)]


def test_a_freeforms_inward_corners_rounded():
    sharp, soft = paths(freeform(ELL)), paths(freeform(ELL, round_joins=10))
    added = ink(soft).difference(ink(sharp))
    # One corner filled, the rest as they were: what a 10 pt arc leaves of a 10 pt square, at the line's middle
    assert soft[0].path.to_svg(3).count("C") in (1, 2) and ink(sharp).difference(ink(soft)).area < 1e-3
    area = Polygon(fuse._rings(soft[0].path)[0]).area - Polygon(fuse._rings(sharp[0].path)[0]).area
    assert area == pytest.approx(100 * (1 - math.pi / 4), abs=0.05) and added.centroid.distance(Point(62, 78)) < 3
    assert all(r in (None, 0) or repr(paths(freeform(ELL, round_joins=r))) != repr(sharp) for r in (0, None, 1))
    for r in (0, -3, None, "x", float("nan")):
        assert repr(paths(freeform(ELL, round_joins=r))) == repr(sharp), r
    # Too large for the corner it's as round as it can be, and nothing breaks
    assert ink(paths(freeform(ELL, round_joins=500))).area > ink(soft).area
    # Only a freeform has it: a ready-made shape's own drawing doesn't change
    assert repr(paths(box("b", 0, 0, geom="star5", round_joins=5))) == repr(paths(box("b", 0, 0, geom="star5")))


def test_a_freeform_is_rounded_as_what_it_was_made_of_would_be():
    from mosaic.pathfinder import combine
    a, b = box("a", 20, 40, 100, 30, stroke=stroke(1)), box("b", 55, 10, 30, 100, stroke=stroke(1))
    one, live = {**combine([a, b], "unite"), "round_joins": 6}, group(a, b, fuse_round=6)
    assert same(ink(paths(one)), ink(paths(live)), 0.005)
    # So are a hole's corners, all inward ones, and one drawn as two shapes that cross
    hole = freeform([(0, 0), (100, 0), (100, 100), (0, 100)])
    hole["path"]["subpaths"][0]["cmds"] += [["M", 30, 30], ["L", 30, 70], ["L", 70, 70], ["L", 70, 30], ["Z"]]
    d = paths({**hole, "round_joins": 5})[0].path
    assert [s.to_svg(1).count("C") > 0 for s in d.subpaths()] == [False, True]
    # A line in it that doesn't close stays
    hole["path"]["subpaths"][0]["cmds"] += [["M", 0, 50], ["L", 20, 50], ["L", 20, 80]]
    assert "M20 70L40 70L40 100" in paths({**hole, "round_joins": 5})[0].path.to_svg(1)


def test_a_rounded_freeform_everywhere(cache, tmp_path):
    from mosaic import connect
    from mosaic.resolve import item_area, shape_outline
    it = freeform(ELL, round_joins=12, rot=25, flip_h=True)
    want = [p.path.to_svg(2) for p in paths(it)]
    assert item_area(it)[0][0].to_svg(2) == want[0] and shape_outline(it)["fill"][0].count("C") in (1, 2)
    assert connect.shape_sites(it)
    # PowerPoint gets it as drawn, and so does a fused group it's in
    doc = page_with(it)
    export_document(doc, str(tmp_path / "f"), formats=("pptx", "pdf", "svg"), cache=cache)
    with zipfile.ZipFile(tmp_path / "f.pptx") as z:
        xml = etree.fromstring(z.read("ppt/slides/slide1.xml"))
    assert len(xml.findall(f".//{A}custGeom")) == 1 and xml.findall(f".//{A}cubicBezTo")
    back, _ = import_pptx(str(tmp_path / "f.pptx"))[:2]
    assert same(ink(paths(back["pages"][0]["items"][0])), ink(paths(it)), 0.05)
    assert (tmp_path / "f.svg").read_text().count("C") >= 1
    fused_ = group(it, line("l", (0, 100), (30, 100)))
    assert ink(paths(fused_)).covers(ink(paths(it)).buffer(-0.05))


@pytest.mark.parametrize("seed", range(8))
def test_any_mix_keeps_its_outline_whatever_its_colours(seed):
    R = random.Random(seed)
    items = []
    for i in range(R.randint(2, 5)):
        x, y = R.uniform(0, 80), R.uniform(0, 80)
        if R.random() < 0.6:
            items.append(line(f"m{i}", (x, y), (R.uniform(0, 120), R.uniform(0, 120)), width=R.choice([1, 2, 5]), arrow_end=R.choice([None, HEAD])))
            items[-1]["stroke"].update(color=R.choice(["#d55e00", "#0072b2", "#009e73"]), opacity=R.choice([1, 1, 0.5]))
        else:
            items.append(box(f"m{i}", x, y, geom=R.choice(["rect", "ellipse", "triangle"]), rot=R.choice([0, 30]), fill=R.choice([{"color": "#ffd700"}, None])))
    how = {"fuse_round": R.choice([0, 0, 3]), "fuse_line": R.choice([None, "m0"])}
    g = group(*items, **how)
    assert same(ink(paths(g)), ink(paths({**g, "fuse_colors": True})), 0.02)
    plain = fuse.permanent({**g, "fuse_colors": True})
    assert plain and repr(paths(plain)) == repr(paths({**g, "fuse_colors": True}))


def test_round_joins_keep_what_meets_at_a_point():
    # Two diamonds corner to corner, in one outline that touches itself there, and a bar on the first
    diamonds = Path([("M", 0, 20), ("L", 20, 0), ("L", 40, 20), ("L", 60, 0), ("L", 80, 20), ("L", 60, 40), ("L", 40, 20), ("L", 20, 40), ("Z",)])
    bar = Path([("M", 0, 15), ("L", 40, 15), ("L", 40, 10), ("L", 0, 10), ("Z",)])
    each = [make_valid(Polygon(fuse._rings(p)[0])) for p in (diamonds, bar)]
    whole = Path([("M", 0, 20), ("L", 5, 15), ("L", 0, 15), ("L", 0, 10), ("L", 10, 10), ("L", 20, 0), ("L", 30, 10), ("L", 40, 10), ("L", 40, 15),
                  ("L", 35, 15), ("L", 40, 20), ("L", 60, 0), ("L", 80, 20), ("L", 60, 40), ("L", 40, 20), ("L", 20, 40), ("Z",)])
    got = unary_union([make_valid(Polygon(r)) for r in fuse._rings(fuse.rounded(whole, each, 1.0))])
    assert unary_union(each).difference(got).area < 0.01 and got.area > unary_union(each).area + 0.3
    assert got.contains(Point(60, 20))


@pytest.mark.parametrize("colors", [False, True])
@pytest.mark.parametrize("seed", range(12))
def test_a_dotted_line_fused_keeps_every_dot(seed, colors):
    """A dotted line in a fused group: each of its dots is a piece of the outline, those at its ends and on
    its bends too (dashes.py left some out until 22 Dec 2026), in its own colour or the group's."""
    rnd = random.Random(seed)
    pts = [[20 + 60 * k, 40 + rnd.uniform(-25, 25)] for k in range(rnd.choice([2, 3, 4]))]
    line = {"id": "d", "type": "line", "points": pts, "curve": seed % 3 == 0, "arrow_start": None, "arrow_end": None,
            "stroke": {"color": "#d55e00", "width": 2, "dash": "dot", "cap": "round", "join": "round", "opacity": 1}}
    box = {"id": "b", "type": "shape", "geom": "rect", "frame": [20, 200, 50, 30], "rot": 0, "fill": {"color": "#ffd700", "opacity": 1},
           "stroke": {"color": "#000000", "width": 0.5, "dash": "solid", "cap": "flat", "join": "miter", "opacity": 1}}
    r = Resolver({})
    r.use_page([line])
    dots = sum(1 for k, *_ in line_sites(r.resolve(line).prims) if k.endswith("m"))
    group = {"id": "g", "type": "group", "fuse": True, "items": [line, box], **({"fuse_colors": True} if colors else {})}
    assert dots > 3 and len([s for s in fuse.outline(group).subpaths() if s.segs]) == dots + 1
    if colors:
        own = next(p for p in fuse.permanent(group)["items"] if (p.get("fill") or {}).get("color") == "#d55e00")
        assert sum(1 for sub in own["path"]["subpaths"] for c in sub["cmds"] if c[0] == "M") == dots


# Keep each line's dashes (fuse_dashes) ---------------------------------------------------------------

def _dash_golden():
    import sys
    import os
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import fuse_dashes_golden
    return fuse_dashes_golden


@pytest.mark.parametrize("name", sorted(_dash_golden().cases()))
def test_groups_dashed_differently_draw_as_before_without_it(name):
    """Made before Keep each line's dashes (no key), or with it off, a group draws as main drew it."""
    g = _dash_golden()
    import fuse_pictures_golden as base
    items, how = g.cases()[name]
    was = json.load(open(g.GOLDEN))[name]
    assert base.drawn(items, **how) == was and base.drawn(items, **how, fuse_dashes=False) == was


def zoom_ink(how):
    """A hand-built zoom callout fused (fuse_dashes_golden.zoom_callout): its white and its black ink."""
    items = _dash_golden().zoom_callout()
    drawn = paths(group(*items, **how))
    return items, drawn, ink([p for p in drawn if p.fill and p.fill.color == "#ffffff"]), ink([p for p in drawn if p.fill and p.fill.color == "#000000"])


def test_a_zoom_callout_keeps_the_small_boxs_dashes():
    items, drawn, white, black = zoom_ink({"fuse_dashes": True})
    small = shapely_box(159.62, 27.99, 167.11, 35.17).buffer(1.0)
    parts = getattr(white, "geoms", [white])
    # The frame and the connectors (with the dashes they meet) as they were; round the small box, its dashes
    dashes, rest = [p for p in parts if small.contains(p)], [p for p in parts if not small.contains(p)]
    alone = [p for p in paths(items[0]) if p.stroke]   # (the box on its own: its dashes as laid out)
    assert len(rest) == 3 and len(dashes) >= 6 and len(dashes) >= len(fuse._rings(alone[0].path)) - 4
    for x, y in ((220, 2.66), (269.69, 30), (171.5, 16.7), (171.6, 45.3)):   # (the frame's top and right, along each connector)
        assert white.distance(Point(x, y)) < 0.05
    # Without it, the small box is solid: one with the connector that meets it
    assert len(getattr(zoom_ink({})[2], "geoms", [])) == 3
    # One outline band round the solid line work, with none of it across the white where the connectors meet the boxes
    band = sorted(getattr(black, "geoms", [black]), key=lambda p: -p.area)[0]
    for x, y in ((220, 2.66 - 0.6), (171.5 + 0.6, 16.7 + 0.25), (171.6 - 0.55, 45.3 + 0.25)):
        assert band.distance(Point(x, y)) < 0.1
    order = [p.fill.color for p in drawn if isinstance(p, DrawPath) and p.fill]
    assert max(i for i, c in enumerate(order) if c == "#000000") < min(i for i, c in enumerate(order) if c == "#ffffff")   # (the white over it all)
    # The connectors and the frame stay solid: no gap along them
    for a, b in (((168.5, 24.5), (174.5, 9.1)), ((168.6, 38.8), (174.5, 51.6)), ((190, 2.66), (250, 2.66))):
        assert white.buffer(0.01).contains(LineString([a, b]))


def test_kept_dashes_change_nothing_where_theyre_all_alike():
    items = mix()
    def bare(drawn):
        return [re.sub(r" at 0x[0-9a-f]+", "", repr(p)) for p in drawn]
    assert bare(paths(group(*items, fuse_dashes=True))) == bare(paths(group(*items)))
    dashed = [box("a", 10, 10, stroke=stroke(1, dash="dash")), box("b", 40, 20, stroke=stroke(1, dash="dash"))]
    assert bare(paths(group(*dashed, fuse_dashes=True))) == bare(paths(group(*dashed)))


def test_kept_dashes_left_on_once_theyre_alike_again():
    """The editor turns Keep each line's dashes on when one member's dashes are changed after fusing (fuse.js keepDashes) and
    never turns it off again: with the members dashed alike once more, a picture's border among them, or Round joins, it
    draws just as without it."""
    doc = {"assets": {"a": {"size_pt": [120.0, 80.0]}}}
    def bare(drawn):
        return [re.sub(r" at 0x[0-9a-f]+", "", repr(p)) for p in drawn]
    for kind in ("solid", "dash", "sysDot"):
        photo = {"id": "p", "type": "picture", "asset": "a", "frame": [20, 20, 60, 40], "rot": 0, "crop": [0, 0, 0, 0],
                 "border": {"color": "#000000", "width": 1, "dash": kind}}
        items = [photo, box("b", 60, 40, 40, 30, fill=None, stroke=stroke(1, dash=kind)), line("l", (100, 55), (140, 55), width=1, stroke=stroke(1, dash=kind))]
        assert bare(paths(group(*items, fuse_dashes=True), doc)) == bare(paths(group(*items), doc))
        zoom = [{**it, "stroke": {**{k: v for k, v in it["stroke"].items() if k != "dash_spacing"}, "dash": kind}} for it in _dash_golden().zoom_callout()]
        for how in ({}, {"fuse_round": 1.5}):
            assert bare(paths(group(*zoom, fuse_dashes=True, **how))) == bare(paths(group(*zoom, **how)))


def test_a_filled_box_and_a_dashed_frame_keep_their_own():
    g = group(box("b", 10, 10), box("f", 30, 25, fill=None, stroke=stroke(1, dash="dash")), fuse_dashes=True)
    drawn = paths(g)
    line_ = ink([p for p in drawn if p.fill and p.fill.color == "#000000"])
    # The filled box's own edges solid all along; the frame's dashed
    assert line_.buffer(0.01).contains(LineString([(10, 12), (10, 38)])) and line_.buffer(0.01).contains(LineString([(12, 10), (48, 10)]))
    right = line_.intersection(shapely_box(69, 27, 71, 53))
    assert len(getattr(right, "geoms", [right])) >= 3
    assert ink([p for p in drawn if p.fill and p.fill.color == "#ffd700"]).contains(Point(20, 20))


def test_a_dotted_photo_border_and_a_solid_frame():
    doc = {"assets": {"a": {"size_pt": [120.0, 80.0]}}}
    photo = {"id": "p", "type": "picture", "asset": "a", "frame": [20, 20, 60, 40], "rot": 0, "crop": [0, 0, 0, 0],
             "border": {"color": "#000000", "width": 1, "dash": "sysDot", "cap": "round"}}
    g = group(photo, box("b", 60, 40, 40, 30, fill=None, stroke=stroke(1)), fuse_dashes=True)
    line_ = ink([p for p in paths(g, doc) if isinstance(p, DrawPath) and p.fill and p.fill.color == "#000000"])
    top = line_.intersection(shapely_box(22, 19, 78, 21))
    assert len(getattr(top, "geoms", [top])) >= 10   # (dots along the photo)
    assert line_.buffer(0.01).contains(LineString([(100, 42), (100, 68)]))   # (the frame solid)
    assert line_.intersection(shapely_box(22, 22, 78, 58)).area < 1e-6   # (nothing over the photo)


def test_kept_dashes_with_round_joins_and_made_permanent():
    items = _dash_golden().zoom_callout()
    for how in ({"fuse_dashes": True, "fuse_round": 1.5}, {"fuse_dashes": True, "fuse_colors": True}, {"fuse_dashes": True}):
        g = group(*items, name="Callout", **how)
        assert paths(g)
        plain = fuse.permanent(g)
        assert '"fuse' not in json.dumps(plain) and re.sub(" at 0x[0-9a-f]+", "", repr(paths(plain))) == re.sub(" at 0x[0-9a-f]+", "", repr(paths(g)))


def test_kept_dashes_in_every_export(cache, tmp_path):
    doc = page_with(group(*[{**it, **({"frame": [it["frame"][0] - 150, it["frame"][1] + 20, *it["frame"][2:]]} if "frame" in it else
                                     {"points": [[x - 150, y + 20] for x, y in it["points"]]})} for it in _dash_golden().zoom_callout()],
                          fuse_dashes=True))
    doc["pages"][0]["background"] = "#8899aa"
    res = export_document(doc, str(tmp_path / "out"), formats=("svg", "pdf", "png", "pptx"), dpi=576, transparent=False, cache=cache)
    assert not res.get("errors")
    with Image.open(tmp_path / "out.png") as im:
        rgb = im.convert("RGB")
    # Along the small box's left side: white dashes, their black outlines between them
    seen = [rgb.getpixel((round((159.62 - 150) * 8), round((y + 20) * 8))) for y in [28.5 + 0.05 * k for k in range(120)]]
    runs = [c for i, c in enumerate(seen) if c in ((255, 255, 255), (0, 0, 0)) and (i == 0 or seen[i - 1] != c)]
    assert len([c for i, c in enumerate(runs) if i == 0 or runs[i - 1] != c]) >= 4
    with zipfile.ZipFile(tmp_path / "out.pptx") as z:
        slide = z.read("ppt/slides/slide1.xml").decode()
    assert slide.count("<a:custGeom") >= 2


# Keep each shape's line and fill (fuse_lines, fuse_fills) ---------------------------------------------------

def _own_golden():
    import sys
    import os
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import fuse_own_golden
    return fuse_own_golden


@pytest.mark.parametrize("name", sorted(_own_golden().cases()))
def test_groups_lined_and_filled_differently_draw_as_before_without_them(name):
    """Made before Keep each shape's line and fill (no keys), or with them off, a group draws as main drew it; with them on,
    as it was first drawn so."""
    g = _own_golden()
    import fuse_pictures_golden as base
    items, how = g.cases()[name]
    data = json.load(open(g.GOLDEN))
    assert base.drawn(items, **how) == data["before"][name]
    assert base.drawn(items, **how, fuse_lines=False, fuse_fills=False) == data["before"][name]
    assert base.drawn(items, **how, fuse_lines=True, fuse_fills=True) == data["own"][name]


def _two_boxes(**how):
    return group(box("a", 10, 10, 50, 40, stroke=stroke(1)), box("b", 40, 30, 50, 40, fill={"color": "#88ccee"}, stroke=stroke(3, "#d55e00")), **how)


def _inked(drawn, color):
    return ink([p for p in drawn if isinstance(p, DrawPath) and p.fill and str(p.fill.color).lower() == color])


def test_own_lines_and_fills_change_nothing_where_theyre_alike():
    def bare(drawn):
        return [re.sub(r" at 0x[0-9a-f]+", "", repr(p)) for p in drawn]
    for items in (mix(), [box("a", 10, 10), box("b", 30, 20)], _dash_golden().zoom_callout()):
        for how in ({}, {"fuse_round": 1.5}, {"fuse_dashes": True}):
            assert bare(paths(group(*items, fuse_lines=True, fuse_fills=True, **how))) == bare(paths(group(*items, **how)))


def test_each_shape_keeps_its_own_line():
    drawn = paths(_two_boxes(fuse_lines=True))
    black, orange = _inked(drawn, "#000000"), _inked(drawn, "#d55e00")
    # The bottom box's own thin black line along its own part, the top box's thick orange one along its
    assert black.buffer(0.01).contains(LineString([(10, 15), (10, 45)])) and black.buffer(0.01).contains(LineString([(15, 10), (55, 10)]))
    assert orange.buffer(0.01).contains(LineString([(90, 35), (90, 65)])) and orange.buffer(0.01).contains(LineString([(45, 70), (85, 70)]))
    assert not black.intersects(Point(90, 50)) and not orange.intersects(Point(10, 30))
    assert black.contains(Point(10.4, 30)) and not black.contains(Point(10.6, 30))     # (1 pt wide)
    assert orange.contains(Point(91.4, 50)) and not orange.contains(Point(91.6, 50))   # (3 pt wide)
    # Inside, where they overlap, no line; the fill is the top one's, as without it
    assert not (black | orange).intersects(Point(50, 40)) and _inked(drawn, "#88ccee").contains(Point(20, 20))
    # Without it, the top box's line all round
    one = [p for p in paths(_two_boxes()) if isinstance(p, DrawPath) and p.stroke]
    assert [(p.stroke.color, p.stroke.width) for p in one] == [("#d55e00", 3)]


def test_each_shape_keeps_its_own_fill():
    drawn = paths(_two_boxes(fuse_fills=True))
    yellow, blue = _inked(drawn, "#ffd700"), _inked(drawn, "#88ccee")
    assert yellow.contains(Point(20, 20)) and blue.contains(Point(80, 60))
    # (where they overlap, the top one's: the yellow runs on under the blue, opaque, so no seam shows)
    order = [str(p.fill.color).lower() for p in drawn if isinstance(p, DrawPath) and p.fill]
    assert blue.contains(Point(50, 40)) and order.index("#88ccee") > order.index("#ffd700")
    assert [(p.stroke.color, p.stroke.width) for p in drawn if isinstance(p, DrawPath) and p.stroke] == [("#d55e00", 3)]   # (one line, without fuse_lines)
    # An empty box among them stays open, as without it
    open_ = paths(group(box("a", 10, 10, 50, 40, fill=None, stroke=stroke(1)), box("b", 40, 30, 50, 40, fill={"color": "#88ccee"}, stroke=stroke(3, "#d55e00")),
                        box("c", 100, 30, 20, 20, fill={"color": "#ffd700"}, stroke=stroke(1)), fuse_fills=True, fuse_lines=True))
    assert not ink([p for p in open_ if isinstance(p, DrawPath) and p.fill]).contains(Point(20, 20))


def test_own_lines_with_a_photo_dashes_and_round_joins():
    doc = {"assets": {"a": {"size_pt": [120.0, 80.0]}}}
    photo = {"id": "p", "type": "picture", "asset": "a", "frame": [10, 10, 50, 40], "rot": 0, "crop": [0, 0, 0, 0], "border": {"color": "#009e73", "width": 2}}
    b = box("b", 40, 30, 50, 40, fill={"color": "#88ccee"}, stroke=stroke(3, "#d55e00"))
    drawn = paths(group(photo, b, fuse_lines=True), doc)
    assert _inked(drawn, "#009e73").buffer(0.01).contains(LineString([(10, 15), (10, 45)])) and _inked(drawn, "#d55e00").contains(Point(91.4, 50))
    # A dashed box keeps its dashes in its own colour; the other's stays solid in its
    dashed = paths(group(box("a", 10, 10, 50, 40, stroke=stroke(1, "#0072b2", dash="dash")), b, fuse_lines=True, fuse_dashes=True))
    left = _inked(dashed, "#0072b2").intersection(shapely_box(9, 12, 11, 48))
    assert len(getattr(left, "geoms", [left])) >= 3 and _inked(dashed, "#d55e00").buffer(0.01).contains(LineString([(90, 35), (90, 65)]))
    for how in ({"fuse_round": 2}, {"fuse_dashes": "joins"}):
        drawn = paths(_two_boxes(fuse_lines=True, fuse_fills=True, **how))
        assert _inked(drawn, "#000000").contains(Point(10.4, 30)) and _inked(drawn, "#d55e00").contains(Point(91.4, 50))


def test_own_lines_and_fills_made_permanent_and_in_every_export(cache, tmp_path):
    g = _two_boxes(fuse_lines=True, fuse_fills=True, name="Pair")
    plain = fuse.permanent(g)
    assert '"fuse' not in json.dumps(plain) and re.sub(" at 0x[0-9a-f]+", "", repr(paths(plain))) == re.sub(" at 0x[0-9a-f]+", "", repr(paths(g)))
    doc = page_with(g)
    res = export_document(doc, str(tmp_path / "out"), formats=("svg", "pdf", "png", "pptx"), dpi=288, transparent=False, cache=cache)
    assert not res.get("errors")
    with Image.open(tmp_path / "out.png") as im:
        rgb = im.convert("RGB")

    def at(x, y):
        return rgb.getpixel((round(x * 4), round(y * 4)))
    assert at(10, 30) == (0, 0, 0) and at(90.5, 50) == (213, 94, 0) and at(20, 20) == (255, 215, 0) and at(50, 40) == (136, 204, 238)
    svg = (tmp_path / "out.svg").read_text()
    assert "#d55e00" in svg.lower() and "#ffd700" in svg.lower()
    with zipfile.ZipFile(tmp_path / "out.pptx") as z:
        slide = z.read("ppt/slides/slide1.xml").decode()
    assert slide.count("<a:custGeom") >= 3 and "D55E00" in slide.upper()


# Kept dashes laid out two ways, and parts of the line left out (fuse_dashes, fuse_hide: fuselines.py) --------

def dashed_box_and_lines(**how):
    """A dashed frame with a line leaving its right side and one its bottom (neither in the middle), black with no outline."""
    return group(box("f", 30, 25, fill=None, stroke=stroke(1, dash="dash")), line("l", (70, 36), (100, 36), width=1),
                 line("m", (44, 55), (44, 80), width=1), **how)


def same_ink(a, b):
    """Two areas the same but for slivers of their curves drawn as lines (none of it 0.02 pt wide)."""
    return a.symmetric_difference(b).buffer(-0.01).area < 1e-6


def black(drawn):
    return ink([p for p in drawn if isinstance(p, DrawPath) and ((p.fill and p.fill.color == "#000000") or (p.stroke and p.stroke.color == "#000000"))])


def test_kept_dashes_as_they_were_lie_where_they_do_alone():
    g = dashed_box_and_lines(fuse_dashes=True)
    alone, lines = ink(paths(g["items"][0])), unary_union([ink(paths(it)) for it in g["items"][1:]]).buffer(0.6)
    got = black(paths(g))
    near = shapely_box(29, 24, 71, 56).difference(lines)
    assert same_ink(alone.intersection(near), got.intersection(near))
    assert len(getattr(alone.intersection(near), "geoms", [])) >= 20
    # The zoom callout's small box: its dashes just where they are on its own, away from the connectors
    items, drawn, white, _ = zoom_ink({"fuse_dashes": True})
    by_itself = ink([p for p in paths(items[0]) if p.stroke and p.stroke.color == "#ffffff"])
    off = shapely_box(158, 26, 169, 37).difference(unary_union([ink([p for p in paths(it) if p.stroke]) for it in items[2:]]).buffer(0.8))
    assert same_ink(by_itself.intersection(off), white.intersection(off))


def _extent(shape, at, step, most=6.0):
    """How far a shape runs from a point, in steps along a direction."""
    n = 0
    while n * 0.02 < most and shape.contains(Point(at[0] + step[0] * n * 0.02, at[1] + step[1] * n * 0.02)):
        n += 1
    return n * 0.02


def test_kept_dashes_spaced_to_the_joins_centre_a_dash_on_each():
    got = black(paths(dashed_box_and_lines(fuse_dashes="joins")))
    # Along the right side, either side of where the line leaves it (x 69.7: the side's own line, short of the line's start)
    up, down = _extent(got, (69.7, 36), (0, -1)), _extent(got, (69.7, 36), (0, 1))
    assert up > 0.8 and abs(up - down) < 0.05
    left, right = _extent(got, (44, 54.7), (-1, 0)), _extent(got, (44, 54.7), (1, 0))
    assert left > 0.8 and abs(left - right) < 0.05
    # Still dashed between, and the lines solid
    assert len(getattr(got.intersection(shapely_box(29, 24, 71, 26)), "geoms", [])) >= 4
    assert got.buffer(0.01).contains(LineString([(71, 36), (99, 36)])) and got.buffer(0.01).contains(LineString([(44, 56), (44, 79)]))


def test_groups_kept_dashes_before_these_draw_as_they_were():
    """fuse_dashes true (as saved before the two layouts) is As they were; "joins" lays them out differently."""
    a, b = black(paths(dashed_box_and_lines(fuse_dashes=True))), black(paths(dashed_box_and_lines(fuse_dashes="joins")))
    assert a.symmetric_difference(b).area > 0.5


def callout_group(**how):
    return group(*_dash_golden().zoom_callout(), **how)


def test_open_between_the_lines_opens_the_big_box_where_the_connectors_come():
    from mosaic import fuselines
    g = callout_group(fuse_dashes=True)
    c = fuselines.choices(g)
    assert {m["id"]: m["open"] for m in c["members"]} == {"rr70": "off", "rr71": "off"}
    hide = fuselines.edit(g, {"open": ["rr71", True]})
    assert hide == [["rr71", "sc77", "sc76"]]
    drawn = paths({**g, "fuse_hide": hide})
    white = ink([p for p in drawn if p.fill and p.fill.color == "#ffffff"])
    dark = ink([p for p in drawn if p.fill and p.fill.color == "#000000"])
    # The big box's left side gone, line and outline; its top, right and bottom as they were
    for y in (12, 30, 48):
        assert white.distance(Point(175.71, y)) > 0.6 and dark.distance(Point(175.71, y)) > 0.3
    for x, y in ((220, 2.66), (269.69, 30), (220, 57.37)):
        assert white.distance(Point(x, y)) < 0.05
    # Each connector runs on into the box's line: one white line from the connector to the box's top (or bottom)
    for a, b in (((171.5, 16.7), (220, 2.66)), ((171.6, 45.3), (220, 57.37))):
        part = next(p for p in getattr(white, "geoms", [white]) if p.distance(Point(*a)) < 0.05)
        assert part.distance(Point(*b)) < 0.05
    # The small box whole, as on its own
    by_itself = ink([p for p in paths(g["items"][0]) if p.stroke and p.stroke.color == "#ffffff"])
    off = shapely_box(158, 26, 169, 37).difference(unary_union([ink([p for p in paths(it) if p.stroke]) for it in g["items"][2:]]).buffer(0.8))
    assert same_ink(by_itself.intersection(off), white.intersection(off))
    # Ticked again on the small box (no two lines come to it from one thing), nothing's left out there
    assert fuselines.choices({**g, "fuse_hide": hide})["members"][1]["open"] == "on"
    assert fuselines.edit({**g, "fuse_hide": hide}, {"open": ["rr71", False]}) == []


def test_leaving_out_a_side_a_part_and_showing_all_lines():
    from mosaic import fuselines
    g = dashed_box_and_lines()
    c = fuselines.choices(g)
    names = {(p["from"], p["to"]): p["name"] for p in c["pieces"]}
    assert names[(7, 1)] == "Left side of Rectangle" and names[(3, "l")] == "Part of the right side of Rectangle"
    # A part: its half of the right side, above the line
    hide = fuselines.edit(g, {"piece": ["f", 3, "l"]})
    assert hide == [["f", 3, "l"]]
    side = {x["side"]: x["state"] for x in fuselines.choices({**g, "fuse_hide": hide})["members"][0]["sides"]}
    assert side == {"Top": "on", "Right": "mixed", "Bottom": "on", "Left": "on"}
    got = black(paths({**g, "fuse_hide": hide}))
    assert got.distance(Point(70, 30)) > 0.4 and got.intersection(shapely_box(69, 37, 71, 54)).area > 0.5
    # Clicked again it's back; a whole side, by its button; then all of it again
    assert fuselines.edit({**g, "fuse_hide": hide}, {"piece": ["f", 3, "l"]}) == []
    hide = fuselines.edit(g, {"side": ["f", 3, True]})
    got = black(paths({**g, "fuse_hide": hide}))
    assert got.distance(Point(30, 40)) > 0.4 and got.distance(Point(50, 25)) < 0.6
    assert {x["side"]: x["state"] for x in fuselines.choices({**g, "fuse_hide": hide})["members"][0]["sides"]}["Left"] == "off"
    assert fuselines.edit({**g, "fuse_hide": hide}, {"all": True}) == []
    # Left out, the ends of the line round it close off as its line's ends do; the fill is as it was
    filled = group(box("b", 30, 25), line("l", (70, 40), (100, 40), width=1), fuse_hide=[["b", 7, 1]])
    drawn = paths(filled)
    assert ink([p for p in drawn if isinstance(p, DrawPath) and p.fill and p.fill.color == "#ffd700"]).contains(Point(31, 40))


def test_left_out_sides_go_with_the_object_turned_moved_and_resized():
    from mosaic import fuselines
    t = box("t", 30, 25, fill=None, stroke=stroke(1), rot=90)
    g = group(t, line("l", (65, 40), (100, 40), width=1))
    sides = {x["side"]: x["own"] for x in fuselines.choices(g)["members"][0]["sides"]}
    assert sides == {"Top": 3, "Right": 0, "Bottom": 1, "Left": 2}   # (sides as they are on the page)
    hide = fuselines.edit(g, {"side": ["t", sides["Left"], True]})
    got = black(paths({**g, "fuse_hide": hide}))
    assert got.distance(Point(35, 40)) > 0.4 and got.distance(Point(65, 30)) < 0.6 and got.distance(Point(50, 20)) < 0.6
    # Moved and made bigger, the same side stays out
    big = {**g, "fuse_hide": hide, "items": [{**t, "frame": [60, 45, 60, 40]}, line("l", (110, 65), (140, 65), width=1)]}
    got = black(paths(big))
    assert got.distance(Point(70, 65)) > 0.4 and got.distance(Point(90, 35)) < 0.6


def test_a_picture_borders_side_left_out():
    from mosaic import fuselines
    doc = {"assets": {"a": {"size_pt": [120.0, 80.0]}}}
    photo = {"id": "p", "type": "picture", "asset": "a", "frame": [20, 20, 60, 40], "rot": 0, "crop": [0, 0, 0, 0],
             "border": {"color": "#000000", "width": 1, "dash": "solid"}}
    g = group(photo, box("b", 60, 40, 40, 30, fill=None, stroke=stroke(1)))
    m = {x["id"]: x for x in fuselines.choices(g)["members"]}
    assert [x["side"] for x in m["p"]["sides"]] == ["Top", "Right", "Bottom", "Left"]
    hide = fuselines.edit(g, {"side": ["p", 0, True]})
    got = black(paths({**g, "fuse_hide": hide}, doc))
    assert got.intersection(shapely_box(22, 19, 78, 21)).area < 1e-6 and got.buffer(0.01).contains(LineString([(20, 25), (20, 55)]))


def test_left_out_lines_made_permanent_and_in_every_export(cache, tmp_path):
    hide = [["rr71", "sc77", "sc76"]]
    g = callout_group(fuse_dashes=True, fuse_hide=hide)
    plain = fuse.permanent(g)
    assert '"fuse' not in json.dumps(plain) and re.sub(" at 0x[0-9a-f]+", "", repr(paths(plain))) == re.sub(" at 0x[0-9a-f]+", "", repr(paths(g)))
    moved = [{**it, **({"frame": [it["frame"][0] - 150, it["frame"][1] + 20, *it["frame"][2:]]} if "frame" in it else
                       {"points": [[x - 150, y + 20] for x, y in it["points"]]})} for it in g["items"]]
    doc = page_with({**g, "items": moved})
    doc["pages"][0]["background"] = "#8899aa"
    res = export_document(doc, str(tmp_path / "out"), formats=("svg", "pdf", "png", "pptx"), dpi=576, transparent=False, cache=cache)
    assert not res.get("errors")
    with Image.open(tmp_path / "out.png") as im:
        rgb = im.convert("RGB")
    at = lambda x, y: rgb.getpixel((round((x - 150) * 8), round((y + 20) * 8)))   # noqa: E731
    assert at(175.71, 30) == (0x88, 0x99, 0xaa) and at(220, 2.66) == (255, 255, 255)
    svg = (tmp_path / "out.svg").read_text()
    assert "<path" in svg
    with zipfile.ZipFile(tmp_path / "out.pptx") as z:
        assert z.read("ppt/slides/slide1.xml").decode().count("<a:custGeom") >= 2
    # The same in the PDF as on the page: nothing drawn along the left side
    with pikepdf.open(tmp_path / "out.pdf") as pdf:
        assert len(pdf.pages) == 1


def test_a_zoom_callouts_small_box_keeps_its_right_side_with_one_or_both_connectors():
    """Fused with one connector or both, the big frame in or out, the small box's right side (between where they leave
    it) has all its dashes, as on its own (a report of it going: not seen here, nor in the editor's drawing)."""
    z = {it["id"]: it for it in _dash_golden().zoom_callout()}
    def white(drawn):
        return ink([p for p in drawn if isinstance(p, DrawPath) and ((p.fill and p.fill.color == "#ffffff") or (p.stroke and p.stroke.color == "#ffffff"))])
    side = shapely_box(166.4, 28.6, 167.8, 34.6)
    alone = white(paths(z["rr70"])).intersection(side)
    assert len(getattr(alone, "geoms", [alone])) >= 3
    for ids in (["rr70", "sc76", "sc77"], ["rr70", "sc76"], ["rr70", "sc77"], ["rr71", "rr70", "sc76", "sc77"], ["rr71", "rr70", "sc77"]):
        for how in ({}, {"fuse_dashes": True}, {"fuse_dashes": "joins"}):
            got = white(paths(group(*[z[i] for i in ids], **how))).intersection(side)
            if how.get("fuse_dashes") == "joins":   # (laid out again: still dashed, all of it there)
                assert len(getattr(got, "geoms", [got])) >= 2, (ids, how)
            elif how or "rr71" not in ids:
                assert same_ink(alone, got), (ids, how)


def zoom_with_fill(**how):
    """A hand-built zoom callout with an area fill between its parts, as a group of them was saved: the fill first (the
    wedge between the small dashed box's right side, the two connectors and the big box's left side; no line, a grey
    gradient), the big box, the small box, and the connectors linked to the small box's corners (sites c2, c1), each
    white 0.75 pt with a black 0.5 pt outline."""
    white = {"color": "#ffffff", "width": 0.75, "dash": "solid", "cap": "round", "join": "miter", "opacity": 1}
    edge = {"color": "#000000", "width": 0.5, "opacity": 1}
    def rr(id_, frame, adj, **kw):
        return {"id": id_, "type": "shape", "geom": "roundRect", "frame": frame, "rot": 0, "flip_h": False, "flip_v": False,
                "stroke": dict(white), "fill": None, "arrow_start": None, "arrow_end": None, "adj": {"adj": adj},
                "outline": dict(edge), **kw}
    grey = {"color": "#d1d1d1", "opacity": 1, "gradient": {"type": "linear", "angle": 0, "scaled": False,
                                                            "stops": [{"pos": 0.2, "color": "#d1d1d1", "opacity": 0.75},
                                                                      {"pos": 1, "color": "#ffffff", "opacity": 1}]}}
    fill = {"id": "zwF", "type": "shape", "geom": "region", "region": {"items": ["zwS", "zwB", "zwC1", "zwC2"],
                                                                        "seed": [0.107128827, 0.528429664]},
            "frame": [166.7987, 5.232, 9.2111, 49.5315], "rot": 0, "stroke": None, "fill": grey}
    big = rr("zwB", [175.71150611839147, 2.663307086614175, 93.98273117480184, 54.71464774572415], 0.075)
    small = rr("zwS", [159.62075718613787, 27.986315501435488, 7.493364447440438, 7.179668991988846], 0.15,
               stroke={**white, "dash": "dash", "dash_spacing": 0.7})
    low = line("zwC2", (166.7986901794165, 34.85055303926252), (176.00905739894165, 54.7996527946858), stroke=dict(white),
               outline=dict(edge), start_link={"item": "zwS", "site": "c2"})
    high = line("zwC1", (166.7986901794165, 28.3017469555973), (176.00844801236852, 5.232014809959548), stroke=dict(white),
                outline=dict(edge), start_link={"item": "zwS", "site": "c1"})
    return group(fill, big, small, low, high, **how)


def on_page(it):
    """What an item draws on a page of its own, its groups opened up (an area fill is made from the lines round it there)."""
    def flat(prims):
        return [q for p in prims for q in (flat(p.prims) if isinstance(p, DrawGroup) else [p])]
    resolver = Resolver({"assets": {}})
    resolver.use_page([it])
    return flat(resolver.resolve(it).prims)


def white(drawn):
    return ink([p for p in drawn if isinstance(p, DrawPath) and ((p.fill and p.fill.color == "#ffffff") or (p.stroke and p.stroke.color == "#ffffff"))])


def grey(drawn):
    """What gradient fills (the area fills here) paint."""
    return ink([p for p in drawn if isinstance(p, DrawPath) and p.fill and p.fill.gradient])


def test_an_area_fill_in_a_fused_zoom_callout_takes_no_line_away():
    """An area fill has no line of its own and takes none away. Fused, kept dashes or not, the small dashed box is drawn
    all round (its right side too, along the fill), each dash in its black outline all round; the big box's left side
    between the connectors is drawn too; the lines are those of the group without the fill, the fill under them from the
    small box's side. Open between the lines on the big box makes the look it had when the fill took that side: open,
    the connectors running into the box, the fill as it was."""
    x = 159.62075718613787 + 7.493364447440438    # (the small box's right side)
    g = zoom_with_fill()
    alone = on_page({**g, "fuse": False})
    assert grey(alone).area > 100
    side = shapely_box(x - 0.6, 28.9, x + 0.6, 34.2)   # (between where the connectors leave it)
    left = Point(175.7115, 30.0)                       # (the big box's left side, between the connectors)
    near = shapely_box(158, 26, x + 0.6, 37).difference(unary_union([ink(on_page(it)) for it in g["items"][3:]]).buffer(0.8))
    bare = {**g, "items": g["items"][1:]}
    for how in ({"fuse_dashes": True}, {"fuse_dashes": "joins"}, {}):
        drawn = on_page({**g, **how})
        got, dark = white(drawn), black(drawn)
        on = got.intersection(side)
        assert len(getattr(on, "geoms", [on])) >= 2 and on.area > 0.4 * side.area * 0.75 / 1.2, how
        # Each dash on that side in its black outline, on the fill's side as well
        for dash in getattr(on, "geoms", [on]):
            assert dash.buffer(0.45).difference(dash.buffer(0.05)).difference(dark).area < 0.02, how
        # As on its own, away from the connectors
        if how.get("fuse_dashes") is True:
            assert same_ink(white(alone).intersection(near), got.intersection(near)), how
            assert same_ink(dark.intersection(near), black(alone).intersection(near).union(dark.intersection(near))), how
        # The fill: drawn first, under the lines, from the box's right side; the lines as without it
        assert isinstance(drawn[0], DrawPath) and drawn[0].fill and drawn[0].fill.gradient, how
        assert grey(drawn).distance(Point(x + 0.05, 31.5)) < 1e-3 and not grey(drawn).contains(Point(x - 0.2, 31.5)), how
        assert [p.path.to_svg(3) for p in drawn[1:]] == [p.path.to_svg(3) for p in on_page({**bare, **how})], how
        # The big box's left side between the connectors is drawn
        assert got.contains(left) and dark.contains(Point(left.x - 0.6, left.y)) and dark.contains(Point(left.x + 0.6, left.y)), how
        # Open between the lines on the big box: open there, as when the fill took it; the rest, and the fill, as they were
        opened = {**g, **how, "fuse_hide": fuselines.edit({**g, **how}, {"open": ["zwB", True]})}
        assert opened["fuse_hide"] == [["zwB", "zwC2", "zwC1"]], how
        shut = on_page(opened)
        lit, rim = white(shut), black(shut)
        assert lit.distance(left) > 0.4 and rim.distance(left) > 0.4 and lit.contains(Point(222.7, 2.66)) and lit.contains(Point(222.7, 57.38)), how
        assert lit.intersection(side).area == pytest.approx(on.area, abs=1e-6), how
        assert grey(shut).symmetric_difference(grey(drawn)).area < 1e-6, how
        # (the connectors run on into the box's rounded corners: no gap between them)
        for end in ((176.00844801236852, 5.232014809959548), (176.00905739894165, 54.7996527946858)) if how else ():
            assert lit.buffer(0.01).contains(Point(end).buffer(0.3)), (how, end)
    # All of the lines dashed alike, as they were: still all round
    dashed = copy.deepcopy(g)
    for it in dashed["items"][1:]:
        it["stroke"] = {**it["stroke"], "dash": "dash", "dash_spacing": 0.7}
    on = white(on_page({**dashed, "fuse_dashes": True})).intersection(side)
    assert len(getattr(on, "geoms", [on])) >= 2, "dashed alike"
    # A shape over a corner of it: what's inside that is left out, as ever, the rest still whole
    over = copy.deepcopy(g)
    over["items"].append(box("zwO", 157.5, 26.0, 4.0, 5.0, fill=None, stroke=stroke(0.75, "#ffffff"), outline={"color": "#000000", "width": 0.5}))
    got = white(on_page({**over, "fuse_dashes": True}))
    assert got.intersection(shapely_box(158.0, 26.5, 161.0, 30.5)).area < 1e-3 and got.intersection(side).area > 0.4 * side.area * 0.75 / 1.2


def circle_with_fill(**how):
    """A hand-built circle zoom callout with an area fill, as a group of it was saved: the fill first (between the small
    circle, the big circle and two lines; a grey gradient), the small circle (turned), the big circle, a line from the
    small circle's p6 site and one from its p2 site, each ending on the big circle (not linked); black 0.75 pt lines, round
    caps and joins, no outline."""
    black_ = {"color": "#000000", "width": 0.75, "dash": "solid", "cap": "round", "join": "round", "opacity": 1}
    grey_ = {"color": "#d1d1d1", "opacity": 1, "gradient": {"type": "linear", "angle": 0, "scaled": False,
                                                             "stops": [{"pos": 0.2, "color": "#d1d1d1", "opacity": 0.75},
                                                                       {"pos": 1, "color": "#ffffff", "opacity": 1}]}}
    def oval(id_, frame, rot=0.0):
        return {"id": id_, "type": "shape", "geom": "ellipse", "frame": frame, "rot": rot, "flip_h": False, "flip_v": False,
                "stroke": dict(black_), "fill": None, "arrow_start": None, "arrow_end": None}
    fill = {"id": "cwF", "type": "shape", "geom": "region", "region": {"items": ["cwS", "cwB", "cwL1", "cwL2"], "seed": [0.307595381, 0.261219348]},
            "frame": [54.5059, 171.3962, 25.9171, 28.4497], "rot": 0, "stroke": None, "fill": grey_}
    small = oval("cwS", [52.81764318082796, 170.76302749713514, 7.567191860869684, 7.567191860869697], 33.62712752892514)
    big = oval("cwB", [61.323213228742716, 182.88267669265815, 26.467034159328712, 26.46703415932875])
    one = line("cwL1", (58.69654098454147, 171.39617770916155), (80.42297441177865, 184.24037342756995), stroke=dict(black_),
               start_link={"item": "cwS", "site": "p6"})
    two = line("cwL2", (54.50593723798411, 177.6970691459784), (61.84698670294978, 199.8458623209381), stroke=dict(black_),
               start_link={"item": "cwS", "site": "p2"})
    return group(fill, small, big, one, two, **how)


def test_a_circle_callouts_area_fill_leaves_the_big_circle_whole():
    """Fused, the circle callout's big circle keeps its arc facing the fill (between where the two lines meet it), as
    unfused: the lines are those of the group without the fill, sharp or with round joins, the fill under them. Open
    between the lines on the big circle leaves out just that arc, Sides and the pieces on the page are its own, and
    the fill fills the same wedge whatever is left out."""
    g = circle_with_fill()
    middle, r = (61.323213228742716 + 13.233517, 182.88267669265815 + 13.233517), 13.233517
    toward = (56.601238 - middle[0], 174.546623 - middle[1])   # (the small circle's middle)
    n = math.hypot(*toward)
    facing = Point(middle[0] + r * toward[0] / n, middle[1] + r * toward[1] / n)
    far = Point(middle[0] - r * toward[0] / n, middle[1] - r * toward[1] / n)
    alone = on_page({**g, "fuse": False})
    bare = {**g, "items": g["items"][1:]}
    for how in ({}, {"fuse_round": 1}):
        drawn = on_page({**g, **how})
        assert isinstance(drawn[0], DrawPath) and drawn[0].fill and drawn[0].fill.gradient
        assert grey(drawn).symmetric_difference(grey(alone)).area < 1e-6
        assert [p.path.to_svg(3) for p in drawn[1:]] == [p.path.to_svg(3) for p in on_page({**bare, **how})], how
        assert black(drawn).buffer(0.01).contains(facing.buffer(0.3)) and black(drawn).buffer(0.01).contains(far.buffer(0.3)), how
    # Sharp, where each line meets the big circle the join is clean: nothing beyond what they paint unfused
    drawn = black(on_page(g))
    assert drawn.difference(black(alone).buffer(0.02)).area < 1e-3
    # Open between the lines: the arc facing the small circle, from the one line's end to the other's
    assert fuselines.openings(g) == [["cwS", "cwL1", "cwL2"], ["cwB", "cwL2", "cwL1"]]
    m = {x["id"]: x for x in fuselines.choices(g)["members"]}
    assert m["cwB"]["open"] == "off" and [x["side"] for x in m["cwB"]["sides"]] == ["Top", "Right", "Bottom", "Left"]
    hide = fuselines.edit(g, {"open": ["cwB", True]})
    assert hide == [["cwB", "cwL2", "cwL1"]]
    shut = on_page({**g, "fuse_hide": hide})
    ink_ = black(shut)
    assert ink_.distance(facing) > 0.4 and ink_.buffer(0.01).contains(far.buffer(0.3))
    assert grey(shut).symmetric_difference(grey(alone)).area < 1e-6
    # (the lines run on to the circle: no gap where they end)
    for end in ((80.42297441177865, 184.24037342756995), (61.84698670294978, 199.8458623209381)):
        assert ink_.buffer(0.01).contains(Point(end).buffer(0.3)), end
    assert {x["id"]: x["open"] for x in fuselines.choices({**g, "fuse_hide": hide})["members"]}["cwB"] == "on"
    # Its Left side, and a piece chosen on the page: left out, and the fill as it was
    left = next(x["own"] for x in m["cwB"]["sides"] if x["side"] == "Left")
    hide = fuselines.edit(g, {"side": ["cwB", left, True]})
    shut = on_page({**g, "fuse_hide": hide})
    low_left = Point(middle[0] - r * math.cos(math.radians(30)), middle[1] + r * math.sin(math.radians(30)))   # (clear of the line)
    assert black(shut).distance(low_left) > 0.4 and grey(shut).symmetric_difference(grey(alone)).area < 1e-6
    piece = next(p for p in fuselines.choices(g)["pieces"] if p["id"] == "cwB" and p["from"] == "cwL2")
    assert piece["name"] == "Part of the left side of Oval 2" and piece["to"] == 1
    hide = fuselines.edit(g, {"piece": ["cwB", piece["from"], piece["to"]]})
    shut = black(on_page({**g, "fuse_hide": hide}))
    mid = piece["pts"][len(piece["pts"]) // 2]
    assert shut.distance(Point(mid)) > 0.4 and shut.buffer(0.01).contains(far.buffer(0.3))


def inner_box(nested=False, **how):
    """A hand-built callout opening a box's left end into a bracket, as a group of it was saved: an empty rounded box
    (white dashed line, black outline), a dashed connector from its top side and one from its bottom side (17% along,
    linked there) in to a solid right bracket that stands inside the box's left end. nested: the connectors and the
    bracket in a fused group of their own, as they were saved."""
    white = {"color": "#ffffff", "width": 0.75, "dash": "dash", "cap": "round", "join": "miter", "opacity": 1}
    edge = {"color": "#000000", "width": 0.5, "opacity": 1}
    frame = box("ibx", 319.4696850393701, 294.75, 187.0972440944882, 110.82700787401575, geom="roundRect", adj={"adj": 0.05239},
                fill=None, stroke=dict(white), outline=dict(edge))
    top = line("ic1", (351.2553670841988, 294.75), (329.67952755905515, 319.616062992126), stroke=dict(white), outline=dict(edge),
               start_link={"item": "ibx", "site": "d5s", "at": [0.169889, 0]})
    low = line("ic2", (351.25536709634025, 405.57700787401575), (329.42952755905515, 379.5111023622048), stroke=dict(white),
               outline=dict(edge), start_link={"item": "ibx", "site": "d84e", "at": [0.169889, 1]})
    bracket = box("ibk", 327.0195275590552, 319.616062992126, 2.16, 59.64503937007874, geom="rightBracket", fill=None,
                  stroke={**white, "dash": "solid"}, outline=dict(edge))
    if nested:
        return group(frame, {**group(top, low, bracket), "id": "ign", "fuse_dashes": True}, **how)
    return group(frame, top, low, bracket, **how)


def test_lines_inside_an_empty_box_are_drawn_and_it_opens_into_them():
    """Only a filled shape hides what's inside it: the connectors and the bracket inside the empty box's left end are
    drawn whole, fused or not, with each line's dashes kept or not (the connectors dashed, the bracket solid). Open
    between the lines on the box leaves out its left end the short way round, between the two joins, and the box's
    dashes stop there with the connectors running on from them, one band; nested, it's the same."""
    def along(it, f):
        (x0, y0), (x1, y1) = it["points"]
        return Point(x0 + (x1 - x0) * f, y0 + (y1 - y0) * f)
    g = inner_box()
    top, low = g["items"][1], g["items"][2]
    spine = LineString([(329.18, 321.5), (329.18, 377.5)])   # (the bracket's straight part)
    for how in ({}, {"fuse_dashes": True}, {"fuse_dashes": "joins"}):
        drawn = paths({**g, **how})
        lit = white(drawn)
        for it in (top, low):
            pieces = lit.intersection(LineString(it["points"]).buffer(0.2))
            assert len(getattr(pieces, "geoms", [pieces])) >= 4, (how, it["id"])   # (dashed)
        assert lit.buffer(0.01).contains(spine), how
        # Its left end, the short way round: about a sixth of the top, the left side and a sixth of the bottom
        hide = fuselines.edit({**g, **how}, {"open": ["ibx", True]})
        assert hide == [["ibx", "ic2", "ic1"]], how
        o = fuselines.Outline(g["items"][0])
        (a, b), = fuselines.intervals(o, hide, {it["id"]: it for it in (top, low)})
        assert 0.25 < (b - a) / o.L < 0.33, how
        shut = paths({**g, **how, "fuse_hide": hide})
        ink_ = ink(shut)
        assert ink_.distance(Point(319.47, 350.2)) > 0.4 and ink_.distance(Point(330, 294.75)) > 0.4 and ink_.distance(Point(330, 405.58)) > 0.4, how
        assert white(shut).buffer(0.01).contains(spine), how
        for it in (top, low):
            pieces = white(shut).intersection(LineString(it["points"]).buffer(0.2))
            assert len(getattr(pieces, "geoms", [pieces])) >= 4, (how, it["id"])
        # The box's line goes on to the right of each join; where the connector leaves it, one band
        for it, y in ((top, 294.75), (low, 405.57700787401575)):
            assert ink_.intersection(LineString([(353, y), (380, y)])).length > 10, (how, it["id"])
            if how:
                join = Point(it["points"][0]).buffer(1.2)
                assert ink_.intersection(join).geom_type == "Polygon", (how, it["id"])
        # Nested in a fused group of their own, as saved: the same
        assert repr(paths(inner_box(True, **how))) == repr(drawn), how
        assert repr(paths(inner_box(True, **how, fuse_hide=hide))) == repr(shut), how
    # Inside a filled box they go, as ever
    full = copy.deepcopy(g)
    full["items"][0]["fill"] = {"color": "#ffd700"}
    assert white(paths({**full, "fuse_dashes": True})).distance(along(top, 0.5)) > 0.3


def test_open_between_the_lines_takes_the_part_the_lines_go_to():
    """Two lines that join one side, and two that join opposite sides, going off to a bracket: Open between the lines
    takes the part of the box's line between them on the side they go to."""
    dash = stroke(0.75, dash="dash")
    def bracket(i, f):
        return box(i, *f, geom="rightBracket", rot=90, fill=None, stroke=stroke(0.75))
    same = group(box("b", 0, 0, 100, 60, fill=None, stroke=dash), line("l1", (30, 0), (20, -20), width=0.75),
                 line("l2", (70, 0), (80, -20), width=0.75), bracket("k", (20, -52, 60, 2)), fuse_dashes=True)
    across = group(box("b", 0, 0, 100, 60, fill=None, stroke=dash), line("l1", (0, 30), (-10, 100), width=0.75),
                   line("l2", (100, 30), (110, 100), width=0.75), bracket("k", (-10, 40, 120, 2)), fuse_dashes=True)
    for g, want in ((same, (50, 0)), (across, (50, 60))):
        hide = fuselines.edit(g, {"open": ["b", True]})
        o = fuselines.Outline(g["items"][0])
        (a, b), = fuselines.intervals(o, hide, {it["id"]: it for it in g["items"] if it["type"] == "line"})
        assert Point(o.on_page((a + b) / 2)).distance(Point(want)) < 0.5, hide


def test_a_photo_a_dashed_bracket_and_dashed_connectors_each_keep_their_dashes():
    """A white-bordered photo, a dashed right bracket beside it and two dashed connectors from its corners to the
    bracket's ends: fused, the bracket and the connectors are each as dashed as on their own."""
    doc = {"assets": {"a": {"size_pt": [120.0, 80.0]}}}
    dash = {"color": "#ffffff", "width": 0.75, "dash": "sysDash", "dash_spacing": 2, "cap": "round", "join": "round", "opacity": 1}
    edge = {"color": "#000000", "width": 0.5, "opacity": 1}
    photo = {"id": "p", "type": "picture", "asset": "a", "frame": [172.41, 228.74, 53.08, 85.04], "rot": 0, "crop": [0, 0, 0, 0],
             "border": {"cap": "flat", "join": "miter", "color": "#ffffff", "width": 0.75}, "outline": dict(edge)}
    bracket = {"id": "b", "type": "shape", "geom": "rightBracket", "frame": [229.38, 239.12, 1.42, 64.39], "rot": 0, "fill": None,
               "stroke": dict(dash), "outline": dict(edge)}
    low = line("l1", (225.27, 312.15), (229.38, 303.28), stroke=dict(dash), outline=dict(edge))
    high = line("l2", (225.49, 231.2), (229.38, 239.34), stroke=dict(dash), outline=dict(edge))
    def white(drawn):
        return ink([p for p in drawn if isinstance(p, DrawPath) and ((p.fill and p.fill.color == "#ffffff") or (p.stroke and p.stroke.color == "#ffffff"))])
    ends = unary_union([Point(229.38, 303.28), Point(229.38, 239.34), Point(225.27, 312.15), Point(225.49, 231.2)]).buffer(1.6)
    ends = ends.union(shapely_box(172.41, 228.74, 225.49, 313.78).exterior.buffer(1.0))   # (and the photo's border, beside them)
    for members in ([photo, bracket, low, high], [photo, bracket, low], [photo, bracket, high]):
        for how in ({}, {"fuse_dashes": True}):
            got = white(paths(group(*members, **how), doc))
            for it in members[1:]:
                own = white(paths(it, doc)).difference(ends)
                assert len(getattr(own, "geoms", [own])) >= 2 and same_ink(own, got.intersection(own.buffer(0.3)).difference(ends)), (it["id"], how)


def flare_callout(outline=True):
    """A hand-built flare callout: a fused group of a fused group of four white lines (two ticks at the source, two
    lines flaring out from them to the box's top corners) and a rounded box with words."""
    white = {"color": "#ffffff", "width": 0.75, "dash": "solid", "cap": "round", "join": "miter", "opacity": 1}
    edge = {"outline": {"color": "#000000", "width": 0.5}} if outline else {}
    def ln(id_, *pts):
        return line(id_, *pts, stroke=dict(white), **edge)
    inner = group(ln("t1", (265.2, 287.1), (265.2, 290.1)), ln("t2", (309.2, 287.1), (309.2, 289.8)),
                  ln("f1", (265.2, 290.1), (4.7, 292.7)), ln("f2", (309.3, 289.8), (505.5, 292.7)), id="in")
    words = {"paragraphs": [{"align": "ctr", "runs": [{"t": "Words", "font": "Helvetica", "size": 8, "bold": False, "italic": False, "color": "#ffffff"}]}],
             "insets": [7.2, 3.6, 7.2, 3.6], "wrap": True, "anchor": "t", "autofit": "none"}
    return group(inner, {"id": "rr", "type": "shape", "geom": "roundRect", "frame": [1.6, 292.6, 507.3, 114.9], "rot": 0, "fill": None,
                         "stroke": dict(white), "text": words, **edge})


@pytest.mark.parametrize("outline", [True, False])
def test_a_flare_callouts_box_opens_at_the_top(outline):
    from mosaic import fuselines
    g = flare_callout(outline)
    c = fuselines.choices(g)
    m, = c["members"]
    assert m["id"] == "rr" and m["open"] == "off" and [x["side"] for x in m["sides"]] == ["Top", "Right", "Bottom", "Left"]
    assert any(p["id"] == "rr" and p["name"] == "Top side of Rounded rectangle" for p in c["pieces"])
    def look(hide):
        drawn = paths({**g, **({"fuse_hide": hide} if hide else {})})
        white = ink([p for p in drawn if isinstance(p, DrawPath) and p.fill and p.fill.color == "#ffffff"])
        dark = ink([p for p in drawn if isinstance(p, DrawPath) and p.fill and p.fill.color == "#000000"])
        text = [re.sub(r" at 0x[0-9a-f]+", "", repr(p)) for p in drawn if isinstance(p, DrawText)]
        return white, dark, text
    white, dark, words = look(None)
    assert white.distance(Point(150, 292.75)) < 0.05 and words
    top = fuselines.edit(g, {"side": ["rr", 0, True]})
    opened = fuselines.edit(g, {"open": ["rr", True]})
    assert top == [["rr", 1, 2]] and opened == [["rr", "f1", "f2"]]
    for hide in (top, opened):
        white, dark, text = look(hide)
        assert text == words   # (its words as they were)
        assert white.distance(Point(150, 292.85)) > 0.2 and white.distance(Point(150, 291.25)) < 0.05   # (the top gone, the flare there)
        assert white.distance(Point(1.6, 350)) < 0.05 and white.distance(Point(508.9, 350)) < 0.05
        if outline:   # (the flare's outline whole under it, where the box's line was)
            assert dark.distance(Point(150, 291.25 + 0.375 + 0.25)) < 0.05 and dark.distance(Point(17, 292.58 + 0.375 + 0.25)) < 0.05
    white, dark, _ = look(opened)
    # Opened, the corners go too, and each flare line runs on into its side: one white line from the flare down the side
    assert white.distance(Point(7.21, 298.21)) > 0.3
    part = next(p for p in getattr(white, "geoms", [white]) if p.distance(Point(100, 291.7)) < 0.05)
    assert part.distance(Point(1.6, 350)) < 0.05 and part.distance(Point(508.9, 350)) < 0.05
