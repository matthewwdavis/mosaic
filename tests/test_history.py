"""History in mosaic (app/figurehistory.py and the Api around it; the shared engine and service have
their own tests in labapp): on unless the person turns it off (since 9 Dec 2026), the figure's id,
checkpoints on saving and while editing, Save As and copies made outside mosaic, renames, nothing
new kept while it's off, the panel's calls, and what mosaic kept before History brought in for
everyone (made by mosaic 0.2.0's own code: tests/data/v020_kept), with the one notice. Every test
in a settings folder of its own (MOSAIC_HOME)."""
import json
import os
import shutil
import time
import zipfile

import pytest

pytest.importorskip("dulwich")

from mosaic import docfile, model
from mosaic.app import figurehistory, kept
from mosaic.app.api import Api


@pytest.fixture
def api(tmp_path, monkeypatch):
    monkeypatch.setenv("MOSAIC_HOME", str(tmp_path / "home"))
    a = Api()
    yield a
    if a._history is not None:
        wait(lambda: not a._history.importing["running"])
        a._history.close()


@pytest.fixture
def on(api):
    """History on, as the person's choice (on by default too)."""
    api.history("set_settings", {"changes": {"enabled": True}})
    wait(lambda: not api._history.importing["running"])
    return api


@pytest.fixture
def off(api):
    """History turned off by the person (Settings ▸ History's switch)."""
    api.history("set_settings", {"changes": {"enabled": False}})
    return api


@pytest.fixture
def docs(tmp_path):
    d = tmp_path / "docs"
    d.mkdir()
    return d


def start(api):
    """The editor's start (app_info), and History's start after it, which runs in the background
    (the import begun, the one notice given), finished."""
    got = api.app_info()
    api._history_starting.join(20)
    return got


def wait(cond, secs=20):
    end = time.time() + secs
    while time.time() < end and not cond():
        time.sleep(0.02)
    return cond()


def figure(title="Figure", boxes=0):
    d = model.new_document(title)
    for k in range(boxes):
        d["pages"][0]["items"].append(model.text_item(f"box {k}", 10 + k, 10))
    return d


def with_picture(api, tmp_path, title="Figure", colour=(200, 30, 30)):
    from PIL import Image
    png = tmp_path / f"plot-{title}.png"
    Image.new("RGB", (40, 30), colour).save(png)
    d = figure(title)
    [asset] = api.add_files([str(png)])
    d["assets"][asset["asset_id"]] = asset["asset"]
    d["pages"][0]["items"].append(model.picture_item(asset["asset_id"], asset["asset"], 10, 10))
    return d


def entries(api, ident):
    return api.history("list", {"doc": ident})["entries"]


def file_doc(path):
    with zipfile.ZipFile(path) as z:
        return json.loads(z.read(docfile.DOC_NAME))


# The figure's id ---------------------------------------------------------------------------------

def test_the_id_is_meta_any_mosaic_reads_and_keeps(tmp_path):
    d = figure()
    figurehistory.set_id(d, "abc123")
    assert model.validate(d) == []
    path = str(tmp_path / "fig.mff")
    docfile.save(d, path)
    back = docfile.load(path)
    assert back["mosaic"] == model.FORMAT_VERSION and figurehistory.doc_id(back) == "abc123"
    assert figurehistory.id_at(path) == "abc123" and figurehistory.id_at(str(tmp_path / "none.mff")) is None


def test_history_is_on_for_someone_new_and_their_first_save_keeps_a_checkpoint(api, docs):
    rules = api.prefs_get()["history"]
    assert rules["enabled"] is True and rules["chosen"] is False and rules["backup"] is False
    assert rules["warn_gb"] == 2.0 and rules["after"] == "monthly"   # (bounded by thinning; a notice past 2 GB)
    path = str(docs / "fig.mff")
    got = api.save_document(figure("one", boxes=1), path)
    assert got["document_id"] and figurehistory.id_at(path) == got["document_id"]
    assert [e["kind"] for e in entries(api, got["document_id"])] == ["save"]
    assert not os.path.exists(kept.versions_root())   # (nothing kept the old way: retired)


def test_with_history_off_nothing_new_is_kept(off, docs):
    api = off
    path = str(docs / "fig.mff")
    d = figure("one")
    got = api.save_document(d, path)
    assert "document_id" not in got and figurehistory.id_at(path) is None   # no id added
    api.save_document(figure("two"), path)
    assert not os.path.exists(kept.versions_root())                          # no earlier version (retired 9 Dec 2026)
    d = figure("three")
    figurehistory.set_id(d, "given")
    api.save_document(d, path)
    assert figurehistory.id_at(path) == "given"                              # an id it has stays
    api.autosave(figure("edit"), "doc-off1", path)
    assert api.recovery_history("doc-off1") == [] and not os.path.exists(kept.history_root())   # nor copies while editing
    assert not os.path.exists(figurehistory.root())                         # History wrote nothing
    assert api.prefs_get()["history"] == {**api.prefs_get()["history"], "enabled": False, "chosen": True}


# Saving and editing with History on ---------------------------------------------------------

def test_saves_keep_checkpoints_and_an_unchanged_figure_makes_none(on, docs):
    api = on
    path = str(docs / "fig.mff")
    d = figure("one", boxes=1)
    got = api.save_document(d, path)
    ident = got["document_id"]
    assert ident and figurehistory.id_at(path) == ident and figurehistory.doc_id(d) == ident
    api.save_document(d, path)                      # the same again: no new checkpoint
    assert len(entries(api, ident)) == 1
    d["pages"][0]["items"].append(model.text_item("more", 50, 50))
    api.save_document(d, path)
    assert [e["kind"] for e in entries(api, ident)] == ["save", "save"]
    assert not os.path.isdir(kept.versions_root())  # the old earlier versions stop while History is on


def test_a_checkpoint_holds_what_the_file_does_less_what_changes_each_save(on, docs, tmp_path):
    api = on
    path = str(docs / "fig.mff")
    d = with_picture(api, tmp_path)
    api.save_document(d, path)
    files = figurehistory.checkpoint_files(d, path)
    with zipfile.ZipFile(path) as z:
        pictures = sorted(n for n in z.namelist() if n.startswith("assets/"))
        on_disk = json.loads(z.read(docfile.DOC_NAME))
        for n in pictures:
            assert isinstance(files[n], str) and os.path.isfile(files[n])   # the cache's file, not its bytes
            with open(files[n], "rb") as fh:
                assert fh.read() == z.read(n)
    assert sorted(n for n in files if n != "document.json") == pictures
    kept_doc = json.loads(files["document.json"])
    for k in ("modified", "saved_by", "document_id"):   # (what changes each save, and the id it's kept under)
        on_disk["meta"].pop(k)
    assert kept_doc == on_disk and "modified" not in kept_doc["meta"]
    assert figurehistory.file_files(path) .keys() == files.keys()
    assert figurehistory.file_files(path)["document.json"] == files["document.json"]


