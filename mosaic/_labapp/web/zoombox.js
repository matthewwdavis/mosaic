// The zoom as a percentage you can click and type into, with a ▾ beside it listing set zooms, as
// Illustrator's zoom box (Matthew asked, 27 Nov 2026: "click the small Zoom percent and type in a
// number", the list too, in both apps). Shared by prose (its status bar) and mosaic (its status bar
// and the View tab), from labapp/web, served to each app's page as labapp/zoombox.js and
// labapp/zoombox.css by server.py.
//
// A click selects the percentage, ready to type over. Enter, Tab or a click elsewhere sets the zoom
// typed ("150", "150%", "33.3", "33,3"); Escape puts back the one there was. A zoom past the app's
// limits goes to the limit (his choice); anything that isn't a number changes nothing. ↓ (or ⌥↓)
// opens the list, as the ▾ does; ↑ ↓ move in it, Enter chooses, Escape closes it.
//
// The same box serves any value typed or chosen from a list (makeComboBox, the same function):
// mosaic's text size and font (6 Dec 2026: a datalist there showed only the choices matching what
// the field held, so after a change the list came up nearly empty). Its own parse() reads what's
// typed, entries have a value, and with filter: true typing narrows the list to the lines with
// what's typed in them; the ▾ always shows the whole list, the current line ticked and in view.

import { t } from "./i18n.js";

// A typed zoom as a percentage, or null when it isn't one ("", "abc", "-5")
export function parseZoom(text) {
  const t = String(text ?? "").replace(/\s+/g, "").replace(/%$/, "").replace(",", ".");
  if (!/^(\d+\.?\d*|\.\d+)$/.test(t)) return null;
  const n = Number(t);
  return Number.isFinite(n) ? n : null;
}

// The zoom a typed percentage asks for (1 = 100%), kept within [min, max]; null when it isn't a number
export function typedZoom(text, min, max) {
  const p = parseZoom(text);
  if (p === null) return null;
  return Math.min(max, Math.max(min, p / 100));
}

// A list line's value: its value, or for a zoom box its zoom (undefined for a command)
export const entryValue = (e) => (e && typeof e === "object" ? e.value ?? e.zoom : undefined);
// Two values the same: numbers to within 5e-5 (a zoom to a hundredth of a percent), else equal
export const sameValue = (a, b) => (typeof a === "number" && typeof b === "number" ? Math.abs(a - b) < 5e-5 : a === b);

// The list's line for the value now (a zoom box's zoom): the one at that value, else none
export function currentEntry(entries, z, same = sameValue) {
  if (z === null || z === undefined) return -1;
  return entries.findIndex((e) => entryValue(e) !== undefined && same(entryValue(e), z));
}

// The lines shown for what's typed: every line when nothing is (or no filtering), else the lines
// whose name has what's typed in it (any case), without the lines between groups
export function filterEntries(entries, typed, label = (e) => String(e.label ?? entryValue(e))) {
  const t = String(typed ?? "").trim().toLowerCase();
  if (!t) return entries;
  return entries.filter((e) => e && e !== "-" && label(e).toLowerCase().includes(t));
}

// The fonts a font box offers: those on this computer, then the others the app names (its default
// font, the font now, every font its document uses), once each whatever their case (a font keeps
// this computer's spelling of its name), in alphabetical order. 7 Dec 2026 (mosaic, on Windows and
// Linux): listing only the installed fonts left out the default font and a document's fonts made on
// another computer, so the font now was ticked nowhere and couldn't be chosen back
export function fontChoices(installed, others = []) {
  const names = new Map();
  for (const f of [...(installed || []), ...(others || [])]) {
    const name = typeof f === "string" ? f.trim() : "";
    if (name && !names.has(name.toLowerCase())) names.set(name.toLowerCase(), name);
  }
  return [...names.values()].sort((a, b) => a.toLowerCase().localeCompare(b.toLowerCase()));
}
// Two font names the same whatever their case (a font box's same(), so the font now is ticked)
export const sameFont = (a, b) => (typeof a === "string" && typeof b === "string" ? a.trim().toLowerCase() === b.trim().toLowerCase() : a === b);

// Where the list goes: the open dialog the box is in (a modal dialog is drawn over everything else
// in the page, so a list beside it in the page would be hidden under it), else the page's body
export const listHost = (el, doc) => el?.closest?.("dialog[open]") || doc.body;

const pct = (z) => `${Math.round(z * 100)}%`;
let boxes = 0;

