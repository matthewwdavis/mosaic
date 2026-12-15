"""Reading the copies mosaic kept before History, in its settings folder (fonts.config_dir). Since
9 Dec 2026 (History on by default: labapp's docs/versioning_plan.md) nothing is kept here any more,
and nothing here is changed, moved or removed: History brings these copies in, for everyone
(labapp's historyimport.import_mosaic, at each start while some aren't in yet), and its panel shows
them. They were:

- **Copies kept while editing** (autosave/history/<window's key>/): every 10 minutes of editing,
  the window's recovery copy was kept too (a figure's last 18, for 14 days).
- **Earlier versions of saved files** (versions/<the file's key>/): each time a figure was saved
  over, the file as it was (its last 10).

Each folder has an info.json saying which figure it's for. A copy holds the figure's layout only;
the files placed in it are once each in kept-assets/ (store_root): a copy is read back with load().

**Not this file: crash recovery.** A window's recovery copy of its unsaved work (autosave/<key>.mff
with <key>.json, its lock, the Recover dialog: api.autosave, autosaved, delete_autosaves,
discard_autosave) is api.py's, and works the same with History on or off. Of what's here it reads
only is_kept (a path is one of mosaic's own copies, to open as a figure) and load, and the Recover
dialog's Earlier copies… lists those kept while editing a figure before 9 Dec 2026 (history_of).
"""
from __future__ import annotations

import json
import os
import zipfile

from .. import docfile
from .._labapp import kept as _shared
from ..fonts import config_dir

_MARK = b"mosaic-kept bytes="   # a slim copy's zip comment, with its figure's size


def history_root() -> str:
    return os.path.join(config_dir(), "autosave", "history")


def versions_root() -> str:
    return os.path.join(config_dir(), "versions")


def store_root() -> str:
    """Where the files placed in kept copies are, once each: <sha[:2]>/<sha><ext>."""
    return os.path.join(config_dir(), "kept-assets")


def file_key(path: str) -> str:
    """The versions folder's name for a figure's file."""
    return _shared.path_key(path)


def load(path: str) -> dict:
    """A kept copy as a figure, its placed files back in the cache."""
    return docfile.load(path, assets_dir=store_root())


def _bytes(path: str) -> int:
    """The size of the figure a kept copy is of (a slim copy's own file is much smaller)."""
    try:
        with zipfile.ZipFile(path) as z:
            if z.comment.startswith(_MARK):
                return int(z.comment[len(_MARK):])
    except (OSError, ValueError, zipfile.BadZipFile):
        pass
    return os.path.getsize(path)


def _copies(folder: str) -> list[tuple[str, float, int]]:
    """The copies in a folder, newest first: (path, time, bytes)."""
    if not os.path.isdir(folder):
        return []
    out = []
    for n in os.listdir(folder):
        if docfile.has_extension(n):   # (.mff; .mosaic, kept by an earlier mosaic)
            p = os.path.join(folder, n)
            try:
                out.append((p, os.path.getmtime(p), os.path.getsize(p)))
            except OSError:
                pass
    return sorted(out, key=lambda c: c[1], reverse=True)


def _entry(copy: tuple[str, float, int]) -> dict:
    """A kept copy as listed: {"path", "modified", "bytes", "pages", "objects"} (counts None if unreadable)."""
    p, t, b = copy
    pages = objects = None
    try:
        with zipfile.ZipFile(p) as z:
            got = json.loads(z.read(docfile.DOC_NAME)).get("pages", [])
        pages, objects = len(got), sum(len(pg.get("items", [])) for pg in got)
    except (OSError, ValueError, KeyError, zipfile.BadZipFile):
        pass
    return {"path": p, "modified": t, "bytes": _bytes(p), "pages": pages, "objects": objects}


def history_of(key: str) -> list[dict]:
    """The copies kept while editing one window's figure (before 9 Dec 2026), newest first."""
    return [_entry(c) for c in _copies(os.path.join(history_root(), key))]


def is_kept(path: str) -> bool:
    """Whether a path is one of mosaic's own copies (recovery copies, those kept while editing,
    earlier versions): what may be read back as a figure without becoming the figure's file."""
    real = os.path.realpath(path)
    roots = [os.path.realpath(r) for r in (os.path.join(config_dir(), "autosave"), versions_root())]
    return docfile.has_extension(real) and any(real.startswith(r + os.sep) for r in roots) and os.path.isfile(real)
