"""History's Compare: what figurediff says changed for each kind of edit the editor makes
(duplicate, paste, group, ungroup, Replace picture, order, pages, the figure's settings), and the
Api's held states: a checkpoint beside the figure as it is, their pages drawn, the boxes of their
objects, the objects named, with History off too, and a closed comparison refused."""
import json
import copy
import io
import os
import time
import urllib.error
import urllib.request

import pytest
from PIL import Image

pytest.importorskip("dulwich")

from mosaic import model
from mosaic.app import figurediff, figurehistory, figuresides
from mosaic.app.api import Api


def wait(cond, secs=20):
    end = time.time() + secs
    while time.time() < end and not cond():
        time.sleep(0.02)
    return cond()


def figure():
    """Three text boxes and a picture on one page, the picture's file one of two."""
    d = model.new_document("F")
    d["assets"]["as1"] = {"name": "one.png", "size_pt": [40, 30], "variants": {"png": {"kind": "png", "sha256": "1" * 64}}}
    d["assets"]["as2"] = {"name": "two.png", "size_pt": [40, 30], "variants": {"png": {"kind": "png", "sha256": "2" * 64}}}
    items = d["pages"][0]["items"]
    for k, t in enumerate("abc"):
        it = model.text_item(t, 10 + 30 * k, 10)
        it["id"] = t
        items.append(it)
    pic = model.picture_item("as1", d["assets"]["as1"], 100, 100)
    pic["id"], pic["name"] = "pic", "one.png"
    items.append(pic)
    return d


def got(a, b):
    """{object id: (status, changes)} from a to b."""
    return {o["id"]: (o["status"], o["changes"]) for o in figurediff.compare(a, b)["objects"]}


# What each edit is said to be ---------------------------------------------------------------------

def test_the_same_figure_has_no_differences():
    d = figure()
    r = figurediff.compare(d, copy.deepcopy(d))
    assert r["objects"] == [] and r["settings"] == [] and {p["status"] for p in r["pages"]} == {"same"}


def test_duplicate_and_paste_are_new_objects_and_mark_nothing_else():
    d = figure()
    e = copy.deepcopy(d)
    dup = copy.deepcopy(e["pages"][0]["items"][1])
    dup["id"] = "dup"
    dup["frame"][0] += 10
    e["pages"][0]["items"].insert(2, dup)   # (Duplicate: just in front of the original)
    assert got(d, e) == {"dup": ("added", [])}
    pasted = copy.deepcopy(e["pages"][0]["items"][0])
    pasted["id"] = "pasted"
    e["pages"][0]["items"].append(pasted)
    assert got(d, e) == {"dup": ("added", []), "pasted": ("added", [])}


def test_group_and_ungroup_move_objects_in_and_out_not_remove_and_add_them():
    d = figure()
    e = copy.deepcopy(d)
    items = e["pages"][0]["items"]
    g = {"id": "g", "type": "group", "name": "", "items": items[:2]}
    e["pages"][0]["items"] = [g, *items[2:]]
    assert got(d, e) == {"g": ("added", []), "a": ("changed", ["order"]), "b": ("changed", ["order"])}
    rows = {o["id"]: o for o in figurediff.compare(d, e)["objects"]}
    assert rows["a"]["a_parent"] is None and rows["a"]["b_parent"] == "g"
    # Ungroup: the group goes, its objects stay (into the page), nothing else changes
    assert got(e, d) == {"g": ("removed", []), "a": ("changed", ["order"]), "b": ("changed", ["order"])}
    rows = {o["id"]: o for o in figurediff.compare(e, d)["objects"]}
    assert rows["b"]["a_parent"] == "g" and rows["b"]["b_parent"] is None
    assert rows["g"]["a_parent"] is None and rows["g"]["b_parent"] is None


def test_replace_picture_is_the_picture_changing_not_a_rename():
    d = figure()
    e = copy.deepcopy(d)
    pic = e["pages"][0]["items"][3]
    pic["asset"], pic["name"] = "as2", "two.png"   # (the editor names it after its new file)
    assert got(d, e) == {"pic": ("changed", ["picture"])}
    # A file of another size: 100% of it, with the old crop and scale kept to put back
    pic["frame"][2] = 80
    pic["before_reload"] = {"crop": [0.1, 0, 0, 0], "scale": 0.5}
    assert got(d, e) == {"pic": ("changed", ["resized", "picture"])}
    # A name of its own is a rename
    pic["name"] = "Panel B"
    assert got(d, e)["pic"] == ("changed", ["resized", "picture", "renamed"])


