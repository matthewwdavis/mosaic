"""History's Combine for figures: the changes made in another draft (or in a copy of the figure)
since the two parted, brought into this one, three ways (figurediff.py's matching by id).

The three states: `base` (the checkpoint both came from: History's `ancestor`), `mine` (this
figure, as it is) and `theirs` (the other draft's chosen checkpoint, or the copy's newest).
Everything is matched by its id: objects (inside groups too), pages, pictures (assets),
text_styles, object_styles, swatches and symbols (lists of dicts with "id"), the figure's
settings and meta (title...).

- Changed on one side only: that side's version (added or deleted there too).
- Changed on both sides the same way: once.
- Changed on both sides in different parts (moved here, restyled there): both, compared key by
  key (a group's own keys apart from its objects; within a dict such as a stroke, key by key; a
  frame number by number).
- Otherwise a conflict: the same part changed differently on each side; changed here and
  deleted there; deleted here and changed there. Each is resolved by `choices` ({key: "mine" |
  "theirs"}, "mine" by default: this figure's as it is), the whole object (or page's settings,
  picture, style, setting) taken from the side chosen.
- Where objects go: an object's container (its page, or its group) three ways too; within each
  container this figure's order, unless this figure kept the base's order there (then the
  other's); objects only one side has go after the object they follow there (before the one
  they precede, when they come first; else at the end). Pages the same way.
- A page deleted on one side while changed on the other (its settings, or an object on it added
  or changed) is a conflict of its own: its objects go with the page as chosen.
- Pictures: the result holds exactly the pictures its objects use, each three ways by asset id
  (changed differently on both sides: a conflict); one only a side that dropped it lacks comes
  from wherever it is.

`merge(base, mine, theirs, choices)` gives {"doc", "conflicts", "summary", "pictures"}: the
combined figure; the conflicts ([{"key", "what", "name", "kind", "page": {"mine", "theirs"},
"id", "item": {"mine", "theirs"}}], "what" one of object, page, picture, style, setting);
what comes in from the other side (figurediff.compare of this figure with the result); and
where each picture not this figure's comes from ({asset id: "theirs" | "base"}).
With no common past (base None) it raises CombineError rather than guess.
"""
from __future__ import annotations

import copy
import json

from . import figurediff
from .figurediff import own, same

MISSING = object()        # a key or object a side doesn't have
LISTS = {"text_styles": "Text style", "object_styles": "Object style", "swatches": "Swatch", "symbols": "Symbol"}
OWN_META = ("document_id", "modified", "saved_by", "created", "autosave")   # (this figure's own, never combined)
TYPE_WORDS = {"picture": "Picture", "shape": "Shape", "line": "Line", "group": "Group", "scalebar": "Scale bar",
              "bracket": "Bracket", "symbol": "Symbol", "equation": "Equation"}
NO_PAST = "These two don't share a past: Combine needs a common checkpoint."
HISTORY_OFF = "History is off, so a combine can't be kept. Turn it on in Settings ▸ History."   # (as HistoryService.combined says)


class CombineError(ValueError):
    """Why two figures can't be combined, in words for the person."""


# Three-way merge of plain values ----------------------------------------------------------------

def _sm(a, b) -> bool:
    if a is MISSING or b is MISSING:
        return a is b
    return same(a, b)


def merge_value(b, m, t):
    """(value, conflict): b the base, m mine, t theirs (MISSING where a side has none). Dicts key
    by key and a frame's numbers one by one, so changes to different parts both come in."""
    if _sm(m, t):
        return m, False
    if _sm(m, b):
        return t, False
    if _sm(t, b):
        return m, False
    if isinstance(m, dict) and isinstance(t, dict) and isinstance(b, dict):
        out, bad = merge_dict(b, m, t)
        return out, bool(bad)
    if (isinstance(m, list) and isinstance(t, list) and isinstance(b, list) and len(m) == len(t) == len(b)
            and all(isinstance(x, (int, float)) and not isinstance(x, bool) for x in (*m, *t, *b))):
        got = [merge_value(x, y, z) for x, y, z in zip(b, m, t)]   # (a frame: moved here, resized there)
        return [v for v, _ in got], any(c for _, c in got)
    return m, True


