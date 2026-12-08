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


# Backups to GitHub (against labapp's stand-in GitHub) -------------------------------------------------

@pytest.fixture
def github(tmp_path, monkeypatch):
    from mosaic._labapp.fakegithub import FakeGitHubSync
    gh = FakeGitHubSync(str(tmp_path / "github"), users={"tok-alice": "alice"}).start()
    monkeypatch.setenv("MOSAIC_UPDATE_API", gh.api)
    monkeypatch.setenv("MOSAIC_UPDATE_WEB", gh.web)
    monkeypatch.setenv("MOSAIC_BACKUP_CLIENT_ID", "Iv-stand-in")   # (a backup app, as data/backup.json will hold)
    yield gh
    gh.stop()


def signed_in(api, monkeypatch, token="tok-alice", login="alice"):
    from mosaic.app.historybackup import Backups
    monkeypatch.setattr(Backups, "token", lambda self, refresh=False: token)
    monkeypatch.setattr(Backups, "login", lambda self: login)
    return api


def backed_up_figure(api, docs, title="Fig 1"):
    path = str(docs / f"{title}.mff")
    ident = api.save_document(figure(title, boxes=1), path)["document_id"]
    api.history("set_settings", {"changes": {"backup": True, "backup_when": "manual"}})
    return path, ident


def test_until_a_backup_app_is_set_up_nothing_is_offered_or_sent_even_signed_in(on, docs, github, monkeypatch):
    """No client ID in data/backup.json: signed in for updates or not, backups stay inert."""
    from mosaic.app import historybackup

    class Updater:   # (signed in to GitHub for updates)
        fake = None

        def _token(self, refresh=False):
            return "tok-alice"

        def status(self):
            return {"signed_in": "alice", "configured": True}
    monkeypatch.delenv("MOSAIC_BACKUP_CLIENT_ID")
    monkeypatch.setattr(historybackup, "DATA", str(docs / "no-backup.json"))
    on._backups = historybackup.Backups(lambda: Updater(), on.prefs_get, on.prefs_set)
    path, ident = backed_up_figure(on, docs)
    assert not on.backups.set_up() and on.backups.token() is None and not on.backups.signed_in()
    assert on.history("settings")["backup_available"] is False
    assert on.history("list", {"doc": ident})["backup"]["available"] is False
    acct = on.history_backup_account()
    assert acct["set_up"] is False and acct["login"] is None and "isn't set up" in acct["not_set_up"]
    assert on.backups.target(ident) is None and on.history_backups() == []
    assert on._history_service().back_up(ident, wait=True) is None
    assert github.repos() == []
    # (the file's client ID turns it on)
    (docs / "backup.json").write_text('{"client_id": "Iv-test"}')
    monkeypatch.setattr(historybackup, "DATA", str(docs / "backup.json"))
    assert on.backups.set_up() and on.backups.signed_in() and on.history_backup_account()["login"] == "alice"


def test_with_no_github_sign_in_backups_arent_offered_and_nothing_is_sent(on, docs, github, monkeypatch):
    from mosaic.app.historybackup import Backups
    monkeypatch.setattr(Backups, "token", lambda self, refresh=False: None)
    monkeypatch.setattr(Backups, "login", lambda self: None)
    path, ident = backed_up_figure(on, docs)
    assert on.history("settings")["backup_available"] is False
    assert on.history("list", {"doc": ident})["backup"]["available"] is False
    assert on.backups.target(ident) is None
    assert on._history_service().back_up(ident, wait=True) is None
    assert github.repos() == []


