"""Title tabs (mosaic/ui/js/tabgeom.js and tabs.js): the outline round a frame and its tabs on random frames,
checked with shapely, and what a frame with tabs is to the rest of mosaic (an ordinary group). The editor's side of
it is in the self-test (selftest_tabs.js)."""
import collections
import copy
import json
import os
import pathlib
import subprocess

import pytest
from shapely.geometry import LineString, MultiPoint, Point, Polygon

from test_callout import _body
from test_scalebars import _node

HERE = os.path.dirname(os.path.abspath(__file__))
JS = pathlib.Path(os.path.dirname(HERE), "mosaic", "ui", "js")


def _run(*args):
    node = _node()
    if not node:
        pytest.skip("no Node here")
    return subprocess.run([node, os.path.join(HERE, "tab_checks.mjs"), (JS / "tabgeom.js").as_uri(), *map(str, args)],
                          capture_output=True, text=True, encoding="utf-8", check=True).stdout


def _rows(*args):
    return [json.loads(line) for line in _run(*args).splitlines()]


def _apart(shapes, by=0.3):
    """Whether shapes keep clear of one another."""
    return all(a.distance(b) > by for i, a in enumerate(shapes) for b in shapes[:i])


def _wrong(c):
    """What's wrong with one random frame and its tabs, by name; None where its tabs lie over one another."""
    frame, bad = _body(c["e"]), set()
    boxes = [Polygon(t["box"]) for t in c["tabs"]]
    feet = [Point(p).buffer(t["round"] + .3) for t in c["tabs"] if t["feet"] for p in t["feet"]]
    if not _apart(boxes) or not _apart(feet, 0) or not _apart([Polygon(t["region"] or t["box"]) for t in c["tabs"]]):
        return None
    want = frame
    for t, box in zip(c["tabs"], boxes):
        if not box.is_valid or abs(box.area - (t["a1"] - t["a0"]) * (t["hi"] - t["lo"])) > .22 * 4 * t["r"] ** 2 + .02:
            bad.add("a tab isn't a box of its size")
        if (t["gap"] > 0) == t["on"]:
            bad.add("a tab off the edge joins it, or one on it doesn't")
        out = (Point(t["mid"]).distance(frame) if not frame.contains(Point(t["mid"])) else -Point(t["mid"]).distance(frame.exterior))
        if (t["sit"] == "out" and out <= 0) or (t["sit"] == "in" and out >= 0):
            bad.add("a tab is on the wrong side of the edge")
        if not t["on"]:
            continue
        region = Polygon(t["region"])
        if not region.is_valid or region.area < .3 * box.area:
            bad.add("a tab's area folds over itself")
            continue
        if box.difference(region.buffer(.02).union(frame)).area > .02:
            bad.add("some of a tab's box isn't in it")
        if not t["round"] and region.difference(MultiPoint([*t["square"], *t["feet"]]).convex_hull.buffer(.02).union(frame.buffer(.02))).area > .02:
            bad.add("a tab is more than its box")
        if any(Point(p).distance(frame.exterior) > .02 for p in t["feet"]):
            bad.add("a tab's foot is off the edge")
        if t["up"]:
            want = want.union(region.difference(frame)).union(box)
    if not c["shut"] or c["shuts"] != 2:
        bad.add("the outline isn't one closed path")
    rim = Polygon(c["rim"])
    if not rim.is_valid:
        bad.add("the outline crosses itself")
    elif rim.symmetric_difference(want).area > .003 * want.area + .05:
        bad.add("the outline isn't round the frame and its tabs")
    elif rim.buffer(-.05).buffer(.05).symmetric_difference(rim).area > .05 or rim.buffer(.05).buffer(-.05).symmetric_difference(rim).area > .05:
        bad.add("the outline has a sliver")
    if abs(LineString(c["open"]).length - rim.exterior.length) > .05:
        bad.add("the outline opened isn't as long")
    lines = [LineString(p) for p in c["lines"]]
    if len(lines) != sum(not t["on"] or t["between"] or not t["up"] for t in c["tabs"]):
        bad.add("a line between a tab and the frame is missing, or one too many")
    edge = rim.exterior.union(frame.exterior)
    for t in c["tabs"]:
        if t["on"] and not all(Point(p).distance(edge) < .03 for p in (t["across"][0], t["across"][-1])):
            bad.add("a line between doesn't end on the outline")
    return bad


def test_the_outline_is_one_path_round_the_frame_and_its_tabs():
    """On random frames: boxes, rounded boxes and ellipses, turned or not, with tabs on every side, outside, across and
    inside the edge, their corners and feet rounded or not."""
    wrong, seen = collections.defaultdict(list), 0
    for c in _rows("cases", 3000, 11):
        bad = _wrong(c)
        if bad is None:
            continue
        seen += 1
        for name in bad:
            wrong[name].append(c["i"])
    assert seen > 1200, seen
    assert not wrong, {k: (len(v), v[:5]) for k, v in wrong.items()}


