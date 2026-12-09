"""A reference's health: retracted (or under an expression of concern), a preprint since published,
details missing, a DOI missing that can be found. Grew from prose's refcheck.py (the same rules), here
so both apps share it.

    rw = health.Retractions(cache_path)            # the Retraction Watch list, kept small on this device
    issues = health.check(http, csl, rw)           # [{"kind", ...}], empty when all is well
    health.incomplete(csl)                         # the details a citation needs and this one lacks (no network)

Only identifiers and titles leave the computer: a DOI to Crossref, bioRxiv's API or arXiv's; a
title (and first author's family name) to Crossref when a DOI is missing. Retractions come from the
Retraction Watch database, which Crossref publishes (updated each working day): downloaded at most
once a week and read as it arrives; only a small index of retracted DOIs is kept, never the file.
"""
from __future__ import annotations

import csv
import gzip
import io
import json
import os
import re
import time
import urllib.parse

from . import format as fmt
from . import ids as idmod
from . import lookup
from .lookup import Http, LookupFailed, Refused, Unreachable
from .match import arxiv_id, first_family

RETRACTION_WATCH = "https://gitlab.com/crossref/retraction-watch-data/-/raw/main/retraction_watch.csv"
WEEK = 7 * 24 * 3600
# The types whose citations need a DOI, and the details each type's citation needs
CHECKS_DOI = {"article-journal", "paper-conference", "article", "chapter", "report"}
NEEDS = {"article-journal": ("title", "author", "issued", "container-title"),
         "paper-conference": ("title", "author", "issued"),
         "chapter": ("title", "author", "issued", "container-title"),
         "book": ("title", "author|editor", "issued", "publisher"),
         "thesis": ("title", "author", "issued"),
         "report": ("title", "author", "issued"),
         "article": ("title", "author", "issued")}
FIELD_WORDS = {"title": "title", "author": "authors", "author|editor": "authors or editors", "issued": "year",   # i18n-ignore (English: the page translates them (ui-src/health/words.js))
               "container-title": "journal", "publisher": "publisher"}
KINDS = ("retracted", "concern", "published", "doi", "incomplete")


class Retractions:
    """The Retraction Watch list as {doi: {"nature", "date", "notice"}}: a small index kept at `path`
    (gzipped JSON), downloaded again when a week old."""

    def __init__(self, path: str):
        self.path = path
        self._dois: dict | None = None
        self.fetched = 0.0

    def _read(self) -> dict | None:
        try:
            with gzip.open(self.path, "rt", encoding="utf-8") as fh:
                have = json.load(fh)
            self.fetched = float(have.get("fetched") or 0)
            return have.get("dois") or {}
        except (OSError, ValueError):
            return None

    def dois(self, http: Http | None = None, force: bool = False, progress=None) -> dict:
        """The index; with http, downloaded again when missing or a week old (the old one kept when
        it can't be)."""
        if self._dois is None:
            self._dois = self._read()
        fresh = self._dois is not None and time.time() - self.fetched < WEEK
        if http is None or (fresh and not force):
            return self._dois or {}
        try:
            dois = self._download(http, progress)
        except LookupFailed:
            return self._dois or {}
        os.makedirs(os.path.dirname(self.path) or ".", exist_ok=True)
        tmp = f"{self.path}.{os.getpid()}.tmp"
        with gzip.open(tmp, "wt", encoding="utf-8") as fh:
            json.dump({"fetched": time.time(), "dois": dois}, fh)
        os.replace(tmp, self.path)
        self._dois, self.fetched = dois, time.time()
        return dois

    @staticmethod
    def _download(http: Http, progress=None) -> dict:
        ans = http.get("retractionwatch", RETRACTION_WATCH, accept="text/csv", timeout=120)
        return parse_retractions(ans.body.decode("utf-8", "replace"))

    def get(self, doi: str) -> dict | None:
        return (self._dois or {}).get(idmod.norm_doi(doi)) if doi else None