def test_autosaves_keep_a_checkpoint_as_often_as_the_while_editing_setting(on, docs):
    api = on
    path = str(docs / "fig.mff")
    d = figure()
    ident = api.save_document(d, path)["document_id"]
    for k in range(3):
        d["pages"][0]["items"].append(model.text_item(str(k), 10, 10))
        api.save_document(d, path, True)
    assert len(entries(api, ident)) == 1            # (every 10 minutes, by default)
    api._history_auto[ident] -= 5 * 60 + 1          # (5 minutes on)
    d["pages"][0]["items"].append(model.text_item("five", 10, 10))
    api.save_document(d, path, True)
    assert len(entries(api, ident)) == 1
    api.history("set_settings", {"changes": {"every_minutes": 5}})
    api.save_document(d, path, True)
    assert len(entries(api, ident)) == 2
    api.history("set_settings", {"changes": {"every_minutes": 0}})   # (never: only ⌘S's saves)
    api._history_auto[ident] -= 3600
    d["pages"][0]["items"].append(model.text_item("never", 10, 10))
    api.save_document(d, path, True)
    assert len(entries(api, ident)) == 2
    api.save_document(d, path)
    assert len(entries(api, ident)) == 3


def test_unsaved_editing_keeps_a_checkpoint_every_few_minutes(on, docs):
    api = on
    path = str(docs / "fig.mff")
    d = figure()
    ident = api.save_document(d, path)["document_id"]
    d["pages"][0]["items"].append(model.text_item("edit", 10, 10))
    api.autosave(d, "doc-ed1", path)
    assert len(entries(api, ident)) == 1            # (just saved: not due yet)
    api._history._last[ident] = time.time() - 601
    api.autosave(d, "doc-ed1", path)
    got = entries(api, ident)
    assert [e["kind"] for e in got] == ["editing", "save"]
    assert api.recovery_history("doc-ed1") == []    # the old editing history stops while History is on
    # A figure never saved has no id, so no history (its recovery copy covers it)
    api.autosave(figure("new"), "doc-ed2", None)
    assert len(api.history("room", {})["documents"]) == 1
    # Unsaved work kept at once, before the History panel puts something else in the editor
    d["pages"][0]["items"].append(model.text_item("more", 20, 20))
    e = api.history_unsaved(d, path)
    assert e["kind"] == "editing" and entries(api, ident)[0]["id"] == e["id"]


# Copies ------------------------------------------------------------------------------------------

def test_save_as_is_a_figure_of_its_own_whose_history_starts_with_the_originals(on, docs):
    api = on
    a, b = str(docs / "a.mff"), str(docs / "b.mff")
    d = figure(boxes=1)
    first = api.save_document(d, a)["document_id"]
    before = [e["id"] for e in entries(api, first)]
    d["pages"][0]["items"].append(model.text_item("copy's own", 30, 30))
    got = api.save_document(d, b, False, a)
    second = got["document_id"]
    assert second != first and figurehistory.id_at(b) == second and figurehistory.id_at(a) == first
    assert [e["id"] for e in entries(api, second)][1:] == before        # the original's past, then its own
    assert [e["id"] for e in entries(api, first)] == before              # the original as it was
    # Save As onto its own file is a plain save
    assert api.save_document(d, b, False, b)["document_id"] == second


def test_a_finder_copy_gets_its_own_history_or_asks(on, docs):
    api = on
    a, b, c = str(docs / "a.mff"), str(docs / "b.mff"), str(docs / "c.mff")
    d = figure(boxes=1)
    first = api.save_document(d, a)["document_id"]
    shutil.copy(a, b)                               # (as the Finder duplicates it)
    copy = docfile.load(b)
    got = api.save_document(copy, b)
    assert got["document_id"] != first and figurehistory.id_at(a) == first
    # (the original's checkpoints; the copy's save, the same figure, makes none of its own)
    assert [e["id"] for e in entries(api, got["document_id"])] == [e["id"] for e in entries(api, first)]
    api.history("set_settings", {"changes": {"duplicates": "ask"}})
    shutil.copy(a, c)
    copy = docfile.load(c)
    asked = api.save_document(copy, c)
    assert asked == {"ask": True, "path": c} and figurehistory.id_at(c) == first   # nothing written yet
    shared = api.save_document(copy, c, False, None, "share")
    assert shared["document_id"] == first


def test_a_finder_copy_never_puts_a_checkpoint_in_the_originals_history(on, docs):
    # (File ▸ Save Checkpoint… on a Finder copy opened and not edited, the original saved since:
    # the copy's state went into the original's history and took its record, so the original
    # counted as the copy at its next save and lost its id)
    api = on
    a, b = str(docs / "a.mff"), str(docs / "a copy.mff")
    d = figure(boxes=1)
    first = api.save_document(d, a)["document_id"]
    shutil.copy(a, b)
    d["pages"][0]["items"].append(model.text_item("later", 30, 30))
    api.save_document(d, a)
    before = [e["id"] for e in entries(api, first)]
    copy = docfile.load(b)
    assert api.history_status(first, b) == "copy" and api.history_status(first, a) == "same"
    with pytest.raises(ValueError):
        api.history_keep(copy, b, "Sent to the journal")
    assert [e["id"] for e in entries(api, first)] == before and figurehistory.same(api._history.store.record(first)["path"], a)
    # Saved first (as the editor does), the copy is a figure of its own, and the checkpoint its own
    ident = api.save_document(copy, b)["document_id"]
    assert ident != first and api.history_status(ident, b) == "same"
    assert api.history_keep(copy, b, "Sent to the journal")["note"] == "Sent to the journal"
    assert api.save_document(docfile.load(a), a)["document_id"] == first


def test_history_status_says_where_a_figure_stands(off, tmp_path):
    api = off
    home, docs = v020_home(tmp_path)
    path, other = str(docs / "Figure A.mff"), str(docs / "other.mff")
    assert api.history_status(None, path) == "off"                    # (off, nothing brought in yet)
    start(api)                                                        # (the start: brought in, History on or off)
    assert wait(lambda: api._history.importing["done"])
    assert api.history_status(None, path) == "adopt"                 # (off too: the panel shows them)
    assert api.history_status(None, other) == "off"
    api.history("set_settings", {"changes": {"enabled": True}})
    assert api.history_status(None, path) == "adopt" and api.history_status(None, other) == "none"
    assert api.history_status("unknown1", path) == "new"
    ident = api.save_document(docfile.load(path), path)["document_id"]
    assert api.history_status(ident, path) == "same"
    moved = str(docs / "moved.mff")
    os.rename(path, moved)                                            # (moved in the Finder)
    assert api.history_status(ident, moved) == "moved"


def test_a_renamed_file_keeps_its_history(on, docs):
    api = on
    path = str(docs / "fig.mff")
    ident = api.save_document(figure(), path)["document_id"]
    new = api.rename_document(path, "renamed")["path"]
    rec = api._history.store.record(ident)
    assert figurehistory.same(rec["path"], new) and rec["name"] == "renamed.mff"


