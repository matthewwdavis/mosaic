"""History inside an app: what both apps do with the store (history.py) around saving, editing and
the History panel (web/history.js), so prose and mosaic behave the same.

An app makes one `HistoryService` and:

- **before writing a file**, asks `prepare_save(doc, path, files_fn)` which document id the file
  should carry (the id it has; a new one for a document without one, or for a Finder duplicate by
  the person's rule; an imported history's id for a mosaic figure that doesn't carry one yet). When
  the answer has "ask", the app asks the person (own history from the original's / share / start
  empty) and calls again with `choice`;
- **after writing it**, calls `saved(doc, path, files, words=, name=)`: a checkpoint, if History is on
  and checkpoints on save are;
- **while the document has unsaved changes** (when it writes its recovery copy), asks
  `editing_due(doc)` and, when it says so, calls `editing(doc, files)`;
- forwards the panel's calls, `history(action, payload)` in its API, to `handle(action, payload)`.

Thinning (the person's rules) runs after each checkpoint and the store's upkeep at most once a day,
both off the caller's thread; so does a backup when one is due (`backup_target`, historysync.py).

**History is on unless the person turned it off** (since 9 Dec 2026; history.settings tells a
History never switched, which follows the default, from one switched off). While it's off nothing
new is kept, with two exceptions that only ever keep what would otherwise be lost: the earlier
copies the app kept before History are brought in (below), and `keep_outside` keeps a file
something else changed before the app saves over it. A store is never made for anything else.

The app calls `resume_import()` at its start: the app's earlier kept copies (historyimport.py) are
brought in for everyone, History on or off, in the background, whenever some aren't in yet (given
`waiting`), and an import the app stopped during goes on (counted in `importing`; the panel and,
once it has run a few seconds, a notice say how far it is). Then `welcome(existing)` gives the one
quiet notice for someone who used the app before History came on by default. `close()` as it
quits: background work stops where it safely can (compacting's git is stopped, a backup between
its steps, the import between copies; a transfer waiting on the network is left to its process),
is waited for a few seconds at most, then the store is closed, or left open (and the log says so)
while anything still reads it: never closed under a reader.

The person's settings live in the app's own preferences, under "history" (`prefs_get`/`prefs_set`).
"""
from __future__ import annotations

import functools
import os
import threading
import time

from . import history as _h
from . import historysync as _sync
from .history import HistoryError, Stopped, Store
from . import kept as _kept
from .i18n import _
from .kept import same_path as _same
from .historypictures import Pictures

UPKEEP_EVERY = 24 * 3600     # s between the store's upkeep (prune, pack)
CLOSE_WAIT = 5.0             # s close() waits for background work at the most (an app quitting)
IMPORT_NOTICE_AFTER = 4.0    # s an import runs before a notice says how far it is (a short one says nothing)
# What the panel can't do while History is off (it can look, Restore, Undo Restore, Open as Copy)
OFF_REFUSED = ("name", "delete", "new_version", "switch_version", "rename_version", "delete_version",
               "undelete_version", "backup_now")


def _call(fn):
    """A call that uses the store: counted while it runs, so close() waits for it."""
    @functools.wraps(fn)
    def run(self, *a, **k):
        with self._idle:
            self._calls += 1
        try:
            return fn(self, *a, **k)
        finally:
            with self._idle:
                self._calls -= 1
                self._idle.notify_all()
    return run


