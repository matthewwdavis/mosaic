"""Copy for other apps (app/copyout.py, export/selection.py, export/gvmlwriter.py): one clipboard
write with mosaic's own copy, PowerPoint's copied shapes, and a picture (PDF, SVG, PNG) cropped
to the objects, drawn only when asked for; mosaic's own windows still paste their objects."""
import io
import json
import os
import shutil
import struct
import sys
import zipfile

import numpy as np
import pikepdf
import pypdfium2 as pdfium
import pytest
from PIL import Image

from mosaic import assets, model
from mosaic.app.api import Api
from mosaic.app import clipboard as cb
from mosaic.app import copyout
from mosaic.export.gvmlwriter import write_gvml
from mosaic.export.run import export_document
from mosaic.export.selection import MAX_PIXELS, PNG_DPI, Selection
from mosaic.importers.gvml import import_shapes


def stroke(**kw):
    return {"color": "#2b6cb0", "width": 1.5, "dash": "solid", "cap": "round", "join": "round", "opacity": 1, **kw}


def textbox(i, frame, *lines):
    return {"id": i, "type": "shape", "geom": "rect", "textbox": True, "frame": frame, "rot": 0, "stroke": None, "fill": None,
            "text": {"paragraphs": [{"align": "l", "runs": [{"t": t, "font": "Helvetica", "size": 8, "bold": k == 0, "italic": False,
                                                             "color": "#000000", "kern": True}]} for k, t in enumerate(lines)],
                     "insets": [0, 0, 0, 0], "wrap": True, "anchor": "t", "autofit": "shape"}}


@pytest.fixture
def figure(fixtures, cache):
    """A page with a placed SVG plot, a star, a text box, a group (an arrow, an outlined line) and
    a rectangle elsewhere on the page."""
    doc = model.new_document("copy")
    page = doc["pages"][0]
    page["width"], page["height"] = 400.0, 300.0
    aid, asset, _ = assets.new_asset(fixtures["svg"], cache)
    doc["assets"][aid] = asset
    pic = model.picture_item(aid, asset, 20, 20)
    page["items"] = [
        pic,
        {"id": "star", "type": "shape", "geom": "star5", "frame": [150, 10, 50, 50], "rot": 20, "adj": {"adj": 0.3},
         "stroke": stroke(), "fill": {"color": "#e69f00"}},
        textbox("label", [150, 80, 120, 20], "Treated", "n = 12"),
        {"id": "grp", "type": "group", "items": [
            {"id": "arrow", "type": "line", "points": [[150, 120], [280, 150]], "stroke": stroke(), "arrow_start": None,
             "arrow_end": {"type": "triangle", "w": "med", "len": "med"}},
            {"id": "outlined", "type": "line", "points": [[20, 180], [120, 180]], "stroke": stroke(), "arrow_start": None,
             "arrow_end": None, "outline": {"color": "#ffffff", "width": 1}}]},
        {"id": "far", "type": "shape", "geom": "rect", "frame": [330, 250, 40, 30], "rot": 0, "fill": {"color": "#009e73"}, "stroke": None},
    ]
    return doc, pic["id"]


def test_the_picture_is_cropped_to_the_objects(figure, cache):
    doc, pic = figure
    sel = Selection(doc, 0, [pic, "star", "label"], cache=cache)
    assert sel.kinds() == ["shapes", "pdf", "png", "svg"]
    with pikepdf.open(io.BytesIO(sel.get("pdf"))) as pdf:
        assert len(pdf.pages) == 1
        x0, y0, x1, y1 = (float(v) for v in pdf.pages[0].mediabox)
    # From the plot's left edge (20) to the star's turned points (past 200), not the page's 400
    assert x0 == 0 and y0 == 0 and 175 < x1 - x0 < 200 and 80 < y1 - y0 < 100
    svg = sel.get("svg").decode()
    assert svg.lstrip().startswith("<?xml") or "<svg" in svg[:400]
    with Image.open(io.BytesIO(sel.get("png"))) as im:
        assert round(im.info["dpi"][0]) == PNG_DPI and im.mode == "RGBA"
        assert abs(im.size[0] - (x1 - x0) / 72 * PNG_DPI) <= 1 and abs(im.size[1] - (y1 - y0) / 72 * PNG_DPI) <= 1
        px = im.load()
        corner = px[im.size[0] - 1, im.size[1] - 1]
        assert corner[3] == 0   # (see-through around the objects)


