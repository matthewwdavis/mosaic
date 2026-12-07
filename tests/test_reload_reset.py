"""A picture whose file comes back at another size starts again at 100% of the new file (refresh.py's
take_new_file, the engine side of ui/js/reloadreset.js, used by `mosaic build` and scripts):
uncropped, unstretched, no crop shape, its top-left corner, turn, name, border and the rest kept,
and its old crop and scale kept in before_reload for Restore previous adjustments, which survives
saving and opening. A file back at the same size changes nothing, and documents from before
before_reload open and refresh as ever. The editor's side (Restore, undo, the size fields, Replace…)
is in the editor self-test (reloadResetChecks)."""
import os
import time

from mosaic import docfile, model
from mosaic.assets import get_cache, new_asset
from mosaic.refresh import refresh_document, source_size, take_new_file


def plot(path, width, height=50, colour="#336699"):
    path.write_text(f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}pt" height="{height}pt" '
                    f'viewBox="0 0 {width} {height}"><rect x="5" y="5" width="{width - 10}" height="{height - 10}" '
                    f'fill="{colour}"/></svg>')
    t = time.time() + width + height + len(colour)   # (a date of its own, as a file saved again has)
    os.utime(path, (t, t))


def adjusted_figure(tmp_path):
    """A document with one linked 100 x 50 pt plot, cropped, scaled 150% across and 120% down,
    turned, with a crop shape, a border and a name; and a second, untouched, at 100%."""
    plots = tmp_path / "Figures"
    plots.mkdir()
    plot(plots / "p.svg", 100)
    plot(plots / "q.svg", 60)
    doc = model.new_document("Fig")
    aid, asset, _ = new_asset(str(plots / "p.svg"), get_cache())
    bid, other, _ = new_asset(str(plots / "q.svg"), get_cache())
    doc["assets"].update({aid: asset, bid: other})
    pic = model.picture_item(aid, asset, 20, 30)
    pic.update({"crop": [0.1, 0.2, 0.1, 0.0], "frame": [20, 30, 100 * 0.8 * 1.5, 50 * 0.8 * 1.2], "rot": 15,
                "name": "Panel a", "mask": {"geom": "roundRect", "rounding": 0.2}, "border": {"color": "#000000", "width": 0.5},
                "alt": "A bar"})
    plain = model.picture_item(bid, other, 200, 30)
    group = {"id": "g1", "type": "group", "name": "", "items": [pic]}
    doc["pages"][0]["items"] += [group, plain]
    return doc, plots, pic["id"], plain["id"]


def find(doc, ident):
    return next(it for it in model.iter_items(doc["pages"][0]["items"]) if it["id"] == ident)


def test_a_file_back_at_another_size_resets_the_picture_and_keeps_the_rest(tmp_path):
    doc, plots, pid, qid = adjusted_figure(tmp_path)
    before = dict(find(doc, pid))
    plot(plots / "p.svg", 140, 70, "#993333")
    got = refresh_document(doc, str(tmp_path))
    assert got["changed"] == ["p.svg"]
    it = find(doc, pid)
    assert it["frame"] == [20, 30, 140, 70]                      # 100% of the new file, its top-left kept
    assert it["crop"] == [0.0, 0.0, 0.0, 0.0] and "mask" not in it
    for key in ("rot", "name", "border", "alt", "id", "asset", "page_index"):
        assert it[key] == before[key]
    assert doc["pages"][0]["items"][0]["type"] == "group" and doc["pages"][0]["items"][0]["items"][0] is it   # group and layer kept
    assert it["before_reload"] == {"size": [100, 50], "frame": [120.0, 48.0], "crop": [0.1, 0.2, 0.1, 0.0],
                                   "mask": {"geom": "roundRect", "rounding": 0.2}, "shown": [140, 70]}
    # The other picture, its file unchanged: as it was
    assert find(doc, qid)["frame"] == [200, 30, 60, 50] and "before_reload" not in find(doc, qid)


