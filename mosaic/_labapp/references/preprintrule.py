"""Is it a preprint? The one rule both apps use (archive's preprint checks, its list's mark and the
search word is:preprint, the matcher that keeps a preprint and its paper apart, prose's notice and
its Check References), and whether a published version found for a preprint really is one.

A reference is read by its own details, every sign counted:

  a preprint's signs   a preprint server's DOI (bioRxiv and medRxiv's 10.1101/<date or number> and
                       10.64898/<date>, arXiv's 10.48550, Research Square's 10.21203/rs., SSRN,
                       Preprints.org, OSF and the *rXiv family…); a server named as its journal or
                       publisher (bioRxiv, medRxiv, arXiv, openRxiv, Research Square, Protocol
                       Exchange…); Crossref's own type "posted-content"; an arXiv number
  a journal's signs    a journal's own DOI where one looks like a server's (Cold Spring Harbor's
                       journals are 10.1101/<letters>: Genome Research gr., Genes & Development gad.;
                       eLife 10.7554, its reviewed preprints included; F1000Research, Wellcome and
                       Gates Open Research 10.12688; PeerJ 10.7717); a journal named that isn't a
                       server; a volume or issue; pages that aren't a server's number
                       ("2025.06.15.659769", or the DOI's own number); a journal-article's DOI that
                       isn't a server's

  "preprint"  a preprint's signs and no journal's
  "paper"     a journal's signs and no preprint's
  "mixed"     both: a record made of a preprint and its paper (an import that took one for the
              other, a merge). Not a preprint: nothing is said about it by itself; archive lists
              such records for the person to settle.
  "other"     neither (software, data, a web page, a book…)

What is NOT a sign by itself: CSL's type "article" (BibTeX's @misc and Crossref's "other" come in
as it too, so R packages and Zenodo records have it), a bioRxiv address alone (a published paper's
PDF is often found there), the publisher alone ("Cold Spring Harbor Laboratory" publishes Genome
Research and was bioRxiv's publisher too).

The person's own word wins: a reference marked by hand ("health": {"kind": {"is": "preprint" |
"paper", "by": "hand", "when"}}) is what they said (ref_kind).

A published version found for a preprint is not one (not_published_version) when it is the same
work (the same DOI, or one of its versions: eLife's 10.7554/eLife.N and .N.v, F1000's), a preprint
itself, a correction, erratum, retraction or comment, or plainly another paper (neither its first
author nor its title the preprint's).
"""
from __future__ import annotations

import difflib
import re
import unicodedata

from . import format as fmt
from .ids import ascii_lower

PREPRINT = "preprint"
PAPER = "paper"
MIXED = "mixed"
OTHER = "other"

