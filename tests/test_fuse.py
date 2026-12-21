"""Fused outlines (fuse.py): a group's lines, arrows and shapes drawn as one merged outline, in the
editor and every export, while they stay objects of their own."""
import copy
import io
import json
import re
import zipfile

import pikepdf
import pytest
from lxml import etree
from PIL import Image, ImageChops
from shapely import unary_union
from shapely.geometry import LineString, Point, Polygon

from mosaic import docfile, fuse, model
from mosaic.app.api import Api
from mosaic.export.gvmlwriter import write_gvml
from mosaic.export.preflight import preflight
from mosaic.export.run import export_document
from mosaic.geometry import DrawPath, Matrix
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
    import math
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
    # A line on top: its colour fills, and its outline is the line round it all, on the outside
    drawn = paths(group(box("b", 50, 45), line("a", (20, 60), (150, 60), arrow_end=HEAD, stroke=stroke(4, "#cc0000"), outline=white)))
    assert fused_look(drawn)[1:] == ("#cc0000", ("#ffffff", 0.75))
    # A plain line has no line round it to give: the box under it does, not black all over
    assert fused_look(paths(group(box("b", 50, 45), line("a", (20, 60), (150, 60), arrow_end=HEAD))))[1:] == ("#ffd700", ("#000000", 0.5))
    # All plain lines: the top one's colour, over just what they paint
    shape = fuse.fused([line("a", (20, 60), (150, 60)), line("b", (80, 20), (80, 100), stroke=stroke(4, "#cc0000"))])
    assert shape["stroke"] is None and shape["fill"]["color"] == "#cc0000"
    assert rings(shape)[0].bounds == pytest.approx((20, 20, 150, 100), abs=0.005) and rings(shape)[0].area == pytest.approx(130 * 4 + 80 * 4 - 16, abs=0.01)
    # A shape with a fill and no line: its fill, and no line; half of another's line outside its edge is covered too
    shape = fuse.fused([box("b", 50, 45), box("c", 80, 50, stroke=None, fill={"color": "#00aa00"})])
    assert shape["stroke"] is None and shape["fill"]["color"] == "#00aa00"
    assert rings(shape)[0].bounds == pytest.approx((49.75, 44.75, 120, 80), abs=0.005)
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
    """A line on top with a see-through outline: nothing of the fill under it, as round a line alone."""
    arrow = line("a", (20, 60), (150, 60), arrow_end=HEAD, stroke=stroke(4, "#cc0000"), outline={"color": "#0000ff", "width": 2, "opacity": 0.5})
    shape = fuse.fused([box("b", 50, 45), arrow])
    assert shape["fill_reach"] == "inner" and shape["stroke"]["opacity"] == 0.5
    doc = page_with(group(box("b", 50, 45), arrow))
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
    items = turned([box("u", 60, 40, 30, 40) if top["type"] == "line" else mix()[1], top], deg)[0]
    doc = page_with(box("under", 70, 10, 20, 100, fill={"color": "#00aa77"}, stroke=None), group(*items))
    opts = {"dpi": 288, "transparent": False, "cache": cache}
    assert not export_document(doc, str(tmp_path / "out"), formats=("png", "pptx"), **opts).get("errors")
    back, _ = import_pptx(str(tmp_path / "out.pptx"), cache=cache, relink=False)
    back["pages"][0]["background"] = "#ffffff"
    export_document(back, str(tmp_path / "back"), formats=("png",), **opts)
    with Image.open(tmp_path / "out.png") as a, Image.open(tmp_path / "back.png") as b:
        off = ImageChops.difference(a.convert("RGB"), b.convert("RGB")).convert("L")
    assert sum(off.histogram()[60:]) == 0