# Bringing in what mosaic kept before History ------------------------------------------------------

def test_the_first_save_takes_up_what_was_brought_in_and_keeps_the_file_as_it_was_first(api, tmp_path):
    """A figure saved before History: its earlier versions were brought in, not the file as it is
    (mosaic kept the file saved over each time): the first save with History keeps that first
    (HistoryService.keep_first), so it never goes over something History hasn't got."""
    home, docs = v020_home(tmp_path)
    path = str(docs / "Figure B.mff")
    as_it_was = docfile.load(path)
    start(api)
    assert wait(lambda: api._history.importing["done"])
    [ident] = [d for d, p in api._history.importing["report"]["paths"].items() if p == path]
    assert [e["kind"] for e in entries(api, ident)] == ["save"]       # (Figure B's one earlier version)
    d = docfile.load(path)
    assert figurehistory.doc_id(d) is None and api.history_adopted(path) == ident
    d["pages"][0]["items"].append(model.text_item("today's edit", 10, 60))
    saved_at = os.path.getmtime(path)
    assert api.save_document(d, path)["document_id"] == ident
    es = entries(api, ident)
    assert [e["kind"] for e in es] == ["save", "save", "save"]        # this save, the file as it was, the one brought in
    kept_first = json.loads(api._history.files(ident, es[1]["id"])["document.json"])
    assert len(kept_first["pages"][0]["items"]) == len(as_it_was["pages"][0]["items"])
    assert es[1]["t"] == pytest.approx(saved_at, abs=1)               # (at the file's own time)
    # Saved again: no second copy of the file as it was
    d["pages"][0]["items"].append(model.text_item("more", 10, 80))
    api.save_document(d, path)
    assert [e["kind"] for e in entries(api, ident)] == ["save"] * 4


def test_save_as_of_a_figure_saved_before_history_carries_what_was_brought_in(api, tmp_path):
    # (birch_figures_v7 saved as birch_figures_v8 the first time with History: v8's history starts
    # with v7's earlier versions, and v7 still takes up its own when next saved)
    home, docs = v020_home(tmp_path)
    path, new = str(docs / "Figure A.mff"), str(docs / "Figure A v8.mff")
    start(api)
    assert wait(lambda: api._history.importing["done"])
    [old] = [d for d, p in api._history.importing["report"]["paths"].items() if p == path]
    d = docfile.load(path)
    got = api.save_document(d, new, False, path)
    assert got["document_id"] != old and figurehistory.id_at(new) == got["document_id"]
    assert [e["id"] for e in entries(api, got["document_id"])][1:] == [e["id"] for e in entries(api, old)]
    assert figurehistory.id_at(path) is None
    assert api.save_document(docfile.load(path), path)["document_id"] == old   # (v7 takes up its own)


def test_a_figure_carrying_an_id_saved_somewhere_new_leaves_the_originals_history_alone(on, docs):
    # (a figure with another file's id, saved where no file is yet, not by Save As: a copy of that
    # figure, as a Finder duplicate is, never the original's own history moving to the new file)
    api = on
    a, b = str(docs / "a.mff"), str(docs / "b.mff")
    d = figure(boxes=1)
    first = api.save_document(d, a)["document_id"]
    before = [e["id"] for e in entries(api, first)]
    d["pages"][0]["items"].append(model.text_item("the copy's", 30, 30))
    got = api.save_document(d, b)
    assert got["document_id"] != first and figurehistory.id_at(b) == got["document_id"]
    assert [e["id"] for e in entries(api, first)] == before
    assert figurehistory.same(api._history.store.record(first)["path"], a)
    assert api.save_document(docfile.load(a), a)["document_id"] == first   # (the original stays itself)


# The panel's calls -------------------------------------------------------------------------------

def test_opening_the_panel_while_history_is_off_writes_nothing(off):
    api = off
    assert api.history("list", {"doc": None})["enabled"] is False
    assert api.history("room", {})["bytes"] == 0
    assert api.history("settings", {})["rules"]["enabled"] is False
    assert api.history_adopted(None) is None and api.history_adopted("/nowhere/fig.mff") is None
    assert not os.path.exists(figurehistory.root())


def test_save_checkpoint_load_and_open_as_copy(on, docs, tmp_path, monkeypatch):
    api = on
    path = str(docs / "fig.mff")
    with pytest.raises(ValueError):
        api.history_keep(figure(), path, "Not saved yet")
    d = with_picture(api, tmp_path)
    ident = api.save_document(d, path)["document_id"]
    named = api.history_keep(d, path, "Sent to Anna")
    assert named["named"] and named["note"] == "Sent to Anna" and len(entries(api, ident)) == 1   # (the save's, named)
    d["pages"][0]["items"].clear()
    api.save_document(d, path)
    # A checkpoint back in the editor: its placed files back in the cache too
    from mosaic import assets
    cache_root = str(tmp_path / "other-cache")
    monkeypatch.setattr(assets, "_cache", assets.AssetCache(cache_root))
    back = api.history_load(ident, named["id"])["doc"]
    assert len(back["pages"][0]["items"]) == 1
    var = next(iter(next(iter(back["assets"].values()))["variants"].items()))
    assert assets.get_cache().has(var[1]["sha256"], var[0])
    # Open as Copy: a new file, an id of its own, its history up to that checkpoint
    copy = str(docs / "copy.mff")
    got = api.history_open_copy(ident, named["id"], copy)
    assert got["path"] == copy and got["document_id"] != ident
    assert len(file_doc(copy)["pages"][0]["items"]) == 1
    assert [e["id"] for e in entries(api, got["document_id"])] == [named["id"]]   # (its save, the same: none of its own)
    with pytest.raises(ValueError):
        api.history_open_copy(ident, named["id"], path)   # (never over the figure's own file)


def test_mosaic_build_save_keeps_a_checkpoint_with_history_on(on, tmp_path, capsys):
    from mosaic import cli
    from mosaic.assets import get_cache, new_asset
    plots = tmp_path / "Figures"
    plots.mkdir()

    def plot(colour):
        (plots / "p.svg").write_text('<svg xmlns="http://www.w3.org/2000/svg" width="80pt" height="50pt" viewBox="0 0 80 50">'
                                     f'<rect x="5" y="5" width="70" height="40" fill="{colour}"/></svg>')
        t = time.time() + len(colour) + (10 if colour == "#993333" else 0)
        os.utime(plots / "p.svg", (t, t))
    plot("#336699")
    d = figure()
    aid, asset, _ = new_asset(str(plots / "p.svg"), get_cache())
    d["assets"][aid] = asset
    d["pages"][0]["items"].append(model.picture_item(aid, asset, 10, 10))
    path = str(tmp_path / "fig.mff")
    ident = on.save_document(d, path)["document_id"]
    plot("#993333")   # (R saved the plot again)
    assert cli.main(["build", path, "-f", "svg", "--save", "--json"]) == 0
    assert json.loads(capsys.readouterr().out)["saved"] == path
    assert len(entries(on, ident)) == 2 and figurehistory.id_at(path) == ident
    assert not os.path.isdir(kept.versions_root())   # (no earlier version kept: History has it)


