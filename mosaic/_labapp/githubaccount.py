"""The person's GitHub sign-in through the suite's one GitHub App (prose, mosaic and archive share
it; History's backups use it: historybackup.py). Written once here; each app makes one `Account`.

Signing in is GitHub's device flow: the app asks GitHub for a code, the person types it on GitHub's
page, and the app is given a user access token (no client secret: a desktop app can't keep one, and
GitHub's device flow needs none, nor does renewing a token it gave). GitHub's tokens run out after
8 hours; the app renews them with the refresh token (good for 6 months, a new one each time, the
old one then refused) as they run out, or when GitHub refuses one. A refresh token GitHub won't
take (run out, the person revoked the app on GitHub, or the app's client ID changed) ends the sign-in:
it's forgotten, and the app says to sign in again.

**Where the sign-in is kept:** in the system's credential store (the Mac's Keychain, Windows'
Credential Manager; elsewhere, and with <APP>_KEYSTORE=file as the tests set, a file in the
settings folder only this user can read) via labapp.updates.Keystore, or the store the app hands
in. Never in the app's settings, a document, a backup or a log: no text here says a token.

**One per app, not one for the suite** (decided 2026-12-07, see docs/history-backup-wiring.md): a
Keychain item belongs to the program that made it, and each app is a program of its own, so a
shared item would make the Mac ask "allow prose to use the Keychain item mosaic made?". Each app
signs in once on a computer (GitHub doesn't ask to approve the App again). `service=` names the
item, so the apps could share one later; the refresh is already held by a file lock (`lock_dir`)
and re-read under it, as sharing would need (refresh tokens are used up when used).

The App's Client ID is in githubapp.json beside this file, one for every app (`client_id`, with its
`slug` for the install link and its `name`); <APP>_BACKUP_CLIENT_ID or LABAPP_GITHUB_CLIENT_ID
stand in for it (tests, with labapp.fakegithub). <APP>_GITHUB_API / <APP>_GITHUB_WEB (else
LABAPP_GITHUB_API / LABAPP_GITHUB_WEB) point at a stand-in GitHub.

What the person is shown (`status()["text"]`, `state`), in plain words, never git's:

    not_set_up          this copy of the app has no GitHub App to sign in with
    signed_out          (with why, when GitHub ended it)
    waiting             a code to type on GitHub
    signed_in           signed in as <login>, and the App may make and fill private backups
    not_installed       signed in, but the App isn't installed on the person's GitHub account
    missing_permission  installed, but not allowed to <what> (GitHub's name for it in brackets)
    offline             signed in as <login>; GitHub couldn't be reached to check
"""
from __future__ import annotations

import json
import os
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

CONFIG = os.path.join(os.path.dirname(os.path.abspath(__file__)), "githubapp.json")
API, WEB = "https://api.github.com", "https://github.com"
REFRESH_LIFE = 15897600     # s a refresh token lasts when GitHub doesn't say (6 months)
EARLY = 120                 # s before a token runs out that it's renewed
CHECK_AGAIN = 600           # s a check of the App's installation is trusted for
LOCK_WAIT = 60              # s to wait for another window or app renewing the same sign-in

# What a backup needs of the App, the person's words for it, GitHub's name for what to give it, and
# GitHub's permissions that will do (the suite's App has no Administration, chosen
# 2026-12-09, so it's never what a person is told to give; an App that has it can make backups too)
NEEDS = (
    ("create", "make new private backups", "“Repository creation”: read and write",
     ("repository_creation", "administration")),
    ("contents", "save into its private backups and read them back", "“Contents”: read and write", ("contents",)),
)


class GitHubError(Exception):
    """Why something on GitHub couldn't be done, in words for the person."""


class Offline(GitHubError):
    pass


class NeedsSignIn(GitHubError):
    pass


class NotSetUp(GitHubError):
    pass


class NotAllowed(GitHubError):
    """GitHub refused for want of something the App isn't installed with or allowed to do."""

    def __init__(self, text: str, missing: list[str] | None = None):
        super().__init__(text)
        self.missing = missing or []


