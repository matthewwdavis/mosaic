"""The AI agents tab's RPC surface: ChatService.handle(action, payload) -> dict, called from the
panel (labapp/web/agentchat.js) through the app's one Api method (labapp.agentchat.AgentChatApi).
Only labapp.agentchat.Gate makes one, and only while the switch is on.

Actions (payload keys in brackets; every answer is a dict, {"error": "plain words"} when refused):

    state      [wait] the panel's start: the agents found, the chosen one, the level, the levels' words,
               the note for that agent at that level, the custom command, the folder overrides.
               wait=False (the panel's own first look, 8 Dec 2026): never waits for the programs to
               be found; until they are, the answer says "detecting": true with none found yet
               (and the look is started in the background if it wasn't). Without it: waits, as before
    detect     [refresh] look for the programs again (Settings' "Look again")
    settings   [agent, level, confirm, custom {name, command}, paths {id: path},
               choice {agent, model, effort}] changes; the top level needs confirm=true the first
               time ({"needsConfirm": true, "words"} until then). choice: the model and effort for
               that agent ("" each: the program's own; agent left out: the chosen one), remembered
               per agent; the answer then has "changed": {agent, midway, words} (what it means for
               a conversation under way, for the panel to say)
    send       [conversation, text, context {app, path, folder, selection, selectionHeading}] a message; starts a new
               conversation when none is given, the agent changed, or the folder isn't the same
    progress   [conversation, after] the events after that number, the state, questions waiting
    answer     [conversation, ask, allow] Allow or Deny a question
    stop       [conversation] stop the turn (the whole process group)
    new        [conversation] stop it and forget it: the next message starts afresh
    activity   [limit] the activity list (what was sent, allowed, refused, changed: never content)

extra_args (optional, a ChatService/Gate keyword): extra_args(agent_id, folder) -> a list of arguments
added to that agent's command line for every turn of a new conversation (not the custom command's),
e.g. archive's `--mcp-config` so Claude Code reaches archive's own connection for that chat only.
None or an empty list: nothing added (an exception: nothing added either).

Settings keys it reads and writes through the app's prefs (labapp.agentchat.PREFS has the
defaults): agentChatAgent, agentChatLevel, agentChatConfirmed, agentChatCustom, agentChatPaths,
agentChatModels ({agent: {"model", "effort", "typed": [names typed under Other…]}}).

Model and effort (labapp.agents.cli.models): every run of an installed agent uses the person's
choice. The chat does; a one-shot run of the app's own (archive's Ask, Organise with AI) gets its
provider from ChatService.provider(agent_id), never providers.make(), so it runs with the same.
"""
from __future__ import annotations

import os
import threading

from ...i18n import N_, _
from ..activity import Activity
from . import defaults, find, levels, models, providers
from .session import Busy, Conversation

PREFS = {"agentChatAgent": "", "agentChatLevel": levels.DEFAULT, "agentChatConfirmed": False,
         "agentChatCustom": {"name": "", "command": ""}, "agentChatPaths": {}, "agentChatModels": {}}
SELECTION_MAX = 4000
NO_FOLDER = N_("There's no folder for the agent to work in: open or save something first, then send the message again.")
ROOT_FOLDER = N_("The agent can't work in the top folder of a whole disk: save the document in a folder of its own first.")
HOME_NOTE = N_("It works in your home folder, so it can see all your files there.")
KEEP_CONVERSATIONS = 12


