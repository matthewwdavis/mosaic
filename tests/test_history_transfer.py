"""History in mosaic, what goes beyond this computer and back: restoring a figure brought in from
before History (the `normalise` hook), Export with History and opening one, and backups to GitHub
(labapp's githubaccount.py and historybackup.py, against its stand-in GitHub). Every test in a settings folder of its own."""
import json
import os
import re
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
    """A second mosaic with a settings folder of its own (another computer); on=False: History
    turned off there by the person (it's on by default)."""
    monkeypatch.setenv("MOSAIC_HOME", str(tmp_path / "home2"))
    b = Api()
    b.history("set_settings", {"changes": {"enabled": on}})
    if on:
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


def test_an_exports_file_kept_as_it_was_leaves_its_history_out(on, docs, tmp_path):
    # (what History keeps of a file as it is, before a first save over it or when it was changed
    # outside mosaic: figurehistory.file_files; until 9 Dec 2026 mosaic's kept copies, kept.py)
    from mosaic.app import figurehistory
    api = on
    path = str(docs / "fig.mff")
    api.save_document(figure(boxes=1), path)
    dest = str(tmp_path / "fig with history.mff")
    api.history_export(path, dest)
    with zipfile.ZipFile(dest) as z:
        assert "history.bundle" in z.namelist()
    files = figurehistory.file_files(dest)
    assert "document.json" in files and all(k == "document.json" or k.startswith("assets/") for k in files)


# Backups to GitHub (labapp's githubaccount.py + historybackup.py, against its stand-in GitHub) -----

@pytest.fixture
def github(tmp_path, monkeypatch):
    from mosaic._labapp.fakegithub import FakeGitHubSync
    gh = FakeGitHubSync(str(tmp_path / "github"), signin_login="alice", interval=0.02, pending=1).start()
    monkeypatch.setenv("MOSAIC_GITHUB_API", gh.api)
    monkeypatch.setenv("MOSAIC_GITHUB_WEB", gh.web)
    monkeypatch.setenv("MOSAIC_BACKUP_CLIENT_ID", gh.client_id)   # (a GitHub app to sign in with)
    monkeypatch.setenv("MOSAIC_KEYSTORE", "file")
    gh.install("alice")
    yield gh
    gh.stop()


def signed_in(api):
    """Signed in through Settings ▸ History's Sign In to GitHub… (the stand-in's code flow)."""
    st = api.history_backup("sign_in", {})
    assert st["state"] == "waiting" and st["signin"]["user_code"]
    assert wait(lambda: api.history_backup("status", {})["state"] != "waiting")
    st = api.history_backup("check", {"force": True})
    assert st["state"] == "signed_in" and st["login"] == "alice", st
    return api


def backed_up_figure(api, docs, title="Fig 1"):
    path = str(docs / f"{title}.mff")
    ident = api.save_document(figure(title, boxes=1), path)["document_id"]
    api.history("set_settings", {"changes": {"backup": True, "backup_when": "manual"}})
    return path, ident


def test_until_a_backup_app_is_set_up_nothing_is_offered_or_sent(on, docs, github, tmp_path, monkeypatch):
    """No GitHub app in githubapp.json (nor MOSAIC_BACKUP_CLIENT_ID): no sign-in, backups stay inert."""
    from mosaic._labapp import githubaccount
    (tmp_path / "githubapp.json").write_text('{"client_id": ""}')
    monkeypatch.setattr(githubaccount, "CONFIG", str(tmp_path / "githubapp.json"))
    monkeypatch.delenv("MOSAIC_BACKUP_CLIENT_ID")
    path, ident = backed_up_figure(on, docs)
    assert not on.backups.ready()
    assert on.history("settings")["backup_available"] is False
    assert on.history("list", {"doc": ident})["backup"]["available"] is False
    st = on.history_backup("status", {})
    assert st["state"] == "not_set_up" and not st["signed_in"]
    assert "a private backup on GitHub isn't set up in this copy of mosaic yet" in st["text"]
    with pytest.raises(ValueError):
        on.history_backup("sign_in", {})
    assert on.backups.target(ident) is None
    with pytest.raises(ValueError, match="isn't set up"):
        on.history_backups()
    with pytest.raises(Exception, match="Sign in to GitHub first"):   # (Back Up Now: said, nothing sent)
        on._history_service().back_up(ident, wait=True)
    assert github.repos() == []
    # (a client ID turns it on: then a sign-in of its own, not the updates' one)
    monkeypatch.setenv("MOSAIC_BACKUP_CLIENT_ID", github.client_id)
    assert on.history_backup("status", {})["state"] == "signed_out"
    signed_in(on)
    assert on.backups.ready() and on.history("settings")["backup_available"] is True


