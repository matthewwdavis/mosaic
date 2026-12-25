// Start-up and commands: one registry drives the keyboard, the toolbar and the shortcuts list.

// Collected for the start-up smoke test (and handy when debugging in the app window)
window.__faErrors = [];
// ...and kept in mosaic's log (the first few of a session), which Help > Report a Problem takes along
const noteError = (text, where = "") => {
  window.__faErrors.push(text);
  if (window.__faErrors.length <= 30) rpc("log_error", where ? `${text} (${where})` : text).catch(() => {});
};
window.addEventListener("error", (e) => noteError(String(e.message), e.filename ? `${String(e.filename).split("/").pop()}:${e.lineno}` : ""));
window.addEventListener("unhandledrejection", (e) => noteError(String(e.reason?.message || e.reason)));

import { rpc } from "./api.js";
import {
  canvas, copyItems, detachMoved, detachRegion, findDeep, flipItem, groupTurn, resizedText, scaleItem, scaleTogether, shiftGuides,
  allLines, allRegions, idsWithin, noteFollowers, shiftItem, turnable, turnedFrame, withRegionLines,
} from "./canvas.js";
import { calloutActions, newBracketTo } from "./calloutapp.js";
import { followCallouts, hasWords, isCallout, partOf } from "./callout.js";
import { asRead, setShift, shiftOf, shiftWords } from "./wordplace.js";
import { tabActions } from "./tabapp.js";
import { followTabs, isTabbed } from "./tabs.js";
import { contextMenu } from "./contextmenu.js";
import { ROUND_MAX, ROUND_START, areasWith, dashesDiffer, fuseMembers, fusePlace, fuseSwitch, fusedIn, roundOf } from "./fuse.js";
import { leftOut as fuseLeftOut } from "./fusecut.js";
import { gridFor } from "./gridlayout.js";
import { canHold, copiesOf, editGroup, finishEdits, makeSymbol, placedItems, symbolOf } from "./symbols.js";
import { middle, panelAt } from "./labels.js";
import { button, fileOf, inspector, journalOf, journalPreset, refreshGaps } from "./inspector.js";
import { spacedStarts } from "./gaps.js";
import { copiedCopyNote, panels } from "./panels.js";
import { citeDialog, copyText } from "./cite.js";
import { textRibbon } from "./textribbon.js";
import { colourTools } from "./colourtools.js";
import { historyNotice, restoreNotice } from "../../labapp/history.js";   // (History's notices in the status bar)
import { installTips } from "../../labapp/tips.js";   // (a button's callout, shared with prose: labapp's web/tips.js)
import { isSearchKey } from "../../labapp/cmdsearch.js";   // (command search's ⌘⇧P, shared with prose)
import { updates } from "./updates.js";
import { spelling } from "./spelling.js";   // (spelling while typing and Check Spelling, shared with prose: labapp's web/spelling.js)
import { rulers } from "./rulers.js";
import { splitters } from "./splitters.js";
import { setFitLeast } from "../../labapp/fittext.js";   // (Preferences ▸ Smallest pane text, for the panels and the ribbon)
import { findItem, store } from "./store.js";
import { applyStyle, styleOf } from "./styles.js";
import { SAME, sameAs, sameCommand } from "./selectsame.js";
import { barPlace, barPreview, drawnBar, drawnDirection, measuredText, niceLength, pageScale, pageToSource, parseLength, pxPerPt, scaleText } from "./scalebar.js";
import { ZOOM_ROUNDING, zoomShape } from "./zoom.js";
import { dropLost, hiddenOf, liftedFrom, lostAfterUpdate, putBack } from "./liftedtext.js";
import { followPValues, pStyle, stackLevels, upgradeDoc } from "./brackets.js";
import { colourHolders, swatchById } from "./swatches.js";
import { PARA_FORMAT, RUN_FORMAT, applyTextStyle, applyToParagraph, formatOf, restyle, labelItems, setFormat } from "./textstyles.js";
import { applyAspects, applyObjectStyle, formatOf as lookOf, restyle as restyleObjects, setAspects, styledObjects, takeLook,
  tickedAspects } from "./objectstyles.js";
import { installDialogDrag } from "./dragdialog.js";
import { GLASS_LEVELS, glass, glassLevel } from "./glass.js";
import { canMove, containerAt, moveItems } from "./layers.js";
import { cropToDrawnShape, drawnPair, ratioEntries, selectedPicture } from "./crop.js";
import { previousAdjustments, restoreAdjustments, sourceSize, takeNewFile } from "./reloadreset.js";
import {
  MOD, UNIT_LABEL, announce, clone, describeItem, display, fmt, h, isMac, itemBBox, itemLabel, itemsBBox, lengthText, lineMidpoints,
  roundStep, shapeCatalog, tabBase, toUnit, uid,
} from "./util.js";

// Settings each window keeps for itself, though saved for the next window to start with: the
// view switches and the interface's state (tabs, folded sections, panel widths). The rest are
// the app's, the same in every window
const WINDOW_PREFS = ["show_rulers", "show_grid", "show_guides", "snap", "show_page_edge", "dim_off_page", "fit_on_resize", "ribbon_tab", "inspector_tabs",
  "inspector_closed", "panel_widths"];

// The list an object is in: the page's, or a group's
const listWith = (items, id) => (items.some((it) => it.id === id) ? items
  : items.map((it) => (it.type === "group" ? listWith(it.items, id) : null)).find(Boolean) || null);
// What a fused group became (fusePermanent), its new objects given ids; one in the group's place is another object
function withIds(it) {
  if (it.type !== "group") { it.id = uid("it"); return; }
  const walk = (list) => list.forEach((x) => { x.id = x.id || uid("it"); if (x.type === "group") walk(x.items); });
  walk(it.items);
}

