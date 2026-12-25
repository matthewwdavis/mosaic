"""JSON-RPC methods the editor calls. The editor owns the document; these are stateless
apart from the asset cache, preferences and the native window (dialogs)."""
from __future__ import annotations

import base64
import hashlib
import io
import json
import os
import platform
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import zipfile

from .. import __version__, connect, docfile, model, presets, themes
from ..progress import Cancelled, Progress
from ..assets import KIND_EXT, get_cache, new_asset, new_asset_from_bytes, refresh_asset
from ..fonts import config_dir, get_font_index
from .. import journals as _journals
from ..journals import DEFAULT_SIZE
from ..resolve import Resolver, shape_outline, union_bbox
from ..updates import parse_version
from . import clipboard, figurehistory, kept, powerpoint
from .._labapp import agentchat   # (the AI agents tab's switch: imports no agent code, _labapp/agentchat.py)
from .._labapp.history import new_document_id
from .._labapp.spelling import SpellingApi

DECK_EXTENSIONS = (".pptx", ".pptm", ".potx")
DECKS_KEPT = 4   # decks kept imported for the slide picker (the slides chosen then come from them)

PREFS_DEFAULTS = {
    # Positions and sizes of objects in centimetres, page sizes in millimetres; font sizes and
    # line widths are always points
    "units": "cm", "page_units": "mm", "ui_scale": 1.0, "show_tool_labels": True,
    # How small a narrow panel's or ribbon's words may get, percent of their usual size (100: never smaller): labapp's fittext.js
    "pane_text_least": 75,
    # Interface theme (themes.py): one theme, or "system" for the day and night themes by the system's mode
    "theme": "system", "theme_day": "light", "theme_night": "dark",
    # Liquid Glass (View > Glass): "off", "subtle", "standard" or "clear"
    "glass": "standard",
    # A button's callout (its name, shortcut and what it does) when the pointer rests on it: labapp's web/tips.js
    "button_tips": True,
    "reduced_motion": False, "snap": True, "default_dpi": 600, "default_formats": ["pdf", "png"],
    "transparent": True, "panel_label": {"size": 8.0, "bold": True, "font": "Helvetica", "case": "lower"},
    "text": {"font": "Helvetica", "size": 6.0}, "stroke_width": 1.0, "recent": [],
    # The colours last applied anywhere (fill, line, text, a colour picked from the page), newest
    # first, for every figure's colour menus' Recent row (RECENT_COLOURS of them, each once)
    "recent_colours": [],
    # Layout aids: the grid is graph paper, 1 cm squares of 1 mm lines (spacing in points); things
    # snap to the grid and guides only while they're shown
    "show_rulers": True, "show_grid": False, "show_guides": True, "grid": {"spacing": 72 / 2.54, "subdivisions": 10},
    # The page's edge drawn over objects, and what's off the page dimmed (Preview, which hides it,
    # isn't saved: every window opens without it)
    "show_page_edge": True, "dim_off_page": True,
    # Arrow keys move a round amount that shrinks as you zoom in (False: always 1 pt)
    "nudge_zoom": True,
    # At Fit, a change in the view's size (the window resized, zoomed or full screen, a side panel's
    # width) fits the page to the new size again; a zoom of one's own stays (False: Fit stays as it was)
    "fit_on_resize": True,
    # A plot saved as both PDF and SVG is drawn on the page from the copy its PDF export uses (also
    # the PNG, TIFF and JPEG exports'), so the page shows what's exported (True: from its SVG copy,
    # as the SVG and PowerPoint exports use it). R lays the two copies out a little differently
    "plot_preview_svg": False,
    # Resizing a group or several objects together (its handles, or Width and Height) scales their
    # text sizes and line widths too (False: those stay as they are, so a journal's sizes hold)
    "scale_text_lines": False,
    "fuse_round": 2.0,   # (the last radius given to Round joins: fuse.js)
    "callout_looks": {},   # (the look of the last callout of each kind, which the next one starts with: calloutapp.js)
    # Updates (updates.py): "auto" downloads a new version and installs it when mosaic quits,
    # "ask" says so and waits for a click, "off" doesn't look; "test" takes test versions too
    "updates": "auto", "update_channel": "stable",
    # Interface state: the ribbon's tab, the properties panel's tab for each kind of object, the
    # panel's folded sections, and the side panels' widths (rem; only those changed)
    "ribbon_tab": "home", "inspector_tabs": {}, "inspector_closed": [], "panel_widths": {},
    # The ribbon's tab follows the selection (ui/js/ribbonfollow.js): one object shows its own tab
    # and clicking the empty page shows Home; selecting or typing in text shows Home (its Text
    # section); several objects show Arrange
    "object_tabs": True,
    "text_home_tab": True,
    "several_arrange_tab": True,
    # The journal Check last compared a page's size with (a page with a journal size uses its own)
    "check_journal": "",
    # The page size new documents start at: {"standard": name} or {"journal": name, "type": figure type}
    "new_page": {"standard": DEFAULT_SIZE},
    # The journal library Size > Find a Journal… searches ("": the shared one, prose's default;
    # github:owner/repository, a folder, or an https address)
    "journal_library": "",
    # History (figurehistory.py, Settings ▸ History): its settings, as the shared History has them
    # (None: never set; read as the whole of them, on unless the person turned it off: _prefs)
    "history": None,
    # AI agents (Preferences ▸ AI agents; labapp's agentchat.py): "agents" is its one switch, on by
    # default since 8 Dec 2026, "agentsChosen" whether the person set it, and the agentChat* keys its
    # own settings. Nothing else reads them
    **agentchat.PREFS,
    # Spelling (_labapp/spelling.py, ui/js/spelling.js): misspelled words underlined while a text box
    # is typed in (Edit > Check Spelling While Typing), in this English
    "spelling": True, "spelling_language": "en-US",
}
PREFS_VERSION = 3   # (3, 8 Dec 2026: AI agents on by default; a file from before is read once, _prefs)
# Settings no version uses any more, dropped from the settings file when it's next read: spacing_gap
# was Arrange ▸ Spacing's one remembered gap (19 Nov 2026), unused since Gap across and Gap down
# (25 Nov) show the gaps themselves; history_offered, whether the one-time offer to turn History on
# was made (History is on by default since 9 Dec 2026, so nothing is offered)
RETIRED_PREFS = ("spacing_gap", "history_offered")


RECENT_COLOURS = 10


def add_recent_colour(recent: list, colour: str, cap: int = RECENT_COLOURS) -> list:
    """The recent colours with `colour` put first ("#rrggbb", lower case; anything else is left
    out): each colour once, the newest `cap`."""
    def norm(c):
        c = str(c or "").strip().lower()
        return c if re.fullmatch(r"#[0-9a-f]{6}", c) else None
    new = norm(colour)
    out = [new] if new else []
    for c in recent or []:
        c = norm(c)
        if c and c not in out:
            out.append(c)
    return out[:cap]


def _prefs_path() -> str:
    return os.path.join(config_dir(), "prefs.json")


