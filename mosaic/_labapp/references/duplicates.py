"""The same paper twice in a library, found with match.py's matcher (the same id rules prose uses
for a document's references: DOI, PubMed / PubMed Central / arXiv id, title + year + first author,
then a close title). The list is for the person to look over; merging is never automatic
(archive's import builds the merge with its review list on this).

Grew from prose's refcheck.duplicates (the same DOI, or the same title and year).
"""
from __future__ import annotations

from ..i18n import N_, _
from .match import Matcher

WHY = {"doi": N_("the same DOI"), "pmid": N_("the same PubMed id"), "pmcid": N_("the same PubMed Central id"),
       "arxiv": N_("the same arXiv id"), "title": N_("the same title, year and first author"),
       "close": N_("nearly the same title, year and first author")}   # (shown through _(): find())


def find(refs: list[dict]) -> list[dict]:
    """Groups of references that look like the same paper: [{"ids": [...], "why", "how"}], each
    reference in one group at most; the Trash left out. A group's "how" is the weakest match in it
    ("close" groups want a careful look)."""
    live = [r for r in refs if not r.get("deleted")]
    matcher = Matcher()
    parent = {r["id"]: r["id"] for r in live}
    how: dict[str, str] = {}
    order = list(WHY)

    def root(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    for r in live:
        other, h = matcher.find(r.get("csl") or {}, exclude=r["id"])
        if other is not None and other["id"] in parent:
            a, b = root(other["id"]), root(r["id"])
            if a != b:
                parent[b] = a
                hs = [x for x in (how.pop(b, None), how.get(a), h) if x]
                how[a] = max(hs, key=order.index)
        matcher.add(r)
    groups: dict[str, list] = {}
    for r in live:
        groups.setdefault(root(r["id"]), []).append(r["id"])
    return [{"ids": ids, "how": how.get(k, "title"), "why": _(WHY[how.get(k, "title")]) if how.get(k, "title") in WHY else _("the same paper")}
            for k, ids in groups.items() if len(ids) > 1]


def combine(refs: list[dict], keep_id: str, choices: dict | None = None) -> dict:
    """Several references to one paper made one (the merge the person reviewed): the reference kept
    (keep_id) with, for each CSL field, the value from the reference `choices` names ({field: ref
    id}), else its own, else the first other's that has one; the others' keys and aliases become its
    aliases (citations with them still resolve), their folders, labels, notes and files added to its
    own, a star or "read" on any of them kept. The others go to the Trash (the caller's part).
    Returns the kept reference's new fields (csl, aliases, folders, labels, notes, attachments,
    flags, related, health)."""
    by_id = {r["id"]: r for r in refs}
    keep = by_id[keep_id]
    others = [r for r in refs if r["id"] != keep_id]
    choices = choices or {}
    csl = dict(keep.get("csl") or {})
    fields = list(dict.fromkeys(k for r in refs for k in (r.get("csl") or {})))
    for k in fields:
        pick = choices.get(k)
        if pick in by_id:
            v = (by_id[pick].get("csl") or {}).get(k)
            if v in (None, "", [], {}):
                csl.pop(k, None)
            else:
                csl[k] = v
        elif csl.get(k) in (None, "", [], {}):
            v = next(((r.get("csl") or {}).get(k) for r in others if (r.get("csl") or {}).get(k) not in (None, "", [], {})), None)
            if v is not None:
                csl[k] = v
    aliases = list(keep.get("aliases") or [])
    for r in others:
        for a in [r.get("key")] + list(r.get("aliases") or []):
            if a and a != keep.get("key") and a not in aliases:
                aliases.append(a)
    union = lambda name: list(dict.fromkeys(x for r in [keep] + others for x in (r.get(name) or [])))   # noqa: E731
    notes, seen_notes = [], set()
    for r in [keep] + others:
        for n in r.get("notes") or []:
            if n.get("id") not in seen_notes:
                seen_notes.add(n.get("id"))
                notes.append(n)
    atts, seen_sha = [], set()
    has_main = False
    for r in [keep] + others:
        for a in r.get("attachments") or []:
            if a.get("sha256") in seen_sha:
                continue
            seen_sha.add(a.get("sha256"))
            a = dict(a)
            if a.get("role") == "main":
                if has_main:
                    a["role"] = "supplement"
                has_main = True
            atts.append(a)
    flags = dict(keep.get("flags") or {})
    for f in ("starred", "read"):
        flags[f] = any((r.get("flags") or {}).get(f) for r in [keep] + others)
    related = dict(keep.get("related") or {})
    gone = {r["id"] for r in others}
    for k in ("preprint_of", "published_as"):
        if not related.get(k) or related.get(k) in gone:
            related[k] = next(((r.get("related") or {}).get(k) for r in others
                               if (r.get("related") or {}).get(k) and (r.get("related") or {}).get(k) not in gone | {keep_id}), None)
    # (preprints folded into any of them stay folded into the one kept: their kept details, their keys as
    # its aliases, Separate Again; dropped, a citation of the preprint resolved to a paper without them:
    # cross-app re-check 3, MF2 U7c)
    entries, seen = [], set()
    for r in [keep] + others:
        for e in ((r.get("related") or {}).get("preprints") or []):
            if isinstance(e, dict) and e.get("key") and (e.get("id") or e["key"]) not in seen:
                seen.add(e.get("id") or e["key"])
                entries.append(e)
    if entries:
        related["preprints"] = entries
    health = dict(keep.get("health") or {})
    if not health.get("retracted"):
        health["retracted"] = next(((r.get("health") or {}).get("retracted") for r in others if (r.get("health") or {}).get("retracted")), None)
    from . import doifound
    csl = doifound.merged(refs, csl)   # (how the kept DOI came: unconfirmed on any side, unconfirmed; the callers carry() legacy records first)
    from . import evidencehold
    csl = evidencehold.merged(refs, csl)   # (holds found from evidence: every side's (rules 11))
    return {"csl": csl, "aliases": aliases, "folders": union("folders"), "labels": union("labels"), "notes": notes,
            "attachments": atts, "flags": flags, "related": related, "health": health}
