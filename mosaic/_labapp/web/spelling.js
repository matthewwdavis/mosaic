// Spelling in the page, shared by the apps (labapp/web, served to each app's page as
// labapp/spelling.js and labapp/spelling.css). The words are looked up by the app (labapp/spelling.py:
// the Mac's own dictionary on a Mac, the SCOWL word list elsewhere; one API method,
// spellcheck(action, payload)); this is the page's side:
//
// - Spelling: asking the app, with what was asked kept (a text checked once until a word is learned
//   or the English changes), the words ignored while the page is open, and a change listener;
// - EditableSpelling: wavy red underlines under the misspelled words of an element being typed in
//   (contenteditable), drawn with the CSS Custom Highlight API: nothing is put into the element, so
//   what it holds, and what the app reads out of it, is the same with them or without. Where there's
//   no such API, a see-through layer over the element (outside it) draws them. The word being typed
//   (the caret at its end) isn't underlined until you move on from it;
// - menuEntries: the right-click menu's lines for a flagged word: the guesses, Learn Spelling, Ignore
//   Spelling (in the app's own menu);
// - SpellingWalk and spellingPanel: Check Spelling, every text the app hands it in turn: each
//   misspelled word with its guesses, Change, Change All, Ignore, Ignore All, Learn;
// - spellingSettings: the Settings section: the switch, the English, the words learned (Forget).
//
// Offsets are UTF-16 code units (a JavaScript string's), as the app answers.

