// The page canvas: rendering, selection, direct manipulation, drawing tools, cropping, in-place
// text editing, the grid, guides and snapping. Page coordinates are points; 100% zoom is true size.

import { assetUrl, rpc } from "./api.js";
import { store } from "./store.js";
import { fusable, fuseMembers, fusedAreas, fusedDrawing, fusedId, fusedIn, fusedKey, topPicture } from "./fuse.js";
import { followGrids } from "./gridlayout.js";
import { asLabel, followLabels, labelLetter, pageLabels, panelAt } from "./labels.js";
import { finishEdits } from "./symbols.js";
import { fitFreehand, moveHandle, moveNode, nearestOn, ringsOf, segments, splitAt, toLocal, toPageOf, toggleSmooth, writeRings } from "./pen.js";
import { barPreview, beside, followScaleBars, gapEdge, gapHandleAt, keepBar, measuredText, sourceToPage } from "./scalebar.js";
import { followZooms, noteZooms } from "./zoom.js";
import { calloutsIn, carryCallout, followCallouts, isBracket, isCallout, isLeader, isZoom, labelOf, listed, partOf, wordsOf } from "./callout.js";
import { calloutTool } from "./callouttool.js";
import { spanTool } from "./calloutspan.js";
import { cutTool } from "./calloutcuttool.js";
import { fuseCutTool } from "./fusecut.js";
import { followLifted, isLifted, isPlot, lift, noteLifted, plotTexts, plotTextsNow, quadOnPage, remapCopies, shownVariants, textAt } from "./liftedtext.js";
import { across, bracketGapEdge, bracketStroke, keepBar as keepBracketBar, labelLook, labelRoom, plainOf, setPlainLabel, syncLabels, trimRuns,
  upgradeItems } from "./brackets.js";
import { applyTextStyle } from "./textstyles.js";
import { collapsed, formatText, insertText, ordered, paraLength, plainParagraphs, removeRange, sliceText } from "./textformat.js";
import { SUBSCRIPT, SUPERSCRIPT, canonical, caretElement, fillEditor, lookAt, placeMarker, readEditor, restyle, toPoint, toPosition } from "./richtext.js";
import {
  PX_PER_PT, announce, apply, clamp, clone, describeItem, distToSegment, edgeReach, emptyShape, frameMatrix, h, hitItem, invert, isMac,
  itemBBox, itemLabel, itemCorners, itemsBBox, keepFieldKeys, lengthText, lineMidpoints, lineSamples, mul, nearestStretch,
  fmt, pointInPoly, rotate, roundStep, s, shapeCatalog, svgMatrix, tabBase, translate, uid,
} from "./util.js";
import { sideOf as tabSide } from "./tabgeom.js";
import { followTabs, isTabbed, mirrorTabs, remapTabs, scaleRows, scaleTab, setOut, tabsBehind, tabsOf } from "./tabs.js";
import { shiftOf } from "./wordplace.js";
import { frameEnd, tabTool } from "./tabtool.js";

// The zoom's limits: 5% to 4000% (the top raised from 3200% on 27 Nov 2026)
export const ZOOM_MIN = 0.05, ZOOM_MAX = 40;
const HANDLE = 8;             // handle size, CSS px
const SNAP_PX = 6;            // snapping distance, CSS px
const GUIDE_HIT = 4;          // how near (CSS px) the pointer must be to grab a guide
const SITE_PX = 8;            // how near (CSS px) a line end must come to attach to a connection point
const GRID_MIN_PX = 6;        // grid lines closer than this on screen aren't drawn, or snapped to
const ROT_OFFSET = 24;        // rotation handle distance above the frame, CSS px
const ROT_SNAP = 4;           // turning by the handle pulls onto 0°, 45°, 90°… within this many degrees
const AUTOFIT_EXTRA = 9 / 128;   // points the engine adds under a box's text (textlayout.py)
const KIND_PT = 6;            // an end on a fused outline goes to a point of another kind only this much nearer (pt)
const PIVOT_R = 5;            // a pivot point's circle, and how near a press takes it, CSS px
const PIVOT_ROOM = 44;        // a pivot in the middle shows only where the outline is this big, CSS px
const SEL_GAP = 6;            // the selection box and its handles stand this far outside the object, CSS px
const REACH = 64;             // scrolling stops with this much of the page and its objects still in view, CSS px
const HIT = document.createElement("canvas").getContext("2d");   // tells whether a point is on a shape's outline
HIT.lineJoin = HIT.lineCap = "round";
const SVG_PREVIEW_LIMIT = 8e6; // bigger SVGs preview as rendered PDFs for speed
// Those PDF previews are drawn at twice the scale the screen needs (to the next power of two, at most
// 16x): drawn at just the screen's scale, dense plots (heatmaps of thousands of rows) looked soft, their
// rows averaged once by the PDF renderer and again when the preview was fitted to the zoom (2026-11-23)
const PREVIEW_OVERSAMPLE = 2;
// A rendered PDF's whole drawing is at most this many pixels (64 MB once decoded): zoomed in further,
// only the part in view is drawn that sharply, over it. A plot 7 x 4 in drawn whole at 16x was 37
// million pixels (149 MB), and four of them took 220 ms to show after each zoom (2026-12-14)
const PREVIEW_PIXELS = 16e6;
// A picture's drawing says when it has loaded (an SVG <image> has no .complete): .loaded, for
// whatever waits on it, such as the self-test
const loadedMark = (img) => {
  const done = () => { img.loaded = true; };
  img.addEventListener("load", done, { once: true });
  img.addEventListener("error", done, { once: true });
};
const DEFAULT_SIZE = (72 / 2.54) * 2;   // a click (or Enter) with a drawing tool places a 2 cm object
// The notes over the page (a preview on, editing inside a group, a finished export): presses on
// them and their buttons are theirs, not the page's
const NOTES = ".cvd-note, .preview-note, .scope-note, .done-note";
// Colour vision previews: linear-RGB matrices, Machado, Oliveira & Fernandes 2009 at full strength
export const COLOUR_VISION = {
  deuteranopia: { name: "deuteranopia (red-green, no green cones)",
    rows: [[0.367322, 0.860646, -0.227968], [0.280085, 0.672501, 0.047413], [-0.011820, 0.042940, 0.968881]] },
  protanopia: { name: "protanopia (red-green, no red cones)",
    rows: [[0.152286, 1.052583, -0.204868], [0.114503, 0.786281, 0.099216], [-0.003882, -0.048116, 1.051998]] },
  tritanopia: { name: "tritanopia (blue-yellow, no blue cones)",
    rows: [[1.255528, -0.076749, -0.178779], [-0.078411, 0.930809, 0.147602], [0.004733, 0.691367, 0.303900]] },
  greyscale: { name: "greyscale", rows: [[0.2126, 0.7152, 0.0722], [0.2126, 0.7152, 0.0722], [0.2126, 0.7152, 0.0722]] },
};
// A preview's matrix as an feColorMatrix's values (alpha kept), or null for normal vision
export function visionMatrix(mode) {
  const m = COLOUR_VISION[mode];
  return m ? m.rows.map((r) => `${r.join(" ")} 0 0`).join(" ") + " 0 0 0 1 0" : null;
}
// The drawing tools that make preset shapes, and which preset each draws
const TOOL_GEOMS = { rect: "rect", roundrect: "roundRect", ellipse: "ellipse", triangle: "triangle", arc: "arc",
  bracket: "rightBracket" };
// The key held to add objects to the selection a click at a time: ⌘ on a Mac (where Control-click
// is a right-click), Ctrl elsewhere
const addKey = (e) => e.metaKey || (e.ctrlKey && !isMac);
// Whether any of the stretch from a to b lies in a box [x0, y0, x1, y1] (Liang-Barsky clipping)
function segInBox([ax, ay], [bx, by], [x0, y0, x1, y1]) {
  const dx = bx - ax, dy = by - ay;
  let t0 = 0, t1 = 1;
  for (const [p, q] of [[-dx, ax - x0], [dx, x1 - ax], [-dy, ay - y0], [dy, y1 - ay]]) {
    if (p === 0) {
      if (q < 0) return false;
      continue;
    }
    const r = q / p;
    if (p < 0) { if (r > t1) return false; t0 = Math.max(t0, r); }
    else { if (r < t0) return false; t1 = Math.min(t1, r); }
  }
  return true;
}

