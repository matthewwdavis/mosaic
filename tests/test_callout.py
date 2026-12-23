"""The callout tool (mosaic/ui/js/callout.js and calloutgeom.js): its geometry on random callouts, checked
with shapely, and what a callout is to the rest of mosaic (an ordinary group). The editor's side of it is
in the self-test (selftest_callout.js)."""
import copy
import json
import math
import os
import pathlib
import re
import subprocess
import zipfile

import pytest
import shapely
from shapely import affinity
from shapely.geometry import LineString, Point, Polygon, box

from test_scalebars import _node

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
JS = pathlib.Path(ROOT, "mosaic", "ui", "js")


def _run(*args):
    node = _node()
    if not node:
        pytest.skip("no Node here")
    return subprocess.run([node, os.path.join(HERE, "callout_checks.mjs"), (JS / "calloutgeom.js").as_uri(), *map(str, args)],
                          capture_output=True, text=True, encoding="utf-8", check=True).stdout


def _body(e):
    """An end's shape on the page (None for a point)."""
    if e["k"] == "point":
        return None
    (cx, cy), w, h = e["c"], e["w"], e["h"]
    if e["k"] == "oval":
        shape = affinity.scale(Point(cx, cy).buffer(1, 128), w / 2, h / 2)
    else:
        r = e["r"]
        shape = box(cx - w / 2 + r, cy - h / 2 + r, cx + w / 2 - r, cy + h / 2 - r).buffer(r, 128) if r > 1e-6 else box(cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2)
    return affinity.rotate(shape, e["rot"], origin=(cx, cy)) if e.get("rot") else shape


def _wrong(c):
    """What's wrong with one random callout, by name."""
    bad = set()
    lines = [LineString(p) for p in c["paths"]]
    sharp = c["open"] and any(v is not None and not 5e-4 <= v <= 1 - 5e-4 for v in c["lines"].get("land") or [])   # (its corner stands off the rounded one)
    if lines[0].crosses(lines[1]):
        bad.add("the lines cross")
    for e, name, k in ((c["s"], "source", 0), (c["t"], "target", 1)):
        body = _body(e)
        if body is None:
            continue
        inside = body.buffer(-.05)
        for line, touch in zip(lines, c["touch"]):
            if not inside.is_empty and line.intersection(inside).length > .05:
                bad.add(f"a line runs through the {name}")
            if not (sharp and k) and body.exterior.distance(Point(touch[k])) > .03:
                bad.add(f"a line ends off the {name}")
        area = Polygon(c["area"])
        if not area.is_valid and area.buffer(0).area < .999 * area.area:
            bad.add("the area between folds over itself")
        if not inside.is_empty and area.is_valid and area.intersection(inside).area > .2:
            bad.add(f"the area between covers the {name}")
    target = _body(c["t"])
    if not sharp:
        for way in ("near", "far"):
            if len(c[way]) > 1 and max(target.exterior.distance(Point(p)) for p in c[way]) > .05:
                bad.add(f"the {way} way round the frame leaves its outline")
        whole = sum(LineString(c[way]).length for way in ("near", "far") if len(c[way]) > 1)
        if abs(whole - target.exterior.length) > .02 * target.exterior.length + .2:
            bad.add("the two ways round the frame aren't once round it")
    outline = c["outline"]
    if len(outline) > 2 and not LineString(outline).buffer(1e-9).is_empty:
        path = LineString(outline)
        if not path.is_simple:   # (touching itself where it closes is all it may do)
            one = LineString(outline[:-1]) if outline[0] == outline[-1] else path
            if not one.is_simple and not Polygon(outline).buffer(0).area > .999 * Polygon(outline).area:
                bad.add("the opened frame crosses itself")
    return bad


def test_lines_never_cross_or_run_through_or_miss_an_end():
    """Random sources (points, boxes, ovals, turned or not) and frames, with every shape and run of line."""
    drawn, bad = 0, {}
    for row in _run("cases", int(os.environ.get("CALLOUT_CASES", 4000)), 1).splitlines():
        c = json.loads(row)
        if not c["ok"] or c["gap"] < 2:
            continue
        drawn += 1
        for name in _wrong(c):
            bad.setdefault(name, []).append(c)
    assert drawn > 1000
    assert not bad, {k: (len(v), {x: v[0][x] for x in ("i", "s", "t", "lines", "open", "sides", "touch")}) for k, v in bad.items()}