def merge_dict(b: dict, m: dict, t: dict, skip=()) -> tuple[dict, list]:
    """Dicts merged key by key (mine's key order first): (merged, the keys in conflict)."""
    out, bad = {}, []
    for k in list(m) + [k for k in t if k not in m] + [k for k in b if k not in m and k not in t]:
        if k in skip:
            continue
        v, c = merge_value(b.get(k, MISSING), m.get(k, MISSING), t.get(k, MISSING))
        if c:
            bad.append(k)
        if v is not MISSING:
            out[k] = v
    return out, bad


# Order ------------------------------------------------------------------------------------------

def order(b: list, m: list, t: list, members) -> list:
    """`members` in order: this figure's (m) unless it kept the base's order of the ones both have,
    then the other's (t); those only the other list has go after the one they follow there."""
    members = set(members)
    sb, sm = set(b), set(m)
    keeps_base = [x for x in m if x in sb] == [x for x in b if x in sm]
    first, second = (t, m) if keeps_base else (m, t)
    out = [x for x in first if x in members]
    placed = set(out)
    for seq in (second, b):
        for i, x in enumerate(seq):
            if x not in members or x in placed:
                continue
            at = None
            for y in reversed(seq[:i]):   # (after the one it follows there)
                if y in placed:
                    at = out.index(y) + 1
                    break
            if at is None:
                for y in seq[i + 1:]:   # (else before the one it comes before)
                    if y in placed:
                        at = out.index(y)
                        break
            if at is None:
                at = len(out)
            out.insert(at, x)
            placed.add(x)
    out += [x for x in members if x not in placed]   # (anything else, as found)
    return out


# Words ------------------------------------------------------------------------------------------

def _text_words(item: dict) -> str:
    text = item.get("text")
    if not isinstance(text, dict):
        return ""
    words = " ".join("".join(str(r.get("t", "")) for r in (p.get("runs") or [])) for p in (text.get("paragraphs") or []))
    words = " ".join(words.split())
    return words[:40] + ("…" if len(words) > 40 else "")


def object_name(item: dict, assets: dict | None = None) -> str:
    """An object in plain words: its name, else what it is (and its words, or its picture's file)."""
    kind = item.get("type")
    word = "Text" if kind == "shape" and item.get("textbox") else TYPE_WORDS.get(kind, "Object")
    if item.get("name"):
        return f"{word} “{item['name']}”"
    words = _text_words(item)
    if words:
        return f"{word} “{words}”"
    if kind == "picture":
        a = (assets or {}).get(item.get("asset")) or {}
        if a.get("name"):
            return f"{word} “{a['name']}”"
    if kind == "bracket" and item.get("label"):
        return f"{word} “{item['label']}”"
    return word


def _short(v) -> str:
    text = v if isinstance(v, str) else json.dumps(v, ensure_ascii=False)
    return text if len(text) <= 40 else text[:39] + "…"


def describe(b, v) -> str:
    """A style's or setting's value on one side, in a few words: what differs from the base."""
    if v is MISSING:
        return "Deleted"
    if isinstance(v, dict) and isinstance(b, dict):
        bits = [f"{k}: {_short(v[k])}" for k in v if k != "id" and not _sm(b.get(k, MISSING), v[k])]
        bits += [f"no {k}" for k in b if k not in v]
        return ", ".join(bits) or "As it was"
    if isinstance(v, dict):
        return ", ".join(f"{k}: {_short(x)}" for k, x in v.items() if k != "id")
    return _short(v)


def _page_name(page: dict, index: int | None) -> str:
    return f"Page “{page.get('name')}”" if page.get("name") else f"Page {(index or 0) + 1}"


# The merge --------------------------------------------------------------------------------------

def _ckey(w: dict) -> tuple:
    """An object's container: its group, else its page."""
    return ("g", w["parent"]) if w["parent"] else ("p", w["page"])


def _containers(doc: dict) -> dict:
    out: dict = {}
    for page in doc.get("pages") or []:
        out.setdefault(("p", page.get("id")), [])
        for it, pid, parent, _ in figurediff.walk(page.get("items"), page.get("id")):
            out.setdefault(("g", parent) if parent else ("p", pid), []).append(it.get("id"))
            if it.get("type") == "group":
                out.setdefault(("g", it.get("id")), [])
    return out


