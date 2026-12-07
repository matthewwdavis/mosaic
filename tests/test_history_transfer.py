"""History in mosaic, what goes beyond this computer and back: restoring a figure brought in from
before History (the `normalise` hook), Export with History and opening one, and backups to GitHub
(historybackup.py, against labapp's stand-in GitHub). Every test in a settings folder of its own."""
import json
import os
import time
import zipfile

import pytest

pytest.importorskip("dulwich")

from mosaic import docfile, model
from mosaic.app import figurehistory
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


def entries(api, ident):
    return api.history("list", {"doc": ident})["entries"]


def file_doc(path):
    with zipfile.ZipFile(path) as z:
        return json.loads(z.read(docfile.DOC_NAME))


# Restoring a figure brought in from before History ------------------------------------------------

def test_normalise_is_the_save_of_a_figure_as_its_file_had_it(tmp_path):
    d = figure(boxes=1)
    d["assets"]["unused"] = {"name": "x", "variants": {"png": {"sha256": "a" * 64}}}
    path = str(tmp_path / "f.mff")
    docfile.save(d, path, prune=False)
    with zipfile.ZipFile(path) as z:
        raw = {"document.json": z.read("document.json"), "assets/" + "a" * 64 + ".png": b"x"}
    got = figurehistory.normalise(raw)
    back = json.loads(got["document.json"])
    assert "modified" not in back["meta"] and "saved_by" not in back["meta"] and "unused" not in back["assets"]
    assert list(got) == ["document.json"]
    assert figurehistory.normalise(got) is got   # (nothing more to change: the very same files)
    old = json.loads(raw["document.json"])
    old["figassemble"] = old.pop("mosaic")
    assert json.loads(figurehistory.normalise({"document.json": json.dumps(old).encode()})["document.json"])["mosaic"] == model.FORMAT_VERSION


def test_restoring_a_figure_brought_in_from_before_history_makes_no_second_checkpoint(on, docs):
    api = on
    path = str(docs / "fig.mff")
    ident = api.save_document(figure(boxes=2), path)["document_id"]
    # (as historyimport brings in an earlier version: the file's document.json as it was, dates and all)
    old = figure(boxes=1)
    old_path = str(docs / "old.mff")
    docfile.save(old, old_path)
    with zipfile.ZipFile(old_path) as z:
        raw = {"document.json": z.read("document.json")}
    svc = api._history_service()
    e = svc.store.checkpoint(ident, raw, kind="save", t=time.time() - 3600, info={"imported": "mosaic versions"})
    before = len(entries(api, ident))
    got = api.history("restore", {"doc": ident, "id": e["id"]})
    doc = api.history_load(ident, got["id"], path)["doc"]
    figurehistory.set_id(doc, ident)
    api.save_document(doc, path)
    after = entries(api, ident)
    assert len(after) == before + 1 and after[0]["kind"] == "restore"   # the restore only: no "Saved" above it


# Export with History, and opening one -----------------------------------------------------------

def other_computer(tmp_path, monkeypatch, on=True):
    """A second mosaic with a settings folder of its own (another computer)."""
    monkeypatch.setenv("MOSAIC_HOME", str(tmp_path / "home2"))
    b = Api()
    if on:
        b.history("set_settings", {"changes": {"enabled": True}})
        wait(lambda: b._history.importing["done"])
    return b


def test_export_with_history_carries_every_draft_and_name_and_opens_on_another_computer(on, docs, tmp_path, monkeypatch):
    api = on
    path = str(docs / "fig.mff")
    ident = api.save_document(figure(boxes=1), path)["document_id"]
    d = figure(boxes=2)
    figurehistory.set_id(d, ident)
    api.save_document(d, path)
    first = entries(api, ident)[-1]["id"]
    api.history("name", {"doc": ident, "id": first, "note": "Sent to the journal"})
    api.history("new_version", {"doc": ident, "name": "Talk", "from": first, "switch": False})
    dest = str(tmp_path / "out" / "fig with history.mff")
    os.makedirs(os.path.dirname(dest))
    got = api.history_export(path, dest)
    assert got["path"] == dest and os.path.isfile(dest) and got["bytes"] > 0
    with zipfile.ZipFile(dest) as z:
        assert "history.bundle" in z.namelist() and "held" not in z.read("document.json").decode()
    assert file_doc(dest)["meta"]["document_id"] == ident
    # Another computer opens it: its whole History comes in, once
    api._history.close()
    b = other_computer(tmp_path, monkeypatch)
    opened = b.open_document(dest)
    assert opened["history"] is True
    took = b.history_import_file(dest)
    assert took["status"] == "new" and took["doc"] == ident and took["latest"] is None
    there = b.history("list", {"doc": ident})
    assert len(there["entries"]) == 2 and any(e.get("note") == "Sent to the journal" for e in there["entries"])
    assert len(there["versions"]) == 2 and "Talk" in [v["name"] for v in there["versions"]]
    assert b.history_import_file(dest)["status"] == "unchanged"
    # Saved there, the file no longer carries it (a fresh file), and its id stays
    b.save_document(file_doc(dest), dest)
    with zipfile.ZipFile(dest) as z:
        assert "history.bundle" not in z.namelist()
    assert figurehistory.id_at(dest) == ident
    b._history.close()


def test_opening_an_export_with_history_off_writes_nothing_until_turned_on(on, docs, tmp_path, monkeypatch):
    api = on
    path = str(docs / "fig.mff")
    api.save_document(figure(boxes=1), path)
    dest = str(tmp_path / "fig with history.mff")
    api.history_export(path, dest)
    api._history.close()
    b = other_computer(tmp_path, monkeypatch, on=False)
    assert b.history_import_file(dest) == {"status": "off", "doc": None}
    from mosaic.app import figurehistory as fh
    assert not os.path.exists(fh.root())
    b.history("set_settings", {"changes": {"enabled": True}})
    wait(lambda: b._history.importing["done"])
    assert b.history_import_file(dest)["status"] == "new"
    b._history.close()


def test_export_with_history_refuses_a_figure_without_one_and_its_own_file(api, on, docs):
    path = str(docs / "fig.mff")
    on.save_document(figure(), path)
    with pytest.raises(ValueError, match="another name"):
        on.history_export(path, path)
    plain = str(docs / "plain.mff")
    docfile.save(figure(), plain)
    with pytest.raises(ValueError, match="no history yet"):
        on.history_export(plain, str(docs / "x.mff"))
    assert on.history_import_file(plain) is None


def test_a_kept_copy_of_an_export_leaves_its_history_out(on, docs, tmp_path):
    from mosaic.app import kept
    api = on
    path = str(docs / "fig.mff")
    api.save_document(figure(boxes=1), path)
    dest = str(tmp_path / "fig with history.mff")
    api.history_export(path, dest)
    copy = str(tmp_path / "kept.mff")
    kept._slim(dest, copy)
    with zipfile.ZipFile(copy) as z:
        assert "history.bundle" not in z.namelist() and "document.json" in z.namelist()
