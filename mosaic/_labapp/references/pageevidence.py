"""The publisher's page of a DOI as evidence for the citation audit (evidence kind "page": the scope of more
sources of evidence, 23 Dec 2026, work package L4, with its review's fixes).

What the page of a paper says of itself in the tags it writes for indexes, read from its HTML. The audit uses
this evidence only to DISAGREE with a record (to hold its mark), never to confirm one (verify's evidence
contract, rules 11), and the tags are no independent source (many platforms write them from the record they
deposit with Crossref). So a detail is given only when the page says it clearly, and is left out ("absent",
with the reason) whenever reading it would be a guess.

Where the tags are read: only the page's own head (to </head>, <body> or the body's first element), never
a comment, a script, a style, a noscript or a template; a tag also set elsewhere on the page (a comment, a
script's text, the body) with a value the head doesn't give, or for authors another count, leaves its detail
out ("outside"). JSON-LD blocks are read wherever they are but in a comment, a noscript or a template. The page
is read in one pass whatever its shape, the tags outside its head too (MAX_TAGS tags, PARSE_SECONDS for the
whole read: else not read, "too-big").

The readers, in order of trust:
  highwire    the citation_* tags Google Scholar reads
  bepress     their bepress_citation_* twins (a reader of its own: a platform writes both, not always alike)
  dublincore  DC.* and DCTERMS.* tags (DC.Source.Volume, DC.Identifier.pageNumber and the like included)
  prism       prism.* tags
  jsonld      a schema.org work in the page's JSON-LD (a ScholarlyArticle, Article, Chapter, Report, Thesis,
              Dataset or SoftwareSourceCode: on its own, in a list, in an @graph, or a WebPage's mainEntity),
              its isPartOf chain (issue, volume, periodical). Several works: the one whose DOI is the page's,
              else none; one work of another DOI (a dataset the paper uses): none. A work naming no DOI is
              the page's only when its title is the tags' title, else another work's ("jsonld:other-work":
              an editorial, the site's news), and gives nothing
  Open Graph (og:title) only cross-checks a title the readers give, never gives one.

The rules:
  one paper  every reader describes the same paper or the page gives nothing: a reader of the tags whose
             title is another (or a JSON-LD work with the page's DOI and another title or headline) leaves
             the whole page "inconsistent" (why "titles"); readers that name two DOIs, the same ("doi")
  agreement  a detail is given only when every reader that carries it agrees (and a reader that carries
             two values disagrees with itself): else absent "conflict"
  title      the readers' titles compared folded (case, accents, punctuation and markup aside); the form
             given keeps <i>, <sub>, <sup> and <sc> (the form verify's italics rows keep: <em> and
             <jats:italic> read as <i>, entities read however often they were written, a line break or a
             block's tag a space, other markup out, its text kept; markup that doesn't close is all taken
             out; "a<b and c>d" is text). A JSON-LD headline never gives a title: one that is the title's
             start says nothing, alone it may be cut anywhere ("maybe-cut"). An Open Graph title that is
             neither the title nor the title beside the site's name ("Title | Site", "Site - Title") or cut
             with "…" is a conflict. Left out: a title one reader alone gives beside the site's, journal's
             or publisher's name ("Title | Site", "Title - Journal": "site-form"), one with a version's
             mark ("version"), one marked "RETRACTED:" or "WITHDRAWN:" ("retracted": the page's "retracted"
             and its signal say so)
  authors    from the Highwire tags (or their bepress twins; one per author, or the old "citation_authors"
             split at ";"); a list from Dublin Core or JSON-LD alone is not given ("not-whole"). Every
             other reader's list must agree: as many names, each family name the same (particles aside) and
             the same first initial. The list is whole ("authors_complete") only when Dublin Core or JSON-LD
             lists as many: a platform may list its first authors only, so a list alone never says the
             record lacks or has too many. A list that says it is cut ("et al.", "others", "…") is
             "truncated"; a block of names set twice whole is read once, a lone name set twice may be two
             people ("repeated"). A name is split only where it is sure ("Family, Given", JSON-LD's
             familyName, two words, initials between, a particle such as "van der"; a suffix, "Jr.", "III",
             off the family name into "suffix"); "Ada Beatrice Okafor" is unsure unless another reader says
             where the family name starts and agrees ("unclear-name"). A group's name is kept whole
             ({"literal"})
  year       the dates are told apart in "dates": online ("citation_online_date"), the issue's
             ("citation_cover_date", "prism.coverDate", a JSON-LD PublicationIssue's date) and published (the
             rest: a platform may mean either). The year is given only when every date names one year (no
             kind outranks another); else absent ("dates-differ"; "online-only" when only online dates are
             given). A date naming two years is no date. "years" lists every year seen
  volume, issue
             numbers ("12", "3-4", "12A") without leading zeros ("03" is 3); a placeholder ("0", "ahead of
             print", "n/a") is "odd", a supplement's label ("S1", "Suppl 1") "supplement". One that is a number
             the page gives as the paper's own is left out ("article-number"), however many readers give it:
             any reader's first page (alone or a range's start, an e-locator's digits too: "e0412" is 412;
             not a range from page one, "1-12", an issue's first pages or the PDF's own), or a tag named for
             an article number or an e-locator (citation_article_number, prism.eLocationID and the like). A
             platform that numbers its papers writes the number in prism.number as often as an issue
  page       first and last page ("101-110", "e0412", "R101-R110"; no leading zeros); a range from page 1 may
             be the PDF's own pages of an article numbered otherwise ("page-one"); a lone number without a
             volume ("no-volume"), of six digits or more, or of five that no second reader gives
             ("long-number"), may be a platform's own number for the paper
  doi        citation_doi, DC.identifier (only a value that is a DOI), prism.doi, JSON-LD's identifier
             (a DOI or a doi.org address; a publisher's address holding a DOI is no claim)
  journal    shown, never compared
  version    "preprint" (citation_arxiv_id, a preprint server's address or name, a publisher or site named a
             preprint server or repository), "report" (citation_technical_report_*), "thesis"
             (citation_dissertation_*): the page is that version's, and a record of another kind is not
             compared with it (fit "version")

The page's quality: "ok"; "challenge" (a refusal, a challenge or captcha, a consent or sign-in wall:
recognised only on a page that describes no paper), "unreachable" (not found, an error, a page that only
redirects: its "refresh" address kept; not read: why), "many" (citation titles of several papers, or several
works and nothing to choose between them), "inconsistent" (readers of two papers, two DOIs), "none" (nothing on
it describes a paper: an issue's landing page is page_kind "issue"). Only an "ok" page gives details.

    ev = pageevidence.read_page(html, url, doi=doi)      # the page as fetched (final address after redirects)
    ev = pageevidence.read_meta(tags, url, doi=doi, landing=True)   # the extension's tags, the DOI's own page
    ev = pageevidence.page_answer(http, doi)             # fetched through doi.org (only when a caller asks)
    verify.audit(record, registry, evidence=pageevidence.items(ev, record_csl))

The evidence:
  {"kind": "page", "source": the page's address, "asked": the DOI it was fetched for (normalised) or "",
   "how": "fetch" | "extension", "read": ISO time, "parser": PARSER_VERSION, "quality": QUALITIES, "why": the
   reason when not "ok" ("" else), "titles": how many papers' titles the page holds, "fit": "" | "doi" (its
   DOI is not the one asked for) | "unread", "page_kind": "" | "issue", "signals": [...], "version"?: as above,
   "retracted"?: True, "readers": {reader: {detail: value}} (each reader's own values, read as above),
   "record": the details given, in the second index's record shape ({"title", "authors" [{"family", "given",
   "initials", "suffix"?} | {"literal"}], "authors_complete", "year", "years", "volume", "issue", "page",
   "doi", "journal"}), "absent": {detail: why}, "dates": {"published" | "online" | "issue": [as written]},
   "refresh"?: an address}
items(ev, csl) gives verify's items: one per reader that carried a detail ({"kind": "page", "reader",
"source", "how", "read", "parser", "version": "", "quality", "titles", "fit": "" | "doi" | "version",
"record": the details given that this reader carried, with the page's DOI}), or one item for a page that
wasn't read, or was read by an older parser (quality "stale": verify never compares it). verify settles a
hold a page made only when that page (its host, read the same way) is read again by this parser and agrees
(on the authors, with a list known to be whole); of several reads of one page, the newest that was read
("ok") is the page's word.

Pure but for page_answer (network through labapp's Http, whose get() must name follow=, public= and
deadline=: client_supported; paced per host, its generic User-Agent, no cookies, no proxy, robots.txt read on every host
before it is asked (a robots.txt that couldn't be read: asked again after ROBOTS_RETRY), redirects followed
here, never off the public web (this computer, its network, link-local, multicast or unspecified addresses,
checked on the address each name resolves to as it is connected; a name or password in an address; a port
not the scheme's own), never from https down to http, every byte by one deadline (the waits for a host's
turn and its name's lookup too), size and hop limits; it never raises: a failure is a page not read, with why).
"""
from __future__ import annotations

import datetime as _dt
import html as _html
import inspect
import json
import re
import threading
import time
import unicodedata
import urllib.parse
import urllib.robotparser
import weakref

from . import ids as idmod
from . import lookup
from . import preprintrule
from . import secondindex

PARSER_VERSION = 3        # raised whenever what is read changes (an app reads the page again: current()); 3: an
#                           issue or volume that is the paper's own number left out ("article-number")
READERS = ("highwire", "bepress", "dublincore", "prism", "jsonld")
QUALITIES = ("ok", "unreachable", "challenge", "many", "inconsistent", "none")
DETAILS = ("title", "authors", "year", "volume", "issue", "page", "doi", "journal")
HEADLINE = 110            # schema.org's advice for a headline's length: one this long or shorter may be cut
RESOLVER = "https://doi.org/"
MAX_HOPS = 6              # redirects (and refresh pages) followed
TIMEOUT = 20.0            # seconds for one request
DEADLINE = 60.0           # seconds for one DOI's page, every hop
ROBOTS_KEPT = 24 * 3600   # a host's robots.txt is read again after this
ROBOTS_RETRY = 300        # a robots.txt that couldn't be read is asked again after this
MAX_TAGS = 100_000        # tags read of one page (more: the page is not read, "too-big")
PARSE_SECONDS = 2.0       # the time one page may take to read (more: not read, "too-big")
MAX_ROBOTS = 512 << 10    # what is read of a robots.txt
MAX_LD = 1 << 20          # a JSON-LD block longer than this is passed over
LD_DEPTH = 4              # how deep JSON-LD's mainEntity / @graph / isPartOf are followed


