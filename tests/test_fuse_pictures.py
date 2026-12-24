"""A picture's border in a fused outline (fuse.py, 2026-12-24): a bordered picture fuses as a shape with no
fill of its own, its border its line, so one line runs round the photo and the lines and shapes it's fused
with. The picture is drawn as it is in its place, without its border; the fused line goes over the topmost
such picture. Pictures with no border stay out, as main drew them (tests/data/fuse_pictures_golden.json)."""
import copy
import json
import random
import re
import zipfile

import pikepdf
import pytest
from lxml import etree
from PIL import Image, ImageChops
from shapely import make_valid, unary_union
from shapely.geometry import Polygon
from shapely.geometry import box as shapely_box

import fuse_pictures_golden as golden
from fuse_pictures_golden import HEAD, box, line, photo, stroke
from mosaic import assets, fuse, model
from mosaic.app.api import Api
from mosaic.export.gvmlwriter import write_gvml
from mosaic.export.preflight import preflight
from mosaic.export.run import export_document
from mosaic.geometry import DrawPath, frame_matrix
from mosaic.importers.pptx import import_pptx
from mosaic.regions import painted_path
from mosaic.resolve import DrawGroup, DrawPicture, Resolver, custom_paths, item_area

A = "{http://schemas.openxmlformats.org/drawingml/2006/main}"
P = "{http://schemas.openxmlformats.org/presentationml/2006/main}"
DOC = golden.DOC
BORDER = {"color": "#000000", "width": 1}


def framed(id_, x, y, w=60, h=40, border=BORDER, **kw):
    return photo(id_, x, y, w, h, border=dict(border), **kw)


def group(*items, **kw):
    return {"id": "g", "type": "group", "items": list(items), "fuse": True, **kw}


def flat(prims):
    return [q for p in prims for q in (flat(p.prims) if isinstance(p, DrawGroup) else [p])]


def drawn(item, doc=DOC):
    resolver = Resolver(doc)
    resolver.use_page([item])
    return flat(resolver.resolve(item).prims)


def bare(prims):
    """What's drawn, a font face's address aside."""
    return [re.sub(r" object at 0x[0-9a-f]+", "", repr(p)) for p in prims]


def area(path):
    out = Polygon()
    for r in sorted((make_valid(Polygon(r)) for r in fuse._rings(path) if len(r) >= 3), key=lambda p: -p.area):
        out = out.symmetric_difference(r)
    return out


def ink(prims, color=None):
    """What drawn paths paint (in one colour), as an area."""
    def paints(p):
        return color is None or (p.fill and p.fill.color == color) or (p.stroke and p.stroke.color == color)
    return unary_union([area(painted_path([p])) for p in prims if isinstance(p, DrawPath) and paints(p)])


def rings(shape):
    """A fused piece's contours on the page (turned and flipped as it is), as polygons."""
    m = frame_matrix(shape["frame"], shape.get("rot", 0.0), shape.get("flip_h", False), shape.get("flip_v", False))
    w, h = shape["frame"][2:]
    return [Polygon(r) for sp in custom_paths(shape["path"], w, h) for r in fuse._rings(sp.path.transformed(m))]


def pieces(one):
    return one.get("items", [one]) if one else []


def split(g):
    """fuse.parts: (what goes under the pictures, the pictures as drawn, what goes over them)."""
    out = fuse.parts(g)
    flat_ = list(_walk(out))
    find = {it.get("id"): it for it in flat_}
    return find.get("g"), [it for it in flat_ if it.get("type") == "picture"], find.get("g-over"), out


def _walk(items):
    for it in items:
        yield it
        if it.get("type") == "group":
            yield from _walk(it.get("items", []))


def same(a, b, tol=0.01):
    return a.symmetric_difference(b).area < tol


# Pictures with no border: as main drew them ------------------------------------------------------

@pytest.mark.parametrize("name", sorted(golden.cases()))
def test_pictures_with_no_border_are_drawn_as_before(name):
    was = json.load(open(golden.GOLDEN))[name]
    now = golden.golden()[name]
    assert json.loads(json.dumps(now)) == was


