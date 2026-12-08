"""Character formatting in text: one model, paragraphs of runs, from the editor to every export.

The editor's side (runs changed over a range, the switches' rule, copying and pasting runs, a text
put in the editor and read back unchanged, the browser's own HTML read as it shows) is the self-test
part textmodel (selftest.js), run here in headless Chrome; the part textformat drives the whole of
it (every setting, selection and way of ending typing), in the full self-test (test_ui.py) and on
its own in the app's WebKit window (tools/selftest_parts.py --only textmodel textformat). Here: the
engine and the files draw every run as it says, a run's own "not bold" over a bold whole, and a
document keeps every run's settings through saving and opening.
"""
import importlib.util
import os
import zipfile

import pytest
from lxml import etree

from mosaic import docfile, model
from mosaic.export.run import export_document
from mosaic.resolve import DrawText, Resolver

HERE = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location("ui_selftest", os.path.join(HERE, "..", "tools", "ui_selftest.py"))
ui_selftest = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ui_selftest)
CHROME = ui_selftest.find_chrome()

# Every setting the editor shows, on its own run, and runs from before (explicit false, kerning, a
# swatch's colour, transparency) that must come through unchanged
RUNS = [
    {"t": "Plain ", "font": "Helvetica", "size": 6, "bold": False, "italic": False, "color": "#000000", "kern": True},
    {"t": "bold ", "font": "Helvetica", "size": 6, "bold": True},
    {"t": "italic ", "font": "Helvetica", "size": 6, "italic": True},
    {"t": "under ", "font": "Helvetica", "size": 6, "underline": True},
    {"t": "red ", "font": "Helvetica", "size": 6, "color": "#D55E00", "swatch": "swRed"},
    {"t": "big ", "font": "Helvetica", "size": 9},
    {"t": "x", "font": "Helvetica", "size": 6},
    {"t": "2", "font": "Helvetica", "size": 6, "baseline": 0.3},
    {"t": "i", "font": "Helvetica", "size": 6, "baseline": -0.25},
    {"t": " faint", "font": "Helvetica", "size": 6, "opacity": 0.5},
]


def text_doc():
    doc = model.new_document("runs")
    doc["swatches"] = [{"id": "swRed", "name": "Vermilion", "color": "#d55e00"}]
    doc["pages"][0]["items"] = [{"id": "t", "type": "shape", "geom": "rect", "textbox": True, "frame": [20, 20, 300, 30], "rot": 0,
                                 "stroke": None, "fill": None,
                                 "text": {"paragraphs": [{"align": "l", "runs": [dict(r) for r in RUNS]}], "insets": [0, 0, 0, 0],
                                          "wrap": False, "anchor": "t", "autofit": "shape"}}]
    return doc


def bold_face(run):
    return run.face.ref.weight >= 600


def italic_face(run):
    return bool(run.face.ref.italic or run.skew)


def test_the_engine_draws_every_run_as_it_says():
    item = text_doc()["pages"][0]["items"][0]
    runs = [run for p in Resolver({"assets": {}}).resolve(item).prims if isinstance(p, DrawText) for run in p.runs]
    by = {run.text.strip(): run for run in runs if run.text.strip()}
    assert bold_face(by["bold"]) and not bold_face(by["Plain"]) and not bold_face(by["italic"])
    assert italic_face(by["italic"]) and not italic_face(by["bold"])
    assert by["under"].underline and not by["Plain"].underline
    assert by["red"].color.lower() == "#d55e00" and by["Plain"].color == "#000000"
    assert by["big"].size == 9 and by["Plain"].size == 6
    # Raised and lowered: 2/3 of the size, above and below the baseline
    assert abs(by["2"].size - 4) < 1e-9 and abs(by["i"].size - 4) < 1e-9
    assert by["2"].y < by["x"].y < by["i"].y
    assert by["faint"].opacity == 0.5