const app = {
  prefs: {},
  info: {},
  fonts: [],
  mod: MOD,
  clipboard: null,
  commands: {},

  async run(name) {
    const c = this.commands[name];
    if (!c) return;
    try {
      await c.run();
    } catch (err) {
      console.error(err);
      announce(`${c.label} failed: ${err.message}`);
    }
  },

  async savePrefs(p) {
    // This window keeps its own view switches and interface state, whatever another saved
    const own = Object.fromEntries(WINDOW_PREFS.filter((k) => !(k in p) && k in this.prefs).map((k) => [k, this.prefs[k]]));
    this.prefs = { ...(await rpc("prefs_set", p)), ...own };
    applyPrefs(this.prefs);
    store.emit("doc", {});
    this.syncMenus();
  },
  // Settings changed in another window (the theme, units...), taken when this one comes to the front
  async refreshPrefs() {
    let saved;
    try { saved = await rpc("prefs_get"); } catch { return; }
    const changed = Object.keys(saved).filter((k) => !WINDOW_PREFS.includes(k) && JSON.stringify(saved[k]) !== JSON.stringify(this.prefs[k]));
    if (!changed.length) return;
    for (const k of changed) this.prefs[k] = saved[k];
    applyPrefs(this.prefs);
    store.emit("doc", {});
    this.syncMenus();
    if (changed.includes("history") && this.macMenus) rpc("set_menus", this.menuSpec()).catch(() => {});   // (Combine with a Copy greys)
  },

  // The Mac menu bar (macmenu.py makes it from this): File, Edit, View, Window and Help, with the
  // commands' own shortcuts. Actions are the commands' names, or pastePicture, vision:<mode>,
  // open:<path> (File > Open Recent, made in Python from the recent documents)
  menuSpec() {
    const c = (title, action, extra = {}) => ({ title, action, keys: this.commands[action]?.keys || null, ...extra });
    const checks = this.menuChecks();
    const tick = (title, action) => c(title, action, { check: checks[action] });
    return [
      { title: "File", items: [c("New", "new"), c("Open…", "open"), { title: "Open Recent", recent: true }, "-",
        { title: "Close", selector: "performClose:", keys: `${M}W` }, c("Save", "save"), c("Save As…", "saveAs"),
        c("Save Checkpoint…", "saveCheckpoint"), c("Rename…", "rename"), tick("AutoSave", "toggleAutoSave"),
        // (History: labapp's history.js, Settings ▸ History; it has the earlier versions mosaic
        // kept before it too. Combine with a Copy greyed while History is off: run from command
        // search, it says why)
        c("History…", "history"), c("Compare with a Checkpoint…", "compareCheckpoint"),
        c("Combine with a Copy…", "combineCopy", { enabled: this.historyOn() }),
        c("Restore from Backup…", "restoreFromBackup"), "-",
        c("Refresh All Pictures", "refreshAll"), "-",
        c("Export…", "export"), c("Export with History…", "exportWithHistory"), c("Check Before Export…", "preflight"),
        c("Figure Report…", "figureReport")] },
      { title: "Edit", items: [c("Undo", "undo"), c("Redo", "redo"), "-",
        c("Cut", "cut"), c("Copy", "copy"), c("Paste", "paste"), c("Paste as Picture", "pastePicture"),
        c("Duplicate", "duplicate"), c("Transform Again", "transformAgain"), c("Delete", "delete"), c("Select All", "selectAll"),
        { title: "Select Same", items: SAME.map(([what, name]) => c(name.replace(/\b(?!and\b|of\b)\w/g, (ch) => ch.toUpperCase()), sameCommand(what))) }, "-",
        c("Copy Style", "copyStyle"), c("Paste Style", "pasteStyle"), c("Pick Colour from Page", "eyedropper"), "-",
        c("Check Spelling…", "checkSpelling"), tick("Check Spelling While Typing", "toggleSpelling")] },
      { title: "View", items: [c("Zoom In", "zoomIn"), c("Zoom Out", "zoomOut"), c("True Size", "zoom100"),
        c("Fit Page in Window", "zoomFit"), tick("Fit on Window Resize", "toggleFitOnResize"), c("Centre Page", "centrePage"), "-",
        tick("Rulers", "toggleRulers"), tick("Grid", "toggleGrid"), c("Grid Settings…", "gridSettings"), tick("Guides", "toggleGuides"), tick("Snap", "toggleSnap"),
        tick("Arrow Keys Follow the Zoom", "toggleNudgeZoom"), tick("Scale Text and Lines with Groups", "toggleScaleTextLines"),
        tick("Dangerous Mode", "toggleDangerous"), "-",
        tick("Page Edge", "togglePageEdge"), tick("Dim Off the Page", "toggleDimOffPage"), tick("Preview", "togglePreview"),
        tick("Show Plots from Their SVG Copies", "togglePlotPreviewSvg"), "-",
        { title: "Glass", items: GLASS_LEVELS.map(([k, name]) => tick(name, `glass_${k}`)) },
        { title: "Colour-Vision Preview", items: [...VISION.map(([mode, title]) => tick(title, `vision:${mode}`)), "-",
          c("Side by Side…", "compareVision")] }, "-",
        // (only while Preferences ▸ AI agents is on: agents.js adds the commands)
        ...(this.commands.toggleAgents ? [{ title: "AI Agents", items: [tick("Chat", "toggleAgents"),
          c("New Agent Conversation", "agentsNew", { enabled: !this.commands.agentsNew.hidden() }),
          c("Stop the Agent", "agentsStop", { enabled: !this.commands.agentsStop.hidden() }), "-",
          c("AI Agents Settings…", "agentsSettings")] }, "-"] : []),
        { title: "Enter Full Screen", selector: "toggleFullScreen:", keys: "⌃⌘F" }] },
      { title: "Window", window: true },
      { title: "Help", help: true, items: [c("Keyboard Shortcuts and Help", "shortcuts"), c("Search Commands…", "commandSearch"), "-",
        { title: "User Guide", url: `${REPO}/blob/main/docs/guide.md` },
        c("Open the Sample Figure", "openSample"), c("Cite mosaic…", "cite"),
        c("Report a Problem…", "reportProblem"),
        { title: "Suggest an Idea…", url: `${REPO}/issues/new?template=idea.yml` }] },
    ];
  },
  // Which of the Mac menu bar's items are ticked
  menuChecks() {
    const vision = canvas.colourVision || "normal";
    return { toggleRulers: !!this.prefs.show_rulers, toggleGrid: !!this.prefs.show_grid, toggleGuides: !!this.prefs.show_guides,
      toggleSnap: !!this.prefs.snap, toggleNudgeZoom: !!this.prefs.nudge_zoom, toggleFitOnResize: this.prefs.fit_on_resize !== false, toggleDangerous: !!this.dangerous,
      toggleScaleTextLines: !!this.prefs.scale_text_lines, toggleSpelling: this.prefs.spelling !== false,
      togglePageEdge: this.prefs.show_page_edge !== false, toggleDimOffPage: this.prefs.dim_off_page !== false,
      togglePreview: !!canvas.preview, togglePlotPreviewSvg: !!this.prefs.plot_preview_svg, toggleAutoSave: !!store.doc?.meta?.autosave,
      ...Object.fromEntries(GLASS_LEVELS.map(([k]) => [`glass_${k}`, glassLevel(this.prefs.glass) === k])),
      ...(this.commands.toggleAgents ? { toggleAgents: !!agentsTab?.showing } : {}),
      ...Object.fromEntries(VISION.map(([mode]) => [`vision:${mode}`, vision === mode])) };
  },
  syncMenus() {
    if (this.macMenus) rpc("menu_checks", this.menuChecks()).catch(() => {});
  },
  // A Mac menu item chosen: as its keys would, so nothing while a dialog is open
  menu(action) {
    if (document.querySelector("dialog[open]")) return;
    if (action === "pastePicture") return this.paste("picture");
    if (action.startsWith("vision:")) return canvas.setColourVision(action.slice(7));
    if (action.startsWith("open:")) return this.open(action.slice(5));
    return this.run(action);
  },
  // Cut, Copy, Paste, Undo, Redo, Select All or Delete from the Mac menu bar: true when a text
  // field has the focus (it does them itself, from AppKit), else the editor's command
  menuEdit(action) {
    // Typing in a box: Undo and Redo take back a change from the ribbon first, as ⌘Z does there
    // (canvas.undoTyping; the web view's own undo can't see it: 7 Dec 2026). Not twice for one
    // press that the page's key handling took already
    if ((action === "undo" || action === "redo") && canvas.editing) {
      if (performance.now() - (canvas.editing.keyUndoAt ?? -1e9) < 400 || canvas.undoTyping(action === "redo")) return false;
    }
    if (isField(document.activeElement) || (action === "copy" && pickedText())) return true;
    this.menu(action);
    return false;
  },
  // Interface state (the open tab, folded sections) is kept without redrawing anything
  rememberUi(p) {
    Object.assign(this.prefs, p);
    rpc("prefs_set", p).catch(() => {});
  },
  // How far an arrow key moves the selection ({pt, text}): following the zoom (the nudge_zoom
  // setting), the smallest round amount in the panels' units that is at least 1 pt at 100%, so a
  // press moves about the same distance on screen at any zoom; else 1 pt
  nudgeStep() {
    return this.prefs.nudge_zoom ? roundStep(1 / canvas.zoom, display.units) : { pt: 1, text: "1 pt" };
  },
  // Rulers, grid, guides and snapping are switched from the toolbar, the keyboard and Preferences
  async togglePref(key, onMessage, offMessage) {
    const on = !this.prefs[key];
    await this.savePrefs({ [key]: on });
    announce(on ? onMessage : offMessage);
  },
  // Preview (canvas.setPreview): only what's on the page, as it exports, without guides or the
  // grid. Never saved: every window opens with it off
  togglePreview(on = !canvas.preview) {
    canvas.setPreview(on);
    panels.renderPreview?.();
    inspector.render();   // (the Guides section says why they're hidden)
    this.syncMenus();
    announce(canvas.preview ? `Preview on: only what's on the page shows, as it exports, with no guides or grid. `
      + `${this.commands.togglePreview.keys} turns it off` : "Preview off");
  },
  // Dangerous mode (liftedtext.js): a double-click on a placed plot's text lifts it out as a text
  // box. Never saved: every window opens with it off
  dangerous: false,
  toggleDangerous(on = !this.dangerous) {
    this.dangerous = !!on;
    canvas.setDangerous(this.dangerous);
    panels.renderDangerous?.();
    this.syncMenus();
    announce(this.dangerous ? "Dangerous mode on: double-click a placed plot's text to lift it out of the plot as a text box"
      : "Dangerous mode off");
  },

  // Files ---------------------------------------------------------------------------

  async confirmDiscard() {
    return !store.dirty || panels.confirm("Discard changes?", "This document has unsaved changes. Discard them?", "Discard");
  },
  // Nothing on any page, nothing unsaved and no dialog open: New and Open replace this window's
  // figure rather than opening another window
  isBlank() {
    return !!store.doc && !store.dirty && store.doc.pages.every((p) => !p.items.length) && !document.querySelector("dialog[open]");
  },
  // A new window (in the app) with a document, a deck's chosen slides or a blank figure. False
  // where there are no windows to open (the browser): this window takes it instead
  async openWindow(path = null, slides = null) {
    if (!this.info.windows) return false;
    const r = await rpc("open_window", path, slides);
    return !!(r.opened || r.shown);
  },
  // Help > Open the Sample Figure: four small plots as panels a-d, as an unsaved figure of its
  // own (in this window if it's blank, else it asks before replacing what's here)
  async openSample(first = false) {
    if (!first && !this.isBlank() && !(await this.confirmDiscard())) return;
    store.setDoc(await rpc("sample_document"));
    canvas.fit();
    announce(first ? "Welcome to mosaic. This is a sample figure to try things on: drag a plot, or press ? for help. File > New starts your own."
      : "The sample figure, to try things on");
  },
  async newDocument() {
    if (!this.isBlank() && (await this.openWindow())) return;
    if (!(await this.confirmDiscard())) return;
    store.setDoc(await rpc("new_document"));
    canvas.fit();
    announce("New document");
  },
  // A document or a deck's slides: in this window if it's blank, else in a new one (in the
  // browser, in this window after asking about unsaved changes). A document open already comes
  // to the front. opts.slides: a deck's slides, chosen already; opts.reuse false: never this
  // window (a second document opened at once). True when it opened
  async open(path = null, opts = {}) {
    const windows = !!this.info.windows;
    if (!windows && !(await this.confirmDiscard())) return false;
    if (!path) {
      if (this.info.native) path = (await rpc("open_dialog", "document"))?.[0];
      else path = await panels.pathDialog("Open a document or PowerPoint deck", `/path/to/figure${docExt()}`, this.prefs.recent || []);
    }
    if (!path) return false;
    if (windows && !isDeck(path) && (await rpc("show_document", path))) {
      announce(`${path.split(/[\\/]/).pop()} is open already`);
      return true;
    }
    const here = !windows || (opts.reuse !== false && this.isBlank());
    // A PowerPoint deck: its slides to open first (all of them if there's just one), chosen here,
    // unless a dialog is open here: then in the new window
    let slides = opts.slides || null;
    if (isDeck(path) && !slides) {
      if (!here && document.querySelector("dialog[open]")) return this.openWindow(path);
      slides = await this.chooseSlides(path, { verb: "Open" });
      if (!slides) return false;
    }
    if (!here) return this.openWindow(path, slides);
    announce("Opening…");
    const res = await rpc("open_document", path, slides);
    store.setDoc(finishEdits(res.doc), res.path);
    if (!res.path && res.suggested) store.suggested = res.suggested;
    canvas.fit();
    if (res.report?.length) panels.reportDialog("Imported from PowerPoint", res.report);
    announce(`Opened ${res.doc.meta?.title || "document"}, ${res.doc.pages.length} pages`);
    if (res.newer) updates.newerDocument(res.newer);
    if (res.history && res.path) this.historyFromFile(res.path);   // (exported with its history: taken in, not waited for)
    return true;
  },
  // Documents double-clicked in the Finder (or chosen with Open With, or dropped on the Dock
  // icon) while mosaic runs, sent to the window in front (macopen.py): the first can open
  // here, the others in windows of their own
  async openFromSystem(paths) {
    for (const [k, p] of paths.entries()) await this.openReporting(p, { reuse: k === 0 });
  },
  // Open, saying in a dialog if it couldn't (a document the system or another window handed over)
  async openReporting(path, opts) {
    try {
      return await this.open(path, opts);
    } catch (err) {
      panels.reportDialog("Couldn't open the document", [`${path.split(/[\\/]/).pop()}: ${err.message || err}`]);
      return false;
    }
  },
  // The close question's Save (closing.py): saved, asking where for a figure never saved; true
  // once it is, so the window closes, false if that was cancelled or failed (it stays open)
  async saveToClose() {
    try {
      await this.save();
    } catch (err) {
      panels.reportDialog("Couldn't save", [`${docName()}: ${err.message || err}`]);
      return false;
    }
    return !store.dirty;
  },
  // The unsaved work kept as a recovery copy now (another window is restarting mosaic to update,
  // or this one is closing without saving)
  async keepCopy() {
    if (store.dirty && store.doc) await rpc("autosave", store.doc, store.autosaveKey, store.path || null);
    return true;
  },
  // Unsaved work is kept as it goes: a recovery copy (with AutoSave on, the file itself)
  // KEEP_QUIET ms after the last change, at once when the window loses focus (another app or
  // window), and at least once a minute while changes go on. The server keeps some of those
  // copies as a history, and each file saved over as an earlier version (kept.py)
  keptVersion: 0,
  noteChange() {
    clearTimeout(this.keepTimer);
    if (store.version !== this.keptVersion) this.keepTimer = setTimeout(() => this.keepNow(), KEEP_QUIET);
  },
  async keepNow() {
    clearTimeout(this.keepTimer);
    if (!store.doc || !store.dirty || store.version === this.keptVersion) return;
    if (this.keeping) { this.keepAgain = true; return; }
    this.keeping = true;
    const version = store.version;
    try {
      if (store.doc.meta?.autosave && store.path && this.autoSaveHeld !== store.path) await this.autoSaveFile(version);
      else await rpc("autosave", store.doc, store.autosaveKey, store.path || null);
      this.keptVersion = version;
    } catch (err) {
      console.error(err);
    } finally {
      this.keeping = false;
      if (this.keepAgain || store.version !== this.keptVersion) { this.keepAgain = false; this.noteChange(); }
    }
  },
  // AutoSave's own save, into the file: no dialogs (a problem goes in the status bar, and a
  // recovery copy is kept instead). Changes made meanwhile stay unsaved, for the next one
  async autoSaveFile(version) {
    const path = store.path;
    try {
      const res = await this.saveTo(path, { auto: true });
      if (res?.outside) announce(`AutoSave saved ${path.split(/[\\/]/).pop()}${this.outsideNote(res)}`);
      if (!res) {
        // (History's question about a copy made outside mosaic, cancelled: AutoSave waits for a save)
        this.autoSaveHeld = path;
        announce(`AutoSave waits until ${path.split(/[\\/]/).pop()} is saved (${this.commands.save.keys}); a recovery copy is kept meanwhile`);
        await rpc("autosave", store.doc, store.autosaveKey, path);
        return;
      }
    } catch (err) {
      announce(`AutoSave couldn't save ${path.split(/[\\/]/).pop()} (${err.message || err}); a recovery copy is kept instead`);
      await rpc("autosave", store.doc, store.autosaveKey, path);
      return;
    }
    if (store.path === path && store.version === version) {
      store.markSaved(path);
      rpc("discard_autosave", store.autosaveKey).catch(() => {});
    }
  },
  // AutoSave (the document's own switch, saved with it): changes go into its file as you work.
  // A figure never saved is saved first (the Save dialog); turning it off saves once more
  async toggleAutoSave(on = !store.doc?.meta?.autosave) {
    if (on && !store.path) {
      await this.save(true);
      if (!store.path) return announce("AutoSave stays off until the figure has been saved");
    }
    store.doc.meta = { ...(store.doc.meta || {}), autosave: !!on };
    store.dirty = true;
    store.version += 1;
    store.emit("doc", {});
    this.syncMenus();
    if (on) {
      await this.keepNow();
      const every = this.historyOn() ? this.prefs.history?.every_minutes ?? 10 : 0;
      announce(`AutoSave on: ${docName()} is saved as you work`
        + (every ? `, and History keeps a checkpoint every ${every === 1 ? "minute" : `${every} minutes`} (File ▸ History…)` : ""));
    } else {
      await this.save();
      announce("AutoSave off: save with ⌘S as before");
    }
  },
  async save(as = false) {
    let path = store.path;
    if (as || !path) {
      // (Save As takes .mff, an older .mosaic's name too: the file saved under its own name stays as it was)
      const suggested = (store.path && `${stripDocExt(store.path)}${docExt()}`) || store.suggested
        || `${store.doc.meta?.title || "Untitled figure"}${docExt()}`;
      if (this.info.native) path = await rpc("save_dialog", suggested.split(/[\\/]/).pop(), dirOf(store.path || store.suggested));
      else path = await panels.pathDialog("Save as", suggested);
    }
    if (!path) return;
    const res = await this.saveTo(path, { from: as ? store.path : null });
    if (!res) return;   // (History's question about a copy, cancelled: nothing saved)
    store.markSaved(res.path);
    this.autoSaveHeld = null;
    rpc("discard_autosave", store.autosaveKey).catch(() => {});
    announce(`Saved ${res.path.split(/[\\/]/).pop()}` + (res.warnings.length ? `, with ${res.warnings.length} warnings` : "")
      + this.outsideNote(res));
    // (History's size notice comes from its upkeep after the save: asked for here too, for a page
    // with no window of its own to be told, as the browser's)
    if (this.historyOn()) setTimeout(() => this.historyNotices(), 2500);
    if (res.warnings.length) panels.reportDialog("Saved, with warnings", res.warnings);
  },
  // Save the figure to a file (save_document). With History on, the figure's id comes back (given
  // at its first save, or a new one for Save As, `from` being the file it was), and a copy made
  // outside mosaic may first ask which history it keeps (Settings ▸ History says whether to ask).
  // The result, or null if that question was cancelled (nothing saved)
  async saveTo(path, { auto = false, from = null } = {}) {
    let res = await rpc("save_document", store.doc, path, auto, from);
    if (res.ask) {
      const choice = await panels.copyHistoryQuestion(res.path);
      if (!choice) return null;
      res = await rpc("save_document", store.doc, path, auto, from, choice);
    }
    if ("document_id" in res) {
      const meta = store.doc.meta || (store.doc.meta = {});
      if (res.document_id) meta.document_id = res.document_id;
      else delete meta.document_id;
    }
    return res;
  },

  // A save that went over a file changed on disk since mosaic last read or wrote it (another
  // program, an AI agent): where that version was kept first, History on or off (save_document:
  // in History; a file that wasn't a figure any more, beside it)
  outsideNote(res) {
    if (!res?.outside) return "";
    if (res.outside_copy) return `; its file had been changed outside mosaic, and that version was kept beside it as ${res.outside_copy.split(/[\\/]/).pop()}`;
    return "; its file had been changed outside mosaic, and that version was kept first (File ▸ History…)";
  },
  // The figure as its file now is on disk (changed there by another program, an AI agent), in place
  // of what the editor has, as one undo step: Undo puts that back. Saved, then, as the file is
  async takeFileVersion(label = "Open the file's version") {
    if (!store.path) return false;
    const res = await rpc("open_document", store.path);
    upgradeDoc(res.doc);   // (as a document opened is)
    noteFollowers(res.doc);
    store.update(label, (doc) => {
      for (const k of Object.keys(doc)) delete doc[k];
      Object.assign(doc, finishEdits(res.doc));
    });
    store.setPage(store.pageIndex);
    store.markSaved(res.path);
    announce(`${label}: the figure is as ${res.path.split(/[\\/]/).pop()} now holds it. Undo puts back what you had`);
    return true;
  },

  // History (labapp's history.js: File ▸ History…, File ▸ Save Checkpoint…, Settings ▸ History).
  // The editor's side: its calls, a checkpoint put in the editor, a copy of one, Save Checkpoint
  // (on unless the person turned it off: the settings come whole, api._prefs)
  historyOn() { return this.prefs.history?.enabled !== false; },
  // A History-only command run while History is off: why it can't, and the way to Settings ▸ History
  async historyNeeded(title, why) {
    if (await panels.confirm(title, `${why} Turn it on in Settings ▸ History.`, "Open Settings ▸ History")) {
      panels.preferencesDialog("history");
    }
    return null;
  },
  async historyCall(action, payload = {}) {
    // (a figure never saved has no history yet: the panel's buttons say so rather than fail)
    if (payload && "doc" in payload && !payload.doc && action !== "list") throw new Error("Save the figure first: its history starts when it's saved.");
    let got;
    try {
      got = await rpc("history", action, payload);
    } catch (err) {
      throw new Error(plainError(err));
    }
    if (action === "set_settings") await this.refreshPrefs();   // (History on or off: the menus follow)
    return got;
  },
  // Before the History panel changes what's open: the figure as it is kept first (unsaved work
  // too, and History on or off, so a restore can always be undone: HistoryService.keep_current).
  // adopt: the id of the history brought in for a figure saved before History, which carries
  // none yet (history_adopted): the figure takes it now, so what it is now is kept in that
  // history first, and its next save goes on with it
  async historyBeforeChange(adopt = null) {
    if (adopt && !store.doc.meta?.document_id) store.doc.meta = { ...(store.doc.meta || {}), document_id: adopt };
    await rpc("history_unsaved", store.doc, store.path || null).catch(() => null);
    return true;
  },
  // A checkpoint (restored, or another draft's newest) in the editor, as one undo step, then
  // saved so the file is that checkpoint. AutoSave and the figure's id stay as they are; its
  // linked pictures stay as they were then until their files change again (history_load holds
  // them). After a restore, the status bar offers Undo Restore too (the panel may be closed)
  async historyLoad(entry) {
    const ident = store.doc.meta?.document_id, autosave = store.doc.meta?.autosave;
    const res = await rpc("history_load", ident, entry.id, store.path || null);
    upgradeDoc(res.doc);   // (as a document opened is: a checkpoint can be from before a change of form)
    noteFollowers(res.doc);
    const when = new Date(entry.t * 1000).toLocaleString(undefined, { dateStyle: "medium", timeStyle: "short" });
    const label = `Put back the checkpoint from ${when}`;
    store.update(label, (doc) => {
      for (const k of Object.keys(doc)) delete doc[k];
      Object.assign(doc, finishEdits(res.doc));
      doc.meta = { ...(doc.meta || {}) };
      if (ident) doc.meta.document_id = ident;
      else delete doc.meta.document_id;
      if (autosave === undefined) delete doc.meta.autosave;
      else doc.meta.autosave = autosave;
    });
    store.setPage(0);
    canvas.fit();
    if (store.path) await this.save();
    announce(`${label}${store.path ? ", and saved" : ""}. Undo puts the figure back as it was`);
    // (an Undo Restore is a restore too, of what that restore replaced: not offered to be undone again)
    // (Undo Combine is one too: this.restoreShown is the combine's id then, historyCombine)
    const undone = this.restoreShown && entry.replaced === this.restoreShown;
    this.restoreShown = entry.kind === "restore" && ident && !undone ? entry.id : null;
    this.historyStatusNotice(this.restoreShown ? restoreNotice(entry, ident) : null);
    // (undone from the status bar with the History panel open: its Undo Combine / Undo Restore goes too)
    if (undone && panels.historyView?.el?.isConnected) panels.historyView.clearRestored?.();
    this.renderDraft();
  },
  // History's Combine (combine.js's window, figurecombine.py's merge): another draft's checkpoint
  // ({doc, theirs, version}) or a copy ({doc, copy: its file}) brought into the figure. The figure
  // as it is is kept first (beforeChange); the window shows what comes in and what changed on both
  // sides, to choose; then the result goes in the editor as one undo step, is kept in History as a
  // combine (before the save, so the save keeps no second checkpoint) and saved. The panel (when
  // it's open) and the status bar then offer Undo Combine. The combine's entry, or null (cancelled)
  async historyCombine(spec, panel = null) {
    const ident = store.doc.meta?.document_id;
    if (!ident || !store.path) throw new Error("Save the figure first: its history starts when it's saved.");
    await this.historyBeforeChange();
    let got;
    try {
      got = await rpc("history_combine_start", spec, store.doc, store.path);
    } catch (err) {
      throw new Error(plainError(err));
    }
    const choices = await panels.combineDialog(got);
    if (!choices) { rpc("history_sides_close", got.token).catch(() => {}); return null; }
    let res;
    try {
      res = await rpc("history_combine_finish", got.token, choices, store.doc, store.path);
    } catch (err) {
      rpc("history_sides_close", got.token).catch(() => {});
      throw new Error(plainError(err));
    }
    upgradeDoc(res.doc);
    noteFollowers(res.doc);
    const autosave = store.doc.meta?.autosave, page = store.pageIndex;
    const label = got.theirs.copy ? `Combine with “${got.theirs.name}”` : `Combine with the draft “${got.theirs.name}”`;
    store.update(label, (doc) => {
      for (const k of Object.keys(doc)) delete doc[k];
      Object.assign(doc, finishEdits(res.doc));
      for (const p of doc.pages) { followTabs(p.items); followCallouts(p.items); }   // (each goes where what it's on or joins is now)
      doc.meta = { ...(doc.meta || {}), document_id: ident };
      if (autosave === undefined) delete doc.meta.autosave;
      else doc.meta.autosave = autosave;
    });
    store.setPage(Math.min(page, store.doc.pages.length - 1));
    let e;
    try {
      e = await rpc("history_combined", got.token, store.doc, store.path);
    } catch (err) {   // (History turned off meanwhile, say: nothing combined)
      store.undo();
      throw new Error(plainError(err));
    }
    await this.save();
    announce(`${label}, and saved. Undo Combine puts the figure back as it was`);
    this.restoreShown = e.id;
    this.historyStatusNotice(restoreNotice(e, ident));
    await panel?.combined(e);
    this.renderDraft();
    return e;
  },
  // File ▸ Combine with a Copy…: a copy of this figure (Save As, Open as Copy, or a Finder copy
  // saved since in mosaic) chosen, and its changes brought back in (historyCombine)
  async historyCombineCopy() {
    if (!this.historyOn()) return this.historyNeeded("Combine with a Copy", "Combining works from what History kept of both "
      + "figures, and History is off.");
    const ident = store.doc.meta?.document_id;
    if (!ident || !store.path) return panels.tell("Combine with a Copy", "Save the figure first: its history starts when it's saved.");
    const dir = dirOf(store.path);
    const path = this.info.native ? (await rpc("open_dialog", "document"))?.[0]
      : await panels.pathDialog("Combine with a copy: the copy's file", `${dir ? `${dir}/` : ""}`);
    if (!path) return null;
    try {
      return await this.historyCombine({ doc: ident, copy: path });
    } catch (err) {
      await panels.tell("Combine with a Copy", err.message);
      return null;
    }
  },
  // A History notice in the status bar (one at a time; null: none): a restore's or a combine's,
  // with Undo Restore, or History's own news: History now on by default (or kept off), once; how
  // far bringing in the earlier versions is; all history past the size set in Settings ▸ History.
  // News waits its turn behind what's showing and comes back after a restore's notice or the
  // import's, so none is lost; the import's progress shows at once
  historyStatusNotice(notice, timeout = 0) {
    const slot = panels.historySlot;
    if (!slot) return;
    const news = (n) => n && !["restored", "combined"].includes(n.kind);
    const shown = this.historyShown?.el.isConnected ? this.historyShown.notice : null;
    this.historyWaiting ||= [];
    if (news(notice) && notice.kind !== "import" && shown) {
      if (shown.kind !== notice.kind && !this.historyWaiting.some((n) => n.kind === notice.kind)) this.historyWaiting.push(notice);
      return;
    }
    if (news(shown) && shown.kind !== "import" && shown.kind !== notice?.kind) this.historyWaiting.unshift(shown);
    this.historyShown = null;
    slot.replaceChildren();
    if (!notice) return this.historyNext();
    const el = historyNotice(document, notice, {
      call: (action, payload) => this.historyCall(action, payload), load: (entry) => this.historyLoad(entry),
      beforeChange: () => this.historyBeforeChange(), message: (title, text) => panels.tell(title, text),
      openSettings: () => panels.preferencesDialog("history"), timeout });
    this.historyShown = { notice, el };
    slot.append(el);
    if (!this.historyWatch && typeof MutationObserver === "function") {   // (closed: the next one waiting)
      this.historyWatch = new MutationObserver(() => { if (!slot.childElementCount) this.historyNext(); });
      this.historyWatch.observe(slot, { childList: true });
    }
  },
  historyNext() {
    const next = this.historyWaiting?.shift();
    if (next && !panels.historySlot?.childElementCount) this.historyStatusNotice(next);
  },
  // History's notices not shown yet (the size notice): the service tells each window to ask
  async historyNotices() {
    const got = await rpc("history", "notices", {}).catch(() => []);
    for (const n of got || []) this.historyStatusNotice(n);
  },
  // The draft open, in the status bar, when it isn't the figure's first (History ▸ Drafts)
  async renderDraft() {
    const ident = store.doc?.meta?.document_id;
    const got = ident ? await rpc("history_draft", ident).catch(() => null) : null;
    if (store.doc?.meta?.document_id !== ident) return;   // (another figure meanwhile)
    panels.renderDraft(got);
  },
  // History's Open as Copy: asks where, writes the checkpoint there as a figure of its own (its
  // history starting with this one's, up to that checkpoint) and opens it. True when it did
  async historyOpenCopy(entry, ident = store.doc.meta?.document_id) {
    const d = new Date(entry.t * 1000), two = (n) => String(n).padStart(2, "0");
    const stamp = `${d.getFullYear()}-${two(d.getMonth() + 1)}-${two(d.getDate())} ${two(d.getHours())}.${two(d.getMinutes())}`;
    const suggested = `${stripDocExt(docName())} (${stamp})${docExtOf(store.path) || docExt()}`;
    const dir = dirOf(store.path);
    const path = this.info.native ? await rpc("save_dialog", suggested, dir)
      : await panels.pathDialog("Open as copy: save the copy as", `${dir ? `${dir}/` : ""}${suggested}`);
    if (!path) return false;
    let res;
    try {
      res = await rpc("history_open_copy", ident, entry.id, path);
    } catch (err) {
      throw new Error(plainError(err));
    }
    for (const dlg of document.querySelectorAll("dialog[open]")) dlg.close();
    await this.open(res.path, { reuse: false });
    announce(`Opened ${res.path.split(/[\\/]/).pop()}, a copy of the checkpoint from ${d.toLocaleString()}`);
    return true;
  },
  // File ▸ Save Checkpoint…: the figure as it is now kept in its History under a note (kept until
  // deleted). Unsaved changes are saved first, so the checkpoint is the file. History off: offers
  // to turn it on
  async saveCheckpoint() {
    if (!this.historyOn()) {
      const ok = await panels.confirm("Turn On History?", "Checkpoints are kept by History, which is off. Turn it on? "
        + "mosaic then keeps checkpoints of your figures on this computer: one each time you save, and one every 10 minutes "
        + "while you edit, and brings in the earlier versions it kept. Settings ▸ History has every option.", "Turn On History");
      if (!ok) return;
      await this.historyCall("set_settings", { changes: { enabled: true } });
    }
    const note = await panels.askText("Save Checkpoint", "A note for this checkpoint, such as what it was for. "
      + "A checkpoint with a note is kept until you delete it.", "", "Sent to the journal");
    if (note === null) return;
    // (saved first too when the file has no id yet, or is a copy of another figure made outside
    // mosaic: its own history starts with that save, and the checkpoint never goes in the other's)
    const placed = async () => ["same", "moved", "new"].includes(
      await rpc("history_status", store.doc.meta?.document_id || null, store.path || null).catch(() => "same"));
    if (!store.path || store.dirty || !(await placed())) {
      await this.save();
      if (!store.path || store.dirty || !(await placed())) return;
    }
    try {
      const e = await rpc("history_keep", store.doc, store.path, note);
      announce(e.note ? `Checkpoint “${e.note}” kept (File ▸ History…)` : "Checkpoint kept (File ▸ History…)");
      return e;
    } catch (err) {
      panels.reportDialog("Couldn't save the checkpoint", [plainError(err)]);
    }
    return null;
  },
  // File ▸ Export with History…: the figure saved, then a copy of its file that carries its whole
  // History (every draft and checkpoint name) written where the person says. Opening that copy
  // on another computer brings its History in (historyFromFile)
  async exportWithHistory() {
    if (!store.path || store.dirty) {
      await this.save();
      if (!store.path || store.dirty) return null;
    }
    const suggested = `${stripDocExt(docName())} with history${docExtOf(store.path) || docExt()}`;
    const dir = dirOf(store.path);
    const dest = this.info.native ? await rpc("save_dialog", suggested, dir)
      : await panels.pathDialog("Export with History: save the copy as", `${dir ? `${dir}/` : ""}${suggested}`);
    if (!dest) return null;
    announce("Exporting with History…");
    try {
      const got = await rpc("history_export", store.path, dest);
      announce(`Exported ${got.path.split(/[\\/]/).pop()} with its History (${Math.max(1, Math.round(got.bytes / 1048576))} MB)`);
      return got;
    } catch (err) {
      panels.reportDialog("Couldn't export with History", [plainError(err)]);
      return null;
    }
  },
  // File ▸ Restore from Backup…: a figure's History brought in from its backup on GitHub (the
  // signed-in account's figures listed, or a backup's address typed), then the figure kept where
  // the person says, with that History, and opened. History must be on (offered if it's off)
  async restoreFromBackup() {
    if (!this.historyOn()) {
      const ok = await panels.confirm("Turn On History?", "Backups are brought in by History, which is off. Turn it on? "
        + "Settings ▸ History has every option.", "Turn On History");
      if (!ok) return null;
      await this.historyCall("set_settings", { changes: { enabled: true } });
    }
    // (mosaic's GitHub sign-in for backups: Settings ▸ History's line)
    const account = await rpc("history_backup", "status", {}).catch(() => ({}));
    let list = [];
    if (account.signed_in) {
      announce("Looking for backups on GitHub…");
      list = await rpc("history_backups").catch((err) => { panels.tell("Restore from Backup", plainError(err)); return null; });
      if (list === null) return null;
    }
    const url = await panels.backupPicker(list);
    if (!url) return null;
    announce("Bringing in the backup…");
    let got;
    try {
      got = await rpc("history_restore_backup", url);
    } catch (err) {
      panels.reportDialog("Couldn't bring in the backup", [plainError(err)
        + (account.signed_in ? "" : " (A private backup needs mosaic to be signed in to GitHub: Settings ▸ History.)")]);
      return null;
    }
    if (!got.latest) return panels.tell("Restore from Backup", "Its History came in, but it holds no checkpoint to open.");
    const suggested = `${stripDocExt(got.name || "Figure")}${docExt()}`;
    const dir = dirOf(store.path);
    const path = this.info.native ? await rpc("save_dialog", suggested, dir)
      : await panels.pathDialog("Restore from Backup: keep the figure as", `${dir ? `${dir}/` : ""}${suggested}`);
    if (!path) {
      announce("Its History came in: open the figure's file, or Restore from Backup again to keep a copy of it");
      return got;
    }
    try {
      const res = await rpc("history_backup_open", got.doc, got.latest.id, path);
      await this.open(res.path, { reuse: true });
      announce(`Opened ${res.path.split(/[\\/]/).pop()}, with its History from the backup`);
      return res;
    } catch (err) {
      panels.reportDialog("Couldn't keep the figure", [plainError(err)]);
      return null;
    }
  },
  // A figure exported with its History, just opened: its History taken in (once: opening it again
  // changes nothing). With History off, an offer to turn it on first. Drafts that came in, and a
  // newer checkpoint than the file's (put in the editor and saved, as a restore is), are said
  async historyFromFile(path) {
    const take = () => rpc("history_import_file", path).catch((err) => {
      panels.reportDialog("Couldn't bring in the figure's History", [plainError(err)]);
      return null;
    });
    let got = await take();
    if (got?.status === "off") {
      const ok = await panels.confirm("Bring In Its History?", `${path.split(/[\\/]/).pop()} carries its History (it was exported with it). `
        + "History is off: turn it on to bring that History in? Settings ▸ History has every option.", "Turn On History");
      if (!ok) return null;
      await this.historyCall("set_settings", { changes: { enabled: true } });
      got = await take();
    }
    if (!got || got.status === "off" || store.path !== path) return got;
    const drafts = got.drafts?.length ? ` Its other ${got.drafts.length === 1 ? "draft" : "drafts"} came in as ${got.drafts.map((n) => `“${n}”`).join(", ")}.` : "";
    if (got.latest && store.doc?.meta?.document_id === got.doc) {
      await this.historyLoad(got.latest);
      panels.tell("History", `Its History came in, with a newer checkpoint than the file had: that's open now, and saved.${drafts} File ▸ History… lists it all.`);
    } else if (got.status !== "unchanged") {
      panels.tell("History", `${got.status === "new" ? "Its History came in" : "Its History came in, joined with what this computer had"}: File ▸ History… lists it.${drafts}`);
    }
    this.renderDraft();
    return got;
  },
  // Rename the document's file where it is: from the title bar on a Mac (double-click the name,
  // or Rename… in its right-click menu, mactitle.py), File > Rename… and command search. The
  // dialog stays open to show why a name can't be taken. Unsaved changes stay unsaved. A
  // document never saved is named and then saved straight away (the Save dialog, that name in it)
  async rename() {
    const named = store.path;
    const ext = docExtOf(named) || docExt();   // (an older document keeps its .mosaic or .figasm)
    let chosen = null;
    const ok = await panels.renameDialog(stripDocExt(docName()), ext, named ? dirOf(named) : null, async (name) => {
      if (!name) return "Type a name for the file.";
      if (!named) {
        if (/[\\/:]/.test(name) || name.startsWith(".")) return "A file name can't start with a full stop or contain / \\ or :.";
        chosen = stripDocExt(name);
        return null;
      }
      const res = await rpc("rename_document", named, name);
      if (res.error) return res.error;
      chosen = res.path;
      return null;
    });
    if (!ok) return;
    if (!named) {
      const dir = dirOf(store.suggested);
      store.suggested = `${dir ? `${dir}/` : ""}${chosen}${docExt()}`;
      await this.save(true);
      return;
    }
    if (chosen !== store.path) {
      store.path = chosen;
      store.emit("saved");   // (the title, the Pages panel's note and what closing asks follow; unsaved changes stay so)
    }
    announce(`Renamed to ${chosen.split(/[\\/]/).pop()}`);
  },
  // The name Export and the figure report offer: the document's file name without its extension (birch_figures_v4.mff gives
  // birch_figures_v4), else for a document never saved the name Save offers, else its title. (Was the title alone, which a
  // document copied from another keeps: v4 offered birch_figures_v2)
  exportStem() {
    const named = store.path || store.suggested;
    const stem = named ? stripDocExt(named.split(/[\\/]/).pop()) : (store.doc.meta?.title || "").replace(/[^\w.-]+/g, "_");
    return stem || "figure";   // (a file's own name as it is; only a title is made safe for one)
  },
  // Where Export writes: the path chosen without its extension, the files' own added to it. The save
  // panel offers the name with the first format's extension (a PNG export was offered name.pdf). Any
  // extension the name ends in goes, not only the formats': README.md came back once from the panel
  // (a file clicked in its list fills in its name) and every PNG was named README.md_01_….png
  async chooseExportBase(formats = ["pdf"]) {
    const title = this.exportStem();
    const ext = { pdf: "pdf", svg: "svg", png: "png", tiff: "tif", jpeg: "jpg", eps: "eps", pptx: "pptx" }[formats[0]] || "pdf";
    if (this.info.native) {
      const p = await rpc("save_dialog", `${title}.${ext}`, dirOf(store.path));
      return p ? this.exportBaseOf(p) : null;
    }
    const dir = dirOf(store.path) || "~/Desktop";
    const p = await panels.pathDialog("Export to (path without extension)", `${dir}/${title}`);
    return p ? this.exportBaseOf(p) : null;
  },
  // A chosen path without the extension its name ends in (letters only, up to four: fig.pdf, README.md;
  // not Fig.S1 or fig_v1.2), which the export's own replace
  exportBaseOf(path) {
    return path.replace(/([^\\/])\.[A-Za-z]{1,4}$/, "$1");
  },

  async chooseReportBase() {
    const title = `${this.exportStem()}_report`;
    const strip = (p) => p.replace(/\.(html?|md|csv|pdf)$/i, "");
    if (this.info.native) {
      const p = await rpc("save_dialog", `${title}.html`, dirOf(store.path));
      return p ? strip(p) : null;
    }
    const p = await panels.pathDialog("Write the report to (path without extension)", `${dirOf(store.path) || "~/Desktop"}/${title}`);
    return p ? strip(p) : null;
  },

  // Placing files ---------------------------------------------------------------------

  async insertPicture() {
    if (this.info.native) {
      const paths = await rpc("open_dialog", "figures");
      if (paths?.length) await this.placeFiles(paths, null, false);
    } else {
      const input = Object.assign(document.createElement("input"), { type: "file", multiple: true,
        accept: ".pdf,.svg,.png,.jpg,.jpeg,.tif,.tiff" });
      input.addEventListener("change", () => this.placeUploads([...input.files], null));
      input.click();
    }
  },
  async placeFiles(paths, pagePoint, embedOnly) {
    announce(`Placing ${paths.length} file${paths.length === 1 ? "" : "s"}…`);
    const results = await rpc("add_files", paths, !!embedOnly);
    this.placeResults(results, pagePoint, embedOnly ? "stored without a link" : "linked");
  },
  async placeUploads(files, pagePoint) {
    const results = [];
    for (const f of files) {
      const b64 = await new Promise((res) => {
        const r = new FileReader();
        r.onload = () => res(String(r.result).split(",")[1]);
        r.readAsDataURL(f);
      });
      try { results.push(await rpc("add_upload", f.name, b64)); } catch (err) { results.push({ error: `${f.name}: ${err.message}` }); }
    }
    this.placeResults(results, pagePoint, "stored in the document");
  },
  placeResults(results, pagePoint, how) {
    const ok = results.filter((r) => !r.error);
    const errors = results.filter((r) => r.error).map((r) => r.error);
    if (!ok.length) { if (errors.length) panels.reportDialog("Couldn't place", errors); return; }
    const page = store.page();
    let [x, y] = pagePoint || [page.width * 0.1, page.height * 0.1];
    // Made first, so the new pictures end up selected
    const items = ok.map((r) => {
      const [w, h] = r.asset.page_sizes ? r.asset.page_sizes[0] : r.asset.size_pt;
      const it = { id: uid("it"), type: "picture", name: r.asset.name, asset: r.asset_id, page_index: 0,
        frame: [x, y, w, h], crop: [0, 0, 0, 0], rot: 0, flip_h: false, flip_v: false, opacity: 1, source: "auto" };
      // A microscope image's own scale (ImageJ, OME-TIFF), for scale bars
      const cal = r.asset.variants[r.asset.primary]?.calibration, ppp = pxPerPt(r.asset);
      if (cal && ppp) it.scale = { per_pt: cal.per_px * ppp, unit: cal.unit, how: "file" };
      x += 12; y += 12;
      return it;
    });
    store.update(`Place ${ok.length === 1 ? ok[0].asset.name : `${ok.length} pictures`}`, (doc) => {
      for (const r of ok) doc.assets[r.asset_id] = r.asset;
      store.container(doc).push(...items);
    }, { select: items.map((i) => i.id) });
    const warnings = ok.flatMap((r) => r.warnings || []).concat(errors);
    const copies = ok.map((r) => Object.keys(r.asset.variants).map((k) => k.toUpperCase()).join("+"));
    announce(`Placed ${ok.length} at true size (${how}; ${copies.join(", ")})`);
    if (warnings.length) panels.reportDialog("Placed, with notes", warnings);
  },

  // PowerPoint slides and shapes -------------------------------------------------------------

  // A deck's slides to bring in: the slide picker when it has more than one (null if cancelled)
  async chooseSlides(key, how) {
    announce("Reading the slides…");
    let deck;
    try {
      deck = await rpc("deck_slides", key);
    } catch (err) {
      panels.reportDialog("Couldn't read the slides", [String(err.message || err)]);
      return null;
    }
    if (!deck.slides.length) {
      panels.reportDialog("No slides", [`“${deck.name}” has no slides.`]);
      return null;
    }
    if (deck.slides.length === 1) return [1];
    return panels.slidePicker(deck, how);
  },
  // A deck dropped on the window: its chosen slides as new pages where it was dropped in the
  // Pages list, else their objects onto the page where it was dropped (a blank page becoming the
  // first slide)
  async addDeck(path, t) {
    const where = t.list ? `as pages ${slideGap(t.pageAt)}`
      : store.page().items.length ? "onto this page" : "onto this blank page, which takes the slide size (more slides become pages after it)";
    const numbers = await this.chooseSlides(path, { verb: "Add", where });
    if (!numbers) return;
    const got = await rpc("deck_pages", path, numbers);
    this.addSlides(got, t.list ? { pageAt: t.pageAt } : { at: t.point }, "Add");
    if (got.report.length) panels.reportDialog(`Added from ${got.name}`, got.report);
  },
  // Slides into the figure (deck_pages; or pasted or dropped, the same shape): as new pages at a
  // place in the Pages list (to.pageAt), or their objects onto this page, at a point (to.at),
  // else where they were on the slide; several slides' objects 12 pt apart. A blank page becomes
  // the first slide instead (slidesOntoBlankPage). One undo step.
  addSlides(got, to, verb) {
    const n = got.pages.length, s = n === 1 ? "" : "s", done = verb === "Paste" ? "Pasted" : "Added";
    if (!n) return announce("No slides to add");
    if (to.pageAt === undefined && !store.page().items.length) return this.slidesOntoBlankPage(got, verb);
    if (to.pageAt !== undefined) {
      const pages = got.pages.map((p) => reidPage(p));
      store.update(`${verb} ${n} slide${s} as page${s}`, (doc) => {
        Object.assign(doc.assets, got.assets);
        doc.pages.splice(to.pageAt, 0, ...pages);
      });
      store.setPage(to.pageAt);
      canvas.fit();
      return announce(`${done} ${n} slide${s} as page${s} ${to.pageAt + 1}${n > 1 ? ` to ${to.pageAt + n}` : ""}`);
    }
    const items = [];
    got.pages.forEach((p, k) => {
      // What's on the slide (PowerPoint keeps things parked beside a slide too)
      const mine = copyItems(p.items.filter((it) => {
        const b = itemBBox(it);
        return b[2] > 0 && b[3] > 0 && b[0] < p.width && b[1] < p.height;
      }));
      const b = itemsBBox(mine);
      if (!b) return;
      const [dx, dy] = to.at ? [to.at[0] - b[0] + 12 * k, to.at[1] - b[1] + 12 * k] : [12 * k, 12 * k];
      if (dx || dy) for (const it of mine) shiftItem(it, clone(it), dx, dy);
      items.push(...mine);
    });
    if (!items.length) return announce(`Nothing to ${verb.toLowerCase()}: the slide${s} ${n === 1 ? "is" : "are"} empty`);
    store.update(`${verb} ${n === 1 ? "slide" : `${n} slides`} from PowerPoint`, (doc) => {
      Object.assign(doc.assets, got.assets);
      store.container(doc).push(...items);
    }, { select: items.map((i) => i.id) });
    announce(`${done} ${items.length} object${items.length === 1 ? "" : "s"} from ${n === 1 ? "a slide" : `${n} slides`}${pictureNote(got.report)}`);
  },
  // Slides onto a blank page (no objects; guides don't count): the page takes the first slide's
  // size and objects, where they were on the slide, keeping its name and guides; any other
  // slides become pages after it
  slidesOntoBlankPage(got, verb) {
    const [first, ...rest] = got.pages, n = got.pages.length, at = store.pageIndex;
    const items = copyItems(first.items), pages = rest.map((p) => reidPage(p));
    store.update(`${verb} ${n === 1 ? "slide" : `${n} slides`} from PowerPoint`, (doc) => {
      Object.assign(doc.assets, got.assets);
      const page = doc.pages[at];
      Object.assign(page, { width: first.width, height: first.height }, first.origin ? { origin: first.origin } : {});
      delete page.preset;
      page.items.push(...items);
      doc.pages.splice(at + 1, 0, ...pages);
    });
    canvas.fit();
    const size = pageSizeText(first), done = verb === "Paste" ? "Pasted" : "Added";
    const others = n === 2 ? `the second is page ${at + 2}` : `the rest are pages ${at + 2} to ${at + n}`;
    announce(n === 1 ? `${done} the slide as this page, ${size}${pictureNote(got.report)}`
      : `${done} ${n} slides: this page took the first, ${size}, and ${others}${pictureNote(got.report)}`);
  },
  // Shapes copied (or dragged) out of PowerPoint: where they were on the slide, else at a point
  addShapes(r, at, verb) {
    const items = copyItems(r.items), b = itemsBBox(items);
    if (!items.length) return announce("Nothing to add: PowerPoint's shapes had nothing mosaic can draw");
    if (at && b) for (const it of items) shiftItem(it, clone(it), at[0] - b[0], at[1] - b[1]);
    store.update(`${verb} from PowerPoint`, (doc) => {
      Object.assign(doc.assets, r.assets);
      store.container(doc).push(...items);
    }, { select: items.map((i) => i.id) });
    announce(`${verb === "Paste" ? "Pasted" : "Added"} ${items.length} object${items.length === 1 ? "" : "s"} from PowerPoint${pictureNote(r.report)}`);
  },
  // Slides or shapes from PowerPoint, pasted or dropped with their contents (_office_paste)
  fromPowerPoint(r, to, verb) {
    if (r.kind === "slides") this.addSlides(r, to, verb);
    else if (r.kind === "shapes") this.addShapes(r, to.at, verb);
    else return;
    const notes = r.report.filter((l) => l.includes("note:"));
    if (notes.length) panels.reportDialog(`${verb === "Paste" ? "Pasted" : "Added"} from PowerPoint, with notes`, r.report);
  },
  // Slides dragged out of PowerPoint: found in the decks it has open, as last saved, and brought
  // in from there (asking which deck when several have them)
  async dropPowerPointSlides(refs, t) {
    const what = refs.length === 1 ? "the slide" : `${refs.length} slides`;
    this.dropBusy(`Bringing in ${what} from PowerPoint…`);
    let found;
    try {
      ({ found } = await rpc("powerpoint_slides", refs, this.testDecks ?? null));
    } catch (err) {
      this.dropBusy(null);
      return panels.reportDialog("Couldn't bring in the slides", [String(err.message || err)]);
    }
    if (!found.length) {
      this.dropBusy(null);
      return panels.reportDialog("Those slides weren't found", [
        "mosaic reads slides dragged out of PowerPoint from their deck as it was last saved, and no deck PowerPoint "
        + "has open has them saved yet.",
        `Save the deck in PowerPoint and drag the slides again, or copy them (${MOD}C) and paste them here (${MOD}V).`]);
    }
    let pick = found[0];
    if (found.length > 1) {
      this.dropBusy(null);
      [pick] = (await panels.pickCards({
        title: "Which deck are the slides from?",
        hint: `${found.length} decks open in PowerPoint have slides like those. Choose the one you dragged from.`,
        label: "Decks", one: true, verb: () => "Add slides",
        cards: found.map((f) => ({ value: f, label: f.name, sub: `Slide ${f.numbers.join(", ")}`,
          thumb: () => rpc("deck_thumbnail", f.path, f.numbers[0]) })),
      })) || [];
      if (!pick) return;
      this.dropBusy(`Bringing in ${what} from ${pick.name}…`);
    }
    let got;
    try {
      got = await rpc("deck_pages", pick.path, pick.numbers);
    } catch (err) {
      return panels.reportDialog("Couldn't bring in the slides", [String(err.message || err)]);
    } finally {
      this.dropBusy(null);
    }
    this.addSlides(got, t.list ? { pageAt: t.pageAt } : { at: t.point }, "Add");
    panels.reportDialog(`Added from ${pick.name}`, [`From ${pick.name} as last saved in PowerPoint: anything changed `
      + "since then isn't included.", ...got.report]);
  },
  // While dropped slides are read (a big deck takes seconds the first time), the drop area stays
  // on the page, saying so (null: done)
  dropBusy(words) {
    document.body.classList.toggle("drop-busy", !!words);
    if (!words) return;
    const hint = document.querySelector(".drop-hint");
    if (hint) hint.textContent = words;
    announce(words);
  },
  // A deck dropped in the browser (no path to it, only its bytes)
  async addDeckUpload(file, t) {
    await this.addDeck(await rpc("deck_upload", file.name, await base64Of(file)), t);
  },
  // A mosaic document dropped on the window: its pages added to this figure
  async addFigure(path, t) {
    let got;
    try {
      got = await rpc("figure_pages", path);
    } catch (err) {
      return panels.reportDialog("Couldn't add the figure's pages", [`${path.split(/[\\/]/).pop()}: ${err.message || err}`]);
    }
    this.addFigurePages(got, t);
  },
  // One dropped in the browser (only its bytes)
  async addFigureUpload(file, t) {
    this.addFigurePages(await rpc("figure_upload", file.name, await base64Of(file)), t);
  },
  // Another figure's pages (figure_pages), with what they use from it (figurePages): where they
  // were dropped in the Pages list, else after this page; a blank page (no objects) takes the
  // first one's place, as for slides. One undo step
  addFigurePages(got, t) {
    const n = got.pages.length, s = n === 1 ? "" : "s";
    if (!n) return announce(`${got.name} has no pages`);
    const blank = !t.list && !store.page().items.length;
    const at = t.list ? t.pageAt : blank ? store.pageIndex : store.pageIndex + 1;
    store.update(`Add ${n} page${s} from ${got.name}`, (doc) => {
      const pages = figurePages(doc, got);
      noteFollowers({ pages });   // (as a document opened is)
      if (blank) {
        const page = doc.pages[at], first = pages.shift();
        const guides = (page.guides?.x?.length || page.guides?.y?.length) ? page.guides : first.guides;
        doc.pages[at] = { ...first, id: page.id, name: page.name, guides };
        doc.pages.splice(at + 1, 0, ...pages);
      } else doc.pages.splice(at, 0, ...pages);
    });
    store.selectPages(Array.from({ length: n }, (_, k) => at + k), at);
    canvas.fit();
    announce(blank ? `This page took ${got.name}'s first page${n > 1 ? `, and its others are pages ${at + 2} to ${at + n}` : ""}`
      : `Added ${n} page${s} from ${got.name} as page${s} ${at + 1}${n > 1 ? ` to ${at + n}` : ""}`);
  },
  // A page dragged out of this window's Pages list (panels.js) over another mosaic window: that
  // window shows where a copy would go (api.page_drag_over finds it under the pointer), one
  // request at a time with the latest; letting go there copies it in (api.page_drop). `at`: the
  // smoke test's [window, x, y] instead of the pointer, its windows being hidden
  pageAway(on, at = null) {
    const a = (this.away ||= { n: 0, sent: 0, busy: false, shown: false });
    a.on = on;
    a.at = at;
    a.n += 1;
    this.sendAway();
  },
  sendAway() {
    const a = this.away;
    if (a.busy || a.sent === a.n) return;
    if (!a.on && !a.shown) { a.sent = a.n; return; }
    const n = a.n, on = a.on;
    a.busy = true;
    rpc("page_drag_over", on, a.at).then((to) => { a.shown = on && !!to; }, () => {}).finally(() => {
      a.busy = false;
      a.sent = n;
      this.sendAway();
    });
  },
  // Pages (indices, or one index) dropped in another window: copies there, with what they use
  async copyPageAway(indices, at = null) {
    const list = Array.isArray(indices) ? indices : [indices];
    if (this.away) Object.assign(this.away, { on: false, shown: false, sent: this.away.n });   // (the drop takes the line away)
    const res = await rpc("page_drop", this.pagesPacket(list), at).catch(() => ({}));
    if (res?.to) announce(`Copied ${list.length === 1 ? store.doc.pages[list[0]].name : `${list.length} pages`} to ${res.to}`);
  },
  // Pages as another figure's (figure_pages' shape): for a drop in another window or the clipboard
  pagesPacket(indices) {
    const doc = store.doc;
    return { name: docName(), pages: indices.map((i) => clone(doc.pages[i])), assets: doc.assets, symbols: doc.symbols || [],
      swatches: doc.swatches || [], text_styles: doc.text_styles || [], object_styles: doc.object_styles || [] };
  },
  // Where a dragged thing would go, shown while it's over the window (null: it's gone). kind:
  // "files" (pictures), "deck" (a deck file), "slides" or "shapes" (out of PowerPoint): over the
  // Pages list, the page they'd go on, or for slides the gap they'd go in as pages
  showDropSpot(info) {
    const list = panels.pageList;
    list.querySelector(".slide-drop-line")?.remove();
    for (const li of list.querySelectorAll(".drop-target")) li.classList.remove("drop-target");
    const t = info && dropTarget(info.x, info.y);
    document.body.classList.toggle("dropping", !!t && !t.list);
    const hint = document.querySelector(".drop-hint");
    if (hint) {
      const slides = info?.kind === "deck" || info?.kind === "slides", blank = !store.page().items.length;
      hint.textContent = info?.kind === "figure" ? (blank ? "Drop to make this blank page the figure's first page"
        : "Drop to add the figure's pages after this page")
        : info?.kind === "page" ? (blank ? "Drop to make this blank page a copy of the page" : "Drop to add a copy of the page after this page")
        : slides && blank ? "Drop to make this blank page the slide, at its size"
          : slides ? "Drop to put the slides' objects on this page"
            : info?.kind === "shapes" ? "Drop to put the shapes on this page" : "Drop to place at true size";
    }
    if (!t?.list) return;
    if (info.kind === "files" || info.kind === "shapes") {
      list.querySelector(`li[data-index="${t.pageIndex ?? store.pageIndex}"]`)?.classList.add("drop-target");
      return;
    }
    const rows = list.querySelectorAll("li[data-index]"), row = rows[t.pageAt];
    const y = row ? row.offsetTop : rows.length ? rows[rows.length - 1].offsetTop + rows[rows.length - 1].offsetHeight : 0;
    list.append(h("div", { class: "slide-drop-line", style: { top: `${y}px` }, "aria-hidden": "true" }));
  },

  // Copy file name and Copy file path (the Picture section's Copy button, Option-click for the
  // path, and the right-click menu): the selected pictures' files, one per line, a file once. The
  // name is the one the Picture section shows; the path is its main copy's on disk (the file the
  // name is from: the PDF, SVG or PNG first placed), found as the link status finds it, so a
  // picture stored in the document only, or whose file isn't there, gives none
  async copyPictureFiles(path = false) {
    const pics = picturesIn(store.selected());
    if (!pics.length) return announce("Select a picture first");
    const assets = Object.fromEntries(pics.map((it) => [it.asset, store.doc.assets[it.asset]]).filter(([, a]) => a));
    const ids = Object.keys(assets);
    let lines = ids.map((id) => assets[id].name), left = [];
    if (path) {
      const found = await rpc("linked_paths", assets, store.path).catch(() => ({}));
      left = ids.filter((id) => !found[id]).map((id) => assets[id].name);
      lines = ids.filter((id) => found[id]).map((id) => found[id]);
      if (!lines.length) {
        const why = ids.some((id) => fileOf(assets[id])) ? "its linked file wasn't found" : "it's stored in this document only";
        return announce(ids.length === 1 ? `No path to copy for ${assets[ids[0]].name}: ${why}` : "No path to copy: none of them has a file on disk");
      }
    }
    if (!(await copyText(lines.join("\n")))) return announce(`Couldn't copy the file ${path ? "path" : "name"}`);
    const what = path ? (lines.length === 1 ? "the file path" : `${lines.length} file paths`) : (lines.length === 1 ? "the file name" : `${lines.length} file names`);
    announce(`Copied ${what} ${lines.length === 1 ? lines[0] : ""}`.trim()
      + (left.length ? `; no file on disk for ${left.join(", ")}` : ""));
  },
  async replacePicture(paths) {
    const it = store.selected()[0];
    if (!it || it.type !== "picture") return;
    if (!paths) {
      if (this.info.native) paths = await rpc("open_dialog", "figures");
      else return announce("Drop the new file onto the picture while holding Shift to replace it");
    }
    if (!paths?.length) return;
    const [r] = await rpc("add_files", [paths[0]], false);
    if (r.error) return panels.reportDialog("Couldn't replace", [r.error]);
    const old = store.doc.assets[it.asset];
    let reset = false;
    store.update("Replace picture", (doc) => {
      doc.assets[r.asset_id] = r.asset;
      const o = findDeep(doc.pages[store.pageIndex].items, it.id);
      const was = sourceSize(old, o.page_index), now = sourceSize(r.asset, o.page_index);
      // A file of another size: 100% of it, uncropped, its old crop and scale kept to restore
      // (reloadreset.js); one of the same size: at the same scale, uncropped, as before
      if (Math.abs(was[0] - now[0]) > 1e-3 || Math.abs(was[1] - now[1]) > 1e-3) reset = takeNewFile(o, was, now);
      else {
        const scale = o.frame[2] / (old.size_pt[0] * (1 - o.crop[0] - o.crop[2]));
        delete o.before_reload;
        o.crop = [0, 0, 0, 0];
        o.frame = [o.frame[0], o.frame[1], r.asset.size_pt[0] * scale, r.asset.size_pt[1] * scale];
      }
      o.asset = r.asset_id;
      o.name = r.asset.name;
    });
    announce(`Replaced with ${r.asset.name}` + (reset ? `, at 100% of its size${RESET_NOTE}` : ""));
  },
  // Restore previous adjustments (the size fields, inspector.js): the crop, scale and crop shape a
  // picture had before its file came back at another size, put back for the new file (reloadreset.js)
  restoreAdjustments(id = store.selected()[0]?.id) {
    const it = id && store.item(id);
    if (!previousAdjustments(it)) return announce("Nothing to restore: the picture's size or crop has changed since its file did");
    const size = sourceSize(store.doc.assets[it.asset], it.page_index);
    store.update("Restore previous adjustments", (doc) => {
      restoreAdjustments(findDeep(doc.pages[store.pageIndex].items, id), size);
    });
    announce("Restored its crop and scale from before its file changed size");
  },

  // Linked files that change on disk refresh in place, as takeUpdates says (not while
  // dragging; the next look takes it). An update that was undone stays undone until the file
  // is saved again (declined: asset id -> that version's copies)
  declined: {},
  async refreshLinks() {
    if (!store.doc || document.hidden || store._live) return;
    const linked = {};
    for (const [id, a] of Object.entries(store.doc.assets)) if (a.auto_update) linked[id] = a;
    if (!Object.keys(linked).length) return;
    const { changed } = await rpc("refresh_assets", linked, store.path);
    if (store._live) return;
    const ids = Object.keys(changed).filter((id) => {
      if (this.declined[id] && fileVersion(changed[id]).every((sha) => this.declined[id].has(sha))) return false;
      delete this.declined[id];
      return !!store.doc.assets[id];
    });
    if (!ids.length) return;
    const took = await this.takeUpdates(changed, ids);
    if (took === null) return;
    announce(`Updated ${ids.map((id) => changed[id].name).join(", ")} from ${ids.length === 1 ? "its file" : "their files"}`
      + this.resetNote(took.reset) + this.droppedNote(took.dropped));
  },
  // Pictures' files read again, as one undo step: each picture keeps its place; one whose file
  // came back at another size goes to 100% of it, uncropped, with its old crop and scale kept to
  // restore (reloadreset.js), and one at the same size keeps its crop and scale. Texts lifted out
  // of these plots in dangerous mode are lifted out of the new files too; those no longer there
  // are dropped (liftedtext.js). {dropped: the dropped edits, reset: the pictures reset}, or null
  // if a drag began meanwhile
  async takeUpdates(changed, ids) {
    const lost = {};
    for (const id of ids) Object.assign(lost, await lostAfterUpdate(store.doc, id, changed[id]));
    if (store._live) return null;
    let dropped = [], reset = 0;
    store.update(UPDATE_FROM_FILE, (doc) => {
      dropped = dropLost(doc, lost);
      for (const id of ids) {
        const old = doc.assets[id], neu = changed[id];
        if (!old) continue;
        const walk = (items) => items.forEach((it) => {
          if (it.type === "group") walk(it.items);
          if (it.type !== "picture" || it.asset !== id) return;
          if (takeNewFile(it, sourceSize(old, it.page_index), sourceSize(neu, it.page_index))) reset += 1;
        });
        doc.pages.forEach((p) => walk(p.items));
        doc.assets[id] = neu;
      }
    });
    return { dropped, reset };
  },
  resetNote(n) {
    if (!n) return "";
    return `; ${n === 1 ? "a picture whose file changed size is" : `${n} pictures whose files changed size are`} at 100% of the new `
      + `size${RESET_NOTE}`;
  },
  droppedNote(dropped) {
    const one = dropped.length === 1;
    return dropped.length ? `; ${dropped.length} edited text${one ? " isn't" : "s aren't"} in the new file, so `
      + `${one ? "its edit was" : "their edits were"} dropped (Check lists ${one ? "it" : "them"})` : "";
  },
  // Refresh All Pictures (⌘⇧R): every linked picture on every page read again from its files now,
  // whatever their dates say, an update undone before included, and copies (PDF, SVG, PNG) saved
  // beside a file since it was placed taken in
  async refreshAll() {
    if (!store.doc) return;
    const linked = {};
    for (const [id, a] of Object.entries(store.doc.assets)) if (Object.values(a.variants).some((v) => v.src)) linked[id] = a;
    if (!Object.keys(linked).length) return announce("No linked pictures to refresh: every picture is stored in the document only");
    announce("Refreshing pictures from their files…");
    // A bar over the page, after a moment, with Stop (then no picture changes)
    const job = panels.newJob();
    let note = null, last = null;
    const showing = setTimeout(() => {
      note = panels.progressNote("Refreshing pictures…", () => rpc("cancel_job", job).catch(() => {}));
      if (last) note.set(...last);
    }, 300);
    let got;
    try {
      got = await panels.track(job, rpc("refresh_assets", linked, store.path, true, job), (st, ms) => { last = [st, ms]; note?.set(st, ms); });
    } finally {
      clearTimeout(showing);
      note?.remove();
    }
    if (got.cancelled) return announce("Refresh stopped: no pictures were changed");
    const { changed, added, missing } = got;
    const ids = Object.keys(changed).filter((id) => store.doc.assets[id]);
    for (const id of Object.keys(linked)) delete this.declined[id];
    const took = ids.length ? await this.takeUpdates(changed, ids) : { dropped: [], reset: 0 };
    if (took === null) return announce("Not refreshed: something was being dragged");
    const name = (id) => linked[id]?.name || id;
    const copies = Object.entries(added || {}).flatMap(([id, kinds]) => kinds.map((k) => `${k.toUpperCase()} of ${name(id)}`));
    const n = Object.keys(linked).length;
    announce(`Refreshed ${n} linked picture${n === 1 ? "" : "s"}: `
      + (ids.length ? `${ids.map(name).join(", ")} updated` : "all up to date")
      + (copies.length ? `; new copies found: ${copies.join(", ")}` : "")
      + (missing?.length ? `; file not found for ${missing.map(name).join(", ")} (using the stored copy)` : "")
      + this.resetNote(took.reset) + this.droppedNote(took.dropped));
  },
  // Undo and redo. Undoing an update from a linked file keeps the version before it until the
  // file is saved again (refreshLinks); redoing it takes the update back. That undo asks first,
  // naming the pictures, since it rolls them back to versions their files no longer have (easy
  // to do by mistake in a run of ⌘Z); Cancel, where focus starts, keeps the update
  async undo() {
    const step = store.history.at(-1);
    if (step?.label === UPDATE_FROM_FILE) {
      const older = JSON.parse(step.snap).doc.assets;
      const names = Object.entries(store.doc.assets)
        .filter(([id, a]) => older[id] && fileVersion(older[id]).join() !== fileVersion(a).join()).map(([, a]) => a.name);
      const one = names.length === 1;
      if (names.length && !(await panels.confirm(`Roll back ${one ? "a picture" : `${names.length} pictures`} to before ${one ? "its file" : "their files"} changed?`,
        `This undo puts ${names.join(", ")} back to the version before ${one ? "its file was" : "their files were"} saved again. `
        + `${one ? "The file stays" : "The files stay"} as ${one ? "it is" : "they are"}: Redo, or saving ${one ? "it" : "them"} again, `
        + "brings the newer version back.", "Roll back"))) {
        announce(`Kept the update from ${one ? "its file" : "their files"}`);
        return;
      }
      if (store.history.at(-1) !== step) return announce("The figure changed meanwhile, so nothing was undone");
    }
    const before = store.doc.assets, label = store.undo();
    if (label === UPDATE_FROM_FILE) {
      for (const [id, a] of Object.entries(before)) {
        const now = store.doc.assets[id];
        if (now && fileVersion(now).join() !== fileVersion(a).join()) this.declined[id] = new Set(fileVersion(a));
      }
    }
    announce(label ? `Undid ${label}` : "Nothing to undo");
  },
  redo() {
    const label = store.redo();
    for (const id of Object.keys(this.declined)) {
      const a = store.doc.assets[id];
      if (!a || fileVersion(a).every((sha) => this.declined[id].has(sha))) delete this.declined[id];
    }
    announce(label ? `Redid ${label}` : "Nothing to redo");
  },

  // Arranging -----------------------------------------------------------------------

  nudge(dx, dy, resize = false) {
    const tab = canvas.pickedTab();
    if (tab && !tab.g.locked) return resize ? announce("A title tab is as big as its words. Drag its handles for more room round them") : canvas.nudgeTab(tab, dx, dy);
    let sel = store.selected().filter((it) => !it.locked);
    if (!sel.length) return;
    if (!resize) sel = withRegionLines(sel);   // an area fill moves with its lines and shapes
    else sel = sel.filter((it) => it.geom !== "region");
    store.update(resize ? "Resize" : "Move", (doc) => {
      if (!resize) detachMoved(sel.map((x) => findDeep(doc.pages[store.pageIndex].items, x.id)));
      for (const s of sel) {
        const g = findDeep(doc.pages[store.pageIndex].items, s.id), it = (resize && tabBase(g)) || g;
        if (resize && it.frame) {
          it.frame[2] = Math.max(it.frame[2] + dx, 0.5);
          it.frame[3] = Math.max(it.frame[3] + dy, 0.5);
        } else if (!resize) shiftItem(it, clone(it), dx, dy);
      }
    });
    if (!resize) this.noteTransform({ kind: "move", dx, dy });
    if (sel.length === 1) announce(describeItem(store.selected()[0], store.doc));
  },
  // ⌘ (Ctrl) with the arrow keys, no title tab in hand: the words of the shapes and text boxes selected moved in them (their
  // text.shift, wordplace.js), dx and dy in points as seen on the page, as a tab's are (tabtool.nudgeTabWords): on one turned,
  // along its words the way the arrow points. The rest selected (pictures, lines, empty shapes, groups) stay where they are.
  // False when nothing selected has words: the keys then move the selection as the plain arrows do
  nudgeWords(dx, dy) {
    const all = store.selected().filter(wordsInIt);
    if (!all.length) return false;
    const sel = all.filter((it) => !it.locked);
    if (!sel.length) { announce(all.length === 1 ? "It’s locked" : "They’re locked"); return true; }
    store.update("Move words", (doc) => {
      for (const s of sel) {
        const it = findDeep(doc.pages[store.pageIndex].items, s.id), [x, y] = shiftOf(it.text);
        // (its words turned as drawn: with it, and half round more flipped upside down, as the engine draws them, resolve._shape)
        const [a, b] = asRead((it.rot || 0) + (it.flip_v ? 180 : 0), dx, dy);
        setShift(it.text, [x + a, y + b]);
      }
    });
    announce(sel.length === 1 ? `Words ${shiftWords(shiftOf(store.item(sel[0].id).text))}` : `Moved the words in ${sel.length} objects`);
    return true;
  },
  // Swatches (swatches.js): the figure's named colours, and palettes kept in your library -------

  addSwatch(color, name = null) {
    const id = uid("sw");
    store.update("Add swatch", (doc) => { doc.swatches = [...(doc.swatches || []), { id, name: name || color.toUpperCase(), color }]; });
    announce(`Added the swatch ${name || color.toUpperCase()}`);
    return id;
  },
  addPalette(colours, title) {
    store.update(`Add ${title} swatches`, (doc) => {
      doc.swatches = doc.swatches || [];
      for (const [name, color] of colours) {
        if (!doc.swatches.some((s) => s.name === name && s.color === color)) doc.swatches.push({ id: uid("sw"), name, color });
      }
    });
    announce(`Added the ${title} swatches`);
  },
  // Every colour linked to the swatch changes with it, in one step
  setSwatchColour(id, color) {
    store.update("Swatch colour", (doc) => {
      const sw = swatchById(doc, id);
      if (!sw) return;
      sw.color = color;
      for (const c of colourHolders(doc)) if (c.swatch === id) c.color = color;
    });
  },
  renameSwatch(id, name) {
    store.update("Rename swatch", (doc) => { const sw = swatchById(doc, id); if (sw) sw.name = name; });
  },
  // Objects keep the colour; only the link goes
  deleteSwatch(id) {
    store.update("Delete swatch", (doc) => {
      doc.swatches = (doc.swatches || []).filter((s) => s.id !== id);
      for (const c of colourHolders(doc)) if (c.swatch === id) delete c.swatch;
    });
  },
  // The colours the figure uses, as swatches, each linked to the objects that use it
  addUsedColours() {
    let added = 0;
    store.update("Swatches from the figure", (doc) => {
      doc.swatches = doc.swatches || [];
      const free = colourHolders(doc).filter((c) => c.color && !c.swatch);
      for (const color of new Set(free.map((c) => c.color.toLowerCase()))) {
        let sw = doc.swatches.find((x) => x.color.toLowerCase() === color);
        if (!sw) { sw = { id: uid("sw"), name: color.toUpperCase(), color }; doc.swatches.push(sw); added++; }
        for (const c of free) if (c.color.toLowerCase() === color) c.swatch = sw.id;
      }
    });
    announce(`Added ${added} swatch${added === 1 ? "" : "es"} from the figure's colours`);
  },
  async savePalette(name) {
    const colours = (store.doc.swatches || []).map((s) => [s.name, s.color]);
    await this.savePrefs({ swatch_library: [...(this.prefs.swatch_library || []).filter((p) => p.name !== name), { name, colours }] });
    announce(`Saved ${name} to your library`);
  },
  async deletePalette(name) {
    await this.savePrefs({ swatch_library: (this.prefs.swatch_library || []).filter((p) => p.name !== name) });
  },
  // Object styles (objectstyles.js): named looks for lines and shapes; objects using one follow
  // it, except where changed, in the aspects it sets (ticked when it's made: all at first), the
  // rest staying their own
  async newObjectStyle() {
    const it = store.selected().find((x) => x.type === "line" || x.type === "shape");
    if (!it) return announce("Select a line or shape to make a style from");
    const look = lookOf(it);
    const got = await panels.objectStyleDialog({ title: "New object style", look });
    if (!got) return;
    const { name } = got;
    const style = setAspects({ id: uid("os"), name, ...look }, got.aspects);
    store.update("New object style", (doc) => {
      doc.object_styles = [...(doc.object_styles || []), style];
      for (const id of store.selection) {
        const t = findDeep(doc.pages[store.pageIndex].items, id);
        if (t) applyObjectStyle(t, style);
      }
    });
    announce(`Made the object style ${name}`);
  },
  useObjectStyle(id) {
    const style = (store.doc.object_styles || []).find((x) => x.id === id);
    store.update(style ? "Object style" : "No object style", (doc) => {
      for (const sid of store.selection) {
        const t = findDeep(doc.pages[store.pageIndex].items, sid);
        if (!t) continue;
        if (style) applyObjectStyle(t, style);
        else (function clear(x) { delete x.object_style; if (x.type === "group") x.items.forEach(clear); })(t);
      }
    });
  },
  // The style takes this object's look, in what it sets; objects using it follow, keeping their
  // own changes
  redefineObjectStyle(id, item) {
    store.update("Update object style", (doc) => {
      const st = (doc.object_styles || []).find((x) => x.id === id);
      if (!st) return;
      const old = clone(st);
      takeLook(st, item);
      restyleObjects(doc, old, st);
    });
    announce("Updated the style, and the objects using it");
  },
  // A style's name and what it sets, changed in one step: objects using it take the aspects ticked
  // now that weren't; those unticked stay as the objects have them
  async editObjectStyle(id) {
    const st = (store.doc.object_styles || []).find((x) => x.id === id);
    if (!st) return;
    const got = await panels.objectStyleDialog({ title: "Edit object style", name: st.name, look: st,
      aspects: tickedAspects(st).map((a) => a.key), edit: true });
    if (got) this.setObjectStyleAspects(id, got.aspects, got.name);
  },
  setObjectStyleAspects(id, aspects, name = null) {
    store.update("Edit object style", (doc) => {
      const style = (doc.object_styles || []).find((x) => x.id === id);
      if (!style) return;
      if (name) style.name = name;
      const before = new Set(tickedAspects(style).map((a) => a.key));
      setAspects(style, aspects);
      const added = tickedAspects(style).map((a) => a.key).filter((k) => !before.has(k));
      if (added.length) for (const it of styledObjects(doc)) if (it.object_style === id) applyAspects(it, style, added);
    });
  },
  clearObjectChanges() {
    store.update("Clear changes", (doc) => {
      for (const sid of store.selection) {
        const t = findDeep(doc.pages[store.pageIndex].items, sid);
        const st = t?.object_style && (doc.object_styles || []).find((x) => x.id === t.object_style);
        if (st) applyObjectStyle(t, st);
      }
    });
  },
  renameObjectStyle(id, name) {
    store.update("Rename object style", (doc) => { const st = (doc.object_styles || []).find((x) => x.id === id); if (st) st.name = name; });
  },
  // The objects keep their look; only the link goes
  deleteObjectStyle(id) {
    store.update("Delete object style", (doc) => {
      doc.object_styles = (doc.object_styles || []).filter((x) => x.id !== id);
      const walk = (items) => items.forEach((it) => {
        if (it.type === "group") walk(it.items);
        if (it.object_style === id) delete it.object_style;
      });
      for (const pg of [...doc.pages, ...(doc.symbols || [])]) walk(pg.items);
    });
  },
  // Text styles (textstyles.js): named formats; text using one follows it, except where changed

  async newTextStyle() {
    const it = store.selected().find((x) => x.text?.paragraphs?.length);
    if (!it) { announce("Select some text to make a style from"); return; }
    const name = await panels.promptDialog("New text style", "Style name", "", "For example: Panel label, Axis note");
    if (!name) return;
    const style = { id: uid("ts"), name, ...formatOf(it) };
    store.update("New text style", (doc) => {
      doc.text_styles = [...(doc.text_styles || []), style];
      for (const id of store.selection) {
        const t = findDeep(doc.pages[store.pageIndex].items, id);
        if (t?.text) applyTextStyle(t, style);
      }
    });
    announce(`Made the text style ${name}`);
  },
  applyTextStyle(id) {
    const style = (store.doc.text_styles || []).find((x) => x.id === id);
    store.update(style ? "Text style" : "No text style", (doc) => {
      for (const sid of store.selection) {
        const t = findDeep(doc.pages[store.pageIndex].items, sid);
        if (!t?.text) continue;
        if (style) applyTextStyle(t, style);
        else for (const p of t.text.paragraphs) delete p.style;
      }
    });
  },
  // The style takes this text's format; text using it follows, keeping its own changes
  redefineTextStyle(id, item) {
    store.update("Update text style", (doc) => {
      const st = (doc.text_styles || []).find((x) => x.id === id);
      if (!st) return;
      const old = clone(st), f = formatOf(item);
      for (const k of [...RUN_FORMAT, ...PARA_FORMAT]) setFormat(st, k, f[k]);
      restyle(doc, old, st);
    });
    announce("Updated the style, and the text using it");
  },
  // Back to the style, everywhere in the selected text
  clearTextChanges() {
    store.update("Clear text changes", (doc) => {
      for (const sid of store.selection) {
        const t = findDeep(doc.pages[store.pageIndex].items, sid);
        for (const p of t?.text?.paragraphs || []) {
          const st = p.style && (doc.text_styles || []).find((x) => x.id === p.style);
          if (st) applyToParagraph(p, st);
        }
      }
    });
  },
  renameTextStyle(id, name) {
    store.update("Rename text style", (doc) => { const st = (doc.text_styles || []).find((x) => x.id === id); if (st) st.name = name; });
  },
  // The text keeps its format; only the link goes
  deleteTextStyle(id) {
    store.update("Delete text style", (doc) => {
      doc.text_styles = (doc.text_styles || []).filter((x) => x.id !== id);
      for (const pg of [...doc.pages, ...(doc.symbols || [])]) {
        const walk = (items) => items.forEach((it) => {
          if (it.type === "group") walk(it.items);
          for (const p of it.text?.paragraphs || []) if (p.style === id) delete p.style;
        });
        walk(pg.items);
      }
      for (const bar of labelItems(doc)) if (bar.text_style === id) delete bar.text_style;
    });
  },
  // Fonts: every run (and text style) in that font, on every page, in another (the Fonts dialog)
  replaceFont(from, to) {
    let n = 0;
    const walk = (items) => {
      for (const it of items) {
        if (it.type === "group") walk(it.items);
        for (const p of it.text?.paragraphs || []) for (const r of p.runs || []) if (r.font === from) { r.font = to; n++; }
        if ((it.type === "scalebar" || (it.type === "bracket" && it.label)) && (it.font || "Helvetica") === from) { it.font = to; n++; }
      }
    };
    store.update("Replace font", (doc) => {
      doc.pages.forEach((pg) => walk(pg.items));
      for (const sym of doc.symbols || []) walk(sym.items);
      for (const st of doc.text_styles || []) if (st.font === from) st.font = to;
    });
    announce(`Replaced ${from} with ${to}${n ? "" : " (nothing used it)"}`);
  },
  // Clipping masks, as in Illustrator: the top selected shape clips the others, kept together as
  // a group whose last part is that shape (drawn only as the clip); Release separates them again
  makeClipMask() {
    const ids = new Set(store.selection);
    const sel = store.scopeItems().filter((it) => ids.has(it.id));
    if (sel.length < 2) { announce("Select the objects and, on top of them, the shape to clip them with"); return; }
    const top = sel[sel.length - 1];
    if (top.type !== "shape" || top.geom === "region") { announce("The top object has to be a shape: it's the one that clips"); return; }
    const g = { id: uid("it"), type: "group", name: "", clip: true, items: [] };
    store.update("Make clipping mask", (doc) => {
      const items = store.container(doc);
      const at = Math.max(...items.map((it, i) => (ids.has(it.id) ? i : -1)));
      g.items = items.filter((it) => ids.has(it.id));
      const rest = items.filter((it) => !ids.has(it.id) || it === items[at]);
      rest.splice(rest.indexOf(items[at]), 1, g);
      items.splice(0, items.length, ...rest);
    }, { select: [g.id] });
    announce(`${itemLabel(top, store.doc)} now clips ${sel.length - 1} object${sel.length === 2 ? "" : "s"}. Double-click it to move them within it`);
  },
  releaseClipMask() {
    const masks = store.selected().filter((it) => it.type === "group" && it.clip);
    if (!masks.length) { announce("Select a clipping mask to release"); return; }
    const kids = [];
    store.update("Release clipping mask", (doc) => {
      const items = store.container(doc);
      for (const m of masks) {
        const i = items.findIndex((it) => it.id === m.id);
        kids.push(...items[i].items.map((c) => c.id));
        items.splice(i, 1, ...items[i].items);
      }
    }, { select: kids });
    announce("Released: the shape and what it clipped are separate again");
  },
  // Scale bars (scalebar.js) ---------------------------------------------------------------

  // A picture's scale: the real length of one point of its source (a raster's pixel size, typed,
  // converts to it); scale bars on it follow
  setPictureScale(id, perPt, unit, how) {
    store.update("Picture scale", (doc) => {
      const p = findDeep(doc.pages[store.pageIndex].items, id);
      if (!p) return;
      if (perPt > 0) p.scale = { per_pt: perPt, unit, how };
      else delete p.scale;
    });
    const pic = store.item(id);
    if (pic?.scale) announce(`Scale: ${scaleText(pic, store.doc.assets[pic.asset])}`);
  },
  // The figure's p-values as each page's journal writes them ("") or p or P throughout; quick-set
  // bracket labels still as set follow, on every page (brackets.followPValues)
  setPLetter(v) {
    let n = 0;
    store.update("p-values", (doc) => {
      doc.meta = doc.meta || {};
      if (v === "p" || v === "P") doc.meta.p_letter = v;
      else delete doc.meta.p_letter;
      for (const pg of doc.pages) n += followPValues(pg.items, pStyle(pg, this.info, doc));
    });
    announce(`p-values ${v ? `as ${v}` : "as each page's journal writes them"}${n ? `; ${n} bracket label${n === 1 ? "" : "s"} changed` : ""}`);
  },
  // Start over: no scale, and no measured line kept. Its scale bars stay where they are, at the
  // length they were, until it has a scale again
  removePictureScale(id) {
    store.update("Remove scale", (doc) => {
      const p = findDeep(doc.pages[store.pageIndex].items, id);
      if (p) { delete p.scale; delete p.measured; }
    });
    announce("Removed the picture's scale: type a pixel's size or measure a known length to give it one again");
  },
  // A bar a round length long, just inside the picture's bottom right corner, white on a
  // photograph or micrograph and black on a plot; along its bottom edge, a turned or flipped
  // picture's own (scalebar.barPlace)
  addScaleBar(picId = store.selected().find((it) => it.type === "picture")?.id) {
    const pic = picId && store.item(picId), asset = pic && store.doc.assets[pic.asset];
    if (!pic) { announce("Select a picture to add a scale bar to"); return; }
    if (!pic.scale?.per_pt) { announce("Give the picture a scale first, in its Picture tab: type a pixel's size or measure a known length"); return; }
    const unit = pic.scale.unit, length = niceLength(pic, asset, unit);
    const inset = Math.min(pic.frame[2], pic.frame[3]) * 0.05;
    const bar = { ...this.newBar(pic, asset, length, unit), anchor: { corner: "br", dx: -inset, dy: -inset, turn: 0 }, frame: [0, 0, 1, 1] };
    const placed = barPlace(bar, pic, asset);
    Object.assign(bar, { frame: placed.frame, label: placed.label }, placed.rot ? { rot: placed.rot } : {});
    this.putScaleBar(bar, pic);
  },
  // A new bar's own settings: white on a photograph or micrograph, black on a plot
  newBar(pic, asset, length, unit) {
    return { id: uid("it"), type: "scalebar", picture: pic.id, length, unit, thickness: 2, size: 6, label: "above", bold: false,
      color: pxPerPt(asset) ? "#ffffff" : "#000000" };
  },
  putScaleBar(bar, pic) {
    store.update("Add scale bar", (doc) => {
      const items = store.container(doc), at = items.findIndex((it) => it.id === pic.id);
      items.splice(at < 0 ? items.length : at + 1, 0, bar);   // just above its picture
    }, { select: [bar.id] });
    announce(`Added a ${bar.length} ${bar.unit} scale bar to ${itemLabel(pic, store.doc)}`);
  },
  // The Scale bar tool (2026-11-19): on the picture selected (or the selected bar's picture), or
  // on the picture clicked next (canvas.startScaleBar)
  scaleBarTool(picId = null) {
    const sel = store.selected(), bar = sel.find((it) => it.type === "scalebar");
    const g = sel.length === 1 && isCallout(sel[0]) ? sel[0] : null, copy = !picId && g && partOf(g, "copy");
    if (copy) store.enterGroup(g.id);   // (a callout's enlarged copy: the bar goes in the callout with it)
    const pic = (picId && store.item(picId)) || copy || sel.find((it) => it.type === "picture") || (bar && store.item(bar.picture));
    canvas.startScaleBar(pic?.type === "picture" ? pic.id : null);
  },
  // A bar drawn from a to b on a picture (canvas.onScaleBar): with a scale, a bar as drawn (round
  // or exact, level, upright or free: scalebar.barPreview); without one, the line drawn measures
  // the picture first (its real length typed, as Measure does) and the bar is that long. A click
  // (b at a) puts a round-length bar there, level and centred
  async drawnScaleBar(picId, a, b, mods = {}) {
    let pic = store.item(picId), asset = pic && store.doc.assets[pic.asset];
    if (!pic || !asset) return;
    const click = a[0] === b[0] && a[1] === b[1];
    if (!pic.scale?.per_pt) {
      if (click) {
        announce(`${itemLabel(pic, store.doc)} has no scale yet: drag along something of known length in it, then type how long it is`);
        return;
      }
      const answer = await panels.promptDialog("How long is the line you drew?", "Its real length", "",
        "For example 100 µm or 2 in. That gives the picture its scale, and the scale bar is that long");
      if (!answer) return;
      const said = this.setMeasured(pic.id, [pageToSource(pic, asset, a), pageToSource(pic, asset, b)], answer);
      pic = store.item(picId);
      if (!said || !pic?.scale) return;
      const { dir, rot } = drawnDirection(a, b, mods.free);
      return this.putScaleBar(drawnBar(this.newBar(pic, asset, said.value, said.unit), pic, asset, a, dir, rot), pic);
    }
    if (click) {
      const unit = pic.scale.unit, length = niceLength(pic, asset, unit);
      const half = (length / pic.scale.per_pt) * pageScale(pic, asset) / 2;
      return this.putScaleBar(drawnBar(this.newBar(pic, asset, length, unit), pic, asset, [a[0] - half, a[1]], 0, 0), pic);
    }
    const p = barPreview(pic, asset, a, b, mods);
    if (!p || !(p.length > 0)) return;
    this.putScaleBar(drawnBar(this.newBar(pic, asset, p.length, p.unit), pic, asset, a, p.dir, p.rot), pic);
  },
  // Measure on the selected picture, or on a selected scale bar's picture (to measure it again)
  measureScale() {
    const sel = store.selected(), bar = sel.find((it) => it.type === "scalebar");
    const pic = sel.find((it) => it.type === "picture") || (bar && store.item(bar.picture));
    if (!pic) { announce(bar ? "This scale bar's picture has gone" : "Select a picture to measure on"); return; }
    canvas.startMeasure(pic.id);
  },
  // A line drawn on a picture along something of known length (a, b on the page): its real
  // length sets the scale. The line and the length are kept on the picture (measured), so
  // measuring again shows the line and starts from the length
  async measured(picId, a, b) {
    const pic = store.item(picId), asset = pic && store.doc.assets[pic.asset];
    if (!pic) return;
    const was = pic.measured;
    const answer = await panels.promptDialog("How long is the line you drew?", "Its real length", was ? measuredText(was) : "",
      `For example 100 µm or 2 in (or just a number, in ${pic.scale?.unit || "µm"})`);
    if (!answer) return;
    this.setMeasured(pic.id, [pageToSource(pic, asset, a), pageToSource(pic, asset, b)], answer);
  },
  // "100 µm" (or a number, in the picture's unit) for a line in the picture's source points
  setMeasured(picId, line, answer) {
    const pic = store.item(picId);
    if (!pic) return false;
    const said = parseLength(answer), value = said?.value;
    if (!(value > 0)) { announce(`“${answer}” isn't a length: type a number and a unit, such as 100 µm or 2 in`); return false; }
    const unit = said.unit || pic.measured?.unit || pic.scale?.unit || "µm";
    const len = Math.hypot(line[1][0] - line[0][0], line[1][1] - line[0][1]);
    if (!(len > 0)) return false;
    store.update("Measure scale", (doc) => {
      const p = findDeep(doc.pages[store.pageIndex].items, picId);
      if (!p) return;
      p.scale = { per_pt: value / len, unit, how: "measured" };
      p.measured = { line, length: value, unit };
    });
    const now = store.item(picId);
    if (now?.scale) announce(`Scale: ${scaleText(now, store.doc.assets[now.asset])}`);
    return { value, unit };
  },
  // Zoom insets (zoom.js): a box on a picture, the area enlarged beside it, and two lines between
  // them, all in one colour (Okabe-Ito's orange shows on dark images and white pages alike). The
  // box is a rectangle, a rounded rectangle, an ellipse or a circle, and the inset takes its shape.
  // Nothing in the window makes one any more (a zoom callout does what they did): this is how the
  // self-tests get the ones older figures have
  addZoomInset(picId, rect, shape = "rect") {
    const pic = store.item(picId);
    if (!pic) return;
    const [px, py, pw, ph] = pic.frame;
    const x0 = Math.max(rect[0], px), y0 = Math.max(rect[1], py);
    const box = [x0, y0, Math.min(rect[0] + rect[2], px + pw) - x0, Math.min(rect[1] + rect[3], py + ph) - y0];
    if (shape === "circle") box[2] = box[3] = Math.min(box[2], box[3]);   // (a circle cut short by the picture's edge)
    if (!(box[2] > 0.5 && box[3] > 0.5)) return;
    const page = store.page(), colour = "#e69f00";
    const iw = Math.min(box[2] * 3, Math.max(pw, box[2] * 1.5)), ih = (iw * box[3]) / box[2];
    let [ix, iy] = [px + pw + 12, py];   // to its right if the page has room, or else below it
    if (ix + iw > page.width) [ix, iy] = [px, py + ph + 12];
    const stroke = (w) => ({ color: colour, width: w, dash: "solid", cap: "round", join: "miter", opacity: 1 });
    const boxItem = { id: uid("it"), type: "shape", geom: shape === "ellipse" || shape === "circle" ? "ellipse" : "rect", frame: box,
      rot: 0, flip_h: false, flip_v: false, fill: null, stroke: stroke(1),
      ...(shape === "round" ? { rounding: ZOOM_ROUNDING } : {}), zoom: { picture: pic.id, ...(shape === "circle" ? { circle: true } : {}) } };
    const inset = { ...clone(pic), id: uid("it"), name: `${itemLabel(pic, store.doc)}, enlarged`, frame: [ix, iy, iw, ih],
      inset: { box: boxItem.id }, border: { color: colour, width: 1 } };
    delete inset.mask;
    const lines = [0, 1].map((which) => ({ id: uid("it"), type: "line", points: [[0, 0], [1, 1]], stroke: stroke(0.75),
      arrow_start: null, arrow_end: null, zoomline: { box: boxItem.id, inset: inset.id, which } }));
    store.update("Zoom inset", (doc) => {
      const items = store.container(doc), at = items.findIndex((it) => it.id === pic.id);
      items.splice(at < 0 ? items.length : at + 1, 0, boxItem);   // the box just above its picture
      items.push(...lines, inset);
    }, { select: [inset.id] });
    announce("Added a zoom inset: drag the box to show another area, or the inset to place it");
  },
  // A zoom inset's shape, from its box's panel or its inset's: both change while they share it,
  // as the inset is cropped to its box's shape (zoom.js); an inset with a shape of its own alone
  setZoomShape(id, shape) {
    store.update("Zoom inset shape", (doc) => {
      const items = doc.pages[store.pageIndex].items, it = findItem(items, id);
      const box = it?.zoom ? it : it?.inset && findItem(items, it.inset.box);
      if (!box?.zoom) return;
      if (it.inset && box.zoom.own_shapes) {
        if (shape === "rect") delete it.mask;
        else it.mask = shape === "round" ? { geom: "rect", rounding: it.mask?.rounding || ZOOM_ROUNDING } : { geom: "ellipse" };
        return;
      }
      box.geom = shape === "ellipse" || shape === "circle" ? "ellipse" : "rect";
      delete box.adj;
      if (shape === "round") box.rounding = box.rounding || ZOOM_ROUNDING;
      else delete box.rounding;
      if (shape === "circle" && !box.zoom.circle) {   // round about its middle, keeping its area
        const [x, y, w, ht] = box.frame, d = Math.sqrt(w * ht);
        box.frame = [x + (w - d) / 2, y + (ht - d) / 2, d, d];
      }
      if (shape === "circle") box.zoom.circle = true;
      else delete box.zoom.circle;
    });
  },
  setZoomRounding(id, amount) {
    store.update("Corner rounding", (doc) => {
      const items = doc.pages[store.pageIndex].items, it = findItem(items, id);
      const box = it?.zoom ? it : it?.inset && findItem(items, it.inset.box);
      if (!box?.zoom) return;
      if (it.inset && box.zoom.own_shapes) it.mask = { ...it.mask, rounding: amount };
      else box.rounding = amount;
    });
  },
  // The box and inset sharing their shape, or each with its own; shared again from the inset's
  // panel, the box takes the inset's shape (from the box's, the inset takes the box's)
  matchZoomShapes(id, on) {
    store.update(on ? "Same shape for the zoom inset" : "Own shapes for the zoom inset", (doc) => {
      const items = doc.pages[store.pageIndex].items, it = findItem(items, id);
      const box = it?.zoom ? it : it?.inset && findItem(items, it.inset.box);
      if (!box?.zoom) return;
      if (!on) {
        box.zoom.own_shapes = true;
        return;
      }
      delete box.zoom.own_shapes;
      if (!it.inset) return;
      const mk = it.mask || { geom: "rect" }, circle = box.zoom.circle && zoomShape(it) === "ellipse";
      box.geom = mk.geom;
      for (const k of ["adj", "rounding"]) {
        if (mk[k] !== undefined) box[k] = mk[k];
        else delete box[k];
      }
      if (!circle) delete box.zoom.circle;
    });
  },
  // Significance brackets (brackets.js) stacked in tidy levels
  stackBrackets() {
    const sel = store.selected().filter((it) => it.type === "bracket" && (it.dir || "up") === "up");
    if (sel.length < 2) { announce("Select two or more brackets pointing up to stack them"); return; }
    const tops = stackLevels(sel);
    store.update("Stack brackets", (doc) => {
      for (const b of sel) {
        const it = findDeep(doc.pages[store.pageIndex].items, b.id);
        it.frame = [it.frame[0], tops.get(b.id), it.frame[2], it.frame[3]];
      }
    });
    announce(`Stacked ${sel.length} brackets`);
  },
  // Pathfinder, as in Illustrator: the selected shapes combined into one freeform shape, curves
  // kept exactly (pathfinder.py); it takes the top shape's place
  async pathfinder(how) {
    const ids = new Set(store.selection);
    const sel = store.scopeItems().filter((it) => ids.has(it.id));   // bottom to top
    const names = { unite: "Unite", minus_front: "Minus front", intersect: "Intersect", exclude: "Exclude" };
    if (sel.length < 2) { announce("Select two or more shapes to combine"); return; }
    if (sel.some((it) => it.type !== "shape" || it.geom === "region")) {
      announce("Pathfinder combines shapes (an area fill can be made an ordinary shape first)");
      return;
    }
    let shape;
    try { shape = await rpc("pathfinder", sel, how); } catch (err) { announce(err.message); return; }
    shape.id = uid("it");
    store.update(names[how], (doc) => {
      const items = store.container(doc);
      const at = Math.max(...items.map((it, i) => (ids.has(it.id) ? i : -1)));
      const rest = items.filter((it) => !ids.has(it.id) || it === items[at]);
      rest.splice(rest.indexOf(items[at]), 1, shape);
      items.splice(0, items.length, ...rest);
    }, { select: [shape.id] });
    announce(`${names[how]}: ${sel.length} shapes are now one`);
  },
  // Match sizes: the other selected objects take the key object's width (or height), or with no
  // key the widest's (tallest's), keeping their proportions and their top-left corners. Line
  // widths don't scale, so the box grows in a straight line with the factor: one trial scale
  // gives the exact one
  matchSize(axis) {
    const sel = store.selected().filter((it) => !it.locked && it.geom !== "region");
    if (sel.length < 2) { announce("Select two or more objects: the others match the key object, or the largest"); return; }
    const span = (it) => { const b = itemBBox(it); return axis === "w" ? b[2] - b[0] : b[3] - b[1]; };
    const key = this.keyObject() || sel.reduce((a, b) => (span(b) > span(a) ? b : a));
    const want = span(key), others = sel.filter((it) => it.id !== key.id);
    store.update(axis === "w" ? "Same width" : "Same height", (doc) => {
      for (const o of others) {
        const it = findDeep(doc.pages[store.pageIndex].items, o.id);
        const have = span(it);
        if (!(have > 0) || Math.abs(have - want) < 1e-9) continue;
        const trial = clone(it), k1 = want / have;
        scaleItem(trial, k1, k1, [0, 0]);
        const slope = (span(trial) - have) / (k1 - 1), k = Math.abs(slope) > 1e-12 ? 1 + (want - have) / slope : k1;
        if (k > 0) scaleItem(it, k, k, [0, 0]);
      }
    });
    announce(`Made ${others.length} object${others.length === 1 ? "" : "s"} as ${axis === "w" ? "wide" : "tall"} as ${itemLabel(key, store.doc)}`);
  },
  // Align and distribute, as in Illustrator: to the selection, a key object or the page. One
  // object on its own always goes to the page. A key object stays put; it's the one Option-
  // clicked among the selected objects, or the first selected when Key object is picked in Align
  // to. It lasts for that selection only (keySel: the selection it was made for), so Align to goes
  // back to what it was (Selection or Page, the setting kept) once the selection changes.
  alignTo() {
    return this.keySel ? "key" : this.prefs.align_to === "page" ? "page" : "selection";
  },
  alignMode(sel) {
    return sel.length === 1 ? "page" : this.alignTo();
  },
  keyObject() {
    if (!this.keySel) return null;
    const id = this.keyId && store.selection.includes(this.keyId) ? this.keyId : store.selection[0];
    return id ? store.item(id) : null;
  },
  selectionKey() { return `${store.pageIndex}:${[...store.selection].sort().join(",")}`; },
  setAlignTo(mode, quiet = false) {
    if (mode === "key" && store.selection.length < 2) {
      if (!quiet) announce(`Select two or more objects, then ${isMac ? "Option" : "Alt"}-click the one to align to`);
      mode = this.alignTo() === "key" ? "selection" : this.alignTo();
    }
    if (mode === "key") {
      this.keySel = this.selectionKey();
      if (!store.selection.includes(this.keyId)) this.keyId = store.selection[0];
    } else {
      this.keySel = this.keyId = null;
      if (mode !== this.prefs.align_to) this.rememberUi({ align_to: mode });
    }
    for (const el of document.querySelectorAll('[data-sync="align_to"]')) el.value = this.alignTo();
    canvas.drawOverlay();
    if (quiet) return;
    const key = this.keyObject();
    announce(key ? `Aligning to the key object, ${itemLabel(key, store.doc)}; ${isMac ? "Option" : "Alt"}-click another selected object to change it`
      : `Aligning to the ${mode}`);
  },
  // Option-clicking one of several selected objects (without dragging) makes it the key object,
  // or stops it being one
  toggleKeyObject(id) {
    if (this.keySel && this.keyId === id) return this.setAlignTo(this.prefs.align_to === "page" ? "page" : "selection");
    this.keyId = id;
    this.setAlignTo("key");
  },
  // A key object goes once the selection it was made for changes
  followKeySelection() {
    if (this.keySel && this.selectionKey() !== this.keySel) this.setAlignTo(this.prefs.align_to === "page" ? "page" : "selection", true);
  },
  alignTarget(sel) {
    const page = store.page(), mode = this.alignMode(sel);
    if (mode === "page") return { box: [0, 0, page.width, page.height], keep: null, mode };
    const key = mode === "key" ? this.keyObject() : null;
    if (key) return { box: itemBBox(key), keep: key.id, mode };
    return { box: itemsBBox(sel), keep: null, mode: "selection" };
  },
  align(how) {
    const sel = store.selected().filter((it) => !it.locked);
    if (!sel.length) return;
    const { box: ref, keep, mode } = this.alignTarget(sel);
    store.update("Align", (doc) => {
      detachMoved(sel.filter((x) => x.id !== keep).map((x) => findDeep(doc.pages[store.pageIndex].items, x.id)));
      for (const s of sel) {
        if (s.id === keep) continue;
        const it = findDeep(doc.pages[store.pageIndex].items, s.id);
        const b = itemBBox(it);
        let dx = 0, dy = 0;
        if (how === "left") dx = ref[0] - b[0];
        if (how === "center") dx = (ref[0] + ref[2]) / 2 - (b[0] + b[2]) / 2;
        if (how === "right") dx = ref[2] - b[2];
        if (how === "top") dy = ref[1] - b[1];
        if (how === "middle") dy = (ref[1] + ref[3]) / 2 - (b[1] + b[3]) / 2;
        if (how === "bottom") dy = ref[3] - b[3];
        shiftItem(it, clone(it), dx, dy);
      }
    });
    const words = { left: "left edges", center: "centres", right: "right edges", top: "tops", middle: "middles", bottom: "bottoms" }[how];
    announce(sel.length === 1 ? `Aligned to the page: ${how}` : `Aligned ${sel.length} objects' ${words} to the ${mode === "key" ? "key object" : mode}`);
  },
  // What Rotate and flip moves of the selection: not locked objects, area fills (they follow their
  // lines) or a zoom inset's lines (its box). Scale bars turn but don't flip (a mirrored length
  // reads backwards)
  turnable(sel = store.selected(), flipping = false) {
    return turnable(sel).filter((it) => !(flipping && it.type === "scalebar"));
  },
  // Turn objects together by `angle` degrees clockwise about their pivot (the middle of their outline
  // unless it's been dragged elsewhere: canvas.turnPoint), as one undo step that Transform Again (⌘⇧D) then repeats
  turnItems(label, ids, angle) {
    if (!angle || !ids.length) return;
    this.noteTransform({ kind: "rotate", angle });
    store.update(label, (doc) => {
      const page = doc.pages[store.pageIndex].items, items = ids.map((id) => findDeep(page, id)).filter(Boolean), mid = canvas.turnPoint(items);
      if (mid) canvas.turnTogether(page, items, angle, mid);
    });
  },
  // Set a turned group back to 0 about its pivot (the button beside its Rotation, the right-click
  // menu): the group selected that's turned, or null
  turnedGroup() {
    const [it, more] = store.selected();
    return !more && it?.type === "group" && !it.locked && it.rot ? it : null;
  },
  resetAngle() {
    const it = this.turnedGroup();
    if (!it) return announce("Select a turned group to set its angle back to 0");
    this.turnItems("Reset angle", [it.id], it.rot > 180 ? 360 - it.rot : -it.rot);
    announce("The group is back at 0 degrees");
  },
  // Mirror objects as a whole, left to right (axis 0) or top to bottom (1), across the middle of
  // their outline, as it looks on the page (flipItem), with their lines as turnItems keeps them
  flipItems(label, ids, axis) {
    store.update(label, (doc) => {
      const page = doc.pages[store.pageIndex].items;
      const items = ids.map((id) => findDeep(page, id)).filter(Boolean), b = itemsBBox(items);
      if (!b) return;
      const at = axis ? (b[1] + b[3]) / 2 : (b[0] + b[2]) / 2;
      canvas.carryFills(page, idsWithin(items), ([x, y]) => (axis ? [x, 2 * at - y] : [2 * at - x, y]));
      detachMoved(items);
      for (const it of items) flipItem(it, axis, at);
      canvas.keepEnds(page, idsWithin(items), ([x, y]) => (axis ? [x, -y] : [-x, y]));
    });
  },
  // Rotate right or left 90° and Flip (ribbon, right-click menu, the strip above the panel's tabs):
  // the selection as a whole, about its middle
  turnSelection(angle) {
    const sel = store.selected(), items = this.turnable(sel);
    if (!items.length) return announce(sel.length ? "Locked objects and area fills stay put" : "Select something to rotate first");
    this.turnItems(angle > 0 ? "Rotate right" : "Rotate left", items.map((it) => it.id), angle);
    const way = `${angle > 0 ? "right" : "left"} 90°`;
    announce((items.length === 1 ? `Turned ${way}` : `Turned ${items.length} objects ${way}, together`) + leftOut(sel, items));
  },
  flipSelection(axis) {
    const sel = store.selected(), items = this.turnable(sel, true), way = axis ? "vertically" : "horizontally";
    if (!items.length) return announce(sel.length ? "Locked objects, area fills and scale bars stay put" : "Select something to flip first");
    // (a level text box, or a bracket flipped along its bar, is the same flipped: no undo step)
    const b = itemsBBox(items), probe = clone(items);
    probe.forEach((it) => flipItem(it, axis, axis ? (b[1] + b[3]) / 2 : (b[0] + b[2]) / 2));
    if (sameShape(probe, items)) {
      return announce(items.every((it) => it.textbox) ? "Text boxes keep reading the right way, so a level one is the same flipped"
        : `It's the same flipped ${way}`);
    }
    this.flipItems(axis ? "Flip vertically" : "Flip horizontally", items.map((it) => it.id), axis);
    announce((items.length === 1 ? `Flipped ${way}` : `Flipped ${items.length} objects ${way}, as a whole`) + leftOut(sel, items));
  },
  // Spread objects so their left edges (centres, right edges, tops...) are evenly spaced; the
  // outer two stay put, or move to the page's edges when aligning to the page
  distributeBy(edge) {
    const sel = store.selected().filter((it) => !it.locked);
    const toPage = this.alignMode(sel) === "page";
    if (sel.length < (toPage ? 2 : 3)) return announce(`Select ${toPage ? "two" : "three"} or more objects to distribute`);
    const axis = ["left", "center", "right"].includes(edge) ? 0 : 1;
    const at = (b) => ({ left: b[0], right: b[2], top: b[1], bottom: b[3], center: (b[0] + b[2]) / 2, middle: (b[1] + b[3]) / 2 }[edge]);
    const boxes = sel.map((it) => ({ id: it.id, b: itemBBox(it) })).sort((p, q) => at(p.b) - at(q.b));
    const fb = boxes[0].b, lb = boxes[boxes.length - 1].b;
    let first = at(fb), last = at(lb);
    if (toPage) {
      const page = store.page(), size = axis ? page.height : page.width;
      first -= fb[axis];
      last += size - lb[axis + 2];
    }
    const step = (last - first) / (boxes.length - 1);
    store.update("Distribute", (doc) => boxes.forEach(({ id, b }, i) => {
      detachMoved([findDeep(doc.pages[store.pageIndex].items, id)]);
      const it = findDeep(doc.pages[store.pageIndex].items, id), d = first + i * step - at(b);
      shiftItem(it, clone(it), axis ? 0 : d, axis ? d : 0);
    }));
    announce(`Distributed ${sel.length} objects by their ${{ left: "left edges", center: "centres", right: "right edges", top: "tops", middle: "middles", bottom: "bottoms" }[edge]}`);
  },
  // Equal gaps between neighbours across (h) or down (v), as even as fits between the outer two;
  // aligning to the page, the outer objects go to the page's edges. (An exact gap is typed in the
  // Gap across or Gap down field: spaceAt.)
  distribute(axisName) {
    const sel = store.selected().filter((it) => !it.locked);
    const mode = this.alignMode(sel);
    if (sel.length < (mode === "page" ? 2 : 3)) return announce("Select three or more objects to space evenly");
    const i0 = axisName === "h" ? 0 : 1, i1 = i0 + 2;
    const boxes = sel.map((it) => ({ id: it.id, b: itemBBox(it) })).sort((a, b) => a.b[i0] - b.b[i0]);
    const size = (b) => b[i1] - b[i0];
    const starts = new Map();
    const page = store.page();
    const lo = mode === "page" ? 0 : boxes[0].b[i0];
    const hi = mode === "page" ? (i0 ? page.height : page.width) : boxes[boxes.length - 1].b[i1];
    const even = (hi - lo - boxes.reduce((n, x) => n + size(x.b), 0)) / (boxes.length - 1);
    let pos = lo;
    for (const x of boxes) { starts.set(x.id, pos); pos += size(x.b) + even; }
    this.moveStarts("Distribute", boxes, starts, i0);
    announce(`Spaced ${sel.length} objects evenly`);
  },
  // Gap across (h) or Gap down (v) typed in: the selected objects exactly that far from their
  // neighbours (gaps.js: rows and columns kept, so a grid of panels stays a grid), those with none
  // before them staying put, or the key object
  spaceAt(axisName, gap) {
    const sel = store.selected().filter((it) => !it.locked);
    if (sel.length < 2) {
      refreshGaps(this);
      return announce("Select two or more objects to set the gap between them");
    }
    const i0 = axisName === "h" ? 0 : 1, boxes = sel.map((it) => ({ id: it.id, b: itemBBox(it) }));
    const key = this.alignMode(sel) === "key" ? this.keyObject()?.id : null;
    const starts = spacedStarts(boxes, axisName, gap, key);
    if (!starts) {
      refreshGaps(this);
      return announce(axisName === "h" ? "None of them are side by side" : "None of them are above one another");
    }
    this.moveStarts(axisName === "h" ? "Gap across" : "Gap down", boxes, starts, i0);
    refreshGaps(this);
    announce(`Spaced ${sel.length} objects ${lengthText(gap, true)} apart ${axisName === "h" ? "across" : "down"}`);
  },
  // Objects moved along one axis so their boxes start at these places (one undo step)
  moveStarts(label, boxes, starts, i0) {
    store.update(label, (doc) => {
      detachMoved(boxes.map(({ id }) => findDeep(doc.pages[store.pageIndex].items, id)));
      for (const { id, b } of boxes) {
        const it = findDeep(doc.pages[store.pageIndex].items, id), d = starts.get(id) - b[i0];
        if (starts.has(id) && Math.abs(d) > 1e-9) shiftItem(it, clone(it), i0 ? 0 : d, i0 ? d : 0);
      }
    });
  },
  reorder(how) {
    const ids = new Set(store.selection);
    if (!ids.size) return;
    store.update("Arrange", (doc) => {
      const items = store.container(doc);
      // Inside a clipping mask its shape stays the top part, so it goes on clipping the rest
      const group = store.scope.length && findDeep(doc.pages[store.pageIndex].items, store.scope[store.scope.length - 1]);
      const mask = group?.clip && items.length > 1 ? items.pop() : null;
      // (a callout's frame's fill beside it isn't a step on the way: it goes back under what the frame's round, callout.js)
      const fills = items.filter((it) => it.callout_of);
      items.splice(0, items.length, ...items.filter((it) => !it.callout_of));
      const sel = items.filter((it) => ids.has(it.id));
      const rest = items.filter((it) => !ids.has(it.id));
      if (how === "front") items.splice(0, items.length, ...rest, ...sel);
      else if (how === "back") items.splice(0, items.length, ...sel, ...rest);
      else {
        const d = how === "forward" ? 1 : -1;
        const order = d > 0 ? [...items.keys()].reverse() : [...items.keys()];
        for (const i of order) {
          if (!ids.has(items[i].id)) continue;
          const j = i + d;
          if (j < 0 || j >= items.length || ids.has(items[j].id)) continue;
          [items[i], items[j]] = [items[j], items[i]];
        }
      }
      for (const f of fills) items.splice(Math.max(items.findIndex((it) => it.id === f.callout_of), 0), 0, f);
      if (mask) items.push(mask);
    });
    announce({ front: "Brought to front", back: "Sent to back", forward: "Brought forward", backward: "Sent backward" }[how]);
  },
  // The Objects list's Option+arrows: into the group just above the selection in the list, as its
  // back part (so the page looks the same), or out of the group it's in, just behind that group
  groupAbove() {
    const list = store.scopeItems(), top = Math.max(-1, ...store.selection.map((id) => list.findIndex((it) => it.id === id)));
    const g = top >= 0 ? list[top + 1] : null;
    return g?.type === "group" ? g : null;
  },
  moveIntoGroupAbove() {
    if (!store.selection.length) return announce("Select something to move into a group");
    const g = this.groupAbove();
    if (!g) return announce("There's no group just above it in the Objects list to move it into");
    this.moveObjects(store.selection, { path: [...store.scope, g.id], back: true });
  },
  moveOutOfGroup() {
    if (!store.selection.length) return announce("Select something to move out of its group");
    if (!store.scope.length) return announce("It isn't in a group");
    this.moveObjects(store.selection, { path: store.scope.slice(0, -1), behind: store.scope[store.scope.length - 1] });
  },
  moveObjects(ids, place) {
    const items = store.items(), to = containerAt(items, place.path)?.group;
    if (!canMove(items, ids, place)) {
      return announce(to?.editing_symbol ? "A symbol can't hold pictures, scale bars or zoom insets"
        : to?.grid ? "A grid layout doesn't take panel labels; they stay with their panels" : "It can't go there");
    }
    let moved = [];
    store.update("Move in the Objects list", (doc) => {
      moved = moveItems(doc.pages[store.pageIndex].items, ids, place);
      store.scope = place.path.slice();   // worked on where they are now (a symbol being edited goes back once left)
    });
    store.select(moved.map((it) => it.id));
    announce(`Moved ${moved.length === 1 ? itemLabel(moved[0], store.doc) : `${moved.length} objects`} ${this.placeText(place, store.items())}`);
  },
  // Where a move put objects, in words
  placeText(place, items) {
    const g = containerAt(items, place.path)?.group, name = g && itemLabel(g, store.doc);
    if (place.front) return g ? `to the front of ${name}` : "to the front";
    if (place.back) return g ? `to the back of ${name}` : "to the back";
    const x = containerAt(items, place.path)?.list.find((it) => it.id === place.behind);
    return `behind ${x ? itemLabel(x, store.doc) : "the object above"}${g ? `, in ${name}` : ""}`;
  },
  // (`fuse`: with their outlines fused, from the switch in the properties. Then the area fills
  // between them come too, the Fuse settings stay as they were for ones fused already, and the
  // group goes where it hides least: fuse.js)
  group(fuse = false) {
    const ids = new Set(store.selection);
    if (ids.size < 2) return announce("Select two or more objects to group");
    const asked = ids.size, all = store.scopeItems(), sel = store.selected();
    const areas = fuse ? areasWith(all, sel, (id) => findDeep(store.items(), id)) : [];
    for (const a of areas) ids.add(a.id);
    const were = fuse ? sel.filter((it) => fusedIn(it)) : [], round = Math.max(0, ...were.map(roundOf));
    const how = { ...(round ? { fuse_round: round } : {}), ...(were.some((it) => it.fuse_colors) ? { fuse_colors: true } : {}) };
    // (each line's dashes kept where they're dashed differently, unless a group of them was told not to)
    if (fuse && dashesDiffer(fuseMembers(sel)) && !were.some((it) => it.fuse_dashes === false)) how.fuse_dashes = true;
    for (const k of ["fuse_line", "fuse_fill"]) {   // (whose look they had, if they had one object's)
      const named = new Set(were.map((it) => it[k]).filter(Boolean));
      if (named.size === 1) [how[k]] = named;
    }
    const under = fuse ? fusePlace(all, ids, (it, p) => (it.geom === "region" ? canvas.inArea(it, p) : canvas.inside(it, p))) : null;
    const g = { id: uid("it"), type: "group", name: "", items: [], ...(fuse ? { fuse: true } : {}), ...how };
    store.update(fuse ? "Fuse outlines" : "Group", (doc) => {
      const items = store.container(doc);
      const top = Math.max(...items.map((it, i) => (ids.has(it.id) ? i : -1)));
      g.items = items.filter((it) => ids.has(it.id));
      const rest = items.filter((it) => !ids.has(it.id)), front = items.slice(0, top).filter((it) => !ids.has(it.id)).length;
      rest.splice(under ?? front, 0, g);
      items.splice(0, items.length, ...rest);
    }, { select: [g.id] });
    announce(fuse ? `${asked} objects grouped${areas.length ? ", with the area fill between them" : ""}, their outlines fused` : `Grouped ${g.items.length} objects`);
  },
  // Fuse outlines (fuse.js): the lines, arrows, shapes and pictures' borders selected drawn as one merged outline, or
  // overlapping again. The switch is the group's; objects not in one yet are grouped
  fuseNow() { return fuseSwitch(store.selected(), store.scope.map((id) => findDeep(store.page().items, id)).filter(Boolean)); },
  fuseOutlines(on = null) {
    const now = this.fuseNow();
    if (!now) return announce("Select two or more lines, arrows, shapes or pictures with a border, or a group of them, to fuse their outlines");
    const fuse = on ?? !now.on;
    if (fuse === now.on && !now.mixed) return;
    if (fuse && now.loose) return this.group(true);
    const ids = now.groups.map((g) => g.id);
    store.update(fuse ? "Fuse outlines" : "Stop fusing outlines", (doc) => {
      for (const id of ids) {
        const g = findDeep(doc.pages[store.pageIndex].items, id);
        if (fuse) g.fuse = true; else delete g.fuse;
        if (fuse && g.fuse_dashes === undefined && dashesDiffer(fuseMembers(g.items))) g.fuse_dashes = true;   // (as for a new fuse: group)
      }
    });
    announce(fuse ? "Outlines fused" : "Outlines overlap again");
  },
  // Round joins: the corners where fused objects meet rounded, by `radius` points or the last one
  // used, or sharp again
  roundJoins(on, radius = null) {
    const groups = this.fuseNow()?.on ? this.fuseNow().groups : [];
    if (!groups.length) return;
    const r = Math.min(Math.max(radius ?? this.prefs.fuse_round ?? ROUND_START, 0.1), ROUND_MAX), ids = groups.map((g) => g.id);
    store.update(on ? "Round joins" : "Sharp joins", (doc) => {
      for (const id of ids) {
        const g = findDeep(doc.pages[store.pageIndex].items, id);
        if (on) g.fuse_round = r; else delete g.fuse_round;
      }
    });
    if (on && r !== this.prefs.fuse_round) this.savePrefs({ fuse_round: r }).catch(() => {});
    announce(on ? `Corners where they meet rounded, ${fmt(r, 2)} points` : "Corners where they meet sharp");
  },
  // Round joins on a freeform shape: its corners that turn inwards rounded as fused joins are
  roundShape(id, on, radius = null) {
    const r = Math.min(Math.max(radius ?? this.prefs.fuse_round ?? ROUND_START, 0.1), ROUND_MAX);
    store.update(on ? "Round joins" : "Sharp joins", (doc) => {
      const it = findDeep(doc.pages[store.pageIndex].items, id);
      if (on) it.round_joins = r; else delete it.round_joins;
    });
    if (on && r !== this.prefs.fuse_round) this.savePrefs({ fuse_round: r }).catch(() => {});
    announce(on ? `Corners that turn inwards rounded, ${fmt(r, 2)} points` : "Corners that turn inwards sharp");
  },
  // A setting of the fused groups selected: a value, or null to be without it
  setFuse(label, key, value) {
    const now = this.fuseNow();
    if (!now?.on) return;
    const ids = now.groups.map((g) => g.id);
    store.update(label, (doc) => {
      for (const id of ids) {
        const g = findDeep(doc.pages[store.pageIndex].items, id);
        if (value) g[key] = value; else delete g[key];
      }
    });
  },
  // Whose look the merged outline has: the object that gives its line or its fill (what: "line",
  // "fill"), or null for Automatic
  fuseLookFrom(what, id) {
    this.setFuse(what === "line" ? "Line from" : "Fill from", `fuse_${what}`, id || null);
    announce(id ? `The ${what} of ${itemLabel(store.item(id), store.doc)}` : `Automatic: the ${what} of the top object with one`);
  },
  fuseColours(on) {
    this.setFuse(on ? "Keep each line’s colour" : "One look", "fuse_colors", on || null);
    announce(on ? "Each line keeps its own colour" : "Lines take the colour of what they join");
  },
  // Keep each line's dashes: kept as false when it's unticked, so fusing them again doesn't tick it again
  fuseDashes(on) {
    const now = this.fuseNow();
    if (!now?.on) return;
    const ids = now.groups.map((g) => g.id);
    store.update(on ? "Keep each line’s dashes" : "One line’s dashes", (doc) => {
      for (const id of ids) {
        const g = findDeep(doc.pages[store.pageIndex].items, id);
        g.fuse_dashes = on ? (g.fuse_dashes === "joins" ? "joins" : true) : false;
      }
    });
    announce(on ? "Each shape keeps its own dashes" : "The outline has the dashes of the line round it");
  },
  // Keep each shape's line, or fill (key fuse_lines, fuse_fills): kept as false when it's unticked, so a change to one
  // shape's line or fill doesn't tick it again (fuse.keepOwn)
  fuseOwn(key, on) {
    const now = this.fuseNow();
    if (!now?.on) return;
    const ids = now.groups.map((g) => g.id), line = key === "fuse_lines";
    store.update(on ? `Keep each shape’s ${line ? "line" : "fill"}` : `One ${line ? "line" : "fill"} for all`, (doc) => {
      for (const id of ids) findDeep(doc.pages[store.pageIndex].items, id)[key] = !!on;
    });
    announce(on ? `Each shape keeps its own ${line ? "line colour and width" : "fill"}` : `The outline has the ${line ? "line" : "fill"} of one object`);
  },
  // How the dashes kept go: as each shape has them on its own, or spaced to where lines join it
  fuseDashLayout(mode) {
    const now = this.fuseNow();
    if (!now?.on) return;
    const ids = now.groups.map((g) => g.id);
    store.update(mode === "joins" ? "Dashes spaced to the joins" : "Dashes as they were", (doc) => {
      for (const id of ids) findDeep(doc.pages[store.pageIndex].items, id).fuse_dashes = mode === "joins" ? "joins" : true;
    });
    announce(mode === "joins" ? "A dash is centred where each line leaves a dashed shape" : "Each dashed shape has its dashes where they were");
  },
  // Leaving out parts of a fused group's line (fusecut.js): one part, a side, or the part between two lines
  async fuseLeaveOut(id, op, label) {
    const g = findDeep(store.page().items, id);
    if (!g?.fuse) return;
    const hide = await fuseLeftOut(g, op);
    store.update(label, (doc) => {
      const x = findDeep(doc.pages[store.pageIndex].items, id);
      if (!x) return;
      if (hide.length) x.fuse_hide = hide; else delete x.fuse_hide;
    });
  },
  fuseAllLines(id) {
    store.update("Show all lines", (doc) => { delete findDeep(doc.pages[store.pageIndex].items, id).fuse_hide; });
    announce("All of its line is drawn");
  },
  // Choosing the parts on the page, or done with that
  fuseCut() {
    const g = this.fuseNow()?.groups[0];
    if (canvas.fuseCutting) return canvas.endFuseCut();
    if (!g?.fuse) return announce("Select a group with its outlines fused first");
    if (!store.selection.includes(g.id)) store.select([g.id]);
    canvas.startFuseCut(g.id);
  },
  // Make permanent: each fused group selected as ordinary objects that look the same (fuse.permanent),
  // in its place. What was attached to an object that's gone stays where it is
  async fusePermanent() {
    const now = this.fuseNow();
    const callout = this.calloutNow();
    if (callout) return this.settleCallout(callout);   // (nothing of it follows any more)
    if (!now?.on) return announce("Select a group with its outlines fused to make it ordinary objects");
    const page = store.items(), made = new Map(), scope = [...store.scope];
    for (const g of now.groups) {
      const within = idsWithin([g]), rest = allRegions([g]).flatMap((a) => a.region?.items || []).filter((id) => !within.has(id));
      let out = null;
      try { out = await rpc("fuse_permanent", g, [...new Set(rest)].map((id) => findDeep(page, id)).filter(Boolean)); } catch (err) { return announce(err.message); }
      if (out) made.set(g.id, out);
    }
    if (!made.size) return announce("Nothing of it is drawn as one");
    if (now.groups.some((g) => findDeep(store.items(), g.id) !== g)) return announce("It changed meanwhile: try again");
    for (const out of made.values()) withIds(out);
    if (now.inside) store.setScope(scope.slice(0, scope.indexOf(now.groups[0].id)));
    store.update("Make permanent", (doc) => {
      const items = doc.pages[store.pageIndex].items, gone = new Set();
      for (const [id, out] of made) {
        const list = listWith(items, id), at = list.findIndex((it) => it.id === id), kept = idsWithin([out]);
        for (const was of idsWithin([list[at]])) if (!kept.has(was)) gone.add(was);
        list.splice(at, 1, out);
        for (const l of allLines(items)) for (const k of ["start_link", "end_link"]) if (l[k]?.item === id) l[k] = { ...l[k], item: out.id };
      }
      // An area fill that follows one of the lines that are gone keeps its area
      for (const it of allRegions(items)) if ((it.region?.items || []).some((id) => gone.has(id))) detachRegion(it, canvas.els.get(it.id)?.regionPath);
    }, { select: [...made.values()].map((it) => it.id) });
    const one = made.size === 1 ? [...made.values()][0] : null;
    announce(!one ? `${made.size} fused groups are ordinary objects now` : one.type === "group" ? `It's ${one.items.length} ordinary objects in a group now`
      : "It's one ordinary shape now");
  },
  // The Fuse panel's Copy look and Paint look: the fused group's, also from inside it
  copyFuse(paint = false) {
    const g = this.fuseNow()?.groups[0];
    if (!g) return;
    if (paint) this.formatPainter(false, g); else this.copyStyle(g);
    inspector.render();   // (Paste look comes up)
  },
  pasteFuse() {
    const now = this.fuseNow();
    if (now?.groups.length) this.pasteStyle(now.groups.map((g) => g.id));
  },
  // Grid layout (gridlayout.js): the selected objects grouped into rows and columns that reflow;
  // attached panel labels stay outside, with their panels
  gridLayout() {
    const parts = store.selected().filter((it) => !it.attach);
    if (parts.length < 2) return announce("Select two or more panels to lay out in a grid");
    const ids = new Set(parts.map((it) => it.id));
    const g = { id: uid("it"), type: "group", name: "", items: [], grid: gridFor(parts) };
    store.update("Grid layout", (doc) => {
      const items = store.container(doc);
      const top = Math.max(...items.map((it, i) => (ids.has(it.id) ? i : -1)));
      g.items = items.filter((it) => ids.has(it.id));
      const rest = items.filter((it) => !ids.has(it.id) || it === items[top]);
      rest.splice(rest.indexOf(items[top]), 1, g);
      items.splice(0, items.length, ...rest);
    }, { select: [g.id] });
    const rows = Math.ceil(parts.length / g.grid.cols);
    announce(`Laid out ${parts.length} panels in ${rows} row${rows === 1 ? "" : "s"} of up to ${g.grid.cols}; `
      + "set the columns and gaps in its Arrange tab");
  },
  // Equations (equations.py): LaTeX maths drawn by matplotlib as a PDF and an SVG with real text,
  // placed as a picture that keeps its maths (picture.equation {tex, size, font, family, color})
  async addEquation() {
    const tex = await panels.promptDialog("New equation", "Maths, written as in LaTeX", "",
      "For example: \\frac{\\Delta F}{F_0} or \\mathrm{OD}_{600}");
    if (!tex?.trim()) return;
    const spec = { tex: tex.trim(), size: this.prefs.text?.size || 6, font: "figure", family: this.prefs.text?.font || "Helvetica",
      color: "#000000" };
    const res = await rpc("make_equation", spec);
    if (res.error) return panels.reportDialog("This maths can't be drawn", [res.error]);
    const r = canvas.stage.getBoundingClientRect(), [cx, cy] = canvas.toPage(r.width / 2, r.height / 2);
    const [w, hh] = res.asset.size_pt;
    const pic = { id: uid("it"), type: "picture", name: "", asset: res.id, page_index: 0, frame: [cx - w / 2, cy - hh / 2, w, hh],
      crop: [0, 0, 0, 0], rot: 0, flip_h: false, flip_v: false, opacity: 1, source: "auto", equation: spec };
    store.update("Add equation", (doc) => {
      doc.assets[res.id] = res.asset;
      store.container(doc).push(pic);
    }, { select: [pic.id] });
    announce("Added the equation: change its maths, size or font in its Picture tab, or double-click it");
  },
  // Its maths, size, font or colour changed: drawn again, at the same place and scale
  async updateEquation(id, patch) {
    const it = store.item(id);
    if (!it?.equation) return;
    const spec = { ...it.equation, ...patch }, res = await rpc("make_equation", spec);
    if (res.error) return panels.reportDialog("This maths can't be drawn", [res.error]);
    const old = store.doc.assets[it.asset], k = it.frame[2] / Math.max(old.size_pt[0], 1e-9), [w, hh] = res.asset.size_pt;
    store.update("Change equation", (doc) => {
      doc.assets[res.id] = res.asset;
      const p = findDeep(doc.pages[store.pageIndex].items, id);
      p.asset = res.id;
      p.equation = spec;
      p.frame = [p.frame[0], p.frame[1], w * k, hh * k];
      p.crop = [0, 0, 0, 0];
    });
  },
  async editEquation(id = store.selected()[0]?.id) {
    const it = store.item(id);
    if (!it?.equation) return announce("Select an equation");
    const tex = await panels.promptDialog("Edit equation", "Maths, written as in LaTeX", it.equation.tex);
    if (tex?.trim() && tex.trim() !== it.equation.tex) await this.updateEquation(id, { tex: tex.trim() });
  },
  // Elbow connectors: lines in level and upright stretches, their corners worked out from their
  // ends (canvas.elbowRoute), or straight again
  setRoute(route) {
    const lines = store.selected().filter((it) => it.type === "line");
    if (!lines.length) return announce("Select a line or arrow");
    store.update(route === "elbow" ? "Elbow connector" : "Straight line", (doc) => {
      for (const l of lines) {
        const it = findDeep(doc.pages[store.pageIndex].items, l.id);
        it.points = [it.points[0], it.points[it.points.length - 1]];
        delete it.curve;
        delete it.elbow;
        if (route === "elbow") it.route = "elbow";
        else delete it.route;
      }
    });
    announce(route === "elbow" ? "An elbow connector now: drag the handle on its middle stretch to move it" : "A straight line now");
  },
  // Ready-made shapes as freeform shapes of the same outline (resolve.shape_to_custom), their
  // points then editable (pen.js)
  async makeEditable() {
    const shapes = store.selected().filter((it) => it.type === "shape" && !it.textbox && it.geom !== "custom" && it.geom !== "region");
    if (!shapes.length) return announce("Select a shape to make editable");
    const made = await Promise.all(shapes.map((it) => rpc("shape_to_custom", it)));
    store.update("Make editable shape", (doc) => {
      const items = doc.pages[store.pageIndex].items;
      for (const m of made) {
        const old = findDeep(items, m.id);
        if (old) { for (const k of Object.keys(old)) delete old[k]; Object.assign(old, m); }
      }
    });
    if (made.length === 1) canvas.startPointEdit(made[0].id);
    else announce(`Made ${made.length} shapes editable: double-click one to edit its points`);
  },
  // Symbols (symbols.js): the selected objects made one symbol, used again by copying its copy
  makeSymbol() {
    const sel = store.selected();
    if (!sel.length) return announce("Select the objects to make a symbol of");
    if (!sel.every(canHold)) return announce("A symbol can hold shapes, lines, text and brackets, not pictures");
    const { sym, copy } = makeSymbol(store.doc, sel);
    const ids = new Set(sel.map((it) => it.id));
    store.update("Make symbol", (doc) => {
      doc.symbols = [...(doc.symbols || []), sym];
      const items = store.container(doc), top = Math.max(...items.map((it, i) => (ids.has(it.id) ? i : -1)));
      const rest = items.filter((it) => !ids.has(it.id) || it === items[top]);
      rest.splice(rest.indexOf(items[top]), 1, copy);
      items.splice(0, items.length, ...rest);
    }, { select: [copy.id] });
    announce(`Made ${sym.name}: copy it to use it again, and double-click any copy to change them all`);
  },
  // Editing in place: the copy becomes a group of the symbol's objects, worked on inside it;
  // leaving the group puts them back in the symbol
  editSymbol(id = store.selected()[0]?.id) {
    const copy = id && store.item(id), sym = copy?.type === "symbol" && symbolOf(store.doc, copy.symbol);
    if (!sym) return announce("Select a copy of a symbol to edit it");
    const g = editGroup(copy, sym);
    store.scope = [...store.scope, g.id];   // inside it from the start, so it isn't put back at once
    store.update("Edit symbol", (doc) => {
      const items = store.container(doc), i = items.findIndex((it) => it.id === id);
      items.splice(i, 1, g);
    }, { select: [] });
    canvas.markScope();
    const n = copiesOf(store.doc, sym.id).length + 1;
    announce(`Editing ${sym.name} at its own size; ${n === 1 ? "its copy changes" : `all ${n} copies change`} when you leave (Escape)`);
  },
  breakSymbol() {
    const copies = store.selected().filter((it) => it.type === "symbol" && symbolOf(store.doc, it.symbol));
    if (!copies.length) return announce("Select a copy of a symbol");
    const out = [];
    store.update("Break link to symbol", (doc) => {
      const items = store.container(doc);
      for (const c of copies) {
        const parts = placedItems(c, symbolOf(doc, c.symbol));
        const g = parts.length === 1 ? parts[0] : { id: uid("it"), type: "group", name: c.name || "", items: parts };
        items.splice(items.findIndex((it) => it.id === c.id), 1, g);
        out.push(g.id);
      }
    }, { select: out });
    announce(copies.length === 1 ? "It's its own objects now, no longer changing with the symbol" : `Broke ${copies.length} links`);
  },
  placeSymbol(id) {
    const sym = symbolOf(store.doc, id);
    if (!sym) return;
    const r = canvas.stage.getBoundingClientRect(), [cx, cy] = canvas.toPage(r.width / 2, r.height / 2);
    const copy = { id: uid("it"), type: "symbol", symbol: id, name: "", frame: [cx - sym.size[0] / 2, cy - sym.size[1] / 2, ...sym.size],
      rot: 0, flip_h: false, flip_v: false };
    store.update("Place symbol", (doc) => store.container(doc).push(copy), { select: [copy.id] });
    announce(`Placed a copy of ${sym.name}`);
  },
  renameSymbol(id, name) {
    store.update("Rename symbol", (doc) => { const sym = symbolOf(doc, id); if (sym) sym.name = name; });
  },
  deleteSymbol(id) {
    if (copiesOf(store.doc, id).length) return announce("Delete or break the symbol's copies first");
    store.update("Delete symbol", (doc) => { doc.symbols = (doc.symbols || []).filter((x) => x.id !== id); });
  },
  stopGrid() {
    const grids = store.selected().filter((it) => it.grid);
    if (!grids.length) return announce("Select a grid layout");
    store.update("Stop grid layout", (doc) => { for (const g of grids) delete findDeep(doc.pages[store.pageIndex].items, g.id).grid; });
    announce("It's an ordinary group now: the panels stay where they are");
  },
  ungroup() {
    const groups = store.selected().filter((it) => it.type === "group");
    if (!groups.length) return;
    const childIds = [];
    store.update("Ungroup", (doc) => {
      const items = store.container(doc);
      for (const g of groups) {
        const i = items.findIndex((it) => it.id === g.id);
        if (isCallout(items[i])) { childIds.push(...this.ungroupCallout(items, items[i])); continue; }
        const gg = items[i];
        if (isTabbed(gg)) { childIds.push(...this.ungroupTabs(doc, items, gg)); continue; }
        items.splice(i, 1, ...gg.items);
        childIds.push(...gg.items.map((c) => c.id));
      }
    }, { select: childIds });
    announce("Ungrouped");
  },
  // Lock or hide the selection (hidden objects leave the selection)
  setFlag(flag, on) {
    const ids = new Set(store.selection);
    if (!ids.size) return;
    const label = flag === "locked" ? (on ? "Lock" : "Unlock") : (on ? "Hide" : "Show");
    store.update(label, (doc) => {
      for (const id of ids) {
        const it = findDeep(doc.pages[store.pageIndex].items, id);
        if (it) it[flag] = on;
      }
    }, flag === "hidden" && on ? { select: [] } : {});
    const n = `${ids.size} object${ids.size === 1 ? "" : "s"}`;
    announce({ Lock: `Locked ${n} in place`, Unlock: `Unlocked ${n}`, Hide: `Hid ${n}; the Objects list shows them again`,
      Show: `Showing ${n}` }[label]);
  },

  // Right-click menus ------------------------------------------------------------------------

  // One menu line for a command: its label and shortcut
  menuEntry(name, opts = {}) {
    const c = this.commands[name];
    // (what follows a colon describes the command for command search: "Grid layout: put the…")
    return { label: c.label.split(": ")[0], keys: c.keys, run: () => this.run(name), ...opts };
  },
  // What's on the clipboard, for the menus' Paste lines ({} if it can't be told)
  async clipboardKinds() {
    await this.copying;
    try { return await rpc("clipboard_kinds", this.clipboardCount ?? null); } catch { return {}; }
  },
  // Paste, and Paste as picture when a plain paste would take the text (or PowerPoint's slides or
  // shapes, as objects) instead of the picture
  pasteEntries(clip, at) {
    const both = (clip.text || clip.slides || clip.shapes) && clip.picture && !clip.files && !clip.objects && !clip.own;
    return [this.menuEntry("paste", { run: () => this.paste("auto", at) }),
      both && { label: "Paste as picture", run: () => this.paste("picture", at) }];
  },
  // For the selected objects
  objectMenu(clip = {}, at = null) {
    const c = (name, opts) => this.menuEntry(name, opts);
    const sel = store.selected(), one = sel.length === 1 ? sel[0] : null;
    const locked = sel.length > 0 && sel.every((it) => it.locked);
    const asset = one?.type === "picture" ? store.doc.assets[one.asset] : null, tip = this.copyNote(sel);
    const tab = canvas.pickedTab();
    if (tab) return this.tabMenu(tab, clip, at);
    return [
      c("cut", { tip }), c("copy", { tip }), ...this.pasteEntries(clip, at), c("duplicate"), c("delete"),
      "-",
      { label: "Select same", disabled: !sel.length, items: SAME.map(([what, name]) => c(sameCommand(what), { label: name })) },
      c("copyStyle", { disabled: !sel.length }), c("pasteStyle", { disabled: !this.styleClipboard || locked }),
      "-",
      c("group", { disabled: sel.length < 2 }), c("ungroup", { disabled: !sel.some((it) => it.type === "group") }),
      c("fuseOutlines", { disabled: !this.fuseNow(), checked: !!this.fuseNow()?.on }),
      this.fuseNow()?.on && c("fusePermanent"),
      sel.some((it) => it.inset || it.zoom || it.zoomline) ? c("zoomToCallout") : c("makeCallout", { disabled: !sel.some((it) => !it.locked && !isCallout(it)) }),
      this.calloutNow() && this.calloutHasOutline() && c("calloutCut", { label: "Leave out lines…" }),
      c("titleTab", { disabled: !sel.some((it) => !it.locked) }), sel.length + (one?.items?.length || 0) > 1 && !this.tabsNow() && c("makeTitleTab"),
      c("gridLayout", { disabled: sel.filter((it) => !it.attach).length < 2 }),
      "-",
      c("bringToFront"), c("bringForward"), c("sendBackward"), c("sendToBack"),
      { label: "Rotate and flip", disabled: !this.turnable(sel).length,
        items: [c("rotateRight90"), c("rotateLeft90"), c("resetAngle", { disabled: !this.turnedGroup() }), "-", c("flipHorizontal"), c("flipVertical")] },
      "-",
      { label: "Lock position", checked: locked, run: () => this.setFlag("locked", !locked) },
      { label: "Hide", run: () => this.setFlag("hidden", true) },
      "-",
      one?.equation && { label: "Edit equation", keys: "Enter", run: () => this.editEquation(one.id) },
      one?.type === "picture" && { label: "Crop picture", keys: one.equation ? null : "Enter", run: () => canvas.startCrop(one.id) },
      one?.type === "picture" && !one.inset && one.part !== "copy" && !one.equation && { label: "Crop to aspect ratio", items: ratioEntries(one.id, () => panels.askRatio()) },
      drawnPair().pic && c("cropToDrawnShape", { label: "Crop to shape drawn over it" }),
      one?.type === "picture" && c("replacePicture", { label: "Replace picture…" }),
      asset?.variants[asset.primary]?.src && c("revealPicture"),
      ...this.fileEntries(sel),
      one?.type === "picture" && hiddenOf(one).length > 0 && c("restorePlotText"),
      one && liftedFrom(one) && c("putBackText"),
      one?.geom === "custom" && { label: "Edit points", keys: "Enter", run: () => canvas.startPointEdit(one.id) },
      one?.type === "shape" && !one.textbox && !["custom", "region", "arc"].includes(one.geom) && c("makeEditable"),
      one?.type === "shape" && one.geom !== "region" && { label: "Edit text", keys: one.geom === "custom" ? null : "Enter", run: () => canvas.startEdit(one.id) },
      one?.geom === "region" && { label: "Make an ordinary shape", run: () => this.detachArea() },
      one?.type === "line" && (one.start_link || one.end_link) && { label: "Detach the ends", run: () => this.detachEnds() },
      one?.type === "line" && c("elbowConnector", { label: "Elbow connector", checked: one.route === "elbow" }),
      one?.attach && c("detachLabel", { label: "Detach from its panel" }),
      one?.type === "symbol" && { label: "Edit symbol", keys: "Enter", run: () => this.editSymbol(one.id) },
      one?.type === "symbol" && c("breakSymbol"),
      sel.length > 0 && sel.every(canHold) && !one?.editing_symbol && c("makeSymbol"),
      one?.textbox && !one.attach && this.labelPanel(one) && c("attachLabel", { label: "Attach to the panel it's on" }),
      one?.type === "group" && { label: "Edit inside the group", keys: "Enter", run: () => canvas.enterGroup(one.id) },
    ];
  },
  // Copy file name and Copy file path for the pictures selected (in groups too): "names" for
  // several files; the path greyed out, saying why, when none has a file on disk
  fileEntries(sel) {
    const pics = picturesIn(sel);
    if (!pics.length) return [];
    const assets = [...new Set(pics.map((it) => it.asset))].map((id) => store.doc.assets[id]).filter(Boolean);
    const many = assets.length > 1, onDisk = assets.some(fileOf);
    return [this.menuEntry("copyFileName", { label: many ? "Copy file names" : "Copy file name" }),
      this.menuEntry("copyFilePath", { label: many ? "Copy file paths" : "Copy file path", disabled: !onDisk,
        note: onDisk ? null : "stored in the document only" })];
  },
  // For the page itself, where nothing was under the pointer
  pageMenu(clip = {}, at = null) {
    const c = (name, opts) => this.menuEntry(name, opts);
    const show = (name, pref, label) => c(name, { label, checked: !!this.prefs[pref] });
    return [
      store.scope.length && { label: "Leave the group", keys: "Escape", run: () => { store.exitGroup(); announce("Left the group"); } },
      store.scope.length && "-",
      ...this.pasteEntries(clip, at), c("selectAll"), c("refreshAll"),
      "-",
      c("insertPicture", { label: "Insert picture…" }), c("fitPage"),
      "-",
      show("toggleRulers", "show_rulers", "Rulers"), show("toggleGrid", "show_grid", "Grid"),
      show("toggleGuides", "show_guides", "Guides"), show("toggleSnap", "snap", "Snap"),
      "-",
      show("togglePageEdge", "show_page_edge", "Page edge"), show("toggleDimOffPage", "dim_off_page", "Dim off the page"),
      c("togglePreview", { label: "Preview", checked: !!canvas.preview }),
    ];
  },
  // Show a menu once the clipboard has been looked at (entries(clip) builds it); a newer menu
  // asked for in the meantime wins
  async showMenu(entries, x, y, returnFocus) {
    const ask = (this._menuAsk = (this._menuAsk || 0) + 1);
    const clip = await this.clipboardKinds();
    if (ask === this._menuAsk) contextMenu.show(entries(clip), x, y, returnFocus);
  },
  // A right-click on the page: like PowerPoint, an object outside the selection becomes the
  // selection, and empty page clears it. Paste puts things where it was clicked
  contextMenuAt(x, y) {
    const r = canvas.stage.getBoundingClientRect();
    const p = canvas.toPage(x - r.left, y - r.top);
    const hit = canvas.itemAt(p), tab = canvas.tabAt(p);
    // A guide has a menu of its own, over objects too (canvas.guideOver)
    const guide = canvas.guideOver([x - r.left, y - r.top], hit);
    if (guide) return this.guideMenu(guide.axis, guide.index, x, y);
    if (tab && !(store.selection.length > 1 && store.selection.includes(tab.g.id))) canvas.takeTab(tab);
    else if (canvas.dropTab()) { /* the frame, not the tab in hand */ } else if (!hit) store.select([]);
    else if (!store.selection.includes(hit.id)) store.select([hit.id]);
    return this.showMenu((clip) => (hit || tab ? this.objectMenu(clip, p) : this.pageMenu(clip, p)), x, y, canvas.stage);
  },
  // A guide's menu, from a right-click on it or on its mark on a ruler: remove it, remove all the
  // page's guides, or hide them
  guideMenu(axis, index, x, y) {
    contextMenu.show([
      { label: "Remove guide", run: () => canvas.removeGuide(axis, index) },
      { label: "Remove all guides", run: () => canvas.removeAllGuides() },
      "-",
      { label: "Hide guides", keys: this.commands.toggleGuides.keys, run: () => this.run("toggleGuides") },
    ], x, y, canvas.stage);
  },
  // An object's menu from the Objects list
  objectListMenu(x, y) {
    const alt = isMac ? "⌥" : "Alt+";
    return this.showMenu((clip) => [...this.objectMenu(clip), "-",
      { label: "Move into the group above", keys: `${alt}→`, disabled: !this.groupAbove(), run: () => this.moveIntoGroupAbove() },
      { label: "Move out of the group", keys: `${alt}←`, disabled: !store.scope.length, run: () => this.moveOutOfGroup() },
    ], x, y, panels.layerList);
  },
  // The menu key or Shift+F10: the menu for what has the focus, beside it
  keyboardMenu(target) {
    const below = (el) => { const r = el.getBoundingClientRect(); return [r.left + 12, r.bottom - 4]; };
    if (panels.pageList.contains(target)) {
      const li = panels.pageList.children[store.pageIndex];
      if (li) panels.pageMenu(store.pageIndex, ...below(li));
      return;
    }
    const row = store.selection.length && document.getElementById(`layer-opt-${store.selection[store.selection.length - 1]}`);
    if (panels.layerList.contains(target) && row) return this.objectListMenu(...below(row));
    const sr = canvas.stage.getBoundingClientRect(), b = itemsBBox(store.selected());
    if (b) {
      // Under the selection's bottom-left corner, kept inside the view
      const [x, y] = canvas.toScreen(b[0], b[3]);
      return this.showMenu((clip) => this.objectMenu(clip), sr.left + Math.min(Math.max(x, 8), sr.width - 8),
        sr.top + Math.min(Math.max(y + 4, 8), sr.height - 8), canvas.stage);
    }
    store.select([]);
    return this.showMenu((clip) => this.pageMenu(clip), sr.left + sr.width / 2, sr.top + sr.height / 2, canvas.stage);
  },
  detachEnds() {
    const it = store.selected()[0];
    if (!it || it.type !== "line") return;
    store.update("Detach", (doc) => {
      const l = findDeep(doc.pages[store.pageIndex].items, it.id);
      delete l.start_link;
      delete l.end_link;
    });
    announce("Detached: the line's ends no longer follow other objects");
  },
  deleteSelection() {
    const tab = canvas.pickedTab();
    if (tab) return tab.g.locked ? announce("It’s locked") : this.removeTab(tab.it.id);
    const ids = new Set(store.selection);
    if (!ids.size) return;
    const asked = ids.size;
    // An area fill goes too once none of its lines and shapes are left
    // (the lines may be inside a group or a callout that's deleted, and the fill in a group that isn't)
    const going = idsWithin(store.selected()), left = (id) => !going.has(id) && findDeep(store.items(), id);
    const fills = new Set(allRegions(store.items()).filter((it) => !going.has(it.id) && (it.region?.items || []).some((id) => going.has(id)) && !it.region.items.some(left)).map((it) => it.id));
    for (const id of fills) ids.add(id);
    store.update("Delete", (doc) => {
      const items = store.container(doc);
      items.splice(0, items.length, ...items.filter((it) => !ids.has(it.id)));
      const drop = (list) => { for (let i = list.length - 1; i >= 0; i--) { if (fills.has(list[i].id)) list.splice(i, 1); else if (list[i].type === "group") drop(list[i].items); } };
      if (fills.size) drop(doc.pages[store.pageIndex].items);
    }, { select: [] });
    announce(`Deleted ${asked} object${asked === 1 ? "" : "s"}${ids.size > asked ? ", and the area fills between them" : ""}`);
  },
  // Area fills: click inside a space lines and shapes enclose. The fill goes behind them and
  // follows them when they move or change shape
  async fillArea(p) {
    let found = null;
    try { found = await rpc("region_at", store.items(), p); } catch (err) { console.error(err); }
    if (!found) return announce("Nothing encloses that spot: lines and shapes have to close an area round it");
    const fill = { id: uid("it"), type: "shape", geom: "region", name: "", region: { items: found.items, seed: found.seed },
      frame: found.frame, rot: 0, stroke: null, fill: { color: "#d9d9d9", opacity: 1 } };
    store.update("Fill area", (doc) => {
      const items = store.container(doc);
      const holds = (it, id) => it.id === id || (it.type === "group" && it.items.some((c) => holds(c, id)));
      const at = Math.min(...found.items.map((id) => items.findIndex((it) => holds(it, id))).filter((i) => i >= 0));
      items.splice(Number.isFinite(at) ? at : items.length, 0, fill);
    }, { select: [fill.id] });
    canvas.setTool("select");
    announce("Filled the area. It follows its lines and shapes when they move; choose its colour in the Style tab");
  },
  // Panel labels (labels.js): the picture or group a text box is on or near, to attach it to
  labelPanel(it) {
    const items = store.scopeItems();
    return it?.frame && items.includes(it) ? panelAt(items, middle(it.frame), { label: it }) : null;
  },
  attachLabel() {
    const it = store.selected()[0], panel = this.labelPanel(it);
    if (!it?.textbox) return announce("Select a panel label (or another text box) to attach");
    if (!panel) return announce("Move the label onto or next to a picture or group first");
    store.update("Attach label", (doc) => { findDeep(doc.pages[store.pageIndex].items, it.id).attach = { to: panel.id }; });
    announce(`The label stays with ${itemLabel(panel, store.doc)} now`);
  },
  detachLabel() {
    const sel = store.selected().filter((it) => it.attach);
    if (!sel.length) return announce("Select a label attached to a panel");
    store.update("Detach label", (doc) => { for (const it of sel) delete findDeep(doc.pages[store.pageIndex].items, it.id).attach; });
    announce(sel.length === 1 ? "Detached: the label stays where it is when its panel moves" : `Detached ${sel.length} labels`);
  },
  // An area fill as an ordinary shape of its area as it is now, no longer following its lines
  detachArea() {
    const it = store.selected()[0];
    if (it?.geom !== "region") return;
    const path = canvas.els.get(it.id)?.regionPath;
    if (!path) return announce("This area fill encloses nothing at the moment");
    store.update("Make an ordinary shape", (doc) => { detachRegion(findDeep(doc.pages[store.pageIndex].items, it.id), path); });
    announce("It's an ordinary shape now and stays where it is when the lines move");
  },
  copy(cut = false) {
    if (panels.pageList?.contains(document.activeElement)) return this.copyPages(cut);   // (the Pages list has the keys)
    if (canvas.pickedTab()) return this.copyTab(cut);
    const sel = store.selected();
    if (!sel.length) return;
    const assets = {};
    const walk = (items) => items.forEach((it) => {
      if (it.type === "group") walk(it.items);
      if (it.type === "picture") assets[it.asset] = store.doc.assets[it.asset];
    });
    walk(sel);
    this.clipboard = { items: clone(sel), assets: clone(assets), page: store.page().id };
    this.toClipboard(store.pageIndex, sel.map((it) => it.id));
    if (cut) this.deleteSelection();
    announce(`${cut ? "Cut" : "Copied"} ${sel.length} object${sel.length === 1 ? "" : "s"}`);
  },
  // The selected pages copied (cut: then deleted), for Paste here or in another mosaic window,
  // which puts them after its page showing. On the system clipboard as mosaic's own copy, as
  // objects are
  copyPages(cut = false) {
    const indices = store.selectedPages(), n = indices.length;
    this.clipboard = this.pagesPacket(indices);
    this.toClipboard(indices[0], null);
    const what = n === 1 ? `page ${store.doc.pages[indices[0]].name}` : `${n} pages`;
    if (cut) this.deletePages(indices, false);   // (no question: they're on the clipboard, and Undo brings them back)
    announce(`${cut ? "Cut" : "Copied"} ${what}`);
  },
  // The copy just made (this.clipboard) onto the system clipboard, for other mosaic windows and
  // other apps: mosaic writes it itself with what other apps take (PowerPoint shapes, PDF, SVG,
  // PNG: of the objects `ids` of page `pageIndex`, or of that page when ids is null), drawn
  // when an app asks (copyout.py). Where it can't (Linux), its own copy goes as text through the
  // web view, as before. The clipboard's change count afterwards tells a paste whether this copy
  // is still the newest thing there. (The document goes as it is now, before a Cut deletes.)
  toClipboard(pageIndex, ids) {
    const packet = this.clipboard;
    const asText = () => {
      const text = "mosaic:" + JSON.stringify(packet);
      return Promise.resolve(navigator.clipboard?.writeText(text)).catch(() => {}).then(() => rpc("clipboard_copied", text));
    };
    this.clipboardCount = null;
    const written = this.info?.clipboard_writes
      ? rpc("clipboard_copy", packet, store.doc, pageIndex, ids, store.path || null).catch(() => null).then((n) => n ?? asText())
      : asText();
    this.copying = written.then((n) => { if (this.clipboard === packet) this.clipboardCount = n; }).catch(() => {});
  },
  // What Copy says of plots other apps get from another copy than the page shows (none where other
  // apps get nothing of a copy: Linux)
  copyNote(items, opts) {
    return this.info?.clipboard_writes ? copiedCopyNote(items, opts) : "";
  },
  // Copied pages pasted: after the page showing, selected
  pastePages(clip) {
    this.addFigurePages(clip, { list: true, pageAt: store.pageIndex + 1 });
  },
  // Paste what's newest on the clipboard: objects copied here or in another document, files
  // copied in the Finder or Explorer (linked, as when dropped), a picture, or text as a text box.
  // mode "picture" takes the picture even when there's text too; at: where (top-left) on the page,
  // else the middle of the view
  async paste(mode = "auto", at = null) {
    await this.copying;   // a copy just made is on the clipboard first
    let r;
    try { r = await rpc("clipboard_paste", mode, this.clipboardCount ?? null, store.path || null); } catch { r = { kind: "unavailable" }; }
    const centred = ([w, h]) => {
      if (at) return at;
      const sr = canvas.stage.getBoundingClientRect(), [cx, cy] = canvas.toPage(sr.width / 2, sr.height / 2);
      return [cx - w / 2, cy - h / 2];
    };
    const sizeOf = (asset) => (asset.page_sizes ? asset.page_sizes[0] : asset.size_pt);
    if (r.kind === "own" && this.clipboard?.pages) return this.pastePages(this.clipboard);
    if (r.kind === "own" && this.clipboard) return this.pasteObjects(this.clipboard);
    if (r.kind === "objects" && r.clip?.pages) return this.pastePages(r.clip);
    if (r.kind === "objects") return this.pasteObjects(r.clip);
    if (r.kind === "slides" || r.kind === "shapes") return this.fromPowerPoint(r, { at }, "Paste");
    if (r.kind === "files") {
      const first = r.results.find((x) => !x.error);
      return this.placeResults(r.results, first ? centred(sizeOf(first.asset)) : at, "linked");
    }
    if (r.kind === "picture") return this.placeResults([r], centred(sizeOf(r.asset)), "stored in the document");
    if (r.kind === "text") return this.pasteText(r.paragraphs, at);
    if (r.kind === "unavailable") {
      // No system clipboard to read here: mosaic's own copies only
      let clip = this.clipboard;
      try {
        const text = await navigator.clipboard?.readText();
        if (text?.startsWith("mosaic:")) clip = JSON.parse(text.slice("mosaic:".length));
      } catch { /* not readable: the copy made in this window */ }
      if (clip) return this.pasteObjects(clip);
    }
    announce(mode === "picture" ? "There's no picture on the clipboard" : "Nothing to paste");
  },
  // A picture here already keeps its file as it is now: one copied before its plot was saved again
  // (or in another document, at another version) comes in as a picture of its own, as copied, and
  // if it's linked takes the new file as any linked picture does
  pasteObjects(clip) {
    if (clip.items.length === 1 && clip.items[0].tab) return this.pasteTab(clip.items[0], clip.line);
    const items = copyItems(clip.items), assets = {}, renamed = {};
    for (const [id, a] of Object.entries(clip.assets || {})) {
      const here = store.doc.assets[id];
      if (here && String(fileVersion(here)) === String(fileVersion(a))) continue;
      if (here) renamed[id] = uid("as");
      assets[renamed[id] || id] = clone(a);
    }
    const rename = (list) => list.forEach((it) => {
      if (it.type === "group") rename(it.items);
      else if (it.type === "picture" && renamed[it.asset]) it.asset = renamed[it.asset];
    });
    rename(items);
    const offset = clip.page === store.page().id ? 10 : 0;
    store.update("Paste", (doc) => {
      Object.assign(doc.assets, assets);
      for (const it of items) {
        if (offset) shiftItem(it, clone(it), offset, offset);
        store.container(doc).push(it);
      }
    }, { select: items.map((i) => i.id) });
    clip.page = store.page().id;
    announce(`Pasted ${items.length} object${items.length === 1 ? "" : "s"}`);
  },
  // Pasted text: a text box in the default font and size, keeping bold, italic and line breaks.
  // Long paragraphs wrap in a box 60% of the page wide; short ones size the box to the text
  pasteText(paragraphs, at) {
    const d = canvas.defaults || {};
    const base = { font: d.text?.font || "Helvetica", size: d.text?.size || 6, color: "#000000", kern: true };
    const paras = paragraphs.map((runs) => ({ align: "l",
      runs: (runs.length ? runs : [{ t: "" }]).map((r) => ({ ...base, t: r.t, bold: !!r.bold, italic: !!r.italic })) }));
    const longest = Math.max(0, ...paragraphs.map((runs) => runs.reduce((n, r) => n + r.t.length, 0)));
    const wrap = longest > 80, w = wrap ? Math.round(store.page().width * 0.6) : 10;
    let [x, y] = at || [];
    if (!at) {
      const sr = canvas.stage.getBoundingClientRect();
      [x, y] = canvas.toPage(sr.width / 2, sr.height / 2);
      if (wrap) x -= w / 2;
    }
    const item = { id: uid("it"), type: "shape", geom: "rect", textbox: true, stroke: null, fill: null, rot: 0,
      frame: [x, y, w, 10], text: { paragraphs: paras, insets: [0, 0, 0, 0], wrap, anchor: "t", autofit: "shape" } };
    store.update("Paste text", (doc) => store.container(doc).push(item), { select: [item.id] });
    announce(`Pasted text: ${paras.length} paragraph${paras.length === 1 ? "" : "s"}, in ${base.font} ${base.size} pt`);
  },
  // Duplicate, as in PowerPoint: the copy goes 10 pt down and right, but once a copy has been
  // moved, duplicating it again puts the next copy at that same offset from it
  duplicate() {
    if (canvas.pickedTab()) return this.duplicateTab();
    const sel = store.selected();
    if (!sel.length) return;
    let [dx, dy] = [10, 10];
    const last = this.lastDuplicate, ids = sel.map((it) => it.id);
    const from = last && last.copies.length === ids.length && last.copies.every((id) => ids.includes(id))
      ? last.originals.map((id) => store.item(id)).filter(Boolean) : [];
    if (from.length && from.length === last.originals.length) {
      const a = itemsBBox(from), b = itemsBBox(sel);
      if (a && b) [dx, dy] = [b[0] - a[0], b[1] - a[1]];
    }
    const items = copyItems(sel);
    for (const c of items) shiftItem(c, clone(c), dx, dy);
    store.update("Duplicate", (doc) => store.container(doc).push(...items), { select: items.map((i) => i.id) });
    this.lastDuplicate = { originals: ids, copies: store.selection.slice() };
    announce(`Duplicated ${items.length} object${items.length === 1 ? "" : "s"}`);
  },
  // Select Same (selectsame.js): the objects at the working level sharing that look with one of
  // the selected ones
  selectSame(what) {
    const [, name, noun] = SAME.find(([w]) => w === what);
    const sel = store.selected();
    if (!sel.length) { announce("Select an object first"); return; }
    const ids = sameAs(store.scopeItems(), sel, what);
    if (!ids) { announce(noun === "text" ? "Nothing selected has text" : `Nothing selected has a ${noun}`); return; }
    store.select(ids);
    announce(`${ids.length} object${ids.length === 1 ? "" : "s"} ${what === "kind" ? "of the same kind" : `with the same ${name.toLowerCase()}`} selected`);
  },
  // Styles: Copy style (⌘⇧C) takes the selected object's look; Paste style (⌘⇧V) puts it on
  // what's selected; the Format Painter takes it and paints it on the next object clicked
  copyStyle(src = canvas.pickedTab()?.it || store.selected()[0]) {
    const style = src && styleOf(src);
    if (!style) { announce("Select an object to copy its style"); return false; }
    this.styleClipboard = style;
    announce(`Copied the style of ${itemLabel(src, store.doc)}`);
    return true;
  },
  pasteStyle(ids = store.selection) {
    if (!this.styleClipboard) { announce("Copy a style first"); return; }
    const tab = ids === store.selection && canvas.pickedTab();
    if (tab) return this.pasteOnTab(tab.it.id);
    const targets = ids.map((id) => findDeep(store.items(), id)).filter((it) => it && !it.locked);
    if (!targets.length) return;
    store.update("Paste style", (doc) => {
      for (const t of targets) applyStyle(findDeep(doc.pages[store.pageIndex].items, t.id), this.styleClipboard);
    });
    announce(targets.length === 1 ? `Pasted the style onto ${itemLabel(findDeep(store.items(), targets[0].id), store.doc)}`
      : `Pasted the style onto ${targets.length} objects`);
  },
  // A click on the button paints once; a double-click keeps painting until Escape
  formatPainter(keep = false, src = undefined) {
    if (canvas.tool === "painter" && !keep) { canvas.setTool("select"); return; }
    if (!this.copyStyle(src)) return;
    this.painterKeeps = keep;
    canvas.setTool("painter");
    announce(keep ? "Click objects to paint the style on them; Escape stops" : "Click an object to paint the style on it");
  },
  // A click paints the object under it; Enter (from the keyboard) paints what's selected
  paintStyle(hit, keyboard = false) {
    if (keyboard) this.pasteStyle();
    else if (hit && !hit.locked) this.pasteStyle([hit.id]);
    if (!this.painterKeeps) canvas.setTool("select");
  },
  // Transform Again (⌘⇧D), as in Illustrator: the last move, resize or turn, done again to what's
  // selected now; a move made by Option-dragging a copy makes another copy
  noteTransform(t) { this.lastTransform = t; },
  transformAgain() {
    const t = this.lastTransform;
    let sel = store.selected().filter((it) => !it.locked);
    if (!t) { announce("Nothing to repeat yet: move, resize or rotate something first"); return; }
    if (!sel.length) return;
    if (t.kind === "move" && t.copy) {
      const items = copyItems(withRegionLines(sel));
      for (const c of items) shiftItem(c, clone(c), t.dx, t.dy);
      store.update("Transform again", (doc) => store.container(doc).push(...items),
        { select: items.slice(0, sel.length).map((i) => i.id) });
      announce(`Copied and moved ${lengthText(Math.hypot(t.dx, t.dy), this.prefs.units)} again`);
      return;
    }
    if (t.kind === "move") sel = withRegionLines(sel);
    else sel = t.kind === "rotate" ? this.turnable(sel) : sel.filter((it) => it.geom !== "region");
    if (!sel.length) return;
    store.update("Transform again", (doc) => {
      const page = doc.pages[store.pageIndex].items, items = sel.map((x) => findDeep(page, x.id));
      if (t.kind === "move") {
        detachMoved(items);
        for (const it of items) shiftItem(it, clone(it), t.dx, t.dy);
      } else if (t.kind === "rotate") {
        const mid = canvas.turnPoint(items);
        if (mid) canvas.turnTogether(page, items, t.angle, mid);
      } else if (t.kind === "resize" && t.together) {   // (a group or several objects resized as one: as one again)
        scaleTogether(items, t.sx, t.sy, t.anchor, { looks: t.looks,
          turned: turnedFrame(items, items.length === 1 ? groupTurn(items[0]) : 0, false) });
      } else if (t.kind === "resize") {
        for (const it of items) scaleItem(it, t.sx, t.sy, t.anchor);
      }
    });
    announce(t.kind === "move" ? `Moved ${lengthText(Math.hypot(t.dx, t.dy), this.prefs.units)} again`
      : t.kind === "rotate" ? `Turned ${Math.round(t.angle * 10) / 10} degrees again`
        : t.together ? `${resizedText(sel, t.sx, t.sy, t.looks)} again` : "Resized again");
  },
  // Curves --------------------------------------------------------------------------

  addPoint() {
    const it = store.selected()[0];
    if (!it || it.type !== "line") return;
    let best = 0, bestLen = -1;
    for (let i = 0; i < it.points.length - 1; i++) {
      const l = Math.hypot(it.points[i + 1][0] - it.points[i][0], it.points[i + 1][1] - it.points[i][1]);
      if (l > bestLen) { bestLen = l; best = i; }
    }
    const at = lineMidpoints(it)[best].at;
    store.update("Add point", (doc) => {
      const x = findDeep(doc.pages[store.pageIndex].items, it.id);
      x.points.splice(best + 1, 0, [at[0], at[1]]);
      if (!x.curve) x.curve = "smooth";
    });
    announce(`Added point ${best + 1}; move it in the panel or drag it on the page`);
  },
  straighten() {
    const it = store.selected()[0];
    if (!it || it.type !== "line" || it.points.length < 3) return;
    store.update("Make straight", (doc) => {
      const x = findDeep(doc.pages[store.pageIndex].items, it.id);
      x.points = [x.points[0], x.points[x.points.length - 1]];
    });
    announce("Made straight");
  },
  async shapeToCurve() {
    const it = store.selected()[0];
    if (!it || it.type !== "shape") return;
    const assets = {};
    for (const [id, a] of Object.entries(store.doc.assets)) assets[id] = { size_pt: a.size_pt, page_sizes: a.page_sizes };
    const line = await rpc("shape_to_curve", assets, it);
    store.update("Make editable curve", (doc) => {
      const items = store.container(doc);
      items[items.findIndex((x) => x.id === it.id)] = line;
    }, { select: [line.id] });
    announce(`Now a curve through ${line.points.length} points: drag them to reshape it`);
  },

  cycleSelection(back) {
    const items = store.scopeItems().filter((it) => !it.hidden);
    if (!items.length) return;
    const cur = items.findIndex((it) => it.id === store.selection[store.selection.length - 1]);
    const next = items[(cur + (back ? -1 : 1) + items.length) % items.length] || items[0];
    store.select([next.id]);
    announce(describeItem(next, store.doc));
  },

  // Pages ---------------------------------------------------------------------------

  // An empty page like this one: its size (and the standard or journal size it is), background and guides
  blankPageLike(cur, name) {
    return { id: uid("pg"), name, width: cur.width, height: cur.height, background: cur.background,
      ...(cur.preset ? { preset: { ...cur.preset } } : {}),
      guides: { x: [...(cur.guides?.x || [])], y: [...(cur.guides?.y || [])] }, items: [] };
  },
  addPage(copy = false) {
    const cur = store.page();
    if (copy && store.selectedPages().length > 1) return this.duplicatePages(store.selectedPages());
    // A new page starts with this page's size, background and guides
    const page = copy ? reidPage(clone(cur)) : this.blankPageLike(cur, `Page ${store.doc.pages.length + 1}`);
    if (copy) page.name = `${cur.name} copy`;
    store.update(copy ? "Duplicate page" : "Add page", (doc) => doc.pages.splice(store.pageIndex + 1, 0, page));
    store.setPage(store.pageIndex + 1);
    announce(`${copy ? "Duplicated" : "Added"} page ${store.pageIndex + 1}`);
  },
  // Several selected pages duplicated: the copies, in order, after the last of them, and selected
  duplicatePages(indices) {
    const copies = indices.map((i) => Object.assign(reidPage(clone(store.doc.pages[i])), { name: `${store.doc.pages[i].name} copy` }));
    const at = indices[indices.length - 1] + 1;
    store.update(`Duplicate ${copies.length} pages`, (doc) => doc.pages.splice(at, 0, ...copies));
    store.selectPages(copies.map((_, k) => at + k), at);
    announce(`Duplicated ${copies.length} pages as pages ${at + 1} to ${at + copies.length}`);
  },
  async deletePage() {
    if (store.selectedPages().length > 1) return this.deletePages(store.selectedPages());
    return this.deletePages([store.pageIndex]);
  },
  // Pages deleted, one undo step, asking first (`ask`) if any has something on it. All of them
  // leaves an empty page like the first, as a document always has a page
  async deletePages(indices, ask = true) {
    if (indices.length > 1) return this.deleteSeveralPages(indices, ask);
    if (indices[0] !== store.pageIndex) store.setPage(indices[0]);
    const name = store.page().name;
    if (ask && store.items().length && !(await panels.confirm("Delete page?", `Delete page “${name}” and everything on it? `
      + "You can undo this.", "Delete page"))) return;
    // A document always has a page: the only one gives way to an empty page like it
    if (store.doc.pages.length === 1) {
      const blank = this.blankPageLike(store.page(), "Page 1");
      store.update("Delete page", (doc) => { doc.pages.splice(0, 1, blank); store.selection = []; });
      store.setPage(0);
      return announce(`Deleted page ${name}; an empty page of the same size takes its place`);
    }
    const i = store.pageIndex;
    // Move to a page that still exists before anything redraws
    store.update("Delete page", (doc) => {
      doc.pages.splice(i, 1);
      store.pageIndex = Math.min(i, doc.pages.length - 1);
      store.selection = [];
    });
    store.setPage(store.pageIndex);
    announce(`Deleted page ${name}`);
  },
  async deleteSeveralPages(indices, ask) {
    const n = indices.length, full = indices.some((i) => store.doc.pages[i].items.length);
    if (ask && full && !(await panels.confirm(`Delete ${n} pages?`, `Delete the ${n} selected pages and everything on them? `
      + "You can undo this.", `Delete ${n} pages`))) return;
    const gone = new Set(indices), first = indices[0];
    const blank = n === store.doc.pages.length ? this.blankPageLike(store.doc.pages[first], "Page 1") : null;
    store.update(`Delete ${n} pages`, (doc) => {
      doc.pages = blank ? [blank] : doc.pages.filter((_, i) => !gone.has(i));
      store.pageIndex = Math.min(first, doc.pages.length - 1);
      store.selection = [];
    });
    store.setPage(store.pageIndex);
    announce(blank ? `Deleted ${n} pages; an empty page of the same size takes their place` : `Deleted ${n} pages`);
  },
  movePage(from, to) {
    if (from === to || to < 0 || to >= store.doc.pages.length) return;
    store.update("Move page", (doc) => { const [p] = doc.pages.splice(from, 1); doc.pages.splice(to, 0, p); });
    store.setPage(to);
  },
  // Pages dragged in the Pages list together: `place` is where among the pages left they go. The
  // page showing stays showing, and they stay selected
  movePages(indices, place) {
    if (indices.length === 1) return this.movePage(indices[0], place);
    const moving = new Set(indices), showing = store.page().id, ids = indices.map((i) => store.doc.pages[i].id);
    const order = (pages) => { const rest = pages.filter((_, i) => !moving.has(i)); rest.splice(place, 0, ...indices.map((i) => pages[i])); return rest; };
    if (order(store.doc.pages).some((p, i) => p !== store.doc.pages[i])) {   // (back where they were: nothing to undo)
      store.update(`Move ${indices.length} pages`, (doc) => { doc.pages = order(doc.pages); });
    }
    const at = (id) => store.doc.pages.findIndex((p) => p.id === id);
    store.selectPages(ids.map(at), ids.includes(showing) ? at(showing) : at(ids[0]));
  },
  fitPage() {
    // Use what the engine drew (strokes, arrowheads, text) where known, else the frames; objects
    // parked wholly off the page are left out, as from exports
    const page = store.page();
    const boxes = store.items().filter((it) => !it.hidden).map((it) => canvas.drawnBox(it))
      .filter((b) => b[2] > 0 && b[3] > 0 && b[0] < page.width && b[1] < page.height);
    if (!boxes.length) return;
    const b = [Math.min(...boxes.map((x) => x[0])), Math.min(...boxes.map((x) => x[1])),
      Math.max(...boxes.map((x) => x[2])), Math.max(...boxes.map((x) => x[3]))];
    // A journal figure keeps its column width; only the height is cropped (a journal that takes any
    // width, bioRxiv, is cropped all round and stays that journal's figure)
    const anyWidth = journalOf(page, this.info)?.any_width ? journalOf(page, this.info) : null;
    const journalPage = !!store.page().preset?.journal && !anyWidth;
    store.update(journalPage ? "Fit page height to content" : "Fit page to content", (doc) => {
      const p = doc.pages[store.pageIndex];
      if (journalPage) {
        for (const it of p.items) shiftItem(it, clone(it), 0, -b[1]);
        shiftGuides(p, 0, -b[1]);
        p.height = b[3] - b[1];
      } else {
        for (const it of p.items) shiftItem(it, clone(it), -b[0], -b[1]);
        shiftGuides(p, -b[0], -b[1]);
        p.width = b[2] - b[0];
        p.height = b[3] - b[1];
        if (anyWidth) p.preset = journalPreset(anyWidth, p.width); else delete p.preset;
      }
    });
    canvas.fit();
    announce(journalPage ? "Page height fitted to the content; the column width is kept"
      : "Page fitted to its content, with no margin");
  },
};

