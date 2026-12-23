"""A library on disk (format.py's layout): reading it, changing it, and its checkpoints.

    lib = Library.create(path, "My Library", by="Ada Okafor")   # a new one (a git repository too)
    lib = Library(path)                                             # an existing one
    ref = lib.add({"title": "...", "author": [...]}, origin={"via": "identifier"})
    lib.change(ref["id"], flags={"starred": True})
    lib.checkpoint("Added Smith 2015")                            # one local checkpoint (a git commit)
    lib.revert(commit)                                              # a checkpoint's changes taken back (undo)

Every write takes the library's lock (labapp.oslock on a file in .git, and a lock in this process),
so archive and prose can both be running. Reading needs no lock: each file is replaced whole
(format.write_json), never written in place.

Checkpoints are made here with dulwich's objects directly (a tree made from the last checkpoint's
and the files changed since), not through git's index, which dulwich makes slowly for a library of
20,000 references; the index is brought up to date for the files changed, so the folder is also a
correct git working copy. Attached files' bytes are kept outside the repository (objects/<sha256>
beside it, archive's settings layout; or .git/archive/objects for a library folder elsewhere); the
repository holds Git LFS's small pointer for each (unless archive.json says "files": "branch": then
no pointer is written, for a library whose files are kept on a branch of their own where Git LFS
can't be used).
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
from ..i18n import _
from . import format as fmt
from . import keys as keymod

MAIN = b"refs/heads/main"
LOCK_WAIT = 15.0   # seconds a write waits for another program's write to finish


class LibraryError(Exception):
    """Why a library can't be read or changed, in words for the person."""


