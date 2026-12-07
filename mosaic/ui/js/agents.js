// The AI agents tab: optional, and off by default (Preferences ▸ AI agents). A chat with the agent
// program already on this computer (Claude Code, Codex, Gemini CLI or a custom command), run by
// mosaic in the background in the open figure's folder (labapp's web/agentchat.js and Python
// agentchat.py, agents/cli). This file is imported only while the switch is on (main.js
// followAgents); off, mosaic has no tab, no menu item, no command and makes no call.
//
// The tab sits in the properties panel, beside Properties: the panel keeps its place and width (its
// splitter widens both), and the canvas keeps its room. The panel's own content moves into a box
// of its own under the two tabs while the tab is there, and back when it goes.

import { rpc } from "./api.js";
import { store } from "./store.js";
import { announce, h, itemLabel, pathIcon } from "./util.js";

const RUNNING = ["running", "asking", "stopping"];
// A speech bubble with three dots: the ribbon's button and its callout
const BUBBLE = "M4 5h16v11H10l-4 4v-4H4zM8.5 10.5h.01M12 10.5h.01M15.5 10.5h.01";
const CMD = "toggleAgents";

const dirOf = (p) => { const i = Math.max(String(p || "").lastIndexOf("/"), String(p || "").lastIndexOf("\\")); return i > 0 ? p.slice(0, i) : ""; };
const baseName = (p) => String(p || "").split(/[\\/]/).pop();

// What the agent is told the person has open: mosaic, the figure's file and folder (the folder it
// works in) and the objects selected, by the names the Objects list gives them, under the heading
// "The selected objects" (the backbone's own is "The selected text there")
export function agentContext() {
  const path = store.path || "";
  const sel = store.doc ? store.selected() : [];
  const names = sel.map((it) => itemLabel(it, store.doc)).filter(Boolean);
  return { app: "mosaic", path, folder: dirOf(path), selectionHeading: "The selected objects",
    selection: names.length ? `On page ${store.pageIndex + 1}: ${names.join("; ")}` : "" };
}

// A figure never saved has no folder for the agent to work in (it would be the home folder): the
// tab says so and Send stays off until the figure is saved
export const SAVE_FIRST = "Save the figure first (File ▸ Save): the agent works in the figure's folder, and an unsaved figure has none yet.";
export function agentBlocked() {
  return store.path ? "" : SAVE_FIRST;
}

// Preferences ▸ AI agents, while the switch is on: each agent program, found where (and its
// version) with a box for a path of one's own; Look again; a custom command; the activity list
// (what was sent, allowed, refused, changed: never what was said)
export async function agentsSettings(box) {
  const call = (action, payload = {}) => rpc("agentchat", action, payload);
  const draw = (st) => {
    if (!st || st.on === false) { box.replaceChildren(h("p", { class: "hint" }, st?.error || "AI agents are off.")); return; }
    const rows = st.agents.filter((a) => a.id !== "custom").map((a) => {
      const id = `pref-agent-${a.id}`;
      const path = h("input", { type: "text", id, value: st.paths?.[a.id] || "", placeholder: a.found ? a.path : `Where ${a.program} is, if mosaic can't find it` });
      path.addEventListener("change", async () => draw(await call("settings", { paths: { [a.id]: path.value } })));
      return h("div", { class: "agent-row" },
        h("div", { class: "agent-found" }, h("b", {}, a.name), " ",
          h("span", { class: "hint" }, a.found ? `${a.version ? `${a.version}, ` : ""}${a.path}` : `not found. ${a.how || ""}`),
          !a.found && a.url ? h("button", { type: "button", class: "btn link", "data-tip-name": "Install page",
            "data-tip-desc": `Open ${a.name}'s page`, onclick: () => rpc("open_url", a.url) }, "Install page") : null),
        h("div", { class: "field" }, h("label", { for: id }, `${a.name}'s program (blank: found by itself)`), path));
    });
    const again = h("button", { type: "button", class: "btn", "data-tip-name": "Look again",
      "data-tip-desc": "Look for the agent programs on this computer again" }, "Look Again");
    again.addEventListener("click", async () => { again.disabled = true; draw(await call("detect", { refresh: true })); });
    const name = h("input", { type: "text", id: "pref-agent-custom-name", value: st.custom?.name || "", placeholder: "My agent" });
    const line = h("input", { type: "text", id: "pref-agent-custom-command", value: st.custom?.command || "",
      placeholder: "/path/to/program --flag {prompt}" });
    const saveCustom = async () => draw(await call("settings", { custom: { name: name.value, command: line.value } }));
    name.addEventListener("change", saveCustom);
    line.addEventListener("change", saveCustom);
    const custom = st.agents.find((a) => a.id === "custom");
    const activity = h("ol", { class: "agent-activity", "aria-label": "Activity" }, h("li", { class: "hint" }, "Reading…"));
    call("activity", { limit: 50 }).then((got) => {
      const entries = got?.entries || [];
      activity.replaceChildren(...(entries.length ? entries.map((e) => h("li", {},
        h("span", { class: "hint" }, new Date(e.time).toLocaleString(undefined, { dateStyle: "medium", timeStyle: "short" })), " ", e.words))
        : [h("li", { class: "hint" }, "Nothing yet.")]));
    }).catch(() => activity.replaceChildren(h("li", { class: "hint" }, "The activity list couldn't be read.")));
    box.replaceChildren(
      h("h3", { class: "agents-sub" }, "Agent programs"), ...rows,
      h("div", { class: "button-row" }, again),
      h("h3", { class: "agents-sub" }, "Custom command"),
      h("div", { class: "field" }, h("label", { for: "pref-agent-custom-name" }, "Its name"), name),
      h("div", { class: "field" }, h("label", { for: "pref-agent-custom-command" }, "Its command line"), line),
      custom?.configured ? h("p", { class: "hint" }, custom.found ? `Found: ${custom.path}` : "That program wasn't found.") : null,
      h("details", { class: "agents-contract" }, h("summary", {}, "What mosaic expects of the program"),
        h("pre", { class: "agents-contract-text" }, st.customContract || "")),
      h("h3", { class: "agents-sub" }, "Activity"),
      h("p", { class: "hint" }, "What was sent to an agent, what you allowed or refused, and what it changed: never what was said."),
      activity);
  };
  box.replaceChildren(h("p", { class: "hint" }, "Looking for the agent programs…"));
  try { draw(await call("state")); } catch (err) { box.replaceChildren(h("p", { class: "hint" }, String(err.message || err))); }
}

