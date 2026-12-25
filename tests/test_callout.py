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


def _rows(*args):
    """What a run prints, a line at a time (many random cases are more than fits in one string)."""
    node = _node()
    if not node:
        pytest.skip("no Node here")
    with subprocess.Popen([node, os.path.join(HERE, "callout_checks.mjs"), (JS / "calloutgeom.js").as_uri(), *map(str, args)],
                          stdout=subprocess.PIPE, text=True, encoding="utf-8") as run:
        for line in run.stdout:
            yield json.loads(line)
    assert run.returncode == 0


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
    for c in _rows("cases", int(os.environ.get("CALLOUT_CASES", 4000)), 1):
        if not c["ok"] or c["gap"] < 2:
            continue
        drawn += 1
        for name in _wrong(c):
            bad.setdefault(name, []).append(c)
    assert drawn > 1000
    assert not bad, {k: (len(v), {x: v[0][x] for x in ("i", "s", "t", "lines", "open", "sides", "touch")}) for k, v in bad.items()}


def _wrong_leader(c):
    """What's wrong with one random leader, by name."""
    bad, line, s, t = set(), LineString(c["path"]), _body(c["s"]), _body(c["t"])
    ends = [Point(c["path"][0]), Point(c["path"][-1])]
    gap, cx = c["how"]["gap"], c["s"]["c"]
    if t is None:
        if ends[1].distance(Point(c["t"]["c"])) > .01:
            bad.add("it ends off the place it goes to")
    else:
        round_ = c["t"]["k"] == "oval" or c["t"].get("r", 0) > 0
        if abs(t.exterior.distance(ends[1]) - gap) > (.02 if round_ else .001) + (.02 * gap if round_ else 0):
            bad.add("it ends off its label")
        if line.intersection(t.buffer(-.02)).length > .001:
            bad.add("it crosses its label")
        if t.buffer(-.02).contains(ends[0]):
            bad.add("it starts in its label")
    if s is None:
        if ends[0].distance(Point(cx)) > .001:
            bad.add("it ends off the point")
    else:
        if s.exterior.distance(ends[0]) > .02:
            bad.add("it ends off what it points at")
        if line.intersection(s.buffer(-.03)).length > .02:
            bad.add("it runs into what it points at")
    # An elbow: out of the label's side, then at its angle straight to the middle of what it points at
    if c["lines"]["shape"] == "bent" and len(c["way"]) == 2:
        k, to, n = c["way"][0][1:], c["to"], c["n"]
        a, b = (k[0] - to[0], k[1] - to[1]), (cx[0] - k[0], cx[1] - k[1])
        if abs(a[0] * n[1] - a[1] * n[0]) > 1e-6 * (1 + math.hypot(*a)):
            bad.add("its elbow isn't straight out of the label")
        turn = math.degrees(math.atan2(abs(a[0] * b[1] - a[1] * b[0]), a[0] * b[0] + a[1] * b[1]))
        if "angle" in c["lines"] and c["fits"] and abs(turn - c["lines"]["angle"]) > .01:
            bad.add("its elbow has another angle")
        if turn > 90.01:
            bad.add("its elbow turns back")
    elif c["lines"]["shape"] == "bent" and "angle" in c["lines"] and c["fits"] and s is None:
        a, n = (cx[0] - c["to"][0], cx[1] - c["to"][1]), c["n"]
        turn = math.degrees(math.atan2(abs(a[0] * n[1] - a[1] * n[0]), a[0] * n[0] + a[1] * n[1]))
        if min(turn, abs(turn - c["lines"]["angle"])) > .5 and math.hypot(*a) > .5:
            bad.add("its elbow is missing")
    if c["path"] != c["again"]:
        bad.add("drawn again, it changes")
    m = c["moved"]
    if m and c["fits"] and (m["side"], m["turn"]) == (c["side"], c["turn"]):
        clear = Point(cx).distance(t if t is not None else Point(c["t"]["c"])) > gap + 3
        if clear and s is None and line.hausdorff_distance(LineString(m["path"])) > 6:
            bad.add("a small move moves it a long way")
    return bad