def _now_iso() -> str:
    return _dt.datetime.now(_dt.timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def current(evidence) -> bool:
    """Whether page evidence was read by this parser (else the page is read again)."""
    return isinstance(evidence, dict) and evidence.get("kind") == "page" and evidence.get("parser") == PARSER_VERSION


# 1. Text -------------------------------------------------------------------------------------------------------

def _text(v) -> str:
    if isinstance(v, (int, float)) and not isinstance(v, bool):
        v = str(v)
    if not isinstance(v, str):
        return ""
    return re.sub(r"\s+", " ", unicodedata.normalize("NFC", v).replace("\u00a0", " ")).strip()


def _unescape(s: str) -> str:
    """Entities read however often a platform wrote them ("&amp;lt;i&amp;gt;" is "<i>")."""
    for _ in range(3):
        t = _html.unescape(s)
        if t == s:
            break
        s = t
    return s


_TAG = re.compile(r"<(/?)([A-Za-z][\w:.-]*)((?:\s[^<>]*)?)/?>")
_TAG_ATTRS = re.compile(r"""(?:\s+[\w:.-]+\s*=\s*(?:"[^"]*"|'[^']*'|[^\s"'<>/]+))*\s*/?""")
_BREAKS = {"br", "p", "div", "li", "hr", "tr", "td", "th", "dd", "dt"}
_KEEP = {"i": "i", "em": "i", "italic": "i", "jats:italic": "i", "sub": "sub", "inf": "sub", "jats:sub": "sub",
         "jats:inf": "sub", "sup": "sup", "jats:sup": "sup", "sc": "sc", "scp": "sc", "jats:sc": "sc", "smallcaps": "sc",
         "small-caps": "sc", "jats:scp": "sc"}


def _rich(raw) -> str:
    """A title as the italics rows keep it: <i>, <sub>, <sup>, <sc>; other markup out, its text kept;
    markup that doesn't close (or nests across) all out."""
    s = _unescape(_text(raw))
    out, stack, ok = [], [], True
    pos = 0
    for m in _TAG.finditer(s):
        if not _TAG_ATTRS.fullmatch(m.group(3)):
            continue   # (a bare word after the name: "a<b and c>d" is text, not markup)
        out.append(s[pos:m.start()])
        pos = m.end()
        if m.group(2).lower() in _BREAKS:
            out.append(" ")   # (a line break between two words: a space)
            continue
        name = _KEEP.get(m.group(2).lower())
        if not name:
            continue
        if m.group(1):
            if not stack or stack[-1] != name:
                ok = False
            else:
                stack.pop()
        else:
            stack.append(name)
        out.append(f"<{m.group(1)}{name}>")
    out.append(s[pos:])
    t = "".join(out)
    if stack or not ok:
        t = re.sub(r"</?(?:i|sub|sup|sc)>", "", t)
    for _ in range(3):
        t = re.sub(r"<(i|sub|sup|sc)>(\s*)</\1>", r"\2", t)
    return re.sub(r"\s+", " ", t).strip()


def _marks(rich: str) -> int:
    return len(re.findall(r"<(?:i|sub|sup|sc)>", rich))


def _plain(rich: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"</?(?:i|sub|sup|sc)>", "", rich)).strip()


def _key(rich: str) -> str:
    """A title as readers' titles are compared (secondindex's key, which verify compares page titles by)."""
    return secondindex._title_key(_plain(rich))


def _fold(s) -> str:
    return re.sub(r"[^a-z0-9]", "", secondindex.fold(s))


# 2. Values -------------------------------------------------------------------------------------------------------

_PLACEHOLDER = re.compile(r"^(?:0+|-+|n/?a|none|null|undefined|tbd|tba|aop|ahead\s+of\s+print|online\s+first|early\s+view|"
                          r"in\s+press|articles?\s+in\s+press|epub|preprint)$", re.I)
_NUMBER = re.compile(r"^(?:[A-Za-z]{0,3}\d{1,6}[A-Za-z]?|\d{1,6}\s*[-\u2013/]\s*\d{1,6})$")
_PAGE = re.compile(r"^[A-Za-z]{0,3}\d{1,9}$")
_RANGE = re.compile(r"^([A-Za-z]{0,3}\d{1,9})\s*[-\u2010-\u2015\u2212]\s*([A-Za-z]{0,3}\d{1,9})$")
_SUPPLEMENT = re.compile(r"^(?:s|sup|supp|suppl|supplement)(?:[\s._-]*\d{1,4}[a-z]?)?\.?$|"
                         r"^\d{1,6}\s*(?:s|sup|supp|suppl|supplement)\.?(?:[\s._-]*\d{1,4})?$", re.I)
_LEADING_ZEROS = re.compile(r"(?<![\dA-Za-z])0+(?=\d)")


def _no_zeros(s: str) -> str:
    """A number as given without the zeros some platforms write before it ("03" is 3, "0101-0110" is 101-110;
    a letter's own number, "e0412", kept)."""
    return _LEADING_ZEROS.sub("", s)


def _number(v) -> tuple[str, str]:
    """(value, "") or ("", why): a volume or issue as given (no leading zeros), or why not ("odd"; a
    supplement's label, "S1", "Suppl 1", written as many ways as there are platforms: "supplement")."""
    s = re.sub(r"^(?:vol(?:ume)?|no|issue|iss|number|nr)\.?\s*", "", _text(v), flags=re.I)
    if not s:
        return "", ""
    if _SUPPLEMENT.match(s):
        return "", "supplement"
    if _PLACEHOLDER.match(s) or not _NUMBER.match(s):
        return "", "odd"
    return _no_zeros(s), ""


def _num_key(s: str) -> str:
    s = re.sub(r"[\u2010-\u2015\u2212/]", "-", s)
    return idmod.ascii_lower(re.sub(r"\s+", "", s)).lstrip("0") or "0"


_DOI_LEAD = re.compile(r"^(?:info:doi/|doi:\s*|https?://(?:dx\.)?doi\.org/)", re.I)


def _doi_of(v) -> str:
    """A value that is a DOI (bare, "doi:", "info:doi/", a doi.org address), normalised; else ""."""
    s = _text(v)
    if not s:
        return ""
    bare = _DOI_LEAD.sub("", s, count=1)
    if not re.match(r"^10\.\d{4,9}/\S+$", bare):
        return ""
    d = idmod.norm_doi(bare)
    return d if idmod.DOI_RE.fullmatch(d) else ""


_YEAR = re.compile(r"(?<!\d)(1[5-9]\d\d|20\d\d)(?!\d)")


def _year_of(v) -> int | None:
    """The year a date names, or None (none, or two years: "2019-2020")."""
    years = {int(y) for y in _YEAR.findall(_text(v))}
    return years.pop() if len(years) == 1 else None


# 3. People --------------------------------------------------------------------------------------------------------

_SPLIT_PARTICLES = {"van", "von", "der", "den", "de", "del", "della", "dei", "degli", "di", "da", "das", "dos", "do", "du", "la",
                    "le", "ter", "ten", "zu", "zum", "zur"}
_FOLD_PARTICLES = _SPLIT_PARTICLES | {"lo", "los", "las", "te", "af", "av", "y", "e", "bin", "ibn", "al", "el", "st", "saint"}
_SUFFIX = re.compile(r"^(?:jr|sr|ii|iii|iv|2nd|3rd)\.?$", re.I)
_INITIAL = re.compile(r"^(?:[A-Z\u00c0-\u00de]\.?-?){1,3}$|^[A-Z\u00c0-\u00de][a-z]?\.$")
_GROUP = re.compile(r"\b(?:consortium|collaboration|collaborative|group|network|initiative|project|team|committee|investigators|"
                    r"society|association|council|alliance|partnership|foundation|working|programme|program|center|centre|"
                    r"institute|laboratory|organi[sz]ation|study)\b", re.I)
_CUT = re.compile(r"^(?:and\s+)?(?:\d+\s+)?others?$|\bet\.?\s*al\b|^(?:\.\.\.|…)$|^and\s+\d+\s+more$", re.I)


def _initials(given: str) -> str:
    return "".join(w[0] for w in re.split(r"[\s.\-]+", given) if w and w[0].isalpha()).upper()


def _person_dict(family: str, given: str) -> dict:
    p = {"family": family}
    if given:
        p["given"] = given
        p["initials"] = _initials(given)
    return p


def _name(raw) -> dict:
    """One author as a reader gives it: {"person": CSL-ish dict, "sure": bool, "words": folded words} or
    {"cut": True} (the list says it is cut here)."""
    if isinstance(raw, dict):
        types = _types(raw)
        name = _unescape(_text(raw.get("name")))
        if types & {"Organization", "Consortium", "ResearchOrganization"} and name:
            return {"person": {"literal": name}, "sure": True, "words": _words(name)}
        fam, giv = _unescape(_text(raw.get("familyName"))), _unescape(_text(raw.get("givenName")))
        if fam:
            return {"person": _person_dict(fam, giv), "sure": True, "words": _words(f"{giv} {fam}")}
        raw = name
    s = _unescape(_text(raw)).strip(" ,;*")
    if not s:
        return {}
    if _CUT.search(s):
        return {"cut": True}
    if _GROUP.search(s):
        return {"person": {"literal": s}, "sure": True, "words": _words(s)}
    parts = [x.strip() for x in s.split(",")]
    if len(parts) == 3 and parts[0] and parts[1] and _SUFFIX.match(parts[2]):
        parts = [f"{parts[0]} {parts[2]}", parts[1]]   # ("Okafor, Ada, Jr.": the suffix is the family part's)
    if len(parts) == 2:
        fam, giv = parts
        if _SUFFIX.match(giv):   # ("Okafor Jr, " is not a given name)
            return {"person": {"literal": s}, "sure": False, "words": _words(s)}
        fw, suffix = fam.split(" "), ""
        if len(fw) > 1 and _SUFFIX.match(fw[-1]):
            fam, suffix = " ".join(fw[:-1]), fw[-1]   # ("Okafor Jr., Ada": the family name is "Okafor")
        if fam:
            p = _person_dict(fam, giv)
            if suffix:
                p["suffix"] = suffix
            return {"person": p, "sure": True, "words": _words(f"{giv} {fam}")}
    if "," in s:
        return {"person": {"literal": s}, "sure": False, "words": _words(s)}
    words, suffix = s.split(" "), ""
    while len(words) > 2 and _SUFFIX.match(words[-1]):
        words, suffix = words[:-1], words[-1]
    s = " ".join(words)
    if len(words) == 1:
        return {"person": {"literal": s}, "sure": True, "words": _words(s)}
    if re.fullmatch(r"[A-Z]{1,3}", words[-1]) or (len(words[0]) > 1 and words[0].isupper() and not words[-1].isupper()):
        # (an index's "Okafor AB", or a family name in capitals first: "OKAFOR Ada", "Wei LI": not split surely)
        return {"person": _suffixed(_person_dict(words[-1], " ".join(words[:-1])), suffix), "sure": False, "words": _words(s)}
    for i in range(1, len(words) - 1):
        if words[i] in _SPLIT_PARTICLES and len(words) - i <= 3:
            return {"person": _suffixed(_person_dict(" ".join(words[i:]), " ".join(words[:i])), suffix), "sure": True,
                    "words": _words(s)}
    sure = len(words) == 2 or all(_INITIAL.match(w) for w in words[1:-1])
    return {"person": _suffixed(_person_dict(words[-1], " ".join(words[:-1])), suffix), "sure": sure, "words": _words(s)}


