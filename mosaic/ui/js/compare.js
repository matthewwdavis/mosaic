// History's Compare (File ▸ History… ▸ Compare…, or Compare with a Checkpoint… from command search):
// two states of the figure side by side, to look at, changing nothing. Each side is the figure as
// it is now (unsaved changes too) or any checkpoint of any of its drafts, chosen above it; Swap
// Sides swaps them. Pages are matched by their id: each row shows the left page beside the right
// one (a page added or removed beside an empty slot, a page moved said so). Over the pages, what
// changed is outlined, one line weight, a colour for each kind: added (on the right), removed (on
// the left), changed (on both), each with a word or two. The list beside them says it all in words,
// page by page; clicking a line (or ↑ ↓ in the list) picks that object out on both sides and
// scrolls to it.
//
// The engine holds both states (api.history_sides_open: figuresides.py) and says what changed
// (history_side_diff: figurediff.py). It draws each page only when its row comes into view, at one
// of a few set widths (sides/<token>/<side>/<page>?w=), and gives the boxes of a page's objects
// only then too (history_side_boxes), so a 100 MB figure opens at once. Zoom (Fit width, or 25% to
// 400%, typed or chosen) sizes both sides alike, by the pictures' widths, never by a CSS scale
// (WebKit blurs a scaled box that scrolls); scrolling one side scrolls the other with it, unless
// Scroll Together is unticked. Closing the window lets the engine drop both states.

import { rpc } from "./api.js";
import { store } from "./store.js";
import { makeZoomBox } from "../../labapp/zoombox.js";
import { clock, dayLabel, title as entryTitle } from "../../labapp/history.js";
import { PX_PER_PT, announce, h, itemLabel, itemText, shapeName } from "./util.js";

const BASE = location.pathname.replace(/ui\/[^/]*$/, "");   // (as api.js: the editor's URL base)
export const WIDTHS = [240, 480, 960, 1920];   // (the widths the engine draws a page at: figuresides.WIDTHS)
export const ZOOMS = [0.5, 0.75, 1, 1.5, 2, 3, 4];
const ZMIN = 0.25, ZMAX = 4;
const HEAD = 22;   // (px: the line above each page, the same on both sides so the rows line up)
const GAP = 18;    // (px between rows)
const PAD = 16;    // (px round the pages)
const MARGIN = 300;   // (px: a page this near the view is drawn already)

// A held page's picture, about px wide (one of WIDTHS)
export function sideUrl(token, side, index, px) {
  return `${BASE}sides/${encodeURIComponent(token)}/${encodeURIComponent(side)}/${index}?w=${px}`;
}
// The width a page is asked for at: the set width at or above what it shows at, else the largest
export const widthFor = (px) => WIDTHS.find((w) => w >= px) || WIDTHS[WIDTHS.length - 1];

// What a change is called (figurediff.KINDS), in the list and over the pages
const WORDS = { moved: "moved", resized: "resized", turned: "turned", picture: "picture changed", text: "text changed",
  restyled: "restyled", order: "in front or behind", renamed: "renamed" };
const SHORT = { moved: "moved", resized: "resized", turned: "turned", picture: "picture", text: "text", restyled: "restyled",
  order: "order", renamed: "renamed" };

// How one object changed, in words: ["moved to page 2", "text changed", …]
export function changeWords(o) {
  if (o.status === "added") return ["added"];
  if (o.status === "removed") return ["removed"];
  return (o.changes || []).map((k) => {
    if (k === "moved" && o.a_page !== null && o.b_page !== null && o.a_page !== o.b_page) return `moved to page ${o.b_page + 1}`;
    if (k === "order" && o.a_parent !== o.b_parent) {
      if (!o.a_parent) return "grouped";
      if (!o.b_parent) return "taken out of its group";
      return "moved to another group";
    }
    return WORDS[k] || k;
  });
}
// The few words over its outline
export function markWords(o) {
  if (o.status !== "changed") return o.status;
  return (o.changes || []).map((k) => SHORT[k] || k).join(", ");
}