function dirOf(p) { return p ? p.replace(/[\\/][^\\/]*$/, "") : ""; }
const KEEP_QUIET = 10000;      // ms after the last change before unsaved work is kept (app.noteChange)
const KEEP_AT_LEAST = 60000;   // ms: kept this often too while changes go on without a pause
// The undo step of a picture updated from its linked file
const UPDATE_FROM_FILE = "Update from file";
const RESET_NOTE = ", uncropped (Restore previous adjustments, under its size, brings back its crop and scale)";
// Which version of its files a picture shows: its copies' (PDF, SVG, PNG…) content hashes, in a fixed order
function fileVersion(asset) { return Object.keys(asset.variants).sort().map((k) => asset.variants[k].sha256); }
function reidPage(p) { p.id = uid("pg"); p.items = copyItems(p.items); return p; }
// Another figure's pages, for this one (figure_pages: a mosaic document dropped), with new ids. What they
// use from that figure comes into doc too, only what they use (symbols' contents and styles'
// swatches included): pictures, symbols, swatches, text and object styles. One that's here
// already, the same, is shared; one whose id means something else here gets a new id
function figurePages(doc, got) {
  const pages = clone(got.pages), lists = {
    symbols: clone(got.symbols || []), swatches: clone(got.swatches || []),
    text_styles: clone(got.text_styles || []), object_styles: clone(got.object_styles || []),
  };
  const used = { assets: new Set(), symbols: new Set(), swatches: new Set(), text_styles: new Set(), object_styles: new Set() };
  const symbolById = new Map(lists.symbols.map((x) => [x.id, x]));
  const note = (o) => {
    if (Array.isArray(o)) return o.forEach(note);
    if (!o || typeof o !== "object") return;
    if (typeof o.swatch === "string") used.swatches.add(o.swatch);
    if (o.type === "picture" && o.asset) used.assets.add(o.asset);
    if (typeof o.object_style === "string") used.object_styles.add(o.object_style);
    if (o.runs && typeof o.style === "string") used.text_styles.add(o.style);   // a paragraph's text style
    if ((o.type === "scalebar" || o.type === "bracket") && typeof o.text_style === "string") used.text_styles.add(o.text_style);
    if (o.type === "symbol" && typeof o.symbol === "string" && !used.symbols.has(o.symbol)) {
      used.symbols.add(o.symbol);
      if (symbolById.has(o.symbol)) note(symbolById.get(o.symbol).items);
    }
    for (const v of Object.values(o)) note(v);
  };
  note(pages);
  for (const key of ["text_styles", "object_styles"]) for (const st of lists[key]) if (used[key].has(st.id)) note(st);
  const maps = {};
  const take = (key, list, mine, prefix) => {
    const map = new Map(), add = [];
    for (const x of list) {
      if (!used[key].has(x.id)) continue;
      const here = mine(x.id);
      if (here && JSON.stringify(here) === JSON.stringify(x)) continue;   // the same, here already
      const id = here ? uid(prefix) : x.id;
      if (id !== x.id) map.set(x.id, id);
      add.push(Object.assign(x, { id }));
    }
    maps[key] = map;
    return add;
  };
  const inDoc = (key) => (id) => (doc[key] || []).find((x) => x.id === id);
  const added = {
    swatches: take("swatches", lists.swatches, inDoc("swatches"), "sw"),
    text_styles: take("text_styles", lists.text_styles, inDoc("text_styles"), "ts"),
    object_styles: take("object_styles", lists.object_styles, inDoc("object_styles"), "os"),
    symbols: take("symbols", lists.symbols, inDoc("symbols"), "sym"),
  };
  const assets = take("assets", Object.entries(got.assets || {}).map(([id, a]) => ({ ...clone(a), id })), (id) => {
    const a = doc.assets[id];
    return a && { ...a, id };
  }, "as");
  const remap = (o) => {
    if (Array.isArray(o)) return o.forEach(remap);
    if (!o || typeof o !== "object") return;
    if (typeof o.swatch === "string" && maps.swatches.has(o.swatch)) o.swatch = maps.swatches.get(o.swatch);
    if (o.type === "picture" && maps.assets.has(o.asset)) o.asset = maps.assets.get(o.asset);
    if (o.type === "symbol" && maps.symbols.has(o.symbol)) o.symbol = maps.symbols.get(o.symbol);
    if (maps.object_styles.has(o.object_style)) o.object_style = maps.object_styles.get(o.object_style);
    if (o.runs && maps.text_styles.has(o.style)) o.style = maps.text_styles.get(o.style);
    if ((o.type === "scalebar" || o.type === "bracket") && maps.text_styles.has(o.text_style)) o.text_style = maps.text_styles.get(o.text_style);
    for (const v of Object.values(o)) remap(v);
  };
  remap(pages);
  for (const list of Object.values(added)) remap(list);
  for (const { id, ...a } of assets) doc.assets[id] = a;
  for (const [key, list] of Object.entries(added)) if (list.length) doc[key] = [...(doc[key] || []), ...list];
  return pages.map((p) => reidPage(p));
}
// A dropped file's bytes, base64 (the browser has no path to it)
function base64Of(file) {
  return new Promise((res) => {
    const r = new FileReader();
    r.onload = () => res(String(r.result).split(",")[1]);
    r.readAsDataURL(file);
  });
}