def test_no_black_is_hidden_around_light_objects(cache):
    """The colour under the PNG's see-through pixels is the objects' own (alphableed.py), not the
    black PDFium leaves, which PowerPoint shows as grey edges round white shapes when it shrinks."""
    doc = model.new_document("light")
    doc["pages"][0]["items"] = [
        {"id": "box", "type": "shape", "geom": "rect", "frame": [10, 10, 50, 30], "rot": 0, "fill": {"color": "#ffffff"},
         "stroke": stroke(color="#e69f00", width=2)},
        {"id": "dot", "type": "shape", "geom": "ellipse", "frame": [100, 10, 30, 30], "rot": 0, "fill": {"color": "#ffffff"}, "stroke": None}]
    with Image.open(io.BytesIO(Selection(doc, 0, ["box", "dot"], cache=cache).get("png"))) as im:
        a = np.asarray(im)
    hidden = a[..., 3] == 0
    assert hidden.mean() > 0.2 and a[hidden][:, :3].mean() > 200


def test_a_thin_line_still_makes_a_picture(cache):
    doc = model.new_document("thin")
    line = {"id": "h", "type": "line", "points": [[10, 50], [110, 50]], "stroke": stroke(width=0.25), "arrow_start": None, "arrow_end": None}
    doc["pages"][0]["items"] = [line]
    sel = Selection(doc, 0, ["h"], cache=cache)
    with pikepdf.open(io.BytesIO(sel.get("pdf"))) as pdf:
        x0, y0, x1, y1 = (float(v) for v in pdf.pages[0].mediabox)
    assert y1 - y0 >= 3.0 and 99 < x1 - x0 < 101


def test_copied_pages_are_a_picture_of_the_first_page(figure, cache):
    doc, _ = figure
    sel = Selection(doc, 0, None, cache=cache)
    assert sel.kinds() == ["pdf", "png", "svg"]
    with pikepdf.open(io.BytesIO(sel.get("pdf"))) as pdf:
        assert [float(v) for v in pdf.pages[0].mediabox] == [0, 0, 400, 300]


def test_a_poster_size_selection_is_drawn_under_the_pixel_limit(cache):
    doc = model.new_document("poster")
    page = doc["pages"][0]
    page["width"], page["height"] = 3000.0, 4000.0
    page["items"] = [{"id": "big", "type": "shape", "geom": "rect", "frame": [0, 0, 3000, 4000], "rot": 0,
                      "fill": {"color": "#cccccc"}, "stroke": None}]
    sel = Selection(doc, 0, ["big"], cache=cache)
    dpi = sel.png_dpi()
    assert dpi < PNG_DPI and (3000 / 72 * dpi) * (4000 / 72 * dpi) <= MAX_PIXELS


