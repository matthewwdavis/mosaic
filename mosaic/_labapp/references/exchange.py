"""References in and out as the files other reference managers read and write:

  BibTeX    .bib   Zotero, Paperpile, Mendeley, JabRef, LaTeX
  RIS       .ris   EndNote, Zotero, Mendeley, Papers and most others
  CSL JSON  .json  Zotero, and the tools that format citations with CSL (citeproc), losslessly

  BibLaTeX  .bib   biber and biblatex (LaTeX), written only (read through from_bibtex)
  CSV       .csv   spreadsheets (Excel, Numbers, LibreOffice), written only
  EndNote   .xml   EndNote's XML (File ▸ Import), written only (archive reads it: importers/endnote.py)

    to_bibtex(refs) / to_ris(refs) / to_csljson(refs)       refs: library references (their csl, cited
                                                            by their key) or plain CSL items (by "id")
    to_biblatex(refs) / to_csv(refs, columns, excel=…) / to_endnote_xml(refs)
    with_aliases(refs)                                      each library reference once more under each
                                                            of its aliases (for an export that keeps old
                                                            keys working)
    from_bibtex(text) / from_ris(text) / from_csljson(text) -> [CSL item], each with "id" = the key or
                                                            id it had in the file (an alias to keep)
    from_file(path) -> [CSL item]                           by its extension, else by its content

The writing is prose's (prose/refexport.py, moved here so both apps share it): titles kept exactly
as they are, in double braces, PubMed ids kept, RIS written by hand (pandoc writes no RIS). The
reading is written for this module: BibTeX's LaTeX accents and commands become the characters
they stand for, its names "Family, Given" or "Given Family" split, months and biblatex dates read.
"""
from __future__ import annotations

import html
import json
import os
import re

from .. import kept as _kept

FORMATS = {"bib": ("BibTeX", "bib"), "ris": ("RIS", "ris"), "json": ("CSL JSON", "json")}
MONTHS = ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"]


def items_of(refs: list) -> list[dict]:
    """CSL items to write: a library reference's csl with its key as "id"; a plain CSL item as it is
    (keys starting "_" left out: prose's own notes on an item)."""
    out = []
    for r in refs or []:
        if not isinstance(r, dict):
            continue
        if isinstance(r.get("csl"), dict) and "key" in r:
            item = {**r["csl"], "id": r.get("key") or r.get("id")}
        else:
            item = dict(r)
        out.append({k: v for k, v in item.items() if not str(k).startswith("_")})
    return out


# 1. Pieces shared by both writers -------------------------------------------------------------------

def _date_parts(r: dict) -> list:
    issued = r.get("issued")
    if isinstance(issued, dict):
        parts = issued.get("date-parts")
        if parts and isinstance(parts, list) and parts[0]:
            return [p for p in parts[0] if p not in (None, "")]
        lit = str(issued.get("literal") or issued.get("raw") or "")
        m = re.search(r"\b(1[5-9]\d\d|20\d\d)\b", lit)
        if m:
            return [int(m.group(1))]
    return []


def _pages(page) -> tuple[str, str]:
    """A page range ("737-738", "1–10", "e1002") as its first and last pages."""
    text = str(page or "").strip()
    m = re.match(r"^\s*([^\s\-–—]+)\s*[-–—]+\s*([^\s\-–—]+)\s*$", text)
    return (m.group(1), m.group(2)) if m else (text, "")


def _plain(text) -> str:
    """CSL's rich text (<i>Betula</i>, <sup>2+</sup>, a nocase span) as plain text."""
    return html.unescape(re.sub(r"<[^>]+>", "", str(text or ""))).strip()


def _name(n: dict, bibtex: bool) -> str:
    """A name as "Family, Given" (particles kept: "van der Berg, Anke"; "Smith, Jr., John"), or an
    organisation's name, kept whole (in braces for BibTeX, so it isn't taken for a family name)."""
    if n.get("literal"):
        return f"{{{n['literal']}}}" if bibtex else str(n["literal"])
    family = " ".join(p for p in (n.get("non-dropping-particle"), n.get("family")) if p)
    given = " ".join(p for p in (n.get("given"), n.get("dropping-particle")) if p)
    if n.get("suffix") and bibtex:
        return ", ".join(p for p in (family, n["suffix"], given) if p)
    if n.get("suffix"):
        return ", ".join(p for p in (family, given, n["suffix"]) if p)
    return ", ".join(p for p in (family, given) if p)


# 2. BibTeX out ---------------------------------------------------------------------------------

BIB_TYPES = {
    "article-journal": "article", "article": "article", "article-magazine": "article", "article-newspaper": "article",
    "review": "article", "book": "book", "chapter": "incollection", "paper-conference": "inproceedings",
    "report": "techreport", "manuscript": "unpublished", "software": "software",
}

_TEX = {"\\": r"\textbackslash{}", "{": r"\{", "}": r"\}", "&": r"\&", "%": r"\%", "$": r"\$", "#": r"\#",
        "_": r"\_", "~": r"\textasciitilde{}", "^": r"\textasciicircum{}"}
_TAGS = {"i": r"\textit{", "em": r"\emph{", "b": r"\textbf{", "strong": r"\textbf{", "sup": r"\textsuperscript{", "sub": r"\textsubscript{"}


def _tex(text) -> str:
    """Text for a BibTeX field: LaTeX's special characters escaped, CSL's rich text as LaTeX."""
    out, depth = [], []
    for tok in re.split(r"(<[^>]+>)", str(text or "")):
        m = re.match(r"^<\s*(/)?\s*([a-zA-Z]+)([^>]*)>$", tok)
        if m:
            closing, tag = bool(m.group(1)), m.group(2).lower()
            if not closing:
                opener = _TAGS.get(tag) or ("{" if tag == "span" and "nocase" in m.group(3) else "")
                depth.append(opener)
                out.append(opener)
            elif depth:
                out.append("}" if depth.pop() else "")
            continue
        out.append("".join(_TEX.get(c, c) for c in html.unescape(tok)))
    out.extend("}" for o in depth if o)
    return "".join(out).strip()


def _bib_names(names: list) -> str:
    out = []
    for a in names:
        if a.get("literal"):
            out.append("{" + _tex(a["literal"]) + "}")
        else:
            out.append(_tex(_name(a, True)))
    return " and ".join(n for n in out if n)


def _bib_key(r: dict, n: int) -> str:
    key = re.sub(r"[\s,{}()\"#%'=\\~]", "", str(r.get("id") or ""))
    return key or f"ref{n}"