def _suffixed(p: dict, suffix: str) -> dict:
    if suffix:
        p["suffix"] = suffix
    return p


def _words(s: str) -> list[str]:
    return [w for w in (_fold(x) for x in re.split(r"[\s,.\-]+", s)) if w]


def _family_key(p: dict) -> str:
    """A family name as verify compares evidence's (particles off, folded)."""
    if p.get("literal"):
        return _fold(re.sub(r"^\s*the\s+", "", p["literal"], flags=re.I))
    words = str(p.get("family") or "").split()
    while len(words) > 1 and secondindex.fold(words[0]).strip(".'’") in _FOLD_PARTICLES:
        words = words[1:]
    return _fold(" ".join(words))


def _first_initial(p: dict) -> str:
    return _fold(p.get("given") or "")[:1]


def _same_person(a: dict, b: dict) -> bool:
    """Two sure renderings of one place in the list: the same family name and first initial (a group's
    name beside a person's never)."""
    pa, pb = a["person"], b["person"]
    if bool(pa.get("literal")) != bool(pb.get("literal")):
        return False
    if _family_key(pa) != _family_key(pb) or not _family_key(pa):
        return False
    ia, ib = _first_initial(pa), _first_initial(pb)
    return not (ia and ib and ia != ib)


def _fits(unsure: dict, sure: dict) -> bool:
    """An unsure rendering is the sure one's name: its words are the sure one's, given name first or last."""
    p = sure["person"]
    fam, giv = _words(p.get("family") or p.get("literal") or ""), _words(p.get("given") or "")
    return unsure["words"] in (giv + fam, fam + giv)


def _unrepeat(names: list[dict]) -> tuple[list[dict] | None, str]:
    """A list set twice (or more) whole is read once; a lone name set twice may be two people."""
    n = len(names)
    keys = [tuple(x.get("words") or ()) for x in names]
    for k in range(n, 1, -1):
        if n % k:
            continue
        size = n // k
        if all(keys[i] == keys[i % size] for i in range(n)):
            return (None, "repeated") if size == 1 else (names[:size], "")
    return names, ""


# 4. The readers ------------------------------------------------------------------------------------------------------

_HW = {"title": ("citation_title",), "volume": ("citation_volume",), "issue": ("citation_issue",),
       "first": ("citation_firstpage",), "last": ("citation_lastpage",), "doi": ("citation_doi",),
       "journal": ("citation_journal_title",)}
_HW_DATES = {"citation_publication_date": "published", "citation_date": "published", "citation_year": "published",
             "citation_cover_date": "issue", "citation_online_date": "online"}
_DC = {"title": ("dc.title", "dcterms.title"), "volume": ("dc.source.volume", "dc.citation.volume"),
       "issue": ("dc.source.issue", "dc.citation.issue"), "range": ("dc.identifier.pagenumber",),
       "first": ("dc.citation.spage",), "last": ("dc.citation.epage",),
       "doi": ("dc.identifier", "dc.identifier.doi", "dcterms.identifier")}
_DC_AUTHORS = ("dc.creator", "dcterms.creator", "dc.creator.personalname")
_DC_DATES = {"dc.date": "published", "dc.date.issued": "published", "dcterms.issued": "published", "dcterms.date": "published",
             "dc.date.available": "online", "dcterms.available": "online"}
_PRISM = {"volume": ("prism.volume",), "issue": ("prism.number", "prism.issueidentifier"), "first": ("prism.startingpage",),
          "last": ("prism.endingpage",), "range": ("prism.pagerange",), "doi": ("prism.doi",), "journal": ("prism.publicationname",)}
_PRISM_DATES = {"prism.publicationdate": "published", "prism.coverdate": "issue", "prism.coverdisplaydate": "issue"}


def _tags(meta: dict, names, prefix: str = "") -> list[str]:
    """The values of the tags named (prefix: "bepress_", the Highwire tags' twins), in the page's order per name."""
    out = []
    for n in names:
        out.extend(meta.get(prefix + n) or [])
    return out


def _from_tags(meta: dict, table: dict, dates: dict, prefix: str = "") -> dict:
    raw: dict = {}
    for field, names in table.items():
        vals = _tags(meta, names, prefix)
        if field == "doi":
            vals = [d for d in (_doi_of(v) for v in vals) if d]   # (DC.identifier also holds ISSNs, addresses …)
        if vals:
            raw[field] = vals
    got = []
    for name, kind in dates.items():
        for v in _tags(meta, (name,), prefix):
            got.append((kind, v))
    if got:
        raw["dates"] = got
    return raw


def _highwire(meta: dict, prefix: str = "") -> dict:
    """The Highwire tags (prefix "bepress_": their twins, a reader of their own: a platform writes both, not
    always alike)."""
    raw = _from_tags(meta, _HW, _HW_DATES, prefix)
    names = _tags(meta, ("citation_author",), prefix)
    if names:
        raw["authors"] = names
    else:
        one = _tags(meta, ("citation_authors",), prefix)
        if len(one) == 1 and ";" in one[0]:
            raw["authors"] = [x for x in one[0].split(";") if x.strip()]
        elif len(one) == 1 and "," not in one[0]:
            raw["authors"] = one
        elif one:
            raw["authors_unclear"] = True   # (names joined by commas: where one ends can't be told)
    return raw


def _dublin(meta: dict) -> dict:
    raw = _from_tags(meta, _DC, _DC_DATES)
    for n in _DC_AUTHORS:
        if meta.get(n):
            raw["authors"] = list(meta[n])
            break
    return raw


def _prism(meta: dict) -> dict:
    return _from_tags(meta, _PRISM, _PRISM_DATES)


def _field_of_name() -> dict:
    """{tag name: the detail it gives}: a tag also set outside the page's head unsettles its detail."""
    out: dict = {}
    for table in (_HW, _DC, _PRISM):
        for field, names in table.items():
            for n in names:
                out[n] = {"first": "page", "last": "page", "range": "page"}.get(field, field)
    for dates in (_HW_DATES, _DC_DATES, _PRISM_DATES):
        for n in dates:
            out[n] = "year"
    for n in ("citation_author", "citation_authors") + _DC_AUTHORS:
        out[n] = "authors"
    out.update({"bepress_" + n: f for n, f in list(out.items()) if n.startswith("citation_")})
    out["og:title"] = "title"
    return out


_FIELD_OF_NAME = _field_of_name()
# Tags that say the page is another version's than a journal's paper (a preprint, a report, a thesis)
_VERSION_TAGS = {"citation_arxiv_id": "preprint", "citation_technical_report_number": "report",
                 "citation_technical_report_institution": "report", "citation_dissertation_institution": "thesis",
                 "citation_dissertation_name": "thesis"}
_VERSION_WORDS = re.compile(r"\bpre-?prints?\b|\brepositor(?:y|ies)\b|\be-?print archive\b", re.I)


# JSON-LD ----------------------------------------------------------------------------------------------------------------

_WORKS = {"ScholarlyArticle", "MedicalScholarlyArticle", "Article", "Chapter", "Report", "Thesis", "Dataset", "SoftwareSourceCode"}
_LISTS = {"SearchResultsPage", "ItemList", "CollectionPage", "PublicationIssue", "PublicationVolume", "Periodical"}


def _types(o) -> set:
    t = o.get("@type") if isinstance(o, dict) else None
    out = set()
    for x in t if isinstance(t, list) else [t]:
        if isinstance(x, str) and x:
            out.add(re.sub(r"^(?:https?://schema\.org/|schema:)", "", x.strip()))
    return out


def _nodes(blocks) -> tuple[list[dict], set]:
    """The works the JSON-LD describes (top level, a list, an @graph, a page's mainEntity), and every type seen."""
    works, seen = [], set()

    def walk(o, depth):
        if depth > LD_DEPTH:
            return
        if isinstance(o, list):
            for x in o[:200]:
                walk(x, depth + 1)
            return
        if not isinstance(o, dict):
            return
        types = _types(o)
        seen.update(types)
        if types & _WORKS:
            works.append(o)
        for k in ("@graph", "mainEntity"):
            if k in o:
                walk(o[k], depth + 1)
        if "@list" in o:
            walk(o["@list"], depth + 1)
    for b in blocks:
        walk(b, 0)
    return works, seen


def _ld_values(o, key) -> list:
    v = o.get(key)
    if isinstance(v, dict) and "@list" in v:
        v = v["@list"]
    if v is None:
        return []
    return v if isinstance(v, list) else [v]


def _ld_dois(o: dict) -> list[str]:
    out = []
    for v in _ld_values(o, "identifier"):
        if isinstance(v, dict):
            pid = idmod.ascii_lower(_text(v.get("propertyID")))
            val = v.get("value")
            if pid in ("doi", "https://registry.identifiers.org/registry/doi"):
                d = _doi_of(val) or _doi_of(f"doi:{_text(val)}")
            else:
                d = _doi_of(val) if re.match(r"(?i)^(?:doi:|https?://(?:dx\.)?doi\.org/)", _text(val)) else ""
        else:
            d = _doi_of(v)
        if d:
            out.append(d)
    for key in ("sameAs", "@id", "url"):
        for v in _ld_values(o, key):
            if isinstance(v, str) and re.match(r"(?i)^https?://(?:dx\.)?doi\.org/10\.", v.strip()):
                d = _doi_of(v)
                if d:
                    out.append(d)
    return list(dict.fromkeys(out))


