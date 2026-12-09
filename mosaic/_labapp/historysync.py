"""History that leaves this computer: a document's whole history in one file (Export with History),
and each document backed up to its own repository on GitHub. Both carry everything the store keeps
of the document (history.py): every draft, deleted drafts, checkpoint and draft names (its record's
portable part, refs/docs/<id>/meta), never where its file is on this computer.

**One file.** `export_document` writes a copy of the document's file (a .pwf or .mff: a zip) with
one more member, `history.bundle` (stored, not compressed: its contents are already): a git bundle
of the document's refs. The apps read only the members they know, so the copy opens in every
version of either app, History or not; one without History drops the history when it saves (it
writes a new zip). `import_document` (or `read_bundle` for a bundle on its own) takes it in on
another computer: a document the store hasn't seen comes in as it was; one it has (same id) is
joined, never duplicated (`Store.join`).

**Backup.** `backup` sends one document's refs to a repository given by the app (a URL and a
token: the app does the GitHub account, this never does), named for people browsing it on GitHub:

    refs/heads/main               the Main draft (its files as the document holds them)
    refs/heads/draft-<n>          the other drafts
    refs/history/trash/<v>-<t>    deleted drafts (while this computer keeps them)
    refs/history/meta             the record's portable part (names)

A backup never replaces what's there by something older or emptier by mistake: what was sent last
time is remembered (the "lease", in the document's record, never its token); when the repository
holds that, it's updated (thinned checkpoints go from its branches too); when it holds something
else, it's updated only if every checkpoint there is one this computer has (pushed by an earlier
run, or brought in from another computer with `restore_backup`); else nothing is sent and the
person is told to bring the other computer's checkpoints in first. What's being sent is held here
until it's noted (refs/pushed/<doc>/sending/…), so a backup GitHub took just as the app stopped
still counts as this computer's own next time, whatever thinning and upkeep did meanwhile. When
something fails, the person is told in plain words (`plain_failure`); git's own text goes to the
log only (`technical`, HistoryError.detail). GitHub refuses files over 100
MB: those (over LFS_OVER) go to the repository's large-file storage (Git LFS) and the pushed
checkpoints hold pointers to them; the store here keeps its own checkpoints (they're rewritten for
the push only, the same way each time, and kept as refs/pushed/<doc>/…), and a restore puts the
files back byte for byte. git sends when it's on the computer and can be given the token safely
(`_git_push`), else dulwich.

Objects from elsewhere are taken into a scratch repository beside the store first (`incoming/`),
checked there, then moved in under the store's lock and joined: a transfer stopped half way leaves
nothing in the store (the scratch goes at upkeep, `sweep_incoming`).
"""
from __future__ import annotations

import os
import re
import shutil
import threading
import time
import uuid
import zipfile
import zlib

from . import history as _h
from . import kept as _kept
from .history import HistoryError

BUNDLE_MEMBER = "history.bundle"
GITHUB_FILE_LIMIT = 100 * 1024 * 1024   # GitHub refuses a push holding a file over this
GITHUB_WARN = 50 * 1024 * 1024          # …and warns over this
RETRY_AFTER = 3600                      # s before a failed backup is tried again
INCOMING_AGE = 86400                    # s before a transfer's leftover scratch goes
_CHUNK = 1 << 20
_SHA_RE = re.compile(rb"[0-9a-f]{40}")
_REF_RE = re.compile(rb"refs/docs/([A-Za-z0-9][A-Za-z0-9_-]{0,63})/(v/v\d{1,6}|trash/v\d{1,6}-\d{1,12}|meta)")
ZERO = b"0" * 40


class BackupRefused(HistoryError):
    """The backup wasn't sent; what's said is why (and what to do)."""


BACKUP_STOPPED = "The app closed before this backup was finished; it's tried again later."
RESTORE_STOPPED = "The app was closing, so the backup wasn't brought in; nothing of it was kept. Try again."


def _go_on(store, text: str = BACKUP_STOPPED) -> None:
    """Stopped (`history.Stopped`) when the app is closing (`Store.stopping`): called where a
    transfer can stop without leaving anything half done (before a step, never between sending and
    remembering what was sent)."""
    stop = getattr(store, "stopping", None)
    if stop is not None and stop.is_set():
        raise _h.Stopped(text)


# Shared ---------------------------------------------------------------------------------------

def _snapshot(store, doc: str) -> dict[bytes, bytes]:
    """The document's refs (and its record's copy, written now if it's out of date), held from
    upkeep (`_busy`) until `_release`: what they need isn't packed away meanwhile."""
    with store._locked():
        rec = store._need(doc)
        store._write_meta(rec)
        refs = dict(store._refs(doc))
        try:
            refs[store._mref(doc)] = store.repo.refs[store._mref(doc)]
        except KeyError:
            pass
        with store._guard:
            store._busy += 1
    return refs


def _release(store) -> None:
    with store._guard:
        store._busy -= 1


def _scratch(store):
    """A scratch repository beside the store for objects on their way in (a short name: Windows'
    260-character paths)."""
    from dulwich.repo import Repo
    path = os.path.join(store.root, "incoming", uuid.uuid4().hex[:12])
    os.makedirs(os.path.dirname(path), exist_ok=True)
    return Repo.init_bare(path, mkdir=True), path


def _move(src: str, dst: str) -> None:
    """A file moved (Windows: tried again while a scanner or indexer has it open)."""
    _kept.replace(src, dst)


def _rmtree(path: str) -> None:
    """A scratch folder removed, read-only files too (git's objects are; Windows won't delete
    them otherwise). What can't go now goes at upkeep (`sweep_incoming`)."""
    def again(func, p, _exc):
        try:
            for q in (os.path.dirname(p), p):   # (Windows: the file read-only; POSIX: its folder)
                if os.path.exists(q):
                    os.chmod(q, 0o700)
            func(p)
        except OSError:
            pass
    import sys
    shutil.rmtree(path, **({"onexc": again} if sys.version_info >= (3, 12) else {"onerror": again}))


def _take_in(store, scratch) -> int:
    """The scratch repository's objects moved into the store (under its lock): each pack's .pack
    first, its index last (a pack counts once its index is there); loose ones one by one. The
    scratch repository's packs are closed first (Windows won't move a file that's open or
    mapped); it reads nothing more after this."""
    src = scratch.object_store
    src.close()
    dst = store.repo.object_store
    moved = 0
    os.makedirs(dst.pack_dir, exist_ok=True)
    for n in sorted(os.listdir(src.pack_dir)):
        if n.endswith(".pack") and os.path.exists(os.path.join(src.pack_dir, n[:-5] + ".idx")):
            base = n[:-5]
            if os.path.exists(os.path.join(dst.pack_dir, base + ".pack")):
                continue   # (the same pack is there already, perhaps open: never moved over)
            exts = [e for e in (".pack", ".rev", ".idx") if os.path.exists(os.path.join(src.pack_dir, base + e))]
            for e in exts:
                _move(os.path.join(src.pack_dir, base + e), os.path.join(dst.pack_dir, base + e))
            moved += 1
    for sha in list(src._iter_loose_objects()):
        target = dst._get_shafile_path(sha)
        if not os.path.exists(target):
            os.makedirs(os.path.dirname(target), exist_ok=True)
            _move(src._get_shafile_path(sha), target)
            moved += 1
    dst._update_pack_cache()
    return moved


