"""A second, independent index for the citation audit (audit rules 8, 22 Dec 2026; independence, rules 9,
23 Dec 2026).

A measured comparison of a real library found the registry (Crossref) itself wrong or incomplete for
some references (an author missing, a first page only), and those were marked verified because they
matched the registry. So nothing is marked from the indexes alone unless the registry and a second
index agree with the record and with each other (verify reads what this module returns).

The second index must be INDEPENDENT of the registry: its own curated record, never a copy of what the
publisher deposited with the registry. An independent review (23 Dec 2026) found two such copies counted
as a second index: Europe PMC's AGRICOLA records (source AGR), which repeat the publisher's Crossref
deposit (a garbled author name read as confirmed by both), and a preprint server's own API, which holds
the same deposit as the registry's record of its DOI (two authors' names swapped in both). So:

  independent   Europe PMC's PubMed (MED) and PubMed Central (PMC) records, and PubMed's own
                (INDEPENDENT_SOURCES), once NLM has reviewed the citation: "found"
  not           every other Europe PMC source (AGRICOLA, Chinese Biological Abstracts, preprints...),
                a preprint server's own API, and, of PubMed's and PMC's own records, a preprint's (NIH's
                preprint pilot puts the server's deposit there: final re-check M-B, 23 Dec 2026) and a
                citation still as the publisher supplied it (PubMed's Status "Publisher" or
                "In-Data-Review", or a Europe PMC record with no completion date: not shown reviewed):
                "not-independent" (its record kept for showing and for what it disagrees on, never a
                confirmation)

The second index, by DOI:
  a journal article     Europe PMC (MED/PMC), else PubMed (also when Europe PMC's record doesn't show
                        NLM's review: PubMed's own record says its status), else Europe PMC by the title
  a preprint            Europe PMC (MED/PMC) and PubMed by the DOI (a preprint indexed in its own right);
                        bioRxiv / medRxiv's own API is asked too, for the preprint's own details (its
                        versions, its server, its published version): kept as answer["server"], shown,
                        never counted as a second index. No title search (it finds the published paper)
  a DataCite DOI        none: DataCite's records (data, software) are checked by a person

Sent: the DOI, and the work's title (Europe PMC's search by the DOI also asks for a notice with the
work's title: an erratum, a correction or a retraction an index doesn't link to the work, as a real
library's Author Correction was linked to another paper by both indexes; and a search by the title alone
when the DOI finds nothing). No email, name, tool or other contact parameter. Requests go through
lookup.Http (one at a time per service, its gap kept, refusals honoured, the app's User-Agent); a
failure is never raised: the answer says "unreachable", and verify then marks nothing from the indexes
alone.

fetch() returns {"status", "source", "index", "record", "fetched", "asked"} (and "server" for a preprint):
  status   "found" (record holds an independent index's record), "not-independent" (the only record is
           a copy of the registry's deposit: index names it), "not-indexed" (asked, and no index has
           it), "unreachable" (an index couldn't be asked: nothing was learned), "none" (no second
           index for this DOI: DataCite's), "off" (the person switched the second index off)
  source   "europepmc" | "pubmed" | "biorxiv" | "medrxiv" | ""
  index    the record's own source: "MED", "PMC" (independent), "AGR", "CBA", "PPR"..., "server" (a
           preprint server's own API), or ""
  record   {"doi", "title", "authors" [{"family", "given", "initials"} | {"literal"}],
            "authors_complete", "journal", "journal_abbr" [..], "issn" [..], "year" (print),
            "year_online", "volume", "issue", "page" (as the index gives it), "article_number",
            "pub_types" [..], "corrections" [{"type", "reference"}], "versions" [{"version", "date",
            "title", "authors"}] (a preprint's), "server", "by" ("doi" | "title"), "id_source",
            "nlm_status" (PubMed's MedlineCitation Status, "Completed" for a Europe PMC MED record with a
            completion date, "" for one without, the source for any other: rules 10)}
           a notice found by the work's title (not linked to it) is one of "corrections" too, its type
           "<the index's type> (found by its title)"
  server   (a preprint's) the server's own answer {"status", "source", "record"}: its details, shown
  notices  (only when there is no record: "not-indexed", "unreachable") the notices with the work's title
           Europe PMC's search found ({"type", "reference", "id", "title"}, as a record's "corrections"):
           a retraction or correction is never dropped because the work itself wasn't found
"""
from __future__ import annotations

import datetime as _dt
import html
import re
import unicodedata
import urllib.parse
import xml.etree.ElementTree as ET

from . import ids as idmod
from . import lookup
from . import preprintrule as rule

EUTILS = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils"
STATUSES = ("found", "not-independent", "not-indexed", "unreachable", "none", "off", "not-asked")
# The sources whose record is an index's own curated one, independent of the registry's deposit:
# MEDLINE / PubMed (MED) and PubMed Central (PMC). Europe PMC's other sources (AGRICOLA "AGR",
# Chinese Biological Abstracts "CBA", its preprints "PPR", patents, theses...) copy or aggregate what
# was deposited elsewhere: never a second index (review M1, 23 Dec 2026)
INDEPENDENT_SOURCES = ("MED", "PMC")
# A preprint server's own API: the same deposit as the registry's record of the DOI (review M2)
SERVER_SOURCES = ("biorxiv", "medrxiv")
# How a record's own source is named in the words a person reads (proper names: never translated)
SOURCE_NAMES = {"MED": "PubMed", "PMC": "PubMed Central", "AGR": "AGRICOLA", "CBA": "Chinese Biological Abstracts",   # i18n-ignore (sources' names)
                "PPR": "preprints", "ETH": "EThOS", "HIR": "NHS Evidence", "PAT": "patents", "CTX": "CiteXplore"}   # i18n-ignore (sources' names)
