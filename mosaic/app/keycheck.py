"""Real key presses (and ⌘-clicks) in the app window on a Mac, for the smoke test.

The editor self-test fakes key presses inside the page, so it can't tell whether a real key
press gets to the editor through AppKit, WebKit and pywebview (which handles some ⌘ keys itself
and adds an Edit menu with ⌘X, ⌘C, ⌘V and ⌘A). This check builds real NSEvents and hands them
to the hidden window in AppKit's own order for a key press: with ⌘ held, the window's key
equivalents and then the menu bar; otherwise, and for anything they leave, the window's
keyDown. Only the choice of the key window is skipped, since a hidden window never becomes key.

Commands that would open a file dialog are recorded but not run. The system clipboard is put
back afterwards, since copying in the editor writes to it.
"""
from __future__ import annotations

import json
import threading
import time

KEY_CODES = {"a": 0, "s": 1, "d": 2, "f": 3, "h": 4, "g": 5, "z": 6, "x": 7, "c": 8, "v": 9, "b": 11,
             "q": 12, "w": 13, "e": 14, "r": 15, "y": 16, "t": 17, "1": 18, "2": 19, "3": 20, "4": 21,
             "6": 22, "5": 23, "=": 24, "9": 25, "7": 26, "-": 27, "8": 28, "0": 29, "]": 30, "o": 31,
             "u": 32, "[": 33, "i": 34, "p": 35, "l": 37, "j": 38, "'": 39, "k": 40, ";": 41, ",": 43,
             "/": 44, "n": 45, "m": 46, ".": 47}
SHIFTED = {"]": "}", "[": "{", ";": ":", "/": "?", "'": '"', "=": "+", "-": "_", ",": "<", ".": ">", "0": ")"}
ARROW = 0x200000 | 0x800000   # numeric pad + function: what AppKit sets on arrow keys
SPECIAL = {"return": ("\r", 36, 0), "tab": ("\t", 48, 0), "escape": ("\x1b", 53, 0),
           "backspace": ("\x7f", 51, 0), "left": ("", 123, ARROW), "right": ("", 124, ARROW),
           "down": ("", 125, ARROW), "up": ("", 126, ARROW)}

# The editor's commands that open a dialog: recorded, not run
STUBBED = ["new", "open", "save", "saveAs", "insertPicture", "replacePicture", "export", "preflight",
           "preferences", "saveCheckpoint", "compareCheckpoint"]

SETUP_JS = """(() => {
  const app = window.FA.app;
  if (!app.__keylog) {
    const run = app.run.bind(app), stub = new Set(%s);
    app.__keylog = [];
    app.run = (name) => { app.__keylog.push(name); return stub.has(name) ? Promise.resolve() : run(name); };
    window.__keys = [];
    window.addEventListener("keydown", (e) => window.__keys.push({ key: e.key, prevented: e.defaultPrevented }));
  }
  return true;
})()""" % json.dumps(STUBBED)

STATE_JS = """JSON.stringify((() => {
  const s = window.FA.store, sel = s.selected()[0];
  return { items: s.items().map((it) => it.type), selected: s.selection.length,
    frame: sel && sel.frame ? sel.frame.slice() : null, zoom: window.FA.canvas.zoom, step: window.FA.app.nudgeStep().pt,
    runs: sel && sel.text ? sel.text.paragraphs.flatMap((p) => p.runs.map((r) => [r.size ?? 6, !!r.bold])) : null,
    shift: sel && sel.text ? (sel.text.shift || [0, 0]) : null,
    pages: s.doc.pages.length,
    dialog: !!document.querySelector("dialog[open]"), shapeMenu: !window.FA.panels.shapeMenu.hidden,
    editing: !!window.FA.canvas.editing, field: document.activeElement?.matches("#inspector input") || false,
    eyedropping: document.body.classList.contains("eyedropping"),
    ran: window.FA.app.__keylog.slice(), keys: window.__keys.slice() };
})())"""

# A field in the right-hand panel, starting afresh (drawn now: a hidden window never runs
# animation frames)
FIELD_JS = """(() => {
  window.FA.canvas.commitEdit();
  window.FA.store.select([]);
  window.FA.inspector.render();
  const f = document.querySelector("#inspector input[type=number], #inspector input[type=text]");
  if (f) f.focus();
  return !!f;
})()"""


def parse(spec: str):
    """"cmd+shift+g", "shift+/", "return"... -> (characters, key code, modifier flags)."""
    import AppKit
    *mods, name = spec.split("+")
    flags = 0
    for m in mods:
        flags |= {"cmd": AppKit.NSEventModifierFlagCommand, "shift": AppKit.NSEventModifierFlagShift,
                  "alt": AppKit.NSEventModifierFlagOption, "ctrl": AppKit.NSEventModifierFlagControl}[m]
    if name in SPECIAL:
        chars, code, extra = SPECIAL[name]
        return chars, code, flags | extra
    chars = SHIFTED.get(name, name.upper()) if "shift" in mods else name
    return chars, KEY_CODES[name], flags


from .._labapp.mac import on_main   # noqa: E402,F401 (run on the main, AppKit, thread)


