"""The activity list (Settings ▸ AI agents ▸ Agent activity): what an agent read and what it changed, and
when. It records counts and field names, never content: "Claude Code read 25 papers (titles,
authors, journal, year, abstracts)", "The assistant (Claude Opus 5.5) was sent 311 papers in 4
batches", "Claude Code made a proposal: 5 folders, 48 papers".

One line of JSON per entry in a file in the app's settings folder (both the app and the connection
command, while the app is closed, add to it; a line is written in one go).

    log = Activity(path)
    log.add("Claude Code", "read", "Read 25 papers", count=25, fields=["title", "abstract"], library="My Library")
    log.list(limit=100)         newest first
    log.clear()
"""
from __future__ import annotations

import datetime as dt
import json
import os

from .. import kept as _kept

KINDS = ("read", "sent", "proposed", "changed", "refused", "connected")
KEEP = 2000


class Activity:
    def __init__(self, path: str, keep: int = KEEP):
        self.path = path
        self.keep = keep

    def add(self, who: str, kind: str, words: str, **details) -> dict:
        entry = {"time": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), "who": str(who or "An agent")[:80],   # i18n-ignore (a record, kept in English)
                 "kind": kind if kind in KINDS else "read", "words": str(words or "")[:400]}
        for k, v in details.items():
            if v is not None and isinstance(v, (str, int, float, bool, list)):
                entry[k] = v if not isinstance(v, list) else [str(x)[:60] for x in v[:30]]
        line = (json.dumps(entry, ensure_ascii=False) + "\n").encode("utf-8")
        try:
            os.makedirs(os.path.dirname(self.path), exist_ok=True)
            fd = os.open(self.path, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
            try:
                os.write(fd, line)
            finally:
                os.close(fd)
            self._trim()
        except OSError:
            pass
        return entry

    def _lines(self) -> list[str]:
        try:
            with open(self.path, encoding="utf-8") as fh:
                return fh.readlines()
        except OSError:
            return []

    def _trim(self) -> None:
        try:
            if os.path.getsize(self.path) < self.keep * 200:
                return
        except OSError:
            return
        lines = self._lines()
        if len(lines) > self.keep * 1.5:
            tmp = f"{self.path}.{os.getpid()}.tmp"
            with open(tmp, "w", encoding="utf-8") as fh:
                fh.writelines(lines[-self.keep:])
            _kept.replace(tmp, self.path)   # (Windows: tried again while the other process reads it)

    def list(self, limit: int = 200) -> list[dict]:
        out = []
        for line in reversed(self._lines()):
            try:
                e = json.loads(line)
            except ValueError:
                continue
            if isinstance(e, dict):
                out.append(e)
            if len(out) >= limit:
                break
        return out

    def clear(self) -> None:
        try:
            _kept.remove(self.path)
        except OSError:
            pass