export const canvas = {
  zoom: 1,
  panX: 48,
  panY: 48,
  tool: "select",
  shapeGeom: null,           // the preset the Shapes menu's tool draws
  els: new Map(),            // item id -> {g, key, geomKey, origin}
  pending: new Map(),        // item id -> item awaiting the engine
  op: null,
  cropping: null,
  editing: null,
  spaceDown: false,
  snapGuides: [],
  cutting: null,           // a callout whose outlines' parts are being chosen (calloutcuttool.js)
  fuseCutting: null,       // a fused group whose line's parts are being chosen (fusecut.js)
  reordering: false,         // objects are being dragged in the Objects list (panels.js)
  onToolChange: null,
  defaults: null,

  init(stage) {
    this.stage = stage;
    this.svg = s("svg", { class: "scene", "aria-hidden": "true" });
    this.view = s("g");
    this.pageShadow = s("rect", { class: "page-shadow" });
    this.pageRect = s("rect", { class: "page" });
    this.itemsLayer = s("g", { class: "items" });
    this.ghostLayer = s("g", { class: "ghost" });
    // The grid and guides lie over the objects (pictures would hide them) and under the handles
    this.gridLayer = s("g", { class: "grid" });
    this.guidesLayer = s("g", { class: "guides" });
    // Over the objects too: what's off the page dimmed, and the page's edge (drawPageAids)
    this.offPageVeil = s("path", { class: "off-page-veil", "fill-rule": "evenodd" });
    this.pageEdge = s("rect", { class: "page-edge" });
    this.view.append(this.pageShadow, this.pageRect, this.ghostLayer, this.itemsLayer, this.offPageVeil, this.gridLayer,
      this.pageEdge, this.guidesLayer);
    this.overlay = s("g", { class: "overlay" });
    this.cvdMatrix = s("feColorMatrix", { type: "matrix" });
    const cvd = s("filter", { id: "fa-cvd", "color-interpolation-filters": "linearRGB" });
    this.defs = s("defs");
    cvd.append(this.cvdMatrix);
    // Preview cuts the objects off at the page's edge
    this.pageClipRect = s("rect", { x: 0, y: 0 });
    const pageClip = s("clipPath", { id: "fa-page-clip", clipPathUnits: "userSpaceOnUse" });
    pageClip.append(this.pageClipRect);
    this.defs.append(cvd, pageClip);
    this.svg.append(this.defs, this.view, this.overlay);
    stage.append(this.svg);
    this.cvdNote = h("div", { class: "cvd-note", role: "status", hidden: true });
    this.scopeNote = h("div", { class: "scope-note", role: "status", hidden: true });
    this.previewNote = h("div", { class: "preview-note", role: "status", hidden: true });
    // Notes along the top of the page, one under another (an export's goes here too: panels.doneNote)
    this.notes = h("div", { class: "stage-notes" }, this.previewNote, this.cvdNote);
    stage.append(this.notes, this.scopeNote);
    this.setRulers(this.defaults?.show_rulers !== false);
    store.afterChange = (doc) => this.followLinks(doc);
    store.afterLoad = (doc) => noteFollowers(doc);
    // (the Mac's own writing help off as you type in a box: no predictions, no corrections; the
    // window's underlines under words and smart quotes are off too, window.py writinghelp)
    this.editor = h("div", { class: "text-editor", contenteditable: "true", spellcheck: "false", autocorrect: "off", writingsuggestions: "false", hidden: true,
      role: "textbox", "aria-multiline": "true", "aria-label": "Text being edited" });
    stage.append(this.editor);
    new ResizeObserver(() => this.layout()).observe(stage);
    stage.addEventListener("pointerdown", (e) => this.pointerDown(e));
    stage.addEventListener("pointermove", (e) => this.pointerMove(e));
    stage.addEventListener("pointerup", (e) => this.pointerUp(e));
    stage.addEventListener("pointercancel", (e) => this.pointerUp(e, true));
    stage.addEventListener("dblclick", (e) => this.doubleClick(e));
    stage.addEventListener("wheel", (e) => this.wheel(e), { passive: false });
    stage.addEventListener("contextmenu", (e) => {
      if (this.editing && this.editor.contains(e.target)) return;   // text being typed keeps its own menu
      e.preventDefault();
      if (this.op || e.target.closest?.(NOTES)) return;
      if (this.editing) this.commitEdit();
      if (this.cropping) this.endCrop();
      this.onContextMenu?.(e.clientX, e.clientY);
    });
    this.editor.addEventListener("keydown", (e) => this.editorKey(e));
    this.editor.addEventListener("beforeinput", (e) => this.editorBeforeInput(e));
    // While a box is typed in, the web view's own undo (one list for the whole page) takes back
    // only typing since the editor was last filled: past that it would reach other fields'
    // typing (a page's name, focused and changed: 7 Dec 2026) and HTML the editor no longer has
    document.addEventListener("beforeinput", (e) => {
      const ed = this.editing;
      if (!ed || (e.inputType !== "historyUndo" && e.inputType !== "historyRedo")) return;
      if (e.target !== this.editor && !this.editor.contains(e.target)) e.preventDefault();
      else if (e.inputType === "historyUndo" && !ed.typed) e.preventDefault();
    }, true);
    this.editor.addEventListener("copy", (e) => this.editorCopy(e, false));
    this.editor.addEventListener("cut", (e) => this.editorCopy(e, true));
    this.editor.addEventListener("paste", (e) => this.editorPaste(e));
    // Typing after a change from the ribbon: ⌘Z is the text's own again (undoTyping), until the
    // text's own undo has taken all that typing back (then the next ⌘Z takes back the change)
    this.editor.addEventListener("input", (e) => {
      if (!this.editing) return;
      this.editing.typed = !(e.inputType === "historyUndo" && JSON.stringify(this.editorModel()) === this.editing.parsed);
      this.typedInTab();
    });
    store.on((what, detail) => {
      if (what === "doc") { this.render(detail); this.loadPlotLines(); }
      else if (what === "selection") this.drawOverlay();
      else if (what === "page") { this.els.clear(); this.itemsLayer.replaceChildren(); this.fit(); }
    });
  },

  // View ------------------------------------------------------------------------

  get k() { return this.zoom * PX_PER_PT; },
  // The view's size changed (the window resized, zoomed or made full screen, a side panel's width
  // dragged): at Fit, the page is fitted to the new size (View > Fit on Window Resize, on unless
  // switched off); at a zoom of one's own, the zoom stays and the point that was in the middle of
  // the view stays in the middle. keep: the caller has placed the page itself (setRulers)
  layout(keep = false) {
    const r = this.stage.getBoundingClientRect();
    this.svg.setAttribute("width", r.width);
    this.svg.setAttribute("height", r.height);
    const was = this.viewSize, now = [r.width, r.height];
    if (now[0] > 0 && now[1] > 0) this.viewSize = now;
    const step = !keep && was && now[0] > 0 && now[1] > 0 ? resizeStep(was, now, this.atFit(), this.defaults?.fit_on_resize !== false) : null;
    if (step === "fit") return this.fit();
    if (step) {
      this.panX += step[0];
      this.panY += step[1];
    }
    this.applyView();
  },
  // At Fit: the zoom is still the one Fit gave it (scrolling about at it doesn't count as a zoom
  // of one's own; zooming in or out, or typing a zoom, does)
  atFit() { return this.fitZoom != null && Math.abs(this.zoom - this.fitZoom) < 1e-9; },
  applyView() {
    this.keepInReach();
    this.view.setAttribute("transform", `translate(${this.panX} ${this.panY}) scale(${this.k})`);
    this.drawGrid();
    this.drawOverlay();
    this.drawGuidePreview();
    this.updatePreviews();
    this.positionEditor();
    document.dispatchEvent(new CustomEvent("fa-zoom", { detail: this.zoom }));
  },
  fit() {
    if (!store.doc) return;
    const p = store.page();
    const r = this.stage.getBoundingClientRect();
    const z = Math.min((r.width - 64) / (p.width * PX_PER_PT), (r.height - 64) / (p.height * PX_PER_PT));
    this.zoom = clamp(z, ZOOM_MIN, ZOOM_MAX);
    this.fitZoom = this.zoom;
    if (r.width > 0 && r.height > 0) this.viewSize = [r.width, r.height];
    this.panX = (r.width - p.width * this.k) / 2;
    this.panY = (r.height - p.height * this.k) / 2;
    this.applyView();
  },
  // Scrolling goes anywhere round the page, objects off it included, but stops while the last
  // REACH px of the page and its objects are still in view, so they can't be lost off the edge
  keepInReach() {
    if (!store.doc) return;
    const p = store.page(), r = this.stage.getBoundingClientRect(), k = this.k;
    let [x0, y0, x1, y1] = [0, 0, p.width, p.height];
    for (const it of p.items) {
      const b = itemBBox(it);
      [x0, y0, x1, y1] = [Math.min(x0, b[0]), Math.min(y0, b[1]), Math.max(x1, b[2]), Math.max(y1, b[3])];
    }
    this.panX = clamp(this.panX, REACH - x1 * k, r.width - REACH - x0 * k);
    this.panY = clamp(this.panY, REACH - y1 * k, r.height - REACH - y0 * k);
  },
  // The page in the middle of the view, at the zoom it has
  centre() {
    if (!store.doc) return;
    const p = store.page(), r = this.stage.getBoundingClientRect();
    this.panX = (r.width - p.width * this.k) / 2;
    this.panY = (r.height - p.height * this.k) / 2;
    this.applyView();
  },
  setZoom(z, cx, cy) {
    const r = this.stage.getBoundingClientRect();
    cx = cx ?? r.width / 2;
    cy = cy ?? r.height / 2;
    const [px, py] = this.toPage(cx, cy);
    this.zoom = clamp(z, ZOOM_MIN, ZOOM_MAX);
    this.panX = cx - px * this.k;
    this.panY = cy - py * this.k;
    this.applyView();
  },
  toPage(x, y) { return [(x - this.panX) / this.k, (y - this.panY) / this.k]; },
  toScreen(x, y) { return [this.panX + x * this.k, this.panY + y * this.k]; },
  eventPoint(e) {
    const r = this.stage.getBoundingClientRect();
    return [e.clientX - r.left, e.clientY - r.top];
  },

  // Rendering -------------------------------------------------------------------------

  render(detail = {}) {
    if (!store.doc) return;
    const page = store.page();
    this.pageRect.setAttribute("width", page.width);
    this.pageRect.setAttribute("height", page.height);
    this.pageRect.setAttribute("fill", page.background || "#ffffff");
    this.pageRect.classList.toggle("transparent", !page.background);
    this.pageShadow.setAttribute("width", page.width);
    this.pageShadow.setAttribute("height", page.height);
    this.drawPageAids();
    const seen = new Set();
    this.overs = new Map();   // (a fused outline's line over its pictures, by the picture it goes just over: syncFused)
    this.syncChildren(this.itemsLayer, page.items, seen);
    for (const id of [...this.els.keys()]) if (!seen.has(id)) { const e = this.els.get(id); e.g.remove(); e.over?.remove(); this.els.delete(id); }
    this.markScope();
    this.flushResolve();
    this.drawGrid();
    this.drawGuides();
    this.drawOverlay();
    if (this.cropping) this.drawGhost();
    if (this.editing) this.positionEditor();   // (a box fitted to its text again, after a change from the ribbon)
  },
  // Inside a group being edited (isolation mode), everything outside it is faded, and a note
  // over the page names the group, with a button to leave it
  markScope() {
    for (const e of this.els.values()) e.g.classList.remove("outside-scope");
    let items = store.page().items;
    const names = [];
    for (const id of store.scope) {
      // (Not while objects are dragged in the Objects list, so the new order shows plainly)
      if (!this.reordering) for (const it of items) if (it.id !== id) this.els.get(it.id)?.g.classList.add("outside-scope");
      const g = items.find((it) => it.id === id);
      if (!g) break;
      names.push(itemLabel(g, store.doc));
      items = g.items;
    }
    this.scopeNote.hidden = !names.length;
    if (names.length && this.scopeNote.dataset.path !== store.scope.join("/")) {
      this.scopeNote.dataset.path = store.scope.join("/");
      this.scopeNote.replaceChildren(`Editing inside ${names.join(" › ")} `, h("button", { type: "button", class: "btn",
        onclick: () => { store.exitGroup(); announce("Left the group"); } }, "Leave group"));
    } else if (!names.length) this.scopeNote.dataset.path = "";
  },
  // `fused`: the ids drawn as one outline here (fuse.js), their own drawing hidden but for its
  // text (a picture's but for its border); `one`: the group whose outline that is, drawn just under
  // the lowest of them, and what of it goes over its pictures just over the topmost (this.overs).
  // How many elements `parent` holds now
  syncChildren(parent, items, seen, fused = null, one = null) {
    const taken = one && new Set(fusedAreas(one).map((a) => a.id)), holds = (it) => taken.has(it.id) || (!it.clip && !!it.items?.some(holds));
    const lead = one ? items.findIndex((it) => fuseMembers([it]).length || holds(it)) : -1;
    let at = 0;
    const put = (el) => { if (parent.children[at] !== el) parent.insertBefore(el, parent.children[at] || null); at++; };
    items.forEach((it, i) => {
      if (i === lead) put(this.syncFused(one, seen));
      seen.add(it.id);
      let e = this.els.get(it.id);
      if (!e) {
        e = { g: s("g", { "data-id": it.id }), key: null };
        this.els.set(it.id, e);
      }
      put(e.g);
      e.g.style.display = it.hidden ? "none" : "";
      const part = !!fused?.has(it.id);
      e.g.classList.toggle("fused-part", part && it.type !== "picture");
      e.g.classList.toggle("fused-border", part && it.type === "picture");
      if (this.overs.has(it.id)) put(this.overs.get(it.id));
      if (it.type === "group") {
        e.g.removeAttribute("transform");
        const parts = fused && !it.clip ? null : fusedIn(it);
        const held = this.syncChildren(e.g, it.items, seen, parts ? this.fusedIds(it, parts) : it.clip ? null : fused, parts ? it : null);
        while (e.g.children.length > held) e.g.lastChild.remove();
        // A clipping mask: the top part's shape clips the rest and isn't drawn itself
        const mask = it.clip && it.items.length > 1 ? it.items[it.items.length - 1] : null;
        if (mask) this.els.get(mask.id).g.style.display = "none";
        this.clipTo(e, it.id, mask, false);
      } else if (it.type === "picture") {
        this.renderPicture(it, e);
      } else {
        this.renderVector(it, e);
      }
    });
    return at;
  },
  // The merged outline of a group's lines, arrows and shapes (Fuse outlines), from the engine as
  // the rest is, among the group's own objects: its element, to go under the lowest of them. With
  // pictures' borders in it, its line goes over the topmost of those pictures, an element of its own
  // (e.over), put there as the pictures are (syncChildren)
  syncFused(group, seen) {
    const drawing = this.fusedNow(group);
    seen.add(drawing.id);
    let e = this.els.get(drawing.id);
    if (!e) {
      e = { g: s("g", { class: "fused-outline" }), key: null };
      this.els.set(drawing.id, e);
    }
    const top = topPicture(group);
    if (top) this.overs.set(top.id, e.over ||= s("g", { class: "fused-outline fused-over" }));
    else if (e.over) { e.over.remove(); e.over = null; }
    this.renderVector(drawing, e);
    return e.g;
  },
  // (their own drawings show until the merged one is there to take their place)
  fusedIds(group, parts) {
    const e = this.els.get(fusedId(group));
    return new Set(e?.g.firstChild || e?.over?.firstChild ? [...fusedAreas(group, parts), ...parts].map((p) => p.id) : []);
  },
  fusedNow: (group) => fusedDrawing(group, (id) => findDeep(store.items(), id)),
  // Pictures are drawn here directly: the frame maps the cropped source box
  renderPicture(it, e) {
    const stored = store.doc.assets[it.asset];
    if (!stored) return;
    // (a plot with text lifted out in dangerous mode: its copy without that text, once it's made)
    const asset = { ...stored, variants: shownVariants(it, stored, () => this.updatePreviews()) };
    const url = this.previewUrl(it, asset);
    const key = JSON.stringify([it.frame, it.crop, it.rot, it.flip_h, it.flip_v, it.opacity, it.page_index,
      asset.variants, this.previewVariant(asset, it).kind, it.mask]);
    if (e.key === key && e.img?.isConnected) {
      if (e.url !== url) this.swapPreview(e, url);   // only a sharper (or lighter) drawing for a new zoom
      this.showDetail(e, this.previewDetail(it, asset));
      this.drawBorder(it, e);
      return;
    }
    e.key = key;
    e.url = url;
    e.detailUrl = null;
    const [sw, sh] = (asset.page_sizes && asset.page_sizes[it.page_index || 0]) || asset.size_pt;
    const [l, t, r, b] = it.crop || [0, 0, 0, 0];
    const x0 = l * sw, y0 = t * sh, x1 = sw - r * sw, y1 = sh - b * sh;
    const m = frameMatrix(it.frame, it.rot || 0, it.flip_h, it.flip_v);
    const inner = s("svg", { x: 0, y: 0, width: Math.max(it.frame[2], 1e-3), height: Math.max(it.frame[3], 1e-3),
      viewBox: `${x0} ${y0} ${Math.max(x1 - x0, 1e-6)} ${Math.max(y1 - y0, 1e-6)}`, preserveAspectRatio: "none",
      overflow: "hidden" });
    const img = s("image", { width: sw, height: sh, preserveAspectRatio: "none" });
    loadedMark(img);
    img.setAttribute("href", url);
    inner.append(img);
    e.img = img;
    // (a shape crop clips this, in the frame's own units: on the inner svg it would be in the file's)
    const framed = s("g");
    framed.append(inner);
    // (faded on its own, the border not, as in the exports; or with its border, all as one: drawBorder)
    e.framed = framed;
    e.g.replaceChildren(framed);
    e.g.setAttribute("transform", svgMatrix(m));
    this.clipTo(e, it.id, it.mask ? it : null, true, framed);   // cropped to a shape, in its own frame
    this.showDetail(e, this.previewDetail(it, asset));
    this.drawBorder(it, e);
  },
  // A picture's border, round its frame or the shape it's cropped to, and the outline round that border: from the
  // engine, as the exports draw them (resolve.picture_border), in the frame's own points over the picture. Asked for
  // again only when the border, its outline, the frame's size or the crop shape change; until the engine's drawing
  // comes, a plain line shows the border (and while it's changed, what was drawn before)
  // The picture's transparency fades the picture alone, or (border.fade) picture, border and outline as one layer, as
  // resolve._picture has them, so the picture doesn't show darker under the half of the border over its edge
  drawBorder(it, e) {
    const b = it.border?.width > 0 ? it.border : null, op = it.opacity ?? 1, together = !!b?.fade && op < 1;
    e.framed?.setAttribute("opacity", together ? 1 : op);
    if (together) e.g.setAttribute("opacity", op); else e.g.removeAttribute("opacity");
    const key = b ? JSON.stringify([it.frame[2], it.frame[3], it.mask, { ...b, fade: undefined }, it.outline]) : null;
    if (!e.borderEl) e.borderEl = s("g", { class: "picture-border" });
    if (e.borderEl.parentNode !== e.g || e.g.lastChild !== e.borderEl) e.g.append(e.borderEl);
    if (e.borderKey === key) return;
    e.borderKey = key;
    if (!b) { e.borderEl.replaceChildren(); return; }
    if (!e.borderEl.firstChild && !it.mask) {
      e.borderEl.append(s("rect", { fill: "none", stroke: b.color || "#000000", "stroke-width": b.width, "stroke-opacity": b.opacity ?? 1,
        x: 0, y: 0, width: it.frame[2], height: it.frame[3] }));
    }
    rpc("picture_border", { ...it, frame: [0, 0, it.frame[2], it.frame[3]], rot: 0, flip_h: false, flip_v: false }).then((res) => {
      if (e.borderKey === key) e.borderEl.innerHTML = res?.svg || "";
    }).catch((err) => console.error(err));
  },
  // A clip from the engine (area_path): a picture's crop shape in its frame, or a clipping
  // mask's shape on the page. Asked for again only when the shape changes
  clipTo(e, id, source, local, target = e.g) {
    const key = source ? JSON.stringify([local, source.type, source.geom, source.frame, source.rot, source.flip_h, source.flip_v,
      source.adj, source.rounding, source.round_joins, source.path, source.mask, source.fill?.even_odd]) : null;
    const cid = `fa-area-${id}`;
    if (e.clipKey === key) {   // the same clip, put back on a redrawn picture
      if (key && e.clipD) target.setAttribute("clip-path", `url(#${cid})`);
      return;
    }
    e.clipKey = key;
    e.clipD = null;
    if (!key) {
      target.removeAttribute("clip-path");
      this.defs.querySelector(`[id="${cid}"]`)?.remove();
      return;
    }
    rpc("area_path", source, local).then((res) => {
      if (e.clipKey !== key) return;   // changed again meanwhile
      let cp = this.defs.querySelector(`[id="${cid}"]`);
      if (!cp) {
        cp = s("clipPath", { id: cid, clipPathUnits: "userSpaceOnUse" });
        cp.append(s("path"));
        this.defs.append(cp);
      }
      cp.firstChild.setAttribute("d", res?.d || "M0 0");
      cp.firstChild.setAttribute("clip-rule", res?.even_odd ? "evenodd" : "nonzero");
      e.clipD = res?.d || "M0 0";
      target.setAttribute("clip-path", `url(#${cid})`);
    }).catch((err) => console.error(err));
  },
  // The copy a picture is drawn from: the one its PDF export uses (assets.SourceResolver.for_pdf),
  // which the PNG, TIFF and JPEG exports are drawn from too, so what's on screen is what's exported.
  // R lays out a plot's PDF and SVG a little differently (an italic "P." is ~0.6 pt wider in its
  // PDF), so a plot saved as both shows its PDF. "Export from" (it.source) picks the copy for every
  // export, and so for the screen too. SVG copies (View tab, View menu and Settings; plot_preview_svg)
  // shows the SVG instead, as the SVG and PowerPoint exports use it
  previewVariant(asset, it) {
    const v = asset.variants;
    const own = it?.source && it.source !== "auto" && v[it.source] ? it.source : null;
    const order = own ? [own] : this.defaults?.plot_preview_svg ? ["svg", "pdf", "png", "tiff", "jpeg"]
      : ["pdf", "svg", "png", "tiff", "jpeg"];
    const kind = order.find((k) => v[k]) || Object.keys(v)[0];
    // (an SVG too big to draw quickly is drawn from its PDF copy, rendered)
    if (kind === "svg" && v.svg.bytes >= SVG_PREVIEW_LIMIT && v.pdf) return v.pdf;
    return v[kind];
  },
  // Plots whose screen copy isn't the one some export uses: [asset, the copy shown, the one exported]
  previewDiffers(it, format) {
    const a = it?.type === "picture" && store.doc.assets[it.asset];
    if (!a || !a.variants.pdf || !a.variants.svg || (it.source && it.source !== "auto")) return null;
    const shown = this.previewVariant(a, it).kind, used = format === "svg" || format === "pptx" ? "svg" : "pdf";
    return shown === used ? null : [a, shown, used];
  },
  // A new zoom's drawing of a rendered PDF goes over the one showing, which stays until it has
  // loaded, so zooming never blanks a picture; then the older drawings go
  swapPreview(e, url) {
    e.url = url;
    const next = s("image", { width: e.img.getAttribute("width"), height: e.img.getAttribute("height"), preserveAspectRatio: "none" });
    loadedMark(next);
    const done = () => {
      let o = next.previousElementSibling;
      while (o?.tagName === "image") { const prev = o.previousElementSibling; o.remove(); o = prev; }
    };
    next.addEventListener("load", done, { once: true });
    next.addEventListener("error", done, { once: true });
    next.setAttribute("href", url);
    e.img.after(next);
    e.img = next;
  },
  previewBucket(it) {
    const asset = store.doc.assets[it.asset];
    const v = asset && this.previewVariant(asset, it);
    if (!v || v.kind !== "pdf") return 0;
    const [sw] = asset.size_pt;
    const [l, , r] = it.crop || [0, 0, 0, 0];
    const pictureScale = it.frame[2] / Math.max(sw * (1 - l - r), 1e-6);
    const need = this.k * (window.devicePixelRatio || 1) * pictureScale * PREVIEW_OVERSAMPLE;
    return Math.min(16, 2 ** Math.ceil(Math.log2(Math.max(need, 0.5))));
  },
  // The scale a rendered PDF is drawn whole at: the zoom's, or less where that's over PREVIEW_PIXELS
  wholeBucket(it, asset) {
    const [sw, sh] = (asset.page_sizes && asset.page_sizes[it.page_index || 0]) || asset.size_pt;
    let b = this.previewBucket(it);
    while (b > 0.5 && sw * sh * b * b > PREVIEW_PIXELS) b /= 2;
    return b;
  },
  previewUrl(it, asset) {
    const v = this.previewVariant(asset, it);
    return assetUrl(v, v.kind === "pdf" ? this.wholeBucket(it, asset) : 0, it.page_index || 0);
  },
  // Zoomed past what a rendered PDF is drawn whole at: the part of it in view (with a margin, its
  // edges on a grid so a little scrolling asks for nothing new), at the zoom's scale: {url, box} in
  // the file's points, or null
  previewDetail(it, asset) {
    const v = this.previewVariant(asset, it);
    if (v.kind !== "pdf" || !this.viewSize) return null;
    const need = this.previewBucket(it);
    if (need <= this.wholeBucket(it, asset)) return null;
    const [sw, sh] = (asset.page_sizes && asset.page_sizes[it.page_index || 0]) || asset.size_pt;
    const [l, t, r, b] = it.crop || [0, 0, 0, 0];
    const sx = it.frame[2] / Math.max(sw * (1 - l - r), 1e-9), sy = it.frame[3] / Math.max(sh * (1 - t - b), 1e-9);
    const back = invert(frameMatrix(it.frame, it.rot || 0, it.flip_h, it.flip_v));
    const [vw, vh] = this.viewSize;
    const corners = [[0, 0], [vw, 0], [0, vh], [vw, vh]].map(([x, y]) => {
      const [u, w] = apply(back, ...this.toPage(x, y));
      return [u / sx + l * sw, w / sy + t * sh];
    });
    const G = 512 / need;   // (points: 512 pixels of the drawing)
    const xs = corners.map((c) => c[0]), ys = corners.map((c) => c[1]);
    const x0 = Math.max(0, Math.floor(Math.min(...xs) / G - 1) * G), x1 = Math.min(sw, Math.ceil(Math.max(...xs) / G + 1) * G);
    const y0 = Math.max(0, Math.floor(Math.min(...ys) / G - 1) * G), y1 = Math.min(sh, Math.ceil(Math.max(...ys) / G + 1) * G);
    if (x1 <= x0 || y1 <= y0) return null;   // (out of view)
    const box = [x0, y0, x1, y1].map((n) => Math.round(n * 100) / 100);
    return { url: `${assetUrl(v, need, it.page_index || 0)}&clip=${box.join(",")}`, box };
  },
  // The part in view drawn sharper over the whole drawing; a new part goes over the one showing,
  // which stays until it has loaded
  showDetail(e, d) {
    const url = d?.url || null;
    if (e.detailUrl === url || !e.img?.parentNode) return;
    e.detailUrl = url;
    const inner = e.img.parentNode;
    if (!d) {
      for (const o of inner.querySelectorAll("image.detail")) o.remove();
      return;
    }
    const [x0, y0, x1, y1] = d.box;
    const next = s("image", { class: "detail", x: x0, y: y0, width: x1 - x0, height: y1 - y0, preserveAspectRatio: "none" });
    loadedMark(next);
    const done = () => {
      let o = next.previousElementSibling;
      while (o?.classList.contains("detail")) { const prev = o.previousElementSibling; o.remove(); o = prev; }
    };
    next.addEventListener("load", done, { once: true });
    next.addEventListener("error", done, { once: true });
    next.setAttribute("href", url);
    inner.append(next);
  },
  updatePreviews() {
    if (!store.doc) return;
    const walk = (items) => items.forEach((it) => {
      if (it.type === "group") walk(it.items);
      else if (it.type === "picture") { const e = this.els.get(it.id); if (e) this.renderPicture(it, e); }
    });
    walk(store.items());
  },
  // Shapes, lines and text come from the engine as SVG (same code as SVG export)
  geomKey(it) {
    if (it.fused) return fusedKey(it);   // (a group's merged outline: fuse.js)
    const c = JSON.parse(JSON.stringify(it));
    if (c.geom === "region") {
      // An area fill follows its lines and shapes: drawn again whenever they change. Its frame
      // and seed follow from them, so they don't count
      c.lines = (c.region?.items || []).map((id) => findDeep(store.items(), id) || null);
      c.region = { items: c.region?.items };
      delete c.frame; delete c.name; delete c.alt; delete c.locked;
      return [JSON.stringify(c), [0, 0]];
    }
    // A symbol's copy is drawn again whenever a symbol changes
    if (c.type === "symbol") c.symbols = store.doc.symbols || [];
    let origin = [0, 0];
    if (c.frame) { origin = [c.frame[0], c.frame[1]]; c.frame = [0, 0, c.frame[2], c.frame[3]]; }
    if (c.points) { origin = c.points[0].slice(); c.points = c.points.map((p) => [p[0] - origin[0], p[1] - origin[1]]); }
    delete c.name; delete c.alt; delete c.locked;
    return [JSON.stringify(c), origin];
  },
  // What an object covers as drawn (its line, arrowheads, text) where it is now: the engine's
  // box, moved along with it (only moved, it isn't drawn again), or else its frame's
  drawnBox(it) {
    const e = this.els.get(it.id), [gk, origin] = this.geomKey(it);
    if (!e?.bbox || !e.origin || e.geomKey !== gk) return itemBBox(it);
    const dx = origin[0] - e.origin[0], dy = origin[1] - e.origin[1];
    return [e.bbox[0] + dx, e.bbox[1] + dy, e.bbox[2] + dx, e.bbox[3] + dy];
  },
  renderVector(it, e) {
    const [gk, origin] = this.geomKey(it);
    if (e.geomKey === gk && e.origin) {
      // Only moved: shift what's drawn instead of asking the engine again
      const dx = origin[0] - e.origin[0], dy = origin[1] - e.origin[1];
      e.g.setAttribute("transform", dx || dy ? `translate(${dx} ${dy})` : "");
      e.over?.setAttribute("transform", dx || dy ? `translate(${dx} ${dy})` : "");   // (a fused outline's line over its pictures)
      if (it.region?.at && e.regionSeed) {   // (an area found already, its lines back where they were then: carryFills)
        it.region = { ...it.region, seed: e.regionSeed };
        delete it.region.at;
      }
      return;
    }
    this.pending.set(it.id, it);
  },
  // One request to the engine at a time, always with the latest changes: during a drag the
  // drawing keeps up with the pointer without flooding the engine
  flushResolve() {
    if (!this.pending.size || this._resolveQueued) return;
    this._resolveQueued = true;
    queueMicrotask(() => { this._resolveQueued = false; this.resolveNow(); });
  },
  async resolveNow() {
    while (this._inflight) await this._inflight;
    const items = [...this.pending.values()];
    this.pending.clear();
    if (!items.length) return;
    this._inflight = this.resolveItems(items);
    try { await this._inflight; } finally { this._inflight = null; }
    if (this.pending.size) await this.resolveNow();
  },
  async resolveItems(items) {
    // What each item looked like when sent: if it changes meanwhile, it's drawn again
    const keys = items.map((it) => this.geomKey(it)), points = items.map((it) => JSON.stringify(it.region?.at));
    // Area fills need the lines and shapes round them
    const sent = new Set(items.map((it) => it.id)), context = [];
    for (const it of items) {
      for (const id of it.geom === "region" ? it.region?.items || [] : []) {
        const b = !sent.has(id) && findDeep(store.items(), id);
        if (b) { sent.add(id); context.push(b); }
      }
      for (const b of it.around || []) if (!sent.has(b.id)) { sent.add(b.id); context.push(b); }
    }
    let results;
    try {
      results = await rpc("resolve", this.assetSizes(), items, context, store.doc.symbols || []);
    } catch (err) { console.error(err); return; }
    const autofit = [], areas = [], widths = [];
    let lostNow = false;
    results.forEach((r, i) => {
      if (!this.showDrawn(items[i], r, keys[i])) return;
      if (r.autofit_frame && !(this.editing?.id === r.id && this.editing.size)) autofit.push([r.id, r.autofit_frame]);   // (a title tab being typed in is as big as what's typed)
      // A scale bar's label beside it, its letters a new width: its frame makes room (scalebar.js)
      if (r.label_w != null && items[i].type === "scalebar" && beside(items[i])
        && Math.abs(r.label_w - (items[i].label_w ?? -1)) > 0.005) widths.push([r.id, r.label_w]);
      if (r.region) areas.push([r.id, r.region, points[i]]);
      // An area fill whose lines no longer enclose an area: nothing to draw, but it keeps its last
      // outline, dashed when selected, and the panel says why (areaLost)
      if (items[i].geom === "region") {
        const e = this.els.get(r.id), lost = !r.region;
        if (e && !!e.areaLost !== lost) { e.areaLost = lost; lostNow = true; }
      }
    });
    if (lostNow) document.dispatchEvent(new CustomEvent("fa-areas"));
    if (autofit.length || areas.length || widths.length) {
      store.silent((doc) => {
        for (const [id, f] of autofit) {
          const it = findDeep(doc.pages[store.pageIndex].items, id);
          if (it) it.frame = f;
        }
        for (const [id, lw] of widths) {
          const it = findDeep(doc.pages[store.pageIndex].items, id);
          if (it && beside(it)) it.label_w = +lw.toFixed(4);
        }
        // An area fill's box and seed as its area is now; its path is kept for copying it
        for (const [id, a, point] of areas) {
          const it = findDeep(doc.pages[store.pageIndex].items, id);
          if (!it) continue;
          it.frame = a.frame;
          const e = this.els.get(id);
          if (e) e.regionPath = a.path;
          if (JSON.stringify(it.region?.at) !== point) continue;   // (turned on since: that point still counts, carryFills)
          it.region = { ...it.region, seed: a.seed };
          delete it.region.at;
          if (e) [e.regionAt, e.regionSeed] = [a.at, a.seed];
        }
      });
      this.render({});
    }
    this.drawOverlay();
  },

  assetSizes() {
    const assets = {};
    for (const [id, a] of Object.entries(store.doc.assets)) assets[id] = { size_pt: a.size_pt, page_sizes: a.page_sizes };
    return assets;
  },
  // Put what the engine drew for an item on the page; false if it's gone. `key` is the item
  // as it was drawn (geomKey), when it may have changed since
  showDrawn(it, r, key = this.geomKey(it)) {
    const e = this.els.get(r.id);
    if (!e) return false;
    const [gk, origin] = key;
    e.g.innerHTML = r.svg;
    if (e.over) { e.over.innerHTML = r.over || ""; e.over.removeAttribute("transform"); }   // (a fused outline's line over its pictures: syncFused)
    // (a bracket's label being typed in stays hidden when it's drawn again; its lines show)
    if (this.editing?.id === r.id && (it.type === "bracket" || it.tab)) for (const t of e.g.querySelectorAll("text")) t.style.visibility = "hidden";
    e.g.removeAttribute("transform");
    e.geomKey = gk;
    e.origin = origin;
    e.bbox = r.bbox;
    e.handles = r.handles || null;
    e.textBox = r.text_box || null;
    e.labelW = r.label_w ?? null;   // (a scale bar's label beside it: its letters' width as the engine measured them)
    e.textOff = r.text_off || null;   // (its words by their capitals or ink, or shifted: how far from where the line box puts them)
    e.drawnShift = shiftOf(it.text);   // (the shift they were drawn with: a title tab's handle on them goes on from there)
    if ((it.type === "scalebar" || it.type === "bracket") && e.labelGap !== (r.label_gap ?? null)) {
      e.labelGap = r.label_gap ?? null;
      if (store.selection.includes(it.id)) document.dispatchEvent(new CustomEvent("fa-labelgap"));   // (the Gap field shows it)
    }
    e.outline = r.outline ? { fill: r.outline.fill.map((d) => new Path2D(d)), line: r.outline.line.map((d) => new Path2D(d)),
      evenOdd: r.outline.even_odd, reach: r.outline.reach || 0 } : null;
    // (a merged outline just drawn takes the place of its objects' own drawings)
    if (it.fused && (r.svg || r.over)) for (const c of it.items) this.els.get(c.id)?.g.classList.add(c.type === "picture" ? "fused-border" : "fused-part");
    const before = JSON.stringify(e.sites || null), letters = JSON.stringify(e.words || null);
    e.words = r.words || null;
    e.sites = r.sites || null;
    // Changed again while the engine drew it: drawn again as it is now (7 Dec 2026: two quick
    // changes to a text, say Bold on and off, left the first one drawn until something else changed)
    const now = this.pending.get(it.id) || (it.fused ? this.fusedNow(findDeep(store.items(), it.group)) : findDeep(store.items(), it.id));
    if (now && this.geomKey(now)[0] !== gk) this.pending.set(it.id, now);
    else this.pending.delete(it.id);
    // Where its letters are has changed: a leader line to them, or a bracket they're the label of, goes there
    if (e.words && JSON.stringify(e.words) !== letters && calloutsIn(store.items()).some((g) => (isLeader(g) || isBracket(g)) && labelOf(g, (id) => store.item(id))?.id === it.id)) {
      queueMicrotask(() => { store.silent(() => {}); store.emit("doc", {}); });
    }
    // Exact connection points just arrived: attached lines take them up
    if (JSON.stringify(e.sites) !== before && this.linkedTo(it.fused ? it.group : it.id)) queueMicrotask(() => { store.silent(() => {}); store.emit("doc", {}); });
    return true;
  },

  // Overlay (screen coordinates) ------------------------------------------------------

  drawOverlay() {
    if (!this.overlay || !store.doc) return;
    const o = this.overlay;
    o.replaceChildren();
    const sel = store.selected();
    if (this.pen) {
      this.drawSnapGuides(o);
      this.drawPen(o);
      return;
    }
    if (this.pointEdit && !(sel.length === 1 && sel[0].id === this.pointEdit.id && sel[0].geom === "custom")) this.pointEdit = null;
    if (this.op?.type === "draw") {
      this.drawPreview(o);
      this.drawSnapGuides(o);
      this.drawSites(o);
      return;
    }
    if (this.tool === "callout") return this.drawCalloutTool(o);
    if (this.cutting) { if (sel.length === 1 && sel[0].id === this.cutting.id) return this.drawCut(o); setTimeout(() => { if (this.cutting) this.setTool("select"); }); }
    if (this.fuseCutting) { if (sel.length === 1 && sel[0].id === this.fuseCutting.id) return this.drawFuseCut(o); setTimeout(() => { if (this.fuseCutting) this.setTool("select"); }); }
    if (this.tool === "measure") this.drawMeasuredBefore(o);
    if (this.op?.type === "measure") {
      const [a, b] = [this.toScreen(...this.op.start), this.toScreen(...this.op.cur)];
      o.append(s("line", { class: "measure-line", x1: a[0], y1: a[1], x2: b[0], y2: b[1] }));
      return;
    }
    if (this.op?.type === "scalebar") return this.drawScaleBarGhost(o);
    this.drawSnapGuides(o);
    this.drawSites(o);
    if (this.op?.type === "guide") this.drawGuideLabel(o);
    if (this.op?.type === "marquee") {
      const [ax, ay] = this.op.start, [bx, by] = this.op.cur;
      o.append(s("rect", { class: this.op.touch ? "marquee touch" : "marquee", x: Math.min(ax, bx), y: Math.min(ay, by),
        width: Math.abs(bx - ax), height: Math.abs(by - ay) }));
    }
    if (this.editing) return;
    if (sel.length === 1 && this.pointEdit) {
      this.drawPointEdit(o, sel[0]);
    } else if (sel.length === 1 && !this.cropping) {
      this.drawAttachment(o, sel[0]);
      this.drawLostArea(o, sel[0]);
      this.drawHandles(sel[0]);
      if (this.op?.type === "rotate" && sel[0].frame) {
        const [x, y, w, hh] = sel[0].frame;
        this.drawRotateLabel(o, [x + w / 2, y + hh / 2], sel[0].rot || 0);
      }
      if (this.op?.type === "boxrotate") this.drawRotateLabel(o, this.op.mid, this.op.from + this.op.angle);
      if (this.op?.part === "turn" && this.op.moved) {
        const { frame: [x, y, w, hh], rot } = sel[0].callout.to;
        this.drawRotateLabel(o, [x + w / 2, y + hh / 2], rot || 0);
      }
      if (this.op?.type === "gap") this.drawGapLabel(o, sel[0]);
    } else if (sel.length > 1 && this.op?.type === "boxrotate") {
      this.drawBoxTurn(o, sel);
    } else if (sel.length > 1) {
      const key = this.keyObject?.();
      for (const it of sel) {
        const cls = it.id === key?.id ? "sel-outline key" : "sel-outline thin";
        o.append(it.type === "line" ? this.outline(itemCorners(it), cls) : this.outlineAround(itemCorners(it), cls));
      }
      const b = itemsBBox(sel);
      if (b) o.append(this.outlineAround([[b[0], b[1]], [b[2], b[1]], [b[2], b[3]], [b[0], b[3]]], "sel-outline"));
      for (const hd of this.boxHandles(resizable(sel))) {
        if (hd.kind === "pivot") { this.drawPivot(o, hd); continue; }
        o.append(hd.kind === "rotate" ? s("circle", { class: "handle rot", cx: hd.at[0], cy: hd.at[1], r: HANDLE / 2 + 1 })
          : s("rect", { class: "handle resize", x: hd.at[0] - HANDLE / 2, y: hd.at[1] - HANDLE / 2, width: HANDLE, height: HANDLE }));
      }
    }
    if (this.cropping) this.drawCropHandles();
    if (this.altDown && !this.op && sel.length) this.drawDistances(o, sel);
    if (this.dangerous && !this.op) this.drawPlotTexts(o);
    this.drawPeek(o);
  },
  // An object pointed at in a menu, shown on the page while it is (Fuse's Line from and Fill from)
  peek(id = null) {
    if ((this.peeked || null) === id) return;
    this.peeked = id;
    this.drawOverlay();
  },
  drawPeek(o) {
    const it = this.peeked && findDeep(store.items(), this.peeked);
    if (!it) return;
    o.append(it.type === "line" ? s("polyline", { class: "peek-line", points: lineSamples(it).map((p) => this.toScreen(...p).join(",")).join(" ") })
      : this.outlineAround(itemCorners(it), "peek"));
  },
  // An area fill whose lines don't enclose an area any more: its last outline, dashed
  drawLostArea(o, it) {
    const e = this.els.get(it.id);
    if (it.geom !== "region" || !e?.areaLost || !e.regionPath) return;
    let d = "";
    for (const sub of e.regionPath.subpaths || []) {
      for (const [op, ...v] of sub.cmds || []) {
        if (op === "Z") { d += "Z"; continue; }
        const pts = [];
        for (let k = 0; k < v.length; k += 2) pts.push(this.toScreen(v[k] + it.frame[0], v[k + 1] + it.frame[1]).join(" "));
        d += `${op}${pts.join(" ")}`;
      }
    }
    if (d) o.append(s("path", { class: "area-lost", d }));
  },
  areaLost(id) { return !!this.els.get(id)?.areaLost; },
  // A selected panel label's panel, dashed, and a line from the corner it keeps to the label
  drawAttachment(o, it) {
    const panel = it.attach && findDeep(store.items(), it.attach.to);
    if (!panel || !it.frame) return;
    const b = itemBBox(panel), corner = it.attach.corner || "tl";
    o.append(this.outlineAround([[b[0], b[1]], [b[2], b[1]], [b[2], b[3]], [b[0], b[3]]], "attach-target"));
    const c = this.toScreen(corner[1] === "r" ? b[2] : b[0], corner[0] === "b" ? b[3] : b[1]), l = this.toScreen(it.frame[0], it.frame[1]);
    o.append(s("line", { class: "attach-link", x1: c[0], y1: c[1], x2: l[0], y2: l[1] }),
      s("circle", { class: "attach-corner", cx: c[0], cy: c[1], r: 3 }));
  },
  // Option held with something selected: its distances to the object under the pointer, or to
  // the page's edges, as Figma shows them: the gap between them, or four inner distances when
  // one is inside the other
  drawDistances(o, sel) {
    const a = itemsBBox(sel);
    if (!a || !this.hoverAt) return;
    const under = this.itemAt(this.hoverAt);
    const target = under && !store.selection.includes(under.id) ? under : null;
    const page = store.page(), b = target ? itemBBox(target) : [0, 0, page.width, page.height];
    const segs = [];
    const inside = (p, q) => p[0] >= q[0] && p[2] <= q[2] && p[1] >= q[1] && p[3] <= q[3];
    if (!target || inside(a, b) || inside(b, a)) {
      const [inner, outer] = inside(a, b) || !target ? [a, b] : [b, a];
      const cx = (inner[0] + inner[2]) / 2, cy = (inner[1] + inner[3]) / 2;
      segs.push([outer[0], cy, inner[0], cy], [inner[2], cy, outer[2], cy], [cx, outer[1], cx, inner[1]], [cx, inner[3], cx, outer[3]]);
    } else {
      const ys = [Math.max(a[1], b[1]), Math.min(a[3], b[3])], xs = [Math.max(a[0], b[0]), Math.min(a[2], b[2])];
      const y = ys[0] <= ys[1] ? (ys[0] + ys[1]) / 2 : (a[1] + a[3]) / 2, x = xs[0] <= xs[1] ? (xs[0] + xs[1]) / 2 : (a[0] + a[2]) / 2;
      if (b[0] >= a[2]) segs.push([a[2], y, b[0], y]);
      else if (b[2] <= a[0]) segs.push([b[2], y, a[0], y]);
      if (b[1] >= a[3]) segs.push([x, a[3], x, b[1]]);
      else if (b[3] <= a[1]) segs.push([x, b[3], x, a[1]]);
      if (!segs.length) segs.push([a[0], y, b[0], y], [x, a[1], x, b[1]]);   // overlapping: between their left and top edges
    }
    if (target) o.append(this.outlineAround([[b[0], b[1]], [b[2], b[1]], [b[2], b[3]], [b[0], b[3]]], "distance-target"));
    const said = [];
    for (const [x0, y0, x1, y1] of segs) {
      const len = Math.hypot(x1 - x0, y1 - y0);
      if (len < 0.01) continue;
      const [p0, p1] = [this.toScreen(x0, y0), this.toScreen(x1, y1)];
      o.append(s("line", { class: "distance", x1: p0[0], y1: p0[1], x2: p1[0], y2: p1[1] }));
      const text = lengthText(len), [mx, my] = [(p0[0] + p1[0]) / 2, (p0[1] + p1[1]) / 2];
      const w = text.length * 6.2 + 8;
      o.append(s("rect", { class: "distance-label", x: mx - w / 2, y: my - 8, width: w, height: 16, rx: 3 }));
      const t = s("text", { class: "distance-text", x: mx, y: my + 4, "text-anchor": "middle" });
      t.textContent = text;
      o.append(t);
      said.push(text);
    }
    const what = target ? itemLabel(target, store.doc) : "the page's edges";
    const key = `${target?.id || "page"}:${said.join(",")}`;
    if (this.saidDistances !== key) {
      this.saidDistances = key;
      announce(`To ${what}: ${said.join(", ")}`);
    }
  },
  // Option pressed or let go (main.js), for distances on hover
  setMeasureKey(down) {
    if (this.altDown === down) return;
    this.altDown = down;
    if (this.op?.type === "marquee") this.op.touch = down;   // a box takes what it touches while Option is held
    this.saidDistances = null;
    this.drawOverlay();
  },
  outline(pts, cls) {
    return s("polygon", { class: cls, points: pts.map(([x, y]) => this.toScreen(x, y).join(",")).join(" ") });
  },
  // A box's outline (its four corners in order, on the page) drawn SEL_GAP px outside it along
  // its own sides, so the object's edges show inside it
  outlineAround(corners, cls) {
    const [a, b, c, d] = corners.map(([x, y]) => this.toScreen(x, y));
    const unit = (p, q, fallback) => {
      const l = Math.hypot(q[0] - p[0], q[1] - p[1]);
      return l > 1e-9 ? [(q[0] - p[0]) / l, (q[1] - p[1]) / l] : fallback;
    };
    const ex = unit(a, b, [1, 0]), ey = unit(a, d, [-ex[1], ex[0]]);
    const out = (p, sx, sy) => [p[0] + SEL_GAP * (sx * ex[0] + sy * ey[0]), p[1] + SEL_GAP * (sx * ex[1] + sy * ey[1])];
    const pts = [out(a, -1, -1), out(b, 1, -1), out(c, 1, 1), out(d, -1, 1)];
    return s("polygon", { class: cls, points: pts.map((p) => p.join(",")).join(" ") });
  },
  handlesFor(it) {
    if (it.locked) return [];
    if (it.type === "line" && it.route === "elbow") {
      const n = it.points.length, ends = [0, n - 1].map((i) => ({ kind: "end", index: i, at: this.toScreen(...it.points[i]) }));
      const [p1, p2] = [it.points[1], it.points[2]];
      if (n === 4 && Math.hypot(p2[0] - p1[0], p2[1] - p1[1]) > 1e-6) ends.push({ kind: "elbow", at: this.toScreen((p1[0] + p2[0]) / 2, (p1[1] + p2[1]) / 2) });
      return ends;
    }
    if (it.type === "line") {
      // Ends and middle points can be dragged; the hollow handle halfway along each stretch
      // adds a point there (dragging one on a straight arrow bends it into a curve)
      const n = it.points.length;
      const pts = it.points.map((p, i) => ({ kind: i === 0 || i === n - 1 ? "end" : "point", index: i,
        at: this.toScreen(p[0], p[1]) }));
      const mids = lineMidpoints(it).map((m) => ({ kind: "mid", index: m.index, at: this.toScreen(m.at[0], m.at[1]) }));
      return [...pts, ...mids];
    }
    if (isCallout(it)) return this.calloutHandles(it);
    if (it.type === "group") return this.boxHandles([it], groupTurn(it));
    if (it.geom === "region") return [];   // an area fill takes its shape from its lines
    const m = frameMatrix(it.frame, it.rot || 0, it.flip_h, it.flip_v);
    const [, , w, h] = it.frame;
    if (it.type === "scalebar") return this.scaleBarHandles(it, m);
    const pts = { nw: [0, 0], n: [w / 2, 0], ne: [w, 0], e: [w, h / 2], se: [w, h], s: [w / 2, h], sw: [0, h], w: [0, h / 2] };
    // The shape's own adjust handles (PowerPoint's yellow ones) come first, so they win where
    // they sit on top of a resize handle
    const adjust = it.type === "shape" ? (this.els.get(it.id)?.handles || []).map(([x, y], index) => ({
      kind: "adjust", index, at: this.toScreen(...apply(m, x, y)) })) : [];
    // Resize handles stand SEL_GAP px out from the frame, along its own sides, so they don't
    // cover the object's corners and edges
    const o0 = this.toScreen(...apply(m, 0, 0)), o1 = this.toScreen(...apply(m, 1, 0)), o2 = this.toScreen(...apply(m, 0, 1));
    const norm = ([x, y]) => { const l = Math.hypot(x, y) || 1; return [x / l, y / l]; };
    const ex = norm([o1[0] - o0[0], o1[1] - o0[1]]), ey = norm([o2[0] - o0[0], o2[1] - o0[1]]);
    const gapHandle = it.type === "bracket" ? this.bracketGapHandle(it, m) : null;
    const out = [...(gapHandle ? [gapHandle] : []), ...adjust, ...Object.entries(pts).map(([dir, [x, y]]) => {
      const [sx, sy] = [dir.includes("w") ? -1 : dir.includes("e") ? 1 : 0, dir.includes("n") ? -1 : dir.includes("s") ? 1 : 0];
      const [px, py] = this.toScreen(...apply(m, x, y));
      return { kind: "resize", dir, at: [px + SEL_GAP * (sx * ex[0] + sy * ey[0]), py + SEL_GAP * (sx * ex[1] + sy * ey[1])] };
    })];
    // Rotation handle: above the top edge along the frame's own "up"
    const r = rotate(it.rot || 0);
    const [ux, uy] = apply(r, 0, -1);
    const [tx, ty] = this.toScreen(...apply(m, w / 2, 0));
    const up = (ROT_OFFSET + SEL_GAP) * (it.flip_v ? -1 : 1);
    out.push({ kind: "rotate", at: [tx + ux * up, ty + uy * up] });
    return out;
  },
  // A group's handles, or several objects': eight round their outline as a whole that resize them
  // together (boxResizeTo), and the round one above it that turns them (boxTurnTo). Along the
  // group's own sides once it's turned (rot: groupTurn); several objects' stay level and upright on
  // the page. None on a side they have no length along (a level line has no height to stretch),
  // nor corners then
  boxHandles(items, rot = 0) {
    const vis = turnedFrame(items, rot), g = turnedFrame(items, rot, false);
    if (!vis || !g) return [];
    const wide = g.frame[2] > 1e-6, tall = g.frame[3] > 1e-6;
    const [mx, my] = this.toScreen(...vis.mid), hw = (vis.frame[2] / 2) * this.k, hh = (vis.frame[3] / 2) * this.k, m = rotate(rot);
    const at = (x, y) => { const [dx, dy] = apply(m, x, y); return [mx + dx, my + dy]; };
    const out = ["nw", "n", "ne", "e", "se", "s", "sw", "w"]
      .filter((d) => (wide || !/[ew]/.test(d)) && (tall || !/[ns]/.test(d)))
      .map((dir) => ({ kind: "resize", dir, box: true, rot,
        at: at(dir.includes("w") ? -hw - SEL_GAP : dir.includes("e") ? hw + SEL_GAP : 0, dir.includes("n") ? -hh - SEL_GAP : dir.includes("s") ? hh + SEL_GAP : 0) }));
    if (turnable(items).length) {
      out.push({ kind: "rotate", box: true, rot, at: at(0, -hh - SEL_GAP - ROT_OFFSET) });
      const pivot = this.pivotHandle(items, vis);
      if (pivot) out.push(pivot);   // (last, so it's drawn over a handle beside it; handleAt)
    }
    return out;
  },
  // Pivot point ------------------------------------------------------------------------
  //
  // The point a group turns about, by its round handle, its Rotation field, Rotate 90° and
  // Transform Again (turnPoint): the middle of its outline until it's dragged elsewhere. A group
  // keeps it (pivot: fractions of its outline along its own sides, so it moves, turns and scales
  // with the group; absent, the middle). Several objects' is kept only while they stay selected as
  // they are (loosePivot): select them again and it's back in the middle. A grid layout lays its
  // parts out level whatever their turn, so it has none

  // Where objects turn about, on the page: their pivot, or the middle of their outline (turnMiddle)
  turnPoint(items) {
    const mid = turnMiddle(items);
    if (!mid) return null;
    if (items.length === 1) return pivotPoint(items[0]) || mid;
    return this.loosePivotOf(items) || mid;
  },
  // Several objects' pivot while they're as they were when it was set, or have only been moved (it
  // goes with them) or turned about it (turnTogether keeps it)
  loosePivotOf(items) {
    const L = this.loosePivot;
    if (!L || L.ids !== looseKey(items)) return null;
    const b = itemsBBox(items), dx = b[0] - L.box[0], dy = b[1] - L.box[1];
    if (Math.abs(b[2] - L.box[2] - dx) > 1e-6 || Math.abs(b[3] - L.box[3] - dy) > 1e-6) return null;
    if (dx || dy) this.loosePivot = { ...L, at: [L.at[0] + dx, L.at[1] + dy], box: b };
    return this.loosePivot.at;
  },
  // Its handle: a ringed cross. In the middle of a small outline it would be in the way of dragging
  // the objects, so there it shows once they're big enough on screen
  pivotHandle(items, vis) {
    const turns = turnable(items);
    if (!turns.length || (turns.length === 1 && !pivotable(turns[0]))) return null;
    const turning = this.op?.type === "boxrotate", at = turning ? this.op.mid : this.turnPoint(turns);
    if (!at) return null;
    const centred = Math.hypot(at[0] - vis.mid[0], at[1] - vis.mid[1]) * this.k < 0.5;
    if (centred && !turning && this.op?.type !== "pivot" && Math.min(vis.frame[2], vis.frame[3]) * this.k < PIVOT_ROOM) return null;
    return { kind: "pivot", box: true, centred, at: this.toScreen(...at) };
  },
  drawPivot(o, hd) {
    const [x, y] = hd.at, r = PIVOT_R, d = r + 3;
    const g = s("g", { class: `pivot${this.op?.type === "pivot" && this.op.snapped ? " snapped" : ""}` });
    g.append(s("circle", { class: "handle pivot", cx: x, cy: y, r }), s("path", { class: "pivot-cross", d: `M${x - d} ${y}H${x + d}M${x} ${y - d}V${y + d}` }));
    o.append(g);
  },
  // Dragged: it follows the pointer and, with snapping on (not with ⌘/Ctrl held), pulls onto the
  // outline's corners, side middles and middle; Escape puts it back (cancelDrag)
  startPivot(p) {
    const items = turnable(store.selected()), at = this.turnPoint(items), group = items.length === 1;
    if (!at) return;
    if (group) store.beginLive();
    this.op = { type: "pivot", ids: items.map((it) => it.id), group, was: this.loosePivot, start: p, grab: [p[0] - at[0], p[1] - at[1]], moved: false, label: "Move pivot" };
  },
  pivotTo(p, e) {
    const op = this.op, items = op.ids.map((id) => findDeep(store.items(), id)).filter(Boolean);
    if (!op.moved && Math.hypot(p[0] - op.start[0], p[1] - op.start[1]) * this.k < 3) return;   // (a click)
    const turned = turnedFrame(items, op.group ? groupTurn(items[0]) : 0);
    if (!turned) return;
    let at = [p[0] - op.grab[0], p[1] - op.grab[1]];
    op.snapped = null;
    if (this.snapEnabled(e)) {
      const near = pivotSpots(turned).map((x) => ({ ...x, d: Math.hypot(x.at[0] - at[0], x.at[1] - at[1]) }))
        .reduce((a, b) => (b.d < a.d ? b : a));
      if (near.d * this.k <= SNAP_PX) { at = near.at; op.snapped = near.name; }
    }
    this.setPivot(items, at);
    op.moved = true;
    if (op.group) store.live(); else this.drawOverlay();
  },
  setPivot(items, at) {
    if (items.length === 1) return setGroupPivot(items[0], at);
    this.loosePivot = at && { ids: looseKey(items), at: at.slice(), box: itemsBBox(items) };
  },
  finishPivot(op, cancelled) {
    if (!op.moved || cancelled) {
      if (op.group) store.cancelLive(); else this.loosePivot = op.was;
    } else {
      if (op.group) store.endLive(op.label);
      announce(`Pivot ${op.snapped ? `on the ${op.snapped}` : "moved"}: ${op.group ? "the group turns" : "they turn"} about it`);
    }
    this.drawOverlay();
  },
  // Double-clicked: back in the middle; false if it's there already
  centrePivot() {
    const items = turnable(store.selected()), group = items.length === 1;
    if (group ? !items[0].pivot : !this.loosePivotOf(items)) return false;
    if (group) store.update("Centre pivot", (doc) => { delete findDeep(doc.pages[store.pageIndex].items, items[0].id).pivot; });
    else this.loosePivot = null;
    announce("Pivot back in the middle");
    this.drawOverlay();
    return true;
  },
  // A scale bar's handles: its length comes from its picture's scale, so none to resize it; a
  // diamond where its letters start (drag it to move them nearer the bar or further off; beside
  // the bar, level with it) and the rotation handle
  scaleBarHandles(it, m) {
    const out = [], [, , w] = it.frame;
    if (it.label !== "none") {
      const engine = this.els.get(it.id)?.handles?.[0];
      const at = it.gap != null ? gapHandleAt(it) : engine;
      if (at) out.push({ kind: "gap", at: this.toScreen(...apply(m, ...at)) });
    }
    const [ux, uy] = apply(rotate(it.rot || 0), 0, -1), [tx, ty] = this.toScreen(...apply(m, w / 2, 0));
    out.push({ kind: "rotate", at: [tx + ux * (ROT_OFFSET + SEL_GAP), ty + uy * (ROT_OFFSET + SEL_GAP)] });
    return out;
  },
  // A bracket's diamond where its letters start, nearest the bar: drag it to move them nearer or
  // further (the bar stays put). Where the engine put them, or (while dragging) the gap set
  bracketGapHandle(it, m) {
    if (!it.label) return null;
    const engine = this.els.get(it.id)?.handles?.[0], e = bracketGapEdge(it), g = Math.max(it.gap ?? 0, 0);
    let at = engine;
    if (it.gap != null) at = e.x !== undefined ? [e.x + e.dir * g, engine?.[1] ?? it.frame[3] / 2] : [engine?.[0] ?? it.frame[2] / 2, e.y + e.dir * g];
    return at ? { kind: "gap", at: this.toScreen(...apply(m, ...at)) } : null;
  },
  drawHandles(it) {
    const o = this.overlay, tab = this.pickedTab();
    if (tab) return this.drawTabHandles(o, tab);
    if (isCallout(it)) return this.drawCalloutHandles(o, it);
    if (it.type === "line") {
      o.append(s("polyline", { class: "sel-outline line",
        points: lineSamples(it).map(([x, y]) => this.toScreen(x, y).join(",")).join(" ") }));
    } else {
      const turned = it.type === "group" && turnedFrame([it], groupTurn(it));   // (a turned group: along its own sides)
      o.append(this.outlineAround(itemCorners(turned || it), "sel-outline"));
    }
    for (const hd of this.handlesFor(it)) {
      if (hd.kind === "pivot") {
        this.drawPivot(o, hd);
      } else if (hd.kind === "rotate") {
        o.append(s("circle", { class: "handle rot", cx: hd.at[0], cy: hd.at[1], r: HANDLE / 2 + 1 }));
      } else if (hd.kind === "point") {
        o.append(s("circle", { class: "handle point", cx: hd.at[0], cy: hd.at[1], r: HANDLE / 2 + 1 }));
      } else if (hd.kind === "end" && (hd.index === 0 ? it.start_link : it.end_link)) {
        // An attached end: a green dot, as in PowerPoint
        o.append(s("circle", { class: "handle end linked", cx: hd.at[0], cy: hd.at[1], r: HANDLE / 2 + 1 }));
      } else if (hd.kind === "mid") {
        o.append(s("circle", { class: "handle mid", cx: hd.at[0], cy: hd.at[1], r: HANDLE / 2 - 0.5 }));
      } else if (hd.kind === "elbow") {
        o.append(s("rect", { class: "handle elbow", x: hd.at[0] - HANDLE / 2, y: hd.at[1] - HANDLE / 2, width: HANDLE, height: HANDLE, rx: 2 }));
      } else if (hd.kind === "adjust" || hd.kind === "gap") {
        const [x, y] = hd.at, d = HANDLE / 2 + 1;
        o.append(s("path", { class: `handle adjust${hd.kind === "gap" ? " gap" : ""}`, d: `M${x} ${y - d}L${x + d} ${y}L${x} ${y + d}L${x - d} ${y}Z` }));
      } else {
        o.append(s("rect", { class: `handle ${hd.kind}`, x: hd.at[0] - HANDLE / 2, y: hd.at[1] - HANDLE / 2,
          width: HANDLE, height: HANDLE }));
      }
    }
  },
  handleAt(pt) {
    const sel = store.selected();
    if (this.cropping) return this.cropHandleAt(pt);
    if (this.pointEdit) return null;
    if (!sel.length) return null;
    const tab = this.pickedTab();
    if (tab) return tab.g.locked || tab.it.locked ? null : this.tabHandleAt(tab, pt);
    if (sel.length === 1 && isCallout(sel[0])) return sel[0].locked ? null : this.calloutHandleAt(sel[0], pt);
    let found = null;
    for (const hd of sel.length > 1 ? this.boxHandles(resizable(sel)) : this.handlesFor(sel[0])) {
      if (Math.abs(pt[0] - hd.at[0]) > HANDLE || Math.abs(pt[1] - hd.at[1]) > HANDLE) continue;
      if (hd.kind !== "pivot") { found ||= hd; continue; }
      // (a pivot takes a press close to it alone, as a group is dragged by its middle too; on a corner
      // of the outline, beside a handle standing just outside it, whichever is nearer)
      const from = (x) => Math.hypot(pt[0] - x.at[0], pt[1] - x.at[1]);
      if (from(hd) <= PIVOT_R + 1 && (!found || from(hd) < from(found))) found = hd;
    }
    return found;
  },
  itemAt(p) {
    if (this.preview && !this.onPage(p)) return null;   // (Preview hides it)
    const tol = 4 / this.k;
    const items = store.scopeItems();   // inside a group being edited, only its parts
    // Inside a clipping mask, its (undrawn) shape is picked only by its edge
    const parent = store.scope.length ? store.item(store.scope[store.scope.length - 1]) : null;
    const maskId = parent?.clip ? parent.items[parent.items.length - 1]?.id : null;
    for (let i = items.length - 1; i >= 0; i--) {
      const it = items[i];
      if (it.locked) continue;
      if (it.id === maskId) {
        const poly = itemCorners(it);
        if (poly.some((q, j) => distToSegment(p, q, poly[(j + 1) % poly.length]) <= tol)) return it;
        continue;
      }
      if (it.geom === "region" ? this.inArea(it, p) : this.hits(it, p, tol)) return it;
    }
    // Inside a group with its outlines fused, an object with no fill of its own is drawn with the
    // fused one: a click in there picks it too
    if (parent?.fuse && this.hitsFused(parent, p, tol)) {
      return items.findLast((it) => !it.locked && fusable(it) && it.type === "shape" && this.inside(it, p)) || null;
    }
    return null;
  },
  // Whether a click at p picks an object: a shape by what's drawn of it, from the engine's outline
  // (inside its fill, or on its line as wide as it's drawn), and an empty one (no fill, or a clear
  // one) only on its line or its text, so a click inside it reaches what's under it. Text boxes,
  // pictures and the rest by their frames (hitItem)
  hits(it, p, tol) {
    if (it.hidden) return false;
    if (it.type === "group") return it.items.some((c) => this.hits(c, p, tol)) || this.hitsFused(it, p, tol);
    if (it.type !== "shape" || it.textbox || it.geom === "region") return hitItem(it, p, tol);
    const empty = emptyShape(it), reach = tol + edgeReach(it), at = this.drawnAt(it, p);
    if (!at) {   // (not drawn as it is yet: by its frame)
      return empty ? itemCorners(it).some((q, i, poly) => distToSegment(p, q, poly[(i + 1) % poly.length]) <= reach) : hitItem(it, p, tol);
    }
    const { o, x, y } = at;
    if (!empty && o.fill.some((path) => HIT.isPointInPath(path, x, y, o.evenOdd ? "evenodd" : "nonzero"))) return true;
    HIT.lineWidth = 2 * reach;
    if (o.line.some((path) => HIT.isPointInStroke(path, x, y))) return true;
    return empty && !!it.text && [...this.els.get(it.id).g.querySelectorAll("text")].some((t) => {
      const b = t.getBBox(), m = t.transform.baseVal.consolidate()?.matrix;   // (the box is in the text's own units)
      const q = m ? new DOMPoint(x, y).matrixTransform(m.inverse()) : { x, y };
      return q.x >= b.x - tol && q.x <= b.x + b.width + tol && q.y >= b.y - tol && q.y <= b.y + b.height + tol;
    });
  },
  // Whether p is on a group's merged outline as drawn: in its fill, or on its line
  hitsFused(g, p, tol) {
    const drawing = this.fusedNow(g), at = drawing && this.drawnAt(drawing, p);
    if (!at) return false;
    HIT.lineWidth = 2 * (tol + at.o.reach);
    return at.o.fill.some((path) => HIT.isPointInPath(path, at.x, at.y)) || at.o.line.some((path) => HIT.isPointInStroke(path, at.x, at.y));
  },
  // Whether p is inside a shape's area (its fill paths as drawn, else its frame), filled or not
  inside(it, p) {
    const at = this.drawnAt(it, p);
    if (!at?.o.fill.length) return pointInPoly(p, itemCorners(it));
    return at.o.fill.some((path) => HIT.isPointInPath(path, at.x, at.y, at.o.evenOdd ? "evenodd" : "nonzero"));
  },
  // A shape's outline as the engine last drew it, and p where it was then (only moved since,
  // it isn't drawn again); null if it has changed otherwise
  drawnAt(it, p) {
    const e = this.els.get(it.id), [gk, origin] = this.geomKey(it);
    if (!e?.outline || e.geomKey !== gk || !e.origin) return null;
    return { o: e.outline, x: p[0] - (origin[0] - e.origin[0]), y: p[1] - (origin[1] - e.origin[1]) };
  },
  // Whether a box on the page [x0, y0, x1, y1] touches an object where a click would pick it: a
  // line within half its width, an area fill in its area, a group by its parts, anything else by
  // its frame (for an Option-drag box)
  touches(it, box) {
    if (it.hidden) return false;
    if (it.type === "group") return it.items.some((c) => this.touches(c, box));
    const mid = [(box[0] + box[2]) / 2, (box[1] + box[3]) / 2];
    const edgesIn = (poly) => poly.some((q, i) => segInBox(q, poly[(i + 1) % poly.length], box));
    if (it.type === "line") {
      const w = (it.stroke?.width || 1) / 2, wide = [box[0] - w, box[1] - w, box[2] + w, box[3] + w];
      const pts = lineSamples(it);
      return pts.some((q, i) => i > 0 && segInBox(pts[i - 1], q, wide));
    }
    if (it.geom === "region") {
      const rings = this.els.get(it.id)?.regionPath?.subpaths?.[0]?.cmds?.reduce((out, [op, ...v]) => {
        if (op === "M") out.push([]);
        if (op === "M" || op === "L") out[out.length - 1]?.push([v[0] + it.frame[0], v[1] + it.frame[1]]);
        return out;
      }, []) || [itemCorners(it)];
      return rings.some((r) => r.length > 1 && edgesIn(r)) || this.inArea(it, mid);
    }
    const poly = itemCorners(it);
    return edgesIn(poly) || pointInPoly(mid, poly);
  },
  // Inside an area fill's area as last drawn (its rings, even-odd, so holes don't count)
  inArea(it, p) {
    const sub = this.els.get(it.id)?.regionPath?.subpaths?.[0];
    if (!sub || it.hidden) return false;
    const [x, y] = [p[0] - it.frame[0], p[1] - it.frame[1]];
    let inside = false, start = null, prev = null;
    const edge = (a, b) => { if ((a[1] > y) !== (b[1] > y) && x < a[0] + ((y - a[1]) * (b[0] - a[0])) / (b[1] - a[1])) inside = !inside; };
    for (const [op, ...v] of sub.cmds) {
      if (op === "M") { if (prev && start) edge(prev, start); start = prev = v; }
      else if (op === "L") { edge(prev, v); prev = v; }
      else if (op === "Z" && prev && start) { edge(prev, start); prev = start; }
    }
    return inside;
  },

  // Pointer interaction ---------------------------------------------------------------

  pointerDown(e) {
    if (e.target.closest?.(NOTES)) return;
    if (this.editing && !this.editor.contains(e.target)) { this.commitEdit(); return; }
    if (this.editing) return;
    this.stage.focus({ preventScroll: true });
    const pt = this.eventPoint(e);
    const p = this.toPage(...pt);
    try { this.stage.setPointerCapture(e.pointerId); } catch { /* synthetic or already-released pointer */ }
    if (e.button === 1 || this.spaceDown) {
      this.op = { type: "pan", start: pt, pan: [this.panX, this.panY] };
      return;
    }
    if (e.button !== 0) return;
    if (isMac && e.ctrlKey && !e.metaKey) return;   // Control-click is a right-click: its menu opens from the contextmenu event
    if (this.tool === "fill") { this.onFillArea?.(p); return; }
    if (this.tool === "painter") { this.onPaint?.(this.itemAt(p)); return; }
    if (this.tool === "measure") { this.op = { type: "measure", start: p, cur: p }; return; }
    if (this.tool === "scalebar") return this.scaleBarDown(p, e);
    if (this.tool === "callout") return this.calloutDown(p, e);
    if (this.cutting) return this.cutDown(p);
    if (this.fuseCutting) return this.fuseCutDown(p);
    if (this.tool === "pen" || this.tool === "freeform") return this.penDown(p, e);
    if (this.tool !== "select") return this.startDraw(p, e);
    if (this.pointEdit && this.pointDown(pt, p)) return;
    const hd = this.handleAt(pt);
    if (hd) return this.startHandle(hd, p, e);
    // A title tab: taken in hand, and dragged along its frame's side (with several objects selected, or to add its frame
    // to those with Shift or ⌘, it's a part of the frame)
    const tab = this.cropping || e.shiftKey ? null : this.tabAt(p), many = store.selection.length > 1 && store.selection.includes(tab?.g.id);
    if (tab && !many && (!addKey(e) || this.pickedTab()?.it === tab.it)) return this.tabDown(tab, p, e);
    if (this.tabPick) { this.tabPick = null; if (store.selection.length === 1) store.emit("selection"); }
    const hit = this.itemAt(p);
    if (this.cropping) {
      const it = store.item(this.cropping);
      if (it && hit && hit.id === it.id) return this.startCropMove(it, p);
      this.cropping = null;
      this.ghostLayer.replaceChildren();
    }
    // Inside a selected empty shape, a press without Shift: a drag moves the selection (with ⌘,
    // unsnapped, as for any ⌘-drag), and a click without one picks what's under it (⌘: adds it)
    const holder = (!e.shiftKey && store.selected().find((g) => { const it = tabBase(g) || g; return emptyShape(it) && !g.locked && this.inside(it, p); })) || null;
    // A guide lies over the objects, except where guideOver says the object comes first
    const guide = this.guideOver(pt, hit ?? holder, e);
    if (guide) return this.startGuide(guide.axis, guide.index);
    if (holder && hit?.id !== holder.id) {
      this.startMove(p, e);
      if (this.op?.type === "move") this.op.through = { id: hit?.id ?? null, add: addKey(e) };
      return;
    }
    if (hit) {
      let sel = store.selection;
      const was = sel.includes(hit.id), oneOfSeveral = sel.length > 1 && was, add = addKey(e);
      // Shift-click adds or takes away at once. ⌘-click (Ctrl-click) adds at once, and takes away
      // only on letting go without a drag, so a ⌘-drag moves the selection (without snapping)
      if (e.shiftKey) sel = was ? sel.filter((i) => i !== hit.id) : [...sel, hit.id];
      else if (!was) sel = add ? [...sel, hit.id] : [hit.id];
      store.select(sel);
      if (!e.shiftKey || sel.includes(hit.id)) this.startMove(p, e);
      // Without a drag, a ⌘-click on a selected object takes it away, and an Option-click on one
      // of several selected objects makes it the key object (Option-drag duplicates)
      if (this.op?.type === "move" && !e.shiftKey) {
        if (add && was) this.op.takeAway = hit.id;
        else if (oneOfSeveral && !add && e.altKey) this.op.keyCandidate = hit.id;
      }
      announce(describeItem(hit, store.doc));
    } else {
      // A box from empty page; with Shift or ⌘ (Ctrl) it adds to the selection, so a ⌘-click
      // that misses keeps what was selected. With Option (Alt) it takes what it touches
      const add = e.shiftKey || addKey(e);
      if (!add) store.select([]);
      this.op = { type: "marquee", start: pt, cur: pt, add: add ? [...store.selection] : [], touch: e.altKey };
    }
  },
  pointerMove(e) {
    const pt = this.eventPoint(e);
    const p = this.toPage(...pt);
    document.dispatchEvent(new CustomEvent("fa-cursor", { detail: p }));
    const op = this.op;
    if (!op && e.altKey !== !!this.altDown) this.setMeasureKey(e.altKey);   // a key let go elsewhere
    if (!op && this.pen) { this.penHover = this.snapPoint(p, this.penTargets, e); return this.drawOverlay(); }
    if (!op) return this.hover(pt, p, e);
    if (op.type === "pen") return this.penDrag(p);
    if (op.type === "pointdrag") return this.pointDragTo(p, e);
    if (op.type === "pan") {
      this.panX = op.pan[0] + pt[0] - op.start[0];
      this.panY = op.pan[1] + pt[1] - op.start[1];
      return this.applyView();
    }
    if (op.type === "marquee") { op.cur = pt; op.touch = e.altKey; return this.drawOverlay(); }
    if (op.type === "measure") { op.cur = p; return this.drawOverlay(); }
    if (op.type === "scalebar") {
      op.cur = p;
      op.free = e.shiftKey;
      op.exact = e.metaKey || e.ctrlKey;
      if (Math.hypot(p[0] - op.start[0], p[1] - op.start[1]) * this.k > 3) op.moved = true;
      return this.drawOverlay();
    }
    if (["calloutdraw", "calloutto", "calloutarea", "calloutspan"].includes(op.type)) return this.calloutDrag(p, e);
    if (op.type === "callout") return this.calloutDragTo(p, e);
    if (op.type === "tab") return this.tabDragTo(p, e);
    if (op.type === "tabhandle") return this.tabHandleTo(p, e);
    if (op.type === "cutend") return this.cutDrag(p, e);
    if (op.type === "move") return this.moveTo(p, e);
    if (op.type === "resize") return this.resizeTo(p, e);
    if (op.type === "boxresize") return this.boxResizeTo(p, e);
    if (op.type === "rotate") return this.rotateTo(p, e);
    if (op.type === "boxrotate") return this.boxTurnTo(p, e);
    if (op.type === "pivot") return this.pivotTo(p, e);
    if (op.type === "gap") return this.gapTo(p, e);
    if (op.type === "end") return this.endTo(p, e);
    if (op.type === "adjust") return this.adjustTo(p);
    if (op.type === "elbow") return this.elbowTo(p);
    if (op.type === "guide") return this.guideTo(pt, e);
    if (op.type === "draw") return this.drawTo(p, e);
    if (op.type === "crop") return this.cropTo(p, e);
    if (op.type === "cropmove") return this.cropMoveTo(p, e);
  },
  pointerUp(e, cancelled = false) {
    const op = this.op;
    this.op = null;
    try { this.stage.releasePointerCapture(e.pointerId); } catch { /* not captured */ }
    this.snapGuides = [];
    if (!op) return;
    if (op.type === "pen") return this.penUp(op, cancelled);
    if (op.type === "pointdrag") {
      if (op.moved && !cancelled) store.endLive("Move point");
      else store.cancelLive();
      return this.drawOverlay();
    }
    if (op.type === "guide") return this.finishGuide(op, cancelled);
    if (op.type === "pivot") return this.finishPivot(op, cancelled);
    if (op.type === "tab") return this.finishTab(op, cancelled);
    if (op.type === "tabhandle") return this.finishTabHandle(op, cancelled);
    if (op.type === "marquee") {
      const [ax, ay] = this.toPage(...op.start), [bx, by] = this.toPage(...op.cur);
      const box = [Math.min(ax, bx), Math.min(ay, by), Math.max(ax, bx), Math.max(ay, by)];
      if (box[2] - box[0] > 1e-6 || box[3] - box[1] > 1e-6) {
        const touch = e.altKey;   // (Option held as the box is let go)
        const inside = store.scopeItems().filter((it) => {
          if (it.locked || it.hidden) return false;
          if (touch) return this.touches(it, box);
          const b = itemBBox(it);
          return b[0] >= box[0] && b[1] >= box[1] && b[2] <= box[2] && b[3] <= box[3];
        }).map((it) => it.id);
        store.select([...op.add, ...inside]);
        if (inside.length) announce(`${store.selection.length} objects selected`);
      } else if (!cancelled) this.onEmptyClick?.();   // (a click on the empty page: the ribbon goes back to Home)
      return this.drawOverlay();
    }
    if (op.type === "adjust") {
      // The last pointer position may still be with the engine; finish when it answers
      op.done = true;
      op.cancelled = cancelled;
      if (cancelled) store.cancelLive();
      else if (!op.busy) this.finishAdjust(op);
      return;
    }
    this.sitePointer = this.siteActive = null;
    if (op.type === "scalebar") return this.finishScaleBar(op, cancelled);
    if (["calloutdraw", "calloutto", "calloutarea", "calloutspan"].includes(op.type)) return this.finishCallout(op, cancelled);
    if (op.type === "measure") {   // a known length drawn on a picture, for its scale
      this.setTool("select");
      this.drawOverlay();
      const len = Math.hypot(op.cur[0] - op.start[0], op.cur[1] - op.start[1]);
      if (!cancelled && len * this.k > 3) this.onMeasure?.(this.measuring, op.start, op.cur);
      return;
    }
    if (cancelled) { store.cancelLive(); return; }
    if (op.type === "draw") return this.finishDraw(op);
    if (op.type === "end" && op.moved) {
      const it = store.item(op.orig.id);
      if (it && (op.index === 0 || op.index === it.points.length - 1)) {
        const key = op.index === 0 ? "start_link" : "end_link";
        if (op.link) it[key] = op.link; else delete it[key];
        if (op.link) announce(`Attached to ${this.siteLabel(op.link)}`);
      }
    }
    if (op.moved) this.noteTransform(op);
    if (op.moved) store.endLive(op.label);
    else store.cancelLive();
    if (!op.moved && op.keyCandidate) this.onKeyClick?.(op.keyCandidate);
    if (!op.moved && op.takeAway) {   // a ⌘-click on a selected object
      store.select(store.selection.filter((i) => i !== op.takeAway));
      const it = store.item(op.takeAway);
      if (it) announce(`Deselected ${itemLabel(it, store.doc)}; ${store.selection.length} selected`);
    }
    if (!op.moved && op.through) {   // a click inside a selected empty shape: what's under it
      const { id, add } = op.through;
      if (!add) store.select(id ? [id] : []);
      else if (id && !store.selection.includes(id)) store.select([...store.selection, id]);
    }
    if (op.type === "boxresize" && op.moved) announce(resizedText(op.items, op.sx, op.sy, op.looks));
    else if (op.type === "boxrotate" && op.moved) announce(turnedText(op.items, op.angle));
    else if (op.moved && store.selection.length === 1) announce(describeItem(store.selected()[0], store.doc));
    this.drawOverlay();
  },
  // What a finished drag did, for Transform Again (⌘⇧D): a move (an Option-drag copies too),
  // a resize keeping the opposite side (or the middle) still, or a turn
  noteTransform(op) {
    const it = store.selected()[0], o = op.orig;
    if (op.type === "move") this.onTransform?.({ kind: "move", dx: op.dx || 0, dy: op.dy || 0, copy: op.label === "Duplicate" });
    else if (op.type === "boxresize") {
      this.onTransform?.({ kind: "resize", sx: op.sx, sy: op.sy, anchor: op.anchor, together: true, looks: op.looks });
    } else if (op.type === "resize" && it?.frame && o.frame[2] > 0 && o.frame[3] > 0) {
      const fixed = (lo, hi) => (op.alt ? 0.5 : op.dir.includes(lo) ? 1 : op.dir.includes(hi) ? 0 : 0.5);
      this.onTransform?.({ kind: "resize", sx: it.frame[2] / o.frame[2], sy: it.frame[3] / o.frame[3], anchor: [fixed("w", "e"), fixed("n", "s")] });
    } else if (op.type === "boxrotate") {
      this.onTransform?.({ kind: "rotate", angle: op.angle });
    } else if (op.type === "rotate" && it) {
      this.onTransform?.({ kind: "rotate", angle: ((((it.rot || 0) - (o.rot || 0)) % 360) + 540) % 360 - 180 });
    }
  },
  hover(pt, p, e = null) {
    this.hoverAt = p;
    if (this.tool === "callout") return this.calloutHover(p, e);
    if (this.cutting) return this.cutHover(pt);
    if (this.fuseCutting) return this.fuseCutHover(pt);
    if (this.dangerous) this.hoverPlotText(p);
    if (this.altDown && store.selection.length) this.drawOverlay();
    if (["line", "arrow"].includes(this.tool)) {
      this.sitePointer = p;
      this.siteActive = this.siteNear(p);
      this.drawOverlay();
    } else if (this.sitePointer) {
      this.sitePointer = this.siteActive = null;
      this.drawOverlay();
    }
    let cursor = this.tool === "select" ? "default" : "crosshair";
    if (this.spaceDown) cursor = "grab";
    else if (this.tool === "scalebar") cursor = this.scaleBarCursor(p);
    else if (this.tool === "select") {
      const hd = this.handleAt(pt);
      if (hd?.kind === "tab") cursor = this.tabCursor(hd, this.pickedTab());
      else if (hd) {
        cursor = hd.kind === "rotate" ? "grab" : hd.kind === "pivot" ? "move" : (hd.kind === "mid" || hd.kind === "adjust") ? "pointer"
          : hd.kind === "gap" ? (this.gapAcross(store.selected()[0]) ? "col-resize" : "row-resize")
          : (hd.kind === "end" || hd.kind === "point") ? "move" : resizeCursor(hd.dir, hd.box ? hd : store.selected()[0]);
      }
      else {
        const hit = this.itemAt(p), guide = this.guideOver(pt, hit, e);
        if (guide) cursor = guide.axis === "x" ? "col-resize" : "row-resize";
        else if (hit || this.tabAt(p)) cursor = "move";
      }
    }
    this.stage.style.cursor = cursor;
  },
  wheel(e) {
    e.preventDefault();
    const pt = this.eventPoint(e);
    if (e.ctrlKey || e.metaKey) {
      this.setZoom(this.zoom * Math.exp(-e.deltaY * 0.01), pt[0], pt[1]);
    } else {
      this.panX -= e.deltaX;
      this.panY -= e.deltaY;
      this.applyView();
    }
  },
  doubleClick(e) {
    if (e.target.closest?.(NOTES)) return;
    // In the text being typed, a double-click highlights a word (the browser's own); it doesn't
    // start typing in the box again, which would put back its text from before
    if (this.editing && this.editor.contains(e.target)) return;
    const pt = this.eventPoint(e);
    const p = this.toPage(...pt);
    const sel = store.selected();
    if (this.pen) return this.finishPen(false);
    if (this.pointEdit) {
      const it = store.item(this.pointEdit.id), hit = it && this.pointHit(it, pt);
      if (hit?.kind === "node") {
        const rings = ringsOf(it);
        toggleSmooth(rings[hit.ri], hit.ni);
        const smooth = !!(rings[hit.ri].nodes[hit.ni].hin || rings[hit.ri].nodes[hit.ni].hout);
        store.update(smooth ? "Smooth point" : "Corner point", (doc) => writeRings(findDeep(doc.pages[store.pageIndex].items, it.id), rings));
        announce(smooth ? "A smooth point now" : "A corner now");
        return;
      }
    }
    if (sel.length === 1 && sel[0].type === "line" && !sel[0].locked) {
      // On a selected line: double-click a middle point to remove it, the line to add one
      const hd = this.handleAt(pt);
      if (hd?.kind === "point") return this.removePoint(sel[0].id, hd.index);
      if (!hd && hitItem(sel[0], p, 4 / this.k)) return this.insertPoint(sel[0].id, p);
    }
    // A pivot dragged elsewhere goes back to the middle (in the middle already, the double-click is
    // for what's under it: a group opens)
    if (sel.length && this.tool === "select" && this.handleAt(pt)?.kind === "pivot" && this.centrePivot()) return;
    if (this.tool === "select" && sel.length === 1 && isCallout(sel[0]) && this.resetCalloutHandle(sel[0], this.handleAt(pt))) return;
    const inHand = this.tool === "select" ? this.pickedTab() : null, tabHandle = inHand && this.handleAt(pt), tab = this.tool === "select" ? this.tabAt(p) : null;
    if (tabHandle?.kind === "tab") return this.resetTabHandle(inHand, tabHandle);
    if (tab) return this.startEdit(tab.it.id);   // (a title tab's words)
    const hit = this.itemAt(p);
    if (!hit) {   // a double-click outside the group being edited leaves it
      if (store.scope.length && store.exitGroup()) announce("Left the group");
      return;
    }
    if (this.dangerous && hit.type === "picture" && !hit.locked && !hit.equation && isPlot(store.doc.assets[hit.asset])) {
      // Dangerous mode: the text under the pointer comes out of the plot as a text box (else a crop)
      const prefer = this.previewVariant(store.doc.assets[hit.asset], hit).kind;
      textAt(hit, p, prefer).then((t) => (t ? lift(hit, t, (id) => this.startEdit(id)) : this.startCrop(hit.id)));
      return;
    }
    const label = isLeader(hit) || isBracket(hit) ? partOf(hit, "label") : null;
    if (label && this.hits(label, p, 4 / this.k)) this.startEdit((wordsOf(label) || label).id);   // (a leader's own label, or a bracket's: its words)
    else if (isTabbed(hit)) this.openFrame(hit);
    else if (hit.type === "group") this.enterGroup(hit.id);
    else if (hit.type === "symbol") this.onEditSymbol?.(hit.id);
    else if (hit.equation) this.onEditEquation?.(hit.id);
    else if (hit.type === "picture") this.startCrop(hit.id);
    else if (hit.geom === "custom") this.startPointEdit(hit.id);
    else if (hit.type === "shape" || hit.type === "bracket") this.startEdit(hit.id);
  },
  // A frame with title tabs, double-clicked (or Enter): its words, or its picture's crop, as if it had none
  openFrame(g) {
    const base = tabBase(g);
    if (base.equation) this.onEditEquation?.(base.id);
    else if (base.type === "picture") this.startCrop(base.id);
    else this.startEdit(base.id);
  },
  // Dangerous mode (liftedtext.js): on, a double-click on a placed plot's text lifts it out, and the
  // texts of the plot under the pointer are outlined (the one a double-click would take, solid)
  setDangerous(on) {
    this.dangerous = !!on;
    this.plotHover = null;
    this.stage.classList.toggle("dangerous", this.dangerous);
    this.drawOverlay();
  },
  async hoverPlotText(p) {
    const pic = this.itemAt(p);
    const asset = pic?.type === "picture" && !pic.equation && store.doc.assets[pic.asset];
    if (!isPlot(asset) || pic.locked) {
      if (this.plotHover) { this.plotHover = null; this.drawOverlay(); }
      return;
    }
    const prefer = this.previewVariant(asset, pic).kind;
    const found = await plotTexts(asset, pic.page_index || 0, prefer);
    const t = await textAt(pic, p, prefer);
    if (this.hoverAt !== p || !this.dangerous) return;   // (the pointer moved on meanwhile)
    const next = { id: pic.id, text: t?.id ?? null, count: found.texts?.length || 0 };
    if (JSON.stringify(next) !== JSON.stringify(this.plotHover)) {
      this.plotHover = next;
      this.drawOverlay();
    }
  },
  drawPlotTexts(o) {
    const hov = this.plotHover, pic = hov && store.item(hov.id), asset = pic && store.doc.assets[pic.asset];
    const found = asset && plotTextsNow(asset, pic.page_index || 0, this.previewVariant(asset, pic).kind);
    if (!found) return;
    for (const t of found.texts || []) {
      if (isLifted(pic, t)) continue;
      o.append(this.outline(quadOnPage(pic, asset, t), t.id === hov.text ? "plot-text hot" : "plot-text"));
    }
  },
  // Measure a known length on a picture (for its scale): the next drag draws it. Measured before,
  // the line drawn then shows, dashed, with the length it was given
  startMeasure(id) {
    this.measuring = id;
    this.setTool("measure");
    this.drawOverlay();
    const was = store.item(id)?.measured;
    announce("Drag along something of known length in the picture: a scale bar already in it, a ruler, a stage micrometer"
      + (was ? `. The dashed line is the one measured last time (${measuredText(was)})` : ""));
  },
  // The Scale bar tool: on the picture selected, a drag across it draws a bar (a click puts a round
  // one there); with none, a click on a picture selects it (as choosing it in the Objects list
  // does), and a drag across one draws on it at once. The bar is made by onScaleBar
  // (app.drawnScaleBar)
  startScaleBar(picId = null) {
    this.setTool("scalebar");
    if (picId) store.select([picId]);
    this.drawOverlay();
    const pic = picId && store.item(picId);
    announce(!pic ? "Click a picture to draw a scale bar on (or drag across one)"
      : pic.scale?.per_pt ? `Drag across ${itemLabel(pic, store.doc)} to draw its scale bar: a round length, level or upright `
        + "(Shift: any angle; ⌘: the length dragged). A click puts one there; Enter, in its corner"
        : `Drag along something of known length in ${itemLabel(pic, store.doc)}, then type how long it is: that gives it `
          + "its scale, and the scale bar is that long");
  },
  // The picture under p (scale bars drawn on it, or anything else on top, don't hide it)
  pictureAt(p) {
    return store.scopeItems().findLast((it) => it.type === "picture" && !it.locked && !it.hidden && hitItem(it, p, 4 / this.k)) || null;
  },
  scaleBarCursor(p) {
    const pic = this.pictureAt(p);
    if (!pic) return "default";
    return pic.id === this.scaleBarTarget() ? "crosshair" : "pointer";
  },
  scaleBarTarget() {
    return store.selected().find((it) => it.type === "picture")?.id || null;
  },
  scaleBarDown(p, e) {
    const pic = this.pictureAt(p);
    if (!pic) {
      announce(this.scaleBarTarget() ? "Drag across the picture to draw its scale bar (Escape stops)" : "Click a picture to draw a scale bar on");
      return;
    }
    this.op = { type: "scalebar", pic: pic.id, start: p, cur: p, moved: false, free: e.shiftKey, exact: e.metaKey || e.ctrlKey,
      picking: pic.id !== this.scaleBarTarget() };
  },
  finishScaleBar(op, cancelled) {
    this.drawOverlay();
    if (cancelled) return;
    const pic = store.item(op.pic);
    if (!pic) return;
    if (!op.moved && op.picking) {
      // A click on another picture: it's the one to draw on
      store.select([pic.id]);
      this.stage.style.cursor = "crosshair";
      announce(pic.scale?.per_pt ? `Drag across ${itemLabel(pic, store.doc)} to draw its scale bar`
        : `Drag along something of known length in ${itemLabel(pic, store.doc)}, then type how long it is`);
      return;
    }
    if (!op.moved && !pic.scale?.per_pt) {
      // (a picture without a scale needs a line to measure: the tool stays for it)
      announce(`${itemLabel(pic, store.doc)} has no scale yet: drag along something of known length in it, then type how long it is`);
      return;
    }
    this.setTool("select");
    this.onScaleBar?.(pic.id, op.start, op.moved ? op.cur : op.start, { free: op.free, exact: op.exact });
  },
  // The bar being drawn: as it will be (its length and which way it points) on a picture with a
  // scale, or the line to measure on one without
  drawScaleBarGhost(o) {
    const op = this.op, pic = store.item(op.pic), asset = pic && store.doc.assets[pic.asset];
    if (!op.moved) return;
    const pv = barPreview(pic, asset, op.start, op.cur, op);
    const [a, b] = [this.toScreen(...op.start), this.toScreen(...(pv ? pv.end : op.cur))];
    o.append(s("line", { class: pv ? "scalebar-ghost" : "measure-line", x1: a[0], y1: a[1], x2: b[0], y2: b[1],
      "stroke-width": pv ? Math.max(2 * this.k, 2) : null }));
    const label = s("text", { class: "guide-label", x: (a[0] + b[0]) / 2, y: Math.min(a[1], b[1]) - 10, "text-anchor": "middle" });
    label.textContent = pv ? `${+pv.length.toPrecision(6)} ${pv.unit}` : "Let go, then type its real length";
    o.append(label);
  },
  drawMeasuredBefore(o) {
    const pic = store.item(this.measuring), asset = pic && store.doc.assets[pic.asset], m = pic?.measured;
    if (!m?.line || !asset) return;
    const [a, b] = m.line.map((q) => this.toScreen(...sourceToPage(pic, asset, q)));
    o.append(s("line", { class: "measure-line before", x1: a[0], y1: a[1], x2: b[0], y2: b[1] }));
    const label = s("text", { class: "guide-label", x: (a[0] + b[0]) / 2, y: Math.min(a[1], b[1]) - 8, "text-anchor": "middle" });
    label.textContent = `Last time: ${measuredText(m)}`;
    o.append(label);
  },
  enterGroup(id) {
    const g = store.item(id);
    if (g && store.enterGroup(id)) {
      announce(`Editing inside ${itemLabel(g, store.doc)}: its parts can be picked on their own; Escape or a double-click outside leaves`);
    }
  },

  // Moving -------------------------------------------------------------------------

  startMove(p, e) {
    const sel = store.selected().filter((it) => !it.locked);
    if (!sel.length) return;
    store.beginLive();
    let items = withRegionLines(sel);
    if (e.altKey) {
      // Option/Alt-drag duplicates, like PowerPoint (an area fill with its lines and shapes)
      const copies = copyItems(items);
      store.silent((doc) => store.container(doc).push(...copies));
      store.selection = copies.slice(0, sel.length).map((c) => c.id);
      items = copies;
    }
    detachMoved(items);
    this.op = { type: "move", start: p, orig: items.map((it) => JSON.parse(JSON.stringify(it))), moved: false,
      label: e.altKey ? "Duplicate" : "Move", bbox: itemsBBox(items), targets: this.snapTargets(items.map((i) => i.id)),
      inner: this.innerSnaps(items) };
  },
  moveTo(p, e) {
    const op = this.op;
    let dx = p[0] - op.start[0], dy = p[1] - op.start[1];
    if (e.shiftKey) { if (Math.abs(dx) > Math.abs(dy)) dy = 0; else dx = 0; }
    if (!op.moved && Math.hypot(dx, dy) * this.k < 2) return;
    op.moved = true;
    [dx, dy] = this.snapMove(op.bbox, dx, dy, op.targets, e, op.inner);
    [op.dx, op.dy] = [dx, dy];
    for (const o of op.orig) {
      const it = findDeep(store.items(), o.id);
      if (it) shiftItem(it, o, dx, dy);
    }
    store.live();
  },

  // Snapping -------------------------------------------------------------------------
  // While snapping is on, things snap to the page's edges and centre, to other objects' edges and
  // centres, to equal gaps between objects, and to guides and the grid while they're shown (never
  // to lines that can't be seen); the grid only when nothing else is near. The Snap button turns it
  // off; holding ⌘/Ctrl ignores it for one drag. Lines to snap to are {v, span}: span is the
  // stretch across that they belong to (null for guides, which cross everything).

  snapTargets(excludeIds, { guides = true } = {}) {
    const page = store.page();
    const xs = [], ys = [], boxes = [];
    for (const v of [0, page.width / 2, page.width]) xs.push({ v, span: [0, page.height] });
    for (const v of [0, page.height / 2, page.height]) ys.push({ v, span: [0, page.width] });
    if (guides && this.showsGuides()) {
      for (const v of page.guides?.x || []) xs.push({ v, span: null });
      for (const v of page.guides?.y || []) ys.push({ v, span: null });
    }
    // Inside a group being edited: its other parts, and the rest of the page (not the group itself)
    const pool = store.scope.length ? [...store.scopeItems(), ...store.items().filter((it) => it.id !== store.scope[0])] : store.items();
    for (const it of pool) {
      if (excludeIds.includes(it.id) || it.hidden) continue;
      const b = itemBBox(it);
      boxes.push(b);
      for (const v of [b[0], (b[0] + b[2]) / 2, b[2]]) xs.push({ v, span: [b[1], b[3]] });
      for (const v of [b[1], (b[1] + b[3]) / 2, b[3]]) ys.push({ v, span: [b[0], b[2]] });
      // Placed plots' axis and frame lines and the edges of their ink, in groups too
      for (const t of this.plotSnaps(it)) (t.axis ? ys : xs).push({ v: t.v, span: t.span });
    }
    return { xs, ys, boxes, grid: this.showsGrid() ? this.gridSteps().snap : null, size: [page.width, page.height] };
  },
  snapEnabled(e) { return (this.defaults?.snap ?? true) && !(e.metaKey || e.ctrlKey); },
  // Moving: the box's edges and centre snap to lines, or the box to equal gaps beside it; so do
  // the axis and frame lines and ink edges of plots being moved (inner: [xs, ys] where they start)
  snapMove(b, dx, dy, targets, e, inner = [[], []]) {
    this.snapGuides = [];
    if (!this.snapEnabled(e) || !b) return [dx, dy];
    const tol = SNAP_PX / this.k;
    const box = [b[0] + dx, b[1] + dy, b[2] + dx, b[3] + dy];
    const own = (i, d) => [...edges(box, i), ...inner[i].map((v) => v + d)];
    const shifts = [0, 1].map((i) => {
      const line = nearestSnap(own(i, i ? dy : dx), lines(targets, i), null, 0, tol);
      const gap = equalSpacing(box, i, targets.boxes, tol);
      let d = gap && (line === null || Math.abs(gap.d) < Math.abs(line)) ? gap.d : line;
      if (d === null) d = nearestSnap(edges(box, i), [], targets.grid, targets.size[i], tol);
      return { d, gap: gap && d !== null && Math.abs(gap.d - d) < 1e-9 ? gap : null };
    });
    if (shifts[0].d !== null) dx += shifts[0].d;
    if (shifts[1].d !== null) dy += shifts[1].d;
    const fin = [b[0] + dx, b[1] + dy, b[2] + dx, b[3] + dy];
    shifts.forEach(({ d, gap }, i) => {
      if (d === null) return;
      this.snapGuides.push(...snapLines(i, [...edges(fin, i), ...inner[i].map((v) => v + (i ? dy : dx))], targets, fin[1 - i], fin[3 - i]));
      if (gap) this.snapGuides.push(...gapMarks(i, gap.pairs, fin));
    });
    return [dx, dy];
  },
  // Placed plots (vectors.plot_lines): their axis and frame lines and ink box, read once per
  // file and page in the background, then snapped to like objects' edges
  loadPlotLines() {
    this.plotLines ||= new Map();
    const walk = (items) => items.forEach((it) => {
      if (it.type === "group") walk(it.items);
      if (it.type !== "picture") return;
      const key = `${it.asset}:${it.page_index || 0}`, asset = store.doc.assets[it.asset];
      if (this.plotLines.has(key) || !asset || !["pdf", "svg"].some((k) => asset.variants?.[k])) return;
      this.plotLines.set(key, null);
      rpc("plot_lines", asset, it.page_index || 0).then((d) => this.plotLines.set(key, d), () => {});
    });
    walk(store.items());
  },
  // A picture's plot lines on the page: only what its crop shows, mapped through its frame (none
  // for a turned picture); a group's pictures' too
  plotSnaps(it, ticks = false) {   // (ticks: its axes' tick marks instead, for a bracket along one: calloutspan.js)
    if (it.type === "group") return it.hidden ? [] : it.items.flatMap((k) => this.plotSnaps(k, ticks));
    const data = it.type === "picture" && !it.hidden && !((it.rot || 0) % 360) && this.plotLines?.get(`${it.asset}:${it.page_index || 0}`);
    if (!data) return [];
    const [sw, sh] = data.size, [x, y, w, h] = it.frame, [l, t, r, b] = it.crop || [0, 0, 0, 0];
    const lo = [l * sw, t * sh], hi = [(1 - r) * sw, (1 - b) * sh];
    const map = (v, i) => {
      const f = (v - lo[i]) / (hi[i] - lo[i] || 1);
      return i ? y + (it.flip_v ? 1 - f : f) * h : x + (it.flip_h ? 1 - f : f) * w;
    };
    const [ix0, iy0, ix1, iy1] = data.ink || [];
    const found = ticks ? data.ticks || [] : [...data.lines, ...(data.ink ? [[0, ix0, iy0, iy1], [0, ix1, iy0, iy1], [1, iy0, ix0, ix1], [1, iy1, ix0, ix1]] : [])];
    const out = [];
    for (const [axis, at, a, b2, outer] of found) {
      const i = axis ? 1 : 0, j = 1 - i;   // the line is at `at` on axis i, running along axis j
      if (at < lo[i] - 1e-6 || at > hi[i] + 1e-6) continue;
      const s0 = Math.max(a, lo[j]), s1 = Math.min(b2, hi[j]);
      if (s1 < s0) continue;
      const ends = [map(s0, j), map(s1, j)].sort((p, q) => p - q);
      out.push({ axis: i, v: map(at, i), span: ends, ...(ticks ? { outer: outer === null ? null : map(outer, j) } : {}) });
    }
    return out;
  },
  // Where the moving objects' plot lines start: [xs, ys]
  innerSnaps(items) {
    const found = items.flatMap((it) => this.plotSnaps(it));
    return [found.filter((t) => !t.axis).map((t) => t.v), found.filter((t) => t.axis).map((t) => t.v)];
  },
  // Line ends and drawing: the point snaps to lines
  snapPoint(p, targets, e) {
    this.snapGuides = [];
    if (!this.snapEnabled(e)) return p;
    const tol = SNAP_PX / this.k;
    const q = [p[0], p[1]];
    const snapped = [0, 1].map((i) => {
      const d = nearestSnap([q[i]], lines(targets, i), targets.grid, targets.size[i], tol);
      if (d !== null) q[i] += d;
      return d !== null;
    });
    snapped.forEach((on, i) => { if (on) this.snapGuides.push(...snapLines(i, [q[i]], targets, q[1 - i], q[1 - i])); });
    return q;
  },
  // A guide being dragged snaps to the page, objects' edges and centres and the grid
  snapGuide(v, i, targets, e) {
    this.snapGuides = [];
    if (!this.snapEnabled(e)) return v;
    const d = nearestSnap([v], lines(targets, i), targets.grid, targets.size[i], SNAP_PX / this.k);
    if (d === null) return v;
    this.snapGuides.push(...snapLines(i, [v + d], targets, Infinity, -Infinity));
    return v + d;
  },
  // What was snapped to: magenta lines along what lines up, and the equal gaps with their size
  drawSnapGuides(o) {
    for (const g of this.snapGuides) {
      if (g.gap) {
        const ends = [g.a, g.b].map((v) => this.toScreen(...(g.axis ? [g.at, v] : [v, g.at])));
        const [[ax, ay], [bx, by]] = ends, t = 4;
        o.append(s("path", { class: "snap-gap", d: g.axis ? `M${ax} ${ay}V${by}M${ax - t} ${ay}h${2 * t}M${bx - t} ${by}h${2 * t}`
          : `M${ax} ${ay}H${bx}M${ax} ${ay - t}v${2 * t}M${bx} ${by - t}v${2 * t}` }));
        const label = s("text", { class: "snap-label", x: g.axis ? ax + 7 : (ax + bx) / 2, y: g.axis ? (ay + by) / 2 : ay - 7,
          "text-anchor": g.axis ? "start" : "middle", "dominant-baseline": g.axis ? "middle" : "auto" });
        label.textContent = lengthText(g.b - g.a);
        o.append(label);
        continue;
      }
      // A line from the page's view of it, a little past what lines up (guides run right across)
      const [sx, sy] = this.toScreen(g.v, g.v);
      const lo = g.from === null ? -1e4 : this.toScreen(g.from, g.from)[1 - g.axis] - 8;
      const hi = g.to === null ? 1e5 : this.toScreen(g.to, g.to)[1 - g.axis] + 8;
      o.append(s("line", { class: "snap-guide", ...(g.axis ? { x1: lo, x2: hi, y1: sy, y2: sy } : { x1: sx, x2: sx, y1: lo, y2: hi }) }));
    }
  },

  // The grid -------------------------------------------------------------------------
  // Like graph paper over the page: squares of `spacing` divided into finer lines, which appear
  // only once zooming in leaves them GRID_MIN_PX apart; zoomed far out, every 2nd, 5th, 10th...
  // line is drawn instead. Only lines that are drawn are snapped to (`snap`, the finest).

  gridSteps() {
    const g = this.defaults?.grid || {};
    const spacing = g.spacing > 0 ? g.spacing : 72 / 2.54;
    const parts = Math.max(1, Math.round(g.subdivisions || 1));
    let major = spacing;
    for (const f of [2, 5, 10, 20, 50, 100, 200, 500, 1000]) {
      if (major * this.k >= GRID_MIN_PX) break;
      major = spacing * f;
    }
    const minor = parts > 1 && (spacing / parts) * this.k >= GRID_MIN_PX ? spacing / parts : null;
    return { major, minor, parts, snap: minor || major };
  },
  // The page as people with colour blindness see it (Machado, Oliveira & Fernandes 2009, full
  // strength, in linear RGB), or in grey; only the page and its objects, never an export
  setColourVision(mode) {
    const m = COLOUR_VISION[mode];
    this.colourVision = m ? mode : "normal";
    if (m) this.cvdMatrix.setAttribute("values", visionMatrix(mode));
    for (const el of [this.pageRect, this.ghostLayer, this.itemsLayer]) {
      if (m) el.setAttribute("filter", "url(#fa-cvd)");
      else el.removeAttribute("filter");
    }
    this.cvdNote.replaceChildren(...(m ? [`Previewing ${m.name} — never exported `,
      h("button", { type: "button", class: "btn", onclick: () => this.setColourVision("normal") }, "Stop")] : []));
    this.cvdNote.hidden = !m;
    document.dispatchEvent(new CustomEvent("fa-colour-vision", { detail: this.colourVision }));
  },

  // The page's edge and what's off it ---------------------------------------------------
  // Objects can run past the page's edge, which the export cuts them off at. The edge is drawn
  // over them (View > Page Edge), what's past it is dimmed toward the colour around the page
  // (Dim Off the Page), and Preview (W) shows only what's on the page, without guides or grid.
  // None of them is ever exported. Preview belongs to the window and isn't saved.
  preview: false,
  showsGuides() { return this.defaults?.show_guides !== false && !this.preview; },
  showsGrid() { return !!this.defaults?.show_grid && !this.preview; },
  onPage(p) {
    const page = store.page();
    return !!page && p[0] >= 0 && p[1] >= 0 && p[0] <= page.width && p[1] <= page.height;
  },
  drawPageAids() {
    if (!this.pageEdge || !store.doc) return;
    const { width: w, height: hh } = store.page(), far = 1e5, d = this.defaults || {};
    this.pageEdge.setAttribute("width", w);
    this.pageEdge.setAttribute("height", hh);
    this.pageEdge.classList.toggle("off", d.show_page_edge === false);
    this.pageClipRect.setAttribute("width", w);
    this.pageClipRect.setAttribute("height", hh);
    // Everything round the page, with the page cut out of it (even-odd)
    this.offPageVeil.setAttribute("d", `M${-far} ${-far}H${far}V${far}H${-far}ZM0 0H${w}V${hh}H0Z`);
    this.offPageVeil.classList.toggle("off", d.dim_off_page === false || this.preview);
  },
  setPreview(on) {
    this.preview = !!on;
    if (this.preview) this.itemsLayer.setAttribute("clip-path", "url(#fa-page-clip)");
    else this.itemsLayer.removeAttribute("clip-path");
    this.stage.classList.toggle("previewing", this.preview);
    this.previewNote.replaceChildren(...(this.preview ? ["Preview: only what's on the page, as it exports — no guides or grid ",
      h("button", { type: "button", class: "btn", onclick: () => this.onPreview?.(false) }, "Stop")] : []));
    this.previewNote.hidden = !this.preview;
    this.drawPageAids();
    this.drawGrid();
    this.drawGuides();
    this.drawOverlay();
    document.dispatchEvent(new CustomEvent("fa-preview", { detail: this.preview }));   // the rulers' guide marks
  },

  drawGrid() {
    if (!this.gridLayer || !store.doc) return;
    const page = store.page();
    const st = this.showsGrid() ? this.gridSteps() : null;
    const key = st ? JSON.stringify([st, page.width, page.height]) : "";
    if (key === this._gridKey) return;
    this._gridKey = key;
    this.gridLayer.replaceChildren();
    if (!st) return;
    const path = (step, skip) => {
      let d = "";
      for (let i = 1; i * step < page.width - 1e-6; i++) if (!skip || i % skip) d += `M${+(i * step).toFixed(4)} 0V${page.height}`;
      for (let i = 1; i * step < page.height - 1e-6; i++) if (!skip || i % skip) d += `M0 ${+(i * step).toFixed(4)}H${page.width}`;
      return d;
    };
    if (st.minor) this.gridLayer.append(s("path", { class: "minor", d: path(st.minor, st.parts) }));
    this.gridLayer.append(s("path", { class: "major", d: path(st.major, 0) }));
  },

  // Guides and rulers ------------------------------------------------------------------
  // Each page keeps its own guides: {x: [vertical guides' x], y: [horizontal guides' y]}. They're
  // drawn across the whole view, dragged out of the rulers, moved by dragging (where no object
  // covers them, or by their marks on the rulers) and removed by dragging them onto a ruler.

  // Rulers take room along the top and left; the page stays where it was on screen
  setRulers(on) {
    const wrap = this.stage.parentElement;
    if (wrap.classList.contains("rulers") === on) return;
    const before = this.stage.getBoundingClientRect();
    wrap.classList.toggle("rulers", on);
    const after = this.stage.getBoundingClientRect();
    this.panX += before.left - after.left;
    this.panY += before.top - after.top;
    this.layout(true);
  },
  // The page's guides, with the one being dragged where the pointer has it
  guideLines() {
    const g = store.page()?.guides || {};
    const out = { x: [...(g.x || [])], y: [...(g.y || [])], active: null, removing: false };
    const op = this.op;
    if (op?.type === "guide" && op.value !== null && !(op.index === null && op.remove)) {
      const i = op.index === null ? out[op.axis].push(op.value) - 1 : op.index;
      out[op.axis][i] = op.value;
      out.active = [op.axis, i];
      out.removing = op.remove;
    }
    return out;
  },
  drawGuides() {
    if (!this.guidesLayer || !store.doc) return;
    this.guidesLayer.replaceChildren();
    if (!this.showsGuides()) return;
    const g = this.guideLines();
    const line = (axis, v, cls) => this.guidesLayer.append(s("line", { class: cls, ...(axis === "x" ? { x1: v, x2: v, y1: -1e5, y2: 1e5 }
      : { x1: -1e5, x2: 1e5, y1: v, y2: v }) }));
    for (const axis of ["x", "y"]) {
      g[axis].forEach((v, i) => {
        const active = g.active?.[0] === axis && g.active[1] === i;
        line(axis, v, `guide${active ? " active" : ""}${active && g.removing ? " removing" : ""}`);
      });
    }
  },
  // Where a click on a ruler would put a guide, while the pointer is over it: a faint line, with its
  // position by the ruler (rulers.js); null takes it away. Drawn whether guides show or not
  setGuidePreview(preview) {
    if (JSON.stringify(preview) === JSON.stringify(this.guidePreview || null)) return;
    this.guidePreview = preview;
    this.drawGuidePreview();
  },
  drawGuidePreview() {
    this.previewLayer?.remove();
    this.previewLayer = null;
    const p = this.guidePreview;
    if (!p || !store.doc) return;
    const r = this.stage.getBoundingClientRect(), [sx, sy] = this.toScreen(p.value, p.value);
    this.previewLayer = s("g", { class: "guide-preview" });
    this.previewLayer.append(s("line", p.axis === "x" ? { x1: sx, x2: sx, y1: 0, y2: r.height } : { x1: 0, x2: r.width, y1: sy, y2: sy }));
    const label = s("text", { class: "guide-label", ...(p.axis === "x" ? { x: clamp(sx + 6, 4, r.width - 80), y: 16 }
      : { x: 6, y: clamp(sy - 6, 16, r.height - 6) }) });
    label.textContent = lengthText(p.value);
    this.previewLayer.append(label);
    this.svg.append(this.previewLayer);
  },
  // A guide added (a click on a ruler; none where the page has one already), one removed, or all
  // of the page's (a guide's right-click menu)
  addGuide(axis, value) {
    const kind = axis === "x" ? "vertical" : "horizontal", pi = store.pageIndex;
    if ((store.page().guides?.[axis] || []).some((v) => Math.abs(v - value) < 0.01)) {
      announce(`There's a ${kind} guide there already`);
      return false;
    }
    store.update("Add guide", (doc) => { pageGuides(doc.pages[pi])[axis].push(value); });
    announce(`Added a ${kind} guide, ${lengthText(value, true)} from the ${axis === "x" ? "left" : "top"} edge`);
    return true;
  },
  removeGuide(axis, index) {
    const pi = store.pageIndex, value = store.page().guides[axis][index];
    store.update("Remove guide", (doc) => { doc.pages[pi].guides[axis].splice(index, 1); });
    announce(`Removed the ${axis === "x" ? "vertical" : "horizontal"} guide ${lengthText(value, true)} from the `
      + `${axis === "x" ? "left" : "top"} edge`);
  },
  removeAllGuides() {
    const pi = store.pageIndex;
    store.update("Remove guides", (doc) => { doc.pages[pi].guides = { x: [], y: [] }; });
    announce("Removed every guide from this page");
  },
  guideAt(pt) {
    if (!this.showsGuides() || !store.doc) return null;
    const g = store.page().guides || {};
    let best = null;
    ["x", "y"].forEach((axis, i) => (g[axis] || []).forEach((v, index) => {
      const d = Math.abs(this.toScreen(v, v)[i] - pt[i]);
      if (d <= GUIDE_HIT && (!best || d < best.d)) best = { axis, index, d };
    }));
    return best;
  },
  // The guide a press at pt takes (also its right-click menu and the hover cursor), with `hit` the
  // object under the pointer. Guides lie over objects, but the object still comes first when it
  // lies along the guide (a rule or thin box on it, within 2 × GUIDE_HIT px either side: it would
  // leave no room to grab it beside the guide), or with Shift, ⌘ (Ctrl) or Option held, which
  // only ever act on objects. A guide covered that way can still be dragged by its mark on a ruler
  guideOver(pt, hit, e = null) {
    if (hit && e && (e.shiftKey || addKey(e) || e.altKey)) return null;
    const guide = this.guideAt(pt);
    if (!guide || !hit) return guide;
    const i = guide.axis === "x" ? 0 : 1, b = itemBBox(hit), reach = (2 * GUIDE_HIT) / this.k;
    const v = store.page().guides[guide.axis][guide.index];
    return b[i] > v - reach && b[i + 2] < v + reach ? null : guide;
  },
  // axis "x" is a vertical guide (its x position), "y" a horizontal one; index null for a new guide
  startGuide(axis, index) {
    this.op = { type: "guide", axis, index, value: index === null ? null : store.page().guides[axis][index],
      pt: null, moved: false, remove: false, targets: this.snapTargets([], { guides: false }) };
  },
  // pt is in stage coordinates. Past the stage's edge (over a ruler) a new guide isn't placed yet
  // and an existing one would be removed.
  guideTo(pt, e) {
    const op = this.op, i = op.axis === "x" ? 0 : 1;
    const r = this.stage.getBoundingClientRect();
    op.moved = true;
    op.pt = pt;
    op.remove = pt[i] < 0 || pt[i] > (i ? r.height : r.width);
    const v = this.toPage(...pt)[i];
    op.value = op.remove ? v : this.snapGuide(v, i, op.targets, e);
    if (op.remove) this.snapGuides = [];
    this.drawGuides();
    this.drawOverlay();
  },
  finishGuide(op, cancelled) {
    this.snapGuides = [];
    const pi = store.pageIndex, axis = op.axis;
    const kind = axis === "x" ? "vertical" : "horizontal";
    if (!cancelled && op.moved && op.value !== null) {
      if (op.remove && op.index !== null) {
        store.update("Remove guide", (doc) => { doc.pages[pi].guides[axis].splice(op.index, 1); });
        announce(`Removed the ${kind} guide`);
      } else if (!op.remove) {
        store.update(op.index === null ? "Add guide" : "Move guide", (doc) => {
          const g = pageGuides(doc.pages[pi]);
          if (op.index === null) g[axis].push(op.value);
          else g[axis][op.index] = op.value;
        });
        announce(`${op.index === null ? "Added a" : "Moved the"} ${kind} guide, ${lengthText(op.value, true)} from the `
          + `${axis === "x" ? "left" : "top"} edge`);
      }
    }
    this.drawGuides();
    this.drawOverlay();
  },
  // The guide's position beside the pointer while it's dragged
  drawGuideLabel(o) {
    const op = this.op;
    if (!op.pt || op.value === null || (op.remove && op.index === null)) return;
    const r = this.stage.getBoundingClientRect();
    const label = s("text", { class: `guide-label${op.remove ? " removing" : ""}`,
      x: clamp(op.pt[0] + 14, 4, r.width - 130), y: clamp(op.pt[1] - 12, 16, r.height - 6) });
    label.textContent = op.remove ? "Release to remove" : lengthText(op.value);
    o.append(label);
  },
  // Escape during a drag puts everything back as it was
  cancelDrag() {
    const op = this.op;
    if (!op) return false;
    this.op = null;
    this.snapGuides = [];
    if (op.type === "adjust") op.cancelled = true;
    if (op.type === "pivot") { this.finishPivot(op, true); return true; }
    if (op.type === "tab") { this.finishTab(op, true); return true; }
    if (op.type === "boxrotate") this.loosePivot = op.loose;
    if (!["pan", "marquee", "draw", "guide"].includes(op.type)) store.cancelLive();
    this.drawGuides();
    this.drawOverlay();
    return true;
  },

  // Resizing and rotating --------------------------------------------------------------

  startHandle(hd, p, e) {
    const it = store.selected()[0];
    if (hd.kind === "crop") return this.startCropHandle(hd, p);
    if (hd.kind === "tab") return this.startTabHandle(hd, p);
    if (hd.kind === "pivot") return this.startPivot(p);
    if (hd.box) return hd.kind === "rotate" ? this.startBoxTurn(hd) : this.startBoxResize(hd, p);
    if (hd.part) return this.startCalloutDrag(hd, p);
    store.beginLive();
    const orig = JSON.parse(JSON.stringify(it));
    if (hd.kind === "resize") {
      // The handle stands outside the frame: the edge keeps its distance from the pointer, so it
      // doesn't jump out to where the handle was grabbed
      const local = apply(invert(frameMatrix(it.frame, it.rot || 0, it.flip_h, it.flip_v)), ...p);
      const [, , w, h] = it.frame, d = hd.dir;
      const grab = [d.includes("w") ? local[0] : d.includes("e") ? local[0] - w : 0,
        d.includes("n") ? local[1] : d.includes("s") ? local[1] - h : 0];
      this.op = { type: "resize", dir: d, orig, grab, moved: false, label: "Resize", targets: this.snapTargets([it.id]) };
    }
    else if (hd.kind === "rotate") this.op = { type: "rotate", orig, moved: false, label: "Rotate" };
    else if (hd.kind === "gap") {
      // The gap follows the pointer from where it was grabbed (the letters' edge), away from the bar
      const was = it.gap ?? this.els.get(it.id)?.labelGap ?? 0;
      this.op = { type: "gap", orig, moved: false, label: it.type === "bracket" ? "Bracket text gap" : "Scale bar text gap",
        offset: was - this.gapAt(orig, p) };
    }
    else if (hd.kind === "adjust") this.op = { type: "adjust", index: hd.index, orig, moved: false, label: "Adjust shape" };
    else if (hd.kind === "end" || hd.kind === "point") {
      this.op = { type: "end", index: hd.index, orig, moved: false, label: hd.kind === "end" ? "Move end" : "Move point",
        targets: this.snapTargets([it.id]) };
      if (hd.kind === "end") delete it[hd.index === 0 ? "start_link" : "end_link"];   // it attaches again where it's dropped
    }
    else if (hd.kind === "elbow") this.op = { type: "elbow", orig, moved: false, label: "Move elbow" };
    else if (hd.kind === "mid") {
      // A new point appears where the handle was and follows the pointer; nothing is kept
      // unless it actually moves
      const m = lineMidpoints(it)[hd.index];
      it.points.splice(hd.index + 1, 0, [m.at[0], m.at[1]]);
      const bending = orig.points.length === 2 && !orig.curve;
      if (bending) it.curve = "smooth";
      this.op = { type: "end", index: hd.index + 1, orig, moved: false, label: bending ? "Curve arrow" : "Add point",
        targets: this.snapTargets([it.id]) };
    }
  },
  // The middle stretch of an elbow connector dragged across: where it crosses, as a fraction of
  // the way between the ends (outside 0 to 1 takes it past them)
  elbowTo(p) {
    const op = this.op, it = findDeep(store.items(), op.orig.id);
    if (!it) return;
    const [a, p1, , b] = op.orig.points, level = Math.abs(p1[1] - a[1]) < 1e-9;
    const span = level ? b[0] - a[0] : b[1] - a[1];
    if (Math.abs(span) < 1e-9) return;
    op.moved = true;
    it.elbow = ((level ? p[0] - a[0] : p[1] - a[1]) / span);
    store.live();
  },
  removePoint(id, index) {
    const it = store.item(id);
    if (!it || it.type !== "line" || index <= 0 || index >= it.points.length - 1) return;
    store.update("Remove point", (doc) => { findDeep(doc.pages[store.pageIndex].items, id).points.splice(index, 1); });
    announce(`Removed a point; ${it.points.length - 2} middle point${it.points.length - 2 === 1 ? "" : "s"} left`);
  },
  insertPoint(id, p) {
    const it = store.item(id);
    if (!it || it.type !== "line") return;
    const { index } = nearestStretch(it, p);
    store.update("Add point", (doc) => {
      const x = findDeep(doc.pages[store.pageIndex].items, id);
      x.points.splice(index + 1, 0, [p[0], p[1]]);
      if (x.points.length === 3 && !x.curve) x.curve = "smooth";
    });
    announce("Added a point; drag it to reshape the line");
  },
  resizeTo(p, e) {
    const op = this.op, o = op.orig, it = store.selected()[0];
    const m = frameMatrix(o.frame, o.rot || 0, o.flip_h, o.flip_v);
    const local = apply(invert(m), ...p);
    local[0] -= op.grab?.[0] || 0;
    local[1] -= op.grab?.[1] || 0;
    const [, , w, h] = o.frame;
    let [x0, y0, x1, y1] = [0, 0, w, h];
    const dir = op.dir;
    if (dir.includes("w")) x0 = local[0];
    if (dir.includes("e")) x1 = local[0];
    if (dir.includes("n")) y0 = local[1];
    if (dir.includes("s")) y1 = local[1];
    if (o.zoom?.circle && dir.length === 1 && w > 0 && h > 0) {   // a circle's box from a side: the other way too, about its middle
      const d = dir === "e" || dir === "w" ? Math.abs(x1 - x0) : Math.abs(y1 - y0);
      if (dir === "e" || dir === "w") { y0 = h / 2 - d / 2; y1 = h / 2 + d / 2; } else { x0 = w / 2 - d / 2; x1 = w / 2 + d / 2; }
    }
    const keepAspect = o.zoom?.circle || ((o.type === "picture" || o.type === "symbol") !== e.shiftKey && dir.length === 2);
    if (keepAspect && dir.length === 2 && w > 0 && h > 0) {
      const sx = (x1 - x0) / w, sy = (y1 - y0) / h;
      const sc = Math.max(Math.abs(sx), Math.abs(sy));
      const nw = w * sc, nh = h * sc;
      if (dir.includes("w")) x0 = x1 - nw; else x1 = x0 + nw;
      if (dir.includes("n")) y0 = y1 - nh; else y1 = y0 + nh;
    }
    op.alt = e.altKey;
    if (e.altKey) {   // from the centre
      const cx = w / 2, cy = h / 2;
      const hw = Math.max(Math.abs(x1 - cx), Math.abs(x0 - cx)), hh = Math.max(Math.abs(y1 - cy), Math.abs(y0 - cy));
      if (dir.includes("w") || dir.includes("e")) { x0 = cx - hw; x1 = cx + hw; }
      if (dir.includes("n") || dir.includes("s")) { y0 = cy - hh; y1 = cy + hh; }
    }
    const nw = Math.max(Math.abs(x1 - x0), 0.5), nh = Math.max(Math.abs(y1 - y0), 0.5);
    const [cx, cy] = apply(m, (x0 + x1) / 2, (y0 + y1) / 2);
    it.frame = [cx - nw / 2, cy - nh / 2, nw, nh];
    if (it.text && it.text.autofit === "shape" && (dir.includes("e") || dir.includes("w"))) it.text.wrap = true;
    op.moved = true;
    store.live();
  },
  // A group, or several objects, resized together by a handle round them all (boxHandles). The
  // dragged side follows the pointer and the other stays put (Option/Alt: from the middle); a
  // corner keeps their proportions (Shift lets go), a side stretches them one way, pictures too.
  // Text sizes and line widths stay unless Scale text and lines is on (the scale_text_lines
  // setting), then they scale by the mean of the two ways. Not past the other side: nothing flips.
  // A turned group resizes along its own sides, so what's worked out here is as if it were level,
  // turned back about its middle (turned: turnedFrame, back: the pointer that way)
  startBoxResize(hd, p) {
    const sel = store.selected(), items = sel.length > 1 ? resizable(sel) : sel;
    const turned = turnedFrame(items, hd.rot || 0, false), d = hd.dir;
    if (!items.length || !turned) return;
    const [bx, by, bw, bh] = turned.frame, box = [bx, by, bx + bw, by + bh];
    const back = mul(translate(bx, by), invert(frameMatrix(turned.frame, turned.rot)));
    p = apply(back, ...p);
    store.beginLive();
    const grab = [d.includes("w") ? p[0] - box[0] : d.includes("e") ? p[0] - box[2] : 0,
      d.includes("n") ? p[1] - box[1] : d.includes("s") ? p[1] - box[3] : 0];
    const orig = items.map((it) => JSON.parse(JSON.stringify(it)));
    this.op = { type: "boxresize", dir: d, orig, items: orig, box, turned, back, grab, moved: false,
      label: "Resize", looks: !!this.defaults?.scale_text_lines, sx: 1, sy: 1, anchor: [0.5, 0.5] };
  },
  boxResizeTo(p, e) {
    const op = this.op, d = op.dir, [x0, y0, x1, y1] = op.box, w = x1 - x0, h = y1 - y0;
    p = apply(op.back, ...p);
    const [qx, qy] = [p[0] - op.grab[0], p[1] - op.grab[1]], [cx, cy] = [(x0 + x1) / 2, (y0 + y1) / 2];
    const alt = e.altKey;
    let sx = 1, sy = 1;
    if (w > 1e-6 && d.includes("e")) sx = alt ? (qx - cx) / (w / 2) : (qx - x0) / w;
    if (w > 1e-6 && d.includes("w")) sx = alt ? (cx - qx) / (w / 2) : (x1 - qx) / w;
    if (h > 1e-6 && d.includes("s")) sy = alt ? (qy - cy) / (h / 2) : (qy - y0) / h;
    if (h > 1e-6 && d.includes("n")) sy = alt ? (cy - qy) / (h / 2) : (y1 - qy) / h;
    if (d.length === 2 && !e.shiftKey) sx = sy = Math.max(sx, sy);
    // (at least 0.5 pt across, never turned inside out)
    sx = Math.max(sx, w > 1e-6 ? 0.5 / w : 1);
    sy = Math.max(sy, h > 1e-6 ? 0.5 / h : 1);
    const anchor = [alt ? 0.5 : d.includes("w") ? 1 : d.includes("e") ? 0 : 0.5, alt ? 0.5 : d.includes("n") ? 1 : d.includes("s") ? 0 : 0.5];
    scaleTogether(this.putBack(op.orig), sx, sy, anchor, { looks: op.looks, turned: op.turned });
    Object.assign(op, { sx, sy, anchor, moved: true });
    store.live();
  },
  // Objects as they were when a drag began (copies of them), put back to work out its next step;
  // returns them
  putBack(orig) {
    return orig.map((o) => {
      const it = findDeep(store.items(), o.id);
      if (!it) return null;
      for (const key of Object.keys(it)) delete it[key];
      return Object.assign(it, JSON.parse(JSON.stringify(o)));
    }).filter(Boolean);
  },
  // A group, or several objects, turned together by the round handle above them (boxHandles), about
  // their pivot (turnPoint: the middle of their outline unless it's been dragged elsewhere), as a
  // typed Rotation turns them (turnTogether). It pulls onto 45°
  // steps, and Shift keeps to 15° ones, as for one object (rotateTo): a group's own angle, which it
  // keeps (rot), or how far several objects have gone from where they were, which nothing keeps
  startBoxTurn(hd) {
    const sel = store.selected(), group = sel.length === 1, items = turnable(sel), mid = this.turnPoint(items);
    if (!mid) return;
    store.beginLive();
    const [hx, hy] = this.toPage(...hd.at), copy = (it) => JSON.parse(JSON.stringify(it));
    // Everything a turn changes, as it is now: lines left out with an end on what turns, and area
    // fills that go with their lines, with the point they fill from (carryFills)
    this.carryFills(store.items(), idsWithin(items), (q) => q);
    const along = this.turnsAlong(store.items(), idsWithin(items));
    this.op = { type: "boxrotate", orig: [...items, ...along].map(copy), items: items.map(copy), ids: items.map((it) => it.id), mid,
      outline: turnedFrame(resizable(sel)), group, from: group ? items[0].rot || 0 : 0, start: Math.atan2(hy - mid[1], hx - mid[0]),
      angle: 0, moved: false, label: "Rotate", loose: this.loosePivot };
  },
  boxTurnTo(p, e) {
    const op = this.op;
    let to = op.from + ((Math.atan2(p[1] - op.mid[1], p[0] - op.mid[0]) - op.start) * 180) / Math.PI;
    if (e.shiftKey) to = Math.round(to / 15) * 15;
    else if (this.snapEnabled(e) && Math.abs(to - Math.round(to / 45) * 45) <= ROT_SNAP) to = Math.round(to / 45) * 45;
    // (how far from the start, -180 to 180, to a millionth of a degree: what rot is kept to)
    const angle = Math.round(((((to - op.from) % 360) + 540) % 360 - 180) * 1e6) / 1e6;
    this.putBack(op.orig);
    this.loosePivot = op.loose;
    if (angle) this.turnTogether(store.items(), op.ids.map((id) => findDeep(store.items(), id)).filter(Boolean), angle, op.mid);
    Object.assign(op, { angle, moved: !!angle, snapped: Math.abs(to - Math.round(to / 45) * 45) < 1e-9, pt: this.toScreen(...p) });
    store.live();
  },
  // Several objects while they turn: each one's own outline, and theirs as a whole as it was, turned
  drawBoxTurn(o, sel) {
    const op = this.op, turn = turner(op.angle, ...op.mid);
    for (const it of sel) o.append(it.type === "line" ? this.outline(itemCorners(it), "sel-outline thin") : this.outlineAround(itemCorners(it), "sel-outline thin"));
    if (op.outline) {
      const [x, y, w, h] = op.outline.frame, up = (ROT_OFFSET + SEL_GAP) / this.k;
      o.append(this.outlineAround([[x, y], [x + w, y], [x + w, y + h], [x, y + h]].map(turn), "sel-outline"));
      const [cx, cy] = this.toScreen(...turn([x + w / 2, y - up]));
      o.append(s("circle", { class: "handle rot", cx, cy, r: HANDLE / 2 + 1 }));
    }
    this.drawPivot(o, { at: this.toScreen(...op.mid) });
    this.drawRotateLabel(o, op.mid, op.angle, true);
  },
  // Turning by the round handle. Shift keeps to 15° steps; otherwise, while snapping is on (and
  // ⌘ isn't held), the angle pulls onto 0°, 45°, 90°… within ROT_SNAP degrees and turns freely
  // in between. The angle shows beside the pointer, with a guide when it's on one of those
  // (drawRotateLabel)
  rotateTo(p, e) {
    const op = this.op, it = store.selected()[0], o = op.orig;
    const [x, y, w, h] = o.frame;
    let ang = (Math.atan2(p[1] - (y + h / 2), p[0] - (x + w / 2)) * 180) / Math.PI + 90;
    if (o.flip_v) ang += 180;
    if (e.shiftKey) ang = Math.round(ang / 15) * 15;
    else if (this.snapEnabled(e) && Math.abs(ang - Math.round(ang / 45) * 45) <= ROT_SNAP) ang = Math.round(ang / 45) * 45;
    it.rot = ((ang % 360) + 360) % 360;
    op.snapped = Math.abs(it.rot - Math.round(it.rot / 45) * 45) < 1e-9;
    op.pt = this.toScreen(...p);
    op.moved = true;
    store.live();
  },
  // How far a point is from a scale bar's or bracket's edge facing its label, towards the label
  gapAt(it, p) {
    const [lx, ly] = apply(invert(frameMatrix(it.frame, it.rot || 0)), ...p);
    const e = it.type === "bracket" ? bracketGapEdge(it) : gapEdge(it);
    return e.x !== undefined ? (lx - e.x) * e.dir : (ly - e.y) * e.dir;
  },
  // Whether a gap handle moves its letters across the screen (an upright bracket; a scale bar
  // turned upright with its label above or below, or level with its label beside it)
  gapAcross(it) {
    if (it?.type === "bracket") return !across(it);
    const upright = Math.abs(Math.sin(((it?.rot || 0) * Math.PI) / 180)) > 0.7;
    return it && beside(it) ? !upright : upright;
  },
  // A scale bar's or bracket's label dragged nearer or further: the bar stays where it is. Rounded to a tidy
  // amount (0.1 pt at 100%, finer zoomed in), or exact with ⌘/Ctrl held
  gapTo(p, e) {
    const op = this.op, it = store.selected()[0];
    if (!it) return;
    let gap = Math.max(this.gapAt(op.orig, p) + op.offset, 0);
    if (!(e.metaKey || e.ctrlKey)) {
      const step = roundStep(0.1 / this.zoom, "pt").pt;
      gap = Math.round(gap / step) * step;
    }
    (it.type === "bracket" ? keepBracketBar : keepBar)(it, (b) => { b.gap = +gap.toFixed(4); });
    op.pt = this.toScreen(...p);
    op.moved = true;
    store.live();
  },
  drawGapLabel(o, it) {
    const op = this.op;
    if (!op.pt || it?.gap == null) return;
    const r = this.stage.getBoundingClientRect();
    const label = s("text", { class: "guide-label", x: clamp(op.pt[0] + 14, 4, r.width - 90), y: clamp(op.pt[1] - 12, 16, r.height - 6) });
    label.textContent = `Gap ${fmt(it.gap, 2)} pt`;
    o.append(label);
  },
  // The angle beside the pointer while an object turns, and on 0°, 45°, 90°… a dashed guide
  // through its middle (mid) along its own up and down, so the snap shows. signed: how far several
  // objects have turned, either way, rather than an object's own angle
  drawRotateLabel(o, mid, rot, signed = false) {
    const op = this.op;
    if (!op.pt) return;
    if (op.snapped) {
      const [cx, cy] = this.toScreen(...mid);
      const [ux, uy] = apply(rotate(rot), 0, -1), reach = Math.hypot(op.pt[0] - cx, op.pt[1] - cy) + 24;
      o.append(s("line", { class: "snap-guide", x1: cx - ux * reach, y1: cy - uy * reach, x2: cx + ux * reach, y2: cy + uy * reach }));
    }
    const r = this.stage.getBoundingClientRect();
    const label = s("text", { class: "guide-label", x: clamp(op.pt[0] + 14, 4, r.width - 60), y: clamp(op.pt[1] - 12, 16, r.height - 6) });
    const shown = Math.round(rot * 10) / 10 || 0;
    label.textContent = `${fmt(signed ? shown : ((shown % 360) + 360) % 360, 1)}°`;
    o.append(label);
  },
  endTo(p, e) {
    const op = this.op, it = store.selected()[0];
    const isEnd = op.index === 0 || op.index === it.points.length - 1;
    // An end near a connection point attaches to it (hold ⌘/Ctrl to place it freely)
    const near = isEnd && !(e.metaKey || e.ctrlKey) ? this.siteNear(p, it.id) : null;
    op.link = near && this.linkTo(near);
    this.sitePointer = isEnd ? p : null;
    this.siteActive = near;
    let q = near ? near.at.slice() : this.snapPoint(p, op.targets, e);
    if (near) this.snapGuides = [];
    if (e.shiftKey && !near) {
      // Keep the stretch to the previous point at a multiple of 45 degrees
      const other = it.points[op.index === 0 ? 1 : op.index - 1];
      const ang = Math.round(Math.atan2(q[1] - other[1], q[0] - other[0]) / (Math.PI / 4)) * (Math.PI / 4);
      const len = Math.hypot(q[0] - other[0], q[1] - other[1]);
      q = [other[0] + Math.cos(ang) * len, other[1] + Math.sin(ang) * len];
    }
    it.points[op.index] = q;
    op.moved = true;
    store.live();
  },
  // Adjust handles: the engine works out the adjust values that bring the handle nearest the
  // pointer (each shape's formulas differ); one request at a time, always the latest position
  adjustTo(p) {
    const op = this.op, o = op.orig;
    op.target = apply(invert(frameMatrix(o.frame, o.rot || 0, o.flip_h, o.flip_v)), ...p);
    if (!op.busy) this.sendAdjust(op);
  },
  async sendAdjust(op) {
    op.busy = true;
    while (op.target && op.target !== op.sent && !op.cancelled) {
      const target = op.target;
      op.sent = target;
      const it = store.item(op.orig.id);
      if (!it) break;
      try {
        // The new adjust values and the shape drawn with them come back together
        const res = await rpc("adjust_shape", this.assetSizes(), it, op.index, target);
        if (op.cancelled) break;
        it.adj = res.adj;
        this.showDrawn(it, res.drawn, this.geomKey(it));
        op.moved = true;
        store.live();
      } catch (err) { console.error(err); break; }
    }
    op.busy = false;
    if (op.done && !op.cancelled) this.finishAdjust(op);
  },
  finishAdjust(op) {
    if (op.moved) store.endLive(op.label);
    else store.cancelLive();
    this.drawOverlay();
  },

  // Connections ------------------------------------------------------------------------
  // Line and arrow ends attach to objects' connection points (corners, side middles, ends,
  // dashes; connect.py) and follow them. A line keeps {item, site} in start_link / end_link.

  // An object's connection points on the page: [{key, at}]. An area fill has none: it takes its
  // shape from its lines, so an end on it went round in a loop, the fill and its lines creeping
  // across the page (its corners sit where its lines meet, and a shape's point came before a
  // line's: 2026-11-25); an end there takes the line instead
  sitesOf(it) {
    if (it.geom === "region") return [];
    if (it.tab) return boxSites(it);   // (its own shape changes as it goes along its frame)
    if (it.part === "base") return this.pastTabs(it, this.ownSites(it));
    return this.ownSites(it);
  },
  // A frame's points where a title tab stands on them are on the tab's outer edge: the frame's outline goes round it
  pastTabs(base, sites) {
    const g = [...listed(store.items())].map(([x]) => x).find((x) => isTabbed(x) && x.items.includes(base));
    if (!g) return sites;
    const e = frameEnd(g), set = [...setOut(e, tabsOf(g), g.tabs.rows).values()].filter((s) => s.hi > 0);
    return sites.map((site) => {
      for (const s of set) { const side = tabSide(e, s.side), [a, y] = side.to(site.at); if (Math.abs(y) < 0.02 && a > s.a0 && a < s.a1) return { ...site, at: side.at(a, s.hi) }; }
      return site;
    });
  },
  ownSites(it) {
    const e = this.els.get(it.id);
    if (it.type === "line") {
      const out = [{ key: "e0", at: it.points[0] }, { key: "e1", at: it.points[it.points.length - 1] },
        { key: "m", at: pointAlong(lineSamples(it), 0.5) }];
      if (e?.sites && e.origin) {   // its dashes, as drawn (moved along with the line since)
        const dx = it.points[0][0] - e.origin[0], dy = it.points[0][1] - e.origin[1];
        for (const [key, x, y] of e.sites) out.push({ key, at: [x + dx, y + dy] });
      }
      return out;
    }
    if (it.type === "shape" && e?.sites) {
      const m = frameMatrix(it.frame, it.rot || 0, it.flip_h, it.flip_v);
      return e.sites.map(([key, u, v]) => ({ key, at: apply(m, u * it.frame[2], v * it.frame[3]) }));
    }
    return boxSites(it);
  },
  // The connection point nearest p, within reach, on any object but `exceptId`. Main points
  // (corners, side middles, a circle's 8 points, ends) come first: a dash's points, which sit
  // right beside a corner's, count only where no main point is in reach. At the same spot (within
  // a pixel) a shape's point comes before a line's, so lines meeting at a corner each attach to the
  // shape, not one to the other's end
  siteNear(p, exceptId = null) {
    const reach = SITE_PX / this.k, same = 1 / this.k;
    let best = null;
    this.eachAttachable(exceptId, (it, sites, fused) => {
      for (const site of sites) {
        const d = Math.hypot(site.at[0] - p[0], site.at[1] - p[1]);
        if (d > reach) continue;
        const rank = isDashSite(site.key) ? 1 : 0, score = d + (it.type === "line" ? same : 0);
        if (!best || rank < best.rank || (rank === best.rank && score < best.score)) {
          best = { item: it.id, site: site.key, at: site.at, d, rank, score, fused };
        }
      }
    });
    return best;
  },
  // Every object an end of a line (its id, null for a new one) can attach to, with its points on the
  // page. A fused group counts as one thing, by its merged outline; while it's being edited inside, its
  // lines and shapes count each on their own instead (an end can go on any of them there)
  eachAttachable(lineId, fn) {
    const all = store.items();
    const visit = (items, drawn = null) => items.forEach((it) => {   // (drawn: what a fused group round these draws as one)
      if (it.hidden || it.id === lineId || drawn?.has(it.id)) return;
      if (it.type !== "group") return fn(it, this.sitesOf(it), false);
      if (isTabbed(it) && !drawn) return [tabBase(it), ...tabsOf(it)].forEach((x) => fn(x, this.sitesOf(x), false));   // (its outline is drawn from those)
      const parts = !drawn && fusedIn(it);
      if (parts && !store.scope.includes(it.id) && !hangsOn(all, it, lineId)) {
        fn(it, this.fusedSites(all, it) || [], true);
        return visit(it.items, new Set([...parts, ...fusedAreas(it, parts)].map((x) => x.id)));
      }
      visit(it.items, parts ? new Set() : drawn);
      if (!parts && !drawn) fn(it, this.sitesOf(it), false);
    });
    visit(all);
  },
  // Line ends on fused outlines --------------------------------------------------------
  //
  // An end attached to a fused group's merged outline follows that outline however it changes: the
  // group moved, turned or resized, objects in it edited, Round joins, or the group fused into a
  // bigger one. The outline's points are numbered afresh each time it's drawn, so the end is held by
  // place: its link is {item: the group, site, on, at}, `on` the line or shape in the group that point
  // of the outline belongs to and `at` where it is on that (placeOn). It takes the point nearest there,
  // of its kind if there's one (fusedSite). Unfused, or ungrouped, the end goes to the nearest
  // point of those objects, as a link to that one with `was`, what it had, for when they're fused again

  // A fused group's connection points on the page as it is now, or null until the engine has drawn it
  // so (only moved, they've moved with it)
  fusedSites(items, g) {
    const drawing = fusedDrawing(g, (id) => findDeep(items, id)), e = drawing && this.els.get(drawing.id);
    if (!e?.sites || !e.origin) return null;
    const [key, origin] = fusedKey(drawing), dx = origin[0] - e.origin[0], dy = origin[1] - e.origin[1];
    return e.geomKey === key ? e.sites.map(([k, x, y]) => ({ key: k, at: [x + dx, y + dy] })) : null;
  },
  // Which object in a fused group a point of its outline belongs to: the nearest, a line rather than a
  // shape where they meet (the corner there goes with the line)
  fusedPartAt(g, p) {
    const away = (it) => {
      if (it.type === "line") {
        const pts = lineSamples(it), d = Math.min(...pts.slice(1).map((b, i) => distToSegment(p, pts[i], b)));
        return Math.max(d - (it.stroke?.width || 0) / 2, 0) - 0.5;
      }
      const c = itemCorners(it);
      return Math.min(...c.map((a, i) => distToSegment(p, a, c[(i + 1) % c.length])), ...this.sitesOf(it).map((x) => Math.hypot(x.at[0] - p[0], x.at[1] - p[1])));
    };
    return (fusedIn(g) || []).map((it) => ({ it, d: away(it) })).reduce((a, b) => (!a || b.d < a.d ? b : a), null)?.it || null;
  },
  // A link as it stands among `items` now, changed in place where objects were fused or unfused since
  // (above); null where there's nothing left to attach to, undefined while what it goes to hasn't been
  // drawn yet (Make permanent's new shapes: main.js), whose points aren't known until then
  linkNow(items, line, key, p) {
    const link = line[key], held = link.on ? link : link.was;
    if (!held) return link;
    const g = fusedRound(items, held.on, line.id);
    if (g) {
      if (link.on !== held.on || link.item !== g.id) line[key] = { item: g.id, site: held.site, on: held.on, at: held.at };
      return line[key];
    }
    if (!link.on) return link;
    const target = findDeep(items, link.item), on = findDeep(items, link.on), was = { site: link.site, on: link.on, at: link.at };
    const there = target?.type === "group" && (!on || !!findDeep(target.items, link.on));   // (not taken out of the group)
    if (there && fusedIn(target) && !hangsOn(items, target, line.id)) {   // (the object it was on is gone, or hidden: another's)
      const part = this.fusedPartAt(target, p);
      return (line[key] = { item: target.id, site: link.site, on: part.id, at: placeOn(part, p) });
    }
    const from = on ? pointOn(on, link.at) : p, near = there ? fuseMembers(target.items) : [on || target];
    if (near.some((it) => it?.type === "shape" && it.geom !== "region" && !it.hidden && !this.sitesKnown(it))) return undefined;
    let best = null;
    for (const it of near) {
      if (!it || it === line || it.geom === "region" || (it.type === "line" && hangsOn(items, { type: "group", items: [it] }, line.id))) continue;
      for (const site of this.sitesOf(it)) {
        if (isDashSite(site.key)) continue;
        const d = Math.hypot(site.at[0] - from[0], site.at[1] - from[1]);
        if (!best || d < best.d - 1e-6) best = { d, item: it.id, site: site.key };
      }
    }
    return (line[key] = best && { item: best.item, site: best.site, ...(on ? { was } : {}) });
  },
  // The point of a fused outline an end is held at: nearest its place, one of its kind (corner, side's
  // middle, point round a curve, dash) unless another is much nearer. Until the outline is drawn as it
  // is now, the place itself, so the end keeps up. The link takes up the point's own place, so it goes
  // on with it as the outline changes again
  fusedSite(items, link) {
    const g = findDeep(items, link.item), on = findDeep(items, link.on), place = pointOn(on, link.at);
    const sites = this.fusedSites(items, g);
    if (!sites?.length) return { key: link.site, at: place };
    const kind = (key) => key.replace(/\d+/, "");
    const best = sites.map((x) => ({ x, d: Math.hypot(x.at[0] - place[0], x.at[1] - place[1]) + (kind(x.key) === kind(link.site) ? 0 : KIND_PT) }))
      .reduce((a, b) => (b.d < a.d ? b : a)).x;
    link.site = best.key;
    if (Math.hypot(best.at[0] - place[0], best.at[1] - place[1]) > 1e-4) link.at = placeOn(on, best.at);
    return best;
  },
  linkedTo(id) {
    const items = store.items();
    // (an end waiting for what replaced its fused group, linkNow: any of its objects)
    const waits = (k) => k.on && !findDeep(items, k.on) && !!findDeep(findDeep(items, k.item)?.items || [], id);
    return allLines(items).some((l) => [l.start_link, l.end_link].some((k) => k && (k.item === id || k.on === id || waits(k))));
  },
  // Attached ends go where their connection points are now (after every change, in its undo step);
  // a link whose object has gone is dropped, and one whose dash has gone takes the nearest dash
  followLinks(doc, again = 6) {
    const items = doc.pages[store.pageIndex]?.items;
    if (!items) return;
    finishEdits(doc, store.scope);        // a symbol edited in place goes back once it's left (symbols.js)
    followGrids(items);                   // grid layouts put their parts in their cells
    followZooms(items, doc.assets);       // zoom insets show what's in their boxes
    followLifted(items, doc.assets);      // text lifted out of a plot goes with its picture (liftedtext.js)
    followScaleBars(items, doc.assets);   // scale bars keep their length and place on their pictures
    syncLabels(items);                    // brackets' labels as their letters; quick-sets changed by hand let go
    followTabs(items);                    // title tabs go with their frames, as big as their words (tabs.js)
    followLabels(items);                  // panel labels go with their panels
    followCallouts(items, (id) => this.els.get(id)?.words);   // callouts go from their source to round their panels (callout.js)
    if (calloutsIn(items).some((g) => g.callout.to.copy)) followScaleBars(items, doc.assets);   // (scale bars on their enlarged copies, which have only now changed)
    for (const p of doc.pages) if (p.items !== items && calloutsIn(p.items).some((g) => g.callout.moved)) followCallouts(p.items);   // (a page moved while it wasn't shown)
    const lines = allLines(items).filter((l) => l.start_link || l.end_link);
    for (let pass = 0; pass < 3 && lines.length; pass++) {   // a few rounds for lines attached to lines
      let moved = false;
      for (const line of lines) {
        for (const [key, idx] of [["start_link", 0], ["end_link", line.points.length - 1]]) {
          const link = line[key] && this.linkNow(items, line, key, line.points[idx]);
          if (link === undefined) continue;   // (none, or waiting)
          if (!link) { delete line[key]; continue; }
          const target = findDeep(items, link.item);
          // (an end on an area fill, from before fills had no points, is let go where it is)
          if (!target || target === line || target.geom === "region") { delete line[key]; continue; }
          // (until a shape's own points, or a line's dashes, are back from the engine, wait: the
          // stand-in frame points number a shape's corners differently)
          if (!this.sitesKnown(target, link.site)) continue;
          const p = line.points[idx], site = link.on ? this.fusedSite(items, link) : this.linkSite(target, link, this.sitesOf(target), p);
          if (!site) { delete line[key]; continue; }
          if (Math.abs(p[0] - site.at[0]) > 1e-9 || Math.abs(p[1] - site.at[1]) > 1e-9) {
            line.points[idx] = [site.at[0], site.at[1]];
            moved = true;
          }
        }
      }
      if (!moved) break;
    }
    // Elbow connectors: their corners from their ends, square to the sides they're attached to
    for (const line of allLines(items).filter((l) => l.route === "elbow" && l.points.length >= 2)) {
      const a = line.points[0], b = line.points[line.points.length - 1];
      const pts = elbowRoute(a, b, this.attachedSide(line.start_link, items, a), this.attachedSide(line.end_link, items, b), line.elbow ?? 0.5);
      if (pts.length !== line.points.length || pts.some((q, i) => Math.abs(q[0] - line.points[i][0]) > 1e-9 || Math.abs(q[1] - line.points[i][1]) > 1e-9)) {
        line.points = pts;
      }
    }
    if (again && tabsBehind(items)) this.followLinks(doc, again - 1);   // (a frame round callouts or attached lines, now they're where they go)
  },
  // Whether the points a link needs are the object's own yet: a shape's come from the engine
  // (sitesOf stands in its frame's corners and side middles till then), and so do a line's dashes,
  // drawn for the line as it is (only moved since; turned, flipped or reshaped, they're the old
  // line's until it's drawn again, which follows the links once more)
  sitesKnown(target, key) {
    const e = this.els.get(target.id);
    if (target.type === "shape") return !!e?.sites;
    if (target.type === "line" && isDashSite(key)) return !!(e?.sites && e.origin && e.geomKey === this.geomKey(target)[0]);
    return true;
  },
  // The point a link is attached at, among the object's points now (p: the line's end as it is).
  // A main point keeps its name (a corner stays that corner through a resize). A dash's point is
  // held by where it was, not its number, which means another dash once the dashes change
  // (pattern, width, spacing, or a resize that refits them): it takes the dash point of its kind
  // (start, middle or end) nearest where it was, or, with no dashes now, the nearest main point.
  // Where it was is link.at, in the object's own terms (set as it attaches, linkTo); a link
  // without one (from an older file) starts from where the line's end is. Links are updated in place
  linkSite(target, link, sites, p) {
    const dist = (q, r) => Math.hypot(q.at[0] - r[0], q.at[1] - r[1]);
    const nearest = (list, r) => list.reduce((a, b) => (!a || dist(b, r) < dist(a, r) ? b : a), null);
    if (!isDashSite(link.site)) {
      const named = sites.find((x) => x.key === link.site);
      if (named) return named;
      const kind = link.site.replace(/\d.*$/, "");
      const site = nearest(sites.filter((x) => x.key.replace(/\d.*$/, "") === kind), p);
      if (site) link.site = site.key;
      return site;
    }
    const was = link.at ? this.linkPage(target, link.at) : p, end = link.site.slice(-1);
    // (a dot has only its middle, so an end on a dash's start or end takes the nearest dot)
    const all = sites.filter((x) => isDashSite(x.key)), dashes = all.filter((x) => x.key.endsWith(end));
    const site = nearest(dashes.length ? dashes : all.length ? all : sites.filter((x) => !isDashSite(x.key)), was);
    if (!site) return null;
    link.site = site.key;
    if (isDashSite(site.key)) link.at = this.linkLocal(target, site.at);
    else delete link.at;
    return site;
  },
  // A link to the connection point siteNear found; on a dash's point, with where it is (link.at)
  linkTo(near) {
    if (near.fused) {
      const on = this.fusedPartAt(findDeep(store.items(), near.item), near.at);
      return { item: near.item, site: near.site, on: on.id, at: placeOn(on, near.at) };
    }
    const link = { item: near.item, site: near.site }, target = isDashSite(near.site) && findDeep(store.items(), near.item);
    if (target) link.at = this.linkLocal(target, near.at);
    return link;
  },
  // A point in an object's own terms, so it moves with the object: a shape's as fractions of its
  // frame (before turning and flipping, as its points are given), a line's from its first point
  linkLocal(target, at) {
    const r = (v) => Math.round(v * 1e6) / 1e6;
    if (target.type === "line") return [r(at[0] - target.points[0][0]), r(at[1] - target.points[0][1])];
    const [, , w, h] = target.frame, q = apply(invert(frameMatrix(target.frame, target.rot || 0, target.flip_h, target.flip_v)), ...at);
    return [r(q[0] / (w || 1)), r(q[1] / (h || 1))];
  },
  linkPage(target, local) {
    if (target.type === "line") return [target.points[0][0] + local[0], target.points[0][1] + local[1]];
    const [, , w, h] = target.frame;
    return apply(frameMatrix(target.frame, target.rot || 0, target.flip_h, target.flip_v), local[0] * w, local[1] * h);
  },
  // After objects turn or flip (moved: their ids, their parts' too), the ends attached to them.
  // An end on a line that stayed put stays put where the object still has a point of the same
  // kind (a circle or rectangle flipped, a square turned a quarter: it looks the same, so its lines
  // shouldn't swing round it), attached to that point; otherwise it goes with its own point
  // (followLinks). An end on a line's dash is held from the line's first point (linkLocal), so
  // that place turns or mirrors with the line (linear: what the turn or flip does to a direction)
  keepEnds(items, moved, linear) {
    const kind = (key) => (isDashSite(key) ? `d${key.slice(-1)}` : key.replace(/\d.*$/, ""));
    for (const line of allLines(items)) {
      for (const [key, idx] of [["start_link", 0], ["end_link", line.points.length - 1]]) {
        const link = line[key], target = link && moved.has(link.item) && findDeep(items, link.item);
        // (mirrored, a place beside a line in a fused group is on its other side: placeOn)
        const [a, b] = [linear([1, 0]), linear([0, 1])], held = link && (link.on ? link : link.was);
        if (held && moved.has(held.on) && a[0] * b[1] - a[1] * b[0] < 0 && findDeep(items, held.on)?.type === "line") held.at = [held.at[0], -held.at[1]];
        if (!target || target.type === "group") continue;
        if (target.type === "line" && link.at) link.at = linear(link.at);
        if (moved.has(line.id) || !this.sitesKnown(target, link.site)) continue;
        // (a line's dashes are as drawn before it moved, so only its ends and middle count)
        const p = line.points[idx], here = this.sitesOf(target).find((x) => kind(x.key) === kind(link.site)
          && !(target.type === "line" && isDashSite(x.key)) && Math.hypot(x.at[0] - p[0], x.at[1] - p[1]) < 0.01);
        if (!here) continue;
        link.site = here.key;
        if (isDashSite(here.key)) link.at = this.linkLocal(target, here.at);
        else delete link.at;
      }
    }
  },
  // Objects turned together by `angle` degrees clockwise about a point, among a page's items: the
  // round handle above them, a typed Rotation, Rotate 90° and Transform Again all come here. A line
  // among them stays attached to what turns with it and lets go of anything else (detachMoved); a
  // line left out keeps its end where the objects still have a point of that kind (keepEnds)
  turnTogether(page, items, angle, mid) {
    const ids = idsWithin(items), turn = turner(angle, ...mid), loose = items.length > 1 && this.loosePivotOf(items);
    this.carryFills(page, ids, turn);
    detachMoved(items);
    for (const it of items) rotateItem(it, angle, ...mid);
    if (loose) this.loosePivot = { ids: looseKey(items), at: turn(loose), box: itemsBBox(items) };
    this.keepEnds(page, ids, turner(angle, 0, 0));
  },
  // Area fills whose lines and shapes all turn or mirror (moved: their ids): the point each fills
  // from goes too (region.at; to: where a point goes), or a fill between two crossing circles would
  // jump to the part across from it. The engine fills from there, then keeps it its own way
  // (regions.find). One whose lines only partly move follows them as ever
  carryFills(page, moved, to) {
    for (const it of followingFills(page, moved)) {
      const at = it.region.at || this.els.get(it.id)?.regionAt;
      if (at) it.region = { ...it.region, at: to(at) };
    }
  },
  // What turning objects changes besides them: lines left out that are attached to them, and area
  // fills left out whose lines all turn
  turnsAlong(page, moved) {
    const ends = allLines(page).filter((l) => [l.start_link, l.end_link].some((k) => k && moved.has(k.item)));
    return [...ends, ...followingFills(page, moved)].filter((it) => !moved.has(it.id));
  },
  // The way out of the side of an object an end is attached to: [dx, dy], or null
  attachedSide(link, items, at) {
    const target = link && ((link.on && findDeep(items, link.on)) || findDeep(items, link.item));   // (on a fused outline: the object it's on there)
    if (!target || (target.type === "line" && !link.on)) return null;
    const b = itemBBox(target), d = [at[0] - b[0], b[2] - at[0], at[1] - b[1], b[3] - at[1]];
    return [[-1, 0], [1, 0], [0, -1], [0, 1]][d.indexOf(Math.min(...d))];
  },
  // While a line end is being placed: the connection points of the objects near the pointer
  drawSites(o) {
    const p = this.sitePointer;
    if (!p) return;
    const pad = 24 / this.k;
    this.eachAttachable(this.op?.type === "end" ? store.selection[0] : null, (it, sites) => {
      const b = itemBBox(it);
      if (p[0] < b[0] - pad || p[0] > b[2] + pad || p[1] < b[1] - pad || p[1] > b[3] + pad) return;
      for (const site of sites) {
        const dash = site.key[0] === "d";
        if (dash && Math.hypot(site.at[0] - p[0], site.at[1] - p[1]) > 4 * pad) continue;   // dashes only nearby
        const [x, y] = this.toScreen(...site.at);
        o.append(s("circle", { class: `site${dash ? " dash" : ""}`, cx: x, cy: y, r: dash ? 2.5 : 3.5 }));
      }
    });
    if (this.siteActive) {
      const [x, y] = this.toScreen(...this.siteActive.at);
      o.append(s("circle", { class: "site active", cx: x, cy: y, r: 5.5 }));
    }
  },
  // "corner 2 of Rectangle", for announcements and the properties panel
  siteLabel(link) {
    const target = findDeep(store.items(), link.item);
    if (link.on && target) return `${siteName(link.site)} of ${target.name ? `“${target.name}”, fused` : "a fused outline"}`;
    return `${siteName(link.site)} of ${target ? describeItem(target, store.doc).split(",")[0] : "an object"}`;
  },

  // Drawing tools ----------------------------------------------------------------------

  setTool(tool, geom = null) {
    if (this.pen && tool !== (this.pen.freeform ? "freeform" : "pen")) this.finishPen(false);
    if (tool !== "select") this.pointEdit = null;
    if (this.editing) this.commitEdit();
    if (tool === "shape" && geom) this.shapeGeom = geom;
    if (tool !== "callout" && this.tool === "callout") { this.calloutFrom = this.calloutAim = null; requestAnimationFrame(() => this.drawOverlay()); }
    if (this.cutting && tool !== "calloutcut") { this.cutting = null; this.drawOverlay(); }
    if (this.fuseCutting && tool !== "fusecut") { this.fuseCutting = null; this.drawOverlay(); window.dispatchEvent(new Event("fuse-choices")); }
    this.tool = tool;
    this.stage.style.cursor = tool === "select" ? "default" : tool === "painter" ? "copy" : "crosshair";
    if (this.onToolChange) this.onToolChange(tool);
  },
  startDraw(p, e) {
    const targets = this.snapTargets([]);
    const lineTool = ["line", "arrow"].includes(this.tool);
    const near = lineTool && !(e.metaKey || e.ctrlKey) ? this.siteNear(p) : null;
    const start = near ? near.at.slice() : this.snapPoint(p, targets, e);
    this.op = { type: "draw", tool: this.tool, start, cur: start, targets, moved: false,
      startLink: near && this.linkTo(near) };
  },
  drawTo(p, e) {
    const op = this.op;
    const lineTool = ["line", "arrow"].includes(op.tool);
    const near = lineTool && !(e.metaKey || e.ctrlKey) ? this.siteNear(p) : null;
    op.endLink = near && this.linkTo(near);
    this.sitePointer = lineTool ? p : null;
    this.siteActive = near;
    let q = near ? near.at.slice() : this.snapPoint(p, op.targets, e);
    if (near) this.snapGuides = [];
    if (e.shiftKey && !near) {
      const dx = q[0] - op.start[0], dy = q[1] - op.start[1];
      if (["line", "arrow"].includes(op.tool)) {
        const ang = Math.round(Math.atan2(dy, dx) / (Math.PI / 4)) * (Math.PI / 4);
        const len = Math.hypot(dx, dy);
        q = [op.start[0] + Math.cos(ang) * len, op.start[1] + Math.sin(ang) * len];
      } else {
        const d = Math.max(Math.abs(dx), Math.abs(dy));
        q = [op.start[0] + Math.sign(dx || 1) * d, op.start[1] + Math.sign(dy || 1) * d];
      }
    }
    op.cur = q;
    op.moved = Math.hypot(q[0] - op.start[0], q[1] - op.start[1]) * this.k > 3;
    this.drawOverlay();
  },
  // What's being drawn: a dashed line, or a box with the shape's outline in it (part of every
  // redraw of the overlay, so nothing wipes it mid-drag)
  drawPreview(o) {
    const op = this.op;
    const [ax, ay] = this.toScreen(...op.start), [bx, by] = this.toScreen(...op.cur);
    if (["line", "arrow"].includes(op.tool)) o.append(s("line", { class: "draw-preview", x1: ax, y1: ay, x2: bx, y2: by }));
    else if (op.tool === "sigbracket") {   // the span it will cover, across or upright
      const upright = Math.abs(by - ay) > Math.abs(bx - ax);
      o.append(s("line", { class: "draw-preview", x1: ax, y1: ay, x2: upright ? ax : bx, y2: upright ? by : ay }));
    }
    else {
      const box = [Math.min(ax, bx), Math.min(ay, by), Math.abs(bx - ax), Math.abs(by - ay)];
      o.append(s("rect", { class: "draw-preview", x: box[0], y: box[1], width: box[2], height: box[3] }));
      // The shape's outline (its menu icon, stretched over the box) shows what is being drawn
      const shape = shapeCatalog.shapes[this.toolGeom(op.tool)];
      if (shape?.icon && box[2] > 2 && box[3] > 2) {
        const [ix, iy, iw, ih] = shape.box;
        o.append(s("path", { class: "draw-preview shape", d: shape.icon,
          transform: `translate(${box[0]} ${box[1]}) scale(${box[2] / iw} ${box[3] / ih}) translate(${-ix} ${-iy})` }));
      }
    }
  },
  toolGeom(tool) { return tool === "shape" ? this.shapeGeom : TOOL_GEOMS[tool]; },
  // Enter with a drawing tool: one object in the middle of the view (off the page too)
  placeDefault() {
    if (this.tool === "fill") return announce("Click inside an area that lines and shapes enclose to fill it");
    if (this.tool === "callout" && this.calloutFrom && isZoom(this.calloutKind)) return this.makeCalloutTo(this.calloutFrom, this.calloutBeside(this.calloutFrom));
    if (this.tool === "callout" && this.calloutFrom && isBracket(this.calloutKind)) return this.makeCalloutTo(this.calloutFrom, this.spanBeside(this.calloutFrom));
    if (this.tool === "callout") return announce(this.calloutHow === "bracket" ? "Drag along what the bracket spans, or click an object, first" : this.calloutHow === "leader" ? "Click what the leader points at, then where its label goes" : this.calloutHow !== "point" ? "Drag round the area to show more of first" : "Click what the callout starts from, then what it goes to; or select them all and choose Make callout");
    if (this.tool === "scalebar") {
      const id = this.scaleBarTarget();
      if (!id) return announce("Click a picture first, then drag across it to draw its scale bar");
      this.setTool("select");
      return this.onScaleBarCorner?.(id);
    }
    if (this.tool === "painter") return this.onPaint?.(null, true);   // Enter paints what's selected
    const r = this.stage.getBoundingClientRect(), c = this.toPage(r.width / 2, r.height / 2);
    this.finishDraw({ type: "draw", tool: this.tool, start: c, cur: c, moved: false, centred: true });
  },
  finishDraw(op) {
    const d = this.defaults || {};
    const stroke = { color: "#000000", width: d.stroke_width || 1, dash: "solid", cap: "round", join: "round", opacity: 1 };
    let [ax, ay] = op.start, [bx, by] = op.cur;
    if (!op.moved && !["text", "label"].includes(op.tool)) {
      // A click (or Enter) without dragging: a 2 cm object from the click, or centred on the view
      const half = op.centred ? DEFAULT_SIZE / 2 : 0;
      const line = ["line", "arrow", "sigbracket"].includes(op.tool);
      [ax, ay] = [ax - half, line ? ay : ay - half];
      [bx, by] = [ax + DEFAULT_SIZE, line ? ay : ay + DEFAULT_SIZE];
    }
    const frame = [Math.min(ax, bx), Math.min(ay, by), Math.abs(bx - ax), Math.abs(by - ay)];
    let item = null;
    const tool = op.tool;
    if (tool === "text" || tool === "label") {
      const lab = tool === "label";
      // A label takes the look of the page's journal (labels.js), else the one in Settings
      const journal = lab && pageLabels(store.page(), this.journals), pl = journal || d.panel_label || {};
      const run = { t: lab ? this.nextPanelLetter(journal) : "", font: lab ? pl.font || "Helvetica" : d.text?.font || "Helvetica",
        size: lab ? pl.size || 8 : d.text?.size || 6, bold: lab ? !!pl.bold : false, italic: false, color: "#000000", kern: true };
      const boxed = op.moved && !lab;
      item = { id: uid("it"), type: "shape", geom: "rect", textbox: true, stroke: null, fill: null, rot: 0,
        frame: boxed ? frame : [ax, ay, 10, 10],
        text: { paragraphs: [{ align: "l", runs: [run] }], insets: boxed ? [7.2, 3.6, 7.2, 3.6] : [0, 0, 0, 0],
          wrap: boxed, anchor: "t", autofit: "shape" } };
      if (lab) item.panel_label = true;
      // A figure with a text style called Panel label gives it to new labels (but the page's journal comes first)
      const labelStyle = lab && !journal && (store.doc.text_styles || []).find((x) => x.name.trim().toLowerCase() === "panel label");
      if (labelStyle) applyTextStyle(item, labelStyle);
      // A label put on or near a picture or group stays with it (labels.js)
      const panel = lab && panelAt(store.scopeItems(), [ax, ay]);
      if (panel) item.attach = { to: panel.id };
      store.update(lab ? "Add panel label" : "Add text", (doc) => store.container(doc).push(item), { select: [item.id] });
      this.setTool("select");
      if (!lab) setTimeout(() => this.startEdit(item.id, true), 30);
      return;
    }
    if (tool === "sigbracket") {
      // A significance bracket over the span dragged: across (bar at the drag's height, label
      // above) or, dragged upright, with its label to the right
      const upright = Math.abs(by - ay) > Math.abs(bx - ax);
      item = { id: uid("it"), type: "bracket", label: "*", size: 6, bold: false, rot: 0, dir: upright ? "right" : "up", tick: 4,
        stroke: { color: "#000000", width: 0.75, dash: "solid", cap: "round", join: "miter", opacity: 1 } };
      item.frame = upright ? [ax, Math.min(ay, by), 4 + 6 * 1.5 + 6, Math.max(Math.abs(by - ay), 1)]
        : [Math.min(ax, bx), ay - labelRoom(item), Math.max(Math.abs(bx - ax), 1), labelRoom(item) + 4];
      store.update("Add bracket", (doc) => store.container(doc).push(item), { select: [item.id] });
      announce("Added a significance bracket: choose its label in its own tab");
      this.setTool("select");
      return;
    }
    if (tool === "line" || tool === "arrow") {
      item = { id: uid("it"), type: "line", points: [[ax, ay], [bx, by]], stroke,
        arrow_start: null, arrow_end: tool === "arrow" ? { type: "triangle", w: "med", len: "med" } : null };
      if (op.startLink) item.start_link = op.startLink;
      if (op.endLink && op.moved) item.end_link = op.endLink;
    } else {
      const geom = this.toolGeom(tool);
      if (!geom) { this.drawOverlay(); return; }
      item = { id: uid("it"), type: "shape", geom, frame, rot: 0, flip_h: false, flip_v: false, stroke,
        fill: null, arrow_start: null, arrow_end: null };
    }
    store.update("Draw", (doc) => store.container(doc).push(item), { select: [item.id] });
    announce(`Added ${describeItem(item, store.doc)}`);
    this.setTool("select");
  },
  // The first letter no label on the page has, written as the journal's labels are (or in the
  // case Settings gives)
  nextPanelLetter(journal = null) {
    const used = new Set();
    for (const it of store.items()) {
      const letter = labelLetter((it.text?.paragraphs?.[0]?.runs || []).map((r) => r.t).join("").trim());
      if (letter) used.add(letter.toLowerCase());
    }
    const look = journal || { case: this.defaults?.panel_label?.case || "lower" };
    for (let c = 97; c < 123; c++) {
      const ch = String.fromCharCode(c);
      if (!used.has(ch)) return asLabel(ch, look);
    }
    return asLabel("a", look);
  },

  // The pen and point editing (pen.js) ------------------------------------------------
  // The pen: a click places a corner, a drag pulls out a smooth point's handles, a click on the
  // first point closes the shape; Enter, Escape or a double-click finishes an open path, and
  // Backspace takes back the last point. An open path of corners becomes a line.
  // The Freeform tool (pen.freeform), as in PowerPoint: a click places a corner (straight lines
  // between them), a drag draws freehand, made into smooth curves as it's let go (fitFreehand);
  // finishing as with the pen, and letting go of a drag on the first point closes the shape too.

  penDown(p, e) {
    this.penTargets ||= this.snapTargets([]);
    const q = this.snapPoint(p, this.penTargets, e), pen = this.pen ||= { nodes: [], freeform: this.tool === "freeform" };
    const first = pen.nodes[0];
    if (first && pen.nodes.length >= 2) {
      const [ax, ay] = this.toScreen(...first.p), [bx, by] = this.toScreen(...q);
      if (Math.hypot(ax - bx, ay - by) <= HANDLE) return this.finishPen(true);
    }
    pen.nodes.push({ p: q, hin: null, hout: null, smooth: false });
    this.op = { type: "pen", trail: pen.freeform ? [q] : null, drawing: false };
    this.drawOverlay();
  },
  penDrag(p) {
    const n = this.pen?.nodes[this.pen.nodes.length - 1];
    if (!n) return;
    if (this.pen.freeform) {
      const op = this.op;
      if (!op.drawing && Math.hypot(p[0] - n.p[0], p[1] - n.p[1]) * this.k < 3) return;
      op.drawing = true;
      op.trail.push(p);
      this.penHover = null;
      this.drawOverlay();
      return;
    }
    if (Math.hypot(p[0] - n.p[0], p[1] - n.p[1]) * this.k < 3) Object.assign(n, { hin: null, hout: null, smooth: false });
    else Object.assign(n, { hout: p, hin: [2 * n.p[0] - p[0], 2 * n.p[1] - p[1]], smooth: true });
    this.penHover = null;
    this.drawOverlay();
  },
  // A freehand stretch let go: smooth curves within half a point of where the pointer went, or two
  // pixels on the screen (so a hand's wobble goes), each of its points marked as one stretch so
  // Backspace takes it back whole; let go on the first point, the shape closes
  penUp(op, cancelled) {
    const pen = this.pen;
    if (!pen?.freeform || !op.drawing || cancelled || op.trail.length < 2) return this.drawOverlay();
    const start = pen.nodes[pen.nodes.length - 1];
    const fitted = fitFreehand(op.trail, Math.max(0.5, 2 / this.k));
    const run = (pen.runs = (pen.runs || 0) + 1);
    start.hout = fitted[0].hout;
    start.smooth = false;
    const added = fitted.slice(1).map((n) => ({ ...n, run }));
    const first = pen.nodes[0], end = added[added.length - 1];
    const [ax, ay] = this.toScreen(...first.p), [bx, by] = this.toScreen(...end.p);
    if (pen.nodes.length + added.length >= 3 && Math.hypot(ax - bx, ay - by) <= HANDLE) {
      // (the stretch ends on the first point: that point takes its last curve)
      added.pop();
      first.hin = end.hin;
      pen.nodes.push(...added);
      return this.finishPen(true);
    }
    pen.nodes.push(...added);
    this.drawOverlay();
  },
  finishPen(closed) {
    const pen = this.pen;
    this.pen = this.penHover = this.penTargets = null;
    // A double-click's second click lands on the last point again, and a freehand stretch may start
    // on the point just clicked: one point there, with the curve out of it
    const nodes = [];
    for (const n of pen?.nodes || []) {
      const prev = nodes[nodes.length - 1];
      if (prev && !n.hin && Math.hypot(n.p[0] - prev.p[0], n.p[1] - prev.p[1]) <= 0.01) {
        if (n.hout) prev.hout = n.hout;
        continue;
      }
      nodes.push(n);
    }
    if (nodes.length < 2) { this.drawOverlay(); return; }
    const d = this.defaults || {};
    const stroke = { color: "#000000", width: d.stroke_width || 1, dash: "solid", cap: "round", join: "round", opacity: 1 };
    let item;
    if (!closed && nodes.every((n) => !n.hin && !n.hout)) {
      item = { id: uid("it"), type: "line", points: nodes.map((n) => n.p), stroke, arrow_start: null, arrow_end: null };
    } else {
      item = { id: uid("it"), type: "shape", geom: "custom", frame: [0, 0, 1, 1], rot: 0, flip_h: false, flip_v: false, stroke, fill: null,
        arrow_start: null, arrow_end: null };
      writeRings(item, [{ nodes, closed, group: 0, fill: true, stroke: true }]);
    }
    store.update(pen.freeform ? "Draw a freeform shape" : "Draw with the pen", (doc) => store.container(doc).push(item), { select: [item.id] });
    announce(`Drew ${closed ? "a closed shape" : item.type === "line" ? "a line" : "an open path"} of ${nodes.length} points; `
      + (item.type === "shape" ? "double-click it to edit its points" : "drag its points to change it"));
    this.setTool("select");
  },
  drawPen(o) {
    const pen = this.pen, S = (p) => this.toScreen(...p).join(" ");
    if (!pen?.nodes.length) return;
    let d = `M${S(pen.nodes[0].p)}`;
    pen.nodes.slice(1).forEach((n, i) => {
      const a = pen.nodes[i];
      d += a.hout || n.hin ? `C${S(a.hout || a.p)} ${S(n.hin || n.p)} ${S(n.p)}` : `L${S(n.p)}`;
    });
    o.append(s("path", { class: "pen-path", d }));
    if (this.op?.type === "pen" && this.op.drawing) {   // (a freehand stretch as it's drawn)
      o.append(s("polyline", { class: "pen-path", points: this.op.trail.map((q) => this.toScreen(...q).join(",")).join(" ") }));
    }
    const last = pen.nodes[pen.nodes.length - 1];
    if (this.penHover) {
      o.append(s("path", { class: "pen-next", d: `M${S(last.p)}${last.hout ? `C${S(last.hout)} ${S(this.penHover)} ` : "L"}${S(this.penHover)}` }));
    }
    for (const h0 of [last.hin, last.hout].filter(Boolean)) {
      const [x1, y1] = this.toScreen(...last.p), [x2, y2] = this.toScreen(...h0);
      o.append(s("line", { class: "pt-arm", x1, y1, x2, y2 }), s("circle", { class: "pt-handle", cx: x2, cy: y2, r: 3.5 }));
    }
    pen.nodes.forEach((n, i) => {
      const [x, y] = this.toScreen(...n.p), r = i === 0 && pen.nodes.length >= 2 ? 4.5 : 3.5;
      o.append(s("rect", { class: `pt-node${i === 0 ? " first" : ""}`, x: x - r, y: y - r, width: 2 * r, height: 2 * r }));
    });
  },

  // Editing a freeform shape's points: drag a point or a handle (Option for a corner), click the
  // outline to add a point, double-click a point for smooth or corner, Delete removes the one
  // picked, Escape or Enter when done
  startPointEdit(id) {
    const it = store.item(id);
    if (it?.geom !== "custom" || it.locked) return;
    store.select([id]);
    this.pointEdit = { id, sel: null };
    this.drawOverlay();
    announce("Editing points: drag a point or handle, click the outline to add a point, double-click a point to make it "
      + "smooth or a corner, Delete removes it, Escape when done");
  },
  endPointEdit() {
    if (!this.pointEdit) return false;
    this.pointEdit = null;
    this.drawOverlay();
    announce("Done editing points");
    return true;
  },
  // What's under the pointer: a handle, a point, or the outline
  pointHit(it, pt) {
    const rings = ringsOf(it), S = (q) => this.toScreen(...toPageOf(it, q));
    const close = (q, r) => { const [x, y] = S(q); return Math.hypot(x - pt[0], y - pt[1]) <= r; };
    for (let ri = 0; ri < rings.length; ri++) {
      for (let ni = 0; ni < rings[ri].nodes.length; ni++) {
        const n = rings[ri].nodes[ni];
        for (const kind of ["hin", "hout"]) if (n[kind] && close(n[kind], HANDLE)) return { kind, ri, ni };
      }
    }
    for (let ri = 0; ri < rings.length; ri++) {
      for (let ni = 0; ni < rings[ri].nodes.length; ni++) if (close(rings[ri].nodes[ni].p, HANDLE)) return { kind: "node", ri, ni };
    }
    const found = nearestOn(rings, toLocal(it, this.toPage(...pt)));
    if (found && close(found.at, 5)) return { kind: "seg", ...found };
    return null;
  },
  pointDown(pt, p) {
    const it = store.item(this.pointEdit.id);
    const hit = it && this.pointHit(it, pt);
    if (hit && hit.kind !== "seg") {
      this.pointEdit.sel = { ri: hit.ri, ni: hit.ni };
      store.beginLive();
      this.op = { type: "pointdrag", hit, start: p, item0: JSON.parse(JSON.stringify(it)), rings: ringsOf(it), moved: false,
        targets: this.snapTargets([it.id]) };
      this.drawOverlay();
      return true;
    }
    if (hit) {
      const rings = ringsOf(it), ni = splitAt(rings, hit.ring, hit.seg, hit.t);
      store.update("Add point", (doc) => writeRings(findDeep(doc.pages[store.pageIndex].items, it.id), rings));
      this.pointEdit.sel = { ri: hit.ring, ni };
      announce("Added a point");
      return true;
    }
    if (it && hitItem(it, p, 4 / this.k)) return true;   // inside the shape: nothing to do
    this.endPointEdit();
    return false;
  },
  pointDragTo(p, e) {
    const op = this.op, live = findDeep(store.items(), this.pointEdit?.id);
    if (!live || (!op.moved && Math.hypot(p[0] - op.start[0], p[1] - op.start[1]) * this.k < 2)) return;
    op.moved = true;
    const rings = JSON.parse(JSON.stringify(op.rings)), n = rings[op.hit.ri].nodes[op.hit.ni];
    if (op.hit.kind === "node") {
      const q = this.snapPoint(p, op.targets, e), [x0, y0] = toLocal(op.item0, op.start), [x1, y1] = toLocal(op.item0, q);
      moveNode(n, x1 - x0, y1 - y0);
    } else {
      moveHandle(n, op.hit.kind, toLocal(op.item0, p), e.altKey);
    }
    const tmp = JSON.parse(JSON.stringify(op.item0));
    writeRings(tmp, rings);
    live.frame = tmp.frame;
    live.path = tmp.path;
    store.live();
  },
  drawPointEdit(o, it) {
    const rings = ringsOf(it), S = (q) => this.toScreen(...toPageOf(it, q)), sel = this.pointEdit?.sel;
    let d = "";
    for (const r of rings) {
      d += `M${S(r.nodes[0].p).join(" ")}`;
      for (const [a, b] of segments(r)) {
        d += a.hout || b.hin ? `C${S(a.hout || a.p).join(" ")} ${S(b.hin || b.p).join(" ")} ${S(b.p).join(" ")}` : `L${S(b.p).join(" ")}`;
      }
      if (r.closed) d += "Z";
    }
    o.append(s("path", { class: "point-path", d }));
    rings.forEach((r, ri) => r.nodes.forEach((n, ni) => {
      const [x, y] = S(n.p);
      for (const h0 of [n.hin, n.hout].filter(Boolean)) {
        const [hx, hy] = S(h0);
        o.append(s("line", { class: "pt-arm", x1: x, y1: y, x2: hx, y2: hy }), s("circle", { class: "pt-handle", cx: hx, cy: hy, r: 3.5 }));
      }
      const picked = sel && sel.ri === ri && sel.ni === ni;
      o.append(s("rect", { class: `pt-node${picked ? " picked" : ""}${n.smooth ? " smooth" : ""}`, x: x - 3.5, y: y - 3.5, width: 7, height: 7 }));
    }));
  },
  // Keys while drawing with the pen or editing points (before the editor's shortcuts, so Delete
  // removes a point rather than the shape)
  penKey(e) {
    if (this.pen) {
      if (e.key === "Enter" || e.key === "Escape") { this.finishPen(false); return true; }
      if (e.key === "Backspace" || e.key === "Delete") {
        // (a freehand stretch goes back whole, to the point it started from)
        const nodes = this.pen.nodes, run = nodes[nodes.length - 1].run;
        if (run) {
          while (nodes.length && nodes[nodes.length - 1].run === run) nodes.pop();
          if (nodes.length) Object.assign(nodes[nodes.length - 1], { hout: null, smooth: false });
        } else nodes.pop();
        if (!this.pen.nodes.length) this.pen = null;
        this.drawOverlay();
        return true;
      }
      return false;
    }
    if (!this.pointEdit) return false;
    if (e.key === "Escape" || e.key === "Enter") return this.endPointEdit();
    if (e.key !== "Backspace" && e.key !== "Delete") return false;
    const it = store.item(this.pointEdit.id), sel = this.pointEdit.sel;
    if (!it || !sel) return true;
    const rings = ringsOf(it), r = rings[sel.ri];
    if (!r || r.nodes.length <= 2) { announce("A path needs at least two points"); return true; }
    r.nodes.splice(sel.ni, 1);
    store.update("Remove point", (doc) => writeRings(findDeep(doc.pages[store.pageIndex].items, it.id), rings));
    this.pointEdit.sel = null;
    announce("Removed the point");
    return true;
  },

  // Cropping ------------------------------------------------------------------------

  // ratio (width / height): after an aspect ratio crop (crop.js), corners keep it until cropping
  // ends; the sides, or Shift, crop freely
  startCrop(id, { ratio = null, ratioName = "" } = {}) {
    const it = store.item(id);
    if (!it || it.type !== "picture") return;
    store.select([id]);
    this.cropping = id;
    this.cropRatio = ratio;
    this.drawGhost();
    this.drawOverlay();
    announce(ratio ? `Cropping to ${ratioName || "that shape"}. Drag a corner to crop and keep it, or a side or Shift to crop freely; `
      + "drag the picture to move it inside the frame, press Enter when done."
      : "Cropping. Drag the edges to crop, drag the picture to move it inside the frame, press Enter when done.");
  },
  endCrop() {
    this.cropping = null;
    this.cropRatio = null;
    this.ghostLayer.replaceChildren();
    this.drawOverlay();
    announce("Done cropping");
  },
  // The whole uncropped picture, faint, behind the crop window
  fullFrame(it) {
    const asset = store.doc.assets[it.asset];
    const [sw, sh] = (asset.page_sizes && asset.page_sizes[it.page_index || 0]) || asset.size_pt;   // (as drawn: renderPicture)
    const [l, t, r, b] = it.crop;
    const scx = it.frame[2] / (sw * (1 - l - r)), scy = it.frame[3] / (sh * (1 - t - b));
    const m = frameMatrix(it.frame, it.rot || 0, it.flip_h, it.flip_v);
    const full = mul(m, mul(translate(-l * sw * scx, -t * sh * scy), [scx, 0, 0, scy, 0, 0]));
    return { m: full, sw, sh, scx, scy };
  },
  drawGhost() {
    const it = store.item(this.cropping);
    this.ghostLayer.replaceChildren();
    if (!it) return;
    const asset = store.doc.assets[it.asset];
    const { m, sw, sh } = this.fullFrame(it);
    const g = s("g", { transform: svgMatrix(m), opacity: 0.35 });
    g.append(s("image", { width: sw, height: sh, preserveAspectRatio: "none", href: this.previewUrl(it, asset) }));
    this.ghostLayer.append(g);
  },
  drawCropHandles() {
    const it = store.item(this.cropping);
    if (!it) return;
    const { m, sw, sh } = this.fullFrame(it);
    this.overlay.append(this.outline([[0, 0], [sw, 0], [sw, sh], [0, sh]].map(([x, y]) => apply(m, x, y)), "crop-full"));
    this.overlay.append(this.outline(itemCorners(it), "sel-outline crop"));
    for (const hd of this.cropHandles(it)) {
      this.overlay.append(s("rect", { class: "handle crop", x: hd.at[0] - HANDLE / 2 - 1, y: hd.at[1] - HANDLE / 2 - 1,
        width: HANDLE + 2, height: HANDLE + 2 }));
    }
  },
  cropHandles(it) {
    const m = frameMatrix(it.frame, it.rot || 0, it.flip_h, it.flip_v);
    const [, , w, h] = it.frame;
    const pts = { nw: [0, 0], n: [w / 2, 0], ne: [w, 0], e: [w, h / 2], se: [w, h], s: [w / 2, h], sw: [0, h], w: [0, h / 2] };
    return Object.entries(pts).map(([dir, [x, y]]) => ({ kind: "crop", dir, at: this.toScreen(...apply(m, x, y)) }));
  },
  cropHandleAt(pt) {
    const it = store.item(this.cropping);
    if (!it) return null;
    return this.cropHandles(it).find((hd) => Math.abs(pt[0] - hd.at[0]) <= HANDLE && Math.abs(pt[1] - hd.at[1]) <= HANDLE) || null;
  },
  startCropHandle(hd, p) {
    const it = store.item(this.cropping);
    store.beginLive();
    this.op = { type: "crop", dir: hd.dir, orig: JSON.parse(JSON.stringify(it)), moved: false, label: "Crop" };
  },
  cropTo(p, e) {
    const op = this.op, o = op.orig, it = store.item(this.cropping);
    const { m, sw, sh, scx, scy } = this.fullFrame(o);
    const [ux, uy] = apply(invert(m), ...p);     // pointer in source points
    let [l, t, r, b] = o.crop;
    const minW = 2 / scx, minH = 2 / scy;
    if (this.cropRatio && op.dir.length === 2 && !e?.shiftKey) {
      // A corner keeping the ratio: the opposite corner stays, and the window follows whichever
      // way the pointer has changed it more (for its size), as far as the picture's edges allow
      const west = op.dir.includes("w"), north = op.dir.includes("n");
      const ax = west ? sw * (1 - r) : sw * l, ay = north ? sh * (1 - b) : sh * t;   // the corner that stays
      const roomW = (west ? ax : sw - ax) * scx, roomH = (north ? ay : sh - ay) * scy;
      const w0 = sw * (1 - l - r) * scx, h0 = sh * (1 - t - b) * scy;
      const wantW = Math.abs(ux - ax) * scx, wantH = Math.abs(uy - ay) * scy;
      let pw = Math.abs(wantW / w0 - 1) >= Math.abs(wantH / h0 - 1) ? wantW : wantH * this.cropRatio;
      pw = Math.max(Math.min(pw, roomW, roomH * this.cropRatio), 2);
      const uw = pw / scx, vh = pw / this.cropRatio / scy;
      if (west) l = (ax - uw) / sw; else r = 1 - (ax + uw) / sw;
      if (north) t = (ay - vh) / sh; else b = 1 - (ay + vh) / sh;
    } else {
      if (op.dir.includes("w")) l = clamp(ux / sw, 0, 1 - r - minW / sw);
      if (op.dir.includes("e")) r = clamp(1 - ux / sw, 0, 1 - l - minW / sw);
      if (op.dir.includes("n")) t = clamp(uy / sh, 0, 1 - b - minH / sh);
      if (op.dir.includes("s")) b = clamp(1 - uy / sh, 0, 1 - t - minH / sh);
    }
    Object.assign(it, this.cropped(o, [l, t, r, b]));
    op.moved = true;
    store.live();
  },
  // A picture cropped to [l, t, r, b] (fractions of the file), keeping its scale and where the
  // picture itself lies on the page: the frame follows the crop window. {crop, frame}
  cropped(o, crop) {
    const { m, sw, sh, scx, scy } = this.fullFrame(o);
    const [l, t, r, b] = crop;
    const [x0, y0] = apply(m, l * sw, t * sh);
    const nw = sw * (1 - l - r) * scx, nh = sh * (1 - t - b) * scy;
    const rm = frameMatrix([0, 0, nw, nh], o.rot || 0, o.flip_h, o.flip_v);
    const [ox, oy] = apply(rm, 0, 0);
    return { crop: [l, t, r, b], frame: [x0 - ox, y0 - oy, nw, nh] };
  },
  startCropMove(it, p) {
    store.beginLive();
    this.op = { type: "cropmove", start: p, orig: JSON.parse(JSON.stringify(it)), moved: false, label: "Move picture in crop" };
  },
  cropMoveTo(p) {
    const op = this.op, o = op.orig, it = store.item(this.cropping);
    const { m, sw, sh } = this.fullFrame(o);
    const inv = invert(m);
    const [ax, ay] = apply(inv, ...op.start), [bx, by] = apply(inv, ...p);
    const dx = (ax - bx) / sw, dy = (ay - by) / sh;   // moving the picture right shows more of its left
    let [l, t, r, b] = o.crop;
    const ddx = clamp(dx, -l, r), ddy = clamp(dy, -t, b);
    it.crop = [l + ddx, t + ddy, r - ddx, b - ddy];
    op.moved = true;
    store.live();
    this.drawGhost();
  },

  // Text editing ------------------------------------------------------------------------

  startEdit(id, isNew = false) {
    // (already typing in it: carry on, with what's typed; typing in another: that goes in first)
    if (this.editing?.id === id) return;
    if (this.editing) this.commitEdit();
    const it = store.item(id);
    if (!it || (it.type !== "shape" && it.type !== "bracket") || it.geom === "region") return;   // an area fill holds no text
    if (it.type === "bracket") {
      // A bracket's label, typed in where it's drawn: its runs with the whole label's look while
      // typing (trimmed back to what differs when typing ends)
      if (!it.text) it.text = { paragraphs: [{ runs: [{ t: it.label || "" }] }] };
      const look = labelLook(it), align = { right: "l", left: "r" }[it.dir] || "ctr";
      for (const p of it.text.paragraphs) {
        p.align = align;
        p.runs = (p.runs?.length ? p.runs : [{ t: "" }]).map((r) => ({ ...look, ...r }));
      }
    }
    if (!it.text) it.text = { paragraphs: [{ align: "ctr", runs: [{ t: "", font: "Helvetica", size: 6, kern: true }] }],
      insets: [7.2, 3.6, 7.2, 3.6], wrap: true, anchor: "ctr", autofit: "none" };
    // (range: the words last highlighted, as positions; mine, top and redo: the undo steps changes
    // from the ribbon made while typing, and where the history stood after them; typed: since then)
    this.editing = { id, isNew, before: JSON.stringify(it.text), range: null, domRange: null, mine: 0,
      top: store.history.length, redo: 0, typed: false };
    const e = this.els.get(id);
    // (a bracket's lines stay in view: only its label goes while it's typed in)
    if (e && (it.type === "bracket" || it.tab)) for (const t of e.g.querySelectorAll("text")) t.style.visibility = "hidden";   // (so does a title tab's box)
    else if (e) e.g.style.visibility = "hidden";
    const ed = this.editor;
    this.fillEditor(it.text);
    ed.hidden = false;
    this.positionEditor();
    // (what's committed when typing ends is compared with this: nothing typed, nothing changed)
    this.editing.parsed = JSON.stringify(this.editorModel());
    ed.focus();
    const range = document.createRange();
    range.selectNodeContents(ed);
    if (!isNew) {
      const sel = window.getSelection();
      sel.removeAllRanges();
      sel.addRange(range);
    }
    this.drawOverlay();
    announce("Editing text. Press Escape when done.");
    document.dispatchEvent(new CustomEvent("fa-editing", { detail: true }));
  },
  // The text in the editor (richtext.js): a line (div) per paragraph, holding its own settings in
  // data-para, and a span per run (data-run: its settings; its style, their look at this zoom)
  fillEditor(text) {
    fillEditor(this.editor, text, this.k);
    if (this.editing) this.editing.k = this.k;
    this.filled();
  },
  // The editor's HTML made again from runs (anything over its words, such as spelling's
  // underlines, is drawn again: spelling.js)
  filled() {
    document.dispatchEvent(new CustomEvent("fa-editor-filled"));
    if (this.editing?.words) this.typedInTab();
  },
  // The editor over the shape, its text where it will be drawn: at the top, in the middle or at
  // the bottom (the text's anchor; textlayout.py, AUTOFIT_EXTRA under it). A box that grows to
  // fit its text grows downwards; otherwise text taller than the shape spills out both ways from
  // the middle (or upwards from the bottom), as it's drawn
  positionEditor() {
    if (!this.editing) return;
    const it = store.item(this.editing.id);
    if (!it) return;
    let [x, y, w, hgt] = it.frame;
    let ins = it.text.insets || [7.2, 3.6, 7.2, 3.6];
    let anchor = it.text.anchor || "t", wrap = it.text.wrap;
    const bracket = it.type === "bracket";
    if (bracket) {
      // Over its label's box, as the engine laid it out (above the bar, below it, or beside it),
      // in its line's colour
      const tb = this.els.get(it.id)?.textBox || [0, 0, w, hgt];
      [x, y, w, hgt] = [x + tb[0], y + tb[1], tb[2], tb[3]];
      ins = [0, 0, 0, 0];
      anchor = { up: "b", down: "t" }[it.dir || "up"] || "ctr";
      wrap = false;
    }
    const k = this.k;
    const [sx, sy] = this.toScreen(x, y);
    const ed = this.editor;
    const sunk = anchor === "ctr" || anchor === "b";
    const fixed = sunk && it.text.autofit !== "shape";
    const off = bracket ? null : this.els.get(it.id)?.textOff;
    ed.style.color = bracket ? bracketStroke(it).color : "";
    Object.assign(ed.style, {
      left: `${sx}px`, top: `${sy}px`, width: `${Math.max(w * k, 20)}px`,
      minHeight: fixed ? "" : `${hgt * k}px`, height: fixed ? `${hgt * k}px` : "",
      padding: `${ins[1] * k}px ${ins[2] * k}px ${(ins[3] + (sunk ? AUTOFIT_EXTRA : 0)) * k}px ${ins[0] * k}px`,
      // (words by their capitals or ink, or shifted, where the engine drew them: textlayout.py)
      transform: `rotate(${it.rot || 0}deg)${off ? ` translate(${off[0] * k}px, ${off[1] * k}px)` : ""}`, transformOrigin: `${(w * k) / 2}px ${(hgt * k) / 2}px`,
      fontSize: `${(it.text.paragraphs[0]?.runs?.[0]?.size || 6) * k}px`,
      whiteSpace: wrap === false ? "pre" : "pre-wrap",
    });
    ed.style.setProperty("--k", k);
    // (the middle or the bottom by the stylesheet, which leaves the editor hidden when it's done
    // with: a display set here would show it again)
    ed.dataset.anchor = anchor;
    // At another zoom: every run's look again (letters the browser styled itself, read at the
    // zoom they were typed at and filled in again as runs)
    const was = this.editing.k;
    if (was && was !== k) {
      if (canonical(ed)) { restyle(ed, k); this.filled(); }
      else {
        const range = this.editorRange();
        fillEditor(ed, { ...it.text, paragraphs: readEditor(ed, it.text, was).paragraphs }, k);
        this.filled();
        this.editing.domRange = null;
        if (range && document.activeElement === ed) this.setEditorRange(range);
      }
    }
    this.editing.k = k;
  },
  // Keys while typing. Bold, italic, underline (⌘B, ⌘I, ⌘U) and raised or lowered text (PowerPoint's
  // ⌘⇧= and ⌘=; they zoom only when not typing) are the ribbon's commands, which change the runs
  // (typingCommand, main.js), never the browser's own
  editorKey(e) {
    const mod = e.metaKey || e.ctrlKey;
    if (e.key === "Escape") { e.preventDefault(); this.commitEdit(); return; }
    // ⌘Z right after a change from the ribbon undoes it, and typing carries on (undoTyping); the
    // ribbon's keys that work while typing (bigger and smaller text) run its commands
    if (mod && !e.altKey && e.key.toLowerCase() === "z" && this.undoTyping(e.shiftKey)) {
      e.preventDefault();
      this.editing.keyUndoAt = performance.now();   // (the Edit menu's Undo, if it comes for this press too, does nothing: main.menuEdit)
      return;
    }
    if (this.typingKey?.(e)) { e.preventDefault(); return; }
    const k = e.key.toLowerCase();
    const command = !mod || e.altKey ? null : !e.shiftKey && FORMAT_KEYS[k] ? FORMAT_KEYS[k]
      : e.key === "+" || (e.key === "=" && e.shiftKey) ? "textSuperscript" : e.key === "=" ? "textSubscript" : null;
    if (command) {
      e.preventDefault();
      e.stopPropagation();
      this.typingCommand?.(command);
      return;
    }
    if (e.key === "Enter" && e.shiftKey) { e.preventDefault(); document.execCommand("insertLineBreak"); }
    keepFieldKeys(e);
  },
  // The browser's own formatting (its Font menu on a right-click, a Format menu): the ribbon's
  // commands for those it has, nothing for the rest (they'd change the HTML, not the runs)
  editorBeforeInput(e) {
    if (!this.editing || !e.inputType?.startsWith("format")) return;
    e.preventDefault();
    const command = { formatBold: "textBold", formatItalic: "textItalic", formatUnderline: "textUnderline",
      formatSuperscript: "textSuperscript", formatSubscript: "textSubscript" }[e.inputType];
    if (command) this.typingCommand?.(command);
  },
  commitEdit() {
    const ed = this.editing;
    if (!ed) return;
    try {
      const it = store.item(ed.id);
      // (read while it's still shown, at the zoom it was filled at)
      const paragraphs = it ? this.editorModel() : null;
      this.untypeTab(ed);
      this.editing = null;
      this.editor.hidden = true;
      const e = this.els.get(ed.id);
      if (e) e.g.style.visibility = "";
      if (e) for (const t of e.g.querySelectorAll("text")) t.style.visibility = "";
      if (!it) return;
      if (it.type === "bracket") {
        // Its label: what was typed, the runs keeping only what differs from the whole label, the
        // bar staying put (an empty label leaves the bracket without one)
        const typed = JSON.stringify(paragraphs) !== ed.parsed;
        const put = (o) => keepBracketBar(o, (b) => {
          b.text = { paragraphs: typed ? paragraphs : b.text.paragraphs };
          trimRuns(b);
          if (!plainOf(b).trim()) setPlainLabel(b, "");
          else b.label = plainOf(b);
        });
        if (typed) store.update("Edit label", (doc) => put(findDeep(doc.pages[store.pageIndex].items, ed.id)));
        else store.silent((doc) => { const o = findDeep(doc.pages[store.pageIndex].items, ed.id); if (o) put(o); });
        this.stage.focus({ preventScroll: true });
        this.drawOverlay();
        return;
      }
      const empty = paragraphs.every((p) => p.runs.every((r) => !r.t.trim()));
      if (empty && it.tab) { this.onEmptyTab?.(ed.id, ed.isNew); return; }   // (a title tab with no words goes)
      if (empty && it.textbox) {
        const inLeader = store.scopeItems().find((g) => { const l = isLeader(g) || isBracket(g) ? partOf(g, "label") : null; return l && idsWithin([l]).has(ed.id); });   // (its line stays, to a place)
        store.update(ed.isNew ? "Add text" : "Delete text", (doc) => {
          if (inLeader) { const g = store.item(inLeader.id); g.items = g.items.filter((x) => x.part !== "label"); return; }   // (with its box, if it has one)
          const items = store.container(doc);
          items.splice(items.findIndex((i) => i.id === ed.id), 1);
        }, { select: inLeader ? [inLeader.id] : [] });
        if (isBracket(inLeader)) announce("No label. Tick Label in the Callout panel for one");
        else if (inLeader) announce("A line with no label. Drag its end onto one, or add one in the Callout panel");
        return;
      }
      const after = { ...it.text, paragraphs };
      // (nothing typed since the text was put in the editor: the document already has it)
      if (JSON.stringify(paragraphs) !== ed.parsed && JSON.stringify(after) !== ed.before) {
        store.update("Edit text", (doc) => { findDeep(doc.pages[store.pageIndex].items, ed.id).text = after; });
      } else this.render({});
      this.stage.focus({ preventScroll: true });
      this.drawOverlay();
    } finally {
      this.editing = null;
      document.dispatchEvent(new CustomEvent("fa-editing", { detail: false }));
    }
  },

  // Changes from the ribbon while typing (textribbon.js) ---------------------------------

  // The text as typed so far, as paragraphs of runs (as shown: richtext.js)
  editorModel() {
    return this.readTyped()?.paragraphs || [];
  },
  readTyped() {
    const ed = this.editing, it = ed && store.item(ed.id);
    return it ? readEditor(this.editor, it.text, ed.k || this.k) : null;
  },
  // The words highlighted in the text being typed, as positions [paragraph, character]: as they
  // are, or as they were when the text last had the focus (a field in the ribbon has it, say)
  editorRange() {
    const ed = this.editing, it = ed && store.item(ed.id);
    if (!it) return null;
    const sel = window.getSelection();
    if (sel.rangeCount && this.editor.contains(sel.anchorNode) && this.editor.contains(sel.focusNode)) {
      const read = this.readTyped();
      ed.range = ordered({ start: toPosition(read, this.editor, sel.anchorNode, sel.anchorOffset),
        end: toPosition(read, this.editor, sel.focusNode, sel.focusOffset) });
      ed.domRange = sel.getRangeAt(0).cloneRange();
    }
    return ed.range;
  },
  setEditorRange(range) {
    const ed = this.editing, it = ed && store.item(ed.id);
    if (!it || !range) return;
    const read = this.readTyped(), last = read.paragraphs.length - 1;
    const fit = ([p, c]) => {
      const q = Math.min(Math.max(p, 0), last);
      return [q, Math.min(Math.max(c, 0), paraLength(read.paragraphs[q]))];
    };
    const r = { start: fit(range.start), end: fit(range.end) };
    const a = toPoint(read, r.start), b = toPoint(read, r.end);
    const sel = window.getSelection();
    sel.setBaseAndExtent(a[0], a[1], b[0], b[1]);
    ed.range = r;
    ed.domRange = sel.rangeCount ? sel.getRangeAt(0).cloneRange() : null;
  },
  // The text's selection back, after a field or menu in the ribbon had the focus
  restoreSelection() {
    const ed = this.editing;
    if (!ed) return;
    this.editor.focus({ preventScroll: true });
    const sel = window.getSelection(), d = ed.domRange;
    if (d && this.editor.contains(d.startContainer) && this.editor.contains(d.endContainer)) {
      sel.removeAllRanges();
      sel.addRange(d);
    } else if (ed.range) this.setEditorRange(ed.range);
  },
  // The look of the text at the caret, which typing there takes: the letters' before it, as the
  // browser types (or a look waiting to be typed: pendingStyle), as shown
  caretStyle() {
    const ed = this.editing, it = ed && store.item(ed.id);
    if (!it) return { font: "Helvetica", size: 6 };
    const sel = window.getSelection();
    const live = sel.rangeCount && this.editor.contains(sel.getRangeAt(0).startContainer) ? sel.getRangeAt(0) : null;
    const r = live || ed.domRange;
    const el = r && this.editor.contains(r.startContainer) ? caretElement(this.editor, r) : this.editor;
    return lookAt(this.editor, el, it.text, ed.k || this.k);
  },
  // A change to the look with only the caret: it applies to what's typed next, from a marker at
  // the caret, a zero-width space in a span of the new look that typing goes into (between the
  // runs, richtext.placeMarker; the space is taken out when the text is read back)
  pendingStyle(fn) {
    const ed = this.editing;
    if (!ed) return;
    this.restoreSelection();
    const sel = window.getSelection();
    if (!sel.rangeCount) return;
    const run = this.caretStyle();
    fn(run);
    const marker = placeMarker(this.editor, sel.getRangeAt(0), run, ed.k || this.k);
    sel.collapse(marker.firstChild, marker.firstChild.textContent.length);
    ed.domRange = sel.getRangeAt(0).cloneRange();
    this.editorRange();
    document.dispatchEvent(new Event("selectionchange"));   // (the ribbon shows the look waiting)
  },
  // A change to the text being typed: what's been typed goes into the document as one undo step
  // and the change as another (edit(text) changes the text in place, returning the range to
  // highlight afterwards, else keep). Typing then carries on, and ⌘Z before any more typing undoes
  // the change
  retype(label, edit, keep) {
    const ed = this.editing, it = ed && store.item(ed.id);
    if (!it) return;
    let after = keep || ed.range;
    const typed = this.editorModel();
    const save = (lbl, fn) => {
      store.update(lbl, (doc) => { const o = findDeep(doc.pages[store.pageIndex].items, ed.id); if (o) fn(o); });
      ed.mine++;
    };
    if (JSON.stringify(typed) !== ed.parsed) {
      save("Edit text", (o) => { o.text = { ...o.text, paragraphs: typed }; });
      ed.isNew = false;
    }
    save(label, (o) => { const r = edit(o.text); if (r) after = r; });
    ed.top = store.history.length;
    ed.redo = 0;
    this.refill(after);
  },
  // The editor filled again from the box's text, with these words highlighted
  refill(range) {
    const ed = this.editing, it = ed && store.item(ed.id);
    if (!it) return;
    this.fillEditor(it.text);
    ed.before = JSON.stringify(it.text);
    ed.parsed = JSON.stringify(this.editorModel());
    ed.typed = false;
    ed.domRange = null;
    this.positionEditor();
    this.editor.focus({ preventScroll: true });
    if (range) this.setEditorRange(range);
  },
  // ⌘Z (⌘⇧Z) right after a change from the ribbon, before more typing: the change comes out of
  // (goes back into) the document, and typing carries on. Only this typing's own steps, and only
  // while nothing else has changed the document since
  undoTyping(redo) {
    const ed = this.editing;
    if (!ed || ed.typed || store.history.length !== ed.top) return false;
    if (redo ? !(ed.redo > 0 && store.future.length) : !(ed.mine > 0)) return false;
    const range = ed.range, label = redo ? store.redo() : store.undo();
    if (redo) { ed.mine++; ed.redo--; } else { ed.mine--; ed.redo++; }
    ed.top = store.history.length;
    this.refill(range);
    announce(`${redo ? "Redid" : "Undid"} ${label}`);
    return true;
  },
  // Copying words while typing: as runs (mosaic's own kind, for pasting here with their look), as
  // plain text and as HTML with their look for other apps; cutting takes them out as an undo step
  editorCopy(e, cut) {
    const range = this.editing && this.editorRange();
    if (!range || collapsed(range)) return;
    e.preventDefault();
    const paragraphs = sliceText(this.editorModel(), range);
    const plain = paragraphs.map((p) => p.runs.map((r) => r.t).join("")).join("\n");
    const html = paragraphs.map((p) => `<p>${p.runs.map((r) => `<span style="${htmlLook(r)}">${escapeHtml(r.t)}</span>`).join("")}</p>`).join("");
    this.textClip = { plain, paragraphs };
    try {
      e.clipboardData?.setData("text/plain", plain);
      e.clipboardData?.setData("text/html", html);
      e.clipboardData?.setData(TEXT_CLIP, JSON.stringify(paragraphs));
    } catch { /* a clipboard that takes only plain text: the copy kept here (textClip) still pastes with its look */ }
    if (cut) this.retype("Cut", (text) => { const at = removeRange(text.paragraphs, range); return { start: at, end: at }; }, range);
  },
  // Pasting while typing: words copied here keep their look; anything else comes in as plain text
  // in the look of where it goes (the browser's own paste would bring in another page's HTML)
  editorPaste(e) {
    if (!this.editing) return;
    e.preventDefault();
    const dt = e.clipboardData, plain = dt?.getData("text/plain") ?? "";
    let clip = null;
    try { clip = JSON.parse(dt?.getData(TEXT_CLIP) || "null"); } catch { clip = null; }
    if (!Array.isArray(clip)) clip = null;
    if (!clip && this.textClip && (!dt || plain === this.textClip.plain)) clip = this.textClip.paragraphs;
    const model = this.editorModel();
    const range = this.editorRange() || { start: [model.length - 1, paraLength(model[model.length - 1])], end: [model.length - 1, paraLength(model[model.length - 1])] };
    if (!clip) {
      if (!plain) return;
      // (in the look of the first letter it replaces, or the caret's)
      const look = collapsed(range) ? this.caretStyle() : sliceText(model, range)[0]?.runs?.[0] || this.caretStyle();
      clip = plainParagraphs(plain, look);
    }
    this.retype("Paste", (text) => {
      const at = removeRange(text.paragraphs, range), end = insertText(text.paragraphs, at, clip);
      return { start: end, end };
    }, range);
  },
  // A change to text, from the ribbon or the properties panel. target: {typing, id, range, whole}
  // for the box being typed in (the words in range, or with only the caret what's typed next;
  // whole: all its text), or {ids} for the objects selected (all their text). Typing that ended
  // before the change came (a field's change on leaving it) gets it in the document, in its range
  changeText(label, change, target) {
    const ed = this.editing;
    if (target.typing && ed?.id === target.id) {
      const range = target.whole ? null : target.range || ed.range;
      if (change.run && !change.para && !change.body && range && collapsed(range)) return this.pendingStyle(change.run);
      return this.retype(label, (text) => { formatText(text, range, change); }, range);
    }
    const ids = target.typing ? [target.id] : target.ids, range = target.typing && !target.whole ? target.range : null;
    store.update(label, (doc) => {
      for (const id of ids) {
        const it = findDeep(doc.pages[store.pageIndex].items, id);
        if (it?.text) formatText(it.text, range, change);
      }
    });
  },
};

