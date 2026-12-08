"""History's backups to GitHub, mosaic's side: where each figure's History goes, and the account
it goes to. The sending itself is the shared engine's (_labapp/historysync.py, through
HistoryService's `backup_target`); this says where.

- **The account** is mosaic's GitHub sign-in, the one its updates use (_labapp/updates.py: a code
  entered on GitHub, kept in the Keychain, renewed when it runs out). Not signed in: nothing is
  sent, Settings ▸ History doesn't offer backups, and nothing asks to sign in but the one line in
  Settings ▸ History that says how. Signing in for backups needs mosaic's GitHub app to be allowed
  to make repositories and write to them (Contents and Administration, read and write); until it
  is, a backup says so in plain words, in History's panel only.
- **One private repository per figure**, made empty the first time it's backed up, named
  `mosaic-<the figure's name>-<the first 8 letters of its History id>` (stable: renaming the file
  later doesn't rename it). Which repository each figure goes to is kept in mosaic's settings
  ("history_backups": {figure id: {"owner", "name"}}), never in the figure. A repository renamed on
  GitHub is followed (GitHub sends its new address); one deleted there is made again, empty, and
  the next backup fills it; GitHub's default branch is set to the Main draft once.
- **`target(doc)`** answers the engine (in its background thread): {"url", "token", "username"},
  or None when not signed in (nothing sent). No connection, a sign-in GitHub refuses or a
  repository it won't make: BackupError with words for the panel's foot (the engine tries again an
  hour on).

**Not set up yet (inert):** mosaic's updates app can only read, so backups wait for a GitHub app
allowed to make and write private repositories (labapp/docs/history-backup-github-app.md, the
steps Matthew does on GitHub). Until its client ID is in mosaic/data/backup.json ("client_id"),
`set_up()` is False: Settings ▸ History says backing up isn't set up and offers no sign-in, the
panel has no backup line, Restore from Backup lists nothing, and nothing is ever sent. Before
turning it on, the sign-in below has to become that app's own (a shared GitHub account helper in
labapp, as prose's backup.Account): today it borrows the updates' sign-in, which GitHub won't let
make repositories. MOSAIC_BACKUP_CLIENT_ID stands in for the file (tests, with the stand-in GitHub).

MOSAIC_UPDATE_API / MOSAIC_UPDATE_WEB point at a stand-in GitHub, as for updates (the tests use
labapp's fakegithub.FakeGitHubSync).
"""
from __future__ import annotations

import json
import os
import re
import threading
import urllib.error
import urllib.parse
import urllib.request

from .._labapp.history import HistoryError

PREF = "history_backups"
USER_AGENT = "mosaic-history"
DATA = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "backup.json")
NOT_SET_UP = "Backing up to GitHub isn't set up in this copy of mosaic yet: it has no GitHub app allowed to make backups."


def config() -> dict:
    """mosaic/data/backup.json (the backup app's client ID), MOSAIC_BACKUP_CLIENT_ID over it."""
    try:
        with open(DATA, encoding="utf-8") as fh:
            data = json.load(fh)
    except (OSError, ValueError):
        data = {}
    data = data if isinstance(data, dict) else {}
    if os.environ.get("MOSAIC_BACKUP_CLIENT_ID"):
        data["client_id"] = os.environ["MOSAIC_BACKUP_CLIENT_ID"]
    return data


class BackupError(HistoryError):
    """Why a figure couldn't be backed up, in words for the History panel."""


class NotSignedIn(BackupError):
    pass


def api_base() -> str:
    from ..updates import api_base as base
    return base()


def web_base() -> str:
    from ..updates import web_base as base
    return base()


def repo_name(name: str | None, ident: str) -> str:
    """A figure's repository's name: mosaic-<its name, slugged>-<its id's first 8 letters>."""
    stem = re.sub(r"\.(mff|mosaic|figasm)$", "", (name or "").strip(), flags=re.I)
    slug = re.sub(r"[^a-z0-9]+", "-", stem.lower()).strip("-")[:60] or "figure"
    short = re.sub(r"[^a-z0-9]", "", ident.lower())[:8] or "x"
    return f"mosaic-{slug}-{short}"


