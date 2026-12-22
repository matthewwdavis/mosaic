"""History for mosaic's figures: what the shared History (_labapp/history.py, historyservice.py)
needs from mosaic. History is on unless the person turns it off in Settings ▸ History (since 9 Dec
2026, so the older keeping could be removed; it was off until turned on before). With History off nothing new is kept, but for a file changed outside mosaic, kept before
mosaic saves over it (api._keep_outside); what History has stays, to look at, restore or open as a
copy. What mosaic kept before History (kept.py's earlier versions and copies kept while editing) is
no longer kept: History brings those in, for everyone, and kept.py now only reads them.

- **The figure's id** is meta.document_id in its document.json (model.py), given when the figure is
  first saved with History on (HistoryService.prepare_save) and kept from then on. With History off
  a figure saves as it is: nothing is added (but for a file changed outside mosaic), and an id it
  has stays as it is. That way a figure saved before History, whose earlier versions History
  brought in by its file's path (historyimport.import_mosaic), carries no id of its own yet and
  takes up that history's id the next time it's saved (or when its History panel changes it:
  api.history_adopted).
- **A checkpoint** holds document.json and assets/<sha256><ext>, as the shared layout has it (so a
  checkpoint made now and one brought in from mosaic's earlier versions keep a picture once). The
  document is the one the file holds (docfile.prepared: unused pictures left out, linked files'
  places relative to the file), less what changes with every save (meta.modified, meta.saved_by)
  and what belongs to the file rather than the figure (its id, which the history is kept under;
  a linked picture's `held` mark), so saving an unchanged figure, or one just put back from a
  checkpoint, doesn't make another checkpoint. Pictures are handed over as the cache's own files
  (the store remembers what it has read from a file), never read into memory.
- **Pictures held** (`hold_pictures`): a figure put back from History (Restore, Undo Restore, a
  switch of draft, Open as Copy) keeps its linked pictures as they were at that checkpoint: each
  linked file as it is now is marked `held` on its variant, and Refresh (assets.refresh_asset)
  leaves it alone until the file changes again on disk, or Refresh All Pictures reads it anyway.
- **Thumbnails** (`thumbnail`): page 1 of a checkpoint, small, drawn once and kept in
  <settings folder>/history-thumbs/<id>/<what page 1 is drawn from>.png, so checkpoints whose
  page 1 is the same share one (a big figure's page 1 takes a second or two to draw). One goes
  with the last checkpoint that has it, or all with Settings ▸ History ▸ Show a picture of each
  checkpoint turned off (the service's `pictures`: _labapp/historypictures.py).
- **The service**: one HistoryService for the app, its store in <settings folder>/history
  (MOSAIC_HOME's in the tests), its settings in the preferences' "history", its notes in mosaic's
  log, and the import of what mosaic kept before History (versions/, autosave/history/, with
  kept-assets/: kept.py). The import runs at each start while some of those copies wait
  (`waiting`), History on or off, and when History is switched on, so everyone has them in the
  History panel, and copies an older mosaic kept since are brought in too. It only reads them:
  they stay where they are, never changed, moved or removed (labapp's docs/versioning_plan.md).
- **A figure renamed before its first save with History** (`kin`): the history brought in for its
  file still finds it under its new name: the very same file (Store.adoptable), or else a figure
  whose creation time and pages say it's the one whose file has gone.
"""
from __future__ import annotations

import hashlib
import io
import json
import os
import re
import zipfile

from .. import diagnostics, docfile
from .._labapp import historyimport
from .._labapp.history import json_bytes, settings as _settings
from .._labapp.historyservice import HistoryService
from .._labapp.kept import same_path
from ..assets import KIND_EXT, get_cache
from ..fonts import config_dir

DOC_ID = "document_id"           # the figure's id in History, in its document's meta
EVERY_SAVE = ("modified", "saved_by")   # meta that changes each time the figure is saved
THUMB_PX = 96                    # a thumbnail's width (the panel's box is 48 x 32, drawn at 2x)
_ASSET = re.compile(r"[0-9a-f]{64}\.[a-z0-9]{1,8}")
_EXT_KIND = {ext: kind for kind, ext in KIND_EXT.items()}


def root() -> str:
    """Where History keeps its store: in mosaic's settings folder."""
    return os.path.join(config_dir(), "history")


