"""Looking a paper up by its identifier, as a CSL item a reference keeps.

    http = lookup.Http("archive/0.1 (reference manager)")      # who is asking: the app, nobody in particular
    csl = lookup.by_ident(http, ("pmid", "31452104"))
    hits = lookup.search_title(http, "Leaf shape in coastal grasses")   # [(score, csl)], best first
    rec = lookup.registry_record(http, "10.5555/leaf.1")         # a DOI's registry record: rec.csl, rec.raw,
                                                                 # rec.source, rec.dates, rec.versions

A DOI's record, the one way (registry_record; by_doi is its .csl): Crossref's, else DataCite's, else
bioRxiv's (its DOIs only); a DataCite prefix (Zenodo, Dryad, figshare, CRAN…) is asked of DataCite
first. What is kept of it:
  - the type, the year and the dates from one function per registry (crossref_type / crossref_cited,
    datacite_type / datacite_date), the same functions the citation audit (verify) reads a registry's
    record with, so a record captured from an answer is never audited against that answer another way
  - the year a work is cited by: the print issue's (Crossref's published-print, else its journal
    issue's) when the record has a volume or an issue, or is no journal article (a book, a chapter);
    Crossref's "issued" is the earliest date it knows, the online one, which a print citation doesn't
    use. The online date then stays as CSL "available-date". A paper online before its issue (no volume
    or issue yet) keeps the online date; a preprint its posted date
  - the journal's short name, Crossref's own (short-container-title) when it can be the journal's
    (journalabbr.plausible: Crossref sometimes has a platform's code there, "horts"), else none
  - DataCite's records (Zenodo, figshare, Dryad…) from its own JSON (api.datacite.org/dois/<doi>): the
    type (software, dataset…), the year (publicationYear, the Issued date when it is that year), each
    person's names split only where DataCite gives the given and family names apart ("Family, Given"
    for a person counts); a whole name with nothing to say where the family name starts is kept whole
    (a literal) and listed in rec.unsure, for a person to split. The version; an all-versions
    ("concept") DOI is recognised by its HasVersion links, and the version DOI whose version is the
    record's is asked for (one search) and given instead, the concept DOI kept in rec.versions
    (rec.doi_changed says so)
  - an answer that can't be read (not JSON: a hotel's sign-in page, a proxy's error) or a server error
    (5xx) is Unreachable: nothing was learned

Services, each sent only the identifier being looked up (or, for a title, the title):

  Crossref     DOIs (works/<doi>), titles (query.bibliographic), ISBNs (filter=isbn)
  DataCite     DOIs Crossref doesn't know (datasets, Zenodo, Dryad, arXiv's own)
  NCBI         PMIDs and PMCIDs (the literature citation API's CSL), Europe PMC when it can't
  Europe PMC   PMIDs and PMCIDs NCBI couldn't give
  arXiv        arXiv ids (export.arxiv.org's API)
  bioRxiv      bioRxiv and medRxiv DOIs Crossref couldn't give
  Open Library ISBNs Crossref doesn't know (books)
  the page     a web address that names no identifier: its citation_* / Dublin Core tags

Polite use: one request at a time to each service, a gap between
requests each service asks for (arXiv three seconds), an honest User-Agent naming the app and no
personal details, no retries; a service that refuses (401, 403, 429) is left alone for a while.

Tests never reach the network: Http(standin=...) answers from recorded responses ({url: answer});
an address not recorded is answered 404.
"""
from __future__ import annotations

import difflib
import functools
import html
import http.client
import ipaddress
import itertools
import json
import re
import socket
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field

from . import ids as idmod
from . import format as fmt
from . import journalabbr
from . import preprintrule
from .keys import normal_title

CROSSREF = "https://api.crossref.org"
DATACITE = "https://api.datacite.org"
NCBI = "https://api.ncbi.nlm.nih.gov/lit/ctxp/v1"
EUROPEPMC = "https://www.ebi.ac.uk/europepmc/webservices/rest"
ARXIV = "https://export.arxiv.org/api/query"
BIORXIV = "https://api.biorxiv.org"
OPENLIBRARY = "https://openlibrary.org"
CSL_JSON = "application/vnd.citationstyles.csl+json"

# Seconds between two requests to one service (its own rules where it has them)
GAPS = {"crossref": 0.1, "datacite": 0.2, "ncbi": 0.34, "europepmc": 0.2, "arxiv": 3.0, "biorxiv": 0.5,
        "openlibrary": 0.5, "unpaywall": 0.1, "doaj": 0.5, "retractionwatch": 1.0, "pmcidconv": 0.34, "pmcdata": 0.1}
DEFAULT_GAP = 1.0
REFUSAL_PAUSE = 30 * 60      # a service that refused is left alone this long
MAX_PAGE = 2 << 20           # what is read of a web page (its head is enough)
SENT_KEPT = 2000             # Http.sent keeps the latest this many addresses (an app runs for days)
# DOI prefixes DataCite registers (asked of DataCite first: Crossref never knows them)
DATACITE_PREFIXES = ("10.5281/", "10.5061/", "10.6084/", "10.48550/", "10.1594/", "10.7910/", "10.15468/", "10.17605/",
                     "10.32614/", "10.18129/")

# What a reference keeps of a record (Crossref's carries its whole reference list, licences, links…)
KEEP = ("type", "title", "author", "editor", "issued", "available-date", "container-title", "container-title-short", "volume",
        "issue", "page", "article-number", "DOI", "URL", "publisher", "publisher-place", "ISBN", "ISSN", "PMID", "PMCID", "edition",
        "genre", "number", "abstract", "subtitle", "language", "collection-title", "event-title", "number-of-pages", "version")
CSL_TYPES = {"journal-article": "article-journal", "proceedings-article": "paper-conference", "book-chapter": "chapter",
             "posted-content": "article", "monograph": "book", "edited-book": "book", "reference-book": "book",
             "dissertation": "thesis", "reference-entry": "entry", "peer-review": "review", "other": "article",
             "book-section": "chapter", "book-part": "chapter", "journal": "periodical", "component": "article",
             "dataset": "dataset", "report": "report", "standard": "standard", "book": "book", "journal-issue": "periodical"}


class LookupFailed(Exception):
    """Why a paper couldn't be looked up, in words for the person."""


class Refused(LookupFailed):
    """A service said no (401, 403, 429): not asked again for a while."""


class Unreachable(LookupFailed):
    """The service couldn't be reached (no connection, a time-out): nothing was learned, so a check
    that got this isn't counted as done."""


class NotPublic(LookupFailed):
    """An address off the public web (this computer, its network, a link-local, multicast or unspecified
    address, an IPv4 address inside an IPv6 one), or one with a password or an unusual port: never asked
    (Http.get(public=True): checked again on the address the name resolves to, as it is connected)."""


class TimedOut(Unreachable):
    """The answer didn't come whole before the caller's deadline (Http.get(deadline=)): what came is dropped."""


class NotFound(LookupFailed):
    """Every registry was asked and none knows the DOI (registry_record): an answer, unlike Refused
    or Unreachable."""


