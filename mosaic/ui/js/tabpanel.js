// The Title tabs panel (Properties, under the tabs): for a frame, a picture or a callout with a frame, whether it has any,
// and everything about the one shown: the one in hand, or one picked from its list here. Its changes go through
// app.editTab (tabapp.js).
import { DASHES, button, checkField, colorField, inspector, numField, pictureField, row, section, selectField, textArea, tip } from "./inspector.js";
import { dashPicture, tabPicture } from "./pictures.js";
import { lineLook, round } from "./callout.js";
import { canvas } from "./canvas.js";
import { ROUND_MAX, ROUND_START } from "./fuse.js";
import { store } from "./store.js";
import { linked } from "./swatches.js";
import { RADIUS, SIDES, SITS, cornersOf, frameLine, insetsOf, isTabbed, putTab, readsOf, rowKey, setOut, sideOf, tabsOf, upright } from "./tabs.js";
import { frameEnd, tabName, where, wordsIn } from "./tabtool.js";
import { fmt, h, isMac, tabBase } from "./util.js";
import { BY, BY_TIP, byOf, setBy, setShift, shiftOf } from "./wordplace.js";

const MOD = isMac ? "⌘" : "Ctrl";
const part = (title, ...kids) => h("fieldset", { class: "callout-part tab-part" }, h("legend", {}, title), ...kids);
const hold = (v, lo, hi) => Math.min(Math.max(v, lo), hi);
const ENDS = [["Left", "Middle", "Right"], ["Top", "Middle", "Bottom"]];
export const TAB_TIP = "A small tab with words on the edge of the frame, its outline round both. It’s as big as its words, and stays on its frame when that moves, turns or changes size";

// What the fields that change with a drag show: {name: value}
function values(g, it) {
  const e = frameEnd(g), at = setOut(e, tabsOf(g), g.tabs?.rows).get(it), t = it.tab, p = t.pad || insetsOf(it), r = g.tabs?.rows?.[rowKey(t)];
  const [right, down] = shiftOf(it.text);
  return { along: r?.how === "even" ? null : (r?.how ? r.at ?? 0.5 : t.at ?? 0.5) * 100, over: (t.over ?? 0.5) * 100, gap: at?.gap || 0, corners: cornersOf(e, t), beside: (p[0] + p[2]) / 2, above: p[1], below: p[3], right, up: -down || 0 };
}
const FIX = { along: 1, over: 0 };
const show = (key, v) => (v === null ? "" : fmt(v, FIX[key] ?? 2));
// While one's dragged only the numbers change
export function refreshTabs(root, app) {
  const fields = root.querySelectorAll(".tabs-section [data-tab]"), now = fields.length ? app.tabsNow() : null;
  if (!now?.g || !now.it) return;
  const v = values(now.g, now.it);
  for (const input of fields) if (input !== document.activeElement && input.dataset.tab in v) input.value = show(input.dataset.tab, v[input.dataset.tab]);
}

export function tabsSection(app) {
  const now = app.tabsNow();
  if (!now) return null;
  const { g, tabs, it } = now, on = tabs.length > 0, kids = [tip(checkField(tabs.length > 1 ? "Title tabs" : "Title tab", on, (v) => (v ? app.titleTab() : app.tabsOff())), "Title tab", TAB_TIP)];
  if (on && it) {
    kids.push(list(app, now), words(app, it), place(app, g, it), box(app, g, it), inTab(app, g, it), look(app, g, it));
    const mates = tabsOf(g).filter((x) => rowKey(x.tab) === rowKey(it.tab));
    if (mates.length > 1) kids.push(spacing(app, g, it, mates.length));
    if (g.tabs.on) kids.push(around(app, g));
    kids.push(h("div", { class: "button-row" },
      tip(button("Match the page’s title tabs", () => app.run("matchTabs"), "Match tabs"), "Match tabs", "Gives every other title tab on this page this one’s look. Each keeps its words, its side and place, and a fill colour of its own"),
      tip(button("Copy this tab’s look", () => app.copyTabLook(), "Copy look"), "Copy look", "Copies how it looks, for Paste Style on other tabs, on their frames, or on anything else"),
      tip(button("Release this tab", () => app.run("releaseTab"), "Release"), "Release", "Makes it an ordinary box with words in it, or a text box, where it is. The frame keeps its other tabs")));
  }
  const panel = section("Title tabs", kids);
  panel.classList.add("tabs-section");
  return panel;
}

