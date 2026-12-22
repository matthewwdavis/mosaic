"""States of a figure held for a while, to look at side by side (History's Compare) or to combine
(Combine): each a checkpoint from History or the figure as it is in the editor, with its pages
drawn on request and the box each object takes.

A session is {"sides": {name: doc}, "t": when last used}; the app keeps a few (`Sessions`) and
the editor asks for one side's page at a width (`page_png`) or its objects' boxes (`boxes`).
Pages are drawn as the PNG export draws them (export.run.page_thumbnail), from only that page's
pictures, once: a checkpoint's is kept in <settings folder>/history-thumbs/pages/<what the page is
drawn from>-<width>.png, so the same page in two checkpoints, or drawn again, isn't drawn twice (a
big figure's page takes a second or two the first time). It goes with its checkpoints, as the
panel's pictures do (_labapp/historypictures.py). The figure as it is in the editor, and every page
while Settings ▸ History ▸ Show a picture of each checkpoint is off, is drawn for the session only:
held with it, never written.
"""
from __future__ import annotations

import hashlib
import io
import threading
import time
import uuid

from .._labapp.history import json_bytes

KEEP = 6                 # sessions kept (the oldest goes)
WIDTHS = (240, 480, 960, 1920)   # the widths a page is drawn at (the nearest at or above the one asked)


PLACE = ("src", "src_rel", "held")   # (a picture variant's keys that say where its file is, not what it draws)


def page_key(doc: dict, index: int) -> str:
    """What one page is drawn from: the page, its pictures' copies and the figure's settings. Not
    where a picture's file is (`src`, `src_rel`: a checkpoint's are relative to where it was saved,
    the editor's figure's to nothing yet) or whether it's `held`: the same drawing either way, so
    the figure as it is and its own newest checkpoint share one."""
    from ..model import used_assets
    pages = doc.get("pages") or []
    page = pages[index] if 0 <= index < len(pages) else None

    def drawn(variants):
        return {k: {f: x for f, x in v.items() if f not in PLACE} if isinstance(v, dict) else v
                for k, v in variants.items()} if isinstance(variants, dict) else variants
    pics = {aid: drawn(((doc.get("assets") or {}).get(aid) or {}).get("variants"))
            for aid in sorted(used_assets({**doc, "pages": [page] if page else []}))}
    rest = {k: v for k, v in doc.items() if k not in ("pages", "assets", "meta")}
    return hashlib.sha256(json_bytes({"page": page, "pictures": pics, "rest": rest})).hexdigest()[:32]


def width_for(px: int) -> int:
    px = max(1, int(px or 0))
    return next((w for w in WIDTHS if w >= px), WIDTHS[-1])


def page_png(doc: dict, index: int, px: int, fonts=None, *, pictures=None, origin=None, held: dict | None = None) -> bytes | None:
    """Page `index` drawn about `px` wide (WIDTHS), as a PNG's bytes. None if there's no such page.
    Drawn once: a checkpoint's (origin: (document id, checkpoint id)) kept among History's `pictures`;
    any other, or with those turned off, in `held`, the session's own ({name: bytes})."""
    pages = doc.get("pages") or []
    if not 0 <= index < len(pages):
        return None
    w = width_for(px)
    name = f"pages/{page_key(doc, index)}-{w}.png"
    if held is not None and name in held:
        return held[name]
    who = pictures.of(*origin) if pictures is not None and origin else None
    # (the figure as it is, when a checkpoint's page is the same: that one's picture read)
    path = pictures.find(name, who) if who else pictures.path(name) if pictures is not None and pictures.wanted() else None
    if path:
        try:
            with open(path, "rb") as fh:
                return fh.read()
        except OSError:   # (none kept, or it went just now with its checkpoint)
            pass
    from ..export.run import page_thumbnail
    im = page_thumbnail(doc, index, w, fonts=fonts)
    buf = io.BytesIO()
    im.save(buf, "PNG", optimize=False)
    data = buf.getvalue()
    if not (who and pictures.keep(name, who, data)) and held is not None:
        held[name] = data
    return data


def boxes(doc: dict, index: int, fonts=None) -> dict:
    """{object id: [x0, y0, x1, y1]} in points on page `index` (top left 0, 0): what each object
    draws, a group's own and each object in it; hidden ones and ones that draw nothing left out."""
    from ..resolve import Resolver
    pages = doc.get("pages") or []
    if not 0 <= index < len(pages):
        return {}
    page = pages[index]
    res = Resolver(doc, fonts)
    res.use_page(page.get("items", []))
    out: dict = {}

    def visit(items):
        for it in items or []:
            if not isinstance(it, dict) or it.get("hidden"):
                continue
            try:
                r = res.resolve(it)
            except Exception:   # noqa: BLE001 (an object that can't be drawn has no box)
                r = None
            if r is not None and r.bbox is not None and it.get("id"):
                out[it["id"]] = [round(float(v), 3) for v in r.bbox]
            if it.get("type") == "group":
                visit(it.get("items"))
    visit(page.get("items"))
    return out


def page_size(doc: dict, index: int) -> list[float] | None:
    pages = doc.get("pages") or []
    if not 0 <= index < len(pages):
        return None
    return [float(pages[index].get("width") or 0), float(pages[index].get("height") or 0)]


class Sessions:
    """The few sets of a figure's states the editor is looking at (thread-safe)."""

    def __init__(self, keep: int = KEEP):
        self.keep = keep
        self._lock = threading.Lock()
        self._all: dict[str, dict] = {}

    def open(self, sides: dict, **info) -> str:
        """Keep these states ({name: doc}); the session's token."""
        token = uuid.uuid4().hex
        with self._lock:
            self._all[token] = {"sides": sides, "t": time.time(), **info}
            for old in sorted(self._all, key=lambda k: self._all[k]["t"])[:-self.keep]:
                self._all.pop(old, None)
        return token

    def get(self, token: str) -> dict:
        with self._lock:
            s = self._all.get(token)
            if s is None:
                raise KeyError("That comparison was closed. Open it again.")
            s["t"] = time.time()
            return s

    def side(self, token: str, name: str) -> dict:
        s = self.get(token)
        if name not in s["sides"]:
            raise KeyError(f"no side {name!r}")
        return s["sides"][name]

    def close(self, token: str) -> None:
        with self._lock:
            self._all.pop(token, None)
