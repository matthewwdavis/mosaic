"""History's pictures: small drawings of what checkpoints hold (a page), kept so that each is drawn
once, and gone as soon as the checkpoints they show are.

The app draws them and says which checkpoint each is of; this keeps the files, under names made from
what a picture is drawn from (so checkpoints that look the same share one), and a list of the
checkpoints that have used each (shown.json, beside them). A picture shows a page of a document that
may not be published, so none outlives its checkpoints:

- `sweep` removes each picture no checkpoint still listed in History has used: HistoryService calls
  it as checkpoints go (deleted, thinned out, a draft or a whole history deleted), and once as the
  app starts, for whatever a crash or an earlier version left. A checkpoint sharing a picture that
  was never asked for with it isn't in the list: the picture is drawn again when it is, nothing lost.
- `keep` keeps none for a checkpoint that went while its picture was being drawn;
- `clear` removes them all (the person's switch, Settings ▸ History, turned off: `wanted`).
"""
from __future__ import annotations

import os
import threading
import time
from contextlib import contextmanager

from . import kept as _kept
from .oslock import try_lock, unlock

LIST = "shown.json"      # {picture's name: ["<document>/<checkpoint>" that has used it]}
LOCK = "lock"
LOCK_WAIT = 5.0          # s another process using the pictures is waited for (then: gone on without)
TRIM_EVERY = 60          # s between looks at how much room they take


