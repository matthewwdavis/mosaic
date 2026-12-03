"""Links macOS hands the app to open: an address in one of the app's own schemes (archive://ref/...,
packaging.AppSpec.url_schemes), clicked in a document, an email or a web page. macOS sends it as a
"get URL" Apple event, at launch and while the app runs; this takes that event (as finder.py takes
"open documents") and calls on_url(url) on the main thread.

    urlopen.install(on_url)      before webview.start (it waits for AppKit, as finder.install does)
"""
from __future__ import annotations

import sys

_state: dict = {}


def _code(s: str) -> int:
    return int.from_bytes(s.encode("ascii"), "big")


def install(on_url) -> None:
    import AppKit
    import Foundation
    import objc

    if "class" not in _state:
        class LabappURLOpener(Foundation.NSObject):
            def willFinishLaunching_(self, note):
                self.take()

            def take(self):
                AppKit.NSAppleEventManager.sharedAppleEventManager().setEventHandler_andSelector_forEventClass_andEventID_(
                    self, b"getURL:withReplyEvent:", _code("GURL"), _code("GURL"))

            @objc.typedSelector(b"v@:@@")
            def getURL_withReplyEvent_(self, event, reply):
                desc = event.paramDescriptorForKeyword_(_code("----"))
                url = str(desc.stringValue()) if desc is not None and desc.stringValue() else ""

                def go():
                    try:
                        _state["on_url"](url)
                    except Exception as exc:   # noqa: BLE001 (an exception here would end the app)
                        print(f"Opening a link failed: {exc!r}", file=sys.stderr, flush=True)
                if Foundation.NSThread.isMainThread():
                    go()
                else:
                    from PyObjCTools import AppHelper
                    AppHelper.callAfter(go)
        _state["class"] = LabappURLOpener
    _state["on_url"] = on_url
    opener = _state["class"].alloc().init()
    center = Foundation.NSNotificationCenter.defaultCenter()
    center.addObserver_selector_name_object_(opener, b"willFinishLaunching:", AppKit.NSApplicationWillFinishLaunchingNotification, None)
    if AppKit.NSApp() is not None and AppKit.NSApp().isRunning():
        opener.take()   # (installed after launch: take the event now)
    _state["opener"] = opener
