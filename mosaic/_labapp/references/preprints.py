"""Preprints that have since been published: a preprint linked to its paper, folded into it (one
reference left: the paper, keeping the preprint's notes, labels, folders, files, highlights and
key), taken apart again, and the two questions a citing app asks.

What a folded preprint leaves in the paper's reference file (beside related.preprint_of and
related.published_as, which link two references both kept):

    related.preprints = [{
        "key":    the preprint's citation key (it, and the preprint's aliases, are now the paper's aliases),
        "id":     the preprint's reference id (its file is gone; Separate Again makes it again with this id),
        "csl":    the preprint's own details, as they were (what a document citing it renders from),
        "folded": when (ISO time, as the format writes times),
        "ref":    the preprint's other fields as they were: aliases, folders, labels, flags, attachments
                  (whole), notes (their ids: the notes themselves moved to the paper), origin, added,
                  added_by, health, related, and any field a newer version wrote,
        "gave":   what the paper got from it: "aliases", "folders", "labels", "notes",
                  "attachments", "annotations" (ids), and "flags" (the paper's own, before)}]

A library written before this field reads as before (no folded preprints); nothing but this module
needs it. Sync merges the field as one value, like any other in "related".

Writes here make no checkpoint: the caller wraps them in one (archive: Libraries.act; prose:
`with lib.lock(): ...; lib.checkpoint(message, by=...)`), so each is one Undo.

    paper = preprints.link(lib, preprint_id, paper=found_or_None, csl=looked_up_csl, by=name)
    paper = preprints.fold(lib, preprint_id, paper_id, by=name)        # Replace with the Published Paper
    pre   = preprints.separate(lib, paper_id, preprint_key, by=name)   # Separate Again

The two questions:

    got = preprints.resolve(lib, key)   # a key already cited in a document: what it is now
    got = preprints.to_cite(lib, ref)   # a reference picked now: what to cite (the paper when known)

The check for a published version itself is health.published_version (the network); a finding
archive kept on this device (health.json, beside the library's index) is read by kept_finding.

A preprint whose own DOI an app found and nobody has confirmed (doifound) has no published version
(held, HELD): none is offered, swapped in, added, linked, folded or cited in its place, by any route,
until a person confirms that DOI. The preprint→paper relation comes from the registry's record of the
very DOI in question, and the paper would carry no record of it, so it would read as verified by its
registry alone (cross-app re-check of 22 Dec 2026, N1). resolve and to_cite say so ("held"); link and
fold refuse.

The paper's side of a pair made before that rule (cross-app re-checks 2 and 3, M1, MF1, MF2): a paper
linked to such a preprint (related.preprint_of) or with one folded into it (related.preprints) reached
the library, or a document, only through that unconfirmed DOI: if it was another preprint's, the paper
is another work. Its hold is an ordinary record of how its DOI came, STORED on the paper ({"by":
"preprint", "preprint": which one}: held_paper's record, paper_hold), so it travels and survives by
every route a found DOI does (a copy, a shared folder, sync, an export, a document) and nothing about
the preprint clears it (the Trash, another DOI typed on it, a merge, a link taken apart): only a
person's confirmation, of the preprint's DOI (archive confirms the papers naming it with it) or of the
paper's own (doifound's rule: a DOI a person types on the paper is theirs). archive stores it on
opening a library (one History step); link and fold store it too, should a held pair ever be made.
held_paper stays a second line that only adds a block (with_held: for a paper holding no record of its
own), and resolve / to_cite never put such a paper in a preprint's place (paper_held). A folded
preprint's entry keeps its details and its "ref" (health included) whole, so its record is read there
as it was when it was folded.
"""
from __future__ import annotations

import copy
import os

from ..i18n import N_, _
from . import doifound
from . import duplicates
from . import format as fmt
from . import keys as keymod
from . import preprintrule as rule
from .index import default_path
from .match import matcher_for, norm_doi
from .store import LibraryError

