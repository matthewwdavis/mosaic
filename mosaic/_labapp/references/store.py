"""A library on disk (format.py's layout): reading it, changing it, and its checkpoints.

    lib = Library.create(path, "My Library", by="Matthew Davis")   # a new one (a git repository too)
    lib = Library(path)                                             # an existing one
    ref = lib.add({"title": "...", "author": [...]}, origin={"via": "identifier"})
    lib.change(ref["id"], flags={"starred": True})
    lib.checkpoint("Added Stamler 2015")                            # one local checkpoint (a git commit)
    lib.revert(commit)                                              # a checkpoint's changes taken back (undo)

Every write takes the library's lock (labapp.oslock on a file in .git, and a lock in this process),
so archive and prose can both be running. Reading needs no lock: each file is replaced whole
(format.write_json), never written in place.

Checkpoints are made here with dulwich's objects directly (a tree made from the last checkpoint's
and the files changed since), not through git's index, which dulwich makes slowly for a library of
20,000 references; the index is brought up to date for the files changed, so the folder is also a
correct git working copy. Attached files' bytes are kept outside the repository (objects/<sha256>
beside it, archive's settings layout; or .git/archive/objects for a library folder elsewhere); the
repository holds Git LFS's small pointer for each (unless the library keeps its files on a branch:
archive.json "files": "branch", the sync agent's fallback).
"""
from __future__ import annotations

import contextlib
import copy
import hashlib
import json
import mimetypes
import os
import shutil
import stat
import threading
import time

from .. import kept, oslock
from . import format as fmt
from . import keys as keymod

MAIN = b"refs/heads/main"
LOCK_WAIT = 15.0   # seconds a write waits for another program's write to finish


class LibraryError(Exception):
    """Why a library can't be read or changed, in words for the person."""


