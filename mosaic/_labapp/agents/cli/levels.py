"""How much an agent may do on its own: four levels in plain words, and what each means for each
agent program, in its own flags.

    look   Look only                          reads and answers; changes nothing, runs nothing
    ask    Ask me first (the default)         asks before it changes a file or runs a command
    edit   Edit files, ask before commands    changes files in the folder itself; asks before commands
    auto   Work on its own                    does what it decides without asking (confirmed once)

Where a program can't put its question to the app (Codex and Gemini CLI run without a person to
ask when started in the background), the level falls to the nearest safer thing that program can
do, and `note` says so in the panel: nothing is ever allowed that the level doesn't allow, apart
from Codex at "edit", which runs commands itself, but only inside the folder's sandbox with no
internet (see NOTES; the owner may prefer "look" there).

    plan(provider_id, level) -> {"args": [...], "asks": bool, "note": "...", "effective": level}

Verified on this computer (Claude Code 2.1.337, 7 Dec 2026): the claude flags below, and that with
--permission-prompt-tool stdio a change is asked as a control_request (can_use_tool) answered on
stdin. Codex's and Gemini CLI's flags are from their documentation and source (not installed here):
docs/agents-tab-notes/PLAN.md says which.
"""
from __future__ import annotations

LEVELS = ("look", "ask", "edit", "auto")
DEFAULT = "ask"
CONFIRM = "auto"     # the level that needs the person's one-time yes

WORDS = {
    "look": {"name": "Look only", "short": "Look only", "desc": "Reads files and answers. Changes nothing and runs no commands."},
    "ask": {"name": "Ask me first", "short": "Ask first", "desc": "Asks you before it changes a file or runs a command."},
    "edit": {"name": "Edit files, ask before commands", "short": "Edit files", "desc": "Changes files in this folder by itself. Asks you before it runs a command."},
    "auto": {"name": "Work on its own", "short": "On its own", "desc": "Changes files and runs commands without asking you. Only for work you would let it do unwatched."},
}

CONFIRM_WORDS = ("“Work on its own” lets the agent change and delete files and run any command on this computer "
                 "without asking you first, with your account's access. Use it only for folders and work you "
                 "would let it do unwatched. You'll be asked this once.")

# Claude Code: its permission modes; the app answers its questions (--permission-prompt-tool stdio)
_CLAUDE_READ_TOOLS = "Read,Glob,Grep"
CLAUDE = {
    "look": {"args": ["--permission-mode", "dontAsk", "--tools", _CLAUDE_READ_TOOLS, "--strict-mcp-config"], "asks": False,
             "note": ""},
    "ask": {"args": ["--permission-mode", "default", "--permission-prompt-tool", "stdio"], "asks": True, "note": ""},
    "edit": {"args": ["--permission-mode", "acceptEdits", "--permission-prompt-tool", "stdio"], "asks": True,
             "note": "Claude Code also makes folders and copies or moves files at this level without asking."},
    "auto": {"args": ["--permission-mode", "bypassPermissions", "--permission-prompt-tool", "stdio"], "asks": True,
             "note": ""},
}

# Codex (codex exec): its sandbox; exec mode never stops to ask, so asking levels fall back
CODEX = {
    "look": {"args": ["--sandbox", "read-only"], "asks": False, "note": ""},
    "ask": {"args": ["--sandbox", "read-only"], "asks": False, "effective": "look",
            "note": "Codex can't stop to ask you inside the app, so at this level it only looks: it changes nothing and runs nothing that writes."},
    "edit": {"args": ["--sandbox", "workspace-write"], "asks": False,
             "note": "Codex can't stop to ask you inside the app: at this level it edits files and runs commands by itself, "
                     "but only inside this folder and without the internet (its sandbox)."},
    "auto": {"args": ["--sandbox", "danger-full-access"], "asks": False, "note": ""},
}

# Gemini CLI: its approval modes; run without a terminal, anything it would ask about is refused (its
# policy still lets through the commands it counts as safe, ones that only look)
GEMINI = {
    "look": {"args": ["--approval-mode", "default"], "asks": False,
             "note": ""},
    "ask": {"args": ["--approval-mode", "default"], "asks": False, "effective": "look",
            "note": "Gemini CLI can't stop to ask you inside the app, so at this level anything it would ask about is refused: it only looks."},
    "edit": {"args": ["--approval-mode", "auto_edit"], "asks": False,
             "note": "Gemini CLI can't ask you before a command inside the app: it edits files, and runs only commands it counts as safe (ones that only look)."},
    "auto": {"args": ["--approval-mode", "yolo"], "asks": False,
             "note": "In a folder Gemini CLI doesn't trust (its own folder-trust setting), it falls back to refusing changes."},
}

CUSTOM_NOTE = ("The app can't limit what a custom command does: the level is passed to it as LABAPP_AGENT_LEVEL "
               "for it to respect.")

TABLE = {"claude": CLAUDE, "codex": CODEX, "gemini": GEMINI}


def valid(level: str | None) -> str:
    return level if level in LEVELS else DEFAULT


def plan(provider: str, level: str | None) -> dict:
    """What a level means for a provider: its flags, whether the app will be asked, a note for the panel."""
    level = valid(level)
    if provider not in TABLE:
        return {"args": [], "asks": False, "note": CUSTOM_NOTE, "effective": level, "level": level}
    p = TABLE[provider][level]
    return {"args": list(p["args"]), "asks": p["asks"], "note": p.get("note", ""), "effective": p.get("effective", level), "level": level}


def describe() -> list[dict]:
    """The levels for the panel's slider, in order."""
    return [{"id": lv, **WORDS[lv], "confirm": lv == CONFIRM} for lv in LEVELS]
