"""What a copy gives other apps: the copied objects drawn as one picture cropped to them (PDF,
SVG and PNG), and as PowerPoint's own copied shapes (gvmlwriter.py); or for copied pages, the
first page as a picture of the whole page.

Each is drawn the first time it's asked for and then kept. Objects are laid out among the
rest of their page (an area fill finds its lines there), then moved together so the picture
starts at their top-left corner; nothing is cut at the page's edge. The PNG is 600 dpi with its
resolution recorded (so it pastes at its true size) and see-through around the objects, its
hidden colour filled from the visible pixels next to it (alphableed.py), as PowerPoint and
PDFium otherwise show the black stored there as grey edges when they shrink it. A selection too
big for 600 dpi (a poster) is drawn at the resolution that keeps it under MAX_PIXELS.

Each kind draws a placed plot from the copy the file export of that kind uses (SourceResolver): the
PDF and the PNG from its PDF copy, the SVG and PowerPoint's shapes from its SVG copy, whichever of
the two the page shows. The document is taken as it was when copied, its files by their SHA-256, so
a plot saved again afterwards doesn't change a copy already made, drawn yet or not.
"""
from __future__ import annotations

import io
import math
import threading

from ..assets import AssetCache, SourceResolver, get_cache
from ..geometry import Matrix
from ..plottext import with_lifts
from ..resolve import DrawGroup, Resolved, Resolver
from .run import _on_page

PNG_DPI = 600.0
MAX_PIXELS = 60_000_000   # (a 600 dpi PNG of a whole A4 page is 35 million)
MIN_SIDE_PT = 3.0          # pikepdf's smallest page side: a thin line sits centred in a picture this big
KINDS = ("shapes", "pdf", "png", "svg")   # in the order they're drawn ahead of being asked for


def pick(items: list[dict], ids: set[str]) -> list[dict]:
    """The page's objects with these ids, in the page's stacking order, looking into groups
    (objects picked inside one while working in it)."""
    out = []
    for it in items:
        if it.get("id") in ids:
            out.append(it)
        elif it.get("type") == "group":
            out += pick(it.get("items", []), ids)
    return out


def text_of(items: list[dict]) -> str | None:
    """Text boxes' text (one paragraph a line, boxes one after another); None unless every
    object copied is a text box."""
    if not items or not all(it.get("type") == "shape" and it.get("textbox") for it in items):
        return None
    lines = []
    for it in items:
        for p in (it.get("text") or {}).get("paragraphs", []):
            lines.append("".join(r.get("t", "") for r in p.get("runs", [])))
    text = "\n".join(lines).strip("\n")
    return text or None


