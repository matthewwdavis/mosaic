"""References in and out as the files other reference managers read and write:

  BibTeX    .bib   Zotero, Paperpile, Mendeley, JabRef, LaTeX
  RIS       .ris   EndNote, Zotero, Mendeley, Papers and most others
  CSL JSON  .json  Zotero, and the tools that format citations with CSL (citeproc), losslessly

    to_bibtex(refs) / to_ris(refs) / to_csljson(refs)       refs: library references (their csl, cited
                                                            by their key) or plain CSL items (by "id")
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
    """CSL's rich text (<i>Pistacia</i>, <sup>2+</sup>, a nocase span) as plain text."""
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
    "report": "techreport", "manuscript": "unpublished",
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
    return to_ris(refs) if fmt == "ris" else to_csljson(refs) if fmt == "json" else to_bibtex(refs)


def write(refs: list, fmt: str, path: str) -> int:
    """The references written to path (in place, never half written); how many."""
    text = render(refs, fmt)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8", newline="") as fh:
        fh.write(text)
    os.replace(tmp, path)
    return len(items_of(refs))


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
        for role in ("author", "editor"):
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
        if f.get("pages"):
            item["page"] = latex_to_text(f["pages"]).replace("–", "-")
        publisher = t("publisher") or t("school") or t("institution") or t("organization")
        if publisher:
            item["publisher"] = publisher
        if kind in ("phdthesis", "mastersthesis"):
            item["genre"] = "PhD thesis" if kind == "phdthesis" else "Master's thesis"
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