def make_service(prefs_get, prefs_set, notify=None, backup_target=None, backup_ready=None) -> HistoryService:
    """The app's History. prefs_get(): the preferences' "history" (rules(): its settings whole);
    prefs_set(d): keep it. notify(notice): a quiet notice for the person (the size notice).
    backup_target(doc): where a figure is backed up (labapp's historybackup.py), or None;
    backup_ready(): whether backing up is set up and signed in (else not offered)."""
    home = config_dir()
    return HistoryService(root(), "mosaic", prefs_get, prefs_set, author=None, log=diagnostics.note,
                          importer=lambda store, progress: historyimport.import_mosaic(store, home, progress),
                          waiting=lambda store_root: historyimport.mosaic_waiting(store_root, home),
                          notify=notify, backup_target=backup_target, backup_ready=backup_ready,
                          normalise=normalise, kin=kin, pictures=thumbs_root())


def rules(given) -> dict:
    """History's settings whole, as the preferences' "history" holds them (None: never set): on
    unless the person turned it off (labapp's history.settings)."""
    return _settings(given)


def kin(here, there) -> bool:
    """Whether the figure being saved (`here`) is the one an imported history is waiting for
    (`there`: its newest checkpoint), its file having gone from where it was: each a
    read(name) -> bytes of checkpoint files. The same figure: the same creation time (meta.created,
    set when it was made and kept by every save), or, without one, most of its pages the same
    pages (each page's id is made with it and kept)."""
    a, b = json.loads(here("document.json")), json.loads(there("document.json"))
    made_a, made_b = (a.get("meta") or {}).get("created"), (b.get("meta") or {}).get("created")
    if made_a is not None and made_b is not None:
        return made_a == made_b
    pa = {p.get("id") for p in a.get("pages") or [] if isinstance(p, dict) and p.get("id")}
    pb = {p.get("id") for p in b.get("pages") or [] if isinstance(p, dict) and p.get("id")}
    return bool(pa and pb) and len(pa & pb) * 2 > min(len(pa), len(pb))


def doc_id(doc: dict | None) -> str | None:
    got = ((doc or {}).get("meta") or {}).get(DOC_ID)
    return got if isinstance(got, str) and got else None


def set_id(doc: dict, ident: str | None) -> None:
    """The figure's id set (None: taken out)."""
    meta = doc.setdefault("meta", {})
    if ident:
        meta[DOC_ID] = ident
    else:
        meta.pop(DOC_ID, None)


def id_at(path: str) -> str | None:
    """The id of the figure in the file at `path` (None if it has none or can't be read)."""
    try:
        with zipfile.ZipFile(path) as z:
            return doc_id(json.loads(z.read(docfile.DOC_NAME)))
    except (OSError, ValueError, KeyError, zipfile.BadZipFile):
        return None


def adopted_at(store, path: str | None) -> str | None:
    """The id of the history brought in for the file at `path` (historyimport: a figure saved
    before History, whose file doesn't carry an id yet), or None. As Store.place adopts one: at
    its path, the very same file renamed or moved since, or (its file gone) the figure `kin`
    says it is."""
    if not path:
        return None
    return store.adoptable(path, here=lambda: file_files(path), kin=kin)


def _document_bytes(doc: dict) -> bytes:
    meta = doc.get("meta")
    if isinstance(meta, dict):
        for k in (*EVERY_SAVE, DOC_ID):
            meta.pop(k, None)
    for asset in (doc.get("assets") or {}).values():
        for var in ((asset or {}).get("variants") or {}).values():
            if isinstance(var, dict):
                var.pop("held", None)
    return json_bytes(doc, indent=1)


def normalise(files: dict) -> dict:
    """A checkpoint's files as mosaic's next save of them will make them (HistoryService's
    `normalise`, used when a restore keeps its checkpoint): a figure brought in from before
    History holds its document.json as its file had it, with what each save rewrites (its date,
    the mosaic that saved it) and pictures nothing used. Without this, the save right after
    restoring one would make a second checkpoint. Pure: files in, files out (the same ones when
    there's nothing to change)."""
    raw = files.get("document.json")
    if raw is None:
        return files
    try:
        doc = json.loads(raw)
    except ValueError:
        return files
    if not isinstance(doc, dict):
        return files
    if "mosaic" not in doc and "figassemble" in doc:
        doc["mosaic"] = doc.pop("figassemble")   # (saved while mosaic was called FigAssemble: load renames it)
    from ..model import used_assets
    keep = used_assets(doc)
    doc["assets"] = {k: v for k, v in (doc.get("assets") or {}).items() if k in keep}
    wanted = {f"assets/{var.get('sha256', '')}{KIND_EXT.get(kind, '.' + str(kind))}"
              for a in doc["assets"].values() for kind, var in ((a or {}).get("variants") or {}).items()}
    out = {"document.json": _document_bytes(doc)}
    for name, data in files.items():
        if name.startswith("assets/") and name in wanted:
            out[name] = data
        elif name != "document.json" and not name.startswith("assets/"):
            out[name] = data
    return files if out == files else out


