"""A stand-in for the parts of GitHub that the apps' releases and updates use, for the tests and CI:
the repository and its releases (private, or public), release files through the API (redirected,
like GitHub, to another host that refuses a sign-in, like Amazon S3), the download links of a
public repository (a release's, and releases/latest/download/<name>, which the README's download
button and install.sh/install.ps1 use), and signing in with a code (the device flow) and
refreshing the sign-in.

An app's tools/fake_github.py says which repository it stands in for and calls main():

    python tools/fake_github.py serve FOLDER [--private] [--token TOKEN] [--port-file FILE]

FOLDER holds releases.json (add_release writes it) and the release files. In the tests:

    with FakeGitHub(folder, private=True, owner="matthewwdavis", repo="prose") as gh:
        os.environ["PROSE_UPDATE_API"] = gh.api ...

(mosaic still has its own copy of this, from before it was shared: mosaic/tools/fake_github.py.)
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlsplit


def add_release(folder: str, tag: str, files: list[str], prerelease: bool = False, body: str = "",
                draft: bool = False) -> None:
    """Put a release in FOLDER: its files copied in, and listed in releases.json (newest first)."""
    os.makedirs(folder, exist_ok=True)
    path = os.path.join(folder, "releases.json")
    releases = json.load(open(path)) if os.path.exists(path) else []
    next_id = 1 + max([a["id"] for r in releases for a in r["assets"]] + [0])
    assets = []
    for i, f in enumerate(files):
        name = os.path.basename(f)
        stored = os.path.join(folder, f"{next_id + i}-{name}")
        shutil.copyfile(f, stored)
        assets.append({"id": next_id + i, "name": name, "file": os.path.basename(stored), "size": os.path.getsize(stored)})
    releases.insert(0, {"tag_name": tag, "prerelease": prerelease, "draft": draft, "body": body,
                        "published_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "assets": assets})
    with open(path, "w") as fh:
        json.dump(releases, fh, indent=1)


class _Objects(BaseHTTPRequestHandler):
    """The host release files are redirected to: like S3, it refuses a request carrying a sign-in."""

    def log_message(self, *a):
        pass

    def do_GET(self):
        fake = self.server.fake
        fake.seen.append(("objects", self.path, self.headers.get("Authorization")))
        if self.headers.get("Authorization"):
            return self._send(400, b"Only one auth mechanism allowed")
        name = urlsplit(self.path).path.rsplit("/", 1)[-1]
        path = os.path.join(fake.folder, name)
        if not os.path.isfile(path):
            return self._send(404, b"not found")
        with open(path, "rb") as fh:
            self._send(200, fh.read(), "application/octet-stream")

    def _send(self, code, body, ctype="text/plain"):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


class _GitHub(_Objects):
    """api.github.com and github.com in one."""

    def _json(self, code, obj, headers=None):
        body = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        for k, v in (headers or {}).items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(body)

    def _token(self):
        auth = self.headers.get("Authorization") or ""
        return auth[7:] if auth.startswith("Bearer ") else None

    def _redirect(self, location):
        self.send_response(302)
        self.send_header("Location", location)
        self.send_header("Content-Length", "0")
        self.end_headers()

    def do_GET(self):
        fake = self.server.fake
        url = urlsplit(self.path)
        token = self._token()
        fake.seen.append(("api", self.path, token))
        if token and token not in fake.tokens:
            return self._json(401, {"message": "Bad credentials"})
        allowed = not fake.private or token in fake.tokens
        owner, repo_name = fake.owner, fake.repo
        repo = f"/repos/{owner}/{repo_name}"
        if url.path == "/user":
            return self._json(200, {"login": "early-adopter"}) if token else self._json(401, {"message": "Requires authentication"})
        if url.path == repo:
            return self._json(200, {"private": fake.private}) if allowed else self._json(404, {"message": "Not Found"})
        if url.path == f"{repo}/releases":
            if not allowed:
                return self._json(404, {"message": "Not Found"})
            return self._json(200, [self._release(r) for r in fake.releases()])
        if url.path.startswith(f"{repo}/releases/assets/"):
            if not allowed:
                return self._json(404, {"message": "Not Found"})
            asset = fake.asset(int(url.path.rsplit("/", 1)[-1]))
            if not asset:
                return self._json(404, {"message": "Not Found"})
            if self.headers.get("Accept") != "application/octet-stream":
                return self._json(200, {"id": asset["id"], "name": asset["name"], "size": asset["size"]})
            return self._redirect(f"{fake.objects}/assets/{asset['file']}?signature=fake")
        if url.path.startswith(f"/{owner}/{repo_name}/releases/latest/download/"):
            # The newest full release (not a draft or a test version), as GitHub's "latest": a redirect
            # to that release's own download link, which redirects again to the file host
            if fake.private:
                return self._json(404, {"message": "Not Found"})
            name = url.path.rsplit("/", 1)[-1]
            rel = fake.latest()
            if not rel or not any(a["name"] == name for a in rel["assets"]):
                return self._json(404, {"message": "Not Found"})
            return self._redirect(f"{fake.web}/{owner}/{repo_name}/releases/download/{rel['tag_name']}/{name}")
        if url.path.startswith(f"/{owner}/{repo_name}/releases/download/"):   # a public repository's download links
            if fake.private:
                return self._json(404, {"message": "Not Found"})
            tag, name = url.path.split("/")[-2:]
            rel = next((r for r in fake.releases() if r["tag_name"] == tag), None)
            asset = next((a for a in (rel or {}).get("assets", []) if a["name"] == name), None)
            if not asset:
                return self._json(404, {"message": "Not Found"})
            return self._redirect(f"{fake.objects}/assets/{asset['file']}?signature=fake")
        return self._json(404, {"message": "Not Found"})

    def _release(self, r):
        fake = self.server.fake
        repo = f"{fake.api}/repos/{fake.owner}/{fake.repo}"
        return {**{k: r[k] for k in ("tag_name", "prerelease", "draft", "body", "published_at")},
                "assets": [{"id": a["id"], "name": a["name"], "size": a["size"], "url": f"{repo}/releases/assets/{a['id']}",
                            "browser_download_url": f"{fake.web}/{fake.owner}/{fake.repo}/releases/download/{r['tag_name']}/{a['name']}"}
                           for a in r["assets"]]}

    def do_POST(self):
        fake = self.server.fake
        length = int(self.headers.get("Content-Length") or 0)
        form = {k: v[0] for k, v in parse_qs(self.rfile.read(length).decode()).items()}
        fake.seen.append(("web", self.path, form))
        path = urlsplit(self.path).path
        if path == "/login/device/code":
            if form.get("client_id") != fake.client_id:
                return self._json(200, {"error": "incorrect_client_credentials"})
            fake.polls = 0
            fake.asked_scope = form.get("scope", "")
            return self._json(200, {"device_code": "device-1", "user_code": "WDJB-MJHT",
                                    "verification_uri": f"{fake.web}/login/device", "expires_in": 900,
                                    "interval": fake.interval})
        if path == "/login/oauth/access_token":
            if form.get("grant_type") == "refresh_token":
                if fake.refresh_secret is not None and form.get("client_secret") != fake.refresh_secret:
                    return self._json(200, {"error": "incorrect_client_credentials",
                                            "error_description": "The client_id and/or client_secret passed are incorrect."})
                if form.get("refresh_token") not in fake.refresh_tokens:
                    return self._json(200, {"error": "bad_refresh_token",
                                            "error_description": "The refresh token passed is incorrect or expired."})
                fake.refresh_tokens.discard(form["refresh_token"])   # each is used once, as GitHub's are
                fake.refreshed += 1
                return self._json(200, fake.issue())
            fake.polls += 1
            if fake.device_error:   # (a test's: "expired_token", "device_flow_disabled", "incorrect_device_code"…)
                return self._json(200, {"error": fake.device_error, "error_description": f"stand-in: {fake.device_error}"})
            if fake.slow_down and fake.polls == 1:
                return self._json(200, {"error": "slow_down", "interval": fake.interval * 2})
            if fake.deny:
                return self._json(200, {"error": "access_denied", "error_description": "The user cancelled"})
            if fake.polls <= fake.pending:
                return self._json(200, {"error": "authorization_pending"})
            return self._json(200, fake.issue())
        return self._json(404, {"message": "Not Found"})


class FakeGitHub:
    def __init__(self, folder: str, private: bool = True, tokens=(), client_id: str = "Iv1.test",
                 interval: float = 0.05, pending: int = 2, expires: int | None = 28800,
                 owner: str = "matthewwdavis", repo: str = "app"):
        self.folder, self.private, self.client_id = folder, private, client_id
        self.owner, self.repo = owner, repo
        self.tokens, self.refresh_tokens = set(tokens), set()
        self.interval, self.pending, self.expires = interval, pending, expires
        self.polls, self.deny, self.issued, self.seen = 0, False, 0, []
        self.asked_scope = ""   # (the scope the last device sign-in asked for: the token it gives has it)
        self.device_error, self.slow_down, self.refreshed = None, False, 0
        self.refresh_secret = None   # (a string: refreshing needs that client secret, as GitHub's docs say it does)

    def releases(self) -> list[dict]:
        path = os.path.join(self.folder, "releases.json")
        return json.load(open(path)) if os.path.exists(path) else []

    def latest(self) -> dict | None:
        """GitHub's latest release: the newest that is neither a draft nor a test version (pre-release)."""
        return next((r for r in self.releases() if not r.get("draft") and not r.get("prerelease")), None)

    def asset(self, aid: int) -> dict | None:
        return next((a for r in self.releases() for a in r["assets"] if a["id"] == aid), None)

    def issue(self) -> dict:
        self.issued += 1
        token, refresh = f"ghu_fake{self.issued}", f"ghr_fake{self.issued}"
        self.tokens.add(token)
        out = {"access_token": token, "token_type": "bearer", "scope": getattr(self, "asked_scope", "")}
        if self.expires:
            self.refresh_tokens.add(refresh)
            out.update(expires_in=self.expires, refresh_token=refresh, refresh_token_expires_in=15897600)
        return out

    def start(self) -> "FakeGitHub":
        self._web = ThreadingHTTPServer(("127.0.0.1", 0), _GitHub)
        self._obj = ThreadingHTTPServer(("127.0.0.1", 0), _Objects)
        for srv in (self._web, self._obj):
            srv.fake = self
            threading.Thread(target=srv.serve_forever, daemon=True).start()
        self.api = self.web = f"http://127.0.0.1:{self._web.server_address[1]}"
        self.objects = f"http://localhost:{self._obj.server_address[1]}"   # another host name, as S3 is
        return self

    def stop(self) -> None:
        for srv in (self._web, self._obj):
            srv.shutdown()
            srv.server_close()

    def __enter__(self):
        return self.start()

    def __exit__(self, *exc):
        self.stop()


