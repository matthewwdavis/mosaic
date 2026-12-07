"""The AI agents tab's switch and its one Api method, for prose, mosaic and archive. Small on purpose:
nothing here imports agent code. The chat itself (labapp.agents.cli) is imported on the first call
made while the switch is on, never before.

The switch is the app's setting "agents" (False by default; archive's Settings ▸ AI agents uses the
same one), shown in each app's Settings ▸ AI agents. Off: the page shows no tab and no menu items
and never mounts the panel; the one Api method answers only {"on": false}; nothing runs.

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

import threading

KEY = "agents"
# The settings the tab uses, with their defaults (the app adds them to its own defaults)
PREFS = {
    KEY: False,                        # the one switch: Settings ▸ AI agents
    "agentChatAgent": "",              # "claude", "codex", "gemini", "custom" ("": the first one found)
    "agentChatLevel": "ask",           # "look", "ask", "edit", "auto"
    "agentChatConfirmed": False,       # the person said yes to "Work on its own" once
    "agentChatCustom": {"name": "", "command": ""},
    "agentChatPaths": {},              # {"claude": "/path/to/claude", ...}: where Settings says each is
}
OFF_WORDS = "AI agents are off. They can be turned on in Settings ▸ AI agents."


def is_on(prefs: dict | None) -> bool:
    return bool((prefs or {}).get(KEY, False))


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
            return {"on": False} if action == "state" else {"on": False, "error": OFF_WORDS}
        return self.service.handle(action, payload)

    def switched(self, on: bool) -> None:
        """The app turned the switch (off: every running agent stopped now)."""
        if not on:
            self.shutdown()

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
            return {"on": False} if action == "state" else {"on": False, "error": OFF_WORDS}
        return gate.handle(action, payload)
