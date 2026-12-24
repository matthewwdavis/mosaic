"""The outline round a picture's border (2026-12-24: ticked, it was kept but the page never drew it): the engine draws
it as it draws a rectangle's outline round the same line, for every Sides and Gaps choice, round a crop shape too; the
editor gets that drawing in the frame's own points (Api.picture_border); and every export, Check, Compare and
PowerPoint have it."""
import io
import re
import zipfile

import pytest
from lxml import etree
from PIL import Image

from mosaic import assets, model
from mosaic.app.api import Api
from mosaic.app.figurediff import changes
from mosaic.export.gvmlwriter import write_gvml
from mosaic.export.preflight import preflight
from mosaic.export.run import export_document
from mosaic.geometry import DrawPath
from mosaic.resolve import DrawGroup, Resolver, flat_prims, picture_border

TYPES = ["outside", "outside_gaps", "outside_only", "outside_only_gaps", "inside", "inside_gaps", "both", "both_filled"]
CUSTOM = {"geom": "custom", "path": {"subpaths": [{"w": 100, "h": 100, "cmds": [["M", 50, 0], ["L", 100, 100], ["L", 0, 100], ["Z"]]}]}}


def picture(**kw):
    return {"id": "p", "type": "picture", "asset": "a", "frame": [20.0, 30.0, 80.0, 50.0], "rot": 0.0,
            "border": {"color": "#000000", "width": 1.0}, **kw}


def twin(pic):
    """A rectangle (or the crop's shape) with the picture's border as its line and the same outline"""
    mk = pic.get("mask") or {"geom": "rect"}
    return {"id": "t", "type": "shape", "frame": pic["frame"], "rot": pic.get("rot", 0.0), "flip_h": pic.get("flip_h", False),
            "flip_v": pic.get("flip_v", False), "fill": None, "stroke": {"cap": "flat", "join": "miter", **pic["border"]},
            "outline": pic.get("outline"), **{k: v for k, v in mk.items() if k in ("geom", "adj", "rounding", "path")}}


def look(prims):
    """What a drawing is: each part's kind, role, colours, widths and fading, its clips, and where it reaches"""
    out = []
    for p in prims:
        if isinstance(p, DrawGroup):
            out.append(("group", round(p.opacity, 6), len(p.clip or []), look(p.prims)))
        elif isinstance(p, DrawPath):
            s, f, bb = p.stroke, p.fill, p.path.bbox()
            out.append(("path", p.meta.get("role"), s and (s.color, round(s.width, 6), s.opacity, s.cap, s.join),
                        f and (f.color, f.opacity), bb and tuple(round(v, 3) for v in bb)))
    return out


@pytest.mark.parametrize("dash", ["solid", "dash", "sysDot"])
@pytest.mark.parametrize("kind", TYPES)
def test_drawn_as_a_rectangles_outline_round_the_same_line(kind, dash):
    pic = picture(border={"color": "#000000", "width": 1.5, "dash": dash}, outline={"color": "#ffffff", "width": 1, "opacity": 1, "type": kind})
    drawn = picture_border(pic)
    assert any(p.meta.get("role") == "outline" for p in flat_prims(drawn))
    assert look(drawn) == look(Resolver({"assets": {}}).resolve(twin(pic)).prims)


@pytest.mark.parametrize("mask", [{"geom": "ellipse"}, {"geom": "roundRect", "rounding": 0.3}, CUSTOM])
@pytest.mark.parametrize("kind", ["outside_only", "inside", "both_filled"])
def test_round_the_shape_its_cropped_to(mask, kind):
    pic = picture(mask=mask, rot=25.0, outline={"color": "#d55e00", "width": 0.5, "opacity": 0.5, "type": kind})
    assert look(picture_border(pic)) == look(Resolver({"assets": {}}).resolve(twin(pic)).prims)


def test_the_pictures_drawing_has_it_over_the_picture(fixtures, cache):
    doc = model.new_document("b")
    aid, asset, _ = assets.new_asset(fixtures["png"], cache)
    doc["assets"][aid] = asset
    pic = model.picture_item(aid, asset, 20, 30) | {"border": {"color": "#000000", "width": 1}, "outline": {"color": "#ffffff", "width": 1}, "opacity": 0.5}
    prims = Resolver(doc).resolve(pic).prims
    assert prims[0].opacity == 0.5 and look(prims[1:]) == look(picture_border(pic))   # (the picture faded, not its border)
    # No border, no outline: an outline left over draws nothing
    assert Resolver(doc).resolve({k: v for k, v in pic.items() if k != "border"}).prims[1:] == []


