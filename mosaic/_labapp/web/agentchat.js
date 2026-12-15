// The AI agents tab's panel: a chat with the agent program on this computer (Claude Code, Codex,
// Gemini CLI or a custom command), run by the app in the background. Shared by prose, mosaic and
// archive (labapp/web, served to each page as labapp/agentchat.js and agentchat.css; Python:
// labapp/agentchat.py and labapp/agents/cli). Imports only labapp's i18n.js (served beside it), so it
// works imported straight from the page (mosaic) and bundled by esbuild (prose, archive).
//
// Optional, on by default (8 Dec 2026): the app mounts it only while its setting "agents" is on
// (Settings ▸ AI agents) and unmounts it (destroy()) when it goes off. Nothing here runs until made.
//
//   const chat = mountAgentChat(container, {
//     call: (action, payload) => rpc("agentchat", action, payload),   // → a Promise of the answer
//     context: () => ({ app: "prose", path, folder, selection }),     // what the person has open now
//                      (optional selectionHeading: the app's own words for the selection, e.g.
//                      "The selected objects"; "The selected text there" when not given)
//     blocked: () => "words" | "",                                    // optional: why no message can go now
//                      (e.g. "Save the figure first…"): shown above the box, Send off until it gives ""
//     confirm: (title, text) => Promise<boolean>,                     // optional (the app's own dialog)
//     openUrl: (url) => …,                                            // optional (install pages)
//     openSettings: () => …,                                          // optional (Settings ▸ AI agents)
//     controller,                                                     // optional: createAgentChat(...) shared
//                      with the app's ribbon (the panel then never ends it: the app does)
//     controls: "full" | "summary",                                   // optional: "summary" when the ribbon
//                      has the picker, slider and New conversation; showControls() its "Change…" button
//   });
//   chat.refresh()   look for the agents again;   chat.focus()   the message box;   chat.destroy()
//   chat.update()    the open document changed (saved somewhere, another opened): "In <folder>" follows,
//                    and blocked() is asked again
//
// An app's ribbon tab (8 Dec 2026): createAgentChat(opts) is the one source of truth (settings,
// conversation, running or not), agentPicker(ctl), modelPicker(ctl), effortPicker(ctl) and
// levelControl(ctl, {variant: "ribbon"}) the controls drawn from it, ctl.newConversation() and ctl.stop() its buttons' actions,
// ctl.subscribe(fn) to keep their enabled state; the panel then mounted with {controller, controls:
// "summary"}. Every control drawn from one controller shows every change at once.
//
// The words are plain ones: what the agent may do, not the programs' own names for their modes.

import { N_, t } from "./i18n.js";

export const POLL_MS = 250;

// The panel's model of a conversation, from the events Python sends ------------------------------------------

export function newModel() {
  return { items: [], byActivity: {}, asks: {}, open: null, seq: 0 };
}

// One event into the model: the items added or changed, for the page to draw
export function applyEvent(m, ev) {
  const changed = [];
  const add = (it) => { m.items.push(it); changed.push(it); return it; };
  if (ev.seq) m.seq = Math.max(m.seq, ev.seq);
  switch (ev.kind) {
    case "start":
      m.open = null;
      add({ type: "start", agentName: ev.agentName || "", cwd: ev.cwd || "", modelName: ev.modelName || "", effortName: ev.effortName || "" });
      break;
    case "user":
      m.open = null;
      add({ type: "user", text: ev.text || "" });
      break;
    case "text":
      if (!m.open) m.open = add({ type: "agent", text: "" });
      m.open.text += ev.text || "";
      changed.push(m.open);
      break;
    case "activity": {
      const had = m.byActivity[ev.id];
      if (had) {
        if (ev.state) had.state = ev.state;
        if (ev.words) had.words = ev.words;
        if (ev.detail) had.detail = had.detail && ev.state === "failed" && !ev.words ? `${had.detail}\n${ev.detail}` : ev.detail;
        changed.push(had);
      } else {
        m.open = null;
        m.byActivity[ev.id || `a${ev.seq}`] = add({ type: "activity", id: ev.id, words: ev.words || t("Working"), detail: ev.detail || "", state: ev.state || "running" });
      }
      break;
    }
    case "ask":
      m.open = null;
      m.asks[ev.id] = add({ type: "ask", id: ev.id, words: ev.words || "", detail: ev.detail || "", answer: null });
      break;
    case "answer": {
      const a = m.asks[ev.id];
      if (a) { a.answer = ev.words || (ev.allow ? t("Allowed") : t("Denied")); delete m.asks[ev.id]; changed.push(a); }
      break;
    }
    case "note":
      m.open = null;
      add({ type: "note", text: ev.words || "" });
      break;
    case "error":
      m.open = null;
      add({ type: "error", text: ev.words || "" });
      break;
    case "done":
      m.open = null;
      for (const id of Object.keys(m.asks)) { m.asks[id].answer = t("Not answered"); changed.push(m.asks[id]); delete m.asks[id]; }
      for (const it of Object.values(m.byActivity)) if (it.state === "running") { it.state = ev.outcome === "done" ? "done" : "stopped"; changed.push(it); }
      break;
    default:
      break;
  }
  return changed;
}

// The agents the picker offers: those found, and the custom command once it is set
export function pickable(agents = []) {
  return agents.filter((a) => a.found);
}

// Agents not found, with where to get them (the empty state and Settings)
export function missing(agents = []) {
  return agents.filter((a) => !a.found && a.id !== "custom");
}

export function levelIndex(levels = [], id) {
  const i = levels.findIndex((l) => l.id === id);
  return i < 0 ? 1 : i;
}

// A stop the agent can't honour (the level carries "unavailable": why) is skipped: moving onto it
// goes on to the next stop that way (from "Ask me first" straight to "Work on its own" and back);
// with none that way, the nearest the other way. `from` is the stop it came from
export function skipUnavailable(levels = [], to, from = to) {
  const ok = (i) => i >= 0 && i < levels.length && !levels[i].unavailable;
  if (ok(to)) return to;
  const dir = to >= from ? 1 : -1;
  for (let i = to + dir; i >= 0 && i < levels.length; i += dir) if (ok(i)) return i;
  for (let i = to - dir; i >= 0 && i < levels.length; i -= dir) if (ok(i)) return i;
  return from;
}