def _ld_parts(o: dict) -> dict:
    """The issue, volume and periodical a work is part of (its isPartOf chain, LD_DEPTH deep)."""
    out: dict = {}
    node = o
    for _ in range(LD_DEPTH):
        parents = [p for p in _ld_values(node, "isPartOf") if isinstance(p, dict)]
        if len(parents) != 1:
            break
        node = parents[0]
        types = _types(node)
        if "PublicationIssue" in types:
            out.setdefault("issue", []).extend(_ld_values(node, "issueNumber"))
            out.setdefault("dates", []).extend(("issue", d) for d in _ld_values(node, "datePublished"))
        if "PublicationVolume" in types:
            out.setdefault("volume", []).extend(_ld_values(node, "volumeNumber"))
        if "Periodical" in types:
            out.setdefault("journal", []).extend(_ld_values(node, "name"))
    return out


def _ld_read(o: dict) -> dict:
    raw: dict = {}
    titles = [v for v in _ld_values(o, "name") if isinstance(v, str) and v.strip()]
    heads = [v for v in _ld_values(o, "headline") if isinstance(v, str) and v.strip()]
    if titles:
        raw["title"] = titles
    if heads:
        raw["headline"] = heads
    people = _ld_values(o, "author") or _ld_values(o, "creator")
    if people:
        raw["authors_ld"] = people
    parts = _ld_parts(o)
    for field in ("volume", "issue"):
        vals = _ld_values(o, field + "Number") + parts.get(field, [])
        if vals:
            raw[field] = vals
    if parts.get("journal"):
        raw["journal"] = parts["journal"]
    for key, field in (("pageStart", "first"), ("pageEnd", "last"), ("pagination", "range")):
        vals = _ld_values(o, key)
        if vals:
            raw[field] = vals
    dates = [("published", d) for d in _ld_values(o, "datePublished")] + parts.get("dates", [])
    if dates:
        raw["dates"] = dates
    dois = _ld_dois(o)
    if dois:
        raw["doi"] = dois
    return raw


def _jsonld(blocks: list, hint: str) -> tuple[dict, list[str], int]:
    """(the JSON-LD reader's raw values, signals, how many works it holds that couldn't be told apart)."""
    found, seen = _nodes(blocks)
    works, keys = [], set()
    for w in found:   # (one work written twice, in an @graph and as a page's mainEntity: one)
        k = (tuple(_ld_dois(w)), tuple(sorted(_key(_rich(t)) for t in _ld_values(w, "name") + _ld_values(w, "headline")
                                              if isinstance(t, str))))
        if k not in keys:
            keys.add(k)
            works.append(w)
    if not works:
        return {}, (["jsonld:list"] if seen & _LISTS else []), 0
    if len(works) == 1:
        dois = _ld_dois(works[0])
        if hint and dois and hint not in dois:
            return {}, ["jsonld:other-work"], 0
        return _ld_read(works[0]), [], 0
    mine = [w for w in works if hint and hint in _ld_dois(w)]
    if len(mine) == 1:
        return _ld_read(mine[0]), [], 0
    titles = {_key(_rich(t)) for w in works for t in _ld_values(w, "name") + _ld_values(w, "headline") if isinstance(t, str)}
    return {}, ["jsonld:several"], len(titles - {""})


def _ld_blocks(bodies: list[str]) -> tuple[list, list[str]]:
    """The JSON-LD blocks read (the scan's), and what couldn't be."""
    blocks, signals = [], []
    for body in bodies:
        if len(body) > MAX_LD:
            signals.append("jsonld:too-big")
            continue
        try:
            blocks.append(json.loads(body.strip(), strict=False))
        except (ValueError, RecursionError):
            signals.append("jsonld:unreadable")
    return blocks, signals


# 5. One reader's values ------------------------------------------------------------------------------------------------

def _one(vals: list, read) -> tuple[str, str]:
    """A single-valued detail from one reader's values: (value, "") or ("", why): "conflict" (two values),
    "odd" (one unreadable)."""
    got, keys = [], set()
    for v in vals:
        val, why = read(v)
        if why:
            return "", why
        if val:
            got.append(val)
            keys.add(_num_key(val) if read is _number else val)
    if len(keys) > 1:
        return "", "conflict"
    return (got[0], "") if got else ("", "")


def _pages(raw: dict) -> tuple[tuple[str, str] | None, str]:
    """(first, last) from a reader's first / last / range values, or (None, why)."""
    firsts, lasts = [], []
    for v in raw.get("range") or []:
        s = re.sub(r"^(?:pp?\.?|pages?:?)\s*(?=[A-Za-z]{0,3}\d)", "", _text(v), flags=re.I)   # ("pp. 101-110")
        m = _RANGE.match(s)
        if m:
            firsts.append(m.group(1))
            lasts.append(m.group(2))
        elif _PAGE.match(s):
            firsts.append(s)
        elif s:
            return None, "odd"
    for field, into in (("first", firsts), ("last", lasts)):
        for v in raw.get(field) or []:
            s = _text(v)
            if not s:
                continue
            m = _RANGE.match(s) if field == "first" else None
            if m:
                firsts.append(m.group(1))
                lasts.append(m.group(2))
            elif _PAGE.match(s):
                into.append(s)
            else:
                return None, "odd"
    if not firsts:
        return None, ("odd" if lasts else "")
    firsts, lasts = [_no_zeros(x) for x in firsts], [_no_zeros(x) for x in lasts]
    if len({x.lower() for x in firsts}) > 1 or len({x.lower() for x in lasts}) > 1:
        return None, "conflict"
    return (firsts[0], lasts[0] if lasts else ""), ""


_ELLIPSIS = re.compile(r"\s*(?:…|\.\.\.)$")
_VERSION_MARK = re.compile(r"\s(?:\(\s*)?(?:v|v\.|ver\.?|version)\s?\d+(?:\.\d+)*\s*\)?$", re.I)
_RETRACTED = re.compile(r"^\s*(?:retracted(?:\s+article)?|withdrawn(?:\s+article)?)\s*[:.\u2013\u2014-]\s*", re.I)


def _titles(raw: dict) -> tuple[list[str], list[tuple[str, bool]], bool]:
    """(titles, headlines, retracted) a reader gives, rich, one per key. A JSON-LD headline (schema.org
    advises at most HEADLINE characters; platforms cut it) is kept apart: (headline, may be cut: it ends
    with "…" or is near that length). A title marked "RETRACTED:" (or "WITHDRAWN:") is read without the mark:
    retracted."""
    out: dict = {}
    retracted = False
    for v in raw.get("title") or []:
        r = _rich(v)
        if _RETRACTED.match(_plain(r)):
            r, retracted = _RETRACTED.sub("", r, count=1).strip(), True
        k = _key(r)
        if k and (k not in out or _marks(r) > _marks(out[k])):   # (one title set twice: the form with its markup)
            out[k] = r
    heads = []
    for v in raw.get("headline") or []:
        r = _rich(v)
        if _RETRACTED.match(_plain(r)):
            r, retracted = _RETRACTED.sub("", r, count=1).strip(), True
        k = _key(_ELLIPSIS.sub("", _plain(r)))
        if k and k not in out:
            heads.append((r, bool(_ELLIPSIS.search(_plain(r))) or len(_plain(r)) >= HEADLINE - 10))
    return list(out.values()), heads, retracted


def _reader(raw: dict, reader: str) -> tuple[dict, dict]:
    """(values, why): one reader's details read, and why one it carries wasn't (within itself)."""
    vals: dict = {}
    why: dict = {}
    titles, heads, retracted = _titles(raw)
    if titles:
        vals["titles"] = titles
    if heads:
        vals["heads"] = heads
    if retracted:
        vals["retracted"] = True
    for field in ("volume", "issue"):
        if raw.get(field):
            v, w = _one(raw[field], _number)
            if v:
                vals[field] = v
            elif w:
                why[field] = w
    if any(raw.get(k) for k in ("first", "last", "range")):
        pages, w = _pages(raw)
        if pages:
            vals["pages"] = pages
        elif w:
            why["page"] = w
    if raw.get("doi"):
        dois = list(dict.fromkeys(raw["doi"]))
        if len(dois) > 1:
            why["doi"] = "conflict"
        else:
            vals["doi"] = dois[0]
    if raw.get("journal"):
        names = {}
        for j in raw["journal"]:
            t = _unescape(_text(j))
            if t:
                names.setdefault(_fold(t), t)
        if len(names) == 1:
            vals["journal"] = next(iter(names.values()))
        elif len(names) > 1:
            why["journal"] = "conflict"
    if raw.get("dates"):
        vals["dates"] = [(kind, _text(d)) for kind, d in raw["dates"] if _text(d)]
    people = raw.get("authors") if reader != "jsonld" else raw.get("authors_ld")
    if raw.get("authors_unclear"):
        why["authors"] = "unclear-name"
    elif people:
        names = [n for n in (_name(p) for p in people) if n]
        if any(n.get("cut") for n in names):
            why["authors"] = "truncated"
        elif names:
            names, w = _unrepeat(names)
            if names:
                vals["authors"] = names
            else:
                why["authors"] = w
    return vals, why


# 6. The page's details, its readers agreeing --------------------------------------------------------------------------

_SEP = re.compile(r"\s+(?:\||-|–|—|::|·|•)\s+|\s*:\s+")


def _og_fits(og: str, key: str, families=()) -> bool:
    """An Open Graph title beside the title the readers give: the same, or beside the site's name, or cut,
    or followed by "by" and the page's authors (families: theirs, folded)."""
    s = _plain(_rich(og))
    if _key(s) == key:
        return True
    for m in re.finditer(r"\s+by\s+", s):
        rest = [_fold(w) for w in re.split(r"[\s,;]+|\band\b", s[m.end():]) if w]
        if _key(s[:m.start()]) == key and rest and families and rest[-1] in families:
            return True
    for m in _SEP.finditer(s):
        if _key(s[:m.start()]) == key or _key(s[m.end():]) == key:
            return True
    if re.search(r"(?:…|\.\.\.)$", s):
        k = _key(re.sub(r"(?:…|\.\.\.)$", "", s))
        return bool(k) and key.startswith(k)
    return False


