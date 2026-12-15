"""Crash recovery (a window's recovery copy of its unsaved work, api.py), and reading the copies
mosaic kept before History (mosaic/app/kept.py, read only since 9 Dec 2026: History on by default
keeps the figure's saves instead, tests/test_history.py)."""
import json
import os
import shutil
import time

import pytest

from mosaic import docfile, model
from mosaic.app import closing, kept
from mosaic.app.api import Api


@pytest.fixture
def api(tmp_path, monkeypatch):
    monkeypatch.setenv("MOSAIC_HOME", str(tmp_path / "home"))
    a = Api()
    yield a
    a.close_history()   # (History, on by default, finishes its work after a save)


@pytest.fixture
def docs(tmp_path):
    d = tmp_path / "docs"
    d.mkdir()
    return d


def doc(title="Figure"):
    return model.new_document(title)


def aged(path, seconds_ago):
    """Make a file look saved some time ago."""
    t = time.time() - seconds_ago
    os.utime(path, (t, t))


def test_nothing_is_kept_the_old_way_any_more_history_on_or_off(api, docs):
    """Since 9 Dec 2026 (History on by default) mosaic keeps no earlier versions (versions/) and no
    copies while editing (autosave/history/): History keeps each save and a checkpoint every few
    minutes while editing (tests/test_history.py), and with History off nothing new is kept."""
    path = str(docs / "fig.mff")
    for on in (True, False):
        api.history("set_settings", {"changes": {"enabled": on}})
        api.save_document(doc("one"), path)
        aged(path, 120)
        api.save_document(doc("two"), path)
        api.save_document(doc("three"), path, auto=True)
        api.autosave(doc("edit 1"), "doc-abc1", path)
        api.autosave(doc("edit 2"), "doc-abc2", None)
    assert not os.path.exists(kept.versions_root()) and not os.path.exists(kept.history_root())
    assert not os.path.exists(kept.store_root())
    assert api.recovery_history("doc-abc1") == [] and api.recovery_history("doc-abc2") == []


def test_a_recovery_copy_says_which_figure_it_is_of(api, docs):
    """Crash recovery (api.autosave, autosaved: not the old keeping) works as before."""
    path = str(docs / "fig.mff")
    api.save_document(doc("saved"), path)
    api.autosave(doc("edit 1"), "doc-abc1", path)
    listed = next(s for s in api.autosaved() if s["key"] == "doc-abc1")
    assert listed["doc_path"] == path and listed["title"] == "fig.mff" and listed["objects"] == 0
    assert api.read_kept(listed["path"])["doc"]["meta"]["title"] == "edit 1"


def test_saving_lets_the_recovery_copy_go_and_deleting_it_leaves_what_was_kept_before(api, tmp_path):
    api.autosave(doc("unsaved"), "doc-k1", None)
    api.autosave(doc("unsaved"), "doc-k2", None)
    home = os.path.join(os.environ["MOSAIC_HOME"], "autosave")
    api.discard_autosave("doc-k1")
    assert not os.path.exists(os.path.join(home, "doc-k1.mff")) and not os.path.exists(os.path.join(home, "doc-k1.json"))
    # (copies kept while editing it before 9 Dec 2026: read by the Recover dialog, never removed)
    old = os.path.join(kept.history_root(), "doc-k2")
    os.makedirs(old)
    shutil.copy2(os.path.join(home, "doc-k2.mff"), os.path.join(old, "20261101-120000.mff"))
    assert [c["path"] for c in api.recovery_history("doc-k2")] == [os.path.join(old, "20261101-120000.mff")]
    api._unlock_autosave("doc-k2")   # (as if from an earlier session)
    api.delete_autosaves([os.path.join(home, "doc-k2.mff")])
    assert not os.path.exists(os.path.join(home, "doc-k2.mff")) and not os.path.exists(os.path.join(home, "doc-k2.json"))
    assert len(api.recovery_history("doc-k2")) == 1 and os.path.isfile(os.path.join(old, "20261101-120000.mff"))


