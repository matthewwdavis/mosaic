"""Journal abbreviations (CSL "container-title-short": "Proc Natl Acad Sci U S A" for the Proceedings
of the National Academy of Sciences of the United States of America), from the NLM Catalog's list of
journals, kept here gzipped (journal_abbreviations.tsv.gz; public domain, U.S. National Library of
Medicine; tools/build_journal_abbreviations.py makes it again from NLM's J_Entrez.txt, with the day
it was downloaded in its first line). Used by archive (Fill In Journal Abbreviations, and filling the
field when a paper comes in) and open to prose.

    abbreviation(csl)              the journal's abbreviation for a CSL item, or None: its ISSN
                                   (any of them) first, then its journal title normalised
    lookup(title=None, issn=None)  the same from a title and/or ISSN(s)
    journals_of(short)             the journals whose abbreviation a short name is ([] when none)
    fill(csl)                      the abbreviation to put in, or None when the item has one already
                                   (a value the person typed, or Crossref's short title) or none is known
    source()                       the list's first line: where it came from and when
    plausible(short, csl)          whether a short journal name someone gave (Crossref's short title, a
                                   page's citation_journal_abbrev) can be the journal's: not a platform's
                                   journal code ("aos", "cels", "horts"), not lower case throughout, and
                                   its words those of the journal's title shortened, or the NLM's form
    same_journal(a, b)             two journal names (or a name and an abbreviation) for one journal
    is_abbreviation(name)          a name given as a journal's full name that is an abbreviation or a code

Titles are compared normalised: accents and markup taken off, lower case, "&" read as "and", a
leading "The" and anything after " : " or " = " (a subtitle) dropped, every run of other characters
one space. The NLM's place qualifiers ("Science (New York, N.Y.)") are also read without them. A
normalised title several journals share: the one still published (it has an online ISSN), else the
title as written; if that still leaves two abbreviations it is left out (their ISSNs still find
them). An abbreviation typed as the title finds itself.
"""
from __future__ import annotations

import functools
import gzip
import os
import re
import threading
import unicodedata

from . import format as fmt
from .ids import ascii_lower

DATA = os.path.join(os.path.dirname(os.path.abspath(__file__)), "journal_abbreviations.tsv.gz")
_ISSN_RE = re.compile(r"\b(\d{4})-?(\d{3}[\dXx])\b")

_lock = threading.Lock()
_tables: dict | None = None


@functools.lru_cache(maxsize=8192)
def _normal(title: str) -> str:
    """A journal title as it is compared."""
    t = unicodedata.normalize("NFKD", fmt.plain(title) or "").encode("ascii", "ignore").decode().lower()
    t = t.replace("&", " and ")
    t = re.split(r"\s+[:=/]\s+", t)[0]
    t = re.sub(r"[^a-z0-9]+", " ", t).strip()
    return re.sub(r"^the ", "", t)


def normal(title) -> str:
    """A journal title as it is compared."""
    return _normal(title if isinstance(title, str) else str(title or ""))


def issns(value) -> list[str]:
    """ISSNs in a CSL "ISSN" (a string, possibly several, or a list) as 1234-567X."""
    vals = value if isinstance(value, list) else [value]
    out = []
    for v in vals:
        for a, b in _ISSN_RE.findall(str(v or "")):
            x = f"{a}-{b.upper()}"
            if x not in out:
                out.append(x)
    return out


def _pick(cands: list[tuple]) -> str | None:
    """One abbreviation for a normalised title from its candidates (abbreviation, current, exact): the
    journals still published (an online ISSN) first, then the title as written over one found with its
    place qualifier taken off; None when that still leaves two different ones."""
    for keep in (lambda c: c[1] and c[2], lambda c: c[1], lambda c: c[2], lambda c: True):
        got = {c[0] for c in cands if keep(c)}
        if len(got) == 1:
            return got.pop()
        if len(got) > 1:
            return None
    return None