def _record_json(repo, sha: bytes) -> dict | None:
    try:
        tree = repo.object_store[repo.object_store[sha].tree]
        _, blob = tree[b"record.json"]
        import json
        got = json.loads(repo.object_store[blob].data.decode("utf-8"))
        return got if isinstance(got, dict) else None
    except Exception:   # noqa: BLE001 (not a record: none)
        return None


def sweep_incoming(store, now: float | None = None) -> int:
    """Scratch left by a transfer stopped half way (the app quit), a day on. How many went."""
    now = time.time() if now is None else now
    folder = os.path.join(store.root, "incoming")
    gone = 0
    for n in os.listdir(folder) if os.path.isdir(folder) else []:
        p = os.path.join(folder, n)
        try:
            if now - os.path.getmtime(p) > INCOMING_AGE:
                _rmtree(p)
                gone += 1
        except OSError:
            pass
    return gone


# One file: a bundle ------------------------------------------------------------------------------

def write_bundle(store, doc: str, fh, use_git: bool = True) -> dict:
    """The document's whole history written to fh as a git bundle (v2: git itself reads it).
    Where this computer has git (`find_git`), git writes it, each figure kept as its difference
    from a similar one as `compact` does (into a scratch file beside the store, then copied: about
    the bundle's size on disk for a moment); else dulwich does, streaming, whole objects except
    where the store already keeps a difference within this document. {"refs", "objects"
    (None from git), "by": "git" | "dulwich"}."""
    from dulwich.pack import write_pack_data
    refs = _snapshot(store, doc)
    try:
        git = _h.find_git() if use_git else None
        if git and _git_bundle(store, git, sorted(refs), fh):
            return {"refs": len(refs), "objects": None, "by": "git"}
        objects = store.repo.object_store
        count, records = objects.generate_pack_data([], sorted(set(refs.values())), ofs_delta=True)
        fh.write(b"# v2 git bundle\n")
        for name, sha in sorted(refs.items()):
            fh.write(sha + b" " + name + b"\n")
        fh.write(b"\n")
        write_pack_data(fh.write, records, objects.object_format, num_records=count)
        return {"refs": len(refs), "objects": count, "by": "dulwich"}
    finally:
        _release(store)


def _git_bundle(store, git: str, names: list[bytes], fh) -> bool:
    """git bundle create into a scratch file, copied to fh. False (nothing written to fh) when git
    couldn't: dulwich writes it instead."""
    import subprocess
    folder = os.path.join(store.root, "incoming")
    os.makedirs(folder, exist_ok=True)
    tmp = os.path.join(folder, f"export-{uuid.uuid4().hex}.bundle")
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    env.update(GIT_CONFIG_NOSYSTEM="1", GIT_TERMINAL_PROMPT="0", LC_ALL="C")
    cmd = [git, "-c", "safe.directory=*", "-c", "pack.windowMemory=256m", "-c", "pack.threads=1",
           "-c", "core.bigFileThreshold=" + _h.COMPACT_BIG, "--git-dir", store.repo.path,
           "bundle", "create", "-q", tmp, *[n.decode() for n in names]]
    try:
        rc, _, _ = _h.run_git(cmd, env, _h.COMPACT_TIMEOUT, getattr(store, "stopping", None))
        if rc != 0 or not os.path.isfile(tmp):
            return False
        with open(tmp, "rb") as src:
            if src.read(16) not in (b"# v2 git bundle\n", b"# v3 git bundle\n"):
                return False
            src.seek(0)
            shutil.copyfileobj(src, fh, _CHUNK)
        return True
    except (OSError, subprocess.SubprocessError):
        return False
    finally:
        try:
            os.remove(tmp)
        except OSError:
            pass


def read_bundle(store, fh, label: str = "imported", now: float | None = None) -> dict:
    """A history written by `write_bundle` taken in (fh: a file, or a zip member, read once from
    the start) and joined (`Store.join`'s answer). HistoryError when it isn't one, or is damaged:
    nothing is taken in then."""
    def bad(why="This file's history can't be read: it's damaged or not one."):
        return HistoryError(why)
    head = fh.readline(64)
    if head not in (b"# v2 git bundle\n", b"# v3 git bundle\n"):
        raise bad()
    line = fh.readline(4096)
    while line.startswith(b"@"):   # (v3: capabilities; only sha1 objects are known here)
        if line.startswith(b"@object-format=") and line.strip() != b"@object-format=sha1":
            raise bad()
        line = fh.readline(4096)
    if line.startswith(b"-"):
        raise bad("This file holds only part of a history.")
    refs: dict[bytes, bytes] = {}
    while line not in (b"\n", b""):
        sha, _, name = line.rstrip(b"\n").partition(b" ")
        if not _SHA_RE.fullmatch(sha) or len(refs) > 100_000:
            raise bad()
        refs[name] = sha
        line = fh.readline(4096)
    docs = {m.group(1).decode() for m in map(_REF_RE.fullmatch, refs) if m}
    if len(docs) != 1 or any(not _REF_RE.fullmatch(n) for n in refs):
        raise bad()
    doc = docs.pop()
    scratch, path = _scratch(store)
    try:
        f, commit, abort = scratch.object_store.add_pack()
        try:
            shutil.copyfileobj(fh, f, _CHUNK)
            commit()   # (checks the pack whole: a file cut short is refused here)
        except BaseException:
            abort()
            raise
        return _join_from(store, scratch, doc, {n: s for n, s in refs.items()}, label, now)
    except HistoryError:
        raise
    except Exception as exc:   # noqa: BLE001
        raise bad() from exc
    finally:
        scratch.close()
        _rmtree(path)


def _join_from(store, scratch, doc: str, refs: dict[bytes, bytes], label: str, now, synced=None) -> dict:
    """Refs (as the store names them) whose objects are in the scratch repository: checked, moved
    in, joined."""
    prefix = f"refs/docs/{doc}/".encode()
    incoming = None
    for name, sha in refs.items():
        if sha not in scratch.object_store and sha not in store.repo.object_store:
            raise HistoryError("That history is incomplete, so it wasn't taken in.")
        if name == prefix + b"meta":
            incoming = _record_json(scratch, sha) if sha in scratch.object_store else store.stored_record(doc)
    local = {n[len(prefix):].decode(): s for n, s in refs.items() if n.startswith(prefix) and not n.endswith(b"/meta")}
    with store._locked():
        if any(s not in store.repo.object_store for s in refs.values()):
            _take_in(store, scratch)
        return store.join(doc, local, incoming, label=label, now=now, synced=synced)


# One file: inside a copy of the document -------------------------------------------------------

