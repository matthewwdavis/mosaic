"""Where a shape's words go in it (2026-12-24): top, middle or bottom by the capitals, the ink or the line box (text
anchor_by), then shifted (text shift, as the words read). Drawn so on the page and in every export, and in PowerPoint by
insets that put them there (textlayout.drawn_insets). Shapes that say neither are laid out as before. Title tabs'
side (their room, the upgrade of tabs from before) is in tab_checks.mjs and the self-test."""
import itertools
import re

import pytest

from mosaic import model, plottext
from mosaic.export.pptxwriter import _text_body
from mosaic.export.run import export_document
from mosaic.resolve import DrawText, Resolver, flat_prims
from mosaic.textlayout import AUTOFIT_EXTRA, drawn_insets, first_baseline, layout_text


def body(*lines, by=None, anchor="ctr", shift=None, align="ctr", insets=(2.7, 0.8, 2.7, 0.8), size=6.0, wrap=False, runs=None):
    b = {"paragraphs": [{"align": align, "runs": runs}] if runs else [{"align": align, "runs": [{"t": t, "font": "Helvetica", "size": size}]} for t in lines],
         "insets": list(insets), "wrap": wrap, "anchor": anchor, "autofit": "shape"}
    if by:
        b["anchor_by"] = by
    if shift:
        b["shift"] = list(shift)
    return b


def fitted(b, w=100.0):
    """A box as tall as its words, as a title tab is."""
    return layout_text(b, w, 1e5).autofit_height


def ink(lay):
    """Where the letters drawn reach: (left, top, right, bottom)."""
    xs, ys = [], []
    for r in lay.runs:
        x = r.x
        for gid, adv in zip(r.gids, r.advances):
            box = r.face.ink(gid)
            if box:
                xs += [x + box[0] * r.size, x + box[2] * r.size]
                ys += [r.y - box[3] * r.size, r.y - box[1] * r.size]
            x += adv
    return min(xs), min(ys), max(xs), max(ys)


def caps_top(lay):
    r = lay.runs[0]
    return r.y - r.face.caps * r.size


# By the capitals: words with and without letters that hang below share a baseline, in the middle of the room
def test_capitals_share_a_baseline_in_the_middle():
    h = fitted(body("Wildtype"))
    a, b, c = (layout_text(body(t, by="caps"), 100, h) for t in ("Wildtype", "Clone", "gypsy"))
    assert a.runs[0].y == pytest.approx(b.runs[0].y, abs=1e-9) == pytest.approx(c.runs[0].y, abs=1e-9)
    # (the capitals' top to the baseline, as far from the top inset as the baseline is from the bottom one)
    assert caps_top(b) - 0.8 == pytest.approx(h - 0.8 - b.runs[0].y, abs=1e-6)
    # By the line box, "Clone" sat lower than its capitals' middle: by the capitals it's higher
    assert layout_text(body("Clone"), 100, h).runs[0].y > b.runs[0].y + 0.1


def test_by_the_ink_the_letters_drawn_are_in_the_middle():
    h = 12.0
    for t in ("Wildtype", "Clone", "gypsy", "ace", "Ty-12"):
        lay = layout_text(body(t, by="ink"), 100, h)
        _, top, _, bottom = ink(lay)
        assert (top + bottom) / 2 == pytest.approx(h / 2, abs=0.05), t
        assert top - 0.8 == pytest.approx(h - 0.8 - bottom, abs=0.05)


def test_top_and_bottom_by_each():
    h = 20.0
    for t in ("Wildtype", "Clone"):
        assert caps_top(layout_text(body(t, by="caps", anchor="t"), 100, h)) == pytest.approx(0.8, abs=1e-6)
        assert layout_text(body(t, by="caps", anchor="b"), 100, h).runs[0].y == pytest.approx(h - 0.8, abs=1e-6)
        assert ink(layout_text(body(t, by="ink", anchor="t"), 100, h))[1] == pytest.approx(0.8, abs=1e-6)
        assert ink(layout_text(body(t, by="ink", anchor="b"), 100, h))[3] == pytest.approx(h - 0.8, abs=1e-6)


def test_several_lines_go_by_the_first_capitals_and_the_last_baseline():
    b = body("Wildtype", "Clone 2", by="caps")
    h = fitted(b) + 6
    lay = layout_text(b, 100, h)
    first, last = lay.runs[0], lay.runs[-1]
    assert last.y > first.y + 5
    assert (caps_top(lay) + last.y) / 2 == pytest.approx(h / 2, abs=1e-6)
    _, top, _, bottom = ink(layout_text({**b, "anchor_by": "ink"}, 100, h))
    assert (top + bottom) / 2 == pytest.approx(h / 2, abs=0.05)


