"""The callout tool (mosaic/ui/js/callout.js and calloutgeom.js): its geometry on random callouts, checked
with shapely, and what a callout is to the rest of mosaic (an ordinary group). The editor's side of it is
in the self-test (selftest_callout.js)."""
import json
import os
import pathlib
import subprocess

import pytest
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


def test_a_callout_follows_what_it_joins():
    """The group it makes: following, moved by hand, opened, its frame's fill, the look of the last, ungrouped."""
    got = json.loads(_run("checks"))
    failed = {k: v for k, v in got.items() if v is not True}
    assert len(got) >= 30 and not failed, failed
