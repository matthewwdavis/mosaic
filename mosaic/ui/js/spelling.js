// Spelling in mosaic: prose's plain dictionary checker (no AI, nothing sent anywhere), its shared
// parts in labapp (web/spelling.js in the page; _labapp/spelling.py looks the words up: the Mac's own
// dictionary on a Mac, the SCOWL word list on Windows and Linux).
//
// - While a text box (or a shape's text, a bracket's label) is typed in, misspelled words get a wavy
//   red underline. It's drawn with the CSS Custom Highlight API over the text editor's own text, so
//   nothing is put into the editor: what's typed, its runs and formatting, and what goes into the
//   figure when typing ends (canvas.js commitEdit) are the same with spelling on or off. The
//   underline is only on screen: exports are drawn by the engine from the figure, never from the page.
//   This module's only hooks into the editor are its element (canvas.editor), the "fa-editing"
//   event canvas.js sends when typing starts and ends, and "fa-editor-filled" when the editor is
//   filled again from the runs (a change from the ribbon while typing: the underlines are found
//   again on its new nodes). The zero-width marker the editor holds where a look waits for typing
//   is left out of the words checked (askEngine).
// - A right-click on an underlined word: its guesses, Learn Spelling, Ignore Spelling (the editor's
//   own menu elsewhere, as before). A guess goes in as if typed (the editor's own insertText).
// - Edit ▸ Check Spelling… (⌥⌘L; F7 on Windows and Linux): every text in the figure in turn (text
//   boxes and shapes' text, panel labels, brackets' labels, symbols' text, descriptions for screen
//   readers), one misspelled word at a time, with Change, Change All, Ignore, Ignore All and Learn.
//   A change is an ordinary undoable edit of that text's letters, through the text model
//   (replaceInRuns: textformat.js's removeRange and insertText; its runs keep their formatting).
// - The switch: Edit ▸ Check Spelling While Typing, View ▸ Spelling in the ribbon, Settings ▸
//   Spelling (with the English and the words learned). On unless switched off.
// - Words learned are the suite's: prose reads the same file (and, on a Mac, the Mac's dictionary).
import { rpc } from "./api.js";
import { canvas, findDeep } from "./canvas.js";
import { contextMenu } from "./contextmenu.js";
import { plainOf } from "./brackets.js";
import { store } from "./store.js";
import { insertText, paraLength, plainParagraphs, removeRange, sliceText } from "./textformat.js";
import { announce, itemBBox, itemLabel } from "./util.js";
import { EditableSpelling, Spelling, SpellingWalk, menuEntries, spellingPanel, spellingSettings } from "../../labapp/spelling.js";

const symbolOf = (doc, id) => (doc.symbols || []).find((s) => s.id === id) || null;
const textOf = (p) => (p?.runs || []).map((r) => r.t || "").join("");

// A word's letters replaced in a paragraph's runs, through the text model (textformat.js, as typing
// over highlighted words does): the new letters in the look of the first letter replaced (a word
// across two runs goes into the first's), the runs on each side keeping theirs, neighbours of one
// look merged. False if the paragraph hasn't those letters
export function replaceInRuns(runs, start, end, text) {
  const ps = [{ runs }], range = { start: [0, start], end: [0, end] };
  if (!(start < end && end <= paraLength(ps[0]))) return false;
  const first = sliceText(ps, range)[0].runs[0];
  const at = removeRange(ps, range);
  insertText(ps, at, plainParagraphs(String(text).replace(/[\r\n]+/g, " "), first));
  runs.splice(0, runs.length, ...ps[0].runs);
  return true;
}

// The editor holds a zero-width space where a look waits for typing (canvas.pendingStyle,
// richtext.placeMarker) until it's filled again. It isn't a letter: the words are checked without
// it ("Hel" + bold "lo" is one word), their places put back where they are in the editor
export const MARKER = "\u200b";
export function withoutMarkers(text) {
  const at = [];
  let out = "";
  for (let i = 0; i < text.length; i++) if (text[i] !== MARKER) { at.push(i); out += text[i]; }
  at.push(text.length);
  return { text: out, at };
}
async function askEngine(action, payload) {
  const texts = action === "check" && Array.isArray(payload?.texts) ? payload.texts : null;
  if (!texts?.some((t) => String(t).includes(MARKER))) return rpc("spellcheck", action, payload);
  const maps = texts.map((t) => withoutMarkers(String(t)));
  const got = await rpc("spellcheck", action, { ...payload, texts: maps.map((m) => m.text) });
  return (got || []).map((list, k) => (Array.isArray(list)
    ? list.map(([a, b, ...rest]) => [maps[k].at[a], b > a ? maps[k].at[b - 1] + 1 : maps[k].at[a], ...rest]) : list));
}
// A flagged word as the dictionary knows it (without a marker)
const plainWord = (w) => String(w || "").split(MARKER).join("");

