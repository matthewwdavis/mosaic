"""A hold the audit found from evidence (a reference's PDF, the publisher's page) that travels with the
reference, so an app that hasn't the evidence (prose has no PDFs; another computer may not hold the
file) still holds the mark (the scope of more sources of evidence, 23 Dec 2026, Q2a). labapp owns the
rule; the apps write what verify.audit says (verify.held_changes) and copy the details as they copy any.

The record is kept in the reference's details, under a private CSL key, as doifound keeps how a found
DOI came (the same two places: a library reference's csl, a document's copy itself):

    csl["_archive_evidence_held"] = {"v": 1, "holds": [{"id": "pdf-differs" | "page-differs" | "pdf-title-case",
                                                         "field", "kind": "pdf" | "page",
                                                         "values", "stored", "registry"}]}

Each hold is the finding the evidence gave, as the audit made it (its id, field, values and the two
values it compared): an audit that reads it makes the same finding again, with the same sig, so a
person's "set aside" made anywhere holds to it. No person's name, no time: nothing here says who or
when (an export may carry it as it is).

The rule (doifound's: the blocking reading wins, and what comes from elsewhere never clears anything):
  - holds(record): the holds a record carries. A value that can't be read is one hold ("unreadable"):
    it blocks until a person sets it aside (it might have been one).
  - verify.audit reads them: each carried hold is its finding again ("carried": True), open until a
    person sets it aside, or until an audit given usable evidence of the same kind (a PDF of the
    record's own paper and version; a page of its own DOI) that gives that detail, which then says
    afresh whether it differs. An audit with no evidence (prose, a computer without the PDF) keeps it.
    verify.status reads them too: a marked record carrying a hold nobody set aside is "evidence-held".
  - report["held"]: the record the reference should carry after that audit (the open holds, fresh and
    carried; None: none); held_changes(record, report) gives the change for the app's change_csl, or {}
    (a report without "held", a failed audit's, changes nothing).
  - imported(csl, own) / json_in: a file's holds count (they only block); a reference's own stay; the
    two are joined, never one dropped for the other. merged(refs, csl): every side's holds.
  - outside(csl) / json_out: what leaves the app, as it is (only the record's own keys).

In an export the record is one extra field (FIELD), encoded as doifound's (JSON, keys sorted,
base64url): BibTeX and BibLaTeX "archive-evidence-held", a RIS "C8" line "archive-evidence-held
<encoded>", CSL JSON's item["custom"]["archive-evidence-held"]. Formatters and other programs ignore it."""
from __future__ import annotations

import copy
import json

from . import doifound

KEY = "_archive_evidence_held"
FIELD = "archive-evidence-held"
VERSION = 1
KINDS = ("pdf", "page")
IDS = ("pdf-differs", "page-differs", "pdf-title-case")
HOLD_KEYS = ("id", "field", "kind", "values", "stored", "registry")
UNREADABLE = "unreadable"
CUSTOM = doifound.CUSTOM


def _present(value) -> bool:
    return value not in (None, "", {}, [])


def _clean(h) -> dict | None:
    """One hold with only its own keys, or None when it isn't one."""
    if not isinstance(h, dict) or h.get("id") not in IDS or h.get("kind") not in KINDS:
        return None
    if not isinstance(h.get("field"), str) or not h["field"] or not isinstance(h.get("values"), dict):
        return None
    return {k: copy.deepcopy(h[k]) for k in HOLD_KEYS if k in h}


def _key(h: dict) -> str:
    return json.dumps(h, sort_keys=True, ensure_ascii=False)


def _read(raw) -> tuple[list[dict], bool]:
    """(the holds a kept or exported value holds, whether any of it can't be read)."""
    if not _present(raw):
        return [], False
    got = doifound.decode(raw)
    if not isinstance(got, dict):
        return [], True
    items = got.get("holds")
    if not isinstance(items, list):
        return [], True
    out, bad = [], bool(got.get(UNREADABLE))
    for h in items:
        c = _clean(h)
        if c is None:
            bad = True
        else:
            out.append(c)
    return out, bad


