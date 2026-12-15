"""Finding a paper's PDF where it is published open access, and only by routes lawful for anyone
(never a shadow library, a guessed address behind a paywall or a way round a login):

  arxiv       arXiv's own PDF of an arXiv paper
  biorxiv     bioRxiv's / medRxiv's own PDF of a preprint there
  pmc         PubMed Central's open-access PDF, from NCBI's dataset for programs (pmc.py: the
              world-readable pmc-oa-opendata bucket), the PMCID from the reference or NCBI's ID converter
  europepmc   Europe PMC's other open-access PDF links for a paper in its open-access set (and, for a
              paper in PMC's open-access set, the same dataset copy as the pmc route)
  unpaywall   the open-access copy Unpaywall lists (only with a contact address the person gave:
              Unpaywall asks for one; without it Unpaywall is skipped)
  publisher   the publisher's own PDF link, when Crossref records an open (Creative Commons)
              licence for the version of record
  doaj        the full text DOAJ lists for an article in an open-access journal

    got = openaccess.find(http, csl, dest_folder, contact="")
    # {"found": True, "path", "route", "source": "open-access:<route>", "licence", "version", "url", "tried": [...]}

PMC's and Europe PMC's own PDF pages (pmc.ncbi.nlm.nih.gov/articles/PMC…/pdf/, ?pdf=render,
ptpmcrender.fcgi) answer programs with a browser check (a JavaScript / Cloudflare page), so those
links are left out whichever route gives them; the pmc route fetches the same file from NCBI's
dataset. Addresses that plainly aren't PDFs (.bib, .ris, .xml…) are left out too. A download is
kept only if it is a whole PDF (verify_pdf: "%PDF-" at its start, "%%EOF" near its end), so neither
a web page nor a PDF cut short is ever taken.

Never: a shadow library, a guessed address of a paywalled PDF, getting round a login, bulk
fetching through a library's proxy. A route that answers with anything but a PDF (a login page, a
paywall) is given up on, never retried. One request at a time to each service (lookup.Http).
"""
from __future__ import annotations

import datetime as dt
import os
import re
import urllib.parse
import uuid

from . import ids as idmod
from . import lookup
from . import pmc
from .. import kept as _kept
from .lookup import Http, LookupFailed

UNPAYWALL = "https://api.unpaywall.org/v2"
DOAJ = "https://doaj.org/api/search/articles"
MAX_PDF = 200 << 20
TAIL = 4096       # the end of a download read for its %%EOF
ROUTES = ("arxiv", "biorxiv", "pmc", "europepmc", "unpaywall", "publisher", "doaj")
NOT_PDF = re.compile(r"\.(?:bib|ris|enw|xml|nbib|txt)(?:[?#]|$)", re.I)
OPEN_LICENCE = re.compile(r"creativecommons\.org/(?:licenses|publicdomain)/([a-z\-]+)/?(\d(?:\.\d)?)?", re.I)


class NotPdf(LookupFailed):
    """The address gave something other than a whole PDF (a web page, a login, a download cut short):
    not tried again."""


def licence_name(raw) -> str:
    """A licence as a reference records it: "cc-by-4.0", "cc-by-nc", "cc0", "publisher-specific-oa"…;
    "unknown" when nothing says."""
    s = str(raw or "").strip().lower()
    if not s:
        return "unknown"
    m = OPEN_LICENCE.search(s)
    if m:
        kind = m.group(1).lower()
        kind = "cc0" if kind in ("zero", "cc0") else "public-domain" if kind == "mark" else f"cc-{kind}"
        return f"{kind}-{m.group(2)}" if m.group(2) and kind.startswith("cc-") else kind
    s = s.replace("_", "-").replace(" ", "-")
    s = re.sub(r"^cc-?(by|0|zero)", lambda m: "cc-" + m.group(1) if m.group(1) == "by" else "cc0", s)
    return s if re.fullmatch(r"[a-z0-9.\-]{2,40}", s) else "unknown"