// The model and effort chosen, in a few words: "Opus · High effort"; for Default what it means now
// when Python could tell ("Default (Fable) · Default effort (Extra high)"), else nothing
export function choiceWords(choice) {
  if (!choice) return "";
  const model = choice.modelName || choice.model || (choice.defaultModel ? t("Default ({name})", { name: choice.defaultModel }) : "");
  const effort = choice.effortName ? t("{effort} effort", { effort: choice.effortName })
    : choice.defaultEffort ? t("Default effort ({name})", { name: choice.defaultEffort }) : "";
  return [model, effort].filter(Boolean).join(" · ");
}

// The conversation's first line: "Claude Code · Opus · High effort · working in …/Paper"
export function startWords(it) {
  const where = t("{agent} · working in {folder}", { agent: it.agentName, folder: shortFolder(it.cwd) });
  const cw = choiceWords(it);
  return cw ? t("{agent} · {choice} · working in {folder}", { agent: it.agentName, choice: cw, folder: shortFolder(it.cwd) }) : where;
}

// A model name typed under "Other…": what Python will pass on (labapp/agents/cli/models.py
// check_model, which has the last word): "" when it may go, else why not
export const MODEL_NAME = /^[A-Za-z0-9][A-Za-z0-9._:/@[\]+-]*$/;
export function modelNameProblem(name) {
  const s = String(name ?? "");
  if (!s) return t("Type a model name.");
  if (s !== s.trim() || /\s/.test(s)) return t("A model name can't have spaces in it.");
  if (s.startsWith("-")) return t("A model name can't start with “-”.");
  if (s.length > 128 || !MODEL_NAME.test(s)) return t("That isn't a model name the app can pass on: use letters, digits and . _ - : / @ [ ] + only.");
  return "";
}

// What the state line under the messages says
export function statusWords(state, agentName = t("The agent")) {
  if (state === "running") return t("{name} is working…", { name: agentName });
  if (state === "asking") return t("{name} is waiting for your answer", { name: agentName });
  if (state === "stopping") return t("Stopping…");
  return "";
}

const STATE_MARK = { running: "…", done: "✓", failed: "✕", stopped: "–" };

// A folder as the person reads it: the last two parts
export function shortFolder(p = "") {
  const parts = String(p).split(/[\\/]+/).filter(Boolean);
  return parts.length > 2 ? `…/${parts.slice(-2).join("/")}` : String(p);
}

// The parts' maker -------------------------------------------------------------------------------------------

function h(doc, tag, props = {}, ...kids) {
  const e = doc.createElement(tag);
  for (const [k, v] of Object.entries(props)) {
    if (v === undefined || v === null || v === false) continue;
    if (k === "class") e.className = v;
    else if (k === "text") e.textContent = v;
    else if (k.startsWith("on")) e.addEventListener(k.slice(2), v);
    else if (k === "hidden") e.hidden = true;
    else e.setAttribute(k, v === true ? "" : String(v));
  }
  for (const c of kids) if (c != null) e.appendChild(typeof c === "string" ? doc.createTextNode(c) : c);
  return e;
}

// A button with its callout's words (tips.js reads data-tip-name and data-tip-desc)
function button(doc, label, desc, onclick, cls = "") {
  return h(doc, "button", { type: "button", class: cls, "data-tip-name": label, "data-tip-desc": desc, "aria-label": label, onclick }, label);
}

const docOf = (opts = {}) => opts.doc || (typeof document !== "undefined" ? document : null);

// The controller: one conversation and its settings, the one source of truth -------------------------------------
//
// The panel draws from it, and an app that puts the controls on its ribbon (the agent picker, the
// slider, New conversation, Stop) draws them from the same one, so a change in either place shows
// in both at once. createAgentChat(opts) takes mountAgentChat's options (call, context, blocked,
// confirm; setTimeout and clearTimeout for tests) and gives:
//
//   ctl.start()             the first look (state, without waiting for the agents to be found: while
//                           Python looks, the answer says detecting and the controller asks again)
//   ctl.snapshot()          {ready, detecting, settings, state, running, busy, blocked, conversation, error,
//                            agent, agentName, found, level, levelName, levelDesc, choice, canStop, canNew}
//                           (choice: the chosen agent's model and effort menus, Python's models.describe())
//   ctl.subscribe(fn)       fn(what, detail) on each change; what: "settings" (agents, level), "state"
//                           (running, busy, blocked), "items" (detail: the conversation's items changed),
//                           "reset" (a new conversation; detail {focus}), "context" (detail: what is open),
//                           "error" (detail: the words). Returns the unsubscribe function
//   ctl.setAgent(id)  ctl.setLevel(index or id)  ctl.setChoice({model, effort})  ctl.newConversation({focus})
//   ctl.stop()  ctl.send(text)
//   ctl.answer(item, allow)  ctl.refresh()  ctl.reload()  ctl.shown()  ctl.update()  ctl.destroy()
//
// Off (the app's switch): never made. destroy() stops its polling; Python stops the agent itself.

export const LOOK_MS = 400;   // (while Python is still looking for the agent programs: how often to ask again)
export const SHOWN_MS = 1000; // (a part shown again within this of the last look: no new look)

// ctl.shown() each time el comes into view (an IntersectionObserver; nothing where there's none).
// Returns the function that stops watching
export function watchShown(ctl, el, doc) {
  const win = (doc && doc.defaultView) || (typeof window !== "undefined" ? window : null);
  const IO = win && win.IntersectionObserver;
  if (!IO || !el) return () => {};
  let was = null;
  const io = new IO((entries) => {
    const now = entries.some((e) => e.isIntersecting);
    if (now && was === false) ctl.shown();
    was = now;
  });
  io.observe(el);
  return () => io.disconnect();
}
const RUNNING = ["running", "asking", "stopping"];