def parse_retractions(text: str) -> dict:
    """The Retraction Watch CSV read into {original DOI: {"nature", "date" (ISO), "notice" (its DOI)}};
    a retraction wins over an expression of concern for the same paper; corrections are left out."""
    dois: dict = {}
    for row in csv.DictReader(io.StringIO(text)):
        nature = (row.get("RetractionNature") or "").strip()
        if nature not in ("Retraction", "Expression of concern"):   # i18n-ignore (Retraction Watch's words: data)
            continue
        doi = idmod.norm_doi(row.get("OriginalPaperDOI"))
        if not doi or doi in ("unavailable", "0"):
            continue
        date = (row.get("RetractionDate") or "").split(" ")[0]
        us = re.fullmatch(r"(\d{1,2})/(\d{1,2})/(\d{4})", date)   # (the list's month/day/year)
        if us:
            date = f"{us.group(3)}-{int(us.group(1)):02d}-{int(us.group(2)):02d}"
        if doi in dois and dois[doi]["nature"] == "Retraction":
            continue
        dois[doi] = {"nature": nature, "date": date, "notice": idmod.norm_doi(row.get("RetractionDOI"))}
    return dois


def crossref_retraction(work: dict) -> dict | None:
    """A retraction or expression of concern Crossref's record of a paper names (its "updated-by"),
    as {"nature", "date", "notice"}, or None."""
    for u in work.get("updated-by") or []:
        kind = str(u.get("type") or "").lower().replace("_", "-")
        if kind in ("retraction", "expression-of-concern", "withdrawal", "removal"):
            parts = ((u.get("updated") or {}).get("date-parts") or [[None]])[0]
            date = "-".join(f"{p:02d}" if i else str(p) for i, p in enumerate(parts) if p) if parts and parts[0] else ""
            return {"nature": "Expression of concern" if kind == "expression-of-concern" else "Retraction", "date": date,   # i18n-ignore (the same words as data)
                    "notice": idmod.norm_doi(u.get("DOI"))}
    return None


def is_preprint(csl: dict) -> bool:
    """A preprint (bioRxiv, medRxiv, arXiv, Research Square, SSRN, Preprints.org…)."""
    doi = idmod.norm_doi(csl.get("DOI"))
    where = f"{csl.get('container-title', '')} {csl.get('publisher', '')}".lower()
    return (csl.get("type") in ("posted-content",) or doi.startswith(("10.1101/", "10.48550/", "10.21203/rs.", "10.2139/ssrn", "10.20944/preprints"))
            or bool(arxiv_id(csl)) or any(w in where for w in ("biorxiv", "medrxiv", "arxiv", "research square", "preprints", "ssrn")))


def published_version(http: Http, csl: dict) -> dict | None:
    """A preprint's published paper: {"doi", "journal", "date"}, or None. bioRxiv's API for bioRxiv
    and medRxiv; arXiv's own record for arXiv; Crossref's "is-preprint-of" for the rest. A service
    that can't be reached (lookup.Unreachable) or asked to be left alone (lookup.Refused) raises, so
    the caller doesn't take "not asked" for "not published"."""
    doi = idmod.norm_doi(csl.get("DOI"))
    aid = arxiv_id(csl)
    if doi.startswith("10.1101/"):
        for server in ("biorxiv", "medrxiv"):
            try:
                got = http.get("biorxiv", f"{lookup.BIORXIV}/pubs/{server}/{doi}").json()
            except (Unreachable, Refused):
                raise
            except (LookupFailed, ValueError):
                continue
            for rec in got.get("collection") or []:
                if rec.get("published_doi"):
                    return {"doi": idmod.norm_doi(rec["published_doi"]), "journal": rec.get("published_journal") or "",
                            "date": rec.get("published_date") or ""}
        return None
    if aid:
        try:
            pub = lookup.arxiv_published_doi(lookup.arxiv_entry(http, aid))
        except (Unreachable, Refused):
            raise
        except LookupFailed:
            return None
        return {"doi": pub, "journal": "", "date": ""} if pub and not pub.startswith("10.48550/") else None
    if not doi:
        return None
    try:
        msg = lookup.crossref_work(http, doi)
    except (Unreachable, Refused):
        raise
    except LookupFailed:
        return None
    for rel in (msg.get("relation") or {}).get("is-preprint-of") or []:
        if rel.get("id-type") == "doi" and rel.get("id"):
            return {"doi": idmod.norm_doi(rel["id"]), "journal": "", "date": ""}
    return None