// Commands --------------------------------------------------------------------------------

const M = isMac ? "⌘" : "Ctrl+";
const S = isMac ? "⇧" : "Shift+";
const A = isMac ? "⌥" : "Alt+";
const REPO = "https://github.com/matthewwdavis/mosaic";
// The colour-vision previews, as View > Colour-Vision Preview lists them (canvas.COLOUR_VISION)
const VISION = [["normal", "Normal Vision"], ["deuteranopia", "Red-Green: Deuteranopia"], ["protanopia", "Red-Green: Protanopia"],
  ["tritanopia", "Blue-Yellow: Tritanopia"], ["greyscale", "Greyscale"]];
function cmd(label, run, keys = null, match = null, short = null) { return { label, run, keys, match, short }; }
// The pictures among objects, those in groups too (not equations: they have no file of their own)
function picturesIn(items, out = []) {
  for (const it of items) {
    if (it.type === "group") picturesIn(it.items, out);
    else if (it.type === "picture" && !it.equation) out.push(it);
  }
  return out;
}
// Words picked out with the pointer outside the page (a picture's file name in the Picture
// section, say): ⌘C copies them, as anywhere else, not the selected objects. Not once the page
// has been clicked since (it takes the focus)
function pickedText() {
  const sel = window.getSelection?.();
  if (!sel || sel.isCollapsed || !String(sel).trim() || document.activeElement === canvas.stage) return false;
  const at = sel.anchorNode?.nodeType === 1 ? sel.anchorNode : sel.anchorNode?.parentElement;
  return !!at && !canvas.stage.contains(at);
}
// Whether objects are the same to a millionth of a point (a frame mirrored about its own middle)
const sameShape = (a, b) => {
  const round = (k, v) => (typeof v === "number" ? Math.round(v * 1e6) / 1e6 : v);
  return JSON.stringify(a, round) === JSON.stringify(b, round);
};
// What a turn or flip of the selection left as it was, for its announcement
const leftOut = (sel, moved) => (moved.length < sel.length ? "; locked objects, area fills and scale bars stayed put" : "");
const mod = (e) => (isMac ? e.metaKey : e.ctrlKey);
const plain = (e) => !e.metaKey && !e.ctrlKey && !e.altKey;
const key = (k, { shift = false } = {}) => (e) => mod(e) && e.shiftKey === shift && !e.altKey && e.key.toLowerCase() === k;
const tool = (t, label, k, short) => cmd(label, () => canvas.setTool(t), k ? k.toUpperCase() : null,
  k ? (e) => plain(e) && !e.shiftKey && e.key.toLowerCase() === k : null, short);