def _pictures(doc: dict, cache, zipped: zipfile.ZipFile | None = None) -> dict:
    """assets/<sha256><ext> for each placed file's copy: the cache's file, else (a file on disk)
    the bytes the file holds; ones found nowhere are left out, as a save leaves them out."""
    out: dict = {}
    names = set(zipped.namelist()) if zipped is not None else set()
    for asset in (doc.get("assets") or {}).values():
        for kind, var in ((asset or {}).get("variants") or {}).items():
            name = f"{var.get('sha256', '')}{KIND_EXT.get(kind, '.' + str(kind))}"
            if not _ASSET.fullmatch(name):
                continue
            here = cache.path(var["sha256"], kind)
            if os.path.isfile(here):
                out["assets/" + name] = here
            elif "assets/" + name in names:
                out["assets/" + name] = zipped.read("assets/" + name)
    return out


def checkpoint_files(doc: dict, path: str, cache=None) -> dict:
    """A checkpoint of the editor's figure, as saving it at `path` writes it."""
    d = docfile.prepared(doc, path)
    files = {"document.json": _document_bytes(d)}
    files.update(_pictures(d, cache or get_cache()))
    return files


def file_files(path: str, cache=None) -> dict:
    """A checkpoint of the figure in the file at `path` as it is (what a Finder copy holds, to
    find the checkpoint it's a copy of)."""
    with zipfile.ZipFile(path) as z:
        d = json.loads(z.read(docfile.DOC_NAME))
        files = {"document.json": _document_bytes(d)}
        files.update(_pictures(d, cache or get_cache(), z))
    return files


def checkpoint_doc(store, ident: str, cid: str, cache=None, pages: list[int] | None = None) -> dict:
    """A checkpoint's figure, its placed files put in the cache (only those it hasn't). pages:
    only those pages' placed files (a thumbnail's), the figure itself whole."""
    cache = cache or get_cache()
    blobs = store.files(ident, cid)
    doc = json.loads(store.repo.object_store[blobs["document.json"]].data)
    if "mosaic" not in doc and "figassemble" in doc:
        doc["mosaic"] = doc.pop("figassemble")   # (brought in from a copy saved while mosaic was called FigAssemble)
    wanted = None
    if pages is not None:
        from ..model import used_assets
        some = {**doc, "pages": [p for i, p in enumerate(doc.get("pages") or []) if i in pages]}
        wanted = set()
        for aid in used_assets(some):
            for kind, var in (((doc.get("assets") or {}).get(aid) or {}).get("variants") or {}).items():
                wanted.add(f"{var.get('sha256', '')}{KIND_EXT.get(kind, '.' + str(kind))}")
    for name, blob in blobs.items():
        base = name[len("assets/"):] if name.startswith("assets/") else ""
        if not _ASSET.fullmatch(base) or (wanted is not None and base not in wanted):
            continue
        sha, ext = os.path.splitext(base)
        kind = _EXT_KIND.get(ext)
        if kind and not cache.has(sha, kind):
            cache.put_bytes(store.repo.object_store[blob].data, kind)
    return doc


def hold_pictures(doc: dict, path: str | None) -> int:
    """A figure put back from History keeps its linked pictures as they were at that checkpoint:
    each linked file that isn't what the figure last read is marked `held` as it is now (its
    time and size), so the editor's look for changed files passes it by until it changes again
    (assets.refresh_asset). How many were held."""
    from ..assets import resolve_link
    doc_dir = os.path.dirname(os.path.abspath(path)) if path else None
    n = 0
    for asset in (doc.get("assets") or {}).values():
        for var in ((asset or {}).get("variants") or {}).values():
            if not isinstance(var, dict) or not var.get("src"):
                continue
            var.pop("held", None)
            src = resolve_link(var, doc_dir)
            if not src:
                continue
            try:
                st = os.stat(src)
            except OSError:
                continue
            if (var.get("mtime"), var.get("bytes")) != (st.st_mtime, st.st_size):
                var["held"] = [st.st_mtime, st.st_size]
                n += 1
    return n