# A preprint server's DOI: (pattern on the DOI as compared, the server's name)
SERVER_DOIS = (
    (re.compile(r"^10\.1101/(?:\d{4}\.\d{2}\.\d{2}\.\d+|\d{5,7})(?:v\d+)?$"), "bioRxiv"),   # (bioRxiv and medRxiv)
    (re.compile(r"^10\.64898/\d{4}\.\d{2}\.\d{2}\.\d+(?:v\d+)?$"), "bioRxiv"),             # (openRxiv's newer prefix)
    (re.compile(r"^10\.48550/arxiv\."), "arXiv"),
    (re.compile(r"^10\.21203/rs\."), "Research Square"),   # i18n-ignore (a server's name)
    (re.compile(r"^10\.2139/ssrn\."), "SSRN"),
    (re.compile(r"^10\.20944/preprints"), "Preprints.org"),
    (re.compile(r"^10\.31219/osf\.io/"), "OSF Preprints"),   # i18n-ignore (a server's name)
    (re.compile(r"^10\.31234/osf\.io/"), "PsyArXiv"),
    (re.compile(r"^10\.31235/osf\.io/"), "SocArXiv"),
    (re.compile(r"^10\.31223/"), "EarthArXiv"),
    (re.compile(r"^10\.32942/"), "EcoEvoRxiv"),
    (re.compile(r"^10\.31224/"), "engrXiv"),
    (re.compile(r"^10\.35542/osf\.io/"), "EdArXiv"),
    (re.compile(r"^10\.26434/chemrxiv"), "ChemRxiv"),
    (re.compile(r"^10\.36227/techrxiv"), "TechRxiv"),
    (re.compile(r"^10\.22541/au\."), "Authorea"),
    (re.compile(r"^10\.1002/essoar\."), "ESS Open Archive"),   # i18n-ignore (a server's name)
    (re.compile(r"^10\.7287/peerj\.preprints\."), "PeerJ Preprints"),   # i18n-ignore (a server's name)
    (re.compile(r"^10\.3762/bxiv\."), "Beilstein Archives"),   # i18n-ignore (a server's name)
    (re.compile(r"^10\.1590/scielopreprints\."), "SciELO Preprints"),   # i18n-ignore (a server's name)
    (re.compile(r"^10\.2196/preprints\."), "JMIR Preprints"),   # i18n-ignore (a server's name)
)
# Journals whose DOIs look like a server's, or that publish reviewed preprints: never a preprint by DOI
JOURNAL_DOIS = (
    re.compile(r"^10\.1101/[a-z]"),          # Cold Spring Harbor's journals (gr. gad. lm. rna. cshperspect. pdb. mcs. sqb.)
    re.compile(r"^10\.7554/elife\."),        # eLife, its reviewed preprints included
    re.compile(r"^10\.12688/"),              # F1000Research, Wellcome / Gates Open Research…
    re.compile(r"^10\.7717/peerj"),          # PeerJ's journals
    re.compile(r"^10\.7287/peerj\.\d+v\d+/reviews"),   # (PeerJ's published peer reviews)
)
# A server named as the journal or publisher (whole words)
SERVER_WORDS = re.compile(
    r"\b(?:[a-z]*rxiv|research\s+square|ssrn|social\s+science\s+research\s+network|preprints\.org|osf\s+preprints|"
    r"protocol\s+exchange|authorea|ess\s+open\s+archive|peerj\s+preprints|beilstein\s+archives|scielo\s+preprints|"
    r"jmir\s+preprints)\b", re.I)
# The preprint servers by name (the one list: a server's name as a field may hold it -> as it is written)
SERVER_NAMES = {"biorxiv": "bioRxiv", "medrxiv": "medRxiv", "arxiv": "arXiv", "chemrxiv": "ChemRxiv", "psyarxiv": "PsyArXiv",
                "socarxiv": "SocArXiv", "eartharxiv": "EarthArXiv", "ecoevorxiv": "EcoEvoRxiv", "engrxiv": "engrXiv",
                "techrxiv": "TechRxiv", "edarxiv": "EdArXiv", "ssrn": "SSRN",
                "social science research network": "SSRN", "preprints.org": "Preprints.org", "research square": "Research Square",   # i18n-ignore (a server's name)
                "protocol exchange": "Protocol Exchange", "authorea": "Authorea", "ess open archive": "ESS Open Archive",   # i18n-ignore (servers' names)
                "peerj preprints": "PeerJ Preprints", "beilstein archives": "Beilstein Archives", "scielo preprints": "SciELO Preprints",   # i18n-ignore (servers' names)
                "jmir preprints": "JMIR Preprints", "osf preprints": "OSF Preprints"}   # i18n-ignore (servers' names)
# Who runs servers, or deposits their DOIs as the registry's member, without being a server: named as a
# journal or publisher, a sign of a preprint (server_named reads it as the server it runs), never the
# server's name as a reference prints it (server_printed). openRxiv runs both bioRxiv and medRxiv, which
# share their DOI prefixes (review M3, 23 Dec 2026)
OPERATORS = {"openrxiv": "bioRxiv"}
# The servers that share DOI prefixes (10.1101/<date or number>, 10.64898/): the DOI alone can't say which
SHARED_PREFIX_SERVERS = ("bioRxiv", "medRxiv")
# A preprint server's address (a sign only when nothing says journal: a paper's PDF is often found there)
SERVER_HOSTS = re.compile(r"^https?://(?:www\.)?(?:[a-z]*rxiv\.org|researchsquare\.com|ssrn\.com|papers\.ssrn\.com|preprints\.org|"
                          r"osf\.io/preprints|authorea\.com|essopenarchive\.org)(?:/|$)", re.I)