def test_only_a_picture_with_a_border_can_fuse():
    assert fuse.fusable(framed("p", 0, 0))
    assert not fuse.fusable(photo("p", 0, 0)) and not fuse.fusable(framed("p", 0, 0, border={"color": "#000000", "width": 0}))
    assert not fuse.fusable(framed("p", 0, 0, hidden=True))
    # One bordered picture and one shape, or line, is two things to fuse
    assert len(fuse.members([framed("p", 20, 20), box("b", 40, 10, 20, 15)])) == 2
    assert fuse.parts(group(framed("p", 20, 20), line("l", (0, 40), (30, 40)))) != [framed("p", 20, 20), line("l", (0, 40), (30, 40))]


# One line round a photo and what it's fused with --------------------------------------------------

def test_a_box_over_a_photo_has_one_line_round_both():
    p, b = framed("p", 20, 20), box("b", 40, 10, 20, 15, stroke=stroke(1))
    under, pictures, over, out = split(group(p, b))
    # Under it, the box's fill; the picture with no border; over it, the box's fill over the photo, and the line
    assert [it["id"] for it in out] == ["g", "p", "g-over"]
    assert "border" not in pictures[0] and "outline" not in pictures[0]
    line_, = [s for s in pieces(over) if s.get("stroke")]
    ring, = rings(line_)
    assert same(ring, unary_union([shapely_box(20, 20, 80, 60), shapely_box(40, 10, 60, 25)]))
    assert line_["stroke"]["width"] == 1 and line_["stroke"]["color"] == "#000000"
    # The box covers the photo where it lies over it: its fill there is over the picture
    top_fill = [s for s in pieces(over) if s.get("fill")]
    assert top_fill and same(unary_union([r for s in top_fill for r in rings(s)]), shapely_box(40, 10, 60, 25))
    prims = drawn(group(p, b))
    kinds = [type(q).__name__ for q in prims]
    assert kinds.index("DrawPicture") == 1 and kinds.count("DrawPicture") == 1
    assert all(isinstance(q, DrawPath) for q in prims[2:])
    # (the picture's own border isn't drawn: only the one line, round them both)
    assert len([q for q in prims if isinstance(q, DrawPath) and q.stroke]) == 1


def test_a_box_under_a_photo_stays_under_it():
    b, p = box("b", 40, 10, 20, 15, stroke=stroke(1)), framed("p", 20, 20)
    under, _, over, out = split(group(b, p))
    assert [it["id"] for it in out] == ["g", "p", "g-over"]
    # Its fill is under the photo, all of it; over the photo, only the line
    assert same(unary_union([r for s in pieces(under) for r in rings(s)]), shapely_box(40, 10, 60, 25))
    assert [bool(s.get("stroke")) for s in pieces(over)] == [True]


def test_a_photo_and_an_arrow_join_as_lines():
    p, a = framed("p", 20, 20), line("a", (0, 40), (30, 40), width=1, arrow_end=HEAD)
    prims = drawn(group(p, a))
    assert isinstance(prims[0], DrawPicture)
    painted = ink(prims[1:])
    # One area, the border's band and the line's, with nothing of the line over the photo past its border
    assert painted.geom_type == "Polygon"
    assert painted.intersection(shapely_box(21, 21, 79, 59)).area < 6   # (only its arrowhead's tip)
    assert painted.contains(shapely_box(0, 39.6, 19, 40.4)) and painted.contains(shapely_box(30, 19.6, 70, 20.4))


def test_two_photos_side_by_side_have_one_line_round_them():
    out = fuse.parts(group(framed("p", 20, 20), framed("q", 80, 20)))
    assert [it.get("id") for it in out] == ["p", "q", "g-over"]
    line_, = pieces(out[-1])
    ring, = rings(line_)
    assert same(ring, shapely_box(20, 20, 140, 60)) and len(ring.exterior.coords) == 5


def test_a_photo_cropped_to_a_shape_and_turned():
    p = framed("p", 20, 20, mask={"geom": "ellipse"}, rot=30, flip_h=True)
    b = box("b", 70, 30, 30, 20)
    under, _, over, _ = split(group(p, b))
    line_, = [s for s in pieces(over) if s.get("stroke")]
    oval = unary_union([area(path) for path, _ in item_area(fuse.as_shape(p))])
    assert oval.area == pytest.approx(3.14159 * 30 * 20, rel=0.01)
    assert same(unary_union(rings(line_)), oval.union(shapely_box(70, 30, 100, 50)), 0.05)
    # A crop shape with holes keeps them
    ring = {"geom": "donut"}
    outline = fuse.outline(group(framed("p", 20, 20, 40, 40, mask=ring), box("b", 70, 20, 10, 10)))
    assert len(fuse._rings(outline)) == 3


