"""What changed between two of a figure's states, object by object (History's Compare, and the
three-way Combine in figurecombine.py).

Objects are matched by their id (item["id"], kept by every edit: moving, restyling, grouping
and ungrouping (the objects keep theirs; a group made gets a new one and goes when ungrouped),
replacing a picture's file (its asset changes, its id doesn't), moving to another page; a copy
made by Duplicate or Paste is a new object with a new id). Objects inside groups are matched
too, each where it is. Pages are matched by their id too.

`index(doc)` lists every object with where it is; `changes(a, b, assets_a, assets_b)` says how
one object changed (a list of kinds, in the order KINDS gives); `compare(a, b)` the whole of it:
pages added, removed, moved, changed, and every object added, removed or changed.
"""
from __future__ import annotations

import json
import math

# How an object changed, in the order they're listed (the words the Compare window uses are the app's)
KINDS = ("moved", "resized", "turned", "picture", "text", "restyled", "order", "renamed")
GEOMETRY = {"frame", "points", "rot", "flip_h", "flip_v", "crop", "scale"}
# (not how an object looks: what it is, its words, its file, and what the editor keeps for itself,
# such as the crop and scale a picture had before its file changed size, to put back on request, or
# the point a group turns about)
SKIP = GEOMETRY | {"text", "asset", "page_index", "name", "id", "measured", "before_reload", "pivot"}
EPS = 1e-6


def walk(items, page: str, parent: str | None = None):
    """(item, page id, parent group id or None, position in its container) for every object,
    depth first, groups included."""
    for i, it in enumerate(items or []):
        if not isinstance(it, dict):
            continue
        yield it, page, parent, i
        if it.get("type") == "group":
            yield from walk(it.get("items"), page, it.get("id"))


def index(doc: dict) -> dict:
    """{object id: {"item", "page" (its page's id), "page_index", "parent", "pos"}}."""
    out: dict = {}
    for pi, page in enumerate(doc.get("pages") or []):
        for it, pid, parent, pos in walk(page.get("items"), page.get("id"), None):
            iid = it.get("id")
            if iid and iid not in out:
                out[iid] = {"item": it, "page": pid, "page_index": pi, "parent": parent, "pos": pos}
    return out


def own(item: dict) -> dict:
    """An object without what belongs to its children (a group's objects are compared each on
    their own)."""
    return {k: v for k, v in item.items() if not (k == "items" and item.get("type") == "group")}


def _same(a, b) -> bool:
    if isinstance(a, (int, float)) and isinstance(b, (int, float)) and not isinstance(a, bool) and not isinstance(b, bool):
        return math.isclose(a, b, rel_tol=0, abs_tol=EPS)
    if isinstance(a, list) and isinstance(b, list):
        return len(a) == len(b) and all(_same(x, y) for x, y in zip(a, b))
    if isinstance(a, dict) and isinstance(b, dict):
        return a.keys() == b.keys() and all(_same(a[k], b[k]) for k in a)
    return a == b


def same(a, b) -> bool:
    """Two values the same (numbers to a millionth of a point)."""
    return _same(a, b)


def _link(v):
    """A line end's link to a fused outline as what it's attached to: which point, and where on the object
    there, are numbered and measured afresh whenever the outline is drawn. Anything else as it is."""
    return {"item": v.get("item"), "on": v["on"]} if isinstance(v, dict) and v.get("on") else v


def _callout(v):
    """A callout's key (ui/js/callout.js) without where it is, which follows from what it joins."""
    if not isinstance(v, dict):
        return v
    out = {**v, **{k: {x: y for x, y in v[k].items() if x not in keys} for k, keys in (("from", ("seen",)), ("to", ("frame", "rot", "words")), ("area", ("angle",)), ("label", ("frame", "words")))
                   if isinstance(v.get(k), dict)}}
    for k in ("side", "way", "sides", "framed"):   # (which side and way it goes now, and a bracket's sides; the frame it had as another kind)
        out.pop(k, None)
    if isinstance(out.get("from"), dict) and isinstance(out["from"].get("at"), dict):   # (where on it, not which shape)
        out["from"] = {**out["from"], "at": {k: w for k, w in out["from"]["at"].items() if k not in ("p", "b")}}
    return out