def _pages(doc: dict) -> dict:
    return {p.get("id"): (i, p) for i, p in enumerate(doc.get("pages") or [])}


def _page_own(page: dict) -> dict:
    return {k: v for k, v in page.items() if k != "items"}


def _touched(side_index: dict, base_index: dict, pid: str) -> bool:
    """An object on page pid added, changed or moved there on that side."""
    for iid, w in side_index.items():
        if w["page"] != pid:
            continue
        wb = base_index.get(iid)
        if wb is None or wb["page"] != pid or _ckey(wb) != _ckey(w) or not same(own(wb["item"]), own(w["item"])):
            return True
    return False


class _Merge:
    def __init__(self, base: dict, mine: dict, theirs: dict, choices: dict | None):
        self.b, self.m, self.t = base, mine, theirs
        self.choices = choices or {}
        self.conflicts: list[dict] = []
        self.ib, self.im, self.it = figurediff.index(base), figurediff.index(mine), figurediff.index(theirs)

    def choice(self, key: str) -> str:
        return "theirs" if self.choices.get(key) == "theirs" else "mine"

    def conflict(self, key, what, name, kind, page=None, ident=None, item=None, values=None) -> str:
        """A conflict listed (values: (base, mine, theirs) of a style or setting, said in words for
        each side, as it has no picture); the side chosen for it."""
        c = {"key": key, "what": what, "name": name, "kind": kind, "page": page or {"mine": None, "theirs": None},
             "id": ident, "item": item or {"mine": None, "theirs": None}}
        if values is not None:
            b, m, t = values
            c["text"] = {"mine": describe(b, m), "theirs": describe(b, t)}
        self.conflicts.append(c)
        return self.choice(key)

    # Pages -----------------------------------------------------------------------------------

    def pages(self):
        pb, pm, pt = _pages(self.b), _pages(self.m), _pages(self.t)
        self.page_own: dict = {}      # page id -> its settings in the result
        self.page_fate: dict = {}     # page id deleted on one side, changed on the other -> the side chosen
        for pid in list(pm) + [p for p in pt if p not in pm] + [p for p in pb if p not in pm and p not in pt]:
            b, m, t = pb.get(pid), pm.get(pid), pt.get(pid)
            where = {"mine": m[0] if m else None, "theirs": t[0] if t else None}
            name = _page_name((m or t or b)[1], (m or t or b)[0])
            key = f"page:{pid}"
            if m and t:
                bo = _page_own(b[1]) if b else {}
                mo, to = _page_own(m[1]), _page_own(t[1])
                got, bad = merge_dict(bo, mo, to)
                if bad or (not b and not same(mo, to)):
                    got = mo if self.conflict(key, "page", name, "changed in both", where, pid) == "mine" else to
                self.page_own[pid] = got
            elif m and not t:
                if not b:
                    self.page_own[pid] = _page_own(m[1])   # (added here)
                elif not same(_page_own(m[1]), _page_own(b[1])) or _touched(self.im, self.ib, pid):
                    side = self.conflict(key, "page", name, "changed here, deleted there", where, pid)
                    self.page_fate[pid] = side
                    if side == "mine":
                        self.page_own[pid] = _page_own(m[1])
                # (else: deleted there, unchanged here: it goes)
            elif t and not m:
                if not b:
                    self.page_own[pid] = _page_own(t[1])   # (added there)
                elif not same(_page_own(t[1]), _page_own(b[1])) or _touched(self.it, self.ib, pid):
                    side = self.conflict(key, "page", name, "deleted here, changed there", where, pid)
                    self.page_fate[pid] = side
                    if side == "theirs":
                        self.page_own[pid] = _page_own(t[1])
        ids = lambda d: [p.get("id") for p in d.get("pages") or []]   # noqa: E731
        self.page_order = order(ids(self.b), ids(self.m), ids(self.t), self.page_own)

    # Objects ---------------------------------------------------------------------------------

    def objects(self):
        self.obj: dict = {}   # id -> {"own", "box": its container (a page or a group)}
        im, it, ib = self.im, self.it, self.ib
        mine_pages, their_pages = _pages(self.m), _pages(self.t)
        for iid in list(im) + [i for i in it if i not in im] + [i for i in ib if i not in im and i not in it]:
            wb, wm, wt = ib.get(iid), im.get(iid), it.get(iid)
            key = f"object:{iid}"
            name = object_name((wm or wt or wb)["item"], (self.m if wm else self.t if wt else self.b).get("assets"))
            where = {"mine": wm["page_index"] if wm else None, "theirs": wt["page_index"] if wt else None}
            ids = {"mine": iid if wm else None, "theirs": iid if wt else None}
            take = lambda w, side: {"own": own(w["item"]), "box": _ckey(w)}   # noqa: E731
            if wm and wt:
                bo = own(wb["item"]) if wb else {}
                mo, to = own(wm["item"]), own(wt["item"])
                got, bad = merge_dict(bo, mo, to)
                if not wb and not same(mo, to):
                    bad = bad or ["all"]
                box, box_bad = merge_value(_ckey(wb) if wb else MISSING, _ckey(wm), _ckey(wt))
                if bad or box_bad:
                    side = self.conflict(key, "object", name, "changed in both", where, iid, ids)
                    self.obj[iid] = take(wm, "mine") if side == "mine" else take(wt, "theirs")
                else:
                    self.obj[iid] = {"own": got, "box": box}
            elif wm:
                if not wb:
                    self.obj[iid] = take(wm, "mine")   # (added here)
                    continue
                if wm["page"] in self.page_fate and wm["page"] not in their_pages:   # (its page deleted there: as the page goes)
                    if self.page_fate[wm["page"]] == "mine":
                        self.obj[iid] = take(wm, "mine")
                    continue
                if same(own(wm["item"]), own(wb["item"])) and _ckey(wm) == _ckey(wb):
                    continue   # (deleted there, unchanged here)
                if self.conflict(key, "object", name, "changed here, deleted there", where, iid, ids) == "mine":
                    self.obj[iid] = take(wm, "mine")
            elif wt:
                if not wb:
                    self.obj[iid] = take(wt, "theirs")   # (added there)
                    continue
                if wt["page"] in self.page_fate and wt["page"] not in mine_pages:
                    if self.page_fate[wt["page"]] == "theirs":
                        self.obj[iid] = take(wt, "theirs")
                    continue
                if same(own(wt["item"]), own(wb["item"])) and _ckey(wt) == _ckey(wb):
                    continue   # (deleted here, unchanged there)
                if self.conflict(key, "object", name, "deleted here, changed there", where, iid, ids) == "theirs":
                    self.obj[iid] = take(wt, "theirs")

    def _fix_containers(self):
        """Every object in a container the result has: a group that went, its objects where it
        was; a group in itself (each side put one in the other), as this figure has it."""
        def parent_box(gid):
            for idx in (self.im, self.it, self.ib):
                if gid in idx:
                    return _ckey(idx[gid])
            return None

        for _ in range(len(self.obj) + 2):
            changed = False
            for iid, o in self.obj.items():
                kind, cid = o["box"]
                if kind == "g" and (cid not in self.obj or self.obj[cid]["own"].get("type") != "group"):
                    o["box"] = parent_box(cid) or ("p", None)
                    changed = True
            if not changed:
                break
        for iid, o in self.obj.items():   # (cycles: groups each put in the other)
            seen, cur = {iid}, o["box"]
            while cur[0] == "g":
                if cur[1] in seen:
                    o["box"] = _ckey(self.im[iid]) if iid in self.im else ("p", None)
                    break
                seen.add(cur[1])
                cur = self.obj[cur[1]]["box"] if cur[1] in self.obj else ("p", None)

    def build(self) -> list:
        self._fix_containers()
        members: dict = {}
        for iid, o in self.obj.items():
            members.setdefault(o["box"], []).append(iid)
        cb, cm, ct = _containers(self.b), _containers(self.m), _containers(self.t)

        def items(box):
            out = []
            for iid in order(cb.get(box, []), cm.get(box, []), ct.get(box, []), members.get(box, [])):
                it = copy.deepcopy(self.obj[iid]["own"])
                if it.get("type") == "group":
                    it["items"] = items(("g", iid))
                out.append(it)
            return out

        pages = []
        for pid in self.page_order:
            page = copy.deepcopy(self.page_own[pid])
            page["items"] = items(("p", pid))
            pages.append(page)
        return pages   # (objects whose page went go with it)

    # Pictures, styles, settings ----------------------------------------------------------------

    def assets(self, doc: dict) -> tuple[dict, dict]:
        from ..model import used_assets
        ab, am, at = (d.get("assets") or {} for d in (self.b, self.m, self.t))
        out, origin = {}, {}
        for aid in sorted(used_assets(doc), key=lambda a: (a not in am, list(am).index(a) if a in am else 0, a)):
            b, m, t = ab.get(aid, MISSING), am.get(aid, MISSING), at.get(aid, MISSING)
            if m is not MISSING and t is not MISSING:
                if _sm(m, t) or _sm(t, b):
                    v = m
                elif _sm(m, b):
                    v = t
                else:
                    name = f"Picture “{(m or {}).get('name') or aid}”"
                    side = self.conflict(f"picture:{aid}", "picture", name, "changed in both",
                                         self._used_page(aid), aid, self._used_item(aid))
                    v = m if side == "mine" else t
            else:
                v = m if m is not MISSING else t if t is not MISSING else b
            if v is MISSING:
                continue   # (nowhere: validate says so)
            out[aid] = copy.deepcopy(v)
            if not (m is not MISSING and _sm(v, m)):
                origin[aid] = "theirs" if t is not MISSING and _sm(v, t) else "base"
        return out, origin

    def _used_item(self, aid):
        def first(doc):
            for page in doc.get("pages") or []:
                for it, *_ in figurediff.walk(page.get("items"), page.get("id")):
                    if it.get("type") == "picture" and it.get("asset") == aid:
                        return it.get("id")
            return None
        return {"mine": first(self.m), "theirs": first(self.t)}

    def _used_page(self, aid):
        items = self._used_item(aid)
        return {"mine": self.im[items["mine"]]["page_index"] if items["mine"] else None,
                "theirs": self.it[items["theirs"]]["page_index"] if items["theirs"] else None}

    def lists(self, doc: dict):
        for name, word in LISTS.items():
            lb, lm, lt = (d.get(name) for d in (self.b, self.m, self.t))
            if lb is None and lm is None and lt is None:
                continue
            by = [{x.get("id"): x for x in (lst or []) if isinstance(x, dict)} for lst in (lb, lm, lt)]
            db, dm, dt = by
            keep: dict = {}
            for sid in list(dm) + [s for s in dt if s not in dm] + [s for s in db if s not in dm and s not in dt]:
                b, m, t = db.get(sid, MISSING), dm.get(sid, MISSING), dt.get(sid, MISSING)
                label = f"{word} “{((m if m is not MISSING else t if t is not MISSING else b) or {}).get('name') or sid}”"
                key = f"{name}:{sid}"
                if m is not MISSING and t is not MISSING:
                    got, bad = merge_dict(b if b is not MISSING else {}, m, t)
                    if bad or (b is MISSING and not same(m, t)):
                        got = m if self.conflict(key, "style", label, "changed in both", ident=sid, values=(b, m, t)) == "mine" else t
                    keep[sid] = got
                elif m is not MISSING:
                    if b is MISSING:
                        keep[sid] = m
                    elif not same(m, b):
                        if self.conflict(key, "style", label, "changed here, deleted there", ident=sid, values=(b, m, t)) == "mine":
                            keep[sid] = m
                elif t is not MISSING:
                    if b is MISSING:
                        keep[sid] = t
                    elif not same(t, b):
                        if self.conflict(key, "style", label, "deleted here, changed there", ident=sid, values=(b, m, t)) == "theirs":
                            keep[sid] = t
            ids = lambda lst: [x.get("id") for x in (lst or []) if isinstance(x, dict)]   # noqa: E731
            got = [copy.deepcopy(keep[s]) for s in order(ids(lb), ids(lm), ids(lt), keep)]
            if got or lm is not None:
                doc[name] = got
            else:
                doc.pop(name, None)

    def settings(self, doc: dict):
        handled = {"pages", "assets", "meta", "mosaic", *LISTS}
        # The figure's settings, key by key
        sb, sm, st = (d.get("settings") for d in (self.b, self.m, self.t))
        if isinstance(sm, dict) and isinstance(st, dict):
            sb = sb if isinstance(sb, dict) else {}
            out = {}
            for k in list(sm) + [k for k in st if k not in sm] + [k for k in sb if k not in sm and k not in st]:
                v, bad = merge_value(sb.get(k, MISSING), sm.get(k, MISSING), st.get(k, MISSING))
                if bad:
                    side = self.conflict(f"settings:{k}", "setting", f"The figure's setting “{k}”", "changed in both", ident=k,
                                         values=(sb.get(k, MISSING), sm.get(k, MISSING), st.get(k, MISSING)))
                    v = sm.get(k, MISSING) if side == "mine" else st.get(k, MISSING)
                if v is not MISSING:
                    out[k] = v
            doc["settings"] = out
        # Its meta (the title...), this figure's own keys kept
        mb, mm, mt = ((d.get("meta") or {}) for d in (self.b, self.m, self.t))
        meta = dict(mm)
        for k in [k for k in list(mm) + [k for k in mt if k not in mm] + [k for k in mb if k not in mm and k not in mt]
                  if k not in OWN_META]:
            v, bad = merge_value(mb.get(k, MISSING), mm.get(k, MISSING), mt.get(k, MISSING))
            if bad:
                label = "The figure's title" if k == "title" else f"The figure's “{k}”"
                side = self.conflict(f"meta:{k}", "setting", label, "changed in both", ident=k,
                                     values=(mb.get(k, MISSING), mm.get(k, MISSING), mt.get(k, MISSING)))
                v = mm.get(k, MISSING) if side == "mine" else mt.get(k, MISSING)
            if v is MISSING:
                meta.pop(k, None)
            else:
                meta[k] = v
        doc["meta"] = meta
        # Anything else the figure holds, as a whole
        for k in [k for k in list(self.m) + [k for k in self.t if k not in self.m] if k not in handled and k != "settings"]:
            v, bad = merge_value(self.b.get(k, MISSING), self.m.get(k, MISSING), self.t.get(k, MISSING))
            if bad:
                side = self.conflict(f"doc:{k}", "setting", f"The figure's “{k}”", "changed in both", ident=k,
                                     values=(self.b.get(k, MISSING), self.m.get(k, MISSING), self.t.get(k, MISSING)))
                v = self.m.get(k, MISSING) if side == "mine" else self.t.get(k, MISSING)
            if v is MISSING:
                doc.pop(k, None)
            else:
                doc[k] = copy.deepcopy(v)