def export_document(store, doc: str, document_path: str, dest: str) -> dict:
    """A copy of the document's file (document_path: as the app saved it) at dest, with the whole
    history inside (`BUNDLE_MEMBER`). Written beside dest and moved into place: stopped half way,
    dest is as it was. {"refs", "objects", "bytes"}."""
    tmp = f"{dest}.{uuid.uuid4().hex[:6]}.tmp"
    try:
        with zipfile.ZipFile(document_path) as src, open(tmp, "wb") as fh:
            with zipfile.ZipFile(fh, "w", allowZip64=True) as out:
                for info in src.infolist():   # (each as it was: its name, time, compression, in order)
                    if info.filename == BUNDLE_MEMBER:
                        continue
                    zi = zipfile.ZipInfo(info.filename, date_time=info.date_time)
                    zi.compress_type, zi.external_attr, zi.comment = info.compress_type, info.external_attr, info.comment
                    with src.open(info) as a, out.open(zi, "w", force_zip64=info.file_size > 2 ** 31) as b:
                        shutil.copyfileobj(a, b, _CHUNK)
                zi = zipfile.ZipInfo(BUNDLE_MEMBER, date_time=time.localtime()[:6])
                zi.compress_type = zipfile.ZIP_STORED
                with out.open(zi, "w", force_zip64=True) as b:
                    got = write_bundle(store, doc, b)
            fh.flush()
            os.fsync(fh.fileno())
        _move(tmp, dest)
    except BaseException:
        try:
            os.remove(tmp)
        except OSError:
            pass
        raise
    return {**got, "bytes": os.path.getsize(dest)}


def has_history(path: str) -> bool:
    """Whether a document's file carries its history (an export)."""
    try:
        with zipfile.ZipFile(path) as z:
            return BUNDLE_MEMBER in z.namelist()
    except (OSError, zipfile.BadZipFile):
        return False


def import_document(store, path: str, label: str = "imported", now: float | None = None) -> dict | None:
    """The history a document's file carries taken in (`read_bundle`), or None when it carries none."""
    with zipfile.ZipFile(path) as z:
        if BUNDLE_MEMBER not in z.namelist():
            return None
        with z.open(BUNDLE_MEMBER) as fh:
            return read_bundle(store, fh, label=label, now=now)


# Backup ------------------------------------------------------------------------------------------

def remote_name(doc: str, ref: bytes) -> bytes | None:
    """A store ref's name in the document's backup repository."""
    prefix = f"refs/docs/{doc}/".encode()
    if not ref.startswith(prefix):
        return None
    rest = ref[len(prefix):]
    if rest == b"v/" + _h.MAIN.encode():
        return b"refs/heads/main"
    if rest.startswith(b"v/v"):
        return b"refs/heads/draft-" + rest[3:]
    if rest.startswith(b"trash/"):
        return b"refs/history/trash/" + rest[6:]
    if rest == b"meta":
        return b"refs/history/meta"
    return None


def local_name(ref: bytes) -> str | None:
    """A backup repository's ref as the store names it under refs/docs/<id>/ (None: not History's)."""
    if ref == b"refs/heads/main":
        return "v/" + _h.MAIN
    m = re.fullmatch(rb"refs/heads/draft-(\d{1,6})", ref)
    if m:
        return "v/v" + m.group(1).decode()
    m = re.fullmatch(rb"refs/history/trash/(v\d{1,6}-\d{1,12})", ref)
    if m:
        return "trash/" + m.group(1).decode()
    if ref == b"refs/history/meta":
        return "meta"
    return None


def _ours(ref: bytes) -> bool:
    return local_name(ref) is not None


def url_key(url: str) -> str:
    """A repository's address as remembered (never with a name or token in it)."""
    return re.sub(r"^([a-z+]+://)[^/@]*@", r"\1", url.strip())


def _client(url: str, token: str | None, username: str | None, timeout: float | None):
    from dulwich.client import get_transport_and_path
    kw = {"username": username or "x-access-token", "password": token} if token else {}
    if url.startswith(("http://", "https://")):
        from dulwich.client import default_urllib3_manager
        kw["pool_manager"] = default_urllib3_manager(None, timeout=timeout)
    return get_transport_and_path(url, **kw)


def object_size(store, sha: bytes) -> int:
    """An object's size as a file (what GitHub's limit counts), from its header alone where it
    can (a loose object's first bytes, a packed one's header or its difference's), never reading
    a 140 MB figure whole for that. store: a Store, or a repository's object store."""
    objects = store.repo.object_store if hasattr(store, "repo") else store
    path = objects._get_shafile_path(sha)
    try:
        with open(path, "rb") as fh:
            head = zlib.decompressobj().decompress(fh.read(256), 64)
        return int(head.split(b"\x00", 1)[0].split(b" ")[1])
    except (OSError, ValueError, IndexError, zlib.error):
        pass
    for pack in objects.packs:
        try:
            off = pack.index.object_offset(sha)
        except (KeyError, ValueError):
            continue
        if off is None:
            continue
        try:
            with open(pack._basename + ".pack", "rb") as fh:
                fh.seek(off)
                buf = fh.read(64)
                c, i = buf[0], 0
                kind, size, shift = (c >> 4) & 7, c & 15, 4
                while c & 0x80:
                    i += 1
                    c = buf[i]
                    size |= (c & 0x7F) << shift
                    shift += 7
                i += 1
                if kind in (1, 2, 3, 4):
                    return size
                if kind == 6:   # (OFS_DELTA: its base's offset first)
                    while buf[i] & 0x80:
                        i += 1
                    i += 1
                elif kind == 7:   # (REF_DELTA: its base's id first)
                    i += 20
                fh.seek(off + i)
                delta = zlib.decompressobj().decompress(fh.read(4096), 32)
                j = 0
                for want in (0, 1):   # (a difference starts with its base's size, then the result's)
                    n, shift = 0, 0
                    while True:
                        b = delta[j]
                        j += 1
                        n |= (b & 0x7F) << shift
                        shift += 7
                        if not b & 0x80:
                            break
                    if want:
                        return n
        except (OSError, IndexError, zlib.error):
            break
    return len(objects[sha].data)


def big_files(store, wants, haves=(), limit: int | None = None) -> list[dict]:
    """Files over GitHub's limit among what a backup would send (reachable from wants, not from
    haves): [{"file", "bytes", "checkpoint", "t"}], biggest first, one row per file content."""
    limit = GITHUB_FILE_LIMIT if limit is None else limit
    objects = store.repo.object_store
    have_commits = set(store._all_commits([h for h in haves if h in objects]))
    seen: set[bytes] = set()
    out: dict[bytes, dict] = {}
    for sha, c in store._all_commits(list(wants)).items():
        if sha in have_commits:
            continue
        m = store._meta(c)
        todo = [(c.tree, "")]
        while todo:
            tid, prefix = todo.pop()
            if tid in seen:
                continue
            seen.add(tid)
            for e in objects[tid].items():
                name = prefix + e.path.decode("utf-8", "replace")
                if e.mode & 0o040000:
                    todo.append((e.sha, name + "/"))
                elif e.sha not in seen:
                    seen.add(e.sha)
                    size = object_size(store, e.sha)
                    if size > limit:
                        out[e.sha] = {"file": name, "bytes": size, "checkpoint": m.get("id"), "t": m.get("t")}
    return sorted(out.values(), key=lambda f: f["bytes"], reverse=True)


