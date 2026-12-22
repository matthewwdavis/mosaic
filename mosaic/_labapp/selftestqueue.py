"""One self-test at a time on this computer: the runs of prose's, mosaic's and archive's self-tests
(their real windows, PROSE_SMOKE=1 and the like) wait their turn instead of running together. (22 Dec
2026: six whole runs of prose's at once took the computer's load to 100-200, and every one timed out
or failed checks that pass on their own.)

    selftestqueue.wait_turn("prose", only=os.environ.get("PROSE_SELFTEST_ONLY", ""))
                                    # at an app's start, before its window; kept until it ends
    with selftestqueue.wait_turn("prose", only=name):
        subprocess.run([...], timeout=limit)    # a tool that starts the app itself, waiting outside its limit

A whole run has the computer to itself. Runs of a few named checks (only) go together, two at a time,
but never beside a whole run. The turns are in the order the runs came, so neither kind keeps the
other out. A run that waits says so in one line (what it waits for, since when), and again when it
starts; its own time limit starts after that, since the wait is before the window.

    SELFTEST_QUEUE=0          don't wait, and don't keep others waiting (1: wait even on a CI machine)
    SELFTEST_QUEUE_WAIT=120   minutes to wait at most; after them it runs anyway, with a warning
    SELFTEST_QUEUE_SHARE=2    how many runs of named checks may go together
    SELFTEST_QUEUE_DIR=…      the queue's folder (for its own tests)

On a CI machine (CI=true, as GitHub sets it) there's only the one run: no queue. An app started
without its self-test never comes here.

How it works. The queue is a folder in the person's caches (never in an app's own home or cache, which
each run has its own of), with one file per run, numbered in order. A run holds its file's lock
(oslock: fcntl on a Mac and Linux, msvcrt on Windows) as long as it lives, and the system frees that
lock however it ends, a crash included: a file nobody holds is a run that's gone, and the next to look
removes it. Files are made, looked through and removed under one more lock (guard), held for a moment.
Whose turn it is follows from the order alone: a whole run's when no run is ahead of it, one of named
checks' when those ahead are all such runs too, and fewer than may go together. A run that has had its
turn for STUCK_MINUTES is taken as stuck, and those behind it go on without waiting for it. A folder that can't be
used stops nothing: the run says so and goes ahead."""
from __future__ import annotations

import contextlib
import json
import os
import re
import sys
import time

from . import oslock, platform

NAME = "suite-selftest-queue"
WAIT_MINUTES = 120.0   # (a whole run takes 10 to 30 minutes on a Mac in use)
STUCK_MINUTES = 120.0   # (the longest a whole run is given, mosaic's at night, is 100 minutes)
SHARE = 2
POLL = 1.0   # seconds between looks
GUARD_SECONDS = 60.0   # (held for a moment; on a computer at its limit a moment can be long)
OFF, ON = ("0", "off", "no", "false"), ("1", "on", "yes", "true")
HELD = "SELFTEST_QUEUE_HELD"   # (set while a turn is held: what the run starts itself doesn't queue behind it)
ENTRY = re.compile(r"^(\d{20})-(whole|part)-([a-z]+)-(\d+)\.run$")

_kept: list = []   # (an app's turn: held until it ends, not only as long as something refers to it)


def folder() -> str:
    """The queue's folder: the same for every run of this person's on this computer, whatever homes
    and temporary folders a run was given (HOME included)."""
    given = os.environ.get("SELFTEST_QUEUE_DIR")
    if given:
        return given
    if os.name == "nt":
        return platform.cache_dir(NAME)
    import pwd
    home = pwd.getpwuid(os.getuid()).pw_dir
    return os.path.join(home, "Library", "Caches", NAME) if sys.platform == "darwin" else os.path.join(home, ".cache", NAME)


