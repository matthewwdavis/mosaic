// The properties panel: what's selected and every setting it has. All controls are real,
// labelled form fields grouped in fieldsets, so they work with the keyboard and screen readers.

import { rpc } from "./api.js";
// (a font field: type a name, or ▾ for every font; labapp's zoom box as a combo box)
import { makeComboBox, sameFont } from "../../labapp/zoombox.js";
import {
  angleOf, canvas, detachMoved, findDeep, groupTurn, lineAngle, pageGuides, pivotable, resizable, scaleTogether, shiftItem, sizeFactor,
  turnedFrame, withRegionLines,
} from "./canvas.js";
import { icon } from "./panels.js";
import { calloutSection } from "./calloutpanel.js";
import { CHOOSE_TIP, OPEN_TIP, SIDES_TIP, choicesOf } from "./fusecut.js";
import { refreshTabs, tabsSection } from "./tabpanel.js";
import { canTab, changeFrame, edgeOf, frameAlone, isTabbed } from "./tabs.js";
import { contextMenu } from "./contextmenu.js";
import { store } from "./store.js";
import { MIXED as MIXED_LOOK, common, fontChoices, lookOf, switchState } from "./textformat.js";
import { textRibbon } from "./textribbon.js";
import { linked, swatchById } from "./swatches.js";
import { colourTools, propOf } from "./colourtools.js";
import { applyToLabel, applyToParagraph, differs, labelDiffers } from "./textstyles.js";
import { UNIT_CHOICES, anchorFor, convert, convertLength, keepBar as keepScaleBar, measuredText, niceLength, pxPerPt, scaleText, setLabelSide } from "./scalebar.js";
import { DEFAULT_GAP } from "./gridlayout.js";
import { COLOURS_TIP, DASHES_TIP, DASH_LAYOUTS, LAYOUT_TIP, FILL_TIP, FILLS_TIP, FUSE_TIP, LINE_TIP, LINES_TIP, PERMANENT_TIP, ROUND_MAX, ROUND_SHAPE_TIP, ROUND_START, ROUND_TIP,
  asShape, dashesDiffer, fillsDiffer, fuseLook, fuseMembers, fusePicks, fusedAround, givesFill, givesLine, isLine, lineOf, linesDiffer, roundOf } from "./fuse.js";
import { measureGaps } from "./gaps.js";
import { copiesOf, scaleOf, symbolOf } from "./symbols.js";
import { aspectWords, differs as looksDiffer, setsAll, takes } from "./objectstyles.js";
import { CORNER_NAMES, asLabel, pageLabels, restyleLabels } from "./labels.js";
import { capPicture, dashPicture, fillPicture, headPicture, joinPicture, linePicture, outlinePicture, pathPicture, reachPicture,
  routePicture, shapePicture, stylePicture, zoomShapePicture } from "./pictures.js";
import { ZOOM_SHAPES, zoomShape } from "./zoom.js";
import { hiddenOf, liftedFrom } from "./liftedtext.js";
import { cropToSize, drawnShapePicture, resetCrop } from "./crop.js";
import { previousAdjustments } from "./reloadreset.js";
import { BY, BY_TIP, byOf, setBy, setShift, shiftOf } from "./wordplace.js";
import { STAR_LABELS, across, bracketStroke, followPValues, keepBar, labelRoom, pLabels, pStyle, plainOf, retext, setLabelKey, setPlainLabel,
  setQuickP, upgradeItems } from "./brackets.js";
import {
  UNIT_LABEL, announce, fmt, fromUnit, h, isCurved, isMac, itemLabel, itemsBBox, keepFieldKeys, lengthText, lineSamples, luminance,
  itemBBox, parseHex, shapeCatalog, shapeName, toUnit,
} from "./util.js";

// The file a picture's main copy was placed from, as stored (null: stored in the document only)
export const fileOf = (a) => a?.variants[a.primary]?.src || a?.variants[a.primary]?.src_rel || null;
export const DASHES = [["solid", "Solid"], ["sysDot", "Round dot"], ["sysDash", "Short dash"], ["dash", "Dash"],
  ["dashDot", "Dash dot"], ["lgDash", "Long dash"], ["lgDashDot", "Long dash dot"], ["lgDashDotDot", "Long dash dot dot"],
  ["dot", "Dot"]];
export const HEADS = [["none", "None"], ["triangle", "Triangle"], ["stealth", "Stealth"], ["arrow", "Open arrow"],
  ["oval", "Circle"], ["diamond", "Diamond"], ["bar", "Bar (inhibition)"], ["half", "Half arrow"], ["open_circle", "Open circle"],
  ["open_triangle", "Open triangle"]];
export const SIZES = [["xs", "Extra small"], ["sm", "Small"], ["med", "Medium"], ["lg", "Large"], ["xl", "Extra large"]];
const KIND_NAMES = { photo: "a photo", combination: "a photo with text or lines", line_art: "line art" };   // picturekind.py
// Symbols for the Text tab, with names for screen readers
const SYMBOLS = [["µ", "micro"], ["°", "degree"], ["±", "plus or minus"], ["×", "times"], ["÷", "divided by"], ["−", "minus"],
  ["≤", "less than or equal to"], ["≥", "greater than or equal to"], ["≈", "approximately"], ["≠", "not equal to"], ["∞", "infinity"],
  ["→", "right arrow"], ["←", "left arrow"], ["↑", "up arrow"], ["↓", "down arrow"], ["⇌", "equilibrium"], ["‰", "per mille"],
  ["′", "prime"], ["″", "double prime"], ["Å", "ångström"], ["·", "middle dot"], ["†", "dagger"], ["‡", "double dagger"], ["§", "section"]];
const GREEK = [..."αβγδεζηθικλμνξοπρστυφχψωΓΔΘΛΞΠΣΦΨΩ"].map((ch) => [ch, `Greek ${ch.toLowerCase() === ch ? "small" : "capital"} letter`]);
const DEFAULT_RUN = { font: "Helvetica", size: 6, bold: false, italic: false, color: "#000000", kern: true };
const ROUNDED_HEADS = ["triangle", "stealth", "arrow", "diamond", "open_triangle"];   // heads whose corners can be rounded
// What decides which outline choices look different on an object: its fill, its line, and
// whether that line goes all the way round an area (presets.encloses; a freeform's closed line)
function outlineKind(it) {
  const st = it.stroke, lined = !!st && (st.width ?? 1) > 0;
  const encloses = it.type === "shape" && (it.geom === "custom"
    ? (it.path?.subpaths || []).some((s) => s.stroke !== false && (s.cmds || []).some((c) => c[0] === "Z"))
    : !!shapeCatalog.shapes[it.geom]?.closed);
  return { filled: it.type === "shape" && !!it.fill, lined, dashed: lined && !!st.dash && st.dash !== "solid", encloses };
}
// The outline's Sides choices on this object: inside and outside of what has an inside, else the
// line's left and right as it goes from its start to its end (a line, an arc, an open curve)
function outlineSides(k) {
  if (k.filled || k.encloses) return [["outside", "Outside"], ["inside", "Inside"], ["both", "Both sides"]];
  return [["left", "Left side"], ["right", "Right side"], ["both", "Both sides"]];
}
const OUTLINE_GAPS = [["filled", "Filled"], ["empty", "Empty"]];
// An outline type as the Sides and Gaps it looks like on this object (resolve.with_outline).
// The first types, drawn underneath, show on both sides of a line with no fill to hide one
function outlineLook(type, k) {
  let t = type || "outside";
  if (/^(left|right)/.test(t)) return { sides: t.startsWith("left") ? "left" : "right", gaps: t.endsWith("_gaps") ? "empty" : "filled" };
  if (!k.filled && !k.encloses && /^(inside|outside_only)/.test(t)) t = t.endsWith("_gaps") ? "both" : "both_filled";
  let sides = t.startsWith("inside") ? "inside" : t.startsWith("both") ? "both" : "outside";
  let gaps = ["outside", "outside_only", "inside", "both_filled"].includes(t) ? "filled" : "empty";
  if (!k.filled && (t === "outside" || t === "outside_gaps")) [sides, gaps] = ["both", "empty"];
  return { sides, gaps };
}
// The type that keeps to the chosen Sides and Gaps, whatever the fill becomes later
function outlineType(sides, gaps) {
  if (sides === "left" || sides === "right") return gaps === "empty" ? `${sides}_gaps` : sides;
  if (sides === "inside") return gaps === "empty" ? "inside_gaps" : "inside";
  if (sides === "both") return gaps === "empty" ? "both" : "both_filled";
  return gaps === "empty" ? "outside_only_gaps" : "outside_only";
}
// Where a radial gradient starts: its centre as fractions of the shape's box
const CENTRES = [["middle", [0.5, 0.5], "The middle"], ["tl", [0, 0], "Top left corner"], ["tr", [1, 0], "Top right corner"],
  ["bl", [0, 1], "Bottom left corner"], ["br", [1, 1], "Bottom right corner"]];

// The gradient's colours along a bar, over a checkerboard so transparency shows
function gradientBar(g) {
  const css = (st) => {
    const c = parseHex(st.color) || "#000000";
    const [r, gg, b] = [1, 3, 5].map((i) => parseInt(c.slice(i, i + 2), 16));
    return `rgba(${r}, ${gg}, ${b}, ${st.opacity ?? 1}) ${fmt(st.pos * 100, 2)}%`;
  };
  return h("div", { class: "grad-bar", "aria-hidden": "true", style: {
    backgroundImage: `linear-gradient(90deg, ${g.stops.map(css).join(", ")}), repeating-conic-gradient(#c8c8c8 0 25%, #ffffff 0 50%)`,
    backgroundSize: "auto, 8px 8px" } });
}
// A new stop halfway across the widest gap between stops, its colour and transparency between theirs
function addGradientStop(gr) {
  let at = 0;
  for (let i = 1; i < gr.stops.length; i++) if (gr.stops[i].pos - gr.stops[i - 1].pos > gr.stops[at + 1].pos - gr.stops[at].pos) at = i - 1;
  const [a, b] = [gr.stops[at], gr.stops[at + 1]];
  const mix = (x, y) => Math.round((parseInt(x, 16) + parseInt(y, 16)) / 2).toString(16).padStart(2, "0");
  const [ca, cb] = [parseHex(a.color) || "#000000", parseHex(b.color) || "#ffffff"];
  const color = `#${[1, 3, 5].map((i) => mix(ca.slice(i, i + 2), cb.slice(i, i + 2))).join("")}`;
  gr.stops.splice(at + 1, 0, { pos: (a.pos + b.pos) / 2, color, opacity: ((a.opacity ?? 1) + (b.opacity ?? 1)) / 2 });
}
let fieldId = 0;

