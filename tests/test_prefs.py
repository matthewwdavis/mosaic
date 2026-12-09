"""Settings: saved and read from several requests at once without one undoing another."""
import threading

from mosaic.app.api import Api


def test_settings_hold_with_requests_at_once():
    # The editor saves settings on several threads at once (a remembered tab while a toggle
    # saves); a read in the middle of a write used to see an empty file and hand back the
    # defaults, undoing the toggle
    api = Api()
    wrong = []

    def saver(n):
        for i in range(30):
            got = api.prefs_set({f"test_setting_{n}": i})
            if got.get(f"test_setting_{n}") != i:
                wrong.append((n, i, got.get(f"test_setting_{n}")))

    def reader():
        for _ in range(150):
            if api.prefs_get().get("units") is None:
                wrong.append("a read came back without the defaults")

    threads = [threading.Thread(target=saver, args=(n,)) for n in range(4)] + [threading.Thread(target=reader) for _ in range(2)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert wrong == []
    final = api.prefs_get()
    assert all(final[f"test_setting_{n}"] == 29 for n in range(4))


def test_a_retired_setting_in_an_old_file_is_dropped_and_the_rest_kept(tmp_path, monkeypatch):
    # spacing_gap (Arrange ▸ Spacing's one remembered gap, 19-25 Nov 2026) is used by nothing now: a
    # settings file that has it still loads, with the person's other choices, and loses it
    import json
    from mosaic.app import api as api_mod
    monkeypatch.setenv("MOSAIC_HOME", str(tmp_path))
    for version in (api_mod.PREFS_VERSION, 2):
        (tmp_path / "prefs.json").write_text(json.dumps(
            {"spacing_gap": 7.2, "theme": "dark", "units": "mm", "agents": True, "prefs_version": version}))
        api = Api()
        prefs = api.prefs_get()
        assert "spacing_gap" not in prefs
        assert prefs["theme"] == "dark" and prefs["units"] == "mm"
        stored = json.loads((tmp_path / "prefs.json").read_text())
        assert "spacing_gap" not in stored and stored["theme"] == "dark" and stored["units"] == "mm"
        # Saving another setting doesn't bring it back, and one sent by an editor page from before is
        # left out of the file too
        api.prefs_set({"spacing_gap": 3.0, "snap": False})
        stored = json.loads((tmp_path / "prefs.json").read_text())
        assert "spacing_gap" not in stored and stored["snap"] is False and stored["theme"] == "dark"
