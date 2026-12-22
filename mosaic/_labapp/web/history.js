// History: the panel listing a document's checkpoints, its drafts, and History's settings.
// Shared by prose and mosaic (labapp/web, served as labapp/history.js and history.css); each app
// puts the panel in its own dialog and says how to do the parts that are its own.
// The words are plain ones (checkpoint, draft, restore): never git's. ("Draft" is History's word
// for an alternate version of the document; the engine calls them versions.)
//
// The app gives:
//   call(action, payload)  its API's history(action, payload) → HistoryService.handle (Python)
//   docId, docName         the open document's id and name
//   beforeChange()         keep the document as it is in the editor (unsaved work too) before the
//                          panel changes what's open (restore, undo restore, switch draft): the app
//                          calls HistoryService.keep_current(doc, files) — it keeps it with History
//                          off too, so a restore made then can be undone; false stops the change
//   load(entry)            open that checkpoint's content in the editor (and save the file), after a
//                          restore or a switch of draft
//   openCopy(entry)        write that checkpoint out as a new document (the app asks where)
//   compare(entry)         optional: compare that checkpoint with the document as it is
//   combine(entry)         optional: combine another draft's checkpoint (entry.version: its draft)
//                          into the open one: the app asks HistoryService.combine_sides for the
//                          three sides, merges, opens the result and keeps it with
//                          HistoryService.combined; then panel.combined(result) offers Undo Combine
// The panel returned: {el, refresh(), combined(entry), clearRestored()} (clearRestored takes the
// Undo Restore / Undo Combine line away, for an app that has moved on)
//   thumbnail(entry)       optional: a small picture of that checkpoint → Promise<url|null> (asked
//                          for the rows in view only, one at a time, once per checkpoint: a long list
//                          scrolled past asks for none of the rows it passed). Not asked at all, and
//                          no box for it, with Settings ▸ History's switch for them off
//   openSettings()         optional: open Settings ▸ History (the line shown while History is off)
//   confirm(title, text)   a yes/no question → Promise<boolean>
//   ask(title, prompt, value, placeholder)  a line of text → Promise<string|null>
//   message(title, text)   tell the person something → Promise
//   close()                close the panel's dialog
//
// Backups (HistoryService's backup_target): the panel's foot says when the document was last backed
// up, or why not, with Back Up Now; Settings offers them only when the app can (backup_available).
// Settings ▸ History's GitHub sign-in line is historyAccount (below), the same in every app.
//
// While History is off (and the document has a history), the panel can look, Restore, Undo
// Restore and Open as Copy; naming, deleting and changing drafts wait for History to be on (the
// service refuses them too).

import { formatDate, formatNumber, intlLanguage, t } from "./i18n.js";

const DAY = 86400;

// Day headings: Today, Yesterday, the weekday within a week, else the date ("1 Dec 2026")
// (dates in the language in use; English as British English writes them, as History always has)
const dateLanguage = () => (intlLanguage().split("-")[0] === "en" ? "en-GB" : intlLanguage());

export function dayLabel(at, now = Date.now() / 1000) {
  const d = new Date(at * 1000), n = new Date(now * 1000);
  const start = (x) => new Date(x.getFullYear(), x.getMonth(), x.getDate()).getTime() / 1000;
  const days = Math.round((start(n) - start(d)) / DAY);
  if (days === 0) return t("Today");
  if (days === 1) return t("Yesterday");
  if (days > 1 && days < 7) return formatDate(d, { weekday: "long" }, dateLanguage());
  return formatDate(d, { day: "numeric", month: "short", year: "numeric" }, dateLanguage());
}

export function clock(at) {
  return formatDate(new Date(at * 1000), { hour: "2-digit", minute: "2-digit" }, dateLanguage());
}

// A checkpoint's line: its name if it has one, else what made it
export function title(e) {
  if (e.note) return e.note;
  return { save: "Saved", editing: "While editing", restore: "Restored", combine: "Combined", named: "Checkpoint", import: "Saved" }[e.kind] || "Saved";
}

// What's said after the title: words, the file's name then (when it differs from now's)
export function detail(e, docName = "") {
  const bits = [];
  if (e.named && e.kind !== "restore") bits.push("named");
  if (e.kind === "editing" && e.note) bits.push("while editing");
  if (e.words != null) bits.push(`${Number(e.words).toLocaleString("en-GB")} words`);
  if (e.name && docName && e.name !== docName) bits.push(`saved as “${e.name}”`);
  return bits.join(" · ");
}

// Which checkpoints show: named ones only, or all but those made while editing (when hidden)
export function visible(entries, { namedOnly = false, editing = true } = {}) {
  return entries.filter((e, i) => (namedOnly ? e.named : (editing || e.kind !== "editing" || e.named || i === 0)));
}