def test_with_no_github_sign_in_backups_arent_offered_and_nothing_is_sent(on, docs, github):
    path, ident = backed_up_figure(on, docs)
    st = on.history_backup("status", {})
    assert st["state"] == "signed_out" and "Sign in to GitHub" in st["text"]
    assert on.history("settings")["backup_available"] is False
    assert on.history("list", {"doc": ident})["backup"]["available"] is False
    assert on.backups.target(ident) is None
    with pytest.raises(Exception, match="Sign in to GitHub first"):   # (Back Up Now: said, nothing sent)
        on._history_service().back_up(ident, wait=True)
    assert github.repos() == []


def test_the_backup_sign_in_is_kept_apart_from_the_updates_one(on, github, tmp_path):
    signed_in(on)
    on._backups = None   # (mosaic started again: the sign-in is still there)
    assert on.history_backup("status", {})["login"] == "alice"
    assert on.updater.status().get("signed_in") in (None, False, "")   # (updates: not signed in by it)
    st = on.history_backup("sign_out", {})
    assert st["state"] == "signed_out" and not on.backups.ready()


def test_a_backup_goes_to_an_empty_private_backup_of_its_own(on, docs, github):
    api = signed_in(on)
    path, ident = backed_up_figure(api, docs)
    assert api.history("settings")["backup_available"] is True
    got = api._history_service().back_up(ident, wait=True)
    assert got and not got.get("error") and got["sent"] >= 2
    name = f"mosaic-fig-1-{ident[:8]}"
    assert github.repos() == [("alice", name)] and github.meta("alice", name)["private"] is True
    assert "backed up by mosaic" in github.meta("alice", name)["description"]
    assert github.head("alice", name) is not None                                # the Main draft's line
    assert api.backups.place(ident)["name"] == name
    b = api.history("list", {"doc": ident})["backup"]
    assert b["available"] and b["last_ok"] and not b.get("last_error")
    # The same again: nothing new sent; a new checkpoint: sent to the same backup
    assert api._history_service().back_up(ident, wait=True)["unchanged"]
    d = figure("Fig 1", boxes=2)
    figurehistory.set_id(d, ident)
    api.save_document(d, path)
    assert not api._history_service().back_up(ident, wait=True)["unchanged"]
    assert github.repos() == [("alice", name)]


def test_a_backup_saved_before_still_goes_to_the_same_place(on, docs, github):
    """Settings' "history_backups" from before the shared sign-in ({owner, name, main}, no id)."""
    api = signed_in(on)
    path, ident = backed_up_figure(api, docs)
    api._history_service().back_up(ident, wait=True)
    name = f"mosaic-fig-1-{ident[:8]}"
    prefs = api.prefs_get()
    prefs["history_backups"] = {ident: {"owner": "alice", "name": name, "main": True}}
    api.prefs_set(prefs)
    d = figure("Fig 1", boxes=2)
    figurehistory.set_id(d, ident)
    api.save_document(d, path)
    got = api._history_service().back_up(ident, wait=True)
    assert got and not got.get("error") and not got.get("unchanged"), got
    assert github.repos() == [("alice", name)] and api.backups.place(ident)["name"] == name