# Pages a server gives (bioRxiv's number, as Zotero keeps it in "pages": "2025.06. 15.659769"; an arXiv number)
SERVER_PAGES = re.compile(r"^(?:\d{4}\.\d{2}\.\s?\d{2}\.\d+|\d{4}\.\d{4,5}(?:v\d+)?)$")
# The kinds of work a journal's DOI marks as a paper (a Zenodo record's DOI says nothing either way)
JOURNAL_TYPES = ("article-journal", "paper-conference", "chapter", "article-magazine", "review")
# A record that is a notice about another paper, not a paper
NOTICE_TITLE = re.compile(r"^\s*(?:(?:author|publisher)\s+)?(?:correction|erratum|errata|corrigendum|corrigenda|retraction(?:\s+note)?|"
                          r"retracted|withdrawal|expression\s+of\s+concern|comment\s+on|reply\s+to|response\s+to|addendum)\b", re.I)
NOTICE_TYPES = ("correction", "erratum", "corrigendum", "retraction", "withdrawal", "expression_of_concern", "expression-of-concern",
                "removal", "addendum", "clarification")


def _plain(s) -> str:
    return re.sub(r"\s+", " ", fmt.plain(s if not isinstance(s, list) else (s[0] if s else ""))).strip()


def _fold(s: str) -> str:
    s = unicodedata.normalize("NFKD", str(s or "")).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", " ", s).strip()


def server_of_doi(doi) -> str:
    """The server's name for a preprint server's DOI ("bioRxiv", "arXiv"…), else ""."""
    d = fmt.norm_doi(doi)
    if not d or any(p.match(d) for p in JOURNAL_DOIS):
        return ""
    return next((name for pat, name in SERVER_DOIS if pat.match(d)), "")


def journal_doi(doi) -> bool:
    """A journal's DOI that could be taken for a server's (Cold Spring Harbor's 10.1101/<letters>, eLife,
    F1000Research and its family, PeerJ)."""
    d = fmt.norm_doi(doi)
    return bool(d) and any(p.match(d) for p in JOURNAL_DOIS)


def server_named(text) -> str:
    """The preprint server a journal or publisher field names ("bioRxiv", "Research Square"…), else ""."""
    t = _plain(text)
    if not t:
        return ""
    if t.strip(" .").lower() in ("preprint", "preprints"):
        return "Preprints.org" if t.strip(" .").lower() == "preprints" else "preprint"
    m = SERVER_WORDS.search(t)
    if not m:
        return ""
    w = re.sub(r"\s+", " ", m.group(0).lower())
    return SERVER_NAMES.get(w) or OPERATORS.get(w) or m.group(0)


def server_printed(text) -> str:
    """The preprint server a journal or publisher field names as a reference prints it: a server's own
    name (SERVER_NAMES, or another "…rXiv"), else "". The organisation that runs a server ("openRxiv":
    OPERATORS) and the word "preprint" alone name no server (review M3, 23 Dec 2026)."""
    t = _plain(text)
    if not t:
        return ""
    if t.strip(" .").lower() == "preprints":
        return "Preprints.org"
    for m in SERVER_WORDS.finditer(t):
        w = re.sub(r"\s+", " ", m.group(0).lower())
        if w in OPERATORS:
            continue
        return SERVER_NAMES.get(w) or m.group(0)
    return ""


def shared_prefix(doi) -> bool:
    """A DOI of the prefixes bioRxiv and medRxiv share (SHARED_PREFIX_SERVERS): the DOI alone can't say
    which server it is on."""
    d = fmt.norm_doi(doi)
    return server_of_doi(d) == "bioRxiv" and bool(re.match(r"^10\.(?:1101|64898)/", d))


def _server_pages(page: str, doi: str) -> bool:
    p = str(page or "").strip()
    if not p:
        return False
    if SERVER_PAGES.match(p):
        return True
    tail = doi.split("/", 1)[1] if "/" in doi else ""
    return bool(tail) and ascii_lower(re.sub(r"\s+", "", p)) == ascii_lower(tail)   # (ASCII only: a Kelvin sign is no "k")