def test_mixed_sizes_and_raised_letters():
    runs = [{"t": "WT", "font": "Helvetica", "size": 6.0}, {"t": "-1", "font": "Helvetica", "size": 6.0, "baseline": 30},
            {"t": " Big", "font": "Times New Roman", "size": 9.0}]
    h = 16.0
    lay = layout_text(body(runs=runs, by="caps"), 100, h)
    base = {r.text.strip(): r.y for r in lay.runs}
    assert base["WT"] == pytest.approx(base["Big"]) and base["-1"] < base["WT"] - 1   # (one baseline for the line, the raised letters above it)
    big = next(r for r in lay.runs if r.text.strip() == "Big")
    assert (base["WT"] - big.face.caps * 9.0 + base["WT"]) / 2 == pytest.approx(h / 2, abs=1e-6)   # (by the line's largest capitals)
    _, top, _, bottom = ink(layout_text(body(runs=runs, by="ink"), 100, h))
    assert (top + bottom) / 2 == pytest.approx(h / 2, abs=0.05)


def test_shift_moves_the_words_as_they_read_for_each_align():
    h = 12.0
    for align, by in itertools.product(("l", "ctr", "r"), (None, "caps", "ink")):
        plain = layout_text(body("Wildtype", by=by, align=align), 100, h)
        moved = layout_text(body("Wildtype", by=by, align=align, shift=[1.25, -0.5]), 100, h)
        assert moved.runs[0].x == pytest.approx(plain.runs[0].x + 1.25)
        assert moved.runs[0].y == pytest.approx(plain.runs[0].y - 0.5)
        assert moved.offset[0] == pytest.approx(1.25) and moved.offset[1] == pytest.approx(plain.offset[1] - 0.5)
        assert moved.autofit_height == pytest.approx(plain.autofit_height) and moved.autofit_width == pytest.approx(plain.autofit_width)
    # (left on the left inset, right on the right one)
    assert layout_text(body("Wildtype", align="l"), 100, h).runs[0].x == pytest.approx(2.7)


def test_shapes_that_say_neither_are_laid_out_as_before():
    """The line box, from the formula used before 2026-12-24, and nothing moved: "line" said, the same."""
    for anchor, (w, h) in itertools.product(("t", "ctr", "b"), ((100, 12), (60, 40))):
        b = body("Wildtype", "gypsy", anchor=anchor, insets=(7.2, 3.6, 7.2, 3.6))
        lay = layout_text(b, w, h)
        assert lay.offset == (0.0, 0.0)
        assert [(r.x, r.y) for r in lay.runs] == [(r.x, r.y) for r in layout_text({**b, "anchor_by": "line", "shift": [0, 0]}, w, h).runs]
        face, size = lay.runs[0].face, 6.0
        line_h = lay.content_height / 2
        y0 = {"t": 3.6, "ctr": 3.6 + (h - 7.2 - lay.content_height - AUTOFIT_EXTRA) / 2, "b": h - 3.6 - lay.content_height - AUTOFIT_EXTRA}[anchor]
        assert lay.runs[0].y == pytest.approx(y0 + first_baseline(face, size, line_h))
        assert drawn_insets(b, w, h) == ([7.2, 3.6, 7.2, 3.6], anchor)


def test_a_shape_turned_on_its_side_shifts_along_its_words():
    def item(shift=None):
        return {"id": "s", "type": "shape", "geom": "rect", "frame": [100, 100, 40, 12], "rot": 90, "fill": None, "stroke": None,
                "text": body("Clone", by="caps", shift=shift, insets=(0, 0, 0, 0))}
    origin = lambda it: next(p for p in flat_prims(Resolver({"assets": {}}).resolve(it).prims) if isinstance(p, DrawText))
    a, b = origin(item()), origin(item([1.0, 0.0]))
    pa, pb = a.matrix.apply(a.runs[0].x, a.runs[0].y), b.matrix.apply(b.runs[0].x, b.runs[0].y)
    assert pb[0] == pytest.approx(pa[0], abs=1e-6) and pb[1] == pytest.approx(pa[1] + 1.0, abs=1e-6)   # (right as it reads: down the page)
    r = Resolver({"assets": {}}).resolve(item([1.0, 0.0]))
    assert r.text_off[0] == pytest.approx(1.0) and r.text_off[1] < 0   # (what the editor's typing is moved by)
    assert Resolver({"assets": {}}).resolve({**item(), "text": body("Clone", insets=(0, 0, 0, 0))}).text_off is None


# PowerPoint places words by the line box: the insets it's given put them where mosaic draws them
CASES = list(itertools.product(("t", "ctr", "b"), ("caps", "ink", None), ((0, 0), (0.6, -0.4), (-2.0, 1.5)), ("l", "ctr", "r"), (False, True)))


