"""Bringing a library from format 1 to format 2 (format.py's docstring says what each holds).

    upgrade.needed(lib)                         True for a format-1 library this version may change
    upgrade.upgrade(lib, by="archive 0.4.0")    backed up, migrated, one checkpoint: {"upgraded", "backup", ...}
    upgrade.backups(upgrade.backup_dir_for(lib))   the backups kept for a library

The migration is deterministic: the same files give the same bytes on every device (note ids are
kept, their times copied, "upgraded.at" is the time of the last format-1 checkpoint and the
checkpoint itself is made with that time and by "archive"), so two devices that upgrade the same
library write the same checkpoint and merge to nothing. Before it, the library's tracked files at
its last format-1 checkpoint are kept in a zip (`<settings>/backups/<library id>/before-format-2-
<YYYYMMDD-HHMMSS>.zip` in archive's layout; nothing removes them) and that checkpoint is kept under
`refs/archive/before-format-2`.

After the upgrade a format-2 library stays format 2: a format-1 file that comes in later (an older
copy of archive still syncing, a checkpoint from before the upgrade put back by Library History) is
brought to format 2 in the same checkpoint (keep_format2): notes left inside a reference move to
their own files, folders/labels/annotations files get "format": 2, and an archive.json written as
format 1 again is upgraded again (the whole library migrated the same way, so nothing differs).

prose never upgrades a library: it reads both formats through store.Library.
"""
from __future__ import annotations

import copy
import datetime as _dt
import json
import os
import re
import time
import zipfile

from . import format as fmt
from .. import kept as _kept

APP = "archive"            # who upgrades, as "upgraded.by" says it ("archive <version>": archive sets it at start)
BY = "archive"             # the upgrade checkpoint's author (the same on every device)
BACKUP_REF = b"refs/archive/before-format-2"
# (checkpoint messages: kept in the library, the same bytes on every device, so never translated
# here; the app translates the notice it shows)
MESSAGE = "Library updated for this version of archive (a backup was kept)"   # i18n-ignore
FOLD_MESSAGE = "Brought changes from an older copy of archive up to date"   # i18n-ignore
BACKUP_PREFIX = "before-format-2-"
_FORMAT1 = re.compile(rb'\n  "format": 1[,\n]')   # (a file's own top-level "format": 1, as dumps writes it)


def needed(lib) -> bool:
    """Whether a library is older than this version's format and may be upgraded here."""
    return lib.version < fmt.FORMAT and lib.access() == "write"


# Where backups go ---------------------------------------------------------------------------------

def backup_dir_for(lib) -> str:
    """Where a library's backups are kept: archive's layout (<settings>/libraries/<id>/repo) puts them
    in <settings>/backups/<library id>; a library folder elsewhere keeps them in .git/archive/backups."""
    path = os.path.abspath(lib.path)
    parent = os.path.dirname(path)
    if os.path.basename(path) == "repo" and os.path.basename(os.path.dirname(parent)) == "libraries":
        settings = os.path.dirname(os.path.dirname(parent))
        return os.path.join(settings, "backups", lib.id or os.path.basename(parent))
    return os.path.join(path, ".git", "archive", "backups")


def backups(folder: str) -> list[dict]:
    """The backups in a folder, newest first: [{"path", "name", "size", "made" (ISO, from the name)}]."""
    out = []
    try:
        names = os.listdir(folder)
    except OSError:
        return []
    for n in names:
        if not (n.startswith(BACKUP_PREFIX) and n.endswith(".zip")):
            continue
        p = os.path.join(folder, n)
        try:
            st = os.stat(p)
        except OSError:
            continue
        stamp = n[len(BACKUP_PREFIX):-4].split("_")[0]
        try:
            made = _dt.datetime.strptime(stamp, "%Y%m%d-%H%M%S").strftime("%Y-%m-%dT%H:%M:%S")
        except ValueError:
            made = time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime(st.st_mtime))
        out.append({"path": p, "name": n, "size": st.st_size, "made": made})
    return sorted(out, key=lambda b: (b["made"], b["name"]), reverse=True)


# The migration (pure: file contents in, file contents out) ------------------------------------------

def _meta2(meta: dict, at: str, by: str, keep_upgraded=None) -> dict:
    m = copy.deepcopy(meta)
    m["format"] = fmt.FORMAT
    m["read_requires"] = fmt.READ_REQUIRES
    if "files" in m:
        m["files"] = fmt.files_value(m["files"] if isinstance(m["files"], dict) else fmt.files_kind(m), 2)
    up = copy.deepcopy(keep_upgraded) if keep_upgraded else [u for u in m.get("upgraded") or [] if isinstance(u, dict)]
    if not any(u.get("from") == 1 and u.get("to") == 2 for u in up):
        up.append({"from": 1, "to": 2, "at": at, "by": by})
    m["upgraded"] = up
    return m