HEALTH_FILE = "health.json"
# The preprint's fields the fold keeps whole in its entry's "ref" (besides these, everything but
# its id, key, csl, format, modified and deleted is kept too: a newer version's fields)
_NOT_KEPT = ("id", "key", "csl", "format", "modified", "deleted")


# Why a preprint's published version isn't offered (shown where the offer would have been)
HELD = N_("No published version is offered for a preprint whose DOI an app found until a person confirms "
          "that DOI is this preprint's: confirm it first in archive's Review DOIs Found by Title.")


# Reading ----------------------------------------------------------------------------------------------

def held(item) -> dict | None:
    """The record of a found DOI nobody has confirmed that holds back a preprint's published version
    (the module's docstring), or None. item: a library reference (its details and the earlier place,
    health.doi_found, as the store keeps them: the one place labapp reads "health"), a folded preprint's
    entry (its kept details, and its kept "ref"), or a document's copy (a CSL item)."""
    if not isinstance(item, dict):
        return None
    if isinstance(item.get("csl"), dict):
        health = item.get("health") if "health" in item else (item.get("ref") or {}).get("health")
        legacy = health.get("doi_found") if isinstance(health, dict) else None
        return doifound.unconfirmed({"csl": item["csl"]}, legacy if isinstance(legacy, dict) else None)
    return doifound.unconfirmed(item)


# Why a paper reached only through such a preprint can't be verified ({preprint}: "Smith et al. 2023",
# the preprint as it is cited)
HELD_PAPER = N_("It is linked as the published version of the preprint {preprint}, and that link came through the "
                "preprint's own DOI, which an app found and nobody has confirmed, so it may be another work's: confirm that "
                "preprint's DOI, or this paper's own, in archive's Review DOIs Found by Title first.")
BY_PREPRINT = "preprint"   # (doifound's "by" for a paper's DOI that came through such a preprint)


def _label(csl: dict) -> str:
    who = fmt.authors_short(csl or {})
    year = fmt.year_of(csl or {})
    return " ".join(x for x in (who, str(year) if year else "") if x) or fmt.plain((csl or {}).get("title")) or "?"


def held_paper(lib, ref: dict | None) -> dict | None:
    """For a paper that reached the library through a preprint whose own DOI an app found and nobody has
    confirmed (the module's docstring: a held() preprint folded into it, or the one it is linked to as
    its published version, related.preprint_of): a record of how the paper's own DOI came,

        {"doi": the paper's DOI, "by": "preprint", "when": the preprint's record's, "filled": {},
         "preprint": {"id", "key", "doi", "label" ("Smith et al. 2023"), "folded": bool}}

    else None (nothing held, or a paper with no DOI: no registry confirms it by one)."""
    if not isinstance(ref, dict):
        return None
    doi = ((ref.get("csl") or {}).get("DOI") or "")
    if not str(doi).strip():
        return None
    pre, rec, is_folded = None, None, False
    for entry in folded(ref):
        got = held(entry)
        if got is not None:
            pre, rec, is_folded = entry, got, True
            break
    if rec is None:
        pid = (ref.get("related") or {}).get("preprint_of")
        other = lib.get(pid) if (pid and lib is not None and pid != ref.get("id")) else None
        if other is not None:   # (in the Trash too: putting the preprint there confirms nothing; re-check 3, MF2)
            got = held(other)
            if got is not None:
                pre, rec = other, got
    if rec is None:
        return None
    pcsl = pre.get("csl") or {}
    return {"doi": doi, "by": BY_PREPRINT, "when": str(rec.get("when") or ""), "filled": {},
            "preprint": {"id": pre.get("id") or "", "key": pre.get("key") or "", "doi": str(pcsl.get("DOI") or ""),
                         "label": _label(pcsl), "folded": is_folded}}