def bibtex_entry(r: dict, n: int = 1) -> str:
    kind = BIB_TYPES.get(r.get("type", ""), "misc")
    genre = str(r.get("genre") or "").lower()
    if r.get("type") == "thesis":
        kind = "mastersthesis" if "master" in genre or "msc" in genre else "phdthesis"
    fields: list[tuple[str, str]] = []

    def add(k: str, v, raw: bool = False) -> None:
        text = str(v if v is not None else "").strip()
        if text:
            fields.append((k, text if raw else _tex(text)))
    if r.get("author"):
        fields.append(("author", _bib_names(r["author"])))
    if r.get("editor"):
        fields.append(("editor", _bib_names(r["editor"])))
    if r.get("title"):
        fields.append(("title", "{" + _tex(r["title"]) + "}"))
    container = r.get("container-title")
    publisher = r.get("publisher")
    if kind == "article" and not container and publisher:
        container, publisher = publisher, None   # (a preprint: bioRxiv as where it's published)
    if container and kind in ("incollection", "inproceedings"):
        fields.append(("booktitle", "{" + _tex(container) + "}"))
    elif container:
        add("journal", container)
    parts = _date_parts(r)
    if parts:
        add("year", parts[0], raw=True)
        if len(parts) > 1 and str(parts[1]).isdigit() and 1 <= int(parts[1]) <= 12:
            fields.append(("month", MONTHS[int(parts[1]) - 1]))
    add("volume", r.get("volume"))
    add("number", r.get("issue") or (r.get("number") if kind == "techreport" else None))
    first, last = _pages(r.get("page"))
    add("pages", f"{first}--{last}" if last else first)
    if kind in ("phdthesis", "mastersthesis"):
        add("school", publisher)
    elif kind == "techreport":
        add("institution", publisher)
    else:
        add("publisher", publisher)
    add("address", r.get("publisher-place"))
    add("edition", r.get("edition"))
    if kind == "software":
        add("version", r.get("version"))   # (a release's version: @software is BibLaTeX's and biblatex-software's)
    add("isbn", r.get("ISBN"))
    add("issn", r.get("ISSN"))
    add("doi", r.get("DOI"), raw=True)
    add("pmid", r.get("PMID"), raw=True)
    add("pmcid", r.get("PMCID"), raw=True)
    add("url", r.get("URL"), raw=True)
    add("abstract", r.get("abstract"))
    add("keywords", r.get("keyword"))
    add("language", r.get("language"))
    add("note", r.get("note"))
    body = ",\n".join(f"  {k} = {v}" if k == "month" else f"  {k} = {{{v}}}" for k, v in fields)
    return f"@{kind}{{{_bib_key(r, n)},\n{body}\n}}\n"


def to_bibtex(refs: list) -> str:
    return "\n".join(bibtex_entry(r, i + 1) for i, r in enumerate(items_of(refs)))


# 3. RIS out ------------------------------------------------------------------------------------

RIS_TYPES = {
    "article-journal": "JOUR", "article": "JOUR", "review": "JOUR", "article-magazine": "MGZN", "article-newspaper": "NEWS",
    "book": "BOOK", "chapter": "CHAP", "paper-conference": "CPAPER", "thesis": "THES", "report": "RPRT",
    "webpage": "ELEC", "post": "ELEC", "post-weblog": "BLOG", "dataset": "DATA", "patent": "PAT", "software": "COMP",
    "manuscript": "UNPB", "entry-encyclopedia": "ENCYC", "entry-dictionary": "DICT", "speech": "CONF", "motion_picture": "VIDEO",
}


def ris_entry(r: dict) -> str:
    lines: list[tuple[str, str]] = [("TY", RIS_TYPES.get(r.get("type", ""), "GEN"))]

    def add(tag: str, v) -> None:
        text = re.sub(r"\s+", " ", _plain(v))
        if text:
            lines.append((tag, text))
    if r.get("id"):
        add("ID", r["id"])
    for a in r.get("author") or []:
        add("AU", _name(a, False))
    for a in r.get("editor") or []:
        add("ED", _name(a, False))
    add("TI", r.get("title"))
    preprint = r.get("type") == "article" and not r.get("container-title") and r.get("publisher")
    add("T2", r.get("container-title") or (r.get("publisher") if preprint else None))
    add("J2", r.get("container-title-short") or r.get("journalAbbreviation"))
    parts = _date_parts(r)
    if parts:
        add("PY", parts[0])
        if len(parts) > 1 and str(parts[1]).isdigit():
            day = f"{int(parts[2]):02d}" if len(parts) > 2 and str(parts[2]).isdigit() else ""
            add("DA", f"{parts[0]}/{int(parts[1]):02d}/{day}/")
    add("VL", r.get("volume"))
    add("IS", r.get("issue"))
    first, last = _pages(r.get("page"))
    add("SP", first)
    add("EP", last)
    add("PB", None if preprint else r.get("publisher"))
    add("CY", r.get("publisher-place"))
    add("ET", r.get("edition"))
    add("SN", r.get("ISSN") or r.get("ISBN"))
    add("DO", r.get("DOI"))
    add("AN", r.get("PMID"))
    add("UR", r.get("URL"))
    add("AB", r.get("abstract"))
    for kw in re.split(r"[;,]\s*", str(r.get("keyword") or "")):
        add("KW", kw)
    add("LA", r.get("language"))
    add("N1", r.get("note"))
    lines.append(("ER", ""))
    return "".join(f"{tag}  - {value}\r\n" for tag, value in lines)


def to_ris(refs: list) -> str:
    return "\r\n".join(ris_entry(r) for r in items_of(refs))


def to_csljson(refs: list) -> str:
    return json.dumps(items_of(refs), indent=2, ensure_ascii=False) + "\n"


def render(refs: list, fmt: str) -> str:
    """refs as text in a format: "bib" (BibTeX, also when unknown), "ris", "json", "biblatex", "csv"
    (the default columns, plain UTF-8) or "endnote" (EndNote XML)."""
    if fmt == "biblatex":
        return to_biblatex(refs)
    if fmt == "csv":
        return to_csv(refs)
    if fmt in ("endnote", "xml"):
        return to_endnote_xml(refs)
    return to_ris(refs) if fmt == "ris" else to_csljson(refs) if fmt == "json" else to_bibtex(refs)


def write(refs: list, fmt: str, path: str) -> int:
    """The references written to path (in place, never half written); how many."""
    text = render(refs, fmt)
    tmp = path + ".tmp"
    try:
        with open(tmp, "w", encoding="utf-8", newline="") as fh:
            fh.write(text)
        _kept.replace(tmp, path)   # (Windows: tried again while an editor or a reference tool reads the file)
    except BaseException:
        try:
            _kept.remove(tmp)
        except OSError:
            pass
        raise
    return len(items_of(refs))


