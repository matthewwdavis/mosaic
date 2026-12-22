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

from mosaic import docfile, fuse, model
from mosaic.app.api import Api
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
    # An arrow on an empty box: a solid line that joins the box's, in its colour, as thick as it was
    frame, arrow = box("b", 50, 45, fill=fill), line("a", (20, 60), (60, 60), stroke=stroke(width, color))
    out = line("o", (80, 60), (150, 60), arrow_end=HEAD, stroke=stroke(width, color))
    for items in ([frame, arrow, out], [arrow, out, frame], [frame, pair("p", [arrow, out])], [pair("p", [frame, arrow]), out]):
        drawn = paths(group(*items))
        assert colours(drawn) == ["#000000"] and drawn[0].stroke is None
        inside = Polygon([(50, 45), (90, 45), (90, 75), (50, 75)])
        want = unary_union([inside.exterior.buffer(0.25, join_style="mitre"), ink(paths(arrow)).difference(inside), ink(paths(out)).difference(inside)])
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


def test_an_area_fill_between_them_is_inside_the_outline():
    frame, up, down = callout()
    whole, page = group(frame, AREA, pair("U", up), pair("D", down)), [COVER]
    doc = page_with(whole, *page)
    drawn = [p for p in (q for r in Resolver(doc).resolve_page(doc["pages"][0]) for q in r.prims) if isinstance(p, DrawPath)][:4]
    # Its own colour, over the box's fill, under the line; the box's edge doesn't cross it
    assert colours(drawn) == ["#ffffff", "#88ccee", "#000000", "#cccccc"]
    assert not ink(drawn[2:]).intersects(LineString([(55, 60), (100, 60)])) and ink([drawn[1]]).intersects(Point(50, 60))
    assert len(fuse._rings(drawn[3].path)) == 2
    # The lines keep all their width, on the area's side too
    cut = ink([drawn[3]]).intersection(LineString([(40, 40), (40, 60)]))
    assert cut.length == pytest.approx(0.75 / math.cos(math.atan(9 / 20)), abs=0.02)
    # Without its lines it's only an area fill; in a plain line's look, the line is over it, and only round the outside
    alone = Resolver(doc)
    alone.use_page([whole, *page])
    apart = {**whole, "items": [frame, AREA, box("b", 100, 90)]}
    assert colours([p for p in alone.resolve(apart).prims if isinstance(p, DrawPath)]).count("#88ccee") == 1
    plain = {**whole, "items": [{**frame, "outline": None, "stroke": stroke(1)}, *(AREA, *up, *down)]}
    look = [p for p in alone.resolve(plain).prims if isinstance(p, DrawPath)]
    assert colours(look) == ["#ffffff", "#88ccee", "line #000000"] and not ink([look[2]]).intersects(LineString([(55, 60), (100, 60)]))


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