class Library:
    def __init__(self, path: str, objects_dir: str | None = None):
        self.path = os.path.abspath(os.path.expanduser(path))
        if not os.path.isfile(os.path.join(self.path, "archive.json")):
            raise LibraryError(f"There's no archive library at {self.path}")
        if objects_dir is None:
            parent = os.path.dirname(self.path)
            objects_dir = (os.path.join(parent, "objects") if os.path.basename(self.path) == "repo"
                           else os.path.join(self.path, ".git", "archive", "objects"))
        self.objects_dir = objects_dir
        self._thread_lock = threading.RLock()
        self._depth = 0
        self._fd = None
        self._pending: set[str] = set()
        self._written: dict[str, bytes] = {}
        self.changes = 0   # (counts every write through this object: what caches of it compare)
        self._keymap: dict | None = None
        self._keymap_at = 0.0
        self._keymap_stamp: tuple = ()

    def __repr__(self) -> str:
        return f"Library({self.path!r})"

    # Making one ---------------------------------------------------------------------------------

    @classmethod
    def create(cls, path: str, name: str, kind: str = "personal", by: str = "", files: str | None = "lfs",
               objects_dir: str | None = None, library_id: str | None = None) -> "Library":
        """A new, empty library at path (a folder that is new or empty), with its first checkpoint
        (library_id: its id, a uuid4, when the caller has chosen it: archive names its folder by it)."""
        path = os.path.abspath(os.path.expanduser(path))
        if os.path.exists(os.path.join(path, "archive.json")):
            raise LibraryError(f"There's a library at {path} already")
        os.makedirs(path, exist_ok=True)
        from dulwich.repo import Repo
        if not os.path.isdir(os.path.join(path, ".git")):
            Repo.init(path, default_branch=b"main").close()
        fmt.write_json(os.path.join(path, "archive.json"), fmt.new_library(name, kind, files, library_id))
        fmt.write_json(os.path.join(path, "folders.json"), fmt.empty_folders())
        fmt.write_json(os.path.join(path, "labels.json"), fmt.empty_labels())
        for rel, text in ((".gitattributes", fmt.GITATTRIBUTES), ("README.md", fmt.README)):
            with open(os.path.join(path, rel), "w", encoding="utf-8", newline="\n") as fh:
                fh.write(text)
        lib = cls(path, objects_dir)
        lib._pending.update(["archive.json", "folders.json", "labels.json", ".gitattributes", "README.md"])
        lib.checkpoint("Started the library", by=by)
        return lib

    @classmethod
    def empty(cls, path: str, objects_dir: str | None = None) -> "Library":
        """An empty git repository for a library coming from another computer (the sync fetches its
        checkpoints and integrate() writes its files, archive.json among them)."""
        path = os.path.abspath(os.path.expanduser(path))
        if os.path.exists(os.path.join(path, "archive.json")):
            raise LibraryError(f"There's a library at {path} already")
        os.makedirs(path, exist_ok=True)
        from dulwich.repo import Repo
        if not os.path.isdir(os.path.join(path, ".git")):
            Repo.init(path, default_branch=b"main").close()
        lib = cls.__new__(cls)
        placeholder = os.path.join(path, "archive.json")
        with open(placeholder, "w", encoding="utf-8") as fh:
            fh.write("{}\n")
        try:
            lib.__init__(path, objects_dir)
        finally:
            os.remove(placeholder)
        return lib

    # The lock -------------------------------------------------------------------------------------

    def _lock_path(self) -> str:
        git = os.path.join(self.path, ".git")
        return os.path.join(git, "archive.lock") if os.path.isdir(git) else os.path.join(self.path, ".archive.lock")

    @contextlib.contextmanager
    def lock(self):
        """Hold the library for a write (re-entrant in this process; other programs wait)."""
        with self._thread_lock:
            if self._depth == 0:
                fd = os.open(self._lock_path(), os.O_RDWR | os.O_CREAT, 0o600)
                end = time.monotonic() + LOCK_WAIT
                while not oslock.try_lock(fd):
                    if time.monotonic() > end:
                        os.close(fd)
                        raise LibraryError("The library is busy in another program; try again in a moment")
                    time.sleep(0.02)
                self._fd = fd
            self._depth += 1
            try:
                yield self
            finally:
                self._depth -= 1
                if self._depth == 0 and self._fd is not None:
                    oslock.unlock(self._fd)
                    os.close(self._fd)
                    self._fd = None

    # Files ------------------------------------------------------------------------------------------

    def _abs(self, rel: str) -> str:
        return os.path.join(self.path, *rel.split("/"))

    def _write(self, rel: str, obj) -> None:
        data = fmt.dumps(obj).encode("utf-8")
        _write_bytes(self._abs(rel), data)
        self._pending.add(rel)
        self.changes += 1
        self._written[rel] = data   # (the checkpoint takes these bytes rather than reading the file again)

    def _remove(self, rel: str) -> None:
        self._written.pop(rel, None)
        self.changes += 1
        try:
            os.remove(self._abs(rel))
        except FileNotFoundError:
            pass
        self._pending.add(rel)

    @property
    def meta(self) -> dict:
        return fmt.read_json(self._abs("archive.json"), {})

    @property
    def name(self) -> str:
        return self.meta.get("name", "")

    @property
    def id(self) -> str:
        return self.meta.get("id", "")

    def rename(self, name: str) -> dict:
        with self.lock():
            meta = self.meta
            meta["name"] = str(name).strip() or meta.get("name", "")
            self._write("archive.json", meta)
            return meta

    # References: reading ------------------------------------------------------------------------------

    def ref_ids(self) -> list[str]:
        """Every reference's id, from the files (in the Trash too)."""
        out = []
        root = self._abs("refs")
        try:
            buckets = os.listdir(root)
        except OSError:
            return []
        for b in sorted(buckets):
            try:
                names = os.listdir(os.path.join(root, b))
            except OSError:
                continue
            out.extend(n[:-5] for n in sorted(names) if n.endswith(".json") and fmt.ID_RE.match(n[:-5]))
        return out

    def get(self, ref_id: str) -> dict | None:
        if not isinstance(ref_id, str) or not fmt.ID_RE.match(ref_id):
            return None
        ref = fmt.read_json(self._abs(fmt.ref_path(ref_id)))
        return fmt.normalise_ref(ref) if isinstance(ref, dict) else None

    def refs(self, deleted: bool | None = False) -> list[dict]:
        """The references: deleted=False those not in the Trash, True only the Trash's, None all."""
        out, ids = [], self.ref_ids()
        if len(ids) > 200:   # (read on several threads: opening each file is most of the time)
            from concurrent.futures import ThreadPoolExecutor
            with ThreadPoolExecutor(8) as pool:
                got = list(pool.map(self.get, ids))
        else:
            got = [self.get(rid) for rid in ids]
        for ref in got:
            if ref is None:
                continue
            if deleted is None or bool(ref.get("deleted")) == deleted:
                out.append(ref)
        return out

    def _refs_stamp(self) -> tuple:
        """The refs/ folders' modification times: a file written or removed in one (always through a
        new file moved into place) changes its folder's time, so a change by another program shows."""
        root = self._abs("refs")
        try:
            return tuple(sorted((e.name, e.stat().st_mtime_ns) for e in os.scandir(root) if e.is_dir()))
        except OSError:
            return ()

    def _keys(self, rebuild: bool = False) -> dict:
        """{key or alias: id} (a reference's own key wins over another's alias), read again when another
        program has changed the references since."""
        stamp = self._refs_stamp()
        if self._keymap is None or rebuild or stamp != self._keymap_stamp:
            own, aliases, trashed, trashed_aliases = {}, {}, {}, {}
            for ref in self.refs(deleted=None):
                gone = bool(ref.get("deleted"))
                if ref.get("key"):
                    (trashed if gone else own)[ref["key"]] = ref["id"]
                for a in ref.get("aliases") or []:
                    (trashed_aliases if gone else aliases).setdefault(a, ref["id"])
            # (a reference in the Trash gives its key and aliases up to one outside it that has them:
            # two references merged)
            self._keymap = {**trashed_aliases, **trashed, **aliases, **own}
            self._keymap_at = time.monotonic()
            self._keymap_stamp = stamp
        return self._keymap

    def keys_taken(self) -> set[str]:
        return set(self._keys())

    def by_key(self, key: str) -> dict | None:
        """The reference cited by this key: its key, else one of its aliases (the keys it was cited
        by before: Zotero's, Paperpile's, prose's own)."""
        rid = self._keys().get(key)
        ref = self.get(rid) if rid else None
        if ref is not None and (ref.get("key") == key or key in (ref.get("aliases") or [])):
            return ref
        if time.monotonic() - self._keymap_at > 5:   # (changed by another program since: read again, at most every 5 s)
            rid = self._keys(rebuild=True).get(key)
            return self.get(rid) if rid else None
        return None

    def _forget_keys(self) -> None:
        self._keymap = None

    # References: writing ------------------------------------------------------------------------------

    def _save_ref(self, ref: dict, touch: bool = True) -> dict:
        self._stamp_before = self._refs_stamp() if self._keymap is not None else ()
        if touch:
            ref["modified"] = fmt.now()
        self._write(fmt.ref_path(ref["id"]), ref)
        if self._keymap is not None:
            fresh = self._keymap_stamp == self._stamp_before   # (nobody else wrote in between: still whole)
            if ref.get("deleted"):
                self._keymap.setdefault(ref["key"], ref["id"])
            else:
                self._keymap[ref["key"]] = ref["id"]
            for a in ref.get("aliases") or []:
                holder = self._keymap.setdefault(a, ref["id"])
                if holder != ref["id"] and not ref.get("deleted"):
                    other = self.get(holder)   # (a key held by a reference in the Trash goes to this one: two merged)
                    if other is None or other.get("deleted"):
                        self._keymap[a] = ref["id"]
            self._keymap_stamp = self._refs_stamp() if fresh else ()
        return ref

    def _must(self, ref_id: str) -> dict:
        ref = self.get(ref_id)
        if ref is None:
            raise LibraryError(f"There's no reference {ref_id} in this library")
        return ref

    def add(self, csl: dict, ref_id: str | None = None, by: str = "", key: str | None = None, **fields) -> dict:
        """A new reference: its id, its citation key (keys.make: FamilyYear-xx, unique here) and the
        keys it would have had before (keys.aliases_for: prose's own, and any in origin["keys"])."""
        with self.lock():
            if ref_id and self.get(ref_id) is not None:
                raise LibraryError(f"There's a reference {ref_id} already")
            taken = self.keys_taken()
            ref = fmt.new_ref(csl, ref_id, by=by, **fields)
            ref["key"] = key if key and key not in taken else keymod.make(ref["csl"], taken)
            aliases = list(ref.get("aliases") or [])
            for a in keymod.aliases_for(ref["csl"], ref.get("origin") or {}):
                if a not in aliases and a != ref["key"]:
                    aliases.append(a)
            ref["aliases"] = aliases
            saved = self._save_ref(ref, touch=False)
            self._undismiss_added(saved)
            return saved

    def change(self, ref_id: str, **fields) -> dict:
        """Fields of a reference set (a whole field each: csl, flags, folders…). A new key must be
        free; the old key becomes an alias, so citations with it still resolve."""
        with self.lock():
            ref = self._must(ref_id)
            for k, v in fields.items():
                if k in ("id", "format", "added"):
                    continue
                if k == "key":
                    v = str(v or "").strip()
                    if not keymod.valid(v):
                        raise LibraryError(f"“{v}” can't be a citation key (letters, digits and - _ : . only)")
                    if v == ref["key"]:
                        continue
                    other = self._keys().get(v)
                    if other and other != ref_id:
                        raise LibraryError(f"Another reference already has the key “{v}”")
                    ref["aliases"] = [a for a in ref.get("aliases") or [] if a != v]
                    if ref["key"] and ref["key"] not in ref["aliases"]:
                        ref["aliases"].append(ref["key"])
                    ref["key"] = v
                elif k == "csl":
                    ref["csl"] = fmt.clean_csl(v)
                elif k in ("flags", "related", "health") and isinstance(v, dict):
                    ref[k] = {**ref.get(k, {}), **v}
                else:
                    ref[k] = copy.deepcopy(v)
            self._forget_keys() if "key" in fields else None
            return self._save_ref(ref)

    def change_csl(self, ref_id: str, **changes) -> dict:
        """Some of a reference's details changed (None or "" takes a field out); the rest kept."""
        with self.lock():
            ref = self._must(ref_id)
            csl = dict(ref["csl"])
            for k, v in changes.items():
                if v in (None, "", [], {}):
                    csl.pop(k, None)
                else:
                    csl[k] = v
            ref["csl"] = fmt.clean_csl(csl)
            return self._save_ref(ref)

    def trash(self, ref_id: str) -> dict:
        with self.lock():
            ref = self._must(ref_id)
            if not ref.get("deleted"):
                ref["deleted"] = fmt.now()
                self._save_ref(ref)
            return ref

    def restore(self, ref_id: str) -> dict:
        with self.lock():
            ref = self._must(ref_id)
            if ref.get("deleted"):
                ref["deleted"] = None
                self._save_ref(ref)
            return ref

    def purge(self, ref_id: str) -> bool:
        """A reference's file removed for good (its annotations too); its id is never used again."""
        with self.lock():
            if self.get(ref_id) is None:
                return False
            self._remove(fmt.ref_path(ref_id))
            if os.path.exists(self._abs(fmt.annotations_path(ref_id))):
                self._remove(fmt.annotations_path(ref_id))
            self._forget_keys()
            return True

    def empty_trash(self, older_than_days: float | None = None) -> list[str]:
        """The references in the Trash removed for good (only those there longer than so many days,
        if given: the 30-day sweep). Their ids."""
        import datetime as dt
        gone = []
        with self.lock():
            cutoff = None
            if older_than_days is not None:
                cutoff = dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=older_than_days)
            for ref in self.refs(deleted=True):
                if cutoff is not None:
                    try:
                        when = dt.datetime.strptime(ref["deleted"], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=dt.timezone.utc)
                    except (TypeError, ValueError):
                        continue
                    if when > cutoff:
                        continue
                if self.purge(ref["id"]):
                    gone.append(ref["id"])
        return gone

    # Folders and labels ---------------------------------------------------------------------------------

    def folders(self) -> list[dict]:
        return list(fmt.read_json(self._abs("folders.json"), fmt.empty_folders()).get("folders") or [])

    def _save_folders(self, folders: list[dict]) -> None:
        data = fmt.read_json(self._abs("folders.json"), fmt.empty_folders())
        data["folders"] = folders
        self._write("folders.json", data)

    def _subtree(self, folder_id: str, folders: list[dict] | None = None) -> set[str]:
        folders = self.folders() if folders is None else folders
        out, grow = {folder_id}, True
        while grow:
            grow = False
            for f in folders:
                if f.get("parent") in out and f["id"] not in out:
                    out.add(f["id"])
                    grow = True
        return out

    def add_folder(self, name: str, parent: str | None = None) -> dict:
        with self.lock():
            folders = self.folders()
            if parent is not None and not any(f["id"] == parent for f in folders):
                raise LibraryError("That folder isn't there any more")
            order = max([f.get("order", 0) for f in folders if f.get("parent") == parent] or [-1]) + 1
            folder = {"id": fmt.new_id("folder"), "name": str(name).strip() or "New Folder", "parent": parent, "order": order}
            folders.append(folder)
            self._save_folders(folders)
            return folder

    def change_folder(self, folder_id: str, **fields) -> dict:
        """A folder renamed (name), or moved (parent, order: its place among its new siblings; the
        others renumbered 0, 1, 2…). A folder can't go inside itself."""
        with self.lock():
            folders = self.folders()
            folder = next((f for f in folders if f["id"] == folder_id), None)
            if folder is None:
                raise LibraryError("That folder isn't there any more")
            if "name" in fields:
                folder["name"] = str(fields["name"]).strip() or folder["name"]
            if "parent" in fields or "order" in fields:
                parent = fields.get("parent", folder.get("parent"))
                if parent is not None and (parent in self._subtree(folder_id, folders) or not any(f["id"] == parent for f in folders)):
                    raise LibraryError("A folder can't go inside itself")
                siblings = sorted((f for f in folders if f.get("parent") == parent and f["id"] != folder_id), key=lambda f: f.get("order", 0))
                at = fields.get("order")
                at = len(siblings) if at is None else max(0, min(int(at), len(siblings)))
                siblings.insert(at, folder)
                folder["parent"] = parent
                for i, f in enumerate(siblings):
                    f["order"] = i
            for k, v in fields.items():
                if k not in ("id", "name", "parent", "order"):
                    folder[k] = v
            self._save_folders(folders)
            return folder

    def delete_folder(self, folder_id: str) -> list[str]:
        """A folder and the folders inside it removed; their references stay in the library (taken
        out of those folders). The ids of the references changed."""
        with self.lock():
            folders = self.folders()
            gone = self._subtree(folder_id, folders)
            self._save_folders([f for f in folders if f["id"] not in gone])
            changed = []
            for ref in self.refs(deleted=None):
                if gone & set(ref.get("folders") or []):
                    ref["folders"] = [f for f in ref["folders"] if f not in gone]
                    self._save_ref(ref)
                    changed.append(ref["id"])
            return changed

    def labels(self) -> list[dict]:
        return list(fmt.read_json(self._abs("labels.json"), fmt.empty_labels()).get("labels") or [])

    def _save_labels(self, labels: list[dict]) -> None:
        data = fmt.read_json(self._abs("labels.json"), fmt.empty_labels())
        data["labels"] = labels
        self._write("labels.json", data)

    def add_label(self, name: str, colour: str = "blue") -> dict:
        with self.lock():
            labels = self.labels()
            name = str(name).strip() or "New Label"
            if any(lb["name"].lower() == name.lower() for lb in labels):
                raise LibraryError(f"There's a label “{name}” already")
            label = {"id": fmt.new_id("label"), "name": name, "colour": colour or "blue"}
            labels.append(label)
            self._save_labels(labels)
            return label

    def change_label(self, label_id: str, **fields) -> dict:
        with self.lock():
            labels = self.labels()
            label = next((lb for lb in labels if lb["id"] == label_id), None)
            if label is None:
                raise LibraryError("That label isn't there any more")
            if "name" in fields:
                name = str(fields["name"]).strip()
                if any(lb["name"].lower() == name.lower() and lb["id"] != label_id for lb in labels):
                    raise LibraryError(f"There's a label “{name}” already")
                label["name"] = name or label["name"]
            for k, v in fields.items():
                if k not in ("id", "name"):
                    label[k] = v
            self._save_labels(labels)
            return label

    def delete_label(self, label_id: str) -> list[str]:
        with self.lock():
            self._save_labels([lb for lb in self.labels() if lb["id"] != label_id])
            changed = []
            for ref in self.refs(deleted=None):
                if label_id in (ref.get("labels") or []):
                    ref["labels"] = [x for x in ref["labels"] if x != label_id]
                    self._save_ref(ref)
                    changed.append(ref["id"])
            return changed

    def set_folders(self, ref_id: str, folders: list[str]) -> dict:
        return self.change(ref_id, folders=list(dict.fromkeys(folders)))

    def set_labels(self, ref_id: str, labels: list[str]) -> dict:
        return self.change(ref_id, labels=list(dict.fromkeys(labels)))

    # Papers not to suggest (dismissed.json) ------------------------------------------------------------

    def dismissed(self) -> list[dict]:
        """The papers put away with Do Not Add, newest first."""
        got = fmt.read_json(self._abs("dismissed.json"), fmt.empty_dismissed()) or {}
        items = [d for d in got.get("dismissed") or [] if isinstance(d, dict) and d.get("id")]
        return sorted(items, key=lambda d: (str(d.get("dismissed") or ""), d["id"]), reverse=True)

    def dismissed_keys(self) -> set[str]:
        """Every stable id of every dismissed paper ("doi:…", "openalex:W…", "ref:<library>/<id>", "s2:…")."""
        out: set[str] = set()
        for d in self.dismissed():
            out |= fmt.dismissed_keys(d)
        return out

    def _save_dismissed(self, items: list[dict]) -> None:
        data = fmt.read_json(self._abs("dismissed.json"), fmt.empty_dismissed()) or fmt.empty_dismissed()
        data["format"] = fmt.FORMAT
        data["dismissed"] = sorted(items, key=lambda d: d["id"])
        self._write("dismissed.json", data)

    def dismiss(self, item: dict, by: str = "") -> dict:
        """A suggested paper put away (Do Not Add): kept in dismissed.json by its DOI, OpenAlex id,
        shared-library reference and Semantic Scholar id. Putting away one already there adds any ids
        it lacked."""
        with self.lock():
            entry = fmt.new_dismissed(item, by=by)
            keys = fmt.dismissed_keys(entry)
            items = self.dismissed()
            same = [d for d in items if fmt.dismissed_keys(d) & keys]
            if same:
                keep = same[0]
                for k in fmt.DISMISSED_IDS:
                    if not keep.get(k) and entry.get(k):
                        keep[k] = entry[k]
                items = [d for d in items if d is keep or d not in same]
                entry = keep
            else:
                items.append(entry)
            self._save_dismissed(items)
            return entry

    def undismiss(self, ids: list[str]) -> list[dict]:
        """Dismissed papers brought back (suggested again). The entries taken out."""
        want = set(ids or [])
        with self.lock():
            items = self.dismissed()
            gone = [d for d in items if d["id"] in want]
            if gone:
                self._save_dismissed([d for d in items if d["id"] not in want])
            return gone

    def undismiss_matching(self, item: dict) -> list[dict]:
        """Any dismissed entry naming this paper (a suggestion, or {"doi", "openalex", "ref", "s2"}) taken out."""
        keys = fmt.dismissed_keys(item)
        if not keys or not os.path.exists(self._abs("dismissed.json")):
            return []
        with self.lock():
            return self.undismiss([d["id"] for d in self.dismissed() if fmt.dismissed_keys(d) & keys])

    def _undismiss_added(self, ref: dict) -> None:
        """A paper added to the library by any route is no longer put away (matched by its DOI)."""
        doi = fmt.norm_doi((ref.get("csl") or {}).get("DOI"))
        if doi:
            self.undismiss_matching({"doi": doi})

    # Notes -------------------------------------------------------------------------------------------

    def add_note(self, ref_id: str, text: str, by: str = "") -> dict:
        with self.lock():
            ref = self._must(ref_id)
            note = fmt.new_note(text, by)
            ref["notes"] = list(ref.get("notes") or []) + [note]
            self._save_ref(ref)
            return note

    def change_note(self, ref_id: str, note_id: str, text: str) -> dict:
        with self.lock():
            ref = self._must(ref_id)
            note = next((n for n in ref.get("notes") or [] if n.get("id") == note_id), None)
            if note is None:
                raise LibraryError("That note isn't there any more")
            note["text"] = text
            note["modified"] = fmt.now()
            self._save_ref(ref)
            return note

    def delete_note(self, ref_id: str, note_id: str) -> dict:
        with self.lock():
            ref = self._must(ref_id)
            ref["notes"] = [n for n in ref.get("notes") or [] if n.get("id") != note_id]
            return self._save_ref(ref)

    # Attached files ---------------------------------------------------------------------------------

    @staticmethod
    def sha256_of(path: str) -> tuple[str, int]:
        h, size = hashlib.sha256(), 0
        with open(path, "rb") as fh:
            for chunk in iter(lambda: fh.read(1 << 20), b""):
                h.update(chunk)
                size += len(chunk)
        return h.hexdigest(), size

    def shares_file(self, share: str = "auto") -> bool:
        """Whether a file attached here goes to the library's online copy, so its pointer is kept in
        the library: always in a personal library; in a shared one unless the library shares details
        only (archive.json "share_files": false) or the file says "no" ("yes" overrides the library's
        switch). GitHub refuses a library holding a pointer to a file it wasn't sent (its GH008), so a
        file kept back has no pointer: its attachment entry is there, its bytes stay on this device."""
        meta = self.meta
        if meta.get("kind", "personal") != "shared" or share == "yes":
            return True
        return share != "no" and meta.get("share_files", True) is not False

    def keep_file(self, file_path: str, ext: str | None = None, pointer: bool = True) -> tuple[str, int, str]:
        """A file's bytes kept on this device under their SHA-256 (once, however often attached),
        and (pointer) its pointer in the library: (sha256, size, the library path)."""
        sha, size = self.sha256_of(file_path)
        dest = os.path.join(self.objects_dir, sha)
        if not os.path.exists(dest):
            os.makedirs(self.objects_dir, exist_ok=True)
            tmp = f"{dest}.{os.getpid()}.tmp"
            shutil.copyfile(file_path, tmp)
            os.replace(tmp, dest)
        ext = (ext or os.path.splitext(file_path)[1] or ".bin").lstrip(".").lower()
        rel = fmt.file_path(sha, ext)
        if pointer and self.meta.get("files", "lfs") != "branch" and not os.path.exists(self._abs(rel)):
            os.makedirs(os.path.dirname(self._abs(rel)), exist_ok=True)
            with open(self._abs(rel), "w", encoding="utf-8", newline="\n") as fh:
                fh.write(fmt.lfs_pointer(sha, size))
            self._pending.add(rel)
        return sha, size, rel

    def attach(self, ref_id: str, file_path: str, **fields) -> dict:
        """A file attached to a reference (stored by its SHA-256): the attachment's entry. The same
        file attached to it again isn't added twice."""
        with self.lock():
            ref = self._must(ref_id)
            name = fields.pop("name", None) or os.path.basename(file_path)
            mime = fields.pop("mime", None) or mimetypes.guess_type(name)[0] or "application/octet-stream"
            sha, size, _ = self.keep_file(file_path, os.path.splitext(name)[1], pointer=self.shares_file(fields.get("share", "auto")))
            have = next((a for a in ref.get("attachments") or [] if a.get("sha256") == sha), None)
            if have is not None:
                return have
            role = fields.pop("role", None) or ("main" if mime == "application/pdf" and not any(
                a.get("role") == "main" for a in ref.get("attachments") or []) else "supplement" if mime == "application/pdf" else "other")
            att = fmt.new_attachment(name, sha, size, mime=mime, role=role, **fields)
            ref["attachments"] = list(ref.get("attachments") or []) + [att]
            self._save_ref(ref)
            return att

    def attach_known(self, ref_id: str, sha256: str, size: int, name: str, **fields) -> dict:
        """A file attached by its SHA-256 and size alone, its bytes not on this device: one a browser
        extension sent straight to the library's online copy (inbox/, archive not running). Its LFS
        pointer is written (the bytes come when it is first opened, as for any file synced from
        another device); the same file isn't attached to a reference twice."""
        if not fmt.SHA_RE.match(str(sha256 or "")):
            raise LibraryError("That isn't a file's SHA-256")
        with self.lock():
            ref = self._must(ref_id)
            have = next((a for a in ref.get("attachments") or [] if a.get("sha256") == sha256), None)
            if have is not None:
                return have
            mime = fields.pop("mime", None) or mimetypes.guess_type(name)[0] or "application/octet-stream"
            rel = fmt.file_path(sha256, os.path.splitext(name)[1] or ".bin")
            # (no pointer for a file this library keeps back, as attach(): a shared library set to
            # share details only, or a file marked share "no")
            if (self.meta.get("files", "lfs") != "branch" and self.shares_file(fields.get("share", "auto"))
                    and not os.path.exists(self._abs(rel))):
                os.makedirs(os.path.dirname(self._abs(rel)), exist_ok=True)
                with open(self._abs(rel), "w", encoding="utf-8", newline="\n") as fh:
                    fh.write(fmt.lfs_pointer(sha256, int(size)))
                self._pending.add(rel)
            role = fields.pop("role", None) or ("main" if mime == "application/pdf" and not any(
                a.get("role") == "main" for a in ref.get("attachments") or []) else "supplement" if mime == "application/pdf" else "other")
            att = fmt.new_attachment(name, sha256, int(size), mime=mime, role=role, **fields)
            ref["attachments"] = list(ref.get("attachments") or []) + [att]
            self._save_ref(ref)
            return att

    def detach(self, ref_id: str, attachment_id: str) -> dict:
        """An attachment taken off a reference (its bytes stay on this device: undo brings it back)."""
        with self.lock():
            ref = self._must(ref_id)
            ref["attachments"] = [a for a in ref.get("attachments") or [] if a.get("id") != attachment_id]
            return self._save_ref(ref)

    def file(self, sha256: str) -> str | None:
        """Where an attached file's bytes are on this device, or None (not here: the sync fetches it)."""
        if not fmt.SHA_RE.match(str(sha256 or "")):
            return None
        p = os.path.join(self.objects_dir, sha256)
        return p if os.path.isfile(p) else None

    # Annotations and the inbox ---------------------------------------------------------------------------

    def annotations(self, ref_id: str) -> dict:
        return fmt.read_json(self._abs(fmt.annotations_path(ref_id)), fmt.empty_annotations())

    def write_annotations(self, ref_id: str, data: dict) -> dict:
        with self.lock():
            data = {**fmt.empty_annotations(), **(data or {})}
            if data.get("annotations"):
                self._write(fmt.annotations_path(ref_id), data)
            elif os.path.exists(self._abs(fmt.annotations_path(ref_id))):
                self._remove(fmt.annotations_path(ref_id))
            return data

    def inbox(self) -> list[dict]:
        root = self._abs("inbox")
        out = []
        for n in sorted(os.listdir(root)) if os.path.isdir(root) else []:
            if n.endswith(".json"):
                item = fmt.read_json(os.path.join(root, n))
                if isinstance(item, dict):
                    out.append(item)
        return out

    def put_inbox(self, item: dict) -> dict:
        """A paper waiting to be looked up (inbox/<id>.json), as a browser extension writes one
        (archive keeps one there too when it can't look a paper up yet)."""
        errs = fmt.validate_inbox(item)
        if errs:
            raise LibraryError(f"That isn't an inbox item ({', '.join(errs)})")
        with self.lock():
            self._write(fmt.inbox_path(item["id"]), item)
            return item

    def remove_inbox(self, ref_id: str) -> None:
        with self.lock():
            self._remove(fmt.inbox_path(ref_id))

    # Checkpoints ------------------------------------------------------------------------------------------

    def _repo(self):
        from dulwich.repo import Repo
        return Repo(self.path)

    def pending(self) -> list[str]:
        """The library paths changed since the last checkpoint (by this object)."""
        return sorted(self._pending)

    def head(self) -> str | None:
        repo = self._repo()
        try:
            return repo.refs[MAIN].decode() if MAIN in repo.refs else None
        finally:
            repo.close()

    def _scan(self, repo, head) -> set[str]:
        """Every path that differs between the working folder and the last checkpoint (files made or
        changed by something other than this object: another program, a person)."""
        from dulwich.objects import Blob
        known = {}
        if head is not None:
            for entry in _walk(repo.object_store, repo[head].tree):
                known[entry[0]] = entry[1]
        here = {}
        for folder, dirs, names in os.walk(self.path):
            rel_dir = os.path.relpath(folder, self.path).replace(os.sep, "/")
            dirs[:] = [d for d in dirs if not (rel_dir == "." and d == ".git")]
            for n in names:
                if n.endswith(".tmp") or n in (".DS_Store", ".archive.lock", "claude-commands.log"):
                    continue
                rel = n if rel_dir == "." else f"{rel_dir}/{n}"
                with open(os.path.join(folder, n), "rb") as fh:
                    here[rel] = Blob.from_string(fh.read()).id
        return {p for p in set(known) | set(here) if known.get(p) != here.get(p)}

    def checkpoint(self, message: str, by: str = "", scan: bool = False, paths=None) -> str | None:
        """One local checkpoint (a git commit) of what changed since the last: message in plain
        words ("Added Stamler 2015"). scan: look over every file rather than only those changed
        through this object. None when nothing changed."""
        with self.lock():
            repo = self._repo()
            try:
                head = repo.refs[MAIN] if MAIN in repo.refs else None
                changed = set(self._pending) | set(paths or [])
                if scan:
                    changed |= self._scan(repo, head)
                if not changed:
                    return None
                known = {p: self._written[p] for p in changed if p in self._written}
                sha = _commit(repo, head, self.path, sorted(changed), message, by, known)
                self._pending.difference_update(changed)
                for p in changed:
                    self._written.pop(p, None)
                return sha.decode() if sha else None
            finally:
                repo.close()

    def discard(self, paths=None) -> list[str]:
        """Changes not yet in a checkpoint taken back: each path (default: every one changed through
        this object since the last checkpoint) put back as the last checkpoint has it, or removed
        when it isn't there. A long change stopped half way (an import cancelled, or one that
        failed) leaves the library as it was. The paths put back."""
        with self.lock():
            rels = sorted(set(self._pending) if paths is None else set(paths))
            if not rels:
                return []
            repo = self._repo()
            try:
                head = repo.refs[MAIN] if MAIN in repo.refs else None
                for rel in rels:
                    was = self._version(repo, head, rel)
                    if was is None:
                        with contextlib.suppress(FileNotFoundError):
                            os.remove(self._abs(rel))
                    elif _read_bytes(self._abs(rel)) != was:
                        _write_bytes(self._abs(rel), was)
                    self._pending.discard(rel)
                    self._written.pop(rel, None)
            finally:
                repo.close()
            self.changes += 1
            self._forget_keys()
            return rels

    def history(self, limit: int = 200) -> list[dict]:
        """The checkpoints, newest first: [{"id", "message", "time", "by", "refs" (the references it
        changed), "paths"}]."""
        repo = self._repo()
        out = []
        try:
            if MAIN not in repo.refs:
                return []
            sha = repo.refs[MAIN]
            while sha is not None and len(out) < limit:
                c = repo[sha]
                parent = c.parents[0] if c.parents else None
                paths = _changed_paths(repo, repo[parent].tree if parent else None, c.tree)
                out.append({"id": sha.decode(), "message": c.message.decode("utf-8", "replace").strip(),
                            "time": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(c.commit_time)),
                            "by": c.author.decode("utf-8", "replace").split(" <")[0],
                            "refs": sorted({r for r in (fmt.ref_id_of(p) for p in paths) if r}), "paths": paths})
                sha = parent
        finally:
            repo.close()
        return out

    def _version(self, repo, commit, rel: str) -> bytes | None:
        """A file as a checkpoint has it (None: not there)."""
        if commit is None:
            return None
        obj = repo[repo[commit if isinstance(commit, bytes) else commit.encode()].tree]
        for part in rel.split("/"):
            if obj.type_name != b"tree":
                return None
            try:
                _mode, sha = obj[part.encode("utf-8")]
            except KeyError:
                return None
            obj = repo[sha]
        return obj.data if obj.type_name == b"blob" else None

    def revert(self, commit: str, message: str | None = None, by: str = "") -> dict:
        """A checkpoint's changes taken back (undo), as a new checkpoint. A file changed again since
        is merged (merge.py), so later changes to other fields stay. {"checkpoint", "refs", "paths"}."""
        from . import merge
        with self.lock():
            repo = self._repo()
            try:
                c = repo[commit.encode() if isinstance(commit, str) else commit]
                parent = c.parents[0] if c.parents else None
                paths = _changed_paths(repo, repo[parent].tree if parent else None, c.tree)
                for rel in paths:
                    was = self._version(repo, parent, rel)          # before the checkpoint
                    made = self._version(repo, c.id, rel)           # as the checkpoint left it
                    now = _read_bytes(self._abs(rel))
                    if now == made or rel.startswith("files/") or not rel.endswith(".json"):
                        target = was
                    else:   # changed since: the checkpoint's own changes taken back, later ones kept
                        target = _merge_bytes(rel, made, now, was, merge)
                    if target is None:
                        if os.path.exists(self._abs(rel)):
                            self._remove(rel)
                    else:
                        os.makedirs(os.path.dirname(self._abs(rel)), exist_ok=True)
                        _write_bytes(self._abs(rel), target)
                        self._pending.add(rel)
            finally:
                repo.close()
            self._forget_keys()
            msg = message or f"Undid: {c.message.decode('utf-8', 'replace').strip()}"
            sha = self.checkpoint(msg, by=by, paths=paths)
            return {"checkpoint": sha, "paths": paths, "refs": sorted({r for r in (fmt.ref_id_of(p) for p in paths) if r})}

    def restore_to(self, commit: str, message: str | None = None, by: str = "") -> dict:
        """The library put back as it was at a checkpoint, as a new checkpoint (nothing in between is
        lost: it stays in the history)."""
        with self.lock():
            repo = self._repo()
            try:
                target = repo[commit.encode()]
                head = repo.refs[MAIN]
                paths = _changed_paths(repo, target.tree, repo[head].tree)
                for rel in paths:
                    data = self._version(repo, target.id, rel)
                    if data is None:
                        self._remove(rel)
                    else:
                        _write_bytes(self._abs(rel), data)
                        self._pending.add(rel)
                when = time.strftime("%d %b %Y, %H:%M", time.localtime(target.commit_time))
            finally:
                repo.close()
            self._forget_keys()
            sha = self.checkpoint(message or f"Went back to {when}", by=by, paths=paths)
            return {"checkpoint": sha, "paths": paths, "refs": sorted({r for r in (fmt.ref_id_of(p) for p in paths) if r})}

    # Another device's checkpoints (the sync) ------------------------------------------------------------------

    def _outside_changes(self, repo, head, paths) -> list[str]:
        """Of these paths, those whose file in the folder differs from the last checkpoint (changed by
        another program and not yet kept)."""
        out = []
        for rel in paths:
            if _read_bytes(self._abs(rel)) != self._version(repo, head, rel):
                out.append(rel)
        return out

    def integrate(self, theirs: str, message: str = "Brought in changes from another device", by: str = "") -> dict:
        """Another device's checkpoints (a commit the sync has fetched into this repository) brought
        into the library: taken as they are when nothing changed here since (how "forward"), else
        merged file by file against the checkpoint both started from (merge.merge_file) and kept as a
        checkpoint with both as parents (how "merged"); "same" / "ahead" when there's nothing to bring
        in. Changes another program made to a file it touches are kept first as their own checkpoint.
        Never asks anything and never leaves a file half merged. {"how", "checkpoint", "paths",
        "refs", "conflicts": [{"ref", "field", ...}]}."""
        from dulwich.graph import find_merge_base

        from . import merge
        theirs_b = theirs.encode() if isinstance(theirs, str) else theirs
        with self.lock():
            if self._pending:
                self.checkpoint("Changes not yet kept", by=by)
            for _ in range(3):
                repo = self._repo()
                try:
                    head = repo.refs[MAIN] if MAIN in repo.refs else None
                    out = {"how": "same", "checkpoint": None, "paths": [], "refs": [], "conflicts": []}
                    if head == theirs_b:
                        return out
                    bases = find_merge_base(repo, [head, theirs_b]) if head is not None else []
                    base = bases[0] if bases else None
                    if base == theirs_b:
                        out["how"] = "ahead"
                        return out
                    touched = _changed_paths(repo, repo[base].tree if base else None, repo[theirs_b].tree)
                    outside = self._outside_changes(repo, head, touched) if head is not None else []
                finally:
                    repo.close()
                if outside:   # (kept first, then looked at again: head has moved)
                    self.checkpoint("Changes made outside archive", by=by, paths=outside)
                    continue
                break
            repo = self._repo()
            try:
                if head is None or base == head:   # nothing changed here since: taken as it is
                    paths = _changed_paths(repo, repo[head].tree if head else None, repo[theirs_b].tree)
                    blobs = {}
                    for rel in paths:
                        data = self._version(repo, theirs_b, rel)
                        if data is None:
                            if os.path.exists(self._abs(rel)):
                                os.remove(self._abs(rel))
                            blobs[rel] = None
                        else:
                            _write_bytes(self._abs(rel), data)
                            blobs[rel] = (_blob_id(data), 0o100644)
                    if head is None:
                        repo.refs.set_symbolic_ref(b"HEAD", MAIN)
                        ok = repo.refs.add_if_new(MAIN, theirs_b)
                    else:
                        ok = repo.refs.set_if_equals(MAIN, head, theirs_b)
                    if not ok:
                        raise LibraryError("The library's checkpoints changed under it; try again")
                    _update_index(repo, self.path, blobs)
                    out.update(how="forward", checkpoint=theirs_b.decode(), paths=paths)
                else:
                    written = []
                    for rel in touched:
                        b, o, t = (self._version(repo, base, rel), self._version(repo, head, rel),
                                   self._version(repo, theirs_b, rel))
                        merged, conflicts = merge.merge_file(rel, b, o, t)
                        rid = fmt.ref_id_of(rel)
                        out["conflicts"] += [{**c, "ref": rid} for c in conflicts]
                        if merged != o:
                            if merged is None:
                                if os.path.exists(self._abs(rel)):
                                    os.remove(self._abs(rel))
                            else:
                                _write_bytes(self._abs(rel), merged)
                            written.append(rel)
                    sha = _commit(repo, head, self.path, sorted(written), message, by, extra_parents=(theirs_b,))
                    out.update(how="merged", checkpoint=sha.decode() if sha else None, paths=sorted(written))
            finally:
                repo.close()
            self._forget_keys()
            self.changes += 1
            out["refs"] = sorted({r for r in (fmt.ref_id_of(p) for p in out["paths"]) if r})
            return out


