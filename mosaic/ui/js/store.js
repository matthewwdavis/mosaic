// The document, the selection and undo history. Everything that changes the document goes
// through update() so it can be undone.

import { clone } from "./util.js";
import { upgradeDoc } from "./brackets.js";
import { pruneReloads } from "./reloadreset.js";
import { fusedLooks, keepOwn } from "./fuse.js";

const MAX_HISTORY = 200;

export const store = {
  doc: null,
  path: null,
  dirty: false,
  version: 0,             // counts changes (edits, undo, redo): what autosaving has kept is told by it
  pageIndex: 0,
  pageSel: [],            // ids of other pages selected in the Pages list with the one showing (⌘- and Shift-click)
  selection: [],          // ids of selected items at the working level: the page's, or a group's being edited
  scope: [],              // the groups being edited inside (isolation mode), outermost first
  history: [],
  future: [],
  listeners: new Set(),
  autosaveKey: null,
  afterChange: null,      // set by the canvas: attached line ends follow their objects
  afterLoad: null,        // set by the canvas: what a figure opened needs noted first (noteFollowers)

  on(fn) { this.listeners.add(fn); return () => this.listeners.delete(fn); },
  emit(what, detail) { for (const fn of this.listeners) fn(what, detail); },

  setDoc(doc, path = null) {
    upgradeDoc(doc);   // (brackets from before they had a line of their own)
    this.afterLoad?.(doc);
    this.doc = doc;
    this.path = path;
    this.suggested = null;   // (the name Save offers a document never saved: a deck's, a rename's)
    this.dirty = false;
    this.pageIndex = 0;
    this.pageSel = [];
    this.selection = [];
    this.scope = [];
    this.history = [];
    this.future = [];
    // (several windows can start documents in the same millisecond)
    this.autosaveKey = `doc-${Date.now().toString(36)}${Math.random().toString(36).slice(2, 6)}`;
    this.emit("doc", { reset: true });
    this.emit("selection");
  },

  page() { return this.doc.pages[this.pageIndex]; },
  // Everything on the page (groups whole); any object on it, at any depth
  items() { return this.page().items; },
  item(id) { return findItem(this.items(), id); },
  selected() { return this.selection.map((id) => this.item(id)).filter(Boolean); },
  // The working level: the page's objects, or the parts of the group being edited inside. New
  // objects go here (container(doc) while changing the document), and only these can be picked
  scopeItems(doc = this.doc) {
    let items = doc.pages[this.pageIndex].items;
    for (const id of this.scope) {
      const g = items.find((it) => it.id === id && it.type === "group");
      if (!g) break;
      items = g.items;
    }
    return items;
  },
  container(doc) { return this.scopeItems(doc); },
  // Isolation mode: work inside a group (groups within groups too), the rest faded
  enterGroup(id) {
    if (!this.scopeItems().some((it) => it.id === id && it.type === "group")) return false;
    this.scope = [...this.scope, id];
    this.selection = [];
    this.emit("doc", {});
    this.emit("selection");
    return true;
  },
  // Work at another level (the Objects list picks objects anywhere): out of the groups not on
  // the way there, then in
  setScope(path) {
    let same = 0;
    while (same < this.scope.length && same < path.length && this.scope[same] === path[same]) same++;
    while (this.scope.length > same) this.exitGroup();
    for (const id of path.slice(this.scope.length)) if (!this.enterGroup(id)) return false;
    return true;
  },
  // Out one level, with the group selected; a group left empty goes, as in Illustrator
  exitGroup() {
    if (!this.scope.length) return false;
    const id = this.scope.pop();
    const here = this.scopeItems(), at = here.findIndex((it) => it.id === id);
    const editing = at >= 0 && here[at].editing_symbol;
    if (editing) {
      // A symbol edited in place: its objects go back into the symbol with this change, and the
      // copy comes back (symbols.js)
      this.update("Edit symbol", () => {});
      this.selection = [editing.copy.id];
      this.emit("selection");
      return true;
    }
    if (at >= 0 && !here[at].items.length) this.silent(() => here.splice(at, 1));
    this.selection = here.some((it) => it.id === id) ? [id] : [];
    this.emit("doc", {});
    this.emit("selection");
    return true;
  },
  // A group that's gone (after an undo, say) can't be edited inside
  fixScope() {
    let items = this.doc.pages[this.pageIndex].items;
    const ok = [];
    for (const id of this.scope) {
      const g = items.find((it) => it.id === id && it.type === "group");
      if (!g) break;
      ok.push(id);
      items = g.items;
    }
    this.scope = ok;
  },

  // Snapshot-based undo: take a snapshot, mutate, record it
  snapshot() { return JSON.stringify({ doc: this.doc, pageIndex: this.pageIndex, selection: this.selection }); },
  record(snap, label) {
    this.history.push({ snap, label });
    if (this.history.length > MAX_HISTORY) this.history.shift();
    this.future = [];
    this.dirty = true;
    this.version += 1;
  },
  update(label, fn, { select } = {}) {
    const snap = this.snapshot(), looks = fusedLooks(this.doc);
    const result = fn(this.doc);
    this.afterChange?.(this.doc);
    pruneReloads(this.doc);   // (a picture resized or cropped by hand: its reload's old adjustments go, reloadreset.js)
    keepOwn(looks, this.doc);   // (one of a fused group's objects dashed, lined or filled differently now: it keeps its own, fuse.js)
    this.record(snap, label);
    if (select) this.selection = select;
    this.emit("doc", { label });
    if (select) this.emit("selection");
    return result;
  },
  // Live changes during a drag: one undo step when finished
  beginLive() { this._live = this.snapshot(); this._liveLooks = fusedLooks(this.doc); },
  live() { this.afterChange?.(this.doc); this.emit("doc", { live: true }); },
  endLive(label) {
    if (!this._live) return;
    pruneReloads(this.doc);
    keepOwn(this._liveLooks, this.doc);
    this.record(this._live, label);
    this._live = null;
    this.emit("doc", { label });
  },
  cancelLive() {
    if (!this._live) return;
    this.restore(this._live);
    this._live = null;
  },
  restore(snap) {
    const s = JSON.parse(snap);
    // (the figure's id in History belongs to its file, not to an undo step: Undo after Save As
    // mustn't give the new file the old one's id back)
    const ident = this.doc?.meta?.document_id;
    this.doc = s.doc;
    if (this.doc.meta) {
      if (ident) this.doc.meta.document_id = ident;
      else delete this.doc.meta.document_id;
    }
    this.pageIndex = Math.min(s.pageIndex, this.doc.pages.length - 1);
    this.fixScope();
    this.selection = s.selection.filter((id) => this.scopeItems().some((it) => it.id === id));
    this.emit("doc", {});
    this.emit("selection");
  },
  undo() {
    const h = this.history.pop();
    if (!h) return null;
    this.future.push({ snap: this.snapshot(), label: h.label });
    this.restore(h.snap);
    this.dirty = true;
    this.version += 1;
    return h.label;
  },
  redo() {
    const f = this.future.pop();
    if (!f) return null;
    this.history.push({ snap: this.snapshot(), label: f.label });
    this.restore(f.snap);
    this.dirty = true;
    this.version += 1;
    return f.label;
  },
  // Changes the engine makes on its own (auto-fitted text boxes) don't get an undo step
  silent(fn) { fn(this.doc); this.afterChange?.(this.doc); },

  select(ids) {
    const here = new Set(this.scopeItems().map((it) => it.id));
    this.selection = [...new Set(ids)].filter((id) => here.has(id));
    this.emit("selection");
  },
  // The page showing; `keep`: the other selected pages stay selected (else it's the only one)
  setPage(i, keep = false) {
    this.pageIndex = Math.max(0, Math.min(i, this.doc.pages.length - 1));
    if (!keep) this.pageSel = [];
    this.selection = [];
    this.scope = [];
    this.emit("page");
    this.emit("doc", {});
    this.emit("selection");
  },
  // The pages selected in the Pages list, in order: the one showing and any others still there
  selectedPages() {
    const ids = new Set(this.pageSel);
    return this.doc.pages.map((p, i) => (i === this.pageIndex || ids.has(p.id) ? i : -1)).filter((i) => i >= 0);
  },
  // Select these pages (indices), showing `current` (one of them); the Pages list redraws
  selectPages(indices, current) {
    this.pageSel = indices.filter((i) => i !== current).map((i) => this.doc.pages[i]?.id).filter(Boolean);
    if (current !== this.pageIndex) this.setPage(current, true);
    else this.emit("pages");
  },
  markSaved(path) {
    this.path = path;
    this.dirty = false;
    this.emit("saved");
  },
};

export function findItem(items, id) {
  for (const it of items) {
    if (it.id === id) return it;
    if (it.type === "group") {
      const f = findItem(it.items, id);
      if (f) return f;
    }
  }
  return null;
}

export { clone };
