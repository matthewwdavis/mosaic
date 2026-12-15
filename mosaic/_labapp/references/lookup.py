"""Looking a paper up by its identifier, as a CSL item a reference keeps.

    http = lookup.Http("archive/0.1 (reference manager)")      # who is asking: the app, nobody in particular
    csl = lookup.by_ident(http, ("pmid", "31452104"))
    hits = lookup.search_title(http, "Somatic mutations in long-lived trees")   # [(score, csl)], best first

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
import html
import json
import re
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET

from . import ids as idmod
from . import format as fmt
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

# What a reference keeps of a record (Crossref's carries its whole reference list, licences, links…)
KEEP = ("type", "title", "author", "editor", "issued", "container-title", "container-title-short", "volume", "issue", "page",
        "article-number", "DOI", "URL", "publisher", "publisher-place", "ISBN", "ISSN", "PMID", "PMCID", "edition", "genre",
        "number", "abstract", "subtitle", "language", "collection-title", "event-title", "number-of-pages")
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
        self.sent: list[str] = []          # what was asked, in order (tests read it)

    def _lock(self, service: str) -> threading.Lock:
        with self._guard:
            return self._locks.setdefault(service, threading.Lock())

    def refused(self, service: str) -> bool:
        until = self._refused.get(service)
        return bool(until and time.monotonic() < until)

    def get(self, service: str, url: str, accept: str = "application/json", timeout: float = 25.0,
            max_bytes: int | None = None, to_file: str | None = None) -> Answer:
        """GET an address of a service. 404: LookupFailed("Not found"); 401/403/429: Refused (and
        the service left alone for REFUSAL_PAUSE); other failures: LookupFailed. to_file: the body
        written there (a PDF), not kept in memory."""
        if self.refused(service):
            raise Refused(f"{service} asked to be left alone for a while")   # i18n-ignore (LookupFailed stays English: archive matches its words)
        with self._lock(service):
            gap = self.gaps.get(service.split(":")[0], DEFAULT_GAP)
            wait = self._last.get(service, 0) + gap - time.monotonic()
            if wait > 0 and self.standin is None:
                time.sleep(wait)
            try:
                self.sent.append(url)
                ans = self._standin(url) if self.standin is not None else self._fetch(url, accept, timeout, max_bytes, to_file)
            finally:
                self._last[service] = time.monotonic()
        if ans.status in (401, 403, 429):
            self._refused[service] = time.monotonic() + REFUSAL_PAUSE
            raise Refused(f"{service} said no ({ans.status})")   # i18n-ignore (LookupFailed stays English: archive matches its words)
        if ans.status == 404 or ans.status == 410:
            raise LookupFailed("Not found")   # i18n-ignore (LookupFailed stays English: archive matches its words)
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

    def _fetch(self, url: str, accept: str, timeout: float, max_bytes: int | None, to_file: str | None) -> Answer:
        req = urllib.request.Request(url, headers={"User-Agent": self.user_agent, "Accept": accept})
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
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
    for k in ("PMID", "volume", "issue", "page"):
        if k in out and not isinstance(out[k], str):
            out[k] = str(out[k])
    return {k: v for k, v in out.items() if v not in (None, "", [])}


def crossref_csl(msg: dict) -> dict:
    """A Crossref works record (its "message") as CSL."""
    item = dict(msg)
    if not item.get("issued", {}).get("date-parts") or item["issued"]["date-parts"] == [[None]]:
        for k in ("published-print", "published-online", "published", "posted", "created"):
            if (msg.get(k) or {}).get("date-parts") and msg[k]["date-parts"][0][0]:
                item["issued"] = {"date-parts": msg[k]["date-parts"]}
                break
    if item.get("issued", {}).get("date-parts") == [[None]]:
        item.pop("issued")
    if item.get("type") == "posted-content" and preprintrule.journal_doi(msg.get("DOI")):
        # (a journal's reviewed preprint, eLife's: Crossref types it posted-content, but it is the
        # journal's, reviewed there: a journal article in that journal, never a preprint)
        item["type"] = "journal-article"
        if not item.get("container-title"):
            inst = (msg.get("institution") or [{}])[0].get("name") or ""
            item["container-title"] = inst or re.sub(r"\s+(?:Sciences\s+)?Publications.*$", "", str(msg.get("publisher") or ""))
    if not item.get("container-title") and item.get("type") == "posted-content":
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
                  "DOI": f"10.48550/arxiv.{aid}".lower(), "publisher": "arXiv"}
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


def biorxiv_csl(rec: dict, server: str) -> dict:
    """A bioRxiv / medRxiv API record (details) as CSL."""
    item: dict = {"type": "article", "title": rec.get("title", ""), "container-title": "medRxiv" if server == "medrxiv" else "bioRxiv",
                  "DOI": rec.get("doi", ""), "publisher": "Cold Spring Harbor Laboratory",   # i18n-ignore (data)
                  "abstract": rec.get("abstract", "")}
    people = [_person(p.strip()) for p in str(rec.get("authors") or "").split(";") if p.strip()]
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
    ans = http.get("crossref", f"{CROSSREF}/works/{urllib.parse.quote(idmod.norm_doi(doi), safe='/:;()')}")
    msg = ans.json().get("message") if isinstance(ans.json(), dict) else None
    if not isinstance(msg, dict):
        raise LookupFailed("Crossref's answer wasn't a record")   # i18n-ignore (LookupFailed stays English: archive matches its words)
    return msg


def by_doi(http: Http, doi: str) -> dict:
    """A DOI's record: Crossref's, else DataCite's (data, software, Zenodo), else bioRxiv's."""
    doi = idmod.norm_doi(doi)
    try:
        return crossref_csl(crossref_work(http, doi))
    except Refused:
        pass
    except LookupFailed as exc:
        if str(exc) != "Not found":   # i18n-ignore (the word for a 404)
            raise
    try:
        ans = http.get("datacite", f"{DATACITE}/application/vnd.citationstyles.csl+json/{urllib.parse.quote(doi, safe='/:;()')}", accept=CSL_JSON)
        return slim(ans.json())
    except LookupFailed:
        pass
    if doi.startswith("10.1101/"):
        for server in ("biorxiv", "medrxiv"):
            try:
                got = http.get("biorxiv", f"{BIORXIV}/details/{server}/{doi}").json()
            except LookupFailed:
                continue
            recs = got.get("collection") or []
            if recs:
                return biorxiv_csl(recs[-1], server)
    raise LookupFailed("Neither Crossref nor DataCite knows that DOI.")   # i18n-ignore (LookupFailed stays English: archive matches its words)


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

_META = re.compile(r"<meta\b([^>]*)>", re.I)
_ATTR = re.compile(r"""([a-zA-Z_:\-.]+)\s*=\s*("([^"]*)"|'([^']*)'|([^\s"'>]+))""")


def page_meta(text: str) -> dict:
    """{name (lower case): [values]} from a page's <meta name|property=… content=…> tags, and "<title>"."""
    out: dict = {}
    head = text[: MAX_PAGE]
    for m in _META.finditer(head):
        attrs = {a.group(1).lower(): html.unescape(a.group(3) or a.group(4) or a.group(5) or "") for a in _ATTR.finditer(m.group(1))}
        name = (attrs.get("name") or attrs.get("property") or "").strip().lower()
        if name and attrs.get("content", "").strip():
            out.setdefault(name, []).append(attrs["content"].strip())
    t = re.search(r"<title[^>]*>(.*?)</title>", head, re.I | re.S)
    if t:
        out["<title>"] = [re.sub(r"\s+", " ", html.unescape(t.group(1))).strip()]
    return out


def meta_ident(meta: dict) -> tuple[str, str] | None:
    """The identifier a page's tags name: a DOI, else an arXiv id, else a PMID."""
    for k in ("citation_doi", "dc.identifier", "prism.doi", "bepress_citation_doi", "dc.identifier.doi", "og:url", "citation_arxiv_id"):
        for v in meta.get(k, []):
            got = idmod.parse(v if not v.lower().startswith("doi:") else v[4:])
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