def press(win, spec: str) -> None:
    import AppKit
    import Foundation
    chars, code, flags = parse(spec)

    def event(kind):
        return AppKit.NSEvent.keyEventWithType_location_modifierFlags_timestamp_windowNumber_context_characters_charactersIgnoringModifiers_isARepeat_keyCode_(
            kind, Foundation.NSMakePoint(0, 0), flags, AppKit.NSProcessInfo.processInfo().systemUptime(),
            win.windowNumber(), None, chars, chars, False, code)

    def deliver():
        down = event(AppKit.NSEventTypeKeyDown)
        handled = False
        if flags & AppKit.NSEventModifierFlagCommand:
            handled = win.performKeyEquivalent_(down) or AppKit.NSApp.mainMenu().performKeyEquivalent_(down)
        if not handled:
            win.sendEvent_(down)
        win.sendEvent_(event(AppKit.NSEventTypeKeyUp))
    on_main(deliver)


def click(win, at, flags: int = 0, count: int = 1, to=None) -> None:
    """A real left click at a point in the web view (CSS px from its top left, as the page
    measures), handed to the view under it as AppKit hands a click in a window in front (a hidden
    window would take it as a click to bring it to the front). `count` 2 is the second click of a
    double-click; with `to`, the button stays down as the pointer goes there."""
    import AppKit
    import Foundation

    def deliver():
        # (from the bottom of the window; the web view's top is the content layout area's, below the
        # title bar, also when glass makes the content view the whole window: _labapp/mac/glass.py)
        top = win.contentLayoutRect()
        where = lambda p: Foundation.NSMakePoint(p[0], top.origin.y + top.size.height - p[1])   # noqa: E731
        view = win.contentView().hitTest_(where(at))
        way = [[at[i] + (to[i] - at[i]) * n / 8 for i in (0, 1)] for n in range(1, 9)] if to else []
        for kind, p, send in [(AppKit.NSEventTypeLeftMouseDown, at, view.mouseDown_),
                              *((AppKit.NSEventTypeLeftMouseDragged, p, view.mouseDragged_) for p in way),
                              (AppKit.NSEventTypeLeftMouseUp, to or at, view.mouseUp_)]:
            send(AppKit.NSEvent.mouseEventWithType_location_modifierFlags_timestamp_windowNumber_context_eventNumber_clickCount_pressure_(
                kind, where(p), flags, AppKit.NSProcessInfo.processInfo().systemUptime(), win.windowNumber(), None, 0, count,
                0.0 if kind == AppKit.NSEventTypeLeftMouseUp else 1.0))
        return str(view.className())
    # (WebKit asks the mouse itself which buttons are down, for these clicks too: a button someone is holding just then
    # makes a press or release arrive as a move, and what is being dragged is never let go. So wait till none is.)
    for _ in range(1500):
        if not on_main(lambda: int(AppKit.NSEvent.pressedMouseButtons())):
            break
        time.sleep(0.02)
    return on_main(deliver)


# Two shapes to click at the page's top left, the first selected: where they are in the web view
CLICK_JS = """JSON.stringify((() => {
  const s = window.FA.store, c = window.FA.canvas, shape = (id, x) => ({ id, type: "shape", geom: "rect",
    frame: [x, 12, 40, 30], rot: 0, stroke: null, fill: { color: "#336699", opacity: 1 } });
  c.commitEdit();
  c.fit();
  s.update("Shapes to click", (d) => d.pages[s.pageIndex].items.push(shape("clickA", 12), shape("clickB", 70)), { select: ["clickA"] });
  const r = c.stage.getBoundingClientRect();
  return ["clickA", "clickB"].map((id) => {
    const f = s.item(id).frame, [x, y] = c.toScreen(f[0] + f[2] / 2, f[1] + f[3] / 2);
    return [x + r.left, y + r.top];
  });
})())"""

# A shape hanging half off the page's left edge, not selected: where its part outside the page is
# in the web view
OFF_PAGE_JS = """JSON.stringify((() => {
  const s = window.FA.store, c = window.FA.canvas;
  s.update("Off the page", (d) => d.pages[s.pageIndex].items.push({ id: "offPage", type: "shape", geom: "rect",
    frame: [-40, 60, 60, 30], rot: 0, stroke: null, fill: { color: "#cc79a7", opacity: 1 } }), { select: [] });
  const r = c.stage.getBoundingClientRect(), [x, y] = c.toScreen(-20, 75);
  return [x + r.left, y + r.top];
})())"""

# A frame with a title tab in hand, wider than its words need, and a group with its pivot moved: what
# to press on them, and how they are
TAB_JS = """(() => {
  const { store: s, canvas: c, app } = window.FA, line = { color: "#1b1b1b", width: 1, dash: "solid", cap: "flat", join: "round", opacity: 1 };
  const box = (id, x, y, w, h) => ({ id, type: "shape", geom: "rect", frame: [x, y, w, h], rot: 0, stroke: line, fill: { color: "#ffffff", opacity: 1 } });
  const find = (id) => s.items().find((it) => it.id === id || it.items?.some((x) => x.id === id));
  const onStage = ([x, y]) => { const r = c.stage.getBoundingClientRect(); return [x + r.left, y + r.top]; };
  const tab = () => find("tabFrame")?.items?.find((x) => x.tab), mid = (f) => onStage(c.toScreen(f[0] + f[2] / 2, f[1] + f[3] / 2));
  window.__tabs = {
    async start() {
      c.commitEdit();
      s.update("To put a tab on", (d) => d.pages[s.pageIndex].items.push(box("tabFrame", 60, 150, 120, 50),
        { id: "tabGroup", type: "group", pivot: [0.8, 0.8], items: [box("tabA", 60, 230, 60, 40), box("tabB", 140, 230, 60, 40)] }), { select: ["tabFrame"] });
      delete app.prefs.tab_look;
      await app.titleTab();
      if (c.editing) c.commitEdit();
      await c.resolveNow();
      app.editTab("Wider", (k) => { k.pad = k.pad.map((v, i) => (i % 2 ? v : v + 8)); });
      await c.resolveNow();
      delete app.prefs.tab_look;
      window.__tabs.wide = tab()?.frame[2];
    },
    handle: () => onStage(c.tabHandles(c.pickedTab()).find((h) => h.part === "end" && h.end === 1).at),
    mid: () => mid(tab().frame),
    pivot: () => { s.select(["tabGroup"]); const r = c.stage.getBoundingClientRect(); for (let y = 0; y < r.height; y += 3) for (let x = 0; x < r.width; x += 3) if (c.handleAt([x, y])?.kind === "pivot") return onStage([x + 3, y + 3]); return null; },
    state: () => ({ wide: window.__tabs.wide ?? 0, width: tab()?.frame[2] ?? 1e6, at: tab()?.tab.at ?? 0.5, editing: c.editing === tab()?.id || c.editing?.id === tab()?.id, pivot: find("tabGroup")?.pivot || null, shift: tab()?.text.shift || [0, 0], inHand: !!c.pickedTab() }),
  };
  window.__tabs.start();
  return true;
})()"""


