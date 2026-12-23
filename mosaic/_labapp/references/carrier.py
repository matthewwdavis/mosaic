"""The citation carrier, version 1: how a citation travels in a Word file or a Google Doc, so that
prose, archive's Word add-in and its Google Docs add-on all read it back as a real citation, and
nobody needs the other's app. labapp/web/carrier.js is the same in JavaScript, byte for byte (a
shared fixture set, tests/data/carrier/, proves it). archive's docs/development.md has the spec
with examples.

(a) The link. The citation's visible text ("(Okafor et al., 2019, p. 4)") is also a link to

        https://matthewwdavis.github.io/archive-web/c#v1=<payload>

    payload = base64url (no padding) of the UTF-8 of the citation as canonical JSON (keys sorted,
    no spaces, empty fields left out, strings NFC):

        {"id": "<citation id>", "i": [item, ...]}
        item: {"k": citation key, "a": archive reference id, "lib": archive library id,
               "doi", "pmid", "pmcid", "arxiv", "pp": a Paperpile code ("document/paper"),
               "loc": locator, "lb": locator label (CSL's; absent = page),
               "pre": prefix, "suf": suffix, "f": "author" (author only) | "year" (year only) |
               "text" (in the sentence: Okafor et al. (2019))}

    Links survive Word <-> Google Docs conversion, copy and paste, and e-mail; the page at that
    address shows which papers the citation names. Readers accept the payload after "#v1=" on any
    address whose path ends in "/c" (a self-hosted copy of the page too).

(b) In a .docx, also: a content control tagged "archive-citation" around the citation (its
    hyperlink inside), the bibliography in one tagged "archive-bibliography", and one custom XML
    part whose root is <archiveCitations xmlns="urn:archive:citations" version="1"> holding, as
    canonical JSON text in <data>, the document's {"v": 1, "style", "locale", "items": {key: full
    CSL-JSON}, "citations": {citation id: citation}}: the document carries what it cites.

Readers try (b), then (a), then Zotero's "ADDIN ZOTERO_ITEM CSL_CITATION {...}" fields and
Paperpile's paperpile.com/c/<document>/<paper>+<paper> links, which become citations of archive's
form (read_xml, read_docx). identity_csl() turns an item into what references.match needs.

Nothing here reads or writes a library; it is pure text in and out.
"""
from __future__ import annotations

import base64
import json
import re
import unicodedata
import zipfile

from . import doifound
from .ids import ascii_lower

VERSION = 1
BASE = "https://matthewwdavis.github.io/archive-web/c"
NAMESPACE = "urn:archive:citations"
CITATION_TAG = "archive-citation"
BIBLIOGRAPHY_TAG = "archive-bibliography"
CITATION_TITLE = "archive citation"
BIBLIOGRAPHY_TITLE = "archive bibliography"
ITEM_FIELDS = ("k", "a", "lib", "doi", "pmid", "pmcid", "arxiv", "pp", "loc", "lb", "pre", "suf", "f")
FORMS = ("author", "year", "text")
MAX_ITEMS = 200            # papers one citation may name (a reader drops the rest)
MAX_FIELD = 2000           # characters one field may hold
PAPERPILE = re.compile(r"^https?://paperpile\.com/c/([^/?#]+)/([^?#/]+)/?$")
_LONE = re.compile(r"[\ud800-\udfff]")


# Canonical JSON ------------------------------------------------------------------------------------

def _text(v) -> str:
    """A field as clean text: NFC, no lone surrogates, at most MAX_FIELD characters."""
    s = _LONE.sub("�", str(v))
    return unicodedata.normalize("NFC", s)[:MAX_FIELD]


def _plain(v):
    """A value made canonical: strings NFC, whole floats as ints, dict keys as strings."""
    if isinstance(v, bool) or v is None:
        return v
    if isinstance(v, int):
        return v
    if isinstance(v, float):
        return int(v) if v.is_integer() else v
    if isinstance(v, str):
        return unicodedata.normalize("NFC", _LONE.sub("�", v))
    if isinstance(v, dict):
        return {unicodedata.normalize("NFC", _LONE.sub("�", str(k))): _plain(x) for k, x in v.items()}
    if isinstance(v, (list, tuple)):
        return [_plain(x) for x in v]
    return _plain(str(v))