# Round 2 (2026-12-07): pictures held after a restore, no extra checkpoint, renames, History off,
# shared files, thumbnails, the draft open, the size notice --------------------------------------

def linked_figure(tmp_path, colour="#336699"):
    from mosaic.assets import get_cache, new_asset
    plots = tmp_path / "Figures"
    plots.mkdir(exist_ok=True)
    plot = plots / "p.svg"
    redraw(plot, colour, 0)
    d = figure()
    aid, asset, _ = new_asset(str(plot), get_cache())
    d["assets"][aid] = asset
    d["pages"][0]["items"].append(model.picture_item(aid, asset, 10, 10))
    return d, aid, plot


def redraw(plot, colour, later):
    """The plot saved again by R (another colour), its time `later` seconds on."""
    plot.write_text('<svg xmlns="http://www.w3.org/2000/svg" width="80pt" height="50pt" viewBox="0 0 80 50">'
                    f'<rect x="5" y="5" width="70" height="40" fill="{colour}"/></svg>')
    t = time.time() + later
    os.utime(plot, (t, t))


def look(api, d, path, force=False):
    """The editor's look for changed linked files: what it would update."""
    linked = {k: a for k, a in d["assets"].items() if a.get("auto_update")}
    return api.refresh_assets(linked, path, force)["changed"]


def test_a_restored_figure_holds_its_pictures_until_their_files_change_again(on, docs, tmp_path):
    api = on
    path = str(docs / "fig.mff")
    d, aid, plot = linked_figure(tmp_path)
    ident = api.save_document(d, path)["document_id"]
    first = entries(api, ident)[0]
    redraw(plot, "#993333", 10)                     # (R saved the plot again: the editor takes it in)
    d["assets"][aid] = look(api, d, path)[aid]
    api.save_document(d, path)
    # Restore the first checkpoint, as the panel and editor do it
    api.history_unsaved(d, path)
    got = api.history("restore", {"doc": ident, "id": first["id"]})
    back = api.history_load(ident, got["id"], path)["doc"]
    assert back["assets"][aid]["variants"]["svg"]["sha256"] == first_sha(api, ident, first["id"], aid)
    assert look(api, back, path) == {}              # held: the plot as it was, not today's
    back["meta"]["document_id"] = ident
    api.save_document(back, path)
    assert look(api, docfile.load(path), path) == {}   # (and still when the figure is opened again)
    assert entries(api, ident)[0]["kind"] == "restore"   # (the save makes no second checkpoint)
    assert look(api, back, path, force=True)        # Refresh All reads it anyway
    redraw(plot, "#339933", 20)                     # a real change later: taken in as always
    assert aid in look(api, back, path)


def first_sha(api, ident, cid, aid):
    d = json.loads(api._history.files(ident, cid)["document.json"])
    return d["assets"][aid]["variants"]["svg"]["sha256"]


def test_open_as_copy_holds_its_pictures_too(on, docs, tmp_path):
    api = on
    path = str(docs / "fig.mff")
    d, aid, plot = linked_figure(tmp_path)
    ident = api.save_document(d, path)["document_id"]
    first = entries(api, ident)[0]
    redraw(plot, "#993333", 10)
    copy = str(docs / "copy.mff")
    api.history_open_copy(ident, first["id"], copy)
    assert look(api, docfile.load(copy), copy) == {}


def test_a_figure_renamed_before_taking_up_its_imported_history_still_finds_it(api, tmp_path):
    home, docs = v020_home(tmp_path)
    path = str(docs / "Figure A.mff")
    start(api)
    assert wait(lambda: api._history.importing["done"])
    [old] = [d for d, p in api._history.importing["report"]["paths"].items() if p == path]
    new = api.rename_document(path, "renamed")["path"]
    assert api.history_status(None, new) == "adopt" and api.history_adopted(new) == old
    assert api.save_document(docfile.load(new), new)["document_id"] == old
    # Off: a renamed figure's history follows too (so turning History on later finds it)
    api.history("set_settings", {"changes": {"enabled": False}})
    newer = api.rename_document(new, "again")["path"]
    assert figurehistory.same(api._history.store.record(old)["path"], newer)
    assert os.path.isdir(home / "versions" / kept.file_key(path))   # (the old copies stay where they were)


def test_with_history_off_a_figure_with_a_history_can_restore_and_undo_it(on, docs):
    api = on
    path = str(docs / "fig.mff")
    d = figure(boxes=1)
    ident = api.save_document(d, path)["document_id"]
    first = entries(api, ident)[0]
    api.history("set_settings", {"changes": {"enabled": False}})
    d["pages"][0]["items"].append(model.text_item("saved while off", 30, 30))
    api.save_document(d, path)                       # (not kept: History is off)
    assert len(entries(api, ident)) == 1
    kept_now = api.history_unsaved(d, path)          # the panel's beforeChange keeps it anyway
    assert kept_now and len(entries(api, ident)) == 2
    got = api.history("restore", {"doc": ident, "id": first["id"]})
    undone = api.history("undo_restore", {"doc": ident, "id": got["id"]})
    back = api.history_load(ident, undone["id"], path)["doc"]
    assert len(back["pages"][0]["items"]) == 2       # the figure as saved while off, back
    with pytest.raises(Exception):
        api.history("name", {"doc": ident, "id": first["id"], "note": "x"})   # (the rest waits for History on)


def test_files_sharing_one_history_keep_checkpoints_while_editing(on, docs):
    api = on
    a, b = str(docs / "a.mff"), str(docs / "b.mff")
    d = figure(boxes=1)
    first = api.save_document(d, a)["document_id"]
    shutil.copy(a, b)
    copy = docfile.load(b)
    assert api.save_document(copy, b, False, None, "share")["document_id"] == first
    api.save_document(docfile.load(a), a)            # (the record's path back to a)
    assert api.history_status(first, b) == "same" and api.history_status(first, a) == "same"
    copy["pages"][0]["items"].append(model.text_item("edit in b", 30, 30))
    assert api.history_unsaved(copy, b) is not None