class Selection:
    """Objects of one page (ids), or a whole page (ids None), drawn for the clipboard."""

    def __init__(self, doc: dict, page_index: int, ids: list[str] | None, cache: AssetCache | None = None,
                 doc_dir: str | None = None, fonts=None):
        self.doc = doc
        self.page_index = page_index
        self.ids = ids
        self.cache = cache or get_cache()
        self.doc_dir = doc_dir
        self.fonts = fonts
        self.lock = threading.RLock()   # one drawing at a time (the background and an app asking)
        self.made: dict[str, bytes | None] = {}
        self.stopped = False   # (a newer copy: drawing ahead stops)
        self.notes: list[str] = []
        self._laid_out = None
        self._drawn = None

    def drawn(self) -> dict:
        """The document as drawn: plots without the texts lifted out of them (plottext.py)."""
        with self.lock:
            if self._drawn is None:
                self._drawn = with_lifts(self.doc, self.cache)
            return self._drawn

    def kinds(self) -> list[str]:
        """What other apps can be given: PowerPoint's shapes for objects, never for whole pages."""
        page = self.doc["pages"][self.page_index]
        if self.ids is None:
            return [k for k in KINDS if k != "shapes"]
        return list(KINDS) if any(not it.get("hidden") for it in pick(page.get("items", []), set(self.ids))) else []

    def get(self, kind: str) -> bytes | None:
        with self.lock:
            if kind not in self.made:
                self.made[kind] = getattr(self, "_" + kind)()
            return self.made[kind]

    # Laying out ---------------------------------------------------------------------------

    def _layout(self):
        """(the picture's page, its laid-out objects, the document as drawn)."""
        if self._laid_out is None:
            doc = self.drawn()
            page = doc["pages"][self.page_index]
            res = Resolver(doc, self.fonts)
            if self.ids is None:
                laid = [r for r in res.resolve_page(page) if _on_page(r.bbox, page)]
                self._laid_out = (page, laid, doc)
            else:
                res.use_page(page.get("items", []))
                rs = [res.resolve(it) for it in pick(page.get("items", []), set(self.ids)) if not it.get("hidden")]
                rs = [r for r in rs if r.prims and r.bbox]
                if not rs:
                    self._laid_out = (None, [], doc)
                else:
                    x0, y0 = min(r.bbox[0] for r in rs), min(r.bbox[1] for r in rs)
                    x1, y1 = max(r.bbox[2] for r in rs), max(r.bbox[3] for r in rs)
                    w, h = max(x1 - x0, MIN_SIDE_PT), max(y1 - y0, MIN_SIDE_PT)
                    x0, y0 = x0 - (w - (x1 - x0)) / 2, y0 - (h - (y1 - y0)) / 2
                    move = Matrix(1.0, 0.0, 0.0, 1.0, -x0, -y0)
                    laid = [Resolved(r.item_id, prims=[DrawGroup(r.prims, 1.0, matrix=move)], bbox=(0, 0, w, h)) for r in rs]
                    clip_page = {"id": "clipboard", "name": "", "width": w, "height": h, "background": None, "items": []}
                    self._laid_out = (clip_page, laid, doc)
        return self._laid_out

    # The kinds ----------------------------------------------------------------------------

    def _pdf(self) -> bytes | None:
        from .pdfwriter import PdfWriter
        page, laid, doc = self._layout()
        if page is None:
            return None
        src = SourceResolver(doc, self.cache, self.doc_dir)
        w = PdfWriter(src, title=(doc.get("meta") or {}).get("title", ""))
        w.add_page(page, laid)
        # The fonts placed PDFs lack (R's pdf() leaves out Helvetica) embedded, as the PDF export and
        # the page's own drawing have them: left out, a stand-in ended an italic label 0.12 pt short
        w.finish(embed_fonts=True)
        buf = io.BytesIO()
        w.pdf.save(buf, compress_streams=True, recompress_flate=False, deterministic_id=True)
        w.close_sources()
        self.notes += w.warnings + src.notes
        return buf.getvalue()

    def _svg(self) -> bytes | None:
        from .svgwriter import SvgWriter
        page, laid, doc = self._layout()
        if page is None:
            return None
        src = SourceResolver(doc, self.cache, self.doc_dir)
        w = SvgWriter(src)
        data = w.page(page, laid)
        self.notes += w.warnings + src.notes
        return data

    def png_dpi(self) -> float:
        page, _, _ = self._layout()
        if page is None:
            return PNG_DPI
        area_in = float(page["width"]) / 72.0 * float(page["height"]) / 72.0
        return min(PNG_DPI, math.floor(math.sqrt(MAX_PIXELS / max(area_in, 1e-9))))

    def _png(self) -> bytes | None:
        import numpy as np
        from PIL import Image

        from ..alphableed import clean_arrays
        from . import raster
        pdf = self.get("pdf")
        if pdf is None:
            return None
        page, _, _ = self._layout()
        dpi = self.png_dpi()
        im = raster.render_pdf_bytes(pdf, dpi, transparent=page.get("background") is None)[0]
        if im.mode == "RGBA":
            arr = np.asarray(im)
            color, alpha = arr[..., :3], arr[..., 3]
            cleaned, _, _ = clean_arrays(color, alpha)
            if cleaned is not color:
                im = Image.fromarray(np.dstack([cleaned, alpha]), "RGBA")
        buf = io.BytesIO()
        im.save(buf, "PNG", dpi=(dpi, dpi), compress_level=3)
        return buf.getvalue()

    def _shapes(self) -> bytes | None:
        from .gvmlwriter import write_gvml
        if self.ids is None:
            return None
        doc = self.drawn()
        page = doc["pages"][self.page_index]
        items = pick(page.get("items", []), set(self.ids))
        if not any(not it.get("hidden") for it in items):
            return None
        data, notes = write_gvml(doc, page, items, self.cache, self.doc_dir, self.fonts)
        self.notes += notes
        return data


__all__ = ["Selection", "pick", "text_of", "KINDS", "PNG_DPI", "MAX_PIXELS"]