def test_shapes_paste_back_as_they_were(figure, cache):
    """PowerPoint's copied shapes written, read back by mosaic's own reader of them."""
    doc, pic = figure
    page = doc["pages"][0]
    data, notes = write_gvml(doc, page, page["items"][:4], cache)
    z = zipfile.ZipFile(io.BytesIO(data))
    names = z.namelist()
    assert {"[Content_Types].xml", "_rels/.rels", "clipboard/drawings/drawing1.xml", "clipboard/drawings/_rels/drawing1.xml.rels",
            "clipboard/theme/theme1.xml"} <= set(names)
    drawing = z.read("clipboard/drawings/drawing1.xml").decode()
    assert "lockedCanvas" in drawing and "<p:" not in drawing and "nvPr" not in drawing
    # Pictures keep their SVG (PowerPoint keeps it when pasting: checked by hand, 2026-12-01)
    assert drawing.count("svgBlip") == 2 and any(n.endswith(".svg") for n in names)
    # A ready-made shape's adjustments all there (PowerPoint pastes nothing with only some)
    assert '<a:gd name="adj" fmla="val 30000"/><a:gd name="hf"' in drawing and 'name="vf"' in drawing
    assert any("an outline went in as exact pictures" in n for n in notes)
    items, _, report = import_shapes(data, cache=cache)
    kinds = [(it["type"], it.get("geom")) for it in items]
    assert kinds == [("picture", None), ("shape", "star5"), ("shape", "rect"), ("group", None)]
    star = items[1]
    assert star["frame"] == [150.0, 10.0, 50.0, 50.0] and round(star["rot"]) == 20 and abs(star["adj"]["adj"] - 0.3) < 1e-6
    assert star["fill"]["color"].lower() == "#e69f00"
    text = items[2]
    assert text["textbox"] and text["frame"][:2] == [150.0, 80.0]
    runs = [p["runs"][0] for p in text["text"]["paragraphs"]]
    assert [r["t"] for r in runs] == ["Treated", "n = 12"] and runs[0]["bold"] and not runs[1]["bold"] and runs[0]["size"] == 8
    group = items[3]
    arrow = group["items"][0]
    assert arrow["type"] == "line" and arrow["points"] == [[150.0, 120.0], [280.0, 150.0]] and arrow["arrow_end"]["type"] == "triangle"
    assert group["items"][1]["type"] == "picture"   # (the outlined line: an exact picture of itself)
    assert items[0]["frame"] == [20.0, 20.0, 100.0, 50.0]


def test_a_lone_picture_is_just_the_picture(figure, cache):
    doc, pic = figure
    data, _ = write_gvml(doc, doc["pages"][0], [doc["pages"][0]["items"][0]], cache)
    drawing = zipfile.ZipFile(io.BytesIO(data)).read("clipboard/drawings/drawing1.xml").decode()
    shapes = drawing.split("</a:grpSpPr>", 1)[1]
    assert shapes.startswith("<a:pic>") and "<a:grpSp>" not in shapes and "<a:sp>" not in shapes


@pytest.fixture
def fake(monkeypatch):
    monkeypatch.setenv("MOSAIC_FAKE_CLIPBOARD", "1")
    monkeypatch.setattr(cb, "_fake", None)
    return cb.backend()


def test_copy_writes_every_kind_and_draws_them_when_asked(figure, fake, cache, monkeypatch):
    doc, pic = figure
    monkeypatch.setattr("mosaic.export.selection.get_cache", lambda: cache)
    packet = {"items": doc["pages"][0]["items"][1:3], "assets": {}, "page": doc["pages"][0]["id"]}
    n = copyout.copy(fake, packet, doc, 0, ["star", "label"])
    assert n == fake.count()
    assert fake.available() == {"mosaic", "shapes", "pdf", "png", "svg"}   # (no text: not only text boxes)
    sel = copyout.last()
    assert sel.made == {}   # nothing drawn until an app asks
    # Another mosaic window pastes the objects, whatever else is offered
    kind, data = cb.plan(fake)
    assert kind == "objects" and json.loads(data) == packet
    assert cb.kinds(fake)["objects"] and cb.kinds(fake)["shapes"]
    assert sel.made == {}
    # Never mosaic's copy as text, for another app to paste a string of JSON
    assert fake.get("text") is None
    # An app asking draws it then (and only that)
    assert fake.get("shapes")[:2] == b"PK" and set(sel.made) == {"shapes"}
    assert fake.get("png")[:8] == b"\x89PNG\r\n\x1a\n"
    # Paste as picture in another window: the picture of the objects
    kind, (data, ext) = cb.plan(fake, "picture")
    assert kind == "picture" and ext == ".pdf" and data.startswith(b"%PDF")
    # Its own window's paste: still its own copy while it's the newest thing
    assert cb.plan(fake, own_count=n) == ("own", None)


