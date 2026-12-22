"""History: a document's checkpoints, kept by the app (not in the file), as git keeps a project's.

Both apps keep one store each, in their settings folder (`Store(root)`): a git repository (dulwich,
pure Python) holding every document's history, plus a small record per document. People never see
git words: what they see is a **checkpoint** (the document as it was then), the **History** list,
**Restore**, **Open as Copy**, **drafts** (alternate versions of the document; "versions" in the
code), **Compare** and **Combine**.

What's where, under the store's folder:

    store.git/            the repository (bare). A checkpoint is a commit; its tree is the document
                          unpacked: what its file holds, each figure its own file, so a figure kept
                          by a hundred checkpoints (or documents) is stored once
    documents/<id>.json   each document's record: its file's name and path, its alternate versions
                          and which one is current, checkpoint names, the document it was copied from
    lock                  held while the store is written (one app, several windows, one at a time)

Inside the repository, each document's refs are its own:

    refs/docs/<doc>/v/<version>       the newest checkpoint of each alternate version
    refs/docs/<doc>/trash/<version>-<t>  a deleted alternate version (kept 30 days, then pruned)
    refs/docs/<doc>/meta              the record's part that travels with the history (names of
                                      checkpoints and drafts, deleted drafts, the document it was
                                      copied from: `PORTABLE`), a commit with one file, record.json;
                                      rewritten whenever that part changes, so an export, a backup
                                      or a rebuilt record (`repair`) keeps the names. The record file
                                      stays what's read; this is its copy in the repository.

Each checkpoint has its own **checkpoint ID** (`20261201-101500-123`, the time it was made), which
never changes: thinning rewrites the line of commits behind it, so git's commit IDs do change, and
nothing outside this module ever sees them. prose's earlier versions keep their IDs when imported, so
what a document remembers of them (the version sent to Google Docs) still finds them.

The engine knows nothing about figures or manuscripts: an app hands it the files a checkpoint holds
({"document.json": bytes, "assets/<name>": a file's path or bytes}) and reads them back the same way.
It never writes a checkpoint unless the app asks; whether History is on, and every rule it follows,
is the person's (`settings`): on unless they turn it off (since 9 Dec 2026).
"""
from __future__ import annotations

import datetime as _dt
import json
import os
import re
import shutil
import threading
import time
import uuid
from contextlib import contextmanager

from . import kept as _kept
from .oslock import try_lock, unlock

HOUR, DAY = 3600, 86400
MAIN = "v1"                      # every document's first alternate version
MAIN_NAME = "Main"               # …and its name, until the person renames it
TRASH_DAYS = 30                  # days a deleted alternate version can still be brought back
SMALL = 1024 * 1024              # loose objects up to this size go into packs (figures stay loose)
SMALL_PACK = 64 * 1024 * 1024    # packs up to this size are folded into the next (bigger: git's, left)
# compact (git repack): bounded for a laptop (measured 2026-12-07 on copies of real stores)
COMPACT_ARGS = ["--window=10", "--depth=20", "--window-memory=256m", "--threads=1"]
COMPACT_LOOSE = 16 * 1024 * 1024   # compact once this much in use is loose (or there's more than one pack)
COMPACT_BIG = "512m"             # files bigger than this are packed whole (git's default)
COMPACT_TIMEOUT = 1800           # s
PACK_WAIT = 2.0                  # s a pack being read by another thread is waited for before it's closed
_NO_WINDOW = 0x08000000 if os.name == "nt" else 0   # (Windows: no console window flashes up)
_ID_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,63}")
_CID_RE = re.compile(r"\d{8}-\d{6}-\d{3}(-\d+)?")
_VERSION_RE = re.compile(r"v\d{1,6}")


# The person's settings -------------------------------------------------------------------------

# Every knob, with what it is once History is on. History itself is on unless the person turned it
# off (since 9 Dec 2026; it was off until turned on before): "chosen" says
# whether "enabled" is theirs, so a History never switched follows this default.
DEFAULTS: dict = {
    "enabled": True,             # keep a history of my documents
    "chosen": False,             # the person switched it on or off themselves (else: the default)
    "told_default": False,       # the one notice about History being on (or kept off) was given
    "told_off": False,           # what turning it off means was said (the first time it was)
    "on_save": True,             # a checkpoint each time the document is saved
    "every_minutes": 10,         # a checkpoint every N minutes of unsaved editing (0: never)
    "keep_all_hours": 1,         # every checkpoint from the last N hours
    "hourly_days": 1,            # then one an hour, up to N days old
    "daily_days": 30,            # then one a day, up to N days old
    "weekly_days": 365,          # then one a week, up to N days old
    "after": "monthly",          # then one a month ("monthly"), or none ("delete")
    "warn_gb": 2.0,              # say so when all history together passes this (0: never)
    "thin_imported": False,      # thin the copies imported from before History like the rest
    "compact": True,             # pack history tightly about once a day (where git is here), far less room
    "pictures": True,            # a small picture of each checkpoint in the History list
    "duplicates": "own",         # a Finder-duplicated document: "own" history from the original's,
                                 # "share" the original's, "empty" (its own, from nothing), "ask"
    "backup": False,             # back up to GitHub (each document its own private repository)
    "backup_when": "named",      # "named" checkpoints, "daily", or "manual" (only when asked)
}
_CHOICES = {"every_minutes": (0, 5, 10, 30), "after": ("monthly", "delete"),
            "duplicates": ("own", "share", "empty", "ask"), "backup_when": ("named", "daily", "manual")}


def settings(given: dict | None) -> dict:
    """The person's history settings, whole: what they set, where it's sensible, else the default.
    Whether History is on is the person's only once they chose ("chosen"); otherwise it's the
    default (on). Settings written before choices were recorded (no "chosen") were only ever
    written by the person's own switch (Settings ▸ History's other knobs are greyed out while
    it's off, and declining the old one-time offer wrote nothing here), so their "enabled", on or
    off, counts as chosen; with no settings at all, nothing was chosen."""
    given = given if isinstance(given, dict) else {}
    out = dict(DEFAULTS)
    for k, v in given.items():
        if k not in DEFAULTS:
            continue
        d = DEFAULTS[k]
        if isinstance(d, bool):
            if isinstance(v, bool):
                out[k] = v
        elif k in _CHOICES:
            if v in _CHOICES[k] or (k == "every_minutes" and isinstance(v, int) and not isinstance(v, bool) and 0 <= v <= 24 * 60):
                out[k] = v
        elif isinstance(v, (int, float)) and not isinstance(v, bool) and v >= 0:
            out[k] = int(v) if isinstance(d, int) and float(v).is_integer() else float(v)   # (half an hour stays half)
    chosen = given.get("chosen")
    if not isinstance(chosen, bool):   # (from before 9 Dec 2026: only the person's switch wrote "enabled")
        chosen = isinstance(given.get("enabled"), bool)
    out["chosen"] = chosen
    if not chosen:
        out["enabled"] = DEFAULTS["enabled"]
    return out


def thin(items: list[dict], now: float, rules: dict | None = None, time_key: str = "t",
         keep_key: str = "keep") -> list[dict]:
    """Which checkpoints to keep (newest first), by the person's rules (`settings`): every one from
    the last keep_all_hours, then the newest of each hour up to hourly_days old, of each day up to
    daily_days, of each week up to weekly_days, then of each month (or none: after "delete"). One
    with a true `keep_key` (named, or another version started from it) is kept whatever its age."""
    r = settings(rules)
    all_for, hourly, daily, weekly = r["keep_all_hours"] * HOUR, r["hourly_days"] * DAY, r["daily_days"] * DAY, r["weekly_days"] * DAY
    out, taken = [], set()
    for e in sorted(items, key=lambda e: e[time_key], reverse=True):
        age = now - e[time_key]
        if age < all_for or e.get(keep_key):
            out.append(e)
            continue
        when = _dt.datetime.fromtimestamp(e[time_key])
        if age < hourly:
            bucket = ("hour", when.strftime("%Y%m%d%H"))
        elif age < daily:
            bucket = ("day", when.strftime("%Y%m%d"))
        elif age < weekly:
            year, week, _ = when.isocalendar()
            bucket = ("week", f"{year}-{week}")
        elif r["after"] == "monthly":
            bucket = ("month", when.strftime("%Y%m"))
        else:
            continue
        if bucket not in taken:
            taken.add(bucket)
            out.append(e)
    return out


def editing_due(last: float | None, now: float, rules: dict | None) -> bool:
    """Whether unsaved editing has gone on long enough since the last checkpoint for another."""
    r = settings(rules)
    if not r["enabled"] or not r["every_minutes"]:
        return False
    return last is None or now - last >= r["every_minutes"] * 60


def json_bytes(data, indent: int | None = 1) -> bytes:
    """JSON as a checkpoint keeps it: the same content always the same bytes (keys in the order
    given, as the app's own file has them; no ASCII escapes; a newline at the end)."""
    return (json.dumps(data, ensure_ascii=False, indent=indent) + "\n").encode("utf-8")


# The record's keys that travel with a document's history (export, backup, `repair`); the rest
# (where its file is on this computer, a backup's state) belong to this computer only.
PORTABLE = ("id", "app", "created", "name", "parent", "current", "versions", "labels", "trash",
            "next_version", "started_from_here")


def portable(rec: dict) -> dict:
    """The part of a document's record that travels with its history (`PORTABLE`)."""
    return {k: rec[k] for k in PORTABLE if k in rec}


def new_document_id() -> str:
    return uuid.uuid4().hex


class HistoryError(Exception):
    """Something a person can be told: a checkpoint or version that isn't there, a name taken.
    Its words are the person's; `detail`, when there is one, is the technical reason behind them
    (git's or a server's own text, scrubbed of tokens and addresses), for the app's log only."""

    detail: str | None = None

    def __init__(self, *args, detail: str | None = None):
        super().__init__(*args)
        if detail:
            self.detail = detail


class Stopped(HistoryError):
    """Work stopped where it safely could because the app is closing (`Store.stopping`): nothing
    was left half written, and it's done again later."""

    def __init__(self, text: str = "The app was closing, so this was stopped; it's done again later."):
        super().__init__(text)


# The store ---------------------------------------------------------------------------------------

