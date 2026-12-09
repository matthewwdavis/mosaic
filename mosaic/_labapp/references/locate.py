"""Where this person's libraries are, so prose finds them with archive closed: archive's
libraries.json in archive's settings folder (ARCHIVE_HOME overrides it, for tests and the
self-test).

    <settings>/libraries.json      [{"id", "name", "path", "remote": "github:owner/repo" | null, "sync", "kind"}]
    <settings>/libraries/<id>/repo/            the library (format.py)
    <settings>/libraries/<id>/objects/<sha256> the attached files on this device
    <settings>/libraries/<id>/index.sqlite     the index (index.py)

    locate.libraries()            -> [{..., "path": absolute}]   (only those whose folder is there)
    locate.library_dir(lib_id)    -> <settings>/libraries/<id>
    locate.save(entries)          (archive: the list written, under the lock)
"""
from __future__ import annotations

import os
import time

from .. import oslock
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


def save(items: list[dict]) -> None:
    """libraries.json written whole, under a lock (archive and prose may both be running)."""
    os.makedirs(settings_dir(), exist_ok=True)
    lock = os.path.join(settings_dir(), "libraries.lock")
    fd = os.open(lock, os.O_RDWR | os.O_CREAT, 0o600)
    try:
        end = time.monotonic() + 10
        while not oslock.try_lock(fd):
            if time.monotonic() > end:
                raise TimeoutError(_("libraries.json is busy"))
            time.sleep(0.02)
        fmt.write_json(_list_path(), items)
    finally:
        oslock.unlock(fd)
        os.close(fd)


def register(entry: dict) -> list[dict]:
    """One library added to the list, or its entry replaced (by id)."""
    items = [e for e in entries() if e.get("id") != entry.get("id")] + [entry]
    save(items)
    return items


def open_library(lib_id: str):
    """The library with this id, opened (store.Library), or None."""
    from .store import Library
    e = find(lib_id)
    if e is None or not os.path.isfile(os.path.join(e["path"], "archive.json")):
        return None
    return Library(e["path"])
