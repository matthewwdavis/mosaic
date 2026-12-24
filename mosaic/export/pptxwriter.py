"""Export to PowerPoint, editable. Each page becomes a slide its size, and each object PowerPoint's
own wherever PowerPoint draws it the same way: shapes (its ready-made shapes with their
adjustments, and freeforms), lines and arrows, text and text boxes, pictures (a placed PDF or SVG
goes in as an SVG with a PNG copy, as PowerPoint itself stores them, cropped, turned and faded
as placed) and groups. Corner rounding goes in built into a freeform outline, an area fill
as a freeform of its area now, and fused outlines as one freeform.

Anything PowerPoint can't draw exactly goes in as an exact picture of itself, an SVG with a PNG
copy drawn by mosaic's own engine: outlines, even dashes, the pathway and rounded
arrowheads, scale bars, brackets, symbols' copies, clipping masks and pictures cropped to a shape
or with a border. Each picture keeps its object's name.

One slide size holds every slide (PowerPoint's rule): the largest page's, at least an inch.
"""
from __future__ import annotations

import io
import math
from xml.sax.saxutils import escape, quoteattr

from .. import fuse, presets
from ..assets import PDFIUM_LOCK, SourceResolver
from ..fillreach import line_box
from ..geometry import Matrix, Path, dash_pattern, smooth_path
from ..regions import custom_path
from ..resolve import DrawGroup, DrawPath, Resolved, Resolver, flat_prims, shape_to_custom, union_bbox
from ..textlayout import clean_text, drawn_insets
from .run import _on_page

EMU = 12700   # per point
NS = ('xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" '
      'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" '
      'xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main"')
SVG_EXT = "{96DAC541-7B7A-43D3-8B79-37D633B846F1}"
SVG_NS = "http://schemas.microsoft.com/office/drawing/2016/SVG/main"
HEADS = {"triangle", "stealth", "diamond", "oval", "arrow"}
HEAD_SIZES = {"sm", "med", "lg"}   # PowerPoint's; extra small and large (xs, xl) are mosaic's
CAPS = {"round": "rnd", "square": "sq", "flat": "flat"}
SLIDE_MIN, SLIDE_MAX = 914400, 51206400   # EMU: PowerPoint's smallest and largest slide sides
FALLBACK_DPI = 300.0
MIN_PICTURE_PT = 3.0   # pikepdf's smallest page side


def e(v: float) -> int:
    return int(round(float(v) * EMU))


def _colour(c: str | None, opacity: float = 1.0) -> str:
    hexes = (c or "#000000").lstrip("#").upper()
    if len(hexes) == 3:
        hexes = "".join(ch * 2 for ch in hexes)
    alpha = f'<a:alpha val="{int(round(opacity * 100000))}"/>' if opacity < 1 else ""
    return f'<a:srgbClr val="{hexes[:6]}">{alpha}</a:srgbClr>'


def _xfrm(frame, rot=0.0, flip_h=False, flip_v=False, tag="a:xfrm") -> str:
    x, y, w, h = frame
    attrs = (f' rot="{int(round((rot or 0) * 60000)) % 21600000}"' if rot else "") + (' flipH="1"' if flip_h else "") \
        + (' flipV="1"' if flip_v else "")
    return f'<{tag}{attrs}><a:off x="{e(x)}" y="{e(y)}"/><a:ext cx="{max(e(w), 1)}" cy="{max(e(h), 1)}"/></{tag}>'


def _fill(f: dict | None) -> str:
    if not f:
        return "<a:noFill/>"
    g = f.get("gradient")
    if not g:
        return f"<a:solidFill>{_colour(f.get('color'), float(f.get('opacity', 1.0)))}</a:solidFill>"
    stops = "".join(f'<a:gs pos="{int(round(float(s["pos"]) * 100000))}">{_colour(s["color"], float(s.get("opacity", 1.0)))}</a:gs>'
                    for s in sorted(g.get("stops", []), key=lambda s: float(s["pos"])))
    if g.get("type") == "radial":
        cx, cy = (float(v) for v in g.get("center", (0.5, 0.5)))
        shade = (f'<a:path path="circle"><a:fillToRect l="{int(cx * 100000)}" t="{int(cy * 100000)}" '
                 f'r="{int((1 - cx) * 100000)}" b="{int((1 - cy) * 100000)}"/></a:path>')
    else:
        shade = f'<a:lin ang="{int(round(float(g.get("angle", 0.0)) * 60000)) % 21600000}" scaled="{1 if g.get("scaled", True) else 0}"/>'
    return f'<a:gradFill rotWithShape="1"><a:gsLst>{stops}</a:gsLst>{shade}</a:gradFill>'


