// The AI agents tab's panel: a chat with the agent program on this computer (Claude Code, Codex,
// Gemini CLI or a custom command), run by the app in the background. Shared by prose, mosaic and
// archive (labapp/web, served to each page as labapp/agentchat.js and agentchat.css; Python:
// labapp/agentchat.py and labapp/agents/cli). Self-contained: no imports, so it works imported
// straight from the page (mosaic) and bundled by esbuild (prose, archive).
//
// Optional, off by default: the app mounts it only while its setting "agents" is on (Settings ▸ AI
// agents) and unmounts it (destroy()) when it goes off. Nothing here runs until mounted.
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
//   });
//   chat.refresh()   look for the agents again;   chat.focus()   the message box;   chat.destroy()
//   chat.update()    the open document changed (saved somewhere, another opened): "In <folder>" follows,
//                    and blocked() is asked again
//
// The words are plain ones: what the agent may do, not the programs' own names for their modes.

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
      add({ type: "start", agentName: ev.agentName || "", cwd: ev.cwd || "" });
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
        m.byActivity[ev.id || `a${ev.seq}`] = add({ type: "activity", id: ev.id, words: ev.words || "Working", detail: ev.detail || "", state: ev.state || "running" });
      }
      break;
    }
    case "ask":
      m.open = null;
      m.asks[ev.id] = add({ type: "ask", id: ev.id, words: ev.words || "", detail: ev.detail || "", answer: null });
      break;
    case "answer": {
      const a = m.asks[ev.id];
      if (a) { a.answer = ev.words || (ev.allow ? "Allowed" : "Denied"); delete m.asks[ev.id]; changed.push(a); }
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
      for (const id of Object.keys(m.asks)) { m.asks[id].answer = "Not answered"; changed.push(m.asks[id]); delete m.asks[id]; }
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

// What the state line under the messages says
export function statusWords(state, agentName = "The agent") {
  return { running: `${agentName} is working…`, asking: `${agentName} is waiting for your answer`, stopping: "Stopping…" }[state] || "";
}

const STATE_MARK = { running: "…", done: "✓", failed: "✕", stopped: "–" };

// A folder as the person reads it: the last two parts
export function shortFolder(p = "") {
  const parts = String(p).split(/[\\/]+/).filter(Boolean);
  return parts.length > 2 ? `…/${parts.slice(-2).join("/")}` : String(p);
}

// The panel --------------------------------------------------------------------------------------------------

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

let mounted = 0;   // (each panel's own ids)

export function mountAgentChat(container, opts = {}) {
  const doc = opts.doc || container.ownerDocument || document;
  const call = opts.call;
  const context = opts.context || (() => ({}));
  const blockedBy = opts.blocked || (() => "");
  const win = doc.defaultView || (typeof window !== "undefined" ? window : null);
  const setT = opts.setTimeout || ((f, ms) => setTimeout(f, ms));
  const clearT = opts.clearTimeout || ((t) => clearTimeout(t));
  const confirmBox = opts.confirm || ((title, text) => Promise.resolve(win && win.confirm ? win.confirm(`${title}\n\n${text}`) : false));
  let st = null, conv = opts.conversation || null, model = newModel(), state = "idle", timer = null, gone = false, busy = false, blocked = "", shown = 1;
  const views = new Map();

  // The parts
  const root = h(doc, "div", { class: "labapp-agentchat" });
  const agentSel = h(doc, "select", { class: "agentchat-picker", "aria-label": "Agent", "data-tip-name": "Agent", "data-tip-desc": "Which agent program on this computer you talk to" });
  const newBtn = button(doc, "New conversation", "Start afresh: the agent forgets this conversation", () => startNew(), "agentchat-new");
  const head = h(doc, "div", { class: "agentchat-head" }, h(doc, "label", { class: "agentchat-agent-label" }, "Agent ", agentSel), newBtn);
  const slider = h(doc, "input", { type: "range", min: "0", max: "3", step: "1", value: "1", class: "agentchat-slider", "aria-label": "What the agent may do" });
  const levelName = h(doc, "span", { class: "agentchat-level-name" });
  const levelDesc = h(doc, "div", { class: "agentchat-level-desc" });
  const note = h(doc, "div", { class: "agentchat-level-note", role: "note", hidden: true });
  const ticks = h(doc, "div", { class: "agentchat-ticks", "aria-hidden": "true" });
  // (the stops this agent can't honour, and why: read with the slider, shown over the greyed stop on hover or focus)
  const offId = `agentchat-off-${++mounted}`;
  const offWords = h(doc, "div", { class: "agentchat-level-off", id: offId });
  // (the level moved down when the agent chosen can't honour it: said once, until the level changes again)
  const dropped = h(doc, "div", { class: "agentchat-level-dropped", role: "status", hidden: true });
  const level = h(doc, "div", { class: "agentchat-level" },
    h(doc, "div", { class: "agentchat-level-top" }, h(doc, "span", { class: "agentchat-level-label" }, "It may: "), levelName), slider, ticks, offWords, levelDesc, note, dropped);
  const log = h(doc, "div", { class: "agentchat-log", role: "log", "aria-live": "polite", "aria-label": "Conversation", tabindex: "0" });
  const status = h(doc, "div", { class: "agentchat-status", "aria-live": "polite" });
  const input = h(doc, "textarea", { class: "agentchat-input", rows: "3", "aria-label": "Message", placeholder: "Message the agent…" });
  const sendBtn = button(doc, "Send", "Send the message (Return; Shift-Return for a new line)", () => send(), "agentchat-send");
  const stopBtn = button(doc, "Stop", "Stop the agent now (Esc)", () => stop(), "agentchat-stop");
  stopBtn.hidden = true;
  const where = h(doc, "div", { class: "agentchat-where" });
  const blockedNote = h(doc, "div", { class: "agentchat-blocked", role: "note", hidden: true });
  const foot = h(doc, "div", { class: "agentchat-foot" }, blockedNote, input, h(doc, "div", { class: "agentchat-buttons" }, where, stopBtn, sendBtn));
  const empty = h(doc, "div", { class: "agentchat-empty", hidden: true });
  const chat = h(doc, "div", { class: "agentchat-main" }, head, level, log, status, foot);
  root.append(chat, empty);
  container.appendChild(root);

  const fail = (words) => { status.textContent = words; status.className = "agentchat-status agentchat-failed"; };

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
        const allow = button(doc, "Allow", "Let it do this, this once", () => answer(it, true), "agentchat-allow");
        const deny = button(doc, "Deny", "Don't let it; it carries on without", () => answer(it, false), "agentchat-deny");
        const answered = h(doc, "div", { class: "agentchat-answered" });
        const btns = h(doc, "div", { class: "agentchat-ask-buttons" }, deny, allow);
        v = { el: h(doc, "div", { class: "agentchat-ask", role: "group", "aria-label": "The agent asks" }, words, pre, btns, answered), words, pre, btns, answered, allow, deny };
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
      v.el.textContent = `${it.agentName} · working in ${shortFolder(it.cwd)}`;
      v.el.setAttribute("title", it.cwd);
    } else {
      v.el.textContent = it.text;
    }
  }

  function drawState() {
    const running = ["running", "asking", "stopping"].includes(state);
    stopBtn.hidden = !running;
    sendBtn.disabled = running || busy || !!blocked;
    agentSel.disabled = running;
    const name = st && st.agents ? (st.agents.find((a) => a.id === st.agent) || {}).name : "";
    status.className = "agentchat-status";
    status.textContent = statusWords(state, name || "The agent");
    root.classList.toggle("agentchat-running", running);
  }

  function drawLevel() {
    const lv = st.levels[levelIndex(st.levels, st.level)] || st.levels[1];
    slider.max = String(st.levels.length - 1);
    slider.value = String(levelIndex(st.levels, st.level));
    shown = Number(slider.value);
    slider.setAttribute("aria-valuetext", lv.name);
    showFill();
    levelName.textContent = lv.name;
    levelDesc.textContent = lv.desc;
    note.textContent = st.note || "";
    note.hidden = !st.note;
    // (each stop's name under it; one the agent can't honour greyed, with why: the agent can change)
    const top = Math.max(1, st.levels.length - 1);
    ticks.replaceChildren(...st.levels.map((l, i) => h(doc, "span", { text: l.short || l.name, style: `--agentchat-tick: ${(i / top).toFixed(4)}`,
      class: l.unavailable ? "agentchat-tick-off" : undefined, title: l.unavailable || undefined, "data-off": l.unavailable || undefined })));
    const off = st.levels.filter((l) => l.unavailable).map((l) => `${l.name}: not available. ${l.unavailable}.`);
    offWords.textContent = off.join(" ");
    offWords.hidden = !off.length;
    if (off.length) slider.setAttribute("aria-describedby", offId);
    else slider.removeAttribute("aria-describedby");
    root.classList.toggle("agentchat-has-off", off.length > 0);
    dropped.textContent = st.dropped || "";
    dropped.hidden = !st.dropped;
  }

  // How far along the slider is, for agentchat.css to fill the bar up to the knob (0 to 1)
  function showFill() {
    const top = Number(slider.max) || 1;
    if (slider.style && slider.style.setProperty) slider.style.setProperty("--agentchat-fill", String(Math.min(1, Math.max(0, Number(slider.value) / top))));
  }

  function drawSettings() {
    const found = pickable(st.agents);
    empty.hidden = found.length > 0;
    chat.hidden = found.length === 0;
    if (!found.length) {
      empty.replaceChildren(
        h(doc, "p", { class: "agentchat-empty-title" }, "No agent program was found on this computer."),
        h(doc, "p", {}, "The tab talks to an agent you already have, with your own sign-in. Install one, then look again:"),
        h(doc, "ul", {}, ...missing(st.agents).map((a) => h(doc, "li", {}, h(doc, "strong", {}, a.name), " — ", a.how,
          a.url ? h(doc, "span", {}, " ", opts.openUrl ? button(doc, "Install page", `Open ${a.name}'s page`, () => opts.openUrl(a.url), "agentchat-link") : a.url) : null))),
        h(doc, "p", {}, "Already installed somewhere the app can't see, or another agent? Settings ▸ AI agents takes its path or a custom command."),
        h(doc, "div", { class: "agentchat-empty-buttons" },
          button(doc, "Look again", "Look for the agent programs again", () => refresh(), "agentchat-again"),
          opts.openSettings ? button(doc, "Settings…", "Settings ▸ AI agents", () => opts.openSettings(), "") : null));
      return;
    }
    agentSel.replaceChildren(...found.map((a) => h(doc, "option", { value: a.id, selected: a.id === st.agent }, a.version ? `${a.name}` : a.name)));
    agentSel.value = st.agent;
    const name = (found.find((a) => a.id === st.agent) || found[0]).name;
    input.setAttribute("placeholder", `Message ${name}…`);
    drawWhere();
    drawLevel();
  }

  // Where the next message's agent works: the open document's folder (none: no message goes; the
  // app's blocked() says why)
  function drawWhere(ctx = safeContext()) {
    where.textContent = ctx.folder || ctx.path ? `In ${shortFolder(ctx.folder || dirname(ctx.path))}` : "";
  }

  // Why no message can go now, from the app (blocked option): the words above the box, Send off
  function drawBlocked() {
    let words = "";
    try { words = String(blockedBy() || ""); } catch { words = ""; }
    blocked = words;
    blockedNote.textContent = words;
    blockedNote.hidden = !words;
    root.classList.toggle("agentchat-is-blocked", !!words);
  }

  function safeContext() {
    try { return context() || {}; } catch { return {}; }
  }

  function take(p) {
    if (!p || gone) return;
    if (p.error) { fail(p.error); if (p.gone) { conv = null; } return; }
    if (p.conversation) conv = p.conversation;
    for (const ev of p.events || []) for (const it of applyEvent(model, ev)) drawItem(it);
    if (p.state) state = p.state;
    drawState();
    if ((p.events || []).length) log.scrollTop = log.scrollHeight;
    if (p.more || ["running", "asking", "stopping"].includes(state)) schedule(p.more ? 0 : POLL_MS);
  }

  function schedule(ms) {
    if (timer || gone) return;
    timer = setT(async () => {
      timer = null;
      if (!conv || gone) return;
      try { take(await call("progress", { conversation: conv, after: model.seq })); } catch (e) { fail(String(e && e.message || e)); schedule(POLL_MS * 4); }
    }, ms);
  }

  // Actions ------------------------------------------------------------------------------------------------
  async function load(action = "state", payload = {}) {
    try {
      const got = await call(action, payload);
      if (gone) return;
      if (got && got.on === false) { fail(got.error || "AI agents are off."); return; }
      if (got && got.error) { fail(got.error); return; }
      st = got;
      drawSettings();
      drawState();
    } catch (e) { fail(String(e && e.message || e)); }
  }

  async function refresh() { await load("detect", { refresh: true }); }

  async function send() {
    const text = input.value.trim();
    drawBlocked();
    if (!text || busy || blocked || ["running", "asking", "stopping"].includes(state)) { drawState(); return; }
    busy = true;
    drawState();
    const ctx = safeContext();
    drawWhere(ctx);
    try {
      const got = await call("send", { conversation: conv, text, context: ctx, after: model.seq });
      if (got && !got.error) input.value = "";
      if (got && got.conversation && got.conversation !== conv) { conv = got.conversation; }
      take(got);
    } catch (e) { fail(String(e && e.message || e)); }
    busy = false;
    drawState();
  }

  async function stop() {
    if (!conv) return;
    try { take(await call("stop", { conversation: conv, after: model.seq })); } catch (e) { fail(String(e && e.message || e)); }
  }

  async function answer(it, allow) {
    if (!conv || it.answer) return;
    it.answer = allow ? "Allowed" : "Denied";
    drawItem(it);
    try { take(await call("answer", { conversation: conv, ask: it.id, allow, after: model.seq })); } catch (e) { fail(String(e && e.message || e)); }
  }

  async function startNew() {
    if (conv) { try { await call("new", { conversation: conv }); } catch { /* (gone already) */ } }
    conv = null;
    model = newModel();
    views.clear();
    log.replaceChildren();
    state = "idle";
    drawState();
    input.focus();
  }

  async function setLevel(i) {
    const lv = st.levels[i];
    if (lv && lv.unavailable) { drawLevel(); return; }   // (never asked for: the slider skips it)
    if (!lv || lv.id === st.level) return;
    let got = await call("settings", { level: lv.id });
    if (got && got.needsConfirm) {
      const yes = await confirmBox(`Let the agent work on its own?`, got.words);
      got = yes ? await call("settings", { level: lv.id, confirm: true }) : null;
    }
    if (got && !got.error && got.on !== false) st = got;
    drawLevel();
  }

  // Events -------------------------------------------------------------------------------------------------
  agentSel.addEventListener("change", () => load("settings", { agent: agentSel.value }));
  slider.addEventListener("input", () => {
    // (onto a stop the agent can't honour: on to the next one the same way, by drag, click or arrow key)
    if (st && st.levels) {
      const to = skipUnavailable(st.levels, Number(slider.value), shown);
      if (to !== Number(slider.value)) slider.value = String(to);
      shown = to;
    }
    const lv = st && st.levels[Number(slider.value)];
    if (lv) { levelName.textContent = lv.name; levelDesc.textContent = lv.desc; slider.setAttribute("aria-valuetext", lv.name); }
    showFill();
  });
  slider.addEventListener("change", () => setLevel(Number(slider.value)));
  showFill();
  drawBlocked();
  input.addEventListener("keydown", (e) => {
    if (e.key === "Enter" && !e.shiftKey && !e.isComposing) { e.preventDefault(); send(); }
    else if (e.key === "Escape" && ["running", "asking"].includes(state)) { e.preventDefault(); stop(); }
  });
  root.addEventListener("keydown", (e) => {
    if (e.key === "Escape" && e.target !== input && ["running", "asking"].includes(state)) { e.preventDefault(); stop(); }
  });

  load().then(() => { if (conv) schedule(0); });

  return {
    el: root,
    refresh,
    update: () => { if (gone) return; drawBlocked(); drawState(); if (st) drawWhere(); },
    focus: () => input.focus(),
    conversation: () => conv,
    state: () => ({ state, conversation: conv, seq: model.seq, settings: st }),
    // (for the app's self-test: what the conversation shows, as text)
    text: () => model.items.map((it) => (it.type === "activity" ? `[${it.words}]` : it.type === "ask" ? `? ${it.words}`
      : it.type === "start" ? `${it.agentName} · working in ${shortFolder(it.cwd)}` : it.text || "")).join("\n"),
    destroy() {
      gone = true;
      if (timer) clearT(timer);
      timer = null;
      root.remove();
    },
  };
}

function dirname(p = "") {
  const i = Math.max(String(p).lastIndexOf("/"), String(p).lastIndexOf("\\"));
  return i > 0 ? String(p).slice(0, i) : "";
}