def test_a_dashed_border_gives_the_line_its_dashes_when_its_the_line():
    p = framed("p", 20, 20, border={"color": "#cc0000", "width": 1.5, "dash": "dash"})
    under, _, over, _ = split(group(box("b", 40, 10, 20, 15, stroke=stroke(1)), p))
    line_, = [s for s in pieces(over) if s.get("stroke")]
    assert line_["stroke"]["dash"] == "dash" and line_["stroke"]["color"] == "#cc0000" and line_["stroke"]["cap"] == "flat"


def test_an_outline_round_the_border_goes_round_them_all():
    p = framed("p", 20, 20, outline={"color": "#ff0000", "width": 1})
    prims = drawn(group(box("b", 40, 10, 20, 15, stroke=None), p))
    red = ink(prims, "#ff0000")
    # Round both, outside the line, and not over the photo inside it
    assert red.intersection(shapely_box(22, 22, 78, 58)).area < 1e-6
    assert red.contains(shapely_box(50, 8.6, 51, 9.4)) and red.contains(shapely_box(80.6, 40, 81.4, 41))
    # A shape's line in it: the outline round the photo, all the same
    assert ink(drawn(group(box("b", 40, 10, 20, 15), p)), "#ff0000").contains(shapely_box(80.6, 40, 81.4, 41))


def test_the_line_from_the_picture():
    p = framed("p", 20, 20, border={"color": "#0055ff", "width": 2, "opacity": 0.8})
    g = group(p, box("b", 40, 10, 20, 15, stroke=stroke(0.5)), fuse_line="p")
    _, _, over, _ = split(g)
    line_, = [s for s in pieces(over) if s.get("stroke")]
    assert line_["stroke"] == {"cap": "flat", "join": "miter", "color": "#0055ff", "width": 2, "opacity": 0.8}
    # Automatic: the top shape's (the box's)
    _, _, over, _ = split({**g, "fuse_line": None})
    assert [s for s in pieces(over) if s.get("stroke")][0]["stroke"]["width"] == 0.5
    # Its colour stays the border's where the lines keep their own (a box's line goes the edge's way)
    _, _, over, _ = split({**g, "fuse_colors": True})
    assert [s for s in pieces(over) if s.get("stroke")][0]["stroke"]["color"] == "#0055ff"


def test_round_joins_and_the_corner_between_a_box_and_a_photo():
    g = group(box("b", 70, 30, 20, 20, stroke=stroke(1)), framed("p", 20, 20), fuse_round=3)
    prims = drawn(g)
    gold = ink(prims, "#ffd700")
    # The corner where the box meets the photo's side is filled, rounded (nothing of the page shows in it)
    assert gold.contains(shapely_box(80.1, 29.0, 80.6, 29.9))
    assert fuse.outline(g).to_svg(2) != fuse.outline({**g, "fuse_round": None}).to_svg(2)


def test_switched_off_or_ungrouped_its_border_is_as_it_was():
    p, b = framed("p", 20, 20, outline={"color": "#ffffff", "width": 1}), box("b", 40, 10, 20, 15)
    on = group(p, b)
    kept = copy.deepcopy(on)
    drawn(on)
    assert on == kept
    off = {k: v for k, v in on.items() if k != "fuse"}
    assert bare(drawn(off)) == bare(drawn(p) + drawn(b))
    # its fade with the picture too
    faded = framed("p", 20, 20, opacity=0.5, border={"color": "#000000", "width": 1, "fade": True})
    assert bare(drawn({**group(faded, b), "fuse": False})) == bare(drawn(faded) + drawn(b))
    # In a fuse, the picture fades alone (its border is the fused line's)
    pic = next(q for q in drawn(group(faded, b)) if isinstance(q, DrawPicture))
    assert pic.opacity == 0.5