// An object named as the Objects list names it, with what it is when that doesn't say
// (look: figurediff.looks's, assets: its {id: {name}})
export function objectName(look, assets = {}) {
  if (!look) return "An object";
  const label = itemLabel(look, { assets, symbols: [] });
  if (look.type === "picture") return label === "Picture" ? label : `Picture “${label}”`;
  if (look.textbox) return itemText(look) ? `Text box ${label}` : "Text box";
  if (look.type === "shape" && itemText(look)) return `${shapeName(look.geom)} ${label}`;
  return label;
}

// A page's own settings that changed (figurediff's page "changes"), in words
export function pageSettingWords(keys) {
  const out = [];
  for (const k of keys || []) {
    const w = { width: "size", height: "size", preset: "size", background: "background", guides: "guides", name: "name" }[k]
      || String(k).replace(/_/g, " ");
    if (!out.includes(w)) out.push(w);
  }
  return out;
}
// The figure's own settings that changed (figurediff's "settings"), in words
export function settingWords(keys) {
  const out = [];
  for (const k of keys || []) {
    const w = { settings: "settings", swatches: "swatches", text_styles: "text styles", object_styles: "object styles",
      symbols: "symbols", title: "title", mosaic: "file format" }[k] || String(k).replace(/_/g, " ");
    if (!out.includes(w)) out.push(w);
  }
  return out;
}
const andList = (xs) => (xs.length < 2 ? xs.join("") : `${xs.slice(0, -1).join(", ")} and ${xs[xs.length - 1]}`);
const cap = (s) => s.replace(/^./, (c) => c.toUpperCase());

// The rows of pages, matched by id, in the right side's order, a page only on the left after the
// row of the left page before it: [{id, l: left index or null, r: right index or null, page: diff's}]
export function pageRows(left, right, diffPages = []) {
  const byId = new Map(diffPages.map((p) => [p.id, p]));
  const li = new Map(left.map((p, i) => [p.id, i]));
  const rows = right.map((p, i) => ({ id: p.id, l: li.has(p.id) ? li.get(p.id) : null, r: i }));
  const rids = new Set(right.map((p) => p.id));
  left.forEach((p, i) => {
    if (rids.has(p.id)) return;
    let at = 0;
    rows.forEach((row, k) => { if (row.l !== null && row.l < i) at = k + 1; });
    rows.splice(at, 0, { id: p.id, l: i, r: null });
  });
  for (const row of rows) row.page = byId.get(row.id) || null;
  return rows;
}

// A page's name in a line: "Page 2", or "Page 2 “Results”" when it has a name of its own
const pageName = (p, i) => `Page ${i + 1}${p?.name && !/^Page \d+$/.test(p.name) ? ` “${p.name}”` : ""}`;

// What happened to a page, in words ("" when nothing did)
export function pageWords(row) {
  const p = row.page;
  if (!p) return "";
  if (p.status === "added") return "Page added";
  if (p.status === "removed") return "Page removed";
  const bits = [];
  if (p.status === "moved") bits.push(`Moved: it was page ${p.a + 1}`);
  const s = pageSettingWords(p.changes);
  if (s.length) bits.push(`${cap(andList(s))} changed`);
  return bits.join("; ");
}

// A checkpoint as the History panel words it: "Today 14:03 · Saved"
export const entryText = (e) => `${dayLabel(e.t)} ${clock(e.t)} · ${entryTitle(e)}`;

// The last Compare window opened (the self-test's)
export const compareViews = { last: null };

