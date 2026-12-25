"""The document model: plain JSON shared by the editor, the engine and .mosaic files.

Coordinates are points (1/72 in) on the page, origin top-left, y down. A page is {id, name,
width, height, background, preset, guides, items}; guides {x: [...], y: [...]} are the positions
of its vertical and horizontal guides, which help with lining things up and are never exported.
Every item has an `id` and a `type`:

- picture  {asset, page_index, frame [x, y, w, h], crop [l, t, r, b] (fractions), rot,
            flip_h, flip_v, opacity, source: auto|pdf|svg|png, mask {geom, adj, rounding}: cropped to
            that shape, fitted to the frame (geom custom: path {subpaths} and even_odd, the outline
            of a shape drawn over it, in the frame's own points); border {color, width, swatch, dash,
            dash_spacing, even_dashes, cap, join, opacity, fade}: a line round it (flat ends and sharp
            corners unless it says otherwise); outline: round the border, only with one;
            border.fade true (2026-12-24): the picture's opacity fades the border and its outline
            too, picture, border and outline as one layer (resolve._picture); absent, only the
            picture fades, as before. It goes with the border; on a frame whose line is on its
            title tabs' edge part it does nothing (the line goes round the tabs too);
            scale (see scalebar); measured {line: [[x, y], [x, y]] in its source's points, length,
            unit}: the line last measured on it and the length typed, kept to show and start from
            when it's measured again; inset {box}: a zoom inset showing what's in that box (zoom.js); picture_kind:
            photo|combination|line_art, for journals' resolution rules (guessed when absent,
            picturekind.py); before_reload {size, frame, crop, mask, shown}: the crop and scale it had
            before its file came back at another size and reset it to 100% (refresh.take_new_file,
            ui/js/reloadreset.js), for Restore previous adjustments; absent in older documents}
            A zoom inset's box is a shape with zoom {picture, seen}, and its two lines have zoomline
            {box, inset, which}; the editor keeps the three in step
- shape    {geom (DrawingML preset name or "custom"), adj, frame, rot, flip_h, flip_v,
            stroke, fill, arrow_start, arrow_end, path (custom), text, textbox, outline, rounding,
            round_joins (custom)}
- line     {points [[x, y], ...], curve: straight|smooth, stroke, arrow_start, arrow_end, outline,
            start_link, end_link}: a link {item, site, at} attaches that end to another object's
            connection point (connect.py), and the editor keeps the end there. A dash's point
            (site "d12m") also keeps `at`, where it is in the object's own terms (a shape's frame
            fractions, a line's offset from its first point): dash numbers change with the dashes,
            so the editor holds it by place (canvas.linkSite). An end on a fused group's merged
            outline is {item: the group, site, on, at}: `on` the line or shape in it that point is
            on, `at` where on that (a shape's frame fractions; a line's fraction of the way from its
            start to its end, and points to its right), what it's held by (canvas.linkNow). Unfused,
            the end is on one of those objects, with was {site, on, at} for when they're fused again
- scalebar {picture, length, unit, frame, rot, anchor {corner: tl|tr|bl|br, dx, dy, turn, mirror, seen}, thickness, size,
            label: above|below|left|right|none, color, swatch, font, bold, italic, text_style, gap,
            bar_w, label_w (left or right only: the bar's length and its letters' width as the
            engine last measured them, in pt; the frame holds the bar, the gap and the letters),
            ends: square|round (round: half-round ends within the length, tips at its ends),
            opacity (all of it), outline {..., lines: false (not round the bar), text: true (round
            the label's letters too)}}: a bar
            `length` long on its picture, which has scale {per_pt, unit, how}: the real length of
            one point of its source. The editor keeps the frame in step with the picture
            (scalebar.js; the anchor is the corner of its outline as turned, in the picture's own
            space, unturned and unflipped, with the bar's way there: turn); the engine draws the
            frame, turned by rot about its middle, label and all. gap: from the bar to the
            letters' outline in pt (absent: above or below, as before 2026-11-17, the line box
            0.3 sizes off; left or right, the letters 0.3 sizes off). Left or right, the middle
            of the numbers' height is level with the bar's middle.
            text_style: a text style whose font, size, bold and italic the label follows
- bracket  {frame, label, dir: up|down|left|right (the label's side), tick (upright ones), size, font,
            bold, italic, text_style, gap, stroke (a line's: round ends and mitred corners to
            start; the label in its colour and transparency), outline (as a scale bar's: lines,
            text)}: a significance bracket; across, its ticks are as long as the frame leaves below
            (or above) the label's room: a line of text and the gap (resolve._bracket). Brackets
            from before 2026-11-18 have color, swatch and line_width instead of stroke, and get
            one when a figure opens or they're pasted (brackets.upgradeItems). A rich label has
            text {paragraphs: [{runs}]}, a text box's, its runs holding only what differs from the
            whole label's font, size, bold and italic (label is then its letters); a quick-set
            p-value keeps pset {v: "0.05", sig} while it's as set, and is re-lettered as each
            page's journal writes P values (house_style.p), or as meta.p_letter (p or P) says
- group    {items: [...], clip, rot, pivot, fuse, fuse_round, fuse_line, fuse_fill, fuse_colors, fuse_dashes, fuse_hide, fuse_lines, fuse_fills}   children keep page coordinates; with clip true it's a clipping
            mask: its last item, a shape, clips the others and isn't drawn. rot: how far the group
            has turned as a whole since it was made (degrees clockwise), for the editor only: its
            Rotation field, and its outline, handles and size along its own sides
            (canvas.turnedFrame); its children already carry the turn, so nothing draws it. pivot:
            [u, v], the point it turns about in the editor, as fractions of its outline along its
            own sides ([0, 0] its top left before it was turned; absent, the middle). fuse
            true: its lines, arrows and shapes (those of groups in it too) are drawn as one, their
            outlines merged, with the top shape's line and the top filled one's fill (fuse.py);
            they stay as they are here, and without it they overlap as ever. A picture with a
            border fuses as a shape with no fill, its border its line: the picture is drawn in its
            place without it, the merged line over the topmost such picture (fuse.as_shape).
            fuse_round: the radius (points) of the corners where they meet; absent, sharp.
            fuse_line, fuse_fill: the ids of the objects in it whose line and fill it has instead
            (ignored for one that isn't there or has none). fuse_colors true: its lines keep
            their own colours. fuse_dashes true: each shape (or picture's border) keeps its own
            dashes along its part of the line round them, where they are on its own; "joins": laid
            out again with a dash centred where each line leaves it; absent or false, the line round
            them has one line's dashes, as before it existed. fuse_hide: [[id, from, to], ...],
            parts of the line round closed members left out, from one place on the member's own
            outline clockwise to another: k + f along its stretches, or a line's id (fuselines.py).
            fuse_lines true: each shape (or picture's border) keeps its own line colour, transparency
            and width along its part of the line round them; fuse_fills true: each filled shape keeps
            its own fill in its own area, the top one's where they overlap; absent or false, one
            object's line and fill, as before they existed (the editor sets them when one shape's line
            or fill is changed once fused, and false when they're unticked). callout: {kind, from, to, lines, area, side, kept}, a callout: where it
            starts, what its frame goes round and how its lines run, which the editor draws its items
            from again when what it joins moves (ui/js/callout.js has the keys); its items are
            as they were last drawn, so nothing else needs it. tabs: {rows, on, margin, r, hand, at, seen, lent, away}: a
            frame with title tabs, which the editor places and draws again as the frame, or their words, change
            (ui/js/tabs.js has the keys): the frame (part base), its tabs (shapes with their words and tab:
            {side, at, sit, gap, over, end, r, join, between, round, reads, pad, w, h, fill, line, n}), and the
            frame's line, which goes round them all (part edge; the frame has none itself meanwhile). In a
            callout the tabs are in its own group, on its frame
part    what an object of a callout is (area, copy, line1, line2, frame, open, mark, fill, join, label, brace1, brace2; copy: a
        zoom's area enlarged, the picture again with its crop kept in step; label: a leader's or bracket's
        own text; brace1, brace2: the bracket or brace on what it starts from and on what it goes to);
        callout_of: the callout whose frame's fill a shape beside it is, under the panels

adj     {name: value}: a preset's adjust values as fractions, or degrees for angles (presets.py)
rounding 0..1: corner rounding of a shape's straight-edged corners (1 = as round as fits)
round_joins: the radius (points) of a freeform's corners that turn inwards; absent, sharp. Its path
        keeps its own points (fuse.round_inward)
fill_reach inner|outer: a shape's or area fill's fill stops at its lines' inner edge, or reaches
        their outer edge, rather than their middle (absent); shows through dashed, dotted or
        see-through lines (fillreach.py)
arrow_start, arrow_end {type: triangle|stealth|arrow|oval|diamond, w, len: xs|sm|med|lg|xl, rounding 0..1}
        (xs and xl are mosaic's own; PowerPoint exports draw a line with them as a picture)
outline {color, width, opacity, type}: a contour of `width` points in another colour around
        everything the item draws; its opacity applies to the contour as a whole. type:
        outside (default; underneath, so it shows only outside a filled shape), both (round
        the line on both sides, over the fill), outside_gaps (underneath, leaving a dashed
        line's gaps empty), both_filled (both sides, running on through a dashed line's gaps),
        inside / inside_gaps (outside / outside_gaps kept to the shape's area, over the fill),
        outside_only / outside_only_gaps (outside / outside_gaps kept off the area of an
        unfilled shape too); the editor offers these as Sides and Gaps (resolve.with_outline)

swatches (on the document) [{id, name, color}]: named colours. A colour picked from one (a stroke,
        fill, outline, gradient stop or text run) carries swatch: id beside its color, and the
        editor recolours it when the swatch changes; only color is drawn
stroke {color, width, dash (preset or list of widths), cap: flat|round|square,
        join: round|miter|bevel, opacity, even_dashes: false for PowerPoint's dash spacing
        (absent or true: a dash on every corner and end, evenly spaced; dashes.py),
        dash_spacing: the gaps between dashes and dots as a multiple of the style's (absent: 1;
        0.5 twice as dense)}
fill   {color, opacity}
object_styles (on the document) [{id, name, stroke, fill, outline, arrow_start, arrow_end, aspects}]:
        named looks for lines and shapes (only the parts the object it was made from has); an
        item using one has object_style: id and keeps the look itself. aspects: the keys the
        style sets (ui/js/objectstyles.js ASPECTS: line_color, line_opacity, line_width,
        line_dash, line_cap, line_join, fill_color, fill_opacity, outline_color, outline_width,
        outline_sides, arrowheads); absent (every style before 2026-12-07) means all of them
text_styles (on the document) [{id, name, font, size, bold, italic, underline, color, swatch, align,
        line_spacing, space_before, space_after}]: named text formats; a paragraph using one has
        style: id and its runs keep the format themselves (the editor updates them)
text   {paragraphs: [{align: l|ctr|r, line_spacing {pct} | {pts}, space_before,
        space_after, end_size, runs: [{t, font, size, bold, italic, color, baseline,
        underline}]}], insets [l, t, r, b], wrap, anchor: t|ctr|b, autofit: none|shape,
        anchor_by: caps|ink|line, shift [right, down]}
        anchor_by (2026-12-24): what top, middle and bottom go by: the capitals (from the first
        line's capitals' top to the last line's baseline; letters hanging below left out), the ink
        (the letters as drawn), or the line box; absent is "line", as before and as PowerPoint
        places text. Title tabs are "caps" (one from before has it set when its figure opens, its
        room below made the same as above: ui/js/wordplace.js), and say "line" when set so.
        shift: points the words are moved from there, as they read (+ right, + down); absent [0, 0].
        Neither changes insets or the box's size: the engine places the words (textlayout.py), and
        PowerPoint gets insets that put them there. An older mosaic places them by the line box,
        unshifted
meta  {title, created, modified, saved_by, autosave, document_id, ...}: document_id is the
        figure's id in History (app/figurehistory.py), given when it's first saved with History
        on and kept by every save after; a copy saved under another name gets its own. An older
        mosaic keeps it as it keeps any meta it doesn't know, so no new FORMAT_VERSION
"""
from __future__ import annotations

