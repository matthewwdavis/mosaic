"""A plot saved as both PDF and SVG is shown on the page from the copy its PDF export uses, so what
the editor shows is what's exported (canvas.previewVariant). R lays the two out a little
differently: in tests/data/preview_export (made by its make_fixture.R) the italic "P. coccineus"
is about 0.6 pt wider in R's PDF than in its SVG, so it runs into a dashed line that, in the SVG,
stands clear of it. The editor self-test's "previewexport" part checks the same in the browser,
against the exports' own files."""
import os
import re
import urllib.error
import urllib.request

import numpy as np
import pytest
from PIL import Image

from mosaic import assets, model
from mosaic.app.api import Api
from mosaic.app.server import start_server
from mosaic.assets import SourceResolver, get_cache
from mosaic.export.run import export_document

HERE = os.path.dirname(os.path.abspath(__file__))
FIX = os.path.join(HERE, "data", "preview_export")
SVG, PDF = os.path.join(FIX, "species_labels.svg"), os.path.join(FIX, "species_labels.pdf")
SCALE = 16   # pixels per point the drawings are compared at
# Where only the labels are drawn (points from the top left): right of the y axis, above the x axis
LABELS_X, LABELS_BOTTOM = 18.5, 39.5


def ink_gap(im: Image.Image, px_per_pt: float) -> float:
    """Points from the longest label's right edge to the red dashed line's left edge (negative: the
    label runs into it). Black ink and red ink are told apart by colour, half-covered pixels counting."""
    a = np.asarray(im.convert("RGBA"), dtype=float) / 255.0
    alpha, r, g, b = a[..., 3], a[..., 0], a[..., 1], a[..., 2]
    dark = alpha * (1 - np.maximum(np.maximum(r, g), b))   # black text, over red or nothing
    red = alpha * (r - np.maximum(g, b))
    ys, xs = np.nonzero(red > 0.5)
    line_left = xs.min() / px_per_pt
    dark[int(LABELS_BOTTOM * px_per_pt):, :] = 0
    dark[:, :int(LABELS_X * px_per_pt)] = 0
    ys, xs = np.nonzero(dark > 0.5)
    text_right = (xs.max() + 1) / px_per_pt
    return line_left - text_right


def svg_gap() -> float:
    """The same gap in R's SVG, from its numbers: svglite fits each text to its textLength."""
    s = open(SVG, encoding="utf-8").read()
    x, length = map(float, re.search(r"<text x='([\d.]+)'[^>]*textLength='([\d.]+)px'[^>]*>P\. coccineus", s).groups())
    lx, w = map(float, re.search(r"<line x1='([\d.]+)'[^>]*stroke-width: ([\d.]+);[^>]*dasharray", s).groups())
    return (lx - w / 2) - (x + length)


@pytest.fixture
def placed(tmp_path, monkeypatch):
    """The fixture placed at 100% on a page its own size, and the editor's server."""
    monkeypatch.setenv("MOSAIC_HOME", str(tmp_path / "home"))
    cache = get_cache()
    aid, asset, _ = assets.new_asset(SVG, cache)
    doc = model.new_document("preview")
    page = doc["pages"][0]
    page["width"], page["height"] = asset["size_pt"]
    page["background"] = None
    doc["assets"][aid] = asset
    page["items"].append(model.picture_item(aid, asset, 0, 0))
    srv = start_server(Api(), 0)
    yield doc, aid, asset, cache, srv
    srv.shutdown()


def test_the_fixture_shows_the_difference():
    import pypdfium2 as pdfium
    doc = pdfium.PdfDocument(PDF)
    tp = doc[0].get_textpage()
    text = tp.get_text_range()
    i = text.index("P. coccineus")
    pdf_width = tp.get_charbox(i + len("P. coccineus") - 1, loose=True)[2] - tp.get_charbox(i, loose=True)[0]
    doc.close()
    svg_width = float(re.search(r"textLength='([\d.]+)px'[^>]*>P\. coccineus", open(SVG, encoding="utf-8").read()).group(1))
    assert 0.4 < pdf_width - svg_width < 0.9, (pdf_width, svg_width)
    assert svg_gap() > 0.25, "in the SVG the label stands clear of the line"