// The keys for bold, italic and underline while typing (⌘ or Ctrl with the letter)
const FORMAT_KEYS = { b: "textBold", i: "textItalic", u: "textUnderline" };
// Words copied while typing, as mosaic's own clipboard kind: paragraphs of runs (JSON)
const TEXT_CLIP = "application/x-mosaic-text";
const escapeHtml = (t) => String(t).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[c]).replace(/\n/g, "<br>");
function htmlLook(r) {
  const size = (r.size ?? 6) * (r.baseline ? 2 / 3 : 1);
  return [`font-family: '${String(r.font || "Helvetica").replace(/['"\\]/g, "")}'`, `font-size: ${size}pt`, r.bold ? "font-weight: bold" : "",
    r.italic ? "font-style: italic" : "", r.underline ? "text-decoration: underline" : "", r.color ? `color: ${r.color}` : "",
    r.baseline ? `vertical-align: ${r.baseline > 0 ? "super" : "sub"}` : ""].filter(Boolean).join("; ");
}

// Helpers -------------------------------------------------------------------------------

// What the view does when its size changes from was to now ([width, height] px): null (no real
// change), "fit" (at Fit, with Fit on Window Resize on: fit the page again), or [dx, dy], how far to
// move the page so the point in the middle of the view stays in the middle at the zoom it has
export function resizeStep(was, now, atFit, fitOnResize) {
  const dx = now[0] - was[0], dy = now[1] - was[1];
  if (Math.abs(dx) < 0.5 && Math.abs(dy) < 0.5) return null;
  if (atFit && fitOnResize) return "fit";
  return [dx / 2, dy / 2];
}

