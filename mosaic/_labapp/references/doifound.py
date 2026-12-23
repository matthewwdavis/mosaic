"""How a reference's DOI came to it, when an app found it (by the reference's title, or from another
identifier's record) and neither a person nor the paper's own source gave it. labapp owns the rule;
archive and prose call these functions (review M2 of 22 Dec 2026; archive kept it alone until then,
so prose verified such a record and carried its mark back).

The record is kept WITH the DOI, in the reference's details, under archive's private CSL key (the
name kept so every library and file written so far still reads):

    csl["_archive_doi_found"] = {"doi", "by": "title" | "pmid" | …, "when",
                                 "filled": {field: value filled in from that DOI's record},
                                 "confirmed": {"by", "when"}?}

The rule:
  - of(record): the record counts only while the reference's DOI is that DOI (another DOI typed
    since: none). A value that can't be read counts as an unconfirmed record of the DOI it holds.
  - unconfirmed(record): a DOI with a record no person has confirmed. verify.audit reports the
    blocking finding "doi-found-unconfirmed" (never set aside or kept): the record can't be marked
    or approved, and a mark it holds doesn't count (verify.status "doi-unconfirmed"). The details
    filled in from that DOI's record (came_with: "filled", while they still hold that value) are
    nobody's: the registry agreeing with them proves nothing, they are its own.
  - verify.confirm_found_doi(record, by, when) alone clears it: a person, in this app, confirms the
    DOI is the paper's. The record keeps it ("confirmed": {"by", "when"}), never deleted, so the
    record's history shows it. Any other "confirmed" (a file's bare true) confirms nothing.
  - outside(csl): what leaves the app (an export, a shared copy, a web page): an unconfirmed record
    always goes with its DOI; a confirmed one goes as "confirmed": true, without who or when.
  - imported(csl, own): what comes in (a file, a co-author's copy, another app's): a file's
    "confirmed" never counts here (it is read as true: confirmed somewhere else, not here); the
    reference's own record here is kept (own: its confirmation here stands); and a file never puts a
    record on a DOI the reference here already holds without one (typed here, or came with the paper).
  - fill(have, fill): an import or lookup filling in missing details brings a record only with the
    DOI it is about.
  - merged(refs, csl): references merged into one: unconfirmed when the DOI kept was unconfirmed on
    any side; confirmed when it was confirmed on one (and unconfirmed on none); else none.
  - follow(record, changes): an app putting another DOI in place of one it found that nobody has
    confirmed (a repair's registry row: an alias, a version's DOI; a clean-up that isn't the same
    DOI) moves the record to the new DOI, still unconfirmed. Only a DOI a person types is theirs.

archive's earlier versions kept the record on the reference only (health.doi_found): every function
that reads a record takes it as `legacy`, which archive passes in (when the two disagree, the
unconfirmed one counts); labapp never reads "health", except preprints.held for a library reference
as the store keeps it (a preprint whose found DOI nobody confirmed has no published version: N1).
In an export the record is one extra field (FIELD), encoded: BibTeX and BibLaTeX "archive-doi-found",
a RIS "C8" line "archive-doi-found <encoded>", EndNote XML's <custom7> "archive-doi-found <encoded>",
CSL JSON's item["custom"]["archive-doi-found"] (json_out; json_in reads it there and at the item's
own DOI_FOUND key, where files written before 22 Dec 2026 hold it); the carrier's document part holds
it as it is. Formatters and other programs ignore it, and labapp never prints it."""
from __future__ import annotations

import base64
import copy
import json
import re

from . import ids as idmod

DOI_FOUND = "_archive_doi_found"
FIELD = "archive-doi-found"
KEYS = ("doi", "by", "when", "filled", "confirmed", "preprint")   # (what a record holds outside an app; "preprint":
# a paper's DOI that came through a preprint whose own found DOI nobody confirmed: which one, preprints.held_paper)
UNREADABLE = "unreadable"


def _norm(doi) -> str:
    return idmod.norm_doi(str(doi or "")) if doi else ""


def decode(value) -> dict | None:
    """A record as kept (a dict) or as exported (encoded text): the dict, or None."""
    if isinstance(value, dict):
        return value
    if isinstance(value, str) and value.strip():
        v = value.strip()
        if not re.fullmatch(r"[A-Za-z0-9_-]+=*", v):
            return None   # (base64url only, as carrier.js reads it)
        try:
            got = json.loads(base64.urlsafe_b64decode(v + "=" * (-len(v) % 4)).decode("utf-8"))
        except (ValueError, UnicodeDecodeError):
            return None
        return got if isinstance(got, dict) else None
    return None


def encode(found: dict) -> str:
    """A record as an export writes it (archive's form: JSON, keys sorted, base64url without padding)."""
    return base64.urlsafe_b64encode(json.dumps(found, sort_keys=True, ensure_ascii=False).encode("utf-8")).decode("ascii").rstrip("=")