def test_each_export_draws_the_copy_the_page_shows(placed):
    doc, aid, asset, cache, srv = placed
    assert sorted(asset["variants"]) == ["pdf", "svg"]
    src = SourceResolver(doc, cache)
    # PDF (and the PNG, TIFF, JPEG and EPS drawn from it) use the PDF copy; SVG export its SVG
    assert src.for_pdf(aid)[0] == "pdf" and src.for_svg(aid)[0] == "svg"
    # "Export from" picks one copy for every export
    assert src.for_svg(aid, "pdf")[0] == "svg" and "converted PDF to SVG" in src.notes[-1]
    # The editor picks in the same order as the PDF export (canvas.previewVariant, for_pdf)
    js = open(os.path.join(HERE, "..", "mosaic", "ui", "js", "canvas.js"), encoding="utf-8").read()
    body = js[js.index("  previewVariant(asset, it) {"):]
    body = body[:body.index("\n  },")]
    py = open(os.path.join(HERE, "..", "mosaic", "assets.py"), encoding="utf-8").read()
    order = re.search(r'kind = self\._pick\(asset_id, \(([^)]*)\), override\)\n        path = self\.file\(asset_id, kind\)\n'
                      r'        sha = ', py).group(1)
    assert '["pdf", "svg", "png", "tiff", "jpeg"]' in body
    assert order.replace(" ", "") == '"pdf","svg","png","tiff","jpeg"'


def test_the_editors_drawing_matches_the_png_and_pdf_exports(placed, tmp_path):
    doc, aid, asset, cache, srv = placed
    sha = asset["variants"]["pdf"]["sha256"]
    # What the editor shows of it at a zoom that asks for 16 px a point (canvas.previewUrl)
    with urllib.request.urlopen(srv.url + f"asset/{sha}.pdf?page=0&scale={SCALE}") as r:
        (tmp_path / "preview.png").write_bytes(r.read())
    shown = ink_gap(Image.open(tmp_path / "preview.png"), SCALE)
    out = export_document(doc, str(tmp_path / "out"), ["pdf", "png"], dpi=72 * SCALE, cache=cache)
    png = next(f for f in out["files"] if f.endswith(".png"))
    exported = ink_gap(Image.open(png), SCALE)
    import pypdfium2 as pdfium
    pdf = pdfium.PdfDocument(next(f for f in out["files"] if f.endswith(".pdf")))
    exported_pdf = ink_gap(pdf[0].render(scale=SCALE, fill_color=(0, 0, 0, 0)).to_pil(), SCALE)
    pdf.close()
    print(f"gaps: shown {shown:.3f}, PNG {exported:.3f}, PDF {exported_pdf:.3f}, SVG {svg_gap():.3f} pt")
    assert abs(shown - exported) < 0.1 and abs(shown - exported_pdf) < 0.1, (shown, exported, exported_pdf)
    # ...where the label runs into the line, which the SVG would have shown clear of it
    assert exported < 0 and svg_gap() - exported > 0.4, (exported, svg_gap())


def test_zoomed_in_only_the_part_in_view_is_drawn_sharper(placed, tmp_path):
    """Past PREVIEW_PIXELS the editor asks for the part of a PDF in view (canvas.previewDetail):
    the same pixels as that part of the whole drawing, and a box that isn't one is refused."""
    doc, aid, asset, cache, srv = placed
    sha = asset["variants"]["pdf"]["sha256"]
    get = lambda q: urllib.request.urlopen(srv.url + f"asset/{sha}.pdf?page=0&scale=4{q}").read()  # noqa: E731
    (tmp_path / "whole.png").write_bytes(get(""))
    (tmp_path / "part.png").write_bytes(get("&clip=8,8,40,32"))
    whole = np.asarray(Image.open(tmp_path / "whole.png").convert("RGBA"), dtype=int)
    part = np.asarray(Image.open(tmp_path / "part.png").convert("RGBA"), dtype=int)
    assert part.shape == (96, 128, 4)
    assert np.abs(part - whole[32:128, 32:160]).max() <= 8
    for bad in ("&clip=1,2,3", "&clip=10,0,5,5", "&clip=a,b,c,d", "&clip=nan,0,5,5"):
        with pytest.raises(urllib.error.HTTPError) as err:
            get(bad)
        assert err.value.code == 400
