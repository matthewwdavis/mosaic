"""History in mosaic (app/figurehistory.py and the Api around it; the shared engine and service have
their own tests in labapp): the figure's id, checkpoints on saving and while editing, Save As and
copies made outside mosaic, renames, the old kept copies stopping while History is on, the panel's
calls and the one-time offer. Every test in a settings folder of its own (MOSAIC_HOME)."""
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
    api.history("set_settings", {"changes": {"enabled": True}})
    wait(lambda: api._history.importing["done"])
    return api


@pytest.fixture
def docs(tmp_path):
    d = tmp_path / "docs"
    d.mkdir()
    return d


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


def test_with_history_off_a_figure_saves_as_before(api, docs):
    path = str(docs / "fig.mff")
    d = figure("one")
    got = api.save_document(d, path)
    assert "document_id" not in got and figurehistory.id_at(path) is None   # no id added
    api.save_document(figure("two"), path)
    assert len(kept.listing(path)["versions"]) == 1                          # earlier versions kept as before
    d = figure("three")
    figurehistory.set_id(d, "given")
    api.save_document(d, path)
    assert figurehistory.id_at(path) == "given"                              # an id it has stays
    api.autosave(figure("edit"), "doc-off1", path)
    assert api.recovery_history("doc-off1")                                  # and so does the editing history
    assert not os.path.exists(figurehistory.root())                         # History wrote nothing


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


def test_history_status_says_where_a_figure_stands(api, docs):
    path = str(docs / "fig.mff")
    assert api.history_status(None, path) == "off"
    api.save_document(figure("one"), path)
    api.save_document(figure("two"), path)
    api.history("set_settings", {"changes": {"enabled": True}})
    assert wait(lambda: api._history.importing["done"])
    assert api.history_status(None, path) == "adopt"                 # (earlier versions brought in, not taken up)
    assert api.history_status(None, str(docs / "other.mff")) == "none"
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

def test_turning_history_on_brings_in_earlier_versions_which_the_file_then_takes_up(api, docs):
    path = str(docs / "fig.mff")
    for k in range(3):
        api.save_document(figure(str(k), boxes=k), path)
        t = time.time() - 3600 + k * 60
        os.utime(path, (t, t))
    assert len(kept.listing(path)["versions"]) == 2
    assert api.history_offer() == {"offer": True, "copies": 2}
    api.history("set_settings", {"changes": {"enabled": True}})
    assert wait(lambda: api._history.importing["done"])
    assert api._history.importing["report"]["checkpoints"] == 2
    assert api.history_offer()["offer"] is False    # (History set now: never offered)
    d = docfile.load(path)
    assert figurehistory.doc_id(d) is None
    ident = api.save_document(d, path)["document_id"]
    assert [e["kind"] for e in entries(api, ident)] == ["save", "save", "save"]   # the two brought in, then this save


def test_save_as_of_a_figure_saved_before_history_carries_what_was_brought_in(api, docs):
    # (main_figures_v7 saved as main_figures_v8 the first time after turning History on: v8's
    # history starts with v7's earlier versions, and v7 still takes up its own when next saved)
    path, new = str(docs / "v7.mff"), str(docs / "v8.mff")
    for k in range(3):
        api.save_document(figure(str(k), boxes=k), path)
        t = time.time() - 3600 + k * 60
        os.utime(path, (t, t))
    api.history("set_settings", {"changes": {"enabled": True}})
    assert wait(lambda: api._history.importing["done"])
    brought = api._history.importing["report"]["paths"]
    [old] = brought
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


def test_the_offer_is_made_once_and_not_without_earlier_copies(api, docs):
    assert api.history_offer() == {"offer": False, "copies": 0}
    path = str(docs / "fig.mff")
    api.save_document(figure("one"), path)
    api.save_document(figure("two"), path)
    assert api.history_offer()["offer"] is True
    api.history_offer(seen=True)
    assert api.history_offer()["offer"] is False


# The panel's calls -------------------------------------------------------------------------------

def test_opening_the_panel_while_history_is_off_writes_nothing(api):
    assert api.history("list", {"doc": None})["enabled"] is False
    assert api.history("room", {})["bytes"] == 0
    assert api.history("settings", {})["rules"]["enabled"] is False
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


def test_an_import_mosaic_stopped_during_goes_on_at_the_next_start(api, docs, monkeypatch):
    path = str(docs / "fig.mff")
    api.save_document(figure("one"), path)
    api.save_document(figure("two"), path)
    api.prefs_set({"history": {"enabled": True}})   # (switched on, then mosaic quit before the import finished)
    later = Api()
    later.app_info()
    assert wait(lambda: later._history.importing["done"])
    assert later._history.importing["report"]["checkpoints"] == 1
    later._history.close()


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


def test_a_figure_renamed_before_taking_up_its_imported_history_still_finds_it(api, docs):
    path = str(docs / "fig.mff")
    for k in range(3):
        api.save_document(figure(str(k)), path)
        t = time.time() - 3600 + k * 60
        os.utime(path, (t, t))
    api.history("set_settings", {"changes": {"enabled": True}})
    assert wait(lambda: api._history.importing["done"])
    [old] = api._history.importing["report"]["paths"]
    new = api.rename_document(path, "renamed")["path"]
    assert api.history_status(None, new) == "adopt"
    assert api.save_document(docfile.load(new), new)["document_id"] == old
    # Off: a renamed figure's history follows too (so turning History on later finds it)
    api.history("set_settings", {"changes": {"enabled": False}})
    newer = api.rename_document(new, "again")["path"]
    assert figurehistory.same(api._history.store.record(old)["path"], newer)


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


# Phase 7 (Matthew, 2026-12-09): while History is on it's the one way; the copies mosaic kept
# before it are brought in whenever found, read until then, and never removed ---------------------

