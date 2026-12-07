"""The agent programs the tab can talk to: how each is started for one message (a "turn") and how
its output is read into the panel's events.

Events (dicts; the session numbers them for polling):

    {"kind": "text", "text": "…"}                         a piece of the agent's reply
    {"kind": "activity", "id", "words", "detail", "state"} something it does: "Reading notes.md",
                                                          "Running a command" (state running, done or failed;
                                                          the same id again updates the line)
    {"kind": "ask", "id", "tool", "words", "detail"}      it asks before doing something: Allow or Deny
    {"kind": "note", "words"}                             a remark from the app or the program (a retry, a warning)
    {"kind": "error", "words"}                            it went wrong, in plain words

and, read by the session only: {"kind": "session", "id"} (the program's conversation id, for the
next turn), {"kind": "reply", "line"} (a line the program must be sent at once) and
{"kind": "end"} (the turn is over: stdin can be closed).

Each provider's command line and output format, and which of them was verified by running here,
is in docs/agents-tab-notes/PLAN.md.
"""
from __future__ import annotations

import json
import os
import shlex

from . import levels

INSTALL = {
    "claude": {"name": "Claude Code", "program": "claude", "url": "https://code.claude.com/docs/en/setup",
               "how": "Install Claude Code, then run “claude” once in a terminal to sign in.",
               "signin": "Claude Code isn't signed in here: open a terminal, run “claude” and sign in, then try again."},
    "codex": {"name": "Codex", "program": "codex", "url": "https://developers.openai.com/codex/cli",
              "how": "Install Codex (npm install -g @openai/codex, or brew install codex), then run “codex” once in a terminal to sign in.",
              "signin": "Codex isn't signed in here: open a terminal, run “codex” and sign in, then try again."},
    "gemini": {"name": "Gemini CLI", "program": "gemini", "url": "https://github.com/google-gemini/gemini-cli",
               "how": "Install Gemini CLI (npm install -g @google/gemini-cli, or brew install gemini-cli), then run “gemini” once in a terminal to sign in.",
               "signin": "Gemini CLI isn't signed in here: open a terminal, run “gemini” and sign in, then try again."},
}
ORDER = ("claude", "codex", "gemini", "custom")
SIGNIN_WORDS = ("not logged in", "please log in", "login required", "/login", "authenticat", "unauthorized", "api key", "sign in")


class Command:
    """A turn's program: its arguments, what goes on its stdin (None: nothing), and whether stdin
    stays open for answers until the turn ends."""

    def __init__(self, argv: list[str], stdin: str | None = None, keep_open: bool = False, env: dict | None = None):
        self.argv = argv
        self.stdin = stdin
        self.keep_open = keep_open
        self.env = env or {}


class Turn:
    """What a provider remembers while reading one turn's output."""

    def __init__(self, cwd: str = ""):
        self.cwd = cwd
        self.session: str | None = None
        self.streamed: set[str] = set()       # (claude: messages whose text came in pieces)
        self.texts: dict[str, str] = {}      # (codex: what was said of each message so far)
        self.asks: dict[str, dict] = {}      # (claude: questions waiting, by request id)
        self.any_text = False
        self.ended = False
        self.failed: str | None = None
        self.counts = {"commands": 0, "changes": 0}


def _rel(path: str, cwd: str) -> str:
    if not path:
        return ""
    try:
        if cwd and os.path.isabs(path):
            rel = os.path.relpath(path, cwd)
            if not rel.startswith(".."):
                return rel
    except ValueError:   # (Windows: another drive)
        pass
    return path


def _short(s, n: int = 400) -> str:
    s = str(s if s is not None else "")
    return s if len(s) <= n else s[: n - 1] + "…"


class Provider:
    id = ""
    name = ""
    program = ""
    can_ask = False
    extra_args: tuple = ()   # (added to every turn's command line: ChatService's extra_args, e.g. archive's MCP connection)

    def info(self) -> dict:
        i = INSTALL.get(self.id, {})
        return {"id": self.id, "name": self.name, "program": self.program, "url": i.get("url", ""), "how": i.get("how", "")}

    def command(self, exe: str, *, level: str, session: str | None, prompt: str) -> Command:
        raise NotImplementedError

    def parse(self, line: str, turn: Turn) -> list[dict]:
        raise NotImplementedError

    def answer(self, ask: dict, allow: bool) -> str | None:
        """The line that answers a question (None: this program can't be answered)."""
        return None

    def explain(self, code: int, stderr: str) -> str:
        """A failed run in plain words."""
        low = (stderr or "").lower()
        if any(w in low for w in SIGNIN_WORDS):
            return INSTALL.get(self.id, {}).get("signin") or f"{self.name} isn't signed in here."
        tail = "\n".join(ln for ln in (stderr or "").strip().splitlines()[-6:])
        return f"{self.name} stopped with an error (exit code {code})." + (f"\n{_short(tail, 800)}" if tail else "")