def test_a_refreshed_linked_file_is_the_picture_changing():
    d = figure()
    e = copy.deepcopy(d)
    e["assets"]["as1"]["variants"]["png"]["sha256"] = "3" * 64
    assert got(d, e) == {"pic": ("changed", ["picture"])}


def test_order_marks_only_what_moved_in_front_or_behind():
    d = figure()
    e = copy.deepcopy(d)
    items = e["pages"][0]["items"]
    items.insert(0, items.pop(2))   # (c sent to the back)
    assert got(d, e) == {"c": ("changed", ["order"])}
    e = copy.deepcopy(d)
    del e["pages"][0]["items"][0]   # (one deleted: those after it aren't marked)
    assert got(d, e) == {"a": ("removed", [])}


def test_each_kind_of_change_in_words_order():
    d = figure()
    e = copy.deepcopy(d)
    a, b, c, pic = e["pages"][0]["items"]
    a["frame"][0] += 5
    a["text"]["paragraphs"][0]["runs"][0]["t"] = "A"
    b["frame"][2] += 5
    b["rot"] = 90
    c["text"]["paragraphs"][0]["runs"][0]["bold"] = True
    c["name"] = "Label"
    pic["opacity"] = 0.5
    assert got(d, e) == {"a": ("changed", ["moved", "text"]), "b": ("changed", ["resized", "turned"]),
                         "c": ("changed", ["restyled", "renamed"]), "pic": ("changed", ["restyled"])}


def test_pages_added_removed_moved_and_their_settings():
    d = figure()
    d["pages"].append(model.new_page("Page 2"))
    d["pages"].append(model.new_page("Page 3"))
    e = copy.deepcopy(d)
    p1, p2, p3 = e["pages"]
    e["pages"] = [p1, p3, p2]
    p3["background"] = "#ffffff"
    gone = e["pages"].pop()   # (Page 2 removed)
    e["pages"].append(model.new_page("Page 4"))
    e["pages"][0]["items"][0]["frame"][1] += 1
    moved = e["pages"][0]["items"].pop(1)
    e["pages"][1]["items"].append(moved)   # (b onto page 3)
    r = figurediff.compare(d, e)
    pages = {p["name"]: (p["status"], p["changes"], p["a"], p["b"]) for p in r["pages"]}
    assert pages["Page 1"] == ("same", [], 0, 0)
    assert pages["Page 3"] == ("changed", ["background"], 2, 1)
    assert pages["Page 2"][0] == "removed" and pages["Page 2"][3] is None and gone["name"] == "Page 2"
    assert pages["Page 4"][0] == "added" and pages["Page 4"][2] is None
    objs = got(d, e)
    assert objs["a"] == ("changed", ["moved"]) and objs["b"] == ("changed", ["moved"])
    row = next(o for o in r["objects"] if o["id"] == "b")
    assert row["a_page"] == 0 and row["b_page"] == 1
    # Reordered only
    e = copy.deepcopy(d)
    e["pages"] = [e["pages"][1], e["pages"][0], e["pages"][2]]
    statuses = {p["name"]: p["status"] for p in figurediff.compare(d, e)["pages"]}
    assert list(statuses.values()).count("moved") == 1 and statuses["Page 3"] == "same"


def test_the_figures_own_settings():
    d = figure()
    e = copy.deepcopy(d)
    e["swatches"] = [{"name": "Wt", "color": "#000000"}]
    e["meta"]["title"] = "Other"
    e["meta"]["modified"] += 100   # (not a change anyone made)
    assert figurediff.compare(d, e)["settings"] == ["swatches", "title"]


def test_looks_name_objects_without_their_bulk():
    d = figure()
    line = {"id": "ln", "type": "line", "points": [[0, 0], [1, 1], [2, 0], [3, 3]], "curve": "smooth", "name": ""}
    g = {"id": "g", "type": "group", "name": "", "items": [line]}
    d["pages"][0]["items"].append(g)
    d["pages"][0]["items"][0]["text"]["paragraphs"][0]["runs"][0]["t"] = "x" * 500
    got_ = figurediff.looks(d, ["a", "pic", "g", "ln", "nothing"])
    assert set(got_["items"]) == {"a", "pic", "g", "ln"}
    assert got_["items"]["a"]["text"]["paragraphs"][0]["runs"][0]["t"] == "x" * 200
    assert got_["items"]["a"]["textbox"] is True
    assert got_["items"]["g"]["items"] == [{}] and got_["items"]["ln"]["points"] == [[0, 0], [1, 1], [2, 0]]
    assert got_["assets"] == {"as1": {"name": "one.png"}}


