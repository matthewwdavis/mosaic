"""Fused groups whose shapes' lines and fills differ, for Keep each shape's line and fill (fuse_lines, fuse_fills,
2026-12-24): tests/test_fuse.py holds them to tests/data/fuse_own_golden.json. "before": as main drew them before the two
keys, so a group made before, or with them off, draws just as it did; write it only from the code before the change:

    MOSAIC_CODE=<a copy of that code> python tests/fuse_own_golden.py before

"own": as they're drawn with both keys on, from this code, so a later change to that drawing is seen:

    python tests/fuse_own_golden.py own
"""
from __future__ import annotations

import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import fuse_pictures_golden as base   # noqa: E402  (its MOSAIC_CODE, helpers and drawing)
from fuse_pictures_golden import box, line, photo, stroke   # noqa: E402
import fuse_dashes_golden as zoom   # noqa: E402

GOLDEN = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "fuse_own_golden.json")
ORANGE, BLUE = "#d55e00", {"color": "#88ccee"}


def cases() -> dict:
    """{name: (items, the group's other keys)}: two boxes lined and filled differently, and with what goes with them"""
    two = [box("a", 10, 10, 50, 40, stroke=stroke(1)), box("b", 40, 30, 50, 40, fill=dict(BLUE), stroke=stroke(3, ORANGE))]
    callout = zoom.zoom_callout()
    callout[1] = {**callout[1], "stroke": {**callout[1]["stroke"], "color": "#cc79a7", "width": 1.5}}
    white = {"color": "#ffffff", "width": 2, "dash": "solid", "cap": "flat", "join": "miter", "opacity": 1}
    return {
        "two_boxes": (two, {}),
        "two_boxes_rounded": (two, {"fuse_round": 2}),
        "two_boxes_and_a_line": ([*two, line("l", (90, 50), (130, 50), width=1)], {}),
        "a_dashed_box": ([{**two[0], "stroke": stroke(1, dash="dash")}, two[1]], {"fuse_dashes": True}),
        "outlined_boxes": ([{**two[0], "stroke": dict(white), "outline": {"color": "#000000", "width": 1}},
                            {**two[1], "stroke": {**white, "width": 4}, "outline": {"color": "#000000", "width": 1}}], {}),
        "a_photo_and_a_box": ([photo("p", 10, 10, 50, 40, border={"color": "#000000", "width": 1}), two[1]], {}),
        "zoom_callout": (callout, {"fuse_dashes": True}),
        "box_with_no_fill": ([{**two[0], "fill": None}, two[1]], {}),
        "box_with_no_line": ([{**two[0], "stroke": None}, two[1]], {}),
    }


def golden(own: bool) -> dict:
    keys = {"fuse_lines": True, "fuse_fills": True} if own else {}
    return {name: base.drawn(items, **how, **keys) for name, (items, how) in cases().items()}


if __name__ == "__main__":
    which = sys.argv[1] if len(sys.argv) > 1 else ""
    if which not in ("before", "own"):
        sys.exit("say which: before (from the code before the change) or own")
    data = json.load(open(GOLDEN, encoding="utf-8")) if os.path.exists(GOLDEN) else {}
    data[which] = golden(which == "own")
    os.makedirs(os.path.dirname(GOLDEN), exist_ok=True)
    with open(GOLDEN, "w", encoding="utf-8") as fh:
        json.dump(data, fh, indent=1, sort_keys=True)
    print(f"wrote {which} in {GOLDEN}")