def test_leaders_end_where_they_should_and_never_cross_their_label():
    """Random labels (turned or not, square, rounded, round, or none) and what they point at, with every shape of
    line: on the label's edge and at the point, no line over its own label, elbows at their angle, and a small
    move not changing which way a curve goes."""
    drawn, moved, flips, flickers, bad = 0, 0, 0, 0, {}
    for c in _rows("leaders", int(os.environ.get("CALLOUT_CASES", 4000)), 3):
        if not c["ok"]:
            s, t = _body(c["s"]) or Point(c["s"]["c"]), _body(c["t"]) or Point(c["t"]["c"])
            if s.distance(t) > c["gap"] + .1:
                bad.setdefault("no line where there's room for one", []).append(c)
            continue
        drawn += 1
        for name in _wrong_leader(c):
            bad.setdefault(name, []).append(c)
        if c["moved"] and c["lines"]["shape"] == "curved":
            moved += 1
            flips += (c["moved"]["side"], c["moved"]["turn"]) != (c["side"], c["turn"])
            flickers += bool(c["back"]) and (c["moved"]["side"], c["moved"]["turn"]) != (c["side"], c["turn"]) and (c["back"]["side"], c["back"]["turn"]) == (c["side"], c["turn"])
    assert drawn > 1000
    if len(bad.get("a small move moves it a long way", [])) < .0005 * drawn:   # (beside a round label's corner, from one place on it to another)
        bad.pop("a small move moves it a long way", None)
    assert not bad, {k: (len(v), {x: v[0].get(x) for x in ("i", "s", "t", "lines", "how", "from", "to", "side", "way", "fits")}) for k, v in bad.items()}
    assert flips < .02 * moved and flickers < .002 * moved, (moved, flips, flickers)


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


def _outline(it):
    """A preset shape's outline on the page as the engine draws it: its points, 48 a curve."""
    from mosaic import presets
    from mosaic.geometry import frame_matrix
    x, y, w, h = it["frame"]
    m, pts, at = frame_matrix(it["frame"], it["rot"], it["flip_h"], it["flip_v"]), [], None
    [path] = [p for p in presets.shape_paths(it["geom"], w, h, it["adj"]) if p.stroke]
    for op, *v in path.path.segs:
        if op == "C":
            (a, b), c, d, e = at, v[0:2], v[2:4], v[4:6]
            pts += [[(1 - t) ** 3 * p + 3 * t * (1 - t) ** 2 * q + 3 * t * t * (1 - t) * r + t ** 3 * s for p, q, r, s in zip((a, b), c, d, e)] for t in (i / 48 for i in range(1, 49))]
        else:
            pts.append(v[-2:])
        at = v[-2:]
    return [m.apply(*p) for p in pts]


def _side(e, side):
    """The two ends of a side of a box, and the way out from it, by its own formula (not the app's)."""
    a = math.radians(e.get("rot") or 0)
    c, s, w, h = math.cos(a), math.sin(a), e["w"] / 2, e["h"] / 2
    p, q = [((-w, -h), (w, -h)), ((w, -h), (w, h)), ((-w, h), (w, h)), ((-w, -h), (-w, h))][side]
    n = [(0, -1), (1, 0), (0, 1), (-1, 0)][side]
    return [(e["c"][0] + x * c - y * s, e["c"][1] + x * s + y * c) for x, y in (p, q)], (n[0] * c - n[1] * s, n[0] * s + n[1] * c)


