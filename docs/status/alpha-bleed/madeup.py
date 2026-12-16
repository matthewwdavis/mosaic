"""The pictures in docs/alpha-bleed.md, from a made-up figure (15 Dec 2026; the first ones were
from a real figure): birch leaves and white fades, and a white label box over a row of pale blue
cells, each saved as R's cairo_pdf saves a picture (its colour and a separate soft mask, black
under the see-through pixels). "Before" is that PDF as placed, which export embedded unchanged;
"after" is the cleaned copy export embeds now (alphableed.clean_pdf). PNG export draws with PDFium,
as here.

    python docs/status/alpha-bleed/madeup.py OUT_FOLDER     (writes the pictures there)
"""
import os
import sys
import tempfile
import zlib

import numpy as np
import pikepdf
from pikepdf import Name
from PIL import Image, ImageDraw, ImageFilter

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(HERE))))
from render import pdfium_page, quartz_page   # noqa: E402
from mosaic import alphableed                  # noqa: E402

SS = 4     # drawn this many times larger, then shrunk: soft edges
ZOOM = 4   # pictures this many times their drawing's units in pixels: large pictures drawn small, as a
           # figure's are (PDFium's shrinking is what mixes the hidden black in)


def picture(w, h, draw):
    """An RGBA picture (w x h units, ZOOM px each), drawn by draw(ImageDraw, scale) on a see-through
    ground; black under every fully see-through pixel, as Cairo and PowerPoint leave it."""
    im = Image.new("RGBA", (w * ZOOM * SS, h * ZOOM * SS), (0, 0, 0, 0))
    draw(ImageDraw.Draw(im), ZOOM * SS)
    im = im.resize((w * ZOOM, h * ZOOM), Image.LANCZOS)
    a = np.asarray(im).copy()
    a[a[..., 3] == 0, :3] = 0
    return a


def leaf(fill, vein):
    def draw(d, s):
        # A birch leaf: a pale pointed oval with toothed edges, no outline (its edge is where the
        # hidden black shows), a stalk and veins
        pts = []
        for i in range(73):
            t = i / 72 * 2 * np.pi
            r = 1 + 0.05 * (i % 2)
            pts.append(((95 + 72 * np.cos(t) * r * (1 + 0.2 * np.cos(t))) * s, (60 + 40 * np.sin(t) * r) * s))
        d.polygon(pts, fill=fill)
        d.line([(175 * s, 60 * s), (196 * s, 60 * s)], fill=fill, width=6 * s)
        d.line([(40 * s, 60 * s), (170 * s, 60 * s)], fill=vein, width=3 * s)
        for k in range(5):
            x = (60 + k * 20) * s
            d.line([(x, 60 * s), (x + 16 * s, 36 * s)], fill=vein, width=2 * s)
            d.line([(x, 60 * s), (x + 16 * s, 84 * s)], fill=vein, width=2 * s)
    return picture(200, 120, draw)


def fade():
    """A white fade: white, see-through to the left, over a leaf's tip."""
    a = np.zeros((120, 200, 4), np.uint8)
    a[..., :3] = 255
    a[..., 3] = np.clip(np.linspace(-60, 255, 200), 0, 255).astype(np.uint8)[None, :]
    a[a[..., 3] == 0, :3] = 0
    return a


def label_box():
    def draw(d, s):
        d.rounded_rectangle([4 * s, 4 * s, 116 * s, 76 * s], radius=10 * s, fill=(255, 255, 255, 255))
    return picture(120, 80, draw)


def cells():
    def draw(d, s):
        for k in range(8):
            x = (6 + k * 50) * s
            d.rounded_rectangle([x, 8 * s, x + 44 * s, 70 * s], radius=8 * s, fill=(190, 222, 245, 255),
                                outline=(60, 110, 60, 255), width=3 * s)
            d.ellipse([x + 14 * s, 44 * s, x + 30 * s, 60 * s], fill=(214, 160, 80, 255))
    return picture(406, 80, draw)


def add_image(pdf, rgba):
    h, w, _ = rgba.shape
    img = pikepdf.Stream(pdf, zlib.compress(np.ascontiguousarray(rgba[..., :3]).tobytes()))
    img.Type, img.Subtype, img.Width, img.Height = Name.XObject, Name.Image, w, h
    img.BitsPerComponent, img.ColorSpace, img.Filter = 8, Name.DeviceRGB, Name.FlateDecode
    m = pikepdf.Stream(pdf, zlib.compress(np.ascontiguousarray(rgba[..., 3]).tobytes()))
    m.Type, m.Subtype, m.Width, m.Height = Name.XObject, Name.Image, w, h
    m.BitsPerComponent, m.ColorSpace, m.Filter = 8, Name.DeviceGray, Name.FlateDecode
    img.SMask = pdf.make_indirect(m)
    return pdf.make_indirect(img)


