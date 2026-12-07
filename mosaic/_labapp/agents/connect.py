"""The lines a person pastes to connect an agent they already use to the app's connection (a Model
Context Protocol server the agent starts as a command, over stdio).

Formats as their documentation gave them (read 2026-12-02):
- Claude Code (code.claude.com/docs/en/mcp): `claude mcp add [options] <name> -- <command> [args...]`;
  `--transport stdio`; `--scope user` makes it available in every project (local: this project only,
  the default; project: a .mcp.json shared through version control); `--env KEY=value` needs another
  option between it and the name.
- Claude Desktop (modelcontextprotocol.io/docs/develop/connect-local-servers): Settings ▸ Developer ▸
  Edit Config opens claude_desktop_config.json ({"mcpServers": {name: {"command", "args", "env"}}},
  absolute paths), then quit and reopen Claude Desktop.

    got = lines("archive", "/path/to/python", ["-m", "archive", "agent-connection"], env={...})
    got["claude_code"], got["claude_desktop"], got["desktop_config"]
"""
from __future__ import annotations

import json
import os
import shlex
import subprocess
import sys


def _quote(parts: list[str], windows: bool) -> str:
    return subprocess.list2cmdline(parts) if windows else " ".join(shlex.quote(p) for p in parts)


def desktop_config_path(platform: str | None = None) -> str:
    platform = platform or sys.platform
    if platform == "darwin":
        return "~/Library/Application Support/Claude/claude_desktop_config.json"
    if platform.startswith("win"):
        return r"%APPDATA%\Claude\claude_desktop_config.json"
    return "~/.config/Claude/claude_desktop_config.json"


def lines(name: str, command: str, args: list[str], env: dict | None = None, platform: str | None = None) -> dict:
    platform = platform or sys.platform
    windows = platform.startswith("win")
    env = {k: v for k, v in (env or {}).items() if v}
    opts = ["claude", "mcp", "add"]
    for k, v in sorted(env.items()):
        opts += ["--env", f"{k}={v}"]
    opts += ["--transport", "stdio", "--scope", "user", name, "--", command, *args]
    entry = {"command": command, "args": list(args)}
    if env:
        entry["env"] = dict(sorted(env.items()))
    desktop = json.dumps({"mcpServers": {name: entry}}, indent=2, ensure_ascii=False)
    return {"name": name, "claude_code": _quote(opts, windows), "claude_desktop": desktop,
            "desktop_config": desktop_config_path(platform), "command": command, "args": list(args), "env": env,
            "exists": os.path.exists(command)}