def _reach(e, nx, ny):
    """How far an end reaches in the direction (nx, ny), exactly, by its own formula (not the app's)."""
    c, r = math.cos(math.radians(e.get("rot") or 0)), math.sin(math.radians(e.get("rot") or 0))
    a, b = nx * c + ny * r, ny * c - nx * r   # (the direction in its own axes)
    w, h = e["w"] / 2, e["h"] / 2
    far = math.hypot(a * w, b * h) if e["k"] == "oval" else abs(a) * (w - e["r"]) + abs(b) * (h - e["r"]) + e["r"]
    return e["c"][0] * nx + e["c"][1] * ny + far


def _wrong_zoom(c):
    """What's wrong with one random zoom, by name. An oval's line has to touch it as a tangent, and so has a
    line along the outside of both ends; one that goes to the side of a box that faces starts at its corner."""
    bad, lines = set(), [LineString(p) for p in c["lines"]]
    if lines[0].crosses(lines[1]):
        bad.add("the lines cross")
    for e, name, k in ((c["s"], "source", 0), (c["t"], "target", 1)):
        body = _body(e)
        for p in c["lines"]:
            dx, dy = p[1][0] - p[0][0], p[1][1] - p[0][1]
            n = math.hypot(dx, dy)
            if n < 1:   # (too short, once its ends are rounded as they're kept, to have a direction)
                continue
            nx, ny = dy / n, -dx / n
            off = min(abs(_reach(e, s * nx, s * ny) - s * (nx * p[0][0] + ny * p[0][1])) for s in (1, -1))
            if (e["k"] == "oval" or c["over"] or c["run"] == "outside") and off > .01:
                bad.add(f"a line isn't a tangent of the {name}")
            if body.exterior.distance(Point(p[k])) > .01 + 1e-4 * max(e["w"], e["h"]):   # (shapely's circles have 512 sides)
                bad.add(f"a line ends off the {name}")
            if LineString(p).intersection(body.buffer(-.02)).length > .02:
                bad.add(f"a line runs through the {name}")
        for area in c["area"]:
            if len(area) > 2 and Polygon(area).buffer(0).intersection(body.buffer(-.03)).area > .05:
                bad.add(f"the area between covers the {name}")
    if c["over"]:   # between them, all that's between the lines and neither end has
        between = shapely.union_all([Polygon(a).buffer(0) for a in c["area"]])
        s, t = _body(c["s"]), _body(c["t"])
        if any(g.geom_type == "MultiPolygon" for g in (s.difference(t), t.difference(s))):   # (they cross like a plus: more than two such lines and areas)
            return bad
        want = shapely.union_all([s, t]).convex_hull.difference(s.union(t))
        if want.symmetric_difference(between).buffer(-.02).area > .02 * want.area + .3:
            bad.add("the area between isn't what's between")
    return bad


def test_zoom_lines_are_exact():
    """Random circles, ellipses and boxes with sharp or round corners, turned or not, apart or overlapping: tangents
    within 0.01 pt, never crossing or through an end; no lines only where one end is in the other."""
    drawn, overlapping, bad = 0, 0, {}
    for row in _run("zooms", int(os.environ.get("CALLOUT_CASES", 4000)), 7).splitlines():
        c = json.loads(row)
        s, t = _body(c["s"]), _body(c["t"])
        if not c["ok"]:   # (or they cross like a plus: four lines go along the outside, not two)
            if s.difference(t.buffer(.05)).area > .3 and t.difference(s.buffer(.05)).area > .3:
                if not any(g.geom_type == "MultiPolygon" for g in (s.difference(t), t.difference(s))):
                    bad.setdefault("no lines", []).append(c)
            continue
        drawn += 1
        overlapping += c["over"]
        for name in _wrong_zoom(c):
            bad.setdefault(name, []).append(c)
    assert drawn > 1000 and overlapping > 200, (drawn, overlapping)
    assert not bad, {k: (len(v), {x: v[0][x] for x in ("i", "run", "s", "t", "over", "sides", "gap", "lines") if x in v[0]}) for k, v in bad.items()}


def test_a_callout_follows_what_it_joins():
    """The group it makes: following, moved by hand, opened, its frame's fill, the look of the last, ungrouped."""
    got = json.loads(_run("checks"))
    failed = {k: v for k, v in got.items() if v is not True}
    assert len(got) >= 30 and not failed, failed


# Drawn by mosaic's engine ----------------------------------------------------------------------------