def canonical_json(v) -> str:
    """Keys sorted (by code point), no spaces, non-ASCII as it is: the same text as carrier.js's."""
    return json.dumps(_plain(v), sort_keys=True, separators=(",", ":"), ensure_ascii=False)


# The citation ---------------------------------------------------------------------------------------

def clean_item(item) -> dict | None:
    """One paper of a citation with only the known fields, as text; None when it names nothing."""
    if not isinstance(item, dict):
        return None
    out = {}
    for k in ITEM_FIELDS:
        v = item.get(k)
        if v is None or isinstance(v, (dict, list, bool)):
            continue
        s = _text(_plain(v))
        s = s if k in ("pre", "suf") else s.strip()
        if s:
            out[k] = s
    if out.get("f") not in FORMS:
        out.pop("f", None)
    if out.get("lb") == "page":
        out.pop("lb", None)
    if "doi" in out:
        out["doi"] = norm_doi(out["doi"])
        if not out["doi"]:
            out.pop("doi")
    if not any(k in out for k in ("k", "a", "doi", "pmid", "pmcid", "arxiv", "pp")):
        return None
    return out


def clean(citation) -> dict | None:
    """A citation with its known fields only: {"id"?, "i": [items]}, or None when it names no paper."""
    if not isinstance(citation, dict):
        return None
    items = [x for x in (clean_item(i) for i in (citation.get("i") or [])[:MAX_ITEMS]) if x]
    if not items:
        return None
    out = {"i": items}
    cid = citation.get("id")
    if isinstance(cid, (str, int)) and not isinstance(cid, bool) and _text(_plain(cid)).strip():
        out["id"] = _text(_plain(cid)).strip()
    return out


def norm_doi(doi) -> str:
    """A DOI as the carrier holds it: without doi.org or "doi:" and trailing punctuation, its ASCII
    letters in lower case and nothing else folded (ids.ascii_lower: the Kelvin sign is no "k"; the
    same in carrier.js's normDoi)."""
    d = str(doi or "").strip()
    d = re.sub(r"^(?:https?://(?:dx\.)?doi\.org/|doi:\s*)", "", d, flags=re.I | re.A)
    return ascii_lower(d.rstrip(".,;)").strip())


def encode(citation) -> str:
    """The payload: base64url of the canonical JSON, without padding."""
    c = clean(citation)
    if c is None:
        raise ValueError("a citation names at least one paper")
    return base64.urlsafe_b64encode(canonical_json(c).encode("utf-8")).decode("ascii").rstrip("=")


def link(citation, base: str = BASE) -> str:
    return f"{base}#v{VERSION}={encode(citation)}"


def is_link(url) -> bool:
    return decode(url) is not None


def decode(url) -> dict | None:
    """The citation a link (or a bare payload after "v1=") carries, or None."""
    s = str(url or "").strip()
    if "#" in s:
        addr, frag = s.split("#", 1)
        path = re.sub(r"^[a-z][a-z0-9+.-]*://[^/]*", "", addr, flags=re.I).split("?", 1)[0].rstrip("/")
        if not path.endswith("/c") and path != "c":
            return None
        s = frag
    m = re.fullmatch(r"v(\d+)=([A-Za-z0-9_\-+/=]+)", s)
    if not m or int(m.group(1)) != VERSION:
        return None
    raw = m.group(2).replace("+", "-").replace("/", "_").rstrip("=")
    try:
        data = base64.urlsafe_b64decode(raw + "=" * (-len(raw) % 4))
        return clean(json.loads(data.decode("utf-8")))
    except (ValueError, UnicodeDecodeError):
        return None


# The document's part ----------------------------------------------------------------------------------

_ENTITY = re.compile(r"&(#x[0-9A-Fa-f]+|#[0-9]+|amp|lt|gt|quot|apos);")
_NAMED = {"amp": "&", "lt": "<", "gt": ">", "quot": '"', "apos": "'"}


def _unescape(s: str) -> str:
    """XML's five named characters and numeric ones (all a Word file uses)."""
    def one(m):
        e = m.group(1)
        if e in _NAMED:
            return _NAMED[e]
        n = int(e[2:], 16) if e[1] in "xX" else int(e[1:])
        return chr(n) if 0 < n <= 0x10FFFF and not 0xD800 <= n <= 0xDFFF else "\ufffd"
    return _ENTITY.sub(one, s)