def _line(s: dict | None, start: dict | None = None, end: dict | None = None) -> str:
    if not s:
        return "<a:ln><a:noFill/></a:ln>"
    dash = s.get("dash", "solid")
    spacing = float(s.get("dash_spacing", 1.0))
    if spacing != 1.0 and dash not in ("solid", None):
        dash = list(dash_pattern(dash, spacing) or []) or "solid"   # (a style with other gaps: a custom dash)
    if isinstance(dash, list):
        pairs = list(zip(dash[0::2], dash[1::2]))
        dash_xml = "<a:custDash>" + "".join(f'<a:ds d="{int(d * 100000)}" sp="{int(sp * 100000)}"/>' for d, sp in pairs) + "</a:custDash>"
    else:
        dash_xml = f'<a:prstDash val="{dash or "solid"}"/>'
    join = {"round": "<a:round/>", "bevel": "<a:bevel/>"}.get(s.get("join"), '<a:miter lim="800000"/>')
    ends = ""
    for tag, a in (("a:headEnd", start), ("a:tailEnd", end)):
        if a:
            ends += f'<{tag} type="{a.get("type", "triangle")}" w="{a.get("w", "med")}" len="{a.get("len", "med")}"/>'
    return (f'<a:ln w="{e(s.get("width", 1.0))}" cap="{CAPS.get(s.get("cap"), "flat")}">'
            f'<a:solidFill>{_colour(s.get("color"), float(s.get("opacity", 1.0)))}</a:solidFill>{dash_xml}{join}{ends}</a:ln>')


def _path_xml(path: Path, w: float, h: float, ox: float, oy: float, open_fill: bool = True, stroke: bool = True) -> str:
    """One a:path of a Path's segments, relative to (ox, oy), in a w x h box (points)."""
    pt = lambda x, y: f'<a:pt x="{e(x - ox)}" y="{e(y - oy)}"/>'
    body = ""
    for seg in path.segs:
        op = seg[0]
        if op == "M":
            body += f"<a:moveTo>{pt(*seg[1:3])}</a:moveTo>"
        elif op == "L":
            body += f"<a:lnTo>{pt(*seg[1:3])}</a:lnTo>"
        elif op == "C":
            body += f"<a:cubicBezTo>{pt(*seg[1:3])}{pt(*seg[3:5])}{pt(*seg[5:7])}</a:cubicBezTo>"
        elif op == "Z":
            body += "<a:close/>"
    attrs = ("" if open_fill else ' fill="none"') + ("" if stroke else ' stroke="0"')
    return f'<a:path w="{max(e(w), 1)}" h="{max(e(h), 1)}"{attrs}>{body}</a:path>'


def _cust_geom(paths: list[str], w: float, h: float) -> str:
    return (f'<a:custGeom><a:avLst/><a:gdLst/><a:ahLst/><a:cxnLst/><a:rect l="0" t="0" r="{max(e(w), 1)}" b="{max(e(h), 1)}"/>'
            f'<a:pathLst>{"".join(paths)}</a:pathLst></a:custGeom>')


def _line_spacing(spacing) -> str:
    """A paragraph's a:lnSpc. The model keeps line spacing as {pct} (a multiple of single) or {pts}
    (exact); a bare number is read as a multiple."""
    if not spacing:
        return ""
    if isinstance(spacing, dict):
        if spacing.get("pts") is not None:
            return f'<a:lnSpc><a:spcPts val="{int(round(float(spacing["pts"]) * 100))}"/></a:lnSpc>'
        if spacing.get("pct") is None:
            return ""
        spacing = spacing["pct"]
    return f'<a:lnSpc><a:spcPct val="{int(round(float(spacing) * 100000))}"/></a:lnSpc>'


