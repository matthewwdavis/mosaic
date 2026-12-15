"""What the apps' kept copies (recovery copies, their history, earlier versions) are built from.

Each app keeps its copies in its own form (mosaic: slim mosaic documents by the document's path;
prose: the saved parts by the document's id), so those stay in the apps. What they share is here:

- files kept **once each**, named by their content (sha256.ext): put into a folder as hard links
  where the disk allows (no room of their own while the original is there, and they stay when it
  isn't), else as copies written whole or not at all (link, link_all, copy_stream);
- **sweeping** the ones nothing uses any more, and the room a folder takes (sweep, tree_bytes);
- which copies to **keep as they age** (thin: all from the last hour, then one an hour, a day, a
  week, a month);
- small JSON files written whole or not at all (write_json, read_json), and any file so
  (write_bytes, write_text);
- on Windows, a file someone else has open just then (a virus scanner, the search indexer, the
  app's other process reading it) waited for a moment instead of failing: moved into place
  (replace), removed (remove, discard, rmtree) or read (read_bytes);
- one name for a file however it's spelled (same_path, path_key);
- **who has a folder open** (OwnerLocks): a lock the system frees however the app stops, so a
  folder whose lock is free was left by a crash.
"""
from __future__ import annotations

import datetime as _dt
import hashlib
import json
import os
import shutil
import threading
import time

from .oslock import try_lock, unlock

HOUR, DAY = 3600, 86400


# Small files ------------------------------------------------------------------------------------

REPLACE_WAIT = 2.0   # s a move into place is tried again on Windows while the file is open elsewhere
ON_WINDOWS = os.name == "nt"   # (tests set it: Windows' refusals made on any system)


def replace(src: str, dest: str, wait: float = REPLACE_WAIT) -> None:
    """os.replace, tried again for up to `wait` seconds when Windows refuses it because someone
    (another thread reading it, a virus scanner, the search indexer) has dest open just then."""
    deadline = time.monotonic() + wait
    while True:
        try:
            os.replace(src, dest)
            return
        except PermissionError as exc:
            if not _held(exc) or time.monotonic() > deadline:
                raise
            time.sleep(0.02)


def again_while_held(fn, *args, wait: float = REPLACE_WAIT):
    """fn(*args), called again for up to `wait` seconds while Windows refuses a file it moves into
    place because someone has that file open just then. Only for a step that changed nothing when
    it was refused, so trying it again is the same step: git's compare-and-set of a ref (dulwich
    moves the ref's lock file over the ref, and takes the lock away when that's refused)."""
    deadline = time.monotonic() + wait
    while True:
        try:
            return fn(*args)
        except PermissionError as exc:
            if not _held(exc) or time.monotonic() > deadline:
                raise
            time.sleep(0.02)


def remove(path: str, wait: float = REPLACE_WAIT) -> None:
    """os.remove, tried again for up to `wait` seconds when Windows refuses it because someone has
    the file open just then (as replace); a file already gone is no trouble."""
    deadline = time.monotonic() + wait
    while True:
        try:
            os.remove(path)
            return
        except FileNotFoundError:
            return
        except PermissionError as exc:
            if not _held(exc) or time.monotonic() > deadline:
                raise
            time.sleep(0.02)


def _held(exc: OSError) -> bool:
    """Whether an error is Windows saying someone has the file open just then (WinError 5, Access
    is denied, or 32, a sharing violation; 5 is also what a file being deleted answers)."""
    return (ON_WINDOWS or os.name == "nt") and isinstance(exc, PermissionError)


def discard(path: str, wait: float = REPLACE_WAIT) -> bool:
    """A file of the app's own that should go (a part-written copy, a scratch file) removed as
    remove() does, but never an error: one still held after the wait is left for later. Whether it
    is gone."""
    try:
        remove(path, wait)
        return True
    except OSError:
        return not os.path.lexists(path)


def rmtree(path: str, wait: float = REPLACE_WAIT) -> None:
    """A folder removed with what's in it, each file tried again for up to `wait` seconds while
    Windows says someone has it open (as remove), read-only ones too (git's objects are; Windows
    won't delete them otherwise). A folder already gone is no trouble; what still can't go raises."""
    deadline = time.monotonic() + wait

    def again(func, p, exc):
        exc = exc if isinstance(exc, BaseException) else exc[1]   # (onerror's exc_info, before 3.12)
        if isinstance(exc, FileNotFoundError):
            return
        while True:
            try:
                for q in (os.path.dirname(p), p):   # (Windows: the file read-only; POSIX: its folder)
                    if os.path.exists(q) and not os.access(q, os.W_OK):
                        os.chmod(q, 0o700)
                func(p)
                return
            except FileNotFoundError:
                return
            except PermissionError as err:
                if not _held(err) or time.monotonic() > deadline:
                    raise
                time.sleep(0.02)
    if not os.path.lexists(path):
        return
    import sys
    shutil.rmtree(path, **({"onexc": again} if sys.version_info >= (3, 12) else {"onerror": again}))