// Checkpoints under their day's heading, newest first: [{day, entries}]
export function byDay(entries, now = Date.now() / 1000) {
  const out = [];
  for (const e of entries) {
    const day = dayLabel(e.t, now);
    if (!out.length || out[out.length - 1].day !== day) out.push({ day, entries: [] });
    out[out.length - 1].entries.push(e);
  }
  return out;
}

export function bytes(n) {
  if (!n) return "0 MB";
  if (n < 1e6) return `${Math.max(1, Math.round(n / 1e3))} KB`;
  if (n < 1e9) return `${(n / 1e6).toFixed(n < 1e7 ? 1 : 0)} MB`;
  return `${(n / 1e9).toFixed(2)} GB`;
}

const esc = (s) => String(s ?? "").replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));

// The panel. Returns {el, refresh()}; the app puts el in its dialog.
export function historyPanel(doc = document, o) {
  const el = doc.createElement("div");
  el.className = "labapp-history";
  const state = { namedOnly: false, editing: true, selected: null, version: null, data: null, restored: null };
  const pictures = new Map();   // checkpoint id -> url or null (asked for once each)
  const inView = new Set();     // the rows in view
  let asking = false;
  const seen = typeof IntersectionObserver === "function" && o.thumbnail
    ? new IntersectionObserver((rows) => { for (const r of rows) inView[r.isIntersecting ? "add" : "delete"](r.target); nextPicture(); }, { root: null })
    : null;
  const shows = () => !!o.thumbnail && state.data?.pictures !== false;   // (Settings ▸ History's switch)

  const say = async (e) => { await (o.message ? o.message("History", e?.message || String(e)) : null); };
  const run = async (fn) => { try { return await fn(); } catch (e) { await say(e); return null; } };

  async function refresh() {
    const data = await run(() => o.call("list", { doc: o.docId, version: state.version }));
    if (!data) return;
    state.data = data;
    if (!state.version) state.version = data.current;
    draw();
    if (data.importing?.running) setTimeout(() => { if (el.isConnected) refresh(); }, 1500);
    if (data.enabled || data.known) room();
  }

  async function room() {
    const r = await run(() => o.call("room", {}));
    const foot = el.querySelector(".labapp-history-room");
    if (!r || !foot) return;
    const mine = r.documents.find((d) => d.id === o.docId);
    foot.innerHTML = (mine ? `This document's history takes ${bytes(mine.own)}`
      + (mine.shared ? ` (and ${bytes(mine.shared)} it shares with other documents)` : "") + ". " : "")
      + `All history: ${bytes(r.bytes)}.`
      + (r.too_big ? ` <b class="labapp-history-warn">That's more than the ${esc(r.warn_gb)} GB set in History's settings.</b>` : "");
  }

  function draw() {
    const d = state.data;
    if (!d.enabled && !d.known) {
      el.innerHTML = `<p class="labapp-history-note">History is off. When it's on, ${esc(o.appName || "the app")} keeps checkpoints of your documents on this computer, so you can go back to an earlier one, keep drafts and compare them.</p>`
        + `<p><button type="button" data-act="on">Turn On History…</button></p>`;
      el.querySelector("[data-act=on]").onclick = () => turnOn();
      return;
    }
    const versions = d.versions || [];
    const entries = visible(d.entries || [], state);
    if (state.selected && !entries.some((e) => e.id === state.selected)) state.selected = null;
    if (!state.selected && entries.length) state.selected = entries[0].id;
    const vopts = versions.map((v) => `<option value="${esc(v.id)}"${v.id === state.version ? " selected" : ""}>${esc(v.name)}${v.current ? " (open)" : ""}</option>`).join("");
    const on = d.enabled;   // (off: look, Restore, Open as Copy only)
    const pic = shows() ? `<span class="labapp-history-thumb" aria-hidden="true"></span>` : "";
    let rows = "";
    for (const g of byDay(entries)) {
      rows += `<div class="labapp-history-day labapp-pane-sticky" role="presentation">${esc(g.day)}</div>`;
      for (const e of g.entries) {
        const sel = e.id === state.selected;
        rows += `<div class="labapp-history-row${e.named ? " named" : ""}${e.kind === "editing" ? " editing" : ""}${sel ? " selected" : ""}" role="option" aria-selected="${sel}" data-id="${esc(e.id)}" tabindex="${sel ? 0 : -1}">`
          + pic
          + `<span class="labapp-history-time">${esc(clock(e.t))}</span>`
          + `<span class="labapp-history-title">${esc(title(e))}</span>`
          + `<span class="labapp-history-detail">${esc(detail(e, o.docName))}</span></div>`;
      }
    }
    if (!entries.length) rows = `<p class="labapp-history-note">${state.namedOnly ? "No named checkpoints yet: Save Checkpoint keeps the document as it is now under a name." : "No checkpoints yet: one is kept each time you save."}</p>`;
    const viewingOther = state.version && state.version !== d.current;
    const r = state.restored;
    el.innerHTML = (d.importing?.running ? `<p class="labapp-history-busy" role="status">${esc(importText(d.importing))}</p>` : "")
      + (!on ? `<p class="labapp-history-note labapp-history-off">History is off: you can look back, restore and open a copy, but nothing new is kept. `
        + `<button type="button" data-act="${o.openSettings ? "settings" : "on"}">${o.openSettings ? "Settings ▸ History…" : "Turn On…"}</button></p>` : "")
      + (r ? `<p class="labapp-history-notice" role="status">${esc(restoredText(r))} <button type="button" data-act="undorestore">${r.kind === "combine" ? "Undo Combine" : "Undo Restore"}</button></p>` : "")
      + `<div class="labapp-history-bar">`
      + `<label>Draft <select class="labapp-history-version" aria-label="Draft">${vopts}</select></label>`
      + (viewingOther && on ? `<button type="button" data-act="switch">Switch to This Draft</button>` : "")
      + (on ? `<button type="button" data-act="newversion" title="A draft of the document: another line of work, starting from the selected checkpoint">New Draft…</button>`
        + `<button type="button" data-act="renameversion">Rename Draft…</button>`
        + (viewingOther && versions.length > 1 ? `<button type="button" data-act="deleteversion">Delete Draft…</button>` : "")
        + ((d.deleted || []).length ? `<button type="button" data-act="undelete">Bring Back a Draft…</button>` : "") : "")
      + `</div>`
      + `<div class="labapp-history-bar">`
      + `<button type="button" data-act="restore"${viewingOther ? " disabled" : ""} title="Make the selected checkpoint the document as it is (what's there now stays in History)">Restore</button>`
      + `<button type="button" data-act="copy" title="Open the selected checkpoint as a new document">Open as Copy…</button>`
      + (o.compare ? `<button type="button" data-act="compare" title="Compare the selected checkpoint with the document as it is">Compare…</button>` : "")
      + (o.combine && on && viewingOther ? `<button type="button" data-act="combine" title="Bring this draft's changes since the two parted into the draft that's open">Combine…</button>` : "")
      + (on ? `<button type="button" data-act="name">Name…</button><button type="button" data-act="delete">Delete…</button>` : "")
      + `<span class="labapp-history-filters">`
      + `<label><input type="checkbox" data-filter="editing"${state.editing ? " checked" : ""}> While editing</label>`
      + `<label><input type="checkbox" data-filter="namedOnly"${state.namedOnly ? " checked" : ""}> Named only</label></span>`
      + `</div>`
      + `<div class="labapp-history-list${shows() ? " with-thumbs" : ""}" role="listbox" aria-label="Checkpoints" tabindex="-1">${rows}</div>`
      + (d.backup && d.backup.on && d.backup.available
        ? `<p class="labapp-history-backup labapp-history-note">${esc(backupText(d.backup))}`
          + (on ? ` <button type="button" data-act="backup"${d.backup.running ? " disabled" : ""}>Back Up Now</button>` : "") + `</p>` : "")
      + `<p class="labapp-history-room labapp-history-note"></p>`;
    wire();
    inView.clear();
    if (seen) seen.disconnect();   // (the rows before these)
    if (!shows()) { pictures.clear(); return; }
    for (const row of el.querySelectorAll(".labapp-history-row")) {
      picture(row);
      if (seen) seen.observe(row);
      else inView.add(row);
    }
    if (!seen) nextPicture();
  }

  // A row's picture, once it's known, in its fixed-size box (no shift)
  function picture(row) {
    const url = pictures.get(row.dataset.id), box = row.querySelector(".labapp-history-thumb");
    if (!url || !box) return;
    const img = doc.createElement("img");
    img.alt = "";
    img.src = url;
    box.replaceChildren(img);
  }

  // The first row in view without its picture yet has it asked for, then the next, one at a time:
  // what's in view is looked at again after each, so a row scrolled past meanwhile is never asked for
  async function nextPicture() {
    if (asking) return;
    asking = true;
    try {
      while (shows() && el.isConnected !== false) {
        const row = [...el.querySelectorAll(".labapp-history-row")].find((r) => inView.has(r) && !pictures.has(r.dataset.id));
        const e = row && (state.data.entries || []).find((x) => x.id === row.dataset.id);
        if (!e) break;
        let url = null;
        try { url = await o.thumbnail(e); } catch { url = null; }
        if (!shows()) break;
        pictures.set(e.id, url || null);
        for (const r of el.querySelectorAll(".labapp-history-row")) if (r.dataset.id === e.id) picture(r);
      }
    } finally { asking = false; }
  }

  const selectedEntry = () => (state.data?.entries || []).find((e) => e.id === state.selected) || null;

  function wire() {
    el.querySelector(".labapp-history-version")?.addEventListener("change", (ev) => { state.version = ev.target.value; state.selected = null; refresh(); });
    for (const b of el.querySelectorAll("[data-filter]")) b.onchange = () => { state[b.dataset.filter] = b.checked; draw(); room(); };
    for (const r of el.querySelectorAll(".labapp-history-row")) {
      r.onclick = () => select(r.dataset.id);
      r.ondblclick = () => act("copy");
    }
    for (const b of el.querySelectorAll("button[data-act]")) b.onclick = () => act(b.dataset.act);
    el.querySelector(".labapp-history-list")?.addEventListener("keydown", (ev) => {
      if (ev.key !== "ArrowDown" && ev.key !== "ArrowUp") return;
      ev.preventDefault();
      const ids = [...el.querySelectorAll(".labapp-history-row")].map((r) => r.dataset.id);
      const i = ids.indexOf(state.selected) + (ev.key === "ArrowDown" ? 1 : -1);
      if (i >= 0 && i < ids.length) select(ids[i]);
    });
  }

  function select(id) {
    state.selected = id;
    for (const r of el.querySelectorAll(".labapp-history-row")) {
      const on = r.dataset.id === id;
      r.classList.toggle("selected", on);
      r.setAttribute("aria-selected", String(on));
      r.tabIndex = on ? 0 : -1;
      if (on) { r.focus({ preventScroll: true }); r.scrollIntoView({ block: "nearest" }); }
    }
  }

  async function turnOn() {
    const ok = await o.confirm(t("Turn On History"), t("{app} will keep checkpoints of your documents on this computer again (Settings ▸ History has every option).", { app: o.appName || t("The app") }));
    if (!ok) return;
    await run(() => o.call("set_settings", { changes: { enabled: true } }));
    await refresh();
  }

  async function act(what) {
    const d = state.data, e = selectedEntry();
    const viewingOther = state.version && state.version !== d.current;
    const when = e ? `${dayLabel(e.t)} at ${clock(e.t)}` : "";
    if (what === "on") return turnOn();
    if (what === "settings") return o.openSettings();
    if (what === "restore" && e) {
      if (!await o.confirm("Restore", `Make the checkpoint from ${when}${e.note ? ` (“${e.note}”)` : ""} the document as it is? What's there now stays in History, so this can be undone.`)) return;
      if (o.beforeChange && (await o.beforeChange()) === false) return;
      const got = await run(() => o.call("restore", { doc: o.docId, id: e.id }));
      if (got) { await o.load(got); state.selected = got.id; state.restored = got; await refresh(); }
      return;
    }
    if (what === "undorestore" && state.restored) {
      if (o.beforeChange && (await o.beforeChange()) === false) return;
      const got = await run(() => o.call("undo_restore", { doc: o.docId, id: state.restored.id }));
      state.restored = null;
      if (got) { await o.load(got); state.selected = got.id; }
      return refresh();
    }
    state.restored = null;   // (Undo Restore is offered until the next thing done in the panel)
    if (what === "backup") {
      await run(() => o.call("backup_now", { doc: o.docId }));
      setTimeout(() => { if (el.isConnected) refresh(); }, 3000);
      return refresh();
    }
    if (what === "copy" && e) return run(() => o.openCopy(e));
    if (what === "compare" && e) return run(() => o.compare(e));
    if (what === "combine" && e) return run(() => o.combine({ ...e, doc: o.docId, version: state.version }));
    if (what === "name" && e) {
      const v = await o.ask(e.named ? "Rename the Checkpoint" : "Name the Checkpoint", `A name for the checkpoint from ${when} (named ones are kept until you delete them; empty: no name)`, e.named ? e.note : "", "Submitted to the journal");
      if (v === null) return;
      await run(() => o.call("name", { doc: o.docId, id: e.id, note: v.trim() || null }));
      return refresh();
    }
    if (what === "delete" && e) {
      const newest = (d.entries || [])[0];
      if (newest && newest.id === e.id) return o.message("History", "The newest checkpoint is the document as it is, so it stays.");
      if (!await o.confirm("Delete Checkpoint", `Delete the checkpoint from ${when}${e.note ? ` (“${e.note}”)` : ""}? This can't be undone.`)) return;
      await run(() => o.call("delete", { doc: o.docId, ids: [e.id], version: state.version }));
      pictures.delete(e.id);
      return refresh();
    }
    if (what === "newversion") {
      const name = await o.ask("New Draft", `A name for a draft starting from ${e ? `the checkpoint from ${when}` : "the document as it is"}. The draft open now stays as it is.`, "", "Shorter abstract");
      if (!name || !name.trim()) return;
      // (the editor shows the open version's newest: from anything else, it opens what the new version starts from)
      const fromOlder = e && (viewingOther || (d.entries[0] && e.id !== d.entries[0].id));
      if (o.beforeChange && (await o.beforeChange()) === false) return;
      const vid = await run(() => o.call("new_version", { doc: o.docId, name: name.trim(), from: e ? e.id : null, switch: true }));
      if (!vid) return;
      state.version = vid;
      if (fromOlder) await o.load(e);
      return refresh();
    }
    if (what === "switch") {
      if (o.beforeChange && (await o.beforeChange()) === false) return;
      const latest = await run(() => o.call("switch_version", { doc: o.docId, version: state.version }));
      if (latest) await o.load(latest);
      return refresh();
    }
    if (what === "renameversion") {
      const v = (d.versions || []).find((x) => x.id === state.version);
      const name = await o.ask("Rename Draft", "A new name for this draft", v?.name || "", "");
      if (!name || !name.trim()) return;
      await run(() => o.call("rename_version", { doc: o.docId, version: state.version, name: name.trim() }));
      return refresh();
    }
    if (what === "deleteversion") {
      const v = (d.versions || []).find((x) => x.id === state.version);
      if (!await o.confirm("Delete Draft", `Delete the draft “${v?.name}”? It can be brought back for 30 days.`)) return;
      await run(() => o.call("delete_version", { doc: o.docId, version: state.version }));
      state.version = d.current;
      return refresh();
    }
    if (what === "undelete") {
      const gone = d.deleted || [];
      const names = gone.map((g) => g.name).join(", ");
      const pick = gone.length === 1 ? gone[0].name : await o.ask("Bring Back a Draft", `Which one? (${names})`, gone[gone.length - 1].name, "");
      const g = gone.find((x) => x.name === (pick || "").trim());
      if (!g) return;
      const vid = await run(() => o.call("undelete_version", { doc: o.docId, ref: g.ref }));
      if (vid) state.version = vid;
      return refresh();
    }
    return null;
  }

  // The app combined (o.combine): show the open draft, its result selected, with Undo Combine
  async function combined(entry) {
    state.version = null;
    state.selected = entry?.id || null;
    state.restored = entry || null;
    await refresh();
  }

  // The Undo Restore / Undo Combine line taken away (the app has moved on: another document, a save)
  function clearRestored() {
    if (!state.restored) return;
    state.restored = null;
    if (state.data) draw();
  }

  refresh();
  return { el, refresh, combined, clearRestored };
}