def test_made_permanent_it_draws_the_same():
    for items in ([framed("p", 20, 20), box("b", 40, 10, 20, 15)],
                  [box("b", 40, 10, 20, 15), framed("p", 20, 20, outline={"color": "#ff0000", "width": 1}), line("l", (0, 40), (30, 40))],
                  [{"id": "in", "type": "group", "items": [framed("p", 20, 20), box("t", 25, 25, 10, 8)]}, framed("q", 80, 20)]):
        g = group(*items, name="Mine")
        plain = fuse.permanent(g)
        assert "fuse" not in json.dumps(plain) and '"border"' not in json.dumps(plain)
        assert bare(drawn(plain)) == bare(drawn(g))
        assert Api().fuse_permanent(g) == plain
        ids = [it.get("id") for it in _walk(plain["items"]) if it.get("id")]
        assert "p" in ids and "g" not in ids and "g-over" not in ids and len(set(ids)) == len(ids)
        named = [it for it in _walk(plain["items"]) if it.get("name") == "Mine"]
        assert len(named) == 1


# Where it's drawn, and in every export --------------------------------------------------------------

def page_with(cache, fixtures, *items):
    doc = model.new_document("fuse")
    aid, asset, _ = assets.new_asset(fixtures["jpg"], cache)
    doc["assets"][aid] = asset
    page = doc["pages"][0]
    page["width"], page["height"], page["background"] = 120.0, 80.0, "#ffffff"

    def own(it):
        if it.get("type") == "picture":
            return {**it, "asset": aid}
        return {**it, "items": [own(k) for k in it["items"]]} if it.get("type") == "group" else it
    page["items"] = [own(it) for it in items]
    return doc


def test_every_export_draws_the_line_over_the_photo(cache, fixtures, tmp_path):
    doc = page_with(cache, fixtures, box("u", 5, 5, 110, 70, fill={"color": "#eeeeee"}, stroke=None),
                    group(box("b", 40, 10, 20, 15, stroke=stroke(1)), framed("p", 20, 20), box("c", 70, 40, 20, 10, stroke=stroke(1))))
    res = export_document(doc, str(tmp_path / "out"), formats=("svg", "pdf", "png", "pptx"), dpi=288, transparent=False, cache=cache)
    assert not res.get("errors")
    svg = etree.parse(str(tmp_path / "out.svg"))
    order = [e.tag.split("}")[1] for e in svg.iter("{http://www.w3.org/2000/svg}path", "{http://www.w3.org/2000/svg}image")
             if not any(a.tag.endswith(("defs", "clipPath")) for a in e.iterancestors())]
    # The grey box, the fills under the photo, the photo, then over it its line (and the box's fill over it)
    assert order[0] == "path" and order.count("image") == 1 and order[-1] == "path"
    assert order.index("image") < len(order) - 1
    with pikepdf.open(tmp_path / "out.pdf") as pdf:
        ops = [str(op) for _, op in pikepdf.parse_content_stream(pdf.pages[0])]
    image_at = ops.index("Do")
    strokes = [i for i, o in enumerate(ops) if o in ("S", "s", "B", "B*", "b", "b*")]
    assert len(strokes) == 1 and strokes[0] > image_at
    with Image.open(tmp_path / "out.png") as im:
        rgb = im.convert("RGB")

    def at(x, y):
        return rgb.getpixel((round(x * 4), round(y * 4)))
    photo_rgb = at(50, 45)
    assert abs(photo_rgb[0] - 20) < 12 and abs(photo_rgb[2] - 200) < 12
    assert at(30, 20) == (0, 0, 0) and at(20, 40) == (0, 0, 0) and at(50, 10) == (0, 0, 0)
    # No line where the box and the photo meet (the photo over the box there), nor where the other box lies on the photo's edge
    assert at(50, 20) == photo_rgb and at(50, 15) == (255, 215, 0) and at(80, 45) == (255, 215, 0)
    assert at(10, 70) == (238, 238, 238)
    with zipfile.ZipFile(tmp_path / "out.pptx") as z:
        slide = etree.fromstring(z.read("ppt/slides/slide1.xml"))
    tree = slide.find(f".//{P}spTree")
    kinds = [e.tag.split("}")[1] for e in tree.iter(f"{P}sp", f"{P}pic")]
    # PowerPoint: the fills under it, the photo, its line over it (freeforms)
    assert kinds.count("pic") == 1 and kinds[-1] == "sp" and kinds.index("pic") >= 1
    assert len([ln for ln in tree.iter(f"{A}ln") if ln.find(f"{A}noFill") is None and ln.get("w")]) >= 1
    # Read back, it looks like the page
    back, _ = import_pptx(str(tmp_path / "out.pptx"), cache=cache, relink=False)
    back["pages"][0]["background"] = "#ffffff"
    export_document(back, str(tmp_path / "back"), formats=("png",), dpi=288, transparent=False, cache=cache)
    with Image.open(tmp_path / "out.png") as a, Image.open(tmp_path / "back.png") as b:
        off = ImageChops.difference(a.convert("RGB"), b.convert("RGB")).convert("L")
    assert sum(off.histogram()[80:]) < 0.002 * off.width * off.height