def test_a_file_back_at_the_same_size_keeps_the_adjustments(tmp_path):
    doc, plots, pid, _ = adjusted_figure(tmp_path)
    before = dict(find(doc, pid))
    plot(plots / "p.svg", 100, 50, "#993333")   # (saved again: new colour, same size)
    assert refresh_document(doc, str(tmp_path))["changed"] == ["p.svg"]
    it = find(doc, pid)
    assert [round(v, 9) for v in it["frame"]] == [round(v, 9) for v in before["frame"]]
    assert it["crop"] == before["crop"] and it["mask"] == before["mask"] and "before_reload" not in it


def test_a_picture_at_100_percent_gets_the_new_size_with_nothing_to_restore(tmp_path):
    doc, plots, _, qid = adjusted_figure(tmp_path)
    plot(plots / "q.svg", 90, 40)
    refresh_document(doc, str(tmp_path))
    it = find(doc, qid)
    assert it["frame"] == [200, 30, 90, 40] and "before_reload" not in it


def test_the_file_changing_again_replaces_the_record(tmp_path):
    doc, plots, pid, _ = adjusted_figure(tmp_path)
    plot(plots / "p.svg", 140, 70)
    refresh_document(doc, str(tmp_path))
    plot(plots / "p.svg", 140, 70, "#000000")   # same size again: the reset picture stays as it is, the record goes
    refresh_document(doc, str(tmp_path))
    it = find(doc, pid)
    assert it["frame"] == [20, 30, 140, 70] and "before_reload" not in it


def test_the_record_survives_saving_and_opening_and_old_documents_open(tmp_path):
    doc, plots, pid, _ = adjusted_figure(tmp_path)
    old = str(tmp_path / "old.mff")
    docfile.save(doc, old)   # (from before: no before_reload anywhere)
    reopened = docfile.load(old)
    assert all("before_reload" not in it for it in model.iter_items(reopened["pages"][0]["items"]))
    assert not model.validate(reopened)
    plot(plots / "p.svg", 140, 70)
    refresh_document(reopened, str(tmp_path))
    record = find(reopened, pid)["before_reload"]
    path = str(tmp_path / "new.mff")
    docfile.save(reopened, path)
    again = docfile.load(path)
    assert find(again, pid)["before_reload"] == record and find(again, pid)["frame"] == [20, 30, 140, 70]


def test_take_new_file_by_itself():
    # A zoom inset keeps its place and scale (it follows its box)
    inset = {"type": "picture", "frame": [0, 0, 200, 100], "crop": [0.2, 0.2, 0.2, 0.2], "inset": {"box": "b"}}
    assert not take_new_file(inset, [100, 50], [200, 100])
    assert inset["frame"] == [0, 0, 400, 200] and inset["crop"] == [0.2, 0.2, 0.2, 0.2] and "before_reload" not in inset
    # Within 0.001 pt is the same size
    pic = {"type": "picture", "frame": [5, 6, 150, 75], "crop": [0, 0, 0, 0]}
    assert not take_new_file(pic, [100, 50], [100.0004, 50])
    assert pic["frame"][2] > 149.9 and "before_reload" not in pic
    # A multi-page PDF: the size of the page shown
    asset = {"size_pt": [100, 50], "page_sizes": [[100, 50], [300, 200]]}
    assert source_size(asset, 1) == [300, 200] and source_size(asset, 0) == [100, 50] and source_size(asset, 7) == [100, 50]
    assert source_size({"size_pt": [10, 20]}, 0) == [10, 20]
    # A stretched picture, uncropped: reset, its per-axis scale kept to restore
    pic = {"type": "picture", "frame": [5, 6, 150, 50], "crop": [0, 0, 0, 0], "rot": 90}
    assert take_new_file(pic, [100, 50], [80, 60])
    assert pic["frame"] == [5, 6, 80, 60] and pic["rot"] == 90
    assert pic["before_reload"] == {"size": [100, 50], "frame": [150, 50], "crop": [0, 0, 0, 0], "shown": [80, 60]}