// A document's backup, in a line (handle("list").backup): when it was last made, or why not
export function backupText(b, now = Date.now() / 1000) {
  if (!b) return "";
  if (b.running) return "Backing up to GitHub…";
  const at = (t) => `${dayLabel(t, now).replace(/^(Today|Yesterday)$/, (w) => w.toLowerCase())} at ${clock(t)}`;
  if (b.last_error) {
    return `Not backed up: ${b.last_error}`.replace(/\.?$/, ".")
      + (b.next_try && !b.refused ? ` Trying again ${at(b.next_try)}.` : "")
      + (b.last_ok ? ` Last backed up ${at(b.last_ok)}.` : "");
  }
  if (b.last_ok) return `Backed up to GitHub ${at(b.last_ok)}.` + (b.lfs_bytes ? ` Its large files there: ${bytes(b.lfs_bytes)}.` : "");
  return b.when === "manual" ? "Not backed up yet: Back Up Now sends it." : "Not backed up yet.";
}

// What's said after a restore or a combine (beside its Undo Restore / Undo Combine)
export function restoredText(entry) {
  return entry?.note ? `${entry.note}.` : entry?.kind === "combine" ? "Combined." : "Restored.";
}

// How far bringing in the earlier copies is (HistoryService.importing: handle("import")), in a line
export function importText(st) {
  if (!st) return "";
  if (st.running) {
    return st.total
      ? t("Bringing earlier versions into History: {count} of {total}…", { count: formatNumber(Math.min(st.count || 0, st.total)), total: formatNumber(st.total) })
      : t("Bringing earlier versions into History…");
  }
  if (st.error) return t("Some earlier versions couldn't be brought into History; they're still where they were.");
  return t("The earlier versions are in History (File ▸ History…).");
}

