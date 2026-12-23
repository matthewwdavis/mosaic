"""What a typed or pasted identifier is: a DOI, PubMed id (PMID), PubMed Central id (PMCID), arXiv
id, ISBN, a web address or a title. Several pasted at once (one a line, or separated by spaces,
commas or semicolons) are each found. Also the DOI or arXiv id printed on a PDF's first pages.

    parse("https://doi.org/10.1038/S41586-020-2649-2")   -> ("doi", "10.1038/s41586-020-2649-2")
    parse("PMID: 31452104")                               -> ("pmid", "31452104")
    parse_many("10.1/a\\nPMC123\\n2101.00001")            -> [("doi", "10.1/a"), ("pmcid", "PMC123"), ("arxiv", "2101.00001")]
    in_text(first_page_text)                              -> {"doi": "...", "arxiv": "..."}

Web addresses that name an identifier (doi.org, PubMed, PubMed Central, Europe PMC, arXiv,
bioRxiv / medRxiv) are read as that identifier; any other address stays ("url", address).
Nothing here touches the network.
"""
from __future__ import annotations

import re
import string
import urllib.parse

DOI_RE = re.compile(r"10\.\d{4,9}/[^\s\"<>{}]+", re.I)
# (an arXiv id's letters and digits in ASCII, (?a:…), whatever the flags around it: re.I alone matches
# the Kelvin sign for "k" and \d a Devanagari digit; review of 22 Dec 2026)
ARXIV_NEW = r"(?a:\d{4}\.\d{4,5})"
ARXIV_OLD = r"(?a:[a-z][a-z\-]+(?:\.[A-Z]{2})?/\d{7})"
ARXIV_RE = re.compile(rf"(?:arxiv[:\s]\s*|arxiv\.org/(?:abs|pdf)/)({ARXIV_NEW}|{ARXIV_OLD})(v\d+)?", re.I)
TRAIL = ".,;:)]}>'\""
# (a closing bracket a DOI opened is its own: "10.1002/abc(2019)", "10.5555/a<b>")
_PAIRS = {")": "(", "]": "[", "}": "{", ">": "<"}
# The words a pasted identifier may carry before it
LEADS = re.compile(r"^(?:doi|pmid|pmcid|pmc\s*id|arxiv|isbn(?:-1[03])?)\s*[:=]?\s*", re.I)


_DOI_ADDRESS = re.compile(r"^https?://(?:dx\.)?doi\.org/", re.I | re.A)


def _strip_doi(doi, decode: str = "all") -> str:
    """A DOI on its own, as written: doi.org or "doi:" taken off, trailing punctuation off. decode:
    "all" reads %-codes anywhere; "address" only in a doi.org address's path, once (request_doi)."""
    d = str(doi or "").strip()
    if decode == "all" or _DOI_ADDRESS.match(d):
        d = urllib.parse.unquote(d)
    d = re.sub(r"^(?:https?://(?:dx\.)?doi\.org/|doi:\s*)", "", d, flags=re.I).strip()
    while d and d[-1] in TRAIL and not (d[-1] in _PAIRS and d.count(_PAIRS[d[-1]]) >= d.count(d[-1])):
        d = d[:-1]
    return d.strip()


_DOI_PREFIX = re.compile(r"^(?:https?://(?:dx\.)?doi\.org/|doi:\s*)", re.I | re.A)


def tidy_only(held, proposed) -> bool:
    """Whether a proposed DOI is the held one with only a known prefix ("https://doi.org/",
    "doi:", "DOI: "), the spaces around it, or one trailing full stop or comma taken off: the same DOI,
    the only change to a DOI that may start ticked. Anything else (a trailing ">", ")" or ";", a
    %-code read, a character taken out) may be another DOI: offered, never ticked (review of 22 Dec
    2026)."""
    s = _DOI_PREFIX.sub("", str(held or "").strip(), count=1).strip()
    if s.endswith((".", ",")):
        s = s[:-1].rstrip()
    return bool(s) and isinstance(proposed, str) and s == proposed


_ASCII_LOWER = str.maketrans(string.ascii_uppercase, string.ascii_lowercase)