Object.assign(app, calloutActions, tabActions);

app.commands = {
  new: cmd("New document", () => app.newDocument(), `${M}N`, key("n"), "New"),
  open: cmd("Open document or PowerPoint deck", () => app.open(), `${M}O`, key("o"), "Open"),
  save: cmd("Save", () => app.save(), `${M}S`, key("s"), "Save"),
  saveAs: cmd("Save as", () => app.save(true), `${M}${S}S`, key("s", { shift: true })),
  toggleAutoSave: cmd("AutoSave: save this figure into its file as you work", () => app.toggleAutoSave(), null, null, "AutoSave"),
  // (its earlier versions too: what mosaic kept before History is in it, and "versions" finds it)
  history: cmd("History: this figure's checkpoints and earlier versions, to go back to one, name one or keep drafts",
    () => panels.historyDialog(), `${M}${S}H`, key("h", { shift: true }), "History"),
  saveCheckpoint: cmd("Save checkpoint: keep the figure as it is now in its History, with a note", () => app.saveCheckpoint(),
    `${M}${A}S`, (e) => mod(e) && e.altKey && !e.shiftKey && (e.code === "KeyS" || e.key.toLowerCase() === "s"), "Checkpoint"),
  // (History's: greyed in the File menu while History is off; command search says why, and
  // running it offers Settings ▸ History)
  combineCopy: { ...cmd("", () => app.historyCombineCopy(), null, null, "Combine with a Copy"),
    get label() {
      return `Combine with a copy${app.historyOn() ? "" : " (needs History, which is off: Settings ▸ History)"}: `
        + "bring the changes made in a copy of this figure (Save As, Open as Copy) back into it";
    } },
  compareCheckpoint: cmd("Compare with a checkpoint: the figure as it is beside an earlier checkpoint (or two checkpoints), what changed marked",
    () => import("./compare.js").then((m) => m.openCompare(panels)), `${M}${A}C`,
    (e) => mod(e) && e.altKey && !e.shiftKey && (e.code === "KeyC" || e.key.toLowerCase() === "c"), "Compare"),   // (compare.js)
  rename: cmd("Rename the document's file", () => app.rename(), null, null, "Rename"),
  export: cmd("Export", () => panels.exportDialog(), `${M}E`, key("e"), "Export"),
  restoreFromBackup: cmd("Restore from backup: bring a figure's History in from its backup on GitHub (a new computer, say)",
    () => app.restoreFromBackup(), null, null, "Restore from Backup"),
  exportWithHistory: cmd("Export with history: a copy of the figure's file that carries its whole History, to send or move to another computer",
    () => app.exportWithHistory(), null, null, "Export with History"),
  preflight: cmd("Check before export", () => panels.preflightDialog(), `${M}${S}E`, key("e", { shift: true }), "Check"),
  insertPicture: cmd("Insert picture", () => app.insertPicture(), "I", (e) => plain(e) && !e.shiftKey && e.key.toLowerCase() === "i", "Picture"),
  // The eyedropper (colourtools.js): a colour from the page for the colour last changed in the
  // selection (else its fill, line or text); with nothing selected, a colour for the Recent row.
  // ⇧I on every platform (7 Dec 2026: I stays Insert picture)
  eyedropper: cmd("Eyedropper: pick a colour from the page for the selection (the colour you changed last, else its fill, line or text)",
    () => colourTools.pickForSelection(), `${S}I`, (e) => plain(e) && e.shiftKey && e.key.toLowerCase() === "i", "Eyedropper"),
  undo: cmd("Undo", () => app.undo(), `${M}Z`, key("z"), "Undo"),
  redo: cmd("Redo", () => app.redo(), `${M}${S}Z`,
    (e) => key("z", { shift: true })(e) || (!isMac && key("y")(e)), "Redo"),
  cut: cmd("Cut", () => app.copy(true), `${M}X`, key("x"), "Cut"),
  copy: cmd("Copy", () => app.copy(), `${M}C`, key("c"), "Copy"),
  paste: cmd("Paste", () => app.paste(), `${M}V`, key("v"), "Paste"),
  duplicate: cmd("Duplicate", () => app.duplicate(), `${M}D`, key("d"), "Duplicate"),
  fonts: cmd("Fonts in this figure: see and replace them", () => panels.fontsDialog(), null, null, "Fonts"),
  swatches: cmd("Swatches: the figure's named colours, and palettes", () => panels.swatchesDialog(), null, null, "Swatches"),
  textStyles: cmd("Text styles: the figure's named text formats", () => panels.textStylesDialog(), null, null, "Text styles"),
  objectStyles: cmd("Object styles: the figure's named looks for lines and shapes", () => panels.objectStylesDialog(), null, null, "Object styles"),
  // The Home tab's Text section (textribbon.js): on the text boxes selected, or the words typed
  // in; the two marked typing also work while typing (their keys aren't the text's own)
  textBigger: { ...cmd("Bigger text: the next size up", () => textRibbon.step(1), `${M}${S}>`,
    (e) => mod(e) && e.shiftKey && !e.altKey && (e.key === ">" || e.key === "." || e.code === "Period"), "Bigger"), typing: true },
  textSmaller: { ...cmd("Smaller text: the next size down", () => textRibbon.step(-1), `${M}${S}<`,
    (e) => mod(e) && e.shiftKey && !e.altKey && (e.key === "<" || e.key === "," || e.code === "Comma"), "Smaller"), typing: true },
  textBold: cmd("Bold", () => textRibbon.toggle("bold"), `${M}B`, key("b"), "Bold"),
  textItalic: cmd("Italic", () => textRibbon.toggle("italic"), `${M}I`, key("i"), "Italic"),
  textUnderline: cmd("Underline", () => textRibbon.toggle("underline"), `${M}U`, key("u"), "Underline"),
  textSuperscript: cmd(`Superscript: raised text (${M}${S}= while typing)`, () => textRibbon.script(1), null, null, "Superscript"),
  textSubscript: cmd(`Subscript: lowered text (${M}= while typing)`, () => textRibbon.script(-1), null, null, "Subscript"),
  textColour: cmd("Text colour", () => textRibbon.colourMenu(), null, null, "Colour"),
  lineSpacing: cmd("Line spacing", () => textRibbon.spacingMenu(), null, null, "Spacing"),
  textLeft: cmd("Align text left", () => textRibbon.align("l"), null, null, "Left"),
  textCentre: cmd("Centre text", () => textRibbon.align("ctr"), null, null, "Centre"),
  textRight: cmd("Align text right", () => textRibbon.align("r"), null, null, "Right"),
  textTop: cmd("Text at the top of its box", () => textRibbon.anchor("t"), null, null, "Top"),
  textMiddle: cmd("Text in the middle of its box", () => textRibbon.anchor("ctr"), null, null, "Middle"),
  textBottom: cmd("Text at the bottom of its box", () => textRibbon.anchor("b"), null, null, "Bottom"),
  sameWidth: cmd("Same width: make the selected objects as wide as the key object (or the widest), keeping "
    + "their proportions", () => app.matchSize("w"), null, null, "Width"),
  sameHeight: cmd("Same height: make the selected objects as tall as the key object (or the tallest), keeping "
    + "their proportions", () => app.matchSize("h"), null, null, "Height"),
  addScaleBar: cmd("Scale bar: draw one across a picture (a picture without a scale asks how long the line is)",
    () => app.scaleBarTool(), null, null, "Scale bar"),
  measureScale: cmd("Measure a known length on the selected picture, to give it a scale", () => app.measureScale(), null, null,
    "Measure"),
  crop: cmd("Crop the picture: drag its edges, or move it inside its frame (or double-click it, or press Enter)", () => {
    const it = selectedPicture();
    if (it) canvas.startCrop(it.id);
    else announce("Select a picture to crop");
  }, null, null, "Crop"),
  cropToDrawnShape: cmd("Crop to shape drawn over it: select a picture and a shape on top of it", () => cropToDrawnShape(),
    null, null, "Crop to drawn shape"),
  toolCallout: cmd("Callout: drag from what it starts from to what it frames, for lines that flare out to a frame", () => canvas.startCallout(),
    "C", (e) => plain(e) && !e.shiftKey && e.key.toLowerCase() === "c", "Callout"),
  toolLeader: cmd("Leader line: drag from what it points at to where its label goes, then type the label", () => canvas.startCallout("leader"),
    `${S}C`, (e) => plain(e) && e.shiftKey && e.key.toLowerCase() === "c", "Leader line"),
  toolCalloutBracket: cmd("Bracket or brace: drag along what it spans, or click an object, then click its side or what it opens towards", () => canvas.startCallout("bracket"),
    null, null, "Bracket or brace"),
  toolCalloutBox: cmd("Zoom callout from a box: drag a box round an area of a picture, then click where its frame goes, or a panel to frame", () => canvas.startCallout("rect"),
    null, null, "Zoom box and lines"),
  toolCalloutRound: cmd("Zoom callout from a rounded box: drag one round an area of a picture, then click where its frame goes, or a panel to frame", () => canvas.startCallout("round"),
    null, null, "Zoom rounded box and lines"),
  toolCalloutEllipse: cmd("Zoom callout from an ellipse: drag one round an area of a picture, then click where its frame goes, or a panel to frame", () => canvas.startCallout("ellipse"),
    null, null, "Zoom ellipse and lines"),
  toolCalloutOval: cmd("Zoom callout from a circle: drag one round an area of a picture, then click where its frame goes, or a panel to frame", () => canvas.startCallout("circle"),
    null, null, "Zoom circle and lines"),
  toolEnlargeBox: cmd("Zoom with enlarged copy, box: drag a box round an area of a picture to show it enlarged beside it (a zoom inset)", () => canvas.startCallout("rect", null, true),
    null, null, "Enlarge a box"),
  toolEnlargeRound: cmd("Zoom with enlarged copy, rounded box: drag one round an area of a picture to show it enlarged beside it (a zoom inset)", () => canvas.startCallout("round", null, true),
    null, null, "Enlarge a rounded box"),
  toolEnlargeCircle: cmd("Zoom with enlarged copy, circle: drag one round an area of a picture to show it enlarged beside it (a zoom inset)", () => canvas.startCallout("circle", null, true),
    null, null, "Enlarge a circle"),
  toolEnlargeEllipse: cmd("Zoom with enlarged copy, ellipse: drag one round an area of a picture to show it enlarged beside it (a zoom inset)", () => canvas.startCallout("ellipse", null, true),
    null, null, "Enlarge an ellipse"),
  titleTab: cmd("Title tab: a small tab with words on the edge of the selected frame, picture or callout, or of a frame round the objects selected", () => app.titleTab(),
    null, null, "Title tab"),
  makeTitleTab: cmd("Make title tab: from a small box and its words drawn by hand on a frame’s edge, selected with the frame", () => app.makeTitleTab(),
    null, null, "Make title tab"),
  releaseTab: cmd("Release title tab: the one in hand as an ordinary box or text box where it is", () => app.releaseTab(), null, null, "Release tab"),
  matchTabs: cmd("Match title tabs: the page’s others look like the one in hand", () => app.matchTabs(), null, null, "Match tabs"),
  makeCallout: cmd("Make callout: from the smallest object selected to the others, or from lines and a frame drawn by hand", () => app.makeCallout(),
    null, null, "Make callout"),
  calloutCut: cmd("Leave out lines of a callout: click the parts of its frame, or of the outline round what it starts from", () => app.calloutCut(),
    null, null, "Leave out lines"),
  zoomToCallout: cmd("Convert to callout: the selected zoom inset as a zoom callout that looks the same", () => app.zoomToCallout(),
    null, null, "Convert to callout"),
  toolSigBracket: cmd("Significance bracket: drag across the bars it compares (or upright)", () => canvas.setTool("sigbracket"),
    null, null, "Bracket"),
  stackBrackets: cmd("Stack the selected brackets in tidy levels, the narrowest lowest", () => app.stackBrackets(), null, null, "Stack"),
  unite: cmd("Unite: join the selected shapes into one", () => app.pathfinder("unite"), null, null, "Unite"),
  minusFront: cmd("Minus front: cut the shapes on top out of the bottom one", () => app.pathfinder("minus_front"), null, null,
    "Minus front"),
  intersect: cmd("Intersect: keep only where the selected shapes overlap", () => app.pathfinder("intersect"), null, null, "Intersect"),
  exclude: cmd("Exclude: keep where the shapes don't overlap", () => app.pathfinder("exclude"), null, null, "Exclude"),
  makeClipMask: cmd("Make clipping mask: the top selected shape clips the objects under it", () => app.makeClipMask(),
    `${M}7`, key("7"), "Make mask"),
  releaseClipMask: cmd("Release clipping mask: separate the shape and what it clips", () => app.releaseClipMask(), null, null, "Release"),
  figureReport: cmd("Figure report: each picture's source, copies, size, scale, crop, turns, resolution and scale bars",
    () => panels.figureReportDialog(), null, null, "Report"),
  equation: cmd("Equation: maths written as in LaTeX, drawn as real text", () => app.addEquation(), null, null, "Equation"),
  elbowConnector: cmd("Elbow connector: route the selected line in level and upright stretches, or straight again",
    () => app.setRoute(store.selected().every((it) => it.route === "elbow") ? "straight" : "elbow"), null, null, "Elbow"),
  makeEditable: cmd("Make editable shape: a freeform shape of the same outline, whose points can be moved",
    () => app.makeEditable(), null, null, "Make editable"),
  makeSymbol: cmd("Make symbol: one object to use many times, changed everywhere at once", () => app.makeSymbol(), null, null, "Make symbol"),
  editSymbol: cmd("Edit symbol: change the selected copy's symbol where it is (every copy follows)", () => app.editSymbol(), null, null, "Edit symbol"),
  breakSymbol: cmd("Break link to symbol: make the selected copy its own objects", () => app.breakSymbol(), null, null, "Break link"),
  symbols: cmd("Symbols: the figure's symbols, to place, rename or delete", () => panels.symbolsDialog(), null, null, "Symbols…"),
  gridLayout: cmd("Grid layout: put the selected panels in rows and columns that keep their gaps when a panel changes",
    () => app.gridLayout(), null, null, "Grid"),
  stopGrid: cmd("Stop grid layout: keep the panels where they are, as an ordinary group", () => app.stopGrid(), null, null, "Stop grid"),
  attachLabel: cmd("Attach label: keep the selected label with the picture or group it's on", () => app.attachLabel(), null, null, "Attach label"),
  detachLabel: cmd("Detach label: let the selected label stay put when its panel moves", () => app.detachLabel(), null, null, "Detach label"),
  copyStyle: cmd("Copy style", () => app.copyStyle(), `${M}${S}C`, key("c", { shift: true }), "Copy style"),
  pasteStyle: cmd("Paste style", () => app.pasteStyle(), `${M}${S}V`, key("v", { shift: true }), "Paste style"),
  // Spelling (spelling.js): ⌥⌘L as Word's on a Mac; F7 as Word's and LibreOffice's on Windows and Linux
  checkSpelling: cmd("Check spelling: every text in the figure, one misspelled word at a time", () => spelling.checkSpelling(),
    isMac ? `${M}${A}L` : "F7", (e) => (isMac ? e.metaKey && e.altKey && !e.shiftKey && !e.ctrlKey && (e.code === "KeyL" || e.key.toLowerCase() === "l")
      : plain(e) && !e.shiftKey && e.key === "F7"), "Spelling"),
  toggleSpelling: cmd("Check spelling while typing: misspelled words underlined in red as you type in a text box", () => spelling.toggle(),
    null, null, "As you type"),
  formatPainter: cmd("Format painter: click it, then click an object to give it the selected object's style "
    + "(double-click it to keep painting)", () => app.formatPainter(), null, null, "Painter"),
  transformAgain: cmd("Transform again: repeat the last move, resize or turn", () => app.transformAgain(), `${M}${S}D`,
    key("d", { shift: true }), "Again"),
  delete: cmd("Delete", () => app.deleteSelection(), "Delete", (e) => plain(e) && (e.key === "Delete" || e.key === "Backspace"), "Delete"),
  selectAll: cmd("Select all", () => {
    if (panels.pageList?.contains(document.activeElement)) {   // (the Pages list has the keys)
      store.selectPages(store.doc.pages.map((_, i) => i), store.pageIndex);
      return announce(`All ${store.doc.pages.length} pages selected`);
    }
    store.select(store.scopeItems().filter((i) => !i.locked).map((i) => i.id)); announce(`${store.selection.length} objects selected`); }, `${M}A`, key("a")),
  ...Object.fromEntries(SAME.map(([what, name]) => [sameCommand(what), cmd(`Select same ${name.toLowerCase()}`, () => app.selectSame(what))])),
  group: cmd("Group", () => app.group(), `${M}G`, key("g"), "Group"),
  ungroup: cmd("Ungroup", () => app.ungroup(), `${M}${S}G`, key("g", { shift: true }), "Ungroup"),
  fuseOutlines: cmd("Fuse outlines: draw the selected lines, arrows, shapes and pictures' borders as one merged outline, or overlapping again",
    () => app.fuseOutlines(), null, null, "Fuse"),
  fusePermanent: cmd("Make fused outlines permanent: ordinary objects that look the same, in place of the fused group",
    () => app.fusePermanent(), null, null, "Make permanent"),
  // (to front and to back have two shortcuts each: beside forward's and backward's, and ⌘⇧F and ⌘⇧B)
  bringToFront: { ...cmd("Bring to front", () => app.reorder("front"), `${M}${S}]`,
    (e) => (mod(e) && e.shiftKey && (e.key === "]" || e.key === "}")) || key("f", { shift: true })(e), "To front"), also: `${M}${S}F` },
  bringForward: cmd("Bring forward", () => app.reorder("forward"), `${M}]`, (e) => mod(e) && !e.shiftKey && e.key === "]", "Forward"),
  sendBackward: cmd("Send backward", () => app.reorder("backward"), `${M}[`, (e) => mod(e) && !e.shiftKey && e.key === "[", "Backward"),
  sendToBack: { ...cmd("Send to back", () => app.reorder("back"), `${M}${S}[`,
    (e) => (mod(e) && e.shiftKey && (e.key === "[" || e.key === "{")) || key("b", { shift: true })(e), "To back"), also: `${M}${S}B` },
  alignLeft: cmd("Align left edges", () => app.align("left"), null, null, "Left"),
  alignCenter: cmd("Align centres", () => app.align("center"), null, null, "Centre"),
  alignRight: cmd("Align right edges", () => app.align("right"), null, null, "Right"),
  alignTop: cmd("Align top edges", () => app.align("top"), null, null, "Top"),
  alignMiddle: cmd("Align middles", () => app.align("middle"), null, null, "Middle"),
  alignBottom: cmd("Align bottom edges", () => app.align("bottom"), null, null, "Bottom"),
  distributeLeft: cmd("Distribute left edges", () => app.distributeBy("left"), null, null, "Left"),
  distributeCenter: cmd("Distribute centres", () => app.distributeBy("center"), null, null, "Centre"),
  distributeRight: cmd("Distribute right edges", () => app.distributeBy("right"), null, null, "Right"),
  distributeTop: cmd("Distribute top edges", () => app.distributeBy("top"), null, null, "Top"),
  distributeMiddle: cmd("Distribute middles", () => app.distributeBy("middle"), null, null, "Middle"),
  distributeBottom: cmd("Distribute bottom edges", () => app.distributeBy("bottom"), null, null, "Bottom"),
  rotateRight90: cmd("Rotate right 90°", () => app.turnSelection(90), null, null, "Right 90°"),
  rotateLeft90: cmd("Rotate left 90°", () => app.turnSelection(-90), null, null, "Left 90°"),
  resetAngle: cmd("Reset angle", () => app.resetAngle()),
  flipHorizontal: cmd("Flip horizontally: mirror left to right, as a whole", () => app.flipSelection(0), null, null, "Horizontal"),
  flipVertical: cmd("Flip vertically: mirror top to bottom, as a whole", () => app.flipSelection(1), null, null, "Vertical"),
  distributeH: cmd("Space evenly across", () => app.distribute("h"), null, null, "Across"),
  distributeV: cmd("Space evenly down", () => app.distribute("v"), null, null, "Down"),
  zoomIn: cmd("Zoom in", () => canvas.setZoom(canvas.zoom * 1.25), `${M}+`, (e) => mod(e) && (e.key === "=" || e.key === "+"), "Zoom in"),
  zoomOut: cmd("Zoom out", () => canvas.setZoom(canvas.zoom / 1.25), `${M}−`, (e) => mod(e) && (e.key === "-" || e.key === "_"), "Zoom out"),
  zoomFit: cmd("Fit page in window", () => canvas.fit(), `${M}0`,
    (e) => mod(e) && !e.shiftKey && (e.key === "0" || e.code === "Digit0"), "Fit"),
  toggleFitOnResize: cmd("Fit on window resize: at Fit, the page fits the window again when it's resized, zoomed or made full screen "
    + "(a zoom of your own is kept, the page staying in the middle)", () => app.togglePref("fit_on_resize",
    "The page fits the window again when it's resized, while the zoom is Fit",
    "The page keeps its zoom when the window is resized"), null, null, "Fit on resize"),
  centrePage: cmd("Centre page", () => { canvas.centre(); announce("Page centred"); }, `${M}${S}0`,
    (e) => mod(e) && e.shiftKey && !e.altKey && (e.key === "0" || e.key === ")" || e.code === "Digit0"), "Centre"),
  zoom100: cmd("True size (100%)", () => canvas.setZoom(1), `${M}1`, (e) => mod(e) && e.key === "1", "100%"),
  gridSettings: cmd("Grid settings: its spacing, its finer lines and snapping, in Settings", () => panels.preferencesDialog("grid"), null, null,
    "Grid settings"),
  toggleRulers: cmd("Show or hide the rulers", () => app.togglePref("show_rulers", "Rulers shown", "Rulers hidden"),
    `${M}R`, key("r"), "Rulers"),
  toggleGrid: cmd("Show or hide the grid", () => app.togglePref("show_grid", "Grid shown; things snap to it while it shows",
    "Grid hidden"), `${M}'`, (e) => mod(e) && !e.shiftKey && !e.altKey && (e.key === "'" || e.code === "Quote"), "Grid"),
  toggleGuides: cmd("Show or hide guides", () => app.togglePref("show_guides", "Guides shown",
    "Guides hidden; they don't snap until they're shown again"), `${M};`,
  (e) => mod(e) && !e.shiftKey && !e.altKey && (e.key === ";" || e.code === "Semicolon"), "Guides"),
  toggleSnap: cmd("Snap to guides, the grid, the page and other objects", () => app.togglePref("snap", "Snapping on",
    `Snapping off; things move freely. ${M}${S}; turns it back on`), `${M}${S};`,
  (e) => mod(e) && e.shiftKey && !e.altKey && (e.key === ";" || e.key === ":" || e.code === "Semicolon"), "Snap"),
  togglePageEdge: cmd("Draw the page's edge over objects, to see where the export cuts them off", () => app.togglePref("show_page_edge",
    "Page edge drawn over objects", "Page edge no longer drawn over objects"), null, null, "Page edge"),
  toggleDimOffPage: cmd("Dim what's off the page, which the export leaves out", () => app.togglePref("dim_off_page",
    "What's off the page is dimmed", "What's off the page is no longer dimmed"), null, null, "Dim off page"),
  ...Object.fromEntries(GLASS_LEVELS.map(([k, name]) => [`glass_${k}`, cmd(k === "off" ? "Glass off: the ribbon, panels and status bar solid"
    : `${name} glass: what's behind the window shows through the ribbon, panels and status bar (the canvas stays solid)`,
  () => app.savePrefs({ glass: k }), null, null, k === "off" ? "Glass off" : `${name} glass`)])),
  togglePreview: cmd("Preview: only what's on the page, as it exports, with no guides or grid", () => app.togglePreview(), "W",
    (e) => plain(e) && !e.shiftKey && e.key.toLowerCase() === "w", "Preview"),
  toggleNudgeZoom: cmd("Arrow keys follow the zoom: smaller moves zoomed in, bigger zoomed out", () => app.togglePref("nudge_zoom",
    "Arrow keys follow the zoom", "Arrow keys move 1 pt at every zoom"), null, null, "Arrows follow zoom"),
  toggleScaleTextLines: cmd("Scale text and lines: resizing a group or several objects scales their text sizes and line widths too "
    + "(off: those stay as they are)", () => app.togglePref("scale_text_lines",
    "Resizing a group or several objects now scales their text sizes and line widths too",
    "Resizing a group or several objects keeps their text sizes and line widths"), null, null, "Scale text & lines"),
  togglePlotPreviewSvg: cmd("Show plots from their SVG copies: a plot saved as PDF and SVG is drawn from its SVG, as the SVG "
    + "and PowerPoint exports use it (off: from its PDF, as the PDF, PNG, TIFF and JPEG exports use it)",
  () => app.togglePref("plot_preview_svg", "Plots saved as PDF and SVG now show their SVG copies, as the SVG and PowerPoint exports draw them",
    "Plots saved as PDF and SVG now show their PDF copies, as the PDF, PNG, TIFF and JPEG exports draw them"), null, null, "SVG copies"),
  toggleDangerous: cmd("Dangerous mode: double-click text in a placed PDF or SVG to lift it out and edit it", () => app.toggleDangerous(),
    null, null, "Dangerous"),
  putBackText: cmd("Put back in plot: delete this lifted text box and show the plot's own text again", () => {
    const box = store.selected()[0], pic = liftedFrom(box);
    if (!pic) return announce("This text box wasn't lifted out of a plot");
    putBack(pic.id, [box.lifted.of], "Put text back in plot");
    announce("Put back: the plot shows its own text again");
  }),
  restorePlotText: cmd("Restore plot text: put back every text lifted out of this picture, deleting their text boxes", () => {
    const pic = store.selected()[0];
    if (pic?.type !== "picture" || !hiddenOf(pic).length) return announce("No text has been lifted out of this picture");
    const n = hiddenOf(pic).length;
    putBack(pic.id, null, "Restore plot text");
    announce(`Put back ${n} text${n === 1 ? "" : "s"}: the plot shows its own text again`);
  }),
  toolSelect: tool("select", "Select and move", "v", "Select"),
  toolText: tool("text", "Text", "t", "Text"),
  toolLabel: tool("label", "Panel label (a, b, c…)", "p", "Label"),
  toolLine: tool("line", "Line", "l", "Line"),
  toolArrow: tool("arrow", "Arrow", "a", "Arrow"),
  toolPen: tool("pen", "Pen: click for corners, drag for curves, click the first point to close", "b", "Pen"),
  toolFreeform: tool("freeform", "Freeform: click for straight lines, drag to draw freehand, click the first point to close", "n",
    "Freeform"),
  toolRect: tool("rect", "Rectangle", "r", "Rect"),
  toolRoundRect: tool("roundrect", "Rounded rectangle", "u", "Rounded"),
  toolEllipse: tool("ellipse", "Ellipse or circle", "o", "Ellipse"),
  toolTriangle: tool("triangle", "Triangle", null, "Triangle"),
  toolArc: tool("arc", "Arc", null, "Arc"),
  toolBracket: tool("bracket", "Bracket", null, "Bracket"),
  toolFill: tool("fill", "Fill an area that lines and shapes enclose", "f", "Fill area"),
  shapesMenu: cmd("Shapes", () => panels.toggleShapeMenu(), "S", (e) => plain(e) && !e.shiftKey && e.key.toLowerCase() === "s", "Shapes"),
  addPage: cmd("Add page", () => app.addPage(), `${M}${S}N`, key("n", { shift: true }), "Add page"),
  duplicatePage: cmd("Duplicate page", () => app.addPage(true)),
  deletePage: cmd("Delete page", () => app.deletePage()),
  pageUp: cmd("Move page up", () => app.movePage(store.pageIndex, store.pageIndex - 1)),
  pageDown: cmd("Move page down", () => app.movePage(store.pageIndex, store.pageIndex + 1)),
  fitPage: cmd("Fit page to content", () => app.fitPage(), null, null, "Fit page"),
  pageSize: cmd("Page size: paper, slide, poster and journal sizes for this page", () => panels.pageSizeMenu(), null, null, "Size"),
  addPoint: cmd("Add point to line", () => app.addPoint()),
  straighten: cmd("Make line straight", () => app.straighten()),
  shapeToCurve: cmd("Make editable curve", () => app.shapeToCurve()),
  replacePicture: cmd("Replace picture", () => app.replacePicture()),
  refreshAll: cmd("Refresh all pictures: read every linked plot's files again now, with copies saved since", () => app.refreshAll(),
    `${M}${S}R`, key("r", { shift: true }), "Refresh"),
  revealPicture: cmd("Show the picture's file", async () => {
    const it = store.selected()[0];
    const a = it && store.doc.assets[it.asset];
    const src = a?.variants[a.primary]?.src;
    if (src) await rpc("reveal", src); else announce("This picture is stored in the document only");
  }),
  copyFileName: cmd("Copy file name: the selected picture's file name, to paste elsewhere", () => app.copyPictureFiles()),
  copyFilePath: cmd("Copy file path: the full path of the selected picture's file on disk", () => app.copyPictureFiles(true)),
  unlinkPicture: cmd("Unlink picture", () => {
    const it = store.selected()[0];
    if (!it || it.type !== "picture") return;
    store.update("Unlink", (doc) => {
      const a = doc.assets[it.asset];
      a.auto_update = false;
      for (const v of Object.values(a.variants)) { delete v.src; delete v.src_rel; delete v.mtime; }
    });
    announce("Unlinked: the picture now uses the copy stored in the document");
  }),
  preferences: cmd("Preferences", () => panels.preferencesDialog(), `${M},`, (e) => mod(e) && e.key === ",", "Settings"),
  checkForUpdates: cmd("Check for updates", () => updates.checkNow(), null, null, "Updates"),
  // (⌘⇧P, as in prose; ⌘/ as before: labapp's web/cmdsearch.js, isSearchKey)
  commandSearch: { ...cmd("Search commands: type to find and run any command", () => panels.commandSearch(), `${M}${S}P`,
    (e) => isSearchKey(e, isMac) || key("/")(e), "Search"), also: `${M}/` },
  shortcuts: cmd("Keyboard shortcuts and help", () => panels.shortcutsDialog(), "?", (e) => plain(e) && e.key === "?", "Help"),
  openSample: cmd("Open the sample figure: four plots to try things on", () => app.openSample(), null, null, "Sample"),
  cite: cmd("Cite mosaic: copy the reference to cite it in a paper (BibTeX and RIS too)", () => citeDialog(panels), null, null, "Cite"),
  reportProblem: cmd("Report a problem: save a report file to send", () => panels.problemDialog(`${REPO}/issues/new?template=problem.yml`), null, null, "Report"),
};
// The colour vision previews, and all of them side by side, as commands: command search finds them
// by "colour blind", "color blind" or a kind's name
const VISION_WORDS = "colour blind colourblind color blind colorblind";
app.commands.compareVision = { ...cmd("Colour vision side by side: the page as seen with each kind of colour blindness",
  () => panels.visionDialog(), null, null, "Side by side"), search: VISION_WORDS };