import copy
import time

from .assets import new_id
from .journals import DEFAULT_SIZE, preset_size, standard_size

FORMAT_VERSION = 1
MM = 72.0 / 25.4

# New pages are a normal sheet of paper; journal sizes are chosen per page (see journals.py)
DEFAULT_PAGE = standard_size(DEFAULT_SIZE)

DEFAULT_STROKE = {"color": "#000000", "width": 1.0, "dash": "solid", "cap": "round", "join": "round", "opacity": 1.0}
DEFAULT_TEXT_RUN = {"font": "Helvetica", "size": 6.0, "bold": False, "italic": False, "color": "#000000"}


def new_page(name: str = "Page 1", width: float | None = None, height: float | None = None,
             preset: dict | None = None) -> dict:
    """A blank page: width x height points, else the size a preset names (journals.preset_size),
    else A4."""
    page = {"id": new_id("pg"), "name": name, "background": None, "guides": {"x": [], "y": []}, "items": []}
    size = preset_size(preset) if preset else None
    if width and height:
        page["width"], page["height"] = width, height
    elif size:
        page["width"], page["height"] = size
        page["preset"] = ({"standard": preset["standard"]} if preset.get("standard")
                          else {"journal": preset["journal"], "type": preset["type"]})
    else:
        page["width"], page["height"] = DEFAULT_PAGE
        page["preset"] = {"standard": DEFAULT_SIZE}
    return page