def details(record) -> dict:
    """The details a record holds the field in: a library reference's csl, else the record itself (a
    CSL item, or a document's copy of one)."""
    if not isinstance(record, dict):
        return {}
    return record["csl"] if isinstance(record.get("csl"), dict) else record


def _present(value) -> bool:
    return value not in (None, "", {}, [])


def of(record, legacy=None) -> dict | None:
    """How this record's DOI came ({"doi", "by", "when", "filled", "confirmed"?}, a copy), or None: a
    DOI typed, imported with the paper, or no DOI. Read from its details (DOI_FOUND) and from `legacy`
    (archive's health.doi_found), each only while the record's DOI is that DOI; when both hold one and
    they disagree, the unconfirmed one (one rule for both apps: cross-app check of 22 Dec 2026, S1). A
    value in the details that can't be read is an unconfirmed record of the DOI the record holds (it
    might have been one: a person confirms it)."""
    csl = details(record)
    doi = _norm(csl.get("DOI"))
    if not doi:
        return None
    raw = csl.get(DOI_FOUND)
    found = decode(raw)
    if _present(raw) and not (isinstance(found, dict) and found.get("doi")):
        return {"doi": csl.get("DOI"), "by": UNREADABLE}
    held = [got for got in (found, decode(legacy) if _present(legacy) else None)
            if isinstance(got, dict) and got.get("doi") and _norm(got["doi"]) == doi]
    if not held:
        return None
    return copy.deepcopy(next((got for got in held if not is_confirmed(got)), held[0]))


def is_confirmed(found: dict | None) -> bool:
    """Whether a record was confirmed by a person in an app (verify.confirm_found_doi: {"by", "when"});
    a bare true (a file's, outside()) is not."""
    c = (found or {}).get("confirmed")
    return isinstance(c, dict) and bool(str(c.get("by") or "").strip()) and bool(str(c.get("when") or "").strip())


def unconfirmed(record, legacy=None) -> dict | None:
    """The record of a DOI no person here has confirmed, or None."""
    found = of(record, legacy)
    return found if found and not is_confirmed(found) else None


def came_with(record, legacy=None) -> list[str]:
    """The details filled in from an unconfirmed DOI's record that still hold what was filled in."""
    found = unconfirmed(record, legacy)
    if not found:
        return []
    csl = details(record)
    filled = found.get("filled") if isinstance(found.get("filled"), dict) else {}
    return sorted(k for k, v in filled.items() if csl.get(k) == v)


def carry(record, legacy=None) -> dict:
    """A record's details to copy into another reference, library or document: with the record of how
    its DOI came (legacy put in), and without one about another DOI."""
    csl = copy.deepcopy(details(record))
    found = of(record, legacy)
    if found is not None:
        csl[DOI_FOUND] = found
    else:
        csl.pop(DOI_FOUND, None)
    return csl


def _outside_record(found: dict) -> dict:
    rec = {k: copy.deepcopy(found[k]) for k in KEYS if k in found and k != "confirmed"}
    if found.get("confirmed"):
        rec["confirmed"] = True   # (confirmed by someone: never who or when outside the app)
    return rec


def outside(csl: dict, legacy=None) -> dict:
    """A record's details as they leave the app (an export, a shared copy, a web page): an unconfirmed
    record of its DOI kept, a confirmed one as "confirmed": true (no person, no time), none about
    another DOI; only the record's own keys (KEYS)."""
    out = dict(details(csl))
    found = of(out, legacy)
    out.pop(DOI_FOUND, None)
    if found is not None:
        out[DOI_FOUND] = _outside_record(found)
    return out


def imported(csl: dict, own=None, own_legacy=None) -> dict:
    """An imported item's details (from a file, a co-author's copy, another app) as the app takes them
    in: the file's record of its DOI kept with its "confirmed" read as true (confirmed somewhere else:
    it confirms nothing here). own: this app's reference the item is merged into, when there is one:
    when it holds the item's DOI, its own record stays (or none: a DOI typed here, or that came with
    the paper, is never given a record by a file)."""
    out = dict(csl or {})
    raw = out.pop(DOI_FOUND, None)
    doi = _norm(out.get("DOI"))
    if own is not None and doi and _norm(details(own).get("DOI")) == doi:
        mine = of(own, own_legacy)
        if mine is not None:
            out[DOI_FOUND] = mine
        return out
    if raw is None:
        return out
    found = of({**out, DOI_FOUND: raw})
    if found is not None:
        out[DOI_FOUND] = _outside_record(found)
    return out


def fill(have: dict, fill_in: dict) -> dict:
    """The details an import or a lookup fills into a reference's (have: its details), with the rule
    applied: a record of how a DOI came only when the same fill brings that DOI (read as imported),
    never onto a DOI the reference holds already."""
    out = dict(fill_in or {})
    if DOI_FOUND not in out:
        return out
    raw = out.pop(DOI_FOUND)
    doi = _norm(out.get("DOI"))
    if not doi or _norm(details(have).get("DOI")) == doi:
        return out   # (no DOI with it, or one the reference holds already: its own record, or none, stays)
    got = imported({**out, DOI_FOUND: raw})
    if DOI_FOUND in got:
        out[DOI_FOUND] = got[DOI_FOUND]
    return out


