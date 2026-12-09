"""Journal abbreviations (CSL "container-title-short": "Proc Natl Acad Sci U S A" for the Proceedings
of the National Academy of Sciences of the United States of America), from the NLM Catalog's list of
journals, kept here gzipped (journal_abbreviations.tsv.gz; public domain, U.S. National Library of
Medicine; tools/build_journal_abbreviations.py makes it again from NLM's J_Entrez.txt, with the day
it was downloaded in its first line). Used by archive (Fill In Journal Abbreviations, and filling the
field when a paper comes in) and open to prose.

    abbreviation(csl)              the journal's abbreviation for a CSL item, or None: its ISSN
                                   (any of them) first, then its journal title normalised
    lookup(title=None, issn=None)  the same from a title and/or ISSN(s)
    fill(csl)                      the abbreviation to put in, or None when the item has one already
                                   (a value the person typed, or Crossref's short title) or none is known
    source()                       the list's first line: where it came from and when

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
                    for x in parts[2:4]:
                        for i in issns(x):
                            by_issn.setdefault(i, abbr)
                    current = bool(parts[3].strip())
                    n = normal(title)
                    if n:
                        cands.setdefault(n, []).append((abbr, current, True))
                    # ("Science (New York, N.Y.)": also found as "Science")
                    bare = normal(re.sub(r"\s*\([^()]*\)\s*$", "", title))
                    if bare and bare != n:
                        cands.setdefault(bare, []).append((abbr, current, False))
                    abbrs.setdefault(normal(abbr), abbr)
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
        _tables = {"issn": by_issn, "title": by_title, "source": first}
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


def abbreviation(csl: dict) -> str | None:
    csl = csl or {}
    return lookup(csl.get("container-title"), csl.get("ISSN"))


def fill(csl: dict) -> str | None:
    """The abbreviation to put in an item that has none (never over one it has), or None."""
    csl = csl or {}
    if str(csl.get("container-title-short") or "").strip() or not (csl.get("container-title") or csl.get("ISSN")):
        return None
    return abbreviation(csl)