def _text_body(item: dict, fonts=None) -> str:
    """A shape's words as PowerPoint's text, where mosaic draws them: placed by their capitals or ink, or
    shifted (text anchor_by, shift), they're there by their insets (textlayout.drawn_insets)."""
    body = item.get("text") or {}
    paras = body.get("paragraphs") or []
    if not any(clean_text(r.get("t")) for p in paras for r in p.get("runs", [])):
        return ""
    x0, y0, x1, y1 = presets.text_rect(item.get("geom", "rect"), item["frame"][2], item["frame"][3], item.get("adj")) \
        if item.get("frame") else (0.0, 0.0, 0.0, 0.0)
    (l, t, r, b), anchor = drawn_insets(body, x1 - x0, y1 - y0, fonts)
    fit = "<a:spAutoFit/>" if body.get("autofit") == "shape" else "<a:noAutofit/>"
    out = [f'<p:txBody><a:bodyPr wrap="{"square" if body.get("wrap", True) else "none"}" lIns="{e(l)}" tIns="{e(t)}" '
           f'rIns="{e(r)}" bIns="{e(b)}" anchor="{anchor}" rtlCol="0">{fit}</a:bodyPr><a:lstStyle/>']
    for p in paras:
        ppr = f'<a:pPr algn="{p.get("align", "l") if p.get("align") in ("l", "ctr", "r", "just") else "l"}">'
        ppr += _line_spacing(p.get("line_spacing"))
        if p.get("space_before"):
            ppr += f'<a:spcBef><a:spcPts val="{int(round(float(p["space_before"]) * 100))}"/></a:spcBef>'
        if p.get("space_after"):
            ppr += f'<a:spcAft><a:spcPts val="{int(round(float(p["space_after"]) * 100))}"/></a:spcAft>'
        out.append(f"<a:p>{ppr}</a:pPr>")
        last = {}
        for run in p.get("runs", []):
            last = run
            rpr = (f'<a:rPr lang="en-US" sz="{int(round(float(run.get("size", 6)) * 100))}"'
                   + (' b="1"' if run.get("bold") else ' b="0"') + (' i="1"' if run.get("italic") else ' i="0"')
                   + (' u="sng"' if run.get("underline") else "")
                   + (f' baseline="{int(round(float(run["baseline"]) * 100000))}"' if run.get("baseline") else "")
                   # (PowerPoint kerns text from the size given up; 0 is never, as mosaic left it)
                   + (' kern="100"' if run.get("kern") else ' kern="0"')
                   + f' dirty="0"><a:solidFill>{_colour(run.get("color"))}</a:solidFill>'
                   + f'<a:latin typeface={quoteattr(run.get("font") or "Helvetica")}/>'
                   + f'<a:cs typeface={quoteattr(run.get("font") or "Helvetica")}/></a:rPr>')
            for k, piece in enumerate(clean_text(run.get("t", "")).split("\n")):
                if k:
                    out.append(f"<a:br>{rpr}</a:br>")
                if piece:
                    out.append(f"<a:r>{rpr}<a:t>{escape(piece)}</a:t></a:r>")
        out.append(f'<a:endParaRPr lang="en-US" sz="{int(round(float(last.get("size", 6)) * 100))}" dirty="0"/></a:p>')
    out.append("</p:txBody>")
    return "".join(out)