def _tips(store, refs: dict[bytes, bytes]) -> dict[bytes, str]:
    """Each draft or deleted draft's newest checkpoint id (meta left out)."""
    return {n: store._meta(store.repo.object_store[s])["id"] for n, s in refs.items()
            if local_name(n) not in (None, "meta") and s in store.repo.object_store}


def _lease_problem(store, doc: str, there: dict[bytes, bytes], lease: dict | None,
                   local: dict[bytes, bytes], sending: dict | None = None) -> str | None:
    """Why the repository mustn't be updated (None: it may). There, as left last time: yes. As
    a backup this computer was sending left it (`sending`: the app stopped, or the connection
    timed out, after GitHub took it and before it was noted here; each ref as last time or as
    sent): yes. Else only when everything there is known here and behind (each branch's newest
    checkpoint is one this document has)."""
    seen = {k.decode(): v.decode() for k, v in there.items()}
    if lease is not None and seen == lease:
        return None
    if sending and all(seen.get(n) in ((lease or {}).get(n), sending.get(n)) for n in set(seen) | set(sending) | set(lease or {})):
        return None
    if not there:
        return None
    unknown = [n for n, s in there.items() if s not in store.repo.object_store]
    if unknown:
        if lease is None and not any(s in store.repo.object_store for s in there.values()):
            return ("That backup on GitHub already holds something that isn't this document's history. "
                    "Back up into a new, empty one.")
        return ("The backup on GitHub has checkpoints this computer doesn't have (made on another computer?). "
                "Bring them in first (Restore from Backup), then back up.")
    mine: set[str] = set()
    for s in local.values():
        mine.update(store._ids_from(store.repo.object_store[s]))
    for name, tip in _tips(store, there).items():
        if tip not in mine:
            return ("The backup on GitHub has checkpoints this document doesn't have any more (from another "
                    "computer, or an older copy of this one?). Bring them in first (Restore from Backup), then back up.")
    return None


# Large files: Git LFS -------------------------------------------------------------------------------

LFS_OVER = 99 * 1024 * 1024    # files bigger than this go to the backup's large-file storage (GitHub refuses over 100 MiB)
LFS_POINTER = b"version https://git-lfs.github.com/spec/v1\n"
_LFS_TYPE = "application/vnd.git-lfs+json"


class LargeFilesFull(HistoryError):
    """GitHub's large-file storage (or its monthly transfer) is used up: tried again later."""


def lfs_pointer(oid: str, size: int) -> bytes:
    """A Git LFS pointer file (what the pushed checkpoint holds instead of a big file)."""
    return LFS_POINTER + f"oid sha256:{oid}\nsize {size}\n".encode()


def parse_pointer(data: bytes) -> tuple[str, int] | None:
    if not data.startswith(LFS_POINTER) or len(data) > 512:
        return None
    m = re.fullmatch(rb"version https://git-lfs\.github\.com/spec/v1\noid sha256:([0-9a-f]{64})\nsize (\d{1,15})\n", data)
    return (m.group(1).decode(), int(m.group(2))) if m else None


def lfs_url(url: str) -> str:
    """The repository's large-file address (Git LFS: <repo>.git/info/lfs)."""
    u = url_key(url).rstrip("/")
    return (u if u.endswith(".git") else u + ".git") + "/info/lfs"


class _LfsCache:
    """history/lfs.json: each big file's sha256 (by blob id: read once), and what each backup
    repository's large-file storage is known to hold (not asked again)."""

    def __init__(self, store):
        self.path = os.path.join(store.root, "lfs.json")
        got = _kept_read(self.path)
        self.oids: dict = got.get("oids", {}) if isinstance(got.get("oids"), dict) else {}
        self.sent: dict = got.get("sent", {}) if isinstance(got.get("sent"), dict) else {}

    def save(self) -> None:
        from . import kept
        kept.write_json(self.path, {"oids": self.oids, "sent": self.sent})


def _kept_read(path: str) -> dict:
    from . import kept
    got = kept.read_json(path, {})
    return got if isinstance(got, dict) else {}


class _Rewrite:
    """Commits rewritten file by file (`blob(sha, name)` -> another blob id, or None: as it is),
    deterministically: what has no file to change keeps its id, and rewriting back gives the
    original commits exactly (the same trees, times and messages: so the same ids)."""

    def __init__(self, objects, blob, add):
        self.objects, self.blob, self.add = objects, blob, add
        self.trees: dict[bytes, bytes] = {}
        self.commits: dict[bytes, bytes] = {}

    def tree(self, tid: bytes, prefix: str = "") -> bytes:
        from dulwich.objects import Tree
        if tid in self.trees:
            return self.trees[tid]
        new, changed = Tree(), False
        for e in self.objects[tid].items():
            name = prefix + e.path.decode("utf-8", "replace")
            sha = self.tree(e.sha, name + "/") if e.mode & 0o040000 else (self.blob(e.sha, name) or e.sha)
            new.add(e.path, e.mode, sha)
            changed |= sha != e.sha
        if changed:
            self.add(new)
        self.trees[tid] = new.id if changed else tid
        return self.trees[tid]

    def commit(self, sha: bytes) -> bytes:
        from dulwich.objects import Commit
        stack = [sha]
        while stack:
            cur = stack[-1]
            if cur in self.commits:
                stack.pop()
                continue
            c = self.objects[cur]
            todo = [p for p in c.parents if p not in self.commits]
            if todo:
                stack.extend(todo)
                continue
            stack.pop()
            tree, parents = self.tree(c.tree), [self.commits[p] for p in c.parents]
            if tree == c.tree and parents == list(c.parents):
                self.commits[cur] = cur
                continue
            n = Commit()
            n.tree, n.parents, n.author, n.committer = tree, parents, c.author, c.committer
            n.author_time, n.commit_time = c.author_time, c.commit_time
            n.author_timezone, n.commit_timezone = c.author_timezone, c.commit_timezone
            n.encoding, n.message = c.encoding, c.message
            self.add(n)
            self.commits[cur] = n.id
        return self.commits[sha]


