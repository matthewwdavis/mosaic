"""What of a fused outline's line is drawn, and how (fuse.py draws the rest): each shape's own dashes
kept (a group's fuse_dashes), and parts of the line left out (its fuse_hide).

Keep each line's dashes. fuse_dashes true ("As they were"): each shape, or picture's border, keeps its
own dashes where its edge is part of the fused line, laid out over its whole outline as it is on its
own, so they're just where they were before it was fused; a line that meets it starts at its edge.
"joins" ("Spaced to the joins"): laid out again, still all round, with a dash centred wherever a line
that joins it leaves it, and evenly between (its corners keep theirs, but one nearer such a place than
half a repeat). Where they're all dashed alike, As they were changes nothing. A stretch of the outline that runs
along no shape's edge (round a line that's part of what's inside) has the fused line's dashes, laid
out along the whole outline, as without it.

Leaving out parts. fuse_hide: [[id, from, to], ...], each a part of the line round a closed member (a
shape that goes round an area, or a bordered picture) left out: from one place on its own outline
clockwise round to another, as it goes in its own frame, so it stays as the member moves, turns, flips
and changes size. A place is a number, how far round: k + f, f of the way along stretch k (Outline);
or a line's id: where the end of that line nearest the outline meets it, wherever the line is now (as
the line, carried straight on, lands on it; else where a straight line from the end touches it on the
side that's drawn, so the two meet without a hook; else the place nearest the end: place_of_line).
Along what's left out the fused line and its outline aren't drawn, and the line's own ends close it
off; a line whose end a part is left out from, and which ends next to the outline, is carried on to it
(a bridge), so the opening runs on into the line without a gap. Fills are as ever. A place on a member
that has gone, or isn't closed, counts for nothing: the line is drawn there.

The editor asks what can be left out (choices) and changes the list (edit): a part (between corners
and where lines join), a whole side, the parts between two lines from the same thing (openings), or
none of it.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field

import numpy as np
import shapely
from shapely.geometry import LineString, Point, Polygon

from .dashes import CORNER_DEG, DOT_AT_MOST, _angle, _pattern, _Sub, _subpaths, layout
from .geometry import Matrix, Path, Stroke, frame_matrix

# Shapes whose straight sides lie along their frame: their outline in 8 stretches, as a callout's
# (calloutcut.js): 2i the corner before side i, 2i + 1 side i, 0 the top, clockwise
BOXES = frozenset({"rect", "roundRect", "round1Rect", "round2SameRect", "round2DiagRect", "snip1Rect", "snip2SameRect",
                   "snip2DiagRect", "snipRoundRect", "plaque"})
OVALS = frozenset({"ellipse"})          # (sides: the quarters round its top, right, bottom and left)
SIDES = ("Top", "Right", "Bottom", "Left")
CORNERS = ("Top left corner", "Top right corner", "Bottom right corner", "Bottom left corner")
STEP = 0.2         # points between the places along the fused outline asked what they're on
ON_EDGE = 0.08     # how near a member's own edge the fused outline runs, to be on it (points)
NEAR = 0.5         # how far apart beyond their lines and outlines a line's end and an outline still meet (points)
FINE = 0.05        # points between the places a curve is measured at
SAME = 1e-3        # places this close (points) are one


class _Measure:
    """A curve (a dashes._Sub) as a shapely line, where `m` takes it, to find how far along it the place
    nearest a point is (at) and how far that is (far)."""

    def __init__(self, sub: _Sub, m: Matrix | None = None):
        L = sub.length
        n = max(8, math.ceil(L / FINE))
        self.length, self.closed = L, sub.closed
        self.us = np.array([L * k / n for k in range(n + 1)])
        pts = [sub.point(min(u, L)) for u in self.us]
        if m is not None:
            pts = [m.apply(*p) for p in pts]
        self.pts = np.array(pts)
        self.line = LineString(pts)
        self.cum = np.concatenate([[0.0], np.cumsum(np.hypot(*np.diff(self.pts, axis=0).T))])

    def at(self, pts) -> np.ndarray:
        d = shapely.line_locate_point(self.line, shapely.points(np.asarray(pts, dtype=float).reshape(-1, 2)))
        return np.interp(d, self.cum, self.us)

    def far(self, pts) -> np.ndarray:
        return shapely.distance(self.line, shapely.points(np.asarray(pts, dtype=float).reshape(-1, 2)))

    def point(self, u: float):
        u = u % self.length if self.closed else min(max(u, 0.0), self.length)
        return tuple(np.interp(u, self.us, self.pts[:, k]) for k in (0, 1))


def _shoelace(path: Path) -> float:
    from .fuse import _rings
    ring = _rings(path)[0]
    return sum(x0 * y1 - x1 * y0 for (x0, y0), (x1, y1) in zip(ring, ring[1:] + ring[:1])) / 2


class Outline:
    """A closed member's own outline (its outer one), clockwise as it goes in its own frame (y down),
    in stretches: cuts[k] = (where stretch k starts, how long it is), in points round from the path's
    start. A box's are a callout's 8 (BOXES), an oval's its quarters (as sides; no corners), anything
    else's the stretches between its corners and where straight edges meet curves."""

    def __init__(self, item: dict):
        from .resolve import own_paths
        _x, _y, w, h = item["frame"]
        loops = [sub for sp in own_paths(item, w, h) if sp.stroke or sp.fill for sub in sp.path.subpaths()
                 if sub.is_closed() and sub.segs]
        if not loops:
            raise ValueError("no closed outline")
        best = max(loops, key=lambda p: abs(_shoelace(p)))
        if _shoelace(best) < 0:
            best = best.reversed()
        subs = [_Sub(pieces, True) for pieces, closed in _subpaths(best) if closed and pieces]
        if not subs or subs[0].length <= 1e-6:
            raise ValueError("no closed outline")
        self.id, self.item = item.get("id"), item
        self.sub, self.w, self.h = subs[0], float(w), float(h)
        self.L = self.sub.length
        self.m = frame_matrix(item["frame"], float(item.get("rot") or 0.0), bool(item.get("flip_h")), bool(item.get("flip_v")))
        geom = item.get("geom", "rect")
        self.kind = "box" if geom in BOXES else "oval" if geom in OVALS else "corners"
        self.cuts = self._box() if self.kind == "box" else self._oval() if self.kind == "oval" else self._corners()
        self.page = _Measure(self.sub, self.m)
        self._area = None

    # Its stretches
    def _from(self, ks: list[int], n: int) -> list[tuple[float, float]]:
        """Stretches from each piece's stretch (ks, in order round): runs of the same, the first and last one
        if they're one round the start; a stretch with none (a sharp corner) where the next one starts."""
        offs, L, runs = self.sub.offs, self.L, []
        for i, k in enumerate(ks):
            if runs and runs[-1][2] == k:
                runs[-1][1] = offs[i + 1]
            else:
                runs.append([offs[i], offs[i + 1], k])
        if len(runs) > 1 and runs[0][2] == runs[-1][2]:
            first = runs.pop(0)
            runs[-1][1] = first[1] + L
        seen: dict[int, tuple[float, float]] = {}
        for a, b, k in runs:
            if k not in seen or b - a > seen[k][1]:
                seen[k] = (a % L, b - a)
        out = []
        for k in range(n):
            if k in seen:
                out.append(seen[k])
                continue
            nxt = next((seen[(k + j) % n] for j in range(1, n + 1) if (k + j) % n in seen), (0.0, 0.0))
            out.append((nxt[0], 0.0))
        return out

    def _box(self) -> list[tuple[float, float]]:
        w, h = self.w, self.h
        eps = max(0.01, 1e-4 * max(w, h))
        ks = []
        for p in self.sub.pieces:
            pts = p.samples if p.curve else list(p.pts)
            if all(abs(q[1]) < eps for q in pts):
                k = 1
            elif all(abs(q[0] - w) < eps for q in pts):
                k = 3
            elif all(abs(q[1] - h) < eps for q in pts):
                k = 5
            elif all(abs(q[0]) < eps for q in pts):
                k = 7
            else:
                mx, my = p.point(0.5)
                k = (0 if my < h / 2 else 6) if mx < w / 2 else (2 if my < h / 2 else 4)
            ks.append(k)
        return self._from(ks, 8)

    def _oval(self) -> list[tuple[float, float]]:
        L, w, h = self.L, max(self.w, 1e-9), max(self.h, 1e-9)

        def side(s):
            x, y = self.sub.point(s % L)
            a = math.degrees(math.atan2((y - self.h / 2) / h, (x - self.w / 2) / w))
            return 1 if -135 <= a < -45 else 3 if -45 <= a < 45 else 5 if 45 <= a < 135 else 7
        n = 720
        at = [L * k / n for k in range(n)]
        ks = [side(s) for s in at]
        cuts = []
        for k in range(n):
            j = (k + 1) % n
            if ks[k] != ks[j]:
                lo, hi = at[k], at[j] if j else L
                for _ in range(30):
                    mid = (lo + hi) / 2
                    lo, hi = (mid, hi) if side(mid) == ks[k] else (lo, mid)
                cuts.append(((lo + hi) / 2, ks[j]))
        out = [(0.0, 0.0)] * 8
        for i, (a, k) in enumerate(cuts):
            b = cuts[(i + 1) % len(cuts)][0]
            out[k] = (a % L, (b - a) % L or L)
        for k in (0, 2, 4, 6):
            out[k] = (out[(k + 1) % 8][0], 0.0)
        return out

    def _corners(self) -> list[tuple[float, float]]:
        sub, n = self.sub, len(self.sub.pieces)
        bounds = [i for i in range(n) if abs(_angle(sub.pieces[i - 1].direction(1.0), sub.pieces[i].direction(0.0))) > CORNER_DEG
                  or sub.pieces[i - 1].curve != sub.pieces[i].curve]
        if not bounds:
            return [(0.0, self.L)]
        return [(sub.offs[a], (sub.offs[bounds[(j + 1) % len(bounds)]] - sub.offs[a]) % self.L or self.L) for j, a in enumerate(bounds)]

    @property
    def n(self) -> int:
        return len(self.cuts)

    def s_at(self, t: float) -> float:
        k = math.floor(t)
        a, long = self.cuts[k % self.n]
        return (a + (t - k) * long) % self.L

    def t_at(self, s: float) -> float:
        s = s % self.L
        for k, (a, long) in enumerate(self.cuts):
            if long > 0 and (s - a) % self.L <= long + 1e-9:
                return k + min(((s - a) % self.L) / long, 1.0)
        return 0.0

    def stretch_of(self, s: float) -> int:
        return math.floor(self.t_at(s)) % self.n

    def starts(self) -> list[float]:
        return [a for a, long in self.cuts if long > 0]

    def on_page(self, s: float):
        return self.m.apply(*self.sub.point(s % self.L))

    def area(self):
        if self._area is None:
            self._area = shapely.make_valid(Polygon(self.page.pts))
        return self._area

    def sides(self) -> dict[str, int]:
        """Which of its own sides (0 its top) is on each side of the page, as it's turned and flipped."""
        out = {}
        for page_side, want in zip(SIDES, ((0, -1), (1, 0), (0, 1), (-1, 0))):
            best = max(range(4), key=lambda i: sum(a * b for a, b in zip(self.m.apply_vector(*((0, -1), (1, 0), (0, 1), (-1, 0))[i]), want)))
            out[page_side] = best
        return out

    def name_of(self, k: int) -> str:
        if self.kind == "corners":
            return f"Part {k + 1}"
        own = {v: s for s, v in self.sides().items()}
        side = own.get(k // 2, SIDES[k // 2])
        if k % 2:
            return f"{side} side"
        # (a corner by the two sides it's between, as on the page)
        a, b = own.get((k // 2 - 1) % 4, ""), side
        tb, lr = (a, b) if a in ("Top", "Bottom") else (b, a)
        return f"{tb} {lr.lower()} corner" if tb and lr else CORNERS[k // 2]


# Lines that join a member's outline ----------------------------------------------------------


def _width(item: dict) -> tuple[float, float]:
    s, o = item.get("stroke") or {}, item.get("outline") or {}
    try:
        return float(s.get("width", 0.0) or 0.0), float(o.get("width", 0.0) or 0.0) if o else 0.0
    except (TypeError, ValueError):
        return 0.0, 0.0


def _ends(line: dict) -> list[tuple[float, float]]:
    pts = line.get("points") or []
    return [tuple(pts[0]), tuple(pts[-1])] if len(pts) >= 2 else []


def reach(line: dict, member: dict) -> float:
    """How far from a member's line a line's end can be and still meet it: their lines and outlines
    just touch, and NEAR more."""
    (wl, ol), (wm, om) = _width(line), _width(member)
    return (wl + wm) / 2 + ol + om + NEAR


def _off(line: dict, o: Outline, end, d: float) -> float | None:
    """How far a line's end, d from the member's outline, is from meeting it, if it does (else None): within
    reach of its line (d), or, for a box, within reach of its frame's edge and not far from its line (that
    distance: a connector drawn to a rounded box's frame, as PowerPoint's are, ends there, short of its corner)."""
    r = reach(line, o.item)
    if o.kind == "box" and d <= r + _inset(o):
        w, h = o.item["frame"][2], o.item["frame"][3]
        x, y = o.m.inverse().apply(*end)
        edge = Polygon([(0, 0), (w, 0), (w, h), (0, h)]).exterior.distance(Point(x, y))
        if min(d, edge) <= r:
            return min(d, edge)
    return d if d <= r else None


def _inset(o: Outline) -> float:
    """How far inside its frame a box's outline can be: at a corner rounded or cut as far as it goes."""
    return 0.3 * min(o.item["frame"][2], o.item["frame"][3]) if o.kind == "box" else 0.0


def _far(line: dict, o: Outline) -> float:
    """How far from a line's end a place it's carried on to (place_of_line) can be."""
    return 4 * reach(line, o.item) + 2 * _inset(o)


def meets(line: dict, o: Outline, end, d: float) -> bool:
    return _off(line, o, end, d) is not None


def comes_to(line: dict, o: Outline):
    """The end of a line that meets the outline, and how far off its line it is (the one nearer meeting, if
    both do: a line from a tick just above a box out to its corner comes to it at the corner); else None."""
    ends = _ends(line)
    if not ends:
        return None
    got = []
    for end, d in zip(ends, o.page.far(ends)):
        off = _off(line, o, end, float(d))
        if off is not None:
            got.append((off, end, float(d)))
    if not got:
        return None
    _o, end, d = min(got)
    return end, d


def nearer_end(line: dict, o: Outline):
    """The end of a line that comes to the outline (comes_to), else the one nearer it, and how far off it is."""
    got = comes_to(line, o)
    if got is not None:
        return got
    ends = _ends(line)
    if not ends:
        return None
    far = o.page.far(ends)
    return ends[int(np.argmin(far))], float(np.min(far))


def _heading(line: dict, end) -> tuple[float, float] | None:
    """Which way a line goes on at one of its ends, out of it."""
    pts = [tuple(p) for p in line.get("points") or []]
    if len(pts) < 2:
        return None
    a, b = (pts[-2], pts[-1]) if math.dist(end, pts[-1]) <= math.dist(end, pts[0]) else (pts[1], pts[0])
    d = math.dist(a, b)
    return ((b[0] - a[0]) / d, (b[1] - a[1]) / d) if d > 1e-9 else None


def place_of_line(line: dict, o: Outline, side: int = 0) -> float | None:
    """Where on the outline a line's id puts a place: for the end of the line nearest it, where the line
    carried straight on lands on it, if it does within a few times reach; else, side +1 or -1 (the drawn
    part of the outline goes on clockwise, or the other way), where a straight line from that end touches
    it going that way, as near; else (and for side 0) the place nearest the end."""
    got = nearer_end(line, o)
    if got is None:
        return None
    end, d = got
    near = float(o.page.at([end])[0])
    if not side or d <= SAME:
        return near
    far = _far(line, o)
    way = _heading(line, end)
    if way is not None:
        ray = LineString([end, (end[0] + way[0] * far, end[1] + way[1] * far)])
        hits = [g for g in shapely.get_parts(ray.intersection(o.page.line)) if g.geom_type == "Point"]
        if hits:
            hit = min(hits, key=lambda g: g.distance(Point(end)))
            return float(o.page.at([(hit.x, hit.y)])[0])

    def cross(s):   # (which side of the outline's heading there, going `side` round, the end is)
        p, q = o.on_page(s), o.on_page(s + side * 0.01)
        t = (q[0] - p[0], q[1] - p[1])
        return t[0] * (end[1] - p[1]) - t[1] * (end[0] - p[0])
    first, step, s0 = cross(near), 0.05, near
    for k in range(1, math.ceil(min(o.L / 2, far * 2) / step)):
        s1 = near + side * k * step
        c = cross(s1)
        if (c > 0) != (first > 0):
            lo, hi = s0, s1
            for _ in range(30):
                mid = (lo + hi) / 2
                lo, hi = (mid, hi) if (cross(mid) > 0) == (first > 0) else (lo, mid)
            at = (lo + hi) / 2
            return at % o.L if math.dist(o.on_page(at), end) <= far else near
        s0 = s1
    return near


def joins(o: Outline, lines: list[dict]) -> list[tuple[str | None, float]]:
    """Where lines join the outline: (the line's id, how far round), for each end next to it (reach),
    or inside it, where the line leaves it."""
    out = []
    for ln in lines:
        got = comes_to(ln, o)
        if got is not None:   # (one end of it: the one that comes to it)
            out.append((ln.get("id"), float(o.page.at([got[0]])[0])))
            continue
        for end in _ends(ln):
            if o.area().contains(Point(end)):
                cross = LineString(ln["points"]).intersection(o.page.line)
                pts = [g for g in shapely.get_parts(cross) if g.geom_type == "Point"]
                if pts:
                    best = min(pts, key=lambda g: g.distance(Point(end)))
                    out.append((ln.get("id"), float(o.page.at([(best.x, best.y)])[0])))
    return out


# What's left out of each ---------------------------------------------------------------------


def _number(v) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)


def place(o: Outline, v, lines: dict, side: int = 0) -> float | None:
    """Where a kept place is; side: for a line's, which way the outline's drawn from it (place_of_line)."""
    if _number(v):
        return o.s_at(float(v))
    if isinstance(v, str) and v in lines:
        return place_of_line(lines[v], o, side)
    return None


def intervals(o: Outline, entries: list, lines: dict) -> list[tuple[float, float]]:
    """What's left out of a member's line, as (from, to) round its outline, from in [0, L), to past it."""
    out = []
    for e in entries:
        if not isinstance(e, (list, tuple)) or len(e) != 3 or e[0] != o.id:
            continue
        a, b = place(o, e[1], lines, -1), place(o, e[2], lines, 1)   # (drawn before the one, after the other)
        if a is None or b is None:
            continue
        span = (b - a) % o.L
        if span <= SAME and e[1] == e[2]:   # (from a place round to itself: all of it)
            span = o.L
        if span > SAME:
            out.append((a % o.L, a % o.L + span))
    return _merged(out, o.L)


def _merged(spans: list, L: float) -> list[tuple[float, float]]:
    """Spans round a loop L long as few as cover the same: each (a, b), a in [0, L), b - a at most L."""
    flat = []
    for a, b in spans:
        a %= L
        b = a + min(b - a, L)
        flat += [(a, min(b, L))] + ([(0.0, b - L)] if b > L else [])
    flat.sort()
    out: list[list[float]] = []
    for a, b in flat:
        if out and a <= out[-1][1] + SAME:
            out[-1][1] = max(out[-1][1], b)
        else:
            out.append([a, b])
    if len(out) > 1 and out[0][0] <= SAME and out[-1][1] >= L - SAME:
        first = out.pop(0)
        out[-1][1] = L + first[1]
    if len(out) == 1 and out[0][1] - out[0][0] >= L - SAME:
        return [(0.0, L)]
    return [(a, b) for a, b in out]


def _less(spans: list, cut: list, L: float) -> list[tuple[float, float]]:
    """Spans round a loop without what's in `cut`."""
    def flat(ss):
        out = []
        for a, b in ss:
            out += [(a, min(b, L))] + ([(0.0, b - L)] if b > L else [])
        return out
    keep = flat(spans)
    for c0, c1 in flat(cut):
        nxt = []
        for a, b in keep:
            if c1 <= a or c0 >= b:
                nxt.append((a, b))
                continue
            if c0 > a:
                nxt.append((a, c0))
            if c1 < b:
                nxt.append((c1, b))
        keep = nxt
    return _merged([(a, b) for a, b in keep if b - a > SAME], L)


def _inside(s: float, spans: list, L: float) -> bool:
    return any((s - a) % L <= b - a for a, b in spans)


# Drawing it --------------------------------------------------------------------------------


@dataclass
class Run:
    """A stretch of a curve of the fused outline, a to b along it: left out or not, and where it's drawn
    (on: what's drawn of it, [(from, to)]; solid: all of it)."""
    a: float
    b: float
    hidden: bool = False
    solid: bool = True
    on: list = field(default_factory=list)
    cap: str | None = None   # (its dashes' ends, a member's own: else the line's)


@dataclass
class Kept:
    """The line round the shapes, drawn in runs: per curve of the outline (sub, [Run]); bridges: (which
    of the lines that join it as lines, from, to) for lines carried on to an opening."""
    subs: list
    bridges: list


def _dash_key(stroke: dict | None) -> tuple:
    s = stroke or {}
    dash = s.get("dash") or "solid"
    return ("solid",) if dash == "solid" else (dash, float(s.get("dash_spacing", 1.0)), s.get("even_dashes", True) is not False)


def _plain(sub: _Sub, pat: list, phase: float = 0.0) -> list[tuple[float, float]]:
    """A dash pattern run on from a curve's start, as PDF draws it (not laid out evenly)."""
    out, a, k, period = [], -float(phase or 0.0) % sum(pat) - sum(pat), 0, sum(pat)
    while a < sub.length:
        v = pat[k % len(pat)]
        if k % 2 == 0 and a + v > 0:
            out.append((max(a, 0.0), min(a + v, sub.length)))
        a += v
        k += 1
        if k > 10 ** 6 or period <= 0:
            break
    return out


def _spans(path: Path, stroke: Stroke, centre: list | None = None) -> list[tuple[_Sub, list]]:
    """Where a dashed line's dashes go along a path, as its own drawing lays them out (evenly, or run on
    from its start); centre: places to centre a dash on, per subpath (dashes.layout)."""
    if stroke.even_dashes:
        got = layout(path, stroke.dash, centre)
        return got.parts if got is not None else []
    pat = _pattern(stroke.dash)
    return [(sub, _plain(sub, pat, stroke.dash_phase)) for pieces, closed in _subpaths(path)
            for sub in [_Sub(pieces, closed)] if sub.length > 1e-9 and pat]


def _own_path(item: dict) -> Path:
    """A member's line as its own drawing has it, on the page."""
    from .resolve import own_paths
    w, h = item["frame"][2], item["frame"][3]
    m = frame_matrix(item["frame"], float(item.get("rot") or 0.0), bool(item.get("flip_h")), bool(item.get("flip_v")))
    out = Path()
    for sp in own_paths(item, w, h):
        if sp.stroke and not sp.path.is_empty:
            out.extend(sp.path.transformed(m))
    return out


def _member_dashes(item: dict, o: Outline, lines: list, mode) -> list | None:
    """A member's own dashes, as [(middle, half its length)] on the page: as it lays them out on its own
    (mode true), or with one centred where each line joins it ("joins"). None for a solid line."""
    from .resolve import make_stroke
    s = make_stroke(item.get("stroke"))
    if s is None or not s.dash:
        return None
    path = _own_path(item)
    centre = None
    if mode == "joins":
        at = [p for _id, p in joins(o, lines)]
        if at:
            centre = []
            for pieces, closed in _subpaths(path):
                sub = _Sub(pieces, closed)
                if sub.length <= 1e-9:
                    centre.append([])
                    continue
                meas = _Measure(sub)
                centre.append([float(u) for u in meas.at([o.on_page(p) for p in at])])
    out = []
    for sub, spans in _spans(path, s, centre):
        L = sub.length
        for a, b in spans:
            mid = (a + b) / 2
            out.append((sub.point(mid % L if sub.closed else min(mid, L)), (b - a) / 2))
    return out


@dataclass
class _Owner:
    item: dict
    o: Outline
    top: _Measure
    key: tuple
    hidden: list
    dashes: list | None = None
    src: int = -1


def kept(each: list, bands: list, edge: dict | None, look: dict, outline: Path, back: Matrix, dashes, hide: list,
         fusing: list) -> Kept | None:
    """The line round the shapes in runs (Kept): where each member's own dashes go (dashes: fuse_dashes),
    and what's left out (hide: fuse_hide). None where that changes nothing: then it's drawn as ever.
    each: [(member, its areas)] as fuse._fused has them; back: from the page to where those are."""
    from .fuse import is_line
    from .resolve import make_stroke
    line = look.get("stroke") if edge is not None and edge.get("stroke") else None
    if not line or not outline.segs:
        return None
    every = [it for it in fusing if is_line(it)]
    lines = {it["id"]: it for it in every if it.get("id")}
    owners = []
    for it, _areas in each:
        if it.get("area") or is_line(it):
            continue
        try:
            o = Outline(it)
        except (ValueError, KeyError, IndexError, TypeError):
            continue
        owners.append(_Owner(it, o, _Measure(o.sub, back @ o.m), _dash_key(it.get("stroke")) if it.get("stroke") else _dash_key(line),
                             intervals(o, hide or [], lines) if o.id else []))
    if not owners:
        return None
    base = _dash_key(line)
    width = float(line.get("width", 1.0))
    alone = _beside_fills(each, owners, width) if dashes else set()
    # (as they were, where they're all dashed alike, is as without it, but next to an area fill; spaced to the
    # joins never is)
    active = bool(dashes) and (dashes == "joins" or len({w.key for w in owners if w.item.get("stroke")} | {base}) > 1
                               or bool(alone))
    if not active and not any(w.hidden for w in owners):
        return None
    if active:
        for w in owners:
            if w.item.get("stroke"):
                w.dashes = _member_dashes(w.item, w.o, every, dashes)
    alone = {i for i in alone if owners[i].dashes is not None}
    line_stroke = make_stroke(line)
    page = back.inverse()
    if active:   # (the members with a line of their own have its dashes; the rest the line's)
        for i, w in enumerate(owners):
            w.src = i if w.item.get("stroke") else -1
    subs, differs = [], False
    for curve in outline.subpaths():
        for pieces, closed in _subpaths(curve):
            sub = _Sub(pieces, closed)
            if sub.length <= 1e-6:
                continue
            runs = _runs(sub, owners, active, page, width)
            meas = None
            # What's drawn of each: the member's own dashes, or the line's laid out along the whole curve
            own = None
            if line_stroke is not None and line_stroke.dash:
                whole = Path()
                sub.emit(0.0, sub.length, whole)
                own = [(a, b) for _sub, spans in _spans(whole, line_stroke) for a, b in spans]
            out = []
            for r, src in runs:
                differs = differs or r.hidden or src >= 0
                if src in alone:   # (drawn whole along its own outline, below)
                    r.hidden, r.on = True, []
                    out.append(r)
                    continue
                if src >= 0:
                    if owners[src].dashes is not None:
                        meas = meas or _Measure(sub)
                        r.solid, r.on = False, _mapped(owners[src].dashes, back, meas, r.a, r.b)
                        r.cap = (owners[src].item.get("stroke") or {}).get("cap", "flat")
                elif own is not None:
                    r.solid, r.on = False, _clipped(own, sub.length, r.a, r.b, closed)
                out.append(r)
            subs.append((sub, out))
    for i in sorted(alone):
        subs += _whole(owners[i], back, _inside_others(each, owners, i))
    if not differs:
        return None
    return Kept(subs, _bridges(owners, bands, hide or [], lines, back))


def _beside_fills(each: list, owners: list, width: float) -> set:
    """The members with dashes of their own next to an area fill among them. The fill counts as inside the outline
    round them all, so their edges along it are inside too and would go, cut off where it starts; but an area fill
    is made from the lines round it and has no line of its own to cover their edge with. So each of these is drawn
    whole along its own outline, with its own dashes, over the fill as it is when they're not fused."""
    from .fuse import _polygon
    fills = [_polygon(a) for it, areas in each if it.get("area") for a in areas]
    if not fills:
        return set()
    fill = shapely.unary_union(fills)
    return {i for i, w in enumerate(owners) if w.key != ("solid",) and w.item.get("stroke") and w.top.line.distance(fill) <= width}


def _inside_others(each: list, owners: list, i: int):
    """What the other shapes among them cover, but their edges: a member's line inside any of them goes, as ever."""
    from .fuse import _polygon
    other = {id(w.item) for j, w in enumerate(owners) if j != i}
    polys = [_polygon(a) for it, areas in each if id(it) in other for a in areas]
    return shapely.unary_union(polys).buffer(-ON_EDGE) if polys else None


def _whole(w: _Owner, back: Matrix, others=None) -> list:
    """A member's own outline as curves of the line round them ([(sub, [Run])], where the outline is): its own
    dashes all round, but what's left out of it and what's inside the other shapes (others)."""
    path = Path()
    w.o.sub.emit(0.0, w.o.L, path)
    cap = (w.item.get("stroke") or {}).get("cap", "flat")
    out = []
    for pieces, closed in _subpaths(path.transformed(back @ w.o.m)):
        sub = _Sub(pieces, closed)
        if sub.length <= 1e-6:
            continue
        meas, L = _Measure(sub), sub.length
        under = []
        if others is not None and not others.is_empty:
            cut = meas.line.intersection(others)
            for piece in getattr(cut, "geoms", [cut]):
                if piece.geom_type != "LineString" or piece.length <= SAME:
                    continue
                if piece.is_closed:   # (all of it)
                    under.append((0.0, L))
                    continue
                # (from where it starts on, past the curve's start if it runs on round it: a closed curve's pieces can)
                a, b = (float(u) for u in meas.at([piece.coords[0], piece.coords[-1]]))
                if abs((b - a) % L - piece.length) > abs((a - b) % L - piece.length):
                    a, b = b, a
                under.append((a, a + (b - a) % L))
        cuts = sorted({0.0, L, *(v % L for a, b in [*w.hidden, *under] for v in (a, b) if 0 < v % L < L)})
        runs = []
        for a, b in zip(cuts, cuts[1:]):
            if b - a <= SAME:
                continue
            mid = (a + b) / 2
            hid = (_inside(mid, w.hidden, w.o.L) if w.hidden else False) or any(x <= m <= y for x, y in under for m in (mid, mid + L))
            runs.append(Run(a, b, hidden=hid, solid=False, on=[] if hid else _mapped(w.dashes, back, meas, a, b), cap=cap))
        out.append((sub, runs))
    return out


def _runs(sub: _Sub, owners: list, active: bool, page: Matrix, width: float) -> list[tuple[Run, int]]:
    """A curve of the outline in runs, each with whose dashes it has (an owner's index, or -1: the line's
    own) and whether it's left out: by what's at places along it, closely between where that changes."""
    L = sub.length

    def key_of(at: list) -> list:
        pts = np.array([sub.point(a % L if sub.closed else min(a, L)) for a in at])
        far = np.array([w.top.far(pts) for w in owners])
        keys = []
        pos = {}
        for k in range(len(at)):
            d = far[:, k]
            best = float(d.min())
            if best > ON_EDGE:
                keys.append((-1, False))
                continue
            i = max(j for j in range(len(owners)) if d[j] <= best + 1e-3)
            w = owners[i]
            hid = False
            if w.hidden:
                if i not in pos:
                    pos[i] = w.top.at(pts)
                hid = _inside(float(pos[i][k]), w.hidden, w.o.L)
            keys.append((w.src, hid))
        return keys
    n = max(16, math.ceil(L / STEP))
    at = [L * k / n for k in range(n)]
    keys = key_of(at)
    if len(set(keys)) == 1:
        return [(Run(0.0, L, keys[0][1]), keys[0][0])]
    cuts = []
    for k in range(n):
        j = (k + 1) % n
        if keys[k] == keys[j] or (not sub.closed and j == 0):
            continue
        lo, hi = at[k], at[j] if j else L
        for _ in range(18):
            mid = (lo + hi) / 2
            lo, hi = (mid, hi) if key_of([mid])[0] == keys[k] else (lo, mid)
        cuts.append(((lo + hi) / 2, keys[j]))
    if not sub.closed:
        cuts = [(0.0, keys[0])] + cuts
        runs = [(a, cuts[i + 1][0] if i + 1 < len(cuts) else L, key) for i, (a, key) in enumerate(cuts)]
    else:
        runs = [(a, cuts[i + 1][0] if i + 1 < len(cuts) else cuts[0][0] + L, key) for i, (a, key) in enumerate(cuts)]
    # (a stretch shorter than the line is wide is where two edges meet: it goes with the one before,
    # but what's left out is as it was chosen)
    merged = []
    for a, b, key in runs:
        if merged and (key == merged[-1][2] or (b - a < width and key[1] == merged[-1][2][1])):
            merged[-1] = (merged[-1][0], b, merged[-1][2])
        else:
            merged.append((a, b, key))
    if sub.closed and len(merged) > 1 and (merged[0][2] == merged[-1][2]
                                           or (merged[0][1] - merged[0][0] < width and merged[0][2][1] == merged[-1][2][1])):
        first = merged.pop(0)
        merged[-1] = (merged[-1][0], first[1] + L, merged[-1][2])
    if len(merged) == 1 and sub.closed:
        merged = [(0.0, L, merged[0][2])]
    return [(Run(a, b, key[1]), key[0]) for a, b, key in merged]


def _clipped(spans: list, L: float, a: float, b: float, closed: bool) -> list[tuple[float, float]]:
    """Dashes (from, to) along a curve, as much of them as is between a and b (round the start of a closed one)."""
    out = []
    for u0, u1 in spans:
        for shift in ((-L, 0.0, L, 2 * L) if closed else (0.0,)):
            x0, x1 = u0 + shift, u1 + shift
            if x1 - x0 <= DOT_AT_MOST:
                if a - 1e-9 <= x0 <= b + 1e-9:
                    out.append((x0, x0))
            elif x1 > a and x0 < b:
                out.append((max(x0, a), min(x1, b)))
    return sorted(set(out))


def _mapped(dashes: list, back: Matrix, meas: _Measure, a: float, b: float) -> list[tuple[float, float]]:
    """A member's own dashes ([(middle on the page, half)]) where they are along a curve of the outline,
    those of them on it, as much of each as is between a and b."""
    if not dashes:
        return []
    mids = np.array([back.apply(*m) for m, _h in dashes])
    us, far = meas.at(mids), meas.far(mids)
    spans = [(float(u) - h, float(u) + h) for u, d, (_m, h) in zip(us, far, dashes) if d <= 2 * ON_EDGE]
    return _clipped(spans, meas.length, a, b, meas.closed)


def _bridges(owners: list, bands: list, hide: list, lines: dict, back: Matrix) -> list:
    """Lines whose end a part of an outline is left out from, and which end next to it: carried on to it."""
    band_at = {it.get("id"): i for i, it in enumerate(bands) if it.get("id")}
    out = []
    for w in owners:
        for e in hide:
            if not isinstance(e, (list, tuple)) or len(e) != 3 or e[0] != w.o.id:
                continue
            for v, side in zip(e[1:], (-1, 1)):
                if not isinstance(v, str) or v not in band_at or v not in lines:
                    continue
                got = comes_to(lines[v], w.o)
                if got is None:
                    continue
                s = place_of_line(lines[v], w.o, side)
                at, to = back.apply(*got[0]), back.apply(*w.o.on_page(s))
                if math.dist(at, to) > SAME:
                    out.append((band_at[v], at, to))
    return out


def band(k: Kept, line: dict, by: float, kind: str, outline: Path) -> list:
    """What the line round the shapes paints in its runs (kept), `by` points wider all round (the
    outline round it): each run's dashes, or all of it, with the line's ends where it starts or stops
    and joined where two runs meet; with an outline that runs on through the gaps (both_filled) all of
    each run that's drawn; for one on one side only (inside, outside_only), a band along the edge too."""
    from .fuse import _covered
    from .resolve import make_stroke
    w = float(line.get("width", 1.0))
    W, line_cap = w + 2 * by, line.get("cap", "flat")
    solid = make_stroke({**line, "dash": "solid", "width": W})
    gaps = by > 0 and kind == "both_filled"
    out, edges, dashed_any = [], [], False

    def on_of(r: Run) -> list:
        return [(r.a, r.b)] if r.solid or gaps else r.on

    def piece(sub: _Sub, u0: float, u1: float, j0: bool, j1: bool, cap: str) -> None:
        ext = {"round": 0.0, "square": w / 2 + by}.get(cap, by)   # (an end grown by `by`: _contours)
        e0, e1 = (W / 2 if j0 else ext), (W / 2 if j1 else ext)
        p = Path()
        sub.emit(u0 - e0, u1 + e1, p)
        r0, r1 = cap == "round" and not j0, cap == "round" and not j1
        out.extend(_covered(p, Stroke(width=W, cap="round" if r0 and r1 else "flat", join=solid.join, miter_limit=solid.miter_limit)))
        for u, r in ((u0, r0), (u1, r1)):
            if r and not (r0 and r1):
                d = Path()
                sub.emit(u, u, d)
                out.extend(_covered(d, Stroke(width=W, cap="round", join="round")))
    for sub, runs in k.subs:
        L, n = sub.length, len(runs)
        if all(not r.hidden for r in runs) and all(r.solid or gaps for r in runs) and sub.closed:
            whole = Path()
            sub.emit(0.0, L, whole)
            out += _covered(whole, solid)
            continue
        for i, r in enumerate(runs):
            if r.hidden:
                continue
            dashed_any = dashed_any or not r.solid
            seen = Path()
            sub.emit(r.a, r.b, seen)
            edges.append(seen)
            prev = runs[i - 1] if (sub.closed or i > 0) else None
            nxt = runs[(i + 1) % n] if (sub.closed or i + 1 < n) else None
            ivs = on_of(r)
            for u0, u1 in ivs:
                j0 = abs(u0 - r.a) < SAME and prev is not None and not prev.hidden and bool(on_of(prev)) and abs(on_of(prev)[-1][1] - prev.b) < SAME
                j1 = abs(u1 - r.b) < SAME and nxt is not None and not nxt.hidden and bool(on_of(nxt)) and abs(on_of(nxt)[0][0] - nxt.a) < SAME
                piece(sub, u0, u1, j0, j1, r.cap if r.cap and not (r.solid or gaps) else line_cap)
    if by > 0 and dashed_any and kind in ("inside", "outside_only"):
        for p in edges:
            out += _covered(p, Stroke(width=2 * by, cap="round", join="round"))
    return out


def strip(k: Kept, half: float) -> list:
    """Along what's left out of the line round the shapes, `half` points either side: where lines that join it
    as lines are no longer cut off inside the shapes (fuse._banded), as no line of theirs is there to cover
    their edge."""
    from .fuse import _covered
    path = Path()
    for sub, runs in k.subs:
        for r in runs:
            if r.hidden and r.b - r.a > SAME:
                sub.emit(r.a, r.b, path)
    if not path.segs:
        return []
    return _covered(path, Stroke(width=2 * half, cap="flat", join="round"))


def bridge(at, to, stroke: dict, by: float) -> list:
    """A line carried on from its end to the outline it opens into, `by` wider all round: round ends
    for a round line; otherwise square on past both ends, so the corners there are whole."""
    from .fuse import _covered
    W = float(stroke.get("width", 1.0)) + 2 * by
    p = Path().move_to(*at).line_to(*to)
    if stroke.get("cap", "flat") == "round":
        return _covered(p, Stroke(width=W, cap="round", join="round"))
    return _covered(p.extended(W / 2, W / 2), Stroke(width=W, cap="flat", join="miter"))


# What the editor can leave out --------------------------------------------------------------


def _setup(group: dict):
    """A fused group's members as they fuse, and which of them are closed and part of the line round
    it: (fusing, lines by id, [Outline], areas of the others by id, line width)."""
    from . import fuse
    edges = fuse.picture_edges(group.get("items", []))
    fusing = [it for it in (fuse.as_shape(m, m.get("id") in edges) for m in fuse.members(group.get("items", []))) if fuse._shows(it)]
    edge, inner = fuse.look_from(fusing, *(next((it for it in fusing if group.get(k) and it.get("id") == group[k]), None)
                                         for k in ("fuse_line", "fuse_fill")))
    look = fuse.look_of(edge, inner)
    width = float((look.get("stroke") or {}).get("width", 0.0))
    lines = {it["id"]: it for it in fusing if fuse.is_line(it) and it.get("id")}
    outlines, areas = [], {}
    for it in fusing:
        if fuse.is_band(it, edge, inner):
            continue
        if not fuse.is_line(it) and it.get("id"):
            try:
                outlines.append(Outline(it))
            except (ValueError, KeyError, IndexError, TypeError):
                pass
        poly = shapely.unary_union([fuse._polygon(a) for a in fuse._area(it, width, Matrix())])
        areas[it.get("id") or id(it)] = poly
    return fusing, lines, outlines, areas, width


def _splits(o: Outline, outlines: list, lines: dict) -> list[tuple[float, str | None]]:
    """Where a member's outline is in parts: its stretches' starts, where lines join it (with their ids)
    and where other members' outlines cross it."""
    out = [(s, None) for s in o.starts()] + [(s, i) for i, s in joins(o, list(lines.values())) if i]
    for other in outlines:
        if other is o:
            continue
        cross = o.page.line.intersection(other.page.line)
        for g in shapely.get_parts(cross):
            if g.geom_type == "Point":
                out.append((float(o.page.at([(g.x, g.y)])[0]), None))
    out.sort(key=lambda x: (x[0], x[1] or ""))   # (a line's id and none at one place)
    kept_: list[tuple[float, str | None]] = []
    for s, i in out:
        if kept_ and abs(s - kept_[-1][0]) < 0.02:
            if i and not kept_[-1][1]:
                kept_[-1] = (kept_[-1][0], i)
            continue
        kept_.append((s % o.L, i))
    if len(kept_) > 1 and abs(kept_[0][0] + o.L - kept_[-1][0]) < 0.02:
        last = kept_.pop()
        if last[1] and not kept_[0][1]:
            kept_[0] = (kept_[0][0], last[1])
    return kept_


def _express(o: Outline, s: float, refs: dict, side: int = 0) -> float | str:
    """A place as it's kept: a line's id if one joins there (refs: {id: {side: place}}, side as for
    place_of_line), a stretch's start if it's one, else how far round."""
    for i, at in refs.items():
        got = at.get(side) if isinstance(at, dict) else at
        if got is not None and min(abs(s - got), o.L - abs(s - got)) < 0.02:
            return i
    for a in o.starts():
        if min(abs(s - a), o.L - abs(s - a)) < 0.02:
            return round(o.t_at(a + 1e-7)) % o.n
    return round(o.t_at(s), 5)


def _named(o: Outline) -> str:
    it = o.item
    if it.get("name"):
        return str(it["name"])
    if it.get("picture"):
        return "Picture"
    return {"rect": "Rectangle", "roundRect": "Rounded rectangle", "ellipse": "Oval"}.get(it.get("geom", ""), "Shape")


def openings(group: dict, setup=None) -> list[list]:
    """Where two or more lines from the same thing (a member, or members that touch) end on or next to a
    closed member: the part of its line between their ends that faces that thing, as [id, line, line]."""
    fusing, lines, outlines, areas, _width_ = setup or _setup(group)
    out = []
    for o in outlines:
        near = []
        for ln in lines.values():
            if comes_to(ln, o) is not None:
                near.append(ln)
        if len(near) < 2:
            continue
        # What touches what, without this member
        others = [it for it in fusing if it.get("id") != o.id]
        prints = []
        for it in others:
            if it.get("type") == "line" and len(it.get("points") or []) >= 2:
                prints.append(LineString(it["points"]))
            else:
                try:
                    prints.append(Outline(it).area())
                except (ValueError, KeyError, IndexError, TypeError):
                    prints.append(Point(0, 0).buffer(0))
        parent = list(range(len(others)))

        def root(i):
            while parent[i] != i:
                parent[i] = parent[parent[i]]
                i = parent[i]
            return i
        for i in range(len(others)):
            for j in range(i + 1, len(others)):
                if not prints[i].is_empty and not prints[j].is_empty and prints[i].distance(prints[j]) <= reach(others[i], others[j]):
                    parent[root(j)] = root(i)
        index = {id(it): i for i, it in enumerate(others)}
        groups: dict[int, list] = {}
        for ln in near:
            groups.setdefault(root(index[id(ln)]), []).append(ln)
        # (no one thing with two: two lines that come to it from two, as a flare's from the two ends of what it starts at)
        if len(near) == 2 and all(len(its) < 2 for its in groups.values()):
            two = [root(index[id(ln)]) for ln in near]
            groups = {two[0]: list(near)}
            for i in range(len(others)):
                if root(i) == two[1]:
                    parent[i] = two[0]
                    parent[two[1]] = two[0]
        for g, its in groups.items():
            if len(its) < 2:
                continue
            thing = shapely.unary_union([prints[i] for i in range(len(others)) if root(i) == g])
            at = sorted((place_of_line(ln, o), ln["id"]) for ln in its)
            best = None
            for k in range(len(at)):   # (all of them but the gap after the k-th)
                start, stop = at[(k + 1) % len(at)], at[k]
                span = (stop[0] - start[0]) % o.L
                if span <= SAME:
                    continue
                pts = [o.on_page(start[0] + span * f / 24) for f in range(25)]
                mean = float(np.mean(shapely.distance(thing, shapely.points(pts))))
                if best is None or mean < best[0]:
                    best = (mean, [o.id, start[1], stop[1]])
            if best:
                out.append(best[1])
    return out


def choices(group: dict) -> dict:
    """What of a fused group's line the editor can leave out, on the page. pieces: each part of each closed
    member's line on the fused outline, between its corners and where lines join it or other outlines
    cross it ({id, from, to, pts, off, name}); members: each closed member, how each of its sides is drawn
    (for a box or an oval) and whether it's open between the lines that come to it (None if none do):
    {id, name, sides: [{side, own, state}], open}, states "on", "off" or "mixed"."""
    setup = _setup(group)
    fusing, lines, outlines, areas, _w = setup
    hide = group.get("fuse_hide") or []
    pieces, members, found = [], [], openings(group, setup)
    names = [_named(o) for o in outlines]   # (two of the same name numbered, as they're listed)
    names = [f"{n} {names[:i + 1].count(n)}" if names.count(n) > 1 else n for i, n in enumerate(names)]
    for o, called in zip(outlines, names):
        hidden = intervals(o, hide, lines)
        cuts = _splits(o, outlines, lines)
        others = [a for i, a in areas.items() if i != o.id and not a.is_empty]
        for j, (s0, i0) in enumerate(cuts):
            s1, i1 = cuts[(j + 1) % len(cuts)]
            span = (s1 - s0) % o.L or (o.L if len(cuts) == 1 else 0.0)
            if span < 0.02:
                continue
            mid = s0 + span / 2
            here = Point(o.on_page(mid))
            if any(a.buffer(-0.05).contains(here) for a in others):
                continue
            n = max(8, math.ceil(span))
            k = o.stretch_of(mid)
            name = o.name_of(k) if span >= o.cuts[k][1] - 0.05 else f"Part of the {o.name_of(k).lower()}"
            pieces.append({"id": o.id, "from": i0 or _express(o, s0, {}), "to": i1 or _express(o, s1, {}),
                           "pts": [[round(v, 3) for v in o.on_page(s0 + span * f / n)] for f in range(n + 1)],
                           "off": _inside(mid, hidden, o.L), "name": f"{name} of {called}"})
        sides = []
        if o.kind in ("box", "oval"):
            for page_side, own in o.sides().items():
                a, long = o.cuts[2 * own + 1]
                if long <= 0:
                    continue
                probe = [a + long * (f + 0.5) / 40 for f in range(40)]
                got = [_inside(s, hidden, o.L) for s in probe]
                sides.append({"side": page_side, "own": own, "state": "off" if all(got) else "mixed" if any(got) else "on"})
        opens = [e for e in found if e[0] == o.id]
        state = None
        if opens:
            got = []
            for _id, a, b in opens:
                sa, sb = place(o, a, lines, -1), place(o, b, lines, 1)
                span = (sb - sa) % o.L
                got += [_inside(sa + span * (f + 0.5) / 40, hidden, o.L) for f in range(40)]
            state = "on" if all(got) else "mixed" if any(got) else "off"
        members.append({"id": o.id, "name": called, "sides": sides, "open": state})
    return {"pieces": pieces, "members": members}


def edit(group: dict, op: dict) -> list:
    """A fused group's fuse_hide changed: op {"piece": [id, from, to]} leaves that part out, or draws it
    again if it is; {"side": [id, own side, off]}; {"open": [id, on]}, between the lines that come to that
    member (openings); {"all": true} draws all of it."""
    if op.get("all"):
        return []
    setup = _setup(group)
    fusing, lines, outlines, _areas, _w = setup
    by_id = {o.id: o for o in outlines}
    hide = [list(e) for e in (group.get("fuse_hide") or []) if isinstance(e, (list, tuple)) and len(e) == 3]
    changes: dict[str, tuple[list, list]] = {}   # id: (spans to add, spans to take away)

    def span_of(o, a, b):
        sa, sb = place(o, a, lines, -1), place(o, b, lines, 1)
        if sa is None or sb is None:
            return None
        span = (sb - sa) % o.L or (o.L if a == b else 0.0)
        return (sa % o.L, sa % o.L + span) if span > SAME else None
    if "piece" in op:
        mid_, a, b = op["piece"]
        o = by_id.get(mid_)
        sp = span_of(o, a, b) if o else None
        if sp:
            off = _inside((sp[0] + sp[1]) / 2, intervals(o, hide, lines), o.L)
            changes[mid_] = ([], [sp]) if off else ([sp], [])
    elif "side" in op:
        mid_, own, off = op["side"]
        o = by_id.get(mid_)
        if o and o.kind in ("box", "oval"):
            a, long = o.cuts[2 * int(own) + 1]
            if long > 0:
                changes[mid_] = ([(a, a + long)], []) if off else ([], [(a, a + long)])
    elif "open" in op:
        which, on = op["open"]
        for mid_, a, b in openings(group, setup):
            o = by_id.get(mid_)
            sp = span_of(o, a, b) if o and mid_ == which else None
            if sp:
                add, cut = changes.setdefault(mid_, ([], []))
                (add if on else cut).append(sp)
    out = [e for e in hide if e[0] not in changes]
    for mid_, (add, cut) in changes.items():
        o = by_id[mid_]
        spans = _merged(intervals(o, hide, lines) + add, o.L)
        spans = _less(spans, cut, o.L) if cut else spans
        refs = {i: {k: place_of_line(lines[i], o, k) for k in (-1, 1)}
                for i in {v for e in hide if e[0] == mid_ for v in e[1:] if isinstance(v, str) and v in lines}
                | {i for i, _s in joins(o, list(lines.values())) if i}
                | {v for m_, a_, b_ in (openings(group, setup) if "open" in op else []) if m_ == mid_ for v in (a_, b_)}}
        for a, b in spans:
            x = _express(o, a, refs, -1)
            out.append([mid_, x, x] if b - a >= o.L - SAME else [mid_, x, _express(o, b % o.L, refs, 1)])
    return out
