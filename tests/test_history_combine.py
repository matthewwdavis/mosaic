"""History's Combine for figures (app/figurecombine.py and the Api around it): the three-way merge
rule by rule, conflicts and the choices that settle them, then the whole flow as the editor runs
it: two drafts, a copy made by Save As or Open as Copy, the refusals, History off, Undo Combine
and no second checkpoint from the save that follows. Every test in a settings folder of its own."""
import copy
import json
import os
import shutil
import time
import zipfile

import pytest

pytest.importorskip("dulwich")

from mosaic import docfile, model
from mosaic.app import figurecombine, figurehistory
from mosaic.app.api import Api
from mosaic.app.figurecombine import CombineError, merge, order
from mosaic._labapp.history import HistoryError


# A small figure: two pages, boxes with fixed ids ----------------------------------------------------

def box(iid, x=10.0, y=10.0, w=30.0, h=20.0, colour="#000000", name=None):
    it = {"id": iid, "type": "shape", "geom": "rect", "frame": [x, y, w, h], "rot": 0.0,
          "stroke": {"color": colour, "width": 1.0}, "fill": None}
    if name:
        it["name"] = name
    return it


def group(gid, *items):
    return {"id": gid, "type": "group", "items": list(items)}


def base_doc():
    d = model.new_document("Figure")
    d["pages"][0]["id"] = "p1"
    d["pages"][0]["name"] = "One"
    d["pages"][0]["items"] = [box("a", 10), box("b", 50), box("c", 90), group("g", box("g1", 10, 60), box("g2", 50, 60))]
    p2 = model.new_page("Two")
    p2["id"] = "p2"
    p2["items"] = [box("d", 10)]
    d["pages"].append(p2)
    d["text_styles"] = [{"id": "ts1", "name": "Panel letter", "font": "Helvetica", "size": 8, "bold": True}]
    d["swatches"] = [{"id": "sw1", "name": "Red", "color": "#ff0000"}]
    return d


def find(doc, iid):
    return figurediff_index(doc).get(iid)


def figurediff_index(doc):
    from mosaic.app import figurediff
    return {k: v for k, v in figurediff.index(doc).items()}


def item(doc, iid):
    w = find(doc, iid)
    return w["item"] if w else None


def ids(doc, page=0):
    return [it["id"] for it in doc["pages"][page]["items"]]


def keys(got):
    return {c["key"]: c["kind"] for c in got["conflicts"]}


# The merge, rule by rule ------------------------------------------------------------------------------

def test_what_the_other_side_deleted_lets_go_of_line_ends_labels_and_fills_as_deleting_by_hand_does():
    b = base_doc()
    line = {"id": "ln", "type": "line", "points": [[0, 0], [10, 10]], "start_link": {"item": "a", "site": "m1"},
            "end_link": {"item": "b", "site": "m3"}}
    label = {"id": "lb", "type": "shape", "geom": "rect", "textbox": True, "frame": [0, 0, 5, 5], "attach": {"to": "a"}}
    fill = {"id": "fl", "type": "shape", "geom": "region", "region": {"items": ["a"]}, "fill": "#cccccc"}
    keep = {"id": "fk", "type": "shape", "geom": "region", "region": {"items": ["a", "b"]}, "fill": "#cccccc"}
    b["pages"][0]["items"] += [line, label, fill, keep]
    m, t = copy.deepcopy(b), copy.deepcopy(b)
    t["pages"][0]["items"] = [it for it in t["pages"][0]["items"] if it["id"] != "a"]   # (deleted there)
    got = merge(b, m, t)
    assert item(got["doc"], "a") is None and item(got["doc"], "fl") is None   # (a fill with none of its lines left goes)
    assert "start_link" not in item(got["doc"], "ln") and item(got["doc"], "ln")["end_link"]["item"] == "b"
    assert "attach" not in item(got["doc"], "lb") and item(got["doc"], "fk") is not None
    assert not got["conflicts"]