def with_aliases(refs: list) -> list:
    """Library references, each followed by a copy of itself under each of its aliases (an export
    whose old keys still find the paper in a LaTeX document); plain CSL items as they are."""
    out = []
    for r in refs or []:
        out.append(r)
        if isinstance(r, dict) and isinstance(r.get("csl"), dict) and "key" in r:
            for a in r.get("aliases") or []:
                if a and a != r.get("key") and ":" not in str(a):   # (endnote:12 and the like aren't citation keys)
                    out.append({**r, "key": a})
    return out


# 3b. BibLaTeX out -------------------------------------------------------------------------------

# CSL type -> BibLaTeX entry type (biblatex's manual, section 2.1: the regular types and the ones it
# defines without styles). A CSL type that the entry type doesn't read back as (BIB_TO_CSL) is also
# written as entrysubtype, so archive reads the exact type back; magazines and newspapers use
# biblatex's own entrysubtype words.
BIBLATEX_TYPES = {
    "article": "misc", "article-journal": "article", "article-magazine": "article", "article-newspaper": "article",
    "bill": "legislation", "book": "book", "broadcast": "video", "chapter": "incollection", "classic": "book",
    "collection": "collection", "dataset": "dataset", "document": "misc", "entry": "inreference",
    "entry-dictionary": "inreference", "entry-encyclopedia": "inreference", "event": "misc", "figure": "image",
    "graphic": "image", "hearing": "misc", "interview": "misc", "legal_case": "jurisdiction", "legislation": "legislation",
    "manuscript": "unpublished", "map": "misc", "motion_picture": "movie", "musical_score": "music", "pamphlet": "booklet",
    "paper-conference": "inproceedings", "patent": "patent", "performance": "performance", "periodical": "periodical",
    "personal_communication": "letter", "post": "online", "post-weblog": "online", "regulation": "legislation",
    "report": "report", "review": "review", "review-book": "review", "software": "software", "song": "music",
    "speech": "unpublished", "standard": "standard", "thesis": "thesis", "treaty": "misc", "webpage": "online",
}
_SUBTYPE_WORDS = {"article-magazine": "magazine", "article-newspaper": "newspaper"}
_IN_BOOK = ("incollection", "inproceedings", "inreference")


def _iso_date(d) -> str:
    """A CSL date as biblatex's ISO 8601 form ("2022-01-12", "2022-01", "2022"; a range with "/")."""
    if not isinstance(d, dict):
        return ""
    parts = d.get("date-parts")
    if isinstance(parts, list) and parts and isinstance(parts[0], list) and parts[0]:
        def one(p):
            p = [x for x in p if x not in (None, "")]
            if not p or not str(p[0]).lstrip("-").isdigit():
                return ""
            out = f"{int(p[0]):04d}"
            for x in p[1:3]:
                if not str(x).isdigit():
                    break
                out += f"-{int(x):02d}"
            return out
        first = one(parts[0])
        last = one(parts[1]) if len(parts) > 1 and isinstance(parts[1], list) else ""
        return f"{first}/{last}" if first and last and last != first else first
    lit = str(d.get("literal") or d.get("raw") or "")
    m = re.search(r"\b(1[5-9]\d\d|20\d\d)\b", lit)
    return m.group(1) if m else ""


def biblatex_entry(r: dict, n: int = 1) -> str:
    ctype = r.get("type", "")
    kind = BIBLATEX_TYPES.get(ctype, "misc")
    fields: list[tuple[str, str]] = []

    def add(k: str, v, raw: bool = False) -> None:
        text = str(v if v is not None else "").strip()
        if text:
            fields.append((k, text if raw else _tex(text)))
    sub = _SUBTYPE_WORDS.get(ctype) or (ctype if ctype and BIB_TO_CSL.get(kind, "article") != ctype else "")
    add("entrysubtype", sub, raw=True)
    for role, field in (("author", "author"), ("editor", "editor"), ("translator", "translator")):
        if r.get(role):
            fields.append((field, _bib_names(r[role])))
    if r.get("title"):
        fields.append(("title", "{" + _tex(r["title"]) + "}"))
    add("shorttitle", r.get("title-short") or r.get("shortTitle"))
    container = r.get("container-title")
    if container and kind in _IN_BOOK:
        fields.append(("booktitle", "{" + _tex(container) + "}"))
    elif container:
        add("journaltitle", container)
    add("shortjournal", r.get("container-title-short") or r.get("journalAbbreviation"))
    add("series", r.get("collection-title"))
    add("date", _iso_date(r.get("issued")), raw=True)
    add("volume", r.get("volume"))
    add("number", r.get("issue") if kind not in ("report", "patent", "standard") else r.get("number"))
    if kind in ("report", "patent", "standard") and r.get("issue"):
        add("issue", r.get("issue"))
    first, last = _pages(r.get("page"))
    add("pages", f"{first}--{last}" if last else first)
    add("pagetotal", r.get("number-of-pages"))
    if kind in ("thesis", "report"):
        add("institution", r.get("publisher"))
        add("type", r.get("genre"))
    else:
        add("publisher", r.get("publisher"))
    add("location", r.get("publisher-place"))
    add("edition", r.get("edition"))
    add("version", r.get("version"))
    add("eventtitle", r.get("event-title") or (r.get("event") if isinstance(r.get("event"), str) else None))
    add("venue", r.get("event-place"))
    add("isbn", r.get("ISBN"))
    add("issn", r.get("ISSN"))
    add("doi", r.get("DOI"), raw=True)
    if r.get("PMID"):
        add("eprint", r.get("PMID"), raw=True)
        add("eprinttype", "pubmed", raw=True)
    add("pmcid", r.get("PMCID"), raw=True)
    add("url", r.get("URL"), raw=True)
    add("urldate", _iso_date(r.get("accessed")), raw=True)
    add("abstract", r.get("abstract"))
    add("keywords", r.get("keyword"))
    add("language", r.get("language"))
    add("note", r.get("note"))
    body = ",\n".join(f"  {k} = {{{v}}}" for k, v in fields)
    return f"@{kind}{{{_bib_key(r, n)},\n{body}\n}}\n"


def to_biblatex(refs: list) -> str:
    return "\n".join(biblatex_entry(r, i + 1) for i, r in enumerate(items_of(refs)))


# 3c. CSV out ------------------------------------------------------------------------------------

def _names_text(names) -> str:
    return "; ".join(_name(a, False) for a in names or [] if isinstance(a, dict))


def _csv_date(r: dict) -> str:
    return _iso_date(r.get("issued")).split("/")[0]