def explain(csl: dict) -> dict:
    """{"kind": "preprint" | "paper" | "mixed" | "other", "preprint": [its preprint signs], "paper":
    [its journal signs], "server": the server's name when it names one}. The signs are words for a
    reader of the code and the tests: "doi", "server", "posted-content", "arxiv"; "journal-doi",
    "journal", "volume", "pages", "doi"."""
    from .match import arxiv_id   # (match.py uses this module: imported here, not at the top)
    csl = csl or {}
    doi = fmt.norm_doi(csl.get("DOI"))
    kind_of = str(csl.get("type") or "").strip().lower()
    container = _plain(csl.get("container-title"))
    pre, paper, weak = [], [], []
    server = server_of_doi(doi)
    if server:
        pre.append("doi")
    named = server_named(container) or server_named(csl.get("publisher")) or server_named(csl.get("collection-title"))
    if named:
        pre.append("server")
        # (bioRxiv and medRxiv share a DOI prefix: the journal field says which)
        server = named if (not server or (server == "bioRxiv" and named == "medRxiv")) and named != "preprint" else (server or named)
    if (kind_of == "posted-content" or str(csl.get("subtype") or "").lower() == "preprint" or str(csl.get("genre") or "").strip().lower() in ("preprint", "posted content")) \
            and not journal_doi(doi):   # (eLife deposits its reviewed preprints as posted-content: its DOI says journal)
        pre.append("posted-content")
    aid = arxiv_id({k: csl.get(k) for k in ("arxiv", "number", "DOI")})
    if aid and not (doi and not doi.startswith("10.48550/")):
        pre.append("arxiv")
        server = server or "arXiv"
    if not pre and (SERVER_HOSTS.match(str(csl.get("URL") or "")) or arxiv_id({"URL": csl.get("URL")})):
        weak.append("url")
    # A journal's signs
    if journal_doi(doi):
        paper.append("journal-doi")
    elif doi and not server and kind_of in JOURNAL_TYPES:
        paper.append("doi")
    # (a journal named: not on CSL's "article", which Crossref's posted-content and "other" become,
    # their container a server's group or a repository; nor on a web page, software or data)
    if container and not server_named(container) and kind_of not in ("article", "posted-content", "webpage", "post-weblog", "software", "dataset"):
        paper.append("journal")
    if str(csl.get("volume") or "").strip() or str(csl.get("issue") or "").strip():
        paper.append("volume")
    page = csl.get("page") or csl.get("article-number")
    if page and not _server_pages(page, doi) and (paper or kind_of in JOURNAL_TYPES):
        paper.append("pages")
    if weak and not paper:
        # (a server's address counts only when nothing says journal: a paper's PDF is often found there)
        pre += weak
        server = server or ("arXiv" if arxiv_id({"URL": csl.get("URL")}) else server_named(str(csl.get("URL") or "").split("/")[2] if "//" in str(csl.get("URL") or "") else ""))
    if pre and paper:
        kind = MIXED
    elif pre:
        kind = PREPRINT
    elif paper:
        kind = PAPER
    else:
        kind = OTHER
    return {"kind": kind, "preprint": pre, "paper": paper, "weak": weak, "server": server if pre else ""}


def kind(csl: dict) -> str:
    """"preprint", "paper", "mixed" or "other": the reference by its own details (the module's notes)."""
    return explain(csl)["kind"]


def is_preprint(csl: dict) -> bool:
    """A preprint by its own details (a mixed record is not: see the module's notes)."""
    return kind(csl) == PREPRINT


def hand_kind(ref: dict | None) -> str:
    """What the person said this reference is ("preprint" or "paper", set by hand), else ""."""
    k = (((ref or {}).get("health") or {}).get("kind") or {})
    return k.get("is") if isinstance(k, dict) and k.get("is") in (PREPRINT, PAPER) else ""


def ref_kind(ref: dict | None) -> str:
    """A reference's kind: what the person said by hand, else what its details say (kind)."""
    return hand_kind(ref) or kind((ref or {}).get("csl") or {})


def ref_is_preprint(ref: dict | None) -> bool:
    return ref_kind(ref) == PREPRINT


def hand_marks(library) -> dict:
    """{ref id: "preprint" | "paper"} for a library's references marked by hand (outside the Trash),
    from the matcher kept on the library (match.matcher_for: no second read of every file)."""
    from .match import matcher_for
    return dict(matcher_for(library).hand)