export function createAgentChat(opts = {}) {
  const call = opts.call;
  const context = opts.context || (() => ({}));
  const blockedBy = opts.blocked || (() => "");
  const doc = docOf(opts);
  const win = (doc && doc.defaultView) || (typeof window !== "undefined" ? window : null);
  const setT = opts.setTimeout || ((f, ms) => setTimeout(f, ms));
  const clearT = opts.clearTimeout || ((t) => clearTimeout(t));
  const confirmBox = opts.confirm || ((title, text) => Promise.resolve(win && win.confirm ? win.confirm(`${title}\n\n${text}`) : false));
  let st = null, conv = opts.conversation || null, model = newModel(), state = "idle", timer = null, lookTimer = null;
  let gone = false, busy = false, blocked = "", error = "", started = null;
  const subs = new Set();
  const emit = (what, detail) => {
    for (const f of [...subs]) {
      try { f(what, detail); } catch (e) { if (typeof console !== "undefined") console.error(e); }
    }
  };
  const running = () => RUNNING.includes(state);
  const fail = (words) => { error = String(words || ""); emit("error", error); };

  function safeContext() {
    try { return context() || {}; } catch { return {}; }
  }

  // Why no message can go now, from the app (blocked option)
  function readBlocked() {
    let words = "";
    try { words = String(blockedBy() || ""); } catch { words = ""; }
    blocked = words;
    return words;
  }

  function snapshot() {
    const found = st ? pickable(st.agents) : [];
    const lv = st && st.levels ? st.levels[levelIndex(st.levels, st.level)] || null : null;
    const agent = st ? st.agent || "" : "";
    return {
      ready: !!st, detecting: !!(st && st.detecting), settings: st, state, running: running(), busy, blocked, conversation: conv, error,
      agent, agentName: (found.find((a) => a.id === agent) || {}).name || "", found,
      level: st ? st.level : "", levelName: lv ? lv.name : "", levelDesc: lv ? lv.desc : "",
      choice: st && st.choice && agent ? st.choice : null,
      canStop: running(), canNew: !!conv || model.items.length > 0,
    };
  }

  function take(p) {
    if (!p || gone) return;
    if (p.error) { fail(p.error); if (p.gone) { conv = null; emit("state"); } return; }
    if (p.conversation) conv = p.conversation;
    const changed = [];
    for (const ev of p.events || []) changed.push(...applyEvent(model, ev));
    if (p.state) state = p.state;
    error = "";
    if ((p.events || []).length) emit("items", changed);
    emit("state");
    if (p.more || running()) schedule(p.more ? 0 : POLL_MS);
  }

  function schedule(ms) {
    if (timer || gone) return;
    timer = setT(async () => {
      timer = null;
      if (!conv || gone) return;
      try { take(await call("progress", { conversation: conv, after: model.seq })); } catch (e) { fail(String(e && e.message || e)); schedule(POLL_MS * 4); }
    }, ms);
  }

  // (the folder the agent would work in, for what "Default" means there: Python reads that folder's
  // agent settings; only the folder and path, never the selection)
  function where() {
    const c = safeContext();
    return { folder: c.folder || "", path: c.path || "" };
  }

  let lastLoad = 0;
  async function load(action = "state", payload = {}) {
    lastLoad = Date.now();
    try {
      const got = await call(action, { ...payload, context: where() });
      if (gone) return;
      if (got && got.on === false) { fail(got.error || t("AI agents are off.")); return; }
      if (got && got.error) { fail(got.error); return; }
      st = got;
      error = "";
      emit("settings");
      emit("state");
      // (Python still looking for the programs: ask again shortly, never waiting on it)
      if (st && st.detecting && !lookTimer) {
        lookTimer = setT(() => { lookTimer = null; if (!gone) load("state", { wait: false }); }, LOOK_MS);
      }
    } catch (e) { fail(String(e && e.message || e)); }
  }

  const ctl = {
    snapshot,
    model: () => model,
    context: safeContext,
    blockedWords: () => blocked,
    subscribe(fn) { subs.add(fn); return () => subs.delete(fn); },

    // The first look (once): the settings, then the conversation's events if one is given
    start() {
      if (!started) started = load("state", { wait: false }).then(() => { if (conv) schedule(0); });
      return started;
    },

    async refresh() { await load("detect", { refresh: true }); },

    // The settings changed elsewhere (the app's Settings ▸ AI agents: a path, the custom command):
    // read again, without looking for the programs again
    async reload() { await load("state", { wait: false }); },

    // A part drawn from it came into view (the tab or pane shown: watchShown): read again, so what
    // "Default" means is what the agent's settings say now. Never on a timer; at most once a second
    shown() {
      if (!st || gone || Date.now() - lastLoad < SHOWN_MS) return null;
      return load("state", { wait: false });
    },

    async setAgent(id) {
      if (!st || running() || id === st.agent) return;
      await load("settings", { agent: id });
    },

    // A level by its place on the slider (or its id). One the agent can't honour is never asked for;
    // the top one asks the person first (once: Python keeps the yes)
    async setLevel(to) {
      if (!st) return;
      const i = typeof to === "number" ? to : levelIndex(st.levels, to);
      const lv = st.levels[i];
      if (!lv || lv.unavailable || lv.id === st.level) { emit("settings"); return; }
      let got = await call("settings", { level: lv.id });
      if (got && got.needsConfirm) {
        const yes = await confirmBox(t("Let the agent work on its own?"), got.words);
        got = yes ? await call("settings", { level: lv.id, confirm: true }) : null;
      }
      if (gone) return;
      if (got && !got.error && got.on !== false) st = got;
      emit("settings");
    },

    // The chosen agent's model or effort ("" each: the agent's own). Remembered per agent by Python;
    // with a conversation under way, what the change means for it is said in the conversation (the
    // same conversation from the next message, or a new one: labapp/agents/cli/models.py MIDWAY).
    // Refused (a name that can't be passed on): the error, and the menus as they were
    async setChoice(change = {}) {
      if (!st || !st.agent) return null;
      const got = await call("settings", { choice: { agent: st.agent, ...change } }).catch((e) => ({ error: String(e && e.message || e) }));
      if (gone) return got;
      if (got && !got.error && got.on !== false) {
        st = got;
        error = "";
        if (got.changed && got.changed.words && (conv || model.items.length)) {
          const it = { type: "note", text: got.changed.words };
          model.items.push(it);
          emit("items", [it]);
        }
      } else if (got) fail(got.error || t("AI agents are off."));
      emit("settings");
      return got;
    },

    async send(text) {
      text = String(text || "").trim();
      readBlocked();
      if (!text || busy || blocked || running()) { emit("state"); return null; }
      busy = true;
      emit("state");
      const ctx = safeContext();
      emit("context", ctx);
      let got = null;
      try {
        got = await call("send", { conversation: conv, text, context: ctx, after: model.seq });
        // (a new conversation (another agent, folder or model): its events are numbered from 1)
        if (got && got.conversation && got.conversation !== conv) { conv = got.conversation; model.seq = 0; }
        take(got);
      } catch (e) { fail(String(e && e.message || e)); }
      busy = false;
      emit("state");
      return got;
    },

    async stop() {
      if (!conv || !running()) return;
      try { take(await call("stop", { conversation: conv, after: model.seq })); } catch (e) { fail(String(e && e.message || e)); }
    },

    async answer(it, allow) {
      if (!conv || it.answer) return;
      it.answer = allow ? t("Allowed") : t("Denied");
      emit("items", [it]);
      try { take(await call("answer", { conversation: conv, ask: it.id, allow, after: model.seq })); } catch (e) { fail(String(e && e.message || e)); }
    },

    // Start afresh: the agent forgets this conversation (a turn at work is stopped by Python)
    async newConversation({ focus = false } = {}) {
      if (conv) { try { await call("new", { conversation: conv }); } catch { /* (gone already) */ } }
      if (gone) return;
      conv = null;
      model = newModel();
      state = "idle";
      error = "";
      emit("reset", { focus });
      emit("state");
    },

    // The open document changed (saved somewhere, another opened): blocked() asked again, the
    // folder line follows
    update() {
      if (gone) return;
      readBlocked();
      emit("context", safeContext());
      emit("state");
    },

    destroy() {
      gone = true;
      if (timer) clearT(timer);
      if (lookTimer) clearT(lookTimer);
      timer = lookTimer = null;
      emit("destroyed");
      subs.clear();
    },
  };
  readBlocked();
  return ctl;
}