export const agents = {
  app: null,
  chat: null,
  showing: false,

  // The switch on: the stylesheets, the tab, its command (ribbon, View menu, command search)
  async start(app, { inspector, panels }) {
    if (this.app) return;
    this.app = app;
    this.inspector = inspector;
    this.panels = panels;
    const { mountAgentChat } = await import("../../labapp/agentchat.js");
    if (!this.app) return;   // (switched off again meanwhile)
    for (const href of ["../labapp/agentchat.css", "css/agents.css"]) {
      if (!document.querySelector(`link[data-agents][href="${href}"]`)) {
        document.head.append(h("link", { rel: "stylesheet", href, "data-agents": "" }));
      }
    }
    this.buildTabs();
    this.chat = mountAgentChat(this.pane, {
      call: (action, payload) => this.call(action, payload),
      context: agentContext,
      blocked: agentBlocked,
      confirm: (title, text) => panels.confirm(title, text, "Let It Work on Its Own"),
      openUrl: (url) => rpc("open_url", url),
      openSettings: () => panels.preferencesDialog("agents"),
    });
    // (the figure saved somewhere, or another opened: the line under the message box says where it works)
    let path = store.path;
    this.unwatch = store.on((what) => {
      if ((what === "saved" || what === "doc") && store.path !== path) { path = store.path; this.chat?.update(); }
    });
    app.commands[CMD] = { label: "AI agents: chat with the agent program on this computer, in the figure's folder",
      run: () => this.toggle(), keys: null, match: null, short: "AI agents" };
    this.addButton();
  },

  // The switch off: everything above taken away, the panel as it was
  stop() {
    if (!this.app) return;
    this.chat?.destroy();
    this.chat = null;
    this.unwatch?.();
    this.unwatch = null;
    this.button?.remove();
    this.button = null;
    delete this.app.commands[CMD];
    const aside = this.aside;
    if (aside && this.body) {
      aside.classList.remove("has-pane-tabs");
      aside.replaceChildren(...this.body.childNodes);
      this.inspector.root = aside;
      this.inspector.render();
    }
    this.aside = this.body = this.pane = this.tabs = null;
    for (const l of document.querySelectorAll("link[data-agents]")) l.remove();
    this.showing = false;
    this.app = null;
  },

  // Properties | AI agents over the properties panel
  buildTabs() {
    const aside = this.aside = document.getElementById("inspector");
    this.body = h("div", { class: "inspector-body", id: "ipane-properties", role: "tabpanel", "aria-labelledby": "ptab-properties" });
    this.body.append(...aside.childNodes);
    this.pane = h("div", { class: "agents-pane", id: "ipane-agents", role: "tabpanel", "aria-labelledby": "ptab-agents", hidden: true });
    const tab = (key, label, desc) => {
      const b = h("button", { type: "button", role: "tab", class: "pane-tab", id: `ptab-${key}`, "aria-controls": `ipane-${key}`,
        "data-tip-name": label, "data-tip-desc": desc }, label);
      b.addEventListener("click", () => this.show(key === "agents"));
      return b;
    };
    this.tabs = h("div", { class: "pane-tabs", role: "tablist", "aria-label": "Right panel" },
      tab("properties", "Properties", "The selected object's properties, or the page's"),
      tab("agents", "AI agents", "Chat with the agent program on this computer; it works in the figure's folder"));
    this.tabs.addEventListener("keydown", (e) => {
      if (!["ArrowLeft", "ArrowRight", "Home", "End"].includes(e.key)) return;
      e.preventDefault();
      e.stopPropagation();
      this.show(e.key === "Home" ? false : e.key === "End" ? true : !this.showing);
      this.tabs.querySelector('[aria-selected="true"]').focus();
    });
    // Keys typed in the chat stay there: a plain key (Delete, a tool's letter, Escape) is the chat's,
    // not the page's; ⌘ and Ctrl shortcuts (Save…) still reach mosaic
    this.pane.addEventListener("keydown", (e) => { if (!e.metaKey && !e.ctrlKey) e.stopPropagation(); });
    aside.classList.add("has-pane-tabs");
    aside.append(this.tabs, this.body, this.pane);
    this.inspector.root = this.body;
    this.inspector.render();
    this.show(false, false);
  },

  show(on, focus = true) {
    this.showing = !!on;
    for (const [key, el] of [["properties", this.body], ["agents", this.pane]]) {
      const b = this.tabs.querySelector(`#ptab-${key}`), mine = (key === "agents") === this.showing;
      b.setAttribute("aria-selected", mine ? "true" : "false");
      b.tabIndex = mine ? 0 : -1;
      el.hidden = !mine;
    }
    this.button?.setAttribute("aria-pressed", this.showing ? "true" : "false");
    this.app.syncMenus();
    if (this.showing && focus) this.chat?.focus();
  },

  toggle() {
    this.show(!this.showing);
    announce(this.showing ? "AI agents tab shown" : "Properties shown");
  },

  // The ribbon's button, on the right with Settings (in view whatever the tab)
  addButton() {
    const quick = document.querySelector(".ribbon-bar .quick");
    if (!quick) return;
    const b = this.button = this.panels.toolButton(CMD, "none");
    b.replaceChild(pathIcon(BUBBLE), b.querySelector("svg"));
    b.setAttribute("aria-pressed", this.showing ? "true" : "false");
    b.dataset.tipDesc = "Chat with the agent program on this computer (Claude Code, Codex, Gemini CLI or your own): "
      + "it works in the figure's folder. Preferences ▸ AI agents turns this off";
    quick.insertBefore(b, quick.querySelector('[data-cmd="preferences"]'));
  },

  // The chat's calls, watching for a turn's end: the figure's file changed meanwhile is offered
  async call(action, payload) {
    const got = await rpc("agentchat", action, payload);
    if (action === "send" && got && !got.error) this.turnFor = store.path || "";
    if (this.turnFor !== undefined && got?.state && !RUNNING.includes(got.state)) {
      const path = this.turnFor;
      this.turnFor = undefined;
      if (path) this.checkFile(path).catch(() => {});
    }
    return got;
  },

  // The agent changed the open figure's own file: open that version here (one undo step), or keep
  // the editor's (its next save keeps the file's version first: History, or File ▸ Browse Versions)
  async checkFile(path) {
    if (path !== store.path || !this.app) return;
    const got = await rpc("document_changed", path);
    const stamp = JSON.stringify(got?.stamp || null);
    if (!got?.changed || stamp === this.declined) return;
    const name = baseName(path), keptIn = this.app.historyOn() ? "its History" : "File ▸ Browse Versions";
    const take = await this.panels.confirm(`${name} was changed on disk`, `While the agent worked, ${name} was changed on disk, `
      + `so what this window shows is not what the file now holds. Open the file's version here? Undo puts back what you had. `
      + `Or keep yours: when you next save, the file's version is kept first, in ${keptIn}.`, "Open the File's Version");
    if (take) await this.app.takeFileVersion();
    else this.declined = stamp;
  },
};