class Store:
    """One app's history of all its documents (see the module's notes). Safe to use from several
    threads; another process using the same folder waits its turn (the `lock` file)."""

    def __init__(self, root: str, app: str = "app", author: str | None = None, lock_wait: float = 60):
        self.root = os.path.abspath(root)
        self.app = app
        self.author = author or app
        self.lock_wait = lock_wait
        self._guard = threading.RLock()
        self._depth = 0
        self._fd: int | None = None
        self._repo = None
        self._blobs: dict[tuple, bytes] = {}        # (path, size, mtime_ns, inode) -> blob id
        self._index: dict[str, tuple] = {}          # doc -> (refs it was made from, {cid: commit id})
        self._listed: dict[str, tuple] = {}         # record file -> (its size, time and inode, the record): documents()
        self._lines: dict[str, tuple] = {}          # doc -> (its drafts' refs, the checkpoints they list): listed()
        self._busy = 0                              # checkpoints being added out of line (add_older)
        self.unreadable: set[str] = set()          # documents whose record couldn't be read (documents())
        self.repaired: set[str] = set()            # documents whose record was rebuilt (`repair`), to be logged
        self.names_lost: set[str] = set()          # …of those, ones whose names couldn't be found again
        self._metas: dict[str, tuple] = {}          # doc -> (meta commit id, record.json bytes) last seen
        # Set when the app is closing (HistoryService.close): long work (compact's git, a backup)
        # stops where it safely can, and none starts
        self.stopping = threading.Event()

    # Opening, locking ------------------------------------------------------------------------

    @property
    def repo(self):
        if self._repo is None:
            with self._guard:
                if self._repo is None:
                    from dulwich.repo import Repo
                    path = os.path.join(self.root, "store.git")
                    if os.path.isdir(os.path.join(path, "objects")):
                        repo = Repo(path)
                    else:
                        os.makedirs(self.root, exist_ok=True)
                        repo = Repo.init_bare(path, mkdir=True)
                    _steady_reads(repo.object_store)
                    self._repo = repo
        return self._repo

    @contextmanager
    def _locked(self):
        """This thread alone, and this process alone, while the store changes."""
        with self._guard:
            if self._depth == 0:
                os.makedirs(self.root, exist_ok=True)
                fd = os.open(os.path.join(self.root, "lock"), os.O_RDWR | os.O_CREAT, 0o600)
                deadline = time.monotonic() + self.lock_wait
                while not try_lock(fd):
                    if time.monotonic() > deadline:
                        os.close(fd)
                        raise HistoryError("The history is busy in another window or app; try again in a moment.")
                    time.sleep(0.05)
                self._fd = fd
            self._depth += 1
            try:
                yield
            finally:
                self._depth -= 1
                if self._depth == 0 and self._fd is not None:
                    unlock(self._fd)
                    os.close(self._fd)
                    self._fd = None

    def close(self, wait: float = PACK_WAIT) -> bool:
        """The repository closed: its packs' files and mappings let go (Windows can move and delete
        them then). Not under another thread: a change this process is making is waited for, and
        a pack another thread is reading just then (`_close_pack`), each up to `wait` seconds; one
        still going then leaves the repository open, nothing in it half closed (packs closed so far
        open again when read), and False comes back. True when it's closed (or was never opened)."""
        if not self._guard.acquire(timeout=max(0.0, wait)):
            return False
        try:
            repo = self._repo
            if repo is None:
                return True
            deadline = time.monotonic() + wait
            for pack in list(getattr(repo.object_store, "_pack_cache", {}).values()):
                if not _close_pack(pack, max(0.0, deadline - time.monotonic())):
                    return False
            repo.close()
            self._repo = None
            return True
        finally:
            self._guard.release()

    def _stop_check(self) -> None:
        if self.stopping.is_set():
            raise Stopped()

    # Document records ------------------------------------------------------------------------

    def _record_path(self, doc: str) -> str:
        if not _ID_RE.fullmatch(doc or ""):
            raise ValueError(f"not a document id: {doc!r}")
        return os.path.join(self.root, "documents", doc + ".json")

    def record(self, doc: str, wait: float = 5) -> dict | None:
        """A document's record, or None if the store has never seen it. One that's there but can't
        be read just now (on Windows, while it's being replaced) is tried again for `wait` seconds,
        never taken for none: that would start the document's record afresh, without its names and
        versions."""
        path = self._record_path(doc)
        start = time.monotonic()
        while True:
            try:
                with open(path, encoding="utf-8") as fh:
                    got = json.load(fh)
                if not isinstance(got, dict):   # (never taken for none: that would start it afresh)
                    raise ValueError("not a record")
                return got
            except FileNotFoundError:
                return None
            except (PermissionError, ValueError) as exc:
                # (a file being replaced is waited for; one that isn't JSON won't become it: a moment)
                if time.monotonic() - start > (wait if isinstance(exc, PermissionError) else min(wait, 0.5)):
                    raise HistoryError("The history of this document can't be read just now; try again.") from exc
                time.sleep(0.02)

    def _broken(self, doc: str) -> bool:
        """Whether a document's record is there but isn't a record at all (empty or cut short after
        a power cut), as opposed to one being replaced just now (Windows), which is waited for."""
        try:
            with open(self._record_path(doc), "rb") as fh:
                raw = fh.read()
        except OSError:
            return False
        try:
            return not isinstance(json.loads(raw.decode("utf-8")), dict)
        except ValueError:
            return True

    def repair(self, doc: str, now: float | None = None) -> dict | None:
        """A document's record that can't be read rebuilt from its history, so it can be checkpointed
        again: its drafts, deleted drafts, checkpoint and draft names and the document it was copied
        from come back from the record's copy in the repository (`stored_record`); a store from
        before that copy was kept (or one lost) gives its drafts as Main, then "Draft 2"… and loses
        the names (`names_lost`; the app's log says so). Where its file was saved last comes back
        with its next save. The unreadable file is kept beside it (<id>.json.broken-<t>). The new
        record, or None when there's nothing to rebuild (no history, or the record is fine)."""
        now = time.time() if now is None else now
        with self._locked():
            if not self._broken(doc):
                return None
            prefix = f"refs/docs/{doc}/".encode()
            refs = {k[len(prefix):].decode(): v for k, v in self.repo.refs.as_dict().items() if k.startswith(prefix)}
            heads = {k[2:]: v for k, v in refs.items() if k.startswith("v/") and safe_version(k[2:])}
            if not heads:
                return None
            try:
                kept = clean_portable(self.stored_record(doc) or {}, doc)
            except Exception:   # noqa: BLE001 (its copy unreadable too: rebuilt from the refs alone)
                kept = {}
            trash = {k[len("trash/"):]: v for k, v in refs.items() if k.startswith("trash/")}
            rec = self._record_from(doc, heads, trash, kept, now)
            rec["repaired"] = now
            path = self._record_path(doc)
            try:
                _kept.replace(path, f"{path}.broken-{int(now)}")
            except OSError:
                pass
            self._save_record(rec)
            self.unreadable.discard(doc)
            self.repaired.add(doc)
            if not kept:
                self.names_lost.add(doc)
            self._index.pop(doc, None)
            return rec

    def _record_from(self, doc: str, heads: dict, trash: dict, kept: dict, now: float) -> dict:
        """A record for a document's refs (heads {version: commit}, trash {ref: commit}) from a
        portable record (`clean_portable`; {} when there's none: drafts are Main, "Draft 2"…)."""
        newest = max((self.repo.object_store[v] for v in heads.values()), key=lambda c: c.commit_time)
        rec = self._new_record(doc, kept.get("name") or self._meta(newest).get("name"), None, now)
        for k in ("app", "created", "parent", "labels", "started_from_here"):
            if k in kept:
                rec[k] = kept[k]
        order = sorted(heads, key=lambda v: int(v[1:]))
        known = kept.get("versions", {})
        rec["versions"] = {vid: dict(known[vid]) if vid in known else
                           {"name": MAIN_NAME if vid == MAIN else f"Draft {vid[1:]}", "created": now, "from": None}
                           for vid in order}
        rec["current"] = kept["current"] if kept.get("current") in heads else (MAIN if MAIN in heads else order[0])
        known_trash = {e["ref"]: e for e in kept.get("trash", [])}
        for ref in trash:
            vid, _, when = ref.rpartition("-")
            rec["trash"].append(dict(known_trash[ref]) if ref in known_trash else
                                {"version": vid, "deleted": float(when) if when.isdigit() else now, "ref": ref,
                                 "name": f"Deleted draft {vid[1:]}", "created": None, "from": None})
        rec["next_version"] = max([int(v[1:]) for v in heads] + [int(e["version"][1:]) for e in rec["trash"] if safe_version(e["version"])]
                                  + [int(kept.get("next_version", 2)) - 1]) + 1
        return rec

    def _save_record(self, rec: dict) -> None:
        """The record written (on disk before it replaces the last), then, when its portable part
        changed, its copy in the repository (`_write_meta`; only while the store is held: every
        change is). That copy failing never fails what's being done: upkeep makes it again."""
        os.makedirs(os.path.join(self.root, "documents"), exist_ok=True)
        _kept.write_json(self._record_path(rec["id"]), rec, indent=1, fsync=True)
        if self._depth > 0:
            try:
                self._write_meta(rec)
            except Exception:   # noqa: BLE001 (a full disk, say: the record is what's read; `upgrade` catches up)
                self._metas.pop(rec["id"], None)

    @staticmethod
    def _mref(doc: str) -> bytes:
        return f"refs/docs/{doc}/meta".encode()

    def _meta_bytes(self, sha: bytes) -> bytes:
        """record.json of a meta commit."""
        tree = self.repo.object_store[self.repo.object_store[sha].tree]
        _, blob = tree[b"record.json"]
        return self.repo.object_store[blob].data

    def _write_meta(self, rec: dict, now: float | None = None) -> bool:
        """The record's portable part kept in the repository (refs/docs/<id>/meta: a commit of its
        own, no parents, one file), if it changed. Only while the store is held. Whether it was
        written."""
        from dulwich.objects import Commit
        doc = rec["id"]
        data = json_bytes(portable(rec))
        ref = self._mref(doc)
        try:
            old = self.repo.refs[ref]
        except KeyError:
            old = None
        seen = self._metas.get(doc)
        if seen and seen[0] == old and seen[1] == data:
            return False
        if old is not None and not seen:
            try:
                if self._meta_bytes(old) == data:
                    self._metas[doc] = (old, data)
                    return False
            except Exception:   # noqa: BLE001 (unreadable: made again)
                pass
        t = int(time.time() if now is None else now)
        c = Commit()
        c.tree = self._tree({"record.json": data})
        c.parents = []
        who = f"{self.author} <{self.app}@history>".encode("utf-8")
        c.author = c.committer = who
        c.author_time = c.commit_time = t
        c.author_timezone = c.commit_timezone = int(time.localtime(t).tm_gmtoff or 0)
        c.encoding = b"UTF-8"
        c.message = b"Document record\n"
        self._add(c)
        ok = self._ref("set_if_equals", ref, old, c.id) if old else self._ref("add_if_new", ref, c.id)
        if ok:
            self._metas[doc] = (c.id, data)
        return ok

    def stored_record(self, doc: str) -> dict | None:
        """The record's portable part as the repository keeps it (refs/docs/<id>/meta), or None (a
        store from before it was kept, or a document it hasn't been written for yet)."""
        try:
            sha = self.repo.refs[self._mref(doc)]
        except KeyError:
            return None
        got = json.loads(self._meta_bytes(sha).decode("utf-8"))
        return got if isinstance(got, dict) else None

    def upgrade(self) -> int:
        """A store from before records were kept in the repository brought up to date, silently:
        each document's portable record written into it where it's missing or out of date (an
        earlier version of the app changed the record since). Adds a ref and three small objects
        per document; changes no checkpoint, ref or record. How many were written."""
        done = 0
        for d in self.documents():
            with self._locked():
                try:
                    rec = self.record(d["id"], wait=0.5)
                except HistoryError:
                    continue
                if rec and rec.get("id") == d["id"] and self._write_meta(rec):
                    done += 1
        return done

    def _new_record(self, doc: str, name: str | None, path: str | None, now: float) -> dict:
        return {"id": doc, "app": self.app, "created": now, "name": name, "path": path,
                "parent": None, "current": MAIN,
                "versions": {MAIN: {"name": MAIN_NAME, "created": now, "from": None}},
                "labels": {}, "trash": [], "next_version": 2}

    def _need(self, doc: str) -> dict:
        rec = self.record(doc)
        if rec is None:
            raise HistoryError("This document has no history yet.")
        return rec

    def documents(self) -> list[dict]:
        """Every document the store keeps, newest record first: {"id", "name", "path"}."""
        folder = os.path.join(self.root, "documents")
        out = []
        for entry in os.scandir(folder) if os.path.isdir(folder) else []:
            n = entry.name
            if n.endswith(".json") and _ID_RE.fullmatch(n[:-5]):
                # (a record read again only when its file is another: each is written beside
                # itself and moved into place, so a change is a new inode. Thousands of documents
                # are listed for each figure an import brings in, by find_by_path)
                try:
                    st = entry.stat()
                    same = (st.st_size, st.st_mtime_ns, st.st_ino)
                except OSError:
                    continue
                hit = self._listed.get(n)
                if hit and hit[0] == same:
                    rec = hit[1]
                else:
                    try:
                        rec = self.record(n[:-5], wait=0.5)
                    except HistoryError:   # (an unreadable record, say empty after the power went: the
                        self.unreadable.add(n[:-5])   # others are listed still; the app's log says which)
                        continue
                    if isinstance(rec, dict):
                        self._listed[n] = (same, {k: rec.get(k) for k in ("id", "name", "path", "created")})
                self.unreadable.discard(n[:-5])
                if isinstance(rec, dict) and rec.get("id"):
                    out.append(rec)
        out.sort(key=lambda r: r.get("created") or 0, reverse=True)
        return [{"id": r["id"], "name": r.get("name"), "path": r.get("path")} for r in out]

    def find_by_path(self, path: str) -> str | None:
        """The document last saved at this path (for a file that doesn't carry its id yet)."""
        want = _kept.same_path(path)
        for d in self.documents():
            if d.get("path") and _kept.same_path(d["path"]) == want:
                return d["id"]
        return None

    def moved(self, old: str, new: str) -> str | None:
        """A document's file renamed or moved by the app (old path -> new): the history last saved
        at old, or waiting there to be taken up (a figure saved before History, `adopt_path`),
        follows it, so a file that carries no id yet still finds its history at its new path. The
        document's id, or None when no history was at old."""
        want = _kept.same_path(old)
        with self._locked():
            for d in self.documents():
                rec = self.record(d["id"])
                if rec is None:
                    continue
                hit = False
                for key in ("path", "adopt_path"):
                    if rec.get(key) and _kept.same_path(rec[key]) == want:
                        rec[key] = os.path.abspath(new)
                        hit = True
                shared = [os.path.abspath(new) if _kept.same_path(p) == want else p for p in rec.get("shared", [])]
                if shared != rec.get("shared", []):
                    rec["shared"], hit = shared, True
                if hit:
                    if rec.get("path") and _kept.same_path(rec["path"]) == _kept.same_path(new):
                        rec["name"] = os.path.basename(new)
                    self._save_record(rec)
                    return rec["id"]
        return None

    def adopt(self, doc: str, path: str, imported: set[str] | None = None) -> bool:
        """An imported history to be taken up by the file at `path` when it's next saved (mosaic's
        figures carry no id until then): only while the document has no checkpoints of its own
        (those not in `imported`). The file as it is now is noted too (`adopt_file`), so it's still
        known if it's renamed or moved outside the app before then. Whether it was set."""
        with self._locked():
            rec = self.record(doc)
            if rec is None or any(e["id"] not in (imported or set()) for e in self.entries(doc)):
                return False
            rec["adopt_path"] = os.path.abspath(path)
            who = _file_identity(path)
            if who:
                rec["adopt_file"] = who
            else:
                rec.pop("adopt_file", None)
            self._save_record(rec)
            return True

    def claim_for_import(self, path: str, doc: str | None = None) -> str:
        """The document an import brings the copies of the file at `path` into (mosaic's, whose
        files carry no id until they're saved with History), claimed before they come in: `doc` (an import
        taken up again), else the one last saved there, else a new one, its record made now
        and waiting to be taken up (`adopt`). So a save of that file while its copies come in (its
        first with History: since 9 Dec 2026 the import runs for everyone at the app's start, while
        the person works) takes up this history rather than starting one of its own, which would
        leave what was brought in waiting for a file that carries another id. Under the store's lock."""
        with self._locked():
            doc = doc or self.find_by_path(path) or new_document_id()
            if self.record(doc) is None:
                rec = self._new_record(doc, os.path.basename(path), os.path.abspath(path), time.time())
                rec["adopt_path"] = os.path.abspath(path)
                who = _file_identity(path)
                if who:
                    rec["adopt_file"] = who
                self._save_record(rec)
            return doc

    def adoptable(self, path: str, here=None, kin=None) -> str | None:
        """The imported history (`adopt`) the file at `path`, which carries no id yet, is to take
        up, changing nothing: the one waiting at that path; else one waiting for a file since
        renamed or moved outside the app — the very same file (its device, inode, size and time as
        the import saw it: `adopt_file`), or, when the app gives `kin(here, there)` (each a
        `read(name) -> bytes`: the file being saved, from `here()`'s checkpoint files, and the
        waiting history's newest) and its waiting file is gone, the one history alone that kin
        says this file is. None: the file starts a history of its own."""
        by_path = self.find_by_path(path)
        rec = self.record(by_path) if by_path else None
        if rec and rec.get("adopt_path") and _kept.same_path(rec["adopt_path"]) == _kept.same_path(path):
            return by_path
        waiting = []
        for d in self.documents():
            try:
                r = self.record(d["id"], wait=0.5)
            except HistoryError:
                continue
            if r and r.get("adopt_path") and _kept.same_path(r["adopt_path"]) != _kept.same_path(path):
                waiting.append(r)
        if not waiting:
            return None
        who = _file_identity(path)
        if who:
            for r in waiting:
                if r.get("adopt_file") == who and _file_identity(r["adopt_path"]) != who:
                    return r["id"]
        if kin is None or here is None:
            return None
        gone = [r for r in waiting if not os.path.exists(r["adopt_path"])]
        if not gone:
            return None
        try:
            files = here()
        except Exception:   # noqa: BLE001 (the file can't be read: nothing to tell it by)
            return None
        if not files:
            return None

        def read_here(name: str) -> bytes:
            v = files[name]
            if isinstance(v, (bytes, bytearray)):
                return bytes(v)
            with open(v, "rb") as fh:
                return fh.read()
        fits = []
        for r in gone:
            newest = self.latest(r["id"])
            if newest is None:
                continue
            try:
                if kin(read_here, lambda name, doc=r["id"], cid=newest["id"]: self.read(doc, cid, name)):
                    fits.append(r["id"])
            except Exception:   # noqa: BLE001 (one it can't tell: not that one)
                continue
        return fits[0] if len(fits) == 1 else None

    def claim(self, doc: str, path: str, id_at=None) -> str:
        """A document about to be saved at `path`: whether the store knows it ("new"), it's where
        it was ("same"), it was renamed or moved ("moved": its record follows), or it's a copy of
        the file at its old path, which is still there with the same id ("duplicate": the app then
        asks for a new id, settings' "duplicates"). `id_at(path)` reads the id of the file at a path."""
        rec = self.record(doc)
        if rec is None:
            return "new"
        old = rec.get("path")
        here = _kept.same_path(path)
        if not old or _kept.same_path(old) == here or here in {_kept.same_path(p) for p in rec.get("shared", [])}:
            return "same"   # (shared: a copy the person chose to have share this history, asked once)
        if id_at is not None and os.path.exists(old):
            try:
                if id_at(old) == doc:
                    return "duplicate"
            except Exception:   # noqa: BLE001 (unreadable: not the same document's file)
                pass
        with self._locked():
            rec = self._need(doc)
            if rec.get("adopt_path") and _kept.same_path(rec["adopt_path"]) == _kept.same_path(old):
                rec["adopt_path"] = os.path.abspath(path)   # (an imported history waiting there follows too)
            rec["path"] = os.path.abspath(path)
            rec["name"] = os.path.basename(path)
            self._save_record(rec)
        return "moved"

    # Writing objects ---------------------------------------------------------------------------

    def _add(self, obj) -> None:
        """An object stored. dulwich writes one under a lock file (<object>.lock) that a write
        stopped half way (the app killed, the Mac off) leaves behind, and another thread or app
        may be writing the same object just then: dulwich refuses both (FileLocked), which would
        refuse every later checkpoint holding it. An object's name is its content, so it's written
        beside itself and moved into place instead; a leftover lock file goes at upkeep."""
        from dulwich.file import FileLocked
        store = self.repo.object_store
        try:
            store.add_object(obj)
            return
        except FileLocked:
            pass
        if obj.id in store:
            return
        path = store._get_shafile_path(obj.id)
        tmp = f"{path}.{os.getpid()}.{threading.get_ident()}.tmp"
        try:
            with open(tmp, "wb") as fh:
                fh.write(obj.as_legacy_object())
            _kept.replace(tmp, path)
        except OSError:
            try:
                os.remove(tmp)
            except OSError:
                pass
            if obj.id not in store:   # (Windows: another writer's copy got there first and is open)
                raise

    def _ref(self, op: str, ref: bytes, *args) -> bool:
        """A ref changed (op: dulwich's "set_if_equals", "add_if_new" or "remove_if_equals"). Only
        ever done holding the store's lock, so a ref's lock file found then was left by a change
        stopped half way (the app killed): it's removed and the change made, never refused. Windows
        refusing it because another thread was reading the ref just then: tried again a moment later
        (a compare-and-set that changed nothing when refused)."""
        from dulwich.file import FileLocked
        for attempt in range(3):
            try:
                return _kept.again_while_held(getattr(self.repo.refs, op), ref, *args)
            except FileLocked as exc:
                if attempt == 2 or self._depth == 0:
                    raise
                try:
                    os.remove(os.fsdecode(exc.lockfilename))
                except FileNotFoundError:
                    pass
        return False

    def _blob(self, content, write: bool = True, fresh: bool = False) -> bytes:
        """A file's content stored (once), its blob id. `content`: bytes, or a file's path.
        write False: only its id worked out. fresh: stored loose with a new file time even when
        it's in a pack already (add_older: an object packed but no longer used could otherwise go
        at the next pack, before the import joins it up; a young loose one waits out the grace)."""
        from dulwich.objects import Blob
        store = self.repo.object_store
        if isinstance(content, (bytes, bytearray)):
            blob = Blob.from_string(bytes(content))
            if write and (fresh or blob.id not in store):
                self._add(blob)   # (dulwich: a loose one there gets a new file time, else it's written)
            return blob.id
        st = os.stat(content)
        key = (os.path.realpath(content), st.st_size, st.st_mtime_ns, st.st_ino)
        known = self._blobs.get(key)
        if known and known in store:
            if not fresh:
                return known
            try:
                os.utime(store._get_shafile_path(known), None)
                return known
            except FileNotFoundError:
                pass   # (packed only: written loose below)
        with open(content, "rb") as fh:
            blob = Blob.from_string(fh.read())
        if not write:
            return blob.id
        if fresh or blob.id not in store:
            self._add(blob)
        self._blobs[key] = blob.id
        return blob.id

    def _tree(self, files: dict, write: bool = True, fresh: bool = False) -> bytes:
        """The files ({"a/b.json": bytes or path}) as a tree, stored (write False: only its id
        worked out); its id."""
        from dulwich.objects import Tree
        nested: dict = {}
        for name, content in files.items():
            parts = [p for p in str(name).replace("\\", "/").split("/") if p]
            if not parts or any(p in (".", "..") for p in parts):
                raise ValueError(f"not a file name for a checkpoint: {name!r}")
            node = nested
            for p in parts[:-1]:
                node = node.setdefault(p, {})
                if not isinstance(node, dict):
                    raise ValueError(f"both a file and a folder: {name!r}")
            node[parts[-1]] = content

        def build(node: dict) -> bytes:
            tree = Tree()
            for k, v in node.items():
                if isinstance(v, dict):
                    tree.add(k.encode("utf-8"), 0o040000, build(v))
                else:
                    tree.add(k.encode("utf-8"), 0o100644, self._blob(v, write, fresh))
            if write:
                self._add(tree)
            return tree.id

        return build(nested)

    def _commit(self, tree: bytes, parents: list[bytes], meta: dict, title: str) -> bytes:
        from dulwich.objects import Commit
        c = Commit()
        c.tree = tree
        c.parents = list(parents)
        who = f"{self.author} <{self.app}@history>".encode("utf-8")
        c.author = c.committer = who
        t = float(meta["t"])
        c.author_time = c.commit_time = int(t)
        tz = int(time.localtime(t).tm_gmtoff or 0)
        c.author_timezone = c.commit_timezone = tz
        c.encoding = b"UTF-8"
        c.message = (title.strip() + "\n\nHistory: " + json.dumps(meta, ensure_ascii=False, sort_keys=True) + "\n").encode("utf-8")
        self._add(c)
        return c.id

    @staticmethod
    def _meta(commit) -> dict:
        """A commit's checkpoint details: {"id", "t", "kind", "note", "words", "name", "version", ...}."""
        text = commit.message.decode("utf-8", "replace")
        for line in reversed(text.splitlines()):
            if line.startswith("History: "):
                try:
                    got = json.loads(line[len("History: "):])
                    if isinstance(got, dict) and got.get("id"):
                        return got
                except ValueError:
                    pass
        # (a commit made elsewhere: what git says of it)
        return {"id": commit.id.decode()[:12], "t": float(commit.commit_time), "kind": "other",
                "note": text.splitlines()[0] if text else ""}

    # Refs and the index --------------------------------------------------------------------------

    @staticmethod
    def _vref(doc: str, version: str) -> bytes:
        return f"refs/docs/{doc}/v/{version}".encode()

    def _refs(self, doc: str) -> dict[bytes, bytes]:
        """The document's refs (versions and trash; not its record's copy, meta): {name: commit id}.
        Only the document's own are read (all of them, for a store of thousands of documents, took
        a third of a second each time)."""
        if not self.record(doc):
            return {}
        base = f"refs/docs/{doc}".encode()
        meta = self._mref(doc)
        got = {base + b"/" + k: v for k, v in self.repo.refs.as_dict(base).items()}
        return {k: v for k, v in got.items() if k != meta}

    def _head(self, doc: str, version: str) -> bytes | None:
        try:
            return self.repo.refs[self._vref(doc, version)]
        except KeyError:
            return None

    def _chain(self, head: bytes | None) -> list:
        """The commits along first parents from head back to the start, newest first."""
        out, sha = [], head
        while sha:
            c = self.repo.object_store[sha]
            out.append(c)
            sha = c.parents[0] if c.parents else None
        return out

    def _all_commits(self, heads) -> dict[bytes, object]:
        """Every commit reachable from these, by id."""
        seen: dict[bytes, object] = {}
        todo = [h for h in heads if h]
        while todo:
            sha = todo.pop()
            if sha in seen:
                continue
            c = self.repo.object_store[sha]
            seen[sha] = c
            todo.extend(c.parents)
        return seen

    def _cids(self, doc: str) -> dict[str, bytes]:
        """Checkpoint id -> a commit holding it, over all the document's versions (the current
        version's own commit first, then other versions', then deleted versions')."""
        refs = self._refs(doc)
        key = tuple(sorted(refs.items()))
        got = self._index.get(doc)
        if got and got[0] == key:
            return got[1]
        rec = self.record(doc) or {}
        cur = refs.get(self._vref(doc, rec.get("current") or MAIN))
        order = [cur] + [v for k, v in sorted(refs.items()) if b"/v/" in k and v != cur] + [v for k, v in sorted(refs.items()) if b"/trash/" in k]
        out: dict[str, bytes] = {}
        for head in order:
            for sha, c in self._all_commits([head]).items():
                out.setdefault(self._meta(c)["id"], sha)
        self._index[doc] = (key, out)
        return out

    def _commit_of(self, doc: str, cid: str):
        sha = self._cids(doc).get(cid)
        if not sha:
            raise HistoryError("That checkpoint isn't in the history any more.")
        return self.repo.object_store[sha]

    def _new_cid(self, doc: str, t: float) -> str:
        base = _dt.datetime.fromtimestamp(t).strftime("%Y%m%d-%H%M%S-") + f"{int(round(t * 1000)) % 1000:03d}"
        taken, cid, n = self._cids(doc), base, 1
        while cid in taken:
            n += 1
            cid = f"{base}-{n}"
        return cid

    # Checkpoints --------------------------------------------------------------------------------

    def checkpoint(self, doc: str, files: dict, *, kind: str = "save", note: str | None = None,
                   named: bool = False, t: float | None = None, name: str | None = None,
                   path: str | None = None, words: int | None = None, version: str | None = None,
                   cid: str | None = None, extra_parents: list[str] | None = None,
                   info: dict | None = None, skip_same: bool = True) -> dict:
        """Keep the document as it is (`files`) as a checkpoint on its current alternate version
        (or `version`). kind: "save", "editing" (unsaved work, every few minutes), "named",
        "restore", "combine", "import". named: kept until deleted, under `note`. A first checkpoint
        makes the document's record. Unless skip_same is False, a checkpoint identical to the
        newest one isn't made again (that one is returned, named now if this one was to be and it had
        no name; one with another name already stays as it is, and this one is made beside it).
        Returns its entry (see `entries`)."""
        t = time.time() if t is None else float(t)
        if cid is not None and not _CID_RE.fullmatch(cid):
            raise ValueError(f"not a checkpoint id: {cid!r}")
        with self._locked():
            try:
                rec = self.record(doc)
            except HistoryError:
                if not self.repair(doc):   # (empty after a power cut: rebuilt from its history, then on)
                    raise
                rec = self.record(doc)
            if rec is None:
                rec = self._new_record(doc, name or (os.path.basename(path) if path else None),
                                       os.path.abspath(path) if path else None, t)
                self._save_record(rec)
            version = version or rec.get("current") or MAIN
            if version not in rec["versions"]:
                raise HistoryError("That draft isn't there any more.")
            head = self._head(doc, version)
            tree = self._tree(files)
            if skip_same and head and not extra_parents:
                last = self.repo.object_store[head]
                m = self._meta(last)
                has = rec["labels"].get(m["id"])
                if last.tree == tree and not (named and note and has and has != note):
                    if named and note and not has:
                        rec["labels"][m["id"]] = note   # (the newest, unnamed, takes the name)
                        self._save_record(rec)
                    return self._entry(m, rec, version)
            cid = cid or self._new_cid(doc, t)
            if cid in self._cids(doc):
                raise HistoryError(f"There is already a checkpoint {cid}.")
            parents = [head] if head else []
            others = []
            for other in extra_parents or []:   # (a checkpoint id, or {"doc", "id"}: another document's)
                odoc, oid = (other.get("doc") or doc, other["id"]) if isinstance(other, dict) else (doc, other)
                parents.append(self._commit_of(odoc, oid).id)
                others.append((odoc, oid))
            meta = {"id": cid, "t": t, "kind": kind, "version": version}
            if words is not None:
                meta["words"] = words
            if name or path:
                meta["name"] = name or os.path.basename(path)
            if note:
                meta["note"] = note
            if others:
                meta["combined"] = [oid for _, oid in others]
                docs = sorted({odoc for odoc, _ in others if odoc != doc})
                if docs:
                    meta["combined_doc"] = docs[0]
            meta.update(info or {})
            title = note or {"save": "Saved", "editing": "While editing", "restore": "Restored",
                             "combine": "Combined", "import": "Saved"}.get(kind, kind.capitalize())
            sha = self._commit(tree, parents, meta, title)
            ref = self._vref(doc, version)
            if named and note:   # (the name kept first: stopped in between, the checkpoint is never a nameless one, thinned)
                rec["labels"][cid] = note
                self._save_record(rec)
            ok = self._ref("add_if_new", ref, sha) if head is None else self._ref("set_if_equals", ref, head, sha)
            if not ok:
                if named and note:
                    rec["labels"].pop(cid, None)
                    self._save_record(rec)
                raise HistoryError("The history changed meanwhile; try again.")
            if not (info or {}).get("imported"):
                rec.pop("adopt_path", None)   # (the app's own checkpoint: the file carries the id now)
                rec.pop("adopt_file", None)
            if path:
                rec["path"], rec["name"] = os.path.abspath(path), name or os.path.basename(path)
            self._save_record(rec)
            return self._entry(meta, rec, version)

    def add_older(self, doc: str, items, version: str | None = None, skip_same: bool = False) -> list[str]:
        """Checkpoints from before (an import), put into the version's line by their times: under
        checkpoints made since, between others where their times fall. `items`: dicts {"files",
        "t", and as `checkpoint` takes them: "cid", "kind", "note", "named", "name", "path",
        "words", "info"}, oldest first, read one at a time. They're stored without holding the
        store (saves go on meanwhile) and joined into the line at the end. skip_same: one identical
        to the one before it is left out. The checkpoint ids added."""
        from dulwich.objects import Commit
        made: list[tuple[float, bytes, dict]] = []
        taken: set[str] = set()
        with self._guard:
            self._busy += 1
        try:
            have = dict(self._cids(doc)) if self.record(doc) else {}
            # (an import stopped after joining its checkpoints in but before noting them, run
            # again, would bring them in twice under new ids: one with the same content and time is
            # the same checkpoint)
            there = {(self.repo.object_store[sha].tree, float(self._meta(self.repo.object_store[sha])["t"]))
                     for sha in have.values()}
            last_tree = None
            for it in items:
                t = float(it["t"])
                cid = it.get("cid")
                if cid is not None and not _CID_RE.fullmatch(cid):
                    raise ValueError(f"not a checkpoint id: {cid!r}")
                if cid in have or cid in taken:
                    continue
                tree = self._tree(it["files"], fresh=True)
                if (tree, t) in there or (skip_same and tree == last_tree):
                    last_tree = tree
                    continue
                last_tree = tree
                if cid is None:
                    base = _dt.datetime.fromtimestamp(t).strftime("%Y%m%d-%H%M%S-") + f"{int(round(t * 1000)) % 1000:03d}"
                    cid, n = base, 1
                    while cid in have or cid in taken:
                        n += 1
                        cid = f"{base}-{n}"
                taken.add(cid)
                meta = {"id": cid, "t": t, "kind": it.get("kind") or "save"}
                if it.get("words") is not None:
                    meta["words"] = it["words"]
                if it.get("name") or it.get("path"):
                    meta["name"] = it.get("name") or os.path.basename(it["path"])
                if it.get("note"):
                    meta["note"] = it["note"]
                meta.update(it.get("info") or {})
                title = it.get("note") or {"save": "Saved", "editing": "While editing"}.get(meta["kind"], "Saved")
                made.append((t, self._commit(tree, [], meta, title),
                             {k: it.get(k) for k in ("named", "note", "name", "path")}))   # (not its files: one at a time)
            if not made:
                return []
            with self._locked():
                rec = self.record(doc)
                if rec is None:
                    last = made[-1][2]
                    rec = self._new_record(doc, last.get("name") or (os.path.basename(last["path"]) if last.get("path") else None),
                                           os.path.abspath(last["path"]) if last.get("path") else None, made[-1][0])
                    self._save_record(rec)
                version = version or rec.get("current") or MAIN
                head = self._head(doc, version)
                line = list(reversed(self._chain(head)))   # (oldest first)
                for c in line:   # (one made meanwhile with the same id: it stays, the older one doesn't)
                    taken.discard(self._meta(c)["id"])
                new = [(t, sha) for t, sha, it in made if self._meta(self.repo.object_store[sha])["id"] in taken]
                merged, i = [], 0
                for c in line:
                    ct = self._meta(c)["t"]
                    while i < len(new) and new[i][0] <= ct:
                        merged.append((self.repo.object_store[new[i][1]], False))
                        i += 1
                    merged.append((c, True))
                merged += [(self.repo.object_store[sha], False) for _, sha in new[i:]]
                prev = None
                for c, existing in merged:
                    parents = ([prev] if prev else []) + (list(c.parents[1:]) if existing else [])
                    if list(c.parents) == parents:
                        prev = c.id
                        continue
                    n = Commit()
                    n.tree, n.author, n.committer = c.tree, c.author, c.committer
                    n.author_time, n.commit_time = c.author_time, c.commit_time
                    n.author_timezone, n.commit_timezone = c.author_timezone, c.commit_timezone
                    n.encoding, n.message, n.parents = c.encoding, c.message, parents
                    self._add(n)
                    prev = n.id
                added = [self._meta(self.repo.object_store[sha])["id"] for _, sha in new]
                names = {}
                for t, sha, it in made:
                    cid = self._meta(self.repo.object_store[sha])["id"]
                    if cid in taken and it.get("named") and it.get("note"):
                        names[cid] = it["note"]
                if names:   # (the names kept first: stopped in between, none is lost)
                    rec["labels"].update(names)
                    self._save_record(rec)
                ref = self._vref(doc, version)
                ok = self._ref("add_if_new", ref, prev) if head is None else self._ref("set_if_equals", ref, head, prev)
                if not ok:
                    for cid in names:
                        rec["labels"].pop(cid, None)
                    self._save_record(rec)
                    raise HistoryError("The history changed meanwhile; try again.")
                if not rec.get("path") and made[-1][2].get("path"):
                    rec["path"] = os.path.abspath(made[-1][2]["path"])
                    rec["name"] = made[-1][2].get("name") or os.path.basename(rec["path"])
                self._save_record(rec)
                return added
        finally:
            with self._guard:
                self._busy -= 1

    def _entry(self, meta: dict, rec: dict, version: str | None = None) -> dict:
        label = rec.get("labels", {}).get(meta["id"])
        return {"id": meta["id"], "t": meta["t"], "kind": meta.get("kind", "save"),
                "note": label if label is not None else meta.get("note"), "named": label is not None,
                "words": meta.get("words"), "name": meta.get("name"),
                "version": meta.get("version") or version, "restored_from": meta.get("restored_from"),
                "replaced": meta.get("replaced"), "combined": meta.get("combined"),
                "combined_doc": meta.get("combined_doc")}

    def entry(self, doc: str, cid: str) -> dict:
        """One checkpoint's entry (see `entries`), whichever draft it's on."""
        return self._entry(self._meta(self._commit_of(doc, cid)), self.record(doc) or {})

    def entries(self, doc: str, version: str | None = None) -> list[dict]:
        """A version's checkpoints (the current one's by default), newest first, back through the
        checkpoints it started from: {"id", "t", "kind", "note", "named", "words", "name",
        "version", "restored_from", "combined"}."""
        rec = self.record(doc)
        if rec is None:
            return []
        version = version or rec.get("current") or MAIN
        return [self._entry(self._meta(c), rec, version) for c in self._chain(self._head(doc, version))]

    def listed(self, doc: str) -> set[str]:
        """The checkpoints the document's drafts list, whichever draft (what `entries` of each has):
        none of a deleted draft's, nor one still here only as what another was combined from. Empty
        when there's no such document; HistoryError when its record can't be read."""
        heads = {k: v for k, v in self._refs(doc).items() if b"/v/" in k}
        key = tuple(sorted(heads.items()))
        got = self._lines.get(doc)
        if got is None or got[0] != key:
            got = (key, {self._meta(c)["id"] for head in heads.values() for c in self._chain(head)})
            self._lines[doc] = got
        return set(got[1])

    def latest(self, doc: str, version: str | None = None) -> dict | None:
        got = self.entries(doc, version)
        return got[0] if got else None

    def files(self, doc: str, cid: str) -> dict[str, bytes]:
        """A checkpoint's files: {"assets/x.png": blob id}; read one with `read`."""
        c = self._commit_of(doc, cid)
        out: dict[str, bytes] = {}

        def walk(tree_id: bytes, prefix: str) -> None:
            for e in self.repo.object_store[tree_id].items():
                name = prefix + e.path.decode("utf-8")
                if e.mode & 0o040000:
                    walk(e.sha, name + "/")
                else:
                    out[name] = e.sha
        walk(c.tree, "")
        return out

    def read(self, doc: str, cid: str, name: str) -> bytes:
        """One file of a checkpoint."""
        got = self.files(doc, cid).get(name)
        if got is None:
            raise HistoryError(f"That checkpoint has no {name}.")
        return self.repo.object_store[got].data

    def extract(self, doc: str, cid: str, folder: str, only=None) -> list[str]:
        """A checkpoint's files written into a folder (those named in `only`, else all; ones
        already there with the same content are left). The names written."""
        done = []
        for name, blob in self.files(doc, cid).items():
            if only is not None and name not in only:
                continue
            dest = os.path.join(folder, *name.split("/"))
            data = self.repo.object_store[blob].data
            if os.path.isfile(dest) and os.path.getsize(dest) == len(data):
                with open(dest, "rb") as fh:
                    if fh.read() == data:
                        done.append(name)
                        continue
            os.makedirs(os.path.dirname(dest), exist_ok=True)
            tmp = f"{dest}.{os.getpid()}.{threading.get_ident()}.tmp"
            try:
                with open(tmp, "wb") as fh:
                    fh.write(data)
                _kept.replace(tmp, dest)   # (Windows: tried again while someone has dest open)
            except BaseException:
                try:
                    os.remove(tmp)
                except OSError:
                    pass
                raise
            done.append(name)
        return done

    def same_content(self, doc: str, files: dict) -> str | None:
        """The newest checkpoint holding exactly these files (any version), or None."""
        tree = self._tree(files, write=False)
        best = None
        for cid, sha in self._cids(doc).items():
            c = self.repo.object_store[sha]
            if c.tree == tree and (best is None or c.commit_time > best[1]):
                best = (cid, c.commit_time)
        return best[0] if best else None

    def name(self, doc: str, cid: str, note: str | None) -> None:
        """Give a checkpoint a name (kept until deleted), or take it away (None or empty)."""
        with self._locked():
            rec = self._need(doc)
            self._commit_of(doc, cid)
            if note and note.strip():
                rec["labels"][cid] = note.strip()
            else:
                rec["labels"].pop(cid, None)
            self._save_record(rec)

    def restore(self, doc: str, cid: str, version: str | None = None, t: float | None = None,
                normalise=None) -> dict:
        """Bring a checkpoint back as the newest one ("Restored from …"): nothing after it is lost,
        so a restore can itself be undone by restoring the checkpoint before it. normalise(files):
        the files as the app will save them once it has opened them (a checkpoint imported from
        before History, say, that the app writes a little differently), so the save after the
        restore is the same content and no second checkpoint is made."""
        with self._locked():
            old = self._commit_of(doc, cid)
            m = self._meta(old)
            rec = self._need(doc)
            dt = _dt.datetime.fromtimestamp(m["t"])
            when = f"{dt.day} {dt.strftime('%b %Y, %H:%M')}"
            label = rec["labels"].get(cid) or m.get("note")
            note = f"Restored from {when}" + (f" (“{label}”)" if label else "")
            files = self.files(doc, cid)
            content = {n: self.repo.object_store[b].data for n, b in files.items()}
            if normalise is not None:
                content = normalise(content) or content
            head = self._head(doc, version or rec.get("current") or MAIN)
            info = {"restored_from": cid}
            if head:   # (the document as it was before: never thinned, so the restore can be undone)
                info["replaced"] = self._meta(self.repo.object_store[head])["id"]
            return self.checkpoint(doc, content, kind="restore", note=note, t=t, version=version,
                                   words=m.get("words"), name=m.get("name"), skip_same=False,
                                   info=info)

    def undo_restore(self, doc: str, cid: str, t: float | None = None, normalise=None) -> dict:
        """Undo Restore (or Undo Combine): the document as it was just before the restore or
        combine `cid` (its "replaced" checkpoint) brought back the same way, as a new checkpoint;
        nothing is lost either way."""
        m = self._meta(self._commit_of(doc, cid))
        if m.get("kind") not in ("restore", "combine") or not m.get("replaced"):
            raise HistoryError("There's nothing to undo there: that checkpoint isn't a restore or a combine.")
        return self.restore(doc, m["replaced"], version=m.get("version"), t=t, normalise=normalise)

    # Thinning, deleting -------------------------------------------------------------------------

    def _keepers(self, doc: str, rec: dict, rules: dict | None = None) -> set[str]:
        """Checkpoints never thinned: named ones, ones a version or copy started from, ones combined
        into another, combines themselves, the document as it was before each restore or combine (so
        each stays undoable), and (unless the person's thin_imported) the copies imported from
        before History."""
        imported = not settings(rules)["thin_imported"]
        keep = set(rec.get("labels", {}))
        for v in rec.get("versions", {}).values():
            if v.get("from"):
                keep.add(v["from"])
        keep.update(rec.get("started_from_here", []))
        if (rec.get("parent") or {}).get("checkpoint"):   # (a copy: where it started, its base when combined back)
            keep.add(rec["parent"]["checkpoint"])
        commits = self._all_commits(self._refs(doc).values())
        for sha, c in commits.items():
            m = self._meta(c)
            if m.get("replaced"):
                keep.add(m["replaced"])
            elif m.get("kind") == "restore" and c.parents and c.parents[0] in commits:
                keep.add(self._meta(commits[c.parents[0]])["id"])
            if m.get("combined"):
                keep.add(m["id"])
                keep.update(m["combined"])
                if c.parents and c.parents[0] in commits:   # (the document before the combine: so it can be undone)
                    keep.add(self._meta(commits[c.parents[0]])["id"])
            if imported and m.get("imported"):
                keep.add(m["id"])
        return keep

    def _rewrite(self, doc: str, version: str, drop: set[str]) -> int:
        """The version's line of checkpoints without those in `drop` (never its newest)."""
        head = self._head(doc, version)
        chain = self._chain(head)
        if not chain:
            return 0
        drop = drop - {self._meta(chain[0])["id"]}
        ids = [self._meta(c)["id"] for c in chain]
        if not drop & set(ids):
            return 0
        oldest_first = list(reversed(chain))
        first = next(i for i, c in enumerate(oldest_first) if self._meta(c)["id"] in drop)
        base = oldest_first[first - 1].id if first > 0 else None
        gone = 0
        from dulwich.objects import Commit
        for c in oldest_first[first:]:
            if self._meta(c)["id"] in drop:
                gone += 1
                continue
            n = Commit()
            n.tree, n.author, n.committer = c.tree, c.author, c.committer
            n.author_time, n.commit_time = c.author_time, c.commit_time
            n.author_timezone, n.commit_timezone = c.author_timezone, c.commit_timezone
            n.encoding, n.message = c.encoding, c.message
            n.parents = ([base] if base else []) + list(c.parents[1:])
            self._add(n)
            base = n.id
        if not self._ref("set_if_equals", self._vref(doc, version), head, base):
            raise HistoryError("The history changed meanwhile; try again.")
        return gone

    def thin_out(self, doc: str, rules: dict | None = None, now: float | None = None) -> int:
        """Thin every version's checkpoints by the person's rules (`thin`). How many went."""
        now = time.time() if now is None else now
        with self._locked():
            rec = self.record(doc)
            if rec is None:
                return 0
            keep = self._keepers(doc, rec, rules)
            gone = 0
            for version in list(rec["versions"]):
                items = [{"id": m["id"], "t": m["t"], "keep": m["id"] in keep}
                         for m in (self._meta(c) for c in self._chain(self._head(doc, version)))]
                kept_ids = {e["id"] for e in thin(items, now, rules)}
                gone += self._rewrite(doc, version, {e["id"] for e in items} - kept_ids)
            return gone

    def delete(self, doc: str, cids: list[str], version: str | None = None) -> int:
        """Checkpoints removed from a version (named or not; the app asks first). Never its newest:
        that's the document as it is. How many went."""
        with self._locked():
            rec = self._need(doc)
            gone = self._rewrite(doc, version or rec.get("current") or MAIN, set(cids))
            for cid in cids:
                if cid not in self._cids(doc):
                    rec["labels"].pop(cid, None)
            self._save_record(rec)
            return gone

    # Alternate versions -------------------------------------------------------------------------

    def versions(self, doc: str) -> list[dict]:
        """The document's alternate versions: {"id", "name", "current", "created", "from", "latest"}
        (latest: its newest checkpoint's entry), the current one first."""
        rec = self.record(doc)
        if rec is None:
            return []
        out = []
        for vid, v in rec["versions"].items():
            head = self._head(doc, vid)
            latest = self._entry(self._meta(self.repo.object_store[head]), rec, vid) if head else None
            out.append({"id": vid, "name": v["name"], "current": vid == rec["current"], "created": v.get("created"),
                        "from": v.get("from"), "latest": latest})
        out.sort(key=lambda v: (not v["current"], v.get("created") or 0))
        return out

    def _version_id(self, rec: dict, version: str) -> str:
        if version in rec["versions"]:
            return version
        for vid, v in rec["versions"].items():   # (by name too)
            if v["name"] == version:
                return vid
        raise HistoryError("That draft isn't there any more.")

    def _free_version(self, doc: str, rec: dict) -> str:
        """The next draft id nothing uses: not in the record, its trash, nor the refs (a join
        stopped before its record was written leaves a draft's ref)."""
        used = set(rec["versions"]) | {e.get("version") for e in rec.get("trash", [])}
        n = max(int(rec.get("next_version", 2)), 2)
        while f"v{n}" in used or self._head(doc, f"v{n}"):
            n += 1
        return f"v{n}"

    def new_version(self, doc: str, name: str, from_cid: str | None = None, switch: bool = True,
                    now: float | None = None) -> str:
        """An alternate version, starting from a checkpoint (the current version's newest by
        default). Its id; the current version too unless switch is False."""
        name = (name or "").strip()
        if not name:
            raise HistoryError("A draft needs a name.")
        with self._locked():
            rec = self._need(doc)
            if any(v["name"].casefold() == name.casefold() for v in rec["versions"].values()):
                raise HistoryError(f"There is already a draft called “{name}”.")
            if from_cid is None:
                head = self._head(doc, rec["current"])
                if not head:
                    raise HistoryError("Save the document once before starting a draft.")
                start = head
                from_cid = self._meta(self.repo.object_store[head])["id"]
            else:
                start = self._commit_of(doc, from_cid).id
            vid = self._free_version(doc, rec)
            if not self._ref("add_if_new", self._vref(doc, vid), start):
                raise HistoryError("The history changed meanwhile; try again.")
            rec["next_version"] = int(vid[1:]) + 1
            rec["versions"][vid] = {"name": name, "created": time.time() if now is None else now, "from": from_cid}
            if switch:
                rec["current"] = vid
            self._save_record(rec)
            return vid

    def switch_version(self, doc: str, version: str) -> dict | None:
        """Make another alternate version the current one; its newest checkpoint's entry (the app
        then opens that)."""
        with self._locked():
            rec = self._need(doc)
            vid = self._version_id(rec, version)
            rec["current"] = vid
            self._save_record(rec)
            head = self._head(doc, vid)
            return self._entry(self._meta(self.repo.object_store[head]), rec, vid) if head else None

    def rename_version(self, doc: str, version: str, name: str) -> None:
        name = (name or "").strip()
        if not name:
            raise HistoryError("A draft needs a name.")
        with self._locked():
            rec = self._need(doc)
            vid = self._version_id(rec, version)
            if any(v["name"].casefold() == name.casefold() for k, v in rec["versions"].items() if k != vid):
                raise HistoryError(f"There is already a draft called “{name}”.")
            rec["versions"][vid]["name"] = name
            self._save_record(rec)

    def delete_version(self, doc: str, version: str, now: float | None = None) -> None:
        """An alternate version removed (the app asks first). Not the current one, nor the last.
        It can be brought back for TRASH_DAYS days (`deleted_versions`, `undelete_version`)."""
        now = time.time() if now is None else now
        with self._locked():
            rec = self._need(doc)
            vid = self._version_id(rec, version)
            if vid == rec["current"]:
                raise HistoryError("Switch to another draft before deleting this one.")
            if len(rec["versions"]) < 2:
                raise HistoryError("A document keeps at least one draft.")
            ref, head = self._vref(doc, vid), self._head(doc, vid)
            if head:
                trash = f"refs/docs/{doc}/trash/{vid}-{int(now)}".encode()
                if not self._ref("add_if_new", trash, head):   # (never drop a version not safely in the trash)
                    raise HistoryError("The history changed meanwhile; try again.")
                self._ref("remove_if_equals", ref, head)
            rec["trash"].append({"version": vid, "deleted": now, "ref": f"{vid}-{int(now)}", **rec["versions"].pop(vid)})
            self._save_record(rec)

    def deleted_versions(self, doc: str) -> list[dict]:
        rec = self.record(doc)
        return [{k: e.get(k) for k in ("ref", "name", "deleted")} for e in (rec or {}).get("trash", [])]

    def undelete_version(self, doc: str, ref: str) -> str:
        """A deleted alternate version brought back (under its old name, or a free one). Its id."""
        with self._locked():
            rec = self._need(doc)
            got = next((e for e in rec["trash"] if e["ref"] == ref), None)
            if got is None:
                raise HistoryError("That draft is gone for good.")
            tref = f"refs/docs/{doc}/trash/{ref}".encode()
            head = self.repo.refs[tref]
            vid = self._free_version(doc, rec)
            rec["next_version"] = int(vid[1:]) + 1
            name, n = got["name"], 1
            while any(v["name"] == name for v in rec["versions"].values()):
                n += 1
                name = f"{got['name']} ({n})"
            self._ref("add_if_new", self._vref(doc, vid), head)
            self._ref("remove_if_equals", tref, head)
            rec["versions"][vid] = {"name": name, "created": got.get("created"), "from": got.get("from")}
            rec["trash"] = [e for e in rec["trash"] if e["ref"] != ref]
            self._save_record(rec)
            return vid

    # Copies: Save As, a Finder duplicate, Open as Copy ----------------------------------------

    def fork(self, parent: str, new_doc: str | None = None, at: str | None = None, *, path: str | None = None,
             name: str | None = None, carry: bool = True, now: float | None = None) -> str:
        """A new document from another's checkpoint (its current version's newest by default),
        whose history starts with the original's past up to there, names and all (carry False:
        nothing; its first checkpoint starts it). Its id."""
        new_doc = new_doc or new_document_id()
        now = time.time() if now is None else now
        with self._locked():
            prec = self._need(parent)
            if self.record(new_doc) is not None:
                raise HistoryError("That document already has a history.")
            if at is None:
                head = self._head(parent, prec["current"])
                at = self._meta(self.repo.object_store[head])["id"] if head else None
            start = self._commit_of(parent, at).id if at else None
            rec = self._new_record(new_doc, name or (os.path.basename(path) if path else None),
                                   os.path.abspath(path) if path else None, now)
            rec["parent"] = {"doc": parent, "checkpoint": at}
            if at:   # (kept in the original, carried or not: what a copy is combined back against)
                prec.setdefault("started_from_here", [])
                if at not in prec["started_from_here"]:
                    prec["started_from_here"].append(at)
                self._save_record(prec)
            if carry and start:
                self._ref("add_if_new", self._vref(new_doc, MAIN), start)
                carried = {self._meta(c)["id"] for c in self._all_commits([start]).values()}
                rec["labels"] = {cid: note for cid, note in prec.get("labels", {}).items() if cid in carried}
            self._save_record(rec)
            return new_doc

    def place(self, doc: str | None, path: str, id_at=None, rules: dict | None = None, choice: str | None = None,
              files: dict | None = None, *, here=None, kin=None) -> dict:
        """A document about to be saved at `path` (its id `doc`, or None: it has none yet): which
        history its checkpoints go to, by the person's rule for Finder duplicates (settings'
        "duplicates", or `choice` once they've been asked). {"doc": the id the file should carry
        (new when it changed), "status": "new" | "same" | "moved" | "duplicate", "ask": True when
        the app should ask first ("own", "share" or "empty"), "changed": whether the id changed}.
        `files`: the document's checkpoint files, to start a duplicate's history at the checkpoint
        it's a copy of (else the original's newest). A file without an id takes up the imported
        history waiting for it (`adoptable`; here, kin: see there), followed to where it is now
        when it was renamed or moved outside the app ("moved")."""
        if not doc:
            adopted = self.adoptable(path, here, kin)
            if adopted:
                with self._locked():
                    rec = self.record(adopted)
                    if rec is not None and rec.get("adopt_path"):
                        if _kept.same_path(rec["adopt_path"]) == _kept.same_path(path):
                            return {"doc": adopted, "status": "same", "ask": False, "changed": True}
                        rec["adopt_path"] = rec["path"] = os.path.abspath(path)
                        rec["name"] = os.path.basename(path)
                        self._save_record(rec)
                        return {"doc": adopted, "status": "moved", "ask": False, "changed": True}
            return {"doc": new_document_id(), "status": "new", "ask": False, "changed": True}
        status = self.claim(doc, path, id_at)
        if status != "duplicate":
            return {"doc": doc, "status": status, "ask": False, "changed": False}
        how = choice or settings(rules)["duplicates"]
        if how == "ask":
            return {"doc": doc, "status": status, "ask": True, "changed": False}
        if how == "share":   # (both files kept as this history's: neither is taken for a copy again)
            with self._locked():
                rec = self._need(doc)
                known = {_kept.same_path(p) for p in rec.get("shared", [])}
                for p in (rec.get("path"), path):
                    if p and _kept.same_path(p) not in known:
                        rec.setdefault("shared", []).append(os.path.abspath(p))
                        known.add(_kept.same_path(p))
                self._save_record(rec)
            return {"doc": doc, "status": status, "ask": False, "changed": False}
        at = self.same_content(doc, files) if files else None
        new = self.fork(doc, at=at, path=path, carry=(how == "own"))
        return {"doc": new, "status": status, "ask": False, "changed": True}

    def forget(self, doc: str) -> None:
        """A document's history removed entirely (its refs and record; `prune` frees the room)."""
        with self._locked():
            for ref in self._refs(doc):
                self._ref("remove_if_equals", ref, None)
            self._ref("remove_if_equals", self._mref(doc), None)
            for ref in [k for k in self.repo.refs.as_dict() if k.startswith(f"refs/pushed/{doc}/".encode())]:
                self._ref("remove_if_equals", ref, None)   # (what its backup holds, kept for the lease)
            try:
                os.remove(self._record_path(doc))
            except OSError:
                pass
            self._index.pop(doc, None)
            self._metas.pop(doc, None)

    # Joining a history from elsewhere (an export, a backup) -------------------------------------

    def join(self, doc: str, refs: dict, incoming: dict | None, *, label: str = "imported",
             now: float | None = None, synced: dict | None = None) -> dict:
        """A document's history from elsewhere taken in; its objects must be in the store already.
        refs: its refs as the store names them under refs/docs/<doc>/ ({"v/v1": commit id,
        "trash/v3-<t>": …}); incoming: its portable record (checked first). A document this store
        hasn't seen is taken as it is. One it has is joined, never duplicated and nothing lost: a
        draft whose newest checkpoint this one has changes nothing; one that has this one's newest
        and more moves ahead (by checkpoint ids; or, synced {draft: commit}, one this draft still
        is since it was last sent or brought in: its newest may have been thinned there since); one
        that went its own way comes in as a draft of its own
        ("<name> (imported)"); a draft this one doesn't have comes in; names this one hasn't given
        come in (this one's win). Done again (stopped half way, or the same file opened twice), it
        changes nothing more. {"doc", "status": "new" | "joined" | "unchanged", "added": [draft
        ids], "moved": [draft ids], "reload": whether the current draft moved ahead}."""
        now = time.time() if now is None else now
        kept = clean_portable(incoming or {}, doc)
        heads = {k[2:]: bytes(v) for k, v in refs.items() if k.startswith("v/") and safe_version(k[2:])}
        trash = {k[6:]: bytes(v) for k, v in refs.items() if k.startswith("trash/") and _TRASH_RE.fullmatch(k[6:])}
        store = self.repo.object_store
        for sha in list(heads.values()) + list(trash.values()):
            if sha not in store or store[sha].type_name != b"commit":
                raise HistoryError("That history is incomplete, so it wasn't taken in.")
        if not heads:
            raise HistoryError("That history has no checkpoints.")
        with self._locked():
            try:
                rec = self.record(doc)
            except HistoryError:
                if not self.repair(doc, now):
                    raise
                rec = self.record(doc)
            if rec is None:   # (new here: as it was, its record last, so stopped half way it's done again)
                for vid, sha in heads.items():
                    self._ref("set_if_equals", self._vref(doc, vid), None, sha)
                for ref, sha in trash.items():
                    self._ref("set_if_equals", f"refs/docs/{doc}/trash/{ref}".encode(), None, sha)
                rec = self._record_from(doc, heads, trash, kept, now)
                self._save_record(rec)
                self._index.pop(doc, None)
                return {"doc": doc, "status": "new", "added": sorted(heads), "moved": [], "reload": False}
            added, moved, changed = [], [], False
            have = {vid: self._head(doc, vid) for vid in rec["versions"]}
            have_ids = {vid: set(self._ids_from(store[h])) for vid, h in have.items() if h}
            stray = {}   # (a draft's ref a join stopped half way left, its record not written)
            prefix = f"refs/docs/{doc}/v/".encode()
            for k, v in self.repo.refs.as_dict().items():
                if k.startswith(prefix) and k[len(prefix):].decode() not in rec["versions"]:
                    stray[k[len(prefix):].decode()] = v
            gone_ids = []
            for e in rec.get("trash", []):
                try:
                    gone_ids.append(set(self._ids_from(store[self.repo.refs[f"refs/docs/{doc}/trash/{e['ref']}".encode()]])))
                except KeyError:
                    pass
            names = {v["name"].casefold() for v in rec["versions"].values()}

            def free_name(base: str, own: bool) -> str:
                """Its own name when it's free (own), else "<name> (imported)", "(imported 2)"…"""
                got, n = (base if own else f"{base} ({label})"), 1
                while got.casefold() in names:
                    n += 1
                    got = f"{base} ({label})" if own and n == 2 else f"{base} ({label} {n})"
                names.add(got.casefold())
                return got

            for vid in sorted(heads, key=lambda v: int(v[1:])):
                sha = heads[vid]
                inc = self._ids_from(store[sha])
                ids, tip = set(inc), self._meta(store[sha])["id"]
                mine = have.get(vid)
                # (by checkpoint ids, the newest of each side: one side's newest among the other's
                # checkpoints means it's behind, whatever either side has thinned since)
                if mine is not None or vid in rec["versions"]:
                    if mine == sha or (mine is not None and tip in have_ids[vid]):
                        continue   # (nothing new)
                    if mine is None or self._meta(store[mine])["id"] in ids or (synced or {}).get(vid) == mine:   # (it moves ahead)
                        self._ref("set_if_equals", self._vref(doc, vid), mine, sha)
                        moved.append(vid)
                        changed = True
                        continue
                if any(tip in x for x in have_ids.values()) or any(tip in x for x in gone_ids):
                    continue   # (another draft here has it, or it was deleted here)
                theirs = kept.get("versions", {}).get(vid, {})
                same = next((k for k, v in stray.items() if v == sha), None)
                new = same or (vid if vid not in rec["versions"] and not self._head(doc, vid)
                               and vid not in {e.get("version") for e in rec.get("trash", [])} else self._free_version(doc, rec))
                base = theirs.get("name") or (rec["versions"].get(vid) or {}).get("name") or f"Draft {vid[1:]}"
                name = free_name(base, own=vid not in rec["versions"])
                common = [c for c in ids if any(c in x for x in have_ids.values())]
                start = max(common, key=lambda c: self._meta(inc[c])["t"]) if common else theirs.get("from")
                if not same:
                    self._ref("set_if_equals", self._vref(doc, new), None, sha)
                rec["versions"][new] = {"name": name, "created": now, "from": start}
                rec["next_version"] = max(int(rec.get("next_version", 2)), int(new[1:]) + 1)
                have_ids[new] = ids
                added.append(new)
                changed = True
            known = {e["ref"] for e in rec.get("trash", [])}
            for ref, sha in trash.items():
                if ref in known:
                    continue
                e = next((dict(x) for x in kept.get("trash", []) if x["ref"] == ref), None) or {
                    "version": ref.rpartition("-")[0], "deleted": now, "ref": ref,
                    "name": f"Deleted draft {ref.rpartition('-')[0][1:]}", "created": None, "from": None}
                self._ref("set_if_equals", f"refs/docs/{doc}/trash/{ref}".encode(), None, sha)
                rec.setdefault("trash", []).append(e)
                changed = True
            for cid, note in kept.get("labels", {}).items():
                if cid not in rec["labels"]:
                    rec["labels"][cid] = note
                    changed = True
            for cid in kept.get("started_from_here", []):
                if cid not in rec.setdefault("started_from_here", []):
                    rec["started_from_here"].append(cid)
                    changed = True
            if not rec.get("parent") and kept.get("parent"):
                rec["parent"] = kept["parent"]
                changed = True
            if changed:
                self._save_record(rec)
            self._index.pop(doc, None)
            return {"doc": doc, "status": "joined" if changed else "unchanged", "added": added, "moved": moved,
                    "reload": rec.get("current") in moved}   # (the open draft moved ahead: the app opens its newest)

    # Combining ----------------------------------------------------------------------------------

    def _ids_from(self, commit) -> dict[str, object]:
        """Checkpoint id -> commit, for every checkpoint this one came from (itself too)."""
        return {self._meta(c)["id"]: c for c in self._all_commits([commit.id]).values()}

    def ancestor(self, doc: str, a: str, other: str | None = None, b: str | None = None) -> dict | None:
        """The checkpoint to combine a (of `doc`) and b (of `other`, `doc` by default) against, three
        ways: the newest both came from, by checkpoint id (so thinning doesn't lose it). Two drafts
        share their past; so do a copy and its original (Open as Copy, Save As, a Finder duplicate)
        when the copy carried it; a copy that started empty is combined against the checkpoint it
        was copied from (its record's "parent", kept in the original for this). {"doc": where to
        read it, "id"}, or None when they share nothing."""
        other = other or doc
        ca, cb = self._commit_of(doc, a), self._commit_of(other, b)
        mine, theirs = self._ids_from(ca), self._ids_from(cb)
        for cid, c in sorted(theirs.items(), key=lambda kv: (kv[1].commit_time, self._meta(kv[1])["t"]), reverse=True):
            if cid in mine and mine[cid].tree == c.tree:   # (ids are a document's own: two saved in the same
                return {"doc": doc if cid in self._cids(doc) else other, "id": cid}   # millisecond aren't one)
        if other != doc:
            for copy, orig, orig_ids in ((doc, other, theirs), (other, doc, mine)):
                par = (self.record(copy) or {}).get("parent") or {}
                if par.get("doc") == orig and par.get("checkpoint") in orig_ids:
                    return {"doc": orig, "id": par["checkpoint"]}
        return None

    def common_ancestor(self, doc: str, a: str, b: str, other: str | None = None) -> str | None:
        """`ancestor`'s checkpoint id (b of `other` when given), or None."""
        got = self.ancestor(doc, a, other, b)
        return got["id"] if got else None

    def combine(self, doc: str, files: dict, theirs: str, *, other: str | None = None, note: str | None = None,
                t: float | None = None, words: int | None = None, name: str | None = None,
                path: str | None = None, version: str | None = None) -> dict:
        """The result of combining (the app merged the content, three ways against `ancestor`) kept
        as a checkpoint on the current draft: it came from both the draft's newest and `theirs` (a
        checkpoint of `other`, another document, when given; else of this one, another draft's),
        so a later combine of the same two starts from here. Undone like a restore (undo_restore):
        the document as it was before is kept for that. note: what's shown ("Combined with …" by
        default). Its entry."""
        with self._locked():
            rec = self._need(doc)
            version = version or rec.get("current") or MAIN
            src = {"doc": other, "id": theirs} if other and other != doc else theirs
            if other and other != doc:
                orec = self.record(other) or {}
                what = f"“{orec['name']}”" if orec.get("name") else "a copy"
            else:
                what = next((f"the draft “{v['name']}”" for vid, v in rec["versions"].items()
                             if vid != version and (h := self._head(doc, vid)) and self._meta(self.repo.object_store[h])["id"] == theirs),
                            "an earlier checkpoint")
            head = self._head(doc, version)
            info = {"replaced": self._meta(self.repo.object_store[head])["id"]} if head else {}
            return self.checkpoint(doc, files, kind="combine", note=note or f"Combined with {what}", t=t, words=words,
                                   name=name, path=path, version=version, extra_parents=[src], info=info,
                                   skip_same=False)

    # Room ----------------------------------------------------------------------------------------

    def _reachable(self, heads) -> set[bytes]:
        """Every object these commits need."""
        out: set[bytes] = set()
        for sha, c in self._all_commits(heads).items():
            out.add(sha)
            todo = [c.tree]
            while todo:
                t = todo.pop()
                if t in out:
                    continue
                out.add(t)
                for e in self.repo.object_store[t].items():
                    if e.mode & 0o040000:
                        todo.append(e.sha)
                    else:
                        out.add(e.sha)
        return out

    def _object_sizes(self) -> dict[bytes, int]:
        """Each stored object's room on disk (loose: its file; packed: its share of the pack)."""
        sizes: dict[bytes, int] = {}
        objects = os.path.join(self.repo.path, "objects")
        for d in os.listdir(objects):
            if len(d) == 2:
                for n in os.listdir(os.path.join(objects, d)):
                    try:
                        sizes[(d + n).encode()] = os.path.getsize(os.path.join(objects, d, n))
                    except OSError:
                        pass
        for pack in self.repo.object_store.packs:
            entries = sorted((off, sha) for sha, off, _ in pack.index.iterentries())
            end = os.path.getsize(getattr(pack, "_data_path", None) or pack._basename + ".pack") - 20
            for i, (off, sha) in enumerate(entries):
                nxt = entries[i + 1][0] if i + 1 < len(entries) else end
                sha = sha if len(sha) == 40 else sha.hex().encode()
                sizes[sha] = nxt - off
        return sizes

    def room(self) -> dict:
        """The room history takes: {"bytes": all of it, "documents": {id: {"own", "shared"}}} —
        own: what only this document's checkpoints use (freed if its history went); shared: what
        it uses that other documents use too."""
        sizes = self._object_sizes()
        per = {d["id"]: self._reachable(self._refs(d["id"]).values()) for d in self.documents()}
        count: dict[bytes, int] = {}
        for objs in per.values():
            for o in objs:
                count[o] = count.get(o, 0) + 1
        docs = {}
        for doc, objs in per.items():
            own = sum(sizes.get(o, 0) for o in objs if count[o] == 1)
            docs[doc] = {"own": own, "shared": sum(sizes.get(o, 0) for o in objs if count[o] > 1)}
        return {"bytes": _kept.tree_bytes(self.root), "documents": docs}

    def too_big(self, rules: dict | None = None) -> bool:
        """Whether all history together has passed the size the person set (warn_gb)."""
        r = settings(rules)
        return bool(r["warn_gb"]) and _kept.tree_bytes(self.root) > r["warn_gb"] * 1024 ** 3

    def prune(self, now: float | None = None, grace: float = HOUR, compact: bool = False) -> dict:
        """Upkeep: deleted versions past TRASH_DAYS go; objects nothing uses any more are removed
        once they're `grace` seconds old (younger ones may be another app's import on its way in:
        add_older stores them before joining them up, without the store's lock); small loose
        objects go into one pack (figures stay as they are). compact (the person's "compact"
        setting): where this computer has git, everything in use is packed with git instead, each
        object stored as its difference from a similar one (`compact`); if that can't be done,
        as without. {"removed", "packed", "compacted": compact's answer or None}; {"stopped": True}
        and nothing done when the app is closing (`stopping`).
        Refs are never removed for want of a record: a record lost or unreadable must not take the
        document's history with it (forget removes a document's refs before its record)."""
        now = time.time() if now is None else now
        with self._locked():
            if self.stopping.is_set():
                return {"removed": 0, "packed": 0, "stopped": True}
            if self._busy:   # (older checkpoints on their way in: their objects aren't joined up yet)
                return {"removed": 0, "packed": 0, "deferred": True}
            for d in self.documents():
                rec = self.record(d["id"])
                old = [e for e in rec.get("trash", []) if now - e.get("deleted", now) > TRASH_DAYS * DAY]
                for e in old:
                    self._ref("remove_if_equals", f"refs/docs/{d['id']}/trash/{e['ref']}".encode(), None)
                if old:
                    rec["trash"] = [e for e in rec["trash"] if e not in old]
                    self._save_record(rec)
            self._index.clear()
            live = self._reachable(self.repo.refs.as_dict().values())
            store = self.repo.object_store
            removed, wall, loose_live = 0, time.time(), 0
            for sha in list(store._iter_loose_objects()):
                if sha in live:
                    try:
                        loose_live += os.path.getsize(store._get_shafile_path(sha))
                    except OSError:
                        pass
                    continue
                try:
                    if wall - os.path.getmtime(store._get_shafile_path(sha)) < grace:
                        continue
                    store.delete_loose_object(sha)
                    removed += 1
                except OSError:   # (gone meanwhile)
                    pass
            self._sweep_leftovers(wall)
            git = find_git() if compact else None
            if git and loose_live < COMPACT_LOOSE and len(store.packs) <= 1:
                git = "not yet"   # (little new since the last: the next upkeep, when there's more)
            packed = 0 if git or self.stopping.is_set() else self._pack_small(live)
            git = None if git == "not yet" else git
            self._blobs.clear()
        got = self.compact(git) if git else None   # (git works without the store's lock: saves go on)
        if got is not None and got.get("error") and not self.stopping.is_set():
            with self._locked():   # (git couldn't: packed as without it)
                packed = self._pack_small(self._reachable(self.repo.refs.as_dict().values()))
        return {"removed": removed, "packed": packed, "compacted": got}

    def compact(self, git: str | None = None, timeout: float | None = None) -> dict:
        """Everything in use packed by git (`find_git`), each object kept as its difference from
        a similar one where that's smaller (re-made figures, a manuscript's text): history takes a
        fraction of the room. git runs without the store's lock, so saves go on meanwhile, and
        removes nothing (no -d): its new pack is checked, then under the lock an old pack goes only
        when everything in it still in use is in the new one, and a loose object only when it's
        in the new one (so a checkpoint made meanwhile, or an import's objects not joined up yet,
        stay). {"packed": objects, "packs_removed", "loose_removed", "seconds"}, or {"error"} with
        nothing removed, or {"skipped"} when another app is compacting, or {"stopped"} when the app
        is closing (`stopping`: git is stopped at once; what it was writing is only ever its own
        temporary files, which upkeep sweeps, or a whole new pack beside the old ones)."""
        git = git or find_git()
        if not git:
            return {"error": "no git"}
        import subprocess
        repo_dir = self.repo.path
        pack_dir = os.path.join(repo_dir, "objects", "pack")
        os.makedirs(pack_dir, exist_ok=True)
        fd = os.open(os.path.join(self.root, "compact.lock"), os.O_RDWR | os.O_CREAT, 0o600)
        if not try_lock(fd):
            os.close(fd)
            return {"skipped": "another app is compacting"}
        try:
            before = {n for n in os.listdir(pack_dir) if n.endswith(".pack")}
            env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
            env.update(GIT_CONFIG_NOSYSTEM="1", GIT_TERMINAL_PROMPT="0", LC_ALL="C")
            cmd = [git, "-c", "safe.directory=*", "-c", "pack.writeReverseIndex=false", "-c", "repack.writeBitmaps=false",
                   "-c", "core.bigFileThreshold=" + COMPACT_BIG, "--git-dir", repo_dir,
                   "repack", "-a", "-q", "--no-write-bitmap-index", *COMPACT_ARGS]
            t0 = time.monotonic()
            try:
                rc, _, err = run_git(cmd, env, timeout or COMPACT_TIMEOUT, self.stopping)
            except Stopped:
                return {"stopped": True}
            except (OSError, subprocess.SubprocessError) as exc:
                return {"error": f"{type(exc).__name__}: {exc}"[:300]}
            if rc != 0:
                return {"error": f"git {rc}: " + err.decode("utf-8", "replace").strip()[-300:]}
            if self.stopping.is_set():   # (git's new pack stays beside the old ones, all whole: the next upkeep tidies)
                return {"stopped": True}
            with self._locked():
                store = self.repo.object_store
                store._update_pack_cache()
                new = [p for p in store.packs if os.path.basename(p._basename) + ".pack" not in before]
                if not new:
                    return {"error": "git made no new pack"}
                have: set[bytes] = set()
                for p in new:
                    p.check_length_and_checksum()   # (raises when the pack and its index disagree)
                    have.update(_hex(n) for n, _, _ in p.index.iterentries())
                live = self._reachable(self.repo.refs.as_dict().values())
                gone = 0
                for p in [p for p in store.packs if p not in new]:
                    if all(_hex(n) in have or _hex(n) not in live for n, _, _ in p.index.iterentries()):
                        gone += self._remove_pack(p)
                store._update_pack_cache()
                loose = 0
                for sha in list(store._iter_loose_objects()):
                    if sha in have:
                        try:
                            store.delete_loose_object(sha)
                            loose += 1
                        except OSError:
                            pass
                self._blobs.clear()
                return {"packed": len(have), "packs_removed": gone, "loose_removed": loose,
                        "seconds": round(time.monotonic() - t0, 1)}
        except Exception as exc:   # noqa: BLE001 (never a save's problem: nothing was removed before the checks)
            return {"error": f"{type(exc).__name__}: {exc}"[:300]}
        finally:
            unlock(fd)
            os.close(fd)

    def _remove_pack(self, pack) -> bool:
        """A pack no longer needed (what it holds that's in use is in another) removed: not while
        another thread is reading it (`_close_pack`), and never half: its .pack goes first, and
        when that can't go (Windows: open in another program, git's export say) the pack stays
        whole beside the new one, for the next upkeep. Whether it went."""
        if not _close_pack(pack, PACK_WAIT):
            return False
        base = pack._basename
        try:
            os.remove(base + ".pack")
        except FileNotFoundError:
            pass
        except OSError:
            return False
        for ext in (".idx", ".rev", ".bitmap", ".mtimes"):
            try:
                os.remove(base + ext)
            except OSError:
                pass   # (an index without its pack is no pack: swept an hour on)
        return True

    def _sweep_leftovers(self, wall: float) -> None:
        """Lock and part-written files left by writes stopped half way (the app killed), and a
        removed pack's index that couldn't go with it (Windows: open just then), an hour on."""
        objects = os.path.join(self.repo.path, "objects")
        for where, _, names in os.walk(objects):
            have = set(names)
            for n in names:
                stem, ext = os.path.splitext(n)
                if (n.endswith((".lock", ".tmp")) or n.startswith(("tmp_", ".tmp-"))
                        or (ext in (".idx", ".rev", ".bitmap", ".mtimes") and stem + ".pack" not in have
                            and os.path.basename(where) == "pack")):
                    p = os.path.join(where, n)
                    try:
                        if wall - os.path.getmtime(p) > HOUR:
                            os.remove(p)
                    except OSError:
                        pass

    def _pack_small(self, live: set[bytes]) -> int:
        """Small loose objects (checkpoints' text, folders, commits), and the old packs' objects
        still used, written as one pack; figures stay loose (packing them would hold them all in
        memory at once)."""
        store = self.repo.object_store
        objects_dir = os.path.join(self.repo.path, "objects")
        small = []
        for sha in store._iter_loose_objects():
            if sha not in live:   # (one not used yet stays loose: prune's grace decides on it)
                continue
            p = os.path.join(objects_dir, sha[:2].decode(), sha[2:].decode())
            try:
                if os.path.getsize(p) <= SMALL:
                    small.append(sha)
            except OSError:
                pass
        old = [p for p in store.packs if _pack_bytes(p) <= SMALL_PACK]   # (a big one, git's, is left to `compact`)
        dead = sum(1 for pack in old for name, _, _ in pack.index.iterentries()
                   if (name.hex().encode() if len(name) == 20 else name) not in live)
        if len(small) < 64 and len(old) <= 1 and not dead:
            return 0
        names, have = list(small), set(small)   # (each once: one can be both loose and packed)
        for pack in old:
            for name, _, _ in pack.index.iterentries():
                sha = _hex(name)
                if sha in live and sha not in have:
                    have.add(sha)
                    names.append(sha)
        new = None
        if names:   # (counted first, then each read as it's written: one object in memory at a time)
            from dulwich.pack import full_unpacked_object
            new = store.add_pack_data(len(names), (full_unpacked_object(store[sha]) for sha in names))
        for pack in old:
            if new is not None and pack.name() == new.name():
                continue
            self._remove_pack(pack)
        store._update_pack_cache()
        for sha in small:
            try:
                store.delete_loose_object(sha)
            except OSError:
                pass
        return len(names)