def test_thumbnails_are_page_one_drawn_once(on, docs, tmp_path):
    api = on
    path = str(docs / "fig.mff")
    d, _, _ = linked_figure(tmp_path)
    ident = api.save_document(d, path)["document_id"]
    cid = entries(api, ident)[0]["id"]
    got = api.history_thumbnail(ident, cid)
    assert got and got.startswith("data:image/png;base64,")
    kept = os.listdir(os.path.join(figurehistory.thumbs_root(), ident))
    assert len(kept) == 1
    from PIL import Image
    with Image.open(os.path.join(figurehistory.thumbs_root(), ident, kept[0])) as im:
        assert im.width <= figurehistory.THUMB_PX and im.height <= figurehistory.THUMB_PX
    assert api.history_thumbnail(ident, cid) == got
    assert api.history_thumbnail(ident, "../x") is None
    # Another page edited: the next checkpoint's page 1 is the same, so it shares that thumbnail;
    # page 1 changed: one of its own
    d["pages"].append(model.new_document("p2")["pages"][0])
    d["meta"]["document_id"] = ident
    api.save_document(d, path)
    cid2 = entries(api, ident)[0]["id"]
    assert cid2 != cid and api.history_thumbnail(ident, cid2) == got
    assert len(os.listdir(os.path.join(figurehistory.thumbs_root(), ident))) == 1
    d["pages"][0]["items"].append(model.text_item("new", 5, 5))
    api.save_document(d, path)
    cid3 = entries(api, ident)[0]["id"]
    assert api.history_thumbnail(ident, cid3) not in (None, got)
    assert len(os.listdir(os.path.join(figurehistory.thumbs_root(), ident))) == 2


def pictures() -> list:
    """Every picture kept of a checkpoint: "<id or pages>/<name>.png"."""
    root = figurehistory.thumbs_root()
    return sorted(f"{os.path.basename(w)}/{n}" for w, _, names in os.walk(root) for n in names if n.endswith(".png"))


def three_checkpoints(api, docs, tmp_path):
    """A figure saved three times: the first two with the same page 1. (its id, the checkpoints' ids)."""
    path = str(docs / "fig.mff")
    d, _, _ = linked_figure(tmp_path)
    ident = api.save_document(d, path)["document_id"]
    d["meta"]["document_id"] = ident
    ids = [entries(api, ident)[0]["id"]]
    d["pages"].append(model.new_document("p2")["pages"][0])
    api.save_document(d, path)
    ids.append(entries(api, ident)[0]["id"])
    d["pages"][0]["items"].append(model.text_item("new", 5, 5))
    api.save_document(d, path)
    ids.append(entries(api, ident)[0]["id"])
    return ident, ids


def test_a_deleted_checkpoints_pictures_go_at_once_unless_another_shares_them(on, docs, tmp_path):
    api = on
    ident, (a, b, c) = three_checkpoints(api, docs, tmp_path)
    assert all(api.history_thumbnail(ident, cid) for cid in (a, b, c))
    token = api.history_sides_open({"left": {"doc": ident, "id": c}, "right": {"doc": ident, "id": a}})["token"]
    assert api.history_side_png(token, "left", 0, 240) and api.history_side_png(token, "right", 0, 240)
    api.history_sides_close(token)
    assert len(pictures()) == 4, "two for the panel, two of Compare's"
    api.history("delete", {"doc": ident, "ids": [a]})
    assert len([p for p in pictures() if p.startswith(ident)]) == 2, "the second checkpoint has the first's page 1 too"
    assert len([p for p in pictures() if p.startswith("pages/")]) == 1, "Compare's page of it was only the first's"
    api.history("delete", {"doc": ident, "ids": [b]})
    assert len([p for p in pictures() if p.startswith(ident)]) == 1
    assert api.history_thumbnail(ident, c)


def test_pictures_turned_off_are_removed_and_none_drawn_but_compare_still_shows_its_pages(on, docs, tmp_path, monkeypatch):
    api = on
    ident, (a, b, c) = three_checkpoints(api, docs, tmp_path)
    assert api.history_thumbnail(ident, c) and pictures()
    assert api.history("settings", {})["rules"]["pictures"] is True, "on unless turned off"
    api.history("set_settings", {"changes": {"pictures": False}})
    assert pictures() == []
    assert api.history_thumbnail(ident, c) is None
    from mosaic.export import run
    drawn, real = [], run.page_thumbnail
    monkeypatch.setattr(run, "page_thumbnail", lambda *x, **k: drawn.append(1) or real(*x, **k))
    token = api.history_sides_open({"left": {"doc": ident, "id": c}})["token"]
    png = api.history_side_png(token, "left", 0, 240)
    assert png.startswith(b"\x89PNG") and api.history_side_png(token, "left", 0, 240) == png
    assert len(drawn) == 1 and pictures() == [], "drawn once for the comparison, and not kept"


def test_pictures_an_earlier_mosaic_left_behind_go_when_it_starts(on, docs, tmp_path):
    api = on
    ident, (a, b, c) = three_checkpoints(api, docs, tmp_path)
    for old in (ident, "pages", "a-figure-long-gone"):
        os.makedirs(os.path.join(figurehistory.thumbs_root(), old), exist_ok=True)
        with open(os.path.join(figurehistory.thumbs_root(), old, "0" * 32 + ".png"), "wb") as fh:
            fh.write(b"old")
    assert api.history_thumbnail(ident, c)
    api._history_service().tidy_pictures()
    assert [p.split("/")[0] for p in pictures()] == [ident], "only the one drawn for a checkpoint that's there"


def test_the_draft_open_is_said_unless_it_is_the_first(on, docs):
    api = on
    path = str(docs / "fig.mff")
    ident = api.save_document(figure(boxes=1), path)["document_id"]
    assert api.history_draft(ident) is None and api.history_draft(None) is None
    api.history("new_version", {"doc": ident, "name": "For the talk"})
    assert api.history_draft(ident)["name"] == "For the talk"


def test_the_size_notice_comes_once(on, docs):
    api = on
    api.history("set_settings", {"changes": {"warn_gb": 0.0000001}})
    path = str(docs / "fig.mff")
    api.save_document(figure(boxes=1), path)
    assert wait(lambda: api._history._notices, 10)
    got = api.history("notices", {})
    assert [n["kind"] for n in got] == ["size"] and api.history("notices", {}) == []


def test_quitting_closes_history_once_its_background_work_is_done(api, on, docs):
    """window.py's leaving(): Api.close_history (labapp's HistoryService.close) waits for the work
    a save started (keeping checkpoints tidy) and closes the store; History used again opens it."""
    fresh = Api()
    assert fresh.close_history() is True and fresh._history is None   # (History never used: nothing made)
    path = str(docs / "Fig.mff")
    ident = on.save_document(figure("Fig", boxes=1), path)["document_id"]
    d = figure("Fig", boxes=2)
    figurehistory.set_id(d, ident)
    on.save_document(d, path)
    assert on.close_history() is True and on._history._store is None
    assert len(on.history("list", {"doc": ident})["entries"]) == 2


# History on by default (2026-12-09, so the older keeping could be removed): what mosaic kept before History (made by mosaic 0.2.0's own code) brought in for
# everyone at the start, History on or off, never changed or removed; the one notice ------------

V020 = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "v020_kept")
# The settings mosaic's main kept from 8 Dec 2026, for someone who switched History off or on
# (Settings ▸ History's switch: nothing else wrote "enabled"; no "chosen" then)
MAIN_OFF = {"enabled": False, "on_save": True, "every_minutes": 10, "keep_all_hours": 1, "hourly_days": 1,
            "daily_days": 30, "weekly_days": 365, "after": "monthly", "warn_gb": 2.0, "thin_imported": False,
            "compact": True, "duplicates": "own", "backup": False, "backup_when": "named"}