// A zoom box for a window. zoom(): the zoom now; set(z): go to zoom z (1 = 100%, already within
// [min, max]); entries: the list's lines, {label, zoom} (a set zoom), {label, run, keys} (a command,
// with its shortcut shown) or "-" (a line between groups), or a function giving them as the list
// opens; done(): give the keys back to the page (after Enter, Escape or a choice from the list; not
// after a click elsewhere, which already took them); format(z): the zoom as shown ("125%"); title:
// the box's tooltip.
// Any other value (a combo box): get() (or zoom()) the value now (null: none, or mixed), set(v),
// parse(text): the value typed, or null when it isn't one; entries {label, value}; same(a, b);
// filter: typing narrows the list; choicesTip: what the ▾'s callout says.
// Returns {el (to put in the page), show(z) (the zoom shown, as it changes; not while typing),
// field, arrow, open(), close(), listEl() (the list while it's open), editing()}.
export function makeZoomBox(doc = document, { zoom, get = zoom, set, min, max, entries = [], done = () => {}, format = pct,
  parse = (text) => typedZoom(text, min, max), same = sameValue, filter = false,
  title = t("Zoom: click to type a zoom; ▾ for set zooms"), label = t("Zoom"), choicesTip = t("Set zooms to choose from") } = {}) {
  const win = doc.defaultView || window;
  const id = `labapp-zoombox-list-${++boxes}`;   // i18n-ignore (an id)
  const el = doc.createElement("span");
  el.className = "labapp-zoombox";
  // (typed exactly as typed: no automatic capitals, corrections or spelling marks, as the apps' one-line fields)
  el.innerHTML = `<input class="labapp-zoombox-field" type="text" inputmode="decimal" spellcheck="false" autocomplete="off"`
    + ` autocapitalize="off" autocorrect="off"`
    + ` size="5" role="combobox" aria-autocomplete="none" aria-expanded="false" aria-controls="${id}">`
    + `<button type="button" class="labapp-zoombox-arrow" tabindex="-1" aria-haspopup="listbox" aria-expanded="false">`
    + `<svg viewBox="0 0 10 6" width="8" height="5" aria-hidden="true"><path d="M1 1l4 4 4-4"/></svg></button>`;
  const field = el.querySelector("input"), arrow = el.querySelector("button");
  field.setAttribute("aria-label", label);
  field.title = title;
  arrow.setAttribute("aria-label", t("{label} choices", { label }));
  arrow.dataset.tipName = t("{label} choices", { label });
  arrow.dataset.tipDesc = choicesTip;

  let typing = false, list = null, lit = -1, choices = [];
  const show = (z = get()) => { if (!typing) field.value = format(z); };
  const all = () => (typeof entries === "function" ? entries() : entries) || [];
  // (a number past the limits goes to the limit, for a zoom box; anything else as it is)
  const within = (v) => (typeof v === "number" && typeof min === "number" ? Math.min(max, Math.max(min, v)) : v);

  // Typing ------------------------------------------------------------------------------
  const begin = () => {
    if (typing) return;
    typing = true;
    field.value = format(get());
    field.select();
  };
  // The end of typing: the zoom typed set (apply), or the old one put back
  const finish = (apply) => {
    if (!typing) return;
    typing = false;
    if (apply) {
      const z = parse(field.value), now = get();
      if (z !== null && z !== undefined && (now === null || now === undefined || !same(z, now))) set(z);
    }
    show();
  };
  field.addEventListener("mousedown", (e) => {
    if (doc.activeElement === field || e.button !== 0) return;   // (already typing: the caret goes where clicked)
    e.preventDefault();
    field.focus({ preventScroll: true });
    begin();
  });
  field.addEventListener("focus", begin);
  // (a value put in the field by a script, which then says it changed or presses Enter, without
  // the field ever having had the focus: set as if typed)
  const applyTyped = () => {
    const z = parse(field.value), now = get();
    if (z !== null && z !== undefined && (now === null || now === undefined || !same(z, now))) set(z);
    show();
  };
  field.addEventListener("change", () => { if (!typing) applyTyped(); });
  field.addEventListener("blur", () => { close(); finish(true); });
  // (typing: a filtering list narrows to the lines with what's typed, opening if it was shut)
  field.addEventListener("input", () => {
    if (!filter) { if (list) light(-1); return; }
    if (list) { fill(field.value); place(); }
    else open(field.value);
  });
  field.addEventListener("keydown", (e) => {
    const k = e.key;
    if (list && (k === "ArrowDown" || k === "ArrowUp") && !e.altKey) {
      e.preventDefault();
      step(k === "ArrowDown" ? 1 : -1);
      return;
    }
    if (k === "ArrowDown" || (k === "ArrowUp" && e.altKey)) {
      e.preventDefault();
      if (list) close(); else open();
      return;
    }
    if (k === "Enter") {
      e.preventDefault();
      if (list && lit >= 0) { choose(lit); return; }
      close();
      if (typing) finish(true);
      else applyTyped();   // (the keys without the focus having been taken: a script's Enter)
      done();
      return;
    }
    if (k === "Escape") {
      e.preventDefault();
      e.stopPropagation();
      if (list) { close(); return; }
      finish(false);
      done();
      return;
    }
    if (k === "Tab") close();   // (Tab: the field loses the keys and sets the zoom typed, as a click elsewhere)
  });

  // The list ----------------------------------------------------------------------------
  const lines = () => (list ? [...list.querySelectorAll(".labapp-zoombox-item")] : []);
  const light = (i) => {
    const ls = lines();
    lit = i;
    ls.forEach((b, j) => b.classList.toggle("lit", j === i));
    if (i >= 0 && ls[i]) {
      field.setAttribute("aria-activedescendant", ls[i].id);
      ls[i].scrollIntoView?.({ block: "nearest" });
    } else field.removeAttribute("aria-activedescendant");
  };
  const step = (d) => {
    const n = lines().length;
    if (n) light(lit < 0 ? (d > 0 ? 0 : n - 1) : (lit + d + n) % n);
  };
  const choose = (i) => {
    const e = choices[i];
    if (!e) return;
    close();
    if (typing) finish(false);
    const v = entryValue(e);
    if (v !== undefined) set(within(v));
    else if (e.run) e.run();
    show();
    done();
  };
  // Below the box, or above it where there's no room (a status bar's), kept inside the window
  const place = () => {
    const r = el.getBoundingClientRect(), h = list.offsetHeight, w = list.offsetWidth;
    const vw = win.innerWidth, vh = win.innerHeight;
    const below = r.bottom + 2 + h + 8 <= vh || r.top - 2 - h < 8;
    list.style.top = `${Math.max(8, below ? r.bottom + 2 : r.top - 2 - h)}px`;
    list.style.left = `${Math.max(8, Math.min(r.left, vw - w - 8))}px`;
    list.style.maxHeight = `${Math.max(80, (below ? vh - r.bottom : r.top) - 12)}px`;
  };
  const outside = (e) => { if (list && !list.contains(e.target) && !el.contains(e.target)) close(); };
  const away = () => close();
  // The list's lines: all of them, or those with what's typed in them (filter); the line for the
  // value now ticked
  function fill(typed = "") {
    list.replaceChildren();
    choices = [];
    const shown = filter ? filterEntries(all(), typed) : all();
    const now = currentEntry(shown, get(), same);
    shown.forEach((e, i) => {
      if (e === "-") {
        const sep = doc.createElement("div");
        sep.className = "labapp-zoombox-sep";
        sep.setAttribute("role", "separator");
        list.append(sep);
        return;
      }
      if (!e) return;
      const n = choices.length;
      choices.push(e);
      const line = doc.createElement("div");
      line.className = "labapp-zoombox-item";
      line.id = `${id}-${n}`;
      line.setAttribute("role", "option");
      line.setAttribute("aria-selected", String(i === now));
      const name = doc.createElement("span");
      name.className = "labapp-zoombox-name";
      name.textContent = e.label ?? format(entryValue(e));
      line.append(name);
      if (e.keys) {
        const keys = doc.createElement("span");
        keys.className = "labapp-zoombox-keys";
        keys.textContent = e.keys;
        line.append(keys);
      }
      line.addEventListener("mousedown", (ev) => ev.preventDefault());   // (the field keeps the keys meanwhile)
      line.addEventListener("mousemove", () => { if (lit !== n) light(n); });
      line.addEventListener("click", () => choose(n));
      list.append(line);
    });
    list.hidden = !choices.length;
    light(-1);
    return now;
  }
  function open(typed = "") {
    if (list) return;
    list = doc.createElement("div");
    list.className = "labapp-zoombox-list";
    list.id = id;
    list.setAttribute("role", "listbox");
    list.setAttribute("aria-label", label);
    const now = fill(typed);
    listHost(el, doc).append(list);
    place();
    // (the line ticked in view, in a long list)
    const tick = now >= 0 && list.querySelector('[aria-selected="true"]');
    if (tick) list.scrollTop = Math.max(0, tick.offsetTop - (list.clientHeight - tick.offsetHeight) / 2);
    el.classList.add("open");
    field.setAttribute("aria-expanded", "true");
    arrow.setAttribute("aria-expanded", "true");
    doc.addEventListener("mousedown", outside, true);
    win.addEventListener("resize", away);
    win.addEventListener("blur", away);
  }
  function close() {
    if (!list) return;
    list.remove();
    list = null;
    lit = -1;
    el.classList.remove("open");
    field.setAttribute("aria-expanded", "false");
    arrow.setAttribute("aria-expanded", "false");
    field.removeAttribute("aria-activedescendant");
    doc.removeEventListener("mousedown", outside, true);
    win.removeEventListener("resize", away);
    win.removeEventListener("blur", away);
  }
  // (the ▾ gives the field the keys, so ↑ ↓ Enter and Escape work the list; typing stays typing)
  arrow.addEventListener("mousedown", (e) => e.preventDefault());
  arrow.addEventListener("click", () => {
    if (list) { close(); return; }
    if (doc.activeElement !== field) field.focus({ preventScroll: true });
    open();   // (the whole list, whatever is typed)
  });

  show();
  return { el, field, arrow, show, open, close, listEl: () => list, editing: () => typing };
}

// The same box for any value typed or chosen from a list (see makeZoomBox)
export const makeComboBox = makeZoomBox;