def _site_form(title: str, sites: set) -> bool:
    """A title written as a browser's tab shows it: "Title | Site", or "Title - Site" whose last part is the
    journal's, the publisher's or the site's name (sites: theirs, folded)."""
    plain = _plain(title)
    if re.search(r"\s\|\s", plain):
        return True
    parts = re.split(r"\s+[-\u2013\u2014]\s+", plain)
    return len(parts) > 1 and _fold(parts[-1]) in sites


def _merge_title(vals: dict, og: list[str], sites: set = frozenset()) -> tuple[str, str, int]:
    """(title, why, how many titles the most trusted reader with titles gives). Only a reader's title gives
    one, never a JSON-LD headline alone (one may be cut anywhere: review N3)."""
    families = {_fold(w) for v in vals.values() for n in v.get("authors") or [] for w in n.get("words") or []}
    given: dict = {}
    for r in READERS:
        if vals.get(r, {}).get("titles"):
            given[r] = vals[r]["titles"]
    heads = [h for r in READERS for h in vals.get(r, {}).get("heads") or []]
    if not given:
        return "", ("maybe-cut" if heads else "none"), 0
    count = len(next(iter(given.values())))
    keys = {_key(t) for ts in given.values() for t in ts}
    if len(keys) > 1:
        return "", "conflict", count
    key = keys.pop()
    for t, _maybe_cut in heads:   # (a headline that is the title's start says nothing; another is a conflict)
        k = _key(_ELLIPSIS.sub("", _plain(t)))
        if not key.startswith(k):
            return "", "conflict", count
    for o in og:
        if not _og_fits(o, key, families):
            return "", "conflict", count
    if any(vals.get(r, {}).get("retracted") for r in READERS):
        return "", "retracted", count   # (the page marks the paper retracted: a sign, not the title's words)
    forms = [t for r in READERS for t in given.get(r, [])]
    best = max(forms, key=_marks)   # (the form with its markup)
    if _VERSION_MARK.search(_plain(best)):
        return "", "version", count   # (a platform's version mark after the title: the title's own words unsure)
    if len(given) == 1 and _site_form(best, sites):
        return "", "site-form", count   # (one reader, the title beside the site's name: where it ends unsure)
    return best, "", count


def _merge_authors(vals: dict) -> tuple[list[dict], str, bool]:
    """(names, why, whole): the Highwire list (or its bepress twin), every other reader's agreeing. Whole
    only when another reader of its own (Dublin Core, JSON-LD) lists as many: a platform may list its first
    authors only (review S2)."""
    lists = {r: vals[r]["authors"] for r in READERS if r in vals and vals[r].get("authors")}
    anchor = next((r for r in ("highwire", "bepress") if r in lists), "")
    if not anchor:
        return [], ("not-whole" if lists else "none"), False
    if len({len(x) for x in lists.values()}) > 1:
        return [], "conflict", False
    out = []
    for i in range(len(lists[anchor])):
        place = [lists[r][i] for r in READERS if r in lists]
        sure = [n for n in place if n["sure"]]
        if not sure:
            return [], "unclear-name", False
        if not all(_same_person(sure[0], n) for n in sure[1:]):
            return [], "conflict", False
        if not all(_fits(n, sure[0]) for n in place if not n["sure"]):
            return [], "conflict", False
        out.append(dict(sure[0]["person"]))
    return out, "", any(r in lists for r in ("dublincore", "jsonld"))


def _merge_one(vals: dict, field: str) -> tuple[str, str]:
    got = {r: vals[r][field] for r in READERS if r in vals and vals[r].get(field)}
    if not got:
        return "", "none"
    keys = {_num_key(v) if field in ("volume", "issue") else (_fold(v) if field == "journal" else v) for v in got.values()}
    if len(keys) > 1:
        return "", "conflict"
    return next(iter(got.values())), ""


# A tag named for the paper's own number (its name folded to letters and digits): an article number, an e-locator
_PAPER_NUMBER_TAG = re.compile(r"(?:articlenumber|articleno|elocationid|elocation)$")
_NUMBER_WORD = re.compile(r"^(?:pp?\.?|pages?:?|art(?:icle)?\.?(?:\s*(?:no|nr|number)\.?)?|no\.?)\s*(?=[A-Za-z]{0,3}\d)", re.I)


def _number_keys(s: str) -> set[str]:
    """A first page's or paper number's keys: itself, and its digits when letters lead ("e0412": 412 too)."""
    out = {_num_key(s)}
    digits = re.sub(r"^[A-Za-z]{1,3}", "", s)
    if digits != s:
        out.add(_num_key(digits))
    return out


def _firsts(values: list) -> list[str]:
    """Every first page the values give (a lone page, or a range's start), whatever else they hold."""
    out = []
    for v in values:
        s = _NUMBER_WORD.sub("", _text(v), count=1)
        m = _RANGE.match(s)
        if m:
            out.append(m.group(1))
        elif _PAGE.match(s):
            out.append(s)
    return out


def _paper_numbers(meta: dict, raws: dict) -> set[str]:
    """The numbers the page gives that may be the paper's own (as _num_key keys): every reader's first page
    (alone or a range's start; every one it gives when its pages are unreadable), and the value of any tag
    named for an article number or an e-locator. A range from page one ("1-12") is no paper's number: an
    issue's first pages, or the PDF's own."""
    found: list[str] = []
    for raw in raws.values():
        pages, _why = _pages(raw)
        if pages is None:
            found.extend(_firsts(list(raw.get("range") or []) + list(raw.get("first") or [])))
        elif not (pages[0] == "1" and pages[1] and pages[1] != "1"):
            found.append(pages[0])
    for name, values in meta.items():
        if _PAPER_NUMBER_TAG.search(re.sub(r"[^a-z0-9]", "", name.lower())):
            found.extend(_firsts(values))
    return {k for f in found for k in _number_keys(f)}


def _merge_pages(vals: dict, volume: bool) -> tuple[str, str]:
    """(pages, "") or ("", why). volume: whether the page gives a volume."""
    got = [vals[r]["pages"] for r in READERS if r in vals and vals[r].get("pages")]
    if not got:
        return "", "none"
    firsts = {f.lower() for f, _l in got}
    lasts = {l.lower() for _f, l in got if l}
    if len(firsts) > 1 or len(lasts) > 1:
        return "", "conflict"
    first = got[0][0]
    last = next((l for _f, l in got if l), "")
    if first.lstrip("0") == "1":
        return "", "page-one"   # (pages 1-12 of an article numbered otherwise: the PDF's own)
    if last and last.lower() != first.lower():
        if last.isdigit() and first.isdigit() and len(last) == len(first) and int(last) < int(first):
            return "", "odd"
        return f"{first}-{last}", ""
    if not volume:
        return "", "no-volume"   # (a lone number without a volume: a preprint server's own number for it, as often)
    others = [r for r in READERS if r != "bepress" and vals.get(r, {}).get("pages")]
    if re.fullmatch(r"\d{6,}", first) or (re.fullmatch(r"\d{5}", first) and len(others) < 2):
        return "", "long-number"   # (a platform's own manuscript number as often as an article number: five
        # digits only when a second reader gives it too)
    return first, ""


def _merge_year(vals: dict) -> tuple[int | None, str, list[int], dict]:
    """The year every date the page gives names (published, online, the issue's: no kind outranks another,
    review B1); else none ("dates-differ"; "online-only" when only online dates are given)."""
    dates = [d for r in READERS for d in vals.get(r, {}).get("dates") or []]
    shown: dict = {}
    years: dict = {"published": set(), "online": set(), "issue": set()}
    for kind, d in dates:
        shown.setdefault(kind, [])
        if d not in shown[kind]:
            shown[kind].append(d)
        y = _year_of(d)
        if y:
            years[kind].add(y)
    every = sorted(years["published"] | years["online"] | years["issue"])
    if not years["published"] and not years["issue"]:
        return None, ("online-only" if years["online"] else "none"), every, shown
    if len(every) == 1:
        return every[0], "", every, shown
    return None, "dates-differ", every, shown


# 7. A page that is not a paper's -----------------------------------------------------------------------------------------

_CHALLENGE = re.compile(r"just a moment|checking (?:your|if the site connection is secure)|verify(?:ing)? (?:that )?you are (?:a )?human|"
                        r"are you a robot|not a robot|captcha|\bchallenge\b|cf-chl|challenge-platform|incapsula|perimeterx|datadome|"
                        r"access denied|unusual traffic|bot protection|enable javascript and cookies|request unsuccessful", re.I)
_WALL = re.compile(r"cookie consent|before you continue|consent to (?:the )?(?:use of )?cookies|accept (?:all )?cookies|"
                   r"manage cookies|we use cookies|\bsign in\b|\blog ?in\b|institutional (?:access|log ?in)|purchase access|"
                   r"subscribe to (?:read|continue)", re.I)
_ERROR = re.compile(r"page not found|not found|\b404\b|\b410\b|\berror\b|no longer available|does not exist|server error|"
                    r"service unavailable|temporarily unavailable", re.I)


def _refresh(contents: list[str], url: str) -> str:
    """The address a refresh tag sends a browser on to (contents: those tags' content), or ""."""
    for content in contents:
        u = re.search(r"""url\s*=\s*['"]?([^'"\s]+)""", content[:4096], re.I)
        if u:
            target = urllib.parse.urljoin(url or "", u.group(1).strip())
            if urllib.parse.urlsplit(target).scheme in ("http", "https"):
                return target
    return ""


def _not_paper(scan: dict, url: str, meta: dict) -> tuple[str, str, str]:
    """(quality, why, refresh) of a page that describes no paper."""
    seen = f"{' '.join(meta.get('<title>') or [])} {scan.get('visible') or ''}"
    if _CHALLENGE.search(seen) or _CHALLENGE.search(scan.get("start") or ""):
        return "challenge", "challenge", ""
    target = _refresh(scan.get("refresh") or [], url)
    if target:
        return "unreachable", "refresh", target
    if _WALL.search(seen):
        return "challenge", "wall", ""
    if _ERROR.search(seen):
        return "unreachable", "error", ""
    return "none", "none", ""


# The page's markup, read once from start to end (each step moves forward: a page of unclosed tags, comments
# or quotes is read in one pass, whatever its size: review B4) ------------------------------------------------