def ascii_lower(text) -> str:
    """The text with its ASCII capitals A-Z in lower case and nothing else changed: a DOI's letters are
    one in any case, but a character outside ASCII is never folded into a plain one (the Kelvin sign
    "K" is not "k"; review S3, 21 Dec 2026)."""
    return str(text or "").translate(_ASCII_LOWER)


def norm_doi(doi) -> str:
    """A DOI as compared: lower case (ASCII letters only: ascii_lower), doi.org or "doi:" taken off,
    trailing punctuation off."""
    return ascii_lower(_strip_doi(doi))


def request_doi(doi) -> str:
    """The DOI a registry is asked for: as compared (norm_doi), but a %-code is read only in a doi.org
    address's path, and once; in a DOI written on its own or after "doi:" it is part of the DOI
    ("10.5555/abc%2Fdef" is asked for as it is, never as 10.5555/abc/def: review n2 of 22 Dec 2026)."""
    return ascii_lower(_strip_doi(doi, decode="address"))


def bare_doi(doi) -> str:
    """The DOI as a reference prints it and a formatter is given it: on its own ("https://doi.org/",
    "doi:", "DOI: ", spaces and trailing punctuation off), its capitals kept (a DOI's letters are one
    in any case): the same form the audit proposes for a DOI held otherwise (review T7, 21 Dec 2026)."""
    return _strip_doi(doi)


def _clean_doi(d: str) -> str:
    """A DOI found in text or an address: trailing punctuation off, and a bioRxiv / medRxiv
    address's version and page ("v2", ".full.pdf", "+html") taken off."""
    d = norm_doi(d)
    d = re.sub(r"(\.full(?:\.pdf|-text)?|\.abstract|\.pdf|\+html|/full|/abstract|/pdf)$", "", d)
    if d.startswith("10.1101/"):
        d = re.sub(r"v\d+$", "", d)
    # (a DOI in a sentence: an unbalanced closing bracket isn't part of it)
    while d.endswith(")") and d.count("(") < d.count(")"):
        d = d[:-1]
    return d.rstrip(TRAIL)


def isbn_ok(isbn: str) -> bool:
    s = re.sub(r"[\s\-]", "", str(isbn or "")).upper()
    if re.fullmatch(r"\d{9}[\dX]", s):
        total = sum((10 - i) * (10 if c == "X" else int(c)) for i, c in enumerate(s))
        return total % 11 == 0
    if re.fullmatch(r"97[89]\d{10}", s):
        total = sum((1 if i % 2 == 0 else 3) * int(c) for i, c in enumerate(s))
        return total % 10 == 0
    return False


def _from_url(u: str) -> tuple[str, str] | None:
    """The identifier a web address names, or ("url", address)."""
    low = u.lower()
    m = re.search(r"(?:pmc\.ncbi\.nlm\.nih\.gov/articles/|ncbi\.nlm\.nih\.gov/pmc/articles/|europepmc\.org/(?:article|abstract)/pmc/)(pmc\d+)", low)
    if m:
        return "pmcid", m.group(1).upper()
    m = re.search(r"(?:pubmed\.ncbi\.nlm\.nih\.gov/|ncbi\.nlm\.nih\.gov/pubmed/|europepmc\.org/(?:article|abstract)/med/)(\d{1,9})\b", low)
    if m:
        return "pmid", m.group(1)
    m = ARXIV_RE.search(u)
    if m:
        return "arxiv", ascii_lower(m.group(1)) if re.fullmatch(ARXIV_NEW, m.group(1)) else m.group(1)
    m = DOI_RE.search(urllib.parse.unquote(u))
    if m:
        doi = _clean_doi(m.group(0))
        a = re.fullmatch(r"10\.48550/arxiv\.(.+)", doi)
        return ("arxiv", a.group(1)) if a else ("doi", doi)
    return "url", u