def test_a_backup_goes_to_an_empty_private_repository_of_its_own(on, docs, github, monkeypatch):
    api = signed_in(on, monkeypatch)
    path, ident = backed_up_figure(api, docs)
    assert api.history("settings")["backup_available"] is True
    got = api._history_service().back_up(ident, wait=True)
    assert got and not got.get("error") and got["sent"] >= 2
    name = f"mosaic-fig-1-{ident[:8]}"
    assert github.repos() == [("alice", name)] and github.meta("alice", name)["private"] is True
    assert github.head("alice", name) is not None                                # the Main draft's line
    assert api.backups.place(ident)["name"] == name
    b = api.history("list", {"doc": ident})["backup"]
    assert b["available"] and b["last_ok"] and not b.get("last_error")
    # The same again: nothing new sent; a new checkpoint: sent to the same repository
    assert api._history_service().back_up(ident, wait=True)["unchanged"]
    d = figure("Fig 1", boxes=2)
    figurehistory.set_id(d, ident)
    api.save_document(d, path)
    assert not api._history_service().back_up(ident, wait=True)["unchanged"]
    assert github.repos() == [("alice", name)]


def test_a_repository_deleted_on_github_is_made_again_and_filled(on, docs, github, monkeypatch):
    import shutil
    api = signed_in(on, monkeypatch)
    path, ident = backed_up_figure(api, docs)
    api._history_service().back_up(ident, wait=True)
    name = api.backups.place(ident)["name"]
    shutil.rmtree(github._repo_dir("alice", name))                          # (deleted on GitHub)
    github._metas.pop(("alice", name), None)
    d = figure("Fig 1", boxes=3)
    figurehistory.set_id(d, ident)
    api.save_document(d, path)
    got = api._history_service().back_up(ident, wait=True)
    assert got and not got.get("error") and github.exists("alice", name) and github.head("alice", name)


def test_a_renamed_repository_is_followed(on, monkeypatch):
    from mosaic.app import historybackup
    api = signed_in(on, monkeypatch)
    api.backups._remember("abc12345", {"owner": "alice", "name": "mosaic-old-abc12345", "main": True})
    seen = []

    def fake(method, url, token, body=None, timeout=30):
        seen.append((method, url))
        return 200, url.replace("mosaic-old", "mosaic-new"), {"name": "mosaic-new-abc12345", "owner": {"login": "alice"},
                                                              "default_branch": "main"}
    monkeypatch.setattr(historybackup, "request", fake)
    got = api.backups.target("abc12345")
    assert got["url"].endswith("/alice/mosaic-new-abc12345.git") and got["token"] == "tok-alice"
    assert api.backups.place("abc12345")["name"] == "mosaic-new-abc12345"


def test_backup_failures_are_said_plainly_and_quietly(on, docs, github, monkeypatch):
    from mosaic.app import historybackup
    api = signed_in(on, monkeypatch, token="tok-unknown")                     # (GitHub doesn't take the sign-in)
    path, ident = backed_up_figure(api, docs)
    got = api._history_service().back_up(ident, wait=True)
    assert "sign in again" in got["error"]
    assert "sign in again" in api.history("list", {"doc": ident})["backup"]["last_error"]
    signed_in(on, monkeypatch)
    github.offline = True                                                       # (no connection)
    got = api._history_service().back_up(ident, wait=True)
    assert "No connection" in got["error"]
    github.offline = False

    def refused(method, url, token, body=None, timeout=30):                      # (the app may not make repositories)
        if method == "POST":
            return 403, url, {"message": "Resource not accessible by integration"}
        return 404, url, {"message": "Not Found"}
    monkeypatch.setattr(historybackup, "request", refused)
    api.backups.forget(ident)
    got = api._history_service().back_up(ident, wait=True)
    assert "isn't allowed to make the figure's backup on GitHub" in got["error"]
    assert github.repos() == []


def test_restore_from_backup_on_another_computer_goes_on_with_that_history(on, docs, github, tmp_path, monkeypatch):
    api = signed_in(on, monkeypatch)
    path, ident = backed_up_figure(api, docs)
    api._history_service().back_up(ident, wait=True)
    api._history.close()
    b = signed_in(other_computer(tmp_path, monkeypatch), monkeypatch)
    listed = b.history_backups()
    assert [x["name"] for x in listed] == [f"mosaic-fig-1-{ident[:8]}"]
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
