"""How much an agent may do on its own: four levels in plain words, and what each means for each
agent program, in its own flags.

    look   Look only                          reads and answers; changes nothing, runs nothing
    ask    Ask me first (the default)         asks before it changes a file or runs a command
    edit   Edit files, ask before commands    changes files in the folder itself; asks before commands
    auto   Work on its own                    does what it decides without asking (confirmed once)

Where a program can't put its question to the app (Codex and Gemini CLI run without a person to
ask when started in the background), the level falls to the nearest safer thing that program can
do, and `note` says so in the panel: nothing is ever allowed that the level doesn't allow.

A provider may also declare a level it can't honour at all (UNAVAILABLE): Codex and Gemini CLI
can't ask before commands, so "edit" isn't offered for them. The panel greys that stop and the slider skips it; here,
`usable()` turns such a level into the nearest safer one the provider has, and `plan()` always does
that first, so a send at a level the provider can't honour runs at the safer one, never as asked.

    plan(provider_id, level) -> {"args": [...], "asks": bool, "note": "...", "effective": level, "level": level}
    usable(provider_id, level) -> the level itself, or the nearest safer one the provider has

Verified on this computer (Claude Code 2.1.337, 7 Dec 2026): the claude flags below, and that with
--permission-prompt-tool stdio a change is asked as a control_request (can_use_tool) answered on
stdin. Codex's and Gemini CLI's flags are from their documentation and source (not installed here):
docs/agents-tab-notes/PLAN.md says which.
"""
from __future__ import annotations

from ...i18n import N_, _

LEVELS = ("look", "ask", "edit", "auto")
DEFAULT = "ask"
CONFIRM = "auto"     # the level that needs the person's one-time yes

WORDS = {
    "look": {"name": N_("Look only"), "short": N_("Look only"), "desc": N_("Reads files and answers. Changes nothing and runs no commands.")},
    "ask": {"name": N_("Ask me first"), "short": N_("Ask first"), "desc": N_("Asks you before it changes a file or runs a command.")},
    "edit": {"name": N_("Edit files, ask before commands"), "short": N_("Edit files"),
             "desc": N_("Changes files in this folder by itself. Asks you before it runs a command.")},
    "auto": {"name": N_("Work on its own"), "short": N_("On its own"),
             "desc": N_("Changes files and runs commands without asking you. Only for work you would let it do unwatched.")},
}   # (English, as the activity list keeps it; describe() gives them in the language in use)

CONFIRM_WORDS = N_("“Work on its own” lets the agent change and delete files and run any command on this computer "
                   "without asking you first, with your account's access. Use it only for folders and work you "
                   "would let it do unwatched. You'll be asked this once.")   # (shown through _(): confirm_words())

# Claude Code: its permission modes; the app answers its questions (--permission-prompt-tool stdio)
_CLAUDE_READ_TOOLS = "Read,Glob,Grep"   # i18n-ignore (tool names)
CLAUDE = {
    "look": {"args": ["--permission-mode", "dontAsk", "--tools", _CLAUDE_READ_TOOLS, "--strict-mcp-config"], "asks": False,
             "note": ""},
    "ask": {"args": ["--permission-mode", "default", "--permission-prompt-tool", "stdio"], "asks": True, "note": ""},
    "edit": {"args": ["--permission-mode", "acceptEdits", "--permission-prompt-tool", "stdio"], "asks": True,
             "note": N_("Claude Code also makes folders and copies or moves files at this level without asking.")},
    "auto": {"args": ["--permission-mode", "bypassPermissions", "--permission-prompt-tool", "stdio"], "asks": True,
             "note": ""},
}

# Codex (codex exec): its sandbox; exec mode never stops to ask, so asking levels fall back, and
# "edit" (ask before commands) isn't offered at all (UNAVAILABLE)
CODEX = {
    "look": {"args": ["--sandbox", "read-only"], "asks": False, "note": ""},
    "ask": {"args": ["--sandbox", "read-only"], "asks": False, "effective": "look",
            "note": N_("Codex can't stop to ask you inside the app, so at this level it only looks: it changes nothing and runs nothing that writes.")},
    "auto": {"args": ["--sandbox", "danger-full-access"], "asks": False, "note": ""},
}

# Gemini CLI: its approval modes; run without a terminal, anything it would ask about is refused (its
# policy still lets through the commands it counts as safe, ones that only look), so asking levels
# fall back, and "edit" (ask before commands) isn't offered at all (UNAVAILABLE)
GEMINI = {
    "look": {"args": ["--approval-mode", "default"], "asks": False,
             "note": ""},
    "ask": {"args": ["--approval-mode", "default"], "asks": False, "effective": "look",
            "note": N_("Gemini CLI can't stop to ask you inside the app, so at this level it only looks: it changes no files, and anything it would ask you about is refused.")},
    "auto": {"args": ["--approval-mode", "yolo"], "asks": False,
             "note": N_("In a folder Gemini CLI doesn't trust (its own folder-trust setting), it falls back to refusing changes.")},
}

CUSTOM_NOTE = N_("The app can't limit what a custom command does: the level is passed to it as LABAPP_AGENT_LEVEL "
                 "for it to respect.")

TABLE = {"claude": CLAUDE, "codex": CODEX, "gemini": GEMINI}

# Levels a provider can't honour, with the reason the panel gives (greyed stop, its hover and focus
# words, read to screen readers). Each provider's table has no entry for these
UNAVAILABLE = {"codex": {"edit": N_("Codex can't ask before commands")},
               "gemini": {"edit": N_("Gemini CLI can't ask before commands")}}


def valid(level: str | None) -> str:
    return level if level in LEVELS else DEFAULT


def unavailable(provider: str | None) -> dict[str, str]:
    """{level: why not} for the levels this provider can't honour (none for most), in the language in use."""
    return {lv: _(why) for lv, why in UNAVAILABLE.get(provider or "", {}).items()}


def usable(provider: str | None, level: str | None) -> str:
    """The level, or, when the provider can't honour it, the nearest safer level it can (never a
    less safe one: "look" is always there)."""
    level = valid(level)
    off = UNAVAILABLE.get(provider or "", {})
    i = LEVELS.index(level)
    while LEVELS[i] in off and i > 0:
        i -= 1
    return LEVELS[i]


def plan(provider: str, level: str | None) -> dict:
    """What a level means for a provider: its flags, whether the app will be asked, a note for the panel.
    A level the provider can't honour is planned as the nearest safer one (usable())."""
    level = usable(provider, level)
    if provider not in TABLE:
        return {"args": [], "asks": False, "note": _(CUSTOM_NOTE), "effective": level, "level": level}
    p = TABLE[provider][level]
    note = p.get("note", "")
    return {"args": list(p["args"]), "asks": p["asks"], "note": _(note) if note else "", "effective": p.get("effective", level), "level": level}


def dropped_words(reason: str, level: str) -> str:
    """What the panel says when the level was moved down for an agent that can't honour it."""
    return _("{reason}, so it's set to “{level}”.", reason=reason, level=_(WORDS[level]["name"]))


def confirm_words() -> str:
    """The one-time question for the top level, in the language in use."""
    return _(CONFIRM_WORDS)


def describe(provider: str | None = None) -> list[dict]:
    """The levels for the panel's slider, in order; for a provider, those it can't honour carry
    "unavailable": the reason."""
    off = UNAVAILABLE.get(provider or "", {})
    return [{"id": lv, **{k: _(v) for k, v in WORDS[lv].items()}, "confirm": lv == CONFIRM,
             **({"unavailable": _(off[lv])} if lv in off else {})} for lv in LEVELS]