// Which of its tabs the panel shows; one more, and their order
function list(app, { g, tabs, it, picked }) {
  const i = tabs.indexOf(it), move = (to) => app.editTab("Order of title tabs", (t, x, now) => putTab(now, x, to));
  return h("div", { class: "tab-list" },
    h("div", { class: "button-row tab-names", role: "group", "aria-label": "Its title tabs" }, ...tabs.map((x) => {
      const b = h("button", { type: "button", class: "btn small toggle tab-name", "aria-pressed": x === it ? "true" : "false", "aria-label": `Title tab ${tabName(x)}` }, wordsIn(x) || "Empty");
      b.addEventListener("click", () => { app.tabShown = x.id; if (store.scope.includes(g.id)) store.select([x.id]); else canvas.pickTab(store.item(g.id), x.id); });
      return tip(b, `“${wordsIn(x)}”`, `${where(g, x)}. A click takes it in hand: the settings below, the arrow keys and Delete are for it`.replace(/^./, (c) => c.toUpperCase()));
    })),
    h("div", { class: "button-row" },
      tip(button("Add another title tab", () => app.titleTab(), "Add tab"), "Add tab", "One more on this frame, which looks like the last, beside the others or on the same side where there’s room"),
      tabs.length > 1 ? tip(button("Earlier", () => move(i - 1), "◀", "small"), "Earlier", "Before the one it comes after now, where they’re spaced evenly or next to one another, and in the order they’re read") : null,
      tabs.length > 1 ? tip(button("Later", () => move(i + 1), "▶", "small"), "Later", "After the one it comes before now, where they’re spaced evenly or next to one another, and in the order they’re read") : null,
      tip(button("Delete this title tab", () => app.removeTab(it.id), "Delete tab"), "Delete tab", "Takes this one off the frame. The last one gone, the frame is as it was before")),
    picked ? null : h("p", { class: "hint" }, `Showing ${tabName(it)}. Click a tab on the page to take it in hand.`));
}
function words(app, it) {
  const run = it.text.paragraphs[0]?.runs?.[0] || {}, sizes = new Set(it.text.paragraphs.flatMap((p) => p.runs.map((r) => r.size ?? 6))), colours = new Set(it.text.paragraphs.flatMap((p) => p.runs.map((r) => `${r.color || "#000000"} ${r.swatch || ""}`)));
  const area = textArea("Words", (it.text.paragraphs || []).map((p) => p.runs.map((r) => r.t).join("")).join("\n"), (v) => app.tabWords(v));
  area.querySelector("textarea").rows = Math.max(it.text.paragraphs.length, 1);
  area.classList.add("tab-words");
  return h("div", {}, tip(area, "Words", "Double-click the tab on the page to type in it there, with italics, raised letters and symbols. Emptied, it goes"),
    row(tip(numField("Text size", run.size ?? 6, "pt", (v) => app.tabRuns("Text size", (r) => { r.size = hold(v, 1, 400); }), { min: 1, step: 0.5, mixed: sizes.size > 1 }), "Text size", "Of all of its words. The tab is as big as they are"),
      colorField("Text colour", run.color || "#000000", (v, sw) => app.tabRuns("Text colour", (r) => { r.color = v; if (sw) r.swatch = sw; else delete r.swatch; }), run.swatch, { mixed: colours.size > 1 })));
}

