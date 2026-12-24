"""References inside documents (documents passed between people: a co-author's copy comes back). A
document (prose's references.json) carries a copy of every reference it cites, as CSL JSON whose "id"
is the key it is cited by. A copy made from an archive reference also carries where it came from:

    {"id": "Smith2015-qd", ...CSL..., "DOI": "...", "PMID": "...",
     "_archive": {"library": "<library id>", "id": "<reference id>"}}

so the document never depends on anyone's library to open or typeset, and a reader's prose can
find the same paper in their own library (match.find: archive id, DOI, PMID / PMCID / arXiv id,
then title + year + first author).

    carried(ref, library_id)          the copy a document keeps of a library's reference
    for_library(entry)                a document's copy as a library takes it (no key, nothing private
                                      but how its DOI came: doifound.imported, and the holds found from
                                      evidence: evidencehold.imported)
    differences(entry, csl)           the details that differ ("title", "author", ...), or []
    same_paper(a, b)                  how two copies are the same paper ("archive", "doi", ...), or None
    merge_entries(ours, theirs)       two documents' references merged by paper, not by key (Combine):
                                      {"entries", "renames": {their key: key now}, "added", "renamed"}
    free_key(key, taken)              key, else key-2, key-3 ... (two papers with one key)
"""
from __future__ import annotations

import copy
import re
import unicodedata

from . import doifound
from . import evidencehold
from . import format as fmt
from .match import Matcher, norm_doi

# The details compared for "differs from your library" (a typo fixed, a page range added): what a
# reference list shows. Notes, abstracts, keywords and the like don't count.
COMPARED = ("type", "title", "author", "editor", "issued", "container-title", "volume", "issue", "page", "DOI",
            "PMID", "PMCID", "publisher", "edition", "collection-title", "number")
NAMES = {"title": "title", "author": "authors", "editor": "editors", "issued": "year", "container-title": "journal",
         "volume": "volume", "issue": "issue", "page": "pages", "DOI": "DOI", "PMID": "PubMed id", "PMCID": "PMC id",
         "publisher": "publisher", "type": "kind", "edition": "edition", "collection-title": "series", "number": "number"}


def carried(ref: dict, library_id: str, by: str | None = None, *, legacy=None) -> dict:
    """The copy of a library's reference a document keeps: its CSL, cited by its key, with where it
    came from (and who cited it first, when given), its verified mark (verify.py; "_verify",
    valid in the document while the details stay those marked), and how its DOI came when an app
    found it (doifound: legacy, archive's earlier health.doi_found, put in)."""
    entry = doifound.carry(ref, legacy) if isinstance(ref.get("csl"), dict) else {}
    entry["id"] = ref.get("key") or ""
    entry["_archive"] = {"library": library_id, "id": ref.get("id")}
    if by:
        entry["_cited_by"] = by
    mark = (ref.get("health") or {}).get("verify")
    if isinstance(mark, dict) and mark:
        entry["_verify"] = copy.deepcopy(mark)
    return entry


def archive_of(entry: dict) -> dict:
    """{"library", "id"} an entry came from ({} if none)."""
    a = (entry or {}).get("_archive")
    return a if isinstance(a, dict) and a.get("id") else {}


def for_library(entry: dict) -> dict:
    """A document's copy as a library takes it: its CSL without the key ("id") and without the
    document's own notes on it (fields starting "_"), but with how its DOI came when an app found it,
    as an import takes it (doifound.imported: a confirmation made elsewhere confirms nothing in the
    library; a library reference it updates keeps its own: doifound.imported(csl, own))."""
    out = {k: copy.deepcopy(v) for k, v in (entry or {}).items() if k != "id" and not str(k).startswith("_")}
    if (entry or {}).get(doifound.DOI_FOUND) is not None:
        out = doifound.imported({**out, doifound.DOI_FOUND: copy.deepcopy(entry[doifound.DOI_FOUND])})
    if (entry or {}).get(evidencehold.KEY) is not None:
        # (holds found from evidence: they travel with the copy, and only block (evidencehold.imported))
        out = evidencehold.imported({**out, evidencehold.KEY: copy.deepcopy(entry[evidencehold.KEY])})
    return out


# Differences ------------------------------------------------------------------------------------

def _text(v) -> str:
    s = unicodedata.normalize("NFC", fmt.plain(v) if isinstance(v, str) else str(v if v is not None else ""))
    s = re.sub(r"[‐-―−]", "-", s)   # (dashes in page ranges: 1–10 is 1-10)
    return re.sub(r"\s+", " ", s).strip()


def _names(v) -> list:
    out = []
    for p in v or []:
        if isinstance(p, dict):
            out.append(tuple(_text(p.get(k)) for k in ("non-dropping-particle", "family", "given", "literal", "suffix")))
    return out


def _value(field: str, v):
    if field in ("author", "editor"):
        return _names(v)
    if field == "issued":
        return fmt.year_of({"issued": v}) if v else None
    if field == "DOI":
        return norm_doi(v)
    return _text(v)


def differences(entry: dict, csl: dict) -> list[str]:
    """The details that differ between a document's copy and a library's (COMPARED, as a reference
    list reads them: spacing, dashes and markup aside), by their plain names; [] when they agree."""
    out = []
    for f in COMPARED:
        a, b = (entry or {}).get(f), (csl or {}).get(f)
        if a in (None, "", [], {}) and b in (None, "", [], {}):
            continue
        if _value(f, a) != _value(f, b):
            out.append(NAMES.get(f, f))
    return out