def _xml_text(s: str) -> str:
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def _xml_attr(s: str) -> str:
    return _xml_text(s).replace('"', "&quot;")


def found_outside(csl: dict) -> dict:
    """An item with the record of a DOI an app found as it leaves the app (labapp doifound.outside, by
    the carrier's norm_doi; carrier.js's foundOutside): kept while the item's DOI is its DOI, "confirmed"
    only as true (never who or when), a value that can't be read as an unconfirmed record of the DOI.
    A document's part is a copy that travels; read back, it is the same (a file's "confirmed" is true)."""
    if doifound.DOI_FOUND not in csl:
        return csl
    out = dict(csl)
    raw = out.pop(doifound.DOI_FOUND)
    doi = norm_doi(csl.get("DOI"))
    if not doi:
        return out
    found = doifound.decode(raw)
    if raw not in (None, "", {}, []) and not (isinstance(found, dict) and found.get("doi")):
        out[doifound.DOI_FOUND] = {"doi": csl.get("DOI"), "by": doifound.UNREADABLE}
    elif isinstance(found, dict) and norm_doi(found.get("doi")) == doi:
        rec = {k: found[k] for k in doifound.KEYS if k in found and k != "confirmed"}
        if found.get("confirmed"):
            rec["confirmed"] = True
        out[doifound.DOI_FOUND] = rec
    return out


def part_data(style: str = "", locale: str = "", items: dict | None = None, citations: dict | None = None) -> dict:
    """The part's data, cleaned: {"v": 1, "style", "locale", "items": {key: csl}, "citations": {id: citation}}
    (each item's record of a DOI an app found as it leaves the app: found_outside)."""
    out = {"v": VERSION, "style": _text(style or ""), "locale": _text(locale or ""), "items": {}, "citations": {}}
    for k, csl in (items or {}).items():
        if isinstance(csl, dict) and str(k):
            out["items"][_text(k)] = {**found_outside(csl), "id": _text(k)}
    for cid, c in (citations or {}).items():
        cc = clean(c)
        if cc is not None:
            cc["id"] = _text(cid)
            out["citations"][_text(cid)] = cc
    return out


def part_xml(data: dict) -> str:
    """The custom XML part's text for the document's data (part_data's shape)."""
    d = part_data(data.get("style"), data.get("locale"), data.get("items"), data.get("citations"))
    return (f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            f'<archiveCitations xmlns="{NAMESPACE}" version="{VERSION}"><data>{_xml_text(canonical_json(d))}</data></archiveCitations>')


def parse_part(xml) -> dict | None:
    """The data in a custom XML part's text, or None when it isn't archive's (or is unreadable)."""
    s = xml.decode("utf-8", "replace") if isinstance(xml, (bytes, bytearray)) else str(xml or "")
    if not re.search(r"<(?:\w+:)?archiveCitations\b[^>]*\burn:archive:citations\b", s):
        return None
    m = re.search(r"<(?:\w+:)?data\b[^>]*>(.*?)</(?:\w+:)?data>", s, re.S)
    if not m:
        return None
    try:
        got = json.loads(_unescape(m.group(1)))
    except ValueError:
        return None
    if not isinstance(got, dict):
        return None
    return part_data(got.get("style"), got.get("locale"), got.get("items") if isinstance(got.get("items"), dict) else {},
                     got.get("citations") if isinstance(got.get("citations"), dict) else {})


def citation_sdt(inner: str, n: int) -> str:
    """A citation's content control around its runs (inner: its w:hyperlink), n: a unique number."""
    return (f'<w:sdt><w:sdtPr><w:alias w:val="{CITATION_TITLE}"/><w:tag w:val="{CITATION_TAG}"/><w:id w:val="{int(n)}"/>'
            f'</w:sdtPr><w:sdtContent>{inner}</w:sdtContent></w:sdt>')


def bibliography_sdt(inner: str, n: int) -> str:
    """The bibliography's content control around its paragraphs."""
    return (f'<w:sdt><w:sdtPr><w:alias w:val="{BIBLIOGRAPHY_TITLE}"/><w:tag w:val="{BIBLIOGRAPHY_TAG}"/><w:id w:val="{int(n)}"/>'
            f'</w:sdtPr><w:sdtContent>{inner}</w:sdtContent></w:sdt>')