// What resizing objects together did, said aloud: "Resized the group to 150% wide and 150% tall;
// text sizes and line widths kept"
export function resizedText(items, sx, sy, looks) {
  const pct = (v) => `${+(v * 100).toFixed(1)}%`;
  const what = items.length > 1 ? `${items.length} objects together` : items[0]?.type === "group" ? "the group" : itemLabel(items[0], store.doc);
  const size = Math.abs(sx - sy) < 1e-9 ? `to ${pct(sx)}` : `to ${pct(sx)} wide and ${pct(sy)} tall`;
  return `Resized ${what} ${size}; text sizes and line widths ${looks ? "scaled with them" : "kept"}`;
}
// What turning them did: "Turned the group 30 degrees", "Turned 3 objects 30 degrees anticlockwise, together"
export function turnedText(items, angle) {
  const what = items.length > 1 ? `${items.length} objects` : items[0]?.type === "group" ? "the group" : itemLabel(items[0], store.doc);
  return `Turned ${what} ${+Math.abs(angle).toFixed(1)} degrees${angle < 0 ? " anticlockwise" : ""}${items.length > 1 ? ", together" : ""}`;
}
function resizeCursor(dir, it) {
  const base = { n: 0, ne: 45, e: 90, se: 135, s: 180, sw: 225, w: 270, nw: 315 }[dir] ?? 0;
  const a = (((base + (it?.rot || 0)) % 180) + 180) % 180;
  return ["ns-resize", "nesw-resize", "ew-resize", "nwse-resize"][Math.round(a / 45) % 4];
}

