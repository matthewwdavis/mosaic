"""Which model each agent program runs, and how hard it thinks ("effort"): the AI agents tab's two
menus, and every one-shot run of the installed agent (archive's Ask, Organise with AI).

The lists are data, here and nowhere else: update them when the programs' own lists change. A name
not on a list (typed under "Other…") goes to the program as it is, after the safety check in
check_model(); the program itself says whether it knows it, and its words are shown in the chat.

    MODELS[provider]   the program's known models, in menu order: {"id", "name", "desc"}
    EFFORTS[provider]  its effort levels ([] where it has no such setting: the menu is hidden)
    (Claude Code's entries also have "full", the model's full name, and "effort", its own default
    effort level: what defaults.py needs to tell what "Default" means)
    MIDWAY[provider]   what a change does to a conversation under way: "next" (the same conversation
                       carries on with the new choice from the next message) or "new" (the next
                       message starts a new conversation)
    args(provider, model, effort) -> the arguments added to that program's command line ([] for the
                       defaults: the command line is then exactly what it was without this module)
    env(model, effort) -> LABAPP_AGENT_MODEL / LABAPP_AGENT_EFFORT, for a custom command

"Default" (the program's own setting, from its own configuration) is model "" and effort "": nothing
is passed for it.

Where each came from (9 Dec 2026):

- Claude Code: `claude --help` of Claude Code 2.1.341 on this computer ("--model <model>  Model for
  the current session. Use an alias for the latest model (e.g. 'fable', 'opus', or 'sonnet') or a
  model's full name."; "--effort <level>  Effort level for the current session (low, medium, high,
  xhigh, max)"), and https://code.claude.com/docs/en/model-config (the aliases fable, opus, sonnet,
  haiku; a resumed session "keeps the model it was saved on … To resume on a model you choose, pass
  --model", so a change carries on in the same conversation; a level a model lacks "falls back to the
  highest supported level at or below the one you set"; each of the four defaults to medium; with -p
  a Fable request may bill usage credits without asking). Claude Code 2.1.341's own list (its answer to the chat's initialize request, "models") has the same four
  aliases (fable → claude-fable-5-2, opus → claude-opus-5-5, sonnet → claude-sonnet-5-5,
  haiku → claude-haiku-5-5), each with low, medium, high, xhigh, max. Tried here, 9 Dec 2026: a turn
  with --model haiku --effort low ran on claude-haiku-5-5; --model claude-nonexistent-9 ended with
  its own "There's an issue with the selected model (…)" as the result's error.
- Codex (not installed here): https://developers.openai.com/codex/cli/reference (`codex exec`:
  "--model, -m  Override the configured model for this run"; "-c, --config key=value  Inline
  configuration override for the non-interactive run"), https://developers.openai.com/codex/config-reference
  (model_reasoning_effort: "low, medium, high, xhigh, max, or ultra. Available levels depend on the
  model"), https://developers.openai.com/codex/models (gpt-6.2-astra, gpt-6.2-sol, gpt-6.1-terra,
  gpt-6-luna); latest @openai/codex on npm 0.175.0. Ultra (it splits the work among helper agents)
  is left out on purpose. Whether `codex exec … resume` takes a new model partway is not documented
  there and couldn't be tried here: a change starts a new conversation ("new").
- Gemini CLI (not installed here): https://github.com/google-gemini/gemini-cli docs/cli/cli-reference.md
  ("--model, -m  Model to use"; aliases auto, pro, flash, flash-lite) and docs/reference/configuration.md
  (thinking is set per model in settings files, modelConfigs: no command-line option, so no effort
  menu); latest @google/gemini-cli on npm 0.73.0. Not tried here: a change starts a new conversation.
- A custom command: no list (Default and Other…); the effort levels below are passed to it as
  LABAPP_AGENT_EFFORT for it to use as it sees fit, as LABAPP_AGENT_LEVEL is.
"""
from __future__ import annotations

import re

from ...i18n import N_, _

# The program's known models, in menu order (its own default is always first in the menu: "Default").
# Names are the makers' own (not translated); descriptions are, through _() in describe()
MODELS: dict[str, list[dict]] = {
    "claude": [
        {"id": "fable", "name": "Fable", "full": "claude-fable-5-2", "effort": "medium",
         "desc": N_("Claude's most capable model, for the hardest and longest work. On some plans it uses paid usage credits.")},
        {"id": "opus", "name": "Opus", "full": "claude-opus-5-5", "effort": "medium", "desc": N_("For complex reasoning.")},
        {"id": "sonnet", "name": "Sonnet", "full": "claude-sonnet-5-5", "effort": "medium", "desc": N_("For everyday work.")},
        {"id": "haiku", "name": "Haiku", "full": "claude-haiku-5-5", "effort": "medium", "desc": N_("Fast, for simple tasks.")},
    ],
    "codex": [
        {"id": "gpt-6.2-astra", "name": "GPT-6.2 Astra", "desc": N_("For demanding work.")},
        {"id": "gpt-6.2-sol", "name": "GPT-6.2 Sol", "desc": N_("For everyday work.")},
        {"id": "gpt-6.1-terra", "name": "GPT-6.1 Terra", "desc": N_("Fast and efficient.")},
        {"id": "gpt-6-luna", "name": "GPT-6 Luna", "desc": N_("For clear, repeatable tasks.")},
    ],
    "gemini": [
        {"id": "auto", "name": N_("Auto"), "desc": N_("Gemini CLI picks the model for each task.")},
        {"id": "pro", "name": "Pro", "desc": N_("For complex reasoning.")},
        {"id": "flash", "name": "Flash", "desc": N_("Fast, for most tasks.")},
        {"id": "flash-lite", "name": "Flash-Lite", "desc": N_("Fastest, for simple tasks.")},   # i18n-ignore (a model's own name)
    ],
    "custom": [],
}

# Effort levels in plain words (the programs' own ids passed as they are)
_LEVELS = {
    "low": {"name": "Low", "desc": N_("Quicker and cheaper, for simple, well-scoped work.")},   # i18n-ignore (the name: _level_name)
    "medium": {"name": "Medium", "desc": N_("A balance of speed and depth.")},   # i18n-ignore (the name: _level_name)
    "high": {"name": "High", "desc": N_("Thinks more, for harder work.")},   # i18n-ignore (the name: _level_name)
    "xhigh": {"name": "Extra high", "desc": N_("Thinks a lot more, at a higher cost.")},   # i18n-ignore (the name: _level_name)
    "max": {"name": "Max", "desc": N_("The most thinking, for the hardest problems; slow and costly.")},   # i18n-ignore (the name: _level_name)
}   # (English here; describe() and effort_name() give them in the language in use)
_FIVE = ("low", "medium", "high", "xhigh", "max")
EFFORTS: dict[str, list[dict]] = {
    "claude": [{"id": k, **_LEVELS[k]} for k in _FIVE],
    "codex": [{"id": k, **_LEVELS[k]} for k in _FIVE],
    "gemini": [],
    "custom": [{"id": k, **_LEVELS[k]} for k in _FIVE],
}

MIDWAY = {"claude": "next", "codex": "new", "gemini": "new", "custom": "next"}

TYPED_KEEP = 8          # (names typed under "Other…" remembered per program, newest first)
MODEL_MAX = 128
# (a model name becomes one command-line argument, never read by a shell: letters, digits and the
# punctuation model names use (sonnet[1m], us.anthropic.…:0, …@20250101, a/b); nothing that starts
# with "-" (an option), no spaces, quotes or control characters, nothing cmd.exe would act on)
_SAFE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:/@\[\]+-]*")


def check_model(name) -> str:
    """The model name as it will be passed ("" for Default); ValueError (plain words) if it can't be."""
    s = "" if name is None else str(name)
    if s == "":
        return ""
    if s != s.strip() or any(c.isspace() for c in s):
        raise ValueError(_("A model name can't have spaces in it."))
    if s.startswith("-"):
        raise ValueError(_("A model name can't start with “-”."))
    if len(s) > MODEL_MAX or not _SAFE.fullmatch(s):
        raise ValueError(_("That isn't a model name the app can pass on: use letters, digits and . _ - : / @ [ ] + only."))
    return s


def check_effort(provider: str, effort) -> str:
    """The effort as it will be passed ("" for Default); ValueError if this program has no such level."""
    s = "" if effort is None else str(effort)
    if s == "":
        return ""
    if s not in {e["id"] for e in EFFORTS.get(provider, [])}:
        raise ValueError(_("That effort level isn't one this agent has."))
    return s


def known(provider: str) -> set[str]:
    return {m["id"] for m in MODELS.get(provider, [])}


def model_name(provider: str, model: str) -> str:
    """A model's display name ("" for Default; a typed name as it was typed)."""
    for m in MODELS.get(provider, []):
        if m["id"] == model:
            return _(m["name"]) if m["name"] == "Auto" else m["name"]   # i18n-ignore (the one name that is a word)
    return model or ""


def _level_name(effort: str) -> str:
    """An effort level's name in the language in use: words of their own ("effort" context), as
    "Medium" is also a publication's medium elsewhere in an app."""
    return {"low": _("Low", ctx="effort"), "medium": _("Medium", ctx="effort"), "high": _("High", ctx="effort"),
            "xhigh": _("Extra high", ctx="effort"), "max": _("Max", ctx="effort")}.get(effort, effort)


def effort_name(provider: str, effort: str) -> str:
    for e in EFFORTS.get(provider, []):
        if e["id"] == effort:
            return _level_name(e["id"])
    return ""


def args(provider: str, model: str = "", effort: str = "") -> list[str]:
    """What's added to the program's command line for this choice ([] for the defaults)."""
    out: list[str] = []
    if provider == "claude":
        if model:
            out += ["--model", model]
        if effort:
            out += ["--effort", effort]
    elif provider == "codex":
        if model:
            out += ["--model", model]
        if effort:
            # (a configuration override; the value as a TOML string, as the reference shows)
            out += ["-c", f'model_reasoning_effort="{effort}"']
    elif provider == "gemini":
        if model:
            out += ["--model", model]
    return out


def env(model: str = "", effort: str = "") -> dict[str, str]:
    """A custom command's: "" means its own default."""
    return {"LABAPP_AGENT_MODEL": model or "", "LABAPP_AGENT_EFFORT": effort or ""}


DEFAULT_NAME_MAX = 28   # (a model name from the program's own settings, shown in "Default (…)")


def default_names(provider: str, resolved: dict | None) -> dict:
    """What "Default" means now, for the menus and the chat's lines: defaultModel (a display name, ""
    when it can't be told), defaultModelDesc (a known model's description: Fable's says it may use
    paid usage credits), defaultEffort (a display name, or ""). resolved: defaults.resolve()'s."""
    r = resolved if isinstance(resolved, dict) else {}
    value = str(r.get("model") or "")
    try:
        value = check_model(value)
    except ValueError:
        value = ""   # (never shown unless it's a name the app could pass)
    m = next((x for x in MODELS.get(provider, []) if value and value in (x["id"], x.get("full"))), None)
    if m:
        name, desc = model_name(provider, m["id"]), _(m["desc"])
    else:
        name = value if len(value) <= DEFAULT_NAME_MAX else value[:DEFAULT_NAME_MAX - 1] + "…"
        desc = ""
    return {"defaultModel": name, "defaultModelDesc": desc, "defaultEffort": effort_name(provider, str(r.get("effort") or ""))}


def describe(provider: str, choice: dict | None, resolved: dict | None = None) -> dict:
    """The menus for one program: its models (and names typed before), its effort levels, the choice,
    and what Default means now (resolved: defaults.resolve()'s; none: plain Default)."""
    c = choice if isinstance(choice, dict) else {}
    typed = [t for t in c.get("typed") or [] if isinstance(t, str) and t and t not in known(provider)]
    model = c.get("model") or ""
    effort = c.get("effort") or ""
    return {"models": [{**m, "name": model_name(provider, m["id"]), "desc": _(m["desc"])} for m in MODELS.get(provider, [])],
            "typed": typed[:TYPED_KEEP],
            "efforts": [{**e, "name": _level_name(e["id"]), "desc": _(e["desc"])} for e in EFFORTS.get(provider, [])], "model": model, "effort": effort,
            "modelName": model_name(provider, model), "effortName": effort_name(provider, effort),
            "midway": MIDWAY.get(provider, "new"), **default_names(provider, resolved)}
