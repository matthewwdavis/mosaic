"""Three-way merge of library files, by field, against the version both sides started from (the
last synced one). Two devices changing different references never meet here
(different files); for the same file:

- lists that are sets (folders, labels, aliases): additions from both sides, removals honoured;
- lists of objects with ids (notes, attachments, annotations, folders, labels): merged by id, each
  object by field;
- single values (csl fields, key, flags): if only one side changed, that side's; if both changed
  differently, the later `modified` wins and the other value is kept in the reference's top-level
  `conflicts` list ("changed on two devices" in the app, with a one-click choice);
- deleted on one side, changed on the other: the change wins and the reference comes back.

Nothing here asks a question or leaves conflict markers. A key both sides changed: the winner's key,
the other kept as an alias (so citations with either resolve).

Format 2 adds (format.py):
- notes (notes/<id>.json) merge by field: refs, folders and labels as sets; files by SHA-256; a body
  both devices changed merged three ways by line (merge_lines, diff3's rule: changes to different
  lines both kept); where lines clash, the later `modified` wins those lines and the other device's
  whole text goes to the note's `conflicts` ("changed on two devices", as for references);
- searches.json, feeds.json, exports.json, mirrors.json: by id, each entry by field;
- a reference's related.see_also: a set (links made on either device kept, either's removals honoured);
- an annotation's "paths" (ink) is one value, as every other annotation field.
"""
from __future__ import annotations

import copy

from . import format as fmt

SET_FIELDS = ("folders", "labels", "aliases")
ID_LISTS = ("notes", "attachments")
DICT_FIELDS = ("csl", "flags", "related", "health", "origin")
_MISSING = object()


def _same(a, b) -> bool:
    return a == b


def merge_set(base, ours, theirs) -> list:
    """A list kept as a set: both sides' additions, either side's removals (ours' order first)."""
    base, ours, theirs = list(base or []), list(ours or []), list(theirs or [])
    removed = {x for x in base if x not in ours or x not in theirs}
    out = []
    for x in ours + theirs:
        if x not in out and not (x in removed and x in base):
            out.append(x)
    return out


def _pick(field: str, base, ours, theirs, ours_later: bool, conflicts: list, loser_time: str | None):
    """One value three ways; a conflict noted when both changed it differently."""
    if _same(ours, theirs):
        return ours
    if _same(ours, base):
        return theirs
    if _same(theirs, base):
        return ours
    win, lose = (ours, theirs) if ours_later else (theirs, ours)
    conflicts.append({"field": field, "value": None if lose is _MISSING else copy.deepcopy(lose),
                      "chosen": None if win is _MISSING else copy.deepcopy(win), "modified": loser_time})
    return win


def merge_dict(base, ours, theirs, prefix: str, ours_later: bool, conflicts: list, loser_time: str | None) -> dict:
    """A dict merged field by field (a field taken out on one side and unchanged on the other is out)."""
    base, ours, theirs = base or {}, ours or {}, theirs or {}
    out = {}
    for k in list(ours) + [k for k in theirs if k not in ours] + [k for k in base if k not in ours and k not in theirs]:
        v = _pick(f"{prefix}{k}", base.get(k, _MISSING), ours.get(k, _MISSING), theirs.get(k, _MISSING), ours_later, conflicts, loser_time)
        if v is not _MISSING:
            out[k] = v
    return out


def merge_by_id(base, ours, theirs, prefix: str = "", ours_later: bool = True, conflicts: list | None = None,
                loser_time: str | None = None) -> list:
    """Lists of objects with ids merged by id, each object by field. An object removed on one side
    stays removed unless the other side changed it."""
    conflicts = [] if conflicts is None else conflicts
    idx = lambda xs: {x.get("id"): x for x in xs or [] if isinstance(x, dict)}   # noqa: E731
    b, o, t = idx(base), idx(ours), idx(theirs)
    order = [x.get("id") for x in ours or [] if isinstance(x, dict)]
    order += [i for i in (x.get("id") for x in theirs or [] if isinstance(x, dict)) if i not in order]
    out = []
    for i in order:
        bi, oi, ti = b.get(i), o.get(i), t.get(i)
        if oi is not None and ti is not None:
            later = ours_later
            if "modified" in oi and "modified" in ti and oi["modified"] != ti["modified"]:
                later = oi["modified"] > ti["modified"]
            out.append(merge_dict(bi, oi, ti, f"{prefix}{i}.", later, conflicts, loser_time))
        elif oi is not None:   # (only ours has it: new on ours, or removed on theirs)
            if bi is None or bi != oi:
                out.append(oi)
        elif ti is not None:
            if bi is None or bi != ti:
                out.append(ti)
    return out