function place(app, g, it) {
  const t = it.tab, side = sideOf(t), v = values(g, it), row_ = g.tabs?.rows?.[rowKey(t)], names = ENDS[side % 2], sit = t.sit || "out", at = v.along;
  const field = (key, text, unit, commit, opts, says) => { const f = numField(text, v[key] ?? 0, unit, commit, opts), i = f.querySelector("input"); i.dataset.tab = key; i.value = show(key, v[key]); return tip(f, text, says); };
  const along = (x) => (row_?.how === "pack" ? app.editRow("Where title tabs are", { at: x }) : app.editTab("Where the title tab is", (k) => { k.at = x; }));
  const kids = [row(tip(pictureField("Side", String(side), SIDES.map((name, i) => ({ value: String(i), label: name, picture: () => tabPicture(i, sit) })), (x) => app.tabSide(+x)), "Side", "The side of the frame it’s on. On the page, drag it round a corner"),
    tip(pictureField("Sits", sit, SITS.map(([value, label]) => ({ value, label, picture: () => tabPicture(side, value) })), (x) => app.editTab("Where the title tab sits", (k, y, now) => {
      const was = rowKey(k), rows = now.tabs?.rows;
      for (const z of tabsOf(now).filter((m) => rowKey(m.tab) === was && (m === y || rows?.[was]?.how))) { delete z.tab.over; if (x === "out") delete z.tab.sit; else z.tab.sit = x; }
      if (rows?.[was]?.how && rowKey(k) !== was) { rows[rowKey(k)] = rows[was]; delete rows[was]; }
    })), "Sits", "Outside the frame on its edge, across the edge, or inside hanging from it"))];
  if (row_?.how !== "even") {
    const near = (x) => Math.abs((at ?? 50) - x) < 0.01, marks = h("div", { class: "button-row inline tab-ends", role: "group", "aria-label": "Where along the side" }, ...[0, 50, 100].map((x, i) => {
      const b = h("button", { type: "button", class: "btn small toggle", "aria-pressed": near(x) ? "true" : "false" }, names[i]);
      b.addEventListener("click", () => along(x / 100));
      return tip(b, names[i], i === 1 ? "In the middle of the side" : `At the ${names[i].toLowerCase()} end of the side, clear of a rounded corner`);
    }));
    kids.push(marks, row(field("along", "Along", "%", (x) => along(hold(x, 0, 100) / 100), { min: 0, max: 100, step: 5 }, "How far along the side, of the room it has: 0 at the left or the top, 50 in the middle. On the page, drag it, or use the arrow keys"),
      tip(numField("Clear of corners", t.end ?? app.tabEnd(g, it), "pt", (x) => app.editTab("Title tab clear of corners", (k) => { k.end = Math.max(x, 0); }, { row: !!row_?.how }), { min: 0, step: 0.5 }), "Clear of corners", "Kept free at each end of the side. At first that’s the frame’s rounded corner")));
  }
  const gap = field("gap", "Gap", "pt", (x) => app.editTab("Gap to the frame", (k) => { if (x > 0) k.gap = round(x); else delete k.gap; }), { min: 0, step: 0.25 }, "Left between the tab and the frame’s edge. With a gap it’s a box of its own, not joined to the outline");
  if (sit === "across") kids.push(field("over", "Outside the edge", "%", (x) => app.editTab("How far the title tab is across the edge", (k) => { k.over = hold(x, 1, 99) / 100; }), { min: 1, max: 99, step: 5 }, "How much of the tab is outside the frame. On the page, drag the diamond on its inner edge"));
  else kids.push(gap);
  if (side % 2) kids.push(tip(selectField("Words read", readsOf(t), [["up", "Upwards"], ["down", "Downwards"], ["level", "Level"]], (x) => app.editTab("Which way the words read", (k) => { if (x === (side === 3 ? "up" : "down")) delete k.reads; else k.reads = x; }, { row: !!row_?.how })), "Words read", "On the left and right sides: turned along the side, or level"));
  return part("Place", ...kids);
}

