"""Is this paper in the library already? The one matcher both apps use: prose, opening a document a
co-author sent back (matched by what the paper is, not by its key), archive's duplicates
list, and the importers.

    ref, how = match.find(library, csl)      # how: "id" | "doi" | "pmid" | "pmcid" | "arxiv" | "title" | "close" | None

In this order:
  id     the archive reference id the entry came from (csl["_archive"]["id"], when its "library" is
         this library's id or not given)
  doi    the same DOI (lower case, doi.org taken off)
  pmid, pmcid, arxiv   the same PubMed, PubMed Central or arXiv id (arXiv from the item's "arxiv",
         an "arXiv:" number, an arxiv.org address or a 10.48550/arXiv DOI; version left off)
  title  the same title (keys.normal_title), year and first author's family name
  close  nearly the same title (difflib ratio >= 0.93, the same numbers in it), the year within
         one, the same first author's family name: shown to the person for confirmation, never taken on its own
Two different DOIs are never the same paper by title (a preprint and its article: reference health
links those). References in the Trash aren't matched. A preprint folded into its published paper
(preprints.py) is found as that paper, by its old id, DOI or arXiv id.
"""
from __future__ import annotations

import difflib
import re
import time
import unicodedata

from . import format as fmt
from .keys import normal_title

CLOSE = 0.93


def norm_doi(doi) -> str:
    d = str(doi or "").strip()
    d = re.sub(r"^(?:https?://(?:dx\.)?doi\.org/|doi:\s*)", "", d, flags=re.I)
    return d.rstrip(".,;)").strip().lower()


def arxiv_id(csl: dict) -> str:
    """The arXiv id an item names (without its version), or ""."""
    csl = csl or {}
    for v in (csl.get("arxiv"), csl.get("number"), csl.get("URL"), csl.get("DOI")):
        m = re.search(r"(?:arxiv[:/]\s*|arxiv\.org/(?:abs|pdf)/|10\.48550/arxiv\.)(\d{4}\.\d{4,5}|[a-z\-]+(?:\.[A-Z]{2})?/\d{7})",
                      str(v or ""), re.I)
        if m:
            return m.group(1).lower()
    return ""


def first_family(csl: dict) -> str:
    people = (csl or {}).get("author") or (csl or {}).get("editor") or []
    p = people[0] if people and isinstance(people[0], dict) else {}
    name = str(p.get("family") or p.get("literal") or "")
    return re.sub(r"[^a-z]", "", unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode().lower())


class Matcher:
    """Lookup tables over a set of references (built once, added to as it goes)."""

    def __init__(self, refs=(), library_id: str = ""):
        self.library_id = library_id
        self.by: dict[str, dict] = {k: {} for k in ("id", "doi", "pmid", "pmcid", "arxiv", "title")}
        self.by_author_year: dict[tuple, list] = {}
        for r in refs:
            self.add(r)

    def add(self, ref: dict) -> None:
        if ref.get("deleted"):
            return
        csl = ref.get("csl") or {}
        self.by["id"][ref["id"]] = ref
        for k, v in (("doi", norm_doi(csl.get("DOI"))), ("pmid", str(csl.get("PMID") or "").strip()),
                     ("pmcid", str(csl.get("PMCID") or "").strip().upper()), ("arxiv", arxiv_id(csl))):
            if v:
                self.by[k].setdefault(v, ref)
        t = normal_title(csl.get("title"))
        if t:
            fam, year = first_family(csl), fmt.year_of(csl)
            self.by["title"].setdefault((t, year, fam), ref)
            self.by_author_year.setdefault((fam, year), []).append((t, re.findall(r"\d+", t), ref))
        # (a preprint folded into this paper (preprints.py): its old id and identifiers find the paper,
        # so a document citing it, or the preprint added again, finds what it became)
        for p in (ref.get("related") or {}).get("preprints") or []:
            if not isinstance(p, dict):
                continue
            if p.get("id"):
                self.by["id"].setdefault(p["id"], ref)
            pc = p.get("csl") or {}
            for k, v in (("doi", norm_doi(pc.get("DOI"))), ("arxiv", arxiv_id(pc))):
                if v:
                    self.by[k].setdefault(v, ref)

    def find(self, csl: dict, exclude: str | None = None) -> tuple[dict | None, str | None]:
        csl = csl or {}
        ok = lambda r: r is not None and r.get("id") != exclude   # noqa: E731
        arch = csl.get("_archive") if isinstance(csl.get("_archive"), dict) else {}
        if arch.get("id") and arch.get("library") in (None, "", self.library_id):
            r = self.by["id"].get(arch["id"])
            if ok(r):
                return r, "id"
        for k, v in (("doi", norm_doi(csl.get("DOI"))), ("pmid", str(csl.get("PMID") or "").strip()),
                     ("pmcid", str(csl.get("PMCID") or "").strip().upper()), ("arxiv", arxiv_id(csl))):
            if v:
                r = self.by[k].get(v)
                if ok(r):
                    return r, k
        t = normal_title(csl.get("title"))
        if len(t) < 12:
            return None, None
        fam, year, doi = first_family(csl), fmt.year_of(csl), norm_doi(csl.get("DOI"))
        differ = lambda r: bool(doi and norm_doi((r.get("csl") or {}).get("DOI")) and norm_doi(r["csl"]["DOI"]) != doi)   # noqa: E731
        r = self.by["title"].get((t, year, fam))
        if ok(r) and not differ(r):
            return r, "title"
        best, score = None, CLOSE
        near = [(fam, year)] if year is None else [(fam, year - 1), (fam, year), (fam, year + 1)]
        nums = re.findall(r"\d+", t)
        for t2, nums2, r2 in (x for k in near for x in self.by_author_year.get(k, [])):
            if nums2 != nums or abs(len(t2) - len(t)) > 0.2 * max(len(t), len(t2)):
                continue   # (numbers must agree: "Part 1" and "Part 2" are two papers)
            if not ok(r2) or differ(r2):
                continue
            sm = difflib.SequenceMatcher(None, t, t2)
            if sm.real_quick_ratio() < score or sm.quick_ratio() < score:
                continue
            s = sm.ratio()
            if s >= score:
                best, score = r2, s
        return (best, "close") if best is not None else (None, None)


def matcher_for(library) -> Matcher:
    """A Matcher over a library's references, kept on the library and made again when it changed
    (a new checkpoint, files changed through it since, or 5 seconds gone: another program may have changed it)."""
    stamp = (library.head(), getattr(library, "changes", 0), int(time.monotonic() // 5))
    cached = getattr(library, "_matcher", None)
    if cached is None or cached[0] != stamp:
        cached = (stamp, Matcher(library.refs(deleted=False), library.id))
        library._matcher = cached
    return cached[1]


def find(library, csl: dict) -> tuple[dict | None, str | None]:
    """The reference in this library that is the paper `csl` describes, and how it was matched."""
    return matcher_for(library).find(csl)