def test_a_backup_deleted_on_github_is_made_again_and_filled(on, docs, github):
    api = signed_in(on)
    path, ident = backed_up_figure(api, docs)
    api._history_service().back_up(ident, wait=True)
    name = api.backups.place(ident)["name"]
    assert github.delete_repository("alice", name)                          # (deleted on GitHub)
    d = figure("Fig 1", boxes=3)
    figurehistory.set_id(d, ident)
    api.save_document(d, path)
    got = api._history_service().back_up(ident, wait=True)
    assert got and not got.get("error") and github.exists("alice", name) and github.head("alice", name)


def test_a_backup_renamed_on_github_is_followed(on, docs, github):
    api = signed_in(on)
    path, ident = backed_up_figure(api, docs)
    api._history_service().back_up(ident, wait=True)
    name = api.backups.place(ident)["name"]
    github.rename("alice", name, "my-figure-history")                       # (renamed on GitHub)
    d = figure("Fig 1", boxes=3)
    figurehistory.set_id(d, ident)
    api.save_document(d, path)
    got = api._history_service().back_up(ident, wait=True)
    assert got and not got.get("error"), got
    assert api.backups.place(ident)["name"] == "my-figure-history"
    assert github.repos() == [("alice", "my-figure-history")]


def test_backup_failures_are_said_plainly_and_quietly(on, docs, github):
    api = signed_in(on)
    path, ident = backed_up_figure(api, docs)
    github.offline = True                                                       # (no connection)
    got = api._history_service().back_up(ident, wait=True)
    assert got and got.get("error")
    assert api.history("list", {"doc": ident})["backup"]["last_error"]
    github.offline = False
    # (the app installed without leave to make new backups: said, in GitHub's own names, nothing made)
    github.install("alice", permissions={"contents": "write", "metadata": "read"})
    st = api.history_backup("check", {"force": True})
    assert st["state"] == "missing_permission" and "isn't allowed to make new private backups" in st["text"]
    got = api._history_service().back_up(ident, wait=True)
    assert "make new private backups" in got["error"]
    assert github.repos() == []
    for text in (st["text"], got["error"]):
        assert not re.search(r"repositor|\bgit\b|\bpush", re.sub(r"“[^”]*”", "", text), re.I), text


def test_restore_from_backup_on_another_computer_goes_on_with_that_history(on, docs, github, tmp_path, monkeypatch):
    api = signed_in(on)
    path, ident = backed_up_figure(api, docs)
    api._history_service().back_up(ident, wait=True)
    api._history.close()
    b = signed_in(other_computer(tmp_path, monkeypatch))
    listed = b.history_backups()
    assert [x["name"] for x in listed] == [f"mosaic-fig-1-{ident[:8]}"] and listed[0]["updated"]
    got = b.history_restore_backup(listed[0]["url"])
    assert got["doc"] == ident and got["status"] == "new" and got["latest"]
    there = str(tmp_path / "there" / "Fig 1.mff")
    os.makedirs(os.path.dirname(there))
    saved = b.history_backup_open(ident, got["latest"]["id"], there)
    assert saved["document_id"] == ident and figurehistory.id_at(there) == ident
    assert len(b.history("list", {"doc": ident})["entries"]) == 1   # (the save is that checkpoint: none more)
    assert b.backups.place(ident)["name"] == f"mosaic-fig-1-{ident[:8]}"   # (its next backups go back there)
    d = figure("Fig 1", boxes=4)
    figurehistory.set_id(d, ident)
    b.save_document(d, there)
    assert len(b.history("list", {"doc": ident})["entries"]) == 2
    b._history.close()


def test_restore_from_backup_needs_history_on_and_a_backups_address(on, tmp_path, monkeypatch):
    on.history("set_settings", {"changes": {"enabled": False}})
    with pytest.raises(Exception, match="History is off"):
        on.history_restore_backup("alice/mosaic-x-12345678")
    with pytest.raises(ValueError, match="isn't a backup's address"):
        on.history_restore_backup("not an address")
