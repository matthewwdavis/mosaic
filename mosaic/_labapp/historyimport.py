"""What a checkpoint holds for each app, and bringing the apps' earlier kept copies into History.

A checkpoint is the document unpacked (history.py). Both apps make theirs with the functions here,
so a checkpoint made today and one imported from before History hold the same files the same way
(and an unchanged figure is stored once between them):

- prose:  document.json (the text, pandoc JSON), review.json, references.json, settings.json,
          assets/<name> (each figure, named by its content)
- mosaic: document.json (the figure's layout, as its file has it), assets/<sha256><ext>

Imported, from each app's settings folder (read only: nothing there is changed or removed):

- prose's earlier versions, versions/<document id>/ (index.json, <version>.json.gz, assets/): each
  keeps its id, time, word count, file name and its name if it had one
- mosaic's earlier versions of saved files, versions/<path key>/, and the copies kept while editing,
  autosave/history/<window key>/ (slim .mff copies whose placed files are in kept-assets/): grouped by
  the file they were of. mosaic's files carry no document id yet, so each file's history gets a new
  one, recorded with the file's path (the app adopts it when that file is next opened). Copies of a
  document never saved (no path) are left where they are.

Running an import again brings in only what it hasn't yet (imports.json in the store's folder).
A document that already has checkpoints of its own (saved while the import was on its way, say)
gets the earlier copies put in among them by their times (Store.add_older), never skipped.
`prose_waiting` / `mosaic_waiting` count what an import would still bring in (cheaply: folder
listings and imports.json, nothing opened), so an app takes it up whenever some is found: at each
start, History on or off (since 9 Dec 2026 the import is for everyone: the History panel is where
those copies are looked at, restored or opened as a copy, the apps' own Browse Versions having gone;
HistoryService's `waiting`). Copies an import couldn't read are noted (tried again each time, never
counted as waiting). The copies themselves are never changed, moved or removed: the apps keep only
the code that reads them.
"""
from __future__ import annotations

import gzip
import json
import os
import re
import time
import zipfile

from . import kept as _kept
from .history import _CID_RE, Store, json_bytes, new_document_id

_MOSAIC_ASSET = re.compile(r"[0-9a-f]{64}\.[a-z0-9]{1,8}")


# What a checkpoint holds ---------------------------------------------------------------------------

def prose_files(parts: dict, assets_dir: str) -> dict:
    """A prose checkpoint's files from a document's parts ({"pandoc", "review", "references",
    "settings", "assets": [figure names]}); figures from assets_dir, those not there left out."""
    files = {"document.json": json_bytes(parts.get("pandoc"), indent=None),
             "review.json": json_bytes(parts.get("review") if parts.get("review") is not None else {"comments": {}}),
             "references.json": json_bytes(parts.get("references") or []),
             "settings.json": json_bytes(parts.get("settings") or {})}
    for name in sorted(set(parts.get("assets") or [])):
        p = os.path.join(assets_dir, name)
        if _kept.safe_name(name) and os.path.isfile(p):
            files["assets/" + name] = p
    return files


def prose_parts(read) -> dict:
    """A prose checkpoint's parts back (`read(name)` gives a file's bytes):
    {"pandoc", "review", "references", "settings"}."""
    return {"pandoc": json.loads(read("document.json")), "review": json.loads(read("review.json")),
            "references": json.loads(read("references.json")), "settings": json.loads(read("settings.json"))}


def mosaic_files(zip_path: str, assets_dir: str | None = None) -> tuple[dict, list[str]]:
    """A mosaic checkpoint's files from a .mff (whole, or slim with its placed files in assets_dir
    as <sha[:2]>/<name>), and the placed files found nowhere."""
    files, missing = {}, []
    with zipfile.ZipFile(zip_path) as z:
        names = set(z.namelist())
        files["document.json"] = z.read("document.json")
        doc = json.loads(files["document.json"])
        for asset in (doc.get("assets") or {}).values():
            for kind, var in (asset.get("variants") or {}).items():
                ext = {"svg": ".svg", "pdf": ".pdf", "png": ".png", "jpeg": ".jpg", "jpg": ".jpg", "tiff": ".tif"}.get(kind, "." + kind)
                name = f"{var.get('sha256', '')}{ext}"
                if not _MOSAIC_ASSET.fullmatch(name):
                    continue
                if "assets/" + name in names:
                    files["assets/" + name] = z.read("assets/" + name)
                    continue
                beside = os.path.join(assets_dir, name[:2], name) if assets_dir else None
                if beside and os.path.isfile(beside):
                    files["assets/" + name] = beside
                else:
                    missing.append(name)
    return files, missing


# Bookkeeping ------------------------------------------------------------------------------------------

def _done(store: Store) -> dict:
    got = _kept.read_json(os.path.join(store.root, "imports.json"), {})
    return got if isinstance(got, dict) else {}


