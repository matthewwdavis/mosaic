"""One conversation with an agent program: each message runs the program once, in the background,
in the conversation's folder; its events wait, numbered, for the panel to ask for them.

    c = Conversation(provider, program="/…/claude", cwd="/…/Paper", env={…})
    c.send("Tidy the methods section", level="ask", preface="…")   starts a turn (Busy if one runs)
    c.progress(after=0)    {"events": [...], "seq", "state": idle|running|asking|stopping, "session", "cwd"}
    c.answer(ask_id, True) Allow (False: Deny) a question the program put
    c.stop()               the whole process group: SIGINT, then SIGTERM, then SIGKILL (Windows: taskkill /T /F)

The next send continues the same conversation through the program's own session id.
"""
from __future__ import annotations

import os
import secrets
import signal
import subprocess
import threading
import time

from ...i18n import _
from ...platform import HIDDEN
from .providers import Command, Provider, Turn

KEEP_EVENTS = 20000
PAGE = 800
STOP_WAIT = 2.0
LINE_MAX = 4 * 1024 * 1024   # (one line of a program's output, at most: the rest of a longer one is dropped)
TEXT_MAX = 64 * 1024         # (one line of a custom command's reply, at most, as said in the chat)
# (Windows: a .cmd or .bat program is run by cmd.exe, which reads these in its command line itself)
CMD_UNSAFE = set('"%!^&|<>\r\n')


class Busy(Exception):
    """A message sent while the agent is still on the last one."""


def lines(stream, limit: int = LINE_MAX):
    """A program's output line by line, none longer than limit (what a longer one has past that is
    dropped, so a program printing without end can't fill the memory)."""
    while True:
        line = stream.readline(limit)
        if not line:
            return
        if len(line) >= limit and not line.endswith("\n"):
            while True:   # (the rest of that line, skipped)
                more = stream.readline(limit)
                if not more or more.endswith("\n"):
                    break
            line += "\n"
        yield line


def batch_unsafe(argv: list[str], nt: bool | None = None) -> bool:
    """Whether a Windows .cmd/.bat program's arguments hold what cmd.exe would act on (a message put
    in its command line could then run commands of its own). nt: as on Windows (None: this system)."""
    if not (os.name == "nt" if nt is None else nt) or not argv or not str(argv[0]).lower().endswith((".cmd", ".bat")):
        return False
    return any(set(str(a)) & CMD_UNSAFE for a in argv[1:])