V020 = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "v020_kept")


def v020_home(tmp_path):
    """What mosaic 0.2.0 kept (tests/data/v020_kept, made by its own code: make_v020_kept.py),
    copied into this test's settings folder, and its figure files copied into v020docs/, the paths
    inside pointing at them (and each file's versions folder named for where it is now, as mosaic
    names them). Copies, never links."""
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


def test_mosaic_0_2_0s_kept_copies_come_in_whole_and_stay_where_they_were(api, tmp_path):
    home, docs = v020_home(tmp_path)
    a = str(docs / "Figure A.mff")
    before = kept_tree(home)
    assert api.history_offer() == {"offer": True, "copies": 9} and api.kept_waiting() == 0   # (off: nothing waits)
    api.history("set_settings", {"changes": {"enabled": True}})
    assert wait(lambda: api._history.importing["done"])
    rep = api._history.importing["report"]
    assert rep["documents"] == 2 and rep["checkpoints"] == 7 and rep["unsaved_left"] == 2 and not rep["skipped"]
    assert rep["missing_figures"] == 0 and api.kept_waiting() == 0
    assert kept_tree(home) == before   # (read only: nothing there changed or removed)
    [ident] = [d for d, p in rep["paths"].items() if p == a]
    es = entries(api, ident)
    assert [e["kind"] for e in es] == ["editing", "editing", "save", "save", "save", "save"]
    pic = next(k for k in before if k.startswith("kept-assets/"))
    assert api._history.store.read(ident, es[-1]["id"], "assets/" + os.path.basename(pic)) == before[pic]
    # (still read the old way too: Browse Versions, while anything waits)
    listed = api.kept_copies(a)
    assert len(listed["versions"]) == 4 and api.read_kept(listed["versions"][-1]["path"])["doc"]["pages"]
    assert api.history_status(None, a) == "adopt"
    assert api.save_document(docfile.load(a), a)["document_id"] == ident and len(entries(api, ident)) == 7


@pytest.mark.parametrize("when", ["before", "after"])
def test_a_figure_renamed_in_the_finder_before_its_first_save_with_history_keeps_what_was_brought_in(api, tmp_path, when):
    """A figure saved before History (no id in its file) renamed outside mosaic, before History was
    turned on (its file gone from where its earlier versions say) or after the import, then saved:
    it takes up the history brought in for it rather than starting an empty one."""
    home, docs = v020_home(tmp_path)
    a, renamed = str(docs / "Figure A.mff"), str(docs / "Figure A final.mff")
    if when == "before":
        os.rename(a, renamed)
    api.history("set_settings", {"changes": {"enabled": True}})
    assert wait(lambda: api._history.importing["done"])
    [ident] = [d for d, p in api._history.importing["report"]["paths"].items() if p == a]
    if when == "after":
        os.rename(a, renamed)
    assert api.history_status(None, renamed) == "adopt"
    got = api.save_document(docfile.load(renamed), renamed)["document_id"]
    assert got == ident and len(entries(api, ident)) == 7
    assert figurehistory.same(api._history.store.record(ident)["path"], renamed)
    b = str(docs / "Figure B.mff")   # (another figure isn't taken for it)
    assert api.save_document(docfile.load(b), b)["document_id"] != ident


def test_copies_kept_while_history_was_off_come_in_at_the_next_start(api, tmp_path):
    home, docs = v020_home(tmp_path)
    b = str(docs / "Figure B.mff")
    api.history("set_settings", {"changes": {"enabled": True}})
    assert wait(lambda: api._history.importing["done"])
    # Off for a while: mosaic keeps earlier versions the old way again
    api.history("set_settings", {"changes": {"enabled": False}})
    d = docfile.load(b)
    d["pages"][0]["items"].append(model.text_item("while off", 10, 40))
    api.save_document(d, b)
    assert len(kept.listing(b)["versions"]) == 2
    # On again, the setting changed with mosaic quit (another window): brought in at the next start
    api.prefs_set({"history": {**api.prefs_get()["history"], "enabled": True}})
    assert api.kept_waiting() == 1
    later = Api()
    later.app_info()
    assert wait(lambda: later._history.importing["done"])
    assert later._history.importing["report"]["checkpoints"] == 1 and later.kept_waiting() == 0
    later._history.close()


def test_with_history_on_nothing_kept_before_it_is_removed(on, tmp_path, docs):
    """Deleting a recovery copy keeps the copies kept while editing it before History; a file changed
    outside mosaic that History can't take is kept as an earlier version without tidying anything
    away (before: copies older than 14 days, and past the last 10, went)."""
    api = on
    home, _ = v020_home(tmp_path)
    for p in (home / "autosave" / "history" / "w2").glob("*.mff"):
        t = time.time() - 30 * 86400
        os.utime(p, (t, t))
    api.history("set_settings", {"changes": {"enabled": False}})   # (and on again: brought in)
    api.history("set_settings", {"changes": {"enabled": True}})
    assert wait(lambda: api._history.importing["done"])
    before = kept_tree(home)
    left = api.delete_autosaves([str(home / "autosave" / "w2.mff")])
    assert "w2" not in [c["key"] for c in left] and not (home / "autosave" / "w2.mff").exists()
    path = str(docs / "fig.mff")
    api.save_document(figure(boxes=1), path)
    with open(path, "wb") as fh:
        fh.write(b"not a figure any more")   # (another program wrote it)
    t = time.time() + 5
    os.utime(path, (t, t))
    got = api.save_document(figure(boxes=2), path)
    assert got.get("outside")
    after = kept_tree(home)
    assert all(after.get(k) == v for k, v in before.items())   # (nothing removed or changed)
    assert [k for k in after if k not in before and k.startswith("versions/")]   # (the outside version kept)
