"""A self-test at full speed in a hidden window. macOS runs a hidden window's page, and after a minute or
two its app too (App Nap), in the background class: several times slower as a rule, and hardly at all while
the Mac is busy with other work (22 December 2026, the display off and the load over 100: the part of mosaic's
self-test about the Home tab's text took 6 s with this, and hadn't finished after four minutes without). Only
for tests: a person's hidden window should rest.

    hold("mosaic's self-test")     # before the window starts: the app itself, for the rest of the run
    page(webview)                  # its WKWebView, once there is one (on the main thread)
"""
from __future__ import annotations

import sys

_held: list = []   # (the activity lasts as long as it's kept)


def hold(why: str) -> bool:
    """An activity held to the end: no App Nap. Never raises; False where it couldn't be."""
    if sys.platform != "darwin":
        return False
    try:
        from Foundation import NSProcessInfo
        _held.append(NSProcessInfo.processInfo().beginActivityWithOptions_reason_(
            0x00FFFFFF | 0xFF00000000, why))   # (user-initiated, latency-critical)
        return True
    except Exception as exc:   # noqa: BLE001 (the checks still run, perhaps slower)
        print(f"Couldn't keep {why} at full speed: {exc}", file=sys.stderr, flush=True)
        return False


def page(webview) -> bool:
    """A hidden WKWebView's page run as if it showed: not put in the background class, its timers not held
    back (WebKit's own switches, its _set…: methods by key: a WebKit without them leaves it as it was). Never raises."""
    try:
        prefs = webview.configuration().preferences()
        for key in ("pageVisibilityBasedProcessSuppressionEnabled", "hiddenPageDOMTimerThrottlingEnabled"):
            prefs.setValue_forKey_(False, key)
        return True
    except Exception as exc:   # noqa: BLE001 (the checks still run, perhaps slower)
        print(f"Couldn't keep the hidden page at full speed: {exc}", file=sys.stderr, flush=True)
        return False