def test_tabs_stay_on_their_frames_with_their_words_inside():
    """As the editor draws them (tabs.followTabs), over random frames, pictures and ellipses."""
    wrong, seen = collections.defaultdict(list), 0
    for c in _rows("frames", 1500, 5):
        frame, base = _body(c["e"]), c["base"]

        def bad(name):
            wrong[name].append(c["i"])
        if not c["still"]:
            bad("drawn again, it changes")
        if {k: v for k, v in c["back"].items() if v not in (None, False, 0)} != {k: v for k, v in base.items() if v not in (None, False, 0)}:
            bad("without its tabs, the frame isn't as it was")
        if c["edge"] != any(t["tab"].get("join") is not False for t in c["tabs"]):
            bad("the frame's line isn't where it should be")
        need = collections.Counter()
        for t in c["tabs"]:
            level = t["tab"].get("side", 0) % 2 and t["tab"].get("reads") == "level"
            need[t["tab"].get("side", 0), t["tab"].get("sit")] += t["size"][1 if level else 0] + 1
        for t in c["tabs"]:
            if need[t["tab"].get("side", 0), t["tab"].get("sit")] > t["long"]:   # (more than fit along that side)
                continue
            box, (along, out) = Polygon(t["corners"]), t["mid"]
            seen += 1
            area = Polygon(t["outline"]) if t["outline"] else box
            fits = 0 <= along <= t["long"]
            if not fits:
                bad("a tab is past the end of its side")
            sit = t["tab"].get("sit", "out")
            if (sit == "out" and out <= 0) or (sit == "in" and out >= 0) or (sit == "across" and abs(out) > .02):
                bad(f"a tab isn't {sit} on its side")
            words = Polygon(t["words"])
            if not box.buffer(.01).contains(words) or words.difference(area.buffer(.05)).area > .02 * words.area + .01:
                if c["e"]["k"] != "oval" and area.is_valid:   # (an ellipse's edge comes up under a tab's words)
                    bad("words stick out of their tab")
            if t["outline"] and not area.is_valid:
                bad("a tab folds over itself")
            if sit == "out" and not t["tab"].get("gap") and area.distance(frame) > .02:
                bad("a tab on the edge doesn't touch it")
    assert seen > 3000, seen
    assert not wrong, {k: (len(v), v[:5]) for k, v in wrong.items()}


def test_the_model():
    checks = json.loads(_run("checks"))
    assert len(checks) > 40
    assert not {k: v for k, v in checks.items() if v is not True}


# What a frame with title tabs is to the rest of mosaic -----------------------------------------------


def _looks():
    """A page of frames with tabs in every look, by row (plain, a line round the line, dashed and turned, filled) and
    column (_COLUMNS)."""
    return json.loads(_run("looks"))


_COLUMNS = ("plain", "round joins", "no line between", "own line", "across", "inside", "gap", "tinted")


def _redrawn(doc, tmp_path):
    (tmp_path / "again.json").write_text(json.dumps(doc), encoding="utf-8")
    return json.loads(_run("again", tmp_path / "again.json"))


def _whole(looks, *groups):
    """A figure of some of the page's frames."""
    from mosaic import model
    doc = model.new_document("Tabs")
    doc["pages"][0].update(width=looks["pages"][0]["width"], height=looks["pages"][0]["height"], items=copy.deepcopy(list(groups) or looks["pages"][0]["items"]))
    return doc


def _of(doc, i=0):
    g = doc["pages"][0]["items"][i]
    base, tab, edge = (next((it for it in g["items"] if f(it)), None) for f in (lambda x: x.get("part") == "base", lambda x: x.get("tab"), lambda x: x.get("part") == "edge"))
    return g, base, tab, edge


def test_drawn_again_nothing_changes(tmp_path):
    doc = _whole(_looks())
    assert _redrawn(doc, tmp_path)["pages"][0]["items"] == doc["pages"][0]["items"]


def _png(doc, base, dpi=200):
    from PIL import Image
    from mosaic.assets import AssetCache
    from mosaic.export.run import export_document
    r = export_document(doc, str(base), formats=("png",), pages=[0], dpi=dpi, transparent=False, cache=AssetCache(str(base) + "-cache"))
    assert not r.get("errors"), r
    return Image.open(r["files"][0]).convert("RGB")


def _far_off(a, b, over=24):
    from PIL import ImageChops
    return sum(ImageChops.difference(a, b).convert("L").histogram()[over + 1:])