def test_both_sides_the_base_or_only_this_one_changed_is_this_figure_unchanged():
    b = base_doc()
    assert merge(b, copy.deepcopy(b), copy.deepcopy(b))["doc"] == b
    m = copy.deepcopy(b)
    m["pages"][0]["items"][0]["frame"][0] = 99
    m["pages"][1]["items"].append(box("new", 5))
    got = merge(b, m, copy.deepcopy(b))
    assert got["doc"] == m and got["conflicts"] == [] and got["summary"]["total"] == 0


def test_a_change_on_one_side_comes_in_added_and_deleted_too():
    b = base_doc()
    m, t = copy.deepcopy(b), copy.deepcopy(b)
    item(t, "a")["frame"][0] = 200                   # moved there
    t["pages"][0]["items"].insert(2, box("t_new", 5))  # added there, after b
    del t["pages"][1]["items"][0]                   # d deleted there
    item(m, "c")["stroke"]["color"] = "#00ff00"     # restyled here
    got = merge(b, m, t)
    d = got["doc"]
    assert item(d, "a")["frame"][0] == 200 and item(d, "c")["stroke"]["color"] == "#00ff00"
    assert ids(d) == ["a", "b", "t_new", "c", "g"] and find(d, "d") is None
    assert got["conflicts"] == []
    s = got["summary"]
    assert s["objects"] == {"added": 1, "changed": 1, "removed": 1} and s["total"] == 3


def test_the_same_change_on_both_sides_comes_once():
    b = base_doc()
    m, t = copy.deepcopy(b), copy.deepcopy(b)
    for d in (m, t):
        item(d, "b")["frame"][1] = 77
        d["pages"][0]["items"].append(box("both", 1))   # (the same object, the same id: once)
    got = merge(b, m, t)
    assert got["conflicts"] == [] and item(got["doc"], "b")["frame"][1] == 77
    assert ids(got["doc"]).count("both") == 1


def test_different_parts_changed_on_each_side_both_come_in():
    b = base_doc()
    m, t = copy.deepcopy(b), copy.deepcopy(b)
    item(m, "a")["frame"][:2] = [1, 2]               # moved here
    item(t, "a")["frame"][2:] = [100, 50]            # resized there
    item(t, "a")["stroke"]["width"] = 3              # and its line thickened there
    item(m, "a")["stroke"]["color"] = "#123456"      # its colour here
    got = merge(b, m, t)
    a = item(got["doc"], "a")
    assert got["conflicts"] == [] and a["frame"] == [1, 2, 100, 50]
    assert a["stroke"] == {"color": "#123456", "width": 3}


def test_the_same_part_changed_differently_is_a_conflict_settled_by_the_choice():
    b = base_doc()
    m, t = copy.deepcopy(b), copy.deepcopy(b)
    item(m, "b")["stroke"]["color"] = "#111111"
    item(t, "b")["stroke"]["color"] = "#222222"
    item(t, "b")["frame"][0] = 300                   # (and moved there: the whole object as chosen)
    got = merge(b, m, t)
    [c] = got["conflicts"]
    assert c["key"] == "object:b" and c["what"] == "object" and c["kind"] == "changed in both"
    assert c["page"] == {"mine": 0, "theirs": 0} and c["id"] == "b" and c["name"] == "Shape"
    assert item(got["doc"], "b") == item(m, "b")     # this figure's, by default
    theirs = merge(b, m, t, {"object:b": "theirs"})["doc"]
    assert item(theirs, "b") == item(t, "b")