def _load() -> dict:
    global _tables
    with _lock:
        if _tables is not None:
            return _tables
        by_issn: dict[str, str] = {}
        cands: dict[str, list] = {}
        abbrs: dict[str, str] = {}
        owners: dict[str, list] = {}
        own: set[str] = set()
        first = ""
        try:
            with gzip.open(DATA, "rt", encoding="utf-8") as fh:
                for line in fh:
                    if line.startswith("#"):
                        first = first or line[1:].strip()
                        continue
                    parts = line.rstrip("\n").split("\t") + ["", ""]
                    title, abbr = parts[0].strip('"'), parts[1]
                    if not abbr:
                        continue
                    held = []
                    for x in parts[2:4]:
                        for i in issns(x):
                            by_issn.setdefault(i, abbr)
                            held.append(i)
                    owners.setdefault(normal(abbr), []).append({"title": title, "normal": normal(title), "issn": held})
                    current = bool(parts[3].strip())
                    n = normal(title)
                    if n:
                        cands.setdefault(n, []).append((abbr, current, True))
                    # ("Science (New York, N.Y.)": also found as "Science")
                    bare = normal(re.sub(r"\s*\([^()]*\)\s*$", "", title))
                    if bare and bare != n:
                        cands.setdefault(bare, []).append((abbr, current, False))
                    abbrs.setdefault(normal(abbr), abbr)
                    # (an abbreviation that is its title's own main part is the journal's name too:
                    # "Euphytica" of "Euphytica: Netherlands journal of plant breeding")
                    main = normal(re.split(r"\s*[:=]\s*|\s+\(", title)[0])
                    if main and main == normal(abbr):
                        own.add(main)
        except OSError:
            pass
        by_title = {}
        for n, cs in cands.items():
            got = _pick(cs)
            if got:
                by_title[n] = got
        for n, abbr in abbrs.items():   # (an abbreviation as the title: itself, unless it is a journal's title)
            if n and n not in cands:
                by_title[n] = abbr
        _tables = {"issn": by_issn, "title": by_title, "source": first, "titles": set(cands), "abbrs": set(abbrs), "own": own,
                   "owners": owners}
        return _tables


def source() -> str:
    return _load()["source"]


def lookup(title=None, issn=None) -> str | None:
    t = _load()
    for i in issns(issn):
        if i in t["issn"]:
            return t["issn"][i]
    n = normal(title) if title else ""
    return t["title"].get(n) if n else None


def journals_of(short) -> list[dict]:
    """The journals the NLM list gives this abbreviation ("Mol. Biol." and "Mol Biol" alike: full stops,
    spaces and capitals aside): [{"title", "normal", "issn": [...]}], or []."""
    return list(_load()["owners"].get(normal(short), [])) if short else []


def abbreviation(csl: dict) -> str | None:
    csl = csl or {}
    return lookup(csl.get("container-title"), csl.get("ISSN"))


_DOTTED = re.compile(r"(?<![A-Za-z])[A-Z][a-z]{0,5}\.(?=\s|$|[,;:)])")
_CODE = re.compile(r"[a-z][a-z0-9]{1,11}")
# Shortened words full names keep ("U.S. Geological Survey Professional Paper", "Vestnik St. Petersburg
# University", "Mitteilungen der Gesellschaft e.V.", "… Society, Inc."): never a sign of an abbreviation
_KEPT_IN_FULL = re.compile(r"(?<![A-Za-z])(?:U\.\s?S\.(?:\s?A\.)?|U\.\s?K\.|St\.|Ste\.|Mt\.|Ft\.|e\.\s?V\.|Inc\.|Ltd\.|Co\.|Corp\.|Dr\.|"
                           r"Jr\.|Sr\.|D\.\s?C\.|N\.\s?Y\.|No\.)")


def is_abbreviation(name) -> bool:
    """`name`, given as a journal's full name, reads as an abbreviation or a platform's code instead: a
    capitalised word cut short with a full stop ("Proc. R. Soc. B", "Univ. Kansas Sci. Bull."), a
    lower-case code ("aos", "cels"), or the NLM's abbreviation of a journal ("Nat Methods", "Plant
    Dis"). A journal's own title in the NLM's list never is ("Genetics", "Science (New York, N.Y.)")."""
    s = re.sub(r"\s+", " ", fmt.plain(name) or "").strip()
    if not s:
        return False
    t = _load()
    n = normal(s)
    if n in t["titles"] or n in t.get("own", ()):
        return False
    if _CODE.fullmatch(s) or _DOTTED.search(_KEPT_IN_FULL.sub(" ", s)):
        return True
    return n in t["abbrs"]


def fill(csl: dict) -> str | None:
    """The abbreviation to put in an item that has none (never over one it has), or None."""
    csl = csl or {}
    if str(csl.get("container-title-short") or "").strip() or not (csl.get("container-title") or csl.get("ISSN")):
        return None
    return abbreviation(csl)


# Is a short name the journal's? -------------------------------------------------------------------------------

# Words a journal's title has that its abbreviation leaves out (ISO 4 drops them)
_SKIP = {"of", "the", "and", "for", "in", "on", "de", "des", "der", "die", "du", "la", "le", "et", "und", "y", "an", "to",
         "fur", "fuer", "zur", "di", "del", "della"}


def _words(text: str) -> list[str]:
    t = unicodedata.normalize("NFKD", fmt.plain(text) or "").encode("ascii", "ignore").decode().lower().replace("&", " and ")
    return [w for w in re.split(r"[^a-z0-9]+", t) if w and w not in _SKIP]


def _shortens(a: str, w: str) -> bool:
    """`a` a shortened form of the word `w` ("statist" of "statistics", "natl" of "national"): the same
    first letter and the rest of its letters in order."""
    if not a or not w or a[0] != w[0]:
        return False
    i = 0
    for ch in w:
        if i < len(a) and ch == a[i]:
            i += 1
    return i == len(a)