class Pictures:
    """One app's pictures, in a folder of their own (nothing else is kept there). Safe to use from
    several threads and processes."""

    def __init__(self, folder: str, listed, wanted=None, note=None, max_mb: float | None = None, keep_mb: float | None = None):
        """listed(doc): the checkpoints History lists of a document (a set of ids; empty: none, or no
        such document); an error: not known just now, so its pictures stay. wanted(): whether
        pictures are kept at all. note(text): a line in the app's log. max_mb, keep_mb: past
        max_mb, the least recently used go until keep_mb are left (None: no limit)."""
        self.folder = folder
        self._listed, self._wanted, self._note = listed, wanted, note
        self.max_mb, self.keep_mb = max_mb, keep_mb if keep_mb is not None else max_mb
        self._guard = threading.RLock()
        self._trimmed = 0.0
        self._fd: int | None = None   # (the lock file, while this process has it)

    def wanted(self) -> bool:
        return self._wanted is None or bool(self._wanted())

    def path(self, name: str) -> str:
        """Where the picture called `name` is ("<name>.png", in a folder of its own when "a/b.png")."""
        return os.path.join(self.folder, *name.split("/"))

    # Whose a picture is ---------------------------------------------------------------------------

    @staticmethod
    def of(doc: str, cid: str) -> str:
        """A checkpoint, as who has used a picture."""
        return f"{doc}/{cid}"

    # Keeping and finding ---------------------------------------------------------------------------

    def find(self, name: str, who: str) -> str | None:
        """The picture kept under this name, now used by `who` too: its path, or None (not kept, or
        `who` is a checkpoint History doesn't list)."""
        with self._locked():
            path = self.path(name)
            if not os.path.isfile(path) or not self._may(who):
                return None
            shown = self._read()
            if who not in shown.setdefault(name, []):
                shown[name].append(who)
                self._write(shown)
            try:
                os.utime(path)   # (used now: kept longest)
            except OSError:      # (open elsewhere, on Windows: it only looks a little older)
                pass
            return path

    def keep(self, name: str, who: str, data: bytes) -> str | None:
        """A picture just drawn for `who`, kept: its path. None, and nothing kept, when `who` is a
        checkpoint that has gone since, or pictures were turned off meanwhile."""
        with self._locked():
            if not self._may(who):
                return None
            path = self.path(name)
            shown = self._read()   # (listed first: a picture in the list with no file is harmless)
            if who not in shown.setdefault(name, []):
                shown[name].append(who)
                self._write(shown)
            _kept.write_bytes(path, data)
            if self.max_mb and time.time() - self._trimmed > TRIM_EVERY:
                self._trimmed = time.time()
                self.trim()
            return path

    def _may(self, who: str) -> bool:
        if not self.wanted():
            return False
        doc, _, cid = who.partition("/")
        return cid in self._listed(doc)

    # Removing ---------------------------------------------------------------------------------------

    def sweep(self, docs=None) -> int:
        """The pictures nobody uses any more removed, at once: those only of checkpoints History no
        longer lists (of these documents; None: of any), and any that aren't in the list at all. With
        pictures turned off, all of them. How many went."""
        if not os.path.isdir(self.folder):
            return 0
        if not self.wanted():
            return self.clear()
        with self._locked():
            shown, now, known = self._read(), {}, {}
            for name, users in shown.items():
                left = [w for w in users if self._still(w, docs, known)]
                if left and os.path.isfile(self.path(name)):
                    now[name] = left
            if now != shown:
                self._write(now)
            return self._remove_but(now)

    def _still(self, who: str, docs, known: dict) -> bool:
        doc, _, cid = who.partition("/")
        if docs is not None and doc not in docs:
            return True
        if doc not in known:
            try:
                known[doc] = self._listed(doc)
            except Exception as exc:   # noqa: BLE001 (the store busy or unreadable just now: looked at next time)
                known[doc] = None
                self._say(f"a document's pictures not looked over ({type(exc).__name__})")
        return known[doc] is None or cid in known[doc]

    def clear(self) -> int:
        """Every picture removed. How many went."""
        if not os.path.isdir(self.folder):
            return 0
        with self._locked():
            gone = self._remove_but({})
            _kept.discard(os.path.join(self.folder, LIST))
            return gone

    def trim(self) -> int:
        """While they take more than max_mb, the least recently used go, down to keep_mb. How many went."""
        if not self.max_mb:
            return 0
        with self._locked():
            files = []
            for path in self._files(".png"):
                try:
                    st = os.stat(path)
                    files.append((st.st_mtime, st.st_size, path))
                except OSError:
                    pass
            total, gone = sum(f[1] for f in files), 0
            if total <= self.max_mb * 1e6:
                return 0
            for _, size, path in sorted(files):
                if total <= self.keep_mb * 1e6:
                    break
                if _kept.discard(path, wait=0):
                    total -= size
                    gone += 1
            return gone

    # The folder ------------------------------------------------------------------------------------

    def _files(self, *ends: str) -> list[str]:
        return [os.path.join(where, n) for where, _, names in os.walk(self.folder) for n in names if n.endswith(ends)]

    def _remove_but(self, names) -> int:
        """Every picture but these removed (and what a write cut short left: only one holding the
        lock writes). One Windows says is open is tried again for a moment, the others gone first;
        one still there then is removed at a later sweep, being in no list."""
        stay = {os.path.normcase(self.path(n)) for n in names}
        left = [p for p in self._files(".png", ".tmp") if os.path.normcase(p) not in stay]
        todo, last = left, time.monotonic() + _kept.REPLACE_WAIT
        while True:
            todo = [p for p in todo if not _kept.discard(p, wait=0)]
            if not todo or time.monotonic() > last:
                break
            time.sleep(0.02)
        for folder in {os.path.dirname(p) for p in left} - {self.folder}:
            try:
                os.rmdir(folder)   # (one of its own, once empty)
            except OSError:
                pass
        if todo:
            self._say(f"{len(todo)} pictures of checkpoints that have gone are open in another program: removed later")
        return len(left) - len(todo)

    def _read(self) -> dict[str, list[str]]:
        got = _kept.read_json(os.path.join(self.folder, LIST), {})
        if not isinstance(got, dict):
            return {}
        return {n: [w for w in users if isinstance(w, str)] for n, users in got.items() if isinstance(users, list)}

    def _write(self, shown: dict) -> None:
        _kept.write_json(os.path.join(self.folder, LIST), shown)

    def _say(self, text: str) -> None:
        if self._note:
            self._note(text)

    @contextmanager
    def _locked(self):
        """This thread alone, and this process alone (`LOCK`); another process that holds it for long
        is gone on without: the list would only be a little out, put right at the next sweep."""
        with self._guard:
            if self._fd is not None:   # (already ours: a trim from keep)
                yield
                return
            os.makedirs(self.folder, exist_ok=True)
            fd = os.open(os.path.join(self.folder, LOCK), os.O_RDWR | os.O_CREAT, 0o600)
            try:
                last, ours = time.monotonic() + LOCK_WAIT, try_lock(fd)
                while not ours and time.monotonic() < last:
                    time.sleep(0.02)
                    ours = try_lock(fd)
                self._fd = fd
                yield
            finally:
                self._fd = None
                if ours:
                    unlock(fd)
                os.close(fd)