# Checkpoints, made with dulwich's objects -----------------------------------------------------------------

def _read_bytes(path: str) -> bytes | None:
    try:
        with open(path, "rb") as fh:
            return fh.read()
    except OSError:
        return None


def _write_bytes(path: str, data: bytes) -> None:
    """A library file written beside itself, then moved into place: on Windows the move is tried again
    for a moment while someone has the file open (the window reading the reference just then, a virus
    scanner), which Windows otherwise refuses with "Access is denied" and the change was lost."""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = f"{path}.{os.getpid()}.{threading.get_ident()}.tmp"
    try:
        with open(tmp, "wb") as fh:
            fh.write(data)
        kept.replace(tmp, path)
    except BaseException:
        with contextlib.suppress(OSError):
            os.remove(tmp)
        raise


def _merge_bytes(rel: str, base: bytes | None, ours: bytes | None, theirs: bytes | None, merge) -> bytes | None:
    """A library file merged three ways (base: the checkpoint's; ours: now; theirs: before it)."""
    load = (lambda b: json.loads(b.decode("utf-8")) if b else None)
    try:
        b, o, t = load(base), load(ours), load(theirs)
    except ValueError:
        return theirs
    if rel.startswith("refs/"):
        merged, _ = merge.merge_ref(b, o, t)
    elif rel == "folders.json":
        merged = merge.merge_folders(b, o, t)
    elif rel == "labels.json":
        merged = merge.merge_labels(b, o, t)
    elif rel == "dismissed.json":
        merged = merge.merge_dismissed(b, o, t)
    elif rel.startswith("annotations/"):
        merged = merge.merge_annotations(b, o, t)
    else:
        merged = t
    return None if merged is None else fmt.dumps(merged).encode("utf-8")