class HistoryService:
    def __init__(self, root: str, app: str, prefs_get, prefs_set, author=None, log=None, importer=None,
                 notify=None, backup_target=None, normalise=None, backup_ready=None, kin=None, waiting=None,
                 pictures=None, pictures_mb=None):
        """root: the store's folder (in the app's settings folder; tests: a scratch one). prefs_get():
        the app's preferences' "history" dict (or None); prefs_set(d): keep it. author(): the name
        checkpoints are made by (or None). log(text): a line in the app's log (no names, no text).
        importer(store, progress): bring in the app's earlier kept copies; returns a report.
        notify(notice): something to tell the person quietly (see `notices`), called from a
        background thread; the app shows it with web/history.js `historyNotice` (or polls
        handle("notices") instead). backup_target(doc): where a document is backed up, {"url",
        "token", "username" (optional)}, or None (not set up for it: nothing is sent); None for
        an app that doesn't back up (Settings then doesn't offer it); "lfs_url" only when the
        large-file storage isn't GitHub's usual <repo>.git/info/lfs. backup_ready(): whether the app
        can back up just now (signed in to GitHub: historybackup.Backups.ready; asks nothing of the
        network) — while it can't, Settings and the panel don't offer backups and none is due;
        None: whenever there's a backup_target. normalise(files): a
        checkpoint's files as the app would save them after opening them ({name: bytes} in and
        out; mosaic: an imported figure's document.json without what its save rewrites), used when
        a restore keeps its checkpoint, so the save that follows makes no second one. kin(here,
        there): whether a file being saved that carries no id yet is the document an imported
        history is waiting for whose file has gone from where it was (renamed or moved outside
        the app before History was on: Store.adoptable); each a `read(name) -> bytes` of its
        checkpoint files (mosaic: the same figure's creation time and pages). None: such a file
        starts a history of its own. waiting(root): how many earlier kept copies an import would
        still bring in (historyimport.prose_waiting / mosaic_waiting, given the store's folder):
        with it, `resume_import` starts one at the app's start whenever there are some.
        pictures: the folder the app's pictures of checkpoints are kept in (`self.pictures`:
        historypictures.py; nothing else is kept there), so they go with their checkpoints and
        Settings offers the switch for them; None: the app has none. pictures_mb: (the most they
        take, what's left after the least recently used go), in MB; None: no limit."""
        self.root, self.app = root, app
        self._prefs_get, self._prefs_set = prefs_get, prefs_set
        self._author, self._log, self._importer, self._notify = author, log, importer, notify
        self._backup_target = backup_target
        self._backup_ready = backup_ready
        self._normalise = normalise
        self._kin = kin
        self._waiting = waiting
        most, least = pictures_mb or (None, None)
        self.pictures = Pictures(pictures, self._listed, lambda: self.rules()["pictures"], self.note, most, least) if pictures else None
        self._notices: list[dict] = []
        self._store: Store | None = None
        self._guard = threading.Lock()
        self._last: dict[str, float] = {}       # doc -> when its last checkpoint was made (this run)
        self._upkept: float | None = None        # when the store's upkeep last ran (upkeep.json, any run)
        # The import of earlier copies: how far it is (count of total copies; total 0: not known)
        self.importing: dict = {"running": False, "done": False, "report": None, "error": None, "step": "",
                                "count": 0, "total": 0}
        self._idle = threading.Condition()       # guards the three below; told when work ends
        self._threads: set[threading.Thread] = set()   # background work running (upkeep, backups, the import)
        self._calls = 0                          # calls using the store just now (`_call`)
        self._closing = False                    # close() under way: no background work starts

    # Settings, the store ------------------------------------------------------------------------

    def rules(self) -> dict:
        try:
            return _h.settings(self._prefs_get())
        except Exception:   # noqa: BLE001 (unreadable preferences: History stays off)
            return _h.settings(None)

    def enabled(self) -> bool:
        return self.rules()["enabled"]

    def set_rules(self, changes: dict) -> dict:
        """The person changed settings (only the keys given); the whole of them back. The switch
        given ("enabled") is theirs from now on ("chosen"), whatever the default. Switching History
        on brings in whatever earlier copies aren't in yet."""
        changes = dict(changes or {})
        if "enabled" in changes and "chosen" not in changes:
            changes["chosen"] = True
        before = self.rules()
        after = _h.settings({**before, **changes})
        self._prefs_set(after)
        if after["enabled"] and not before["enabled"]:
            self.note("switched on")
            self.start_import()
        elif before["enabled"] and not after["enabled"]:
            self.note("switched off (what's kept stays)")
        if before["pictures"] and not after["pictures"]:
            self.tidy_pictures()
        return after

    @property
    def store(self) -> Store:
        with self._guard:
            if self._store is None:
                author = None
                try:
                    author = self._author() if self._author else None
                except Exception:   # noqa: BLE001
                    author = None
                self._store = Store(self.root, app=self.app, author=author or self.app)
            return self._store

    def exists(self) -> bool:
        return os.path.isdir(os.path.join(self.root, "store.git"))

    def note(self, text: str) -> None:
        if self._log:
            try:
                self._log("history: " + text)
            except Exception:   # noqa: BLE001
                pass

    def close(self, timeout: float = CLOSE_WAIT) -> bool:
        """Done with History (the app quitting): no new background work starts; what's running is
        told to stop where it safely can (`Store.stopping`: compacting's git stopped, a backup or a
        restore between its steps, the import between copies; never anything half written) and
        waited for, with the calls using the store just now, `timeout` seconds at the most; then
        the store is closed. Anything still going after that (a transfer waiting on the network)
        is left to finish or end with the app, and the store stays open under it (closing it then
        would pull its files from under a reader): the log says so and False comes back. True when
        it's closed. Afterwards the service can be used again (it opens the store when asked)."""
        deadline = time.monotonic() + max(0.0, timeout)
        with self._idle:
            self._closing = True
            store = self._store
        if store is not None:
            store.stopping.set()
        with self._idle:
            while self._threads or self._calls:
                left = deadline - time.monotonic()
                if left <= 0:
                    break
                self._idle.wait(left)
            busy = sorted(t.name for t in self._threads) + ["a call"] * self._calls
            if not busy:   # (closed holding _idle: nothing starts meanwhile)
                with self._guard:
                    if self._store is None or self._store.close(wait=max(0.5, deadline - time.monotonic())):
                        self._store = None
                        self._closing = False
                        return True
                busy = ["a read of the store"]
        self.note(f"closing: {', '.join(busy)} still going after {timeout:g} s; the store is left open")
        return False

    def _start(self, target, args: tuple, name: str) -> bool:
        """Background work started (False, and nothing started, while closing)."""
        def run():
            try:
                target(*args)
            finally:
                with self._idle:
                    self._threads.discard(threading.current_thread())
                    self._idle.notify_all()
        with self._idle:
            if self._closing:
                return False
            t = threading.Thread(target=run, name=name, daemon=True)
            self._threads.add(t)
        try:
            t.start()
        except BaseException:
            with self._idle:
                self._threads.discard(t)
                self._idle.notify_all()
            raise
        return True

    def _go_on(self) -> None:
        if self._closing:
            raise Stopped()

    # Saving and editing ---------------------------------------------------------------------------

    @_call
    def prepare_save(self, doc: str | None, path: str, files_fn=None, id_at=None, choice: str | None = None) -> dict:
        """Which id the file about to be written at `path` should carry: {"doc", "changed", "ask",
        "status"}. With History off, the one it has (None for a document without one: an app need
        not give ids then). files_fn(): the checkpoint files of the file being saved over, as it is
        (only asked for a Finder duplicate, to start its history at the checkpoint it's a copy of,
        and, for a file without an id, to tell with the app's `kin` whether it's a document whose
        earlier copies were brought in under another name)."""
        if not self.enabled():   # (a file saves as it always has: the id it has, or none)
            return {"doc": doc, "changed": False, "ask": False, "status": "off"}
        rec = self.store.record(doc) if doc else None
        if doc and rec is None:
            return {"doc": doc, "changed": False, "ask": False, "status": "new"}
        files = None
        old = (rec or {}).get("path")
        if files_fn is not None and old and _same(old) != _same(path) and os.path.exists(old):
            files = files_fn()   # (perhaps a copy: what it holds says where its history starts)
        got = self.store.place(doc, path, id_at, self.rules(), choice, files, here=files_fn, kin=self._kin)
        if not doc and got["status"] == "moved":
            self.note("a file renamed or moved outside the app took up the earlier copies brought in for it")
        if got["status"] == "duplicate":
            self.note(f"a copy of a document saved: {'asking' if got['ask'] else (choice or self.rules()['duplicates'])}")
        return got

    @_call
    def saved(self, doc: str, path: str | None, files: dict, words: int | None = None, name: str | None = None) -> dict | None:
        """The document was just written: a checkpoint of it, if History and checkpoints on save
        are on. Its entry, or None."""
        r = self.rules()
        if not (r["enabled"] and r["on_save"]):
            return None
        e = self.store.checkpoint(doc, files, kind="save", path=path, name=name, words=words)
        self._repaired()
        self._made(doc, e)
        return e

    @_call
    def editing_due(self, doc: str | None, now: float | None = None) -> bool:
        """Whether unsaved editing has gone on long enough for a checkpoint (settings' every_minutes)."""
        if not doc or not self.enabled():
            return False
        now = time.time() if now is None else now
        last = self._last.get(doc)
        if last is None and self.exists():
            latest = self.store.latest(doc)
            last = latest["t"] if latest else None
            if last is not None:
                self._last[doc] = last
        return _h.editing_due(last, now, self.rules())

    @_call
    def editing(self, doc: str, files: dict, words: int | None = None, name: str | None = None,
                path: str | None = None) -> dict | None:
        """A checkpoint of unsaved work (call when editing_due says so)."""
        if not self.enabled():
            return None
        e = self.store.checkpoint(doc, files, kind="editing", words=words, name=name, path=path)
        self._made(doc, e)
        return e

    @_call
    def checkpoint(self, doc: str, files: dict, note: str | None, path: str | None = None,
                   words: int | None = None, name: str | None = None, kind: str = "named") -> dict:
        """Save Checkpoint (with a note: kept until deleted). History must be on: the app offers to
        switch it on first (HistoryError otherwise)."""
        if not self.enabled():
            raise HistoryError("History is off. Turn it on in Settings to keep checkpoints.")
        e = self.store.checkpoint(doc, files, kind=kind, note=note or None, named=bool(note), path=path,
                                  words=words, name=name)
        self._made(doc, e)
        return e

    @_call
    def keep_current(self, doc: str | None, files: dict, words: int | None = None, name: str | None = None,
                     path: str | None = None) -> dict | None:
        """The document as it is in the editor (unsaved work too), kept before the panel changes what's
        open (the panel's `beforeChange`: a restore, a switch of draft). With History on, an editing
        checkpoint; with History off, only for a document that already has a history (so a restore
        made while History is off can still be undone; nothing else is kept). None when nothing
        was kept; one identical to the newest isn't kept twice."""
        if not doc or not self.exists():
            return None
        if not self.enabled() and self.store.record(doc) is None:
            return None
        e = self.store.checkpoint(doc, files, kind="editing", words=words, name=name, path=path)
        self._last[doc] = e["t"]
        return e

    @_call
    def keep_first(self, doc: str, path: str, files_fn, name: str | None = None) -> dict | None:
        """History on: the file at `path` as it is, kept before the document's first save there
        with History (prepare_save gave it an id or it took one up: "changed"; or History doesn't
        know its id: "new"), at the file's own time, unless History's newest checkpoint of it is
        the same. So that save never goes over something History hasn't got: a document saved
        before History (whose earlier versions were brought in, but not the file as it is), or one
        another program wrote. (The apps' old keeping kept the file saved over each time; History
        keeps each save instead, which covers every save after the first.) files_fn(): the
        file's checkpoint files (None, or it fails: nothing kept). Its entry, or None."""
        if not self.enabled() or not os.path.isfile(path):
            return None
        try:
            files = files_fn()
        except Exception as exc:   # noqa: BLE001 (not a document the app can read: nothing to keep it as)
            self.note(f"the file before its first save couldn't be read: {type(exc).__name__}: {exc}")
            return None
        if not files:
            return None
        e = self.store.checkpoint(doc, files, kind="save", t=os.path.getmtime(path), path=path, name=name,
                                  info={"first": "the file as it was before its first save with History"})
        self._made(doc, e)
        return e

    @_call
    def keep_outside(self, doc: str, files: dict, note: str, path: str | None = None, words: int | None = None,
                     name: str | None = None, why: str = "a file changed outside the app kept before saving over it") -> dict:
        """A version of the document about to be lost, kept as a named checkpoint whatever the
        setting: its file as something else changed it (another program, an AI agent), just before
        the app saves over it. With History off this is the one thing kept (so nothing ever
        replaces a file's contents without a copy): History's store is made for it if need be, the
        panel can look at it, restore it or open it as a copy. The app gives the id the document's
        file carries, or one it gives the document now. Its entry. (prose keeps the copy it sends
        to Google Docs or as Word the same way, so Bring Back finds what was sent: `why` says so in
        the log.)"""
        e = self.store.checkpoint(doc, files, kind="named", note=note, named=True, path=path, words=words, name=name)
        if not self.enabled():
            self.note(f"{why} (History is off)")
        self._made(doc, e)
        return e

    def _made(self, doc: str, e: dict) -> None:
        self._last[doc] = e["t"]
        if not self.enabled():   # (History off: a restore keeps its checkpoint, but no upkeep runs)
            return
        rules = self.rules()
        if not self._start(self._upkeep, (doc, rules, bool(e.get("named"))), "history-upkeep"):
            self.note("upkeep put off: the app is closing")
            if e.get("named"):
                self._backup_later(doc, rules)

    # Notices ----------------------------------------------------------------------------------------

    def _tell(self, notice: dict) -> None:
        self._notices.append(notice)
        if self._notify:
            try:
                self._notify(notice)
            except Exception:   # noqa: BLE001 (a notice never stops anything)
                pass

    def notices(self) -> list[dict]:
        """Notices not yet fetched (handle("notices")), oldest first, each once: {"kind", "text",
        "action"}: "size" (all history past the limit set; "bytes", "warn_gb"; action "settings"),
        "history_on" / "history_off" (`welcome`; action "settings"), "import" (earlier copies being
        brought in a while: "count", "total"; action "import": the notice follows handle("import"))."""
        out, self._notices = self._notices, []
        return out

    @_call
    def check_size(self, rules: dict | None = None) -> dict | None:
        """The size notice, once: when all history first passes the person's limit (warn_gb), not
        again until it has gone back under and passes it again, across runs of the app
        (history/size.json). The notice when there is one."""
        r = rules or self.rules()
        if not r["enabled"] or not self.exists():
            return None
        state_path = os.path.join(self.root, "size.json")
        was = _kept.read_json(state_path, {})
        was_over = bool(was.get("over")) if isinstance(was, dict) else False
        over = self.store.too_big(r)
        if over == was_over:
            return None
        _kept.write_json(state_path, {"over": over, "t": time.time()})
        if not over:
            return None
        size = _kept.tree_bytes(self.root)
        gb = f"{size / 1024 ** 3:.1f}".rstrip("0").rstrip(".")
        notice = {"kind": "size", "bytes": size, "warn_gb": r["warn_gb"], "action": "settings",
                  "text": f"History now takes {gb} GB on this computer, more than the {r['warn_gb']:g} GB set in Settings ▸ History."}
        self.note("history passed the size set in Settings")
        self._tell(notice)
        return notice

    def _last_upkeep(self) -> float:
        if self._upkept is None:
            got = _kept.read_json(os.path.join(self.root, "upkeep.json"), {})
            self._upkept = float(got.get("t") or 0) if isinstance(got, dict) else 0.0
        return self._upkept

    def _mark_upkeep(self, t: float | None = None) -> None:
        self._upkept = time.time() if t is None else t
        try:
            _kept.write_json(os.path.join(self.root, "upkeep.json"), {"t": self._upkept})
        except OSError:
            pass

    def _upkeep(self, doc: str, rules: dict, named: bool = False) -> None:
        """After a checkpoint, off the caller's thread: thinning, the size notice, the store's upkeep
        once a day, a backup when one is due. Closing stops it between steps (and compacting's git
        at once); a daily upkeep stopped is done again at the next checkpoint."""
        due, was = False, None
        try:
            self._go_on()
            gone = self._thin(doc, rules)
            if gone:
                self.note(f"{gone} older checkpoints thinned out")
            self._go_on()
            self.check_size(rules)
            with self._guard:   # (once a day, whichever run of the app it falls in; one thread at a time)
                due = time.time() - self._last_upkeep() > UPKEEP_EVERY and not self.importing["running"]
                if due:
                    was = self._last_upkeep()
                    self._mark_upkeep()
            if due:
                self._go_on()
                up = self.store.upgrade()   # (names kept in the repository too: an older store's, once)
                if up:
                    self.note(f"{up} document records kept in the repository too")
                self._go_on()
                _sync.sweep_incoming(self.store)
                got = self.store.prune(compact=rules["compact"])
                if got.get("stopped") or (got.get("compacted") or {}).get("stopped"):
                    raise Stopped()
                self._report(got, "upkeep")
                due = False
            if self.backup_due(doc, rules, named):
                self._backup(doc)   # (closing: stopped between its steps, and tried again later)
        except Stopped:
            if due:   # (the day's upkeep not done: done at the next checkpoint)
                self._mark_upkeep(was)
            self.note("upkeep put off: the app is closing")
            if named:
                self._backup_later(doc, rules)
        except HistoryError as e:
            self.note(f"upkeep put off: {e}")
        except Exception as e:   # noqa: BLE001 (upkeep never stops a save)
            self.note(f"upkeep failed: {type(e).__name__}: {e}")

    def _report(self, got: dict, what: str) -> None:
        self.note(f"{what}: {got.get('removed', 0)} unused objects removed, {got.get('packed', 0)} packed")
        c = got.get("compacted")
        if c:
            self.note(f"{what}: compacted: " + ", ".join(f"{k} {v}" for k, v in c.items()))
        if self._store is not None:
            for d in sorted(self._store.unreadable):
                try:
                    self._store.repair(d)
                except Exception as exc:   # noqa: BLE001
                    self.note(f"a document record can't be read or rebuilt ({d[:8]}): {type(exc).__name__}")
            self._repaired()

    def _repaired(self) -> None:
        """Say in the log which documents' records were rebuilt from their history (names lost)."""
        if self._store is not None and self._store.repaired:
            for d in sorted(self._store.repaired):
                if d in self._store.names_lost:
                    self.note(f"a document's record couldn't be read and was rebuilt from its history ({d[:8]}): "
                              "its checkpoint names and draft names are lost, its checkpoints are all there")
                else:
                    self.note(f"a document's record couldn't be read and was rebuilt from its history ({d[:8]}): "
                              "its checkpoints, names and drafts are all there")
            self._store.repaired.clear()
            self._store.names_lost.clear()

    @_call
    def moved(self, old: str, new: str) -> str | None:
        """The app renamed or moved a document's file (old path -> new): its history follows,
        including an imported history the file hasn't taken up yet (mosaic's figures without an id).
        Done whenever a store is there (History on or off, so turning it on later still finds it);
        never makes one. The document's id, or None."""
        if not self.exists():
            return None
        got = self.store.moved(old, new)
        if got:
            self.note("a document's file moved: its history follows")
        return got

    # Pictures of checkpoints -----------------------------------------------------------------------

    def _listed(self, doc: str) -> set[str]:
        return self.store.listed(doc) if self.exists() else set()

    @_call
    def tidy_pictures(self, docs=None) -> int:
        """The app's pictures of checkpoints that have gone removed (`Pictures.sweep`; docs: only
        these documents' looked over; pictures turned off: all of them). Done by itself whenever
        checkpoints go; the app calls it once at its start, in the background, for what a crash, or
        a version of the app before this, left. Never an error. How many went."""
        if self.pictures is None:
            return 0
        try:
            gone = self.pictures.sweep(docs)
        except Exception as e:   # noqa: BLE001 (looked over again at the next change, or start)
            self.note(f"pictures of checkpoints not tidied: {type(e).__name__}")
            return 0
        if gone:
            self.note(f"{gone} pictures of checkpoints removed")
        return gone

    def _thin(self, doc: str, rules: dict) -> int:
        """The document's checkpoints thinned out by the rules, their pictures with them."""
        gone = None
        try:
            gone = self.store.thin_out(doc, rules)
            return gone
        finally:
            if gone != 0:   # (stopped half way by an error, too: some may have gone)
                self.tidy_pictures([doc])

    # Reading back ------------------------------------------------------------------------------

    @_call
    def files(self, doc: str, cid: str) -> dict[str, bytes]:
        """A checkpoint's files as bytes, {"document.json": b"…", "assets/x.png": b"…"}."""
        s = self.store
        return {n: s.repo.object_store[b].data for n, b in s.files(doc, cid).items()}

    @_call
    def extract(self, doc: str, cid: str, folder: str, only=None) -> list[str]:
        return self.store.extract(doc, cid, folder, only)

    # Combining ------------------------------------------------------------------------------------

    def _sides(self, doc: str, theirs: str | None, other: str | None, version: str | None, mine: str | None):
        s = self.store
        rec = s.record(doc)
        if rec is None:
            raise HistoryError("This document has no history yet.")
        if mine is None:
            got = s.latest(doc)
            if got is None:
                raise HistoryError("Save the document once before combining.")
            mine = got["id"]
        odoc = other or doc
        if theirs is None:
            got = s.latest(odoc, version if odoc == doc else None) if s.record(odoc) else None
            if got is None:
                raise HistoryError("There's nothing there to combine with.")
            theirs = got["id"]
        base = s.ancestor(doc, mine, odoc, theirs)
        return base, (doc, mine), (odoc, theirs)

    @_call
    def combine_base(self, doc: str, theirs: str | None = None, other: str | None = None,
                     version: str | None = None, mine: str | None = None) -> dict:
        """What a combine would join, without reading the files: {"base", "mine", "theirs"}, each a
        checkpoint's entry with its "doc" (base None when the two share nothing: the app combines
        two ways then, or says it can't). theirs: a checkpoint id (of `other`, another document,
        when given); or `version`: another draft's newest; or `other` alone: that document's newest.
        mine: the open draft's newest by default."""
        base, (md, mi), (td, ti) = self._sides(doc, theirs, other, version, mine)
        s = self.store
        side = lambda d, cid: {**s.entry(d, cid), "doc": d}   # noqa: E731
        return {"base": side(base["doc"], base["id"]) if base else None, "mine": side(md, mi), "theirs": side(td, ti)}

    @_call
    def combine_sides(self, doc: str, theirs: str | None = None, other: str | None = None,
                      version: str | None = None, mine: str | None = None, only=None) -> dict:
        """`combine_base` with each side's files read too ("files": {name: bytes}), for the app's
        three-way merge. only: the names to read (a list, or a function name -> bool); a figure
        the merge doesn't need needn't be read."""
        got = self.combine_base(doc, theirs, other, version, mine)
        keep = (lambda n: True) if only is None else (only if callable(only) else set(only).__contains__)
        s = self.store
        for side in got.values():
            if side is not None:
                side["files"] = {n: s.repo.object_store[b].data for n, b in s.files(side["doc"], side["id"]).items() if keep(n)}
        return got

    @_call
    def combined(self, doc: str, files: dict, theirs: str, other: str | None = None, note: str | None = None,
                 words: int | None = None, name: str | None = None, path: str | None = None) -> dict:
        """The app combined the open document with `theirs` (a checkpoint from combine_base: of
        `other` when it's another document's): the result kept as a checkpoint on the current draft,
        joined to both, undone like a restore (handle("undo_restore") or "undo_combine"). History
        must be on. Its entry."""
        if not self.enabled():
            raise HistoryError("History is off, so a combine can't be kept. Turn it on in Settings ▸ History.")
        e = self.store.combine(doc, files, theirs, other=other, note=note, words=words, name=name, path=path)
        self._made(doc, e)
        return e

    # Export with History, and taking it in -----------------------------------------------------------

    @_call
    def export_history(self, doc: str, document_path: str, dest: str) -> dict:
        """Export with History: a copy of the document's file (document_path, as just saved) at dest
        with its whole history inside (historysync.export_document). History on or off: it only
        reads. {"refs", "bytes", ...}."""
        if not self.exists() or self.store.record(doc) is None:
            raise HistoryError("This document has no history yet.")
        got = _sync.export_document(self.store, doc, document_path, dest)
        self.note(f"a document exported with its history ({got['bytes'] // 1024 ** 2} MB)")
        return got

    def has_history(self, path: str) -> bool:
        """Whether the file being opened carries a history (an Export with History)."""
        return _sync.has_history(path)

    @_call
    def import_history(self, path: str) -> dict | None:
        """The history the file being opened carries, taken in (joined with what's here: never
        twice). None when it carries none; {"status": "off"} with History off (nothing is written:
        the app may offer to turn it on and call again). Else Store.join's answer ("reload": the
        open draft moved ahead, the app opens its newest)."""
        if not _sync.has_history(path):
            return None
        if not self.enabled():
            return {"status": "off", "doc": None}
        got = _sync.import_document(self.store, path)
        self.tidy_pictures([got.get("doc")])   # (a draft moved ahead lists the other side's checkpoints, thinned there)
        self.note(f"a document's history brought in from its file: {got['status']}")
        return got

    # Backup ------------------------------------------------------------------------------------------

    @_call
    def backup_state(self, doc: str) -> dict:
        """What the panel says of a document's backup: {"on", "when", "available", "last_ok",
        "last_error", "next_try", "refused", "lfs_bytes" (large-file storage its backup uses), "running"}."""
        r = self.rules()
        st = _sync.backup_state(self.store, doc) if self.exists() else {}
        st.pop("url", None)
        return {"on": r["backup"], "when": r["backup_when"], "available": self.can_back_up(),
                "running": doc in _sync._running, **st}

    def can_back_up(self) -> bool:
        """The app backs up (a backup_target) and can just now (backup_ready: signed in)."""
        if self._backup_target is None:
            return False
        try:
            return bool(self._backup_ready()) if self._backup_ready is not None else True
        except Exception:   # noqa: BLE001 (no credential store to ask: not signed in)
            return False

    @_call
    def backup_due(self, doc: str, rules: dict | None = None, named: bool = False, now: float | None = None) -> bool:
        """Whether a backup is due now by the person's settings: after a named checkpoint ("named"),
        once a day ("daily"), never by itself ("manual"); one that failed is tried again after
        RETRY_AFTER whatever the setting but manual."""
        r = rules or self.rules()
        if not (r["enabled"] and r["backup"]) or not self.can_back_up() or r["backup_when"] == "manual":
            return False
        now = time.time() if now is None else now
        st = _sync.backup_state(self.store, doc)
        if st.get("last_error"):
            return not st.get("next_try") or now >= st["next_try"]
        if r["backup_when"] == "named":
            return named
        return not st.get("last_ok") or now - st["last_ok"] >= 86400

    @_call
    def back_up(self, doc: str, wait: bool = False):
        """Back Up Now (or the app's own reason): in the background unless wait. Backups must be on
        in Settings, and the app able to (`backup_target`)."""
        r = self.rules()
        if not (r["enabled"] and r["backup"]):
            raise HistoryError("Backups are off. Turn them on in Settings ▸ History.")
        if self._backup_target is None:
            raise HistoryError("This app can't back up yet.")
        if not self.can_back_up():
            raise HistoryError("Sign in to GitHub first (Settings ▸ History) to back up.")
        if wait:
            return self._backup(doc)
        if not self._start(self._backup, (doc,), "history-backup"):
            self._backup_later(doc)
            return {"started": False}
        return {"started": True}

    def _backup(self, doc: str) -> dict | None:
        """One backup, never raising (the save path never waits on this, and a failure is quiet:
        remembered for the panel, tried again later; one stopped by closing too)."""
        if not _sync.claim(doc):
            return None
        target = None
        try:
            if self._closing:
                raise Stopped(_sync.BACKUP_STOPPED)
            target = self._backup_target(doc) if self._backup_target else None
            if not target or not target.get("url"):
                return None
            got = _sync.backup(self.store, doc, target["url"], target.get("token"), username=target.get("username"),
                               lfs=target.get("lfs_url"))
            if not got["unchanged"]:
                self.note(f"a document backed up ({got['sent']} drafts or names sent)")
            return got
        except Exception as e:   # noqa: BLE001
            try:
                _sync.note_failure(self.store, doc, e)
            except Exception:   # noqa: BLE001
                pass
            # (the person's words in the panel; git's, dulwich's or the network's own, without the token, here only)
            self.note("backup not made: " + _sync.technical(e, (target or {}).get("token")))
            return {"error": _sync.plain_failure(e)}
        finally:
            _sync.done(doc)

    def _backup_later(self, doc: str, rules: dict | None = None) -> None:
        """A backup due just as the app closes, not started: remembered as not made, so it's tried
        again later (RETRY_AFTER) whatever the setting but manual."""
        try:
            if self.backup_due(doc, rules, named=True):
                _sync.note_failure(self.store, doc, Stopped(_sync.BACKUP_STOPPED))
                self.note("backup put off: the app is closing")
        except Exception:   # noqa: BLE001 (closing never fails for this)
            pass

    @_call
    def restore_backup(self, url: str, token: str | None = None, username: str | None = None,
                       lfs_url: str | None = None) -> dict:
        """Restore from Backup: a document's backup brought in (a new computer, or another computer's
        checkpoints before backing up again). History must be on. Store.join's answer ("doc": the
        app opens it)."""
        if not self.enabled():
            raise HistoryError("History is off. Turn it on in Settings ▸ History to bring a backup in.")
        try:
            got = _sync.restore_backup(self.store, url, token, username=username, lfs=lfs_url)
        except HistoryError as e:
            if e.detail:
                self.note("restore from backup failed: " + _sync.technical(e, token))
            raise
        except Exception as e:   # noqa: BLE001 (git's, dulwich's or the network's own words: the log's)
            self.note("restore from backup failed: " + _sync.technical(e, token))
            raise HistoryError(_sync.plain_failure(e)) from None
        self.tidy_pictures([got.get("doc")])
        self.note(f"a document's backup brought in: {got['status']}")
        return got

    # The import ----------------------------------------------------------------------------------

    def start_import(self, total: int | None = None) -> bool:
        """Bring in the app's earlier kept copies, in the background (again only adds what's new),
        History on or off: they're only read, never changed or removed. How far it is:
        `importing` ("count" of "total" copies; handle("import")); once it has run
        IMPORT_NOTICE_AFTER seconds, one notice ("import") says it's going on (the app's notice
        follows it to the end). Closing stops it between copies; it goes on at the next start.
        total: how many copies wait, when the caller has counted them (else counted in the
        background: on a big store that takes a second or so). False if there's nothing to do it
        with, or it's running."""
        if self._importer is None or self.importing["running"]:
            return False
        before = self.importing
        self.importing = {"running": True, "done": False, "report": None, "error": None, "step": "Starting…",
                          "count": 0, "total": total or 0}
        began, told = time.monotonic(), []

        def progress(step):   # (between copies: closing stops it there, nothing half brought in)
            self._go_on()
            self.importing["step"] = step
            self.importing["count"] += 1
            if not told and time.monotonic() - began >= IMPORT_NOTICE_AFTER:
                told.append(True)
                self._tell(import_notice(self.importing))

        def run():
            try:
                if total is None:
                    self.importing["total"] = self.waiting()
                rep = self._importer(self.store, progress)
                os.makedirs(self.root, exist_ok=True)
                _kept.write_json(os.path.join(self.root, "imported.json"), {"t": time.time(), "report": _plain(rep)}, indent=1)
                self.importing.update(running=False, done=True, report=_plain(rep), step="")
                self.note("earlier copies brought in: " + _summary(rep)
                          + f" in {time.monotonic() - began:.0f} s" + ("" if self.enabled() else " (History is off)"))
            except Stopped:   # (imported.json not written: it goes on at the next start, resume_import)
                self.importing.update(running=False, done=False, step="")
                self.note("bringing in earlier copies stopped: the app is closing (it goes on at the next start)")
            except Exception as e:   # noqa: BLE001
                self.importing.update(running=False, done=True, error=f"{type(e).__name__}: {e}", step="")
                self.note(f"bringing in earlier copies failed: {type(e).__name__}: {e}")
        if not self._start(run, (), "history-import"):
            self.importing = before
            return False
        return True

    def resume_import(self, go_on=None) -> bool:
        """At the app's start, History on or off: the earlier copies the app kept before History
        that aren't in it yet (given `waiting`) are brought in, in the background, so they can be
        looked at, restored or opened as a copy from the History panel: never brought in, kept by
        an older copy of the app since, or left by an import the app stopped during. With History
        on, an import that never finished (no imported.json) goes on too. Nothing to bring in and
        History off: nothing is written, no store made. go_on: asked after counting what waits (a
        second or more on a big store, so the app counts away from its start): False, the app is
        quitting meanwhile, and nothing starts."""
        if self._importer is None:
            return False
        if self.enabled() and not os.path.isfile(os.path.join(self.root, "imported.json")):
            self.note("bringing in earlier copies: the first time, or the last time didn't finish")
            return self.start_import()
        n = self.waiting()
        if not n or (go_on is not None and not go_on()):
            return False
        self.note(f"bringing in earlier copies: {n} not in History yet" + ("" if self.enabled() else " (History is off)"))
        return self.start_import(n)

    def had_earlier(self) -> bool:
        """Whether the app kept copies before History that are in it now or on their way: some still
        waiting to be brought in, the import bringing some in now, or an import that brought some."""
        if self.waiting():
            return True
        st = self.importing
        if st.get("count") or st.get("total") or (st.get("report") or {}).get("checkpoints"):
            return True
        try:
            done = _kept.read_json(os.path.join(self.root, "imported.json")) or {}
            return bool((done.get("report") or {}).get("checkpoints"))
        except Exception:   # noqa: BLE001 (no readable record of an import: none brought anything in)
            return False

    def waiting(self) -> int:
        """How many earlier kept copies an import would still bring in (0 when the app can't tell)."""
        if self._waiting is None:
            return 0
        try:
            return int(self._waiting(self.root) or 0)
        except Exception as e:   # noqa: BLE001 (a count that can't be made: nothing waits)
            self.note(f"couldn't count the earlier copies waiting: {type(e).__name__}")
            return 0

    def welcome(self, existing: bool, earlier: bool | None = None) -> dict | None:
        """At the app's start: the one quiet notice for someone who used the app before History came
        on by default (`existing`: the app's own say, its settings or earlier copies found), given
        once (settings' told_default): History is on now, what it does, where it is and how to turn
        it off ("on"); or, for someone who had turned it off, that it stays off and nothing new is
        kept when they save ("off"). Either names the copies the app kept before History only when
        there were some (`earlier`; None: `had_earlier` tells). Nothing for someone new, or who
        turned History on themselves. The notice, or None."""
        r = self.rules()
        if r["told_default"]:
            return None
        notice = None
        if existing and not r["chosen"]:
            notice = default_notice(self.app, r, earlier=self.had_earlier() if earlier is None else earlier)
        elif existing and not r["enabled"]:
            notice = off_notice(self.app, earlier=self.had_earlier() if earlier is None else earlier)
        self._prefs_set(_h.settings({**r, "told_default": True}))
        if notice:
            self.note("told History is " + ("on now (the default)" if notice["kind"] == "history_on" else "off, as set"))
            self._tell(notice)
        return notice

    # The panel's calls ---------------------------------------------------------------------------

    @_call
    def handle(self, action: str, p: dict | None = None):
        """What the History panel asks for (web/history.js). Errors a person can be told come back
        as HistoryError's words."""
        p = p or {}
        doc = p.get("doc")
        s = self.store if action not in ("settings", "set_settings", "import") else None
        if action == "settings":
            return {"rules": self.rules(), "defaults": dict(_h.DEFAULTS), "exists": self.exists(),
                    "backup_available": self.can_back_up(), "pictures_available": self.pictures is not None}
        if action == "set_settings":
            return self.set_rules(p.get("changes") or {})
        if action == "import":
            return dict(self.importing)
        if action == "notices":
            return self.notices()
        if action == "list":
            try:
                rec = s.record(doc) if doc else None
            except HistoryError:
                if not (self.exists() and s.repair(doc)):
                    raise
                self._repaired()
                rec = s.record(doc)
            return {"enabled": self.enabled(), "known": rec is not None, "pictures": self.rules()["pictures"],
                    "entries": s.entries(doc, p.get("version")) if rec else [],
                    "versions": s.versions(doc) if rec else [],
                    "deleted": s.deleted_versions(doc) if rec else [],
                    "current": (rec or {}).get("current"), "importing": dict(self.importing),
                    "backup": self.backup_state(doc) if rec else None}
        if action in ("room", "clean_up") and not self.exists():   # (nothing kept: no store made for asking)
            empty = {"bytes": 0, "documents": [], "too_big": False, "warn_gb": self.rules()["warn_gb"]}
            return empty if action == "room" else {"thinned": 0, "freed": 0, "bytes": 0}
        if action != "list" and not self.exists():   # (nor for a change to a history that isn't there)
            if action in ("name", "delete", "restore", "undo_restore", "undo_combine", "combine_base", "new_version", "switch_version",
                          "rename_version", "delete_version", "undelete_version", "forget"):
                raise HistoryError("This document has no history yet.")
        if action in OFF_REFUSED and not self.enabled():   # (History off: look, Restore, Open as Copy only)
            raise HistoryError("History is off, so nothing new is kept and drafts can't be changed. "
                               "Turn it on in Settings ▸ History to do that.")
        if action == "room":
            room = s.room()
            names = {d["id"]: d for d in s.documents()}
            docs = [{"id": k, "name": names.get(k, {}).get("name"), "path": names.get(k, {}).get("path"), **v}
                    for k, v in room["documents"].items()]
            docs.sort(key=lambda d: d["own"] + d["shared"], reverse=True)
            return {"bytes": room["bytes"], "documents": docs, "too_big": s.too_big(self.rules()),
                    "warn_gb": self.rules()["warn_gb"]}
        if action == "name":
            s.name(doc, p["id"], p.get("note"))
            if p.get("note") and self.backup_due(doc, named=True):   # (a checkpoint named: "named" backups)
                if not self._start(self._backup, (doc,), "history-backup"):
                    self._backup_later(doc)
            return True
        if action == "backup_now":
            return self.back_up(doc)
        if action == "backup_state":
            return self.backup_state(doc)
        if action == "delete":
            try:
                return s.delete(doc, list(p.get("ids") or []), p.get("version"))
            finally:
                self.tidy_pictures([doc])
        if action == "restore":
            e = s.restore(doc, p["id"], p.get("version"), normalise=self._normalise)
            self._made(doc, e)
            return e
        if action == "combine_base":
            return self.combine_base(doc, p.get("id"), p.get("other"), p.get("version"), p.get("mine"))
        if action in ("undo_restore", "undo_combine"):   # (the restore's or combine's "replaced" checkpoint brought back)
            e = s.undo_restore(doc, p["id"], normalise=self._normalise)
            self._made(doc, e)
            return e
        if action == "new_version":
            return s.new_version(doc, p.get("name") or "", p.get("from"), switch=p.get("switch", True))
        if action == "switch_version":
            return s.switch_version(doc, p["version"])
        if action == "rename_version":
            s.rename_version(doc, p["version"], p.get("name") or "")
            return True
        if action == "delete_version":
            s.delete_version(doc, p["version"])
            self.tidy_pictures([doc])   # (its checkpoints' go now; brought back, they're drawn again)
            return True
        if action == "undelete_version":
            return s.undelete_version(doc, p["ref"])
        if action == "forget":
            s.forget(doc)
            self._last.pop(doc, None)
            self.tidy_pictures([doc])
            return True
        if action == "clean_up":
            rules = self.rules()
            before = s.room()["bytes"]
            thinned = sum(self._thin(d["id"], rules) for d in s.documents())
            got = s.prune(compact=rules["compact"])
            self._mark_upkeep()
            after = s.room()["bytes"]
            self.note(f"clean up: {thinned} thinned")
            self._report(got, "clean up")
            return {"thinned": thinned, "freed": max(0, before - after), "bytes": after}
        raise HistoryError(f"History can't do “{action}”.")