def own_record(ref: dict | None) -> bool:
    """Whether a reference holds a record of how a DOI came of its own, in its details or the earlier
    place (health.doi_found): confirmed or not, of the DOI it holds or of one it held before (a DOI a
    person typed since: theirs)."""
    if not isinstance(ref, dict):
        return False
    if doifound._present((ref.get("csl") or {}).get(doifound.DOI_FOUND)):
        return True
    health = ref.get("health")
    return isinstance(health, dict) and doifound._present(health.get("doi_found"))


def paper_hold(lib, ref: dict | None) -> dict | None:
    """The record to store on a paper reached only through a held preprint (held_paper's), or None: none
    for a paper that holds a record of its own (own_record: already held, confirmed by a person, or a
    DOI they typed since)."""
    if own_record(ref):
        return None
    return held_paper(lib, ref)


def with_held(lib, ref: dict | None) -> dict | None:
    """The reference as it is judged and as it leaves the library, the second line behind the stored
    record: a paper_hold paper (one with no record of its own) as a copy with that record in its
    details (doifound.DOI_FOUND); any other reference as it is (its own record, stored, rules: it only
    ever adds a block). Never written back to the library (archive stores it: the module's docstring)."""
    rec = paper_hold(lib, ref)
    if rec is None:
        return ref
    out = dict(ref)
    out["csl"] = {**(ref.get("csl") or {}), doifound.DOI_FOUND: rec}
    return out


def paper_held(lib, paper: dict | None) -> dict | None:
    """A paper's own DOI held because it came through a preprint whose found DOI nobody confirmed (its
    stored record {"by": "preprint"} nobody confirmed, or with_held's), else None: such a paper is never
    put in a preprint's place (resolve, to_cite), whatever the preprint holds now."""
    if not isinstance(paper, dict):
        return None
    rec = held(with_held(lib, paper))
    return rec if rec is not None and rec.get("by") == BY_PREPRINT else None


def _store(lib, paper_id: str) -> None:
    """The hold stored on a paper a link or fold has just made (should a held pair ever be made: link
    and fold refuse a held preprint, N1)."""
    paper = lib.get(paper_id)
    rec = paper_hold(lib, paper) if paper is not None else None
    if rec is not None:
        lib.change_csl(paper_id, **{doifound.DOI_FOUND: rec})


def holds_near(lib, ids) -> list[tuple[str, dict]]:
    """(paper id, the record to store: paper_hold) for each paper among these references and the
    references they are linked with (related.published_as / preprint_of), the Trash included, whose hold
    is worked out only (nothing stored yet). Cross-app re-check 4 of 22 Dec 2026, S1: a pair must never
    be held by the derivation alone, so every change that could make one (a found DOI written on a linked
    preprint, a merge, a revert, Undo, a sync) stores it in the same step, and a change that is about to
    free a preprint (another DOI written on it) stores it first. Reads only these references and their
    partners: a change of a few references stays quick in a large library."""
    seen, out = set(), []
    todo = [str(i) for i in ids or [] if i]
    near = []
    for rid in todo:
        ref = lib.get(rid)
        if ref is None:
            continue
        near.append(ref)
        rel = ref.get("related") or {}
        for k in ("published_as", "preprint_of"):
            other = lib.get(rel[k]) if isinstance(rel.get(k), str) and rel.get(k) else None
            if other is not None:
                near.append(other)
    for ref in near:
        if ref["id"] in seen:
            continue
        seen.add(ref["id"])
        rel = ref.get("related") or {}
        if not (rel.get("preprint_of") or rel.get("preprints")):
            continue
        rec = paper_hold(lib, ref)
        if rec is not None:
            out.append((ref["id"], rec))
    return out


def store_holds_near(lib, ids, write=None) -> list[str]:
    """Every holds_near record stored (inside the caller's change: one checkpoint). write(lib, paper id,
    record): where it is written (archive writes both its places); default the paper's details. The
    papers changed."""
    done = []
    for pid, rec in holds_near(lib, ids):
        if write is not None:
            write(lib, pid, rec)
        else:
            lib.change_csl(pid, **{doifound.DOI_FOUND: copy.deepcopy(rec)})
        done.append(pid)
    return done