def main(owner: str, repo: str, argv=None) -> int:
    ap = argparse.ArgumentParser(description=f"A stand-in for GitHub's {owner}/{repo}, for tests")
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("serve")
    s.add_argument("folder")
    s.add_argument("--private", action="store_true")
    s.add_argument("--token", action="append", default=[])
    s.add_argument("--port-file", help="write the API's address here once it's listening")
    args = ap.parse_args(argv)
    fake = FakeGitHub(os.path.abspath(args.folder), private=args.private, tokens=args.token, owner=owner, repo=repo).start()
    print(f"fake GitHub at {fake.api} (files from {fake.objects})", flush=True)
    if args.port_file:
        with open(args.port_file + ".tmp", "w") as fh:
            fh.write(fake.api)
        os.replace(args.port_file + ".tmp", args.port_file)
    try:
        while True:
            time.sleep(3600)
    except KeyboardInterrupt:
        return 0


# The parts of GitHub archive's sync uses: repositories, people and invitations, git over HTTPS, LFS ---------
#
#     with FakeGitHubSync(folder, users={"tok-alice": "alice", "tok-bob": "bob"}) as gh:
#         os.environ["ARCHIVE_GITHUB_API"] = os.environ["ARCHIVE_GITHUB_WEB"] = gh.api
#
# A repository is a bare git repository at FOLDER/repos/<owner>/<name>.git (served with dulwich's own
# git-over-HTTP code: fetch and push work as they do against github.com), its LFS files at
# FOLDER/lfs/<owner>/<name>/<oid>. Signing in with a code (the device flow, FakeGitHub's) gives a
# token for `signin_login`. A token goes as "Authorization: Bearer" to the API, and as Basic
# (any name, the token as password) to git and LFS, as GitHub takes them. LFS uploads and downloads
# go to the other host (like GitHub's storage), which refuses a sign-in. Every request is in `seen`;
# `lfs_bytes` counts what LFS sent and took (GitHub's bandwidth); `offline = True` drops every connection unanswered.
# Gists (archive's Overleaf links): POST /gists, GET/PATCH/DELETE /gists/<id>, writing only with a token
# whose scopes (`scopes`, token -> "repo gist"; a device sign-in's are the scope it asked for, else
# "repo") include "gist", as GitHub's OAuth tokens; GET /user says a token's scopes in X-OAuth-Scopes.
# Each file's raw_url (gist.githubusercontent.com's stand-in) is <web>/gist-raw/<owner>/<id>/raw/<rev>/<name>,
# readable without a sign-in, with or without the revision; `gists` holds them.
# Every repository a git request opens is closed once it's answered; `delete_repository(owner, name)`
# deletes one as GitHub would (rather than removing its folder from under the stand-in: Windows).
#
# For History's backups (labapp/githubaccount.py, historybackup.py) it is also the suite's GitHub App:
# every repository has an id (`repo_id`), found by it at /repositories/<id>; `rename` moves one and the
# old name answers 301 (307 for other methods) to its id, as GitHub does; PATCH sets the default
# branch, visibility, archived, description, name. `install(login, permissions=..., selection="all"
# or "selected")` turns on the App's rules for the tokens signing in gives (`app_tokens`; the `users`
# tokens stay unrestricted, as archive's tests use them): such a token reaches only accounts the App
# is installed on, within its permissions ("Resource not accessible by integration" otherwise), and
# GET /user/installations lists them; with "selected", repositories the App makes are added to it
# (as GitHub's docs say). `uninstall`, `revoke(token)` (a token and every refresh token refused from
# then on), and `before(method, path)`: a test's moment inside a request (signing out mid-backup).
#
# People and their roles: a collaborator's level is "read", "triage", "write", "maintain" or "admin"
# (meta "levels"; none kept = "write"). As on GitHub, the `permission` asked for when inviting (pull /
# triage / push / maintain / admin) is kept only for a repository an organization owns; in a personal
# account every collaborator can write. `orgs` ({org: {login: "admin" | "member"}}) are organizations:
# POST /orgs/<org>/repos, GET /user/orgs; an org's admins manage its repositories. Writing (git send,
# LFS upload) needs "write" or more; managing people needs "admin" (or the owner). A public repository
# (PATCH private: false) can be read by anyone signed in, and its API, git and LFS downloads without a
# sign-in at all. GET /repos/<o>/<n>/collaborators/<u>/permission, PATCH /repos/<o>/<n>/invitations/<id>.

