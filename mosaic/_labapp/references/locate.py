"""Where this person's libraries are, so prose finds them with archive closed: archive's
libraries.json in archive's settings folder (ARCHIVE_HOME overrides it, for tests and the
self-test).

    <settings>/libraries.json      [{"id", "name", "path", "remote": "github:owner/repo" | null, "sync", "kind"}]
    <settings>/libraries/<id>/repo/            the library (format.py)
    <settings>/libraries/<id>/objects/<sha256> the attached files on this device
    <settings>/libraries/<id>/index.sqlite     the index (index.py)

    locate.libraries()            -> [{..., "path": absolute}]   (only those whose folder is there)
    locate.library_dir(lib_id)    -> <settings>/libraries/<id>
    locate.update(change)         (archive: the list changed, read and written under the lock)
"""
from __future__ import annotations

import contextlib
import json
import os
import threading
import time

from .. import kept, oslock
from ..i18n import _
from .. import platform as _platform
from . import format as fmt

APP = "archive"


def settings_dir() -> str:
    return os.path.abspath(os.environ.get("ARCHIVE_HOME") or _platform.settings_dir(APP))


def _list_path() -> str:
    return os.path.join(settings_dir(), "libraries.json")


def library_dir(lib_id: str) -> str:
    return os.path.join(settings_dir(), "libraries", lib_id)


def _absolute(path: str) -> str:
    path = os.path.expanduser(str(path or ""))
    return path if os.path.isabs(path) else os.path.join(settings_dir(), path)


def entries() -> list[dict]:
    """libraries.json as written (paths as given)."""
    data = fmt.read_json(_list_path(), [])
    return [e for e in data if isinstance(e, dict) and e.get("id") and e.get("path")] if isinstance(data, list) else []


def libraries(all_entries: bool = False) -> list[dict]:
    """This person's libraries, each with its absolute path (only those whose folder holds a library,
    unless all_entries)."""
    out = []
    for e in entries():
        e = {"remote": None, "sync": False, "kind": "personal", **e, "path": _absolute(e["path"])}
        if all_entries or os.path.isfile(os.path.join(e["path"], "archive.json")):
            out.append(e)
    return out


def find(lib_id: str) -> dict | None:
    return next((e for e in libraries(all_entries=True) if e["id"] == lib_id), None)


_guard = threading.Lock()   # (this process's threads, one at a time; the file lock is for other programs)


@contextlib.contextmanager
def _locked():
    os.makedirs(settings_dir(), exist_ok=True)
    lock = os.path.join(settings_dir(), "libraries.lock")
    with _guard:
        fd = os.open(lock, os.O_RDWR | os.O_CREAT, 0o600)
        try:
            end = time.monotonic() + 10
            while not oslock.try_lock(fd):
                if time.monotonic() > end:
                    raise TimeoutError(_("libraries.json is busy"))
                time.sleep(0.02)
            yield
        finally:
            oslock.unlock(fd)
            os.close(fd)


def _entries_strict() -> list[dict]:
    """libraries.json as written, for a change to it: a list that is there but can't be read
    (Windows: another program moving its new copy into place just then, for longer than kept's
    wait) raises, so the change never writes a list missing the libraries it couldn't read."""
    path = _list_path()
    try:
        raw = kept.read_bytes(path)
    except FileNotFoundError:
        return []
    try:
        data = json.loads(raw.decode("utf-8"))
    except ValueError:
        return []   # (not a list of libraries any more: written again whole)
    return [e for e in data if isinstance(e, dict) and e.get("id") and e.get("path")] if isinstance(data, list) else []


def update(change) -> list[dict]:
    """libraries.json changed: change(entries) gives the new list (None: nothing to write), read and
    written under the lock (archive's window, archive in the background and prose may all change it
    at once: a list read before the lock was taken would undo another's change). The list now."""
    with _locked():
        items = _entries_strict()
        got = change([dict(e) for e in items])
        if got is None:
            return items
        fmt.write_json(_list_path(), got)
        return got


def save(items: list[dict]) -> None:
    """libraries.json written whole, under the lock (a change to what's there: update)."""
    update(lambda _old: list(items))


def register(entry: dict) -> list[dict]:
    """One library added to the list, or its entry replaced (by id)."""
    return update(lambda items: [e for e in items if e.get("id") != entry.get("id")] + [entry])


def open_library(lib_id: str):
    """The library with this id, opened (store.Library), or None."""
    from .store import Library
    e = find(lib_id)
    if e is None or not os.path.isfile(os.path.join(e["path"], "archive.json")):
        return None
    return Library(e["path"])