# The columns a CSV can have, in the order offered: id -> (heading, the value from a CSL item)
CSV_COLUMNS = {
    "key": ("Key", lambda r: r.get("id")),
    "type": ("Type", lambda r: r.get("type")),
    "authors": ("Authors", lambda r: _names_text(r.get("author"))),
    "title": ("Title", lambda r: _plain(r.get("title"))),
    "year": ("Year", lambda r: (_date_parts(r) or [""])[0]),
    "date": ("Date", _csv_date),
    "journal": ("Journal", lambda r: _plain(r.get("container-title"))),
    "journal-short": ("Journal abbreviation", lambda r: _plain(r.get("container-title-short"))),   # i18n-ignore (the file's own English: callers pass translated headings)
    "volume": ("Volume", lambda r: r.get("volume")),
    "issue": ("Issue", lambda r: r.get("issue")),
    "pages": ("Pages", lambda r: r.get("page")),
    "publisher": ("Publisher", lambda r: r.get("publisher")),
    "place": ("Place", lambda r: r.get("publisher-place")),
    "editors": ("Editors", lambda r: _names_text(r.get("editor"))),
    "edition": ("Edition", lambda r: r.get("edition")),
    "doi": ("DOI", lambda r: r.get("DOI")),
    "pmid": ("PMID", lambda r: r.get("PMID")),
    "pmcid": ("PMCID", lambda r: r.get("PMCID")),
    "isbn": ("ISBN", lambda r: r.get("ISBN")),
    "issn": ("ISSN", lambda r: r.get("ISSN")),
    "url": ("URL", lambda r: r.get("URL")),
    "abstract": ("Abstract", lambda r: _plain(r.get("abstract"))),
    "keywords": ("Keywords", lambda r: r.get("keyword")),
    "language": ("Language", lambda r: r.get("language")),
    "note": ("Extra", lambda r: r.get("note")),
}
CSV_DEFAULT = ["key", "authors", "title", "year", "journal", "volume", "issue", "pages", "doi", "url"]
_FORMULA = re.compile(r"^(?:[=+@\t\r]|-(?![\d.\s]|$))")


def to_csv(refs: list, columns: list | None = None, excel: bool = False, headings: dict | None = None,
           extra: dict | None = None) -> str:
    """refs as CSV (RFC 4180: commas, "…" around a value that needs it, "" for a quote, CRLF line
    ends; a value's own line breaks kept inside its quotes). columns: CSV_COLUMNS ids in order (the
    default CSV_DEFAULT), or ids of extra columns: extra = {id: (heading, fn(ref) -> value)}, where
    ref is what was passed in (a library reference's folders, labels…). headings: other words for
    the headings (a translation). excel: a byte-order mark first (so Excel reads it as UTF-8) and a
    value that Excel would run as a formula ("=…", "+…", "@…") written with a ' before it."""
    import csv
    import io
    extra = extra or {}
    cols = [c for c in (columns or CSV_DEFAULT) if c in CSV_COLUMNS or c in extra]
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\r\n")
    w.writerow([(headings or {}).get(c) or (extra[c][0] if c in extra else CSV_COLUMNS[c][0]) for c in cols])
    originals = [r for r in refs or [] if isinstance(r, dict)]
    for orig, item in zip(originals, items_of(originals)):
        row = []
        for c in cols:
            try:
                v = extra[c][1](orig) if c in extra else CSV_COLUMNS[c][1](item)
            except Exception:   # noqa: BLE001 (a value that can't be made is left empty)
                v = ""
            text = "" if v is None else str(v)
            if excel and _FORMULA.match(text):
                text = "'" + text
            row.append(text)
        w.writerow(row)
    return ("﻿" if excel else "") + buf.getvalue()


# 3d. EndNote XML out ----------------------------------------------------------------------------

# CSL type -> EndNote's reference type (name, number). The numbers are EndNote's own (as its XML
# export writes them); types without a sure number go as Generic.
ENDNOTE_TYPES = {
    "article-journal": ("Journal Article", 17), "review": ("Journal Article", 17), "review-book": ("Journal Article", 17),   # i18n-ignore (EndNote's own type names)
    "article-magazine": ("Magazine Article", 19), "article-newspaper": ("Newspaper Article", 23),   # i18n-ignore (EndNote's own type names)
    "book": ("Book", 6), "classic": ("Book", 6), "collection": ("Book", 6), "chapter": ("Book Section", 5),   # i18n-ignore (EndNote's own type names)
    "paper-conference": ("Conference Proceedings", 10), "speech": ("Conference Paper", 47), "thesis": ("Thesis", 32),   # i18n-ignore (EndNote's own type names)
    "report": ("Report", 27), "webpage": ("Web Page", 12), "post": ("Web Page", 12), "post-weblog": ("Blog", 56),   # i18n-ignore (EndNote's own type names)
    "manuscript": ("Manuscript", 36), "patent": ("Patent", 25), "software": ("Computer Program", 9),   # i18n-ignore (EndNote's own type names)
    "map": ("Map", 20), "motion_picture": ("Film or Broadcast", 21), "broadcast": ("Film or Broadcast", 21),   # i18n-ignore (EndNote's own type names)
    "graphic": ("Artwork", 2), "bill": ("Bill", 4), "legislation": ("Statute", 31),   # i18n-ignore (EndNote's own type names)
    "hearing": ("Hearing", 14), "personal_communication": ("Personal Communication", 26),   # i18n-ignore (EndNote's own type names)
    "interview": ("Personal Communication", 26), "entry-dictionary": ("Dictionary", 52),   # i18n-ignore (EndNote's own type names)
    "entry-encyclopedia": ("Encyclopedia", 53), "song": ("Music", 61), "musical_score": ("Music", 61),   # i18n-ignore (EndNote's own type names)
}
GENERIC = ("Generic", 13)


_NOT_XML = re.compile("[^\t\n\r\x20-\ud7ff\ue000-\ufffd\U00010000-\U0010ffff]")