import base64 as _b64
import hashlib as _hashlib
import io as _io


class _ObjectsSync(_Objects):
    """The LFS storage host: GET a file (no sign-in allowed, as GitHub's), PUT one with the upload
    action's own header."""

    def do_GET(self):
        fake = self.server.fake
        path = urlsplit(self.path).path
        if not path.startswith("/lfs/"):
            return super().do_GET()
        fake.seen.append(("lfs-get", path, self.headers.get("Authorization")))
        if fake.offline:
            self.close_connection = True
            return None
        if self.headers.get("Authorization"):
            return self._send(400, b"Only one auth mechanism allowed")
        file = os.path.join(fake.folder, *path.strip("/").split("/"))
        if not os.path.isfile(file):
            return self._send(404, b"not found")
        with open(file, "rb") as fh:
            data = fh.read()
        fake.lfs_bytes["down"] += len(data)
        self._send(200, data, "application/octet-stream")

    def do_PUT(self):
        fake = self.server.fake
        path = urlsplit(self.path).path
        fake.seen.append(("lfs-put", path, self.headers.get("Authorization")))
        # (the file read before any answer: a refusal sent while it is still coming, and the connection
        # closed with it unread, is an aborted connection on Windows, WinError 10053, not a refusal)
        data = self.rfile.read(int(self.headers.get("Content-Length") or 0))
        if self.headers.get("X-Fake-Upload") != "ok" or self.headers.get("Authorization"):
            return self._send(403, b"forbidden")
        oid = path.rsplit("/", 1)[-1]
        if _hashlib.sha256(data).hexdigest() != oid:
            return self._send(422, b"the file's sha256 isn't its oid")
        file = os.path.join(fake.folder, *path.strip("/").split("/"))
        os.makedirs(os.path.dirname(file), exist_ok=True)
        with open(file, "wb") as fh:
            fh.write(data)
        fake.lfs_bytes["up"] += len(data)
        self._send(200, b"")