def is_preprint(csl: dict) -> bool:
    """A preprint by its own details (preprintrule: a server's DOI or name, and nothing that says
    journal). For a reference, ref_is_preprint: the person's own word first."""
    return rule.is_preprint(csl or {})


def ref_is_preprint(ref: dict | None) -> bool:
    """A reference that is a preprint: what the person said by hand (health.kind), else its details."""
    return rule.ref_is_preprint(ref)


def server(csl: dict) -> str:
    """The preprint server, in words: "bioRxiv", "medRxiv", "arXiv", "Research Square", "SSRN",
    "Preprints.org"… (preprintrule), else the item's container or publisher, else "preprint"."""
    csl = csl or {}
    got = rule.explain(csl)
    if got["server"]:
        return got["server"]
    return fmt.plain(csl.get("container-title") or csl.get("publisher")) or "preprint"


def folded(ref: dict | None) -> list[dict]:
    """The preprints folded into this reference (its related.preprints), oldest first."""
    return [p for p in ((ref or {}).get("related") or {}).get("preprints") or [] if isinstance(p, dict) and p.get("key")]


def keys_of(entry: dict) -> list[str]:
    """The keys a folded preprint was cited by: its own and its aliases."""
    return [entry["key"], *[a for a in (entry.get("ref") or {}).get("aliases") or [] if a != entry["key"]]]


def folded_entry(ref: dict | None, key_or_id: str) -> dict | None:
    """The preprint folded into `ref` that had this key (or alias, or reference id), or None."""
    for p in folded(ref):
        if key_or_id == p.get("id") or key_or_id in keys_of(p):
            return p
    return None


def published_paper(lib, ref: dict) -> dict | None:
    """The paper a preprint is linked to (related.published_as), when it's in the library and not in
    the Trash. None too for a link an earlier version made wrongly (archive puts those right:
    preprintfix): from a reference that is a journal paper (preprintrule.ref_kind, the person's word
    first), or to the same work (another version's DOI)."""
    pid = ((ref or {}).get("related") or {}).get("published_as")
    paper = lib.get(pid) if pid else None
    if paper is None or paper.get("deleted") or rule.ref_kind(ref) == rule.PAPER:
        return None
    if rule.same_work((ref.get("csl") or {}).get("DOI"), (paper.get("csl") or {}).get("DOI")):
        return None
    return paper


def find_paper(lib, doi: str) -> dict | None:
    """The reference in the library with this DOI (not in the Trash), or with another version's DOI
    of the same work (eLife's 10.7554/eLife.88456 and .88456.2 are one paper: preprintrule.same_work),
    or None."""
    if not norm_doi(doi):
        return None
    m = matcher_for(lib)
    ref, how = m.find({"DOI": doi})
    if how == "doi":
        return ref
    work = rule.work_doi(doi)
    if work == norm_doi(doi) and not any(norm_doi(doi).startswith(p) for p in ("10.7554/", "10.12688/")):
        return None
    for d in sorted(m.by["doi"]):
        if d.startswith(work) and rule.same_work(d, doi):
            got = m.by["doi"][d]
            if not got.get("deleted"):
                return got
    return None


def health_path(lib) -> str:
    """Where archive keeps a library's health findings on this device: health.json beside the
    library's index ({"refs": {id: {"checked", "modified", "issues": [{"kind", ...}]}},
    "dismissed": {id: [kinds]}}). Made by archive's checks; never synced."""
    return os.path.join(os.path.dirname(default_path(lib)), HEALTH_FILE)