def test_changed_here_deleted_there_and_the_other_way():
    b = base_doc()
    m, t = copy.deepcopy(b), copy.deepcopy(b)
    item(m, "a")["frame"][0] = 5                     # changed here...
    t["pages"][0]["items"] = [x for x in t["pages"][0]["items"] if x["id"] != "a"]   # ...deleted there
    m["pages"][0]["items"] = [x for x in m["pages"][0]["items"] if x["id"] != "b"]   # deleted here...
    item(t, "b")["frame"][0] = 6                     # ...changed there
    got = merge(b, m, t)
    assert keys(got) == {"object:a": "changed here, deleted there", "object:b": "deleted here, changed there"}
    assert item(got["doc"], "a")["frame"][0] == 5 and find(got["doc"], "b") is None
    other = merge(b, m, t, {"object:a": "theirs", "object:b": "theirs"})["doc"]
    assert find(other, "a") is None and item(other, "b")["frame"][0] == 6
    assert ids(other) == ["b", "c", "g"]             # (back where it was there)
    # Deleted on one side and unchanged on the other: it simply goes
    t2 = copy.deepcopy(b)
    t2["pages"][0]["items"].pop(0)
    assert find(merge(b, copy.deepcopy(b), t2)["doc"], "a") is None


def test_an_object_moved_into_a_group_there_and_restyled_here():
    b = base_doc()
    m, t = copy.deepcopy(b), copy.deepcopy(b)
    a = t["pages"][0]["items"].pop(0)
    t["pages"][0]["items"][-1]["items"].append(a)    # into the group there
    item(m, "a")["stroke"]["color"] = "#abcdef"      # restyled here
    got = merge(b, m, t)
    assert got["conflicts"] == []
    g = item(got["doc"], "g")
    assert [x["id"] for x in g["items"]] == ["g1", "g2", "a"] and g["items"][-1]["stroke"]["color"] == "#abcdef"
    assert "a" not in ids(got["doc"])


def test_a_group_made_there_and_ungrouped_there():
    b = base_doc()
    t = copy.deepcopy(b)
    a, bb = t["pages"][0]["items"][:2]
    t["pages"][0]["items"][:2] = [group("ng", a, bb)]   # grouped there
    got = merge(b, copy.deepcopy(b), t)
    assert ids(got["doc"]) == ["ng", "c", "g"] and [x["id"] for x in item(got["doc"], "ng")["items"]] == ["a", "b"]
    u = copy.deepcopy(b)
    g = u["pages"][0]["items"].pop()
    u["pages"][0]["items"] += g["items"]               # ungrouped there
    got = merge(b, copy.deepcopy(b), u)
    assert ids(got["doc"]) == ["a", "b", "c", "g1", "g2"] and got["conflicts"] == []
    # A group's own keys apart from its objects: renamed here, an object in it moved there
    m, t = copy.deepcopy(b), copy.deepcopy(b)
    item(m, "g")["name"] = "Legend"
    item(t, "g1")["frame"][0] = 1
    got = merge(b, m, t)
    assert got["conflicts"] == [] and item(got["doc"], "g")["name"] == "Legend" and item(got["doc"], "g1")["frame"][0] == 1
    # The group deleted there while an object in it changed here: the object stays (as chosen), where the group was
    m, t = copy.deepcopy(b), copy.deepcopy(b)
    item(m, "g2")["frame"][0] = 3
    t["pages"][0]["items"].pop()
    got = merge(b, m, t)
    assert keys(got) == {"object:g2": "changed here, deleted there"}
    assert ids(got["doc"]) == ["a", "b", "c", "g2"] and find(got["doc"], "g1") is None


def test_an_object_moved_to_another_page_there_and_order_kept_here():
    b = base_doc()
    m, t = copy.deepcopy(b), copy.deepcopy(b)
    c = t["pages"][0]["items"].pop(2)
    t["pages"][1]["items"].insert(0, c)              # c to page Two there
    m["pages"][0]["items"][0], m["pages"][0]["items"][1] = m["pages"][0]["items"][1], m["pages"][0]["items"][0]   # order changed here
    got = merge(b, m, t)
    assert ids(got["doc"], 0) == ["b", "a", "g"] and ids(got["doc"], 1) == ["c", "d"]
    # Moved to different places on each side: a conflict
    m2 = copy.deepcopy(b)
    m2["pages"][0]["items"][-1]["items"].append(m2["pages"][0]["items"].pop(2))   # c into the group here
    assert keys(merge(b, m2, t)) == {"object:c": "changed in both"}
    # Only the other side reordered: its order comes in
    t3 = copy.deepcopy(b)
    t3["pages"][0]["items"].reverse()
    assert ids(merge(b, copy.deepcopy(b), t3)["doc"]) == ["g", "c", "b", "a"]


