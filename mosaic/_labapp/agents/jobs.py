"""Sending work to the assistant in batches: one batch at a time, progress the window can ask for,
Stop between batches, and a failed batch said and the rest carried on.

    run = Run(total_items=311)
    run.step("Settling the folders")                    a first pass (its own words in the progress)
    for batch in batches:
        got = run.batch(batch_refs, lambda: ai.ask_json(...))   None when it failed (run.failed has why)
        if run.stopped: break
    run.progress()   {"state", "words", "done", "total", "batch", "batches", "failed", "stopped"}

A batch whose error means nothing else can work either (no package, the key refused, the model not
available) stops the run: run.fatal says why. A rate limit waits (up to RATE_WAIT seconds, as
the provider asks) and tries that batch once more.
"""
from __future__ import annotations

import threading
import time

from ..i18n import _
from .assistant import AssistantError

FATAL = ("missing", "auth", "model")
RATE_WAIT = 30.0


class Run:
    def __init__(self, total_items: int = 0, batches: int = 0, sleep=time.sleep):
        self.total = total_items
        self.batches = batches
        self.done = 0
        self.batch_no = 0
        self.failed: list[dict] = []
        self.fatal: str | None = None
        self.words = _("Starting")
        self.state = "running"
        self._stop = threading.Event()
        self._sleep = sleep
        self.usage = {"input_tokens": 0, "output_tokens": 0}
        self.requests = 0

    @property
    def stopped(self) -> bool:
        return self._stop.is_set() or self.fatal is not None

    def stop(self) -> None:
        self._stop.set()
        self.words = _("Stopping after this batch…")

    def step(self, words: str) -> None:
        self.words = words

    def _count(self, got: dict) -> None:
        self.requests += 1
        for k in self.usage:
            self.usage[k] += int((got or {}).get("usage", {}).get(k, 0) or 0)

    def call(self, fn):
        """One request outside the batches (the first pass): its answer, or None (a fatal error stops the run)."""
        try:
            got = fn()
            self._count(got)
            return got
        except AssistantError as exc:
            if exc.kind in FATAL:
                self.fatal = exc.words
            self.failed.append({"refs": [], "why": exc.words, "kind": exc.kind, "first_pass": True})
            return None

    def batch(self, refs: list, fn):
        """A batch of items sent: fn() -> the answer. None when it failed (and why is in self.failed)."""
        if self.stopped:
            return None
        self.batch_no += 1
        self.words = _("Batch {n} of {total}", n=self.batch_no, total=self.batches) if self.batches else _("Batch {n}", n=self.batch_no)
        tries = 0
        while True:
            tries += 1
            try:
                got = fn()
                self._count(got)
                self.done += len(refs)
                return got
            except AssistantError as exc:
                if exc.kind == "rate" and tries == 1 and not self._stop.is_set():
                    self.words = _("Waiting: the assistant asked to slow down")
                    self._sleep(min(RATE_WAIT, exc.retry_after or 10.0))
                    continue
                if exc.kind in FATAL:
                    self.fatal = exc.words
                self.failed.append({"refs": list(refs), "why": exc.words, "kind": exc.kind, "batch": self.batch_no})
                self.done += len(refs)
                return None

    def finish(self) -> None:
        self.state = "stopped" if self._stop.is_set() else "failed" if self.fatal else "done"
        self.words = {"stopped": _("Stopped"), "failed": self.fatal or _("Failed"), "done": _("Done")}[self.state]

    def progress(self) -> dict:
        return {"state": self.state, "words": self.words, "done": self.done, "total": self.total, "batch": self.batch_no,
                "batches": self.batches, "failed": len(self.failed), "stopped": self._stop.is_set(), "fatal": self.fatal}
