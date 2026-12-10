"""AI agents (Preferences ▸ AI agents, on by default since 8 Dec 2026; labapp's agentchat.py and
agents/cli), mosaic's side: the switch (a person's own off kept, an old settings file read once), the one call, agents stopped with their window or when it's turned off,
and a figure's file changed on disk by something else kept before mosaic saves over it. The agent
programs are stand-ins (tests/data/fake_agent.py, a copy of labapp's): no network, no real agent,
nobody's usage spent."""
import json
import os
import subprocess
import sys
import threading
import time
import zipfile

import pytest

from mosaic import docfile, model
from mosaic._labapp import agentchat
from mosaic.app import api as api_mod, kept
from mosaic.app.api import Api

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
FAKE = os.path.join(HERE, "data", "fake_agent.py")
posix_only = pytest.mark.skipif(os.name == "nt", reason="the stand-ins are scripts with a #! line")


def fake(folder, name):
    """A copy of the stand-in, as a program called name (a copy, never a link)."""
    path = os.path.join(folder, name)
    with open(FAKE, encoding="utf-8") as src, open(path, "w", encoding="utf-8") as dst:
        dst.write(f"#!{sys.executable}\n" + src.read())
    os.chmod(path, 0o755)
    return path


def alive(pid):
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    try:   # (a zombie child of this test's process counts as gone)
        return os.waitpid(pid, os.WNOHANG) == (0, 0)
    except ChildProcessError:
        return True


@pytest.fixture
def home(tmp_path, monkeypatch):
    """Settings of this test's own (never the session's, nor anyone's real ones)."""
    h = tmp_path / "home"
    h.mkdir()
    monkeypatch.setenv("MOSAIC_HOME", str(h))
    return h


@pytest.fixture
def on(home, tmp_path, monkeypatch):
    """AI agents on, with the stand-ins only: a custom agent chosen, and Claude Code's path pointed
    at a stand-in too, so nothing real is ever found or run."""
    bins = tmp_path / "bin"
    bins.mkdir()
    work = tmp_path / "Figures"
    work.mkdir()
    monkeypatch.setenv("FAKE_AGENT_LOG", str(tmp_path / "runs.jsonl"))
    monkeypatch.setenv("FAKE_AGENT_PIDS", str(tmp_path / "pids"))
    monkeypatch.delenv("FAKE_AGENT_MODE", raising=False)
    api = Api()
    api._agentchat_gate = agentchat.Gate(api.prefs_get, api.prefs_set, app="mosaic", folder=str(home), search=False, shell=False)
    api.prefs_set({"agents": True, "agentChatAgent": "custom",
                   "agentChatCustom": {"name": "Echo", "command": fake(str(bins), "myagent")},
                   "agentChatPaths": {"claude": fake(str(bins), "claude")}})
    yield {"api": api, "work": str(work), "tmp": tmp_path}
    api.stop_agents()


def wait(api, cid, timeout=20.0):
    events, after, deadline = [], 0, time.time() + timeout
    while time.time() < deadline:
        p = api.agentchat("progress", {"conversation": cid, "after": after})
        events += p.get("events", [])
        after = p.get("seq", after)
        if p.get("state") == "idle" and not p.get("more") and events and events[-1]["kind"] == "done":
            return events
        time.sleep(0.05)
    raise AssertionError(f"not done after {timeout} s: {events}")


def pids(tmp):
    for _ in range(200):
        if os.path.exists(tmp / "pids") and open(tmp / "pids").read().strip():
            return list(map(int, open(tmp / "pids").read().split()))
        time.sleep(0.05)
    raise AssertionError("the stand-in never started")


def gone(*pids_):
    for pid in pids_:
        for _ in range(100):
            if not alive(pid):
                break
            time.sleep(0.05)
        assert not alive(pid), pid


# On by default; off, exactly as before -------------------------------------------------------------

def _run(home, code):
    # (MOSAIC_SELFTEST: no agent program looked for, so nothing real is found)
    return subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, cwd=ROOT, check=True,
                          env={**os.environ, "MOSAIC_HOME": str(home), "MOSAIC_SELFTEST": "1"}).stdout.splitlines()