def test_pages_added_deleted_changed_and_their_order():
    b = base_doc()
    m, t = copy.deepcopy(b), copy.deepcopy(b)
    p3 = model.new_page("Three")
    p3["id"] = "p3"
    p3["items"] = [box("e")]
    t["pages"].insert(1, p3)                         # added there, after One
    t["pages"][0]["background"] = "#eeeeee"          # One's background there
    m["pages"][0]["name"] = "First"                  # its name here
    m["pages"][1]["guides"] = {"x": [5.0], "y": []}  # Two's guides here
    got = merge(b, m, t)
    d = got["doc"]
    assert [p["id"] for p in d["pages"]] == ["p1", "p3", "p2"] and got["conflicts"] == []
    assert d["pages"][0]["name"] == "First" and d["pages"][0]["background"] == "#eeeeee" and d["pages"][2]["guides"]["x"] == [5.0]
    assert got["summary"]["pages"]["added"] == 1 and got["summary"]["objects"]["added"] == 1
    # The order: this figure's when it changed it, else theirs
    t2 = copy.deepcopy(b)
    t2["pages"].reverse()
    assert [p["id"] for p in merge(b, copy.deepcopy(b), t2)["doc"]["pages"]] == ["p2", "p1"]
    # A page's size changed differently on both: a page conflict
    m3, t3 = copy.deepcopy(b), copy.deepcopy(b)
    m3["pages"][1]["width"] = 100
    t3["pages"][1]["width"] = 200
    got = merge(b, m3, t3)
    assert keys(got) == {"page:p2": "changed in both"} and got["conflicts"][0]["what"] == "page"
    assert got["conflicts"][0]["name"] == "Page “Two”" and got["conflicts"][0]["page"] == {"mine": 1, "theirs": 1}
    assert merge(b, m3, t3, {"page:p2": "theirs"})["doc"]["pages"][1]["width"] == 200


def test_a_page_deleted_on_one_side_while_changed_on_the_other():
    b = base_doc()
    m, t = copy.deepcopy(b), copy.deepcopy(b)
    del t["pages"][1]                                # Two deleted there...
    item(m, "d")["frame"][0] = 44                    # ...an object on it changed here
    m["pages"][1]["items"].append(box("d2"))         # and one added
    got = merge(b, m, t)
    assert keys(got) == {"page:p2": "changed here, deleted there"}   # (one conflict: its objects go with it)
    assert [p["id"] for p in got["doc"]["pages"]] == ["p1", "p2"] and ids(got["doc"], 1) == ["d", "d2"]
    gone = merge(b, m, t, {"page:p2": "theirs"})["doc"]
    assert [p["id"] for p in gone["pages"]] == ["p1"] and find(gone, "d") is None and find(gone, "d2") is None
    # Deleted here, changed there
    got = merge(b, t, m)
    assert keys(got) == {"page:p2": "deleted here, changed there"} and len(got["doc"]["pages"]) == 1
    back = merge(b, t, m, {"page:p2": "theirs"})["doc"]
    assert ids(back, 1) == ["d", "d2"] and item(back, "d")["frame"][0] == 44
    # Deleted there, unchanged here: it goes, objects and all
    assert [p["id"] for p in merge(b, copy.deepcopy(b), t)["doc"]["pages"]] == ["p1"]


def asset(name, sha, **more):
    return {"name": name, "primary": "png", "size_pt": [40, 30],
            "variants": {"png": {"sha256": sha, "kind": "png", "bytes": 10, "size_pt": [40, 30], **more}}}


def picture(iid, aid, x=10):
    return {"id": iid, "type": "picture", "asset": aid, "page_index": 0, "frame": [x, 10, 40, 30],
            "crop": [0, 0, 0, 0], "rot": 0.0, "flip_h": False, "flip_v": False, "opacity": 1.0, "source": "auto"}