# Items: what each paper is --------------------------------------------------------------------------

def identity_csl(item: dict, items: dict | None = None) -> dict:
    """What references.match needs to find a citation's paper: the document's full CSL item for it
    when the part has one (by key, else by DOI), with the link's identifiers over it."""
    items = items or {}
    full = items.get(item.get("k") or "") if item.get("k") else None
    if full is None and item.get("doi"):
        full = next((c for c in items.values() if norm_doi(c.get("DOI")) == item["doi"]), None)
    csl = dict(full or {})
    for k, name in (("doi", "DOI"), ("pmid", "PMID"), ("pmcid", "PMCID"), ("arxiv", "arxiv")):
        if item.get(k):
            csl[name] = item[k]
    if item.get("a"):
        csl["_archive"] = {"id": item["a"], **({"library": item["lib"]} if item.get("lib") else {})}
    if item.get("k"):
        csl.setdefault("id", item["k"])
    return csl


# Zotero and Paperpile -------------------------------------------------------------------------------

def from_zotero(code: str) -> tuple[dict | None, dict]:
    """A Zotero field's code ("ADDIN ZOTERO_ITEM CSL_CITATION {...}") as (citation, {key: CSL item}).
    Each paper's key is "zotero-<its item id>" until it is matched in a library."""
    m = re.search(r"ADDIN\s+ZOTERO_ITEM\s+CSL_CITATION\s+(\{.*\})\s*$", str(code or ""), re.S)
    if not m:
        return None, {}
    try:
        data = json.loads(m.group(1))
    except ValueError:
        return None, {}
    items, out = {}, []
    for ci in (data.get("citationItems") or []) if isinstance(data, dict) else []:
        if not isinstance(ci, dict):
            continue
        csl = ci.get("itemData") if isinstance(ci.get("itemData"), dict) else {}
        zid = csl.get("id", ci.get("id"))
        uri = (ci.get("uris") or ci.get("uri") or [""])
        uri = uri[0] if isinstance(uri, list) and uri else str(uri or "")
        zid = str(zid if zid not in (None, "") else uri.rsplit("/", 1)[-1])
        key = f"zotero-{zid}" if zid else ""
        it = {"k": key, "doi": csl.get("DOI"), "pmid": csl.get("PMID"), "pmcid": csl.get("PMCID"),
              "loc": ci.get("locator"), "lb": ci.get("label"), "pre": ci.get("prefix"), "suf": ci.get("suffix")}
        if ci.get("suppress-author"):
            it["f"] = "year"
        elif ci.get("author-only"):
            it["f"] = "author"
        if key and csl:
            items[key] = {**csl, "id": key}
        out.append(it)
    return clean({"i": out}), items


def paperpile_codes(url) -> list[str] | None:
    """A Paperpile citation link's papers, each "document/paper", or None for another address."""
    m = PAPERPILE.match(str(url or "").strip())
    if not m:
        return None
    return [f"{m.group(1)}/{c}" for c in m.group(2).split("+") if c]


# Reading a Word file's XML ---------------------------------------------------------------------------

_TOKEN = re.compile(r"<[^>]*>|[^<]+")
_ATTR = re.compile(r'([\w:.-]+)\s*=\s*"([^"]*)"')


def _name(tag: str) -> str:
    m = re.match(r"</?\s*([\w:.-]+)", tag)
    return m.group(1) if m else ""


def _attrs(tag: str) -> dict:
    return {k: _unescape(v) for k, v in _ATTR.findall(tag)}


def rels_targets(rels_xml) -> dict:
    """{relationship id: target} from a .rels part's text."""
    s = rels_xml.decode("utf-8", "replace") if isinstance(rels_xml, (bytes, bytearray)) else str(rels_xml or "")
    out = {}
    for m in re.finditer(r"<(?:\w+:)?Relationship\b[^>]*>", s):
        a = _attrs(m.group(0))
        if a.get("Id"):
            out[a["Id"]] = a.get("Target", "")
    return out