def _legacy_note_id(ref_id: str, i: int, n: dict) -> str:
    nid = n.get("id")
    if isinstance(nid, str) and fmt.ID_RE.match(nid) and nid.startswith("n"):
        return nid
    return fmt.hashed_id("n", f"{ref_id}/{i}/{n.get('created', '')}/{n.get('text', '')}")


def _combine_notes(have: dict, new: dict) -> dict:
    """The same note found in two places (a note copied onto two references by an older merge): on
    both, with the later-changed text (the first one found when they were changed at the same time)."""
    out = copy.deepcopy(have)
    out["refs"] = sorted(set(have.get("refs") or []) | set(new.get("refs") or []))
    if str(new.get("modified") or "") > str(have.get("modified") or ""):
        for k, v in new.items():
            if k not in ("refs", "id", "format"):
                out[k] = copy.deepcopy(v)
    return out


def migrate_objects(files: dict, at: str = "", by: str = "", keep_upgraded=None) -> dict:
    """Format-1 files (their contents read as JSON, by library path) as format 2: only the paths that
    change, with each one's new content (reference files without "notes", their notes as files of
    their own, "format": 2 on every file but the inbox's). Deterministic: the same input gives the
    same output on every device."""
    out: dict = {}
    notes: dict = {}
    for rel in sorted(files):
        obj = files[rel]
        if not isinstance(obj, dict):
            continue
        if fmt.format_of(obj) > fmt.FORMAT:
            continue   # (a newer version's file: left as it is)
        if rel == "archive.json":
            if fmt.format_of(obj) < 2:
                out[rel] = _meta2(obj, at, by, keep_upgraded)
        elif rel.startswith("refs/") and rel.endswith(".json"):
            if "notes" in obj or fmt.format_of(obj) < 2:
                ref = copy.deepcopy(obj)
                legacy = ref.pop("notes", None) or []
                ref["format"] = fmt.FORMAT
                out[rel] = ref
                rid = ref.get("id") or os.path.basename(rel)[:-5]
                for i, n in enumerate(legacy):
                    if not isinstance(n, dict):
                        continue
                    nid = _legacy_note_id(rid, i, n)
                    note = fmt.note_from_legacy({**n, "id": nid}, rid)
                    notes[nid] = _combine_notes(notes[nid], note) if nid in notes else note
        elif rel in ("folders.json", "labels.json", "dismissed.json") or rel.startswith("annotations/"):
            if fmt.format_of(obj) < 2:
                out[rel] = {**copy.deepcopy(obj), "format": fmt.FORMAT}
    for nid, note in notes.items():
        out[fmt.note_path(nid)] = note
    return out


# On a library's files ---------------------------------------------------------------------------------

def _tracked_json(lib) -> list[str]:
    """The library's JSON files that the migration may change (the inbox's and notes' left out)."""
    out = [p for p in ("archive.json", "folders.json", "labels.json", "dismissed.json") if os.path.exists(lib._abs(p))]
    for top in ("refs", "annotations"):
        root = lib._abs(top)
        try:
            buckets = sorted(os.listdir(root))
        except OSError:
            continue
        for b in buckets:
            try:
                names = sorted(os.listdir(os.path.join(root, b)))
            except OSError:
                continue
            out += [f"{top}/{b}/{n}" for n in names if n.endswith(".json") and fmt.ID_RE.match(n[:-5])]
    return out


def _read_all(lib, rels: list[str]) -> dict:
    def one(rel):
        try:
            with open(lib._abs(rel), "rb") as fh:
                return rel, json.loads(fh.read().decode("utf-8"))
        except (OSError, ValueError):
            return rel, None
    if len(rels) > 200:
        from concurrent.futures import ThreadPoolExecutor
        with ThreadPoolExecutor(8) as pool:
            return dict(pool.map(one, rels))
    return dict(one(r) for r in rels)


def migrate_tree(lib, at: str, by: str, keep_upgraded=None) -> list[str]:
    """Every file of a library's folder brought to format 2 (written, not yet a checkpoint). Note
    files the references' notes become are written whole (a note file already there is replaced:
    the migration is the same on every device). The paths written."""
    files = _read_all(lib, _tracked_json(lib))
    changes = migrate_objects(files, at, by, keep_upgraded)
    for rel in sorted(changes):
        lib._write(rel, changes[rel])
    lib._notes = None   # (the notes cache read again)
    return sorted(changes)


def _commit_time(repo, sha) -> int:
    return int(repo[sha].commit_time)


def _iso(t: int) -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(t))