class _GitHubSync(_GitHub):
    def _login(self):
        """Who is asking: a Bearer token (the API) or Basic with the token as password (git, LFS)."""
        fake = self.server.fake
        auth = self.headers.get("Authorization") or ""
        token = None
        if auth.startswith("Bearer ") or auth.startswith("token "):
            token = auth.split(" ", 1)[1]
        elif auth.startswith("Basic "):
            try:
                token = _b64.b64decode(auth[6:]).decode().split(":", 1)[1]
            except (ValueError, IndexError):
                token = None
        return token, fake.logins.get(token) if token else None

    def _body(self):
        n = int(self.headers.get("Content-Length") or 0)
        raw = self.rfile.read(n) if n else b""
        try:
            return json.loads(raw or b"null")
        except ValueError:
            return None

    def _empty(self, code=204):
        self.send_response(code)
        self.send_header("Content-Length", "0")
        self.end_headers()

    def _route(self, method):
        fake = self.server.fake
        url = urlsplit(self.path)
        path = url.path
        token, login = self._login()
        fake.seen.append((method.lower(), self.path, login))
        if fake.before is not None:
            fake.before(method, path)
        if fake.offline:   # (as if the connection dropped: no answer at all)
            self.close_connection = True
            return True
        if path.endswith(".git") or ".git/" in path:
            return self._git(method, path, url.query, token, login)
        if path in ("/login/device/code", "/login/oauth/access_token"):
            return False   # (FakeGitHub's own)
        if path.startswith("/gist-raw/") and method == "GET":   # (gist.githubusercontent.com: anyone with the link)
            bits = path.split("/")[2:]   # owner, id, "raw", [rev], name
            g = fake.gists.get(bits[1]) if len(bits) >= 4 else None
            name = bits[-1]
            if g is None or name not in g["files"] or bits[2] != "raw":
                return self._send(404, b"404: Not Found")
            return self._send(200, g["files"][name].encode(), "text/plain; charset=utf-8")
        if token and not login:
            return self._json(401, {"message": "Bad credentials"})
        parts = [p for p in path.split("/") if p]
        if not login and method == "GET" and len(parts) == 3 and parts[0] == "repos" and fake.exists(parts[1], parts[2]) \
                and not fake.meta(parts[1], parts[2])["private"]:
            return self._json(200, fake.repo_view(parts[1], parts[2], None))   # (a public repository: anyone)
        if not login:
            return self._json(401, {"message": "Requires authentication"})
        app = fake.app_rules(token)
        if path == "/user" and method == "GET":
            return self._json(200, {"login": login, "id": abs(hash(login)) % 100000}, {"X-OAuth-Scopes": fake.scopes.get(token, "")})
        if parts and parts[0] == "gists":
            return self._gists(method, parts[1:], token, login)
        if path == "/user/installations" and method == "GET":
            if not app:
                return self._json(403, {"message": "You must authenticate with an access token authorized to a GitHub App in order to list installations"})
            inst = fake.installations.get(login)
            return self._json(200, {"total_count": int(inst is not None), "installations": [fake.installation_view(login)] if inst else []})
        if path == "/user/repos" and method == "GET":
            return self._json(200, [fake.repo_view(o, n, login) for o, n in fake.repos()
                                    if fake.access(o, n, login) and fake.app_reaches(token, o, n)])
        if (path == "/user/repos" or (len(parts) == 3 and parts[0] == "orgs" and parts[2] == "repos")) and method == "POST":
            owner = login if path == "/user/repos" else parts[1]
            if owner != login and owner not in fake.orgs_of(login):
                return self._json(404 if owner not in fake.orgs else 403, {"message": "Not Found" if owner not in fake.orgs else "Forbidden"})
            if app and not fake.app_allows(token, owner, ("repository_creation", "administration"), "write"):
                return self._json(403, {"message": "Resource not accessible by integration"},
                                  {"X-Accepted-GitHub-Permissions": "administration=write; repository_creation=write"})
            body = self._body() or {}
            name = str(body.get("name") or "")
            if not name or fake.exists(owner, name):
                return self._json(422, {"message": "Repository creation failed.", "errors": [{"message": "name already exists on this account"}]})
            fake.create(owner, name, private=bool(body.get("private", False)), description=body.get("description") or "")
            if app and (fake.installations.get(owner) or {}).get("selection") == "selected":
                fake.installations[owner]["repositories"].add(fake.repo_id(owner, name))   # (as GitHub's docs say)
            return self._json(201, fake.repo_view(owner, name, login))
        if path == "/user/orgs" and method == "GET":
            return self._json(200, [{"login": o, "id": abs(hash(o)) % 100000} for o in fake.orgs_of(login)])
        if len(parts) == 2 and parts[0] == "repositories" and method == "GET":
            for o, n in fake.repos():
                if str(fake.repo_id(o, n)) == parts[1] and fake.access(o, n, login) and fake.app_reaches(token, o, n):
                    return self._json(200, fake.repo_view(o, n, login))
            return self._json(404, {"message": "Not Found"})
        if len(parts) >= 3 and parts[0] == "repos" and (parts[1], parts[2]) in fake.moved and not fake.exists(parts[1], parts[2]):
            rid = fake.moved[(parts[1], parts[2])]   # (renamed or moved on GitHub: its old address redirects)
            self.send_response(301 if method == "GET" else 307)
            self.send_header("Location", f"{fake.api}/repositories/{rid}" + "".join("/" + p for p in parts[3:])
                             + (f"?{url.query}" if url.query else ""))
            self.send_header("Content-Length", "0")
            self.end_headers()
            return True
        if path == "/user/repository_invitations" and method == "GET":
            return self._json(200, [fake.invitation_view(i) for i in fake.invitations if i["invitee"] == login])
        if len(parts) == 3 and parts[:2] == ["user", "repository_invitations"]:
            inv = next((i for i in fake.invitations if str(i["id"]) == parts[2] and i["invitee"] == login), None)
            if inv is None:
                return self._json(404, {"message": "Not Found"})
            fake.invitations.remove(inv)
            if method == "PATCH":
                m = fake.meta(inv["owner"], inv["repo"])
                m["collaborators"].append(login)
                m.setdefault("levels", {})[login] = inv.get("level") or "write"
                fake.save_meta(inv["owner"], inv["repo"])
            return self._empty()
        if len(parts) >= 3 and parts[0] == "repos":
            owner, name, rest = parts[1], parts[2], parts[3:]
            if not fake.exists(owner, name) or not fake.access(owner, name, login) or not fake.app_reaches(token, owner, name):
                return self._json(404, {"message": "Not Found"})
            meta = fake.meta(owner, name)
            admin = fake.can_manage(owner, name, login)
            if not rest and method == "GET":
                return self._json(200, fake.repo_view(owner, name, login))
            if not rest and method == "PATCH":
                if not admin:
                    return self._json(403, {"message": "Must have admin rights to Repository."})
                if app and not fake.app_allows(token, owner, ("administration",), "write"):
                    return self._json(403, {"message": "Resource not accessible by integration"},
                                      {"X-Accepted-GitHub-Permissions": "administration=write"})
                body = self._body() or {}
                for k in ("private", "archived"):
                    if k in body:
                        meta[k] = bool(body[k])
                for k in ("default_branch", "description"):
                    if k in body:
                        meta[k] = str(body[k])
                fake.save_meta(owner, name)
                if body.get("name") and body["name"] != name:
                    fake.rename(owner, name, str(body["name"]))
                    name = str(body["name"])
                return self._json(200, fake.repo_view(owner, name, login))
            if rest == ["collaborators"] and method == "GET":
                if not fake.is_member(owner, name, login):
                    return self._json(403, {"message": "Must have push access to view repository collaborators."})
                # (GitHub's default affiliation "all": an organization's admins are listed too)
                people = ([owner] if owner not in fake.orgs else sorted(u for u, r in fake.orgs[owner].items() if r == "admin")) + meta["collaborators"]
                return self._json(200, [fake.person_view(owner, name, u) for u in people])
            if rest == ["invitations"] and method == "GET":
                if not admin:
                    return self._json(403, {"message": "Must have admin rights to Repository."})
                return self._json(200, [fake.invitation_view(i) for i in fake.invitations if (i["owner"], i["repo"]) == (owner, name)])
            if len(rest) == 2 and rest[0] == "invitations" and method in ("DELETE", "PATCH"):
                if not admin:
                    return self._json(403, {"message": "Forbidden"})
                inv = next((i for i in fake.invitations if str(i["id"]) == rest[1] and (i["owner"], i["repo"]) == (owner, name)), None)
                if inv is None:
                    return self._json(404, {"message": "Not Found"})
                if method == "DELETE":
                    fake.invitations.remove(inv)
                    return self._empty()
                level = str((self._body() or {}).get("permissions") or "")
                if level not in fake.LEVELS:
                    return self._json(422, {"message": "Validation Failed"})
                inv["level"] = level if owner in fake.orgs else "write"
                return self._json(200, fake.invitation_view(inv))
            if len(rest) == 3 and rest[0] == "collaborators" and rest[2] == "permission" and method == "GET":
                who = rest[1]
                if not fake.is_member(owner, name, who):
                    return self._json(404, {"message": "Not Found"})
                level = fake.level(owner, name, who)
                return self._json(200, {"permission": {"maintain": "write", "triage": "read"}.get(level, level), "role_name": level,
                                        "user": fake.person_view(owner, name, who)})
            if len(rest) == 2 and rest[0] == "collaborators":
                who = rest[1]
                if method == "PUT":
                    if not admin:
                        return self._json(403, {"message": "Must have admin rights to Repository."})
                    if who not in fake.known_users():
                        return self._json(404, {"message": "Not Found"})
                    asked = str((self._body() or {}).get("permission") or "push")
                    level = fake.PERMISSIONS.get(asked)
                    if level is None:
                        return self._json(422, {"message": "Validation Failed"})
                    if owner not in fake.orgs:
                        level = "write"   # (a personal account's collaborators can all write: GitHub ignores the permission)
                    if who == owner:
                        return self._empty()
                    if who in meta["collaborators"]:
                        meta.setdefault("levels", {})[who] = level
                        fake.save_meta(owner, name)
                        return self._empty()
                    pending = next((i for i in fake.invitations if (i["owner"], i["repo"], i["invitee"]) == (owner, name, who)), None)
                    if pending is not None:
                        pending["level"] = level
                        return self._json(201, fake.invitation_view(pending))
                    fake.next_invitation += 1
                    inv = {"id": fake.next_invitation, "owner": owner, "repo": name, "invitee": who, "inviter": login, "level": level}
                    fake.invitations.append(inv)
                    return self._json(201, fake.invitation_view(inv))
                if method == "DELETE":
                    if not admin and who != login:
                        return self._json(403, {"message": "Forbidden"})
                    meta["collaborators"] = [u for u in meta["collaborators"] if u != who]
                    meta.get("levels", {}).pop(who, None)
                    fake.save_meta(owner, name)
                    return self._empty()
        return self._json(404, {"message": "Not Found"})

    def _gists(self, method, rest, token, login):
        """POST /gists, GET / PATCH / DELETE /gists/<id> (GitHub's REST API: write needs the "gist" scope)."""
        fake = self.server.fake
        can_write = "gist" in (fake.scopes.get(token) or "").replace(",", " ").split()
        if method != "GET" and not can_write:
            return self._json(404, {"message": "Not Found"}, {"X-Accepted-OAuth-Scopes": "gist", "X-OAuth-Scopes": fake.scopes.get(token, "")})
        if not rest and method == "POST":
            body = self._body() or {}
            files = body.get("files") or {}
            if not files or not all(isinstance(v, dict) and isinstance(v.get("content"), str) and v["content"] for v in files.values()):
                return self._json(422, {"message": "Validation Failed", "errors": [{"resource": "Gist", "code": "missing_field", "field": "files"}]})
            fake.issued += 1
            gid = f"{fake.issued:032x}"
            fake.gists[gid] = {"owner": login, "description": body.get("description") or "", "public": bool(body.get("public", False)),
                               "files": {n: v["content"] for n, v in files.items()}, "rev": f"{1:040x}"}
            return self._json(201, fake.gist_view(gid))
        gid = rest[0] if len(rest) == 1 else None
        g = fake.gists.get(gid) if gid else None
        if g is None or (method != "GET" and g["owner"] != login):
            return self._json(404, {"message": "Not Found"})
        if method == "GET":
            return self._json(200, fake.gist_view(gid))
        if method == "DELETE":
            del fake.gists[gid]
            return self._empty()
        if method == "PATCH":
            body = self._body() or {}
            for n, v in (body.get("files") or {}).items():
                if v is None:
                    g["files"].pop(n, None)
                elif isinstance(v, dict) and "content" in v:
                    g["files"][v.get("filename") or n] = v["content"]
                    if v.get("filename") and v["filename"] != n:
                        g["files"].pop(n, None)
            if "description" in body:
                g["description"] = body["description"] or ""
            g["rev"] = f"{int(g['rev'], 16) + 1:040x}"
            return self._json(200, fake.gist_view(gid))
        return self._json(404, {"message": "Not Found"})

    def _git(self, method, path, query, token, login):
        """git over HTTP (dulwich's server, in this process) and the LFS batch API."""
        fake = self.server.fake
        before, _, after = path.partition(".git")
        owner_name = before.strip("/").split("/")
        if len(owner_name) != 2 or not fake.exists(*owner_name):
            return self._json(404, {"message": "Repository not found."})
        owner, name = owner_name
        public_read = not fake.meta(owner, name)["private"] and "git-receive-pack" not in (after + query)
        if not login and not public_read:
            self.send_response(401)
            self.send_header("WWW-Authenticate", 'Basic realm="GitHub"')
            self.send_header("Content-Length", "0")
            self.end_headers()
            return True
        if not fake.access(owner, name, login) or not fake.app_reaches(token, owner, name):
            return self._json(404, {"message": "Repository not found."})
        if not fake.app_allows(token, owner, ("contents",), "read"):
            return self._json(403, {"message": "Permission denied."})
        if after == "/info/lfs/objects/batch" and method == "POST":
            return self._lfs_batch(owner, name, login)
        if after.startswith("/info/lfs/verify/") and method == "POST":
            oid = after.rsplit("/", 1)[-1]
            ok = os.path.isfile(os.path.join(fake.folder, "lfs", owner, name, oid))
            return self._json(200 if ok else 404, {} if ok else {"message": "Object not found"})
        if "git-receive-pack" in (after + query) and (not fake.can_push(owner, name, login)
                                                      or not fake.app_allows(token, owner, ("contents",), "write")):
            return self._json(403, {"message": "Permission denied"})
        n = int(self.headers.get("Content-Length") or 0)
        body = self.rfile.read(n) if n else b""
        if self.headers.get("Transfer-Encoding") == "chunked":
            body = self._dechunk()
        environ = {"REQUEST_METHOD": method, "PATH_INFO": path, "QUERY_STRING": query, "SERVER_NAME": "127.0.0.1",
                   "SERVER_PORT": "0", "SERVER_PROTOCOL": "HTTP/1.1", "CONTENT_LENGTH": str(len(body)),
                   "CONTENT_TYPE": self.headers.get("Content-Type") or "", "wsgi.input": _io.BytesIO(body),
                   "wsgi.errors": _io.StringIO(), "wsgi.url_scheme": "http", "wsgi.version": (1, 0),
                   "wsgi.multithread": True, "wsgi.multiprocess": False, "wsgi.run_once": False}
        for k, v in self.headers.items():
            environ["HTTP_" + k.upper().replace("-", "_")] = v
        environ.pop("HTTP_TRANSFER_ENCODING", None)
        environ.pop("HTTP_CONTENT_LENGTH", None)
        got = {"status": "500", "headers": []}
        out = []

        def start_response(status, headers, exc_info=None):
            got["status"], got["headers"] = status, headers
            return out.append
        with fake.git_lock:
            try:
                result = fake.git_app()(environ, start_response)
                try:
                    for chunk in result:
                        out.append(chunk)
                finally:
                    if hasattr(result, "close"):
                        result.close()
            finally:   # (every repository the request opened closed, an error or not: Windows
                fake._close_opened()   # won't delete a pack that's open or mapped)
        data = b"".join(out)
        if "git-receive-pack" in path and method == "POST" and got["status"].startswith("200"):
            fake.meta(owner, name)["pushed_at"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
            fake.save_meta(owner, name)
        self.send_response(int(got["status"].split()[0]))
        for k, v in got["headers"]:
            if k.lower() not in ("content-length", "transfer-encoding"):
                self.send_header(k, v)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)
        return True

    def _dechunk(self) -> bytes:
        self._chunks_read = True
        data = b""
        while True:
            size = int(self.rfile.readline().strip() or b"0", 16)
            if size == 0:
                self.rfile.readline()
                return data
            data += self.rfile.read(size)
            self.rfile.readline()

    def _lfs_batch(self, owner, name, login):   # (LFS files are plain files, opened and closed here: no repository)
        fake = self.server.fake
        req = self._body() or {}
        op = req.get("operation")
        if op == "upload" and not (fake.can_push(owner, name, login) and fake.app_allows(self._login()[0], owner, ("contents",), "write")):
            return self._json(403, {"message": "You must have push access to upload."})
        objs = []
        for o in req.get("objects") or []:
            oid, size = str(o.get("oid")), int(o.get("size") or 0)
            have = os.path.join(fake.folder, "lfs", owner, name, oid)
            href = f"{fake.objects}/lfs/{owner}/{name}/{oid}"
            entry = {"oid": oid, "size": size, "authenticated": True}
            if op == "download":
                if os.path.isfile(have):
                    entry["actions"] = {"download": {"href": href, "expires_in": 3600}}
                else:
                    entry["error"] = {"code": 404, "message": "Object does not exist"}
            elif not os.path.isfile(have):
                entry["actions"] = {"upload": {"href": href, "header": {"X-Fake-Upload": "ok"}, "expires_in": 3600},
                                    "verify": {"href": f"{fake.web}/{owner}/{name}.git/info/lfs/verify/{oid}",
                                               "header": {"Authorization": self.headers.get("Authorization")}}}
            objs.append(entry)
        body = json.dumps({"transfer": "basic", "objects": objs, "hash_algo": "sha256"}).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/vnd.git-lfs+json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)
        return True

    # Every request's body is read to its end before the connection is left, answered early or not: a
    # refusal (401, 403, 404) or a short answer (LFS verify) sent while the body is still unread makes
    # Windows abort the connection (WinError 10053/10054), which archive rightly calls "couldn't be
    # reached". Not when the stand-in plays "offline" (no answer at all, as a dropped connection).
    def _whole(self, method):
        real = self.rfile
        chunked = (self.headers.get("Transfer-Encoding") or "").lower() == "chunked"
        body = real if chunked else _Counted(real, int(self.headers.get("Content-Length") or 0))
        self.rfile, self._chunks_read = body, False
        out = None
        try:
            out = self._route(method)
            return out
        finally:
            self.rfile = real
            # (False: FakeGitHub's own routes answer it, and read the body themselves)
            if out is not False and not self.server.fake.offline:
                try:
                    if chunked:
                        if not self._chunks_read:
                            self._dechunk()
                    else:
                        body.drain()
                except (OSError, ValueError):
                    self.close_connection = True

    def do_GET(self):
        if self._whole("GET") is False:
            return super().do_GET()

    def do_POST(self):
        if self._whole("POST") is False:
            return super().do_POST()

    def do_PUT(self):
        self._whole("PUT")

    def do_PATCH(self):
        self._whole("PATCH")

    def do_DELETE(self):
        self._whole("DELETE")


