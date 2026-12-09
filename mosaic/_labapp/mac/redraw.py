"""A window coming back on screen redraws all of itself, checks once it has settled that it did,
cures what is still missing step by step, and says so in the log (Mac).

2026-11-25: after Matthew swiped between full-screen spaces, part of mosaic's full-screen window
(Liquid Glass on, on an external display) stayed blank, a flat colour, until a click. From then on
each return redrew the window and compared a capture taken 1 s later with one taken as it left.

2026-12-09: that comparison mostly measured the system's own animations. A window's capture
(CGWindowListCreateImageFromArray) is the window as the window server shows it at that moment:
slid part of the way across during a space swipe (the rest of the picture empty), shrunk while it
is minimised or restored, scaled or tilted in Mission Control. In mosaic's log from 11-25 to 12-08,
1442 of 1955 returns couldn't be compared at all (one of the two captures was a scaled one), 42 of
the 53 returns that "looked blank" went off screen again within 2.5 s (a swipe through or past the
window), and of the kept "still blank" captures of windows that stayed, six were a slid, tilted or
out of date reference beside a drawn window, and one (12-02, 3 h away) a window not yet anywhere
on screen. A window ordered back in is also faded and scaled in for its first ~0.2 s, and after
45 s away WebKit took 1.7 s to put its first drawing on screen (2026-12-09, a test window). So now:

- On a return (the window's occlusion state turns visible) its views are marked for drawing and
  its page paints itself again (REPAINT_JS), at once, as before.
- The check waits for the window to settle: on screen, on the active space, SETTLE s after the
  return and after the last space change, and two captures POLL s apart the window's own size and
  alike (nothing moving it). A window that goes off again first, or hasn't settled GIVE_UP s after
  its return, isn't checked; the log says which.
- The settled capture is compared with the page's own picture, taken then (WebKit draws it afresh
  for WKWebView's snapshot), not with an earlier capture: the cells where the page has something
  drawn and the window shows one flat colour are what's missing (unpainted()). What changed while
  the window was away no longer counts.
- Where BLANK_SHARE or more is missing, the cure goes in STEPS, each checked the same way before
  the next: wait (nothing done: a second look, as WebKit may just be late), commit (WebKit asked
  to draw and put its next drawing on screen), repaint (the page
  paints its body on a new layer), visibility (the web view hidden and shown, which WebKit takes as
  newly on screen and draws all of it), resize (the web view a point narrower and back: laid out
  and drawn again), and, only where the app gives one, reload (the app's own, which keeps its
  unsaved work or declines). After PAUSE_AFTER returns in a row that no step cured, a window gets
  only the steps nobody sees (wait, commit, repaint) until one is cured: the check may be misreading
  that window, and hiding or resizing it on every return would be worse than what it cures.
- Each return writes one line to the app's log (what the app prints is kept there): "Window back
  on screen (window N, away X s): check 2: ..." with what was found, the step that cured it, and
  what may have led to it: a space change, a wake or a display change near the return, the
  system's memory pressure, whether WebKit had the page's process suspended or its layer tree
  frozen, how soon the page answered and WebKit put a drawing on screen, the window's state.
- The captures of the last RETURNS_KEPT checked returns are kept as small JPEGs in
  <folder>/returns, and those found blank beyond that. They stay on this computer (a problem
  report takes only the log).
"""
from __future__ import annotations

import os
import sys
import threading
import time

CHECK = 2               # the check's version, named in each line (the first, 11-25, wrote none)
SETTLE = 0.6            # s after a return and after a space change before a window counts as settled
POLL = 0.15             # s between the captures that tell whether it's still moving
GIVE_UP = 8.0           # s after a return: a window not settled by then isn't checked
STEP_WAIT = 0.5         # s after a cure step before the window is looked at again
STEP_GIVE_UP = 4.0      # s after a step: a window not settled again by then ends the cure
ANSWER_WAIT = 3.0       # s the page is given to hand over its picture
RECENT = 60.0           # s: a space change, wake or display change this near a return is named
RETURNS_KEPT = 40       # checked returns whose captures are kept
BLANK_KEPT = 20         # and returns found blank, besides those
THUMB_WIDTH = 480       # px, the kept captures' width
PAGE_WIDTH = 480        # pt, the width the page's own picture is taken at
CAPTURE_WIDTH = 960     # px, captures made at most this wide as they're taken (the check needs far less)
GRID = (32, 18)         # cells the page is divided into for the check
FLAT = 2.5              # a cell whose pixels vary less than this (standard deviation, 0-255) is flat
DETAILED = 6.0          # and one varying more than this has something drawn in it
BLANK_SHARE = 0.10      # the share of the page with something drawn in it, flat on screen, for it to be blank
MOVED = 2.0             # mean difference (0-255) between two captures above which the window is moving
STEPS = ("wait", "commit", "repaint", "visibility", "resize", "reload")
UNSEEN = ("wait", "commit", "repaint")   # the steps that change nothing on screen themselves
PAUSE_AFTER = 3         # returns in a row no step cured, after which only UNSEEN steps are tried
REPAINT_JS = """(() => { const b = document.body; if (!b) return 0;
  const was = b.style.willChange; b.style.willChange = "opacity";
  requestAnimationFrame(() => requestAnimationFrame(() => { b.style.willChange = was; }));
  window.__labappRepaints = (window.__labappRepaints || 0) + 1; return window.__labappRepaints; })()"""

