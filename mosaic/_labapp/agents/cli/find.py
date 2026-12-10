"""Where an agent program is, for an app that may have been opened from the Dock or Finder.

An app the Mac starts (labapp's native launcher sets no environment) has the system's short PATH
(/usr/bin:/bin:/usr/sbin:/sbin), not the one the person's terminal has, so `claude` in
~/.local/bin or `codex` in /opt/homebrew/bin isn't on it. In order:

    1. the path set in Settings for that agent (when it is a program that can run)
    2. the PATH this app has
    3. the PATH of the person's login shell ($SHELL -ilc, asked once, 6 s at most; not on Windows)
    4. the usual folders: ~/.local/bin, Homebrew's, npm's, Volta's, Bun's, nvm's newest node…

    found = find("claude", override="")          the path, or None
    env = program_env(found)                     the environment to run it with (see below)
    version("…/claude")                          its first line of --version, or ""

A program found is run with the app's environment, its PATH put first: the program's own folder,
then the login shell's PATH (Codex and Gemini CLI are Node programs whose first line is
`#!/usr/bin/env node`: node has to be on the PATH too). Claude Code's own per-session variables
are taken out (an app started from a Claude Code terminal would otherwise run the agent as if
nested inside it).
"""
from __future__ import annotations

import glob
import os
import shutil
import subprocess
import sys
import threading

from ...platform import HIDDEN

MARK = "__LABAPP_PATH__"
SHELL_WAIT = 6.0
_shell_cache: dict[str, list[str]] = {}
_lock = threading.Lock()

# Claude Code's variables for the session it runs in: never passed on to a program the app starts
# (and CLAUDE_CODE_EFFORT_LEVEL, which outranks --effort: the AI agents tab's Effort menu always wins)
NESTED = ("CLAUDECODE", "CLAUDE_PID", "CLAUDE_CODE_ENTRYPOINT", "CLAUDE_CODE_SESSION_ID", "CLAUDE_CODE_CHILD_SESSION",
          "CLAUDE_CODE_SESSION_ATTENDED", "CLAUDE_CODE_MESSAGING_SOCKET", "CLAUDE_CODE_MESSAGING_TOKEN",
          "CLAUDE_CODE_BRIDGE_SESSION_ID", "CLAUDE_CODE_CHILD_NOTES_DIR", "CLAUDE_CODE_EXECPATH", "CLAUDE_EFFORT",
          "CLAUDE_CODE_EFFORT_LEVEL")


def runnable(path: str) -> bool:
    return bool(path) and os.path.isfile(path) and (os.name == "nt" or os.access(path, os.X_OK))


def usual_dirs() -> list[str]:
    """The folders agent programs are usually installed in, on this system."""
    home = os.path.expanduser("~")
    if os.name == "nt":
        appdata = os.environ.get("APPDATA") or os.path.join(home, "AppData", "Roaming")
        local = os.environ.get("LOCALAPPDATA") or os.path.join(home, "AppData", "Local")
        dirs = [os.path.join(appdata, "npm"), os.path.join(home, ".local", "bin"), os.path.join(local, "Programs", "claude"),
                os.path.join(local, "Volta", "bin"), os.path.join(home, ".bun", "bin"), os.path.join(local, "pnpm"),
                os.path.join(home, "scoop", "shims"), r"C:\Program Files\nodejs"]
    else:
        dirs = [os.path.join(home, ".local", "bin"), os.path.join(home, ".claude", "local"), "/opt/homebrew/bin", "/usr/local/bin",
                os.path.join(home, ".npm-global", "bin"), os.path.join(home, ".volta", "bin"), os.path.join(home, ".bun", "bin"),
                os.path.join(home, "Library", "pnpm"), os.path.join(home, ".local", "share", "pnpm"), os.path.join(home, ".cargo", "bin"),
                "/usr/bin", "/snap/bin"]
        # (nvm's node versions, the newest first)
        nvm = sorted(glob.glob(os.path.join(home, ".nvm", "versions", "node", "*", "bin")), reverse=True)
        dirs[3:3] = nvm
    return dirs


def shell_path(shell: str | None = None, wait: float = SHELL_WAIT) -> list[str]:
    """The PATH the person's login shell sets (asked once per shell, then remembered); [] on Windows,
    or when the shell doesn't answer in time."""
    if os.name == "nt":
        return []
    shell = shell or os.environ.get("SHELL") or ("/bin/zsh" if sys.platform == "darwin" else "/bin/sh")
    with _lock:
        if shell in _shell_cache:
            return list(_shell_cache[shell])
    if os.path.basename(shell) == "fish":
        script = f'printf "\\n{MARK}%s{MARK}\\n" (string join : $PATH)'
    else:
        script = f'printf "\\n{MARK}%s{MARK}\\n" "$PATH"'
    dirs: list[str] = []
    try:
        out = subprocess.run([shell, "-ilc", script], stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=wait,
                             env={**os.environ, "TERM": "dumb"}, start_new_session=True)
        text = out.stdout or ""
        if MARK in text:
            dirs = [d for d in text.split(MARK)[1].split(os.pathsep) if d]
    except (OSError, subprocess.SubprocessError, IndexError):
        dirs = []
    with _lock:
        _shell_cache[shell] = dirs
    return list(dirs)


def _which_in(name: str, dirs: list[str]) -> str | None:
    found = shutil.which(name, path=os.pathsep.join(dirs)) if dirs else None
    return found if found and runnable(found) else None


def find(name: str, override: str | None = None, search: bool = True, shell: bool = True) -> str | None:
    """The program's path, or None. search=False: only the override (tests)."""
    if override:
        o = os.path.expanduser(str(override).strip())
        if runnable(o):
            return o
        if not search:
            return None
    if not search or not name:
        return None
    found = shutil.which(name)
    if found and runnable(found):
        return found
    if shell:
        found = _which_in(name, shell_path())
        if found:
            return found
    return _which_in(name, [d for d in usual_dirs() if os.path.isdir(d)])


def program_env(program: str | None, base: dict | None = None, shell: bool = True, extra: dict | None = None) -> dict:
    """The environment to run an agent program with (see the module's note)."""
    env = {k: v for k, v in (os.environ if base is None else base).items() if k not in NESTED}
    front = [os.path.dirname(program)] if program else []
    more = shell_path() if shell else []
    have = env.get("PATH", "").split(os.pathsep) if env.get("PATH") else []
    env["PATH"] = os.pathsep.join(dict.fromkeys(d for d in front + more + have if d))
    env.setdefault("TERM", "dumb")
    env["NO_COLOR"] = "1"
    for k, v in (extra or {}).items():
        env[k] = str(v)
    return env


def version(program: str, env: dict | None = None, wait: float = 8.0) -> str:
    """The first line the program says to --version ("" when it says nothing in time)."""
    try:
        out = subprocess.run([program, "--version"], stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=wait,
                             env=env, **HIDDEN)
    except (OSError, subprocess.SubprocessError):
        return ""
    line = (out.stdout or out.stderr or "").strip().splitlines()
    return line[0][:80] if line and out.returncode == 0 else ""