def config(env: str | None = None) -> dict:
    """githubapp.json, with the client ID a test or stand-in gives over it."""
    try:
        with open(CONFIG, encoding="utf-8") as fh:
            data = json.load(fh)
    except (OSError, ValueError):
        data = {}
    data = data if isinstance(data, dict) else {}
    for name in ([f"{env}_BACKUP_CLIENT_ID"] if env else []) + ["LABAPP_GITHUB_CLIENT_ID"]:
        if os.environ.get(name):
            data["client_id"] = os.environ[name]
            break
    return data


def _base(env: str | None, which: str, default: str) -> str:
    for name in ([f"{env}_GITHUB_{which}"] if env else []) + [f"LABAPP_GITHUB_{which}"]:
        if os.environ.get(name):
            return os.environ[name].rstrip("/")
    return default


# Asking GitHub --------------------------------------------------------------------------------------

class _NoRedirects(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None   # (followed by hand: a sign-in only ever goes to the host first asked)


_opener = urllib.request.build_opener(_NoRedirects)


def request(method: str, url: str, token: str | None = None, body=None, form: dict | None = None,
            accept: str = "application/vnd.github+json", agent: str = "labapp", timeout: float = 30):
    """(status, headers, the answer as JSON or None). Redirects followed on the same host only (a
    backup renamed or moved on GitHub: GitHub's 301/307), the sign-in never sent elsewhere. Offline
    when GitHub can't be reached."""
    host = urllib.parse.urlsplit(url).netloc
    for _ in range(5):
        headers = {"User-Agent": agent, "Accept": accept, "X-GitHub-Api-Version": "2022-11-28"}
        if token:
            headers["Authorization"] = f"Bearer {token}"
        data = None
        if body is not None:
            data = json.dumps(body).encode("utf-8")
            headers["Content-Type"] = "application/json"
        elif form is not None:
            data = urllib.parse.urlencode(form).encode("ascii")
            headers["Content-Type"] = "application/x-www-form-urlencoded"
        req = urllib.request.Request(url, data=data, headers=headers, method=method)
        try:
            resp = _opener.open(req, timeout=timeout)
            with resp:
                status, got, raw = resp.status, resp.headers, resp.read()
        except urllib.error.HTTPError as err:
            status, got = err.code, err.headers
            try:
                raw = err.read()
            finally:
                err.close()
            if status in (301, 302, 303, 307, 308) and got.get("Location"):
                url = urllib.parse.urljoin(url, got["Location"])
                if urllib.parse.urlsplit(url).netloc != host:
                    raise GitHubError("GitHub sent the app to another address, so nothing was sent there.") from None
                if status == 303:
                    method, body, form = "GET", None, None
                continue
        except (urllib.error.URLError, OSError, TimeoutError):
            raise Offline("GitHub couldn't be reached; check the internet connection.") from None
        try:
            parsed = json.loads(raw or b"null")
        except ValueError:
            parsed = None
        return status, got, parsed
    raise GitHubError("GitHub kept sending the app somewhere else.")


def said(status: int, data) -> str:
    """What GitHub said, in a few words (its message, else its status)."""
    if isinstance(data, dict) and data.get("message"):
        return str(data["message"])
    return f"GitHub answered {status}"


# The account ----------------------------------------------------------------------------------------

class Account:
    """One app's GitHub sign-in through the suite's GitHub App (see the top of this file).

    app: the app's name as the person knows it ("prose"); env: its environment variables' prefix
    ("PROSE"); make_store(service): its credential store for a name (default: labapp.updates.Keystore,
    which the app has configured); service: the name the sign-in is kept under; lock_dir: a folder
    (the app's settings folder) for the lock held while a token is renewed; version: for GitHub's
    User-Agent."""

    def __init__(self, app: str, *, env: str | None = None, make_store=None, service: str | None = None,
                 lock_dir: str | None = None, version: str = "0"):
        self.app, self.env = app, env
        self.service = service or f"{app} GitHub sign-in (backups)"
        self._make_store = make_store
        self.lock_dir = lock_dir
        self.agent = f"{app}/{version}"
        self.lock = threading.RLock()        # (this process: one renewal at a time)
        self._write = threading.Lock()       # (keeping or forgetting the sign-in: never both at once)
        self.generation = 0                  # one more each sign-out: what was under way then isn't kept
        self._creds = ...                    # (the sign-in, once read)
        self._read_at = 0.0
        self.signin: dict | None = None      # the device flow under way
        self.reason: str | None = None       # why GitHub ended the sign-in, until the next one
        self._checked: dict | None = None    # the last look at the App's installation

    # Where things are
    def config(self) -> dict:
        return config(self.env)

    def client_id(self) -> str:
        return str(self.config().get("client_id") or "")

    def set_up(self) -> bool:
        return bool(self.client_id())

    def api_base(self) -> str:
        return _base(self.env, "API", API)

    def web_base(self) -> str:
        return _base(self.env, "WEB", WEB)

    def app_name(self) -> str:
        return str(self.config().get("name") or "the GitHub app")

    def install_url(self) -> str | None:
        """Where the person installs the App on their account (GitHub's page), if its slug is known."""
        slug = self.config().get("slug")
        return f"{self.web_base()}/apps/{urllib.parse.quote(str(slug))}/installations/new" if slug else None

    @property
    def store(self):
        if self._make_store is not None:
            return self._make_store(self.service)
        from .updates import Keystore, _settings_dir
        store = Keystore(self.service, self.app)
        if store.backend == "file":   # (the settings folder made if the app hasn't yet)
            os.makedirs(_settings_dir(), exist_ok=True)
        return store

    # The sign-in kept --------------------------------------------------------------------------------
    def _load(self, fresh: bool = False) -> dict | None:
        if self._creds is None and time.monotonic() - self._read_at > 5:
            fresh = True   # (signed in since, in another window of the app: seen within seconds)
        if fresh or self._creds is ...:
            self._read_at = time.monotonic()
            try:
                text = self.store.get()
                creds = json.loads(text) if text else None
            except Exception:   # noqa: BLE001 (no credential store to ask, or unreadable: not signed in)
                creds = None
            self._creds = creds if isinstance(creds, dict) and creds.get("access_token") else None
        return self._creds

    def signed_in(self) -> bool:
        return bool(self._load())

    def login(self) -> str | None:
        return (self._load() or {}).get("login")

    def _keep(self, data: dict, login: str | None, generation: int) -> dict | None:
        """GitHub's answer kept as the sign-in; None (and nothing kept) if the person signed out meanwhile."""
        now = time.time()
        creds = {"access_token": data["access_token"], "login": login}
        if data.get("expires_in"):
            creds["expires_at"] = now + int(data["expires_in"]) - EARLY
        if data.get("refresh_token"):
            creds["refresh_token"] = data["refresh_token"]
            creds["refresh_expires_at"] = now + int(data.get("refresh_token_expires_in") or REFRESH_LIFE) - EARLY
        if not login:
            status, _, got = request("GET", f"{self.api_base()}/user", creds["access_token"], agent=self.agent)
            creds["login"] = got.get("login") if status == 200 and isinstance(got, dict) else None
        with self._write:
            if generation != self.generation:
                return None
            self.store.set(json.dumps(creds))
            self._creds = creds
            self.reason = None
        return creds

    def _forget(self, reason: str | None = None) -> None:
        with self._write:
            self.generation += 1
            try:
                self.store.delete()
            except Exception:   # noqa: BLE001 (nothing was kept)
                pass
            self._creds = None
            self._checked = None
            self.reason = reason

    def _locked(self):
        """This process's lock and, with lock_dir, a file lock other processes (another window of the
        app, or another app sharing the sign-in) wait on: a refresh token works once."""
        account = self

        class _Held:
            def __enter__(self):
                account.lock.acquire()
                self.fd = None
                if account.lock_dir:
                    from .oslock import try_lock
                    try:
                        os.makedirs(account.lock_dir, exist_ok=True)
                        fd = os.open(os.path.join(account.lock_dir, "github-sign-in.lock"), os.O_RDWR | os.O_CREAT, 0o600)
                    except OSError:
                        return self   # (no folder to lock in: this process's lock only)
                    deadline = time.monotonic() + LOCK_WAIT
                    while not try_lock(fd):
                        if time.monotonic() > deadline:
                            os.close(fd)
                            account.lock.release()
                            raise GitHubError("The GitHub sign-in is busy in another window; try again in a moment.")
                        time.sleep(0.05)
                    self.fd = fd
                return self

            def __exit__(self, *exc):
                if self.fd is not None:
                    from .oslock import unlock
                    unlock(self.fd)
                    os.close(self.fd)
                account.lock.release()
        return _Held()

    def token(self, refresh: bool = False) -> str | None:
        """The sign-in's token, renewed with its refresh token once it has run out (or with refresh,
        GitHub having refused it). None: not signed in, or GitHub ended the sign-in (forgotten,
        `reason` says why). Offline when GitHub can't be reached to renew it (nothing forgotten)."""
        creds = self._load()
        if not creds:
            return None
        if not refresh and time.time() < creds.get("expires_at", float("inf")):
            return creds["access_token"]   # (good for a while yet: nothing to hold or re-read)
        with self._locked():
            used = (self._creds or {}).get("access_token")
            creds = self._load(fresh=True)   # (another window or app may have renewed it meanwhile)
            if not creds:
                return None
            fresh_one = refresh and creds["access_token"] != used
            if fresh_one or (not refresh and time.time() < creds.get("expires_at", float("inf"))):
                return creds["access_token"]
            if not creds.get("refresh_token"):
                if refresh or creds.get("expires_at"):
                    self._forget("GitHub stopped accepting the sign-in. Sign in to GitHub again.")
                    return None
                return creds["access_token"]
            if time.time() >= creds.get("refresh_expires_at", 0):
                self._forget("The GitHub sign-in ran out (after six months). Sign in to GitHub again.")
                return None
            generation = self.generation
            status, _, data = request("POST", f"{self.web_base()}/login/oauth/access_token", accept="application/json",
                                      agent=self.agent, form={"client_id": self.client_id(), "grant_type": "refresh_token",
                                                              "refresh_token": creds["refresh_token"]})
            data = data if isinstance(data, dict) else {}
            if status == 200 and data.get("access_token"):
                kept = self._keep(data, creds.get("login"), generation)
                return kept["access_token"] if kept else None
            if data.get("error") in ("bad_refresh_token", "incorrect_client_credentials", "unauthorized_client"):
                self._forget("GitHub stopped accepting the sign-in (it ran out, or the app was removed on GitHub). "
                             "Sign in to GitHub again.")
                return None
            raise GitHubError(f"GitHub didn't renew the sign-in ({data.get('error_description') or data.get('error') or status}); "
                              "it's tried again later.")

    def api(self, method: str, path: str, body=None):
        """(status, headers, answer) of a request to GitHub's API, signed in; a token GitHub refuses
        is renewed once. NeedsSignIn when there's no sign-in, or GitHub no longer takes it; Offline."""
        token = self.token()
        if not token:
            raise NeedsSignIn(self.reason or "Sign in to GitHub first (Settings ▸ History).")
        url = f"{self.api_base()}/{path.lstrip('/')}"
        status, headers, data = request(method, url, token, body=body, agent=self.agent)
        if status == 401:
            token = self.token(refresh=True)
            if not token:
                raise NeedsSignIn(self.reason or "Sign in to GitHub again (Settings ▸ History).")
            status, headers, data = request(method, url, token, body=body, agent=self.agent)
            if status == 401:
                self._forget("GitHub stopped accepting the sign-in. Sign in to GitHub again.")
                raise NeedsSignIn(self.reason)
        return status, headers, data

    # Signing in (the device flow) -----------------------------------------------------------------------
    def signin_start(self) -> dict:
        """A code to type on GitHub; signing in finishes by itself once it has been typed (poll status())."""
        client = self.client_id()
        if not client:
            raise NotSetUp(self.not_set_up_text())
        status, _, data = request("POST", f"{self.web_base()}/login/device/code", accept="application/json",
                                  agent=self.agent, form={"client_id": client})
        data = data if isinstance(data, dict) else {}
        if status != 200 or not data.get("device_code"):
            raise GitHubError(self._device_words(data.get("error"), data.get("error_description") or status, "start"))
        s = {"user_code": data["user_code"], "uri": data.get("verification_uri") or f"{self.web_base()}/login/device",
             "device_code": data["device_code"], "expires": time.time() + float(data.get("expires_in") or 900),
             "interval": float(data.get("interval") or 5), "state": "waiting", "error": None, "login": None,
             "generation": self.generation}
        self.signin = s
        threading.Thread(target=self._signin_wait, args=(s, client), name=f"{self.app}-github-signin", daemon=True).start()
        return self._public(s)

    @staticmethod
    def _public(s: dict | None) -> dict | None:
        return {k: v for k, v in s.items() if k not in ("device_code", "generation")} if s else None

    def _device_words(self, err, detail, doing: str = "finish") -> str:
        return {
            "device_flow_disabled": f"GitHub didn't {doing} the sign-in: “Enable Device Flow” isn't ticked in the GitHub app's settings.",
            "incorrect_client_credentials": f"GitHub didn't {doing} the sign-in: it doesn't know this copy's GitHub app (its Client ID).",
            "unauthorized_client": f"GitHub didn't {doing} the sign-in: it doesn't know this copy's GitHub app (its Client ID).",
        }.get(err) or f"GitHub didn't {doing} the sign-in ({detail})."

    def _signin_wait(self, s: dict, client: str) -> None:
        while self.signin is s and s["state"] == "waiting":
            time.sleep(s["interval"])
            if self.signin is not s:
                return
            if time.time() > s["expires"]:
                s["state"] = "expired"
                break
            try:
                status, _, data = request("POST", f"{self.web_base()}/login/oauth/access_token", accept="application/json",
                                          agent=self.agent, form={"client_id": client, "device_code": s["device_code"],
                                                                  "grant_type": "urn:ietf:params:oauth:grant-type:device_code"})
            except Offline:
                continue   # (a moment without a connection: asked again)
            data = data if isinstance(data, dict) else {}
            err = data.get("error")
            if data.get("access_token"):
                try:
                    with self._write:
                        if s["generation"] != self.generation or self.signin is not s:
                            return   # (cancelled or signed out meanwhile: nothing kept)
                    kept = self._keep(data, None, s["generation"])
                    if kept is None or self.signin is not s:
                        if kept is not None:
                            self._forget()
                        return
                    self._checked = None
                    s["login"], s["state"] = kept.get("login"), "done"
                except (OSError, GitHubError) as exc:
                    s["state"], s["error"] = "error", f"the sign-in couldn't be kept ({exc})"
            elif err == "authorization_pending":
                continue
            elif err == "slow_down":
                s["interval"] = float(data.get("interval") or s["interval"] + 5)
            else:
                s["state"] = {"expired_token": "expired", "token_expired": "expired", "access_denied": "denied"}.get(err, "error")
                s["error"] = None if s["state"] in ("expired", "denied") else self._device_words(err, data.get("error_description") or err or status)

    def signin_cancel(self) -> None:
        self.signin = None

    def signout(self) -> None:
        """The sign-in forgotten on this computer (the backups on GitHub stay). A renewal or a sign-in
        under way keeps nothing; a backup already sending finishes with the token it was given."""
        self.signin = None
        self._forget()

    # What the person is shown -------------------------------------------------------------------------
    def not_set_up_text(self) -> str:
        # (what it means for the person, and what they can do meanwhile: prose and mosaic have that command)
        return (f"Backing up to a private backup on GitHub isn't set up in this copy of {self.app} yet, so there is "
                "nothing for you to sign in to or turn on, and nothing is sent. What History keeps is on this computer "
                "only. To keep it somewhere else too, File ▸ Export with History… saves a file with its whole history inside.")

    def check(self, force: bool = True) -> dict:
        """Ask GitHub who is signed in and whether the App is installed on their account with what
        backups need (`status()` then says). Never raises: no connection is the "offline" state."""
        if not self.set_up() or not self._load():
            return self.status()
        if not force and self._checked and time.time() - self._checked.get("t", 0) < CHECK_AGAIN:
            return self.status()
        try:
            status, _, me = self.api("GET", "user")
            if status != 200 or not isinstance(me, dict):
                raise GitHubError(f"GitHub didn't say who is signed in ({status}).")
            login = me.get("login")
            if login and login != self.login():
                with self._write:
                    if self._creds:
                        self._creds = {**self._creds, "login": login}
                        self.store.set(json.dumps(self._creds))
            found = self.installation(login)
            self._checked = {"t": time.time(), "login": login, "installed": found is not None,
                             "missing": missing_needs(found) if found else [],
                             "selection": (found or {}).get("repository_selection")}
        except Offline:
            self._checked = {"t": time.time(), "offline": True}
        except NeedsSignIn:
            self._checked = None
        except GitHubError as exc:
            self._checked = {"t": time.time(), "error": str(exc)}
        return self.status()

    def installation(self, login: str | None = None) -> dict | None:
        """The App's installation on the signed-in person's own account (GET /user/installations: the
        ones this sign-in may use), or None."""
        login = login or self.login()
        status, _, data = self.api("GET", "user/installations?per_page=100")
        if status != 200 or not isinstance(data, dict):
            raise GitHubError(f"GitHub didn't say where its app is installed ({said(status, data)}).")
        for inst in data.get("installations") or []:
            account = (inst or {}).get("account") or {}
            if login and str(account.get("login", "")).lower() == login.lower():
                return inst
        return None

    def status(self) -> dict:
        """What Settings shows, without asking GitHub: {"set_up", "state", "text", "login",
        "signin" (the code under way), "install_url", "missing" (GitHub's names), "signed_in"}.
        install_url: the App's install page on GitHub whenever this copy can sign in and the App's
        slug is known (it may be installed on any account, 2026-12-09), else None."""
        s = self.signin
        out = {"set_up": self.set_up(), "signed_in": False, "login": None, "signin": self._public(s),
               "install_url": None, "missing": [], "app": self.app, "github_app": self.app_name()}
        if not out["set_up"]:
            return {**out, "state": "not_set_up", "text": self.not_set_up_text()}
        out["install_url"] = self.install_url()
        if s and s["state"] == "waiting":
            return {**out, "state": "waiting",
                    "text": f"On GitHub, type the code {s['user_code']}, then come back here."}
        if not self._load():
            why = {"expired": "The code ran out before it was typed on GitHub.",
                   "denied": f"GitHub was told not to let {self.app} in."}.get((s or {}).get("state")) or (s or {}).get("error") or self.reason
            return {**out, "state": "signed_out", "why": why,
                    "text": f"{why + ' ' if why else ''}Sign in to GitHub to keep each document's history in a private backup there."}
        login = self.login() or "you"
        out.update(signed_in=True, login=self.login())
        c = self._checked or {}
        if c.get("offline"):
            return {**out, "state": "offline", "text": f"Signed in to GitHub as {login}. GitHub couldn't be reached just now, "
                                                       "so whether backing up works there couldn't be checked."}
        if c and not c.get("error") and not c.get("installed"):
            return {**out, "state": "not_installed",
                    "text": f"Signed in to GitHub as {login}, but {self.app_name()} isn't installed on your GitHub account, "
                            "so nothing can be backed up there yet. Install it on GitHub, then Check Again."}
        if c.get("missing"):
            words = [w for key, w, gh, _ in NEEDS if key in c["missing"]]
            names = [gh for key, w, gh, _ in NEEDS if key in c["missing"]]
            return {**out, "state": "missing_permission", "missing": names,
                    "text": f"Signed in to GitHub as {login}, but {self.app_name()} isn't allowed to {' or '.join(words)} on your "
                            f"account (GitHub's names for it: {'; '.join(names)}). Until it is, nothing is backed up."}
        return {**out, "state": "signed_in",
                "text": f"Signed in to GitHub as {login}: each document's history can go to a private backup of its own there."}


def missing_needs(installation: dict | None) -> list[str]:
    """Which of NEEDS an installation of the App lacks ([] when it has them all)."""
    perms = (installation or {}).get("permissions") or {}
    out = []
    for key, _, _, names in NEEDS:
        if not any(perms.get(n) in ("write", "admin") for n in names):
            out.append(key)
    return out