def test_on_by_default_and_nothing_of_the_agents_imported_until_asked(home):
    code = ("import sys, json; from mosaic.app.api import Api; import mosaic.app.server, mosaic.app.window; a = Api(); "
            "p = a.prefs_get(); print(json.dumps([p['agents'], p['agentsChosen']])); "
            "print(json.dumps(sorted(m for m in sys.modules if '.agents' in m))); "
            "st = a.agentchat('state', {'wait': False}); print(json.dumps([st.get('on'), st.get('level'), st.get('app')])); a.stop_agents()")
    out = _run(home, code)
    assert json.loads(out[0]) == [True, False]
    assert json.loads(out[1]) == []   # (labapp.agents imported only by the page's first look)
    on, level, app = json.loads(out[2])
    assert on is True and level == "ask" and app == "mosaic"
    # and the settings file holds none of it (only real choices are written)
    Api().prefs_set({"units": "mm"})
    stored = json.load(open(home / "prefs.json"))
    assert not any(k.startswith("agent") for k in stored)


def test_off_by_choice_answers_only_that_and_imports_nothing(home):
    Api().prefs_set({"agents": False})
    stored = json.load(open(home / "prefs.json"))
    assert stored["agents"] is False and stored["agentsChosen"] is True   # (the person's own off, kept)
    code = ("import sys, json; from mosaic.app.api import Api; import mosaic.app.server, mosaic.app.window; a = Api(); "
            "print(json.dumps([a.prefs_get()['agents'], a.agentchat('state'), a.agentchat('state', {'wait': False}), "
            "a.agentchat('send', {'text': 'hi'}), a.agentchat('detect', {})])); a.stop_agents(); "
            "print(json.dumps(sorted(m for m in sys.modules if '.agents' in m)))")
    out = _run(home, code)
    off, state, look, send, detect = json.loads(out[0])
    assert off is False
    assert state == {"on": False} and look == {"on": False}
    assert send["on"] is False and "AI agents are off" in send["error"]
    assert detect["on"] is False
    assert json.loads(out[1]) == []   # (labapp.agents never imported)
    # on again: a choice too, and nothing of it left in the file (on is the default). (Turning it on
    # starts a look for the programs: the stand-ins' kind, so nothing on this computer is run)
    a = Api()
    a._agentchat_gate = agentchat.Gate(a.prefs_get, a.prefs_set, app="mosaic", folder=str(home), search=False, shell=False)
    a.prefs_set({"agents": True})
    stored = json.load(open(home / "prefs.json"))
    assert "agents" not in stored and stored["agentsChosen"] is True
    assert Api().prefs_get()["agents"] is True


def test_a_settings_file_from_before_is_read_once(home):
    """Before version 3 off was the default and never written, so a file without "agents" is read
    as off: kept off only if the tab was used (one of its settings changed, its activity list);
    else on. Written down then, so the tab used later doesn't change it."""
    def old(stored):
        with open(home / "prefs.json", "w", encoding="utf-8") as fh:
            json.dump({"prefs_version": 2, **stored}, fh)
    old({"units": "pt"})   # (never touched: on; and a version-2 choice of points kept)
    p = Api().prefs_get()
    assert p["agents"] is True and p["agentsChosen"] is False and p["units"] == "pt"
    os.makedirs(home / "agents", exist_ok=True)
    open(home / "agents" / "activity.jsonl", "w").close()
    assert Api().prefs_get()["agents"] is True   # (used from now on: still on)
    old({})   # (turned on, used and off again: off, a choice from now on)
    p = Api().prefs_get()
    assert p["agents"] is False and p["agentsChosen"] is True
    assert json.load(open(home / "prefs.json"))["agentsChosen"] is True
    old({"agents": True, "agentChatLevel": "look"})   # (on when it was off by default: on)
    assert Api().prefs_get()["agents"] is True


