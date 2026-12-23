// Toolbar, pages and objects lists, status bar and dialogs.

import { FIT_CHOICES, fitPercent, fitRows, onFitLeast } from "../../labapp/fittext.js";   // (a tab's words smaller in a narrow window, shared by the suite)
import { rpc } from "./api.js";
import { ZOOM_MAX, ZOOM_MIN, canvas, visionMatrix } from "./canvas.js";
import { makeZoomBox } from "../../labapp/zoombox.js";   // (the zoom percentage to type into, shared with prose: labapp's web/zoombox.js)
import { historyAccount, historyPanel, historySettings } from "../../labapp/history.js";   // (History's panel and settings, shared with prose: labapp's web/history.js)
import { combineWindow } from "./combine.js";   // (History's Combine window)
import { openCompare } from "./compare.js";   // (History's Compare window)
import { menuPaths, openCommandSearch } from "../../labapp/cmdsearch.js";   // (command search, shared with prose: labapp's web/cmdsearch.js)
import { themeGallery as sharedThemeGallery } from "../../labapp/themes.js";   // (the theme gallery, shared with prose and archive: labapp's web/themes.js)
import { alignToField, button, colourVisionField, gapField, inspector, refreshGaps, journalGroups, journalOptions, numField, pagePreset, selectField, standardOptions,
  widestOf } from "./inspector.js";
import { findItem, store } from "./store.js";
import { PALETTES, colourHolders } from "./swatches.js";
import { copiesOf } from "./symbols.js";
import { ASPECT_GROUPS, aspectColour, aspectSummary, aspectValue, aspectWords, aspectsOf, describeLook, differs as looksDiffer, isTicked,
  setsAll, styledObjects } from "./objectstyles.js";
import { describeFormat, differs, labelDiffers, paragraphs, labelItems } from "./textstyles.js";
import { contextMenu } from "./contextmenu.js";
import { GLASS_LEVELS, glassLevel } from "./glass.js";
import { listDrag } from "./listdrag.js";
import { updates } from "./updates.js";
import { spelling } from "./spelling.js";
import { intoPlace, locate, moveItems, moveToPage, slotPlaces, treeRows } from "./layers.js";
import { bracePicture, flarePicture, leaderPicture, zoomKindPicture, zoomShapePicture } from "./pictures.js";
import { ZOOM_SHAPES } from "./zoom.js";
import { cropMenu } from "./crop.js";
import { textRibbon } from "./textribbon.js";
import { fontChoices } from "./textformat.js";
import { selectionKey, selectionTab } from "./ribbonfollow.js";
import { describeResult, typeLabels } from "./journalfind.js";
import { UNIT_LABEL, announce, fmt, h, isMac, itemLabel, keepFieldKeys, pathIcon, s, shapeName, toUnit, uid } from "./util.js";

// The zoom box's set zooms (its ▾), up to the 4000% limit
const ZOOM_CHOICES = [0.25, 0.5, 0.75, 1, 1.5, 2, 4, 8, 16, 32, 40];
const PROGRESS_EVERY = 250;        // ms between asking how far a long job has got
const PROGRESS_SHOW_AFTER = 300;   // ms before a bar shows where nothing else says it's working (Check, Refresh)
// About how long a job has left, from how far it's got in how long; nothing until it can tell
function timeLeft(f, ms) {
  if (!(f > 0.05) || ms < 2000 || f >= 1) return "";
  const s = (ms * (1 - f)) / f / 1000;
  if (s < 5) return "a few seconds left";
  if (s < 60) return `about ${Math.round(s / 5) * 5} s left`;
  return `about ${Math.round(s / 60)} min left`;
}
// A command's shortcut, and its second one if it has one: "⌘⇧] or ⌘⇧F"
const allKeys = (c) => [c.keys, c.also].filter(Boolean).join(" or ");
// The pages an Export or Figure report choice means: every page (null), the selected ones, or the one showing
function pagesChosen(value, selected) {
  return value === "all" ? null : value === "selected" ? selected : [store.pageIndex];
}

// The Export window's note where a format draws plots from a different copy than the page shows
// (canvas.previewVariant): R lays out a plot's PDF and SVG copies a little differently
export function shownCopyNotes(opts) {
  const pages = (opts.pages ?? store.doc.pages.map((_, i) => i)).map((i) => store.doc.pages[i]).filter(Boolean);
  const pics = [];
  const walk = (items) => items.forEach((it) => (it.type === "group" ? walk(it.items) : pics.push(it)));
  pages.forEach((p) => walk(p.items));
  const NAMES = { pdf: "PDF", svg: "SVG", png: "PNG", tiff: "TIFF", jpeg: "JPEG", eps: "EPS", pptx: "PowerPoint" };
  const notes = [];
  for (const fmt of opts.formats || []) {
    const names = [...new Set(pics.map((it) => canvas.previewDiffers(it, fmt)).filter(Boolean).map(([a]) => a.name))];
    if (!names.length) continue;
    const [shown, used] = fmt === "svg" || fmt === "pptx" ? ["PDF", "SVG"] : ["SVG", "PDF"];
    notes.push({ level: "info", message: `${NAMES[fmt] || fmt} export draws ${names.length === 1 ? names[0] : `${names.length} plots`} `
      + `from ${names.length === 1 ? "its" : "their"} ${used} cop${names.length === 1 ? "y" : "ies"}; the page shows the ${shown}, `
      + `which R lays out slightly differently (text can be a fraction of a point wider or narrower).` });
  }
  return notes;
}

// Copy's callout where another app gets a plot from a different copy than the page shows: PowerPoint
// and the SVG draw its SVG, the PDF and PNG its PDF, as those exports do (export/selection.py).
// "" when what's pasted is what the page shows. pages: copied pages (a picture, no PowerPoint shapes)
export function copiedCopyNote(items, { pages = false } = {}) {
  const names = { pdf: new Set(), svg: new Set() };   // plots by the copy the page shows
  const walk = (list) => list.forEach((it) => {
    if (it.type === "group") return walk(it.items);
    const d = it.hidden ? null : canvas.previewDiffers(it, "svg") || canvas.previewDiffers(it, "pdf");
    if (d) names[d[1]].add(d[0].name);
  });
  walk(items);
  const say = (who, shown, other) => {
    const n = names[shown].size;
    return n ? `${who} get ${n === 1 ? [...names[shown]][0] : `${n} plots`} from ${n === 1 ? "its" : "their"} ${other} `
      + `cop${n === 1 ? "y" : "ies"}; the page shows the ${shown.toUpperCase()}, which R lays out slightly differently `
      + "(text can be a fraction of a point wider or narrower)." : "";
  };
  return [say(pages ? "Apps that take an SVG" : "PowerPoint, and apps that take an SVG,", "pdf", "SVG"),
    say("Apps that take a PDF or PNG", "svg", "PDF")].filter(Boolean).join(" ");
}

// 24 x 24 stroke icons, drawn for mosaic; a few follow Feather's and Lucide's designs (their
// notices are in THIRD_PARTY_NOTICES.md)
const ICONS = {
  danger: "M12 3l10 18H2zM12 10v5M12 18h.01",
  refresh: "M20 12a8 8 0 11-2.3-5.7M20 4v5h-5",
  select: "M5 3l13 9-6 1.5L9.5 20z", text: "M5 6V4h14v2M12 4v16M9 20h6",
  label: "M4 4h16v16H4zM9 15l3-7 3 7M10 13h4", line: "M5 19L19 5", arrow: "M5 19L18 6M10 6h8v8",
  rect: "M4 6h16v12H4z", roundrect: "M8 5h8a4 4 0 014 4v6a4 4 0 01-4 4H8a4 4 0 01-4-4V9a4 4 0 014-4z",
  ellipse: "M12 5c5 0 9 3.1 9 7s-4 7-9 7-9-3.1-9-7 4-7 9-7z", triangle: "M12 4l9 16H3z",
  arc: "M5 18A10 10 0 0119 8", bracket: "M8 4c3 0 4 1 4 3v10c0 2-1 3-4 3",
  picture: "M4 5h16v14H4zM4 16l5-5 4 4 3-3 4 4M15 9h.01", undo: "M9 7L4 12l5 5M4 12h11a5 5 0 010 10h-2",
  redo: "M15 7l5 5-5 5M20 12H9a5 5 0 000 10h2", new: "M6 3h8l4 4v14H6zM14 3v4h4M12 11v6M9 14h6",
  open: "M3 7h6l2 2h10v10H3z", save: "M5 4h11l3 3v13H5zM8 4v5h7V4M8 20v-6h8v6",
  export: "M12 3v12M7 8l5-5 5 5M5 15v5h14v-5", check: "M4 12l5 5L20 6",
  zoomin: "M10 4a6 6 0 110 12 6 6 0 010-12zM15 15l5 5M10 7v6M7 10h6",
  zoomout: "M10 4a6 6 0 110 12 6 6 0 010-12zM15 15l5 5M7 10h6", fit: "M4 9V4h5M15 4h5v5M20 15v5h-5M9 20H4v-5",
  // (a window with the page fitted inside it, arrows out of its corner: fit again as it grows)
  fitResize: "M3 4h13M3 4v15h18v-8M7 9h7v6H7zM16 8l5-5M17 3h4v4",
  centre: "M8 8h8v8H8zM12 2.5v3.5M12 18v3.5M2.5 12H6M18 12h3.5",
  bucket: "M19 11L11 3L3 11a2 2 0 000 2.8l5.2 5.2a2 2 0 002.8 0zM6 3l4 4M3 13h15M21.5 19.5a1.5 1.5 0 01-3 0c0-1.2 1.5-2 1.5-3.5 0 1.5 1.5 2.3 1.5 3.5z",
  gear: "M12 9a3 3 0 110 6 3 3 0 010-6zM12 2v3M12 19v3M2 12h3M19 12h3M4.9 4.9l2.1 2.1M17 17l2.1 2.1M4.9 19.1L7 17M17 7l2.1-2.1",
  help: "M12 3a9 9 0 110 18 9 9 0 010-18zM9.5 9.5a2.5 2.5 0 015 0c0 2-2.5 2-2.5 4M12 17h.01",
  plus: "M12 5v14M5 12h14", duplicate: "M8 8h11v11H8zM5 5h11v3M5 5v11h3", trash: "M5 7h14M9 7V4h6v3M7 7l1 13h8l1-13",
  again: "M17 2l4 4-4 4M3 11V9a3 3 0 013-3h15M7 22l-4-4 4-4M21 13v2a3 3 0 01-3 3H3",
  sameWidth: "M5 6h14M5 4v4M19 4v4M5 15h14M5 13v4M19 13v4", sameHeight: "M6 5v14M4 5h4M4 19h4M15 5v14M13 5h4M13 19h4",
  scalebar: "M4 16h16v3H4zM7 9h10", measure: "M3 17L17 3l4 4L7 21zM7 13l2 2M10 10l2 2M13 7l2 2",
  callout: "M3 12L11 5M3 12L11 19M11 5h10v14H11z", zoomInset: "M3 4h8v6H3zM13 9h8v11h-8zM11 4l2 5M11 10l2 10", crop: "M7 2v15h15M2 7h15v15",
  sigBracket: "M4 20v-6h16v6M10 9l2-4 2 4M8 7h8", stackBrackets: "M7 20v-3h10v3M4 13v-3h16v3M9 6h6",
  unite: "M4 4h10v6h6v10H10v-6H4z", minusFront: "M4 4h10v6h-4v4H4zM12 12h8v8h-8z",
  intersect: "M4 4h10v10H4zM10 10h10v10H10zM10 10h4v4h-4zM11 12h2M12 11v2", exclude: "M4 4h10v6h-4v4H4zM14 10h6v10H10v-6h4z",
  clip: "M4 4h16v16H4zM12 7a5 5 0 110 10 5 5 0 010-10z", unclip: "M4 4h9M4 4v9M20 20h-9M20 20v-9M14 4h6v6M4 14v6h6",
  swatches: "M4 4h7v7H4zM13 4h7v7h-7zM4 13h7v7H4zM13 13h7v7h-7z",
  textStyles: "M5 5h14M12 5v14M8 19h8M4 12h3M17 12h3",
  objectStyles: "M4 4h9v9H4zM9 15l5-6 6 10H8z",
  fonts: "M4 19l5-14h1l5 14M6 14h7M15 19l3-8h.5l3 8M16 16.5h4",
  brush: "M20 3l-7 7M11 9l4 4M10.5 10.5l3 3-3 3a3 3 0 01-4.2 0l-.3-.3a3 3 0 010-4.2zM6.6 16.6C6 18.6 4.6 20 3 20.5c2 .6 4.4.2 5.8-1.4",
  eye: "M2 12s4-7 10-7 10 7 10 7-4 7-10 7S2 12 2 12zM12 9a3 3 0 110 6 3 3 0 010-6z",
  eyeoff: "M3 3l18 18M10.6 5.1A10 10 0 0112 5c6 0 10 7 10 7a17 17 0 01-3 3.8M6.1 6.1C3.6 7.8 2 12 2 12s4 7 10 7a9.6 9.6 0 004-.9",
  lock: "M6 11h12v9H6zM8 11V8a4 4 0 018 0v3", unlock: "M6 11h12v9H6zM8 11V8a4 4 0 017.5-2",
  group: "M3 3h7v7H3zM14 14h7v7h-7zM7 10v4h7", import: "M12 15V3M7 10l5 5 5-5M5 17v3h14v-3",
  shapes: "M7 3l4.5 8h-9zM17 3.5a3.5 3.5 0 110 7 3.5 3.5 0 010-7zM8.5 13.5h7v7h-7z",
  cut: "M6 4.5a2.5 2.5 0 100 5 2.5 2.5 0 000-5zM6 14.5a2.5 2.5 0 100 5 2.5 2.5 0 000-5zM8.2 8.2L20 19M8.2 15.8L20 5",
  copy: "M9 9h11v11H9zM5 15V4h11", paste: "M9 3h6v3H9zM7 5H5v16h14V5h-2",
  ungroup: "M3 3h7v7H3zM14 14h7v7h-7zM14 6h4M6 14v4",
  front: "M12 21V7M6 12l6-6 6 6M5 3h14", forward: "M12 19V6M7 11l5-5 5 5", backward: "M12 5v13M7 13l5 5 5-5",
  back: "M12 3v14M6 12l6 6 6-6M5 21h14",
  alignLeft: "M4 3v18M7 6h10v4H7zM7 14h6v4H7z", alignCenter: "M12 3v18M6 6h12v4H6zM8 14h8v4H8z",
  alignRight: "M20 3v18M7 6h10v4H7zM11 14h6v4h-6z", alignTop: "M3 4h18M6 7h4v10H6zM14 7h4v6h-4z",
  alignMiddle: "M3 12h18M6 6h4v12H6zM14 8h4v8h-4z", alignBottom: "M3 20h18M6 7h4v10H6zM14 11h4v6h-4z",
  spaceH: "M3 4v16M21 4v16M7.5 8h3v8h-3zM13.5 8h3v8h-3z", spaceV: "M4 3h16M4 21h16M8 7.5h8v3H8zM8 13.5h8v3H8z",
  distLeft: "M4 3v18M11 3v18M18 3v18M4 7h5v4H4zM11 13h4v4h-4zM18 9h3v4h-3z",
  distCenter: "M5 3v18M12 3v18M19 3v18M2.5 7h5v4h-5zM10 13h4v4h-4zM17.5 9h3v4h-3z",
  distRight: "M6 3v18M13 3v18M20 3v18M1 7h5v4H1zM9 13h4v4H9zM17 9h3v4h-3z",
  distTop: "M3 4h18M3 11h18M3 18h18M7 4h4v5H7zM13 11h4v4h-4zM9 18h4v3H9z",
  distMiddle: "M3 5h18M3 12h18M3 19h18M7 2.5h4v5H7zM13 10h4v4h-4zM9 17.5h4v3H9z",
  distBottom: "M3 6h18M3 13h18M3 20h18M7 1h4v5H7zM13 9h4v4h-4zM9 17h4v3H9z",
  actual: "M5 5h14v14H5zM9 9.5l2-1.5v8M14 9.5l2-1.5v8",
  cells: "M4 4h7v6H4zM13 4h7v9h-7zM4 12h7v8H4zM13 15h7v5h-7z",
  pen: "M4 20l2.5-7.5L15 4l5 5-8.5 8.5zM4 20l5-5M15 4l5 5M11.5 9.5a1.5 1.5 0 102.1 2.1 1.5 1.5 0 00-2.1-2.1z",
  freeform: "M3 19L7 8l5 7c1.5 2 3-1 4.5-4S19.5 6 21 5M2 18h2v2H2zM6 7h2v2H6zM11 14h2v2h-2z",
  equation: "M3 13h2l3 6 4-15h9M14 9l6 8M20 9l-6 8",
  report: "M6 3h9l4 4v14H6zM14 3v5h5M9 12h7M9 15.5h7M9 19h4",
  // Spelling: a letter ticked (Check Spelling); lines over a wavy underline (while typing)
  spelling: "M3 17l4-11 4 11M4.5 13h5M13 15l3 3 6-7",
  spellingLive: "M4 6h16M4 10.5h11M3 17c1.5-2.5 3 2.5 4.5 0s3 2.5 4.5 0 3 2.5 4.5 0 3 2.5 4.5 0",
  symbol: "M12 3l2.6 5.3 5.9.9-4.3 4.1 1 5.8L12 16.4 6.8 19.1l1-5.8-4.3-4.1 5.9-.9z",
  symbols: "M8 3l1.8 3.6 4 .6-2.9 2.8.7 4L8 12.1 4.4 14l.7-4L2.2 7.2l4-.6zM17 10l1.4 2.8 3.1.5-2.3 2.2.6 3.1-2.8-1.5-2.8 1.5.6-3.1-2.3-2.2 3.1-.5z",
  ruler: "M3 8h18v8H3zM7 8v3M11 8v4.5M15 8v3M19 8v4.5", grid: "M4 4h16v16H4zM9.33 4v16M14.67 4v16M4 9.33h16M4 14.67h16",
  guides: "M9 8v13M8 15h13M6.5 3h5L9 6zM3 12.5v5l3-2.5z",
  // The page with a picture running past its edge; that part hatched; a page trimmed to its crop marks
  pageEdge: "M3 3h11v18H3zM8 8h13v8H8z", dimOff: "M3 3h11v18H3zM14 8H8v8h6M14 8h7v8h-7M14 12l4-4M14 16l7-7M18 16l3-3",
  preview: "M7 7h10v10H7zM7 2v3M2 7h3M17 2v3M22 7h-3M7 22v-3M2 17h3M17 22v-3M22 17h-3",
  // A plot's SVG copy: a file with its corner turned down and a curve drawn through two points
  plotCopy: "M5 3h10l4 4v14H5zM15 3v4h4M8 17c2-7 5-7 8-2M7 16h2v2H7zM15 14h2v2h-2z",
  magnet: "M5 4h4.5v7.5a2.5 2.5 0 005 0V4H19v7.5a7 7 0 01-14 0zM5 8h4.5M14.5 8H19",
  scaleText: "M3 4h9M7.5 4v10M14 14l6 6M20 15.5V20h-4.5M3 19.5h7",
  closed: "M9 6l6 6-6 6", open: "M6 9l6 6 6-6",
  pagesize: "M5 3h14v18H5zM9 15l6-6M11 9h4v4M9 11v4h4", compare: "M2 6h6v12H2zM9 6h6v12H9zM16 6h6v12h-6z",
  resetAngle: "M3 20h18M3 20L12 4.5M10.8 9.5a13 13 0 015.7 7.6M13.2 15.2l3.4 2.3 1.9-3.6",
  rotateRight: "M4.5 13a7.5 7.5 0 0115 0M16.8 10.5l2.7 2.7 2.7-2.7M6.5 21L12 15.5l5.5 5.5z",
  rotateLeft: "M19.5 13a7.5 7.5 0 00-15 0M7.2 10.5l-2.7 2.7-2.7-2.7M6.5 21L12 15.5l5.5 5.5z",
  flipH: "M12 2.5v19M9.5 5L3 19h6.5zM14.5 5L21 19h-6.5z", flipV: "M2.5 12h19M5 9.5L19 3v6.5zM5 14.5l14 6.5v-6.5z",
};

// Files by name: "a.pdf", "a.pdf and a.png", "a.pdf, a.png and a.tif", "a-1.png, a-2.png and 3 more"
function fileNames(files) {
  const names = files.map((f) => f.split(/[\\/]/).pop());
  if (names.length > 3) return `${names.slice(0, 2).join(", ")} and ${names.length - 2} more`;
  return names.length > 1 ? `${names.slice(0, -1).join(", ")} and ${names[names.length - 1]}` : names[0] || "nothing";
}

// Which text objects (and pages) use each font; text in symbols counts, on no page of its own
function fontUses(doc) {
  const uses = new Map();
  const walk = (items, page) => {
    for (const it of items) {
      if (it.type === "group") walk(it.items, page);
      for (const p of it.text?.paragraphs || []) {
        for (const r of p.runs || []) {
          if (!r.font || !(r.t || "").length) continue;
          if (!uses.has(r.font)) uses.set(r.font, { objects: new Set(), pages: new Set() });
          uses.get(r.font).objects.add(it.id);
          if (page !== null) uses.get(r.font).pages.add(page);
        }
      }
    }
  };
  doc.pages.forEach((pg, i) => walk(pg.items, i));
  for (const sym of doc.symbols || []) walk(sym.items, null);
  return uses;
}

export function icon(name) {
  return pathIcon(ICONS[name] || "");
}

export function sizeText(bytes) {
  return bytes < 1024 * 1024 ? `${Math.max(1, Math.round(bytes / 1024))} KB` : `${(bytes / 1024 / 1024).toFixed(1)} MB`;
}

// Roving focus for toolbars and lists: arrow keys move between items, Tab leaves
function roving(container, selector, vertical = false) {
  container.addEventListener("keydown", (e) => {
    const keys = vertical ? ["ArrowUp", "ArrowDown"] : ["ArrowLeft", "ArrowRight"];
    if (!keys.includes(e.key) && e.key !== "Home" && e.key !== "End") return;
    const items = [...container.querySelectorAll(selector)].filter((el) => !el.disabled && el.offsetParent !== null);
    const i = items.indexOf(document.activeElement);
    if (i < 0) return;
    e.preventDefault();
    let j = i;
    if (e.key === keys[0]) j = Math.max(0, i - 1);
    else if (e.key === keys[1]) j = Math.min(items.length - 1, i + 1);
    else if (e.key === "Home") j = 0;
    else j = items.length - 1;
    items[i].tabIndex = -1;
    items[j].tabIndex = 0;
    items[j].focus();
  });
}