_state: dict = {"windows": {}, "observer": None, "seen": {}, "spi": None}


# The check (no AppKit: tested on its own) ---------------------------------------------------------

def _grey(im):
    """A picture over mid grey where it's see-through (as capture() gives a window), in grey."""
    from PIL import Image
    if im.mode in ("RGBA", "LA", "PA") or (im.mode == "P" and "transparency" in im.info):
        back = Image.new("RGBA", im.size, (128, 128, 128, 255))
        back.alpha_composite(im.convert("RGBA"))
        im = back
    return im.convert("L")


def _cells(im) -> list[float]:
    """A picture's GRID cells, each its pixels' standard deviation (0-255)."""
    from PIL import ImageStat
    small = _grey(im).resize((GRID[0] * 8, GRID[1] * 8))
    return [ImageStat.Stat(small.crop((gx * 8, gy * 8, gx * 8 + 8, gy * 8 + 8))).stddev[0]
            for gy in range(GRID[1]) for gx in range(GRID[0])]


def unpainted(page, shown) -> tuple[bool, float]:
    """Whether a window shows its page: page, the page's own picture now (PIL, see-through where
    the page paints nothing); shown, the window's capture where its web view is. The share of GRID
    cells where the page has something drawn and the window one flat colour; BLANK_SHARE or more is
    blank. Returns (blank, that share)."""
    went = sum(1 for p, s in zip(_cells(page), _cells(shown)) if p > DETAILED and s < FLAT)
    share = went / (GRID[0] * GRID[1])
    return share >= BLANK_SHARE, share


def moving(a, b) -> bool:
    """Whether two captures POLL s apart show the window moving: either missing, sizes differing
    (shrunk or grown as the system animates it), or the pictures differing by more than MOVED."""
    if a is None or b is None or a.size != b.size:
        return True
    from PIL import ImageChops, ImageStat
    size = (GRID[0] * 8, GRID[1] * 8)
    return ImageStat.Stat(ImageChops.difference(_grey(a).resize(size), _grey(b).resize(size))).mean[0] > MOVED


def settle_verdict(now: float, since: float, space_at: float | None, look: dict,
                   wait: float = SETTLE, give_up: float = GIVE_UP) -> str:
    """What a window's latest look means while it settles after a return (or a cure step) at
    since: "ready" (check it now), "wait", "gone" (off screen again, not checked) or "unsettled"
    (give_up s and still moving). look: visible (its occlusion state), left (it went off screen
    after since), on_space (on the active space), mini (minimised), size_ok (the capture is the
    window's own size), moving (moving() on the last two captures), drawn (WebKit has put a drawing
    on screen since; None: not known). space_at: the last space change. A window WebKit hasn't drawn
    by give_up is checked all the same (its first drawing after a long time away can take seconds)."""
    if look.get("left") or not look.get("visible"):
        return "gone"
    still = (not look.get("mini") and look.get("on_space") and now - since >= wait
             and (space_at is None or now - space_at >= wait) and look.get("size_ok") and not look.get("moving"))
    if still and look.get("drawn") is not False:
        return "ready"
    if now - since > give_up:
        return "ready" if still else "unsettled"
    return "wait"


def cure(steps, do, look) -> tuple[str | None, list]:
    """The cure: each step in turn until look(step) finds the window drawn. do(step) runs a step on
    the window (False: it can't be done here, skipped; None: done); look(step) -> (blank, share), or
    a str saying why it couldn't look (the window went off screen, say), which ends the cure.
    Returns (the step that cured it or None, [(step, share or the reason)])."""
    tried: list = []
    for step in steps:
        if do(step) is False:
            continue
        seen = look(step)
        if isinstance(seen, str):
            tried.append((step, seen))
            return None, tried
        blank, share = seen
        tried.append((step, share))
        if not blank:
            return step, tried
    return None, tried