// A restore or a combine as a notice for historyNotice (an app that closes the panel after one shows it)
export function restoreNotice(entry, docId) {
  const combine = entry?.kind === "combine";
  return { kind: combine ? "combined" : "restored", text: restoredText(entry), doc: docId, id: entry.id, action: "undo_restore" };
}

// A quiet notice in the app's status bar or along its window's foot: the size notice and the one
// about History being on by default or kept off (HistoryService's notify / handle("notices"):
// action "settings"), an import of earlier copies going on a while ("import": the notice follows
// it, asking o.call("import") every second, says when it's done and goes a little later), or a
// restore's (restoreNotice: action "undo_restore"). Returns the element (the app puts it where it
// shows such messages); it goes when closed, when its button has done its work, or after
// o.timeout ms (0: stays).
//   o.openSettings()  Settings ▸ History      o.call / o.load / o.beforeChange  as the panel's
export function historyNotice(doc = document, notice, o = {}) {
  const el = doc.createElement("div");
  el.className = "labapp-history-notice labapp-history-toast";
  el.setAttribute("role", "status");
  const label = notice.action === "settings" ? t("Settings ▸ History…") : notice.action === "undo_restore" ? (notice.kind === "combined" ? t("Undo Combine") : t("Undo Restore")) : "";
  el.innerHTML = `<span class="labapp-history-notice-text">${esc(notice.text)}</span>`
    + (label ? ` <button type="button" data-act="go">${esc(label)}</button>` : "")
    + ` <button type="button" data-act="close" aria-label="${esc(t("Close"))}" title="${esc(t("Close"))}">×</button>`;
  let timer = null, closed = false;
  const close = () => { closed = true; clearTimeout(timer); el.remove(); };
  el.querySelector("[data-act=close]").onclick = close;
  const go = el.querySelector("[data-act=go]");
  if (go) go.onclick = async () => {
    try {
      if (notice.action === "settings") { close(); if (o.openSettings) await o.openSettings(); return; }
      if (o.beforeChange && (await o.beforeChange()) === false) return;
      const got = await o.call("undo_restore", { doc: notice.doc, id: notice.id });
      close();
      if (got && o.load) await o.load(got);
    } catch (e) { if (o.message) await o.message("History", e?.message || String(e)); }
  };
  if (notice.action === "import" && o.call) {
    const text = el.querySelector(".labapp-history-notice-text");
    const follow = async () => {
      let st = null;
      try { st = await o.call("import", {}); } catch { st = null; }
      if (closed) return;
      if (st) text.textContent = importText(st);
      if (st && st.running) timer = setTimeout(follow, o.every || 1000);
      else timer = setTimeout(close, o.doneFor || 8000);
    };
    timer = setTimeout(follow, 0);
  } else if (o.timeout) timer = setTimeout(close, o.timeout);
  return el;
}