def find_doi(http: Http, csl: dict, skip=(), record: bool = False) -> dict | None:
    """A DOI for a reference that has none, by its title (Crossref): {"doi", "title", "score",
    "strict"} when a record's title is the same but for small differences (0.93), its year within
    one and its first author the same (when both say), and the same kind of work: a preprint's
    record for a preprint, a journal's (or a book's, a meeting's) for a journal article (a preprint
    and its published paper often share title, authors and year; one's DOI never goes on the
    other). "strict" is True when both say: the year and
    the first author's family name are on the reference and on the record and agree, so the DOI may
    be put in without asking; otherwise it is only to be offered. skip: DOIs not to offer (one the
    person said was not this paper). record: the record itself too ("record", CSL-JSON), to fill in
    what the reference lacks without asking Crossref again. Only the title and the first author's
    family name are sent. Unreachable or Refused raise, as for published_version."""
    title = lookup._strip_tags(csl.get("title") or "")
    if len(title) < 12:
        return None
    try:
        hits = lookup.search_title(http, title, family=first_family(csl))
    except (Unreachable, Refused):
        raise
    except LookupFailed:
        return None
    year, fam = fmt.year_of(csl), first_family(csl)
    skip = {idmod.norm_doi(d) for d in skip or ()}
    pre = is_preprint(csl)
    published = not pre and (csl.get("type") or "article-journal") != "article"   # ("article": either, unsaid)
    for score, rec in hits:
        if score < 0.93 or not rec.get("DOI") or idmod.norm_doi(rec["DOI"]) in skip:
            continue
        if (pre and not is_preprint(rec)) or (published and is_preprint(rec)):
            continue
        ry, rfam = fmt.year_of(rec), first_family(rec)
        if year and ry and abs(year - ry) > 1:
            continue
        if fam and rfam and rfam != fam:
            continue
        out = {"doi": rec["DOI"], "title": rec.get("title", ""), "score": score,
               "strict": bool(year and ry and fam and rfam)}
        if record:
            out["record"] = rec
        return out
    return None


def incomplete(csl: dict) -> list[str]:
    """The details this reference's citation needs and lacks, in words ("year", "journal")."""
    kind = (csl or {}).get("type") or "article-journal"
    out = []
    for need in NEEDS.get(kind, ("title",)):
        have = any((csl or {}).get(k) for k in need.split("|"))
        if need == "issued" and have:
            have = bool(fmt.year_of(csl))
        if need == "title" and have:
            have = str(csl.get("title")).strip().lower() not in ("untitled", "")
        if not have:
            out.append(FIELD_WORDS.get(need, need))
    return out


def check(http: Http | None, csl: dict, retractions: Retractions | None = None, online: bool = True,
          work: dict | None = None) -> list[dict]:
    """A reference's issues, in order: retracted / concern, published (a preprint's published paper),
    doi (one found for a reference without), incomplete. http None (or online False): only what
    needs no network (the kept retraction list, missing details). lookup.Unreachable or Refused
    raise: nothing was learned."""
    issues: list[dict] = []
    doi = idmod.norm_doi(csl.get("DOI"))
    rec = retractions.get(doi) if (retractions is not None and doi) else None
    if rec is None and work is not None:
        rec = crossref_retraction(work)
    if rec:
        issues.append({"kind": "retracted" if rec["nature"] == "Retraction" else "concern", **rec})
    if online and http is not None:
        if is_preprint(csl):
            pub = published_version(http, csl)
            if pub and pub["doi"] and pub["doi"] != doi:
                issues.append({"kind": "published", **pub})
        elif not doi and (csl.get("type") or "article-journal") in CHECKS_DOI:
            found = find_doi(http, csl)
            if found:
                issues.append({"kind": "doi", **found})
    missing = incomplete(csl)
    if missing:
        issues.append({"kind": "incomplete", "missing": missing, "fixable": bool(doi or arxiv_id(csl) or csl.get("PMID"))})
    return issues


def fill_missing(have: dict, fresh: dict) -> dict:
    """The fields `fresh` (a looked-up record) has and `have` lacks: what "Fill In" adds (nothing
    already there is changed)."""
    return {k: v for k, v in (fresh or {}).items() if k not in have or have.get(k) in (None, "", [], {})}


def doi_url(doi: str) -> str:
    return f"https://doi.org/{urllib.parse.quote(idmod.norm_doi(doi), safe='/:;()')}"