def ladder(uncured_in_a_row: int) -> tuple:
    """The steps for a window found blank: all STEPS, or only UNSEEN ones after PAUSE_AFTER
    returns in a row that no step cured."""
    return STEPS if uncured_in_a_row < PAUSE_AFTER else UNSEEN


def _pc(share) -> str:
    return f"{share * 100:.0f}%" if isinstance(share, float) else str(share)


def verdict_text(found, cured_by=None, tried=()) -> str:
    """The line's finding. found: the share missing once settled, or why it wasn't checked."""
    if not isinstance(found, float):
        return f"not checked: {found}"
    if found < BLANK_SHARE:
        return f"drawn ({_pc(found)} missing)"
    steps = ", ".join(f"{s} {_pc(v)}" for s, v in tried)
    if cured_by:
        return f"BLANK when settled ({_pc(found)} of the page missing); cured by {cured_by} ({steps})"
    return f"BLANK when settled ({_pc(found)} of the page missing); STILL BLANK after {steps or 'no step'}"


def line(number: int, away: float, text: str, facts: dict, state: dict) -> str:
    """One return's line in the log."""
    return f"Window back on screen (window {number}, away {away:.0f} s): check {CHECK}: {text}; {facts}; {state}"


def near(times: list, at: float, after: float = 0.0) -> str | None:
    """The time of the event in times nearest to at, within RECENT s before it or after s after,
    as an offset from it ("-12.3 s", "+0.4 s": after the return), else None."""
    close = [t - at for t in times if -RECENT <= t - at <= after]
    if not close:
        return None
    d = min(close, key=abs)
    return f"{d:+.1f} s"


def _keep(folder: str, stamp: str, images: dict, blank: bool) -> None:
    """The captures of one return as small JPEGs; the oldest beyond RETURNS_KEPT (BLANK_KEPT for
    those found blank) removed."""
    d = os.path.join(folder, "returns")
    os.makedirs(d, exist_ok=True)
    tag = "-blank" if blank else ""
    for name, im in images.items():
        if im is None:
            continue
        small = im.convert("RGBA")
        small = small.resize((THUMB_WIDTH, max(1, round(small.height * THUMB_WIDTH / small.width))))
        flat = _over(small)
        flat.save(os.path.join(d, f"{stamp}{tag}-{name}.jpg"), "JPEG", quality=70)
    for blank_ones, keep in ((False, RETURNS_KEPT), (True, BLANK_KEPT)):
        stamps = sorted({f.split("-", 2)[0] + "-" + f.split("-", 2)[1] for f in os.listdir(d)
                         if f.endswith(".jpg") and ("-blank-" in f) == blank_ones})
        for old in stamps[:-keep]:
            for f in os.listdir(d):
                if f.startswith(old + "-") and ("-blank-" in f) == blank_ones:
                    try:
                        os.remove(os.path.join(d, f))
                    except OSError:
                        pass


def _over(im):
    """RGBA over mid grey, as RGB."""
    from PIL import Image
    back = Image.new("RGBA", im.size, (128, 128, 128, 255))
    back.alpha_composite(im.convert("RGBA"))
    return back.convert("RGB")


# The window ---------------------------------------------------------------------------------------

def _pil(cgimage):
    """A CGImage as a PIL image (RGBA), or None."""
    import Quartz
    from PIL import Image
    if cgimage is None or Quartz.CGImageGetWidth(cgimage) < 2:
        return None
    w, h, row = Quartz.CGImageGetWidth(cgimage), Quartz.CGImageGetHeight(cgimage), Quartz.CGImageGetBytesPerRow(cgimage)
    data = bytes(Quartz.CGDataProviderCopyData(Quartz.CGImageGetDataProvider(cgimage)))
    info = Quartz.CGImageGetBitmapInfo(cgimage)
    little = (info & Quartz.kCGBitmapByteOrderMask) == Quartz.kCGBitmapByteOrder32Little
    return Image.frombuffer("RGBA", (w, h), data, "raw", "BGRA" if little else "ARGB", row, 1).copy()


def capture(number: int, width: int | None = None):
    """A window of this app as the window server shows it now (a PIL image, RGB over mid grey
    where it's see-through; made width px wide if it's wider), or None. Its info["window size"]
    is its size as captured (points). An app may capture its own windows without the screen
    recording permission. The capture is the window as it is being shown: slid, shrunk or tilted
    while the system animates it (hence settling before a check)."""
    import Quartz
    im = _pil(Quartz.CGWindowListCreateImageFromArray(Quartz.CGRectNull, [number],
                                                      Quartz.kCGWindowImageBoundsIgnoreFraming | Quartz.kCGWindowImageNominalResolution))
    if im is None:
        return None
    size = im.size
    if width and im.width > width:
        im = im.resize((width, max(1, round(im.height * width / im.width))))
    out = _over(im)
    out.info["window size"] = size
    return out