for (const [mode, name] of [["normal", "normal vision (no preview)"], ["deuteranopia", "red-green colour blindness (deuteranopia)"],
  ["protanopia", "red-green colour blindness (protanopia)"], ["tritanopia", "blue-yellow colour blindness (tritanopia)"],
  ["greyscale", "greyscale"]]) {
  app.commands[`vision${mode[0].toUpperCase()}${mode.slice(1)}`] = { ...cmd(`Colour vision preview: ${name}`,
    () => canvas.setColourVision(mode)), search: mode === "greyscale" ? `${VISION_WORDS} grayscale` : VISION_WORDS };
}

// Keyboard ----------------------------------------------------------------------------------

document.addEventListener("keydown", (e) => {
  if (document.querySelector("dialog[open]")) return;
  if (e.key === " " && !isField(e.target)) { canvas.spaceDown = true; canvas.stage.style.cursor = "grab"; e.preventDefault(); return; }
  if (e.key === "Alt" && !isField(e.target)) canvas.setMeasureKey(true);   // distances on hover
  const inField = isField(e.target);
  if (!inField && (e.key === "ContextMenu" || (e.key === "F10" && e.shiftKey && !e.metaKey && !e.ctrlKey && !e.altKey))) {
    e.preventDefault();
    app.keyboardMenu(e.target);
    return;
  }
  // Drawing with the pen or editing points: Enter, Escape and Delete are theirs (pen.js)
  if (!inField && canvas.penKey(e)) { e.preventDefault(); return; }
  // In text fields only the document-level commands are ours; everything else stays native
  const always = ["save", "saveAs", "open", "new", "export", "checkSpelling"];
  for (const [name, c] of Object.entries(app.commands)) {
    if (!c.match || !c.match(e)) continue;
    if (inField && !always.includes(name)) return;
    if (name === "copy" && pickedText()) return;   // (the web view copies the words)
    e.preventDefault();
    if (inField) {
      // What's being typed goes into the document first, so a save includes it
      canvas.commitEdit();
      e.target.blur();
    }
    app.run(name);
    return;
  }
  if (inField) return;
  const onCanvas = e.target === canvas.stage || e.target === document.body;
  if (e.key === "Escape") {
    if (canvas.cancelDrag()) announce("Cancelled the drag");
    else if (canvas.cropping) canvas.endCrop();
    else if (canvas.dropCalloutFrom()) announce("Click or drag from what the callout starts from");
    else if (canvas.tool !== "select") canvas.setTool("select");
    else if (canvas.dropTab()) announce(`Selected ${itemLabel(store.selected()[0], store.doc)}`);
    else if (store.selection.length) { store.select([]); announce("Nothing selected"); }
    else if (store.scope.length && store.exitGroup()) announce("Left the group");
    return;
  }
  if (e.key === "Enter" && canvas.tool !== "select" && onCanvas) {
    // With a drawing tool chosen, Enter places one in the middle of the view (no pointer needed)
    e.preventDefault();
    canvas.placeDefault();
    return;
  }
  if (e.key === "Enter" && store.selection.length === 1) {
    e.preventDefault();
    const it = store.selected()[0], tab = canvas.pickedTab();
    if (canvas.cropping) canvas.endCrop();
    else if (tab) { if (!tab.g.locked) canvas.startEdit(tab.it.id); } else if (isTabbed(it)) canvas.openFrame(it);
    else if (it.equation) app.editEquation(it.id);
    else if (it.type === "picture") canvas.startCrop(it.id);
    else if (it.geom === "custom" && !it.text?.paragraphs?.some((p) => p.runs?.some((r) => r.t))) canvas.startPointEdit(it.id);
    else if (it.type === "shape" || it.type === "bracket") canvas.startEdit(it.id);
    else if (it.type === "group") canvas.enterGroup(it.id);
    else if (it.type === "symbol") app.editSymbol(it.id);
    return;
  }
  if (e.key === "Tab" && onCanvas && store.scopeItems().length) {
    e.preventDefault();
    if (app.cycleTabs(e.shiftKey)) return;
    app.cycleSelection(e.shiftKey);
    return;
  }
  const arrows = { ArrowLeft: [-1, 0], ArrowRight: [1, 0], ArrowUp: [0, -1], ArrowDown: [0, 1] };
  // ⌘ (Ctrl) with them, a title tab in hand: its words in it, a tenth of a point (Shift a point). (Not Ctrl on a Mac:
  // with the arrow keys it's the Mac's, for Spaces and Mission Control)
  const tabInHand = arrows[e.key] && mod(e) && !e.altKey && canvas.pickedTab();
  if (tabInHand && (onCanvas || e.target.closest?.(".items"))) {
    e.preventDefault();
    const [dx, dy] = arrows[e.key], k = e.shiftKey ? 1 : 0.1;
    if (tabInHand.g.locked) announce("It’s locked"); else canvas.nudgeTabWords(tabInHand, dx * k, dy * k);
    return;
  }
  // ⌘ (Ctrl) with them, shapes or text boxes with words selected: their words in them, the same (app.nudgeWords). With none,
  // on as plain arrows. (Typing in a box never comes here: ⌘ with the arrows is the caret's there)
  if (arrows[e.key] && mod(e) && !e.altKey && store.selection.length && (onCanvas || e.target.closest?.(".items"))) {
    const [dx, dy] = arrows[e.key], k = e.shiftKey ? 1 : 0.1;
    if (app.nudgeWords(dx * k, dy * k)) { e.preventDefault(); return; }
  }
  if (arrows[e.key] && store.selection.length && (onCanvas || e.target.closest?.(".items"))) {
    e.preventDefault();
    const [dx, dy] = arrows[e.key], step = app.nudgeStep().pt;   // Shift 10 steps, Option a tenth, Option+Shift resizes
    const k = step * (e.altKey && e.shiftKey ? 1 : e.shiftKey ? 10 : e.altKey ? 0.1 : 1);
    app.nudge(dx * k, dy * k, e.altKey && e.shiftKey);
  }
});
document.addEventListener("keyup", (e) => {
  if (e.key === " ") { canvas.spaceDown = false; canvas.stage.style.cursor = ""; }
  if (e.key === "Alt") canvas.setMeasureKey(false);
});
window.addEventListener("blur", () => {
  canvas.setMeasureKey(false);
});
// What ⌘ (Ctrl) with the arrow keys moves the words in: a shape or text box with words (not a group, a picture or a line)
const wordsInIt = (it) => it?.type === "shape" && hasWords(it);
function isField(el) {
  return el && (el.matches?.("input, textarea, select") || el.isContentEditable);
}