def test_copied_out_its_the_freeforms_and_the_picture(cache, fixtures):
    doc = page_with(cache, fixtures, group(box("b", 40, 10, 20, 15), framed("p", 20, 20)))
    data, notes = write_gvml(doc, doc["pages"][0], doc["pages"][0]["items"], cache)
    with zipfile.ZipFile(__import__("io").BytesIO(data)) as z:
        text = "".join(z.read(n).decode("utf-8", "ignore") for n in z.namelist() if n.endswith(".xml"))
    assert text.count("<a:custGeom") == 2 and text.count(":pic>") >= 1 and not notes
    assert text.index(":pic>") < text.rindex("<a:custGeom")


def test_check_measures_the_line_thats_drawn(cache, fixtures):
    thin = framed("p", 20, 20, border={"color": "#000000", "width": 0.1})
    doc = page_with(cache, fixtures, group(box("b", 40, 10, 20, 15, stroke=stroke(0.5)), thin))
    # The picture's is the line (the top shape's): 0.1
    assert preflight(doc, {"pages": [0]})["summary"]["thinnest_line_pt"] == 0.1
    doc = page_with(cache, fixtures, group(thin, box("b", 40, 10, 20, 15, stroke=stroke(0.5))))
    assert preflight(doc, {"pages": [0]})["summary"]["thinnest_line_pt"] == 0.5


def test_the_editor_draws_the_line_over_the_pictures_apart():
    p, b = framed("p", 20, 20), box("b", 40, 10, 20, 15)
    drawing = {"id": "fused-g", "type": "group", "fuse": True, "fused": True, "group": "g",
               "items": [{k: v for k, v in p.items() if k in ("id", "type", "frame", "rot", "border", "mask")}, {**b, "stroke": stroke(1)}]}
    res, = json.loads(json.dumps(Api().resolve({}, [drawing])))
    # Its drawing has none of the picture, and what goes over it comes apart
    assert "<image" not in res["svg"] and res["over"] and "stroke-width:1" in res["over"].replace(": ", ":")
    assert res["bbox"] == pytest.approx([19.5, 9.5, 80.5, 60.5])
    assert len(res["outline"]["line"]) >= 1 and res["outline"]["reach"] == 0.5
    # Where lines can end on it: round both, at the photo's corner, and none on the stretch under the box
    sites = [(round(x, 2), round(y, 2)) for _, x, y in res["sites"]]
    assert (20, 60) in sites and (80, 20) in sites and not any(41 < x < 59 and y == 20 for x, y in sites)
    # Only a picture in it: its line, and nothing under it
    only = {**drawing, "items": [drawing["items"][0], {**drawing["items"][0], "id": "q", "frame": [80, 20, 60, 40]}]}
    res, = json.loads(json.dumps(Api().resolve({}, [only])))
    assert res["svg"] == "" and res["over"] and res["outline"]["line"]