def describe(nswindow, webview) -> dict:
    """On the main thread: what the log says of a window on its return."""
    import AppKit
    f, web = nswindow.frame(), webview.frame()
    screen = nswindow.screen()
    holder = nswindow.contentView()
    return {
        "full screen": bool(nswindow.styleMask() & AppKit.NSWindowStyleMaskFullScreen),
        "key": bool(nswindow.isKeyWindow()), "app active": bool(AppKit.NSApp.isActive()),
        "on active space": bool(nswindow.isOnActiveSpace()),
        "glass": str(holder.identifier() or "") == "labapp.glass.content" if holder is not None else False,
        "window": [round(f.size.width), round(f.size.height)], "web view": [round(web.size.width), round(web.size.height)],
        "web view hidden": bool(webview.isHidden()), "in window": webview.window() == nswindow,
        "screen": f"{screen.localizedName()} x{screen.backingScaleFactor():g}" if screen is not None else None,
    }


def _look_native(rec) -> dict:
    """On the main thread: what settling needs to know of a window now, and where its web view is
    in its capture (left, top, right, bottom, in points from the window's top left)."""
    import AppKit
    nswindow, webview = rec["nswindow"], rec["webview"]
    f = nswindow.frame()
    r = webview.convertRect_toView_(webview.bounds(), None)
    h = f.size.height
    return {"visible": bool(nswindow.occlusionState() & AppKit.NSWindowOcclusionStateVisible),
            "on_space": bool(nswindow.isOnActiveSpace()), "mini": bool(nswindow.isMiniaturized()),
            "size": (round(f.size.width), round(f.size.height)),
            "web": (r.origin.x, h - r.origin.y - r.size.height, r.origin.x + r.size.width, h - r.origin.y)}


def _spi() -> bool:
    """Whether WebKit's own (unpublished) calls used here can be made: told when its next drawing
    is on screen, whether its layer tree is frozen (their blocks described to PyObjC once)."""
    if _state["spi"] is None:
        try:
            import objc
            for sel, args in ((b"_doAfterNextPresentationUpdate:", {0: {"type": b"^v"}}),
                              (b"_isLayerTreeFrozenForTesting:", {0: {"type": b"^v"}, 1: {"type": b"Z"}})):
                objc.registerMetaDataForSelector(b"WKWebView", sel, {"arguments": {2: {"callable": {
                    "retval": {"type": b"v"}, "arguments": args}}}})
            _state["spi"] = True
        except Exception:   # noqa: BLE001 (the check just knows less)
            _state["spi"] = False
    return _state["spi"]


def _when_drawn(webview, box: dict, key: str) -> bool:
    """On the main thread: ask WebKit to draw and say when its next drawing is on screen; box[key]
    becomes the seconds it took. False where WebKit has no such call."""
    if not (_spi() and webview.respondsToSelector_(b"_doAfterNextPresentationUpdate:")):
        return False
    t0 = time.time()

    def drawn():   # (a block WebKit calls: it must return nothing and never raise)
        try:
            box.setdefault(key, time.time() - t0)
        except Exception:   # noqa: BLE001
            pass
    webview._doAfterNextPresentationUpdate_(drawn)
    return True


def _frozen(webview, timeout: float = 1.0):
    """Off the main thread: whether WebKit has the page's layer tree frozen (it then puts nothing
    new on screen), None (not known), or "no answer" (the page's process didn't answer: as for a
    page hidden a while, whose process WebKit and the system slow down)."""
    if not (_spi() and webview.respondsToSelector_(b"_isLayerTreeFrozenForTesting:")):
        return None
    from . import on_main
    ev, box = threading.Event(), {}

    def answer(frozen):   # (a block WebKit calls: it must return nothing and never raise)
        try:
            box["frozen"] = bool(frozen)
            ev.set()
        except Exception:   # noqa: BLE001
            pass
    try:
        on_main(lambda: webview._isLayerTreeFrozenForTesting_(answer))
    except Exception:   # noqa: BLE001
        return None
    return box.get("frozen") if ev.wait(timeout) else f"no answer in {timeout:g} s"


def _process(webview) -> dict:
    """On the main thread: the page's process (its id) and whether WebKit has it suspended."""
    out = {}
    for key, sel in (("pid", "_webProcessIdentifier"), ("suspended", "_isSuspended")):
        try:
            if webview.respondsToSelector_(sel.encode()):
                v = getattr(webview, sel)()
                out[key] = bool(v) if key == "suspended" else int(v)
        except Exception:   # noqa: BLE001
            pass
    return out