def request(method: str, url: str, token: str | None, body=None, timeout: float = 30):
    """(status, final url, parsed answer or None). GETs follow GitHub's redirects (a renamed
    repository), the sign-in going only to the host first asked; no connection: BackupError."""
    data = json.dumps(body).encode() if body is not None else None
    for _ in range(4):
        req = urllib.request.Request(url, data=data, method=method)
        req.add_header("Accept", "application/vnd.github+json")
        req.add_header("X-GitHub-Api-Version", "2022-11-28")
        req.add_header("User-Agent", USER_AGENT)
        if data is not None:
            req.add_header("Content-Type", "application/json")
        if token:
            req.add_header("Authorization", f"Bearer {token}")
        try:
            with _opener.open(req, timeout=timeout) as resp:
                raw = resp.read()
                return resp.status, url, (json.loads(raw) if raw else None)
        except urllib.error.HTTPError as exc:
            if exc.code in (301, 302, 307, 308) and method == "GET" and exc.headers.get("Location"):
                new = urllib.parse.urljoin(url, exc.headers["Location"])
                if urllib.parse.urlsplit(new).netloc != urllib.parse.urlsplit(url).netloc:
                    token = None   # (never to another host)
                url = new
                continue
            raw = exc.read() if exc.fp else b""
            try:
                parsed = json.loads(raw) if raw else None
            except ValueError:
                parsed = None
            return exc.code, url, parsed
        except (urllib.error.URLError, OSError, TimeoutError) as exc:
            raise BackupError("No connection to GitHub, so it wasn't backed up. It's tried again later.") from exc
    raise BackupError("GitHub kept sending mosaic elsewhere, so it wasn't backed up.")