def _tabs(v):
    """A frame's title tabs' key (ui/js/tabs.js) without what's noted of where the frame is and its look."""
    return {k: w for k, w in v.items() if k not in ("at", "seen")} if isinstance(v, dict) else v


def _tab(v):
    """A title tab's settings, without which one of its frame's it is."""
    return {k: w for k, w in v.items() if k != "n"} if isinstance(v, dict) else v


def _text_of(text) -> str:
    if not isinstance(text, dict):
        return ""
    return "\n".join("".join(str(r.get("t", "")) for r in (p.get("runs") or [])) for p in (text.get("paragraphs") or []))


def _text_look(text):
    """A text's look without its words: each run's style, each paragraph's alignment, the box's settings."""
    if not isinstance(text, dict):
        return text
    return {**{k: v for k, v in text.items() if k != "paragraphs"},
            "paragraphs": [{**{k: v for k, v in p.items() if k != "runs"},
                            "runs": [{k: v for k, v in r.items() if k != "t"} for r in (p.get("runs") or [])]}
                           for p in (text.get("paragraphs") or [])]}


def _picture_of(item: dict, assets: dict):
    """What a picture shows: its file's copies (by content) and the page of it."""
    a = (assets or {}).get(item.get("asset")) or {}
    return (sorted((k, v.get("sha256")) for k, v in (a.get("variants") or {}).items()), item.get("page_index"))


def _named_by_file(item: dict, assets: dict | None) -> bool:
    """A picture called what its file is called (or nothing): the name the app gives it."""
    name = item.get("name") or ""
    return not name or name == (((assets or {}).get(item.get("asset")) or {}).get("name") or "")


def _geometry(a: dict, b: dict) -> list[str]:
    out = []
    fa, fb = a.get("frame"), b.get("frame")
    if isinstance(fa, list) and isinstance(fb, list) and len(fa) == 4 and len(fb) == 4:
        if not (_same(fa[0], fb[0]) and _same(fa[1], fb[1])):
            out.append("moved")
        if not (_same(fa[2], fb[2]) and _same(fa[3], fb[3])):
            out.append("resized")
    elif not _same(fa, fb):
        out.append("resized")
    pa, pb = a.get("points"), b.get("points")
    if not _same(pa, pb):
        if isinstance(pa, list) and isinstance(pb, list) and len(pa) == len(pb) and pa and all(
                isinstance(p, list) and isinstance(q, list) and len(p) >= 2 and len(q) >= 2 for p, q in zip(pa, pb)):
            dx, dy = pb[0][0] - pa[0][0], pb[0][1] - pa[0][1]
            shifted = all(_same(q[0] - p[0], dx) and _same(q[1] - p[1], dy) for p, q in zip(pa, pb))
            out.append("moved" if shifted else "resized")
        else:
            out.append("resized")
    if not (_same(a.get("crop"), b.get("crop")) and _same(a.get("scale"), b.get("scale"))) and "resized" not in out:
        out.append("resized")
    if not (_same(a.get("rot") or 0, b.get("rot") or 0) and bool(a.get("flip_h")) == bool(b.get("flip_h"))
            and bool(a.get("flip_v")) == bool(b.get("flip_v"))):
        out.append("turned")
    return out