class Library:
    # An app's own rules for every reference it writes: functions fn(before, ref), run on the reference
    # about to be written (ref, which fn may change in place; before: its file as it is, None for a new
    # one) by _save_ref, the one place a reference's file is written (add, change, change_csl, the Trash,
    # folders and labels, preprints' link and fold, a sync's merge…), inside that same write. So a rule
    # holds on every write whoever makes it, and no write can leave a reference disagreeing with itself.
    # Set once per program for every library (archive: a record of how a DOI came, kept in both its
    # places; its doifound.both_places, cross-app re-check 6 of 22 Dec 2026). None by default.
    on_write: tuple = ()

    def __init__(self, path: str, objects_dir: str | None = None):
        self.path = os.path.abspath(os.path.expanduser(path))
        if not os.path.isfile(os.path.join(self.path, "archive.json")):
            raise LibraryError(_("There's no archive library at {path}", path=self.path))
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
        self._meta_cache: tuple = ((), {})
        self._notes: dict | None = None      # (format 2's note files: notes._state)
        self._notes_checked = 0.0
        self._touched_refs: set[str] = set()   # (references whose notes changed since the last checkpoint)

    def __repr__(self) -> str:
        return f"Library({self.path!r})"

    # Making one ---------------------------------------------------------------------------------

    @classmethod
    def create(cls, path: str, name: str, kind: str = "personal", by: str = "", files: str | None = "lfs",
               objects_dir: str | None = None, library_id: str | None = None, version: int = fmt.FORMAT) -> "Library":
        """A new, empty library at path (a folder that is new or empty), with its first checkpoint
        (library_id: its id, a uuid4, when the caller has chosen it: archive names its folder by it;
        version: the format to write it in, fmt.FORMAT but for tests of the upgrade)."""
        path = os.path.abspath(os.path.expanduser(path))
        if os.path.exists(os.path.join(path, "archive.json")):
            raise LibraryError(_("There's a library at {path} already", path=path))
        os.makedirs(path, exist_ok=True)
        from dulwich.repo import Repo
        if not os.path.isdir(os.path.join(path, ".git")):
            Repo.init(path, default_branch=b"main").close()
        fmt.write_json(os.path.join(path, "archive.json"), fmt.new_library(name, kind, files, library_id, version=version))
        fmt.write_json(os.path.join(path, "folders.json"), fmt.empty_folders(version))
        fmt.write_json(os.path.join(path, "labels.json"), fmt.empty_labels(version))
        for rel, text in ((".gitattributes", fmt.GITATTRIBUTES), ("README.md", fmt.README)):
            with open(os.path.join(path, rel), "w", encoding="utf-8", newline="\n") as fh:
                fh.write(text)
        lib = cls(path, objects_dir)
        lib._pending.update(["archive.json", "folders.json", "labels.json", ".gitattributes", "README.md"])
        lib.checkpoint("Started the library", by=by)   # i18n-ignore (history: a record)
        return lib

    @classmethod
    def empty(cls, path: str, objects_dir: str | None = None) -> "Library":
        """An empty git repository for a library coming from another computer (the sync fetches its
        checkpoints and integrate() writes its files, archive.json among them)."""
        path = os.path.abspath(os.path.expanduser(path))
        if os.path.exists(os.path.join(path, "archive.json")):
            raise LibraryError(_("There's a library at {path} already", path=path))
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
            kept.remove(placeholder)
        return lib

    # The lock -------------------------------------------------------------------------------------

    def _lock_path(self) -> str:
        git = os.path.join(self.path, ".git")
        return os.path.join(git, "archive.lock") if os.path.isdir(git) else os.path.join(self.path, ".archive.lock")

    @contextlib.contextmanager
    def lock(self):
        """Hold the library for a write (re-entrant in this process; other programs wait). A library
        written by a newer version of archive can't be changed here (LibraryError: fmt.NEWER, or
        fmt.READ_ONLY when this version may still read it)."""
        with self._thread_lock:
            if self._depth == 0:
                self.must_write()
                fd = os.open(self._lock_path(), os.O_RDWR | os.O_CREAT, 0o600)
                end = time.monotonic() + LOCK_WAIT
                while not oslock.try_lock(fd):
                    if time.monotonic() > end:
                        os.close(fd)
                        raise LibraryError(_("The library is busy in another program; try again in a moment"))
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
        kept.remove(self._abs(rel))   # (on Windows, tried again while someone has the file open)
        self._pending.add(rel)

    @property
    def meta(self) -> dict:
        """archive.json (read again when the file has changed)."""
        p = self._abs("archive.json")
        try:
            st = os.stat(p)
            stamp = (st.st_mtime_ns, st.st_size, st.st_ino)
        except OSError:
            stamp = ()
        if not stamp or stamp != self._meta_cache[0]:
            got = fmt.read_json(p, {})
            got = got if isinstance(got, dict) else {}
            self._meta_cache = (stamp, got)
            return copy.deepcopy(got)
        return copy.deepcopy(self._meta_cache[1])

    @property
    def version(self) -> int:
        """The format the library is written in (1 or 2; more: a newer archive's)."""
        self.meta   # (brings the cache up to date)
        return fmt.format_of(self._meta_cache[1])

    def access(self) -> str:
        """"write", "read-only" (a newer archive's library this version may read) or "refused"
        (fmt.access)."""
        self.meta
        return fmt.access(self._meta_cache[1])

    def must_write(self) -> None:
        """LibraryError unless this version may change the library."""
        got = self.access()
        if got != "write":
            raise LibraryError(_(fmt.NEWER) if got == "refused" else _(fmt.READ_ONLY))

    def _need_format2(self) -> None:
        if self.version < 2:
            raise LibraryError(_("This library needs to be updated for this version of archive first (open it in archive)"))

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

    def get(self, ref_id: str, notes: bool = True) -> dict | None:
        """A reference, with every field (format.normalise_ref). Its "notes" are a read-only view: in
        format 2 its note files (notes/: those on it and not deleted, oldest first, each with its body
        as "text" too, as format 1 had it) and any an older copy left inside the file; in format 1
        those inside the file. notes=False: the file as it is (what the index reads)."""
        if not isinstance(ref_id, str) or not fmt.ID_RE.match(ref_id):
            return None
        ref = fmt.read_json(self._abs(fmt.ref_path(ref_id)))
        if not isinstance(ref, dict):
            return None
        ref = fmt.normalise_ref(ref)
        if notes and self.version >= 2:
            ref["notes"] = self._notes_view(ref_id, ref.get("notes"))
        return ref

    def _notes_view(self, ref_id: str, inside=None, state: dict | None = None) -> list[dict]:
        state = state or self._notes_state()
        out = [fmt.note_view(state["notes"][i]) for i in state["by_ref"].get(ref_id, ()) if not state["notes"][i].get("deleted")]
        have = {n["id"] for n in out}
        for n in inside or []:   # (left inside the file by an older copy: shown until they are folded in)
            if isinstance(n, dict) and n.get("id") not in have:
                out.append({**n, "text": str(n.get("text", n.get("body")) or "")})
        return sorted(out, key=lambda n: (str(n.get("created") or ""), str(n.get("id") or "")))

    def refs(self, deleted: bool | None = False) -> list[dict]:
        """The references: deleted=False those not in the Trash, True only the Trash's, None all."""
        out, ids = [], self.ref_ids()
        if self.version >= 2:
            state = self._notes_state()
            one = lambda rid: self._with_notes(self.get(rid, notes=False), state)   # noqa: E731
        else:
            one = self.get
        if len(ids) > 200:   # (read on several threads: opening each file is most of the time)
            from concurrent.futures import ThreadPoolExecutor
            with ThreadPoolExecutor(8) as pool:
                got = list(pool.map(one, ids))
        else:
            got = [one(rid) for rid in ids]
        for ref in got:
            if ref is None:
                continue
            if deleted is None or bool(ref.get("deleted")) == deleted:
                out.append(ref)
        return out

    def _with_notes(self, ref: dict | None, state: dict) -> dict | None:
        if ref is not None:
            ref["notes"] = self._notes_view(ref["id"], ref.get("notes"), state)
        return ref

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

    def _save_ref(self, ref: dict, touch: bool = True, notes_create: bool = True) -> dict:
        """A reference's file written, in the library's format: in format 2 without "notes" (a list
        there, get()'s view or one given to add(), is made so in notes/: _reconcile_notes), in format
        1 with them. The reference, with its notes as get() gives them. The app's own rules (on_write)
        run on it first, in this same write."""
        if self.on_write:
            before = fmt.read_json(self._abs(fmt.ref_path(ref["id"])))
            for fn in self.on_write:
                fn(before if isinstance(before, dict) else None, ref)
        self._stamp_before = self._refs_stamp() if self._keymap is not None else ()
        if touch:
            ref["modified"] = fmt.now()
        version = self.version
        if fmt.format_of(ref) <= fmt.FORMAT:
            ref["format"] = min(version, fmt.FORMAT)
        if version >= 2:
            wanted = ref.pop("notes", None)
            if wanted is not None:
                self._reconcile_notes(ref["id"], wanted, create=notes_create)
            self._write(fmt.ref_path(ref["id"]), ref)
            ref["notes"] = self._notes_view(ref["id"])
        else:
            ref.setdefault("notes", [])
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
            raise LibraryError(_("There's no reference {id} in this library", id=ref_id))
        return ref

    def add(self, csl: dict, ref_id: str | None = None, by: str = "", key: str | None = None, **fields) -> dict:
        """A new reference: its id, its citation key (keys.make: FamilyYear-xx, unique here) and the
        keys it would have had before (keys.aliases_for: prose's own, and any in origin["keys"])."""
        with self.lock():
            if ref_id and self.get(ref_id) is not None:
                raise LibraryError(_("There's a reference {id} already", id=ref_id))
            taken = self.keys_taken()
            ref = fmt.new_ref(csl, ref_id, by=by, **fields)
            ref["key"] = key if key and key not in taken else keymod.make_with(self.key_pattern(), ref["csl"], taken)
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
                if k == "notes" and self.version >= 2:
                    # (format 2: notes are files of their own. A list here may only put notes that exist
                    # on this reference or take them off it: merging duplicates; writing one is refused)
                    ref["notes"] = copy.deepcopy(v)
                    continue
                if k == "key":
                    v = str(v or "").strip()
                    if not keymod.valid(v):
                        raise LibraryError(_("“{key}” can't be a citation key (letters, digits and - _ : . only)", key=v))
                    if v == ref["key"]:
                        continue
                    other = self._keys().get(v)
                    if other and other != ref_id:
                        raise LibraryError(_("Another reference already has the key “{key}”", key=v))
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
            return self._save_ref(ref, notes_create="notes" not in fields)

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
            if self.version >= 2:   # (its notes go with it; a note on other papers too stays on them)
                for note in self.notes(ref_id, deleted=None):
                    self._unlink_note(note, ref_id, gone_for_good=True)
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
        data["format"] = min(self.version, fmt.FORMAT)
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
                raise LibraryError(_("That folder isn't there any more"))
            order = max([f.get("order", 0) for f in folders if f.get("parent") == parent] or [-1]) + 1
            folder = {"id": fmt.new_id("folder"), "name": str(name).strip() or "New Folder",   # i18n-ignore (written into the library: the page sends the name)
                      "parent": parent, "order": order}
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
                raise LibraryError(_("That folder isn't there any more"))
            if "name" in fields:
                folder["name"] = str(fields["name"]).strip() or folder["name"]
            if "parent" in fields or "order" in fields:
                parent = fields.get("parent", folder.get("parent"))
                if parent is not None and (parent in self._subtree(folder_id, folders) or not any(f["id"] == parent for f in folders)):
                    raise LibraryError(_("A folder can't go inside itself"))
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
        data["format"] = min(self.version, fmt.FORMAT)
        data["labels"] = labels
        self._write("labels.json", data)

    def add_label(self, name: str, colour: str = "blue") -> dict:
        with self.lock():
            labels = self.labels()
            name = str(name).strip() or "New Label"   # i18n-ignore (written into the library: the page sends the name)
            if any(lb["name"].lower() == name.lower() for lb in labels):
                raise LibraryError(_("There's a label “{name}” already", name=name))
            label = {"id": fmt.new_id("label"), "name": name, "colour": colour or "blue"}
            labels.append(label)
            self._save_labels(labels)
            return label

    def change_label(self, label_id: str, **fields) -> dict:
        with self.lock():
            labels = self.labels()
            label = next((lb for lb in labels if lb["id"] == label_id), None)
            if label is None:
                raise LibraryError(_("That label isn't there any more"))
            if "name" in fields:
                name = str(fields["name"]).strip()
                if any(lb["name"].lower() == name.lower() and lb["id"] != label_id for lb in labels):
                    raise LibraryError(_("There's a label “{name}” already", name=name))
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
        data["format"] = min(self.version, fmt.FORMAT)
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
    #
    # Format 2: one note a file (notes/<id[:2]>/<id>.json), Markdown body, on any number of references
    # (none: a standalone note). get()'s "notes" is a view of them; add_note / change_note / delete_note
    # keep format 1's calls (one reference's notes), create_note / update_note / remove_note are the
    # whole of it. Format 1 (a library not yet upgraded: prose reading one, or tests): notes inside the
    # reference, as before.

    def _notes_state(self, fresh: bool = False) -> dict:
        """Every note file, read once and again only where a notes/ folder has changed since (another
        program's notes: looked for at most every second): {"notes": {id: note}, "by_ref": {ref id:
        [note ids]}, "buckets": {folder: mtime}, "where": {id: folder}}."""
        now = time.monotonic()
        st = self._notes
        if st is not None and not fresh and now - self._notes_checked < 1.0:
            return st
        if st is None:
            st = {"notes": {}, "by_ref": {}, "buckets": {}, "where": {}}
        root = self._abs("notes")
        try:
            buckets = {e.name: e.stat().st_mtime_ns for e in os.scandir(root) if e.is_dir()}
        except OSError:
            buckets = {}
        for b in [b for b in st["buckets"] if b not in buckets]:
            for nid in [i for i, w in st["where"].items() if w == b]:
                self._forget_note(st, nid)
            st["buckets"].pop(b, None)
        for b, mt in buckets.items():
            if st["buckets"].get(b) == mt:
                continue
            seen = set()
            try:
                names = os.listdir(os.path.join(root, b))
            except OSError:
                names = []
            for n in names:
                nid = n[:-5]
                if not (n.endswith(".json") and fmt.ID_RE.match(nid) and nid.startswith("n")):
                    continue
                note = fmt.read_json(os.path.join(root, b, n))
                if isinstance(note, dict):
                    seen.add(nid)
                    self._remember_note(st, fmt.normalise_note({**note, "id": nid}), b)
            for nid in [i for i, w in st["where"].items() if w == b and i not in seen]:
                self._forget_note(st, nid)
            st["buckets"][b] = mt
        self._notes, self._notes_checked = st, now
        return st

    @staticmethod
    def _forget_note(st: dict, nid: str) -> None:
        old = st["notes"].pop(nid, None)
        st["where"].pop(nid, None)
        for r in (old or {}).get("refs") or []:
            ids = st["by_ref"].get(r)
            if ids and nid in ids:
                ids.remove(nid)
                if not ids:
                    st["by_ref"].pop(r, None)

    @classmethod
    def _remember_note(cls, st: dict, note: dict, bucket: str) -> None:
        cls._forget_note(st, note["id"])
        st["notes"][note["id"]] = note
        st["where"][note["id"]] = bucket
        for r in note.get("refs") or []:
            if isinstance(r, str):
                ids = st["by_ref"].setdefault(r, [])
                if note["id"] not in ids:
                    ids.append(note["id"])

    def _write_note(self, note: dict) -> dict:
        """A note's file written (format 2), the cache kept up to date and the references it was and is
        on noted (their details change)."""
        note = fmt.normalise_note(note)
        note["format"] = fmt.FORMAT
        note["refs"] = list(dict.fromkeys(r for r in note.get("refs") or [] if isinstance(r, str)))
        st = self._notes_state()
        old = st["notes"].get(note["id"])
        self._touched_refs.update((old or {}).get("refs") or [])
        self._touched_refs.update(note["refs"])
        rel = fmt.note_path(note["id"])
        self._write(rel, note)
        b = rel.split("/")[1]
        self._remember_note(st, copy.deepcopy(note), b)
        try:
            st["buckets"][b] = os.stat(os.path.dirname(self._abs(rel))).st_mtime_ns
        except OSError:
            pass
        return note

    def _drop_note_file(self, note_id: str) -> None:
        st = self._notes_state()
        old = st["notes"].get(note_id)
        self._touched_refs.update((old or {}).get("refs") or [])
        rel = fmt.note_path(note_id)
        self._remove(rel)
        self._forget_note(st, note_id)
        b = rel.split("/")[1]
        try:
            st["buckets"][b] = os.stat(os.path.dirname(self._abs(rel))).st_mtime_ns
        except OSError:
            st["buckets"].pop(b, None)

    def note(self, note_id: str) -> dict | None:
        """A note (format 2), as its file has it (deleted ones too); None when there's no such note."""
        if not isinstance(note_id, str) or not fmt.ID_RE.match(note_id):
            return None
        if self.version < 2:
            for ref in self.refs(deleted=None):
                for n in ref.get("notes") or []:
                    if n.get("id") == note_id:
                        return fmt.note_from_legacy(n, ref["id"])
            return None
        got = self._notes_state().get("notes", {}).get(note_id)
        if got is None:   # (written by another program a moment ago: read it straight)
            got = fmt.read_json(self._abs(fmt.note_path(note_id)))
            got = fmt.normalise_note(got) if isinstance(got, dict) else None
        return copy.deepcopy(got)

    def notes(self, ref_id: str | None = None, deleted: bool | None = False) -> list[dict]:
        """The notes (format 2 shape): those on one reference, or every note (standalone ones too);
        deleted=False those not deleted, True only deleted ones, None all. Oldest first. A format-1
        library's notes are given in format 2's shape (read-only)."""
        if self.version < 2:
            refs = [self.get(ref_id)] if ref_id else self.refs(deleted=None)
            out = [fmt.note_from_legacy(n, r["id"]) for r in refs if r for n in r.get("notes") or []]
        else:
            st = self._notes_state()
            ids = st["by_ref"].get(ref_id, []) if ref_id else list(st["notes"])
            out = [copy.deepcopy(st["notes"][i]) for i in ids if i in st["notes"]]
        out = [n for n in out if deleted is None or bool(n.get("deleted")) == deleted]
        return sorted(out, key=lambda n: (str(n.get("created") or ""), n["id"]))

    def create_note(self, body: str = "", refs=(), title: str = "", by: str = "", via: str = "user", **fields) -> dict:
        """A new note (format 2): on these references (none: a standalone note)."""
        with self.lock():
            self._need_format2()
            for r in refs or ():
                self._must(r)
            note = fmt.make_note(body, refs, by=by, title=title, via=via, **fields)
            errs = fmt.validate_note(note)
            if errs:
                raise LibraryError(_("That isn't a note ({problems})", problems=", ".join(errs)))
            return self._write_note(note)

    def update_note(self, note_id: str, **fields) -> dict:
        """A note's fields set (title, body, refs, folders, labels, files, origin, and any other):
        its modified time is now. refs: the references it is on."""
        with self.lock():
            self._need_format2()
            note = self.note(note_id)
            if note is None:
                raise LibraryError(_("That note isn't there any more"))
            for k, v in fields.items():
                if k in ("id", "format", "created"):
                    continue
                note[k] = copy.deepcopy(v)
            note["modified"] = fields.get("modified") or fmt.now()
            errs = fmt.validate_note(note)
            if errs:
                raise LibraryError(_("That isn't a note ({problems})", problems=", ".join(errs)))
            return self._write_note(note)

    def remove_note(self, note_id: str) -> dict:
        """A note deleted (kept in its file with "deleted": the time, so undo and another device's
        copy agree; purge_note takes it out for good)."""
        with self.lock():
            self._need_format2()
            note = self.note(note_id)
            if note is None:
                raise LibraryError(_("That note isn't there any more"))
            if not note.get("deleted"):
                note["deleted"] = note["modified"] = fmt.now()
                note = self._write_note(note)
            return note

    def restore_note(self, note_id: str) -> dict:
        with self.lock():
            self._need_format2()
            note = self.note(note_id)
            if note is None:
                raise LibraryError(_("That note isn't there any more"))
            if note.get("deleted"):
                note["deleted"] = None
                note["modified"] = fmt.now()
                note = self._write_note(note)
            return note

    def purge_note(self, note_id: str) -> bool:
        """A note's file removed for good."""
        with self.lock():
            self._need_format2()
            if self.note(note_id) is None:
                return False
            self._drop_note_file(note_id)
            return True

    def add_note(self, ref_id: str, text: str, by: str = "") -> dict:
        """A note on a reference (its text Markdown). The note as get()'s "notes" shows it."""
        with self.lock():
            ref = self._must(ref_id)
            if self.version >= 2:
                return fmt.note_view(self._write_note(fmt.make_note(text, [ref_id], by=by)))
            note = fmt.new_note(text, by)
            ref["notes"] = list(ref.get("notes") or []) + [note]
            self._save_ref(ref)
            return note

    def change_note(self, ref_id: str, note_id: str, text: str) -> dict:
        with self.lock():
            ref = self._must(ref_id)
            if self.version >= 2:
                note = self.note(note_id)
                if note is None or note.get("deleted") or ref_id not in note.get("refs", []):
                    if any(n.get("id") == note_id for n in ref.get("notes") or []):   # (one an older copy left in the file)
                        self._fold_inside(ref)
                        note = self.note(note_id)
                    else:
                        raise LibraryError(_("That note isn't there any more"))
                note["body"] = text
                note["modified"] = fmt.now()
                return fmt.note_view(self._write_note(note))
            note = next((n for n in ref.get("notes") or [] if n.get("id") == note_id), None)
            if note is None:
                raise LibraryError(_("That note isn't there any more"))
            note["text"] = text
            note["modified"] = fmt.now()
            self._save_ref(ref)
            return note

    def delete_note(self, ref_id: str, note_id: str) -> dict:
        """A note taken off a reference: in format 2, deleted when it was on that reference alone, else
        only taken off it. The reference."""
        with self.lock():
            ref = self._must(ref_id)
            if self.version >= 2:
                self._fold_inside(ref)
                note = self.note(note_id)
                if note is not None and ref_id in note.get("refs", []):
                    self._unlink_note(note, ref_id)
                return self.get(ref_id)
            ref["notes"] = [n for n in ref.get("notes") or [] if n.get("id") != note_id]
            return self._save_ref(ref)

    def _unlink_note(self, note: dict, ref_id: str, gone_for_good: bool = False) -> None:
        note["refs"] = [r for r in note.get("refs") or [] if r != ref_id]
        if not note["refs"] and gone_for_good:
            self._drop_note_file(note["id"])
            return
        if not note["refs"] and not note.get("deleted"):
            note["deleted"] = note["modified"] = fmt.now()
        # (taken off one of several references: its text is as it was, so "modified" too: a note
        # moved to a paper and back, as Separate Again does, is the same note again)
        self._write_note(note)

    def _fold_inside(self, ref: dict) -> None:
        """Notes an older copy left inside a format-2 reference's file moved to their own files."""
        raw = fmt.read_json(self._abs(fmt.ref_path(ref["id"])))
        if isinstance(raw, dict) and raw.get("notes"):
            from . import upgrade
            upgrade.fold_paths(self, [fmt.ref_path(ref["id"])])

    def _reconcile_notes(self, ref_id: str, wanted: list, create: bool) -> None:
        """A reference's notes made what a list (format 1's shape, or get()'s view) says, in format 2:
        notes in it are on the reference (made when new: create, or brought back), those not in it
        are taken off. A note whose text differs from its file is changed."""
        st = self._notes_state()
        current = [i for i in st["by_ref"].get(ref_id, []) if not st["notes"][i].get("deleted")]
        keep = []
        for item in wanted or []:
            if not isinstance(item, dict):
                continue
            nid = item.get("id") if fmt.ID_RE.match(str(item.get("id") or "")) and str(item.get("id")).startswith("n") else fmt.new_id("note")
            keep.append(nid)
            have = self.note(nid)
            if have is None:
                if not create:
                    raise LibraryError("Notes are kept in files of their own: add one with add_note or create_note")   # i18n-ignore (for a program calling these functions, naming them)
                if "body" in item:
                    note = fmt.normalise_note({**item, "id": nid})
                    note["refs"] = list(dict.fromkeys([*(note.get("refs") or []), ref_id]))
                else:
                    note = fmt.note_from_legacy({**item, "id": nid}, ref_id)
                note["created"] = note.get("created") or fmt.now()
                note["modified"] = note.get("modified") or note["created"]
                note.pop("text", None)
                self._write_note(note)
                continue
            changed = touched = False   # (touched: its text or its being in the Trash changed: "modified")
            if ref_id not in have.get("refs", []):
                have["refs"] = [*have.get("refs", []), ref_id]
                changed = True
            if have.get("deleted"):
                have["deleted"] = None
                changed = touched = True
            # (its text: "body", or "text" where only that was changed: format 1's shape)
            texts = [v for v in (item.get("text"), item.get("body")) if isinstance(v, str)]
            text = next((v for v in texts if v != have.get("body")), None)
            if text is not None:
                if not create:
                    raise LibraryError("Notes are kept in files of their own: change one with change_note or update_note")   # i18n-ignore (for a program calling these functions, naming them)
                have["body"] = text
                changed = touched = True
            if changed:
                if touched:
                    later = str(item.get("modified") or "") > str(have.get("modified") or "")
                    have["modified"] = item["modified"] if later else fmt.now()
                self._write_note(have)
        for nid in current:
            if nid not in keep:
                note = self.note(nid)
                if note is not None:
                    self._unlink_note(note, ref_id)

    # Saved searches, feeds, exports, mirrors (format 2) ---------------------------------------------

    def collection(self, name: str) -> list[dict]:
        """A list kept in its own file (fmt.COLLECTIONS: "searches", "feeds", "exports", "mirrors")."""
        path = fmt.collection_path(name)
        got = fmt.read_json(self._abs(path), fmt.empty_collection(name)) or {}
        return [x for x in got.get(name) or [] if isinstance(x, dict)]

    def _save_collection(self, name: str, items: list[dict]) -> None:
        path = fmt.collection_path(name)
        data = fmt.read_json(self._abs(path), fmt.empty_collection(name)) or fmt.empty_collection(name)
        data["format"] = fmt.FORMAT
        data[name] = items
        errs = fmt.validate_collection(name, data)
        if errs:
            raise LibraryError(_("That can't be kept in {path} ({problems})", path=path, problems="; ".join(errs)[:300]))
        self._write(path, data)

    def add_item(self, which: str, item: dict, by: str = "") -> dict:
        """A new saved search / feed / export / mirror: its id made here (unless it has one), "by" and
        "created" where that list keeps them."""
        with self.lock():
            self._need_format2()
            if which == "mirrors" and self.meta.get("kind") == "shared":
                raise LibraryError(_("Only a personal library can mirror a shared library's folder"))
            items = self.collection(which)
            item = copy.deepcopy(item or {})
            item.setdefault("id", fmt.new_id(fmt.COLLECTIONS[which][1]))
            if any(x.get("id") == item["id"] for x in items):
                raise LibraryError(_("There's one with that id already"))
            if which in ("searches", "feeds"):
                item.setdefault("by", by or "")
                item.setdefault("created", fmt.now())
            if which == "searches":
                item.setdefault("parent", None)
                item.setdefault("order", max([x.get("order", 0) for x in items if x.get("parent") == item["parent"]] or [-1]) + 1)
            if which == "feeds":
                item.setdefault("folder", None)
                item.setdefault("labels", [])
                item.setdefault("paused", False)
            if which == "exports":
                item.setdefault("keys", "key")
                item.setdefault("link", None)
            if which == "mirrors":
                item.setdefault("pairs", {})
                item.setdefault("carry", {"notes": False, "annotations": False})
            self._save_collection(which, items + [item])
            return item

    def change_item(self, which: str, item_id: str, **fields) -> dict:
        """An entry of a list changed, field by field (which: "searches", "feeds", "exports", "mirrors")."""
        with self.lock():
            self._need_format2()
            items = self.collection(which)
            item = next((x for x in items if x.get("id") == item_id), None)
            if item is None:
                raise LibraryError(_("That isn't there any more"))
            for k, v in fields.items():
                if k != "id":
                    item[k] = copy.deepcopy(v)
            self._save_collection(which, items)
            return item

    def delete_item(self, which: str, item_id: str) -> bool:
        with self.lock():
            self._need_format2()
            items = self.collection(which)
            if not any(x.get("id") == item_id for x in items):
                return False
            self._save_collection(which, [x for x in items if x.get("id") != item_id])
            return True

    # Citation keys: the library's pattern (keys.py), remaking chosen references' keys ------------------------

    def key_pattern(self) -> str:
        """The template new references' keys are made by (archive.json "keys": {"pattern"}; keys.DEFAULT_PATTERN)."""
        return keymod.pattern_of(self.meta)

    def set_key_pattern(self, pattern: str | None) -> dict:
        """The library's key pattern (a preset's id or a template; None or the default: taken out, so
        archive.json says nothing). For new references only. archive.json."""
        with self.lock():
            tmpl = keymod.preset_template(pattern) if pattern else keymod.DEFAULT_PATTERN
            problem = keymod.pattern_problem(tmpl)
            if problem:
                raise LibraryError(problem)
            meta = self.meta
            if tmpl == keymod.DEFAULT_PATTERN:
                meta.pop("keys", None)
            else:
                self._need_format2()
                meta["keys"] = {**(meta.get("keys") if isinstance(meta.get("keys"), dict) else {}), "pattern": tmpl}
            self._write("archive.json", meta)
            return meta

    def remade_keys(self, ref_ids, pattern: str | None = None) -> list[dict]:
        """What remake_keys would do: [{"id", "old", "new"}] in the order given (a key the reference
        has already is kept; keys are made one after another, so two of them never get the same)."""
        tmpl = keymod.preset_template(pattern) if pattern else self.key_pattern()
        keymap = self._keys()
        out, given = [], set()
        for rid in ref_ids:
            ref = self.get(rid, notes=False)
            if ref is None:
                continue
            taken = {k for k, v in keymap.items() if v != rid} | given   # (its own key and aliases are free for it)
            new = keymod.make_with(tmpl, ref.get("csl") or {}, taken)
            given.add(new)
            out.append({"id": rid, "old": ref.get("key"), "new": new})
        return out

    def remake_keys(self, ref_ids, pattern: str | None = None) -> list[dict]:
        """Chosen references' keys made again by the pattern; each old key kept as an alias, so
        manuscripts citing it still find the paper. [{"id", "old", "new"}] of those that changed."""
        with self.lock():
            plan = [p for p in self.remade_keys(ref_ids, pattern) if p["new"] != p["old"]]
            for p in plan:
                self.change(p["id"], key=p["new"])
            return plan

    # Related papers, OCR copies (format 2's fields on a reference) ---------------------------------------

    def link_related(self, ref_id: str, other_id: str) -> dict:
        """Two references linked as related papers (related.see_also, both ways). The first."""
        with self.lock():
            if ref_id == other_id:
                raise LibraryError(_("A paper can't be related to itself"))
            a, b = self._must(ref_id), self._must(other_id)
            for x, y in ((a, other_id), (b, ref_id)):
                see = list((x.get("related") or {}).get("see_also") or [])
                if y not in see:
                    x["related"] = {**(x.get("related") or {}), "see_also": see + [y]}
                    self._save_ref(x)
            return self.get(ref_id)

    def unlink_related(self, ref_id: str, other_id: str) -> dict:
        with self.lock():
            for x_id, y in ((ref_id, other_id), (other_id, ref_id)):
                x = self.get(x_id)
                see = list(((x or {}).get("related") or {}).get("see_also") or [])
                if x is not None and y in see:
                    x["related"] = {**(x.get("related") or {}), "see_also": [s for s in see if s != y]}
                    self._save_ref(x)
            return self.get(ref_id)

    def set_ocr(self, ref_id: str, attachment_id: str, ocr: dict | None) -> dict:
        """An attachment's OCR copy (derived.ocr: {"sha256", "size", "engine", "languages", "made"}),
        or None to take it off. The attachment."""
        with self.lock():
            ref = self._must(ref_id)
            att = next((a for a in ref.get("attachments") or [] if a.get("id") == attachment_id), None)
            if att is None:
                raise LibraryError(_("That file isn't on the reference any more"))
            derived = dict(att.get("derived") or {})
            if ocr is None:
                derived.pop("ocr", None)
            else:
                derived["ocr"] = {"sha256": ocr.get("sha256"), "size": int(ocr.get("size") or 0), "engine": str(ocr.get("engine") or ""),
                                  "languages": list(ocr.get("languages") or []), "made": ocr.get("made") or fmt.now()}
            if derived:
                att["derived"] = derived
            else:
                att.pop("derived", None)
            errs = fmt.validate_ref({**ref, "format": fmt.FORMAT})
            if errs:
                raise LibraryError(_("That OCR copy isn't right ({problems})", problems=", ".join(errs)))
            self._save_ref(ref)
            return att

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
        switch). A personal library set to keep its PDFs on this computer ("share_files": false, as
        archive's "Put Online Without the PDFs" sets it) keeps every file back unless the file says
        "yes". GitHub refuses a library holding a pointer to a file it wasn't sent (its GH008), so a
        file kept back has no pointer: its attachment entry is there, its bytes stay on this device."""
        meta = self.meta
        if share == "yes":
            return True
        if meta.get("share_files", True) is False:
            return False
        return meta.get("kind", "personal") != "shared" or share != "no"

    def keep_file(self, file_path: str, ext: str | None = None, pointer: bool = True) -> tuple[str, int, str]:
        """A file's bytes kept on this device under their SHA-256 (once, however often attached),
        and (pointer) its pointer in the library: (sha256, size, the library path)."""
        sha, size = self.sha256_of(file_path)
        dest = os.path.join(self.objects_dir, sha)
        if not os.path.exists(dest):
            os.makedirs(self.objects_dir, exist_ok=True)
            tmp = f"{dest}.{os.getpid()}.{threading.get_ident()}.tmp"
            shutil.copyfile(file_path, tmp)
            try:
                kept.replace(tmp, dest)
            except PermissionError:
                # (Windows: the same file kept a moment ago by another thread or program and open in
                # a reader: the bytes are the same, so the one there stays)
                kept.remove(tmp)
                if not os.path.exists(dest):
                    raise
        ext = (ext or os.path.splitext(file_path)[1] or ".bin").lstrip(".").lower()
        rel = fmt.file_path(sha, ext)
        if pointer and fmt.files_kind(self.meta) == "lfs" and not os.path.exists(self._abs(rel)):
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
            sha, size, _unused = self.keep_file(file_path, os.path.splitext(name)[1], pointer=self.shares_file(fields.get("share", "auto")))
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
            raise LibraryError(_("That isn't a file's SHA-256"))
        with self.lock():
            ref = self._must(ref_id)
            have = next((a for a in ref.get("attachments") or [] if a.get("sha256") == sha256), None)
            if have is not None:
                return have
            mime = fields.pop("mime", None) or mimetypes.guess_type(name)[0] or "application/octet-stream"
            rel = fmt.file_path(sha256, os.path.splitext(name)[1] or ".bin")
            # (no pointer for a file this library keeps back, as attach(): a shared library set to
            # share details only, or a file marked share "no")
            if (fmt.files_kind(self.meta) == "lfs" and self.shares_file(fields.get("share", "auto"))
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
        """A reference's annotations file written whole (removed when it has none). Each annotation is
        checked (format.annotation_errors: ink, text boxes, targets in web pages and EPUBs, a note)."""
        with self.lock():
            data = {**fmt.empty_annotations(), **(data or {})}
            data["format"] = min(self.version, fmt.FORMAT)
            for a in data.get("annotations") or []:
                errs = fmt.annotation_errors(a)
                if errs:
                    raise LibraryError(_("That isn't an annotation ({problems})", problems=", ".join(errs)))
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
        item = {**(item or {}), "format": fmt.INBOX_FORMAT}   # (the inbox stays format 1: every version reads it)
        errs = fmt.validate_inbox(item)
        if errs:
            raise LibraryError(_("That isn't an inbox item ({problems})", problems=", ".join(errs)))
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

    def pending_refs(self) -> list[str]:
        """The references changed since the last checkpoint (by this object): their files, their
        annotations, and (format 2) the notes on them, before and after."""
        return sorted({r for r in (fmt.ref_id_of(p) for p in self._pending) if r} | self._touched_refs)

    def written_refs(self, ref_ids) -> dict:
        """{id: the reference as this object wrote it since the last checkpoint} for those of ref_ids it
        wrote (from the bytes it kept, no file read: a change of 20,000 references stays quick)."""
        out = {}
        for rid in ref_ids:
            raw = self._written.get(fmt.ref_path(rid))
            if raw is not None:
                try:
                    out[rid] = json.loads(raw.decode("utf-8"))
                except ValueError:
                    pass
        return out

    def committed_refs(self, ref_ids) -> dict:
        """{id: the reference as the last checkpoint has it, or None (new since)}: what a change did to
        them, before it is made a checkpoint (archive's journal abbreviations fill only a journal that
        changed)."""
        out = {}
        repo = self._repo()
        try:
            head = repo.refs[MAIN] if MAIN in repo.refs else None
            for rid in ref_ids:
                raw = self._version(repo, head, fmt.ref_path(rid)) if head is not None else None
                try:
                    out[rid] = json.loads(raw.decode("utf-8")) if raw else None
                except ValueError:
                    out[rid] = None
        finally:
            repo.close()
        return out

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

    def checkpoint(self, message: str, by: str = "", scan: bool = False, paths=None, when: int | None = None) -> str | None:
        """One local checkpoint (a git commit) of what changed since the last: message in plain
        words ("Added Smith 2015"). scan: look over every file rather than only those changed
        through this object. when: the checkpoint's time (seconds; now unless given: the upgrade
        gives its own, so every device makes the same one). None when nothing changed. In a library
        that was format 2 at its last checkpoint, format-1 files among the changes (an older copy's,
        or a checkpoint from before the upgrade put back) are brought to format 2 first
        (upgrade.keep_format2)."""
        with self.lock():
            repo = self._repo()
            try:
                head = repo.refs[MAIN] if MAIN in repo.refs else None
                changed = set(self._pending) | set(paths or [])
                if scan:
                    changed |= self._scan(repo, head)
                if not changed:
                    return None
                if head is not None and self.version <= fmt.FORMAT:
                    was = _json_or_none(self._version(repo, head, "archive.json")) or {}
                    if fmt.format_of(was) >= 2:
                        from . import upgrade
                        changed |= set(upgrade.keep_format2(self, changed, fmt.format_of(was), was.get("upgraded")))
                known = {p: self._written[p] for p in changed if p in self._written}
                sha = _commit(repo, head, self.path, sorted(changed), message, by, known, when=when)
                self._pending.difference_update(changed)
                for p in changed:
                    self._written.pop(p, None)
                self._touched_refs.clear()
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
                        kept.remove(self._abs(rel))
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
                            "refs": self._refs_of(repo, paths, (sha, parent)), "paths": paths})
                sha = parent
        finally:
            repo.close()
        return out

    def _refs_of(self, repo, paths, commits=()) -> list[str]:
        """The references these library paths are about: refs/ and annotations/ by their names; a
        note (notes/) by the references it is on in any of these checkpoints."""
        out = {r for r in (fmt.ref_id_of(p) for p in paths) if r}
        for p in paths:
            if fmt.note_id_of(p):
                for c in commits:
                    if c is not None:
                        note = _json_or_none(self._version(repo, c, p))
                        if isinstance(note, dict):
                            out.update(r for r in note.get("refs") or [] if isinstance(r, str))
        return sorted(out)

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

    def revert(self, commit: str, message: str | None = None, by: str = "", before_checkpoint=None) -> dict:
        """A checkpoint's changes taken back (undo), as a new checkpoint. A file changed again since
        is merged (merge.py), so later changes to other fields stay. before_checkpoint(library): last
        writes that belong to the same step, made once the files are back and before the checkpoint
        (a held paper's hold stored again: preprints.store_holds_near). {"checkpoint", "refs", "paths"}."""
        from . import merge
        with self.lock():
            repo = self._repo()
            try:
                c = repo[commit.encode() if isinstance(commit, str) else commit]
                parent = c.parents[0] if c.parents else None
                paths = _changed_paths(repo, repo[parent].tree if parent else None, c.tree)
                versions = {rel: (self._version(repo, parent, rel), self._version(repo, c.id, rel)) for rel in paths}
                old_format = fmt.format_of(_json_or_none(self._version(repo, c.id, "archive.json")) or {})
                if self.version >= 2 and old_format < 2:
                    # (a checkpoint from before the upgrade: its changes as format 2 would have made them,
                    # so taking back "Added a note" takes the note's own file away)
                    versions = self._as_format2(versions)
                    paths = sorted(versions)
                refs = set(self._refs_of(repo, paths, (c.id, parent)))
                for rel in paths:
                    was, made = versions[rel]                       # before the checkpoint, as it left it
                    if fmt.note_id_of(rel):
                        for side in (was, made):
                            refs.update(r for r in ((_json_or_none(side) or {}).get("refs") or []) if isinstance(r, str))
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
            self._notes = None
            if before_checkpoint is not None:
                before_checkpoint(self)
            msg = message or f"Undid: {c.message.decode('utf-8', 'replace').strip()}"   # i18n-ignore (history: a record)
            refs = sorted(refs | set(self.pending_refs()))
            sha = self.checkpoint(msg, by=by, paths=paths)
            return {"checkpoint": sha, "paths": paths, "refs": refs}

    def _as_format2(self, versions: dict) -> dict:
        """{path: (before, after)} of a format-1 checkpoint as format 2's files: each side migrated
        (upgrade.migrate_objects; archive.json keeps this library's record of its upgrade)."""
        from . import upgrade
        up = self.meta.get("upgraded")
        sides = []
        for k in (0, 1):
            objs = {rel: _json_or_none(v[k]) for rel, v in versions.items()}
            got = upgrade.migrate_objects({r: o for r, o in objs.items() if o is not None}, keep_upgraded=up)
            side = {rel: v[k] for rel, v in versions.items()}
            side.update({rel: fmt.dumps(o).encode("utf-8") for rel, o in got.items()})
            sides.append(side)
        rels = set(sides[0]) | set(sides[1])
        return {rel: (sides[0].get(rel), sides[1].get(rel)) for rel in rels if sides[0].get(rel) != sides[1].get(rel)}

    def restore_to(self, commit: str, message: str | None = None, by: str = "", before_checkpoint=None) -> dict:
        """The library put back as it was at a checkpoint, as a new checkpoint (nothing in between is
        lost: it stays in the history). before_checkpoint(library): as revert's."""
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
            self._notes = None
            if before_checkpoint is not None:
                before_checkpoint(self)
            refs = sorted({r for r in (fmt.ref_id_of(p) for p in paths) if r})
            sha = self.checkpoint(message or f"Went back to {when}", by=by, paths=paths)   # i18n-ignore (history: a record)
            repo = self._repo()
            try:
                if sha:
                    c = repo[sha.encode()]
                    refs = self._refs_of(repo, _changed_paths(repo, repo[c.parents[0]].tree, c.tree), (c.id, c.parents[0]))
            finally:
                repo.close()
            return {"checkpoint": sha, "paths": paths, "refs": refs}

    # Another device's checkpoints (the sync) ------------------------------------------------------------------

    def _outside_changes(self, repo, head, paths) -> list[str]:
        """Of these paths, those whose file in the folder differs from the last checkpoint (changed by
        another program and not yet kept)."""
        out = []
        for rel in paths:
            if _read_bytes(self._abs(rel)) != self._version(repo, head, rel):
                out.append(rel)
        return out

    def integrate(self, theirs: str, message: str = "Brought in changes from another device", by: str = "") -> dict:   # i18n-ignore (history)
        """Another device's checkpoints (a commit the sync has fetched into this repository) brought
        into the library: taken as they are when nothing changed here since (how "forward"), else
        merged file by file against the checkpoint both started from (merge.merge_file) and kept as a
        checkpoint with both as parents (how "merged"); "same" / "ahead" when there's nothing to bring
        in. Changes another program made to a file it touches are kept first as their own checkpoint.
        Never asks anything and never leaves a file half merged. {"how", "checkpoint", "paths",
        "refs", "conflicts": [{"ref", "field", ...}]}.

        Formats: another device's library newer than this version knows is refused (LibraryError,
        fmt.NEWER; this library isn't changed); one at a newer format this version knows (format 2
        coming to a format-1 library) has this library upgraded first (upgrade.upgrade, with its
        backup); format-1 files an older copy wrote into a format-2 library are brought to format 2
        in a checkpoint of their own (upgrade.FOLD_MESSAGE)."""
        from dulwich.graph import find_merge_base

        from . import merge, upgrade
        theirs_b = theirs.encode() if isinstance(theirs, str) else theirs
        with self.lock():
            repo = self._repo()
            try:
                their_meta = _json_or_none(self._version(repo, theirs_b, "archive.json")) or {}
            finally:
                repo.close()
            if fmt.access(their_meta) != "write":
                raise LibraryError(_(fmt.NEWER))
            if fmt.format_of(their_meta) > self.version and upgrade.needed(self) and self.head() is not None:
                upgrade.upgrade(self, scan=False)
            was_version = self.version
            was_upgraded = self.meta.get("upgraded")
            if self._pending:
                self.checkpoint("Changes not yet kept", by=by)   # i18n-ignore (history: a record)
            for _attempt in range(3):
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
                    self.checkpoint("Changes made outside archive", by=by, paths=outside)   # i18n-ignore (history: a record)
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
                            kept.remove(self._abs(rel))
                            blobs[rel] = None
                        else:
                            _write_bytes(self._abs(rel), data)
                            blobs[rel] = (_blob_id(data), 0o100644)
                    if head is None:
                        _ref(repo.refs.set_symbolic_ref, b"HEAD", MAIN)
                        ok = _ref(repo.refs.add_if_new, MAIN, theirs_b)
                    else:
                        ok = _ref(repo.refs.set_if_equals, MAIN, head, theirs_b)
                    if not ok:
                        raise LibraryError(_("The library's checkpoints changed under it; try again"))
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
                                kept.remove(self._abs(rel))
                            else:
                                _write_bytes(self._abs(rel), merged)
                            written.append(rel)
                    sha = _commit(repo, head, self.path, sorted(written), message, by, extra_parents=(theirs_b,))
                    out.update(how="merged", checkpoint=sha.decode() if sha else None, paths=sorted(written))
            finally:
                repo.close()
            self._forget_keys()
            self._notes = None
            self.changes += 1
            repo = self._repo()
            try:
                out["refs"] = self._refs_of(repo, out["paths"], (theirs_b, base, head))
            finally:
                repo.close()
            # Format-1 files an older copy of archive wrote, brought to format 2
            if out["paths"] and was_version >= 2:
                folded = upgrade.keep_format2(self, out["paths"], was_version, was_upgraded)
                if folded:
                    self._pending.update(folded)
                    sha = self.checkpoint(upgrade.FOLD_MESSAGE, by=by)
                    out["checkpoint"] = sha or out["checkpoint"]
                    out["paths"] = sorted(set(out["paths"]) | set(folded))
                    out["refs"] = sorted(set(out["refs"]) | {r for r in (fmt.ref_id_of(p) for p in folded) if r})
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


def _json_or_none(data: bytes | None):
    try:
        return json.loads(data.decode("utf-8")) if data else None
    except ValueError:
        return None


def _merge_bytes(rel: str, base: bytes | None, ours: bytes | None, theirs: bytes | None, merge) -> bytes | None:
    """A library file merged three ways (base: the checkpoint's; ours: now; theirs: before it)."""
    load = (lambda b: json.loads(b.decode("utf-8")) if b else None)
    try:
        b, o, t = load(base), load(ours), load(theirs)
    except ValueError:
        return theirs
    if rel.startswith(("refs/", "notes/", "annotations/")) or rel in ("folders.json", "labels.json", "dismissed.json") \
            or rel in merge.COLLECTION_FILES:
        merged, _unused = merge.merge_json(rel, b, o, t, keep_found=False)   # (a step taken back: exactly)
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


def _ref(op, *args):
    """A ref changed (op: one of dulwich's repo.refs methods), again a moment later when Windows
    refused it because another thread was reading the ref just then: the change is a
    compare-and-set that changed nothing when refused, so it's the same change tried again."""
    return kept.again_while_held(op, *args)


def _commit(repo, head, root: str, paths: list[str], message: str, by: str, known: dict | None = None,
            extra_parents: tuple = (), when: int | None = None) -> bytes | None:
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
            first, _sep, rest = rel.partition("/")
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
    c.commit_time = c.author_time = int(time.time()) if when is None else int(when)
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
        _ref(repo.refs.set_symbolic_ref, b"HEAD", MAIN)
        _ref(repo.refs.add_if_new, MAIN, c.id)
    elif not _ref(repo.refs.set_if_equals, MAIN, head, c.id):
        raise LibraryError(_("The library's checkpoints changed under it; try again"))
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