# Claude Code -------------------------------------------------------------------------------------------

def tool_words(name: str, inp: dict, cwd: str = "") -> tuple[str, str]:
    """(what the agent is doing, the detail) for a Claude Code tool call."""
    inp = inp if isinstance(inp, dict) else {}
    path = _rel(str(inp.get("file_path") or inp.get("notebook_path") or inp.get("path") or ""), cwd)
    if name == "Read":
        return f"Reading {path or 'a file'}", ""
    if name == "Write":
        return f"Writing {path or 'a file'}", ""
    if name in ("Edit", "MultiEdit"):
        return f"Editing {path or 'a file'}", ""
    if name == "NotebookEdit":
        return f"Editing the notebook {path}", ""
    if name in ("Bash", "PowerShell"):
        return "Running a command", _short(inp.get("command", ""))
    if name in ("Glob", "Grep"):
        return "Searching files", _short(inp.get("pattern", ""))
    if name == "WebSearch":
        return "Searching the web", _short(inp.get("query", ""))
    if name == "WebFetch":
        return "Reading a web page", _short(inp.get("url", ""))
    if name in ("Task", "Agent"):
        return "Starting a helper agent", _short(inp.get("description", ""))
    if name == "TodoWrite":
        return "Updating its to-do list", ""
    return f"Using {name}", ""


def ask_words(agent: str, name: str, inp: dict, cwd: str = "") -> tuple[str, str]:
    """(the question, its detail): "Claude Code wants to edit notes.md"."""
    inp = inp if isinstance(inp, dict) else {}
    path = _rel(str(inp.get("file_path") or inp.get("notebook_path") or ""), cwd)
    if name == "Write":
        return f"{agent} wants to write {path or 'a file'}", _short(inp.get("content", ""), 600)
    if name in ("Edit", "MultiEdit", "NotebookEdit"):
        return f"{agent} wants to edit {path or 'a file'}", _short(inp.get("new_string", "") or inp.get("new_source", ""), 600)
    if name in ("Bash", "PowerShell"):
        return f"{agent} wants to run a command", _short(inp.get("command", ""), 600)
    if name == "WebFetch":
        return f"{agent} wants to read a web page", _short(inp.get("url", ""))
    if name == "WebSearch":
        return f"{agent} wants to search the web", _short(inp.get("query", ""))
    return f"{agent} wants to use {name}", _short(json.dumps(inp, ensure_ascii=False), 600) if inp else ""