def _blob_id(data: bytes) -> bytes:
    from dulwich.objects import Blob
    return Blob.from_string(data).id


def _update_index(repo, root: str, blobs: dict) -> None:
    """git's index brought up to date for these paths ({path: (blob id, mode) or None: removed})."""
    from dulwich.index import index_entry_from_stat
    try:
        index = repo.open_index()
        for rel, val in blobs.items():
            key = rel.encode("utf-8")
            if val is None:
                if key in index:
                    del index[key]
            else:
                index[key] = index_entry_from_stat(os.lstat(os.path.join(root, *rel.split("/"))), val[0], val[1])
        index.write()
    except Exception as exc:   # noqa: BLE001 (git's index is only a convenience here)
        import sys
        print(f"The library's git index wasn't brought up to date: {exc}", file=sys.stderr, flush=True)


def _walk(store, tree_id, prefix: str = ""):
    """(path, blob id, mode) of every file in a tree."""
    for item in store[tree_id].items():
        name = item.path.decode("utf-8")
        path = f"{prefix}{name}"
        if stat.S_ISDIR(item.mode):
            yield from _walk(store, item.sha, path + "/")
        else:
            yield path, item.sha, item.mode


def _changed_paths(repo, old_tree, new_tree) -> list[str]:
    from dulwich.diff_tree import tree_changes
    out = set()
    for ch in tree_changes(repo.object_store, old_tree, new_tree):
        for side in (ch.old, ch.new):
            if side is not None and side.path is not None:
                out.add(side.path.decode("utf-8"))
    return sorted(out)