def row_maybe(type_: str, doi: str, journal: str) -> bool:
    """Whether a list row (type, DOI, journal or publisher) may be a preprint: a quick first look before
    the reference itself is read (never says no to one that is)."""
    t = str(type_ or "").lower()
    return t in ("posted-content", "article") or bool(server_of_doi(doi)) or bool(server_named(journal)) \
        or fmt.norm_doi(doi).startswith(("10.1101/", "10.64898/", "10.48550/"))


# Two DOIs of one work -----------------------------------------------------------------------------------

_VERSIONED = (
    re.compile(r"^(10\.7554/elife\.\d+)(?:\.\d+)?$"),             # eLife: the paper, and each version of it
    re.compile(r"^(10\.12688/[a-z0-9]+?(?:research|openres)\.\d+)(?:\.\d+)?$"),   # F1000Research and its family
    re.compile(r"^(10\.1101/(?:\d{4}\.\d{2}\.\d{2}\.\d+|\d{5,7}))(?:v\d+)?$"),   # a bioRxiv DOI with a version
    re.compile(r"^(10\.64898/\d{4}\.\d{2}\.\d{2}\.\d+)(?:v\d+)?$"),
    re.compile(r"^(10\.21203/rs\.\d+\.[a-z0-9\-]+)(?:/v\d+)?$"),   # Research Square's versions
)


def work_doi(doi) -> str:
    """A DOI without the version part a few publishers give each version (eLife's .2, F1000's .1,
    Research Square's /v1): what versions of one work share."""
    d = fmt.norm_doi(doi)
    for pat in _VERSIONED:
        m = pat.match(d)
        if m:
            return m.group(1)
    return d


def same_work(a, b) -> bool:
    """Two DOIs of the same work: the same DOI, or two versions of it."""
    x, y = work_doi(a), work_doi(b)
    return bool(x) and x == y


# A published version found for a preprint ----------------------------------------------------------------

def _first_family(people) -> str:
    p = (people or [{}])[0] if isinstance(people, list) and people else {}
    name = str((p or {}).get("family") or (p or {}).get("literal") or "")
    return re.sub(r"[^a-z]", "", unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode().lower())


def _families(people) -> set:
    out = set()
    for p in people if isinstance(people, list) else []:
        if isinstance(p, dict):
            n = re.sub(r"[^a-z]", "", unicodedata.normalize("NFKD", str(p.get("family") or p.get("literal") or ""))
                       .encode("ascii", "ignore").decode().lower())
            if n:
                out.add(n)
    return out


def is_notice(record: dict | None) -> bool:
    """A record that is a notice about another paper (a correction, erratum, retraction, comment), by
    Crossref's own words (its type, "update-to") or its title."""
    r = record or {}
    if str(r.get("type") or "").lower() in NOTICE_TYPES:
        return True
    if any(str((u or {}).get("type") or "").lower().replace("-", "_") in [t.replace("-", "_") for t in NOTICE_TYPES]
           for u in r.get("update-to") or [] if isinstance(u, dict)):
        return True
    return bool(NOTICE_TITLE.match(_plain(r.get("title"))))


def not_published_version(pre: dict, found_doi: str, record: dict | None = None) -> str:
    """Why `found_doi` (with its record, when it was looked up: Crossref's or CSL) isn't the published
    version of the preprint `pre` (its CSL), or "" when nothing says it isn't:
      "none"      no DOI found
      "same"      the same work: the preprint's own DOI, or a version of it
      "preprint"  a preprint server's DOI (another preprint, not a published paper)
      "notice"    a correction, erratum, retraction or comment, not the paper
      "other"     another paper: neither its first author nor its title is the preprint's
    """
    pre = pre or {}
    d = fmt.norm_doi(found_doi)
    if not d:
        return "none"
    if same_work(d, pre.get("DOI")):
        return "same"
    if server_of_doi(d):
        return "preprint"
    if record:
        if is_notice(record):
            return "notice"
        rec_doi = fmt.norm_doi(record.get("DOI"))
        if rec_doi and rec_doi != d and not same_work(rec_doi, d):
            return "other"
        mine, theirs = _first_family(pre.get("author")), _families(record.get("author"))
        t1, t2 = _fold(_plain(pre.get("title"))), _fold(_plain(record.get("title")))
        close = bool(t1 and t2) and difflib.SequenceMatcher(None, t1, t2).ratio() >= 0.6
        if mine and theirs and mine not in theirs and t1 and t2 and not close:
            return "other"
    return ""