# The quiet notices about History itself (each app shows them with web/history.js historyNotice) ----

def default_notice(app: str, rules: dict | None = None, earlier: bool = True) -> dict:
    """History came on by default for someone who used the app before (`welcome`); earlier: the
    app kept versions before History (they're in it now, or on their way), said only then."""
    n = (rules or {}).get("every_minutes") or 0
    if n and earlier:
        text = _("History is now on: {app} keeps a checkpoint of each document on this computer each time you "
                 "save it and every {n, plural, one {minute} other {# minutes}} while you edit, with the earlier "
                 "versions it kept before. File ▸ History… shows them; Settings ▸ History turns it off.", app=app, n=n)
    elif n:
        text = _("History is now on: {app} keeps a checkpoint of each document on this computer each time you "
                 "save it and every {n, plural, one {minute} other {# minutes}} while you edit. File ▸ History… "
                 "shows them; Settings ▸ History turns it off.", app=app, n=n)
    elif earlier:
        text = _("History is now on: {app} keeps a checkpoint of each document on this computer each time you "
                 "save it, with the earlier versions it kept before. File ▸ History… shows them; Settings ▸ "
                 "History turns it off.", app=app)
    else:
        text = _("History is now on: {app} keeps a checkpoint of each document on this computer each time you "
                 "save it. File ▸ History… shows them; Settings ▸ History turns it off.", app=app)
    return {"kind": "history_on", "text": text, "action": "settings"}