_GONE_WAITS = (0.002, 0.01, 0.05, 0.2)   # s between a read's tries when its pack was swapped out under it


def _pack_gone(exc: BaseException) -> bool:
    """Whether a read failed because the pack it was in was swapped out just then (its mapping
    closed and its files removed by packing in another thread: its objects are in the new pack)."""
    from dulwich.pack import PackFileDisappeared
    if isinstance(exc, (PackFileDisappeared, FileNotFoundError)):
        return True
    if isinstance(exc, ValueError):
        text = str(exc)
        return "closed" in text or "mmap" in text
    return isinstance(exc, OSError) and exc.errno == 9   # (EBADF: its file closed)


def _steady_reads(objects) -> None:
    """A repository's object store whose reads go on when packing swaps a pack out from under them:
    `_close_pack` never closes a pack while a read is inside it, but a reader that has found its
    object in a pack and not yet started reading it can meet the pack closed and gone a moment
    later. dulwich copes when it's the pack's index; here it copes when it's the data: the read is
    tried again (the old pack forgotten, the new one found), a few times over a fraction of a second."""
    def steady(fn):
        def call(*a, **k):
            for wait in (*_GONE_WAITS, None):
                try:
                    return fn(*a, **k)
                except Exception as exc:   # noqa: BLE001 (only a swapped pack's go round again: _pack_gone)
                    if wait is None or not _pack_gone(exc):
                        raise
                time.sleep(wait)
                try:
                    objects._update_pack_cache()   # (forgets packs whose files are gone, finds the new one)
                except (BufferError, OSError):
                    pass   # (another reader is inside a pack just then: the next try finds its way anyway)
        call.__wrapped__ = fn
        return call
    for name in ("get_raw", "contains_packed"):
        if hasattr(objects, name) and not hasattr(getattr(objects, name), "__wrapped__"):
            setattr(objects, name, steady(getattr(objects, name)))