def kept_finding(lib, ref: dict, data: dict | None = None) -> dict | None:
    """A published version archive found for this preprint and kept on this device, while the
    reference is as it was when checked and the person didn't say "Not a Problem":
    {"doi", "journal", "date"}, or None. data: health.json's content, when the caller has read it."""
    if not ref:
        return None
    d = data if data is not None else (fmt.read_json(health_path(lib), {}) or {})
    if "published" in ((d.get("dismissed") or {}).get(ref["id"]) or []):
        return None
    kept = (d.get("refs") or {}).get(ref["id"]) or {}
    if kept.get("modified") != ref.get("modified") or not rule.ref_is_preprint(ref):
        return None   # (a finding kept from before the rule read it as no preprint: not one now)
    for i in kept.get("issues") or []:
        if isinstance(i, dict) and i.get("kind") == "published" and i.get("doi") \
                and not rule.not_published_version(ref.get("csl") or {}, i["doi"]):
            return {"doi": norm_doi(i["doi"]), "journal": i.get("journal") or "", "date": i.get("date") or ""}
    return None


def _brief(ref: dict) -> dict:
    return {"id": ref["id"], "key": ref["key"], "csl": copy.deepcopy(ref.get("csl") or {})}


# The two questions ---------------------------------------------------------------------------------------

def resolve(lib, key: str, findings: bool = True) -> dict | None:
    """A citation key already in a document (decision: the document is never changed by itself):
    what it resolves to now. None: no reference outside the Trash has this key or alias.

        {"key":       the key asked about,
         "ref":       the reference holding it now (the paper, for a folded preprint's key),
         "csl":       the details to render the citation from: the folded preprint's own kept
                      details for a folded preprint's key (so the reference list doesn't change by
                      itself), else the reference's,
         "folded":    the related.preprints entry when the key is a folded preprint's, else None,
         "preprint":  whether what the key cites is a preprint,
         "published": {"id", "key", "csl"} of the published paper the citation could be replaced
                      by (the paper it was folded into, or the one a preprint is linked to), else None,
         "finding":   {"doi", "journal", "date"}: a published version archive found and kept but
                      not yet added (findings=True, only when "published" is None), else None,
         "held":      the preprint's found DOI nobody has confirmed (held()), or the published
                      paper's own record of a DOI that came through such a preprint (paper_held),
                      else None: then "published" and "finding" are None (HELD says why)}

    Replacing (the person's click): for "folded", the citation's key becomes published["key"];
    for a linked preprint, fold(lib, ref id, published id) first (or just cite published["key"]);
    for a finding, link() the paper (looked up by its DOI) and fold, then swap."""
    ref = lib.by_key(key) if key else None
    if ref is None or ref.get("deleted"):
        return None
    entry = folded_entry(ref, key) if key != ref.get("key") else None
    if entry is not None:
        rec = held(entry) or paper_held(lib, ref)
        return {"key": key, "ref": ref, "csl": copy.deepcopy(entry.get("csl") or {}), "folded": entry, "preprint": True,
                "published": None if rec else _brief(ref), "finding": None, "held": rec}
    paper = published_paper(lib, ref)
    pre = paper is not None or rule.ref_is_preprint(ref)
    rec = held(ref) if pre else None
    if rec is None and paper is not None:
        rec = paper_held(lib, paper)   # (the paper's DOI came through this preprint's unconfirmed one: re-check 3, MF2)
    if rec is not None:
        paper = None
    finding = kept_finding(lib, ref) if (pre and paper is None and findings and rec is None) else None
    return {"key": key, "ref": ref, "csl": copy.deepcopy(ref.get("csl") or {}), "folded": None, "preprint": pre,
            "published": _brief(paper) if paper is not None else None, "finding": finding, "held": rec}