def new_document(title: str = "Untitled figure", page: dict | None = None) -> dict:
    """A blank document of one page, the size the preset `page` names ({"standard": "Slide 16:9"},
    say), else A4."""
    now = time.time()
    return {
        "mosaic": FORMAT_VERSION,
        "meta": {"title": title, "created": now, "modified": now},
        "settings": {"units": "pt", "page_units": "mm"},
        "assets": {},
        "pages": [new_page(preset=page)],
    }


def picture_item(asset_id: str, asset: dict, x: float, y: float, page_index: int = 0) -> dict:
    """A picture at true size (100%) with its top-left corner at (x, y)."""
    sizes = asset.get("page_sizes")
    w, h = sizes[page_index] if sizes else asset["size_pt"]
    return {"id": new_id("it"), "type": "picture", "name": asset.get("name", ""), "asset": asset_id,
            "page_index": page_index, "frame": [x, y, w, h], "crop": [0.0, 0.0, 0.0, 0.0],
            "rot": 0.0, "flip_h": False, "flip_v": False, "opacity": 1.0, "source": "auto"}


def text_item(text: str, x: float, y: float, size: float = 6.0, bold: bool = False, **run) -> dict:
    r = dict(DEFAULT_TEXT_RUN, t=text, size=size, bold=bold, **run)
    return {"id": new_id("it"), "type": "shape", "geom": "rect", "textbox": True, "frame": [x, y, 20.0, 10.0],
            "rot": 0.0, "stroke": None, "fill": None,
            "text": {"paragraphs": [{"align": "l", "runs": [r]}], "insets": [0.0, 0.0, 0.0, 0.0],
                     "wrap": False, "anchor": "t", "autofit": "shape"}}


def iter_items(items):
    """All items depth-first, groups included."""
    for it in items:
        yield it
        if it.get("type") == "group":
            yield from iter_items(it.get("items", []))


def used_assets(doc: dict) -> set[str]:
    return {it["asset"] for page in doc.get("pages", []) for it in iter_items(page.get("items", []))
            if it.get("type") == "picture"}


def validate(doc: dict) -> list[str]:
    """Problems that would stop the document from loading or exporting."""
    problems = []
    if doc.get("mosaic") != FORMAT_VERSION:
        problems.append(f"unsupported document version {doc.get('mosaic')!r}")
    assets = doc.get("assets", {})
    for page in doc.get("pages", []):
        if not page.get("width") or not page.get("height"):
            problems.append(f"page {page.get('name')!r} has no size")
        for it in iter_items(page.get("items", [])):
            if it.get("type") == "picture" and it.get("asset") not in assets:
                problems.append(f"picture {it.get('name') or it.get('id')} refers to a missing asset")
    return problems


def clone(doc: dict) -> dict:
    return copy.deepcopy(doc)