// Open the Compare window. ui: the panels object (its dialog, tell, app). opts.left / opts.right:
// {doc, id} (a checkpoint) or {current: true}; left missing: the newest checkpoint (the one before
// it when nothing is unsaved). Returns the view ({dlg, state, ready}) or null
export async function openCompare(ui, opts = {}) {
  const app = ui.app;
  const ident = store.doc?.meta?.document_id || null;
  if (!ident) {
    await ui.tell("Compare", "This figure hasn't been saved yet: its history starts when it's saved.");
    return null;
  }
  // Every checkpoint of every draft, for the pickers (History off too: looking is allowed)
  let drafts = [];
  try {
    const first = await app.historyCall("list", { doc: ident });
    const versions = first.versions || [];
    drafts = await Promise.all(versions.map(async (v) => ({
      ...v, entries: v.id === first.current && first.entries ? first.entries
        : ((await app.historyCall("list", { doc: ident, version: v.id }).catch(() => null))?.entries || []) })));
    if (!versions.length && first.entries?.length) drafts = [{ id: first.current, name: "Draft", current: true, entries: first.entries }];
    // (the open draft first)
    drafts.sort((a, b) => (b.id === first.current) - (a.id === first.current));
  } catch (err) {
    await ui.tell("Compare", err.message || String(err));
    return null;
  }
  const newest = drafts[0]?.entries || [];
  if (!newest.length) {
    await ui.tell("Compare", "This figure has no checkpoints yet: one is kept each time it's saved.");
    return null;
  }
  const leftSpec = opts.left || { doc: ident, id: (store.dirty || newest.length < 2 ? newest[0] : newest[1]).id };
  const rightSpec = opts.right || { current: true };
  const view = compareView(ui, ident, drafts, leftSpec, rightSpec, !opts.left);
  compareViews.last = view;
  return view;
}