def let_go(doc: dict) -> None:
    """What deleting by hand leaves, for objects the combine took away: a line's end linked to an
    object no longer there is let go where it is, a label attached to a panel no longer there is
    detached, and an area fill none of whose lines and shapes are left goes too (as the editor's
    Delete and its links' follow-up do: main.js deleteSelection, canvas.js)."""
    def walk(items):
        for it in items or []:
            if isinstance(it, dict):
                yield it
                if it.get("type") == "group":
                    yield from walk(it.get("items"))

    def prune(items, ids):
        kept = []
        for it in items or []:
            if not isinstance(it, dict):
                kept.append(it)
                continue
            if it.get("geom") == "region" and (it.get("region") or {}).get("items") \
                    and not any(i in ids for i in it["region"]["items"]):
                continue
            if it.get("type") == "group":
                it["items"] = prune(it.get("items"), ids)
            kept.append(it)
        return kept

    pages = [p for p in doc.get("pages") or [] if isinstance(p, dict)]
    while True:
        ids = {it.get("id") for p in pages for it in walk(p.get("items"))}
        before = len(ids)
        for p in pages:
            p["items"] = prune(p.get("items"), ids)
        ids = {it.get("id") for p in pages for it in walk(p.get("items"))}
        if len(ids) == before:
            break
    for p in pages:
        for it in walk(p.get("items")):
            for k in ("start_link", "end_link"):
                # (on a fused outline whose group is gone but not the object there: the editor puts it on that)
                if isinstance(it.get(k), dict) and it[k].get("item") not in ids and it[k].get("on") not in ids:
                    del it[k]
            if isinstance(it.get("attach"), dict) and it["attach"].get("to") not in ids:
                del it["attach"]