def save_clipboard() -> list:
    import AppKit
    saved = []
    for item in AppKit.NSPasteboard.generalPasteboard().pasteboardItems() or []:
        kinds = {}
        for kind in item.types():
            data = item.dataForType_(kind)
            if data is not None:
                kinds[kind] = data
        saved.append(kinds)
    return saved


def restore_clipboard(saved: list) -> None:
    import AppKit
    pb = AppKit.NSPasteboard.generalPasteboard()
    pb.clearContents()
    items = []
    for kinds in saved:
        item = AppKit.NSPasteboardItem.alloc().init()
        for kind, data in kinds.items():
            item.setData_forType_(data, kind)
        items.append(item)
    if items:
        pb.writeObjects_(items)


# Each step: the keys pressed and what has to follow. "ran" lists the editor commands the keys
# must run (none if left out); "check" looks at the editor before and after; "what" describes it.
STEPS = [
    ("b", {"ran": ["toolPen"]}), ("v", {"ran": ["toolSelect"]}), ("r", {"ran": ["toolRect"]}),
    ("return", {"check": lambda b, s: s["items"] == ["shape"] and s["selected"] == 1, "what": "Enter places a rectangle"}),
    ("cmd+c", {"ran": ["copy"]}),
    ("cmd+v", {"ran": ["paste"], "check": lambda b, s: len(s["items"]) == 2}),
    ("cmd+a", {"ran": ["selectAll"], "check": lambda b, s: s["selected"] == 2}),
    ("cmd+g", {"ran": ["group"], "check": lambda b, s: s["items"] == ["group"]}),
    ("cmd+shift+g", {"ran": ["ungroup"], "check": lambda b, s: s["items"] == ["shape", "shape"]}),
    ("cmd+z", {"ran": ["undo"], "check": lambda b, s: s["items"] == ["group"]}),
    ("cmd+shift+z", {"ran": ["redo"], "check": lambda b, s: s["items"] == ["shape", "shape"]}),
    ("cmd+a", {"ran": ["selectAll"]}),
    ("cmd+d", {"ran": ["duplicate"], "check": lambda b, s: len(s["items"]) == 4}),
    ("backspace", {"ran": ["delete"], "check": lambda b, s: len(s["items"]) == 2}),
    ("cmd+a", {"ran": ["selectAll"]}),
    ("cmd+x", {"ran": ["cut"], "check": lambda b, s: s["items"] == []}),
    ("cmd+v", {"ran": ["paste"], "check": lambda b, s: len(s["items"]) == 2}),
    ("tab", {"check": lambda b, s: s["selected"] == 1, "what": "Tab selects one object"}),
    # (one step: what the status bar shows, following the zoom)
    ("right", {"check": lambda b, s: moved(b, s, b["step"]), "what": "→ moves it one step"}),
    ("shift+right", {"check": lambda b, s: moved(b, s, 10 * b["step"]), "what": "⇧→ moves it 10 steps"}),
    ("cmd+shift+d", {"ran": ["transformAgain"], "check": lambda b, s: moved(b, s, 10 * b["step"]), "what": "⌘⇧D moves it 10 steps again"}),
    # (⌘ with them on a shape without words: as the plain arrow keys, a step)
    ("cmd+right", {"check": lambda b, s: moved(b, s, b["step"]), "what": "⌘→ on a shape without words moves it one step"}),
    ("cmd+shift+c", {"ran": ["copyStyle"]}), ("cmd+shift+v", {"ran": ["pasteStyle"]}),
    ("cmd+7", {"ran": ["makeClipMask"], "check": lambda b, s: s["items"] == b["items"], "what": "⌘7 asks for a shape on top first"}),
    ("cmd+shift+]", {"ran": ["bringToFront"]}),
    ("cmd+]", {"ran": ["bringForward"]}),
    ("cmd+[", {"ran": ["sendBackward"]}),
    ("cmd+shift+[", {"ran": ["sendToBack"]}),
    ("cmd+shift+f", {"ran": ["bringToFront"]}), ("cmd+shift+b", {"ran": ["sendToBack"]}),   # (their second shortcuts)
    ("escape", {"check": lambda b, s: s["selected"] == 0, "what": "Escape deselects"}),
    ("cmd+=", {"ran": ["zoomIn"], "check": lambda b, s: s["zoom"] > b["zoom"]}),
    ("cmd+-", {"ran": ["zoomOut"], "check": lambda b, s: s["zoom"] < b["zoom"]}),
    ("cmd+1", {"ran": ["zoom100"], "check": lambda b, s: abs(s["zoom"] - 1) < 1e-9}),
    ("cmd+0", {"ran": ["zoomFit"]}),
    ("cmd+shift+0", {"ran": ["centrePage"]}),
    ("cmd+r", {"ran": ["toggleRulers"]}), ("cmd+r", {"ran": ["toggleRulers"]}),
    ("cmd+'", {"ran": ["toggleGrid"]}), ("cmd+'", {"ran": ["toggleGrid"]}),
    ("cmd+;", {"ran": ["toggleGuides"]}), ("cmd+;", {"ran": ["toggleGuides"]}),
    ("cmd+shift+;", {"ran": ["toggleSnap"]}), ("cmd+shift+;", {"ran": ["toggleSnap"]}),
    ("v", {"ran": ["toolSelect"]}), ("t", {"ran": ["toolText"]}), ("p", {"ran": ["toolLabel"]}),
    ("l", {"ran": ["toolLine"]}), ("a", {"ran": ["toolArrow"]}), ("u", {"ran": ["toolRoundRect"]}),
    ("o", {"ran": ["toolEllipse"]}), ("f", {"ran": ["toolFill"]}), ("c", {"ran": ["toolCallout"]}), ("shift+c", {"ran": ["toolLeader"]}), ("v", {"ran": ["toolSelect"]}),
    ("t", {"ran": ["toolText"]}),
    ("return", {"check": lambda b, s: s["editing"], "what": "Enter starts typing in a new text box"}),
    ("cmd+s", {"ran": ["save"], "check": lambda b, s: not s["editing"], "what": "⌘S while typing saves, text first"}),
    # The Home tab's Text section: bigger and smaller while typing (on the selected words), then bold
    # and bigger on the selected text box
    ("t", {"ran": ["toolText"]}), ("return", {"check": lambda b, s: s["editing"], "what": "Enter starts typing again"}),
    ("h", {"check": lambda b, s: s["editing"], "what": "a letter goes into the text"}),
    ("cmd+a", {"check": lambda b, s: s["editing"], "what": "⌘A while typing selects the text, not the objects"}),
    ("cmd+shift+.", {"ran": ["textBigger"], "check": lambda b, s: s["editing"] and s["runs"] == [[6.5, False]],
                     "what": "⌘⇧> while typing makes the selected text bigger, typing carrying on"}),
    ("cmd+shift+,", {"ran": ["textSmaller"], "check": lambda b, s: s["runs"] == [[6, False]],
                     "what": "⌘⇧< makes it smaller again"}),
    ("cmd+left", {"check": lambda b, s: s["editing"] and s["shift"] == [0, 0] and not any(k["prevented"] for k in s["keys"][len(b["keys"]):]),
                  "what": "⌘← while typing is the caret's, not the words'"}),
    ("escape", {"check": lambda b, s: not s["editing"] and s["selected"] == 1, "what": "Escape ends typing, the box selected"}),
    # ⌘ with the arrow keys on a text box with words: its words in it, 0.1 pt (Shift 1 pt), the box where it was
    ("cmd+right", {"check": lambda b, s: s["frame"] == b["frame"] and abs(s["shift"][0] - 0.1) < 1e-6,
                   "what": "⌘→ on a selected text box moves its words 0.1 pt right, not the box"}),
    ("cmd+shift+up", {"check": lambda b, s: s["frame"] == b["frame"] and abs(s["shift"][1] + 1) < 1e-6,
                      "what": "⌘⇧↑ moves them a point up"}),
    ("cmd+b", {"ran": ["textBold"], "check": lambda b, s: s["runs"] == [[6, True]],
               "what": "⌘B makes a selected text box bold"}),
    ("cmd+shift+.", {"ran": ["textBigger"], "check": lambda b, s: s["runs"] == [[6.5, True]],
                     "what": "⌘⇧> makes a selected box bigger"}),
    ("backspace", {"ran": ["delete"], "check": lambda b, s: s["selected"] == 0}),
    ("s", {"ran": ["shapesMenu"], "check": lambda b, s: s["shapeMenu"], "what": "S opens the Shapes menu"}),
    ("escape", {"check": lambda b, s: not s["shapeMenu"], "what": "Escape closes the Shapes menu"}),
    ("w", {"ran": ["togglePreview"]}), ("w", {"ran": ["togglePreview"]}),   # (Preview on, and off again)
    # The eyedropper (⇧I; Escape cancels it), and Insert picture on I
    ("shift+i", {"ran": ["eyedropper"], "check": lambda b, s: s["eyedropping"], "what": "⇧I starts the eyedropper"}),
    ("escape", {"check": lambda b, s: not s["eyedropping"], "what": "Escape cancels the eyedropper"}),
    ("i", {"ran": ["insertPicture"]}),
    ("cmd+n", {"ran": ["new"]}), ("cmd+o", {"ran": ["open"]}), ("cmd+s", {"ran": ["save"]}),
    ("cmd+shift+s", {"ran": ["saveAs"]}), ("cmd+e", {"ran": ["export"]}),
    ("cmd+shift+e", {"ran": ["preflight"]}), ("cmd+,", {"ran": ["preferences"]}),
    # History: File > History… and File > Save Checkpoint… (⌥⌘S: Option makes the key "ß", so it's matched by its place)
    ("cmd+shift+h", {"ran": ["history"], "check": lambda b, s: s["dialog"], "what": "⌘⇧H opens History"}),
    ("escape", {"check": lambda b, s: not s["dialog"], "what": "Escape closes it"}),
    ("cmd+alt+s", {"ran": ["saveCheckpoint"]}),
    ("cmd+alt+c", {"ran": ["compareCheckpoint"]}),   # (File > Compare with a Checkpoint…: Option makes it "ç")
    ("cmd+shift+n", {"ran": ["addPage"], "check": lambda b, s: s["pages"] == b["pages"] + 1}),
    ("cmd+z", {"ran": ["undo"], "check": lambda b, s: s["pages"] == b["pages"] - 1}),
    ("cmd+/", {"ran": ["commandSearch"], "check": lambda b, s: s["dialog"], "what": "⌘/ opens command search"}),
    ("escape", {"check": lambda b, s: not s["dialog"], "what": "Escape closes it"}),
    # (⌘⇧P, as in prose: labapp's web/cmdsearch.js)
    ("cmd+shift+p", {"ran": ["commandSearch"], "check": lambda b, s: s["dialog"], "what": "⌘⇧P opens command search"}),
    ("escape", {"check": lambda b, s: not s["dialog"], "what": "Escape closes it"}),
    ("shift+/", {"ran": ["shortcuts"], "check": lambda b, s: s["dialog"], "what": "? opens the shortcuts list"}),
    ("escape", {"check": lambda b, s: not s["dialog"], "what": "Escape closes it"}),
]