def endnote_record(r: dict, n: int, ET) -> object:
    rec = ET.Element("record")
    ET.SubElement(rec, "database", name="archive.enl", path="archive.enl").text = "archive.enl"
    ET.SubElement(rec, "source-app", name="archive", version="1").text = "archive"
    ET.SubElement(rec, "rec-number").text = str(n)
    name, num = ENDNOTE_TYPES.get(r.get("type", ""), GENERIC)
    ET.SubElement(rec, "ref-type", name=name).text = str(num)

    def text(parent, tag: str, v) -> None:
        t = re.sub(r"\s+", " ", _plain(v)) if tag not in ("abstract", "notes") else _plain(v)
        t = _NOT_XML.sub("", t)
        if t:
            ET.SubElement(parent, tag).text = t
    people = [(role, tag) for role, tag in (("author", "authors"), ("editor", "secondary-authors"),
                                            ("translator", "translated-authors")) if r.get(role)]
    if people:
        contributors = ET.SubElement(rec, "contributors")
        for role, tag in people:
            group = ET.SubElement(contributors, tag)
            for a in r[role]:
                if isinstance(a, dict) and _name(a, False):
                    ET.SubElement(group, "author").text = _NOT_XML.sub("", _name(a, False))
    titles = ET.SubElement(rec, "titles")
    text(titles, "title", r.get("title"))
    text(titles, "secondary-title", r.get("container-title"))
    text(titles, "tertiary-title", r.get("collection-title"))
    text(titles, "alt-title", r.get("container-title-short"))
    text(titles, "short-title", r.get("title-short"))
    if r.get("container-title") and name in ("Journal Article", "Magazine Article", "Newspaper Article"):   # i18n-ignore (EndNote's own type names)
        per = ET.SubElement(rec, "periodical")
        text(per, "full-title", r.get("container-title"))
        text(per, "abbr-1", r.get("container-title-short"))
    first, last = _pages(r.get("page"))
    text(rec, "pages", f"{first}-{last}" if last else first)
    text(rec, "volume", r.get("volume"))
    text(rec, "number", r.get("issue") or r.get("number"))
    text(rec, "edition", r.get("edition"))
    if r.get("keyword"):
        kws = ET.SubElement(rec, "keywords")
        for kw in re.split(r"[;,]\s*", str(r["keyword"])):
            text(kws, "keyword", kw)
    parts = _date_parts(r)
    if parts:
        dates = ET.SubElement(rec, "dates")
        ET.SubElement(dates, "year").text = str(parts[0])
        if len(parts) > 1:
            ET.SubElement(ET.SubElement(dates, "pub-dates"), "date").text = _iso_date(r.get("issued")).split("/")[0]
    text(rec, "pub-location", r.get("publisher-place"))
    text(rec, "publisher", r.get("publisher"))
    text(rec, "isbn", r.get("ISBN") or r.get("ISSN"))
    text(rec, "accession-num", r.get("PMID"))
    text(rec, "label", r.get("id"))
    text(rec, "work-type", r.get("genre"))
    text(rec, "abstract", r.get("abstract"))
    text(rec, "notes", r.get("note"))
    if r.get("URL"):
        ET.SubElement(ET.SubElement(ET.SubElement(rec, "urls"), "related-urls"), "url").text = _NOT_XML.sub("", str(r["URL"]))
    text(rec, "electronic-resource-num", r.get("DOI"))
    text(rec, "language", r.get("language"))
    return rec


def to_endnote_xml(refs: list) -> str:
    """EndNote's XML: <xml><records><record>…, as EndNote's File ▸ Export… ▸ XML writes it (plain
    text in each field; EndNote's <style> wrappers are optional on import)."""
    import xml.etree.ElementTree as ET
    root = ET.Element("xml")
    records = ET.SubElement(root, "records")
    for i, r in enumerate(items_of(refs)):
        records.append(endnote_record(r, i + 1, ET))
    ET.indent(root, space="  ")
    return '<?xml version="1.0" encoding="UTF-8"?>\n' + ET.tostring(root, encoding="unicode") + "\n"


# 4. BibTeX in ----------------------------------------------------------------------------------

_ACCENTS = {"'": "\u0301", "`": "\u0300", "^": "\u0302", '"': "\u0308", "~": "\u0303", "=": "\u0304", ".": "\u0307",
            "u": "\u0306", "v": "\u030c", "H": "\u030b", "c": "\u0327", "k": "\u0328", "r": "\u030a", "d": "\u0323", "b": "\u0331"}
_SYMBOLS = {"ss": "ß", "ae": "æ", "AE": "Æ", "oe": "œ", "OE": "Œ", "o": "ø", "O": "Ø", "l": "ł", "L": "Ł", "aa": "å", "AA": "Å",
            "i": "ı", "j": "ȷ", "dh": "ð", "DH": "Ð", "th": "þ", "TH": "Þ", "textendash": "–", "textemdash": "—",
            "textquoteright": "’", "textquoteleft": "‘", "textbackslash": "\\", "textasciitilde": "~", "textasciicircum": "^",
            "textregistered": "®", "copyright": "©", "textdegree": "°", "S": "§", "P": "¶", "dag": "†", "ldots": "…", "dots": "…",
            "textunderscore": "_", "textbar": "|", "textless": "<", "textgreater": ">", "alpha": "α", "beta": "β", "gamma": "γ",
            "delta": "δ", "epsilon": "ε", "mu": "μ", "pi": "π", "sigma": "σ", "lambda": "λ", "kappa": "κ", "omega": "ω",
            "Delta": "Δ", "times": "×", "pm": "±", "deg": "°"}
_WRAP = {"textit": ("<i>", "</i>"), "emph": ("<i>", "</i>"), "it": ("<i>", "</i>"), "textbf": ("<b>", "</b>"),
         "textsuperscript": ("<sup>", "</sup>"), "textsubscript": ("<sub>", "</sub>"), "textsc": ("", ""), "textrm": ("", ""),
         "textup": ("", ""), "mathrm": ("", ""), "text": ("", ""), "url": ("", ""), "NoCaseChange": ("", "")}


def _group(s: str, i: int) -> tuple[str, int]:
    """The braced group starting at s[i] == "{": (its inside, the index after it)."""
    depth, j = 0, i
    while j < len(s):
        if s[j] == "\\":
            j += 2
            continue
        if s[j] == "{":
            depth += 1
        elif s[j] == "}":
            depth -= 1
            if depth == 0:
                return s[i + 1:j], j + 1
        j += 1
    return s[i + 1:], len(s)