# Where a callout's objects are follows from what it joins (ui/js/callout.js draws them again after a
# combine), so it isn't a change of its own: each side moving another panel of one isn't a conflict
_PLACE = ("type", "geom", "frame", "points", "path", "adj", "curve", "rot", "flip_h", "flip_v", "crop", "mask")
# (and where a frame's title tabs and the outline round them are, from the frame: ui/js/tabs.js)
_TAB_PLACE = (*_PLACE, "rounding")


def _dressed(item: dict, was: dict | None, now: dict | None) -> None:
    """A title tab whose fill and line are its frame's (tabs.js: fillFor), in what the frame has in this figure (now)
    rather than in its own (was): which colour that is isn't a change of the tab's."""
    if not (isinstance(was, dict) and isinstance(now, dict) and isinstance(item.get("tab"), dict)):
        return
    t = item["tab"]

    def fill(seen: dict):
        if isinstance(t.get("fill"), (int, float)):
            line = seen.get("line") or {}
            ink = line.get("stroke") or line.get("outline") or {}
            return {"color": ink["color"], "opacity": t["fill"], **({"swatch": ink["swatch"]} if ink.get("swatch") else {})} if ink.get("color") else None
        return seen.get("fill")
    if t.get("fill") != "own" and _sm(item.get("fill"), fill(was)):
        item["fill"] = copy.deepcopy(fill(now))
    if t.get("join") is False and not t.get("line"):
        for k in ("stroke", "outline"):
            a, b = ((seen.get("line") or {}).get(k) for seen in (was, now))
            if _sm(item.get(k), a):
                item[k] = copy.deepcopy(b)
                if b is None and k == "outline":
                    del item[k]