MAIN_ON = {**MAIN_OFF, "enabled": True}


def v020_home(tmp_path, prefs=None):
    """What mosaic 0.2.0 kept (tests/data/v020_kept, made by its own code: make_v020_kept.py),
    copied into this test's settings folder, and its figure files copied into v020docs/, the paths
    inside pointing at them (and each file's versions folder named for where it is now, as mosaic
    names them). Copies, never links. prefs: a settings file as an earlier mosaic left it."""
    home, docs = tmp_path / "home", tmp_path / "v020docs"
    shutil.copytree(os.path.join(V020, "home"), home, dirs_exist_ok=True)
    shutil.copytree(os.path.join(V020, "docs"), docs)
    for info in [*home.glob("versions/*/info.json"), *home.glob("autosave/history/*/info.json"), *home.glob("autosave/*.json")]:
        got = json.loads(info.read_text())
        if got.get("path"):
            got["path"] = str(docs / os.path.basename(got["path"]))
            info.write_text(json.dumps(got))
            if info.parent.parent.name == "versions":
                os.rename(info.parent, info.parent.parent / kept.file_key(got["path"]))
    if prefs is not None:
        (home / "prefs.json").write_text(json.dumps({"prefs_version": 3, **prefs}))
    return home, docs


def kept_tree(home):
    """{path: bytes} of everything mosaic kept before History (versions, editing copies, pictures)."""
    out = {}
    for part in ("versions", "autosave/history", "kept-assets"):
        for folder, _, names in os.walk(home / part):
            for n in names:
                p = os.path.join(folder, n)
                with open(p, "rb") as fh:
                    out[os.path.relpath(p, home).replace(os.sep, "/")] = fh.read()   # ("/" on Windows too)
    return out


def started(tmp_path, monkeypatch, **kw):
    """mosaic started (Api(), then app_info() as the editor's start calls it) on a settings folder
    as an earlier mosaic left it: v020_home(**kw)."""
    home, docs = v020_home(tmp_path, **kw)
    monkeypatch.setenv("MOSAIC_HOME", str(home))
    api = Api()
    start(api)
    return api, home, docs


def test_someone_who_never_chose_has_history_on_their_earlier_versions_in_it_and_one_notice(tmp_path, monkeypatch):
    # (0.2.0's settings: History never set; the one-time offer to turn it on declined)
    api, home, docs = started(tmp_path, monkeypatch, prefs={"history_offered": True, "units": "mm"})
    a = str(docs / "Figure A.mff")
    before = kept_tree(home)
    try:
        assert api.prefs_get()["history"]["enabled"] is True
        assert wait(lambda: api._history.importing["done"])
        rep = api._history.importing["report"]
        assert rep["documents"] == 2 and rep["checkpoints"] == 7 and rep["unsaved_left"] == 2 and not rep["skipped"]
        assert rep["missing_figures"] == 0 and api._history.waiting() == 0
        assert kept_tree(home) == before   # (read only: nothing there changed or removed)
        [n] = api.history("notices", {})
        assert n["kind"] == "history_on" and n["action"] == "settings"
        assert "History is now on" in n["text"] and "Settings ▸ History turns it off" in n["text"]
        assert not any(w in n["text"].lower() for w in ("git", "commit", "repositor", "branch"))
        stored = json.loads((home / "prefs.json").read_text())
        assert "history_offered" not in stored and stored["units"] == "mm"              # (a retired setting dropped)
        assert stored["history"]["told_default"] is True and stored["history"]["chosen"] is False   # (still the default's)
        # The panel shows Figure A's earlier versions before its file carries an id (history_adopted)
        assert api.history_status(None, a) == "adopt"
        ident = api.history_adopted(a)
        es = entries(api, ident)
        assert [e["kind"] for e in es] == ["editing", "editing", "save", "save", "save", "save"]
        pic = next(k for k in before if k.startswith("kept-assets/"))
        assert api._history.store.read(ident, es[-1]["id"], "assets/" + os.path.basename(pic)) == before[pic]
        # Restored from the panel: the figure takes the id, what it was is kept first (beforeChange)
        d = docfile.load(a)
        figurehistory.set_id(d, ident)
        assert api.history_unsaved(d, a)["kind"] == "editing"
        got = api.history("restore", {"doc": ident, "id": es[-1]["id"]})
        back = api.history_load(ident, got["id"], a)["doc"]
        back["meta"]["document_id"] = ident
        assert api.save_document(back, a)["document_id"] == ident and figurehistory.id_at(a) == ident
        assert [e["kind"] for e in entries(api, ident)][:2] == ["restore", "editing"]
        assert kept_tree(home) == before
    finally:
        api.close_history()
    # Started again: nothing more brought in, nothing said
    again = Api()
    start(again)
    try:
        assert not again._history.importing["running"] and again.history("notices", {}) == []
    finally:
        again.close_history()


def test_someone_who_turned_history_off_keeps_it_off_and_can_still_look_back(tmp_path, monkeypatch):
    api, home, docs = started(tmp_path, monkeypatch, prefs={"history": MAIN_OFF})
    a = str(docs / "Figure A.mff")
    before = kept_tree(home)
    try:
        assert api.prefs_get()["history"]["enabled"] is False and api.prefs_get()["history"]["chosen"] is True
        assert wait(lambda: api._history.importing["done"])   # (brought in all the same)
        assert api._history.importing["report"]["checkpoints"] == 7 and not api._history.enabled()
        [n] = api.history("notices", {})
        assert n["kind"] == "history_off" and "stays off" in n["text"] and "open as a copy" in n["text"]
        ident = api.history_adopted(a)
        got = api.history("list", {"doc": ident})
        assert got["enabled"] is False and len(got["entries"]) == 6
        # Look back: restore (and undo it), open as a copy; nothing else
        d = docfile.load(a)
        figurehistory.set_id(d, ident)
        api.history_unsaved(d, a)
        restored = api.history("restore", {"doc": ident, "id": got["entries"][-1]["id"]})
        undone = api.history("undo_restore", {"doc": ident, "id": restored["id"]})
        assert undone["kind"] == "restore"
        copy = str(docs / "Figure A (copy).mff")
        opened = api.history_open_copy(ident, got["entries"][-1]["id"], copy)
        assert opened["document_id"] and figurehistory.id_at(copy) == opened["document_id"]
        with pytest.raises(Exception):
            api.history("name", {"doc": ident, "id": got["entries"][0]["id"], "note": "x"})
        # Saving Figure B with History off: nothing kept, no id given
        b = str(docs / "Figure B.mff")
        n_b = len(entries(api, api.history_adopted(b)))
        out = api.save_document(docfile.load(b), b)
        assert "document_id" not in out and figurehistory.id_at(b) is None
        assert len(entries(api, api.history_adopted(b))) == n_b
        assert kept_tree(home) == before and not os.path.exists(kept.versions_root() + "/new")
    finally:
        api.close_history()


