"""The AI agents tab's switch and its one Api method, for prose, mosaic and archive. Small on purpose:
nothing here imports agent code. The chat itself (labapp.agents.cli) is imported on the first call
made while the switch is on (or Gate.start(), at the app's start), never while it's off.

The switch is the app's setting "agents", shown in each app's Settings ▸ AI agents (archive's uses
the same one). On by default since 8 Dec 2026 (it was off before): a fresh install shows the tab and
looks for the agent programs at once, in the background. Off: the page shows no tab and no menu
items and never mounts the panel; the one Api method answers only {"on": false}; nothing runs and
nothing of the chat is imported.

"Never set" and "set off" are told apart by a second setting, "agentsChosen": True once the person
turned the switch themselves (chosen(changes), for the app's prefs_set). settle(prefs, saved), where
the app reads its settings file, gives a switch never chosen the default (on), so a False some app
wrote along with every other setting while off was the default doesn't count as a choice; one the
person turned on, used and turned off before choices were recorded (agentChat* settings changed, or
an activity list) stays off.

    from ._labapp import agentchat

    class Api(..., agentchat.AgentChatApi):
        def __init__(self, ...):
            ...
            self._agentchat_gate = agentchat.Gate(self.prefs_get, self.prefs_set, app="prose", folder=SETTINGS_DIR)

        def quit(self):                       (and wherever the app closes)
            self._agentchat_gate.shutdown()

    page: rpc("agentchat", action, payload)   (labapp/web/agentchat.js's call)

prefs_get() -> the app's settings (a dict); prefs_set(changes) saves some of them. folder is the
app's settings folder: the activity list goes in <folder>/agents/activity.jsonl (archive's).
"""
from __future__ import annotations

import os
import threading

from .i18n import N_, _

KEY = "agents"
CHOSEN = "agentsChosen"
# The settings the tab uses, with their defaults (the app adds them to its own defaults)
PREFS = {
    KEY: True,                         # the one switch: Settings ▸ AI agents (on by default since 8 Dec 2026)
    CHOSEN: False,                     # the person set the switch themselves (so a False is theirs)
    "agentChatAgent": "",              # "claude", "codex", "gemini", "custom" ("": the first one found)
    "agentChatLevel": "ask",           # "look", "ask", "edit", "auto"
    "agentChatConfirmed": False,       # the person said yes to "Work on its own" once
    "agentChatCustom": {"name": "", "command": ""},
    "agentChatPaths": {},              # {"claude": "/path/to/claude", ...}: where Settings says each is
    "agentChatModels": {},             # {"claude": {"model": "opus", "effort": "high", "typed": [...]}, ...}: "" = the program's own
}
OFF_WORDS = N_("AI agents are off. They can be turned on in Settings ▸ AI agents.")   # (shown through _())


def is_on(prefs: dict | None) -> bool:
    return bool((prefs or {}).get(KEY, PREFS[KEY]))


def chosen(changes: dict) -> dict:
    """The changes an app is about to save: the switch among them (the person's own, from Settings)
    marked as chosen, so the next start keeps it whatever the default."""
    if isinstance(changes, dict) and KEY in changes and CHOSEN not in changes:
        return {**changes, CHOSEN: True}
    return changes


_USED_KEYS = ("agentChatAgent", "agentChatLevel", "agentChatConfirmed", "agentChatCustom", "agentChatPaths", "agentChatModels")


def _used(saved: dict, folder: str | None) -> bool:
    """Whether the person ever used the tab: one of its settings changed from the default, or its
    activity list (a message was sent)."""
    if any(k in saved and saved[k] != PREFS[k] for k in _USED_KEYS):
        return True
    return bool(folder) and os.path.exists(os.path.join(folder, "agents", "activity.jsonl"))


def settle(prefs: dict, saved: dict | None, folder: str | None = None) -> dict:
    """The switch as the app reads its settings: prefs is the defaults updated by saved (the file's
    own dict), changed in place and returned. A switch the person chose is kept; one never chosen is
    the default (on), unless the file says off and the tab was used (turned on, used, turned off
    before choices were recorded): then off, marked chosen from now on."""
    saved = saved if isinstance(saved, dict) else {}
    if saved.get(CHOSEN) is True:
        prefs[KEY] = bool(saved.get(KEY, PREFS[KEY]))
        prefs[CHOSEN] = True
    elif saved.get(KEY) is False and _used(saved, folder):
        prefs[KEY] = False
        prefs[CHOSEN] = True
    else:
        prefs[KEY] = PREFS[KEY]
        prefs[CHOSEN] = False
    return prefs


def settled(prefs: dict, saved: dict | None) -> dict:
    """What to write back to the settings file after settle(), so its reading of an old file holds at
    every later start (the tab used from now on mustn't turn an old "off" into a choice): the file's
    "agents": false from before choices were recorded, replaced by what settle() made of it. {} when
    the file needs nothing (a choice recorded, the switch never saved, or saved on)."""
    saved = saved if isinstance(saved, dict) else {}
    if saved.get(KEY) is False and saved.get(CHOSEN) is not True:
        return {KEY: bool(prefs.get(KEY, PREFS[KEY])), CHOSEN: bool(prefs.get(CHOSEN))}
    return {}


class Gate:
    """The switch in front of the chat: off, it answers only that it's off and imports nothing."""

    def __init__(self, prefs_get, prefs_set, app: str = "", folder: str | None = None, **service_options):
        self._get = prefs_get
        self._set = prefs_set
        self.app = app
        self.folder = folder
        self._options = service_options
        self._service = None
        self._lock = threading.Lock()

    def on(self) -> bool:
        try:
            return is_on(self._get())
        except Exception:   # noqa: BLE001 (unreadable settings: off)
            return False

    @property
    def service(self):
        """The chat service (made, and its code imported, only when first needed while on)."""
        with self._lock:
            if self._service is None:
                from .agents.cli.service import ChatService
                self._service = ChatService(self._get, self._set, app=self.app, folder=self.folder, **self._options)
            return self._service

    def handle(self, action: str, payload: dict | None = None) -> dict:
        if not self.on():
            self.shutdown()
            return {"on": False} if action == "state" else {"on": False, "error": _(OFF_WORDS)}
        return self.service.handle(action, payload)

    def start(self) -> bool:
        """The app's start (and the switch turned on): while on, the chat's code imported and the
        agent programs looked for, in the background (the login shell's PATH can take seconds: never
        on the app's own thread, never holding up its window). Only lookups (`--version`); nothing is
        sent anywhere and no agent runs until a message is sent. Off: nothing. True when started."""
        if not self.on():
            return False

        def look():
            try:
                self.service.start_detect(wait=True)
            except Exception:   # noqa: BLE001 (the panel looks again when it asks)
                pass

        threading.Thread(target=look, name="agentchat-detect", daemon=True).start()
        return True

    def switched(self, on: bool) -> None:
        """The app turned the switch (off: every running agent stopped now; on: the programs looked
        for in the background)."""
        if not on:
            self.shutdown()
        else:
            self.start()

    def shutdown(self) -> None:
        """App quit, or the switch off: every running agent stopped (nothing imported if none ran)."""
        with self._lock:
            svc, self._service = self._service, None
        if svc is not None:
            svc.shutdown()


class AgentChatApi:
    """The one method the page calls: agentchat(action, payload). The app sets self._agentchat_gate."""

    def agentchat(self, action: str, payload: dict | None = None) -> dict:
        gate = getattr(self, "_agentchat_gate", None)
        if gate is None:
            return {"on": False} if action == "state" else {"on": False, "error": _(OFF_WORDS)}
        return gate.handle(action, payload)