def off_notice(app: str, earlier: bool = True) -> dict:
    """History stays off for someone who turned it off (`welcome`): nothing new is kept now; earlier:
    the versions the app kept before are in History (named only then)."""
    if earlier:
        text = _("History stays off, as you set it, so {app} no longer keeps an earlier version when you "
                 "save. The ones it kept before are in File ▸ History…, to look at, restore or open as a copy; "
                 "Settings ▸ History turns History on.", app=app)
    else:
        text = _("History stays off, as you set it, so {app} no longer keeps an earlier version when you "
                 "save. Settings ▸ History turns History on.", app=app)
    return {"kind": "history_off", "action": "settings", "text": text}


def import_notice(state: dict) -> dict:
    """An import of earlier copies going on a while (`start_import`); the app's notice asks
    handle("import") how far it is until it's done."""
    count, total = int(state.get("count") or 0), int(state.get("total") or 0)
    if total:
        text = _("Bringing earlier versions into History: {count} of {total}…", count=count, total=total)
    else:
        text = _("Bringing earlier versions into History…")
    return {"kind": "import", "action": "import", "text": text, "count": count, "total": total}


def _plain(rep):
    """A report as plain JSON (tuples to lists)."""
    if isinstance(rep, dict):
        return {k: _plain(v) for k, v in rep.items()}
    if isinstance(rep, (list, tuple)):
        return [_plain(v) for v in rep]
    return rep


def _summary(rep) -> str:
    try:
        from .historyimport import summary
        return summary(rep)
    except Exception:   # noqa: BLE001
        return "done"