def test_pictures_three_ways_and_always_there_when_used():
    b = base_doc()
    b["assets"] = {"A": asset("plot.png", "1" * 64), "B": asset("photo.png", "2" * 64)}
    b["pages"][0]["items"] += [picture("pa", "A"), picture("pb", "B", 60)]
    m, t = copy.deepcopy(b), copy.deepcopy(b)
    t["assets"]["A"] = asset("plot.png", "3" * 64)   # the plot refreshed there (its file changed)
    m["pages"][0]["items"] = [x for x in m["pages"][0]["items"] if x["id"] != "pb"]   # B's picture deleted here
    del m["assets"]["B"]                             # (and so B, unused, not saved)
    t["pages"][1]["items"].append(picture("pb2", "B"))   # B placed again there
    got = merge(b, m, t)
    d = got["doc"]
    assert not model.validate(d) and d["assets"]["A"]["variants"]["png"]["sha256"] == "3" * 64
    assert set(d["assets"]) == model.used_assets(d) == {"A", "B"}
    assert got["pictures"] == {"A": "theirs", "B": "theirs"} and got["summary"]["pictures"] == 1
    # Refreshed differently on both: a picture conflict
    m["assets"]["A"] = asset("plot.png", "4" * 64)
    got = merge(b, m, t)
    [c] = got["conflicts"]
    assert c["what"] == "picture" and c["key"] == "picture:A" and c["name"] == "Picture “plot.png”"
    assert c["item"] == {"mine": "pa", "theirs": "pa"} and c["page"] == {"mine": 0, "theirs": 0}
    assert got["doc"]["assets"]["A"]["variants"]["png"]["sha256"] == "4" * 64
    assert merge(b, m, t, {"picture:A": "theirs"})["doc"]["assets"]["A"]["variants"]["png"]["sha256"] == "3" * 64
    # Replace picture there (the object keeps its id, its asset changes): its new picture comes too
    t2 = copy.deepcopy(b)
    t2["assets"]["C"] = asset("new.png", "5" * 64)
    item(t2, "pa")["asset"] = "C"
    got = merge(b, copy.deepcopy(b), t2)
    assert item(got["doc"], "pa")["asset"] == "C" and "C" in got["doc"]["assets"] and "A" not in got["doc"]["assets"]


def test_styles_swatches_and_settings_three_ways():
    b = base_doc()
    m, t = copy.deepcopy(b), copy.deepcopy(b)
    t["text_styles"][0]["size"] = 9                  # size there
    m["text_styles"][0]["color"] = "#333333"         # colour here
    t["text_styles"].append({"id": "ts2", "name": "Axis", "size": 5})
    m["swatches"][0]["color"] = "#ee0000"
    t["swatches"][0]["color"] = "#dd0000"            # the same swatch, two colours: a conflict
    t["meta"]["title"] = "Figure 2"
    t["settings"]["units"] = "mm"
    t["object_styles"] = [{"id": "os1", "name": "Arrow"}]
    got = merge(b, m, t)
    d = got["doc"]
    assert d["text_styles"][0] == {"id": "ts1", "name": "Panel letter", "font": "Helvetica", "size": 9, "bold": True, "color": "#333333"}
    assert [s["id"] for s in d["text_styles"]] == ["ts1", "ts2"] and d["object_styles"] == [{"id": "os1", "name": "Arrow"}]
    assert d["meta"]["title"] == "Figure 2" and d["settings"]["units"] == "mm"
    assert keys(got) == {"swatches:sw1": "changed in both"} and got["conflicts"][0]["what"] == "style"
    assert got["conflicts"][0]["name"] == "Swatch “Red”" and d["swatches"][0]["color"] == "#ee0000"
    assert merge(b, m, t, {"swatches:sw1": "theirs"})["doc"]["swatches"][0]["color"] == "#dd0000"
    # The title changed differently on both
    m["meta"]["title"] = "Figure 3"
    got = merge(b, m, t)
    assert keys(got)["meta:title"] == "changed in both" and got["doc"]["meta"]["title"] == "Figure 3"
    assert next(c for c in got["conflicts"] if c["key"] == "meta:title")["what"] == "setting"
    # A style deleted here and changed there
    m2, t2 = copy.deepcopy(b), copy.deepcopy(b)
    m2["text_styles"] = []
    t2["text_styles"][0]["size"] = 12
    assert keys(merge(b, m2, t2)) == {"text_styles:ts1": "deleted here, changed there"}
    # This figure's own meta (its id, AutoSave) never comes from the other
    t3 = copy.deepcopy(b)
    t3["meta"]["autosave"] = True
    t3["meta"]["document_id"] = "other"
    assert "autosave" not in merge(b, copy.deepcopy(b), t3)["doc"]["meta"]