function box(app, g, it) {
  const t = it.tab, v = values(g, it), turned = upright(t), row_ = g.tabs?.rows?.[rowKey(t)], all = { row: !!(row_?.how || row_?.same) };
  const field = (key, text, commit, says) => { const f = numField(text, v[key], "pt", commit, { min: key === "corners" ? 0 : undefined, step: 0.25 }); f.querySelector("input").dataset.tab = key; return tip(f, text, says); };
  const pad = (fn) => app.editTab("Room round a title tab’s words", (k, x) => { k.pad = fn(k.pad || insetsOf(x)).map(round); delete k.w; delete k.h; }, all);
  const as = t.r === "frame", corners = field("corners", "Corners", (x) => app.editTab("Title tab’s corners", (k) => { k.r = Math.max(x, 0); }, all), "How round its corners are. On the page, drag the diamond on its outer edge");
  corners.querySelector("input").disabled = as;
  return part("Size", row(field("beside", "Room beside", (x) => pad((p) => [x, p[1], x, p[3]]), `Left at each ${turned ? "side" : "end"} of the words. On the page, drag the squares at its ends`), corners),
    row(field("above", "Room above", (x) => pad((p) => [p[0], x, p[2], p[3]]), "Above the words, as they read"), field("below", "Room below", (x) => pad((p) => [p[0], p[1], p[2], x]), "Below the words, as they read")),
    tip(checkField("Corners as the frame’s", as, (x) => app.editTab(x ? "Corners as the frame’s" : "Corners of its own", (k) => { k.r = x ? "frame" : RADIUS; }, all)), "Corners as the frame’s", "As round as the frame’s corners, and rounder when those are"));
}

// Where its words are in it: aligned, what top, middle and bottom go by, and shifted from there. All as its words read,
// which on a tab turned on its side is along it
const ALIGNS = [[["l", "Left"], ["ctr", "Centre"], ["r", "Right"]], [["t", "Top"], ["ctr", "Middle"], ["b", "Bottom"]]];
function inTab(app, g, it) {
  const v = values(g, it), read = readsOf(it.tab) !== "level" ? ", as its words read" : "", al = it.text.paragraphs[0]?.align || "l", an = it.text.anchor || "t";
  const set = (label, fn) => app.editTab(label, (k, x) => fn(x.text));
  const toggles = (i, now, label, says, put) => h("div", { class: "button-row inline tab-align", role: "group", "aria-label": label }, ...ALIGNS[i].map(([value, name]) => {
    const b = h("button", { type: "button", class: "btn small toggle", "aria-pressed": now === value ? "true" : "false" }, name);
    b.addEventListener("click", () => put(value));
    return tip(b, name, says(name.toLowerCase()));
  }));
  const field = (key, text, commit, says) => { const f = numField(text, v[key], "pt", commit, { step: 0.1 }); f.querySelector("input").dataset.tab = key; return tip(f, text, says); };
  return part("Words in it",
    toggles(0, al, "Its words across it", (name) => `Its words on the ${name}${read}. That shows where it’s wider than they need: given a width, or as wide as others in its row`,
      (x) => set("Align title tab’s words", (t) => { for (const p of t.paragraphs) p.align = x; })),
    toggles(1, an, "Its words up and down", (name) => `Its words at the ${name}${read}, by what Line up by says. Top and bottom show where it’s taller than they need`,
      (x) => set("Title tab’s words up or down", (t) => { t.anchor = x; })),
    tip(selectField("Line up by", byOf(it.text), BY, (x) => set("Line up title tab’s words by", (t) => setBy(t, x, true))), "Line up by", `${BY_TIP}. Title tabs go by the capitals`),
    row(field("right", "Shift right", (x) => set("Shift title tab’s words", (t) => setShift(t, [x, shiftOf(t)[1]])), `From where they’d be: right${read}, left below 0. On the page, drag the dot on them, or ${MOD} and the arrow keys (Shift for a point)`),
      field("up", "Shift up", (x) => set("Shift title tab’s words", (t) => setShift(t, [shiftOf(t)[0], -x])), `From where they’d be: up${read}, down below 0. The tab stays the size it is; double-click the dot on them to put them back`)));
}