def _doc(*pages, width=360.0, height=200.0):
    from mosaic import model
    doc = model.new_document("Callouts")
    base = doc["pages"][0]
    doc["pages"] = [{**copy.deepcopy(base), "id": f"p{i}", "name": f"P{i}", "width": width, "height": height, "items": items} for i, items in enumerate(pages)]
    return doc


def _pngs(tmp_path, name, *pages, dpi=300):
    from PIL import Image
    from mosaic.export.run import export_document
    got = export_document(_doc(*pages), str(tmp_path / name), formats=("png",), dpi=dpi, transparent=False)
    assert not got.get("errors"), got
    return [Image.open(f).convert("RGB") for f in got["files"]]


def _differ(a, b, over=96):
    from PIL import ImageChops
    assert a.size == b.size
    return sum(ImageChops.difference(a, b).convert("L").histogram()[over + 1:])


def test_make_callout_takes_over_callouts_drawn_by_hand(tmp_path):
    """Lines, a frame, white shapes hiding a side of it, ticks and brackets as people draw them: one live callout
    each, that looks the same (a pixel or two along edges, at 300 dpi)."""
    from PIL import Image
    *cases, nothing = json.loads(_run("drawn"))
    assert nothing["found"] == 0
    by = {c["name"]: c for c in cases}
    before, after = (_pngs(tmp_path, k, *[[it for it in c[k] if it.get("asset") != "none"] for c in cases]) for k in ("before", "after"))
    for c, a, b in zip(cases, before, after):
        assert c["still"], c["name"]   # (following again changes nothing)
        ink = _differ(a, Image.new("RGB", a.size, "#ffffff"), 40)
        if "zoom" in c["name"]:   # (its lines weren't quite tangents: now they are, up to half a point away)
            assert _differ(a, b) < 0.25 * ink, (c["name"], _differ(a, b), ink)
            continue
        dashed = "dashed" in c["name"]   # (its dashes are spaced along the whole opened frame, so not where they were)
        assert _differ(a, b) < (0.35 if dashed else 0.012) * ink, (c["name"], _differ(a, b), ink)
    c = by["a bent flare into a frame opened with a white shape"]
    [m] = c["made"]
    assert m["from"]["on"] == [] and m["from"]["seen"]["k"] == "point" and m["to"]["on"] == ["p1", "p2"] and m["to"]["open"] and m["lines"]["shape"] == "bent"
    assert m["parts"] == ["fill", "area", "join", "open"] and {"cover", "fill", "frame", "a1", "a2", "b1", "b2"} == set(c["gone"])
    [m] = by["a flare from two ticks to a frame drawn twice"]["made"]
    assert m["from"]["on"] == ["t1", "t2"] and m["to"]["on"] == ["p1"] and m["to"]["margin"] == [10, 10, 10, 10]
    [m] = by["a flare from a bracket into a dashed frame with its end hidden"]["made"]
    assert m["from"]["on"] == ["br"] and m["to"]["open"] and m["to"]["frame"] == [130, 20, 180, 150] and m["lines"]["land"] == [0, 1]
    assert [(m["from"]["on"], m["to"]["on"]) for m in by["two flares to frames side by side"]["made"]] in ([(["b1"], ["p1"]), (["b2"], ["p2"])], [(["b2"], ["p2"]), (["b1"], ["p1"])])
    [m] = by["a zoom from a circle on a picture"]["made"]
    assert m["from"]["on"] == ["photo"] and m["from"]["at"]["k"] == "oval" and m["from"]["mark"] == "outline" and m["to"]["shape"] == "oval" and m["to"]["on"] == ["p"] and m["parts"] == ["mark", "join", "frame", "line1", "line2"]
    [m] = by["a zoom from a box to a box"]["made"]
    assert m["from"]["on"] == ["photo"] and m["from"]["at"]["corner"] == 0.4 and m["to"]["on"] == [] and m["to"]["frame"] == [190, 20, 120, 100]
    [m] = by["a zoom from a box with an end hidden"]["made"]   # (what's half hidden stays an object, which it starts from)
    assert m["from"]["on"] == ["src"] and m["from"]["mark"] == "none" and {"big", "a", "b"} == set(by["a zoom from a box with an end hidden"]["gone"])
    [m] = by["lines from a photo to a bracket"]["made"]
    assert m["from"]["on"] == ["photo"] and m["to"]["on"] == ["br"] and m["to"]["show"] is False and m["parts"] == ["join", "line1", "line2"]