class _Counted:
    """A request's body as the handler reads it: never past its Content-Length; the rest read by drain()."""

    def __init__(self, raw, length: int):
        self.raw, self.left = raw, max(0, length)

    def read(self, n: int | None = -1) -> bytes:
        if n is None or n < 0 or n > self.left:
            n = self.left
        data = self.raw.read(n) if n else b""
        self.left -= len(data)
        return data

    def readline(self, limit: int = -1) -> bytes:
        if limit is None or limit < 0 or limit > self.left:
            limit = self.left
        data = self.raw.readline(limit) if limit else b""
        self.left -= len(data)
        return data

    def drain(self) -> None:
        while self.left > 0:
            data = self.raw.read(min(self.left, 1 << 16))
            if not data:
                return
            self.left -= len(data)


class _LfsCheck:
    """GitHub's GH008: a push whose new checkpoints hold an LFS pointer to a file GitHub hasn't been
    sent is refused (dulwich's server runs this as the "update" hook, once the objects are in)."""

    def __init__(self, repo, lfs_dir):
        self.repo, self.lfs_dir = repo, lfs_dir

    def _pointers(self, tree_id, prefix=b""):
        import re
        import stat as _stat
        for item in self.repo[tree_id].items():
            if _stat.S_ISDIR(item.mode):
                if prefix or item.path == b"files":
                    yield from self._pointers(item.sha, prefix + item.path + b"/")
            elif prefix:
                m = re.match(rb"^version https://git-lfs\.github\.com/spec/v1\noid sha256:([0-9a-f]{64})\n", self.repo[item.sha].data)
                if m:
                    yield m.group(1).decode()

    def execute(self, ref, old, new):
        from dulwich.errors import HookError
        if new == b"0" * 40:
            return b"", b""
        exclude = [old] if old != b"0" * 40 and old in self.repo.object_store else []
        missing = set()
        for entry in self.repo.get_walker(include=[new], exclude=exclude):
            for oid in self._pointers(entry.commit.tree):
                if not os.path.isfile(os.path.join(self.lfs_dir, oid)):
                    missing.add(oid)
        if missing:
            raise HookError(f"GH008: Your push referenced at least {len(missing)} unknown Git LFS object")
        return b"", b""


