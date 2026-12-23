"""Details that came in wrong from another program, put right as a paper comes in (an import, a pasted
BibTeX entry, a file read): each change said, so the person can see what was done and why.

    csl, changes = tidy.tidy(csl)      # changes: [{"rule", "field", "before", "after"}], [] when nothing was wrong

The rules (each seen in a real library, as Zotero and Paperpile had the records):

  doubled-title         a title given twice ("Leaf traits: a survey: Leaf traits: a survey"), or a part
                        of three or more words after a colon given again ("A: B: A"): once. A title
                        whose end only repeats words of its start ("Whole genome sequencing: genome
                        sequencing") is left as it is
  etal-author           "Others", "et al." or "and others" kept as an author's name: written as the one
                        marker a list cut short has ({"literal": "others"}, last), which styles print
                        "et al.": never dropped (the list is still cut short: the audit says so)
  hostname-publisher    a web address as the publisher, written as one ("https://…", "www.…", a host
                        with a path, a lower-case host with a subdomain: "academic.example.org"): left
                        out. A name ending in a domain ("Lulu.com", "nature.com") may be a publisher's
                        own: left for the audit to ask about
  software-type         software typed as an article, a report or a document, on a strong sign only
                        (looks_like_software(strong=True): an R or Python package or "software" in its
                        note, a CRAN / Bioconductor / GitHub / PyPI… address, a CRAN or Bioconductor
                        DOI): typed "software". A version or Zenodo alone changes nothing (reports,
                        talks, papers and data have them too): the audit asks
  year-number           a year kept as text (["2014", 9], Zotero's CSL): kept as a number

A journal's name in the publisher field is no longer moved here ("Annual Reviews" is a publisher): the
audit's publisher-is-journal finding proposes it for a person to accept.

Nothing is looked up and nothing else is changed: a value that may be right is left alone.
"""
from __future__ import annotations

import copy
import re

from . import format as fmt
from . import preprintrule as rule

ET_AL = re.compile(rf"^\s*{fmt.ET_AL_PATTERN}\s*$", re.I)   # (the marker's spellings only: fmt.is_et_al)
HOSTNAME = re.compile(r"^(?:https?://)?(?:www\.)?(?:[a-z0-9](?:[a-z0-9\-]{0,61}[a-z0-9])?\.)+[a-z]{2,24}(?:/\S*)?$", re.I)
JOURNAL_WORDS = re.compile(r"\b(?:journal|bulletin|proceedings|annals|transactions|letters|review|reviews|acta|zeitschrift|"
                           r"revista|revue|archives|quarterly|magazine|j\.|bull\.|proc\.|ann\.|trans\.)", re.I)
SOFTWARE_HOSTS = re.compile(r"^https?://(?:www\.)?(?:cran\.r-project\.org|r-project\.org|bioconductor\.org|github\.com|gitlab\.com|"
                            r"bitbucket\.org|pypi\.org|anaconda\.org|sourceforge\.net|codeberg\.org|r-universe\.dev|"
                            r"[a-z0-9-]+\.r-universe\.dev|crates\.io|npmjs\.com|cpan\.org|metacpan\.org)(?:/|$)", re.I)
SOFTWARE_DOIS = re.compile(r"^10\.(?:32614/cran\.|18129/b9\.bioc\.|5281/zenodo\.)", re.I)
SOFTWARE_WORDS = re.compile(r"\b(?:R package|Python package|software|computer program|source code|package version|"
                            r"Bioconductor package)\b", re.I)
DATASET_WORDS = re.compile(r"\b(?:data ?set|data from|raw data|sequencing data|data for)\b", re.I)
OTHER_UPLOADS = re.compile(r"\b(?:poster|presentation|slides|talk|lecture|report|thesis|dissertation|preprint|abstract|"
                           r"manuscript|protocol|figure)s?\b", re.I)
SOFTWARE_TYPES = ("article", "report", "document", "manuscript", "webpage")
DATE_FIELDS = ("issued", "accessed", "available-date", "original-date", "submitted", "event-date")


ET_AL_MARKER = {"literal": "others"}   # (a list cut short: BibTeX's "and others", printed "et al.")


def is_etal(person) -> bool:
    """A name that is no one's: exactly "others", "and others", "et al." or "et al" kept as an author
    (fmt.is_et_al: any capitals, whole in one part or split as {"given": "et", "family": "al."} with
    the given part in lower case). A real name with these letters ("Other", "Al Other", "Ann Others") is a name (review N6,
    21 Dec 2026)."""
    return fmt.is_et_al(person)


def _norm(s) -> str:
    return re.sub(r"[^a-z0-9]+", " ", fmt.plain(s or "").lower()).strip()


def doubled_title(title) -> str:
    """A title given twice ("A: A", "A. A"), or a part of three or more words after a colon given
    again ("A: B: A"), once; else as it is (the same test as the audit's title-doubled)."""
    t = str(title or "")
    for m in re.finditer(r"\s*[:.]\s+", t):
        left, right = t[:m.start()].strip(), t[m.end():].strip()
        nl, nr = _norm(left), _norm(right)
        if len(nr) >= 12 and nl == nr:
            return left
    parts = re.split(r":\s+", t)
    seen = set()
    for i, x in enumerate(parts):
        k = _norm(x)
        if len(k.split()) >= 3 and k in seen:
            return ": ".join(parts[:i])
        seen.add(k)
    return t


def hostname(value) -> bool:
    """A web address or a site's name ("academic.oup.com", "https://www.nature.com/"), not a publisher."""
    s = str(value or "").strip()
    return bool(s) and " " not in s and bool(HOSTNAME.match(s))