export const inspector = {
  init(root, app) {
    this.root = root;
    this.app = app;
    this.linkStatus = {};
    store.on((what, detail) => {
      if (what === "doc" && detail?.live) return this.refreshValues();
      if (["selection", "doc", "page", "saved"].includes(what)) this.schedule();
    });
    document.addEventListener("fa-areas", () => this.schedule());   // (an area fill's area lost or found again)
    document.addEventListener("fa-labelgap", () => this.schedule());   // (where a scale bar's letters are, from the engine)
    // While typing in the object shown, its Text section follows the words highlighted (or the
    // caret's look): drawn again when that look changes
    let queued = false;
    document.addEventListener("selectionchange", () => {
      if (queued || !canvas.editing || !this.textLook) return;
      queued = true;
      requestAnimationFrame(() => {
        queued = false;
        const t = canvas.editing && store.selection.includes(canvas.editing.id) ? textRibbon.target() : null;
        if (t && JSON.stringify(lookOf(textRibbon.look(t).runs)) !== this.textLook) this.schedule();
      });
    });
  },
  schedule() {
    if (this._raf) return;
    this._raf = requestAnimationFrame(() => { this._raf = null; this.render(); });
  },
  units() { return this.app.prefs.units || "cm"; },
  pageUnits() { return this.app.prefs.page_units || "mm"; },

  render() {
    if (!store.doc) return;
    // Don't rebuild under the user's fingers: a focused field keeps its edit
    const active = document.activeElement;
    if (active && this.root.contains(active) && active.matches("input[type=text], input[type=number], textarea")) {
      return this.refreshValues();
    }
    const sel = this.shown();
    this.textLook = null;   // (set again by a Text section)
    let parts;
    if (sel.length === 0) parts = this.pageSections();
    else if (sel.length === 1) parts = this.tabbed(kindKey(sel[0]), kindName(sel[0]), this.itemTabs(sel[0]), this.sizeStrip(sel[0]));
    else parts = this.tabbed("multi", `${sel.length} objects`, this.multiTabs(sel), this.multiStrip(sel));
    const at = this.root.scrollTop;
    this.root.replaceChildren(...parts.filter(Boolean));
    if (at && this.root.scrollTop !== at) this.root.scrollTop = at;   // (WebKit goes to the top as it's drawn again)
    if (this.toFuse && this.root.querySelector(".fuse-section .fuse-round")) this.showFuse();
    if (this.toCallout && this.root.querySelector(".callout-section")) this.showCallout();
    if (this.toTabs && this.root.querySelector(".tabs-section .tab-list")) this.showTabs();
  },
  // What it's for: the objects selected; the title tab in hand; a frame with title tabs as the frame it is, its line on
  // itself (a copy: edit() changes the frame)
  shown() {
    const tab = canvas.pickedTab(), sel = store.selected();
    return tab ? [tab.it] : sel.length === 1 && isTabbed(sel[0]) ? [frameAlone(sel[0])] : sel;
  },
  // Tabs (Arrange, Style, Text...) over folding sections, like PowerPoint's Format pane; the tab
  // last used for each kind of object opens next time. Above the tabs (strip), kept in view as
  // the panel scrolls: the object's position and size
  tabbed(kind, title, tabs, strip = null) {
    const remembered = (this.app.prefs.inspector_tabs || {})[kind] || DEFAULT_TAB[kind];
    let active = tabs.some(([key]) => key === remembered) ? remembered : tabs[0][0];
    const list = h("div", { class: "insp-tabs", role: "tablist", "aria-label": `${title}: properties` });
    const entries = tabs.map(([key, label, sections]) => {
      const tab = h("button", { type: "button", role: "tab", class: "insp-tab", id: `itab-${key}`, "aria-controls": `ipanel-${key}` }, label);
      const panel = h("div", { class: "insp-panel", role: "tabpanel", id: `ipanel-${key}`, "aria-labelledby": `itab-${key}` },
        ...sections.filter(Boolean));
      tab.addEventListener("click", () => { show(key); this.app.rememberUi({ inspector_tabs: { ...(this.app.prefs.inspector_tabs || {}), [kind]: key } }); });
      list.append(tab);
      return { key, tab, panel };
    });
    const show = (key) => {
      active = key;
      for (const e of entries) {
        e.tab.setAttribute("aria-selected", e.key === key ? "true" : "false");
        e.tab.tabIndex = e.key === key ? 0 : -1;
        e.panel.hidden = e.key !== key;
      }
    };
    list.addEventListener("keydown", (e) => {
      const i = entries.findIndex((x) => x.key === active);
      const j = { ArrowLeft: i - 1, ArrowRight: i + 1, Home: 0, End: entries.length - 1 }[e.key];
      if (j === undefined) return;
      e.preventDefault();
      e.stopPropagation();
      entries[(j + entries.length) % entries.length].tab.click();
      entries.find((x) => x.key === active).tab.focus();
    });
    show(active);
    const now = this.app.fuseNow(), fuse = this.fuseField(now);
    const head = strip || fuse || entries.length > 1 ? h("div", { class: "insp-head labapp-pane-head" }, strip, fuse, entries.length > 1 ? list : null) : null;
    return [h("p", { class: "insp-kind" }, title), head, ...entries.map((e) => e.panel), kind === "titletab" ? null : tabsSection(this.app), calloutSection(this.app), this.fuseSection(now)];
  },
  // Fuse outlines (fuse.js), above the tabs so it's in view whatever tab is open: for several lines,
  // arrows and shapes, a group of them, or one of them in a group that has it on. Ticked, it opens
  // the Fuse panel under the tabs' and goes to it
  fuseField(now) {
    if (!now) return null;
    const box = checkField("Fuse outlines", now.on, (on) => { this.toFuse = on; this.app.fuseOutlines(on); }, { mixed: now.mixed });
    tip(box, "Fuse outlines", FUSE_TIP);
    return h("div", { class: "insp-strip fuse-strip" }, box);
  },
  showFuse() { this.toFuse = false; this.showPanel(".fuse-section", "Fuse"); },
  showCallout() { this.toCallout = false; this.showPanel(".callout-section", "Callout"); },   // (a callout just made)
  showTabs() { this.toTabs = false; this.root.querySelector("#itab-titletab")?.click(); this.showPanel(".tabs-section", "Title tabs"); },   // (a title tab just made)
  // One of the panels under the tabs', opened and scrolled to
  showPanel(which, title) {
    const panel = this.root.querySelector(which), head = this.root.querySelector(".insp-head");
    panel.open = true;
    const folded = this.app.prefs.inspector_closed || [];   // (remembered so now: drawn again before it says it opened, it would fold)
    if (folded.includes(title)) this.app.rememberUi({ inspector_closed: folded.filter((t) => t !== title) });
    panel.style.scrollMarginTop = `${head?.offsetHeight || 0}px`;
    panel.scrollIntoView({ block: "start" });
  },
  // The Fuse panel, under whichever tab is open: whose look the merged outline has, the lines'
  // colours, the corners where they meet, and what to do with it
  fuseSection(now) {
    if (!now) return null;
    const kids = now.on ? this.fuseSettings(now) : [h("p", { class: "hint" }, `Tick Fuse outlines, above, to draw ${now.mixed ? "all of them" : "these"} as one, `
      + "with a single outline round them. They stay separate objects, and the settings for it come here.")];
    if (this.app.styleClipboard?.fuse?.on && (now.on || !now.loose)) kids.push(h("div", { class: "button-row" }, this.pasteFuseButton()));
    const panel = section("Fuse", kids);
    panel.classList.add("fuse-section");
    return panel;
  },
  pasteFuseButton() {
    return tip(button("Paste look", () => this.app.pasteFuse(), "Paste look"), "Paste look",
      "Gives the group the fused look and settings last copied. Paste style does it too");
  },
  fuseSettings(now) {
    const app = this.app, { groups } = now, one = groups.length === 1 ? groups[0] : null, kids = [];
    const { edge, fill, open, solid } = now.look, colours = groups.map((g) => !!g.fuse_colors), own = colours.every(Boolean);
    const name = (it) => itemLabel(it, store.doc);
    const look = !edge ? `the fill of ${name(fill)}` : edge === fill ? `the fill and line of ${name(edge)}`
      : fill ? `the line of ${name(edge)} and the fill of ${name(fill)}` : `the look of ${name(edge)}`;
    kids.push(h("p", { class: "hint fuse-look" }, `${one ? `Drawn as one, with ${look}.` : `${groups.length} groups, each drawn as one.`} `
      + `${!one ? "" : open ? "Shapes with no fill stay open. " : solid && !own ? "Lines stay solid, in its line's colour. " : ""}`));
    // Whose look: one group's at a time, as the objects to choose from are its own
    if (one) kids.push(...this.fuseLookFields(one));
    const lines = groups.some((g) => fuseMembers(g.items).some(isLine));
    if (lines) {
      kids.push(tip(checkField("Keep each line's colour", own, (on) => app.fuseColours(on), { mixed: !own && colours.some(Boolean) }),
        "Keep each line's colour", COLOURS_TIP));
    }
    // Each shape's own dashes: for objects dashed differently (or a group that has it), and how they go
    const dashes = groups.map((g) => !!g.fuse_dashes), kept = dashes.every(Boolean);
    if (groups.some((g) => g.fuse_dashes || dashesDiffer(fuseMembers(g.items)))) {
      kids.push(tip(checkField("Keep each line's dashes", kept, (on) => app.fuseDashes(on), { mixed: !kept && dashes.some(Boolean) }),
        "Keep each line's dashes", DASHES_TIP));
      if (dashes.some(Boolean)) {
        const modes = new Set(groups.filter((g) => g.fuse_dashes).map((g) => (g.fuse_dashes === "joins" ? "joins" : "true")));
        kids.push(tip(selectField("Dashes", [...modes][0], DASH_LAYOUTS, (v) => app.fuseDashLayout(v), { mixed: modes.size > 1 }), "Dashes", LAYOUT_TIP));
      }
    }
    // Each shape's own line and fill: for shapes whose lines, or fills, differ (or a group that has it)
    for (const [key, text, differ, desc] of [["fuse_lines", "Keep each shape's line", linesDiffer, LINES_TIP], ["fuse_fills", "Keep each shape's fill", fillsDiffer, FILLS_TIP]]) {
      const on = groups.map((g) => !!g[key]), all = on.every(Boolean);
      if (groups.some((g) => g[key] || differ(fuseMembers(g.items)))) kids.push(tip(checkField(text, all, (v) => app.fuseOwn(key, v), { mixed: !all && on.some(Boolean) }), text, desc));
    }
    // The corners where they meet, sharp unless this is ticked, with its radius beside it
    kids.push(this.roundField(groups.map(roundOf), (on, r) => app.roundJoins(on, r), ROUND_TIP));
    if (one) kids.push(...this.fuseLeaveFields(one));
    kids.push(h("div", { class: "button-row" },
      tip(button("Copy look", () => app.copyFuse(), "Copy look"), "Copy look",
        "Copies this group's fused look and settings: its line and fill, its lines' look, whether they keep their colours, and Round joins. "
        + "Paste look, or Paste style, gives them to other groups"),
      tip(button("Paint look", () => app.copyFuse(true), "Paint look"), "Paint look",
        "Copies this group's fused look and settings, then gives them to the next group clicked on the page. Escape stops")));
    kids.push(h("div", { class: "button-row" }, tip(button("Make permanent", () => app.run("fusePermanent"), "Make permanent"), "Make permanent", PERMANENT_TIP)));
    return kids;
  },
  // Leaving out parts of the line round them (fusecut.js): each closed object's sides as they are on the page, and
  // the part between lines that come to it from one thing; choosing any part on the page; and all of it back
  fuseLeaveFields(g) {
    const app = this.app, c = choicesOf(g), picking = canvas.fuseCutting?.id === g.id, out = [];
    if (!c) return [h("p", { class: "hint fuse-leave-wait" }, "Leave out lines…")];
    for (const m of c.members) {
      const parts = [];
      if (m.sides.length) {
        const buttons = m.sides.map((x) => {
          const b = button(x.side, () => app.fuseLeaveOut(g.id, { side: [m.id, x.own, x.state === "on"] }, x.state === "on" ? "Leave out a side" : "Put a side back"), x.side);
          b.classList.add("toggle");
          b.setAttribute("aria-pressed", x.state === "mixed" ? "mixed" : x.state === "on" ? "true" : "false");
          return tip(b, x.side, x.state === "mixed" ? "Part of this side is left out: click to draw all of it" : x.state === "on" ? "This side is drawn: click to leave it out" : "This side is left out: click to draw it");
        });
        parts.push(tip(h("div", { class: "field callout-sides fuse-sides", role: "group", "aria-label": `${m.name}: sides drawn` }, h("span", { class: "label" }, "Sides drawn"),
          h("div", { class: "button-row" }, ...buttons)), "Sides drawn", SIDES_TIP));
      }
      if (m.open) {
        parts.push(tip(checkField("Open between the lines", m.open === "on", (on) => app.fuseLeaveOut(g.id, { open: [m.id, on] }, on ? "Open between the lines" : "Close between the lines"),
          { mixed: m.open === "mixed" }), "Open between the lines", OPEN_TIP));
      }
      if (parts.length) out.push(h("div", { class: "fuse-member", "data-member": m.id }, h("p", { class: "fuse-member-name" }, m.name), ...parts));
    }
    const some = (g.fuse_hide || []).length > 0;
    out.push(h("div", { class: "button-row fuse-leave-buttons" }, tip(button(picking ? "Done choosing" : "Choose on the page", () => app.fuseCut()), "Choose on the page", CHOOSE_TIP),
      some ? tip(button("Show all lines", () => app.fuseAllLines(g.id), "Show all lines"), "Show all lines", "Draws the whole line round them again") : null));
    return [h("p", { class: "fuse-leave-head" }, "Leave out lines"), ...out];
  },
  // Line from and Fill from: the group's objects, front first; pointed at, each is shown on the page
  fuseLookFields(g) {
    const all = fuseMembers(g.items), parts = [...all].reverse(), auto = fuseLook(all), picks = fusePicks(g, all);
    const names = parts.map((it) => itemLabel(it, store.doc));
    const named = (i) => (names.filter((n) => n === names[i]).length > 1 ? `${names[i]} (${names.slice(0, i + 1).filter((n) => n === names[i]).length})` : names[i]);
    const field = (label, what, gives, now, usual, tipText) => {
      const seen = (it) => () => canvas.peek(it?.id || null);
      // (a picture by its border, as the shape it fuses as)
      const options = [{ value: "", label: "Automatic", picture: () => (usual ? stylePicture(asShape(usual), null) : null), over: seen(usual) },
        ...parts.map((it, i) => ({ value: it.id, label: named(i), picture: () => stylePicture(asShape(it), null), over: seen(it),
          disabled: gives(it) ? null : what === "fill" && isLine(it) ? "a line has no fill to give" : `no ${what}` }))];
      return tip(pictureField(label, now?.id || "", options, (id) => this.app.fuseLookFrom(what, id), { closed: () => canvas.peek(null) }), label, tipText);
    };
    return [field("Line from", "line", givesLine, picks.line, auto.edge, LINE_TIP),
      ...(auto.fill ? [field("Fill from", "fill", givesFill, picks.fill, auto.fill, FILL_TIP)] : [])];
  },
  // Round joins and its radius, on one row. radii: the objects' now (0: off); set(on, radius)
  roundField(radii, set, tipText) {
    const all = radii.every(Boolean), some = radii.some(Boolean);
    const tick = checkField("Round joins", all, (on) => set(on), { mixed: some && !all });
    const radius = numField("Radius", radii.find(Boolean) || this.app.prefs.fuse_round || ROUND_START, "pt", (v) => set(true, v),
      { min: 0.1, max: ROUND_MAX, step: 0.5, mixed: some && new Set(radii).size > 1 });
    radius.classList.add("fuse-radius");
    radius.querySelector("label").remove();   // (the tick box's words name it too, so both fit a narrow panel whole)
    radius.querySelector("input").setAttribute("aria-label", "Radius of the round joins");
    if (!some) radius.querySelector("input").disabled = true;
    return h("div", { class: "fuse-round" }, tip(tick, "Round joins", tipText), tip(radius, "Round joins", tipText));
  },
  // During drags only the numbers change
  refreshValues() {
    const sel = store.selected();
    if (!sel.length) return;
    refreshTabs(this.root, this.app);
    // (several objects: their outline's, as their strip shows it)
    const one = sel.length === 1 ? sel[0] : { type: "group", items: resizable(sel) };
    for (const input of this.root.querySelectorAll("[data-bind]")) {
      if (input === document.activeElement) continue;
      const v = this.bound(one, input.dataset.bind);
      if (v !== undefined) input.value = v;
    }
    const reset = this.root.querySelector(".reset-angle");
    if (reset) reset.disabled = !one.rot || !!one.locked;
  },
  bound(it, key) {
    const u = this.units();
    if (key === "rot") return fmt(it.rot || 0, 2);
    if (key === "angle") return fmt(lineAngle(it), 2);
    if (key === "gap") return it.gap == null ? undefined : fmt(it.gap, 2);
    if (it.frame && "xywh".includes(key)) return fmt(toUnit(it.frame["xywh".indexOf(key)], u), digits(u));
    if (it.type === "group" && "xywh".includes(key)) {
      return fmt(toUnit(groupFrame(it)["xywh".indexOf(key)], u), digits(u));
    }
    const m = it.points && /^p(\d+)([xy])$/.exec(key);
    if (m && it.points[Number(m[1])]) return fmt(toUnit(it.points[Number(m[1])][m[2] === "x" ? 0 : 1], u), digits(u));
    return undefined;
  },

  // Editing helpers --------------------------------------------------------------------

  edit(label, fn) {
    const tab = canvas.pickedTab(), ids = tab ? [tab.it.id] : [...store.selection];
    store.update(label, (doc) => {
      for (const id of ids) {
        const it = findDeep(doc.pages[store.pageIndex].items, id);
        if (!it) continue;
        const lined = it.stroke || it.outline;
        if (isTabbed(it)) changeFrame(it, (x) => fn(x, doc)); else fn(it, doc);
        if (it.tab?.join === false && lined && !it.stroke && !it.outline) it.tab.line = {};   // (its line taken off)
      }
    });
  },
  editPage(label, fn) { store.update(label, (doc) => fn(doc.pages[store.pageIndex], doc)); },

  // Page -------------------------------------------------------------------------------

  // A page length given in millimetres, in the units page sizes are shown in ("210 mm")
  pageLength(mm) {
    const pu = this.pageUnits();
    return `${fmt(toUnit(mm * MM_PT, pu), 1)} ${UNIT_LABEL[pu]}`;
  },
  // The current page as a standard size, or as a journal's figure type (a journal on its own: its
  // widest type, which most multi-panel figures need); from the Page panel and the Size menu
  setStandardSize(name) {
    const s = (this.app.info.standard_sizes || []).find((x) => x.name === name);
    if (!s) return;
    this.editPage(`${name} page`, (p) => { p.width = s.width_mm * MM_PT; p.height = s.height_mm * MM_PT; p.preset = { standard: name }; });
    canvas.fit();
    announce(`Page is now ${name}, ${this.pageLength(s.width_mm)} by ${this.pageLength(s.height_mm)}`);
  },
  setJournalSize(jname, tname) {
    const j = (this.app.info.journals || []).find((x) => x.name === jname);
    if (!j) { this.editPage("No journal size", (p) => { delete p.preset; }); return; }
    // A journal that takes any size (bioRxiv) chosen on its own: a page within its text area keeps its size
    const page = store.page();
    if (!tname && j.any_width && page.width <= widestOf(j) * MM_PT + 0.05 * MM_PT && page.height <= j.depth_mm * MM_PT + 0.05 * MM_PT) {
      let kept = 0;
      this.editPage(`${j.name} page`, (p) => {
        const was = pageLabels(p, this.app.info.journals);
        p.preset = journalPreset(j, p.width);
        if (j.labels) kept = restyleLabels(p.items, was, j.labels);
        followPValues(p.items, pStyle(p, this.app.info, store.doc));   // (quick-set p-values as it writes them)
      });
      announce(`Page is now a ${j.name} figure, kept at ${this.pageLength(page.width / MM_PT)} by ${this.pageLength(page.height / MM_PT)}`
        + (kept ? `; ${kept} panel label${kept === 1 ? "" : "s"} in ${j.name}'s style` : ""));
      return;
    }
    const t = j.types.find((x) => x.name === tname) || j.types.reduce((a, b) => (b.width_mm > a.width_mm ? b : a));
    let restyled = 0;
    this.editPage(`${j.name} ${t.name.toLowerCase()} page`, (p) => {
      // The page's panel labels take the journal's look (labels.js), in the same undo step
      const was = pageLabels(p, this.app.info.journals);
      p.width = t.width_mm * MM_PT;
      p.height = j.depth_mm * MM_PT;
      p.preset = { journal: j.name, type: t.name };
      if (j.labels) restyled = restyleLabels(p.items, was, j.labels);
      followPValues(p.items, pStyle(p, this.app.info, store.doc));   // (quick-set p-values as it writes them)
    });
    canvas.fit();
    announce(`Page is now a ${j.name} ${t.name.toLowerCase()} figure, ${this.pageLength(t.width_mm)} wide and ${this.pageLength(j.depth_mm)} deep`
      + (restyled ? `; ${restyled} panel label${restyled === 1 ? "" : "s"} in ${j.name}'s style` : ""));
  },
  // A width typed in: the page leaves its journal size, except for a journal that takes any width
  // (bioRxiv), which it stays with (Check says when it's wider than the journal's text area)
  setPageWidth(v) {
    const j = journalOf(store.page(), this.app.info);
    this.editPage("Page width", (p) => {
      p.width = Math.max(v, 1);
      if (j?.any_width) p.preset = journalPreset(j, p.width); else delete p.preset;
    });
  },
  setPageHeight(v) {
    this.editPage("Page height", (p) => {
      p.height = Math.max(v, 1);
      if (p.preset?.standard) delete p.preset;   // a journal figure may be shorter than the full depth
    });
  },
  swapPage() { this.editPage("Rotate page", (p) => { [p.width, p.height] = [p.height, p.width]; delete p.preset; }); },

  pageSections() {
    const page = store.page();
    const pu = this.pageUnits();
    const { standard, journal, type } = pagePreset(page, this.app.info);
    const journals = this.app.info.journals || [];
    const len = (mm) => this.pageLength(mm);
    return [
      section("Page", [
        textField("Name", page.name, (v) => this.editPage("Rename page", (p) => { p.name = v || p.name; })),
        selectField("Standard size", standard ? standard.name : "",
          [["", journal ? "—" : "Custom size"], ...standardOptions(this.app.info.standard_sizes, len)],
          (v) => this.setStandardSize(v)),
        selectField("Journal", journal ? journal.name : "", [["", "None"], ...journalOptions(journals)],
          (v) => this.setJournalSize(v)),
        selectField("Figure type", type ? type.name : "",
          journal ? [...(journal.any_width ? [["", `Any size up to ${len(widestOf(journal))} × ${len(journal.depth_mm)}`]] : []),
            ...journal.types.map((t) => [t.name, `${t.name} — ${len(t.width_mm)} wide`])] : [["", "Choose a journal first"]],
          (v) => v && this.setJournalSize(journal.name, v), { disabled: !journal }),
        journal ? h("p", { class: "hint" }, `${journal.name}: ${journal.note} Source: ${journal.source}.`) : null,
        journal ? this.journalRules(journal) : null,
        row(numField("Width", page.width, pu, (v) => this.setPageWidth(v), { min: 1 }),
          numField("Height", page.height, pu, (v) => this.setPageHeight(v), { min: 1 })),
        h("div", { class: "button-row" },
          button("Swap width and height", () => this.swapPage(), "⟲"),
          button(journal ? "Fit the page height to the content (keeps the column width)" : "Fit page to content",
            () => this.app.run("fitPage"), "Fit to content")),
        radioField("Background", page.background ? "white" : "none", [["none", "Transparent"], ["white", "White"]],
          (v) => this.editPage("Background", (p) => { p.background = v === "white" ? "#ffffff" : null; })),
        // What the figure shows, in words, for readers who can't see it: it goes into the SVG and
        // PDF exports, and a manuscript written in prose puts it in its accessible PDF
        textArea("Description (alt text)", page.alt || "", (v) => this.editPage("Describe the figure", (p) => {
          if (v) p.alt = v; else delete p.alt;
        })),
        h("p", { class: "hint" }, "What the figure shows, in a sentence or two, for readers using a screen reader. "
          + "Saved in the SVG and PDF exports."),
      ]),
      this.guidesSection(),
      section("Document", [
        textField("Title", store.doc.meta?.title || "", (v) => store.update("Rename document", (d) => { d.meta.title = v; })),
        h("p", { class: "hint" }, `${store.doc.pages.length} page${store.doc.pages.length === 1 ? "" : "s"} · `
          + `${Object.keys(store.doc.assets).length} placed file${Object.keys(store.doc.assets).length === 1 ? "" : "s"}`),
      ]),
      h("p", { class: "hint" }, "Drop figure files (PDF, SVG, PNG, JPEG, TIFF) onto the page to place them at true size. "
        + "Hold Option (Alt) while dropping to store a copy without linking to the file."),
    ];
  },

  // This page's guides, to add, place exactly and remove without a pointer
  guidesSection() {
    const page = store.page(), u = this.units();
    const g = { x: page.guides?.x || [], y: page.guides?.y || [] };
    // Listed in order of position; each keeps its place in the page's list for editing
    const sorted = (axis) => g[axis].map((v, i) => ({ v, i })).sort((a, b) => a.v - b.v);
    const rows = (axis, name) => sorted(axis).map(({ v, i }, n) => h("div", { class: "guide-row" },
      numField(`${name} ${n + 1}`, v, u, (nv) => this.editPage("Move guide", (p) => { pageGuides(p)[axis][i] = nv; })),
      button(`Remove ${name.toLowerCase()} ${n + 1}`, () => this.editPage("Remove guide", (p) => { pageGuides(p)[axis].splice(i, 1); }),
        "Remove", "small")));
    // A new guide goes through the middle of the page, ready for its position to be typed
    const add = (axis, name) => () => {
      this.editPage("Add guide", (p) => { pageGuides(p)[axis].push(axis === "x" ? p.width / 2 : p.height / 2); });
      const list = store.page().guides[axis];
      const n = list.map((v, i) => ({ v, i })).sort((a, b) => a.v - b.v).findIndex((o) => o.i === list.length - 1) + 1;
      this.render();
      const l = [...this.root.querySelectorAll("label")].find((x) => x.textContent === `${name} ${n}`);
      const input = l && document.getElementById(l.htmlFor);
      if (input) { input.focus(); input.select(); }
      announce(`Added ${name.toLowerCase()} ${n} through the middle of the page; type its position`);
    };
    const total = g.x.length + g.y.length;
    const hidden = this.app.prefs.show_guides === false;
    return section("Guides", [
      g.x.length ? h("p", { class: "hint" }, "Vertical guides, from the left edge of the page:") : null,
      ...rows("x", "Vertical guide"),
      g.y.length ? h("p", { class: "hint" }, "Horizontal guides, from the top edge:") : null,
      ...rows("y", "Horizontal guide"),
      h("div", { class: "button-row" },
        button("Add a vertical guide down the middle of the page", add("x", "Vertical guide"), "Add vertical"),
        button("Add a horizontal guide across the middle of the page", add("y", "Horizontal guide"), "Add horizontal"),
        total ? button("Remove every guide from this page", () => canvas.removeAllGuides(), "Remove all") : null),
      h("p", { class: "hint" }, canvas.preview
        ? `Preview hides guides (${this.app.commands.togglePreview.keys} turns it off), and hidden guides don't snap.`
        : hidden
        ? `Guides are hidden (${this.app.commands.toggleGuides.keys} shows them), and hidden guides don't snap.`
        : "Or click a ruler to put a guide at that spot, or drag one out onto the page. To remove one, right-click it "
          + "(or its mark on the ruler), or drag it back onto the ruler."),
    ]);
  },

  // One item -----------------------------------------------------------------------------

  // [key, tab name, sections] for one object
  itemTabs(it) {
    if (it.tab) {
      return [["titletab", "Tab", [tabsSection(this.app)]], ["style", "Style", [this.fillSection(it), ...(it.tab.join === false ? [this.strokeSection(it), this.outlineSection(it)]
        : [section("Line", [h("p", { class: "hint" }, "The frame’s line goes round them both. For a line of its own, clear One outline with the frame, under Tab.")])])]], ["text", "Text", [this.textSection(it)]]];
    }
    const arrange = ["arrange", "Arrange", [this.objectSection(it), this.arrangeSection(it), ...this.alignSections(1)]];
    if (it.lifted && liftedFrom(it)) arrange[2].splice(1, 0, this.liftedSection(it));
    if (it.type === "picture" && it.equation) {
      return [arrange, ["picture", "Equation", [this.equationSection(it), this.borderSection(it), this.borderOutlineSection(it)]]];
    }
    if (it.type === "picture") {
      return [arrange, ["picture", "Picture", [this.pictureSection(it), this.plotTextSection(it), this.borderSection(it),
        this.borderOutlineSection(it), it.inset ? this.insetSection(it) : null, this.scaleSection(it)]]];
    }
    if (it.type === "scalebar") return [["arrange", "Arrange", [this.objectSection(it), ...this.alignSections(1)]],
      ["scalebar", "Scale bar", [this.scalebarSection(it), this.figureOutlineSection(it)]]];
    if (it.type === "bracket") {
      return [arrange, ["bracket", "Bracket", [this.bracketSection(it), this.bracketLineSection(it), this.figureOutlineSection(it)]]];
    }
    if (it.type === "symbol") {
      arrange[2].push(this.symbolSection(it));
      return [arrange];
    }
    if (it.type === "line") {
      arrange[2].splice(2, 0, this.linkSection(it));
      return [arrange, ["style", "Style", [this.objectStyleSection(it), this.strokeSection(it), this.endsSection(it), this.outlineSection(it)]]];
    }
    if (it.geom === "region") {
      // Its shape comes from its lines and shapes: no position or size of its own to type
      const n = it.region?.items?.length || 0;
      // (its lines no longer enclose an area: said on both tabs, as it opens on Style)
      const lost = () => (canvas.areaLost(it.id) ? h("p", { class: "hint warn area-lost-note" }, `Its ${n} line${n === 1 ? "" : "s"} `
        + `and shape${n === 1 ? "" : "s"} don't enclose an area any more, so there's nothing to fill: the dashed outline is where it `
        + "was. Join the gap again (an end within 3.5 pt of a line closes it) and the fill comes back; Undo also brings it back.") : null);
      const fillArrange = ["arrange", "Arrange", [this.objectSection(it), section("Area fill", [lost(),
        h("p", { class: "hint" }, `It fills the space ${n} line${n === 1 ? "" : "s"} and shape${n === 1 ? "" : "s"} enclose, and follows them `
          + "when they move or change shape. Dragging it moves them all."),
        button("Make it an ordinary shape that stays put when the lines move", () => this.app.detachArea(), "Make an ordinary shape")])]];
      return [fillArrange, ["style", "Style", [lost(), this.objectStyleSection(it), this.fillSection(it), this.outlineSection(it)]]];
    }
    if (it.type === "group" && it.clip) {
      arrange[2].push(section("Clipping mask", [
        h("p", { class: "hint" }, `Its top shape clips the ${it.items.length - 1} object${it.items.length === 2 ? "" : "s"} under it. `
          + "Double-click it (or press Enter) to move them within the shape, or to change the shape."),
        button("Release the clipping mask: separate the shape and what it clips", () => this.app.run("releaseClipMask"), "Release")]));
      return [arrange, this.lookTab([it])].filter(Boolean);
    }
    if (it.type === "group" && it.grid) {
      arrange[2].push(this.gridSection(it));
      return [arrange, this.lookTab([it])].filter(Boolean);
    }
    if (it.type === "group") {
      arrange[2].push(section("Group", [
        h("p", { class: "hint" }, `${it.items.length} objects. Double-click it to edit them inside it, or Ungroup `
          + `(${this.app.mod}Shift+G) to separate them.`),
        button("Ungroup", () => this.app.run("ungroup"), "Ungroup")]));
      return [arrange, this.lookTab([it])].filter(Boolean);
    }
    if (it.zoom) arrange[2].push(this.zoomBoxSection(it));
    if (it.textbox) arrange[2].splice(2, 0, this.labelSection(it));
    const boxed = !it.textbox || it.fill || it.stroke;
    const style = ["style", "Style", [
      this.objectStyleSection(it),
      it.textbox ? null : this.geometrySection(it),
      boxed ? this.fillSection(it) : null,
      this.strokeSection(it),
      (shapeCatalog.shapes[it.geom]?.open || it.geom === "custom") && it.stroke ? this.endsSection(it) : null,
      boxed ? this.outlineSection(it) : null]];
    const text = it.text || it.textbox ? ["text", "Text", [this.textSection(it)]] : null;
    return [arrange, style, text].filter(Boolean);
  },
  // Where a line's ends are attached, and a way to let go
  linkSection(it) {
    const row = (key, name) => {
      const link = it[key];
      return h("div", { class: "link-row" },
        h("span", {}, `${name}: ${link ? `attached to ${canvas.siteLabel(link)}` : "not attached"}`),
        link ? button(`Detach the ${name.toLowerCase()}`, () => this.edit("Detach", (x) => { delete x[key]; }), "Detach", "small") : null);
    };
    const route = pictureField("Route", it.route === "elbow" ? "elbow" : "straight",
      [["straight", it.points.length > 2 ? "Through its points" : "Straight"], ["elbow", "Elbow: level and upright stretches"]]
        .map(([value, label]) => ({ value, label, picture: () => routePicture(value) })), (v) => this.app.setRoute(v));
    return section("Connections", [row("start_link", "Start"), row("end_link", "End"), route,
      h("p", { class: "hint" }, "Drag an end onto a corner, the middle of a side, or a dash of another object to attach it; "
        + `it then follows that object. Hold ${this.app.mod.replace("+", "")} to drop an end without attaching.`
        + (it.route === "elbow" ? " An elbow leaves and reaches attached objects square to their sides; drag the handle on its "
          + "middle stretch to move that stretch." : ""))]);
  },
  // Its object style (objectstyles.js): which, whether this object differs from it, and making one
  objectStyleSection(it) {
    const styles = store.doc.object_styles || [], st = styles.find((x) => x.id === it.object_style);
    const kids = [pictureField("Object style", st ? st.id : "", [{ value: "", label: "None", picture: () => stylePicture(it, null) },
      ...styles.map((x) => ({ value: x.id, label: x.name, picture: () => stylePicture(it, x) }))], (v) => this.app.useObjectStyle(v))];
    if (st && !setsAll(st)) kids.push(h("p", { class: "hint os-sets" }, `${st.name} sets only the ${aspectWords(st)}; the rest is this object's own.`));
    if (st && looksDiffer(it, st)) {
      kids.push(h("p", { class: "hint" }, `This object differs from ${st.name}.`), h("div", { class: "button-row" },
        button(`Put this object back to ${st.name}`, () => this.app.clearObjectChanges(), "Clear changes"),
        button(`Change ${st.name} to look like this object, with the objects using it`,
          () => this.app.redefineObjectStyle(st.id, store.item(it.id)), "Update the style to match")));
    }
    kids.push(h("div", { class: "button-row" }, button("Make a new object style from this object's look", () => this.app.newObjectStyle(),
      "New style from this object…"), st ? button(`Edit ${st.name}: its name and what it sets`, () => this.app.editObjectStyle(st.id),
      "Edit style…") : null));
    return section("Object style", kids);
  },
  // An equation (equations.py): its maths, size, font and colour, drawn again when one changes
  equationSection(it) {
    const eq = it.equation, set = (patch) => this.app.updateEquation(it.id, patch);
    const a = store.doc.assets[it.asset], scale = it.frame[2] / Math.max(a.size_pt[0], 1e-9);
    const family = eq.family || "Helvetica";
    return section("Equation", [
      textArea("Maths, written as in LaTeX", eq.tex, (v) => { if (v.trim()) set({ tex: v.trim() }); }),
      row(numField("Text size", eq.size || 6, "pt", (v) => set({ size: Math.max(v, 1) }), { min: 1, step: 0.5 }),
        colorField("Colour", eq.color || "#000000", (v) => set({ color: v }))),
      selectField("Font", eq.font || "figure", [["figure", `${family}, the figure's font`], ["cm", "Computer Modern, as in LaTeX"]],
        (v) => set({ font: v, family: this.app.prefs.text?.font || family })),
      h("p", { class: "hint" }, (Math.abs(scale - 1) > 0.005 ? `Scaled to ${fmt(scale * 100, 1)}%, so its text prints at `
        + `${fmt((eq.size || 6) * scale, 2)} pt. ` : "") + "Drawn by matplotlib as real text: the PDF holds its fonts; an SVG names "
        + "them, so they need to be on the computer that opens it."),
      button("Back to 100%, the text at its own size", () => this.edit("Equation at 100%", (o) => {
        o.frame = [o.frame[0], o.frame[1], a.size_pt[0], a.size_pt[1]];
      }), "100%")]);
  },
  // A symbol's copy: its symbol's name (shared by every copy), its scale, and editing it
  symbolSection(it) {
    const sym = symbolOf(store.doc, it.symbol);
    if (!sym) return section("Symbol", [h("p", {}, "Its symbol is missing.")]);
    const n = copiesOf(store.doc, sym.id).length, [sx, sy] = scaleOf(it, sym);
    const scale = Math.abs(sx - sy) < 1e-6 ? `${fmt(sx * 100, 1)}%` : `${fmt(sx * 100, 1)}% across, ${fmt(sy * 100, 1)}% down`;
    return section("Symbol", [
      textField("Symbol name", sym.name, (v) => { if (v.trim()) this.app.renameSymbol(sym.id, v.trim()); }),
      h("p", { class: "hint" }, `${n} cop${n === 1 ? "y" : "ies"} in this figure, this one at ${scale} of the symbol's size. `
        + "Resizing a copy scales its lines and text with it."),
      h("div", { class: "button-row" },
        button("Edit the symbol where this copy is; every copy changes", () => this.app.run("editSymbol"), "Edit symbol"),
        button("Break the link: make this copy its own objects", () => this.app.run("breakSymbol"), "Break link"),
        button("The figure's symbols", () => this.app.run("symbols"), "Symbols…"))]);
  },
  // A grid layout's columns and gaps (gridlayout.js)
  gridSection(it) {
    const u = this.app.prefs.units || "cm", [gx, gy] = it.grid.gap || [DEFAULT_GAP, DEFAULT_GAP];
    const set = (label, fn) => this.edit(label, (g) => { fn(g.grid); });
    const rows = Math.ceil(it.items.length / Math.max(1, it.grid.cols || 1));
    return section("Grid layout", [
      numField("Columns", it.grid.cols || 1, "", (v) => set("Grid columns", (g) => { g.cols = Math.max(1, Math.round(v)); }),
        { min: 1, step: 1 }),
      h("p", { class: "hint" }, `${it.items.length} panels in ${rows} row${rows === 1 ? "" : "s"}.`),
      row(numField("Gap across", gx, u, (v) => set("Grid gap", (g) => { g.gap = [Math.max(v, 0), gy]; }), { min: 0 }),
        numField("Gap down", gy, u, (v) => set("Grid gap", (g) => { g.gap = [gx, Math.max(v, 0)]; }), { min: 0 })),
      h("p", { class: "hint" }, "Panels keep their sizes: each column is as wide as its widest panel and each row as tall as its "
        + "tallest, with each panel at the top left of its cell. They move up when one shrinks. The last panel of a short last "
        + "row reaches across the columns left. Double-click the grid to work inside it, and drag a panel onto another cell "
        + "to move it there."),
      h("div", { class: "button-row" },
        button("Stop the grid layout: keep the panels where they are, as an ordinary group", () => this.app.run("stopGrid"), "Stop grid layout"),
        button("Ungroup", () => this.app.run("ungroup"), "Ungroup"))]);
  },
  // The panel a label stays with (labels.js), and a way to let go, or to attach one on a panel
  labelSection(it) {
    const panel = it.attach && findDeep(store.items(), it.attach.to);
    if (panel) {
      return section("Panel", [
        h("p", {}, `Stays with ${itemLabel(panel, store.doc)}, by its ${CORNER_NAMES[it.attach.corner] || "top left"} corner.`),
        h("p", { class: "hint" }, "It goes with the panel when the panel moves or changes size. Drag it to another corner, "
          + "or onto another panel, to keep it there instead."),
        h("div", { class: "button-row" }, button("Detach the label: it stays put when the panel moves", () => this.app.run("detachLabel"), "Detach"))]);
    }
    const near = this.app.labelPanel(it);
    return near ? section("Panel", [
      h("p", {}, "Not attached to a panel."),
      h("div", { class: "button-row" }, button(`Attach to ${itemLabel(near, store.doc)}: it goes with it when it moves`,
        () => this.app.run("attachLabel"), "Attach to the panel"))]) : null;
  },
  objectSection(it) {
    const kids = [textField("Name", it.name || "", (v) => this.edit("Rename", (x) => { x.name = v; }))];
    if (it.type === "picture" || it.type === "group") {
      kids.push(textArea("Description for screen readers", it.alt || "", (v) => this.edit("Description", (x) => { x.alt = v; })));
    }
    kids.push(h("div", { class: "button-row" },
      toggle("Lock position", !!it.locked, (on) => this.edit(on ? "Lock" : "Unlock", (x) => { x.locked = on; }), "🔒 Lock"),
      toggle("Hide", !!it.hidden, (on) => this.edit(on ? "Hide" : "Show", (x) => { x.hidden = on; }), "Hide")));
    return section("Object", kids);
  },
  arrangeSection(it) {
    const u = this.units();
    if (it.type === "line") {
      const n = it.points.length;
      const samples = lineSamples(it);
      let length = 0;
      for (let i = 1; i < samples.length; i++) length += Math.hypot(samples[i][0] - samples[i - 1][0], samples[i][1] - samples[i - 1][1]);
      const rows = it.points.map((p, i) => {
        const name = i === 0 ? "Start" : i === n - 1 ? "End" : `Point ${i}`;
        const setPt = (axis) => (v) => this.edit("Move point", (x) => { x.points[i][axis] = v; });
        return h("div", { class: "point-row" },
          row(numField(`${name} X`, p[0], u, setPt(0), { bind: `p${i}x` }), numField(`${name} Y`, p[1], u, setPt(1), { bind: `p${i}y` })),
          i > 0 && i < n - 1 ? button(`Remove ${name.toLowerCase()}`, () => canvas.removePoint(it.id, i), "Remove point", "small") : null);
      });
      return section("Points", [
        radioField("Path", it.curve === "smooth" ? "smooth" : "straight",
          [["straight", "Straight segments", pathPicture("straight")], ["smooth", "Smooth curve", pathPicture("smooth")]],
          (v) => this.edit(v === "smooth" ? "Curve line" : "Straight segments", (x) => { x.curve = v; })),
        ...rows,
        h("div", { class: "button-row" },
          button("Add a point halfway along the longest stretch", () => this.app.run("addPoint"), "Add point"),
          n > 2 ? button("Remove the middle points to make the line straight", () => this.app.run("straighten"), "Make straight") : null),
        h("p", { class: "hint" }, `Length ${fmt(toUnit(length, u), 2)} ${UNIT_LABEL[u]}. On the page, drag the hollow handle `
          + "halfway along the line to bend it; double-click a point to remove it, or the line to add one."),
      ]);
    }
    // (position, size, rotation and flips: the strip above the tabs)
    if (it.type !== "picture") return null;
    return section("Transparency", [
      transparencyField("Transparency", it.opacity, (op) => this.edit("Transparency", (o) => { o.opacity = op; }))]);
  },
  // Turn objects together by `angle` degrees clockwise about their pivot (canvas.turnPoint), as one
  // undo step that Transform Again (⌘⇧D) then repeats (app.turnItems)
  turnTogether(label, ids, angle) { this.app.turnItems(label, ids, angle); },
  // Rotate left or right 90° and flip, the ribbon's commands. A shape, picture or symbol shows
  // whether it's flipped (pressed); a text box never is (it keeps reading the right way), and a
  // line, group or several objects flip as a whole, with nothing to show
  turnFlipButtons(it = null) {
    const b = (cmd, ic) => iconButton(this.app, cmd, ic);
    const shows = it?.frame && it.type !== "group" && it.type !== "bracket" && !it.textbox;
    const flip = (cmd, ic, key) => {
      const el = b(cmd, ic);
      if (shows) { el.classList.add("toggle"); el.setAttribute("aria-pressed", it[key] ? "true" : "false"); }
      return el;
    };
    return h("div", { class: "button-row inline icons turn-flip" }, b("rotateLeft90", "rotateLeft"), b("rotateRight90", "rotateRight"),
      flip("flipHorizontal", "flipH", "flip_h"), flip("flipVertical", "flipV", "flip_v"));
  },
  // The Rotation row of the strip above the tabs, with turn and flip buttons: a shape, picture,
  // text box or symbol turns about its own middle; a group turns as a whole about its pivot (rot
  // keeps count of how far), and has a button beside the field that sets it back to 0. A significance bracket has no Rotation: it stays level or upright,
  // and a quarter turn or a flip moves its label to another side
  rotationRow(it) {
    if (it.type === "bracket") return row(this.turnFlipButtons(it));
    const setRot = (v) => this.turnTogether("Rotate", [it.id], turnFrom(store.item(it.id).rot || 0, v));
    const field = numField("Rotation", it.rot || 0, "deg", setRot, { bind: "rot", step: 1 });
    if (it.type !== "group") return row(field, this.turnFlipButtons(it));
    const reset = iconButton(this.app, "resetAngle", "resetAngle");
    reset.classList.add("small", "reset-angle");
    Object.assign(reset.dataset, { tipName: "Reset angle", tipDesc: "Turns the group back to 0°, about its pivot: the point its round handle turns it about." });
    reset.disabled = !it.rot || !!it.locked;
    field.querySelector(".with-unit").append(reset);
    const turns = row(field, this.turnFlipButtons(it));
    turns.classList.add("turn-row");
    return h("div", {}, turns,
      it.pivot && pivotable(it) ? h("p", { class: "hint" }, "Turns about its pivot, the ringed cross on the page. Double-click that to put it back in the middle.") : null);
  },
  // A scale bar's strip: where it is and how far it's turned (about its middle; its label turns
  // with it). Its size comes from its picture's scale and its look, and it doesn't flip
  scaleBarStrip(it) {
    const u = this.units(), b = (cmd, ic) => iconButton(this.app, cmd, ic);
    const setPos = (i) => (v) => this.edit("Move", (o) => { o.frame[i] = v; });
    const setRot = (v) => this.turnTogether("Rotate", [it.id], turnFrom(store.item(it.id).rot || 0, v));
    return h("div", { class: "insp-strip", role: "group", "aria-label": "Position and rotation" },
      row(numField("X", it.frame[0], u, setPos(0), { bind: "x" }), numField("Y", it.frame[1], u, setPos(1), { bind: "y" })),
      row(numField("Rotation", it.rot || 0, "deg", setRot, { bind: "rot", step: 1 }),
        h("div", { class: "button-row inline icons turn-flip" }, b("rotateLeft90", "rotateLeft"), b("rotateRight90", "rotateRight"))));
  },
  // A line's strip: its Angle, the way from its start to its end in degrees clockwise from
  // pointing right (90 points down, as rotation turns clockwise); a typed angle turns the whole
  // line about its middle. Beside it, the turn and flip buttons. No Angle for a line whose ends
  // meet or an elbow connector (its stretches stay level and upright, though quarter turns and
  // flips keep them so); no strip for a zoom inset's line (it follows its box)
  lineStrip(it) {
    if (it.zoomline) return null;
    const angle = lineAngle(it);
    const setAngle = (v) => {
      const was = lineAngle(store.item(it.id));
      if (was !== null) this.turnTogether("Turn line", [it.id], turnFrom(was, v));
    };
    return h("div", { class: "insp-strip", role: "group", "aria-label": "Angle" },
      row(angle === null || it.route === "elbow" ? null : numField("Angle", angle, "deg", setAngle, { bind: "angle", step: 1 }),
        this.turnFlipButtons(it)));
  },
  // Several objects: their outline's X, Y, width and height (moving and resizing them together, as
  // their handles do: resizeTogether), and one Rotation for them all, turning them together about their middle. It
  // shows the angle they share (a line's being its way from start to end); typed, they turn
  // together until they're at it. At different angles it's blank (Mixed), and a typed angle turns
  // them all by that much. Locked objects and area fills (they follow their lines) stay put
  multiStrip(sel) {
    const ids = resizable(sel).map((it) => it.id);
    if (!ids.length) return null;
    const shared = () => {
      const angles = ids.map((id) => angleOf(store.item(id))).filter((a) => a !== null);
      return angles.length && angles.every((a) => sameAngle(a, angles[0])) ? angles[0] : null;
    };
    const at = shared();
    const setRot = (v) => this.turnTogether("Rotate", ids, turnFrom(shared() ?? 0, v));
    // Their outline as a whole: X and Y move them together, width and height resize them together
    // from its top-left corner, keeping their proportions, as their handles do
    const u = this.units(), [x0, y0, x1, y1] = itemsBBox(ids.map((id) => store.item(id)));
    const setPos = (i) => (v) => {
      const b = itemsBBox(ids.map((id) => store.item(id))), dx = i === 0 ? v - b[0] : 0, dy = i === 1 ? v - b[1] : 0;
      const moving = withRegionLines(ids.map((id) => store.item(id)));
      this.app.noteTransform?.({ kind: "move", dx, dy });
      store.update("Move", (doc) => {
        const items = moving.map((m) => findDeep(doc.pages[store.pageIndex].items, m.id)).filter(Boolean);
        detachMoved(items);
        for (const o of items) shiftItem(o, JSON.parse(JSON.stringify(o)), dx, dy);
      });
    };
    const setSize = (axis) => (v) => this.resizeTogether(ids, axis, Math.max(v, 0.1));
    return h("div", { class: "insp-strip", role: "group", "aria-label": "Position, size and rotation" },
      row(numField("X", x0, u, setPos(0), { bind: "x" }), numField("Y", y0, u, setPos(1), { bind: "y" })),
      row(numField("Width", x1 - x0, u, setSize(0), { bind: "w", min: 0.1 }), numField("Height", y1 - y0, u, setSize(1), { bind: "h", min: 0.1 })),
      this.looksField(),
      h("p", { class: "hint" }, `Width and height scale them together, keeping their proportions; ${this.looksWords()}`),
      row(numField("Rotation", at ?? 0, "deg", setRot, { step: 1, mixed: at === null }), this.turnFlipButtons()),
      at === null ? h("p", { class: "hint" }, "They're at different angles: a typed angle turns them all by that much, "
        + "together about their middle.") : null);
  },
  // A group (one id) or several objects resized together, keeping their proportions and their
  // outline's top-left corner, to `want` points wide (axis 0) or tall (1) on the page, as their
  // handles resize them: text sizes and line widths too only with Scale text and lines on
  resizeTogether(ids, axis, want) {
    const looks = !!this.app.prefs.scale_text_lines, items = ids.map((id) => store.item(id)).filter(Boolean);
    const rot = store.selection.length === 1 ? groupTurn(items[0]) : 0, k = sizeFactor(items, axis, want, looks, rot);
    if (!k) { announce(`They have no ${axis ? "height" : "width"} to scale, or ${lengthText(want, this.units())} is less than their lines' widths`); return; }
    this.app.noteTransform?.({ kind: "resize", sx: k, sy: k, anchor: [0, 0], together: true, looks });
    store.update("Resize", (doc) => {
      const now = items.map((o) => findDeep(doc.pages[store.pageIndex].items, o.id)).filter(Boolean);
      scaleTogether(now, k, k, [0, 0], { looks, turned: turnedFrame(now, rot, false) });
    });
  },
  // The Scale text and lines switch (also in the Arrange tab's Match size group, the View menu and
  // Settings), under a group's or several objects' width and height, and what it does, for the hints
  looksField() {
    return checkField("Scale text and lines", !!this.app.prefs.scale_text_lines, (on) => {
      if (on !== !!this.app.prefs.scale_text_lines) this.app.run("toggleScaleTextLines");
    });
  },
  looksWords() {
    return this.app.prefs.scale_text_lines ? "text sizes and line widths scale with them." : "text sizes and line widths stay as they are.";
  },
  // Position, size and rotation, above the tabs so they're in view whatever tab is open, and while
  // a handle is dragged (refreshValues): X, Y, width, height and Rotation, typed to change them. A
  // picture keeps its proportions; a group's are its outline's (a turned group's along its own
  // sides, as a turned shape's are), and its width or height scales
  // everything in it from the top-left corner, keeping its proportions (text sizes and line widths
  // stay unless Scale text and lines is on: resizeTogether). A line has its Angle instead (lineStrip; its points are in Arrange); area fills and
  // scale bars have none
  sizeStrip(it) {
    if (it.type === "line") return this.lineStrip(it);
    if (it.type === "scalebar") return this.scaleBarStrip(it);
    const isGroup = it.type === "group";
    if ((!it.frame && !isGroup) || it.geom === "region" || it.type === "scalebar" || it.tab) return null;
    const u = this.units();
    const now = () => store.item(it.id);
    const note = (t) => this.app.noteTransform?.(t);
    // Typed changes count as transforms too, for Transform Again (⌘⇧D), measured from the object
    // as it is now (the numbers here can be from before a drag)
    const box = (x) => (isGroup ? groupFrame(x) : x.frame);
    const lockAspect = isGroup || it.type === "picture" || !!it.zoom?.circle;
    const setPos = (i) => (v) => {
      const was = box(now());
      note({ kind: "move", dx: i === 0 ? v - was[0] : 0, dy: i === 1 ? v - was[1] : 0 });
      this.edit("Move", (o) => {
        if (!isGroup) { o.frame[i] = v; return; }
        const b = box(o);
        shiftItem(o, JSON.parse(JSON.stringify(o)), i === 0 ? v - b[0] : 0, i === 1 ? v - b[1] : 0);
      });
    };
    const setSize = (i) => (v) => {
      const want = Math.max(v, 0.1), was = box(now())[i];
      if (!(was > 0)) return;
      if (isGroup) { this.resizeTogether([it.id], i - 2, want); return; }
      const k = want / was;
      note({ kind: "resize", sx: lockAspect || i === 2 ? k : 1, sy: lockAspect || i === 3 ? k : 1, anchor: [0, 0] });
      this.edit("Resize", (o) => {
        if (lockAspect) o.frame[5 - i] = o.frame[5 - i] * want / o.frame[i];
        o.frame[i] = want;
      });
    };
    const [x, y, w, hh] = box(it);
    return h("div", { class: "insp-strip", role: "group", "aria-label": "Position, size and rotation" },
      row(numField("X", x, u, setPos(0), { bind: "x" }), numField("Y", y, u, setPos(1), { bind: "y" })),
      row(numField("Width", w, u, setSize(2), { bind: "w", min: 0.1 }), numField("Height", hh, u, setSize(3), { bind: "h", min: 0.1 })),
      isGroup ? this.looksField() : null,
      lockAspect ? h("p", { class: "hint" }, isGroup ? `Width and height scale everything in the group together, keeping its proportions; ${this.looksWords()}`
        : it.zoom?.circle ? "Width and height stay equal, so the circle stays round." : "Width and height keep the picture's proportions.") : null,
      this.reloadRow(it),
      this.rotationRow(it));
  },
  // A picture reset to 100% when its file came back at another size (reloadreset.js): a way to put
  // its crop and scale back, until it's resized or cropped by hand or its file changes again
  reloadRow(it) {
    if (!previousAdjustments(it)) return null;
    const name = "Restore previous adjustments";
    const desc = "Its file came back at another size, so it was set to 100% of the new file, uncropped. This puts back its "
      + "crop and scale from before, on the new file: the same crop fractions and scale, from its top-left corner.";
    return h("div", { class: "button-row reload-restore" },
      h("button", { type: "button", class: "btn small", "aria-label": name, title: desc, "data-tip-name": name, "data-tip-desc": desc,
        onclick: () => this.app.restoreAdjustments(it.id) }, name));
  },
  // What a page's journal asks for besides its size (panel labels, text, lines, pictures, files),
  // folded under one line so the size fields stay in view; once opened it stays open
  journalRules(journal) {
    const say = (r, words) => (r ? h("p", { class: "hint" }, words(r) ? `${words(r)} Source: ${r.source}.` : `${r.source}.`) : null);
    const d = h("details", { class: "journal-rules", open: !!this.rulesOpen },
      h("summary", {}, `What ${journal.name} asks for`),
      say(journal.labels, (l) => `Panel labels: ${labelLook(l)}.`), say(journal.text, textRules),
      say(journal.lines, lineRules), say(journal.pictures, pictureRules), say(journal.export, fileRules));
    d.addEventListener("toggle", () => { this.rulesOpen = d.open; });
    return d;
  },
  // Dangerous mode (liftedtext.js): the texts lifted out of a plot, and edits dropped when its file changed
  plotTextSection(it) {
    const hidden = hiddenOf(it), dropped = it.lifted_text?.dropped || [];
    if (!hidden.length && !dropped.length) return null;
    const kids = [];
    if (hidden.length) {
      kids.push(h("p", { class: "hint" }, `${hidden.length} text${hidden.length === 1 ? "" : "s"} lifted out in dangerous mode, now `
        + `text boxes: ${hidden.map((d) => `“${d.text}”`).join(", ")}. The file itself is unchanged.`),
      h("div", { class: "button-row" }, button("Restore plot text", () => this.app.run("restorePlotText"), "Restore plot text")));
    }
    if (dropped.length) {
      kids.push(h("p", { class: "hint warn" }, `Dropped when its file changed (the text wasn't there any more): `
        + dropped.map((d) => `“${d.text}”${d.box_text && d.box_text !== d.text ? ` (edited to “${d.box_text}”)` : ""}`).join(", ")),
      h("div", { class: "button-row" }, button("Clear this list", () => this.edit("Clear dropped edits", (o) => {
        if (o.lifted_text) delete o.lifted_text.dropped;
        if (o.lifted_text && !hiddenOf(o).length) delete o.lifted_text;
      }), "Clear")));
    }
    return section("Text lifted out", kids);
  },
  // A text box lifted out of a plot: where it came from, and putting it back
  liftedSection(it) {
    const pic = liftedFrom(it), asset = pic && store.doc.assets[pic.asset];
    const d = hiddenOf(pic).find((x) => x.id === it.lifted.of);
    return section("Lifted from a plot", [
      h("p", { class: "hint" }, `Lifted out of ${asset?.name || "a placed plot"} in dangerous mode`
        + (d ? ` (it said “${d.text}”)` : "") + ". It moves and scales with its picture."),
      h("div", { class: "button-row" }, button("Put back in plot", () => this.app.run("putBackText"), "Put back")),
    ]);
  },
  // Which copy of a plot saved as both PDF and SVG the page shows (canvas.previewVariant), and which
  // exports draw the other one: R lays the two out a little differently
  shownFromHint(a, it) {
    if (!a.variants.pdf || !a.variants.svg) return null;
    const shown = canvas.previewVariant(a, it).kind.toUpperCase();
    let words;
    if (it.source && it.source !== "auto") words = `Shown here from its ${shown} copy, which every export uses (Export from, below).`;
    else if (shown === "PDF") {
      words = "Shown here from its PDF copy, as the PDF, PNG, TIFF and JPEG exports draw it. SVG and PowerPoint exports, "
        + "and a copy pasted into PowerPoint, use its SVG copy, which R lays out slightly differently (text can be a fraction "
        + "of a point wider or narrower). "
        + "SVG copies, in the View tab, shows that one instead.";
    } else {
      words = "Shown here from its SVG copy (SVG copies, in the View tab), as the SVG and PowerPoint exports "
        + "and a copy pasted into PowerPoint use it. PDF, PNG, TIFF and JPEG exports, and a PDF or PNG pasted "
        + "into other apps, draw its PDF copy, which R lays out slightly differently.";
    }
    return h("p", { class: "hint shown-from" }, words);
  },
  pictureSection(it) {
    const a = store.doc.assets[it.asset];
    const [sw, sh] = (a.page_sizes && a.page_sizes[it.page_index || 0]) || a.size_pt;
    const [l, t, r, b] = it.crop || [0, 0, 0, 0];
    // Across and down: a picture stretched unevenly (a frame from PowerPoint, say) is off in one
    const scalePct = (it.frame[2] / (sw * (1 - l - r))) * 100;
    const scaleDownPct = (it.frame[3] / (sh * (1 - t - b))) * 100;
    const uneven = Math.abs(scalePct - scaleDownPct) > 0.05;
    const scaleText = uneven
      ? `Scale ${fmt(scalePct, 1)}% across, ${fmt(scaleDownPct, 1)}% down — stretched: its text and curves are distorted`
      : `Scale ${fmt(scalePct, 1)}%` + (Math.abs(scalePct - 100) > 0.05 ? ` — text in it prints at ${fmt(scalePct, 1)}% of its size` : " (true size)");
    const variants = Object.keys(a.variants).map((k) => k.toUpperCase()).join(" + ");
    const status = h("p", { class: "link-status", id: `link-${it.id}` }, "Checking file…"), copy = this.fileNameCopy(a);
    this.updateLinkStatus(a, it.asset, status, copy);
    const exportKinds = [["auto", "Automatic (best copy for each format)"], ...Object.keys(a.variants).map((k) => [k, `Always the ${k.toUpperCase()} copy`])];
    // A PNG, TIFF or JPEG with no PDF or SVG copy: what kind of picture it is (journals ask more
    // dpi of line art than of photos). Automatic is the Check's guess from its pixels
    const raster = !a.variants.pdf && !a.variants.svg;
    const kind = raster ? selectField("Kind", it.picture_kind || "auto", [["auto", "Automatic"], ["photo", "Photo"],
      ["combination", "Photo with text or lines"], ["line_art", "Line art (graphs, drawings)"]],
    (v) => this.edit("Picture kind", (o) => { if (v === "auto") delete o.picture_kind; else o.picture_kind = v; })) : null;
    if (kind) this.guessKind(a, it.asset, kind);
    return section("Picture", [
      // (the name can be picked out and copied with ⌘C too: app.css lets it be selected)
      h("div", { class: "file-name-row" }, h("p", { class: "file-name", title: a.name }, a.name), copy),
      status,
      h("p", { class: "hint" }, `Copies found: ${variants}. `
        + (a.variants.pdf ? "PDF export uses the PDF copy unchanged" : a.variants.svg ? "PDF export converts the SVG (no PDF copy)" : "")
        + (a.variants.svg ? "; SVG export uses the SVG copy unchanged." : a.variants.pdf ? "; SVG export converts the PDF (no SVG copy)." : ".")),
      this.shownFromHint(a, it),
      h("p", { class: `scale ${uneven || Math.abs(scalePct - 100) > 0.05 ? "warn" : ""}` }, scaleText),
      h("div", { class: "button-row" },
        button("Crop picture", () => canvas.startCrop(it.id), "Crop"),
        button("Reset crop", () => resetCrop(it.id), "Reset crop"),
        // Both sides from the file's own size, so a stretched picture comes back to its proportions too
        button("Set to true size (100%)", () => this.edit("True size", (o) => {
          o.frame[2] = sw * (1 - o.crop[0] - o.crop[2]);
          o.frame[3] = sh * (1 - o.crop[1] - o.crop[3]);
        }), "100%")),
      // A typed size for what shows: cropped from the middle, at the same scale (Width and Height
      // above the tabs scale it instead)
      ...(it.inset || it.part === "copy" ? [] : [row(numField("Crop to width", it.frame[2], this.units(), (v) => cropToSize(it.id, 2, v), { bind: "w", min: 0.1 }),
        numField("Crop to height", it.frame[3], this.units(), (v) => cropToSize(it.id, 3, v), { bind: "h", min: 0.1 })),
      h("p", { class: "hint" }, "Crops equally from both sides, keeping the picture's scale. Width and Height at the top scale it instead.")]),
      ...(it.inset || it.part === "copy" ? [] : this.cropShapeFields(it)),   // (an inset's shape is set in its Zoom inset section)
      selectField("Export from", it.source || "auto", exportKinds, (v) => this.edit("Export source", (o) => { o.source = v; })),
      kind, kind ? h("p", { class: "hint" }, "Journals ask for more dpi for line art than for photos; Check goes by this.") : null,
      h("div", { class: "button-row" },
        button("Replace with another file", () => this.app.run("replacePicture"), "Replace…"),
        button("Show the linked file in the Finder", () => this.app.run("revealPicture"), "Show file"),
        button("Stop following the file; keep the stored copy", () => this.app.run("unlinkPicture"), "Unlink")),
    ]);
  },
  // Crop to shape (PowerPoint's): the picture shows only inside a shape fitted to its frame,
  // with the shape's adjustments and corner rounding
  cropShapeFields(it) {
    const mk = it.mask, info = mk && shapeCatalog.shapes[mk.geom];
    const groups = shapeCatalog.groups.map((g) => [g.title, g.shapes.filter((geom) => shapeCatalog.shapes[geom]?.closed)])
      .filter(([, geoms]) => geoms.length);
    const options = [{ value: "", label: "None (the whole frame)", picture: () => shapePicture(null) },
      // (a shape drawn over it and cropped to: Crop to shape drawn over it, crop.js)
      ...(mk?.geom === "custom" ? [{ value: "custom", label: "The shape drawn over it", picture: () => drawnShapePicture(mk) }] : []),
      ...groups.flatMap(([heading, geoms]) => [{ heading }, ...geoms.map((geom) => ({ value: geom, label: shapeName(geom),
        picture: () => shapePicture(geom) }))])];
    const kids = [pictureField("Crop to shape", mk?.geom || "", options, (v) => this.edit(v ? "Crop to shape" : "No shape crop", (o) => {
      if (v) o.mask = { geom: v };
      else delete o.mask;
    }))];
    if (!mk) return kids;
    const fields = (info?.adjust || []).map((a) => numField(`Shape: ${a.label}`, (mk.adj?.[a.name] ?? a.default) * a.factor, a.unit,
      (v) => this.setMaskAdjust(it.id, a, v), { step: 1, min: a.unit === "deg" || a.min === null ? undefined : a.min * a.factor,
        max: a.unit === "deg" || a.max === null ? undefined : a.max * a.factor }));
    if (info?.corners) {
      fields.push(numField("Shape: corner rounding", (mk.rounding || 0) * 100, "%", (v) => this.edit("Corner rounding", (o) => {
        o.mask = { ...o.mask, rounding: Math.min(Math.max(v, 0), 100) / 100 };
        if (!o.mask.rounding) delete o.mask.rounding;
      }), { min: 0, max: 100, step: 5 }));
    }
    for (let i = 0; i < fields.length; i += 2) kids.push(fields[i + 1] ? row(fields[i], fields[i + 1]) : fields[i]);
    kids.push(h("p", { class: "hint" }, "The picture shows only inside the shape, which fits its frame. Crop moves the picture "
      + "within it; resizing the picture resizes the shape."));
    return kids;
  },
  async setMaskAdjust(id, a, shown) {
    let v = shown / a.factor;
    if (a.unit === "deg") v = ((v % 360) + 360) % 360;
    const it = store.item(id);
    if (!it?.mask) return;
    const stored = await rpc("clamp_adjust", { geom: it.mask.geom, frame: it.frame, adj: it.mask.adj }, a.name, v);
    this.edit(a.label, (o) => { o.mask = { ...o.mask, adj: { ...(o.mask.adj || {}), [a.name]: stored } }; });
  },
  // A border round a picture (round the shape it's cropped to, if it is)
  // A picture's border: a line round it (or round the shape it's cropped to) with all a line has:
  // colour, width, dashes, ends, corners and transparency (flat ends and sharp corners to start)
  borderSection(it) {
    const b = it.border;
    const tick = checkField("Border round it", !!b?.width, (on) => this.edit(on ? "Add border" : "Remove border", (o) => {
      if (on) o.border = { color: "#000000", width: 1 };
      else { delete o.border; delete o.outline; }
    }));
    if (!b?.width) return section("Border", [tick]);
    const ctx = Object.create(this);
    ctx.edit = (label, fn) => this.edit(label, (o, doc) => {   // (the Line fields, on the border; whether it fades with the picture kept)
      const { fade, ...line } = o.border, shim = { type: "line", stroke: { cap: "flat", join: "miter", ...line } };
      fn(shim, doc);
      if (shim.stroke?.width > 0) o.border = fade ? { ...shim.stroke, fade } : shim.stroke;
      else { delete o.border; delete o.outline; }
    });
    const { fade, ...line } = b;
    return this.strokeSection.call(ctx, { ...it, type: "line", stroke: { cap: "flat", join: "miter", ...line } }, { title: "Border", lead: [tick], tail: this.borderFade(it) });
  },
  // Whether the picture's transparency fades its border and the outline round it too (border.fade, model.py): the picture,
  // border and outline faded as one. Not on a frame whose line goes round its title tabs (on its edge part): it's theirs too;
  // nor where its border is part of a fused outline (Fuse outlines): that line is all the objects'
  borderFade(it) {
    const g = it.part === "base" ? store.selected().find(isTabbed) : null;
    if (g && edgeOf(g)) {
      return (it.opacity ?? 1) < 1 ? [h("p", { class: "hint" }, "Its border goes round its title tabs too, so it doesn’t fade with the picture.")] : [];
    }
    if (fusedAround(store.items(), it.id)) {
      return (it.opacity ?? 1) < 1 ? [h("p", { class: "hint" }, "Its border is part of a fused outline, so it doesn’t fade with the picture.")] : [];
    }
    return [tip(checkField("Fades with the picture", !!it.border.fade, (on) => this.edit(on ? "Border fades with the picture" : "Border doesn’t fade", (o) => {
      if (!o.border) return;
      if (on) o.border = { ...o.border, fade: true }; else { o.border = { ...o.border }; delete o.border.fade; }
    }), { mixed: this.mx("border.fade") }), "Fades with the picture",
    "The picture’s Transparency fades its border and the outline round it too, all as one, so the picture doesn’t show darker "
      + "under the half of the border that lies over its edge. Off, only the picture fades")];
  },
  // An outline round a picture's border (not round the picture itself), once it has a border
  borderOutlineSection(it) {
    if (!it.border?.width) return null;
    const look = { type: "shape", geom: "rect", fill: null, stroke: { cap: "flat", join: "miter", ...it.border }, outline: it.outline };
    return this.outlineSection(look, { hint: "A band of another colour round the border, e.g. a dark edge that keeps a white border "
      + "visible on a white page. Outside: only outside the picture. Inside: only over it. Both sides: along both sides of the border." });
  },
  // A zoom inset (zoom.js) shows what's in its box; the box says where its inset is
  insetSection(it) {
    const box = store.item(it.inset.box), pic = box?.zoom && store.item(box.zoom.picture);
    return section("Zoom inset", [
      ...(box?.zoom ? this.zoomShapeFields(box, it, false) : []),
      h("p", { class: "hint" }, box && pic ? `It shows the area in its box on ${itemLabel(pic, store.doc)}, enlarged, and follows `
        + "the box. Resize it to enlarge it more or less." : "Its box has gone, so it stays as it is."),
      box ? h("div", { class: "button-row" }, button("Select its box on the picture", () => store.select([box.id]), "Select the box"), this.toCalloutButton()) : null]);
  },
  toCalloutButton() {
    return tip(button("Convert to callout", () => this.app.run("zoomToCallout"), "Convert to callout"), "Convert to callout",
      "Makes the box, its lines and the enlarged copy one callout that looks the same, with the Callout panel’s settings");
  },
  // A zoom inset's shape, on its box's panel and its inset's: the Shape list, Corner rounding for
  // a rounded rectangle, and whether the two share their shape (zoom.js)
  zoomShapeFields(box, inset, onBox) {
    const same = !box.zoom.own_shapes, it = onBox ? box : inset, mine = same || onBox;
    const shape = zoomShape(mine ? box : inset), geom = mine ? box.geom : inset.mask?.geom;
    const options = ZOOM_SHAPES.filter(([sh]) => sh !== "circle" || mine)   // (an inset on its own keeps the box's proportions)
      .map(([sh, label]) => ({ value: sh, label, picture: () => zoomShapePicture(sh) }));
    if (shape === "other") options.push({ value: "other", label: shapeName(geom), picture: () => shapePicture(geom) });
    const kids = [pictureField("Zoom shape", shape, options, (v) => { if (v !== "other") this.app.setZoomShape(it.id, v); })];
    if (shape === "round") {
      kids.push(numField("Corner rounding", ((mine ? box.rounding : inset.mask?.rounding) || 0) * 100, "%",
        (v) => this.app.setZoomRounding(it.id, Math.min(Math.max(v, 0), 100) / 100), { min: 0, max: 100, step: 5 }));
    }
    kids.push(checkField(onBox ? "Same shape as the inset" : "Same shape as the box", same, (on) => this.app.matchZoomShapes(it.id, on)));
    if (!same && !onBox) kids.push(h("p", { class: "hint" }, "Its proportions follow the box's, so it's round only when the box is."));
    return kids;
  },
  zoomBoxSection(it) {
    const all = [], walk = (its) => its.forEach((x) => { all.push(x); if (x.type === "group") walk(x.items); });
    walk(store.items());
    const inset = all.find((x) => x.inset?.box === it.id);
    return section("Zoom inset", [
      ...(inset ? this.zoomShapeFields(it, inset, true) : []),
      h("p", { class: "hint" }, inset ? "Its area is shown enlarged in the inset, which follows it: drag or resize the box to show "
        + "another area. It stays over the same part of its picture when the picture moves." : "Its inset has gone."),
      inset ? h("div", { class: "button-row" }, button("Select the enlarged copy", () => store.select([inset.id]), "Select the inset"), this.toCalloutButton()) : null]);
  },
  // A picture's scale, for scale bars: a pixel's size typed (a point of a PDF's or SVG's), a known
  // length measured on it, or what the file says (ImageJ, OME-TIFF)
  scaleSection(it) {
    const a = store.doc.assets[it.asset], ppp = pxPerPt(a), sc = it.scale;
    const cal = a.variants?.[a.primary]?.calibration, unit = sc?.unit || cal?.unit || "µm";
    const id = `f${++fieldId}`;
    const size = h("input", { id, type: "number", inputmode: "decimal", min: 0, step: "any", placeholder: "e.g. 0.65",
      value: sc ? +(ppp ? sc.per_pt / ppp : sc.per_pt).toPrecision(6) : "" });
    size.addEventListener("change", () => {
      const v = parseFloat(size.value);
      this.app.setPictureScale(it.id, v > 0 ? (ppp ? v * ppp : v) : 0, unit, "typed");
    });
    size.addEventListener("keydown", (e) => { if (e.key === "Enter") size.blur(); keepFieldKeys(e); });
    const kids = [row(h("div", { class: "field", title: ppp ? null : "The length of one point of the original" }, label(ppp ? "Size of one pixel" : "Size of one point", id), size),
      selectField("Scale unit", unit, UNIT_CHOICES, (u) => { if (sc) this.app.setPictureScale(it.id, convert(sc.per_pt, sc.unit, u), u, sc.how); }))];
    const how = { typed: "typed", measured: "measured", file: "from the file" }[sc?.how] || "";
    kids.push(h("p", { class: "hint" }, sc ? `Scale${how ? ` (${how})` : ""}: ${scaleText(it, a)}.` : "No scale yet."));
    const fileScale = cal && ppp ? cal.per_px * ppp : null;
    if (fileScale && Math.abs((sc?.per_pt || 0) - fileScale) > fileScale * 1e-9) {
      kids.push(h("p", { class: "hint" }, `The file says one pixel is ${+cal.per_px.toPrecision(6)} ${cal.unit} (${cal.from}).`),
        button("Use the scale saved in the file", () => this.app.setPictureScale(it.id, fileScale, cal.unit, "file"), "Use the file's scale"));
    }
    const m = sc?.how === "measured" && it.measured?.line ? it.measured : null;
    if (m) {
      kids.push(textField("Measured line's length", measuredText(m), (v) => { if (v) this.app.setMeasured(it.id, m.line, v); }),
        h("p", { class: "hint" }, "The line you drew is kept: change its length here to correct the scale, or Measure again "
          + "to draw a new one (the old line shows, dashed, with its length filled in)."));
    }
    kids.push(h("div", { class: "button-row" },
      button(sc ? "Measure a known length on the picture again, for a new scale" : "Measure a known length on the picture",
        () => canvas.startMeasure(it.id), sc ? "Measure again…" : "Measure…"),
      button(sc ? "Draw a scale bar across this picture" : "Draw a scale bar across this picture: drag along something of known "
        + "length, then type how long it is", () => this.app.scaleBarTool(it.id), "Draw scale bar")));
    if (sc || it.measured) {
      kids.push(h("div", { class: "button-row" }, button("Remove the picture's scale and its measured line, to start over "
        + "(its scale bars stay as they are until it has a scale again)", () => this.app.removePictureScale(it.id), "Remove scale")));
    }
    kids.push(h("p", { class: "hint" }, "Measure: drag along something of known length in the picture, then type its length. "
      + "Scale bars stay right when the picture is resized or cropped."));
    return section("Scale", kids);
  },
  // A significance bracket: its label (stars, ns, a p-value or any text), which side it's on, its
  // ticks and its label's text; the bar stays put when the label changes. `several`: the words for
  // several brackets selected, whose fields show Mixed where they differ
  bracketSection(it, several = null) {
    const set = (label, fn) => this.edit(label, (o) => { upgradeItems([o]); keepBar(o, fn); });
    const mx = (k) => this.mx(k);
    // The quick-sets: stars, and p-values written as the page's journal writes them (or as the
    // figure says: p-values as), the p in italics; then any text. Whichever, the text can be
    // changed in the box below (letters kept as formatted) or typed in on the page
    const st = pStyle(store.page(), this.app.info, store.doc);
    const star = !it.text && STAR_LABELS.some(([v]) => v === it.label);
    const value = it.pset ? `p:${it.pset.v}` : star ? it.label : "custom";
    const kids = several ? [h("p", { class: "hint" }, `${several}: a change goes to them all.`)] : [];
    kids.push(selectField("Label", value, [{ group: "Stars", options: STAR_LABELS }, { group: "p-values", options: pLabels(st) },
      ["custom", "Other text…"]], (v) => {
      set("Bracket label", (o) => {
        if (v.startsWith("p:")) setQuickP(o, v.slice(2), st);
        else if (v !== "custom") setPlainLabel(o, v);
        else if (o.pset || STAR_LABELS.some(([x]) => x === o.label)) setPlainLabel(o, "p = 0.05");   // other text starts as a p-value to edit
      });
    }, { mixed: mx("label") }));
    if (!mx("label")) {
      kids.push(textField("Label text", plainOf(it), (v) => set("Bracket label", (o) => retext(o, v)), {}));
    }
    kids.push(this.pLetterField(st));
    if (!several && it.label) {
      kids.push(h("div", { class: "button-row" }, button("Type in the label on the page: highlight letters to format them on their own "
        + "with the Home tab's text tools (bold, italic, superscript, colour…)", () => canvas.startEdit(it.id), "Edit on the page…")));
    }
    const sides = across(it) ? [["up", "Above"], ["down", "Below"]] : [["right", "Right"], ["left", "Left"]];
    kids.push(radioField("Label side", it.dir || "up", sides, (v) => this.edit("Bracket side", (o) => { o.dir = v; }), { mixed: mx("dir") }));
    if (across(it)) {
      kids.push(numField("End ticks", Math.max(it.frame[3] - labelRoom(it), 0), "pt", (v) => this.edit("Bracket ticks", (o) => {
        if (!across(o)) { o.tick = Math.max(v, 0); return; }
        const room = labelRoom(o), t0 = Math.max(o.frame[3] - room, 0), t1 = Math.max(v, 0);
        o.frame = [o.frame[0], (o.dir || "up") === "up" ? o.frame[1] : o.frame[1] + t0 - t1, o.frame[2], room + t1];
      }), { min: 0, step: 0.5, mixed: mx("ticks") }));
    } else {
      kids.push(numField("End ticks", it.tick ?? 4, "pt", (v) => this.edit("Bracket ticks", (o) => { o.tick = Math.max(v, 0); }),
        { min: 0, step: 0.5, mixed: mx("ticks") }));
    }
    if (it.label) kids.push(...this.labelFields(it, set, "Bracket text gap", "the bar"));
    kids.push(h("p", { class: "hint" }, "Its label is in its line's colour and transparency (Line, below). Drag its side handles "
      + "to span other bars, and the top or bottom handle to lengthen the ticks. Several brackets selected can be stacked in "
      + "tidy levels (Stack, Figure tab)."));
    return section("Bracket", kids);
  },
  // The figure's p-values: as each page's journal writes them, or p or P throughout. Quick-set
  // labels still as set follow (followPValues)
  pLetterField(st) {
    const own = store.doc.meta?.p_letter || "";
    const journal = store.page().preset?.journal, js = (this.app.info.p_styles || {})[journal];
    const theirs = journal ? `${journal}'s (${js?.letter === "P" ? "P" : "p"})` : "The journal's (p: none set)";
    return selectField("p-values as", own, [["", theirs], ["p", "p, lowercase"], ["P", "P, capital"]], (v) => this.app.setPLetter(v));
  },
  // A bracket's line, as a line's: colour, width, dashes, ends, corners and transparency
  bracketLineSection(it) {
    const ctx = Object.create(this);
    ctx.edit = (label, fn) => this.edit(label, (o, doc) => { upgradeItems([o]); fn(o, doc); });
    return this.strokeSection.call(ctx, { ...it, type: "line", stroke: bracketStroke(it) });
  },
  // A scale bar: its length and look, its label's text style, font and gap, and which corner of
  // its picture it stays with; its picture's scale can be measured again from here. `several`: the
  // words for several scale bars selected, whose fields show Mixed where they differ
  scalebarSection(it, several = null) {
    const pic = store.item(it.picture), a = pic && store.doc.assets[pic.asset];
    const set = (label, fn) => this.edit(label, fn);
    const mx = (k) => this.mx(k);
    const how = { typed: "typed", measured: "measured", file: "from the file" }[pic?.scale?.how];
    const kids = [h("p", { class: "hint" }, several ? `${several}: a change goes to them all, each on its own picture.`
      : !pic ? "Its picture has gone, so it no longer follows a scale."
        : !pic.scale ? `${itemLabel(pic, store.doc)} has no scale any more: give it one in its Picture tab, or measure it.`
          : `On ${itemLabel(pic, store.doc)} (${scaleText(pic, a)}${how ? `, ${how}` : ""}).`)];
    if (pic && !several) {
      kids.push(h("div", { class: "button-row" }, button("Measure the picture's scale again: drag along something of known length "
        + "in it, then type its length", () => canvas.startMeasure(pic.id), pic.scale ? "Measure scale again…" : "Measure scale…")));
    }
    kids.push(row(numField("Length", it.length, "", (v) => set("Scale bar length", (o) => { o.length = Math.max(v, 1e-9); }),
      { min: 0, step: "any", mixed: mx("length") }),
    selectField("Length unit", it.unit, UNIT_CHOICES, (v) => set("Scale bar unit", (o) => {
      // (the same length in the new unit, exactly, so the bar stays the same size: 50 mm, 1.9685 in)
      o.length = convertLength(o.length ?? 1, o.unit ?? "µm", v);
      o.unit = v;
    }), { mixed: mx("unit") })));
    if (pic?.scale || several) {
      kids.push(button("A round length about a fifth of the picture's width", () => set("Scale bar length", (o) => {
        const p = store.item(o.picture), pa = p && store.doc.assets[p.asset];
        if (p?.scale) o.length = niceLength(p, pa, o.unit);
      }), "Round length"));
    }
    // The label's side: the bar keeps its length and its outline its corner, the bar moving over
    kids.push(radioField("Label", it.label || "above", [["above", "Above"], ["below", "Below"], ["left", "Left"], ["right", "Right"],
      ["none", "None"]], (v) => set("Scale bar label", (o) => setLabelSide(o, v, store.item(o.picture))), { mixed: mx("label") }));
    kids.push(row(colorField("Colour", it.color || "#ffffff", (v, sw) => set("Scale bar colour", (o) => { linked(o, sw).color = v; }),
      mx("swatch") ? null : it.swatch, { mixed: mx("color") }),
    numField("Thickness", it.thickness ?? 2, "pt", (v) => set("Scale bar thickness", (o) => { o.thickness = Math.max(v, 0.1); }),
      { min: 0.1, step: 0.5, mixed: mx("thickness") })));
    // Round ends stay within the length: the tip of each is where the length ends
    kids.push(radioField("Ends", it.ends === "round" ? "round" : "square", [["square", "Square"], ["round", "Round"]],
      (v) => set("Scale bar ends", (o) => { if (v === "round") o.ends = "round"; else delete o.ends; }), { mixed: mx("ends") }));
    // See-through as a whole: the bar, its label and its outline
    kids.push(transparencyField("Transparency", it.opacity, (op) => set("Scale bar transparency", (o) => {
      if (op >= 1) delete o.opacity;
      else o.opacity = op;
    }), { mixed: mx("opacity") }));
    if (it.label !== "none" || mx("label")) kids.push(...this.labelFields(it, set, "Scale bar text gap", "the bar"));
    if (pic || several) {
      kids.push(selectField("Stays with its picture's", it.anchor?.corner || "br", [["tl", "Top left corner"], ["tr", "Top right corner"],
        ["bl", "Bottom left corner"], ["br", "Bottom right corner"]], (v) => set("Scale bar corner", (o) => {
        const p = store.item(o.picture);
        if (p) o.anchor = anchorFor(o, p, v);
      }), { mixed: mx("corner") }));
    }
    kids.push(h("p", { class: "hint" }, "Drag it to place it; it moves with its picture, and its length follows the picture's "
      + "size and crop. Turn it by its round handle or the Rotation field: its label turns with it."));
    return section("Scale bar", kids);
  },
  // A scale bar's or bracket's label: a text style (its font, size, bold and italic follow the
  // style), the font and size by hand, and how far the letters stand from the bar. `set` makes a
  // change (a bracket's keeps its bar where it is); the gap keeps the bar put either way
  labelFields(it, set, gapLabel, bar) {
    const mx = (k) => this.mx(k);
    const styles = store.doc.text_styles || [], st = styles.find((x) => x.id === it.text_style);
    const out = [selectField("Text style", st ? st.id : "", [["", "None"], ...styles.map((x) => [x.id, x.name])], (v) => {
      const pick = styles.find((x) => x.id === v);
      set(pick ? "Text style" : "No text style", (o) => { if (pick) applyToLabel(o, pick); else delete o.text_style; });
    }, { mixed: mx("text_style") })];
    if (st && !mx("text_style") && labelDiffers(it, st)) {
      out.push(h("p", { class: "hint" }, `This label differs from ${st.name}.`), h("div", { class: "button-row" },
        button(`Put this label back to ${st.name}`, () => set("Clear label changes", (o) => applyToLabel(o, st)), "Clear changes")));
    }
    out.push(textField("Font", it.font || "Helvetica", (v) => set("Label font", (o) => setLabelKey(o, "font", v || null)),
        { choices: () => fontChoices(this.app.fonts, store.doc, it.font), mixed: mx("font") }),
      row(numField("Text size", it.size ?? 6, "pt", (v) => set("Label text size", (o) => setLabelKey(o, "size", Math.max(v, 1))),
        { min: 1, step: 0.5, mixed: mx("size") }),
      h("div", { class: "button-row inline" },
        toggle("Bold", !!it.bold, (on) => set("Bold", (o) => setLabelKey(o, "bold", on)), "B", "bold", mx("bold")),
        toggle("Italic", !!it.italic, (on) => set("Italic", (o) => setLabelKey(o, "italic", on)), "I", "italic", mx("italic")))));
    // Where the letters are now: the gap set, or (never set) where the engine put them
    const gap = it.gap ?? canvas.els.get(it.id)?.labelGap;
    const keep = it.type === "scalebar" ? (o, v) => keepScaleBar(o, (b) => { b.gap = v; }) : (o, v) => { o.gap = v; };
    out.push(numField("Gap to text", gap, "pt", (v) => set(gapLabel, (o) => keep(o, Math.max(v, 0))),
      { min: 0, step: 0.1, bind: "gap", mixed: mx("gap") }),
    h("p", { class: "hint" }, `From ${bar} to the letters themselves (0 pt touches). The bar stays put; the yellow diamond `
      + "on the page drags the text nearer or further."));
    return out;
  },
  // A scale bar's or bracket's outline: round its bar or lines, round its label's letters (a
  // halo), or both, each with its own switch; one colour, thickness and transparency for both, and
  // the Sides (and a dashed bracket's Gaps) for the bar or lines
  figureOutlineSection(it) {
    const o = it.outline, mx = (k) => this.mx(k), bar = it.type === "scalebar";
    const lines = !!o && o.lines !== false, text = !!o?.text;
    const start = (x) => ({ color: luminance(parseHex(bar ? x.color || "#ffffff" : bracketStroke(x).color) || "#000000") > 0.4
      ? "#000000" : "#ffffff", width: 0.5, opacity: 1 });
    // Each switch on its own: off with the other off too, the outline goes
    const flip = (key, on) => this.edit(on ? "Add outline" : "Remove outline", (x) => {
      const cur = x.outline ? { ...x.outline } : { ...start(x), lines: false };
      if (key === "lines") { if (on) delete cur.lines; else cur.lines = false; } else if (on) cur.text = true; else delete cur.text;
      x.outline = cur.lines === false && !cur.text ? null : cur;
    });
    const ticks = [
      checkField(bar ? "Outline round the bar" : "Outline round its lines", lines, (on) => flip("lines", on),
        { mixed: mx("outline") || mx("outline.lines") }),
      checkField("Outline round the text", text, (on) => flip("text", on), { mixed: mx("outline") || mx("outline.text") })];
    const look = bar ? { type: "shape", geom: "rect", fill: { color: it.color || "#ffffff" }, stroke: null, outline: o }
      : { ...it, type: "line", stroke: bracketStroke(it), outline: o };
    return this.outlineSection(look, { ticks, hint: `A band of another colour round the ${bar ? "bar" : "lines"} and, with its own `
      + "switch, round each letter of the label: a dark edge keeps a white scale bar and its length readable on a bright photo."
      + (o && lines ? (bar ? " Outside, Inside and Both sides: of the bar." : " Left side, Right side and Both sides: of the lines.") : "") });
  },
  // The Check's guess at a picture's kind, named in the Kind list's Automatic choice
  async guessKind(asset, assetId, field) {
    try {
      const guess = (await rpc("picture_kinds", { [assetId]: asset }))[assetId];
      const opt = field.querySelector('option[value="auto"]');
      if (guess && opt) opt.textContent = `Automatic (looks like ${KIND_NAMES[guess]})`;
    } catch { /* it stays "Automatic" */ }
  },
  // The Copy button beside a picture's file name: a click copies the name as shown, Option-click
  // (Alt-click) the full path of its file on disk, as Enter and Option+Enter do from the keyboard
  // (taken here: the page's Enter would start cropping). Its callout says when there's no path
  // (setPath, from updateLinkStatus)
  fileNameCopy(a) {
    const name = "Copy file name", alt = `${isMac ? "Option" : "Alt"}-click`;
    const b = h("button", { type: "button", class: "btn icon-btn small copy-name", "aria-label": name, "data-tip-name": name }, icon("copy"));
    b.setPath = (why) => {
      const desc = `Copies ${a.name}. ${why ? `No path to copy: ${why}` : `${alt} copies the full path of its file on disk`}`;
      b.title = desc;
      b.dataset.tipDesc = desc;
    };
    b.setPath(fileOf(a) ? null : "it's stored in this document only");
    b.addEventListener("click", (e) => this.app.copyPictureFiles(e.altKey));
    b.addEventListener("keydown", (e) => {
      if (e.key !== "Enter" && e.key !== " ") return;
      e.preventDefault();
      e.stopPropagation();
      this.app.copyPictureFiles(e.altKey);
    });
    return b;
  },
  async updateLinkStatus(asset, assetId, el, copy = null) {
    try {
      const st = await rpc("link_status", { [assetId]: asset }, store.path);
      const s = st[assetId];
      copy?.setPath({ missing: "its linked file wasn't found", embedded: "it's stored in this document only" }[s] || null);
      const src = asset.variants[asset.primary]?.src;
      const label = { linked: "🔗 Linked — updates when the file changes", missing: "⚠ Linked file not found — using the stored copy",
        embedded: "📦 Stored in this document only" }[s] || s;
      el.textContent = label;
      el.className = `link-status ${s}`;
      if (src) el.title = src;
    } catch { el.textContent = ""; }
  },
  // Which shape it is, its adjustments (the yellow handles' values) and corner rounding
  geometrySection(it) {
    const info = shapeCatalog.shapes[it.geom];
    const kids = [];
    if (it.geom !== "custom") {
      const groups = it.part === "base" ? [["With title tabs", ["rect", "ellipse"]]] : shapeCatalog.groups.map((g) => [g.title, g.shapes]);
      if (it.part !== "base" && !shapeCatalog.groups.some((g) => g.shapes.includes(it.geom))) groups.push(["From PowerPoint", [it.geom]]);
      kids.push(pictureField("Shape", it.geom, groups.flatMap(([heading, geoms]) => [{ heading },
        ...geoms.map((geom) => ({ value: geom, label: shapeName(geom), picture: () => shapePicture(geom) }))]), (v) => this.edit("Change shape", (o) => {
        o.geom = v;
        o.adj = {};
        if (!shapeCatalog.shapes[v]?.open) { o.arrow_start = null; o.arrow_end = null; }
      })));
    }
    const fields = (info?.adjust || []).map((a) => numField(a.label, (it.adj?.[a.name] ?? a.default) * a.factor, a.unit,
      (v) => this.setAdjust(it.id, a, v), { step: 1, min: a.unit === "deg" || a.min === null ? undefined : a.min * a.factor,
        max: a.unit === "deg" || a.max === null ? undefined : a.max * a.factor }));
    const roundable = info?.corners || it.geom === "custom";
    if (roundable) fields.push(numField("Corner rounding", (it.rounding || 0) * 100, "%", (v) => this.edit("Corner rounding", (o) => {
      o.rounding = Math.min(Math.max(v, 0), 100) / 100;
      if (!o.rounding) delete o.rounding;
    }), { min: 0, max: 100, step: 5 }));
    for (let i = 0; i < fields.length; i += 2) kids.push(fields[i + 1] ? row(fields[i], fields[i + 1]) : fields[i]);
    if (it.geom === "custom") {
      kids.push(this.roundField([it.round_joins || 0], (on, r) => this.app.roundShape(it.id, on, r), ROUND_SHAPE_TIP));
      kids.push(button("Edit this shape's points and curves on the page", () => canvas.startPointEdit(it.id), "Edit points"));
    } else if (it.geom !== "arc") {
      kids.push(button("Make this a freeform shape of the same outline, whose points you can move", () => this.app.run("makeEditable"),
        "Make editable shape"));
    }
    if (it.geom === "arc") {
      kids.push(button("Turn this arc into a curve with points you can drag", () => this.app.run("shapeToCurve"), "Make editable curve"));
      kids.push(h("p", { class: "hint" }, "The curve passes through points along the arc, so its shape may shift by a fraction of a point."));
    }
    const hints = [];
    if (info?.adjust?.length) hints.push("Drag the yellow handles on the page to adjust the shape.");
    if (/^star\d+$/.test(it.geom)) hints.push("Inner radius is a percentage of the outer radius.");
    if (roundable) hints.push("Corner rounding: 0% keeps the corners sharp; 100% is as round as the shape allows.");
    if (it.geom === "custom") hints.push("Round joins rounds only those that turn inwards. Double-click the shape to edit its points, which stay where they are.");
    if (hints.length) kids.push(h("p", { class: "hint" }, hints.join(" ")));
    return section("Shape", kids);
  },
  // A typed adjustment, kept inside the range its handle allows on this shape
  async setAdjust(id, a, shown) {
    let v = shown / a.factor;
    if (a.unit === "deg") v = ((v % 360) + 360) % 360;
    const it = store.item(id);
    if (!it) return;
    const stored = await rpc("clamp_adjust", { geom: it.geom, frame: it.frame, adj: it.adj }, a.name, v);
    this.edit(a.label, (o) => { o.adj = { ...(o.adj || {}), [a.name]: stored }; });
    if (Math.abs(stored - v) > 1e-6) {
      announce(`${a.label} goes up to ${fmt(stored * a.factor, 1)}${a.unit === "deg" ? "°" : "%"} on this shape`);
    }
  },
  fillSection(it) {
    const f = it.fill, g = f?.gradient;
    const mode = !f ? "none" : g ? (g.type === "radial" ? "radial" : "linear") : "solid";
    const opts = [["none", "No fill"], ["solid", "Colour"], ["linear", "Linear gradient"], ["radial", "Radial gradient"]];
    const kids = [pictureField("Fill", mode, opts.map(([value, label]) => ({ value, label, picture: () => fillPicture(it, value) })), (v) => this.edit("Fill", (o) => {
      if (v === "solid" && o.fill && !o.fill.gradient) return;   // (with several objects: a colour fill keeps its colour)
      const old = o.fill, og = old?.gradient;
      if (v === "none") o.fill = null;
      else if (v === "solid") o.fill = og ? { color: og.stops[0].color, opacity: og.stops[0].opacity ?? 1 }
        : { color: old?.color || "#ffffff", opacity: old?.opacity ?? 1 };
      else {
        // From the fill's colour to white, or the gradient it had, top to bottom (radial: from the middle)
        const stops = og?.stops || [{ pos: 0, color: old?.color || "#ffffff", opacity: old?.opacity ?? 1 },
          { pos: 1, color: "#ffffff", opacity: old?.opacity ?? 1 }];
        const gradient = v === "radial" ? { type: "radial", center: og?.center || [0.5, 0.5], stops }
          : { type: "linear", angle: og?.angle ?? 90, scaled: og?.scaled ?? false, stops };
        o.fill = { color: stops[0].color, opacity: 1, gradient };
      }
    }), { mixed: this.mx("fill") })];
    if (mode === "solid" && !this.mx("fill")) kids.push(row(
      colorField("Fill colour", f.color, (v, sw) => this.edit("Fill colour", (o) => { o.fill = linked({ ...o.fill, color: v }, sw); }),
        this.mx("fill.swatch") ? null : f.swatch, { mixed: this.mx("fill.color") }),
      transparencyField("Fill transparency", f.opacity, (op) => this.edit("Fill transparency", (o) => { o.fill = { ...o.fill, opacity: op }; }),
        { mixed: this.mx("fill.opacity") })));
    // (several objects: their gradients' stops only when they all have the same gradient)
    if (g && !this.mx("fill") && !this.mx("fill.gradient")) kids.push(...this.gradientFields(g));
    if (f) kids.push(this.fillReachField(it));
    return section("Fill", kids);
  },
  // Where the fill stops against its lines (fillreach.py): their middle, inner edge or outer
  // edge, which shows only through dashed, dotted or see-through lines (greyed out otherwise)
  fillReachField(it) {
    const shows = (st) => !!st && ((st.dash && st.dash !== "solid") || (st.opacity ?? 1) < 1);
    const lines = it.geom === "region" ? (it.region?.items || []).map((id) => store.item(id)?.stroke) : [it.stroke];
    return pictureField("Fill reaches", it.fill_reach || "middle", [["middle", "Middle of the line"], ["inner", "Inner edge of the line"],
      ["outer", "Outer edge of the line"]].map(([value, label]) => ({ value, label, picture: () => reachPicture(it, value) })),
    (v) => this.edit("Fill reaches", (o) => {
      if (v === "middle") delete o.fill_reach;
      else o.fill_reach = v;
    }), { disabled: lines.some(shows) || this.mixedLook ? null : "For dashed, dotted or see-through lines", mixed: this.mx("fill_reach") });
  },
  // A gradient's direction (linear) or starting point (radial), and its colour stops, each with
  // a position and a transparency
  gradientFields(g) {
    const setG = (label, fn) => this.edit(label, (o) => {
      const gr = JSON.parse(JSON.stringify(o.fill.gradient));
      fn(gr);
      gr.stops.sort((a, b) => a.pos - b.pos);
      o.fill = { ...o.fill, color: gr.stops[0].color, gradient: gr };
    });
    const out = [gradientBar(g)];
    if (g.type === "radial") {
      const at = CENTRES.find(([, c]) => c[0] === g.center?.[0] && c[1] === g.center?.[1])?.[0] || "middle";
      out.push(pictureField("Gradient from", at, CENTRES.map(([value, centre, label]) => ({ value, label,
        picture: () => fillPicture({ fill: { gradient: g } }, "radial", centre) })),
        (v) => setG("Gradient centre", (gr) => { gr.center = CENTRES.find(([k]) => k === v)[1].slice(); })));
    } else {
      out.push(numField("Gradient angle", g.angle ?? 0, "deg", (v) => setG("Gradient angle", (gr) => {
        gr.angle = ((v % 360) + 360) % 360;
      }), { step: 15 }));
    }
    g.stops.forEach((st, i) => {
      const n = i + 1;
      out.push(h("div", { class: "grad-stop" },
        row(colorField(`Stop ${n} colour`, st.color, (v, sw) => setG("Gradient colour", (gr) => { linked(gr.stops[i], sw).color = v; }), st.swatch),
          numField(`Stop ${n} position`, st.pos * 100, "%", (v) => setG("Gradient stop position", (gr) => {
            gr.stops[i].pos = Math.min(Math.max(v / 100, 0), 1);
          }), { min: 0, max: 100, step: 5 })),
        row(transparencyField(`Stop ${n} transparency`, st.opacity, (op) => setG("Gradient transparency", (gr) => { gr.stops[i].opacity = op; })),
          g.stops.length > 2 ? button(`Remove colour stop ${n}`, () => setG("Remove gradient stop", (gr) => { gr.stops.splice(i, 1); }),
            "Remove stop", "small") : null)));
    });
    out.push(row(button("Add a colour stop in the widest gap", () => setG("Add gradient stop", addGradientStop), "Add stop", "small"),
      button("Reverse the gradient's colours", () => setG("Reverse gradient", (gr) => {
        gr.stops = gr.stops.map((s) => ({ ...s, pos: 1 - s.pos }));
      }), "Reverse", "small")));
    return out;
  },
  // opts.title in place of "Line" (a picture's Border), opts.lead: fields to go first
  strokeSection(it, opts = {}) {
    const st = it.stroke;
    const kids = [...(opts.lead || [])];
    // (with several objects: lines keep theirs, and a line added keeps any there already)
    if (it.type !== "line") kids.push(pictureField("Line", st ? "solid" : "none", [["none", "No line"], ["solid", "Line"]]
      .map(([value, label]) => ({ value, label, picture: () => linePicture(st, value === "solid") })), (v) =>
      this.edit(v === "none" ? "Remove line" : "Add line", (o) => {
        if (v === "none" && o.type === "line") return;
        o.stroke = v === "none" ? null : o.stroke || { color: "#000000", width: this.app.prefs.stroke_width || 1, dash: "solid", cap: "round", join: "round", opacity: 1 };
      }), { mixed: this.mx("stroke") }));
    if (st) {
      const set = (label, key, conv = (v) => v) => (v) => this.edit(label, (o) => { o.stroke = { ...o.stroke, [key]: conv(v) }; });
      kids.push(row(colorField("Line colour", st.color || "#000000",
        (v, sw) => this.edit("Line colour", (o) => { o.stroke = linked({ ...o.stroke, color: v }, sw); }),
        this.mx("stroke.swatch") ? null : st.swatch, { mixed: this.mx("stroke.color") }),
        numField("Line width", st.width ?? 1, "pt", set("Line width", "width", (v) => Math.max(v, 0)),
          { min: 0, step: 0.25, mixed: this.mx("stroke.width") })));
      kids.push(pictureField("Dash", typeof st.dash === "string" ? st.dash : "solid",
        DASHES.map(([value, label]) => ({ value, label, picture: () => dashPicture(st, value) })), set("Dash", "dash"),
        { mixed: this.mx("stroke.dash") }));
      // How close the dashes or dots are: their gaps as a percentage of the style's (lower is
      // denser), the dashes keeping their length
      const dashed = (st.dash && st.dash !== "solid") || this.mx("stroke.dash");
      if (dashed) {
        kids.push(numField("Dash spacing", (st.dash_spacing ?? 1) * 100, "%", (v) => this.edit("Dash spacing", (o) => {
          const f = Math.max(v, 0) / 100;
          o.stroke = { ...o.stroke };
          if (Math.abs(f - 1) < 1e-9) delete o.stroke.dash_spacing;
          else o.stroke.dash_spacing = f;
        }), { min: 0, max: 1000, step: 10, mixed: this.mx("stroke.dash_spacing") }),
        h("p", { class: "hint" }, "The gaps between dashes or dots: 100% as the style has them, lower is denser."));
      }
      // Dashed lines get a dash (or dot) on every corner and end, evenly spaced between them;
      // unticked, the pattern runs on regardless of corners, as in PowerPoint
      if (dashed) {
        kids.push(checkField("Even dashes: one on every corner and end", st.even_dashes !== false, (on) =>
          this.edit(on ? "Even dashes" : "PowerPoint dash spacing", (o) => {
            o.stroke = { ...o.stroke };
            if (on) delete o.stroke.even_dashes;
            else o.stroke.even_dashes = false;
          }), { mixed: this.mx("stroke.even_dashes") }));
      }
      kids.push(row(pictureField("Ends", st.cap || "flat", [["round", "Round"], ["flat", "Flat"], ["square", "Square"]]
        .map(([value, label]) => ({ value, label, picture: () => capPicture(st, value) })), set("Line ends", "cap"), { mixed: this.mx("stroke.cap") }),
      pictureField("Corners", st.join || "round", [["round", "Round"], ["miter", "Sharp"], ["bevel", "Bevelled"]]
        .map(([value, label]) => ({ value, label, picture: () => joinPicture(st, value) })), set("Corners", "join"), { mixed: this.mx("stroke.join") })));
      kids.push(transparencyField("Line transparency", st.opacity, (op) => this.edit("Line transparency", (o) => { o.stroke = { ...o.stroke, opacity: op }; }),
        { mixed: this.mx("stroke.opacity") }));
    }
    kids.push(...(opts.tail || []));
    return section(opts.title || "Line", kids);
  },
  // A contour in a second colour around the whole arrow or shape (lines, heads and fill)
  // opts.ticks: switches in place of "Outline around it" (a scale bar's or bracket's two); opts.hint
  // in place of the usual words
  outlineSection(it, opts = {}) {
    const o = it.outline, k = outlineKind(it), inside = k.filled || k.encloses, sides = outlineSides(k);
    const kids = opts.ticks ? [...opts.ticks] : [checkField("Outline around it", !!o, (on) => this.edit(on ? "Add outline" : "Remove outline", (x) => {
      x.outline = on ? x.outline || { color: contrastingOutline(x), width: 1, opacity: 1 } : null;
    }), { mixed: this.mx("outline") })];
    if (o) {
      const set = (label, key) => (v) => this.edit(label, (x) => { x.outline = { ...x.outline, [key]: v }; });
      kids.push(row(colorField("Outline colour", o.color,
        (v, sw) => this.edit("Outline colour", (x) => { x.outline = linked({ ...x.outline, color: v }, sw); }),
        this.mx("outline.swatch") ? null : o.swatch, { mixed: this.mx("outline.color") }),
        numField("Outline thickness", o.width ?? 1, "pt", (v) => set("Outline thickness", "width")(Math.max(v, 0.05)),
          { min: 0.05, step: 0.25, mixed: this.mx("outline.width") })));
      kids.push(transparencyField("Outline transparency", o.opacity, (op) => set("Outline transparency", "opacity")(op),
        { mixed: this.mx("outline.opacity") }));
      // Sides and Gaps each change only their half of the type; every choice is offered, greyed
      // out with the reason where it would change nothing yet. (A line made from a closed one keeps
      // its left or right side, shown as it is)
      const look = outlineLook(o.type, k);
      if (!sides.some(([v]) => v === look.sides)) sides.push([look.sides, look.sides === "left" ? "Left side" : "Right side"]);
      const pick = (label, part) => (v) => set(label, "type")(outlineType(part === "sides" ? v : look.sides, part === "gaps" ? v : look.gaps));
      kids.push(row(
        pictureField("Sides", look.sides, sides.map(([value, label]) => ({ value, label,
          picture: () => outlinePicture(it, outlineType(value, look.gaps), inside) })), pick("Outline sides", "sides"),
        { disabled: k.lined || k.filled ? null : "For something with a line or a fill", mixed: this.mx("outline.type") }),
        pictureField("Gaps", look.gaps, OUTLINE_GAPS.map(([value, label]) => ({ value, label,
          picture: () => outlinePicture(it, outlineType(look.sides, value), inside) })), pick("Outline gaps", "gaps"),
        { disabled: k.dashed || this.mixedLook ? null : "For dashed and dotted lines", mixed: this.mx("outline.type") })));
    }
    kids.push(opts.hint ? h("p", { class: "hint" }, opts.hint) : h("p", { class: "hint" }, "A band of another colour around everything it draws, e.g. a white edge that keeps a black arrow "
      + "visible on a photo."
      + (!o ? "" : inside ? ` Outside: only outside the shape. Inside: only inside it${k.filled ? ", over the fill" : ""}. Both sides: `
        + `along both sides of the ${k.lined ? "line" : "edge"}.`
        : " Left side or Right side: one side of the line, going from its start to its end. Both sides: along both sides.")
      + (o && k.dashed ? " Gaps filled: the outline runs on through the line's gaps. Gaps empty: it goes only round each dash or dot." : "")));
    return section("Outline", kids);
  },
  endsSection(it) {
    const end = (key, label) => {
      const spec = it[key];
      const out = [row(pictureField(label, spec?.type || "none", HEADS.map(([value, name]) => ({ value, label: name,
        picture: () => headPicture(it, key, value, spec?.w || "med") })), (v) => this.edit("Arrowhead", (o) => {
        o[key] = v === "none" ? null : { ...(o[key] || {}), type: v, w: o[key]?.w || "med", len: o[key]?.len || "med" };
      }), { mixed: this.mx(key) }), pictureField(`${label} size`, spec?.w || "med", SIZES.map(([value, name]) => ({ value, label: name,
        picture: () => headPicture(it, key, spec?.type || "triangle", value) })), (v) => this.edit("Arrowhead size", (o) => {
        if (o[key]) o[key] = { ...o[key], w: v, len: v };
      }), { disabled: spec ? null : "Choose an arrowhead first", mixed: this.mx(`${key}.w`) }))];
      if (spec && ROUNDED_HEADS.includes(spec.type)) {
        out.push(numField(`${label} rounding`, (spec.rounding || 0) * 100, "%", (v) => this.edit("Arrowhead rounding", (o) => {
          if (!o[key] || !ROUNDED_HEADS.includes(o[key].type)) return;
          o[key] = { ...o[key], rounding: Math.min(Math.max(v, 0), 100) / 100 };
          if (!o[key].rounding) delete o[key].rounding;
        }), { min: 0, max: 100, step: 5, mixed: this.mx(`${key}.rounding`) }));
      }
      return out;
    };
    const rounded = [it.arrow_start, it.arrow_end].some((s) => s && ROUNDED_HEADS.includes(s.type));
    return section("Arrowheads", [...end("arrow_start", "Start"), ...end("arrow_end", "End"),
      button("Swap start and end arrowheads", () => this.edit("Swap arrowheads", (o) => { [o.arrow_start, o.arrow_end] = [o.arrow_end, o.arrow_start]; }), "Swap ends"),
      rounded ? h("p", { class: "hint" }, "Rounding: 0% is a sharp point; 100% is fully rounded. The rounded tip still ends on the line's end point.") : null]);
  },
  textSection(it) {
    const body = it.text || { paragraphs: [{ runs: [] }] };
    // What it works on: while typing in it, the words highlighted (or, with only the caret, what's
    // typed next), as the Home tab's Text section; otherwise all the text of the objects selected.
    // Its fields and buttons show that text's look, "Mixed" where it differs (textRibbon.look)
    const ids = it.tab || it.part === "base" ? [it.id] : [...store.selection], target = () => (canvas.editing?.id === it.id ? textRibbon.target() : { ids });
    const runs = () => { const t = target(); return t ? textRibbon.look(t).runs : []; };
    const look = lookOf(runs()), now = runs();
    const mixed = (k) => look[k] === MIXED_LOOK;
    const setRuns = (label, fn) => textRibbon.change(label, { run: fn }, target());
    const align = body.paragraphs[0]?.align || "l";
    // Its text style: the one its paragraphs use, whether this text has been changed from it
    const styles = store.doc.text_styles || [];
    const st = styles.find((x) => body.paragraphs.some((p) => p.style === x.id));
    const changed = st && body.paragraphs.some((p) => p.style === st.id && differs(p, st));
    const styleKids = [selectField("Text style", st ? st.id : "", [["", "None"], ...styles.map((x) => [x.id, x.name])], (v) => {
      const pick = styles.find((x) => x.id === v);
      if (canvas.editing?.id !== it.id) return this.app.applyTextStyle(v);
      canvas.changeText(pick ? "Text style" : "No text style", { para: (p) => { if (pick) applyToParagraph(p, pick); else delete p.style; } }, target());
    })];
    if (changed) {
      styleKids.push(h("p", { class: "hint" }, `This text differs from ${st.name}.`), h("div", { class: "button-row" },
        button(`Put this text back to ${st.name}`, () => this.app.clearTextChanges(), "Clear changes"),
        button(`Change ${st.name} to look like this text, with the text using it`, () => this.app.redefineTextStyle(st.id, store.item(it.id)),
          "Update the style to match")));
    }
    styleKids.push(h("div", { class: "button-row" }, button("Make a new text style from this text", () => this.app.newTextStyle(),
      "New style from this text…")));
    const swatch = common(now.map((r) => r.swatch || null));
    // Bold, italic, underline: the Home tab's switches (textRibbon.toggle, which says what it did)
    const switchButton = (label, key, content) => {
      const state = switchState(now, (r) => r[key]);
      const b = button(label, () => textRibbon.toggle(key, target()), content, `toggle ${key}`);
      b.setAttribute("aria-pressed", state === "mixed" ? "mixed" : state ? "true" : "false");
      b.addEventListener("mousedown", (e) => e.preventDefault());   // (the words typed in stay highlighted)
      return b;
    };
    this.textLook = JSON.stringify(look);
    const whole = canvas.editing?.id === it.id ? { typing: true, id: it.id, whole: true } : { ids };   // (the whole text, also while typing in it)
    return section("Text", [
      ...styleKids,
      button("Edit text", () => canvas.startEdit(it.id), "Edit text…"),
      textField("Font", mixed("font") ? null : look.font ?? "Helvetica", (v) => textRibbon.setFont(v, target()),
        { choices: () => fontChoices(this.app.fonts, store.doc, mixed("font") ? null : look.font), mixed: mixed("font") }),
      row(numField("Size", mixed("size") ? 6 : look.size ?? 6, "pt", (v) => textRibbon.setSize(Math.max(v, 0.5), target()),
        { min: 0.5, step: 0.5, mixed: mixed("size") }),
      colorField("Text colour", mixed("color") ? "#000000" : look.color ?? "#000000", (v, sw) => textRibbon.setColour(v, sw, target()),
        // (the eyedropper colours the words highlighted when it was switched on: a click on the
        // page to pick can move the text's selection, as the Home tab's eyedropper, textRibbon.eyedropTo)
        swatch || null, { mixed: mixed("color"), eyedropTo: () => { const t = target(); return (c) => textRibbon.setColour(c, null, t); } })),
      h("div", { class: "button-row" },
        switchButton("Bold", "bold", "B"),
        switchButton("Italic", "italic", "I"),
        switchButton("Underline", "underline", "U"),
        this.scriptButton("Superscript", 1, now, target, "x²"),
        this.scriptButton("Subscript", -1, now, target, "x₂")),
      this.symbolsField(),
      radioField("Align", align, [["l", "Left"], ["ctr", "Centre"], ["r", "Right"]],
        (v) => canvas.changeText("Align text", { para: (p) => { p.align = v; } }, target())),
      radioField("Vertical position", body.anchor || "t", [["t", "Top"], ["ctr", "Middle"], ["b", "Bottom"]],
        (v) => canvas.changeText("Text position", { body: (x) => { x.anchor = v; } }, whole)),
      ...this.wordsPlace(it, ids, whole),
      ...(it.tab ? [] : [checkField("Wrap text in the box", body.wrap !== false, (on) => this.edit("Wrap", (o) => { o.text.wrap = on; })),
      checkField("Resize the box to fit the text", body.autofit === "shape", (on) => this.edit("Autofit", (o) => { o.text.autofit = on ? "shape" : "none"; }))]),
      // Kerning: on for text made since mosaic kerned; text from before keeps its spacing until turned on
      checkField("Kerning",
        body.paragraphs.some((p) => (p.runs || []).some((r) => r.kern)),
        (on) => canvas.changeText(on ? "Kerning on" : "Kerning off", { run: (r) => { if (on) r.kern = true; else delete r.kern; } }, whole)),
      h("p", { class: "hint" }, "Kerning sets letter pairs such as Ty and AV closer, as the font says."),
    ]);
  },

  // What top, middle and bottom go by, and the words' shift from there, as they read (wordplace.js): for the objects
  // selected (ids), or the whole text being typed in
  wordsPlace(it, ids, whole) {
    const texts = (it.tab ? [it] : ids.map((id) => store.item(id))).map((x) => x?.text).filter(Boolean), shifts = texts.map(shiftOf), bys = new Set(texts.map(byOf));
    const differ = (i) => new Set(shifts.map((v) => v[i])).size > 1, [dx, dy] = shifts[0] || [0, 0];
    const shift = (fn) => canvas.changeText("Shift text", { body: (x) => setShift(x, fn(shiftOf(x))) }, whole);
    const turned = texts.length === 1 && (it.rot || 0) % 180 ? " On an object turned on its side, along its words." : "";
    // (⌘ or Ctrl with the arrow keys: main.js, app.nudgeWords and tabtool.nudgeTabWords)
    const keys = ` ${this.app.mod.replace(/\+$/, "")} with the arrow keys moves them 0.1 pt the way the arrow points on the page, 1 pt with Shift`;
    return [tip(radioField("Line up by", bys.size === 1 ? [...bys][0] : null, BY, (v) => canvas.changeText("Line up text by", { body: (x) => setBy(x, v, !!it.tab) }, whole), { mixed: bys.size > 1 }), "Line up by", BY_TIP),
      row(tip(numField("Shift right", dx, "pt", (v) => shift(([, y]) => [v, y]), { step: 0.1, mixed: differ(0) }), "Shift right", `The words moved right from where they’d be, left below 0, as they read.${turned} The box stays as it is.${keys}`),
        tip(numField("Shift up", -dy || 0, "pt", (v) => shift(([x]) => [x, -v]), { step: 0.1, mixed: differ(1) }), "Shift up", `The words moved up from where they’d be, down below 0, as they read.${turned} The box stays as it is.${keys}`))];
  },

  // Raised (dir > 0) or lowered text: the Home tab's switch (textRibbon.script), on what the
  // section works on; ⌘⇧= and ⌘= while typing
  scriptButton(label, dir, runs, target, content) {
    const state = switchState(runs, (r) => (dir > 0 ? (r.baseline || 0) > 0 : (r.baseline || 0) < 0));
    const b = button(label + (dir > 0 ? ` (${this.app.mod}Shift+=)` : ` (${this.app.mod}=)`), () => textRibbon.script(dir, target()), content, "script");
    b.setAttribute("aria-pressed", state === "mixed" ? "mixed" : state ? "true" : "false");
    b.addEventListener("mousedown", (e) => e.preventDefault());
    return b;
  },
  // Symbols science needs: inserted where the cursor is while typing, or else at the end
  symbolsField() {
    const insert = (ch) => {
      if (canvas.editing) { document.execCommand("insertText", false, ch); return; }
      this.edit("Insert symbol", (o) => {
        const p = o.text.paragraphs[o.text.paragraphs.length - 1];
        const r = p.runs[p.runs.length - 1];
        if (r) r.t = (r.t || "") + ch;
        else p.runs.push({ ...DEFAULT_RUN, t: ch });
      });
    };
    const grid = (list) => h("div", { class: "symbol-grid" }, ...list.map(([ch, name]) => {
      const b = button(`Insert ${ch}, ${name}`, () => insert(ch), ch, "symbol");
      b.addEventListener("mousedown", (e) => e.preventDefault());   // keeps the cursor in the text
      return b;
    }));
    return h("details", { class: "symbols" }, h("summary", {}, "Symbols"), grid(SYMBOLS),
      h("p", { class: "hint" }, "Greek"), grid(GREEK));
  },
  // Several items ------------------------------------------------------------------------

  multiTabs(sel) {
    return [["arrange", "Arrange", [...this.alignSections(sel.length), section("Objects", [
      h("p", { class: "hint" }, sel.map((it) => itemLabel(it, store.doc)).slice(0, 6).join(", ") + (sel.length > 6 ? "…" : "")),
      h("div", { class: "button-row" }, button("Group", () => this.app.run("group"), "Group"),
        button("Delete", () => this.app.run("delete"), "Delete"))]),
    sel.every((it) => it.type === "bracket") ? section("Brackets", [
      button("Stack the brackets in tidy levels, the narrowest lowest", () => this.app.run("stackBrackets"), "Stack"),
      h("p", { class: "hint" }, "Brackets that don't overlap share a level; each level sits just above the one below.")]) : null]],
    this.figureTab(sel) || this.lookTab(sel)].filter(Boolean);
  },
  // Several scale bars, or several brackets: their own tab, each field showing what they share and
  // blank (Mixed) where they differ; a change goes to them all
  figureTab(sel) {
    const kind = ["scalebar", "bracket"].find((k) => sel.every((it) => it.type === k));
    if (!kind) return null;
    this.mixedLook = mixedFigure(sel);
    try {
      const it = sel[0], n = `${sel.length} ${kind === "scalebar" ? "scale bars" : "brackets"}`;
      return ["style", kind === "scalebar" ? "Scale bars" : "Brackets", kind === "scalebar"
        ? [this.scalebarSection(it, n), this.figureOutlineSection(it)]
        : [this.bracketSection(it, n), this.bracketLineSection(it), this.figureOutlineSection(it)]];
    } finally {
      this.mixedLook = null;
    }
  },
  // Several objects' looks at once (several selected, or a group): the Style tab's object style,
  // shape, fill, line, arrowheads and outline, for every line and shape among them, those inside
  // groups too (lookTargets). Each field shows what they share, blank ("Mixed") where they differ
  // (mx), and a change goes to each one that can take it (editLooks), as one undo step
  lookTab(items) {
    const all = lookTargets(items);
    if (!all.length) return null;
    const plain = (o) => o.type === "shape" && !o.textbox && o.geom !== "region";
    // (pictures whose borders are in a fused outline: its Line and Outline go to their borders too, as they're part of it)
    const borders = fusedBorders(items), asLine = borders.map((p) => ({ id: p.id, type: "line", stroke: lineOf(p), outline: p.outline }));
    const lined = [...all.filter((o) => hasPart(o, "stroke")), ...asLine], filled = all.filter((o) => takes(o, "fill"));
    const headed = all.filter((o) => takes(o, "arrow_start")), shaped = all.filter(plain);
    // What the fields show: the first one's look, each part from the first that has it
    const first = shaped[0] || all.find((o) => o.type === "shape") || all[0];
    const rep = JSON.parse(JSON.stringify(first));
    for (const [key, list] of [["stroke", lined], ["fill", filled], ["outline", all], ["arrow_start", headed], ["arrow_end", headed]]) {
      rep[key] = JSON.parse(JSON.stringify(list.find((o) => o[key])?.[key] ?? null));
    }
    rep.fill_reach = filled.find((o) => o.fill)?.fill_reach;
    const via = (want, around = null) => {
      const ctx = Object.create(this);
      ctx.edit = (label, fn) => this.editLooks(label, fn, want, all, around && borders.map((p) => p.id), around);
      return ctx;
    };
    this.mixedLook = mixedLooks(lined, filled, headed, shaped, [...all, ...asLine]);
    try {
      return ["style", "Style", [
        all.some((o) => o.type === "line" || o.type === "shape")
          ? this.multiObjectStyleSection(rep, all.filter((o) => o.type === "line" || o.type === "shape")) : null,
        shaped.length ? this.multiShapeSection(shaped, via) : null,
        filled.length ? this.fillSection.call(via((o, label) => takes(o, "fill")
          && (label === "Fill" || (/gradient/i.test(label) ? !!o.fill?.gradient : !!o.fill))), rep) : null,
        lined.length ? this.strokeSection.call(via((o, label) => hasPart(o, "stroke")
          && (label === "Add line" || label === "Remove line" ? o.type !== "bracket" : !!o.stroke), "border"),
        { ...rep, type: lined.every((o) => o.type === "line" || o.type === "bracket") ? "line" : "shape" }) : null,
        headed.length ? this.endsSection.call(via((o) => takes(o, "arrow_start")), rep) : null,
        this.outlineSection.call(via((o, label) => hasPart(o, "outline") && (label === "Add outline" || label === "Remove outline" || !!o.outline), "outline"), rep),
      ]];
    } finally {
      this.mixedLook = null;
    }
  },
  mx(path) { return !!this.mixedLook?.has(path); },
  // (borders: pictures in a fused outline, `around` what of theirs it changes: "border", their border as a line, as the
  // Border panel edits it, not added or taken off; "outline", the outline round it)
  editLooks(label, fn, want, targets, borders = null, around = null) {
    const ids = targets.map((o) => o.id);
    store.update(label, (doc) => {
      for (const id of ids) {
        const it = findDeep(doc.pages[store.pageIndex].items, id);
        if (it && want(it, label)) {
          upgradeItems([it]);   // (a bracket from before brackets had a line of their own)
          fn(it, doc);
        }
      }
      for (const id of borders || []) {
        const p = findDeep(doc.pages[store.pageIndex].items, id);
        if (!p?.border) continue;
        if (around === "outline") {
          if (label === "Add outline" || label === "Remove outline" || p.outline) fn(p, doc);
          continue;
        }
        if (label === "Add line" || label === "Remove line") continue;
        const { fade } = p.border, shim = { type: "line", stroke: lineOf(p) };
        fn(shim, doc);
        if (shim.stroke?.width > 0) p.border = fade ? { ...shim.stroke, fade } : shim.stroke;
        else { delete p.border; delete p.outline; }
      }
    });
  },
  // Several objects' object style: the one they share, or Mixed; a choice goes to them all
  multiObjectStyleSection(rep, all) {
    const styles = store.doc.object_styles || [], used = new Set(all.map((o) => o.object_style || ""));
    return section("Object style", [pictureField("Object style", used.size === 1 ? [...used][0] : "",
      [{ value: "", label: "None", picture: () => stylePicture(rep, null) },
        ...styles.map((x) => ({ value: x.id, label: x.name, picture: () => stylePicture(rep, x) }))],
      (v) => this.app.useObjectStyle(v), { mixed: used.size > 1 })]);
  },
  // Several shapes' kind and corner rounding (not freeform shapes' kind, nor text boxes)
  multiShapeSection(shaped, via) {
    const roundable = (o) => !!shapeCatalog.shapes[o.geom]?.corners || o.geom === "custom";
    const kids = [];
    const kinds = shaped.filter((o) => o.geom !== "custom"), round = shaped.filter(roundable);
    if (kinds.length) {
      const groups = shapeCatalog.groups.map((g) => [g.title, g.shapes]);
      const geom = kinds[0].geom;
      if (!this.mx("geom") && !shapeCatalog.groups.some((g) => g.shapes.includes(geom))) groups.push(["From PowerPoint", [geom]]);
      const ctx = via((o) => o.type === "shape" && !o.textbox && o.geom !== "region" && o.geom !== "custom");
      kids.push(pictureField("Shape", geom, groups.flatMap(([heading, geoms]) => [{ heading },
        ...geoms.map((g) => ({ value: g, label: shapeName(g), picture: () => shapePicture(g) }))]), (v) => ctx.edit("Change shape", (o) => {
        o.geom = v;
        o.adj = {};
        if (!shapeCatalog.shapes[v]?.open) { o.arrow_start = null; o.arrow_end = null; }
      }), { mixed: this.mx("geom") }));
    }
    if (round.length) {
      const ctx = via((o) => o.type === "shape" && roundable(o));
      kids.push(numField("Corner rounding", (round[0].rounding || 0) * 100, "%", (v) => ctx.edit("Corner rounding", (o) => {
        o.rounding = Math.min(Math.max(v, 0), 100) / 100;
        if (!o.rounding) delete o.rounding;
      }), { min: 0, max: 100, step: 5, mixed: this.mx("rounding") }),
      h("p", { class: "hint" }, "Corner rounding: 0% keeps the corners sharp; 100% is as round as the shape allows. "
        + "It goes to the shapes with corners."));
    }
    return kids.length ? section("Shape", kids) : null;
  },
  // Align, distribute and spacing, as in the ribbon's Arrange tab (one object aligns to the page)
  alignSections(n) {
    const b = (cmd, ic) => iconButton(this.app, cmd, ic);
    const align = section(n === 1 ? "Align to page" : "Align", [h("div", { class: "button-row icons" },
      b("alignLeft", "alignLeft"), b("alignCenter", "alignCenter"), b("alignRight", "alignRight"),
      b("alignTop", "alignTop"), b("alignMiddle", "alignMiddle"), b("alignBottom", "alignBottom"))]);
    if (n === 1) return [align];
    return [align,
      section("Distribute", [h("div", { class: "button-row icons" },
        b("distributeLeft", "distLeft"), b("distributeCenter", "distCenter"), b("distributeRight", "distRight"),
        b("distributeTop", "distTop"), b("distributeMiddle", "distMiddle"), b("distributeBottom", "distBottom"))]),
      section("Spacing", [h("div", { class: "button-row icons" }, b("distributeH", "spaceH"), b("distributeV", "spaceV")),
        h("div", { class: "row" }, gapField(this.app, "h"), gapField(this.app, "v")),
        h("p", { class: "hint" }, "The buttons space them evenly. The gaps are as they are now; type one for exactly that gap.")]),
      section("Align to", [alignToField(this.app), h("p", { class: "hint" },
        `Key object: the one that stays put. ${isMac ? "Option" : "Alt"}-click one of the selected objects to make it the key; `
        + "it lasts until the selection changes.")])];
  },
};