def to_cite(lib, ref: dict, prefer: bool = True, findings: bool = True) -> dict:
    """A reference picked to be cited now (decision: the peer-reviewed paper takes precedence): what
    to cite. prefer: the setting "Cite the published paper when a preprint has one" (False: what was
    picked, always).

        {"ref":     the reference to cite (its own key and details: for a folded pair that is the
                    paper, never the preprint's kept details),
         "picked":  the reference picked,
         "swapped": True when "ref" is the published paper in place of the picked preprint,
         "finding": {"doi", "journal", "date"} when the paper is known only as a finding archive
                    kept (not in the library yet): the caller adds and links it (link(), one
                    checkpoint), then cites it; else None,
         "held":    a preprint's found DOI nobody has confirmed (held()), or its paper's record of a
                    DOI that came through one (paper_held): it is cited as it is, no paper and no
                    finding (HELD says why); else None}"""
    out = {"ref": ref, "picked": ref, "swapped": False, "finding": None, "held": None}
    if not prefer or not ref:
        return out
    paper = published_paper(lib, ref)
    if paper is not None or rule.ref_is_preprint(ref):
        rec = held(ref)
        if rec is not None:
            return {**out, "held": rec}
    if paper is not None and paper["id"] != ref["id"]:
        rec = paper_held(lib, paper)
        if rec is not None:   # (never swapped in, whatever the preprint holds now: re-check 3, MF2)
            return {**out, "held": rec}
        return {**out, "ref": paper, "swapped": True}
    if findings and rule.ref_is_preprint(ref):
        out["finding"] = kept_finding(lib, ref)
    return out


# Writing (no checkpoint: the caller's) -----------------------------------------------------------------------

def _union(*lists) -> list:
    return list(dict.fromkeys(x for xs in lists for x in (xs or [])))


def link(lib, preprint_id: str, paper: dict | None = None, csl: dict | None = None, by: str = "",
         origin: dict | None = None) -> dict:
    """A preprint and its published paper linked both ways (related.preprint_of / published_as), both
    kept: the paper is `paper` (already in the library: it gets the preprint's folders and labels
    too), else a new reference made from `csl` (a looked-up record) in the preprint's folders and
    with its labels. The paper's reference. Refused (HELD) for a preprint whose DOI an app found and
    nobody has confirmed (held())."""
    with lib.lock():
        pre = lib.get(preprint_id)
        if pre is None:
            raise LibraryError(_("That preprint isn't in the library any more"))
        if held(pre) is not None:
            raise LibraryError(_(HELD))
        if paper is None:
            if not csl:
                raise LibraryError(_("The published paper's details are needed to add it"))
            have = find_paper(lib, csl.get("DOI"))
            paper = have
        if paper is None:
            paper = lib.add(csl, by=by, origin=origin or {"via": "identifier"}, added_by=by,
                            folders=list(pre.get("folders") or []), labels=list(pre.get("labels") or []))
        else:
            paper = lib.get(paper["id"]) or paper
            folders = _union(paper.get("folders"), pre.get("folders"))
            labels = _union(paper.get("labels"), pre.get("labels"))
            if folders != (paper.get("folders") or []) or labels != (paper.get("labels") or []):
                lib.change(paper["id"], folders=folders, labels=labels)
        if paper["id"] == preprint_id:
            raise LibraryError(_("A preprint can't be its own published paper"))
        lib.change(paper["id"], related={"preprint_of": preprint_id})
        lib.change(preprint_id, related={"published_as": paper["id"]})
        _store(lib, paper["id"])
        return lib.get(paper["id"])