@pytest.mark.parametrize("anchor,by,shift,align,taller", CASES)
def test_powerpoint_insets_put_the_words_where_mosaic_draws_them(anchor, by, shift, align, taller):
    b = body("Wildtype", by=by, anchor=anchor, shift=shift, align=align)
    w, h = 60.0, fitted(b, 60.0) + (5.0 if taller else 0.0)
    ins, anc = drawn_insets(b, w, h)
    there = layout_text({**b, "insets": ins, "anchor": anc, "anchor_by": None, "shift": None}, w, h)
    here = layout_text(b, w, h)
    assert [(round(r.x, 6), round(r.y, 6)) for r in there.runs] == [(round(r.x, 6), round(r.y, 6)) for r in here.runs]
    # The offset taken from one inset to the opposite one where neither goes below 0 (the room between them, and a box
    # fitted to its words, the same size); else none below 0 all the same
    dx, dy = here.offset
    if min(0.8 + dy, 0.8 - dy) >= 0:
        assert ins == pytest.approx([2.7 + dx, 0.8 + dy, 2.7 - dx, 0.8 - dy]) and anc == anchor
    assert min(ins) >= 0


def test_powerpoint_export_writes_those_insets():
    it = {"id": "s", "type": "shape", "geom": "rect", "frame": [10, 10, 60, 9.0], "rot": 0, "fill": None, "stroke": None,
          "text": body("Clone", by="caps", shift=[0.5, 0])}
    xml = _text_body(it)
    got = {k: int(v) for k, v in re.findall(r'(lIns|tIns|rIns|bIns)="(\d+)"', xml)}
    ins, anc = drawn_insets(it["text"], 60, 9.0)
    assert got == {k: round(v * 12700) for k, v in zip(("lIns", "tIns", "rIns", "bIns"), ins)} and f'anchor="{anc}"' in xml
    assert got["lIns"] > got["rIns"] and got["tIns"] < got["bIns"]   # (right a little, and higher than by the line box)


# Exports draw the words where the editor does (both from the engine's layout)
@pytest.mark.parametrize("kind", ["pdf", "svg"])
def test_exports_place_the_words_as_laid_out(tmp_path, kind):
    items = [{"id": f"t{i}", "type": "shape", "geom": "rect", "frame": [20, 10 + 20 * i, 80, 12], "rot": 0, "fill": None, "stroke": None,
              "text": body(t, by=by, shift=shift)} for i, (t, by, shift) in enumerate([("Wildtype", "caps", None), ("Clone", "ink", [1.0, -0.5]), ("gypsy", None, [-0.7, 0.3])])]
    doc = model.new_document("w")
    doc["pages"][0].update({"width": 120.0, "height": 80.0, "items": items})
    export_document(doc, str(tmp_path / "w"), [kind])
    found = sorted(plottext.texts(str(tmp_path / f"w.{kind}"), kind, 0), key=lambda t: t["origin"][1])
    assert len(found) == 3
    for it, t in zip(items, found):
        r = layout_text(it["text"], 80, 12).runs[0]
        assert t["origin"][0] == pytest.approx(it["frame"][0] + r.x, abs=0.02)
        assert t["origin"][1] == pytest.approx(it["frame"][1] + r.y, abs=0.02)


def test_odd_values_are_ignored():
    h = 12.0
    plain = layout_text(body("Clone"), 100, h)
    for odd in ({"anchor_by": "middle"}, {"shift": "up"}, {"shift": [1]}, {"shift": [None, 0]}, {"shift": [1e9, 0]}):
        lay = layout_text({**body("Clone"), **odd}, 100, h)
        assert [(r.x, r.y) for r in lay.runs] == [(r.x, r.y) for r in plain.runs], odd


def test_compare_and_combine_know_them():
    from mosaic.app import figurecombine, figurediff
    shape = lambda text: {"id": "s", "type": "shape", "geom": "rect", "frame": [10, 10, 40, 12], "rot": 0, "fill": None, "stroke": None, "text": text}
    base, caps = shape(body("Clone")), shape(body("Clone", by="caps"))
    assert figurediff.changes(base, caps) == ["restyled"] and figurediff.changes(base, shape(body("Clone", shift=[0, -0.5]))) == ["restyled"]
    assert figurediff.changes(caps, shape(body("Clone", by="caps"))) == []
    # (one side lines its words up by the capitals, the other shifts them: both come in)
    merged, bad = figurecombine.merge_dict(base, caps, shape(body("Clone", shift=[0, -1])))
    assert not bad and merged["text"]["anchor_by"] == "caps" and merged["text"]["shift"] == [0, -1]