def test_text_boxes_alone_go_as_their_text_too(figure, fake):
    doc, _ = figure
    page = doc["pages"][0]
    page["items"].append(textbox("second", [20, 250, 80, 10], "Control"))
    copyout.copy(fake, {"items": [], "assets": {}, "page": page["id"]}, doc, 0, ["label", "second"])
    assert fake.get("text") == "Treated\nn = 12\nControl"
    assert cb.plan(fake)[0] == "objects"   # (mosaic's own copy still wins in mosaic)


def test_copied_pages_offer_a_picture_not_shapes(figure, fake):
    doc, _ = figure
    copyout.copy(fake, {"pages": [doc["pages"][0]], "assets": {}}, doc, 0, None)
    assert fake.available() == {"mosaic", "pdf", "png", "svg"}


def test_older_copies_as_text_still_paste(fake):
    fake.put({"text": 'mosaic:{"items": [], "assets": {}}'})
    assert cb.plan(fake) == ("objects", '{"items": [], "assets": {}}')


def test_drawing_ahead_fills_in_the_kinds(figure, cache, monkeypatch):
    """With the system's clipboard the kinds are drawn ahead in the background (stand-in here)."""
    doc, _ = figure

    class Board:
        def __init__(self):
            self.n = 0

        def write(self, now, later):
            self.now, self.later = now, later
            self.n += 1
            return self.n

    monkeypatch.setattr(copyout, "AHEAD_AFTER", 0.0)
    board = Board()
    copyout.copy(board, {"items": []}, doc, 0, ["star"])
    sel = copyout.last()
    import time
    for _ in range(200):
        if set(sel.made) == {"shapes", "pdf", "png", "svg"}:
            break
        time.sleep(0.05)
    assert set(sel.made) == {"shapes", "pdf", "png", "svg"} and all(sel.made.values())
    assert board.later["pdf"]() is sel.made["pdf"]
    # A newer copy stops the older one's drawing ahead
    copyout.copy(board, {"items": []}, doc, 0, ["label"])
    assert sel.stopped and not copyout.last().stopped


# A made-up plot whose PDF and SVG copies R lays out apart (test_preview_export.py)
PLOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "preview_export")


def placed_plot(folder, cache):
    """The plot's own copies in `folder`, placed linked on a page its size."""
    for ext in ("svg", "pdf"):
        shutil.copyfile(os.path.join(PLOT, f"species_labels.{ext}"), folder / f"plot.{ext}")
    aid, asset, _ = assets.new_asset(str(folder / "plot.svg"), cache)
    doc = model.new_document("plot")
    page = doc["pages"][0]
    page["width"], page["height"] = asset["size_pt"]
    page["background"] = None
    doc["assets"][aid] = asset
    page["items"].append(model.picture_item(aid, asset, 0, 0))
    return doc, aid, page["items"][0]["id"]


def on_white(im):
    a = np.asarray(im.convert("RGBA"), dtype=float)
    return a[..., :3] * a[..., 3:] / 255 + 255 - a[..., 3:]


def drawn_pdf(data, scale=8):
    pdf = pdfium.PdfDocument(data)
    try:
        return on_white(pdf[0].render(scale=scale, fill_color=(0, 0, 0, 0)).to_pil())
    finally:
        pdf.close()


def media(data):
    """{extension: bytes} of the pictures in a PowerPoint file or a copy's shapes (one plot: one of each)."""
    z = zipfile.ZipFile(io.BytesIO(data))
    return {n.rsplit(".", 1)[1]: z.read(n) for n in z.namelist() if "/media/" in n}