def follow(record, changes: dict, legacy=None) -> dict:
    """The changes an app makes to a record's details (a repair's rows taken: the registry's DOI for
    it, an alias or a version's DOI, the DOI written otherwise), with the record of how its DOI came
    following the DOI: when the record holds a DOI an app found that no person has confirmed and the
    changes put another DOI in its place, the record moves to the new DOI, still unconfirmed, with
    what it filled in (the new DOI came from the unconfirmed one: an alias of the wrong paper is the
    same wrong paper; cross-app check of 22 Dec 2026, M1). The same DOI written otherwise (a tidy)
    keeps it as it is. A confirmed record, or none, isn't moved: that DOI was a person's. A DOI a
    person types into the details isn't such a change, and callers don't pass it here: it is the
    person's own. The changes as they are otherwise (a copy)."""
    out = dict(changes or {})
    if "DOI" not in out or DOI_FOUND in out:
        return out
    new = _norm(out.get("DOI"))
    found = unconfirmed(record, legacy)
    if not new or found is None or _norm(found.get("doi")) == new:
        return out
    moved = {k: copy.deepcopy(v) for k, v in found.items() if k != "confirmed"}
    moved["doi"] = str(out["DOI"])
    out[DOI_FOUND] = moved
    return out


# CSL JSON: the record under the item's "custom" object (the one place the CSL schema, csl-data.json,
# allows an app's own data: "additionalProperties" is false on an item; cross-app check of 22 Dec 2026,
# minor b), read from there and from the item's own DOI_FOUND key (written by labapp until then, and by
# archive a4917cd)
CUSTOM = "custom"


def json_out(item: dict) -> dict:
    """A CSL JSON item as a file holds it: a record at DOI_FOUND (outside's form) moved, encoded, into
    item["custom"][FIELD]; nothing else changed."""
    if DOI_FOUND not in (item or {}):
        return item
    out = dict(item)
    found = out.pop(DOI_FOUND)
    if isinstance(found, dict) and found:
        custom = dict(out[CUSTOM]) if isinstance(out.get(CUSTOM), dict) else {}
        custom[FIELD] = encode(found)
        out[CUSTOM] = custom
    return out


def json_in(item: dict) -> dict:
    """A CSL JSON item as a file holds it, the record of how its DOI came read from both places (the
    item's "custom" object and its own DOI_FOUND key): only one that names the item's DOI counts, and
    when both do and they disagree, the unconfirmed one (a file's "confirmed" confirms nothing anyway:
    imported). "custom" keeps whatever else it holds; dropped when that was all."""
    if not isinstance(item, dict):
        return item
    out = dict(item)
    custom = out.get(CUSTOM)
    in_custom = isinstance(custom, dict) and FIELD in custom
    if not in_custom and DOI_FOUND not in out:
        return item
    if in_custom:
        rest = {k: v for k, v in custom.items() if k != FIELD}
        if rest:
            out[CUSTOM] = rest
        else:
            out.pop(CUSTOM)
    raw = [r for r in (out.pop(DOI_FOUND, None), custom.get(FIELD) if in_custom else None) if _present(r)]
    read = [of({"DOI": out.get("DOI"), DOI_FOUND: r}) for r in raw]
    read = [r for r in read if r is not None]
    if not read:
        return out
    pick = sorted(read, key=lambda r: (r.get("by") == UNREADABLE, bool(r.get("confirmed"))))[0]   # (unconfirmed first)
    return imported({**out, DOI_FOUND: pick})


def merged(refs: list, csl: dict) -> dict:
    """The details a merge keeps (csl, its DOI from any of refs: records whose details carry their
    record, carry()) with the record of how that DOI came: unconfirmed when it was unconfirmed on any
    side (the details that came with it on any side, while they still hold that value), else
    confirmed when any side's is, else none."""
    out = dict(csl or {})
    out.pop(DOI_FOUND, None)
    doi = _norm(out.get("DOI"))
    if not doi:
        return out
    found = [f for f in (of(r) for r in refs or []) if f and _norm(f.get("doi")) == doi]
    if not found:
        return out
    open_ = [f for f in found if not is_confirmed(f)]
    if open_:
        rec = copy.deepcopy(open_[0])
        filled = {}
        for f in open_:
            for k, v in (f.get("filled") or {}).items() if isinstance(f.get("filled"), dict) else ():
                if out.get(k) == v:
                    filled[k] = v
        rec["filled"] = filled
        out[DOI_FOUND] = rec
    else:
        out[DOI_FOUND] = copy.deepcopy(found[0])
    return out