def latex_to_text(s: str) -> str:
    """BibTeX's LaTeX as the characters it stands for: {\\"o} ö, \\'e é, \\ss ß, \\& &, -- –,
    \\textit{x} <i>x</i>; braces (case protection) taken away."""
    import unicodedata
    out, i = [], 0
    s = str(s or "")
    while i < len(s):
        ch = s[i]
        if ch == "\\" and i + 1 < len(s):
            nxt = s[i + 1]
            if nxt in "&%$#_{}":
                out.append(nxt)
                i += 2
                continue
            if nxt == "\\":
                out.append(" ")
                i += 2
                continue
            word = re.match(r"[a-zA-Z]+", s[i + 1:])
            # an accent: \' \" \^ … or a one-letter command \v \c \u … (\url, \ss are commands)
            if nxt in _ACCENTS and (not nxt.isalpha() or len(word.group(0)) == 1):
                j = i + 2
                while j < len(s) and s[j] == " ":
                    j += 1
                if j < len(s) and s[j] == "{":
                    inner, j = _group(s, j)
                    base = latex_to_text(inner)
                elif j < len(s) and s[j] == "\\":   # (\'\i: an accent on a dotless i)
                    m = re.match(r"\\([a-zA-Z]+)", s[j:])
                    base = _SYMBOLS.get(m.group(1), m.group(1)) if m else ""
                    j += len(m.group(0)) if m else 1
                else:
                    base = s[j] if j < len(s) else ""
                    j += 1
                base = {"ı": "i", "ȷ": "j"}.get(base, base)
                out.append(unicodedata.normalize("NFC", base[:1] + _ACCENTS[nxt] + base[1:]) if base else "")
                i = j
                continue
            m = re.match(r"\\([a-zA-Z]+)\s*", s[i:])
            if m:
                name = m.group(1)
                j = i + len(m.group(0))
                if name in _WRAP and j < len(s) and s[j] == "{":
                    inner, j = _group(s, j)
                    a, b = _WRAP[name]
                    out.append(a + latex_to_text(inner) + b)
                elif name in _SYMBOLS:
                    out.append(_SYMBOLS[name])
                    if j < len(s) and s[j:j + 2] == "{}":
                        j += 2
                elif j < len(s) and s[j] == "{":   # (an unknown command: its argument kept)
                    inner, j = _group(s, j)
                    out.append(latex_to_text(inner))
                i = j
                continue
            out.append(nxt)
            i += 2
            continue
        if ch in "{}":
            i += 1
            continue
        if ch == "$":
            i += 1
            continue
        if ch == "~":
            out.append("\u00a0")
            i += 1
            continue
        if s.startswith("---", i):
            out.append("—")
            i += 3
            continue
        if s.startswith("--", i):
            out.append("–")
            i += 2
            continue
        if s.startswith("``", i) or s.startswith("''", i):
            out.append("“" if ch == "`" else "”")
            i += 2
            continue
        out.append(ch)
        i += 1
    return re.sub(r"\s+", " ", "".join(out)).strip()


def _split_top(s: str, sep: str) -> list[str]:
    """s split at `sep` (a word, " and ", or ",") outside braces."""
    parts, depth, cur, i = [], 0, "", 0
    low = s.lower()
    while i < len(s):
        if s[i] == "{":
            depth += 1
        elif s[i] == "}":
            depth -= 1
        if depth == 0 and low.startswith(sep, i):
            parts.append(cur)
            cur = ""
            i += len(sep)
            continue
        cur += s[i]
        i += 1
    parts.append(cur)
    return [p.strip() for p in parts]


def parse_name(raw: str) -> dict:
    """A BibTeX name as CSL: "Family, Given", "Family, Jr., Given", "Given von Family", or
    {An Organisation} (whole, in braces) as a literal."""
    raw = re.sub(r"\s+", " ", raw.strip())
    if raw.startswith("{") and raw.endswith("}") and _group(raw, 0)[1] == len(raw):
        return {"literal": latex_to_text(raw[1:-1])}
    parts = _split_top(raw, ",")
    if len(parts) >= 2:
        last, first = parts[0], parts[-1]
        suffix = parts[1] if len(parts) == 3 else ""
        words = last.split(" ")
        von = []
        while len(words) > 1 and words[0][:1].islower():
            von.append(words.pop(0))
        name = {"family": latex_to_text(" ".join(words))}
        if first:
            name["given"] = latex_to_text(first)
        if von:
            name["non-dropping-particle"] = latex_to_text(" ".join(von))
        if suffix:
            name["suffix"] = latex_to_text(suffix)
        return name
    words = _split_top(raw, " ")
    words = [w for w in words if w]
    if len(words) == 1:
        return {"family": latex_to_text(words[0])}
    k = len(words) - 1
    while k > 1 and words[k - 1][:1].islower():
        k -= 1
    given = [w for w in words[:k] if not w[:1].islower()]
    von = [w for w in words[:k] if w[:1].islower()]
    name = {"family": latex_to_text(" ".join(words[k:]))}
    if given:
        name["given"] = latex_to_text(" ".join(given))
    if von:
        name["non-dropping-particle"] = latex_to_text(" ".join(von))
    return name


BIB_TO_CSL = {"article": "article-journal", "book": "book", "inbook": "chapter", "incollection": "chapter",
              "inproceedings": "paper-conference", "conference": "paper-conference", "proceedings": "book",
              "phdthesis": "thesis", "mastersthesis": "thesis", "thesis": "thesis", "techreport": "report", "report": "report",
              "unpublished": "manuscript", "manual": "report", "misc": "article", "online": "webpage", "electronic": "webpage",
              "www": "webpage", "dataset": "dataset", "software": "software", "patent": "patent", "booklet": "book",
              "preprint": "article"}
# BibLaTeX's other entry types (biblatex's manual, 2.1)
BIB_TO_CSL.update({"inreference": "entry-encyclopedia", "reference": "book", "mvreference": "book", "collection": "book",
                   "mvcollection": "book", "mvbook": "book", "mvproceedings": "book", "bookinbook": "chapter",
                   "suppbook": "chapter", "suppcollection": "chapter", "suppperiodical": "article-journal",
                   "periodical": "periodical", "movie": "motion_picture", "video": "motion_picture", "audio": "song",
                   "music": "song", "image": "graphic", "artwork": "graphic", "letter": "personal_communication",
                   "legislation": "legislation", "jurisdiction": "legal_case", "standard": "standard", "review": "review",
                   "performance": "performance", "commentary": "book"})
CSL_TYPES = ("article", "article-journal", "article-magazine", "article-newspaper", "bill", "book", "broadcast", "chapter",
             "classic", "collection", "dataset", "document", "entry", "entry-dictionary", "entry-encyclopedia", "event",
             "figure", "graphic", "hearing", "interview", "legal_case", "legislation", "manuscript", "map", "motion_picture",
             "musical_score", "pamphlet", "paper-conference", "patent", "performance", "periodical",
             "personal_communication", "post", "post-weblog", "regulation", "report", "review", "review-book", "software",
             "song", "speech", "standard", "thesis", "treaty", "webpage")