def test_a_zoom_inset_converted_looks_the_same(tmp_path):
    """Convert to Callout, on each shape of Zoom inset: the same pixels, or a few along edges by a shade."""
    from PIL import Image
    from mosaic.assets import AssetCache, new_asset
    from mosaic.export.run import export_document
    cache = AssetCache(str(tmp_path / "cache"))
    key, asset, _ = new_asset(os.path.join(ROOT, "examples", "growth_curves.svg"), cache)
    cases = json.loads(_run("insets", *asset["size_pt"], key))
    turned = cases.pop()
    assert turned["why"] and turned["before"] == turned["after"]   # (a turned picture's inset is left alone, saying why)

    def draw(name, k):
        doc = _doc(*[c[k] for c in cases])
        doc["assets"][key] = asset
        got = export_document(doc, str(tmp_path / name), formats=("png",), dpi=300, transparent=False, cache=cache)
        assert not got.get("errors"), got
        return [Image.open(f).convert("RGB") for f in got["files"]]
    for c, a, b in zip(cases, draw("before", "before"), draw("after", "after")):
        assert c["only"] and not c["why"] and c["ids"] == ["inset", "box"] and len(c["after"]) == 2, c["name"]
        assert c["kind"] == ("zoomcircle" if c["before"][1]["geom"] == "ellipse" else "zoombox") and c["to"]["copy"]
        assert _differ(a, b, 24) == 0 and _differ(a, b, 0) < 400, (c["name"], _differ(a, b, 24), _differ(a, b, 0))


def _plain(items):
    """A callout's objects as a version of mosaic without callouts reads them: keys it doesn't know left out."""
    out = []
    for it in copy.deepcopy(items):
        for k in ("callout", "part", "callout_of"):
            it.pop(k, None)
        if it.get("items"):
            it["items"] = _plain(it["items"])
        out.append(it)
    return out


def test_an_older_mosaic_draws_the_same(tmp_path):
    looks = json.loads(_run("looks"))
    a, b = (_pngs(tmp_path, n, *pages, dpi=150) for n, pages in (("with", [c["items"] for c in looks]), ("without", [_plain(c["items"]) for c in looks])))
    assert len(a) == 20 and all(x.tobytes() == y.tobytes() for x, y in zip(a, b))


def test_the_key_is_kept_in_the_file(tmp_path):
    from mosaic import docfile
    from mosaic.assets import AssetCache
    doc, cache = _doc(json.loads(_run("looks"))[-1]["items"]), AssetCache(str(tmp_path / "cache"))
    docfile.save(doc, str(tmp_path / "f.mff"), cache)
    assert docfile.load(str(tmp_path / "f.mff"), cache)["pages"][0]["items"] == doc["pages"][0]["items"]


def test_powerpoint_gets_shapes(tmp_path):
    """Every look goes in as shapes PowerPoint can edit, an opened frame with a second line or dashes too, which
    are drawn as they are here."""
    from mosaic import fuse
    from mosaic.export.run import export_document
    looks = json.loads(_run("looks"))
    got = export_document(_doc(*[c["items"] for c in looks]), str(tmp_path / "deck"), formats=("pptx",))
    assert not got.get("errors") and not [w for w in got.get("warnings", []) if "exact picture" in w], got.get("warnings")
    with zipfile.ZipFile(got["files"][0]) as z:
        for i, c in enumerate(looks):
            xml = z.read(f"ppt/slides/slide{i + 1}.xml").decode()
            assert "<p:pic" not in xml and 'name="Lines and frame"' in xml and 'name="Between the lines"' in xml, c
            assert ('name="Frame fill"' in xml) == c["fill"] and len(re.findall(r"<p:sp[ >]", xml)) >= 4
    opened = [next(k for g in c["items"] for it in g.get("items", []) for k in it.get("items", []) if k.get("part") == "open") for c in looks if c["open"] and not c["fill"]]
    drawn = []
    for it in opened:
        one = {**fuse.fused([it]), "id": "o"}
        for i, k in enumerate(one.get("items", [])):
            k["id"] = f"o{i}"
        drawn.append([one])
    a, b = _pngs(tmp_path, "open", *[[it] for it in opened]), _pngs(tmp_path, "shapes", *drawn)
    assert len(a) == 4 and all(_differ(x, y, 64) == 0 for x, y in zip(a, b))