# The kinds of a later notice an index lists about a work (Europe PMC's commentCorrectionList type,
# PubMed's CommentsCorrections RefType, as NLM documents them, and the corrigendum and addendum some
# journals name theirs): each one may change what the reference prints or whether it may be cited. Read
# case- and space-blind (notice_type: PubMed writes "CorrectedandRepublishedIn", Europe PMC "Corrected and
# republished in"), stored by the spaced form here (one retraction is one kind, "Retraction in", whichever
# index listed it: P2 fix check, finding 1)
NOTICE_TYPES = {"erratumin": "Erratum in", "correctedandrepublishedin": "Corrected and republished in",   # i18n-ignore (the indexes' own type names, shown as they give them)
                "retractionin": "Retraction in", "partialretractionin": "Partial retraction in",   # i18n-ignore (the indexes' own type names, shown as they give them)
                "expressionofconcernin": "Expression of concern in", "updatein": "Update in",   # i18n-ignore (the indexes' own type names, shown as they give them)
                "republishedin": "Republished in", "retractedandrepublishedin": "Retracted and republished in",   # i18n-ignore (the indexes' own type names, shown as they give them)
                "reprintin": "Reprint in", "corrigendumin": "Corrigendum in", "addendumin": "Addendum in"}   # i18n-ignore (the indexes' own type names, shown as they give them)
# The other types the indexes document: a link to another item (a comment, a citation, data, a summary,
# the paper's preprint or the published paper of a preprint: Europe PMC's "Preprint in" / "Preprint of"),
# or this record's own role as the notice, comment or republication of another item (its publication
# types say so: OTHER_WORK_PUB_TYPES): never a notice about this work
NOT_NOTICE_TYPES = ("commenton", "commentin", "cites", "erratumfor", "retractionof", "partialretractionof",
                    "expressionofconcernfor", "correctedandrepublishedfrom", "retractedandrepublishedfrom",
                    "republishedfrom", "reprintof", "updateof", "summaryforpatientsin", "originalreportin",
                    "associateddataset", "associatedpublication", "preprintin", "preprintof",
                    "corrigendumfor", "addendumfor")
# A type neither list knows with a word that begins like a correction, retraction, concern or
# republication: a notice (it holds the paper; a person sets it aside), never dropped, unless it points
# the other way: its last word "of", "for", "from" or "on" (about another item). Read at the start of a
# word ("preprint" holds no "reprint": round 3 check, B1); a type with no direction word, or another one
# ("Retraction", "Correction to"), holds, since the app can't tell which way it points (round 4 check).
# A type written as one run-together word in one case ("publishederratumin") is read for a stem anywhere
# in it, "preprint" taken out first.
NOTICE_STEMS = ("retract", "correct", "errat", "corrigend", "addend", "concern", "republish", "reprint",
                "withdraw", "updat", "notice")
OTHER_DIRECTION = ("of", "for", "from", "on")
CORRECTION_TYPES = tuple(v.lower() for v in NOTICE_TYPES.values())   # (the known kinds, spaced and lower case)


def notice_key(kind) -> str:
    """A notice type with case, spaces and anything but letters taken out ("RetractionIn", "Retraction in"
    and "retraction IN" are one: "retractionin")."""
    return re.sub(r"[^a-z]", "", str(kind or "").lower())


def _type_words(kind) -> tuple:
    """A type's words as written: PubMed's run together ("WithdrawalIn", "...andRepublished..."), Europe
    PMC's spaced; and whether it was one run-together word. Such a word's trailing "in", "of", "for" or
    "from" is split off as its direction ("withdrawalin", "withdrawalof"); never "on", which ends
    "Retraction" and "Correction" (such a word holds: the safe side)."""
    raw = re.sub(r"(?<=[a-z])and(?=[A-Z])", " and ", str(kind or "").strip())
    words = [w.lower() for w in re.split(r"[^A-Za-z]+", re.sub(r"(?<=[a-z])(?=[A-Z])", " ", raw)) if w]
    one = len(words) == 1
    if one:
        for end in ("from", "for", "of", "in"):
            if len(words[0]) > len(end) + 2 and words[0].endswith(end):
                words = [words[0][:-len(end)], end]
                break
    return words, one


def notice_type(kind) -> str:
    """The spaced form of a notice type an index lists about a work (NOTICE_TYPES; an unknown one with a
    word beginning like a notice, NOTICE_STEMS, that doesn't point the other way, spaced as written:
    "WithdrawalIn" is "Withdrawal in"), or "" for a type that is no notice about the work (NOT_NOTICE_TYPES,
    a type ending in OTHER_DIRECTION, or nothing like a notice)."""
    key = notice_key(kind)
    if not key or key in NOT_NOTICE_TYPES:
        return ""
    if key in NOTICE_TYPES:
        return NOTICE_TYPES[key]
    words, one = _type_words(kind)
    if not words or words[-1] in OTHER_DIRECTION:   # (its direction: its last word)
        return ""
    if one:   # (one run-together word: a stem anywhere in it, never the "reprint" of "preprint")
        body = words[0].replace("preprint", "")
        if not any(stem in body for stem in NOTICE_STEMS):
            return ""
    elif not any(w.startswith(stem) for w in words for stem in NOTICE_STEMS):
        return ""
    return " ".join(words)[:1].upper() + " ".join(words)[1:]