def test_powerpoint_has_them_as_shapes_with_their_words(tmp_path):
    """No pictures: the frame, its tabs with their words as text, and the lines round them as lines, which paint what the
    page has."""
    import re
    import zipfile
    from mosaic.assets import AssetCache
    from mosaic.export import pptxwriter
    from mosaic.export.run import export_document
    from mosaic.resolve import Resolver
    doc = _whole(_looks())
    r = export_document(doc, str(tmp_path / "tabs"), formats=("pptx",), pages=[0], cache=AssetCache(str(tmp_path / "cache")))
    assert not r.get("errors") and not r["warnings"], r
    slide = zipfile.ZipFile(r["files"][0]).read("ppt/slides/slide1.xml").decode()
    assert "<p:pic" not in slide and len(re.findall("<a:t>Mutant</a:t>", slide)) == 32
    writer = next(v for v in vars(pptxwriter).values() if isinstance(v, type) and hasattr(v, "_apart"))
    writer = writer.__new__(writer)
    writer.resolver = Resolver({})
    split = 0

    def apart(items):
        nonlocal split
        out = []
        for it in items:
            if it["type"] == "group":
                out.append({**it, "items": apart(it["items"])})
            elif writer.why_picture(it):
                out += writer._apart(it)
                split += 1
            else:
                out.append(it)
        return out
    two = copy.deepcopy(doc)
    two["pages"][0]["items"] = apart(two["pages"][0]["items"])
    assert split >= 24 and _far_off(_png(doc, tmp_path / "a"), _png(two, tmp_path / "b"), 96) < 20   # (a pixel here and there, where an outline kept off its frame is an area)


def test_an_older_mosaic_draws_the_frame_and_its_tabs(tmp_path):
    """Its groups have no title tabs: what's there is the frame, the boxes with their words and the outline, as they were
    last drawn."""
    doc = _whole(_looks())
    old = copy.deepcopy(doc)
    for g in old["pages"][0]["items"]:
        g.pop("tabs")
        for it in g["items"]:
            it.pop("tab", None), it.pop("part", None)
    assert _far_off(_png(doc, tmp_path / "new"), _png(old, tmp_path / "old"), 0) == 0


def test_compare_says_what_was_done_to_a_tab(tmp_path):
    from mosaic.app.figurediff import compare
    a = _whole(_looks(), _looks()["pages"][0]["items"][0])

    def said(change):
        b = copy.deepcopy(a)
        change(*_of(b))
        return {(o["name"] or o["id"]): o["changes"] for o in compare(a, _redrawn(b, tmp_path))["objects"]}
    group = _of(a)[0]["name"]
    # The frame moved: everything on it has, and its group isn't restyled
    got = said(lambda g, base, tab, edge: base.update(frame=[base["frame"][0] + 9, *base["frame"][1:]]))
    assert group not in got and got["Title tab"] == ["moved"] and got["Outline"] == ["moved"], got
    got = said(lambda g, base, tab, edge: tab["tab"].update(at=0.2))
    assert group not in got and got["Title tab"] == ["moved", "restyled"], got
    got = said(lambda g, base, tab, edge: tab["text"]["paragraphs"][0]["runs"][0].update(t="Type 2"))
    assert got == {"Title tab": ["text"]}, got
    got = said(lambda g, base, tab, edge: g["tabs"]["seen"].update(line={}))
    assert got == {}, got


def test_combine_brings_in_both_sides_of_a_tab(tmp_path):
    """The frame moved and its line's colour changed here; the tab put along, reworded and tinted there: all of it comes
    in and nothing's asked."""
    from mosaic.app.figurecombine import merge
    base = _whole(_looks(), *_looks()["pages"][0]["items"][:2])
    mine, theirs = copy.deepcopy(base), copy.deepcopy(base)
    _, frame, _, edge = _of(mine)
    frame["frame"][0] += 30
    frame["frame"][3] += 12
    edge["stroke"]["color"] = "#ff0000"
    _, _, tab, _ = _of(theirs)
    tab["tab"].update(at=0.25, fill=0.4)
    tab["text"]["paragraphs"][0]["runs"][0]["t"] = "Rescue"
    tab["fill"] = {"color": _of(theirs)[3]["stroke"]["color"], "opacity": 0.4}
    tab["frame"][2] += 3
    _, other, _, _ = _of(theirs, 1)
    other["frame"][1] += 20   # (their other frame moved: a frame is where it's put)
    mine, theirs = _redrawn(mine, tmp_path), _redrawn(theirs, tmp_path)
    got = merge(base, mine, theirs)
    assert got["conflicts"] == [], got["conflicts"]
    doc = _redrawn(got["doc"], tmp_path)
    g, frame, tab, edge = _of(doc)
    assert frame["frame"] == _of(mine)[1]["frame"] and edge["stroke"]["color"] == "#ff0000"
    assert tab["tab"]["at"] == 0.25 and tab["tab"]["fill"] == 0.4 and tab["text"]["paragraphs"][0]["runs"][0]["t"] == "Rescue"
    assert tab["fill"] == {"color": "#ff0000", "opacity": 0.4}   # (their tint, of the line's colour here)
    assert abs(tab["frame"][1] + tab["frame"][3] - frame["frame"][1]) < 1e-3   # (on the frame where it is now)
    assert _of(doc, 1)[1]["frame"] == _of(theirs, 1)[1]["frame"]
    assert _redrawn(doc, tmp_path) == doc
    # The same setting put two ways is the one thing to choose
    _of(mine)[2]["tab"]["at"] = 0.8
    got = merge(base, mine, theirs)
    assert len(got["conflicts"]) == 1, got["conflicts"]