def make_backup(lib, folder: str | None = None) -> str | None:
    """A zip of the library's tracked files at its last checkpoint (not the attached files' bytes,
    which the upgrade doesn't change: the repository holds their small pointers, and those are in
    it), in `folder` (backup_dir_for), and that checkpoint kept as refs/archive/before-format-2.
    The zip's path (None: no checkpoint yet)."""
    from .store import _walk
    folder = folder or backup_dir_for(lib)
    repo = lib._repo()
    try:
        from .store import MAIN
        if MAIN not in repo.refs:
            return None
        head = repo.refs[MAIN]
        os.makedirs(folder, exist_ok=True)
        stamp = time.strftime("%Y%m%d-%H%M%S", time.localtime())
        path = os.path.join(folder, f"{BACKUP_PREFIX}{stamp}.zip")
        n = 1
        while os.path.exists(path):
            n += 1
            path = os.path.join(folder, f"{BACKUP_PREFIX}{stamp}_{n}.zip")
        tmp = path + ".tmp"
        with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as z:
            for rel, sha, _mode in _walk(repo.object_store, repo[head].tree):
                z.writestr(rel, repo[sha].data)
            z.writestr(".archive-backup.json", fmt.dumps({"library": lib.id, "name": lib.name, "checkpoint": head.decode(),
                                                            "format": fmt.format_of(lib.meta), "made": fmt.now()}))
        _kept.replace(tmp, path)
        repo.refs[BACKUP_REF] = head
        return path
    finally:
        repo.close()


def upgrade(lib, by: str | None = None, backup_dir: str | None = None, scan: bool = True) -> dict:
    """A format-1 library brought to format 2: changes not yet kept made a checkpoint of their own
    (scan), the backup, the migration, one checkpoint (MESSAGE). Does nothing to a library already at
    format 2. {"upgraded": bool, "from", "to", "backup", "checkpoint", "files"}."""
    with lib.lock():
        if not needed(lib):
            return {"upgraded": False, "from": lib.version, "to": lib.version, "backup": None, "checkpoint": None, "files": 0}
        if scan:
            lib.checkpoint("Changes made outside archive", scan=True)   # i18n-ignore (a checkpoint message)
        elif lib.pending():
            lib.checkpoint("Changes not yet kept")   # i18n-ignore (a checkpoint message)
        repo = lib._repo()
        try:
            from .store import MAIN
            head = repo.refs[MAIN] if MAIN in repo.refs else None
            when = _commit_time(repo, head) if head is not None else int(time.time())
        finally:
            repo.close()
        backup = make_backup(lib, backup_dir)
        paths = migrate_tree(lib, _iso(when), by or APP)
        sha = lib.checkpoint(MESSAGE, by=BY, paths=paths, when=when)
        return {"upgraded": True, "from": 1, "to": fmt.FORMAT, "backup": backup, "checkpoint": sha, "files": len(paths)}


# Keeping a format-2 library format 2 --------------------------------------------------------------

def _peek(lib, rel: str) -> bytes | None:
    data = lib._written.get(rel)
    if data is None:
        try:
            with open(lib._abs(rel), "rb") as fh:
                data = fh.read()
        except OSError:
            return None
    return data


def fold_paths(lib, paths) -> list[str]:
    """Files of a format-2 library an older copy wrote (or a checkpoint from before the upgrade put
    back) brought to format 2 in place: notes inside a reference to their own files (a note file
    already there keeps its other references and takes the text changed later), "format": 2 on
    folders, labels, dismissed and annotations files. The paths written."""
    written: list[str] = []
    for rel in sorted(set(paths or [])):
        if not rel.endswith(".json") or rel.startswith(("inbox/", "notes/")) or rel == "archive.json":
            continue
        data = _peek(lib, rel)
        if data is None:
            continue
        old = _FORMAT1.search(data) is not None
        if rel.startswith("refs/") and not (old or b'"notes": [\n' in data):
            continue
        if not rel.startswith("refs/") and not old:
            continue
        try:
            obj = json.loads(data.decode("utf-8"))
        except ValueError:
            continue
        changes = migrate_objects({rel: obj})
        for out_rel, content in sorted(changes.items()):
            nid = fmt.note_id_of(out_rel)
            if nid:
                have = lib.note(nid)
                if have is not None:
                    content = _combine_notes(have, content)
                    content["deleted"] = None
                    if content == have:
                        continue
                lib._write_note(content)
            else:
                lib._write(out_rel, content)
            written.append(out_rel)
    return written


def keep_format2(lib, paths, was_version: int, keep_upgraded=None) -> list[str]:
    """After files changed in a library that was format 2 (was_version: its archive.json's format at
    the last checkpoint): an archive.json written as format 1 again upgrades the whole library again
    (the same migration, the upgrade's record kept), else format-1 files among these paths are
    folded in (fold_paths). The paths written."""
    if was_version < 2:
        return []
    now = lib.version
    if now > fmt.FORMAT:
        return []
    if now < 2:
        up = keep_upgraded or []
        first = next((u for u in up if u.get("from") == 1 and u.get("to") == 2), None)
        return migrate_tree(lib, (first or {}).get("at") or fmt.now(), (first or {}).get("by") or APP, keep_upgraded=up or None)
    return fold_paths(lib, paths)