def read_xml(document_xml, rels_xml="") -> dict:
    """Every citation in a Word document's body XML, in reading order:
    {"citations": [{"source": "control" | "link" | "zotero" | "paperpile", "citation": {...} | None,
    "text", "items"?: {key: csl} (Zotero's), "codes"?: [...] (Paperpile's)}], "bibliography": {"text"} | None}.
    A citation content control whose link was lost comes with "citation": None. Deleted text
    (tracked changes) is left out."""
    s = document_xml.decode("utf-8", "replace") if isinstance(document_xml, (bytes, bytearray)) else str(document_xml or "")
    targets = rels_targets(rels_xml)
    found: list[dict] = []
    bib = None
    sdts: list[dict] = []        # open content controls: {"tag", "text", "in_pr", "link", "pos"}
    links: list[dict] = []       # open hyperlinks: {"url", "text"}
    fields: list[dict] = []      # open complex fields: {"code", "text", "part": "code" | "result"}
    in_t = False
    in_instr = False
    deleted = 0
    for tok in _TOKEN.findall(s):
        if tok.startswith("<"):
            if tok.startswith("<?") or tok.startswith("<!"):
                continue
            name = _name(tok)
            closing = tok.startswith("</")
            empty = tok.endswith("/>")
            if name == "w:del":
                deleted += -1 if closing else (0 if empty else 1)
            elif name == "w:sdt":
                if closing:
                    if sdts:
                        sd = sdts.pop()
                        if sd["tag"] == CITATION_TAG:
                            if sd["link"] is not None:
                                found.insert(sd["pos"], {"source": "control", "citation": sd["link"], "text": sd["text"]})
                            else:
                                found.insert(sd["pos"], {"source": "control", "citation": None, "text": sd["text"]})
                        elif sd["tag"] == BIBLIOGRAPHY_TAG and bib is None:
                            bib = {"text": sd["text"].strip()}
                        for up in sdts:
                            up["text"] += sd["text"]
                elif not empty:
                    sdts.append({"tag": "", "text": "", "in_pr": False, "link": None, "pos": len(found)})
            elif name == "w:sdtPr" and sdts:
                sdts[-1]["in_pr"] = not closing and not empty
            elif name == "w:tag" and sdts and sdts[-1]["in_pr"]:
                sdts[-1]["tag"] = _attrs(tok).get("w:val", "")
            elif name == "w:hyperlink":
                if closing:
                    if links:
                        ln = links.pop()
                        _link_done(ln, sdts, found)
                elif not empty:
                    a = _attrs(tok)
                    url = targets.get(a.get("r:id", ""), "") if a.get("r:id") else ""
                    links.append({"url": url, "text": ""})
            elif name == "w:fldChar":
                kind = _attrs(tok).get("w:fldCharType")
                if kind == "begin":
                    fields.append({"code": "", "text": "", "part": "code"})
                elif kind == "separate" and fields:
                    fields[-1]["part"] = "result"
                    _field_code(fields[-1], links)
                elif kind == "end" and fields:
                    fd = fields.pop()
                    if fd["part"] == "code":
                        _field_code(fd, links)
                    if fd.get("hyperlink") is not None:
                        ln = fd["hyperlink"]
                        if ln in links:
                            links.remove(ln)
                        _link_done(ln, sdts, found)
                    else:
                        _field_done(fd, found)
                    for up in fields:
                        if up["part"] == "result":
                            up["text"] += fd["text"]
            elif name == "w:fldSimple":
                if not empty and not closing:
                    fields.append({"code": _attrs(tok).get("w:instr", ""), "text": "", "part": "result", "simple": True})
                    _field_code(fields[-1], links)
                elif closing and fields and fields[-1].get("simple"):
                    fd = fields.pop()
                    if fd.get("hyperlink") is not None:
                        ln = fd["hyperlink"]
                        if ln in links:
                            links.remove(ln)
                        _link_done(ln, sdts, found)
                    else:
                        _field_done(fd, found)
            elif name == "w:t":
                in_t = not closing and not empty
            elif name == "w:instrText":
                in_instr = not closing and not empty
            elif name in ("w:tab",) and not closing and not deleted:
                _add_text("\t", sdts, links, fields)
            elif name in ("w:br", "w:cr") and not closing and not deleted:
                _add_text("\n", sdts, links, fields)
            elif name == "w:p" and closing and not deleted:
                for sd in sdts:
                    if sd["tag"] == BIBLIOGRAPHY_TAG:
                        sd["text"] += "\n"
            continue
        if deleted:
            continue
        if in_t:
            _add_text(_unescape(tok), sdts, links, fields)
        elif in_instr and fields and fields[-1]["part"] == "code":
            fields[-1]["code"] += _unescape(tok)
    return {"citations": found, "bibliography": bib}