def _remove_tree(path: str, tries: int = 50, wait: float = 0.1) -> None:
    """A folder removed, read-only files too (git's objects are; Windows won't delete those), tried
    again for a while when Windows refuses (a file someone else has open), then the error."""
    import sys

    def writable(func, p, exc):
        if isinstance(exc, FileNotFoundError):   # (gone already)
            return
        for q in (os.path.dirname(p), p):   # (Windows: the file read-only; POSIX: its folder)
            if os.path.exists(q):
                os.chmod(q, 0o700)
        func(p)
    kw = {"onexc": writable} if sys.version_info >= (3, 12) else {"onerror": lambda f, p, ei: writable(f, p, ei[1])}
    for attempt in range(tries):
        try:
            shutil.rmtree(path, **kw)
            return
        except FileNotFoundError:
            return
        except OSError:
            if attempt == tries - 1:
                raise
            time.sleep(wait)


class FakeGitHubSync(FakeGitHub):
    """GitHub for archive's sync and shared libraries (see above)."""

    def __init__(self, folder: str, users: dict | None = None, signin_login: str = "alice", scopes: dict | None = None,
                 orgs: dict | None = None, **kw):
        super().__init__(folder, **kw)
        self.logins = dict(users or {})          # token -> login
        self.scopes = {t: "repo" for t in self.logins} | dict(scopes or {})   # token -> its scopes ("repo gist")
        self.gists: dict = {}                    # gist id -> {"owner", "description", "public", "files": {name: text}, "rev"}
        self.tokens |= set(self.logins)
        self.signin_login = signin_login
        self.invitations: list[dict] = []
        self.next_invitation = 0
        self.orgs: dict = {k: dict(v) for k, v in (orgs or {}).items()}   # org -> {login: "admin" | "member"}
        self.offline = False
        self.lfs_bytes = {"up": 0, "down": 0}
        self.git_lock = threading.Lock()
        self._app = None
        self._opened = []                        # repositories the git request being answered opened
        self.installations = None                # login -> the App's installation (install(): its rules on)
        self.app_tokens: set[str] = set()        # tokens signing in gave (the App's)
        self.moved: dict = {}                    # (owner, old name) -> repository id (renamed: GitHub's redirect)
        self.before = None                       # before(method, path): a test's moment in each request
        self._next_id = 1000

    def issue(self) -> dict:
        out = super().issue()
        self.logins[out["access_token"]] = self.signin_login
        self.scopes[out["access_token"]] = out.get("scope") or ""
        self.app_tokens.add(out["access_token"])
        return out

    def gist_view(self, gid: str) -> dict:
        g = self.gists[gid]
        raw = f"{self.web}/gist-raw/{g['owner']}/{gid}/raw/{g['rev']}"
        return {"id": gid, "url": f"{self.api}/gists/{gid}", "html_url": f"{self.web}/{g['owner']}/{gid}", "public": g["public"],
                "description": g["description"], "owner": {"login": g["owner"]}, "truncated": False,
                "files": {n: {"filename": n, "raw_url": f"{raw}/{n}", "size": len(t.encode()), "content": t, "truncated": False}
                          for n, t in g["files"].items()}}

    # The suite's GitHub App -------------------------------------------------------------------------
    FULL = {"administration": "write", "contents": "write", "metadata": "read"}

    def install(self, login: str, permissions: dict | None = None, selection: str = "all", repositories=()) -> dict:
        """The App installed on `login`'s account (its rules on for the App's tokens from now on)."""
        if self.installations is None:
            self.installations = {}
        self.installations[login] = {"id": 50 + len(self.installations),
                                     "permissions": dict(self.FULL if permissions is None else permissions),
                                     "selection": selection,
                                     "repositories": {self.repo_id(*r) if isinstance(r, tuple) else r for r in repositories}}
        return self.installations[login]

    def uninstall(self, login: str) -> None:
        if self.installations is None:
            self.installations = {}
        self.installations.pop(login, None)

    def installation_view(self, login: str) -> dict:
        inst = self.installations[login]
        return {"id": inst["id"], "account": {"login": login, "type": "User"}, "app_slug": "lab-apps-backup",
                "repository_selection": inst["selection"], "permissions": dict(inst["permissions"])}

    def app_rules(self, token) -> bool:
        """Whether this token is held to the App's rules (the App's, and installed somewhere)."""
        return self.installations is not None and token in self.app_tokens

    def app_allows(self, token, owner: str, names, level: str) -> bool:
        if not self.app_rules(token):
            return True
        perms = (self.installations.get(owner) or {}).get("permissions") or {}
        rank = {"read": 1, "write": 2, "admin": 3}
        return any(rank.get(perms.get(n), 0) >= rank[level] for n in names)

    def app_reaches(self, token, owner: str, name: str) -> bool:
        if not self.app_rules(token):
            return True
        inst = self.installations.get(owner)
        if inst is None:
            return False
        return inst["selection"] == "all" or self.repo_id(owner, name) in inst["repositories"]

    def revoke(self, token: str) -> None:
        """A token refused from now on, and every refresh token (the person removed the App on GitHub)."""
        self.tokens.discard(token)
        self.logins.pop(token, None)
        self.refresh_tokens.clear()

    def repo_id(self, owner: str, name: str) -> int:
        meta = self.meta(owner, name)
        if "id" not in meta:
            used = [self.meta(o, n).get("id", 0) for o, n in self.repos() if (o, n) != (owner, name)]
            self._next_id = max([self._next_id] + used) + 1
            meta["id"] = self._next_id
            self.save_meta(owner, name)
        return meta["id"]

    def rename(self, owner: str, name: str, new: str, new_owner: str | None = None) -> None:
        """Renamed (or moved to another account) on GitHub: the old address answers with a redirect."""
        rid = self.repo_id(owner, name)
        self.save_meta(owner, name)
        to = new_owner or owner
        with self.git_lock:   # (what git requests opened closed first: Windows won't move an open pack)
            self._close_opened()
            os.makedirs(os.path.dirname(self._repo_dir(to, new)), exist_ok=True)
            os.rename(self._repo_dir(owner, name), self._repo_dir(to, new))
            lfs = os.path.join(self.folder, "lfs", owner, name)
            if os.path.isdir(lfs):
                os.makedirs(os.path.join(self.folder, "lfs", to), exist_ok=True)
                os.rename(lfs, os.path.join(self.folder, "lfs", to, new))
        self._metas.pop((owner, name), None)
        self.moved[(owner, name)] = rid

    def known_users(self) -> set[str]:
        return set(self.logins.values()) | {self.signin_login}

    def _repo_dir(self, owner, name) -> str:
        return os.path.join(self.folder, "repos", owner, f"{name}.git")

    def repos(self) -> list[tuple[str, str]]:
        root = os.path.join(self.folder, "repos")
        out = []
        for owner in sorted(os.listdir(root)) if os.path.isdir(root) else []:
            for n in sorted(os.listdir(os.path.join(root, owner))):
                if n.endswith(".git"):
                    out.append((owner, n[:-4]))
        return out

    def exists(self, owner, name) -> bool:
        return os.path.isdir(self._repo_dir(owner, name))

    def create(self, owner, name, private=True, description="") -> None:
        from dulwich.repo import Repo
        os.makedirs(self._repo_dir(owner, name))
        Repo.init_bare(self._repo_dir(owner, name)).close()
        self._metas = getattr(self, "_metas", {})
        self._metas[(owner, name)] = {"private": private, "description": description, "collaborators": [],
                                      "created_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
        self.save_meta(owner, name)
        self.repo_id(owner, name)

    def meta(self, owner, name) -> dict:
        self._metas = getattr(self, "_metas", {})
        if (owner, name) not in self._metas:
            with open(os.path.join(self._repo_dir(owner, name), "fake.json")) as fh:
                self._metas[(owner, name)] = json.load(fh)
        return self._metas[(owner, name)]

    def save_meta(self, owner, name) -> None:
        with open(os.path.join(self._repo_dir(owner, name), "fake.json"), "w") as fh:
            json.dump(self.meta(owner, name), fh)

    LEVELS = ("read", "triage", "write", "maintain", "admin")
    PERMISSIONS = {"pull": "read", "read": "read", "triage": "triage", "push": "write", "write": "write", "maintain": "maintain", "admin": "admin"}

    def orgs_of(self, login) -> list[str]:
        return [o for o, people in self.orgs.items() if login in people]

    def level(self, owner, name, login) -> str | None:
        """A person's level in a repository ("read" … "admin"), None when not in it."""
        if login is None:
            return None
        if login == owner or self.orgs.get(owner, {}).get(login) == "admin":
            return "admin"
        m = self.meta(owner, name)
        if login in m["collaborators"]:
            return (m.get("levels") or {}).get(login) or "write"
        return None

    def is_member(self, owner, name, login) -> bool:
        return self.level(owner, name, login) is not None

    def access(self, owner, name, login) -> bool:
        return self.is_member(owner, name, login) or not self.meta(owner, name)["private"]

    def can_push(self, owner, name, login) -> bool:
        return self.level(owner, name, login) in ("write", "maintain", "admin")

    def can_manage(self, owner, name, login) -> bool:
        return self.level(owner, name, login) == "admin"

    def person_view(self, owner, name, login) -> dict:
        lv = self.level(owner, name, login) or "read"
        rank = self.LEVELS.index(lv)
        return {"login": login, "role_name": lv,
                "permissions": {"pull": True, "triage": rank >= 1, "push": rank >= 2, "maintain": rank >= 3, "admin": rank >= 4}}

    def repo_view(self, owner, name, login) -> dict:
        m = self.meta(owner, name)
        lv = self.level(owner, name, login)
        rank = self.LEVELS.index(lv) if lv else -1
        return {"id": self.repo_id(owner, name), "name": name, "full_name": f"{owner}/{name}",
                "owner": {"login": owner, "type": "Organization" if owner in self.orgs else "User"},
                "private": m["private"], "visibility": "private" if m["private"] else "public",
                "description": m["description"], "html_url": f"{self.web}/{owner}/{name}",
                "default_branch": m.get("default_branch", "main"), "archived": bool(m.get("archived")), "fork": False,
                "pushed_at": m.get("pushed_at"), "created_at": m.get("created_at"),
                "permissions": {"admin": rank >= 4, "maintain": rank >= 3, "push": rank >= 2, "triage": rank >= 1, "pull": rank >= 0 or not m["private"]}}

    def invitation_view(self, inv) -> dict:
        level = inv.get("level") or "write"
        return {"id": inv["id"], "invitee": {"login": inv["invitee"]}, "inviter": {"login": inv["inviter"]},
                "permissions": level, "repository": self.repo_view(inv["owner"], inv["repo"], inv["owner"])}

    def git_app(self):
        if self._app is None:
            from dulwich.errors import NotGitRepository
            from dulwich.repo import Repo
            from dulwich.server import Backend
            from dulwich.web import make_wsgi_chain
            root = os.path.abspath(os.path.join(self.folder, "repos"))

            fake = self

            class _Repos(Backend):
                def open_repository(self, path):
                    if isinstance(path, bytes):
                        path = path.decode()
                    full = os.path.abspath(os.path.join(root, path.strip("/")))
                    if not full.startswith(root + os.sep) or not os.path.isdir(full):
                        raise NotGitRepository(path)
                    repo = Repo(full)
                    fake._opened.append(repo)   # (closed once the request is answered: _close_opened)
                    owner, name = os.path.relpath(full, root).split(os.sep)
                    repo.hooks["update"] = _LfsCheck(repo, os.path.join(fake.folder, "lfs", owner, name[:-4]))
                    return repo
            self._app = make_wsgi_chain(_Repos())
        return self._app

    def _close_opened(self) -> None:
        """The repositories git requests opened, closed (their packs and pack indexes too). Called
        with git_lock held."""
        opened, self._opened = self._opened, []
        for repo in opened:
            try:
                repo.close()
            except Exception:
                pass

    def delete_repository(self, owner, name) -> bool:
        """A repository deleted, as on GitHub: its git folder, LFS files, settings and invitations.
        Use this rather than removing the folder: no request is reading it meanwhile, anything left
        open is closed first, and Windows' refusals (a file an indexer or scanner has open, git's
        read-only objects) are tried again. False if there was no such repository."""
        with self.git_lock:
            self._close_opened()
            if not self.exists(owner, name):
                return False
            rid = self.meta(owner, name).get("id")
            self.moved = {k: v for k, v in getattr(self, "moved", {}).items() if v != rid}   # (its old names lead nowhere now)
            getattr(self, "_metas", {}).pop((owner, name), None)
            self.invitations[:] = [i for i in self.invitations if (i["owner"], i["repo"]) != (owner, name)]
            _remove_tree(self._repo_dir(owner, name))
            lfs = os.path.join(self.folder, "lfs", owner, name)
            if os.path.isdir(lfs):
                _remove_tree(lfs)
            return True

    def head(self, owner, name, branch=b"refs/heads/main") -> str | None:
        from dulwich.repo import Repo
        r = Repo(self._repo_dir(owner, name))
        try:
            return r.refs[branch].decode() if branch in r.refs else None
        finally:
            r.close()

    def start(self) -> "FakeGitHubSync":
        os.makedirs(os.path.join(self.folder, "repos"), exist_ok=True)
        self._web = ThreadingHTTPServer(("127.0.0.1", 0), _GitHubSync)
        self._obj = ThreadingHTTPServer(("127.0.0.1", 0), _ObjectsSync)
        for srv in (self._web, self._obj):
            srv.fake = self
            threading.Thread(target=srv.serve_forever, daemon=True).start()
        self.api = self.web = f"http://127.0.0.1:{self._web.server_address[1]}"
        self.objects = f"http://localhost:{self._obj.server_address[1]}"
        return self
