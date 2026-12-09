"""Export names only the formats it writes, and names its files the same way in every format:
a PNG export says nothing about a PDF (it's drawn from one made in memory, which used to show
as "Finishing the PDF (fonts)" and "embedded fonts the placed PDFs lacked"), and several pages
can go to one PDF or to a PDF for each page, named as the PNGs are."""
import os
import shutil

import pikepdf

from mosaic import assets, docfile, model
from mosaic.cli import main as cli_main
from mosaic.export.run import export_document
from mosaic.progress import Progress


class Watched(Progress):
    """A Progress that notes each step."""
    def __init__(self):
        super().__init__()
        self.steps = []

    def step(self, label):
        self.steps.append(label)
        super().step(label)


def r_plot(path):
    """A plot as R's pdf() writes it: Type1 Helvetica with no font program, which mosaic supplies."""
    src = pikepdf.new()
    page = src.add_blank_page(page_size=(80, 30))
    font = src.make_indirect(pikepdf.Dictionary(Type=pikepdf.Name.Font, Subtype=pikepdf.Name.Type1,
                                                BaseFont=pikepdf.Name.Helvetica, Encoding=pikepdf.Name.WinAnsiEncoding))
    page.obj.Resources = pikepdf.Dictionary(Font=pikepdf.Dictionary(F1=font))
    page.obj.Contents = src.make_stream(b"BT /F1 12 Tf 5 10 Td (Copy) Tj ET")
    src.save(path)
    return str(path)


def figure(cache, tmp_path, fixtures=None, n_pages=3):
    """Pages named as figures, each with a description and the R plot; with fixtures, an SVG-only
    plot on the first page too (drawn by converting it)."""
    doc = model.new_document("Main figures")
    doc["pages"] = [model.new_page(f"Fig {i + 1} field and physiology" if i == 0 else f"Fig {i + 1}") for i in range(n_pages)]
    aid, asset, _ = assets.new_asset(r_plot(tmp_path / "rplot.pdf"), cache)
    doc["assets"][aid] = asset
    for i, page in enumerate(doc["pages"]):
        page["alt"] = f"Figure {i + 1} in words"
        page["items"].append(model.picture_item(aid, asset, 10, 10))
    if fixtures:
        only = tmp_path / "svg_only"
        only.mkdir()
        svg = shutil.copy(fixtures["svg"], only / "lone.svg")   # (a copy, with no PDF beside it)
        sid, sasset, _ = assets.new_asset(str(svg), cache, use_siblings=False)
        assert "pdf" not in sasset["variants"]
        doc["assets"][sid] = sasset
        doc["pages"][0]["items"].append(model.picture_item(sid, sasset, 100, 10))
    return doc


def said(res, p):
    return p.steps + res["warnings"] + res["notes"]


def test_a_png_export_says_nothing_about_a_pdf(cache, tmp_path, fixtures):
    p = Watched()
    res = export_document(figure(cache, tmp_path, fixtures), str(tmp_path / "out" / "main_figures_v8"), ["png"], dpi=72,
                          cache=cache, progress=p)
    assert all(f.endswith(".png") for f in res["files"]) and len(res["files"]) == 3
    everything = said(res, p)
    assert not any("the PDF" in t or "to PDF" in t or "PDF," in t for t in everything), everything
    assert "Preparing page 2 of 3 for PNG" in p.steps and "Preparing fonts for PNG" in p.steps
    assert "Finishing the PDF (fonts)" not in p.steps
    # What it did is still said, for the PNGs
    assert "used fonts the placed PDFs lacked to draw the PNG: Helvetica" in res["notes"]
    assert any(n.endswith(": converted its SVG to draw the PNG") for n in res["warnings"])


def test_several_raster_formats_are_named_together(cache, tmp_path):
    p = Watched()
    res = export_document(figure(cache, tmp_path, n_pages=1), str(tmp_path / "fig"), ["png", "tiff"], dpi=72, cache=cache,
                          progress=p)
    assert "Preparing fonts for PNG and TIFF" in p.steps
    assert res["notes"] == ["used fonts the placed PDFs lacked to draw the PNG and TIFF: Helvetica"]


