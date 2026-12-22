"""Even dash spacing: a dash or dot on every corner and line end, whole repeats between them."""
import math
import random
import re

import pytest

from mosaic import dashes, model, presets
from mosaic.geometry import Path, dash_array
from mosaic.resolve import Resolver


def pieces(path: Path):
    """Each dash as its list of points (curves by their end points)."""
    return [[(s[-2], s[-1]) for s in sub.segs if s[0] in "MLC"] for sub in path.subpaths()]


def dot_centres(path: Path):
    return [p[0] for p in pieces(path)]


def near(p, q, tol=1e-6):
    return math.dist(p, q) < tol


def rect(w, h):
    return Path().move_to(0, 0).line_to(w, 0).line_to(w, h).line_to(0, h).close()


def test_dotted_rectangle_has_a_dot_on_every_corner_and_even_sides():
    dots = dot_centres(dashes.layout(rect(100, 60), [0, 4]).path())
    for corner in [(0, 0), (100, 0), (100, 60), (0, 60)]:
        assert sum(near(d, corner) for d in dots) == 1, corner
    for side, axis in [(lambda d: abs(d[1]) < 1e-9, 0), (lambda d: abs(d[0] - 100) < 1e-9, 1)]:
        xs = sorted(d[axis] for d in dots if side(d))
        gaps = [b - a for a, b in zip(xs, xs[1:])]
        assert max(gaps) - min(gaps) < 1e-6 and abs(gaps[0] - 4) < 0.2


def test_dashed_square_centres_a_dash_on_each_corner():
    for dash in pieces(dashes.layout(rect(60, 60), [8, 6]).path()):
        corner = [p for p in dash[1:-1]]
        if corner:   # the dash bends round a corner, with equal arms
            assert len(corner) == 1
            assert math.dist(dash[0], corner[0]) == pytest.approx(math.dist(corner[0], dash[-1]), abs=1e-6)
    bent = sum(1 for d in pieces(dashes.layout(rect(60, 60), [8, 6]).path()) if len(d) == 3)
    assert bent == 4


def test_closed_curves_have_no_seam():
    path = presets.shape_paths("ellipse", 50, 50)[0].path
    dots = dot_centres(dashes.layout(path, [0, 3]).path())
    steps = [math.dist(a, b) for a, b in zip(dots, dots[1:] + dots[:1])]
    assert max(steps) - min(steps) < 1e-3 * max(steps)


def test_lines_start_and_end_on_whole_dashes():
    d = pieces(dashes.layout(Path().move_to(0, 0).line_to(100, 0), [5, 3]).path())
    assert near(d[0][0], (0, 0)) and near(d[-1][-1], (100, 0))
    lengths = [math.dist(p[0], p[-1]) for p in d]
    gaps = [math.dist(a[-1], b[0]) for a, b in zip(d, d[1:])]
    assert max(lengths) - min(lengths) < 1e-6 and max(gaps) - min(gaps) < 1e-6


def test_a_bend_in_a_line_gets_a_dash_centred_on_it():
    path = Path().move_to(0, 0).line_to(50, 0).line_to(50, 40)
    bent = [p for p in pieces(dashes.layout(path, [4, 3]).path()) if len(p) == 3]
    assert len(bent) == 1 and near(bent[0][1], (50, 0))
    assert math.dist(bent[0][0], bent[0][1]) == pytest.approx(math.dist(bent[0][1], bent[0][2]), rel=0.1)


def test_rounded_corners_are_alike():
    path = presets.shape_paths("roundRect", 90, 60)[0].path
    dots = dot_centres(dashes.layout(path, [0, 4]).path())
    # Mirrored across both centre lines the dots land on each other
    for mirror in (lambda p: (90 - p[0], p[1]), lambda p: (p[0], 60 - p[1])):
        assert all(min(math.dist(mirror(d), e) for e in dots) < 1e-3 for d in dots)