def used() -> bool:
    """Whether a run here queues: not when told not to, not inside a run that has its turn, not on CI."""
    said = os.environ.get("SELFTEST_QUEUE", "").strip().lower()
    if said in OFF or os.environ.get(HELD):
        return False
    if said in ON:
        return True
    return os.environ.get("CI", "").strip().lower() != "true" and os.environ.get("GITHUB_ACTIONS", "").strip().lower() != "true"


def _number(name: str, default: float) -> float:
    try:
        return max(0.0, float(os.environ.get(name) or default))
    except ValueError:
        return default


def _say(line: str) -> None:
    print(f"SELFTEST QUEUE {line}", flush=True)


def _clock(when: float) -> str:
    return time.strftime("%H:%M", time.localtime(when))


def _minutes(seconds: float) -> str:
    return f"{seconds:.0f} s" if seconds < 90 else f"{seconds / 60:.0f} min"


class Turn:
    """A run's place in the queue, then its turn; `with` it, or release(), gives it up (the process
    ending does too)."""

    def __init__(self, app: str, only: str = "", where: str | None = None, share: int = SHARE):
        self.app, self.only, self.where, self.share = app, only, where, max(1, int(share))
        self.whole = not only
        self.waited = 0.0   # seconds
        self.stuck: list[dict] = []   # (runs it doesn't wait for: going on far too long)
        self.path: str | None = None
        self._fd: int | None = None
        self._number = 0

    # The folder's files, always under the guard -----------------------------------------------------

    @contextlib.contextmanager
    def _guard(self):
        fd = os.open(os.path.join(self.where, "guard"), os.O_RDWR | os.O_CREAT, 0o600)
        try:
            until = time.monotonic() + GUARD_SECONDS
            while not oslock.try_lock(fd):
                if time.monotonic() > until:
                    raise TimeoutError("the queue's own lock is held by another program")
                time.sleep(0.02)
            try:
                yield
            finally:
                oslock.unlock(fd)
        finally:
            os.close(fd)

    def _living(self) -> list[dict]:
        """The other runs still there, in order; the files of those that are gone removed."""
        out = []
        for name in sorted(os.listdir(self.where)):
            m = ENTRY.match(name)
            path = os.path.join(self.where, name)
            if not m or path == self.path:
                continue
            try:
                fd = os.open(path, os.O_RDWR)
            except OSError:
                continue
            gone, info = False, {}
            try:
                gone = oslock.try_lock(fd)
                if gone:
                    oslock.unlock(fd)
                else:   # (from the second byte: Windows lets nobody read the one that's locked)
                    try:
                        os.lseek(fd, 1, os.SEEK_SET)
                        info = json.loads(os.read(fd, 4096).decode("utf-8"))
                    except (OSError, ValueError):   # (its words are only for the line that says who's ahead)
                        info = {}
            finally:
                os.close(fd)
            if gone:
                with contextlib.suppress(OSError):
                    os.remove(path)
                continue
            out.append({"number": int(m.group(1)), "whole": m.group(2) == "whole", "app": m.group(3), "pid": int(m.group(4)), **info})
        return out

    def _write(self, **info) -> None:
        data = b" " + json.dumps({"only": self.only[:120], **info}).encode("utf-8")
        os.lseek(self._fd, 0, os.SEEK_SET)
        try:
            os.write(self._fd, data)
            os.ftruncate(self._fd, len(data))
        except OSError:   # (only words, for others' lines)
            pass

    # The place and the turn ---------------------------------------------------------------------------

    def join(self) -> None:
        """A place at the end of the queue."""
        self.where = self.where or folder()
        os.makedirs(self.where, mode=0o700, exist_ok=True)
        with self._guard():
            others = self._living()
            self._number = max([time.time_ns(), *(o["number"] + 1 for o in others)])
            path = os.path.join(self.where, f"{self._number:020d}-{'whole' if self.whole else 'part'}-{self.app}-{os.getpid()}.run")
            fd = os.open(path, os.O_RDWR | os.O_CREAT | os.O_EXCL, 0o600)
            if not oslock.try_lock(fd):   # (a folder where files can't be locked)
                os.close(fd)
                with contextlib.suppress(OSError):
                    os.remove(path)
                raise OSError("files in the queue's folder can't be locked")
            self._fd, self.path = fd, path
            self._write(since=time.time())

    def ahead(self) -> list[dict]:
        """The runs this one waits for: none when it's its turn (which it then takes)."""
        with self._guard():
            before = [o for o in self._living() if o["number"] < self._number]
            self.stuck = [o for o in before if o.get("started") and time.time() - o["started"] > STUCK_MINUTES * 60]
            before = [o for o in before if o not in self.stuck]
            if before and (self.whole or any(o["whole"] for o in before) or len(before) >= self.share):
                return before
            self._write(started=time.time())
            return []

    def wait(self, minutes: float = WAIT_MINUTES, say=_say) -> bool:
        """Wait for this run's turn. False: it runs without one (`minutes` are over)."""
        began, at = time.monotonic(), time.time()
        before: list[dict] = []
        while True:
            try:
                now = self.ahead()
            except TimeoutError:
                now = before or [{}]
            self.waited = time.monotonic() - began
            if not now:
                if self.stuck:
                    say(f"not waiting for {described(self.stuck)}: over {STUCK_MINUTES:.0f} min, so it's probably stuck")
                if before:
                    say(f"this run's turn, after waiting {_minutes(self.waited)}")
                return True
            if not before:
                say(f"waiting since {_clock(at)} for {described(now)}. This run's time limit starts after the wait "
                    f"(at most {minutes:.0f} min; SELFTEST_QUEUE=0 runs without waiting)")
            before = now
            if self.waited >= minutes * 60:
                with contextlib.suppress(OSError):
                    self._write(started=time.time())
                say(f"WARNING: still waiting after {_minutes(self.waited)} for {described(now)}: running anyway, beside "
                    "it. Checks that fail may only be the busy computer")
                return False
            time.sleep(min(POLL, max(0.01, minutes * 60 - self.waited)))

    def release(self) -> None:
        if os.environ.get(HELD) == str(os.getpid()):
            del os.environ[HELD]
        if self in _kept:
            _kept.remove(self)
        fd, self._fd = self._fd, None
        if fd is None:
            return
        try:
            with self._guard():
                os.close(fd)
                fd = None
                os.remove(self.path)
        except OSError:   # (left for the next run to remove)
            pass
        finally:
            if fd is not None:
                os.close(fd)

    def __enter__(self) -> "Turn":
        return self

    def __exit__(self, *exc) -> None:
        self.release()