// Drag and drop ------------------------------------------------------------------------------

const isDeck = (path) => /\.(pptx|pptm|potx)$/i.test(path || "");
// A mosaic document's extensions, docfile.py's (app_info): .mff, new documents', then the older
// .mosaic and .figasm, which open and save under their own names
const docExt = () => app.info?.doc_ext || "";
const docExtOf = (path) => {
  const name = (path || "").toLowerCase(), ext = (app.info?.doc_exts || []).find((e) => name.endsWith(e));
  return ext ? path.slice(path.length - ext.length) : "";
};
const isFigure = (path) => !!docExtOf(path);
const stripDocExt = (name) => (docExtOf(name) ? name.slice(0, name.length - docExtOf(name).length) : name);
// Words for a gap in the Pages list, where slides would go in as pages
function slideGap(at) {
  const n = store.doc.pages.length;
  return at >= n ? `after page ${n}` : `before page ${at + 1}`;
}
// A page's size in the page units, as the Pages list shows it
function pageSizeText(p) {
  const pu = app.prefs.page_units || "mm";
  return `${fmt(toUnit(p.width, pu), 1)} × ${fmt(toUnit(p.height, pu), 1)} ${UNIT_LABEL[pu]}`;
}
// What importing said about the pictures, for an announcement
function pictureNote(report = []) {
  const linked = report.filter((l) => l.startsWith("relinked ")).length, kept = report.filter((l) => l.startsWith("kept the deck's copy")).length;
  const parts = [linked && `${linked} picture${linked === 1 ? "" : "s"} linked to the original file${linked === 1 ? "" : "s"}`,
    kept && `${kept} picture${kept === 1 ? "" : "s"} kept as PowerPoint's cop${kept === 1 ? "y" : "ies"} (no original found)`].filter(Boolean);
  return parts.length ? `; ${parts.join(", ")}` : "";
}
// Where a drop lands: the Pages panel ({list, pageIndex: the page under the pointer, pageAt: the
// gap nearest it}) or the page ({point, over: what's there})
// An error's words for a person, without the engine's name for it ("HistoryError: ...")
const plainError = (err) => String(err?.message || err).replace(/^[A-Za-z]*Error: /, "");
// This window's document: its file's name, else its title
const docName = () => (store.path ? store.path.split(/[\\/]/).pop() : store.doc?.meta?.title || "Untitled");
function dropTarget(clientX, clientY) {
  const el = document.elementFromPoint(clientX, clientY);
  if (el?.closest?.("#pages")) {
    const rows = [...panels.pageList.querySelectorAll("li[data-index]")], li = el.closest("li[data-index]");
    const k = rows.findIndex((row) => { const r = row.getBoundingClientRect(); return clientY < r.top + r.height / 2; });
    return { list: true, pageIndex: li ? Number(li.dataset.index) : null, pageAt: k < 0 ? rows.length : k };
  }
  const r = canvas.stage.getBoundingClientRect();
  const pt = canvas.toPage(clientX - r.left, clientY - r.top);
  return { point: pt, over: canvas.itemAt(pt) };
}
// Pictures dropped: at the point on the page, or on the page dropped on in the Pages list
function placeAt(t) {
  if (!t.list) return t.point;
  if (t.pageIndex !== null) store.setPage(t.pageIndex);
  return [store.page().width * 0.1, store.page().height * 0.1];
}
window.FA = {
  glass,   // (the system's Reduce Transparency or Increase Contrast switched: api.py tells each window)
  // A page dragged over this window from another's Pages list (api.page_drag_over): where a copy
  // would go, or nothing (null); and letting go: the copy added (one undo step). This document's
  // name goes back, for the other window to say where the page went
  pageDragOver(x, y) {
    app.showDropSpot(x === null ? null : { kind: "page", x, y });
    return docName();
  },
  pageDrop(got, x, y) {
    app.showDropSpot(null);
    app.addFigurePages(got, dropTarget(x, y));
    return docName();
  },
  // Native window: full file paths arrive from Python so the figures can stay linked; on a Mac,
  // slides dragged out of PowerPoint (pptSlides: references) or shapes with their contents
  // (dropped: a token for take_dropped) arrive too (macdrag.py)
  async onNativeDrop({ paths = [], x, y, embed, shift, pptSlides, dropped }) {
    app.nativeDrag = false;
    app.showDropSpot(null);
    const t = dropTarget(x, y);
    if (pptSlides) return app.dropPowerPointSlides(pptSlides, t);
    if (dropped) {
      const r = await rpc("take_dropped", dropped, store.path || null);
      return app.fromPowerPoint(r, t.list ? (r.kind === "slides" ? { pageAt: t.pageAt } : { at: placeAt(t) }) : { at: t.point }, "Add");
    }
    const decks = paths.filter(isDeck), figures = paths.filter(isFigure), files = paths.filter((p) => !isDeck(p) && !isFigure(p));
    if (shift && t.over?.type === "picture" && files.length === 1) {
      store.select([t.over.id]);
      await app.replacePicture(files);
    } else if (files.length) await app.placeFiles(files, placeAt(t), embed);
    for (const deck of decks) await app.addDeck(deck, t);
    for (const fig of figures) await app.addFigure(fig, t);
  },
  // A drag over the native window that the page can't see into (macdrag.py): where it'd go
  onNativeDrag(info) {
    app.nativeDrag = !!info;
    app.showDropSpot(info);
  },
  // The Mac menu bar's items (macmenu.py)
  menu: (action) => app.menu(action),
  menuEdit: (action) => app.menuEdit(action),
};
// Browser: files arrive as data (stored in the document, without links). Slides dragged out of
// PowerPoint arrive as its web data ("ppt/slides", if a Chromium web view is handed it)
// Files are taken from the moment they come over the window (dragenter), not just once they move
// over it (dragover): WebKit tells a page of a drag first with dragenter alone, and a file let go of
// before any dragover (an SVG from the Finder, 40 ms after it came in, 2026-11-24) went to WebKit's
// own handling, which opened the file in the window in place of the editor (macnav.py)
function takeDrag(e) {
  const types = e.dataTransfer.types;
  if (!types.includes("Files") && !types.includes("ppt/slides")) return;
  e.preventDefault();
  if (app.nativeDrag) return;   // shown from the native window's own view of the drag
  const deck = [...e.dataTransfer.items].some((i) => i.type.includes("presentationml"));
  app.showDropSpot({ kind: types.includes("ppt/slides") ? "slides" : deck ? "deck" : "files", x: e.clientX, y: e.clientY });
}
document.addEventListener("dragenter", takeDrag);
document.addEventListener("dragover", takeDrag);
document.addEventListener("dragleave", (e) => { if (!e.relatedTarget && !app.nativeDrag) app.showDropSpot(null); });
document.addEventListener("drop", (e) => {
  app.showDropSpot(null);
  const t = dropTarget(e.clientX, e.clientY);
  if (e.dataTransfer.types.includes("ppt/slides")) {
    e.preventDefault();
    let pkg = null;
    try { pkg = JSON.parse(e.dataTransfer.getData("ppt/slides")); } catch { /* not PowerPoint's */ }
    if (pkg?.data && pkg.isDataCompressed !== "True") {
      rpc("dropped_package", "slides", pkg.data, store.path || null)
        .then((r) => app.fromPowerPoint(r, t.list ? { pageAt: t.pageAt } : { at: t.point }, "Add"));
    }
    return;
  }
  if (!e.dataTransfer.files.length) return;
  e.preventDefault();   // (never WebKit's own handling, which opens the file in place of the editor)
  if (app.info.native) return;   // (the native window sends the files' full paths: window.py on_drop)
  const files = [...e.dataTransfer.files], decks = files.filter((f) => isDeck(f.name)), figures = files.filter((f) => isFigure(f.name));
  const pictures = files.filter((f) => !isDeck(f.name) && !isFigure(f.name));
  if (pictures.length) app.placeUploads(pictures, placeAt(t));
  (async () => {
    for (const f of decks) await app.addDeckUpload(f, t);
    for (const f of figures) await app.addFigureUpload(f, t);
  })();
});
// Edit ▸ Copy, Cut and Paste in the menu bar (the keys are handled above) do what the editor's
// own commands do, outside text fields
document.addEventListener("paste", (e) => {
  if (isField(e.target)) return;
  e.preventDefault();
  if (app.info.clipboard) return app.paste();
  // No system clipboard to read here: pictures the web view hands over, else mosaic's own copy
  const files = [...(e.clipboardData?.files || [])].filter((f) => f.type.startsWith("image/"));
  if (files.length) app.placeUploads(files.map((f, i) => new File([f], f.name || `pasted-${i + 1}.png`, { type: f.type })), null);
  else app.paste();
});
for (const [type, cut] of [["copy", false], ["cut", true]]) {
  document.addEventListener(type, (e) => {
    if (isField(e.target) || !store.selection.length || (type === "copy" && pickedText())) return;
    e.preventDefault();
    app.copy(cut);
  });
}