def _to_lfs(store, over: int, cache: _LfsCache):
    """The rewriter from checkpoints to what's pushed: files over `over` as LFS pointers. Its
    `big`: {oid: {"blob", "file", "bytes"}} for every big file met."""
    import hashlib
    from dulwich.objects import Blob
    objects = store.repo.object_store
    big: dict[str, dict] = {}

    def blob(sha: bytes, name: str):
        size = object_size(store, sha)
        if size <= over:
            return None
        known = cache.oids.get(sha.decode())
        if not known or known[1] != size:
            h = hashlib.sha256(objects[sha].data)
            known = [h.hexdigest(), size]
            cache.oids[sha.decode()] = known
        big.setdefault(known[0], {"blob": sha, "file": name, "bytes": size})
        ptr = Blob.from_string(lfs_pointer(known[0], size))
        store._add(ptr)
        return ptr.id
    rw = _Rewrite(objects, blob, store._add)
    rw.big = big
    return rw


def _http(timeout: float | None):
    from dulwich.client import default_urllib3_manager
    return default_urllib3_manager(None, timeout=timeout)


def _auth(token: str | None, username: str | None) -> dict:
    if not token:
        return {}
    import base64
    return {"Authorization": "Basic " + base64.b64encode(f"{username or 'x-access-token'}:{token}".encode()).decode()}


def _full_text(files: list[dict]) -> str:
    names = ", ".join(f"{f['file']} ({f['bytes'] / 1024 ** 2:.0f} MB)" for f in files[:2])
    more = f" and {len(files) - 2} more" if len(files) > 2 else ""
    return (f"GitHub's large-file storage for this backup is full, so {names}{more} couldn't go. A data pack on "
            "GitHub (Settings ▸ Billing and plans) makes room; the backup is tried again later. "
            "History on this computer is unaffected.")


def _lfs_batch(pool, base: str, op: str, objs: list[dict], headers: dict) -> list[dict]:
    import json
    r = pool.request("POST", base + "/objects/batch", body=json.dumps(
        {"operation": op, "transfers": ["basic"], "objects": [{"oid": o["oid"], "size": o["size"]} for o in objs]}).encode(),
        headers={**headers, "Accept": _LFS_TYPE, "Content-Type": _LFS_TYPE}, retries=False, redirect=False)
    if r.status in (402, 413, 507) or (r.status == 403 and b"quota" in r.data.lower()):
        raise LargeFilesFull(_full_text(objs))
    if r.status in (401, 403):
        raise HistoryError("GitHub didn't accept the backup's sign-in for its large files.")
    if r.status != 200:
        raise HistoryError("GitHub's large-file storage didn't answer as expected.", detail=f"LFS batch {r.status}")
    got = json.loads(r.data.decode("utf-8"))
    return got.get("objects") or []


def lfs_upload(store, url: str, token: str | None, need: dict[str, dict], *, username: str | None = None,
               timeout: float | None = 60, cache: _LfsCache | None = None, key: str | None = None) -> int:
    """Big files sent to the repository's large-file storage (Git LFS batch API, "basic"
    transfers): only those it doesn't hold (it says so; what it held is remembered, so it isn't
    asked again). LargeFilesFull when its storage or transfer quota is used up. Bytes sent."""
    cache = cache or _LfsCache(store)
    key = key or url_key(url)
    sent = cache.sent.setdefault(key, {})
    todo = [{"oid": oid, "size": info["bytes"], **info} for oid, info in need.items() if oid not in sent]
    if not todo:
        return 0
    pool, headers = _http(timeout), _auth(token, username)
    full, done = [], 0
    for i in range(0, len(todo), 100):
        chunk = todo[i:i + 100]
        by = {o["oid"]: o for o in chunk}
        for obj in _lfs_batch(pool, url, "upload", chunk, headers):
            o = by.get(obj.get("oid"))
            if o is None:
                continue
            if obj.get("error"):
                if obj["error"].get("code") in (402, 413, 507):
                    full.append(o)
                    continue
                raise HistoryError(f"GitHub's large-file storage didn't take {o['file']}.",
                                   detail=f"{obj['error'].get('code')}: {str(obj['error'].get('message'))[:200]}")
            act = obj.get("actions") or {}
            up = act.get("upload")
            if up:
                _go_on(store)   # (between files: each one is whole there or not at all)
                data = store.repo.object_store[o["blob"]].data
                r = pool.request("PUT", up["href"], body=data, retries=False, redirect=False,
                                 headers={**(up.get("header") or {}), "Content-Type": "application/octet-stream"})
                del data
                if r.status in (402, 413, 507) or (r.status == 403 and b"quota" in r.data.lower()):
                    full.append(o)
                    continue
                if r.status not in (200, 201):
                    raise HistoryError(f"GitHub's large-file storage didn't take {o['file']}.", detail=f"LFS upload {r.status}")
                done += o["size"]
            ver = act.get("verify")
            if ver:
                import json
                r = pool.request("POST", ver["href"], body=json.dumps({"oid": o["oid"], "size": o["size"]}).encode(),
                                 headers={**(ver.get("header") or {}), "Accept": _LFS_TYPE, "Content-Type": _LFS_TYPE},
                                 retries=False, redirect=False)
                if r.status != 200:
                    raise HistoryError(f"GitHub's large-file storage didn't confirm {o['file']}.", detail=f"LFS verify {r.status}")
            sent[o["oid"]] = o["size"]
        cache.save()
    if full:
        raise LargeFilesFull(_full_text(full))
    return done


def lfs_download(url: str, token: str | None, objs: list[tuple[str, int]], *, username: str | None = None,
                 timeout: float | None = 60):
    """Big files fetched from the repository's large-file storage, each checked (sha256, size):
    yields (oid, bytes)."""
    import hashlib
    pool, headers = _http(timeout), _auth(token, username)
    want = [{"oid": o, "size": n} for o, n in objs]
    for i in range(0, len(want), 100):
        for obj in _lfs_batch(pool, url, "download", want[i:i + 100], headers):
            if obj.get("error") or not (obj.get("actions") or {}).get("download"):
                raise HistoryError("A big file of this backup isn't in GitHub's large-file storage.")
            dl = obj["actions"]["download"]
            r = pool.request("GET", dl["href"], headers=dl.get("header") or {}, retries=False, redirect=False)
            if r.status != 200 or len(r.data) != obj["size"] or hashlib.sha256(r.data).hexdigest() != obj["oid"]:
                raise HistoryError("A big file of this backup came back damaged; try again.")
            yield obj["oid"], r.data


def lfs_bytes(store, url: str) -> int:
    """How much of the repository's large-file storage this computer has sent (or found there)."""
    return sum(_LfsCache(store).sent.get(url_key(url), {}).values())


# Sending: system git (deltas) or dulwich -------------------------------------------------------------

_GIT_VERSION: dict = {}


def _git_for_push(url: str) -> str | None:
    """git, when it can be used safely: POSIX with posix_spawn (the token goes over a private pipe
    as fd 3), 2.32 or later
    (GIT_CONFIG_GLOBAL: none of the person's own git settings, credential stores included)."""
    if os.name != "posix" or not hasattr(os, "posix_spawn") or not hasattr(os, "POSIX_SPAWN_DUP2"):
        return None
    git = _h.find_git()
    if not git:
        return None
    if git not in _GIT_VERSION:
        import subprocess
        try:
            r = subprocess.run([git, "--version"], capture_output=True, timeout=10, stdin=subprocess.DEVNULL)
            m = re.match(rb"git version (\d+)\.(\d+)", r.stdout)
            _GIT_VERSION[git] = (int(m.group(1)), int(m.group(2))) if m else (0, 0)
        except (OSError, ValueError, Exception):   # noqa: BLE001
            _GIT_VERSION[git] = (0, 0)
    return git if _GIT_VERSION[git] >= (2, 32) else None