def test_copied_to_powerpoint_as_shapes(tmp_path):
    import io
    from mosaic.assets import AssetCache
    from mosaic.export.gvmlwriter import write_gvml
    for c in json.loads(_run("looks")):
        doc = _doc(c["items"])
        data, notes = write_gvml(doc, doc["pages"][0], doc["pages"][0]["items"], AssetCache(str(tmp_path / "cache")))
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            xml = "".join(z.read(n).decode() for n in z.namelist() if "/drawing" in n and n.endswith(".xml"))
        assert "Lines and frame" in xml and "<a:pic" not in xml and not [n for n in notes if "picture" in n], (c, notes)


def test_check_measures_its_lines():
    from mosaic.export.preflight import preflight

    def thinnest(width):
        items = json.loads(_run("looks"))[0]["items"]
        for g in items:
            for it in g.get("items", []):
                for k in it.get("items", []):
                    k["stroke"]["width"] = width
        got = preflight(_doc(items), {})
        return got["summary"]["thinnest_line_pt"], any("thinnest line is" in f["message"] for f in got["items"])
    assert thinnest(0.75) == (0.75, False) and thinnest(0.1) == (0.1, True)


def test_compare_says_a_moved_panel_moved_its_callout():
    """Not that the callout was restyled; a change to its look is."""
    from mosaic.app.figurediff import compare
    a, b, c = (json.loads(x) for x in _run("moved").splitlines())
    got = {o["name"] or o["id"]: o["changes"] for o in compare(_doc(a), _doc(b))["objects"]}
    assert got["p"] == ["moved"] and "Callout" not in got and got["Frame"] == ["moved"] and all("restyled" not in v for v in got.values()), got
    got = {o["name"] or o["id"]: o["changes"] for o in compare(_doc(b), _doc(c))["objects"]}
    assert got["Callout"] == ["restyled"] and got["Frame"] == ["moved", "resized"], got


def test_compare_says_a_zoom_whose_area_moved_moved():
    from mosaic.app.figurediff import compare
    a = json.loads(_run("looks"))[16]["items"]
    b = copy.deepcopy(a)
    g = next(it for it in b if it.get("callout"))
    g["callout"]["from"]["at"]["b"] = [v + 0.05 for v in g["callout"]["from"]["at"]["b"]]
    assert compare(_doc(a), _doc(b))["objects"] == []   # (its objects, drawn again, say so)
    g["callout"]["from"]["at"]["k"] = "box"
    assert [o["changes"] for o in compare(_doc(a), _doc(b))["objects"]] == [["restyled"]]


def test_combine_brings_in_both_sides_changes():
    """A panel moved here and another there, with the lines restyled there: no conflict, as where a callout's
    objects are follows from what it joins; its settings combine like any object's."""
    from mosaic.app.figurecombine import merge
    items = json.loads(_run("looks"))[1]["items"]
    base = _doc(items)
    base["pages"][0]["items"].append({**copy.deepcopy(items[-1]), "id": "p2", "frame": [180, 170, 100, 20]})

    def part(doc, name):
        return next(k for g in doc["pages"][0]["items"] for it in g.get("items", []) for k in [it, *it.get("items", [])] if k.get("part") == name)

    def callout(doc):
        return next(g for g in doc["pages"][0]["items"] if g.get("callout"))
    mine, theirs = copy.deepcopy(base), copy.deepcopy(base)
    for doc, dx in ((mine, 10), (theirs, 20)):   # (each draws its own callout again, elsewhere)
        for name in ("frame", "line1", "line2", "area"):
            it = part(doc, name)
            if "points" in it:
                it["points"] = [[x + dx, y] for x, y in it["points"]]
            else:
                it["frame"][0] += dx
        callout(doc)["callout"]["to"]["frame"][0] += dx
    for name in ("line1", "line2", "frame"):
        part(theirs, name)["stroke"]["color"] = "#ff0000"
    callout(theirs)["callout"]["lines"]["shape"] = "curved"
    callout(mine)["callout"]["to"]["r"] = 9
    got = merge(base, mine, theirs)
    assert got["conflicts"] == [], got["conflicts"]
    c = callout(got["doc"])["callout"]
    assert part(got["doc"], "line1")["stroke"]["color"] == "#ff0000" and c["lines"]["shape"] == "curved" and c["to"]["r"] == 9
    assert c["to"]["frame"] == callout(mine)["callout"]["to"]["frame"]
    # A frame put by hand there is a change like any other
    callout(theirs)["callout"]["to"]["hand"] = True
    got = merge(base, mine, theirs)
    assert got["conflicts"] == [] and callout(got["doc"])["callout"]["to"]["frame"] == callout(theirs)["callout"]["to"]["frame"]
