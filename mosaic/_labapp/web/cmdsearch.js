// Command search: type a few letters of any command, and Return runs it (Matthew, 2 Dec 2026: ⌘⇧P
// in both apps, "every menu command with its shortcut, fuzzy matching, recent commands first,
// Return runs, Escape closes"). Shared by prose (⌘⇧P) and mosaic (⌘⇧P, and its own ⌘/ as
// before), from labapp/web, served to each app's page as labapp/cmdsearch.js and
// labapp/cmdsearch.css by server.py.
//
// The app hands over its commands: {id, label (as shown), name (the short name the letters are
// matched in; the label by default), aka (other short names, as a button shows it: ["To front"]),
// keys (its shortcut, as the app writes it), path (where it is
// in the menus: ["View", "Appearance"]), words (other words that find it: "colour blind"),
// checked (ticked in its menu now), run()}. menuItems() makes them from a menu bar described as
// both apps describe theirs for the Mac's menu bar.
//
// What's typed finds commands by, best first: the name starting with it; each word typed starting
// a word of the name, in order ("sel same"); its letters each starting a word of the name ("tc"
// Track Changes); each word starting a word anywhere (the label, its menu, its other words:
// "appearance dark"); the name or the rest holding it; then its letters in order in the name
// ("expdf" Export as PDF…). British and American spellings find
// each other (colour/color, grey/gray, centre/center, -ise/-ize). Among equals, the ones used
// lately come first, then shorter names. With nothing typed, the ones used lately are on top,
// then every command in the app's order.
//
// ↑ ↓ (Page Up, Page Down) choose, Return (or a click) runs the one chosen, Escape (or a click
// outside) closes it. The browser-free parts (matching, ranking, the menus' commands, the key)
// are exported for the tests.

import { keyLabel } from "./tips.js";

const IS_MAC = typeof navigator !== "undefined" && /Mac|iPhone|iPad/.test(navigator.platform || navigator.userAgent || "");

// The shortcut, as both apps write it on a Mac (⌘⇧P; keyLabel in tips.js: Ctrl+Shift+P elsewhere)
export const SEARCH_KEYS = "⇧⌘P";
// How many of the commands used last are kept, and shown on top
export const RECENT_MAX = 8;

// Whether a key press is the command search's ⌘⇧P (Ctrl+Shift+P off the Mac)
export function isSearchKey(e, mac = IS_MAC) {
  if (!e || !e.shiftKey || e.altKey) return false;
  if (mac ? !e.metaKey || e.ctrlKey : !e.ctrlKey || e.metaKey) return false;
  return String(e.key || "").toLowerCase() === "p";   // (the letter P in any keyboard layout)
}

// Words as they're matched: small letters, no accents, anything else a space
export function normalize(s) {
  return String(s ?? "").normalize("NFD").replace(/[̀-ͯ]/g, "").toLowerCase()
    .replace(/[^\p{L}\p{N}]+/gu, " ").trim();
}

// The same words spelled the other side of the Atlantic, so either finds the other
const TO_US = [[/colour/g, "color"], [/grey/g, "gray"], [/centre/g, "center"], [/metre/g, "meter"],
  [/([a-z]{2,})is(e|es|ed|ing|ation|ations)\b/g, "$1iz$2"]];
const TO_UK = [[/color/g, "colour"], [/gray/g, "grey"], [/center/g, "centre"], [/meter/g, "metre"],
  [/([a-z]{2,})iz(e|es|ed|ing|ation|ations)\b/g, "$1is$2"]];
const respell = (s, rules) => rules.reduce((t, [re, to]) => t.replace(re, to), s);
const spellings = (s) => [...new Set([s, respell(s, TO_US), respell(s, TO_UK)])];
const wordsOf = (s) => (s ? s.split(" ") : []);

// What an item is matched against (worked out once per item)
function prepare(item) {
  if (item._match) return item._match;
  const name = normalize(item.name ?? item.label);
  const rest = normalize([item.label, ...(item.aka || []), ...(item.path || []), item.words || ""].join(" "));
  const names = [...new Set([name, ...(item.aka || []).map(normalize)].filter(Boolean).flatMap(spellings))];
  const all = spellings(`${name} ${rest}`);
  const m = {
    names,
    nameWords: names.map(wordsOf),
    text: all.join(" "),
    words: [...new Set(all.flatMap(wordsOf))],
  };
  Object.defineProperty(item, "_match", { value: m, enumerable: false, configurable: true });
  return m;
}