// Which tab opens first for each kind of object (until another is chosen)
// The lines and shapes among objects, those inside groups too (not a clipping mask's shape, which
// isn't drawn): what several objects' Style tab works on
// The pictures among objects, those in groups too, whose borders are part of a fused outline (fuse.js)
const fusedBorders = (items) => fuseMembers(items).filter((p) => p.type === "picture" && fusedAround(store.items(), p.id));
function lookTargets(items) {
  const out = [];
  const walk = (list) => {
    for (const it of list) {
      if (it.type === "group") walk(it.clip ? it.items.slice(0, -1) : it.items);
      else if (it.part === "fill") continue;   // (a callout's frame's fill: the Callout panel's)
      else if (it.type === "line" || it.type === "shape" || it.type === "bracket" || it.type === "scalebar") out.push(it);
    }
  };
  walk(items);
  return out;
}
// What part of a look an object can take: lines' and shapes' (objectstyles.takes), a bracket's
// line and outline, a scale bar's outline
const hasPart = (o, key) => takes(o, key) || (o.type === "bracket" && (key === "stroke" || key === "outline"))
  || (o.type === "scalebar" && key === "outline");
// Where several scale bars or brackets differ, by field (as mixedLooks for lines and shapes): their
// own fields, the gap where their letters are, a bracket's ticks, and their line and outline parts
const FIGURE_DEFAULT = { font: "Helvetica", size: 6, bold: false, italic: false, text_style: "", ends: "square", opacity: 1,
  thickness: 2, color: "#ffffff", label: "above", dir: "up", unit: "µm", swatch: null };
