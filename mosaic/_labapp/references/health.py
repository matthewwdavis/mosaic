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
from . import preprintrule as rule
from .. import kept as _kept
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
        _kept.replace(tmp, self.path)   # (Windows: tried again while the other process reads it)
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
    """A preprint by its own details: preprintrule.is_preprint (the one rule: a server's DOI or name,
    and nothing that says journal)."""
    return rule.is_preprint(csl or {})


def _crossref_relations(http: Http, doi: str) -> list[str]:
    """The published papers Crossref's record of a preprint names: "is-preprint-of", then a
    "has-version" that is a journal's (eLife's reviewed preprints are deposited so), never
    "has-preprint" (a paper's record names its preprint with it: the other way round)."""
    try:
        msg = lookup.crossref_work(http, doi)
    except (Unreachable, Refused):
        raise
    except LookupFailed:
        return []
    rel = msg.get("relation") or {}
    out = [idmod.norm_doi(r["id"]) for r in rel.get("is-preprint-of") or [] if r.get("id-type") == "doi" and r.get("id")]
    out += [idmod.norm_doi(r["id"]) for r in rel.get("has-version") or []
            if r.get("id-type") == "doi" and r.get("id") and rule.journal_doi(r["id"]) and not rule.same_work(r["id"], doi)]
    # (the work's own DOI before its versions: eLife's 10.7554/eLife.88456 before .88456.3)
    out.sort(key=lambda d: rule.work_doi(d) != d)
    return list(dict.fromkeys(out))


def _candidates(http: Http, csl: dict):
    """The published versions the services name for a preprint, best first: [{"doi", "journal",
    "date", "via"}]. bioRxiv's API for bioRxiv and medRxiv (and Crossref after it when it knows
    none: its answers lag, and a DOI under openRxiv's newer prefix it doesn't read); arXiv's own
    record for arXiv; Crossref's relations for the rest."""
    doi = idmod.norm_doi(csl.get("DOI"))
    aid = arxiv_id(csl)
    out = []
    if rule.server_of_doi(doi) == "bioRxiv" and doi.startswith("10.1101/"):
        for server in ("biorxiv", "medrxiv"):
            try:
                got = http.get("biorxiv", f"{lookup.BIORXIV}/pubs/{server}/{doi}").json()
            except (Unreachable, Refused):
                raise
            except (LookupFailed, ValueError):
                continue
            for rec in (got.get("collection") or []) if isinstance(got, dict) else []:
                if rec.get("published_doi"):
                    out.append({"doi": idmod.norm_doi(rec["published_doi"]), "journal": rec.get("published_journal") or "",
                                "date": rec.get("published_date") or "", "via": "bioRxiv"})
            if out:
                return out
    elif aid and (not doi or doi.startswith("10.48550/")):
        try:
            pub = lookup.arxiv_published_doi(lookup.arxiv_entry(http, aid))
        except (Unreachable, Refused):
            raise
        except LookupFailed:
            pub = None
        return [{"doi": idmod.norm_doi(pub), "journal": "", "date": "", "via": "arXiv"}] if pub else []
    if not doi:
        return out
    return out + [{"doi": d, "journal": "", "date": "", "via": "Crossref"} for d in _crossref_relations(http, doi)]   # i18n-ignore (a service's name)


def check_published(http: Http, pre: dict, found: dict) -> dict | None:
    """A published version found for the preprint `pre` checked against the paper's own record
    (Crossref's: one request): None when it isn't one (preprintrule.not_published_version: the same
    work, a preprint, a correction or erratum, another paper), else `found` with its journal and date
    filled from the record where the service didn't say. A record that can't be had (not found)
    leaves `found` as it is; Unreachable or Refused raise."""
    why = rule.not_published_version(pre, found.get("doi"))
    if why:
        return None
    try:
        msg = lookup.crossref_work(http, found["doi"])
    except (Unreachable, Refused):
        raise
    except LookupFailed:
        return found
    if rule.not_published_version(pre, found["doi"], {**msg, "title": msg.get("title"), "author": msg.get("author")}):
        return None
    out = dict(found)
    if not out.get("journal"):
        out["journal"] = fmt.plain((msg.get("container-title") or [""])[0] if isinstance(msg.get("container-title"), list) else msg.get("container-title"))
    if not out.get("date"):
        for k in ("published", "published-print", "published-online", "issued"):
            parts = ((msg.get(k) or {}).get("date-parts") or [[None]])[0]
            if parts and parts[0]:
                out["date"] = "-".join(f"{p:02d}" if i else str(p) for i, p in enumerate(parts) if p)
                break
    return out


def published_version(http: Http, csl: dict, preprint: bool | None = None) -> dict | None:
    """A preprint's published paper: {"doi", "journal", "date"}, or None. Only a preprint (by
    preprintrule: a paper, a mixed record or anything else is never asked about), and only a paper
    that passes check_published: never the preprint's own work (the same DOI or a version of it),
    another preprint, a correction or erratum, or another paper. bioRxiv's API, arXiv's record or
    Crossref's relations name it (_candidates). A service that can't be reached
    (lookup.Unreachable) or asked to be left alone (lookup.Refused) raises, so the caller doesn't
    take "not asked" for "not published". preprint: what the caller knows (a reference the person
    marked by hand: preprintrule.ref_is_preprint), over what the details say."""
    if not (rule.is_preprint(csl or {}) if preprint is None else preprint):
        return None
    for cand in _candidates(http, csl):
        ok = check_published(http, csl, cand)
        if ok is not None:
            return {k: ok[k] for k in ("doi", "journal", "date")}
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
    mine = rule.kind(csl)
    pre = mine == rule.PREPRINT
    published = mine == rule.PAPER or (mine == rule.OTHER and (csl.get("type") or "article-journal") not in ("article", "posted-content"))   # ("article" with nothing else: either, unsaid)
    for score, rec in hits:
        if score < 0.93 or not rec.get("DOI") or idmod.norm_doi(rec["DOI"]) in skip:
            continue
        theirs = rule.kind(rec)
        if (pre and theirs not in (rule.PREPRINT, rule.MIXED)) or (published and theirs in (rule.PREPRINT, rule.MIXED)):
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
          work: dict | None = None, preprint: bool | None = None) -> list[dict]:
    """A reference's issues, in order: retracted / concern, published (a preprint's published paper),
    doi (one found for a reference without), incomplete. http None (or online False): only what
    needs no network (the kept retraction list, missing details). lookup.Unreachable or Refused
    raise: nothing was learned. preprint: whether the reference is one, when the caller knows
    (preprintrule.ref_is_preprint: the person's word first); else its details say."""
    issues: list[dict] = []
    doi = idmod.norm_doi(csl.get("DOI"))
    rec = retractions.get(doi) if (retractions is not None and doi) else None
    if rec is None and work is not None:
        rec = crossref_retraction(work)
    if rec:
        issues.append({"kind": "retracted" if rec["nature"] == "Retraction" else "concern", **rec})
    if online and http is not None:
        if is_preprint(csl) if preprint is None else preprint:
            pub = published_version(http, csl, preprint=True)
            if pub and pub["doi"] and not rule.same_work(pub["doi"], doi):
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