def _wrong_bracket(c):
    """What's wrong with one random bracket, by name."""
    bad, k, far = set(), c["bracket"], lambda p, q: math.dist(p, q)
    if not c["still"]:
        bad.add("drawn again, it changes")
    if c["stretch"] and k.get("where") != "to":   # (one that goes from p to q, whatever it's on)
        a, b = c["stretch"]
        got = _side({**c["span"]}, 0)[0]
        if min(far(got[0], a) + far(got[1], b), far(got[0], b) + far(got[1], a)) > .01:
            bad.add("it spans something else")
    for name, end, at, tip, span in (("brace1", c["span"], c["from"], k.get("tip"), [0, 1]), ("brace2", None, c["to"], (k.get("to") or {}).get("tip"), (k.get("to") or {}).get("span", [0, 1]))):
        it = c[name]
        if bool(it) != bool(at):
            bad.add("it's on another end than it should be")
        if not it:
            continue
        line, n, share = _outline(it), at["n"], .5 if tip is None else tip
        if name == "brace1":
            sides = [_side(end, i) for i in ((0, 2) if end["h"] < 1e-6 else range(4))]
            ends, out = min(sides, key=lambda s: far(s[1], n))
            if far(out, n) > 1e-6:
                bad.add("it isn't square to a side")
            if c["side"] is not None and far(_side(end, c["side"])[1], n) > 1e-6:
                bad.add("it isn't on the side it was put on")
            want = [(p[0] + n[0] * k["gap"], p[1] + n[1] * k["gap"]) for p in ends]
            if min(far(line[0], want[0]) + far(line[-1], want[1]), far(line[0], want[1]) + far(line[-1], want[0])) > .01:
                bad.add("its ends are off what it spans")
        # Its tip: the furthest out, as deep as it should be, where along it should be
        deep = [(p[0] - line[0][0]) * n[0] + (p[1] - line[0][1]) * n[1] for p in line]
        if abs(max(deep) - k["depth"]) > .01 or min(deep) < -.01:
            bad.add("it isn't as deep as it should be")
        long = far(line[0], line[-1])
        # (from the left, or the top, of what it's on; along a stretch from its first end, or its other one on something mirrored)
        p, q = min((_side({**at["spine"], "w": 1, "h": 1}, i) for i in range(4)), key=lambda s: far(s[1], n))[0]
        a, b = sorted((line[0], line[-1]), key=lambda v: v[0] * (q[0] - p[0]) + v[1] * (q[1] - p[1]))
        if name == "brace1" and c["stretch"]:
            p, q = c["stretch"][::-1] if c["flipped"] else c["stretch"]
            a, b = sorted((line[0], line[-1]), key=lambda v: (v[0] - p[0]) * (q[0] - p[0]) + (v[1] - p[1]) * (q[1] - p[1]))
        curly, t = k["shape"] == "brace", at["tip"]
        flat = 0 if curly else min(k.get("curve", 0 if k["shape"] == "square" else 1e9), long / 2) / long   # (a bracket's is on its straight part)
        share = min(max(share, .02), .98) if curly else min(max(share, flat), 1 - flat)
        if abs(((t[0] - a[0]) * (b[0] - a[0]) + (t[1] - a[1]) * (b[1] - a[1])) / long - share * long) > .01:
            bad.add("its tip isn't where it was put")
        if LineString(line).distance(Point(at["tip"])) > .01:
            bad.add("its tip is off it")
        if curly and far(max(zip(deep, line), key=lambda v: v[0])[1], at["tip"]) > .01:
            bad.add("its point isn't its tip")
    # Lines: from its tip, or the ends of its straight part, and never over a bracket
    if c["go"] == "none" and c["lines"]:
        bad.add("it has lines")
    if bool(c["lines"]) != c["ok"]:
        bad.add("its lines aren't what it says")
    for line in c["lines"]:
        path = LineString(line)
        for name, at, touch in (("brace1", c["from"], line[0]), ("brace2", c["to"], line[-1])):
            if not c[name]:
                continue
            outline, wide = LineString(_outline(c[name])), c["go"] == "flare" and c["wide"] and k["shape"] != "brace"
            if (outline.distance(Point(touch)) if wide else far(touch, at["tip"])) > .02:
                bad.add("a line starts off its tip")
            # (leaving along the round of a corner it may be a hair inside that, much thinner than a line)
            within = path.difference(Point(touch).buffer(1)).intersection(Polygon(outline))
            if any(outline.distance(Point(p)) > .25 for part in getattr(within, "geoms", [within]) for p in part.segmentize(.5).coords):
                bad.add("a line goes over a bracket")
    return bad