// The agent picker: the agents found (and the custom command once set and found), the chosen one
// selected; off while the agent works. For the panel's head or an app's ribbon:
//   const p = agentPicker(ctl, { doc });   p.el (a <select>), p.destroy()
export function agentPicker(ctl, opts = {}) {
  const doc = docOf(opts);
  const sel = h(doc, "select", { class: `agentchat-picker${opts.class ? ` ${opts.class}` : ""}`, "aria-label": t("Agent"),
    "data-tip-name": t("Agent"), "data-tip-desc": t("Which agent program on this computer you talk to"), title: t("Which agent program on this computer you talk to") });
  let key = "";
  function draw() {
    const s = ctl.snapshot();
    const st = s.settings;
    // (while Python looks, and when none is found: one line saying so, nothing to choose)
    const options = !st ? [["", "…", true]] : s.detecting && !s.found.length ? [["", t("Looking for agents…"), true]]
      : !s.found.length ? [["", t("No agent found"), true]] : s.found.map((a) => [a.id, a.name, false]);
    const k = JSON.stringify(options);
    if (k !== key) {
      key = k;
      sel.replaceChildren(...options.map(([v, label, off]) => h(doc, "option", { value: v, disabled: off || undefined }, label)));
    }
    sel.value = s.found.length ? s.agent : "";
    sel.disabled = !s.found.length || s.running;
  }
  sel.addEventListener("change", () => ctl.setAgent(sel.value));
  const off = ctl.subscribe((what) => { if (what === "settings" || what === "state") draw(); });
  draw();
  return { el: sel, select: sel, draw, destroy() { off(); sel.remove(); } };
}

// The model and effort menus for the chosen agent: "Default" (the agent's own setting, nothing
// passed) first, then its known models (labapp/agents/cli/models.py, the one list), names typed
// before, and "Other…", which opens a box to type any model name in (Return to use it, Esc to go
// back); effort only where the agent has such a setting (hidden otherwise, never greyed). The
// closed menu says "Default model" / "Default effort"; open, "Default (the agent's own setting)". When
// Python can tell what Default means now (defaults.py: the agent's own settings, read when the part
// comes into view), it says so, open and closed: "Default (Fable)", "Default (Extra high)", with that
// model's description (Fable's: paid usage credits) on the Default entry too.
// Off while the agent works or none is found. For the panel's head or an app's ribbon:
//   const m = modelPicker(ctl, { doc, class });   m.el (a <span>: the menu and the box), m.select, m.input
//   const e = effortPicker(ctl, { doc, class });  e.el (a <select>, hidden where there's no effort)
export const OTHER = "\u0000other";
const LONG_DEFAULT = N_("Default (the agent's own setting)");

// (label(): "Default (Fable)" when known, else "")
function defaultLabels(sel, short, label = () => "") {
  const show = (long) => { const o = sel.childNodes[0]; if (o && o.getAttribute("value") === "") o.textContent = label() || (long ? t(LONG_DEFAULT) : t(short)); };
  for (const t of ["mousedown", "focus", "keydown"]) sel.addEventListener(t, () => show(true));
  for (const t of ["blur", "change"]) sel.addEventListener(t, () => show(false));
  return show;
}

function midwayWords(c, name) {
  if (!c) return "";
  return c.midway === "next" ? t("A change applies from your next message, in the same conversation.")
    : t("A change starts a new conversation with {name}.", { name: name || t("the agent") });
}