def fold(lib, preprint_id: str, paper_id: str, by: str = "", when: str | None = None) -> dict:
    """The preprint folded into its published paper ("Replace with the Published Paper"): one
    reference remains, the paper, with its own details, plus the preprint's notes, labels, folders,
    files (the preprint's PDF a second file, "supplement"), highlights and star / read marks, and
    the preprint's key and aliases as its aliases (citations of the preprint still resolve). The
    preprint's own details and everything needed to take it apart again are kept in the paper's
    related.preprints (the module's docstring); the preprint's file is removed. The paper's reference.
    Undo is the caller's checkpoint reverted; separate() takes it apart later. Refused (HELD) for a
    preprint whose DOI an app found and nobody has confirmed (held())."""
    with lib.lock():
        pre, paper = lib.get(preprint_id), lib.get(paper_id)
        if pre is None:
            raise LibraryError(_("That preprint isn't in the library any more"))
        if held(pre) is not None:
            raise LibraryError(_(HELD))
        if paper is None or paper.get("deleted"):
            raise LibraryError(_("The published paper isn't in the library (or is in the Trash)"))
        if preprint_id == paper_id:
            raise LibraryError(_("A preprint can't be folded into itself"))
        if folded(pre):
            raise LibraryError(_("That reference has preprints folded into it itself: separate them first"))
        merged = duplicates.combine([paper, pre], paper_id)
        for a in merged["attachments"]:   # (the preprint's PDF a second file, whether or not the paper has one yet)
            if a.get("id") not in {x.get("id") for x in paper.get("attachments") or []} and a.get("role") == "main":
                a["role"] = "supplement"
        p_notes = {n.get("id") for n in paper.get("notes") or []}
        p_atts = {a.get("id") for a in paper.get("attachments") or []}
        pre_atts = {a.get("id") for a in pre.get("attachments") or []}
        ann_paper = lib.annotations(paper_id)
        have_ann = {a.get("id") for a in ann_paper.get("annotations") or []}
        moved = [a for a in lib.annotations(preprint_id).get("annotations") or [] if a.get("id") not in have_ann]
        gave = {"aliases": [a for a in merged["aliases"] if a not in (paper.get("aliases") or [])],
                "folders": [f for f in merged["folders"] if f not in (paper.get("folders") or [])],
                "labels": [x for x in merged["labels"] if x not in (paper.get("labels") or [])],
                "notes": [n.get("id") for n in merged["notes"] if n.get("id") not in p_notes],
                "attachments": [a.get("id") for a in merged["attachments"] if a.get("id") in pre_atts and a.get("id") not in p_atts],
                "annotations": [a.get("id") for a in moved],
                "flags": copy.deepcopy(paper.get("flags") or {})}
        kept = {k: copy.deepcopy(v) for k, v in pre.items() if k not in _NOT_KEPT}
        kept["notes"] = [n.get("id") for n in pre.get("notes") or []]
        entry = {"key": pre["key"], "id": pre["id"], "csl": copy.deepcopy(pre.get("csl") or {}), "folded": when or fmt.now(),
                 "ref": kept, "gave": gave}
        related = dict(paper.get("related") or {})
        if related.get("preprint_of") == preprint_id:
            related["preprint_of"] = None
        related["preprints"] = folded(paper) + [entry]
        # (another reference the preprint is linked with, besides the paper, now links to the paper)
        rel = pre.get("related") or {}
        for k, back in (("preprint_of", "published_as"), ("published_as", "preprint_of")):
            other = lib.get(rel[k]) if rel.get(k) and rel.get(k) != paper_id else None
            if other is not None and (other.get("related") or {}).get(back) == preprint_id:
                lib.change(other["id"], related={back: paper_id})
        if moved:
            ann_paper["annotations"] = list(ann_paper.get("annotations") or []) + copy.deepcopy(moved)
            lib.write_annotations(paper_id, ann_paper)
        out = lib.get(paper_id)
        for k in ("aliases", "folders", "labels", "notes", "attachments", "flags"):
            out[k] = merged[k]
        out["related"] = related
        lib._save_ref(out)   # (before the preprint goes: in format 2 its notes are on the paper first, so they stay)
        lib.purge(preprint_id)
        lib._forget_keys()
        _store(lib, paper_id)
        return lib.get(paper_id)