def _changed_besides(ref: dict, base: dict) -> bool:
    """Whether a reference changed from base in anything but its times and its Trash mark."""
    skip = ("modified", "deleted", "conflicts")
    return {k: v for k, v in ref.items() if k not in skip} != {k: v for k, v in base.items() if k not in skip}


def merge_ref(base: dict | None, ours: dict | None, theirs: dict | None, *, keep_found: bool = True) -> tuple[dict | None, list]:
    """A reference merged three ways: (merged, the conflicts found). None in: that side has no file
    (removed for good, or not yet made); None out: removed. keep_found (a sync's merge): a found DOI's
    record either side held comes with the merged DOI (_keep_found); False for a step taken back
    (store.revert, restore_to: what the step changed goes back exactly, a found DOI's record with it)."""
    if ours is None and theirs is None:
        return None, []
    if ours is None or theirs is None:
        side = theirs if ours is None else ours
        if base is not None and side == base:
            return None, []          # removed on one side, not changed on the other: removed
        return copy.deepcopy(side), []   # changed (or new) on the side that has it: kept
    base = base or {}
    ours, theirs = fmt.normalise_ref(ours), fmt.normalise_ref(theirs)
    base_n = fmt.normalise_ref(base) if base else {}
    ours_later = str(ours.get("modified") or "") >= str(theirs.get("modified") or "")
    loser_time = theirs.get("modified") if ours_later else ours.get("modified")
    conflicts: list = []
    out: dict = {}
    keys = list(ours) + [k for k in theirs if k not in ours] + [k for k in base_n if k not in ours and k not in theirs]
    for k in keys:
        b, o, t = base_n.get(k, _MISSING), ours.get(k, _MISSING), theirs.get(k, _MISSING)
        if k in SET_FIELDS:
            out[k] = merge_set(None if b is _MISSING else b, None if o is _MISSING else o, None if t is _MISSING else t)
        elif k in ID_LISTS:
            out[k] = merge_by_id(None if b is _MISSING else b, None if o is _MISSING else o, None if t is _MISSING else t,
                                 f"{k}.", ours_later, conflicts, loser_time)
        elif k == "related":
            out[k] = _merge_related(None if b is _MISSING else b, None if o is _MISSING else o, None if t is _MISSING else t,
                                    ours_later, conflicts, loser_time)
        elif k in DICT_FIELDS:
            out[k] = merge_dict(None if b is _MISSING else b, None if o is _MISSING else o, None if t is _MISSING else t,
                                f"{k}.", ours_later, conflicts, loser_time)
        elif k == "modified":
            out[k] = max(str(ours.get(k) or ""), str(theirs.get(k) or ""))
        elif k == "conflicts":
            continue
        elif k == "deleted":
            continue
        else:
            v = _pick(k, b, o, t, ours_later, conflicts, loser_time)
            if v is not _MISSING:
                out[k] = v
    # The Trash: deleted on one side and changed on the other, the change wins (back from the Trash)
    o_del, t_del, b_del = ours.get("deleted"), theirs.get("deleted"), base_n.get("deleted") if base_n else None
    if o_del and not t_del and not b_del and base_n and _changed_besides(theirs, base_n):
        out["deleted"] = None
    elif t_del and not o_del and not b_del and base_n and _changed_besides(ours, base_n):
        out["deleted"] = None
    else:
        d_conf: list = []
        out["deleted"] = _pick("deleted", b_del, o_del, t_del, ours_later, d_conf, loser_time)
        if out["deleted"] is _MISSING:
            out["deleted"] = None
    if keep_found:
        conflicts = _keep_held(out, ours, theirs, conflicts)
    # A key both sides changed: the winner's, the other an alias
    for c in conflicts:
        if c["field"] == "key" and c["value"] and c["value"] not in out.get("aliases", []) and c["value"] != out.get("key"):
            out.setdefault("aliases", []).append(c["value"])
    conflicts = [c for c in conflicts if c["field"] != "key"]
    kept = merge_by_id(base_n.get("conflicts") if base_n else None, ours.get("conflicts"), theirs.get("conflicts"))
    for c in conflicts:
        c["id"] = "c" + fmt.new_id("ref")[1:]
        kept.append(c)
    if kept:
        out["conflicts"] = kept
    if keep_found:
        _keep_found(out, ours, theirs)
    return out, conflicts