// A number typed into a setting's box, or null when it isn't one (empty, letters, below 0)
export function numberSetting(text) {
  const s = String(text ?? "").trim().replace(",", ".");
  if (!s) return null;
  const n = Number(s);
  return Number.isFinite(n) && n >= 0 ? n : null;
}

// What History being off means, said beside Settings ▸ History's switch: nothing new is kept, what's
// there stays. o.offKeeps: what the app keeps all the same (mosaic: a file changed by another
// program, before it saves over it), in the app's words
export function offText(o = {}) {
  return t("While it's off, nothing new is kept: no checkpoint when you save or edit. What History already has stays, to look at, restore or open as a copy.")
    + (o.offKeeps ? ` ${o.offKeeps}` : "");
}

// The question the first time History is turned off (Settings ▸ History's switch)
export function offWarning(o = {}) {
  return t("{app} will stop keeping checkpoints: with History off, nothing new is kept when you save or edit, so you won't be able to go back to how a document is now. What History already has stays, to look at, restore or open as a copy.", { app: o.appName || t("The app") })
    + (o.offKeeps ? ` ${o.offKeeps}` : "");
}

// History's settings (every knob), for the app's Settings. Returns {el, refresh()}.
//   o.offKeeps  optional: what the app keeps with History off all the same, in a sentence (offText)
export function historySettings(doc = document, o) {
  const el = doc.createElement("div");
  el.className = "labapp-history-settings";
  let last = null;   // (what "settings" said last: whether turning off was explained yet)
  const num = (k, v, w = 4) => `<input type="number" min="0" step="any" data-key="${k}" value="${esc(v)}" style="width:${w}em">`;
  const pick = (k, v, opts) => `<select data-key="${k}">${opts.map(([val, label]) => `<option value="${esc(val)}"${String(val) === String(v) ? " selected" : ""}>${esc(label)}</option>`).join("")}</select>`;

  async function refresh() {
    let got;
    try { got = await o.call("settings", {}); } catch (e) { el.textContent = e.message; return; }
    last = got;
    const r = got.rules, off = !r.enabled;
    el.innerHTML = `<label class="labapp-history-master"><input type="checkbox" data-key="enabled"${r.enabled ? " checked" : ""}> ${esc(t("Keep a history of my documents"))}</label>`
      + `<p class="labapp-history-note">${esc(t("Checkpoints are kept on this computer, outside the documents, so a file you send stays as it is."))}</p>`
      + `<p class="labapp-history-note labapp-history-offnote">${esc(offText(o))}</p>`
      + `<fieldset${off ? " disabled" : ""}>`
      + `<label><input type="checkbox" data-key="on_save"${r.on_save ? " checked" : ""}> A checkpoint each time I save</label>`
      + `<label>A checkpoint while I edit: ${pick("every_minutes", r.every_minutes, [[0, "Never"], [5, "Every 5 minutes"], [10, "Every 10 minutes"], [30, "Every 30 minutes"]])}</label>`
      + `<div class="labapp-history-keep">As they age, keep: every checkpoint for ${num("keep_all_hours", r.keep_all_hours)} hours,`
      + ` then one an hour up to ${num("hourly_days", r.hourly_days)} days old, one a day up to ${num("daily_days", r.daily_days)} days,`
      + ` one a week up to ${num("weekly_days", r.weekly_days)} days, then ${pick("after", r.after, [["monthly", "one a month"], ["delete", "none"]])}.`
      + ` Named checkpoints are kept until you delete them.</div>`
      + `<label><input type="checkbox" data-key="compact"${r.compact ? " checked" : ""}> Keep history compact: about once a day, in the background, store each checkpoint as its changes from a similar one (much less room; done only where this computer can)</label>`
      + `<label><input type="checkbox" data-key="thin_imported"${r.thin_imported ? " checked" : ""}> Thin out versions brought in from before History too</label>`
      + `<label>A document copied outside ${esc(o.appName || "the app")}: ${pick("duplicates", r.duplicates, [["own", "its own history, starting with the original's"], ["share", "shares the original's history"], ["empty", "its own history, starting empty"], ["ask", "ask me"]])}</label>`
      + `<label>Tell me when all history passes ${num("warn_gb", r.warn_gb)} GB (0: never)</label>`
      + (got.backup_available ? `<label><input type="checkbox" data-key="backup"${r.backup ? " checked" : ""}> Back up each document to a private backup on GitHub (each document its own)</label>`
        + `<label>Back up: ${pick("backup_when", r.backup_when, [["named", "after each named checkpoint"], ["daily", "once a day"], ["manual", "only when I ask"]])}</label>` : "")
      + `</fieldset>`
      // (outside the fieldset: the list shows them with History off too)
      + (got.pictures_available ? `<label><input type="checkbox" data-key="pictures"${r.pictures ? " checked" : ""}> Show a picture of each checkpoint</label>`
        + `<p class="labapp-history-note">Its first page, small, beside it in File ▸ History…. The pictures are kept on this computer and go with their checkpoints; turned off, none is drawn and those kept are removed.</p>` : "")
      + `<p class="labapp-history-room labapp-history-note"></p>`
      + `<p><button type="button" data-act="cleanup"${off && !got.exists ? " disabled" : ""}>Clean Up Now</button></p>`;
    for (const c of el.querySelectorAll("[data-key]")) c.onchange = () => change(c);
    el.querySelector("[data-act=cleanup]").onclick = cleanUp;
    if (got.exists) room();
  }

  async function room() {
    try {
      const r = await o.call("room", {});
      const p = el.querySelector(".labapp-history-room");
      if (p) p.innerHTML = `All history takes ${bytes(r.bytes)} on this computer.` + (r.too_big ? ` <b class="labapp-history-warn">More than the ${esc(r.warn_gb)} GB set.</b>` : "");
    } catch { /* (no store yet) */ }
  }

  async function change(c) {
    const k = c.dataset.key;
    let v = c.type === "checkbox" ? c.checked : c.type === "number" ? numberSetting(c.value) : c.value;
    if (k === "every_minutes") v = Number(v);
    if (v === null) return refresh();   // (a box emptied or not a number: nothing changes, never 0 = thin it all)
    const app = o.appName || t("The app");
    if (k === "enabled" && v && o.confirm && !await o.confirm(t("Turn On History"), t("{app} will keep checkpoints of your documents on this computer.", { app }))) { c.checked = false; return; }
    // (turned off the first time: what that means, said once, plainly; told_off remembers it)
    const told = k === "enabled" && !v && !last?.rules?.told_off;
    if (told && o.confirm && !await o.confirm(t("Turn Off History?"), offWarning(o), t("Turn Off"))) { c.checked = true; return; }
    try { await o.call("set_settings", { changes: told ? { [k]: v, told_off: true } : { [k]: v } }); } catch (e) { if (o.message) await o.message("History", e.message); }
    refresh();
  }

  async function cleanUp() {
    if (o.confirm && !await o.confirm("Clean Up History", "Thin out every document's checkpoints by the rules above now, and free the room nothing uses any more? Named checkpoints stay.")) return;
    try {
      const got = await o.call("clean_up", {});
      if (o.message) await o.message("History", `Freed ${bytes(got.freed)}. All history now takes ${bytes(got.bytes)}.`);
    } catch (e) { if (o.message) await o.message("History", e.message); }
    refresh();
  }

  refresh();
  return { el, refresh };
}