export function modelPicker(ctl, opts = {}) {
  const doc = docOf(opts);
  const sel = h(doc, "select", { class: `agentchat-model${opts.class ? ` ${opts.class}` : ""}`, "aria-label": t("Model"), "data-tip-name": t("Model") });
  const input = h(doc, "input", { type: "text", class: `agentchat-model-other${opts.class ? ` ${opts.inputClass || opts.class}` : ""}`, hidden: true,
    "aria-label": t("Model name"), placeholder: t("Model name"), spellcheck: "false", autocomplete: "off", autocapitalize: "off", autocorrect: "off",
    "data-tip-name": t("Model name"), "data-tip-desc": t("Type the model's name as the agent knows it, then press Return (Esc: back to the menu)") });
  const el = h(doc, "span", { class: "agentchat-model-pick" }, sel, input);
  const label = () => { const c = ctl.snapshot().choice; return c && c.defaultModel ? t("Default ({name})", { name: c.defaultModel }) : ""; };
  const shortLabel = defaultLabels(sel, N_("Default model"), label);
  let key = "", typing = false;
  function draw() {
    const s = ctl.snapshot();
    const c = s.choice;
    const options = !c ? [["", s.detecting ? "…" : t("Default model"), false]]
      : [["", label() || t("Default model"), false], ...c.models.map((m) => [m.id, m.name, false]), ...c.typed.map((x) => [x, x, false]), [OTHER, t("Other…"), false]];
    const k = JSON.stringify([s.agent, options, c ? c.defaultModelDesc || "" : ""]);
    if (k !== key) {
      key = k;
      sel.replaceChildren(...options.map(([v, label]) => h(doc, "option", { value: v }, label)));
      if (c) for (const o of sel.childNodes) {
        const m = c.models.find((x) => x.id === o.getAttribute("value"));
        if (m) o.setAttribute("title", m.desc);
        else if (o.getAttribute("value") === "" && c.defaultModelDesc) o.setAttribute("title", c.defaultModelDesc);
      }
    }
    sel.value = c ? c.model : "";
    const desc = c ? `${t("Which model {name} uses. Default: its own setting.", { name: s.agentName || t("the agent") })} ${midwayWords(c, s.agentName)}`
      : t("Which model the agent uses");
    const cur = c && c.models.find((m) => m.id === c.model);
    const def = c && !c.model && c.defaultModel && c.defaultModelDesc ? `${label()}: ${c.defaultModelDesc}` : "";
    sel.setAttribute("data-tip-desc", cur ? `${desc} ${cur.name}: ${cur.desc}` : def ? `${desc} ${def}` : desc);
    sel.setAttribute("title", sel.getAttribute("data-tip-desc"));
    sel.disabled = !c || s.running;
    sel.hidden = typing;
    input.hidden = !typing;
  }
  function closeBox(focus = true) {
    typing = false;
    input.value = "";
    if (input.setCustomValidity) input.setCustomValidity("");
    input.removeAttribute("aria-invalid");
    draw();
    if (focus && sel.focus) sel.focus();
  }
  async function useTyped() {
    const name = input.value;
    const why = modelNameProblem(name);
    if (why) {
      input.setAttribute("aria-invalid", "true");
      if (input.setCustomValidity) { input.setCustomValidity(why); if (input.reportValidity) input.reportValidity(); }
      input.setAttribute("title", why);
      return;
    }
    const got = await ctl.setChoice({ model: name });
    if (got && got.error) {
      input.setAttribute("aria-invalid", "true");
      if (input.setCustomValidity) { input.setCustomValidity(got.error); if (input.reportValidity) input.reportValidity(); }
      input.setAttribute("title", got.error);
      return;
    }
    closeBox();
  }
  sel.addEventListener("change", () => {
    if (sel.value === OTHER) {
      typing = true;
      draw();
      input.value = "";
      if (input.focus) input.focus();
      return;
    }
    ctl.setChoice({ model: sel.value });
  });
  input.addEventListener("keydown", (e) => {
    if (e.key === "Enter" && !e.isComposing) { e.preventDefault(); useTyped(); }
    else if (e.key === "Escape") { e.preventDefault(); if (e.stopPropagation) e.stopPropagation(); closeBox(); }
  });
  input.addEventListener("input", () => {
    if (input.setCustomValidity) input.setCustomValidity("");
    input.removeAttribute("aria-invalid");
    input.removeAttribute("title");
  });
  // (clicked away with nothing typed: back to the menu)
  input.addEventListener("blur", () => { if (typing && !input.value.trim()) closeBox(false); });
  const off = ctl.subscribe((what) => { if (what === "settings" || what === "state") draw(); });
  draw();
  shortLabel(false);
  const unwatch = watchShown(ctl, el, doc);
  return { el, select: sel, input, draw, destroy() { off(); unwatch(); el.remove(); } };
}

export function effortPicker(ctl, opts = {}) {
  const doc = docOf(opts);
  const sel = h(doc, "select", { class: `agentchat-effort${opts.class ? ` ${opts.class}` : ""}`, "aria-label": t("Effort"), "data-tip-name": t("Effort") });
  const label = () => { const c = ctl.snapshot().choice; return c && c.defaultEffort ? t("Default ({name})", { name: c.defaultEffort }) : ""; };
  const shortLabel = defaultLabels(sel, N_("Default effort"), label);
  let key = "";
  function draw() {
    const s = ctl.snapshot();
    const c = s.choice;
    const has = !!(c && c.efforts && c.efforts.length);
    const k = JSON.stringify([s.agent, has ? c.efforts : [], label()]);
    if (k !== key) {
      key = k;
      sel.replaceChildren(h(doc, "option", { value: "" }, label() || t("Default effort")),
        ...(has ? c.efforts : []).map((e) => h(doc, "option", { value: e.id, title: e.desc }, e.name)));
    }
    sel.value = has ? c.effort : "";
    sel.hidden = !has;
    const cur = has && c.efforts.find((e) => e.id === c.effort);
    const desc = `${t("How much {name} thinks before it answers: more is slower and uses more of your plan. Default: its own setting.", { name: s.agentName || t("the agent") })} ${midwayWords(c, s.agentName)}`;
    sel.setAttribute("data-tip-desc", cur ? `${desc} ${cur.name}: ${cur.desc}` : desc);
    sel.setAttribute("title", sel.getAttribute("data-tip-desc"));
    sel.disabled = !has || s.running;
  }
  sel.addEventListener("change", () => ctl.setChoice({ effort: sel.value }));
  const off = ctl.subscribe((what) => { if (what === "settings" || what === "state") draw(); });
  draw();
  shortLabel(false);
  const unwatch = watchShown(ctl, sel, doc);
  return { el: sel, select: sel, draw, destroy() { off(); unwatch(); sel.remove(); } };
}