class _NoRedirects(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None   # (followed by hand above)


_opener = urllib.request.build_opener(_NoRedirects)


def _said(answer) -> str:
    if isinstance(answer, dict):
        msg = answer.get("message") or ""
        errs = "; ".join(str(e.get("message") or e.get("code") or "") for e in answer.get("errors") or [] if isinstance(e, dict))
        return (msg + (f" ({errs})" if errs else "")).strip()
    return ""


class Backups:
    """Where figures are backed up. updater(): mosaic's updates.Updater (its sign-in);
    prefs_get() / prefs_set(d): mosaic's settings. name_of(doc): the figure's name (its file's)."""

    def __init__(self, updater, prefs_get, prefs_set, name_of=None):
        self._updater, self._get, self._set = updater, prefs_get, prefs_set
        self._name_of = name_of or (lambda doc: None)
        self._lock = threading.Lock()

    # The account
    def set_up(self) -> bool:
        """Whether this copy of mosaic has a GitHub app for backups (see the top): if not, nothing is
        offered and nothing is sent. (The editor self-test fakes it through the updater's fake.)"""
        fake = getattr(self._updater(), "fake", None) if self._updater else None
        if isinstance(fake, dict) and "backup_set_up" in fake:
            return bool(fake["backup_set_up"])
        return bool(config().get("client_id"))

    def token(self, refresh: bool = False) -> str | None:
        if not self.set_up():
            return None
        try:
            return self._updater()._token(refresh=refresh)
        except Exception:   # noqa: BLE001 (no keychain to ask, or the sign-in couldn't be renewed: not signed in)
            return None

    def login(self) -> str | None:
        """The GitHub name signed in, or None (asks nothing of GitHub); None while not set up."""
        if not self.set_up():
            return None
        try:
            return self._updater().status().get("signed_in")
        except Exception:   # noqa: BLE001
            return None

    def signed_in(self) -> bool:
        return bool(self.login())

    def _api(self, method: str, path: str, body=None):
        token = self.token()
        if not token:
            raise NotSignedIn("Sign in to GitHub (Settings ▸ History) to back up.")
        status, url, got = request(method, f"{api_base()}/{path.lstrip('/')}", token, body)
        if status == 401:
            token = self.token(refresh=True)
            if not token:
                raise NotSignedIn("The GitHub sign-in ran out: sign in again in Settings ▸ History to back up.")
            status, url, got = request(method, f"{api_base()}/{path.lstrip('/')}", token, body)
            if status == 401:
                raise NotSignedIn("GitHub didn't take mosaic's sign-in: sign in again in Settings ▸ History to back up.")
        return status, url, got

    # Where each figure goes
    def _known(self) -> dict:
        got = (self._get() or {}).get(PREF)
        return dict(got) if isinstance(got, dict) else {}

    def _remember(self, ident: str, place: dict | None) -> None:
        with self._lock:
            known = self._known()
            if place:
                known[ident] = place
            else:
                known.pop(ident, None)
            self._set({PREF: known})

    def place(self, ident: str) -> dict | None:
        """Where a figure's History is backed up ({"owner", "name"}), if it has been."""
        got = self._known().get(ident)
        return got if isinstance(got, dict) and got.get("owner") and got.get("name") else None

    def _repo(self, ident: str) -> dict:
        """The figure's repository, made (empty, private) if it has none or it's gone from GitHub."""
        known = self.place(ident)
        if known:
            status, url, got = self._api("GET", f"repos/{known['owner']}/{known['name']}")
            if status == 200 and isinstance(got, dict):
                now = {"owner": (got.get("owner") or {}).get("login") or known["owner"], "name": got.get("name") or known["name"],
                       "main": known.get("main", False)}
                if (now["owner"], now["name"]) != (known["owner"], known["name"]):   # (renamed or moved on GitHub)
                    self._remember(ident, now)
                return {**now, "default_branch": got.get("default_branch")}
            if status not in (404, 410):
                raise BackupError(self._refused(status, got, "look at the figure's backup on GitHub"))
        login = self.login() or self._whoami()
        want = repo_name(self._name_of(ident), ident)
        status, _, got = self._api("POST", "user/repos", {
            "name": want, "private": True, "auto_init": False, "has_issues": False, "has_wiki": False,
            "has_projects": False,
            "description": "The History of a mosaic figure, backed up by mosaic (please don't change it by hand)"})
        if status in (200, 201) and isinstance(got, dict):
            place = {"owner": (got.get("owner") or {}).get("login") or login, "name": got.get("name") or want, "main": False}
            self._remember(ident, place)
            return place
        if status == 422 and "exist" in _said(got).lower():
            # (made already: by this figure's backup on another computer, say; the engine refuses one
            # holding anything but this figure's History)
            status2, _, there = self._api("GET", f"repos/{login}/{want}")
            if status2 == 200 and isinstance(there, dict):
                place = {"owner": (there.get("owner") or {}).get("login") or login, "name": there.get("name") or want, "main": False}
                self._remember(ident, place)
                return {**place, "default_branch": there.get("default_branch")}
        raise BackupError(self._refused(status, got, "make the figure's backup on GitHub"))

    def _whoami(self) -> str:
        status, _, got = self._api("GET", "user")
        if status == 200 and isinstance(got, dict) and got.get("login"):
            return got["login"]
        raise BackupError(self._refused(status, got, "find out who's signed in"))

    @staticmethod
    def _refused(status: int, got, doing: str) -> str:
        said = _said(got)
        if status == 403 and "integration" in said.lower():
            return (f"mosaic's GitHub sign-in isn't allowed to {doing} yet (its GitHub app needs to be allowed to "
                    "make private backups and write to them), so it wasn't backed up.")
        if status == 403:
            return f"GitHub wouldn't let mosaic {doing}" + (f": {said}" if said else "") + ". It wasn't backed up."
        return f"GitHub couldn't {doing} ({status}{': ' + said if said else ''}), so it wasn't backed up."

    def _main_first(self, ident: str, place: dict) -> None:
        """GitHub makes the first branch it's sent its default: the Main draft's, once it's there."""
        if place.get("main") or place.get("default_branch") in (None, "main"):
            if place.get("default_branch") == "main" and not place.get("main"):
                self._remember(ident, {k: place[k] for k in ("owner", "name")} | {"main": True})
            return
        status, _, _ = self._api("PATCH", f"repos/{place['owner']}/{place['name']}", {"default_branch": "main"})
        if status == 200:
            self._remember(ident, {k: place[k] for k in ("owner", "name")} | {"main": True})

    def target(self, ident: str) -> dict | None:
        """HistoryService's backup_target: where the figure goes now, or None (not signed in)."""
        token = self.token()
        if not token:
            return None
        place = self._repo(ident)
        try:
            self._main_first(ident, place)
        except BackupError:
            pass   # (only GitHub's page's first view: the backup goes ahead)
        token = self.token() or token
        return {"url": f"{web_base()}/{place['owner']}/{place['name']}.git", "token": token, "username": "x-access-token"}

    # Restore from Backup
    def backups(self) -> list[dict]:
        """The signed-in person's figure backups on GitHub: [{"owner", "name", "url", "updated"}],
        newest first (repositories named mosaic-…, made by this). None while not set up."""
        if not self.set_up():
            return []
        out, page = [], 1
        while page <= 10:
            status, _, got = self._api("GET", f"user/repos?per_page=100&page={page}&sort=pushed&affiliation=owner")
            if status != 200 or not isinstance(got, list):
                raise BackupError(self._refused(status, got, "list your backups on GitHub"))
            for r in got:
                if isinstance(r, dict) and str(r.get("name", "")).startswith("mosaic-"):
                    owner = (r.get("owner") or {}).get("login")
                    out.append({"owner": owner, "name": r["name"], "url": f"{web_base()}/{owner}/{r['name']}.git",
                                "updated": r.get("pushed_at") or r.get("updated_at")})
            if len(got) < 100:
                break
            page += 1
        return out

    def remember_restored(self, ident: str, url: str) -> None:
        """A figure's History brought in from a backup: its next backups go back there."""
        m = re.match(r"^.*/([^/]+)/([^/]+?)(?:\.git)?/?$", url.strip())
        if m:
            self._remember(ident, {"owner": m.group(1), "name": m.group(2), "main": True})

    def forget(self, ident: str) -> None:
        self._remember(ident, None)