def _settled(base: dict, mine: dict, theirs: dict) -> tuple[dict, dict]:
    """`base` and `theirs` with their callouts' objects and title tabs where this figure has them (or the
    base, for those it hasn't got): copies, as they are where there's neither."""
    if not any(w["item"].get("callout") or w["item"].get("tabs") for doc in (base, theirs) for w in figurediff.index(doc).values()):
        return base, theirs
    base, theirs = copy.deepcopy(base), copy.deepcopy(theirs)
    ib, im, it = (figurediff.index(d) for d in (base, mine, theirs))

    def put(to: dict, at: dict, keys) -> None:
        for k in keys:
            if k in at:
                to[k] = copy.deepcopy(at[k])
            else:
                to.pop(k, None)

    def fade(item: dict) -> dict:
        return (item.get("fill") or {}).get("gradient") or {}

    def carried(side: dict, w: dict, there) -> bool:
        """In a group that's a bracket's label, and all of that moved as one: it goes with the bracket's tip."""
        while w["parent"] in side:
            w = side[w["parent"]]
            if w["item"].get("part") != "label":
                continue
            if not (w["parent"] in side and (side[w["parent"]]["item"].get("callout") or {}).get("kind") == "bracket"):
                return False
            off = []
            for k in w["item"].get("items") or []:
                f, g = k.get("frame"), (there(k.get("id")) or {}).get("frame")
                if not (f and g):
                    return False
                off.append((f[0] - g[0], f[1] - g[1], f[2] - g[2], f[3] - g[3]))
            return all(abs(a - b) < 0.01 for o in off for a, b in zip(o, (off[0][0], off[0][1], 0, 0)))
        return False

    for side, others in ((it, (im, ib)), (ib, (im,))):
        def there(iid):
            return next((o[iid]["item"] for o in others if iid in o), None)   # noqa: B023
        rides = {iid for iid, w in side.items() if carried(side, w, there)}   # (before any of them is put anywhere)
        seen = {iid: (w["item"].get("tabs") or {}).get("seen") for iid, w in side.items() if isinstance(w["item"].get("tabs"), dict)}
        for iid, w in side.items():
            item, at = w["item"], there(iid)
            if at is None:
                continue
            box = side[w["parent"]]["item"] if w["parent"] in side else {}
            tabs = box.get("tabs") if isinstance(box.get("tabs"), dict) else {}
            if item.get("tab") and at.get("tab"):
                put(item, at, _TAB_PLACE)
                _dressed(item, seen.get(w["parent"]), ((there(w["parent"]) or {}).get("tabs") or {}).get("seen"))
                if isinstance(item["tab"], dict) and isinstance(at["tab"], dict):
                    put(item["tab"], at["tab"], ("n",))
            if isinstance(item.get("tabs"), dict) and isinstance(at.get("tabs"), dict):
                put(item["tabs"], at["tabs"], ("at", "seen"))
                put(item, at, ("rot",))
            if item.get("part") == "base" and not (tabs.get("on") and not tabs.get("hand")):
                continue   # (a frame is where it's put, unless it's one that goes round what it's for)
            # (a leader's label is where it was put; a bracket's is as far off its tip as its callout says)
            held = item.get("part") == "label" and (side[w["parent"]]["item"].get("callout") or {}).get("kind") != "bracket" if w["parent"] in side else True
            if item.get("part") and at.get("part") == item["part"] and item.get("type") != "group" and not held:
                put(item, at, _PLACE)
                if fade(item) and fade(at):
                    put(fade(item), fade(at), ("angle",))
            elif not item.get("part") and iid in rides:
                put(item, at, ("frame",))
            c, a = item.get("callout"), at.get("callout")
            if not (isinstance(c, dict) and isinstance(a, dict)):
                continue
            put(item, at, ("rot",))
            put(c, a, ("side", "way", "sides"))
            # (an end on nothing, or a frame put by hand, is where it was put, not where something else is)
            at_from, to = c.get("from") or {}, c.get("to") or {}
            follows = (to.get("on") or to.get("label")) and not to.get("hand")
            for k, keys in (("from", ("seen",) if at_from.get("on") else ()), ("area", ("angle",)), ("to", ("frame", "rot", "words") if follows else ("words",)), ("label", ("frame", "words"))):
                if isinstance(c.get(k), dict) and isinstance(a.get(k), dict):
                    put(c[k], a[k], keys)
    return base, theirs