def parse(text: str) -> tuple[str, str] | None:
    """One identifier: ("doi" | "pmid" | "pmcid" | "arxiv" | "isbn" | "url" | "title", value), or
    None when there's nothing to look up."""
    t = re.sub(r"\s+", " ", str(text or "")).strip().strip("<>")
    if not t:
        return None
    if re.match(r"^(?:https?://|www\.)", t, re.I):
        return _from_url(t if t.lower().startswith("http") else "https://" + t)
    lead = LEADS.match(t)
    word = lead.group(0).strip(" :=").lower().replace(" ", "") if lead else ""
    body = t[lead.end():] if lead else t
    m = DOI_RE.match(norm_doi(body)) or (DOI_RE.search(t) if not word else None)
    if m:
        doi = _clean_doi(m.group(0))
        a = re.fullmatch(r"10\.48550/arxiv\.(.+)", doi)
        return ("arxiv", a.group(1)) if a else ("doi", doi)
    m = re.fullmatch(r"(?:PMC)?(\d{1,9})", body, re.I) if word in ("pmcid", "pmcid") else None
    if m or re.fullmatch(r"PMC\d+", body, re.I):
        return "pmcid", "PMC" + re.sub(r"\D", "", body)
    m = re.fullmatch(rf"({ARXIV_NEW}|{ARXIV_OLD})(v\d+)?", body, re.I)
    if m and (word == "arxiv" or re.fullmatch(ARXIV_NEW + r"(v\d+)?", body)):
        return "arxiv", m.group(1)
    if ARXIV_RE.search(t):
        return "arxiv", ARXIV_RE.search(t).group(1)
    digits = re.sub(r"[\s\-]", "", body)
    if (word.startswith("isbn") or re.fullmatch(r"[\d\-\s]{10,17}X?", body, re.I)) and isbn_ok(digits):
        return "isbn", digits.upper()
    if re.fullmatch(r"\d{1,9}", body) and word in ("", "pmid"):
        return "pmid", body
    if word == "isbn" or word.startswith("isbn-"):
        return None   # (an ISBN that doesn't add up)
    words = re.findall(r"\w+", t)
    if len(t) >= 12 and len(words) >= 2:
        return "title", t
    return None


def _token_ok(tok: str) -> bool:
    got = parse(tok)
    return got is not None and got[0] != "title"


def parse_many(text: str) -> list[tuple[str, str]]:
    """Every identifier in what was pasted (each once, in order): one a line; or, when every word on
    a line is an identifier, each of them; a line that is none of these is a title."""
    out: list[tuple[str, str]] = []
    for line in re.split(r"[\r\n]+", str(text or "")):
        line = line.strip().strip("•-*·").strip()
        if not line:
            continue
        # ("PMID: 123", "arXiv: 2101.00001", "ISBN 978-…" as one word each)
        joined = re.sub(r"\b(doi|pmid|pmcid|arxiv|isbn(?:-1[03])?)\s*[:=]?\s+", lambda m: m.group(1) + ":", line, flags=re.I)
        toks = [x for x in re.split(r"[\s,;]+", joined) if x.strip(TRAIL)]
        if len(toks) > 1 and all(_token_ok(x.rstrip(",;")) for x in toks):
            found = [parse(x.rstrip(",;")) for x in toks]
        else:
            found = [parse(line)]
        for f in found:
            if f is not None and f not in out:
                out.append(f)
    return out


def in_text(text: str) -> dict:
    """The paper's own DOI or arXiv id in text from its first pages (a PDF): {"doi", "arxiv"}, each
    only when found. A DOI written "doi:", "DOI", or as a doi.org address comes before one
    mentioned in passing; an arXiv id from arXiv's stamp ("arXiv:2101.00001v2 [cs.LG]")."""
    t = str(text or "")
    out: dict = {}
    m = re.search(r"(?:\bdoi\s*[:.]?\s*|doi\.org/)(10\.\d{4,9}/[^\s\"<>{}]+)", t, re.I)
    m = m or DOI_RE.search(t)
    if m:
        doi = _clean_doi(m.group(1) if m.lastindex else m.group(0))
        a = re.fullmatch(r"10\.48550/arxiv\.(.+)", doi)
        if a:
            out["arxiv"] = a.group(1)
        elif len(doi) > 8:
            out["doi"] = doi
    a = ARXIV_RE.search(t)
    if a and "arxiv" not in out:
        out["arxiv"] = a.group(1)
    return out