# The Api's held states (a checkpoint beside the figure as it is) ----------------------------------

@pytest.fixture
def api(tmp_path, monkeypatch):
    monkeypatch.setenv("MOSAIC_HOME", str(tmp_path / "home"))
    a = Api()
    yield a
    if a._history is not None:
        wait(lambda: not a._history.importing["running"])
        a._history.close()


def saved_twice(api, tmp_path):
    """A figure saved (checkpoint 1), edited, saved again (checkpoint 2), then edited unsaved."""
    api.history("set_settings", {"changes": {"enabled": True}})
    wait(lambda: api._history.importing["done"])
    path = str(tmp_path / "fig.mff")
    d = model.new_document("F")
    a = model.text_item("hello", 20, 20)
    b = model.text_item("there", 60, 60)
    d["pages"][0]["items"] += [a, b]
    ident = api.save_document(d, path)["document_id"]
    d["meta"]["document_id"] = ident
    d["pages"][0]["items"][0]["frame"][0] += 30
    api.save_document(d, path)
    d["pages"][0]["items"].pop()   # (unsaved: b deleted)
    entries = api.history("list", {"doc": ident})["entries"]
    return d, ident, entries, a["id"], b["id"]


def test_a_checkpoint_beside_the_figure_as_it_is(api, tmp_path):
    d, ident, entries, a, b = saved_twice(api, tmp_path)
    assert len(entries) == 2
    first = entries[-1]["id"]
    got_ = api.history_sides_open({"left": {"doc": ident, "id": first}, "right": {"current": True}}, d)
    token, sides = got_["token"], got_["sides"]
    assert sides["left"]["title"] == "F" and len(sides["left"]["pages"]) == 1
    assert sides["left"]["pages"][0]["id"] == d["pages"][0]["id"] and sides["left"]["pages"][0]["width"] > 0
    diff = api.history_side_diff(token, "left", "right")
    assert {o["id"]: (o["status"], o["changes"]) for o in diff["objects"]} == {a: ("changed", ["moved"]), b: ("removed", [])}
    boxes = api.history_side_boxes(token, "left", 0)
    assert boxes["size"] == [d["pages"][0]["width"], d["pages"][0]["height"]]
    assert set(boxes["boxes"]) == {a, b} and all(len(v) == 4 for v in boxes["boxes"].values())
    right = api.history_side_boxes(token, "right", 0)["boxes"]
    assert set(right) == {a} and right[a][0] > boxes["boxes"][a][0] + 29
    assert api.history_side_boxes(token, "right", 5) == {"size": None, "boxes": {}}
    looks = api.history_side_looks(token, "left", [a, b])
    assert looks["items"][a]["text"]["paragraphs"][0]["runs"][0]["t"] == "hello"
    png = api.history_side_png(token, "left", 0, 300)
    with Image.open(io.BytesIO(png)) as im:
        assert im.width == 480
    pages = os.path.join(figurehistory.thumbs_root(), "pages")
    assert len(os.listdir(pages)) == 1
    assert api.history_side_png(token, "left", 0, 470) == png   # (the same width: drawn once)
    assert api.history_side_png(token, "right", 0, 300) and len(os.listdir(pages)) == 1, "the figure as it is: not kept on disk"
    assert api.history_side_png(token, "left", 3, 300) is None
    # Closed: refused, as the editor is told
    assert api.history_sides_close(token) is True
    with pytest.raises(KeyError):
        api.history_side_diff(token, "left", "right")
    with pytest.raises(KeyError):
        api.history_side_looks(token, "left", [a])


def test_looking_works_with_history_off(api, tmp_path):
    d, ident, entries, a, b = saved_twice(api, tmp_path)
    api.history("set_settings", {"changes": {"enabled": False}})
    listed = api.history("list", {"doc": ident})
    assert [e["id"] for e in listed["entries"]] == [e["id"] for e in entries]
    got_ = api.history_sides_open({"left": {"doc": ident, "id": entries[-1]["id"]}, "right": {"doc": ident, "id": entries[0]["id"]}}, None)
    diff = api.history_side_diff(got_["token"], "left", "right")
    assert [(o["id"], o["changes"]) for o in diff["objects"]] == [(a, ["moved"])]