def without_held(path: str, dest: str) -> None:
    """A copy of the figure file at `path` at `dest` without its linked pictures' `held` marks
    (they're this computer's: what its files were when a checkpoint was put back), for Export
    with History. Every other member as it is."""
    with zipfile.ZipFile(path) as z, zipfile.ZipFile(dest, "w", zipfile.ZIP_DEFLATED) as out:
        for m in z.infolist():
            if m.filename == docfile.DOC_NAME:
                doc = json.loads(z.read(m))
                for asset in (doc.get("assets") or {}).values():
                    for var in ((asset or {}).get("variants") or {}).values():
                        if isinstance(var, dict):
                            var.pop("held", None)
                out.writestr(m, json.dumps(doc, ensure_ascii=False, indent=1))
            else:
                with z.open(m) as src, out.open(m, "w") as dst:
                    while True:
                        chunk = src.read(1 << 20)
                        if not chunk:
                            break
                        dst.write(chunk)


def thumbs_root() -> str:
    return os.path.join(config_dir(), "history-thumbs")


def _page1_key(doc: dict) -> str:
    """What page 1 is drawn from (the page, its pictures' copies, the figure's settings): checkpoints
    whose page 1 is the same share one thumbnail (a big figure's other pages edited, say)."""
    from ..model import used_assets
    page = (doc.get("pages") or [None])[0]
    pics = {aid: ((doc.get("assets") or {}).get(aid) or {}).get("variants")
            for aid in sorted(used_assets({**doc, "pages": [page] if page else []}))}
    rest = {k: v for k, v in doc.items() if k not in ("pages", "assets", "meta")}
    return hashlib.sha256(json_bytes({"page": page, "pictures": pics, "rest": rest})).hexdigest()[:32]


def thumbnail(service, ident: str, cid: str, fonts=None) -> str | None:
    """Page 1 of a checkpoint as a small PNG (THUMB_PX wide), drawn once and kept on disk under
    what it's drawn from (_page1_key) for as long as a checkpoint has it (the service's `pictures`):
    its path, or None (no page, it couldn't be drawn, or pictures are turned off)."""
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", ident or "") or not re.fullmatch(r"[0-9-]{1,40}", cid or ""):
        return None
    store, pictures = service.store, service.pictures
    if not pictures.wanted():
        return None
    blobs = store.files(ident, cid)
    if "document.json" not in blobs:
        return None
    name = f"{ident}/{_page1_key(json.loads(store.repo.object_store[blobs['document.json']].data))}.png"
    who = pictures.of(ident, cid)
    out = pictures.find(name, who)
    if out:
        return out
    doc = checkpoint_doc(store, ident, cid, pages=[0])
    if not doc.get("pages"):
        return None
    from ..export.run import page_thumbnail
    im = page_thumbnail(doc, 0, THUMB_PX, fonts=fonts)
    im.thumbnail((THUMB_PX, THUMB_PX))   # (a tall page no taller than it is wide)
    buf = io.BytesIO()
    im.save(buf, "PNG", optimize=True)
    return pictures.keep(name, who, buf.getvalue())


def kept_before() -> int:
    """How many copies mosaic kept before History (earlier versions, copies kept while editing):
    what History brings in (whether someone used mosaic before, for History's one notice)."""
    n = 0
    for top in (os.path.join(config_dir(), "versions"), os.path.join(config_dir(), "autosave", "history")):
        if not os.path.isdir(top):
            continue
        for key in os.listdir(top):
            folder = os.path.join(top, key)
            if os.path.isdir(folder):
                n += sum(1 for f in os.listdir(folder) if docfile.has_extension(f))
    return n


def same(a: str | None, b: str | None) -> bool:
    return bool(a) and bool(b) and same_path(a) == same_path(b)


def at_home(rec: dict | None, path: str | None) -> bool:
    """Whether `path` is the file a history's record is kept for: the file it was last saved as,
    or one the person chose to have share it (the "share" rule: rec["shared"])."""
    if not rec or not path:
        return False
    return same(rec.get("path"), path) or any(same(p, path) for p in rec.get("shared") or [])