// The item in the next row up or down of a wrapped grid, nearest in x
function verticalNeighbour(items, i, down) {
  if (i < 0) return items[0];
  const r = items[i].getBoundingClientRect(), cx = r.left + r.width / 2;
  const rows = items.map((b, k) => ({ k, q: b.getBoundingClientRect() }))
    .filter(({ q }) => (down ? q.top > r.top + r.height / 2 : q.top < r.top - r.height / 2));
  if (!rows.length) return items[i];
  const top = down ? Math.min(...rows.map(({ q }) => q.top)) : Math.max(...rows.map(({ q }) => q.top));
  const row = rows.filter(({ q }) => Math.abs(q.top - top) < 2);
  row.sort((a, b) => Math.abs(a.q.left + a.q.width / 2 - cx) - Math.abs(b.q.left + b.q.width / 2 - cx));
  return items[row[0].k];
}

// Object styles' pictures (objectstyles.js). A small icon for each group of aspects: line, fill,
// outline, arrowheads
function groupIcon(key) {
  const svg = s("svg", { class: "os-icon", width: 14, height: 14, viewBox: "0 0 14 14", "aria-hidden": "true" });
  const add = (tag, attrs) => svg.append(s(tag, attrs));
  if (key === "stroke") add("line", { x1: 2, y1: 12, x2: 12, y2: 2, stroke: "currentColor", "stroke-width": 2, "stroke-linecap": "round" });
  else if (key === "fill") add("rect", { x: 2.5, y: 2.5, width: 9, height: 9, rx: 1.5, fill: "currentColor" });
  else if (key === "outline") {
    add("rect", { x: 1.5, y: 1.5, width: 11, height: 11, rx: 2.5, fill: "none", stroke: "currentColor", "stroke-width": 1.2 });
    add("rect", { x: 4.5, y: 4.5, width: 5, height: 5, rx: 0.8, fill: "currentColor" });
  } else {
    add("line", { x1: 1.5, y1: 7, x2: 8.5, y2: 7, stroke: "currentColor", "stroke-width": 1.6 });
    add("path", { d: "M7.5 3.2 L12.8 7 L7.5 10.8 Z", fill: "currentColor" });
  }
  return svg;
}
// What a style looks like, in what it sets (what it leaves to each object faint, in the text colour)
function styleSample(st) {
  const on = (k) => isTicked(st, k), faint = "currentColor";
  const svg = s("svg", { class: "style-sample", width: 30, height: 18, viewBox: "0 0 30 18", "aria-hidden": "true" });
  const sk = st.stroke, line = { fill: "none" };
  if (sk || !on("line_color")) {
    Object.assign(line, { stroke: on("line_color") ? sk.color || "#000000" : faint, "stroke-opacity": on("line_color") ? 1 : 0.45,
      "stroke-width": on("line_width") && sk ? Math.min(Math.max(sk.width ?? 1, 0.5), 4) : 1.2 });
    if (on("line_dash") && sk?.dash && sk.dash !== "solid") line["stroke-dasharray"] = "3 2";
  } else line.stroke = "none";
  if ("fill" in st) {
    const f = st.fill, colour = f?.gradient ? f.gradient.stops?.[0]?.color : f?.color;
    svg.append(s("rect", { x: 3, y: 3, width: 24, height: 12, rx: 1, ...line,
      fill: on("fill_color") ? (f ? colour || "#cccccc" : "none") : faint, "fill-opacity": on("fill_color") ? f?.opacity ?? 1 : 0.15 }));
  } else {
    const head = on("arrowheads") && st.arrow_end;
    svg.append(s("line", { x1: 3, y1: 9, x2: head ? 22 : 27, y2: 9, ...line }));
    if (head) svg.append(s("path", { d: "M21 5 L28 9 L21 13 Z", fill: line.stroke === "none" ? faint : line.stroke, "fill-opacity": line["stroke-opacity"] ?? 1 }));
  }
  return svg;
}
// What a style sets, at a glance: a small label for each group it sets anything of ("Line" when all
// of it, "Line: width, dashes" when part), its callout naming what it leaves to each object
function aspectPills(st) {
  const sum = aspectSummary(st), all = setsAll(st);
  const left = aspectsOf(st).filter((a) => !isTicked(st, a.key));
  const leftWords = ASPECT_GROUPS.map((g) => {
    const mine = left.filter((a) => a.group === g);
    if (!mine.length) return null;
    const whole = mine.length === aspectsOf(st).filter((a) => a.group === g).length;
    return g.key === "arrows" ? "arrowheads" : whole ? g.name.toLowerCase() : `${g.name.toLowerCase()} ${mine.map((a) => a.short).join(", ")}`;
  }).filter(Boolean);
  return h("span", { class: "os-pills", "data-tip-name": all ? "Sets everything it has" : `Sets ${aspectWords(st)}`,
    "data-tip-desc": all ? `${aspectWords(st)}`.replace(/^./, (c) => c.toUpperCase()) : `Leaves to each object: ${leftWords.join("; ")}` },
  ...sum.map(({ group, all: whole, shorts }) => h("span", { class: `os-pill${whole ? "" : " partial"}` }, groupIcon(group.key),
    whole || group.key === "arrows" ? group.name : `${group.name}: ${shorts.join(", ")}`)));
}