def test_someone_with_history_on_already_finds_it_as_it_was(tmp_path, monkeypatch):
    # (switched on in Settings ▸ History on 8 Dec 2026, as someone did: its import done, figures saved since)
    api, home, docs = started(tmp_path, monkeypatch, prefs={"history": MAIN_ON})
    a = str(docs / "Figure A.mff")
    try:
        assert wait(lambda: api._history.importing["done"])
        ident = api.save_document(docfile.load(a), a)["document_id"]
        listed = [e["id"] for e in entries(api, ident)]
        assert api.history("notices", {}) == []   # (they chose it: nothing to tell)
    finally:
        api.close_history()
    again = Api()
    start(again)
    try:
        assert not again._history.importing["running"] and again._history.waiting() == 0
        assert [e["id"] for e in entries(again, ident)] == listed and again.history("notices", {}) == []
        assert again.prefs_get()["history"]["enabled"] is True
    finally:
        again.close_history()


def slow_import(monkeypatch, gate=None, each=0.05):
    """The import of mosaic's copies, each copy taking `each` s, waiting at `gate` (an Event) from
    the second copy on until it's set; how many copies it has been given (`seen`)."""
    from mosaic._labapp import historyimport as hi
    real = hi.import_mosaic
    seen = []

    def import_mosaic(store, home, progress=None):
        def slowly(what):
            seen.append(what)
            if gate is not None and len(seen) > 1:
                gate.wait(30)
            time.sleep(each)
            if progress:
                progress(what)   # (raises Stopped when mosaic is quitting)
        return real(store, home, slowly)
    monkeypatch.setattr(hi, "import_mosaic", import_mosaic)
    return seen


def test_quitting_while_they_come_in_stops_between_copies_and_the_next_start_goes_on(tmp_path, monkeypatch):
    seen = slow_import(monkeypatch, each=0.2)
    api, home, docs = started(tmp_path, monkeypatch)
    before = kept_tree(home)
    assert wait(lambda: len(seen) >= 2)
    t0 = time.monotonic()
    assert api.close_history() is True and time.monotonic() - t0 < 3   # (window.py's leaving: it stops between copies)
    assert not api._history.importing["done"] and not (home / "history" / "imported.json").exists()
    assert kept_tree(home) == before
    monkeypatch.undo()
    monkeypatch.setenv("MOSAIC_HOME", str(home))
    later = Api()
    start(later)
    try:
        assert wait(lambda: later._history.importing["done"])
        a = str(docs / "Figure A.mff")
        assert len(entries(later, later.history_adopted(a))) == 6   # (each once: none twice, none missing)
        assert later._history.waiting() == 0 and kept_tree(home) == before
    finally:
        later.close_history()


def test_quitting_while_the_start_still_counts_the_copies_begins_nothing(tmp_path, monkeypatch):
    # (counting thousands of copies takes a second or more, away from the start: mosaic quitting
    # meanwhile starts no import after it has closed History; the next start brings them in)
    import threading
    from mosaic._labapp import historyimport as hi
    real, gate, counting = hi.mosaic_waiting, threading.Event(), threading.Event()

    def mosaic_waiting(root, home):
        counting.set()
        gate.wait(30)
        return real(root, home)
    monkeypatch.setattr(hi, "mosaic_waiting", mosaic_waiting)
    home, docs = v020_home(tmp_path, prefs={"history": MAIN_OFF})
    monkeypatch.setenv("MOSAIC_HOME", str(home))
    api = Api()
    t0 = time.monotonic()
    api.app_info()
    assert time.monotonic() - t0 < 1 and counting.wait(10)
    threading.Timer(0.5, gate.set).start()   # (the count ends while mosaic waits to close)
    assert api.close_history() is True
    api._history_starting.join(10)
    assert not api._history_starting.is_alive() and not api._history.importing["running"]
    assert not (home / "history").exists() and not api._history.notices()   # (nothing begun, no notice)
    monkeypatch.setattr(hi, "mosaic_waiting", real)
    later = Api()
    start(later)
    try:
        assert wait(lambda: later._history.importing["done"]) and later._history.importing["report"]["checkpoints"] == 7
    finally:
        later.close_history()


def test_a_figure_opened_and_saved_while_they_come_in_waits_for_nothing_and_loses_nothing(tmp_path, monkeypatch):
    import threading
    gate = threading.Event()
    seen = slow_import(monkeypatch, gate=gate, each=0)
    t0 = time.monotonic()
    api, home, docs = started(tmp_path, monkeypatch)
    assert time.monotonic() - t0 < 5   # (the start doesn't wait for the import)
    a = str(docs / "Figure A.mff")
    try:
        assert wait(lambda: len(seen) >= 2)   # (the import part way through Figure A's copies)
        assert api._history.importing["running"]
        t0 = time.monotonic()
        opened = api.open_document(a)
        d = opened["doc"]
        d["pages"][0]["items"].append(model.text_item("saved during the import", 10, 90))
        got = api.save_document(d, a)
        assert time.monotonic() - t0 < 5   # (opening and saving don't wait for it)
        gate.set()
        assert wait(lambda: api._history.importing["done"])
        ident = got["document_id"]
        [brought] = [k for k, p in api._history.importing["report"]["paths"].items() if p == a]
        assert ident == brought   # (it took up the history coming in: Store.claim_for_import)
        kinds = [e["kind"] for e in entries(api, ident)]
        assert kinds[:2] == ["save", "save"] and kinds[2:] == ["editing", "editing", "save", "save", "save", "save"]
        saved = json.loads(api._history.files(ident, entries(api, ident)[0]["id"])["document.json"])
        assert any(it.get("text") == "saved during the import" or "saved during the import" in json.dumps(it)
                   for it in saved["pages"][0]["items"])
    finally:
        gate.set()
        api.close_history()