function mixedFigure(items) {
  const out = new Set();
  const differ = (path, list, get) => {
    if (new Set(list.map((o) => JSON.stringify(get(o) ?? null))).size > 1) out.add(path);
  };
  for (const k of ["length", "unit", "label", "color", "swatch", "thickness", "ends", "opacity", "font", "size", "bold", "italic",
    "text_style", "dir"]) differ(k, items, (o) => o[k] ?? FIGURE_DEFAULT[k]);
  differ("gap", items, (o) => Math.round((o.gap ?? canvas.els.get(o.id)?.labelGap ?? 0) * 100) / 100);
  differ("corner", items, (o) => o.anchor?.corner || "br");
  differ("ticks", items, (o) => (o.type !== "bracket" ? null : across(o) ? Math.round(Math.max(o.frame[3] - labelRoom(o), 0) * 1000) : o.tick ?? 4));
  const parts = { stroke: (o) => (o.type === "bracket" ? bracketStroke(o) : null), outline: (o) => o.outline };
  const own = { lines: true, text: false };
  for (const [part, get] of Object.entries(parts)) {
    differ(part, items, (o) => !!get(o));
    const have = items.filter(get);
    for (const sub of new Set([...have.flatMap((o) => Object.keys(get(o))), "lines", "text"])) {
      differ(`${part}.${sub}`, have, (o) => get(o)[sub] ?? own[sub] ?? PART_DEFAULT[sub]);
    }
  }
  return out;
}
// Where several objects' looks differ, by field ("stroke" whether they have a line, "stroke.width"
// its width among those that have one...): what inspector.mx asks
const PART_DEFAULT = { opacity: 1, dash: "solid", dash_spacing: 1, even_dashes: true, cap: "flat", join: "round", width: 1 };
function mixedLooks(lined, filled, headed, shaped, all) {
  const out = new Set();
  const differ = (path, list, get) => {
    if (new Set(list.map((o) => JSON.stringify(get(o) ?? null))).size > 1) out.add(path);
  };
  const parts = (key, list) => {
    differ(key, list, (o) => !!o[key]);
    const have = list.filter((o) => o[key]);
    for (const sub of new Set(have.flatMap((o) => Object.keys(o[key])))) differ(`${key}.${sub}`, have, (o) => o[key][sub] ?? PART_DEFAULT[sub]);
  };
  parts("stroke", lined);
  parts("outline", all);
  differ("fill", filled, (o) => (!o.fill ? "none" : o.fill.gradient ? (o.fill.gradient.type === "radial" ? "radial" : "linear") : "solid"));
  const fills = filled.filter((o) => o.fill);
  for (const sub of ["color", "opacity", "swatch", "gradient"]) differ(`fill.${sub}`, fills, (o) => o.fill[sub] ?? PART_DEFAULT[sub]);
  differ("fill_reach", fills, (o) => o.fill_reach || "middle");
  for (const key of ["arrow_start", "arrow_end"]) {
    differ(key, headed, (o) => o[key]?.type || "none");
    const have = headed.filter((o) => o[key]);
    differ(`${key}.w`, have, (o) => o[key].w || "med");
    differ(`${key}.rounding`, have.filter((o) => ROUNDED_HEADS.includes(o[key].type)), (o) => o[key].rounding || 0);
  }
  differ("object_style", all, (o) => o.object_style || "");
  differ("geom", shaped.filter((o) => o.geom !== "custom"), (o) => o.geom);
  differ("rounding", shaped.filter((o) => shapeCatalog.shapes[o.geom]?.corners || o.geom === "custom"), (o) => o.rounding || 0);
  return out;
}