export function shiftItem(it, orig, dx, dy) {
  if (orig.callout) {   // (it may be drawn with other objects by now: from those it had)
    Object.assign(it, { items: clone(orig.items), callout: clone(orig.callout) });
    carryCallout(it, (f) => shiftItem(f, f, dx, dy), { shift: true });
  }
  if (it.type === "group") {
    if (it.grid?.origin && orig.grid?.origin) it.grid.origin = [orig.grid.origin[0] + dx, orig.grid.origin[1] + dy];
    it.items.forEach((c, i) => shiftItem(c, orig.items[i], dx, dy));
  } else if (it.type === "line") {
    it.points = orig.points.map((p) => [p[0] + dx, p[1] + dy]);
  } else {
    it.frame = [orig.frame[0] + dx, orig.frame[1] + dy, orig.frame[2], orig.frame[3]];
  }
}

// Turn an object by `angle` degrees (clockwise) about (cx, cy): a framed object's middle goes
// round and the object turns with it; a line's points turn; a group's parts each do, and the
// group keeps count of how far it has turned as a whole (rot, shown in its Rotation field). A
// significance bracket stays level or upright (the engine draws it so): a quarter turn moves its
// label to the next side round, any other turn just carries its middle round. An area fill takes
// its shape from its lines, so it's only carried round (its box comes back from the engine), and a
// grid layout starts where its turned parts now start
export function rotateItem(it, angle, cx, cy) {
  const q = ((angle % 360) + 360) % 360, turn = turner(angle, cx, cy);
  if (it.type === "group") {
    if (it.callout) carryCallout(it, (f) => rotateItem(f, angle, cx, cy));
    it.items.forEach((k) => rotateItem(k, angle, cx, cy));
    it.rot = turnedBy(it.rot, angle);
    if (it.grid) regrid(it);
  } else if (it.type === "line") it.points = it.points.map(turn);
  else if (it.type === "bracket") turnBracket(it, q % 90 ? 0 : q / 90, turn);
  else {
    const [x, y, w, h] = it.frame;
    const [mx, my] = turn([x + w / 2, y + h / 2]);
    it.frame = [mx - w / 2, my - h / 2, w, h];
    if (it.geom !== "region") it.rot = turnedBy(it.rot, angle);
  }
}
// Where a point goes, turned by `angle` degrees clockwise about (cx, cy): quarter turns exact, so a
// line turned upright stays exactly upright
function turner(angle, cx, cy) {
  const q = ((angle % 360) + 360) % 360, r = (angle * Math.PI) / 180;
  const [c, s] = { 0: [1, 0], 90: [0, 1], 180: [-1, 0], 270: [0, -1] }[q] || [Math.cos(r), Math.sin(r)];
  return ([x, y]) => [cx + (x - cx) * c - (y - cy) * s, cy + (x - cx) * s + (y - cy) * c];
}
// A grid layout whose parts have all turned or mirrored starts again where they now start
function regrid(g) {
  if (!g.items.length) return;
  g.grid.origin = itemsBBox(g.items).slice(0, 2);
  delete g.grid.seen;
}
// What Rotate moves of the objects selected: not locked ones, area fills (they follow their lines)
// or a zoom inset's lines (its box)
export function turnable(items) { return resizable(items).filter((it) => !it.zoomline); }
// The angle a group's outline, handles and size fields take: how far it has turned as a whole
// (rot), so they stay along its own sides. A grid layout lays its parts out level whatever their
// turn, so its outline stays level too
export function groupTurn(it) { return (it?.type === "group" && !it.grid && it.rot) || 0; }
// The outline of objects along axes turned by `rot` degrees, as a turned object's frame: {frame: [x,
// y, w, h], rot, mid}, null if nothing shows. edges: with lines' half widths, as itemsBBox counts
// them (without: shapeBox). Its middle stays put however far the objects turn round it, so a
// group turned and turned back comes back to exactly where it was
export function turnedFrame(items, rot = 0, edges = true) {
  let b = rot ? null : edges ? itemsBBox(items) : shapeBox(items);
  if (rot) {
    const back = rotate(-rot), ids = idsWithin(items);
    const add = (it) => {
      if (it.hidden) return;
      if (it.type === "group") { const base = tabBase(it); (base ? [base] : it.items).forEach(add); return; }
      const pad = edges && it.type === "line" && it.stroke ? (it.stroke.width || 1) / 2 : 0;
      for (const q of it.geom === "region" ? areaPoints(it, ids) : itemCorners(it)) {
        const [x, y] = apply(back, ...q), at = [x - pad, y - pad, x + pad, y + pad];
        b = b ? [Math.min(b[0], at[0]), Math.min(b[1], at[1]), Math.max(b[2], at[2]), Math.max(b[3], at[3])] : at;
      }
    };
    items.forEach(add);
  }
  if (!b) return null;
  const w = b[2] - b[0], h = b[3] - b[1], mid = apply(rotate(rot), (b[0] + b[2]) / 2, (b[1] + b[3]) / 2);
  return { frame: rot ? [mid[0] - w / 2, mid[1] - h / 2, w, h] : [b[0], b[1], w, h], rot, mid };
}
// An area fill's own points on the page (its frame is upright, so its corners reach too far once it's
// turned); none when its lines are there too, as they go round it
function areaPoints(it, ids) {
  if ((it.region?.items || []).every((id) => ids.has(id))) return [];
  const out = [];
  for (const sub of canvas.els.get(it.id)?.regionPath?.subpaths || []) {
    for (const [, ...v] of sub.cmds || []) for (let k = 0; k + 1 < v.length; k += 2) out.push([v[k] + it.frame[0], v[k + 1] + it.frame[1]]);
  }
  return out.length ? out : itemCorners(it);
}
// The point objects turn round: the middle of their outline as a whole, a group's own (turnedFrame)
export function turnMiddle(items) {
  return turnedFrame(items, items.length === 1 ? groupTurn(items[0]) : 0)?.mid || null;
}
// Whether an object has a pivot to drag and keep: a group whose outline turns with it (not a grid's)
export function pivotable(it) { return it?.type === "group" && !it.grid && !tabBase(it); }   // (a frame with title tabs turns as a frame does)
// A group's own pivot on the page, or null when it's the middle of its outline: `pivot` is fractions
// of its outline along its own sides (turnedFrame), so it holds however the group is turned
export function pivotPoint(it) {
  const t = pivotable(it) && it.pivot && turnedFrame([it], groupTurn(it));
  if (!t) return null;
  const [dx, dy] = apply(rotate(t.rot), (it.pivot[0] - 0.5) * t.frame[2], (it.pivot[1] - 0.5) * t.frame[3]);
  return [t.mid[0] + dx, t.mid[1] + dy];
}
function setGroupPivot(it, at) {
  const t = turnedFrame([it], groupTurn(it));
  if (!t) return;
  const [dx, dy] = apply(rotate(-t.rot), at[0] - t.mid[0], at[1] - t.mid[1]);
  const part = (d, size) => (size > 1e-6 ? Math.round((0.5 + d / size) * 1e9) / 1e9 : 0.5), pivot = [part(dx, t.frame[2]), part(dy, t.frame[3])];
  if (pivot.every((v) => Math.abs(v - 0.5) < 1e-6)) delete it.pivot; else it.pivot = pivot;
}
const looseKey = (items) => items.map((it) => it.id).sort().join(" ");
// Where a pivot pulls to: an outline's corners, side middles and middle
function pivotSpots({ frame: [, , w, h], rot, mid }) {
  const across = ["left", "", "right"], down = ["top", "", "bottom"], out = [];
  for (const [i, x] of across.entries()) for (const [j, y] of down.entries()) {
    const [dx, dy] = apply(rotate(rot), ((i - 1) * w) / 2, ((j - 1) * h) / 2);
    out.push({ name: x && y ? `${y} ${x} corner` : x || y ? `middle of the ${x || y} side` : "middle", at: [mid[0] + dx, mid[1] + dy] });
  }
  return out;
}
// Area fills whose lines and shapes are all among `moved` (ids)
function followingFills(page, moved) {
  return allRegions(page).filter((it) => it.region?.items?.length && it.region.items.every((id) => moved.has(id)));
}
// A bracket turned `quarters` quarter turns clockwise (turn: where a point goes). Its frame turns
// about its middle; across to upright, the ticks keep their length (tick); upright to across, the
// frame is as tall as the label's room and the ticks, from where the ticks end (resolve._bracket)
const NEXT_SIDE = { up: "right", right: "down", down: "left", left: "up" };
function turnBracket(it, quarters, turn) {
  const [x, y, w, h] = it.frame, [mx, my] = turn([x + w / 2, y + h / 2]), wasAcross = across(it);
  const [nw, nh] = quarters % 2 ? [h, w] : [w, h];
  it.frame = [mx - nw / 2, my - nh / 2, nw, nh];
  for (let i = 0; i < quarters; i++) it.dir = NEXT_SIDE[it.dir || "up"];
  if (quarters % 2 === 0) return;
  if (wasAcross) { it.tick = Math.max(h - labelRoom(it), 0); return; }
  const tall = labelRoom(it) + Math.min(it.tick ?? 4, w);
  it.frame = [it.frame[0], it.dir === "down" ? it.frame[1] : it.frame[1] + nh - tall, nw, tall];
}
// Mirror an object across the upright line x = at (axis 0: left to right) or the level line
// y = at (axis 1: top to bottom), as it looks on the page. A line's points mirror; a framed
// object's middle mirrors and it flips, its turn reversed (flips come before the turn,
// frameMatrix); a group's parts each do, its count of turn reverses and its pivot mirrors. Text boxes keep reading
// the right way: they move, and a slanted one takes the mirrored slant, but they don't flip. A
// significance bracket's label changes side (it stays level or upright), and a grid layout keeps
// its order, each part mirrored in its cell
export function flipItem(it, axis, at) {
  if (it.type === "group") {
    if (it.callout) carryCallout(it, (f) => flipItem(f, axis, at), { mirror: axis });
    if (it.tabs) mirrorTabs(it, axis);
    it.items.forEach((k) => flipItem(k, axis, at));
    if (it.rot) it.rot = turnedBy(-it.rot, 0);
    if (it.pivot) it.pivot = it.pivot.map((v, i) => (i === axis ? 1 - v : v));   // (it mirrors with what it's on)
    if (it.grid) regrid(it);
    return;
  }
  if (it.type === "line") {
    it.points = it.points.map(([x, y]) => (axis ? [x, 2 * at - y] : [2 * at - x, y]));
    return;
  }
  const [x, y, w, h] = it.frame;
  it.frame = axis ? [x, 2 * at - y - h, w, h] : [2 * at - x - w, y, w, h];
  if (it.geom === "region") return;   // (it follows its lines, which mirror)
  if (it.type === "bracket") {
    const swap = axis ? { up: "down", down: "up" } : { left: "right", right: "left" };
    it.dir = swap[it.dir || "up"] || it.dir || "up";
    return;
  }
  if (!it.textbox) {
    const key = axis ? "flip_v" : "flip_h";
    it[key] = !it[key];
  }
  it.rot = turnedBy(-(it.rot || 0), 0);
}
// An angle turned on by `angle` degrees, from 0 up to 360, to a millionth of a degree (so turns
// that add up to 90 land on 90 exactly)
function turnedBy(rot, angle) {
  const v = ((((rot || 0) + angle) % 360) + 360) % 360;
  const nice = Math.round(v * 1e6) / 1e6;
  return nice >= 360 ? 0 : nice;
}
// A line's angle: the way from its start to its end, in degrees clockwise from pointing right
// (0 to 360), or null when its ends meet
export function lineAngle(it) {
  const a = it.points?.[0], b = it.points?.[it.points.length - 1];
  if (!a || !b || Math.hypot(b[0] - a[0], b[1] - a[1]) < 1e-6) return null;
  return turnedBy((Math.atan2(b[1] - a[1], b[0] - a[0]) * 180) / Math.PI, 0);
}
// The angle the Rotation (or a line's Angle) field shows for an object: a line's way from start
// to end, anything else its rot; null for what doesn't turn (an area fill)
export function angleOf(it) {
  if (it.type === "line") return lineAngle(it);
  if (it.geom === "region") return null;
  return it.rot || 0;
}

