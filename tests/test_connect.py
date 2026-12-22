"""Connection points: corners and side middles of a shape's own outline, ends, dashes."""
import math

import pytest

from mosaic import connect
from mosaic.app.api import Api


def sites(geom, stroke=None, w=100, h=60, **kw):
    item = {"geom": geom, "frame": [0, 0, w, h], "stroke": stroke or {"width": 1}, **kw}
    return {k: (u, v) for k, u, v in connect.shape_sites(item)}


def test_rectangle_has_its_corners_and_side_middles():
    s = sites("rect")
    assert [x for k in range(4) for x in s[f"c{k}"]] == pytest.approx([0, 0, 1, 0, 1, 1, 0, 1])
    assert [x for k in range(4) for x in s[f"m{k}"]] == pytest.approx([0.5, 0, 1, 0.5, 0.5, 1, 0, 0.5])
    assert len(s) == 8


def test_triangle_and_star_use_their_real_corners():
    s = sites("triangle")
    flat = lambda kind: [x for k, v in sorted(s.items(), key=lambda kv: kv[1]) if k[0] == kind for x in v]
    assert flat("c") == pytest.approx([0, 1, 0.5, 0, 1, 1])
    assert flat("m") == pytest.approx([0.25, 0.5, 0.5, 1, 0.75, 0.5])
    star = sites("star5", w=100, h=100)
    assert sum(k[0] == "c" for k in star) == 10 and sum(k[0] == "m" for k in star) == 10


def test_ellipse_gets_eight_points_round_it():
    s = sites("ellipse", w=80, h=80)
    assert sorted(s) == [f"p{k}" for k in range(8)]
    for u, v in s.values():   # all on the circle
        assert math.hypot(u - 0.5, v - 0.5) == pytest.approx(0.5, abs=1e-3)
    assert s["p0"] == pytest.approx((1, 0.5)) and s["p6"] == pytest.approx((0.5, 0))


def test_rounded_corners_attach_at_their_middles():
    s = sites("roundRect")
    assert 0 < s["c0"][0] < 0.1 and 0 < s["c0"][1] < 0.1      # on the rounded corner, inside the frame's
    assert s["m0"] == pytest.approx((0.5, 0), abs=1e-6)


def test_open_shapes_attach_at_their_ends_too():
    s = sites("arc")
    assert s["e0"] == pytest.approx((0.5, 0), abs=1e-6) and s["e1"] == pytest.approx((1, 0.5), abs=1e-6)


def test_dashed_outlines_add_each_dashs_ends_and_middle():
    dotted = sites("rect", {"width": 2, "dash": "sysDot", "cap": "round"})
    dots = [v for k, v in dotted.items() if k.startswith("d")]
    assert all(k.endswith("m") for k in dotted if k.startswith("d"))      # a dot has only its middle
    for corner in [(0, 0), (1, 0), (1, 1), (0, 1)]:                          # a dot on every corner
        assert any(math.dist(d, corner) < 1e-6 for d in dots)
    dashed = sites("rect", {"width": 1, "dash": "dash", "cap": "flat"})
    starts = [k for k in dashed if k.startswith("d") and k.endswith("s")]
    assert starts and all(k[:-1] + "m" in dashed and k[:-1] + "e" in dashed for k in starts)


def test_the_engine_returns_connection_points(tmp_path, monkeypatch):
    monkeypatch.setenv("MOSAIC_HOME", str(tmp_path))
    api = Api()
    shape = {"id": "s", "type": "shape", "geom": "rect", "frame": [10, 10, 50, 30], "rot": 0, "fill": None,
             "stroke": {"color": "#000000", "width": 1}}
    line = {"id": "l", "type": "line", "points": [[0, 0], [100, 0]],
            "stroke": {"color": "#000000", "width": 1, "dash": "dash", "cap": "flat"}}
    res = {r["id"]: r for r in api.resolve({}, [shape, line])}
    assert ["c0", 0.0, 0.0] in [list(x) for x in res["s"]["sites"]]
    dash_sites = res["l"]["sites"]
    assert dash_sites[0][0] == "d0s" and dash_sites[0][1:] == pytest.approx([0, 0])   # the first dash starts at the end
    assert dash_sites[-1][0].endswith("e") and dash_sites[-1][1:] == pytest.approx([100, 0])


# A fused group's merged outline (fuse.outline): where line ends attach to it, on the page

def fused(*items, **kw):
    return {"id": "fused-g", "type": "group", "fuse": True, "fused": True, "group": "g", "items": list(items), **kw}


