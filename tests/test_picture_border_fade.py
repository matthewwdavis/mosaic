"""A faded picture's border fading with it (border.fade, 2026-12-24, "it would be a nice option"): off by default, so a
picture's transparency fades only the picture, as before; ticked, the picture, its border and the outline round that are
faded as one layer (resolve._picture), so the picture doesn't show darker under the half of the border over its edge. The
same in every export, PowerPoint's and copy-out's exact picture, and cropped or turned pictures; Compare and Combine see
and carry it."""
import copy
import io
import zipfile

from lxml import etree
from PIL import Image

from mosaic import assets, model
from mosaic.app.figurecombine import merge
from mosaic.app.figurediff import changes
from mosaic.export.gvmlwriter import write_gvml
from mosaic.export.run import export_document
from mosaic.resolve import DrawGroup, DrawPicture, Resolver, flat_prims, picture_border

BORDER = {"color": "#000000", "width": 4.0}
OUTLINE = {"color": "#ff0000", "width": 2.0}


def placed(fixtures, cache, **kw):
    doc = model.new_document("f")
    aid, asset, _ = assets.new_asset(fixtures["png"], cache)
    doc["assets"][aid] = asset
    pic = model.picture_item(aid, asset, 30, 30) | {"id": "pf", "border": dict(BORDER), "outline": dict(OUTLINE), "opacity": 0.5, **kw}
    page = doc["pages"][0]
    page["width"], page["height"], page["background"] = 140.0, 100.0, "#ffffff"
    page["items"] = [pic]
    return doc, pic


def test_off_by_default_only_the_picture_fades(fixtures, cache):
    doc, pic = placed(fixtures, cache)
    prims = Resolver(doc).resolve(pic).prims
    assert isinstance(prims[0], DrawPicture) and prims[0].opacity == 0.5
    assert all(not isinstance(p, DrawGroup) or p.opacity == 1.0 for p in prims[1:])


def test_ticked_all_three_fade_as_one_layer(fixtures, cache):
    doc, pic = placed(fixtures, cache, border={**BORDER, "fade": True})
    prims = Resolver(doc).resolve(pic).prims
    assert len(prims) == 1 and isinstance(prims[0], DrawGroup) and prims[0].opacity == 0.5
    assert prims[0].meta["role"] == "faded with its border"
    inner = prims[0].prims
    assert isinstance(inner[0], DrawPicture) and inner[0].opacity == 1.0   # (faded once, by the group)
    # The border and outline inside it, drawn as they are without the tick
    plain = picture_border({**pic, "border": BORDER})
    assert [type(p).__name__ for p in inner[1:]] == [type(p).__name__ for p in plain]
    assert sum(1 for p in flat_prims(inner) if p.meta.get("role") == "outline") == sum(1 for p in flat_prims(plain) if p.meta.get("role") == "outline")


def test_nothing_changes_unfaded_or_without_a_border(fixtures, cache):
    doc, pic = placed(fixtures, cache, border={**BORDER, "fade": True})
    r = Resolver(doc)
    # Not faded: drawn exactly as without the tick
    assert repr(r.resolve({**pic, "opacity": 1.0}).prims) == repr(r.resolve({**pic, "opacity": 1.0, "border": BORDER}).prims)
    # No border (only a picture's border carries the key): the picture faded alone
    bare = {k: v for k, v in pic.items() if k != "border"}
    prims = r.resolve(bare).prims
    assert len(prims) == 1 and isinstance(prims[0], DrawPicture) and prims[0].opacity == 0.5


def test_cropped_and_turned(fixtures, cache):
    doc, pic = placed(fixtures, cache, border={**BORDER, "fade": True}, mask={"geom": "ellipse"}, rot=30.0)
    prims = Resolver(doc).resolve(pic).prims
    assert len(prims) == 1 and prims[0].opacity == 0.5
    clipped = prims[0].prims[0]
    assert isinstance(clipped, DrawGroup) and clipped.meta["role"] == "clipped" and clipped.prims[0].opacity == 1.0


def _pixel(path, x, y, k=2):
    return Image.open(path).convert("RGB").getpixel((int(x * k), int(y * k)))


def test_every_export(fixtures, cache, tmp_path):
    for name, fade in (("alone", False), ("together", True)):
        doc, pic = placed(fixtures, cache, border={**BORDER, **({"fade": True} if fade else {})})
        export_document(doc, str(tmp_path / name), ["pdf", "svg", "png", "pptx"], dpi=144, transparent=False)
    x, y, w, h = pic["frame"]
    # PNG (drawn from the PDF): the border's outer half, off the picture, black alone and mid grey together; its inner half,
    # over the picture, the same grey as the outer half when faded as one (the picture not showing through darker)
    outer, inner = (x + w / 2, y - 1.5), (x + w / 2, y + 1.5)
    assert _pixel(tmp_path / "alone.png", *outer) == (0, 0, 0)
    a, b = _pixel(tmp_path / "together.png", *outer), _pixel(tmp_path / "together.png", *inner)
    assert all(120 <= v <= 135 for v in a) and a == b
    # The outline round it faded too: pink, not red
    assert _pixel(tmp_path / "alone.png", x + w / 2, y - 3.5) == (255, 0, 0)
    r, g, bl = _pixel(tmp_path / "together.png", x + w / 2, y - 3.5)
    assert r == 255 and 120 <= g <= 135 and 120 <= bl <= 135
    # SVG: one faded group round picture, border and outline; the picture itself not faded again
    root = etree.parse(str(tmp_path / "together.svg")).getroot()
    groups = [g for g in root.iter("{http://www.w3.org/2000/svg}g") if g.get("opacity") == "0.5"]
    assert len(groups) == 1
    inside = list(groups[0].iter())
    assert any(el.tag.endswith("image") or (el.get("class") or "").startswith("fa-p") for el in inside[1:])   # (the picture, inlined or not)
    assert any("stroke:#ff0000" in (el.get("style") or "") for el in inside)
    assert not any(el.get("opacity") for el in inside[1:] if el.get("opacity") not in (None, "1"))
    # PowerPoint: the exact picture of it (a border is never PowerPoint's own) drawn faded as one
    with zipfile.ZipFile(tmp_path / "together.pptx") as z:
        pngs = [Image.open(io.BytesIO(z.read(n))).convert("RGBA") for n in z.namelist() if n.startswith("ppt/media/") and n.endswith(".png")]
        svgs = [z.read(n) for n in z.namelist() if n.startswith("ppt/media/") and n.endswith(".svg")]
    assert any(b'opacity="0.5"' in s and b"stroke:#ff0000" in s for s in svgs)
    assert not any((255, 0, 0, 255) in {c for _, c in (p.getcolors(1 << 20) or [])} for p in pngs)   # (no red at full strength)
    # Copy for PowerPoint (copy-out): the same
    data, _ = write_gvml(doc, doc["pages"][0], [pic], cache)
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        assert any(b'opacity="0.5"' in z.read(n) and b"stroke:#ff0000" in z.read(n) for n in z.namelist() if n.endswith(".svg"))


def test_compare_and_combine(fixtures, cache):
    doc, pic = placed(fixtures, cache)
    ticked = pic | {"border": {**BORDER, "fade": True}}
    assert changes(pic, ticked) == ["restyled"]
    # Combine: ticked on the other side, it comes in
    mine, theirs = copy.deepcopy(doc), copy.deepcopy(doc)
    theirs["pages"][0]["items"] = [ticked]
    got = merge(copy.deepcopy(doc), mine, theirs)["doc"]
    assert got["pages"][0]["items"][0]["border"] == {**BORDER, "fade": True}