def _file_identity(path: str | None) -> list | None:
    """Which file this is, whatever its name or folder (a rename or a move on the same disk keeps
    it; a copy, or the file saved again, doesn't): [device, inode, size, modified (ns)], or None
    when there's no file there."""
    if not path:
        return None
    try:
        st = os.stat(path)
    except OSError:
        return None
    if not st.st_ino:   # (a file system that gives files no numbers: nothing to know it by)
        return None
    return [int(st.st_dev), int(st.st_ino), int(st.st_size), int(st.st_mtime_ns)]


def _hex(name) -> bytes:
    return name.hex().encode() if len(name) == 20 else name


def _close_pack(pack, wait: float) -> bool:
    """A pack's files and mappings let go, unless another thread is reading it for longer than
    `wait` seconds: then False, and the pack as it was. dulwich reads an object straight out of
    the pack's mapping (a view into it); its own close forgets the mapping first and then finds it
    in use (BufferError), leaving the file open and the reader a pack that's gone. A mapping in use
    refuses to close and is unchanged, so it's tried until it's free. The data's mapping goes
    first; the index's after it (its reads last a moment) and the files last."""
    data, idx = getattr(pack, "_data", None), getattr(pack, "_idx", None)
    deadline = time.monotonic() + max(0.0, wait)
    for i, obj in enumerate((data, idx)):
        m = getattr(obj, "_contents", None)
        if m is None or not hasattr(m, "close") or getattr(m, "closed", True):
            continue   # (not opened, already closed, or bytes: nothing mapped)
        while True:
            try:
                m.close()
                break
            except BufferError:
                now = time.monotonic()
                if i == 0 and now > deadline:
                    return False   # (nothing closed yet: the reader goes on as before)
                if i == 1 and now > deadline + 2.0:
                    break   # (never seen: dulwich's close leaves this one mapping to the reader)
                time.sleep(0.005)
    try:
        pack.close()
    except BufferError:   # (only the index's mapping, in use past all waiting: freed when its reader ends)
        pack._data = pack._idx = None
    return True