def fits(short, title) -> bool:
    """`short` is `title` shortened, word for word: each of its words a shortened form of the title's
    word in the same place ("Ann. Statist." of "The Annals of Statistics", "Proc. R. Soc. B." of
    "Proceedings of the Royal Society B: Biological Sciences" (a subtitle after ":" left out),
    "F1000Res" of "F1000Research"), or its initials ("PNAS"). No word of the title left over: "Cell" is
    not "Cell Systems". After three words or more, a country's initials may follow ("Proc. Natl. Acad.
    Sci. U.S.A." of the Proceedings of the National Academy of Sciences, as Crossref names it)."""
    head = fmt.plain(title) or ""
    if ":" in head and head.split(":", 1)[0].strip():
        head = head.split(":", 1)[0]
    sw, tw = _words(short), _words(head)
    if not sw or not tw:
        return False
    # (a country the title ends with, "of the United States of America": the short form may give its
    # initials, "USA" or "U.S.A.", or leave it out: "Proc. Natl Acad. Sci. USA", "PNAS")
    country: list[str] = []
    for tail in _COUNTRY_TAILS:
        if len(tw) > len(tail) and tuple(tw[-len(tail):]) == tail:
            country, tw = list(tail), tw[: -len(tail)]
            break
    plain = re.sub(r"[\s.]+", "", fmt.plain(short) or "")
    if len(sw) == 1 and re.fullmatch(r"[A-Z]{2,6}", plain) and len(tw) == len(plain) \
            and "".join(w[0] for w in tw) == plain.lower():
        return True
    # Word for word; a "Series" / "Section" / "Part" word of the title may be left out ("J. R. Stat. Soc.
    # B" of the Journal of the Royal Statistical Society Series B)
    i = j = 0
    while i < len(sw) and j < len(tw):
        if _shortens(sw[i], tw[j]):
            i, j = i + 1, j + 1
        elif tw[j] in _OPTIONAL:
            j += 1
        else:
            return False
    if j < len(tw):
        return False
    rest = sw[i:]
    if not rest:
        return True
    initials = "".join(rest)
    if country and initials == "".join(w[0] for w in country):
        return True
    # (a country's initials after a title that doesn't name it, as one word or letter by letter: "Proc.
    # Natl Acad. Sci. USA" of the Proceedings of the National Academy of Sciences, as Crossref names it)
    if len(tw) >= 3 and initials in {"".join(w[0] for w in tail) for tail in _COUNTRY_TAILS}:
        return True
    return len(tw) >= 3 and all(len(x) == 1 for x in rest)


# Title words a short form may leave out, and countries a title may end with (fits)
_OPTIONAL = {"series", "section", "part"}
_COUNTRY_TAILS = (("united", "states", "america"), ("united", "kingdom"), ("united", "states"))


def _doi_tokens(doi) -> set[str]:
    d = fmt.norm_doi(doi) if doi else ""
    return {t for t in re.split(r"[/.\-_()]+", d.split("/", 1)[1] if "/" in d else "") if t and not t.isdigit()}


def plausible(short, csl: dict | None = None) -> bool:
    """Whether `short` can be the journal's short name for the item `csl` (its journal, ISSN and DOI
    read): False for a platform's journal code (Project Euclid's "aos", Cell Press's "cels", ASHS's
    "horts": lower case throughout, often part of the DOI), for a lower-cased name ("genom. proteom.
    bioinform."), and for a name that is neither the journal's title shortened (fits) nor the NLM's
    abbreviation for it. With no journal title to compare, only the first two are checked."""
    s = re.sub(r"\s+", " ", fmt.plain(short) or "").strip()
    if not s or not any(c.isupper() for c in s):
        return False
    csl = csl or {}
    title = fmt.plain(csl.get("container-title") or "")
    if isinstance(csl.get("container-title"), list):
        title = fmt.plain((csl["container-title"] or [""])[0])
    nlm = abbreviation({"container-title": title, "ISSN": csl.get("ISSN")}) if (title or csl.get("ISSN")) else None
    if nlm and normal(nlm) == normal(s):
        return True
    if title:
        return normal(title) == normal(s) or fits(s, title)
    if nlm:
        return fits(s, nlm) or fits(nlm, s)
    return ascii_lower(s) not in _doi_tokens(csl.get("DOI"))   # (as the DOI's letters are compared: ASCII lower case only)


def same_journal(a, b, issn_a=None, issn_b=None) -> bool:
    """Two names for one journal: the same once normalised, one the other's abbreviation (the NLM's, or
    the title shortened), or an ISSN in common."""
    ia, ib = set(issns(issn_a)), set(issns(issn_b))
    if ia and ib and ia & ib:
        return True
    na, nb = normal(a), normal(b)
    if not na or not nb:
        return False
    if na == nb:
        return True
    la, lb = lookup(a, issn_a), lookup(b, issn_b)
    if (la and normal(la) in (nb, normal(lb or ""))) or (lb and normal(lb) == na):
        return True
    return fits(a, b) or fits(b, a)
