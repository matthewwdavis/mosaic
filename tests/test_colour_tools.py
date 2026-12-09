"""The colour menus' Recent row (kept in the settings, shared by every figure) and the eyedropper's
colour from the page (drawn as the export draws it)."""
import json
import threading

from mosaic import model
from mosaic.app import api as api_mod
from mosaic.app.api import Api, RECENT_COLOURS, add_recent_colour


def rect(x, y, w, h, fill=None, stroke=None, opacity=1.0):
    return {"id": model.new_id("it"), "type": "shape", "geom": "rect", "frame": [x, y, w, h], "rot": 0,
            "flip_h": False, "flip_v": False,
            "fill": {"color": fill, "opacity": opacity} if fill else None,
            "stroke": {"color": stroke, "width": 4, "dash": "solid", "cap": "flat", "join": "miter", "opacity": 1}
            if stroke else None}


def test_recent_newest_first_once_each_and_ten_at_most():
    got = []
    for c in ["#111111", "#222222", "#111111"]:
        got = add_recent_colour(got, c)
    assert got == ["#111111", "#222222"]   # (used again: first, not twice)
    assert add_recent_colour(got, "#ABCDEF")[0] == "#abcdef"   # (lower case, as the editor writes colours)
    for i in range(15):
        got = add_recent_colour(got, f"#0000{i:02x}")
    assert len(got) == RECENT_COLOURS == 10
    assert got[0] == "#00000e" and got[-1] == "#000005"
    # Not colours: left out, the list as it was
    assert add_recent_colour(["#111111"], "red") == ["#111111"]
    assert add_recent_colour(["#111111", "nonsense", None], "") == ["#111111"]


def test_recent_kept_in_the_settings_between_launches(tmp_path, monkeypatch):
    monkeypatch.setenv("MOSAIC_HOME", str(tmp_path))
    first = Api()
    assert first.prefs_get()["recent_colours"] == []
    first.recent_colour("#e69f00")
    first.recent_colour("#56B4E9")
    assert first.recent_colour("#e69f00") == ["#e69f00", "#56b4e9"]
    # A new launch (a new Api reading the file) has them, and the file keeps only choices
    again = Api()
    assert again.prefs_get()["recent_colours"] == ["#e69f00", "#56b4e9"]
    with open(tmp_path / "prefs.json", encoding="utf-8") as fh:
        assert json.load(fh)["recent_colours"] == ["#e69f00", "#56b4e9"]
    # Other settings saved meanwhile leave them as they are
    again.prefs_set({"units": "mm"})
    assert Api().prefs_get()["recent_colours"] == ["#e69f00", "#56b4e9"]


def test_recent_from_two_windows_at_once_all_count(tmp_path, monkeypatch):
    monkeypatch.setenv("MOSAIC_HOME", str(tmp_path))
    api = Api()
    colours = [f"#{n:02x}{n:02x}{n:02x}" for n in range(8)]
    threads = [threading.Thread(target=api.recent_colour, args=(c,)) for c in colours]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert sorted(api.prefs_get()["recent_colours"]) == sorted(colours)


def test_eyedropper_colour_from_the_page():
    doc = model.new_document()
    page = doc["pages"][0]
    page["items"] = [rect(10, 10, 100, 60, fill="#e69f00", stroke="#0072b2"),
                     rect(60, 40, 100, 60, fill="#ff0000", opacity=0.5)]
    api = Api()
    assert api.sample_colour(doc, 0, [30, 30]) == "#e69f00"            # the fill
    assert api.sample_colour(doc, 0, [10, 30]) == "#0072b2"            # its line (4 pt wide, on the edge)
    assert api.sample_colour(doc, 0, [140, 90]) == "#ff8080"           # half see-through red, over white
    assert api.sample_colour(doc, 0, [300, 300]) == "#ffffff"          # nothing there: the page
    assert api.sample_colour(doc, 0, [-5, 30]) is None                 # off the page
    page["background"] = "#000000"
    assert api.sample_colour(doc, 0, [140, 90]) in ("#7f0000", "#800000")   # over the page's own colour (half: 127 or 128)
    assert api.sample_colour(doc, 0, [300, 300]) == "#000000"


def test_eyedropper_colour_inside_a_placed_plot(fixtures, cache):
    # A plot's own colours: the blue bar of the test PDF (0 0 1 rg, 10..40 x 10..30 from its bottom)
    from mosaic.assets import new_asset
    from mosaic.export.run import page_colour_at
    doc = model.new_document()
    aid, asset, _ = new_asset(fixtures["pdf"], cache)
    doc["assets"][aid] = asset
    doc["pages"][0]["items"] = [model.picture_item(aid, asset, 100, 100)]
    assert page_colour_at(doc, 0, 100 + 25, 100 + 50 - 20, cache=cache) == "#0000ff"


def test_settings_default_has_recent_colours():
    assert api_mod.PREFS_DEFAULTS["recent_colours"] == []
