"""Messages between the suite's running apps on this computer: prose asks archive to show a reference
("Show in archive"), archive hands prose a citation to insert ("Cite in prose"). The same kind of
channel as each app's single-instance one (prose's app/singleinstance.py): the running app listens on
127.0.0.1 at a port it writes, with a random key, in <its settings>/applink.json (only this account
can read it); a message without the key is ignored. It is a file of its own, beside instance.json,
so it works on a Mac too (where the single-instance listener isn't started) and leaves that one's
messages as they are.

    srv = applink.listen("archive", handler)        # handler(message: dict) -> dict (the reply)
    reply = applink.send("archive", {"action": "show", "library": "...", "id": "r..."})   # None: not running
    applink.release(srv)

Links to a reference: archive://ref/<library id>/<reference id>,
registered with the system as archive's (packaging.AppSpec.url_schemes), so a link in a document,
an email or a web page opens archive at that reference.

    applink.ref_url(lib, ref)          -> "archive://ref/<lib>/<ref>"
    applink.parse_ref_url(url)         -> (lib, ref) | None
    applink.open_ref_url(url)          the system asked to open it (starts archive if it isn't running)

Each app's settings folder: <APP>_HOME when set (tests, the self-test), else the system's own place.
"""
from __future__ import annotations

import json
import os
import re
import secrets
import socket
import socketserver
import subprocess
import sys
import threading

from . import platform as _platform
from . import kept as _kept

FILE = "applink.json"
SCHEME = "archive"
_REF_URL = re.compile(r"^archive://ref/([A-Za-z0-9][A-Za-z0-9\-]{0,63})/([a-z][a-z0-9]{11})/?$")


def settings_dir(app: str) -> str:
    """An app's settings folder, as the app itself works it out (PROSE_HOME, ARCHIVE_HOME, MOSAIC_HOME)."""
    return os.path.abspath(os.environ.get(f"{app.upper()}_HOME") or _platform.settings_dir(app))


def _path(app: str) -> str:
    return os.path.join(settings_dir(app), FILE)


# Links ------------------------------------------------------------------------------------------

def ref_url(library: str, ref_id: str) -> str:
    return f"{SCHEME}://ref/{library}/{ref_id}"


def parse_ref_url(url) -> tuple[str, str] | None:
    """(library id, reference id) from archive://ref/<library>/<id>, or None if it isn't one."""
    m = _REF_URL.match(str(url or "").strip())
    return (m.group(1), m.group(2)) if m else None


def open_ref_url(url: str) -> bool:
    """Hand an archive://ref/ link to the system, which starts archive (or brings it forward) at that
    reference. Only such links: nothing else can be opened this way."""
    if parse_ref_url(url) is None:
        return False
    try:
        if sys.platform == "darwin":
            return subprocess.run(["open", url], capture_output=True, timeout=10).returncode == 0
        if os.name == "nt":
            os.startfile(url)   # noqa: S606 (Windows' own way: the program registered for archive://)
            return True
        subprocess.Popen(["xdg-open", url])
        return True
    except (OSError, subprocess.SubprocessError):
        return False


# Sending -----------------------------------------------------------------------------------------

def running(app: str) -> bool:
    """Whether the app is running and listening (it answers a ping)."""
    return (send(app, {"action": "ping"}, timeout=1.0) or {}).get("ok") is True


def send(app: str, message: dict, timeout: float = 3.0) -> dict | None:
    """A message to the running app; its reply (a dict), or None when it isn't running (or doesn't
    answer)."""
    try:
        with open(_path(app), encoding="utf-8") as fh:
            info = json.load(fh)
        with socket.create_connection(("127.0.0.1", int(info["port"])), timeout=timeout) as s:
            s.sendall(json.dumps({**message, "key": info["key"]}).encode("utf-8") + b"\n")
            s.settimeout(timeout)
            line = s.makefile("r", encoding="utf-8").readline()
        reply = json.loads(line) if line.strip() else None
        return reply if isinstance(reply, dict) else None
    except (OSError, ValueError, KeyError, TypeError):
        return None


# Listening ------------------------------------------------------------------------------------------

class _Handler(socketserver.StreamRequestHandler):
    def handle(self):
        try:
            msg = json.loads(self.rfile.readline(1 << 22) or b"{}")
        except ValueError:
            return
        if not isinstance(msg, dict) or not secrets.compare_digest(str(msg.pop("key", "")), self.server.key):
            return
        if msg.get("action") == "ping":
            reply = {"ok": True, "app": self.server.app}
        else:
            try:
                reply = self.server.handler(msg)
                reply = reply if isinstance(reply, dict) else {"ok": bool(reply)}
            except Exception as exc:   # noqa: BLE001 (said to the app that asked)
                reply = {"ok": False, "error": str(exc) or exc.__class__.__name__}
        try:
            self.wfile.write(json.dumps(reply).encode("utf-8") + b"\n")
            self.wfile.flush()
        except OSError:
            pass


def listen(app: str, handler) -> socketserver.ThreadingTCPServer | None:
    """Answer the suite's other apps (in the background): handler(message) -> reply for each. None if
    it can't listen."""
    try:
        srv = socketserver.ThreadingTCPServer(("127.0.0.1", 0), _Handler)
    except OSError:
        return None
    srv.daemon_threads = True
    srv.key = secrets.token_hex(16)
    srv.app = app
    srv.handler = handler
    path = _path(app)
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        tmp = f"{path}.{os.getpid()}.tmp"
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump({"port": srv.server_address[1], "key": srv.key, "pid": os.getpid()}, fh)
        _kept.replace(tmp, path)   # (Windows: tried again while the other app reads it)
    except OSError:
        srv.server_close()
        return None
    srv.path = path
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv


def release(srv) -> None:
    """Quitting: applink.json goes if it's still this process's, and the listening stops."""
    if srv is None:
        return
    try:
        with open(srv.path, encoding="utf-8") as fh:
            mine = json.load(fh).get("pid") == os.getpid()
        if mine:
            _kept.remove(srv.path)
    except (OSError, ValueError, AttributeError):
        pass
    try:
        srv.shutdown()
        srv.server_close()
    except OSError:
        pass