export const LANGUAGES = [["en-US", "English (US)"], ["en-GB", "English (UK)"], ["en-CA", "English (Canada)"], ["en-AU", "English (Australia)"]];
export const HIGHLIGHT = "labapp-spelling";
const WORD_CHAR = /[\p{L}\p{N}'’]/u;
const BLOCKS = new Set(["DIV", "P", "LI", "UL", "OL", "H1", "H2", "H3", "H4", "H5", "H6", "BLOCKQUOTE", "PRE", "TR", "TABLE"]);

// ---------------------------------------------------------------------------------------------
// Asking the app

export class Spelling {
  // call(action, payload) -> Promise (the app's spellcheck); language() -> "en-US"...; on() -> whether
  // spelling is checked (the app's switch)
  constructor({ call, language = () => "en-US", on = () => true } = {}) {
    this.call = call;
    this.language = language;
    this.on = on;
    this.cache = new Map();     // language + text -> [[start, end], ...]
    this.ignored = new Set();   // words ignored while the page is open (Ignore Spelling, Ignore All)
    this.listeners = new Set();
  }

  key(text) { return `${this.language()}\u0001${text}`; }

  // Each text's misspelled words: [[{start, end, word}], ...], less the ignored; the texts not asked
  // about yet in one request
  async check(texts) {
    const want = [...new Set(texts.filter((t) => t && t.trim() && !this.cache.has(this.key(t))))];
    if (want.length) {
      const lang = this.language();
      const got = await this.call("check", { texts: want, language: lang });
      want.forEach((t, k) => this.cache.set(`${lang}\u0001${t}`, Array.isArray(got?.[k]) ? got[k] : []));
      if (this.cache.size > 4000) this.cache = new Map([...this.cache].slice(-2000));
    }
    return texts.map((t) => (this.cache.get(this.key(t)) || []).map(([start, end]) => ({ start, end, word: t.slice(start, end) }))
      .filter((i) => i.end > i.start && i.end <= t.length && !this.ignored.has(i.word)));
  }

  async suggest(word) {
    try { return (await this.call("suggest", { word, language: this.language() })) || { misspelled: false, guesses: [] }; } catch { return { misspelled: false, guesses: [] }; }
  }

  async learn(word) {
    const have = await this.call("learn", { word });
    this.cache.clear();
    this.changed("learn", word);
    return have;
  }

  async forget(word) {
    const have = await this.call("forget", { word });
    this.cache.clear();
    this.changed("forget", word);
    return have;
  }

  learned() { return this.call("learned", {}); }

  ignore(word) {
    this.ignored.add(word);
    this.changed("ignore", word);
  }

  // The switch or the English changed (the app says so): every underline drawn again
  reset() {
    this.cache.clear();
    this.changed("reset");
  }

  changed(what, word = null) { for (const fn of this.listeners) { try { fn(what, word); } catch (e) { console.warn(e); } } }
  onChange(fn) { this.listeners.add(fn); return () => this.listeners.delete(fn); }
}

// ---------------------------------------------------------------------------------------------
// An editable element's text, and where each character is

// {text, segs: [{node, at}]}: the element's text nodes in order (each at its place in text); a <br>
// and the start of a block (a paragraph's div) are a line break between them
export function readText(root) {
  let text = "";
  const segs = [];
  const walk = (node) => {
    for (const child of node.childNodes || []) {
      if (child.nodeType === 3) {
        segs.push({ node: child, at: text.length });
        text += child.data;
      } else if (child.nodeType === 1) {
        if (child.nodeName === "BR") { text += "\n"; continue; }
        const block = BLOCKS.has(child.nodeName);
        if (block && text && !text.endsWith("\n")) text += "\n";
        walk(child);
        if (block && text && !text.endsWith("\n")) text += "\n";
      }
    }
  };
  walk(root);
  return { text, segs };
}

// A place in the text as a DOM point: [node, offset], or null. Where two nodes meet, a word's start
// is in the node after, its end (preferEnd) in the node before
export function pointAt(segs, offset, preferEnd = false) {
  let best = null;
  for (const s of segs) {
    const len = s.node.data.length;
    if (offset < s.at || offset > s.at + len) continue;
    if (preferEnd ? offset > s.at : offset < s.at + len) return [s.node, offset - s.at];
    best ||= [s.node, offset - s.at];
  }
  return best;
}

// A DOM point (a text node and an offset in it) as a place in the text, or -1
export function offsetOf(segs, node, offset) {
  const s = segs.find((x) => x.node === node);
  return s ? s.at + offset : -1;
}

// The word being typed: the caret at its end in the focused element (not underlined until you move on)
export function typingWord(text, issue, caret) {
  if (caret == null || caret !== issue.end) return false;
  return !(issue.end < text.length && WORD_CHAR.test(text[issue.end]));
}

// ---------------------------------------------------------------------------------------------
// Underlines in an element being typed in

const drawn = new Map();   // EditableSpelling -> its ranges (one highlight for all of them)

function paintHighlights(name) {
  const all = [...drawn.values()].flat();
  if (!all.length) { CSS.highlights.delete(name); return; }
  CSS.highlights.set(name, new Highlight(...all));
}

export const highlightsWork = () => typeof CSS !== "undefined" && !!CSS.highlights && typeof Highlight === "function";

export class EditableSpelling {
  // el: the element (contenteditable); spelling: a Spelling; active() -> whether it's being typed in
  // now (the app's own idea: a hidden editor isn't); overlay: force the see-through layer (tests)
  constructor(el, spelling, { active = () => true, delay = 350, name = HIGHLIGHT, overlay = !highlightsWork() } = {}) {
    this.el = el;
    this.spelling = spelling;
    this.active = active;
    this.delay = delay;
    this.name = name;
    this.useOverlay = overlay;
    this.issues = [];   // {start, end, word, range}
    this.seq = 0;
    this.timer = null;
    this.layer = null;
    this.onInput = () => this.edited();
    this.onBlur = () => this.soon(0);   // (left: the word last typed is underlined now, if it's misspelled)
    this.onScroll = () => { if (this.useOverlay && this.issues.length) this.draw(); };
    el.addEventListener("input", this.onInput);
    el.addEventListener("blur", this.onBlur);
    window.addEventListener("resize", this.onScroll);
    this.off = spelling.onChange(() => this.soon(0));
  }

  get doc() { return this.el.ownerDocument; }

  caret(segs) {
    const sel = this.doc.getSelection?.();
    if (!sel || !sel.rangeCount || !sel.isCollapsed || this.doc.activeElement !== this.el) return null;
    return offsetOf(segs, sel.focusNode, sel.focusOffset);
  }

  // Typed: the underline on the word being changed goes at once (the others move with the text:
  // a highlight's ranges are live); the element is checked again a moment after typing stops
  edited() {
    const sel = this.doc.getSelection?.();
    if (sel && sel.rangeCount && this.issues.length) {
      const at = sel.getRangeAt(0);
      const keep = this.issues.filter((i) => {
        try { return !(i.range.comparePoint(at.startContainer, at.startOffset) === 0 || i.range.collapsed); } catch { return false; }
      });
      if (keep.length !== this.issues.length) { this.issues = keep; this.draw(); }
    }
    this.soon();
  }

  soon(delay = this.delay) {
    clearTimeout(this.timer);
    this.timer = setTimeout(() => { this.timer = null; this.run().catch((e) => console.warn("spelling:", e)); }, delay);
  }

  // Checked now: the misspelled words, if the text is still what was asked about
  async run() {
    const seq = ++this.seq;
    if (!this.el.isConnected || !this.active() || !this.spelling.on()) { this.clear(); return; }
    const { text } = readText(this.el);
    let got = [];
    if (text.trim()) {
      try { [got] = await this.spelling.check([text]); } catch { got = []; }
    }
    if (seq !== this.seq) return;
    const now = readText(this.el);
    if (now.text !== text || !this.active() || !this.spelling.on()) { if (now.text !== text) this.soon(); else this.clear(); return; }
    const caret = this.caret(now.segs);
    const issues = [];
    for (const i of got) {
      if (typingWord(text, i, caret)) continue;
      const a = pointAt(now.segs, i.start), b = pointAt(now.segs, i.end, true);
      if (!a || !b) continue;
      const range = this.doc.createRange();
      try { range.setStart(a[0], a[1]); range.setEnd(b[0], b[1]); } catch { continue; }
      issues.push({ ...i, range });
    }
    this.issues = issues;
    this.draw();
  }

  draw() {
    if (!this.useOverlay) {
      if (this.issues.length) drawn.set(this, this.issues.map((i) => i.range)); else drawn.delete(this);
      paintHighlights(this.name);
      return;
    }
    // The see-through layer: a short wavy line under each piece of each word, where it is on screen
    if (!this.issues.length) { this.layer?.remove(); this.layer = null; return; }
    if (!this.layer) {
      this.layer = this.doc.createElement("div");
      this.layer.className = "labapp-spelling-layer";
      this.layer.setAttribute("aria-hidden", "true");
      this.doc.body.append(this.layer);
    }
    this.layer.replaceChildren(...this.issues.flatMap((i) => [...i.range.getClientRects()].map((r) => {
      const line = this.doc.createElement("i");
      Object.assign(line.style, { left: `${r.left}px`, top: `${r.bottom - 2}px`, width: `${r.width}px` });
      return line;
    })));
  }

  clear() {
    clearTimeout(this.timer);
    this.timer = null;
    this.seq++;
    this.issues = [];
    this.draw();
  }

  // The flagged word at a point on screen (a right-click): the issue, or null
  wordAt(x, y) {
    if (!this.issues.length) return null;
    let node = null, offset = 0;
    if (this.doc.caretRangeFromPoint) {
      const r = this.doc.caretRangeFromPoint(x, y);
      if (r) [node, offset] = [r.startContainer, r.startOffset];
    } else if (this.doc.caretPositionFromPoint) {
      const p = this.doc.caretPositionFromPoint(x, y);
      if (p) [node, offset] = [p.offsetNode, p.offset];
    }
    // (on the word itself: the point's own box, as a click a little past a line's end isn't on it)
    const onIt = (i) => [...i.range.getClientRects()].some((r) => x >= r.left - 1 && x <= r.right + 1 && y >= r.top - 1 && y <= r.bottom + 1);
    if (node) {
      for (const i of this.issues) {
        try { if (i.range.isPointInRange(node, offset) && onIt(i)) return i; } catch { /* (another document's node) */ }
      }
    }
    return this.issues.find(onIt) || null;
  }

  // The flagged word the caret is in or at (the menu key)
  wordAtCaret() {
    const sel = this.doc.getSelection?.();
    if (!sel || !sel.rangeCount) return null;
    const r = sel.getRangeAt(0);
    return this.issues.find((i) => { try { return i.range.isPointInRange(r.startContainer, r.startOffset); } catch { return false; } }) || null;
  }

  // A guess taken: the word replaced as if typed (the element's own editing, so its formatting and
  // undo are as for typing)
  replace(issue, text) {
    const sel = this.doc.getSelection();
    if (!issue?.range || issue.range.collapsed || !this.el.contains(issue.range.startContainer)) return false;
    this.el.focus({ preventScroll: true });
    sel.removeAllRanges();
    sel.addRange(issue.range.cloneRange());
    const ok = this.doc.execCommand("insertText", false, text);
    this.issues = this.issues.filter((i) => i !== issue);
    this.draw();
    this.soon(0);
    return ok;
  }

  detach() {
    this.clear();
    this.el.removeEventListener("input", this.onInput);
    this.el.removeEventListener("blur", this.onBlur);
    window.removeEventListener("resize", this.onScroll);
    this.off?.();
    drawn.delete(this);
    this.layer?.remove();
  }
}

// ---------------------------------------------------------------------------------------------
// The right-click menu's lines for a flagged word (an app's menu: {label, run, disabled} and "-")

export function menuEntries(answer, { replace, learn, ignore }) {
  const guesses = (answer?.guesses || []).slice(0, 6);
  return [
    ...(guesses.length ? guesses.map((g) => ({ label: g, run: () => replace(g) })) : [{ label: "No Guesses Found", disabled: true, run: () => {} }]),
    "-",
    { label: "Learn Spelling", run: learn },
    { label: "Ignore Spelling", run: ignore },
  ];
}

// ---------------------------------------------------------------------------------------------
// Check Spelling: every text the app has, in turn

// places() -> [{id, text, label}] (the app's texts now, in order: read again after each change);
// spelling: a Spelling
export class SpellingWalk {
  constructor(spelling, places) {
    this.spelling = spelling;
    this.places = places;
    this.at = { place: 0, offset: 0 };   // where the search goes on from
    this.current = null;                 // {place, index, issue}
    this.changedWords = new Map();       // Change All: word -> its replacement, for the rest of the walk
  }

  // The next misspelled word from where the walk is, or null at the end (Change All's words are
  // changed on the way, by change())
  async next(change = null) {
    for (let guard = 0; guard < 100000; guard++) {
      const list = this.places();
      let found = null;
      for (let p = this.at.place; p < list.length && !found; p++) {
        const [issues] = await this.spelling.check([list[p].text || ""]);
        const from = p === this.at.place ? this.at.offset : 0;
        const issue = issues.find((i) => i.start >= from);
        if (issue) found = { place: list[p], index: p, issue };
        else this.at = { place: p + 1, offset: 0 };
      }
      if (!found) { this.current = null; return null; }
      // (a word Change All was asked for: changed on the way, and the texts read again)
      const all = this.changedWords.get(found.issue.word);
      if (all !== undefined && change) {
        const ok = await change(found.place, found.issue, all);
        this.at = { place: found.index, offset: ok ? found.issue.start + all.length : found.issue.end };
        continue;
      }
      this.current = found;
      this.at = { place: found.index, offset: found.issue.end };
      return found;
    }
    return null;
  }

  // The word now changed (the app has changed it in its text): the walk goes on after it
  changed(text) {
    if (!this.current) return;
    this.at = { place: this.current.index, offset: this.current.issue.start + text.length };
  }

  changeAll(word, text) { this.changedWords.set(word, text); }
}

// ---------------------------------------------------------------------------------------------
// Check Spelling's panel (in the app's own dialog): the word, where it is, its guesses, and the buttons

// opts: walk (a SpellingWalk); show(place, issue): the app shows where it is; change(place, issue,
// text): the app changes the word in its text (true when it did); onDone(): no more words
export function spellingPanel(doc, { walk, show = () => {}, change, onDone = () => {} }) {
  const h = (tag, attrs = {}, ...kids) => {
    const el = doc.createElement(tag);
    for (const [k, v] of Object.entries(attrs)) {
      if (v == null || v === false) continue;
      if (k === "class") el.className = v; else if (k === "text") el.textContent = v; else el.setAttribute(k, v === true ? "" : v);
    }
    el.append(...kids.filter((x) => x != null));
    return el;
  };
  const status = h("p", { class: "spelling-status", role: "status", "aria-live": "polite" });
  const where = h("p", { class: "spelling-where" });
  const context = h("p", { class: "spelling-context" });
  const field = h("input", { type: "text", id: "spelling-change-to", class: "spelling-change-to", spellcheck: "false", autocomplete: "off" });
  const guesses = h("select", { size: "5", class: "spelling-guesses", "aria-label": "Guesses" });
  const btn = (label, cls) => h("button", { type: "button", class: `spelling-${cls}` }, label);
  const changeBtn = btn("Change", "change"), changeAllBtn = btn("Change All", "change-all"), ignoreBtn = btn("Ignore", "ignore"),
    ignoreAllBtn = btn("Ignore All", "ignore-all"), learnBtn = btn("Learn", "learn");
  const buttons = [changeBtn, changeAllBtn, ignoreBtn, ignoreAllBtn, learnBtn];
  const panel = h("div", { class: "spelling-panel" },
    status, where, context,
    h("div", { class: "spelling-row" },
      h("div", { class: "spelling-left" }, h("label", { for: "spelling-change-to" }, "Change to"), field, guesses),
      h("div", { class: "spelling-buttons" }, ...buttons)));
  let now = null;

  const busy = (on) => { for (const b of buttons) b.disabled = on || !now; field.disabled = !now; guesses.disabled = !now; };
  const showWord = async (got) => {
    now = got;
    if (!got) {
      status.textContent = "Check Spelling is done: no more misspelled words.";
      where.textContent = "";
      context.replaceChildren();
      field.value = "";
      guesses.replaceChildren();
      busy(false);
      onDone();
      return;
    }
    const { place, issue } = got;
    status.textContent = `Not in the dictionary: “${issue.word}”`;
    where.textContent = place.label || "";
    const t = place.text, a = Math.max(0, issue.start - 40), b = Math.min(t.length, issue.end + 40);
    context.replaceChildren(doc.createTextNode(`${a ? "…" : ""}${t.slice(a, issue.start)}`), h("mark", { class: "spelling-word" }, issue.word),
      doc.createTextNode(`${t.slice(issue.end, b)}${b < t.length ? "…" : ""}`));
    const answer = await walk.spelling.suggest(issue.word);
    if (now !== got) return;
    const list = answer.guesses || [];
    guesses.replaceChildren(...list.map((g) => h("option", { value: g }, g)));
    if (list.length) guesses.selectedIndex = 0;
    field.value = list[0] || issue.word;
    busy(false);
    show(place, issue);
  };
  const advance = async () => {
    busy(true);
    try { await showWord(await walk.next(change)); } catch (e) { status.textContent = `Check Spelling stopped: ${e.message || e}`; }
  };
  guesses.addEventListener("change", () => { if (guesses.value) field.value = guesses.value; });
  guesses.addEventListener("dblclick", () => { if (guesses.value) changeBtn.click(); });
  field.addEventListener("keydown", (e) => { if (e.key === "Enter") { e.preventDefault(); changeBtn.click(); } });
  changeBtn.addEventListener("click", async () => {
    if (!now) return;
    const text = field.value;
    busy(true);
    if (text !== now.issue.word && await change(now.place, now.issue, text)) walk.changed(text);
    await advance();
  });
  changeAllBtn.addEventListener("click", async () => {
    if (!now) return;
    const text = field.value;
    busy(true);
    if (text !== now.issue.word) {
      walk.changeAll(now.issue.word, text);
      if (await change(now.place, now.issue, text)) walk.changed(text);
    }
    await advance();
  });
  ignoreBtn.addEventListener("click", () => advance());
  ignoreAllBtn.addEventListener("click", () => { if (now) walk.spelling.ignore(now.issue.word); advance(); });
  learnBtn.addEventListener("click", async () => {
    if (!now) return;
    busy(true);
    await walk.spelling.learn(now.issue.word);
    await advance();
  });
  panel.start = advance;
  panel.parts = { status, where, context, field, guesses, changeBtn, changeAllBtn, ignoreBtn, ignoreAllBtn, learnBtn };
  return panel;
}

// ---------------------------------------------------------------------------------------------
// Settings ▸ Spelling

// opts: on, setOn(v), language, setLanguage(v), spelling (a Spelling: the words learned, Forget),
// keys: the Check Spelling command's shortcut (shown in the hint)
export function spellingSettings(doc, { on = true, setOn, language = "en-US", setLanguage, spelling, keys = "" } = {}) {
  const h = (tag, attrs = {}, ...kids) => {
    const el = doc.createElement(tag);
    for (const [k, v] of Object.entries(attrs)) {
      if (v == null || v === false) continue;
      if (k === "class") el.className = v; else el.setAttribute(k, v === true ? "" : v);
    }
    el.append(...kids.filter((x) => x != null));
    return el;
  };
  const box = h("input", { type: "checkbox", id: "pref-spelling", checked: on ? true : null });
  box.addEventListener("change", () => setOn?.(box.checked));
  const lang = h("select", { id: "pref-spelling-language" }, ...LANGUAGES.map(([code, name]) => h("option", { value: code, selected: code === language ? true : null }, name)));
  lang.addEventListener("change", () => setLanguage?.(lang.value));
  const list = h("ul", { class: "spelling-learned", "aria-label": "Words learned" });
  const fill = async () => {
    let words = [];
    try { words = (await spelling?.learned()) || []; } catch { words = []; }
    list.replaceChildren(...(words.length ? words.map((w) => {
      const forget = h("button", { type: "button", class: "spelling-forget", "aria-label": `Forget ${w}`, title: `Forget “${w}”: underline it again` }, "Forget");
      forget.addEventListener("click", async () => { await spelling.forget(w); fill(); });
      return h("li", {}, h("span", {}, w), forget);
    }) : [h("li", { class: "spelling-none" }, "None yet: Learn Spelling on a word adds it here.")]));
  };
  fill();
  const fs = h("fieldset", { class: "spelling-settings" }, h("legend", {}, "Spelling"),
    h("label", { class: "check-line", for: "pref-spelling" }, box, h("span", {}, "Check spelling as you type: misspelled words underlined in red while you type in a text box")),
    h("div", { class: "field" }, h("label", { for: "pref-spelling-language" }, "English"), lang),
    h("p", { class: "hint" }, `Check Spelling${keys ? ` (${keys})` : ""} goes through every text in the figure. The words are looked up in a dictionary `
      + "on this computer (on a Mac, the Mac's own); nothing is sent anywhere. Words you learn are shared with prose."),
    h("div", { class: "field" }, h("label", {}, "Words learned")), list);
  fs.refreshLearned = fill;
  return fs;
}