def _keep_held(out: dict, ours: dict, theirs: dict, conflicts: list) -> list:
    """Holds found from evidence (evidencehold) after a sync's merge whose two sides both changed them: every
    hold either side carries (a hold only blocks: one device's audit never drops the other's), and no
    conflict to show for it. One side's change alone (a hold found, or cleared by a fresh audit with usable
    evidence) is the merge's as any field's."""
    from . import evidencehold
    field = "csl." + evidencehold.KEY
    if not any(c.get("field") == field for c in conflicts):
        return conflicts
    csl = out.get("csl") if isinstance(out.get("csl"), dict) else None
    if csl is not None:
        rec = evidencehold.record_of(evidencehold.union(evidencehold.holds(ours), evidencehold.holds(theirs)))
        csl.pop(evidencehold.KEY, None)
        if rec is not None:
            csl[evidencehold.KEY] = rec
    return [c for c in conflicts if c.get("field") != field]


def _keep_found(out: dict, ours: dict, theirs: dict) -> None:
    """How the merged DOI came (doifound), after a merge that took the DOI from one device and the record
    of how a DOI came from the other (cross-app re-check 7 of 22 Dec 2026: a DOI an app moved on one device,
    a person's confirmation of the old DOI on the other, gave the moved DOI with the old DOI's record, and
    the moved DOI read as typed, free), or that put together two halves of a record dropped one place on
    each device (an older build's old place, health.doi_found, on one; the details' on the other). When the
    merged details hold no record of their own DOI and either side held one of that DOI (in either place),
    it comes with it: an unconfirmed one when either side's is (unconfirmed wins), else the confirmed one.
    A merged record of the merged DOI is the merge's choice and stays. Never for a step taken back (merge_ref
    keep_found=False: store.revert and restore_to put back exactly what the step changed; 0904bf7 asked that
    every side holding the DOI hold a record instead, which let one device's lost record free the other's:
    archive's test_a_sync_merge_keeps_the_record_of_the_doi_it_keeps; the blocking rule wins)."""
    from . import doifound
    csl = out.get("csl") if isinstance(out.get("csl"), dict) else None
    doi = doifound._norm((csl or {}).get("DOI"))
    if not doi:
        return

    def legacy(r):
        health = (r or {}).get("health")
        return health.get("doi_found") if isinstance(health, dict) else None
    if doifound.of(out, legacy(out)) is not None:
        return
    held = [f for f in (doifound.of(r, legacy(r)) for r in (ours, theirs)) if f and doifound._norm(f.get("doi")) == doi]
    if held:
        csl[doifound.DOI_FOUND] = copy.deepcopy(next((f for f in held if not doifound.is_confirmed(f)), held[0]))


def _merge_related(base, ours, theirs, ours_later: bool, conflicts: list, loser_time) -> dict:
    """related: by field, see_also as a set."""
    base, ours, theirs = base or {}, ours or {}, theirs or {}
    strip = lambda d: {k: v for k, v in d.items() if k != "see_also"}   # noqa: E731
    out = merge_dict(strip(base), strip(ours), strip(theirs), "related.", ours_later, conflicts, loser_time)
    if any("see_also" in d for d in (base, ours, theirs)):
        out["see_also"] = merge_set(base.get("see_also"), ours.get("see_also"), theirs.get("see_also"))
    return out


def _merge_doc(base, ours, theirs, field: str, empty) -> dict | None:
    if ours is None and theirs is None:
        return None
    base, ours, theirs = base or empty(), ours or empty(), theirs or empty()
    out = merge_dict({k: v for k, v in base.items() if k != field}, {k: v for k, v in ours.items() if k != field},
                     {k: v for k, v in theirs.items() if k != field}, "", True, [], None)
    out[field] = merge_by_id(base.get(field), ours.get(field), theirs.get(field))
    return out


def merge_folders(base, ours, theirs) -> dict | None:
    """folders.json merged: folders by id, each by field (name, parent, order)."""
    out = _merge_doc(base, ours, theirs, "folders", fmt.empty_folders)
    if out is not None:   # (a folder whose parent went: to the top level)
        ids = {f["id"] for f in out["folders"]}
        for f in out["folders"]:
            if f.get("parent") is not None and f["parent"] not in ids:
                f["parent"] = None
    return out


def merge_labels(base, ours, theirs) -> dict | None:
    return _merge_doc(base, ours, theirs, "labels", fmt.empty_labels)