// Preferences -------------------------------------------------------------------------------

function applyPrefs(p) {
  display.units = p.units || "cm";
  const root = document.documentElement;
  root.style.setProperty("--ui-scale", p.ui_scale || 1);
  setFitLeast(p.pane_text_least);   // (Smallest pane text: the panels and the ribbon fitted again at once)
  root.dataset.theme = p.theme || "system";
  applyTheme(p);
  document.body.classList.toggle("no-tool-labels", p.show_tool_labels === false);
  document.body.classList.toggle("reduce-motion", !!p.reduced_motion);
  glass.apply(app);   // (View > Glass: the window's glass and the title bar in the theme's colour, glass.js)
  canvas.defaults = p;
  if (canvas.stage) canvas.setRulers(p.show_rulers !== false);
  document.dispatchEvent(new CustomEvent("fa-prefs", { detail: p }));
}

// The theme's colours: written into the page by the server at load, swapped here when Settings
// changes the theme (or its day and night themes)
let themeKey = null;
function applyTheme(p) {
  const key = [p.theme || "system", p.theme_day || "light", p.theme_night || "dark"];
  if (key.join("|") === themeKey) return;
  const first = themeKey === null;
  themeKey = key.join("|");
  if (first) return;
  rpc("theme_css", ...key).then((css) => {
    if (key.join("|") !== themeKey) return;
    document.getElementById("theme-vars").textContent = css;
    glass.apply(app);   // (the title bar's tint in the new theme)
    document.dispatchEvent(new CustomEvent("fa-prefs", { detail: app.prefs }));   // the rulers redraw in it
    inspector.render();   // and the Style tab's pictures (pictures.js ink)
  }).catch(() => {});
}
// The system switching between light and dark: the rulers (drawn, not styled) and the Style tab's
// pictures follow
matchMedia("(prefers-color-scheme: dark)").addEventListener("change", () => {
  glass.apply(app);
  document.dispatchEvent(new CustomEvent("fa-prefs", { detail: app.prefs }));
  inspector.render();
});

// The AI agents tab (agents.js): imported, and its tab and command made, only while Preferences ▸
// AI agents is on; taken away again when it goes off (in this window or, on coming to the front,
// another's). Off, nothing of it is loaded and no call is made
let agentsTab = null, agentsWanted = false;
async function followAgents() {
  const on = !!app.prefs.agents;
  if (on === agentsWanted) return;
  agentsWanted = on;
  if (on) {
    const { agents } = await import("./agents.js");
    if (!agentsWanted) return;
    agentsTab = agents;
    await agents.start(app, { inspector, panels });
    if (!agentsWanted) agents.stop();
  } else if (agentsTab) {
    agentsTab.stop();
    agentsTab = null;
  }
  if (app.macMenus) rpc("set_menus", app.menuSpec()).catch(() => {});   // (View ▸ AI Agents comes and goes)
}

// Start-up ------------------------------------------------------------------------------------

async function start() {
  installDialogDrag();   // (any dialog moves by its title: dragdialog.js)
  app.info = await rpc("app_info");
  app.prefs = app.info.prefs;
  Object.assign(shapeCatalog, app.info.shapes || {});
  applyPrefs(app.prefs);
  canvas.init(document.getElementById("stage"));
  canvas.journals = app.info.journals || [];   // (new panel labels take the page's journal's look)
  canvas.onKeyClick = (id) => app.toggleKeyObject(id);
  canvas.onTransform = (t) => app.noteTransform(t);
  canvas.onPaint = (hit, keyboard) => app.paintStyle(hit, keyboard);
  canvas.onMeasure = (id, a, b) => app.measured(id, a, b);
  canvas.onScaleBar = (id, a, b, mods) => app.drawnScaleBar(id, a, b, mods);
  canvas.onScaleBarCorner = (id) => app.addScaleBar(id);   // (Enter with the tool)
  canvas.onCallout = (ends) => app.addCallout(ends);
  canvas.onCut = (end, choice) => app.calloutCutAt(end, choice);
  canvas.onFuseCut = (id, part) => app.fuseLeaveOut(id, { piece: [part.id, part.from, part.to] }, part.off ? "Draw a line again" : "Leave out a line").then(() => announce(`${part.name}: ${part.off ? "drawn again" : "left out"}`));
  window.addEventListener("fuse-choices", () => { inspector.render(); canvas.drawOverlay(); });
  canvas.onEmptyTab = (id) => app.removeTab(id);
  canvas.calloutLook = (kind) => app.calloutLook(kind);
  canvas.calloutBracket = (from, to) => newBracketTo(from, to, app.calloutLook("bracket"));
  canvas.onContextMenu = (x, y) => app.contextMenuAt(x, y);
  canvas.onEditSymbol = (id) => app.editSymbol(id);
  canvas.onEditEquation = (id) => app.editEquation(id);
  canvas.onEmptyClick = () => panels.emptyClick();
  canvas.onFillArea = (p) => app.fillArea(p);
  canvas.keyObject = () => (store.selection.length > 1 ? app.keyObject() : null);
  // While typing: the commands that work there too (bigger and smaller text)
  canvas.typingKey = (e) => {
    const name = Object.keys(app.commands).find((n) => app.commands[n].typing && app.commands[n].match?.(e));
    if (name) app.run(name);
    return !!name;
  };
  // While typing: bold, italic, underline and raised or lowered text from their keys (and the
  // browser's own Font menu), through the ribbon's commands, which change the runs (canvas.editorKey)
  canvas.typingCommand = (name) => app.run(name);
  rulers.init(document.querySelector(".stage-wrap"));
  // Dragging a new guide out of a ruler shows the guides if they were hidden, and ends Preview
  rulers.onNeedGuides = () => {
    if (canvas.preview) app.togglePreview(false);
    if (app.prefs.show_guides === false) {
      app.prefs.show_guides = true;
      app.savePrefs({ show_guides: true }).then(() => announce("Guides shown")).catch(() => {});
    }
  };
  canvas.onPreview = (on) => app.togglePreview(on);   // (the Stop button on its note)
  rulers.onMenu = (axis, index, x, y) => app.guideMenu(axis, index, x, y);
  panels.init(app);
  spelling.install(app, (...a) => panels.dialog(...a));   // (underlines while typing, their menu, Check Spelling: spelling.js)
  // A button's name, shortcut and what it does when the pointer rests on it for ¾ second (Preferences ▸ Interface)
  app.tips = installTips(document, { enabled: () => app.prefs?.button_tips !== false });
  updates.init(app, panels);   // the status bar's note when a new version is ready
  splitters.init(app);
  inspector.init(document.getElementById("inspector"), app);
  colourTools.init(app);   // (the colour menus' Recent row and the eyedropper)
  rpc("fonts").then((f) => { app.fonts = f; }).catch(() => {});
  let state = null;
  store.on((what, detail) => {
    if (what === "selection" || what === "page") app.followKeySelection();
    app.noteCallout(what, detail);
    app.noteTab(what, detail);
    if (what === "doc" || what === "saved") {
      const title = `${docName()}${store.dirty ? " — edited" : ""} — mosaic`;
      if (document.title !== title) {
        document.title = title;
        rpc("set_title", title).catch(() => {});
      }
      // What this window has open (another window opening it brings this one to the front),
      // and whether closing it asks first (naming the figure)
      const auto = !!store.doc?.meta?.autosave;
      const now = JSON.stringify([store.path, store.dirty, docName(), auto]);
      if (now !== state) {
        state = now;
        rpc("doc_state", store.path, store.dirty, stripDocExt(docName()), auto).catch(() => {});
        app.syncMenus();   // (File > AutoSave's tick)
      }
      if (what === "doc") app.noteChange();
    }
  });
  const params = new URLSearchParams(location.search);
  // A blank figure first, which stays if a deck's slide picker is cancelled. Then the documents
  // to open: from the command line or another window (open, slides), and the ones double-clicked
  // to open mosaic (the first window takes those); else the work not saved last time
  store.setDoc(await rpc("new_document"));
  const launch = [params.get("open"), ...(await rpc("launch_documents").catch(() => []))].filter(Boolean);
  if (launch.length) {
    const slides = params.get("slides") ? params.get("slides").split(",").map(Number) : null;
    for (const [k, p] of launch.entries()) {
      const opened = await app.openReporting(p, { reuse: k === 0, slides: k === 0 ? slides : null });
      // A window opened for a deck whose slide picker was then cancelled closes again
      if (!opened && k === 0 && params.get("open") && isDeck(p) && !app.info.first_window) rpc("close_window").catch(() => {});
    }
  } else if (app.info.first_window) {
    const saved = await rpc("autosaved", store.autosaveKey).catch(() => []);
    if (saved.length) offerRecovery(saved);
    // The very first time mosaic runs: the sample figure, to try things on (Help has it afterwards)
    else if (app.info.first_run && !params.get("selftest")) await app.openSample(true).catch(() => {});
  }
  canvas.fit();
  if (params.get("select")) store.select(params.get("select").split(","));   // e.g. for screenshots
  setInterval(() => app.refreshLinks().catch(() => {}), 2000);
  setInterval(() => app.keepNow(), KEEP_AT_LEAST);   // (changes going on without a pause)
  window.addEventListener("blur", () => app.keepNow());   // (to another app or window)
  window.addEventListener("beforeunload", (e) => { if (store.dirty && !app.info.native) { e.preventDefault(); e.returnValue = ""; } });
  window.addEventListener("focus", () => app.refreshPrefs());   // Settings changed in another window
  // History's news kept for this page (its one notice that History is now on, from app_info's
  // start in the background; the import's progress): asked now and once more a little later (the
  // windows are told when there's more, api._history_notify, but a page with no window isn't)
  if (!params.get("docshot")) {
    app.historyNotices().catch(() => {});
    setTimeout(() => app.historyNotices().catch(() => {}), 6000);
  }
  Object.assign(window.FA, { app, store, canvas, panels, inspector, updates, agentsTab: () => agentsTab });   // for the smoke test's checks
  app.offerRecovery = offerRecovery;
  if (app.info.native && app.info.platform === "darwin") {
    // The Mac menu bar: File, Edit, View, Window and Help (macmenu.py), ticks kept up to date
    app.macMenus = true;
    rpc("set_menus", app.menuSpec()).catch(() => {});
    document.addEventListener("fa-colour-vision", () => app.syncMenus());
  }
  document.addEventListener("fa-prefs", () => followAgents().catch((err) => console.error(err)));
  followAgents().catch((err) => console.error(err));
  document.body.classList.add("ready");
  announce("mosaic is ready. Drop figure files onto the page, or press I to insert a picture.");
  if (params.get("selftest")) import("./selftest.js").then((m) => m.run(app, params));
  if (params.get("docshot")) import("./docshots.js").then((m) => m.run(app, params));   // the docs' screenshots
}

// Work that wasn't saved last time: recover a document, or delete copies that aren't wanted
// A recovery copy (or an earlier one of it) taken back into this window: as the document it was
// of, if it had a file, so Save saves it there. It keeps writing to that recovery copy (this
// window's now: another mosaic won't offer it back), so saving the document clears it
async function recover(s, copy, when) {
  const res = await rpc("read_kept", copy);
  store.setDoc(finishEdits(res.doc), s.doc_path || null);
  store.autosaveKey = s.key;
  rpc("claim_autosave", store.autosaveKey).catch(() => {});
  store.dirty = true;
  store.version += 1;
  store.emit("doc", {});   // (the title says it's edited, and closing asks first)
  canvas.fit();
  announce(`Recovered ${s.title} as it was at ${when}${s.doc_path ? "; Save puts it back in its file" : ""}`);
}
function offerRecovery(saved) {
  const list = h("ul", { class: "recovery-list" });
  const deleteAll = h("button", { type: "button", class: "btn" }, "Delete all");
  let items = saved, dlg = null;
  const show = (left) => {
    items = left;
    if (!items.length) { dlg?.close(); return; }
    list.replaceChildren(...items.map((s) => {
      const when = new Date(s.modified * 1000).toLocaleString();
      const what = `${s.pages} page${s.pages === 1 ? "" : "s"}, ${s.objects} object${s.objects === 1 ? "" : "s"} · ${when}`;
      return h("li", {},
        h("div", { class: "recovery-name" }, s.title), h("div", { class: "hint" }, what),
        h("div", { class: "button-row" },
          button(`Recover ${s.title}, ${when}`, () => { dlg.close(); recover(s, s.path, when); }, "Recover", "primary"),
          button(`Earlier copies of ${s.title}`, async (e) => {
            const row = e.target.closest("li"), earlier = await rpc("recovery_history", s.key).catch(() => []);
            row.querySelector(".recovery-earlier")?.remove();
            row.append(h("ul", { class: "recovery-earlier" }, ...(earlier.length ? earlier.map((c) => {
              const at = new Date(c.modified * 1000).toLocaleString();
              return h("li", {}, button(`Recover ${s.title} as it was at ${at}`, () => { dlg.close(); recover(s, c.path, at); }, at, "link"));
            }) : [h("li", { class: "hint" }, "No earlier copies (a saved figure's are in File ▸ History…)")])));
          }, "Earlier copies…"),
          button(`Delete ${s.title}, ${when}`, async () => {
            if (!(await panels.confirmDeleteRecovery(1))) return;
            show(await rpc("delete_autosaves", [s.path], store.autosaveKey));
            announce(`Deleted the unsaved copy of ${s.title}`);
          }, "Delete")));
    }));
  };
  deleteAll.addEventListener("click", async () => {
    if (!(await panels.confirmDeleteRecovery(items.length))) return;
    show(await rpc("delete_autosaves", items.map((s) => s.path), store.autosaveKey));
    announce("Deleted all unsaved work from earlier sessions");
  });
  show(saved);
  dlg = panels.dialog("Recover unsaved work?", h("div", {},
    h("p", {}, "mosaic kept copies of documents that weren't saved:"), list), [deleteAll], "Not now");
}

start().catch((err) => {
  console.error(err);
  document.body.prepend(Object.assign(document.createElement("p"), { className: "fatal", textContent: `mosaic couldn't start: ${err.message}` }));
});

export { app };