class PptxWriter:
    def __init__(self, doc: dict, cache, doc_dir: str | None = None, fonts=None):
        from pptx import Presentation
        self.doc = doc
        self.src = SourceResolver(doc, cache, doc_dir)
        self.resolver = Resolver(doc, fonts)
        self.prs = Presentation()
        self.pictured: dict[str, int] = {}   # why objects went in as pictures, and how many
        self.warnings: list[str] = []
        self._svgs: dict = {}

    def size(self, pages: list[dict]) -> None:
        w = max(float(p["width"]) for p in pages)
        h = max(float(p["height"]) for p in pages)
        cw, ch = (min(max(e(v), SLIDE_MIN), SLIDE_MAX) for v in (w, h))
        if (cw, ch) != (e(w), e(h)):
            self.warnings.append("PowerPoint: the slide is at least an inch and at most 56 inches each way, so the page sits on a "
                                 "slide of that size")
        if len({(p["width"], p["height"]) for p in pages}) > 1:
            self.warnings.append("PowerPoint has one slide size: every page sits at the top left of a slide the size of the largest")
        self.prs.slide_width, self.prs.slide_height = cw, ch

    def add_page(self, page: dict) -> None:
        from pptx.oxml import parse_xml
        self.slide = self.prs.slides.add_slide(self.prs.slide_layouts[6])
        self._id = 1
        if page.get("background"):
            from pptx.dml.color import RGBColor
            fill = self.slide.background.fill
            fill.solid()
            fill.fore_color.rgb = RGBColor.from_string(page["background"].lstrip("#")[:6].upper())
        self.resolver.use_page(page.get("items", []))
        tree = self.slide.shapes._spTree
        for it in page.get("items", []):
            # (parked wholly off the page: left out, as from every export)
            if not it.get("hidden") and _on_page(self.resolver.resolve(it).bbox, page):
                for xml in self.item(it):
                    tree.append(parse_xml(xml))

    def save(self, path: str) -> list[str]:
        self.prs.save(path)
        notes = [f"PowerPoint: {n} object{'s' if n != 1 else ''} with {why} went in as exact pictures"
                 for why, n in self.pictured.items()]
        return self.warnings + notes + self.src.notes

    # Objects -----------------------------------------------------------------------------

    def _next_id(self) -> int:
        self._id += 1
        return self._id

    def why_picture(self, it: dict) -> str | None:
        """What about an object PowerPoint can't draw exactly, or None if it can."""
        kind = it.get("type")
        if kind == "group":
            return "a clipping mask" if it.get("clip") else None
        if kind == "picture":
            return "a crop to a shape" if it.get("mask") else "a border" if it.get("border") else None
        if kind not in ("line", "shape"):
            return {"scalebar": "a scale bar", "bracket": "a significance bracket", "symbol": "a symbol"}.get(kind, f"type {kind}")
        if float((it.get("outline") or {}).get("width", 0) or 0) > 0:
            return "an outline"
        if it.get("fill_reach") and it.get("fill") and it.get("stroke") and it.get("geom") != "region":
            return "a fill to its line's inner or outer edge"
        s = it.get("stroke") or {}
        if s and s.get("dash", "solid") not in ("solid", None) and s.get("even_dashes", True) is not False:
            return "even dashes"
        for k in ("arrow_start", "arrow_end"):
            a = it.get(k)
            if a and (a.get("type") not in HEADS or float(a.get("rounding") or 0) > 0):
                return "a pathway or rounded arrowhead"
            if a and not {a.get("w", "med"), a.get("len", "med")} <= HEAD_SIZES:
                return "an extra small or extra large arrowhead"
        return None

    def item(self, it: dict) -> list[str]:
        why = self.why_picture(it)
        if why is None:
            kind = it.get("type")
            if kind == "group" and it.get("fuse"):
                # Its lines and shapes as one freeform, their outlines merged (fuse.py); on its own
                # when that's all it draws
                kids = [c for c in fuse.parts(it, context=self.resolver.context) if not c.get("hidden")]
                return self.item(kids[0]) if len(kids) == 1 else [self.group({**it, "items": kids, "fuse": False})]
            if kind == "group":
                return [self.group(it)]
            if kind == "picture":
                return [self.picture(it)]
            if kind == "line":
                return [self.line(it)]
            return [self.shape(it)]
        # A callout's lines and opened frame, one open line, a leader's line with its arrowheads, or a bracket
        # (ui/js/callout.js): what it paints as shapes, as a fused group's lines are, so it stays editable with a
        # second line round it, evenly spaced dashes or a head of a size PowerPoint hasn't got
        ends = it.get("arrow_start") or it.get("arrow_end")
        if (why in ("an outline", "even dashes") and it.get("part") == "open" and not ends) or (it.get("part") == "line1" and it.get("type") == "line") \
                or (why in ("an outline", "even dashes") and it.get("part") in ("brace1", "brace2") and not it.get("fill")):
            one = fuse.fused([it])
            if one:
                one = {**one, "id": it.get("id"), "name": it.get("name") or {"line1": "Line", "open": "Lines and frame"}.get(it["part"], "Bracket")}
                for i, piece in enumerate(one.get("items", [])):
                    piece["id"] = f"{it.get('id')}-{i + 1}"
                return self.item(one)
        # Its frame, or the mark round what it starts from, by itself: its dashes as one freeform's lines
        if why == "even dashes" and it.get("part") in ("frame", "mark") and it.get("type") == "shape" and not it.get("fill"):
            one = self._dashes(it)
            if one:
                return self.item(one)
        # A frame with title tabs: they, it and the outline round them stay shapes, a tab's words text
        if why in ("an outline", "even dashes") and it.get("type") == "shape" and (it.get("tab") or it.get("part") in ("base", "edge")):
            kids = self._apart(it)
            if kids:
                return self.item(kids[0]) if len(kids) == 1 else [self.group({"type": "group", "id": it.get("id"), "name": it.get("name") or "Frame", "items": kids})]
        self.pictured[why] = self.pictured.get(why, 0) + 1
        pic = self.exact_picture(it)
        return [pic] if pic else []

    def _apart(self, it: dict) -> list[dict] | None:
        """A title tab with a line that PowerPoint hasn't got, or the frame under it, or the outline round them both
        (ui/js/tabs.js): its fill and its words as they are, then a line for each its own line paints. None where one
        of those isn't a plain line."""
        look = it.get("outline")
        if look and it.get("fill") and look.get("type", "outside") in ("outside", "outside_gaps"):
            look = {**look, "type": look.get("type", "outside").replace("outside", "outside_only")}   # (it's under the fill)
        out = []
        for n, prim in enumerate(self.resolver.resolve({**it, "fill": None, "text": None, "outline": look}).prims):
            line = self._as_line(it, prim) if isinstance(prim, DrawPath) else self._as_area(prim)
            if line is None:
                return None
            out.append({**line, "id": f"{it.get('id')}-line{n + 1}", "name": "Line"})
        if it.get("fill") or (it.get("text") or {}).get("paragraphs"):
            out.insert(0, {**it, "stroke": None, "outline": None})
        return out if len(out) > 1 else [{**x, "id": it.get("id"), "name": it.get("name")} for x in out]

    def _as_area(self, prim) -> dict | None:
        """What an outline kept off its shape's inside paints, or one that's see-through, as an area in its colour (None:
        it's something else, or has more than one)."""
        inks = [p.stroke or p.fill for p in getattr(prim, "prims", [])]
        if not inks or getattr(prim, "matrix", None) or any(getattr(i, "gradient", None) or (i.color, i.opacity) != (inks[0].color, inks[0].opacity) for i in inks):
            return None
        path = fuse.covered(prim.prims, prim.clip)
        if path is None:
            return None
        x0, y0, x1, y1 = path.bbox()
        frame = [x0, y0, max(x1 - x0, 1e-3), max(y1 - y0, 1e-3)]
        return {"type": "shape", "geom": "custom", "frame": frame, "rot": 0, "stroke": None, "path": custom_path(path, frame),
                "fill": {"color": inks[0].color, "opacity": inks[0].opacity * prim.opacity}}

    def _as_line(self, it: dict, prim: DrawPath) -> dict | None:
        """One line an object paints as a freeform in a plain stroke, its dashes each a line of its own (None: it's
        drawn some other way, or has dots, which have no length to be a line)."""
        path, s = prim.path, prim.stroke
        if prim.fill is not None or not s or s.dash:
            return None
        last = None
        for seg in path.segs:
            if last and last[0] == "M" and (seg[0] == "M" or math.dist(last[-2:], seg[-2:]) < 0.01):
                return None
            last = seg
        x0, y0, x1, y1 = path.bbox()
        frame = [x0, y0, max(x1 - x0, 1e-3), max(y1 - y0, 1e-3)]
        drawn = custom_path(path, frame, stroke=True)
        drawn["subpaths"][0]["fill"] = False
        return {"id": it.get("id"), "type": "shape", "name": it.get("name"), "geom": "custom", "frame": frame, "rot": 0, "fill": None, "path": drawn,
                "stroke": {"color": s.color, "width": s.width, "opacity": s.opacity, "join": s.join, "dash": "solid", "cap": s.cap}}

    def _dashes(self, it: dict) -> dict | None:
        """A dashed outline as a freeform of its dashes, in the line it has (None: _as_line's)."""
        prims = list(self.resolver.resolve(it).prims)
        one = self._as_line(it, prims[0]) if len(prims) == 1 and isinstance(prims[0], DrawPath) else None
        return one and {**one, "stroke": {**it["stroke"], "dash": "solid", "cap": one["stroke"]["cap"]}}

    def _name(self, it: dict, fallback: str) -> str:
        return quoteattr(it.get("name") or fallback)

    def group(self, it: dict) -> str:
        kids = [x for c in it.get("items", []) if not c.get("hidden") for x in self.item(c)]
        r = self.resolver.resolve(it)
        x0, y0, x1, y1 = r.bbox or (0, 0, 1, 1)
        box = (f'<a:off x="{e(x0)}" y="{e(y0)}"/><a:ext cx="{max(e(x1 - x0), 1)}" cy="{max(e(y1 - y0), 1)}"/>')
        return (f'<p:grpSp {NS}><p:nvGrpSpPr><p:cNvPr id="{self._next_id()}" name={self._name(it, "Group")}/><p:cNvGrpSpPr/><p:nvPr/>'
                f'</p:nvGrpSpPr><p:grpSpPr><a:xfrm>{box}{box.replace("a:off", "a:chOff").replace("a:ext", "a:chExt")}</a:xfrm>'
                f'</p:grpSpPr>{"".join(k.replace(" " + NS, "") for k in kids)}</p:grpSp>')

    def line(self, it: dict) -> str:
        pts = [p for i, p in enumerate(it["points"]) if i == 0 or tuple(p) != tuple(it["points"][i - 1])]
        ln = _line(it.get("stroke"), it.get("arrow_start"), it.get("arrow_end"))
        name = self._name(it, "Line")
        if len(pts) == 2 and it.get("curve") != "smooth":
            (ax, ay), (bx, by) = pts
            frame = [min(ax, bx), min(ay, by), abs(bx - ax), abs(by - ay)]
            return (f'<p:cxnSp {NS}><p:nvCxnSpPr><p:cNvPr id="{self._next_id()}" name={name}/><p:cNvCxnSpPr/><p:nvPr/></p:nvCxnSpPr>'
                    f'<p:spPr>{_xfrm(frame, 0, bx < ax, by < ay)}<a:prstGeom prst="line"><a:avLst/></a:prstGeom>{ln}</p:spPr></p:cxnSp>')
        if it.get("curve") == "smooth" and len(pts) >= 3:
            path = smooth_path(pts)
        else:
            path = Path().move_to(*pts[0])
            for p in pts[1:]:
                path.line_to(*p)
        x0, y0, x1, y1 = path.bbox()
        w, h = max(x1 - x0, 0.01), max(y1 - y0, 0.01)
        geom = _cust_geom([_path_xml(path, w, h, x0, y0, open_fill=False)], w, h)
        return (f'<p:sp {NS}><p:nvSpPr><p:cNvPr id="{self._next_id()}" name={name}/><p:cNvSpPr/><p:nvPr/></p:nvSpPr>'
                f'<p:spPr>{_xfrm([x0, y0, w, h])}{geom}<a:noFill/>{ln}</p:spPr></p:sp>')

    def shape(self, it: dict) -> str:
        if (it.get("rounding") or it.get("round_joins")) and it.get("geom") != "region":
            it = shape_to_custom(it, baked=True)   # PowerPoint can't round any shape's corners: the outline, rounded
        geom = it.get("geom", "rect")
        x, y, w, h = it["frame"]
        if geom == "region":
            # An area fill: a freeform of its area as it is now
            r = self.resolver.resolve(it)
            body = [p for p in flat_prims(r.prims) if isinstance(p, DrawPath) and p.fill is not None and p.meta.get("role") != "outline"]
            g = _cust_geom([_path_xml(p.path, w, h, x, y) for p in body[:1]], w, h)
            frame, rot, fh, fv = [x, y, w, h], 0, False, False
        elif geom == "custom":
            paths = []
            for sp in (it.get("path") or {}).get("subpaths", []):
                pw, ph = float(sp.get("w") or w) or 1.0, float(sp.get("h") or h) or 1.0
                path = Path()
                for cmd in sp.get("cmds", []):
                    op, v = cmd[0], cmd[1:]
                    if op == "M":
                        path.move_to(*v[:2])
                    elif op == "L":
                        path.line_to(*v[:2])
                    elif op == "C":
                        path.curve_to(*v[:6])
                    elif op == "Q":
                        path.quad_to(*v[:4])
                    elif op == "A":
                        path.arc_to(*v[:4])
                    elif op == "Z":
                        path.close()
                path = path.transformed(Matrix.scale(w / pw, h / ph))
                paths.append(_path_xml(path, w, h, 0, 0, open_fill=sp.get("fill", True), stroke=sp.get("stroke", True)))
            g = _cust_geom(paths, w, h)
            frame, rot, fh, fv = it["frame"], it.get("rot", 0), it.get("flip_h"), it.get("flip_v")
        else:
            raw = presets._raw(geom, it.get("adj")) if presets.is_preset(geom) else {}
            if raw:
                # Every adjustment the shape has, unchanged ones at their defaults, in its own order:
                # a slide takes a few, but shapes pasted in PowerPoint with only some are refused
                # (a star with "adj" but not "hf" and "vf" pasted nothing, 2026-12-01)
                raw = {n: raw.get(n, v * presets._unit(geom, n)) for n, v in presets.defaults(geom).items()}
            av = "".join(f'<a:gd name="{n}" fmla="val {int(round(v))}"/>' for n, v in raw.items())
            g = f'<a:prstGeom prst="{geom if presets.is_preset(geom) else "rect"}"><a:avLst>{av}</a:avLst></a:prstGeom>'
            frame, rot, fh, fv = it["frame"], it.get("rot", 0), it.get("flip_h"), it.get("flip_v")
        ln = _line(it.get("stroke"), it.get("arrow_start"), it.get("arrow_end"))
        box = ' txBox="1"' if it.get("textbox") else ""
        return (f'<p:sp {NS}><p:nvSpPr><p:cNvPr id="{self._next_id()}" name={self._name(it, "Shape")}/><p:cNvSpPr{box}/><p:nvPr/>'
                f'</p:nvSpPr><p:spPr>{_xfrm(frame, rot, fh, fv)}{g}{_fill(it.get("fill"))}{ln}</p:spPr>{_text_body(it, self.resolver.fonts)}</p:sp>')

    # Pictures ----------------------------------------------------------------------------

    def _image_rid(self, data: bytes) -> str:
        _, rid = self.slide.part.get_or_add_image_part(io.BytesIO(data))
        return rid

    def _svg_rid(self, data: bytes) -> str:
        from pptx.opc.constants import RELATIONSHIP_TYPE as RT
        from pptx.opc.package import Part
        key = hash(data)
        part = self._svgs.get(key)
        if part is None:
            package = self.prs.part.package
            part = self._svgs[key] = Part(package.next_partname("/ppt/media/image%d.svg"), "image/svg+xml", package, data)
        return self.slide.part.relate_to(part, RT.IMAGE)

    def _png_of_pdf(self, path: str, page_index: int, size_pt) -> bytes:
        import pypdfium2 as pdfium
        scale = min(FALLBACK_DPI / 72.0, 6000.0 / max(max(size_pt), 1e-9))
        with PDFIUM_LOCK:
            doc = pdfium.PdfDocument(path)
            try:
                im = doc[page_index].render(scale=scale, fill_color=(0, 0, 0, 0), may_draw_forms=False).to_pil().convert("RGBA")
            finally:
                doc.close()
        buf = io.BytesIO()
        im.save(buf, "PNG", optimize=True)
        return buf.getvalue()

    def _blip_pic(self, it: dict, name: str, frame, rot, fh, fv, png: bytes, svg: bytes | None, crop=(0, 0, 0, 0),
                  opacity: float = 1.0) -> str:
        rid = self._image_rid(png)
        alpha = f'<a:alphaModFix amt="{int(round(opacity * 100000))}"/>' if opacity < 1 else ""
        ext = (f'<a:extLst><a:ext uri="{SVG_EXT}"><asvg:svgBlip xmlns:asvg="{SVG_NS}" r:embed="{self._svg_rid(svg)}"/>'
               f'</a:ext></a:extLst>') if svg else ""
        l, t, r, b = (int(round(v * 100000)) for v in crop)
        src = f'<a:srcRect l="{l}" t="{t}" r="{r}" b="{b}"/>' if any((l, t, r, b)) else ""
        descr = f" descr={quoteattr(it['alt'])}" if it.get("alt") else ""
        return (f'<p:pic {NS}><p:nvPicPr><p:cNvPr id="{self._next_id()}" name={name}{descr}/><p:cNvPicPr><a:picLocks noChangeAspect="1"/>'
                f'</p:cNvPicPr><p:nvPr/></p:nvPicPr><p:blipFill><a:blip r:embed="{rid}">{alpha}{ext}</a:blip>{src}'
                f'<a:stretch><a:fillRect/></a:stretch></p:blipFill><p:spPr>{_xfrm(frame, rot, fh, fv)}'
                f'<a:prstGeom prst="rect"><a:avLst/></a:prstGeom></p:spPr></p:pic>')

    def picture(self, it: dict) -> str:
        asset = self.doc["assets"][it["asset"]]
        variants, page_index = asset["variants"], int(it.get("page_index", 0))
        sizes = asset.get("page_sizes")
        size = sizes[page_index] if sizes else asset["size_pt"]
        name = self._name(it, asset.get("name", "Picture"))
        source = it.get("source", "auto")
        if source != "png" and any(k in variants for k in ("pdf", "svg")):
            kind, svg_path = self.src.for_svg(it["asset"], source)
            svg = open(svg_path, "rb").read() if kind == "svg" else None
            pkind, pdf_path = self.src.for_pdf(it["asset"], source)
            png = self._png_of_pdf(pdf_path, page_index if "pdf" in variants else 0, size) if pkind == "pdf" else open(pdf_path, "rb").read()
        else:
            kind = next(k for k in ("png", "jpeg", "tiff") if k in variants)
            data = open(self.src.file(it["asset"], kind), "rb").read()
            if kind == "tiff":
                from PIL import Image
                buf = io.BytesIO()
                with Image.open(io.BytesIO(data)) as im:
                    im.save(buf, "PNG")
                data = buf.getvalue()
            png, svg = data, None
        return self._blip_pic(it, name, it["frame"], it.get("rot", 0), it.get("flip_h"), it.get("flip_v"), png, svg,
                              tuple(it.get("crop") or (0, 0, 0, 0)), float(it.get("opacity", 1.0)))

    def exact_picture(self, it: dict) -> str | None:
        """An object as a picture of itself: an SVG and a PNG drawn by mosaic's engine."""
        from . import raster
        from .pdfwriter import PdfWriter
        from .svgwriter import SvgWriter
        r = self.resolver.resolve(it)
        if not r.prims or not r.bbox:
            return None
        x0, y0, x1, y1 = union_bbox([r.bbox, *_sharp_corners(r.prims)])
        # A PDF page can't be under 3 pt a side (pikepdf refuses it), so a thin object (an upright
        # dashed line 1.5 pt across) sits centred in a picture at least that big; the margin is see-through
        w, h = max(x1 - x0, MIN_PICTURE_PT), max(y1 - y0, MIN_PICTURE_PT)
        x0, y0 = x0 - (w - (x1 - x0)) / 2, y0 - (h - (y1 - y0)) / 2
        page ={"id": "pptx", "name": "", "width": w, "height": h, "background": None, "items": []}
        shifted = [Resolved(r.item_id, prims=[DrawGroup(r.prims, 1.0, matrix=Matrix(1.0, 0.0, 0.0, 1.0, -x0, -y0))], bbox=(0, 0, w, h))]
        svg = SvgWriter(self.src).page(page, shifted)
        pdf = PdfWriter(self.src)
        pdf.add_page(page, shifted)
        pdf.finish(True)
        buf = io.BytesIO()
        pdf.pdf.save(buf)
        pdf.close_sources()
        dpi = min(FALLBACK_DPI, 6000.0 * 72.0 / max(w, h))
        im = raster.render_pdf_bytes(buf.getvalue(), dpi, transparent=True)[0]
        out = io.BytesIO()
        im.save(out, "PNG", optimize=True)
        kind = it.get("type", "object")
        return self._blip_pic(it, self._name(it, kind[:1].upper() + kind[1:]), [x0, y0, w, h], 0, False, False, out.getvalue(), svg)


def _sharp_corners(prims: list):
    """The boxes of lines with sharp corners, whose tips can be outside an object's own box (a turned
    box's), so a picture of it doesn't cut them off."""
    for p in prims:
        if isinstance(p, DrawGroup):
            if p.matrix is None:   # (within what it's clipped to)
                clips = [c.bbox() for c, _ in p.clip]
                for b in _sharp_corners(p.prims) if None not in clips else ():
                    for c in clips:
                        b = (max(b[0], c[0]), max(b[1], c[1]), min(b[2], c[2]), min(b[3], c[3]))
                    if b[0] < b[2] and b[1] < b[3]:
                        yield b
        elif isinstance(p, DrawPath) and p.stroke is not None and p.stroke.join == "miter" and not p.path.is_empty:
            yield line_box(p.path, p.stroke)


def write_pptx(doc: dict, pages: list[dict], path: str, cache, doc_dir: str | None = None, fonts=None) -> list[str]:
    """Write the pages as an editable PowerPoint file; returns notes on what went in as pictures."""
    w = PptxWriter(doc, cache, doc_dir, fonts)
    w.size(pages)
    for page in pages:
        w.add_page(page)
    return w.save(path)