export const panels = {
  // The ribbon's tab following the selection (followSelection, ribbonfollow.js): what was selected
  // when it last looked, and how many commands run from a ribbon tab are still running (the tab
  // stays while they change the selection)
  followKey: selectionKey([], null), keepTab: 0,

  init(app) {
    this.app = app;
    this.buildRibbon();
    this.buildToolbox();
    this.buildPages();
    this.buildLayers();
    this.buildStatus();
    store.on((what, detail) => {
      if (what === "doc" || what === "selection" || what === "page") refreshGaps(this.app);   // (mid-drag too: the gaps as they are)
      if (what === "doc" && detail?.live) return;   // mid-drag: the lists don't change
      if (["doc", "page", "saved"].includes(what)) { this.renderPages(); this.renderLayers(); this.renderSaveState(); }
      if ((what === "doc" && detail?.reset) || what === "saved") this.app.renderDraft?.();   // (History's draft, in the status bar)
      if (what === "pages") this.renderPages();   // (the pages selected changed)
      if (what === "selection") this.renderLayers();
    });
    canvas.onToolChange = (tool) => this.renderTools(tool);
    document.addEventListener("fa-prefs", () => { this.renderToggles(); this.renderNudge(); refreshGaps(this.app); });
    document.addEventListener("fa-zoom", (e) => {
      this.zoomBoxes = (this.zoomBoxes || []).filter((b) => b.el.isConnected);
      for (const b of this.zoomBoxes) b.show(e.detail);
      this.renderNudge();
    });
    document.addEventListener("fa-cursor", (e) => {
      const u = app.prefs.units || "cm";
      const d = u === "cm" || u === "in" ? 2 : 1;
      this.cursor.textContent = `x ${fmt(toUnit(e.detail[0], u), d)}, y ${fmt(toUnit(e.detail[1], u), d)} ${UNIT_LABEL[u]}`;
    });
  },

  // Toolbar ----------------------------------------------------------------------------

  toolButton(cmd, iconName, { tool = null, primary = false } = {}) {
    const c = this.app.commands[cmd];
    const shortcut = c.keys ? ` (${allKeys(c)})` : "";
    const b = h("button", { type: "button", class: `tool${primary ? " primary" : ""}`, title: `${c.label}${shortcut}`,
      "aria-label": c.label, "aria-keyshortcuts": c.aria || undefined, "data-cmd": cmd, tabindex: -1,
      // (its callout when the pointer rests on it: its name, its shortcut, what it does: labapp's web/tips.js)
      "data-tip-name": c.short || c.label, "data-tip-keys": allKeys(c), "data-tip-desc": c.short && c.short !== c.label ? c.label : "" },
    icon(iconName), h("span", { class: "tool-label" }, c.short || c.label));
    if (tool) { b.dataset.tool = tool; b.setAttribute("aria-pressed", "false"); }
    b.addEventListener("click", () => {
      // (a command run from a ribbon tab keeps that tab, whatever it selects: Unite on Combine
      // leaves one shape selected, which would otherwise show Home)
      if (!b.closest(".ribbon-panels")) return this.app.run(cmd);
      this.keepTab++;
      return Promise.resolve(this.app.run(cmd)).finally(() => { this.keepTab--; });
    });
    return b;
  },
  // Cut and Copy: the callout says when other apps get a plot's other copy than the page shows, of
  // what's selected as the pointer or the focus comes to the button (before the callout opens)
  copyButton(cmd) {
    const b = this.toolButton(cmd, cmd);
    const say = () => {
      b.dataset.tipDesc = this.app.copyNote(store.selected());
      if (b.dataset.tipDesc) b.setAttribute("aria-description", b.dataset.tipDesc); else b.removeAttribute("aria-description");
    };
    b.addEventListener("pointerenter", say);
    b.addEventListener("focus", say);
    return b;
  },
  // A button that switches a setting on and off and shows which (Rulers, Grid, Guides, Snap)
  toggleButton(cmd, iconName, pref, hint = "") {
    const b = this.toolButton(cmd, iconName);
    const c = this.app.commands[cmd];
    b.dataset.pref = pref;
    b.setAttribute("aria-label", c.short);
    b.title = `${c.label}${c.keys ? ` (${c.keys})` : ""}${hint}`;
    b.dataset.tipDesc = `${c.short && c.short !== c.label ? c.label : ""}${hint}`.replace(/^[.;:,]\s*/, "");
    b.setAttribute("aria-pressed", this.app.prefs[pref] ? "true" : "false");
    return b;
  },
  // View > Glass: how much of what's behind the window shows through the ribbon, panels and status bar
  glassField() {
    const f = selectField("Glass", glassLevel(this.app.prefs.glass), GLASS_LEVELS.map(([k, name]) => [k, name]),
      (v) => this.app.savePrefs({ glass: v }));
    const sel = f.querySelector("select");
    sel.title = "Liquid Glass: how much of what's behind the window shows through the ribbon, panels and status bar (the canvas stays solid)";
    document.addEventListener("fa-prefs", (e) => { sel.value = glassLevel(e.detail?.glass); });
    return f;
  },
  renderToggles() {
    for (const b of document.querySelectorAll("[data-pref]")) {
      b.setAttribute(b.getAttribute("role") === "menuitemcheckbox" ? "aria-checked" : "aria-pressed",
        this.app.prefs[b.dataset.pref] ? "true" : "false");
    }
  },

  // Size (Home tab): the page as paper, a slide, a poster or a journal's figure, the sizes the
  // Page panel has, whatever is selected; the page's size now is ticked
  pageSizeButton() {
    const b = this.toolButton("pageSize", "pagesize");
    b.setAttribute("aria-haspopup", "menu");
    b.querySelector(".tool-label").textContent = `${this.app.commands.pageSize.short} ▾`;
    return b;
  },
  pageSizeMenu() {
    if (this.ribbonTab !== "home") this.showTab("home");
    const btn = document.querySelector('#rpanel-home [data-cmd="pageSize"]');
    const info = this.app.info, len = (mm) => inspector.pageLength(mm);
    const { standard, journal, type } = pagePreset(store.page(), info);
    const entries = [];
    (info.standard_sizes || []).forEach((sz, i, all) => {
      if (i && sz.group !== all[i - 1].group) entries.push("-");
      entries.push({ label: `${sz.name} (${len(sz.width_mm)} × ${len(sz.height_mm)})`, checked: standard?.name === sz.name,
        run: () => inspector.setStandardSize(sz.name) });
    });
    // Every journal's figure types in one list, under a heading for each publisher as prose's
    // Journal menu groups them (submenus go one level deep), each journal's together
    // (a journal that takes any size, bioRxiv: first, the page kept at its own size within the text area)
    const journals = journalGroups(info.journals).flatMap((g, i) => [i ? "-" : null, { heading: g.group },
      ...g.journals.flatMap((j) => [
        ...(j.any_width ? [{ label: `${j.name}: any size up to ${len(widestOf(j))} × ${len(j.depth_mm)} (keeps this page's size where it fits)`,
          checked: journal?.name === j.name && !type, run: () => inspector.setJournalSize(j.name) }] : []),
        ...j.types.map((t) => ({
          label: `${j.name}: ${t.name} (${len(t.width_mm)} × ${len(j.depth_mm)})`,
          checked: journal?.name === j.name && type?.name === t.name, run: () => inspector.setJournalSize(j.name, t.name) }))])]);
    entries.push("-", { label: "Journal", items: journals }, "-",
      { label: "Swap width and height", run: () => inspector.swapPage() },
      { label: "Custom size…", run: () => this.customSizeDialog() },
      { label: "Find a Journal…", run: () => this.findJournalDialog() },
      { label: "My Journals…", run: () => this.journalsDialog() });
    const r = btn.getBoundingClientRect();
    contextMenu.show(entries, r.left, r.bottom + 2, btn);
  },
  // The zoom as a percentage (the View tab's and the status bar's): a click selects it to type over,
  // Enter, Tab or a click elsewhere sets the zoom typed (past 5%–4000%: the limit), Escape puts it
  // back; ▾ lists set zooms and Fit. labapp's zoom box, as prose's (asked for on 27 Nov 2026)
  zoomBox() {
    const fit = this.app.commands.zoomFit;
    const box = makeZoomBox(document, {
      zoom: () => canvas.zoom, set: (z) => canvas.setZoom(z), min: ZOOM_MIN, max: ZOOM_MAX,
      entries: [...ZOOM_CHOICES.map((z) => ({ zoom: z })), "-", { label: "Fit page in window", keys: fit.keys, run: () => this.app.run("zoomFit") }],
      format: (z) => `${fmt(z * 100, 0)}%`,
      done: () => canvas.stage.focus({ preventScroll: true }),
      title: "Zoom: click to type a zoom (5% to 4000%); ▾ for set zooms",
    });
    box.el.classList.add("zoom-box");
    box.field.addEventListener("keydown", keepFieldKeys);   // (typing a number never runs a tool's key)
    box.show(canvas.zoom || 1);
    (this.zoomBoxes ||= []).push(box);
    return box.el;
  },
  // Zoom inset (Figure tab): a click drags a rectangle, and ▾ beside it offers every shape
  zoomInsetButton() {
    const more = h("button", { type: "button", class: "tool tool-more", title: "Zoom inset shapes", "aria-label": "Zoom inset shapes",
      "aria-haspopup": "menu", tabindex: -1 }, "▾");
    more.addEventListener("click", () => {
      const r = more.getBoundingClientRect();
      contextMenu.show(ZOOM_SHAPES.map(([cmd, shape, label]) => ({ label, picture: zoomShapePicture(shape), run: () => this.app.run(cmd) })),
        r.left, r.bottom + 2, more, { label: "Zoom inset shapes" });
    });
    return h("div", { class: "tool-split" }, this.toolButton("zoomInset", "zoomInset"), more);
  },
  // Callout (Figure tab): the tool; ▾ beside it offers its other starts, and Make callout from what's selected
  calloutButton() {
    const more = h("button", { type: "button", class: "tool tool-more", title: "More ways to make a callout", "aria-label": "More ways to make a callout",
      "aria-haspopup": "menu", tabindex: -1 }, "▾");
    more.addEventListener("click", () => {
      const r = more.getBoundingClientRect(), sel = store.selected();
      contextMenu.show([{ label: "Flaring lines to a frame", keys: "C", picture: flarePicture(), run: () => this.app.run("toolCallout") }, { label: "Leader line to a label", keys: isMac ? "⇧C" : "Shift+C", picture: leaderPicture(), run: () => this.app.run("toolLeader") },
        { label: "Bracket or brace", picture: bracePicture("brace"), run: () => this.app.run("toolCalloutBracket") }, "-",
        { label: "Zoom box and lines", picture: zoomKindPicture("rect"), run: () => this.app.run("toolCalloutBox") },
        { label: "Zoom rounded box and lines", picture: zoomKindPicture("round"), run: () => this.app.run("toolCalloutRound") },
        { label: "Zoom circle and lines", picture: zoomKindPicture("circle"), run: () => this.app.run("toolCalloutOval") },
        { label: "Zoom ellipse and lines", picture: zoomKindPicture("ellipse"), run: () => this.app.run("toolCalloutEllipse") }, "-",
        { label: "Make callout from the selection", disabled: !sel.length, run: () => this.app.run("makeCallout") }],
      r.left, r.bottom + 2, more, { label: "Callout" });
    });
    return h("div", { class: "tool-split" }, this.toolButton("toolCallout", "callout"), more);
  },
  // Crop (Figure tab): a click crops the selected picture by its edges; ▾ beside it offers an
  // aspect ratio, a shape, the shape drawn over it, or the whole picture again (crop.js)
  cropButton() {
    const more = h("button", { type: "button", class: "tool tool-more", title: "More ways to crop", "aria-label": "More ways to crop",
      "aria-haspopup": "menu", tabindex: -1 }, "▾");
    more.addEventListener("click", () => {
      const r = more.getBoundingClientRect();
      contextMenu.show(cropMenu(() => this.askRatio()), r.left, r.bottom + 2, more, { label: "Crop" });
    });
    return h("div", { class: "tool-split" }, this.toolButton("crop", "crop"), more);
  },
  // A ratio to crop to, typed (Aspect ratio ▸ Custom…): the text, or null if cancelled
  askRatio() {
    return this.promptDialog("Crop to a ratio", "Width to height, such as 7:5 or 1.5", "", "7:5");
  },
  // Custom size… (the Size menu): the page's width and height, as the Page panel has them
  customSizeDialog() {
    const page = store.page(), pu = inspector.pageUnits();
    this.dialog("Page size", h("div", {},
      h("div", { class: "row" },
        numField("Width", page.width, pu, (v) => inspector.setPageWidth(v), { min: 1 }),
        numField("Height", page.height, pu, (v) => inspector.setPageHeight(v), { min: 1 })),
      h("p", { class: "hint" }, `The size of ${page.name}. Objects stay where they are on it.`)));
  },

  // Size > Find a Journal… (journalfind.js): mosaic's journals, your own and the journal library's,
  // by name, ISSN or abbreviation; one from the library is fetched the first time it's chosen. Then
  // its figure types: choosing one sizes the page. Resolves when the page is sized (or cancelled)
  findJournalDialog(query = "") {
    const info = this.app.info;
    const input = h("input", { type: "search", value: query, placeholder: "Journal name, ISSN or abbreviation", autocomplete: "off",
      "aria-label": "Journal name, ISSN or abbreviation", style: { width: "100%" } });
    const note = h("p", { class: "hint journal-find-where" }, "");
    const list = h("ul", { class: "report journal-find-list" });
    const dlg = this.dialog("Find a Journal", h("div", {}, input, note, list));
    let seq = 0;
    const badge = (b) => (b ? h("span", { class: `journal-badge journal-badge-${b.label.toLowerCase().replace(/\W+/g, "-")}`, title: b.title,
      style: { display: "inline-block", fontSize: "10px", lineHeight: "14px", padding: "0 5px", marginLeft: "6px", borderRadius: "7px", color: "#fff", background: b.colour } }, b.label) : "");
    const chooseType = (journal) => {
      note.textContent = `${journal.name}: choose the figure's size.`;
      list.replaceChildren(...typeLabels(journal).map((t) => {
        const b = h("button", { type: "button", class: "btn journal-find-type" }, t.label);
        b.addEventListener("click", () => { inspector.setJournalSize(journal.name, t.type || undefined); dlg.close(); });
        return h("li", {}, b);
      }));
      list.querySelector("button")?.focus();
    };
    const pick = async (r) => {
      let journal = r.listed && info.journals.find((j) => j.name === r.listed);
      if (!journal) {
        note.textContent = `Fetching ${r.name} from the library…`;
        try {
          const got = await rpc("use_library_journal", r.id);
          info.journals.splice(0, info.journals.length, ...got.journals);   // (the same list everything reads)
          if (got.p_styles) info.p_styles = got.p_styles;   // (its P values, for brackets' quick-sets)
          inspector.render();
          journal = got.journal;
        } catch (err) { note.textContent = `${r.name} couldn't be fetched: ${String(err.message || err).replace(/^\w+Error: /, "")}`; return; }
      }
      chooseType(journal);
    };
    const show = async (refresh) => {
      const mine = ++seq;
      let got;
      try { got = await rpc("find_journals", input.value, !!refresh); } catch (err) { note.textContent = String(err.message || err); return; }
      if (mine !== seq) return;
      note.textContent = got.offline ? `The library (${got.where}) can't be reached just now: searching what's known from its last list. A journal not on this computer yet needs a connection the first time.`
        : `Searching mosaic's journals, your own, and the library (${got.where}).`;
      const rows = got.results.filter((r) => r.kind === "journal" || r.where === "library");
      list.replaceChildren(...(rows.length ? rows.map((r) => {
        const [name, b, line] = describeResult(r);
        const use = h("button", { type: "button", class: "btn journal-find-use", "data-id": r.id }, "Use…");
        use.addEventListener("click", () => pick(r));
        return h("li", { class: "journal-find-row" }, h("span", {}, h("b", {}, name), badge(b), h("br"), h("span", { class: "hint" }, line)), " ", use);
      }) : [h("li", { class: "hint" }, input.value.trim() ? `No journal matches “${input.value.trim()}”. Size ▸ My Journals… adds one of your own.` : "")]));
    };
    input.addEventListener("input", () => show(false));
    input.addEventListener("keydown", (e) => { if (e.key === "Enter") { e.preventDefault(); list.querySelector(".journal-find-use")?.click(); } });
    show(true);
    return dlg;
  },

  // Your own journals (Size > My Journals…): a name, the figure widths it takes and the deepest a
  // figure may be, kept on this computer (journals.py) and listed with the others under Size >
  // Journal and in the Page panel. A list first; Add or Edit opens the form.
  async journalsDialog() {
    let mine;
    try { mine = await rpc("user_journals"); } catch (err) { this.reportDialog("Couldn't read your journals", [String(err.message || err)]); return; }
    const info = this.app.info;
    const keep = async (list) => {
      const got = await rpc("user_journals_save", list);
      info.journals.splice(0, info.journals.length, ...got.journals);   // (the same list everything reads)
      inspector.render();
      return got.mine;
    };
    const list = h("ul", { class: "report my-journals" });
    const add = h("button", { type: "button", class: "btn primary" }, "Add a Journal…");
    const dlg = this.dialog("My journals", h("div", {},
      h("p", {}, "Journals of your own, with the figure sizes they take. They're listed with the others under Size ▸ Journal and in the Page panel."),
      list,
      h("p", { class: "hint" }, "Kept on this computer, where prose lists them too. A figure sized by one keeps its size anywhere.")), [add], "Done");
    const draw = () => {
      list.replaceChildren(...(mine.length ? mine.map((j, i) => {
        const edit = h("button", { type: "button", class: "btn" }, "Edit…");
        const del = h("button", { type: "button", class: "btn" }, "Delete");
        const share = h("button", { type: "button", class: "btn", title: "Offer it to the journal library, for others to use" }, "Share…");
        share.addEventListener("click", async () => {
          if (!(await this.confirm(`Share ${j.name}?`, `It goes to the journal library (the one prose uses too), where others can find it: its name and figure sizes, and what prose keeps with it. Check its numbers against the journal's own author instructions first: others will rely on them.`, "Share"))) return;
          try {
            const got = await rpc("user_journal_share", j.name);
            this.reportDialog(got.pull_request ? `${j.name}: shared for review` : `${j.name} is shared`,
              got.pull_request ? [`Shared for review: ${got.pull_request}`, "It joins the library when a maintainer accepts it. Until a maintainer checks it, it's marked Community."]
                : [`It's in ${got.where}.`]);
          } catch (err) { this.reportDialog("Couldn't share it", [plain(err)]); }
        });
        edit.addEventListener("click", async () => { const got = await this.journalForm(j, mine, i, keep); if (got) { mine = got; draw(); } });
        del.addEventListener("click", async () => {
          if (!(await this.confirm("Delete this journal?", `${j.name} goes from your list. Pages already sized by it keep their size.`, "Delete"))) return;
          try { mine = await keep(mine.filter((_, k) => k !== i)); draw(); } catch (err) { this.reportDialog("Couldn't delete it", [plain(err)]); }
        });
        return h("li", { class: "my-journal" },
          h("span", {}, `${j.name}: ${j.types.map((t) => `${t.name} ${t.width_mm} mm`).join(", ")}; up to ${j.depth_mm} mm deep `), edit, " ", share, " ", del);
      }) : [h("li", { class: "hint" }, "None yet.")]));
    };
    const plain = (err) => String(err.message || err).replace(/^ValueError: /, "");
    add.addEventListener("click", async () => { const got = await this.journalForm(null, mine, -1, keep); if (got) { mine = got; draw(); } });
    draw();
    return dlg;
  },

  // The form for one journal of your own; resolves to your journals as kept, or null (cancelled)
  journalForm(journal, mine, index, keep) {
    return new Promise((resolve) => {
      const id = `jf-${Date.now()}`;
      const name = h("input", { type: "text", id: `${id}-name`, value: journal?.name || "", maxlength: 80, style: { width: "100%" } });
      const depth = h("input", { type: "number", id: `${id}-depth`, value: journal?.depth_mm ?? "", min: 1, step: "any", style: { width: "7em" } });
      const note = h("input", { type: "text", id: `${id}-note`, value: journal?.note || "", maxlength: 400, style: { width: "100%" },
        placeholder: "Where the sizes come from (optional)" });
      const rows = h("div", { class: "journal-widths" });
      const addRow = (t) => {
        const n = h("input", { type: "text", value: t?.name || "", maxlength: 60, placeholder: "Single column", "aria-label": "Name of this width" });
        const w = h("input", { type: "number", value: t?.width_mm ?? "", min: 1, step: "any", style: { width: "7em" }, "aria-label": "Width in millimetres" });
        const out = h("button", { type: "button", class: "btn", title: "Take this width out", "aria-label": "Take this width out" }, "×");
        const row = h("div", { class: "row journal-width" }, n, w, h("span", {}, "mm"), out);
        out.addEventListener("click", () => { if (rows.children.length > 1) row.remove(); });
        rows.append(row);
        return n;
      };
      (journal?.types?.length ? journal.types : [{ name: "Single column" }, { name: "Double column" }]).forEach(addRow);
      const more = h("button", { type: "button", class: "btn" }, "Add a Width");
      more.addEventListener("click", () => addRow(null).focus());
      const problem = h("p", { class: "hint", role: "alert" }, "");
      const save = h("button", { type: "button", class: "btn primary" }, "Save");
      let done = false;
      // (the journal file it'll be kept as: a starter from its reference style, with what the
      // guidelines gave; null keeps the file it has)
      let file = null;
      const about = h("p", { class: "hint journal-start" }, "");
      const describe = (j) => {
        const issn = Object.values(j.issn || {}).join(", ");
        about.textContent = [j.references?.csl ? `Reference style: ${j.references.csl}` : "", issn ? `ISSN ${issn}` : "",
          j.publisher ? j.publisher : "", j.guidelines ? `guidelines: ${j.guidelines}` : ""].filter(Boolean).join("; ");
      };
      const fromStyle = h("button", { type: "button", class: "btn" }, "Start from a Journal's Reference Style…");
      fromStyle.addEventListener("click", async () => {
        const got = await this.referenceStyleDialog(name.value);
        if (!got) return;
        file = got;
        name.value = got.name;
        if (!note.value) note.value = `Started from its reference style (${got.references.csl})`;
        describe(got);
      });
      const fromGuide = h("button", { type: "button", class: "btn" }, "Read Figure Sizes from the Author Guidelines…");
      fromGuide.addEventListener("click", async () => {
        const base = file || journal?.journal || { format: 1, id: "journal", name: name.value || "Journal" };
        const got = await this.guidelineSizesDialog(base);
        if (!got) return;
        file = got.journal;
        if (got.types) {
          rows.replaceChildren();
          got.types.forEach(addRow);
        }
        if (got.depth_mm) depth.value = got.depth_mm;
        if (!note.value) note.value = "Sizes from the journal's author guidelines";
      });
      const dlg = this.dialog(journal ? "Edit journal" : "Add a journal", h("div", {},
        h("div", { class: "row journal-start-buttons" }, journal ? null : fromStyle, fromGuide), about,
        h("label", { for: `${id}-name` }, "Journal's name"), name,
        h("p", {}, h("label", {}, "Figure widths")), rows, more,
        h("p", {}, h("label", { for: `${id}-depth` }, "Deepest a figure may be "), depth, " mm"),
        h("label", { for: `${id}-note` }, "Note"), note, problem), [save]);
      save.addEventListener("click", async () => {
        const entry = { name: name.value, depth_mm: depth.value, note: note.value, source: journal?.source,
          types: [...rows.children].map((r) => { const [n, w] = r.querySelectorAll("input"); return { name: n.value, width_mm: w.value }; })
            .filter((t) => t.name.trim() || String(t.width_mm).trim()) };
        // (what else is kept with it goes back as it came: its rules, its id, prose's own part)
        for (const k of ["id", "labels", "text", "lines", "pictures", "export", "manuscript"]) if (journal?.[k]) entry[k] = journal[k];
        if (file) entry.journal = { ...file, name: name.value };   // (its ISSNs, links, reference style and where the sizes came from)
        const next = index >= 0 ? mine.map((j, k) => (k === index ? entry : j)) : [...mine, entry];
        save.disabled = true;
        try {
          const kept = await keep(next);
          done = true;
          dlg.close();
          resolve(kept);
        } catch (err) {
          save.disabled = false;
          problem.textContent = String(err.message || err).replace(/^ValueError: /, "");
        }
      });
      dlg.addEventListener("close", () => { if (!done) resolve(null); });
    });
  },

  // Add a Journal ▸ Start from a Journal's Reference Style…: the reference styles' list (thousands
  // of journals, by name or ISSN, on this computer); resolves to a starter journal file, or null
  referenceStyleDialog(start = "") {
    return new Promise((resolve) => {
      const query = h("input", { type: "search", value: start, placeholder: "Journal name or ISSN", "aria-label": "Journal name or ISSN",
        style: { width: "100%" } });
      const list = h("ul", { class: "report csl-results", role: "listbox", "aria-label": "Journals" });
      let answered = false, n = 0;
      const dlg = this.dialog("Start from a journal's reference style", h("div", {},
        h("p", {}, "Find the journal by its name or ISSN. Its name, ISSN, publisher, reference style and a link to its author guidelines come with it; you add the figure sizes."),
        query, list,
        h("p", { class: "hint" }, "From the Citation Style Language list (the styles behind zotero.org/styles), kept in mosaic: no connection needed.")));
      const find = async () => {
        const mine = ++n;
        const got = query.value.trim() ? await rpc("csl_search", query.value, 20).catch(() => []) : [];
        if (mine !== n) return;   // (a newer search is under way)
        list.replaceChildren(...(got.length ? got.map((e) => {
          const pick = h("button", { type: "button", class: "btn csl-pick", "data-style": e.style }, "Use");
          pick.addEventListener("click", async () => {
            try {
              const j = await rpc("csl_starter", e.style);
              answered = true;
              dlg.close();
              resolve(j);
            } catch (err) { this.reportDialog("That journal couldn't be used", [String(err.message || err)]); }
          });
          return h("li", { class: "csl-result" }, h("span", {}, h("b", {}, e.name), ` ${[e.issn, e.publisher].filter(Boolean).join("; ")} `), pick);
        }) : [h("li", { class: "hint" }, query.value.trim() ? "No journal by that name or ISSN." : "Type a name or an ISSN.")]));
      };
      let timer = null;
      query.addEventListener("input", () => { clearTimeout(timer); timer = setTimeout(find, 150); });
      find();
      dlg.addEventListener("close", () => { if (!answered) resolve(null); });
    });
  },

  // Read Figure Sizes from the Author Guidelines…: the guidelines page (read only now, when asked)
  // or a copy saved from the browser; each size found shown with the sentence it came from, to
  // take or leave. Resolves to {journal, types?, depth_mm?}, or null.
  guidelineSizesDialog(base) {
    return new Promise((resolve) => {
      const where = h("input", { type: "url", value: base.guidelines || "", placeholder: "https://… the journal's author guidelines",
        "aria-label": "Address of the author guidelines", style: { width: "100%" } });
      const read = h("button", { type: "button", class: "btn" }, "Read the Page");
      const saved = h("button", { type: "button", class: "btn" }, "Choose a Saved Page…");
      const status = h("p", { class: "hint", role: "status" }, "");
      const found = h("div", { class: "guideline-sizes" });
      const use = h("button", { type: "button", class: "btn primary", disabled: true }, "Use These");
      let got = null, answered = false;
      const dlg = this.dialog("Figure sizes from the author guidelines", h("div", {},
        h("p", {}, "mosaic reads the journal's author guidelines for its figure widths and the deepest a figure may be, and shows the sentence each comes from. Nothing is sent anywhere; the page is read only when you press Read the Page."),
        where, h("div", { class: "row" }, read, saved), status, found), [use]);
      const mm = (v) => `${Math.round(v * 10) / 10} mm`;
      const show = (res) => {
        got = res;
        found.replaceChildren(...res.proposals.map((p, i) => {
          const box = h("input", { type: "checkbox", checked: true, id: `gs-${i}`, "data-field": p.field });
          const value = p.field === "figures.types" ? p.value.map((t) => `${t.name} ${mm(t.width_mm)}`).join(", ") : mm(p.value);
          return h("div", { class: "guideline-size" }, h("label", { class: "check-line", for: `gs-${i}` }, box, h("span", {}, `${p.label}: ${value}`)),
            h("blockquote", { class: "hint" }, `“${p.evidence}”`));
        }));
        use.disabled = !res.proposals.length;
        status.textContent = res.proposals.length ? "Untick any that's wrong, then Use These." :
          "No figure sizes found there. Journals often give them on a separate page about preparing figures or artwork: try that page's address.";
      };
      const run = async (src) => {
        if (!src) return;
        status.textContent = "Reading…";
        found.replaceChildren();
        use.disabled = true;
        try { show(await rpc("guidelines_figures", src)); } catch (err) { status.textContent = String(err.message || err).replace(/^\w*Error: /, ""); }
      };
      read.addEventListener("click", () => run(where.value.trim()));
      saved.addEventListener("click", async () => run(await rpc("guidelines_choose").catch(() => null)));
      use.addEventListener("click", async () => {
        const keep = got.proposals.filter((p, i) => found.querySelector(`#gs-${i}`)?.checked);
        const journal = await rpc("guidelines_apply", base, keep, got.source);
        const out = { journal };
        for (const p of keep) {
          if (p.field === "figures.types") out.types = p.value;
          if (p.field === "figures.depth_mm") out.depth_mm = p.value;
        }
        answered = true;
        dlg.close();
        resolve(out);
      });
      dlg.addEventListener("close", () => { if (!answered) resolve(null); });
      this.guidelineSizesRun = run;   // (the self-test reads a saved page with it)
    });
  },

  // Ribbon: tabs of labelled groups, like PowerPoint's; Snap, Check, Export, Settings and Help
  // stay in view on the right ------------------------------------------------------------------

  buildRibbon() {
    const root = document.getElementById("ribbon");
    const t = (cmd, ic) => this.toolButton(cmd, ic);
    const group = (label, ...items) => this.ribbonGroup(label, ...items);
    const tabs = [
      ["home", "Home", [
        group("File", t("new", "new"), t("open", "open"), t("save", "save"), t("refreshAll", "refresh")),
        group("Edit", t("undo", "undo"), t("redo", "redo")),
        textRibbon.build(this.app, this),
        group("Clipboard", this.copyButton("cut"), this.copyButton("copy"), t("paste", "paste"), this.painterButton()),
        group("Objects", t("duplicate", "duplicate"), t("transformAgain", "again"), t("delete", "trash")),
        group("Page", t("addPage", "plus"), this.pageSizeButton(), t("fitPage", "fit")),
        group("Styles", t("swatches", "swatches"), t("textStyles", "textStyles"), t("objectStyles", "objectStyles"), t("fonts", "fonts")),
      ]],
      ["arrange", "Arrange", this.arrangeGroups(group, t)],
      ["figure", "Figure", [
        group("Picture", this.cropButton()),
        group("Scale", t("addScaleBar", "scalebar"), t("measureScale", "measure")),
        group("Zoom", this.zoomInsetButton()),
        group("Callout", this.calloutButton()),
        group("Significance", t("toolSigBracket", "sigBracket"), t("stackBrackets", "stackBrackets")),
        group("Symbols", t("makeSymbol", "symbol"), t("symbols", "symbols")),
        group("Maths", t("equation", "equation")),
        group("Report", t("figureReport", "report")),
      ]],
      ["combine", "Combine", [
        group("Pathfinder", t("unite", "unite"), t("minusFront", "minusFront"), t("intersect", "intersect"), t("exclude", "exclude")),
        group("Clipping mask", t("makeClipMask", "clip"), t("releaseClipMask", "unclip")),
      ]],
      ["view", "View", [
        group("Zoom", t("zoomOut", "zoomout"), this.zoomBox(),
          t("zoomIn", "zoomin"), t("zoomFit", "fit"),
          this.toggleButton("toggleFitOnResize", "fitResize", "fit_on_resize", ". Off: the page keeps its zoom and place"),
          t("zoom100", "actual"), t("centrePage", "centre")),
        group("Show", this.toggleButton("toggleRulers", "ruler", "show_rulers"),
          this.toggleButton("toggleGrid", "grid", "show_grid", ". Things snap to it while it shows"),
          this.toggleButton("toggleGuides", "guides", "show_guides", ". Drag a new one out of a ruler")),
        group("Page edge", this.toggleButton("togglePageEdge", "pageEdge", "show_page_edge", ". Never exported"),
          this.toggleButton("toggleDimOffPage", "dimOff", "dim_off_page", ". Never exported"),
          this.previewButton = this.toolButton("togglePreview", "preview")),
        group("Check colours", colourVisionField(), t("compareVision", "compare")),
        group("Spelling", t("checkSpelling", "spelling"), this.toggleButton("toggleSpelling", "spellingLive", "spelling", ". Never exported")),
        // (SVG copies: the switch for what the page shows of a plot saved as PDF and SVG, in step with
        // View ▸ Show Plots from Their SVG Copies and Settings; pressed while on. Room made for it on
        // 15 Dec 2026 by taking the Grid group's Settings button, the same window as the Settings
        // button always on the right, into the View menu as Grid Settings…)
        group("Plots", this.toggleButton("togglePlotPreviewSvg", "plotCopy", "plot_preview_svg",
          ". Off: from their PDF copies, as the PDF, PNG, TIFF and JPEG exports draw them"),
        this.dangerButton = this.toolButton("toggleDangerous", "danger")),
        group("Window", this.glassField()),
      ]],
    ];
    this.dangerButton.setAttribute("aria-pressed", "false");
    this.previewButton.setAttribute("aria-pressed", "false");
    const tabRow = this.ribbonTabRow = h("div", { class: "ribbon-tabs", role: "tablist", "aria-label": "Command tabs" });
    this.ribbonTabs = {};
    const panelEls = tabs.map(([key, title, groups]) => {
      const { tab, panel } = this.ribbonTabParts(key, title, groups);
      tabRow.append(tab);
      this.ribbonTabs[key] = { tab, panel };
      return panel;
    });
    // Left and right move between the tabs (and show them), as in any tab list
    tabRow.addEventListener("keydown", (e) => {
      const keys = Object.keys(this.ribbonTabs);
      const i = keys.indexOf(this.ribbonTab);
      const j = { ArrowLeft: i - 1, ArrowRight: i + 1, Home: 0, End: keys.length - 1 }[e.key];
      if (j === undefined) return;
      e.preventDefault();
      this.showTab(keys[(j + keys.length) % keys.length]);
      this.ribbonTabs[this.ribbonTab].tab.focus();
    });
    const quick = h("div", { class: "quick", role: "toolbar", "aria-label": "Always available" },
      this.toggleButton("toggleSnap", "magnet", "snap", `. Hold ${this.app.mod.replace("+", "")} while dragging to ignore it once`),
      t("preflight", "check"), this.toolButton("export", "export", { primary: true }), t("preferences", "gear"),
      t("shortcuts", "help"));
    quick.querySelector("button").tabIndex = 0;
    roving(quick, "button.tool");
    // (the tabs' panels share one place, as tall as the tallest, so the page stays put as they change)
    root.append(h("div", { class: "ribbon-bar" }, tabRow, h("div", { class: "spacer" }), quick),
      this.ribbonPanelsEl = h("div", { class: "ribbon-panels" }, ...panelEls));
    this.showTab(this.ribbonTabs[this.app.prefs.ribbon_tab] ? this.app.prefs.ribbon_tab : "home", false);
    // (each tab kept to one row in a narrower window: fitRibbon, whenever the ribbon's size changes,
    // a tab added or its buttons changed included, since a tab that wraps makes the ribbon taller)
    // (just after, not in the observer's own call: a fit there that changes the size would be
    // reported as a ResizeObserver loop; a timer, not a frame, as a hidden window draws none. The
    // window's resize too, where the observer waits for a frame)
    let timer = 0;
    const refit = () => { clearTimeout(timer); timer = setTimeout(() => this.fitRibbon(), 0); };
    if (typeof ResizeObserver === "function") new ResizeObserver(refit).observe(this.ribbonPanelsEl);
    window.addEventListener("resize", refit);
    onFitLeast(() => this.fitRibbon());   // (Preferences ▸ Smallest pane text)
    this.fitRibbon();
  },
  // A tab wider than the window: first its words, buttons and fields get smaller together, on one
  // scale for the tab (labapp's fittext.js; 21 Dec 2026: the text dynamically smaller, never wrapped),
  // down to the least that still reads. Narrower still (a laptop's window, 14 Dec 2026), its groups give
  // way from the last, showing their buttons' icons alone, their names still in the callouts and for
  // screen readers, until the tab is one row again (or every group has given way). Wider again, the
  // names and their size come back. Every tab's panel, the hidden ones too, as they share one place as
  // tall as the tallest. The row of tabs too, with what's beside them
  fitRibbon() {
    if (!this.ribbonPanelsEl) return;
    const tabs = [...this.ribbonPanelsEl.children];
    for (const g of this.ribbonPanelsEl.querySelectorAll(".gave-way")) g.classList.remove("gave-way");
    fitRows([...tabs, this.ribbonTabRow.parentElement]);
    // (one that fits is one row now, so none of its groups gives way)
    for (const panel of tabs) {
      const groups = [...panel.children].filter((g) => g.classList.contains("rgroup"));
      const rows = () => new Set([...panel.children].filter((g) => g.offsetParent !== null || g.getClientRects().length)
        .map((g) => Math.round(g.getBoundingClientRect().top))).size;
      for (let j = groups.length - 1; j >= 0 && rows() > 1; j--) groups[j].classList.add("gave-way");
    }
  },
  // One of the ribbon's labelled groups
  ribbonGroup(label, ...items) {
    const id = `rgroup-${label.toLowerCase().replace(/\W+/g, "-")}`;
    return h("div", { class: "rgroup", role: "group", "aria-labelledby": id },
      h("div", { class: "rgroup-items" }, ...items), h("div", { class: "rgroup-label", id }, label));
  },
  // A tab and its panel: arrows move between its buttons and lists (a slider keeps its own arrows)
  ribbonTabParts(key, title, groups) {
    const tab = h("button", { type: "button", role: "tab", class: "rtab", id: `rtab-${key}`, "aria-controls": `rpanel-${key}`,
      "aria-selected": "false", tabindex: -1 }, title);
    tab.addEventListener("click", () => this.showTab(key));
    const panel = h("div", { class: "ribbon-panel", role: "tabpanel", id: `rpanel-${key}`, "aria-labelledby": `rtab-${key}`,
      hidden: true }, ...groups);
    const first = panel.querySelector("button.tool, select");
    if (first) first.tabIndex = 0;
    roving(panel, "button.tool, select");
    return { tab, panel };
  },
  // A tab that comes and goes (AI Agents, while Preferences ▸ AI agents is on: agents.js), after the
  // tab `after`; shown if it was the tab last shown. Returns its panel
  addRibbonTab(key, title, groups, after = null) {
    this.removeRibbonTab(key);
    const { tab, panel } = this.ribbonTabParts(key, title, groups);
    const prev = this.ribbonTabs[after]?.tab;
    if (prev) prev.after(tab);
    else this.ribbonTabRow.append(tab);
    this.ribbonPanelsEl.append(panel);
    // (in the row's order: the arrow keys go through them in it)
    const all = { ...this.ribbonTabs, [key]: { tab, panel } };
    this.ribbonTabs = Object.fromEntries([...this.ribbonTabRow.children].map((el) => {
      const k = Object.keys(all).find((n) => all[n].tab === el);
      return [k, all[k]];
    }));
    if (this.app.prefs.ribbon_tab === key && this.ribbonTab !== key) this.showTab(key, false);
    return panel;
  },
  removeRibbonTab(key) {
    const got = this.ribbonTabs?.[key];
    if (!got) return;
    if (this.ribbonTab === key) this.showTab("home", false);
    got.tab.remove();
    got.panel.remove();
    delete this.ribbonTabs[key];
  },
  arrangeGroups(group, t) {
    return [
      group("Align", t("alignLeft", "alignLeft"), t("alignCenter", "alignCenter"), t("alignRight", "alignRight"),
        t("alignTop", "alignTop"), t("alignMiddle", "alignMiddle"), t("alignBottom", "alignBottom")),
      group("Distribute", t("distributeLeft", "distLeft"), t("distributeCenter", "distCenter"), t("distributeRight", "distRight"),
        t("distributeTop", "distTop"), t("distributeMiddle", "distMiddle"), t("distributeBottom", "distBottom")),
      // (Space evenly across and down: two small buttons, one above the other, beside Gap across and
      // Gap down, so the tab stays one row at 1440 px: it was two since the Gap fields came, 25 Nov 2026)
      group("Spacing", h("div", { class: "mini-stack" }, this.miniButton("distributeH", "spaceH"), this.miniButton("distributeV", "spaceV")),
        h("div", { class: "gap-fields" }, gapField(this.app, "h"), gapField(this.app, "v"))),
      group("Align to", alignToField(this.app)),
      this.turnFlipGroup(group),
      // (and beside them, small so the tab stays one row, the switch for whether resizing a group or
      // several objects scales their text sizes and line widths too; also in the properties panel)
      group("Match size", t("sameWidth", "sameWidth"), t("sameHeight", "sameHeight"),
        h("div", { class: "mini-stack" }, this.miniToggle("toggleScaleTextLines", "scaleText", "scale_text_lines"))),
      group("Group", t("group", "group"), t("ungroup", "ungroup"), t("gridLayout", "cells")),
      group("Order", t("bringToFront", "front"), t("bringForward", "forward"), t("sendBackward", "backward"),
        t("sendToBack", "back")),
    ];
  },
  // A small button, its icon alone (its name in its tooltip and callout): the Rotate group's, Spacing's
  miniButton(cmd, iconName) {
    const c = this.app.commands[cmd];
    const b = h("button", { type: "button", class: "tool mini", title: `${c.label}${c.keys ? ` (${c.keys})` : ""}`, "aria-label": c.label, "data-cmd": cmd, tabindex: -1,
      "data-tip-name": c.label, "data-tip-keys": c.keys || "" }, icon(iconName));
    b.addEventListener("click", () => this.app.run(cmd));
    return b;
  },
  // A small on/off button (miniButton), pressed while its setting is on
  miniToggle(cmd, iconName, pref) {
    const b = this.miniButton(cmd, iconName);
    b.dataset.pref = pref;
    b.setAttribute("aria-pressed", this.app.prefs[pref] ? "true" : "false");
    return b;
  },
  // Rotate right or left 90° and flip: four small buttons in two rows (as in the Text section),
  // under PowerPoint's name for them, so the Arrange tab stays one row in the app's window (WebKit's
  // text is wider than Chrome's); their names are in their tooltips
  turnFlipGroup(group) {
    const mini = (cmd, iconName) => this.miniButton(cmd, iconName);
    const g = group("Rotate",
      h("div", { class: "text-row" }, mini("rotateLeft90", "rotateLeft"), mini("rotateRight90", "rotateRight")),
      h("div", { class: "text-row" }, mini("flipHorizontal", "flipH"), mini("flipVertical", "flipV")));
    g.querySelector(".rgroup-items").classList.add("text-rows");
    return g;
  },
  // (remember: picked by hand, so it's the tab mosaic opens with next time; followSelection's own
  // switches aren't)
  showTab(key, remember = true) {
    this.ribbonTab = key;
    for (const [k, { tab, panel }] of Object.entries(this.ribbonTabs)) {
      tab.setAttribute("aria-selected", k === key ? "true" : "false");
      tab.tabIndex = k === key ? 0 : -1;
      panel.hidden = k !== key;
    }
    if (remember) this.app.rememberUi({ ribbon_tab: key });
  },
  // The tab follows the selection (ribbonfollow.js): something else selected, or typed in, shows
  // its tab; the same selection (a click elsewhere in the text being typed, say) leaves a tab
  // picked by hand alone
  followSelection() {
    const sel = store.doc ? store.selected() : [], typing = canvas.editing?.id || null;
    const key = selectionKey(sel.map((it) => it.id), typing);
    if (key === this.followKey) return;
    this.followKey = key;
    if (this.keepTab) return;
    const want = selectionTab(sel, { typing: !!typing, prefs: this.app.prefs });
    if (want && want !== this.ribbonTab) this.showTab(want, false);
  },
  // A click on the empty page with nothing selected (canvas.onEmptyClick) goes back to Home too
  emptyClick() {
    if (this.app.prefs.object_tabs !== false && this.ribbonTab !== "home" && !store.selection.length) this.showTab("home", false);
  },

  // Drawing tools, down the side of the page as in Illustrator and Photoshop
  buildToolbox() {
    const box = document.getElementById("toolbox");
    const t = (cmd, ic, tool) => this.toolButton(cmd, ic, { tool });
    const sep = () => h("div", { class: "tool-sep", role: "separator" });
    box.append(t("toolSelect", "select", "select"), sep(),
      t("toolText", "text", "text"), t("toolLabel", "label", "label"), sep(),
      t("toolLine", "line", "line"), t("toolArrow", "arrow", "arrow"), t("toolPen", "pen", "pen"),
      t("toolFreeform", "freeform", "freeform"), sep(),
      t("toolRect", "rect", "rect"), t("toolRoundRect", "roundrect", "roundrect"), t("toolEllipse", "ellipse", "ellipse"),
      t("toolTriangle", "triangle", "triangle"), t("toolArc", "arc", "arc"), t("toolBracket", "bracket", "bracket"),
      this.shapeMenuButton(), t("toolCallout", "callout", "callout"), sep(), t("toolFill", "bucket", "fill"), sep(), t("insertPicture", "picture"));
    box.querySelector("button.tool").tabIndex = 0;
    roving(box, "button.tool", true);
    this.renderTools("select");
  },
  // The Format Painter shows whether it's painting; a double-click keeps it painting
  painterButton() {
    const b = this.toolButton("formatPainter", "brush");
    b.setAttribute("aria-pressed", "false");
    b.addEventListener("dblclick", () => this.app.formatPainter(true));
    return b;
  },
  renderTools(tool) {
    for (const b of document.querySelectorAll('[data-cmd="formatPainter"]')) b.setAttribute("aria-pressed", tool === "painter" ? "true" : "false");
    for (const b of document.querySelectorAll('[data-cmd="addScaleBar"]')) b.setAttribute("aria-pressed", tool === "scalebar" ? "true" : "false");
    for (const b of document.querySelectorAll('#ribbon [data-cmd="toolCallout"]')) b.setAttribute("aria-pressed", tool === "callout" ? "true" : "false");
    for (const b of document.querySelectorAll("#toolbox [data-tool]")) {
      b.setAttribute("aria-pressed", b.dataset.tool === tool ? "true" : "false");
    }
    if (this.shapeBtn) {
      const on = tool === "shape";
      this.shapeBtn.classList.toggle("active", on);
      this.shapeBtn.title = `Shapes (S)${on ? ` — drawing: ${shapeName(canvas.shapeGeom)}` : ""}`;
    }
  },

  // Shapes menu: every shape in groups, as a grid of icons ---------------------------------

  shapeMenuButton() {
    const cat = this.app.info.shapes || { groups: [], shapes: {} };
    const c = this.app.commands.shapesMenu;
    const btn = h("button", { type: "button", class: "tool", id: "shapes-button", title: `${c.label} (${c.keys})`,
      "aria-label": c.label, "aria-haspopup": "menu", "aria-expanded": "false", "aria-controls": "shape-menu",
      "data-cmd": "shapesMenu", tabindex: -1 },
    icon("shapes"), h("span", { class: "tool-label" }, `${c.short} ▸`));
    btn.addEventListener("click", () => this.toggleShapeMenu());
    btn.addEventListener("keydown", (e) => {
      if (e.key === "ArrowRight") { e.preventDefault(); e.stopPropagation(); this.openShapeMenu(); }
    });
    // The name of the shape under the pointer or focus, for anyone who doesn't know the icons
    const hint = h("p", { class: "shape-hint labapp-pane-sticky", "aria-hidden": "true" }, "Choose a shape, then drag on the page");
    const menu = h("div", { id: "shape-menu", class: "shape-menu", role: "menu", "aria-label": "Shapes", hidden: true },
      ...cat.groups.map((g) => h("div", { class: "shape-group", role: "group", "aria-label": g.title },
        h("div", { class: "shape-group-title", "aria-hidden": "true" }, g.title),
        h("div", { class: "shape-grid" }, ...g.shapes.map((geom) => {
          const name = cat.shapes[geom].name;
          const item = h("button", { type: "button", class: "shape-item", role: "menuitem", tabindex: -1,
            "data-geom": geom, "aria-label": name, title: name }, pathIcon(cat.shapes[geom].icon));
          const show = () => { hint.textContent = name; };
          item.addEventListener("click", () => this.chooseShape(geom));
          item.addEventListener("pointerenter", show);
          item.addEventListener("focus", show);
          return item;
        })))),
      hint);
    menu.addEventListener("keydown", (e) => this.shapeMenuKey(e));
    document.body.append(menu);
    document.addEventListener("pointerdown", (e) => {
      if (!menu.hidden && !menu.contains(e.target) && !btn.contains(e.target)) this.closeShapeMenu(false);
    }, true);
    window.addEventListener("resize", () => { if (!menu.hidden) this.placeShapeMenu(); });
    this.shapeBtn = btn;
    this.shapeMenu = menu;
    return btn;
  },
  placeShapeMenu() {
    const r = this.shapeBtn.getBoundingClientRect(), m = this.shapeMenu;
    m.style.maxHeight = `${window.innerHeight - 16}px`;
    m.style.left = `${Math.max(8, Math.min(r.right + 6, window.innerWidth - m.offsetWidth - 8))}px`;
    m.style.top = `${Math.max(8, Math.min(r.top, window.innerHeight - m.offsetHeight - 8))}px`;
  },
  openShapeMenu() {
    const m = this.shapeMenu;
    m.hidden = false;
    this.shapeBtn.setAttribute("aria-expanded", "true");
    this.placeShapeMenu();
    const items = [...m.querySelectorAll(".shape-item")];
    for (const b of items) b.toggleAttribute("aria-current", b.dataset.geom === canvas.shapeGeom);
    (items.find((b) => b.dataset.geom === canvas.shapeGeom) || items[0])?.focus();
  },
  closeShapeMenu(refocus = true) {
    if (this.shapeMenu.hidden) return;
    this.shapeMenu.hidden = true;
    this.shapeBtn.setAttribute("aria-expanded", "false");
    if (refocus) this.shapeBtn.focus();
  },
  toggleShapeMenu() {
    if (this.shapeMenu.hidden) this.openShapeMenu();
    else this.closeShapeMenu();
  },
  chooseShape(geom) {
    this.closeShapeMenu(false);
    canvas.setTool("shape", geom);
    canvas.stage.focus({ preventScroll: true });
    announce(`${shapeName(geom)}: drag on the page to draw it, click for a 2 cm one, or press Enter to place one in the middle`);
  },
  // Arrow keys move through the grid, typing jumps to a name, Enter chooses, Escape closes
  shapeMenuKey(e) {
    e.stopPropagation();
    const items = [...this.shapeMenu.querySelectorAll(".shape-item")];
    const i = items.indexOf(document.activeElement);
    const go = (j) => { e.preventDefault(); items[Math.max(0, Math.min(items.length - 1, j))]?.focus(); };
    if (e.key === "Escape" || e.key === "Tab") { e.preventDefault(); this.closeShapeMenu(); }
    else if (e.key === "Enter" || e.key === " ") { e.preventDefault(); if (i >= 0) this.chooseShape(items[i].dataset.geom); }
    else if (e.key === "ArrowRight") go(i + 1);
    else if (e.key === "ArrowLeft") go(i - 1);
    else if (e.key === "Home") go(0);
    else if (e.key === "End") go(items.length - 1);
    else if (e.key === "ArrowDown" || e.key === "ArrowUp") go(items.indexOf(verticalNeighbour(items, i, e.key === "ArrowDown")));
    else if (e.key.length === 1 && !e.metaKey && !e.ctrlKey && !e.altKey) {
      clearTimeout(this._typedTimer);
      this._typed = (this._typed || "") + e.key.toLowerCase();
      this._typedTimer = setTimeout(() => { this._typed = ""; }, 700);
      // One letter cycles through the names starting with it; more letters narrow the search
      const n = items.length;
      for (let k = this._typed.length > 1 ? 0 : 1; k <= n; k++) {
        const b = items[(i + k + n) % n];
        if (b.getAttribute("aria-label").toLowerCase().startsWith(this._typed)) { b.focus(); break; }
      }
    }
  },

  // Pages ------------------------------------------------------------------------------

  buildPages() {
    const root = document.getElementById("pages");
    this.pageList = h("ul", { class: "page-list", role: "listbox", "aria-label": "Pages", tabindex: 0 });
    root.append(
      h("div", { class: "panel-head" }, h("h2", { id: "pages-title" }, "Pages"),
        h("div", { class: "panel-actions" },
          button("Add a page", () => this.app.run("addPage"), icon("plus"), "icon-btn"),
          this.dupPageBtn = button("Duplicate this page", () => this.app.run("duplicatePage"), icon("duplicate"), "icon-btn"),
          this.delPageBtn = button("Delete this page", () => this.app.run("deletePage"), icon("trash"), "icon-btn"))),
      this.pageList);
    this.pageList.addEventListener("keydown", (e) => {
      if (!store.doc) return;
      const n = store.doc.pages.length;
      if (e.key === "ArrowDown" || e.key === "ArrowUp") {
        e.preventDefault();
        const d = e.key === "ArrowDown" ? 1 : -1, to = Math.min(Math.max(store.pageIndex + d, 0), n - 1);
        if (e.altKey) this.app.run(d > 0 ? "pageDown" : "pageUp");
        else if (e.shiftKey) this.selectPageRange(to);   // (Shift+arrows: more pages, as Shift-click)
        else { store.setPage(to); this.pageAnchor = to; }
        announce(`Page ${store.pageIndex + 1} of ${n}: ${store.page().name}`);
      } else if (e.key === "F2" || e.key === "Enter") {
        e.preventDefault();
        this.renamePage(store.pageIndex);
      }
    });
    // Drag a page up or down the list to move it (listdrag.js), or into another mosaic window
    // for a copy there; a selected page takes the other selected pages with it
    let from = null;
    listDrag(this.pageList, {
      rows: "li[data-index]",
      scroller: root.closest(".sidebar"),
      start: (li) => {
        const i = Number(li.dataset.index), sel = store.selectedPages();
        from = sel.includes(i) ? sel : [i];
        for (const k of from) this.pageList.querySelector(`li[data-index="${k}"]`)?.classList.add("drag-hidden");
        return { row: li, depth: 0, count: from.length };
      },
      places: (rows) => Array.from({ length: rows.length + 1 }, (_, k) => [{ depth: 0, place: k }]),
      away: true,
      preview: (t) => this.app.pageAway(!!t?.away),
      drop: (t) => {
        if (t.away) {
          this.renderPages();
          this.app.copyPageAway(from);
          return;
        }
        this.app.movePages(from, t.place);
        this.renderPages();
        announce(`Page ${store.pageIndex + 1} of ${store.doc.pages.length}: ${store.page().name}`);
      },
      cancel: () => {
        this.app.pageAway(false);
        this.renderPages();
      },
    });
  },
  renderPages() {
    if (!store.doc || this.layerDrag) return;   // mid-drag the lists are the drag's
    const pu = this.app.prefs.page_units || "mm", sel = new Set(store.selectedPages()), n = sel.size;
    for (const [b, what] of [[this.dupPageBtn, "Duplicate"], [this.delPageBtn, "Delete"]]) {
      const label = n > 1 ? `${what} the ${n} selected pages` : `${what} this page`;
      b?.setAttribute("title", label);
      b?.setAttribute("aria-label", label);
    }
    this.pageList.setAttribute("aria-multiselectable", "true");
    this.pageList.replaceChildren(...store.doc.pages.map((p, i) => {
      const li = h("li", { role: "option", id: `page-opt-${i}`, "aria-selected": sel.has(i) ? "true" : "false",
        "aria-current": i === store.pageIndex ? "page" : null,
        class: [i === store.pageIndex ? "current" : "", sel.has(i) && n > 1 ? "selected" : ""].join(" ").trim(), "data-index": i },
      h("span", { class: "page-num" }, i + 1),
      h("span", { class: "page-name" }, p.name),
      h("span", { class: "page-size" }, `${fmt(toUnit(p.width, pu), 1)} × ${fmt(toUnit(p.height, pu), 1)} ${UNIT_LABEL[pu]}`));
      li.addEventListener("click", (e) => this.clickPage(i, e));
      li.addEventListener("dblclick", (e) => { if (!e.shiftKey && !(isMac ? e.metaKey : e.ctrlKey)) this.renamePage(i); });
      li.addEventListener("contextmenu", (e) => {
        if (e.target.closest("input")) return;   // the name being typed keeps its own menu
        e.preventDefault();
        this.pageMenu(i, e.clientX, e.clientY);
      });
      return li;
    }));
    this.pageList.setAttribute("aria-activedescendant", `page-opt-${store.pageIndex}`);
  },
  // A click in the Pages list: that page alone; ⌘-click (Ctrl-click) adds or takes away one,
  // Shift-click a run from the page last clicked, as in the Finder and PowerPoint's slide list.
  // The page clicked shows (one taken away: another selected one)
  clickPage(i, e) {
    const sel = store.selectedPages();
    if (e.shiftKey) return this.selectPageRange(i);
    if (isMac ? e.metaKey : e.ctrlKey) {
      this.pageAnchor = i;
      if (!sel.includes(i)) return store.selectPages([...sel, i], i);
      if (sel.length === 1) return;   // (the last one stays)
      const rest = sel.filter((k) => k !== i);
      store.selectPages(rest, i === store.pageIndex ? rest.reduce((a, b) => (Math.abs(b - i) < Math.abs(a - i) ? b : a)) : store.pageIndex);
      return;
    }
    this.pageAnchor = i;
    if (i !== store.pageIndex || sel.length > 1) store.setPage(i);
  },
  selectPageRange(i) {
    const a = this.pageAnchor ?? store.pageIndex, lo = Math.min(a, i), hi = Math.max(a, i);
    store.selectPages(Array.from({ length: hi - lo + 1 }, (_, k) => lo + k), i);
    const n = hi - lo + 1;
    if (n > 1) announce(`${n} pages selected, ${lo + 1} to ${hi + 1}`);
  },
  renamePage(i) {
    const li = this.pageList.children[i];
    if (!li) return;
    const name = li.querySelector(".page-name");
    const input = h("input", { type: "text", value: store.doc.pages[i].name, "aria-label": "Page name", class: "rename" });
    name.replaceWith(input);
    input.focus();
    input.select();
    const done = (save) => {
      if (save && input.value.trim()) store.update("Rename page", (d) => { d.pages[i].name = input.value.trim(); });
      else this.renderPages();
      this.pageList.focus();
    };
    input.addEventListener("keydown", (e) => {
      keepFieldKeys(e);
      if (e.key === "Enter") done(true);
      if (e.key === "Escape") done(false);
    });
    input.addEventListener("blur", () => done(true), { once: true });
  },
  // A page's right-click menu: for the selected pages if it's one of them, else it alone (it
  // becomes the page showing, as a click would make it)
  pageMenu(i, x, y) {
    if (!store.selectedPages().includes(i)) store.setPage(i);
    else if (i !== store.pageIndex) store.selectPages(store.selectedPages(), i);
    this.pageList.focus();   // (Copy, Cut and Paste are the pages')
    const c = (name, opts) => this.app.menuEntry(name, opts);
    const n = store.doc.pages.length, k = store.selectedPages().length, many = k > 1;
    // (other apps get a picture of the first page copied)
    const tip = this.app.copyNote(store.doc.pages[store.selectedPages()[0]].items, { pages: true });
    contextMenu.show([
      c("addPage"), c("duplicatePage", many ? { label: `Duplicate ${k} pages` } : {}), c("deletePage", many ? { label: `Delete ${k} pages` } : {}),
      "-",
      c("cut", { label: many ? `Cut ${k} pages` : "Cut page", tip, run: () => this.app.copyPages(true) }),
      c("copy", { label: many ? `Copy ${k} pages` : "Copy page", tip, run: () => this.app.copyPages() }),
      c("paste", { label: "Paste" }),   // (copied pages go after this one)
      "-",
      c("pageUp", { disabled: i === 0 || many }), c("pageDown", { disabled: i === n - 1 || many }),
      "-",
      { label: "Rename page", keys: "F2", disabled: many, run: () => this.renamePage(i) },
    ], x, y, this.pageList);
  },

  // Objects on the page ------------------------------------------------------------------
  // A tree (layers.js): the page's objects front to back, and under each open group its parts.
  // Picking a part works inside its group, as double-clicking it on the page does. Drag rows to
  // move objects in front of or behind others, into or out of groups (the row's indent follows
  // the pointer across), or onto a page in the Pages list; the page shows the new order as it
  // goes, and Escape puts it back (listdrag.js).

  buildLayers() {
    const root = document.getElementById("layers");
    this.openGroups = new Set();
    this.layerList = h("ul", { class: "layer-list", role: "tree", "aria-label": "Objects on this page, front to back",
      "aria-multiselectable": "true", tabindex: 0 });
    root.append(h("div", { class: "panel-head" }, h("h2", {}, "Objects"),
      h("span", { class: "hint" }, "front to back")), this.layerList);
    this.layerList.addEventListener("keydown", (e) => this.layerKey(e));
    const indent = (depth) => depth * parseFloat(getComputedStyle(document.documentElement).fontSize || "16");   // 1rem a level
    listDrag(this.layerList, {
      rows: "li[data-key]",
      scroller: root,
      start: (li) => this.startLayerDrag(li.dataset.key),
      places: (rows) => {
        const left = rows.map((li) => this.rows.get(li.dataset.key));
        return Array.from({ length: left.length + 1 }, (_, k) => slotPlaces(this.layerDrag.items, left, k, this.layerDrag.moving));
      },
      into: (li) => intoPlace(this.rows.get(li.dataset.key), this.layerDrag.moving),
      open: (li) => {
        this.openGroups.add(li.dataset.key);
        this.drawLayers(this.layerDrag.items);
        return true;
      },
      indent,
      outside: (el) => {
        const li = el.closest?.(".page-list li[data-index]"), i = li ? Number(li.dataset.index) : -1;
        return i >= 0 && i !== store.pageIndex ? { el: li, target: { page: i } } : null;
      },
      preview: (t) => this.previewLayerDrag(t),
      drop: (t) => this.dropLayerDrag(t),
      cancel: () => this.endLayerDrag(false),
    });
  },
  // The rows as the page is now (or as it was when a drag began); the groups being worked inside
  // are open
  layerRows(items = store.items()) {
    for (const id of store.scope) this.openGroups.add(id);
    return treeRows(items, (g) => this.openGroups.has(g.id));
  },
  renderLayers() {
    if (!store.doc || this.layerDrag) return;   // mid-drag the list is the drag's
    this.drawLayers();
  },
  drawLayers(items = store.items()) {
    const rows = this.layerRows(items);
    this.rows = new Map(rows.map((r) => [r.it.id, r]));
    if (!rows.length) {
      this.layerList.replaceChildren(h("li", { class: "empty" }, "Nothing on this page yet."));
      return;
    }
    // Rows being dragged (and their parts) are out of the list until they're dropped
    const away = this.layerDrag ? new Set(this.layerDrag.ids) : null;
    const sizes = new Map();
    for (const r of rows) sizes.set(r.path.join("/"), (sizes.get(r.path.join("/")) || 0) + 1);
    const seen = new Map();
    this.layerList.replaceChildren(...rows.map((r) => {
      const at = r.path.join("/");
      seen.set(at, (seen.get(at) || 0) + 1);
      const li = this.layerRow(r, sizes.get(at), seen.get(at));
      if (away && (away.has(r.it.id) || r.path.some((id) => away.has(id)))) li.classList.add("drag-hidden");
      return li;
    }));
    const active = store.selection[store.selection.length - 1];
    if (active && this.rows.has(active)) this.layerList.setAttribute("aria-activedescendant", `layer-opt-${active}`);
    else this.layerList.removeAttribute("aria-activedescendant");
  },
  layerRow(r, setSize, pos) {
    const { it } = r, group = it.type === "group";
    const here = r.path.join("/") === store.scope.join("/"), selected = here && store.selection.includes(it.id);
    // Inside a group being worked on, the rest of the page is faded here as on the page
    const inside = store.scope.every((id, i) => r.path[i] === id) || store.scope.includes(it.id);
    const li = h("li", { role: "treeitem", id: `layer-opt-${it.id}`, "data-key": it.id, "aria-level": r.depth + 1,
      "aria-setsize": setSize, "aria-posinset": pos, "aria-selected": selected ? "true" : "false",
      "aria-expanded": group ? String(r.open) : null, style: `--depth: ${r.depth}`,
      class: [selected && "selected", !inside && "outside-scope", r.mask && "mask"].filter(Boolean).join(" ") },
      h("span", { class: "twisty", "aria-hidden": "true",
        onclick: (e) => { e.stopPropagation(); if (group) this.toggleGroup(it.id); } }, group ? icon(r.open ? "open" : "closed") : null),
      h("span", { class: "layer-name" }, itemLabel(it, store.doc)),
      r.mask ? h("span", { class: "hint", title: "A clipping mask's shape: what's below it shows only inside it" }, "clips") : null,
      button(it.hidden ? "Show" : "Hide", (e) => {
        e.stopPropagation();
        store.update(it.hidden ? "Show" : "Hide", (d) => { findItem(d.pages[store.pageIndex].items, it.id).hidden = !it.hidden; });
      }, icon(it.hidden ? "eyeoff" : "eye"), "icon-btn small"),
      button(it.locked ? "Unlock" : "Lock", (e) => {
        e.stopPropagation();
        store.update(it.locked ? "Unlock" : "Lock", (d) => { findItem(d.pages[store.pageIndex].items, it.id).locked = !it.locked; });
      }, icon(it.locked ? "lock" : "unlock"), "icon-btn small"));
    li.addEventListener("click", (e) => this.pickRow(r, e));
    li.addEventListener("contextmenu", (e) => {
      e.preventDefault();
      if (!selected) this.pickRow(r);
      this.app.objectListMenu(e.clientX, e.clientY);
    });
    return li;
  },
  toggleGroup(id, open = !this.openGroups.has(id)) {
    if (open) this.openGroups.add(id);
    else if (!store.scope.includes(id)) this.openGroups.delete(id);   // a group being worked inside stays open
    this.renderLayers();
  },
  // Pick a row: its object alone, or (Shift or ⌘) added or taken away. A row in another group
  // works inside that group, out of the one before
  pickRow(r, e = null) {
    const id = r.it.id;
    if (r.path.join("/") !== store.scope.join("/")) {
      store.setScope(r.path);
      store.select([id]);
    } else if (e && (e.shiftKey || e.metaKey || (e.ctrlKey && !isMac))) {
      // (On a Mac, Control-click is a right-click)
      store.select(store.selection.includes(id) ? store.selection.filter((x) => x !== id) : [...store.selection, id]);
    } else store.select([id]);
  },
  layerKey(e) {
    if (!store.doc) return;
    const rows = this.layerRows();
    if (!rows.length) return;
    const last = store.selection[store.selection.length - 1], cur = rows.findIndex((r) => r.it.id === last), r = rows[cur];
    const go = (j) => {
      const to = rows[Math.min(Math.max(j, 0), rows.length - 1)];
      this.pickRow(to);
      announce(`${itemLabel(to.it, store.doc)}${to.depth ? `, in ${itemLabel(to.parent, store.doc)}` : ""}`);
    };
    const arrow = { ArrowDown: 1, ArrowUp: -1 }[e.key];
    if (arrow && e.altKey) {
      e.preventDefault();
      if (cur >= 0) this.app.run(arrow > 0 ? "sendBackward" : "bringForward");
    } else if (arrow) {
      e.preventDefault();
      go(cur < 0 ? 0 : cur + arrow);
    } else if ((e.key === "ArrowRight" || e.key === "ArrowLeft") && e.altKey) {
      e.preventDefault();
      if (e.key === "ArrowRight") this.app.moveIntoGroupAbove();
      else this.app.moveOutOfGroup();
    } else if (e.key === "ArrowRight" && r?.it.type === "group") {
      // Open a group; once open, on to its first part
      e.preventDefault();
      if (!r.open) { this.toggleGroup(r.it.id, true); announce(`Opened ${itemLabel(r.it, store.doc)}`); }
      else if (rows[cur + 1]?.depth > r.depth) go(cur + 1);
    } else if (e.key === "ArrowLeft" && r) {
      // Close a group; from a part, back to its group
      e.preventDefault();
      if (r.open && !store.scope.includes(r.it.id)) { this.toggleGroup(r.it.id, false); announce(`Closed ${itemLabel(r.it, store.doc)}`); }
      else if (r.depth) go(rows.findIndex((x) => x.it.id === r.path[r.path.length - 1]));
    } else if (e.key === "Home" || e.key === "End") {
      e.preventDefault();
      go(e.key === "Home" ? 0 : rows.length - 1);
    } else if (e.key === "Delete" || e.key === "Backspace") {
      e.preventDefault();
      this.app.run("delete");
    }
  },

  // Dragging in the Objects list: the selection moves (the pressed row alone if it isn't
  // selected). The drag works on a copy of the page as it was, put back for each new place
  startLayerDrag(id) {
    let r = this.rows.get(id);
    if (!r || r.mask) return null;   // a clipping mask's shape stays on top
    if (r.path.join("/") !== store.scope.join("/") || !store.selection.includes(id)) this.pickRow(r);
    r = this.rows.get(id);
    const ids = store.selection.filter((x) => this.rows.has(x) && !this.rows.get(x).mask);
    if (!r || !ids.length) return null;
    const pages = JSON.stringify(store.doc.pages), items = JSON.parse(pages)[store.pageIndex].items;
    this.layerDrag = { ids, pages, items, moving: ids.map((x) => locate(items, x)?.it).filter(Boolean), scope: store.scope.slice() };
    store.beginLive();
    canvas.reordering = true;   // nothing faded while the order is shown
    this.drawLayers(items);
    return { row: document.getElementById(`layer-opt-${id}`), depth: r.depth, count: ids.length };
  },
  // The page as it would be with the objects dropped there (or as it was)
  applyLayerDrag(t) {
    const drag = this.layerDrag;
    store.doc.pages = JSON.parse(drag.pages);
    if (t?.place) return moveItems(store.doc.pages[store.pageIndex].items, drag.ids, t.place);
    if (t?.outside) return moveToPage(store.doc, store.pageIndex, t.outside.page, drag.ids);
    return null;
  },
  previewLayerDrag(t) {
    this.applyLayerDrag(t);
    store.live();
  },
  dropLayerDrag(t) {
    const drag = this.layerDrag, moved = this.applyLayerDrag(t);
    if (!moved || JSON.stringify(store.doc.pages) === drag.pages) return this.endLayerDrag(false);
    const what = moved.length === 1 ? itemLabel(moved[0], store.doc) : `${moved.length} objects`;
    let said;
    if (t.place) {
      // The moved objects stay selected, worked on where they are now
      store.scope = t.place.path.slice();
      store.selection = moved.map((it) => it.id);
      said = `Moved ${what} ${this.app.placeText(t.place, store.doc.pages[store.pageIndex].items)}`;
    } else {
      store.selection = [];
      const p = store.doc.pages[t.outside.page];
      said = `Moved ${what} to page ${t.outside.page + 1}, ${p.name}`;
    }
    store.fixScope();
    store.afterChange?.(store.doc);   // a symbol being edited goes back once it's been left
    this.endLayerDrag(true, t.place ? "Move in the Objects list" : "Move to another page");
    announce(said);
  },
  endLayerDrag(keep, label) {
    const drag = this.layerDrag;
    if (!drag) return;
    this.layerDrag = null;
    canvas.reordering = false;
    if (keep) store.endLive(label);
    else {
      store.cancelLive();
      store.scope = drag.scope;
    }
    store.emit("selection");
    this.renderPages();
    this.renderLayers();
  },

  // Status bar ----------------------------------------------------------------------------

  buildStatus() {
    const bar = document.getElementById("status");
    this.message = h("span", { id: "live", class: "message", role: "status", "aria-live": "polite" });
    this.cursor = h("span", { class: "cursor-pos", "aria-hidden": "true" });
    this.saveState = h("span", { class: "save-state" });
    // AutoSave, the figure's own switch: on, it's saved into its file as you work
    this.autoSaveBtn = h("button", { type: "button", class: "btn toggle small autosave-toggle", "aria-pressed": "false" }, "AutoSave");
    this.autoSaveBtn.addEventListener("click", () => this.app.run("toggleAutoSave"));
    const z = (cmd, ic) => button(`${this.app.commands[cmd].label} (${this.app.commands[cmd].keys})`, () => this.app.run(cmd),
      icon(ic), "icon-btn small");
    const zoom = h("span", { class: "status-zoom", role: "group", "aria-label": "Zoom" }, z("zoomOut", "zoomout"),
      this.zoomBox(), z("zoomIn", "zoomin"), z("zoomFit", "fit"),
      z("centrePage", "centre"));
    // How far the arrow keys move the selection now; a click switches between following the zoom and 1 pt
    this.nudge = h("button", { type: "button", class: "btn toggle small nudge-step", "data-pref": "nudge_zoom",
      "aria-pressed": this.app.prefs.nudge_zoom ? "true" : "false" });
    this.nudge.addEventListener("click", () => this.app.run("toggleNudgeZoom"));
    // While dangerous mode is on (never saved): a red badge saying so, a click turns it off
    this.dangerBadge = h("button", { type: "button", class: "btn small danger-badge", hidden: true,
      title: "Dangerous mode is on: a double-click on a placed plot's text lifts it out as a text box. Click to turn it off." },
    "⚠ Dangerous mode");
    this.dangerBadge.addEventListener("click", () => this.app.toggleDangerous(false));
    // History: its notices (Undo Restore after a restore; all history past the size set), and the
    // draft open when it isn't the figure's first (a click opens File ▸ History…)
    this.historySlot = h("span", { class: "history-slot" });
    this.draftBadge = h("button", { type: "button", class: "btn small draft-badge", hidden: true });
    this.draftBadge.addEventListener("click", () => this.app.run("history"));
    bar.append(this.message, h("span", { class: "spacer" }), this.historySlot, this.draftBadge, this.dangerBadge, zoom, this.nudge, this.cursor, this.autoSaveBtn, this.saveState);
    this.renderNudge();
  },
  renderPreview() {
    this.previewButton?.setAttribute("aria-pressed", canvas.preview ? "true" : "false");
  },
  // The draft open (app.renderDraft: {id, name}, or null for the figure's first draft)
  renderDraft(draft) {
    if (!this.draftBadge) return;
    this.draftBadge.hidden = !draft;
    this.draftBadge.textContent = draft ? `Draft: ${draft.name}` : "";
    this.draftBadge.title = draft ? `This figure's draft “${draft.name}” is open, not its first. File ▸ History… switches drafts.` : "";
  },
  renderDangerous() {
    if (this.dangerBadge) this.dangerBadge.hidden = !this.app.dangerous;
    this.dangerButton?.setAttribute("aria-pressed", this.app.dangerous ? "true" : "false");
  },
  renderNudge() {
    const s = this.app.nudgeStep(), on = !!this.app.prefs.nudge_zoom;
    this.nudge.textContent = `Arrows ${s.text}`;
    this.nudge.title = on ? `Arrow keys move the selection ${s.text} at this zoom: less zoomed in, more zoomed out (Shift: 10 times, `
      + `${isMac ? "Option" : "Alt"}: a tenth). Click for a fixed 1 pt.`
      : "Arrow keys move the selection 1 pt at every zoom. Click to make them follow the zoom.";
    this.nudge.setAttribute("aria-label", on ? `Arrow keys move ${s.text}, following the zoom` : "Arrow keys move 1 pt at every zoom");
  },
  renderSaveState() {
    if (!store.doc) return;
    const name = store.path ? store.path.split(/[\\/]/).pop() : "Not saved yet", auto = !!store.doc.meta?.autosave && !!store.path;
    this.saveState.textContent = `${name}${store.dirty ? (auto ? " — saving soon" : " — unsaved changes") : store.path ? " — saved" : ""}`;
    this.autoSaveBtn?.setAttribute("aria-pressed", auto ? "true" : "false");
    this.autoSaveBtn?.setAttribute("title", auto ? "AutoSave is on: this figure is saved into its file as you work. Click to turn it off"
      : `AutoSave is off: changes are saved with ${isMac ? "⌘" : "Ctrl+"}S (a recovery copy is kept meanwhile). Click to save as you work`);
  },
  // History (labapp's web/history.js, the same panel as prose's) ------------------------------------

  // File ▸ History…: the figure's checkpoints, newest first, to restore one, open one as a copy,
  // name one, or keep drafts. While History is off the panel still shows a figure's history (look,
  // Restore, Undo Restore, Open as Copy) and says how to turn it on. A figure saved before History
  // (no id yet) shows the earlier versions mosaic kept of it, brought into History, on or off
  // (history_adopted): the figure takes up that history when the panel changes it, or at its save
  async historyDialog() {
    const app = this.app;
    let ident = store.doc?.meta?.document_id || null;
    const name = store.path ? store.path.split(/[\\/]/).pop() : "";
    let dlg = null;
    const body = h("div", { class: "history-body" });
    // (a copy made outside mosaic carries the original's id until it's saved: its panel would be
    // the original's, and Restore would put a checkpoint in the original's history)
    const status = await rpc("history_status", ident, store.path || null).catch(() => "same");
    const adopt = status === "adopt" ? await rpc("history_adopted", store.path || null).catch(() => null) : null;
    if (adopt) ident = adopt;
    if (status === "copy" || (app.historyOn() && !ident)) {
      body.append(h("p", { class: "hint" }, status === "copy"
        ? "This figure is a copy of another figure, made outside mosaic. Its own history starts when it's saved "
          + "(Settings ▸ History says whether it starts with the original's checkpoints)."
        : store.path
          ? "This figure's history starts the next time it's saved: a checkpoint is kept each time you save it."
          : "This figure hasn't been saved yet: its history starts when it's saved."));
    } else {
      let panel = null;
      panel = historyPanel(document, {
        appName: "mosaic", docId: ident, docName: name,
        call: (action, payload) => app.historyCall(action, payload),
        beforeChange: () => app.historyBeforeChange(adopt),
        load: (entry) => app.historyLoad(entry),
        openCopy: (entry) => app.historyOpenCopy(entry, ident),
        // (another draft's changes brought into the one open: the Combine window, then Undo Combine in the panel)
        combine: (entry) => app.historyCombine({ doc: ident, theirs: entry.id, version: entry.version }, panel),
        // (the checkpoint beside the figure as it is now: compare.js)
        compare: (entry) => openCompare(this, { left: { doc: ident, id: entry.id } }),
        // (page 1 of each checkpoint, small: drawn once on the engine's side and kept, figurehistory.thumbnail)
        thumbnail: (entry) => (ident ? rpc("history_thumbnail", ident, entry.id) : Promise.resolve(null)),
        openSettings: () => { dlg?.close(); return this.preferencesDialog("history"); },
        confirm: (title, text) => this.confirm(title, text),
        ask: (title, prompt, value, placeholder) => this.askText(title, prompt, value, placeholder),
        message: (title, text) => this.tell(title, text),
        close: () => dlg?.close(),
      });
      body.append(panel.el);
      this.historyView = panel;   // (the self-test's)
    }
    dlg = this.dialog(name ? `History of ${name}` : "History", body);
    dlg.classList.add("history-dialog");
    dlg.addEventListener("close", () => app.renderDraft());   // (a draft switched to, or back)
    return dlg;
  },
  // History's Combine window (combine.js): the choices made, or null when cancelled
  combineDialog(got) { return combineWindow(this, got); },
  // Settings ▸ History: every knob (labapp's historySettings)
  historyFieldset() {
    const app = this.app;
    const got = historySettings(document, {
      appName: "mosaic",
      // (History off: the one thing kept all the same, api._keep_outside)
      offKeeps: "A figure's file changed by another program is still kept before mosaic saves over it.",
      call: (action, payload) => app.historyCall(action, payload),
      confirm: (title, text, ok) => this.confirm(title, text, ok),
      message: (title, text) => this.tell(title, text),
    });
    // Backups to GitHub: the GitHub sign-in line (labapp's historyAccount, the same in every app of
    // the suite: mosaic's own sign-in for backups, apart from the updates'). Backups are offered
    // above only while it's set up and signed in; this copy says when it has no GitHub app yet.
    // Nothing else ever asks
    const account = historyAccount(document, {
      call: (action, payload) => rpc("history_backup", action, payload || {}),
      openUrl: (url) => rpc("open_url", url),
      confirm: (title, text, ok) => this.confirm(title, text, ok),
      message: (title, text) => this.tell(title, text),
      changed: () => got.refresh(),
      showNotSetUp: true,
      noBrowser: new URLSearchParams(location.search).has("selftest"),   // (the self-test stands in for GitHub)
    });
    return h("fieldset", { class: "history-settings" }, h("legend", {}, "History"), got.el, account.el);
  },
  // File ▸ Restore from Backup…: which figure's backup to bring in. backups: [{name, url, updated}]
  // (the signed-in account's); or a backup's address typed. The address, or null (cancelled)
  backupPicker(backups) {
    return new Promise((resolve) => {
      const when = (t) => (t ? new Date(t).toLocaleString(undefined, { dateStyle: "medium", timeStyle: "short" }) : "");
      const pick = h("select", { class: "backup-pick", "aria-label": "Backups on GitHub", size: Math.min(8, Math.max(2, backups.length)) },
        ...backups.map((b, i) => h("option", { value: b.url, ...(i === 0 ? { selected: true } : {}) },
          `${b.name}${b.updated ? ` (backed up ${when(b.updated)})` : ""}`)));
      const typed = h("input", { type: "text", class: "backup-url", "aria-label": "A backup's address",
        placeholder: "https://github.com/you/mosaic-figure-1a2b3c4d" });
      const ok = h("button", { type: "button", class: "btn primary",
        title: "Bring in the chosen backup's whole History, then choose where to keep the figure" }, "Bring In");
      const dlg = this.dialog("Restore from Backup", h("div", {},
        backups.length
          ? h("p", {}, "The figures backed up to your GitHub account. Choose one: its whole History comes into this computer, "
            + "and you choose where to keep the figure.")
          : h("p", {}, "No figure backups were found in your GitHub account."),
        backups.length ? pick : null,
        h("label", { class: "hint" }, "Or a backup's address: ", typed)), [ok]);
      let answered = false;
      ok.addEventListener("click", () => {
        const url = typed.value.trim() || (backups.length ? pick.value : "");
        if (!url) return typed.focus();
        answered = true;
        resolve(url);
        dlg.close();
      });
      pick.addEventListener("dblclick", () => ok.click());
      dlg.addEventListener("close", () => { if (!answered) resolve(null); });
    });
  },
  // A copy of a figure made outside mosaic (a Finder duplicate), saved for the first time while
  // Settings ▸ History says to ask: which history it keeps. "own", "share", "empty", or null (cancel)
  copyHistoryQuestion(path) {
    if (this.app.autoConfirm) return Promise.resolve("own");
    return new Promise((resolve) => {
      let answer = null;
      const choice = (value, text, cls = "") => {
        const b = h("button", { type: "button", class: `btn ${cls}`.trim() }, text);
        b.addEventListener("click", () => { answer = value; dlg.close(); });
        return b;
      };
      const name = path.split(/[\\/]/).pop();
      const dlg = this.dialog("A copy of another figure", h("div", {},
        h("p", {}, `${name} is a copy of another figure, made outside mosaic (in the Finder, say). Which history should it keep?`),
        h("ul", { class: "plain" },
          h("li", {}, h("b", {}, "Its own, from the original's: "), "it starts with the original's checkpoints, and its new ones are its own"),
          h("li", {}, h("b", {}, "Share the original's: "), "both files' checkpoints go into one history"),
          h("li", {}, h("b", {}, "Its own, empty: "), "it starts with this save")),
        h("p", { class: "hint" }, "Settings ▸ History says what to do without asking.")),
      [choice("empty", "Its Own, Empty"), choice("share", "Share the Original's"), choice("own", "Its Own, from the Original's", "primary")]);
      dlg.addEventListener("close", () => resolve(answer));
    });
  },
  // A line of text asked for: the text (empty allowed), or null if cancelled
  askText(title, labelText, value = "", placeholder = "") {
    return new Promise((resolve) => {
      const id = `ask-${Date.now()}`;
      const input = h("input", { type: "text", id, value: value || "", placeholder: placeholder || "", style: { width: "100%" } });
      const ok = h("button", { type: "button", class: "btn primary" }, "OK");
      const dlg = this.dialog(title, h("div", {}, h("label", { for: id }, labelText), input), [ok]);
      let answered = false;
      ok.addEventListener("click", () => { answered = true; resolve(input.value); dlg.close(); });
      input.addEventListener("keydown", (e) => { if (e.key === "Enter") { e.preventDefault(); ok.click(); } });
      dlg.addEventListener("close", () => { if (!answered) resolve(null); });
      input.focus();
      input.select();
    });
  },
  // Something to tell the person, in a dialog; resolves when it's closed (the self-test: at once, noted)
  // (not message(): this.message is the status bar's live line, buildStatus)
  tell(title, text) {
    if (this.app.autoConfirm) {
      this.lastMessage = `${title}: ${text}`;
      announce(text);
      return Promise.resolve();
    }
    return new Promise((resolve) => {
      const dlg = this.dialog(title, h("p", {}, text));
      dlg.addEventListener("close", () => resolve());
    });
  },

  // Dialogs ------------------------------------------------------------------------------

  dialog(title, body, actions = [], closeLabel = null) {
    const id = `dlg-${Date.now()}`;
    const dlg = h("dialog", { class: "dialog", "aria-labelledby": id },
      h("form", { method: "dialog" },
        h("h2", { id }, title),
        h("div", { class: "dialog-body" }, body),
        h("div", { class: "dialog-actions" }, ...actions,
          h("button", { type: "submit", class: "btn", value: "close" }, closeLabel || (actions.length ? "Cancel" : "Close")))));
    dlg.addEventListener("close", () => dlg.remove());
    dlg.addEventListener("keydown", (e) => e.stopPropagation());
    document.body.append(dlg);
    dlg.showModal();
    // Start on the first control (Chrome and Edge would otherwise focus a body that scrolls)
    (dlg.querySelector(".dialog-body :is(input, select, textarea, button, summary)")
      || dlg.querySelector(".dialog-actions button"))?.focus();
    return dlg;
  },

  // An accessible yes/no question (focus starts on the safe choice)
  confirm(title, message, okLabel = "OK") {
    if (this.app.autoConfirm) return Promise.resolve(true);
    return new Promise((resolve) => {
      const ok = h("button", { type: "button", class: "btn primary" }, okLabel);
      const dlg = this.dialog(title, h("p", {}, message), [ok]);
      let answered = false;
      ok.addEventListener("click", () => { answered = true; resolve(true); dlg.close(); });
      dlg.addEventListener("close", () => { if (!answered) resolve(false); });
      dlg.querySelector("button[value=close]")?.focus();
    });
  },

  exportDialog() {
    const prefs = this.app.prefs;
    const saved = prefs.export || {};
    const formats = new Set(saved.formats || prefs.default_formats || ["pdf", "png"]);
    const check = (fmtName, label, extra = "") => {
      const id = `ex-${fmtName}`;
      return h("label", { class: "check-line", for: id },
        h("input", { type: "checkbox", id, value: fmtName, checked: formats.has(fmtName) }), h("span", {}, label),
        extra ? h("span", { class: "hint" }, extra) : null);
    };
    const dpiSel = selectField("Resolution for PNG, TIFF and JPEG", String(saved.dpi || prefs.default_dpi || 600),
      [["300", "300 dpi"], ["600", "600 dpi"], ["1200", "1200 dpi"], ["custom", "Custom…"]], (v) => { custom.hidden = v !== "custom"; });
    const custom = h("div", { hidden: true }, numField("Custom resolution", saved.dpi || 600, "dpi", () => {}, { min: 50, step: 50 }));
    const chosen = store.selectedPages();
    const pages = selectField("Pages", chosen.length > 1 ? "selected" : "current", [["current", `This page (${store.page().name})`],
      ...(chosen.length > 1 ? [["selected", `The ${chosen.length} selected pages`]] : []), ["all", `All ${store.doc.pages.length} pages`]], () => {});
    const bg = selectField("Background", saved.transparent === false ? "white" : "transparent",
      [["transparent", "Transparent"], ["white", "White"]], () => {});
    // Several pages as PDF: one PDF with every page, or a PDF for each page (named as the PNGs are).
    // Shown while PDF is ticked and more than one page is chosen
    const pdfPages = selectField("PDF pages", saved.separate_pdfs ? "each" : "one",
      [["one", "One PDF with every page"], ["each", "A separate PDF for each page"]], () => {});
    const pdfPagesBox = h("div", { class: "pdf-pages" }, pdfPages);   // (a plain box, which hiding hides)
    const advanced = h("details", { class: "advanced" }, h("summary", {}, "More options (CMYK, EPS, fonts)"),
      check("jpeg", "JPEG"), check("eps", "EPS", "transparency gets flattened"),
      h("label", { class: "check-line", for: "ex-cmyk" }, h("input", { type: "checkbox", id: "ex-cmyk", checked: !!saved.cmyk }),
        h("span", {}, "CMYK colour (TIFF, JPEG, PDF)"), h("span", { class: "hint" }, "only if the journal asks for it")),
      h("label", { class: "check-line", for: "ex-fonts" }, h("input", { type: "checkbox", id: "ex-fonts", checked: saved.embed_fonts !== false }),
        h("span", {}, "Embed fonts missing from placed PDFs"), h("span", { class: "hint" }, "R's pdf() leaves Helvetica out")));
    const results = h("div", { class: "results", role: "status", "aria-live": "polite" });
    // What the exported pages' journals take, and the settings here they don't (export_check)
    const journal = h("div", { class: "journal-export", "aria-live": "polite" });
    const go = h("button", { type: "button", class: "btn primary" }, "Export…");
    const settingsBox = h("fieldset", { class: "plain-fieldset" },
      h("fieldset", { class: "formats" }, h("legend", {}, "Formats"),
        check("pdf", "PDF", "vector; placed PDFs go in unchanged"), check("svg", "SVG", "vector; placed SVGs go in unchanged"),
        check("png", "PNG"), check("tiff", "TIFF", "LZW-compressed"),
        check("pptx", "PowerPoint", "editable; what PowerPoint can't draw exactly goes in as pictures")),
      dpiSel, custom, pages, pdfPagesBox, bg, advanced);
    const body = h("div", {}, settingsBox, journal, results);
    const dlg = this.dialog("Export", body, [go]);
    const settings = () => {
      let dpi = dpiSel.querySelector("select").value;
      dpi = dpi === "custom" ? parseFloat(custom.querySelector("input").value) : parseFloat(dpi);
      return {
        formats: [...dlg.querySelectorAll(".formats input:checked, .advanced input[value]:checked")].map((i) => i.value),
        dpi, transparent: bg.querySelector("select").value === "transparent",
        cmyk: dlg.querySelector("#ex-cmyk").checked, embed_fonts: dlg.querySelector("#ex-fonts").checked,
        pages: pagesChosen(pages.querySelector("select").value, chosen),
        separate_pdfs: pdfPages.querySelector("select").value === "each",
      };
    };
    // The PDF pages choice only where it changes something: PDF ticked, several pages
    const showPdfPages = () => {
      const s = settings(), several = s.pages ? s.pages.length > 1 : store.doc.pages.length > 1;
      pdfPagesBox.hidden = !(s.formats.includes("pdf") && several);
    };
    dlg.addEventListener("change", showPdfPages);
    showPdfPages();
    let asked = 0;
    const review = async () => {
      const mine = ++asked;
      let found = [];
      try { found = await rpc("export_check", store.doc, settings()); } catch { found = []; }
      if (mine !== asked) return;   // (a newer change's answer is on its way)
      found = [...found, ...shownCopyNotes(settings())];
      journal.replaceChildren(...(found.length ? [h("ul", { class: "preflight" }, ...found.map((f) => h("li", { class: f.level },
        h("span", { class: "level" }, f.level === "warning" ? "⚠ Check" : "ℹ Note"), " ", f.message)))] : []));
    };
    // (this.reviewing: the latest look, for whatever waits on it, such as the self-test)
    dlg.addEventListener("change", () => { this.reviewing = review(); });
    custom.querySelector("input").addEventListener("input", () => { this.reviewing = review(); });
    this.reviewing = review();
    // (this.writing: the export under way, for whatever waits on it, such as the self-test)
    const write = async () => {
      const opts = settings(), chosen = opts.formats, dpi = opts.dpi;
      if (!chosen.length) { results.textContent = "Choose at least one format."; return; }
      const base = await this.app.chooseExportBase(chosen);
      if (!base) return;
      results.replaceChildren();
      const doc = store.doc, path = store.path;   // (as it is now: editing meanwhile doesn't change the export)
      const { res, err, open } = await this.dialogJob(dlg, { title: "Exporting…", settings: settingsBox, go,
        run: (job) => rpc("export", doc, { ...opts, base, doc_path: path, job }) });
      const said = (text, warn = false) => (open ? results.replaceChildren(h("p", { class: warn ? "error" : "" }, `${text}.`))
        : this.doneNote(text, [], warn ? [text] : []));
      if (err) return said(`Export failed: ${err.message}`, true);
      if (res.cancelled) return said("Export stopped: the files it had written were removed");
      await this.app.savePrefs({ export: { formats: chosen, dpi, transparent: opts.transparent, cmyk: opts.cmyk, embed_fonts: opts.embed_fonts,
        separate_pdfs: opts.separate_pdfs } });
      if (open) dlg.close();
      this.doneNote(`Exported ${fileNames(res.files)}`, res.files, res.warnings, res.notes);
    };
    go.addEventListener("click", () => { this.writing = write(); });
  },

  // Once an export or the figure report is written, its window closes and a note over the page names
  // the files, with Show in Finder (Explorer), any warnings and plain notes (fonts embedded for
  // placed PDFs, say). It goes after noteSeconds, but not while pointed at or focused; one with
  // warnings stays until closed, so they're seen
  noteSeconds: 10,
  // Long jobs (progress.py): a bar that fills as the job goes, what it's on and about how long
  // is left; with onStop, a Stop button (the job stops after the step it's on)
  progressView(title, onStop = null) {
    const bar = h("progress", { max: 1, value: 0, "aria-label": title });
    const pct = h("span", { class: "progress-pct" }, "0%");
    const line = h("p", { class: "progress-line" }, "Starting…");
    const stop = onStop ? h("button", { type: "button", class: "btn small" }, "Stop") : null;
    stop?.addEventListener("click", () => { stop.disabled = true; line.textContent = "Stopping after this step…"; onStop(); });
    const el = h("div", { class: "progress-view", role: "group", "aria-label": title },
      h("div", { class: "progress-title" }, title), h("div", { class: "progress-row" }, bar, pct, stop), line);
    const set = (st, ms) => {
      if (stop?.disabled) return;
      const f = Math.max(0, Math.min(1, st.fraction || 0)), left = timeLeft(f, ms);
      bar.value = f;
      pct.textContent = `${Math.round(f * 100)}%`;
      line.textContent = [st.label, left].filter(Boolean).join(" · ");
      bar.setAttribute("aria-valuetext", `${Math.round(f * 100)}%: ${line.textContent}`);
    };
    return { el, set };
  },
  // The same over the page (a job carrying on with its window closed, or with none)
  progressNote(title, onStop) {
    const view = this.progressView(title, onStop);
    const el = h("div", { class: "done-note progress-note" }, view.el);
    canvas.notes.append(el);
    announce(title);
    return { el, set: view.set, remove: () => el.remove() };
  },
  // A job's request (its promise) followed: how far it's got, asked a few times a second, goes to
  // onState(state, ms since it began) until it's done. Returns what the request returns
  async track(job, request, onState) {
    const began = performance.now();
    let over = false;
    (async () => {
      while (!over) {
        await new Promise((r) => setTimeout(r, PROGRESS_EVERY));
        if (over) break;
        const st = await rpc("job_progress", job).catch(() => null);
        if (st && !over) onState(st, performance.now() - began);
      }
    })();
    try { return await request; } finally { over = true; }
  },
  newJob() { return uid("job"); },
  // A long job started from a window (Export, the figure report): its settings greyed out and the
  // bar at the top while it runs, with Keep working (the window closes, the bar carries on in a
  // note over the page) and Stop (after the step it's on; what it wrote is removed). run(job): the
  // request. Returns {res, err, open: whether the window's still up}
  async dialogJob(dlg, { title, settings, go, run }) {
    const job = this.newJob(), view = this.progressView(title);
    const body = dlg.querySelector(".dialog-body"), actions = dlg.querySelector(".dialog-actions");
    const close = actions.querySelector("button[value=close]");
    const keep = h("button", { type: "button", class: "btn" }, "Keep working");
    const stop = h("button", { type: "button", class: "btn" }, "Stop");
    let note = null, last = null;
    const stopIt = () => { rpc("cancel_job", job).catch(() => {}); };
    const toNote = () => {
      if (note) return;
      note = this.progressNote(title, stopIt);
      if (last) note.set(...last);
    };
    body.prepend(view.el);
    settings.disabled = true;
    go.hidden = true;
    close.hidden = true;
    actions.prepend(keep, stop);
    keep.focus();
    keep.addEventListener("click", () => { toNote(); dlg.close(); });   // (the close event, too late in some web views, is for Escape)
    stop.addEventListener("click", () => {
      stop.disabled = true;
      view.el.querySelector(".progress-line").textContent = "Stopping after this step…";
      stopIt();
    });
    dlg.addEventListener("close", toNote);   // (Keep working, or Escape)
    let res = null, err = null;
    try {
      res = await this.track(job, run(job), (st, ms) => { last = [st, ms]; if (!stop.disabled) view.set(st, ms); note?.set(st, ms); });
    } catch (e) { err = e; }
    dlg.removeEventListener("close", toNote);
    note?.remove();
    view.el.remove();
    settings.disabled = false;
    go.hidden = false;
    close.hidden = false;
    keep.remove();
    stop.remove();
    return { res, err, open: dlg.open };
  },
  doneNote(message, files, warnings = [], notes = []) {
    this.doneNoteEl?.remove();
    clearTimeout(this.doneNoteTimer);
    const where = isMac ? "Finder" : /^Win/.test(navigator.platform) ? "Explorer" : "folder";
    let note = null;
    const close = () => {
      clearTimeout(this.doneNoteTimer);
      note.remove();
      if (this.doneNoteEl === note) this.doneNoteEl = null;
    };
    const later = () => {
      clearTimeout(this.doneNoteTimer);
      if (!warnings.length) this.doneNoteTimer = setTimeout(close, this.noteSeconds * 1000);
    };
    note = h("div", { class: "done-note", role: "group", "aria-label": message },
      h("div", { class: "done-note-line" }, h("span", {}, message),
        this.app.info.native && files.length ? button(`Show in ${where}`, () => rpc("reveal", files[0])) : null,
        button("Close this note", close, "×", "done-note-close")),
      warnings.length ? h("ul", { class: "warnings" }, ...warnings.map((w) => h("li", {}, w))) : null,
      notes.length ? h("ul", { class: "notes" }, ...notes.map((n) => h("li", {}, n.charAt(0).toUpperCase() + n.slice(1)))) : null);
    note.addEventListener("pointerenter", () => clearTimeout(this.doneNoteTimer));
    note.addEventListener("pointerleave", later);
    note.addEventListener("focusin", () => clearTimeout(this.doneNoteTimer));
    note.addEventListener("focusout", (e) => { if (!note.contains(e.relatedTarget)) later(); });
    canvas.notes.append(note);
    this.doneNoteEl = note;
    later();
    const n = warnings.length;
    announce((n ? `${message}, with ${n === 1 ? "a warning" : `${n} warnings`}: ${warnings.join("; ")}` : message)
      + (notes.length ? `. ${notes.join("; ")}` : ""));
  },

  // The figure report (report.py): the formats to write, none chosen to start with
  figureReportDialog() {
    const check = (fmtName, label, extra) => {
      const id = `rp-${fmtName}`;
      return h("label", { class: "check-line", for: id }, h("input", { type: "checkbox", id, value: fmtName }), h("span", {}, label),
        h("span", { class: "hint" }, extra));
    };
    const n = store.doc.pages.length;
    const chosen = store.selectedPages();
    const pages = selectField("Pages", chosen.length > 1 ? "selected" : "all", n === 1 ? [["all", "The figure's one page"]]
      : [["all", `All ${n} pages`], ["current", `This page (${store.page().name})`],
        ...(chosen.length > 1 ? [["selected", `The ${chosen.length} selected pages`]] : [])], () => {});
    const results = h("div", { class: "results", role: "status", "aria-live": "polite" });
    const go = h("button", { type: "button", class: "btn primary" }, "Write report…");
    let reportSettings = null;
    const body = h("div", {},
      h("p", {}, "For each picture: where it comes from, its copies, its size and place on the page, its scale, crop and turns, "
        + "its resolution, and its calibration and scale bars."),
      reportSettings = h("fieldset", { class: "plain-fieldset" },
        h("fieldset", { class: "formats" }, h("legend", {}, "Formats"),
          check("html", "HTML", "a page to open in a browser"), check("md", "Markdown", "for notes or a README"),
          check("csv", "CSV", "for a spreadsheet: one row per picture"), check("pdf", "PDF", "to print or attach")),
        pages), results);
    const dlg = this.dialog("Figure report", body, [go]);
    const write = async () => {
      const formats = [...dlg.querySelectorAll(".formats input:checked")].map((i) => i.value);
      if (!formats.length) { results.textContent = "Choose at least one format."; return; }
      const base = await this.app.chooseReportBase();
      if (!base) return;
      results.replaceChildren();
      const doc = store.doc, opts = { formats, base, units: this.app.prefs.units || "cm", doc_path: store.path,
        pages: pagesChosen(pages.querySelector("select").value, chosen) };
      const { res, err, open } = await this.dialogJob(dlg, { title: "Writing the report…", settings: reportSettings, go,
        run: (job) => rpc("figure_report", doc, { ...opts, job }) });
      const said = (text, warn = false) => (open ? results.replaceChildren(h("p", { class: warn ? "error" : "" }, `${text}.`))
        : this.doneNote(text, [], warn ? [text] : []));
      if (err) return said(`The report failed: ${err.message}`, true);
      if (res.cancelled) return said("Report stopped: the files it had written were removed");
      if (open) dlg.close();
      this.doneNote(`Wrote the figure report: ${fileNames(res.files)}`, res.files);
    };
    go.addEventListener("click", () => { this.writing = write(); });
  },

  async preflightDialog() {
    // The page is checked against a journal's rules (size, text, labels, lines, resolution): the
    // page's own journal size, else the one chosen here last time
    const journals = this.app.info.journals || [];
    const start = store.page().preset?.journal || this.app.prefs.check_journal || "";
    const results = h("div", { class: "preflight-results", "aria-live": "polite" });
    let looking = null;
    const check = async (journal) => {
      if (looking) rpc("cancel_job", looking).catch(() => {});   // (a newer choice: the older look stops)
      const job = (looking = this.newJob());
      const view = this.progressView("Checking…", () => rpc("cancel_job", job).catch(() => {}));
      results.replaceChildren(h("p", {}, "Checking…"));
      const showing = setTimeout(() => { if (looking === job) results.replaceChildren(view.el); }, PROGRESS_SHOW_AFTER);
      try {
        const res = await this.track(job, rpc("preflight", store.doc, { pages: [store.pageIndex], journal,
          units: this.app.prefs.page_units || "mm", job }), view.set);
        clearTimeout(showing);
        if (looking !== job) return;   // (a newer look's under way)
        looking = null;
        if (res.cancelled) return results.replaceChildren(h("p", {}, "Check stopped."));
        const items = res.items, { smallest_text_pt: text, thinnest_line_pt: line } = res.summary;
        const summary = [text ? `Smallest text on this page: ${text} pt.` : "", line ? `Thinnest line: ${line} pt.` : ""];
        results.replaceChildren(
          h("p", {}, summary.filter(Boolean).join(" ")),
          items.length ? h("ul", { class: "preflight" }, ...items.map((f) => {
            const li = h("li", { class: f.level },
              h("span", { class: "level" }, { warning: "⚠ Check", info: "ℹ Note", ok: "✓ OK" }[f.level] || f.level), " ", f.message);
            if (f.item) {
              li.append(" ", button("Select this object", () => { store.select([f.item]); }, "Select"));
            }
            return li;
          })) : h("p", {}, "✓ Nothing to flag on this page."));
      } catch (err) {
        clearTimeout(showing);
        if (looking === job) results.replaceChildren(h("p", { class: "error" }, err.message));
      }
    };
    const checkDlg = this.dialog("Check before export", h("div", {},
      selectField("Check against", start, [["", "No journal"], ...journalOptions(journals)],
        (v) => { this.app.savePrefs({ check_journal: v }); check(v); }),
      results,
      h("p", { class: "hint" }, "Fonts missing from placed PDFs are embedded automatically when you export."),
      h("div", { class: "button-row" }, button("See and replace the fonts the figure's text uses", () => this.fontsDialog(), "Fonts…"))));
    checkDlg.addEventListener("close", () => { if (looking) rpc("cancel_job", looking).catch(() => {}); });   // (closed: no need)
    await check(start);
  },

  // (section "history": opened at Settings ▸ History, as History's notices and panel ask; section
  // "agents": opened at Preferences ▸ AI agents, from the AI agents tab)
  preferencesDialog(section = null) {
    const p = this.app.prefs;
    const set = (key) => (v) => this.app.savePrefs({ [key]: v });
    const unitOpts = [["pt", "Points"], ["mm", "Millimetres"], ["cm", "Centimetres"], ["in", "Inches"]];
    const scale = h("input", { type: "range", id: "pref-scale", min: 0.9, max: 2, step: 0.1, value: p.ui_scale || 1,
      "aria-valuetext": `${Math.round((p.ui_scale || 1) * 100)} percent` });
    scale.addEventListener("input", () => {
      scale.setAttribute("aria-valuetext", `${Math.round(scale.value * 100)} percent`);
      this.app.savePrefs({ ui_scale: parseFloat(scale.value) });
    });
    const chk = (key, label) => {
      const id = `pref-${key}`;
      const input = h("input", { type: "checkbox", id, checked: !!p[key] });
      input.addEventListener("change", () => this.app.savePrefs({ [key]: input.checked }));
      return h("label", { class: "check-line", for: id }, input, h("span", {}, label));
    };
    const label = p.panel_label || {};
    const grid = p.grid || {};
    const keys = (cmd) => this.app.commands[cmd].keys;
    const dlg = this.dialog("Preferences", h("div", {},
      h("fieldset", {}, h("legend", {}, "Measurements"),
        selectField("Positions and sizes in", p.units || "cm", unitOpts, set("units")),
        selectField("Page sizes in", p.page_units || "mm", unitOpts, set("page_units"))),
      h("fieldset", {}, h("legend", {}, "Theme"), this.themeGallery()),
      h("fieldset", {}, h("legend", {}, "Interface"),
        h("div", { class: "field" }, h("label", { for: "pref-scale" }, "Interface text size"), scale),
        selectField("Smallest pane text", String(fitPercent(p.pane_text_least)), FIT_CHOICES.map((v) => [String(v),
          v === 100 ? "100% (never smaller)" : v === 75 ? "75% (usual)" : `${v}%`]), (v) => this.app.savePrefs({ pane_text_least: Number(v) })),
        h("p", { class: "hint" }, "In a narrow panel or window, words get smaller to stay on one line, down to this much of their "
          + "usual size; one still too long ends in “…”. Under 75%, some are smaller than 9 pixels."),
        chk("show_tool_labels", "Show labels under toolbar buttons"),
        chk("object_tabs", "Show the selected object's tab (Figure for pictures, scale bars and brackets, Arrange for a group), "
          + "and Home when you click the empty page"),
        chk("text_home_tab", "Show the Home tab while text is selected or typed in"),
        chk("several_arrange_tab", "Show the Arrange tab while several objects are selected"),
        chk("button_tips", "When the pointer rests on a button for ¾ second, show what it is, its keyboard shortcut and what it does"),
        chk("reduced_motion", "Reduce motion")),
      spelling.settingsFieldset(),
      h("fieldset", { id: "pref-grid-set" }, h("legend", {}, "Rulers, grid, guides and the page edge"),
        chk("show_rulers", `Show rulers (${keys("toggleRulers")})`),
        chk("show_grid", `Show the grid (${keys("toggleGrid")}); things snap to it while it shows`),
        chk("show_guides", `Show guides (${keys("toggleGuides")}); hidden guides don't snap`),
        chk("snap", `Snap to guides, the grid, the page and other objects (${keys("toggleSnap")}); `
          + `hold ${this.app.mod.replace("+", "")} while dragging to ignore it once`),
        chk("scale_text_lines", "Resizing a group or several objects scales their text sizes and line widths too "
          + "(Scale text and lines, in the Arrange tab)"),
        chk("show_page_edge", "Draw the page's edge over objects, to see where the export cuts them off"),
        chk("dim_off_page", `Dim what's off the page, which the export leaves out (Preview, ${keys("togglePreview")}, hides it)`),
        chk("plot_preview_svg", "Show plots from their SVG copies: a plot saved as PDF and SVG is drawn from its SVG, as the "
          + "SVG and PowerPoint exports use it. Off: from its PDF, as the PDF, PNG, TIFF and JPEG exports use it (R lays the "
          + "two out slightly differently)"),
        chk("fit_on_resize", "Fit on window resize: at Fit, the page fits the window again when the window is resized, "
          + "zoomed or made full screen (a zoom of your own is kept, the page staying in the middle)"),
        numField("Grid spacing", grid.spacing || 72 / 2.54, p.units || "cm",
          (v) => this.app.savePrefs({ grid: { ...(this.app.prefs.grid || {}), spacing: Math.max(v, 0.5) } }), { min: 0 }),
        numField("Divide each grid square into", grid.subdivisions || 10, "parts",
          (v) => this.app.savePrefs({ grid: { ...(this.app.prefs.grid || {}), subdivisions: Math.max(1, Math.round(v)) } }),
          { min: 1, step: 1 }),
        h("p", { class: "hint" }, "The finer lines appear once you zoom in far enough to see them apart. "
          + "Things snap only to lines you can see.")),
      this.recoveryFieldset(),
      this.historyFieldset(),
      this.agentsFieldset(),
      updates.settingsFieldset(),
      h("fieldset", {}, h("legend", {}, "New documents"),
        selectField("Page size", JSON.stringify(p.new_page || { standard: "A4" }), this.newPageOptions(),
          (v) => this.app.savePrefs({ new_page: JSON.parse(v) })),
        h("p", { class: "hint" }, "The size of the page each new document starts with. Size, in the Home tab, changes a "
          + "page's size at any time.")),
      h("fieldset", {}, h("legend", {}, "New objects"),
        numField("Default text size", p.text?.size || 6, "pt", (v) => this.app.savePrefs({ text: { ...(p.text || {}), size: v } }), { step: 0.5 }),
        numField("Default line width", p.stroke_width || 1, "pt", set("stroke_width"), { step: 0.25 }),
        numField("Panel label size", label.size || 8, "pt", (v) => this.app.savePrefs({ panel_label: { ...label, size: v } }), { step: 0.5 }),
        selectField("Panel labels", label.case || "lower", [["lower", "a, b, c"], ["upper", "A, B, C"]],
          (v) => this.app.savePrefs({ panel_label: { ...label, case: v } })),
        h("p", { class: "hint" }, "On a page with a journal's size, panel labels take that journal's look instead.")),
      h("p", { class: "hint version" }, `mosaic ${this.app.info.version}`),
    ));
    if (section === "history") dlg.querySelector(".history-settings")?.scrollIntoView({ block: "start" });
    if (section === "agents") document.getElementById("pref-agents-set")?.scrollIntoView({ block: "start" });
    // (the grid's part, for View ▸ Grid Settings…: its list scrolled to it directly, and again once laid
    // out, as WebKit's scrollIntoView left a dialog just opened at its top)
    if (section === "grid") {
      const body = dlg.querySelector(".dialog-body"), part = document.getElementById("pref-grid-set");
      const go = () => { if (body && part) body.scrollTop += part.getBoundingClientRect().top - body.getBoundingClientRect().top; };
      go();
      setTimeout(go, 0);
    }
    return dlg;
  },

  // Preferences ▸ AI agents: the switch, off by default. On, the AI agents tab is beside Properties
  // and the rest of its settings show here (agents.js, imported only then); off, mosaic loads none
  // of it and makes no call
  agentsFieldset() {
    const app = this.app;
    const box = h("input", { type: "checkbox", id: "pref-agents", checked: !!app.prefs.agents });
    const more = h("div", { class: "agents-settings" });
    const fill = async () => {
      more.replaceChildren();
      if (!app.prefs.agents) return;
      const { agentsSettings } = await import("./agents.js");
      if (app.prefs.agents) await agentsSettings(more);
    };
    box.addEventListener("change", async () => {
      await app.savePrefs({ agents: box.checked });
      announce(box.checked ? "AI agents on: the ribbon's AI Agents tab, and a chat beside Properties" : "AI agents off");
      fill().catch(() => {});
    });
    fill().catch(() => {});
    return h("fieldset", { class: "agents-fieldset", id: "pref-agents-set" }, h("legend", {}, "AI agents"),
      h("label", { class: "check-line", for: "pref-agents" }, box,
        h("span", {}, "AI agents: the ribbon's AI Agents tab and a chat beside Properties, with an agent program you already "
          + "have on this computer (Claude Code, Codex, Gemini CLI or your own), which works in the figure's folder")),
      h("p", { class: "hint" }, "The agent runs with your own sign-in and settings; how much it may do is set on the ribbon's tab, "
        + "from looking only to working on its own (Ask me first until you change it). Nothing is sent until you send a message. "
        + "Off, mosaic shows none of this and runs nothing."),
      more);
  },

  // Every size a new document can start at: the standard sizes, then each journal's figure types
  newPageOptions() {
    const info = this.app.info, len = (mm) => inspector.pageLength(mm);
    return [
      ...standardOptions(info.standard_sizes, len).map((g) => ({ ...g,
        options: g.options.map(([name, text]) => [JSON.stringify({ standard: name }), text]) })),
      // (each publisher's journals in a group of their own, as the Size menu has them)
      ...journalGroups(info.journals).map((g) => ({ group: g.group, options: g.journals.flatMap((j) => j.types.map((t) =>
        [JSON.stringify({ journal: j.name, type: t.name }), `${j.name}: ${t.name} (${len(t.width_mm)} × ${len(j.depth_mm)})`])) })),
    ];
  },

  // Themes as preview tiles in groups; choosing one applies it at once. "Match the system"
  // switches between a day theme and a night theme. The page stays white in every theme. (The
  // gallery is the shared one, labapp's web/themes.js; mosaic gives its picture of a theme: the
  // area round the page, the ribbon and its button, the side panel, and the white page on top)
  themeGallery() {
    const preview = (c, x = 0, w = 72) => [
      s("rect", { x, width: w, height: 44, fill: c.stage }),
      s("rect", { x, width: w, height: 9, fill: c.panel }),
      s("rect", { x: x + w - 18, y: 2.5, width: 14, height: 4, rx: 2, fill: c.accent }),
      s("rect", { x, y: 9, width: Math.min(14, w), height: 35, fill: c.panel }),
      s("rect", { x: x + 3, y: 13, width: Math.min(8, w - 3), height: 2, fill: c.text }),
      s("rect", { x: x + 3, y: 18, width: Math.min(6, w - 3), height: 2, fill: c.muted }),
      s("rect", { x: x + 3, y: 23, width: Math.min(8, w - 3), height: 2, fill: c.text }),
    ];
    const page = (c) => [s("rect", { x: 24, y: 14, width: 34, height: 24, fill: "#ffffff" }),
      s("rect", { x: 28, y: 19, width: 15, height: 9, fill: "none", stroke: c.sel, "stroke-width": 1.4 })];
    return sharedThemeGallery({
      themes: this.app.info.themes || [],
      groups: { mosaic: "mosaic", RStudio: "RStudio favourites", Crops: "Crops", Science: "Science" },
      prefs: () => this.app.prefs, save: (changes) => this.app.savePrefs(changes),
      preview, overlay: page, announce,
      hint: "Themes colour the interface only: the page stays white, so figures look as they'll print.",
    });
  },

  // Copies of unsaved documents from earlier sessions, kept to offer back after a crash
  recoveryFieldset() {
    const info = h("p", { class: "hint" }, "Checking for unsaved work…");
    const clear = h("button", { type: "button", class: "btn", disabled: true }, "Delete all…");
    let kept = [];
    const show = (items) => {
      kept = items;
      const size = items.reduce((n, s) => n + s.bytes, 0);
      info.textContent = items.length
        ? `${items.length} unsaved document${items.length === 1 ? "" : "s"} from earlier sessions (${sizeText(size)}).`
        : "No unsaved work from earlier sessions is kept.";
      clear.disabled = !items.length;
    };
    clear.addEventListener("click", async () => {
      if (!kept.length || !(await this.confirmDeleteRecovery(kept.length))) return;
      show(await rpc("delete_autosaves", kept.map((s) => s.path), store.autosaveKey));
      announce("Deleted the unsaved work from earlier sessions");
    });
    rpc("autosaved", store.autosaveKey).then(show).catch(() => { info.textContent = ""; });
    return h("fieldset", {}, h("legend", {}, "Unsaved work"),
      h("p", { class: "hint" }, "If mosaic closes before you save, it offers your work back next time."),
      info, clear);
  },
  confirmDeleteRecovery(n) {
    return this.confirm(n === 1 ? "Delete this unsaved document?" : `Delete ${n} unsaved documents?`,
      `${n === 1 ? "It is" : "They are"} the only copy of work that was never saved. Deleting can't be undone.`, "Delete");
  },

  shortcutsDialog() {
    const rows = Object.entries(this.app.commands).filter(([, c]) => c.keys).map(([, c]) =>
      h("tr", {}, h("td", {}, c.label), h("td", {}, h("kbd", {}, c.keys), ...(c.also ? [" or ", h("kbd", {}, c.also)] : []))));
    const report = h("button", { type: "button", class: "btn" }, "Report a Problem…");
    const sample = h("button", { type: "button", class: "btn" }, "Open the Sample Figure");
    const cite = h("button", { type: "button", class: "btn" }, "Cite mosaic…");
    const dlg = this.dialog("Keyboard shortcuts", h("div", {},
      h("table", { class: "shortcuts" }, h("thead", {}, h("tr", {}, h("th", {}, "Action"), h("th", {}, "Keys"))), h("tbody", {}, ...rows)),
      h("h3", {}, "On the canvas"),
      h("ul", { class: "plain" },
        h("li", {}, "Tab / Shift+Tab: select the next or previous object"),
        h("li", {}, "Arrow keys: move by a round step that follows the zoom (shown in the status bar; 1 pt when "
          + "switched off there); with Shift by 10 steps; with Option/Alt by a tenth of one"),
        h("li", {}, "Option/Alt+Shift+arrows: make the object one step wider, narrower, taller or shorter"),
        h("li", {}, "Enter: edit text, or crop a picture; Escape: finish"),
        h("li", {}, "With a drawing tool chosen, Enter places a 2 cm shape in the middle of the view"),
        h("li", {}, "Shapes menu (S): arrow keys move, typing a name jumps to it, Enter chooses, Escape closes"),
        h("li", {}, `Right-click${isMac ? " (or Control-click)" : ""}, the menu key or Shift+F10: a menu of commands for `
          + "the selection, the page, a page in the Pages list or an object in the Objects list"),
        h("li", {}, "Shift while dragging: keep straight lines, squares and proportions"),
        h("li", {}, "Option/Alt while dragging: duplicate; ⌘/Ctrl: don't snap, just this once"),
        h("li", {}, "Things snap to the page, other objects' edges and centres, equal gaps between objects, "
          + "and guides and the grid while they show. The Snap button turns snapping off"),
        h("li", {}, "Escape while dragging: cancel the drag"),
        h("li", {}, `Eyedropper (${isMac ? "⇧I" : "Shift+I"}, or the pipette beside any colour): click the page to use the colour there; `
          + `Escape, ${isMac ? "⇧I" : "Shift+I"} again or a click outside the page cancels it`),
        h("li", {}, "Guides: drag one out of a ruler; drag it, or its mark on the ruler, to move it; "
          + "drag it back onto the ruler to remove it. With nothing selected, the Page panel lists them to type positions"),
        h("li", {}, "Space + drag, or scroll: move around; ⌘/Ctrl + scroll or pinch: zoom. While the whole page fits "
          + "in the view it stays centred"),
        h("li", {}, "Objects list: drag a row to put the object in front of or behind others, into or out of a group, "
          + "or onto a page in the Pages list (Escape puts it back). With the list focused, Option/Alt + ↑ or ↓ moves the "
          + "selection forward or backward, Option/Alt + → into the group above it, Option/Alt + ← out of its group; "
          + "→ and ← open and close groups"),
        h("li", {}, "Drag a side panel's inner edge to make it wider or narrower; double-click the edge to put it back"))), [sample, cite, report]);
    sample.addEventListener("click", () => { dlg.close(); this.app.run("openSample"); });
    cite.addEventListener("click", () => { dlg.close(); this.app.run("cite"); });
    report.addEventListener("click", () => { dlg.close(); this.app.run("reportProblem"); });
  },

  // Fonts: every font the figure's text uses, how many text objects use it and whether it's on
  // this computer; Replace swaps one for another on every page (one undo step)
  fontsDialog() {
    const body = h("div", {});
    const listId = `font-list-${Date.now()}`;
    const render = () => {
      const uses = fontUses(store.doc);
      const installed = new Set((this.app.fonts || []).map((f) => f.toLowerCase()));
      const rows = [...uses].sort((a, b) => a[0].localeCompare(b[0])).map(([font, u]) => {
        const input = h("input", { type: "text", list: listId, placeholder: "Another font", "aria-label": `Replace ${font} with` });
        const go = button(`Replace ${font} with the font typed`, () => {
          const to = input.value.trim();
          if (!to || to === font) return;
          this.app.replaceFont(font, to);
          render();
          body.querySelector("input")?.focus();
        }, "Replace");
        input.addEventListener("keydown", (e) => { if (e.key === "Enter") { e.preventDefault(); go.click(); } });
        const have = installed.has(font.toLowerCase()) || !this.app.fonts?.length;
        return h("tr", {},
          h("td", {}, h("span", { class: "font-name", style: { fontFamily: `"${font}"` } }, font)),
          h("td", {}, `${u.objects.size} text object${u.objects.size === 1 ? "" : "s"}${u.pages.size > 1 ? ` on ${u.pages.size} pages` : ""}`),
          h("td", { class: have ? "" : "warning" }, have ? "On this computer" : "Not on this computer: drawn with a stand-in"),
          h("td", {}, h("div", { class: "button-row inline" }, input, go)));
      });
      body.replaceChildren(
        rows.length ? h("table", { class: "fonts" },
          h("thead", {}, h("tr", {}, h("th", {}, "Font"), h("th", {}, "Used by"), h("th", {}, "Status"), h("th", {}, "Replace with"))),
          h("tbody", {}, ...rows)) : h("p", {}, "No text in this figure yet."),
        h("datalist", { id: listId }, ...fontChoices(this.app.fonts, store.doc).map((f) => h("option", { value: f }))),
        h("p", { class: "hint" }, "Text inside placed pictures keeps its own fonts; fonts missing from placed PDFs are "
          + "embedded when you export."));
    };
    render();
    this.dialog("Fonts in this figure", body);
  },

  // Swatches: the figure's named colours (editing one recolours everything linked to it),
  // ready-made palettes, and palettes kept in your library for every figure
  // Symbols: each with how often it's used, to place another copy, rename or delete
  symbolsDialog() {
    const body = h("div", {});
    const render = () => {
      const all = store.doc.symbols || [];
      const rows = all.map((sym) => {
        const name = h("input", { type: "text", value: sym.name, "aria-label": `${sym.name}: name` });
        name.addEventListener("change", () => { if (name.value.trim()) this.app.renameSymbol(sym.id, name.value.trim()); });
        const uses = copiesOf(store.doc, sym.id).length;
        return h("li", { class: "swatch-row" }, name, h("span", { class: "hint" }, `${uses} cop${uses === 1 ? "y" : "ies"}`),
          button(`Place a copy of ${sym.name} in the middle of the view`, () => { this.app.placeSymbol(sym.id); render(); }, "Place a copy"),
          uses ? null : button(`Delete ${sym.name}`, () => { this.app.deleteSymbol(sym.id); render(); }, "Delete"));
      });
      body.replaceChildren(
        all.length ? h("ul", { class: "swatch-list" }, ...rows) : h("p", {}, "No symbols in this figure yet."),
        h("p", { class: "hint" }, `Select objects and click Make symbol to make one. Copy a copy (${this.app.mod}C, ${this.app.mod}V, `
          + `${this.app.mod}D) to use it again; resizing a copy scales its lines and text with it. Double-click any copy to `
          + "change the symbol, and every copy changes with it."));
    };
    render();
    this.dialog("Symbols", body);
  },

  swatchesDialog() {
    const body = h("div", {});
    const chips = (colours) => h("span", { class: "chips", "aria-hidden": "true" },
      ...colours.map(([, c]) => h("span", { class: "chip", style: { background: c } })));
    const render = () => {
      const all = store.doc.swatches || [], holders = colourHolders(store.doc);
      const rows = all.map((sw) => {
        const picker = h("input", { type: "color", value: sw.color, "aria-label": `${sw.name}: colour` });
        picker.addEventListener("change", () => { this.app.setSwatchColour(sw.id, picker.value); render(); });
        const name = h("input", { type: "text", value: sw.name, "aria-label": `${sw.name}: name` });
        name.addEventListener("change", () => { if (name.value.trim()) this.app.renameSwatch(sw.id, name.value.trim()); });
        const uses = holders.filter((c) => c.swatch === sw.id).length;
        return h("li", { class: "swatch-row" }, picker, name, h("span", { class: "hint" }, `${uses} use${uses === 1 ? "" : "s"}`),
          button(`Delete ${sw.name} (objects keep their colour)`, () => { this.app.deleteSwatch(sw.id); render(); }, "Delete"));
      });
      const add = (p) => button(`Add the ${p.name} colours to this figure`, () => { this.app.addPalette(p.colours, p.name); render(); },
        [p.name, " ", chips(p.colours)]);
      const lib = this.app.prefs.swatch_library || [];
      const saveName = h("input", { type: "text", placeholder: "Palette name", "aria-label": "Name for a palette in your library" });
      const save = button("Save this figure's swatches as a palette in your library", async () => {
        const n = saveName.value.trim();
        if (!n || !all.length) return;
        await this.app.savePalette(n);
        render();
      }, "Save as a palette");
      body.replaceChildren(
        all.length ? h("ul", { class: "swatch-list" }, ...rows) : h("p", {}, "No swatches in this figure yet."),
        h("div", { class: "button-row" },
          button("Add a new swatch", () => { this.app.addSwatch("#000000", "New colour"); render(); }, "Add a colour"),
          button("Add the colours this figure uses as swatches, linking the objects that use them",
            () => { this.app.addUsedColours(); render(); }, "Add the figure's colours")),
        h("p", { class: "hint" }, "A colour picked from a swatch stays linked to it: change the swatch here and every "
          + "object using it changes too. Picking or typing a colour by hand unlinks it."),
        h("h3", {}, "Ready-made palettes"),
        h("p", { class: "hint" }, "Okabe-Ito and Paul Tol's colours stay distinct for colour-blind readers; viridis is for "
          + "ordered values."),
        h("div", { class: "button-row palettes" }, ...PALETTES.map(add)),
        h("h3", {}, "My library"),
        lib.length ? h("ul", { class: "plain" }, ...lib.map((p) => h("li", {}, add(p), " ",
          button(`Remove ${p.name} from your library`, async () => { await this.app.deletePalette(p.name); render(); }, "Remove"))))
          : h("p", { class: "hint" }, "Palettes saved here are offered in every figure."),
        h("div", { class: "button-row inline" }, saveName, save));
    };
    render();
    this.dialog("Swatches", body);
  },

  // Text styles: rename or delete them, with what each looks like and how much text uses it
  // (changes to a style's format come from text: "Update the style to match" on the Text tab)
  textStylesDialog() {
    const body = h("div", {});
    const render = () => {
      const all = store.doc.text_styles || [], paras = paragraphs(store.doc);
      const rows = all.map((st) => {
        const name = h("input", { type: "text", value: st.name, "aria-label": `${st.name}: name` });
        name.addEventListener("change", () => { if (name.value.trim()) this.app.renameTextStyle(st.id, name.value.trim()); });
        const using = paras.filter(([p]) => p.style === st.id), bars = labelItems(store.doc).filter((b) => b.text_style === st.id);
        const objects = new Set([...using.map(([, it]) => it.id), ...bars.map((b) => b.id)]).size;
        const changed = using.filter(([p]) => differs(p, st)).length + bars.filter((b) => labelDiffers(b, st)).length;
        const sample = h("span", { class: "style-sample", style: { fontFamily: `"${st.font || "Helvetica"}"`, fontWeight: st.bold ? "700" : "400",
          fontStyle: st.italic ? "italic" : "normal", color: st.color || "#000000" } }, "Aa");
        return h("li", { class: "swatch-row" }, sample, name,
          h("span", { class: "hint" }, `${describeFormat(st)}; ${objects} text object${objects === 1 ? "" : "s"}`
            + (changed ? `, ${changed} changed` : "")),
          button(`Delete ${st.name} (text keeps its format)`, () => { this.app.deleteTextStyle(st.id); render(); }, "Delete"));
      });
      body.replaceChildren(
        all.length ? h("ul", { class: "swatch-list" }, ...rows)
          : h("p", {}, "No text styles yet. Select some text, then New style from this text on the Text tab."),
        h("p", { class: "hint" }, "Text using a style follows it. To change a style, format one text as you want it and click "
          + "Update the style to match on its Text tab; text you've changed by hand keeps those changes. A style named "
          + "Panel label is used for new panel labels."));
    };
    render();
    this.dialog("Text styles", body);
  },
  // Object styles: rename or delete them, with what each looks like and how many objects use it
  // (changes to a style's look come from an object: "Update the style to match" on its Style tab)
  objectStylesDialog() {
    const body = h("div", {});
    const render = () => {
      const all = store.doc.object_styles || [], objects = styledObjects(store.doc);
      const rows = all.map((st) => {
        const name = h("input", { type: "text", value: st.name, "aria-label": `${st.name}: name` });
        name.addEventListener("change", () => { if (name.value.trim()) this.app.renameObjectStyle(st.id, name.value.trim()); });
        const using = objects.filter((it) => it.object_style === st.id), changed = using.filter((it) => looksDiffer(it, st)).length;
        const look = describeLook(st);
        return h("li", { class: "swatch-row os-row" }, styleSample(st),
          h("div", { class: "os-row-main" }, name,
            h("div", { class: "os-row-sub" }, aspectPills(st),
              h("span", { class: "hint" }, `${look ? `${look}; ` : ""}${using.length} object${using.length === 1 ? "" : "s"}`
                + (changed ? `, ${changed} changed` : "")))),
          button(`Edit ${st.name}: its name and what it sets`, async () => { await this.app.editObjectStyle(st.id); render(); }, "Edit…"),
          button(`Delete ${st.name} (objects keep their look)`, () => { this.app.deleteObjectStyle(st.id); render(); }, "Delete"));
      });
      body.replaceChildren(
        all.length ? h("ul", { class: "swatch-list" }, ...rows)
          : h("p", {}, "No object styles yet. Select a line or shape, then New style from this object on its Style tab."),
        h("p", { class: "hint" }, "Objects using a style follow it, in what it sets (Edit… ticks what that is; the rest stays as "
          + "each object has it). To change a style, give one object the look you want and click Update the style to match on "
          + "its Style tab; objects you've changed by hand keep those changes."));
    };
    render();
    this.dialog("Object styles", body);
  },
  // A style's name and what it sets (its aspects), as tick boxes by group with each one's value:
  // when it's made (all ticked) and in Edit. Resolves {name, aspects: [keys]}, or null if cancelled
  objectStyleDialog({ title, name = "", look, aspects = null, edit = false }) {
    return new Promise((resolve) => {
      const nameId = `os-name-${Date.now()}`;
      const input = h("input", { type: "text", id: nameId, value: name, placeholder: "For example: Thin grey line, Highlight box",
        style: { width: "100%" } });
      const ok = h("button", { type: "button", class: "btn primary" }, "OK");
      const have = aspectsOf(look), boxes = new Map();
      const swatchName = (id) => (store.doc.swatches || []).find((x) => x.id === id)?.name || null;
      const none = h("p", { class: "hint os-none", role: "status" });
      const sync = () => {
        for (const g of groups) {
          const on = g.keys.filter((k) => boxes.get(k).checked).length;
          g.box.checked = on === g.keys.length;
          g.box.indeterminate = on > 0 && on < g.keys.length;
        }
        const any = [...boxes.values()].some((b) => b.checked);
        ok.disabled = !any;
        none.textContent = any ? "" : "Tick at least one thing for the style to set.";
      };
      const groups = ASPECT_GROUPS.map((g) => {
        const mine = have.filter((a) => a.group === g);
        if (!mine.length) return null;
        const gid = `${nameId}-${g.key}`;
        const box = h("input", { type: "checkbox", id: gid });
        box.addEventListener("change", () => { for (const a of mine) boxes.get(a.key).checked = box.checked; sync(); });
        const lines = mine.map((a) => {
          const id = `${nameId}-${a.key}`, colour = aspectColour(look, a.key);
          const cb = h("input", { type: "checkbox", id, "data-aspect": a.key, checked: aspects ? aspects.includes(a.key) : true });
          cb.addEventListener("change", sync);
          boxes.set(a.key, cb);
          const label = mine.length === 1 ? a.name : `${g.name} ${a.name.charAt(0).toLowerCase()}${a.name.slice(1)}`;
          return h("label", { class: "check-line os-aspect", for: id }, cb, h("span", { class: "visually-hidden" }, label),
            h("span", { "aria-hidden": "true" }, a.name),
            h("span", { class: "os-value" }, colour ? h("span", { class: "chip", style: { background: colour }, "aria-hidden": "true" }) : null,
              aspectValue(look, a.key, swatchName)));
        });
        const fs = h("fieldset", { class: "os-aspects" },
          h("legend", {}, h("label", { class: "check-line", for: gid }, box, groupIcon(g.key), h("span", {}, g.name))), ...lines);
        return { fs, box, keys: mine.map((a) => a.key) };
      }).filter(Boolean);
      const body = h("div", { class: "os-dialog" }, h("label", { for: nameId }, "Style name"), input,
        h("p", { class: "hint" }, "What the style sets: applying it changes only what's ticked; everything else stays as each "
          + "object has it." + (edit ? " Objects using the style take what you tick now; what you untick stays as they have it." : "")),
        ...groups.map((g) => g.fs), none);
      const dlg = this.dialog(title, body, [ok]);
      dlg.classList.add("os-aspects-dialog");
      sync();
      let answered = false;
      ok.addEventListener("click", () => {
        if (!input.value.trim() || ok.disabled) { input.focus(); return; }
        answered = true;
        resolve({ name: input.value.trim(), aspects: [...boxes].filter(([, b]) => b.checked).map(([k]) => k) });
        dlg.close();
      });
      input.addEventListener("keydown", (e) => { if (e.key === "Enter") { e.preventDefault(); ok.click(); } });
      dlg.addEventListener("close", () => { if (!answered) resolve(null); });
      input.focus();
      if (edit) input.select();
    });
  },
  // A question with a typed answer (null if cancelled)
  promptDialog(title, labelText, value = "", placeholder = "") {
    return new Promise((resolve) => {
      const id = `prompt-${Date.now()}`;
      const input = h("input", { type: "text", id, value, placeholder, style: { width: "100%" } });
      const ok = h("button", { type: "button", class: "btn primary" }, "OK");
      const dlg = this.dialog(title, h("div", {}, h("label", { for: id }, labelText), input), [ok]);
      let answered = false;
      ok.addEventListener("click", () => { answered = true; resolve(input.value.trim() || null); dlg.close(); });
      input.addEventListener("keydown", (e) => { if (e.key === "Enter") { e.preventDefault(); ok.click(); } });
      dlg.addEventListener("close", () => { if (!answered) resolve(null); });
      input.focus();
    });
  },

  // Colour vision side by side: the page as it is and with each preview, all at once, copied from
  // what the page shows now (never exported). Clicking one keeps previewing it on the page
  async visionDialog() {
    if (document.querySelector("dialog.cvd-dialog")) return;
    if (canvas.editing) canvas.commitEdit();
    await canvas.resolveNow();   // (objects still being drawn would be missing)
    const page = store.page(), aspect = page.width / page.height;
    const views = [["normal", "Normal vision", "as drawn"],
      ["deuteranopia", "Red-green: deuteranopia", "no green cones; the most common"],
      ["protanopia", "Red-green: protanopia", "no red cones"],
      ["tritanopia", "Blue-yellow: tritanopia", "no blue cones; rare"],
      ["greyscale", "Greyscale", "as printed in black and white"]];
    // As many to a row as shows them biggest in the window, with room for their names
    const GAP = 16, EDGE = 20, NAMES = 50;   // px between views, round a page inside its button, for its name
    const room = [Math.min(window.innerWidth - 32, 1600) - 48, window.innerHeight * 0.86 - 170];
    let cols = 1, w = 0;
    for (let c = 1; c <= views.length; c++) {
      const rows = Math.ceil(views.length / c);
      const cw = Math.min((room[0] - (c - 1) * GAP) / c - EDGE, ((room[1] - (rows - 1) * GAP) / rows - NAMES - EDGE) * aspect);
      if (cw > w) [cols, w] = [c, cw];
    }
    w = Math.max(80, Math.floor(w));
    // The page's objects as drawn, without what marks them on screen (isolation mode's fading, the
    // page's own preview). Ids go, so references to clips and gradients reach the page's own
    const objects = () => {
      const g = canvas.itemsLayer.cloneNode(true);
      g.removeAttribute("filter");
      for (const el of [g, ...g.querySelectorAll("*")]) {
        el.removeAttribute("id");
        el.removeAttribute("data-id");
        el.classList.remove("outside-scope");
      }
      return g;
    };
    let dlg = null;
    const view = ([mode, name, sub]) => {
      const svg = s("svg", { viewBox: `0 0 ${page.width} ${page.height}`, width: w, height: Math.round(w / aspect), "aria-hidden": "true" });
      const g = s("g");
      const values = visionMatrix(mode);
      if (values) {
        const id = `fa-cvd-side-${mode}`;
        const f = s("filter", { id, "color-interpolation-filters": "linearRGB", filterUnits: "userSpaceOnUse",
          x: 0, y: 0, width: page.width, height: page.height });
        f.append(s("feColorMatrix", { type: "matrix", values }));
        const defs = s("defs");
        defs.append(f);
        svg.append(defs);
        g.setAttribute("filter", `url(#${id})`);
      }
      g.append(s("rect", { width: page.width, height: page.height, fill: "#ffffff" }), objects());
      svg.append(g);
      const b = h("button", { type: "button", class: "cvd-view", "data-mode": mode,
        "aria-pressed": String((canvas.colourVision || "normal") === mode),
        "aria-label": mode === "normal" ? "Normal vision: no preview on the page" : `${name}, ${sub}: preview the page this way` },
      svg, h("span", { class: "cvd-view-name" }, name), h("span", { class: "cvd-view-sub" }, sub));
      b.addEventListener("click", () => { canvas.setColourVision(mode); dlg.close(); });
      return b;
    };
    const many = store.doc.pages.length > 1;
    dlg = this.dialog(`Colour vision side by side${many ? `: ${page.name}` : ""}`, h("div", {},
      h("div", { class: "cvd-views", style: { gridTemplateColumns: `repeat(${cols}, auto)` } }, ...views.map(view)),
      h("p", { class: "hint" }, "Each kind at full strength (Machado, Oliveira & Fernandes 2009), the strictest test: "
        + "colours that stay apart here stay apart for milder colour blindness too. Click one to keep previewing it on "
        + "the page. Nothing here changes the figure or its exports.")));
    dlg.classList.add("cvd-dialog");
  },

  // Command search (⌘⇧P, or ⌘/ as before): type a few letters to find any command, then Enter
  // runs it. labapp's web/cmdsearch.js, shared with prose: every command with its shortcut and
  // menu, its letters in order find it, the ones used lately on top (kept in the settings)
  commandSearch() {
    if (document.querySelector("dialog[open]:not(.labapp-cmdsearch)")) return null;
    const app = this.app, paths = menuPaths(app.menuSpec()), ticks = app.menuChecks();
    return openCommandSearch(document, {
      className: "command-search",
      items: () => Object.entries(app.commands).filter(([name, c]) => name !== "commandSearch" && !c.hidden?.())
        .map(([name, c]) => ({ id: name, label: c.label, name: c.label.split(": ")[0], aka: c.short ? [c.short] : [],
          keys: allKeys(c), words: c.search || "", path: paths[name] || [], checked: !!ticks[name] })),
      run: (it) => app.run(it.id),
      recent: () => app.prefs.command_recent || [],
      keep: (ids) => app.rememberUi({ command_recent: ids }),
    });
  },

  // Help > Report a Problem: a report file (versions, system, settings, the log's end; nothing of
  // the figures) saved on the Desktop, to attach to the problem form or an email
  problemDialog(formUrl) {
    const id = `problem-${Date.now()}`;
    const notes = h("textarea", { id, rows: 5, style: { width: "100%" },
      placeholder: "What you did, what you expected, and what happened instead" });
    const save = h("button", { type: "button", class: "btn primary" }, "Save Report");
    const dlg = this.dialog("Report a problem", h("div", {},
      h("p", {}, "mosaic saves a small report file on your Desktop to send along. It holds mosaic's version, your "
        + "operating system, your settings and the last messages mosaic logged."),
      h("p", { class: "hint" }, "It holds none of your figures, and no names of your files or folders. It's a ZIP you can open to check."),
      h("label", { for: id }, "What happened? (optional)"), notes), [save]);
    save.addEventListener("click", async () => {
      save.disabled = true;
      try {
        const got = await rpc("problem_report", notes.value);
        dlg.close();
        const form = h("button", { type: "button", class: "btn primary" }, "Open the Problem Form");
        const done = this.dialog("Report saved", h("div", {},
          h("p", {}, `${got.name} is in your ${got.folder}.`),
          h("p", {}, "Attach it to the problem form, or to an email to whoever gave you mosaic. A screenshot helps too.")), [form], "Done");
        form.addEventListener("click", () => { rpc("open_url", formUrl); done.close(); });
      } catch (err) {
        save.disabled = false;
        this.reportDialog("Couldn't save the report", [String(err.message || err)]);
      }
    });
  },

  reportDialog(title, lines) {
    this.dialog(title, h("ul", { class: "report" }, ...lines.map((l) => h("li", {}, l))));
  },

  // Choose among cards with a small picture each (a deck's slides; the deck dragged slides came
  // from), drawn one after another. Click picks one, Shift- or ⌘-click (Ctrl-click) several,
  // double-click picks one and goes; the arrow keys move, Space picks, Enter goes. Resolves to
  // the chosen cards' values in their order, or null.
  // {title, hint, label (the list's name), aspect (width / height of the pictures), one (pick
  // just one), all (an All slides button), verb(n) (the go button's words), cards: [{value,
  // label, sub, badge, thumb: () => Promise of a picture's URL}]}
  pickCards(opts) {
    return new Promise((resolve) => {
      const { cards } = opts, id = `pick-${Date.now()}`;
      let chosen = new Set(), focus = 0, anchor = 0, answered = false;
      const grid = h("ul", { class: "slide-grid", role: "listbox", tabindex: 0, "aria-label": opts.label,
        "aria-multiselectable": opts.one ? "false" : "true" });
      const lis = cards.map((c, i) => {
        const li = h("li", { role: "option", id: `${id}-${i}`, "aria-selected": "false" },
          h("span", { class: "slide-thumb-box", style: { aspectRatio: String(opts.aspect || 4 / 3) } },
            h("img", { class: "slide-thumb", alt: "", draggable: "false" })),
          h("span", { class: "slide-label" }, c.label, c.badge ? h("span", { class: "slide-badge" }, c.badge) : null),
          c.sub ? h("span", { class: "slide-sub", title: c.sub }, c.sub) : null);
        li.addEventListener("click", (e) => pick(i, e.shiftKey, e.metaKey || e.ctrlKey));
        li.addEventListener("dblclick", () => { chosen = new Set([i]); go(); });
        return li;
      });
      grid.append(...lis);
      const goBtn = h("button", { type: "button", class: "btn primary" }, opts.verb(0));
      const allBtn = opts.all && !opts.one ? h("button", { type: "button", class: "btn" }, "All slides") : null;
      const dlg = this.dialog(opts.title, h("div", {}, opts.hint ? h("p", { class: "hint" }, opts.hint) : null, grid),
        [allBtn, goBtn].filter(Boolean));
      dlg.classList.add("picker-dialog");
      const render = () => {
        lis.forEach((li, i) => {
          li.setAttribute("aria-selected", chosen.has(i) ? "true" : "false");
          li.classList.toggle("chosen", chosen.has(i));
          li.classList.toggle("focused", i === focus);
        });
        grid.setAttribute("aria-activedescendant", `${id}-${focus}`);
        goBtn.disabled = !chosen.size;
        goBtn.textContent = opts.verb(chosen.size);
      };
      const pick = (i, range, toggle) => {
        if (opts.one || (!range && !toggle)) chosen = new Set([i]);
        else if (range) {
          const [a, b] = [Math.min(anchor, i), Math.max(anchor, i)];
          if (!toggle) chosen = new Set();
          for (let k = a; k <= b; k++) chosen.add(k);
        } else if (chosen.has(i)) chosen.delete(i);
        else chosen.add(i);
        if (!range) anchor = i;
        focus = i;
        render();
        lis[i].scrollIntoView({ block: "nearest" });
      };
      const go = () => {
        if (!chosen.size) return;
        answered = true;
        resolve([...chosen].sort((a, b) => a - b).map((i) => cards[i].value));
        dlg.close();
      };
      grid.addEventListener("keydown", (e) => {
        const top = lis[0].offsetTop, cols = Math.max(1, lis.filter((li) => li.offsetTop === top).length);
        const step = { ArrowRight: 1, ArrowLeft: -1, ArrowDown: cols, ArrowUp: -cols }[e.key];
        const mod = e.metaKey || e.ctrlKey;
        if (step !== undefined || e.key === "Home" || e.key === "End") {
          e.preventDefault();
          const next = e.key === "Home" ? 0 : e.key === "End" ? cards.length - 1 : Math.min(Math.max(focus + step, 0), cards.length - 1);
          if (mod && !e.shiftKey) { focus = next; render(); lis[next].scrollIntoView({ block: "nearest" }); }   // ⌘ (Ctrl) + arrow: move without picking
          else pick(next, e.shiftKey, false);
        } else if (e.key === " ") {
          e.preventDefault();
          pick(focus, false, !opts.one);
        } else if (e.key === "Enter") {
          e.preventDefault();
          if (!chosen.size) chosen.add(focus);
          go();
        } else if (mod && e.key.toLowerCase() === "a" && !opts.one) {
          e.preventDefault();
          chosen = new Set(cards.map((_, i) => i));
          render();
        }
      });
      goBtn.addEventListener("click", go);
      allBtn?.addEventListener("click", () => { chosen = new Set(cards.map((_, i) => i)); render(); goBtn.focus(); });
      // Cancel, Escape or closing: nothing chosen (as soon as asked, not when the dialog's gone)
      const cancel = () => { if (!answered) { answered = true; resolve(null); } };
      dlg.querySelector("button[value=close]").addEventListener("click", cancel);
      dlg.addEventListener("cancel", cancel);
      dlg.addEventListener("close", cancel);
      render();
      grid.focus();
      // The pictures, one after another, while the dialog is open
      (async () => {
        for (let i = 0; i < cards.length && dlg.open; i++) {
          try {
            lis[i].querySelector("img").src = await cards[i].thumb();
            lis[i].classList.add("drawn");
          } catch { lis[i].classList.add("failed"); }
        }
      })();
    });
  },

  // A deck's slides to choose from (deck_slides): the chosen slide numbers, or null.
  // how: {verb: "Open" | "Add" | ..., where: words for where they'll go, e.g. "as pages after page 2"}
  slidePicker(deck, how) {
    const n = deck.slides.length;
    return this.pickCards({
      title: `${how.verb} slides from “${deck.name}”`,
      hint: `${n} slides${how.where ? `, to go ${how.where}` : ""}. Click a slide to choose it; Shift- or ${isMac ? "⌘" : "Ctrl"}-click to `
        + "choose several; double-click one to take just that slide.",
      label: `Slides in ${deck.name}`, aspect: deck.width / deck.height, all: true,
      verb: (k) => (k ? `${how.verb} ${k === n && n > 1 ? "all " : ""}${k} slide${k === 1 ? "" : "s"}` : how.verb),
      cards: deck.slides.map((s) => ({ value: s.n, label: `Slide ${s.n}`, sub: s.title, badge: s.hidden ? "Hidden" : "",
        thumb: () => rpc("deck_thumbnail", deck.key, s.n) })),
    });
  },

  // The document's file renamed (app.rename): its name without the extension, selected, and the
  // folder it's in (null: never saved, so Save… follows). rename(name) answers null when it's
  // done, or why not, which shows here to put right. Resolves true once renamed, false if cancelled
  renameDialog(current, ext, folder, rename) {
    return new Promise((resolve) => {
      const input = h("input", { type: "text", id: "rename-input", value: current, spellcheck: "false", autocomplete: "off",
        "aria-describedby": "rename-where rename-error" });
      const error = h("p", { class: "hint warn", id: "rename-error", role: "alert", hidden: true });
      const ok = h("button", { type: "button", class: "btn primary" }, folder ? "Rename" : "Save…");
      const home = (this.app.info.home || "").replace(/[\\/]$/, "");
      const where = folder && home && (folder === home || folder.startsWith(`${home}/`) || folder.startsWith(`${home}\\`))
        ? `~${folder.slice(home.length)}` : folder;
      const dlg = this.dialog(folder ? "Rename" : "Name and save", h("div", {},
        h("label", { for: "rename-input" }, "Name"),
        h("div", { class: "rename-row" }, input, h("span", { class: "rename-ext" }, ext)),
        h("p", { class: "hint", id: "rename-where" }, folder ? `In ${where}` : "Not saved yet: Save… asks where to keep it, with this name."),
        error), [ok]);
      let busy = false, done = false;
      ok.addEventListener("click", async () => {
        if (busy) return;
        busy = true;
        const why = await rename(input.value.trim());
        busy = false;
        if (why) {
          error.textContent = why;
          error.hidden = false;
          input.focus();
          return;
        }
        done = true;
        dlg.close();
        resolve(true);
      });
      input.addEventListener("keydown", (e) => { if (e.key === "Enter") { e.preventDefault(); ok.click(); } });
      input.addEventListener("input", () => { error.hidden = true; });
      dlg.addEventListener("close", () => { if (!done) resolve(false); });
      input.focus();
      input.select();
    });
  },
  pathDialog(title, placeholder, recent = []) {
    return new Promise((resolve) => {
      const input = h("input", { type: "text", id: "path-input", placeholder, style: { width: "100%" } });
      const ok = h("button", { type: "button", class: "btn primary" }, "OK");
      const dlg = this.dialog(title, h("div", {},
        h("label", { for: "path-input" }, "File path"), input,
        recent.length ? h("ul", { class: "recent" }, ...recent.map((r) => h("li", {}, button(`Open ${r}`, () => { input.value = r; }, r, "link")))) : null), [ok]);
      ok.addEventListener("click", () => { resolve(input.value.trim() || null); dlg.close(); });
      input.addEventListener("keydown", (e) => { if (e.key === "Enter") { e.preventDefault(); ok.click(); } });
      dlg.addEventListener("close", () => resolve(null));
      input.focus();
    });
  },
};