def test_dots_on_tight_curves_keep_their_spacing():
    path = presets.shape_paths("roundRect", 60, 20, {"adj": 0.5})[0].path   # a stadium: tight ends
    dots = dot_centres(dashes.layout(path, [0, 2]).path())
    steps = [math.dist(a, b) for a, b in zip(dots, dots[1:] + dots[:1])]
    # Measured straight across, the dots round the ends are as far apart as along the sides
    # (each stretch between corners is fitted on its own, so allow a little between them)
    assert max(steps) / min(steps) < 1.06


def resolve_shape(stroke, geom="rect", outline=None):
    doc = model.new_document()
    item = {"id": "s", "type": "shape", "geom": geom, "frame": [10, 10, 80, 40], "rot": 0, "fill": None,
            "stroke": stroke}
    if outline:
        item["outline"] = outline
    return Resolver(doc).resolve(item).prims


def test_the_switch_keeps_powerpoints_spacing():
    stroke = {"color": "#000000", "width": 1, "dash": "dash", "cap": "flat"}
    even = resolve_shape(stroke)[0]
    assert even.stroke.dash is None and len(even.path.subpaths()) > 4
    plain = resolve_shape({**stroke, "even_dashes": False})[0]
    assert plain.stroke.dash == dash_array("dash", 1, "flat") and len(plain.path.subpaths()) == 1


def test_square_caps_become_flat_dashes_of_full_length():
    prim = resolve_shape({"color": "#000000", "width": 2, "dash": "sysDot", "cap": "square"})[0]
    assert prim.stroke.cap == "flat"
    lengths = {round(math.dist(p[0], p[-1]), 6) for p in pieces(prim.path) if len(p) == 2}
    assert lengths == {2.0}   # each dot a 2 pt square: the zero-length dash plus half a width each side


def test_outline_hugs_flat_dashes():
    prims = resolve_shape({"color": "#000000", "width": 1, "dash": "dash", "cap": "flat"},
                          outline={"color": "#ffffff", "width": 1, "opacity": 1})
    outline, line = prims[0], prims[1]
    assert outline.meta["role"] == "outline" and outline.stroke.dash is None
    straight = lambda path: sorted(math.dist(p[0], p[-1]) for p in pieces(path) if len(p) == 2)
    assert [round(o - m, 6) for o, m in zip(straight(outline.path), straight(line.path))] == [2.0] * len(straight(line.path))


def test_exports_draw_dashes_without_a_dash_pattern(cache, tmp_path):
    import pikepdf
    from mosaic.export.run import export_document
    doc = model.new_document()
    doc["pages"][0]["items"].append({"id": "s", "type": "shape", "geom": "roundRect", "frame": [10, 10, 80, 40],
                                     "rot": 0, "fill": None,
                                     "stroke": {"color": "#000000", "width": 1, "dash": "sysDot", "cap": "round"}})
    out = export_document(doc, str(tmp_path / "d"), ["pdf", "svg"], cache=cache)
    with pikepdf.open(out["files"][0]) as pdf:
        content = pdf.pages[0].Contents.read_bytes().decode("latin-1")
    svg = open(out["files"][1], encoding="utf-8").read()
    assert not re.search(r"\[[^\]]*\]\s+[\d.]+\s+d\b", content) and re.search(r"\b1 J\b", content)   # round caps, no dashes
    assert "stroke-dasharray" not in svg and "stroke-linecap:round" in svg