_ASCII_LOWER = {c: c + 32 for c in range(65, 91)}
_OPEN = re.compile(r"<(/?)([a-z][a-z0-9:-]*)")
_GT_OR_EQ = re.compile(r"[>=]")
_SPACE = re.compile(r"[ \t\n\r\f]*")
# Elements whose content is not markup (read to their end tag): a script, a style, a comment-like noscript
# or template (what a browser without scripts, or a script, may show: not the page's own head)
_RAW = {"script", "style", "textarea", "xmp", "iframe", "noembed", "noframes", "noscript", "template", "title", "plaintext"}
# A start tag that is the body's: the head ends there if </head> or <body> didn't end it
_BODY_TAGS = {"body", "div", "main", "article", "section", "p", "h1", "h2", "h3", "h4", "h5", "h6", "table", "form", "ul",
              "ol", "header", "footer", "nav", "aside", "span", "a", "img", "figure", "button", "input"}
VISIBLE = 20000           # characters of the page's text kept for telling refusals and walls


class _TooBig(Exception):
    pass


def _tag_end(t: str, k: int) -> int:
    """Where a tag whose attributes start at k ends (just past its ">"), or -1: a quote opened right after
    "=" is the value's, ">" and all (as a browser reads it); a quote anywhere else is a character."""
    n = len(t)
    while True:
        m = _GT_OR_EQ.search(t, k)
        if not m:
            return -1
        if m.group() == ">":
            return m.end()
        k = _SPACE.match(t, m.end()).end()
        if k < n and t[k] in "\"'":
            e = t.find(t[k], k + 1)
            if e < 0:
                return -1
            k = e + 1


def _attrs(inner: str) -> dict:
    return {a.group(1).lower(): _html.unescape(a.group(3) or a.group(4) or a.group(5) or "") for a in lookup._ATTR.finditer(inner)}


def _scan(text: str, until: float | None = None) -> dict:
    """The page's markup: {"head": the <meta> tags of its head (attributes), "title": its <title>, "ld": its
    JSON-LD blocks (anywhere but a comment, a noscript or a template), "refresh": refresh tags' content,
    "visible": its text (VISIBLE characters), "start": its first characters}. Comments, scripts, styles,
    noscript and template content are passed over; the head ends at </head>, <body> or the body's first
    element. MAX_TAGS tags, read by until (a time.monotonic() value; PARSE_SECONDS from now): else _TooBig."""
    t = text[: lookup.MAX_PAGE]
    low = t.translate(_ASCII_LOWER)   # (ASCII only: the same length, so places agree)
    n = len(t)
    out: dict = {"head": [], "title": None, "ld": [], "refresh": [], "visible": "", "start": t[:VISIBLE]}
    seen, kept = [], 0
    pos, in_head, tags = 0, True, 0
    until = time.monotonic() + PARSE_SECONDS if until is None else until

    def show(x):
        nonlocal kept
        if kept < VISIBLE and x.strip():
            seen.append(x[: VISIBLE - kept])
            kept += len(seen[-1])
    while pos < n:
        i = t.find("<", pos)
        if i < 0:
            show(t[pos:])
            break
        if i > pos:
            show(t[pos:i])
        tags += 1
        if tags > MAX_TAGS or (not tags % 2048 and time.monotonic() > until):
            raise _TooBig
        if low.startswith("<!--", i):
            e = t.find("-->", i + 4)
            if e < 0:
                break   # (a comment that never closes: the rest is the comment's)
            pos = e + 3
            continue
        if low.startswith("<!", i) or low.startswith("<?", i):
            e = t.find(">", i + 2)
            if e < 0:
                break
            pos = e + 1
            continue
        m = _OPEN.match(low, i)
        if not m:
            show("<")
            pos = i + 1
            continue
        closing, name = m.group(1), m.group(2)
        end = _tag_end(t, m.end())
        if end < 0:
            break   # (a tag that never closes: the rest is the tag's)
        pos = end
        if closing:
            if name == "head":
                in_head = False
            continue
        if in_head and name in _BODY_TAGS:
            in_head = False
        if name == "meta":
            attrs = _attrs(t[m.end(): end - 1])
            if in_head:
                out["head"].append(attrs)
            if idmod.ascii_lower(attrs.get("http-equiv") or "").strip() == "refresh":
                out["refresh"].append(attrs.get("content") or "")
            continue
        if name not in _RAW:
            continue
        close = low.find("</" + name, end)
        body = t[end: close if close >= 0 else n]
        if name == "script":
            kind = idmod.ascii_lower(_attrs(t[m.end(): end - 1]).get("type") or "").strip()
            if kind == "application/ld+json":
                out["ld"].append(body)
        elif name == "title" and out["title"] is None:
            out["title"] = re.sub(r"\s+", " ", _html.unescape(body[:4096])).strip()
            show(" " + out["title"] + " ")
        if close < 0 or name == "plaintext":
            break
        e = t.find(">", close)
        if e < 0:
            break
        pos = e + 1
    out["visible"] = re.sub(r"\s+", " ", _html.unescape(" ".join(seen)))
    return out


def _outside(text: str, head: dict, until: float) -> set:
    """The details whose tags are also set outside the page's own head (in a comment, a script, the body),
    with a value the head doesn't give, or (for authors) a count it doesn't: those details are left out
    (review B2). Read the lenient way lookup.page_meta reads tags, which finds a tag wherever it is, within
    the page's budget (at most MAX_TAGS of them, read by until: else _TooBig, fix check F1)."""
    out = set()
    tags = []
    for k, attrs in enumerate(lookup.iter_meta(text[: lookup.MAX_PAGE]), 1):
        if k > MAX_TAGS or (not k % 64 and time.monotonic() > until):
            raise _TooBig
        tags.append(attrs)
    if time.monotonic() > until:
        raise _TooBig
    every = lookup.meta_values(tags)
    for name, vals in every.items():
        field = _FIELD_OF_NAME.get(name)
        if not field:
            continue
        mine = head.get(name) or []
        if field == "authors":
            if len(vals) != len(mine) or vals != mine:
                out.add(field)
        elif field == "doi":
            if {_doi_of(v) for v in vals} - {_doi_of(v) for v in mine} - {""}:
                out.add(field)
        elif set(vals) - set(mine):
            out.add(field)
    return out


# 8. Reading a page ------------------------------------------------------------------------------------------------------

def _empty(source: str, asked: str, how: str, read: str | None) -> dict:
    return {"kind": "page", "source": source, "asked": asked, "how": how, "read": read or _now_iso(), "parser": PARSER_VERSION,
            "quality": "none", "why": "", "titles": 0, "fit": "unread", "page_kind": "", "signals": [], "readers": {},
            "record": {}, "absent": {}, "dates": {}}


def read_page(html, url: str, *, doi: str = "", how: str = "fetch", read: str | None = None) -> dict:
    """The evidence a page's HTML gives (the module's notes). url: its address after redirects; doi: the
    DOI it was fetched for (its "fit" says whether the page names another). Only the tags of the page's
    own head are read. Never raises."""
    if isinstance(html, (bytes, bytearray)):
        html = bytes(html).decode("utf-8", "replace")
    text = html if isinstance(html, str) else ""
    try:
        until = time.monotonic() + PARSE_SECONDS
        scan = _scan(text, until)
        meta = lookup.meta_values(scan["head"])
        if scan["title"] is not None:
            meta["<title>"] = [scan["title"]]
        outside = _outside(text, meta, until)
        blocks, signals = _ld_blocks(scan["ld"])
        return _read(meta, blocks, signals, scan, _text(url), doi, how, read, outside)
    except _TooBig:
        ev = _empty(_text(url), _doi_of(doi) if doi else "", how, read)
        ev.update(quality="unreachable", why="too-big")
        return ev
    except Exception:   # noqa: BLE001 (a page of any shape: never an error in the audit)
        ev = _empty(_text(url), _doi_of(doi) if doi else "", how, read)
        ev["why"] = "error"
        return ev


def read_meta(meta, url: str, *, jsonld=(), doi: str = "", how: str = "extension", read: str | None = None,
              landing: bool = False) -> dict:
    """The evidence from a page's tags as lookup.page_meta gives them ({name (lower case): [values]}): what
    the browser extension sends; jsonld: the page's JSON-LD, read (objects), if it has them. landing: the
    caller knows the page is the DOI's own (the address doi.org sent it to); else nothing is read
    ("not-landing": a copy of a paper's tags on any site names its DOI as well, review B5)."""
    if not landing:
        return _not_read(_text(url), _doi_of(doi) if doi else "", "unreachable", "not-landing", how, read)
    clean: dict = {}
    for k, v in (meta or {}).items() if isinstance(meta, dict) else []:
        vals = [x for x in (v if isinstance(v, list) else [v]) if isinstance(x, str)]
        if isinstance(k, str) and vals:
            clean[k.lower()] = vals
    try:
        return _read(clean, list(jsonld or []), [], {}, _text(url), doi, how, read, set())
    except Exception:   # noqa: BLE001
        ev = _empty(_text(url), _doi_of(doi) if doi else "", how, read)
        ev["why"] = "error"
        return ev


def _agrees(v: dict, key: str) -> bool:
    """Whether a reader's titles (and headlines) are the title whose key is key."""
    if any(_key(t) != key for t in v.get("titles") or []):
        return False
    for h, _cut in v.get("heads") or []:
        k = _key(_ELLIPSIS.sub("", _plain(h)))
        if k and not key.startswith(k):
            return False
    return True


def _version(meta: dict, url: str) -> str:
    """"preprint", "report" or "thesis" when the page says it is that version's (its tags, a preprint
    server's address or name, a repository's name), else ""."""
    for name, kind in _VERSION_TAGS.items():
        if any(_text(v) for v in meta.get(name) or []):
            return kind
    if preprintrule.SERVER_HOSTS.match(url or ""):
        return "preprint"
    for name in ("citation_publisher", "bepress_citation_publisher", "dc.publisher", "dcterms.publisher", "og:site_name",
                 "citation_journal_title", "prism.publicationname"):
        for v in meta.get(name) or []:
            t = _text(v)
            if name.endswith(("journal_title", "publicationname")):
                if preprintrule.server_printed(t):
                    return "preprint"
            elif preprintrule.server_named(t) or _VERSION_WORDS.search(t):
                return "preprint"
    return ""