def pressure() -> str | None:
    """The system's memory pressure now: normal, warning or critical (None: not known)."""
    try:
        import ctypes
        import ctypes.util
        if "libc" not in _state:
            _state["libc"] = ctypes.CDLL(ctypes.util.find_library("c"))
        libc = _state["libc"]
        level, size = ctypes.c_int(0), ctypes.c_size_t(ctypes.sizeof(ctypes.c_int))
        if libc.sysctlbyname(b"kern.memorystatus_vm_pressure_level", ctypes.byref(level), ctypes.byref(size), None, 0) != 0:
            return None
        return {1: "normal", 2: "warning", 4: "critical"}.get(level.value, str(level.value))
    except Exception:   # noqa: BLE001
        return None


def page_picture(webview, timeout: float = ANSWER_WAIT):
    """Off the main thread: the page's own picture now, as WebKit draws it for a snapshot (a PIL
    image, PAGE_WIDTH wide, see-through where the page paints nothing), or a str saying why
    there is none."""
    import AppKit
    import WebKit

    from . import on_main
    ev, box = threading.Event(), {}

    def done(image, error):   # (a block WebKit calls: it must return nothing and never raise)
        try:
            if image is not None:
                rep = AppKit.NSBitmapImageRep.imageRepWithData_(image.TIFFRepresentation())
                box["png"] = bytes(rep.representationUsingType_properties_(AppKit.NSBitmapImageFileTypePNG, {}))
            else:
                box["error"] = str(error.localizedDescription()) if error is not None else "no picture"
        except Exception as exc:   # noqa: BLE001
            box["error"] = str(exc)
        ev.set()

    def start():
        conf = WebKit.WKSnapshotConfiguration.alloc().init()
        conf.setSnapshotWidth_(PAGE_WIDTH)
        if conf.respondsToSelector_(b"setAfterScreenUpdates:"):
            conf.setAfterScreenUpdates_(False)   # (now, without first asking WebKit to put a drawing on screen)
        webview.takeSnapshotWithConfiguration_completionHandler_(conf, done)
    try:
        on_main(start)
    except Exception as exc:   # noqa: BLE001
        return f"no picture of the page ({exc})"
    if not ev.wait(timeout):
        return f"the page gave no picture in {timeout:g} s"
    if "png" not in box:
        return f"no picture of the page ({box.get('error')})"
    import io

    from PIL import Image
    return Image.open(io.BytesIO(box["png"])).convert("RGBA")


def _mark(rec) -> None:
    """On the main thread: the window's views marked for drawing, and drawn."""
    nswindow = rec["nswindow"]
    view = nswindow.contentView()
    for v in [view, *(view.subviews() or [])] if view is not None else []:
        v.setNeedsDisplay_(True)
    nswindow.displayIfNeeded()


def _repaint(rec, answer: dict | None = None) -> None:
    """On the main thread: the window's views marked for drawing, the page painting itself again.
    answer: given, answer["page answered"] becomes the seconds the page took (or its error)."""
    webview = rec["webview"]
    t0 = time.time()

    def answered(result, error):   # (a block WebKit calls: it must return nothing and never raise)
        try:
            if answer is not None:
                answer["page answered"] = f"{(time.time() - t0) * 1000:.0f} ms" if error is None else f"error: {error.localizedDescription()}"
        except Exception:   # noqa: BLE001
            pass
    _mark(rec)
    webview.evaluateJavaScript_completionHandler_(REPAINT_JS, answered)
    rec["nswindow"].displayIfNeeded()


def _step(rec, step: str, ret: dict):
    """On the main thread: one step of the cure (STEPS). False: it can't be done here."""
    from PyObjCTools import AppHelper
    webview = rec["webview"]
    if step == "wait":
        return None
    if step == "commit":
        ok = _when_drawn(webview, ret, "commit drawn")
        if ok:
            ret["asked commit drawn"] = True
            _mark(rec)
        return None if ok else False
    if step == "repaint":
        _repaint(rec)
        return None
    if step == "visibility":   # (WebKit takes the shown web view as newly on screen: all of it drawn)
        webview.setHidden_(True)
        AppHelper.callLater(0.05, lambda: (webview.setHidden_(False), _repaint(rec)))
        return None
    if step == "resize":   # (a point narrower, and back: the page laid out and drawn again at its size)
        size = webview.frame().size
        webview.setFrameSize_((size.width - 1, size.height))

        def back():
            webview.setFrameSize_(size)
            holder = webview.superview()
            if holder is not None:
                holder.setNeedsLayout_(True)
                holder.layoutSubtreeIfNeeded()
            _repaint(rec)
        AppHelper.callLater(0.1, back)
        return None
    if step == "reload":   # (the app's own; it keeps unsaved work or declines: False)
        fn = rec.get("reload")
        if fn is None:
            return False
        try:
            return None if fn() else False
        except Exception as exc:   # noqa: BLE001
            print(f"Window back on screen: the app's reload failed: {exc}", file=sys.stderr, flush=True)
            return False
    return False