def _is_open_licence(lic: str) -> bool:
    return lic.startswith("cc-") or lic in ("cc0", "public-domain")


class Location:
    def __init__(self, route: str, url: str, licence: str = "unknown", service: str = "", note: str = "", version: str = ""):
        self.route, self.url, self.licence, self.note = route, url, licence_name(licence) if licence != "unknown" else "unknown", note
        self.service = service or f"pdf:{urllib.parse.urlparse(url).netloc.lower()}"
        self.version = version     # "published", "accepted" or "preprint" when the source says; else ""

    def as_dict(self) -> dict:
        return {"route": self.route, "url": self.url, "licence": self.licence}


# Each route's locations for a paper -----------------------------------------------------------------------

def _arxiv(http: Http, csl: dict) -> list[Location]:
    from .match import arxiv_id
    aid = arxiv_id(csl)
    if not aid:
        return []
    return [Location("arxiv", f"https://arxiv.org/pdf/{aid}", "unknown", service="arxiv")]


def _biorxiv(http: Http, csl: dict) -> list[Location]:
    doi = idmod.norm_doi(csl.get("DOI"))
    if not doi.startswith("10.1101/"):
        return []
    for server in ("biorxiv", "medrxiv"):
        try:
            got = http.get("biorxiv", f"{lookup.BIORXIV}/details/{server}/{doi}").json()
        except (LookupFailed, ValueError):
            continue
        recs = got.get("collection") or []
        if recs:
            rec = recs[-1]
            return [Location(server, f"https://www.{server}.org/content/{doi}v{rec.get('version') or 1}.full.pdf",
                             rec.get("license") or "unknown", service="biorxiv")]
    return []


def _app_name(http: Http) -> str:
    """The app's name from the User-Agent ("prose/0.2 (…)" -> "prose"), as NCBI's `tool`."""
    m = re.match(r"\s*([A-Za-z][A-Za-z0-9_.\-]{0,40})", getattr(http, "user_agent", "") or "")
    return m.group(1) if m else ""


def _pmc_location(loc: dict | None) -> list[Location]:
    if not loc:
        return []
    return [Location("pmc", loc["url"], loc.get("licence") or "unknown", service=pmc.SERVICE, note=loc.get("host") or "",
                     version=loc.get("version") or "")]


def _pmc(http: Http, csl: dict) -> list[Location]:
    try:
        return _pmc_location(pmc.pdf_location(http, pmc.ids_of(csl), tool=_app_name(http)))
    except LookupFailed:
        return []


def _europepmc(http: Http, csl: dict) -> list[Location]:
    doi, pmid, pmcid = idmod.norm_doi(csl.get("DOI")), str(csl.get("PMID") or "").strip(), str(csl.get("PMCID") or "").strip().upper()
    query = f"PMCID:{pmcid}" if pmcid else f'DOI:"{doi}"' if doi else f"EXT_ID:{pmid} AND SRC:MED" if pmid else ""
    if not query:
        return []
    rec = lookup.europepmc_record(http, query)
    if not rec or rec.get("isOpenAccess") != "Y":
        return []
    out = []
    for u in ((rec.get("fullTextUrlList") or {}).get("fullTextUrl") or []):
        if u.get("availabilityCode") == "OA" and u.get("documentStyle") == "pdf" and u.get("url") and not pmc.is_pmc_page(u["url"]):
            out.append(Location("europepmc", u["url"], rec.get("license") or "unknown"))
    if rec.get("pmcid"):
        # (Europe PMC's own PDF page wants a browser now: PMC's dataset has the same file)
        try:
            out += _pmc_location(pmc.pdf_location(http, {"pmcid": rec.get("pmcid")}, tool=_app_name(http)))
        except LookupFailed:
            pass
    return out