def test_only_mosaics_own_copies_are_read_back(api, docs):
    path = str(docs / "fig.mosaic")
    docfile.save(doc(), path)
    with pytest.raises(ValueError):
        api.read_kept(path)
    with pytest.raises(ValueError):
        api.read_kept(os.path.join(os.environ["MOSAIC_HOME"], "autosave", "..", "..", "docs", "fig.mosaic"))


def test_closing_a_figure_with_autosave_on_saves_without_asking(api, monkeypatch):
    class Window:
        confirm_close = True
    w = Window()
    api._windows["1"] = w
    api._caller = type("Caller", (), {"win": "1"})()
    api.doc_state("/tmp/fig.mosaic", True, "fig", autosave=True)
    asked, answered = [], []
    monkeypatch.setattr(closing.shared, "_show", lambda *a: asked.append(a))
    monkeypatch.setattr(closing.shared, "answer", lambda window, choice, then: answered.append(choice))
    closing.ask(api, w, lambda ok: None)
    assert answered == ["save"] and asked == []
    api.doc_state(None, True, "Untitled", autosave=True)   # (never saved: it asks, as before)
    closing.ask(api, w, lambda ok: None)
    assert len(asked) == 1


def test_recovery_notes_are_json(api):
    api.autosave(doc(), "doc-j1", "/somewhere/fig.mosaic")
    with open(os.path.join(os.environ["MOSAIC_HOME"], "autosave", "doc-j1.json"), encoding="utf-8") as fh:
        assert json.load(fh) == {"path": "/somewhere/fig.mosaic"}


V020 = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "v020_kept", "home")


def test_copies_kept_before_history_read_back_whole(api, tmp_path, monkeypatch):
    """The slim copies mosaic 0.2.0 kept (its own code made tests/data/v020_kept: the layout in the
    copy, the placed files once in kept-assets/) read back as figures, even with the cache emptied,
    and are read where they are, never changed."""
    home = os.environ["MOSAIC_HOME"]
    shutil.copytree(V020, home, dirs_exist_ok=True)   # (copies, never links)
    [folder] = [f for f in os.listdir(kept.versions_root()) if len(os.listdir(os.path.join(kept.versions_root(), f))) > 2]
    copies = kept._copies(os.path.join(kept.versions_root(), folder))
    full = [c for c in copies if kept._bytes(c[0]) > os.path.getsize(c[0])]
    assert len(copies) == 4 and full   # (slim copies, listed at their figures' size)
    before = {c[0]: open(c[0], "rb").read() for c in copies}
    from mosaic import assets
    monkeypatch.setattr(assets, "_cache", assets.AssetCache(str(tmp_path / "empty-cache")))
    back = api.read_kept(full[0][0])["doc"]
    var = next(iter(next(iter(back["assets"].values()))["variants"].items()))
    assert assets.get_cache().has(var[1]["sha256"], var[0])
    assert all(open(p, "rb").read() == b for p, b in before.items())
    # The Recover dialog's Earlier copies…: those kept while editing a window's figure
    assert len(api.recovery_history("w1")) == 2 and api.recovery_history("../w1") == []


def test_a_copy_kept_whole_before_still_reads_back(api, docs):
    path = str(docs / "fig.mff")
    docfile.save(doc("whole"), path)
    folder = os.path.join(kept.versions_root(), kept.file_key(path))
    os.makedirs(folder)
    shutil.copy2(path, os.path.join(folder, "20261101-120000.mosaic"))   # as mosaic kept them before (whole, .mosaic)
    [c] = kept._copies(folder)
    assert kept.is_kept(c[0]) and api.read_kept(c[0])["doc"]["meta"]["title"] == "whole"


def test_unused_previews_leave_the_cache_after_a_month(api, tmp_path):
    from mosaic.assets import get_cache
    cache = get_cache()
    old, new = cache.derived("aa" + "0" * 30, ".png"), cache.derived("bb" + "0" * 30, ".png")
    for p in (old, new):
        with open(p, "wb") as fh:
            fh.write(b"x" * 100)
    aged(old, 31 * 86400)
    sha, original = cache.put_bytes(b"a placed file", "png")
    aged(original, 400 * 86400)
    assert cache.prune_derived() == 100
    assert not os.path.exists(old) and os.path.exists(new) and os.path.exists(original)   # placed files are never touched