def test_dash_spacing_scales_the_gaps_only():
    # The gaps grow or shrink by the spacing, the dashes keeping their length
    assert dash_array("dash", 2, "flat", 0.5) == [8, 3]
    assert dash_array("dot", 1, "flat", 2.0) == [1, 6]
    assert dash_array("dashDot", 1, "round", 1.5) == [3, 5.5, 0, 5.5]   # (round caps: the visible gap is still 4.5 widths)
    assert dash_array("dash", 1, "flat", 1.0) == dash_array("dash", 1, "flat")
    # Drawn: a denser dotted line has more dots along the same length
    line = lambda spacing: {"id": "l", "type": "line", "points": [[0, 0], [100, 0]], "arrow_start": None, "arrow_end": None,
                            "stroke": {"color": "#000000", "width": 1, "dash": "dot", "cap": "round",
                                       **({"dash_spacing": spacing} if spacing != 1 else {})}}
    count = lambda spacing: len(pieces(Resolver({}).resolve(line(spacing)).prims[0].path))
    assert count(0.5) > count(1) > count(2)
    assert abs(count(1) - 26) <= 1 and abs(count(0.5) - 41) <= 1   # (a dot every 4 pt, then every 2.5 pt)


def test_dash_spacing_goes_to_powerpoint_as_a_custom_dash(cache, tmp_path):
    import zipfile
    from mosaic.export.run import export_document
    doc = model.new_document()
    for i, spacing in enumerate((None, 2.0)):
        st = {"color": "#000000", "width": 1, "dash": "sysDot", "cap": "flat", "even_dashes": False}
        if spacing:
            st["dash_spacing"] = spacing
        doc["pages"][0]["items"].append({"id": f"l{i}", "type": "line", "points": [[10, 10 + 20 * i], [90, 10 + 20 * i]],
                                         "arrow_start": None, "arrow_end": None, "stroke": st})
    export_document(doc, str(tmp_path / "d"), ["pptx"], cache=cache)
    xml = zipfile.ZipFile(tmp_path / "d.pptx").read("ppt/slides/slide1.xml").decode()
    assert '<a:prstDash val="sysDot"/>' in xml
    assert '<a:custDash><a:ds d="100000" sp="200000"/></a:custDash>' in xml


# Every dot drawn: a dot landing on the end of a stretch (a line's end, a corner, the middle of a rounded
# bend) was sometimes a dash of 1e-9 pt, too short to be drawn at all (2026-12-22, 185 of 800 lines)

def random_path(r, gentle):
    """Pieces end to end: `gentle`, a smooth S of cubics whose pieces meet without a corner, no
    hairpins; otherwise anything (bends, loops, straight pieces, sometimes closed)."""
    if gentle:
        p, x, y, slope = Path(), r.uniform(0, 20), r.uniform(40, 80), r.uniform(-0.5, 0.5)
        p.move_to(x, y)
        for _ in range(r.randint(1, 5)):
            step, after = r.uniform(15, 60), r.uniform(-0.5, 0.5)
            x1, y1 = x + step, y + step * r.uniform(-0.3, 0.3)
            p.curve_to(x + step / 3, y + slope * step / 3, x1 - step / 3, y1 - after * step / 3, x1, y1)
            x, y, slope = x1, y1, after
        return p
    at = lambda: (r.uniform(0, 200), r.uniform(0, 200))
    p = Path().move_to(*at())
    for _ in range(r.randint(1, 5)):
        p.line_to(*at()) if r.random() < 0.4 else p.curve_to(*at(), *at(), *at())
    return p.close() if r.random() < 0.3 else p