def merge_dismissed(base, ours, theirs) -> dict | None:
    """dismissed.json merged: papers put away on either device stay put away, one brought back on
    either is back (by id, which is made from the paper's DOI or OpenAlex id, so the same paper put
    away on two devices is one entry)."""
    out = _merge_doc(base, ours, theirs, "dismissed", fmt.empty_dismissed)
    if out is not None:
        out["dismissed"] = sorted(out["dismissed"], key=lambda d: str(d.get("id")))
    return out


def merge_annotations(base, ours, theirs) -> dict | None:
    return _merge_doc(base, ours, theirs, "annotations", fmt.empty_annotations)


# Notes (format 2) ---------------------------------------------------------------------------------------------

def _hunks(base: list[str], side: list[str]) -> list[tuple[int, int, list[str]]]:
    """Where a side changed the base: (base start, base end, the side's lines in their place)."""
    import difflib
    sm = difflib.SequenceMatcher(None, base, side, autojunk=False)
    return [(i1, i2, side[j1:j2]) for tag, i1, i2, j1, j2 in sm.get_opcodes() if tag != "equal"]


def merge_lines(base: str, ours: str, theirs: str, ours_wins: bool = True) -> tuple[str, bool]:
    """Text both sides changed, merged three ways by line (diff3's rule): changes to different lines
    are both kept; changes that touch or overlap clash, and there the winner's lines are taken
    (ours_wins). (merged text, whether any lines clashed)."""
    b = (base or "").splitlines(keepends=True)
    o = (ours or "").splitlines(keepends=True)
    t = (theirs or "").splitlines(keepends=True)
    if o == t:
        return ours or "", False
    if o == b:
        return theirs or "", False
    if t == b:
        return ours or "", False
    hunks = sorted([(i1, i2, rep, 0) for i1, i2, rep in _hunks(b, o)] + [(i1, i2, rep, 1) for i1, i2, rep in _hunks(b, t)],
                   key=lambda h: (h[0], h[1], h[3]))
    out: list[str] = []
    pos, clashed, k = 0, False, 0
    while k < len(hunks):
        group = [hunks[k]]
        lo, hi = hunks[k][0], hunks[k][1]
        k += 1
        while k < len(hunks) and hunks[k][0] <= hi:   # (touching or overlapping: one group)
            group.append(hunks[k])
            hi = max(hi, hunks[k][1])
            k += 1
        out += b[pos:lo]
        sides = {g[3] for g in group}
        if len(sides) == 1:
            for g in group:
                out += g[2]
        else:
            def side_text(which):
                lines, at = [], lo
                for g in (x for x in group if x[3] == which):
                    lines += b[at:g[0]] + g[2]
                    at = g[1]
                return lines + b[at:hi]
            mine, other = side_text(0), side_text(1)
            if mine == other:
                out += mine
            else:
                clashed = True
                out += mine if ours_wins else other
        pos = hi
    out += b[pos:]
    return "".join(out), clashed


def _merge_files_list(base, ours, theirs) -> list:
    """A note's "files" ([{"sha256", ...}]) merged by SHA-256."""
    key = lambda xs: [{**x, "id": x.get("sha256")} for x in xs or [] if isinstance(x, dict)]   # noqa: E731
    got = merge_by_id(key(base), key(ours), key(theirs))
    return [{k: v for k, v in x.items() if k != "id"} for x in got]


def merge_note(base: dict | None, ours: dict | None, theirs: dict | None) -> tuple[dict | None, list]:
    """A note merged three ways (format 2): (merged or None for removed, the conflicts found)."""
    if ours is None and theirs is None:
        return None, []
    if ours is None or theirs is None:
        side = theirs if ours is None else ours
        if base is not None and side == base:
            return None, []
        return copy.deepcopy(side), []
    base_n = fmt.normalise_note(base) if base else {}
    ours, theirs = fmt.normalise_note(ours), fmt.normalise_note(theirs)
    ours_later = str(ours.get("modified") or "") >= str(theirs.get("modified") or "")
    loser_time = theirs.get("modified") if ours_later else ours.get("modified")
    conflicts: list = []
    out: dict = {}
    keys = list(ours) + [k for k in theirs if k not in ours] + [k for k in base_n if k not in ours and k not in theirs]
    for k in keys:
        b, o, t = base_n.get(k, _MISSING), ours.get(k, _MISSING), theirs.get(k, _MISSING)
        un = lambda v: None if v is _MISSING else v   # noqa: E731
        if k in ("refs", "folders", "labels"):
            out[k] = merge_set(un(b), un(o), un(t))
        elif k == "files":
            out[k] = _merge_files_list(un(b), un(o), un(t))
        elif k == "body":
            text, clashed = merge_lines(un(b) or "", un(o) or "", un(t) or "", ours_wins=ours_later)
            out[k] = text
            if clashed:
                lose = (theirs if ours_later else ours).get("body") or ""
                conflicts.append({"field": "body", "value": lose, "chosen": text, "modified": loser_time})
        elif k == "origin":
            out[k] = merge_dict(un(b), un(o), un(t), "origin.", ours_later, conflicts, loser_time)
        elif k == "modified":
            out[k] = max(str(ours.get(k) or ""), str(theirs.get(k) or ""))
        elif k == "conflicts":
            continue
        else:
            v = _pick(k, b, o, t, ours_later, conflicts, loser_time)
            if v is not _MISSING:
                out[k] = v
    kept = merge_by_id(base_n.get("conflicts") if base_n else None, ours.get("conflicts"), theirs.get("conflicts"))
    for c in conflicts:
        c["id"] = "c" + fmt.new_id("ref")[1:]
        kept.append(c)
    if kept:
        out["conflicts"] = kept
    return out, conflicts


