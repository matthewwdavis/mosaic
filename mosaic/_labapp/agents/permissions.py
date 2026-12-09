"""The person's choices about agents, per app, and what follows from them.

Settings (the app keeps them in its own settings file, with these defaults):

    agents            False      the one switch, Settings ▸ AI agents ▸ "Use agent features"
    agentChanges      "propose"  what an agent may change: "off" (read only), "propose" (suggestions the
                                 person approves), "apply" (changes made at once, each one undoable)
    agentReads        "details"  what an agent may read: "details" (titles, authors, journal, year,
                                 abstracts), "notes" (also the person's notes and labels), "pdf" (also
                                 the text of PDFs)
    assistantProvider "anthropic"   the built-in assistant's provider
    assistantModel    ""         its model ("" : the provider's default)

Stricter rules, whatever the settings: in a shared library (or, in prose, unpublished work) an
agent's changes are always proposals, and reading notes or PDF text asks the person each time.

    p = policy(prefs, shared=False)
    p.check_read("pdf")          raises Refused with a plain reason when not allowed
    p.asks("notes")              True: allowed only after the person says yes this time
    p.can_propose(), p.can_apply()
"""
from __future__ import annotations

from dataclasses import dataclass

from ..i18n import N_, _

CHANGES = ("off", "propose", "apply")
READS = ("details", "notes", "pdf")

DEFAULTS = {
    "agents": False,
    "agentChanges": "propose",
    "agentReads": "details",
    "assistantProvider": "anthropic",
    "assistantModel": "",
}

# What each read level covers, in words for the screen (an app may say it in its own terms). English,
# as agents are told it; the window's copy goes through _() (words_for_window())
READ_WORDS = {
    "details": N_("titles, authors, journal, year and abstracts"),
    "notes": N_("titles, authors, journal, year, abstracts, your notes and labels"),
    "pdf": N_("titles, authors, journal, year, abstracts, your notes and labels, and the text of PDFs"),
}
CHANGE_WORDS = {
    "off": N_("only read (no changes, no suggestions)"),
    "propose": N_("suggest changes for you to approve"),
    "apply": N_("make changes, each one undoable"),
}


def words_for_window() -> dict:
    """{"changeWords", "readWords"}: READ_WORDS and CHANGE_WORDS in the language in use, for the window."""
    return {"changeWords": {k: _(v) for k, v in CHANGE_WORDS.items()}, "readWords": {k: _(v) for k, v in READ_WORDS.items()}}


class Refused(Exception):
    """An agent asked for something the person's settings don't allow: the reason, in plain words.
    str(exc) is the English (what an agent is told); exc.words the same in the language in use (what
    the window shows), when the message was marked with N_() where it was raised."""

    def __init__(self, message: str = "", **values):
        super().__init__(_format_english(message, values))
        self.words = _(message, **values) if message else ""


def _format_english(message: str, values: dict) -> str:
    from ..i18n import format as icu
    return icu(message, values) if values else message


def level_at_least(have: str, want: str) -> bool:
    return READS.index(have if have in READS else "details") >= READS.index(want if want in READS else "details")


@dataclass
class Policy:
    on: bool
    changes: str
    reads: str
    shared: bool = False

    def check_on(self) -> None:
        if not self.on:
            raise Refused(N_("Agent features are off. They can be turned on in the app's Settings ▸ AI agents."))

    def may_read(self, level: str) -> bool:
        return self.on and level_at_least(self.reads, level)

    def check_read(self, level: str) -> None:
        self.check_on()
        if not self.may_read(level):
            if level == "notes":
                raise Refused(N_("Reading notes and labels isn't allowed. The person can allow it in Settings ▸ AI agents ▸ What agents may read."))
            if level == "pdf":
                raise Refused(N_("Reading the text of PDFs isn't allowed. The person can allow it in Settings ▸ AI agents ▸ What agents may read."))
            raise Refused(N_("Reading {what} isn't allowed. The person can allow it in Settings ▸ AI agents ▸ What agents may read."), what=level)

    def asks(self, level: str) -> bool:
        """Reading at this level needs the person's yes each time (a shared library's notes and PDF text)."""
        return self.shared and level in ("notes", "pdf")

    def can_propose(self) -> bool:
        return self.on and self.changes in ("propose", "apply")

    def can_apply(self) -> bool:
        """Changes made at once (with Undo): never in a shared library, where they are proposals."""
        return self.on and self.changes == "apply" and not self.shared

    def check_propose(self) -> None:
        self.check_on()
        if not self.can_propose():
            raise Refused(N_("Agents may only read here: suggesting changes is turned off in Settings ▸ AI agents ▸ What agents may change."))

    def check_apply(self) -> None:
        self.check_on()
        if self.shared and self.changes == "apply":
            raise Refused(N_("This is a shared library: an agent's changes are always proposals here, for the person to approve."))
        if not self.can_apply():
            raise Refused(N_("Agents may not make changes directly. Make a proposal instead; the person approves it."))

    def words(self) -> dict:
        return {"on": self.on, "changes": self.changes, "reads": self.reads, "shared": self.shared,
                "may_change": CHANGE_WORDS.get("propose" if self.shared and self.changes == "apply" else self.changes, ""),
                "may_read": READ_WORDS.get(self.reads, "")}


def policy(prefs: dict, shared: bool = False) -> Policy:
    p = prefs or {}
    changes = p.get("agentChanges") if p.get("agentChanges") in CHANGES else DEFAULTS["agentChanges"]
    reads = p.get("agentReads") if p.get("agentReads") in READS else DEFAULTS["agentReads"]
    return Policy(on=bool(p.get("agents", False)), changes=changes, reads=reads, shared=bool(shared))