@pytest.mark.parametrize("pattern", [[0, 4], [0, 1.7], [4, 3], [3, 2, 0, 2]])
def test_smooth_lines_have_every_dash_and_dot_evenly_spaced(pattern):
    """As many as the length and pattern call for, the spacing the same across the pieces' joins."""
    r, period, first, k = random.Random(str(pattern)), sum(pattern), pattern[0], len(pattern) // 2
    for _ in range(150):
        path = random_path(r, gentle=True)
        drawn = dashes.layout(path, pattern).path().subpaths()
        assert all(len(s.segs) >= 2 for s in drawn)        # (a move alone draws nothing)
        ends = [(s.segs[0][1:3], s.segs[-1][-2:]) for s in drawn]
        assert near(ends[0][0], path.segs[0][1:3], 1e-3) and near(ends[-1][1], path.segs[-1][-2:], 2e-3)
        gaps = [math.dist(a[1], b[0]) for a, b in zip(ends, ends[1:])]
        # A line bending 45 degrees or more in all has a dash on its middle too: each part is fitted by itself
        (pieces_, closed), = dashes._subpaths(path)
        sub = dashes._Sub(pieces_, closed)
        stops, done = [0.0, *sub.corners(), sub.length], 0
        for i, (a, b) in enumerate(zip(stops, stops[1:])):
            half = first / 2 * ((i == 0) + (i == len(stops) - 2))   # half a first dash more at a line's end
            n = min((m for m in range(1, 200)), key=lambda m: abs(math.log((b - a) / (m * period + half))))
            for j in range(k):
                same = gaps[done:done + n * k][j::k]
                assert len(same) == n and max(same) - min(same) < 0.006 * period
            done += n * k
        assert done == len(gaps)


def test_any_line_draws_every_dot():
    """Bends, loops, hairpins and closed ones too: no dot missing, none left past the end or twice
    as far on as its neighbours, where a hairpin once kept the fit from landing on the end."""
    r = random.Random(7)
    for _ in range(600):
        path, gap = random_path(r, gentle=False), r.uniform(1.5, 8)
        laid = dashes.layout(path, [0, gap])
        drawn = laid.path().subpaths()
        assert len(drawn) == sum(len(spans) for _sub, spans in laid.parts)
        assert all(len(s.segs) == 2 and math.dist(s.segs[0][1:3], s.segs[1][1:3]) == pytest.approx(dashes.DOT) for s in drawn)
        assert [k for k, _x, _y in laid.sites()] == [f"d{j}m" for j in range(len(drawn))]   # to a line's end each is a dot
        for sub, spans in laid.parts:
            at = [a for a, _b in spans]
            assert at == sorted(at) and at[-1] <= sub.length + (at[0] if sub.closed else 0) + 1e-6
            steps = [math.dist(sub.point(a % sub.length if sub.closed else a), sub.point(b % sub.length if sub.closed else b))
                     for a, b in zip(at, at[1:])]
            assert not steps or max(steps) < 1.5 * gap


def test_every_writer_draws_every_dot(cache, tmp_path):
    """The drawing on the page, the PDF, the SVG and the slide: the same dots, all round."""
    import zipfile
    import pikepdf
    from mosaic.export.run import export_document
    doc, r = model.new_document(), random.Random(3)
    page, items = doc["pages"][0], []
    for i in range(40):
        pts = [[r.uniform(10, 200), r.uniform(10, 200)] for _ in range(3)]
        items.append({"id": f"l{i}", "type": "line", "points": pts, "curve": "smooth" if i % 2 else None, "arrow_start": None,
                      "arrow_end": None, "stroke": {"color": "#000000", "width": 1, "dash": "dot", "cap": "round"}})
    page["items"] = items
    prims = [Resolver(doc).resolve(it).prims[0] for it in items]
    assert all(p.stroke.cap == "round" for p in prims)
    want = sum(len(p.path.subpaths()) for p in prims)
    out = export_document(doc, str(tmp_path / "d"), ["pdf", "svg", "pptx"], cache=cache)["files"]
    with pikepdf.open(out[0]) as pdf:
        content = pdf.pages[0].Contents.read_bytes().decode("latin-1")
    assert len(re.findall(r"\bm\s+\S+\s+\S+\s+l\b", content)) == want
    svg = open(out[1], encoding="utf-8").read()
    assert len(re.findall(r"M[^MLCZ\"]+L", svg)) == want
    # PowerPoint gets such a line as a picture (its own dashes can't be spaced so), one for each
    with zipfile.ZipFile(out[2]) as z:
        media = [z.read(n).decode() for n in z.namelist() if n.endswith(".svg")]
    assert sum(len(re.findall(r"M[^MLCZ\"]+L", m)) for m in media) == want