const DEFAULT_TAB = { shape: "style", textbox: "text", line: "style", picture: "picture", group: "arrange", multi: "arrange",
  region: "style", scalebar: "scalebar", bracket: "bracket", titletab: "titletab" };
function kindKey(it) { return it.tab ? "titletab" : it.geom === "region" ? "region" : it.type === "shape" && it.textbox ? "textbox" : it.type; }

// Field builders ---------------------------------------------------------------------------

const MM_PT = 72 / 25.4;

// Which standard or journal size a page is, if it still has that size
// A journal's panel labels and text rules in words (journals.py): "a, b, c in bold 8 pt Helvetica";
// "Text 5–7 pt; fonts: Helvetica or Arial preferred. Check flags other text."
export function labelLook(l) {
  const letters = ["a", "b", "c"].map((c) => asLabel(c, l)).join(", ");
  return `${letters} in ${l.bold ? "bold " : ""}${fmt(l.size, 1)} pt ${l.font}`;
}
function textRules(t) {
  const sizes = t.min_pt != null && t.max_pt != null ? `${t.about ? "about " : ""}${fmt(t.min_pt, 1)}–${fmt(t.max_pt, 1)} pt`
    : t.min_pt != null ? `at least ${fmt(t.min_pt, 1)} pt` : t.max_pt != null ? `at most ${fmt(t.max_pt, 1)} pt` : "";
  const names = t.fonts?.length > 1 ? `${t.fonts.slice(0, -1).join(", ")} or ${t.fonts.at(-1)}` : t.fonts?.[0];
  const fonts = names ? `${t.fonts_only ? "only " : ""}${names}${t.fonts_only ? "" : " preferred"}` : "";
  if (!sizes && !fonts) return "";
  return `Text${sizes ? ` ${sizes}` : ""}${sizes && fonts ? "; fonts: " : fonts ? " fonts: " : ""}${fonts}. Check flags other text.`;
}
// A journal's line widths, picture resolution and files in words: "Lines 0.5–1.5 pt."
function lineRules(l) {
  const w = l.min_pt != null && l.max_pt != null ? `${l.about ? "about " : ""}${fmt(l.min_pt)}–${fmt(l.max_pt)} pt`
    : l.min_pt != null ? `at least ${fmt(l.min_pt)} pt` : l.max_pt != null ? `at most ${fmt(l.max_pt)} pt` : "";
  return w ? `Lines ${w}; Check flags thinner ones.` : "";
}
function pictureRules(p) {
  const vector = p.vector || [];
  const and = (list) => `${list.slice(0, -1).join(", ")}${list.length > 1 ? " and " : ""}${list.at(-1)}`;
  const each = [["photo", "photos"], ["combination", "photos with text or lines"], ["line_art", "line art"]]
    .filter(([k]) => p[k] && !vector.includes(k)).map(([k, what]) => `${fmt(p[k], 0)} dpi for ${what}`);
  const vec = [vector.includes("line_art") ? "line art as vector files" : "",
    vector.includes("combination") ? "text and lines over photos kept editable" : ""].filter(Boolean);
  const said = [each.length ? `pictures at least ${and(each)}` : "", vec.length ? and(vec) : ""].filter(Boolean).join("; ");
  return said ? `${said[0].toUpperCase()}${said.slice(1)} (a picture's kind is on its Picture tab).` : "";
}
const FORMAT_NAMES = { pdf: "PDF", svg: "SVG", png: "PNG", tiff: "TIFF", jpeg: "JPEG", eps: "EPS", pptx: "PowerPoint" };
function fileRules(e) {
  const list = (e.formats || []).map((f) => FORMAT_NAMES[f]);
  if (!list.length) return "";
  return `Files: ${list.length > 1 ? `${list.slice(0, -1).join(", ")} or ${list.at(-1)}` : list[0]}, in `
    + `${{ rgb: "RGB", rgb_preferred: "RGB (preferred) or CMYK", either: "RGB or CMYK",
      cmyk_preferred: "CMYK (preferred for print) or RGB", cmyk: "CMYK" }[e.colour || "either"]} colour`
    + `${e.max_mb ? `, ${e.firm === false ? "under" : "at most"} ${fmt(e.max_mb, 1)} MB each${e.firm === false ? " where possible" : ""}` : ""}.`;
}
// A journal's widest figure, in mm: its own limit (bioRxiv: 180 mm), else its widest type
export const widestOf = (j) => j.max_width_mm || Math.max(...j.types.map((t) => t.width_mm));
// The journals in the groups every list of them shows, as prose's Journal menu has them: each
// journal's publisher (the shared table's "publisher": Springer Nature, Cell Press, Wiley, ...;
// bioRxiv "In house"), your own under "My journals"; the groups, and the journals in each, in
// alphabetical order. [{ group, journals }]
export const MY_JOURNALS = "My journals";
export const journalGroup = (j) => (j.user ? MY_JOURNALS : j.publisher || "Other");
export function journalGroups(journals = []) {
  const abc = (a, b) => a.localeCompare(b);
  const groups = new Map();
  for (const j of [...journals].sort((a, b) => abc(a.name, b.name))) {
    const g = journalGroup(j);
    if (!groups.has(g)) groups.set(g, []);
    groups.get(g).push(j);
  }
  return [...groups].sort(([a], [b]) => (a === "Other") - (b === "Other") || abc(a, b)).map(([group, js]) => ({ group, journals: js }));
}
// The journals as a list's options in those groups: option(j) gives a journal's [value, text]
export const journalOptions = (journals, option = (j) => [j.name, j.name]) =>
  journalGroups(journals).map((g) => ({ group: g.group, options: g.journals.map(option) }));