@pytest.mark.parametrize("svg_copies", [False, True])
def test_each_kind_is_what_its_file_export_draws(tmp_path, fake, monkeypatch, svg_copies):
    """PDF and PNG from the plot's PDF copy, SVG and PowerPoint from its SVG copy, whichever the page
    shows (View > SVG copies): the same picture as the exported file, letter shapes included."""
    monkeypatch.setenv("MOSAIC_HOME", str(tmp_path / "home"))
    api, cache = Api(), assets.get_cache()
    api.prefs_set({"plot_preview_svg": svg_copies})
    doc, _, pic = placed_plot(tmp_path, cache)
    api.clipboard_copy({"items": []}, doc, 0, [pic])
    out = export_document(doc, str(tmp_path / "out"), ["pdf", "png", "svg", "pptx"], dpi=PNG_DPI, cache=cache)
    files = {f.rsplit(".", 1)[1]: open(f, "rb").read() for f in out["files"]}
    # (R's PDF leaves Helvetica out: a renderer's stand-in for it ends an italic label elsewhere)
    assert np.abs(drawn_pdf(fake.get("pdf")) - drawn_pdf(files["pdf"])).max() <= 8
    copied, exported = (on_white(Image.open(io.BytesIO(b))) for b in (fake.get("png"), files["png"]))
    assert copied.shape == exported.shape and np.abs(copied - exported).max() <= 8
    with pikepdf.open(io.BytesIO(fake.get("pdf"))) as pdf:
        fonts = [o for o in pdf.objects if isinstance(o, pikepdf.Dictionary) and o.get("/Type") == "/Font"]
        assert fonts and all("/FontDescriptor" in f or f.get("/Subtype") == "/Type0" for f in fonts)
    source = (tmp_path / "plot.svg").read_bytes()
    lengths = [part.split("'")[0] for part in source.decode().split("textLength='")[1:]]
    for svg in (fake.get("svg").decode(), files["svg"].decode()):   # (its texts at the SVG copy's widths)
        assert lengths and all(n in svg for n in lengths)
    shapes, slide = media(fake.get("shapes")), media(files["pptx"])
    assert shapes["svg"] == slide["svg"] == source and shapes["png"] == slide["png"]


def test_a_plot_saved_again_never_mixes_into_a_copy(tmp_path, fake, monkeypatch):
    """A copy is the figure as it was when copied, drawn before or after the plot's files change; the
    next copy is of the new files."""
    monkeypatch.setenv("MOSAIC_HOME", str(tmp_path / "home"))
    cache = assets.get_cache()
    doc, aid, pic = placed_plot(tmp_path, cache)
    copyout.copy(fake, {"items": []}, json.loads(json.dumps(doc)), 0, [pic])   # (as the editor sends it)
    first = copyout.last()
    ahead = {k: fake.get(k) for k in ("shapes", "pdf")}   # (drawn ahead; PNG and SVG not yet)
    # The plot made again: a blue block over its middle, in both copies
    svg = (tmp_path / "plot.svg").read_text(encoding="utf-8")
    (tmp_path / "plot.svg").write_text(svg.replace("</svg>", "<rect x='20' y='10' width='30' height='20' fill='#0000ff'/></svg>"),
                                       encoding="utf-8")
    with pikepdf.open(tmp_path / "plot.pdf", allow_overwriting_input=True) as pdf:
        pdf.pages[0].contents_add(b"q 0 0 1 rg 20 25 30 20 re f Q")
        pdf.save(tmp_path / "plot.pdf")
    assert sorted(assets.refresh_asset(doc["assets"][aid], cache, force=True)) == ["pdf", "svg"]

    def blue(png):
        a = np.asarray(Image.open(io.BytesIO(png)).convert("RGBA"), dtype=int)
        return ((a[..., 2] > 200) & (a[..., 0] < 50) & (a[..., 3] > 200)).mean() > 0.05

    assert not blue(fake.get("png")) and b"#0000ff" not in fake.get("svg")
    assert {k: fake.get(k) for k in ahead} == ahead
    copyout.copy(fake, {"items": []}, json.loads(json.dumps(doc)), 0, [pic])
    assert first.stopped and copyout.last() is not first
    assert blue(fake.get("png")) and b"#0000ff" in fake.get("svg") and b"#0000ff" in media(fake.get("shapes"))["svg"]
    assert blue(media(fake.get("shapes"))["png"]) and np.abs(drawn_pdf(fake.get("pdf")) - drawn_pdf(ahead["pdf"])).max() > 100