// Each query word starting a word of `words`, in order (not necessarily side by side)
function inOrder(qw, words) {
  let i = 0;
  for (const w of words) if (i < qw.length && w.startsWith(qw[i])) i++;
  return i === qw.length;
}

// The places of `letters` in order in `s`, the first starting a word, taking a word's first letter
// where the rest still fits after it; null when they aren't there
export function letterPlaces(s, letters) {
  const starts = (i) => i === 0 || s[i - 1] === " ";
  const fits = (from, k) => {   // (letters k… in order from `from` on)
    for (let i = from; k < letters.length && i < s.length; i++) if (s[i] === letters[k]) k++;
    return k === letters.length;
  };
  const at = [];
  let p = 0;
  for (let k = 0; k < letters.length; k++) {
    const c = letters[k];
    let found = -1;
    for (let i = p; i < s.length; i++) {
      if (s[i] !== c) continue;
      if (starts(i) && fits(i + 1, k + 1)) { found = i; break; }
      if (found < 0 && k > 0) found = i;   // (the first one, unless a word's first letter turns up where the rest fits)
    }
    if (found < 0) return null;
    at.push(found);
    p = found + 1;
  }
  return at;
}

// How well an item matches what's typed: 0 for not at all; higher is better (see the top)
export function score(item, query) {
  const q = normalize(query);
  if (!q) return 1;
  const m = prepare(item);
  const qw = wordsOf(q);
  if (m.names.some((n) => n.startsWith(q))) return 100;
  if (m.nameWords.some((ws) => inOrder(qw, ws))) return 90;
  const letters = q.replace(/ /g, "");
  // (each letter starting a word of the name, in order: "tc" Track Changes, before a word holding "tc")
  if (letters.length >= 2 && m.names.some((n) => letterPlaces(n, letters)?.every((i) => i === 0 || n[i - 1] === " "))) return 85;
  if (qw.every((w) => m.words.some((x) => x.startsWith(w)))) return 80;
  if (m.names.some((n) => n.includes(q))) return 70;
  if (m.text.includes(q)) return 60;
  if (qw.every((w) => m.words.some((x) => x.startsWith(w)) || (w.length >= 3 && m.text.includes(w)))) return 55;
  if (letters.length < 2) return 0;
  let best = 0;
  for (const n of m.names) {
    const at = letterPlaces(n, letters);
    if (!at) continue;
    const firsts = at.filter((i) => i === 0 || n[i - 1] === " ").length / at.length;
    const together = at.length > 1 ? at.slice(1).filter((i, k) => i === at[k] + 1).length / (at.length - 1) : 1;
    best = Math.max(best, 20 + 10 * firsts + 10 * together);
  }
  return best;
}

// The items to show for what's typed, best first: [{item, score, recent}] (recent: its place among
// the ones used lately, or -1). With nothing typed, the recent ones first, then the rest in order.
export function rank(items, query, recent = [], { limit = Infinity } = {}) {
  const when = new Map(recent.map((id, i) => [id, i]));
  const rows = items.map((item, i) => ({ item, i, score: score(item, query), recent: when.has(item.id) ? when.get(item.id) : -1 }))
    .filter((r) => r.score > 0);
  const empty = !normalize(query);
  const recentFirst = (a, b) => (a.recent < 0 ? Infinity : a.recent) - (b.recent < 0 ? Infinity : b.recent);
  const len = (r) => normalize(r.item.name ?? r.item.label).length;
  rows.sort((a, b) => b.score - a.score || recentFirst(a, b) || (empty ? 0 : len(a) - len(b)) || a.i - b.i);
  return rows.slice(0, limit);
}

// The list of the commands used lately, after running `id`
export function remember(recent, id, max = RECENT_MAX) {
  return [id, ...(recent || []).filter((x) => x !== id)].slice(0, max);
}

// Where a label's letters match what's typed, for showing them: [[from, to], …]
export function marks(label, query) {
  const q = normalize(query);
  if (!q) return [];
  const low = String(label).toLowerCase();
  const whole = low.indexOf(q);
  if (whole >= 0) return [[whole, whole + q.length]];
  const out = [];
  for (const w of wordsOf(q)) {
    const re = new RegExp(`(^|[^\\p{L}\\p{N}])(${w.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")})`, "u");
    const hit = re.exec(low);
    if (hit) out.push([hit.index + hit[1].length, hit.index + hit[1].length + w.length]);
  }
  if (out.length) return out.sort((a, b) => a[0] - b[0]);
  // (letters in order: in the label, with anything not a letter as a space, so places stay the label's)
  const at = letterPlaces(low.replace(/[^\p{L}\p{N}]/gu, " "), q.replace(/ /g, ""));
  return at ? at.map((i) => [i, i + 1]) : [];
}