def _unpaywall(http: Http, csl: dict, contact: str) -> list[Location]:
    doi = idmod.norm_doi(csl.get("DOI"))
    if not doi or not contact or "@" not in contact:
        return []
    try:
        got = http.get("unpaywall", f"{UNPAYWALL}/{urllib.parse.quote(doi, safe='/:;()')}?{urllib.parse.urlencode({'email': contact})}").json()
    except (LookupFailed, ValueError):
        return []
    if not got.get("is_oa"):
        return []
    locs, seen = [], set()
    for loc in [got.get("best_oa_location") or {}] + list(got.get("oa_locations") or []):
        url = loc.get("url_for_pdf")
        if url and url not in seen and usable(url):   # (a PMC page doesn't use up one of the three)
            seen.add(url)
            locs.append(Location("unpaywall", url, loc.get("license") or "unknown", note=loc.get("host_type") or ""))
    return locs[:3]


def _publisher(http: Http, csl: dict, work: dict | None = None) -> list[Location]:
    doi = idmod.norm_doi(csl.get("DOI"))
    if not doi:
        return []
    if work is None:
        try:
            work = lookup.crossref_work(http, doi)
        except LookupFailed:
            return []
    today = dt.date.today()
    open_lic = None
    for lic in work.get("license") or []:
        name = licence_name(lic.get("URL"))
        if not _is_open_licence(name) or lic.get("content-version") not in ("vor", "unspecified", None):
            continue
        start = (lic.get("start") or {}).get("date-parts") or [[None]]
        try:
            begins = dt.date(*(list(start[0]) + [1, 1])[:3]) if start[0][0] else None
        except (TypeError, ValueError):
            begins = None
        if (begins is None or begins <= today) and not lic.get("delay-in-days"):
            open_lic = name
            break
    if not open_lic:
        return []
    links = [lk for lk in work.get("link") or [] if lk.get("content-type") == "application/pdf" and lk.get("URL")]
    links.sort(key=lambda lk: (lk.get("content-version") != "vor", lk.get("intended-application") == "similarity-checking"))
    return [Location("publisher", lk["URL"], open_lic) for lk in links[:2]]


def _doaj(http: Http, csl: dict) -> list[Location]:
    doi = idmod.norm_doi(csl.get("DOI"))
    if not doi:
        return []
    try:
        got = http.get("doaj", f"{DOAJ}/{urllib.parse.quote(f'doi:{chr(34)}{doi}{chr(34)}', safe='')}").json()
    except (LookupFailed, ValueError):
        return []
    out = []
    for res in (got.get("results") or [])[:1]:
        bib = res.get("bibjson") or {}
        lic = ""
        for x in (bib.get("journal") or {}).get("license") or bib.get("license") or []:
            lic = x.get("type") or x.get("url") or ""
            break
        for lk in bib.get("link") or []:
            if lk.get("type") == "fulltext" and str(lk.get("content_type") or "").lower() == "pdf" and lk.get("url"):
                out.append(Location("doaj", lk["url"], lic or "unknown"))
    return out


def usable(url: str) -> bool:
    """Whether a PDF link is worth asking: not a PMC / Europe PMC page (they want a browser now) and
    not plainly something else (a .bib, .ris, .xml…)."""
    return bool(url) and not pmc.is_pmc_page(url) and not NOT_PDF.search(urllib.parse.urlsplit(url).path)


def locations(http: Http, csl: dict, contact: str = "", routes=ROUTES):
    """Where the paper's open-access PDF may be, route by route (a generator: a route is asked only
    when the ones before it gave nothing that worked). Links that can't work (usable) are left out."""
    for loc in _locations(http, csl, contact, routes):
        if usable(loc.url):
            yield loc


def _locations(http: Http, csl: dict, contact: str, routes):
    for route in routes:
        if route == "arxiv":
            yield from _arxiv(http, csl)
        elif route == "biorxiv":
            yield from _biorxiv(http, csl)
        elif route == "pmc":
            yield from _pmc(http, csl)
        elif route == "europepmc":
            yield from _europepmc(http, csl)
        elif route == "unpaywall":
            yield from _unpaywall(http, csl, contact)
        elif route == "publisher":
            yield from _publisher(http, csl)
        elif route == "doaj":
            yield from _doaj(http, csl)