def merge(base: dict | None, mine: dict, theirs: dict, choices: dict | None = None) -> dict:
    """The other side's changes since `base` brought into `mine` (see the module's notes):
    {"doc", "conflicts", "summary", "pictures"}."""
    if base is None:
        raise CombineError(NO_PAST)
    base, theirs = _settled(base, mine, theirs)
    mg = _Merge(base, mine, theirs, choices)
    mg.pages()
    mg.objects()
    doc = {k: copy.deepcopy(v) for k, v in mine.items() if k not in ("pages", "assets")}
    doc["pages"] = mg.build()
    let_go(doc)
    mg.settings(doc)
    mg.lists(doc)
    assets, origin = mg.assets(doc)
    # (the keys in this figure's order)
    out = {}
    for k in mine:
        if k == "pages":
            out["pages"] = doc["pages"]
        elif k == "assets":
            out["assets"] = assets
        elif k in doc:
            out[k] = doc[k]
    out.update({k: v for k, v in doc.items() if k not in out})
    out.setdefault("assets", assets)
    out.setdefault("pages", doc["pages"])
    page_of = {c["key"]: i for i, c in enumerate(mg.conflicts)}
    conflicts = sorted(mg.conflicts, key=lambda c: (
        ["page", "object", "picture", "style", "setting"].index(c["what"]),
        c["page"]["mine"] if c["page"]["mine"] is not None else (c["page"]["theirs"] if c["page"]["theirs"] is not None else 10 ** 6),
        page_of[c["key"]]))
    return {"doc": out, "conflicts": conflicts, "summary": summary(mine, out), "pictures": origin}


def summary(mine: dict, result: dict) -> dict:
    """What comes in: the result against this figure, counted ({"objects": {"added", "changed",
    "removed"}, "pages": {"added", "removed", "changed", "moved"}, "pictures": n changed,
    "settings": [names], "total"})."""
    got = figurediff.compare(mine, result)
    objects = {"added": 0, "changed": 0, "removed": 0}
    for o in got["objects"]:
        objects[o["status"]] += 1
    pages = {"added": 0, "removed": 0, "changed": 0, "moved": 0}
    for p in got["pages"]:
        if p["status"] in pages:
            pages[p["status"]] += 1
    am, ar = mine.get("assets") or {}, result.get("assets") or {}
    pictures = sum(1 for aid, a in ar.items() if aid in am and not same(a, am[aid]))
    settings = [s for s in got["settings"]]
    total = sum(objects.values()) + sum(pages.values()) + pictures + len(settings)
    return {"objects": objects, "pages": pages, "pictures": pictures, "settings": settings, "total": total}


def fingerprint(doc: dict) -> str:
    return json.dumps(doc, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
