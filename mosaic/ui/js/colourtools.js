// Colour tools for every colour picker (fill, line, outline, text, gradient stops, scale bars…):
//
// - The colour menus' two rows under their colours (7 Dec 2026): "This figure", the colours the open
//   figure already uses (fills, lines, outlines, text), most used first; and "Recent", the last
//   RECENT colours applied anywhere, newest first, each once, kept in the settings (recent_colours,
//   added to by the engine's recent_colour under its settings lock) so every figure and window shares
//   them and they last between launches. A colour counts as used when it's applied: a choice from a
//   menu, a hex code typed, the eyedropper; a colour from the system's picker once it has rested a
//   moment (its panel sends a change for every step of a drag).
// - The eyedropper: a button beside every colour (and ⇧I, for the colour last changed) picks a colour
//   from the page. The engine draws the page at that point as the export does (sample_colour), so
//   it's the figure's own colour, a placed plot's too, whatever the screen and the colour-vision
//   preview show. While it's on the pointer over the page is a pipette; Escape, ⇧I again, or a click
//   outside the page cancels it.

import { keyLabel } from "../../labapp/tips.js";
import { rpc } from "./api.js";
import { canvas, findDeep } from "./canvas.js";
import { store } from "./store.js";
import { colourHolders, linked } from "./swatches.js";
import { announce, h, parseHex, pathIcon } from "./util.js";

export const RECENT = 10;        // (as the engine's RECENT_COLOURS)
export const FIGURE_MAX = 20;    // the figure's colours shown: two rows of ten at most
export const SETTLE_MS = 700;    // a colour from the system picker counts once it's rested this long
// A pipette (after Lucide's), for the buttons and the pointer
export const EYEDROPPER = "M2 22l1-1h3l9-9M3 21v-3l9-9M15 6l3.4-3.4a2.1 2.1 0 1 1 3 3L18 9l.4.4a2.1 2.1 0 1 1-3 3l-3.8-3.8a2.1 2.1 0 1 1 3-3l.4.4z";
// The colour properties I can pick for, with what changes and its undo name
const PROPS = {
  fill: "Fill colour", line: "Line colour", text: "Text colour", outline: "Outline colour",
};

// The recent list with a colour put first: each colour once, the newest RECENT (as the engine's
// add_recent_colour)
export function addRecent(list, colour) {
  const c = parseHex(colour);
  const out = c ? [c] : [];
  for (const x of list || []) {
    const v = parseHex(x);
    if (v && !out.includes(v)) out.push(v);
  }
  return out.slice(0, RECENT);
}

// The colours the figure uses on its pages and in its symbols (not the styles' own): [{color, n}],
// most used first, then in the order they're first met; text without a colour of its own is black
export function figureColours(doc, max = FIGURE_MAX) {
  if (!doc) return [];
  const counts = new Map();
  for (const holder of colourHolders({ pages: doc.pages || [], symbols: doc.symbols || [] })) {
    const c = parseHex(holder.color ?? ("t" in holder ? "#000000" : null));
    if (c) counts.set(c, (counts.get(c) || 0) + 1);
  }
  return [...counts].map(([color, n], i) => ({ color, n, i })).sort((a, b) => b.n - a.n || a.i - b.i)
    .slice(0, max).map(({ color, n }) => ({ color, n }));
}

// Which property a colour field sets, from its label ("Fill colour", "Stop 2 colour", "Line colour"…)
export function propOf(label) {
  const l = String(label || "").toLowerCase();
  if (/^(fill|stop)/.test(l)) return "fill";
  if (l.startsWith("line")) return "line";
  if (l.startsWith("text")) return "text";
  if (l.startsWith("outline")) return "outline";
  return null;
}

const runsOf = (it) => (it.text?.paragraphs || []).flatMap((p) => p.runs || []);
const ownColour = (it) => it.type === "scalebar" || it.type === "bracket";
// Whether an object has the property, and setting it
const HAS = {
  fill: (it) => !!it.fill && !it.fill.gradient,
  line: (it) => !!it.stroke || ownColour(it) || (it.type === "picture" && !!it.border),
  text: (it) => runsOf(it).some((r) => (r.t || "").length),
  outline: (it) => !!it.outline,
};
const SET = {
  fill: (it, c) => { it.fill = linked({ ...it.fill, color: c }, null); },
  line: (it, c) => {
    if (ownColour(it)) linked(it, null).color = c;
    else if (it.type === "picture" && !it.stroke) it.border = linked({ ...it.border, color: c }, null);
    else it.stroke = linked({ ...it.stroke, color: c }, null);
  },
  text: (it, c) => { for (const r of runsOf(it)) linked(r, null).color = c; },
  outline: (it, c) => { it.outline = linked({ ...it.outline, color: c }, null); },
};
// The objects a colour goes to: those selected, and what's in selected groups
const leaves = (items) => items.flatMap((it) => (it.type === "group" ? leaves(it.items || []) : [it]));