def test_brackets_span_what_they_should_and_no_line_goes_over_one():
    """Random square and round brackets and braces, on a side of something turned or mirrored, on several things, on a
    stretch of them or the page, on what they go to, or both: their ends on the span and their tip where it was put
    within 0.01 pt, as the engine draws them; the lines from the tip on it, and never over a bracket."""
    lines, both, behind, clear, bad = 0, 0, 0, 0, {}
    for c in _rows("brackets", int(os.environ.get("CALLOUT_CASES", 4000)), 11):
        lines += len(c["lines"]) > 0
        both += bool(c["brace1"] and c["brace2"])
        behind += c["behind"]
        for name in _wrong_bracket(c):
            bad.setdefault(name, []).append(c)
        # (straight out from a bracket there's always room for a straight line)
        if c["go"] == "line" and c["from"] and not c["to"] and c["goes"] == "panel":
            t, n, tip = c["target"], c["from"]["n"], c["from"]["tip"]
            near = -_reach(t, -n[0], -n[1]) - (tip[0] * n[0] + tip[1] * n[1])
            if near > 1:
                clear += 1
                if not c["ok"]:
                    bad.setdefault("no line where there's room for one", []).append(c)
    assert lines > 1000 and both > 200 and clear > 100, (lines, both, clear)
    assert behind < 700, behind   # (what it goes to isn't out from the side it was put on)
    assert not bad, {k: (len(v), v[0]) for k, v in bad.items()}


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
    # (an area fill takes no line away: with nothing of the frame left out, it's drawn whole, and so is the callout's)
    [m] = by["a bent flare to a fused frame with a fill between, not opened"]["made"]
    assert not m["to"].get("open") and "frame" in m["parts"] and "open" not in m["parts"]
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


def test_make_callout_takes_over_arrows_drawn_by_hand(tmp_path):
    """Arcs, arrows and elbows from words to a place: one leader each, that looks the same."""
    from PIL import Image
    cases = json.loads(_run("arrows"))
    by = {c["name"]: c for c in cases}
    assert by["nearly a circle"]["made"] == [] and by["nearly a circle"]["before"] == by["nearly a circle"]["after"]
    before, after = (_pngs(tmp_path, k, *[c[k] for c in cases]) for k in ("before", "after"))
    for c, a, b in zip(cases, before, after):
        assert c["still"] and all(m["kind"] == "leader" for m in c["made"]), c["name"]
        assert _differ(a, b) < 0.012 * _differ(a, Image.new("RGB", a.size, "#ffffff"), 40), (c["name"], _differ(a, b))
    for name, shape in (("a curve from words to a drawing", "curved"), ("an ellipse's curve, turned and mirrored", "curved"), ("a straight arrow from words", "straight"),
                        ("an elbow with a dot", "bent"), ("an arrow with its head at its other end", "straight")):
        [m] = by[name]["made"]
        assert m["from"]["on"] == ["plant"] and m["to"]["on"] == ["t"] and m["lines"]["shape"] == shape and m["parts"] == ["line1"] and by[name]["gone"] == ["x"], (name, m)
    for name in ("an arrow from words and their box in a group", "an arrow from a box with words of its own"):
        [m] = by[name]["made"]
        assert m["from"]["on"] == ["plant"] and m["to"]["on"] == ["t"], (name, m)
    [m] = by["an arrow between nothing"]["made"]
    assert m["from"]["on"] == [] and not m["to"].get("on")