const FILLS = [["frame", "As the frame is"], ["line", "The line’s colour"], ["own", "A colour of its own"], ["none", "None"]];
function look(app, g, it) {
  const t = it.tab, joined = t.join !== false, apart = !!t.gap, mode = typeof t.fill === "number" ? "line" : t.fill === "own" ? (it.fill ? "own" : "none") : "frame", kids = [];
  const { stroke, outline } = isTabbed(g) ? frameLine(g) : g.tabs?.seen?.line || {}, lined = !!(stroke || outline);
  kids.push(tip(checkField("One outline with the frame", joined, (v) => app.editTab(v ? "Title tab joined to the frame" : "Title tab over the frame", (k) => { if (v) delete k.join; else k.join = false; })), "One outline with the frame", "Ticked, the frame’s line runs round the frame and the tab together. Cleared, the tab is a box of its own over the frame, with its own line if it’s given one"));
  if (joined && apart) kids.push(h("p", { class: "hint" }, "There’s a gap between them, so the tab has the frame’s line round it by itself."));
  if (joined && !apart) {
    const r = t.round || 0;
    kids.push(tip(checkField("Line between", t.between !== false, (v) => app.editTab(v ? "Line between" : "No line between", (k) => { if (v) delete k.between; else k.between = false; })), "Line between", "The frame’s edge drawn on across the foot of the tab. Cleared, the tab opens into the frame"),
      inspector.roundField([r], (v, radius) => app.editTab(v ? "Round joins" : "Sharp joins", (k) => { if (v) k.round = hold(radius ?? app.prefs.fuse_round ?? ROUND_START, 0.1, ROUND_MAX); else delete k.round; }), "The two corners where the tab meets the frame rounded, by this many points"));
  }
  const setFill = (x) => app.editTab("Title tab’s fill", (k, y) => {
    if (x === "frame") delete k.fill; else if (x === "line") k.fill = typeof k.fill === "number" ? k.fill : 0.75; else k.fill = "own";
    if (x === "own") y.fill = y.fill ? { ...y.fill, opacity: y.fill.opacity ?? 1 } : { color: "#ffffff", opacity: 1 }; else if (x === "none") y.fill = null;
  });
  const fill = tip(selectField("Fill", mode, FILLS.filter(([k]) => k !== "line" || lined || mode === "line"), setFill), "Fill", "As the frame is filled, a tint of the frame’s line, which changes with that, or a colour of its own. Gradients are in the Style tab, with the tab in hand");
  if (mode === "line") kids.push(row(fill, tip(numField("Strength", t.fill * 100, "%", (v) => app.editTab("Title tab’s fill", (k) => { k.fill = hold(v, 1, 100) / 100; }), { min: 1, max: 100, step: 5 }), "Strength", "How strong the line’s colour is behind the words: 100 is solid")));
  else if (mode === "own" && !it.fill.gradient) kids.push(row(fill, colorField("Fill colour", it.fill.color, (v, sw) => app.editTab("Title tab’s fill", (k, y) => { y.fill = linked({ ...y.fill, color: v }, sw); }), it.fill.swatch)));
  else kids.push(fill);
  if (!joined) kids.push(...line(app, it, { stroke, outline }));
  return part("Look", ...kids);
}
// The line of one that isn't joined
function line(app, it, frame) {
  const t = it.tab, mode = !t.line ? "frame" : t.line.stroke || t.line.outline ? "own" : "none", st = it.stroke;
  const set = (label, fn) => app.editTab(label, (k, y) => { fn(y); k.line = lineLook(y); });
  const kids = [tip(selectField("Line", mode, [["frame", "The frame’s"], ["own", "Its own"], ["none", "None"]], (x) => app.editTab("Title tab’s line", (k) => {
    if (x === "frame") delete k.line; else k.line = x === "none" ? {} : frame.stroke ? lineLook(frame) : { stroke: { color: "#000000", width: 0.75, dash: "solid", cap: "flat", join: "round", opacity: 1 } };
  })), "Line", "The same line as the frame’s, which changes with that, or one of its own. A second colour along its edges is in the Style tab, with the tab in hand")];
  if (mode === "own" && st) {
    kids.push(row(colorField("Line colour", st.color || "#000000", (v, sw) => set("Title tab’s line", (y) => { y.stroke = linked({ ...y.stroke, color: v }, sw); }), st.swatch),
      tip(numField("Line width", st.width ?? 1, "pt", (v) => set("Title tab’s line", (y) => { y.stroke = { ...y.stroke, width: Math.max(v, 0) }; }), { min: 0, step: 0.25 }), "Line width", "How thick the tab’s own line is")),
    tip(pictureField("Line dash", typeof st.dash === "string" ? st.dash : "solid", DASHES.map(([value, label]) => ({ value, label, picture: () => dashPicture(st, value) })), (v) => set("Title tab’s line", (y) => { y.stroke = { ...y.stroke, dash: v }; })), "Line dash", "Solid, dashed or dotted"));
  }
  return kids;
}