// Resize an object by (sx, sy), keeping the point at (fx, fy) of its own box where it is (a
// turned object along its own sides, a turned group too when it stretches; a line or level group
// along the page's)
export function scaleItem(it, sx, sy, [fx, fy]) {
  if (sx !== sy && groupTurn(it)) return scaleTogether([it], sx, sy, [fx, fy], { turned: turnedFrame([it], groupTurn(it), false) });
  if (it.frame && it.type !== "group") {
    const [, , w, h] = it.frame;
    const [px, py] = apply(frameMatrix(it.frame, it.rot || 0, it.flip_h, it.flip_v), fx * w, fy * h);
    const nw = Math.max(w * sx, 0.5), nh = Math.max(h * sy, 0.5);
    const q = apply(frameMatrix([0, 0, nw, nh], it.rot || 0, it.flip_h, it.flip_v), fx * nw, fy * nh);
    it.frame = [px - q[0], py - q[1], nw, nh];
    return;
  }
  const pts = itemCorners(it);
  const x0 = Math.min(...pts.map((p) => p[0])), x1 = Math.max(...pts.map((p) => p[0]));
  const y0 = Math.min(...pts.map((p) => p[1])), y1 = Math.max(...pts.map((p) => p[1]));
  scaleAbout(it, sx, sy, x0 + fx * (x1 - x0), y0 + fy * (y1 - y0));
}
// Scaled by (sx, sy) about the page point (ax, ay), across and down the page. A framed object's
// middle goes with the stretch and it keeps its turn; a turned one's own width and height grow by
// how much the stretch lengthens its own sides (exact for a quarter turn, or the same both ways). A
// grid layout's start and gaps scale too, so it comes out the size dragged
function scaleAbout(it, sx, sy, ax, ay) {
  if (it.type === "group") {
    if (it.callout) carryCallout(it, (f) => scaleAbout(f, sx, sy, ax, ay), { stretch: [sx, sy] });
    it.items.forEach((k) => { if (!k.tab) scaleAbout(k, sx, sy, ax, ay); });   // (a title tab is as big as its words)
    if (it.grid?.origin) it.grid.origin = [ax + (it.grid.origin[0] - ax) * sx, ay + (it.grid.origin[1] - ay) * sy];
    if (it.grid?.gap) it.grid.gap = [it.grid.gap[0] * sx, it.grid.gap[1] * sy];
  } else if (it.type === "line") it.points = it.points.map(([x, y]) => [ax + (x - ax) * sx, ay + (y - ay) * sy]);
  else {
    const [x, y, w, h] = it.frame, r = ((it.rot || 0) * Math.PI) / 180, [c, s] = [Math.cos(r), Math.sin(r)];
    const [cx, cy] = [ax + (x + w / 2 - ax) * sx, ay + (y + h / 2 - ay) * sy];
    const nw = Math.max(w * Math.hypot(sx * c, sy * s), 0.5), nh = Math.max(h * Math.hypot(sx * s, sy * c), 0.5);
    it.frame = [cx - nw / 2, cy - nh / 2, nw, nh];
  }
}
// Objects' outline as placed, without the half line width a line's box adds (itemBBox): what
// resizing together scales, so the side held still stays exactly where it is
export function shapeBox(items) {
  let b = null;
  const add = (it) => {
    if (it.hidden) return;
    if (it.type === "group") { const base = tabBase(it); (base ? [base] : it.items).forEach(add); return; }
    for (const [x, y] of itemCorners(it)) b = b ? [Math.min(b[0], x), Math.min(b[1], y), Math.max(b[2], x), Math.max(b[3], y)] : [x, y, x, y];
  };
  items.forEach(add);
  return b;
}
// What resizing several objects (or a group) together takes: not locked objects, nor area fills
// (they follow their lines)
export function resizable(items) { return items.filter((it) => !it.locked && it.geom !== "region"); }
// Resize objects together as one, by (sx, sy), keeping the point (fx, fy) of their outline as a
// whole where it is (0, 0 its top left; 1, 1 its bottom right). looks: their text sizes and line
// widths too (scaleLooks); without, those stay as they are. turned: a turned group's outline
// (turnedFrame), to resize it along its own sides, as if it were level: turned back about its
// middle, resized and turned again
export function scaleTogether(items, sx, sy, [fx, fy], { looks = false, turned = turnedFrame(items, 0, false) } = {}) {
  if (!turned) return;
  const { frame: [x, y, w, h], rot, mid } = turned;
  for (const it of items) {
    if (rot) rotateItem(it, -rot, ...mid);
    scaleAbout(it, sx, sy, x + fx * w, y + fy * h);
    if (rot) rotateItem(it, rot, ...mid);
    if (looks) scaleLooks(it, Math.sqrt(Math.abs(sx * sy)));
  }
}
// The factor that makes objects `want` wide (axis 0) or tall (1) on the page, keeping their
// proportions: line widths stay unless looks, so their half widths at the edges don't grow with
// the rest. Null when they have no width (or height) to scale, or `want` is less than those edges.
// rot: along a turned group's own sides (groupTurn)
export function sizeFactor(items, axis, want, looks = false, rot = 0) {
  const v = turnedFrame(items, rot), g = turnedFrame(items, rot, false);
  if (!v || !g) return null;
  const have = v.frame[axis + 2], geo = g.frame[axis + 2];
  const k = looks ? (have > 1e-9 ? want / have : null) : (geo > 1e-9 ? (want - (have - geo)) / geo : null);
  return k > 0 ? k : null;
}
// Text sizes and line widths (lines', outlines', picture borders', brackets' and scale bars'),
// with what goes with them (text boxes' margins and paragraph spacing, brackets' ticks and gaps,
// scale bars' thickness and gaps), scaled by k: a group or several objects resized with Scale
// text and lines on. (Symbols draw theirs scaled to their frame anyway: symbols.scaleContent.)
// Each to a millionth of a point, so 0.125 pt doubled is 0.25 pt exactly, not 0.25000000000000006
// (a drag's factor carries the pointer's rounding: 2.0000000000000004 in Windows' Chrome)
export function scaleLooks(it, k) {
  const by = (v) => Math.round(v * k * 1e6) / 1e6;
  if (it.type === "group") {
    it.items.forEach((c) => scaleLooks(c, k));
    if (it.fuse_round) it.fuse_round = by(it.fuse_round);   // (the corners of its fused outline)
    for (const key of ["gap", "legs"]) if (it.callout?.from[key]) it.callout.from[key] = by(it.callout.from[key]);
    if (it.callout?.to.gap) it.callout.to.gap = by(it.callout.to.gap);
    if (it.callout?.lines.stub) it.callout.lines.stub = by(it.callout.lines.stub);
    for (const key of ["depth", "gap", "curve"]) if (it.callout?.bracket?.[key]) it.callout.bracket[key] = by(it.callout.bracket[key]);
    if (it.callout?.label?.off) it.callout.label.off = it.callout.label.off.map(by);
    if (it.tabs) scaleRows(it.tabs, by);
    return;
  }
  if (it.tab) { scaleTab(it.tab, by); it.frame = [it.frame[0], it.frame[1], it.frame[2] * k, it.frame[3] * k]; }
  const times = (o, key) => { if (o && typeof o[key] === "number") o[key] = by(o[key]); };
  times(it, "round_joins");
  for (const part of ["stroke", "outline", "border"]) if (it[part]?.width) it[part] = { ...it[part], width: by(it[part].width) };
  if (it.text) {
    for (const p of it.text.paragraphs || []) {
      for (const key of ["end_size", "space_before", "space_after"]) times(p, key);
      if (p.line_spacing?.pts) p.line_spacing = { ...p.line_spacing, pts: by(p.line_spacing.pts) };
      for (const r of p.runs || []) times(r, "size");
    }
    if (it.text.insets) it.text.insets = it.text.insets.map(by);
    if (it.text.shift) it.text.shift = it.text.shift.map(by);
  }
  if (it.type === "bracket") for (const key of ["size", "line_width", "tick", "gap"]) times(it, key);
  if (it.type === "scalebar") for (const key of ["size", "thickness", "gap"]) times(it, key);
}