def test_turning_it_on_in_a_test_leaves_no_look_running(home):
    """(1 of 2) Turned on, the programs are looked for in a thread of its own, which reads the settings
    of whatever MOSAIC_HOME is set when it gets there: one still running when its test ended read
    the next test's old settings file and wrote its own reading of it over the newer one (CI run
    48357234808). This one takes half a second, so it would outlive the test unless waited for."""
    def prefs_get():
        if threading.current_thread().name == "agentchat-detect":
            time.sleep(0.5)
        return {"agents": True}
    gate = agentchat.Gate(prefs_get, lambda p: p, app="mosaic", folder=str(home), search=False, shell=False)
    assert gate.start()


def test_no_look_is_left_from_the_test_before():
    """(2 of 2) Runs after the one above: its look was waited for at its end (conftest.py)."""
    assert not [t for t in threading.enumerate() if t.name == "agentchat-detect"]


def test_the_defaults_are_the_backbones():
    for k, v in agentchat.PREFS.items():
        assert api_mod.PREFS_DEFAULTS[k] == v
    assert api_mod.PREFS_DEFAULTS["agents"] is True and api_mod.PREFS_DEFAULTS["agentsChosen"] is False


def test_the_page_loads_none_of_it_while_off():
    # main.js imports agents.js (and agents.js labapp's agentchat.js) only from followAgents, and
    # index.html links neither stylesheet: off, the page loads none of the tab
    ui = os.path.join(ROOT, "mosaic", "ui")
    html = open(os.path.join(ui, "index.html"), encoding="utf-8").read()
    assert "agentchat" not in html and "agents.css" not in html
    for name in os.listdir(os.path.join(ui, "js")):
        if name == "agents.js":
            continue
        text = open(os.path.join(ui, "js", name), encoding="utf-8").read()
        assert "agentchat.js" not in text, name
        assert 'from "./agents.js"' not in text, name   # (only import("./agents.js"), while on)
    main = open(os.path.join(ui, "js", "main.js"), encoding="utf-8").read()
    assert main.count('import("./agents.js")') == 1 and "if (on === agentsWanted) return;" in main


# On --------------------------------------------------------------------------------------------------

@posix_only
def test_on_a_message_gets_its_reply_in_the_figures_folder(on):
    api = on["api"]
    st = api.agentchat("state")
    assert st["on"] is True and st["app"] == "mosaic" and st["agent"] == "custom"
    got = api.agentchat("send", {"text": "hello figure", "context": {"app": "mosaic", "path": os.path.join(on["work"], "fig.mff"),
                                                                    "folder": on["work"], "selection": ""}})
    assert "error" not in got, got
    events = wait(api, got["conversation"])
    assert any(e["kind"] == "start" and e["cwd"] == on["work"] for e in events)
    assert "HELLO" in "".join(e.get("text", "") for e in events if e["kind"] == "text")
    run = [json.loads(x) for x in open(on["tmp"] / "runs.jsonl")][-1]
    assert run["cwd"] == os.path.realpath(on["work"]) or run["cwd"] == on["work"]
    assert "In mosaic, the open document is" in run["stdin"]
    # (the activity list says a message was sent, never what it said)
    acts = api.agentchat("activity", {"limit": 10})["entries"]
    assert acts and "hello" not in json.dumps(acts).lower()


@posix_only
def test_the_selected_objects_reach_the_agent_under_their_own_heading(on):
    api = on["api"]
    got = api.agentchat("send", {"text": "what is selected", "context": {
        "app": "mosaic", "path": os.path.join(on["work"], "fig.mff"), "folder": on["work"],
        "selectionHeading": "The selected objects", "selection": "On page 1: Plot a; Label b"}})
    assert "error" not in got, got
    wait(api, got["conversation"])
    said = [json.loads(x) for x in open(on["tmp"] / "runs.jsonl")][-1]["stdin"]
    assert "The selected objects:\n<<<\nOn page 1: Plot a; Label b\n>>>" in said
    assert "selected text" not in said


