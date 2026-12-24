"""Text layout: paragraphs of styled runs -> positioned glyph runs.

The model follows PowerPoint text boxes (insets, wrap, anchor, autofit, line spacing) so
imported slides land where PowerPoint put them, and text behaves the way PowerPoint users
expect. The line metrics were calibrated against PowerPoint for Mac's own PDF export of
a manuscript's figures (170 text boxes, Helvetica 5-8 pt):

- one line at 100% spacing is LINE_FACTOR x (ascent + descent + gap) x size;
- an auto-fitted box is insets + lines + AUTOFIT_EXTRA tall;
- the first baseline sits half the extra leading plus the ascent below the top inset,
  and text under 6.5 pt sits SMALL_TEXT_SHIFT lower still (PowerPoint does this);
- PowerPoint snaps baselines to a 1/300 in grid, so it differs from this model by up to
  0.12 pt.

Where the words go in the box (2026-12-24, the author's choices): top, middle or bottom (anchor)
by the line box, as PowerPoint places them (anchor_by absent or "line"); by the capitals
("caps": the band from the first line's capitals' top to the last line's baseline, letters that
hang below it left out, so words of one size share a baseline); or by the ink ("ink": the
letters as drawn). Then shifted by `shift` [right, down] (points, as the words read). Left,
centre and right stay by the letters' advances, as PowerPoint aligns them. `offset` says how far
that is from where PowerPoint would put them, for its export (drawn_insets) and the editor.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field

from .fonts import Face, FontIndex, glyph_fallback, resolve_face

DEFAULT_INSETS = (7.2, 3.6, 7.2, 3.6)   # left, top, right, bottom: PowerPoint's 0.1 in / 0.05 in
LINE_FACTOR = 1.2 * 1.009765625         # 1.21171875
AUTOFIT_EXTRA = 9.0 / 128.0             # points added to every auto-fitted box
SMALL_TEXT_SIZE = 6.5
SMALL_TEXT_SHIFT = 0.75
SCRIPT_SCALE = 2.0 / 3.0                # super/subscript size relative to the run
SYNTHETIC_ITALIC_SKEW = 0.2126          # tan(12 degrees)

# kern: letter pairs set as the font's kerning says. Off unless a run says so, so text from
# before mosaic kerned (2026-11-09) keeps its spacing; text made in mosaic since has it on, and
# text from PowerPoint follows each run's own setting there (PowerPoint kerns from a size up)
DEFAULT_RUN = {"font": "Helvetica", "size": 6.0, "bold": False, "italic": False,
               "color": "#000000", "opacity": 1.0, "baseline": 0.0, "underline": False, "kern": False}
BREAKS = " -–—/"   # a line may break after these, so no kerning reaches across them


@dataclass
class GlyphRun:
    """Glyphs of one face/size/colour on one line, positioned in frame coordinates."""

    face: Face
    size: float
    color: str
    opacity: float
    x: float                  # start of the run's baseline
    y: float                  # baseline
    text: str                 # characters, one per glyph
    gids: list[int]
    advances: list[float]     # in points
    underline: bool = False
    skew: float = 0.0         # synthetic italic shear (x += skew * height above baseline)

    @property
    def width(self) -> float:
        return sum(self.advances)


@dataclass
class TextLayout:
    runs: list[GlyphRun] = field(default_factory=list)
    content_width: float = 0.0     # widest line, points
    content_height: float = 0.0    # lines + paragraph spacing, points
    autofit_height: float = 0.0    # frame height an auto-fitted box would have
    autofit_width: float = 0.0     # frame width when wrapping is off and the box auto-fits
    overflow: bool = False
    offset: tuple = (0.0, 0.0)     # (right, down) from where the line box and no shift would put the words
    line_top: float = 0.0          # where the first line box's top is, below the area's top, with no offset


def run_style(run: dict, defaults: dict | None = None) -> dict:
    style = dict(DEFAULT_RUN)
    if defaults:
        style.update({k: v for k, v in defaults.items() if v is not None})
    style.update({k: v for k, v in run.items() if v is not None and k != "t"})
    return style


def line_height(face: Face, size: float) -> float:
    return LINE_FACTOR * size * (face.ascent + face.descent + face.line_gap)


def first_baseline(face: Face, size: float, height: float) -> float:
    """Baseline below the top of a line box of `height` (PowerPoint placement)."""
    ink = (face.ascent + face.descent) * size
    shift = SMALL_TEXT_SHIFT if size < SMALL_TEXT_SIZE else 0.0
    return (height - ink) / 2.0 + face.ascent * size + shift


@dataclass
class _Piece:
    """Characters sharing one face and style; the unit of line breaking."""

    text: str
    face: Face
    synth_italic: bool
    style: dict
    size: float       # drawn size (super/subscript already applied)
    rise: float       # baseline shift up, points
    advances: list[float]
    gids: list[int]


# A vertical tab (Word's and PowerPoint's line break within a paragraph, in pasted text) breaks the
# line, as the PowerPoint export takes it; other control characters draw nothing (an SVG can't hold
# them: lxml refused the whole text box, 11-27)
_CONTROLS = {c: None for c in range(32) if chr(c) not in "\n\t"} | {0x0B: "\n", 0x0D: "\n", 0x7F: None}


def clean_text(text) -> str:
    """A run's letters as they're drawn: line breaks as \\n (\\r\\n, \\r and \\v too), no other control characters."""
    return str(text or "").replace("\r\n", "\n").translate(_CONTROLS)


def _pieces(runs: list[dict], defaults: dict | None, index: FontIndex | None) -> list[_Piece]:
    out: list[_Piece] = []
    for run in runs:
        text = clean_text(run.get("t", ""))
        if not text:
            continue
        st = run_style(run, defaults)
        face, synth = resolve_face(st["font"], bool(st["bold"]), bool(st["italic"]), index)
        base = float(st.get("baseline") or 0.0)
        size = float(st["size"]) * (SCRIPT_SCALE if base else 1.0)
        rise = base * float(st["size"])
        for ch in text:
            f, s = face, synth
            if not face.has(ch) and ch not in "\n\t":
                fb = glyph_fallback(ch, bool(st["bold"]), bool(st["italic"]), index)
                if fb is not None:
                    f, s = fb
            gid = f.gid(ch)
            adv = f.advance(gid) * size
            last = out[-1] if out else None
            if last is not None and last.face is f and last.style is st and last.synth_italic == s:
                if st.get("kern") and last.text[-1] not in BREAKS + "\n\t":   # (the pair's space goes on the first)
                    last.advances[-1] += f.kern(last.gids[-1], gid) * size
                last.text += ch
                last.gids.append(gid)
                last.advances.append(adv)
            else:
                out.append(_Piece(ch, f, s, st, size, rise, [adv], [gid]))
    return out


def _break_lines(pieces: list[_Piece], max_width: float | None) -> list[list[_Piece]]:
    """Greedy line breaking after spaces and hyphens; overlong words break anywhere."""
    # Flatten to characters so breaks can fall inside a piece
    chars = [(p, i) for p in pieces for i in range(len(p.text))]
    lines: list[list[tuple[_Piece, int]]] = []
    line: list[tuple[_Piece, int]] = []
    width = 0.0
    last_break = -1   # index in `line` after which we may break
    for p, i in chars:
        ch = p.text[i]
        if ch == "\n":
            lines.append(line)
            line, width, last_break = [], 0.0, -1
            continue
        adv = p.advances[i]
        if max_width is not None and line and ch != " " and width + adv > max_width + 1e-6:
            if last_break >= 0:
                lines.append(line[: last_break + 1])
                line = line[last_break + 1:]
            else:
                lines.append(line)
                line = []
            width = sum(q.advances[j] for q, j in line)
            last_break = -1
        line.append((p, i))
        width += adv
        if ch in BREAKS:
            last_break = len(line) - 1
    lines.append(line)
    # Regroup characters into pieces per line
    out: list[list[_Piece]] = []
    for ln in lines:
        grouped: list[_Piece] = []
        for p, i in ln:
            if grouped and grouped[-1].face is p.face and grouped[-1].style is p.style and grouped[-1].rise == p.rise \
                    and grouped[-1].synth_italic == p.synth_italic and getattr(grouped[-1], "_src", None) is p:
                g = grouped[-1]
                g.text += p.text[i]
                g.gids.append(p.gids[i])
                g.advances.append(p.advances[i])
            else:
                g = _Piece(p.text[i], p.face, p.synth_italic, p.style, p.size, p.rise, [p.advances[i]], [p.gids[i]])
                g._src = p  # type: ignore[attr-defined]
                grouped.append(g)
        out.append(grouped)
    return out


def _trimmed_width(line: list[_Piece]) -> float:
    """Line width without trailing spaces (they don't count for alignment)."""
    total = sum(sum(p.advances) for p in line)
    for p in reversed(line):
        for ch, adv in zip(reversed(p.text), reversed(p.advances)):
            if ch == " ":
                total -= adv
            else:
                return total
    return total


def _shift(body: dict) -> tuple[float, float]:
    """A text's shift, (right, down) in points as its words read; (0, 0) without one."""
    s = body.get("shift")
    try:
        dx, dy = (float(v or 0.0) for v in s) if isinstance(s, (list, tuple)) and len(s) == 2 else (0.0, 0.0)
    except (TypeError, ValueError):
        return 0.0, 0.0
    return (dx, dy) if all(abs(v) < 1e5 for v in (dx, dy)) else (0.0, 0.0)


def _band(blocks: list, by) -> tuple[float, float] | None:
    """The band words are placed by, (top, bottom) below the first line's top: from the capitals' top
    on the first line with letters to the baseline of the last ("caps"), or their letters' outlines
    ("ink"; with none to see, the capitals'); None for the line box, or with no letters."""
    if by not in ("caps", "ink"):
        return None
    lines = [(ln, baseline, cap) for para_lines, _ in blocks for ln, baseline, _h, cap in para_lines
             if any(not ch.isspace() for p in ln for ch in p.text)]
    if not lines:
        return None
    caps = (lines[0][1] - lines[0][2], lines[-1][1])
    if by == "caps":
        return caps
    top, bottom = math.inf, -math.inf
    for ln, baseline, _ in lines:
        for p in ln:
            y = baseline - p.rise
            for gid in p.gids:
                ink = p.face.ink(gid)
                if ink is not None:
                    top, bottom = min(top, y - ink[3] * p.size), max(bottom, y - ink[1] * p.size)
    return (top, bottom) if top <= bottom else caps


def drawn_insets(body: dict, w: float, h: float, index: FontIndex | None = None,
                 defaults: dict | None = None) -> tuple[list[float], str]:
    """A text's insets and anchor that put its words where mosaic draws them in a w x h text area, for an
    app that places text by the line box and has no shift (PowerPoint, its copied shapes): the offset
    taken from one inset to the opposite one, so the room they leave between them, and so the box's
    size when it fits its text, stays as it is; where that would leave one below 0, only the one that
    places the words, or else another anchor (the words where they are; the box, on fitting its text
    again there, a little larger); a negative inset only where nothing else puts them there."""
    insets = [float(v) for v in (body.get("insets") or DEFAULT_INSETS)]
    anchor = {"ctr": "ctr", "b": "b"}.get(body.get("anchor"), "t")
    if not (body.get("anchor_by") in ("caps", "ink") or any(_shift(body))):
        return insets, anchor
    lay = layout_text(body, w, h, index, defaults)
    dx, dy = lay.offset
    l, t, r, b = insets
    tall = lay.content_height + AUTOFIT_EXTRA
    top = lay.line_top + dy   # (where the first line box goes: PowerPoint has it there with these)
    ways = [(anchor, t + dy, b - dy)]
    ways.append({"t": ("t", top, b), "b": ("b", t, h - tall - top), "ctr": ("ctr", t + 2 * max(dy, 0.0), b + 2 * max(-dy, 0.0))}[anchor])
    lift = 2 * top - h + tall   # (centred: the top inset less the bottom one)
    ways += [("t", top, b), ("b", t, h - tall - top), ("ctr", max(lift, 0.0), max(-lift, 0.0))]
    anchor, t, b = next((way for way in ways if way[1] >= -1e-9 and way[2] >= -1e-9), ways[0])
    aligns = {p.get("align", "l") for p in body.get("paragraphs") or []}
    across = [(l + dx, r - dx)]
    if aligns == {"l"}:
        across.append((l + dx, r))
    elif aligns == {"r"}:
        across.append((l, r - dx))
    elif aligns == {"ctr"} and not body.get("wrap", True):
        across.append((l + 2 * max(dx, 0.0), r + 2 * max(-dx, 0.0)))
    l, r = next((way for way in across if min(way) >= -1e-9), across[0])
    return [max(v, 0.0) if v > -1e-9 else v for v in (l, t, r, b)], anchor


def layout_text(body: dict, w: float, h: float, index: FontIndex | None = None,
                defaults: dict | None = None) -> TextLayout:
    """Lay out a text body inside a w x h text area (frame coordinates, before insets)."""
    lins, tins, rins, bins = body.get("insets") or DEFAULT_INSETS
    wrap = body.get("wrap", True)
    avail_w = w - lins - rins
    max_width = avail_w if wrap else None
    out = TextLayout()

    blocks = []   # (lines, paragraph) per paragraph
    y = 0.0
    first_line = True
    for para in body.get("paragraphs", []):
        pieces = _pieces(para.get("runs", []), defaults, index)
        if pieces:
            lines = _break_lines(pieces, max_width if max_width is None or max_width > 0 else 0.0)
        else:
            lines = [[]]
        spacing = para.get("line_spacing") or {"pct": 1.0}
        if not first_line:
            y += float(para.get("space_before", 0.0))
        para_lines = []
        for ln in lines:
            if ln:
                heights = [line_height(p.face, p.size / (SCRIPT_SCALE if p.rise else 1.0)) for p in ln]
                big = max(range(len(ln)), key=lambda k: heights[k])
                ref_face, ref_size = ln[big].face, ln[big].size / (SCRIPT_SCALE if ln[big].rise else 1.0)
            else:
                st = run_style({"size": para.get("end_size")} if para.get("end_size") else {}, defaults)
                ref_face, _ = resolve_face(st["font"], bool(st["bold"]), bool(st["italic"]), index)
                ref_size = float(st["size"])
            lh = line_height(ref_face, ref_size)
            if "pts" in spacing:
                box_h = float(spacing["pts"])
            else:
                box_h = lh * float(spacing.get("pct", 1.0))
            baseline = y + first_baseline(ref_face, ref_size, box_h) if "pts" not in spacing else \
                y + box_h - ref_face.descent * ref_size
            para_lines.append((ln, baseline, box_h, ref_face.caps * ref_size))
            y += box_h
            first_line = False
        y += float(para.get("space_after", 0.0))
        blocks.append((para_lines, para))

    content_h = y
    out.content_height = content_h
    out.autofit_height = tins + content_h + bins + AUTOFIT_EXTRA
    avail_h = h - tins - bins
    anchor = body.get("anchor", "t")
    if anchor == "ctr":
        y0 = tins + (avail_h - content_h - AUTOFIT_EXTRA) / 2.0
    elif anchor == "b":
        y0 = h - bins - content_h - AUTOFIT_EXTRA
    else:
        y0 = tins
    out.overflow = content_h > avail_h + 0.01
    out.line_top = y0
    # By the capitals or the ink: that band at the top inset, in the middle between the insets, or at
    # the bottom one (none to go by: the line box)
    band = _band(blocks, body.get("anchor_by"))
    if band is not None:
        top, bottom = band
        y0 = tins - top if anchor == "t" else h - bins - bottom if anchor == "b" else tins + (avail_h - top - bottom) / 2.0
    dx, dy = _shift(body)
    out.offset = (dx, y0 + dy - out.line_top)
    y0 += dy

    widest = 0.0
    for para_lines, para in blocks:
        align = para.get("align", "l")
        for ln, baseline, _box_h, _cap in para_lines:
            lw = _trimmed_width(ln)
            widest = max(widest, lw)
            if align == "ctr":
                x = lins + (avail_w - lw) / 2.0
            elif align == "r":
                x = w - rins - lw
            else:
                x = lins
            x += dx
            for p in ln:
                st = p.style
                out.runs.append(GlyphRun(
                    face=p.face, size=p.size, color=st.get("color", "#000000"),
                    opacity=float(st.get("opacity", 1.0)), x=x, y=y0 + baseline - p.rise,
                    text=p.text, gids=list(p.gids), advances=list(p.advances),
                    underline=bool(st.get("underline")),
                    skew=SYNTHETIC_ITALIC_SKEW if p.synth_italic else 0.0))
                x += sum(p.advances)
    out.content_width = widest
    out.autofit_width = lins + widest + rins
    return out
