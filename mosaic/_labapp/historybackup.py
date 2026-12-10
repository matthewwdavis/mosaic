"""Where each document's History is backed up on GitHub: one private backup per document on the
signed-in person's own account (githubaccount.py's sign-in), for HistoryService's `backup_target`
and the app's File ▸ Restore from Backup…. The sending is historysync.py's; this says where.

- **Made the first time** a document is backed up: private, empty (GitHub adds nothing), named
  from the app and the document (`Naming`: prose's "prose-<its name>-<6 characters of its id>",
  mosaic's "mosaic-<its name>-<8>"), kept when the document is renamed. Its description says whose
  backup it is ("The history of “<name>”, backed up by prose. …"): that's how Restore from Backup
  lists them, and how a backup made on another computer is known again.
- **Which document goes where** is kept in the app's settings (`pref`: {document id: {"owner",
  "name", "id", "main"}}), never in the document. Found again by GitHub's id for it, so a backup
  renamed or moved on GitHub is followed (and an unrelated one given the old name later isn't
  taken for it); one deleted there is made again (the next backup fills it).
- **Never written into what isn't a History backup:** the backup must be the one this document
  was given (same id), or carry this app's mark and this document's id in its name; and private
  (one made public is left alone: said plainly). The engine then refuses one holding anything but
  this document's history (historysync's lease).
- GitHub shows the Main draft first: once a backup has been made, its default branch is set to
  main when the App may (Administration: the suite's own App doesn't have it, Matthew's decision
  of 2026-12-09, so there GitHub's own choice stands); if not, nothing breaks.
- Not signed in, or this copy has no GitHub App: `target` is None and nothing is sent.

Errors come back as BackupError (a HistoryError, so the History service keeps the words for the
panel's foot and its log), `kind` saying which: "offline", "sign_in", "not_allowed", "not_set_up",
"refused" (not a backup / public / archived), "error".
"""
from __future__ import annotations

import re
import threading
import unicodedata
import urllib.parse

from . import githubaccount as gha
from .history import HistoryError


class BackupError(HistoryError):
    """Why a document's backup couldn't be made or found, in words for the person."""

    def __init__(self, text: str, kind: str = "error", missing: list[str] | None = None):
        super().__init__(text)
        self.kind, self.missing = kind, missing or []


def _wrap(exc: gha.GitHubError) -> BackupError:
    kind = ("offline" if isinstance(exc, gha.Offline) else "sign_in" if isinstance(exc, gha.NeedsSignIn)
            else "not_set_up" if isinstance(exc, gha.NotSetUp) else "not_allowed" if isinstance(exc, gha.NotAllowed) else "error")
    return BackupError(str(exc), kind, getattr(exc, "missing", None))


def _speaks(fn):
    """GitHub's errors as BackupError (a HistoryError), the rest left alone."""
    def run(*a, **kw):
        try:
            return fn(*a, **kw)
        except gha.GitHubError as exc:
            raise _wrap(exc) from None
    run.__name__, run.__doc__ = fn.__name__, fn.__doc__
    return run


def slug(name: str | None, chars: int = 40, fallback: str = "document") -> str:
    """A document's name as a GitHub name: plain letters and digits, hyphens between."""
    text = unicodedata.normalize("NFKD", name or "").encode("ascii", "ignore").decode().lower()
    text = re.sub(r"[^a-z0-9]+", "-", text).strip("-")[:chars].strip("-")
    return text or fallback


class Naming:
    """How an app names its backups: "<prefix>-<the document's name>-<the first id_chars of its id>".
    prose: Naming("prose") (6, 40); mosaic: Naming("mosaic", id_chars=8, name_chars=60,
    strip=(".mff", ".mosaic", ".figasm"), fallback="figure")."""

    def __init__(self, prefix: str, id_chars: int = 6, name_chars: int = 40, strip: tuple = (), fallback: str = "document"):
        self.prefix, self.id_chars, self.name_chars = prefix, id_chars, name_chars
        self.strip, self.fallback = tuple(s.lower() for s in strip), fallback

    def short(self, doc: str) -> str:
        return re.sub(r"[^a-z0-9]", "", str(doc).lower())[:self.id_chars] or "x"

    def name(self, doc: str, title: str | None) -> str:
        stem = (title or "").strip()
        for ext in self.strip:
            if stem.lower().endswith(ext):
                stem = stem[:-len(ext)]
        return f"{self.prefix}-{slug(stem, self.name_chars, self.fallback)}-{self.short(doc)}"

    def is_for(self, name: str, doc: str) -> bool:
        """A backup's name made for this document (maybe with -2… after it, the name taken before)."""
        return bool(re.fullmatch(rf"{re.escape(self.prefix)}-.*-{re.escape(self.short(doc))}(-\d+)?", name or ""))