def test_an_unsaved_figure_is_asked_to_be_saved_first(on):
    # (no file, so no folder: the agent would otherwise work in the home folder; nothing is run)
    api = on["api"]
    for ctx in ({}, {"app": "mosaic", "path": "", "folder": "", "selection": ""}):
        got = api.agentchat("send", {"text": "hello", "context": ctx})
        assert got.get("error", "").startswith("Save the figure first") and "conversation" not in got
    got = api.agentchat("send", {"text": "hello"})
    assert got["error"].startswith("Save the figure first")
    assert not os.path.exists(on["tmp"] / "runs.jsonl")


def test_the_page_says_save_first_and_names_the_selected_objects():
    text = open(os.path.join(ROOT, "mosaic", "ui", "js", "agents.js"), encoding="utf-8").read()
    assert "blocked: agentBlocked" in text and 'return store.path ? "" : SAVE_FIRST;' in text
    assert 'selectionHeading: "The selected objects"' in text


@posix_only
def test_turning_it_off_stops_what_runs(on, monkeypatch):
    monkeypatch.setenv("FAKE_AGENT_MODE", "slow")
    api = on["api"]
    got = api.agentchat("send", {"text": "take your time", "context": {"folder": on["work"]}})
    assert "error" not in got, got
    leader, child = pids(on["tmp"])
    api.prefs_set({"agents": False})
    gone(leader, child)
    assert api.agentchat("state") == {"on": False}


@posix_only
def test_a_window_closing_stops_its_agents(on, monkeypatch):
    monkeypatch.setenv("FAKE_AGENT_MODE", "slow")
    api = on["api"]
    api._windows["7"] = object()
    api._caller.win = "7"
    try:
        got = api.agentchat("send", {"text": "take your time", "context": {"folder": on["work"]}})
    finally:
        api._caller.win = None
    assert api._agent_talks == {"7": {got["conversation"]}}
    leader, child = pids(on["tmp"])
    api._remove_window("7")
    gone(leader, child)
    assert "7" not in api._agent_talks


@posix_only
def test_quitting_stops_every_agent(on, monkeypatch):
    monkeypatch.setenv("FAKE_AGENT_MODE", "slow")
    api = on["api"]
    got = api.agentchat("send", {"text": "take your time", "context": {"folder": on["work"]}})
    assert "error" not in got, got
    leader, child = pids(on["tmp"])
    api.stop_agents()
    gone(leader, child)


def test_quit_and_ctrl_c_stop_the_agents():
    text = open(os.path.join(ROOT, "mosaic", "app", "window.py"), encoding="utf-8").read()
    leaving = text[text.index("def leaving():"):text.index("api.updater.stop()")]
    assert "api.stop_agents()" in leaving
    assert "except KeyboardInterrupt:\n            api.stop_agents()" in text


# A figure's file changed on disk by something else (an AI agent, another program) ------------------------

def _doc(title):
    d = model.new_document(title)
    return d


def _kept_outside(api, ident):
    """The titles of the versions kept of a figure's file as something else changed it (named
    checkpoints in its History, on or off: api._keep_outside), newest first."""
    out = []
    for e in api.history("list", {"doc": ident})["entries"]:
        if e["named"] and (e["note"] or "").startswith("Its file as changed outside mosaic"):
            out.append(json.loads(api._history.files(ident, e["id"])["document.json"])["meta"]["title"])
    return out