# In a text field, ⌘A, ⌘C, ⌘V, ⌘Z and plain keys are the field's (macOS edits the text) and
# run nothing in the editor; ⌘S still saves, taking the typing out of the field first
FIELD_STEPS = [("cmd+a", False), ("cmd+c", False), ("cmd+v", False), ("cmd+z", False), ("v", False),
               ("cmd+shift+f", False), ("cmd+shift+b", False),
               ("cmd+s", True)]


# ⌘V with things other apps copy, put on the real clipboard: what each must paste as
ITEMS_JS = """JSON.stringify(window.FA.store.items().map((it) => {
  const a = it.asset && window.FA.store.doc.assets[it.asset], v = a && a.variants[a.primary];
  return { id: it.id, type: it.type, frame: it.frame,
    text: it.text ? it.text.paragraphs.map((p) => p.runs.map((r) => (r.bold ? `*${r.t}*` : r.t)).join("")).join("|") : null,
    asset: a ? { primary: a.primary, linked: Object.values(a.variants).some((x) => x.src), dpi: v.dpi || null } : null };
}))"""


def paste_samples(folder: str) -> list[tuple[str, dict, object]]:
    """(what, {pasteboard type: data}, check(new item)) for each kind of paste."""
    import AppKit
    import pikepdf
    from PIL import Image
    import io
    import os

    def rtf():
        s = AppKit.NSMutableAttributedString.alloc().initWithString_("Bold and plain")
        s.addAttribute_value_range_(AppKit.NSFontAttributeName, AppKit.NSFont.fontWithName_size_("Helvetica", 12), (0, 14))
        s.addAttribute_value_range_(AppKit.NSFontAttributeName, AppKit.NSFont.fontWithName_size_("Helvetica-Bold", 12), (0, 4))
        return bytes(s.RTFFromRange_documentAttributes_((0, s.length()), {}))
    pdf = io.BytesIO()
    doc = pikepdf.new()
    doc.add_blank_page(page_size=(100, 50))
    doc.save(pdf)
    path = os.path.join(folder, "copied plot.pdf")
    with open(path, "wb") as f:
        f.write(pdf.getvalue())
    png, tiff = io.BytesIO(), io.BytesIO()
    Image.new("RGB", (40, 20), (10, 120, 200)).save(png, "PNG")
    Image.new("RGB", (40, 20), (10, 120, 200)).save(tiff, "TIFF", dpi=(144, 144))
    return [
        ("text with bold (RTF)", {"public.rtf": on_main(rtf), "public.utf8-plain-text": "Bold and plain"},
         lambda it: it["type"] == "shape" and it["text"] == "*Bold* and plain"),
        ("a vector picture (PDF)", {"com.adobe.pdf": pdf.getvalue()},
         lambda it: it["asset"] and it["asset"]["primary"] == "pdf" and not it["asset"]["linked"]
         and abs(it["frame"][2] - 100) < 0.01),
        ("a file copied in the Finder", {"public.file-url": AppKit.NSURL.fileURLWithPath_(path).absoluteString()},
         lambda it: it["asset"] and it["asset"]["linked"]),
        ("a screenshot (PNG, and a TIFF that records 144 dpi)", {"public.png": png.getvalue(), "public.tiff": tiff.getvalue()},
         lambda it: it["asset"] and it["asset"]["primary"] == "png" and abs(it["frame"][2] - 20) < 0.01),
        ("text with a picture: the text", {"public.utf8-plain-text": "Caption", "com.adobe.pdf": pdf.getvalue()},
         lambda it: it["type"] == "shape" and it["text"] == "Caption"),
    ]