export function reid(it, ids = null) {
  const old = it.id;
  it.id = uid("it");
  if (ids) ids.set(old, it.id);
  if (it.type === "group") it.items.forEach((c) => reid(c, ids));
  return it;
}
// A link to an object that was copied too (ids: old id to new); and to the object it's on in a fused
// group, or was (linkNow), if that was copied
export function copyLink(link, ids) {
  const out = { ...link, item: ids.get(link.item) };
  if (out.on) out.on = ids.get(out.on) || out.on;
  if (out.was) { if (ids.has(out.was.on)) out.was = { ...out.was, on: ids.get(out.was.on) }; else delete out.was; }
  return out;
}
// Copies of items with new ids; a copied line stays attached only to objects copied with it
export function copyItems(items) {
  const ids = new Map();
  // Area fills' paths as last drawn, by their old ids: one copied without its lines becomes an
  // ordinary shape of its area as it is
  const paths = new Map();
  for (const it of allRegions(items)) paths.set(it.id, canvas.els.get(it.id)?.regionPath);
  const copies = items.map((it) => reid(JSON.parse(JSON.stringify(it)), ids));
  upgradeItems(copies);   // (brackets pasted from a figure made before they had a line of their own)
  for (const line of allLines(copies)) {
    for (const key of ["start_link", "end_link"]) {
      if (!line[key]) continue;
      if (ids.has(line[key].item)) line[key] = copyLink(line[key], ids);
      else delete line[key];
    }
  }
  // A scale bar copied with its picture belongs to the copy, and so do zoom boxes, insets, their
  // lines and panel labels
  const remap = (o, key) => { if (o && ids.has(o[key])) o[key] = ids.get(o[key]); };
  const walk = (its) => its.forEach((it) => {
    if (it.type === "group") walk(it.items);
    for (const key of ["fuse_line", "fuse_fill"]) remap(it, key);   // (whose look its fused outline has)
    if (it.fuse_hide) it.fuse_hide = it.fuse_hide.map((e) => e.map((v) => (typeof v === "string" ? ids.get(v) || v : v)));   // (what's left out of it)
    if (it.type === "scalebar") remap(it, "picture");
    remap(it.zoom, "picture");
    remap(it.inset, "box");
    remap(it.zoomline, "box");
    remap(it.zoomline, "inset");
    remap(it.attach, "to");   // a label copied with its panel goes with the copy
    remap(it, "callout_of");   // a callout goes from the copy of what it starts from to those of its panels
    for (const end of it.callout ? [it.callout.from, it.callout.to] : []) end.on = end.on.map((id) => ids.get(id) || id);
    remapTabs(it, ids);
  });
  walk(copies);
  remapCopies(copies, ids, store.doc);   // text lifted out of plots (liftedtext.js)
  noteFollowers(copies);   // (copies of boxes from a figure saved before their own frames were kept)
  const oldId = new Map([...ids].map(([o, n]) => [n, o]));
  for (const it of allRegions(copies)) {
    const lines = (it.region.items || []).map((id) => ids.get(id));
    if (lines.every(Boolean)) it.region = { ...it.region, items: lines };
    else detachRegion(it, paths.get(oldId.get(it.id)));
  }
  return copies;
}
// A figure (or a list of objects) coming in: what zoom boxes and lifted texts follow their
// pictures by, noted where it's missing (figures saved before 2026-12-14 have no own frame), moving
// nothing, so the first change after opening one doesn't take a box moved with its picture twice
// as far. On opening (store.afterLoad), a figure put back or combined, pages added, and copies
export function noteFollowers(what) {
  const lists = Array.isArray(what) ? [what] : [...(what?.pages || []).map((p) => p.items), ...(what?.symbols || []).map((s) => s.items)];
  for (const items of lists) {
    if (!items) continue;
    noteZooms(items);
    noteLifted(items);
  }
  return what;
}
export function allRegions(items, out = []) {
  for (const it of items) {
    if (it.type === "group") allRegions(it.items, out);
    else if (it.geom === "region") out.push(it);
  }
  return out;
}
// An area fill as an ordinary freeform shape of its area as last drawn, no longer following its
// lines (stays an area fill if it hasn't been drawn yet)
export function detachRegion(it, path) {
  if (!path) return false;
  it.geom = "custom";
  it.path = JSON.parse(JSON.stringify(path));
  it.fill = { ...(it.fill || { color: "#d9d9d9", opacity: 1 }), even_odd: true };
  delete it.region;
  return true;
}
// The ids of objects and everything inside the groups among them
export function idsWithin(items, out = new Set()) {
  for (const it of items) { out.add(it.id); if (it.type === "group") idsWithin(it.items, out); }
  return out;
}
// The items a move takes along: an area fill's lines and shapes go with it, as it follows them.
// Those already moving inside a group aren't added again (moved once with the group and once on
// their own, an area fill grouped with its lines went twice as far as the rest: 2026-12-14)
export function withRegionLines(items) {
  const out = [...items], ids = idsWithin(items);
  for (const it of allRegions(items)) {
    for (const id of it.region.items || []) {
      const b = !ids.has(id) && findDeep(store.items(), id);
      if (b && !b.locked) { ids.add(id); out.push(b); }
    }
  }
  return out;
}
// Lines being moved on their own let go of objects that aren't moving with them
export function detachMoved(items) {
  const moving = idsWithin(items);
  for (const line of allLines(items)) {
    for (const key of ["start_link", "end_link"]) if (line[key] && !moving.has(line[key].item)) delete line[key];
  }
}
// The outermost fused group an object is drawn in as part of one outline, for a line's end to attach to;
// null if there's none, or the line is in it itself or in its way (hangsOn)
export function fusedRound(items, id, lineId = null) {
  for (const g of items) {
    if (g.type !== "group" || !findDeep(g.items, id)) continue;
    const parts = fusedIn(g);
    if (parts?.some((x) => x.id === id)) return hangsOn(items, g, lineId) ? null : g;
    return fusedRound(g.items, id, lineId);
  }
  return null;
}
// Whether a group's outline depends on a line: it's in the group, or a line in the group is attached to
// it, or to something that is. Its end on that outline would go round in a loop, each moving the other
export function hangsOn(items, g, lineId) {
  if (!lineId) return false;
  const seen = new Set(), look = (it) => {
    if (!it || seen.has(it)) return false;
    seen.add(it);
    if (it.id === lineId) return true;
    if (it.type === "group") return it.items.some(look);
    if (it.geom === "region") return (it.region?.items || []).some((id) => look(findDeep(items, id)));
    return it.type === "line" && [it.start_link, it.end_link].some((k) => k && look(findDeep(items, k.item)));
  };
  return look(g);
}
// A place in the terms of a line or shape in a fused group, so it goes with that: a shape's as fractions
// of its frame (before turning and flipping), a line's as how far along the way from its start to its
// end (a fraction) and how far to its right (points). pointOn: back on the page
function lineWay(it) {
  const a = it.points[0], b = it.points[it.points.length - 1], l = Math.hypot(b[0] - a[0], b[1] - a[1]);
  return l > 1e-6 ? { a, l, u: [(b[0] - a[0]) / l, (b[1] - a[1]) / l] } : { a, l: 1, u: [1, 0] };
}
function placeOn(it, p) {
  if (it.type !== "line") return canvas.linkLocal(it, p);
  const { a, l, u } = lineWay(it), d = [p[0] - a[0], p[1] - a[1]], r = (v) => Math.round(v * 1e6) / 1e6;
  return [r((d[0] * u[0] + d[1] * u[1]) / l), r(d[1] * u[0] - d[0] * u[1])];
}
function pointOn(it, at) {
  const [s, t] = Array.isArray(at) ? at : [0.5, 0];
  if (it.type !== "line") return canvas.linkPage(it, [s, t]);
  const { a, l, u } = lineWay(it);
  return [a[0] + u[0] * s * l - u[1] * t, a[1] + u[1] * s * l + u[0] * t];
}
// An elbow connector's points, a to b in level and upright stretches: leaving a along da and
// reaching b against db (the ways out of the sides they're attached to; null when free, which
// goes the longer way first), the middle stretch at fraction f of the way. Always four points:
// an L-shaped route repeats its corner.
export function elbowRoute(a, b, da, db, f = 0.5) {
  const wide = Math.abs(b[0] - a[0]) >= Math.abs(b[1] - a[1]);
  const startLevel = da ? da[0] !== 0 : db ? db[0] !== 0 : wide, endLevel = db ? db[0] !== 0 : startLevel;
  if (startLevel && endLevel) { const x = a[0] + (b[0] - a[0]) * f; return [a.slice(), [x, a[1]], [x, b[1]], b.slice()]; }
  if (!startLevel && !endLevel) { const y = a[1] + (b[1] - a[1]) * f; return [a.slice(), [a[0], y], [b[0], y], b.slice()]; }
  const c = startLevel ? [b[0], a[1]] : [a[0], b[1]];
  return [a.slice(), c, c.slice(), b.slice()];
}
export function allLines(items, out = []) {
  for (const it of items) {
    if (it.type === "group") allLines(it.items, out);
    else if (it.type === "line") out.push(it);
  }
  return out;
}
// The point a fraction f of the way along a polyline
function pointAlong(pts, f) {
  let total = 0;
  for (let i = 1; i < pts.length; i++) total += Math.hypot(pts[i][0] - pts[i - 1][0], pts[i][1] - pts[i - 1][1]);
  let left = total * f;
  for (let i = 1; i < pts.length; i++) {
    const l = Math.hypot(pts[i][0] - pts[i - 1][0], pts[i][1] - pts[i - 1][1]);
    if (left <= l && l > 0) return [pts[i - 1][0] + (pts[i][0] - pts[i - 1][0]) * (left / l), pts[i - 1][1] + (pts[i][1] - pts[i - 1][1]) * (left / l)];
    left -= l;
  }
  return pts[pts.length - 1].slice();
}
// A frame's (or a group's box's) corners c0-c3 and side middles m0-m3, as for a rectangle
// A dash's start, middle or end ("d12s", "d12m", "d12e": dash 13's), as opposed to a main point
const isDashSite = (key) => /^d\d+[sme]$/.test(key || "");
function boxSites(it) {
  let corners;
  if (it.frame) {
    const m = frameMatrix(it.frame, it.rot || 0, it.flip_h, it.flip_v), [, , w, h] = it.frame;
    corners = [[0, 0], [w, 0], [w, h], [0, h]].map(([x, y]) => apply(m, x, y));
  } else {
    const b = itemBBox(it);
    corners = [[b[0], b[1]], [b[2], b[1]], [b[2], b[3]], [b[0], b[3]]];
  }
  return [...corners.map((at, k) => ({ key: `c${k}`, at })),
    ...corners.map((a, k) => ({ key: `m${k}`, at: [(a[0] + corners[(k + 1) % 4][0]) / 2, (a[1] + corners[(k + 1) % 4][1]) / 2] }))];
}
// "corner 3", "middle of side 1", "dash 12, start"...
export function siteName(key) {
  const m = /^([a-z])(\d*)([sme]?)$/.exec(key || "");
  if (!m) return "a point";
  const n = Number(m[2]) + 1;
  if (m[1] === "c") return `corner ${n}`;
  if (m[1] === "m") return m[2] === "" ? "the middle" : `the middle of side ${n}`;
  if (m[1] === "p") return `point ${n}`;
  if (m[1] === "e") return m[2] === "0" ? "the start" : "the end";
  if (m[1] === "d") return `dash ${n}, ${{ s: "start", m: "middle", e: "end" }[m[3]] || "middle"}`;
  return "a point";
}

