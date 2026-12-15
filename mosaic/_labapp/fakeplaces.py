"""Stand-ins for the places an app may keep a library besides GitHub, for the tests and the self-test
(nothing here touches the network): a WebDAV server (Nextcloud-like), an S3-compatible bucket
service that checks AWS Signature Version 4 itself, and the parts of GitLab's and Gitea's (Forgejo's,
Codeberg's) APIs a reference manager uses, with git over HTTP and Git LFS through fakegithub's code.

    dav = FakeWebDAV(folder, users={"ann": "app-pass"}).start()      dav.url  ->  http://127.0.0.1:PORT/dav
    s3 = FakeS3(keys={"AKID": "secret"}, buckets=["papers"]).start()   s3.url   ->  http://127.0.0.1:PORT
    gl = FakeGitLab(folder, users={"glpat-1": "ann"}).start()         gl.web   ->  http://127.0.0.1:PORT
    gt = FakeGitea(folder, users={"tok-1": "ann"}).start()

Each has `offline` (the connection drops with no answer), `seen` (what was asked: method, path,
who) and, for the two file services, `fail_after_puts` (after that many files are stored the next
one is cut off half way and not kept: a send stopped part way). FakeS3(conditional=False) answers
"If-None-Match" with 501 Not Implemented, as some services do.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import os
import re
import threading
import urllib.parse
from email.utils import formatdate
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from xml.sax.saxutils import escape

from . import kept as _kept
from .fakegithub import FakeGitHubSync, _GitHubSync


def _serve(handler, fake) -> ThreadingHTTPServer:
    srv = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    srv.daemon_threads = True
    srv.fake = fake
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv


class _Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *a):
        pass

    def _send(self, code: int, body: bytes = b"", ctype: str = "text/plain", headers: dict | None = None, head: bool = False):
        self.send_response(code)
        self.send_header("Content-Type", ctype)   # i18n-ignore (a stand-in's words)
        self.send_header("Content-Length", str(len(body)))   # i18n-ignore (a stand-in's words)
        for k, v in (headers or {}).items():
            self.send_header(k, v)
        self.end_headers()
        if body and not head:
            self.wfile.write(body)

    def _drop(self):
        """No answer at all (offline, or a send cut off)."""
        self.close_connection = True
        try:
            self.connection.shutdown(2)
        except OSError:
            pass

    def _body(self) -> bytes:
        n = int(self.headers.get("Content-Length") or 0)   # i18n-ignore (a stand-in's words)
        return self.rfile.read(n) if n else b""


# WebDAV ------------------------------------------------------------------------------------------------------

class _DAV(_Handler):
    def _user(self):
        fake = self.server.fake
        auth = self.headers.get("Authorization") or ""
        if auth.startswith("Basic "):
            try:
                user, _, pw = base64.b64decode(auth[6:]).decode().partition(":")
            except ValueError:
                return None
            if fake.users.get(user) == pw:
                return user
        return None

    def _path(self):
        """(the file on disk, the path under the server's root) or (None, None) outside /dav."""
        fake = self.server.fake
        path = urllib.parse.unquote(urllib.parse.urlsplit(self.path).path)
        if not (path == "/dav" or path.startswith("/dav/")):
            return None, None
        rel = path[4:].strip("/")
        if ".." in rel.split("/"):
            return None, None
        return (os.path.join(fake.folder, *rel.split("/")) if rel else fake.folder), rel

    def _start(self, method):
        fake = self.server.fake
        user = self._user()
        fake.seen.append((method, urllib.parse.urlsplit(self.path).path, user))
        if fake.offline:
            self._drop()
            return None
        if user is None:
            self._body()
            self._send(401, b"Unauthorized", headers={"WWW-Authenticate": 'Basic realm="stand-in"'})
            return None
        file, rel = self._path()
        if file is None:
            self._body()
            self._send(404, b"not here")
            return None
        return file, rel

    def do_OPTIONS(self):
        got = self._start("OPTIONS")
        if got:
            self._send(200, headers={"DAV": "1, 2", "Allow": "OPTIONS, GET, HEAD, PUT, PROPFIND, MKCOL"})

    def _entry(self, file, rel) -> str:
        fake = self.server.fake
        href = "/dav/" + urllib.parse.quote(rel) + ("/" if os.path.isdir(file) and rel else "")
        if not rel:
            href = "/dav/"
        props = []
        if os.path.isdir(file):
            props.append("<d:resourcetype><d:collection/></d:resourcetype>")
        else:
            props.append("<d:resourcetype/>")
            props.append(f"<d:getcontentlength>{os.path.getsize(file)}</d:getcontentlength>")
        if fake.quota is not None and os.path.isdir(file):   # (on every folder, as Nextcloud answers)
            used = sum(os.path.getsize(os.path.join(dp, n)) for dp, _d, ns in os.walk(fake.folder) for n in ns)
            props.append(f"<d:quota-used-bytes>{used}</d:quota-used-bytes>")
            props.append(f"<d:quota-available-bytes>{max(0, fake.quota - used)}</d:quota-available-bytes>")
        return (f"<d:response><d:href>{escape(href)}</d:href><d:propstat><d:prop>{''.join(props)}</d:prop>"
                "<d:status>HTTP/1.1 200 OK</d:status></d:propstat></d:response>")

    def do_PROPFIND(self):
        got = self._start("PROPFIND")
        self._body()
        if not got:
            return
        file, rel = got
        if not os.path.exists(file):
            return self._send(404, b"not found")
        out = [self._entry(file, rel)]
        if os.path.isdir(file) and self.headers.get("Depth", "1") != "0":
            for n in sorted(os.listdir(file)):
                if n.endswith(".partial"):
                    continue
                out.append(self._entry(os.path.join(file, n), f"{rel}/{n}".strip("/")))
        body = ('<?xml version="1.0" encoding="utf-8"?>\n<d:multistatus xmlns:d="DAV:">' + "".join(out) + "</d:multistatus>").encode()
        self._send(207, body, "application/xml; charset=utf-8")

    def do_GET(self, head=False):
        got = self._start("HEAD" if head else "GET")
        if not got:
            return
        file, _rel = got
        if not os.path.isfile(file):
            return self._send(404, b"not found", head=head)
        with open(file, "rb") as fh:
            data = fh.read()
        self.server.fake.bytes["down"] += 0 if head else len(data)
        if head:
            self.send_response(200)
            self.send_header("Content-Length", str(len(data)))   # i18n-ignore (a stand-in's words)
            self.end_headers()
            return
        self._send(200, data, "application/octet-stream")

    def do_HEAD(self):
        self.do_GET(head=True)

    def do_MKCOL(self):
        got = self._start("MKCOL")
        self._body()
        if not got:
            return
        file, _rel = got
        if os.path.exists(file):
            return self._send(405, b"already there")
        if not os.path.isdir(os.path.dirname(file)):
            return self._send(409, b"the folder above isn't there")
        os.mkdir(file)
        self._send(201)

    def do_PUT(self):
        fake = self.server.fake
        got = self._start("PUT")
        if not got:
            return
        file, _rel = got
        data = self._body()
        if not os.path.isdir(os.path.dirname(file)):
            return self._send(409, b"the folder above isn't there")
        if self.headers.get("If-None-Match") == "*" and os.path.exists(file):   # i18n-ignore (a stand-in's words)
            return self._send(412, b"there already")
        with fake.lock:
            if fake.fail_after_puts is not None:
                if fake.fail_after_puts <= 0:
                    fake.fail_after_puts = None
                    with open(file + ".partial", "wb") as fh:   # (a half-written file left behind, as servers do)
                        fh.write(data[: len(data) // 2])
                    return self._drop()
                fake.fail_after_puts -= 1
        existed = os.path.exists(file)
        tmp = f"{file}.{threading.get_ident()}.partial"
        with open(tmp, "wb") as fh:
            fh.write(data)
        _kept.replace(tmp, file)
        fake.bytes["up"] += len(data)
        self._send(204 if existed else 201)

    def do_DELETE(self):
        got = self._start("DELETE")
        if got:
            self._send(403, b"the stand-in keeps everything")


class FakeWebDAV:
    def __init__(self, folder: str, users: dict | None = None, quota: int | None = None):
        self.folder = os.path.abspath(folder)
        self.users = dict(users or {"user": "app-password"})
        self.quota = quota
        self.offline = False
        self.fail_after_puts: int | None = None
        self.seen: list = []
        self.bytes = {"up": 0, "down": 0}
        self.lock = threading.Lock()

    def start(self) -> "FakeWebDAV":
        os.makedirs(self.folder, exist_ok=True)
        self._srv = _serve(_DAV, self)
        self.url = f"http://127.0.0.1:{self._srv.server_address[1]}/dav"
        return self

    def stop(self) -> None:
        self._srv.shutdown()
        self._srv.server_close()

    def files(self) -> list[str]:
        """Every file kept, relative to the root ("/"-separated)."""
        out = []
        for dp, _d, ns in os.walk(self.folder):
            for n in ns:
                out.append(os.path.relpath(os.path.join(dp, n), self.folder).replace(os.sep, "/"))
        return sorted(out)


# S3-compatible storage -----------------------------------------------------------------------------------------

S3NS = "http://s3.amazonaws.com/doc/2006-03-01/"


def _q(text: str) -> str:
    return urllib.parse.quote(text, safe="-_.~")


class _S3(_Handler):
    def _error(self, code, name, message="", head=False):
        body = (f'<?xml version="1.0" encoding="UTF-8"?>\n<Error><Code>{name}</Code><Message>{escape(message or name)}</Message>'
                "<RequestId>stand-in</RequestId></Error>").encode()
        self._send(code, body, "application/xml", head=head)

    def _check_signature(self, method, body) -> str | None:
        """The signature checked the way S3 does it (an implementation of its own, apart from the app's):
        None when right, else the error's name."""
        fake = self.server.fake
        auth = self.headers.get("Authorization") or ""
        m = re.match(r"^AWS4-HMAC-SHA256 Credential=([^/]+)/(\d{8})/([^/]+)/s3/aws4_request, ?SignedHeaders=([^,]+), ?Signature=([0-9a-f]{64})$", auth)
        if not m:
            return "AccessDenied"
        akid, date, region, signed, got = m.groups()
        secret = fake.keys.get(akid)
        if secret is None:
            return "InvalidAccessKeyId"
        if fake.region and region != fake.region:
            return "AuthorizationHeaderMalformed"
        amz_date = self.headers.get("x-amz-date") or ""
        if amz_date[:8] != date:
            return "AccessDenied"
        payload = self.headers.get("x-amz-content-sha256") or ""
        if payload != "UNSIGNED-PAYLOAD" and payload != hashlib.sha256(body).hexdigest():
            return "XAmzContentSHA256Mismatch"
        names = signed.split(";")
        if "host" not in names or "x-amz-date" not in names:
            return "AccessDenied"
        heads = "".join(n + ":" + re.sub(r"\s+", " ", (self.headers.get(n) or "").strip()) + "\n" for n in names)
        url = urllib.parse.urlsplit(self.path)
        path = "/".join(_q(p) for p in urllib.parse.unquote(url.path).split("/"))
        pairs = sorted((_q(k), _q(v)) for k, v in urllib.parse.parse_qsl(url.query, keep_blank_values=True))
        query = "&".join(f"{k}={v}" for k, v in pairs)
        creq = "\n".join([method, path, query, heads, signed, payload])
        scope = f"{date}/{region}/s3/aws4_request"
        sts = "\n".join(["AWS4-HMAC-SHA256", amz_date, scope, hashlib.sha256(creq.encode()).hexdigest()])
        k = hmac.new(("AWS4" + secret).encode(), date.encode(), hashlib.sha256).digest()
        for part in (region, "s3", "aws4_request"):
            k = hmac.new(k, part.encode(), hashlib.sha256).digest()
        want = hmac.new(k, sts.encode(), hashlib.sha256).hexdigest()
        return None if hmac.compare_digest(want, got) else "SignatureDoesNotMatch"

    def _handle(self, method):
        fake = self.server.fake
        body = self._body() if method == "PUT" else b""
        url = urllib.parse.urlsplit(self.path)
        parts = urllib.parse.unquote(url.path).lstrip("/").split("/", 1)
        bucket, key = parts[0], (parts[1] if len(parts) > 1 else "")
        fake.seen.append((method, url.path, (self.headers.get("Authorization") or "")[:60]))
        if fake.offline:
            return self._drop()
        head = method == "HEAD"
        bad = self._check_signature(method, body)
        if bad:
            return self._error(403, bad, head=head)
        if bucket not in fake.objects:
            return self._error(404, "NoSuchBucket", head=head)
        store = fake.objects[bucket]
        if not key:
            if method != "GET":
                return self._error(405, "MethodNotAllowed")
            return self._list(bucket, dict(urllib.parse.parse_qsl(url.query, keep_blank_values=True)))
        if method in ("GET", "HEAD"):
            data = store.get(key)
            if data is None:
                return self._error(404, "NoSuchKey", head=head)
            if not head:
                fake.bytes["down"] += len(data)
            return self._send(200, data, "application/octet-stream", {"ETag": f'"{hashlib.md5(data).hexdigest()}"',
                                                                       "Last-Modified": formatdate(usegmt=True)}, head=head)
        if method == "PUT":
            if self.headers.get("If-None-Match") is not None:   # i18n-ignore (a stand-in's words)
                if not fake.conditional:
                    return self._error(501, "NotImplemented", "A header you provided implies functionality that is not implemented")
                if self.headers.get("If-None-Match") == "*" and key in store:   # i18n-ignore (a stand-in's words)
                    return self._error(412, "PreconditionFailed", "At least one of the pre-conditions you specified did not hold")   # i18n-ignore (a stand-in's words)
            with fake.lock:
                if fake.fail_after_puts is not None:
                    if fake.fail_after_puts <= 0:
                        fake.fail_after_puts = None
                        return self._drop()
                    fake.fail_after_puts -= 1
                store[key] = body
            fake.bytes["up"] += len(body)
            return self._send(200, b"", headers={"ETag": f'"{hashlib.md5(body).hexdigest()}"'})
        return self._error(405, "MethodNotAllowed")

    def _list(self, bucket, q):
        fake = self.server.fake
        if q.get("list-type") != "2":
            return self._error(400, "InvalidArgument", "the stand-in knows ListObjectsV2 only")
        prefix, delim = q.get("prefix", ""), q.get("delimiter", "")
        start = q.get("continuation-token") or q.get("start-after") or ""
        if q.get("continuation-token"):
            start = base64.urlsafe_b64decode(start.encode()).decode()
        limit = min(int(q.get("max-keys") or 1000), fake.max_keys)
        keys, prefixes = [], []
        items = []
        for k in sorted(fake.objects[bucket]):
            if not k.startswith(prefix):
                continue
            rest = k[len(prefix):]
            if delim and delim in rest:
                p = prefix + rest.split(delim, 1)[0] + delim
                if not items or items[-1] != ("p", p):
                    items.append(("p", p))
            else:
                items.append(("k", k))
        items = [i for i in items if i[1] > start]
        page, more = items[:limit], len(items) > limit
        for kind, name in page:
            (keys if kind == "k" else prefixes).append(name)
        out = [f'<?xml version="1.0" encoding="UTF-8"?>\n<ListBucketResult xmlns="{S3NS}"><Name>{bucket}</Name>',
               f"<Prefix>{escape(prefix)}</Prefix><KeyCount>{len(page)}</KeyCount><MaxKeys>{limit}</MaxKeys>",
               f"<IsTruncated>{'true' if more else 'false'}</IsTruncated>"]
        if more:
            out.append(f"<NextContinuationToken>{base64.urlsafe_b64encode(page[-1][1].encode()).decode()}</NextContinuationToken>")
        for k in keys:
            out.append(f"<Contents><Key>{escape(k)}</Key><Size>{len(fake.objects[bucket][k])}</Size><StorageClass>STANDARD</StorageClass></Contents>")
        for p in prefixes:
            out.append(f"<CommonPrefixes><Prefix>{escape(p)}</Prefix></CommonPrefixes>")
        out.append("</ListBucketResult>")
        self._send(200, "".join(out).encode(), "application/xml")

    def do_GET(self):
        self._handle("GET")

    def do_HEAD(self):
        self._handle("HEAD")

    def do_PUT(self):
        self._handle("PUT")

    def do_DELETE(self):
        self._error(403, "AccessDenied", "the stand-in keeps everything")


class FakeS3:
    def __init__(self, keys: dict | None = None, buckets=("papers",), region: str | None = "us-east-1", conditional: bool = True,
                 max_keys: int = 1000):
        self.keys = dict(keys or {"AKIDSTANDIN": "stand-in-secret"})
        self.objects: dict[str, dict[str, bytes]] = {b: {} for b in buckets}
        self.region = region
        self.conditional = conditional
        self.max_keys = max_keys
        self.offline = False
        self.fail_after_puts: int | None = None
        self.seen: list = []
        self.bytes = {"up": 0, "down": 0}
        self.lock = threading.Lock()

    def start(self) -> "FakeS3":
        self._srv = _serve(_S3, self)
        self.url = f"http://127.0.0.1:{self._srv.server_address[1]}"
        return self

    def stop(self) -> None:
        self._srv.shutdown()
        self._srv.server_close()


# GitLab and Gitea (Forgejo, Codeberg) -----------------------------------------------------------------------------

# GitLab's access levels for the stand-in's levels (fakegithub: read, triage, write, maintain, admin), and back
GITLAB_LEVELS = {"read": 20, "triage": 20, "write": 30, "maintain": 40, "admin": 40}
LEVEL_OF_GITLAB = {10: "read", 15: "read", 20: "read", 30: "write", 40: "admin"}

class _HostAPI(_GitHubSync):
    """A Git host's own API in front of fakegithub's git and LFS (the same repositories folder)."""

    prefix = "/api"

    def _login(self):
        fake = self.server.fake
        tok = self.headers.get("PRIVATE-TOKEN")
        if tok:
            return tok, fake.logins.get(tok)
        return super()._login()

    def _route(self, method):
        fake = self.server.fake
        url = urllib.parse.urlsplit(self.path)
        path = url.path
        token, login = self._login()
        fake.seen.append((method.lower(), path, login))
        if fake.offline:
            self.close_connection = True
            return True
        if not path.startswith(self.prefix + "/"):
            if path.endswith(".git") or ".git/" in path:
                return self._git(method, path, url.query, token, login)
            return self._json(404, {"message": "404 Not Found"})
        if not login:
            return self._json(401, {"message": "401 Unauthorized"})
        return self._api(method, path[len(self.prefix):], dict(urllib.parse.parse_qsl(url.query)), login)

    def do_GET(self):
        self._route("GET")

    def do_POST(self):
        self._route("POST")


class _GitLab(_HostAPI):
    prefix = "/api/v4"

    def _project(self, owner, name):
        fake = self.server.fake
        m = fake.meta(owner, name)
        return {"id": m.setdefault("id", abs(hash((owner, name))) % 10 ** 6), "name": name, "path": name,
                "path_with_namespace": f"{owner}/{name}", "namespace": {"path": owner, "full_path": owner},
                "http_url_to_repo": f"{fake.web}/{owner}/{name}.git", "web_url": f"{fake.web}/{owner}/{name}",
                "visibility": "private" if m["private"] else "public", "description": m["description"], "lfs_enabled": True}

    def _find(self, ident):
        fake = self.server.fake
        ident = urllib.parse.unquote(ident)
        for o, n in fake.repos():
            if f"{o}/{n}" == ident or str(fake.meta(o, n).get("id")) == ident:
                return o, n
        return None

    def _api(self, method, path, q, login):
        fake = self.server.fake
        parts = [p for p in path.split("/") if p]
        if path == "/user" and method == "GET":
            return self._json(200, {"id": 1, "username": login, "state": "active"})
        if path == "/projects" and method == "GET":
            out = [self._project(o, n) for o, n in fake.repos() if fake.access(o, n, login)
                   and (not q.get("search") or q["search"].lower() in n.lower())]
            return self._json(200, out)
        if path == "/projects" and method == "POST":
            body = self._body() or {}
            name = str(body.get("path") or body.get("name") or "")
            if not name or fake.exists(login, name):
                return self._json(400, {"message": {"path": ["has already been taken"], "name": ["has already been taken"]}})
            fake.create(login, name, private=body.get("visibility", "private") != "public", description=body.get("description") or "")
            self._project(login, name)
            fake.save_meta(login, name)
            return self._json(201, self._project(login, name))
        if len(parts) >= 2 and parts[0] == "projects":
            found = self._find(parts[1])
            if not found or not fake.access(*found, login):
                return self._json(404, {"message": "404 Project Not Found"})
            o, n = found
            if len(parts) == 2 and method == "GET":
                lv = fake.level(o, n, login)
                return self._json(200, {**self._project(o, n), "permissions": {
                    "project_access": {"access_level": GITLAB_LEVELS.get(lv, 50 if login == o else 0), "notification_level": 3} if lv else None,
                    "group_access": None}})
            if len(parts) == 2 and method == "PUT":
                if not fake.can_manage(o, n, login):
                    return self._json(403, {"message": "403 Forbidden"})
                body = self._body() or {}
                if body.get("visibility") in ("private", "internal", "public"):
                    fake.meta(o, n)["private"] = body["visibility"] != "public"
                    fake.save_meta(o, n)
                return self._json(200, self._project(o, n))
            if parts[2:] == ["members", "all"] and method == "GET":
                return self._json(200, [self._member(o, n, u) for u in [o] + fake.meta(o, n)["collaborators"]])
            if parts[2:] == ["members"] and method == "POST":
                if not fake.can_manage(o, n, login):
                    return self._json(403, {"message": "403 Forbidden"})
                body = self._body() or {}
                who = str(body.get("username") or "") or fake.user_by_id(body.get("user_id"))
                level = LEVEL_OF_GITLAB.get(int(body.get("access_level") or 0))
                if not who or who not in fake.known_users():
                    return self._json(404, {"message": "404 User Not Found"})
                if level is None:
                    return self._json(400, {"message": {"access_level": ["is not included in the list"]}})
                m = fake.meta(o, n)
                if who == o or who in m["collaborators"]:
                    return self._json(409, {"message": "Member already exists"})   # i18n-ignore (a stand-in's words)
                m["collaborators"].append(who)
                m.setdefault("levels", {})[who] = level
                fake.save_meta(o, n)
                return self._json(201, self._member(o, n, who))
            if len(parts) == 4 and parts[2] == "members" and method in ("PUT", "DELETE"):
                who = fake.user_by_id(parts[3])
                m = fake.meta(o, n)
                if not who or who not in m["collaborators"]:
                    return self._json(404, {"message": "404 Not found"})
                if not fake.can_manage(o, n, login) and not (method == "DELETE" and who == login):
                    return self._json(403, {"message": "403 Forbidden"})
                if method == "DELETE":
                    m["collaborators"].remove(who)
                    m.get("levels", {}).pop(who, None)
                    fake.save_meta(o, n)
                    return self._empty()
                level = LEVEL_OF_GITLAB.get(int((self._body() or {}).get("access_level") or 0))
                if level is None:
                    return self._json(400, {"message": {"access_level": ["is not included in the list"]}})
                m.setdefault("levels", {})[who] = level
                fake.save_meta(o, n)
                return self._json(200, self._member(o, n, who))
        return self._json(404, {"message": "404 Not Found"})

    def _member(self, owner, name, login):
        fake = self.server.fake
        lv = fake.level(owner, name, login)
        return {"id": fake.user_id(login), "username": login, "state": "active",
                "access_level": 50 if login == owner else GITLAB_LEVELS.get(lv, 30)}


class _Gitea(_HostAPI):
    prefix = "/api/v1"

    def _repo(self, owner, name):
        fake = self.server.fake
        m = fake.meta(owner, name)
        return {"id": abs(hash((owner, name))) % 10 ** 6, "name": name, "full_name": f"{owner}/{name}", "owner": {"login": owner},
                "private": m["private"], "description": m["description"], "clone_url": f"{fake.web}/{owner}/{name}.git",
                "html_url": f"{fake.web}/{owner}/{name}"}

    def _api(self, method, path, q, login):
        fake = self.server.fake
        parts = [p for p in path.split("/") if p]
        if path == "/user" and method == "GET":
            return self._json(200, {"id": 1, "login": login})
        if path == "/user/repos" and method == "GET":
            return self._json(200, [self._repo(o, n) for o, n in fake.repos() if fake.access(o, n, login)])
        if path == "/user/repos" and method == "POST":
            if fake.scopes is not None and "write:repository" not in fake.scopes:
                return self._json(403, {"message": "token does not have at least one of required scope(s): [write:repository]"})
            body = self._body() or {}
            name = str(body.get("name") or "")
            if not name or fake.exists(login, name):
                return self._json(409, {"message": "The repository with the same name already exists."})   # i18n-ignore (a stand-in's words)
            fake.create(login, name, private=bool(body.get("private", False)), description=body.get("description") or "")
            return self._json(201, self._repo(login, name))
        if len(parts) >= 3 and parts[0] == "repos":
            o, n = parts[1], parts[2]
            if not fake.exists(o, n) or not fake.access(o, n, login):
                return self._json(404, {"message": "The target couldn't be found."})   # i18n-ignore (a stand-in's words)
            if len(parts) == 3 and method == "GET":
                lv = fake.level(o, n, login)
                rank = fake.LEVELS.index(lv) if lv else -1
                return self._json(200, {**self._repo(o, n), "permissions": {"admin": rank >= 4, "push": rank >= 2, "pull": True}})
            if len(parts) == 3 and method == "PATCH":
                if not fake.can_manage(o, n, login):
                    return self._json(403, {"message": "Forbidden"})
                body = self._body() or {}
                if "private" in body:
                    fake.meta(o, n)["private"] = bool(body["private"])
                    fake.save_meta(o, n)
                return self._json(200, self._repo(o, n))
            if parts[3:] == ["collaborators"] and method == "GET":
                return self._json(200, [{"login": u, "id": fake.user_id(u)} for u in fake.meta(o, n)["collaborators"]])
            if len(parts) == 6 and parts[3] == "collaborators" and parts[5] == "permission" and method == "GET":
                who = parts[4]
                lv = fake.level(o, n, who)
                if lv is None:
                    return self._json(404, {"message": "The target couldn't be found."})   # i18n-ignore (a stand-in's words)
                perm = "owner" if who == o else {"maintain": "write", "triage": "read"}.get(lv, lv)
                return self._json(200, {"permission": perm, "role_name": perm, "user": {"login": who}})
            if len(parts) == 5 and parts[3] == "collaborators" and method in ("PUT", "DELETE"):
                who = parts[4]
                m = fake.meta(o, n)
                if not fake.can_manage(o, n, login) and not (method == "DELETE" and who == login):
                    return self._json(403, {"message": "Forbidden"})
                if who not in fake.known_users():
                    return self._json(404, {"message": "The target couldn't be found."})   # i18n-ignore (a stand-in's words)
                if method == "DELETE":
                    if who in m["collaborators"]:
                        m["collaborators"].remove(who)
                    m.get("levels", {}).pop(who, None)
                    fake.save_meta(o, n)
                    return self._empty()
                level = str((self._body() or {}).get("permission") or "write")
                if level not in ("read", "write", "admin"):
                    return self._json(422, {"message": "permission is not valid"})
                if who not in m["collaborators"] and who != o:
                    m["collaborators"].append(who)
                m.setdefault("levels", {})[who] = level
                fake.save_meta(o, n)
                return self._empty()
        return self._json(404, {"message": "The target couldn't be found."})   # i18n-ignore (a stand-in's words)


class _HostFake(FakeGitHubSync):
    handler = _GitLab

    def user_id(self, login) -> int:
        return sorted(self.known_users()).index(login) + 1 if login in self.known_users() else 0

    def user_by_id(self, uid) -> str | None:
        try:
            i = int(uid)
        except (TypeError, ValueError):
            return None
        people = sorted(self.known_users())
        return people[i - 1] if 0 < i <= len(people) else None

    def start(self):
        from .fakegithub import _ObjectsSync
        os.makedirs(os.path.join(self.folder, "repos"), exist_ok=True)
        self._web = _serve(self.handler, self)
        self._obj = _serve(_ObjectsSync, self)
        self.api = self.web = f"http://127.0.0.1:{self._web.server_address[1]}"
        self.objects = f"http://localhost:{self._obj.server_address[1]}"
        return self

    def stop(self) -> None:
        for srv in (self._web, self._obj):
            srv.shutdown()
            srv.server_close()


class FakeGitLab(_HostFake):
    """GitLab: /api/v4 (user, projects, members: add, change, take out, with access levels 20 Reporter /
    30 Developer / 40 Maintainer; a project's visibility), personal access tokens (PRIVATE-TOKEN or Bearer;
    Basic with any user name for git and LFS), and GitLab's refusal of LFS pointers to files it
    wasn't sent (as GitHub's GH008)."""
    handler = _GitLab


class FakeGitea(_HostFake):
    """Gitea / Forgejo / Codeberg: /api/v1 (user, user/repos, repos, collaborators with read / write /
    admin and their permission, a repository made public), tokens ("token X" or Basic).
    scopes: the token's scopes (None: all), to try a token made without "write:repository"."""
    handler = _Gitea

    def __init__(self, folder: str, users: dict | None = None, scopes=None, **kw):
        super().__init__(folder, users=users, **kw)
        self.scopes = set(scopes) if scopes is not None else None


__all__ = ["FakeWebDAV", "FakeS3", "FakeGitLab", "FakeGitea"]