class Claude(Provider):
    id, name, program, can_ask = "claude", "Claude Code", "claude", True
    BASE = ["-p", "--input-format", "stream-json", "--output-format", "stream-json", "--verbose", "--include-partial-messages",
            "--disallowed-tools", "AskUserQuestion"]

    def command(self, exe, *, level, session, prompt):
        args = [exe, *self.BASE, *levels.plan(self.id, level)["args"], *self.extra_args]
        if session:
            args += ["--resume", session]
        lines = [{"type": "control_request", "request_id": "labapp_init", "request": {"subtype": "initialize"}},
                 {"type": "user", "message": {"role": "user", "content": prompt}, "parent_tool_use_id": None, "session_id": ""}]
        return Command(args, "".join(json.dumps(x, ensure_ascii=False) + "\n" for x in lines), keep_open=True)

    def parse(self, line, turn):
        try:
            ev = json.loads(line)
        except ValueError:
            return []
        if not isinstance(ev, dict):
            return []
        t = ev.get("type")
        out: list[dict] = []
        sid = ev.get("session_id")
        if sid and sid != turn.session:
            turn.session = sid
            out.append({"kind": "session", "id": sid})
        sub = ev.get("parent_tool_use_id")   # (a helper agent's own messages: not the chat's)
        if t == "stream_event" and not sub:
            e = ev.get("event") or {}
            if e.get("type") == "message_start":
                mid = (e.get("message") or {}).get("id")
                if mid:
                    turn.streamed.add(mid)
            elif e.get("type") == "content_block_delta" and (e.get("delta") or {}).get("type") == "text_delta":
                text = e["delta"].get("text", "")
                if text:
                    turn.any_text = True
                    out.append({"kind": "text", "text": text})
        elif t == "assistant" and not sub:
            msg = ev.get("message") or {}
            for block in msg.get("content") or []:
                if block.get("type") == "tool_use":
                    words, detail = tool_words(block.get("name", ""), block.get("input") or {}, turn.cwd)
                    if block.get("name") in ("Bash", "PowerShell"):
                        turn.counts["commands"] += 1
                    if block.get("name") in ("Write", "Edit", "MultiEdit", "NotebookEdit"):
                        turn.counts["changes"] += 1
                    out.append({"kind": "activity", "id": block.get("id", ""), "words": words, "detail": detail, "state": "running"})
                elif block.get("type") == "text" and msg.get("id") not in turn.streamed and block.get("text"):
                    out.append({"kind": "text", "text": ("\n\n" if turn.any_text else "") + block["text"]})
                    turn.any_text = True
        elif t == "user" and not sub:
            content = (ev.get("message") or {}).get("content")
            for block in content if isinstance(content, list) else []:
                if isinstance(block, dict) and block.get("type") == "tool_result":
                    failed = bool(block.get("is_error"))
                    detail = ""
                    if failed:
                        c = block.get("content")
                        detail = _short(c if isinstance(c, str) else " ".join(x.get("text", "") for x in c or [] if isinstance(x, dict)))
                    out.append({"kind": "activity", "id": block.get("tool_use_id", ""), "state": "failed" if failed else "done",
                                **({"detail": detail} if detail else {})})
        elif t == "control_request":
            req = ev.get("request") or {}
            rid = ev.get("request_id", "")
            if req.get("subtype") == "can_use_tool":
                words, detail = ask_words(self.name, req.get("tool_name", ""), req.get("input") or {}, turn.cwd)
                turn.asks[rid] = req
                out.append({"kind": "ask", "id": rid, "tool": req.get("tool_name", ""), "words": words, "detail": detail,
                            "input": req.get("input") or {}})
            else:   # (nothing else is expected: no hooks or MCP servers of the app's own are given)
                out.append({"kind": "reply", "line": json.dumps({"type": "control_response", "response": {
                    "subtype": "error", "request_id": rid, "error": f"The app doesn't handle {req.get('subtype')!r}"}})})
        elif t == "system" and ev.get("subtype") == "api_retry":
            out.append({"kind": "note", "words": f"{self.name} is trying again ({ev.get('error') or 'the service was busy'})."})
        elif t == "result":
            if ev.get("is_error") or (ev.get("subtype") and ev.get("subtype") != "success"):
                words = ev.get("result") if isinstance(ev.get("result"), str) and ev.get("result") else {
                    "error_max_turns": "It stopped: it reached its limit of steps.",
                    "error_during_execution": "It stopped because of an error.",
                }.get(ev.get("subtype"), "It stopped because of an error.")
                if any(w in str(words).lower() for w in SIGNIN_WORDS):
                    words = INSTALL["claude"]["signin"]
                turn.failed = str(words)
                out.append({"kind": "error", "words": _short(words, 1200)})
            elif not turn.any_text and isinstance(ev.get("result"), str) and ev["result"]:
                out.append({"kind": "text", "text": ev["result"]})
                turn.any_text = True
            turn.ended = True
            out.append({"kind": "end"})
        return out

    def answer(self, ask, allow):
        if allow:
            resp = {"behavior": "allow", "updatedInput": ask.get("input") or {}}
        else:
            resp = {"behavior": "deny", "message": "The person said no in the app. Don't try another way to do this; ask them instead."}
        return json.dumps({"type": "control_response", "response": {"subtype": "success", "request_id": ask["id"], "response": resp}})


# Codex -------------------------------------------------------------------------------------------------