def _mark(store: Store, done: dict) -> None:
    os.makedirs(store.root, exist_ok=True)
    _kept.write_json(os.path.join(store.root, "imports.json"), done, indent=1)


def _done_at(root: str) -> dict:
    """imports.json of the store at `root`, without opening the store (none: nothing done)."""
    got = _kept.read_json(os.path.join(root, "imports.json"), {})
    return got if isinstance(got, dict) else {}


def prose_waiting(store_root: str, versions_root: str) -> int:
    """How many of prose's earlier versions an import would still bring in (0: none, or all in)."""
    if not os.path.isdir(versions_root):
        return 0
    done, n = _done_at(store_root), 0
    for doc in os.listdir(versions_root):
        index = _kept.read_json(os.path.join(versions_root, doc, "index.json"), [])
        if not isinstance(index, list):
            continue
        mine = set(done.get(f"prose:{doc}", []))
        n += sum(1 for e in index if isinstance(e, dict) and e.get("id") and e["id"] not in mine)
    return n


def mosaic_waiting(store_root: str, config_dir: str) -> int:
    """How many of mosaic's earlier copies an import would still bring in: copies of saved figures
    not in History yet, less those it couldn't read (copies of figures never saved stay out)."""
    done, n = _done_at(store_root), 0
    for top in (os.path.join(config_dir, "versions"), os.path.join(config_dir, "autosave", "history")):
        if not os.path.isdir(top):
            continue
        for key in os.listdir(top):
            folder = os.path.join(top, key)
            if not os.path.isdir(folder):
                continue
            path = (_kept.read_json(os.path.join(folder, "info.json"), {}) or {}).get("path")
            if not path:
                continue
            known = done.get(f"mosaic:{_kept.same_path(path)}") or {}
            seen = set(known.get("copies", [])) | set(known.get("unreadable", []))
            rel = os.path.relpath(folder, config_dir)   # (once a folder: thousands of copies are counted at each start)
            for n_ in os.listdir(folder):
                if n_.lower().endswith((".mff", ".mosaic", ".figasm")) and os.path.join(rel, n_) not in seen:
                    n += 1
    return n


# prose ---------------------------------------------------------------------------------------------

def import_prose(store: Store, versions_root: str, progress=None) -> dict:
    """prose's earlier versions (versions_root = its settings folder's versions/) into History.
    {"documents", "checkpoints", "named", "skipped": [(doc, why)], "missing_figures"}."""
    report = {"documents": 0, "checkpoints": 0, "named": 0, "skipped": [], "missing_figures": 0}
    done = _done(store)
    if not os.path.isdir(versions_root):
        return report
    for doc in sorted(os.listdir(versions_root)):
        folder = os.path.join(versions_root, doc)
        index = _kept.read_json(os.path.join(folder, "index.json"), [])
        if not os.path.isdir(folder) or not isinstance(index, list) or not index:
            continue
        mine = set(done.get(f"prose:{doc}", []))
        tried: list[str] = []

        def items(folder=folder, doc=doc, index=index, mine=mine, tried=tried):
            for e in sorted((e for e in index if isinstance(e, dict)), key=lambda e: _num(e.get("t")) or 0):
                vid = e.get("id")
                if not vid or vid in mine:
                    continue
                if not isinstance(vid, str) or not _CID_RE.fullmatch(vid) or _num(e.get("t")) is None:
                    report["skipped"].append((f"{doc}/{vid}", "unreadable"))   # (one odd entry never stops the rest)
                    continue
                try:
                    with gzip.open(os.path.join(folder, vid + ".json.gz"), "rt", encoding="utf-8") as fh:
                        parts = json.load(fh)
                except (OSError, ValueError):
                    report["skipped"].append((f"{doc}/{vid}", "unreadable"))
                    continue
                files = prose_files(parts, os.path.join(folder, "assets"))
                report["missing_figures"] += len(set(parts.get("assets") or [])) - sum(1 for n in files if n.startswith("assets/"))
                label = e.get("label")
                tried.append(vid)
                if progress:
                    progress(f"prose {doc[:8]}: {vid}")
                yield {"files": files, "t": float(e["t"]), "cid": vid, "kind": "save", "name": e.get("name"),
                       "path": e.get("path"), "words": e.get("words"), "named": bool(label), "note": label or None,
                       "info": {"imported": "prose versions"}}
        added = store.add_older(doc, items())
        if added:
            report["documents"] += 1
            report["checkpoints"] += len(added)
            report["named"] += sum(1 for cid in added if (store.record(doc) or {}).get("labels", {}).get(cid))
        mine.update(tried)
        if tried:
            done[f"prose:{doc}"] = sorted(mine)
            _mark(store, done)
    return report


# mosaic ----------------------------------------------------------------------------------------------

def _num(v) -> float | None:
    return float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) else None