def _settle(rec, ret: dict, since: float, wait: float, give_up: float, drawn_key: str | None = "drawn"):
    """Off the main thread: wait for the window to settle (settle_verdict). drawn_key: the key in
    ret WebKit's drawing since then sets (None: not waited for). Returns ("ready", capture, look)
    or (why not, None, look)."""
    from . import on_main
    prev = None
    asked = drawn_key is not None and ret.get("asked " + drawn_key)
    while True:
        now = time.time()
        if rec.get("closed"):   # (its window and web view may be gone: nothing more asked of them)
            return "gone", None, {}
        look = on_main(lambda: _look_native(rec))
        look["left"] = rec.get("left", 0) > ret["at"] or rec.get("return_id") != ret["id"]
        look["drawn"] = (drawn_key in ret) if asked else None
        cap = None
        if look["visible"] and look["on_space"] and not look["mini"] and now - since >= wait - POLL:
            cap = capture(rec["number"], CAPTURE_WIDTH)   # (none sooner: no use while it can't be ready)
        got = cap.info["window size"] if cap is not None else (0, 0)
        look["size_ok"] = abs(got[0] - look["size"][0]) <= 1 and abs(got[1] - look["size"][1]) <= 1
        look["moving"] = moving(prev, cap)
        spaces = _state["seen"].get("space") or []
        verdict = settle_verdict(now, since, spaces[-1] if spaces else None, look, wait, give_up)
        if verdict == "ready":
            return verdict, cap, look
        if verdict != "wait":
            return verdict, None, look
        prev = cap
        time.sleep(POLL)


def _crop(cap, look):
    """The part of a window's capture where its web view is."""
    k = cap.width / max(1, look["size"][0])
    left, top, right, bottom = (round(v * k) for v in look["web"])
    return cap.crop((max(0, left), max(0, top), min(cap.width, right), min(cap.height, bottom)))


def _check(rec, ret: dict) -> None:
    """Off the main thread: wait for the returned window to settle, check it, cure it if it's
    blank, and write the return's line."""
    facts: dict = {}
    images: dict = {}
    found, cured_by, tried, blank = "", None, [], False
    try:
        verdict, cap, look = _settle(rec, ret, ret["at"], SETTLE, GIVE_UP)
        facts["settled"] = f"{time.time() - ret['at']:.1f} s"
        if verdict == "gone":
            found = "the window closed" if rec.get("closed") else \
                f"off screen again after {time.time() - ret['at']:.1f} s (passed through, or the space switch went back)"
            facts.pop("settled")
        elif verdict == "unsettled":
            found = f"still moving or not on the active space after {GIVE_UP:g} s"
            facts.pop("settled")
        else:
            page = page_picture(rec["webview"])
            if isinstance(page, str):
                found = page
            else:
                shown = _crop(cap, look)
                images.update(window=cap, page=page)
                blank, share = unpainted(page, shown)
                found = share
                if blank:   # (what WebKit says of the page then, before any step)
                    facts["layer tree frozen"] = _frozen(rec["webview"])
                    now = _in_main(rec, _process)
                    if "suspended" in now:
                        facts["page process when blank"] = "suspended" if now["suspended"] else "running"

                    def do(step):
                        from . import on_main
                        return on_main(lambda: _step(rec, step, ret))

                    def again(step):
                        # (after the commit step, WebKit's drawing waited for: it can take seconds)
                        v, c, lk = _settle(rec, ret, time.time(), STEP_WAIT, STEP_GIVE_UP,
                                           "commit drawn" if step == "commit" else None)
                        if v != "ready":
                            return "off screen" if v == "gone" else "not settled"
                        p = page_picture(rec["webview"])
                        if isinstance(p, str):
                            return p
                        images[f"after-{step}"] = c
                        return unpainted(p, _crop(c, lk))
                    steps = ladder(rec.get("uncured", 0))
                    if steps != STEPS:
                        facts["steps"] = f"only {', '.join(steps)}: {rec['uncured']} returns in a row not cured"
                    cured_by, tried = cure(steps, do, again)
                    rec["uncured"] = 0 if cured_by else rec.get("uncured", 0) + 1
                    if ret.get("asked commit drawn"):
                        facts["commit drawn"] = f"{ret['commit drawn'] * 1000:.0f} ms" if "commit drawn" in ret else "not yet"
    except Exception as exc:   # noqa: BLE001 (the check is only a check)
        found = f"the check failed: {exc}"
    facts.update(_context(ret))
    print(line(rec["number"], ret["away"], verdict_text(found, cured_by, tried), facts, ret["state"]), file=sys.stderr, flush=True)
    try:
        if rec.get("folder") and images:
            _keep(rec["folder"], f"{time.strftime('%Y%m%d-%H%M%S', time.localtime(ret['at']))}-w{rec['number']}", images, blank)
    except Exception as exc:   # noqa: BLE001
        print(f"Window back on screen (window {rec['number']}): its captures weren't kept: {exc}", file=sys.stderr, flush=True)