def test_make_callout_takes_over_brackets_drawn_by_hand(tmp_path):
    """Brackets and braces, turned, mirrored, cased and dashed: one callout each, on what it's beside, drawn the same.
    A significance bracket is left as it is."""
    from PIL import Image
    cases = json.loads(_run("hand"))
    by = {c["name"]: c for c in cases}
    star = by["a significance bracket"]
    assert star["made"] == [] and star["before"] == star["after"]
    before, after = (_pngs(tmp_path, k, *[c[k] for c in cases]) for k in ("before", "after"))
    for c, a, b in zip(cases, before, after):
        assert c["still"] and [m["kind"] for m in c["made"]] == ([] if c is star else ["bracket"]), c["name"]
        assert _differ(a, b) < 0.006 * _differ(a, Image.new("RGB", a.size, "#ffffff"), 40), (c["name"], _differ(a, b))
    for name, on in (("a square bracket beside rows", ["r0", "r1", "r2"]), ("a left bracket", ["r0", "r1"]), ("a brace turned under them, cased", ["r2"]), ("a dashed one at an angle, by itself", [])):
        assert by[name]["made"][0]["from"]["on"] == on, (name, by[name]["made"])
    assert by["a brace and its words"]["made"][0]["parts"] == ["brace1", "label"]
    # (the line from it is its own, and starts from its tip; words and the box they're in are one label)
    [m] = by["a bracket, the line from its middle and its words"]["made"]
    assert m["parts"] == ["join", "label"] and by["a bracket, the line from its middle and its words"]["gone"] == ["l"] and m["from"]["on"] == ["r0", "r1", "r2"]
    for name in ("a brace and words in a box", "a brace, a box and its words", "a brace and a box with words of its own"):
        [m] = by[name]["made"]
        assert m["parts"] == ["brace1", "label"] and not m["to"].get("on"), (name, m)


@pytest.mark.parametrize("kind", ["svg", "pdf", "png"])
def test_a_zoom_inset_converted_looks_the_same(tmp_path, kind):
    """Convert to Callout, on each shape of Zoom inset and each kind of picture: the same pixels, or a few along edges by a
    shade. So a callout's enlarged copy is what an inset was; and every format takes it."""
    import shutil
    from PIL import Image
    from mosaic.assets import AssetCache, new_asset
    from mosaic.export.run import export_document
    cache = AssetCache(str(tmp_path / "cache"))
    only = str(tmp_path / f"growth.{kind}")   # (on its own, so none of the other copies is used)
    shutil.copy(os.path.join(ROOT, "examples", f"growth_curves.{kind}"), only)
    key, asset, _ = new_asset(only, cache)
    assert list(asset["variants"]) == [kind]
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
    doc = _doc(*[c["after"] for c in cases])
    doc["assets"][key] = asset
    got = export_document(doc, str(tmp_path / "all"), formats=("pdf", "svg", "pptx"), cache=cache)
    assert not got.get("errors") and len(got["files"]) >= 3, got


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


def test_parts_of_outlines_left_out(tmp_path):
    """Sides, corners, stretches and the part between the lines, of the frame and of the outline round what it starts from:
    no line there, the rest as it was. Following again changes nothing; what's filled stays filled."""
    cases = json.loads(_run("cuts"))
    assert len(cases) == 39
    for c, im in zip(cases, _pngs(tmp_path, "cuts", *[c["items"] for c in cases])):
        assert c["still"], c["name"]
        s = 300 / 72
        dark = lambda p, r=1.0: min(sum(im.getpixel((round(p[0] * s) + i, round(p[1] * s) + j))) for i in range(-round(r * s), round(r * s) + 1) for j in range(-round(r * s), round(r * s) + 1))
        assert c["on"] and c["off"]
        for p in c["on"]:
            assert dark(p, 5 if c.get("dashed") else 1) < 330, (c["name"], p)
        for p in c["off"]:
            assert dark(p) > 480, (c["name"], p)


def test_an_older_mosaic_draws_the_same(tmp_path):
    looks = json.loads(_run("looks")) + json.loads(_run("leaderlooks")) + json.loads(_run("bracketlooks"))
    a, b = (_pngs(tmp_path, n, *pages, dpi=150) for n, pages in (("with", [c["items"] for c in looks]), ("without", [_plain(c["items"]) for c in looks])))
    assert len(a) == 65 and all(x.tobytes() == y.tobytes() for x, y in zip(a, b))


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