class Conversation:
    def __init__(self, provider: Provider, program: str, cwd: str, env: dict | None = None, on_turn_end=None):
        self.id = secrets.token_hex(6)
        self.provider = provider
        self.program = program
        self.cwd = cwd
        self.env = env
        self.session: str | None = None
        self.events: list[dict] = []
        self.seq = 0
        self.state = "idle"
        self.turns = 0
        self.asks: dict[str, dict] = {}
        self.said_context: str | None = None
        self.started = time.time()
        self._lock = threading.Lock()
        self._proc: subprocess.Popen | None = None
        self._stdin_open = False
        self._stopping = False
        self._thread: threading.Thread | None = None
        self._on_turn_end = on_turn_end

    # Events ------------------------------------------------------------------------------------------

    def add(self, ev: dict) -> dict:
        with self._lock:
            self.seq += 1
            ev = {**ev, "seq": self.seq}
            self.events.append(ev)
            if len(self.events) > KEEP_EVENTS:
                del self.events[: len(self.events) - KEEP_EVENTS]
        return ev

    def progress(self, after: int = 0) -> dict:
        with self._lock:
            new = [e for e in self.events if e["seq"] > (after or 0)][:PAGE]
            more = bool(new) and new[-1]["seq"] < self.seq
            return {"conversation": self.id, "events": new, "seq": new[-1]["seq"] if new else max(after or 0, 0), "more": more,
                    "state": self.state, "session": bool(self.session), "cwd": self.cwd, "agent": self.provider.id,
                    "agentName": self.provider.name, "asks": [self._public_ask(a) for a in self.asks.values()]}

    @staticmethod
    def _public_ask(a: dict) -> dict:
        return {k: a[k] for k in ("id", "tool", "words", "detail") if k in a}

    @property
    def running(self) -> bool:
        return self.state in ("running", "asking", "stopping")

    # A turn ------------------------------------------------------------------------------------------

    def send(self, text: str, level: str, preface: str = "") -> None:
        with self._lock:
            if self.state != "idle":
                raise Busy(_("{name} is still working on your last message. Wait for it, or press Stop.", name=self.provider.name))
            self.state = "running"
            self._stopping = False
        self.turns += 1
        self.add({"kind": "user", "text": text})
        prompt = f"{preface}\n\n{text}" if preface else text
        cmd = self.provider.command(self.program, level=level, session=self.session, prompt=prompt)
        self._thread = threading.Thread(target=self._run, args=(cmd,), daemon=True, name=f"agentchat-{self.id}")
        self._thread.start()

    def _write(self, line: str, raw: bool = False) -> bool:
        p = self._proc
        if p is None or p.stdin is None or not self._stdin_open:
            return False
        try:
            p.stdin.write(line if raw or line.endswith("\n") else line + "\n")
            p.stdin.flush()
            return True
        except (OSError, ValueError):
            return False

    def _close_stdin(self) -> None:
        p = self._proc
        self._stdin_open = False
        if p is not None and p.stdin is not None:
            try:
                p.stdin.close()
            except (OSError, ValueError):
                pass

    def _run(self, cmd: Command) -> None:
        turn = Turn(self.cwd)
        env = {**(self.env if self.env is not None else os.environ), **cmd.env}
        extra = {"start_new_session": True} if os.name != "nt" else \
            {"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP | HIDDEN.get("creationflags", 0)}
        outcome = "done"
        err_lines: list[str] = []
        if batch_unsafe(cmd.argv):
            self.add({"kind": "error", "words": _("{name} is a .cmd or .bat program, and Windows would read parts of this "
                      "message as commands of its own if it were put in its command line. Take out quotes and the characters "
                      "% ! ^ & | < >, or (a custom command) leave out '{'prompt'}' so the message goes to its input instead.",
                      name=self.provider.name)})
            self._finish("failed", turn)
            return
        try:
            proc = subprocess.Popen(cmd.argv, cwd=self.cwd or None, env=env,
                                          stdin=subprocess.PIPE if cmd.stdin is not None else subprocess.DEVNULL,
                                          stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding="utf-8",
                                          errors="replace", bufsize=1, **extra)
        except OSError as exc:
            self.add({"kind": "error", "words": _("{name} couldn't be started ({why}).", name=self.provider.name, why=str(exc.strerror or exc))})
            self._finish("failed", turn)
            return
        with self._lock:
            self._proc = p = proc
            stopped_early = self._stopping   # (Stop, or the app quitting, while it was being started)
        if stopped_early:
            threading.Thread(target=kill_tree, args=(p,), daemon=True).start()

        def read_err():
            for ln in lines(p.stderr, 64 * 1024):
                err_lines.append(ln.rstrip("\n"))
                del err_lines[:-60]
        threading.Thread(target=read_err, daemon=True).start()
        if cmd.stdin is not None:
            self._stdin_open = True
            if not self._write(cmd.stdin, raw=True) or not cmd.keep_open:
                self._close_stdin()
        try:
            for line in lines(p.stdout):
                if self.provider.id == "custom":
                    if len(line) > TEXT_MAX:
                        line = line[:TEXT_MAX] + "…\n"
                    evs = self.provider.parse(line, turn)
                else:
                    line = line.strip()
                    if not line:
                        continue
                    evs = self.provider.parse(line, turn)
                for ev in evs:
                    self._take(ev, turn)
        except (OSError, ValueError):
            pass
        code = p.wait()
        time.sleep(0.05)   # (stderr's last lines)
        self._close_stdin()
        if self._stopping:
            outcome = "stopped"
            self.add({"kind": "note", "words": _("Stopped.")})
        elif turn.failed:
            outcome = "failed"
        elif code != 0:
            outcome = "failed"
            self.add({"kind": "error", "words": self.provider.explain(code, "\n".join(err_lines))})
        elif not turn.any_text and not turn.ended and self.provider.id != "custom":
            self.add({"kind": "note", "words": _("{name} finished without a reply.", name=self.provider.name)})
        self._finish(outcome, turn)

    def _take(self, ev: dict, turn: Turn) -> None:
        kind = ev.get("kind")
        if kind == "session":
            self.session = ev["id"]
        elif kind == "reply":
            self._write(ev["line"])
        elif kind == "end":
            with self._lock:
                left = list(self.asks.values())
                self.asks.clear()
                if self.state == "asking":
                    self.state = "running"
            for a in left:   # (questions the program no longer waits for)
                self.add({"kind": "answer", "id": a["id"], "allow": False, "words": _("Not answered")})
            self._close_stdin()
        elif kind == "ask":
            with self._lock:
                self.asks[ev["id"]] = ev
                if self.state == "running":
                    self.state = "asking"
            self.add({k: v for k, v in ev.items() if k != "input"})
        else:
            self.add(ev)

    def _finish(self, outcome: str, turn: Turn) -> None:
        with self._lock:
            self.asks.clear()
            self.state = "idle"
            self._proc = None
        self.add({"kind": "done", "outcome": outcome})
        if self._on_turn_end:
            try:
                self._on_turn_end(self, outcome, turn)
            except Exception:   # noqa: BLE001 (the activity list is never worth a failed turn)
                pass

    # Questions and Stop ------------------------------------------------------------------------------

    def answer(self, ask_id: str, allow: bool) -> bool:
        with self._lock:
            ask = self.asks.pop(ask_id, None)
        if ask is None:
            return False
        line = self.provider.answer(ask, bool(allow))
        ok = bool(line) and self._write(line)
        self.add({"kind": "answer", "id": ask_id, "allow": bool(allow) and ok, "words": (_("Allowed") if allow else _("Denied")) if ok else _("Too late: it had stopped")})
        with self._lock:
            if self.state == "asking" and not self.asks:
                self.state = "running"
        return ok

    def stop(self, wait: bool = False) -> None:
        with self._lock:
            if self.state == "idle":
                return
            p = self._proc
            self._stopping = True
            self.state = "stopping"
            self.asks.clear()
        # (not started yet: _run stops it as soon as it is, as _stopping says)
        killer = threading.Thread(target=kill_tree, args=(p,), daemon=True) if p is not None else None
        if killer is not None:
            killer.start()
        if wait:
            if killer is not None:
                killer.join(STOP_WAIT * 3 + 1)
            if self._thread is not None:
                self._thread.join(STOP_WAIT * 3 + 1 if killer is None else 2.0)


def kill_tree(p: subprocess.Popen, wait: float = STOP_WAIT) -> None:
    """The program and everything it started: asked to stop, then told, then made to."""
    if p.poll() is not None:
        return
    if os.name == "nt":
        try:
            subprocess.run(["taskkill", "/T", "/F", "/PID", str(p.pid)], capture_output=True, timeout=10, **HIDDEN)
        except (OSError, subprocess.SubprocessError):
            pass
        try:
            p.kill()
        except OSError:
            pass
        return
    for sig in (signal.SIGINT, signal.SIGTERM, signal.SIGKILL):
        try:
            os.killpg(p.pid, sig)
        except (OSError, ProcessLookupError):
            return
        try:
            p.wait(timeout=wait)
            # (the group may outlive its leader: what's left is asked once more, then made to stop)
            for last in (signal.SIGTERM, signal.SIGKILL):
                try:
                    os.killpg(p.pid, last)
                except (OSError, ProcessLookupError):
                    return
                time.sleep(0.2)
            return
        except subprocess.TimeoutExpired:
            continue