def _sites(meta: dict, vals: dict, url: str) -> set:
    """The names a title may be written beside: the journal's, the publisher's, the site's, its host's (folded)."""
    out = set()
    for name in ("og:site_name", "citation_publisher", "bepress_citation_publisher", "dc.publisher", "dcterms.publisher",
                 "citation_journal_title", "prism.publicationname", "application-name"):
        out.update(_fold(v) for v in meta.get(name) or [])
    out.update(_fold(v.get("journal") or "") for v in vals.values())
    host = (urllib.parse.urlsplit(url or "").hostname or "").lower()
    out.update(_fold(label) for label in host.split(".")[:-1] if label not in ("www", "com", "org", "co", "ac"))
    return out - {""}


def _read(meta: dict, blocks: list, signals: list, scan: dict, url: str, doi: str, how: str, read: str | None,
          outside: set) -> dict:
    asked = _doi_of(doi) if doi else ""
    ev = _empty(url, asked, how, read)
    raws = {"highwire": _highwire(meta), "bepress": _highwire(meta, "bepress_"), "dublincore": _dublin(meta),
            "prism": _prism(meta)}
    hint = ""
    meta_dois = {d for r in raws.values() for d in r.get("doi") or []}
    if len(meta_dois) == 1:
        hint = next(iter(meta_dois))
    ld, ld_signals, ld_many = _jsonld(blocks, hint or asked)
    raws["jsonld"] = ld
    signals = list(signals) + ld_signals
    vals: dict = {}
    whys: dict = {}
    for r in READERS:
        v, w = _reader(raws[r], r)
        if v or w:
            vals[r] = v
            whys[r] = w
    hw_titles = len((vals.get("highwire") or {}).get("titles") or [])
    if hw_titles > 1 or (not any(v.get("titles") or v.get("heads") for v in vals.values()) and ld_many > 1):
        ev.update(quality="many", why="titles", titles=max(hw_titles, ld_many), signals=signals)
        return ev
    # (each reader is the same paper's or says nothing: a reader of the tags whose title is another's, or a
    # JSON-LD work with the page's DOI and another title, leaves the page "inconsistent"; a JSON-LD work
    # naming no DOI is the page's only when its title is the tags' title, else another work's: review B1)
    titled = [r for r in READERS if r != "jsonld" and (vals.get(r) or {}).get("titles")]
    anchor = _key(vals[titled[0]]["titles"][0]) if titled else ""
    if anchor and not all(_agrees(vals[r], anchor) for r in titled[1:]):
        ev.update(quality="inconsistent", why="titles", titles=hw_titles, signals=signals)
        return ev
    if "jsonld" in vals:
        mine = vals["jsonld"]
        speaks = bool(mine.get("titles") or mine.get("heads"))
        if ld.get("doi"):
            if anchor and speaks and not _agrees(mine, anchor):
                ev.update(quality="inconsistent", why="titles", titles=hw_titles, signals=signals)
                return ev
        elif not (anchor and speaks and _agrees(mine, anchor)):
            vals.pop("jsonld")
            whys.pop("jsonld", None)
            raws["jsonld"] = {}
            signals.append("jsonld:other-work")
    for r in READERS:
        shown_r = _shown(vals[r]) if r in vals else {}
        if shown_r:
            ev["readers"][r] = shown_r
    ev["signals"] = signals
    has_title = any(v.get("titles") or v.get("heads") for v in vals.values())
    has_doi = any(v.get("doi") for v in vals.values()) or any(w.get("doi") for w in whys.values())
    if not has_title and not has_doi:
        quality, why, target = _not_paper(scan, url, meta)
        ev.update(quality=quality, why=why)
        if target:
            ev["refresh"] = target
        if any(raws["highwire"].get(k) for k in ("volume", "issue", "journal")) or "jsonld:list" in signals:
            ev["page_kind"] = "issue"
        return ev
    dois = {v["doi"] for v in vals.values() if v.get("doi")}
    if len(dois) > 1 or any(w.get("doi") == "conflict" for w in whys.values()):
        ev.update(quality="inconsistent", why="doi", titles=hw_titles)
        return ev
    record: dict = {}
    absent: dict = {}
    if any(v.get("retracted") for v in vals.values()):
        ev["retracted"] = True
        ev["signals"].append("retracted")
    version = _version(meta, url)
    if version:
        ev["version"] = version
    og = [o for o in meta.get("og:title") or [] if isinstance(o, str) and o.strip()]
    title, why, count = _merge_title(vals, og, _sites(meta, vals, url))
    ev["titles"] = count
    if title:
        record["title"] = title
    else:
        absent["title"] = why
    within: dict = {}   # (a detail a reader disagrees with itself on, or gives unreadably)
    for r in READERS:
        for f, w in (whys.get(r) or {}).items():
            within.setdefault(f, w)
    hw_why = next(((whys.get(r) or {}).get("authors") for r in ("highwire", "bepress") if (whys.get(r) or {}).get("authors")), None)
    other_why = [whys[r]["authors"] for r in READERS[2:] if (whys.get(r) or {}).get("authors") not in (None, "truncated")]
    if hw_why or other_why:
        # (Highwire's own list cut, set twice or unclear; another reader's set twice or unclear. Another
        # reader's list that says it is cut says nothing)
        people, why, whole = [], hw_why or other_why[0], False
    else:
        people, why, whole = _merge_authors(vals)
    if people:
        record["authors"], record["authors_complete"] = people, whole
    else:
        absent["authors"] = why
    year, why, years, shown = _merge_year(vals)
    if year:
        record["year"] = year
    else:
        absent["year"] = why
    if years:
        record["years"] = years
    ev["dates"] = shown
    numbers = _paper_numbers(meta, raws)
    for field in ("volume", "issue", "journal"):
        if field in within:
            absent[field] = within[field]
            continue
        v, why = _merge_one(vals, field)
        if v and field != "journal" and _num_key(v) in numbers:
            # (a number the page gives as the paper's own, its first page, e-locator or article number: a
            # platform writes its article number in prism.number as often as an issue, and any reader may)
            v, why = "", "article-number"
        if v:
            record[field] = v
        else:
            absent[field] = why
    if "page" in within:
        absent["page"] = within["page"]
    else:
        v, why = _merge_pages(vals, "volume" in within or any(x.get("volume") for x in vals.values()))
        if v:
            record["page"] = v
        else:
            absent["page"] = why
    if dois:
        record["doi"] = dois.pop()
    else:
        absent["doi"] = "none"
    for field in sorted(outside):   # (set outside the head too, otherwise: unsure, review B2)
        key = {"year": ("year", "years")}.get(field, (field,))
        if field == "authors":
            key = ("authors", "authors_complete")
        for k in key:
            record.pop(k, None)
        absent[field] = "outside"
    ev.update(quality="ok", why="", record=record, absent=absent)
    ev["fit"] = "doi" if asked and record.get("doi") and record["doi"] != asked else ""
    return ev


def _shown(vals: dict) -> dict:
    """A reader's own values as the evidence shows them."""
    out: dict = {}
    if vals.get("titles"):
        out["title"] = vals["titles"][0] if len(vals["titles"]) == 1 else list(vals["titles"])
    if vals.get("authors"):
        out["authors"] = [dict(n["person"]) for n in vals["authors"]]
    for f in ("volume", "issue", "doi", "journal"):
        if vals.get(f):
            out[f] = vals[f]
    if vals.get("pages"):
        first, last = vals["pages"]
        out["page"] = f"{first}-{last}" if last and last != first else first
    if vals.get("dates"):
        out["dates"] = [list(x) for x in vals["dates"]]
    return out


# 9. What verify takes, and the fit against a record --------------------------------------------------------------------

_CARRIES = {"title": ("title",), "authors": ("authors", "authors_complete"), "dates": ("year", "years"), "volume": ("volume",),
            "issue": ("issue",), "page": ("page",), "doi": (), "journal": ("journal",)}


def _dict(v) -> dict:
    return v if isinstance(v, dict) else {}


_OWN_TYPES = {"preprint": ("article", "manuscript"), "report": ("report",), "thesis": ("thesis",)}


def fit_problem(evidence, csl) -> str:
    """Why the page is not known to be the record's own, or "" when it is: "unread" (not read, not one
    paper's page, or read by an older parser), "unclear" (the page or the record names no DOI, or the page
    holds no one title), "doi" (the page names another DOI), "version" (a preprint's, a report's or a
    thesis's page that names the DOI of a record of another kind: a server names the journal's DOI once the
    paper is out, review S5)."""
    ev = _dict(evidence)
    if ev.get("quality") != "ok" or not current(ev):
        return "unread"
    rec, csl = _dict(ev.get("record")), _dict(csl)
    own = idmod.norm_doi(_text(rec.get("doi")))
    mine = idmod.norm_doi(_text(csl.get("DOI")))
    if not own or not mine:
        return "unclear"
    if own != mine:
        return "doi"
    version = ev.get("version")
    if version in _OWN_TYPES and not (str(csl.get("type") or "") in _OWN_TYPES[version] or
                                      (version == "preprint" and preprintrule.is_preprint(csl))):
        return "version"
    return "" if ev.get("titles") == 1 else "unclear"


def with_fit(evidence: dict, csl: dict | None) -> dict:
    """The evidence with "fit" set for this record (a copy)."""
    out = dict(_dict(evidence))
    out["fit"] = fit_problem(out, csl or {})
    return out


def items(evidence, csl: dict | None = None) -> list[dict]:
    """The evidence items verify.audit takes (evidence=): one per reader that carried a detail, each with the
    details given that it carried and the page's DOI; one item for a page that wasn't read, or was read by
    an older parser (quality "stale": read it again). csl: the record, when known ("fit" then says whether
    the page names another DOI than the record's, or is another version's)."""
    ev = evidence if isinstance(evidence, dict) and evidence.get("kind") == "page" else None
    if ev is None:
        return []
    base = {"kind": "page", "source": _text(ev.get("source")), "how": _text(ev.get("how")), "read": ev.get("read"),
            "parser": ev.get("parser"), "version": "", "quality": ev.get("quality"),
            "titles": ev.get("titles", 0) if isinstance(ev.get("titles", 0), int) else 0}
    if not current(ev):
        return [{**base, "quality": "stale", "reader": "", "fit": "", "record": {}}]   # (verify: stale, never compared)
    if ev.get("quality") != "ok":
        return [{**base, "reader": "", "fit": "", "record": {}}]   # (verify reads its quality: unread)
    fit = fit_problem(ev, csl) if isinstance(csl, dict) else ("version" if ev.get("version") else ev.get("fit"))
    base["fit"] = fit if fit in ("doi", "version") else ""   # (verify takes any other "fit" for another work's page)
    rec = _dict(ev.get("record"))
    readers = _dict(ev.get("readers"))
    out = []
    for r in READERS:
        carried = _dict(readers.get(r))
        mine: dict = {}
        for detail in carried:
            for key in _CARRIES.get(detail, ()):
                if key in rec:
                    mine[key] = rec[key]
        if not mine:
            continue
        if rec.get("doi"):
            mine["doi"] = rec["doi"]
        out.append({**base, "reader": r, "record": mine})
    return out or [{**base, "reader": "", "record": {"doi": rec["doi"]} if rec.get("doi") else {}}]