// The property I picks for: the one last changed, when the selection has it; else the selection's
// main colour, as its first object has one: its fill, else its line, else its text (null: none)
export function propFor(items, last) {
  const all = leaves(items);
  if (last && HAS[last] && all.some(HAS[last])) return last;
  for (const p of ["fill", "line", "text", "outline"]) if (all[0] && HAS[p](all[0])) return p;
  for (const p of ["fill", "line", "text", "outline"]) if (all.some(HAS[p])) return p;
  return null;
}

const tipHex = (c) => c.toUpperCase();

export const colourTools = {
  app: null,
  last: null,       // the colour property last changed ("fill", "line", "text", "outline")
  active: null,     // the eyedropper while it's on: {label, prop, apply, button}
  swallow: false,   // the rest of the click that picked (its mouseup and click aren't the page's)
  timers: new Map(),
  saving: Promise.resolve(),   // the recent colours being saved, one after another
  sent: 0,

  init(app) {
    this.app = app;
    // The eyedropper's click on the page, before the page sees it (no selecting, dragging or ending typing)
    const stage = () => canvas.stage;
    document.addEventListener("pointerdown", (e) => {
      if (!this.active) { this.swallow = false; return; }
      if (e.target.closest?.(".eyedrop-btn")) return;   // (its own button: on and off)
      if (!stage()?.contains(e.target)) { this.stop(false); return; }
      e.preventDefault();
      e.stopImmediatePropagation();
      this.swallow = true;
      setTimeout(() => { this.swallow = false; }, 1500);   // (a pointer that never sends its click)
      if (e.button !== 0) { this.stop(true); return; }
      this.pickAt(e);
    }, true);
    for (const type of ["mousedown", "pointerup", "mouseup", "click", "dblclick"]) {
      document.addEventListener(type, (e) => {
        if (!this.swallow || !stage()?.contains(e.target)) return;
        e.preventDefault();
        e.stopImmediatePropagation();
        if (type === "click" || type === "dblclick") this.swallow = false;
      }, true);
    }
    window.addEventListener("keydown", (e) => {
      if (!this.active || e.key !== "Escape") return;
      e.preventDefault();
      e.stopImmediatePropagation();
      this.stop(true);
    }, true);
    window.addEventListener("blur", () => { this.swallow = false; });
  },

  // The recent colours, newest first
  recent() { return addRecent(this.app?.prefs?.recent_colours || [], null); },

  // A colour applied: first in Recent (here at once, and in the settings), and its property the
  // one I picks for next. opts.soon: a key for a picker that sends a change for every step of a
  // drag (counted once it has rested SETTLE_MS)
  used(colour, prop = null, opts = {}) {
    const c = parseHex(colour);
    if (!c) return;
    if (prop) this.last = prop;
    if (opts.soon) {
      clearTimeout(this.timers.get(opts.soon));
      this.timers.set(opts.soon, setTimeout(() => { this.timers.delete(opts.soon); this.used(c); }, SETTLE_MS));
      return;
    }
    if (!this.app) return;
    this.app.prefs.recent_colours = addRecent(this.app.prefs.recent_colours, c);
    // (one at a time, in order, so the settings have them newest first too; the list the engine
    // hands back, with another window's colours in it, is taken from the last)
    const n = ++this.sent;
    this.saving = this.saving.then(() => rpc("recent_colour", c)).then((list) => {
      if (n === this.sent && Array.isArray(list)) this.app.prefs.recent_colours = list;
    }).catch(() => {});
  },

  // The colour menus' rows under their colours: "This figure" and "Recent", as context-menu entries.
  // now: the colour the field has (ticked); choose(colour): applies one
  menuRows(now, choose) {
    const cur = parseHex(now), names = new Map((store.doc?.swatches || []).map((s) => [parseHex(s.color), s.name]));
    const chip = (color, desc) => ({ color, checked: color === cur,
      name: names.get(color) ? `${names.get(color)} ${tipHex(color)}` : tipHex(color), desc });
    const fig = figureColours(store.doc), rec = this.recent();
    const none = (label) => ({ label, disabled: true, run: () => {} });
    return ["-",
      { heading: "This figure" },
      fig.length ? { chips: fig.map(({ color, n }) => chip(color, `Used ${n === 1 ? "once" : `${n} times`} in this figure`)),
        label: "Colours in this figure", run: choose } : none("No colours in this figure yet"),
      { heading: "Recent" },
      rec.length ? { chips: rec.map((color, i) => chip(color, i === 0 ? "The colour used last, in any figure" : "Used recently, in any figure")),
        label: "Recent colours", run: choose } : none("None yet: colours you use appear here"),
    ];
  },

  // The eyedropper button beside a colour. prepare(): the function that applies a colour picked,
  // or null when there's nothing to pick for (it says why)
  button(label, prop, prepare, { mini = false } = {}) {
    const what = label.toLowerCase();
    const b = h("button", { type: "button", class: mini ? "tool mini eyedrop-btn" : "btn eyedrop-btn", "aria-pressed": "false",
      "aria-label": `Pick the ${what} from the page`, "data-tip-name": `Pick the ${what} from the page`, "data-tip-keys": "⇧I",
      "data-tip-desc": "Eyedropper: click anywhere on the page to use the colour there; Escape cancels. "
        + `${keyLabel("⇧I")} starts it for the colour you changed last`, tabindex: mini ? -1 : null }, pathIcon(EYEDROPPER));
    if (mini) b.addEventListener("mousedown", (e) => e.preventDefault());   // (the text being typed keeps the focus)
    b.addEventListener("click", () => {
      if (this.active?.button === b) { this.stop(true); return; }
      const apply = prepare();
      if (apply) this.start({ label, prop, apply, button: b });
    });
    return b;
  },

  // The eyedropper on: the next click on the page picks its colour for apply(colour) (null: only
  // into Recent)
  start({ label = null, prop = null, apply = null, button = null } = {}) {
    this.stop(false);
    this.active = { label, prop, apply, button };
    document.body.classList.add("eyedropping");
    button?.setAttribute("aria-pressed", "true");
    announce(`Eyedropper: click the page to pick ${label ? `the ${label.toLowerCase()}` : "a colour for Recent"}. Escape cancels`);
  },
  stop(say = false) {
    const a = this.active;
    if (!a) return;
    this.active = null;
    document.body.classList.remove("eyedropping", "eyedrop-busy");
    a.button?.setAttribute("aria-pressed", "false");
    if (say) announce("Eyedropper cancelled");
  },

  async pickAt(e) {
    const a = this.active, [x, y] = canvas.toPage(...canvas.eventPoint(e)), page = store.page();
    if (!(x >= 0 && y >= 0 && x <= page.width && y <= page.height)) {
      announce("Click on the page to pick a colour from it, or press Escape");
      return;
    }
    document.body.classList.add("eyedrop-busy");
    let c = null;
    try {
      c = parseHex(await rpc("sample_colour", store.doc, store.pageIndex, [x, y]));
    } catch (err) {
      announce(`The colour couldn't be read: ${err.message}`);
    }
    document.body.classList.remove("eyedrop-busy");
    if (this.active !== a) return;   // (cancelled meanwhile)
    this.stop(false);
    if (!c) return;
    if (a.apply) a.apply(c);
    else this.used(c);
    announce(a.label ? `${a.label} ${tipHex(c)}, picked from the page` : `Picked ${tipHex(c)}: it's first in Recent`);
  },

  // ⇧I: the eyedropper for the selection's colour last changed (or its main colour: propFor); with
  // nothing selected, a colour for Recent. ⇧I again cancels it
  pickForSelection() {
    if (this.active) { this.stop(true); return; }
    const sel = store.doc ? store.selected() : [];
    if (!sel.length) { this.start(); return; }
    const prop = propFor(sel, this.last);
    if (!prop) {
      announce("The selection has no colour to pick for (a fill, line, outline or text); picking a colour for Recent");
      this.start();
      return;
    }
    const ids = [...store.selection], label = PROPS[prop];
    this.start({ label, prop, apply: (c) => {
      store.update(label, (doc) => {
        for (const id of ids) {
          const it = findDeep(doc.pages[store.pageIndex].items, id);
          for (const leaf of it ? leaves([it]) : []) if (HAS[prop](leaf)) SET[prop](leaf, c);
        }
      });
      this.used(c, prop);
    } });
  },
};