def test_no_common_past_is_refused_and_order_places_new_ones_after_what_they_follow():
    b = base_doc()
    with pytest.raises(CombineError, match="don't share a past"):
        merge(None, b, b)
    assert order(["a", "b", "c"], ["a", "b", "c"], ["x", "a", "b", "y", "c"], {"a", "b", "c", "x", "y"}) == ["x", "a", "b", "y", "c"]
    assert order(["a", "b", "c"], ["c", "b", "a"], ["a", "b", "y", "c"], {"a", "b", "c", "y"}) == ["c", "b", "y", "a"]


# The flow, as the editor runs it -------------------------------------------------------------------

@pytest.fixture
def api(tmp_path, monkeypatch):
    monkeypatch.setenv("MOSAIC_HOME", str(tmp_path / "home"))
    a = Api()
    a.history("set_settings", {"changes": {"enabled": True}})
    wait(lambda: a._history.importing["done"])
    yield a
    wait(lambda: not a._history.importing["running"])
    a._history.close()


def wait(cond, secs=20):
    end = time.time() + secs
    while time.time() < end and not cond():
        time.sleep(0.02)
    return cond()


def entries(api, ident, version=None):
    return api.history("list", {"doc": ident, "version": version})["entries"]


def figure():
    d = model.new_document("Figure")
    d["pages"][0]["items"] = [box("a", 10), box("b", 50), box("c", 90)]
    return d


def combine(api, spec, doc, path, choices=None):
    """As the editor does it: start, choose, finish, load (here: as given), keep, save."""
    api.history_unsaved(doc, path)                   # (the panel's beforeChange)
    got = api.history_combine_start(spec, doc, path)
    res = api.history_combine_finish(got["token"], choices or {}, doc, path)
    new = res["doc"]
    e = api.history_combined(got["token"], new, path)
    api.save_document(new, path)
    return got, new, e


def test_two_drafts_combined_then_undone(api, tmp_path):
    path = str(tmp_path / "fig.mff")
    d = figure()
    ident = api.save_document(d, path)["document_id"]
    first = entries(api, ident)[0]["id"]
    # A second draft, from the first save: a moved there, c's colour changed there
    other = api.history("new_version", {"doc": ident, "name": "Other", "from": first, "switch": True})
    t = copy.deepcopy(d)
    item(t, "a")["frame"][0] = 200
    item(t, "c")["stroke"]["color"] = "#00ff00"
    api.save_document(t, path)
    their_cp = entries(api, ident, other)[0]["id"]
    # Back to the first draft: b moved here, c's colour changed here too (a conflict)
    api.history("switch_version", {"doc": ident, "version": "v1"})
    m = copy.deepcopy(d)
    item(m, "b")["frame"][0] = 300
    item(m, "c")["stroke"]["color"] = "#0000ff"
    api.save_document(m, path)
    before = [e["id"] for e in entries(api, ident)]
    got, new, e = combine(api, {"doc": ident, "theirs": their_cp, "version": other}, m, path, {"object:c": "theirs"})
    assert [c["key"] for c in got["conflicts"]] == ["object:c"] and got["conflicts"][0]["page"] == {"mine": 0, "theirs": 0}
    assert got["summary"]["objects"]["changed"] == 1 and got["theirs"]["name"] == "Other"
    assert got["base"]["id"] == first and set(got["sides"]) == {"base", "mine", "theirs"}
    assert item(new, "a")["frame"][0] == 200 and item(new, "b")["frame"][0] == 300 and item(new, "c")["stroke"]["color"] == "#00ff00"
    assert new["meta"]["document_id"] == ident
    now = entries(api, ident)
    assert now[0]["kind"] == "combine" and now[0]["id"] == e["id"] and [x["id"] for x in now[1:]] == before
    assert "Other" in e["note"]
    assert item(docfile.load(path), "a")["frame"][0] == 200   # (saved; and that save kept no second checkpoint)
    # Undo Combine: what was there before, back
    undone = api.history("undo_combine", {"doc": ident, "id": e["id"]})
    back = api.history_load(ident, undone["id"], path)["doc"]
    assert item(back, "a")["frame"][0] == 10 and item(back, "c")["stroke"]["color"] == "#0000ff"
    assert undone["replaced"] == e["id"]


