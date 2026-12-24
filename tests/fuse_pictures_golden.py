"""Fused groups with pictures in them that have no border, as main drew them before a picture's border could fuse
(2026-12-24): tests/test_fuse_pictures.py holds them to tests/data/fuse_pictures_golden.json, so nothing made before
changes. Run from the project folder to write that file again (only ever from the code before the change):

    python tests/fuse_pictures_golden.py
    MOSAIC_CODE=<a copy of that code> python tests/fuse_pictures_golden.py   # (the code before it, from anywhere)
"""
from __future__ import annotations

import json
import os
import re
import sys

sys.path.insert(0, os.environ.get("MOSAIC_CODE") or os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from mosaic import fuse   # noqa: E402
from mosaic.resolve import DrawGroup, Resolver   # noqa: E402

GOLDEN = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "fuse_pictures_golden.json")
DOC = {"assets": {"a": {"size_pt": [120.0, 80.0]}}}


def stroke(width=0.5, color="#000000", **kw):
    return {"color": color, "width": width, "dash": "solid", "cap": "flat", "join": "miter", "opacity": 1, **kw}


def box(id_, x, y, w=40, h=30, **kw):
    return {"id": id_, "type": "shape", "geom": "rect", "frame": [x, y, w, h], "rot": 0, "fill": {"color": "#ffd700"}, "stroke": stroke(), **kw}


def line(id_, *points, width=4, **kw):
    return {"id": id_, "type": "line", "points": [list(p) for p in points], "stroke": stroke(width), "arrow_start": None, "arrow_end": None, **kw}


def photo(id_, x, y, w=60, h=40, **kw):
    return {"id": id_, "type": "picture", "asset": "a", "frame": [x, y, w, h], "rot": 0, "crop": [0, 0, 0, 0], **kw}


HEAD = {"type": "triangle", "w": "med", "len": "med"}


def cases() -> dict:
    """Fused groups whose pictures have no border to fuse: none, one of no width, an outline left over, hidden"""
    words = {"paragraphs": [{"align": "ctr", "runs": [{"t": "Gene", "font": "Helvetica", "size": 6, "color": "#000000"}]}]}
    return {
        "picture_under": [photo("p", 20, 20), box("b", 70, 30), line("l", (10, 90), (90, 50), arrow_end=HEAD)],
        "picture_between": [box("b", 10, 10, fill=None, stroke=stroke(1)), photo("p", 20, 20, rot=20), line("l", (0, 60), (100, 60))],
        "picture_over": [box("b", 10, 10, 80, 60), line("l", (0, 30), (120, 30), width=2), photo("p", 30, 20, opacity=0.5)],
        "cropped_and_turned": [photo("p", 20, 20, mask={"geom": "ellipse"}, rot=30, flip_h=True), box("b", 50, 30, text=words),
                               box("c", 60, 50, geom="ellipse")],
        "border_of_no_width": [photo("p", 20, 20, border={"color": "#ff0000", "width": 0}), box("b", 60, 20), box("c", 20, 70)],
        "outline_left_over": [photo("p", 20, 20, outline={"color": "#ffffff", "width": 1}), box("b", 60, 20), line("l", (0, 0), (100, 100))],
        "hidden_bordered": [photo("p", 20, 20, border={"color": "#000000", "width": 1}, hidden=True), box("b", 60, 20), box("c", 20, 70)],
        "in_a_panel_group": [{"id": "panel", "type": "group", "items": [photo("p", 20, 20), box("t", 22, 22, 10, 8, text=words)]},
                             box("b", 10, 10, 100, 70, fill=None, stroke=stroke(2)), line("l", (110, 40), (150, 40), arrow_start=HEAD)],
        "rounded_and_coloured": [photo("p", 20, 20), box("b", 70, 30), line("l", (10, 90), (90, 50), arrow_end=HEAD, stroke=stroke(3, "#cc0000"))],
    }


def drawn(items: list, **how) -> list:
    group = {"id": "g", "type": "group", "items": items, "fuse": True, **how}
    resolver = Resolver(DOC)
    resolver.use_page([group])

    def flat(prims):
        return [q for p in prims for q in (flat(p.prims) if isinstance(p, DrawGroup) else [p])]
    return [re.sub(r" object at 0x[0-9a-f]+", "", repr(p)) for p in flat(resolver.resolve(group).prims)]   # (a font face's address aside)


def golden() -> dict:
    out = {}
    for name, items in cases().items():
        how = {"fuse_round": 3, "fuse_colors": True} if name == "rounded_and_coloured" else {}
        group = {"id": "g", "type": "group", "items": items, "fuse": True, **how}
        perm = fuse.permanent(group)
        edge = fuse.outline(group)
        out[name] = {"drawn": drawn(items, **how), "permanent": json.loads(json.dumps(perm)) if perm else None,
                     "outline": edge.to_svg(4) if edge is not None else None}
    return out


if __name__ == "__main__":
    os.makedirs(os.path.dirname(GOLDEN), exist_ok=True)
    with open(GOLDEN, "w", encoding="utf-8") as fh:
        json.dump(golden(), fh, indent=1, sort_keys=True)
    print(f"wrote {GOLDEN}")