let mounted = 0;   // (each slider's own ids)

// The level slider: four stops in plain words, a round knob on a pill-shaped bar, a stop the agent
// can't honour greyed (struck through, a hollow ring) and skipped both ways, the top one asked once.
// variant "panel": its name and what it means above and under it, the note for this agent and the
// "moved down" words (the panel's level box); "ribbon": narrower, its name over it, what it means
// and why a stop is greyed in its callout (tips.js) and tooltip, the stops' short names under it.
//   const s = levelControl(ctl, { doc, variant });   s.el, s.slider, s.destroy()
export function levelControl(ctl, opts = {}) {
  const doc = docOf(opts);
  const ribbon = opts.variant === "ribbon";
  const slider = h(doc, "input", { type: "range", min: "0", max: "3", step: "1", value: "1", class: "agentchat-slider", "aria-label": t("What the agent may do") });
  const levelName = h(doc, "span", { class: "agentchat-level-name" });
  const ticks = h(doc, "div", { class: "agentchat-ticks", "aria-hidden": "true" });
  // (the stops this agent can't honour, and why: read with the slider, shown over the greyed stop on hover or focus)
  const offId = `agentchat-off-${++mounted}`;
  const offWords = h(doc, "div", { class: "agentchat-level-off", id: offId });
  const levelDesc = ribbon ? null : h(doc, "div", { class: "agentchat-level-desc" });
  const note = ribbon ? null : h(doc, "div", { class: "agentchat-level-note", role: "note", hidden: true });
  // (the level moved down when the agent chosen can't honour it: said once, until the level changes again)
  const dropped = ribbon ? null : h(doc, "div", { class: "agentchat-level-dropped", role: "status", hidden: true });
  const el = h(doc, "div", { class: `agentchat-level${ribbon ? " agentchat-level-ribbon" : ""}`, role: ribbon ? "group" : undefined, "aria-label": ribbon ? t("What the agent may do") : undefined },
    h(doc, "div", { class: "agentchat-level-top" }, h(doc, "span", { class: "agentchat-level-label" }, `${t("It may:")} `), levelName),
    slider, ticks, offWords, levelDesc, note, dropped);
  let shown = 1;

  // How far along the slider is, for agentchat.css to fill the bar up to the knob (0 to 1)
  function showFill() {
    const top = Number(slider.max) || 1;
    if (slider.style && slider.style.setProperty) slider.style.setProperty("--agentchat-fill", String(Math.min(1, Math.max(0, Number(slider.value) / top))));
  }

  // (the ribbon's slider: what the level means, and why a stop is greyed, in its callout and tooltip)
  function tipFor(lv, off) {
    if (!ribbon) return;
    const desc = [lv ? `${lv.name}: ${lv.desc}` : "", ...off].filter(Boolean).join(" ");
    slider.setAttribute("data-tip-name", t("What the agent may do"));
    slider.setAttribute("data-tip-desc", desc);
    slider.setAttribute("title", desc);
  }

  function preview(lv) {
    if (!lv) return;
    levelName.textContent = lv.name;
    if (levelDesc) levelDesc.textContent = lv.desc;
    slider.setAttribute("aria-valuetext", lv.name);   // i18n-ignore (Python's words, translated there)
  }

  function draw() {
    const st = ctl.snapshot().settings;
    slider.disabled = !st || !st.levels;
    if (!st || !st.levels) { levelName.textContent = ""; showFill(); return; }
    const lv = st.levels[levelIndex(st.levels, st.level)] || st.levels[1];
    slider.max = String(st.levels.length - 1);
    slider.value = String(levelIndex(st.levels, st.level));
    shown = Number(slider.value);
    preview(lv);
    showFill();
    if (note) { note.textContent = st.note || ""; note.hidden = !st.note; }
    // (each stop's name under it; one the agent can't honour greyed, with why: the agent can change)
    const top = Math.max(1, st.levels.length - 1);
    ticks.replaceChildren(...st.levels.map((l, i) => h(doc, "span", { text: l.short || l.name, style: `--agentchat-tick: ${(i / top).toFixed(4)}`,
      class: l.unavailable ? "agentchat-tick-off" : undefined, title: l.unavailable || undefined, "data-off": l.unavailable || undefined })));
    const off = st.levels.filter((l) => l.unavailable).map((l) => t("{level}: not available. {why}.", { level: l.name, why: l.unavailable }));
    offWords.textContent = off.join(" ");
    offWords.hidden = !off.length;
    if (off.length) slider.setAttribute("aria-describedby", offId);
    else slider.removeAttribute("aria-describedby");
    el.classList.toggle("agentchat-has-off", off.length > 0);
    if (dropped) { dropped.textContent = st.dropped || ""; dropped.hidden = !st.dropped; }
    tipFor(lv, off);
  }

  slider.addEventListener("input", () => {
    const st = ctl.snapshot().settings;
    // (onto a stop the agent can't honour: on to the next one the same way, by drag, click or arrow key)
    if (st && st.levels) {
      const to = skipUnavailable(st.levels, Number(slider.value), shown);
      if (to !== Number(slider.value)) slider.value = String(to);
      shown = to;
    }
    preview(st && st.levels[Number(slider.value)]);
    showFill();
  });
  slider.addEventListener("change", () => ctl.setLevel(Number(slider.value)));
  const unsub = ctl.subscribe((what) => { if (what === "settings") draw(); });
  showFill();
  draw();
  return { el, slider, draw, destroy() { unsub(); el.remove(); } };
}