def _commit(repo, head, root: str, paths: list[str], message: str, by: str, known: dict | None = None,
            extra_parents: tuple = ()) -> bytes | None:
    """A commit of these paths as they are in the working folder (missing: removed), on top of head;
    the index brought up to date for them. None when the tree is the same (unless extra_parents:
    a merge of another device's checkpoint, made even when the tree didn't change)."""
    from dulwich.index import index_entry_from_stat
    from dulwich.objects import Blob, Commit, Tree

    store = repo.object_store
    new_objects: list = []
    blobs: dict[str, tuple] = {}       # path -> (blob id, mode) or None
    known = known or {}
    many = len(paths) > 50   # (a big import: everything into one pack, without asking what's there already)
    for rel in paths:
        full = os.path.join(root, *rel.split("/"))
        data = known.get(rel) if os.path.exists(full) else None
        if data is None:
            data = _read_bytes(full)
        if data is None:
            blobs[rel] = None
            continue
        b = Blob.from_string(data)
        if many or b.id not in store:
            new_objects.append(b)
        blobs[rel] = (b.id, 0o100644)

    def build(tree_id, changes: dict) -> bytes | None:
        tree = Tree()
        if tree_id is not None:
            for item in store[tree_id].items():
                tree.add(item.path, item.mode, item.sha)
        sub: dict[str, dict] = {}
        for rel, val in changes.items():
            first, _, rest = rel.partition("/")
            if rest:
                sub.setdefault(first, {})[rest] = val
            else:
                key = first.encode("utf-8")
                if val is None:
                    if key in tree:
                        del tree[key]
                else:
                    tree.add(key, val[1], val[0])
        for name, ch in sub.items():
            key = name.encode("utf-8")
            old = tree[key][1] if key in tree and stat.S_ISDIR(tree[key][0]) else None
            new = build(old, ch)
            if new is None:
                if key in tree:
                    del tree[key]
            else:
                tree.add(key, stat.S_IFDIR, new)
        if not tree.items():
            return None
        if many or tree.id not in store:
            new_objects.append(tree)
        return tree.id

    old_root = repo[head].tree if head is not None else None
    new_root = build(old_root, blobs)
    if new_root is None:
        empty = Tree()
        new_objects.append(empty)
        new_root = empty.id
    if new_root == old_root and not extra_parents:
        return None
    who = f"{by or 'archive'} <archive@localhost>".encode("utf-8")
    c = Commit()
    c.tree = new_root
    c.parents = ([head] if head is not None else []) + list(extra_parents)
    c.author = c.committer = who
    c.commit_time = c.author_time = int(time.time())
    c.commit_timezone = c.author_timezone = 0
    c.encoding = b"UTF-8"
    c.message = (message.strip() + "\n").encode("utf-8")
    new_objects.append(c)
    if len(new_objects) > 50:
        store.add_objects([(o, None) for o in new_objects])   # (one pack: a big import)
    else:
        for o in new_objects:
            store.add_object(o)
    if head is None:
        repo.refs.set_symbolic_ref(b"HEAD", MAIN)
        repo.refs.add_if_new(MAIN, c.id)
    elif not repo.refs.set_if_equals(MAIN, head, c.id):
        raise LibraryError("The library's checkpoints changed under it; try again")
    # (git's index, for the paths changed, so the folder reads as a clean git working copy)
    try:
        index = repo.open_index()
        for rel, val in blobs.items():
            key = rel.encode("utf-8")
            if val is None:
                if key in index:
                    del index[key]
            else:
                index[key] = index_entry_from_stat(os.lstat(os.path.join(root, *rel.split("/"))), val[0], val[1])
        index.write()
    except Exception as exc:   # noqa: BLE001 (the commit stands; git's index is only a convenience here)
        import sys
        print(f"The library's git index wasn't brought up to date: {exc}", file=sys.stderr, flush=True)
    return c.id