def changes(a: dict, b: dict, assets_a: dict | None = None, assets_b: dict | None = None,
            where_a: dict | None = None, where_b: dict | None = None) -> list[str]:
    """How object a became b (each its own part, a group's objects not counted), in KINDS order:
    moved, resized (or cropped, or a line reshaped), turned (or flipped), picture (another file,
    or its file changed), text (its words), restyled (anything else it looks like), order (in front
    of or behind others, or into or out of a group), renamed. [] when it's the same."""
    a, b = own(a), own(b)
    out = set(_geometry(a, b))
    if a.get("type") == "picture" or b.get("type") == "picture":
        if a.get("asset") != b.get("asset") or _picture_of(a, assets_a) != _picture_of(b, assets_b):
            out.add("picture")
    if _text_of(a.get("text")) != _text_of(b.get("text")):
        out.add("text")
    if not _same(_text_look(a.get("text")), _text_look(b.get("text"))):
        out.add("restyled")
    keys = (set(a) | set(b)) - SKIP
    tab = bool(a.get("tab") and b.get("tab"))
    if tab or (a.get("part") and a.get("part") == b.get("part")):   # (a callout's object, or a title tab or its frame's outline, drawn again where what it joins is)
        shaped = ("path", "adj", "crop", *(("geom", "rounding") if tab else ()))
        if not out & {"moved", "resized"} and any(not _same(a.get(k), b.get(k)) for k in shaped):
            out.add("resized")
        keys -= {"path", "adj"} | ({"crop", "mask"} if a.get("part") == "copy" else set()) | ({"geom", "rounding"} if tab else set())
    for k, bare in (("tabs", _tabs), ("tab", _tab)):
        if k in keys and _same(bare(a.get(k)), bare(b.get(k))):
            keys.remove(k)
    if "callout" in keys and _same(_callout(a.get("callout")), _callout(b.get("callout"))):
        keys.remove("callout")
    if any(not _same(_link(a.get(k)), _link(b.get(k))) for k in keys):
        out.add("restyled")
    if (a.get("name") or "") != (b.get("name") or "") and not (
            "picture" in out and _named_by_file(a, assets_a) and _named_by_file(b, assets_b)):
        out.add("renamed")   # (Replace picture names it after its new file: that's the picture changing)
    if where_a and where_b and (where_a.get("parent") != where_b.get("parent") or where_a.get("pos") != where_b.get("pos")):
        out.add("order")
    return [k for k in KINDS if k in out]


def _page_own(page: dict) -> dict:
    return {k: v for k, v in page.items() if k != "items"}


def compare(a: dict, b: dict) -> dict:
    """What changed from figure a to figure b:
    {"pages": [{"id", "name", "a": index or None, "b": index or None, "status": "same" | "added" |
                "removed" | "moved" | "changed", "changes": [page settings that changed]}],
     "objects": [{"id", "type", "name", "page": page id (b's, else a's), "a_page", "b_page" (indexes
                  or None), "a_parent", "b_parent" (the group it's in, or None), "status": "added" |
                  "removed" | "changed", "changes": [KINDS]}],
     "settings": [the figure's own settings that changed]}
    A position in its container counts as "order" only when the objects before it changed too
    (one taken out doesn't mark everything after it)."""
    ia, ib = index(a), index(b)
    pa = {p.get("id"): (i, p) for i, p in enumerate(a.get("pages") or [])}
    pb = {p.get("id"): (i, p) for i, p in enumerate(b.get("pages") or [])}
    pages = []
    common_a = [pid for pid in pa if pid in pb]
    common_b = sorted(common_a, key=lambda pid: pb[pid][0])
    moved_pages = _moved(common_a, common_b)
    for pid in list(pb) + [p for p in pa if p not in pb]:
        ai, pga = pa.get(pid, (None, None))
        bi, pgb = pb.get(pid, (None, None))
        name = (pgb or pga or {}).get("name") or ""
        if pga is None:
            pages.append({"id": pid, "name": name, "a": None, "b": bi, "status": "added", "changes": []})
            continue
        if pgb is None:
            pages.append({"id": pid, "name": name, "a": ai, "b": None, "status": "removed", "changes": []})
            continue
        own_a, own_b = _page_own(pga), _page_own(pgb)
        diff = sorted(k for k in set(own_a) | set(own_b) if not _same(own_a.get(k), own_b.get(k)))
        status = "moved" if pid in moved_pages else "changed" if diff else "same"
        pages.append({"id": pid, "name": name, "a": ai, "b": bi, "status": status, "changes": diff})
    # (an object's place among its neighbours: "order" only when it moved relative to the ones both have)
    order_moved = _order_moved(a, b, ia, ib)
    objects = []
    assets_a, assets_b = a.get("assets") or {}, b.get("assets") or {}
    for iid, wb in ib.items():
        wa = ia.get(iid)
        it = wb["item"]
        row = {"id": iid, "type": it.get("type"), "name": it.get("name") or "", "page": wb["page"],
               "a_page": wa["page_index"] if wa else None, "b_page": wb["page_index"],
               "a_parent": wa["parent"] if wa else None, "b_parent": wb["parent"]}
        if wa is None:
            objects.append({**row, "status": "added", "changes": []})
            continue
        got = changes(wa["item"], it, assets_a, assets_b)
        if wa["parent"] != wb["parent"] or iid in order_moved:
            got = [k for k in KINDS if k in set(got) | {"order"}]
        if wa["page"] != wb["page"] and "moved" not in got:
            got = [k for k in KINDS if k in set(got) | {"moved"}]
        if got:
            objects.append({**row, "status": "changed", "changes": got})
    for iid, wa in ia.items():
        if iid not in ib:
            it = wa["item"]
            objects.append({"id": iid, "type": it.get("type"), "name": it.get("name") or "", "page": wa["page"],
                            "a_page": wa["page_index"], "b_page": None, "a_parent": wa["parent"], "b_parent": None,
                            "status": "removed", "changes": []})
    settings = sorted(k for k in set(a) | set(b) - {"pages", "assets", "meta"}
                      if k not in ("pages", "assets", "meta") and not _same(a.get(k), b.get(k)))
    if (a.get("meta") or {}).get("title") != (b.get("meta") or {}).get("title"):
        settings.append("title")
    return {"pages": pages, "objects": objects, "settings": settings}