def test_bad_sides_are_refused(api, tmp_path):
    d, ident, entries, a, b = saved_twice(api, tmp_path)
    with pytest.raises(ValueError):
        api.history_sides_open({"left": {"current": True}}, None)   # (the figure as it is not given)
    with pytest.raises(ValueError):
        api.history_sides_open({"left": {"doc": ident}}, d)        # (which checkpoint?)
    with pytest.raises(Exception):
        api.history_sides_open({"left": {"doc": ident, "id": "0" * 40}}, d)
    token = api.history_sides_open({"left": {"current": True}}, d)["token"]
    with pytest.raises(KeyError):
        api.history_side_looks(token, "nobody", [a])


def test_the_server_serves_a_held_page_by_its_token(api, tmp_path):
    from mosaic.app.server import start_server
    d, ident, entries, a, b = saved_twice(api, tmp_path)
    srv = start_server(api, 0)
    try:
        token = api.history_sides_open({"left": {"doc": ident, "id": entries[-1]["id"]}}, None)["token"]

        def fetch(rest):
            try:
                with urllib.request.urlopen(srv.url + rest) as r:
                    return r.status, r.headers.get("Content-Type"), r.read()
            except urllib.error.HTTPError as err:
                return err.code, None, b""
        status, ctype, body = fetch(f"sides/{token}/left/0?w=240")
        assert status == 200 and ctype == "image/png" and body[:4] == b"\x89PNG"
        assert fetch(f"sides/{token}/left/9?w=240")[0] == 404
        assert fetch(f"sides/{token}/left/x?w=240")[0] == 400
        api.history_sides_close(token)
        assert fetch(f"sides/{token}/left/0?w=240")[0] == 404
    finally:
        srv.shutdown()


def test_widths_are_from_the_fixed_set():
    assert [figuresides.width_for(p) for p in (1, 240, 241, 900, 961, 5000)] == [240, 240, 480, 960, 1920, 1920]


def test_a_page_is_drawn_once_for_the_figure_as_it_is_and_its_own_checkpoint():
    """Where a picture's file is (src, src_rel: relative to where it was saved) and `held` don't
    change the drawing, so they don't make another page key; its contents do."""
    from mosaic.app import figuresides
    from mosaic import model
    d = model.new_document("Figure")
    d["assets"] = {"as_1": {"name": "p.svg", "primary": "svg", "variants": {"svg": {
        "sha256": "a" * 64, "kind": "svg", "src": "/Users/x/p.svg", "src_rel": "../p.svg"}}}}
    d["pages"][0]["items"] = [{"id": "pic", "type": "picture", "asset": "as_1", "frame": [0, 0, 10, 10]}]
    saved = json.loads(json.dumps(d))
    saved["assets"]["as_1"]["variants"]["svg"].update(src_rel="../../elsewhere/p.svg", held={"mtime": 1, "size": 2})
    assert figuresides.page_key(d, 0) == figuresides.page_key(saved, 0)
    saved["assets"]["as_1"]["variants"]["svg"]["sha256"] = "b" * 64
    assert figuresides.page_key(d, 0) != figuresides.page_key(saved, 0)


def test_what_the_editor_keeps_for_itself_is_no_change():
    """A group's pivot, and which point of a fused outline a line's end is held at."""
    from mosaic.app.figurediff import changes
    group = {"id": "g", "type": "group", "items": [], "fuse": True}
    assert changes(group, {**group, "pivot": [0, 1]}) == []
    line = {"id": "l", "type": "line", "points": [[0, 0], [9, 9]], "end_link": {"item": "g", "site": "c2", "on": "a", "at": [0.5, -3]}}
    again = {**line, "end_link": {"item": "g", "site": "c7", "on": "a", "at": [0.51, -3.2]}}
    assert changes(line, again) == []
    assert changes(line, {**line, "end_link": {"item": "g", "site": "c2", "on": "b", "at": [0.5, -3]}}) == ["restyled"]


def test_an_end_on_a_fused_outline_outlives_the_group_while_its_object_is_there():
    from mosaic.app.figurecombine import let_go
    link = {"item": "g", "site": "c2", "on": "a", "at": [0.5, 1]}
    doc = {"pages": [{"items": [{"id": "a", "type": "shape"}, {"id": "l", "type": "line", "end_link": dict(link),
                                                              "start_link": {**link, "on": "gone"}}]}]}
    let_go(doc)
    line = doc["pages"][0]["items"][1]
    assert line["end_link"] == link and "start_link" not in line