def _bib_entries(text: str):
    """(type, key, {field: raw value}) for each entry; @string abbreviations filled in."""
    strings = {m: m[:3].title() for m in ("january", "february", "march", "april", "may", "june", "july", "august",
                                          "september", "october", "november", "december")}
    strings.update({m: m for m in MONTHS})
    i = 0
    while True:
        at = text.find("@", i)
        if at < 0:
            return
        m = re.match(r"@\s*([A-Za-z]+)\s*([{(])", text[at:])
        if not m:
            i = at + 1
            continue
        kind = m.group(1).lower()
        open_ch = m.group(2)
        start = at + m.end()
        braces, j = 0, start   # (braces inside the entry; it ends at its own closing } or ))
        while j < len(text):
            c = text[j]
            if c == "\\":
                j += 2
                continue
            if c == "{":
                braces += 1
            elif c == "}":
                if open_ch == "{" and braces == 0:
                    break
                braces -= 1
            elif c == ")" and open_ch == "(" and braces == 0:
                break
            j += 1
        body = text[start:j]
        j += 1
        i = j
        if kind in ("comment", "preamble"):
            continue
        if kind == "string":
            mm = re.match(r"\s*([A-Za-z][\w\-:]*)\s*=\s*(.*)$", body, re.S)
            if mm:
                strings[mm.group(1).lower()] = _bib_value(mm.group(2), strings)
            continue
        key, _, rest = body.partition(",")
        yield kind, key.strip(), _bib_fields(rest, strings)


def _bib_value(raw: str, strings: dict) -> str:
    """A field's value: {…}, "…", a number, a @string name, or several joined with #."""
    out, i, raw = [], 0, raw.strip().rstrip(",").strip()
    while i < len(raw):
        c = raw[i]
        if c in " \t\r\n#":
            i += 1
        elif c == "{":
            inner, i = _group(raw, i)
            out.append(inner)
        elif c == '"':
            depth, j = 0, i + 1
            while j < len(raw) and not (raw[j] == '"' and depth == 0 and raw[j - 1] != "\\"):
                depth += {"{": 1, "}": -1}.get(raw[j], 0)
                j += 1
            out.append(raw[i + 1:j])
            i = j + 1
        else:
            m = re.match(r"[^\s#,]+", raw[i:])
            word = m.group(0) if m else raw[i]
            out.append(strings.get(word.lower(), word))
            i += len(word)
    return "".join(out)


def _bib_fields(body: str, strings: dict) -> dict:
    fields, i = {}, 0
    while i < len(body):
        m = re.match(r"\s*,?\s*([A-Za-z][\w\-:.+]*)\s*=\s*", body[i:])
        if not m:
            break
        name = m.group(1).lower()
        j = i + m.end()
        # the value runs to the next comma outside braces and quotes
        depth, k, quote = 0, j, False
        while k < len(body):
            c = body[k]
            if c == "\\":
                k += 2
                continue
            if c == '"' and depth == 0:
                quote = not quote
            elif c == "{":
                depth += 1
            elif c == "}":
                depth -= 1
            elif c == "," and depth == 0 and not quote:
                break
            k += 1
        fields[name] = _bib_value(body[j:k], strings)
        i = k + 1
    return fields


def _month(v: str) -> int | None:
    v = str(v or "").strip().lower()[:3]
    if v.isdigit():
        n = int(v)
        return n if 1 <= n <= 12 else None
    return MONTHS.index(v) + 1 if v in MONTHS else None


def _date(text: str) -> list | None:
    m = re.match(r"^\s*(\d{4})(?:-(\d{1,2}))?(?:-(\d{1,2}))?", str(text or ""))
    return [int(x) for x in m.groups() if x] if m else None


def from_bibtex(text: str) -> list[dict]:
    """The entries of a .bib file as CSL items ("id": each entry's key)."""
    items = []
    for kind, key, f in _bib_entries(text or ""):
        t = lambda k: latex_to_text(f[k]) if f.get(k) else ""   # noqa: E731
        item: dict = {"id": key, "type": BIB_TO_CSL.get(kind, "article")}
        if kind == "misc" and (f.get("eprint") or "arxiv" in str(f.get("archiveprefix", "")).lower()):
            item["type"] = "article"
        if f.get("title"):
            item["title"] = t("title")
        sub = t("entrysubtype").strip().lower()
        if sub in CSL_TYPES:   # (BibLaTeX written by archive: the exact CSL type)
            item["type"] = sub
        elif item["type"] == "article-journal" and sub in ("magazine", "newspaper"):
            item["type"] = f"article-{sub}"
        for role in ("author", "editor", "translator"):
            if f.get(role):
                item[role] = [parse_name(n) for n in _split_top(f[role], " and ") if n.strip()]
        container = t("journal") or t("journaltitle") or t("booktitle")
        if container:
            item["container-title"] = container
        if f.get("shortjournal"):
            item["container-title-short"] = t("shortjournal")
        date = _date(f.get("date", "")) if f.get("date") else None
        if not date and f.get("year"):
            y = re.search(r"\d{4}", f["year"])
            if y:
                date = [int(y.group(0))]
                mo = _month(f.get("month", ""))
                if mo:
                    date.append(mo)
        if date:
            item["issued"] = {"date-parts": [date]}
        for src, dst in (("volume", "volume"), ("number", "issue"), ("issue", "issue"), ("edition", "edition"),
                         ("address", "publisher-place"), ("location", "publisher-place"), ("abstract", "abstract"),
                         ("note", "note"), ("language", "language"), ("keywords", "keyword"), ("isbn", "ISBN"), ("issn", "ISSN")):
            if f.get(src) and dst not in item:
                item[dst] = t(src)
        if item["type"] in ("report", "patent", "standard") and f.get("number"):
            item["number"] = t("number")   # (a report's number, not an issue)
            item.pop("issue", None)
            if f.get("issue"):
                item["issue"] = t("issue")
        # BibLaTeX's fields
        for src, dst in (("shorttitle", "title-short"), ("series", "collection-title"), ("pagetotal", "number-of-pages"),
                         ("version", "version"), ("eventtitle", "event-title"), ("venue", "event-place")):
            if f.get(src) and dst not in item:
                item[dst] = t(src)
        if f.get("urldate"):
            d = _date(f["urldate"])
            if d:
                item["accessed"] = {"date-parts": [d]}
        if f.get("eprint") and str(f.get("eprinttype", "")).strip().lower() in ("pubmed", "pmid"):
            item["PMID"] = re.sub(r"\s+", "", f["eprint"])
        if f.get("pages"):
            item["page"] = latex_to_text(f["pages"]).replace("–", "-")
        publisher = t("publisher") or t("school") or t("institution") or t("organization")
        if publisher:
            item["publisher"] = publisher
        if kind in ("phdthesis", "mastersthesis"):
            item["genre"] = "PhD thesis" if kind == "phdthesis" else "Master's thesis"   # i18n-ignore (written into the library (CSL genre))
        elif f.get("type") and item["type"] in ("thesis", "report"):
            kind_word = t("type")
            item["genre"] = {"phdthesis": "PhD thesis", "mathesis": "Master's thesis", "mastersthesis": "Master's thesis",   # i18n-ignore (written into the library (CSL genre))
                             "techreport": "Technical report"}.get(kind_word.strip().lower(), kind_word)   # i18n-ignore (written into the library (CSL genre))
        for src, dst in (("doi", "DOI"), ("pmid", "PMID"), ("pmcid", "PMCID"), ("url", "URL")):
            if f.get(src):
                v = re.sub(r"\s+", "", f[src].replace("\\_", "_").replace("{", "").replace("}", ""))
                if dst == "DOI":
                    v = re.sub(r"^(?:https?://(?:dx\.)?doi\.org/|doi:)", "", v, flags=re.I)
                item[dst] = v
        if f.get("eprint") and "arxiv" in str(f.get("archiveprefix", f.get("eprinttype", ""))).lower():
            item.setdefault("URL", f"https://arxiv.org/abs/{f['eprint'].strip()}")
            item["number"] = f"arXiv:{f['eprint'].strip()}"
        items.append(item)
    return items