def _owner(repo: dict) -> str | None:
    o = repo.get("owner")
    return o.get("login") if isinstance(o, dict) else o


class Backups:
    """One app's backups on GitHub (see the top). account: a githubaccount.Account; app: its name;
    prefs_get() / prefs_set(d): the app's settings; pref: the key the mapping is kept under
    (prose "historyBackup", mosaic "history_backups"); doc_name(doc): the document's name, for a
    new backup's name and description; last_ok(doc): when it was last backed up (HistoryService's
    backup_state), for showing Main first."""

    def __init__(self, account: gha.Account, app: str, prefs_get, prefs_set, *, pref: str = "historyBackup",
                 naming: Naming | None = None, doc_name=lambda doc: None, last_ok=lambda doc: None):
        self.account, self.app = account, app
        self._prefs_get, self._prefs_set = prefs_get, prefs_set
        self.pref = pref
        self.naming = naming or Naming(app)
        self._doc_name, self._last_ok = doc_name, last_ok
        self.mark = f"backed up by {app}"
        self._lock = threading.Lock()

    # The account
    def ready(self) -> bool:
        """Set up and signed in (asks GitHub nothing): Settings offers backups, the panel shows its line.
        HistoryService(backup_ready=…)."""
        return self.account.set_up() and self.account.signed_in()

    # Which document goes where (the app's settings)
    def mapping(self) -> dict:
        got = (self._prefs_get() or {}).get(self.pref)
        return dict(got) if isinstance(got, dict) else {}

    def place(self, doc: str) -> dict | None:
        got = self.mapping().get(doc)
        return got if isinstance(got, dict) and got.get("owner") and got.get("name") else None

    def _remember(self, doc: str, entry: dict | None) -> None:
        with self._lock:
            m = self.mapping()
            if entry is None:
                m.pop(doc, None)
            else:
                m[doc] = entry
            self._prefs_set({self.pref: m})

    def remember(self, doc: str, repo: dict) -> dict:
        """This document's backup is that one on GitHub (made here, or brought in by Restore from Backup)."""
        old = self.place(doc) or {}
        entry = {"owner": _owner(repo), "name": repo["name"]}
        rid = repo.get("id", old.get("id") if (old.get("owner"), old.get("name")) == (entry["owner"], entry["name"]) else None)
        if rid is not None:
            entry["id"] = rid
        same = old and (old.get("id") == rid if rid is not None and old.get("id") is not None
                        else (old.get("owner"), old.get("name")) == (entry["owner"], entry["name"]))
        if same and (old.get("main") or old.get("main_default")):
            entry["main"] = True
        self._remember(doc, entry)
        return entry

    def forget(self, doc: str) -> None:
        self._remember(doc, None)

    def url(self, entry: dict) -> str:
        return f"{self.account.web_base()}/{entry['owner']}/{entry['name']}.git"

    def description(self, title: str | None) -> str:
        title = (title or "Untitled").strip() or "Untitled"
        if len(title) > 120:
            title = title[:119] + "…"
        return f"The history of “{title}”, {self.mark}. {self.app} writes it: keep it private."

    # The backup itself
    @_speaks
    def target(self, doc: str) -> dict | None:
        """HistoryService's backup_target: {"url", "token", "username"} for this document's backup
        (made the first time, found again, made again if deleted on GitHub), or None while this copy
        isn't set up or isn't signed in (nothing is sent). BackupError in plain words otherwise."""
        if not self.ready():
            return None
        generation = self.account.generation
        if not self.account.token():
            return None   # (GitHub ended the sign-in: forgotten; Settings says to sign in again)
        entry = self.place(doc)
        repo = self._find(entry, doc) if entry else None
        made = repo is None
        if made:
            repo = self._make(doc, entry)   # (made just now, or this document's found under its name: ours)
        self._check(repo, doc, None if made else entry, made)
        entry = self.remember(doc, repo)
        self._main_first(doc, entry, repo)
        token = self.account.token()
        if not token or self.account.generation != generation:
            raise BackupError("Signed out of GitHub, so it wasn't backed up.", "sign_in")
        return {"url": self.url(entry), "token": token, "username": "x-access-token"}

    def _get(self, path: str) -> tuple[int, dict | None]:
        status, _, data = self.account.api("GET", path)
        return status, data if isinstance(data, dict) else None

    def _find(self, entry: dict, doc: str) -> dict | None:
        """The document's backup on GitHub as it is now, or None when it's gone (deleted there).
        By its id when known: a rename or move is followed (GitHub's redirect), and a different one
        given the old name since isn't taken for it."""
        rid = entry.get("id")
        status, repo = self._get(f"repos/{entry['owner']}/{entry['name']}")
        if status == 200 and repo and (rid is None or repo.get("id") == rid):
            return repo
        if status not in (200, 404, 410):
            self._refused(status, repo, "find the document's backup")
        if rid is None:
            return None
        status, repo = self._get(f"repositories/{int(rid)}")   # (GitHub's own redirect target for a renamed one)
        if status == 200 and repo and repo.get("id") == rid:
            return repo
        if status not in (200, 404, 410):
            self._refused(status, repo, "find the document's backup")
        for repo in self._owned():   # (the documented way: the person's own, as this sign-in sees them)
            if repo.get("id") == rid:
                return repo
        return None

    def _make(self, doc: str, entry: dict | None) -> dict:
        """A new private, empty backup for the document (named as before when it was deleted on
        GitHub). A name taken by this app's backup of this document (made on another computer, or
        the app's settings lost) is that backup; taken by anything else, the next name is tried."""
        login = self.account.login()
        base = entry["name"] if entry else self.naming.name(doc, self._doc_name(doc))
        about = self.description(self._doc_name(doc))
        for n in range(1, 10):
            name = base if n == 1 else f"{base}-{n}"
            status, headers, data = self.account.api("POST", "user/repos", {
                "name": name, "private": True, "auto_init": False, "description": about,
                "has_issues": False, "has_projects": False, "has_wiki": False})
            if status in (200, 201) and isinstance(data, dict):
                return data
            if status == 422:   # (the name is taken on the account)
                s2, there = self._get(f"repos/{login}/{name}") if login else (0, None)
                if s2 == 200 and there and self._ours(there, doc):
                    return there
                continue
            self._refused(status, data, "make a private backup", headers)
        raise BackupError("GitHub has things of that name already; rename the document and try again.")

    def _ours(self, repo: dict, doc: str, entry: dict | None = None) -> bool:
        if entry and entry.get("id") is not None and repo.get("id") == entry["id"]:
            return True
        return self.mark in (repo.get("description") or "") and self.naming.is_for(str(repo.get("name") or ""), doc)

    def _check(self, repo: dict, doc: str, entry: dict | None, made: bool = False) -> None:
        """Refused unless it's this document's private backup (see the top)."""
        legacy = entry and entry.get("id") is None and self.mark in (repo.get("description") or "")   # (kept before ids were)
        if not made and not self._ours(repo, doc, entry) and not legacy:
            raise BackupError(f"What's on GitHub under “{repo.get('name')}” isn't {self.app}'s backup of this document, "
                              "so nothing was sent to it.", "refused")
        if repo.get("private") is False or repo.get("visibility") == "public":
            raise BackupError(f"The private backup on GitHub (“{repo.get('name')}”) has been made public, so nothing more is "
                              "sent to it. Make it private again on GitHub to go on backing up.", "refused")
        if repo.get("archived"):
            raise BackupError(f"The private backup on GitHub (“{repo.get('name')}”) is archived there, so nothing can be "
                              "added to it. Unarchive it on GitHub to go on backing up.", "refused")

    def _main_first(self, doc: str, entry: dict, repo: dict) -> None:
        """Once a backup has been made, GitHub shows the Main draft first (it makes the first branch it's
        sent its default). Needs Administration, which the suite's App doesn't have (2026-12-09): GitHub
        refuses, nothing breaks, and it isn't asked again."""
        if entry.get("main") or not self._last_ok(doc):
            return
        branch = repo.get("default_branch")
        if branch and branch != "main":
            try:
                status, _, _ = self.account.api("PATCH", f"repos/{entry['owner']}/{entry['name']}", {"default_branch": "main"})
            except gha.GitHubError:
                return
            if status not in (200, 403, 404):
                return
        self._remember(doc, {**entry, "main": True})

    def _refused(self, status: int, data, doing: str, headers=None):
        text = gha.said(status, data)
        if status in (401,):
            raise BackupError("Sign in to GitHub again (Settings ▸ History).", "sign_in")
        if status == 403 or (status == 404 and doing.startswith("make")):
            want = (headers.get("X-Accepted-GitHub-Permissions") if headers is not None else None) or ""
            installed = None
            try:
                installed = self.account.installation()
            except gha.GitHubError:
                pass
            if installed is None:
                raise BackupError(f"GitHub didn't let {self.app} {doing}: {self.account.app_name()} isn't installed on your "
                                  "GitHub account. Install it there (Settings ▸ History says how).", "not_allowed")
            lacks = gha.missing_needs(installed)
            words = [w for key, w, gh, _ in gha.NEEDS if key in lacks]
            names = [gh for key, w, gh, _ in gha.NEEDS if key in lacks] or ([want] if want else [])
            raise BackupError(f"GitHub didn't let {self.app} {doing}: {self.account.app_name()} hasn't been allowed to "
                              f"{' or '.join(words) or 'do that'} on your account" + (f" (GitHub's names for it: {'; '.join(names)})" if names else "")
                              + ". Until it is, nothing is backed up.", "not_allowed", names)
        raise BackupError(f"GitHub didn't {doing} ({text}).")

    def _owned(self, pages: int = 10):
        for page in range(1, pages + 1):
            status, _, data = self.account.api("GET", f"user/repos?per_page=100&affiliation=owner&sort=pushed&page={page}")
            if status != 200 or not isinstance(data, list):
                if page == 1:
                    self._refused(status, data, "list your private backups")
                return
            yield from (r for r in data if isinstance(r, dict))
            if len(data) < 100:
                return

    # Restore from Backup
    @_speaks
    def list(self) -> list[dict]:
        """The person's backups made by this app, newest first: [{"owner", "name", "id", "title",
        "pushed", "url"}]. Needs a sign-in (BackupError "sign_in")."""
        if not self.account.set_up():
            raise BackupError(self.account.not_set_up_text(), "not_set_up")
        out = []
        for r in self._owned():
            about = r.get("description") or ""
            if self.mark not in about or not str(r.get("name", "")).startswith(f"{self.naming.prefix}-"):
                continue
            m = re.match(r"The history of “(.*)”, ", about, re.I)
            out.append({"owner": _owner(r), "name": r["name"], "id": r.get("id"), "title": m.group(1) if m else r["name"],
                        "pushed": r.get("pushed_at") or r.get("updated_at"), "url": self.url({"owner": _owner(r), "name": r["name"]})})
        return out

    @_speaks
    def source(self, owner: str, name: str) -> dict:
        """{"url", "token", "username"} to bring a backup in (HistoryService.restore_backup); BackupError
        "sign_in" when not signed in. The engine takes in only a document's history from it."""
        token = self.account.token()
        if not token:
            raise BackupError(self.account.reason or "Sign in to GitHub first, in Settings ▸ History.", "sign_in")
        for part in (owner, name):
            if not re.fullmatch(r"[A-Za-z0-9_.-]+", part or ""):
                raise BackupError("That isn't a backup's name on GitHub.")
        return {"url": self.url({"owner": owner, "name": name}), "token": token, "username": "x-access-token"}

    def restored(self, doc: str, owner: str, name: str, repo_id=None) -> dict:
        """A document brought in from its backup: its next backups go back there."""
        return self.remember(doc, {"owner": owner, "name": name, **({"id": repo_id} if repo_id is not None else {})})

    # The app's API for Settings ▸ History's sign-in rows (web/history.js historyAccount)
    def handle(self, action: str, p: dict | None = None):
        """"status" (no question to GitHub), "check" (asks GitHub: installed? allowed?), "sign_in" (a
        code), "sign_in_cancel", "sign_out", "list" (Restore from Backup). BackupError's words for the
        person otherwise."""
        p = p or {}
        a = self.account
        try:
            if action == "status":
                return a.status()
            if action == "check":
                return a.check(force=bool(p.get("force", True)))
            if action == "sign_in":
                a.signin_start()
                return a.status()
            if action == "sign_in_cancel":
                a.signin_cancel()
                return a.status()
            if action == "sign_out":
                a.signout()
                return a.status()
            if action == "list":
                return self.list()
        except gha.GitHubError as exc:
            raise _wrap(exc) from None
        raise BackupError(f"Not something backups do: {action}")


def parse_url(url: str) -> tuple[str, str] | None:
    """(owner, name) of a backup's address on GitHub (https://github.com/<owner>/<name>[.git])."""
    m = re.match(r"^https?://[^/]+/([A-Za-z0-9_.-]+)/([A-Za-z0-9_.-]+?)(?:\.git)?/?$", (url or "").strip())
    return (urllib.parse.unquote(m.group(1)), urllib.parse.unquote(m.group(2))) if m else None