def _scrub(text: str, token: str | None) -> str:
    if token:
        text = text.replace(token, "…")
    return re.sub(r"(://)[^/@\s]*@", r"\1", text)


def technical(exc, token: str | None = None) -> str:
    """Why something failed, as git, dulwich or the network put it, for the app's log only: the
    error's kind, its words and its `detail`, with no token in it and every web address cut to its
    host (a backup's address names the document)."""
    text = str(exc)
    detail = getattr(exc, "detail", None)
    if detail and detail not in text:
        text = f"{text} [{detail}]"
    text = _scrub(f"{type(exc).__name__}: {text}", token)
    return re.sub(r"\b([a-z][a-z0-9+.-]*://[^/\s'\"]+)[^\s'\"]*", r"\1/…", text)[:1000]


def plain_failure(exc) -> str:
    """What the person is told when a backup couldn't be sent or brought back: a HistoryError's own
    words; anything else (git's, dulwich's or the network's own text: branch names, addresses,
    paths) said plainly, the technical reason left to the log (`technical`)."""
    if isinstance(exc, HistoryError):
        return str(exc)
    from dulwich.errors import GitProtocolError, HangupException, NotGitRepository
    try:
        from dulwich.client import HTTPUnauthorized
    except ImportError:   # (an older dulwich)
        HTTPUnauthorized = ()   # noqa: N806
    text = str(exc).lower()
    if isinstance(exc, TimeoutError) or "timed out" in text or "timeout" in type(exc).__name__.lower():
        return "GitHub took too long to answer."
    if (HTTPUnauthorized and isinstance(exc, HTTPUnauthorized)) or re.search(r"\b(401|403)\b", text):
        return "GitHub didn't accept the sign-in for this backup. Sign in to GitHub again (Settings ▸ History)."
    if isinstance(exc, NotGitRepository) or re.search(r"\b404\b", text):
        return "The private backup on GitHub couldn't be found (deleted or renamed there?)."
    if isinstance(exc, (HangupException, ConnectionError, OSError)) or type(exc).__module__.startswith("urllib3"):
        return "GitHub couldn't be reached; check the internet connection."
    if isinstance(exc, GitProtocolError):
        return "GitHub didn't answer as expected."
    return "Something went wrong talking to GitHub."


# The credential helper git runs for the backup's host, under its /bin/sh (dash on Linux, so
# POSIX sh only: fd 3, never above 9). It answers "get" with what's waiting on fd 3: a pipe this
# process wrote the name and token into and closed before git started.
CREDENTIAL_HELPER = '!f() { test "$1" = get && cat <&3; }; f'


def _spawn(cmd: list[str], env: dict, payload: bytes | None, timeout: float,
           stop: threading.Event | None = None) -> tuple[int, bytes, bytes]:
    """cmd run with stdin empty, stdout and stderr read, and (payload) a pipe holding payload as its
    fd 3, wherever the pipe is in this process: posix_spawn's dup2 sets that up in the child only
    (safe beside other threads; nothing else of this process's is handed on: Python's files are
    not inheritable). (returncode, stdout, stderr); TimeoutExpired after `timeout`, Stopped when
    `stop` is set (the app closing), git killed either way."""
    import fcntl
    import selectors
    import signal
    import subprocess

    def high(fd: int) -> int:   # (above 9: never one of the child's 0-3 before they're set up)
        n = fcntl.fcntl(fd, fcntl.F_DUPFD_CLOEXEC, 10)
        os.close(fd)
        return n
    out_r, out_w = os.pipe()
    err_r, err_w = os.pipe()
    out_w, err_w = high(out_w), high(err_w)
    acts = [(os.POSIX_SPAWN_OPEN, 0, os.devnull, os.O_RDONLY, 0),
            (os.POSIX_SPAWN_DUP2, out_w, 1), (os.POSIX_SPAWN_DUP2, err_w, 2)]
    tok = None
    try:
        if payload is not None:
            tok_r, tok_w = os.pipe()
            try:
                os.write(tok_w, payload)
            finally:
                os.close(tok_w)
            tok = high(tok_r)
            acts.append((os.POSIX_SPAWN_DUP2, tok, 3))
        pid = os.posix_spawn(cmd[0], cmd, env, file_actions=acts)
    except BaseException:
        for fd in (out_r, err_r):
            os.close(fd)
        raise
    finally:
        for fd in (out_w, err_w, tok):
            if fd is not None:
                os.close(fd)
    bufs = {out_r: bytearray(), err_r: bytearray()}
    sel = selectors.DefaultSelector()
    for fd in bufs:
        sel.register(fd, selectors.EVENT_READ)
    deadline = time.monotonic() + timeout
    try:
        while sel.get_map():
            left = deadline - time.monotonic()
            stopped = stop is not None and stop.is_set()
            if left <= 0 or stopped:
                os.kill(pid, signal.SIGKILL)
                os.waitpid(pid, 0)
                if stopped:
                    raise _h.Stopped(BACKUP_STOPPED)
                raise subprocess.TimeoutExpired(cmd[:1], timeout)
            for key, _ in sel.select(min(left, 0.1)):
                chunk = os.read(key.fd, 65536)
                if chunk:
                    bufs[key.fd] += chunk
                else:
                    sel.unregister(key.fd)
        _, status = os.waitpid(pid, 0)
    finally:
        sel.close()
        for fd in bufs:
            os.close(fd)
    return os.waitstatus_to_exitcode(status), bytes(bufs[out_r]), bytes(bufs[err_r])