# 5. RIS in -------------------------------------------------------------------------------------

RIS_TO_CSL = {v: k for k, v in RIS_TYPES.items()}
RIS_TO_CSL.update({"JOUR": "article-journal", "JFULL": "article-journal", "EJOUR": "article-journal", "ABST": "article-journal",
                   "CONF": "paper-conference", "CPAPER": "paper-conference", "BOOK": "book", "EBOOK": "book", "EDBOOK": "book",
                   "CHAP": "chapter", "ECHAP": "chapter", "THES": "thesis", "RPRT": "report", "GEN": "article", "UNPB": "manuscript",
                   "ELEC": "webpage", "WEB": "webpage", "DATA": "dataset", "COMP": "software", "PAT": "patent"})


def _ris_name(v: str) -> dict:
    parts = [p.strip() for p in v.split(",")]
    if len(parts) >= 2 and parts[0]:
        name = {"family": parts[0]}
        if parts[1]:
            name["given"] = parts[1]
        if len(parts) > 2 and parts[2]:
            name["suffix"] = parts[2]
        return name
    return {"literal": v.strip()}   # (RIS writes people "Family, Given": a name without a comma is an organisation's)


def from_ris(text: str) -> list[dict]:
    """The records of a .ris file as CSL items ("id": its ID, if it has one)."""
    items, cur = [], None
    last_tag = None
    for line in (text or "").replace("\r\n", "\n").replace("\r", "\n").split("\n"):
        m = re.match(r"^([A-Z][A-Z0-9])  - ?(.*)$", line)
        if not m:
            if cur is not None and last_tag and line.strip():   # (a value carried on to the next line)
                cur[last_tag][-1] += " " + line.strip()
            continue
        tag, val = m.group(1), m.group(2).strip()
        if tag == "TY":
            cur = {"TY": [val]}
            last_tag = "TY"
            continue
        if cur is None:
            continue
        if tag == "ER":
            items.append(_ris_item(cur))
            cur, last_tag = None, None
            continue
        cur.setdefault(tag, []).append(val)
        last_tag = tag
    if cur is not None:
        items.append(_ris_item(cur))
    return items


def _ris_item(r: dict) -> dict:
    one = lambda *tags: next((r[t][0] for t in tags if r.get(t) and r[t][0]), "")   # noqa: E731
    item: dict = {"type": RIS_TO_CSL.get(one("TY"), "article-journal")}
    if one("ID"):
        item["id"] = one("ID")
    authors = [_ris_name(v) for t in ("AU", "A1") for v in r.get(t, []) if v]
    if authors:
        item["author"] = authors
    editors = [_ris_name(v) for t in ("ED", "A2", "A3") for v in r.get(t, []) if v and t == "ED"]
    if editors:
        item["editor"] = editors
    if one("TI", "T1", "CT"):
        item["title"] = one("TI", "T1", "CT")
    container = one("T2", "JO", "JF", "BT") if item["type"] != "book" else ""
    if container:
        item["container-title"] = container
    if one("J2", "JA"):
        item["container-title-short"] = one("J2", "JA")
    date = None
    for t in ("DA", "PY", "Y1"):
        if r.get(t):
            parts = [p for p in re.split(r"[/\-]", r[t][0]) if p.strip().isdigit()]
            if parts and len(parts[0]) == 4:
                date = [int(p) for p in parts[:3]]
                break
    if date:
        item["issued"] = {"date-parts": [date]}
    for tag, dst in (("VL", "volume"), ("IS", "issue"), ("CY", "publisher-place"), ("ET", "edition"),
                     ("LA", "language"), ("UR", "URL"), ("L2", "URL")):
        if one(tag) and dst not in item:
            item[dst] = one(tag)
    if one("PB"):
        item["publisher"] = one("PB")
    if one("AB", "N2"):
        item["abstract"] = one("AB", "N2")
    sp, ep = one("SP"), one("EP")
    if sp:
        item["page"] = f"{sp}-{ep}" if ep and ep != sp else sp
    if one("DO"):
        item["DOI"] = re.sub(r"^(?:https?://(?:dx\.)?doi\.org/|doi:)", "", one("DO"), flags=re.I)
    sn = one("SN")
    if sn:
        item["ISBN" if item["type"] in ("book", "chapter") else "ISSN"] = sn
    an = one("AN")
    if an and an.isdigit():
        item["PMID"] = an
    if r.get("KW"):
        item["keyword"] = ", ".join(v for v in r["KW"] if v)
    if one("N1"):
        item["note"] = one("N1")
    return item


# 6. CSL JSON in, and any file ------------------------------------------------------------------

def from_csljson(text: str) -> list[dict]:
    data = json.loads(text or "[]")
    if isinstance(data, dict):
        data = data.get("items") if isinstance(data.get("items"), list) else [data]
    return [d for d in data if isinstance(d, dict)]


def sniff(text: str) -> str:
    """"bib", "ris" or "json", from what a file holds."""
    t = (text or "").lstrip("\ufeff").lstrip()
    if t.startswith(("[", "{")):
        return "json"
    if re.search(r"^TY  - ", t, re.M):
        return "ris"
    return "bib"


def from_text(text: str, kind: str | None = None) -> list[dict]:
    kind = kind or sniff(text)
    text = (text or "").lstrip("\ufeff")
    return from_ris(text) if kind == "ris" else from_csljson(text) if kind == "json" else from_bibtex(text)


def from_file(path: str) -> list[dict]:
    """A .bib, .ris or CSL .json file's references as CSL items."""
    with open(path, encoding="utf-8-sig", errors="replace") as fh:
        text = fh.read()
    ext = os.path.splitext(path)[1].lower().lstrip(".")
    kind = {"bib": "bib", "bibtex": "bib", "ris": "ris", "json": "json"}.get(ext)
    return from_text(text, kind)
