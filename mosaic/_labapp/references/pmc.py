"""PubMed Central's open-access PDFs, by NCBI's own route for programs: the PMC Article Datasets on
AWS (the world-readable pmc-oa-opendata bucket, read over plain HTTPS without an account), the way
NCBI asks programs to fetch PMC files. PMC's own PDF pages (pmc.ncbi.nlm.nih.gov/articles/PMC…/pdf/)
and Europe PMC's (?pdf=render, ptpmcrender.fcgi) answer programs with a browser check (a JavaScript /
Cloudflare page, not the PDF), and NCBI's old oa.fcgi service is gone (404): those are never asked.

A paper's PMCID comes from its identifiers, else from NCBI's ID converter (by DOI or PubMed id; with
the app's name as `tool` when one is given, and never a person's address unless the caller passes
one they chose to give). Each version of an article has a metadata file in the bucket
(metadata/PMC….N.json) saying whether it is in the open-access set, its licence, whether it is the
author's manuscript and where its PDF is. The final paper is preferred to an author manuscript;
version numbers aren't an order of preference (NCBI says so), so among equals the newest is taken.

    loc = pmc.pdf_location(http, {"doi": "10.1371/journal.pone.0000308"})
    # {"url": "https://pmc-oa-opendata.s3.amazonaws.com/PMC1817752.1/PMC1817752.1.pdf", "licence": "CC BY",
    #  "version": "published", "route": "pmc", "host": "repository", "pmcid": "PMC1817752"}   or None

`get` lets an app put its own cache or etiquette in front of the requests: a function
(service, url, accept) -> lookup.Answer; by default http.get. Services: "pmcidconv" (the ID
converter) and "pmcdata" (the bucket).
"""
from __future__ import annotations

import json
import re
import urllib.parse

from .lookup import LookupFailed

BUCKET = "https://pmc-oa-opendata.s3.amazonaws.com"
IDCONV = "https://pmc.ncbi.nlm.nih.gov/tools/idconv/api/v1/articles/"
SERVICE, IDCONV_SERVICE = "pmcdata", "pmcidconv"
PAGE = re.compile(r"(pmc\.ncbi\.nlm\.nih\.gov/articles/|ncbi\.nlm\.nih\.gov/pmc/articles/|europepmc\.org/(?:articles/|backend/ptpmcrender)"
                  r"|ncbi\.nlm\.nih\.gov/pmc/utils/oa/oa\.fcgi)", re.I)


def _getter(http, get):
    return get or (lambda service, url, accept: http.get(service, url, accept=accept))


def norm_pmcid(v) -> str:
    """"PMC123" from "PMC123", "pmc123" or "123"; "" when it isn't one."""
    m = re.match(r"^\s*(?:PMC)?(\d+)\s*$", str(v or ""), re.I)
    return f"PMC{m.group(1)}" if m else ""


def ids_of(csl: dict) -> dict:
    """{"doi", "pmid", "pmcid"} of a CSL item (empty strings where it has none)."""
    from . import ids as idmod
    csl = csl or {}
    return {"doi": idmod.norm_doi(csl.get("DOI")) or "", "pmid": str(csl.get("PMID") or "").strip(), "pmcid": norm_pmcid(csl.get("PMCID"))}


def pmcid_for(http, ids: dict, get=None, tool: str = "", email: str = "") -> str:
    """The paper's PMCID: from its identifiers, else NCBI's ID converter (DOI or PubMed id); "" if none."""
    got = norm_pmcid(ids.get("pmcid"))
    if got:
        return got
    key = ids.get("doi") or ids.get("pmid")
    if not key:
        return ""
    params = {"ids": key, "format": "json", **({"tool": tool} if tool else {}), **({"email": email} if email else {})}
    try:
        recs = _getter(http, get)(IDCONV_SERVICE, f"{IDCONV}?{urllib.parse.urlencode(params)}", "application/json").json().get("records") or []
    except (LookupFailed, ValueError, AttributeError):
        return ""
    for r in recs:
        if r.get("pmcid") and not r.get("errmsg"):
            return norm_pmcid(r["pmcid"])
    return ""


def versions(http, pmcid: str, get=None) -> list[str]:
    """The metadata files of the article's versions in the bucket (a listing; may be none)."""
    url = f"{BUCKET}/?{urllib.parse.urlencode({'list-type': '2', 'prefix': f'metadata/{pmcid}.', 'max-keys': '50'})}"
    text = _getter(http, get)(SERVICE, url, "application/xml").text()
    return [k for k in re.findall(r"<Key>([^<]+)</Key>", text) if re.fullmatch(rf"metadata/{pmcid}\.\d+\.json", k)]


def https(s3: str) -> str:
    """s3://pmc-oa-opendata/KEY?md5=… → the same object over HTTPS ("" when it isn't the bucket's)."""
    m = re.match(r"^s3://pmc-oa-opendata/([^?]+)", s3 or "")
    return f"{BUCKET}/{m.group(1)}" if m else ""


def pdf_location(http, ids: dict, get=None, tool: str = "", email: str = "") -> dict | None:
    """The paper's open-access PDF in PubMed Central's dataset, or None (not in PMC's open-access set,
    retracted, or no PMCID to be had). The bucket's listing failing raises LookupFailed (so a caller
    can say why); a version's metadata that can't be read is passed over."""
    pmcid = pmcid_for(http, ids, get, tool, email)
    if not pmcid:
        return None
    get = _getter(http, get)
    best = None
    for key in versions(http, pmcid, get):
        try:
            meta = json.loads(get(SERVICE, f"{BUCKET}/{key}", "*/*").text())
        except (LookupFailed, ValueError):
            continue
        url = https(meta.get("pdf_url"))
        if not url or not meta.get("is_pmc_openaccess") or meta.get("is_retracted"):
            continue
        manuscript = meta.get("is_manuscript") in (True, "yes", "true", 1)
        rank = (0 if manuscript else 1, int(meta.get("version") or 0))
        if best is None or rank > best[0]:
            best = (rank, {"url": url, "licence": meta.get("license_code") or "unknown", "version": "accepted" if manuscript else "published",
                           "route": "pmc", "host": "repository", "pmcid": pmcid})
    return best[1] if best else None


def is_pmc_page(url: str) -> bool:
    """A PMC or Europe PMC PDF page (or NCBI's retired oa.fcgi): these answer programs with a browser
    check or not at all, so they're left out and the dataset is asked instead."""
    return bool(PAGE.search(url or ""))