function compareView(ui, ident, drafts, leftSpec, rightSpec, focusPicker) {
  const name = store.path ? store.path.split(/[\\/]/).pop() : "";
  const state = { specs: { left: leftSpec, right: rightSpec }, token: null, sides: null, diff: null, rows: [],
    looks: { left: { items: {}, assets: {} }, right: { items: {}, assets: {} } }, zoom: 1, fit: true, marks: true,
    together: true, selected: null, boxes: new Map(), visible: new Set(), closed: false };
  let ready = Promise.resolve();

  // The bar: a picker over each side, Swap, the zoom, the switches, what the colours mean
  const picker = (side) => {
    const sel = h("select", { class: "compare-picker", "aria-label": side === "left" ? "Left side" : "Right side",
      title: `What the ${side} side shows: the figure as it is now, or a checkpoint` });
    sel.append(h("option", { value: "now" }, "The figure as it is now"));
    for (const d of drafts) {
      const g = h("optgroup", { label: drafts.length > 1 ? `Draft “${d.name}”${d.current ? " (open)" : ""}` : "Checkpoints" });
      for (const e of d.entries) g.append(h("option", { value: `${d.id}|${e.id}` }, entryText(e)));
      sel.append(g);
    }
    sel.addEventListener("change", () => {
      const v = sel.value;
      state.specs[side] = v === "now" ? { current: true } : { doc: ident, id: v.split("|")[1] };
      ready = load();
    });
    return sel;
  };
  const pickers = { left: picker("left"), right: picker("right") };
  const showSpecs = () => {
    for (const side of ["left", "right"]) {
      const s = state.specs[side], sel = pickers[side];
      if (s.current) { sel.value = "now"; continue; }
      const opt = [...sel.options].find((o) => o.value.endsWith(`|${s.id}`));
      if (opt) sel.value = opt.value;
    }
  };
  const swap = h("button", { type: "button", class: "btn compare-swap", title: "Swap the two sides" }, "Swap Sides");
  swap.addEventListener("click", () => {
    state.specs = { left: state.specs.right, right: state.specs.left };
    showSpecs();
    ready = load();
  });
  const zoomBox = makeZoomBox(document, {
    zoom: () => state.zoom, set: (z) => setZoom(z, false), min: ZMIN, max: ZMAX,
    entries: [{ label: "Fit width", run: () => setZoom(null, true) }, "-", ...ZOOMS.map((z) => ({ zoom: z }))],
    format: (z) => `${Math.round(z * 100)}%`, label: "Zoom",
    title: "Zoom, both sides: click to type a zoom (25% to 400%); ▾ for Fit width and set zooms",
  });
  zoomBox.el.classList.add("compare-zoom");
  const tick = (label, title, on, set) => {
    const box = h("input", { type: "checkbox", checked: on });
    box.addEventListener("change", () => set(box.checked));
    return h("label", { class: "compare-switch", title }, box, ` ${label}`);
  };
  const marksBox = tick("Marks", "Outline what changed over the pages", true, (on) => { state.marks = on; root.classList.toggle("no-marks", !on); });
  const togetherBox = tick("Scroll together", "Scrolling one side scrolls the other with it", true, (on) => { state.together = on; });
  const legend = h("span", { class: "compare-legend", "aria-hidden": "true" },
    h("span", { class: "kind-added" }, "Added"), h("span", { class: "kind-removed" }, "Removed"), h("span", { class: "kind-changed" }, "Changed"));

  // The list of differences and the two sides
  const list = h("div", { class: "compare-list", role: "listbox", "aria-label": "Differences", tabindex: 0 });
  const pane = (side) => h("div", { class: `compare-pane ${side}`, tabindex: -1, "aria-label": side === "left" ? "Left side" : "Right side" });
  const panes = { left: pane("left"), right: pane("right") };
  const sheets = { left: h("div", { class: "compare-sheet" }), right: h("div", { class: "compare-sheet" }) };
  panes.left.append(sheets.left);
  panes.right.append(sheets.right);
  const status = h("p", { class: "compare-status", role: "status" }, "Opening…");
  const root = h("div", { class: "compare-body" },
    h("div", { class: "compare-tools" }, h("span", { class: "compare-zoom-label" }, "Zoom"), zoomBox.el, marksBox, togetherBox, swap, legend),
    h("div", { class: "compare-main" },
      h("div", { class: "compare-listcol" }, status, list),
      h("div", { class: "compare-side" }, h("div", { class: "compare-head" }, h("span", {}, "Left"), pickers.left), panes.left),
      h("div", { class: "compare-side" }, h("div", { class: "compare-head" }, h("span", {}, "Right"), pickers.right), panes.right)));
  showSpecs();

  const dlg = ui.dialog(name ? `Compare: ${name}` : "Compare", root);
  dlg.classList.add("compare-dialog");
  // Closed (Close, Escape, or by the app): the engine lets go of both sides, once. (Close and
  // Escape say so at once; a dialog's own close event can come late in a window that isn't drawing)
  const release = () => {
    if (state.closed) return;
    state.closed = true;
    clearTimeout(scanning);
    for (const o of Object.values(seen)) o.disconnect();
    resized.disconnect();
    if (state.token) rpc("history_sides_close", state.token).catch(() => {});
  };
  dlg.addEventListener("close", release);
  dlg.addEventListener("cancel", release);
  dlg.querySelector("form")?.addEventListener("submit", release);
  (focusPicker ? pickers.left : list).focus();

  // Pages: drawn as they come into view (either side's pane), and their objects' boxes then too
  const watch = (p) => new IntersectionObserver((got) => {
    for (const e of got) {
      if (e.isIntersecting) { state.visible.add(e.target); show(e.target); } else state.visible.delete(e.target);
    }
  }, { root: p, rootMargin: `${MARGIN}px` });
  const seen = { left: watch(panes.left), right: watch(panes.right) };
  // (and looked for by their place too, after each change of rows, zoom or scroll: an observer's
  // first report can come late, or not at all in a window that isn't drawing)
  let scanning = 0;
  const scanSoon = () => { clearTimeout(scanning); scanning = setTimeout(scan, 60); };
  function scan() {
    if (state.closed) return;
    for (const side of ["left", "right"]) {
      const p = panes[side], top = p.scrollTop - MARGIN, bottom = p.scrollTop + p.clientHeight + MARGIN;
      for (const slot of sheets[side].querySelectorAll(".compare-slot[data-side]")) {
        if (slot.offsetTop > bottom || slot.offsetTop + slot.offsetHeight < top) { state.visible.delete(slot); continue; }
        state.visible.add(slot);
        show(slot);   // (a larger picture asked for when zoomed in)
      }
    }
  }
  const resized = new ResizeObserver(() => { if (state.fit && state.sides) setZoom(null, true, false); });
  resized.observe(panes.right);

  const k = () => state.zoom * PX_PER_PT;   // (px per point)
  const sidePages = (side) => state.sides?.[side]?.pages || [];
  const maxWidth = () => Math.max(1, ...sidePages("left").map((p) => p.width || 0), ...sidePages("right").map((p) => p.width || 0));
  const fitZoom = () => Math.max(0.05, (panes.right.clientWidth - 2 * PAD - 2) / (maxWidth() * PX_PER_PT));

  function boxesOf(side, index) {
    const key = `${state.token}|${side}|${index}`;
    if (!state.boxes.has(key)) state.boxes.set(key, rpc("history_side_boxes", state.token, side, index).catch(() => ({ size: null, boxes: {} })));
    return state.boxes.get(key);
  }

  // A page's picture, at the set width for its size now (only ever a larger one asked for after)
  function picture(slot) {
    const img = slot.querySelector("img");
    if (!img) return;
    const want = widthFor(Math.ceil(parseFloat(slot.style.width) * (window.devicePixelRatio || 1)));
    if (Number(img.dataset.w || 0) >= want) return;
    img.dataset.w = String(want);
    img.src = sideUrl(state.token, slot.dataset.side, Number(slot.dataset.index), want);
  }
  async function show(slot) {
    if (!slot.dataset.side) return;
    picture(slot);
    if (slot.dataset.marked) return;
    slot.dataset.marked = "1";
    const token = state.token, got = await boxesOf(slot.dataset.side, Number(slot.dataset.index));
    if (token !== state.token || !slot.isConnected) return;
    mark(slot, got.boxes || {});
  }

  // The outlines over one side's page: removed and changed on the left, added and changed on the right
  function mark(slot, boxes) {
    const side = slot.dataset.side, index = Number(slot.dataset.index), layer = slot.querySelector(".compare-marks");
    layer.replaceChildren();
    for (const o of state.diff?.objects || []) {
      const here = side === "left" ? o.status !== "added" && o.a_page === index : o.status !== "removed" && o.b_page === index;
      const b = here && boxes[o.id];
      if (!b) continue;
      const kind = o.status;
      // (an object only grouped or taken out of a group: outlined when picked, its group says the rest)
      const quiet = o.status === "changed" && o.changes.length === 1 && o.changes[0] === "order" && o.a_parent !== o.b_parent;
      const m = h("div", { class: `compare-mark kind-${kind}${quiet ? " quiet" : ""}${state.selected === o.id ? " selected" : ""}`,
        "data-id": o.id, "data-box": b.join(",") }, h("span", { class: "compare-mark-label" }, markWords(o)));
      m.addEventListener("click", () => select(o.id, { scroll: false }));
      layer.append(m);
    }
    place(layer);
  }
  // Marks put where their boxes are at the zoom now (their label above, or inside at the page's top)
  function place(layer) {
    const kk = k();
    for (const m of layer.children) {
      const [x0, y0, x1, y1] = m.dataset.box.split(",").map(Number);
      Object.assign(m.style, { left: `${x0 * kk}px`, top: `${y0 * kk}px`, width: `${Math.max(2, (x1 - x0) * kk)}px`,
        height: `${Math.max(2, (y1 - y0) * kk)}px` });
      m.classList.toggle("label-inside", y0 * kk < 14);
    }
  }

  // The rows of pages on both sides, sized for the zoom
  function build() {
    for (const side of ["left", "right"]) {
      for (const slot of sheets[side].querySelectorAll(".compare-slot")) seen[side].unobserve(slot);
      sheets[side].replaceChildren();
    }
    state.visible.clear();
    state.rows.forEach((row, ri) => {
      for (const side of ["left", "right"]) {
        const index = side === "left" ? row.l : row.r, p = index === null ? null : sidePages(side)[index];
        const words = p ? pageWords(row) : "";
        const head = h("div", { class: "compare-row-head" }, p ? pageName(p, index) : "",
          words ? h("span", { class: "compare-row-note" }, ` — ${words}`) : null);
        const slot = p
          ? h("div", { class: "compare-slot", "data-side": side, "data-index": index, "data-row": ri, role: "img",
            "aria-label": `${side === "left" ? "Left" : "Right"}: ${pageName(p, index)}` },
            h("span", { class: "compare-wait" }, "Drawing the page…"),
            h("img", { alt: "", draggable: "false" }),
            h("div", { class: "compare-marks" }))
          : h("div", { class: "compare-slot empty", "data-row": ri },
            h("span", {}, side === "left" ? "Not on this side (page added)" : "Not on this side (page removed)"));
        sheets[side].append(h("div", { class: "compare-row", "data-row": ri }, head, slot));
        if (p) seen[side].observe(slot);
      }
    });
    size();
  }
  // Every row and page sized for the zoom: the same on both sides, so they line up and scroll together
  function size() {
    const kk = k(), sheetW = Math.ceil(maxWidth() * kk) + 2 * PAD;
    state.rows.forEach((row, ri) => {
      const lp = row.l === null ? null : sidePages("left")[row.l], rp = row.r === null ? null : sidePages("right")[row.r];
      const hpx = Math.ceil(Math.max(lp?.height || 0, rp?.height || 0) * kk);
      for (const side of ["left", "right"]) {
        const el = sheets[side].children[ri];
        if (!el) continue;
        const p = side === "left" ? lp : rp, other = side === "left" ? rp : lp;
        el.style.height = `${HEAD + hpx}px`;
        const slot = el.querySelector(".compare-slot");
        const w = Math.round((p || other).width * kk), hh = Math.round((p || other).height * kk);
        Object.assign(slot.style, { width: `${w}px`, height: `${hh}px` });
        const img = slot.querySelector("img");
        if (img) Object.assign(img.style, { width: `${w}px`, height: `${hh}px` });
        const layer = slot.querySelector(".compare-marks");
        if (layer) place(layer);
      }
    });
    for (const side of ["left", "right"]) Object.assign(sheets[side].style, { width: `${sheetW}px`, padding: `${PAD}px`, rowGap: `${GAP}px` });
    scanSoon();   // (only the pages in view after the zoom are asked for again, larger)
  }

  // Zoom: z (or Fit width), keeping what's in the middle of the right side there
  function setZoom(z, fit = false, keep = true) {
    const pn = panes.right;
    const cx = (pn.scrollLeft + pn.clientWidth / 2) / Math.max(1, pn.scrollWidth);
    const cy = (pn.scrollTop + pn.clientHeight / 2) / Math.max(1, pn.scrollHeight);
    state.fit = fit;
    const next = fit ? fitZoom() : Math.min(ZMAX, Math.max(ZMIN, z));
    if (Math.abs(next - state.zoom) < 1e-4 && state.built) { zoomBox.show(state.zoom); return; }
    state.zoom = next;
    size();
    zoomBox.show(state.zoom);
    if (keep && state.selected) select(state.selected, { fromList: true });   // (the object picked stays in the middle)
    else if (keep) {
      for (const p of [panes.right, panes.left]) {
        moveTo(p, cy * p.scrollHeight - p.clientHeight / 2, cx * p.scrollWidth - p.clientWidth / 2);
      }
    }
  }

  // Scrolling together: a pane moved by the other doesn't move it back
  const expected = new Map();
  function moveTo(p, top, left) {
    p.scrollTop = Math.max(0, top);
    p.scrollLeft = Math.max(0, left);
    expected.set(p, [p.scrollTop, p.scrollLeft]);
  }
  for (const side of ["left", "right"]) {
    const p = panes[side], other = panes[side === "left" ? "right" : "left"];
    p.addEventListener("scroll", () => {
      scanSoon();
      const was = expected.get(p);
      if (was && Math.abs(was[0] - p.scrollTop) < 1 && Math.abs(was[1] - p.scrollLeft) < 1) { expected.delete(p); return; }
      expected.delete(p);
      if (!state.together) return;
      if (Math.abs(other.scrollTop - p.scrollTop) < 1 && Math.abs(other.scrollLeft - p.scrollLeft) < 1) return;
      moveTo(other, p.scrollTop, p.scrollLeft);
    }, { passive: true });
  }

  // The list of differences: the figure's settings, then page by page
  function fillList() {
    const d = state.diff, lines = [];
    const objs = d.objects || [];
    const named = (o) => {
      const fromRight = o.status !== "removed";
      const looks = state.looks[fromRight ? "right" : "left"];
      return objectName(looks.items[o.id], looks.assets);
    };
    const s = settingWords(d.settings);
    if (s.length) lines.push(h("div", { class: "compare-line figure", role: "option", tabindex: -1, "data-key": "figure" },
      `The figure’s ${andList(s)} changed`));
    state.rows.forEach((row, ri) => {
      const here = objs.filter((o) => (o.status === "removed" ? row.l !== null && o.a_page === row.l : row.r !== null && o.b_page === row.r));
      const words = pageWords(row);
      if (!here.length && !words) return;
      const p = row.r !== null ? sidePages("right")[row.r] : sidePages("left")[row.l];
      lines.push(h("div", { class: "compare-line page", role: "option", tabindex: -1, "data-key": `row:${ri}`, "data-row": ri },
        h("b", {}, pageName(p, row.r !== null ? row.r : row.l)), words ? ` — ${words}` : ""));
      for (const o of here) {
        lines.push(h("div", { class: `compare-line object kind-${o.status}`, role: "option", tabindex: -1, "data-key": `id:${o.id}`, "data-id": o.id },
          h("span", { class: "compare-swatch", "aria-hidden": "true" }), `${named(o)} — ${andList(changeWords(o))}`));
      }
    });
    list.replaceChildren(...lines);
    for (const el of lines) {
      el.addEventListener("click", () => pick(el));
    }
    const n = objs.length + state.rows.filter((r) => pageWords(r)).length + (s.length ? 1 : 0);
    status.textContent = n ? `${n} difference${n === 1 ? "" : "s"}` : "No differences: both sides are the same.";
  }
  const lines = () => [...list.querySelectorAll(".compare-line")];
  function pick(el, focus = true, scroll = true) {
    for (const l of lines()) {
      const on = l === el;
      l.classList.toggle("selected", on);
      l.setAttribute("aria-selected", String(on));
      l.tabIndex = on ? 0 : -1;
    }
    if (!el) return;
    if (focus) list.focus({ preventScroll: true });
    list.setAttribute("aria-activedescendant", el.id || (el.id = `compare-line-${Math.random().toString(36).slice(2, 9)}`));
    el.scrollIntoView({ block: "nearest" });
    if (el.dataset.id) select(el.dataset.id, { fromList: true, scroll });
    else {
      select(null, { fromList: true });
      if (el.dataset.row !== undefined) scrollToRow(Number(el.dataset.row));
    }
  }
  list.addEventListener("keydown", (ev) => {
    if (!["ArrowDown", "ArrowUp", "Home", "End"].includes(ev.key)) return;
    ev.preventDefault();
    const ls = lines(), at = ls.findIndex((l) => l.classList.contains("selected"));
    const i = ev.key === "Home" ? 0 : ev.key === "End" ? ls.length - 1 : at + (ev.key === "ArrowDown" ? 1 : -1);
    if (i >= 0 && i < ls.length) pick(ls[Math.max(0, i)]);
    else if (at < 0 && ls.length) pick(ls[0]);
  });

  function scrollToRow(ri) {
    const row = sheets.right.children[ri];
    if (!row) return;
    for (const p of [panes.right, panes.left]) moveTo(p, row.offsetTop - PAD, p.scrollLeft);
  }

  // One object picked out on both sides (its outline filled in), and scrolled to
  async function select(id, { scroll = true, fromList = false } = {}) {
    state.selected = id;
    for (const m of root.querySelectorAll(".compare-mark")) m.classList.toggle("selected", m.dataset.id === id);
    if (!fromList) {
      const el = id ? list.querySelector(`[data-id="${CSS.escape(id)}"]`) : null;
      if (el) { pick(el, false, scroll); return; }
    }
    if (!id || !scroll) return;
    const o = (state.diff?.objects || []).find((x) => x.id === id);
    if (!o) return;
    const token = state.token;
    const where = [];
    if (o.status !== "removed") where.push(["right", o.b_page]);
    if (o.status !== "added") where.push(["left", o.a_page]);
    for (const [side, index] of where) {
      const got = await boxesOf(side, index);
      if (token !== state.token || state.selected !== id) return;
      const b = got.boxes?.[id];
      const slot = sheets[side].querySelector(`.compare-slot[data-side="${side}"][data-index="${index}"]`);
      if (!slot) continue;
      const row = slot.parentElement, kk = k();
      const [x0, y0, x1, y1] = b || [0, 0, 0, 0];
      const top = row.offsetTop + HEAD + ((y0 + y1) / 2) * kk - panes[side].clientHeight / 2;
      const left = slot.offsetLeft + ((x0 + x1) / 2) * kk - panes[side].clientWidth / 2;
      moveTo(panes[side], b ? top : row.offsetTop - PAD, b ? left : 0);
      if (state.together) break;   // (the other side follows)
    }
    if (state.together) {
      const [side] = where[0] || [];
      if (side) {
        const other = panes[side === "left" ? "right" : "left"];
        moveTo(other, panes[side].scrollTop, panes[side].scrollLeft);
      }
    }
  }

  // Both sides held (again: a side changed, or swapped), what changed, the rows drawn. Loads can
  // overlap (sides chosen or swapped quickly): only the latest is shown, the others let go of what
  // they held; the comparison replaced is let go once the new one is shown (awaited, so the engine
  // has let go of it when `ready` resolves: a window's calls can be answered out of order)
  let loads = 0;
  const letGo = (token) => (token ? rpc("history_sides_close", token).catch(() => {}) : Promise.resolve());
  async function load() {
    const mine = ++loads, stale = () => state.closed || mine !== loads;
    status.textContent = "Finding what changed…";
    list.replaceChildren();
    root.classList.add("loading");
    let opened, diff, looksL, looksR;
    try {
      opened = await rpc("history_sides_open", state.specs, state.specs.left.current || state.specs.right.current ? store.doc : null);
      if (stale()) return letGo(opened.token);
      diff = await rpc("history_side_diff", opened.token, "left", "right");
      const objs = diff.objects || [];
      [looksL, looksR] = await Promise.all([
        rpc("history_side_looks", opened.token, "left", objs.filter((o) => o.status === "removed").map((o) => o.id)),
        rpc("history_side_looks", opened.token, "right", objs.filter((o) => o.status !== "removed").map((o) => o.id))]);
    } catch (err) {
      if (opened) await letGo(opened.token);
      if (stale()) return;
      status.textContent = `Couldn’t compare: ${err.message || err}`;
      root.classList.remove("loading");
      return;
    }
    if (stale()) return letGo(opened.token);
    const old = state.token;
    Object.assign(state, { token: opened.token, sides: opened.sides, diff, looks: { left: looksL, right: looksR }, selected: null });
    state.boxes.clear();
    state.rows = pageRows(sidePages("left"), sidePages("right"), diff.pages);
    if (state.fit || !state.built) state.zoom = state.fit ? fitZoom() : state.zoom;
    build();
    state.built = true;
    zoomBox.show(state.zoom);
    fillList();
    root.classList.remove("loading");
    announce(status.textContent);
    await letGo(old);
  }

  ready = load();
  const view = { dlg, state, panes, sheets, list, pickers, zoomBox, get ready() { return ready; }, select, setZoom };
  return view;
}