def test_the_editor_gets_it_in_the_frames_own_points():
    api = Api()
    pic = picture(rot=30.0, flip_h=True, outline={"color": "#ffffff", "width": 1})
    got = api.picture_border(pic)
    assert got["bbox"] == pytest.approx((-1.5, -1.5, 81.5, 51.5))   # (the border's half and the outline round the frame)
    assert 'stroke:#ffffff;stroke-width:3' in got["svg"] and 'stroke:#000000;stroke-width:1' in got["svg"]
    # Where it is and how it's turned don't change it: the editor draws it in the frame
    assert api.picture_border({**pic, "frame": [0, 0, 80, 50], "rot": 0, "flip_h": False})["svg"] == got["svg"]
    # Cropped to a shape: round that, with its clip's ids its own
    inside = api.picture_border({**pic, "mask": {"geom": "ellipse"}, "outline": {"color": "#ffffff", "width": 1, "type": "inside"}})
    assert 'id="p-border-' in inside["svg"] and "url(#p-border-" in inside["svg"]
    assert api.picture_border({**pic, "border": None}) == {"svg": "", "bbox": None}


def every_format(fixtures, cache, tmp_path):
    doc = model.new_document("b")
    aid, asset, _ = assets.new_asset(fixtures["png"], cache)
    doc["assets"][aid] = asset
    page = doc["pages"][0]
    page["width"], page["height"], page["background"] = 140.0, 100.0, "#ffffff"
    pic = model.picture_item(aid, asset, 30, 30) | {"id": "pb", "border": {"color": "#000000", "width": 2}, "outline": {"color": "#ff0000", "width": 2}}
    page["items"] = [pic]
    export_document(doc, str(tmp_path / "b"), ["pdf", "svg", "png", "pptx"], dpi=144, transparent=False)
    return doc, pic


def test_every_export_has_it(fixtures, cache, tmp_path):
    doc, pic = every_format(fixtures, cache, tmp_path)
    x, y, w, h = pic["frame"]
    # SVG: a red band under the black line
    styles = [el.get("style") or "" for el in etree.parse(str(tmp_path / "b.svg")).iter() if isinstance(el.tag, str)]
    assert any("stroke:#ff0000" in s and "stroke-width:6" in s for s in styles)
    # PNG: red just outside the border, black on it
    im = Image.open(tmp_path / "b.png").convert("RGB")
    k = 2   # (144 dpi)
    assert im.getpixel((int((x + w / 2) * k), int((y - 2) * k))) == (255, 0, 0)
    assert im.getpixel((int((x + w / 2) * k), int(y * k))) == (0, 0, 0)
    # PDF: the red drawn
    assert re.search(rb"1 0 0 RG", b"".join(_pdf_streams(tmp_path / "b.pdf")))
    # PowerPoint: a picture of it (PowerPoint hasn't got a border's outline), its SVG and PNG with the band
    with zipfile.ZipFile(tmp_path / "b.pptx") as z:
        svgs = [z.read(n) for n in z.namelist() if n.startswith("ppt/media/") and n.endswith(".svg")]
        pngs = [Image.open(io.BytesIO(z.read(n))).convert("RGBA") for n in z.namelist() if n.startswith("ppt/media/") and n.endswith(".png")]
    assert any(b"stroke:#ff0000" in s for s in svgs)
    assert any((255, 0, 0, 255) in {c for _, c in (p.getcolors(1 << 20) or [])} for p in pngs)
    # Copy for PowerPoint (copy-out): the same exact picture
    data, notes = write_gvml(doc, doc["pages"][0], [pic], cache)
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        assert any(b"stroke:#ff0000" in z.read(n) for n in z.namelist() if n.endswith(".svg"))
    assert any("a border went in as exact pictures" in n for n in notes)


def _pdf_streams(path):
    import pikepdf
    with pikepdf.open(path) as pdf:
        out = []
        for page in pdf.pages:
            out.append(page.obj.Contents.read_bytes() if not isinstance(page.obj.Contents, pikepdf.Array) else b"".join(c.read_bytes() for c in page.obj.Contents))
            for xo in (page.obj.get("/Resources", {}).get("/XObject", {}) or {}).values():
                if xo.get("/Subtype") == "/Form":
                    out.append(xo.read_bytes())
        return out


def test_check_and_compare_count_it(fixtures, cache):
    doc = model.new_document("b")
    aid, asset, _ = assets.new_asset(fixtures["png"], cache)
    doc["assets"][aid] = asset
    pic = model.picture_item(aid, asset, 30, 30) | {"name": "Photo", "border": {"color": "#000000", "width": 0.5}, "outline": {"color": "#ffffff", "width": 0.1}}
    doc["pages"][0]["items"] = [pic]
    # Check: a thin outline round a border is a thin band, as round a line
    assert any(f["message"] == "Photo: its outline is 0.10 pt (below 0.25 pt)" for f in preflight(doc, {"pages": [0]})["items"])
    # Compare: an outline put on, changed or taken off restyles the picture
    plain = {k: v for k, v in pic.items() if k != "outline"}
    assert changes(plain, pic) == ["restyled"]
    assert changes(pic, pic | {"outline": {**pic["outline"], "type": "inside"}}) == ["restyled"]