class Answer:
    def __init__(self, status: int, body: bytes, headers: dict | None = None, url: str = ""):
        self.status, self.body, self.headers, self.url = status, body, {k.lower(): v for k, v in (headers or {}).items()}, url

    @property
    def content_type(self) -> str:
        return (self.headers.get("content-type") or "").split(";")[0].strip().lower()

    def json(self):
        return json.loads(self.body.decode("utf-8", "replace") or "null")

    def text(self) -> str:
        return self.body.decode("utf-8", "replace")


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    """A redirect answered, not followed (Http.get(follow=False)): urllib then gives it as an HTTPError,
    which _fetch turns into an Answer with its status and Location."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


# The public web only (Http.get(public=True)) ----------------------------------------------------------

_NAT64 = ipaddress.ip_network("64:ff9b::/96")


def address_public(ip) -> bool:
    """Whether an address is on the public internet: not loopback, private (10/8, 172.16/12, 192.168/16, fc00::/7
    …), shared (100.64/10), link-local, multicast, unspecified or reserved; an IPv4 address inside an IPv6 one
    (::ffff:a.b.c.d, NAT64's 64:ff9b::a.b.c.d) is judged as itself, a 6to4 or Teredo one never public."""
    try:
        ip = ip if isinstance(ip, (ipaddress.IPv4Address, ipaddress.IPv6Address)) else ipaddress.ip_address(str(ip).split("%", 1)[0])
    except ValueError:
        return False
    if ip.version == 6:
        if ip.ipv4_mapped is not None:
            return address_public(ip.ipv4_mapped)
        if ip.sixtofour is not None or ip.teredo is not None:
            return False   # (6to4 and Teredo: tunnels through relays, never counted as the public web)
        if ip in _NAT64:
            return address_public(ipaddress.IPv4Address(int(ip) & 0xFFFFFFFF))
    return bool(ip.is_global and not (ip.is_multicast or ip.is_private or ip.is_loopback or ip.is_link_local
                                      or ip.is_unspecified or ip.is_reserved))


def _address_allowed(ip) -> bool:
    return address_public(ip)


def _port_allowed(scheme: str, port) -> bool:
    return port is None or port == {"https": 443, "http": 80}.get(scheme)


def _resolve(host: str, port):
    return socket.getaddrinfo(host, port, 0, socket.SOCK_STREAM)


class _PastDeadline(TimeoutError):
    pass


def _resolve_by(host: str, port, deadline: float | None):
    """_resolve, given up at the deadline (the lookup goes on in its own thread, its answer unused: a name
    lookup can't be stopped)."""
    if deadline is None:
        return _resolve(host, port)
    box: dict = {}

    def run():
        try:
            box["infos"] = _resolve(host, port)
        except BaseException as exc:   # noqa: BLE001 (handed to the caller)
            box["error"] = exc
    worker = threading.Thread(target=run, name="labapp-name-lookup", daemon=True)
    worker.start()
    worker.join(max(0.0, deadline - time.monotonic()))
    if worker.is_alive():
        raise _PastDeadline("deadline")
    if "error" in box:
        raise box["error"]
    return box["infos"]


def url_problem(url: str) -> str:
    """Why an address is not one to ask on the public web ("" when it is): "scheme" (not http(s)), "credentials"
    (a name or password in it), "port" (not the scheme's own), "private" (an address or a name off the public
    web: an IP address that isn't public, localhost, a name without a dot, a number written as a host)."""
    try:
        parts = urllib.parse.urlsplit(url)
        port = parts.port
    except ValueError:
        return "port"
    if parts.scheme not in ("http", "https") or not parts.hostname:
        return "scheme"
    if parts.username is not None or parts.password is not None or "@" in parts.netloc:
        return "credentials"
    if not _port_allowed(parts.scheme, port):
        return "port"
    host = parts.hostname.rstrip(".").lower()
    try:
        ip = ipaddress.ip_address(host.split("%", 1)[0])
    except ValueError:
        ip = None
    if ip is not None:
        return "" if _address_allowed(ip) else "private"
    if host == "localhost" or host.endswith((".localhost", ".local", ".internal", ".lan", ".home.arpa")) or "." not in host:
        return "private"
    if re.fullmatch(r"(?:0x[0-9a-f]+|[0-9.]+)", host):
        return "private"   # (a number written as a host: "2130706433", "0x7f000001", "127.1")
    return ""


class _NotPublicAddress(OSError):
    pass


class _Watch:
    """A request's deadline (time.monotonic()): every socket it opens is shut when it passes, so no read,
    however slowly the other side sends, outlives it."""

    def __init__(self, deadline: float | None):
        self.deadline, self.fired, self.socks = deadline, False, []
        self._lock = threading.Lock()
        self._timer = None
        if deadline is not None:
            left = deadline - time.monotonic()
            if left <= 0:
                self.fired = True
            else:
                self._timer = threading.Timer(left, self._fire)
                self._timer.daemon = True
                self._timer.start()

    def _fire(self):
        with self._lock:
            self.fired = True
            socks = list(self.socks)
        for s in socks:
            try:
                s.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass

    def add(self, sock):
        with self._lock:
            if not self.fired:
                self.socks.append(sock)
                return
        sock.close()
        raise TimeoutError("deadline")

    def stop(self):
        if self._timer is not None:
            self._timer.cancel()


def _public_socket(host: str, port: int, timeout, watch: _Watch, check: bool):
    """A connection to host: every address it resolves to checked (check: public only) before one is used."""
    if watch.fired:
        raise TimeoutError("deadline")
    infos = _resolve_by(host, port, watch.deadline)
    if check:
        for *_x, sa in infos:
            if not _address_allowed(sa[0]):
                raise _NotPublicAddress(f"{host} is not on the public web")   # i18n-ignore (an internal reason)
    err: OSError | None = None
    for family, kind, proto, _name, sa in infos:
        sock = socket.socket(family, kind, proto)
        try:
            watch.add(sock)
            if timeout is not None and timeout is not socket._GLOBAL_DEFAULT_TIMEOUT:
                sock.settimeout(timeout)
            sock.connect(sa)
            return sock
        except OSError as exc:
            err = exc
            sock.close()
    raise err or OSError(f"{host} has no address")   # i18n-ignore (an internal reason)


class _GuardedHTTPConnection(http.client.HTTPConnection):
    def __init__(self, *a, watch: _Watch, check: bool, **kw):
        super().__init__(*a, **kw)
        self._watch, self._check = watch, check

    def connect(self):
        self.sock = _public_socket(self.host, self.port, self.timeout, self._watch, self._check)


class _GuardedHTTPSConnection(http.client.HTTPSConnection):
    def __init__(self, *a, watch: _Watch, check: bool, **kw):
        super().__init__(*a, **kw)
        self._watch, self._check = watch, check

    def connect(self):
        sock = _public_socket(self.host, self.port, self.timeout, self._watch, self._check)
        self.sock = self._context.wrap_socket(sock, server_hostname=self.host)


class _PublicRedirect(urllib.request.HTTPRedirectHandler):
    """A redirect followed only to an address on the public web (http or https, url_problem)."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if url_problem(newurl):
            raise urllib.error.URLError(_NotPublicAddress(newurl))
        return super().redirect_request(req, fp, code, msg, headers, newurl)


class _GuardedHTTPHandler(urllib.request.HTTPHandler):
    def __init__(self, watch: _Watch, check: bool):
        super().__init__()
        self._watch, self._check = watch, check

    def http_open(self, req):
        return self.do_open(functools.partial(_GuardedHTTPConnection, watch=self._watch, check=self._check), req)


class _GuardedHTTPSHandler(urllib.request.HTTPSHandler):
    def __init__(self, watch: _Watch, check: bool):
        super().__init__()
        self._watch, self._check = watch, check

    def https_open(self, req):
        return self.do_open(functools.partial(_GuardedHTTPSConnection, watch=self._watch, check=self._check), req,
                            context=self._context)


class Http:
    """Requests to the lookup services: one at a time per service, its gap kept, refusals honoured.
    standin: {url: answer} (a recorded answer: {"status", "json" | "text" | "file", "headers"}), or a
    function (url) -> answer | None; with a stand-in nothing reaches the network."""

    def __init__(self, user_agent: str, standin=None, gaps: dict | None = None):
        if "@" in user_agent:
            raise ValueError("The User-Agent names the app, never a person")   # i18n-ignore (a programming error)
        self.user_agent = user_agent
        self.standin = standin
        self.gaps = {**GAPS, **(gaps or {})}
        self._locks: dict[str, threading.Lock] = {}
        self._last: dict[str, float] = {}
        self._refused: dict[str, float] = {}
        self._guard = threading.Lock()
        self.sent: list[str] = []   # what was asked, in order (tests read it): the latest SENT_KEPT only

    def _lock(self, service: str) -> threading.Lock:
        with self._guard:
            return self._locks.setdefault(service, threading.Lock())

    def refused(self, service: str) -> bool:
        until = self._refused.get(service)
        return bool(until and time.monotonic() < until)

    def get(self, service: str, url: str, accept: str = "application/json", timeout: float = 25.0,
            max_bytes: int | None = None, to_file: str | None = None, follow: bool = True, public: bool = False,
            deadline: float | None = None) -> Answer:
        """GET an address of a service. 404: LookupFailed("Not found"); 401/403/429: Refused (and
        the service left alone for REFUSAL_PAUSE); a server error (5xx): Unreachable (nothing was
        learned); other failures: LookupFailed. to_file: the body written there (a PDF), not kept in
        memory. follow=False: a redirect is not followed but answered (its status and Location), so
        the caller decides whether to ask the next address (pageevidence: robots.txt on each host).
        public=True: only an address on the public web (url_problem; the address its name resolves to
        checked again as it is connected, so a name can't point it at this computer): else NotPublic, and
        no proxy is used. deadline (a time.monotonic() value): the answer whole by then, however slowly it
        comes (every socket is shut at the deadline; waiting behind another request to the service, its
        gap and the name's lookup count towards it), else TimedOut."""
        if public:
            why = url_problem(url)
            if why:
                raise NotPublic(why)
        if deadline is not None and time.monotonic() >= deadline:
            raise TimedOut("deadline")   # i18n-ignore (LookupFailed stays English: archive matches its words)
        if self.refused(service):
            raise Refused(f"{service} asked to be left alone for a while")   # i18n-ignore (LookupFailed stays English: archive matches its words)
        lock = self._lock(service)
        # (with a deadline, waiting behind another request and the service's gap count towards it: a wait
        # that would end past it is not begun (fix check of 23 Dec 2026))
        if not lock.acquire(timeout=-1 if deadline is None else max(0.0, deadline - time.monotonic())):
            raise TimedOut("deadline")   # i18n-ignore (LookupFailed stays English: archive matches its words)
        try:
            gap = self.gaps.get(service.split(":")[0], DEFAULT_GAP)
            wait = self._last.get(service, 0) + gap - time.monotonic()
            if wait > 0 and self.standin is None:
                if deadline is not None and time.monotonic() + wait >= deadline:
                    raise TimedOut("deadline")   # i18n-ignore (LookupFailed stays English: archive matches its words)
                time.sleep(wait)
            try:
                self.sent.append(url)
                if len(self.sent) > SENT_KEPT:
                    del self.sent[: len(self.sent) - SENT_KEPT]
                if self.standin is not None:
                    ans = self._standin(url)
                elif follow and not public and deadline is None:
                    ans = self._fetch(url, accept, timeout, max_bytes, to_file)   # (as before: a stand-in _fetch keeps working)
                else:
                    ans = self._fetch(url, accept, timeout, max_bytes, to_file, follow=follow, public=public, deadline=deadline)
            finally:
                self._last[service] = time.monotonic()
        finally:
            lock.release()
        if ans.status in (401, 403, 429):
            self._refused[service] = time.monotonic() + REFUSAL_PAUSE
            raise Refused(f"{service} said no ({ans.status})")   # i18n-ignore (LookupFailed stays English: archive matches its words)
        if ans.status == 404 or ans.status == 410:
            raise LookupFailed("Not found")   # i18n-ignore (LookupFailed stays English: archive matches its words)
        if ans.status >= 500:
            raise Unreachable(f"{service} said no ({ans.status})")   # i18n-ignore (LookupFailed stays English: archive matches its words)
        if ans.status >= 400:
            raise LookupFailed(f"{service} said no ({ans.status})")   # i18n-ignore (LookupFailed stays English: archive matches its words)
        if to_file is not None and self.standin is not None:
            with open(to_file, "wb") as fh:
                fh.write(ans.body)
        return ans

    def _standin(self, url: str) -> Answer:
        got = self.standin(url) if callable(self.standin) else self.standin.get(url)
        if got is None:
            return Answer(404, b"", {}, url)
        if isinstance(got, Answer):
            return got
        status = int(got.get("status", 200))
        headers = dict(got.get("headers") or {})
        if "json" in got:
            body = json.dumps(got["json"]).encode()
            headers.setdefault("Content-Type", "application/json")   # i18n-ignore (an HTTP header)
        elif "file" in got:
            with open(got["file"], "rb") as fh:
                body = fh.read()
        elif "bytes" in got:
            body = got["bytes"] if isinstance(got["bytes"], bytes) else str(got["bytes"]).encode("latin-1")
        else:
            body = str(got.get("text", "")).encode()
        return Answer(status, body, headers, got.get("url", url))

    def _fetch(self, url: str, accept: str, timeout: float, max_bytes: int | None, to_file: str | None,
               follow: bool = True, public: bool = False, deadline: float | None = None) -> Answer:
        if public or deadline is not None:
            return self._fetch_guarded(url, accept, timeout, max_bytes, to_file, follow, public, deadline)
        req = urllib.request.Request(url, headers={"User-Agent": self.user_agent, "Accept": accept})
        opener = urllib.request.urlopen if follow else urllib.request.build_opener(_NoRedirect).open
        try:
            with opener(req, timeout=timeout) as r:
                headers = dict(r.headers.items())
                if to_file is not None:
                    size = 0
                    with open(to_file, "wb") as fh:
                        while True:
                            chunk = r.read(1 << 16)
                            if not chunk:
                                break
                            size += len(chunk)
                            if max_bytes and size > max_bytes:
                                raise LookupFailed("The file is larger than archive takes")   # i18n-ignore (LookupFailed stays English: archive matches its words)
                            fh.write(chunk)
                    return Answer(r.status, b"", headers, r.geturl())
                body = r.read(max_bytes + 1) if max_bytes else r.read()
                return Answer(r.status, body[:max_bytes] if max_bytes else body, headers, r.geturl())
        except urllib.error.HTTPError as exc:
            return Answer(exc.code, b"", dict(exc.headers.items()) if exc.headers else {}, url)
        except (urllib.error.URLError, TimeoutError, OSError, ValueError) as exc:
            raise Unreachable(f"Couldn't reach {urllib.parse.urlparse(url).netloc}: {getattr(exc, 'reason', exc)}") from exc   # i18n-ignore (LookupFailed stays English: archive matches its words)

    def _fetch_guarded(self, url: str, accept: str, timeout: float, max_bytes: int | None, to_file: str | None,
                       follow: bool, public: bool, deadline: float | None) -> Answer:
        """_fetch with its own connections: each address checked as it is connected (public), every socket
        shut at the deadline, no proxy, redirects answered unless follow."""
        watch = _Watch(deadline)
        handlers = [urllib.request.ProxyHandler({}), _GuardedHTTPHandler(watch, public), _GuardedHTTPSHandler(watch, public)]
        handlers.append(_NoRedirect() if not follow else _PublicRedirect() if public else urllib.request.HTTPRedirectHandler())
        opener = urllib.request.build_opener(*handlers)
        req = urllib.request.Request(url, headers={"User-Agent": self.user_agent, "Accept": accept})
        try:
            with opener.open(req, timeout=timeout) as r:
                headers = dict(r.headers.items())
                body = r.read(max_bytes + 1) if max_bytes else r.read()
                if watch.fired:
                    raise TimedOut("deadline")   # i18n-ignore (LookupFailed stays English: archive matches its words)
                if to_file is not None:
                    if max_bytes and len(body) > max_bytes:
                        raise LookupFailed("The file is larger than archive takes")   # i18n-ignore (LookupFailed stays English: archive matches its words)
                    with open(to_file, "wb") as fh:
                        fh.write(body)
                    return Answer(r.status, b"", headers, r.geturl())
                return Answer(r.status, body[:max_bytes] if max_bytes else body, headers, r.geturl())
        except urllib.error.HTTPError as exc:
            if watch.fired:
                raise TimedOut("deadline") from exc   # i18n-ignore (LookupFailed stays English: archive matches its words)
            return Answer(exc.code, b"", dict(exc.headers.items()) if exc.headers else {}, url)
        except LookupFailed:
            raise
        except (urllib.error.URLError, TimeoutError, OSError, ValueError, http.client.HTTPException) as exc:
            reason = getattr(exc, "reason", exc)
            if isinstance(reason, _NotPublicAddress) or isinstance(exc, _NotPublicAddress):
                raise NotPublic("private") from exc   # i18n-ignore (LookupFailed stays English: archive matches its words)
            if watch.fired or isinstance(reason, _PastDeadline) or (deadline is not None and time.monotonic() >= deadline):
                raise TimedOut("deadline") from exc   # i18n-ignore (LookupFailed stays English: archive matches its words)
            raise Unreachable(f"Couldn't reach {urllib.parse.urlparse(url).netloc}: {reason}") from exc   # i18n-ignore (LookupFailed stays English: archive matches its words)
        finally:
            watch.stop()


# CSL from each service's records -------------------------------------------------------------------

def _first(v):
    return (v[0] if v else "") if isinstance(v, list) else (v or "")


def _strip_tags(s) -> str:
    s = re.sub(r"</?(?:jats:)?[a-zA-Z][^>]*>", " ", str(s or ""))
    return re.sub(r"\s+", " ", html.unescape(s)).strip()


def slim(item: dict) -> dict:
    """A record (Crossref's own or CSL JSON from any service) as a reference keeps it."""
    out = {k: item[k] for k in KEEP if item.get(k) not in (None, "", [])}
    for k in ("title", "container-title", "container-title-short", "subtitle", "ISSN", "ISBN", "collection-title", "event-title"):
        if isinstance(out.get(k), list):
            out[k] = out[k][0] if out[k] else ""
    if out.get("subtitle") and out.get("title") and out["subtitle"].lower() not in out["title"].lower():
        out["title"] = f"{out['title']}: {out['subtitle']}"
    out.pop("subtitle", None)
    for k in ("title", "container-title"):
        if out.get(k):
            out[k] = re.sub(r"\s+", " ", html.unescape(str(out[k]))).strip()
    if out.get("abstract"):
        out["abstract"] = _strip_tags(out["abstract"])
        out["abstract"] = re.sub(r"^(?:abstract|summary)\s*[:.]?\s+", "", out["abstract"], flags=re.I)
    if out.get("DOI"):
        out["DOI"] = idmod.norm_doi(out["DOI"])
    out["type"] = CSL_TYPES.get(out.get("type") or "", out.get("type") or "article-journal")
    for role in ("author", "editor"):
        people = []
        for a in out.get(role) or []:
            if not isinstance(a, dict):
                continue
            p = {k: a[k] for k in ("family", "given", "literal", "suffix", "non-dropping-particle", "dropping-particle") if a.get(k)}
            if a.get("name") and not p:
                p["literal"] = a["name"]
            if p:
                people.append(p)
        if people:
            out[role] = people
        else:
            out.pop(role, None)
    if isinstance(out.get("issued"), dict) and not out["issued"].get("date-parts") and not out["issued"].get("literal") and not out["issued"].get("raw"):
        out.pop("issued")
    for k in ("PMID", "volume", "issue", "page", "version"):
        if k in out and not isinstance(out[k], str):
            out[k] = str(out[k])
    return {k: v for k, v in out.items() if v not in (None, "", [])}


def _parts(rec, key: str) -> list | None:
    """A Crossref date's date-parts ([[2018, 3, 1]]), or None when it has no year."""
    got = ((rec or {}).get(key) or {}).get("date-parts") if isinstance((rec or {}).get(key), dict) else None
    return got if got and got[0] and got[0][0] else None


def crossref_dates(msg: dict) -> dict:
    """A Crossref record's dates: {"print": the print issue's (published-print, else its journal issue's),
    "online": published-online, "issued": Crossref's "issued" (the earliest it knows)}, each date-parts
    or None."""
    return {"print": _parts(msg, "published-print") or _parts(msg.get("journal-issue"), "published-print"),
            "online": _parts(msg, "published-online"), "issued": _parts(msg, "issued")}


# Crossref types that are journal articles (cited by the print issue's year only once in an issue)
_JOURNAL_ARTICLE = ("journal-article",)


def crossref_type(msg: dict) -> str:
    """A Crossref record's CSL type: the one answer capture (crossref_csl) and the audit (verify) both
    use. A journal's reviewed preprint (eLife's, typed posted-content) is a journal article."""
    ctype = str((msg or {}).get("type") or "")
    if ctype == "posted-content" and preprintrule.journal_doi((msg or {}).get("DOI")):
        return "article-journal"
    return CSL_TYPES.get(ctype, ctype or "article-journal")


def crossref_years(msg: dict) -> list[int]:
    """The years a Crossref record's own dates give the work (print, online, issued, the journal issue's,
    "published"), sorted, a digitisation's aside (dates from the year the DOI was registered when that
    was years after the work). Two or more: the registry can't say alone which year the reference
    prints (audit rules 7, 22 Dec 2026: Crossref's print date won silently, and a wrong year was marked)."""
    msg = msg or {}
    issue = msg.get("journal-issue") if isinstance(msg.get("journal-issue"), dict) else {}
    years: list[int] = []
    for got in (_parts(msg, "published-print"), _parts(msg, "published-online"), _parts(msg, "issued"),
                _parts(issue, "published-print"), _parts(issue, "published-online"), _parts(msg, "published")):
        try:
            y = int(got[0][0]) if got else None
        except (TypeError, ValueError):
            y = None
        if y and y not in years:
            years.append(y)
    created = _parts(msg, "created")
    try:
        cy = int(created[0][0]) if created else None
    except (TypeError, ValueError):
        cy = None
    if years and cy and cy - min(years) > 2:
        years = [y for y in years if y < cy - 1]
    return sorted(years)


def crossref_cited(msg: dict) -> dict:
    """The date a Crossref record is cited by, the one answer capture and the audit both use:
    {"date": date-parts ([[y, m, d]]) or None, "from": "print" | "posted" | "issued", "online":
    the online date to keep as available-date (when the cited date is the print one and the online
    date differs), or None, "years": the years the record's own dates give (crossref_years), "doubt":
    whether they give more than one (never silent: the audit asks a person, year-dates-differ)}.

      a preprint (posted-content, not a journal's)     its posted date, else issued
      a print date, and a volume or an issue, or a     the print date (a book's or a chapter's print
        type other than a journal article              year too: issued is the earliest, the online one)
      otherwise                                        Crossref's issued (online first: no issue yet),
                                                       else published-online, published, posted, created"""
    msg = msg or {}
    dates = crossref_dates(msg)
    ctype = str(msg.get("type") or "")
    fallback = dates["issued"]
    if not fallback:
        for k in ("published-print", "published-online", "published", "posted", "created"):
            if _parts(msg, k):
                fallback = _parts(msg, k)
                break
    years = crossref_years(msg)
    if crossref_type(msg) == "article":   # (a preprint: posted-content)
        return {"date": _parts(msg, "posted") or fallback, "from": "posted", "online": None, "years": years, "doubt": False}
    doubt = len(years) > 1
    placed = bool(str(msg.get("volume") or "").strip() or str(msg.get("issue") or "").strip())
    if dates["print"] and (placed or ctype not in _JOURNAL_ARTICLE):
        online = dates["online"] or fallback
        return {"date": dates["print"], "from": "print", "online": online if online and online != dates["print"] else None,
                "years": years, "doubt": doubt}
    return {"date": fallback, "from": "issued", "online": None, "years": years, "doubt": doubt}


def _journal_name(s) -> str:
    """A journal's name as a registry gives it, without markup, entities or trade marks ("PhytoFrontiers™")."""
    s = html.unescape(_first(s) if isinstance(s, list) else str(s or ""))
    return re.sub(r"\s+", " ", re.sub(r"[™®©]", "", s)).strip()


def crossref_short(msg: dict) -> str:
    """Crossref's short name for the journal (short-container-title), when it can be the journal's
    (journalabbr.plausible: not a platform's code such as "aos" or "horts"), else ""."""
    shorts = msg.get("short-container-title") or msg.get("container-title-short") or []
    shorts = [shorts] if isinstance(shorts, str) else list(shorts)
    item = {"container-title": _journal_name(msg.get("container-title")), "ISSN": msg.get("ISSN"), "DOI": msg.get("DOI")}
    return next((s for s in (_journal_name(x) for x in shorts) if journalabbr.plausible(s, item)), "")


def crossref_csl(msg: dict) -> dict:
    """A Crossref works record (its "message") as CSL. The type and the date are crossref_type's and
    crossref_cited's (the print issue's year for a paper in a volume, the online date kept as
    available-date); the journal's short name Crossref's own when it can be the journal's (the
    module's notes)."""
    item = dict(msg)
    # (a paper in a volume is cited by its print issue's year: Crossref's "issued" is the earliest date
    # it knows, the online one: issued 2017-10-31, print 2018-03-01 is a 2018 paper)
    cited = crossref_cited(msg)
    item.pop("issued", None)
    item.pop("available-date", None)
    if cited["date"]:
        item["issued"] = {"date-parts": cited["date"]}
    if cited["online"]:
        item["available-date"] = {"date-parts": cited["online"]}
    for k in ("container-title", "short-container-title"):
        if item.get(k):
            item[k] = _journal_name(item[k])
    item.pop("short-container-title", None)
    short = crossref_short(msg)
    if short:
        item["container-title-short"] = short
    else:
        item.pop("container-title-short", None)
    raw_type = str(msg.get("type") or "")
    item["type"] = crossref_type(msg)
    if raw_type == "posted-content" and item["type"] == "article-journal":
        # (a journal's reviewed preprint, eLife's: Crossref types it posted-content, but it is the
        # journal's, reviewed there: a journal article in that journal, never a preprint)
        if not item.get("container-title"):
            inst = (msg.get("institution") or [{}])[0].get("name") or ""
            item["container-title"] = inst or re.sub(r"\s+(?:Sciences\s+)?Publications.*$", "", str(msg.get("publisher") or ""))
    if not item.get("container-title") and raw_type == "posted-content":
        inst = (msg.get("institution") or [{}])[0].get("name") or msg.get("publisher") or ""
        if "bioRxiv" in inst or "medRxiv" in inst:
            item["container-title"] = "medRxiv" if "medRxiv" in inst else "bioRxiv"
        elif msg.get("group-title"):
            item["container-title"] = msg["group-title"]
    if item.get("page") is None and msg.get("article-number"):
        item["page"] = msg["article-number"]
    return slim(item)


def _date_parts(text: str) -> list | None:
    m = re.match(r"^\s*(\d{4})(?:[-/](\d{1,2}))?(?:[-/](\d{1,2}))?", str(text or ""))
    return [int(x) for x in m.groups() if x] if m else None


def _person(name: str) -> dict:
    """"Ada Okafor" / "Okafor, Ada" / "Okafor A" as CSL."""
    n = re.sub(r"\s+", " ", str(name or "")).strip()
    if "," in n:
        fam, given = [x.strip() for x in n.split(",", 1)]
        return {"family": fam, **({"given": given} if given else {})}
    parts = n.split(" ")
    if len(parts) == 1:
        return {"literal": n}
    if re.fullmatch(r"[A-Z]{1,3}", parts[-1]):   # (PubMed's "Okafor AB")
        return {"family": " ".join(parts[:-1]), "given": ". ".join(parts[-1]) + "."}
    return {"family": parts[-1], "given": " ".join(parts[:-1])}


def europepmc_csl(r: dict) -> dict:
    """A Europe PMC search result (resultType=core) as CSL."""
    item: dict = {"type": "article-journal", "title": (r.get("title") or "").rstrip(".")}
    people = []
    for a in (r.get("authorList") or {}).get("author") or []:
        if a.get("lastName"):
            people.append({"family": a["lastName"], **({"given": a.get("firstName") or a.get("initials")} if a.get("firstName") or a.get("initials") else {})})
        elif a.get("collectiveName"):
            people.append({"literal": a["collectiveName"]})
    if people:
        item["author"] = people
    ji = r.get("journalInfo") or {}
    journal = (ji.get("journal") or {}).get("title") or r.get("journalTitle")
    if journal:
        item["container-title"] = journal
    for src, dst in (("volume", "volume"), ("issue", "issue")):
        if ji.get(src):
            item[dst] = str(ji[src])
    if r.get("pageInfo"):
        item["page"] = r["pageInfo"]
    date = _date_parts(r.get("firstPublicationDate") or ji.get("printPublicationDate") or r.get("pubYear") or "")
    if date:
        item["issued"] = {"date-parts": [date]}
    for src, dst in (("doi", "DOI"), ("pmid", "PMID"), ("pmcid", "PMCID"), ("abstractText", "abstract")):
        if r.get(src):
            item[dst] = r[src]
    if r.get("pubType") and "preprint" in str(r.get("pubType")).lower():
        item["type"] = "article"
    return slim(item)


def arxiv_csl(entry: ET.Element) -> dict:
    """An arXiv API (Atom) entry as CSL: a preprint with arXiv's own DOI (10.48550/arXiv.<id>)."""
    ns = {"a": "http://www.w3.org/2005/Atom", "x": "http://arxiv.org/schemas/atom"}
    raw_id = (entry.findtext("a:id", "", ns) or "").rsplit("/abs/", 1)[-1]
    aid = re.sub(r"v\d+$", "", raw_id)
    item: dict = {"type": "article", "title": re.sub(r"\s+", " ", entry.findtext("a:title", "", ns)).strip(),
                  "container-title": "arXiv", "number": f"arXiv:{aid}", "URL": f"https://arxiv.org/abs/{aid}",
                  "DOI": idmod.ascii_lower(f"10.48550/arxiv.{aid}"), "publisher": "arXiv"}
    item["author"] = [_person(a.findtext("a:name", "", ns)) for a in entry.findall("a:author", ns) if a.findtext("a:name", "", ns)]
    date = _date_parts(entry.findtext("a:published", "", ns))
    if date:
        item["issued"] = {"date-parts": [date]}
    summary = entry.findtext("a:summary", "", ns)
    if summary:
        item["abstract"] = re.sub(r"\s+", " ", summary).strip()
    return slim(item)


def arxiv_published_doi(entry: ET.Element) -> str:
    """The journal DOI arXiv lists for a paper (its authors add it once published), or ""."""
    return idmod.norm_doi(entry.findtext("{http://arxiv.org/schemas/atom}doi", "") or "")


def split_person(name: str) -> tuple[dict | None, bool]:
    """A name as a registry gives it, split only where the registry says where the family name ends:
    "Family, Given" (its comma), or one word (nothing to split). Otherwise kept whole as a literal,
    with False: no one has said which part is the family name ("Anna van der Berg", "García López",
    a group's name). (person, sure)."""
    n = re.sub(r"\s+", " ", str(name or "")).strip()
    n = re.sub(r"^(?:Dr|Prof|Mr|Ms|Mrs)\.?\s+", "", n)
    if not n:
        return None, True
    if n.count(",") == 1:
        fam, given = [x.strip() for x in n.split(",", 1)]
        if fam:
            return {"family": fam, **({"given": given} if given else {})}, True
    if " " not in n:
        return {"literal": n}, True
    return {"literal": n}, False


def biorxiv_people(text: str) -> tuple[list, list]:
    """bioRxiv's "Family, G.; Family, G." author list: (CSL names, [indexes of names kept whole])."""
    people, unsure = [], []
    for part in str(text or "").split(";"):
        p, sure = split_person(part)
        if p:
            if not sure:
                unsure.append(len(people))
            people.append(p)
    return people, unsure


def biorxiv_csl(rec: dict, server: str) -> dict:
    """A bioRxiv / medRxiv API record (details) as CSL."""
    item: dict = {"type": "article", "title": rec.get("title", ""), "container-title": "medRxiv" if server == "medrxiv" else "bioRxiv",
                  "DOI": rec.get("doi", ""), "publisher": "Cold Spring Harbor Laboratory",   # i18n-ignore (data)
                  "abstract": rec.get("abstract", "")}
    people, _unsure = biorxiv_people(rec.get("authors"))
    if people:
        item["author"] = people
    date = _date_parts(rec.get("date"))
    if date:
        item["issued"] = {"date-parts": [date]}
    if rec.get("doi"):
        item["URL"] = f"https://www.{server}.org/content/{rec['doi']}v{rec.get('version') or 1}"
    return slim(item)


def openlibrary_csl(rec: dict, isbn: str) -> dict:
    item: dict = {"type": "book", "title": rec.get("title", ""), "ISBN": isbn}
    if rec.get("subtitle"):
        item["subtitle"] = rec["subtitle"]
    people = [_person(a.get("name", "")) for a in rec.get("authors") or [] if a.get("name")]
    if people:
        item["author"] = people
    pubs = [p.get("name") for p in rec.get("publishers") or [] if p.get("name")]
    if pubs:
        item["publisher"] = pubs[0]
    places = [p.get("name") for p in rec.get("publish_places") or [] if p.get("name")]
    if places:
        item["publisher-place"] = places[0]
    y = re.search(r"\d{4}", str(rec.get("publish_date") or ""))
    if y:
        item["issued"] = {"date-parts": [[int(y.group(0))]]}
    if rec.get("number_of_pages"):
        item["number-of-pages"] = str(rec["number_of_pages"])
    return slim(item)


# The services ------------------------------------------------------------------------------------------

def crossref_work(http: Http, doi: str) -> dict:
    """Crossref's whole record of a DOI (its "message"), for the details and for what the open-access
    finder and the health checks read (licences, links, relations, retractions)."""
    ans = http.get("crossref", f"{CROSSREF}/works/{urllib.parse.quote(idmod.request_doi(doi), safe='/:;()')}")   # (review n2)
    got = _read_json(ans, "Crossref")   # i18n-ignore (a service's name)
    msg = got.get("message") if isinstance(got, dict) else None
    if not isinstance(msg, dict):
        raise Unreachable("Crossref's answer wasn't a record")   # i18n-ignore (LookupFailed stays English: archive matches its words)
    return msg


# DataCite (Zenodo, figshare, Dryad…): its own JSON, not its CSL (which types software "article" and
# keeps Zenodo's whole names in "family")
DATACITE_TYPES = {"software": "software", "computationalnotebook": "software", "dataset": "dataset", "datapaper": "article-journal",
                  "journalarticle": "article-journal", "preprint": "article", "book": "book", "bookchapter": "chapter",
                  "conferencepaper": "paper-conference", "conferenceproceeding": "book", "dissertation": "thesis",
                  "report": "report", "standard": "standard", "image": "graphic", "audiovisual": "motion_picture",
                  "sound": "song", "text": "document", "collection": "collection", "peerreview": "review",
                  "presentation": "speech", "poster": "speech"}


def datacite_person(c: dict) -> tuple[dict | None, bool]:
    """A DataCite creator or contributor as CSL, and whether its split is DataCite's own: (person,
    sure). Split only where DataCite gives them apart: givenName and familyName, or a Personal name
    written "Family, Given" (DataCite's form). An organisation is a literal. A whole name with nothing
    to say where the family name starts (the whole name in familyName, as Zenodo often sends it, or a
    name with no nameType) is kept whole as a literal, sure False: a person splits it, and the audit
    never takes a split for the registry's own."""
    if not isinstance(c, dict):
        return None, True
    name = re.sub(r"\s+", " ", str(c.get("name") or "")).strip()
    fam = re.sub(r"\s+", " ", str(c.get("familyName") or "")).strip()
    given = re.sub(r"\s+", " ", str(c.get("givenName") or "")).strip()
    if c.get("nameType") == "Organizational":
        return ({"literal": name or fam}, True) if (name or fam) else (None, True)
    if fam and given:
        return {"family": fam, "given": given}, True
    whole = re.sub(r"^(?:Dr|Prof|Mr|Ms|Mrs)\.?\s+", "", fam or name)
    if not whole:
        return None, True
    if c.get("nameType") == "Personal" or "," not in whole:
        return split_person(whole)
    return {"literal": whole}, False   # (a comma, but no word that it is a person's name)


def _datacite_person(c: dict) -> dict | None:
    return datacite_person(c)[0]


def datacite_type(attrs: dict) -> str:
    """A DataCite record's CSL type (resourceTypeGeneral, else DataCite's own citeproc type when it says
    more than "article"), the one answer capture and the audit both use."""
    types = (attrs or {}).get("types") or {}
    general = re.sub(r"[^a-z]", "", str(types.get("resourceTypeGeneral") or "").lower())
    citeproc = str(types.get("citeproc") or "")
    return DATACITE_TYPES.get(general) or (citeproc if citeproc not in ("", "article", "article-journal") else "document")


def datacite_date(attrs: dict) -> list | None:
    """The date a DataCite record is cited by ([y, m, d] or [y]), the one answer capture and the audit
    both use: the Issued date when it falls in the publicationYear (the year DataCite's own citation
    prints), else the publicationYear alone."""
    a = attrs or {}
    issued = next((_date_parts(d.get("date")) for d in a.get("dates") or [] if isinstance(d, dict) and d.get("dateType") == "Issued"
                   and _date_parts(d.get("date"))), None)
    year = _date_parts(str(a.get("publicationYear") or ""))
    if year and (not issued or issued[0] != year[0]):
        return [year[0]]
    return issued


def _datacite_relations(attrs: dict) -> dict:
    rel: dict = {}
    for r in attrs.get("relatedIdentifiers") or []:
        if isinstance(r, dict) and str(r.get("relatedIdentifierType") or "DOI").upper() == "DOI" and r.get("relatedIdentifier"):
            rel.setdefault(r.get("relationType") or "", []).append(idmod.norm_doi(r["relatedIdentifier"]))
    return rel


def datacite_csl(attrs: dict) -> dict:
    """A DataCite record (api.datacite.org/dois/<doi>: data.attributes) as CSL."""
    a = attrs or {}
    kind = datacite_type(a)
    titles = [t for t in a.get("titles") or [] if isinstance(t, dict) and t.get("title")]
    main = next((t["title"] for t in titles if not t.get("titleType")), titles[0]["title"] if titles else "")
    sub = next((t["title"] for t in titles if t.get("titleType") == "Subtitle"), "")
    item: dict = {"type": kind, "title": main, "DOI": a.get("doi") or "", "URL": a.get("url") or ""}
    if sub:
        item["subtitle"] = sub
    people = [p for p in (_datacite_person(c) for c in a.get("creators") or []) if p]
    if people:
        item["author"] = people
    pub = a.get("publisher")
    pub = pub.get("name") if isinstance(pub, dict) else pub
    if pub:
        item["publisher"] = str(pub)
        if kind == "article" and preprintrule.server_named(pub):   # (arXiv's own DOIs: the server is where it's published)
            item["container-title"] = str(pub)
    if a.get("version"):
        item["version"] = str(a["version"]).strip()
    date = datacite_date(a)
    if date:
        item["issued"] = {"date-parts": [date]}
    container = a.get("container") or {}
    if isinstance(container, dict) and container.get("title") and kind in ("article-journal", "chapter", "paper-conference"):
        item["container-title"] = container["title"]
        for k in ("volume", "issue"):
            if container.get(k):
                item[k] = str(container[k])
        if container.get("firstPage"):
            item["page"] = str(container["firstPage"]) + (f"-{container['lastPage']}" if container.get("lastPage") else "")
    abstract = next((d.get("description") for d in a.get("descriptions") or []
                     if isinstance(d, dict) and d.get("descriptionType") == "Abstract" and d.get("description")), "")
    if abstract:
        item["abstract"] = abstract
    return slim(item)


@dataclass
class RegistryRecord:
    """A DOI's record as its registry keeps it, and as a reference keeps it.

    csl       the record as a reference keeps it (slim): what Add by DOI saves
    raw       the registry's own record (Crossref's "message", DataCite's data.attributes, bioRxiv's
              details), for comparing what CSL leaves out
    source    "Crossref", "DataCite" or "bioRxiv" (or "medRxiv")
    doi       the DOI asked about (normalised)
    dates     Crossref's: {"print", "online", "issued"} (crossref_dates); {} for the others
    versions  DataCite's: {"concept": the all-versions DOI, "version": the version DOI csl carries,
              "versions": the concept's HasVersion DOIs, "version_of": what a version DOI IsVersionOf};
              {} when the record has no versions
    unsure    indexes into csl["author"] of names the registry gave whole, with nothing to say where
              the family name starts (kept as literals): a person splits them
    doi_changed  (a property) True when csl carries another DOI than the one asked about (an
              all-versions DOI: the cited version's DOI given instead): tell the person
    """
    csl: dict
    raw: dict
    source: str
    doi: str
    dates: dict = field(default_factory=dict)
    versions: dict = field(default_factory=dict)
    unsure: list = field(default_factory=list)

    @property
    def doi_changed(self) -> bool:
        got = idmod.norm_doi((self.csl or {}).get("DOI"))
        return bool(got) and got != idmod.norm_doi(self.doi)


def _read_json(ans: Answer, service: str):
    """An answer's JSON; an answer that isn't JSON (a sign-in page, a proxy's error page) is Unreachable:
    nothing was learned from it."""
    try:
        return ans.json()
    except ValueError as exc:
        raise Unreachable(f"{service}'s answer couldn't be read") from exc   # i18n-ignore (LookupFailed stays English: archive matches its words)


def datacite_record(http: Http, doi: str) -> RegistryRecord:
    """DataCite's record of a DOI. An all-versions ("concept") DOI (HasVersion links, no IsVersionOf):
    the version DOI whose version is the record's is asked for (one search) and its record given, the
    concept DOI in .versions (a citation names the version used: the concept DOI always leads to the
    newest)."""
    doi = idmod.request_doi(doi)   # (a %-code read only in a doi.org address: review n2)
    ans = http.get("datacite", f"{DATACITE}/dois/{urllib.parse.quote(doi, safe='/:;()')}")
    got = _read_json(ans, "DataCite")   # i18n-ignore (a service's name)
    data = got.get("data") if isinstance(got, dict) else None
    attrs = data.get("attributes") if isinstance(data, dict) else None
    if not isinstance(attrs, dict):
        raise Unreachable("DataCite's answer wasn't a record")   # i18n-ignore (LookupFailed stays English: archive matches its words)
    rel = _datacite_relations(attrs)
    versions: dict = {}
    used = attrs
    if rel.get("IsVersionOf"):
        versions = {"concept": rel["IsVersionOf"][0], "version": doi, "version_of": rel["IsVersionOf"][0]}
    elif rel.get("HasVersion"):
        versions = {"concept": doi, "version": "", "versions": rel["HasVersion"]}
        if attrs.get("version"):
            found = datacite_version(http, doi, str(attrs["version"]))
            if found is not None:
                versions["version"] = idmod.norm_doi(found.get("doi"))
                used = found
    csl = datacite_csl(used)
    return RegistryRecord(csl=csl, raw=attrs, source="DataCite", doi=doi, versions=versions,   # i18n-ignore (a service's name)
                          unsure=datacite_unsure(used))


def datacite_unsure(attrs: dict) -> list:
    """Indexes into datacite_csl(attrs)["author"] of names DataCite gave whole (datacite_person: not sure)."""
    out, i = [], 0
    for c in (attrs or {}).get("creators") or []:
        p, sure = datacite_person(c)
        if p:
            if not sure:
                out.append(i)
            i += 1
    return out


def datacite_version(http: Http, concept: str, version: str) -> dict | None:
    """The record (data.attributes) of the version DOI of `concept` whose version is `version` ("1.2",
    "v1.2" and "V1.2" alike), or None (DataCite's search: one request, every spelling asked at once;
    a failure is no answer)."""
    bare = re.sub(r"^v(?=\d)", "", str(version or "").strip(), flags=re.I)
    if not bare:
        return None
    forms = list(dict.fromkeys((str(version).strip(), bare, "v" + bare, "V" + bare)))
    said = " OR ".join('"' + f.replace('"', "") + '"' for f in forms)
    q = f'relatedIdentifiers.relatedIdentifier:"{idmod.norm_doi(concept)}" AND version:({said})'
    try:
        got = http.get("datacite", f"{DATACITE}/dois?{urllib.parse.urlencode({'query': q, 'page[size]': 10})}").json()
    except (LookupFailed, ValueError):
        return None
    for d in (got or {}).get("data") or [] if isinstance(got, dict) else []:
        a = (d or {}).get("attributes") or {}
        if str(a.get("version") or "").strip() in forms and idmod.norm_doi(concept) in _datacite_relations(a).get("IsVersionOf", []):
            return a
    return None


def registry_record(http: Http, doi: str) -> RegistryRecord:
    """A DOI's record from its registry: Crossref's, else DataCite's (data, software, Zenodo), else, for
    a bioRxiv / medRxiv DOI, bioRxiv's. Crossref pausing us (Refused) is no answer: the others are
    asked, and if none knows the DOI the refusal is raised (not "not found"). LookupFailed("Not
    found"-like words) when nobody knows it; Unreachable when the network failed."""
    doi = idmod.request_doi(doi)   # (a %-code read only in a doi.org address: review n2)
    refused = None

    def crossref():
        msg = crossref_work(http, doi)
        return RegistryRecord(csl=crossref_csl(msg), raw=msg, source="Crossref", doi=doi, dates=crossref_dates(msg))   # i18n-ignore (a service's name)

    # (DataCite's own prefixes asked of DataCite first: one request, not a 404 from Crossref before it)
    order = (lambda: datacite_record(http, doi), crossref) if doi.startswith(DATACITE_PREFIXES) else \
        (crossref, lambda: datacite_record(http, doi))
    for ask in order:
        try:
            return ask()
        except Refused as exc:
            refused = refused or exc
        except Unreachable:
            raise
        except LookupFailed as exc:
            if str(exc) != "Not found":   # i18n-ignore (the word for a 404)
                raise
    if doi.startswith("10.1101/") and preprintrule.server_of_doi(doi):   # (not Cold Spring Harbor's journals: 10.1101/gr.…)
        unreachable = None
        for server, name in (("biorxiv", "bioRxiv"), ("medrxiv", "medRxiv")):   # i18n-ignore (services' names)
            try:
                got = _read_json(http.get("biorxiv", f"{BIORXIV}/details/{server}/{doi}"), name)
            except Unreachable as exc:
                unreachable = unreachable or exc
                continue
            except LookupFailed:
                continue
            recs = got.get("collection") or [] if isinstance(got, dict) else []
            if recs and isinstance(recs[-1], dict):
                return RegistryRecord(csl=biorxiv_csl(recs[-1], server), raw=recs[-1], source=name, doi=doi,
                                      unsure=biorxiv_people(recs[-1].get("authors"))[1])
        if unreachable is not None:
            raise unreachable   # (bioRxiv couldn't be asked: not "nobody knows it")
    if refused is not None:
        raise refused
    raise NotFound("Neither Crossref nor DataCite knows that DOI.")   # i18n-ignore (LookupFailed stays English: archive matches its words)


def by_doi(http: Http, doi: str) -> dict:
    """A DOI's record as a reference keeps it (registry_record(...).csl)."""
    return registry_record(http, doi).csl


def by_pubmed(http: Http, kind: str, ident: str) -> dict:
    """A PMID's or PMCID's record: NCBI's citation API, else Europe PMC's."""
    try:
        ans = http.get("ncbi", f"{NCBI}/{'pmc' if kind == 'pmcid' else 'pubmed'}/?format=csl&id={urllib.parse.quote(ident)}", accept="*/*")
        got = ans.json()
        if isinstance(got, list):
            got = got[0] if got else {}
        if got and got.get("status") != "error" and got.get("title"):
            csl = slim(got)
            csl["PMID" if kind == "pmid" else "PMCID"] = ident
            if kind == "pmcid" and got.get("PMID"):
                csl["PMID"] = str(got["PMID"])
            return csl
    except (LookupFailed, ValueError):
        pass
    q = f"EXT_ID:{ident} AND SRC:MED" if kind == "pmid" else f"PMCID:{ident}"
    rec = europepmc_record(http, q)
    if rec is None:
        raise LookupFailed(f"PubMed doesn't know that {'PMID' if kind == 'pmid' else 'PMCID'}.")   # i18n-ignore (LookupFailed stays English: archive matches its words)
    return europepmc_csl(rec)


def europepmc_record(http: Http, query: str) -> dict | None:
    """Europe PMC's first record for a query (resultType=core: open-access flags, full-text links)."""
    url = f"{EUROPEPMC}/search?{urllib.parse.urlencode({'query': query, 'resultType': 'core', 'format': 'json', 'pageSize': 1})}"
    try:
        got = http.get("europepmc", url).json()
    except (LookupFailed, ValueError):
        return None
    hits = (got.get("resultList") or {}).get("result") or []
    return hits[0] if hits else None


def arxiv_entry(http: Http, aid: str) -> ET.Element:
    ans = http.get("arxiv", f"{ARXIV}?{urllib.parse.urlencode({'id_list': aid, 'max_results': 1})}", accept="application/atom+xml")
    try:
        root = ET.fromstring(ans.body)
    except ET.ParseError as exc:
        raise LookupFailed("arXiv's answer couldn't be read") from exc   # i18n-ignore (LookupFailed stays English: archive matches its words)
    entry = root.find("{http://www.w3.org/2005/Atom}entry")
    if entry is None or not entry.findtext("{http://www.w3.org/2005/Atom}title") or \
            "error" in (entry.findtext("{http://www.w3.org/2005/Atom}title") or "").lower()[:6]:
        raise LookupFailed("arXiv doesn't know that id.")   # i18n-ignore (LookupFailed stays English: archive matches its words)
    return entry


def by_arxiv(http: Http, aid: str) -> dict:
    return arxiv_csl(arxiv_entry(http, re.sub(r"v\d+$", "", aid)))


def by_isbn(http: Http, isbn: str) -> dict:
    """A book by its ISBN: Crossref's record (scholarly books), else Open Library's."""
    isbn = re.sub(r"[\s\-]", "", isbn).upper()
    try:
        got = http.get("crossref", f"{CROSSREF}/works?{urllib.parse.urlencode({'filter': f'isbn:{isbn}', 'rows': 2})}").json()
        items = (got.get("message") or {}).get("items") or []
        books = [i for i in items if i.get("type") in ("book", "monograph", "edited-book", "reference-book")] or items
        if books:
            csl = crossref_csl(books[0])
            csl["ISBN"] = isbn
            return csl
    except (LookupFailed, ValueError):
        pass
    try:
        got = http.get("openlibrary", f"{OPENLIBRARY}/api/books?{urllib.parse.urlencode({'bibkeys': f'ISBN:{isbn}', 'format': 'json', 'jscmd': 'data'})}").json()
    except (LookupFailed, ValueError):
        got = {}
    rec = got.get(f"ISBN:{isbn}") if isinstance(got, dict) else None
    if not rec:
        raise LookupFailed("Neither Crossref nor Open Library knows that ISBN.")   # i18n-ignore (LookupFailed stays English: archive matches its words)
    return openlibrary_csl(rec, isbn)


# A web page's own description of itself (the tags Google Scholar reads) ----------------------------------

# A tag is read attribute by attribute first (a ">" inside a quoted value is the value's); one that doesn't read
# so (a doubled or inner quote, a framework's "@x" or "[x]" attribute, a value over 10,000 characters, a value
# holding "<meta") is read as it always was, up to its first ">". Tags never overlap: the next starts after the
# last one's end. A tag read attribute by attribute holds no "<meta", so tags start where they always did, and
# no tag main's reading found is hidden inside another; each reading stops at the next "<meta", so every
# character is read a bounded number of times: a page of any shape is read in one pass, in memory as large as
# the page (review F1 of 23 Dec 2026).
_META_AT = re.compile(r"<meta\b", re.I)
_NOT_META = r"<(?!(?i:meta)\b)"
_META_RUN = re.compile(r"""(?:\s++|[\w:.-]++(?:\s*+=\s*+(?:"(?:[^"<]|%s){0,10000}+"|'(?:[^'<]|%s){0,10000}+'|(?:[^\s"'<>]|%s)++))?|/)*+"""
                       % (_NOT_META, _NOT_META, _NOT_META))
_META_SHUT = re.compile(r"\s*+>")
# (a name is read from its first character only: a run of name characters with no "=" after it is passed over
# once, not once for each of its characters)
_ATTR = re.compile(r"""(?<![a-zA-Z_:\-.])([a-zA-Z_:\-.]++)\s*+=\s*+("([^"]*)"|'([^']*)'|([^\s"'>]++))""")
_TITLE_OPEN = re.compile(r"<title\b[^<>]*>", re.I)
_TITLE_CLOSE = re.compile(r"</title\s*>", re.I)


def _meta_attrs(inner: str) -> dict:
    return {a.group(1).lower(): html.unescape(a.group(3) or a.group(4) or a.group(5) or "") for a in _ATTR.finditer(inner)}


def iter_meta(text: str):
    """Every <meta> tag in text, in order, as its attributes (names in lower case, values unescaped)."""
    pos, gt = 0, -1
    while True:
        m = _META_AT.search(text, pos)
        if not m:
            return
        k = m.end()
        run = _META_RUN.match(text, k)
        shut = _META_SHUT.match(text, run.end())
        if shut:
            yield _meta_attrs(text[k:run.end()])
            pos = shut.end()
            continue
        if gt < k:
            gt = text.find(">", k)
            if gt < 0:
                return   # (no ">" left: no tag closes after this one)
        yield _meta_attrs(text[k:gt])
        pos = gt + 1


def meta_tags(text: str, limit: int = 20000) -> list[dict]:
    """iter_meta's tags, at most limit of them."""
    return list(itertools.islice(iter_meta(text), max(0, limit)))


def meta_values(tags) -> dict:
    """{name (lower case): [values]} of tags (their attributes, as iter_meta gives them) that have a name (or
    property) and a content."""
    out: dict = {}
    for attrs in tags:
        name = (attrs.get("name") or attrs.get("property") or "").strip().lower()
        if name and attrs.get("content", "").strip():
            out.setdefault(name, []).append(attrs["content"].strip())
    return out


def page_title(text: str) -> str | None:
    """The text of a page's first <title>, or None."""
    t = _TITLE_OPEN.search(text)
    if not t:
        return None
    end = _TITLE_CLOSE.search(text, t.end())
    if not end:
        return None
    return re.sub(r"\s+", " ", html.unescape(text[t.end():end.start()])).strip()


def page_meta(text: str) -> dict:
    """{name (lower case): [values]} from a page's <meta name|property=… content=…> tags, and "<title>"."""
    head = text[: MAX_PAGE]
    out = meta_values(meta_tags(head))
    title = page_title(head)
    if title is not None:
        out["<title>"] = [title]
    return out


def meta_ident(meta: dict) -> tuple[str, str] | None:
    """The identifier a page's tags name: a DOI, else an arXiv id, else a PMID."""
    for k in ("citation_doi", "dc.identifier", "prism.doi", "bepress_citation_doi", "dc.identifier.doi", "og:url", "citation_arxiv_id"):
        for v in meta.get(k, []):
            got = idmod.parse(v if not idmod.ascii_lower(v).startswith("doi:") else v[4:])
            if got and got[0] in ("doi", "arxiv", "pmid", "pmcid") and not (got[0] == "pmid" and k != "citation_pmid"):
                return got
    for v in meta.get("citation_pmid", []):
        if v.strip().isdigit():
            return ("pmid", v.strip())
    return None


def meta_csl(meta: dict, url: str) -> dict:
    """A reference from a page's own tags (citation_*, Dublin Core, Open Graph), or a web page."""
    one = lambda *ks: next((meta[k][0] for k in ks if meta.get(k)), "")   # noqa: E731
    title = one("citation_title", "dc.title", "og:title", "<title>")
    item: dict = {"type": "article-journal" if meta.get("citation_journal_title") else "webpage", "title": title, "URL": url}
    authors = meta.get("citation_author") or meta.get("dc.creator") or []
    if authors:
        item["author"] = [_person(a) for a in authors]
    for k, dst in (("citation_journal_title", "container-title"), ("citation_volume", "volume"), ("citation_issue", "issue"),
                   ("citation_publisher", "publisher"), ("dc.publisher", "publisher"), ("og:site_name", "container-title"),
                   ("citation_abstract", "abstract"), ("dc.description", "abstract")):
        if meta.get(k) and dst not in item:
            item[dst] = meta[k][0]
    sp, ep = one("citation_firstpage"), one("citation_lastpage")
    if sp:
        item["page"] = f"{sp}-{ep}" if ep and ep != sp else sp
    date = _date_parts(one("citation_publication_date", "citation_date", "citation_online_date", "dc.date", "article:published_time"))
    if date:
        item["issued"] = {"date-parts": [date]}
    if item["type"] == "webpage":
        item["accessed"] = {"date-parts": [_date_parts(fmt.now())]}
    return slim(item) | ({"accessed": item["accessed"]} if "accessed" in item else {})


def by_url(http: Http, url: str) -> dict:
    """A web address: the page is read (only it is asked for) for the paper it describes."""
    host = urllib.parse.urlparse(url).netloc.lower()
    ans = http.get(f"web:{host}", url, accept="text/html,application/xhtml+xml", max_bytes=MAX_PAGE)
    if ans.content_type and "html" not in ans.content_type:
        raise LookupFailed("That address isn't a web page archive can read.")   # i18n-ignore (LookupFailed stays English: archive matches its words)
    meta = page_meta(ans.text())
    found = meta_ident(meta)
    if found:
        try:
            return by_ident(http, found)
        except LookupFailed:
            pass
    csl = meta_csl(meta, ans.url or url)
    if not csl.get("title"):
        raise LookupFailed("That page doesn't say what it is.")   # i18n-ignore (LookupFailed stays English: archive matches its words)
    return csl


# Titles ---------------------------------------------------------------------------------------------------

def similarity(a: str, b: str) -> float:
    return difflib.SequenceMatcher(None, normal_title(a), normal_title(b)).ratio()


def search_title(http: Http, title: str, rows: int = 5, year: int | None = None, family: str = "") -> list[tuple[float, dict]]:
    """Crossref's records for a title, as (how alike the titles are 0-1, CSL), best first. Only the
    title (and, when known, the first author's family name) is sent."""
    title = _strip_tags(title)
    if len(normal_title(title)) < 8:
        return []
    q = {"query.bibliographic": title, "rows": rows}
    if family:
        q["query.author"] = family
    got = http.get("crossref", f"{CROSSREF}/works?{urllib.parse.urlencode(q)}").json()
    out = []
    for rec in (got.get("message") or {}).get("items") or []:
        csl = crossref_csl(rec)
        s = similarity(title, csl.get("title", ""))
        ry = fmt.year_of(csl)
        if year and ry and abs(year - ry) > 1:
            s -= 0.2
        out.append((round(s, 3), csl))
    out.sort(key=lambda x: -x[0])
    return out


SAME_TITLE = 0.97   # taken without asking (the same title, but for punctuation and spacing)
NEAR_TITLE = 0.85   # offered for the person to confirm


def by_ident(http: Http, ident: tuple[str, str]) -> dict:
    """The record an identifier names (a title: only when one record has the very same title)."""
    kind, value = ident
    if kind == "doi":
        return by_doi(http, value)
    if kind in ("pmid", "pmcid"):
        return by_pubmed(http, kind, value)
    if kind == "arxiv":
        return by_arxiv(http, value)
    if kind == "isbn":
        return by_isbn(http, value)
    if kind == "url":
        return by_url(http, value)
    if kind == "title":
        hits = search_title(http, value)
        if hits and hits[0][0] >= SAME_TITLE:
            return hits[0][1]
        raise LookupFailed("No paper has exactly that title.")   # i18n-ignore (LookupFailed stays English: archive matches its words)
    raise LookupFailed(f"archive can't look up {kind}")   # i18n-ignore (LookupFailed stays English: archive matches its words)