def _read_prefs_file() -> dict:
    try:
        with open(_prefs_path(), encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return {}


def _write_prefs_file(stored: dict) -> None:
    """Written whole to a temporary file that then takes the file's place, so nothing ever reads
    it half written, and a crash can't leave it empty."""
    path = _prefs_path()
    tmp = f"{path}.{os.getpid()}.{threading.get_ident()}.tmp"   # (one per thread: two writing at once each have their own)
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(stored, fh, indent=1)
    for _ in range(25):
        try:
            os.replace(tmp, path)
            return
        except PermissionError:   # Windows: another program has the file open for a moment
            time.sleep(0.02)
    os.replace(tmp, path)


def _choices_only(stored: dict) -> dict:
    """Keep only settings that differ from the defaults, so changing a default reaches everyone."""
    return {k: v for k, v in stored.items()
            if k == "prefs_version" or (k not in RETIRED_PREFS and PREFS_DEFAULTS.get(k, ...) != v)}


def _same_file(path: str) -> str:
    """A path as compared with others: the same file however it's written."""
    return os.path.normcase(os.path.realpath(os.path.abspath(os.path.expanduser(path))))


def _try_lock(fh) -> bool:
    """Lock an open file for this process alone, without waiting: False if something else has it."""
    try:
        if os.name == "nt":
            import msvcrt
            fh.seek(0)
            msvcrt.locking(fh.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(fh.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        return True
    except OSError:
        return False


def _unlock(fh) -> None:
    try:
        if os.name == "nt":
            import msvcrt
            fh.seek(0)
            msvcrt.locking(fh.fileno(), msvcrt.LK_UNLCK, 1)
        else:
            import fcntl
            fcntl.flock(fh.fileno(), fcntl.LOCK_UN)
    except OSError:
        pass


def _stamp(path: str) -> list | None:
    """A file as it is on disk now, to tell whether something else wrote it since: [mtime_ns, size]."""
    try:
        st = os.stat(path)
    except OSError:
        return None
    return [st.st_mtime_ns, st.st_size]


def _digest(path: str) -> str | None:
    """A file's contents as a hash (only its date changing, by a backup or a sync, isn't a change)."""
    h = hashlib.sha256()
    try:
        with open(path, "rb") as fh:
            for chunk in iter(lambda: fh.read(1 << 20), b""):
                h.update(chunk)
    except OSError:
        return None
    return h.hexdigest()


class Api(SpellingApi, agentchat.AgentChatApi):
    def __init__(self):
        self._first_run = not os.path.exists(_prefs_path())   # (before anything saves a setting)
        # The app's windows, by number (pywebview's Window objects; none in browser mode), and
        # what each has open: {path, dirty} (doc_state). Each editor sends its window's number
        # with every request (server.py), so `window` is the one asking
        self._windows: dict[str, object] = {}
        self._page_over: str | None = None      # the window showing where a dragged page would go
        self._win_state: dict[str, dict] = {}
        self._jobs: dict[str, Progress] = {}     # long jobs under way, by the editor's name for each (progress.py)
        self._caller = threading.local()
        self._next_win = 1
        self._new_window = None               # window.py's: opens a window (document, slides)
        self.hidden_windows = False           # the smoke test's: windows are never shown
        # Documents macOS opened mosaic with (macopen.py) wait here for the first editor, which
        # takes them once the app has finished launching (launch_documents)
        self._launched = threading.Event()
        self._launched.set()                  # (macopen.install clears it until then)
        self._launch_docs: list[str] = []
        self._launch_taken = False
        self._ready: set[str] = set()         # windows whose editor has started
        self._win_lock = threading.Lock()
        # Recovery copies this process is writing: a lock on each, so another mosaic running
        # at the same time doesn't offer them back as lost work. {key: (lock file, window)}
        self._autosave_locks: dict[str, tuple] = {}
        self._autosaved_at: dict[str, float] = {}   # window -> when it last kept a copy
        self._lock = threading.Lock()
        self._decks: dict[str, dict] = {}     # imported decks, by path or by the key of copied slides
        self._deck_lock = threading.Lock()
        self._thumb_lock = threading.Lock()
        self._index: tuple | None = None      # (folders, when, figure files in them) to relink pictures to
        self._dropped: dict[str, dict] = {}   # slides or shapes dragged in from PowerPoint, until taken
        self._scratch: str | None = None      # the editor self-test's own folder of figure files
        self._updater = None                  # updates.Updater, made when first needed
        self.restart_asked = False            # Restart now chosen (the self-test's window stays open)
        self._history = None                  # figurehistory's HistoryService, made when first needed
        self._history_resumed = False         # (an import mosaic stopped during, taken up at the first editor's start)
        self._history_quitting = False        # (close_history: the start begins nothing more)
        self._history_auto: dict[str, float] = {}   # figure -> when AutoSave's saves last kept a checkpoint
        # Each document file as mosaic last read or wrote it ({"stamp": _stamp, "sha": _digest}): one
        # changed since by something else (another program, an AI agent) is kept before mosaic saves
        # over it (save_document)
        self._disk: dict[str, dict] = {}
        # AI agents (Preferences ▸ AI agents, on by default): agentchat(action, payload) answers
        # only {"on": false} while it's off, and its chat (labapp.agents.cli) is imported only on the
        # first call made while it's on (the page's first look, at the start: it answers at once and
        # the programs are looked for in the background). The self-tests look for none (only the
        # stand-ins they give the paths of). The conversations each window started, to stop with
        # the window
        testing = bool(os.environ.get("MOSAIC_SMOKETEST") or os.environ.get("MOSAIC_SELFTEST"))
        self._agentchat_gate = agentchat.Gate(self.prefs_get, self.prefs_set, app="mosaic", folder=config_dir(),
                                              **({"search": False, "shell": False} if testing else {}))
        self._agent_talks: dict[str, set] = {}
        self._sides = None                    # figuresides.Sessions: states of a figure held to compare or combine
        self._backups = None                  # historybackup.Backups, made when first needed
        self._side_lock = threading.Lock()    # (one page drawn at a time, beside saving)

    # Windows ----------------------------------------------------------------------------

    @property
    def window(self):
        """The window the current request came from (outside a request, the first one); None in
        browser mode."""
        win = getattr(self._caller, "win", None)
        windows = dict(self._windows)   # (a window can close meanwhile)
        if win in windows:
            return windows[win]
        return next(iter(windows.values()), None)

    @window.setter
    def window(self, w) -> None:
        """One window, as window 1 (or none)."""
        self._windows.clear()
        if w is not None:
            self._windows["1"] = w

    def _caller_win(self) -> str | None:
        win, windows = getattr(self._caller, "win", None), list(self._windows)
        return win if win in windows else next(iter(windows), None)

    def _reserve_window(self) -> str:
        """The number for a window about to open (its editor's URL carries it)."""
        with self._win_lock:
            win = str(self._next_win)
            self._next_win += 1
            return win

    def _add_window(self, win: str, w) -> None:
        self._windows[win] = w

    def _remove_window(self, win: str) -> None:
        """A window closed: forget it, and let go of its recovery copies (still offered back the
        next time mosaic opens, as when it quits)."""
        self._windows.pop(win, None)
        self._win_state.pop(win, None)
        self._ready.discard(win)
        for key, (_, owner) in list(self._autosave_locks.items()):
            if owner == win:
                self._unlock_autosave(key)
        # (and the AI agents it was talking to stop: nothing is left working for a window that's gone)
        for cid in self._agent_talks.pop(win, ()):
            self._agentchat_gate.handle("new", {"conversation": cid})

    def _show(self, w) -> None:
        if not self.hidden_windows:
            w.show()
        if sys.platform == "darwin":
            from . import macmenu
            macmenu.note_front(w.uid)   # the Mac menu bar's commands go to it (even while hidden)

    def doc_state(self, path: str | None, dirty: bool, name: str | None = None, autosave: bool = False) -> bool:
        """What the calling window has open (its file: opening it again brings this window to
        the front; its name, for the question closing it asks) and whether there are unsaved
        changes (closing it asks first, closing.py; restarting to update keeps a copy)."""
        win = self._caller_win()
        if win is not None:
            self._win_state[win] = {"path": _same_file(path) if path else None, "dirty": bool(dirty), "name": name,
                                    "autosave": bool(autosave) and bool(path)}
        return self.confirm_close(dirty)

    def _doc_of(self, window) -> dict:
        """What a window has open, as its editor last said ({} before it has)."""
        win = next((k for k, w in list(self._windows.items()) if w is window), None)
        return self._win_state.get(win, {}) if win is not None else {}

    def show_document(self, path: str) -> bool:
        """Bring the window that has this document open to the front; False if none has."""
        key = _same_file(path)
        for win, state in list(self._win_state.items()):
            w = self._windows.get(win)
            if w is not None and state.get("path") == key:
                self._show(w)
                return True
        return False

    def open_window(self, path: str | None = None, slides: list[int] | None = None) -> dict:
        """A new window with this document (a deck's slides chosen: `slides`), or a new blank
        figure; a document open already comes to the front instead. {"opened": False} in
        browser mode, where the editor replaces its figure instead."""
        if self._new_window is None or not self._windows:
            return {"opened": False}
        if path and not path.lower().endswith(DECK_EXTENSIONS) and self.show_document(path):
            return {"shown": True}
        self._new_window(os.path.abspath(os.path.expanduser(path)) if path else None, slides)
        return {"opened": True}

    def close_window(self) -> bool:
        """Close the calling window (one opened for a deck whose slide picker was cancelled), unless
        it's the last."""
        win = self._caller_win()
        if win is None or len(self._windows) < 2:
            return False
        w = self._windows[win]
        w.confirm_close = False
        threading.Timer(0.1, w.destroy).start()   # once this answer is back with the editor
        return True

    def launch_documents(self) -> list[str]:
        """The documents mosaic was opened with by double-clicking them (or Open With, or a
        drop on its Dock icon), for the first editor to open; [] for the others. Waits for the
        app to finish launching, when macOS has handed them over."""
        self._launched.wait(5)
        with self._win_lock:
            win = self._caller_win()
            if win is not None:
                self._ready.add(win)
            if self._launch_taken:
                return []
            self._launch_taken = True
            docs, self._launch_docs = self._launch_docs, []
        return docs

    def _system_open(self, paths: list[str]) -> list[str]:
        """Documents macOS asks mosaic to open while it runs: one open already comes to the
        front, and before any editor has started they wait for the first. Returns the rest, for
        the editor in front to open (macopen.py)."""
        rest = [p for p in paths if p.lower().endswith(DECK_EXTENSIONS) or not self.show_document(p)]
        with self._win_lock:
            if rest and not self._launch_taken:
                self._launch_docs.extend(rest)
                return []
        return rest

    def _ready_uids(self) -> list[str]:
        """The pywebview ids of the windows whose editor has started."""
        return [w.uid for win, w in list(self._windows.items()) if win in self._ready]

    # Utilities ------------------------------------------------------------------------

    def _asset_view(self, assets: dict) -> dict:
        return {aid: {"size_pt": a.get("size_pt"), "page_sizes": a.get("page_sizes")} for aid, a in assets.items()}

    # App ------------------------------------------------------------------------------

    # Your own journals (journals.py: a name, figure widths and a depth, kept in the settings folder)

    def user_journals(self) -> list:
        from .. import journals
        return journals.user_journals()

    def user_journals_save(self, items: list) -> dict:
        """Keep your own journals; {"mine": them as kept, "journals": every journal, for the lists}.
        A journal that can't be kept says why (ValueError)."""
        from .. import journals
        mine = journals.save_user(items if isinstance(items, list) else [])
        return {"mine": mine, "journals": journals.JOURNALS}

    # Add a Journal ▸ Start from a Journal's Reference Style… (_labapp/cslindex.py: the reference
    # styles' list, shipped, no connection needed) and Read Figure Sizes from the Author Guidelines…
    # (_labapp/guidelines.py: by rules, nothing sent anywhere; the page is fetched only on that click)

    def csl_search(self, query: str, limit: int = 20) -> list[dict]:
        """Journals in the reference styles' list for a name or ISSN: [{"style", "name", "issn",
        "publisher", "guidelines"}]."""
        from .._labapp import cslindex
        out = []
        for e in cslindex.search(str(query or ""), int(limit or 20)):
            out.append({"style": e["name"], "name": e["title"], "issn": ", ".join(x for x in (e["issn"], e["eissn"]) if x),
                        "publisher": e["publisher"], "guidelines": next(iter(e["links"]), "")})
        return out

    def csl_starter(self, style: str) -> dict:
        """A starter journal file for the journal of this reference style (journalfile.starter):
        its name, ISSNs, publisher, guidelines link and reference style. ValueError when there's none."""
        from .._labapp import cslindex, journalfile
        e = cslindex.find(str(style or ""))
        if e is None:
            raise ValueError("That journal isn't in the reference styles' list.")
        return journalfile.starter(e)

    def guidelines_choose(self) -> str | None:
        """A guidelines page or PDF saved from the browser (Choose a Saved Page…)."""
        if self.window is None:
            return None
        import webview
        res = self.window.create_file_dialog(webview.FileDialog.OPEN, allow_multiple=False,
                                             file_types=("Saved pages and PDFs (*.html;*.htm;*.pdf;*.txt;*.webarchive)", "All files (*.*)"))
        return (res if isinstance(res, str) else res[0]) if res else None

    _FIGURE_FIELDS = ("figures.types", "figures.depth_mm")

    def guidelines_figures(self, where: str) -> dict:
        """The figure sizes the author guidelines give (a web address, read now, or a saved page or
        PDF): {"source", "proposals": [{"field", "label", "value", "evidence", "others"}]}, only the
        widths and the depth. ValueError in words when the page can't be read."""
        from .._labapp import guidelines
        where = str(where or "").strip()
        if re.match(r"^https?://", where):
            try:
                data, source = guidelines.fetch(where)
            except (OSError, ValueError) as exc:
                raise ValueError(str(exc)) from None
        else:
            try:
                with open(where, "rb") as fh:
                    data = fh.read(guidelines.MAX_BYTES + 1)
            except OSError:
                raise ValueError("That file couldn't be read.") from None
            source = where
        try:
            text = guidelines.text_of(data, source)
        except Exception:   # noqa: BLE001 (a PDF or page that can't be read: said in words)
            raise ValueError("mosaic couldn't read text from that file. Save the page from your browser as a web page or PDF.") from None
        props = [p for p in guidelines.extract(text) if p["field"] in self._FIGURE_FIELDS]
        return {"source": source, "proposals": props, "chars": len(text)}

    def guidelines_apply(self, journal: dict, accepted: list, source: str = "") -> dict:
        """The journal file with the figure sizes the person accepted written in, each with the
        sentence it came from (guidelines.apply)."""
        from .._labapp import guidelines
        keep = [p for p in (accepted or []) if isinstance(p, dict) and p.get("field") in self._FIGURE_FIELDS]
        src = source if re.match(r"^https?://", str(source or "")) else ("a saved copy of the author guidelines" if source else None)
        return guidelines.apply(journal if isinstance(journal, dict) else {}, keep, source=src)
    # The journal library (Size > Find a Journal…; journals.py): journals people have shared, found
    # by name, ISSN or alias, fetched the first time one is chosen, kept where prose reads them too

    def _library(self) -> str:
        from .._labapp import journallibrary
        return str(self.prefs_get().get("journal_library") or journallibrary.DEFAULT_SOURCE)

    def _library_offline(self) -> bool:
        """A scratch mosaic (MOSAIC_HOME: tests, the self-test) never reads a GitHub library."""
        return bool(os.environ.get("MOSAIC_HOME")) and self._library().startswith("github:")

    def find_journals(self, query: str = "", refresh: bool = False) -> dict:
        """{"results": [...] (journals.find), "offline": the library couldn't be read just now,
        "where": the library, in words}."""
        from .. import journals
        from .._labapp import journallibrary
        source = self._library()
        offline = False
        if refresh:
            if self._library_offline():
                offline = True
            else:
                try:
                    offline = journallibrary.refresh(source, journals.library_cache())["offline"]
                except ValueError:
                    offline = True
        return {"results": journals.find(source, str(query or "")), "offline": offline, "where": journallibrary.describe(source)}

    def use_library_journal(self, ident: str) -> dict:
        """A journal from the library made ready (fetched the first time): {"journal": its entry in
        the list, "journals": every journal}. A sentence (ValueError) when it can't be had."""
        from .. import journals
        entry = journals.use_library_journal(self._library(), str(ident))
        return {"journal": entry, "journals": journals.JOURNALS, "p_styles": journals.p_styles()}

    def user_journal_share(self, name: str) -> dict:
        """My Journals > Share…: {"name", "where", "pull_request" (a pull request's address, when the
        library takes journals by review)}."""
        from .. import journals
        if self._library_offline():
            raise ValueError("This copy of mosaic is a test copy (MOSAIC_HOME): it doesn't share to GitHub.")
        return journals.share_user_journal(self._library(), str(name))

    def selftest_journal_library(self, on: bool = True) -> dict:
        """A journal library in a scratch folder (Tree Genetics & Genomes, Community), set as the
        library (on), or the setting put back (off). Only while testing (MOSAIC_HOME)."""
        if not os.environ.get("MOSAIC_HOME"):
            raise PermissionError("only while testing")
        from .. import journals
        if not on:   # (the setting back, and what it fetched gone from the test copy's cache)
            self.prefs_set({"journal_library": ""})
            folder = os.path.join(journals.library_cache() or "", "journals")
            for name in os.listdir(folder) if os.path.isdir(folder) else []:
                if name.startswith("tree_genetics_genomes@"):
                    os.remove(os.path.join(folder, name))
            index = os.path.join(journals.library_cache() or "", "index.json")
            if os.path.isfile(index):
                os.remove(index)
            journals.load_user()
            return {"source": None, "journals": journals.JOURNALS}
        from .._labapp import fakelibrary
        folder = tempfile.mkdtemp(prefix="mosaic-selftest-library-")
        fakelibrary.make(folder)
        self.prefs_set({"journal_library": folder})
        return {"source": folder}

    def app_info(self) -> dict:
        from ..journals import JOURNALS, STANDARD_SIZES
        from .. import journals as _journals
        _journals.load_user()   # (your own journals, with the built-in ones)
        if not getattr(self, "_library_started", False) and not self._library_offline():
            self._library_started = True   # (the journal library's list, read at most once a day, in the background)
            from .._labapp import journallibrary

            def read(source=self._library()):
                try:
                    journallibrary.refresh(source, _journals.library_cache())
                except Exception as exc:   # noqa: BLE001 (a background read never stops mosaic)
                    print(f"The journal library couldn't be read: {exc!r}")
            threading.Thread(target=read, name="journal-library", daemon=True).start()
        if not self._history_resumed:
            # History's import of the earlier copies mosaic kept before it (versions/,
            # autosave/history/), for everyone, History on or off, whenever some aren't in yet
            # (never brought in, an import mosaic quit during, or copies an older mosaic kept
            # since): in the background, never in the way of opening the app or a figure (counting
            # thousands of copies takes a second or so). Then, once, the notice for someone who
            # used mosaic before 9 Dec 2026 that History is now on (or stays off, as they set it):
            # the windows are told, and the page asks too (historyNotices)
            self._history_resumed = True
            svc = self._history_service()

            def start():
                try:
                    svc.tidy_pictures()   # (what an earlier mosaic, or one that was stopped, left of checkpoints gone)
                    svc.resume_import(go_on=lambda: not self._history_quitting)
                    if not self.hidden_windows and not self._history_quitting:
                        svc.welcome(existing=not self._first_run or figurehistory.kept_before() > 0)
                except Exception as exc:   # noqa: BLE001
                    self._history_note("taking up the import again", exc)
            self._history_starting = threading.Thread(target=start, name="history-start", daemon=True)
            self._history_starting.start()
        win = self._caller_win()
        return {"version": __version__, "platform": sys.platform, "native": self.window is not None,
                # Opening documents in windows of their own (else the editor replaces its figure),
                # and whether this is the window mosaic opened with (it offers back unsaved work)
                "windows": self._new_window is not None and self.window is not None,
                "first_window": win in (None, "1"),
                # The first time mosaic runs on this computer (no settings yet), in a window that
                # shows: the first window opens the sample figure
                "first_run": self._first_run and not getattr(self, "hidden_windows", False),
                "home": os.path.expanduser("~"),   # (shown as ~ in the Rename dialog's folder)
                # A document's extensions (docfile.py): .mff for new ones, then the older ones that still open
                "doc_ext": docfile.EXTENSION, "doc_exts": list(docfile.EXTENSIONS),
                "prefs": self.prefs_get(), "standard_sizes": STANDARD_SIZES, "journals": JOURNALS,
                "p_styles": _journals.p_styles(),   # (each journal's P values, for brackets' quick-sets)
                "machine": platform.node(), "shapes": presets.catalog(), "clipboard": clipboard.backend() is not None,
                "clipboard_writes": hasattr(clipboard.backend(), "write"),   # (copies for other apps; not on Linux)
                "themes": themes.catalog()}

    def theme_css(self, theme: str | None = None, day: str | None = None, night: str | None = None) -> str:
        """The interface colours for a theme (by default the one chosen in Settings)."""
        p = self.prefs_get()
        return themes.css(theme or p.get("theme", "system"), day or p.get("theme_day", "light"),
                          night or p.get("theme_night", "dark"))

    # Liquid Glass (View > Glass: _labapp/glass.py, ui/js/glass.js)
    def set_glass(self, level: str, titlebar: list | None = None) -> dict:
        """The calling window's glass at a level (off, subtle, standard, clear), the Mac's title bar
        tinted [r, g, b, a] to match the ribbon: what the window got (Off when the system reduces
        transparency), for the page to paint itself to match."""
        from .._labapp import glass
        self._watch_glass()
        w = self.window
        try:
            return glass.apply(w, level, titlebar) if w is not None else glass.state(level, kind="css")
        except Exception as exc:   # noqa: BLE001 (the window stays solid; the page imitates the glass)
            print(f"Glass unavailable: {exc}", file=sys.stderr, flush=True)
            return {**glass.state(level), "material": "css"}

    def glass_describe(self) -> dict:
        """The calling window's glass as the Mac has it (the self-test's check), {} elsewhere."""
        if sys.platform != "darwin" or self.window is None:
            return {}
        from .._labapp.mac import glass as macglass
        return macglass.describe(self.window)

    def _watch_glass(self) -> None:
        """Reduce Transparency or Increase Contrast switched in System Settings: each window told."""
        if getattr(self, "_glass_watched", False):
            return
        self._glass_watched = True
        import threading

        from .._labapp import glass

        def changed(settings: dict) -> None:
            script = f"window.FA && window.FA.glass && window.FA.glass.systemChanged({json.dumps(settings)})"
            for w in list(self._windows.values()):   # (off the main thread: evaluate_js waits for it)
                threading.Thread(target=lambda w=w: w.evaluate_js(script), daemon=True).start()
        glass.watch(changed)

    def fonts(self) -> list[str]:
        return get_font_index().families()

    # Settings are read and written under one lock: requests arrive on several threads at once
    # (a tab remembered while a toggle saves), and a read must never meet a write half done

    def prefs_get(self) -> dict:
        with self._lock:
            return self._prefs()

    def _prefs(self) -> dict:
        stored = _read_prefs_file()
        if stored and stored.get("prefs_version") != PREFS_VERSION:
            if stored.get("prefs_version") in (None, 1):
                # Version 1 saved every default alongside real choices, which froze positions in
                # points; keep only real choices so the centimetre default applies
                stored = {k: v for k, v in stored.items() if not (k == "units" and v == "pt")}
            if stored.get("prefs_version") in (None, 1, 2) and "agents" not in stored and agentchat.CHOSEN not in stored:
                # AI agents were off by default before version 3, so an off was never written (only
                # what differs from the defaults is): a file without "agents" is read as off, and
                # agentchat.settle keeps that only if the tab was used (an agentChat* setting, its
                # activity list); else it's on now. Written down, so it's read this way only once
                was = agentchat.settle({}, {**stored, "agents": False}, config_dir())
                if not was["agents"]:
                    stored.update({"agents": False, agentchat.CHOSEN: True})
            stored = _choices_only(stored)
            stored["prefs_version"] = PREFS_VERSION
            _write_prefs_file(stored)
        elif any(k in stored for k in RETIRED_PREFS):
            stored = _choices_only(stored)   # (a retired setting left by an older version: dropped, the rest kept)
            _write_prefs_file(stored)
        prefs = dict(PREFS_DEFAULTS)
        prefs.update({k: v for k, v in stored.items() if k != "prefs_version"})
        # (History's settings whole, on unless the person turned it off: figurehistory.rules)
        prefs["history"] = figurehistory.rules(stored.get("history"))
        # (on unless the person turned it off: labapp's agentchat.settle)
        return agentchat.settle(prefs, stored, config_dir())

    def prefs_set(self, prefs: dict) -> dict:
        prefs = agentchat.chosen(prefs or {})   # (Preferences ▸ AI agents' switch: the person's own, kept)
        with self._lock:
            self._prefs()   # brings an older settings file up to date first
            stored = _read_prefs_file()
            stored.update(prefs or {})
            stored["prefs_version"] = PREFS_VERSION
            _write_prefs_file(_choices_only(stored))
            got = self._prefs()
        if "agents" in prefs:
            # (AI agents off: any still working stop now; on: the programs looked for, in the background)
            self._agentchat_gate.switched(bool(prefs["agents"]))
        return got

    # The AI agents tab (labapp's agentchat.py and web/agentchat.js; Preferences ▸ AI agents) -----------

    def agentchat(self, action: str, payload: dict | None = None) -> dict:
        """The tab's one call (agentchat.AgentChatApi), noting which window each conversation is for.
        A message for a figure never saved (no file, so no folder) is refused while the switch is on:
        the agent would otherwise work in the home folder (the tab keeps Send off until it's saved)."""
        if action == "send" and self._agentchat_gate.on():
            ctx = (payload or {}).get("context") if isinstance((payload or {}).get("context"), dict) else {}
            if not (ctx.get("path") or ctx.get("folder")):
                return {"error": "Save the figure first: the agent works in the figure's folder, and an unsaved figure has none yet."}
        got = super().agentchat(action, payload)
        cid = got.get("conversation") if isinstance(got, dict) else None
        win = self._caller_win()
        if cid and win is not None:
            self._agent_talks.setdefault(win, set()).add(cid)
        return got

    def stop_agents(self) -> None:
        """mosaic quitting: every AI agent still working stopped (nothing was imported if none ran)."""
        self._agentchat_gate.shutdown()

    def document_changed(self, path: str | None) -> dict:
        """Whether the document's file has changed on disk since mosaic last read or wrote it
        (something else wrote it: another program, an AI agent). {"changed", "stamp"}."""
        if not path:
            return {"changed": False, "stamp": None}
        path = os.path.abspath(os.path.expanduser(path))
        key = _same_file(path)
        was, now = self._disk.get(key), _stamp(path)
        if not was or not now or now == was["stamp"]:
            return {"changed": False, "stamp": now}
        sha = _digest(path)
        if sha is not None and sha == was["sha"]:   # (only its date changed)
            self._disk[key] = {"stamp": now, "sha": sha}
            return {"changed": False, "stamp": now}
        return {"changed": True, "stamp": now}

    def _note_disk(self, path: str) -> None:
        """The document's file as mosaic has just read or written it."""
        stamp = _stamp(path)
        if stamp is not None:
            self._disk[_same_file(path)] = {"stamp": stamp, "sha": _digest(path)}

    def recent_colour(self, colour: str) -> list:
        """A colour applied (the editor's colour menus' Recent row): put first in the recent colours,
        which every window and figure shares and are kept between launches. Read and written under
        the settings' lock, so two windows adding at once both count. Returns the list."""
        with self._lock:
            self._prefs()   # (an older settings file brought up to date first)
            stored = _read_prefs_file()
            stored["recent_colours"] = recent = add_recent_colour(stored.get("recent_colours") or [], colour)
            stored["prefs_version"] = PREFS_VERSION
            _write_prefs_file(_choices_only(stored))
        return recent

    def sample_colour(self, doc: dict, page_index: int, point: list[float]) -> str | None:
        """The colour drawn at a point of a page, as the export draws it ("#rrggbb"; None off the
        page): the editor's eyedropper."""
        from ..export.run import page_colour_at
        with self._thumb_lock:
            return page_colour_at(doc, int(page_index), float(point[0]), float(point[1]), fonts=get_font_index())

    # Spelling (_labapp/spelling.py: spellcheck(action, payload) is its one method). Learned words
    # are the suite's shared file, which prose reads too, and taught to the Mac's own dictionary; a
    # test copy (MOSAIC_HOME) keeps its own and never teaches the Mac
    def _spelling_options(self) -> dict:
        home = os.environ.get("MOSAIC_HOME")
        if not home:
            return {}
        return {"teach_system": False, "learned": os.path.join(home, "spelling", "learned-words.txt"),
                **({"system": False} if os.environ.get("MOSAIC_SPELLING") == "words" else {})}

    def _remember(self, path: str) -> None:
        prefs = self.prefs_get()
        recent = ([path] + [p for p in prefs.get("recent", []) if p != path])[:12]
        self.prefs_set({"recent": recent})
        self._on_mac_menus("set_recent", recent)   # File > Open Recent

    # A page dragged from one window's Pages list into another (Mac) ------------------------------

    def _page_target(self, at=None):
        """The other window under the pointer, and where the pointer is in it (macdrag.page_target)."""
        if sys.platform != "darwin" or len(self._windows) < 2:
            return None
        from webview.platforms.cocoa import BrowserView

        from . import macdrag
        from .keycheck import on_main
        me, views = self._caller_win(), {}
        for win, w in list(self._windows.items()):
            inst = BrowserView.instances.get(getattr(w, "uid", None))
            if win != me and inst is not None and inst.webview is not None:
                views[win] = inst.webview
        return on_main(lambda: macdrag.page_target(views, at)) if views else None

    def _tell(self, win: str, script: str):
        w = self._windows.get(win)
        return w.evaluate_js(script) if w is not None else None

    def page_drag_over(self, on: bool, at: list | None = None) -> str | None:
        """A page from the calling window's Pages list dragged outside it: the mosaic window under
        the pointer shows where a copy would go, and its document's name comes back; on=False (or
        no window under the pointer any more) takes that away."""
        target = self._page_target(at) if on else None
        last, self._page_over = self._page_over, target[0] if target else None
        if last and last != self._page_over:
            self._tell(last, "window.FA && window.FA.pageDragOver(null, null)")
        if not target:
            return None
        win, x, y = target
        return self._tell(win, f"window.FA && window.FA.pageDragOver({x}, {y})")

    def page_drop(self, got: dict, at: list | None = None) -> dict:
        """Letting go of a page dragged out of the calling window's Pages list (got: it as a
        one-page figure, as figure_pages gives): the mosaic window under the pointer adds a copy
        where it's dropped and comes to the front. {"to": its document's name}, else {}."""
        target = self._page_target(at)
        self.page_drag_over(False)
        if not target:
            return {}
        win, x, y = target
        name = self._tell(win, f"window.FA && window.FA.pageDrop({json.dumps(got)}, {x}, {y})")
        if not name:
            return {}
        self._show(self._windows[win])
        return {"to": name}

    # The Mac menu bar (macmenu.py) --------------------------------------------------------------

    def _on_mac_menus(self, name: str, *args) -> bool:
        """Run a macmenu function on the main thread, in the app window on a Mac."""
        if self.window is None or sys.platform != "darwin":
            return False
        from PyObjCTools import AppHelper

        from . import macmenu
        AppHelper.callAfter(getattr(macmenu, name), *args)
        return True

    def set_menus(self, spec: list) -> bool:
        """The editor's menus, for the menu bar on a Mac (macmenu.build; once, by the first window
        to ask: they're the same in every window); nothing elsewhere."""
        return self._on_mac_menus("build", self.window, self, spec, self.prefs_get().get("recent", []))

    def menu_checks(self, checks: dict) -> bool:
        """Ticks on the Mac menu bar's items: {action: on}, from the window in front (another
        window's ticks wait until it comes to the front, when it sends them again)."""
        w = self.window
        return self._on_mac_menus("set_checks", checks, w.uid if w is not None else None)

    # Documents -------------------------------------------------------------------------

    def new_document(self) -> dict:
        """A blank figure, its page the size Settings gives new documents."""
        return model.new_document(page=self.prefs_get().get("new_page"))

    def sample_document(self) -> dict:
        """The sample figure (data/sample.mff, made by tools/make_sample.py): four small plots
        as panels a-d, to try things on. An unsaved figure of its own, never the file itself."""
        path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "sample" + docfile.EXTENSION)
        doc = docfile.load(path)
        doc["meta"]["title"] = "Sample figure"
        return doc

    def open_document(self, path: str, slides: list[int] | None = None) -> dict:
        """A document, or a PowerPoint deck's slides (the numbers chosen; default all) as a new
        unsaved one."""
        path = os.path.abspath(os.path.expanduser(path))
        if path.lower().endswith(DECK_EXTENSIONS):
            got = self.deck_pages(path, slides or list(range(1, len(self._deck(path)["importer"].slides) + 1)))
            doc = model.new_document(got["name"])
            doc["pages"], doc["assets"] = got["pages"], got["assets"]
            doc["meta"]["imported_from"] = path
            return {"doc": doc, "path": None, "report": got["report"],
                    "suggested": os.path.splitext(path)[0] + docfile.EXTENSION}
        doc = docfile.load(path)
        self._note_disk(path)
        self._remember(path)
        # Saved by a newer mosaic: saving it here could drop what this version doesn't know
        saved_by = (doc.get("meta") or {}).get("saved_by")
        newer = saved_by if parse_version(saved_by) > parse_version(__version__) else None
        # (a figure exported with its history: the editor takes it in once the figure is open,
        # history_import_file, so a big history doesn't hold up the opening)
        try:
            carries = self._history_service().has_history(path)
        except Exception:   # noqa: BLE001
            carries = False
        return {"doc": doc, "path": path, "report": [], "newer": newer, "history": carries}

    def figure_pages(self, path: str) -> dict:
        """Another document's pages, to add to the one open (a .mosaic dropped on the window), with
        what they use from that document: pictures, symbols, swatches, text and object styles."""
        path = os.path.abspath(os.path.expanduser(path))
        doc = docfile.load(path)
        return {"name": os.path.splitext(os.path.basename(path))[0], "pages": doc.get("pages", []),
                **{k: doc.get(k) or ({} if k == "assets" else []) for k in
                   ("assets", "symbols", "swatches", "text_styles", "object_styles")}}

    def figure_upload(self, name: str, data_b64: str) -> dict:
        """A mosaic document dropped in the browser (its bytes, with no path to it): its pages, as
        figure_pages."""
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, os.path.basename(name) or "figure" + docfile.EXTENSION)
            with open(path, "wb") as fh:
                fh.write(base64.b64decode(data_b64))
            return self.figure_pages(path)

    # PowerPoint slides: decks opened or dropped (through the slide picker), slides and shapes
    # copied or dragged out of PowerPoint ---------------------------------------------------------

    def _keep_deck(self, key: str, entry: dict) -> None:
        self._decks.pop(key, None)
        self._decks[key] = entry
        while len(self._decks) > DECKS_KEPT:
            self._decks.pop(next(iter(self._decks)))

    def _deck(self, key: str) -> dict:
        """A deck imported whole: `key` is its path (imported again once the file changes), or
        the key of copied, dragged or uploaded slides (_deck_bytes)."""
        with self._deck_lock:
            d = self._decks.get(key)
            if d and d["path"]:
                st = os.stat(d["path"])
                if (st.st_mtime, st.st_size) != d["stamp"]:
                    d = None
            if d is None:
                if not os.path.isfile(key):
                    raise FileNotFoundError(f"{key} isn't there any more")
                from ..importers.pptx import DeckImporter
                st = os.stat(key)
                imp = DeckImporter(key, None, True, None)
                imp.run(None)
                d = {"key": key, "path": key, "stamp": (st.st_mtime, st.st_size), "importer": imp,
                     "name": os.path.splitext(os.path.basename(key))[0], "thumbs": {}}
                self._keep_deck(key, d)
            return d

    def _deck_bytes(self, data: bytes, name: str, dirs: list[str]) -> str:
        """Slides as bytes (copied, dragged in, or a deck dropped in the browser), imported whole;
        their key. Pictures are relinked to figure files in `dirs`."""
        key = "copied:" + hashlib.sha256(data).hexdigest()[:20]
        with self._deck_lock:
            if key not in self._decks:
                from ..importers.pptx import DeckImporter
                imp = DeckImporter(data, None, True, None, name=name, index=self._relink_index(dirs))
                imp.run(None)
                self._keep_deck(key, {"key": key, "path": None, "importer": imp, "name": name, "thumbs": {}})
        return key

    def _relink_index(self, dirs: list[str]):
        """The figure files in some folders, to relink pictures to; kept a minute for the next
        paste (with the files' hashes worked out meanwhile)."""
        from ..importers.relink import CandidateIndex
        if self._index and self._index[0] == tuple(dirs) and time.time() - self._index[1] < 60:
            return self._index[2]
        index = CandidateIndex(list(dirs))
        self._index = (tuple(dirs), time.time(), index)
        return index

    def _paste_dirs(self, source: str | None, doc_path: str | None) -> list[str]:
        """Where the original figure files of pictures from PowerPoint may be: near the deck they
        came from; for copied slides, which don't say, near each deck PowerPoint has open; and
        near the figure being worked on."""
        from ..importers.relink import default_search_dirs
        decks = [source] if source and os.path.isfile(source) else powerpoint.open_decks()
        dirs = [d for deck in decks for d in default_search_dirs(deck)]
        if doc_path:
            dirs += default_search_dirs(doc_path)
        return [d for d in dict.fromkeys(dirs) if os.path.isdir(d)]

    def deck_slides(self, key: str) -> dict:
        """A deck's slides for the slide picker: {"key", "name", "width", "height", "slides":
        [{"n", "title", "hidden"}]}. Imported whole now, so the pictures of the slides and the
        slides chosen come quickly."""
        if not key.startswith("copied:"):
            key = os.path.abspath(os.path.expanduser(key))
        d = self._deck(key)
        imp = d["importer"]
        return {"key": key, "name": d["name"], "width": imp.width, "height": imp.height, "slides": imp.slide_info()}

    def deck_thumbnail(self, key: str, n: int, width_px: int = 320) -> str:
        """Slide n drawn small, as a PNG data URL."""
        d = self._deck(key)
        if n not in d["thumbs"]:
            from ..export.run import page_thumbnail
            with self._thumb_lock:
                im = page_thumbnail(d["importer"].doc, int(n) - 1, int(width_px), fonts=get_font_index())
            buf = io.BytesIO()
            im.save(buf, "PNG", optimize=True)
            d["thumbs"][n] = "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode("ascii")
        return d["thumbs"][n]

    def deck_pages(self, key: str, numbers: list[int]) -> dict:
        """Slides as pages (copies), with the pictures they use and what importing them found:
        {"name", "pages", "assets", "report"}."""
        if not key.startswith("copied:"):
            key = os.path.abspath(os.path.expanduser(key))
        d = self._deck(key)
        imp = d["importer"]
        numbers = [int(n) for n in numbers if 1 <= int(n) <= len(imp.slides)]
        pages = json.loads(json.dumps([imp.doc["pages"][n - 1] for n in numbers]))
        used: set[str] = set()

        def walk(o):
            if isinstance(o, dict):
                if isinstance(o.get("asset"), str):
                    used.add(o["asset"])
                for v in o.values():
                    walk(v)
            elif isinstance(o, list):
                for v in o:
                    walk(v)

        walk(pages)
        assets = json.loads(json.dumps({aid: a for aid, a in imp.doc["assets"].items() if aid in used}))
        return {"name": d["name"], "pages": pages, "assets": assets, "report": imp.report_for(numbers)}

    def deck_upload(self, name: str, data_b64: str) -> str:
        """A deck dropped in the browser (its bytes, with no path to it): its key for the picker."""
        return self._deck_bytes(base64.b64decode(data_b64), os.path.splitext(os.path.basename(name))[0], [])

    def _office_paste(self, kind: str, got: dict, doc_path: str | None) -> dict:
        """Slides or shapes from PowerPoint, as Paste puts them on the page: {"kind": "slides",
        "key", "name", "pages", "assets", "report"} or {"kind": "shapes", "items", "assets", "report"}."""
        dirs = self._paste_dirs(got.get("source"), doc_path)
        if kind == "slides":
            key = self._deck_bytes(got["data"], "Copied slides", dirs)
            return {"kind": kind, "key": key, **self.deck_pages(key, list(range(1, len(self._decks[key]["importer"].slides) + 1)))}
        from ..importers.gvml import import_shapes
        items, assets, report = import_shapes(got["data"], index=self._relink_index(dirs))
        return {"kind": kind, "items": items, "assets": assets, "report": report}

    def powerpoint_slides(self, refs: list[dict], decks: list[str] | None = None) -> dict:
        """Slides dragged out of PowerPoint (their references): the decks PowerPoint has open
        that have them, as last saved: {"found": [{"path", "name", "numbers"}]}. `decks`: the
        ones to look in instead (the editor self-test's)."""
        found = powerpoint.find_slides(refs, decks)
        for f in found:
            f["name"] = os.path.basename(f["path"])
        return {"found": found}

    def take_dropped(self, token: str, doc_path: str | None = None) -> dict:
        """Slides or shapes dragged in from PowerPoint with their contents, as a paste of them."""
        got = self._dropped.pop(token, None)
        return self._office_paste(got["kind"], got, doc_path) if got else {"kind": "none"}

    def dropped_package(self, kind: str, data_b64: str, doc_path: str | None = None) -> dict:
        """Slides dropped on the page with their contents as PowerPoint's web data (what a
        Chromium web view is handed, if PowerPoint for Windows offers it), as a paste of them."""
        return self._office_paste(kind, {"data": base64.b64decode(data_b64), "source": None}, doc_path)

    def save_document(self, doc: dict, path: str, auto: bool = False, save_as_from: str | None = None,
                      choice: str | None = None, remember: bool = True) -> dict:
        """Save a document (auto: AutoSave's own save). With History on (figurehistory.py; on unless
        the person turned it off) the figure carries its id, given now if it has none, and the save
        keeps a checkpoint (AutoSave's saves as often as the while-editing one). With History off,
        nothing is kept (since 9 Dec 2026: before, the file saved over was kept as an earlier
        version), except a file changed outside mosaic (_keep_outside). save_as_from: the file
        the figure was before Save As (the new file's history starts with that one's past).
        choice: the person's answer for a copy of a figure made outside mosaic, when History's
        settings say to ask ({"ask": True} comes back first, with nothing written). remember False:
        not in Open Recent (the command line's saves)."""
        path = os.path.abspath(os.path.expanduser(path))
        path = docfile.with_extension(path)   # (an older .mosaic or .figasm document saves as itself)
        history = self._history_on()
        # The file changed on disk since mosaic last read or wrote it (another program, an AI agent):
        # that version is kept before this save goes over it, whatever AutoSave's pace, History on
        # or off (a named checkpoint in History; a file that isn't a figure any more, a copy beside it)
        outside = self.document_changed(path)["changed"]
        placed = self._history_place(doc, path, save_as_from, choice) if history else {}
        if placed.get("ask"):
            return {"ask": True, "path": path}
        kept_as = self._keep_outside(doc, path, history) if outside else None
        if placed.get("first") and not outside:
            self._keep_first(doc, path)
        warnings = docfile.save(doc, path)
        self._note_disk(path)
        if remember:
            self._remember(path)
        out = {"path": path, "warnings": warnings}
        if outside:
            out["outside"] = True
            if kept_as:
                out["outside_copy"] = kept_as
        if history or figurehistory.doc_id(doc):
            out["document_id"] = figurehistory.doc_id(doc)
        if history:
            self._history_saved(doc, path, auto)
        return out

    OUTSIDE_NOTE = "Its file as changed outside mosaic, before mosaic saved over it"

    def _keep_outside(self, doc: dict, path: str, history: bool) -> str | None:
        """The file as something else left it (another program, an AI agent), kept before mosaic
        saves over it, History on or off, so a file's contents are never replaced without a copy:
        a named checkpoint in the figure's History (labapp's HistoryService.keep_outside). With
        History off that's the one thing kept, and the figure takes an id for it (the one History
        would give it: the history brought in for its file, else a new one; never another figure's,
        as a copy made outside mosaic carries), so its panel finds it. A file that isn't a figure
        any more (History can't take it) is copied beside itself, "<name> (changed outside mosaic
        <date time>)<ext>", which is returned (else None). Never in the way of the save."""
        svc = self._history_service()
        ident = figurehistory.doc_id(doc)
        try:
            files = figurehistory.file_files(path)
        except Exception as exc:   # noqa: BLE001 (not a figure any more: kept as it is, beside it)
            self._history_note("reading a file changed outside mosaic", exc)
            return self._keep_outside_beside(path)
        try:
            if not history:
                status = self.history_status(ident, path)
                if not ident or status == "copy":
                    adopted = figurehistory.adopted_at(svc.store, path) if (svc.exists() and not ident) else None
                    ident = adopted or new_document_id()
                    figurehistory.set_id(doc, ident)
            if not ident:
                raise ValueError("the figure has no History id")
            svc.keep_outside(ident, files, self.OUTSIDE_NOTE, path=path, name=os.path.basename(path))
            return None
        except Exception as exc:   # noqa: BLE001 (the save goes ahead, the file kept the other way)
            self._history_note("keeping a file changed outside mosaic", exc)
        return self._keep_outside_beside(path)

    def _keep_outside_beside(self, path: str) -> str | None:
        """A file changed outside mosaic that History can't take, copied beside itself as it is."""
        stem, ext = os.path.splitext(path)
        stamp = time.strftime("%Y-%m-%d %H.%M", time.localtime())
        dest, n = f"{stem} (changed outside mosaic {stamp}){ext}", 1
        while os.path.exists(dest):
            n += 1
            dest = f"{stem} (changed outside mosaic {stamp}, {n}){ext}"
        try:
            shutil.copy2(path, dest)
            return dest
        except OSError as exc:
            print(f"Couldn't keep the version of {path} changed outside mosaic: {exc}", file=sys.stderr, flush=True)
            return None

    def rename_document(self, path: str, name: str) -> dict:
        """Rename a saved document's file where it is (the title bar's name, File > Rename): the
        name without its extension, which stays (.mff, or an older document's .mosaic or .figasm).
        Never over another file, never moved to another folder; unsaved changes stay unsaved.
        {"path": the new path} or {"error": why not, to show}. Linked pictures are found from
        the document's folder, which doesn't change."""
        path = os.path.abspath(os.path.expanduser(path))
        ext = docfile.extension_of(path) or docfile.EXTENSION
        name = (name or "").strip()
        if name.lower().endswith(ext.lower()):
            name = name[:-len(ext)].rstrip()
        bad = set('/\\:<>"|?*') if os.name == "nt" else set("/\\:")   # (Finder shows a ":" as "/")
        if not name:
            return {"error": "Type a name for the file."}
        if any(ch in bad for ch in name) or name.startswith("."):
            return {"error": f"A file name can't start with a full stop or contain {' '.join(sorted(bad))}."}
        if not os.path.isfile(path):
            return {"error": f"{os.path.basename(path)} isn't in its folder any more (moved or deleted?). "
                             "Save it again to put it somewhere."}
        new = os.path.join(os.path.dirname(path), name + ext)
        if new == path:
            return {"path": path}
        if os.path.exists(new) and not os.path.samefile(new, path):   # (a change of case alone is the same file)
            return {"error": f"There's already a file called {name + ext} in that folder."}
        old_key = _same_file(path)
        try:
            os.rename(path, new)
        except OSError as err:
            return {"error": f"Couldn't rename it: {err.strerror or err}."}
        # (its history follows, History on or off, and so does one brought in from what mosaic kept
        # before History, which the figure hasn't taken up yet; those old copies stay as they are)
        self._history_moved(path, new)
        if old_key in self._disk:
            self._disk[_same_file(new)] = self._disk.pop(old_key)
        # Open Recent and this window's record of its file follow
        recent = [new if _same_file(p) == old_key else p for p in self.prefs_get().get("recent", [])]
        self.prefs_set({"recent": recent})
        self._on_mac_menus("set_recent", recent)
        for state in self._win_state.values():
            if state.get("path") == old_key:
                state["path"] = _same_file(new)
        return {"path": new}

    def autosave(self, doc: dict, key: str, doc_path: str | None = None) -> dict:
        """A window's recovery copy of its unsaved work (doc_path: the document's file, so
        recovering it opens as that document): crash recovery, the same with History on or off.
        With History on, a figure it knows also gets a checkpoint every few minutes of unsaved
        editing (the copies kept while editing, autosave/history/, stopped 9 Dec 2026: History
        has them; the recovery copy always has the newest of the work)."""
        d = os.path.join(config_dir(), "autosave")
        os.makedirs(d, exist_ok=True)
        self.claim_autosave(key)
        path = self.autosave_path(key)
        docfile.save(doc, path, prune=False)
        with open(os.path.join(d, f"{key}.json"), "w", encoding="utf-8") as fh:
            json.dump({"path": doc_path}, fh)
        if self._history_on():
            self._history_editing(doc, doc_path)   # (a checkpoint every few minutes of unsaved editing)
        win = self._caller_win()
        if win is not None:
            self._autosaved_at[win] = time.time()
        return {"path": path}

    @staticmethod
    def autosave_path(key: str) -> str:
        """A window's recovery copy: <key>.mff, or the .mosaic one an earlier mosaic left that this
        window recovered, which it goes on writing (so there's never two of one window's work)."""
        d = os.path.join(config_dir(), "autosave")
        return next((p for p in (os.path.join(d, key + ext) for ext in docfile.LEGACY_EXTENSIONS) if os.path.isfile(p)),
                    os.path.join(d, key + docfile.EXTENSION))

    def claim_autosave(self, key: str) -> bool:
        """This window is keeping this recovery copy (one it writes, or one recovered): locked,
        so another mosaic running at the same time leaves it alone. The lock goes when the
        window closes or mosaic quits, however it quits."""
        if key in self._autosave_locks:
            return True
        if not key.replace("-", "").isalnum():   # (only mosaic's own names)
            return False
        d = os.path.join(config_dir(), "autosave")
        os.makedirs(d, exist_ok=True)
        fh = open(os.path.join(d, f"{key}.lock"), "a+")
        if not _try_lock(fh):
            fh.close()
            return False
        self._autosave_locks[key] = (fh, self._caller_win())
        return True

    def _unlock_autosave(self, key: str) -> None:
        fh, _ = self._autosave_locks.pop(key, (None, None))
        if fh is None:
            return
        _unlock(fh)
        fh.close()
        try:
            os.remove(fh.name)   # mosaic's own lock file
        except OSError:
            pass   # (Windows: another mosaic is looking at it just then)

    def _kept_elsewhere(self, key: str) -> bool:
        """A recovery copy another window or another mosaic is keeping (locked). The asking
        window's own count as left behind (a document it replaced), as before there were locks."""
        if key in self._autosave_locks:
            owner = self._autosave_locks[key][1]
            return owner is not None and owner != self._caller_win() and owner in self._windows
        path = os.path.join(config_dir(), "autosave", f"{key}.lock")
        if not os.path.exists(path):
            return False
        try:
            fh = open(path, "a+")
        except OSError:
            return False
        with fh:
            if not _try_lock(fh):
                return True
            _unlock(fh)
        return False

    def autosaved(self, exclude_key: str | None = None) -> list[dict]:
        """Recovery copies of unsaved documents, newest first (the current session's left out,
        and any another window or mosaic is still keeping), with what's in each so they can
        be told apart."""
        d = os.path.join(config_dir(), "autosave")
        if not os.path.isdir(d):
            return []
        out = []
        for n in os.listdir(d):
            # (recovery copies are .mff; ones left by an earlier mosaic, .mosaic: offered back too)
            key = docfile.strip_extension(n)
            if not docfile.has_extension(n) or (exclude_key and key == exclude_key):
                continue
            if self._kept_elsewhere(key):
                continue
            p = os.path.join(d, n)
            entry = {"path": p, "modified": os.path.getmtime(p), "bytes": os.path.getsize(p),
                     "key": key, "doc_path": self._autosave_doc_path(p)}
            try:
                with zipfile.ZipFile(p) as z:
                    doc = json.loads(z.read(docfile.DOC_NAME))
                pages = doc.get("pages", [])
                entry.update(title=os.path.basename(entry["doc_path"]) if entry["doc_path"]
                             else (doc.get("meta") or {}).get("title") or "Untitled figure", pages=len(pages),
                             objects=sum(len(pg.get("items", [])) for pg in pages))
            except (OSError, ValueError, KeyError, zipfile.BadZipFile):
                entry.update(title="Unreadable copy", pages=0, objects=0)
            out.append(entry)
        return sorted(out, key=lambda e: -e["modified"])

    def delete_autosaves(self, paths: list[str], exclude_key: str | None = None) -> list[dict]:
        """Delete recovery copies (only ever files in mosaic's own autosave folder); returns the
        ones left. The copies kept while editing them before 9 Dec 2026 (autosave/history/) stay
        where they are: History brings in those of saved figures, and nothing of them is removed."""
        d = os.path.realpath(os.path.join(config_dir(), "autosave"))
        for p in paths or []:
            real = os.path.realpath(p)
            key = docfile.strip_extension(os.path.basename(real))
            if os.path.dirname(real) == d and docfile.has_extension(real) and os.path.isfile(real) \
                    and not self._kept_elsewhere(key):
                os.remove(real)   # mosaic's own autosave file
                self._forget_doc_path(key)
        return self.autosaved(exclude_key)

    def discard_autosave(self, key: str) -> bool:
        """The work saved: the window's recovery copy goes."""
        p = self.autosave_path(key)   # (.mff, or a .mosaic one recovered from an earlier mosaic)
        if key.replace("-", "").isalnum() and os.path.exists(p):
            os.remove(p)   # mosaic's own autosave file
        self._forget_doc_path(key)
        self._unlock_autosave(key)
        return True

    def _autosave_doc_path(self, copy: str) -> str | None:
        """The document file a recovery copy is of (its .json beside it), or None: never saved."""
        try:
            with open(docfile.strip_extension(copy) + ".json", encoding="utf-8") as fh:
                return json.load(fh).get("path")
        except (OSError, ValueError, AttributeError):
            return None

    def _forget_doc_path(self, key: str) -> None:
        if key.replace("-", "").isalnum():
            p = os.path.join(config_dir(), "autosave", f"{key}.json")
            if os.path.exists(p):
                os.remove(p)   # mosaic's own note beside a recovery copy

    def recovery_history(self, key: str) -> list[dict]:
        """Earlier recovery copies of one session's unsaved work (the Recover dialog's Earlier
        copies…): those mosaic kept while editing before 9 Dec 2026, read where they are (none are
        kept since: History keeps a saved figure's, and the recovery copy has the newest work)."""
        return kept.history_of(key) if key.replace("-", "").isalnum() else []

    def read_kept(self, path: str) -> dict:
        """One of mosaic's own copies (a recovery copy, or one kept before 9 Dec 2026 while editing
        or as an earlier version) as a figure, without it becoming the document's file or going in
        Open Recent."""
        if not kept.is_kept(path):
            raise ValueError("That isn't one of mosaic's kept copies.")
        return {"doc": kept.load(path)}

    # History (figurehistory.py; Settings ▸ History, File ▸ History…) ------------------------------

    def close_history(self) -> bool:
        """mosaic quitting: History's background work (keeping checkpoints tidy, a backup, the
        import) finished or stopped where it safely can, then its store closed (labapp's
        HistoryService.close, up to 5 s). False if something was still going (left to end with
        the app). Nothing to do if History was never used this time."""
        if self._history is None:
            return True
        self._history_quitting = True   # (the start, still counting the copies waiting, begins nothing)
        starting = getattr(self, "_history_starting", None)
        if starting is not None:   # (an import it began is stopped by close)
            starting.join(5)
        return self._history.close()

    def _history_service(self):
        if self._history is None:
            self._history = figurehistory.make_service(lambda: self.prefs_get().get("history"),
                                                       lambda d: self.prefs_set({"history": d}), self._history_notify,
                                                       backup_target=lambda ident: self.backups.target(ident),
                                                       backup_ready=lambda: self.backups.ready())
        return self._history

    @property
    def backups(self):
        """Where figures' History is backed up on GitHub, through mosaic's own GitHub sign-in for
        backups ("mosaic GitHub sign-in (backups)", apart from the updates'): labapp's
        githubaccount.py and historybackup.py. The suite's GitHub App's Client ID is in
        _labapp/githubapp.json (MOSAIC_BACKUP_CLIENT_ID stands in for it); while it's empty, backing
        up isn't set up and nothing is sent. MOSAIC_GITHUB_API / _WEB: a stand-in GitHub. Settings key
        "history_backups" as before: backups made before keep going to the same place."""
        if self._backups is None:
            from .._labapp import githubaccount, historybackup
            from .._labapp.updates import Keystore

            def name_of(ident):
                rec = self._history_service().store.record(ident) if self._history_service().exists() else None
                return (rec or {}).get("name")
            account = githubaccount.Account("mosaic", env="MOSAIC", version=__version__,
                                            make_store=lambda service: Keystore(service, "mosaic"), lock_dir=config_dir())
            self._backups = historybackup.Backups(
                account, "mosaic", self.prefs_get, self.prefs_set, pref="history_backups",
                naming=historybackup.Naming("mosaic", id_chars=8, name_chars=60, strip=(".mff", ".mosaic", ".figasm"),
                                            fallback="figure"),
                doc_name=name_of, last_ok=lambda ident: self._history_service().backup_state(ident).get("last_ok"))
        return self._backups

    def _history_notify(self, notice: dict) -> None:
        """History's quiet notices (all history past the size set; History now on by default, or
        kept off; a long import's progress): the windows are told to fetch them (history("notices"),
        the first to ask shows them); a page with no window of its own (the browser's) asks at its
        start and after each save."""
        for w in list(self._windows.values()):   # (off this thread: evaluate_js waits for the main one)
            threading.Thread(target=lambda w=w: w.evaluate_js("window.FA && window.FA.app.historyNotices()"),
                             daemon=True).start()

    def _history_on(self) -> bool:
        try:
            return self._history_service().enabled()
        except Exception:   # noqa: BLE001 (unreadable settings: History stays off)
            return False

    def _history_note(self, what: str, exc: Exception) -> None:
        """A History step that failed: in the log, never in the way of saving."""
        self._history_service().note(f"{what} failed: {type(exc).__name__}: {exc}")

    def _history_place(self, doc: dict, path: str, save_as_from: str | None, choice: str | None) -> dict:
        """The id the figure about to be saved at `path` carries (set in doc's meta); {"ask": True}
        when the person is to be asked about a copy first."""
        svc = self._history_service()
        ident = figurehistory.doc_id(doc)
        try:
            if save_as_from and not figurehistory.same(save_as_from, path):
                # Save As: a figure of its own, whose history starts with the original's past
                old, ident = ident, new_document_id()   # (its own id even if carrying the history fails)
                if not old:   # (a figure saved before History: the history brought in for its file, if any)
                    old = figurehistory.adopted_at(svc.store, save_as_from)
                if old and svc.store.record(old):
                    svc.store.fork(old, ident, path=path)
            else:
                # (files_fn: what the file being saved over holds, to find the checkpoint a Finder copy
                # is of; a figure carrying another file's id saved where there's no file yet holds
                # nothing, and its history starts at that figure's newest checkpoint)
                got = svc.prepare_save(ident, path, lambda: figurehistory.file_files(path) if os.path.isfile(path) else None,
                                       id_at=figurehistory.id_at, choice=choice)
                if got.get("ask"):
                    return {"ask": True}
                ident = got["doc"]
                # (its first save there with History: the file as it is kept first, _keep_first)
                first = bool(got.get("changed") or got.get("status") == "new")
                figurehistory.set_id(doc, ident)
                return {"first": first}
        except Exception as exc:   # noqa: BLE001 (the figure is saved anyway, with the id it had)
            self._history_note("placing a figure being saved", exc)
        figurehistory.set_id(doc, ident)
        return {}

    def _keep_first(self, doc: dict, path: str) -> None:
        """History on, the figure's first save at `path` with History (an id given or taken up
        now): the file as it is kept first, at its own time, unless History's newest checkpoint is
        the same (labapp's HistoryService.keep_first). A figure saved before History had its
        earlier versions brought in, but not its file as it is; mosaic kept the file saved over
        each time before 9 Dec 2026, and History keeps each save instead, so this is what the
        first save would otherwise go over unkept. Never in the way of the save."""
        ident = figurehistory.doc_id(doc)
        if not ident:
            return
        try:
            self._history_service().keep_first(ident, path, lambda: figurehistory.file_files(path),
                                               name=os.path.basename(path))
        except Exception as exc:   # noqa: BLE001 (the save goes ahead)
            self._history_note("keeping the file before its first save with History", exc)

    def _history_saved(self, doc: dict, path: str, auto: bool) -> None:
        """A checkpoint of the figure just saved (AutoSave's: as often as Settings ▸ History's while-editing one)."""
        ident = figurehistory.doc_id(doc)
        if not ident:
            return
        svc = self._history_service()
        try:
            if auto:   # (AutoSave's saves: a checkpoint as often as Settings ▸ History's while-editing one)
                every = svc.rules()["every_minutes"] * 60
                if not every:
                    return
                last = self._history_auto.get(ident)
                if last is None:
                    latest = svc.store.latest(ident) if svc.store.record(ident) else None
                    last = latest["t"] if latest else 0.0
                if time.time() - last < every:
                    return
            if svc.saved(ident, path, figurehistory.checkpoint_files(doc, path), name=os.path.basename(path)):
                self._history_auto[ident] = time.time()
        except Exception as exc:   # noqa: BLE001 (the file is saved; the checkpoint waits for the next save)
            self._history_note("a checkpoint on saving", exc)

    def _history_editing(self, doc: dict, doc_path: str | None, now: bool = False) -> dict | None:
        """A checkpoint of unsaved work, when it's due (now: at once), of a figure History knows
        at that file (one it doesn't yet, such as a copy made outside mosaic, waits for its save)."""
        ident = figurehistory.doc_id(doc)
        if not ident or not doc_path:
            return None
        svc = self._history_service()
        try:
            rec = svc.store.record(ident) if svc.exists() else None
            if rec is None or not figurehistory.at_home(rec, doc_path):
                return None
            if not now and not svc.editing_due(ident):
                return None
            return svc.editing(ident, figurehistory.checkpoint_files(doc, doc_path), name=os.path.basename(doc_path))
        except Exception as exc:   # noqa: BLE001 (the recovery copy is kept anyway)
            self._history_note("a checkpoint while editing", exc)
            return None

    def _history_moved(self, old: str, new: str) -> None:
        """A figure's file renamed (File > Rename…): its history follows, History on or off (so
        turning it on later still finds it), and so does one brought in for a figure saved before
        History that hasn't taken it up yet. Never makes a store."""
        try:
            self._history_service().moved(old, new)
        except Exception as exc:   # noqa: BLE001 (a figure with an id: its next save puts it right)
            self._history_note("following a renamed file", exc)

    def history(self, action: str, payload: dict | None = None):
        """The History panel's and Settings ▸ History's calls (labapp's web/history.js), as the
        shared HistoryService answers them. Backups are offered (Settings' switch, the panel's line)
        only while this copy is set up for them and signed in to GitHub (historybackup.py): until
        then, nothing said of them."""
        return self._history_service().handle(action, payload or {})

    def history_keep(self, doc: dict, path: str, note: str | None = None) -> dict:
        """File > Save Checkpoint…: the figure as it is now kept in its history, under the note
        (named: kept until deleted). Its entry."""
        svc = self._history_service()
        ident = figurehistory.doc_id(doc)
        if not ident:
            raise ValueError("Save the figure first: its history starts when it's saved.")
        path = os.path.abspath(os.path.expanduser(path))
        if self.history_status(ident, path) == "copy":   # (the editor saves it first: app.saveCheckpoint)
            raise ValueError("This figure is a copy of another, made outside mosaic: save it first, and "
                             "its own history starts.")
        return svc.checkpoint(ident, figurehistory.checkpoint_files(doc, path), (note or "").strip() or None,
                              path=path, name=os.path.basename(path))

    def history_status(self, ident: str | None, path: str | None) -> str:
        """Where the figure open from `path` (its id `ident`) stands in History, changing nothing:
        "off" (History off, and nothing kept of this figure); "none" (no id: its history starts when
        it's saved); "adopt" (no id yet, but the earlier versions mosaic kept of its file were
        brought in, History on or off: the panel shows them, history_adopted, and its next save
        takes them up); "new" (an id History doesn't know); "same"
        (its own file, or one the person chose to have share its history); "moved" (its file
        renamed or moved outside mosaic: its history follows at its next save); "copy" (a copy of
        another figure's file, made outside mosaic, or a figure carrying another file's id: its own
        history starts when it's saved, as Settings ▸ History says). Until it's saved, a copy's
        History panel and Save Checkpoint would be the other figure's."""
        on = self._history_on()
        svc = self._history_service()
        if not svc.exists():
            return "none" if on else "off"
        path = os.path.abspath(os.path.expanduser(path)) if path else None
        if not ident:
            if path and figurehistory.adopted_at(svc.store, path):
                return "adopt"
            return "none" if on else "off"
        rec = svc.store.record(ident)
        if rec is None:
            return "new" if on else "off"
        old = rec.get("path")
        if not old or (path and figurehistory.at_home(rec, path)):
            return "same"
        if not path or (os.path.exists(old) and figurehistory.id_at(old) == ident):
            return "copy"
        return "moved"

    def history_adopted(self, path: str | None) -> str | None:
        """The id of the history brought in for the figure at `path`, saved before History and
        carrying no id yet (history_status "adopt"): what its History panel shows (on or off), and
        the id the editor gives the figure before the panel changes it, so what it had is kept first
        and its next save takes the history up. None: there's none."""
        svc = self._history_service()
        if not path or not svc.exists():
            return None
        return figurehistory.adopted_at(svc.store, os.path.abspath(os.path.expanduser(path)))

    def history_unsaved(self, doc: dict, doc_path: str | None) -> dict | None:
        """The figure as it is in the editor (unsaved work too) kept before the History panel puts
        another checkpoint in it (its beforeChange): History on or off, so a restore can always be
        undone; one the same as the newest isn't kept twice. Never for a copy made outside mosaic
        (that would go in the original's history). Its entry, or None (nothing kept)."""
        ident = figurehistory.doc_id(doc)
        path = os.path.abspath(os.path.expanduser(doc_path)) if doc_path else None
        if not ident or not path or self.history_status(ident, path) not in ("same", "moved"):
            return None
        try:
            return self._history_service().keep_current(ident, figurehistory.checkpoint_files(doc, path),
                                                        name=os.path.basename(path), path=path)
        except Exception as exc:   # noqa: BLE001 (the panel goes on; the restore itself is kept)
            self._history_note("keeping the figure before a change from History", exc)
            return None

    def history_load(self, ident: str, cid: str, path: str | None = None) -> dict:
        """A checkpoint's figure for the editor ({"doc"}), its placed files back in the cache and
        its linked pictures held as they were then (figurehistory.hold_pictures; path: the
        figure's file, to find them by)."""
        doc = figurehistory.checkpoint_doc(self._history_service().store, ident, cid)
        figurehistory.hold_pictures(doc, path)
        return {"doc": doc}

    def history_open_copy(self, ident: str, cid: str, path: str) -> dict:
        """History's Open as Copy: the checkpoint written as a new figure at `path`, with an id of
        its own and a history that starts with the original's up to that checkpoint, its linked
        pictures held as they were then. As save_document returns."""
        path = docfile.with_extension(os.path.abspath(os.path.expanduser(path)))
        store = self._history_service().store
        rec = store.record(ident)
        if rec and figurehistory.same(rec.get("path"), path):
            raise ValueError("That's this figure's own file: choose another name for the copy "
                             "(Restore puts an earlier checkpoint back in this one).")
        doc = figurehistory.checkpoint_doc(store, ident, cid)
        figurehistory.hold_pictures(doc, path)
        new = new_document_id()
        store.fork(ident, new, at=cid, path=path)
        figurehistory.set_id(doc, new)
        return self.save_document(doc, path)

    def history_draft(self, ident: str | None) -> dict | None:
        """The draft of the figure open now, when it isn't its first ({"id", "name"}), for the
        status bar; None otherwise (or with no history)."""
        if not ident:
            return None
        try:
            svc = self._history_service()
            rec = svc.store.record(ident) if svc.exists() else None
        except Exception:   # noqa: BLE001
            return None
        cur = (rec or {}).get("current")
        if not rec or not cur or cur == "v1":
            return None
        return {"id": cur, "name": ((rec.get("versions") or {}).get(cur) or {}).get("name") or cur}

    def history_thumbnail(self, ident: str, cid: str) -> str | None:
        """Page 1 of a checkpoint, small, as a PNG data URL (drawn once, then kept on disk:
        while the checkpoint is: figurehistory.thumbnail); None if it can't be drawn, or pictures are
        turned off (Settings ▸ History). One at a time, beside saving."""
        try:
            with self._thumb_lock:
                out = figurehistory.thumbnail(self._history_service(), ident, cid, fonts=get_font_index())
            if not out:
                return None
            with open(out, "rb") as fh:
                return "data:image/png;base64," + base64.b64encode(fh.read()).decode("ascii")
        except Exception as exc:   # noqa: BLE001 (a row without its picture)
            self._history_note("a checkpoint's thumbnail", exc)
            return None

    # States of a figure held to compare or combine (figuresides.py) ............................

    @property
    def sides(self):
        if self._sides is None:
            from .figuresides import Sessions
            self._sides = Sessions()
        return self._sides

    def _side_doc(self, spec: dict, current: dict | None) -> tuple[dict, tuple | None]:
        """One state: {"current": true} (the editor's figure, as given) or {"doc": id, "id":
        checkpoint id}. (doc, where its pictures come from: (id, checkpoint) or None)."""
        if spec.get("current"):
            if current is None:
                raise ValueError("The figure as it is wasn't given.")
            return json.loads(json.dumps(current)), None
        ident, cid = spec.get("doc"), spec.get("id")
        if not ident or not cid:
            raise ValueError("Which checkpoint?")
        # (the figure only: each page's pictures are put in the cache when it's drawn)
        doc = figurehistory.checkpoint_doc(self._history_service().store, ident, cid, pages=[])
        return doc, (ident, cid)

    def history_sides_open(self, specs: dict, current: dict | None = None) -> dict:
        """Hold states of a figure ({name: {"current": true} | {"doc", "id"}}) to compare or combine:
        {"token", "sides": {name: {"pages": [{"id", "name", "width", "height"}], "title"}}}."""
        sides, origins = {}, {}
        for name, spec in (specs or {}).items():
            sides[name], origins[name] = self._side_doc(spec or {}, current)
        token = self.sides.open(sides, origins=origins)
        return {"token": token, "sides": {n: {"title": (d.get("meta") or {}).get("title") or "",
                                               "pages": [{"id": p.get("id"), "name": p.get("name") or "",
                                                          "width": p.get("width"), "height": p.get("height")}
                                                         for p in d.get("pages") or []]}
                                           for n, d in sides.items()}}

    def history_sides_close(self, token: str) -> bool:
        self.sides.close(token)
        return True

    def _side_pictures(self, token: str, name: str, index: int) -> dict:
        """A held state with page `index`'s pictures in the cache (a checkpoint's, put there now)."""
        s = self.sides.get(token)
        doc = s["sides"][name]
        origin = (s.get("origins") or {}).get(name)
        done = s.setdefault("pictures", set())
        if origin and (name, index) not in done:
            figurehistory.checkpoint_doc(self._history_service().store, origin[0], origin[1], pages=[index])
            done.add((name, index))
        return doc

    def history_side_png(self, token: str, name: str, index: int, px: int) -> bytes | None:
        """A held state's page drawn about px wide: the PNG (the server's sides/ URL)."""
        from . import figuresides
        doc = self._side_pictures(token, name, index)
        s = self.sides.get(token)
        with self._side_lock:
            return figuresides.page_png(doc, int(index), int(px), fonts=get_font_index(), pictures=self._history_service().pictures,
                                        origin=(s.get("origins") or {}).get(name), held=s.setdefault("drawn", {}))

    def history_side_boxes(self, token: str, name: str, index: int) -> dict:
        """A held state's page: {"size": [w, h] in points, "boxes": {object id: [x0, y0, x1, y1]}}."""
        from . import figuresides
        doc = self._side_pictures(token, name, index)
        return {"size": figuresides.page_size(doc, int(index)), "boxes": figuresides.boxes(doc, int(index), fonts=get_font_index())}

    def history_side_diff(self, token: str, a: str, b: str) -> dict:
        """What changed from held state a to b, object by object (figurediff.compare)."""
        from . import figurediff
        return figurediff.compare(self.sides.side(token, a), self.sides.side(token, b))

    # Export with History, and opening one ......................................................

    def history_export(self, path: str, dest: str) -> dict:
        """File ▸ Export with History…: the figure saved at `path` (the editor saves it first) as a
        figure file at `dest` carrying its whole history (every draft and name; its linked pictures'
        held marks left out). History on or off. {"path", "bytes"}."""
        path = os.path.abspath(os.path.expanduser(path))
        dest = docfile.with_extension(os.path.abspath(os.path.expanduser(dest)))
        if figurehistory.same(path, dest):
            raise ValueError("Choose another name: that's the figure's own file.")
        ident = figurehistory.id_at(path)
        svc = self._history_service()
        if not ident or not svc.exists() or svc.store.record(ident) is None:
            raise ValueError("This figure has no history yet: History keeps one once it's on and the figure is saved.")
        tmp = f"{dest}.{os.getpid()}.export-source{docfile.EXTENSION}"
        try:
            figurehistory.without_held(path, tmp)
            got = svc.export_history(ident, tmp, dest)
        finally:
            if os.path.exists(tmp):
                os.remove(tmp)   # (this call's own copy)
        return {"path": dest, "bytes": got.get("bytes", os.path.getsize(dest))}

    def history_import_file(self, path: str) -> dict | None:
        """The history a figure file carries (Export with History), taken in when it's opened: None
        (it carries none); {"status": "off"} (History off: nothing written; the editor offers to
        turn it on); else {"status": "new" | "joined" | "unchanged", "doc", "drafts": [names of
        drafts that came in], "latest": the open draft's newest checkpoint when it moved ahead of
        the file (the editor puts it in), or None}."""
        path = os.path.abspath(os.path.expanduser(path))
        svc = self._history_service()
        got = svc.import_history(path)
        if not got or got.get("status") == "off":
            return got
        ident = got.get("doc")
        added = set(got.get("added") or [])
        names = [v["name"] for v in svc.store.versions(ident) if v.get("id") in added] if ident and added else []
        latest = svc.store.latest(ident) if got.get("reload") and ident else None
        if latest and figurehistory.id_at(path) != ident:
            latest = None
        return {"status": got.get("status"), "doc": ident, "drafts": names, "latest": latest}

    # Backups to GitHub (labapp's githubaccount.py and historybackup.py: self.backups) ................

    def history_backup(self, action: str, payload: dict | None = None):
        """Settings ▸ History's GitHub sign-in line (labapp's web/history.js historyAccount):
        "status", "check", "sign_in", "sign_in_cancel", "sign_out", "list". Its words on failure."""
        from .._labapp.historybackup import BackupError
        try:
            return self.backups.handle(action, payload or {})
        except BackupError as exc:
            raise ValueError(str(exc)) from None

    def history_backups(self) -> list[dict]:
        """File ▸ Restore from Backup…: the figures backed up to the signed-in GitHub account
        ([{"owner", "name", "id", "title", "pushed", "updated" (the same), "url"}], newest first)."""
        from .._labapp.historybackup import BackupError
        try:
            return [{**b, "updated": b.get("pushed")} for b in self.backups.list()]
        except BackupError as exc:
            raise ValueError(str(exc)) from None

    def history_restore_backup(self, url: str) -> dict:
        """A figure's History brought in from its backup on GitHub (History must be on): {"doc",
        "status", "name" (the figure's), "latest" (its open draft's newest checkpoint)}. The editor
        then asks where to keep the figure (history_backup_open). `url`: a backup's address on
        GitHub (or owner/name), a folder or a file:// address."""
        from .._labapp.historybackup import BackupError, parse_url
        url = (url or "").strip()
        if not re.match(r"^(https?://|file://|/)", url):
            if re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", url):
                url = f"{self.backups_web()}/{url}"
            else:
                raise ValueError("That isn't a backup's address (such as https://github.com/you/mosaic-figure-1a2b3c4d).")
        svc = self._history_service()
        if not svc.enabled():   # (said before anything is asked of GitHub)
            raise ValueError("History is off. Turn it on in Settings ▸ History to bring a backup in.")
        place = parse_url(url) if url.startswith(("http://", "https://")) else None
        if url.startswith(("http://", "https://")) and not place:
            raise ValueError("That isn't a backup's address (such as https://github.com/you/mosaic-figure-1a2b3c4d).")
        try:
            if place:
                src = self.backups.source(*place)
                got = svc.restore_backup(src["url"], src["token"], username=src["username"])
            else:
                got = svc.restore_backup(url, None)
        except BackupError as exc:
            raise ValueError(str(exc)) from None
        ident = got.get("doc")
        if ident and place:
            self.backups.restored(ident, *place)
        rec = svc.store.record(ident) if ident else None
        return {"doc": ident, "status": got.get("status"), "name": (rec or {}).get("name"),
                "latest": svc.store.latest(ident) if ident else None}

    def backups_web(self) -> str:
        return self.backups.account.web_base()

    def history_backup_open(self, ident: str, cid: str, path: str) -> dict:
        """A figure brought in from its backup, kept at `path` (its own id kept, so it goes on
        with that History): as save_document returns."""
        path = docfile.with_extension(os.path.abspath(os.path.expanduser(path)))
        if os.path.exists(path) and figurehistory.id_at(path) not in (None, ident):
            raise ValueError("Another figure is there: choose another name.")
        doc = figurehistory.checkpoint_doc(self._history_service().store, ident, cid)
        figurehistory.hold_pictures(doc, path)
        figurehistory.set_id(doc, ident)
        return self.save_document(doc, path)

    # Combine (figurecombine.py): another draft, or a copy, brought into the figure .................

    def _combine_copy(self, ident: str, copy_path: str, path: str | None) -> str:
        """File ▸ Combine with a Copy…: the copy's id, or why it can't be combined (ValueError)."""
        copy_path = os.path.abspath(os.path.expanduser(copy_path or ""))
        name = os.path.basename(copy_path)
        if not os.path.isfile(copy_path):
            raise ValueError(f"{name} isn't there any more (moved or deleted?).")
        if path and figurehistory.same(copy_path, path):
            raise ValueError("That's this figure itself: choose a copy of it (one made with Save As or Open as Copy).")
        other = figurehistory.id_at(copy_path)
        store = self._history_service().store
        if other == ident:
            raise ValueError(f"{name} carries this figure's own history: it was copied outside mosaic and hasn't been "
                             "saved in mosaic since. Open it and save it once, so its changes are in its own history.")
        if not other or store.record(other) is None:
            raise ValueError(f"{name} has no history: it was saved while History was off. Open it, save it with "
                             "History on, and combine it then.")
        latest = store.latest(other)
        kept = json.loads(self._history_service().files(other, latest["id"])["document.json"]) if latest else None
        if kept is None or json.loads(figurehistory.file_files(copy_path)["document.json"]) != kept:
            raise ValueError(f"{name} has changes its history doesn't have yet (saved while History was off, or in "
                             "an older mosaic): open it and save it, then combine it.")
        return other

    def history_combine_start(self, spec: dict, current: dict | None = None, path: str | None = None) -> dict:
        """Combine…: the three states held (base: the checkpoint both came from; mine: the figure
        as it is (current); theirs: another draft's checkpoint, {"doc", "theirs", "version"}, or a
        copy's newest, {"doc", "other": its id} or {"doc", "copy": its file}), and what combining
        them brings: {"token", "conflicts", "summary", "base", "theirs" (entries, theirs with its
        "name"), "sides": as history_sides_open}. The panel's beforeChange has kept the figure."""
        from . import figurecombine
        from .._labapp.history import HistoryError
        svc = self._history_service()
        if not svc.enabled():
            raise HistoryError(figurecombine.HISTORY_OFF)
        ident = spec.get("doc") or figurehistory.doc_id(current)
        if not ident:
            raise ValueError("Save the figure first: its history starts when it's saved.")
        path = os.path.abspath(os.path.expanduser(path)) if path else None
        other = spec.get("other")
        if spec.get("copy"):
            other = self._combine_copy(ident, spec["copy"], path)
        sides = svc.combine_sides(ident, theirs=spec.get("theirs"), other=other, version=spec.get("version"),
                                  only=["document.json"])
        if sides["base"] is None:
            raise figurecombine.CombineError(figurecombine.NO_PAST)

        def read(side):
            d = json.loads(side["files"]["document.json"])
            if "mosaic" not in d and "figassemble" in d:
                d["mosaic"] = d.pop("figassemble")
            return d
        base, theirs = read(sides["base"]), read(sides["theirs"])
        # (this figure as it is in the editor: what its save would keep)
        mine = json.loads(figurehistory.checkpoint_files(current, path or "")["document.json"]) if current else read(sides["mine"])
        got = figurecombine.merge(base, mine, theirs)
        rec = svc.store.record(sides["theirs"]["doc"]) or {}
        if other:
            name = os.path.basename(spec.get("copy") or rec.get("path") or "") or rec.get("name") or "the copy"
        else:
            name = next((v["name"] for v in svc.store.versions(ident) if v["id"] == spec.get("version")), None) or "the other draft"
        origins = {"base": (sides["base"]["doc"], sides["base"]["id"]), "theirs": (sides["theirs"]["doc"], sides["theirs"]["id"]),
                   "mine": None if current else (ident, sides["mine"]["id"])}
        token = self.sides.open({"base": base, "mine": mine, "theirs": theirs}, origins=origins,
                                combine={"doc": ident, "other": other, "theirs": sides["theirs"]["id"],
                                         "mine": figurehistory.checkpoint_files(current, path or "")["document.json"] if current else None})
        if not current:   # (this figure's pictures, from its checkpoint)
            figurehistory.checkpoint_doc(svc.store, ident, sides["mine"]["id"])
        entry = lambda s: {k: s.get(k) for k in ("id", "t", "note", "kind", "doc")}   # noqa: E731
        held = {n: {"title": (d.get("meta") or {}).get("title") or "",
                    "pages": [{"id": p.get("id"), "name": p.get("name") or "", "width": p.get("width"), "height": p.get("height")}
                              for p in d.get("pages") or []]}
                for n, d in (("base", base), ("mine", mine), ("theirs", theirs))}
        return {"token": token, "conflicts": got["conflicts"], "summary": got["summary"],
                "base": entry(sides["base"]), "theirs": {**entry(sides["theirs"]), "name": name, "copy": bool(other)},
                "sides": held}

    def history_combine_finish(self, token: str, choices: dict | None, current: dict | None, path: str | None) -> dict:
        """The combined figure, each conflict settled as chosen ({key: "mine" | "theirs"}; this
        figure's by default), for the editor to load ({"doc"}): the other side's pictures put in
        the cache, linked pictures held as after a restore, this figure's id and AutoSave kept.
        Nothing is kept in History yet: the editor loads it, then history_combined."""
        from . import figurecombine
        s = self.sides.get(token)
        info = s.get("combine")
        if not info:
            raise ValueError("That combine was closed. Open it again.")
        path = os.path.abspath(os.path.expanduser(path)) if path else None
        if current is not None and info.get("mine") is not None \
                and figurehistory.checkpoint_files(current, path or "")["document.json"] != info["mine"]:
            raise ValueError("The figure changed while Combine was open. Open Combine again.")
        sides = s["sides"]
        got = figurecombine.merge(sides["base"], sides["mine"], sides["theirs"], choices or {})
        doc = got["doc"]
        # (the pictures that come from the other side, or from the checkpoint both came from)
        svc = self._history_service()
        for where in ("theirs", "base"):
            wanted = {aid for aid, w in got["pictures"].items() if w == where}
            origin = (s.get("origins") or {}).get(where)
            if wanted and origin:
                pages = [i for i, p in enumerate(sides[where].get("pages") or [])
                         if wanted & model.used_assets({**sides[where], "pages": [p]})]
                figurehistory.checkpoint_doc(svc.store, origin[0], origin[1], pages=pages)
        meta = doc.setdefault("meta", {})
        for k in ("document_id", "autosave", "created"):
            v = ((current or {}).get("meta") or {}).get(k)
            if v is None:
                meta.pop(k, None)
            else:
                meta[k] = v
        figurehistory.set_id(doc, info["doc"])
        figurehistory.hold_pictures(doc, path)
        problems = model.validate(doc)
        if problems:
            raise ValueError("The combined figure isn't right (" + "; ".join(problems[:3]) + "), so nothing was changed.")
        return {"doc": doc}

    def history_combined(self, token: str, doc: dict, path: str) -> dict:
        """The combined figure, as the editor now has it (before it saves it: that save then keeps
        no second checkpoint), kept in History as a combine of the two (undone with Undo Combine).
        History off: refused, in its words. The checkpoint's entry."""
        s = self.sides.get(token)
        info = s.get("combine") or {}
        path = os.path.abspath(os.path.expanduser(path))
        e = self._history_service().combined(info["doc"], figurehistory.checkpoint_files(doc, path), theirs=info["theirs"],
                                             other=info.get("other"), path=path, name=os.path.basename(path))
        self.sides.close(token)
        return e

    def history_side_looks(self, token: str, name: str, ids: list) -> dict:
        """Enough of a held state's objects to name them in Compare's list (figurediff.looks)."""
        from . import figurediff
        return figurediff.looks(self.sides.side(token, name), ids)

    # Assets ----------------------------------------------------------------------------

    def add_files(self, paths: list[str], embed_only: bool = False) -> list[dict]:
        out = []
        for p in paths:
            try:
                aid, asset, warnings = new_asset(p, get_cache(), link=not embed_only)
                out.append({"asset_id": aid, "asset": asset, "warnings": warnings})
            except Exception as exc:
                out.append({"error": f"{os.path.basename(p)}: {exc}"})
        return out

    def add_upload(self, name: str, data_b64: str) -> dict:
        data = base64.b64decode(data_b64)
        aid, asset = new_asset_from_bytes(data, name, get_cache())
        return {"asset_id": aid, "asset": asset, "warnings": []}

    # The system clipboard (see clipboard.py) ----------------------------------------------------

    def clipboard_copy(self, packet: dict, doc: dict, page_index: int, item_ids: list | None = None,
                       doc_path: str | None = None) -> int | None:
        """Copy (copyout.py): the editor's own copy `packet`, and for other apps the objects
        `item_ids` of page `page_index` (None: that page, copied pages) as PowerPoint shapes and
        pictures, drawn when an app asks. The clipboard's change count after it, or None where
        mosaic can't write the clipboard itself: the editor then writes its copy as text
        (clipboard_copied)."""
        from . import copyout
        doc_dir = os.path.dirname(doc_path) if doc_path else None
        return copyout.copy(clipboard.backend(), packet, doc, int(page_index), item_ids, doc_dir)

    def clipboard_copied(self, text: str) -> int | None:
        """The editor put text on the clipboard: its change count now, to know a later paste's
        clipboard still holds that copy (the test clipboard takes the text itself)."""
        cb = clipboard.backend()
        if isinstance(cb, clipboard.FakeClipboard):
            return cb.put({"text": text})
        return cb.count() if cb else None

    def copy_text(self, text: str, html: str | None = None) -> bool:
        """Text put on the clipboard by mosaic itself (Help > Cite mosaic: a menu bar command isn't
        a click in the page, which the page needs to do it). False: the page does it instead."""
        return clipboard.put_text(clipboard.backend(), text, html)

    # How to cite mosaic (Help > Cite mosaic): its CITATION.cff as APA, BibTeX and RIS
    def citation(self) -> dict:
        from .._labapp import citation
        return citation.load(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "CITATION.cff"))

    def clipboard_kinds(self, own_count: int | None = None) -> dict:
        return clipboard.kinds(clipboard.backend(), own_count)

    def clipboard_paste(self, mode: str = "auto", own_count: int | None = None, doc_path: str | None = None) -> dict:
        """What Paste puts on the page: {"kind": "own"} (the editor's own copy), "objects"
        (mosaic objects from another document), "files" (placed linked), "slides" or
        "shapes" (copied in PowerPoint, see _office_paste), "picture" (stored in the document),
        "text" (paragraphs), "none" or "unavailable". `doc_path`: the figure's file, near which
        pictures from PowerPoint may find their originals."""
        kind, data = clipboard.plan(clipboard.backend(), mode, own_count)
        if kind == "objects":
            return {"kind": kind, "clip": json.loads(data)}
        if kind in ("slides", "shapes"):
            return self._office_paste(kind, data, doc_path)
        if kind == "files":
            return {"kind": kind, "results": self.add_files(data)}
        if kind == "picture":
            raw, ext = data
            aid, asset = new_asset_from_bytes(raw, f"Pasted picture{ext}", get_cache())
            return {"kind": kind, "asset_id": aid, "asset": asset, "warnings": []}
        if kind == "text":
            return {"kind": kind, "paragraphs": data}
        return {"kind": kind}

    def clipboard_fake(self, contents: dict) -> int:
        """Set the test clipboard's contents (only with MOSAIC_FAKE_CLIPBOARD)."""
        cb = clipboard.backend()
        if not isinstance(cb, clipboard.FakeClipboard):
            raise PermissionError("only the test clipboard can be set")
        return cb.put(contents)

    def selftest_read(self, path: str) -> str:
        """A test file's bytes as base64, for the editor self-test to drop as data (only while
        testing, with MOSAIC_FAKE_CLIPBOARD)."""
        if not isinstance(clipboard.backend(), clipboard.FakeClipboard):
            raise PermissionError("only while testing")
        with open(path, "rb") as fh:
            return base64.b64encode(fh.read()).decode("ascii")

    def selftest_scratch(self, name: str, data_b64: str) -> str:
        """Write a figure file for the editor self-test into a folder of its own and return its
        path; writing the same name again re-saves it, as R would (only while testing, with
        MOSAIC_FAKE_CLIPBOARD, and only plain file names)."""
        if not isinstance(clipboard.backend(), clipboard.FakeClipboard):
            raise PermissionError("only while testing")
        if not name or os.path.basename(name) != name or name in (".", ".."):
            raise ValueError("a file name, without folders")
        if self._scratch is None:
            self._scratch = tempfile.mkdtemp(prefix="mosaic-selftest-files-")
        path = os.path.join(self._scratch, name)
        with open(path, "wb") as fh:
            fh.write(base64.b64decode(data_b64))
        return path

    def refresh_assets(self, assets: dict, doc_path: str | None = None, force: bool = False, job: str | None = None) -> dict:
        """Re-read linked files that changed on disk; returns the updated asset records. `force`
        (Refresh All Pictures): every linked file re-read, copies saved since placing taken in,
        and which files couldn't be found ({"changed", "added": {id: [kinds]}, "missing": [ids]}).
        `job`: its progress bar's (Stop: {"cancelled": True}, nothing taken)."""
        return self._run_job(job, lambda p: self._refresh_assets(assets, doc_path, force, p), "Refresh")

    def _refresh_assets(self, assets: dict, doc_path: str | None, force: bool, p: Progress) -> dict:
        from ..assets import resolve_link
        doc_dir = os.path.dirname(doc_path) if doc_path else None
        changed, added, missing = {}, {}, []
        p.plan(len(assets) or 1)
        for k, (aid, asset) in enumerate(assets.items()):
            if k:
                p.advance(1)   # (the one before: done)
            p.step(f"Reading {asset.get('name') or 'a picture'} ({k + 1} of {len(assets)})")
            asset = json.loads(json.dumps(asset))
            before = set(asset.get("variants", {}))
            if force and not any(resolve_link(v, doc_dir) for v in asset.get("variants", {}).values() if v.get("src")):
                missing.append(aid)
                continue
            try:
                kinds = refresh_asset(asset, get_cache(), doc_dir, force=force)
            except Exception:
                continue
            if kinds:
                changed[aid] = asset
                new = sorted(set(asset["variants"]) - before)
                if new:
                    added[aid] = new
        return {"changed": changed, "added": added, "missing": missing} if force else {"changed": changed}

    def link_status(self, assets: dict, doc_path: str | None = None) -> dict:
        from ..assets import resolve_link
        doc_dir = os.path.dirname(doc_path) if doc_path else None
        out = {}
        for aid, asset in assets.items():
            prim = asset["variants"].get(asset.get("primary")) or next(iter(asset["variants"].values()))
            if not prim.get("src"):
                out[aid] = "embedded"
            else:
                out[aid] = "linked" if resolve_link(prim, doc_dir) else "missing"
        return out

    def linked_paths(self, assets: dict, doc_path: str | None = None) -> dict:
        """Where each picture's file is on disk (Copy file path): its main copy's, the one its name
        is from, found as link_status finds it; None when stored in the document only or not found."""
        from ..assets import resolve_link
        doc_dir = os.path.dirname(doc_path) if doc_path else None
        out = {}
        for aid, asset in assets.items():
            prim = asset["variants"].get(asset.get("primary")) or next(iter(asset["variants"].values()))
            out[aid] = resolve_link(prim, doc_dir) if prim.get("src") or prim.get("src_rel") else None
        return out

    # Editor ----------------------------------------------------------------------------

    def resolve(self, assets: dict, items: list[dict], context: list[dict] | None = None,
                symbols: list[dict] | None = None) -> list[dict]:
        """Draw items for the editor. `context`: other items on the page that area fills among
        `items` need (the lines and shapes round them); `symbols`: the figure's symbols, for copies."""
        from ..export.svgwriter import fragment
        resolver = Resolver({"assets": assets, "symbols": symbols or []}, get_font_index())
        resolver.use_page([*(context or []), *items])
        out = []
        for it in items:
            try:
                r = resolver.resolve(it)
                res = {"id": it.get("id"), "svg": fragment(r, it.get("id", "x")), "bbox": r.bbox,
                       "autofit_frame": r.autofit_frame, "warnings": r.warnings}
                if r.region:
                    res["region"] = r.region
                if it.get("type") == "shape" and not it.get("textbox") and presets.is_preset(it.get("geom", "")):
                    # Where the shape's adjust handles sit, in frame coordinates
                    res["handles"] = presets.handles(it["geom"], it["frame"][2], it["frame"][3], it.get("adj"))
                if r.words is not None:
                    res["words"] = [round(v, 3) for v in r.words]   # (where its letters are: a leader line stops at them)
                if r.text_off is not None:
                    res["text_off"] = r.text_off   # (its words placed by their capitals or ink, or shifted: the editor's typing goes there)
                if r.label_gap is not None:
                    # A scale bar's letters: how far from the bar, and the handle that moves them
                    res["handles"], res["label_gap"] = r.handles, r.label_gap
                if r.label_w is not None:
                    res["label_w"] = r.label_w   # (a scale bar's label beside it: the editor makes room)
                if r.text_box is not None:
                    res["text_box"] = r.text_box   # (a bracket's label, where typing in it goes)
                # Where line ends can attach: shapes as fractions of their frame, lines' dashes on the page
                if it.get("type") == "shape":
                    res["sites"] = connect.shape_sites(it)
                    res["outline"] = shape_outline(it)   # (what a click picks it by)
                elif it.get("type") == "line":
                    res["sites"] = connect.line_sites(r.prims)
                elif r.fused or r.fused_over:   # (a group's merged outline: what a click picks it by, its fill only if it has one)
                    prims = r.prims
                    if it.get("fused") and r.fused_over:   # (what goes over its pictures, the editor puts there: canvas.showDrawn)
                        over = resolver.resolve(r.fused_over)
                        res["over"], prims = fragment(over, f"{it.get('id', 'x')}-over"), [*r.prims, *over.prims]
                        res["bbox"] = union_bbox([r.bbox, over.bbox])
                    pieces = [p for one in (r.fused, r.fused_over) if one for p in one.get("items", [one]) if p.get("geom") == "custom"]
                    own = [(p, shape_outline(p)) for p in pieces]
                    res["outline"] = {"fill": [d for p, o in own if p.get("fill") for d in o["fill"]],
                                      "line": [d for _, o in own for d in o["line"]], "even_odd": False,
                                      "reach": max([float((p.get("stroke") or {}).get("width", 0.0)) for p in pieces] or [0.0]) / 2}
                    if it.get("fused"):
                        res["sites"] = connect.fused_sites(it, prims, resolver.context)
                out.append(res)
            except Exception as exc:
                out.append({"id": it.get("id"), "svg": "", "bbox": None, "warnings": [str(exc)]})
        return out

    def region_at(self, items: list[dict], point: list[float]) -> dict | None:
        """The area the page's lines and shapes enclose round a point, for a new area fill:
        {items, seed, frame} (regions.area_at), or None."""
        from .. import regions
        return regions.area_at(items, point)

    def region_carry(self, region: dict, before: list[dict], after: list[dict]) -> dict | None:
        """An area fill's lines and shapes once others have taken the place of some (regions.carried), or None."""
        from .. import regions
        return regions.carried(region, before, after)

    def area_path(self, item: dict, local: bool = False) -> dict | None:
        """What clips by an item (a picture's crop shape, a clipping mask's shape) as SVG path
        data, on the page or in the item's own frame (local), for the editor: {d, even_odd}."""
        from ..resolve import clip_path, item_area
        area = item_area(item, local=bool(local))
        if not area:
            return None
        path, even_odd = clip_path(area)
        return {"d": path.to_svg(3), "even_odd": bool(even_odd)}

    def picture_border(self, item: dict) -> dict:
        """A picture's border and the outline round it, as the exports draw them, in the frame's own
        points (the editor draws the picture itself, and this over it): {svg, bbox}."""
        from ..export.svgwriter import fragment
        from ..resolve import Resolved, picture_border, union_bbox
        r = Resolved(item.get("id", "x"), prims=picture_border(item, local=True))
        return {"svg": fragment(r, f"{item.get('id', 'x')}-border") if r.prims else "", "bbox": union_bbox(p.bbox() for p in r.prims)}

    def outline_in(self, item: dict, matrix: list[float]) -> dict | None:
        """A shape's area mapped through an affine matrix [a, b, c, d, e, f] (the page into a
        picture's own points, for Crop to shape drawn over it): {subpaths: [[segment, ...]], with
        segments as ["M", x, y], ["L", x, y], ["C", x1, y1, x2, y2, x, y] and ["Z"]; bbox; even_odd}."""
        from ..geometry import Matrix
        from ..resolve import item_area
        area = item_area(item)
        if not area:
            return None
        m = Matrix(*[float(v) for v in matrix])
        paths = [p.transformed(m) for p, _ in area]
        subs = [sub for p in paths for sub in p.subpaths() if not sub.is_empty]
        boxes = [b for b in (sub.bbox() for sub in subs) if b]
        if not boxes:
            return None
        return {"subpaths": [[list(s) for s in sub.segs] for sub in subs],
                "bbox": [min(b[0] for b in boxes), min(b[1] for b in boxes), max(b[2] for b in boxes), max(b[3] for b in boxes)],
                "even_odd": any(eo for _, eo in area)}

    def pathfinder(self, items: list[dict], how: str) -> dict:
        """Shapes (bottom to top) combined into one freeform shape (pathfinder.combine)."""
        from ..pathfinder import combine
        return combine(items, how)

    def fuse_permanent(self, group: dict, around: list[dict] | None = None) -> dict | None:
        """A group with its outlines fused as the ordinary objects it's drawn as (fuse.permanent), or
        None if nothing of it is drawn as one. `around`: the lines and shapes outside it that area
        fills in it follow."""
        from ..fuse import permanent
        resolver = Resolver({})
        resolver.use_page([*(around or []), group])
        return permanent(group, resolver.context)

    def fuse_choices(self, group: dict) -> dict:
        """What of a fused group's line can be left out, and what is (fuselines.choices): for the Fuse
        panel and choosing on the page."""
        from ..fuselines import choices
        return choices(group)

    def fuse_edit(self, group: dict, op: dict) -> list:
        """A fused group's fuse_hide with one part, side or opening left out or drawn again (fuselines.edit)."""
        from ..fuselines import edit
        return edit(group, op)

    def drag_handle(self, item: dict, index: int, point: list[float]) -> dict:
        """Adjust values that put a shape's handle `index` nearest a frame point."""
        return presets.drag_handle(item["geom"], item["frame"][2], item["frame"][3], item.get("adj"),
                                   int(index), float(point[0]), float(point[1]))

    def adjust_shape(self, assets: dict, item: dict, index: int, point: list[float]) -> dict:
        """Drag a yellow handle: the new adjust values and the shape drawn with them, in one round
        trip so the shape keeps up with the pointer."""
        adj = self.drag_handle(item, index, point)
        return {"adj": adj, "drawn": self.resolve(assets, [{**item, "adj": adj}])[0]}

    def clamp_adjust(self, item: dict, name: str, value: float) -> float:
        return presets.clamp_adjust(item["geom"], item["frame"][2], item["frame"][3], item.get("adj"),
                                    name, float(value))

    def shape_to_curve(self, assets: dict, item: dict) -> dict:
        from ..resolve import shape_to_curve
        return shape_to_curve(item, assets)

    # Long jobs' progress (progress.py): the editor names a job ("job" in its options), asks how
    # far it's got a few times a second (job_progress) and can stop it (cancel_job). A job stopped
    # answers {"cancelled": True}

    def _run_job(self, job: str | None, fn, what: str = "A job"):
        """Run fn(progress). Stopped, it says so; failed, the whole error goes in the log (the
        editor shows only its last line), with what a program it ran said."""
        p = Progress()
        if job:
            self._jobs[job] = p
        try:
            return fn(p)
        except Cancelled:
            return {"cancelled": True}
        except Exception as exc:
            import traceback
            said = getattr(exc, "stderr", None) or getattr(exc, "output", None)
            if isinstance(said, bytes):
                said = said.decode("utf-8", "replace")
            text = f"---- {what} failed\n{traceback.format_exc()}" + (f"It said:\n{said.rstrip()}\n" if said else "")
            try:
                sys.stderr.write(text)
                sys.stderr.flush()
            except Exception:   # noqa: BLE001 (nowhere to write it)
                pass
            raise
        finally:
            if job:
                self._jobs.pop(job, None)

    def job_progress(self, job: str) -> dict | None:
        """How far a job has got: {"fraction", "label", "cancelled"}, or None (not started, or done)."""
        p = self._jobs.get(job)
        return p.state() if p else None

    def cancel_job(self, job: str) -> bool:
        p = self._jobs.get(job)
        if p:
            p.cancel()
        return bool(p)

    def export(self, doc: dict, options: dict) -> dict:
        from ..export.run import export_document
        base = options["base"]
        doc_dir = os.path.dirname(options["doc_path"]) if options.get("doc_path") else None
        return self._run_job(options.get("job"), lambda p: export_document(
            doc, base, options.get("formats", ["pdf"]), pages=options.get("pages"),
            dpi=float(options.get("dpi", 600)), transparent=options.get("transparent", True),
            cmyk=options.get("cmyk", False), cmyk_profile=options.get("icc") or None,
            doc_dir=doc_dir, embed_fonts=options.get("embed_fonts", True), progress=p,
            separate_pdfs=bool(options.get("separate_pdfs", False))), "Export")

    def preflight(self, doc: dict, options: dict | None = None) -> dict:
        from ..export.preflight import preflight
        options = options or {}
        return self._run_job(options.get("job"), lambda p: preflight(doc, options, p), "Check")

    def export_check(self, doc: dict, options: dict) -> list[dict]:
        """The Export window's settings against the exported pages' journals."""
        from ..export.preflight import export_check
        return export_check(doc, options)

    def picture_kinds(self, assets: dict) -> dict:
        """Each placed PNG, TIFF or JPEG's guessed kind (photo, combination, line_art); None for
        PDFs and SVGs."""
        from ..picturekind import asset_kind
        return {aid: asset_kind(asset, get_cache()) for aid, asset in assets.items()}

    def figure_report(self, doc: dict, options: dict) -> dict:
        """Write the figure report (report.py) in the chosen formats: {"files": [...]}."""
        from .. import report
        return self._run_job(options.get("job"), lambda p: {"files": report.write(
            doc, options["base"], options.get("formats", []), options.get("pages"), options.get("units", "cm"),
            options.get("doc_path"), p)}, "Figure report")

    def shape_to_custom(self, item: dict) -> dict:
        """A ready-made shape as a freeform shape of the same outline (resolve.shape_to_custom)."""
        from ..resolve import shape_to_custom
        return shape_to_custom(item)

    def make_equation(self, spec: dict) -> dict:
        """An equation (equations.py) as a picture's asset, its PDF and SVG copies stored in the
        figure: {"id", "asset"}, or {"error"} when the maths can't be read."""
        import shutil

        from .. import equations
        tex = (spec or {}).get("tex", "").strip()
        if not tex:
            return {"error": "type some maths first"}
        try:
            pdf, _ = equations.render(tex, float(spec.get("size") or 6), spec.get("font", "figure"),
                                      spec.get("family") or "Helvetica", spec.get("color") or "#000000")
        except ValueError as exc:
            return {"error": str(exc)}
        try:
            aid, asset, _ = new_asset(pdf, get_cache(), link=False)
        finally:
            shutil.rmtree(os.path.dirname(pdf), ignore_errors=True)
        asset["name"] = f"Equation {tex[:40]}"
        return {"id": aid, "asset": asset}

    def plot_lines(self, asset: dict, page_index: int = 0) -> dict | None:
        """A placed plot's axis and frame lines and the box round its ink, to snap to
        (vectors.plot_lines), from its PDF copy or else its SVG; None for a photo."""
        from .. import vectors
        variants = (asset or {}).get("variants", {})
        kind = next((k for k in ("pdf", "svg") if k in variants), None)
        if kind is None:
            return None
        try:
            path = get_cache().path(variants[kind]["sha256"], kind)
            return vectors.plot_lines(path, kind, int(page_index or 0) if kind == "pdf" else 0)
        except Exception:
            return None

    # Dangerous mode: text lifted out of placed plots (plottext.py) --------------------------

    def plot_texts(self, asset: dict, page_index: int = 0, prefer: str | None = None) -> dict:
        """The texts in a placed plot's file, with where each is (source points), to pick one."""
        from .. import plottext
        try:
            return plottext.plot_texts(asset, int(page_index or 0), prefer)
        except Exception as exc:
            return {"kind": None, "texts": [], "error": f"{type(exc).__name__}: {exc}"}

    def lift_plot_text(self, text: dict, scale: float = 1.0) -> dict:
        """A text box for a text lifted out of a plot (in the source's points) and what the
        picture keeps of it, to find it again."""
        from .. import plottext
        return {"box": plottext.lift_box(text, float(scale or 1.0)), "descriptor": plottext.descriptor(text)}

    def lifted_copy(self, asset: dict, page_index: int, hidden: list[dict]) -> dict:
        """A picture's copies without the texts it lifted ({"variants", "missing"})."""
        from .. import plottext
        return plottext.derived(asset, int(page_index or 0), hidden or [], get_cache())

    # Native helpers --------------------------------------------------------------------

    def open_dialog(self, kind: str = "document") -> list[str] | None:
        if self.window is None:
            return None
        import webview
        types = {
            "document": (f"mosaic or PowerPoint ({';'.join('*' + e for e in (*docfile.EXTENSIONS, *DECK_EXTENSIONS))})", "All files (*.*)"),
            "figures": ("Figures (*.pdf;*.svg;*.png;*.jpg;*.jpeg;*.tif;*.tiff)", "All files (*.*)"),
            "icc": ("ICC profiles (*.icc;*.icm)", "All files (*.*)"),
        }[kind]
        res = self.window.create_file_dialog(webview.FileDialog.OPEN, allow_multiple=(kind == "figures"),
                                             file_types=types)
        return list(res) if res else None

    def save_dialog(self, suggested: str = "Untitled" + docfile.EXTENSION, directory: str = "") -> str | None:
        if self.window is None:
            return None
        import webview
        res = self.window.create_file_dialog(webview.FileDialog.SAVE, directory=directory or "",
                                             save_filename=os.path.basename(suggested))
        if not res:
            return None
        return res if isinstance(res, str) else res[0]

    def reveal(self, path: str) -> bool:
        from .._labapp import platform
        platform.reveal(path)
        return True

    def set_title(self, title: str) -> bool:
        if self.window is not None:
            self.window.set_title(title)
        return True

    def confirm_close(self, dirty: bool) -> bool:
        """Ask before closing only while there are unsaved changes."""
        if self.window is not None:
            self.window.confirm_close = bool(dirty)
        return True

    def problem_report(self, notes: str = "") -> dict:
        """Help > Report a Problem: the report file (diagnostics.py: versions, system, settings,
        the log's end; nothing of the figures), saved on the Desktop and shown there."""
        from .. import diagnostics
        from .._labapp import platform
        dest = platform.desktop_dir()
        extra = {"window": "app" if self.window is not None else "browser"}
        try:
            extra["updates"] = self.updater.mode()
        except Exception:   # noqa: BLE001
            pass
        path = diagnostics.report(dest, self.prefs_get(), extra, str(notes or ""))
        try:
            self.reveal(path)
        except Exception:   # noqa: BLE001 (it's saved all the same)
            pass
        return {"path": path, "name": os.path.basename(path), "folder": "Desktop" if os.path.basename(dest) == "Desktop" else "home folder"}

    def log_error(self, text: str) -> bool:
        """An error in the editor's page, for the log a problem report takes along."""
        from .. import diagnostics
        diagnostics.note("editor: " + str(text))
        return True

    def open_url(self, url: str) -> bool:
        """A web page in the browser (GitHub's sign-in page, the releases)."""
        from .._labapp import platform
        return platform.open_url(url)

    # Updates (updates.py): looked for in the background; the editor asks how it's going ---------

    @property
    def updater(self):
        if self._updater is None:
            from ..updates import Updater
            self._updater = Updater(self.prefs_get)
        return self._updater

    def update_status(self) -> dict:
        return self.updater.status()

    def update_check(self) -> dict:
        """Check now (it looks even with updates switched off)."""
        return self.updater.check(manual=True)

    def update_get(self, which: str = "update") -> dict:
        """Download the update ("update") or the version before this one ("previous"), checked
        and ready to install; then update_restart."""
        from ..updates import UpdateError
        try:
            self.updater.get("previous" if which == "previous" else "update")
        except UpdateError as exc:
            raise RuntimeError(str(exc)) from None
        return self.updater.status()

    def update_restart(self) -> bool:
        """Close mosaic, install the downloaded update and open it again (the editor has dealt
        with unsaved changes first)."""
        if not self.updater.restart_now():
            return False
        self.restart_asked = True
        if self.window is not None and not os.environ.get("MOSAIC_FAKE_CLIPBOARD"):
            self._keep_copies(exclude=self._caller_win())
            windows = list(self._windows.values())
            for w in windows:
                w.confirm_close = False
            threading.Timer(0.3, lambda: [w.destroy() for w in windows]).start()   # once this answer is back with the editor
        return True

    def _keep_copies(self, exclude: str | None = None, wait: float = 10.0) -> None:
        """The other windows' unsaved work kept as recovery copies (offered back when mosaic
        opens again), before they close without asking."""
        asked = {}
        for win, w in list(self._windows.items()):
            if win != exclude and self._win_state.get(win, {}).get("dirty"):
                asked[win] = time.time()
                try:
                    w.evaluate_js("window.FA && window.FA.app.keepCopy()")
                except Exception:   # noqa: BLE001 (a window closing meanwhile)
                    asked.pop(win)
        end = time.time() + wait
        while asked and time.time() < end:
            asked = {win: t for win, t in asked.items() if self._autosaved_at.get(win, 0) < t and win in self._windows}
            time.sleep(0.05)

    def update_skip(self, version: str | None) -> dict:
        """Skip this version (None: install the one skipped after all)."""
        return self.updater.skip(version)

    def update_seen(self) -> dict:
        return self.updater.seen()

    def update_log(self) -> bool:
        """Show the last update's installer log in Finder or Explorer."""
        path = self.updater.status().get("log")
        return bool(path) and self.reveal(path)

    def github_signin_start(self) -> dict:
        from ..updates import UpdateError
        try:
            return self.updater.signin_start()
        except UpdateError as exc:
            raise RuntimeError(str(exc)) from None

    def github_signin_status(self) -> dict | None:
        return self.updater.status().get("signin")

    def github_signin_cancel(self) -> bool:
        self.updater.signin_cancel()
        return True

    def github_signout(self) -> dict:
        self.updater.signout()
        return self.updater.status()

    def selftest_update(self, fake: dict | None) -> dict:
        """Have the updater say what the editor self-test needs (only while testing, with
        MOSAIC_FAKE_CLIPBOARD); None puts it back."""
        if not os.environ.get("MOSAIC_FAKE_CLIPBOARD"):
            raise PermissionError("only for the editor self-test")
        self.updater.fake = fake
        self.updater.restart = False
        self.restart_asked = False
        return self.updater.status()

    def selftest_github(self, spec: dict | None) -> dict:
        """Point backups' GitHub sign-in at a stand-in GitHub on this computer (labapp's
        fakegithub) for the editor self-test (only while testing, with MOSAIC_FAKE_CLIPBOARD):
        spec {"set_up": bool} says whether this copy has a GitHub app to sign in with, and
        {"slug": name} (optional) the App's name on GitHub, as githubapp.json gives it (its install
        link); the sign-in is kept in a file in the settings folder, never the Keychain. None stops
        the stand-in and puts everything back."""
        if not os.environ.get("MOSAIC_FAKE_CLIPBOARD"):
            raise PermissionError("only for the editor self-test")
        names = ("MOSAIC_GITHUB_API", "MOSAIC_GITHUB_WEB", "MOSAIC_BACKUP_CLIENT_ID", "MOSAIC_KEYSTORE")
        stand_in = getattr(self, "_selftest_github", None)
        if spec is not None and spec.get("wait_sign_in"):
            # (the sign-in under way, until GitHub, stood in for, has taken the code: in real time,
            # which the headless self-test's clock isn't)
            end = time.time() + 20
            while time.time() < end and self.backups.handle("status", {}).get("state") == "waiting":
                time.sleep(0.05)
            return self.backups.handle("status", {})
        from .._labapp import githubaccount
        if spec is None:
            if getattr(self, "_selftest_github_config", None):
                githubaccount.CONFIG = self._selftest_github_config
                self._selftest_github_config = None
            if stand_in is not None:
                gh, saved = stand_in
                gh.stop()
                for name, value in saved.items():
                    if value is None:
                        os.environ.pop(name, None)
                    else:
                        os.environ[name] = value
                self._selftest_github = None
            self._backups = None
            return {}
        if stand_in is None:
            from .._labapp.fakegithub import FakeGitHubSync
            folder = os.path.join(config_dir(), "selftest-github")
            os.makedirs(folder, exist_ok=True)
            gh = FakeGitHubSync(folder, signin_login="selftest-user").start()
            gh.install("selftest-user")
            stand_in = self._selftest_github = (gh, {name: os.environ.get(name) for name in names})
        gh = stand_in[0]
        os.environ["MOSAIC_GITHUB_API"] = gh.api
        os.environ["MOSAIC_GITHUB_WEB"] = gh.web
        os.environ["MOSAIC_KEYSTORE"] = "file"
        if spec.get("set_up"):
            os.environ["MOSAIC_BACKUP_CLIENT_ID"] = gh.client_id
        else:
            os.environ.pop("MOSAIC_BACKUP_CLIENT_ID", None)
        if "slug" in spec:
            if not getattr(self, "_selftest_github_config", None):
                self._selftest_github_config = githubaccount.CONFIG
            config = os.path.join(config_dir(), "selftest-github", "githubapp.json")
            with open(config, "w", encoding="utf-8") as fh:
                json.dump({"client_id": "", "slug": spec["slug"] or "", "name": "Lab Apps Backup"}, fh)
            githubaccount.CONFIG = config
        self._backups = None   # (a new sign-in, made with the above)
        return self.backups.handle("status", {})


def asset_preview_key(sha: str, kind: str) -> str:
    return sha + KIND_EXT.get(kind, "." + kind)