def figure(path):
    """Page 1: three leaves in a row (the middle one with a white fade over its tip), drawn small as
    in a figure. Page 2: a white label box over a row of cells."""
    pdf = pikepdf.new()
    leaves = [leaf((206, 232, 200, 255), (120, 170, 110, 255)), leaf((205, 228, 245, 255), (110, 170, 215, 255)),
              leaf((250, 214, 170, 255), (215, 140, 70, 255))]
    names = {f"/L{i}": add_image(pdf, a) for i, a in enumerate(leaves)}
    names["/F"] = add_image(pdf, fade())
    page = pdf.add_blank_page(page_size=(180, 70))
    page.Resources = pikepdf.Dictionary(XObject=pikepdf.Dictionary({k: v for k, v in names.items()}))
    ops = []
    for i in range(3):
        ops.append(f"q 50 0 0 30 {8 + i * 58} 25 cm /L{i} Do Q")
    ops.append("q 25 0 0 30 91 25 cm /F Do Q")
    page.Contents = pdf.make_stream(" ".join(ops).encode())
    page2 = pdf.add_blank_page(page_size=(210, 50))
    page2.Resources = pikepdf.Dictionary(XObject=pikepdf.Dictionary({"/C": add_image(pdf, cells()), "/B": add_image(pdf, label_box())}))
    page2.Contents = pdf.make_stream(b"q 203 0 0 40 3 5 cm /C Do Q q 30 0 0 20 70 24 cm /B Do Q")
    pdf.save(path)


def sheet(images, gap=10, cols=None):
    cols = cols or len(images)
    w, h = images[0].size
    rows = (len(images) + cols - 1) // cols
    out = Image.new("RGB", (w * cols + gap * (cols - 1), h * rows + gap * (rows - 1)), (255, 0, 255))
    for i, im in enumerate(images):
        out.paste(im, ((i % cols) * (w + gap), (i // cols) * (h + gap)))
    return out


def main(out):
    os.makedirs(out, exist_ok=True)
    tmp = tempfile.mkdtemp()
    before, after = os.path.join(tmp, "before.pdf"), os.path.join(tmp, "after.pdf")
    figure(before)
    print("cleaned:", alphableed.clean_pdf(before, after))
    for s in (1, 2, 6):
        pb, pa = pdfium_page(before, 0, s), pdfium_page(after, 0, s)
        qb, qa = quartz_page(before, 0, s), quartz_page(after, 0, s)
        # rows PDFium, Quartz; columns before, after
        sheet([pb, pa, qb, qa], cols=2).save(f"{out}/b_sheet_{s}x.png")
        d = np.abs(np.asarray(qb).astype(int) - np.asarray(qa).astype(int)).max()
        q = np.asarray(qa).astype(int)
        fringe = {k: int(((q.min(axis=2) >= 235) & (np.asarray(p).astype(int).max(axis=2) <= q.min(axis=2) - 40)).sum())
                  for k, p in (("before", pb), ("after", pa))}
        print(f"{s}x Quartz before vs after, largest difference: {d}; PDFium fringe pixels (Quartz white, PDFium 40+ darker): {fringe}")
        if s == 6:
            # One leaf, the middle one, close up: PDFium before, PDFium after, Quartz
            box = (int(64 * s), int(13 * s), int(118 * s), int(47 * s))
            sheet([im.crop(box).resize((450, 312), Image.NEAREST) for im in (pb, pa, qa)]).save(f"{out}/leaf_zoom_6x.png")
    # The label box over the cells at 6x: PDFium before, PDFium after, Quartz
    box = (60 * 6, 0, 110 * 6, 50 * 6)
    sheet([im.crop(box) for im in (pdfium_page(before, 1, 6), pdfium_page(after, 1, 6), quartz_page(after, 1, 6))]).save(
        f"{out}/page2_zoom.png")
    # The PNG export at 600 dpi (PDFium draws it): before on top, after below
    s = 600 / 72
    sheet([pdfium_page(before, 0, s), pdfium_page(after, 0, s)], cols=1).save(f"{out}/png_export_600dpi_before_after.png")
    # The editor at 6x: the leaf's SVG copy (an RGBA PNG, drawn whole by WebKit), then the PDF previews
    # before and after (PDFium)
    leafpng = os.path.join(tmp, "leaf.png")
    Image.fromarray(leaf((205, 228, 245, 255), (110, 170, 215, 255))).save(leafpng)
    html = os.path.join(tmp, "leaf.html")
    with open(html, "w") as fh:
        fh.write(f'<html><body style="margin:0;background:#fff"><img src="leaf.png" style="width:{50 * 6}px;height:{30 * 6}px"></body></html>')
    shot = os.path.join(tmp, "webkit.png")
    os.system(f'"{sys.executable}" "{os.path.join(HERE, "wksnap.py")}" "{html}" "{shot}" {50 * 6} {30 * 6}')
    box = (int(66 * 6), int(15 * 6), int(116 * 6), int(45 * 6))
    wk = Image.open(shot).convert("RGB").resize((50 * 6, 30 * 6))
    sheet([wk] + [pdfium_page(p, 0, 6).crop(box) for p in (before, after)]).save(f"{out}/canvas_webkit_vs_pdfium_6x.png")


if __name__ == "__main__":
    main(sys.argv[1])