def run_git(cmd: list[str], env: dict, timeout: float, stop: threading.Event | None = None) -> tuple[int, bytes, bytes]:
    """git run (stdin empty, stdout and stderr read): (returncode, stdout, stderr). Stopped at once
    when `stop` is set (the app is closing: raises Stopped), or after `timeout` (TimeoutExpired)."""
    import subprocess
    p = subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env,
                         creationflags=_NO_WINDOW)
    deadline = time.monotonic() + timeout
    try:
        while True:
            try:
                out, err = p.communicate(timeout=0.1)
                return p.returncode, out, err
            except subprocess.TimeoutExpired:
                if stop is not None and stop.is_set():
                    raise Stopped() from None
                if time.monotonic() > deadline:
                    raise subprocess.TimeoutExpired(cmd[:1], timeout) from None
    except BaseException:
        p.kill()
        p.communicate()
        raise


def _pack_bytes(pack) -> int:
    try:
        return os.path.getsize(pack._basename + ".pack")
    except OSError:
        return 0


_GIT: dict = {}


def find_git() -> str | None:
    """A git program on this computer that `compact` can use (2.20 or later), or None. On a Mac,
    /usr/bin/git is only a stand-in that offers to install Apple's developer tools when they
    aren't there, so it's never run: the tools' own git is, when they are."""
    if "path" in _GIT:
        return _GIT["path"]
    import shutil as _sh
    import subprocess
    import sys
    found = _sh.which("git")
    if sys.platform == "darwin":
        cands = ([found] if found and os.path.realpath(found) != "/usr/bin/git" else []) + [
            "/opt/homebrew/bin/git", "/usr/local/bin/git", "/Library/Developer/CommandLineTools/usr/bin/git",
            "/Applications/Xcode.app/Contents/Developer/usr/bin/git"]
    else:
        cands = [found]
    _GIT["path"] = None
    for c in cands:
        if not c or not os.path.isfile(c) or not os.access(c, os.X_OK):
            continue
        try:
            r = subprocess.run([c, "--version"], capture_output=True, timeout=10, stdin=subprocess.DEVNULL,
                               creationflags=_NO_WINDOW)
            m = re.match(rb"git version (\d+)\.(\d+)", r.stdout)
            if r.returncode == 0 and m and (int(m.group(1)), int(m.group(2))) >= (2, 20):
                _GIT["path"] = c
                break
        except (OSError, ValueError, Exception):   # noqa: BLE001 (any trouble: not this one)
            continue
    return _GIT["path"]