def part(i, frame, geom="rect", **kw):
    return {"id": i, "type": "shape", "geom": geom, "frame": frame, "rot": 0, "fill": {"color": "#ffd700"},
            "stroke": {"color": "#000000", "width": 1, "dash": "solid"}, **kw}


def points(group, **kw):
    out = connect.fused_sites(group, **kw)
    assert len({k for k, _x, _y in out}) == len(out)   # (each name once)
    return {k: (x, y) for k, x, y in out}


def has(found, *want, kind="", tol=0.01):
    return all(any(k.startswith(kind) and math.dist(p, q) < tol for k, p in found.items()) for q in want)


def test_a_fused_outline_has_the_corners_and_side_middles_of_the_merged_shape():
    s = points(fused(part("a", [0, 0, 60, 40]), part("b", [40, 20, 60, 40])))
    # (two boxes overlapping: the L-shaped steps between them, not the corners buried inside)
    assert has(s, (0, 0), (60, 0), (60, 20), (100, 20), (100, 60), (40, 60), (40, 40), (0, 40), kind="c")
    assert has(s, (30, 0), (60, 10), (80, 20), (0, 20), kind="m")
    assert not has(s, (60, 40)) and not has(s, (40, 20)) and len(s) == 16


def test_a_fused_outline_in_pieces_or_with_a_hole_has_points_all_round():
    apart = points(fused(part("a", [0, 0, 20, 20]), part("b", [50, 0, 20, 20], "ellipse")))
    assert has(apart, (0, 0), (20, 20), kind="c") and has(apart, (70, 10), (60, 0), kind="p", tol=0.02)
    frame = [part("n", [0, 0, 90, 10]), part("s", [0, 50, 90, 10]), part("w", [0, 0, 10, 60]), part("e", [80, 0, 10, 60])]
    assert has(points(fused(*frame)), (0, 0), (90, 60), (10, 10), (80, 50), kind="c")


def test_round_joins_move_the_points_onto_the_rounded_corner():
    sharp, joined = (points(fused(part("a", [0, 0, 60, 40]), part("b", [40, 20, 60, 40]), **kw)) for kw in ({}, {"fuse_round": 5}))
    assert has(sharp, (60, 20), kind="c") and not has(joined, (60, 20))
    assert has(joined, (60 + 5 * (1 - 2 ** -0.5), 20 - 5 * (1 - 2 ** -0.5)), kind="c", tol=0.05)
    assert has(joined, (0, 0), (100, 60), kind="c")   # (its own corners stay)


def test_the_editor_gets_a_fused_outlines_points_dashes_too():
    dashed = {"color": "#000000", "width": 1, "dash": "dash", "cap": "flat"}
    a, b = part("a", [0, 0, 60, 40], stroke=dashed), part("b", [40, 20, 60, 40], stroke=dashed)
    res = Api().resolve({}, [fused(a, b)])[0]
    keys = [k for k, _x, _y in res["sites"]]
    assert "c0" in keys and "m0" in keys and any(k.startswith("d") and k.endswith("s") for k in keys)
    assert "sites" not in Api().resolve({}, [{"id": "g", "type": "group", "fuse": True, "items": [a, b]}])[0]   # (only its drawing's)


def test_nothing_drawn_as_one_has_no_points():
    assert connect.fused_sites(fused(part("a", [0, 0, 60, 40]))) == []


@pytest.mark.parametrize("radius", [1, 6, 14])
def test_round_joins_keep_the_corners_names(radius):
    """An end on a freeform's corner stays on that corner as its Round joins are switched on and changed."""
    cmds = [["M", 0, 0], ["L", 40, 0], ["L", 40, 60], ["L", 100, 60], ["L", 100, 100], ["L", 0, 100], ["Z"]]
    hole = [["M", 60, 70], ["L", 60, 90], ["L", 90, 90], ["L", 90, 70], ["Z"]]
    item = {"type": "shape", "geom": "custom", "frame": [10, 20, 100, 100], "fill": {"color": "#ffffff"}, "stroke": {"color": "#000000", "width": 1},
            "path": {"subpaths": [{"w": 100, "h": 100, "cmds": cmds + hole, "fill": True, "stroke": True}]}}
    sharp = {k: (x, y) for k, x, y in connect.shape_sites(item)}
    soft = {k: (x, y) for k, x, y in connect.shape_sites({**item, "round_joins": radius})}
    assert set(soft) == set(sharp)
    for key, at in sharp.items():
        far = math.dist(at, soft[key])
        assert (0 < far < radius / 100) if key == "c2" else far < (radius / 100 if key[0] == "m" else 1e-6), key