def test_the_combine_window_sides_can_be_drawn(api, tmp_path):
    path = str(tmp_path / "fig.mff")
    d = figure()
    ident = api.save_document(d, path)["document_id"]
    first = entries(api, ident)[0]["id"]
    other = api.history("new_version", {"doc": ident, "name": "Other", "from": first, "switch": True})
    item(d, "a")["frame"][0] = 120
    api.save_document(d, path)
    cp = entries(api, ident, other)[0]["id"]
    api.history("switch_version", {"doc": ident, "version": "v1"})
    m = api.history_load(ident, first, path)["doc"]
    m["meta"]["document_id"] = ident
    got = api.history_combine_start({"doc": ident, "theirs": cp}, m, path)
    boxes = api.history_side_boxes(got["token"], "theirs", 0)
    assert boxes["boxes"]["a"][0] == pytest.approx(120, abs=2)
    assert api.history_side_png(got["token"], "mine", 0, 240).startswith(b"\x89PNG")
    api.history_sides_close(got["token"])


def test_a_copy_by_save_as_combined_back(api, tmp_path):
    a, b = str(tmp_path / "a.mff"), str(tmp_path / "b.mff")
    d = figure()
    ident = api.save_document(d, a)["document_id"]
    c = copy.deepcopy(d)
    item(c, "a")["frame"][1] = 99
    c["pages"][0]["items"].append(box("new", 5))
    copy_id = api.save_document(c, b, False, a)["document_id"]
    assert copy_id != ident
    d2 = docfile.load(a)
    item(d2, "b")["frame"][1] = 77
    api.save_document(d2, a)
    got, new, e = combine(api, {"doc": ident, "copy": b}, d2, a)
    assert got["conflicts"] == [] and got["theirs"]["name"] == "b.mff"
    assert item(new, "a")["frame"][1] == 99 and item(new, "b")["frame"][1] == 77 and find(new, "new")
    assert entries(api, ident)[0]["kind"] == "combine" and entries(api, ident)[0]["id"] == e["id"]
    assert figurehistory.id_at(a) == ident


def test_a_copy_by_open_as_copy_combined_back(api, tmp_path):
    a, b = str(tmp_path / "a.mff"), str(tmp_path / "b.mff")
    d = figure()
    ident = api.save_document(d, a)["document_id"]
    first = entries(api, ident)[0]["id"]
    item(d, "c")["frame"][0] = 1
    api.save_document(d, a)
    copy_id = api.history_open_copy(ident, first, b)["document_id"]
    c = docfile.load(b)
    item(c, "a")["stroke"]["width"] = 4
    api.save_document(c, b)
    got, new, _ = combine(api, {"doc": ident, "copy": b}, d, a)
    assert got["base"]["id"] == first and copy_id != ident
    assert item(new, "a")["stroke"]["width"] == 4 and item(new, "c")["frame"][0] == 1