// The panel ------------------------------------------------------------------------------------------------
//
// controls (option): "full" (the default) has the agent picker, New conversation and the level slider
// at its top; "summary" a single line instead (the agent and the level, and the note for this agent
// at this level), for an app whose ribbon has the controls (opts.showControls(): its "Change…"
// button, e.g. the ribbon's AI Agents tab). controller (option): the app's own createAgentChat(),
// shared with its ribbon; without one the panel makes its own and destroy() ends it.

export function mountAgentChat(container, opts = {}) {
  const doc = opts.doc || container.ownerDocument || document;
  const own = !opts.controller;
  const ctl = opts.controller || createAgentChat({ ...opts, doc });
  const summary = opts.controls === "summary";
  const views = new Map();
  let gone = false;

  // The parts
  const root = h(doc, "div", { class: `labapp-agentchat${summary ? " agentchat-compact" : ""}` });
  const unwatchRoot = watchShown(ctl, root, doc);   // (the pane shown again: what Default means, read again)
  let head, level = null, picker = null, modelPick = null, effortPick = null, newBtn = null, sumAgent = null, sumChoice = null, sumLevel = null, sumNote = null, sumDropped = null;
  if (summary) {
    sumAgent = h(doc, "span", { class: "agentchat-summary-agent" });
    sumChoice = h(doc, "span", { class: "agentchat-summary-choice" });
    sumLevel = h(doc, "span", { class: "agentchat-summary-level" });
    sumNote = h(doc, "div", { class: "agentchat-level-note", role: "note", hidden: true });
    sumDropped = h(doc, "div", { class: "agentchat-level-dropped", role: "status", hidden: true });
    const change = opts.showControls ? button(doc, t("Change…"), opts.showControlsDesc || t("Choose the agent and what it may do"), () => opts.showControls(), "agentchat-change") : null;
    head = h(doc, "div", { class: "agentchat-summary" },
      h(doc, "div", { class: "agentchat-summary-line" }, h(doc, "span", { class: "agentchat-summary-words" }, sumAgent, sumChoice, h(doc, "span", { class: "agentchat-summary-sep", "aria-hidden": "true" }, " · "),
        h(doc, "span", { class: "agentchat-level-label" }, `${t("It may:")} `), sumLevel), change),
      sumNote, sumDropped);
  } else {
    picker = agentPicker(ctl, { doc });
    modelPick = modelPicker(ctl, { doc });
    effortPick = effortPicker(ctl, { doc });
    newBtn = button(doc, t("New conversation"), t("Start afresh: the agent forgets this conversation"), () => ctl.newConversation({ focus: true }), "agentchat-new");
    head = h(doc, "div", { class: "agentchat-head" }, h(doc, "label", { class: "agentchat-agent-label" }, `${t("Agent")} `, picker.el), newBtn,
      h(doc, "div", { class: "agentchat-choice" }, modelPick.el, effortPick.el));
    level = levelControl(ctl, { doc, variant: "panel" });
  }
  const log = h(doc, "div", { class: "agentchat-log", role: "log", "aria-live": "polite", "aria-label": t("Conversation"), tabindex: "0" });
  const status = h(doc, "div", { class: "agentchat-status", "aria-live": "polite" });
  const input = h(doc, "textarea", { class: "agentchat-input", rows: "3", "aria-label": t("Message"), placeholder: t("Message the agent…") });
  const sendBtn = button(doc, t("Send"), t("Send the message (Return; Shift-Return for a new line)"), () => send(), "agentchat-send");
  const stopBtn = button(doc, t("Stop"), t("Stop the agent now (Esc)"), () => ctl.stop(), "agentchat-stop");
  stopBtn.hidden = true;
  const where = h(doc, "div", { class: "agentchat-where" });
  const blockedNote = h(doc, "div", { class: "agentchat-blocked", role: "note", hidden: true });
  const foot = h(doc, "div", { class: "agentchat-foot" }, blockedNote, input, h(doc, "div", { class: "agentchat-buttons" }, where, stopBtn, sendBtn));
  const empty = h(doc, "div", { class: "agentchat-empty", hidden: true });
  const chat = h(doc, "div", { class: "agentchat-main" }, head, level ? level.el : null, log, status, foot);
  root.append(chat, empty);
  container.appendChild(root);

  // Drawing ------------------------------------------------------------------------------------------------
  function drawItem(it) {
    let v = views.get(it);
    if (!v) {
      if (it.type === "activity") {
        const sum = h(doc, "summary", {});
        const pre = h(doc, "pre", { class: "agentchat-detail" });
        v = { el: h(doc, "details", { class: "agentchat-activity" }, sum, pre), sum, pre };
      } else if (it.type === "ask") {
        const words = h(doc, "div", { class: "agentchat-ask-words" });
        const pre = h(doc, "pre", { class: "agentchat-detail" });
        const allow = button(doc, t("Allow"), t("Let it do this, this once"), () => ctl.answer(it, true), "agentchat-allow");
        const deny = button(doc, t("Deny"), t("Don't let it; it carries on without"), () => ctl.answer(it, false), "agentchat-deny");
        const answered = h(doc, "div", { class: "agentchat-answered" });
        const btns = h(doc, "div", { class: "agentchat-ask-buttons" }, deny, allow);
        v = { el: h(doc, "div", { class: "agentchat-ask", role: "group", "aria-label": t("The agent asks") }, words, pre, btns, answered), words, pre, btns, answered, allow, deny };
      } else {
        v = { el: h(doc, "div", { class: `agentchat-msg agentchat-${it.type}` }) };
      }
      views.set(it, v);
      log.appendChild(v.el);
    }
    if (it.type === "activity") {
      v.sum.textContent = `${STATE_MARK[it.state] || ""} ${it.words}`.trim();
      v.el.className = `agentchat-activity agentchat-${it.state}`;
      v.pre.textContent = it.detail || "";
      v.pre.hidden = !it.detail;
    } else if (it.type === "ask") {
      v.words.textContent = it.words;
      v.pre.textContent = it.detail || "";
      v.pre.hidden = !it.detail;
      v.btns.hidden = !!it.answer;
      v.answered.textContent = it.answer || "";
      v.answered.hidden = !it.answer;
    } else if (it.type === "start") {
      v.el.textContent = startWords(it);
      v.el.setAttribute("title", it.cwd);
    } else {
      v.el.textContent = it.text;
    }
  }

  function drawState() {
    const s = ctl.snapshot();
    stopBtn.hidden = !s.running;
    sendBtn.disabled = s.running || s.busy || !!s.blocked;
    status.className = "agentchat-status";
    status.textContent = statusWords(s.state, s.agentName || t("The agent"));
    root.classList.toggle("agentchat-running", s.running);
    drawBlocked(s.blocked);
  }

  function drawSettings() {
    const s = ctl.snapshot();
    const st = s.settings;
    if (!st) return;
    const found = s.found;
    empty.hidden = found.length > 0;
    chat.hidden = found.length === 0;
    if (!found.length) {
      // (still looking: say so, not "none found")
      if (s.detecting) {
        empty.replaceChildren(h(doc, "p", { class: "agentchat-empty-title agentchat-looking" }, t("Looking for the agent programs on this computer…")));
        return;
      }
      empty.replaceChildren(
        h(doc, "p", { class: "agentchat-empty-title" }, t("No agent program was found on this computer.")),
        h(doc, "p", {}, t("The tab talks to an agent you already have, with your own sign-in. Install one, then look again:")),
        h(doc, "ul", {}, ...missing(st.agents).map((a) => h(doc, "li", {}, h(doc, "strong", {}, a.name), " — ", a.how,
          a.url ? h(doc, "span", {}, " ", opts.openUrl ? button(doc, t("Install page"), t("Open {name}'s page", { name: a.name }), () => opts.openUrl(a.url), "agentchat-link") : a.url) : null))),
        h(doc, "p", {}, t("Already installed somewhere the app can't see, or another agent? Settings ▸ AI agents takes its path or a custom command.")),
        h(doc, "div", { class: "agentchat-empty-buttons" },
          button(doc, t("Look again"), t("Look for the agent programs again"), () => ctl.refresh(), "agentchat-again"),
          opts.openSettings ? button(doc, t("Settings…"), t("Settings ▸ AI agents"), () => opts.openSettings(), "") : null));
      return;
    }
    const name = (found.find((a) => a.id === st.agent) || found[0]).name;
    input.setAttribute("placeholder", t("Message {name}…", { name }));
    if (summary) {
      sumAgent.textContent = name;
      const cw = choiceWords(s.choice);
      sumChoice.textContent = cw ? ` · ${cw}` : "";
      sumLevel.textContent = s.levelName;
      head.setAttribute("title", s.levelDesc || "");
      sumNote.textContent = st.note || "";
      sumNote.hidden = !st.note;
      sumDropped.textContent = st.dropped || "";
      sumDropped.hidden = !st.dropped;
    }
    drawWhere();
  }

  // Where the next message's agent works: the open document's folder (none: no message goes; the
  // app's blocked() says why)
  function drawWhere(ctx = ctl.context()) {
    where.textContent = ctx.folder || ctx.path ? t("In {folder}", { folder: shortFolder(ctx.folder || dirname(ctx.path)) }) : "";
  }

  // Why no message can go now (the app's blocked option): the words above the box, Send off
  function drawBlocked(words = ctl.blockedWords()) {
    blockedNote.textContent = words;
    blockedNote.hidden = !words;
    root.classList.toggle("agentchat-is-blocked", !!words);
  }

  async function send() {
    const got = await ctl.send(input.value);
    if (got && !got.error) input.value = "";
  }

  const unsub = ctl.subscribe((what, detail) => {
    if (gone) return;
    if (what === "settings") drawSettings();
    else if (what === "state") drawState();
    else if (what === "items") { for (const it of detail || []) drawItem(it); log.scrollTop = log.scrollHeight; }
    else if (what === "reset") { views.clear(); log.replaceChildren(); if (detail && detail.focus) input.focus(); }
    else if (what === "context") { if (ctl.snapshot().settings) drawWhere(detail); }
    else if (what === "error") { status.textContent = detail; status.className = "agentchat-status agentchat-failed"; }
  });

  // Events -------------------------------------------------------------------------------------------------
  input.addEventListener("keydown", (e) => {
    if (e.key === "Enter" && !e.shiftKey && !e.isComposing) { e.preventDefault(); send(); }
    else if (e.key === "Escape" && ["running", "asking"].includes(ctl.snapshot().state)) { e.preventDefault(); ctl.stop(); }
  });
  root.addEventListener("keydown", (e) => {
    if (e.key === "Escape" && e.target !== input && ["running", "asking"].includes(ctl.snapshot().state)) { e.preventDefault(); ctl.stop(); }
  });

  // (a shared controller may have its conversation already: drawn as it stands)
  for (const it of ctl.model().items) drawItem(it);
  drawBlocked();
  drawState();
  drawSettings();
  ctl.start();

  return {
    el: root,
    controller: ctl,
    refresh: () => ctl.refresh(),
    update: () => ctl.update(),
    focus: () => input.focus(),
    conversation: () => ctl.snapshot().conversation,
    state: () => { const s = ctl.snapshot(); return { state: s.state, conversation: s.conversation, seq: ctl.model().seq, settings: s.settings }; },
    // (for the app's self-test: what the conversation shows, as text)
    text: () => ctl.model().items.map((it) => (it.type === "activity" ? `[${it.words}]` : it.type === "ask" ? `? ${it.words}`
      : it.type === "start" ? startWords(it) : it.text || "")).join("\n"),
    destroy() {
      gone = true;
      unsub();
      unwatchRoot();
      if (picker) picker.destroy();
      if (modelPick) modelPick.destroy();
      if (effortPick) effortPick.destroy();
      if (level) level.destroy();
      if (own) ctl.destroy();
      root.remove();
    },
  };
}

function dirname(p = "") {
  const i = Math.max(String(p).lastIndexOf("/"), String(p).lastIndexOf("\\"));
  return i > 0 ? String(p).slice(0, i) : "";
}
