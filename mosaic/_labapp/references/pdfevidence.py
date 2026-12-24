"""A PDF's first page as evidence for the citation audit (evidence kind "pdf": the scope of more sources
of evidence, 23 Dec 2026, work package L3).

The details a paper's own first page clearly prints (its title, its authors, the year, volume, issue and
pages of a citation line it prints, its DOI), read from the layout of its first pages. The audit uses this
evidence only to DISAGREE with a record (to hold its mark), never to confirm one, so every detail is given
only when the page clearly prints it, and is left out ("absent", with the reason in "absent") whenever
reading it would be a guess:

  title    the largest type in the top of the page, a block of three words or more (labels such as
           "Research Article", a journal's name, a logo's two words, a block of names left out), with
           its lines in the page's top band that continue it (a title set close to the top: a running
           head page 2 repeats never); absent when another line of its size is near it, when a line
           beside it is in type that may be its own ("unsure-size"), when a line in the top band may be
           its first line or a running head ("running-head"), when a short line above it is set apart
           from it (other letter case, a wider gap, printed in the page's bands too, or a section's
           name such as "Short Reports": "label-above"), when its last line is names, or in capitals
           under a title that isn't, or set further below than its lines are apart ("set-apart"), when
           its lines' sizes read from boxes are more than a little apart ("unsure-size"), when a line
           below it may be a subtitle, when it ends unfinished (":", a dash, "of"), when it isn't in
           the Latin alphabet. A letter
           read twice where two runs overlap gives both spellings
  authors  the lines just below the title, superscripts (affiliations, footnotes) and the marks
           * † ‡ § ¶ # taken off, "on behalf of …" dropped, a consortium's name kept whole and as printed
           ({"literal"}, its "The" too); read row by row, each row left to right ("order": a line set
           between two rows, or two that overlap, leave the list out);
           absent when any one name is unclear (where the family name starts: "Ada Beatrice Okafor";
           "AB" that may be initials or a family name in capitals), when the list is cut ("et al.", "a full
           list …"), when more names follow the affiliations (one name per affiliation: the list can't
           be read whole), when its end is not sure ("unsure-end": it ends on a comma or "and", or stops
           at a line in other type that may hold more names), or a letter in it is read twice where
           runs overlap ("overlap"). A list given is whole ("authors_complete")
  year, volume, issue, page, article_number
           only from a recognised citation line: one the page labels ("Citation:", "Cite this article
           as:") or a header or footer line of a known pattern ("Vol. 12, No. 3, pp. 101–110",
           "12(3):101–110", "(2019) 12:101", "Journal 230 (2018) 101–110", "2019;8:e41234", "Volume 10 |
           Article 101"). A page number alone ("1", "Page 1", "1 of 12") is never a journal page. Lines that
           disagree leave the detail out, and so does a line whose numbers read otherwise when a narrow
           gap is no space ("unsure-gap"); "years" lists every year such lines print
  doi      the page's only DOI, else the only one its header, footer or citation line prints (never a
           reference's or a dataset's); absent ("cut") when a DOI may run on to the next line, or run on
           or end sooner across a narrow gap (a kerning gap and a word space can't be told: "mub.388" "6"),
           unless the pages read (page 2 too) print one of its readings whole; a DOI that is the start
           of another they print is cut. A cut DOI is never given as another

The page read: page 1; a cover page (JSTOR, ResearchGate, Taylor & Francis, BioOne, a repository's, a
short page of "Source:" and "Published by:") sends the reading to page 2, once. The version: "preprint"
(bioRxiv's or medRxiv's stamp, arXiv's side stamp, Research Square, SSRN, "Preprint submitted to", a
preprint server's DOI), "manuscript" ("Author manuscript", "Accepted Article", "Just Accepted", "Journal
Pre-proof", "Article in press", a repository cover's "accepted author manuscript", line numbers down a
margin), "published" only when the page shows it (a recognised citation line, a "Published:" date, a
copyright line with a DOI) and nothing above says otherwise, else "unknown"; a stamp is read within one
line, or lines that go on into each other. Only "published" evidence may hold a mark: any other is shown,
never held. The quality: "scan" (no text, a recognised-text copy, or a scan's own recognised-text layer:
letters joined by underscores, words run together; on a page printed before PDFs, two such slips are
enough), "unreadable" ("(cid:…)", unmapped characters, a page of letters that make no words, a line in a
font whose codes are shifted from its letters), "ok". Sizes: PDFium's, or, when a PDF sets every font at
size 1, read from each piece's box by the share of the size its letters' ink fills (a line with no
descender is no smaller type); sizes so read that are a little apart are "unsure", and a title's or a
list's extent that turns on them is left out. Lines are read by rows (lines whose main type stands at one
height), top down and left to right. A manuscript's line numbers are kept out of the lines. Text is
folded first: PDFium's mark of a word broken at a line's end, soft hyphens, ligatures (NFKC: "ﬁ" is
"fi"), accents set as a separate character ("´e" is "é").

    ev = pdfevidence.read_pages(pages, source=sha)   # pages: the PDF helper's "layout" of pages 1-2
    ev = pdfevidence.with_fit(ev, csl)               # whether it is the record's own paper ("fit")
    pdfevidence.current(ev)                          # read by this parser (PARSER_VERSION)

pages: [{"w", "h", "lines": [[x0, y0, x1, y1, size, text]]}], points from the page's bottom-left, each
line a run of text PDFium sets out on one line (archive's pdfs.layout): one line on the page is often
several pieces (a superscript, an italic word, a small-caps name), and a word broken at a line's end ends
in U+00AD (PDFium puts it on every hyphen at a line's end: "Genome-wide" and "orches-tra" alike).

The evidence (the E2 record of the scope):
  {"kind": "pdf", "source": the PDF's SHA-256 (as given), "how": "helper", "read": ISO time,
   "parser": PARSER_VERSION, "version": VERSIONS, "fit": "" (the record's own paper) | why not ("cover",
   "unread", "unchecked": not checked against a record yet, "generic", "kind", "title", "doi", "detail"),
   "quality": QUALITIES, "page": the page read (1 or 2; 0 none), "page_kind": "" | "correction" |
   "retraction" | "concern" | "comment" | "supplement" | "contents", "signals": [why: "cover:jstor",
   "preprint:biorxiv", "manuscript:accepted", "published:citation", ...], "absent": {detail: why},
   "record": the second index's record shape (secondindex.py) with only what was read: {"title",
   "title_forms" (every spelling a hyphen at a line's end allows, the first as "title"), "authors"
   [{"family", "given", "initials"} | {"literal"}], "authors_complete" (True), "year", "years",
   "volume", "issue", "page", "article_number", "doi"},
   "text": the page's text in reading order (its first TEXT_KEPT characters: fit_problem reads it)}

Pure: no file, no network, no clock but "read"'s default. Nothing here imports a PDF library.
"""
from __future__ import annotations

import datetime as _dt
import itertools
import re
import unicodedata
from collections import Counter

from . import format as fmt
from . import ids as idmod

PARSER_VERSION = 4        # raised whenever what is read changes: evidence of an older parser is read again
                          # (2: a header's range that may be the issue's span is no longer read as the pages;
                          # 3: the faults measured on real PDFs, 23 Dec 2026: sizes from ink boxes, a title in the
                          # top band, DOIs cut at a kerning gap, doubled glyphs, covers, shifted fonts, recognised
                          # text, side columns, News and Views, a DOI that settles the fit;
                          # 4: measured again: a section's name above a title, lines read by their rows (not
                          # a box's top a superscript raises), a group's name as printed, version stamps
                          # within a line, an old page's recognised-text layer)
PAGES = 2                 # the pages read: page 1, and page 2 after a cover page
EDGE = 0.08               # the top and bottom 8% of a page: running heads and feet, never a title or a name
BAND = 0.10               # the top and bottom 10%: header and footer lines read for a citation pattern
TOP = 0.45                # a title starts above this share of the page's height from its bottom
MIN_LETTERS = 40          # fewer letters on a page: no text layer ("scan")
TEXT_KEPT = 4000          # the page's text kept with the evidence
TOP_TEXT = 1200           # the start of that text where a record's title may stand whole (fit_problem)
SPACE = 0.12              # a gap wider than this share of the type size between two pieces is a space
SPACE_SURE = 0.30         # ... and one narrower than this may be a kerning gap inside a word (a DOI across it: unsure)
UNSURE = 0.30             # sizes read from boxes (_use_heights) further apart than "same" but within this share:
                          # one type or two can't be told (a title's or a list's extent then left out)
SAME_INK = 0.06           # ... and the title's lines read from boxes further apart than this share: one type or two
UNSURE_SET = 0.20         # ... and PDFium's own sizes: a line set close to a title in type this near its own
VERSIONS = ("published", "preprint", "manuscript", "unknown")
QUALITIES = ("ok", "scan", "unreadable")