def write_bytes(path: str, data: bytes, fsync: bool = False, wait: float = REPLACE_WAIT) -> None:
    """A file written beside itself first, then moved into place (never half a file; replace, so
    tried again on Windows while someone has it open). The part-written file never stays behind."""
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    tmp = f"{path}.{os.getpid()}.{threading.get_ident()}.tmp"
    try:
        with open(tmp, "wb") as fh:
            fh.write(data)
            if fsync:
                fh.flush()
                os.fsync(fh.fileno())
        replace(tmp, path, wait)
    except BaseException:
        try:
            remove(tmp)
        except OSError:
            pass
        raise


def write_text(path: str, text: str, encoding: str = "utf-8", newline: str | None = "\n", fsync: bool = False,
               wait: float = REPLACE_WAIT) -> None:
    """Text written as write_bytes writes (newline as open() takes it: "\n" by default, the same file
    on every system, as "" is; None: the system's own)."""
    if newline not in ("\n", ""):
        text = text.replace("\n", os.linesep if newline is None else newline)
    write_bytes(path, text.encode(encoding), fsync=fsync, wait=wait)


def read_bytes(path: str, wait: float = REPLACE_WAIT) -> bytes:
    """A file's bytes, tried again for up to `wait` seconds while Windows refuses to open it (it is
    being replaced or deleted that moment: a file another program is moving into place answers
    Access is denied). Other errors (not there) raise at once."""
    deadline = time.monotonic() + wait
    while True:
        try:
            with open(path, "rb") as fh:
                return fh.read()
        except PermissionError as exc:
            if not _held(exc) or time.monotonic() > deadline:
                raise
            time.sleep(0.02)


def write_json(path: str, data, indent: int | None = None, fsync: bool = False) -> None:
    """A JSON file written beside itself first, then moved into place (never half a file).
    fsync: on the disk before it takes the old one's place (so a power cut can't leave it empty)."""
    tmp = f"{path}.{os.getpid()}.{threading.get_ident()}.tmp"
    try:
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump(data, fh, ensure_ascii=False, indent=indent)
            if fsync:
                fh.flush()
                os.fsync(fh.fileno())
        replace(tmp, path)
    except BaseException:
        try:
            remove(tmp)
        except OSError:
            pass
        raise


def read_json(path: str, default=None):
    """A JSON file's contents; `default` when it isn't there or can't be read."""
    try:
        return json.loads(read_bytes(path).decode("utf-8"))
    except (OSError, ValueError):
        return default


# One name for a file -----------------------------------------------------------------------------

def same_path(path: str) -> str:
    """A path as one spelling: absolute, links followed, and case folded where the system does."""
    return os.path.normcase(os.path.realpath(os.path.abspath(os.path.expanduser(path))))


def path_key(path: str) -> str:
    """A short folder name for a file, the same however its path is spelled."""
    return hashlib.sha1(same_path(path).encode("utf-8")).hexdigest()[:16]   # noqa: S324 (a name, not a secret)


def safe_name(name: str) -> bool:
    """A plain file name: no folders, not hidden."""
    return bool(name) and "/" not in name and "\\" not in name and not name.startswith(".") and name == os.path.basename(name)


# Files kept once each ----------------------------------------------------------------------------

def link(src: str, dest: str, size: int | None = None) -> bool:
    """Put src at dest as a hard link, else a copy (written beside it, then moved into place).
    Left alone if dest is there; False if src isn't a file (or, given `size`, isn't that size)."""
    if os.path.exists(dest):
        return True
    try:
        if not os.path.isfile(src) or (size is not None and os.path.getsize(src) != size):
            return False
    except OSError:
        return False
    os.makedirs(os.path.dirname(dest) or ".", exist_ok=True)
    try:
        os.link(src, dest)
        return True
    except FileExistsError:
        return True
    except OSError:   # (a disk without hard links, or another disk)
        pass
    tmp = f"{dest}.{os.getpid()}.tmp"
    try:
        shutil.copyfile(src, tmp)
        replace(tmp, dest)
    except BaseException:
        try:
            os.remove(tmp)
        except OSError:
            pass
        raise
    return True