# The same paper ---------------------------------------------------------------------------------

_PLACEHOLDER = "r" + "0" * 11


def same_paper(a: dict, b: dict) -> str | None:
    """How two document copies are the same paper ("archive": from the same library reference;
    else match.find's "doi", "pmid", "pmcid", "arxiv", "title"), or None. A close title alone
    isn't enough here (no one is asked)."""
    aa, ab = archive_of(a), archive_of(b)
    if aa and ab and aa.get("library") == ab.get("library") and aa.get("id") == ab.get("id"):
        return "archive"
    m = Matcher([{"id": _PLACEHOLDER, "csl": for_library(b)}])
    ref, how = m.find(for_library(a))
    return how if ref is not None and how != "close" else None


def free_key(key: str, taken) -> str:
    """The key, or (taken by another paper) key-2, key-3 ... : two different papers never share one."""
    taken = set(taken)
    if key not in taken:
        return key
    n = 2
    while f"{key}-{n}" in taken:
        n += 1
    return f"{key}-{n}"


def merge_entries(ours: list, theirs: list) -> dict:
    """Two documents' references merged by paper (Combine: a co-author's copy into this document).
    Each of theirs that is the same paper as one of ours is cited by our key (their citations of it
    are renamed); one that is new comes in under its own key, or key-2 when that key is already one
    of our different papers'. {"entries": ours + the new ones, "renames": {their key: our key},
    "added": [keys], "renamed": [{"from", "to", "title"}] (a new paper whose key had to change),
    "differs": [{"key": our key, "theirs": their copy under our key, "fields": [CSL fields]}] (the
    same paper with other printed details, markup included: a co-author's corrected record is never
    dropped unseen; ours stays in "entries" until the app takes theirs)}. A hold found from evidence
    their copy carries comes into ours in "entries" (evidencehold: a hold only blocks)."""
    ours = [e for e in ours or [] if isinstance(e, dict) and e.get("id")]
    out = list(ours)
    taken = {e["id"] for e in ours}
    renames, added, renamed, differs = {}, [], [], []
    # (lookups over ours: by archive id, then the matcher's identity)
    by_archive = {(archive_of(e).get("library"), archive_of(e).get("id")): e for e in ours if archive_of(e)}
    pseudo = {}
    matcher = Matcher()
    for i, e in enumerate(ours):
        rid = "r" + f"{i:011d}"
        pseudo[rid] = e
        matcher.add({"id": rid, "csl": for_library(e)})
    for t in theirs or []:
        if not isinstance(t, dict) or not t.get("id"):
            continue
        key = t["id"]
        a = archive_of(t)
        same = by_archive.get((a.get("library"), a.get("id"))) if a else None
        if same is None:
            ref, how = matcher.find(for_library(t))
            same = pseudo[ref["id"]] if ref is not None and how != "close" else None
        if same is not None:
            if same["id"] != key:
                renames[key] = same["id"]
            mine = evidencehold.holds(same)
            if any(h not in mine for h in evidencehold.holds(t)):
                # (their copy carries a hold ours lacks: ours carries it too, whatever else differs (a hold only
                # blocks; evidencehold, rules 11))
                joined = {**evidencehold.imported(copy.deepcopy(same), own=t), "id": same["id"]}
                out[next(i for i, e in enumerate(out) if e is same)] = joined
                for table in (pseudo, by_archive):
                    for k, v in list(table.items()):
                        if v is same:
                            table[k] = joined
                same = joined
            fields = printed_differences(same, t)
            if fields and not any(d["key"] == same["id"] for d in differs):
                # (their copy as an import: how its DOI came, read as doifound.imported against ours)
                theirs_now = evidencehold.imported(doifound.imported(copy.deepcopy(t), own=same), own=same)   # (holds: both sides')
                differs.append({"key": same["id"], "theirs": {**theirs_now, "id": same["id"]},
                                "fields": fields})
            continue
        new = free_key(key, taken)
        if new != key:
            renames[key] = new
            renamed.append({"from": key, "to": new, "title": fmt.plain(t.get("title"))})
        entry = {**evidencehold.imported(doifound.imported(copy.deepcopy(t))), "id": new}   # (a co-author's copy: their "confirmed" confirms nothing here)
        out.append(entry)
        taken.add(new)
        added.append(new)
        rid = "r" + f"{len(pseudo):011d}"
        pseudo[rid] = entry
        matcher.add({"id": rid, "csl": for_library(entry)})
        if a:
            by_archive[(a.get("library"), a.get("id"))] = entry
    return {"entries": out, "renames": renames, "added": added, "renamed": renamed, "differs": differs}


def printed_differences(a: dict, b: dict) -> list[str]:
    """The CSL fields a style may print (verify.FINGERPRINT_FIELDS) that differ between two copies of
    a paper, exactly (markup and spacing included, unlike differences()); [] when none do."""
    from .verify import FINGERPRINT_FIELDS, FINGERPRINT_VERSION
    ca, cb = for_library(a or {}), for_library(b or {})
    empty = (None, "", [], {})
    return [f for f in FINGERPRINT_FIELDS[FINGERPRINT_VERSION]
            if not (ca.get(f) in empty and cb.get(f) in empty) and ca.get(f) != cb.get(f)]