def _in_main(rec, fn) -> dict:
    """fn(the window's web view) on the main thread, {} where that fails."""
    from . import on_main
    try:
        return on_main(lambda: fn(rec["webview"])) or {}
    except Exception:   # noqa: BLE001
        return {}


def _context(ret: dict) -> dict:
    """What happened near a return, for its line: space changes, wakes and display changes (their
    offsets from the return), memory pressure, the page's process, how soon the page answered and
    WebKit put a drawing on screen."""
    out = {}
    for key, name in (("space", "space change"), ("wake", "wake"), ("screens", "display change")):
        when = near(_state["seen"].get(key) or [], ret["at"], after=GIVE_UP)
        if when is not None:
            out[name] = when
    out["memory"] = ret.get("memory")
    p = ret.get("process") or {}
    if "pid" in p:
        out["page process"] = ("suspended" if p.get("suspended") else "running") + (
            f", new since the last return (was {ret['pid before']})" if ret.get("pid before") not in (None, p["pid"]) else "")
    out["page answered"] = ret.get("page answered", "not yet")
    if "drawn" in ret:
        out["WebKit drew"] = f"{ret['drawn'] * 1000:.0f} ms"
    elif ret.get("asked drawn"):
        out["WebKit drew"] = "not yet"
    return out


def _left(rec) -> None:
    """The window went off screen: when."""
    rec["left"] = time.time()


def _returned(rec) -> None:
    """On the main thread: the window is back. Redraw it now; check it once it has settled."""
    ret: dict = {"at": time.time()}
    _repaint(rec, ret)
    if not rec.get("left"):   # (its first time on screen, a window made hidden and then shown: nothing to check)
        return
    rec["return_id"] = ret["id"] = rec.get("return_id", 0) + 1
    ret["away"] = ret["at"] - rec["left"]
    ret["state"] = describe(rec["nswindow"], rec["webview"])
    ret["memory"] = pressure()
    ret["process"] = _process(rec["webview"])
    ret["pid before"] = rec.get("pid")
    rec["pid"] = ret["process"].get("pid", rec.get("pid"))
    ret["asked drawn"] = _when_drawn(rec["webview"], ret, "drawn")
    rec["returns"] = rec.get("returns", 0) + 1
    threading.Thread(target=_check, args=(rec, ret), daemon=True).start()


def _seen(key: str) -> None:
    """A space change, wake or display change: when (the last few kept)."""
    times = _state["seen"].setdefault(key, [])
    times.append(time.time())
    del times[:-20]


def _observer():
    """The one object told of every watched window's occlusion changes and closing, and of the
    system's space changes, wakes and display changes."""
    if _state["observer"] is not None:
        return _state["observer"]
    import AppKit
    import Foundation

    class LabappReturnWatcher(Foundation.NSObject):
        def occlusionChanged_(self, note):
            win = note.object()
            rec = _state["windows"].get(int(win.windowNumber()))
            if rec is None:
                return
            visible = bool(win.occlusionState() & AppKit.NSWindowOcclusionStateVisible)
            if visible == rec["visible"]:
                return
            rec["visible"] = visible
            try:
                _returned(rec) if visible else _left(rec)
            except Exception as exc:   # noqa: BLE001 (the window just isn't redrawn this time)
                print(f"Window back on screen: couldn't redraw: {exc}", file=sys.stderr, flush=True)

        def windowClosing_(self, note):
            win = note.object()
            rec = _state["windows"].pop(int(win.windowNumber()), None)
            if rec is not None:
                rec["closed"] = True
            center = Foundation.NSNotificationCenter.defaultCenter()
            center.removeObserver_name_object_(self, AppKit.NSWindowDidChangeOcclusionStateNotification, win)
            center.removeObserver_name_object_(self, AppKit.NSWindowWillCloseNotification, win)

        def spaceChanged_(self, note):
            _seen("space")

        def woke_(self, note):
            _seen("wake")

        def screensChanged_(self, note):
            _seen("screens")
    obs = LabappReturnWatcher.alloc().init()
    ws = AppKit.NSWorkspace.sharedWorkspace().notificationCenter()
    ws.addObserver_selector_name_object_(obs, b"spaceChanged:", AppKit.NSWorkspaceActiveSpaceDidChangeNotification, None)
    for name in (AppKit.NSWorkspaceDidWakeNotification, AppKit.NSWorkspaceScreensDidWakeNotification):
        ws.addObserver_selector_name_object_(obs, b"woke:", name, None)
    Foundation.NSNotificationCenter.defaultCenter().addObserver_selector_name_object_(
        obs, b"screensChanged:", AppKit.NSApplicationDidChangeScreenParametersNotification, None)
    _state["observer"] = obs
    return obs