_TRASH_RE = re.compile(r"v\d{1,6}-\d{1,12}")


def _num(v):
    return float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) else None


def clean_portable(p: dict, doc: str) -> dict:
    """A portable record (`portable`) read from a repository, an export or a backup, kept only
    where it's well formed (what came from elsewhere is never trusted): ValueError when it's
    another document's."""
    if not isinstance(p, dict):
        raise ValueError("not a record")
    if p.get("id") not in (None, doc):
        raise ValueError("another document's record")
    out: dict = {}
    if isinstance(p.get("name"), str):
        out["name"] = p["name"][:500]
    if isinstance(p.get("app"), str):
        out["app"] = p["app"][:64]
    if _num(p.get("created")) is not None:
        out["created"] = _num(p["created"])
    par = p.get("parent")
    if isinstance(par, dict) and isinstance(par.get("doc"), str) and _ID_RE.fullmatch(par["doc"]):
        cp = par.get("checkpoint")
        out["parent"] = {"doc": par["doc"], "checkpoint": cp if isinstance(cp, str) and _CID_RE.fullmatch(cp) else None}
    vs = p.get("versions")
    if isinstance(vs, dict):
        out["versions"] = {}
        for vid, v in vs.items():
            if safe_version(vid) and isinstance(v, dict) and isinstance(v.get("name"), str) and v["name"].strip():
                fr = v.get("from")
                out["versions"][vid] = {"name": v["name"][:200], "created": _num(v.get("created")),
                                        "from": fr if isinstance(fr, str) and _CID_RE.fullmatch(fr) else None}
    if safe_version(p.get("current") or ""):
        out["current"] = p["current"]
    if isinstance(p.get("labels"), dict):
        out["labels"] = {k: v[:500] for k, v in p["labels"].items()
                         if isinstance(k, str) and _CID_RE.fullmatch(k) and isinstance(v, str) and v.strip()}
    if isinstance(p.get("trash"), list):
        out["trash"] = []
        for e in p["trash"]:
            if (isinstance(e, dict) and isinstance(e.get("ref"), str) and _TRASH_RE.fullmatch(e["ref"])
                    and safe_version(e.get("version") or "") and isinstance(e.get("name"), str)):
                fr = e.get("from")
                out["trash"].append({"version": e["version"], "deleted": _num(e.get("deleted")) or 0.0, "ref": e["ref"],
                                     "name": e["name"][:200], "created": _num(e.get("created")),
                                     "from": fr if isinstance(fr, str) and _CID_RE.fullmatch(fr) else None})
    nv = p.get("next_version")
    if isinstance(nv, int) and not isinstance(nv, bool) and 2 <= nv <= 999999:
        out["next_version"] = nv
    if isinstance(p.get("started_from_here"), list):
        out["started_from_here"] = [c for c in p["started_from_here"] if isinstance(c, str) and _CID_RE.fullmatch(c)]
    return out


def safe_version(name: str) -> bool:
    return bool(_VERSION_RE.fullmatch(name or ""))


def remove_store(root: str) -> None:
    """A store's folder removed (tests)."""
    shutil.rmtree(root, ignore_errors=True)