class Codex(Provider):
    id, name, program = "codex", "Codex", "codex"

    def command(self, exe, *, level, session, prompt):
        args = [exe, "exec", "--json", "--skip-git-repo-check", *levels.plan(self.id, level)["args"], *self.extra_args]
        if session:
            args += ["resume", session]
        return Command(args + ["-"], prompt)

    def parse(self, line, turn):
        try:
            ev = json.loads(line)
        except ValueError:
            return []
        if not isinstance(ev, dict):
            return []
        t = ev.get("type", "")
        out: list[dict] = []
        if t == "thread.started" and ev.get("thread_id"):
            turn.session = ev["thread_id"]
            out.append({"kind": "session", "id": ev["thread_id"]})
        elif t in ("item.started", "item.updated", "item.completed"):
            it = ev.get("item") or {}
            kind, iid, done = it.get("type"), it.get("id", ""), t == "item.completed"
            status = it.get("status")
            state = "running" if not done else ("failed" if status in ("failed", "declined") else "done")
            if kind in ("agent_message", "assistant_message"):
                text, said = it.get("text") or "", turn.texts.get(iid, "")
                if text.startswith(said) and len(text) > len(said):
                    piece = text[len(said):]
                    if not said and turn.any_text:
                        piece = "\n\n" + piece
                    out.append({"kind": "text", "text": piece})
                    turn.texts[iid] = text
                    turn.any_text = True
            elif kind == "command_execution":
                if done and it.get("exit_code") not in (None, 0):
                    state = "failed"
                if t == "item.started":
                    turn.counts["commands"] += 1
                detail = _short(it.get("command", ""))
                if done and state == "failed" and it.get("aggregated_output"):
                    detail += "\n" + _short(it["aggregated_output"], 600)
                out.append({"kind": "activity", "id": iid, "words": "Running a command", "detail": detail, "state": state})
            elif kind == "file_change":
                changes = it.get("changes") or []
                if done:
                    turn.counts["changes"] += len(changes)
                verbs = {"add": "added", "delete": "deleted", "update": "changed"}
                detail = "\n".join(f"{_rel(c.get('path', ''), turn.cwd)} ({verbs.get(str((c.get('kind') or {}).get('type') if isinstance(c.get('kind'), dict) else c.get('kind')), 'changed')})"
                                   for c in changes if isinstance(c, dict))
                out.append({"kind": "activity", "id": iid, "words": "Changing files", "detail": detail, "state": state})
            elif kind == "mcp_tool_call":
                out.append({"kind": "activity", "id": iid, "words": f"Using {it.get('tool', 'a tool')}", "detail": it.get("server", ""), "state": state})
            elif kind == "web_search":
                out.append({"kind": "activity", "id": iid, "words": "Searching the web", "detail": _short(it.get("query", "")), "state": state})
            elif kind == "todo_list":
                items = it.get("items") or []
                detail = "\n".join(("✓ " if x.get("completed") else "• ") + str(x.get("text", "")) for x in items if isinstance(x, dict))
                out.append({"kind": "activity", "id": iid, "words": "Its plan", "detail": detail, "state": "done" if done else "running"})
            elif kind == "error" and it.get("message"):
                out.append({"kind": "note", "words": _short(it["message"])})
        elif t == "turn.failed":
            words = ((ev.get("error") or {}).get("message")) or "The turn failed."
            if any(w in words.lower() for w in SIGNIN_WORDS):
                words = INSTALL["codex"]["signin"]
            turn.failed = words
            out.append({"kind": "error", "words": _short(words, 1200)})
            turn.ended = True
            out.append({"kind": "end"})
        elif t == "turn.completed":
            turn.ended = True
            out.append({"kind": "end"})
        elif t == "error" and ev.get("message"):
            out.append({"kind": "error", "words": _short(ev["message"], 1200)})
        return out


# Gemini CLI --------------------------------------------------------------------------------------------

GEMINI_TOOLS = {"read_file": "Reading", "read_many_files": "Reading files", "write_file": "Writing", "replace": "Editing",
                "run_shell_command": "Running a command", "glob": "Searching files", "search_file_content": "Searching files",
                "grep": "Searching files", "list_directory": "Listing a folder", "google_web_search": "Searching the web",
                "web_fetch": "Reading a web page"}