def separate(lib, paper_id: str, key_or_id: str, by: str = "") -> dict:
    """Separate Again: a preprint folded into this paper made its own reference again, with its id,
    key, aliases, details, folders, labels, star and read marks, notes, files and highlights as they
    were (a note or file it brought that was taken off the paper since stays off), and taken off the
    paper. The two stay linked (related.preprint_of / published_as). The preprint's reference."""
    with lib.lock():
        paper = lib.get(paper_id)
        if paper is None:
            raise LibraryError(_("That paper isn't in the library any more"))
        entry = folded_entry(paper, key_or_id)
        if entry is None:
            raise LibraryError(_("That preprint isn't folded into this paper"))
        if lib.get(entry["id"]) is not None:
            raise LibraryError(_("There's a reference with the preprint's id already"))
        kept = copy.deepcopy(entry.get("ref") or {})
        gave = entry.get("gave") or {}
        g = {k: set(gave.get(k) or []) for k in ("aliases", "folders", "labels", "notes", "attachments", "annotations")}
        # What goes back to the preprint, as it is on the paper now
        notes_now = {n.get("id"): n for n in paper.get("notes") or []}
        pre_notes = [copy.deepcopy(notes_now[i]) for i in kept.get("notes") or [] if i in notes_now]
        atts_now = {a.get("id"): a for a in paper.get("attachments") or []}
        shas_now = {a.get("sha256") for a in paper.get("attachments") or []}
        pre_atts = []
        for a in kept.get("attachments") or []:
            if a.get("id") in atts_now:
                pre_atts.append({**copy.deepcopy(atts_now[a["id"]]), "role": a.get("role", "main")})
            elif a.get("id") not in g["attachments"] and a.get("sha256") in shas_now:
                pre_atts.append(copy.deepcopy(a))   # (the same file was the paper's own too: it never moved)
        # The paper without what the preprint gave it
        paper["aliases"] = [a for a in paper.get("aliases") or [] if a not in g["aliases"]]
        paper["folders"] = [f for f in paper.get("folders") or [] if f not in g["folders"]]
        paper["labels"] = [x for x in paper.get("labels") or [] if x not in g["labels"]]
        # (its notes stay on the paper until the preprint has them again: taken off their last
        # reference in between, they would go to the Trash and come back changed)
        paper_notes = [n for n in paper.get("notes") or [] if n.get("id") not in g["notes"]]
        paper["attachments"] = [a for a in paper.get("attachments") or [] if a.get("id") not in g["attachments"]]
        flags = dict(paper.get("flags") or {})
        before, theirs = gave.get("flags") or {}, kept.get("flags") or {}
        for f in ("starred", "read"):
            after_fold = bool(before.get(f)) or bool(theirs.get(f))
            if f in before and bool(flags.get(f)) == after_fold:
                flags[f] = before[f]   # (changed since the fold: the person's later choice stays)
        paper["flags"] = flags
        related = dict(paper.get("related") or {})
        rest = [p for p in folded(paper) if p is not entry]
        if rest:
            related["preprints"] = rest
        else:
            related.pop("preprints", None)
        related["preprint_of"] = entry["id"]
        paper["related"] = related
        lib._save_ref(paper)
        lib._forget_keys()
        # The preprint again
        taken = lib.keys_taken()
        key = entry["key"] if entry["key"] not in taken else keymod.make(entry.get("csl") or {}, taken)
        aliases = [a for a in kept.get("aliases") or [] if a not in taken and a != key]
        if key != entry["key"] and entry["key"] not in taken:
            aliases.append(entry["key"])
        pre = fmt.normalise_ref({**kept, "format": fmt.FORMAT, "id": entry["id"], "key": key, "aliases": aliases,
                                 "csl": copy.deepcopy(entry.get("csl") or {}), "notes": pre_notes, "attachments": pre_atts,
                                 "deleted": None})
        pre["related"] = {**(pre.get("related") or {}), "published_as": paper_id}
        lib._save_ref(pre)
        lib._forget_keys()
        if g["notes"]:
            paper = lib.get(paper_id)
            paper["notes"] = paper_notes
            lib._save_ref(paper, touch=False)
        # Its highlights back
        if g["annotations"]:
            ann = lib.annotations(paper_id)
            back = [a for a in ann.get("annotations") or [] if a.get("id") in g["annotations"]]
            ann["annotations"] = [a for a in ann.get("annotations") or [] if a.get("id") not in g["annotations"]]
            lib.write_annotations(paper_id, ann)
            if back:
                mine = lib.annotations(entry["id"])
                mine["annotations"] = list(mine.get("annotations") or []) + back
                lib.write_annotations(entry["id"], mine)
        return lib.get(entry["id"])