def put_clipboard(kinds: dict) -> None:
    import AppKit
    pb = AppKit.NSPasteboard.generalPasteboard()
    pb.clearContents()
    item = AppKit.NSPasteboardItem.alloc().init()
    for kind, data in kinds.items():
        if isinstance(data, str):
            item.setString_forType_(data, kind)
        else:
            item.setData_forType_(AppKit.NSData.dataWithBytes_length_(data, len(data)), kind)
    pb.writeObjects_([item])


def moved(before: dict, after: dict, dx: float) -> bool:
    return (before["frame"] is not None and after["frame"] is not None
            and abs(after["frame"][0] - before["frame"][0] - dx) < 1e-6)


# Formatting while typing, with real key presses (7 Dec 2026: bold taken off while typing came back
# when typing ended). In the page: what the editor shows (from the browser's computed styles), the
# runs it reads back, and the box's runs in the document, each as letters with their look
TEXT_JS = """(() => {
  const c = window.FA.canvas, s = window.FA.store;
  const hex = (css) => { const m = /rgba?\\(\\s*([\\d.]+)[,\\s]+([\\d.]+)[,\\s]+([\\d.]+)/.exec(css || "");
    return m ? "#" + m.slice(1, 4).map((v) => Math.round(+v).toString(16).padStart(2, "0")).join("") : css; };
  const key = (l) => [l.bold ? "B" : "-", l.italic ? "I" : "-", l.underline ? "U" : "-", l.baseline > 0 ? "^" : l.baseline < 0 ? "v" : "-",
    String(l.color || "#000000").toLowerCase(), +(+(l.size ?? 6)).toFixed(2)].join("");
  const said = (chars) => chars.map(([ch, k]) => ch + "[" + k + "]").join("");
  window.__tf = {
    shown() {
      const out = [], root = c.editor, k = c.editing?.k || c.k, w = document.createTreeWalker(root, NodeFilter.SHOW_TEXT);
      for (let n = w.nextNode(); n; n = w.nextNode()) {
        const t = n.textContent.replace(/\\u200b/g, "");
        if (!t) continue;
        const el = n.parentElement, cs = getComputedStyle(el);
        let u = false, b = 0;
        for (let e = el; e && e !== root.parentElement; e = e.parentElement) {
          const x = getComputedStyle(e);
          if (/underline/.test(x.textDecorationLine || "")) u = true;
          if (!b && e !== root && x.verticalAlign !== "baseline") b = /super/.test(x.verticalAlign) || parseFloat(x.verticalAlign) > 0 ? 1 : -1;
        }
        const wt = cs.fontWeight === "bold" ? 700 : cs.fontWeight === "normal" ? 400 : +cs.fontWeight;
        const l = { bold: wt >= 600, italic: /italic|oblique/.test(cs.fontStyle), underline: u, baseline: b, color: hex(cs.color),
          size: parseFloat(cs.fontSize) / k / (b ? 2 / 3 : 1) };
        for (const ch of t) out.push([ch, key(l)]);
      }
      return said(out);
    },
    runs(paragraphs) { return said(paragraphs.flatMap((p) => p.runs.flatMap((r) => [...r.t].filter((x) => x !== "\\n").map((ch) => [ch, key(r)])))); },
    model() { return c.editing ? this.runs(c.editorModel()) : null; },
    committed(id) { return this.runs(s.item(id).text.paragraphs); },
    select(a, b) { c.setEditorRange({ start: [0, a], end: [0, b] }); return true; },
    box(id, runs) {
      c.commitEdit();
      c.fit();
      s.update("Text", (d) => d.pages[s.pageIndex].items.push({ id, type: "shape", geom: "rect", textbox: true, frame: [40, 40, 200, 30],
        rot: 0, stroke: null, fill: null, text: { paragraphs: [{ align: "l", runs: runs.map(([t, more]) => ({ t, font: "Helvetica", size: 12, ...more })) }],
        insets: [0, 0, 0, 0], wrap: false, anchor: "t", autofit: "shape" } }), { select: [id] });
      c.startEdit(id);
      return true;
    },
    // Where to click to end typing: the page's bottom right corner, in the web view
    away() { const r = c.stage.getBoundingClientRect(), p = s.page(), [x, y] = c.toScreen(p.width - 6, p.height - 6); return [x + r.left, y + r.top]; },
    state(id) { return JSON.stringify({ editing: !!c.editing, shown: c.editing ? this.shown() : null, model: this.model(),
      committed: s.item(id) ? this.committed(id) : null, pages: s.doc.pages.map((p) => p.name), last: s.history.at(-1)?.label,
      eyedropping: document.body.classList.contains("eyedropping") }); },
  };
  return true;
})()"""