def copy_stream(src, dest: str) -> None:
    """An open file's bytes written to dest, whole or not at all."""
    os.makedirs(os.path.dirname(dest) or ".", exist_ok=True)
    tmp = f"{dest}.{os.getpid()}.tmp"
    try:
        with open(tmp, "wb") as out:
            shutil.copyfileobj(src, out)
        replace(tmp, dest)
    except BaseException:
        try:
            os.remove(tmp)
        except OSError:
            pass
        raise


def link_all(src_dir: str, names, dst_dir: str) -> None:
    """Files from one folder into another by name (link). Ones already there are left; names
    that aren't plain file names are skipped."""
    os.makedirs(dst_dir, exist_ok=True)
    for name in set(names or []):
        if safe_name(name):
            link(os.path.join(src_dir, name), os.path.join(dst_dir, name))


def sweep(folder: str, used, grace: float = 0) -> int:
    """Remove the files under `folder` whose names aren't in `used` (ones newer than `grace`
    seconds wait: what uses them may be on its way). How many went."""
    used, now, gone = set(used), time.time(), 0
    for where, _, names in os.walk(folder):
        for n in names:
            if n in used:
                continue
            p = os.path.join(where, n)
            try:
                st = os.stat(p)
                if now - max(st.st_ctime, st.st_mtime) > grace:
                    os.remove(p)
                    gone += 1
            except OSError:
                pass
    return gone


def tree_bytes(folder: str) -> int:
    """The bytes of the files under a folder."""
    total = 0
    for where, _, names in os.walk(folder):
        for n in names:
            try:
                total += os.path.getsize(os.path.join(where, n))
            except OSError:
                pass
    return total


# Which copies to keep as they age ------------------------------------------------------------------

def thin(items: list[dict], now: float, time_key: str = "t", keep_key: str = "label") -> list[dict]:
    """Which copies to keep (newest first): every one from the last hour, then the newest of each
    hour for a day, of each day for a month, of each week for a year, of each month after. One
    with a value under keep_key (a name someone gave it) is kept whatever its age."""
    out, taken = [], set()
    for e in sorted(items, key=lambda e: e[time_key], reverse=True):
        age = now - e[time_key]
        if age < HOUR or e.get(keep_key):
            out.append(e)
            continue
        when = _dt.datetime.fromtimestamp(e[time_key])
        if age < DAY:
            bucket = ("hour", when.strftime("%Y%m%d%H"))
        elif age < 30 * DAY:
            bucket = ("day", when.strftime("%Y%m%d"))
        elif age < 365 * DAY:
            year, week, _ = when.isocalendar()
            bucket = ("week", f"{year}-{week}")
        else:
            bucket = ("month", when.strftime("%Y%m"))
        if bucket not in taken:
            taken.add(bucket)
            out.append(e)
    return out


# Who has a folder open -----------------------------------------------------------------------------

class OwnerLocks:
    """Locks on folders this app has open (a file owner.lock in each), held while it runs. The
    lock is the operating system's, so it frees itself however the app stops; process ids, which
    systems reuse, aren't trusted."""

    NAME = "owner.lock"

    def __init__(self):
        self.held: dict[str, int] = {}   # folder -> its open lock file
        self.guard = threading.Lock()

    def take(self, folder: str) -> bool:
        """Take a folder's lock (kept until release or exit). False if another running app has it."""
        with self.guard:
            if folder in self.held:
                return True
            fd = os.open(os.path.join(folder, self.NAME), os.O_RDWR | os.O_CREAT, 0o600)
            if not try_lock(fd):
                os.close(fd)
                return False
            self.held[folder] = fd
            return True

    def release(self, folder: str) -> None:
        with self.guard:
            fd = self.held.pop(folder, None)
        if fd is not None:
            os.close(fd)   # (closing the file frees the lock)

    def mine(self, folder: str) -> bool:
        return folder in self.held

    def free(self, folder: str) -> bool:
        """Whether nobody has the folder open: not this app, and no other running one."""
        if folder in self.held:
            return False
        try:
            fd = os.open(os.path.join(folder, self.NAME), os.O_RDWR | os.O_CREAT, 0o600)
        except OSError:
            return False
        try:
            if not try_lock(fd):
                return False
            unlock(fd)
            return True
        finally:
            os.close(fd)