// Settings ▸ History's GitHub sign-in (labapp/historybackup.py Backups.handle, through the app's API):
// one line saying where backups go, or why they can't yet, with its buttons. The app gives:
//   call(action, payload)  its API's history_backup(action, payload) → Backups.handle (Python):
//                          "status", "check", "sign_in", "sign_in_cancel", "sign_out"
//   openUrl(url)           open a web address in the browser (GitHub's code page, the install page)
//   confirm(title, text, button)  a yes/no question → Promise<boolean>
//   message(title, text)   tell the person something → Promise
//   changed(st)            optional: signed in or out (the app refreshes historySettings, its menus)
//   showNotSetUp           optional: say so when this copy has no GitHub app (default: nothing shown)
//   noBrowser              optional: never open the browser (the self-test, which stands in for GitHub)
// Returns {el, refresh(check)}. The words come from Python (githubaccount.status: "text"); none are git's.

// The line for an account's state: {text, acts: [[act, label, title]], code} (acts in the order shown).
// The GitHub app's install page (st.install_url: there whenever this copy can sign in and knows the
// app's name on GitHub) is offered in every state but while a code waits; with none, nothing is.
export function accountRow(st, o = {}) {
  if (!st) return { text: "", acts: [] };
  const s = st.state, acts = [];
  const app = st.github_app || "the GitHub app";
  if (s === "not_set_up") return { text: o.showNotSetUp ? st.text : "", acts };
  if (s === "waiting") {
    acts.push(["open", "Open GitHub", "Open GitHub's page to type the code"], ["cancel", "Cancel", "Stop signing in"]);
    return { text: st.text, acts, code: st.signin && st.signin.user_code };
  }
  if (s === "signed_out") {
    acts.push(["signin", "Sign In to GitHub…", "Sign in with a code typed on GitHub, once on this computer"]);
    if (st.install_url) acts.push(["install", "Install on GitHub…", `Open GitHub's page to install ${app} on your GitHub account (once for each account, before backing up)`]);
    return { text: st.text, acts };
  }
  if ((s === "not_installed" || s === "missing_permission") && st.install_url) {
    acts.push(["install", s === "not_installed" ? "Install on GitHub…" : "Review on GitHub…", "Open GitHub's page for the app on your account"]);
  } else if (st.install_url) {
    acts.push(["install", "Manage on GitHub…", `Open GitHub's page for ${app}: install it on another account, or change what it may reach`]);
  }
  if (s !== "signed_in") acts.push(["check", "Check Again", "Ask GitHub again whether backing up can go ahead"]);
  acts.push(["signout", "Sign Out of GitHub", "Forget the GitHub sign-in on this computer (the backups there stay)"]);
  return { text: st.text, acts };
}