def text_formatting(window, ns_window) -> dict:
    """Bold, italic, underline, raised and lowered text with their real keys while typing, words typed
    over a selection and after the caret's look is changed, and typing ended by Escape or a real
    click: what the editor shows is what it reads back at every step, and what the document gets.
    {"passed", "total", "failed": [...]}"""
    window.evaluate_js(TEXT_JS)
    js = lambda code: window.evaluate_js(code)   # noqa: E731
    state = lambda: json.loads(js("window.__tf.state('tfKeys')"))   # noqa: E731
    B, P = "B---#00000012", "----#00000012"

    def wait(cond):
        for _ in range(40):
            time.sleep(0.05)
            st = state()
            if cond(st):
                return st
        return state()

    steps = [
        # (setup, keys, what, check on the state)
        ("window.__tf.box('tfKeys', [['Hello ', { bold: true }], ['world', {}]]) && window.__tf.select(0, 11)", ["cmd+b"],
         "⌘B over words part bold makes them all bold", lambda st: st["model"] == "".join(f"{c}[{B}]" for c in "Hello world")),
        (None, ["cmd+b"], "⌘B again takes it off them all", lambda st: st["model"] == "".join(f"{c}[{P}]" for c in "Hello world")),
        ("window.__tf.select(6, 11)", ["cmd+i"], "⌘I on a word", lambda st: st["model"].endswith("d[-I--#00000012]")),
        ("window.__tf.select(0, 5)", ["x"], "a letter typed over highlighted words", lambda st: st["model"].startswith("x[")),
        ("window.__tf.select(7, 7)", ["cmd+u", "y", "z"], "⌘U with only the caret, then typing",
         lambda st: st["model"].endswith("y[-IU-#00000012]z[-IU-#00000012]")),
        (None, ["cmd+shift+=", "2"], "⌘⇧= then typing: raised", lambda st: st["model"].endswith("2[-IU^#00000012]")),
        (None, ["cmd+=", "3"], "⌘= then typing: lowered", lambda st: st["model"].endswith("3[-IUv#00000012]")),
        # (I and ⇧I are Insert picture's and the eyedropper's keys only outside text: typed here, they're letters)
        (None, ["i"], "I typed is a letter, the eyedropper staying off",
         lambda st: st["model"].endswith("i[-IUv#00000012]") and not st["eyedropping"]),
        (None, ["shift+i"], "⇧I typed is a capital I, the eyedropper staying off",
         lambda st: st["model"].endswith("I[-IUv#00000012]") and not st["eyedropping"]),
        ("window.__tf.select(0, 10)", ["backspace", "n", "e", "w"], "everything deleted and new words typed",
         lambda st: st["model"].startswith("n[") and "w[" in st["model"]),
        (None, ["escape"], "Escape ends typing, the document getting what was shown", lambda st: not st["editing"]),
    ]
    passed, failed, last_shown = 0, [], None
    for setup, keys, what, check in steps:
        if setup:
            js(setup)
        before = state()
        for k in keys:
            press(ns_window, k)
            time.sleep(0.15)
        st = wait(lambda st: (not st["editing"] or st["shown"] == st["model"]) and check(st))
        if st["editing"]:
            ok = st["shown"] == st["model"] and check(st)
            last_shown = st["shown"]
        else:
            ok = check(st) and st["committed"] == (last_shown or before["shown"])
        passed += ok
        if not ok:
            failed.append({"keys": "+".join(keys), "wanted": what, "state": st})
    # The case reported: a bold box, all of it highlighted, ⌘B to take the bold off, then a real
    # click on the page: not bold in the document either
    js("window.__tf.box('tfKeys2', [['Bold text', { bold: true }]]) && window.__tf.select(0, 9)")
    press(ns_window, "cmd+b")
    st = wait(lambda st: True)
    shown_off = json.loads(js("window.__tf.state('tfKeys2')"))
    click(ns_window, json.loads(js("JSON.stringify(window.__tf.away())")))
    for _ in range(40):
        time.sleep(0.05)
        end = json.loads(js("window.__tf.state('tfKeys2')"))
        if not end["editing"]:
            break
    ok = (shown_off["shown"] == shown_off["model"] == "".join(f"{c}[{P}]" for c in "Bold text")
          and not end["editing"] and end["committed"] == shown_off["shown"])
    passed += ok
    if not ok:
        failed.append({"keys": "cmd+b, click", "wanted": "bold taken off a bold box while typing stays off after a click on the page",
                       "state": [shown_off, end]})
    # ⌘Z after typing that followed a change: the typing goes (the text's own undo), then the change
    # (undoTyping); whatever it takes back, what's shown is what's read and what the document gets
    js("window.__tf.box('tfKeys3', [['ab', {}]]) && window.__tf.select(0, 1)")
    press(ns_window, "cmd+b")
    time.sleep(0.2)
    js("window.__tf.select(2, 2)")
    trail = []
    for k in ["c", "d", "cmd+z", "cmd+z", "cmd+z", "cmd+z", "cmd+shift+z", "cmd+shift+z"]:
        press(ns_window, k)
        time.sleep(0.2)
        trail.append((k, json.loads(js("window.__tf.state('tfKeys3')"))))
    press(ns_window, "escape")
    time.sleep(0.3)
    end = json.loads(js("window.__tf.state('tfKeys3')"))
    shown = [st["shown"] for _, st in trail]
    ok = (all(st["shown"] == st["model"] for _, st in trail) and not end["editing"] and end["committed"] == shown[-1]
          and shown[2] == f"a[{B}]b[{P}]" and shown[3] == f"a[{P}]b[{P}]" and shown[5] == shown[3] and shown[6] == shown[2]
          and end["pages"] == trail[0][1]["pages"] and all(st["last"] in ("Text", "Bold", "Edit text") for _, st in trail))
    passed += ok
    if not ok:
        failed.append({"keys": "c, d, cmd+z ×4, cmd+shift+z ×2", "wanted": "⌘Z takes back the typing, then the bold before it, then nothing more (no other field's "
                       "typing); ⌘⇧Z puts the bold back; shown = read = committed throughout",
                       "state": [st for _, st in trail] + [end]})
    return {"passed": passed, "total": len(steps) + 2, "failed": failed}