// The commands in a menu bar as the apps describe theirs for the Mac's (menuSpec): [{title,
// items: [{title, action, keys, check, enabled, items} or "-"]}]. Items that are AppKit's own
// (selector), web addresses, Open Recent, the Window menu and anything switched off are left out;
// a command in two menus is listed once, where it's first.
export function menuItems(spec, { skip = [] } = {}) {
  const out = [], seen = new Set(skip);
  const walk = (items, path) => {
    for (const it of items || []) {
      if (!it || typeof it !== "object" || it.recent || it.window || it.selector || it.url) continue;
      const title = String(it.title || "");
      if (it.items) { walk(it.items, [...path, title]); continue; }
      if (!it.action || it.enabled === false || seen.has(it.action)) continue;
      seen.add(it.action);
      out.push({ id: it.action, label: title, keys: it.keys || "", path, ...(it.check !== undefined ? { checked: !!it.check } : {}) });
    }
  };
  for (const m of spec || []) if (m && !m.window) walk(m.items, [m.title]);
  return out;
}

// Where each command is in the menus, for an app whose commands come from elsewhere: {id: path}
export function menuPaths(spec) {
  return Object.fromEntries(menuItems(spec).map((it) => [it.id, it.path]));
}

let opened = 0;

// Opens the command search over the window. items(): the commands now (see the top); run(item):
// runs one not carrying its own run(); recent(): the ids used lately, newest first;
// keep(ids): saves that list; keys(k): a shortcut as shown (tips.js's keyLabel by default: ⌘ on a
// Mac, Ctrl+ elsewhere); className: the app's own classes for the box; restore(): where the keys
// go after it closes (the element that had them before, by default). Returns {el (the <dialog>),
// input, list, close(), shown() (the items listed)}; a second call while it's open returns the
// first.
export function openCommandSearch(doc = document, { items, run = () => {}, recent = () => [], keep = () => {},
  keys = keyLabel, className = "", placeholder = "Type to find a command…", label = "Search commands", limit = Infinity,
  restore = null } = {}) {
  const open = doc.querySelector("dialog.labapp-cmdsearch[open]");
  if (open && open._cmdsearch) { open._cmdsearch.input.focus(); return open._cmdsearch; }
  const n = ++opened;
  const listId = `labapp-cmdsearch-list-${n}`;
  const before = doc.activeElement;
  const all = (items ? items() : []).filter((it) => it && it.id != null && it.label);
  const dlg = doc.createElement("dialog");
  dlg.className = `labapp-cmdsearch${className ? ` ${className}` : ""}`;
  dlg.setAttribute("aria-label", label);
  // (a plain text box, not a search box: in one, Escape empties it instead of closing; typed
  // exactly as typed, with no capitals, corrections or spelling marks)
  const input = doc.createElement("input");
  Object.assign(input, { type: "text", className: "labapp-cmdsearch-input", placeholder, spellcheck: false, autocomplete: "off" });
  for (const [k, v] of Object.entries({ role: "combobox", "aria-expanded": "true", "aria-controls": listId, "aria-autocomplete": "list",
    "aria-label": label, autocapitalize: "off", autocorrect: "off" })) input.setAttribute(k, v);
  const list = doc.createElement("ul");
  list.className = "labapp-cmdsearch-list";
  list.id = listId;
  list.setAttribute("role", "listbox");
  list.setAttribute("aria-label", "Commands");
  dlg.append(input, list);

  const shortcut = (k) => (keys ? keys(k) : k);   // (as the app writes it: tips.js's keyLabel)
  let shown = [], at = 0, closed = false;
  const lines = () => [...list.querySelectorAll(".labapp-cmdsearch-item")];
  const light = (i, scroll = true) => {
    at = i;
    lines().forEach((li, j) => li.setAttribute("aria-selected", String(j === i)));
    const li = lines()[i];
    if (li) {
      input.setAttribute("aria-activedescendant", li.id);
      if (scroll) li.scrollIntoView?.({ block: "nearest" });
    } else input.removeAttribute("aria-activedescendant");
  };
  const nameWithMarks = (text, q) => {
    const span = doc.createElement("span");
    span.className = "labapp-cmdsearch-name";
    let p = 0;
    for (const [a, b] of marks(text, q)) {
      if (a < p) continue;
      if (a > p) span.append(text.slice(p, a));
      const mk = doc.createElement("mark");
      mk.textContent = text.slice(a, b);
      span.append(mk);
      p = b;
    }
    if (p < text.length) span.append(text.slice(p));
    return span;
  };
  const head = (text) => {
    const li = doc.createElement("li");
    li.className = "labapp-cmdsearch-head";
    li.setAttribute("role", "presentation");
    li.textContent = text;
    return li;
  };
  const render = () => {
    const q = input.value;
    const ids = recent() || [];
    shown = rank(all, q, ids, { limit }).map((r) => r.item);
    const empty = !normalize(q);
    const recentCount = empty ? shown.filter((it) => ids.includes(it.id)).length : 0;
    const out = [];
    shown.forEach((it, i) => {
      if (recentCount && i === 0) out.push(head("Recently used"));
      if (recentCount && i === recentCount) out.push(head("All commands"));
      const li = doc.createElement("li");
      li.className = `labapp-cmdsearch-item${it.checked ? " checked" : ""}`;
      li.id = `${listId}-${i}`;
      li.setAttribute("role", "option");
      li.append(nameWithMarks(it.label, q));
      if (it.path && it.path.length) {
        const where = doc.createElement("span");
        where.className = "labapp-cmdsearch-path";
        where.textContent = it.path.join(" ▸ ");
        li.append(where);
      }
      if (it.keys) {
        const kbd = doc.createElement("kbd");
        kbd.className = "labapp-cmdsearch-keys";
        kbd.textContent = shortcut(it.keys);
        li.append(kbd);
      }
      if (it.checked) li.title = "On now";
      li.addEventListener("mousedown", (e) => e.preventDefault());   // (the box keeps the keys)
      li.addEventListener("mousemove", () => { if (at !== i) light(i, false); });
      li.addEventListener("click", () => choose(i));
      out.push(li);
    });
    if (!shown.length) {
      const none = doc.createElement("li");
      none.className = "labapp-cmdsearch-empty";
      none.setAttribute("role", "presentation");
      none.textContent = "No command matches";
      out.push(none);
    }
    list.replaceChildren(...out);
    light(Math.min(at, Math.max(shown.length - 1, 0)));
  };
  const close = () => {
    if (closed) return;
    closed = true;
    if (dlg.open) dlg.close();
    dlg.remove();
    try {
      if (restore) restore();
      else if (before && before.isConnected && before !== doc.body) before.focus?.({ preventScroll: true });
    } catch { /* (nothing to give the keys back to) */ }
  };
  const choose = (i) => {
    const it = shown[i];
    if (!it) return;
    close();
    try { keep(remember(recent() || [], it.id)); } catch { /* (the list isn't kept: still run it) */ }
    if (typeof it.run === "function") it.run(); else run(it);
  };
  input.addEventListener("input", () => { at = 0; render(); });
  input.addEventListener("keydown", (e) => {
    e.stopPropagation();   // (the app's own keys wait till it's closed)
    if (e.isComposing) return;
    const k = e.key, page = 8;
    if (k === "Escape") { e.preventDefault(); close(); return; }
    if (k === "Enter") { e.preventDefault(); choose(at); return; }
    const count = shown.length;
    if (!count) return;
    let to = null;
    if (k === "ArrowDown" || (k === "Tab" && !e.shiftKey)) to = (at + 1) % count;
    else if (k === "ArrowUp" || (k === "Tab" && e.shiftKey)) to = (at - 1 + count) % count;
    else if (k === "PageDown") to = Math.min(count - 1, at + page);
    else if (k === "PageUp") to = Math.max(0, at - page);
    if (to === null) return;
    e.preventDefault();
    light(to);
  });
  // (Escape the browser's own way, and a click on the dimmed window round it, close it too)
  dlg.addEventListener("cancel", (e) => { e.preventDefault(); close(); });
  dlg.addEventListener("mousedown", (e) => { if (e.target === dlg) { const r = dlg.getBoundingClientRect();
    if (e.clientX < r.left || e.clientX > r.right || e.clientY < r.top || e.clientY > r.bottom) { e.preventDefault(); close(); } } });
  dlg.addEventListener("close", () => { if (!closed) close(); });

  const handle = { el: dlg, input, list, close, shown: () => shown.slice(), render };
  dlg._cmdsearch = handle;
  doc.body.append(dlg);
  if (dlg.showModal) dlg.showModal(); else dlg.setAttribute("open", "");
  render();
  input.focus();
  return handle;
}