def _now_iso() -> str:
    return _dt.datetime.now(_dt.timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def current(evidence) -> bool:
    """Whether evidence was read by this parser (else it is read again from the PDF)."""
    return isinstance(evidence, dict) and evidence.get("kind") == "pdf" and evidence.get("parser") == PARSER_VERSION


# 1. Text as the page sets it --------------------------------------------------------------------------

# Accents a PDF sets as a character of their own beside the letter (TeX's fonts: "´e", "c¸"), and the
# combining accent each one is. Only beside a small letter: "D´Angelo" is an apostrophe set as an accent
_SPACING_ACCENTS = {"\u00b4": "\u0301", "\u02ca": "\u0301", "\u02cb": "\u0300", "\u00a8": "\u0308", "\u02c6": "\u0302",
                    "\u02dc": "\u0303", "\u00b8": "\u0327", "\u02c7": "\u030c", "\u02d8": "\u0306", "\u02d9": "\u0307",
                    "\u02da": "\u030a", "\u02dd": "\u030b", "\u00af": "\u0304", "\u02db": "\u0328"}
_ACC = "".join(_SPACING_ACCENTS)
_ACC_BEFORE = re.compile(f"([{_ACC}])([a-z\u00df-\u00ff\u0131\u0237])")
_ACC_AFTER = re.compile(f"([a-z\u00df-\u00ff\u0131\u0237])([{_ACC}])(?![^\\W\\d_])")
_DOTLESS = {"\u0131": "i", "\u0237": "j"}
# Superscript characters (a name's affiliation written as "¹", "ᵃ"): separators in a list of names
_SUP_CHARS = re.compile("[\u00b9\u00b2\u00b3\u2070\u2071\u2074-\u207f\u1d43-\u1d5b\u1d9c-\u1dbf\u02b0-\u02b8\u02e1-\u02e4]+")
# Marks after a name or a title: a footnote's, the corresponding author's, an e-mail's
_MARKS = "*\u2217\u204e\u2020\u2021\u00a7\u00b6#\u2016\u2709\u271d\u22a5\u2605\u2606\u266f\u2022"
_MARK_RE = re.compile(f"[{re.escape(_MARKS)}]")
# A superscript at a title's end that is a footnote's mark ("1", "a", "*", "†,‡"), not part of it
_MARKER_TEXT = re.compile(f"[0-9a-z,{re.escape(_MARKS)}]{{1,4}}")
_SOFT = "\u00ad"
_DASH = "-\u2010\u2011\u2012\u2013\u2014\u2015\u2212"


def _compose(s: str) -> str:
    """Accents set as a character of their own joined to their letter ("Mu˜noz" read as "Muñoz")."""
    if not any(c in _SPACING_ACCENTS for c in s):
        return s
    s = _ACC_BEFORE.sub(lambda m: _DOTLESS.get(m.group(2), m.group(2)) + _SPACING_ACCENTS[m.group(1)], s)
    s = _ACC_AFTER.sub(lambda m: _DOTLESS.get(m.group(1), m.group(1)) + _SPACING_ACCENTS[m.group(2)], s)
    return unicodedata.normalize("NFC", s)


def _prep(text: str) -> str:
    """A piece's text: PDFium's mark of a word broken at the line's end (U+0002, U+FFFE) as a soft hyphen
    at its end, elsewhere out; accents joined to their letters. Not yet NFKC (superscripts are still
    told apart: _join)."""
    t = str(text or "").rstrip()
    if t[-1:] in ("\x02", "\ufffe"):
        t = t[:-1] + _SOFT
    t = t.replace("\x02", "").replace("\ufffe", "")
    # (an acute accent left beside no small letter is an apostrophe set as one, "D´Angelo": NFKC would
    # make it a space and a combining accent)
    return _compose(t).replace("\u00b4", "\u2019")


def _nfkc(s: str) -> str:
    return " ".join(unicodedata.normalize("NFKC", s).split())


def _fold(s) -> str:
    """For comparing: accents and case off."""
    s = unicodedata.normalize("NFKD", str(s or "")).translate(_SPECIAL)
    return "".join(c for c in s if not unicodedata.combining(c)).casefold()


_SPECIAL = str.maketrans({"ø": "o", "Ø": "O", "ß": "ss", "æ": "ae", "Æ": "AE", "ł": "l", "Ł": "L", "đ": "d", "Đ": "D",
                          "ı": "i", "œ": "oe", "Œ": "OE", "þ": "th"})


def _words(s) -> list[str]:
    return re.findall(r"[0-9a-z]+", _fold(fmt.plain(s)))


def _squash(s) -> str:
    return "".join(_words(s))


def _letters(s: str) -> int:
    return sum(1 for c in s if c.isalpha())


def _latin(s: str) -> bool:
    """Whether a text's letters are (nearly all) the Latin alphabet's: a title or a name in another
    script is not compared with a record that may hold its English form."""
    letters = [c for c in s if c.isalpha()]
    if not letters:
        return False
    other = sum(1 for c in letters if not unicodedata.name(c, "").startswith("LATIN"))
    return other <= 0.1 * len(letters)


# 2. The page's lines --------------------------------------------------------------------------------

def _num(v) -> float:
    try:
        return float(v)
    except (TypeError, ValueError):
        return 0.0


def _pieces(page: dict) -> tuple[list[dict], list[str]]:
    """The page's pieces of text, and the text set upright along a margin (arXiv's stamp, a "Downloaded
    from" strip): kept apart, read only for what they say about the PDF."""
    pieces, side = [], []
    for ln in page.get("lines") or []:
        if not isinstance(ln, (list, tuple)) or len(ln) < 6:
            continue
        x0, y0, x1, y1, size = (_num(v) for v in ln[:5])
        x0, x1 = min(x0, x1), max(x0, x1)
        y0, y1 = min(y0, y1), max(y0, y1)
        raw = str(ln[5] or "")
        text = _prep(raw)
        if not text.strip():
            continue
        if (y1 - y0) > 3 * max(1.0, x1 - x0) and len(text.strip()) >= 3:
            side.append(_nfkc(text.replace(_SOFT, "")))
            continue
        pieces.append({"x0": x0, "y0": y0, "x1": x1, "y1": y1, "size": size if size > 0 else (y1 - y0), "text": text.strip(),
                       "raw": raw})
    return pieces, side


def _use_heights(pieces: list[dict]) -> bool:
    """Whether the type sizes PDFium gives are of no use (a PDF that sets every font at size 1 and scales
    it: the sizes then don't follow the text's height), so a piece's height stands for its size."""
    ratios = sorted(p["size"] / max(0.1, p["y1"] - p["y0"]) for p in pieces if len(p["text"]) >= 4)
    if not ratios:
        return False
    med = ratios[len(ratios) // 2]
    return not 0.6 <= med <= 3.0


# A letter's ink as PDFium boxes it, in shares of the type size: capitals, digits, ascenders and the dots
# of i and j reach about 0.70 above the baseline, the small letters alone about 0.48; the descenders of
# g, j, p, q, y (and brackets) about 0.21 below it, a comma's tail about 0.12
_INK_TALL = set("bdfhijklt()[]{}/|\\!?'\"%&#@$*^`")
_INK_DESC = set("gjpqy()[]{}|@Q\u00e7\u015f\u0163\u0119\u0105\u00c7\u015e")


def _ink_size(text: str, h: float) -> float:
    """A piece's type size from its box's height, when PDFium's sizes are of no use (_use_heights): the
    box is its letters' ink, so "Root hair counts and the salt" (no descender) is a fifth shorter than a line
    in the same type with a "g" in it. The height is divided by the share of the size its letters fill."""
    t = _nfkc(text.replace(_SOFT, ""))
    chars = [c for c in t if not c.isspace()]
    if not chars:
        return h
    tall = any(c.isupper() or c.isdigit() or c in _INK_TALL or (c.isalpha() and not c.isascii()) for c in chars)
    desc = 0.21 if any(c in _INK_DESC for c in chars) else 0.12 if any(c in ",;" for c in chars) else 0.0
    return h / ((0.70 if tall else 0.48) + desc)


def _rel(a: float, b: float, pg: dict, tol: float | None = None, band: float | None = None) -> str:
    """Two sizes: "same", "different", or (sizes read from boxes) "unsure": a little apart, so one type
    read from boxes of different letters, or two types, can't be told. band: the share within which
    sizes are "unsure" when PDFium gives them (none unless asked)."""
    tol = pg["tol"] if tol is None else tol
    if _same(a, b, tol):
        return "same"
    width = UNSURE if pg.get("heights") else (band or 0.0)
    if abs(a - b) <= width * max(a, b):
        return "unsure"
    return "different"


def _make_line(seg: list[dict], heights: bool) -> dict:
    """One line from its pieces (left to right): its size is its longest piece's; a smaller piece raised
    above that one's middle is a superscript."""
    main = max(seg, key=lambda p: (len(p["text"]), p["size"]))
    mh = max(0.1, main["y1"] - main["y0"])
    mc = (main["y0"] + main["y1"]) / 2
    small = 0.8 if heights else 0.85
    for p in seg:
        pc = (p["y0"] + p["y1"]) / 2
        p["sup"] = (p is not main and p["size"] <= small * main["size"] and pc > mc + 0.2 * mh and p["y1"] >= main["y1"] - 0.15 * mh)
    return {"x0": min(p["x0"] for p in seg), "y0": min(p["y0"] for p in seg), "x1": max(p["x1"] for p in seg),
            "y1": max(p["y1"] for p in seg), "size": main["size"], "pieces": seg, "my0": main["y0"], "my1": main["y1"]}


def _lines(pieces: list[dict], heights: bool) -> list[dict]:
    """Pieces set on one line joined (a superscript, an italic word, a small-caps name), and split where a
    wide gap parts them (two columns' lines at one height)."""
    rows: list[dict] = []
    for p in sorted(pieces, key=lambda p: (-(p["y0"] + p["y1"]) / 2, p["x0"])):
        hp = max(0.1, p["y1"] - p["y0"])
        for row in rows[-6:][::-1]:
            lo, hi = row["core"]
            if min(hi, p["y1"]) - max(lo, p["y0"]) >= 0.4 * min(hp, max(0.1, hi - lo)):
                row["pieces"].append(p)
                if hp > hi - lo:
                    row["core"] = (p["y0"], p["y1"])
                break
        else:
            rows.append({"core": (p["y0"], p["y1"]), "pieces": [p]})
    out = []
    for row in rows:
        ps = sorted(row["pieces"], key=lambda p: p["x0"])
        seg = [ps[0]]
        for p in ps[1:]:
            ref = max(max(q["size"] for q in seg), p["size"])
            if p["x0"] - max(q["x1"] for q in seg) > 1.0 * ref:
                out.append(_make_line(seg, heights))
                seg = [p]
            else:
                seg.append(p)
        out.append(_make_line(seg, heights))
    return out


def _rows(lines: list[dict]) -> tuple[list[dict], bool]:
    """Lines in the page's order: rows (lines whose main type stands at one height: the boxes of their
    longest pieces overlap) top down, each row left to right; never by a line's top, which a superscript
    raises. And whether that order is clear: not when a line reaches into a row not its own (part way
    into the next, or over two), or two lines of a row overlap."""
    core = lambda ln: (ln.get("my0", ln["y0"]), ln.get("my1", ln["y1"]))

    def over(r: dict, lo: float, hi: float) -> float:   # (how far a line reaches into a row: a share of the lower)
        return (min(r["hi"], hi) - max(r["lo"], lo)) / min(max(0.1, hi - lo), max(0.1, r["hi"] - r["lo"]))

    rows: list[dict] = []
    for ln in sorted(lines, key=lambda ln: (-sum(core(ln)) / 2, ln["x0"])):
        hit = next((r for r in rows if over(r, *core(ln)) >= 0.4), None)
        if hit:
            hit["lines"].append(ln)
        else:
            rows.append({"lo": core(ln)[0], "hi": core(ln)[1], "lines": [ln]})
    clear = not any(over(r2, *core(ln)) > 0.15 for r in rows for ln in r["lines"] for r2 in rows if r2 is not r)
    out: list[dict] = []
    for r in rows:
        row = sorted(r["lines"], key=lambda ln: ln["x0"])
        if any(b["x0"] < a["x1"] - 0.3 * min(a["size"], b["size"]) for a, b in zip(row, row[1:])):
            clear = False
        out += row
    return out, clear


def _order(lines: list[dict]) -> list[dict]:
    return _rows(lines)[0]


def _doubled(a: dict, b: dict, size: float) -> bool:
    """Whether a piece's last letter is the next piece's first, taken twice: the next run's glyph
    overhangs this run's box (an italic capital) and the helper read it with both."""
    ta, tb = a["text"].rstrip(_SOFT), b["text"]
    return bool(ta) and bool(tb) and b["x0"] < a["x1"] - 0.05 * size and ta[-1] == tb[0] and ta[-1].isalnum()


def _join(line: dict, mode: str = "all", space: float = SPACE, dedupe: bool = True) -> str:
    """A line's text. mode "all": as set (a superscript joined on); "title": a footnote's mark after the
    last word left off; "names": every superscript a comma (a list's separator), the marks too. A soft
    hyphen stays only at the line's end. A gap wider than space (a share of the size) is a space; a
    letter taken twice where two runs overlap is read once (dedupe; the page shows one)."""
    seg = line["pieces"]
    end = len(seg)
    if mode == "title":
        while end > 1 and seg[end - 1].get("sup") and _MARKER_TEXT.fullmatch(seg[end - 1]["text"].replace(" ", "")):
            end -= 1
    parts: list[str] = []
    last = None
    for i, p in enumerate(seg[:end]):
        t = p["text"]
        if mode == "names":
            t = "," if p.get("sup") else _SUP_CHARS.sub(",", t)
        t = t.replace(_SOFT, "") + (_SOFT if i == end - 1 and t.endswith(_SOFT) else "")
        if last is not None:
            if dedupe and parts and _doubled(last, p, line["size"]):
                parts[-1] = parts[-1][:-1]
            elif p["x0"] - last["x1"] > space * line["size"]:
                parts.append(" ")
        parts.append(t)
        last = p
    s = _nfkc("".join(parts))
    if mode == "names":
        s = _MARK_RE.sub(",", s)
    elif mode == "title":
        s = re.sub(f"[{re.escape(_MARKS)}]+$", "", s).rstrip()
    return s


def _body_size(lines: list[dict]) -> float:
    sizes: Counter = Counter()
    for ln in lines:
        if not ln["edge"]:
            sizes[round(ln["size"] * 2) / 2] += len(ln["text"])
    return sizes.most_common(1)[0][0] if sizes else 10.0


def _beside(a: list[dict], b: list[dict]) -> int:
    """How many lines of a stand beside a line of b (their heights overlap)."""
    return sum(1 for x in a if any(min(x["y1"], y["y1"]) - max(x["y0"], y["y0"]) > 0 for y in b))


def _gutter(body: list[dict], w: float) -> float | None:
    """Where the body's two columns part (a narrow side column beside the text, or two halves of the
    page): an upright line no body line crosses, with four lines or more on each side set beside each
    other; None when there is none."""
    scored = []
    for g in sorted({round(ln["x1"] + 0.5, 1) for ln in body if 0.1 * w <= ln["x1"] <= 0.9 * w}):
        left = [ln for ln in body if ln["x1"] <= g]
        right = [ln for ln in body if ln["x0"] >= g]
        if min(len(left), len(right)) >= 4:
            scored.append((min(len(left), len(right)), -abs(g - w / 2), g, left, right))
    for _, _, g, left, right in sorted(scored, key=lambda t: (t[0], t[1]), reverse=True)[:6]:
        if _beside(left, right) >= 4 and _beside(right, left) >= 4:
            return g
    return None


def _reading(lines: list[dict], w: float) -> list[dict]:
    """The page's lines in reading order: the header, then the body's columns (lines running across the
    gutter split it into bands; in each band the left column before the right), then the footer. Each
    line gets its run (a column's piece) in "run"."""
    body = [ln for ln in lines if not ln["edge"]]
    g = _gutter(body, w)
    left = {id(ln) for ln in body if g is not None and ln["x1"] <= g}
    right = {id(ln) for ln in body if g is not None and ln["x0"] >= g}
    top_down = _order(body)
    runs: list[list[dict]] = []
    if g is not None:
        band_l: list[dict] = []
        band_r: list[dict] = []
        for ln in top_down:
            if id(ln) in left:
                band_l.append(ln)
            elif id(ln) in right:
                band_r.append(ln)
            else:   # (across the page: ends the band above it)
                runs += [r for r in (band_l, band_r) if r]
                band_l, band_r = [], []
                runs.append([ln])
        runs += [r for r in (band_l, band_r) if r]
    else:
        runs = [top_down]
    header = _order([ln for ln in lines if ln["edge"] == "top"])
    footer = _order([ln for ln in lines if ln["edge"] == "bottom"])
    out = []
    for k, run in enumerate([header] + runs + [footer]):
        for ln in run:
            ln["run"] = k
            out.append(ln)
    return out


def _numbers(pieces: list[dict], w: float) -> set:
    """The pieces that are a manuscript's line numbers (numbers down a margin, one a line, rising): kept
    out of the lines, so they neither split a title's words in the page's text nor make a column."""
    nums = [p for p in pieces if re.fullmatch(r"\d{1,4}", p["text"]) and (p["x1"] < w * 0.15 or p["x0"] > w * 0.85)]
    if len(nums) < 10:
        return set()
    vals = [int(p["text"]) for p in sorted(nums, key=lambda p: -p["y1"])]
    if sum(1 for a, b in zip(vals, vals[1:]) if b > a) < 0.8 * (len(vals) - 1):
        return set()
    return {id(p) for p in nums}


def _analyse(page: dict) -> dict:
    """A page read into lines: {"w", "h", "pieces", "side", "lines", "ordered", "body", "heights",
    "numbered", "text"}. Each line: its pieces, box, size, "text", "tight" (its text with a space only at a
    clear gap: _doi), "dup" (a letter taken twice where runs overlap), "edge", "band", "run"."""
    pieces, side = _pieces(page if isinstance(page, dict) else {})
    w = _num((page or {}).get("w")) or max((p["x1"] for p in pieces), default=0.0) or 612.0
    h = _num((page or {}).get("h")) or max((p["y1"] for p in pieces), default=0.0) or 792.0
    heights = _use_heights(pieces)
    if heights:
        for p in pieces:
            p["size"] = max(0.1, _ink_size(p["text"], p["y1"] - p["y0"]))
    numbers = _numbers(pieces, w)
    lines = _lines([p for p in pieces if id(p) not in numbers], heights)
    for ln in lines:
        ln["text"] = _join(ln)
        ln["tight"] = _join(ln, space=SPACE_SURE)
        ln["dup"] = _join(ln, dedupe=False) != ln["text"]
        ln["edge"] = "top" if ln["y0"] > h * (1 - EDGE) else "bottom" if ln["y1"] < h * EDGE else ""
        ln["band"] = "top" if ln["y0"] > h * (1 - BAND) else "bottom" if ln["y1"] < h * BAND else ""
    ordered = _reading(lines, w)
    text = "\n".join(ln["text"][:-1] + "-" if ln["text"].endswith(_SOFT) else ln["text"] for ln in ordered)
    return {"w": w, "h": h, "pieces": pieces, "side": side, "lines": lines, "ordered": ordered, "body": _body_size(lines),
            "heights": heights, "tol": 0.15 if heights else 0.05, "numbered": bool(numbers), "text": text}


def _same(a: float, b: float, tol: float) -> bool:
    return abs(a - b) <= max(0.4, tol * max(a, b))


def _xover(ln: dict, x0: float, x1: float) -> bool:
    """Whether a line stands under (or over) a block from x0 to x1 (not in a column beside it)."""
    ov = min(ln["x1"], x1) - max(ln["x0"], x0)
    return ov >= 0.5 * max(1.0, min(ln["x1"] - ln["x0"], x1 - x0))


# 3. What the page is: its quality, a cover page, its version, its kind ---------------------------------

# Common short words of English, French, German, Spanish, Portuguese, Italian and Dutch: a page whose
# small words are none of them is not text ("unreadable": a font PDFium can't map to letters)
_FUNCTION = set("the of and in to a for with is on by from that are as at we this be or an which were was it its these our "
                "has have not de la le les et des du en un une est que qui dans pour par sur au aux der die das und von zu "
                "mit den im ist ein eine auf dem des sich el los las y del por con para una se al es di il che per della "
                "delle e o os da do em com uma het een van op te".split())


def _quality(pg: dict) -> str:
    text = " ".join(p["raw"] for p in pg["pieces"])
    letters = _letters(text)
    if letters < MIN_LETTERS:
        return "scan"
    if text.count("(cid:") >= 3:
        return "unreadable"
    nonspace = [c for c in text if not c.isspace()]
    bad = sum(1 for c in nonspace if c == "\ufffd" or "\ue000" <= c <= "\uf8ff" or (ord(c) < 32 and c not in "\x02"))
    if bad > 0.03 * len(nonspace):
        return "unreadable"
    if len(nonspace) >= 200 and letters < 0.45 * len(nonspace):
        return "unreadable"
    low = [x for x in re.findall(r"[^\W\d_]+", unicodedata.normalize("NFKC", text)) if x.islower()]
    if len(low) >= 60 and sum(1 for x in low if x in _FUNCTION) < 0.04 * len(low):
        return "unreadable"
    if any(_shifted(ln["text"]) for ln in pg["lines"]):
        return "unreadable"
    if _recognised(text) or (_before_pdfs(pg) and _slips(text) >= 2):
        return "scan"
    return "ok"


def _shifted(text: str) -> bool:
    """Whether a line is set in a font whose codes are shifted from its letters (a title's font read as
    "5RRWPDS" for "Rootmap": each character 29 places down, the body's text readable): no small letter,
    few vowels as read, and as many as a language has once moved back up."""
    t = "".join(str(text or "").split())
    if len(t) < 8 or any(c.islower() for c in t):
        return False
    caps = [c for c in t if c.isalpha()]
    back = [chr(ord(c) + 29) for c in t if 3 <= ord(c) <= 93]
    letters = [c for c in back if c.isascii() and c.isalpha()]
    if len(letters) < 0.7 * len(t) or sum(c.islower() for c in letters) < 0.6 * len(letters):
        return False
    vowels_read = sum(c in "AEIOU" for c in caps) / max(1, len(caps))
    vowels_back = sum(c.lower() in "aeiou" for c in letters) / len(letters)
    return vowels_read <= 0.22 and vowels_back >= 0.28


def _recognised(text: str) -> bool:
    """Whether the page's text is a scan's recognised-text layer, not text a publisher set (an old scan
    with its OCR layer: a masthead's letters joined by underscores, a title's words run together)."""
    toks = text.split()
    if len(toks) < 40:
        return False
    noise = sum(1 for t in toks if re.fullmatch(r"[_|]{2,}", t) or (re.search(r"[^\W\d_]_[^\W\d_]_", t) and not re.search(r"[/@:]", t))
                or re.fullmatch(r"[a-z]{21,}[.,;:?!]?", t))
    return noise >= 4 and noise >= 0.02 * len(toks)


# A line a site stamps on a page it serves (when it was downloaded, its terms): its year is not the paper's
_STAMP = re.compile(r"download|accessed|\bterms\b|https?://|www\.|\bjstor\b|\bon\s+(?:mon|tue|wed|thu|fri|sat|sun)\w*,", re.I)
LAST_PRINT_YEAR = 1996    # a page whose latest year is this or earlier was printed before PDFs: a scan, if it shows it


def _before_pdfs(pg: dict) -> bool:
    """Whether the page was printed before PDFs: the latest year it prints (a site's stamp aside) is
    LAST_PRINT_YEAR or earlier, or it prints no year and no DOI, address or e-mail at all (the site's
    stamp aside too)."""
    own = [ln["text"] for ln in pg["lines"] if not _STAMP.search(ln["text"])]
    years = [int(y) for t in own for y in re.findall(r"(?<!\d)(1[89]\d\d|20\d\d)(?!\d)", t)]
    if years:
        return max(years) <= LAST_PRINT_YEAR
    return not any(re.search(r"\bdoi\b|10\.\d{4,9}/|@", t, re.I) for t in own)


def _slips(text: str) -> int:
    """A recognised-text layer's slips, as a page set before PDFs never prints them: single letters
    joined by underscores ("M_A_D"; never a name such as "read_counts"), a rule read as "___" or "||";
    words run together (seventeen small letters or more); a word's first letter read twice ("rroots")."""
    n = 0
    for t in text.split():
        core = t.strip(".,;:?!()\"'‘’“”")
        if re.fullmatch(r"[_|]{2,}", t) or re.search(r"(?<![^\W\d_])[^\W\d_]_[^\W\d_](?![^\W\d_])", t) \
                or re.fullmatch(r"[a-z]{17,}", core) or re.fullmatch(r"([b-df-hj-km-np-tv-z])\1[a-z]{3,}", core):
            n += 1
    return n


# A page put in front of the paper by where it was downloaded from
_COVERS = (
    ("jstor", re.compile(r"\bjstor\b[\s\S]*\b(?:stable url|your use of the jstor archive|jstor is a not-for-profit)"
                         r"|\b(?:stable url|your use of the jstor archive|jstor is a not-for-profit)[\s\S]*\bjstor\b", re.I)),
    ("researchgate", re.compile(r"see discussions, stats,? and author profiles for this publication|researchgate\.net/publication"
                                r"|all content following this page was uploaded by", re.I)),
    ("tandf", re.compile(r"to cite this article\s*:[\s\S]*to link to this article\s*:|this article was downloaded by\s*:"
                         r"|full terms (?:&|and) conditions of access and use", re.I)),
    ("repository", re.compile(r"citation for published version|take down policy|this is a repository copy of"
                              r"|this version is available (?:at|from)|link to publication record", re.I)),
    ("hal", re.compile(r"\bhal id\s*:|hal is a multi-disciplinary open access archive", re.I)),
    ("escholarship", re.compile(r"escholarship\.org|powered by the california digital library", re.I)),
)
_DOWNLOADED = re.compile(r"^downloaded (?:from|by)\b", re.I)
# The same, read with every space and mark out (a cover's runs letter-spaced: "B i o O n e")
_COVERS_SQUASHED = (
    ("jstor", re.compile(r"collaboratingwithjstortodigitize|jstorisanotforprofitservice|youruseofthejstorarchive")),
    ("bioone", re.compile(r"bioonecomplete(?:completebiooneorg)?isafulltextdatabase|yourusethispdfthebioonecompletewebsite")),
)


def _cover(pg: dict) -> list[str]:
    """Why a page is a cover page in front of the paper ([] when it isn't)."""
    text = "\n".join([pg["text"]] + pg["side"])
    found = [name for name, rx in _COVERS if rx.search(text)]
    squashed = _squash(text)
    found += [name for name, rx in _COVERS_SQUASHED if rx.search(squashed) and name not in found]
    body = [ln for ln in pg["lines"] if not ln["edge"]]
    if not found and len(body) <= 25 and any(_DOWNLOADED.match(ln["text"]) for ln in body):
        found.append("downloaded")   # (a short page saying where it was downloaded from; not the strip along an article's edge)
    starts = {re.sub(r"[^a-z:]", "", ln["text"].casefold())[:13] for ln in body}
    if not found and len(body) <= 30 and any(x.startswith("source:") for x in starts) and any(x.startswith("publishedby:") for x in starts):
        found.append("source")   # (a short page of "Source: …" and "Published by: …": a database's cover)
    return found


_PREPRINT = (
    ("biorxiv", re.compile(r"\b(?:bio|med)rxiv preprint\b|\bcopyright holder for this preprint\b|\bnot certified by peer review\b", re.I)),
    ("arxiv", re.compile(r"\barxiv:\s*\d{4}\.\d{4,5}(?:v\d+)?\s*\[[^\]\n]{2,24}\]|\barxiv:[a-z\-]+(?:\.[a-z]{2})?/\d{7}v\d+", re.I)),
    ("research-square", re.compile(r"\bresearch square\b", re.I)),
    ("preprints-org", re.compile(r"\bpreprints\.org\b", re.I)),
    ("ssrn", re.compile(r"\bssrn\.com\b|\bssrn electronic journal\b", re.I)),
    ("submitted", re.compile(r"\bpreprint submitted to\b|\bthis is a preprint\b|\b(?:manuscript|paper|article) (?:is )?under review\b"
                             r"|\b(?:has not been|not yet been|is not|was not) peer[- ]reviewed\b|\bpreprint\b.{0,12}\bunder review\b", re.I)),
    ("cover", re.compile(r"\bdocument version\s*:?\s*(?:early version|preprint|submitted manuscript|pre-?print)", re.I)),
)
_MANUSCRIPT = (
    ("author", re.compile(r"\bauthor\s+manuscript\b|\bauthor'?s\s+(?:accepted|final)\s+(?:manuscript|version)\b"
                          r"|\b(?:hhs|nih) public access\b|\beurope pmc funders\b", re.I)),
    ("accepted", re.compile(r"\baccepted\s+(?:author\s+)?manuscript\b(?!\s+online)|\baccepted article\b(?!\s+online)|\bjust accepted\b"
                            r"|\baccepted version\b|\bthis article has been accepted for publication and undergone full peer review\b"
                            r"|\bpeer[- ]reviewed version\b|\bmanuscript version\b|\bpost-?print\b", re.I)),
    ("proof", re.compile(r"\b(?:un)?corrected proof\b|\bpre-?proof\b|\barticle in press\b|\bunedited\s+(?:version|manuscript)\b", re.I)),
)
_PREPRINT_DOI = re.compile(r"^10\.(?:1101/(?:\d{4}\.\d{2}\.\d{2}\.)?\d{6,}$|48550/arxiv|21203/rs\.|20944/preprints|31219/osf|31234/osf"
                           r"|2139/ssrn|22541/au\.|26434/chemrxiv|31223/|32942/)")
_MONTH = (r"(?:jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|june?|july?|aug(?:ust)?|sep(?:t(?:ember)?)?|oct(?:ober)?"
          r"|nov(?:ember)?|dec(?:ember)?)")
_PUBLISHED_DATE = re.compile(r"\b(?:published(?:\s+online)?|first\s+published(?:\s+online)?|available\s+online|date\s+of\s+publication"
                             r"|publication\s+date|epub)\b\s*(?:on)?\s*:?\s*(?:\d{1,2}(?:st|nd|rd|th)?\s+" + _MONTH + r"|" + _MONTH
                             + r"\.?\s+\d{1,2}|\d{4}[-/.]\d{1,2}[-/.]\d{1,2}|\d{1,2}[-/.]\d{1,2}[-/.]\d{4}|" + _MONTH + r"\.?\s+\d{4})", re.I)
_COPYRIGHT = re.compile(r"(?:©|\(c\)|\bcopyright\b)\s*(?:(?:19|20)\d\d|the authors?)", re.I)


def _stretches(pg: dict) -> list[str]:
    """The page's text in the stretches a stamp is read within: a line, joined to the lines after it only
    where they go on with it (one starting with a small letter, or after a hyphen), in one run; and each
    strip along a margin. ("* Corresponding author" and "Manuscript received: …" are two.)"""
    out: list[str] = []
    cur, run = "", None
    for ln in pg["ordered"]:
        t = ln["text"]
        if cur and ln.get("run") == run and (re.match(r"^\W*[a-z]", t) or cur.endswith(("-", _SOFT))):
            cur = cur.rstrip(_SOFT) + ("" if cur.endswith(("-", _SOFT)) else " ") + t
        else:
            if cur:
                out.append(cur)
            cur = t
        run = ln.get("run")
    if cur:
        out.append(cur)
    return out + list(pg["side"])


def _version_marks(pg: dict) -> list[str]:
    parts = _stretches(pg)
    out = [f"preprint:{name}" for name, rx in _PREPRINT if any(rx.search(t) for t in parts)]
    if any(ln["band"] and re.match(r"^\W*preprint\b", ln["text"], re.I) for ln in pg["lines"]):
        out.append("preprint:banner")
    if any(ln["band"] and re.search(r"\bin\s+press\b", ln["text"], re.I) for ln in pg["lines"]):
        out.append("manuscript:in-press")
    out += [f"manuscript:{name}" for name, rx in _MANUSCRIPT if any(rx.search(t) for t in parts)]
    if pg["numbered"]:
        out.append("manuscript:line-numbers")
    return out


# A page about another paper (or none): its title's start, or words at the top of the page. Only a
# notice's own form ("Correction to: …", "Reply to: …", "Comment on '…'"): "Response to drought in …" and
# "Contents of starch in …" are papers
_Q = "[\"\u201c\u2018']"
_KINDS = (("correction", r"(?:author\s+|publisher(?:'s)?\s+)?correction\s*(?::|to\b|$)|erratum\b|errata\b|corrigendum\b"),
          ("retraction", r"retraction(?:\s+note)?\s*(?::|to\b|$)|retraction\s+of\s*" + _Q),
          ("concern", r"expression\s+of\s+concern\b"),
          ("supplement", r"supplementa(?:ry|l)\s+(?:information|material|data|methods|figures?|tables?)\b|supporting\s+information\b"),
          ("comment", r"news\s+(?:and|&)\s+views\b|(?:comment|commentary)\s+on\s*(?::|" + _Q + r")|(?:reply|response)\s+to\s*(?::|comment\b|"
                      + _Q + r")"),
          ("contents", r"(?:table\s+of\s+)?contents\s*$|in\s+this\s+issue\b"))
_KIND_TOP = (("correction", r"\bcorrection\s+to\b(?!\s+this\s+article)|\bcorrection\s*:|\berratum\b|\bcorrigendum\b"),
             ("retraction", r"\bretraction\s+note\b|\bretraction\s*:"),
             ("concern", r"\bexpression\s+of\s+concern\b"),
             ("comment", r"\bnews\s+(?:and|&)\s+views\b"),
             ("contents", r"\btable\s+of\s+contents\b|\bin\s+this\s+issue\b"),
             ("supplement", r"\bsupplementa(?:ry|l)\s+(?:information|material|data)\s+(?:for|to)\b|\bsupporting\s+information\s+(?:for|to)\b"))


def _kind_of(title: str) -> str:
    for code, pat in _KINDS:
        if re.match(r"^\W*(?:" + pat + ")", title or "", re.I):
            return code
    return ""


def _page_kind(title: str, top: str) -> str:
    return _kind_of(title) or next((code for code, pat in _KIND_TOP if re.search(pat, top, re.I)), "")


# 4. The title ----------------------------------------------------------------------------------------

_LABEL = re.compile(r"^(?:research\s+(?:article|paper|letter|report|communication)|original\s+(?:article|research|paper|contribution)"
                    r"|(?:regular|full[- ]length|review|research|feature|focus)\s+(?:article|paper)|article|review|mini[- ]?review|letters?"
                    r"|brief\s+(?:communication|report|definitive\s+report)|short\s+(?:communication|report|note)|reports?|open\s+access"
                    r"|editorial|perspectives?|commentary|methods?|technical\s+(?:note|advance|report)|research|rapid\s+communication"
                    r"|correspondence|news|highlights?|abstract|resources?|tools?\s+and\s+resources?|breakthrough\s+technologies|update"
                    r"|insights?|research\s+highlights?|plant\s+cell\s+reports?|article\s+type\s*:.*|special\s+issue.*|invited\s+review"
                    r"|opinion|hypothesis|viewpoint|essay|primer|protocol|data\s+(?:note|descriptor)|genome\s+(?:note|report|announcement))"
                    r"\W*$", re.I)
_NOT_TITLE = re.compile(r"journal\s+homepage|contents\s+lists\s+available|www\.|https?://|available\s+online|©|\bcopyright\b|\bdoi\b"
                        r"|\bvol(?:ume)?\.?\s*\d|@|\bissn\b", re.I)
_MASTHEAD = re.compile(r"^(?:the\s+)?(?:journal|proceedings|annals|transactions|bulletin|archives|acta|international\s+journal"
                       r"|reviews?\s+in|letters\s+in|reports|advances\s+in|frontiers\s+in|trends\s+in|current\s+opinion\s+in"
                       r"|annual\s+review\s+of)\b", re.I)
_UNFINISHED = re.compile(r"(?:[:,;/" + re.escape(_DASH) + r"]|\b(?:of|and|the|in|for|to|with|on|a|an|by|from|at|or|via|versus|vs\.?))$", re.I)
# Below a title: words that may stand right under it (the names stand there too: _names)
_BELOW_OK = re.compile(r"^\W*(?:abstract|summary|keywords?|key\s*words|received|accepted|published|article\s+info|article\s+history"
                       r"|highlights|significance|background|introduction|short\s+title|running\s+(?:title|head)|edited\s+by"
                       r"|reviewed\s+by|citation|correspondence|open\s+access|copyright|©)\b|.*(?:\bdoi\b|https?://|www\.)", re.I)
# Why a block of the largest type is not the title but the next size down may be: a logo's word or two,
# a label, a journal's name
_NOT_A_TITLE = ("short", "label", "masthead")


def _blocks(group: list[dict], size: float) -> list[list[dict]]:
    """Lines of one size grouped into blocks: one under the other (or side by side on one line), close."""
    blocks: list[list[dict]] = []
    for ln in sorted(group, key=lambda ln: (-ln["y1"], ln["x0"])):
        for b in blocks:
            last = b[-1]
            row = min(last["y1"], ln["y1"]) - max(last["y0"], ln["y0"]) > 0.4 * min(last["y1"] - last["y0"], ln["y1"] - ln["y0"])
            gap = min(x["y0"] for x in b) - ln["y1"]
            bx0, bx1 = min(x["x0"] for x in b), max(x["x1"] for x in b)
            if row or (gap <= 0.9 * size and _xover(ln, bx0, bx1)):
                b.append(ln)
                break
        else:
            blocks.append([ln])
    return blocks


def _block_text(block: list[dict], mode: str) -> list[str]:
    return [_join(ln, mode if (mode != "title" or ln is block[-1]) else "all") for ln in block]


def _forms(texts: list[str], names: bool = False) -> list[str]:
    """Every spelling of lines joined: a hyphen at a line's end kept ("Genome-wide": first) or not
    ("orchestra"); a dash or slash joined on; else a space."""
    joins: list[list[str]] = []
    parts: list[str] = []
    for i, t in enumerate(texts):
        if i < len(texts) - 1:
            if t.endswith(_SOFT) or (t.endswith("-") and len(t) > 1 and t[-2].isalnum()):
                parts.append(t[:-1])
                joins.append(["-"] if names else ["-", ""])
                continue
            if t[-1:] in _DASH[1:] or t.endswith("/"):
                parts.append(t)
                joins.append([""])
                continue
            parts.append(t)
            joins.append([" "])
        else:
            parts.append(t.rstrip(_SOFT))
    out = []
    for choice in itertools.product(*joins):
        s = parts[0] + "".join(j + p for j, p in zip(choice, parts[1:]))
        s = " ".join(s.split())
        if s not in out:
            out.append(s)
    return out


def _title_ok(block: list[dict]) -> str:
    text = " ".join(_join(ln) for ln in block)
    words = text.split()
    if len(words) < 3 or _letters(text) < 12:
        return "short"
    if len(words) > 60:
        return "long"
    if _NOT_TITLE.search(text) or any(_LABEL.match(ln["text"]) for ln in block):
        return "label"
    if _MASTHEAD.match(text) and len(words) <= 8:
        return "masthead"
    if _names(" ".join(_join(ln, "names") for ln in block))[0] is not None:
        return "names"
    return ""


def _title(pg: dict, other: dict | None = None) -> tuple[list[dict] | None, list[str], str]:
    """The title's block of lines, its spellings, and why there is none ("" when there is one). other: the
    other page read (page 2), whose running heads tell a running head from the title's first line."""
    h, body, tol = pg["h"], pg["body"], pg["tol"]
    cands = [ln for ln in pg["lines"] if not ln["edge"] and ln["y1"] >= h * TOP and _letters(ln["text"])
             and not _LABEL.match(ln["text"]) and not (_MASTHEAD.match(ln["text"]) and len(ln["text"].split()) <= 8)]
    sizes = sorted({ln["size"] for ln in cands}, reverse=True)
    seen: set = set()
    for s in sizes:
        if s < body * 1.2:
            break
        if any(_same(s, x, tol) for x in seen):
            continue
        seen.add(s)
        group = [ln for ln in cands if _same(ln["size"], s, tol)]
        blocks = _blocks(group, s)
        whys = [_title_ok(b) for b in blocks]
        valid = [b for b, why in zip(blocks, whys) if not why]
        if len(valid) > 1:
            return None, [], "two-blocks"
        if not valid:
            stop = next((why for why in whys if why not in _NOT_A_TITLE), "")
            if stop:
                return None, [], stop
            continue   # (a logo, a label, a journal's name in larger type: the next size down)
        block = _order(valid[0])
        block, why = _title_top(pg, block, s, other)
        if why:
            return block, [], why
        why = _set_apart(pg, block, s, other)
        if why:
            return block, [], why
        if pg["heights"] and len(block) > 1:
            mid = sorted(ln["size"] for ln in block)[len(block) // 2]
            if any(abs(ln["size"] - mid) > SAME_INK * mid for ln in block):
                return block, [], "unsure-size"   # (sizes read from boxes a little apart: one type, or two)
        why = _title_around(pg, block, s)
        if why:
            return block, [], why
        texts = _block_text(block, "title")
        breaks = sum(1 for t in texts[:-1] if t.endswith(_SOFT) or t.endswith("-"))
        if breaks > 3:
            return block, [], "breaks"
        forms = _forms(texts)
        # (a superscript left off the end may be part of the title, "per m²": that spelling too)
        kept = _forms(_block_text(block, "all"))
        forms += [f for f in kept if f not in forms]
        if any(ln["dup"] for ln in block):
            # (a letter taken twice where two runs overlap: read once first, as the page shows it, and as
            # read too: the title differs only when no spelling agrees)
            for mode in ("title", "all"):
                raw = [_join(ln, mode if (mode != "title" or ln is block[-1]) else "all", dedupe=False) for ln in block]
                forms += [f for f in _forms(raw) if f not in forms]
        if _UNFINISHED.search(forms[0]):
            return block, [], "unfinished"
        if not _latin(forms[0]):
            return block, [], "script"
        return block, forms, ""
    return None, [], "none"


def _repeats(ln: dict, other: dict | None) -> bool:
    """Whether a line in the page's top or bottom band is printed in the other page's bands too (a
    running head; its numbers aside)."""
    key = re.sub(r"\d+", "", _squash(ln["text"]))
    if not other or len(key) < 6:
        return False
    for x in other["lines"]:
        if x["edge"]:
            k2 = re.sub(r"\d+", "", _squash(x["text"]))
            if k2 == key or (min(len(key), len(k2)) >= 12 and (key in k2 or k2 in key)):
                return True
    return False


def _title_top(pg: dict, block: list[dict], s: float, other: dict | None) -> tuple[list[dict], str]:
    """The title's block with its lines in the page's top band (a title set close to the page's top: its
    first line there is no running head): a line of its type, close above, set in line with it, and not
    a head page 2 repeats. A line there that may or may not be the title's: "running-head" (left out)."""
    out = list(block)
    bx0, bx1 = min(ln["x0"] for ln in block), max(ln["x1"] for ln in block)
    above = sorted([ln for ln in pg["lines"] if ln["edge"] == "top" and ln["y0"] >= max(x["y1"] for x in block) - 0.2 * s
                    and _xover(ln, bx0, bx1)], key=lambda ln: ln["y0"])
    for ln in above:
        gap = ln["y0"] - max(x["y1"] for x in out)
        rel = _rel(ln["size"], s, pg)
        if gap > 2 * s or rel == "different":
            break   # (a head in its own type, or far above: the title's block ends below it)
        first = out[0]
        lined = abs(ln["x0"] - first["x0"]) <= 0.6 * s or abs((ln["x0"] + ln["x1"]) - (first["x0"] + first["x1"])) <= 2 * s
        if rel == "unsure" or gap > 0.9 * s or not lined or _repeats(ln, other):
            return block, "running-head"
        out.insert(0, ln)
    if len(out) > len(block) and _title_ok(out):
        return block, "running-head"
    return out, ""


# A journal's section name, as set above a title: its last word a section's ("Short Reports")
_SECTION_WORD = re.compile(r"(?:resources?|reports?|notes?|letters?|articles?|papers?|communications?|highlights?|methods?"
                           r"|reviews?|perspectives?|advances?|research|insights?|protocols?|announcements?|briefs?|commentar(?:y|ies)"
                           r"|news|views|opinions?|essays?|features?|focus|spotlight|editorials?|correspondence|analys[ie]s|studies)$", re.I)
_WORD = re.compile(r"[^\W\d_][\w'’-]*")


def _title_case(text: str) -> bool:
    """Every word of four letters or more capitalised (a line in capitals too)."""
    words = [w for w in _WORD.findall(text) if _letters(w) >= 4]
    return bool(words) and all(w[0].isupper() for w in words)


def _sentence_case(texts: list[str]) -> bool:
    """Most words of four letters or more after the first in small letters."""
    words = [w for t in texts for w in _WORD.findall(t)][1:]
    long = [w for w in words if _letters(w) >= 4]
    return len(long) >= 2 and sum(1 for w in long if w[0].islower()) >= 0.5 * len(long)


def _main_top(ln: dict) -> float | None:
    """The top of a line's main type (its longest piece), when that piece has a capital, a digit or a
    tall letter (so its top is where its type's tall letters reach); else None."""
    main = max(ln["pieces"], key=lambda p: (len(p["text"]), p["size"]))
    if not any(c.isupper() or c.isdigit() or c in _INK_TALL for c in main["text"]):
        return None
    return main["y1"]


def _set_apart(pg: dict, block: list[dict], s: float, other: dict | None) -> str:
    """Why the title's block may hold a line that is no part of the title, its type read as the title's:
    "label-above" when its first line is a short line set apart from the rest (a section's name above the
    title: in other letter case, further from the next line than the title's lines are from each other,
    printed in the page's bands too, or shaped as a section's name; a line that goes on into the next,
    "Made-up roots:", is the title's), "set-apart" when its last line is names (people with their
    initials, two or more people, or a line in capitals under a title that isn't) or set further below
    than the title's lines are from each other; "" when neither."""
    if len(block) < 2:
        return ""
    tops = [_main_top(ln) for ln in block]
    pitches = [a - b for a, b in zip(tops, tops[1:])] if None not in tops else []

    def wide(k: int) -> bool:   # (the gap between line k and k+1 wider than the title's lines keep)
        others = pitches[:k] + pitches[k + 1:]
        return bool(pitches) and (pitches[k] > max(others) + 0.35 * s if others else pitches[k] > 1.6 * s)

    first, rest = block[0], block[1:]
    text = first["text"]
    words = text.split()
    texts = [ln["text"] for ln in rest]
    if not (first["x1"] - first["x0"] > 0.7 * max(ln["x1"] - ln["x0"] for ln in rest) or _UNFINISHED.search(text)
            or text.endswith(_SOFT)):   # (long, or going on into the next line: a word broken at its end, a colon, "of")
        if (text.isupper() and not all(t.isupper() for t in texts)) or (_title_case(text) and _sentence_case(texts)):
            return "label-above"   # (in other letter case)
        if wide(0):
            return "label-above"
        key = _squash(text)
        bands = [x for x in pg["lines"] + (other["lines"] if other else []) if x["edge"] and x is not first]
        if len(key) >= 6 and any(key in _squash(x["text"]) for x in bands):
            return "label-above"   # (printed in a band of the pages too)
        shaped = len(words) <= 4 and all(w[0].isupper() or w.casefold() in ("and", "&") for w in words)
        if _LABEL.match(text) or (shaped and _SECTION_WORD.search(words[-1].strip(".:"))):
            return "label-above"
    last, before = block[-1], [ln["text"] for ln in block[:-1]]
    people, _ = _names(_join(last, "names"))
    if people and (len(people) >= 2 or any("." in p.get("given", "") for p in people)):
        return "set-apart"   # (names)
    if len(last["text"].split()) >= 2 and last["text"].isupper() and not any(t.isupper() for t in before):
        return "set-apart"   # (in capitals under a title that isn't)
    return "set-apart" if wide(len(pitches) - 1) else ""


def _title_around(pg: dict, block: list[dict], s: float) -> str:
    """Why the title's block may not be the whole title: a line of its size near it, a line beside it
    whose size may or may not be the title's (sizes read from boxes), or a line right under it that may
    be its subtitle."""
    tol = pg["tol"]
    bx0, bx1 = min(ln["x0"] for ln in block), max(ln["x1"] for ln in block)
    top, bottom = max(ln["y1"] for ln in block), min(ln["y0"] for ln in block)
    ids = {id(ln) for ln in block}
    for ln in pg["lines"]:
        if id(ln) in ids or not _xover(ln, bx0, bx1):
            continue
        if _same(ln["size"], s, tol) and (bottom - 2 * s <= ln["y1"] <= bottom or top <= ln["y0"] <= top + 2 * s):
            return "near"
        # (a line beside the title whose type may be the title's: sizes from boxes, or a line set as close
        # as the title's own lines in type a little smaller)
        reach = 1.2 * s if pg["heights"] else 0.6 * s
        if _rel(ln["size"], s, pg, band=UNSURE_SET) == "unsure" and (bottom - reach <= ln["y1"] <= bottom + 0.2 * s
                                                                     or top - 0.2 * s <= ln["y0"] <= top + reach) \
                and not (_LABEL.match(ln["text"]) or _NOT_TITLE.search(ln["text"]) or _MASTHEAD.match(ln["text"])):
            return "unsure-size"   # (a label or a journal's name is never the title's: no question)
    below = sorted([ln for ln in pg["lines"] if id(ln) not in ids and not ln["edge"] and ln["y1"] <= bottom + 0.2 * s
                    and _xover(ln, bx0, bx1)], key=lambda ln: -ln["y1"])
    if below and bottom - below[0]["y1"] <= 1.2 * s:
        nxt = below[0]
        if not (_BELOW_OK.match(nxt["text"]) or _LABEL.match(nxt["text"]) or _AFFIL.search(nxt["text"])
                or _names_like(_join(nxt, "names"))):
            return "subtitle"
    return ""


# 5. The authors --------------------------------------------------------------------------------------

_PARTICLES = {"van", "von", "der", "den", "de", "del", "della", "dei", "degli", "di", "da", "das", "dos", "do", "du", "la", "le",
              "les", "ten", "ter", "te", "zu", "zur", "af", "av", "op", "bin", "binti", "el"}
_SUFFIXES = {"jr", "sr", "ii", "iii", "iv", "phd", "md", "msc", "bsc", "dphil", "dvm", "mph", "mbbs", "frs", "rn", "ms", "ma", "ba",
             "bs", "mba", "dsc", "facs", "frcp"}
_GROUP = re.compile(r"\b(?:consortium|collaboration|collaborative|group|network|initiative|project|team|committee|investigators"
                    r"|alliance|society|task\s+force|programme|program|study)\b", re.I)
_GROUP_JOINS = {"of", "for", "the", "and", "&", "on", "in", "de", "du", "des", "la", "le", "et", "y", "e"}
_CUT = re.compile(r"\bet\s+al\b|\bfull\s+list\b|\blisted\s+(?:at|in)\b|\bsee\s+(?:the\s+)?(?:appendix|supplement|end)\b"
                  r"|\bmembers\s+of\s+the\b|\band\s+others\b", re.I)
_BEHALF = re.compile(r"\bon\s+behalf\s+of\b|\bfor\s+the\b(?=.*\b(?:consortium|collaboration|group|network|initiative|investigators"
                     r"|team|committee|alliance|society|study)\b)", re.I)
_AFFIL = re.compile(r"\b(?:universit\w*|universidad\w*|universidade|universit[àäé]\w*|department|dept|institut\w*|laborator\w*|lab"
                    r"|college|school|faculty|centre|center|hospital|clinic|academy|ministry|inc|ltd|llc|gmbh|corporation|company"
                    r"|station|division|unit|program(?:me)?|graduate|foundation|council|service|agency|museum|herbarium|garden"
                    r"|street|road|avenue|campus|box|usa|u\.s\.a|uk|china|india|japan|germany|france|brazil|australia|canada"
                    r"|spain|italy|correspond\w*|e-?mail|orcid|present\s+address|equal(?:ly)?\s+contribut\w*|abstract|summary"
                    r"|received|accepted|keywords?)\b|@|\d{4,}|https?://", re.I)


# (an apostrophe in a name, in any of the forms PDFs set it: "O'Neil", "D´Angelo")
_APOSTROPHES = "'\u2019\u00b4\u02bc`"


def _bare(t: str) -> str:
    return re.sub(r"[.\s]", "", t).casefold()


def _kind(t: str) -> str:
    """A name's word: "i" an initial ("A.", "A.B.", "J.-P.", "A"), "W" a word ("Okafor", "O'Neil",
    "d'Aubigné"), "C" a word in capitals ("OKAFOR"), "p" a particle ("van", "de", "De"), "?" two or three
    capitals that may be initials or a family name in capitals ("AB", "LI"), "x" anything else."""
    s = re.sub(r"[.\-" + _APOSTROPHES + "]", "", t)
    if not s or not s.isalpha():
        return "x"
    if t.casefold() in _PARTICLES and (t.islower() or t.istitle() or t.isupper()) and len(s) <= 5:
        return "p"
    if s.isupper():
        if "." in t or len(s) == 1:
            return "i" if len(s) <= 3 else "x"
        return "?" if len(s) <= 3 else "C"
    if t[0].isupper() or (len(t) > 2 and t[1] in _APOSTROPHES and t[2].isupper()):
        return "W"
    return "x"


def _initials(given: str) -> str:
    return "".join(x[0] for x in re.split(r"[\s.\-]+", _fold(given)) if x and x[0].isalpha())


def _person(seg: str) -> dict | None:
    """One person from "Ada B. Okafor" (given names first), "Ada B. OKAFOR" or "OKAFOR Ada" (the family
    name in capitals), or None when where the family name starts is unclear."""
    toks = [t.strip(",;:") for t in seg.split()]
    toks = [t for t in toks if t]
    while toks and _bare(toks[-1]) in _SUFFIXES:
        toks.pop()
    if len(toks) < 2 or len(toks) > 6:
        return None
    if toks[-1].endswith(".") and _kind(toks[-1]) == "W":
        toks[-1] = toks[-1][:-1]
    kinds = [_kind(t) for t in toks]
    if "W" not in kinds and kinds[0] == "?" and len(toks) > 2:
        kinds[0] = "C"   # (a name all in capitals: "ADA B. OKAFOR"; "WEI LI" stays unclear)
    if "x" in kinds or "?" in kinds:
        return None
    n = len(toks)
    caps = [i for i, k in enumerate(kinds) if k == "C"]
    if caps and "W" in kinds:
        a, b = caps[0], caps[-1]
        if any(kinds[i] not in ("C", "p") for i in range(a, b + 1)):
            return None
        while a > 0 and kinds[a - 1] == "p" and toks[a - 1].isupper():
            a -= 1
        if a == 0 and b < n - 1:
            fam, giv = toks[:b + 1], toks[b + 1:]
        elif b == n - 1 and a > 0:
            fam, giv = toks[a:], toks[:a]
        else:
            return None
    else:
        if kinds[-1] not in ("W", "C") and not (kinds[-1] == "p" and toks[-1][:1].isupper()):
            return None
        f = n - 1
        while f - 1 >= 1 and kinds[f - 1] == "p":
            f -= 1
        fam, giv = toks[f:], toks[:f]
        gk = kinds[:f]
        if not (f < n - 1 or len(giv) == 1 or gk[-1] == "i"):
            return None   # ("Ada Beatrice Okafor": a middle name or a family name of two words)
    gk = [k if k != "?" else "C" for k in (_kind(t) for t in giv)] if "W" not in kinds else [_kind(t) for t in giv]
    if not giv or any(k not in ("W", "i", "C") for k in gk) or len(giv) > 4:
        return None
    if any(gk[i] == "W" and "i" in gk[:i] and "i" in gk[i + 1:] for i in range(len(gk))):
        return None   # ("A. Okafor B." : two people's names run together)
    family = " ".join(fam).strip(" .,")
    if _letters(family) < 2 or not _latin(family + " ".join(giv)):
        return None
    given = " ".join(giv)
    return {"family": family, "given": given, "initials": _initials(given)}


def _pair(fam: str, giv: str) -> dict | None:
    """A person written family name first: "Okafor" and "A. B." (or "Ada B."), or None."""
    ft, gt = fam.split(), [t for t in giv.split() if _bare(t) not in _SUFFIXES]
    if not ft or not gt or len(ft) > 4 or len(gt) > 4:
        return None
    if any(_kind(x) not in ("W", "C", "p") for x in ft) or _kind(ft[-1]) == "p" or any(_kind(x) not in ("W", "i", "C") for x in gt):
        return None
    family, given = " ".join(ft), " ".join(gt)
    if _letters(family) < 2 or not _latin(family + given):
        return None
    return {"family": family, "given": given, "initials": _initials(given)}


def _group(seg: str) -> dict | None:
    """A group's name kept whole and as printed ({"literal"}, "The" too): its words capitalised but for
    small joining words, its group word too ("the Made-up Root Consortium"; never "a study of drought")."""
    name = re.sub(r"^and\s+", "", seg.strip(" ,;."), flags=re.I).strip()
    m = _GROUP.search(name)
    if not m or not m.group(0)[0].isupper() or not _latin(name) or len(name.split()) > 12 or re.search(r"\d", name):
        return None
    if any(not (w[0].isupper() or w.casefold() in _GROUP_JOINS) for w in name.split()):
        return None
    return {"literal": name}


def _names(text: str) -> tuple[list[dict] | None, str]:
    """The people (and groups) a run of author text names, in order, or None and why when any one of
    them is unclear (nothing is guessed)."""
    t = " ".join(str(text or "").split())
    if not t:
        return None, "none"
    if _CUT.search(t):
        return None, "cut"
    # (an initial set on its family name with no space: "Ben C.Ivers")
    t = re.sub(r"(?<=\b[A-Z]\.)(?=[A-Z][a-z])", " ", t)
    # (an affiliation's number written on: "Okafor1,2", "Okafor 1,2")
    t = re.sub(r"(?<=[^\W\d_])\d+(?:\s*,\s*\d+)*(?![\w.])", ",", t)
    t = re.sub(r"(?<![\w.])\d+(?:\s*,\s*\d+)*(?![\w.])", ",", t)
    # ("Okafor, Ada B.; Ivers, Ben": each name the family name, a comma, the given names)
    if ";" in t and all(seg.count(",") == 1 for seg in t.split(";") if seg.strip(" ,.")):
        people = []
        for seg in [seg.strip(" ,.") for seg in t.split(";") if seg.strip(" ,.")]:
            p = _pair(*(x.strip() for x in seg.split(",")))
            if p is None:
                return None, "unclear-name"
            people.append(p)
        return people, ""
    segs = [s.strip(" .") for s in re.split(r"\s*(?:,|;|\band\b|&)\s*", t, flags=re.I)]
    segs = [s for s in segs if s and _bare(s) not in _SUFFIXES]
    # ("…, on behalf of the Root Network": that group is no author; only at the list's end)
    for i, s in enumerate(segs):
        m = _BEHALF.search(s)
        if m:
            if any(not _GROUP.search(x) for x in segs[i + 1:]):
                return None, "behalf"
            head = s[:m.start()].strip()
            segs = segs[:i] + ([head] if head else [])
            break
    if not segs:
        return None, "none"
    # ("Okafor, A. B., Ivers, B. C.": the family name first, the initials after)
    if any(all(_kind(x) == "i" for x in s.split()) for s in segs):
        if len(segs) % 2:
            return None, "unclear-name"
        people = []
        for fam, giv in zip(segs[0::2], segs[1::2]):
            p = _pair(fam, giv) if all(_kind(x) == "i" for x in giv.split()) else None
            if p is None:
                return None, "unclear-name"
            people.append(p)
        return people, ""
    people = []
    for s in segs:
        p = _group(s) or _person(s)
        if p is None:
            return None, "unclear-name"
        people.append(p)
    return people, ""


def _names_like(text: str) -> bool:
    """Whether a line reads as names (a list of capitalised words, initials and particles), clear or not:
    "Ada Beatrice Okafor et al." is names under a title, "a study of drought" is not."""
    t = _CUT.sub(" ", str(text or ""))
    t = re.sub(r"\d+|\bon\s+behalf\s+of\b", ",", t, flags=re.I)
    words = [w for w in re.split(r"[\s,;&]+", t) if w.strip(".") and w.casefold() not in _GROUP_JOINS | {"with"}]
    if not words or len(words) > 400:
        return False
    return all(_kind(w.strip(".")) in ("W", "i", "C", "p", "?") or _kind(w) == "i" for w in words) and any(_kind(w) in ("W", "C", "?") for w in words)


def _list_ends(last: dict, stop: tuple | None) -> bool:
    """Whether a list of names surely ends where it was read to (so it may be called whole): not when its
    last line ends on a comma or an "and" (its superscripts and marks aside), nor when the line that
    stopped it (by its type, or type that may or may not be the list's) goes on with "and", "&" or a
    comma, or reads as names."""
    end = _join({**last, "pieces": [p for p in last["pieces"] if not p.get("sup")] or last["pieces"]})
    end = _SUP_CHARS.sub("", _MARK_RE.sub("", end)).rstrip()
    end = re.sub(r"(?<=[^\W\d_])\d[\d,]*$", "", end)   # (an affiliation's number written on: "Lund1,")
    if re.search(r"(?:[,;&]|\band|\bet)\s*$", end, re.I):
        return False
    if not stop or stop[1] in ("gap", "end"):
        return True
    ln, why = stop
    if why == "unsure":
        return False
    nxt = _join(ln, "names")
    return not (re.match(r"^\W*(?:and\b|&|,)", nxt, re.I) or _names_like(nxt))


def _authors(pg: dict, block: list[dict] | None) -> tuple[list[dict] | None, str]:
    """The names under the title, or None and why."""
    if not block:
        return None, "no-title"
    s = max(ln["size"] for ln in block)
    bx0, bx1 = min(ln["x0"] for ln in block), max(ln["x1"] for ln in block)
    bottom = min(ln["y0"] for ln in block)
    ids = {id(ln) for ln in block}
    below = sorted([ln for ln in pg["lines"] if id(ln) not in ids and not ln["edge"] and ln["y1"] <= bottom + 0.2 * s
                    and _xover(ln, bx0, bx1)], key=lambda ln: (-ln["y1"], ln["x0"]))
    # (a label or the DOI may stand between the title and the names: two lines at most)
    skip = 0
    while skip < min(2, len(below) - 1) and (_LABEL.match(below[skip]["text"]) or re.search(r"\bdoi\b|https?://|www\.", below[skip]["text"], re.I)):
        skip += 1
    below = below[skip:]
    if not below or bottom - below[0]["y1"] > 4 * s:
        return None, "none"
    first = below[0]
    to_title = _rel(first["size"], s, pg)
    if to_title == "same" or _AFFIL.search(first["text"]) or _BELOW_OK.match(first["text"]):
        return None, "none"
    if to_title == "unsure":
        return None, "unsure-size"   # (the title's type or the names': sizes read from boxes)
    rows = [first]
    stop = None   # (the line the list stopped at, and why: "gap", "end", "type", "unsure")
    for ln in below[1:]:
        prev = rows[-1]
        same_row = min(prev["y1"], ln["y1"]) - max(prev["y0"], ln["y0"]) > 0.4 * min(prev["y1"] - prev["y0"], ln["y1"] - ln["y0"])
        gap = min(x["y0"] for x in rows) - ln["y1"]
        if not same_row and gap > 1.0 * max(prev["y1"] - prev["y0"], ln["y1"] - ln["y0"]):
            stop = (ln, "gap")
            break
        if _AFFIL.search(ln["text"]) or _BELOW_OK.match(ln["text"]):
            stop = (ln, "end")
            break
        rel = _rel(ln["size"], first["size"], pg, 0.15)
        if rel != "same" or ln["pieces"][0].get("sup"):
            stop = (ln, "unsure" if rel == "unsure" else "type")
            break
        rows.append(ln)
    rows, clear = _rows(rows)
    if not clear:
        return None, "order"   # (a line set part way into another's row, or over it: which comes first is unclear)
    if any(ln["dup"] for ln in rows):
        return None, "overlap"   # (a letter taken twice where two runs overlap: a name not read surely)
    texts = _block_text(rows, "names")
    joined = _forms(texts, names=True)[0]
    if not _list_ends(rows[-1], stop):
        return None, "unsure-end"
    people, why = _names(joined)
    if people is None:
        return None, why
    # (more names further down, between affiliations: a name and its affiliation, one after the other)
    ids |= {id(ln) for ln in rows}
    for ln in [x for x in below if id(x) not in ids][:30]:
        if re.match(r"^\W*(?:abstract|summary|introduction|background|keywords?|key\s*words|main)\b", ln["text"], re.I):
            break
        if _AFFIL.search(ln["text"]) or not _same(ln["size"], first["size"], 0.15):
            continue
        more, _ = _names(_join(ln, "names"))
        if more and any("family" in p for p in more):
            return None, "interleaved"
    return people, ""


# 6. A citation line: year, volume, issue, pages ------------------------------------------------------

_YEAR = r"(?:1[89]\d\d|20\d\d)"
_D = "[" + re.escape(_DASH) + "]"
_PG = r"e?\d{1,7}(?:\s*" + _D + r"\s*e?\d{1,7})?"
_ISS = r"\d{1,4}(?:\s*[/" + re.escape(_DASH) + r"]\s*\d{1,4})?"
_VOL = r"\d{1,4}"
_LINKS = re.compile(r"https?://\S+|\bwww\.\S+|\bdoi\s*:?\s*10\.\d{4,9}/\S+|\b10\.\d{4,9}/\S+|\S+@\S+", re.I)
_CITE_LABEL = re.compile(r"^\W*(?:citation|cite\s+this\s+article(?:\s+as)?|cite\s+as|how\s+to\s+cite(?:\s+this\s+article)?"
                         r"|to\s+cite\s+this\s+article|please\s+cite\s+this\s+article(?:\s+in\s+press)?\s+as|recommended\s+citation)"
                         r"\s*:?\s*", re.I)
_CITE_STOP = re.compile(r"^\W*(?:editor|edited\s+by|academic\s+editor|reviewed\s+by|received|accepted|published|copyright|©"
                        r"|data\s+availability|funding|competing\s+interests|conflicts?\s+of\s+interest|correspondence|specialty\s+section"
                        r"|open\s+access|keywords?|abstract|this\s+(?:article|is\s+an\s+open)|licen[cs]e)\b", re.I)
_LIST_START = re.compile(r"^\s*(?:\[\d{1,3}\]|\d{1,3}[.)]\s|[*\u2020\u2021])")
_TAILS = (   # (a citation line's end, after its title: as journals print it)
    ("vol(iss):pages", re.compile(r"(?<![\d.])(?P<vol>" + _VOL + r")\s*\(\s*(?P<iss>" + _ISS + r")\s*\)\s*:\s*(?P<pg>" + _PG + r")$")),
    ("year;vol:pages", re.compile(r"(?<![\d.])(?P<year>" + _YEAR + r")\s*;\s*(?P<vol>" + _VOL + r")\s*(?:\(\s*(?P<iss>" + _ISS + r")\s*\))?\s*:\s*(?P<pg>" + _PG + r")$")),
    ("year,vol,pages", re.compile(r"(?<![\d.])(?P<year>" + _YEAR + r")\s*,\s*(?P<vol>" + _VOL + r")\s*(?:\(\s*(?P<iss>" + _ISS + r")\s*\))?\s*,\s*(?P<pg>" + _PG + r")$")),
    ("vol:pages", re.compile(r"(?<![\d.(;,])(?P<vol>" + _VOL + r")\s*:\s*(?P<pg>" + _PG + r")$")),
    ("vol,pages(year)", re.compile(r"(?<![\d.])(?P<vol>" + _VOL + r")\s*,\s*(?P<pg>\d+\s*" + _D + r"\s*\d+)\s*\(\s*(?P<year>" + _YEAR + r")\s*\)$")),
    ("vol(year)pages", re.compile(r"(?<![\d.])(?P<vol>" + _VOL + r")\s*\(\s*(?P<year>" + _YEAR + r")\s*\)\s*(?P<pg>" + _PG + r")$")),
    ("(year)vol:pages", re.compile(r"\(\s*(?P<year>" + _YEAR + r")\s*\)\s*(?P<vol>" + _VOL + r")\s*[:,]\s*(?P<pg>" + _PG + r")$")),
)
_BANDS = (   # (a header's or footer's citation: anywhere in the line)
    ("vol(year)pages", re.compile(r"(?<![\d.])(?P<vol>" + _VOL + r")\s*\(\s*(?P<year>" + _YEAR + r")\s*\)\s*(?P<pg>" + _PG + r")(?![\d.])")),
    ("(year)vol:pages", re.compile(r"\(\s*(?P<year>" + _YEAR + r")\s*\)\s*(?P<vol>" + _VOL + r")\s*:\s*(?P<pg>" + _PG + r")(?![\d.])")),
    ("(year)vol,pages", re.compile(r"\(\s*(?P<year>" + _YEAR + r")\s*\)\s*(?P<vol>" + _VOL + r")\s*,\s*(?P<pg>" + _PG + r")(?![\d.])")),
    ("year,vol,pages", re.compile(r"(?<![\d.])(?P<year>" + _YEAR + r")\s*,\s*(?P<vol>" + _VOL + r")\s*(?:\(\s*(?P<iss>" + _ISS + r")\s*\))?\s*,\s*(?P<pg>" + _PG + r")(?![\d.])")),
    ("year;vol:pages", re.compile(r"(?<![\d.])(?P<year>" + _YEAR + r")\s*;\s*(?P<vol>" + _VOL + r")\s*(?:\(\s*(?P<iss>" + _ISS + r")\s*\))?\s*:\s*(?P<pg>" + _PG + r")(?![\d.])")),
    ("vol(iss):pages", re.compile(r"(?<![\d.])(?P<vol>" + _VOL + r")\s*\(\s*(?P<iss>" + _ISS + r")\s*\)\s*:\s*(?P<pg>" + _PG + r")(?![\d.])")),
    ("vol:pages(year)", re.compile(r"(?<![\d.(])(?P<vol>" + _VOL + r")\s*:\s*(?P<pg>" + _PG + r")\s*\(\s*(?P<year>" + _YEAR + r")\s*\)")),
    ("vol,pages(year)", re.compile(r"(?<![\d.])(?P<vol>" + _VOL + r")\s*,\s*(?P<pg>\d+\s*" + _D + r"\s*\d+)\s*\(\s*(?P<year>" + _YEAR + r")\s*\)")),
    ("vol,pages,date", re.compile(r"(?<![\d.])(?P<vol>" + _VOL + r")\s*,\s*(?P<pg>\d+\s*" + _D + r"\s*\d+)\s*,\s*(?:" + _MONTH
                                  + r"\.?\s+\d{1,2}\s*,\s*)?(?P<year>" + _YEAR + r")(?!\d)", re.I)),
)
_VOL_L = re.compile(r"\bvol(?:ume)?\.?\s*:?\s*(\d{1,4})(?![\d.])", re.I)
_ISS_L = re.compile(r"(?:\bissue|\biss\.|\bnumber|\bno\.|\bnr\.|\bn°)\s*:?\s*(" + _ISS + r")(?![\d.])", re.I)
_PP_L = re.compile(r"(?:\bpp?\.|\bpages?)\s*:?\s*(" + _PG + r")(?![\d.])", re.I)
_ART_L = re.compile(r"\b(?:article|art\.)\s*(?:no\.?|number|nr\.?|id|#)?\s*:?\s*(e?\d{1,9})(?![\d.])", re.I)
_RANGE = re.compile(r"(?<![\d.\-])(\d{1,6})\s*" + _D + r"\s*(\d{1,6})(?![\d.])")


def _flow(texts: list[str]) -> str:
    """Running lines as one text: a word broken at a line's end joined again."""
    out = ""
    for t in texts:
        if out.endswith(_SOFT):
            out = out[:-1] + t
        elif _LINK_END.search(out):
            out += t   # (an address broken at the line's end runs on with no space)
        else:
            out = f"{out} {t}" if out else t
    return out.rstrip(_SOFT)


_LINK_END = re.compile(r"(?:https?://|doi\.org/|\b10\.\d{4,9}/)\S*[/._\-]$", re.I)


def _no_links(text: str) -> str:
    return " ".join(_LINKS.sub(" ", text).split())


def _range_ok(a: str, b: str) -> bool:
    if len(b) < len(a):
        b = a[:len(a) - len(b)] + b
    return int(b) > int(a)


def _cand(src: str, year=None, vol=None, iss=None, pg=None, art=None, labelled: bool = False) -> dict:
    c: dict = {"src": src}
    if year:
        c["year"] = int(year)
    if vol:
        c["volume"] = str(int(vol))
    if iss:
        c["issue"] = re.sub(_D, "-", re.sub(r"\s+", "", iss))
    if pg:
        pg = re.sub(r"\s*" + _D + r"\s*", "-", pg.strip())
        m = re.fullmatch(r"(e?)(\d+)-(e?)(\d+)", pg)
        if m and not _range_ok(m.group(2), m.group(4)):
            return {"src": src, "bad": True}
        c["page" if ("-" in pg or labelled) else "article_number"] = pg
    if art:
        c["article_number"] = art
    return c


def _labelled(text: str, src: str) -> list[dict]:
    """"Vol. 12, No. 3, pp. 101–110, 2019", "Volume 10 | Article 101": numbers by their labels (a volume
    labelled once, or nothing)."""
    vols = set(_VOL_L.findall(text))
    if len(vols) != 1:
        return []
    arts = set(_ART_L.findall(text))
    rest = _ART_L.sub(" ", text)
    iss = set(_ISS_L.findall(rest))
    pps = set(_PP_L.findall(rest))
    years = set(re.findall(r"(?<![\d.])" + _YEAR + r"(?![\d.])", rest))
    c = _cand(src, year=next(iter(years)) if len(years) == 1 else None, vol=next(iter(vols)),
              iss=next(iter(iss)) if len(iss) == 1 else None)
    if len(arts) == 1:
        c["article_number"] = next(iter(arts))
    page = None
    if len(pps) == 1:
        page = _cand(src, pg=next(iter(pps)), labelled=True)
    elif not pps and not arts:
        # (a range in a line with a labelled volume: "vol. 116 | no. 10 | 4101–4110"; never a date's "12–14 March")
        bare = _PP_L.sub(" ", _ISS_L.sub(" ", _VOL_L.sub(" ", rest)))
        rs = [m for m in _RANGE.finditer(bare) if not re.match(r"\s*" + _MONTH + r"\b", bare[m.end():], re.I)
              and not re.search(_MONTH + r"\.?\s*$", bare[:m.start()], re.I)]
        if len(rs) == 1:
            page = _cand(src, pg=rs[0].group(0))
    if page is not None:
        if page.get("bad"):
            return []
        for key in ("page", "article_number"):
            if page.get(key):
                c[key] = page[key]
    return [c]


def _statement(text: str) -> list[dict]:
    """A labelled citation ("Citation: Okafor AB, Ivers BC (2019) Title. Journal 14(3): e0212345. https://…"):
    its year after the names, and the numbers at its end."""
    t = _no_links(text)
    t = re.sub(r"\b(?:doi|url|available\s+(?:at|from))\s*:?\s*$", "", t.strip(), flags=re.I).rstrip(" .;,")
    out = []
    head = re.search(r"\(\s*(" + _YEAR + r")[a-z]?\s*\)", t)
    for name, rx in _TAILS:
        m = rx.search(t)
        if m:
            g = m.groupdict()
            out.append(_cand(f"citation:{name}", year=g.get("year"), vol=g.get("vol"), iss=g.get("iss"), pg=g.get("pg")))
    out += [c for c in _labelled(t, "citation:labelled")]
    if head and (out or len(t) < 400):
        out.append({"src": "citation:year", "year": int(head.group(1))})
    return out


def _band(text: str) -> list[dict]:
    """A header's or footer's citation, by its pattern ([] when none). Every pattern needs a volume and
    pages, or a labelled volume: a page's own number ("1", "Page 1", "1 of 12", "| 101") is never read as a
    journal's page."""
    t = _no_links(text)
    if not t or _LIST_START.match(t) or len(t.split()) > 20:
        return []
    out = []
    for name, rx in _BANDS:
        for m in rx.finditer(t):
            g = m.groupdict()
            year = g.get("year")
            if not year and name == "vol(iss):pages":
                ys = set(re.findall(r"(?<![\d.])" + _YEAR + r"(?![\d.])", t))
                year = ys.pop() if len(ys) == 1 else None
            out.append(_cand(f"band:{name}", year=year, vol=g.get("vol"), iss=g.get("iss"), pg=g.get("pg")))
    out += _labelled(t, "band:labelled")
    return out


SPAN_FROM_1 = 30     # pages: a header's range from page 1 longer than this may be the issue's
SPAN_ANY = 100       # pages: a header's range longer than this may be the volume's


def _span(c: dict) -> bool:
    """A candidate's page range that may be an issue's or a volume's span (_citation)."""
    m = re.fullmatch(r"(\d+)-(\d+)", _page_key(c)) if c.get("page") else None
    if not m:
        return False
    a, b = int(m.group(1)), int(m.group(2))
    return (a == 1 and b - a + 1 > SPAN_FROM_1) or b - a + 1 > SPAN_ANY


def _page_key(c: dict) -> str:
    v = c.get("page") or c.get("article_number") or ""
    m = re.fullmatch(r"(e?\d+)-(e?\d+)", v)
    if m and m.group(1).isdigit() and m.group(2).isdigit() and len(m.group(2)) < len(m.group(1)):
        v = f"{m.group(1)}-{m.group(1)[:len(m.group(1)) - len(m.group(2))]}{m.group(2)}"
    return v.casefold()


def _readings(lines: list[dict]) -> list[list[str]]:
    """The ways to read some lines' text: as read; with a space only at a clear gap ("tight": a narrow gap
    may be kerning inside a number); with a letter taken twice kept (where two runs overlap)."""
    out = [[ln["text"] for ln in lines]]
    tight = [ln["tight"] for ln in lines]
    if tight != out[0]:
        out.append(tight)
    if any(ln["dup"] for ln in lines):
        out.append([_join(ln, dedupe=False) for ln in lines])
    return out


def _values(cands: list[dict]) -> list:
    return sorted(tuple(sorted((k, str(v)) for k, v in c.items() if k != "src")) for c in cands)


def _citation(pg: dict) -> tuple[dict, list[str], dict, list[str]]:
    """The year, volume, issue and pages the page's citation lines print: (fields, years, absent {field:
    why}, sources). Lines that disagree on a detail leave it out; so does a line whose numbers read
    otherwise when a narrow gap is no space ("unsure-gap")."""
    cands: list[dict] = []
    unsure = False
    ordered = pg["ordered"]
    for i, ln in enumerate(ordered):
        m = _CITE_LABEL.match(ln["text"])
        if not m:
            continue
        used = [ln]
        prev = ln
        for nxt in ordered[i + 1:i + 9]:
            if nxt["run"] != prev["run"] or prev["y0"] - nxt["y1"] > 1.2 * max(1.0, prev["y1"] - prev["y0"]) \
                    or not _same(nxt["size"], ln["size"], 0.15) or _CITE_STOP.match(nxt["text"]) or _CITE_LABEL.match(nxt["text"]):
                break
            used.append(nxt)
            prev = nxt
        # (each reading of its lines: as read, with a space only at a clear gap, with a doubled letter kept)
        readings = []
        for form in _readings(used):
            first = _CITE_LABEL.match(form[0])
            readings.append([t for t in [form[0][first.end():] if first else form[0]] + form[1:] if t])
        texts = readings[0]
        # (the citation ends at the first line its numbers end: the text set on after it is the page's own)
        for k in range(1, len(texts) + 1):
            got = _statement(_flow(texts[:k]))
            if any(c["src"].startswith(("citation:vol", "citation:year;", "citation:year,", "citation:(")) for c in got) or k == len(texts):
                if all(_values(_statement(_flow(r[:k]))) == _values(got) for r in readings[1:]):
                    cands += got
                else:
                    unsure = True   # (a digit across a narrow gap: one number or two can't be told)
                break
    for ln in pg["lines"]:
        if ln["band"] and not _CITE_LABEL.match(ln["text"]):
            got = _band(ln["text"])
            if all(_values(_band(r[0])) == _values(got) for r in _readings([ln])[1:]):
                cands += got
            else:
                unsure = True
    cands = [c for c in cands if not c.get("bad")]
    fields: dict = {}
    absent: dict = {}
    # (a header's or footer's range that may be the issue's or the volume's span, "12 (2019) 1–240": from
    # page 1 over more than SPAN_FROM_1 pages, or over more than SPAN_ANY: never read as the article's pages,
    # its volume and year read as before (review S4 of 23 Dec 2026; absent is the safe side))
    spans = 0
    for k, c in enumerate(cands):
        if c["src"].startswith("band:") and _span(c):
            cands[k] = dict(c)
            del cands[k]["page"]
            spans += 1
    if spans and not any(c.get("page") or c.get("article_number") for c in cands):
        absent["page"] = "issue-span"
    for key in ("volume", "issue"):
        vals = {c[key] for c in cands if key in c}
        if len(vals) == 1:
            fields[key] = vals.pop()
        elif len(vals) > 1:
            absent[key] = "lines-disagree"
    pages = [c for c in cands if c.get("page") or c.get("article_number")]
    keys = {_page_key(c) for c in pages}
    firsts = {k.split("-")[0] for k in keys}
    if len(keys) == 1 or (len(firsts) == 1 and sum(1 for k in keys if "-" in k) == 1):
        best = max(pages, key=lambda c: ("-" in _page_key(c), "page" in c))
        fields.update({k: best[k] for k in ("page", "article_number") if best.get(k)})
    elif keys:
        absent["page"] = "lines-disagree"
    years = sorted({c["year"] for c in cands if "year" in c})
    if len(years) == 1:
        fields["year"] = years[0]
    elif len(years) > 1:
        absent["year"] = "lines-disagree"
    if unsure:
        for key in ("year", "volume", "issue", "page"):
            if key not in fields and key not in absent and not (key == "page" and "article_number" in fields):
                absent[key] = "unsure-gap"
    return fields, years, absent, sorted({c["src"] for c in cands})


# 7. The DOI ------------------------------------------------------------------------------------------

def _clean_doi(d: str) -> str:
    d = idmod.norm_doi(d)
    while d.endswith(")") and d.count("(") < d.count(")"):
        d = d[:-1]
    return d.rstrip(idmod.TRAIL)


# A line whose DOI is never the page's own: a reference's (a list's number, "et al."), a dataset's or code's
_NOT_OWN_DOI = re.compile(r"\bet\s+al\b|\b(?:data|code|software|scripts?|sequences?|reads|files?)\b[^.]{0,40}\b(?:availab\w*|deposited"
                          r"|archived|accessible)\b|\bdeposited\b|\bdryad\b|\bzenodo\b|\bfigshare\b|\bdataverse\b|\bgithub\b", re.I)
# A word set on a DOI with no space between ("10.5555/abc.12Received"): no part of it, perhaps
_GLUED_WORD = re.compile(r"(?<=[0-9a-z.)\]])[A-Z][a-z]{2,}$")


def _runs_on(doi: str, rest: str) -> bool:
    """Whether what follows a DOI across a narrow gap may be its end (a digit, or after a DOI ending in a
    dot, a dash, a slash or an underscore), not a word of its own."""
    return bool(rest) and (rest[0].isdigit() or doi[-1:] in "./_-" or any(c.isdigit() for c in rest))


def _dois_of(pg: dict) -> list[tuple[str, str, bool, set]]:
    """Each DOI the page prints: (DOI, state, labelled, readings). state "whole"; "cut" (it may run on to
    the next line); "maybe" (it may run on, or end sooner, across a narrow gap a kerning gap and a word
    space can't be told by, a word set on with no space, or a letter taken twice: readings are the other
    ways to read it). labelled: in a header, footer, side strip or citation line."""
    ordered = pg["ordered"]
    out: list[tuple[str, str, bool, set]] = []
    cite_run = None
    for i, ln in enumerate(ordered):
        text = ln["text"].rstrip(_SOFT)
        if _CITE_LABEL.match(text):
            cite_run = (ln["run"], i)
        labelled = bool(ln["band"]) or (cite_run is not None and cite_run[0] == ln["run"] and 0 <= i - cite_run[1] <= 8)
        if _LIST_START.match(text) or _NOT_OWN_DOI.search(text):
            continue   # (a reference's DOI, a dataset's: never the page's own)
        tight = [_clean_doi(m.group(0)) for m in idmod.DOI_RE.finditer(ln["tight"].rstrip(_SOFT))]
        mine = [_clean_doi(m.group(0)) for m in idmod.DOI_RE.finditer(text)]
        raw = [_clean_doi(m.group(0)) for m in idmod.DOI_RE.finditer(_join(ln, dedupe=False).rstrip(_SOFT))] if ln["dup"] else []
        for m in idmod.DOI_RE.finditer(text):
            doi = _clean_doi(m.group(0))
            lead = text[:m.start()].split()[-1:] or [""]
            if len(doi) < 9 or (re.search(r"://|www\.", lead[0], re.I) and not re.search(r"doi\.org/$", lead[0], re.I)):
                continue   # (a DOI inside another site's address: ".../doi/10.5555/abc/123/456" runs on)
            readings = {t for t in tight if t != doi and t.startswith(doi) and _runs_on(doi, t[len(doi):])}
            glued = _GLUED_WORD.search(m.group(0).rstrip(idmod.TRAIL))
            if glued:
                readings.add(_clean_doi(m.group(0)[:glued.start()]))
            readings |= {r for r in raw if r not in mine and r.split("/")[0] == doi.split("/")[0]}
            at_end = m.end() >= len(text) - 1
            cut = False
            if at_end:
                nxt = ordered[i + 1] if i + 1 < len(ordered) else None
                first = nxt["text"].split()[0] if nxt and nxt["text"].split() else ""
                below = nxt is not None and nxt["run"] == ln["run"] and ln["y0"] - nxt["y1"] <= 1.2 * max(1.0, ln["y1"] - ln["y0"])
                cut = ln["text"].endswith(_SOFT) or m.group(0)[-1:] in "-/._" or \
                    (below and bool(re.fullmatch(r"[\w./\-();:]*[\d./_\-][\w./\-();:]*[.,;]?", first)))
            out.append((doi, "cut" if cut else "maybe" if readings else "whole", labelled, readings))
    for side in pg["side"]:
        for m in idmod.DOI_RE.finditer(side):
            out.append((_clean_doi(m.group(0)), "whole", True, set()))
    return out


def _doi(pg: dict, other: dict | None = None) -> tuple[str, str]:
    """The page's own DOI and why there is none ("" when there is one): the only DOI it prints, else the
    only one its header, footer or citation line prints; none when a DOI may run on to the next line.
    A DOI that may run on across a narrow gap (or end sooner) is read only as the pages read print it
    whole elsewhere (the other page too); a DOI that is the start of another they print is cut. A cut
    DOI is never given as another DOI."""
    found = _dois_of(pg)
    printed = [d for d, st, _, _ in found if st == "whole"]
    if other is not None:
        printed += [d for d, st, _, _ in _dois_of(other) if st == "whole"]
    resolved: list[tuple[str, str, bool]] = []
    for doi, st, lab, readings in found:
        if st == "maybe":
            hits = [d for d in sorted(readings | {doi}) if d in printed]
            resolved.append((hits[0], "whole", lab) if len(hits) == 1 else (doi, "cut", lab))
        else:
            resolved.append((doi, st, lab))
    # (a DOI that is the start of another the pages print whole: cut short, "mub.388" beside "mub.3886")
    resolved = [(d, "cut" if st == "whole" and any(x != d and x.startswith(d) and x[len(d)].isalnum() for x in printed) else st, lab)
                for d, st, lab in resolved]
    whole = {d for d, st, _ in resolved if st == "whole"}
    cut = {d for d, st, _ in resolved if st == "cut"}
    own = ""
    if len(whole) == 1:
        own = next(iter(whole))
    else:
        marked = {d for d, st, lab in resolved if lab and st == "whole"}
        if len(marked) == 1:
            own = next(iter(marked))
    if not own:
        return "", ("none" if not resolved else "cut" if cut and not whole else "several")
    if any(not own.startswith(d) for d in cut):
        return "", "cut"
    return own, ""


# 8. The evidence -------------------------------------------------------------------------------------

def _empty(source: str, how: str, read: str | None) -> dict:
    return {"kind": "pdf", "source": str(source or ""), "how": str(how or "helper"), "read": read or _now_iso(),
            "parser": PARSER_VERSION, "version": "unknown", "fit": "", "quality": "ok", "page": 0, "page_kind": "",
            "signals": [], "absent": {}, "record": {}, "text": ""}


def read_pages(pages, *, source: str = "", how: str = "helper", read: str | None = None, ocr: bool = False,
               csl: dict | None = None) -> dict:
    """The evidence a PDF's first pages give (the module's notes). pages: the helper's layout of the PDF's
    pages (only the first PAGES are read); ocr: the text is a recognised-text copy's (no evidence); csl:
    the record, when known, to set "fit" (else "unchecked": with_fit sets it later)."""
    ev = _empty(source, how, read)
    got = [p for p in list(pages or [])[:PAGES] if isinstance(p, dict)]
    if ocr or not got:
        ev.update(quality="scan" if ocr else "unreadable", fit="unread")
        return ev
    analysed = [_analyse(p) for p in got]
    first = analysed[0]
    ev["quality"] = _quality(first)
    if ev["quality"] != "ok":
        ev["fit"] = "unread"
        return ev
    used = 0
    signals: list[str] = [f"cover:{c}" for c in _cover(first)]
    if signals:
        # (a cover page: the paper's own first page is read instead, page 2, once)
        second = analysed[1] if len(analysed) > 1 else None
        q2 = _quality(second) if second is not None else "ok"
        if second is None or q2 != "ok" or _cover(second):
            signals = list(dict.fromkeys(signals + [m for p in analysed for m in _version_marks(p)]))
            ev.update(fit="cover", signals=signals, version=_version(signals), quality=q2)
            return ev
        used = 1
    pg = analysed[used]
    other = analysed[1 - used] if len(analysed) > 1 else None
    ev["page"] = used + 1
    record: dict = {}
    absent: dict = {}
    block, forms, why = _title(pg, other)
    if forms:
        record["title"], record["title_forms"] = forms[0], forms
    else:
        absent["title"] = why
    people, why = _authors(pg, block if forms else None)
    if people:
        record["authors"], record["authors_complete"] = people, True
    else:
        absent["authors"] = why if forms else "no-title"
    fields, years, cabsent, sources = _citation(pg)
    record.update(fields)
    if years:
        record["years"] = years
    for key in ("year", "volume", "issue", "page"):
        if key not in record and not (key == "page" and "article_number" in record):
            absent[key] = cabsent.get(key, "no-citation-line")
    doi, why = _doi(pg, other)
    if doi:
        record["doi"] = doi
    else:
        absent["doi"] = why
    for p in analysed:
        signals += _version_marks(p)
    if doi and _PREPRINT_DOI.match(doi):
        signals.append("preprint:doi")
    if "volume" in record and ("page" in record or "article_number" in record):
        signals.append("published:citation")
    if _PUBLISHED_DATE.search(pg["text"]):
        signals.append("published:date")
    if _COPYRIGHT.search(pg["text"]) and doi:
        signals.append("published:copyright")
    signals = list(dict.fromkeys(signals))
    top = pg["text"][:400]
    ev.update(version=_version(signals), signals=signals, absent=absent, record=record,
              page_kind=_page_kind(record.get("title", ""), top), text=pg["text"][:TEXT_KEPT])
    if csl is not None:
        ev["fit"] = fit_problem(ev, csl)
    else:
        ev["fit"] = "unchecked"
    return ev


def _version(signals: list[str]) -> str:
    """The PDF's version from its signals: a preprint's or a manuscript's mark wins; "published" only
    when the page shows it; else "unknown" (an author's own copy with no mark looks like this)."""
    if any(s.startswith("preprint:") for s in signals):
        return "preprint"
    if any(s.startswith("manuscript:") for s in signals):
        return "manuscript"
    if any(s.startswith("published:") for s in signals):
        return "published"
    return "unknown"


# 9. Is it the record's own paper? -------------------------------------------------------------------

_GENERIC = re.compile(r"^\W*(?:introduction|editorial|correction|erratum|corrigendum|retraction|contents|table of contents|"
                      r"preface|foreword|index|abstracts?|summary|discussion|conclusions?|methods|results|references|"
                      r"acknowledge?ments|reply|response|comments?|commentary|news and views|book reviews?|obituary|"
                      r"letters?(?: to the editor)?|in this issue|front matter|back matter|cover|errata)\W*$", re.I)


def _title_fits(a: str, b: str) -> bool:
    """Two titles of one paper: the same letters and digits, or four in five words shared each way (a
    record's title with a word wrong is still its paper's: the comparison then holds on it)."""
    wa, wb = _words(a), _words(b)
    if not wa or not wb:
        return False
    if "".join(wa) == "".join(wb):
        return True
    common = sum((Counter(wa) & Counter(wb)).values())
    return common >= 0.8 * len(wa) and common >= 0.8 * len(wb)


def fit_problem(evidence, csl) -> str:
    """Why the evidence is not known to be the record's own paper, or "" when it is (as archive's
    pdfdetails.fit_problem for a dropped PDF): "unread" (nothing read; or no title read, the record's
    title not at the top of the page, and no DOI of the record's), "cover", "generic" (the record's title
    names no one paper), "kind" (the page is a correction, comment, contents or supplement and the record
    isn't; a News and Views page whose own title is the record's is the record), "title" (the page's title
    read is not the record's, and the record's title doesn't stand whole at the top of the page), "doi"
    (the page's own DOI is another, and its first author and year don't both agree), "detail" (no second
    detail agrees: the first author's family name on the page, the record's year on the page, or the
    DOI). The page's own DOI equal to the record's settles it first."""
    ev = evidence if isinstance(evidence, dict) else {}
    if ev.get("fit") in ("cover", "unread"):
        return ev["fit"]
    if ev.get("quality") != "ok" or not ev.get("page"):
        return "unread"
    csl = csl if isinstance(csl, dict) else {}
    title = fmt.plain(csl.get("title") or "").strip()
    if len(title.split()) < 3 or len(_squash(title)) < 12 or _GENERIC.match(title):
        return "generic"
    rec = ev.get("record") if isinstance(ev.get("record"), dict) else {}
    kind = ev.get("page_kind") or ""
    doi = idmod.norm_doi(csl.get("DOI") or "")
    own = str(rec.get("doi") or "")
    if own and doi and own == doi and (not kind or _kind_of(title) == kind):
        return ""   # (the page prints the record's own DOI as its own: that settles it, title read or not)
    text = str(ev.get("text") or "")
    forms = [f for f in rec.get("title_forms") or ([rec["title"]] if rec.get("title") else []) if f]
    fits = any(_title_fits(title, f) for f in forms) or (len(title.split()) >= 4 and _squash(title) in _squash(text[:TOP_TEXT]))
    if kind and _kind_of(title) != kind:
        # (a notice's page: never the paper it is about. A piece whose kind only a label at the top says,
        # "News and Views", may be the record itself: its own title then fits)
        if kind != "comment" or _kind_of(rec.get("title") or "") == kind:
            return "kind"
    if not fits:
        # (another title read: another paper. No title read: nothing says it is another paper)
        return "title" if forms else "unread"
    first = next((a for a in csl.get("author") or [] if isinstance(a, dict)), {})
    family = _squash(" ".join(str(x) for x in (first.get("non-dropping-particle"), first.get("family") or first.get("literal")) if x))
    has_family = len(family) >= 3 and family in _squash(text)
    year = fmt.year_of(csl)
    has_year = bool(year) and (year in (rec.get("years") or []) or re.search(rf"(?<!\d){year}(?!\d)", text) is not None)
    if own and doi and own != doi:
        return "" if has_family and has_year else "doi"
    if (own and doi and own == doi) or has_family or has_year:
        return ""
    return "detail"


def with_fit(evidence: dict, csl: dict | None) -> dict:
    """The evidence with "fit" set for this record (a copy: evidence is kept per PDF, the fit per record)."""
    out = dict(evidence or {})
    out["fit"] = fit_problem(out, csl or {})
    return out
