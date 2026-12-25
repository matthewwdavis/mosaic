"""Fused groups whose lines are dashed differently, as main drew them before Keep each line's dashes (fuse_dashes,
2026-12-24): tests/test_fuse.py holds them to tests/data/fuse_dashes_golden.json, so a group made before, without the
key, draws as it did. Write that file again only from the code before the change:

    MOSAIC_CODE=<a copy of that code> python tests/fuse_dashes_golden.py

One case changed since on purpose: dashed_line_into_a_box (2026-12-24, a line drawn on inside an empty shape, as
unfused), its entry written by the code with that change, the others as they were.
"""
from __future__ import annotations

import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import fuse_pictures_golden as base   # noqa: E402  (its MOSAIC_CODE, helpers and drawing)
from fuse_pictures_golden import box, line, stroke   # noqa: E402

GOLDEN = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "fuse_dashes_golden.json")
WHITE = {"color": "#ffffff", "width": 0.75, "dash": "solid", "cap": "round", "join": "miter", "opacity": 1}
EDGE = {"color": "#000000", "width": 0.5}


def zoom_callout() -> list:
    """A hand-built zoom callout, as a figure made in PowerPoint has them: a small dashed box round the detail, the big
    frame and two connectors, all white 0.75 pt lines with a black 0.5 pt outline."""
    return [
        {"id": "rr70", "name": "Rounded Rectangle 70", "type": "shape", "geom": "roundRect", "frame": [159.62, 27.99, 7.49, 7.18], "rot": 0,
         "fill": None, "stroke": {**WHITE, "dash": "dash", "dash_spacing": 0.7}, "outline": dict(EDGE)},
        {"id": "rr71", "name": "Rounded Rectangle 71", "type": "shape", "geom": "roundRect", "frame": [175.71, 2.66, 93.98, 54.71], "rot": 0,
         "fill": None, "stroke": dict(WHITE), "outline": dict(EDGE)},
        {"id": "sc76", "name": "Straight Connector 76", "type": "line", "points": [[167.11, 27.99], [176.01, 5.23]], "stroke": dict(WHITE),
         "outline": dict(EDGE), "arrow_start": None, "arrow_end": None},
        {"id": "sc77", "name": "Straight Connector 77", "type": "line", "points": [[167.11, 35.66], [176.18, 55.22]], "stroke": dict(WHITE),
         "outline": dict(EDGE), "arrow_start": None, "arrow_end": None},
    ]


def cases() -> dict:
    return {
        "zoom_callout": (zoom_callout(), {}),
        "zoom_callout_coloured": (zoom_callout(), {"fuse_colors": True}),
        "zoom_callout_rounded": (zoom_callout(), {"fuse_round": 1.5}),
        "filled_box_and_dashed_frame": ([box("b", 10, 10), box("f", 30, 25, fill=None, stroke=stroke(1, dash="dash"))], {}),
        "dashed_box_over_a_filled_one": ([box("b", 10, 10), box("f", 30, 25, stroke=stroke(1, dash="sysDot", cap="round"))], {}),
        "dashed_line_into_a_box": ([line("l", (0, 30), (40, 30), width=1, stroke=stroke(1, dash="dash")), box("b", 30, 10, fill=None, stroke=stroke(1))], {}),
    }


def golden() -> dict:
    out = {}
    for name, (items, how) in cases().items():
        out[name] = base.drawn(items, **how)
    return out


if __name__ == "__main__":
    data = golden()
    os.makedirs(os.path.dirname(GOLDEN), exist_ok=True)
    with open(GOLDEN, "w") as fh:
        json.dump(data, fh, indent=1, sort_keys=True)
    print("wrote", GOLDEN)