def test_with_a_pdf_exported_it_says_so(cache, tmp_path, fixtures):
    p = Watched()
    res = export_document(figure(cache, tmp_path, fixtures), str(tmp_path / "fig"), ["pdf", "png"], dpi=72, cache=cache,
                          progress=p)
    assert "Building the PDF, page 2 of 3" in p.steps and "Finishing the PDF (fonts)" in p.steps
    assert "embedded fonts the placed PDFs lacked: Helvetica" in res["notes"]
    assert any(n.endswith(": converted SVG to PDF (no PDF copy found)") for n in res["warnings"])


def test_png_names_are_the_chosen_name_then_the_pages(cache, tmp_path):
    res = export_document(figure(cache, tmp_path), str(tmp_path / "main_figures_v8"), ["png", "pdf"], dpi=72, cache=cache)
    assert [os.path.basename(f) for f in res["files"]] == [
        "main_figures_v8_01_Fig_1_field_and_physiology.png", "main_figures_v8_02_Fig_2.png", "main_figures_v8_03_Fig_3.png",
        "main_figures_v8.pdf"]


def test_a_separate_pdf_for_each_page_named_as_the_pngs_are(cache, tmp_path):
    p = Watched()
    res = export_document(figure(cache, tmp_path), str(tmp_path / "main_figures_v8"), ["pdf", "png"], dpi=72, cache=cache,
                          progress=p, separate_pdfs=True)
    names = [os.path.basename(f) for f in res["files"]]
    pdfs = [n for n in names if n.endswith(".pdf")]
    assert pdfs == ["main_figures_v8_01_Fig_1_field_and_physiology.pdf", "main_figures_v8_02_Fig_2.pdf", "main_figures_v8_03_Fig_3.pdf"]
    assert [n[:-4] for n in names if n.endswith(".png")] == [n[:-4] for n in pdfs]
    assert not os.path.exists(tmp_path / "main_figures_v8.pdf")
    for i, path in enumerate(f for f in res["files"] if f.endswith(".pdf")):
        with pikepdf.open(path) as pdf:
            assert len(pdf.pages) == 1
            assert str(pdf.docinfo["/Subject"]) == f"Figure {i + 1} in words"   # its own page's description
            form = next(iter(pdf.pages[0].Resources.XObject.values()))
            assert "/FontFile3" in form.Resources.Font.F1.FontDescriptor   # fonts supplied in each
    assert "Building PDF 2 of 3" in p.steps and "Writing PDF 3 of 3" in p.steps
    assert "Preparing page 1 of 3 for PNG" in p.steps   # (the PNGs' drawing isn't "the PDF")
    assert not any("the PDF" in s for s in p.steps)
    assert res["notes"] == ["embedded fonts the placed PDFs lacked: Helvetica"]
    assert p.state()["fraction"] > 0.99


def test_one_pdf_with_every_page_stays_the_default(cache, tmp_path):
    res = export_document(figure(cache, tmp_path), str(tmp_path / "fig"), ["pdf"], cache=cache)
    assert [os.path.basename(f) for f in res["files"]] == ["fig.pdf"]
    with pikepdf.open(res["files"][0]) as pdf:
        assert len(pdf.pages) == 3


def test_a_single_page_is_one_pdf_either_way(cache, tmp_path):
    res = export_document(figure(cache, tmp_path, n_pages=1), str(tmp_path / "fig"), ["pdf"], cache=cache, separate_pdfs=True)
    assert [os.path.basename(f) for f in res["files"]] == ["fig.pdf"]


def test_the_command_line_writes_separate_pdfs(cache, tmp_path, capsys):
    path = str(tmp_path / "main_figures.mff")
    docfile.save(figure(cache, tmp_path, n_pages=2), path, cache)
    assert cli_main(["export", path, "-f", "pdf", "--separate-pdfs", "-o", str(tmp_path / "out" / "fig")]) == 0
    assert sorted(os.listdir(tmp_path / "out")) == ["fig_01_Fig_1_field_and_physiology.pdf", "fig_02_Fig_2.pdf"]