// The journal a page's size preset names, or null
export const journalOf = (page, info) => (info.journals || []).find((j) => j.name === page?.preset?.journal) || null;
// A page's preset for a journal that takes any width (bioRxiv): its type when the page is one of its widths
export function journalPreset(j, width) {
  const t = j.types.find((x) => Math.abs(x.width_mm * MM_PT - width) < 0.05);
  return t ? { journal: j.name, type: t.name } : { journal: j.name };
}
export function pagePreset(page, info) {
  const near = (a, b) => Math.abs(a - b) < 0.05;
  const p = page.preset || {};
  const journal = (info.journals || []).find((j) => j.name === p.journal);
  const type = journal?.types.find((t) => t.name === p.type && near(t.width_mm * MM_PT, page.width)) || null;
  if (journal && type) return { journal, type, standard: null };
  // (a journal that takes any width keeps its page at a width of its own: no type)
  if (journal?.any_width) return { journal, type: null, standard: null };
  const standard = (info.standard_sizes || []).find((s) => near(s.width_mm * MM_PT, page.width)
    && near(s.height_mm * MM_PT, page.height)) || null;
  return { journal: null, type: null, standard };
}
// The standard sizes as a list's options in their groups (Paper, Slides, Posters), each with its
// size: len(mm) writes a length in the page units
export function standardOptions(standards = [], len) {
  const groups = [];
  for (const s of standards) {
    let g = groups.find((x) => x.group === s.group);
    if (!g) groups.push((g = { group: s.group, options: [] }));
    g.options.push([s.name, `${s.name} (${len(s.width_mm)} × ${len(s.height_mm)})`]);
  }
  return groups;
}