def _copy_time(p: str) -> float:
    """When mosaic kept a copy: its file's time, unless that's not the time its name says
    (<YYYYmmdd-HHMMSS>.mff, local time) give or take a minute: a copy copied since (Finder, a
    restored backup, `cp` without -p) has a new file time, and its name keeps the real one."""
    t = os.path.getmtime(p)
    try:
        named = time.mktime(time.strptime(os.path.basename(p)[:15], "%Y%m%d-%H%M%S"))
    except ValueError:
        return t
    return t if 0 <= t - named < 60 else named


def _mosaic_copies(folder: str) -> list[tuple[str, float]]:
    out = []
    for n in os.listdir(folder):
        if n.lower().endswith((".mff", ".mosaic", ".figasm")):
            p = os.path.join(folder, n)
            out.append((p, _copy_time(p)))
    return sorted(out, key=lambda c: c[1])


def import_mosaic(store: Store, config_dir: str, progress=None) -> dict:
    """mosaic's earlier versions and editing copies (config_dir = its settings folder) into
    History, one document per file they were of. {"documents", "checkpoints", "skipped":
    [(what, why)], "unsaved_left": copies of never-saved figures left as they are, "missing_figures",
    "paths": {doc id: file path}}."""
    report = {"documents": 0, "checkpoints": 0, "skipped": [], "unsaved_left": 0, "missing_figures": 0, "paths": {}}
    done = _done(store)
    assets = os.path.join(config_dir, "kept-assets")
    by_file: dict[str, dict] = {}   # same path -> {"path", "copies": [(copy, time, kind)]}
    for top, kind in ((os.path.join(config_dir, "versions"), "save"), (os.path.join(config_dir, "autosave", "history"), "editing")):
        if not os.path.isdir(top):
            continue
        for key in sorted(os.listdir(top)):
            folder = os.path.join(top, key)
            if not os.path.isdir(folder):
                continue
            path = (_kept.read_json(os.path.join(folder, "info.json"), {}) or {}).get("path")
            copies = _mosaic_copies(folder)
            if not path:
                report["unsaved_left"] += len(copies)
                continue
            got = by_file.setdefault(_kept.same_path(path), {"path": path, "copies": []})
            got["copies"] += [(p, t, kind) for p, t in copies]
    for same, got in sorted(by_file.items()):
        known = done.get(f"mosaic:{same}")
        mine = set((known or {}).get("copies", []))
        if any(os.path.relpath(p, config_dir) not in mine for p, _, _ in got["copies"]):
            # (claimed first: a save of the figure while its copies come in takes them up)
            doc = store.claim_for_import(got["path"], known["doc"] if known else None)
        else:
            doc = known["doc"] if known else (store.find_by_path(got["path"]) or new_document_id())
        imported_cids = set((known or {}).get("cids", []))
        tried: list[str] = []
        unreadable: set[str] = set()

        def items(got=got, mine=mine, tried=tried, unreadable=unreadable):
            for p, t, kind in sorted(got["copies"], key=lambda c: c[1]):
                rel = os.path.relpath(p, config_dir)
                if rel in mine:
                    continue
                try:
                    files, missing = mosaic_files(p, assets)
                except (OSError, ValueError, KeyError, AttributeError, TypeError, zipfile.BadZipFile):   # (one odd copy never stops the rest)
                    report["skipped"].append((rel, "unreadable"))
                    unreadable.add(rel)   # (tried again next time; not waiting meanwhile: mosaic_waiting)
                    continue
                report["missing_figures"] += len(missing)
                tried.append(rel)
                if progress:
                    progress(f"mosaic {os.path.basename(got['path'])}: {os.path.basename(p)}")
                yield {"files": files, "t": t, "kind": kind, "path": got["path"],
                       "info": {"imported": "mosaic " + ("versions" if kind == "save" else "editing copies")}}
        added = store.add_older(doc, items(), skip_same=True)
        imported_cids.update(added)
        mine.update(tried)
        if added:
            store.adopt(doc, got["path"], imported_cids)   # (mosaic's file doesn't carry the id yet; under the store's lock)
            report["documents"] += 1
            report["checkpoints"] += len(added)
            report["paths"][doc] = got["path"]
        done[f"mosaic:{same}"] = {"doc": doc, "copies": sorted(mine), "cids": sorted(imported_cids)}
        if unreadable:
            done[f"mosaic:{same}"]["unreadable"] = sorted(unreadable)
        _mark(store, done)
    return report


def summary(report: dict) -> str:
    """A report in a line, for the log."""
    bits = [f"{report.get('documents', 0)} documents, {report.get('checkpoints', 0)} checkpoints"]
    if report.get("named"):
        bits.append(f"{report['named']} named")
    if report.get("skipped"):
        bits.append(f"{len(report['skipped'])} skipped")
    if report.get("unsaved_left"):
        bits.append(f"{report['unsaved_left']} copies of unsaved figures left")
    if report.get("missing_figures"):
        bits.append(f"{report['missing_figures']} figures missing")
    return ", ".join(bits) + f" ({time.strftime('%Y-%m-%d %H:%M')})"