def test_powerpoint_gets_what_is_left_of_an_outline(tmp_path):
    """Parts left out: still shapes, no pictures."""
    from mosaic.export.run import export_document
    cases = json.loads(_run("cuts"))
    got = export_document(_doc(*[c["items"] for c in cases]), str(tmp_path / "deck"), formats=("pptx",))
    assert not got.get("errors") and not [w for w in got.get("warnings", []) if "exact picture" in w], got.get("warnings")
    with zipfile.ZipFile(got["files"][0]) as z:
        for i, c in enumerate(cases):
            xml = z.read(f"ppt/slides/slide{i + 1}.xml").decode()
            assert "<p:pic" not in xml and "<a:custGeom>" in xml, c["name"]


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


def test_leaders_go_to_powerpoint_as_shapes(tmp_path):
    """In every look, its line with its arrowheads too, a second line round it or not; its label as text."""
    import io
    from mosaic import fuse
    from mosaic.assets import AssetCache
    from mosaic.export.gvmlwriter import write_gvml
    from mosaic.export.run import export_document
    looks = json.loads(_run("leaderlooks"))
    got = export_document(_doc(*[c["items"] for c in looks]), str(tmp_path / "deck"), formats=("pptx",))
    assert not got.get("errors") and not [w for w in got.get("warnings", []) if "exact picture" in w], got.get("warnings")
    with zipfile.ZipFile(got["files"][0]) as z:
        for i, c in enumerate(looks):
            xml = z.read(f"ppt/slides/slide{i + 1}.xml").decode()
            assert "<p:pic" not in xml and "Graft union" in xml, c
    lines = [next(it for g in c["items"] for it in g.get("items", []) if it.get("part") == "line1") for c in looks]
    drawn = []
    for it in lines:
        one = {**fuse.fused([it]), "id": "o"}
        for i, k in enumerate(one.get("items", [])):
            k["id"] = f"o{i}"
        drawn.append([one])
    for c, x, y in zip(looks, _pngs(tmp_path, "line", *[[it] for it in lines]), _pngs(tmp_path, "shapes", *drawn)):
        assert _differ(x, y, 64) < 3, (c["shape"], c["cased"], c["dash"], _differ(x, y, 64))   # (a pixel's edge)
    for c in looks:
        doc = _doc(c["items"])
        data, notes = write_gvml(doc, doc["pages"][0], doc["pages"][0]["items"], AssetCache(str(tmp_path / "cache")))
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            xml = "".join(z.read(n).decode() for n in z.namelist() if "/drawing" in n and n.endswith(".xml"))
        assert "<a:pic" not in xml and "Graft union" in xml and not [n for n in notes if "picture" in n], (c, notes)


def test_brackets_go_to_powerpoint_as_shapes(tmp_path):
    """In every look: plain ones as PowerPoint's own brackets, cased and dashed ones as what they paint, drawn the same."""
    import io
    from mosaic import fuse
    from mosaic.assets import AssetCache
    from mosaic.export.gvmlwriter import write_gvml
    from mosaic.export.run import export_document
    looks = json.loads(_run("bracketlooks"))
    got = export_document(_doc(*[c["items"] for c in looks]), str(tmp_path / "deck"), formats=("pptx",))
    assert not got.get("errors") and not [w for w in got.get("warnings", []) if "exact picture" in w], got.get("warnings")
    with zipfile.ZipFile(got["files"][0]) as z:
        for i, c in enumerate(looks):
            xml = z.read(f"ppt/slides/slide{i + 1}.xml").decode()
            assert "<p:pic" not in xml and ("Clone" in xml) == c["label"], c
            assert all(it["stroke"]["width"] > 0 for g in c["items"] if g.get("callout") for k in g["items"] for it in [k, *k.get("items", [])] if it.get("part") in ("brace1", "brace2", "line1", "line2")), c
            if c["look"] == "plain" and c["go"] == "none":
                assert f'prst="{"rightBrace" if c["shape"] == "brace" else "rightBracket"}"' in xml, c
    for c in looks:
        doc = _doc(c["items"])
        data, notes = write_gvml(doc, doc["pages"][0], doc["pages"][0]["items"], AssetCache(str(tmp_path / "cache")))
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            xml = "".join(z.read(n).decode() for n in z.namelist() if "/drawing" in n and n.endswith(".xml"))
        assert "<a:pic" not in xml and not [n for n in notes if "picture" in n], (c, notes)
    painted = [next(it for g in c["items"] if g.get("callout") for it in g["items"] if it.get("part") == "brace1") for c in looks if c["go"] == "none" and c["look"] != "plain"]
    drawn = []
    for it in painted:
        one = {**fuse.fused([it]), "id": "o"}
        for i, k in enumerate(one.get("items", [])):
            k["id"] = f"o{i}"
        drawn.append([one])
    for it, x, y in zip(painted, _pngs(tmp_path, "own", *[[it] for it in painted]), _pngs(tmp_path, "shapes", *drawn)):
        assert _differ(x, y, 64) < 3, (it, _differ(x, y, 64))