export const spelling = {
  app: null,
  checker: null,
  underlines: null,
  dialog: null,

  // app: main.js's; dialog(title, body, actions, closeLabel): panels.dialog
  install(app, dialog) {
    this.app = app;
    this.dialog = dialog;
    this.checker = new Spelling({ call: askEngine,
      language: () => app.prefs.spelling_language || "en-US", on: () => app.prefs.spelling !== false });
    const ed = canvas.editor;
    this.underlines = new EditableSpelling(ed, this.checker, { active: () => !!canvas.editing && !ed.hidden });
    document.addEventListener("fa-editing", (e) => { if (e.detail) this.underlines.soon(0); else this.underlines.clear(); });
    // The editor filled again from the runs (a change from the ribbon or the panel while typing, its
    // undo, another zoom: canvas.refill): its words are new nodes, so the underlines are found again
    document.addEventListener("fa-editor-filled", () => { if (canvas.editing) this.underlines.soon(0); });
    ed.addEventListener("contextmenu", (e) => this.rightClick(e));
    ed.addEventListener("keydown", (e) => {
      if (e.key === "ContextMenu" || (e.key === "F10" && e.shiftKey && !e.metaKey && !e.ctrlKey && !e.altKey)) this.menuKey(e);
    });
    // The switch or the English changed (here, from the ribbon or menu, or in another window)
    let seen = [app.prefs.spelling !== false, app.prefs.spelling_language || "en-US"].join("|");
    document.addEventListener("fa-prefs", (e) => {
      const p = e.detail || app.prefs, now = [p.spelling !== false, p.spelling_language || "en-US"].join("|");
      if (now === seen) return;
      seen = now;
      this.checker.reset();
      if (p.spelling === false) this.underlines.clear();
    });
  },

  on() { return this.app.prefs.spelling !== false; },

  async toggle(on = !this.on()) {
    await this.app.savePrefs({ spelling: !!on });
    announce(on ? "Checking spelling while you type: misspelled words underlined in red"
      : `No spelling underlines while you type (Check Spelling, ${this.app.commands.checkSpelling.keys}, still checks the figure)`);
  },

  // The right-click menu on an underlined word, in place of the editor's own
  rightClick(e) {
    if (!canvas.editing || !this.on()) return;
    const issue = this.underlines.wordAt(e.clientX, e.clientY);
    if (!issue) return;
    e.preventDefault();
    this.showMenu(issue, e.clientX, e.clientY);
  },
  menuKey(e) {
    if (!canvas.editing || !this.on()) return;
    const issue = this.underlines.wordAtCaret();
    if (!issue) return;
    e.preventDefault();
    e.stopPropagation();
    const r = issue.range.getBoundingClientRect();
    this.showMenu(issue, r.left, r.bottom);
  },
  async showMenu(issue, x, y) {
    const word = plainWord(issue.word);
    const answer = await this.checker.suggest(word);
    if (!canvas.editing) return;
    contextMenu.show(menuEntries(answer, {
      replace: (g) => { this.underlines.replace(issue, g); announce(`Changed to ${g}`); },
      learn: () => this.learn(word),
      // (as it's flagged too, while a marker is in it)
      ignore: () => { if (word !== issue.word) this.checker.ignored.add(issue.word); this.checker.ignore(word); announce(`“${word}” ignored in this window`); },
    }), x, y, canvas.editor, { label: `Spelling of ${word}` });
  },
  async learn(word) {
    try {
      await this.checker.learn(word);
      announce(`“${word}” learned: it's no longer underlined here or in prose (Settings ▸ Spelling can forget it)`);
    } catch (err) {
      announce(`“${word}” couldn't be learned: ${err.message || err}`);
    }
  },

  // Check Spelling: every text in the figure --------------------------------------------------

  // The figure's texts in reading order: page by page, each page's objects from the top and from the
  // left (inside groups too), then the symbols' own. Each: {id, text, label, page, item, kind
  // ("para", "label", "alt", "pagealt"), para, symbol}
  places(doc = store.doc) {
    const out = [];
    const bbox = (it) => { try { return itemBBox(it); } catch { return [0, 0, 0, 0]; } };
    const order = (items) => [...items].sort((a, b) => {
      const A = bbox(a), B = bbox(b);
      return Math.abs(A[1] - B[1]) > 0.5 ? A[1] - B[1] : A[0] - B[0];
    });
    const where = (page, symbol) => (symbol ? `in the symbol “${symbol.name || "Symbol"}”` : doc.pages.length > 1 ? `on page ${page + 1}` : "");
    const walk = (items, page, symbol) => order(items).forEach((it) => {
      if (it.type === "group") { walk(it.items || [], page, symbol); return; }
      const at = where(page, symbol), base = { page, item: it.id, symbol: symbol?.id || null };
      const kind = it.type === "bracket" ? `Bracket label` : it.attach ? "Panel label" : it.textbox ? "Text box" : "Text in a shape";
      if ((it.type === "shape" || it.type === "bracket") && it.text?.paragraphs) {
        it.text.paragraphs.forEach((p, k) => {
          const text = textOf(p);
          if (text.trim()) out.push({ ...base, id: `${page}|${symbol?.id || ""}|${it.id}|p${k}`, kind: "para", para: k, text, label: `${kind} ${at}`.trim() });
        });
      } else if (it.type === "bracket" && it.label) {
        out.push({ ...base, id: `${page}|${symbol?.id || ""}|${it.id}|label`, kind: "label", text: it.label, label: `${kind} ${at}`.trim() });
      }
      if (typeof it.alt === "string" && it.alt.trim()) {
        out.push({ ...base, id: `${page}|${symbol?.id || ""}|${it.id}|alt`, kind: "alt", text: it.alt,
          label: `Description for screen readers: ${itemLabel(it, doc)} ${at}`.trim() });
      }
    });
    doc.pages.forEach((pg, i) => {
      if (typeof pg.alt === "string" && pg.alt.trim()) {
        out.push({ id: `${i}||page|alt`, page: i, item: null, symbol: null, kind: "pagealt", text: pg.alt,
          label: `The figure's description (alt text) ${doc.pages.length > 1 ? `on page ${i + 1}` : ""}`.trim() });
      }
      walk(pg.items || [], i, null);
    });
    for (const sym of doc.symbols || []) walk(sym.items || [], 0, sym);
    return out;
  },

  // The object a place is in, in a document
  target(doc, place) {
    if (place.kind === "pagealt") return doc.pages[place.page] || null;
    const items = place.symbol ? symbolOf(doc, place.symbol)?.items : doc.pages[place.page]?.items;
    return items ? findDeep(items, place.item) : null;
  },
  // A place's text as the figure has it now
  currentText(doc, place) {
    const it = this.target(doc, place);
    if (!it) return null;
    if (place.kind === "para") return textOf(it.text?.paragraphs?.[place.para]);
    if (place.kind === "label") return it.label || "";
    return it.alt || "";
  },

  // The word changed in the figure (one undo step), if the text there is still as it was
  change(place, issue, text) {
    const now = this.currentText(store.doc, place);
    if (now == null || now.slice(issue.start, issue.end) !== issue.word) return false;
    let done = false;
    store.update("Correct spelling", (doc) => {
      const it = this.target(doc, place);
      if (!it) return;
      if (place.kind === "para") {
        done = replaceInRuns(it.text.paragraphs[place.para].runs, issue.start, issue.end, text);
        if (it.type === "bracket" && done) it.label = plainOf(it);   // (a rich label: its letters as label too)
      } else {
        const key = place.kind === "label" ? "label" : "alt";
        it[key] = it[key].slice(0, issue.start) + text + it[key].slice(issue.end);
        done = true;
      }
    });
    return done;
  },

  // Where a word is: its page shown and its object selected (the group it's in, outside groups)
  show(place) {
    if (place.symbol) return;
    if (store.pageIndex !== place.page) store.setPage(place.page);
    if (store.scope.length) store.setScope([]);
    if (!place.item) { store.select([]); return; }
    const top = store.doc.pages[place.page].items.find((it) => it.id === place.item || (it.type === "group" && findDeep(it.items, place.item)));
    if (top) store.select([top.id]);
  },

  async checkSpelling() {
    if (canvas.editing) canvas.commitEdit();   // (what's being typed goes into the figure first)
    const walk = new SpellingWalk(this.checker, () => this.places());
    const panel = spellingPanel(document, { walk, show: (place) => this.show(place),
      change: (place, issue, text) => this.change(place, issue, text),
      onDone: () => announce("Check Spelling is done: no more misspelled words") });
    for (const b of panel.querySelectorAll("button")) b.classList.add("btn");
    const dlg = this.dialog("Check Spelling", panel, [], "Done");
    dlg.classList.add("spelling-dialog");
    this.panel = panel;
    await panel.start();
    return dlg;
  },

  // Settings ▸ Spelling
  settingsFieldset() {
    const p = this.app.prefs;
    return spellingSettings(document, { on: p.spelling !== false, setOn: (v) => this.app.savePrefs({ spelling: v }),
      language: p.spelling_language || "en-US", setLanguage: (v) => this.app.savePrefs({ spelling_language: v }),
      spelling: this.checker, keys: this.app.commands.checkSpelling?.keys || "" });
  },
};