function digits(u) { return u === "in" || u === "cm" ? 3 : 2; }
function kindName(it) {
  if (it.tab) return "Title tab";
  if (it.geom === "region") return "Area fill";
  if (it.type === "picture") return it.equation ? "Equation" : "Picture";
  if (it.type === "line") return `${isCurved(it) ? "Curved " : ""}${it.arrow_start || it.arrow_end ? "arrow" : "line"}`.replace(/^./, (c) => c.toUpperCase());
  if (it.type === "group") return it.clip ? "Clipping mask" : it.grid ? "Grid layout" : it.editing_symbol ? "Symbol (editing)" : it.callout ? "Callout" : "Group";
  if (it.type === "symbol") return "Symbol copy";
  if (it.type === "scalebar") return "Scale bar";
  if (it.type === "bracket") return "Significance bracket";
  if (it.textbox) return "Text box";
  return shapeName(it.geom);
}
// Settings under a heading that folds them away; folded sections stay folded next time
export function section(title, children) {
  const folded = () => new Set(inspector.app?.prefs.inspector_closed || []);
  const d = h("details", { class: "section", open: !folded().has(title) }, h("summary", {}, title),
    h("div", { class: "section-body", role: "group", "aria-label": title }, ...children));
  d.addEventListener("toggle", () => {
    const set = folded();
    if (d.open !== set.has(title)) return;   // already as remembered
    if (d.open) set.delete(title); else set.add(title);
    inspector.app.rememberUi({ inspector_closed: [...set] });
  });
  return d;
}
// A control with what it does in its callout (labapp's tips.js)
export function tip(el, name, desc) {
  el.dataset.tipName = name;
  el.dataset.tipDesc = desc;
  return el;
}
export function row(...children) { return h("div", { class: "row" }, ...children); }
// A group's outline as a frame, as a shape's is before its turn: [x, y, width, height]
const groupFrame = (g) => turnedFrame([g], groupTurn(g))?.frame || [0, 0, 0, 0];
// The turn from angle `from` to angle `to`, the short way round (-180 to 180 degrees)
function turnFrom(from, to) { return ((((to - from) % 360) + 540) % 360) - 180; }
const sameAngle = (a, b) => Math.abs(turnFrom(a, b)) < 1e-6;
function label(text, id) { return h("label", { for: id }, text); }