export function findDeep(items, id) {
  for (const it of items) {
    if (it.id === id) return it;
    if (it.type === "group") { const f = findDeep(it.items, id); if (f) return f; }
  }
  return null;
}

// A page's guides, made if it has none yet (pages from older files and imports)
export function pageGuides(page) {
  page.guides = { x: [...(page.guides?.x || [])], y: [...(page.guides?.y || [])] };
  return page.guides;
}
// Guides move with the page's objects when the page is fitted to them
export function shiftGuides(page, dx, dy) {
  if (!page.guides) return;
  page.guides = { x: (page.guides.x || []).map((v) => v + dx), y: (page.guides.y || []).map((v) => v + dy) };
}

// Snapping helpers. Axis i is 0 across (x) or 1 down (y); boxes are [x0, y0, x1, y1].
const edges = (r, i) => [r[i], (r[i] + r[i + 2]) / 2, r[i + 2]];
const lines = (targets, i) => (i ? targets.ys : targets.xs);

// The smallest shift (within tol) that puts one of `vals` on a line; failing that, on a grid line
// inside the page (`len` long on this axis). Lines placed on purpose (the page, guides, objects)
// win over the grid, whose lines are everywhere. Null if nothing is that near.
function nearestSnap(vals, list, grid, len, tol) {
  let best = null;
  const near = (d) => { if (Math.abs(d) <= tol && (best === null || Math.abs(d) < Math.abs(best))) best = d; };
  for (const v of vals) for (const t of list) near(t.v - v);
  if (best !== null || !grid) return best;
  for (const v of vals) {
    const c = Math.round(v / grid) * grid;
    if (c >= -1e-9 && c <= len + 1e-9) near(c - v);
  }
  return best;
}

// The lines `vals` now sit on, for drawing: each runs along what it belongs to and lo-hi across
function snapLines(i, vals, targets, lo, hi) {
  const found = new Map();
  const add = (v, span) => {
    const from = span ? Math.min(span[0], lo) : null, to = span ? Math.max(span[1], hi) : null;
    const had = found.get(v.toFixed(6));
    if (!had) found.set(v.toFixed(6), { axis: i, v, from, to });
    else if (had.from !== null && from === null) { had.from = null; had.to = null; }
    else if (had.from !== null) { had.from = Math.min(had.from, from); had.to = Math.max(had.to, to); }
  };
  for (const v of vals) {
    for (const t of lines(targets, i)) if (Math.abs(t.v - v) < 1e-6) add(t.v, t.span);
    if (targets.grid) {
      const c = Math.round(v / targets.grid) * targets.grid;
      if (Math.abs(c - v) < 1e-6 && c >= -1e-9 && c <= targets.size[i] + 1e-9) add(c, [0, targets.size[1 - i]]);
    }
  }
  return [...found.values()];
}

// Equal spacing along axis i among the boxes level with the moving box b: the shift that leaves
// equal gaps on both sides of it, or that repeats a gap already between two neighbouring boxes.
// Returns {d, pairs} (the boxes either side of each equal gap; null is the moving box) or null.
function equalSpacing(b, i, boxes, tol) {
  const a0 = i, a1 = i + 2, c0 = 1 - i, c1 = 3 - i;
  const level = boxes.filter((r) => r[c0] < b[c1] && r[c1] > b[c0]);
  const size = b[a1] - b[a0];
  let before = null, after = null;
  for (const r of level) {
    if (r[a1] <= b[a0] + tol && (!before || r[a1] > before[a1])) before = r;
    if (r[a0] >= b[a1] - tol && (!after || r[a0] < after[a0])) after = r;
  }
  const cands = [];
  if (before && after) {
    const start = (before[a1] + after[a0] - size) / 2;
    if (start >= before[a1]) cands.push({ d: start - b[a0], pairs: [[before, null], [null, after]] });
  }
  for (const p of level) {
    let q = null;
    for (const r of level) if (r[a0] >= p[a1] && (!q || r[a0] < q[a0])) q = r;
    const gap = q ? q[a0] - p[a1] : 0;
    if (gap < 0.01) continue;
    // (the gap from `before` to `after` is the one the moving box sits in, not one to repeat)
    if (before && before !== p) cands.push({ d: before[a1] + gap - b[a0], pairs: [[before, null], [p, q]] });
    if (after && after !== q) cands.push({ d: after[a0] - gap - size - b[a0], pairs: [[null, after], [p, q]] });
  }
  let best = null;
  for (const c of cands) if (Math.abs(c.d) <= tol && (!best || Math.abs(c.d) < Math.abs(best.d))) best = c;
  return best;
}

// Where to draw each equal gap: between the boxes either side, halfway along where they overlap
function gapMarks(i, pairs, fin) {
  const a1 = i + 2, c0 = 1 - i, c1 = 3 - i;
  return pairs.map(([u, v]) => {
    const p = u || fin, q = v || fin;
    const lo = Math.max(p[c0], q[c0]), hi = Math.min(p[c1], q[c1]);
    return { gap: true, axis: i, a: p[a1], b: q[i], at: lo <= hi ? (lo + hi) / 2 : (p[c0] + p[c1]) / 2 };
  });
}

// Raised and lowered text (richtext.js; here for the modules that took them from here)
export { SUBSCRIPT, SUPERSCRIPT };

// The Callout tool and a callout's handles (callouttool.js)
Object.assign(canvas, calloutTool, spanTool, cutTool, fuseCutTool, tabTool);