def described(runs: list[dict]) -> str:
    """What a run waits for, in words: "prose's whole self-test (process 123, running since 10:41)"."""
    if not runs or not runs[0]:
        return "the queue"
    said = []
    for r in runs[:3]:
        what = "whole self-test" if r["whole"] else f"self-test of “{r['only'].lstrip('=')[:60]}”" if r.get("only") else "self-test of some checks"
        when = f", running since {_clock(r['started'])}" if r.get("started") else f", waiting since {_clock(r['since'])}" if r.get("since") else ""
        said.append(f"{r['app']}'s {what} (process {r['pid']}{when})")
    return "; ".join(said) + (f", and {len(runs) - 3} more" if len(runs) > 3 else "")


def wait_turn(app: str, only: str = "") -> Turn:
    """Wait for this run's turn, and keep it until the process ends, or until it's released (`with`).
    only: the checks the run is limited to, in any words ("": the whole self-test)."""
    turn = Turn(app, only.strip(), share=int(_number("SELFTEST_QUEUE_SHARE", SHARE)))
    if not used():
        return turn
    try:
        turn.join()
        turn.wait(_number("SELFTEST_QUEUE_WAIT", WAIT_MINUTES))
    except OSError as exc:
        _say(f"the queue can't be used ({exc}): running without it")
    except BaseException:   # (stopped while waiting: its place given up)
        turn.release()
        raise
    os.environ[HELD] = str(os.getpid())
    _kept.append(turn)
    return turn