# Publication types that say the index's record is a notice or comment about another item
NOTICE_PUB_TYPES = ("published erratum", "retraction of publication", "retracted publication", "comment",
                    "expression of concern", "correction")
# Of those, the types that say the index's record of the DOI is another item than the work: a notice or
# a comment about another one. "Retracted Publication" is the work itself, retracted: a warning on it
# (verify's index-correction), never another work (review S4, 23 Dec 2026)
OTHER_WORK_PUB_TYPES = tuple(t for t in NOTICE_PUB_TYPES if t != "retracted publication")
# A PubMed citation NLM has reviewed (PubMed's MedlineCitation Status: MEDLINE, in process of MeSH
# indexing, PubMed-not-MEDLINE, old MEDLINE), and a Europe PMC MED record with a completion date
# ("Completed"). Anything else ("Publisher": as the publisher supplied it; "In-Data-Review"; a Europe PMC
# MED record with no completion date, which may be either) is the publisher's deposit again: not
# independent (final re-check, 23 Dec 2026)
REVIEWED_STATUSES = ("MEDLINE", "PubMed-not-MEDLINE", "In-Process", "OLDMEDLINE", "Completed")   # i18n-ignore (PubMed's own status codes)


def _now_iso() -> str:
    return _dt.datetime.now(_dt.timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _answer(status: str, source: str = "", record: dict | None = None, asked: str = "", index: str = "") -> dict:
    return {"status": status, "source": source, "index": index, "record": record, "fetched": _now_iso(), "asked": asked}


def record_index(answer: dict | None) -> str:
    """The source of an answer's record: "MED", "PMC", "AGR"..., "server" (a preprint server's own
    API), or "" (unknown: an answer kept before the source was recorded, or no record)."""
    got = answer if isinstance(answer, dict) else {}
    if got.get("source") in SERVER_SOURCES:
        return "server"
    if got.get("index"):
        return str(got["index"])
    rec = got.get("record") if isinstance(got.get("record"), dict) else {}
    if got.get("source") == "pubmed":
        return str(rec.get("id_source") or "MED")
    return str(rec.get("id_source") or "")


def copy_of_deposit(record: dict | None, index: str) -> str:
    """Why a PubMed or PubMed Central record (INDEPENDENT_SOURCES) is still a copy of a deposit, or "":
    "preprint" (a preprint's record: NIH's preprint pilot puts the server's deposit into PubMed and PMC,
    final re-check M-B), "publisher" (a citation not shown reviewed by NLM: REVIEWED_STATUSES), or
    "unknown" (a record kept from before its status was recorded: asked again)."""
    rec = record if isinstance(record, dict) else {}
    if "preprint" in {str(t).strip().casefold() for t in rec.get("pub_types") or []}:
        return "preprint"
    if "nlm_status" not in rec:
        return "unknown"
    if index == "PMC":
        return ""
    return "" if str(rec.get("nlm_status") or "") in REVIEWED_STATUSES else "publisher"


def independent(answer: dict | None) -> bool:
    """Whether an answer is a second index independent of the registry: found, from Europe PMC's or
    PubMed's own curated record (INDEPENDENT_SOURCES), NLM's reviewed citation and not a preprint's
    (copy_of_deposit). An answer kept from before the source was recorded, a preprint server's API, or
    any other source: not independent (review M1, M2; final re-check M-B)."""
    got = answer if isinstance(answer, dict) else {}
    rec = got.get("record")
    return got.get("status") == "found" and got.get("source") in ("europepmc", "pubmed") \
        and isinstance(rec, dict) and record_index(got) in INDEPENDENT_SOURCES and not copy_of_deposit(rec, record_index(got))


def status_of(answer: dict | None) -> str:
    """The answer's status as the audit reads it: "found" only for an independent index (independent);
    a record from any other source, kept from before this rule too, is "not-independent"."""
    got = answer if isinstance(answer, dict) else None
    if got is None:
        return "not-asked"
    st = str(got.get("status") or "not-asked")
    if st == "found" and not independent(got):
        rec = got.get("record")
        if got.get("source") in ("europepmc", "pubmed") and record_index(got) in INDEPENDENT_SOURCES \
                and copy_of_deposit(rec, record_index(got)) == "unknown":
            return "not-asked"   # (kept before rules 10 recorded the citation's status: the index is asked again)
        return "not-independent"
    return st


def name_of(answer: dict | None) -> str:
    """The index as a person reads it: "Europe PMC (PubMed)", "PubMed (MEDLINE)" (PubMed's own record,
    MEDLINE-indexed), "PubMed", "Europe PMC (AGRICOLA)", "bioRxiv" (proper names: never translated).
    "MEDLINE" only where PubMed's record says so (final re-check S1)."""
    got = answer if isinstance(answer, dict) else {}
    base = {"europepmc": "Europe PMC", "pubmed": "PubMed", "biorxiv": "bioRxiv", "medrxiv": "medRxiv"}.get(str(got.get("source") or ""), str(got.get("source") or ""))   # i18n-ignore (services' names)
    idx = record_index(got)
    if got.get("source") == "europepmc" and idx:
        return f"{base} ({SOURCE_NAMES.get(idx, idx)})"
    rec = got.get("record") if isinstance(got.get("record"), dict) else {}
    if got.get("source") == "pubmed" and rec.get("nlm_status") == "MEDLINE":
        return f"{base} (MEDLINE)"   # i18n-ignore (services' names)
    return base


# Reading the indexes' records ----------------------------------------------------------------------

_SPECIAL = str.maketrans({"ø": "o", "Ø": "O", "ß": "ss", "æ": "ae", "Æ": "AE", "ł": "l", "Ł": "L", "đ": "d",
                          "Đ": "D", "ı": "i", "œ": "oe", "Œ": "OE", "þ": "th"})


def fold(s) -> str:
    """Text for comparing: entities read, accents and case taken off."""
    s = html.unescape(str(s or "")).translate(_SPECIAL)
    s = unicodedata.normalize("NFKD", s)
    return "".join(c for c in s if not unicodedata.combining(c)).casefold()


def initials(given) -> str:
    parts = re.split(r"[\s.\-]+", fold(given))
    return "".join(x[0] for x in parts if x and x[0].isalpha())


def _year(s) -> int | None:
    m = re.match(r"\s*(\d{4})", str(s or ""))
    return int(m.group(1)) if m else None


def europepmc_record(r: dict, by: str = "doi") -> dict:
    """A Europe PMC search result (resultType=core) as the second index's record."""
    authors = []
    for a in (r.get("authorList") or {}).get("author") or []:
        if a.get("collectiveName"):
            authors.append({"literal": str(a["collectiveName"])})
        else:
            authors.append({"family": str(a.get("lastName") or a.get("fullName") or ""), "given": str(a.get("firstName") or ""),
                            "initials": fold(a.get("initials") or "") or initials(a.get("firstName"))})
    if not authors and r.get("authorString"):
        for part in str(r["authorString"]).rstrip(".").split(", "):
            bits = part.rsplit(" ", 1)
            authors.append({"family": bits[0], "given": "", "initials": fold(bits[1]) if len(bits) > 1 else ""})
    ji = r.get("journalInfo") or {}
    j = ji.get("journal") or {}
    issn = [str(x) for x in (j.get("issn"), j.get("essn")) if x]
    types = [str(t) for t in ((r.get("pubTypeList") or {}).get("pubType") or []) if t]
    corrections = []
    for c in (r.get("commentCorrectionList") or {}).get("commentCorrection") or []:
        kind = notice_type(c.get("type"))
        if kind:
            # (Europe PMC's own spelling kept when it is spaced, so a set-aside made on it holds; PubMed's
            # run-together form given its spaced one)
            own = re.sub(r"\s+", " ", str(c.get("type") or "").strip())
            corrections.append({"type": own if " " in own else kind, "reference": str(c.get("reference") or c.get("note") or ""),
                                "id": str(c.get("id") or "")})
    year = ji.get("yearOfPublication") or _year(ji.get("printPublicationDate")) or _year(r.get("pubYear"))
    page = str(r.get("pageInfo") or "").strip()
    return {"doi": idmod.norm_doi(r.get("doi") or ""), "title": str(r.get("title") or ""), "authors": authors,
            "authors_complete": str(r.get("authorString") or "").rstrip(".").split(", ")[-1:] != ["et al"],
            "journal": str(j.get("title") or ""), "journal_abbr": [str(x) for x in (j.get("isoabbreviation"), j.get("medlineAbbreviation")) if x],
            "issn": issn, "year": int(year) if year else None, "year_online": _year(r.get("electronicPublicationDate")),
            "volume": str(ji.get("volume") or ""), "issue": str(ji.get("issue") or ""), "page": page, "article_number": "",
            "pub_types": types, "corrections": corrections, "versions": [], "server": "", "by": by, "id": str(r.get("id") or ""),
            "id_source": str(r.get("source") or ""),
            # (NLM's review of a PubMed citation, as Europe PMC shows it: a completion date; none for one as
            # the publisher supplied it, or still in review: rules 10)
            "nlm_status": ("Completed" if r.get("dateOfCompletion") else "") if str(r.get("source") or "") == "MED" else str(r.get("source") or "")}


_INLINE = ("i", "b", "u", "sup", "sub")


def _inline_markup(el) -> str:
    """An element's text with its inline markup kept as tags (<i>, <b>, <u>, <sup>, <sub>; any other
    element's text kept, its tags not; text escaped): PubMed's ArticleTitle as the index sets it (rules 11,
    L2). Its plain text is what "title" holds (itertext): every comparison reads that, never this."""
    if el is None:
        return ""
    out = [html.escape(el.text or "", quote=False)]
    for child in el:
        inner = _inline_markup(child)
        tag = str(child.tag or "").lower()
        out.append(f"<{tag}>{inner}</{tag}>" if tag in _INLINE else inner)
        out.append(html.escape(child.tail or "", quote=False))
    return "".join(out)


def pubmed_records(xml_text: str) -> list[dict]:
    """PubMed's efetch XML as the second index's records."""
    try:
        root = ET.fromstring(xml_text)
    except ET.ParseError:
        return []
    out = []
    for art in root.iter("PubmedArticle"):
        a = art.find(".//Article")
        if a is None:
            continue
        al = a.find("AuthorList")
        authors = []
        for x in (al if al is not None else []):
            if x.find("CollectiveName") is not None:
                authors.append({"literal": "".join(x.find("CollectiveName").itertext())})
            else:
                authors.append({"family": x.findtext("LastName") or "", "given": x.findtext("ForeName") or "",
                                "initials": fold(x.findtext("Initials") or "")})
        ji = a.find("Journal/JournalIssue")
        pd = ji.find("PubDate") if ji is not None else None
        year = _year(pd.findtext("Year") if pd is not None else None) or _year(pd.findtext("MedlineDate") if pd is not None else None)
        ad = a.find("ArticleDate")
        doi = next((e.text for e in art.findall(".//ArticleIdList/ArticleId") if e.get("IdType") == "doi" and e.text), "") or \
            next((e.text for e in a.findall("ELocationID") if e.get("EIdType") == "doi" and e.text), "")
        types = [t.text for t in a.findall("PublicationTypeList/PublicationType") if t.text]
        corrections = [{"type": notice_type(c.get("RefType")), "reference": c.findtext("RefSource") or "", "id": c.findtext("PMID") or ""}
                       for c in art.findall(".//CommentsCorrectionsList/CommentsCorrections") if notice_type(c.get("RefType"))]
        issn = [e.text for e in a.findall("Journal/ISSN") if e.text]
        page = a.findtext("Pagination/MedlinePgn") or a.findtext("Pagination/StartPage") or ""
        mc = art.find("MedlineCitation")
        out.append({"doi": idmod.norm_doi(doi), "title": "".join(a.find("ArticleTitle").itertext()) if a.find("ArticleTitle") is not None else "",
                    # (its inline markup kept apart, shown only: the italics a title has (rules 11, L2); "title" stays
                    # the plain text every comparison reads)
                    "title_markup": _inline_markup(a.find("ArticleTitle")),
                    "authors": authors, "authors_complete": (al.get("CompleteYN", "Y") if al is not None else "Y") != "N",
                    "journal": a.findtext("Journal/Title") or "", "journal_abbr": [x for x in (a.findtext("Journal/ISOAbbreviation"),) if x],
                    "issn": issn, "year": year, "year_online": _year(ad.findtext("Year")) if ad is not None else None,
                    "volume": (ji.findtext("Volume") if ji is not None else "") or "", "issue": (ji.findtext("Issue") if ji is not None else "") or "",
                    "page": page, "article_number": "", "pub_types": types, "corrections": corrections, "versions": [], "server": "",
                    "by": "doi", "id": art.findtext(".//MedlineCitation/PMID") or "", "id_source": "MED",
                    "nlm_status": str(mc.get("Status") or "") if mc is not None else ""})
    return out


def biorxiv_record(body: dict, server: str) -> dict | None:
    """bioRxiv's or medRxiv's details answer (every version of a preprint) as the second index's record:
    the newest version's title and authors, the first version's year, and every version."""
    col = [c for c in (body or {}).get("collection") or [] if isinstance(c, dict)]
    if not col:
        return None
    first, last = col[0], col[-1]

    def people(text):
        out = []
        for part in str(text or "").split(";"):
            fam, _, given = part.strip().partition(",")
            if fam.strip():
                out.append({"family": fam.strip(), "given": given.strip(), "initials": initials(given)})
        return out
    return {"doi": idmod.norm_doi(last.get("doi") or ""), "title": str(last.get("title") or ""), "authors": people(last.get("authors")),
            "authors_complete": True, "journal": "medRxiv" if server == "medrxiv" else "bioRxiv", "journal_abbr": [], "issn": [],
            "year": _year(first.get("date")), "year_online": _year(last.get("date")), "volume": "", "issue": "", "page": "",
            "article_number": "", "pub_types": ["preprint"], "corrections": [], "server": server, "by": "doi",
            "versions": [{"version": str(c.get("version") or ""), "date": str(c.get("date") or ""), "title": str(c.get("title") or ""),
                          "authors": people(c.get("authors"))} for c in col],
            "published": str(last.get("published") or "")}


# Asking -------------------------------------------------------------------------------------------

def _title_key(s) -> str:
    s = fold(re.sub(r"<[^>]+>", "", html.unescape(str(s or ""))))
    s = re.sub(r"^\[(.*)\]\.?$", r"\1", s.strip())
    s = s.replace("&", " and ")
    s = re.sub(r"[‐‑‒–—\-/]", " ", s)
    return " ".join(re.sub(r"[^a-z0-9 ]", "", s).split())


# A notice's title: its kind, then the work's title ("Author Correction: <title>", "Erratum to: <title>")
_NOTICE_TITLE = re.compile(r"^\s*(?:\[?(?:author|publisher)?\s*(?:correction|erratum|corrigendum|addendum|retraction(?:\s+note)?|"
                           r"expression\s+of\s+concern|notice\s+of\s+retraction)s?\]?\s*(?:to|for|of)?\s*[:.\-–—]?\s*)+", re.I)
_NOTICE_QUERY_TYPES = ("Published Erratum", "correction", "Retraction of Publication", "Expression of Concern")   # i18n-ignore (Europe PMC's publication types: query terms, never shown)


def _phrase(title) -> str:
    """A title as a phrase in a Europe PMC query (markup and quotation marks out, at most 300 characters)."""
    return " ".join(re.sub(r'["\\()]', " ", re.sub(r"<[^>]+>", "", html.unescape(str(title or "")))).split())[:300]


def europepmc_query(doi: str, title: str = "") -> str:
    """Europe PMC's query for a DOI: the work by its DOI, and, when the work's title is long enough to tell
    it apart, a notice (erratum, correction, retraction, expression of concern) with that title."""
    q = f'DOI:"{idmod.norm_doi(doi)}"'
    words = _phrase(title)
    if len(_title_key(words)) >= 20:
        kinds = " OR ".join(f'PUB_TYPE:"{t}"' for t in _NOTICE_QUERY_TYPES)
        q += f' OR (TITLE:"{words}" AND ({kinds}))'
    return q


def notice_of(r: dict, key: str) -> bool:
    """Whether a Europe PMC result is a notice (erratum, correction, retraction) whose title is the work's
    title (key: _title_key of it) after the notice's own words."""
    types = {str(t).strip().lower() for t in ((r.get("pubTypeList") or {}).get("pubType") or [])}
    title = str(r.get("title") or "")
    if not (types & set(NOTICE_PUB_TYPES)) and not _NOTICE_TITLE.match(title):
        return False
    rest = _title_key(_NOTICE_TITLE.sub("", title, count=1))
    return bool(key) and (rest == key or (len(key) >= 20 and key in rest))


def _notice_entry(r: dict) -> dict:
    types = [str(t) for t in ((r.get("pubTypeList") or {}).get("pubType") or []) if t]
    kind = next((t for t in types if t.strip().lower() in NOTICE_PUB_TYPES), "notice")
    ji = r.get("journalInfo") or {}
    j = (ji.get("journal") or {})
    where = " ".join(x for x in (str(j.get("isoabbreviation") or j.get("title") or ""), str(ji.get("printPublicationDate") or r.get("pubYear") or "")[:4]) if x)
    doi = idmod.norm_doi(r.get("doi") or "")
    return {"type": f"{kind} (found by its title)", "reference": f"{where}{'; doi:' + doi if doi else ''}".strip("; "),
            "id": str(r.get("id") or ""), "title": str(r.get("title") or "")}


def _europepmc(http, query: str, page_size: int = 5) -> list[dict]:
    url = f"{lookup.EUROPEPMC}/search?{urllib.parse.urlencode({'query': query, 'resultType': 'core', 'format': 'json', 'pageSize': page_size})}"
    got = http.get("europepmc", url).json()
    return [r for r in ((got or {}).get("resultList") or {}).get("result") or [] if isinstance(r, dict)]


def _pubmed(http, doi: str) -> list[dict]:
    term = urllib.parse.urlencode({"db": "pubmed", "term": f"{doi}[doi]", "retmode": "json"})
    found = http.get("ncbi", f"{EUTILS}/esearch.fcgi?{term}").json()
    pmids = [str(x) for x in (((found or {}).get("esearchresult") or {}).get("idlist") or [])][:3]
    if not pmids:
        return []
    q = urllib.parse.urlencode({"db": "pubmed", "id": ",".join(pmids), "retmode": "xml"})
    return pubmed_records(http.get("ncbi", f"{EUTILS}/efetch.fcgi?{q}", accept="application/xml").text())


def _preprint_server(doi: str) -> str:
    """bioRxiv's or medRxiv's DOI (10.1101/ with a date or a number, 10.64898/): which server's API knows it."""
    server = str(rule.server_of_doi(doi) or "")
    if re.match(r"10\.1101/(?:\d{4}\.\d{2}\.\d{2}\.)?\d{6,}", doi) or doi.startswith("10.64898/"):
        return "medrxiv" if "medrxiv" in idmod.ascii_lower(server) else "biorxiv"
    return ""


def _server_details(http, doi: str, server: str) -> dict:
    """A preprint server's own answer for its DOI ({"status", "source", "record"}): its details (every
    version, its server, its published version), never a second index (review M2, 23 Dec 2026)."""
    unreached = False
    for name in dict.fromkeys((server, "medrxiv" if server == "biorxiv" else "biorxiv")):
        try:
            body = http.get("biorxiv", f"{lookup.BIORXIV}/details/{name}/{doi}").json()
        except (lookup.Unreachable, lookup.Refused):
            unreached = True
            continue
        except lookup.LookupFailed:
            continue   # ("Not found": this server doesn't know it)
        except ValueError:
            unreached = True
            continue
        rec = biorxiv_record(body, name)
        if rec is not None:
            rec["id_source"] = "server"
            return {"status": "found", "source": name, "record": rec}
    return {"status": "unreachable" if unreached else "not-indexed", "source": "", "record": None}


def fetch(http, doi: str, *, registry: dict | None = None, title: str = "", on: bool = True) -> dict:
    """The second index's record of a DOI (the module's notes). registry: the registry's normalised
    record (its source says whether a second index exists; its title, the title fallback's words). Never
    raises: an index that couldn't be asked gives "unreachable". Only an independent index's record
    (INDEPENDENT_SOURCES) is "found"; a copy of the registry's deposit is "not-independent"."""
    doi = idmod.norm_doi(doi)
    if not on:
        return _answer("off", asked=doi)
    if not doi:
        return _answer("none", asked=doi)
    source = str((registry or {}).get("source") or "")
    if source == "datacite" or doi.startswith(lookup.DATACITE_PREFIXES):
        return _answer("none", asked=doi)
    server = _preprint_server(doi)
    details = _server_details(http, doi, server) if server else None
    unreached = False
    notices: list[dict] = []
    copies: list[tuple[str, dict]] = []   # (records that aren't independent, as read: shown, never confirming)
    work_title = str(title or (registry or {}).get("title") or "").strip()
    work_key = _title_key(_phrase(work_title))

    def with_notices(rec: dict) -> dict:
        # (a notice with the work's title that the index doesn't link to it: one of its corrections too)
        known = {str(c.get("id") or "") for c in rec.get("corrections") or []} | {rec.get("id") or ""}
        rec["corrections"] = list(rec.get("corrections") or []) + [n for n in notices if n["id"] not in known]
        return rec

    def done(answer: dict) -> dict:
        if details is not None:
            answer["server"] = details   # (a preprint's own details: shown, never a confirmation)
        if notices and not isinstance(answer.get("record"), dict):
            # (a notice with the work's title, while no record of the work itself is kept to carry it: never
            # dropped, so an app can still say it and hold the mark (A3 review B1, 23 Dec 2026))
            answer["notices"] = [dict(n) for n in notices]
        return answer
    # Europe PMC, by the DOI (and a notice by the work's title): its PubMed or PMC record only, NLM's
    # reviewed citation and no preprint's (copy_of_deposit: one that isn't is kept as a copy, and PubMed
    # is asked for its own record's status)
    try:
        got = _europepmc(http, europepmc_query(doi, work_title))
        hits = [r for r in got if idmod.norm_doi(r.get("doi") or "") == doi]
        notices = [_notice_entry(r) for r in got if r not in hits and notice_of(r, work_key)]
        mine = [r for r in hits if str(r.get("source") or "") in INDEPENDENT_SOURCES]
        mine.sort(key=lambda r: INDEPENDENT_SOURCES.index(str(r.get("source"))))
        recs = [europepmc_record(r) for r in mine]
        own = [rec for rec in recs if not copy_of_deposit(rec, rec["id_source"])]
        copies += [("europepmc", rec) for rec in recs if rec not in own]
        copies += [("europepmc", europepmc_record(r)) for r in hits if r not in mine and str(r.get("source") or "") != "PPR"]
        if own:
            rec = with_notices(own[0])
            return done(_answer("found", "europepmc", rec, doi, index=rec["id_source"]))
    except (lookup.Unreachable, lookup.Refused, ValueError):
        unreached = True
    except lookup.LookupFailed:
        pass   # ("Not found": the index doesn't know it)
    # PubMed, by the DOI
    try:
        recs = [r for r in _pubmed(http, doi) if r["doi"] == doi]
        own = [r for r in recs if not copy_of_deposit(r, "MED")]
        if own:
            return done(_answer("found", "pubmed", with_notices(own[0]), doi, index="MED"))
        copies[:0] = [("pubmed", r) for r in recs]   # (PubMed's own record says its status: kept first)
    except (lookup.Unreachable, lookup.Refused, ValueError):
        unreached = True
    except lookup.LookupFailed:
        pass   # ("Not found": the index doesn't know it)
    # Europe PMC, by the title: the same title, first author and year only (a record without the DOI;
    # never for a preprint: a search by its title finds the published paper)
    words = str(title or (registry or {}).get("title") or "").strip()
    key = _title_key(words)
    if key and len(key) >= 20 and not unreached and not server:
        try:
            phrase = re.sub(r'["\\]', " ", re.sub(r"<[^>]+>", "", html.unescape(words)))[:300]
            hits = [r for r in _europepmc(http, f'TITLE:"{phrase}"') if str(r.get("source") or "") != "PPR"
                    and _title_key(r.get("title")) == key and not (r.get("doi") and idmod.norm_doi(r["doi"]) != doi)]
            reg_first = next((p for p in (registry or {}).get("author") or [] if isinstance(p, dict)), {})
            reg_year = next((int(registry[k][0]) for k in ("date_print", "date_issued", "date_online")
                             if isinstance((registry or {}).get(k), list) and registry[k]), None)
            for r in hits:
                rec = europepmc_record(r, by="title")
                first = next((a for a in rec["authors"] if a.get("family")), {})
                if reg_first.get("family") and fold(first.get("family")) != fold(reg_first.get("family")):
                    continue
                if reg_year and rec["year"] and abs(rec["year"] - reg_year) > 1:
                    continue
                if str(r.get("source") or "") not in INDEPENDENT_SOURCES or copy_of_deposit(rec, rec["id_source"]):
                    copies.append(("europepmc", rec))
                    continue
                return done(_answer("found", "europepmc", with_notices(rec), doi, index=rec["id_source"]))
        except (lookup.Unreachable, lookup.Refused, ValueError):
            unreached = True
        except lookup.LookupFailed:
            pass
    if unreached:
        return done(_answer("unreachable", asked=doi))
    if copies:
        # (the indexes have the work only as a copy: AGRICOLA's of the publisher's deposit, a preprint's
        # PubMed record, a citation as the publisher supplied it, and the like)
        name, rec = copies[0]
        rec = with_notices(rec)
        return done(_answer("not-independent", name, rec, doi, index=rec.get("id_source") or ""))
    if details is not None and details.get("status") == "found":
        # (a preprint only its own server has: the registry's deposit, not a second index)
        return done(_answer("not-independent", details["source"], details["record"], doi, index="server"))
    if details is not None and details.get("status") == "unreachable":
        return done(_answer("unreachable", asked=doi))
    return done(_answer("not-indexed", asked=doi))


# For tests and the comparison's stand-ins ---------------------------------------------------------

def agreeing(reg: dict | None, **changes) -> dict:
    """A second index's answer that agrees with a registry's normalised record (verify.normalise):
    for tests, where a registry's record stands for both indexes; changes: fields of the record to
    set otherwise (an index that differs: authors=[…], year=…; title= the registry's title as the audit
    reads it, subtitle and all)."""
    reg = reg if isinstance(reg, dict) else {}

    def listed(v):
        return v if isinstance(v, list) else []
    people = []
    for p in listed(reg.get("author")):
        if not isinstance(p, dict):
            continue
        if p.get("literal") or p.get("name"):
            people.append({"literal": str(p.get("literal") or p.get("name"))})
        else:
            people.append({"family": str(p.get("family") or ""), "given": str(p.get("given") or ""), "initials": initials(p.get("given"))})
    year = None
    for k in ("date_cited", "date_print", "date_issued", "date_posted", "date_online"):
        got = reg.get(k)
        if isinstance(got, list) and got and isinstance(got[0], int):
            year = int(got[0])
            break
    title = str(reg.get("title") or "")
    if reg.get("subtitle") and str(reg["subtitle"]).lower() not in title.lower():
        title = f"{title}: {reg['subtitle']}"
    rec = {"doi": idmod.norm_doi(str(reg.get("doi") or "")), "title": title, "authors": people, "authors_complete": True,
           "journal": str(reg.get("container") or ""), "journal_abbr": [str(x) for x in listed(reg.get("container_short"))],
           "issn": [str(x) for x in listed(reg.get("issn"))], "year": year, "year_online": None, "volume": str(reg.get("volume") or ""),
           "issue": str(reg.get("issue") or ""), "page": str(reg.get("page") or ""), "article_number": str(reg.get("article_number") or ""),
           "pub_types": [], "corrections": [], "versions": [], "server": "", "by": "doi", "nlm_status": "Completed"}
    rec.update(changes)
    if reg.get("source") == "datacite":
        return {"status": "none", "source": "", "index": "", "record": None, "fetched": reg.get("fetched"), "asked": rec["doi"]}
    if _preprint_server(rec["doi"]):
        # (a bioRxiv or medRxiv preprint: its server's own record, the registry's deposit; no independent
        # index has it, as for most preprints: "not-independent", its details kept as the server's (review M2))
        server = _preprint_server(rec["doi"])
        rec.update({"id_source": "server", "server": server, "pub_types": ["preprint"], "nlm_status": "server"})
        details = {"status": "found", "source": server, "record": rec}
        return {"status": "not-independent", "source": server, "index": "server", "record": rec, "fetched": reg.get("fetched"),
                "asked": rec["doi"], "server": details}
    if rule.server_of_doi(rec["doi"]):
        # (a preprint on another server: Europe PMC has its own preprint copy only, no index of its own)
        return {"status": "not-indexed", "source": "", "index": "", "record": None, "fetched": reg.get("fetched"), "asked": rec["doi"]}
    rec.setdefault("id_source", "MED")
    return {"status": "found", "source": "europepmc", "index": rec["id_source"], "record": rec, "fetched": reg.get("fetched"),
            "asked": rec["doi"]}


def europepmc_answer(record: dict) -> dict:
    """A Europe PMC search answer (resultType=core, JSON) holding one second-index record: for an app's
    stand-ins (no network in tests or a self-test), the record from agreeing()."""
    rec = record or {}
    authors = []
    for p in rec.get("authors") or []:
        if p.get("literal"):
            authors.append({"collectiveName": p["literal"]})
        else:
            authors.append({"lastName": p.get("family") or "", "firstName": p.get("given") or "",
                            "initials": str(p.get("initials") or "").upper(), "fullName": f"{p.get('family') or ''} {str(p.get('initials') or '').upper()}".strip()})
    journal = {"title": rec.get("journal") or ""}
    if rec.get("journal_abbr"):
        journal["isoabbreviation"] = rec["journal_abbr"][0]
    if rec.get("issn"):
        journal["issn"] = rec["issn"][0]
    hit = {"id": "0", "source": str(rec.get("id_source") or "MED"), "doi": rec.get("doi") or "", "title": rec.get("title") or "", "authorList": {"author": authors},
           "journalInfo": {"volume": rec.get("volume") or "", "issue": rec.get("issue") or "", "yearOfPublication": rec.get("year"),
                           "journal": journal},
           "pageInfo": rec.get("page") or rec.get("article_number") or "", "pubTypeList": {"pubType": list(rec.get("pub_types") or [])}}
    if str(rec.get("nlm_status", "Completed")) in REVIEWED_STATUSES:
        hit["dateOfCompletion"] = "2000-01-01"   # (a stand-in: NLM's review, as Europe PMC shows it)
    return {"resultList": {"result": [hit]}}


def standin_answer(url: str, crossref_message) -> dict | None:
    """For an app's stand-in: Europe PMC's answer to a search by DOI (url) that agrees with the
    registry's recorded record of that DOI (crossref_message(doi) -> Crossref's works message or None);
    None for any other address, or a DOI with no recorded record (Europe PMC then "doesn't know it")."""
    prefix = f"{lookup.EUROPEPMC}/search?"
    if not url.startswith(prefix):
        return None
    q = urllib.parse.parse_qs(url[len(prefix):]).get("query", [""])[0]
    m = re.match(r'^DOI:"([^"]+)"(?: OR \(TITLE:.*\))?$', q)
    if not m:
        return None
    doi = idmod.norm_doi(m.group(1))
    if _preprint_server(doi):
        return None   # (a preprint: no independent index has it, as for most; its server's own API answers)
    msg = crossref_message(doi)
    if not isinstance(msg, dict):
        return None
    from . import verify   # (here: verify reads this module)
    try:
        reg = verify.from_crossref(msg)   # (as the audit reads the registry's answer: verify.from_registry_record)
    except Exception:   # noqa: BLE001 (a recording of another shape: no index answer)
        return None
    return europepmc_answer(agreeing(reg)["record"])