def test_combine_keeps_a_brackets_label_off_its_tip():
    """What it spans moved here, its label dragged and its line restyled there: all kept, and no conflict. Compared, what
    follows isn't the callout restyled."""
    from mosaic.app.figurecombine import merge
    from mosaic.app.figurediff import compare
    base = _doc(next(c["items"] for c in json.loads(_run("bracketlooks")) if c["label"]))

    def callout(doc):
        return next(g for g in doc["pages"][0]["items"] if g.get("callout"))

    def shift(doc, dy):   # (as the editor draws it again)
        for it in callout(doc)["items"]:
            it["frame"][1] += dy
        k = callout(doc)["callout"]
        k["label"]["frame"][1] += dy
        k["from"]["seen"]["c"][1] += dy
    mine, theirs = copy.deepcopy(base), copy.deepcopy(base)
    for it in mine["pages"][0]["items"]:
        if it["id"] in ("a", "b"):
            it["frame"][1] += 12
    shift(mine, 12)
    got = {o["name"] or o["id"]: o["changes"] for o in compare(base, mine)["objects"]}
    assert set(map(tuple, got.values())) == {("moved",)} and "Callout" not in got, got
    k = callout(theirs)["callout"]
    k["label"]["off"] = [0, 15]
    k["label"]["frame"][0] += 15
    next(it for it in callout(theirs)["items"] if it["part"] == "label")["frame"][0] += 15
    next(it for it in callout(theirs)["items"] if it["part"] == "brace1")["stroke"]["color"] = "#ff0000"
    got = merge(base, mine, theirs)
    assert got["conflicts"] == [], got["conflicts"]
    c = callout(got["doc"])
    by = {it["part"]: it for it in c["items"]}
    assert by["brace1"]["stroke"]["color"] == "#ff0000" and by["brace1"]["frame"] == callout(mine)["items"][0]["frame"]
    assert c["callout"]["label"]["off"] == [0, 15] and c["callout"]["label"]["frame"] == callout(mine)["callout"]["label"]["frame"]


def test_compare_and_combine_know_a_leaders_label_and_its_bare_end():
    """Its label moved is a move of the label; its line following isn't the callout restyled. Combined, a label
    or a bare end moved on one side stays moved, and an empty frame too."""
    from mosaic.app.figurecombine import merge
    from mosaic.app.figurediff import compare
    looks = json.loads(_run("leaderlooks"))
    base = _doc(next(c["items"] for c in looks if c["own"]))

    def callout(doc):
        return next(g for g in doc["pages"][0]["items"] if g.get("callout"))

    def part(doc, name):
        return next(it for it in callout(doc)["items"] if it.get("part") == name)
    mine, theirs = copy.deepcopy(base), copy.deepcopy(base)
    part(theirs, "label")["frame"][0] += 30
    callout(theirs)["callout"]["to"]["frame"][0] += 30
    callout(theirs)["callout"]["way"] = -(callout(theirs)["callout"].get("way") or 1)
    callout(theirs)["callout"]["to"]["words"] = [1, 1, 1, 1]
    got = {o["name"] or o["id"]: o["changes"] for o in compare(base, theirs)["objects"]}
    assert list(got.values()) == [["moved"]], got
    part(mine, "line1")["stroke"]["color"] = "#ff0000"
    got = merge(base, mine, theirs)
    assert got["conflicts"] == [] and part(got["doc"], "label")["frame"] == part(theirs, "label")["frame"] and part(got["doc"], "line1")["stroke"]["color"] == "#ff0000"
    # An end on nothing, at either end
    for end, key in (("to", "frame"), ("from", "seen")):
        base2 = copy.deepcopy(base)
        c = callout(base2)["callout"]
        callout(base2)["items"] = [it for it in callout(base2)["items"] if it.get("part") != "label"]
        c["to"] = {"on": [], "frame": [200, 50, 0, 0], "rot": 0, "show": False}
        c["from"] = {**c["from"], "on": [], "seen": {"k": "point", "c": [50, 100]}}
        mine, theirs = copy.deepcopy(base2), copy.deepcopy(base2)
        callout(theirs)["callout"][end][key] = [230, 60, 0, 0] if end == "to" else {"k": "point", "c": [70, 110]}
        callout(mine)["callout"]["lines"]["shape"] = "straight"
        got = merge(base2, mine, theirs)
        assert got["conflicts"] == [] and callout(got["doc"])["callout"][end][key] == callout(theirs)["callout"][end][key], end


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