@pytest.mark.parametrize("on", [True, False])
def test_a_file_changed_outside_is_kept_before_mosaic_saves_over_it(home, tmp_path, on):
    api = Api()
    api.history("set_settings", {"changes": {"enabled": on}})   # (History on, the default, or off)
    path = str(tmp_path / "fig.mff")
    api.save_document(_doc("Mine"), path)
    api.save_document(_doc("Mine, saved again"), path)
    assert api.document_changed(path) == {"changed": False, "stamp": api_mod._stamp(path)}
    mine = os.stat(path).st_mtime_ns
    docfile.save(_doc("The agent's"), path)   # (written by something else)
    # Its date: later than mosaic's save, by the file system's own clock (os.utime with no time), never
    # ahead of it. Linux dates files by a coarse clock running a few ms behind time.time_ns(), so a date
    # of time.time_ns() + 5 ms could still be ahead when mosaic saves next
    deadline = time.monotonic() + 10
    while os.stat(path).st_mtime_ns <= mine and time.monotonic() < deadline:
        time.sleep(0.002)
        os.utime(path)
    assert api.document_changed(path)["changed"] is True
    # AutoSave's own save keeps a checkpoint only every few minutes: this one is kept anyway, History on or off
    doc = _doc("Mine, autosaved")
    got = api.save_document(doc, path, auto=True)
    assert got["outside"] is True and got["document_id"]
    assert _kept_outside(api, got["document_id"]) == ["The agent's"]
    assert api.document_changed(path)["changed"] is False   # (mosaic wrote it last now)
    doc["meta"]["document_id"] = got["document_id"]
    doc["meta"]["title"] = "Mine, autosaved again"
    assert "outside" not in api.save_document(doc, path, auto=True)
    assert _kept_outside(api, got["document_id"]) == ["The agent's"]   # (nothing else kept that way)
    api.close_history()


def test_with_history_on_it_is_a_named_checkpoint(home, tmp_path):
    api = Api()
    api.history("set_settings", {"changes": {"enabled": True}})
    path = str(tmp_path / "fig.mff")
    doc = _doc("Mine")
    got = api.save_document(doc, path)
    ident = got["document_id"]
    doc.setdefault("meta", {})["document_id"] = ident
    agents = _doc("The agent's")
    agents["meta"]["document_id"] = ident
    docfile.save(agents, path)
    os.utime(path, ns=(time.time_ns(), time.time_ns() + 5_000_000))
    assert api.save_document(doc, path)["outside"] is True
    entries = api.history("list", {"doc": ident})
    text = json.dumps(entries)
    assert "changed outside mosaic" in text


def test_opening_a_file_takes_it_as_it_is(home, tmp_path):
    api = Api()
    path = str(tmp_path / "fig.mff")
    docfile.save(_doc("One"), path)
    assert api.document_changed(path)["changed"] is False   # (never read or written by mosaic: nothing to say)
    api.open_document(path)
    assert api.document_changed(path)["changed"] is False
    docfile.save(_doc("Two"), path)
    os.utime(path, ns=(time.time_ns(), time.time_ns() + 5_000_000))
    assert api.document_changed(path)["changed"] is True
    assert api.open_document(path)["doc"]["meta"]["title"] == "Two"   # (the file's version, taken in the editor)
    assert api.document_changed(path)["changed"] is False


def test_only_a_files_date_changing_is_no_change(home, tmp_path):
    api = Api()
    path = str(tmp_path / "fig.mff")
    api.save_document(_doc("Mine"), path)
    os.utime(path, (time.time() - 3600, time.time() - 3600))   # (a backup or a sync touching it)
    assert api.document_changed(path)["changed"] is False
    assert "outside" not in api.save_document(_doc("Mine"), path)


def test_a_file_history_cant_take_is_copied_beside_it(home, tmp_path):
    """The file changed outside is no figure any more (an agent wrote something else there): History
    can't checkpoint it, so it is copied beside it, as it is, instead of being saved over unkept
    (until 9 Dec 2026 it went in File ▸ Browse Versions, retired since)."""
    api = Api()
    path = str(tmp_path / "fig.mff")
    doc = _doc("Mine")
    doc.setdefault("meta", {})["document_id"] = api.save_document(doc, path)["document_id"]
    with open(path, "w", encoding="utf-8") as fh:
        fh.write("not a figure any more")
    os.utime(path, ns=(time.time_ns(), time.time_ns() + 5_000_000))
    got = api.save_document(doc, path)
    assert got["outside"] is True and os.path.dirname(got["outside_copy"]) == str(tmp_path)
    assert os.path.basename(got["outside_copy"]).startswith("fig (changed outside mosaic ") and got["outside_copy"].endswith(".mff")
    with open(got["outside_copy"], encoding="utf-8") as fh:
        assert fh.read() == "not a figure any more"
    assert not os.path.exists(kept.versions_root())
    api.close_history()