def web_address(value) -> bool:
    """A publisher written as a web address beyond doubt: with its scheme, "www.", or a path
    ("https://academic.example.org/", "www.example.org", "example.org/journals"), or a site's host name
    in lower case with a subdomain ("academic.example.org"). A name ending in a domain ("Lulu.com",
    "nature.com") may be the publisher's own: left for the audit to ask."""
    s = str(value or "").strip()
    if not hostname(s):
        return False
    return bool(re.match(r"^(?:https?://|www\.)", s, re.I) or re.search(r"\.[a-z]{2,24}/\S", s, re.I)
                or (s == s.lower() and s.count(".") >= 2))


def journal_like(name) -> bool:
    """A name that reads as a journal's ("… Scientific Bulletin", "Journal of …", "Proc. …"), not a
    publisher's ("… Press", "… Publishing")."""
    s = fmt.plain(name or "")
    return bool(s) and bool(JOURNAL_WORDS.search(s)) and not re.search(r"\b(?:press|publish\w*|verlag|books?|editions?)\b", s, re.I)


def looks_like_data(csl: dict, words: str = "") -> bool:
    """A record that says it is data ("dataset", "data from …") rather than software or a paper."""
    text = " ".join(str((csl or {}).get(k) or "") for k in ("note", "genre", "medium")) + " " + (words or "")
    return bool(DATASET_WORDS.search(text)) and not SOFTWARE_WORDS.search(text)


STRONG_SOFTWARE_DOIS = re.compile(r"^10\.(?:32614/cran\.|18129/b9\.bioc\.)", re.I)


def looks_like_software(csl: dict, words: str = "", strong: bool = False) -> bool:
    """Signs the record is software (a program, a package, a code release), not a paper. Strong signs:
    an R or Python package or "software" in its note, genre or `words` (BibTeX's howpublished); a CRAN,
    Bioconductor, GitHub, GitLab, PyPI… address; a CRAN or Bioconductor DOI. Weak ones (strong=False
    only): a version; a Zenodo DOI or Zenodo as its publisher (Zenodo keeps papers, posters, talks,
    reports and data too; those that say so are left out). Never a preprint (preprintrule), a record
    in a journal, nor one that says it is data."""
    csl = csl or {}
    if rule.is_preprint(csl) or looks_like_data(csl, words):
        return False
    if fmt.plain(csl.get("container-title") or "") and str(csl.get("volume") or "").strip():
        return False   # (a journal's paper about software is a paper)
    text = " ".join(str(csl.get(k) or "") for k in ("note", "genre", "medium")) + " " + (words or "")
    if SOFTWARE_WORDS.search(text):
        return True
    if SOFTWARE_HOSTS.match(str(csl.get("URL") or "")):
        return True
    doi = fmt.norm_doi(csl.get("DOI"))
    if STRONG_SOFTWARE_DOIS.match(doi):
        return True
    if strong:
        return False
    if str(csl.get("version") or "").strip():
        return True
    zenodo_named = str(csl.get("publisher") or "").strip().lower() == "zenodo"   # (a publisher's name, not an identifier)
    zenodo = doi.startswith("10.5281/zenodo.") or zenodo_named
    if zenodo:   # (Zenodo keeps posters, slides and reports too: those say so)
        return not OTHER_UPLOADS.search(" ".join(str(csl.get(k) or "") for k in ("title", "genre", "note", "medium")) + " " + (words or ""))
    return False


def version_in(text) -> str:
    """A release's version named in a note ("R package version 1.1.4.1", "Version v1.7.0"), or ""."""
    m = re.search(r"\bversion\s*[:=]?\s*(v?\d+(?:[.\-][0-9A-Za-z]+)*)", str(text or ""), re.I)
    return m.group(1) if m else ""


def _year_numbers(date):
    if not isinstance(date, dict) or not isinstance(date.get("date-parts"), list):
        return date
    out = []
    for parts in date["date-parts"]:
        row = []
        for p in parts if isinstance(parts, list) else []:
            if isinstance(p, str) and p.strip().isdigit():
                row.append(int(p.strip()))
            elif isinstance(p, int) and not isinstance(p, bool):
                row.append(p)
            else:
                break
        out.append(row)
    return {**date, "date-parts": out} if out and all(out) else date


def tidy(csl: dict) -> tuple[dict, list[dict]]:
    """The record put right by the module's rules, and what was changed: (csl, [{"rule", "field",
    "before", "after"}]). The record given is not changed."""
    out = copy.deepcopy(csl or {})
    changes: list[dict] = []

    def said(rule_name, field, before, after):
        changes.append({"rule": rule_name, "field": field, "before": before, "after": after})

    title = out.get("title")
    if isinstance(title, str) and title:
        single = doubled_title(title)
        if single != title:
            out["title"] = single
            said("doubled-title", "title", title, single)
    for role in ("author", "editor"):
        people = out.get(role)
        if isinstance(people, list) and people:
            kept = [p for p in people if not is_etal(p)]
            if len(kept) != len(people) and kept:
                # (the list is cut short: said with the one marker styles print "et al.", last; never dropped)
                marked = kept + [dict(ET_AL_MARKER)]
                if marked != people:
                    out[role] = marked
                    said("etal-author", role, people, marked)
    pub = out.get("publisher")
    if isinstance(pub, str) and web_address(pub):
        out.pop("publisher")
        said("hostname-publisher", "publisher", pub, None)
    kind = out.get("type") or "article-journal"
    if kind in SOFTWARE_TYPES and looks_like_software(out, strong=True):
        out["type"] = "software"
        said("software-type", "type", kind, "software")
    for k in DATE_FIELDS:
        if k in out:
            fixed = _year_numbers(out[k])
            if fixed != out[k]:
                said("year-number", k, out[k], fixed)
                out[k] = fixed
    return out, changes