def test_combine_keeps_an_empty_frame_and_whats_left_out():
    """A flare's empty frame moved there and what it starts from moved here, with a side of the frame left out there and
    the lines restyled here: all kept, and no conflict. Compared, a side left out is the callout restyled."""
    from mosaic.app.figurecombine import merge
    from mosaic.app.figurediff import compare
    cases = {c["name"]: c["items"] for c in json.loads(_run("cuts"))}
    base = _doc(cases["plain: from where a line lands"])

    def callout(doc):
        return next(g for g in doc["pages"][0]["items"] if g.get("callout"))

    def part(doc, name):
        return next(k for it in callout(doc)["items"] for k in [it, *it.get("items", [])] if k.get("part") == name)
    assert not callout(base)["callout"]["to"]["on"]
    mine, theirs = copy.deepcopy(base), copy.deepcopy(base)
    callout(theirs)["callout"]["to"]["frame"][0] += 40
    part(theirs, "frame")["frame"][0] += 40
    callout(theirs)["callout"]["to"]["hide"] = [[1, 0, 1]]
    next(it for it in mine["pages"][0]["items"] if it["id"] == "s")["frame"][1] += 15
    callout(mine)["callout"]["from"]["seen"]["c"][1] += 15
    part(mine, "line1")["stroke"]["color"] = "#ff0000"
    got = {o["name"] or o["id"]: o["changes"] for o in compare(base, theirs)["objects"]}
    assert got["Callout"] == ["restyled"], got
    got = merge(base, mine, theirs)
    assert got["conflicts"] == [], got["conflicts"]
    c = callout(got["doc"])["callout"]
    assert c["to"]["frame"] == callout(theirs)["callout"]["to"]["frame"] and c["to"]["hide"] == [[1, 0, 1]] and part(got["doc"], "line1")["stroke"]["color"] == "#ff0000"
    # The side left out differently here: that's the one thing to choose
    callout(mine)["callout"]["to"]["hide"] = [[5, 0, 1]]
    got = merge(base, mine, theirs)
    assert len(got["conflicts"]) == 1, got["conflicts"]


def test_combine_a_bracket_whose_label_is_a_group():
    """What it spans moved differently on each side: its label, a box with words in a group, goes with it, and none of
    what's in that is a conflict."""
    from mosaic.app.figurecombine import merge
    base = _doc(next(c["after"] for c in json.loads(_run("hand")) if c["name"] == "a brace and words in a box"))

    def callout(doc):
        return next(g for g in doc["pages"][0]["items"] if g.get("callout"))

    def shift(doc, dy):
        for it in callout(doc)["items"]:
            for k in it.get("items", [it]):
                k["frame"][1] += dy
    mine, theirs = copy.deepcopy(base), copy.deepcopy(base)
    shift(mine, 12)
    shift(theirs, 30)
    assert merge(base, mine, theirs)["conflicts"] == []