def test_a_photo_with_title_tabs_fuses_by_the_line_round_them():
    """A frame with title tabs (ui/js/tabs.js): its line goes round the picture and its tabs (part edge), and
    that line fuses as the picture's border would, over the picture."""
    base = {**photo("p", 20, 20), "part": "base"}
    tab = box("t", 25, 12, 20, 8, stroke=None, fill={"color": "#ffffff"}, tab={})
    edge = {**box("e", 20, 12, 60, 48, fill=None, stroke=stroke(1)), "part": "edge"}
    tabbed = {"id": "f", "type": "group", "tabs": {}, "items": [base, tab, edge]}
    g = group(box("b", 5, 40, 30, 10, stroke=stroke(1)), tabbed)
    assert fuse.picture_edges(g["items"]) == {"e"}
    out = fuse.parts(g)
    assert [it.get("id") for it in out] == ["g", "f"]
    assert [it.get("id") for it in out[1]["items"]] == ["p", "g-over"]
    # The editor's drawing says so of its own
    marked = group(box("b", 5, 40, 30, 10, stroke=stroke(1)), tab, {**edge, "picture_edge": True})
    assert [it.get("id") for it in fuse.parts(marked)] == ["g", "g-over"]


# At random: as the same shapes with no fill would be drawn, and never a fill over a photo it isn't over --------

def random_mix(R):
    def look():
        return {"color": R.choice(["#000000", "#cccccc"]), "width": R.choice([0.5, 1, 2]), "dash": "solid", "cap": "flat", "join": "miter"}
    items = []
    for i in range(R.randint(2, 5)):
        kind = R.random()
        f = [R.uniform(10, 120), R.uniform(10, 120), R.uniform(10, 80), R.uniform(10, 80)]
        if kind < 0.4:
            mask = R.choice([None, None, {"geom": "ellipse"}, {"geom": "roundRect"}])
            it = framed(f"m{i}", *f, border=look(), rot=R.choice([0, 0, 30, R.uniform(0, 360)]), **({"mask": mask} if mask else {}))
            if R.random() < 0.3:
                it["outline"] = {"color": "#0000ff", "width": 0.75}
        elif kind < 0.75:
            it = box(f"m{i}", *f, geom=R.choice(["rect", "ellipse"]), rot=R.choice([0, 45]), fill=R.choice([None, {"color": "#ffd700"}]),
                     stroke=look())
        else:
            a, b = (R.uniform(10, 150), R.uniform(10, 150)), (R.uniform(10, 150), R.uniform(10, 150))
            it = line(f"m{i}", a, b, width=R.choice([0.5, 1, 3]), arrow_end=HEAD if R.random() < 0.3 else None, stroke=look())
        items.append(it)
    if not any(it["type"] == "picture" for it in items):
        items[0] = framed("m0", 30, 30, border=look())
    return items


@pytest.mark.parametrize("seed", range(40))
def test_any_mix_with_photos(seed):
    R = random.Random(seed)
    items = random_mix(R)
    g = group(*items)
    if len(fuse.members(items)) < 2:
        return
    prims = drawn(g)
    # What's drawn of the fused outline is what the same shapes with no fill (the pictures' twins) draw
    twins = group(*[fuse.as_shape(it) if it["type"] == "picture" else it for it in items])
    twin_ink = ink([q for q in drawn(twins) if isinstance(q, DrawPath)])
    ours = ink([q for q in prims if isinstance(q, DrawPath)])
    assert ours.symmetric_difference(twin_ink).area < 0.05 + 0.002 * twin_ink.area
    # Nothing is filled over a photo but where a filled shape, or a line, above it lies over it
    _, _, over, out = split(g)
    order = list(_walk(out))
    if over is None:
        return
    over_fill = unary_union([ink(drawn(s)) for s in pieces(over) if s.get("fill") and not s.get("lines")])
    for i, it in enumerate(items):
        if it["type"] != "picture":
            continue
        shows = unary_union([area(path) for path, _ in item_area(fuse.as_shape(it))])
        # (a line in it is as wide as it's drawn and half the fused line's width each side, which is its in the fill)
        grow = max(float(((x.get("border") if x["type"] == "picture" else x.get("stroke")) or {}).get("width", 0.0)) for x in items) / 2
        above = unary_union([ink(drawn({**x, "outline": None, "stroke": None})) if x["type"] == "shape"
                             else ink(drawn({**x, "outline": None})).buffer(grow, join_style="mitre")
                             for x in items[i + 1:] if x["type"] != "picture" and (x["type"] == "line" or x.get("fill"))])
        assert over_fill.intersection(shows.buffer(-0.02)).difference(above.buffer(0.05)).area < 0.05   # (a hair's curves aside)
    assert order.index(over) > max(order.index(next(o for o in order if o.get("id") == it["id"])) for it in items if it["type"] == "picture")