def _git_push(store, git: str, url: str, token: str | None, username: str | None,
              changes: dict[bytes, tuple[bytes, bytes]], timeout: float | None) -> None:
    """git push of the changed refs ({name: (as seen there, new)}), each with --force-with-lease
    on what was seen (the same lease as dulwich's). The token reaches git only through
    CREDENTIAL_HELPER reading fd 3 (`_spawn`), scoped to the repository's host: never in argv, the
    URL, the environment, a file, nor git's or the person's config (GIT_CONFIG_GLOBAL / NOSYSTEM
    keep their credential stores out)."""
    env = {k: v for k, v in os.environ.items() if not k.startswith(("GIT_", "SSH_ASKPASS", "GCM_"))}
    env.update(GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull, GIT_TERMINAL_PROMPT="0", LC_ALL="C",
               GCM_INTERACTIVE="never")
    args = [git, "-c", "safe.directory=*", "-c", "credential.helper=", "-c", "core.askPass=",
            "-c", "pack.windowMemory=256m", "-c", "pack.threads=1", "-c", "core.bigFileThreshold=" + _h.COMPACT_BIG,
            "-c", "http.followRedirects=false", "-c", "push.useForceIfIncludes=false"]
    payload = None
    if token and url.startswith(("http://", "https://")):
        payload = f"username={username or 'x-access-token'}\npassword={token}\n".encode()
        host = re.match(r"^(https?://[^/]+)", url_key(url)).group(1)
        args += ["-c", f"credential.{host}.helper={CREDENTIAL_HELPER}"]
    cmd = args + ["--git-dir", store.repo.path, "push", "--porcelain", "--no-verify", url_key(url)]
    for name, (old, new) in sorted(changes.items()):
        cmd.append(f"--force-with-lease={name.decode()}:{'' if old == ZERO else old.decode()}")
        cmd.append(f":{name.decode()}" if new == ZERO else f"{new.decode()}:{name.decode()}")
    rc, raw_out, raw_err = _spawn(cmd, env, payload, timeout or _h.COMPACT_TIMEOUT, getattr(store, "stopping", None))
    out = raw_out.decode("utf-8", "replace")
    if rc != 0 or any(line.startswith("!") for line in out.splitlines()):
        why = _scrub((raw_err.decode("utf-8", "replace") + out).strip(), token)
        why = why if len(why) <= 600 else why[:300] + " … " + why[-300:]   # (git's reason is often first, the refs last)
        if "stale info" in why:   # (the lease: it changed there after it was looked at)
            raise HistoryError("The backup on GitHub changed while sending; it's tried again later.", detail=why)
        raise HistoryError("The backup couldn't be sent to GitHub.", detail=f"git {rc}: {why}")   # (git's words: the log's)


def _dulwich_push(store, url: str, token: str | None, username: str | None,
                  changes: dict[bytes, tuple[bytes, bytes]], timeout: float | None) -> int:
    client, path = _client(url, token, username, timeout)
    told = {}

    def update_refs(there_all):
        for name, (old, _) in changes.items():   # (the lease: as seen, or nothing is sent)
            if (there_all.get(name) or ZERO) != old:
                raise HistoryError("The backup on GitHub changed while sending; it's tried again later.")
        return {name: new for name, (_, new) in changes.items()}

    def pack(have, want, *, ofs_delta=False, progress=None):
        objects = store.repo.object_store   # (what's there that isn't History's, unknown here: not a base)
        count, records = objects.generate_pack_data({h for h in have if h in objects}, want,
                                                    ofs_delta=ofs_delta, progress=progress)
        told["objects"] = count

        def each():   # (stopped part way: the pack is never whole, so GitHub moves no branch)
            for r in records:
                _go_on(store)
                yield r
        return count, each()
    result = client.send_pack(path, update_refs, pack)
    errors = {k: v for k, v in (getattr(result, "ref_status", None) or {}).items() if v}
    if errors:   # (git's reasons, by branch: the log's)
        raise HistoryError("GitHub didn't take the backup.",
                           detail="; ".join(f"{k.decode('utf-8', 'replace')}: {v}" for k, v in sorted(errors.items()))[:300])
    return told.get("objects", 0)


def _remote_refs(url: str, token: str | None, username: str | None, timeout: float | None) -> dict[bytes, bytes]:
    client, path = _client(url, token, username, timeout)
    got = client.get_refs(path)
    refs = getattr(got, "refs", got)
    return {k: v for k, v in refs.items() if v and v != ZERO and _ours(k)}


def _pushed_prefix(doc: str) -> bytes:
    return f"refs/pushed/{doc}/".encode()


def _hold_sending(store, doc: str, key: str, pushed: dict[bytes, bytes]) -> None:
    """What's about to be sent, held here (refs/pushed/<doc>/sending/…, and the record's
    "sending") until the backup is noted: should the app stop, or the connection time out, after
    GitHub took it, the next backup finds it there as this computer's own (`_lease_problem`), even
    once thinning and upkeep have dropped it here. One that never arrived is let go by the next
    backup that reaches GitHub (`_keep_pushed`), so it holds nothing back for long. Under the lock."""
    prefix = _pushed_prefix(doc) + b"sending/"
    want = {prefix + k[len(b"refs/"):]: v for k, v in pushed.items()}
    for k in list(store.repo.refs.as_dict()):
        if k.startswith(prefix) and k not in want:
            store._ref("remove_if_equals", k, None)
    for k, v in want.items():
        store._ref("set_if_equals", k, None, v)
    rec = store._need(doc)
    rec["backup"] = {**(rec.get("backup") or {}), "sending": {"url": key, "refs": {k.decode(): v.decode() for k, v in pushed.items()}}}
    store._save_record(rec)


def _keep_pushed(store, doc: str, pushed: dict[bytes, bytes]) -> None:
    """What the backup holds kept here too (refs/pushed/<doc>/…: its rewritten checkpoints, so a
    lease and a restore still find them after upkeep); what was held while sending goes."""
    prefix = _pushed_prefix(doc)
    want = {prefix + k[len(b"refs/"):]: v for k, v in pushed.items()}
    for k, v in store.repo.refs.as_dict().items():
        if k.startswith(prefix) and k not in want:
            store._ref("remove_if_equals", k, None)
    for k, v in want.items():
        store._ref("set_if_equals", k, None, v)