def holds(record) -> list[dict]:
    """The holds a record carries (a library reference's details, or a document's copy itself): each
    {"id", "field", "kind", "values", "stored", "registry"}; a value, or a hold in it, that can't be read
    is one more: {"id": UNREADABLE}."""
    found, bad = _read(doifound.details(record).get(KEY))
    return union(found) + ([{"id": UNREADABLE}] if bad else [])


def union(*lists) -> list[dict]:
    """Holds joined, each once (in a fixed order)."""
    seen: dict = {}
    for lst in lists:
        for h in lst or []:
            if isinstance(h, dict) and h.get("id") == UNREADABLE:
                seen.setdefault(UNREADABLE, {"id": UNREADABLE})
                continue
            c = _clean(h)
            if c is not None:
                seen.setdefault(_key(c), c)
    return [seen[k] for k in sorted(seen)]


def record_of(items) -> dict | None:
    """The record a reference carries for these holds, or None when there are none."""
    got = union(items)
    if not got:
        return None
    out = {"v": VERSION, "holds": [h for h in got if h.get("id") != UNREADABLE]}
    if any(h.get("id") == UNREADABLE for h in got):
        out[UNREADABLE] = True
    return out


def held_changes(record, report: dict | None) -> dict:
    """The change to a record's details that an audit's report asks for ({KEY: record or None}), or {}
    when it already carries that (a report made without "held": nothing to change)."""
    if not isinstance(report, dict) or "held" not in report:
        return {}
    want = report.get("held") if isinstance(report.get("held"), dict) and report.get("held") else None
    have = doifound.details(record).get(KEY)
    if want is None:
        return {KEY: None} if _present(have) else {}
    if isinstance(have, dict) and _key(have) == _key(want):
        return {}
    return {KEY: copy.deepcopy(want)}


def outside(csl: dict) -> dict:
    """A record's details as they leave the app: the holds as they are (only their own keys), none when
    there are none."""
    out = dict(doifound.details(csl))
    rec = record_of(holds(out))
    out.pop(KEY, None)
    if rec is not None:
        out[KEY] = rec
    return out


def imported(csl: dict, own=None) -> dict:
    """An imported item's details (a file, a co-author's copy, another app's) as the app takes them in:
    its holds kept (a hold only blocks), joined with the holds of the reference it is merged into (own),
    which stay; never one side's dropped for the other's."""
    out = dict(csl or {})
    theirs = holds(out) if _present(out.get(KEY)) else []
    mine = holds(own) if own is not None else []
    out.pop(KEY, None)
    rec = record_of(union(theirs, mine))
    if rec is not None:
        out[KEY] = rec
    return out


def merged(refs: list, csl: dict) -> dict:
    """The details a merge keeps (two references made one, two devices' copies joined) with every side's
    holds (and the kept details' own)."""
    out = dict(csl or {})
    every = union(holds(out), *[holds(r) for r in refs or []])
    out.pop(KEY, None)
    rec = record_of(every)
    if rec is not None:
        out[KEY] = rec
    return out


def json_out(item: dict) -> dict:
    """A CSL JSON item as a file holds it: the record moved, encoded, into item["custom"][FIELD]."""
    if KEY not in (item or {}):
        return item
    out = dict(item)
    rec = out.pop(KEY)
    if isinstance(rec, dict) and rec:
        custom = dict(out[CUSTOM]) if isinstance(out.get(CUSTOM), dict) else {}
        custom[FIELD] = doifound.encode(rec)
        out[CUSTOM] = custom
    return out


def json_in(item: dict) -> dict:
    """A CSL JSON item as a file holds it, the record read from both places (item["custom"][FIELD] and
    the item's own KEY), both counted (joined)."""
    if not isinstance(item, dict):
        return item
    out = dict(item)
    custom = out.get(CUSTOM)
    in_custom = isinstance(custom, dict) and FIELD in custom
    if not in_custom and KEY not in out:
        return item
    raws = [out.pop(KEY, None)]
    if in_custom:
        raws.append(custom.get(FIELD))
        rest = {k: v for k, v in custom.items() if k != FIELD}
        if rest:
            out[CUSTOM] = rest
        else:
            out.pop(CUSTOM)
    every = union(*[holds({KEY: r}) for r in raws if _present(r)])
    rec = record_of(every)
    if rec is not None:
        out[KEY] = rec
    return out
