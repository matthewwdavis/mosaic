"""Title tabs (mosaic/ui/js/tabgeom.js and tabs.js): the outline round a frame and its tabs on random frames,
checked with shapely, and what a frame with tabs is to the rest of mosaic (an ordinary group). The editor's side of
it is in the self-test (selftest_tabs.js)."""
import collections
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