def install_native(nswindow, webview, folder: str | None = None, reload=None) -> dict:
    """On the main thread: watch this window's returns (once per window). folder: where the
    captures are kept (the app's logs folder), None to keep none. reload: the cure's last step, the
    app's own reload of the window (on the main thread; it must keep the window's unsaved work, and
    return False to decline), None for none."""
    import AppKit
    import Foundation
    number = int(nswindow.windowNumber())
    if number in _state["windows"]:
        _state["windows"][number].update(webview=webview, folder=folder, reload=reload)
        return _state["windows"][number]
    rec = {"nswindow": nswindow, "webview": webview, "number": number, "folder": folder, "reload": reload,
           "visible": bool(nswindow.occlusionState() & AppKit.NSWindowOcclusionStateVisible)}
    _state["windows"][number] = rec
    center = Foundation.NSNotificationCenter.defaultCenter()
    center.addObserver_selector_name_object_(_observer(), b"occlusionChanged:", AppKit.NSWindowDidChangeOcclusionStateNotification, nswindow)
    center.addObserver_selector_name_object_(_observer(), b"windowClosing:", AppKit.NSWindowWillCloseNotification, nswindow)
    return rec


def install(window, folder: str | None = None, reload=None) -> None:
    """Watch a pywebview window's returns (from any thread, the main one too)."""
    from . import on_main
    from .glass import _views
    nswindow, webview = _views(window)
    if threading.current_thread() is threading.main_thread():
        install_native(nswindow, webview, folder, reload)
    else:
        on_main(lambda: install_native(nswindow, webview, folder, reload))


def smoke(window, folder: str) -> dict:
    """Checks for an app's smoke test, in its (hidden) window: watching a window twice keeps one
    watch; a return (as the occlusion notice brings it) has the page paint itself again and writes
    the log's line (a hidden window isn't checked: it's off screen); the page gives its own picture
    (the check's reference). folder: scratch."""
    from . import on_main
    from .glass import _views
    results = []

    def check(ok, name):
        results.append((bool(ok), name))
    nswindow, webview = _views(window)
    rec = on_main(lambda: install_native(nswindow, webview, folder))
    again = on_main(lambda: install_native(nswindow, webview, folder))
    check(rec is again and len([r for r in _state["windows"].values() if r is rec]) == 1,
          "Return redraw: a window is watched once")   # i18n-ignore (self-test, log)
    before = window.evaluate_js("window.__labappRepaints || 0")
    lines: list = []
    real = sys.stderr

    class Catch:
        def write(self, s):
            lines.append(s)
            return real.write(s)

        def flush(self):
            real.flush()
    sys.stderr = Catch()
    try:
        rec["left"] = time.time() - 3
        on_main(lambda: _returned(rec))
        for _ in range(50):
            time.sleep(0.1)
            if any("Window back on screen" in s for s in lines):   # i18n-ignore (self-test, log)
                break
    finally:
        sys.stderr = real
    after = window.evaluate_js("window.__labappRepaints || 0")
    check(after == before + 1, "Return redraw: the page paints itself again on a return")   # i18n-ignore (self-test, log)
    line_ = next((s for s in lines if "Window back on screen" in s), "")   # i18n-ignore (self-test, log)
    check("away 3 s" in line_ and f"check {CHECK}:" in line_ and "'full screen'" in line_ and "'web view'" in line_
          and "'memory'" in line_ and "'page answered'" in line_,
          "Return redraw: the log says when it came back, what it found and the window's state")   # i18n-ignore (self-test, log)
    page = page_picture(webview, 15.0)   # (a hidden window's page is slowed down: its first picture took 7 s)
    check(not isinstance(page, str) and page.width >= PAGE_WIDTH // 2,
          f"Return redraw: the page gives its own picture ({page if isinstance(page, str) else page.size})")   # i18n-ignore (self-test, log)
    failed = [name for ok, name in results if not ok]
    return {"passed": len(results) - len(failed), "total": len(results), "failed": failed}