class Gemini(Provider):
    id, name, program = "gemini", "Gemini CLI", "gemini"

    def command(self, exe, *, level, session, prompt):
        args = [exe, "--output-format", "stream-json", *levels.plan(self.id, level)["args"], *self.extra_args]
        if session:
            args += ["--resume", session]
        # (the message on its stdin, which it reads when that isn't a terminal and then runs without
        # one: never in its command line, where one starting with "-" would be taken for an option,
        # and Windows' npm launcher, gemini.cmd, would have cmd.exe read it)
        return Command(args, prompt)

    def parse(self, line, turn):
        try:
            ev = json.loads(line)
        except ValueError:
            return []
        if not isinstance(ev, dict):
            return []
        t = ev.get("type")
        out: list[dict] = []
        if t == "init" and ev.get("session_id"):
            turn.session = ev["session_id"]
            out.append({"kind": "session", "id": ev["session_id"]})
        elif t == "message" and ev.get("role") == "assistant" and ev.get("content"):
            if ev.get("delta") or not turn.any_text:
                out.append({"kind": "text", "text": ev["content"]})
                turn.any_text = True
        elif t == "tool_use":
            name = ev.get("tool_name", "")
            params = ev.get("parameters") or {}
            verb = GEMINI_TOOLS.get(name, f"Using {name}")
            path = _rel(str(params.get("file_path") or params.get("absolute_path") or params.get("path") or ""), turn.cwd)
            if name == "run_shell_command":
                turn.counts["commands"] += 1
            if name in ("write_file", "replace"):
                turn.counts["changes"] += 1
            words = f"{verb} {path}".strip() if verb in ("Reading", "Writing", "Editing") else verb
            detail = _short(params.get("command") or params.get("query") or params.get("pattern") or params.get("url") or "")
            out.append({"kind": "activity", "id": ev.get("tool_id", ""), "words": words, "detail": detail, "state": "running"})
        elif t == "tool_result":
            failed = ev.get("status") == "error"
            msg = ((ev.get("error") or {}).get("message")) if failed else ""
            out.append({"kind": "activity", "id": ev.get("tool_id", ""), "state": "failed" if failed else "done", **({"detail": _short(msg)} if msg else {})})
        elif t == "error":
            words = _short(ev.get("message", ""), 1200)
            out.append({"kind": "error" if ev.get("severity") == "error" else "note", "words": words})
        elif t == "result":
            if ev.get("status") == "error":
                words = ((ev.get("error") or {}).get("message")) or "It stopped because of an error."
                if any(w in words.lower() for w in SIGNIN_WORDS):
                    words = INSTALL["gemini"]["signin"]
                turn.failed = words
                out.append({"kind": "error", "words": _short(words, 1200)})
            turn.ended = True
            out.append({"kind": "end"})
        return out


# A custom command --------------------------------------------------------------------------------------

class Custom(Provider):
    """Any other agent, from Settings ▸ AI agents ▸ Custom command. The contract (also in the panel):

    - The command line is split as a shell would (quotes kept together), but no shell runs it.
    - Where an argument holds {prompt}, the message is put there; otherwise the message is sent on
      the program's stdin, which is then closed.
    - Whatever it prints on stdout is shown as its reply, as it comes. A non-zero exit is shown as an
      error, with the last lines it printed on stderr.
    - It runs in the conversation's folder, with LABAPP_AGENT_LEVEL (look, ask, edit, auto),
      LABAPP_AGENT_APP and LABAPP_AGENT_FOLDER set. Each message is a run of its own: the app keeps
      no memory between them (a program can keep its own, by folder)."""

    id, program = "custom", ""

    def __init__(self, name: str = "", command: str = ""):
        self.name = (name or "").strip() or "Custom agent"
        self.line = (command or "").strip()
        self.program = split(self.line)[0] if self.line else ""

    def info(self):
        return {"id": "custom", "name": self.name, "program": self.program, "url": "", "how": "Settings ▸ AI agents ▸ Custom command."}

    def command(self, exe, *, level, session, prompt):
        parts = split(self.line)
        args = [exe] + parts[1:]
        if any("{prompt}" in a for a in args[1:]):
            return Command([args[0]] + [a.replace("{prompt}", prompt) for a in args[1:]], None,
                           env={"LABAPP_AGENT_LEVEL": levels.valid(level)})
        return Command(args, prompt, env={"LABAPP_AGENT_LEVEL": levels.valid(level)})

    def parse(self, line, turn):
        if not line:
            return []
        turn.any_text = True
        return [{"kind": "text", "text": line}]


def split(line: str) -> list[str]:
    try:
        return shlex.split(line, posix=os.name != "nt")
    except ValueError:
        return line.split()


def make(pid: str, custom: dict | None = None) -> Provider:
    if pid == "claude":
        return Claude()
    if pid == "codex":
        return Codex()
    if pid == "gemini":
        return Gemini()
    if pid == "custom":
        c = custom or {}
        return Custom(c.get("name", ""), c.get("command", ""))
    raise ValueError(f"No agent called {pid!r}")