class ChatService:
    def __init__(self, prefs_get, prefs_set, app: str = "", folder: str | None = None, search: bool = True,
                 shell: bool = True, activity: Activity | None = None, home: str | None = None, extra_args=None):
        self._get = prefs_get
        self.extra_args = extra_args
        self._set = prefs_set
        self.app = app
        self.search = search
        self.shell = shell
        self.home = home or os.path.expanduser("~")
        self.activity = activity or (Activity(os.path.join(folder, "agents", "activity.jsonl")) if folder else None)
        self.conversations: dict[str, Conversation] = {}
        self._found: dict[str, dict] | None = None
        self._where: str | None = None     # (the folder the panel last named)
        self._lock = threading.Lock()
        self._detect_lock = threading.Lock()   # (one look for the programs at a time: another waits for its answer)

    # Settings ----------------------------------------------------------------------------------------

    def prefs(self) -> dict:
        p = dict(self._get() or {})
        out = {k: p.get(k, v) for k, v in PREFS.items()}
        out["agentChatLevel"] = levels.valid(out["agentChatLevel"])
        # (the top level only with the person's yes on record, however the setting came to say it)
        if out["agentChatLevel"] == levels.CONFIRM and out.get("agentChatConfirmed") is not True:
            out["agentChatLevel"] = levels.DEFAULT
        if not isinstance(out["agentChatCustom"], dict):
            out["agentChatCustom"] = dict(PREFS["agentChatCustom"])
        if not isinstance(out["agentChatPaths"], dict):
            out["agentChatPaths"] = {}
        if not isinstance(out["agentChatModels"], dict):
            out["agentChatModels"] = {}
        return out

    # Model and effort --------------------------------------------------------------------------------

    def choice(self, agent: str) -> dict:
        """{"model", "effort", "typed"} for an agent, as remembered; anything stored that can't be
        passed (an edited settings file) is read as Default."""
        c = self.prefs()["agentChatModels"].get(agent or "")
        c = c if isinstance(c, dict) else {}
        try:
            model = models.check_model(c.get("model") or "")
        except ValueError:
            model = ""
        try:
            effort = models.check_effort(agent, c.get("effort") or "")
        except ValueError:
            effort = ""
        typed = []
        for t in c.get("typed") if isinstance(c.get("typed"), list) else []:
            if not isinstance(t, str):
                continue
            try:
                t = models.check_model(t)
            except ValueError:
                continue
            if t and t not in typed:
                typed.append(t)
        return {"model": model, "effort": effort, "typed": typed[:models.TYPED_KEEP]}

    def provider(self, agent: str) -> providers.Provider:
        """The provider for an agent ("claude", "codex", "gemini", "custom"), with the custom command
        and the model and effort the person chose for it on the AI agents tab: what every run of
        an installed agent should use, the chat's and an app's one-shot runs (Ask, Organise)."""
        c = self.choice(agent)
        return providers.make(agent, self._custom() if agent == "custom" else None, model=c["model"], effort=c["effort"])

    def _choices(self) -> dict:
        return {pid: self._describe(pid) for pid in providers.ORDER}

    def _describe(self, agent: str) -> dict:
        """The menus for an agent, with what its Default means now (read from its own settings, for
        the folder the panel last named: defaults.py; nothing run, nothing written)."""
        c = self.choice(agent)
        return models.describe(agent, c, defaults.resolve(agent, c["model"], folder=self._where, home=self.home,
                                                          env=find.program_env(None, shell=False)))

    def _choice_words(self, agent: str, model: str, effort: str) -> str:
        """"Opus, High effort", or "its own model" for Default."""
        name = models.model_name(agent, model)
        what = name or _("its own model")
        if effort:
            return _("{model}, {effort} effort", model=what, effort=models.effort_name(agent, effort))
        return what

    def _set_choice(self, ch: dict) -> dict:
        """A model/effort change (ValueError, plain words, if it can't be passed); what it means for a
        conversation under way."""
        agent = str(ch.get("agent") or "") or self._chosen(self.detect())
        if agent not in providers.ORDER:
            raise ValueError(_("There's no agent by that name."))
        now = self.choice(agent)
        model = models.check_model(ch["model"]) if "model" in ch else now["model"]
        effort = models.check_effort(agent, ch["effort"]) if "effort" in ch else now["effort"]
        typed = list(now["typed"])
        if model and model not in models.known(agent):
            typed = [model] + [t for t in typed if t != model]
        all_ = dict(self.prefs()["agentChatModels"])
        all_[agent] = {"model": model, "effort": effort, "typed": typed[:models.TYPED_KEEP]}
        self._set({"agentChatModels": all_})
        name = providers.make(agent, self._custom() if agent == "custom" else None).name
        what = self._choice_words(agent, model, effort)
        midway = models.MIDWAY.get(agent, "new")
        words = (_("{name} uses {what} from your next message, in this conversation.", name=name, what=what) if midway == "next"
                 else _("Your next message starts a new conversation with {name}, using {what}.", name=name, what=what))
        return {"agent": agent, "midway": midway, "words": words}

    def _custom(self) -> dict:
        c = self.prefs()["agentChatCustom"]
        return {"name": str(c.get("name") or "").strip(), "command": str(c.get("command") or "").strip()}

    def detect(self, refresh: bool = False) -> dict[str, dict]:
        """{id: {id, name, found, path, version, url, how}} for every agent, custom included. The
        login shell's PATH (once, 6 s at most) and each program's `--version`: run it off the app's
        own thread (start_detect), as the Gate does at the app's start."""
        with self._lock:
            if self._found is not None and not refresh:
                return self._found
        with self._detect_lock:
            # (another look finished while this one waited: its answer, unless asked to look again)
            with self._lock:
                if self._found is not None and not refresh:
                    return self._found
            return self._look()

    def _look(self) -> dict[str, dict]:
        paths = self.prefs()["agentChatPaths"]
        found: dict[str, dict] = {}
        for pid in providers.ORDER:
            if pid == "custom":
                c = self._custom()
                if not c["command"]:
                    found[pid] = {**providers.Custom().info(), "found": False, "path": "", "version": "", "configured": False}
                    continue
                prov = providers.make("custom", c)
                path = find.find(prov.program, override=prov.program if os.path.isabs(os.path.expanduser(prov.program)) else None,
                                 search=self.search, shell=self.shell) if prov.program else None
                found[pid] = {**prov.info(), "found": bool(path), "path": path or "", "version": "", "configured": True}
                continue
            prov = providers.make(pid)
            path = find.find(prov.program, override=paths.get(pid) or None, search=self.search, shell=self.shell)
            ver = find.version(path, env=find.program_env(path, shell=self.shell)) if path else ""
            found[pid] = {**prov.info(), "found": bool(path), "path": path or "", "version": ver, "override": paths.get(pid) or ""}
        with self._lock:
            self._found = found
        return found

    def detecting(self) -> bool:
        """Whether the programs haven't been found yet (none looked for, or a look under way)."""
        with self._lock:
            return self._found is None

    def start_detect(self, wait: bool = False) -> None:
        """Look for the programs in a thread of its own, unless they're found or being looked for
        (wait=True: in this thread, the caller's own background one)."""
        if not self.detecting() or self._detect_lock.locked():
            return
        if wait:
            self.detect()
        else:
            threading.Thread(target=self._detect_quietly, name="agentchat-detect", daemon=True).start()

    def _detect_quietly(self) -> None:
        try:
            self.detect()
        except Exception:   # noqa: BLE001 (asked again by the panel)
            pass

    def _looking(self) -> dict:
        """The state while the programs are still being looked for: none found yet, "detecting"."""
        p = self.prefs()
        agents = [{**(providers.Custom().info() if pid == "custom" else providers.make(pid).info()), "found": False, "path": "", "version": ""}
                  for pid in providers.ORDER]
        level = levels.valid(p["agentChatLevel"])
        return {"on": True, "app": self.app, "detecting": True, "agents": agents, "agent": "", "level": level,
                "levels": levels.describe(None), "confirmed": bool(p["agentChatConfirmed"]), "confirmWords": levels.confirm_words(),
                "note": "", "effective": level, "asks": False, "custom": self._custom(),
                "customContract": _(providers.CUSTOM_CONTRACT), "paths": p["agentChatPaths"],
                "choice": None, "choices": self._choices()}

    def _chosen(self, found: dict) -> str:
        want = self.prefs()["agentChatAgent"]
        if want in found and found[want]["found"]:
            return want
        for pid in providers.ORDER:
            if found[pid]["found"]:
                return pid
        return ""

    def state(self) -> dict:
        found = self.detect()
        p = self.prefs()
        agent = self._chosen(found)
        # (a level this agent can't honour is shown, and sent, as the nearest safer one it can)
        level = levels.usable(agent, p["agentChatLevel"])
        plan = levels.plan(agent, level) if agent else {"note": "", "effective": level, "asks": False}
        dropped = self._dropped(agent, p["agentChatLevel"], found)
        return {"on": True, "app": self.app, "detecting": False, "agents": [found[k] for k in providers.ORDER], "agent": agent, "level": level,
                "levels": levels.describe(agent), "confirmed": bool(p["agentChatConfirmed"]), "confirmWords": levels.confirm_words(),
                "note": plan["note"], "effective": plan["effective"], "asks": plan["asks"], **({"dropped": dropped} if dropped else {}),
                "custom": self._custom(), "customContract": _(providers.CUSTOM_CONTRACT),
                "paths": p["agentChatPaths"], "choice": self._describe(agent) if agent else None,
                "choices": self._choices()}

    def settings(self, changes: dict) -> dict:
        ch = changes or {}
        out: dict = {}
        changed = None
        if isinstance(ch.get("choice"), dict):
            changed = self._set_choice(ch["choice"])   # (ValueError: said as the answer's error)
        if "level" in ch:
            lv = levels.valid(ch["level"])
            if lv == levels.CONFIRM and not self.prefs()["agentChatConfirmed"]:
                if not ch.get("confirm"):
                    return {**self.state(), "needsConfirm": True, "words": levels.confirm_words()}
                out["agentChatConfirmed"] = True
            out["agentChatLevel"] = lv
        if "agent" in ch:
            if ch["agent"] not in (*providers.ORDER, ""):
                return {"error": _("There's no agent by that name.")}
            out["agentChatAgent"] = ch["agent"]
        refresh = False
        if "custom" in ch and isinstance(ch["custom"], dict):
            out["agentChatCustom"] = {"name": str(ch["custom"].get("name", ""))[:60].strip(),
                                      "command": str(ch["custom"].get("command", ""))[:2000].strip()}
            refresh = True
        if "paths" in ch and isinstance(ch["paths"], dict):
            paths = dict(self.prefs()["agentChatPaths"])
            for k, v in ch["paths"].items():
                if k in ("claude", "codex", "gemini"):
                    v = str(v or "").strip()
                    if v:
                        paths[k] = v
                    else:
                        paths.pop(k, None)
            out["agentChatPaths"] = paths
            refresh = True
        if out:
            self._set(out)
        if refresh:
            self.detect(refresh=True)
        # (the agent chosen now can't honour the level: the nearest safer one it can is kept instead,
        # and the panel says so once)
        found = self.detect()
        agent, was = self._chosen(found), self.prefs()["agentChatLevel"]
        dropped = self._dropped(agent, was, found)
        extra = {"changed": changed} if changed else {}
        if dropped:
            self._set({"agentChatLevel": levels.usable(agent, was)})
            return {**self.state(), "dropped": dropped, **extra}
        return {**self.state(), **extra}

    def _dropped(self, agent: str, level: str, found: dict) -> str:
        """Why the level is moved down for this agent ("" when it can honour it)."""
        if not agent or levels.usable(agent, level) == levels.valid(level):
            return ""
        why = levels.unavailable(agent).get(levels.valid(level)) or _("{name} can't work at that level", name=found.get(agent, {}).get("name", agent))
        return levels.dropped_words(why, levels.usable(agent, level))

    # Conversations -----------------------------------------------------------------------------------

    def _conversation(self, cid) -> Conversation:
        c = self.conversations.get(cid or "")
        if c is None:
            raise LookupError(_("That conversation isn't here any more: start a new one."))
        return c

    def _folder(self, context: dict) -> str:
        """The folder the context names (the document's own when only its path is given). Never
        silently another: none, one that isn't there, or a whole disk ("/", "C:\\") is refused."""
        folder = context.get("folder") or (os.path.dirname(str(context["path"])) if context.get("path") else "")
        folder = os.path.expanduser(str(folder or ""))
        if not folder or not os.path.isabs(folder) or not os.path.isdir(folder):
            raise ValueError(_(NO_FOLDER))
        folder = os.path.normpath(folder)
        if os.path.dirname(folder) == folder:
            raise ValueError(_(ROOT_FOLDER))
        return folder

    def preface(self, conv: Conversation, context: dict) -> str:
        """What the person has open, said at the top of a message when it changed since the last."""
        bits = []   # (said to the agent: English)
        app = context.get("app") or self.app
        if context.get("path"):
            bits.append(f"In {app}, the open document is {context['path']}." if app else f"The open document is {context['path']}.")
        sel = str(context.get("selection") or "")
        if sel.strip():
            if len(sel) > SELECTION_MAX:
                sel = sel[:SELECTION_MAX] + "…"
            heading = " ".join(str(context.get("selectionHeading") or "").split())[:80].rstrip(": ") or "The selected text there"   # i18n-ignore (to the agent)
            bits.append(f"{heading}:\n<<<\n{sel}\n>>>")
        said = "\n".join(bits)
        if said == (conv.said_context or "") or not said:
            return ""
        conv.said_context = said
        return f"[{said}]"

    def send(self, payload: dict) -> dict:
        text = str(payload.get("text") or "").strip()
        if not text:
            return {"error": _("Write a message first.")}
        context = payload.get("context") if isinstance(payload.get("context"), dict) else {}
        found = self.detect()
        agent = self._chosen(found)
        if not agent:
            return {"error": _("No agent program was found on this computer: see Settings ▸ AI agents.")}
        conv = self.conversations.get(payload.get("conversation") or "")
        # (no folder in the context: the conversation's own; none at all: refused, never the home folder)
        try:
            folder = self._folder(context) if (context.get("folder") or context.get("path") or conv is None) else conv.cwd
        except ValueError as exc:
            return {"error": str(exc)}
        choice = self.choice(agent)
        same = conv is not None and conv.provider.id == agent and os.path.normcase(conv.cwd) == os.path.normcase(folder)
        rechosen = same and (conv.provider.model, conv.provider.effort) != (choice["model"], choice["effort"])
        # (a new model or effort: the same conversation carries on with it where the program allows
        # that (models.MIDWAY "next"), otherwise a new conversation, as the panel said when it changed)
        if rechosen and models.MIDWAY.get(agent) == "next" and not conv.running:
            conv.provider.model, conv.provider.effort = choice["model"], choice["effort"]
            conv.add({"kind": "note", "words": _("From this message: {what}.", what=self._choice_words(agent, choice["model"], choice["effort"])),
                      "model": choice["model"], "effort": choice["effort"]})
            rechosen = False
        fresh = False
        if not same or rechosen:
            if conv is not None and conv.running:
                return {"error": _("{name} is still working: press Stop first, or wait.", name=conv.provider.name)}
            fresh = True
            prov = self.provider(agent)
            if self.extra_args is not None and agent != "custom":
                try:
                    prov.extra_args = tuple(str(a) for a in (self.extra_args(agent, folder) or ()))
                except Exception:   # noqa: BLE001 (the app's extra: left out, the chat still works)
                    prov.extra_args = ()
            path = found[agent]["path"]
            if not path:
                return {"error": _("{name} couldn't be found.", name=prov.name)}
            conv = Conversation(prov, path, folder, env=find.program_env(path, shell=self.shell,
                                extra={"LABAPP_AGENT_APP": self.app, "LABAPP_AGENT_FOLDER": folder}),
                                on_turn_end=self._turn_ended)
            self._keep(conv)
            plan = levels.plan(agent, self.prefs()["agentChatLevel"])
            conv.add({"kind": "start", "agent": agent, "agentName": prov.name, "cwd": folder, "level": plan["level"],
                      "model": prov.model, "effort": prov.effort, "modelName": models.model_name(agent, prov.model),
                      "effortName": models.effort_name(agent, prov.effort),
                      **models.default_names(agent, defaults.resolve(agent, prov.model, folder=folder, env=conv.env, home=self.home))})
            if os.path.normcase(os.path.normpath(folder)) == os.path.normcase(os.path.normpath(self.home)):
                conv.add({"kind": "note", "words": _(HOME_NOTE)})   # (the document's own folder, but said)
        # (never at a level the agent can't honour: the nearest safer one it can, as the panel shows)
        level = levels.usable(conv.provider.id, self.prefs()["agentChatLevel"])
        try:
            conv.send(text, level, self.preface(conv, context))
        except Busy as exc:
            return {"error": str(exc)}
        # (the activity list is a record, kept in English as archive's own entries are)
        self._log(conv.provider.name, "sent", f"A message was sent to {conv.provider.name} (in “{os.path.basename(folder) or folder}”, "
                                              f"{levels.WORDS[level]['name']})", app=self.app, level=level)
        # (a new conversation's events are numbered from 1: all of them, whatever the panel had seen)
        return conv.progress(0 if fresh else (payload.get("after") or 0))

    def _keep(self, conv: Conversation) -> None:
        self.conversations[conv.id] = conv
        idle = [c for c in sorted(self.conversations.values(), key=lambda c: c.started) if not c.running]
        for old in idle[:-KEEP_CONVERSATIONS] if len(self.conversations) > KEEP_CONVERSATIONS else []:
            self.conversations.pop(old.id, None)

    def _turn_ended(self, conv: Conversation, outcome: str, turn) -> None:
        n, m = turn.counts["commands"], turn.counts["changes"]
        if n or m:
            parts = ([f"ran {n} command{'s' if n != 1 else ''}"] if n else []) + ([f"changed files {m} time{'s' if m != 1 else ''}"] if m else [])
            self._log(conv.provider.name, "changed", f"{conv.provider.name} {' and '.join(parts)} (in “{os.path.basename(conv.cwd)}”)",
                      app=self.app, commands=n, changes=m)

    def _log(self, who: str, kind: str, words: str, **kw) -> None:
        if self.activity is not None:
            self.activity.add(who, kind, words, **kw)

    def answer(self, payload: dict) -> dict:
        conv = self._conversation(payload.get("conversation"))
        ask = conv.asks.get(payload.get("ask") or "")
        allow = bool(payload.get("allow"))
        ok = conv.answer(payload.get("ask") or "", allow)
        if ask is not None:
            self._log(conv.provider.name, "changed" if allow else "refused",
                      f"You {'allowed' if allow else 'refused'}: {ask.get('words', '')}", app=self.app, tool=ask.get("tool", ""))
        return {**conv.progress(payload.get("after") or 0), "answered": ok}

    def stop(self, payload: dict) -> dict:
        conv = self._conversation(payload.get("conversation"))
        conv.stop()
        return conv.progress(payload.get("after") or 0)

    def new(self, payload: dict) -> dict:
        conv = self.conversations.pop(payload.get("conversation") or "", None)
        if conv is not None:
            conv.stop()
        return {"conversation": None, "ok": True}

    def shutdown(self) -> None:
        """App quit (or the switch turned off): every running turn stopped, at once."""
        for conv in list(self.conversations.values()):
            conv.stop(wait=True)

    # The one entry point -----------------------------------------------------------------------------

    def handle(self, action: str, payload: dict | None = None) -> dict:
        payload = payload if isinstance(payload, dict) else {}
        if action in ("state", "detect", "settings") and isinstance(payload.get("context"), dict):
            # (the folder the agent would work in: its project settings, for what "Default" means)
            try:
                self._where = self._folder(payload["context"])
            except (ValueError, KeyError, TypeError):
                self._where = None
        try:
            if action == "state":
                if payload.get("wait") is False and self.detecting():
                    self.start_detect()
                    return self._looking()
                return self.state()
            if action == "detect":
                self.detect(refresh=bool(payload.get("refresh", True)))
                return self.state()
            if action == "settings":
                return self.settings(payload)
            if action == "send":
                return self.send(payload)
            if action == "progress":
                return self._conversation(payload.get("conversation")).progress(payload.get("after") or 0)
            if action == "answer":
                return self.answer(payload)
            if action == "stop":
                return self.stop(payload)
            if action == "new":
                return self.new(payload)
            if action == "activity":
                return {"entries": self.activity.list(int(payload.get("limit") or 200)) if self.activity else []}
            return {"error": f"Unknown action {action!r}"}
        except LookupError as exc:
            return {"error": str(exc).strip("'\""), "gone": True}
        except (ValueError, OSError) as exc:
            return {"error": str(exc)}