def test_a_letter_not_bold_in_a_bold_label():
    """A bracket's label is bold as a whole; a run's own bold: false keeps that letter regular."""
    bracket = {"id": "b", "type": "bracket", "frame": [10, 10, 60, 13], "label": "***", "size": 8, "dir": "up", "tick": 4, "bold": True,
               "stroke": {"color": "#000000", "width": 0.5},
               "text": {"paragraphs": [{"runs": [{"t": "*"}, {"t": "*", "bold": False}, {"t": "*"}]}]}}
    runs = [run for p in Resolver({"assets": {}}).resolve(bracket).prims if isinstance(p, DrawText) for run in p.runs]
    looks = "".join(("B" if bold_face(run) else "-") * len(run.text) for run in runs)
    assert looks == "B-B"


def test_a_document_keeps_every_run_through_saving_and_opening(tmp_path):
    doc = text_doc()
    path = str(tmp_path / "runs.mff")
    docfile.save(doc, path)
    back = docfile.load(path)
    assert back["pages"][0]["items"][0]["text"]["paragraphs"][0]["runs"] == RUNS


def test_svg_and_powerpoint_write_every_run(cache, tmp_path):
    res = export_document(text_doc(), str(tmp_path / "runs"), ["svg", "pptx"], cache=cache)
    assert len(res["files"]) == 2
    # SVG: a text element per run, styled as the run
    svg = etree.parse(str(tmp_path / "runs.svg"))
    styles = {el.text.strip(): el.get("style") for el in svg.iter("{http://www.w3.org/2000/svg}text") if el.text and el.text.strip()}
    assert "font-weight:bold" in styles["bold"] and "font-weight:bold" not in styles["Plain"]
    assert "font-style:italic" in styles["italic"] and "font-style:italic" not in styles["bold"]
    assert "text-decoration:underline" in styles["under"] and "underline" not in styles["Plain"]
    assert "fill:#D55E00" in styles["red"] or "fill:#d55e00" in styles["red"]
    assert "font-size:9px" in styles["big"] and "font-size:4px" in styles["2"] and "fill-opacity:0.5" in styles["faint"]
    # PowerPoint: each run's own b, i, u, baseline, size and colour
    xml = zipfile.ZipFile(tmp_path / "runs.pptx").read("ppt/slides/slide1.xml").decode()
    root = etree.fromstring(xml.encode())
    ns = {"a": "http://schemas.openxmlformats.org/drawingml/2006/main"}
    runs = {r.findtext("a:t", namespaces=ns).strip(): r.find("a:rPr", ns) for r in root.iterfind(".//a:r", ns)
            if r.findtext("a:t", namespaces=ns).strip()}
    assert runs["bold"].get("b") == "1" and runs["Plain"].get("b") == "0"
    assert runs["italic"].get("i") == "1" and runs["bold"].get("i") == "0"
    assert runs["under"].get("u") == "sng" and runs["Plain"].get("u") is None
    assert runs["2"].get("baseline") == "30000" and runs["i"].get("baseline") == "-25000"
    assert runs["big"].get("sz") == "900" and runs["Plain"].get("sz") == "600"
    assert runs["red"].find("a:solidFill/a:srgbClr", ns).get("val").upper() == "D55E00"


@pytest.mark.skipif(CHROME is None, reason="Chrome isn't installed")
def test_editor_text_model(fixtures, tmp_path):
    """The self-test's part textmodel: the model's changes and the editor's conversion, in Chrome."""
    res = ui_selftest.run_selftest([fixtures["svg"]], CHROME, str(tmp_path / "shot.png"), str(tmp_path / "out"), budget=60000,
                                   only="textmodel")
    report = "\n".join(res["lines"] + res["errors"])
    assert res["done"], "self-test didn't finish:\n" + report
    assert not res["failed"], report
    assert sum(" PASS " in f" {line} " for line in res["lines"]) >= 10, report