def backup(store, doc: str, url: str, token: str | None = None, *, username: str | None = None,
           now: float | None = None, timeout: float | None = 60, lfs: str | None = None,
           lfs_over: int | None = None, use_git: bool = True) -> dict:
    """The document's history sent to its repository (url: https://github.com/<who>/<repo>.git, or
    a folder for tests; token: the app's, used for this only, never kept). Files over LFS_OVER go
    to its large-file storage first (lfs: its address, `lfs_url(url)` by default), the pushed
    checkpoints holding pointers to them; the store here isn't changed (its checkpoints rewritten
    for the push only, the same way each time). Sent by the system's git where it's safe
    (`_git_for_push`: differences between similar figures), else dulwich. Only what's changed is
    sent. BackupRefused when it mustn't be; LargeFilesFull, network errors when it couldn't be:
    either way the repository's branches are as they were. {"sent": refs changed, "lfs": bytes
    sent to large-file storage, "by": "git" | "dulwich" | None, "unchanged"}."""
    now = time.time() if now is None else now
    over = LFS_OVER if lfs_over is None else lfs_over
    _go_on(store)
    refs = _snapshot(store, doc)
    cache = _LfsCache(store)
    try:
        local = {remote_name(doc, n): s for n, s in refs.items() if remote_name(doc, n)}
        rw = _to_lfs(store, over, cache)
        pushed = {name: rw.commit(sha) for name, sha in local.items()}
        cache.save()
        rec = store._need(doc)
        state = rec.get("backup") or {}
        key = url_key(url)
        lease = state.get("refs") if state.get("url") == key else None
        sending = (state.get("sending") or {}).get("refs") if (state.get("sending") or {}).get("url") == key else None
        hexed = {k.decode(): v.decode() for k, v in pushed.items()}
        if lease is not None and lease == hexed and state.get("last_ok") and 0 <= now - state["last_ok"] < 86400:
            return {"sent": 0, "lfs": 0, "by": None, "unchanged": True}   # (as sent today: GitHub not asked;
            # a day on it's asked again, so a repository emptied or deleted there is filled again)
        _go_on(store)
        there = _remote_refs(url, token, username, timeout)
        _go_on(store)
        problem = _lease_problem(store, doc, there, lease, pushed, sending)
        if problem:
            raise BackupRefused(problem)
        sent_lfs = lfs_upload(store, lfs or lfs_url(url), token, rw.big, username=username, timeout=timeout,
                              cache=cache, key=key) if rw.big else 0
        new = {k: ZERO for k in there if k not in pushed}
        new.update(pushed)
        changes = {k: (there.get(k, ZERO), v) for k, v in new.items() if there.get(k, ZERO) != v}
        by = None
        _go_on(store)
        if changes:
            with store._locked():   # (held until noted below: see _hold_sending)
                _hold_sending(store, doc, key, pushed)
            git = _git_for_push(url) if use_git else None
            if git:
                _git_push(store, git, url, token, username, changes, timeout)
                by = "git"
            else:
                _dulwich_push(store, url, token, username, changes, timeout)
                by = "dulwich"
        with store._locked():   # (sent: remembered, whatever else is happening, never left out)
            _keep_pushed(store, doc, pushed)
            rec = store._need(doc)
            rec["backup"] = {**(rec.get("backup") or {}), "url": key, "refs": hexed, "last_ok": now,
                             "local": {k.decode(): v.decode() for k, v in local.items()}, "sending": None,
                             "last_error": None, "error_t": None, "next_try": None, "too_big": None, "refused": None}
            store._save_record(rec)
        return {"sent": len(changes), "lfs": sent_lfs, "by": by, "unchanged": False}
    finally:
        _release(store)


def note_failure(store, doc: str, exc: Exception, now: float | None = None) -> dict:
    """A backup that couldn't be made remembered for the panel and tried again later
    (RETRY_AFTER; one refused stays refused until something changes)."""
    now = time.time() if now is None else now
    with store._locked():
        rec = store._need(doc)
        st = dict(rec.get("backup") or {})
        st.update(last_error=plain_failure(exc)[:500], error_t=now, next_try=now + RETRY_AFTER,
                  refused=isinstance(exc, BackupRefused), too_big=getattr(exc, "files", None))
        rec["backup"] = st
        store._save_record(rec)
        return st


def backup_state(store, doc: str) -> dict:
    """What the panel shows: {"last_ok", "last_error", "error_t", "next_try", "refused", "too_big",
    "url", "lfs_bytes": large-file storage this document's backup uses} (no token, nor what was
    sent)."""
    rec = store.record(doc) or {}
    st = rec.get("backup") or {}
    out = {k: st.get(k) for k in ("url", "last_ok", "last_error", "error_t", "next_try", "refused", "too_big")}
    out["lfs_bytes"] = lfs_bytes(store, st["url"]) if st.get("url") else 0
    return out


def restore_backup(store, url: str, token: str | None = None, *, username: str | None = None,
                   label: str = "from backup", now: float | None = None, timeout: float | None = 60,
                   lfs: str | None = None) -> dict:
    """A document's backup brought in (onto a new computer, or this one after another computer
    backed up): fetched into scratch, its big files fetched from large-file storage and put back
    in place of their pointers (byte for byte: the checkpoints come back with the ids they had),
    checked, moved in, joined (`Store.join`'s answer). What it held is remembered as sent, so the
    next backup goes ahead."""
    from dulwich.objects import Blob
    client, path = _client(url, token, username, timeout)
    scratch, spath = _scratch(store)
    try:
        def wants(refs, depth=None, **_):
            return sorted({s for n, s in refs.items() if _ours(n) and s and s != ZERO})
        _go_on(store, RESTORE_STOPPED)
        got = client.fetch(path, scratch, determine_wants=wants)
        _go_on(store, RESTORE_STOPPED)   # (nothing of it in the store yet: the scratch goes)
        there = {n: s for n, s in got.refs.items() if _ours(n) and s and s != ZERO}
        meta = there.get(b"refs/history/meta")
        record = _record_json(scratch, meta) if meta else None
        doc = (record or {}).get("id")
        if not isinstance(doc, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,63}", doc):
            raise HistoryError("That backup doesn't hold a document's history.")
        objects = scratch.object_store
        pointers: dict[bytes, tuple[str, int]] = {}

        def find(sha: bytes, name: str):   # (first pass: which files are pointers)
            if object_size(objects, sha) <= 512:
                p = parse_pointer(objects[sha].data)
                if p:
                    pointers[sha] = p
            return None
        seen = _Rewrite(objects, find, objects.add_object)
        for sha in there.values():
            seen.commit(sha)
        real: dict[str, bytes] = {}
        if pointers:
            cache = _LfsCache(store)
            sent = cache.sent.setdefault(url_key(url), {})
            for oid, data in lfs_download(lfs or lfs_url(url), token, sorted(set(pointers.values())),
                                          username=username, timeout=timeout):
                _go_on(store, RESTORE_STOPPED)
                b = Blob.from_string(data)
                objects.add_object(b)
                real[oid] = b.id
                cache.oids[b.id.decode()] = [oid, len(data)]
                sent[oid] = len(data)
                del data, b
            cache.save()
        back = _Rewrite(objects, lambda sha, name: real[pointers[sha][0]] if sha in pointers else None, objects.add_object)
        refs = {f"refs/docs/{doc}/{local_name(n)}".encode(): back.commit(s) for n, s in there.items()}
        st = (store.record(doc) or {}).get("backup") or {}
        synced = {local_name(k.encode())[2:]: v.encode() for k, v in (st.get("local") or {}).items()
                  if st.get("url") == url_key(url) and (local_name(k.encode()) or "").startswith("v/")}
        _go_on(store, RESTORE_STOPPED)
        joined = _join_from(store, scratch, doc, refs, label, now, synced)
        with store._locked():
            if any(s not in store.repo.object_store for s in there.values()):
                _take_in(store, scratch)
            _keep_pushed(store, doc, there)
            rec = store._need(doc)
            rec["backup"] = {**(rec.get("backup") or {}), "url": url_key(url), "sending": None,
                             "refs": {k.decode(): v.decode() for k, v in there.items()},
                             "local": {n.decode(): refs[f"refs/docs/{doc}/{local_name(n)}".encode()].decode() for n in there}}
            store._save_record(rec)
        return joined
    finally:
        scratch.close()
        _rmtree(spath)


_running: set = set()
_running_lock = threading.Lock()


def claim(doc: str) -> bool:
    """One backup of a document at a time (False: one is running)."""
    with _running_lock:
        if doc in _running:
            return False
        _running.add(doc)
        return True


def done(doc: str) -> None:
    with _running_lock:
        _running.discard(doc)
