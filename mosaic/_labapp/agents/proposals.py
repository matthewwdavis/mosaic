"""Proposals: a named set of changes an agent suggests, in the app's own terms, kept on this computer
beside the document or library (never in its repository, so nothing an agent suggests is synced or
shared until the person applies it).

A proposal (JSON, one file each, <folder>/<id>.json):

    {"id", "kind" (the app's: archive's "folders", "labels"), "title", "created", "state": "waiting" |
     "applied" | "dismissed", "by": {"kind": "assistant" | "agent", "name"}, "library", "scope" (words),
     "sent" (what was sent, in counts and field names), "groups": [{"key", "name", "description",
     "existing" (the app's id of something there already, or None: new), "ticked", "items": [{"ref",
     "ticked", "reason", "title_only"}]}], "unplaced": [refs], "failed": [{"refs", "why"}],
     "partial": bool (stopped before the end), "applied": {"checkpoint", "time", "changes"}}

    store = Proposals(folder_for(library_path))
    p = store.add({...})                     id, created and state filled in
    store.set_ticks(p["id"], groups={key: bool}, items={"key/ref": bool}, names={key: "new name"})
    for g in ticked(store.get(p["id"])): ...        what Apply should do (only ticked groups' ticked items)
    store.mark_applied(p["id"], checkpoint, changes); store.dismiss(p["id"])

Two programs may use one folder (the app, and the connection while the app is closed): each write
takes a lock file and replaces the proposal's file whole.
"""
from __future__ import annotations

import contextlib
import datetime as dt
import json
import os
import secrets
import time

from .. import kept, oslock
from ..i18n import _

STATES = ("waiting", "applied", "dismissed")
KEEP_DONE = 200          # applied and dismissed proposals kept (the oldest beyond this are removed)


def now() -> str:
    return dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def folder_for(library_path: str, kind: str = "proposals") -> str:
    """Where a library's proposals are kept: beside its repository (<library dir>/agents/proposals for
    a library in "<id>/repo"), else inside its .git folder, which is never sent anywhere."""
    path = os.path.abspath(library_path)
    if os.path.basename(path) == "repo":
        return os.path.join(os.path.dirname(path), "agents", kind)
    return os.path.join(path, ".git", "agents", kind)


@contextlib.contextmanager
def locked(folder: str, wait: float = 10.0):
    os.makedirs(folder, exist_ok=True)
    fd = os.open(os.path.join(folder, ".lock"), os.O_RDWR | os.O_CREAT, 0o600)
    try:
        end = time.time() + wait
        while not oslock.try_lock(fd):
            if time.time() > end:
                raise TimeoutError(_("Another program is changing the proposals; try again in a moment"))
            time.sleep(0.02)
        try:
            yield
        finally:
            oslock.unlock(fd)
    finally:
        os.close(fd)


def _write(path: str, data: dict) -> None:
    tmp = f"{path}.{os.getpid()}.tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(data, fh, indent=1, ensure_ascii=False, sort_keys=True)
    # (tried again while Windows says the file is open elsewhere: the app reading it, a virus scanner)
    kept.replace(tmp, path)


def counts(p: dict) -> dict:
    """How many groups and items a proposal has, and how many are ticked."""
    groups = p.get("groups") or []
    ticked_groups = [g for g in groups if g.get("ticked", True)]
    return {"groups": len(groups), "items": sum(len(g.get("items") or []) for g in groups),
            "papers": len({i.get("ref") for g in groups for i in g.get("items") or []}),
            "ticked_groups": len(ticked_groups),
            "ticked_items": sum(1 for g in ticked_groups for i in g.get("items") or [] if i.get("ticked", True)),
            "new_groups": sum(1 for g in ticked_groups if not g.get("existing")),
            "unplaced": len(p.get("unplaced") or []), "failed": sum(len(f.get("refs") or []) for f in p.get("failed") or [])}


def ticked(p: dict) -> list[dict]:
    """The ticked groups, each with only its ticked items (what Apply does)."""
    out = []
    for g in p.get("groups") or []:
        if not g.get("ticked", True):
            continue
        items = [i for i in g.get("items") or [] if i.get("ticked", True)]
        out.append({**g, "items": items})
    return out


class Proposals:
    def __init__(self, folder: str):
        self.folder = folder

    def _path(self, pid: str) -> str:
        if not pid or not all(c.isalnum() or c == "-" for c in pid):
            raise KeyError("not a proposal")
        return os.path.join(self.folder, f"{pid}.json")

    def get(self, pid: str) -> dict | None:
        try:
            with open(self._path(pid), encoding="utf-8") as fh:
                data = json.load(fh)
            return data if isinstance(data, dict) else None
        except (OSError, ValueError, KeyError):
            return None

    def list(self, state: str | None = None) -> list[dict]:
        """Newest first; each with its counts (and without its groups' items, for a list)."""
        out = []
        try:
            names = os.listdir(self.folder)
        except OSError:
            return []
        for n in names:
            if n.endswith(".json"):
                p = self.get(n[:-5])
                if p and (state is None or p.get("state") == state):
                    out.append(p)
        out.sort(key=lambda p: p.get("id") or "", reverse=True)
        return out

    def waiting(self) -> int:
        return len(self.list("waiting"))

    def add(self, proposal: dict) -> dict:
        p = dict(proposal)
        p["id"] = "p" + dt.datetime.now(dt.timezone.utc).strftime("%Y%m%d%H%M%S%f") + "-" + secrets.token_hex(3)
        p.setdefault("created", now())
        p["state"] = "waiting"
        for g in p.get("groups") or []:
            g.setdefault("ticked", True)
            for i in g.get("items") or []:
                i.setdefault("ticked", True)
        with locked(self.folder):
            _write(self._path(p["id"]), p)
            self._tidy()
        return p

    def _change(self, pid: str, fn) -> dict:
        with locked(self.folder):
            p = self.get(pid)
            if p is None:
                raise KeyError(_("That proposal isn't here any more"))
            fn(p)
            _write(self._path(pid), p)
            return p

    def set_ticks(self, pid: str, groups: dict | None = None, items: dict | None = None, names: dict | None = None) -> dict:
        """Tick or untick groups ({key: bool}) and items ({"key/ref": bool}), rename new groups ({key: name})."""
        def fn(p):
            if p.get("state") != "waiting":
                raise ValueError(_("That proposal was applied or dismissed already"))
            for g in p.get("groups") or []:
                if groups and g["key"] in groups:
                    g["ticked"] = bool(groups[g["key"]])
                if names and g["key"] in names and not g.get("existing"):
                    name = " ".join(str(names[g["key"]] or "").split())
                    if name:
                        g["name"] = name[:120]
                for i in g.get("items") or []:
                    k = f"{g['key']}/{i['ref']}"
                    if items and k in items:
                        i["ticked"] = bool(items[k])
        return self._change(pid, fn)

    def mark_applied(self, pid: str, checkpoint: str | None, changes: dict | None = None) -> dict:
        def fn(p):
            p["state"] = "applied"
            p["applied"] = {"checkpoint": checkpoint, "time": now(), "changes": changes or {}}
        return self._change(pid, fn)

    def dismiss(self, pid: str) -> dict:
        def fn(p):
            if p.get("state") == "applied":
                raise ValueError(_("That proposal was applied: undo it in History instead"))
            p["state"] = "dismissed"
            p["dismissed"] = now()
        return self._change(pid, fn)

    def _tidy(self) -> None:
        done = [p for p in self.list() if p.get("state") != "waiting"]
        for p in done[KEEP_DONE:]:
            try:
                kept.remove(self._path(p["id"]))
            except OSError:
                pass