def _add_text(text: str, sdts: list, links: list, fields: list) -> None:
    if sdts:
        sdts[-1]["text"] += text
    for ln in links:
        ln["text"] += text
    for fd in fields:
        if fd["part"] == "result":
            fd["text"] += text


def _field_code(fd: dict, links: list) -> None:
    """A HYPERLINK field reads as a hyperlink (some programs write links so)."""
    m = re.match(r'\s*HYPERLINK\s+"([^"]*)"', fd["code"])
    if m and fd.get("hyperlink") is None:
        ln = {"url": m.group(1), "text": ""}
        fd["hyperlink"] = ln
        links.append(ln)


def _link_done(ln: dict, sdts: list, found: list) -> None:
    c = decode(ln["url"])
    if c is not None:
        own = next((sd for sd in reversed(sdts) if sd["tag"] == CITATION_TAG), None)
        if own is not None:
            if own["link"] is None:
                own["link"] = c
            return
        found.append({"source": "link", "citation": c, "text": ln["text"]})
        return
    codes = paperpile_codes(ln["url"])
    if codes:
        found.append({"source": "paperpile", "citation": None, "codes": codes, "url": ln["url"], "text": ln["text"]})


def _field_done(fd: dict, found: list) -> None:
    if "ZOTERO_ITEM" not in fd["code"]:
        return
    c, items = from_zotero(fd["code"].strip())
    if c is not None:
        found.append({"source": "zotero", "citation": c, "items": items, "text": fd["text"]})


def flat_parts(flat_xml) -> dict:
    """{part name: its XML} from a flat Word package (what Office.js's getOoxml() gives)."""
    s = flat_xml.decode("utf-8", "replace") if isinstance(flat_xml, (bytes, bytearray)) else str(flat_xml or "")
    out = {}
    for m in re.finditer(r'<pkg:part\b([^>]*)>(.*?)</pkg:part>', s, re.S):
        a = _attrs(m.group(1))
        d = re.search(r"<pkg:xmlData>(.*)</pkg:xmlData>", m.group(2), re.S)
        if a.get("pkg:name") and d:
            out[a["pkg:name"].lstrip("/")] = d.group(1)
    return out


def read_flat(flat_xml) -> dict:
    """read_xml over a flat package (Office.js getOoxml)."""
    parts = flat_parts(flat_xml)
    return read_xml(parts.get("word/document.xml", ""), parts.get("word/_rels/document.xml.rels", ""))


def read_docx(path_or_file) -> dict:
    """A .docx's citations: read_xml's result plus "data": the custom XML part's (or None)."""
    with zipfile.ZipFile(path_or_file) as z:
        names = z.namelist()
        doc = z.read("word/document.xml") if "word/document.xml" in names else b""
        rels = z.read("word/_rels/document.xml.rels") if "word/_rels/document.xml.rels" in names else b""
        data = None
        for n in sorted(names):
            if re.match(r"^customXml/item\d+\.xml$", n):
                data = parse_part(z.read(n))
                if data is not None:
                    break
    out = read_xml(doc, rels)
    out["data"] = data
    return out


def resolve(found: dict, data: dict | None = None) -> list[dict]:
    """Each citation read, with each paper's identity as CSL for matching:
    [{"source", "text", "citation", "papers": [{"item", "csl"}]}] (citations with no identity left out;
    Paperpile's are listed with "codes" and no papers)."""
    data = data or {}
    items = dict(data.get("items") or {})
    out = []
    for f in found.get("citations") or []:
        c = f.get("citation")
        if f.get("source") == "paperpile":
            out.append({"source": "paperpile", "text": f.get("text", ""), "codes": f.get("codes") or [], "citation": None, "papers": []})
            continue
        if c is None:
            continue
        own = {**items, **(f.get("items") or {})}
        out.append({"source": f["source"], "text": f.get("text", ""), "citation": c,
                    "papers": [{"item": it, "csl": identity_csl(it, own)} for it in c["i"]]})
    return out
