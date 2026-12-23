"""Run the editor's scripted self-test in headless Chrome and report the results.

    python tools/ui_selftest.py FILE.svg [FILE2.pdf ...] [DECK.pptx ...] [--chrome PATH] [--shot out.png] [--only objects]

Starts the server, opens the editor with ?selftest=1 (placing the given figure files; PowerPoint's
files, from tests/data/powerpoint, are for the PowerPoint checks), and
prints every SELFTEST line from the browser console. Exit status 1 if anything failed.
On Windows, Chrome runs the same engine as the app window (Edge WebView2).
"""
import argparse
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import urllib.parse

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)


def find_chrome() -> str | None:
    cands = [os.environ.get("CHROME_PATH"), "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
             shutil.which("google-chrome"), shutil.which("google-chrome-stable"), shutil.which("chromium"),
             shutil.which("chromium-browser"), shutil.which("chrome"),
             r"C:\Program Files\Google\Chrome\Application\chrome.exe",
             r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
             r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"]
    return next((c for c in cands if c and os.path.exists(c)), None)


def stand_in_agents(folder: str) -> str | None:
    """The AI agents tab's stand-ins (tests/data/fake_agent.py, a copy of labapp's) as programs called
    claude, codex, gemini and myagent in a folder of their own: copies, never links, so the self-test
    never finds or runs a real agent. None on Windows (they're scripts with a #! line)."""
    src = os.path.join(ROOT, "tests", "data", "fake_agent.py")
    if os.name == "nt" or not os.path.isfile(src):
        return None
    os.makedirs(folder, exist_ok=True)
    for name in ("claude", "codex", "gemini", "myagent"):
        path = os.path.join(folder, name)
        with open(src, encoding="utf-8") as fh, open(path, "w", encoding="utf-8") as dst:
            dst.write(f"#!{sys.executable}\n" + fh.read())
        os.chmod(path, 0o755)
    return folder


def run_selftest(files: list[str], chrome: str, shot: str, out: str, budget: int = 1200000, only: str | None = None,
                 perffiles: list[str] | None = None, timeout: float = 2700, random: str | None = None) -> dict:
    """Returns {"lines": SELFTEST lines, "errors": other console errors, "done": bool, "failed": bool}.

    Runs with its own settings folder, so it never touches ~/.mosaic (autosaves, recent
    files, preferences), and its own clipboard, so it never touches the system's. `budget`: the
    virtual time Chrome gives the page, which skips ahead whenever nothing is happening. The whole
    run took 54 s of it on 2026-11-02 on a Mac (37 s at the start of the month), about 120 s on
    2026-11-13 with autosave's 10 s waits, 216 s on 2026-12-07 with History's Compare, Combine and
    transfer parts (Linux CI ran out of 240 s), more on CI, so keep it well above as checks are added
    (a run that runs out stops without its DONE line). Each part's line is printed as it ends, with the
    real seconds it took; a run longer than `timeout` real seconds is stopped.
    """
    if not os.environ.get("MOSAIC_HOME"):
        os.environ["MOSAIC_HOME"] = tempfile.mkdtemp(prefix="mosaic-selftest-")
    from mosaic.app.api import Api
    from mosaic.app.server import start_server
    os.makedirs(out, exist_ok=True)
    fake_before = os.environ.get("MOSAIC_FAKE_CLIPBOARD")
    os.environ["MOSAIC_FAKE_CLIPBOARD"] = "1"
    selftest_before = os.environ.get("MOSAIC_SELFTEST")
    os.environ["MOSAIC_SELFTEST"] = "1"   # (AI agents: no agent program looked for, only the stand-ins: api.py)
    srv = start_server(Api())
    if selftest_before is None:
        os.environ.pop("MOSAIC_SELFTEST", None)
    else:
        os.environ["MOSAIC_SELFTEST"] = selftest_before
    agents = stand_in_agents(os.path.join(os.path.abspath(out), "agents-bin"))
    query = urllib.parse.urlencode({"selftest": 1, "files": ",".join(os.path.abspath(f) for f in files),
                                    "out": os.path.abspath(out), "finalSelect": "curve", **({"only": only} if only else {}),
                                    # (the made-up plot whose PDF and SVG copies differ: previews matching exports)
                                    "previewfix": os.path.join(ROOT, "tests", "data", "preview_export"),
                                    **({"perffiles": ",".join(os.path.abspath(f) for f in perffiles)} if perffiles else {}),
                                    **({"random": random} if random else {}),
                                    **({"agentbin": agents} if agents else {})})
    url = srv.url + "ui/index.html?" + query
    with tempfile.TemporaryDirectory() as profile:
        cmd = [chrome, "--headless=new", "--disable-gpu", "--no-first-run", "--no-default-browser-check",
               f"--user-data-dir={profile}", "--window-size=1440,900", f"--virtual-time-budget={budget}",
               "--enable-logging=stderr", "--v=0", f"--screenshot={os.path.abspath(shot)}", url]
        if sys.platform.startswith("linux"):
            cmd.insert(1, "--no-sandbox")
        # (Chrome writes its log in UTF-8; Windows would read it in its own code page, which can't
        # take some characters in the checks' names, such as ←)
        proc = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True, encoding="utf-8", errors="replace")
        # (a run that hangs is stopped, and what it said so far still read)
        stop = threading.Timer(timeout, proc.kill)
        stop.start()
        started, before, said = time.monotonic(), 0.0, []
        for line in proc.stderr:
            said.append(line)
            m = re.search(r'CONSOLE[^\n]*?"(SELFTEST PART [^"]*) in [\d.]+ s"', line)
            if m:   # (the page's own seconds are Chrome's virtual ones: the real ones here)
                now = time.monotonic() - started
                print(f"{m.group(1)} in {now - before:.1f} s ({now:.0f} s so far)", flush=True)
                before = now
        proc.wait()
        stop.cancel()
        stderr = "".join(said)
    srv.shutdown()
    if fake_before is None:
        os.environ.pop("MOSAIC_FAKE_CLIPBOARD", None)
    else:
        os.environ["MOSAIC_FAKE_CLIPBOARD"] = fake_before
    lines = [m.group(1) for m in re.finditer(r'CONSOLE[^\n]*?"(SELFTEST(?! PART )[^"]*)"', stderr)]
    # (after the DONE line, Chrome spends what's left of its virtual time and quits for its
    # screenshot, cutting off any request the page still has out: on Windows that surfaces as
    # "Failed to fetch". Only those, only after DONE, aren't the editor's errors)
    done_at = stderr.find('"SELFTEST DONE')
    errors = [m.group(0) for m in re.finditer(r'CONSOLE[^\n]*?"(?!SELFTEST)[^"\n]*(Error|error)[^\n]*', stderr)
              if not (done_at >= 0 and m.start() > done_at and "Failed to fetch" in m.group(0))]
    done = any(line.startswith("SELFTEST DONE") for line in lines)
    return {"lines": lines, "errors": errors, "done": done,
            "failed": (not done) or any(" FAIL " in f" {line} " for line in lines) or bool(errors)}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("files", nargs="+")
    ap.add_argument("--chrome", default=find_chrome())
    ap.add_argument("--shot", default="tools/output/ui_selftest.png")
    ap.add_argument("--out", default="tools/output/selftest")
    ap.add_argument("--budget", type=int, default=1200000, help="virtual time budget, ms (spent only as the page asks for it)")
    ap.add_argument("--only", help="run one part on its own, while working on it (objects: the Objects and Pages lists; slides: "
                    "PowerPoint slides; links: linked files updating; updates: updating mosaic; selection: selecting "
                    "several objects and Select Same; windows: New and Open in windows of their own, a mosaic document "
                    "dropped on the page; rename: renaming the file, and .mff and older documents' extensions; sizes: page sizes, the Size menu and new documents' size; vision: colour "
                    "vision side by side and in command search; export: the window closing after an export, and its note; guides: clicking the rulers for guides, and a guide's right-click menu; pictures: the Style tab's picture menus)")
    ap.add_argument("--random", help="with --only callout or tabs: only those at random, as first run,runs,steps (1,20,60)")
    ap.add_argument("--perffiles", help="with --only previewperf: plots (SVG, each with a PDF copy) to time, comma-separated")
    args = ap.parse_args()
    if not args.chrome:
        print("Chrome not found; pass --chrome PATH")
        return 1
    from mosaic._labapp import selftestqueue
    with selftestqueue.wait_turn("mosaic", only=args.only or ""):   # (its turn among this computer's self-tests)
        res = run_selftest(args.files, args.chrome, args.shot, args.out, args.budget, args.only,
                           args.perffiles.split(",") if args.perffiles else None, random=args.random)
    for line in res["lines"]:
        print(line)
    for e in res["errors"]:
        print("console:", e[:300])
    if not res["done"]:
        print("self-test did not finish (no SELFTEST DONE line)")
    return 1 if res["failed"] else 0


if __name__ == "__main__":
    sys.exit(main())