def _moved(before: list, after: list) -> set:
    """The ones that moved: all but a longest run kept in the same order."""
    keep = set(_lcs(before, after))
    return {x for x in before if x not in keep}


def _lcs(a: list, b: list) -> list:
    """A longest common subsequence of two lists of distinct ids (patience-style: O(n log n))."""
    import bisect
    pos = {x: i for i, x in enumerate(b)}
    seq = [pos[x] for x in a if x in pos]
    tails: list[int] = []
    prev = [-1] * len(seq)
    at: list[int] = []
    for i, v in enumerate(seq):
        k = bisect.bisect_left(tails, v)
        if k == len(tails):
            tails.append(v)
            at.append(i)
        else:
            tails[k] = v
            at[k] = i
        prev[i] = at[k - 1] if k else -1
    out = []
    i = at[-1] if at else -1
    while i >= 0:
        out.append(b[seq[i]])
        i = prev[i]
    return out[::-1]


def _containers(doc: dict) -> dict:
    """{(page id, parent id or None): [object ids in order]}."""
    out: dict = {}
    for page in doc.get("pages") or []:
        for it, pid, parent, _ in walk(page.get("items"), page.get("id")):
            out.setdefault((pid, parent), []).append(it.get("id"))
        out.setdefault((page.get("id"), None), [])
    return out


def _order_moved(a: dict, b: dict, ia: dict, ib: dict) -> set:
    ca, cb = _containers(a), _containers(b)
    out: set = set()
    for key, ids_b in cb.items():
        ids_a = ca.get(key) or []
        both_a = [x for x in ids_a if x in set(ids_b)]
        both_b = [x for x in ids_b if x in set(ids_a)]
        out |= _moved(both_a, both_b)
    return out


def looks(doc: dict, ids) -> dict:
    """Enough of each object to name it as the editor's Objects list does (util.js itemLabel):
    {"items": {id: the object without its children, its points cut to three and its words to 200
    characters}, "assets": {picture file id: {"name"}}}."""
    found = index(doc)
    items, assets = {}, {}
    for iid in ids or []:
        w = found.get(iid)
        if not w:
            continue
        it = own(w["item"])
        slim = {k: v for k, v in it.items() if k not in ("points", "text")}
        if isinstance(it.get("points"), list):
            slim["points"] = it["points"][:3]
        if isinstance(it.get("text"), dict):
            slim["text"] = {"paragraphs": [{"runs": [{"t": _text_of(it["text"])[:200]}]}]}
        if w["item"].get("type") == "group":
            slim["items"] = [{} for _ in (w["item"].get("items") or [])]
        items[iid] = slim
        aid = it.get("asset")
        if aid and aid not in assets:
            assets[aid] = {"name": (((doc.get("assets") or {}).get(aid)) or {}).get("name") or ""}
    return {"items": items, "assets": assets}


def fingerprint(value) -> str:
    """A value as text, the same for the same value (for keys and quick equality)."""
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