# 10. Fetching the DOI's page (only when a caller asks) ------------------------------------------------------------------

_ROBOTS: "weakref.WeakKeyDictionary" = weakref.WeakKeyDictionary()
_ROBOTS_LOCK = threading.Lock()
_FAILED = "failed"        # (a robots.txt that couldn't be read: ask nothing, and read it again soon)
_NEEDS = ("follow", "public", "deadline")


class _Unsupported(Exception):
    pass


def _takes(fn, names=_NEEDS) -> bool:
    """Whether fn names each of names as a parameter of its own (a **kw that might drop them doesn't count:
    fix check of 23 Dec 2026)."""
    try:
        params = inspect.signature(fn).parameters
    except (TypeError, ValueError):
        return False
    named = {k for k, p in params.items() if p.kind in (inspect.Parameter.POSITIONAL_OR_KEYWORD, inspect.Parameter.KEYWORD_ONLY)}
    return set(names) <= named


def client_supported(http) -> bool:
    """Whether a client can fetch a page safely: its get() names follow=, public= and deadline= (labapp's Http
    does), and so does its _fetch() unless it answers from a stand-in. A subclass that overrides either
    without them (archive's service.Http before it is brought up to date), or takes them only as **kw, can't:
    page_answer then says "client-unsupported" and asks nothing (review S7)."""
    if not _takes(getattr(http, "get", None)):
        return False
    if getattr(http, "standin", None) is not None:
        return True
    fetch = getattr(type(http), "_fetch", None)
    return fetch is not None and (fetch is lookup.Http._fetch or _takes(fetch))


def _ask(http, url: str, accept: str, timeout: float, max_bytes: int, deadline: float):
    """One request, never redirected by the client, only to the public web, whole by the deadline."""
    host = (urllib.parse.urlsplit(url).hostname or "").lower()
    try:
        return http.get(f"web:{host}", url, accept=accept, timeout=max(0.1, min(timeout, deadline - time.monotonic())),
                        max_bytes=max_bytes, follow=False, public=True, deadline=deadline)
    except TypeError as exc:
        raise _Unsupported(str(exc)) from exc


def _next_address(current_url: str, where: str) -> str:
    """The address a redirect names, made whole; a step from https down to http asked over https (the same
    address: nothing is sent unencrypted once it was not)."""
    target = urllib.parse.urljoin(current_url, where.strip())
    if urllib.parse.urlsplit(current_url).scheme == "https" and urllib.parse.urlsplit(target).scheme == "http":
        target = "https" + target[len("http"):]
    return target


def _address_problem(url: str) -> str:
    """Why an address is not asked ("" when it is): lookup.url_problem's reasons ("private", "port",
    "credentials"), "redirects" for another scheme."""
    why = lookup.url_problem(url)
    return "redirects" if why == "scheme" else why


def _robots_rules(http, origin: str, timeout: float, deadline: float):
    """A host's robots.txt read: its rules, True (none: not there), or _FAILED (it can't be read: refused,
    the server failed, or it sends the request off the public web; robots.txt's standard reads the first
    two as "ask nothing"). Its redirects are followed here, each address checked like a page's."""
    target = origin + "/robots.txt"
    for hop in range(MAX_HOPS):
        try:
            ans = _ask(http, target, "text/plain", timeout, MAX_ROBOTS, deadline)
        except (lookup.Refused, lookup.TimedOut):
            raise
        except lookup.Unreachable:
            return _FAILED
        except lookup.NotPublic:
            if not hop:
                raise   # (the host itself is off the public web: the page is not asked either, "private")
            return _FAILED
        except lookup.LookupFailed:
            return True   # (404 and other 4xx: no rules)
        if 300 <= ans.status < 400:
            where = (ans.headers.get("location") or "").strip()
            target = _next_address(target, where) if where else ""
            if not target or _address_problem(target):
                return _FAILED
            continue
        if ans.status >= 300:
            return True
        rules = urllib.robotparser.RobotFileParser()
        rules.parse(ans.body.decode("utf-8", "replace").splitlines())
        return rules
    return _FAILED


def robots_allows(http, url: str, *, timeout: float = TIMEOUT, deadline: float | None = None) -> bool:
    """Whether the host's robots.txt lets this app (its User-Agent's name) ask for the address; read once per
    host per Http (ROBOTS_KEPT; one that couldn't be read is asked again after ROBOTS_RETRY)."""
    parts = urllib.parse.urlsplit(url)
    origin = f"{parts.scheme}://{parts.netloc}"
    deadline = time.monotonic() + DEADLINE if deadline is None else deadline
    with _ROBOTS_LOCK:
        try:
            kept = _ROBOTS.setdefault(http, {})
        except TypeError:   # (a client that can't be weakly referenced: robots.txt read every time)
            kept = {}
        hit = kept.get(origin)
    if hit and hit[0] > time.monotonic():
        rules = hit[1]
    else:
        try:
            rules = _robots_rules(http, origin, timeout, deadline)
        except lookup.Refused:
            rules = _FAILED
        with _ROBOTS_LOCK:
            kept[origin] = (time.monotonic() + (ROBOTS_RETRY if rules is _FAILED else ROBOTS_KEPT), rules)
    if rules is _FAILED:
        return False
    if isinstance(rules, bool):
        return rules
    return rules.can_fetch(http.user_agent, url)


def _not_read(source: str, asked: str, quality: str, why: str, how: str, read: str | None) -> dict:
    ev = _empty(source, asked, how, read)
    ev.update(quality=quality, why=why)
    return ev


def _is_html(ans) -> bool:
    kind = ans.content_type
    if kind:
        return kind in ("text/html", "application/xhtml+xml")
    start = ans.body[:1024].lstrip().lower()
    return start.startswith((b"<!doctype html", b"<html", b"<head", b"<meta"))


def _decode(ans) -> str:
    m = re.search(r"charset\s*=\s*[\"']?([\w.:-]+)", ans.headers.get("content-type") or "", re.I)
    if not m:
        m = re.search(rb"<meta[^>]{0,512}charset\s*=\s*[\"']?([\w.:-]+)", ans.body[:4096], re.I)
        name = m.group(1).decode("ascii", "replace") if m else "utf-8"
    else:
        name = m.group(1)
    try:
        return ans.body.decode(name, "replace")
    except LookupError:
        return ans.body.decode("utf-8", "replace")


def page_answer(http, doi: str, *, read: str | None = None, resolver: str = RESOLVER, timeout: float = TIMEOUT,
                deadline: float = DEADLINE, how: str = "fetch") -> dict:
    """The DOI's page, fetched through the resolver (doi.org) and read (read_page), or a page not read with
    why: "no-doi", "client-unsupported" (the client can't fetch safely: client_supported), "private" (an
    address off the public web: this computer, its network, a link-local, multicast or unspecified address,
    checked on the address a name resolves to as well), "credentials" (a name or password in the address),
    "port" (not the scheme's own), "robots" (a host's robots.txt says no, or can't be read), "refused" (401,
    403, 429: the host is then left alone a while), "not-found", "unreachable", "failed", "not-html",
    "redirects" (too many, or one to no address or another scheme), "deadline" (the whole read, every hop and
    every byte, took longer than deadline seconds), "too-big", "error". Each host's robots.txt is read before
    it is asked; redirects are followed here, not by the client, and a step from https down to http is asked
    over https; requests go through http (its pacing per "web:<host>", its User-Agent, no cookies, no
    proxy). Never raises."""
    asked = _doi_of(doi)
    if not asked:
        return _not_read("", "", "unreachable", "no-doi", how, read)
    url = resolver + urllib.parse.quote(asked, safe="/:;()._-")
    if not client_supported(http):
        return _not_read(url, asked, "unreachable", "client-unsupported", how, read)
    end_by = time.monotonic() + deadline
    try:
        for _hop in range(MAX_HOPS + 1):
            if time.monotonic() >= end_by:
                return _not_read(url, asked, "unreachable", "deadline", how, read)
            why = _address_problem(url)
            if why:
                return _not_read(url, asked, "unreachable", why, how, read)
            if not robots_allows(http, url, timeout=timeout, deadline=end_by):
                return _not_read(url, asked, "unreachable", "robots", how, read)
            ans = _ask(http, url, "text/html,application/xhtml+xml", timeout, lookup.MAX_PAGE, end_by)
            if 300 <= ans.status < 400:
                where = (ans.headers.get("location") or "").strip()
                if not where:
                    return _not_read(url, asked, "unreachable", "redirects", how, read)
                url = _next_address(url, where)
                continue
            if not _is_html(ans):
                return _not_read(url, asked, "unreachable", "not-html", how, read)
            ev = read_page(_decode(ans), url, doi=asked, how=how, read=read)
            if ev.get("refresh"):
                url = _next_address(url, ev["refresh"])
                continue
            return ev
        return _not_read(url, asked, "unreachable", "redirects", how, read)
    except _Unsupported:
        return _not_read(url, asked, "unreachable", "client-unsupported", how, read)
    except lookup.NotPublic as exc:
        why = str(exc) if str(exc) in ("private", "port", "credentials") else "private"
        return _not_read(url, asked, "unreachable", why, how, read)
    except lookup.Refused:
        return _not_read(url, asked, "challenge", "refused", how, read)
    except lookup.TimedOut:
        return _not_read(url, asked, "unreachable", "deadline", how, read)
    except lookup.Unreachable:
        return _not_read(url, asked, "unreachable", "unreachable", how, read)
    except lookup.LookupFailed as exc:
        return _not_read(url, asked, "unreachable", "not-found" if str(exc) == "Not found" else "failed", how, read)   # i18n-ignore (the word for a 404)
    except Exception:   # noqa: BLE001 (never an error in the audit: nothing was learned)
        return _not_read(url, asked, "unreachable", "error", how, read)