def merge_collection(name: str, base, ours, theirs) -> dict | None:
    """searches.json, feeds.json, exports.json or mirrors.json: entries by id, each by field."""
    return _merge_doc(base, ours, theirs, name, lambda: fmt.empty_collection(name))


COLLECTION_FILES = {v[0]: k for k, v in fmt.COLLECTIONS.items()}


def merge_json(rel: str, b, o, t, *, keep_found: bool = True) -> tuple:
    """One library file's content (read as JSON) merged three ways by its path: (merged, conflicts).
    None for a side: the file isn't there."""
    if rel.startswith("refs/"):
        return merge_ref(b, o, t, keep_found=keep_found)
    if rel.startswith("notes/"):
        return merge_note(b, o, t)
    if rel == "folders.json":
        return merge_folders(b, o, t), []
    if rel == "labels.json":
        return merge_labels(b, o, t), []
    if rel == "dismissed.json":
        return merge_dismissed(b, o, t), []
    if rel in COLLECTION_FILES:
        return merge_collection(COLLECTION_FILES[rel], b, o, t), []
    if rel.startswith("annotations/"):
        return merge_annotations(b, o, t), []
    if o is None or t is None:   # (an inbox paper turned into a reference on one side: gone)
        merged = None if (o is None and t == b) or (t is None and o == b) or rel.startswith("inbox/") else (o if o is not None else t)
        return merged, []
    if isinstance(o, dict) and isinstance(t, dict):
        return merge_dict(b if isinstance(b, dict) else {}, o, t, "", True, [], None), []
    return o, []


# Whole library files (the sync's merge of two devices' checkpoints) ----------------------------------------

def _load(data: bytes | None):
    import json
    return json.loads(data.decode("utf-8")) if data else None


def merge_file(rel: str, base: bytes | None, ours: bytes | None, theirs: bytes | None) -> tuple[bytes | None, list]:
    """One library file (its path, and its bytes as the last agreed version, this device and the
    other have it; None: not there) merged three ways: (the merged bytes or None for removed, the
    conflicts found: a reference's "changed on two devices"). Nothing is ever left half merged: a
    file that can't be read as JSON goes with the side that changed it (this device's when both did)."""
    if ours == theirs:
        return ours, []
    if ours == base:
        return theirs, []
    if theirs == base:
        return ours, []
    if rel.endswith(".json"):
        try:
            b, o, t = _load(base), _load(ours), _load(theirs)
        except ValueError:
            b = o = t = _MISSING
        if o is not _MISSING:
            merged, conflicts = merge_json(rel, b, o, t)
            return (None if merged is None else fmt.dumps(merged).encode("utf-8")), conflicts
    return (ours if ours is not None else theirs), []


def set_field(ref: dict, field: str, value) -> dict:
    """A conflict's field ("csl.title", "flags.read", "notes.<id>.text", "key"; a note's "body") set
    to a value in a reference or a note (None takes it out): the "use the other device's" choice."""
    parts = field.split(".")
    target = ref
    for i, part in enumerate(parts[:-1]):
        if isinstance(target, list):
            target = next((x for x in target if isinstance(x, dict) and x.get("id") == part), None)
        else:
            target = target.setdefault(part, [] if part in ID_LISTS and i == 0 else {})
        if target is None:
            return ref
    last = parts[-1]
    if isinstance(target, dict):
        if value is None and last not in ("deleted",):
            target.pop(last, None)
        else:
            target[last] = copy.deepcopy(value)
    return ref