def test_dibv5_of_png():
    im = Image.new("RGBA", (3, 2), (0, 0, 0, 0))
    im.putpixel((0, 0), (255, 0, 0, 255))   # top left, red
    buf = io.BytesIO()
    im.save(buf, "PNG", dpi=(600, 600))
    dib = cb.dibv5_of_png(buf.getvalue())
    size, w, h, planes, bits, compression = struct.unpack_from("<IiiHHI", dib)
    assert (size, w, h, planes, bits, compression) == (124, 3, 2, 1, 32, 3)
    assert struct.unpack_from("<i", dib, 24)[0] == round(600 / 0.0254)
    pixels = dib[124:]
    assert len(pixels) == 3 * 2 * 4
    # Rows from the bottom up, BGRA: the top-left red pixel starts the second row stored
    assert pixels[12:16] == bytes([0, 0, 255, 255]) and pixels[0:4] == bytes([0, 0, 0, 0])


@pytest.mark.skipif(sys.platform != "darwin", reason="the Mac's pasteboard")
def test_mac_copy_promises_and_keeps_them(figure, cache, monkeypatch):
    """On a pasteboard of its own (never the user's): the own type written, the rest promised and
    drawn by the provider when asked."""
    pytest.importorskip("AppKit")
    doc, _ = figure
    name = f"io.github.me.mosaic.test.{os.getpid()}"
    mac = cb.MacClipboard(name)
    try:
        n = copyout.copy(mac, {"items": ["x"]}, doc, 0, ["star", "label"])
        assert n == mac.count()
        types = set(str(t) for t in mac._pb().types())
        assert {"io.github.me.mosaic.objects", "com.microsoft.Art--GVML-ClipFormat", "com.adobe.pdf", "public.svg-image",
                "public.png"} <= types
        assert "public.utf8-plain-text" not in types
        assert {"mosaic", "shapes", "pdf", "png", "svg"} <= mac.available()
        assert cb.plan(mac) == ("objects", '{"items":["x"]}')
        # Through the pasteboard and the provider (as another app asks), not mosaic's shortcut
        monkeypatch.setattr(cb, "_promised", lambda *a: None)
        assert bytes(mac._pb().dataForType_("com.adobe.pdf"))[:4] == b"%PDF"
        assert mac.get("shapes")[:2] == b"PK"
    finally:
        mac._pb().releaseGlobally()


@pytest.mark.skipif(sys.platform != "win32" or not os.environ.get("CI"), reason="the Windows clipboard, in CI only")
def test_windows_copy_promises_and_draws_on_paste(figure, cache, monkeypatch):
    doc, _ = figure
    page = doc["pages"][0]
    page["items"].append(textbox("second", [20, 250, 80, 10], "Control"))
    w = cb.WindowsClipboard()
    n = copyout.copy(w, {"items": ["x"]}, doc, 0, ["label", "second"])
    assert n is not None and n == w.count()
    assert {"mosaic", "shapes", "png", "svg", "text"} <= w.available()
    assert cb.plan(w) == ("objects", '{"items":["x"]}')
    # As another program pastes: through the clipboard, drawn by mosaic's clipboard window
    monkeypatch.setattr(cb, "_promised", lambda *a: None)
    assert w.get("shapes")[:2] == b"PK"
    assert w.get("svg").lstrip()[:5] in (b"<?xml", b"<svg ")
    assert w.get("text") == "Treated\nn = 12\nControl"
    with Image.open(io.BytesIO(w.get("png"))) as im:
        assert im.size[0] > 100 and round(im.info["dpi"][0]) == 600
    # The bitmap older programs read: mosaic's CF_DIBV5, and the CF_DIB Windows makes from it. Read
    # through ctypes, which lets go of Python's lock while Windows asks mosaic's clipboard window to
    # draw it (Pillow's ImageGrab holds it, so in the same process the request times out)
    w._open()
    try:
        v5, dib = w._bytes(w.CF_DIBV5), w._bytes(w.CF_DIB)
    finally:
        w.user32.CloseClipboard()
    assert v5 and struct.unpack_from("<I", v5)[0] == 124 and struct.unpack_from("<i", v5, 4)[0] > 100
    assert dib and struct.unpack_from("<i", dib, 4)[0] == struct.unpack_from("<i", v5, 4)[0]
    assert w.count() == n   # (drawing promised formats isn't a new copy)