// opts.mixed: the objects selected differ here, so it's blank ("Mixed") until a value is typed
const MIXED = "\u0000mixed";   // (a list's value while the objects selected differ)
export function numField(text, valuePt, unit, onCommit, opts = {}) {
  const id = `f${++fieldId}`;
  const isLen = unit in { pt: 1, mm: 1, cm: 1, in: 1, px: 1 };
  const shown = isLen ? toUnit(valuePt, unit) : valuePt;
  const input = h("input", { id, type: "number", inputmode: "decimal", value: opts.mixed ? "" : fmt(shown, isLen ? digits(unit) : 2),
    placeholder: opts.mixed ? "Mixed" : null,
    step: opts.step ?? (isLen ? { in: 0.01, pt: 0.5, cm: 0.1, mm: 0.5, px: 1 }[unit] : 1), min: opts.min, max: opts.max,
    "data-bind": opts.bind, "aria-describedby": `${id}-u` });
  input.addEventListener("change", () => {
    const v = parseFloat(input.value);
    if (Number.isNaN(v)) return;
    onCommit(isLen ? fromUnit(v, unit) : v);
  });
  input.addEventListener("keydown", (e) => { if (e.key === "Enter") input.blur(); keepFieldKeys(e); });
  const unitText = { deg: "°", "%": "%" }[unit] || UNIT_LABEL[unit] || unit;
  return h("div", { class: "field" }, label(text, id),
    h("div", { class: "with-unit" }, input, h("span", { class: "unit", id: `${id}-u`, "aria-label": unitName(unit) }, unitText)));
}
function unitName(u) {
  return { pt: "points", mm: "millimetres", cm: "centimetres", in: "inches", px: "pixels", deg: "degrees", "%": "percent" }[u] || u;
}
// opts.choices: a function giving names to choose from (the fonts): a box to type in, with ▾ for
// every one, the one there ticked (in any case: labapp's sameFont), whatever the field holds (6 Dec
// 2026: as a <datalist>, WebKit listed only the names matching the field's text); typing narrows the
// list to the names with it in
export function textField(text, value, onCommit, opts = {}) {
  const id = `f${++fieldId}`;
  if (opts.choices) {
    let now = opts.mixed ? null : value ?? null;
    const box = makeComboBox(document, {
      get: () => now, set: (v) => { now = v; onCommit(v); }, parse: (t) => t.trim() || null, filter: true, same: sameFont,
      entries: () => opts.choices().map((v) => ({ value: v })), format: (v) => v ?? "", label: text,
      title: `${text}: type a name, or ▾ for every one`, choicesTip: `Every ${text.toLowerCase()} to choose from`,
      done: () => box.field.blur() });
    box.field.id = id;
    if (opts.mixed) box.field.placeholder = "Mixed";
    box.field.addEventListener("keydown", keepFieldKeys);
    box.el.classList.add("field-combo");
    return h("div", { class: "field" }, label(text, id), box.el);
  }
  const input = h("input", { id, type: "text", value: opts.mixed ? "" : value ?? "", list: opts.list, placeholder: opts.mixed ? "Mixed" : null });
  input.addEventListener("change", () => onCommit(input.value.trim()));
  input.addEventListener("keydown", (e) => { if (e.key === "Enter") input.blur(); keepFieldKeys(e); });
  return h("div", { class: "field" }, label(text, id), input);
}
export function textArea(text, value, onCommit) {
  const id = `f${++fieldId}`;
  const ta = h("textarea", { id, rows: 2 }, value || "");
  ta.addEventListener("change", () => onCommit(ta.value.trim()));
  ta.addEventListener("keydown", keepFieldKeys);
  return h("div", { class: "field" }, label(text, id), ta);
}
// A choice shown as a small picture with its name: pressing it opens a menu with a picture beside
// every choice (contextmenu.js), the current one ticked. options: { value, label, picture (() =>
// an element), disabled (why it's greyed out) } or { heading } over a group. opts.disabled: why
// no choice changes anything yet (greyed out, with the reason under it). Like a select, it has a
// value, and choices (the values it offers)
export function pictureField(text, value, options, onChange, opts = {}) {
  const id = `f${++fieldId}`;
  const choices = options.filter((o) => !o.heading);
  const mixed = !!opts.mixed;   // (the objects selected differ: no picture, "Mixed", nothing ticked)
  const shown = mixed ? { label: "Mixed" } : choices.find((o) => o.value === value) || choices[0];
  const why = opts.disabled ? h("p", { class: "hint why", id: `${id}-why` }, opts.disabled) : null;
  const btn = h("button", { type: "button", id, class: "pic-select", "aria-haspopup": "menu", "aria-disabled": why ? "true" : null,
    "aria-describedby": why ? `${id}-why` : null },
  h("span", { class: "pic" }, shown?.picture?.() || null), h("span", { class: "pic-label" }, shown?.label ?? ""),
  h("span", { class: "pic-arrow", "aria-hidden": "true" }, "▾"));
  btn.value = mixed ? "" : value ?? "";
  btn.choices = choices.map((o) => o.value);
  const open = () => {
    if (why) return;
    const r = btn.getBoundingClientRect();
    contextMenu.show(options.map((o) => (o.heading ? o : { label: o.label, value: o.value, picture: o.picture?.(),
      checked: !mixed && o.value === value, disabled: !!o.disabled, note: o.disabled || null, over: o.over,
      run: () => { if (mixed || o.value !== value) onChange(o.value); } })), r.left, r.bottom + 2, btn, { label: text, focusChecked: true, closed: opts.closed });
  };
  btn.addEventListener("click", open);
  btn.addEventListener("keydown", (e) => {
    if (e.key === "ArrowDown" || e.key === "ArrowUp") { e.preventDefault(); open(); }
  });
  return h("div", { class: "field" }, label(text, id), btn, why);
}
// options: [value, label] pairs, or {group, options: [value, label] pairs} for a group with a heading
export function selectField(text, value, options, onChange, opts = {}) {
  const id = `f${++fieldId}`;
  const option = ([v, l]) => h("option", { value: v, selected: v === value && !opts.mixed ? "selected" : undefined }, l);
  const sel = h("select", { id, disabled: opts.disabled },
    ...(opts.mixed ? [h("option", { value: MIXED, disabled: true, hidden: true }, "Mixed")] : []),   // (the objects selected differ)
    ...options.map((o) => (o.group ? h("optgroup", { label: o.group }, ...o.options.map(option)) : option(o))));
  sel.value = opts.mixed ? MIXED : value;
  sel.addEventListener("change", () => onChange(sel.value));
  return h("div", { class: "field" }, label(text, id), sel);
}
// A colour picker with its hex code beside it; either can be edited
// A colour picker with its hex code beside it; either can be edited, which drops a link to a
// swatch. The swatch button picks one of the figure's swatches (and links to it), one of the colours
// the figure uses or of those used recently (colourtools.js), or adds one; the eyedropper beside it
// picks a colour from the page. onChange(colour, swatch id or null)
// opts.mixed: the objects selected differ, so the hex code is blank ("Mixed"); opts.prop: the
// colour property it sets, for I (else from its label: propOf); opts.eyedropTo(): what a colour
// picked with the eyedropper is applied with, fixed when it's switched on (else onChange)
export function colorField(text, value, onChange, swatch = null, opts = {}) {
  const id = `f${++fieldId}`;
  const hex = parseHex(value) || "#000000";
  const prop = opts.prop || propOf(text);
  // (a colour applied counts as used: first in Recent; the system picker's once it rests)
  const use = (v, sw, soon = false) => { onChange(v, sw); colourTools.used(v, prop, soon ? { soon: `${text}` } : {}); };
  const picker = h("input", { id, type: "color", value: hex });
  const code = h("input", { id: `${id}-hex`, type: "text", class: "hex", value: opts.mixed ? "" : hex.toUpperCase(), maxlength: 7,
    placeholder: opts.mixed ? "Mixed" : null, spellcheck: "false", autocomplete: "off", "aria-label": `${text} hex code` });
  picker.addEventListener("change", () => { code.value = picker.value.toUpperCase(); use(picker.value, null, true); });
  const commit = () => {
    if (opts.mixed && !code.value.trim()) return;   // (left blank: each keeps its own)
    const v = parseHex(code.value);
    if (!v) {
      announce(`“${code.value}” isn't a hex colour; use 6 digits such as #1A2B3C`);
      code.value = picker.value.toUpperCase();
      return;
    }
    code.value = v.toUpperCase();
    if (v !== picker.value || opts.mixed) { picker.value = v; use(v, null); }
  };
  code.addEventListener("change", commit);
  code.addEventListener("keydown", (e) => {
    if (e.key === "Enter") { commit(); code.blur(); }
    keepFieldKeys(e);
  });
  const sw = swatchById(store.doc, swatch);
  const choose = h("button", { type: "button", class: "btn swatch-btn", title: `Swatches for ${text}`,
    "aria-label": `Swatches for ${text}`, "aria-haspopup": "menu" }, icon("swatches"));
  choose.addEventListener("click", () => {
    const r = choose.getBoundingClientRect(), all = store.doc.swatches || [];
    contextMenu.show([
      ...all.map((s) => ({ label: s.name, swatch: s.color, checked: s.id === swatch, run: () => use(s.color, s.id) })),
      all.length ? null : { label: "No swatches in this figure yet", disabled: true, run: () => {} },
      ...colourTools.menuRows(opts.mixed ? null : picker.value, (c) => { picker.value = c; code.value = c.toUpperCase(); use(c, null); }),
      "-",
      { label: "Add this colour as a swatch", run: () => onChange(picker.value, inspector.app.addSwatch(picker.value)) },
      { label: "Swatches…", run: () => inspector.app.run("swatches") },
    ], r.left, r.bottom + 2, choose, { label: `Colours for ${text}` });
  });
  const drop = colourTools.button(text, prop, () => {
    const apply = opts.eyedropTo ? opts.eyedropTo() : null;
    return (c) => {
      picker.value = c;
      code.value = c.toUpperCase();
      if (!apply) { use(c, null); return; }
      apply(c);
      colourTools.used(c, prop);
    };
  });
  return h("div", { class: "field color" }, label(text, id), h("div", { class: "color-row" }, picker, code, choose, drop),
    sw ? h("div", { class: "swatch-link" }, `Swatch: ${sw.name}`) : null);
}
// Transparency in percent (0 = solid), as PowerPoint shows it; items store opacity
function transparencyField(text, opacity, onCommit, opts = {}) {
  return numField(text, (1 - (opacity ?? 1)) * 100, "%", (v) => onCommit(Math.min(Math.max(1 - v / 100, 0), 1)),
    { min: 0, max: 100, step: 5, ...opts });
}
// White around dark things, black around light ones
function contrastingOutline(it) {
  const main = parseHex(it.type === "line" ? it.stroke?.color : it.type === "picture" ? it.border?.color
    : (it.fill?.color || it.stroke?.color)) || "#000000";
  return luminance(main) > 0.4 ? "#000000" : "#ffffff";
}
// opts.mixed: some of the objects selected have it and some don't (a dash in the box)
export function checkField(text, checked, onChange, opts = {}) {
  const id = `f${++fieldId}`;
  const input = h("input", { id, type: "checkbox", checked: opts.mixed ? false : checked });
  if (opts.mixed) input.indeterminate = true;
  input.addEventListener("change", () => onChange(input.checked));
  return h("div", { class: "field check" }, input, label(text, id));
}
// options: [value, label] or [value, label, picture]
// opts.mixed: the objects selected differ, so none is chosen
function radioField(text, value, options, onChange, opts = {}) {
  const name = `r${++fieldId}`;
  return h("fieldset", { class: "radio-group" }, h("legend", {}, text),
    ...options.map(([v, l, picture]) => {
      const id = `${name}-${v}`;
      const input = h("input", { type: "radio", name, id, value: v, checked: v === value && !opts.mixed });
      input.addEventListener("change", () => { if (input.checked) onChange(v); });
      return h("label", { for: id, class: "radio" }, input, picture ? h("span", { class: "pic" }, picture) : null, h("span", {}, l));
    }));
}
// A command as a small icon button (its name and shortcut in the tooltip)
function iconButton(app, cmd, iconName) {
  const c = app.commands[cmd];
  return button(`${c.label}${c.keys ? ` (${c.keys})` : ""}`, () => app.run(cmd), icon(iconName), "icon-btn");
}
// Gap across and Gap down (Arrange ▸ Spacing): the gap between the selected objects' neighbours as
// it is now (one length, or the range when they differ, gaps.js), kept up to date as they move; a
// gap typed in spaces them exactly that far apart at once (app.spaceAt)
export function gapField(app, axis) {
  const u = app.prefs.units || "cm", id = `f${++fieldId}`, name = axis === "h" ? "Gap across" : "Gap down";
  const input = h("input", { id, type: "text", inputmode: "decimal", class: "gap-input", placeholder: "–",
    "data-gap-axis": axis, "aria-describedby": `${id}-u`,
    title: `The gap between ${axis === "h" ? "side-by-side" : "stacked"} neighbours in the selection (a range when they `
      + "differ). Type a gap and press Return to space them exactly that far apart" });
  input.addEventListener("change", () => {
    const text = input.value.trim();
    if (text === (input.dataset.shown || "")) return;   // (not changed: tabbed through)
    const v = parseFloat(text.replace(",", "."));
    if (!Number.isFinite(v) || v < 0) {
      refreshGaps(app);
      return announce(`${name}: type a gap of 0 or more`);
    }
    app.spaceAt(axis, fromUnit(v, app.prefs.units || "cm"));
  });
  input.addEventListener("keydown", (e) => { if (e.key === "Enter") input.blur(); keepFieldKeys(e); });
  input.addEventListener("blur", () => refreshGaps(app));   // (left without a change: the gap as it is)
  const field = h("div", { class: "field gap" }, label(name, id),
    h("div", { class: "with-unit" }, input, h("span", { class: "unit", id: `${id}-u`, "aria-label": unitName(u) }, UNIT_LABEL[u])));
  showGap(app, input);
  return field;
}
// The selected objects the gaps are between (those Spacing moves: not locked ones), by their boxes
export function gapBoxes() {
  return store.selected().filter((it) => !it.locked).map((it) => ({ id: it.id, b: itemBBox(it) }));
}
// A gap (or the range of gaps) as the Gap fields show it, in a unit
export function gapText(g, u) {
  const a = fmt(toUnit(g.min, u), digits(u)), b = fmt(toUnit(g.max, u), digits(u));
  return a === b ? a : `${a}–${b}`;
}
function showGap(app, input, boxes = gapBoxes()) {
  const u = app.prefs.units || "cm", unit = input.parentElement?.querySelector(".unit");
  if (unit) unit.textContent = UNIT_LABEL[u];
  if (document.activeElement === input) return;   // (being typed in)
  const g = boxes.length >= 2 ? measureGaps(boxes, input.dataset.gapAxis) : null;
  input.value = input.dataset.shown = g ? gapText(g, u) : "";
}
// Every Gap field shows the selection's gaps as they are now (after any change, during a drag too)
export function refreshGaps(app) {
  const fields = document.querySelectorAll("input[data-gap-axis]");
  if (!fields.length) return;
  const boxes = gapBoxes();
  for (const el of fields) showGap(app, el, boxes);
}
// What aligning and distributing line up with
export function alignToField(app) {
  const f = selectField("Align to", app.alignTo(),
    [["selection", "Selection"], ["key", "Key object"], ["page", "Page"]], (v) => app.setAlignTo(v));
  f.querySelector("select").dataset.sync = "align_to";
  return f;
}
// The View tab's colour vision preview, kept in step with the page's Stop button
export function colourVisionField() {
  const f = selectField("Colour vision", canvas.colourVision || "normal", [["normal", "Normal"],
    ["deuteranopia", "Red-green: deuteranopia"], ["protanopia", "Red-green: protanopia"],
    ["tritanopia", "Blue-yellow: tritanopia"], ["greyscale", "Greyscale"]], (v) => canvas.setColourVision(v));
  const sel = f.querySelector("select");
  document.addEventListener("fa-colour-vision", (e) => { sel.value = e.detail; });
  return f;
}
export function button(labelText, onClick, content, cls = "") {
  return h("button", { type: "button", class: `btn ${cls}`, title: labelText, "aria-label": labelText, onclick: onClick }, content ?? labelText);
}
// mixed: the objects selected differ (a press turns it on for them all)
function toggle(labelText, pressed, onChange, content, cls = "", mixed = false) {
  const b = h("button", { type: "button", class: `btn toggle ${cls}`, title: labelText, "aria-label": labelText,
    "aria-pressed": mixed ? "mixed" : pressed ? "true" : "false" }, content);
  b.addEventListener("click", () => {
    const on = b.getAttribute("aria-pressed") !== "true";
    onChange(on);
    announce(`${labelText} ${on ? "on" : "off"}`);
  });
  return b;
}
