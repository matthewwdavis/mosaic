"""Local HTTP server: the editor UI, asset previews and JSON-RPC, on 127.0.0.1 only.

Every URL carries a random token so other programs on the machine can't read through it.
The server itself (the token, the editor's files, the calls) is the shared library's
(_labapp/server.py); this adds what is mosaic's: previews of placed files and the theme.
"""
from __future__ import annotations

import os
import threading

from .._labapp import server as _shared
from ..assets import PDFIUM_LOCK, get_cache

UI_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "ui")
_preview_lock = threading.Lock()


def render_pdf_preview(path: str, page: int, scale: float, out: str, clip: tuple | None = None) -> None:
    """A PDF page drawn as a PNG at `scale` x 72 dpi; with `clip` (x0, y0, x1, y1: points from the
    page's top left), only that part of it."""
    import pypdfium2 as pdfium
    with PDFIUM_LOCK:
        doc = pdfium.PdfDocument(path)
        try:
            pg = doc[page]
            crop = (0, 0, 0, 0)
            if clip:
                w, h = pg.get_size()
                x0, y0, x1, y1 = (min(max(v, 0.0), lim) for v, lim in zip(clip, (w, h, w, h)))
                crop = (x0, h - max(y1, y0 + 1), w - max(x1, x0 + 1), y0)   # (pdfium's: off the left, bottom, right, top)
            im = pg.render(scale=scale, crop=crop, fill_color=(0, 0, 0, 0), may_draw_forms=False).to_pil()
            im.save(out + ".tmp.png", "PNG", compress_level=1)
        finally:
            doc.close()
    os.replace(out + ".tmp.png", out)


class Handler(_shared.Handler):
    server_version = "mosaic"
    ui_dir = UI_DIR

    def ui_body(self, path: str, body: bytes) -> bytes:
        if path == os.path.join(UI_DIR, "index.html"):
            # The chosen theme's colours, there from the first paint (no flash of another theme)
            body = body.replace(b'<style id="theme-vars"></style>',
                                f'<style id="theme-vars">{self.server.api.theme_css()}</style>'.encode("utf-8"))
        return body

    def get(self, rest: str, query: dict) -> bool:
        if rest.startswith("asset/"):
            self._asset(rest[6:], query)
            return True
        if rest.startswith("sides/"):
            self._side_page(rest[6:], query)
            return True
        return False

    def _side_page(self, rest: str, query: dict) -> None:
        """sides/<session>/<side>/<page index>?w=<px>: a page of one of the states of a figure the
        editor holds to compare or combine (figuresides.py), drawn about that wide."""
        parts = rest.split("/")
        try:
            token, side, index = parts[0], parts[1], int(parts[2])
            px = int(query.get("w", ["480"])[0])
        except (IndexError, ValueError):
            return self._send(400, b"bad page", "text/plain")
        try:
            out = self.server.api.history_side_png(token, side, index, px)
        except KeyError:
            return self._send(404, b"closed", "text/plain")
        if not out:
            return self._send(404, b"no page", "text/plain")
        self._send(200, out, "image/png", cache=True)   # (the web view keeps nothing on disk: pywebview's private mode)

    def _asset(self, name: str, query: dict) -> None:
        cache = get_cache()
        sha, _, ext = name.partition(".")
        if len(sha) != 64 or not all(c in "0123456789abcdef" for c in sha):
            return self._send(400, b"bad asset", "text/plain")
        kind = {"pdf": "pdf", "svg": "svg", "png": "png", "jpg": "jpeg", "tif": "tiff"}.get(ext)
        src = cache.path(sha, kind) if kind else None
        if not src or not os.path.exists(src):
            return self._send(404, b"missing", "text/plain")
        if kind == "pdf":
            try:
                page = int(query.get("page", ["0"])[0])
                scale = min(max(float(query.get("scale", ["2"])[0]), 0.25), 16.0)
            except ValueError:
                return self._send(400, b"bad page or scale", "text/plain")
            if not 0 <= page < 100000 or scale != scale:   # (scale != scale: not a number)
                return self._send(400, b"bad page or scale", "text/plain")
            # (the part of the page in view, zoomed past what the whole page is drawn at: canvas.previewDetail)
            clip = None
            if "clip" in query:
                try:
                    clip = tuple(float(v) for v in query["clip"][0].split(","))
                except ValueError:
                    clip = ()
                if len(clip) != 4 or not all(-1e6 < v < 1e6 for v in clip) or clip[2] <= clip[0] or clip[3] <= clip[1]:
                    return self._send(400, b"bad clip", "text/plain")
            # (drawn as exported: from the copy with the colour under see-through pixels cleaned,
            # and with the fonts it leaves out embedded, as the PDF export embeds them; "b1" and
            # "f1" keep previews drawn before each from being used)
            part = f".c{'_'.join(f'{v:g}' for v in clip)}" if clip else ""
            out = cache.derived(f"{sha}.p{page}.s{scale:g}{part}.b1.f1", ".png")
            with _preview_lock:
                if not os.path.exists(out):
                    from ..alphableed import VERSION, cleaned
                    from ..export.pdffix import with_fonts
                    clean = cleaned(cache, sha, "pdf", src)[1]
                    render_pdf_preview(with_fonts(cache, f"{sha}.{VERSION}", clean), page, scale, out, clip)
            with open(out, "rb") as fh:
                return self._send(200, fh.read(), "image/png", cache=True)
        if kind == "tiff":
            out = cache.derived(sha + ".view", ".png")
            with _preview_lock:   # (two requests for one picture at once: made once)
                if not os.path.exists(out):
                    from PIL import Image
                    with Image.open(src) as im:
                        im.save(out + ".tmp.png", "PNG")
                    os.replace(out + ".tmp.png", out)
            with open(out, "rb") as fh:
                return self._send(200, fh.read(), "image/png", cache=True)
        ctype = {"svg": "image/svg+xml", "png": "image/png", "jpeg": "image/jpeg"}[kind]
        with open(src, "rb") as fh:
            self._send(200, fh.read(), ctype, cache=True)


class AppServer(_shared.AppServer):
    def __init__(self, api, port: int = 0):
        # (the self-test's helpers, selftest_*, answer only while testing, as they check themselves)
        super().__init__(api, Handler, port, testing=bool(os.environ.get("MOSAIC_FAKE_CLIPBOARD")))


def start_server(api, port: int = 0) -> AppServer:
    srv = AppServer(api, port)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv
