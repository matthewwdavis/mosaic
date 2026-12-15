"""What "Default" means on the AI agents tab right now: the model and effort an agent program uses when
the app passes nothing, read from the program's own settings, so the menus can say "Default (Fable)"
and "Default (Extra high)".

    resolve("claude", model="", folder=None) -> {"model": "fable", "effort": "xhigh"}

"model" is the model the program would use when the Model menu says Default ("" when it can't be
told; the same whatever is chosen, for the menu's Default entry); "effort" is the effort it would use
for the model in force (the one chosen on the menu, or Default's) when the Effort menu says Default
("" when it can't be told). Never a guess: anything this module
can't read, or a rule the documentation leaves open, gives "".

Read only, and cheap: a few small settings files, no program run, nothing sent anywhere. Nothing is
written, and only the keys named here are looked at (nothing else from those files is kept, shown or
logged).

Claude Code (https://code.claude.com/docs/en/model-config, /settings, /settings-reference, /env-vars,
/managed-settings, read 9 Dec 2026, Claude Code 2.1.341):

- The settings files, highest first: managed (the first of these that has a setting: the server-
  managed cache <config>/remote-settings.json, the macOS profile com.anthropic.claudecode, Windows'
  HKLM\\SOFTWARE\\Policies\\ClaudeCode "Settings", the managed-settings.json file with
  managed-settings.d/*.json merged over it; Windows' HKCU key only when none of those is there),
  then the project's .claude/settings.local.json (at the repository's top, else the working folder),
  the project's .claude/settings.json (the working folder), and the person's <config>/settings.json
  (<config>: $CLAUDE_CONFIG_DIR, else ~/.claude). A file's "env" block replaces the variable the app
  passes on.
- The model: --model (the menu) > ANTHROPIC_MODEL > the "model" key of the highest file that has it
  > ANTHROPIC_DEFAULT_MODEL (not "default", "inherit", "opusplan" or "haiku") > the account's default,
  Opus 5.5 (an organisation's default model set in its admin console isn't readable here). With
  another provider (CLAUDE_CODE_USE_BEDROCK, …) the aliases may mean older models and the default
  differs: only a model a file or variable names is told, without its default effort. A managed
  availableModels list the model isn't on: "".
- The effort: CLAUDE_CODE_EFFORT_LEVEL (the app takes the variable out of the environment it passes on,
  find.NESTED; a settings file's "env" can still set it) > --effort (the menu) > the highest file that
  sets a level for the model (its modelSettings entry, else that file's top-level effortLevel, which
  the person's own file can't set for Opus 5.5, Sonnet 5.5, Haiku 5.5, Fable 5.2 or newer) > the
  model's own default (medium for those four). The lowest maxEffortLevel anywhere caps it.

Codex: its configuration can come from ~/.codex/config.toml, a profile file next to it, a trusted
project's .codex/config.toml and managed requirements, and the order isn't documented completely:
"" (plain Default). Gemini CLI (docs/reference/configuration.md): command line > environment
(GEMINI_MODEL, also from a .env file) > system settings > project .gemini/settings.json > user
~/.gemini/settings.json > system defaults; "model.name". Its built-in default isn't documented, and
whether GEMINI_MODEL outranks a settings file's model isn't certain: told only when one of them names
a model, or both name the same one. A custom command: "".
"""
from __future__ import annotations

import glob
import json
import os
import plistlib
import sys

from . import models

LEVELS = ("low", "medium", "high", "xhigh", "max")
TOO_BIG = 1 << 20          # (a settings file bigger than this isn't read)
_UNKNOWN = object()        # (a file that's there but can't be read)
_IGNORED_DEFAULT = {"default", "inherit", "opusplan", "haiku"}
_PROVIDER_VARS = ("CLAUDE_CODE_USE_BEDROCK", "CLAUDE_CODE_USE_VERTEX", "CLAUDE_CODE_USE_FOUNDRY",
                  "CLAUDE_CODE_USE_ANTHROPIC_AWS", "CLAUDE_CODE_USE_MANTLE")
# (the alias → its full name, and the variable that can make the alias mean another model)
_ALIAS_VAR = {"fable": "ANTHROPIC_DEFAULT_FABLE_MODEL", "opus": "ANTHROPIC_DEFAULT_OPUS_MODEL",
              "sonnet": "ANTHROPIC_DEFAULT_SONNET_MODEL", "haiku": "ANTHROPIC_DEFAULT_HAIKU_MODEL"}


class Unknown(Exception):
    """Something that decides the answer couldn't be read or isn't documented: plain Default."""


def _read_json(path: str):
    """The file's JSON object; None when there's no file; Unknown when it's there but can't be read."""
    try:
        if not os.path.isfile(path):
            return None
        if os.path.getsize(path) > TOO_BIG:
            raise Unknown(path)
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError, UnicodeDecodeError) as exc:
        raise Unknown(path) from exc
    if not isinstance(data, dict):
        raise Unknown(path)
    return data


def _merge(base: dict, over: dict) -> dict:
    """managed-settings.d's rule: later values replace earlier ones, blocks merge key by key."""
    out = dict(base)
    for k, v in over.items():
        out[k] = _merge(out[k], v) if isinstance(v, dict) and isinstance(out.get(k), dict) else v
    return out


def _git_top(folder: str) -> str:
    """The repository's top folder (a worktree's main checkout), or ""."""
    d = os.path.abspath(folder)
    while True:
        dot = os.path.join(d, ".git")
        if os.path.isdir(dot):
            return d
        if os.path.isfile(dot):
            try:
                with open(dot, encoding="utf-8") as f:
                    line = f.read(4096).strip()
            except OSError:
                return d
            if line.startswith("gitdir:"):
                gitdir = os.path.normpath(os.path.join(d, line[7:].strip()))
                parts = gitdir.split(os.sep)
                if "worktrees" in parts:   # (<main>/.git/worktrees/<name>)
                    i = len(parts) - 1 - parts[::-1].index("worktrees")
                    common = os.sep.join(parts[:i])
                    if os.path.basename(common) == ".git":
                        return os.path.dirname(common)
            return d
        up = os.path.dirname(d)
        if up == d:
            return ""
        d = up


# Claude Code ------------------------------------------------------------------------------------------

def _config_dir(env: dict, home: str) -> str:
    return os.path.expanduser(env.get("CLAUDE_CONFIG_DIR") or "") or os.path.join(home, ".claude")


def _managed_sources(env: dict, home: str, system: dict) -> list:
    """The managed sources in their order, each a dict (or _UNKNOWN), for those that are there."""
    out = []
    remote = _read_json_soft(os.path.join(_config_dir(env, home), "remote-settings.json"))
    if remote is not None:
        out.append(remote)
    for plist in system.get("plists", ()):
        if os.path.isfile(plist):
            try:
                with open(plist, "rb") as f:
                    data = plistlib.load(f)
                out.append(data if isinstance(data, dict) else _UNKNOWN)
            except (OSError, ValueError, plistlib.InvalidFileException):
                out.append(_UNKNOWN)
    reg = system.get("hklm")
    if reg is not None:
        out.append(reg)
    folder = system.get("folder")
    if folder:
        main = _read_json_soft(os.path.join(folder, "managed-settings.json"))
        drops = sorted(p for p in glob.glob(os.path.join(folder, "managed-settings.d", "*.json"))
                       if not os.path.basename(p).startswith("."))
        if main is not None or drops:
            merged = {} if main is None or main is _UNKNOWN else dict(main)
            bad = main is _UNKNOWN
            for p in drops:
                d = _read_json_soft(p)
                if d is _UNKNOWN:
                    bad = True
                elif d:
                    merged = _merge(merged, d)
            out.append(_UNKNOWN if bad else merged)
    if not out and system.get("hkcu") is not None:
        out.append(system["hkcu"])
    return out


def _read_json_soft(path: str):
    try:
        return _read_json(path)
    except Unknown:
        return _UNKNOWN


def _registry(hive: str):
    """Windows: the "Settings" JSON under <hive>\\SOFTWARE\\Policies\\ClaudeCode; None when not there."""
    try:
        import winreg  # type: ignore[import-not-found]
    except ImportError:
        return None
    root = winreg.HKEY_LOCAL_MACHINE if hive == "HKLM" else winreg.HKEY_CURRENT_USER
    try:
        with winreg.OpenKey(root, r"SOFTWARE\Policies\ClaudeCode") as k:
            value, _kind = winreg.QueryValueEx(k, "Settings")
    except OSError:
        return None
    try:
        data = json.loads(str(value))
    except ValueError:
        return _UNKNOWN
    return data if isinstance(data, dict) else _UNKNOWN


def system_places(home: str | None = None) -> dict:
    """Where this system keeps Claude Code's managed settings."""
    home = home or os.path.expanduser("~")
    if sys.platform == "darwin":
        user = os.path.basename(home)
        return {"folder": "/Library/Application Support/ClaudeCode",
                "plists": ["/Library/Managed Preferences/com.anthropic.claudecode.plist",
                           f"/Library/Managed Preferences/{user}/com.anthropic.claudecode.plist"]}
    if os.name == "nt":
        return {"folder": r"C:\Program Files\ClaudeCode", "plists": [], "hklm": _registry("HKLM"), "hkcu": _registry("HKCU")}
    return {"folder": "/etc/claude-code", "plists": []}


def _claude_files(folder: str | None, env: dict, home: str, system: dict) -> list[tuple[str, dict]]:
    """[(scope, settings)] highest first; Unknown if one that counts can't be read."""
    files: list[tuple[str, dict]] = []
    managed = _managed_sources(env, home, system)
    if managed:
        first = managed[0]
        if first is _UNKNOWN:
            raise Unknown("managed")
        if first.get("managedSourcesBehavior") == "merge":
            if any(m is _UNKNOWN for m in managed):
                raise Unknown("managed")
            merged: dict = {}
            for m in reversed(managed):
                merged = _merge(merged, m)
            first = merged
        else:
            # ("env" is merged per variable across the admin sources whichever one is used)
            env_block: dict = {}
            for m in reversed(managed):
                if m is not _UNKNOWN and isinstance(m.get("env"), dict):
                    env_block.update(m["env"])
            first = {**first, "env": env_block} if env_block else first
        files.append(("managed", first))
    if folder:
        top = _git_top(folder)
        locals_ = []
        if top and os.path.normcase(top) != os.path.normcase(home):
            locals_.append(os.path.join(top, ".claude", "settings.local.json"))
        locals_.append(os.path.join(folder, ".claude", "settings.local.json"))
        local: dict = {}
        for p in reversed(list(dict.fromkeys(locals_))):   # (the top's value wins over the folder's)
            d = _read_json(p)
            if d:
                local = _merge(local, d)
        if local:
            files.append(("local", local))
        shared = _read_json(os.path.join(folder, ".claude", "settings.json"))
        if shared:
            files.append(("project", shared))
    user = _read_json(os.path.join(_config_dir(env, home), "settings.json"))
    if user:
        files.append(("user", user))
    return files


def _var(name: str, files: list[tuple[str, dict]], env: dict) -> str:
    """A variable as Claude Code would see it: a settings file's "env" replaces the passed-on one.
    A shared project file's waits for the folder to be trusted (not readable here): Unknown."""
    for scope, f in files:
        block = f.get("env")
        if isinstance(block, dict) and name in block:
            if scope == "project":
                raise Unknown(name)
            return str(block[name] or "")
    return str(env.get(name) or "")


def _known_claude(value: str) -> dict | None:
    for m in models.MODELS["claude"]:
        if value == m["id"] or value == m.get("full") or (m.get("full") and value.startswith(m["full"] + "-") and value[len(m["full"]) + 1:].isdigit()):
            return m
    return None


def _claude_full(value: str, files, env) -> str:
    """The model's full name for its saved effort ("" when it can't be told)."""
    v = value[:-4] if value.endswith("[1m]") else value
    if v == "best":
        v = "opus"
    if v in _ALIAS_VAR:
        override = _var(_ALIAS_VAR[v], files, env)
        if override:
            return override
        if _provider_on(files, env):
            return ""   # (an alias on another provider may mean an older model)
    m = _known_claude(v)
    if m:
        return m["full"]
    return v if v.startswith("claude-") else ""


def _provider_on(files, env) -> bool:
    return any(_var(p, files, env) not in ("", "0", "false") for p in _PROVIDER_VARS)


def _allowed(value: str, full: str, files) -> bool:
    managed = next((f for s, f in files if s == "managed"), None)
    allow = managed.get("availableModels") if managed else None
    if not isinstance(allow, list):
        return True
    for a in allow:
        a = str(a)
        if a in (value, full) or (full and full.startswith(a)):
            return True
    return False


def _claude_model(files, env) -> str:
    """The model's name as the files and variables give it, or Unknown."""
    v = _var("ANTHROPIC_MODEL", files, env)
    if not v:
        v = next((str(f["model"]) for _s, f in files if isinstance(f.get("model"), str) and f["model"]), "")
    if v == "default":
        v = ""
    if not v:
        d = _var("ANTHROPIC_DEFAULT_MODEL", files, env)
        if d and d not in _IGNORED_DEFAULT:
            v = d
    if not v:
        if _provider_on(files, env):
            raise Unknown("provider")   # (each provider's default, and what its aliases mean, aren't told here)
        v = "opus"
    return v


def _level(v) -> str:
    return v if isinstance(v, str) and v in LEVELS else ""


def _entry(f: dict, value: str, full: str):
    ms = f.get("modelSettings")
    if not isinstance(ms, dict):
        return None
    for k, e in ms.items():
        k = str(k)
        base = k[:-4] if k.endswith("[1m]") else k
        if isinstance(e, dict) and (base in (full, value) or (full and base.startswith(full + "-") and base[len(full) + 1:].isdigit())):
            return e
    return None


def _claude_effort(value: str, full: str, files, env) -> str:
    """The effort Claude Code uses for this model when the menu says Default, or Unknown."""
    forced = _var("CLAUDE_CODE_EFFORT_LEVEL", files, env)
    newer = bool(full and _known_claude(full))   # (the four models whose user top-level effortLevel is ignored)
    level = ""
    if forced:
        if forced not in LEVELS:
            raise Unknown("effort")   # ("auto"/"unset": the API's own default)
        level = forced
    else:
        for scope, f in files:
            e = _entry(f, value, full)
            if e is not None and _level(e.get("effortLevel")):
                level = e["effortLevel"]
                break
            top = f.get("effortLevel")
            if top is not None and _level(top):
                if scope == "user":
                    if newer:
                        continue
                    raise Unknown("effort")   # (whether a user file's level counts for this model isn't known)
                level = top
                break
        if not level:
            m = _known_claude(full) if full else None
            if not m or not m.get("effort"):
                raise Unknown("effort")
            level = m["effort"]
    caps = []
    for _s, f in files:
        if _level(f.get("maxEffortLevel")):
            caps.append(f["maxEffortLevel"])
        e = _entry(f, value, full)
        if e is not None and _level(e.get("maxEffortLevel")):
            caps.append(e["maxEffortLevel"])
    for c in caps:
        if LEVELS.index(c) < LEVELS.index(level):
            level = c
    return level


def _claude(model: str, folder, env, home, system) -> dict:
    out = {"model": "", "effort": ""}
    try:
        files = _claude_files(folder, env, home, system)
    except Unknown:
        return out
    try:
        default = _claude_model(files, env)
        if _allowed(default, _claude_full(default, files, env), files):
            out["model"] = default
    except Unknown:
        pass
    use = model or out["model"]
    if not use:
        return out
    try:
        full = _claude_full(use, files, env)
        out["effort"] = _claude_effort(use, full, files, env)
    except Unknown:
        pass
    return out


# Gemini CLI --------------------------------------------------------------------------------------------

def _gemini_places() -> tuple[str, str]:
    if sys.platform == "darwin":
        base = "/Library/Application Support/GeminiCli"
    elif os.name == "nt":
        base = r"C:\ProgramData\gemini-cli"
    else:
        base = "/etc/gemini-cli"
    return os.path.join(base, "settings.json"), os.path.join(base, "system-defaults.json")


def _gemini_model_key(d) -> str:
    if not d:
        return ""
    m = d.get("model")
    if isinstance(m, dict):
        return str(m.get("name") or "")
    return m if isinstance(m, str) else ""


def _dotenv_model(folder: str | None, home: str) -> str:
    """GEMINI_MODEL from the .env file Gemini CLI would load (the folder's, a parent's up to the
    project's top or home, else ~/.env): only that line is looked at. Unknown if it can't be read."""
    paths = []
    if folder:
        d = os.path.abspath(folder)
        while True:
            paths.append(os.path.join(d, ".env"))
            if os.path.exists(os.path.join(d, ".git")) or os.path.normcase(d) == os.path.normcase(home):
                break
            up = os.path.dirname(d)
            if up == d:
                break
            d = up
    paths.append(os.path.join(home, ".env"))
    for p in paths:
        if os.path.isfile(p):
            try:
                with open(p, encoding="utf-8") as f:
                    for line in f.read(TOO_BIG).splitlines():
                        s = line.strip()
                        if s.startswith("export "):
                            s = s[7:].strip()
                        if s.startswith("GEMINI_MODEL="):
                            return s.split("=", 1)[1].split(" #")[0].strip().strip("\"'")
            except (OSError, UnicodeDecodeError) as exc:
                raise Unknown(p) from exc
            return ""   # (the first .env found is the one loaded)
    return ""


def _gemini(folder, env, home, places) -> dict:
    out = {"model": "", "effort": ""}
    system, defaults = places
    try:
        named = ""
        for p in [system] + ([os.path.join(folder, ".gemini", "settings.json")] if folder else []) + [os.path.join(home, ".gemini", "settings.json"), defaults]:
            named = _gemini_model_key(_read_json(p))
            if named:
                break
        var = str(env.get("GEMINI_MODEL") or "") or _dotenv_model(folder, home)
    except Unknown:
        return out
    if named and var and named != var:
        return out
    out["model"] = var or named
    return out


# ------------------------------------------------------------------------------------------------------

def resolve(provider: str, model: str = "", folder: str | None = None, env: dict | None = None,
            home: str | None = None, system: dict | None = None, gemini: tuple[str, str] | None = None) -> dict:
    """{"model", "effort"}: what Default means now for this program ("" where it can't be told).
    model: the model chosen on the menu ("" for Default), whose default effort is wanted. folder: the
    folder the agent would work in (its project settings), when known. env: the environment the
    program is given (find.program_env's); home, system and gemini: other places, for tests."""
    env = dict(os.environ if env is None else env)
    home = home or os.path.expanduser("~")
    try:
        if provider == "claude":
            return _claude(model, folder, env, home, system_places(home) if system is None else system)
        if provider == "gemini" and not model:
            return _gemini(folder, env, home, gemini or _gemini_places())
    except Exception:   # noqa: BLE001 (never in the way of the tab: plain Default)
        pass
    return {"model": "", "effort": ""}