function spacing(app, g, it, n) {
  const r = g.tabs?.rows?.[rowKey(it.tab)] || {}, how = r.how || "";
  return part("Spacing", h("p", { class: "hint" }, `For the ${n} tabs on this side.`),
    tip(selectField("Spacing", how, [["", "Each where it’s put"], ["even", "Evenly along the side"], ["pack", "Next to one another"]], (v) => app.editRow("Spacing of title tabs", { how: v })), "Spacing", "Each at a place of its own; each in the middle of an equal share of the side; or in a row, moved along as one. Dragged on the page, a tab in a row changes places with the others"),
    how === "pack" ? tip(numField("Between them", r.gap ?? 2, "pt", (v) => app.editRow("Spacing of title tabs", { gap: Math.max(v, 0) }), { min: 0, step: 0.5 }), "Between them", "Left between one tab and the next") : null,
    tip(checkField("All as wide as the widest", !!r.same, (v) => app.editRow(v ? "Title tabs one width" : "Title tabs as wide as their words", { same: v })), "All as wide as the widest", "They stay one width as their words change"));
}
// A frame made for its tabs, round other objects
function around(app, g) {
  const T = g.tabs, base = tabBase(g), m = T.margin || [4, 4, 4, 4], set = (label, fn) => store.update(label, (doc) => { for (const x of app.tabGroups(doc, [g.id])) fn(x.tabs); }), follows = !T.hand && T.on.some((id) => store.item(id));
  return part("Frame", h("p", { class: "hint" }, follows ? `It follows the ${T.on.length === 1 ? "object" : `${T.on.length} objects`} in it.` : T.hand ? "Moved by hand, it stays where it is." : "What it was round has gone, so it stays where it is."),
    T.hand && T.on.some((id) => store.item(id)) ? button("Round its objects again, and follow them", () => set("Frame follows its objects", (t) => { delete t.hand; delete t.at; }), "Follow them again") : null,
    row(tip(numField("Room inside", m[0], "pt", (v) => set("Room inside the frame", (t) => { t.margin = Array(4).fill(round(v)); delete t.hand; delete t.at; }), { step: 0.5, mixed: new Set(m).size > 1 }), "Room inside", "Between the frame and what it’s round"),
      base.geom === "rect" ? tip(numField("Frame corners", T.r || 0, "pt", (v) => set("Frame corners", (t) => { t.r = Math.max(round(v), 0); }), { min: 0, step: 0.5 }), "Frame corners", "How round the frame’s corners are, whatever its size") : null));
}