def test_combining_with_a_copy_is_refused_clearly(api, tmp_path):
    a, b, f = str(tmp_path / "a.mff"), str(tmp_path / "b.mff"), str(tmp_path / "finder.mff")
    d = figure()
    ident = api.save_document(d, a)["document_id"]
    start = lambda p: api.history_combine_start({"doc": ident, "copy": p}, d, a)   # noqa: E731
    with pytest.raises(ValueError, match="this figure itself"):
        start(a)
    # A Finder duplicate never saved in mosaic carries this figure's own id
    shutil.copy(a, f)
    with pytest.raises(ValueError, match="save it once"):
        start(f)
    # A copy saved with History off has no history of its own
    api.history("set_settings", {"changes": {"enabled": False}})
    plain = figure()
    api.save_document(plain, b)
    api.history("set_settings", {"changes": {"enabled": True}})
    with pytest.raises(ValueError, match="no history"):
        start(b)
    # A copy whose file has changes its history doesn't have
    c = str(tmp_path / "c.mff")
    cd = copy.deepcopy(d)
    api.save_document(cd, c, False, a)
    api.history("set_settings", {"changes": {"enabled": False}})
    item(cd, "a")["frame"][0] = 3
    api.save_document(cd, c)                          # (saved while History was off)
    api.history("set_settings", {"changes": {"enabled": True}})
    with pytest.raises(ValueError, match="open it and save it"):
        start(c)
    # Two figures that share nothing
    e = str(tmp_path / "e.mff")
    api.save_document(figure(), e)
    with pytest.raises(ValueError, match="don't share a past"):
        start(e)
    with pytest.raises(ValueError, match="isn't there"):
        start(str(tmp_path / "gone.mff"))


def test_history_off_refuses_and_a_changed_figure_is_combined_as_it_is(api, tmp_path):
    a, b = str(tmp_path / "a.mff"), str(tmp_path / "b.mff")
    d = figure()
    ident = api.save_document(d, a)["document_id"]
    c = copy.deepcopy(d)
    item(c, "a")["frame"][1] = 99
    api.save_document(c, b, False, a)
    got = api.history_combine_start({"doc": ident, "copy": b}, d, a)
    api.history("set_settings", {"changes": {"enabled": False}})
    res = api.history_combine_finish(got["token"], {}, d, a)
    with pytest.raises(HistoryError, match="History is off"):
        api.history_combined(got["token"], res["doc"], a)
    with pytest.raises(HistoryError, match="History is off"):
        api.history_combine_start({"doc": ident, "copy": b}, d, a)
    api.history("set_settings", {"changes": {"enabled": True}})
    # The editor's figure changed while the window was open: said, nothing done
    got = api.history_combine_start({"doc": ident, "copy": b}, d, a)
    changed = copy.deepcopy(d)
    item(changed, "c")["frame"][0] = 7
    with pytest.raises(ValueError, match="changed"):
        api.history_combine_finish(got["token"], {}, changed, a)


def test_pictures_from_the_other_side_are_in_the_cache_and_held(api, tmp_path, monkeypatch):
    from PIL import Image
    from mosaic import assets
    a, b = str(tmp_path / "a.mff"), str(tmp_path / "b.mff")
    d = figure()
    ident = api.save_document(d, a)["document_id"]
    png = tmp_path / "plot.png"
    Image.new("RGB", (40, 30), (10, 200, 10)).save(png)
    c = copy.deepcopy(d)
    [got_asset] = api.add_files([str(png)])
    c["assets"][got_asset["asset_id"]] = got_asset["asset"]
    c["pages"][0]["items"].append(model.picture_item(got_asset["asset_id"], got_asset["asset"], 10, 10))
    api.save_document(c, b, False, a)
    monkeypatch.setattr(assets, "_cache", assets.AssetCache(str(tmp_path / "fresh-cache")))   # (as if on another run)
    start = api.history_combine_start({"doc": ident, "copy": b}, d, a)
    new = api.history_combine_finish(start["token"], {}, d, a)["doc"]
    var = new["assets"][got_asset["asset_id"]]["variants"]["png"]
    assert assets.get_cache().has(var["sha256"], "png") and not model.validate(new)
    api.history_combined(start["token"], new, a)
    api.save_document(new, a)
    assert entries(api, ident)[0]["kind"] == "combine"