export function historyAccount(doc = document, o) {
  const el = doc.createElement("div");
  el.className = "labapp-history-account";
  let timer = null, was = null, st = null;

  const draw = () => {
    const row = accountRow(st, o);
    if (!row.text) { el.innerHTML = ""; return; }
    const text = row.code ? esc(row.text).replace(esc(row.code), `<b class="labapp-history-code">${esc(row.code)}</b>`) : esc(row.text);
    el.innerHTML = `<p class="labapp-history-note">${text}`
      + row.acts.map(([act, label, tip]) => ` <button type="button" data-act="${act}" title="${esc(tip)}">${esc(label)}</button>`).join("")
      + `</p>`;
    for (const b of el.querySelectorAll("[data-act]")) b.onclick = () => act(b.dataset.act);
  };

  async function ask(action, payload = {}) {
    try { st = await o.call(action, payload); } catch (e) {
      if (o.message) await o.message("Back Up to GitHub", e?.message || String(e));
      try { st = await o.call("status", {}); } catch { /* (left as it was) */ }
    }
    draw();
    clearTimeout(timer);
    if (st && st.state === "waiting") timer = setTimeout(() => { if (el.isConnected !== false) ask("status"); }, 1000);
    const signed = !!(st && st.signed_in), before = was;
    was = st && st.state === "waiting" ? "waiting" : signed;
    if (before !== null && (before === "waiting" ? signed : before !== signed) && o.changed) o.changed(st);
    if (before === "waiting" && signed) await ask("check");   // (just signed in: is the app installed, allowed?)
  }

  const browse = (url) => { if (url && !o.noBrowser && o.openUrl) o.openUrl(url); };
  async function act(what) {
    if (what === "signin") { await ask("sign_in"); browse(st && st.signin && st.signin.uri); }
    else if (what === "open") browse(st && st.signin && st.signin.uri);
    else if (what === "cancel") await ask("sign_in_cancel");
    else if (what === "install") browse(st && st.install_url);
    else if (what === "check") await ask("check", { force: true });
    else if (what === "signout") {
      if (o.confirm && !(await o.confirm("Sign Out of GitHub", `${st?.app || "The app"} stops backing up to GitHub on this computer. The private backups already there stay on GitHub.`, "Sign Out"))) return;
      await ask("sign_out");
    }
  }

  // refresh(true): ask GitHub too (when Settings opens); else only what's known here
  const refresh = (check = false) => ask(check ? "check" : "status", check ? { force: false } : {});
  refresh(true);
  return { el, refresh };
}