def test_a_big_old_store_is_brought_in_without_holding_anything_up(tmp_path, monkeypatch):
    """A synthetic store much bigger than the fixture (300 figures x 6 copies, 1,800 in all, made
    from 0.2.0's copies): the start returns at once, the import counts its way through (the status
    bar's notice after 4 s), and a second start has nothing left to bring in."""
    home, docs = v020_home(tmp_path)
    src = next(home.glob("versions/*/20261102-090000.mff"))
    with zipfile.ZipFile(src) as z:
        members = [(m, z.read(m)) for m in z.infolist()]
        comment = z.comment
    for f in range(300):
        folder = home / "versions" / f"big{f:04d}"
        folder.mkdir()
        (folder / "info.json").write_text(json.dumps({"path": str(docs / f"Big {f}.mff")}))
        for k in range(6):   # (each copy a little different, as each save was)
            dest = folder / f"20261001-{k:02d}0000.mff"
            with zipfile.ZipFile(dest, "w", zipfile.ZIP_DEFLATED) as out:
                out.comment = comment
                for m, data in members:
                    if m.filename == docfile.DOC_NAME:
                        d = json.loads(data)
                        d["meta"]["title"] = f"Big {f} v{k}"
                        data = json.dumps(d).encode()
                    out.writestr(m.filename, data)
            t = 1790000000 + f * 3600 + k * 60
            os.utime(dest, (t, t))
    import mosaic._labapp.historyservice as hs
    monkeypatch.setattr(hs, "IMPORT_NOTICE_AFTER", 0.5)
    monkeypatch.setenv("MOSAIC_HOME", str(tmp_path / "warm"))   # (a first start in this process reads the journals: 0.6 s)
    start(Api())
    monkeypatch.setenv("MOSAIC_HOME", str(home))
    t0 = time.monotonic()
    api = Api()
    api.app_info()
    assert time.monotonic() - t0 < 1   # (the start doesn't wait: counting and bringing them in are in the background)
    api._history_starting.join(20)
    try:
        assert wait(lambda: api._history.importing["total"] >= 1800, 30)   # (counted in the background too)
        assert wait(lambda: api._history.importing["done"], 300)
        took = time.monotonic() - t0
        st = api.history("import", {})
        assert st["count"] == st["total"] and api._history.importing["report"]["checkpoints"] >= 1800
        assert took < 0.5 or any(n["kind"] == "import" and n["total"] >= 1800 for n in api.history("notices", {}))
        print(f"1,800 copies brought in in {took:.1f} s")
    finally:
        api.close_history()
    again = Api()
    start(again)
    try:
        assert again._history.waiting() == 0 and not again._history.importing["running"]
    finally:
        again.close_history()


@pytest.mark.parametrize("when", ["before", "after"])
def test_a_figure_renamed_in_the_finder_before_its_first_save_with_history_keeps_what_was_brought_in(api, tmp_path, when):
    """A figure saved before History (no id in its file) renamed outside mosaic, before the import
    (its file gone from where its earlier versions say) or after it, then saved: it takes up the
    history brought in for it rather than starting an empty one."""
    home, docs = v020_home(tmp_path)
    a, renamed = str(docs / "Figure A.mff"), str(docs / "Figure A final.mff")
    if when == "before":
        os.rename(a, renamed)
    start(api)
    assert wait(lambda: api._history.importing["done"])
    [ident] = [d for d, p in api._history.importing["report"]["paths"].items() if p == a]
    if when == "after":
        os.rename(a, renamed)
    assert api.history_status(None, renamed) == "adopt"
    got = api.save_document(docfile.load(renamed), renamed)["document_id"]
    assert got == ident and len(entries(api, ident)) == 7   # (the 6 brought in, the file as it was: the save the same)
    assert figurehistory.same(api._history.store.record(ident)["path"], renamed)
    b = str(docs / "Figure B.mff")   # (another figure isn't taken for it)
    assert api.save_document(docfile.load(b), b)["document_id"] != ident


def test_copies_an_older_mosaic_kept_since_come_in_at_the_next_start_on_or_off(tmp_path, monkeypatch):
    # (mosaic 0.2.0 run again for a while, say on a laptop sharing the settings folder: its copies
    # are brought in at the next start of this one, History on or off)
    api, home, docs = started(tmp_path, monkeypatch, prefs={"history": MAIN_OFF})
    b = str(docs / "Figure B.mff")
    try:
        assert wait(lambda: api._history.importing["done"])
        n = len(entries(api, api.history_adopted(b)))
    finally:
        api.close_history()
    folder = home / "versions" / kept.file_key(b)
    [old] = folder.glob("*.mff")
    shutil.copy2(old, folder / "20261205-100000.mff")
    t = time.time() - 86400
    os.utime(folder / "20261205-100000.mff", (t, t))
    later = Api()
    assert later._history_service().waiting() == 1
    start(later)
    try:
        assert wait(lambda: later._history.importing["done"])
        assert later._history.importing["report"]["checkpoints"] == 1 and later._history.waiting() == 0
        assert len(entries(later, later.history_adopted(b))) == n + 1 and not later._history.enabled()
    finally:
        later.close_history()


def test_nothing_kept_before_history_is_ever_removed_and_a_file_changed_outside_is_kept(api, tmp_path, docs):
    """Deleting a recovery copy leaves the copies kept while editing it before History; nothing
    there is tidied away, however old. A figure's file changed outside mosaic is kept before
    mosaic saves over it, History on or off (in History; one that isn't a figure any more,
    beside it)."""
    home, _ = v020_home(tmp_path)
    for p in (home / "autosave" / "history" / "w2").glob("*.mff"):
        t = time.time() - 30 * 86400
        os.utime(p, (t, t))
    start(api)
    assert wait(lambda: api._history.importing["done"])
    before = kept_tree(home)
    left = api.delete_autosaves([str(home / "autosave" / "w2.mff")])
    assert "w2" not in [c["key"] for c in left] and not (home / "autosave" / "w2.mff").exists()
    for on in (True, False):
        api.history("set_settings", {"changes": {"enabled": on}})
        path = str(docs / f"fig-{on}.mff")
        api.save_document(figure(boxes=1), path)
        theirs = figure("as the other program left it", boxes=3)
        docfile.save(theirs, path)   # (another program wrote it)
        t = time.time() + 5
        os.utime(path, (t, t))
        got = api.save_document(figure(boxes=2), path)
        assert got.get("outside") and got["document_id"] and "outside_copy" not in got
        [e] = [e for e in entries(api, got["document_id"]) if e["named"]]
        assert e["note"].startswith("Its file as changed outside mosaic")
        assert len(json.loads(api._history.files(got["document_id"], e["id"])["document.json"])["pages"][0]["items"]) == 3
        # Not a figure any more: copied beside it, as it is
        with open(path, "wb") as fh:
            fh.write(b"not a figure any more")
        t = time.time() + 10
        os.utime(path, (t, t))
        got = api.save_document(figure(boxes=2), path)
        assert got.get("outside") and os.path.basename(got["outside_copy"]).startswith(f"fig-{on} (changed outside mosaic ")
        with open(got["outside_copy"], "rb") as fh:
            assert fh.read() == b"not a figure any more"
    after = kept_tree(home)
    assert after == before   # (nothing removed, changed or added there)


def test_hidden_windows_and_someone_new_get_no_notice(tmp_path, monkeypatch):
    monkeypatch.setenv("MOSAIC_HOME", str(tmp_path / "fresh"))
    new = Api()
    start(new)
    try:
        assert new.history("notices", {}) == [] and new.prefs_get()["history"]["told_default"] is True
    finally:
        new.close_history()
    home, _ = v020_home(tmp_path / "smoke", prefs={})
    monkeypatch.setenv("MOSAIC_HOME", str(home))
    smoke = Api()
    smoke.hidden_windows = True   # (the smoke test's: windows never shown)
    start(smoke)
    try:
        assert wait(lambda: smoke._history.importing["done"]) and smoke.history("notices", {}) == []
    finally:
        smoke.close_history()