def verify_pdf(path: str, content_type: str = "") -> None:
    """NotPdf unless the file is a whole PDF: "%PDF-" at its start (after at most a byte-order mark
    and a little whitespace) and "%%EOF" in its last few kilobytes (a download cut short has none)."""
    try:
        size = os.path.getsize(path)
        with open(path, "rb") as fh:
            head = fh.read(1024)
            fh.seek(max(0, size - TAIL))
            tail = fh.read()
    except OSError as exc:
        raise NotPdf(f"the download couldn't be read: {exc}") from exc   # i18n-ignore (LookupFailed stays English: archive matches its words)
    if not re.match(rb"^(?:\xef\xbb\xbf)?\s{0,16}%PDF-\d", head):
        looks = head.lstrip()[:200].lower()
        page = looks.startswith((b"<!doctype html", b"<html", b"<?xml", b"<head", b"{")) or (content_type or "").startswith("text/html")
        raise NotPdf("gave a web page, not a PDF (it may want a login)" if page else "gave something that isn't a PDF")   # i18n-ignore (LookupFailed stays English: archive matches its words)
    if b"%%EOF" not in tail:
        raise NotPdf("gave a PDF that was cut short")   # i18n-ignore (LookupFailed stays English: archive matches its words)


def fetch(http: Http, loc: Location, folder: str) -> str:
    """The PDF at a location, saved in folder (a new file there) and checked (verify_pdf); NotPdf when
    it is anything else."""
    os.makedirs(folder, exist_ok=True)
    path = os.path.join(folder, f"oa-{uuid.uuid4().hex[:12]}.pdf")
    try:
        ans = http.get(loc.service, loc.url, accept="application/pdf", timeout=90, max_bytes=MAX_PDF, to_file=path)
        try:
            verify_pdf(path, ans.content_type)
        except NotPdf as exc:
            raise NotPdf(f"{urllib.parse.urlparse(ans.url or loc.url).netloc} {exc}") from exc   # i18n-ignore (LookupFailed stays English: archive matches its words)
        return path
    except Exception:
        try:
            _kept.remove(path)   # (Windows: a virus scanner reading the new download is waited for)
        except OSError:
            pass
        raise


def find(http: Http, csl: dict, folder: str, contact: str = "", routes=ROUTES) -> dict:
    """The paper's open-access PDF: the first location that gives a whole one. {"found", "path", "route",
    "source", "licence", "version", "url", "tried": [{"route", "url", "licence", "why"}]}. An address
    two routes give is asked once."""
    tried, seen = [], set()
    for loc in locations(http, csl, contact, routes):
        if loc.url in seen:
            continue
        seen.add(loc.url)
        try:
            path = fetch(http, loc, folder)
        except LookupFailed as exc:
            tried.append({**loc.as_dict(), "why": str(exc)})
            continue
        return {"found": True, "path": path, "route": loc.route, "source": f"open-access:{loc.route}", "licence": loc.licence,
                "version": loc.version, "url": loc.url, "tried": tried}
    return {"found": False, "path": None, "tried": tried}


# For papers that aren't open access: the person's own way in, in their browser ---------------------------------

def publisher_url(csl: dict) -> str | None:
    """Where the paper is published: its DOI's address, else its own address."""
    doi = idmod.norm_doi(csl.get("DOI"))
    if doi:
        return f"https://doi.org/{urllib.parse.quote(doi, safe='/:;()')}"
    url = str(csl.get("URL") or "").strip()
    return url if url.lower().startswith(("http://", "https://")) else None


def library_url(csl: dict, proxy: str) -> str | None:
    """The publisher's address through the person's library proxy ("https://login.proxy.lib.example.edu/login?url="
    with the address after it, or with {url} where it goes). One paper, opened by the person."""
    target = publisher_url(csl)
    proxy = str(proxy or "").strip()
    if not target or not proxy:
        return None
    if "{url}" in proxy:
        return proxy.replace("{url}", target)
    if "{url_encoded}" in proxy:
        return proxy.replace("{url_encoded}", urllib.parse.quote(target, safe=""))
    return proxy + target