def run(window, ns_window) -> dict:
    """Press every step's keys in the editor; returns {"passed", "total", "failed": [...]}."""
    window.evaluate_js(SETUP_JS)
    # A dialog open at the start, such as the offer to recover unsaved work from earlier sessions,
    # is closed as Not now closes it: Return would choose Recover, and this window's edits would
    # then be saved over that work
    window.evaluate_js("document.querySelectorAll('dialog[open]').forEach((d) => d.close()); true")
    state = lambda: json.loads(window.evaluate_js(STATE_JS))
    clipboard = save_clipboard()
    passed, failed = 0, []
    try:
        for keys, want in STEPS:
            before = state()
            press(ns_window, keys)
            for _ in range(40):   # the web view handles key events in its own process: wait a little
                time.sleep(0.05)
                after = state()
                ran = after["ran"][len(before["ran"]):]
                ok = ran == want.get("ran", []) and want.get("check", lambda b, s: True)(before, after)
                if ok:
                    break
            passed += ok
            if not ok:
                failed.append({"keys": keys, "wanted": want.get("what") or want.get("ran"), "ran": ran,
                               "keydown": after["keys"][len(before["keys"]):]})
        # A text field keeps its own editing keys
        if not window.evaluate_js(FIELD_JS):
            failed.append({"keys": "(text field)", "wanted": "a field in the right-hand panel", "ran": [], "keydown": []})
        for keys, saves in FIELD_STEPS:
            before = state()
            press(ns_window, keys)
            time.sleep(0.3)
            after = state()
            ran, keydown = after["ran"][len(before["ran"]):], after["keys"][len(before["keys"]):]
            if saves:
                ok = ran == ["save"] and not after["field"]
            else:
                ok = ran == [] and after["field"] and not any(k["prevented"] for k in keydown)
            passed += ok
            if not ok:
                failed.append({"keys": f"{keys} in a text field", "wanted": "save" if saves else "left to the field",
                               "ran": ran, "keydown": keydown, "field focused": after["field"]})
        window.evaluate_js("document.activeElement.blur(); true")
        # Real clicks with ⌘ held: the first adds the other shape to the selection, the second
        # takes it away again
        import AppKit
        _, b = json.loads(window.evaluate_js(CLICK_JS))
        selection = lambda: window.evaluate_js("window.FA.store.selection.join()")   # noqa: E731
        for want, what in (("clickA,clickB", "a ⌘-click adds the object to the selection"),
                           ("clickA", "a ⌘-click on a selected object takes it away")):
            click(ns_window, b, AppKit.NSEventModifierFlagCommand)
            for _ in range(40):
                time.sleep(0.05)
                if selection() == want:
                    break
            got = selection()
            passed += got == want
            if got != want:
                failed.append({"keys": "cmd+click", "wanted": what, "ran": [], "keydown": [], "selection": got})
        # A plain click on the part of an object outside the page picks it
        view = click(ns_window, json.loads(window.evaluate_js(OFF_PAGE_JS)))
        for _ in range(40):
            time.sleep(0.05)
            if selection() == "offPage":
                break
        got = selection()
        passed += got == "offPage"
        if got != "offPage":
            failed.append({"keys": "click", "wanted": "a click on the part of an object outside the page selects it", "ran": [],
                           "keydown": [], "selection": got, "view": view})
        # A title tab worked with the mouse: its handles drawn again on each press must not cost the
        # double-click (nor the pivot's)
        window.evaluate_js(TAB_JS)
        tabs = lambda: json.loads(window.evaluate_js("JSON.stringify(window.__tabs.state())"))   # noqa: E731
        spot = lambda what: json.loads(window.evaluate_js(f"JSON.stringify(window.__tabs.{what}())"))   # noqa: E731

        def comes(cond):
            for _ in range(60):
                time.sleep(0.05)
                if cond(tabs()):
                    return True
            return False

        def twice(at):
            click(ns_window, at)
            click(ns_window, at, count=2)
        comes(lambda s: s["wide"])
        clicks = (("a double-click on a title tab's handle puts it back as it was", lambda: twice(spot("handle")),
                   lambda s: s["width"] < s["wide"] - 10),
                  ("a title tab dragged moves along its side",
                   lambda: click(ns_window, spot("mid"), to=[spot("mid")[0] - 40, spot("mid")[1]]), lambda s: s["at"] < 0.45),
                  # (⌘ with the arrow keys: its words in it, a tenth of a point; Ctrl with them is the Mac's, for Spaces)
                  ("⌘→ on a title tab in hand moves its words in it, and ⌘⇧↑ a point up",
                   lambda: (window.evaluate_js("document.activeElement?.blur?.(); true"), press(ns_window, "cmd+right"), press(ns_window, "cmd+shift+up")),
                   lambda s: s["inHand"] and abs(s["shift"][0] - 0.1) < 1e-6 and abs(s["shift"][1] + 1) < 1e-6 and s["at"] < 0.45),
                  ("a double-click on a title tab opens its words", lambda: twice(spot("mid")), lambda s: s["editing"]),
                  ("a double-click on a moved pivot puts it back in the middle",
                   lambda: (window.evaluate_js("window.FA.canvas.commitEdit(); true"), twice(spot("pivot"))), lambda s: not s["pivot"]))
        for what, act, cond in clicks:
            try:
                act()
                ok = comes(cond)
            except Exception:   # noqa: BLE001 (nothing to press: the step before it failed)
                ok = False
            passed += ok
            if not ok:
                failed.append({"keys": "mouse", "wanted": what, "ran": [], "keydown": [], "state": tabs()})
        # ⌘V with what other apps copy
        import tempfile
        with tempfile.TemporaryDirectory() as folder:
            samples = paste_samples(folder)
            for what, kinds, ok_item in samples:
                put_clipboard(kinds)
                before = {it["id"] for it in json.loads(window.evaluate_js(ITEMS_JS))}
                press(ns_window, "cmd+v")
                new = []
                for _ in range(60):
                    time.sleep(0.05)
                    new = [it for it in json.loads(window.evaluate_js(ITEMS_JS)) if it["id"] not in before]
                    if new:
                        break
                ok = len(new) == 1 and bool(ok_item(new[0]))
                passed += ok
                if not ok:
                    failed.append({"keys": f"cmd+v with {what}", "wanted": what, "ran": [], "keydown": [], "pasted": new})
    finally:
        restore_clipboard(clipboard)
    return {"passed": passed, "total": len(STEPS) + len(FIELD_STEPS) + 3 + len(clicks) + len(samples), "failed": failed}
