"""Is this reference right? The citation audit both apps share: rules that need no network, a
comparison of every stored detail with the DOI's registry record (Crossref's or DataCite's), and the
verified mark a reference keeps once every detail a style prints has been confirmed, by the
registry's own value or by a person against the source. No AI, and nothing here writes anything:
each function returns what the caller keeps.

    report = verify.audit(record)                          # the rules only (no network)
    report = verify.audit(record, registry)                # and a registry record (normalise())
    report = verify.audit_online(record, fetch)            # fetch(doi) -> registry record | None
    batch = verify.audit_many(records, fetch)              # one lookup per DOI, and the list's own checks
    verify.is_verified(record)                             # marked, and the details are still those marked
    record = verify.mark_verified(record, report, by="…")  # every printed detail confirmed, nothing open
    record = verify.approve_by_hand(record, report, by="…", note="read the printed bulletin")
    record = verify.dismiss_finding(record, finding, by="…")   # "keep mine", a false alarm, or the
                                                           # details the registry can't confirm, checked
    rows = verify.repair_proposal(record, report)          # stored and proposed values, field by field
    record = verify.apply_repair(record, rows)             # the rows the person accepted
    verify.summary(records)                                # "124 of 124 verified", "3 need checking"

    python -m labapp.references.verify refs.json [--offline | --recorded DIR] [--max-age HOURS]

A record is either a library's reference ({"id", "key", "csl", "health", ...}) or a document's copy
(CSL JSON whose "id" is its citation key, with the document's own "_" fields). Every function takes
either and returns the same kind.

The fetch seam
--------------
The network is behind one callable, fetch(doi) -> a registry record, or None when no registry knows
the DOI; it raises lookup.LookupFailed (Unreachable, Refused) when it couldn't ask, and the audit
then learns nothing ("unreachable": no finding, no mark). An answer that can't be read (not JSON, a
sign-in page, a server error, a record of an unexpected shape) is "unreachable" for that record only,
never the end of a run. registry_fetcher(http) is the default: it goes through
lookup.registry_record, the one way capture (Add by DOI) reaches a DOI's record (DataCite's first for
DataCite's own prefixes, else Crossref's, else DataCite's, else bioRxiv's for a server's DOI;
lookup.NotFound -> None), asked with a plain User-Agent, and stamps each record "fetched" (when the
registry answered); its fetch.version_doi(concept, version) finds one version's DOI with one DataCite
search. audit_many asks each DOI once in a run and asks progress() before every further request, so
Stop holds between requests. recorded_fetcher(folder) answers from saved responses (tests, the command
line). Whatever fetch returns goes through normalise(), which reads lookup.RegistryRecord, Crossref's
works record, DataCite's record, or CSL (the shape lookup's capture gives), into one form:

    {"source": "crossref" | "datacite" | "biorxiv" | "medrxiv" | "csl", "doi", "type" (CSL: capture's
     own reading, lookup.crossref_type / datacite_type), "registry_type", "title", "subtitle",
     "author" [CSL names], "author_unsure" [indexes of names the registry gives whole: a person splits
     them], "editor", "translator", "container", "container_short" [..], "title_short" [..], "volume",
     "issue", "page", "article_number", "date_print", "date_online", "date_issued", "date_posted",
     "date_created", "date_cited" (the date the work is cited by: lookup.crossref_cited /
     datacite_date, the one reading capture and the audit share) ([y, m, d] or None), "issn" [..],
     "isbn" [..], "publisher", "publisher_place", "edition", "version", "urls" [the registry's
     addresses], "language", "abstract", "event" {"name", "location"}, "relations" {"is-preprint-of",
     "has-preprint", "is-version-of", "has-version": [DOIs]}, "concept" (DataCite: an all-versions
     DOI), "versions"? (registry_record's: {"concept", "version", ...}), "raw"? (the registry's own
     record), "updates" [{"type", "doi", "date"}] (retractions and the like), "fetched" (ISO time of
     the answer, or None)}

Short journal names
-------------------
The standard (21 Dec 2026): the journal's own short form, as the journal prints it, one form per
journal across a list; full stops or none are the style's business when it prints. A short name
that can be its journal's (journalabbr.plausible / same_journal) is never proposed for replacement.
Findings: a code ("short-journal-junk"), a name that isn't a short form of the record's journal
("short-journal-other"), a name the NLM list gives another journal when it knows the registry's
journal by another ("short-journal-another", from the registry comparison); audit_many adds the list's "short-journal-forms" (one journal, different
short forms), proposing the form a verified record uses, else the form most of the list uses.
Suggestions (never blocking): a missing short name, a lower-case word in one, the list's form. A
stored short name is confirmed when it is the registry's own short name or the NLM's abbreviation for
the registry's ISSN or name (full stops and spaces aside, capitals not); otherwise a person confirms it.

Findings
--------
audit() returns {"rules", "fingerprint", "key", "ref", "registry": {"status": "agreed" | "agreed-noted" |
"differs" | "differs-kept" | "not-found" | "unreachable" | "not-asked" | "no-doi", "label" (REGISTRY_STATUS:
"agreed" only when the registry raised nothing: no value it gives differs, none was set aside, and no
note says it gives a detail otherwise; "agreed-noted" when only such notes (suggestions) are there;
"differs-kept" when a person kept the record's values over every difference), "source", "doi",
"fetched", "stale", "error"? (where a check that failed was raised: {"error", "where"}; the finding
"compare-failed" or "audit-failed" says so)},
"registry_record", "findings", "suggestions" (finding-shaped, "suggestion": True: offered, never
blocking), "checked" (below), "open" (how many findings not dismissed), "status" (the record's mark:
status()), "can_mark", "can_approve"}. Each finding:

    {"id": "year-online-not-print", "field": "issued", "severity": "error" | "warning" | "notice",
     "kind": "rule" | "registry", "message": English with {placeholders} (the translation key),
     "values": {...}, "stored"?, "registry"?, "registry_may_be_wrong": bool, "safe": bool,
     "evidence_supports"?: True (rules 11: the reference's PDF or page prints the record's value where
     the registry's differs: the row is the person's own tick; never read as registry_may_be_wrong, which
     takes a reason for caution away elsewhere: review M1 of 23 Dec 2026),
     "change"?: {field: proposed value (None: take it out)}, "detail"?: [English words],
     "proposal_from"?: "registry" | "list" | "nlm" (short names: where the proposal came from; "nlm"
     is the journal list's form, offered as a suggestion only),
     "sig": the finding's own id (its id, field, values, the two values compared and its detail: a
     changed value is a new finding), "dismissed": bool, "dismissed_by"?: {"by", "when", "note"}}

Every finding blocks the mark until it is fixed or dismissed ("severity" orders them and colours
them; it never lets one through). "registry_may_be_wrong": a known case where the registry is the
one in error (Crossref's platform codes as short names, JSTOR's first-page-only records, a re-issue
date years after the paper or after the DOI was registered, a renamed journal's current name on an
older paper, Zenodo's repository-style titles, an all-versions DOI's or a package DOI's newest
version, a name split two ways, a name whose accents the registry lost or that it writes in
capitals, a list the registry marks cut short at fewer names, a style-only difference of capitals);
such a finding's proposal is never the one a repair row leads with, and often there is none. "safe":
taking the proposal can't lose anything right (a missing value filled from the registry, a stray
character taken out, the registry's full author list for a list cut short whose names are its first
names exactly, the names after them written in mixed case; an initial's full stop or an initial the
registry gives after a name's own, in an author list that aligns, for a family name found once in
it); a DOI proposed in
place of another DOI the record has is never safe, whatever the registry says. The list's own
findings (audit_many: one journal with different short forms, one DOI or address twice) don't block
anyone's mark; what the list says about one record (a DOI copied from another reference) is that
record's finding.

What the mark confirms
----------------------
printed_fields(csl): every detail the record holds that a style can print (FINGERPRINT_FIELDS: CSL's
variables but NEVER_PRINTED), except
    NOT_CONFIRMED (the online date, the language, the source, the person's note, a call number, a
    copyright line) and a
    periodical article's publisher and its place, which are compared where the registry has them and
    said as suggestions only (as are the month and day of a work cited by its year);
    IDENTIFIERS (PMID, PMCID, ISSN: a way to find the work, not a detail of the citation) and the URL
    of a record whose reference doesn't print it (url_prints: only URL_PRINTED_TYPES, and a chapter
    with no DOI, print it), confirmed where the registry gives them; otherwise one suggestion,
    "identifiers-unconfirmed" (another value: "issn-differs", "identifier-differs"), never blocking;
    OWN_FACTS (the date the person accessed it): no registry can know it; never compared or said.
Each detail printed_fields() lists must be confirmed:

    by the registry     the registry's own value is the same, as it prints (each author by name, in
                        a list that aligns with the registry's place by place, never a name found
                        elsewhere in the list: family name, particles, suffix, given names in full
                        or the same initials where both have only initials, nothing the registry
                        writes in capitals; editors; the whole title, with the subtitle
                        the registry gives; journal and its short form (container-title-short and
                        journalAbbreviation alike: the registry's own short name or the NLM's for the
                        journal, full stops and spaces aside); volume, issue, pages or article
                        number; the year the work is cited by (the full date for DATE_TYPES; for
                        another type a month or day that isn't the registry's is never confirmed:
                        report["checked"]["parts"] says {"issued": ["year"]}); publisher, place,
                        edition; ISBN; the address when it is the DOI's or the registry's; version;
                        type; the DOI held on its own); or
    by a person         a registry finding the person set aside ("keep mine": they compared; one about
                        a single author settles that author only; "authors-differ", the one finding
                        about an author list that doesn't align, settles their own list whole), or the
                        one finding "registry-cannot-confirm", which lists every printed detail the
                        registry doesn't give or gives otherwise without a finding (no authors in the
                        registry, editors, place, edition, a web page's address, given names the
                        registry has only as initials, a name it gives whole, capitals it writes
                        otherwise…); for the authors it names the ones nobody has confirmed
                        ("names": {"author": [{"n", "name"}]}).
                        One action settles it (dismiss_finding or approve_by_hand), kept with who and
                        when and the record's fingerprint: any later change to the record reopens it.

report["checked"] = {"registry": [fields], "person": [fields], "open": [fields with an open finding],
"unconfirmed": [fields no one has confirmed yet], "not_needed": [fields held that the mark doesn't
need: unprinted, identifiers, an unprinted address, the person's own], "parts": {field: [the parts the
registry confirmed] when not the whole value held: {"issued": ["year"]}}}. can_mark: the registry agreed, its answer is no older than max_age (24 hours by default:
REGISTRY_MAX_AGE; an answer of unknown age can't mark), and nothing is open. can_approve: no registry
knows the record and only what a person settles is open, or the registry agreed and only
registry-cannot-confirm is open.

The verified mark
-----------------
Kept on a library's reference as health.verify, on a document's copy as "_verify" (documents.carried
carries it), the same object in both:

    {"mark": {"v": 2, "how": "audit" | "hand" | "audit+hand", "by": "<who>", "tool": "labapp verify 5",
              "when": ISO, "fingerprint": "v2:<hex>",
              "fields": {"registry": [details the registry confirmed], "person": [details a person did],
                         "parts"?: {"issued": ["year"]} (the registry confirmed the year only)},
              "registry"?: {"source", "doi", "fetched", "status" ("agreed" | "agreed-noted" | "differs-kept")},
              "kept"?: [sigs of findings dismissed when it was marked], "note"?: "<what was checked>"},
     "dismissed": [{"sig", "id", "field", "by", "when", "note"?,
                    "fields"?, "fingerprint"? (registry-cannot-confirm: the details confirmed, at what)}]}

"how": "audit" every printed detail confirmed by the registry; "hand" every one by a person (no
registry knows the record, or the person kept the record's value over every one the registry gives);
"audit+hand" some of each ("fields" says which: a detail whose registry finding was set aside is
always in "person"). A mark made under earlier rules (format 1, made before every printed detail had
to be confirmed; rules older than RULES, read from its "tool"; no tool recorded; a fingerprint of an
earlier version) no longer counts: status() says "earlier-rules" ("Verified under earlier rules",
MARK_STATUS), which is_verified(), summary() and every gate read as not verified, and apply_audit()
takes it off when a newer audit finds anything open.

The fingerprint is a hash of every detail a style may print (FINGERPRINT_FIELDS[2]: every CSL 1.0.2
variable and the fields citeproc-js reads, but NEVER_PRINTED: the abstract, keywords, and what the
processor makes or takes from the citation, never from the record: citation-key, citation-label,
citation-number, first-reference-note-number, locator, year-suffix), so any later change to them (an
edit, a merge, an import, a corrections file, a capture again) leaves the mark there but no longer
valid: is_verified() is False and status() says "changed", without anyone clearing it. Dismissals are
kept by finding, so a changed value brings its finding back.
"""
from __future__ import annotations

import argparse
import copy
import datetime as _dt
import difflib
import hashlib
import html
import json
import os
import re
import sys
import traceback
import unicodedata
import urllib.parse

from . import format as fmt
from . import doifound
from . import evidencehold
from . import ids as idmod
from . import journalabbr
from . import lookup
from . import pageevidence
from . import pdfevidence
from . import preprintrule as rule
from . import secondindex
from ..i18n import N_

# The rules' version. Any change that can make a record that could be marked before unmarkable (a new
# finding, a finding made stricter, a detail confirmed less readily, a tick taken away from a repair
# that a mark relied on) raises RULES: a mark made under earlier rules then reads "earlier-rules" and
# no longer counts until an audit under these rules marks it again. tests/test_references_verify_rules.py
# pins the rule set to this number and fails on a tightening without a raise (review M1, 22 Dec 2026).
# 2: 69b8054 (every printed detail confirmed); 3: 417bf1b and after (the four reviews of 21-22 Dec);
# 4: after e5ec60d (a DOI's suffix compared with an article number or pages in ASCII only: an article
# number that matched the suffix only by Unicode folding, a Kelvin sign for "k", is no longer dropped
# as the publisher's id, so a record without pages can now get "pages-missing"); 5: after f5ad94a (a DOI
# an app found, doifound, blocks the mark until a person confirms it: doi-found-unconfirmed); 6: a paper
# reached only through a preprint whose found DOI nobody confirmed (preprints.held_paper: the record
# {"by": "preprint"} the apps put in its details) blocks the same way, and a row that puts in a year or a
# list of names where there was none is the person's own tick (alone: never safe), cross-app re-check 2.
# 7: audit rules 7; 8: the second index; 9: the second index independent of the registry (review M1-M4);
# 10: the final re-check (23 Dec 2026): an index author list cut short never confirms the authors and
# disagrees with a record holding no more names than it shows (M-A); a preprint's own PubMed/PMC record
# (M-B) and a PubMed citation NLM hasn't reviewed ("as supplied by the publisher") are no second index.
# 11: more sources of evidence (23 Dec 2026, L1-L2): a reference's PDF or the publisher's page that prints a
# detail otherwise holds the mark (pdf-differs, page-differs, pdf-title-case; evidence never confirms), and a
# hold found so travels with the reference (evidencehold); a retraction or expression of concern known from
# Retraction Watch holds it like the registry's; a lone page the registry writes as a range ("305-305") is
# never proposed doubled and holds until a person keeps the record's; rows that only take out a preprint's
# number or change the form of a name's initials are the person's own tick, one that only swaps an
# invisible character never starts ticked; a row the evidence contradicts is the person's own tick.
# 12: each notice a registry, the second index or Retraction Watch's list gives is its own finding (rules 11
# kept one per kind, so a notice set aside could hide another: an erratum set aside hid a retraction listed
# beside it, or the paper's own "Retracted Publication" type; P2 review B2, 24 Dec 2026), and only the index's
# own "Retraction in" stands for that type. And every notice type an index can list is read, case- and
# space-blind, from one table (secondindex.NOTICE_TYPES; P2 fix check, finding 1): rules 11 dropped
# PubMed's "CorrectedandRepublishedIn" and "RetractedandRepublishedIn", and Europe PMC's "Retracted and
# republished in", so a mark of rules 11 may rest on a notice it never saw, set aside or not: every mark of
# rules 11 reads "earlier-rules" until an audit under these rules marks it again.
RULES = 12
MARK_FORMAT = 4               # (1: marks made before every printed detail had to be confirmed; 2: before the registry and a second
                              # index both had to confirm a detail for the mark's "registry" fields (audit rules 8); 3: before that
                              # second index had to be independent of the registry (a copy of its deposit, AGRICOLA's or a preprint
                              # server's own, counted) and every author's given names compared with it (rules 9): none counts)
TOOL = f"labapp verify {RULES}"
USER_AGENT = "labapp-verify/1 (citation audit)"
SEVERITIES = ("error", "warning", "notice")
REGISTRY_MAX_AGE = 24 * 60 * 60   # seconds: a registry answer older than this can't mark a record (audit(max_age=…))
_NONE = object()

# The findings: id -> (severity, English message). The English is the translation key; the apps show
# _(message, **values). Rules (no network) first, then the registry's.
MESSAGES = {
    # what the record lacks
    "type-missing": ("error", N_("No type: styles print only the title and year")),
    "title-missing": ("error", N_("No title")),
    "author-missing": ("error", N_("No authors")),
    "year-missing": ("error", N_("No year")),
    "journal-missing": ("error", N_("A journal article with no journal")),
    "volume-missing": ("error", N_("A journal article with no volume")),
    "volume-missing-advance": ("notice", N_("No volume yet (published online ahead of an issue): check again later")),
    "pages-missing": ("error", N_("A journal article with no pages or article number")),
    "issue-missing": ("notice", N_("No issue; the registry gives {registry}")),
    "book-title-missing": ("error", N_("A chapter with no book title")),
    "publisher-missing": ("warning", N_("No publisher")),
    "version-missing": ("notice", N_("Software with no version")),
    "doi-missing": ("warning", N_("No DOI: nothing to check it against")),
    "no-registry": ("notice", N_("No DOI: a person has to check this one against the source")),
    "doi-malformed": ("error", N_("“{doi}” isn't a DOI")),
    "doi-form": ("warning", N_("The DOI is held as “{stored}”, which prints as it is: the DOI alone is “{doi}”")),
    "preprint-no-identifier": ("error", N_("A preprint with no DOI, address or number: readers can't find it")),
    # what the record holds wrongly
    "author-list-incomplete": ("error", N_("The author list is cut short (“et al.”): the full list has to come from the source")),
    "author-literal-person": ("warning", N_("“{name}” is one person's name stored as a single piece")),
    "publisher-is-journal": ("error", N_("The journal “{name}” is in the publisher field")),
    "publisher-hostname": ("warning", N_("The publisher is a web address: “{name}”")),
    "software-mistyped": ("error", N_("This looks like software but is typed “{type}”")),
    "software-maybe": ("notice", N_("Typed “{type}”, but the title reads like a software package's: is it software?")),
    "article-not-preprint": ("error", N_("Typed as a preprint (“article”) but nothing says it is one: styles print “Preprint at”")),
    "protocol-typed-preprint": ("error", N_("A protocols.io protocol typed as a preprint (“article”): styles print “Preprint at”")),
    "preprint-typed-journal": ("error", N_("A preprint ({server}) typed as a journal article")),
    "kind-mixed": ("warning", N_("Details of a preprint and of its journal paper mixed in one record")),
    "maybe-chapter": ("notice", N_("“{container}” reads like a book: is this a chapter?")),
    "title-doubled": ("error", N_("The title is given twice")),
    "title-lost-capital": ("warning", N_("Lower case where the name is capitalised: {words}")),
    "title-genus-lower-case": ("warning", N_("A genus name in lower case: {words}")),
    "title-genus-not-italic": ("warning", N_("Genus or species names not in italics: {words}")),
    "title-name-case": ("notice", N_("“{name}” may be capitalised only because it starts the title: check how the package writes its name")),
    "title-quote-shape": ("notice", N_("An opening quote mark printed as a closing one")),
    "title-trailing-period": ("notice", N_("The title ends with a full stop: styles add their own")),
    "title-stray-space": ("notice", N_("A stray space inside the title")),
    "short-journal-junk": ("error", N_("The short journal name “{short}” is a code, not the journal's abbreviation")),
    "short-journal-fields-differ": ("warning", N_("Two short journal names that disagree: “{short}” and “{abbreviation}” (which prints depends on the program)")),
    "short-journal-other": ("error", N_("The short journal name “{short}” isn't a short form of “{journal}”")),
    "short-journal-another": ("error", N_("The short journal name “{short}” is the NLM's abbreviation of another journal, {other}; this journal's is “{form}”")),
    "short-journal-list": ("notice", N_("Elsewhere in this list the journal's short name is “{form}”; here it is “{short}”")),
    "short-journal-missing": ("notice", N_("No short journal name: “{form}” is a suggestion")),
    "short-journal-case": ("notice", N_("The short journal name “{short}” has a lower-case word: “{form}” is a suggestion")),
    "odd-characters": ("warning", N_("Invisible or unusual characters")),
    "author-repeated": ("warning", N_("Names repeated in the author list: {names}")),
    "author-collective-list": ("warning", N_("The group “{name}” is followed by {n} more names: check whether they are its members rather than authors")),
    "software-year-version": ("error", N_("The year is {stored}; version {version} was released in {registry}")),
    "doi-other-record": ("error", N_("This DOI's record is another reference in this list, “{other}”: the DOI or address was copied from it")),
    "journal-old-name": ("error", N_("“{name}” is the journal's name before {year}; this paper appeared in “{now}”")),
    "journal-new-name": ("error", N_("“{name}” is the journal's name from {year}; this paper appeared in “{then}”")),
    "journal-case": ("notice", N_("The journal's name isn't capitalised as the journal writes it: “{name}”")),
    "journal-full-missing": ("warning", N_("The journal's full name is missing: “{name}” is an abbreviation")),
    "journal-name-list": ("notice", N_("Elsewhere in this list the journal is “{form}”; here it is “{name}”")),
    "pages-odd": ("warning", N_("Odd pages: “{page}”")),
    "pages-server-number": ("notice", N_("The pages hold the preprint's number: it prints beside the server's name")),
    "pages-open-end": ("warning", N_("Pages with no last page: “{page}”")),
    "issue-odd": ("warning", N_("Odd issue: “{issue}”")),
    # the registry's record
    "registry-not-found": ("error", N_("Neither Crossref nor DataCite knows this DOI")),
    "retracted": ("error", N_("Retracted ({date}): {notice}")),
    "concern": ("warning", N_("An expression of concern ({date}): {notice}")),
    "corrected": ("notice", N_("A correction was published ({date}): {notice}. Check whether it changes these details")),
    "doi-alias": ("notice", N_("The registry gives this DOI as {registry}")),
    "doi-concept": ("error", N_("This DOI is for all versions (now version {latest}); cite version {version}'s own DOI")),
    "doi-other-work": ("error", N_("The DOI's record looks like a different work: check the DOI")),
    "version-differs": ("error", N_("Version {stored}; the DOI's record is version {registry}")),
    "type-differs": ("error", N_("Typed “{stored}”; the registry says “{registry}”")),
    "title-differs": ("error", N_("The title differs from the registry's")),
    "title-case": ("error", N_("Capitals differ from the registry's title: {words}")),
    "title-italics-registry": ("warning", N_("The registry's title has italics the record lacks: {words}")),
    "authors-differ": ("error", N_("The author list differs from the registry's ({stored} names here, {registry} in the registry's): check the whole list against the source")),
    "authors-et-al": ("error", N_("The author list is cut short (“et al.”) after {stored}; the registry lists {registry}")),
    "authors-et-al-short": ("error", N_("The author list is marked as cut short (“et al.”), but the registry lists only {registry}")),
    "author-given": ("warning", N_("Author {n}'s given names: “{stored}”; the registry has “{registry}”")),
    "author-given-missing": ("warning", N_("Author {n} has no given names; the registry has “{registry}”")),
    "author-unsplit": ("warning", N_("Author {n}: the registry gives “{registry}” whole, not which part is the family name: check it against the source")),
    "editors-differ": ("error", N_("The editors are “{stored}”; the registry has “{registry}”")),
    "editor-missing": ("warning", N_("No editors; the registry gives {registry}")),
    "title-short-differs": ("warning", N_("The short title is “{stored}”; the registry's is “{registry}”")),
    "place-differs": ("warning", N_("The place of publication is “{stored}”; the registry says “{registry}”")),
    "edition-differs": ("error", N_("The edition is “{stored}”; the registry says “{registry}”")),
    "isbn-differs": ("warning", N_("The ISBN {stored} isn't one the registry gives ({registry})")),
    "issn-differs": ("notice", N_("The ISSN {stored} isn't one the registry gives ({registry})")),
    "event-differs": ("warning", N_("The event is “{stored}”; the registry says “{registry}”")),
    "date-differs": ("error", N_("The date is {stored}; the registry says {registry}")),
    "audit-failed": ("error", N_("This record couldn't be checked: a detail is held in a form the check can't read; look at the record as stored")),
    "name-unreadable": ("error", N_("Name {n} of the list can't be read as a name (“{entry}”): write it as a name in the record")),
    "compare-failed": ("error", N_("The registry's record couldn't be compared with this one ({error}): nothing was checked against it; look at the record as stored, and audit it again")),
    "doi-found-unconfirmed": ("error", N_("Its DOI ({doi}) was found by an app, not given with the paper or by a person, and nobody has confirmed it is this paper's: confirm the DOI, or take it off")),
    # (the same finding for a paper whose DOI came through a preprint whose own found DOI nobody has
    # confirmed: preprints.held_paper; its words only, the finding is doi-found-unconfirmed)
    "doi-found-via-preprint": ("error", N_("Its DOI ({doi}) is held: it is linked as the published version of the preprint {preprint}, and that link came through the preprint's own DOI, which an app found and nobody has confirmed, so it may be another work's: confirm that preprint's DOI, or this paper's own, first")),
    "author-suffix": ("error", N_("Author {n}: “{stored}”; the registry has “{registry}” (the suffix differs)")),
    "author-family": ("warning", N_("Author {n}: “{stored}”; the registry has “{registry}” (the family name is written with another dash)")),
    "registry-cannot-confirm": ("warning", N_("The two indexes don't both confirm {n, plural, one {# printed detail} other {# printed details}}: a person has to check against the source")),
    # (suggestions only: details that don't print, or capitals in a journal's name)
    "journal-case-registry": ("notice", N_("The registry writes the journal's name “{registry}”")),
    "date-detail-differs": ("notice", N_("The month or day differs from the registry's date, {registry} (only the year prints)")),
    "online-date-differs": ("notice", N_("The online date is {stored}; the registry's is {registry}")),
    "language-differs": ("notice", N_("The language is “{stored}”; the registry says “{registry}”")),
    "abstract-differs": ("notice", N_("The abstract differs from the registry's")),
    "identifier-differs": ("notice", N_("The {label} {stored} isn't the registry's ({registry})")),
    "identifiers-unconfirmed": ("notice", N_("The registry doesn't confirm {n, plural, one {# identifier or address} other {# identifiers or addresses}}: worth a look, they don't hold the mark back")),
    # (review of 23 Dec 2026: a form-only difference is shown, never hidden by a mark; it doesn't hold the mark back (an owner's decision to come))
    "form-only": ("notice", N_("Written in another form than the registry's (“{stored}”, the registry “{registry}”): the same words and numbers; the record's form is the one printed, its markup as formatting")),
    "author-particle": ("warning", N_("Author {n}: “{stored}”; the registry has “{registry}” (a particle lost or moved)")),
    "journal-differs": ("error", N_("The journal is “{stored}”; the registry says “{registry}”")),
    "journal-abbreviated": ("warning", N_("The journal's full name holds an abbreviation (“{stored}”); the registry's name is “{registry}”")),
    "year-online-not-print": ("error", N_("The year is the online year: online {online}, print issue {print}; choose the year the reference prints")),
    "year-print-future": ("warning", N_("The registry's date for the print issue, {date}, hasn't come yet: the issue isn't published, so its year isn't proposed; check the year against the source")),
    "year-differs": ("error", N_("The year is {stored}; the registry says {registry}")),
    "volume-differs": ("error", N_("The volume is “{stored}”; the registry says “{registry}”")),
    "issue-differs": ("error", N_("The issue is “{stored}”; the registry says “{registry}”")),
    "pages-differs": ("error", N_("The pages are “{stored}”; the registry says “{registry}”")),
    "pages-start-only": ("error", N_("Only the first page (“{stored}”); the registry gives “{registry}”")),
    "pages-registry-start-only": ("notice", N_("The registry gives only the first page (“{registry}”); the record has “{stored}”")),
    "publisher-differs": ("notice", N_("The publisher is “{stored}”; the registry says “{registry}”")),
    "preprint-published": ("notice", N_("This preprint has been published: {doi}")),
    # (audit rules 7, 22 Dec 2026: what the indexes alone can't settle)
    "year-dates-differ": ("warning", N_("The registry's own dates give more than one year ({years}): which year the reference prints is for a person to check against the source")),
    "preprint-server-missing": ("error", N_("A preprint with no server named: the reference doesn't say where it was posted ({server})")),
    "preprint-server-differs": ("error", N_("The preprint's server is given as “{stored}”; its DOI is {server}'s")),
    # (audit rules 8: the second index)
    "index-differs": ("error", N_("The two indexes disagree on the {label}: the registry gives {registry}, {index_name} gives {index}")),
    "index-correction": ("warning", N_("{index_name} lists a later notice about this item ({kind}: {reference}): check whether it changes what the reference prints")),
    "preprint-versions-differ": ("warning", N_("The preprint's versions differ in their {what} (version {first}, version {last}): check which version the reference cites")),
    # (rules 11: more sources of evidence. Evidence only disagrees, never confirms: a PDF of the record's own
    # paper and version, a publisher's page of its own DOI)
    "pdf-differs": ("error", N_("The attached PDF prints the {label} otherwise: “{source}”; the record has “{stored}”, the registry “{registry}”")),
    "page-differs": ("error", N_("The publisher's page gives the {label} otherwise: “{source}”; the record has “{stored}”, the registry “{registry}”")),
    "pdf-title-case": ("error", N_("The attached PDF's title has capitals the record's lacks: {words}")),
    "pdf-other-paper": ("notice", N_("The attached PDF may be another paper: it wasn't compared with the record")),
    "pdf-other-version": ("notice", N_("The attached PDF is another version than the record's: it wasn't compared with the record")),
    "page-other-paper": ("notice", N_("The publisher's page found for this reference is another work's: it wasn't compared with the record")),
    "evidence-hold-unreadable": ("error", N_("A hold another check of this reference left can't be read: check the reference against its source, then set this aside")),
    "retracted-watch": ("error", N_("Retraction Watch lists this paper as retracted ({date}): {notice}")),
    "concern-watch": ("warning", N_("Retraction Watch lists an expression of concern about this paper ({date}): {notice}")),
    "pages-registry-doubled": ("notice", N_("The registry writes the one page “{stored}” as a range, “{registry}”: the record's page is kept until a person checks it")),
    # (rules 11, L2: italics from the indexes' own markup: a note and a row only the person ticks)
    "title-italics-index": ("notice", N_("{sources} set words of the title in italics that the record doesn't: {words}")),
}

# Words a finding may list in "detail" (translated one by one)
SIGNS = {"zenodo": N_("a Zenodo DOI, address or publisher"), "cran": N_("a CRAN DOI"), "version": N_("a version"),
         "address": N_("a software address"), "publisher": N_("a software publisher"), "note": N_("a package note"),
         "spaces": N_("spaces inside a number"), "doi": N_("the DOI's own suffix"), "backwards": N_("the last page before the first"),
         "same": N_("the same as the pages"), "words": N_("words in the issue"),
         # (why a DOI's record looks like another item: doi-other-work's detail; audit rules 7)
         "notice": N_("the record is a notice about another item (a correction, erratum or retraction)"),
         "about-other": N_("the record is a review, comment or reply about another item"),
         "yearbook": N_("its journal is a yearbook, abstracts or highlights"),
         "other-journal": N_("another journal"), "other-title": N_("another title"), "other-year": N_("a year far from this one"),
         "other-author": N_("another first author"), "other-place": N_("another volume or pages"),
         "registry-short": N_("the registry's own short name"),
         "nbsp": N_("a no-break space"), "shy": N_("a soft hyphen"), "zero-width": N_("a zero-width character"),
         "hyphen": N_("a Unicode hyphen (U+2010)"), "control": N_("a control character"),
         "given": N_("given names the registry doesn't give"),
         "subtitle": N_("the subtitle the registry gives is missing"),
         "subtitle-unsure": N_("the registry gives a subtitle its title may already end with: check the title against the source"),
         "doi-not-ascii": N_("a character outside plain ASCII, which may look like another or not show: check the DOI against the source"),
         # (form-only's kinds)
         "form-dash": N_("a dash"), "form-quotes": N_("quotation marks"), "form-case": N_("capitals"), "form-end": N_("a full stop at the end"),
         "form-initials": N_("the initials' full stops or spaces"), "form-range": N_("a page range written short"),
         "form-locator": N_("the article number in the page slot"), "form-markup": N_("italics or other markup"),
         "form-spaces": N_("spaces"), "form-characters": N_("a character's form"),
         # (the version an attached PDF is: pdf-other-version's detail; rules 11)
         "version-preprint": N_("a preprint"), "version-manuscript": N_("an accepted manuscript"),
         "version-published": N_("the published paper"),
         # (a hold found earlier by a check of the PDF or the page and carried with the reference)
         "carried": N_("found by an earlier check of the PDF or the page, which this check didn't have"),
         # (a registry title with a formula given as TeX and as MathML: compared as given, proposed once; rules 11)
         "formula-twice": N_("the registry gives a formula twice, as TeX and as its characters: the proposal has it once"),
         # (title-italics-index: sources that set a span otherwise)
         "italics-conflict": N_("the sources set some of these otherwise: those aren't proposed")}

# The registry's status in a report (report["registry"]["status"], its label "label"): "agreed" only
# when no value the registry gives differs and none was set aside; a difference a person kept is
# "differs-kept", never "agreed" (the coordinator's decision of 21 Dec 2026)
# "agreed-noted": no registry finding, but the registry gives a detail otherwise in a note (a
# suggestion: the month of an article cited by its year, a PMID, the capitals of a journal's name):
# every detail it confirms agrees, yet it raised something, so never "agreed" (review F3, 21 Dec 2026)
REGISTRY_STATUS = {"agreed": N_("The registry agrees"), "differs": N_("Differs from the registry"),
                   "differs-kept": N_("Differs from the registry: kept by hand"),
                   "agreed-noted": N_("The registry agrees on what it confirms; it gives some details otherwise (see its notes)"),
                   "not-found": N_("No registry knows the DOI"), "unreachable": N_("The registry couldn't be asked"),
                   "not-asked": N_("The registry wasn't asked"), "no-doi": N_("No DOI")}
REGISTRY_ASKED = ("agreed", "agreed-noted", "differs", "differs-kept")   # (the registry answered with a record and it was compared)

# The registry's notes (suggestions) that say it gives a value otherwise: all of kind "registry" but
# these quiet ones, which touch neither the status nor indexes_agree: "identifiers-unconfirmed" (it
# gives none: nothing raised), "abstract-differs" (an abstract is no citation detail and never
# prints in a reference: the coordinator's decision of 21 Dec 2026) and "form-only" (a detail the
# registry confirms, written in another form: shown, never holding the mark back until the owner
# decides whether forms should: review of 23 Dec 2026)
# Rules 11: the evidence notes (a PDF or page of another paper or version: shown, never holding) and the
# italics the indexes' markup shows (a row the person ticks; it must not stop marking on arrival)
_NOT_A_DIFFERENCE = ("identifiers-unconfirmed", "abstract-differs", "form-only", "pdf-other-paper", "pdf-other-version",
                     "page-other-paper", "title-italics-index")

# Findings that hold the mark back even when set aside: the record (or the check) has to be put right
NEVER_SETTLED = ("audit-failed", "name-unreadable", "compare-failed", "doi-found-unconfirmed", "doi-other-work")
# A DOI an app found (by the record's title, or another identifier's record) that no person has
# confirmed (doifound, review M2 of 22 Dec 2026): never set aside or kept; confirm_found_doi alone
# clears it. Its details that came with it (doifound.came_with) are nobody's: report["checked"]["came_with"].
FOUND_UNCONFIRMED = "doi-found-unconfirmed"
FOUND_VIA_PREPRINT = "doi-found-via-preprint"   # (the words of FOUND_UNCONFIRMED for a paper reached through such a preprint)

# The CSL 1.0.2 name variables (lists of names)
NAME_VARIABLES = ("author", "chair", "collection-editor", "compiler", "composer", "container-author", "contributor", "curator",
                  "director", "editor", "editorial-director", "editor-translator", "executive-producer", "guest", "host",
                  "illustrator", "interviewer", "narrator", "organizer", "original-author", "performer", "producer",
                  "recipient", "reviewed-author", "script-writer", "series-creator", "translator")
_NAME_PARTS = ("family", "given", "literal", "dropping-particle", "non-dropping-particle", "suffix")

# Field names for the repair table and for the details a person has to check
FIELD_LABELS = {"type": N_("Type"), "title": N_("Title"), "author": N_("Authors"), "issued": N_("Year"),
                "available-date": N_("Online date"), "container-title": N_("Journal"), "container-title-short": N_("Short journal name"),
                "volume": N_("Volume"), "issue": N_("Issue"), "page": N_("Pages"), "article-number": N_("Article number"),
                "DOI": N_("DOI"), "publisher": N_("Publisher"), "version": N_("Version"),
                "editor": N_("Editors"), "translator": N_("Translators"), "title-short": N_("Short title"),
                "publisher-place": N_("Place of publication"), "edition": N_("Edition"), "URL": N_("Address (URL)"),
                "accessed": N_("Date accessed"), "ISBN": N_("ISBN"), "ISSN": N_("ISSN"), "PMID": N_("PMID"), "PMCID": N_("PMCID"),
                "collection-title": N_("Series"), "collection-number": N_("Number in the series"), "number": N_("Number"),
                "genre": N_("Kind of work"), "medium": N_("Medium"), "status": N_("Status"), "note": N_("Note"),
                "event-title": N_("Event"), "event-place": N_("Place of the event"), "event-date": N_("Date of the event"),
                "archive": N_("Archive"), "archive_location": N_("Place in the archive"), "original-date": N_("Original date"),
                "original-title": N_("Original title"), "number-of-pages": N_("Number of pages"),
                "number-of-volumes": N_("Number of volumes"), "section": N_("Section"), "chapter-number": N_("Chapter number"),
                "container-author": N_("Author of the book or journal"), "collection-editor": N_("Series editors"),
                "language": N_("Language"), "abstract": N_("Abstract"),
                # (every other CSL field a finding or "Confirm these details" can name)
                "journalAbbreviation": N_("Journal abbreviation"), "shortTitle": N_("Short title"), "license": N_("Licence"),
                "annote": N_("Annotation"), "archive-place": N_("Place of the archive"), "archive_collection": N_("Collection in the archive"),
                "authority": N_("Authority"), "call-number": N_("Call number"), "chair": N_("Chairs"), "compiler": N_("Compilers"),
                "composer": N_("Composers"), "contributor": N_("Contributors"), "curator": N_("Curators"), "dimensions": N_("Dimensions"),
                "director": N_("Directors"), "division": N_("Division"), "editor-translator": N_("Editors and translators"),
                "editorial-director": N_("Editorial directors"), "event": N_("Event"), "executive-producer": N_("Executive producers"),
                "guest": N_("Guests"), "host": N_("Hosts"), "illustrator": N_("Illustrators"), "interviewer": N_("Interviewers"),
                "jurisdiction": N_("Jurisdiction"), "narrator": N_("Narrators"), "organizer": N_("Organisers"),
                "original-author": N_("Original authors"), "original-publisher": N_("Original publisher"),
                "original-publisher-place": N_("Original place of publication"), "page-first": N_("First page"),
                "part-number": N_("Part number"), "part-title": N_("Part title"), "performer": N_("Performers"),
                "printing-number": N_("Printing"), "producer": N_("Producers"), "recipient": N_("Recipients"),
                "references": N_("References"), "reviewed-author": N_("Authors of the reviewed work"),
                "reviewed-genre": N_("Kind of the reviewed work"), "reviewed-title": N_("Title of the reviewed work"), "scale": N_("Scale"),
                "script-writer": N_("Script writers"), "series-creator": N_("Series creators"), "source": N_("Source"),
                "submitted": N_("Date submitted"), "supplement-number": N_("Supplement number"), "volume-title": N_("Volume title"),
                "volume-title-short": N_("Short volume title"), "keyword": N_("Keywords")}
FIELD_ORDER = ("type", "author", "editor", "title", "title-short", "container-title", "container-title-short", "journalAbbreviation", "issued",
               "available-date", "volume", "issue", "page", "article-number", "edition", "publisher", "publisher-place", "version",
               "ISBN", "ISSN", "URL", "accessed", "DOI")

# What a person reading the source settles (approve_by_hand): nothing else can check a record with no DOI,
# or the printed details the DOI's registry doesn't give
HAND_SETTLES = ("doi-missing", "no-registry")
NEEDS_PERSON = "registry-cannot-confirm"

# CSL 1.0.2's variables (the specification's appendix IV) and the item's type, and the CSL JSON fields
# citeproc-js also reads (article-number, journalAbbreviation, shortTitle)
CSL_VARIABLES = (
    # standard
    "abstract", "annote", "archive", "archive_collection", "archive_location", "archive-place", "authority", "call-number",
    "citation-key", "citation-label", "collection-title", "container-title", "container-title-short", "dimensions", "division",
    "DOI", "event", "event-title", "event-place", "genre", "ISBN", "ISSN", "jurisdiction", "keyword", "language", "license",
    "medium", "note", "original-publisher", "original-publisher-place", "original-title", "part-title", "PMCID", "PMID",
    "publisher", "publisher-place", "references", "reviewed-genre", "reviewed-title", "scale", "source", "status", "title",
    "title-short", "URL", "volume-title", "volume-title-short", "year-suffix",
    # numbers
    "chapter-number", "citation-number", "collection-number", "edition", "first-reference-note-number", "issue", "locator",
    "number", "number-of-pages", "number-of-volumes", "page", "page-first", "part-number", "printing-number", "section",
    "supplement-number", "version", "volume",
    # dates
    "accessed", "available-date", "event-date", "issued", "original-date", "submitted",
    # names
    "author", "chair", "collection-editor", "compiler", "composer", "container-author", "contributor", "curator", "director",
    "editor", "editorial-director", "editor-translator", "executive-producer", "guest", "host", "illustrator", "interviewer",
    "narrator", "organizer", "original-author", "performer", "producer", "recipient", "reviewed-author", "script-writer",
    "series-creator", "translator",
    # the item's type, and fields citeproc-js reads besides
    "type", "article-number", "journalAbbreviation", "shortTitle")
# Never printed in a bibliography from the stored record: what a style doesn't print (an abstract, keywords),
# and what the processor makes or takes from the citation, never from the record (a citation's number,
# label, locator, year suffix, note number; the record's own key)
NEVER_PRINTED = ("abstract", "keyword", "citation-key", "citation-label", "citation-number", "first-reference-note-number",
                 "locator", "year-suffix")
_NAME_FIELDS = ("author", "chair", "collection-editor", "compiler", "composer", "container-author", "contributor", "curator",
                "director", "editor", "editorial-director", "editor-translator", "executive-producer", "guest", "host",
                "illustrator", "interviewer", "narrator", "organizer", "original-author", "performer", "producer", "recipient",
                "reviewed-author", "script-writer", "series-creator", "translator")

# Everything a style may print: the fingerprint covers these (a version's list never changes). Version 2
# (21 Dec 2026): every CSL variable but NEVER_PRINTED; version 1 was a shorter hand-kept list.
FINGERPRINT_VERSION = 2
FINGERPRINT_FIELDS = {1: (
    "type", "title", "title-short", "author", "editor", "translator", "container-author", "collection-editor",
    "issued", "original-date", "available-date", "accessed", "event-date",
    "container-title", "container-title-short", "collection-title", "collection-number",
    "volume", "issue", "number", "page", "article-number", "number-of-pages", "number-of-volumes", "edition", "version",
    "genre", "medium", "status", "publisher", "publisher-place", "event-title", "event", "event-place",
    "DOI", "URL", "ISBN", "PMID", "PMCID", "note"),
    2: tuple(sorted(set(CSL_VARIABLES) - set(NEVER_PRINTED)))}
_DATES = ("issued", "original-date", "available-date", "accessed", "event-date", "submitted")
_TEXTUAL = ("volume", "issue", "number", "page", "article-number", "number-of-pages", "number-of-volumes", "edition",
            "version", "collection-number", "PMID", "chapter-number", "page-first", "part-number", "printing-number", "section",
            "supplement-number")

# What the verified mark covers. Every fingerprinted detail the record holds has to be confirmed, against
# the registry's own value or by a person, except these, which are compared with the registry where it
# has them and said as notices (suggestions) that never hold the mark back:
#   - details that say nothing a reader is told about the work: the online date (available-date), the
#     language (it settles title capitals in some processors, not the words), where the record was found
#     (source), the person's own note (annote), a library's call number, a copyright line (license)
#   - a periodical article's publisher and its place (styles print a journal article's journal)
#   - the month and day of a work cited by its year (only the year prints), except DATE_TYPES
NOT_CONFIRMED = ("available-date", "language", "source", "annote", "call-number", "license")
# (license: a copyright or licence line ("2019 The Author(s)", "CC BY 4.0"), which no reference style
# prints. Zotero's rights, libraryCatalog and extra, and other programs' copyright fields, are not CSL
# variables: never fingerprinted, never asked about.)
# Identifiers: a way to find the work, not a detail of the citation. Compared where the registry
# gives them; when it doesn't, or gives others, a suggestion that never holds the mark back.
IDENTIFIERS = ("PMID", "PMCID", "ISSN")
# The person's own facts, which no registry can know: never compared, never a finding.
OWN_FACTS = ("accessed",)
# The types whose reference prints its address (with "chapter" when it has a URL and no DOI): only
# for these must a stored URL be confirmed; elsewhere (a journal article with a DOI…) it is a
# suggestion when the registry doesn't give it.
URL_PRINTED_TYPES = ("webpage", "post", "post-weblog", "software", "report", "dataset", "article-magazine", "article-newspaper")
PERIODICAL_TYPES = ("article-journal", "article-magazine", "article-newspaper", "review", "review-book", "periodical")
PERIODICAL_UNPRINTED = ("publisher", "publisher-place", "original-publisher", "original-publisher-place")
DATE_TYPES = ("article-newspaper", "article-magazine", "post", "post-weblog", "webpage", "broadcast", "speech", "interview",
              "personal_communication", "event", "performance", "hearing")

# Journals renamed: (earlier names, the later name, its abbreviation, the year the later name began)
RENAMED_JOURNALS = (
    (("Der Züchter", "Züchter", "Züchter Genet. Breed. Res.", "Zuchter"), "Theoretical and Applied Genetics", "Theor. Appl. Genet.", 1968),   # i18n-ignore (names)
    (("Die Naturwissenschaften", "Naturwissenschaften"), "The Science of Nature", "Sci. Nat.", 2015),   # i18n-ignore (names)
)

# Types and what each needs
JOURNAL_TYPES = ("article-journal",)
PROTOCOL_DOI = "10.17504/"   # (protocols.io's DOIs)
DOI_EXPECTED = ("article-journal", "article", "paper-conference", "chapter")
NO_AUTHOR_OK = ("book", "report", "software", "dataset", "webpage", "post-weblog", "standard", "legislation", "legal_case")
# (DataCite's types: lookup.datacite_type, capture's own reading, never a second map here)
_VAGUE_REGISTRY_TYPES = ("other", "component", "Text", "Other")
# Audit rules 7 (22 Dec 2026), from a measured comparison of a real library against an independent check:
# Crossref's types of a part of a book (its deposit lists the series first, the book last)
_CROSSREF_PARTS = ("book-chapter", "book-section", "book-part", "reference-entry")
# Crossref relations that make a DOI's record about another work (a review of it, a comment on it…)
OTHER_WORK_RELATIONS = ("is-review-of", "is-comment-on", "is-reply-to", "is-supplement-to")
# A title that says the record is about another item: a commentary, a review of it, an abstract of it
_ABOUT_OTHER_TITLE = re.compile(r"^\s*(?:commentary\b|a\s+commentary\b|review\s+of\b|book\s+review\b|(?:meeting\s+|conference\s+)?abstracts?\b(?!\s*[a-z])|"
                                r"highlights?\s+(?:of|from)\b|recommendation\s+of\b)", re.I)
# A container that reprints or reviews other journals' papers (a yearbook's record copies the paper's title)
_OTHER_WORK_CONTAINER = re.compile(r"\b(?:year\s?books?|abstracts|highlights|faculty\s+opinions|f1000(?:prime)?|recommended\s+reading)\b", re.I)
# Words commonly set in italics that no index carries markup for ("de novo", "in vitro"): a title holding one
# can't be confirmed as it prints by the indexes alone
_ITALIC_PHRASE = re.compile(r"\b(?:de\s+novo|in\s+(?:vitro|vivo|situ|silico|planta|utero|toto|vacuo)|ex\s+(?:vivo|situ)|a\s+priori|"
                            r"a\s+posteriori|per\s+se|sensu\s+(?:lato|stricto))\b", re.I)
_ELEMENTS = ("He", "Li", "Be", "Ne", "Na", "Mg", "Al", "Si", "Cl", "Ar", "Ca", "Mn", "Fe", "Co", "Ni", "Cu", "Zn", "Se", "Br",
             "Mo", "Cd", "Hg", "Pb", "H", "B", "C", "N", "O", "F", "P", "S", "K", "I")
_FORMULA = re.compile(r"^(?=[A-Za-z]*\d)(?:(?:" + "|".join(_ELEMENTS) + r")\d*){2,}$|^C\d$")   # (a number in it: a subscript; "NIH", "SNP" none)
# A function word glued to the next word ("forBramblecap"), or markup glued to a word ("of<i>de novo</i>whole")
_GLUED = re.compile(r"\b(?:for|of|in|on|and|the|to|with|by|from|into|at|as|via|an?)(?=[A-Z][a-z])|[A-Za-z]<(?:i|b|sup|sub|sc)>|</(?:i|b|sup|sub|sc)>[A-Za-z]")
# A particle that belongs to the family name, left at the end of the given names ("Ada Quill Di" + "Vantoro")
# (after another given name: "Al" or "De" alone is a given name)
_TRAILING_PARTICLE = re.compile(r"\S\s+(?:di|de|da|del|della|dos|das|du|van|von|der|den|ter|ten|zu)\.?$", re.I)

_TAG = re.compile(r"<[^>]+>")
# Characters that print as nothing, or as something other than they seem (odd-characters)
_ODD_CHARS = {"\u00a0": "nbsp", "\u202f": "nbsp", "\u2007": "nbsp", "\u00ad": "shy", "\u200b": "zero-width",
              "\u200c": "zero-width", "\u200d": "zero-width", "\u2060": "zero-width", "\ufeff": "zero-width",
              "\u2010": "hyphen", "\u2011": "hyphen"}
_CONTROL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
_INVISIBLE = re.compile("[\u00ad\u200b\u200c\u200d\u2060\ufeff]")
_DASHES = "\u2010\u2011\u2012\u2013\u2014\u2015\u2212"
_QUOTE_MAP = str.maketrans({"\u2018": "'", "\u2019": "'", "\u201a": "'", "\u201b": "'", "\u2032": "'", "`": "'", "\u00b4": "'",
                            "\u201c": "'", "\u201d": "'", "\u201e": "'", "\u201f": "'", '"': "'", "\u00a0": " "})
_SMALL = {"a", "an", "the", "of", "and", "or", "in", "on", "at", "to", "for", "by", "with", "from", "as", "into", "via", "vs",
          "de", "la", "le", "du", "des", "und", "für", "fur", "der", "die", "das", "et", "y", "e", "per"}
_LATIN_PHRASE = {"vitro", "vivo", "situ", "novo", "initio", "silico", "planta", "utero", "toto", "vacuo", "al", "etc", "priori",
                 "posteriori", "versus", "ovo", "sensu", "lato", "stricto", "facto", "hoc", "se", "bona", "fide", "mutatis"}
_GENUS_SUFFIX = re.compile(r"(?:coccus|bacter|bacterium|bacillus|monas|myces|opsis|vibrio|spora|phthora|cystis|thrix|plasma|ella)$")
_GENUS_SUFFIX_LOWER = re.compile(r"(?:coccus|bacter|bacterium|bacillus|monas|myces|opsis|vibrio|phthora)$")
_EPITHET_END = re.compile(r"(?:a|ae|i|ii|us|um|is|ans|ens|ix|ex|er|or|os|ensis|oides)$")
_RANKS = ("sp", "spp", "subsp", "ssp", "var", "cv", "pv", "f")
_PLACE_PREFIX = {"new", "north", "south", "east", "west", "san", "santa", "los", "las"}


# Text helpers ---------------------------------------------------------------------------------

def _nfc(v):
    if isinstance(v, str):
        return unicodedata.normalize("NFC", v)
    if isinstance(v, list):
        return [_nfc(x) for x in v]
    if isinstance(v, dict):
        return {k: _nfc(x) for k, x in v.items() if x not in (None, "", [], {})}
    return v


def _plain(s) -> str:
    """Rich text as plain text: tags out, entities read, every run of spaces one space."""
    s = s[0] if isinstance(s, list) and s else s
    t = html.unescape(_TAG.sub("", str(s or "")))
    return re.sub(r"\s+", " ", t.replace("\u00a0", " ")).strip()


def _fold(s) -> str:
    """For comparing names: accents and case off, letters and digits only."""
    s = unicodedata.normalize("NFKD", str(s or "")).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", "", s)


def _title_key(s) -> str:
    """A title as compared: plain, quotes and dashes in one form, no space around a dash, invisible
    characters out (the rule "odd-characters" reports them)."""
    t = unicodedata.normalize("NFC", _plain(s)).translate(_QUOTE_MAP)
    t = re.sub(_INVISIBLE, "", t)
    t = re.sub(f"[{_DASHES}]", "-", t)
    t = re.sub(r"\s*-\s*", "-", t)
    t = re.sub(r"([(\[])\s+", r"\1", t)
    t = re.sub(r"\s+([)\],;:])", r"\1", t)
    return re.sub(r"\s+", " ", t).strip()


def _first(v) -> str:
    if isinstance(v, list):
        return str(v[0]) if v else ""
    return str(v or "")


def _canon(obj) -> str:
    return json.dumps(obj, sort_keys=True, ensure_ascii=False, separators=(",", ":"), default=str)


def _int(v):
    try:
        return int(str(v).strip())
    except (TypeError, ValueError):
        return v


def _year(parts) -> int | None:
    if not parts:
        return None
    try:
        return int(parts[0])
    except (TypeError, ValueError):
        return None


def _date_of(csl: dict, field: str = "issued") -> list | None:
    v = (csl or {}).get(field)
    if isinstance(v, dict):
        dp = v.get("date-parts")
        if isinstance(dp, list) and dp and isinstance(dp[0], list) and dp[0]:
            out = [_int(p) for p in dp[0] if p not in (None, "")]
            return out if out and isinstance(out[0], int) else None
        y = fmt.year_of({"issued": v})
        return [y] if y else None
    return None


def _norm_num(v) -> str:
    """A volume, issue or page as compared: dashes one form, no spaces, no "Vol." in front, "/" as "-"."""
    s = str(v if v is not None else "").strip()
    s = re.sub(f"[{_DASHES}]", "-", s)
    s = re.sub(r"^(?:vol(?:ume)?|no|issue|pp?)\.?\s*", "", s, flags=re.I)
    s = s.replace("/", "-")
    return idmod.ascii_lower(re.sub(r"\s+", "", s))   # (ASCII letters only: the Kelvin sign is no "k")


def _pages(v) -> tuple[str, str]:
    """(first, last) of a page range, the last written out in full ("1201-09" -> 1201, 1209;
    "12.7.1-20" -> 12.7.1, 12.7.20)."""
    s = _norm_num(v)
    if not s:
        return "", ""
    m = re.match(r"^([^-]+)-(.+)$", s)
    if not m:
        return s, ""
    a, b = m.group(1), m.group(2)
    if a.isdigit() and b.isdigit() and len(b) < len(a):
        b = a[: len(a) - len(b)] + b
    elif "." in a and b.isdigit() and "." not in b:
        b = a.rsplit(".", 1)[0] + "." + b
    else:
        pa, pb = re.match(r"^([a-z]*)(\d+)$", a), re.match(r"^(\d+)$", b)
        if pa and pb and pa.group(1):
            num = pa.group(2)
            b = pa.group(1) + (num[: len(num) - len(b)] + b if len(b) < len(num) else b)
    return a, b


def _doubled_page(v) -> str:
    """The one page a range whose two ends are the same page writes ("305-305", "e12-e12": "305", "e12"),
    else "" (rules 11: no repair ever writes a lone page as a range)."""
    s = str(v or "").strip()
    a, b = _pages(s)
    if a and b and a == b:
        return re.split(f"\\s*[-{_DASHES}]\\s*", s, maxsplit=1)[0].strip()
    return ""


def _wordlist():
    from .. import spelling
    try:
        return spelling.wordlist()
    except OSError:
        return None


def _entries(word: str) -> list:
    wl = _wordlist()
    return [w for w, _s, _r in wl.by_low.get(word.lower(), ())] if wl is not None else []


def _english(word: str) -> bool:
    """A word the English word list has in any case."""
    return bool(_entries(word.replace("’", "'")))


def _capital_only(word: str) -> str:
    """The word as the word list writes it when it has it only with capitals (California, DNA), else ""."""
    forms = _entries(word)
    if forms and not any(f.islower() for f in forms):
        caps = [f for f in forms if f.lower() == word.lower() and "'" not in f]
        return caps[0] if caps else ""
    return ""


# The fingerprint ----------------------------------------------------------------------------

def _canon_value(field: str, v):
    if field in _DATES and isinstance(v, dict):
        out = {}
        for k, x in v.items():
            if k == "date-parts" and isinstance(x, list):
                out[k] = [[_int(p) for p in part] if isinstance(part, list) else part for part in x]
            elif x not in (None, "", [], {}):
                out[k] = _nfc(x)
        return out
    if field in _TEXTUAL and isinstance(v, (int, float)) and not isinstance(v, bool):
        return str(int(v)) if float(v).is_integer() else str(v)
    return _nfc(v)


def fingerprint(csl: dict, version: int = FINGERPRINT_VERSION) -> str:
    """A hash of every detail a style may print ("v1:<32 hex>"). Numbers kept as text and years as
    numbers count alike ("23" and 23), and Unicode in one form; any other change changes it."""
    fields = FINGERPRINT_FIELDS[version]
    data = {f: _canon_value(f, csl[f]) for f in fields if (csl or {}).get(f) not in (None, "", [], {})}
    return f"v{version}:" + hashlib.sha256(_canon(data).encode("utf-8")).hexdigest()[:32]


# Records: a library's reference or a document's copy -----------------------------------------

def is_library_ref(record: dict) -> bool:
    return isinstance(record, dict) and isinstance(record.get("csl"), dict)


def csl_of(record: dict) -> dict:
    """The CSL item a record holds (a document's copy without its key and its "_" fields); {} for
    something that isn't a record (its audit says so, audit-failed: review F8, 21 Dec 2026)."""
    if not isinstance(record, dict):
        return {}
    if is_library_ref(record):
        return record["csl"]
    return {k: v for k, v in record.items() if k != "id" and not str(k).startswith("_")}


def key_of(record: dict) -> str:
    record = record if isinstance(record, dict) else {}
    return str(record.get("key") or "") if is_library_ref(record) else str(record.get("id") or "")


def state_of(record: dict) -> dict:
    """{"mark": … | None, "dismissed": [...]} (a copy)."""
    record = record if isinstance(record, dict) else {}
    raw = ((record.get("health") or {}).get("verify") if is_library_ref(record) else record.get("_verify")) or {}
    if not isinstance(raw, dict):
        raw = {}
    mark = raw.get("mark") if isinstance(raw.get("mark"), dict) else None
    dismissed = [d for d in raw.get("dismissed") or [] if isinstance(d, dict) and d.get("sig")]
    return copy.deepcopy({"mark": mark, "dismissed": dismissed})


def with_state(record: dict, state: dict) -> dict:
    """A copy of the record carrying this state (an empty one taken out)."""
    out = copy.deepcopy(record or {})
    keep = {}
    if state.get("mark"):
        keep["mark"] = copy.deepcopy(state["mark"])
    if state.get("dismissed"):
        keep["dismissed"] = copy.deepcopy(state["dismissed"])
    if is_library_ref(out):
        health = dict(out.get("health") or {})
        if keep:
            health["verify"] = keep
        else:
            health.pop("verify", None)
        out["health"] = health
    elif keep:
        out["_verify"] = keep
    else:
        out.pop("_verify", None)
    return out


def with_csl(record: dict, csl: dict) -> dict:
    """A copy of the record holding this CSL (a document's copy keeps its key and "_" fields)."""
    out = copy.deepcopy(record or {})
    if is_library_ref(out):
        out["csl"] = fmt.clean_csl(csl)
        return out
    kept = {k: v for k, v in out.items() if k == "id" or str(k).startswith("_")}
    return {**{k: copy.deepcopy(v) for k, v in csl.items() if v not in (None, "", [], {})}, **kept}


# A record's mark (status()): only "verified" counts as verified
MARK_STATUS = {"verified": N_("Verified"),
               "changed": N_("Verified, but its details have changed since: audit it again"),
               "earlier-rules": N_("Verified under earlier rules: audit it again"),
               "doi-unconfirmed": N_("Marked verified, but its DOI was found by an app and nobody has confirmed it: not verified until a person confirms the DOI"),
               "evidence-held": N_("Marked verified, but a check of its PDF or the publisher's page found a detail printed otherwise: not verified until that is settled"),
               "unverified": N_("Not verified")}


def _mark_rules(mark: dict) -> int | None:
    """The rules' version a mark was made under, from its "tool" ("labapp verify 2"); None when it
    doesn't say."""
    m = re.fullmatch(r"labapp verify (\d+)", str(mark.get("tool") or "").strip())
    return int(m.group(1)) if m else None


def _fingerprint_version(fp) -> int | None:
    m = re.match(r"^v(\d+):", str(fp or ""))
    return int(m.group(1)) if m else None


# The findings that name one notice about the work (a registry's, the second index's, Retraction Watch's):
# each its own finding (_merge), and the ones rules 12 changed (RULES)
NOTICE_IDS = ("retracted", "concern", "corrected", "retracted-watch", "concern-watch", "index-correction")


def _earlier_rules(mark: dict) -> bool:
    """Whether a mark was made under earlier rules than these (an earlier format or rules, no tool
    recorded, a fingerprint of an earlier version): it no longer counts (review of 22 Dec 2026)."""
    v = mark.get("v")
    rules = _mark_rules(mark)
    fpv = _fingerprint_version(mark.get("fingerprint"))
    return (v is None or (isinstance(v, int) and not isinstance(v, bool) and v < MARK_FORMAT) or rules is None
            or rules < RULES or (fpv is not None and fpv < FINGERPRINT_VERSION))


def status(record: dict) -> str:
    """"verified", "changed" (verified, but its details have changed since), "earlier-rules" (verified
    under earlier rules: no longer counts), "doi-unconfirmed" (marked, but its DOI was found by an app
    and no person has confirmed it: doifound), "evidence-held" (marked, but it carries a hold a check of
    its PDF or page found and nobody set aside: evidencehold, rules 11) or "unverified" (MARK_STATUS).
    Only "verified" is verified."""
    mark = state_of(record)["mark"]
    if not mark:
        return "unverified"
    if doifound.unconfirmed(record):
        return "doi-unconfirmed"
    if _open_holds(record):
        return "evidence-held"
    if _earlier_rules(mark):
        return "earlier-rules"
    if mark.get("v") != MARK_FORMAT:
        return "unverified"   # (a later format, which this code can't read)
    fp = str(mark.get("fingerprint") or "")
    version = _fingerprint_version(fp) or 0
    if version not in FINGERPRINT_FIELDS:
        return "changed"
    return "verified" if fingerprint(csl_of(record), version) == fp else "changed"


def is_verified(record: dict) -> bool:
    return status(record) == "verified"


# Registry records ---------------------------------------------------------------------------

def _dp(obj) -> list | None:
    parts = ((obj or {}).get("date-parts") or [[None]])[0] if isinstance(obj, dict) else None
    if not parts or parts[0] in (None, ""):
        return None
    out = [_int(p) for p in parts if p not in (None, "")]
    return out if isinstance(out[0], int) else None


def _rels(raw: dict, keys) -> dict:
    out = {}
    for k in keys:
        out[k] = [idmod.norm_doi(r["id"]) for r in (raw.get(k) or []) if isinstance(r, dict) and r.get("id-type") == "doi" and r.get("id")]
    return out


def _empty_registry(source: str, doi: str) -> dict:
    return {"source": source, "doi": idmod.norm_doi(doi), "type": "", "registry_type": "", "title": "", "subtitle": "",
            "author": [], "container": "", "container_short": [], "volume": "", "issue": "", "page": "", "article_number": "",
            "date_print": None, "date_online": None, "date_issued": None, "date_posted": None, "date_created": None, "issn": [], "publisher": "",
            "version": "", "relations": {"is-preprint-of": [], "has-preprint": [], "is-version-of": [], "has-version": []},
            "concept": False, "updates": [],
            # (what else the registry says, to confirm every detail a style prints: lists empty and
            # strings "" when it says nothing)
            "title_short": [], "editor": [], "translator": [], "publisher_place": "", "edition": "", "isbn": [], "urls": [],
            "language": "", "abstract": "", "event": {}, "author_unsure": [], "date_cited": None, "fetched": None,
            "pmid": "", "pmcid": "",
            # (audit rules 7, 22 Dec 2026: a chapter's series apart from its book; what says this DOI's record
            # is a notice, review or comment about another work; the journal issue's own date, and Crossref's
            # "published", for the year the registry's dates agree on)
            "series": "", "update_to": [], "about_other": [], "date_issue": None, "date_published": None}


def _crossref_people(people) -> list:
    out = []
    for a in people or []:
        if not isinstance(a, dict):
            continue
        if a.get("family"):
            p = {"family": a["family"]}
            for k in ("given", "suffix", "non-dropping-particle", "dropping-particle"):
                if a.get(k):
                    p[k] = a[k]
            out.append(p)
        elif a.get("name"):
            out.append({"literal": a["name"]})
    return out


def from_crossref(msg: dict) -> dict:
    """Crossref's works record (its "message", or the whole answer) as a registry record. Its type and
    the date it is cited by are capture's own (lookup.crossref_type, lookup.crossref_cited)."""
    if isinstance(msg.get("message"), dict):
        msg = msg["message"]
    out = _empty_registry("crossref", msg.get("DOI") or "")
    ctype = str(msg.get("type") or "")
    out["registry_type"] = ctype
    out["type"] = lookup.crossref_type(msg)
    out["title"] = re.sub(r"\s+", " ", _first(msg.get("title"))).strip()
    out["subtitle"] = re.sub(r"\s+", " ", _first(msg.get("subtitle"))).strip()
    out["author"] = _crossref_people(msg.get("author"))
    out["editor"] = _crossref_people(msg.get("editor"))
    out["translator"] = _crossref_people(msg.get("translator"))
    shorts = msg.get("short-title") or []
    out["title_short"] = [str(s) for s in (shorts if isinstance(shorts, list) else [shorts]) if s]
    out["publisher_place"] = str(msg.get("publisher-location") or "")
    out["edition"] = str(msg.get("edition-number") or "")
    isbn = msg.get("ISBN") or []
    out["isbn"] = [str(x) for x in (isbn if isinstance(isbn, list) else [isbn]) if x]
    isbn_types = [t.get("value") for t in msg.get("isbn-type") or [] if isinstance(t, dict) and t.get("value")]
    out["isbn"] += [str(x) for x in isbn_types if str(x) not in out["isbn"]]
    resource = ((msg.get("resource") or {}).get("primary") or {}).get("URL") if isinstance(msg.get("resource"), dict) else None
    out["urls"] = [u for u in (str(msg.get("URL") or ""), str(resource or "")) if u]
    out["language"] = str(msg.get("language") or "")
    out["abstract"] = str(msg.get("abstract") or "")
    ev = msg.get("event") if isinstance(msg.get("event"), dict) else {}
    out["event"] = {k: str(ev[k]) for k in ("name", "location") if ev.get(k)}
    cited = lookup.crossref_cited(msg)
    out["date_cited"] = _dp({"date-parts": cited["date"]}) if cited["date"] else None
    out["container"] = re.sub(r"\s+", " ", html.unescape(_first(msg.get("container-title")))).strip()
    containers = [re.sub(r"\s+", " ", html.unescape(str(c))).strip() for c in (msg.get("container-title") or []) if str(c or "").strip()] \
        if isinstance(msg.get("container-title"), list) else []
    out["year_dates"] = cited.get("years")
    if ctype in _CROSSREF_PARTS and len(containers) > 1:
        # (a chapter's deposit often lists the series and the book: "Methods in Molecular Biology",
        # "Chromothripsis", the series first. The book is taken as the last, the series the rest; a chapter
        # is never confirmed by the registry alone and its book's row never starts ticked: audit rules 7)
        out["container"], out["series"] = containers[-1], "; ".join(containers[:-1])
        out["containers"] = containers
    if not out["container"] and ctype == "posted-content":
        inst = _first([i.get("name") for i in msg.get("institution") or [] if isinstance(i, dict)])
        out["container"] = inst or str(msg.get("group-title") or "")
    shorts = msg.get("short-container-title") or []
    out["container_short"] = [str(s) for s in (shorts if isinstance(shorts, list) else [shorts]) if s]
    for src, dst in (("volume", "volume"), ("issue", "issue"), ("page", "page"), ("article-number", "article_number")):
        if msg.get(src) not in (None, ""):
            out[dst] = str(msg[src])
    # (the dates as capture reads them: lookup.crossref_dates, so the audit and Add by DOI agree on
    # which is the print volume's year and which the online one)
    dates = lookup.crossref_dates(msg)
    out["date_print"] = _dp({"date-parts": dates["print"]}) if dates["print"] else None
    out["date_online"] = _dp({"date-parts": dates["online"]}) if dates["online"] else None
    out["date_issued"] = (_dp({"date-parts": dates["issued"]}) if dates["issued"] else None) or _dp(msg.get("published"))
    out["date_posted"] = _dp(msg.get("posted"))
    out["date_created"] = _dp(msg.get("created"))   # (when the DOI was registered: a date after it is a re-issue's)
    issn = msg.get("ISSN") or []
    out["issn"] = journalabbr.issns(issn)
    out["publisher"] = str(msg.get("publisher") or "")
    out["relations"] = _rels(msg.get("relation") or {}, ("is-preprint-of", "has-preprint", "is-version-of", "has-version"))
    rel = msg.get("relation") if isinstance(msg.get("relation"), dict) else {}
    out["about_other"] = sorted(k for k in OTHER_WORK_RELATIONS if rel.get(k))   # (a review, comment or reply about another work)
    for u in msg.get("updated-by") or []:
        if isinstance(u, dict):
            out["updates"].append({"type": idmod.ascii_lower(str(u.get("type") or "")).replace("_", "-"), "doi": idmod.norm_doi(u.get("DOI")),
                                   "date": "-".join(str(p) for p in (_dp(u.get("updated")) or []))})
    # (this DOI's record IS a notice about another work: Crossref's "update-to", an erratum's of the paper
    # it corrects; read as well as "updated-by" (audit rules 7, 22 Dec 2026: an erratum's DOI was confirmed
    # and marked with the erratum's pages))
    for u in msg.get("update-to") or []:
        if isinstance(u, dict):
            out["update_to"].append({"type": idmod.ascii_lower(str(u.get("type") or "")).replace("_", "-"), "doi": idmod.norm_doi(u.get("DOI"))})
    issue = msg.get("journal-issue") if isinstance(msg.get("journal-issue"), dict) else {}
    out["date_issue"] = _dp(issue.get("published-print")) or _dp(issue.get("published-online"))
    out["date_published"] = _dp(msg.get("published"))
    return out


def from_datacite(data: dict) -> dict:
    """DataCite's /dois record (the whole answer, its "data", or its "attributes") as a registry record:
    its type, date and names read as capture reads them (lookup.datacite_type, datacite_date,
    datacite_person: a name DataCite gives whole is kept whole and listed in "author_unsure")."""
    if isinstance(data.get("data"), dict):
        data = data["data"]
    a = data.get("attributes") if isinstance(data.get("attributes"), dict) else data
    out = _empty_registry("datacite", a.get("doi") or data.get("id") or "")
    types = a.get("types") or {}
    out["registry_type"] = str(types.get("resourceTypeGeneral") or "")
    out["type"] = lookup.datacite_type(a)
    titles = [t for t in a.get("titles") or [] if isinstance(t, dict)]
    main = next((t for t in titles if not t.get("titleType")), titles[0] if titles else {})
    out["title"] = re.sub(r"\s+", " ", str(main.get("title") or "")).strip()
    sub = next((t for t in titles if t.get("titleType") == "Subtitle"), None)
    out["subtitle"] = str((sub or {}).get("title") or "")
    people, unsure = [], []
    for c in a.get("creators") or []:
        p, sure = lookup.datacite_person(c)
        if p:
            if not sure:
                unsure.append(len(people))
            people.append(p)
    out["author"], out["author_unsure"] = people, unsure
    out["editor"] = [p for p in (lookup.datacite_person(c)[0] for c in a.get("contributors") or []
                                 if isinstance(c, dict) and c.get("contributorType") == "Editor") if p]
    pub = a.get("publisher")
    out["publisher"] = str((pub or {}).get("name") if isinstance(pub, dict) else (pub or ""))
    cont = a.get("container") or {}
    out["container"] = str(cont.get("title") or "") if isinstance(cont, dict) else ""
    parts = lookup.datacite_date(a)
    out["date_issued"] = parts
    out["date_cited"] = parts
    out["version"] = str(a.get("version") or "")
    out["urls"] = [str(a["url"])] if a.get("url") else []
    out["language"] = str(a.get("language") or "")
    descs = [d for d in a.get("descriptions") or [] if isinstance(d, dict) and d.get("descriptionType") == "Abstract"]
    out["abstract"] = str((descs[0] if descs else {}).get("description") or "")
    out["isbn"] = [str(i.get("identifier")) for i in a.get("identifiers") or []
                   if isinstance(i, dict) and str(i.get("identifierType") or "").upper() == "ISBN" and i.get("identifier")]
    rel = {"is-preprint-of": [], "has-preprint": [], "is-version-of": [], "has-version": []}
    names = {"IsVersionOf": "is-version-of", "HasVersion": "has-version", "IsPreprintOf": "is-preprint-of", "HasPreprint": "has-preprint"}
    for r in a.get("relatedIdentifiers") or []:
        if isinstance(r, dict) and r.get("relationType") in names and str(r.get("relatedIdentifierType") or "").upper() == "DOI":
            rel[names[r["relationType"]]].append(idmod.norm_doi(r.get("relatedIdentifier")))
    out["relations"] = rel
    out["concept"] = bool(rel["has-version"]) and not rel["is-version-of"]
    return out


def from_csl(csl: dict, source: str = "csl") -> dict:
    """A CSL record (as lookup's capture makes it: "issued" the volume's date, the online date as
    "available-date") as a registry record."""
    out = _empty_registry(source, csl.get("DOI") or "")
    out["type"] = str(csl.get("type") or "")
    out["registry_type"] = out["type"]
    out["title"] = str(csl.get("title") or "")
    out["author"] = [p for p in csl.get("author") or [] if isinstance(p, dict)]
    out["container"] = _first(csl.get("container-title"))
    short = csl.get("container-title-short")
    out["container_short"] = [str(s) for s in (short if isinstance(short, list) else [short]) if s]
    for src, dst in (("volume", "volume"), ("issue", "issue"), ("page", "page"), ("article-number", "article_number")):
        if csl.get(src) not in (None, ""):
            out[dst] = str(csl[src])
    issued, online = _date_of(csl, "issued"), _date_of(csl, "available-date")
    out["date_issued"] = issued
    out["date_cited"] = issued
    out["date_online"] = online
    if issued and (online or out["volume"]):
        out["date_print"] = issued
    out["issn"] = journalabbr.issns(csl.get("ISSN"))
    out["publisher"] = str(csl.get("publisher") or "")
    out["version"] = str(csl.get("version") or "")
    out["urls"] = [str(csl["URL"])] if csl.get("URL") else []
    out["pmid"] = str(csl.get("PMID") or "")
    out["pmcid"] = str(csl.get("PMCID") or "")
    return out


def normalise(raw) -> dict | None:
    """A registry record from whatever a fetcher returned: Crossref's works record, DataCite's
    record, CSL, or one already normalised."""
    out = _normalise(raw)
    if out and isinstance(out.get("container"), str):
        out["container"] = _no_trademark(out["container"])
    return out


def _no_trademark(name: str) -> str:
    # (a trademark sign in a journal's name, "PhytoFrontiers™", "Phytopathology®": never printed)
    return re.sub(r"\s*[™®]", "", name).strip()


def _normalise(raw) -> dict | None:
    if isinstance(raw, lookup.RegistryRecord):
        return from_registry_record(raw)
    if not isinstance(raw, dict):
        return None
    if raw.get("source") in ("crossref", "datacite", "biorxiv", "medrxiv", "csl") and "date_print" in raw:
        return {**_empty_registry(raw["source"], raw.get("doi") or ""), **raw}
    if isinstance(raw.get("data"), dict) or isinstance(raw.get("attributes"), dict) or "creators" in raw:
        return from_datacite(raw)
    msg = raw.get("message") if isinstance(raw.get("message"), dict) else raw
    if isinstance(msg.get("title"), list) or "short-container-title" in msg or "published-print" in msg or "member" in msg:
        return from_crossref(msg)
    return from_csl(raw)


def from_registry_record(rec) -> dict:
    """lookup.registry_record's answer (the one way capture reaches a DOI's record) as a registry
    record: read from the registry's own record (rec.raw, kept as "raw"), Crossref's dates as
    capture reads them (rec.dates: print, online, issued), DataCite's versions (rec.versions: the
    concept DOI, the version DOI capture would take for its newest version), bioRxiv's row read
    through capture's CSL."""
    source = str(rec.source or "").lower()
    raw = rec.raw if isinstance(rec.raw, dict) else {}
    if source == "crossref":
        out = from_crossref(raw)
        for key, name in (("print", "date_print"), ("online", "date_online"), ("issued", "date_issued")):
            got = (rec.dates or {}).get(key)
            if got:
                out[name] = _dp({"date-parts": got})
    elif source == "datacite":
        out = from_datacite(raw)
        if rec.versions:
            out["versions"] = copy.deepcopy(rec.versions)
    else:
        out = from_csl(rec.csl or {}, source=source or "csl")
        out["registry_type"] = "posted-content" if out["type"] == "article" else out["type"]
        out["date_posted"] = out["date_issued"]
        out["date_print"] = None
        out["author_unsure"] = list(getattr(rec, "unsure", None) or [])
        published = str(raw.get("published") or "").strip()
        if published and published.upper() != "NA":
            out["relations"]["is-preprint-of"] = [idmod.norm_doi(published)]
    out["doi"] = idmod.norm_doi(out.get("doi") or rec.doi)
    out["asked"] = idmod.norm_doi(rec.doi)
    out["raw"] = copy.deepcopy(raw)
    # (a trademark sign in a journal's name, "PhytoFrontiers™", "Phytopathology®": never printed)
    out["container"] = [re.sub(r"\s*[™®]", "", c).strip() if isinstance(c, str) else c for c in out.get("container") or []] \
        if isinstance(out.get("container"), list) else (re.sub(r"\s*[™®]", "", out["container"]).strip() if isinstance(out.get("container"), str) else out.get("container"))
    return out


def _utc_now() -> _dt.datetime:
    """The clock, for the audit and the mark (the only two places they read it: _utc_now, _today; the
    tests freeze both, tests/conftest.py, unless a test says it reads the real clock, so no test depends
    on the day it runs)."""
    return _dt.datetime.now(_dt.timezone.utc)


def _today() -> _dt.date:
    return _dt.date.today()


def _iso(t: _dt.datetime) -> str:
    return t.astimezone(_dt.timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _parse_time(s) -> _dt.datetime | None:
    try:
        t = _dt.datetime.fromisoformat(str(s or "").strip().replace("Z", "+00:00"))
    except ValueError:
        return None
    return t if t.tzinfo else t.replace(tzinfo=_dt.timezone.utc)


def registry_fetcher(http=None, *, second=True):
    """The default fetch, through lookup.registry_record (the path Add by DOI takes): DataCite's
    record first for DataCite's own prefixes (Zenodo's…), else Crossref's, else DataCite's, else
    bioRxiv's for a preprint server's DOI; None when none knows the DOI (lookup.NotFound).
    lookup.Unreachable and Refused (and any other LookupFailed) are raised: nothing was learned.
    Each record carries "fetched", the time of its answer (the mark keeps it; an answer older than
    audit()'s max_age can't mark a record). fetch.version_doi(concept, version) asks DataCite (one
    search, every spelling of the version at once) for the DOI of one version of an all-versions DOI."""
    http = http or lookup.Http(USER_AGENT)

    def fetch(doi: str):
        try:
            out = from_registry_record(lookup.registry_record(http, idmod.norm_doi(doi)))
        except lookup.NotFound:
            return None
        out["fetched"] = _iso(_utc_now())
        # (the second, independent index, asked with the registry: never raises; "off" when the person
        # switched it off, so nothing is then confirmed by the indexes alone; audit rules 8)
        out["second"] = secondindex.fetch(http, out.get("doi") or doi, registry=out, on=bool(second))
        return out

    def version_doi(concept: str, version: str) -> str | None:
        got = lookup.datacite_version(http, concept, str(version or "").strip()) if str(version or "").strip() else None
        return idmod.norm_doi(got["doi"]) if got and got.get("doi") else None

    fetch.version_doi = version_doi
    fetch.http = http
    return fetch


class _RunCache:
    """A fetch that asks each DOI (and each concept's version) once in a run, and checks stop() before
    every request it makes (audit_many: Stop honoured between requests, not only between records)."""

    def __init__(self, fetch, stop=None):
        self.fetch, self.stop = fetch, stop
        self.answers: dict = {}
        self.versions: dict = {}
        self.stopped = False
        self.armed = True   # (False for a record's first request: progress() was asked just before it)
        if callable(getattr(fetch, "version_doi", None)):
            self.version_doi = self._version_doi

    def _check(self) -> None:
        if self.armed and self.stop is not None and self.stop():
            self.stopped = True
            raise _Stopped()

    def __call__(self, doi: str):
        key = idmod.norm_doi(doi)
        if key not in self.answers:
            self._check()
            try:
                self.answers[key] = ("ok", self.fetch(doi))
            except lookup.LookupFailed as exc:
                self.answers[key] = ("failed", exc)
        kind, got = self.answers[key]
        if kind == "failed":
            raise got
        return copy.deepcopy(got)

    def _version_doi(self, concept: str, version: str):
        key = (idmod.norm_doi(concept), _version_key(version))
        if key not in self.versions:
            self._check()
            self.versions[key] = self.fetch.version_doi(concept, version)
        return self.versions[key]


class _Stopped(Exception):
    """The person pressed Stop: no more requests."""


def recorded_fetcher(folder: str, fetched: str | None = None):
    """A fetch answered from saved responses: every .json file under folder holding Crossref's works
    record ({"message": {...}}) or DataCite's ({"data": {"attributes": ...}}), found by its DOI.
    Reads only; for tests and the command line. Each record's "fetched" is `fetched` (an ISO time)
    when given, else its file's modification time (when it was saved)."""
    known: dict[str, dict] = {}
    for here, _dirs, names in os.walk(folder):
        for name in sorted(names):
            if not name.endswith(".json"):
                continue
            path = os.path.join(here, name)
            try:
                with open(path, encoding="utf-8") as fh:
                    got = json.load(fh)
                saved = fetched or _iso(_dt.datetime.fromtimestamp(os.path.getmtime(path), _dt.timezone.utc))
            except (OSError, ValueError):
                continue
            if not isinstance(got, dict):
                continue
            msg = got.get("message")
            if isinstance(msg, dict) and msg.get("DOI"):
                known.setdefault(idmod.norm_doi(msg["DOI"]), {**from_crossref(msg), "fetched": saved})
            data = got.get("data")
            if isinstance(data, dict) and isinstance(data.get("attributes"), dict) and data["attributes"].get("doi"):
                known.setdefault(idmod.norm_doi(data["attributes"]["doi"]), {**from_datacite(data), "fetched": saved})

    def fetch(doi: str):
        return copy.deepcopy(known.get(idmod.norm_doi(doi)))

    fetch.known = known
    return fetch


MAX_VERSION_WALK = 5   # version DOIs asked one by one, at most, when no search can find the cited version


def find_version_doi(fetch, registry: dict, version: str, limit: int = MAX_VERSION_WALK) -> str | None:
    """The DOI of one version of an all-versions (concept) DOI's record, asked of each version DOI
    it lists (newest number first), at most `limit` of them; None when none says that version. (For
    a fetch that can't search: registry_fetcher's version_doi asks once.)"""
    want = _version_key(version)
    if not want:
        return None
    cands = sorted((registry or {}).get("relations", {}).get("has-version") or [],
                   key=lambda d: [int(x) for x in re.findall(r"\d+", d)] or [0], reverse=True)
    for doi in cands[:limit]:
        rec = normalise(fetch(doi))
        if rec and _version_key(rec.get("version")) == want:
            return rec.get("doi") or doi
    return None


# Findings ------------------------------------------------------------------------------------

def _sig(f: dict) -> str:
    """What a dismissal holds to: the finding, its field, the values it names, and why (its detail,
    when it has one: a finding for other reasons is another finding). A finding about one name in a
    list ("pair": that name and the registry's in its place) holds to those two names, not to the
    rest of the list (review T11, 21 Dec 2026)."""
    if f.get("pair") is not None:
        parts = [f["id"], f["field"], f["pair"], f.get("values")]
    else:
        parts = [f["id"], f["field"], f.get("stored"), f.get("registry"), f.get("values")]
    if f.get("detail"):
        parts.append(f["detail"])
    return hashlib.sha256(_canon(parts).encode("utf-8")).hexdigest()[:20]


def _finding(fid: str, field: str, *, severity: str | None = None, kind: str = "rule", values: dict | None = None,
             stored=_NONE, registry=_NONE, change: dict | None = None, safe: bool = False, may_be_wrong: bool = False,
             detail: list | None = None) -> dict:
    sev, msg = MESSAGES[fid]
    out = {"id": fid, "field": field, "severity": severity or sev, "kind": kind, "message": msg, "values": values or {},
           "registry_may_be_wrong": bool(may_be_wrong), "safe": bool(safe)}
    if stored is not _NONE:
        out["stored"] = copy.deepcopy(stored)
    if registry is not _NONE:
        out["registry"] = copy.deepcopy(registry)
    if change is not None:
        out["change"] = copy.deepcopy(change)
    if detail:
        out["detail"] = list(detail)
    out["sig"] = _sig(out)
    return out


def _with_sig(f: dict) -> dict:
    f["sig"] = _sig(f)
    return f


# Titles: plain text with each character's place in the stored text, and its italics ---------------

def _parse_rich(raw: str):
    """(plain text, [(start, end) in raw for each plain character], [in italics?])."""
    text, spans, italic = [], [], []
    depth, i, n = 0, 0, len(raw)
    while i < n:
        c = raw[i]
        if c == "<":
            j = raw.find(">", i)
            if j > i:
                tag = raw[i + 1: j].strip().lower()
                name = re.sub(r"^/", "", tag).split()[0] if tag.strip("/") else ""
                if name in ("i", "em", "jats:italic"):
                    depth += -1 if tag.startswith("/") else 1
                    depth = max(depth, 0)
                i = j + 1
                continue
        if c == "&":
            m = re.match(r"&(?:#\d+|#x[0-9a-fA-F]+|[a-zA-Z]{2,8});", raw[i:])
            if m:
                ch = html.unescape(m.group(0))
                for x in ch:
                    text.append(x)
                    spans.append((i, i + len(m.group(0))))
                    italic.append(depth > 0)
                i += len(m.group(0))
                continue
        text.append(c)
        spans.append((i, i + 1))
        italic.append(depth > 0)
        i += 1
    return "".join(text), spans, italic


_WORD = re.compile(r"[A-Za-z\u00c0-\u024f][A-Za-z\u00c0-\u024f'’]*")


def _genus_names(plain: str, known: set) -> list[tuple[int, int, str, str]]:
    """Genus and species names in a title: [(start, end, text, how)] with how "binomial",
    "abbreviated", "rank" (Genus sp.), "suffix" (a genus ending: -coccus, -monas, -opsis…), "known"
    (a word the caller knows as one, e.g. italicised in another title). Conservative: a capitalised
    word the English word list has (Rosa, Homo) counts only before a strongly Latin second word."""
    found: list[tuple[int, int, str, str]] = []
    taken = [False] * (len(plain) + 1)

    def add(a, b, how):
        if any(taken[a:b]):
            return
        found.append((a, b, plain[a:b], how))
        for k in range(a, b):
            taken[k] = True

    def latin(e: str) -> bool:
        return len(e) >= 3 and e.lower() not in _LATIN_PHRASE and not _english(e) and bool(_EPITHET_END.search(e))

    for m in re.finditer(r"\b([A-Z][a-z]{2,})\s+([a-z]{3,})\b", plain):
        g, e = m.group(1), m.group(2)
        if not latin(e):
            continue
        strong = bool(re.search(r"(?:ensis|oides|iana|ianum|ianus|ifolia|iflora|ii|ae)$", e))
        if g.lower() in known or not _english(g) or strong:
            add(m.start(), m.end(), "binomial")
    for m in re.finditer(r"\b([A-Z])\.\s?([a-z]{3,})\b", plain):
        if latin(m.group(2)):
            add(m.start(), m.end(), "abbreviated")
    for m in re.finditer(r"\b([A-Z][a-z]{2,})(?=\s+(?:%s)\.)" % "|".join(_RANKS), plain):
        g = m.group(1)
        if g.lower() in known or not _english(g):
            add(m.start(1), m.end(1), "rank")
    for m in re.finditer(r"\b[A-Z][a-z]{3,}\b", plain):
        w = m.group(0)
        if (_GENUS_SUFFIX.search(w.lower()) and not _english(w)) or w.lower() in known:
            add(m.start(), m.end(), "suffix" if w.lower() not in known else "known")
    found.sort()
    return found


def _lower_genera(plain: str, known: set) -> list[tuple[int, int, str]]:
    """Genus names written in lower case ("rhodococcus"-like words with a genus ending, a lower-case
    genus before a Latin epithet, or a known genus), as [(start, end, text)]."""
    out = []
    # (each word looked at in turn, the next one only peeked at: "three rhodococcus strains")
    for m in re.finditer(r"(?<![\w-])([a-z]{4,})(?!\w)(?=(?:\s+([a-z]{3,})(?![\w-]))?)", plain):
        g = m.group(1)
        if m.start(1) == 0 or _english(g) or g in _LATIN_PHRASE:
            continue
        e = m.group(2) or ""
        pair = bool(e) and not _english(e) and e not in _LATIN_PHRASE and bool(_EPITHET_END.search(e)) \
            and bool(re.search(r"(?:um|us|a|is|ia|ans|on)$", g))
        if _GENUS_SUFFIX_LOWER.search(g) or g in known or pair:
            out.append((m.start(1), m.end(1), g))
    return out


def _lost_capitals(plain: str) -> list[tuple[int, int, str, str]]:
    """Lower-case words the English word list has only with capitals (places, people's names,
    acronyms), and a place-name word just before one ("new mexico", "south korea"):
    [(start, end, word, as it should be written)]."""
    out = []
    words = list(_WORD.finditer(plain))
    for i, m in enumerate(words):
        w = m.group(0)
        if not w.islower() or len(w) < 3:
            continue
        base = re.sub(r"['’]s$", "", w)
        form = _capital_only(base)
        if form:
            prev = words[i - 1] if i else None
            if prev is not None and prev.group(0) in _PLACE_PREFIX and plain[prev.end():m.start()] == " " and prev.start() > 0:
                out.append((prev.start(), prev.end(), prev.group(0), prev.group(0).capitalize()))
            out.append((m.start(), m.start() + len(base), base, form))
    return out


def _edit_title(raw: str, plain_edits, wraps) -> str:
    """The stored title with characters replaced (same length, in plain-text places) and spans put
    in italics (plain-text places; overlapping spans joined)."""
    _plain_text, spans, _it = _parse_rich(raw)
    chars = list(raw)
    for a, b, new in plain_edits:
        for k, ch in zip(range(a, b), new):
            s, e = spans[k]
            if e - s == 1:
                chars[s] = ch
    text = "".join(chars)
    joined: list[list[int]] = []
    for a, b in sorted(wraps):
        if joined and a <= joined[-1][1]:
            joined[-1][1] = max(joined[-1][1], b)
        else:
            joined.append([a, b])
    for a, b in reversed(joined):
        s, e = spans[a][0], spans[b - 1][1]
        text = text[:s] + "<i>" + text[s:e] + "</i>" + text[e:]
    return text


def _undouble(raw: str) -> str | None:
    """The title said once, when it is given twice ("A: A", "A. A", "A A", or a part of three or
    more words repeated after a colon), else None. Markup kept where the stored title itself splits."""
    raw = str(raw or "").strip()
    for text in (raw, _plain(raw)):
        for sep in (": ", ". ", " "):
            half = (len(text) - len(sep)) // 2
            if half > 8 and text[half:half + len(sep)] == sep and _title_key(text[:half]).casefold() == _title_key(text[half + len(sep):]).casefold():
                return text[:half]
    parts = re.split(r":\s+", raw)
    seen = set()
    for i, x in enumerate(parts):
        k = _title_key(x).casefold()
        if len(k.split()) >= 3 and k in seen:
            return ": ".join(parts[:i])
        seen.add(k)
    return None


_FRENCH_WORDS = re.compile(r"(?:^|\s)(?:de la|des|les|du|et|pour|dans|sur|une|aux|à|l['’]\w|d['’]\w)(?=\s|\w)", re.I)
# (an opening quote printed as a closing one: only one a closing quote pairs, around a word or more;
# "’s-Hertogenbosch", "’tis", "rock ’n’ roll", "the ’90s" are apostrophes)
_QUOTE_OPENED_AS_CLOSED = r"(^|[\s(\[])’(?=\w[^’]*?\w’(?!\w))"


def _looks_french(plain: str) -> bool:
    return "«" in plain or "»" in plain or len(_FRENCH_WORDS.findall(plain)) >= 2


def _title_plan(raw: str, known: set, lang: str = "") -> dict:
    """What the rules find in a title and how each would fix it: {"base": the title said once,
    "found": [(id, values, safe)], "edits": {place: character}, "wraps": [(start, end)], "tidy":
    {"space", "colon-space", "quote", "period", "chars"}} (places in the base title's plain text).
    lang: the record's language (French typography's space before ":" and ";" is no stray space)."""
    raw = str(raw or "")
    lang = str(lang or "").strip().lower()
    plan = {"base": raw, "found": [], "edits": {}, "wraps": [], "tidy": set()}
    if not raw.strip():
        return plan
    doubled = _undouble(raw)
    if doubled:
        plan["found"].append(("title-doubled", {}, True))
        plan["base"] = doubled
    plain, _spans, italic = _parse_rich(plan["base"])
    odd = _odd_chars(plan["base"])
    if odd:
        plan["found"].append(("odd-characters", {}, True))
        plan["tidy"].add("chars")
        plan["odd"] = odd
    inner = bool(re.search(r"\(\s+\S|\S\s+\)|\s+,", plain))
    colon = bool(re.search(r"\s+[;:](?!\S*//)", plain))
    if colon and (lang.startswith("fr") or (not lang and _looks_french(plain))):
        colon = False   # (French typography puts a space there)
    if inner or colon:
        # (a space before ":" or ";" taken out without asking only when the record says its language,
        # and it isn't French: otherwise a person looks)
        plan["found"].append(("title-stray-space", {}, not colon or bool(lang)))
        if inner:
            plan["tidy"].add("space")
        if colon:
            plan["tidy"].add("colon-space")
    if re.search(_QUOTE_OPENED_AS_CLOSED, plain):
        plan["found"].append(("title-quote-shape", {}, False))
        plan["tidy"].add("quote")
    if re.search(r"[a-z]{3,}\.$|\)\.$", plain) and not re.search(r"\b(?:sp|spp|al|var|subsp|ssp|cv|Jr|Inc|Ltd|Co|etc|ed|eds)\.$", plain):
        plan["found"].append(("title-trailing-period", {}, True))
        plan["tidy"].add("period")
    caps = _lost_capitals(plain)
    if caps:
        plan["found"].append(("title-lost-capital", {"words": ", ".join(dict.fromkeys(w for _a, _b, w, _f in caps))}, False))
    lower = _lower_genera(plain, known)
    if lower:
        plan["found"].append(("title-genus-lower-case", {"words": ", ".join(dict.fromkeys(w for _a, _b, w in lower))}, False))
    for a, _b, _w, form in caps:
        for k, ch in enumerate(form):
            plan["edits"][a + k] = ch
    for a, _b, _t in lower:
        plan["edits"][a] = plain[a].upper()
    # (names looked for once the capitals are back: "rhodococcus fascians" is a binomial too)
    fixed = "".join(plan["edits"].get(k, c) for k, c in enumerate(plain))
    names = _genus_names(fixed, known)
    plain_italic = [(a, b, t) for a, b, t, _h in names if not all(italic[a:b])]
    lower_not_italic = [(a, b, t) for a, b, t in lower if not all(italic[a:b]) and not any(x <= a < y for x, y, _t in plain_italic)]
    if plain_italic or lower_not_italic:
        words = [plain[a:b] for a, b, _t in sorted(plain_italic + lower_not_italic)]
        plan["found"].append(("title-genus-not-italic", {"words": ", ".join(dict.fromkeys(words))}, False))
    plan["wraps"] = [(a, b) for a, b, _t in plain_italic + lower_not_italic]
    return plan


def _build_title(base: str, edits: dict, wraps, tidy) -> str:
    """The base title with every fix in it."""
    new = _edit_title(base, [(k, k + 1, ch) for k, ch in sorted(edits.items())], wraps)
    if "space" in tidy:
        new = re.sub(r"\(\s+", "(", new)
        new = re.sub(r"\s+\)", ")", new)
        new = re.sub(r"\s+,", ",", new)
    if "colon-space" in tidy:
        new = re.sub(r"\s+([;:])", r"\1", new)
    if "quote" in tidy:
        new = re.sub(_QUOTE_OPENED_AS_CLOSED, r"\1‘", new)
    if "period" in tidy:
        new = re.sub(r"\.\s*$", "", new)
    if "chars" in tidy:
        new = _clean_chars(new)
    return new


def _joining_script(c: str) -> bool:
    """A character of a script that spells with zero-width joiners and non-joiners (Arabic, Persian,
    Hebrew, Syriac, the Indic scripts, Sinhala, Tibetan, Myanmar, Khmer, Mongolian) or an emoji."""
    if not c:
        return False
    o = ord(c)
    return (0x0590 <= o <= 0x08FF or 0x0900 <= o <= 0x0DFF or 0x0F00 <= o <= 0x109F or 0x1780 <= o <= 0x18AF
            or 0xA8E0 <= o <= 0xA8FF or 0xFB1D <= o <= 0xFDFF or 0xFE70 <= o <= 0xFEFF or 0x2600 <= o <= 0x27BF
            or o >= 0x1F000 or o == 0xFE0F)


def _odd_places(text) -> list[tuple[int, str]]:
    """[(index, kind)] of the odd characters in a text: those that print as nothing or as something
    other than they seem. Left alone, being right where they are: a zero-width joiner or non-joiner
    beside a letter of a script that needs them (Persian, Arabic, the Indic scripts…), and a no-break
    space where French typography puts one (before : ; ! ? », after «)."""
    s = str(text or "")
    out = []
    for i, c in enumerate(s):
        kind = _ODD_CHARS.get(c)
        if kind is None:
            if _CONTROL.match(c):
                out.append((i, "control"))
            continue
        before, after = s[i - 1] if i else "", s[i + 1] if i + 1 < len(s) else ""
        if c in "\u200c\u200d" and (_joining_script(before) or _joining_script(after)):
            continue
        if kind == "nbsp" and c != "\u2007" and (after in (":", ";", "!", "?", "»", "›") or before in ("«", "‹")):
            continue
        out.append((i, kind))
    return out


def _odd_chars(text) -> list[str]:
    """The kinds of odd character in a text (SIGNS keys, in order of first appearance)."""
    return list(dict.fromkeys(k for _i, k in _odd_places(text)))


def _clean_chars(text: str) -> str:
    """The text with its odd characters (_odd_places) put right: no-break spaces as spaces, soft
    hyphens, zero-width and control characters out, the Unicode hyphens as "-"."""
    s = str(text or "")
    places = dict(_odd_places(s))
    out = "".join({"nbsp": " ", "hyphen": "-"}.get(places[i], "") if i in places else c for i, c in enumerate(s))
    return re.sub(r" {2,}", " ", out).strip()


def _title_rules(csl: dict, known: set, plan: dict | None = None) -> list[dict]:
    raw = str(csl.get("title") or "")
    plan = plan or _title_plan(raw, known, str(csl.get("language") or ""))
    if not plan["found"]:
        return []
    # Every title finding proposes the same title, with all of the fixes in it
    new = _build_title(plan["base"], plan["edits"], plan["wraps"], plan["tidy"])
    unsafe = any(not safe for _f, _v, safe in plan["found"])
    return [_finding(fid, "title", values=values, stored=raw, change={"title": new} if new != raw else None, safe=safe and not unsafe,
                     detail=[SIGNS[k] for k in plan.get("odd") or []] if fid == "odd-characters" else None)
            for fid, values, safe in plan["found"]]


# The rules (no network) ---------------------------------------------------------------------

_HOSTNAME = re.compile(r"^(?:www\.)?(?:[a-z0-9-]+\.)+[a-z]{2,}(?:/\S*)?$", re.I)
_JOURNAL_WORDS = re.compile(r"\b(?:journal|bulletin|proceedings|annals|transactions|letters|reviews?|quarterly|gazette|magazine|acta|"
                            r"archives|zeitschrift|bulletins|communications|reports)\b", re.I)
_PUBLISHER_END = re.compile(r"\b(?:press|publishers?|publishing|publications|inc|ltd|llc|gmbh|verlag|society|co)\.?$", re.I)
_SOFTWARE_HOSTS = re.compile(r"^https?://(?:www\.)?(?:cran\.r-project\.org|(?:www\.)?bioconductor\.org|github\.com|gitlab\.com|bitbucket\.org|"
                             r"pypi\.org|zenodo\.org|codeberg\.org|sourceforge\.net)(?:/|$)", re.I)
_SOFTWARE_PUBLISHERS = re.compile(r"^(?:zenodo|cran|comprehensive r archive network|bioconductor|github|gitlab|pypi|"
                                  r"python package index|r foundation for statistical computing|software heritage)\b", re.I)
_BOOKISH = re.compile(r"\b(?:contributions to|essays|handbook|in honou?r of|festschrift|symposium on|lecture notes|edited by|"
                      r"encyclopedia|companion to)\b", re.I)
def is_others(p) -> bool:
    """An author entry that only says the list goes on: exactly "others", "and others", "et al." or
    "et al" (fmt.is_et_al, the one test tidy, exchange and format use too: any capitals, whole in one
    part or split as {"given": "et", "family": "al."} with the given part in lower case). "Other", "Al
    Other" and "Ann Others" are people (review N6, 21 Dec 2026)."""
    return fmt.is_et_al(p)


# The one way a CSL name list says it is cut short: the last name {"literal": "others"} (BibTeX's "and
# others"). Pandoc's citeproc prints it "et al."; any other spelling ("Others", "et al.") prints as a name.
ET_AL = {"literal": "others"}


def is_et_al_marker(p) -> bool:
    """The list's own "cut short" marker, as citeproc reads it ({"literal": "others"}, exactly)."""
    return isinstance(p, dict) and p == ET_AL


def named_people(people) -> list:
    """A name list without its "cut short" marker (in any spelling)."""
    return [p for p in people or [] if isinstance(p, dict) and not is_others(p)]


def with_et_al(people) -> list:
    """The names and, last, the one marker citeproc prints as "et al." (when the list has one in any spelling)."""
    people = [p for p in people or [] if isinstance(p, dict)]
    named = named_people(people)
    return named + [dict(ET_AL)] if len(named) != len(people) else named


_PERSON_PIECE = re.compile(r"^[A-Z][\w'’\-]+(?: [A-Z][\w'’\-]+)? [A-Z]{1,3}\.?$")


def _person_piece(lit: str) -> bool:
    """A literal that is one person's name with initials ("Moss T", "Van Dyke JR"), not an
    organisation's ("US EPA", "NASA JPL": the "family" part has no lower-case letter)."""
    if not _PERSON_PIECE.match(lit):
        return False
    fam = lit.rsplit(" ", 1)[0]
    return bool(re.search(r"[a-z]", fam)) and not _COLLECTIVE.search(fam)


# Signs a record is software. Strong: one alone says so. Weak (a Zenodo DOI, address or publisher:
# Zenodo keeps papers, posters, talks and data too): a question at most, never for a preprint, a talk, a
# report, a dataset… A version counts only where no other kind of work has one (an article, a document).
_STRONG_SOFTWARE = ("cran", "address", "note", "publisher", "version")
_VERSIONED_KINDS = ("report", "standard", "dataset", "speech", "thesis", "book", "chapter", "manuscript", "graphic",
                    "motion_picture", "song", "webpage", "post", "post-weblog", "article-journal", "paper-conference")


def _software_signs(csl: dict) -> list[str]:
    signs = []
    doi = idmod.norm_doi(csl.get("DOI"))
    url = str(csl.get("URL") or "")
    if doi.startswith("10.5281/zenodo.") or re.match(r"^https?://(?:www\.)?zenodo\.org/", url, re.I):
        signs.append("zenodo")
    if doi.startswith(("10.32614/cran.", "10.18129/b9.bioc.")):
        signs.append("cran")
    if str(csl.get("version") or "").strip() and str(csl.get("type") or "") not in _VERSIONED_KINDS:
        signs.append("version")
    if _SOFTWARE_HOSTS.match(url) and not re.match(r"^https?://(?:www\.)?zenodo\.org/", url, re.I):
        signs.append("address")
    if _SOFTWARE_PUBLISHERS.match(_plain(csl.get("publisher"))):
        signs.append("zenodo" if _plain(csl.get("publisher")).lower().startswith("zenodo") else "publisher")
    if re.search(r"\b(?:r|python|julia|perl) package\b|\bcomputer (?:program|software)\b", " ".join(
            _plain(csl.get(k)) for k in ("note", "genre", "medium")), re.I):
        signs.append("note")
    return list(dict.fromkeys(signs))


# Short journal names ----------------------------------------------------------------------------
# The standard (decided 21 Dec 2026): the journal's own short form, as the journal prints it ("Proc.
# R. Soc. B", "G3", "Curr. Protoc. Bioinformatics"), one form per journal across a list. Full stops
# or none is the style's business when it prints, not a defect of the record. So a short name that
# can be its journal's (journalabbr.plausible / same_journal) is never proposed for replacement; the
# audit flags only a code ("aos"), a name that isn't a short form of the record's journal, and (in a
# list) one journal written with different short forms. A missing or oddly cased short name gets a
# suggestion, which never blocks the mark.

def _junk_short(short: str, doi: str = "") -> bool:
    """A "short journal name" that is a platform's code or a lower-cased name: no capital at all
    ("aos", "cels", "genom. proteom. bioinform."). (A piece of the DOI alone says nothing: Cell's
    DOIs hold "cell".)"""
    s = _plain(short).strip()
    return bool(s) and not re.search(r"[A-Z]", s)


def _short_fits(short: str, csl: dict, reg: dict | None = None) -> bool | None:
    """Whether `short` can be the short name of the record's journal (or the registry's): True, False,
    or None when there is no journal name or ISSN to judge it by."""
    s = _plain(short)
    container = _plain(csl.get("container-title"))
    issn = csl.get("ISSN")
    names = [(container, issn)]
    if reg and (reg.get("container") or reg.get("issn")):
        names.append((_plain(reg.get("container")), reg.get("issn")))
    if not any(n or i for n, i in names):
        return None
    for name, iss in names:
        if not (name or iss):
            continue
        if journalabbr.plausible(s, {"container-title": name, "ISSN": iss, "DOI": csl.get("DOI")}):
            return True
        if name and journalabbr.same_journal(s, name):
            return True
        nlm = journalabbr.lookup(issn=iss) if iss else None
        if nlm and (journalabbr.normal(nlm) == journalabbr.normal(s) or journalabbr.fits(s, nlm) or journalabbr.fits(nlm, s)):
            return True
    return False


SHORT_JOURNAL_FIELDS = ("container-title-short", "journalAbbreviation")   # (what prints as the short journal name)


def _short_letters(x) -> str:
    """A short name's letters as compared for confirmation: full stops and spaces left out, capitals
    kept ("U.S.A." and "USA" alike)."""
    return re.sub(r"[.\s]", "", _plain(x))


def _form_key(short: str) -> str:
    """A short name as compared across a list: full stops don't count and spaces count once (the style
    decides them), letters and their case do."""
    return re.sub(r"\s+", " ", re.sub(r"\.", " ", _plain(short))).strip()


def _registry_short(reg: dict | None, csl: dict) -> str | None:
    """The registry's short name when it can be the journal's (as capture takes it: lookup.crossref_short's
    test) and isn't the full name again."""
    if not reg:
        return None
    full = journalabbr.normal(reg.get("container") or _plain(csl.get("container-title")))
    item = {"container-title": reg.get("container") or _plain(csl.get("container-title")), "ISSN": reg.get("issn") or csl.get("ISSN"),
            "DOI": reg.get("doi") or csl.get("DOI")}
    for x in reg.get("container_short") or []:
        x = _plain(x)
        if x and journalabbr.normal(x) != full and journalabbr.plausible(x, item):
            return x
    return None


def _capitalise_short(short: str) -> str:
    """"EMBnet j." -> "EMBnet J.": each lower-case word of an abbreviation given its capital (a
    lower-case particle such as "of" left alone)."""
    return re.sub(r"(?<![\w.])([a-z])(?=[a-z]*\.)", lambda m: m.group(1).upper(), _plain(short))


def _odd_short(short: str) -> bool:
    s = _plain(short)
    return bool(re.search(r"(?:^|\s)[a-z]{1,12}\.(?:\s|$)", s))


def _short_rules(csl: dict) -> list[dict]:
    """The stored short name judged on its own: a code ("aos") or a name that isn't a short form of
    the record's journal is a finding; a plausible one is left alone. (Proposals: audit() and
    audit_many() give them, from the list and the registry.)"""
    short = _plain(csl.get("container-title-short"))
    if not short:
        return []
    doi = idmod.norm_doi(csl.get("DOI"))
    if _junk_short(short, doi):
        return [_finding("short-journal-junk", "container-title-short", values={"short": short}, stored=short)]
    if _short_fits(short, csl) is False:
        return [_finding("short-journal-other", "container-title-short",
                         values={"short": short, "journal": _plain(csl.get("container-title"))}, stored=short)]
    return []


def _suggestion(fid: str, field: str, *, values: dict | None = None, stored=_NONE, change: dict | None = None, kind: str = "rule") -> dict:
    """A suggestion: finding-shaped, "suggestion": True; it never blocks the mark and its repair row
    is never pre-ticked."""
    f = _finding(fid, field, values=values, stored=stored, change=change, kind=kind)
    f["suggestion"] = True
    return f


def _short_suggestions(csl: dict, reg: dict | None) -> list[dict]:
    """A journal article with no short name: the registry's (when it can be the journal's), else the
    journal list's, offered as a suggestion; an abbreviation with a lower-case word: the same name
    with its capitals, offered as a suggestion."""
    ctype = str(csl.get("type") or "")
    if ctype not in JOURNAL_TYPES or rule.kind(csl) == rule.PREPRINT:
        return []
    container = _plain(csl.get("container-title"))
    short = _plain(csl.get("container-title-short"))
    if short:
        if _odd_short(short) and not _junk_short(short) and _short_fits(short, csl, reg) is not False:
            better = _capitalise_short(short)
            if better != short:
                return [_suggestion("short-journal-case", "container-title-short", values={"short": short, "form": better},
                                    stored=short, change={"container-title-short": better})]
        return []
    if not container:
        return []
    form = _registry_short(reg, csl)
    source = "registry" if form else "nlm"
    if not form:
        form = journalabbr.abbreviation({"container-title": container, "ISSN": csl.get("ISSN")})
    if not form or journalabbr.normal(form) == journalabbr.normal(container) or journalabbr.fits(container, form):
        return []   # (the journal's name is already short, or already an abbreviation: "Plant Dis.")
    return [_suggestion("short-journal-missing", "container-title-short", values={"form": form, "from": source},
                        change={"container-title-short": form})]


def _renamed(container: str, year: int | None) -> tuple[str, dict] | None:
    """("journal-old-name" | "journal-new-name", values) for a renamed journal named wrongly for the year."""
    if not container or not year:
        return None
    n = journalabbr.normal(container)
    for olds, new, new_short, since in RENAMED_JOURNALS:
        old_norms = {journalabbr.normal(o) for o in olds}
        if n in old_norms and year >= since:
            return "journal-old-name", {"name": container, "year": since, "now": new, "_short": new_short}
        if n in (journalabbr.normal(new), journalabbr.normal(new_short)) and year < since:
            return "journal-new-name", {"name": container, "year": since, "then": olds[0]}
    return None


def _journal_case(name: str) -> bool:
    """A journal's name in sentence case ("Journal of experimental botany"): its words after the
    first all lower case where a journal capitalises them."""
    if "." in name or not name[:1].isupper():
        return False
    words = re.findall(r"[A-Za-z][A-Za-z'’-]*", name)
    rest = [w for w in words[1:] if w.lower() not in _SMALL]
    return len(rest) >= 2 and all(w.islower() for w in rest)


# Names, characters, software releases ------------------------------------------------------------

_COLLECTIVE = re.compile(r"\b(?:consortium|consortia|project|group|initiative|network|collaborati(?:on|ve)|team|committee|"
                         r"society|alliance|investigators|working party|study|programme|program)\b", re.I)
COLLECTIVE_MEMBERS = 10   # names after a group author that read as its member list


def _clean_people(people) -> list:
    """A name list with odd characters taken out of every part (a proposal never brings them back)."""
    out = []
    for p in people or []:
        if isinstance(p, dict):
            out.append({k: (_clean_chars(v) if isinstance(v, str) else v) for k, v in p.items()})
    return out


def _person_key(p: dict) -> tuple:
    if p.get("literal"):
        return ("", _fold(p["literal"]))
    return (_fold(" ".join(str(x) for x in (p.get("non-dropping-particle"), p.get("family")) if x)), _fold(p.get("given")))


def _author_list_rules(people: list) -> list[dict]:
    """One person twice in the list (the same family and given names), and a group author followed by
    a long list of names (its members, as Crossref often lists them)."""
    out = []
    seen: dict[tuple, int] = {}
    first: dict[tuple, dict] = {}
    for p in people:
        k = _person_key(p)
        if (k[0] and k[1]) or p.get("literal"):
            seen[k] = seen.get(k, 0) + 1
            first.setdefault(k, p)
    repeated = [k for k, n in seen.items() if n > 1]
    if repeated:
        kept, taken = [], set()
        for q in people:
            kq = _person_key(q)
            if kq in repeated and kq in taken:
                continue
            taken.add(kq)
            kept.append(q)
        names = [f"{_person_text(first[k])} ({seen[k]})" for k in repeated]
        # (two people can share a name: never safe, and the registry's list settles it)
        out.append(_finding("author-repeated", "author", values={"names": ", ".join(names[:8]) + (" …" if len(names) > 8 else ""),
                                                                "n": len(repeated)},
                            stored=people, change={"author": kept}))
    for i, p in enumerate(people):
        name = str(p.get("literal") or (p.get("family") if not p.get("given") else "") or "")
        if name and _COLLECTIVE.search(name):
            after = [q for q in people[i + 1:] if not q.get("literal")]
            if len(after) >= COLLECTIVE_MEMBERS:
                out.append(_finding("author-collective-list", "author", values={"name": name, "n": len(after)}, stored=people))
            break
    return out


def _odd_character_rules(csl: dict) -> list[dict]:
    """No-break spaces, soft hyphens, zero-width and control characters, Unicode hyphens in the
    names and the journal's name (the title's: _title_plan), each proposed out."""
    out = []
    people_fields = [f for f in ("author", "editor") if _dicts(csl.get(f))]
    for field in people_fields:
        people = _dicts(csl.get(field))
        kinds = list(dict.fromkeys(k for p in people for v in p.values() if isinstance(v, str) for k in _odd_chars(v)))
        if kinds:
            out.append(_finding("odd-characters", "author" if field == "author" else field, stored=people,
                                change={field: _clean_people(people)}, safe=True, detail=[SIGNS[k] for k in kinds]))
    for field in ("container-title", "container-title-short"):
        v = csl.get(field)
        v = v[0] if isinstance(v, list) and v else v
        kinds = _odd_chars(v) if isinstance(v, str) else []
        if kinds:
            out.append(_finding("odd-characters", field, stored=v, change={field: _clean_chars(v)}, safe=True,
                                detail=[SIGNS[k] for k in kinds]))
    return out


def _entry_text(p) -> str:
    """A name list's entry as it is held, for a finding's words (a string as it is, anything else as JSON)."""
    if isinstance(p, str):
        t = p
    else:
        try:
            t = json.dumps(p, ensure_ascii=False, sort_keys=True, default=str)
        except (TypeError, ValueError):
            t = repr(p)
    return t if len(t) <= 80 else t[:79] + "…"


def _unreadable(v) -> list[tuple[int, object]]:
    """The entries of a name list that aren't names ((n from 1, entry)): anything not a {"family", ...}
    mapping, or one with a part that isn't text; a value that isn't a list at all is its one entry."""
    if v in (None, "", []):
        return []
    if not isinstance(v, list):
        return [(1, v)]
    return [(i + 1, p) for i, p in enumerate(v) if not _readable_name(p)]


def _unreadable_name_rules(csl: dict, out: list[dict]) -> list[dict]:
    """A name list holding an entry that isn't a name: one blocking finding per entry, naming it, never
    skipped (the checks read only the names they can, so nothing they say covers the list), and no
    proposal for the list built from the names that could be read (it would drop the rest): review F4,
    21 Dec 2026. It holds the mark back even when set aside (NEVER_SETTLED)."""
    for field in NAME_VARIABLES:
        bad = _unreadable(csl.get(field))
        if not bad:
            continue
        for f in out:
            if field in (f.get("change") or {}):
                f["change"], f["safe"] = None, False
        for n, entry in bad:
            out.append(_finding("name-unreadable", field, values={"n": n, "entry": _entry_text(entry)}, stored=csl.get(field)))
    return out


def _package_doi(doi: str) -> bool:
    """A DOI for a package across its versions (CRAN's, Bioconductor's), not for one version."""
    return idmod.norm_doi(doi).startswith(("10.32614/cran.package.", "10.18129/b9.bioc."))


def _software_year(csl: dict, reg: dict) -> dict | None:
    """Software whose stored year isn't the year its stored version was released, when the registry's
    record is that version's (DataCite's version record, a CRAN or Zenodo version): the finding, or None."""
    sy = fmt.year_of(csl)
    ry = _year(reg.get("date_issued"))
    version = str(csl.get("version") or "").strip()
    if not (sy and ry and version) or sy == ry:
        return None
    if _version_key(reg.get("version")) != _version_key(version):
        return None
    return _finding("software-year-version", "issued", kind="registry", values={"stored": sy, "version": version, "registry": ry},
                    stored=csl.get("issued"), registry={"version": reg.get("version"), "issued": ry, "doi": reg.get("doi")},
                    change={"issued": {"date-parts": [reg["date_issued"]]}})


def rules(csl: dict, known_italic: set | None = None, today: _dt.date | None = None, *, plan: dict | None = None) -> list[dict]:
    """The checks that need no network, on a CSL item."""
    csl = csl or {}
    known = {w.lower() for w in known_italic or ()}
    today = today or _today()
    out: list[dict] = []
    ctype = str(csl.get("type") or "").strip()
    doi = idmod.norm_doi(csl.get("DOI"))
    year = fmt.year_of(csl)
    explained = rule.explain(csl)
    kind = explained["kind"]
    preprint = kind == rule.PREPRINT
    container = _plain(csl.get("container-title"))
    publisher = _plain(csl.get("publisher"))
    page = str(csl.get("page") or "").strip()
    artnum = str(csl.get("article-number") or "").strip()
    volume = str(csl.get("volume") or "").strip()
    issue = str(csl.get("issue") or "").strip()
    signs = _software_signs(csl)

    # What it is
    if not ctype:
        out.append(_finding("type-missing", "type", stored=ctype or None))
    strong = [s for s in signs if s in _STRONG_SOFTWARE]
    # (software typed otherwise: a strong sign is an error; Zenodo alone only a question, and only for an
    # article, a document or no type (Zenodo keeps papers, talks, posters, reports and data too); never a
    # preprint, nor a paper in a journal's volume)
    mistyped = signs and ctype not in ("software", "dataset") and not preprint and kind != rule.MIXED \
        and not (ctype in ("article-journal", "paper-conference", "chapter") and (container and volume)) \
        and (strong or ctype in ("article", "document", ""))
    if mistyped:
        out.append(_finding("software-mistyped", "type", severity=None if strong else "notice", values={"type": ctype or "—"},
                            stored=ctype or None, change={"type": "software"}, detail=[SIGNS[s] for s in signs]))
    elif ctype in ("report", "article", "") and not container and not volume and not preprint \
            and re.match(r"^[A-Za-z][\w.]*:\s", _plain(csl.get("title"))) and not publisher:
        out.append(_finding("software-maybe", "type", values={"type": ctype or "—"}, stored=ctype or None))
    head = re.match(r"^([A-Z][a-z0-9.]{2,})(?::\s|$)", _plain(csl.get("title")))
    # (a software record's title starts with the package's own name, written as its authors write it
    # ("Biostrings"): not a capitals finding. Only an untyped record is asked, whose title may have
    # been capitalised by something that took it for an article's: "Car: …" for car.)
    if head and ctype == "" and not container \
            and _plain(csl.get("title-short")) in ("", head.group(1)) and not _capital_only(head.group(1)):
        # (a package's name begins its title, and sentence case capitalises it: "Car: …" for car)
        out.append(_finding("title-name-case", "title", values={"name": head.group(1)}, stored=csl.get("title")))
    named_protocols = "protocols.io" in f"{container} {publisher}".lower()   # (a name, not an identifier)
    protocol = doi.startswith(PROTOCOL_DOI) or named_protocols
    if ctype == "article" and protocol:
        # (a method in a repository: printed as Nature prints data and code, "protocols.io https://doi.org/…
        # (2025)", as a web item has it; CSL has no type of its own for a protocol)
        out.append(_finding("protocol-typed-preprint", "type", stored=ctype, change={"type": "webpage"}))
    elif ctype == "article" and kind not in (rule.PREPRINT, rule.MIXED) and not strong:
        out.append(_finding("article-not-preprint", "type", stored=ctype,
                            change={"type": "article-journal"} if kind == rule.PAPER else None))
    if preprint and ctype in JOURNAL_TYPES:
        out.append(_finding("preprint-typed-journal", "type", values={"server": explained.get("server") or "?"}, stored=ctype,
                            change={"type": "article"}, safe=True))
    if kind == rule.MIXED:
        out.append(_finding("kind-mixed", "type", stored=ctype or None))

    # What it lacks
    title = _plain(csl.get("title"))
    if not title or title.lower() in ("untitled", "no title"):
        out.append(_finding("title-missing", "title"))
    people = _dicts(csl.get("author"))
    if not people and ctype not in NO_AUTHOR_OK and not (csl.get("editor") and ctype in ("book", "chapter")):
        out.append(_finding("author-missing", "author"))
    if not year:
        out.append(_finding("year-missing", "issued"))
    journal_article = ctype in JOURNAL_TYPES and not preprint
    publisher_is_journal = False
    if journal_article and not container and publisher and _JOURNAL_WORDS.search(publisher) and not _PUBLISHER_END.search(publisher):
        publisher_is_journal = True
        out.append(_finding("publisher-is-journal", "publisher", values={"name": publisher}, stored=publisher,
                            change={"container-title": publisher, "publisher": None}))
    if journal_article and not container and not publisher_is_journal:
        out.append(_finding("journal-missing", "container-title"))
    advance = journal_article and not volume and not issue and doi and year and year >= today.year - 1
    if journal_article and not volume:
        out.append(_finding("volume-missing-advance" if advance else "volume-missing", "volume"))
    if journal_article and not page and not artnum and not advance:
        out.append(_finding("pages-missing", "page"))
    if journal_article and not volume and container and _BOOKISH.search(container):
        out.append(_finding("maybe-chapter", "type", values={"container": container}, stored=ctype))
    if ctype == "chapter" and not container:
        out.append(_finding("book-title-missing", "container-title"))
    if ctype in ("book", "report", "thesis", "software", "chapter") and not publisher and not (ctype == "software" and doi):
        sev = "notice" if ctype == "software" else None
        out.append(_finding("publisher-missing", "publisher", severity=sev))
    if ctype == "software" and not str(csl.get("version") or "").strip():
        out.append(_finding("version-missing", "version"))
    if preprint and not doi and not str(csl.get("URL") or "").strip() and not str(csl.get("number") or "").strip():
        out.append(_finding("preprint-no-identifier", "DOI"))
    if not doi:
        if ctype in DOI_EXPECTED or preprint:
            out.append(_finding("doi-missing", "DOI"))
        else:
            out.append(_finding("no-registry", "DOI"))
    elif not idmod.bare_doi(csl.get("DOI")).isascii():
        # (a character outside ASCII in the DOI: the Kelvin sign for "K", a long s, a full-width form, an
        # invisible character, a Cyrillic letter: it prints, and links, as held. Never confirmed and never
        # folded into a plain DOI; its plain form (NFKC, invisible characters out) offered when there is
        # one, never ticked: review S3, 21 Dec 2026)
        held = str(csl.get("DOI"))
        plain = unicodedata.normalize("NFKC", re.sub(_INVISIBLE, "", idmod.bare_doi(held)))
        ok = plain.isascii() and bool(re.match(r"^10\.\d{4,9}/\S+$", plain))
        out.append(_finding("doi-form", "DOI", values={"stored": held, "doi": plain if ok else idmod.bare_doi(held)}, stored=csl.get("DOI"),
                            change={"DOI": plain} if ok else None, detail=[SIGNS["doi-not-ascii"]]))
    elif not re.match(r"^10\.\d{4,9}/\S+$", doi) or doi.endswith((".pdf", ".html")):
        out.append(_finding("doi-malformed", "DOI", values={"doi": doi}, stored=csl.get("DOI")))
    elif idmod.ascii_lower(csl.get("DOI")) != doi:
        # (a DOI held with "https://doi.org/", "doi:", "DOI: ", spaces or a trailing full stop: it prints
        # as held; the DOI alone put in, ticked, its capitals as stored (many DOIs are registered and
        # print with capitals), the same in the finding's words, its proposal, ids.bare_doi and every
        # writer. Capitals alone are never a finding: DOIs are compared in any case (review N7, T7, and
        # the coordinator's decision of 21 Dec 2026))
        # (ticked only when the DOI alone is the one held, a known prefix, spaces or one trailing full
        # stop or comma taken off (ids.tidy_only): a trailing ">" or ";", or a %-code read, may be
        # another DOI: offered, never ticked (review of 22 Dec 2026))
        bare = idmod.bare_doi(csl.get("DOI"))
        out.append(_finding("doi-form", "DOI", values={"stored": str(csl.get("DOI")), "doi": bare}, stored=csl.get("DOI"),
                            change={"DOI": bare}, safe=idmod.tidy_only(csl.get("DOI"), bare)))

    # What it holds wrongly
    if any(is_others(p) for p in people):
        # (a list cut short: never dropped (that would hide that names are missing). Kept as the one
        # marker citeproc prints "et al." (a misspelt one, which would print as a name, put right);
        # the full list comes from the registry or the source)
        canon = with_et_al(people)
        out.append(_finding("author-list-incomplete", "author", stored=people,
                            change={"author": canon} if canon != people else None, safe=canon != people))
    named = named_people(people)
    for p in named:
        lit = str(p.get("literal") or "").strip()
        if lit and _person_piece(lit):
            fam, ini = lit.rsplit(" ", 1)
            fixed = [({"family": fam, "given": ". ".join(ini.rstrip(".")) + "."} if q is p else q) for q in people]
            out.append(_finding("author-literal-person", "author", values={"name": lit}, stored=people, change={"author": fixed}))
    if publisher and _HOSTNAME.match(publisher):
        # (taken out without asking only for a journal article whose publisher is a lower-case web
        # address: "Lulu.com", "Booksurge.com" are publishers' names)
        out.append(_finding("publisher-hostname", "publisher", values={"name": publisher}, stored=publisher,
                            change={"publisher": None}, safe=ctype in JOURNAL_TYPES and publisher == publisher.lower()))
    out += _author_list_rules(named)
    out += _odd_character_rules(csl)
    out += _short_rules(csl)
    out = _unreadable_name_rules(csl, out)
    # The two short-name fields (CSL's container-title-short, Zotero's journalAbbreviation, which a
    # processor prints in its place) saying different things
    cts, ja = _plain(csl.get("container-title-short")), _plain(csl.get("journalAbbreviation"))
    if cts and ja and _short_letters(cts) != _short_letters(ja):
        out.append(_finding("short-journal-fields-differ", "journalAbbreviation", values={"short": cts, "abbreviation": ja}, stored=ja))
    ren = _renamed(container, year)
    if ren:
        fid, values = ren
        change = {"container-title": values["now"], "container-title-short": values.pop("_short")} if fid == "journal-old-name" \
            else {"container-title": values["then"], "container-title-short": None}
        out.append(_finding(fid, "container-title", values=values, stored=container, change=change))
    if container and _journal_case(container):
        out.append(_finding("journal-case", "container-title", values={"name": container}, stored=container))
    if container and journal_article and journalabbr.is_abbreviation(container):
        out.append(_finding("journal-full-missing", "container-title", values={"name": container}, stored=container))

    # Pages and issue
    if page:
        why = []
        if re.search(r"[\d.]\s+\d", page):
            why.append("spaces")
        tail = doi.split("/", 1)[1] if "/" in doi else ""
        server = bool(rule.SERVER_PAGES.match(page)) or (bool(rule.server_of_doi(doi)) and tail and _norm_num(page) == tail)
        if tail and _norm_num(page) == tail and not server:
            why.append("doi")
        a, b = _pages(page)
        if a.isdigit() and b.isdigit() and int(b) < int(a):
            why.append("backwards")
        if preprint and server:
            # (taking the preprint's number out of the pages is a house style's choice, not a fact (N5, end-to-end
            # test of 23 Dec 2026: pre-ticked rows took it out of records that keep it): the person's own tick,
            # tick_why "house-style"; rules 11)
            out.append(_finding("pages-server-number", "page", stored=page, change={"page": None}))
        if why:
            out.append(_finding("pages-odd", "page", values={"page": page}, stored=page, detail=[SIGNS[w] for w in why],
                                change={"page": re.sub(r"\s+", "", page)} if why == ["spaces"] else None))
        if re.search(r"\d\s*[-–—]\s*$|\+$|\bff?\.?$", page):
            out.append(_finding("pages-open-end", "page", values={"page": page}, stored=page))
    if issue:
        why = []
        if (_norm_num(issue) == _norm_num(page) and page) or (_norm_num(issue) == _norm_num(artnum) and artnum):
            why.append("same")
        if re.search(r"[A-Za-z]{3,}", issue) and not re.match(r"^(?:suppl?|s|d|e)\w*", issue, re.I):
            why.append("words")
        if why:
            out.append(_finding("issue-odd", "issue", values={"issue": issue}, stored=issue, detail=[SIGNS[w] for w in why],
                                change={"issue": None} if why == ["same"] else None))

    out += _title_rules(csl, known, plan)
    return out


# The registry's record compared ------------------------------------------------------------------

def _person_text(p: dict) -> str:
    if p.get("literal"):
        return str(p["literal"])
    fam = " ".join(x for x in (p.get("non-dropping-particle"), p.get("family")) if x)
    given = " ".join(x for x in (p.get("given"), p.get("dropping-particle")) if x)
    return f"{fam}, {given}" if given else fam


def _name_text(s) -> str:
    """A name as compared for print: Unicode in one form, every dash a hyphen, spaces single."""
    t = unicodedata.normalize("NFC", str(s or ""))
    t = re.sub(f"[{_DASHES}]", "-", re.sub(_INVISIBLE, "", t))
    return re.sub(r"\s+", " ", t).strip()


def _family_key(p: dict) -> str:
    if p.get("literal"):
        lit = str(p["literal"])
        return _fold(lit.rsplit(" ", 1)[0]) if _person_piece(lit) else _fold(lit)
    return _fold(" ".join(str(x) for x in (p.get("non-dropping-particle"), p.get("family")) if x))


def _initials(given: str) -> str:
    return "".join(w[0] for w in re.findall(r"[A-Za-zÀ-ɏ]+", str(given or "")) if w[0].isupper() or len(w) > 0).upper()


_MOJIBAKE = re.compile("[ÃÂ][\u0080-\u00bf]|\ufffd")


def _non_ascii(s) -> int:
    return sum(1 for c in str(s or "") if ord(c) > 127)


def _lost_accents(stored: str, registry: str) -> bool:
    """The registry's name is the stored one with its accents lost or garbled ("Quailbert" for
    "Quaïlbert", "QuaÃ¯lbert"): the registry's is the doubtful one."""
    return _fold(stored) == _fold(registry) and (_non_ascii(registry) < _non_ascii(stored) or bool(_MOJIBAKE.search(registry)))


def _given_form(g) -> str:
    """Given names as printed: one form of Unicode, dashes, spaces; "J. A." and "J.A." alike."""
    t = _name_text(g)
    return re.sub(r"\.\s+(?=\S)", ".", t)


def _without_stops(g) -> str:
    """A given name with its initials' full stops taken out ("J.A." and "J A" alike)."""
    return re.sub(r"\s+", " ", re.sub(r"\b([^\W\d_])\.", r"\1 ", _name_text(g))).strip()


def _initials_only(g) -> bool:
    words = re.findall(r"[^\W\d_]+", str(g or ""))
    return bool(words) and all(len(w) == 1 or (w.isupper() and len(w) <= 3) for w in words)


def _letters_of(g) -> str:
    """The initials a given name prints as ("Ada Mary" and "A. M." both "AM"; "JA" as "JA")."""
    out = ""
    for w in re.findall(r"[^\W\d_]+", str(g or "")):
        out += w if (w.isupper() and len(w) <= 3) else w[0].upper()
    return unicodedata.normalize("NFKD", out).encode("ascii", "ignore").decode()


def _stopped(g) -> str:
    """A given name with a full stop after each bare initial ("Rio A" -> "Rio A.")."""
    return re.sub(r"(?<![^\W_])([^\W\d_])(?![\w.'’])", r"\1.", _name_text(g))


def _caps_words(g) -> bool:
    """A name with a word of two or more letters all in capitals ("TOM", "ED", "JR", "SMITH"): a
    registry that writes names in capitals, or initials run together; either way it can't say how
    the name is written (review T5/T9, 21 Dec 2026)."""
    return any(len(w) >= 2 and w.isupper() for w in re.findall(r"[^\W\d_]+", _name_text(g)))


def _initial_letters(g) -> str:
    """The initials a given name of initials only holds, each as written (capitals and accents
    kept: "j. r." is not "J. R.", "O." is not "Ó."): "J. R.", "J.R.", "J R" and "JR" all "JR"."""
    out = ""
    for w in re.findall(r"[^\W\d_]+", _name_text(g)):
        out += w if (len(w) == 1 or (w.isupper() and len(w) <= 3)) else w[0]
    return out


def _given_check(sg, rg) -> str:
    """How a stored given name stands beside the registry's: "same" (also when the stored one only
    adds the full stops after initials the registry leaves out: "Rio A." for "Rio A"; or puts a space
    after an initial's full stop: "J. R." for "J.R."), "registry-fuller" (the registry gives more:
    "A." for "Ada"), "stops" (the same words or initials, only how the initials are written differs:
    "Rio A" for "Rio A.", "J R" or "JR" for "J. R."), "stored-fuller" (the registry gives only
    initials of what is stored: it can't confirm the rest), "registry-caps" (the registry writes a
    word in capitals: "TOM", "ED", "JR"; it can't say how the name is written), "accents" (the
    registry's lost or garbled), or "differs" (lower-case initials for capitals, an accent the stored
    one lacks, other letters: review T9, 21 Dec 2026)."""
    sg, rg = _name_text(sg), _name_text(rg)
    if not sg and not rg:
        return "same"
    if not rg:
        return "stored-fuller"
    if not sg:
        return "registry-fuller"
    if _given_form(sg) == _given_form(rg) or _given_form(sg) == _given_form(_stopped(rg)):
        return "same"
    if _caps_words(rg):
        return "registry-caps"
    if _without_stops(sg) == _without_stops(rg) and not (_initials_only(sg) and _initials_only(rg)):
        return "stops"
    if _lost_accents(sg, rg):
        return "accents"
    if _given_edit(sg, rg)[1]:
        return "registry-fuller"   # (the stored words and initials are the registry's first ones: it adds initials)
    s_ini, r_ini = _initials_only(sg), _initials_only(rg)
    if s_ini and r_ini:
        return "stops" if _initial_letters(sg) == _initial_letters(rg) else "differs"
    if _letters_of(sg) == _letters_of(rg):
        if s_ini:
            return "registry-fuller"
        if r_ini:
            return "stored-fuller"
    return "differs"


_GIVEN_TOKEN = re.compile(r"[^\W\d_][^\s.]*\.?")


def _given_tokens(g) -> list | None:
    """A given name's words and initials ("Jane A." -> ["Jane", "A."], "J.A." -> ["J.", "A."]), or
    None when they don't make up the whole name (a hyphen between initials, digits)."""
    t = _name_text(g)
    toks = _GIVEN_TOKEN.findall(t)
    return toks if re.sub(r"\s+", "", t) == "".join(toks) else None


def _is_initial(tok: str) -> bool:
    return bool(re.fullmatch(r"[^\W\d_]\.?", tok))


def _given_edit(sg, rg) -> tuple[str, bool]:
    """The stored given name as the registry shows it should be, and whether that edit may be
    pre-ticked: only when the stored words and initials are the registry's first ones, in order and
    written alike (a prefix: "J." of "J. R.", "Jane" of "Jane R.", never "R." of "J. R." or "L." of
    "Y. L."), and the edit adds full stops to the stored initials that lack them, or puts in after
    them the further initials the registry gives (each a capital), every stored word kept exactly as
    it is. Anything else is the registry's given name, never ticked (review N3, T2, 21 Dec 2026)."""
    sg, rg = _name_text(sg), _name_text(rg)
    st = _given_tokens(sg) if sg else []
    rt = _given_tokens(rg)
    if st is None or not rt or len(st) > len(rt):
        return _clean_chars(rg), False
    out = []
    for k, r in enumerate(rt):
        if k < len(st):
            s = st[k]
            if s.rstrip(".") != r.rstrip("."):
                return _clean_chars(rg), False
            if _is_initial(s) and not s.endswith(".") and r.endswith("."):
                s += "."
            out.append(s)
        elif _is_initial(r) and r[0].isupper():
            out.append(r[0] + ".")
        else:
            return _clean_chars(rg), False
    tight = bool(re.search(r"\.[^\W\d_]", sg)) or (not sg and bool(re.search(r"\.[^\W\d_]", rg)))
    new = ""
    for k, tok in enumerate(out):
        if k:
            new += "" if tight and _is_initial(tok) and _is_initial(out[k - 1]) else " "
        new += tok
    if _given_form(new) == _given_form(sg):
        return _clean_chars(rg), False
    return new, True


def _whole_name(p: dict) -> str:
    if p.get("literal"):
        return str(p["literal"])
    return " ".join(str(x) for x in (p.get("given"), p.get("dropping-particle"), p.get("non-dropping-particle"), p.get("family"),
                                    p.get("suffix")) if x)


def _with_given(sp: dict, given: str) -> dict:
    """The stored name with another given name (a particle the stored name holds apart, "de la",
    never written twice: review T10, 21 Dec 2026)."""
    out = copy.deepcopy(sp)
    dp, g = _name_text(sp.get("dropping-particle")), _name_text(given)
    if dp and g.endswith(" " + dp):
        given = g[: -len(dp) - 1]
    out["given"] = given
    return out


def _registry_person(sp: dict, rp: dict) -> dict:
    """The registry's name in the stored one's place (a suffix it leaves out kept)."""
    out = _clean_people([rp])[0]
    if sp.get("suffix") and not rp.get("suffix"):
        out["suffix"] = sp["suffix"]
    return out


def _readable_name(p) -> bool:
    """A name the checks can read: a mapping whose name parts are text."""
    return isinstance(p, dict) and all(isinstance(p.get(k), str) for k in _NAME_PARTS if p.get(k) is not None)


def _dicts(v) -> list:
    """The names a name list holds (anything else in it, a name with a part that isn't text, or a list
    that isn't one, left out: the rule "name-unreadable" names them, and no list holding one is
    confirmed, _authors_agree)."""
    return [p for p in v if _readable_name(p)] if isinstance(v, list) else []


_APOSTROPHES = re.compile("[\u2019\u02bc]")


def _name_key(s) -> str:
    """_name_text with every apostrophe one ("O'Brien", "O’Brien", "Oʼ Brien" alike: review F10)."""
    return _APOSTROPHES.sub("'", _name_text(s))


def _name_print(s) -> str:
    """A name part as it prints, for telling two apart: _name_key's form, but its dashes as written (an
    en dash is no hyphen; Crossref's U+2010 and U+2011 hyphens are): review F10, 21 Dec 2026."""
    t = unicodedata.normalize("NFC", str(s or ""))
    t = re.sub(_INVISIBLE, "", t)
    t = _APOSTROPHES.sub("'", re.sub("[\u2010\u2011]", "-", t))
    return re.sub(r"\s+", " ", t).strip()


def _dash_marks(s) -> list[str]:
    """The dashes a name part prints, in order (hyphens one, other dashes as written)."""
    return [c for c in _name_print(s) if c == "-" or c in _DASHES]


def _person_text_full(p: dict) -> str:
    """_person_text with its suffix ("Smith, Jane, Jr.")."""
    t = _person_text(p)
    return f"{t}, {p['suffix']}" if p.get("suffix") and not p.get("literal") else t


def _list_key(p: dict) -> str:
    """A name's family name as printed, with its particles ("de la", "van der"), in one Unicode form
    (_name_text), capitals and accents as written; a name held whole, whole: what puts the names of
    two lists side by side."""
    if p.get("literal"):
        return _name_key(p["literal"])
    return _name_key(" ".join(str(p.get(k)) for k in ("dropping-particle", "non-dropping-particle", "family") if p.get(k)))


def _place_key(p: dict, i: int, unsure) -> str:
    """_list_key, or for a name the registry gives whole (its index in unsure), the whole name."""
    return _name_key(_whole_name(p)) if i in unsure else _list_key(p)


def _same_place(sp: dict, rp: dict, i: int, unsure) -> bool:
    """The same name in the same place: the same family name (_place_key), and a name held whole on
    both sides or on neither (a group's name against a person's, or a person's held whole against the
    registry's person, is another name: review F2, 21 Dec 2026). A name the registry gives whole
    (unsure) is compared whole."""
    return _place_key(sp, i, unsure) == _place_key(rp, i, unsure) and (i in unsure or bool(sp.get("literal")) == bool(rp.get("literal")))


def _names_aligned(stored: list, reg: list, unsure=()) -> bool:
    """Whether two name lists hold the same people in the same places: as many names, and at every
    place the same family name with its particles exactly (_list_key), or the same whole name where
    the registry gives it whole. Names are never paired by likeness or looked for elsewhere in the
    list: a list that doesn't align is compared whole, never name by name (review T1/T2, 21 Dec 2026)."""
    unsure = set(unsure or ())
    return len(stored) == len(reg) and all(_same_place(sp, rp, i, unsure) for i, (sp, rp) in enumerate(zip(stored, reg)))


def _registry_doubtful(sp: dict, rp: dict) -> bool:
    """The registry's family name is the doubtful one beside the stored one: its accents lost or
    garbled, written in capitals, or the same name split another way ("St. Clair Moss, Ida" and
    "Moss, Ida St. Clair": either may be right)."""
    s, r = _list_key(sp), _list_key(rp)
    if sp.get("literal") and rp.get("literal"):
        return bool(s) and _in_one_case(rp) and s.casefold() == r.casefold()   # (a group's name in capitals: review F1)
    if not s or not r or sp.get("literal") or rp.get("literal"):
        return False
    if _lost_accents(s, r) or (r.isupper() and r.casefold() == s.casefold()):
        return True
    sfam, rfam = _fold(s), _fold(r)
    sgiv, rgiv = _fold(sp.get("given")), _fold(rp.get("given"))
    return bool((sfam.endswith(rfam) and sfam[: -len(rfam)] and sfam[: -len(rfam)] in rgiv)
                or (rfam.endswith(sfam) and rfam[: -len(sfam)] and rfam[: -len(sfam)] in sgiv))


def _unmatched(people: list, other: list) -> list[str]:
    """The names in people the other list doesn't hold: each paired first with the same whole name, then
    with the same family name (_list_key), so of two "Jones" the one the other list lacks is named
    (review F9, 21 Dec 2026). For the finding's words only: nothing is confirmed by it."""
    left = [_name_key(_person_text_full(q)) for q in other]
    rest = []
    for p in people:
        k = _name_key(_person_text_full(p))
        if k in left:
            left.remove(k)
        else:
            rest.append(p)
    have: dict[str, int] = {}
    for q in other:
        if _name_key(_person_text_full(q)) in left:
            left.remove(_name_key(_person_text_full(q)))
            have[_list_key(q)] = have.get(_list_key(q), 0) + 1
    out = []
    for p in rest:
        k = _list_key(p)
        if have.get(k, 0) > 0:
            have[k] -= 1
        else:
            out.append(_person_text(p))
    return out


def _list_finding(stored: list, reg: list, kind: str, unsure=()) -> dict:
    """The one finding about an author list that doesn't align with the registry's (another count,
    another family name in a place, the names in another order, a name twice or missing): both whole
    lists shown, the names one has and the other lacks said, the registry's list offered whole and
    never ticked, and no finding about single names: a person takes the registry's list, or confirms
    their own against the source (review T1/T2, 21 Dec 2026)."""
    unsure = set(unsure or ())
    doubtful = len(reg) < len(stored) or (len(reg) == len(stored) and all(
        _same_place(sp, rp, i, unsure) or _registry_doubtful(sp, rp)
        for i, (sp, rp) in enumerate(zip(stored, reg))))
    values = {"stored": len(stored), "registry": len(reg), "missing": "; ".join(_unmatched(reg, stored)),
              "extra": "; ".join(_unmatched(stored, reg))}
    return _finding("authors-differ", "author", kind=kind, values=values, stored=stored, registry=reg,
                    change={"author": _clean_people(reg)}, may_be_wrong=doubtful)


def _name_finding(fid: str, n: int, sp: dict, rp: dict, stored: list, reg: list, kind: str, new: dict | None, *,
                  safe: bool = False, severity: str | None = None, may_be_wrong: bool = False, values: dict | None = None) -> dict:
    """A finding about one stored name (n, from 1) beside the registry's name in the same place, in a
    list that aligns: its proposal ("edit") is that name only, the rest of the list as stored
    (_name_changes turns the edits into the field's value). Set aside, it holds to that name and the
    registry's (its "pair") in that place, not to the rest of the list: a ticked edit to another
    name, or any change to one, leaves it set aside (review T11, 21 Dec 2026)."""
    f = _finding(fid, "author", kind=kind, severity=severity, values=values or {"n": n}, stored=stored, registry=reg,
                 safe=safe, may_be_wrong=may_be_wrong)
    f["pair"] = {"stored": copy.deepcopy(sp), "registry": copy.deepcopy(rp)}
    f["sig"] = _sig(f)
    if new is not None:
        f["edit"] = {"n": n, "person": new}
    return f


def _in_one_case(p: dict) -> bool:
    """A name written all in capitals or all in lower case ("JONES, TOM", "jones, tom"), as some
    registries send names: never stored as it is without a person (review T5, 21 Dec 2026). A group's
    name the same: all in lower case, or all in capitals with a word of five letters or more or two
    words or more ("LEAF CONSORTIUM", "leaf consortium"); one short acronym ("NASA", "EMBL", "IPCC")
    is how the group writes itself (review F1, 21 Dec 2026)."""
    if p.get("literal"):
        words = re.findall(r"[^\W\d_]+", _name_text(p["literal"]))
        letters = "".join(words)
        if not letters or not (letters.isupper() or letters.islower()):
            return False
        if letters.islower():
            return any(len(w) >= 2 for w in words)
        return any(len(w) >= 5 for w in words) or sum(1 for w in words if len(w) >= 2) >= 2
    fam = "".join(re.findall(r"[^\W\d_]", _name_text(p.get("family"))))
    if len(fam) >= 2 and (fam.isupper() or fam.islower()):
        return True
    return any(len(w) >= 2 and (w.isupper() or w.islower()) for w in re.findall(r"[^\W\d_]+", _name_text(p.get("given"))))


def _compare_cut_short(stored: list, reg: list, kind: str, unsure) -> list[dict]:
    """A list cut short ("et al."), beside the registry's: the registry's full list offered. Ticked
    only when the stored names are the registry's first names (they align, _names_aligned, and each
    is the registry's as written, _name_agrees), the marker is last, and every name put after them
    is written in mixed case (one in capitals is offered, never ticked); the stored names kept as
    they are. The list completed is audited as any other: nothing is confirmed by the completion
    itself (review T5, 21 Dec 2026)."""
    named = named_people(stored)
    # (a registry's list that is itself cut short ("et al." as its last name): its names only are
    # compared, its marker never proposed as a name, nothing from it ticked; when it has no more names
    # than the record, it can say nothing: a person checks the list (registry-cannot-confirm): review
    # F11, 21 Dec 2026)
    theirs = named_people(reg)
    cut = len(theirs) != len(reg)
    if len(theirs) <= len(named):
        if cut:
            return []
        return [_finding("authors-et-al-short", "author", kind=kind, values={"registry": len(reg)},
                         stored=stored, registry=reg, change={"author": _clean_people(reg)}, may_be_wrong=True)]
    head, more = theirs[: len(named)], theirs[len(named):]
    aligned = _names_aligned(named, head, unsure)
    last = bool(stored) and is_others(stored[-1]) and len(named) == len(stored) - 1
    ticked = bool(named) and aligned and last and not unsure and not cut and all(_name_agrees(sp, rp) for sp, rp in zip(named, head)) \
        and not any(_in_one_case(p) for p in more)
    full = copy.deepcopy(named) + _clean_people(more) if aligned else _clean_people(theirs)
    if cut:
        full.append(dict(ET_AL))
    return [_finding("authors-et-al", "author", kind=kind, values={"stored": len(named), "registry": len(theirs)},
                     stored=stored, registry=reg, change={"author": full}, safe=ticked)]


def _compare_names(stored: list, reg: list, kind: str = "registry", unsure=()) -> list[dict]:
    """_compare_authors' findings: one about the whole list when it doesn't align with the
    registry's (_names_aligned: then nothing about single names), else each about one name beside
    the registry's name in the same place, carrying its own "edit" (no "change" yet). An edit is
    ticked only when it adds full stops or initials after the stored ones (_given_edit), and its
    family name is the only one of its kind in the list (two Wangs are a person's to tell apart):
    review T2, 21 Dec 2026."""
    unsure = set(unsure or ())
    if any(is_others(p) for p in stored):
        return _compare_cut_short(stored, reg, kind, unsure)
    if not _names_aligned(stored, reg, unsure):
        return [_list_finding(stored, reg, kind, unsure)]
    plain = [i for i in range(len(stored)) if i not in unsure and not stored[i].get("literal") and not reg[i].get("literal")]
    how = {i: _given_check(stored[i].get("given"), reg[i].get("given")) for i in plain}
    keys = [_list_key(p) for p in stored]
    out = []
    for i, (sp, rp) in enumerate(zip(stored, reg)):
        vals = {"n": i + 1, "stored": _person_text(sp), "registry": _person_text(rp)}
        if i in unsure:
            # (a name the registry gives whole: its split is a person's to check, never the registry's)
            if not sp.get("literal") or _name_text(sp["literal"]) != _name_text(rp.get("literal")):
                out.append(_name_finding("author-unsplit", i + 1, sp, rp, stored, reg, kind, None,
                                         values={"n": i + 1, "registry": _person_text(rp)}))
            continue
        if i not in how:
            continue   # (a name held whole on one side: a person's to check; the rule "author-literal-person" may say more)
        if _name_text(sp.get("dropping-particle")) != _name_text(rp.get("dropping-particle")):
            out.append(_name_finding("author-particle", i + 1, sp, rp, stored, reg, kind, _registry_person(sp, rp), values=vals))
            continue
        if _name_text(rp.get("suffix")) and _name_print(sp.get("suffix")) != _name_print(rp.get("suffix")):
            # (a suffix the registry gives otherwise, "Jr." against "III", or one it gives and the record
            # lacks: the whole names shown, the registry's suffix proposed, never ticked: review F2)
            new = copy.deepcopy(sp)
            new["suffix"] = _clean_chars(rp["suffix"])
            out.append(_name_finding("author-suffix", i + 1, sp, rp, stored, reg, kind, new,
                                     values={"n": i + 1, "stored": _person_text_full(sp), "registry": _person_text_full(rp)}))
            continue
        sfam = " ".join(str(x) for x in (sp.get("non-dropping-particle"), sp.get("family")) if x)
        rfam = " ".join(str(x) for x in (rp.get("non-dropping-particle"), rp.get("family")) if x)
        if _dash_marks(sfam) != _dash_marks(rfam):
            # (the same family name with another dash, "Garcia–Lopez" against "Garcia-Lopez": it prints
            # otherwise; the registry's offered, never ticked: review F10)
            new = copy.deepcopy(sp)
            for k in ("family", "non-dropping-particle"):
                if rp.get(k):
                    new[k] = _clean_chars(rp[k])
                else:
                    new.pop(k, None)
            out.append(_name_finding("author-family", i + 1, sp, rp, stored, reg, kind, new, values=vals))
            continue
        h = how[i]
        if h == "same" and _dash_marks(sp.get("given")) != _dash_marks(rp.get("given")):
            out.append(_name_finding("author-given", i + 1, sp, rp, stored, reg, kind, _with_given(sp, _clean_chars(rp.get("given"))),
                                     values=vals))
            continue
        if h in ("same", "stored-fuller", "registry-caps"):
            continue   # (stored-fuller, registry-caps: the registry can't confirm the name; a person does)
        if h == "accents":
            out.append(_name_finding("author-given", i + 1, sp, rp, stored, reg, kind, None, may_be_wrong=True, values=vals))
            continue
        given, safe = _given_edit(sp.get("given"), rp.get("given"))
        safe = safe and keys.count(keys[i]) == 1
        if not _name_text(sp.get("given")):
            out.append(_name_finding("author-given-missing", i + 1, sp, rp, stored, reg, kind, _with_given(sp, given), safe=safe,
                                     values={"n": i + 1, "registry": _name_text(rp.get("given"))}))
        else:
            out.append(_name_finding("author-given", i + 1, sp, rp, stored, reg, kind, _with_given(sp, given), safe=safe,
                                     severity="notice" if safe else None, values=vals))
    return out


def _compare_authors(stored: list, reg: list, kind: str = "registry", unsure=()) -> list[dict]:
    """The stored authors beside the registry's, strictly place by place (_names_aligned). A list
    that doesn't align is one finding about the whole list (authors-differ), never pre-ticked, and
    no name in it is confirmed. A list cut short (its "et al." marker) is compared by the names it
    has (_compare_cut_short). A name the registry gives whole (unsure: indexes into reg) is compared
    as a whole name: its split is a person's to check, never the registry's. Each finding about one
    name proposes a change to that name only, the rest of the list as stored (review N3, T1/T2,
    21 Dec 2026). A stored list holding an entry that isn't a name is compared whole (authors-differ):
    the rule "name-unreadable" names the entry (review F4)."""
    raw = stored
    stored, reg = _dicts(stored), _dicts(reg)
    if not reg:
        return []
    if _unreadable(raw):
        f = _list_finding(stored, reg, kind, unsure)
        f["stored"] = copy.deepcopy(raw)
        f["values"]["stored"] = len(raw) if isinstance(raw, list) else 1
        f["sig"] = _sig(f)
        return [f]
    out = _compare_names(stored, reg, kind, unsure)
    for f in out:
        if f.get("edit"):
            f["change"] = {"author": _apply_edits(stored, [f["edit"]])}
    return out


def _apply_edits(people: list, edits: list) -> list:
    """The name list with each edit's name ({"n" from 1, "person"}) in its place."""
    out = copy.deepcopy(_dicts(people))
    for e in edits:
        k = int(e["n"]) - 1
        if 0 <= k < len(out):
            out[k] = copy.deepcopy(e["person"])
    return out


def _name_changes(findings: list[dict], csl: dict) -> None:
    """The proposals of the open findings about single names, made one value per kind: those that may
    be ticked (full stops, a missing initial) all together, and the rest with them, never ticked; a
    name a person kept as it is (its finding set aside) left as stored."""
    edits = [f for f in findings if f.get("edit") and f["field"] == "author" and not f.get("dismissed")]
    if not edits:
        return
    stored = csl.get("author") or []
    safe = _apply_edits(stored, [f["edit"] for f in edits if f["safe"]])
    every = _apply_edits(stored, [f["edit"] for f in edits])
    for f in edits:
        f["change"] = {"author": safe if f["safe"] else every}


def _name_agrees(sp: dict, rp: dict) -> bool:
    """One stored name printed as the registry gives it: family name and particles alike, the same
    suffix, given names in full or the same initials where both have only initials. A registry name
    with a word in capitals ("SMITH", "TOM", "JR") confirms nothing: it can't say how the name is
    written (review T5, 21 Dec 2026)."""
    if bool(sp.get("literal")) != bool(rp.get("literal")):
        return False
    if sp.get("literal"):
        # (a group's name in capitals or lower case confirms nothing, a short acronym aside: review F1)
        return _name_print(sp["literal"]) == _name_print(rp["literal"]) and not _in_one_case(rp)
    sf = _name_print(" ".join(str(x) for x in (sp.get("non-dropping-particle"), sp.get("family")) if x))
    rf = _name_print(" ".join(str(x) for x in (rp.get("non-dropping-particle"), rp.get("family")) if x))
    if sf != rf or _name_print(sp.get("suffix")) != _name_print(rp.get("suffix")):
        return False
    if _name_print(sp.get("dropping-particle")) != _name_print(rp.get("dropping-particle")):
        return False
    if _caps_words(rf) or _caps_words(rp.get("given")):
        return False
    return _given_check(sp.get("given"), rp.get("given")) == "same" and _dash_marks(sp.get("given")) == _dash_marks(rp.get("given"))


def _authors_agree(stored: list, reg: list, unsure=()) -> bool:
    """Every stored name printed as the registry gives it in the same place (_names_aligned,
    _name_agrees). (A registry in capitals, given names it has only as initials of fuller stored
    ones, a particle or suffix it doesn't give, a name it gives whole: not confirmed.)"""
    if _unreadable(stored) or _unreadable(reg):
        return False   # (a list holding an entry that isn't a name: review F4)
    stored, reg = _dicts(stored), _dicts(reg)
    if not reg or unsure or any(is_others(p) for p in stored) or not _names_aligned(stored, reg):
        return False
    return all(_name_agrees(sp, rp) for sp, rp in zip(stored, reg))


_LIST_FINDINGS = ("authors-differ", "authors-et-al", "authors-et-al-short")


def _unsettled_names(csl: dict, reg: dict | None, findings: list[dict]) -> list[dict]:
    """The stored authors nobody has confirmed yet ([{"n" from 1, "name"}]). In a list that aligns
    with the registry's (_names_aligned), each name is confirmed by the registry's name in the same
    place (_name_agrees), or by a person who set aside a finding about that name. A list that doesn't
    align (or is cut short) has no name confirmed by the registry: every name is left until a person
    sets aside the finding about the whole list, which confirms their own list whole. Never the whole
    list for one name, and never a name by a name found elsewhere in the list (review N2, T1, 21 Dec 2026)."""
    stored = _dicts(csl.get("author"))
    theirs = _dicts((reg or {}).get("author"))
    unsure = set((reg or {}).get("author_unsure") or ())
    kept = [f for f in findings if f["field"] == "author" and f.get("dismissed") and f["kind"] == "registry"]
    if any(f["id"] in _LIST_FINDINGS for f in kept):
        return []
    if any(is_others(p) for p in stored) or not _names_aligned(stored, theirs, unsure):
        return [{"n": i + 1, "name": "et al." if is_others(p) else _person_text(p)}   # i18n-ignore (the marker as it prints)
                for i, p in enumerate(stored)]
    kept_n = {f["values"].get("n") for f in kept if f["values"].get("n")}
    left = []
    for i, (sp, rp) in enumerate(zip(stored, theirs)):
        if (i not in unsure and _name_agrees(sp, rp)) or i + 1 in kept_n:
            continue
        left.append({"n": i + 1, "name": _person_text(sp)})
    return left


def _title_cased(plain: str) -> bool:
    words = re.findall(r"[A-Za-z][A-Za-z'’-]*", plain)[1:]
    sig = [w for w in words if len(w) >= 4 and w.lower() not in _SMALL]
    if len(sig) < 3:
        return False
    return sum(w[0].isupper() for w in sig) / len(sig) >= 0.7


# A registry's tags (JATS, HTML) for subscripts, superscripts and small capitals, as the record keeps them
# (rules 11: the same form as prose's refprep.rich_text, which prints them; their text was always kept)
_REG_SUB = re.compile(r"<(/?)(?:jats:)?(?:sub|inf)(?:\s[^<>]*)?>", re.I)
_REG_SUP = re.compile(r"<(/?)(?:jats:)?sup(?:\s[^<>]*)?>", re.I)
_REG_SC = re.compile(r"<(/?)(?:jats:)?(?:sc|scp|smallcaps)(?:\s[^<>]*)?>", re.I)
# JATS's alternatives: a formula as TeX beside its MathML (or a picture of it): the MathML's text alone is the
# formula as it prints; MathML's annotations are no text
_REG_ALTERNATIVES = re.compile(r"<((?:jats:)?alternatives)\b[^>]*>(.*?)</\1>", re.S | re.I)
_REG_TEX_OR_PICTURE = re.compile(r"<((?:jats:)?tex-math)\b[^>]*>.*?</\1>|<(?:jats:)?inline-graphic\b[^>]*>(?:\s*</(?:jats:)?inline-graphic>)?",
                                 re.S | re.I)
_REG_ANNOTATION = re.compile(r"<((?:mml:)?annotation(?:-xml)?)\b[^>]*>.*?</\1>", re.S | re.I)


def _formula_once(t: str) -> str:
    """A registry's text with each formula it gives as TeX and as MathML once (the MathML's text: as prose's
    refprep.rich_text prints it); unchanged when it gives none."""
    def one(m):
        inner = m.group(2)
        return _REG_TEX_OR_PICTURE.sub("", inner) if re.search(r"<(?:mml:)?math\b", inner, re.I) else inner
    if "alternatives" not in t.lower():
        return t
    return _REG_ANNOTATION.sub("", _REG_ALTERNATIVES.sub(one, t))


def _registry_title(reg: dict, *, proposed: bool = False) -> str:
    """The registry's title as CSL keeps rich text: <i>, <sub>, <sup>, <sc> kept (a registry's JATS or HTML
    tags for them read as those); other markup out, its text kept. proposed: the form a repair proposes, with
    a formula the registry gives both as TeX and as MathML once (_formula_once). Every comparison reads the
    title without proposed, as before (rules 11 changes no comparison: the formula's TeX is still compared
    as the registry gives it)."""
    t = str(reg.get("title") or "")
    if proposed:
        t = _formula_once(t)
    t = re.sub(r"<(/?)jats:italic>", r"<\1i>", t)
    t = re.sub(r"<(/?)em>", r"<\1i>", t)
    t = _REG_SUB.sub(r"<\1sub>", t)
    t = _REG_SUP.sub(r"<\1sup>", t)
    t = _REG_SC.sub(r"<\1sc>", t)
    t = re.sub(r"<(?!/?(?:i|sub|sup|sc)>)[^>]+>", "", t)
    t = re.sub(r"\s+", " ", html.unescape(t) if "&" in t and "<" not in t else t).strip()
    t = _clean_chars(t)   # (Crossref's U+2010 hyphens and no-break spaces: never proposed back)
    # (Crossref often keeps the full stop a journal prints after a title)
    if re.search(r"(?:[a-z]{3,}|\))\.$", t) and not re.search(r"\b(?:sp|spp|al|var|subsp|ssp|cv|Jr|Inc|Ltd|Co|etc)\.$", t):
        t = t[:-1]
    return t


def _registry_title_rules10(reg: dict) -> str:
    """The registry's title in the form rules 10 read it: <i>, <sub> and <sup> as the registry writes them
    kept, every other tag out (a JATS sub, sup or small capitals too). What limits() reads for its
    "glued" and "capitals" checks, which look at the tags themselves: the markup rules 11 keeps never
    changes them (review S1 of 23 Dec 2026)."""
    t = str(reg.get("title") or "")
    t = re.sub(r"<(/?)jats:italic>", r"<\1i>", t)
    t = re.sub(r"<(/?)em>", r"<\1i>", t)
    t = re.sub(r"<(?!/?(?:i|sub|sup)>)[^>]+>", "", t)
    t = re.sub(r"\s+", " ", html.unescape(t) if "&" in t and "<" not in t else t).strip()
    t = _clean_chars(t)
    if re.search(r"(?:[a-z]{3,}|\))\.$", t) and not re.search(r"\b(?:sp|spp|al|var|subsp|ssp|cv|Jr|Inc|Ltd|Co|etc)\.$", t):
        t = t[:-1]
    return t


_ABBREVIATION_END = re.compile(r"(?:\b(?:sp|spp|al|var|subsp|ssp|cv|jr|sr|inc|ltd|co|etc|vs)|\b[^\W\d_](?:\.[^\W\d_])+)\.$", re.I)


def _end_stop(key: str) -> str:
    """A title as compared (_title_key) with one final full stop off (a journal's own, printed or
    not). Two or more ("..", "..."), or a full stop after other closing punctuation ("?.", ":."),
    are kept: they print, and the registry's title must have them too (review T4, 21 Dec 2026). So
    is an abbreviation's own ("Jr.", "U.S.A.", "etc.", "sp."): a title without it prints "Jr"
    (review F6, 21 Dec 2026)."""
    if not key.endswith(".") or re.search(r"[.?!…:;,]\.$", key) or _ABBREVIATION_END.search(key):
        return key
    return key[:-1]


def _subtitle_place(reg: dict) -> tuple[str, str]:
    """The registry's subtitle and where its title has it: "held" (its last part, after the main title
    and a separator: ":", ".", "?", "!", a dash, " (", "/", or a space before a subtitle of two words
    or more; or the whole title), "unsure" (one word at the end after a space: "Leaf shape revisited"
    with "revisited": the title may hold it, or lack it), "missing", or "" with no subtitle. Compared as
    titles are (_title_key, capitals aside): never because its letters are found inside the title ("I"
    in "in", "a review" in "A review of ..."): review T3, F5, 21 Dec 2026."""
    sub = re.sub(r"\s+", " ", _plain(reg.get("subtitle"))).strip()
    if not sub:
        return "", ""
    t = _end_stop(_title_key(_registry_title(reg))).casefold()
    k = _end_stop(_title_key(sub)).casefold()
    if k and t == k:
        return sub, "held"
    if k and t.endswith(k):
        head = t[: len(t) - len(k)]
        main = head.rstrip(" :.?!-–—(/").strip()
        if main and re.search(r"[:.?!\-–—(/]\s*$", head):
            return sub, "held"
        if main and head.endswith(" "):
            return sub, "held" if len(k.split()) >= 2 else "unsure"
    return sub, "missing"


def _subtitle_missing(reg: dict) -> str:
    """The registry's subtitle when its title doesn't already hold it (as capture joins them:
    lookup.slim), else "" (_subtitle_place: "missing" or "unsure")."""
    sub, place = _subtitle_place(reg)
    return sub if place in ("missing", "unsure") else ""


def _title_variants(reg: dict, *, proposed: bool = False) -> list[str]:
    """The registry's title as a reference prints it whole: with its subtitle when the title doesn't
    hold it (first as capture stores it, "Title: Subtitle", then ". " and " " between), else the title.
    The main title alone is never one: a title missing its subtitle is incomplete (review N1, 21 Dec 2026).
    proposed: each as a repair proposes it (_registry_title's), in the same order."""
    t = _registry_title(reg, proposed=proposed)
    if not t:
        return []
    sub, place = _subtitle_place(reg)
    if place == "unsure":
        return []   # (no form is surely the registry's: never confirmed, never doubled: review F5)
    if place != "missing":
        return [t]
    raw = reg.get("subtitle")
    sub = re.sub(r"\s+", " ", raw).strip() if isinstance(raw, str) else sub   # (its italics kept)
    return [f"{t}: {sub}", f"{t}. {sub}", f"{t} {sub}"]


def _formula_sign(compared: str, proposed: str) -> list:
    """The detail a title finding carries when the registry gives a formula twice (as TeX and as MathML)."""
    return [SIGNS["formula-twice"]] if _plain(compared) != _plain(proposed) else []


def _title_proposal(stored: str, compared: str, proposed: str, change: dict | None) -> dict | None:
    """A title finding's change with the registry's title as a repair proposes it (a formula once), or
    None when that is what the record holds already (the finding stays: a person checks it)."""
    if not change or "title" not in change:
        return change
    if _plain(compared) == _plain(proposed):
        return {**change, "title": change["title"] if change["title"] != compared else proposed}
    return None if proposed == stored else {**change, "title": proposed}


def _compare_title(csl: dict, reg: dict, plan: dict) -> tuple[list[dict], dict, list]:
    """The stored title (said once: plan["base"]) beside the registry's: (findings, edits, wraps),
    the edits and italics in the base title's plain-text places that bring back what the registry
    shows was lost (the stored title's own style kept)."""
    stored_raw = str(csl.get("title") or "")
    base = plan["base"]
    reg_raw = _registry_title(reg)
    reg_proposed = _registry_title(reg, proposed=True)
    if not stored_raw or not reg_raw:
        return [], {}, []
    s = _end_stop(_title_key(base))
    if _subtitle_place(reg)[1] == "unsure":
        # (the registry's title may already end with its subtitle: never confirmed, and never the subtitle
        # twice: its title alone proposed (none when the record has it already), a person checks the
        # title against the source: review F5, 21 Dec 2026)
        rk = _end_stop(_title_key(reg_raw))
        ratio = difflib.SequenceMatcher(None, s.casefold(), rk.casefold()).ratio()
        return [_finding("title-differs", "title", kind="registry", stored=stored_raw, registry=reg_raw,
                         change=_title_proposal(stored_raw, reg_raw, reg_proposed, None if rk == s else {"title": reg_raw}),
                         may_be_wrong=True, detail=[SIGNS["subtitle-unsure"]] + _formula_sign(reg_raw, reg_proposed),
                         values={"similarity": round(ratio, 2)})], {}, []
    variants = _title_variants(reg)
    # (rules 11: what a repair proposes is the registry's title with a formula it gives as TeX and as MathML
    # once; what is compared is as before)
    proposed_variants = _title_variants(reg, proposed=True)
    if len(proposed_variants) != len(variants):
        proposed_variants = variants
    keys = [_end_stop(_title_key(v)) for v in variants]
    zenodo_style = reg.get("source") == "datacite" and bool(re.match(r"^[\w.-]+/[\w.-]+: ", _plain(reg_raw)))
    best = next((v for v, k in zip(variants, keys) if k == s), None) or \
        next((v for v, k in zip(variants, keys) if k.casefold() == s.casefold()), None)
    if best is None and _subtitle_missing(reg) and s.casefold() == _end_stop(_title_key(reg_raw)).casefold():
        # (the main title alone: the subtitle the registry gives is missing; the whole title proposed,
        # as capture stores it)
        return [_finding("title-differs", "title", kind="registry", stored=stored_raw, registry=variants[0],
                         change=_title_proposal(stored_raw, variants[0], proposed_variants[0], {"title": variants[0]}),
                         detail=[SIGNS["subtitle"]] + _formula_sign(variants[0], proposed_variants[0]), values={"similarity": 1.0})], {}, []
    if best is None:
        ratios = [(difflib.SequenceMatcher(None, s.casefold(), k.casefold()).ratio(), v) for v, k in zip(variants, keys)]
        ratio, best = max(ratios, key=lambda x: x[0])
        sev = "warning" if ratio >= 0.85 else "error"
        best_proposed = proposed_variants[variants.index(best)]
        return [_finding("title-differs", "title", kind="registry", severity=sev, stored=stored_raw, registry=best,
                         change=_title_proposal(stored_raw, best, best_proposed, None if zenodo_style else {"title": best}),
                         may_be_wrong=zenodo_style, detail=_formula_sign(best, best_proposed) or None,
                         values={"similarity": round(ratio, 2)})], {}, []
    out = []
    sp, _spans, s_it = _parse_rich(base)
    s_tokens = list(re.finditer(r"[^\W_]+", sp))
    edits: dict[int, str] = {}
    lost, style = [], []
    rk = _end_stop(_title_key(best))
    if rk != s:
        # Only capitals differ
        st = [m.group(0) for m in re.finditer(r"[^\W_]+", s)]
        rt = list(re.finditer(r"[^\W_]+", rk))
        aligned = len(st) == len(s_tokens) == len(rt)
        sentence = not _title_cased(rk) and not rk.isupper()
        # (in a registry title in Title Case, a word is a name lost only when it is one anyway: the
        # word list has it only with capitals, the registry puts it in italics, it reads as a genus,
        # or it is a place-name word before one)
        italic_words = {w.lower() for m in re.finditer(r"<i>(.*?)</i>", best, flags=re.S)
                        for w in re.findall(r"[^\W_]+", _plain(m.group(1)))}
        is_lost = []
        for i, (x, ym) in enumerate(zip(st, rt)):
            y = ym.group(0)
            first = i == 0 or bool(re.search(r"[:.?!]\s*$", rk[: ym.start()]))
            name = bool(_capital_only(x)) or x.lower() in italic_words or (
                bool(_GENUS_SUFFIX_LOWER.search(x.lower())) and not _english(x)) or (y.isupper() and len(y) > 1 and not rk.isupper())
            is_lost.append(x != y and x.islower() and not y.islower() and not first and (sentence or name))
        for i, x in enumerate(st[:-1]):
            if x in _PLACE_PREFIX and is_lost[i + 1] and rt[i].group(0)[:1].isupper():
                is_lost[i] = True
        for i, (x, ym) in enumerate(zip(st, rt)):
            y = ym.group(0)
            if x == y:
                continue
            if is_lost[i]:
                lost.append(f"{x} → {y}")
                if aligned and len(y) == len(x):
                    a = s_tokens[i].start()
                    for k, ch in enumerate(y):
                        edits[a + k] = ch
            else:
                style.append(f"{x} → {y}")
    # Italics the registry has and the record lacks
    wraps, missing = [], []
    for m in re.finditer(r"<i>(.*?)</i>", best, flags=re.S):
        wp = _plain(m.group(1))
        idx = sp.casefold().find(wp.casefold()) if wp else -1
        if idx >= 0 and not all(s_it[idx: idx + len(wp)]):
            missing.append(wp)
            wraps.append((idx, idx + len(wp)))
    fixed = _build_title(base, edits, wraps, set())
    if lost or style:
        words = lost or style
        partly = bool(lost) and len(edits) < sum(len(w.split(" → ")[0]) for w in lost)
        out.append(_finding("title-case", "title", kind="registry", severity="error" if lost else "notice",
                            values={"words": ", ".join(words[:12]) + (" …" if len(words) > 12 else "")}, stored=stored_raw,
                            registry=best, change={"title": proposed_variants[variants.index(best)] if (not lost or partly) else fixed},
                            may_be_wrong=not lost))
        if partly:
            return out, None, []   # (the words didn't line up: the registry's title is the proposal)
    if missing:
        out.append(_finding("title-italics-registry", "title", kind="registry", values={"words": ", ".join(dict.fromkeys(missing))},
                            stored=stored_raw, registry=best, change={"title": fixed}))
    return out, edits, wraps


def _same_journal(stored: str, reg: dict, csl: dict) -> str:
    """"same", "abbreviation" (the stored name is the journal's abbreviation) or ""."""
    r = reg.get("container") or ""
    if not stored or not r:
        return "same"
    if journalabbr.normal(stored) == journalabbr.normal(r):
        return "same"
    forms = {_fold(x) for x in reg.get("container_short") or []}
    forms.add(_fold(journalabbr.lookup(title=r, issn=reg.get("issn")) or ""))
    forms.add(_fold(journalabbr.lookup(issn=csl.get("ISSN")) or ""))
    forms.discard("")
    if _fold(stored) in forms or _fold(journalabbr.lookup(title=stored) or "") in forms:
        return "abbreviation"
    return ""


def _own_styling(name: str) -> bool:
    """A journal's name written in its own styling, which registries often flatten: a capital inside a
    word ("GigaScience", "eLife", "mBio", "PLoS"), a lower-case first letter, or a word in capitals
    ("PLOS ONE", "BMC", "RNA")."""
    s = _plain(name)
    return bool(re.search(r"[a-z][A-Z]", s) or re.match(r"^[a-z]", s) or re.search(r"\b[A-Z]{2,}\b", s))


def _not_yet(parts, today: _dt.date | None) -> bool:
    """Whether a date ([year, month?, day?]) hasn't come yet: its first possible day is after today."""
    if not parts or today is None:
        return False
    try:
        y = int(parts[0])
        m = int(parts[1]) if len(parts) > 1 and parts[1] else 1
        d = int(parts[2]) if len(parts) > 2 and parts[2] else 1
    except (TypeError, ValueError):
        return False
    return (y, m, d) > (today.year, today.month, today.day)


def _date_text(parts) -> str:
    """A date's parts as written: "2027", "2027-03", "2027-03-15"."""
    out = []
    for i, x in enumerate(parts or []):
        if x in (None, ""):
            break
        out.append(str(x) if i == 0 else f"{int(x):02d}" if str(x).isdigit() else str(x))
    return "-".join(out)


def _cited_date(reg: dict, preprint: bool = False) -> list | None:
    """The date the registry's record is cited by: capture's own reading (lookup.crossref_cited,
    lookup.datacite_date: "date_cited"); for a record normalised without it, the same rule from its
    dates (a preprint's posted date; the print date once in a volume or an issue; else issued)."""
    if reg.get("date_cited"):
        return reg["date_cited"]
    if preprint or (reg.get("type") == "article" and reg.get("registry_type") in ("posted-content", "Preprint")):
        return reg.get("date_posted") or reg.get("date_issued")
    if reg.get("date_print") and (reg.get("volume") or reg.get("issue") or reg.get("type") not in JOURNAL_TYPES):
        return reg["date_print"]
    return reg.get("date_issued") or reg.get("date_online")


def _compare_people(csl: dict, reg: dict, field: str) -> list[dict]:
    """Editors (and translators) beside the registry's: a list that differs is an error, the registry's
    proposed; editors the registry lists and the record lacks, for a work whose editors print (a
    chapter, a book, a conference paper: a journal's handling editor is no part of a citation)."""
    stored = named_people(_dicts(csl.get(field)))
    theirs = _dicts(reg.get(field))
    if not theirs:
        return []
    if not stored:
        if field == "editor" and str(csl.get("type") or "") in ("chapter", "book", "paper-conference", "entry", "entry-dictionary",
                                                                  "entry-encyclopedia"):
            return [_finding("editor-missing", field, kind="registry", values={"registry": "; ".join(_person_text(p) for p in theirs)},
                             registry=theirs, change={field: _clean_people(theirs)}, safe=True)]
        return []
    if [_family_key(p) for p in stored] != [_family_key(p) for p in theirs] or \
            any(_given_check(a.get("given"), b.get("given")) == "differs" for a, b in zip(stored, theirs)):
        return [_finding("editors-differ", field, kind="registry",
                         values={"stored": "; ".join(_person_text(p) for p in stored), "registry": "; ".join(_person_text(p) for p in theirs)},
                         stored=csl.get(field), registry=theirs, change={field: _clean_people(theirs)})]
    return []


def _isbn13(v) -> str:
    s = re.sub(r"[^0-9Xx]", "", str(v or "")).upper()
    if len(s) == 10:
        core = "978" + s[:9]
        check = (10 - sum(int(c) * (1 if i % 2 == 0 else 3) for i, c in enumerate(core)) % 10) % 10
        return core + str(check)
    return s


def _isbns(v) -> list[str]:
    vals = v if isinstance(v, list) else re.split(r"[,;]|\s(?=\d{3}[-\d])", str(v or ""))
    return [x for x in (_isbn13(s) for s in vals) if len(x) == 13]


def _compare_more(csl: dict, reg: dict, preprint: bool) -> list[dict]:
    """The details beyond the paper's place: place, edition, ISBN, ISSN, short title, event; and the
    details that don't print (the online date, the month and day of a work cited by its year, the
    language, the abstract, a journal article's publisher), said as suggestions that never block."""
    out: list[dict] = []
    ctype = str(csl.get("type") or "")
    # Place, edition
    sp, rp = _plain(csl.get("publisher-place")), _plain(reg.get("publisher_place"))
    if sp and rp and _name_text(sp) != _name_text(rp) and ctype not in PERIODICAL_TYPES:
        out.append(_finding("place-differs", "publisher-place", kind="registry", values={"stored": sp, "registry": rp},
                            stored=sp, registry=rp, change={"publisher-place": rp}))
    se, re_ = str(csl.get("edition") or "").strip(), str(reg.get("edition") or "").strip()
    if se and re_ and re.sub(r"\D", "", se) != re.sub(r"\D", "", re_):
        out.append(_finding("edition-differs", "edition", kind="registry", values={"stored": se, "registry": re_},
                            stored=se, registry=re_, change={"edition": re_}))
    # ISBN, ISSN
    s_isbn, r_isbn = _isbns(csl.get("ISBN")), _isbns(reg.get("isbn"))
    if s_isbn and r_isbn and not set(s_isbn) <= set(r_isbn):
        out.append(_finding("isbn-differs", "ISBN", kind="registry", values={"stored": csl.get("ISBN"), "registry": ", ".join(reg["isbn"])},
                            stored=csl.get("ISBN"), registry=reg["isbn"]))
    s_issn, r_issn = journalabbr.issns(csl.get("ISSN")), journalabbr.issns(reg.get("issn"))
    if s_issn and r_issn and not set(s_issn) <= set(r_issn):
        out.append(_suggestion("issn-differs", "ISSN", kind="registry", values={"stored": ", ".join(s_issn), "registry": ", ".join(r_issn)},
                               stored=csl.get("ISSN")))
    for field, key in (("PMID", "pmid"), ("PMCID", "pmcid")):
        mine, theirs = _ident_key(field, csl.get(field)), _ident_key(field, reg.get(key))
        if mine and theirs and mine != theirs:
            out.append(_suggestion("identifier-differs", field, kind="registry",
                                   values={"label": field, "stored": str(csl.get(field)), "registry": str(reg.get(key))},
                                   stored=csl.get(field), change={field: reg.get(key)}))
    # Short title
    st, rts = _plain(csl.get("title-short")), [_plain(x) for x in reg.get("title_short") or [] if _plain(x)]
    if st and rts and _title_key(st) not in {_title_key(x) for x in rts}:
        out.append(_finding("title-short-differs", "title-short", kind="registry", values={"stored": st, "registry": rts[0]},
                            stored=st, registry=rts[0], change={"title-short": rts[0]}))
    # Event
    ev = reg.get("event") or {}
    s_ev = _plain(csl.get("event-title") or csl.get("event"))
    if s_ev and ev.get("name") and _name_text(s_ev) != _name_text(ev["name"]):
        field = "event-title" if csl.get("event-title") else "event"
        out.append(_finding("event-differs", field, kind="registry", values={"stored": s_ev, "registry": ev["name"]},
                            stored=s_ev, registry=ev["name"], change={field: ev["name"]}))
    # The full date, for a work cited by its date (a newspaper's, a web page's)
    cited = _cited_date(reg, preprint)
    mine = _date_of(csl, "issued")
    if ctype in DATE_TYPES and mine and cited and mine[0] == cited[0] and mine != cited[: len(mine)]:
        out.append(_finding("date-differs", "issued", kind="registry", values={"stored": "-".join(str(x) for x in mine),
                                                                              "registry": "-".join(str(x) for x in cited)},
                            stored=csl.get("issued"), registry=cited, change={"issued": {"date-parts": [cited]}}))
    # What doesn't print: suggestions only
    if mine and cited and len(mine) > 1 and len(cited) > 1 and mine[0] == cited[0] and mine[1:] != cited[1: len(mine)] \
            and ctype not in DATE_TYPES:
        out.append(_suggestion("date-detail-differs", "issued", values={"registry": "-".join(str(x) for x in cited)},
                               stored=csl.get("issued"), kind="registry"))
    s_on, r_on = _date_of(csl, "available-date"), reg.get("date_online")
    if s_on and r_on and s_on != r_on[: len(s_on)]:
        out.append(_suggestion("online-date-differs", "available-date",
                               values={"stored": "-".join(str(x) for x in s_on), "registry": "-".join(str(x) for x in r_on)},
                               stored=csl.get("available-date"), change={"available-date": {"date-parts": [r_on]}}, kind="registry"))
    sl, rl = str(csl.get("language") or "").strip(), str(reg.get("language") or "").strip()
    if sl and rl and sl.lower().split("-")[0] != rl.lower().split("-")[0]:
        out.append(_suggestion("language-differs", "language", values={"stored": sl, "registry": rl}, stored=sl,
                               change={"language": rl}, kind="registry"))
    sa, ra = _abstract_text(csl.get("abstract")), _abstract_text(reg.get("abstract"))
    if sa and ra and _fold(sa) != _fold(ra):
        out.append(_suggestion("abstract-differs", "abstract", kind="registry"))
    if ctype in PERIODICAL_TYPES and reg.get("publisher") and _plain(csl.get("publisher")) and \
            _fold(_plain(csl.get("publisher"))) != _fold(reg["publisher"]):
        out.append(_suggestion("publisher-differs", "publisher", values={"stored": _plain(csl.get("publisher")), "registry": reg["publisher"]},
                               stored=_plain(csl.get("publisher")), change={"publisher": reg["publisher"]}, kind="registry"))
    return out


def _abstract_text(v) -> str:
    t = re.sub(r"</?jats:[^>]+>|<[^>]+>", " ", str(v or ""))
    t = re.sub(r"^\s*(?:abstract|summary)\b[:.]?", "", html.unescape(t).strip(), flags=re.I)
    return re.sub(r"\s+", " ", t).strip()


def _compare(csl: dict, reg: dict, today: _dt.date, plan: dict | None = None, title_fixes: dict | None = None) -> list[dict]:
    """The stored record beside the registry's, field by field. title_fixes (when given) receives
    the title edits the registry shows ({"edits", "wraps"}) for audit() to join with the rules'."""
    out: list[dict] = []
    plan = plan or _title_plan(str(csl.get("title") or ""), set())
    ctype = str(csl.get("type") or "")
    rtype = reg.get("type") or ""
    doi = idmod.norm_doi(csl.get("DOI"))
    preprint = rule.kind(csl) == rule.PREPRINT or ctype == "article" and rtype == "article"
    software = rtype in ("software", "dataset") or ctype in ("software", "dataset")
    reg_preprint = rtype == "article" and reg.get("registry_type") in ("posted-content", "Preprint")

    # Retractions
    for u in reg.get("updates") or []:
        if u["type"] in ("retraction", "withdrawal", "removal"):
            out.append(_finding("retracted", "DOI", kind="registry", values={"date": u.get("date") or "?", "notice": u.get("doi") or ""},
                                registry=u))
        elif u["type"] == "expression-of-concern":
            out.append(_finding("concern", "DOI", kind="registry", values={"date": u.get("date") or "?", "notice": u.get("doi") or ""},
                                registry=u))
        elif u["type"] in ("correction", "erratum", "corrigendum", "addendum", "clarification"):
            out.append(_finding("corrected", "DOI", kind="registry", values={"date": u.get("date") or "?", "notice": u.get("doi") or ""},
                                registry=u))
    # DOI
    if reg.get("doi") and doi and reg["doi"] != doi:
        out.append(_finding("doi-alias", "DOI", kind="registry", values={"registry": reg["doi"]}, stored=csl.get("DOI"),
                            registry=reg["doi"], change={"DOI": reg["doi"]}, safe=True))
    if reg.get("source") == "datacite" and reg.get("concept") and (csl.get("version") or ctype == "software" or rtype == "software"):
        out.append(_finding("doi-concept", "DOI", kind="registry", values={"version": csl.get("version") or "?", "latest": reg.get("version") or "?"},
                            stored=csl.get("DOI"), registry=reg.get("relations", {}).get("has-version") or []))
    elif reg.get("version") and csl.get("version") and _version_key(csl["version"]) != _version_key(reg["version"]):
        # (a package's one DOI, CRAN's or Bioconductor's, names its newest version: an older version
        # cited with it is no error, and the registry's version is no proposal)
        package_doi = _package_doi(doi)
        out.append(_finding("version-differs", "version", kind="registry", values={"stored": csl["version"], "registry": reg["version"]},
                            stored=csl["version"], registry=reg["version"],
                            change=None if package_doi else {"version": reg["version"]}, may_be_wrong=package_doi))
    # Type
    if rtype and ctype and rtype != ctype:
        pair = {ctype, rtype}
        if pair <= {"article-journal", "article-magazine", "review"} or pair <= {"book", "chapter"} and ctype == "chapter":
            pass
        else:
            sev = "error" if ("article" in pair or "software" in pair or "dataset" in pair) else "warning"
            may = pair == {"book", "chapter"} or reg.get("registry_type") in _VAGUE_REGISTRY_TYPES
            out.append(_finding("type-differs", "type", kind="registry", severity="notice" if may else sev,
                                values={"stored": ctype, "registry": rtype}, stored=ctype, registry=rtype,
                                change={"type": rtype}, may_be_wrong=may))
    # Preprint since published
    if (preprint or reg_preprint) and reg.get("relations", {}).get("is-preprint-of"):
        pub = reg["relations"]["is-preprint-of"][0]
        out.append(_finding("preprint-published", "DOI", kind="registry", values={"doi": pub}, registry=pub))
    # A preprint whose details name no server (audit rules 7: a type row made one, and it was marked),
    # or only the organisation that runs it ("openRxiv"), or another server than its DOI's (review M3)
    if preprint and not software and not _server_named(csl, reg):
        expected = _servers_expected(csl, reg)
        if not expected and rule.server_printed(reg.get("container")):
            expected = [rule.server_printed(reg.get("container"))]
        server = expected[0] if len(expected) == 1 else ""   # (bioRxiv or medRxiv unknown: none proposed)
        shown = server or " / ".join(expected) or "?"
        named = _server_printed(csl)
        if named:
            out.append(_finding("preprint-server-differs", "container-title", kind="registry", values={"stored": named, "server": shown},
                                stored=named, registry=server or None, change={"container-title": server} if server else None))
        else:
            out.append(_finding("preprint-server-missing", "container-title", kind="registry", values={"server": shown},
                                registry=server or None, change={"container-title": server} if server else None))
    # Title and authors
    titles, t_edits, t_wraps = _compare_title(csl, reg, plan)
    out += titles
    if title_fixes is not None:
        title_fixes.update({"edits": t_edits, "wraps": t_wraps})
    out += _compare_authors(csl.get("author"), reg.get("author"), unsure=reg.get("author_unsure") or ())
    out += _compare_people(csl, reg, "editor")
    out += _compare_people(csl, reg, "translator")
    # Journal (journal articles)
    journal_like = ctype in ("article-journal", "paper-conference", "chapter") and not preprint and not software
    differs_journal = False
    if journal_like and reg.get("container"):
        stored = _plain(csl.get("container-title"))
        if not stored:
            out.append(_finding("journal-missing" if ctype == "article-journal" else "book-title-missing", "container-title",
                                kind="registry", registry=reg["container"], change={"container-title": reg["container"]}, safe=True))
        else:
            same = _same_journal(stored, reg, csl)
            # (a name that is a journal's real title, however short ("Cell", "eLife", "G3", "mBio"), is no
            # abbreviation: journalabbr.is_abbreviation)
            if same == "abbreviation" and not journalabbr.is_abbreviation(stored):
                same = "same"
            ren = _renamed(stored, fmt.year_of(csl)) or _renamed(reg["container"], fmt.year_of(csl))
            if same == "abbreviation":
                # (the registry's name offered only when it is itself a full name: never one
                # abbreviation for another)
                certain = not journalabbr.is_abbreviation(reg["container"])
                change = {"container-title": reg["container"]} if certain else None
                if change and not _plain(csl.get("container-title-short")):
                    change["container-title-short"] = stored
                out.append(_finding("journal-abbreviated", "container-title", kind="registry", values={"stored": stored, "registry": reg["container"]},
                                    stored=stored, registry=reg["container"], change=change, safe=certain))
            elif same == "same" and _plain(stored) != _plain(reg["container"]) and _plain(stored).casefold() == _plain(reg["container"]).casefold() \
                    and not _plain(reg["container"]).isupper():   # (a registry writing it in capitals says nothing)
                # (capitals only: registries lower-case journals' own styling ("GigaScience" as
                # "Gigascience", "PLoS ONE" as "PLoS One"), so the registry's form is a suggestion,
                # never ticked, and none at all when the stored one is the journal's own styling.
                # The registry can't confirm the stored capitals: a person does (registry-cannot-confirm))
                if not _own_styling(stored):
                    out.append(_suggestion("journal-case-registry", "container-title", values={"name": stored, "registry": reg["container"]},
                                           stored=stored, change={"container-title": reg["container"]}, kind="registry"))
            elif not same:
                may = bool(ren) and ren[0] == "journal-new-name" and journalabbr.normal(reg["container"]) in {
                    journalabbr.normal(r[1]) for r in RENAMED_JOURNALS}
                differs_journal = not ren
                out.append(_finding("journal-differs", "container-title", kind="registry", values={"stored": stored, "registry": reg["container"]},
                                    stored=stored, registry=reg["container"], change=None if may else {"container-title": reg["container"]},
                                    may_be_wrong=may))
    # Short name: never compared with the registry's (the journal's own form is the standard, and a
    # registry's short name is sometimes a platform's code); audit() judges it (_short_rules) and
    # takes the registry's only as a proposal for a code or another journal's name
    # Year
    sy = fmt.year_of(csl)
    reissue = False
    pr, on, iss = _year(reg.get("date_print")), _year(reg.get("date_online")), _year(reg.get("date_issued"))
    posted = _year(reg.get("date_posted"))
    want_date = _cited_date(reg, preprint)
    want = _year(want_date)
    created = _year(reg.get("date_created"))
    n_year = len(out)
    if want and sy and sy != want:
        # (the registry's own date is the doubtful one when it is years after the record's, or years
        # after the DOI was registered: a re-issue or digitisation date, Crossref giving a 1970 paper
        # the 2025 date of its re-issue (in print as well as "issued"); never proposed)
        reissue = reg.get("source") == "crossref" and not software and (want - sy > 2 or bool(created and want - created > 2))
        version_match = software and bool(csl.get("version")) and _version_key(csl.get("version")) == _version_key(reg.get("version"))
        # (the record holds the online year of a work since printed: only when the year the registry's
        # record is cited by is that print year, so that the year proposed is the one the finding names
        # (review S1c, 21 Dec 2026: a record with no volume or issue is cited by Crossref's "issued"), and
        # only the registry's online year, the year the words name (a year that is only Crossref's
        # "issued" is a year that differs))
        online_not_print = bool(pr and want == pr and sy == on and 0 < pr - sy <= 2 and not reissue)
        change = {"issued": {"date-parts": [want_date]}}
        if pr and reg.get("date_online") and reg["date_online"] != reg.get("date_print"):
            change["available-date"] = {"date-parts": [reg["date_online"]]}
        # (a year is never changed ticked: online and print are both true dates of the work, and which
        # one a reference prints is a person's choice (review S1a); a date still to come is never
        # proposed: a print issue's means the issue isn't published yet (S1b))
        future = _not_yet(want_date, today)
        if future and pr and want == pr and not version_match:
            out.append(_finding("year-print-future", "issued", kind="registry", values={"stored": sy, "date": _date_text(want_date)},
                                stored=csl.get("issued"), registry={"print": pr, "online": on, "issued": iss}))
        elif online_not_print and not future:
            out.append(_finding("year-online-not-print", "issued", kind="registry",
                                values={"stored": sy, "registry": want, "online": on, "print": want},
                                stored=csl.get("issued"), registry={"print": pr, "online": on, "issued": iss}, change=change))
        elif version_match and not reg.get("concept") and _software_year(csl, reg):
            out.append(_software_year(csl, reg))
        else:
            # (also doubtful: no print date yet on a record with a volume; an all-versions DOI's or a
            # package DOI's date, which is its newest version's)
            package = software and _package_doi(doi) and not version_match
            may = (not pr and bool(csl.get("volume")) and sy > want) or reissue or bool(reg.get("concept")) or package or future
            out.append(_finding("year-differs", "issued", kind="registry", values={"stored": sy, "registry": want},
                                stored=csl.get("issued"), registry={"print": pr, "online": on, "issued": iss, "posted": posted},
                                change=None if (reissue or package or future) else change, may_be_wrong=may))
    elif want and not sy:
        future = _not_yet(want_date, today)
        if future and pr and want == pr:
            out.append(_finding("year-print-future", "issued", kind="registry", values={"stored": "", "date": _date_text(want_date)},
                                registry={"print": pr, "online": on, "issued": iss}))
        else:
            # (a year put in where there is none: never ticked either (review S1a); never a date to come)
            out.append(_finding("year-missing", "issued", kind="registry", registry=want,
                                change=None if future else {"issued": {"date-parts": [want_date]}}))
    # (the registry's own dates disagree on the year (print 2021, online and the issue 2020): which one the
    # reference prints is a person's decision, never the registry's alone (audit rules 7, 22 Dec 2026). A
    # year finding already asks it; otherwise this one does, remembered once set aside)
    doubt = _year_doubt(csl, reg, preprint)
    if doubt is not None and not any(f["field"] == "issued" for f in out[n_year:]):
        out.append(doubt)
    # Volume, issue, pages (journal articles)
    differs_place = False
    if journal_like:
        for field, key, fid in (("volume", "volume", "volume-differs"), ("issue", "issue", "issue-differs")):
            sv, rv = str(csl.get(field) or "").strip(), str(reg.get(key) or "").strip()
            if rv and not sv:
                out.append(_finding("volume-missing" if field == "volume" else "issue-missing", field, kind="registry",
                                    values={"registry": rv}, registry=rv, change={field: rv}, safe=True))
            elif sv and rv and _norm_num(sv) != _norm_num(rv):
                differs_place = differs_place or (field == "volume" and not reissue)
                out.append(_finding(fid, field, kind="registry", values={"stored": sv, "registry": rv}, stored=sv, registry=rv,
                                    change=None if reissue else {field: rv}, may_be_wrong=reissue))
        sp = str(csl.get("page") or "").strip()
        sa = str(csl.get("article-number") or "").strip()
        rp, ra = str(reg.get("page") or "").strip(), str(reg.get("article_number") or "").strip()
        # (an "article number" that is the DOI's own suffix, "s13742-015-0047-8": a publisher's id
        # deposited in its place, not the number the journal prints; compared in ASCII only: a Kelvin sign
        # is no "k", review n1 of 22 Dec 2026)
        suffix = idmod.norm_doi(reg.get("doi") or csl.get("DOI") or "").split("/", 1)[-1]
        if ra and not rp and suffix and idmod.ascii_lower(ra) == idmod.ascii_lower(suffix):
            ra = ""
        # (a lone page the registry writes as a range, "305-305": never proposed doubled, its page proposed alone;
        # a record holding that page alone is held until a person keeps it (pages-registry-doubled): end-to-end
        # test of 23 Dec 2026, a pre-ticked row turned "305" into "305-305"; rules 11)
        # Only the lone page against it (or none) is read so; a record's own range against it ("305-306") is
        # compared with the registry's range as before, its proposal the lone page (review S3 of 23 Dec 2026)
        lone = _doubled_page(rp)
        rp_raw = rp
        lone_case = bool(lone) and ((not sp and not sa) or (bool(sp) and _norm_num(sp) in (_norm_num(rp_raw), _norm_num(lone)))
                                    or (not sp and bool(sa) and _norm_num(sa) in (_norm_num(rp_raw), _norm_num(lone))))
        # (an article number that is the lone page, no page stored: a lone case too, the same as the page (review G1))
        if lone_case:
            rp = lone
        theirs = rp or ra
        if theirs and not sp and not sa:
            change = {"page": rp} if rp else {"article-number": ra, "page": ra}
            out.append(_finding("pages-missing", "page", kind="registry", values={"registry": theirs}, registry=theirs, change=change, safe=True))
        elif theirs and (sp or sa):
            mine = sp or sa
            a1, b1 = _pages(mine)
            a2, b2 = _pages(rp) if rp else (_norm_num(ra), "")
            same = (a1, b1) == (a2, b2) or _norm_num(mine) in {_norm_num(rp), _norm_num(ra)} - {""} \
                or (sa and _norm_num(sa) in {_norm_num(rp), _norm_num(ra)} - {""})
            if lone_case:
                # (the record's page, or its article number when it has no page (review G1): held as the lone page is)
                same = _norm_num(mine) == _norm_num(rp_raw)   # (the record holds the registry's own doubled form: the same)
                if not same:
                    out.append(_finding("pages-registry-doubled", "page", kind="registry", values={"stored": mine, "registry": rp_raw},
                                        stored=mine, registry=rp_raw, may_be_wrong=True))
                    same = True   # (said: no other pages finding, and no value to tick)
            if not same:
                if a1 == a2 and not b1 and b2:
                    out.append(_finding("pages-start-only", "page", kind="registry", values={"stored": mine, "registry": rp},
                                        stored=mine, registry=rp, change={"page": rp}, safe=True))
                elif a1 == a2 and b1 and not b2:
                    out.append(_finding("pages-registry-start-only", "page", kind="registry", values={"stored": mine, "registry": theirs},
                                        stored=mine, registry=theirs, may_be_wrong=True))
                else:
                    differs_place = differs_place or not reissue
                    change = {"page": lone or rp} if rp else {"page": ra, "article-number": ra}
                    out.append(_finding("pages-differs", "page", kind="registry", values={"stored": mine, "registry": theirs},
                                        stored=mine, registry=theirs, change=None if reissue else change, may_be_wrong=reissue))
    # Publisher (where styles print it: a journal article's is a suggestion, _compare_more)
    if ctype not in PERIODICAL_TYPES and reg.get("publisher"):
        sp_ = _plain(csl.get("publisher"))
        if not sp_ and ctype not in ("book", "chapter", "report", "thesis", "software", "dataset"):
            pass
        elif not sp_:
            out.append(_finding("publisher-missing", "publisher", kind="registry", severity="notice", registry=reg["publisher"],
                                change={"publisher": reg["publisher"]}, safe=True))
        elif _fold(re.sub(r"\(.*?\)|\b(?:inc|ltd|llc|gmbh|co|bv)\b\.?", "", sp_, flags=re.I)) != \
                _fold(re.sub(r"\(.*?\)|\b(?:inc|ltd|llc|gmbh|co|bv)\b\.?", "", reg["publisher"], flags=re.I)):
            out.append(_finding("publisher-differs", "publisher", kind="registry", values={"stored": sp_, "registry": reg["publisher"]},
                                stored=sp_, registry=reg["publisher"], change={"publisher": reg["publisher"]},
                                may_be_wrong=not _HOSTNAME.match(sp_)))
    out += _compare_more(csl, reg, preprint or reg_preprint)
    out += _short_of_another(csl, reg)
    # An all-versions DOI's record describes its latest version, not necessarily the one cited
    if reg.get("concept"):
        for f in out:
            if f["id"] in ("authors-differ", "author-given", "author-given-missing", "author-particle", "authors-et-al",
                           "title-differs", "title-case", "year-differs", "publisher-differs", "editors-differ", "editor-missing",
                           "date-differs"):
                f["registry_may_be_wrong"] = True
    # A DOI that names another work: a notice, a review or comment, a yearbook's copy (each alone), or two of
    # another journal, title, year, first author, volume or pages (audit rules 7, 22 Dec 2026). Never set
    # aside (NEVER_SETTLED): the DOI is put right, or the record
    strong, weak = other_work_reasons(csl, reg, out)
    if strong or len(weak) >= 2:
        out.append(_finding("doi-other-work", "DOI", kind="registry", stored=csl.get("DOI"), registry=reg.get("doi"),
                            detail=[SIGNS[w] for w in strong + weak]))
        out[-1]["reasons"] = strong + weak
    return out


# The audit -------------------------------------------------------------------------------------

_ORDER = {s: i for i, s in enumerate(SEVERITIES)}


def _sort_key(f: dict):
    return (f.get("dismissed", False), _ORDER.get(f["severity"], 9), f["kind"] != "registry",
            FIELD_ORDER.index(f["field"]) if f["field"] in FIELD_ORDER else 99)


def _merge(findings: list[dict]) -> list[dict]:
    """One finding per (id, field): the registry's (with its proposal) over the rule's. A page's finding is
    one per page route too (its host, how it was read): a hold carried from the publisher's own page stays
    beside another site's, each settled only by its own page (review B5 of L4). A notice (NOTICE_IDS) is one
    finding per notice (its own sig): two an index or registry lists are two, so setting one aside never
    settles the other (rules 12, P2 review B2)."""
    by: dict[tuple, dict] = {}
    for f in findings:
        k = (f["id"], f["field"], f["values"].get("n"))
        if f["id"] in NOTICE_IDS:
            k += (f["sig"],)
        if f.get("evidence") == "page" and isinstance(f.get("registry"), dict):
            k += _page_route(f["registry"].get("from"), f["registry"].get("how"))
        have = by.get(k)
        if have is None:
            by[k] = f
        elif f["kind"] == "registry" and (have["kind"] != "registry" or f.get("change") and not have.get("change")):
            if have["kind"] == "rule" and not f.get("stored") and have.get("stored") is not None:
                f = {**f, "stored": have["stored"]}
                f["sig"] = _sig(f)
            by[k] = f
    return list(by.values())


def _join_title_fixes(findings: list[dict], csl: dict, plan: dict, fixes: dict) -> None:
    """One proposed title for every title finding the registry agrees in wording with: the rules'
    fixes and the registry's (its capitals and italics win where both touch a word). A registry
    title in other words ("title-differs") keeps its own proposal."""
    if any(f["id"] == "title-differs" for f in findings) or not fixes or fixes.get("edits") is None:
        return
    edits = dict(plan["edits"])
    for k, ch in (fixes.get("edits") or {}).items():
        edits[k] = ch
    wraps = list(plan["wraps"]) + list(fixes.get("wraps") or [])
    new = _build_title(plan["base"], edits, wraps, plan["tidy"])
    raw = str(csl.get("title") or "")
    for f in findings:
        if f["field"] != "title" or (f["id"] == "title-case" and f["registry_may_be_wrong"]):
            continue
        f["change"] = {"title": new} if new != raw else None
        if f.get("change") is None:
            f.pop("change", None)


def url_prints(csl: dict) -> bool:
    """Whether the record's reference prints its address: URL_PRINTED_TYPES, or a chapter with an
    address and no DOI."""
    ctype = str((csl or {}).get("type") or "")
    return ctype in URL_PRINTED_TYPES or (ctype == "chapter" and not str((csl or {}).get("DOI") or "").strip())


def printed_fields(csl: dict) -> list[str]:
    """The details of a record the mark has to confirm: every fingerprinted detail it holds that a
    style can print, but those NOT_CONFIRMED, a periodical article's publisher, the IDENTIFIERS, the
    URL where the reference doesn't print it (url_prints) (all compared where the registry has them,
    as suggestions that never block) and OWN_FACTS (never compared)."""
    csl = csl or {}
    ctype = str(csl.get("type") or "")
    out = []
    for f in FINGERPRINT_FIELDS[FINGERPRINT_VERSION]:
        v = csl.get(f)
        if v in (None, "", [], {}) or f in NOT_CONFIRMED or f in IDENTIFIERS or f in OWN_FACTS:
            continue
        if ctype in PERIODICAL_TYPES and f in PERIODICAL_UNPRINTED:
            continue
        if f == "URL" and not url_prints(csl):
            continue
        out.append(f)
    return out


def _ascii_text(v) -> bool:
    """Whether a value as held (a text, or a list of them) is plain ASCII throughout."""
    return all(str(x).isascii() for x in v) if isinstance(v, list) else str(v if v is not None else "").isascii()


def _ident_key(field: str, v) -> str:
    """A PMID or PMCID as compared ("PMC123", "pmc123" and "123" alike for a PMCID)."""
    s = str(v or "").strip()
    if field == "PMCID":
        m = re.match(r"^(?:PMC)?(\d+)$", s, re.I)
        return f"PMC{m.group(1)}" if m else s.upper()
    return s


def _url_key(u) -> str:
    s = str(u or "").strip().rstrip("/")
    # (ASCII letters only, in any case: "doı.org" with a dotless i, or a Kelvin sign in a host, is
    # another address: review of 22 Dec 2026)
    s = re.sub(r"^https?://(?:www\.)?", "", s, flags=re.I | re.A)
    m = re.match(r"^(?:dx\.)?doi\.org/(10\..+)$", s, re.I | re.A)
    if m:
        return "doi:" + idmod.norm_doi(urllib.parse.unquote(m.group(1)))
    host, _, rest = s.partition("/")
    return idmod.ascii_lower(host) + "/" + rest


def _agreement(csl: dict, reg: dict, preprint: bool) -> set:
    """The printed details the registry's record confirms: each the same as the registry's own value
    (as it prints). A detail the registry doesn't give, or gives otherwise, isn't confirmed here: a
    finding says what differs, and registry-cannot-confirm what the registry doesn't give."""
    out: set = set()
    if not reg or reg.get("concept"):
        return out   # (an all-versions DOI's record is its newest version's: it confirms no cited version)
    ctype = str(csl.get("type") or "")
    doi = idmod.norm_doi(csl.get("DOI"))
    if reg.get("type") and ctype == reg["type"] and reg.get("registry_type") not in _VAGUE_REGISTRY_TYPES:
        out.add("type")
    if reg.get("doi") and doi == reg["doi"] and idmod.ascii_lower(csl.get("DOI")) == doi and str(csl.get("DOI")).isascii():
        out.add("DOI")   # (the DOI alone: one held with "https://doi.org/" or "doi:" prints so, and isn't confirmed)
    if csl.get("title") and _end_stop(_title_key(csl["title"])) in {_end_stop(_title_key(v)) for v in _title_variants(reg)}:
        out.add("title")   # (the whole title: with the subtitle the registry gives)
    if _authors_agree(csl.get("author"), reg.get("author"), reg.get("author_unsure")):
        out.add("author")
    for f in ("editor", "translator"):
        if csl.get(f) and _authors_agree(csl.get(f), reg.get(f)):
            out.add(f)
    stored_c, reg_c = _plain(csl.get("container-title")), _plain(reg.get("container"))
    if stored_c and reg_c and _name_text(stored_c) == _name_text(reg_c):
        out.add("container-title")
    elif stored_c and not reg_c and preprint and rule.server_printed(stored_c) == stored_c and _server_named(csl, reg):
        out.add("container-title")   # (a preprint server's DOI names its server: the one it is on (review M3))
    for field in SHORT_JOURNAL_FIELDS:
        if _short_confirmed(_plain(csl.get(field)), reg):
            out.add(field)
    for f in ("volume", "issue"):
        sv, rv = str(csl.get(f) or "").strip(), str(reg.get(f) or "").strip()
        if sv and rv and _norm_num(sv) == _norm_num(rv) and not re.match(r"^(?:vol|no|issue)\b", sv, re.I):
            out.add(f)
    rp, ra = str(reg.get("page") or "").strip(), str(reg.get("article_number") or "").strip()
    suffix = (reg.get("doi") or doi or "").split("/", 1)[-1]
    if ra and suffix and idmod.ascii_lower(ra) == idmod.ascii_lower(suffix):
        ra = ""   # (a publisher's id deposited as the article number: not what the journal prints; ASCII only)
    sp, sa = str(csl.get("page") or "").strip(), str(csl.get("article-number") or "").strip()
    if sp and ((rp and _pages(sp) == _pages(rp)) or (ra and _norm_num(sp) == _norm_num(ra))):
        out.add("page")
    if sa and ((ra and _norm_num(sa) == _norm_num(ra)) or (not ra and rp and "-" not in rp and _norm_num(sa) == _norm_num(rp))):
        out.add("article-number")   # (the registry's article number, or the number it gives as the page)
    if _issued_confirmed(csl, reg, preprint):
        out.add("issued")
    if _plain(csl.get("publisher")) and reg.get("publisher") and _name_text(_plain(csl.get("publisher"))) == _name_text(reg["publisher"]):
        out.add("publisher")
    if _plain(csl.get("publisher-place")) and reg.get("publisher_place") and \
            _name_text(_plain(csl.get("publisher-place"))) == _name_text(reg["publisher_place"]):
        out.add("publisher-place")
    se, re_ = str(csl.get("edition") or "").strip(), str(reg.get("edition") or "").strip()
    if se and re_ and re.sub(r"\D", "", se) and re.sub(r"\D", "", se) == re.sub(r"\D", "", re_):
        out.add("edition")
    if str(csl.get("version") or "").strip() and reg.get("version") and _version_key(csl["version"]) == _version_key(reg["version"]):
        out.add("version")
    url = str(csl.get("URL") or "").strip()
    if url and (_url_key(url) == "doi:" + doi or _url_key(url) in {_url_key(u) for u in reg.get("urls") or []}):
        out.add("URL")
    # (an identifier with a character outside ASCII, a digit of another script, an invisible
    # character, prints as held: never confirmed, whatever it is read as (review of 22 Dec 2026))
    s_isbn, r_isbn = _isbns(csl.get("ISBN")), _isbns(reg.get("isbn"))
    if s_isbn and r_isbn and set(s_isbn) <= set(r_isbn) and _ascii_text(csl.get("ISBN")):
        out.add("ISBN")
    s_issn, r_issn = journalabbr.issns(csl.get("ISSN")), journalabbr.issns(reg.get("issn"))
    if s_issn and r_issn and set(s_issn) <= set(r_issn) and _ascii_text(csl.get("ISSN")):
        out.add("ISSN")
    for field, key in (("PMID", "pmid"), ("PMCID", "pmcid")):
        if _ident_key(field, csl.get(field)) and _ident_key(field, csl.get(field)) == _ident_key(field, reg.get(key)) \
                and _ascii_text(csl.get(field)):
            out.add(field)
    st = _plain(csl.get("title-short"))
    title = _plain(csl.get("title"))
    if st and (_title_key(st) in {_title_key(x) for x in reg.get("title_short") or []} or
               ("title" in out and st in (title, re.split(r"\s*[:?.]\s+", title, maxsplit=1)[0]))):
        out.add("title-short")   # (the registry's short title, or the main title of a title it confirmed)
    ev = reg.get("event") or {}
    for f, k in (("event-title", "name"), ("event", "name"), ("event-place", "location")):
        if _plain(csl.get(f)) and ev.get(k) and _name_text(_plain(csl.get(f))) == _name_text(ev[k]):
            out.add(f)
    return out


def _short_confirmed(short: str, reg: dict) -> bool:
    """Whether the registry's record confirms a short journal name: the registry's own short name, the
    NLM list's for the registry's journal (by its ISSN, else its name), or the journal's full name,
    full stops and spaces aside. Nothing else: a name that only looks like the journal's shortened
    ("Mol. Biol." for Molecular Biotechnology, "Proc. Natl. Acad. Sci. UK") is a person's to confirm
    (review N4, 21 Dec 2026)."""
    if not short or not reg:
        return False
    reg_c = _plain(reg.get("container"))
    forms = [_plain(x) for x in reg.get("container_short") or []] + [reg_c]
    forms.append(journalabbr.lookup(title=reg_c or None, issn=reg.get("issn")) or "")
    return any(x and _short_letters(x) == _short_letters(short) for x in forms)


def _short_of_another(csl: dict, reg: dict) -> list[dict]:
    """A short journal name that the NLM list gives another journal, when the list knows the
    registry's journal by another short name ("Mol. Biol." for Molecular Biotechnology, NLM "Mol
    Biotechnol"): one finding per field that holds it, the registry's or the list's form proposed,
    never ticked. (A name the list doesn't know is a person's to confirm: registry-cannot-confirm.)"""
    out = []
    reg_c = _plain(reg.get("container"))
    form = journalabbr.lookup(title=reg_c or None, issn=reg.get("issn"))
    if not form:
        return out
    reg_issns = set(journalabbr.issns(reg.get("issn")))
    for field in SHORT_JOURNAL_FIELDS:
        short = _plain(csl.get(field))
        if not short or _short_confirmed(short, reg) or journalabbr.normal(short) == journalabbr.normal(form):
            continue
        others = [o for o in journalabbr.journals_of(short)
                  if not (reg_issns & set(o["issn"])) and o["normal"] != journalabbr.normal(reg_c)]
        if not others or len(others) != len(journalabbr.journals_of(short)):
            continue
        proposal = _registry_short(reg, csl)
        f = _finding("short-journal-another", field, kind="registry", values={"short": short, "other": others[0]["title"], "form": form},
                     stored=short, registry=form, change={field: proposal or form})
        f["proposal_from"] = "registry" if proposal else "nlm"
        out.append(f)
    return out


def _issued_confirmed(csl: dict, reg: dict, preprint: bool) -> str:
    """How far the registry confirms the date, as it prints: "date" (every part held: the year, and
    the month and day where the record has them, or, for DATE_TYPES, whose reference prints the whole
    date, the registry's whole date), "year" (the year, all a reference of another type prints; its
    month or day not the registry's: date-detail-differs says so, never a confirmation), or "" (the
    year differs, or there is nothing to compare). Review N5, 21 Dec 2026."""
    cited = _cited_date(reg, preprint)
    mine = _date_of(csl, "issued")
    if not mine or not cited or mine[0] != cited[0]:
        return ""
    if str(csl.get("type") or "") in DATE_TYPES:
        return "date" if mine == cited else ""
    return "date" if mine == cited[: len(mine)] else "year"


# Form-only differences (review of 23 Dec 2026) ---------------------------------------------------------
#
# A detail the registry confirms may still be written in another form than the registry's: a dash, the
# quotation marks, an initial's full stop, a page range written short, the article number in the page
# slot. Such a difference doesn't hold the mark back (whether it should is the owner's decision to come),
# but a mark never hides one: each is a quiet note on the record ("form-only", a suggestion that never
# changes the registry's status or what the indexes confirm), and the report lists them ("form_only").

_FORM_QUOTES = "'\"\u2018\u2019\u201a\u201b\u201c\u201d\u201e\u201f\u2032\u2033`\u00b4\u00ab\u00bb"


def _form_kinds(a: str, b: str) -> list[str]:
    """How a record's text and the registry's, which read the same, differ in form (SIGNS "form-…")."""
    a, b = str(a or ""), str(b or "")
    if a == b:
        return []
    kinds = []
    if _TAG.findall(a) != _TAG.findall(b):
        kinds.append("form-markup")
    pa, pb = html.unescape(_TAG.sub("", a)), html.unescape(_TAG.sub("", b))
    if [c for c in pa if c in _FORM_QUOTES] != [c for c in pb if c in _FORM_QUOTES]:
        kinds.append("form-quotes")
    if [c for c in pa if c in _DASHES + "-"] != [c for c in pb if c in _DASHES + "-"]:
        kinds.append("form-dash")
    if pa.rstrip().endswith(".") != pb.rstrip().endswith("."):
        kinds.append("form-end")
    if re.sub(r"\s+", " ", pa).strip() != pa or re.sub(r"\s+", " ", pb).strip() != pb \
            or re.sub(r"\s+", "", pa) == re.sub(r"\s+", "", pb) and pa != pb:
        kinds.append("form-spaces")
    if pa.casefold() == pb.casefold() and pa != pb:
        kinds.append("form-case")
    return kinds or ["form-characters"]


def _form_person(p: dict) -> str:
    return _person_text(p) + (f", {p['suffix']}" if p.get("suffix") else "")


def form_only(csl: dict, reg: dict | None, agreed) -> list[dict]:
    """The printed details the registry confirms (agreed: _agreement's) that the record writes in another
    form than the registry: [{"field", "kinds" [SIGNS ids], "stored", "registry"}] (texts as they
    print). Never a finding: shown as a note (form-only), listed in the report."""
    if not reg:
        return []
    out = []

    def add(field, stored, registry, kinds=None):
        kinds = kinds if kinds is not None else _form_kinds(stored, registry)
        if kinds:
            out.append({"field": field, "kinds": kinds, "stored": str(stored), "registry": str(registry)})
    printed = set(printed_fields(csl))
    for field in [f for f in FIELD_ORDER if f in agreed and f in printed] + sorted(f for f in agreed if f in printed and f not in FIELD_ORDER):
        v = csl.get(field)
        if field == "title":
            reg_t = next((t for t in _title_variants(reg) if _end_stop(_title_key(t)) == _end_stop(_title_key(v))), _registry_title(reg))
            add(field, v, reg_t)
        elif field in ("author", "editor", "translator"):
            people, theirs = _dicts(v), _dicts(reg.get(field))
            kinds, a_txt, b_txt = [], [], []
            for sp, rp in zip(people, theirs):
                a, b = _form_person(sp), _form_person(rp)
                if a != b:
                    k = _form_kinds(a, b)
                    if sp.get("given") and rp.get("given") and _given_check(sp.get("given"), rp.get("given")) == "same" \
                            and str(sp.get("given")) != str(rp.get("given")):
                        k = ["form-initials"] + [x for x in k if x not in ("form-spaces", "form-end", "form-characters")]
                    kinds += k
                    a_txt.append(a)
                    b_txt.append(b)
            if kinds:
                add(field, "; ".join(a_txt), "; ".join(b_txt), list(dict.fromkeys(kinds)))
        elif field == "container-title":
            add(field, _plain(v), _plain(reg.get("container")))
        elif field == "page":
            rp, ra = str(reg.get("page") or "").strip(), str(reg.get("article_number") or "").strip()
            sp = str(v or "").strip()
            if rp and _pages(sp) == _pages(rp):
                k = [] if sp == rp else [x for x in _form_kinds(sp, rp) if x != "form-characters"]
                a1, b1 = re.match(r"^[^-]+-(.+)$", _norm_num(sp)), re.match(r"^[^-]+-(.+)$", _norm_num(rp))
                if a1 and b1 and len(a1.group(1)) != len(b1.group(1)):
                    k.append("form-range")
                if sp != rp:
                    add(field, sp, rp, k or ["form-characters"])
            elif ra:
                add(field, sp, ra, ["form-locator"])
        elif field == "article-number":
            ra, rp = str(reg.get("article_number") or "").strip(), str(reg.get("page") or "").strip()
            sa = str(v or "").strip()
            if ra and _norm_num(sa) == _norm_num(ra):
                add(field, sa, ra)
            elif rp:
                add(field, sa, rp, ["form-locator"])
        elif field in ("volume", "issue", "publisher", "publisher-place", "edition"):
            key = {"publisher-place": "publisher_place"}.get(field, field)
            add(field, str(v or ""), str(reg.get(key) or ""))
        elif field == "DOI":
            if str(v or "").strip() != str(reg.get("doi") or "") and idmod.ascii_lower(str(v or "").strip()) == reg.get("doi"):
                add(field, str(v).strip(), reg.get("doi"), ["form-case"])
    return out


def _form_suggestions(notes: list[dict]) -> list[dict]:
    """form_only's differences as quiet notes, one per detail (never blocking: _NOT_A_DIFFERENCE)."""
    out = []
    for n in notes:
        sg = _suggestion("form-only", n["field"], kind="registry", values={"stored": n["stored"], "registry": n["registry"]},
                         stored=n["stored"])
        sg["detail"] = [SIGNS[k] for k in n["kinds"] if k in SIGNS]
        sg["kinds"] = list(n["kinds"])
        sg["sig"] = _sig(sg)
        out.append(sg)
    return out


# Audit rules 7 (22 Dec 2026): what the indexes alone can't settle --------------------------------------
#
# A measured comparison of a real library with an independent check found wrong references marked
# verified because the registry's record agreed with them: the registry's own dates disagreeing on the
# year, a first page only on both sides, an erratum's DOI, a chapter's series taken for its book, titles in
# capitals or cut short. These helpers say where the indexes can't be relied on alone: the detail then
# waits for a person (registry-cannot-confirm, or a finding of its own), and no repair from such a record
# starts ticked or is ticked by Tick All (tick_level).

# Findings about the indexes themselves (their dates disagree, a second index differs): they hold the
# mark until a person decides, but don't make the registry "differ" from the record (_settle)
_NOT_A_REGISTRY_DIFFERENCE = ("year-dates-differ", "index-differs", "index-correction", "preprint-versions-differ",
                              # (rules 11: evidence that disagrees blocks; it says nothing of the registry)
                              "pdf-differs", "page-differs", "pdf-title-case", "evidence-hold-unreadable")
# The types a mark may come from the indexes alone: journal articles, and preprints on a server named
# (markable_type). Every other type (books, chapters, reports, theses, software, datasets, web pages,
# conference papers…) is confirmed by a person, detail by detail (the owner's decision, 22 Dec 2026)
INDEX_TYPES = ("article-journal",)


def markable_type(csl: dict, reg: dict | None = None) -> bool:
    """Whether a record's type may be confirmed by the indexes alone: a journal article, or a preprint on
    a server its DOI and its details both name. Everything else waits for a person."""
    csl = csl or {}
    ctype = str(csl.get("type") or "")
    if ctype in INDEX_TYPES:
        return True
    if ctype == "article":
        server = rule.server_of_doi(csl.get("DOI"))
        return bool(server) and _server_named(csl, reg)
    return False


def _server_printed(csl: dict) -> str:
    """The preprint server a record's details name as it prints (its journal, or its publisher): a
    server's own name (rule.server_printed), never the organisation that runs it ("openRxiv": review M3,
    23 Dec 2026), never the word "preprint"."""
    return rule.server_printed(_plain(csl.get("container-title"))) or rule.server_printed(_plain(csl.get("publisher")))


def _servers_expected(csl: dict, reg: dict | None) -> list[str]:
    """The servers a preprint's DOI may be on: its server's own answer's (kept with the second index's:
    bioRxiv or medRxiv, which share their DOI prefixes), else the DOI's (both, for those shared
    prefixes), else [] (no server known)."""
    srv = second_server(reg)
    if srv and srv.get("server") in secondindex.SERVER_SOURCES:
        return ["medRxiv" if srv["server"] == "medrxiv" else "bioRxiv"]
    doi = idmod.norm_doi((csl or {}).get("DOI"))
    server = rule.server_of_doi(doi)
    if not server:
        return []
    return list(rule.SHARED_PREFIX_SERVERS) if rule.shared_prefix(doi) else [server]


def _server_named(csl: dict, reg: dict | None = None) -> bool:
    """Whether a preprint's details name its server as it prints (_server_printed), and that server is the
    one its DOI is on (_servers_expected; bioRxiv or medRxiv by the server's own answer when kept)."""
    named = _server_printed(csl)
    if not named:
        return False
    expected = _servers_expected(csl, reg)
    return not expected or named.casefold() in {x.casefold() for x in expected}


def _caps_run(text) -> bool:
    """Text set in capitals: three words of capitals in a row (roman numerals aside), or a text all in
    capitals with a word of four letters or more ("LEAF SHAPE", "GROWTH AND ORGANIZED DEVELOPMENT")."""
    words = re.findall(r"[^\W\d_]{2,}", _plain(text))
    if not words:
        return False
    caps = [w.isupper() and not re.fullmatch(r"[IVXLCDM]+", w) for w in words]
    run = best = 0
    for c in caps:
        run = run + 1 if c else 0
        best = max(best, run)
    return best >= 3 or (all(caps) and any(len(w) >= 4 for w in words))


def _people_caps(people) -> bool:
    """A person's family name, or given names that are more than initials, in capitals ("SMITH", "JANE")."""
    for p in _dicts(people):
        fam = re.sub(r"[^\w]", "", str(p.get("family") or ""))
        given = str(p.get("given") or "")
        if len(fam) >= 3 and fam.isupper():
            return True
        if any(len(w) >= 3 and w.isupper() for w in re.findall(r"[^\W\d_]+", given)):
            return True
    return False


def _formula(plain: str) -> bool:
    """A chemical formula or a pathway's name with a number ("CO2", "H2O", "C3", "C 3"): subscripts no index
    carries."""
    return any(_FORMULA.match(t) for t in re.findall(r"[A-Za-z0-9]+", plain)) or bool(re.search(r"\bC \d\b", plain))


def index_limits(csl: dict, reg: dict | None) -> dict:
    """{field: why} for the printed details the indexes can't confirm as they print, whatever they say:
    "capitals" (a title or a name in capitals, on either side), "glued" (a word glued to the next, or to
    markup: "forBramblecap"), "italics" (a phrase commonly in italics: "de novo"), "formula" (a
    formula's subscripts: "CO2"), "particle" (a particle left at the end of the given names: "Ada Di" +
    "Vantoro"), "first-page" (one page where the registry gives no last page either, and no article
    number: a first page only), "type" (a type the indexes don't confirm alone: markable_type)."""
    csl, reg = csl or {}, reg or {}
    out: dict = {}
    if not markable_type(csl, reg):
        return {f: "type" for f in printed_fields(csl)}
    title = str(csl.get("title") or "")
    plain = _plain(title)
    if title:
        reg_title = _registry_title_rules10(reg)   # (review S1: the tags as rules 10 saw them)
        if _caps_run(plain) or _caps_run(reg_title):
            out["title"] = "capitals"
        elif _GLUED.search(title) or _GLUED.search(reg_title):
            out["title"] = "glued"
        elif _ITALIC_PHRASE.search(plain):
            out["title"] = "italics"
        elif _formula(plain):
            out["title"] = "formula"
    if csl.get("author"):
        if _people_caps(csl.get("author")) or _people_caps(reg.get("author")):
            out["author"] = "capitals"
        elif any(_TRAILING_PARTICLE.search(str(p.get("given") or "")) for p in _dicts(csl.get("author")) + _dicts(reg.get("author"))):
            out["author"] = "particle"
    sp = str(csl.get("page") or "").strip()
    if sp and not str(csl.get("article-number") or "").strip() and not _pages(sp)[1] and not str(reg.get("article_number") or "").strip() \
            and not _pages(str(reg.get("page") or ""))[1]:
        out["page"] = "first-page"
    return out


def back_file(reg: dict | None, year: int | None) -> bool:
    """Whether the registry's record was deposited years after the work (a back file's digitisation: its
    DOI registered more than two years after the year cited): its journal's name is the name it has now,
    no evidence of the name the work was published under (a 1988 paper's journal since renamed)."""
    created = _year((reg or {}).get("date_created"))
    return bool(created and year and created - year > 2)


def registry_years(reg: dict | None) -> list[int]:
    """The years a registry's own dates give for the work (print, online, issued, the journal issue's,
    "published"), a digitisation's dates aside (a date in the year the DOI was registered, or later, when
    that was years after the work)."""
    reg = reg or {}
    if reg.get("source") != "crossref":
        return []
    if isinstance(reg.get("year_dates"), list):
        return sorted(int(y) for y in reg["year_dates"] if isinstance(y, int))   # (capture's own reading: lookup.crossref_years)
    years = []
    for k in ("date_print", "date_online", "date_issued", "date_issue", "date_published"):
        y = _year(reg.get(k))
        if y and y not in years:
            years.append(y)
    created = _year(reg.get("date_created"))
    if years and created and created - min(years) > 2:
        years = [y for y in years if y < created - 1]
    return sorted(years)


def _year_doubt(csl: dict, reg: dict, preprint: bool) -> dict | None:
    """year-dates-differ: the registry's own dates give more than one year (Crossref's "issued" 2020, its
    print date 2021, the journal issue's 2020): the registry can't say which year the reference prints."""
    if preprint or str(csl.get("type") or "") in ("software", "dataset") or reg.get("concept"):
        return None
    years = registry_years(reg)
    if len(years) < 2:
        return None
    return _finding("year-dates-differ", "issued", kind="registry", values={"years": ", ".join(str(y) for y in years)},
                    stored=csl.get("issued"), registry={"years": years})


# Crossref's update-to kinds that are the same work again (a newer version or edition), never a notice
SAME_WORK_UPDATES = ("new-version", "new-edition")


def other_work_reasons(csl: dict, reg: dict | None, findings: list | None = None) -> tuple[list, list]:
    """Why a DOI's registry record may be another item than the record cites: (strong, weak) lists of
    SIGNS ids. Strong, each alone: "notice" (Crossref's "update-to", a correction's or erratum's title or
    type), "about-other" (a peer review, or a review, comment, reply or supplement about another work),
    "yearbook" (a yearbook's, abstracts' or highlights' record of the paper). Weak (two make it another
    work): "other-journal", "other-title", "other-year", "other-author", "other-place". findings: the
    comparison's, read for the weak ones (None: the strong ones only)."""
    csl, reg = csl or {}, reg or {}
    strong, weak = [], []
    rtitle, stitle = _plain(_registry_title(reg)), _plain(csl.get("title"))
    # (Crossref's "update-to": this DOI's record updates another work; a newer version or edition of the
    # same work is the work itself, never a notice (review S4, 23 Dec 2026); any other kind, one not
    # known among them, is: the blocking reading wins)
    notices = [u for u in reg.get("update_to") or [] if not (isinstance(u, dict) and str(u.get("type") or "").replace("_", "-") in SAME_WORK_UPDATES)]
    if notices or str(reg.get("registry_type") or "").lower() in rule.NOTICE_TYPES \
            or (rule.NOTICE_TITLE.match(rtitle) and not rule.NOTICE_TITLE.match(stitle)):
        strong.append("notice")
    second = (reg.get("second") or {}).get("record") if isinstance(reg.get("second"), dict) else None
    types = {str(t).strip().lower() for t in ((second or {}).get("pub_types") or [])}
    if types & set(secondindex.OTHER_WORK_PUB_TYPES) and not rule.NOTICE_TITLE.match(stitle):
        strong.append("notice")   # (the second index types its record of the DOI as a notice: audit rules 8)
    if reg.get("registry_type") == "peer-review" or reg.get("about_other") \
            or (_ABOUT_OTHER_TITLE.match(rtitle) and not _ABOUT_OTHER_TITLE.match(stitle)):
        strong.append("about-other")
    if _OTHER_WORK_CONTAINER.search(_plain(reg.get("container"))) and not _OTHER_WORK_CONTAINER.search(_plain(csl.get("container-title"))):
        strong.append("yearbook")
    year = fmt.year_of(csl)
    for f in findings or []:
        if f["id"] == "journal-differs" and not f.get("registry_may_be_wrong") and not back_file(reg, year) \
                and not _renamed(_plain(csl.get("container-title")), year) and not _renamed(_plain(reg.get("container")), year):
            weak.append("other-journal")
        elif f["id"] == "title-differs" and f.get("severity") == "error":
            weak.append("other-title")
        elif f["id"] in ("volume-differs", "pages-differs") and not f.get("registry_may_be_wrong"):
            weak.append("other-place")
        elif f["id"] == "year-differs" and not f.get("registry_may_be_wrong"):
            sy, ry = (f.get("values") or {}).get("stored"), (f.get("values") or {}).get("registry")
            if isinstance(sy, int) and isinstance(ry, int) and abs(sy - ry) >= 2:
                weak.append("other-year")
    sa, ra = named_people(_dicts(csl.get("author"))), named_people(_dicts(reg.get("author")))
    if sa and ra and _family_key(sa[0]) and _family_key(ra[0]) and _family_key(sa[0]) != _family_key(ra[0]) \
            and not any(_family_key(sa[0]) == _family_key(p) for p in ra[:3]):
        weak.append("other-author")
    return list(dict.fromkeys(strong)), list(dict.fromkeys(weak))


# The second index (audit rules 8, 22 Dec 2026) -----------------------------------------------------------
#
# Nothing is confirmed by the indexes alone unless the registry and a second, independent index
# (secondindex: Europe PMC or PubMed, bioRxiv's own API for its preprints) both agree with the record.
# The registry's record carries the second index's answer as "second" (registry_fetcher asks both).

# The details the second index is asked about; the rest (the DOI, the type) the registry confirms once
# the second index knows the same DOI
SECOND_FIELDS = ("title", "author", "container-title", "issued", "volume", "issue", "page", "article-number")
# Why a detail the registry agrees with is not confirmed by the two (registry-cannot-confirm's reasons;
# "not-independent": the only other record is a copy of the registry's deposit (secondindex, rules 9))
SECOND_REASONS = {"not-indexed": "one-index", "unreachable": "not-reached", "not-asked": "not-reached", "off": "off", "none": "one-index",
                  "not-independent": "not-independent"}
INDEX_NAMES = {"europepmc": "Europe PMC", "pubmed": "PubMed", "biorxiv": "bioRxiv", "medrxiv": "medRxiv"}   # i18n-ignore (services' names)


def index_names() -> list[str]:
    """Every name the second index can go by in a notice's finding (index-correction's "index_name"): by the
    record it found (secondindex.name_of: "Europe PMC (PubMed)", "Europe PMC (PubMed Central)"…), PubMed's
    own ("PubMed", "PubMed (MEDLINE)"), and Europe PMC alone (an app naming a notice the index lists
    without the work itself, as archive does). One notice under any of them is one notice: a set-aside
    made under one holds under every other (_notice_set_aside; A3 fix check n1b, 24 Dec 2026)."""
    base, pubmed = INDEX_NAMES["europepmc"], INDEX_NAMES["pubmed"]
    names = [base, pubmed, f"{pubmed} (MEDLINE)"]   # i18n-ignore (services' names)
    names += [f"{base} ({s})" for s in [*secondindex.SOURCE_NAMES.values(), *secondindex.SOURCE_NAMES]]
    return list(dict.fromkeys(names))


def _notice_set_aside(f: dict, dismissed: dict) -> dict | None:
    """The set-aside of a notice the index lists (index-correction) made while the index went by another
    name (index_names): the same notice, its kind, its reference and the index's own entry for it, only the
    name differs. The set-aside entry, or None."""
    values = f.get("values") if isinstance(f.get("values"), dict) else {}
    for name in index_names():
        if name == values.get("index_name"):
            continue
        alt = _finding("index-correction", f.get("field") or "DOI", kind="registry", values={**values, "index_name": name},
                       registry=copy.deepcopy(f["registry"]) if "registry" in f else _NONE)
        if alt["sig"] in dismissed:
            return dismissed[alt["sig"]]
    return None


def second_status(reg: dict | None) -> str:
    """The second index's answer for a registry's record: secondindex.STATUSES ("not-asked" when the
    record came without one: a saved answer, an older cache's). "found" only for an independent index
    (secondindex.independent: Europe PMC's PubMed or PMC record, or PubMed's own: NLM's reviewed
    citation, no preprint's); a record of any other source, an answer kept from before this rule among
    them, reads "not-independent" (review M1, M2 of 23 Dec 2026; final re-check M-B); a PubMed or PMC
    record kept before rules 10 recorded its citation's status reads "not-asked" (asked again)."""
    got = (reg or {}).get("second")
    return secondindex.status_of(got) if isinstance(got, dict) else "not-asked"


def second_server(reg: dict | None) -> dict | None:
    """A preprint server's own record of the DOI kept with the second index's answer (its versions, its
    server, its published version: shown, never a confirmation), or None."""
    got = (reg or {}).get("second")
    if not isinstance(got, dict):
        return None
    srv = got.get("server")
    if isinstance(srv, dict) and isinstance(srv.get("record"), dict):
        return srv["record"]
    if got.get("source") in secondindex.SERVER_SOURCES and isinstance(got.get("record"), dict):
        return got["record"]   # (an answer kept before rules 9: the server's record was the answer itself)
    return None


def _s_plain(text) -> bool:
    """Whether an index's text is plain ASCII (its entities read): only then are accents folded away when
    it is compared (review S1, 23 Dec 2026: an index that writes "Muñoz" doesn't confirm "Munoz")."""
    return html.unescape(str(text or "")).isascii()


def _s_key(s, fold: bool) -> str:
    """Text as the second index's check compares it: case off, letters and digits; accents off only
    when fold (the index's own text is plain ASCII: _s_plain)."""
    if fold:
        return secondindex._title_key(s)
    t = unicodedata.normalize("NFC", html.unescape(re.sub(r"<[^>]+>", "", html.unescape(str(s or ""))))).casefold()
    t = re.sub(r"^\[(.*)\]\.?$", r"\1", t.strip()).replace("&", " and ")
    t = re.sub(r"[‐‑‒–—\-/]", " ", t)
    return " ".join(re.sub(r"[^\w ]|_", "", t).split())


def _s_title(csl: dict, rec: dict):
    fold = _s_plain(rec.get("title"))
    a, b = _s_key(csl.get("title"), fold), _s_key(rec.get("title"), fold)
    if not a:
        return None
    if not b:
        return "missing"
    return a == b


def _s_people(people) -> list:
    return [p for p in _dicts(people) if not is_others(p)]


def _s_name_text(p: dict) -> str:
    if p.get("literal"):
        return str(p["literal"])
    return " ".join(str(x) for x in (p.get("non-dropping-particle"), p.get("family")) if x)


def _s_family(p: dict, fold: bool = True) -> str:
    """A family name (with its particle) or a group's name as compared: letters and digits, case off;
    accents off only when fold (the index's own is plain ASCII: review S1)."""
    if fold:
        return re.sub(r"[^a-z0-9]", "", secondindex.fold(_s_name_text(p)))
    # (apostrophes in any form, U+02BC's among them, are one: none counts)
    return re.sub(r"[\W_\u02b0-\u02ff]", "", unicodedata.normalize("NFC", html.unescape(_s_name_text(p))).casefold())


def _s_given_words(g) -> list[str]:
    """Given names as words, initials run together split ("JG" as "J", "G"), stops and hyphens out."""
    out = []
    for w in re.split(r"[\s.\-‐‑‒–—]+", html.unescape(str(g or "")).strip()):
        w = re.sub(r"[^\w]|_|[\u02b0-\u02ff]", "", w)   # (apostrophes in any form: none counts)
        if not w:
            continue
        if w.isupper() and 2 <= len(w) <= 3 and w.isalpha():
            out += list(w)
        else:
            out.append(w)
    return out


def _s_given(a: dict, b: dict):
    """One author's given names, the record's (a) beside the index's (b), at the same place (review M4,
    23 Dec 2026: every author's, not the first's only): True (the same person's: the same initials, and
    where both give a name in full, the same name: "J." and "Jane" agree, "Tom" and "Ralph" don't, nor
    "J." and "J. G."), False (another), "missing" (the index gives none: it can't confirm them). A
    record with no given names where the index has some is another (a person decides)."""
    ga, gb = str(a.get("given") or "").strip(), str(b.get("given") or "").strip()
    wa = _s_given_words(ga)
    wb = _s_given_words(gb) or [c for c in re.sub(r"[^A-Za-z]", "", secondindex.fold(b.get("initials") or "").upper())]
    if not wa:
        return False if wb else True
    if not wb:
        return "missing"
    if len(wa) != len(wb):
        return False
    fold = _s_plain(gb)
    for x, y in zip(wa, wb):
        kx, ky = (secondindex.fold(x), secondindex.fold(y)) if fold else (x.casefold(), y.casefold())
        if not kx or not ky:
            return False
        if len(kx) == 1 or len(ky) == 1:
            if secondindex.fold(kx)[:1] != secondindex.fold(ky)[:1]:
                return False
        elif kx != ky:
            return False
    return True


def _s_authors(csl: dict, rec: dict):
    """The record's authors beside the index's: every family name and every given name, place by place
    (review M4). An index whose list is cut short ("…, et al.", authors_complete False), or shorter than a
    record cut short itself, confirms only the names it shows: the rest are "missing" (review S2). A cut
    index list never confirms the authors at all (the count is unknown to it: a person confirms them), and
    disagrees with a record that holds no more names than it shows (final re-check M-A)."""
    stored = _s_people(csl.get("author"))
    index = [p for p in rec.get("authors") or [] if isinstance(p, dict)]
    if not stored:
        return None
    if not index:
        return "missing"
    cut = any(is_others(p) for p in _dicts(csl.get("author")))
    complete = rec.get("authors_complete", True) is not False
    if not cut and complete and len(stored) != len(index):
        return False
    # (an index list cut short ("…, et al.", PubMed's CompleteYN "N") says the work has MORE authors than
    # the names it shows: a record not cut itself that holds no more names than that lacks some, whatever
    # the registry holds (final re-check M-A, 23 Dec 2026); one holding more is compared on the names the
    # index shows, in order, and never confirmed by it: the count and the rest are a person's)
    if not cut and not complete and len(stored) <= len(index):
        return False
    out = True
    for a, b in zip(stored, index):
        if bool(a.get("literal")) != bool(b.get("literal")):
            return False
        if _s_family(a, _s_plain(_s_name_text(b))) != _s_family(b, _s_plain(_s_name_text(b))):
            return False
        if not a.get("literal"):
            got = _s_given(a, b)
            if got is False:
                return False
            if got == "missing":
                out = "missing"
    if len(index) < len(stored) or not complete:
        return "missing"   # (names, or a count, the index doesn't show: the registry's alone)
    return out


def _s_journal_key(s, fold: bool = True) -> str:
    s = re.sub(r"<[^>]+>", "", str(s or ""))
    s = secondindex.fold(s) if fold else unicodedata.normalize("NFC", html.unescape(s)).casefold()
    s = re.sub(r"\([^)]*\)", " ", s).replace("&", " and ")
    w = re.sub(r"[^a-z0-9 ]", " ", s).split()
    return " ".join(w[1:] if w and w[0] == "the" else w)


def _s_journal(csl: dict, rec: dict, reg: dict):
    name = _plain(csl.get("container-title"))
    if not name:
        return None
    titles = [x for x in [rec.get("journal")] + list(rec.get("journal_abbr") or []) if x]
    if not titles:
        return "missing"
    for t in titles:
        fold = _s_plain(t)   # (accents off only when the index's own name is plain ASCII: review S1)
        mine = {_s_journal_key(name, fold), _s_journal_key(journalabbr.normal(name), fold)}
        mine.discard("")
        if _s_journal_key(t, fold) in mine or _s_journal_key(journalabbr.normal(t), fold) in mine:
            return True
    # (the same journal by its serial number, written otherwise: only when the names are the same
    # journal's too)
    return _same_serial(rec, reg, csl) and bool(_same_journal(name, {**reg, "container": rec.get("journal") or "",
                                                                       "container_short": rec.get("journal_abbr") or []}, csl))


def _same_serial(rec: dict, reg: dict, csl: dict) -> bool:
    """Whether the second index's ISSNs and the registry's (or the record's) share one (ASCII only)."""
    a = {re.sub(r"[^0-9x]", "", idmod.ascii_lower(str(x))) for x in rec.get("issn") or []}
    b = {re.sub(r"[^0-9x]", "", idmod.ascii_lower(str(x))) for x in list(reg.get("issn") or []) + ([csl.get("ISSN")] if csl.get("ISSN") else [])}
    a.discard("")
    b.discard("")
    return bool(a & b)


def _s_year(csl: dict, rec: dict):
    y = fmt.year_of(csl)
    if not y:
        return None
    if not rec.get("year"):
        return "missing"
    return int(rec["year"]) == int(y)


def _s_num(stored, index):
    if not str(stored or "").strip():
        return None
    if not str(index or "").strip():
        return "missing"
    return _norm_num(stored) == _norm_num(index)


def _s_pages(csl: dict, rec: dict):
    sp = str(csl.get("page") or "").strip()
    sn = str(csl.get("article-number") or "").strip()
    ip = str(rec.get("page") or "").strip() or str(rec.get("article_number") or "").strip()
    if not sp and not sn:
        return None
    if not ip:
        return "missing"
    if sn and _norm_num(sn) == _norm_num(ip):
        return True
    if not sp:
        return False
    a1, b1 = _pages(sp)
    a2, b2 = _pages(ip)
    if a1.lstrip("e") != a2.lstrip("e"):
        return False
    if b1 and b2:
        return b1 == b2
    if b1 and not b2:
        return "missing"   # (the index gives the first page only: the last is the registry's alone)
    return not b2 or b2 == a2   # (one page stored, a range indexed: another)


def _second_values(field: str, csl: dict, rec: dict, reg: dict):
    """Whether the second index's record confirms a detail as the record holds it: True, False (it
    gives another), "missing" (it gives none), None (the record holds none)."""
    if field == "title":
        return _s_title(csl, rec)
    if field == "author":
        return _s_authors(csl, rec)
    if field == "container-title":
        return _s_journal(csl, rec, reg)
    if field == "issued":
        return _s_year(csl, rec)
    if field in ("volume", "issue"):
        return _s_num(csl.get(field), rec.get(field))
    if field in ("page", "article-number"):
        return _s_pages(csl, rec)
    return None


def _names_text(names: list) -> str:
    return "; ".join(names[:8]) + ("; …" if len(names) > 8 else "") + f" ({len(names)})"


def _shown_index(field: str, rec: dict) -> str:
    if field == "author":
        return _names_text([p.get("literal") or ", ".join(x for x in (p.get("family"), str(p.get("initials") or "").upper() or p.get("given")) if x)
                            for p in rec.get("authors") or []])
    if field == "container-title":
        return str(rec.get("journal") or "")
    if field == "issued":
        return str(rec.get("year") or "")
    if field in ("page", "article-number"):
        return str(rec.get("page") or rec.get("article_number") or "")
    return str(rec.get(field) or "")


def _shown_registry(field: str, reg: dict) -> str:
    if field == "author":
        return _names_text([p.get("literal") or ", ".join(x for x in (p.get("family"), p.get("given")) if x) for p in _dicts(reg.get("author"))])
    if field == "container-title":
        return str(reg.get("container") or "")
    if field == "issued":
        return str(_year(_cited_date(reg, False)) or "")
    if field in ("page", "article-number"):
        return str(reg.get("page") or reg.get("article_number") or "")
    if field == "title":
        return _registry_title(reg)
    return str(reg.get(field) or "")


def _safe_second(csl: dict, reg: dict, preprint: bool, agreed: set) -> dict:
    """_second_check, or, for a record of a shape no index sends, an answer that confirms nothing
    ("not-reached"): one record's oddity never stops a list, and never confirms anything."""
    try:
        return _second_check(csl, reg, preprint, agreed)
    except Exception:   # noqa: BLE001 (any shape: nothing learned, nothing confirmed)
        return {"status": "unreadable", "source": "", "index": "", "name": "", "confirmed": set(), "reasons": {f: "not-reached" for f in printed_fields(csl)},
                "findings": [], "registry_doubted": set()}


def _registry_as_csl(reg: dict, preprint: bool) -> dict:
    """The registry's values of the details the second index is asked about, as a record holds them."""
    date = _cited_date(reg, preprint)
    out = {"title": _registry_title(reg), "author": _dicts(reg.get("author")), "container-title": reg.get("container") or "",
           "volume": reg.get("volume") or "", "issue": reg.get("issue") or "", "page": reg.get("page") or "",
           "article-number": reg.get("article_number") or ""}
    if date:
        out["issued"] = {"date-parts": [list(date)]}
    return {k: v for k, v in out.items() if v not in (None, "", [])}


def _second_check(csl: dict, reg: dict, preprint: bool, agreed: set) -> dict:
    """What the second index says of the record's details: {"status", "source", "confirmed": the
    details both indexes confirm, "reasons": {detail: why the two don't confirm it}, "findings":
    index-differs (the second index gives another value than the record, its registry-confirmed value
    among them: both named; never a value to tick), index-correction (the index lists a later
    correction, retraction or the like), preprint-versions-differ (a preprint's versions differ in title
    or authors)}."""
    status = second_status(reg)
    got = reg.get("second") if isinstance(reg.get("second"), dict) else {}
    rec = got.get("record") if isinstance(got.get("record"), dict) else None
    out = {"status": status, "source": str(got.get("source") or ""), "index": secondindex.record_index(got) if rec is not None else "",
           "name": secondindex.name_of(got) if rec is not None else "", "confirmed": set(), "reasons": {}, "findings": [],
           "registry_doubted": set()}
    printed = printed_fields(csl)
    name = secondindex.name_of(got)
    independent = status == "found" and rec is not None
    if not independent:
        # (no independent index: nothing is confirmed by the two; a copy of the registry's deposit (an
        # AGRICOLA record, a preprint server's own) is never a second index (review M1, M2))
        why = SECOND_REASONS.get(status, "not-reached")
        out["reasons"] = {f: why for f in printed}
    # (a copy's record is still read for what it DISAGREES on: a copy that differs from the deposit, or a
    # server's record that differs from its own deposit, holds the record as it did under rules 8 (the
    # blocking reading wins); its agreement confirms nothing)
    for field in (printed if rec is not None and status in ("found", "not-independent") else []):
        if field not in SECOND_FIELDS:
            if independent and field in agreed:
                out["confirmed"].add(field)
            continue
        says = _second_values(field, csl, rec, reg)
        # (and of the registry's own value: the indexes disagree only where the second index gives
        # another value than the registry, whichever the record holds)
        says_reg = _second_values(field, _registry_as_csl(reg, preprint), rec, reg)
        if says is True:
            if independent and field in agreed:
                out["confirmed"].add(field)
            elif says_reg is False:
                out["registry_doubted"].add(field)   # (the record as the second index has it, the registry otherwise)
        elif says == "missing":
            if independent:
                out["reasons"][field] = "one-index"
        elif says is False and says_reg is not True:
            out["reasons"][field] = "index-differs"
            out["registry_doubted"].add(field)
        if field in out["registry_doubted"]:
            out["findings"].append(_finding(
                "index-differs", field, kind="registry", may_be_wrong=True,
                values={"label": FIELD_LABELS.get(field, field), "registry": _shown_registry(field, reg) or "–",
                        "index": _shown_index(field, rec) or "–", "index_name": name},
                stored=csl.get(field), registry={"registry": _shown_registry(field, reg), "index": _shown_index(field, rec), "source": out["source"]}))
    # (a later notice an index lists, any index's, a copy's too: the blocking reading wins)
    corrections = list((rec or {}).get("corrections") or [])
    types = {str(t).strip().lower() for t in (rec or {}).get("pub_types") or []}
    if "retracted publication" in types and not any(secondindex.notice_key(c.get("type")) == "retractionin" for c in corrections):
        # (the index types the paper itself as retracted: a warning on the paper, which a person may still
        # cite on purpose and settle; never "another work" (review S4, 23 Dec 2026). Only the index's own
        # "Retraction in" notice stands for it: a partial retraction, or any other notice, is another notice,
        # and each is its own finding (rules 12, P2 review B2))
        corrections.append({"type": "Retracted Publication", "reference": str((rec or {}).get("id") or "–"), "id": ""})   # i18n-ignore (an index's own publication type)
    for c in corrections:
        out["findings"].append(_finding(
            "index-correction", "DOI", kind="registry",
            values={"index_name": name, "kind": str(c.get("type") or ""), "reference": str(c.get("reference") or c.get("id") or "")},
            registry=copy.deepcopy(c)))
    # (a preprint's versions: its server's own record, kept with the answer (secondindex: never a second index))
    srv = second_server(reg)
    versions = [v for v in (srv or {}).get("versions") or [] if isinstance(v, dict)]
    if preprint and len(versions) > 1:
        first, last = versions[0], versions[-1]
        what = []
        if secondindex._title_key(first.get("title")) != secondindex._title_key(last.get("title")):
            what.append("title")
        if [_s_family(p) for p in first.get("authors") or []] != [_s_family(p) for p in last.get("authors") or []]:
            what.append("authors")
        if what:
            out["findings"].append(_finding(
                "preprint-versions-differ", "title", kind="registry",
                values={"what": " & ".join(what), "first": f"{first.get('version')}, {first.get('date')}",
                        "last": f"{last.get('version')}, {last.get('date')}"},
                registry=[{k: v.get(k) for k in ("version", "date", "title")} for v in (first, last)]))
            for fld in ("title", "author", "issued"):
                if fld in printed:
                    out["reasons"].setdefault(fld, "versions")
                    out["confirmed"].discard(fld)
    return out


# Evidence: a reference's PDF, the publisher's page (rules 11: the scope of more sources of evidence, 23 Dec 2026) ----
#
# An evidence item (the scope's E2 record): {"kind": "pdf" | "page", "source": a PDF's SHA-256 or the page's address,
# "how": "helper" | "extension" | "fetch", "read": ISO time, "version", "fit", "quality", "record": the second index's
# record shape (secondindex: "title", "title_forms"?, "authors" [{family, given, initials} | {literal}],
# "authors_complete", "year", "years", "volume", "issue", "page", "article_number", "doi")}. It is read for what it
# DISAGREES on, never for what it confirms (the copy branch of _second_check): a detail it prints otherwise holds
# the mark (pdf-differs, page-differs; pdf-title-case), its agreement confirms nothing. Only usable evidence is
# compared (evidence_usable): the rest is shown in report["evidence"], and a PDF or page of another paper or
# version is a quiet note.
#
# Kind "pdf" (pdfevidence, its parser): usable when read by this parser (pdfevidence.current), quality "ok", the
# record's own paper (pdfevidence.fit_problem for THIS record, worked out here: a "fit" the caller kept for
# another record never counts) and the record's own version: "published" for a published record, "preprint" for
# a preprint (rule.kind PREPRINT: its own server's PDF; a PDF of its journal paper is another version). "unknown",
# "manuscript", or a published record's preprint: never compared.
#
# Kind "page" (the contract for the page parser, the scope's L4; SCOPE section 2): one item per reader of one page
# ("reader": "highwire" | "jsonld" | "dublincore" | "prism"; "source": the page's address, one for every reader of
# that page), with "quality" ("ok"; "unreachable", "challenge" (a refusal or challenge page), "many" (a page of many
# papers), "inconsistent" (its readers disagree: the parser may say so) never compared), "titles" (how many
# citation titles the page holds: exactly 1 to be compared), "fit" ("" or why it is another work) and "record" with
# "doi" (the page's citation_doi / DC.identifier / prism.doi, which must equal the record's DOI exactly) and
# "authors_complete" (True only when the reader knows the list is whole; else a shorter list says nothing of the
# names it doesn't show). Readers of one page that disagree with each other on a detail say nothing of it. The
# journal's name is never compared (abbreviations, platform codes), nor a page's capitals.

EVIDENCE_KINDS = ("pdf", "page")
EVIDENCE_FIELDS = ("title", "author", "issued", "volume", "issue", "page", "DOI")
EVIDENCE_FINDINGS = ("pdf-differs", "page-differs", "pdf-title-case")
EVIDENCE_NOTES = ("pdf-other-paper", "pdf-other-version", "page-other-paper")
_EVIDENCE_DIFFERS = {"pdf": "pdf-differs", "page": "page-differs"}
_PARTICLE_WORDS = {"van", "von", "der", "den", "de", "del", "della", "dei", "degli", "di", "da", "das", "dos", "do", "du", "la",
                   "le", "lo", "los", "las", "ten", "ter", "te", "zu", "zum", "zur", "af", "av", "y", "e", "bin", "ibn", "al", "el",
                   "st", "saint", "mac", "mc"}


def evidence_usable(ev, csl: dict) -> tuple[str, str]:
    """(status, note): "usable" (compared), else why not, with the quiet note it gives ("" none): "stale" (a
    PDF or a page read by an older parser: read again; an older read of a page read since, _evidence_check),
    "unread" (a scan, unreadable text, a cover page, a page that couldn't be read or refused), "unclear" (the
    record's title names no one paper; a page with no DOI, or not one title), "inconsistent" (a page whose
    readers disagree), "other-paper" (pdf-other-paper, page-other-paper), "other-version" (pdf-other-version),
    "unknown-version" (a PDF that shows no version), "not-evidence" (not an evidence item)."""
    if not isinstance(ev, dict) or ev.get("kind") not in EVIDENCE_KINDS or not isinstance(ev.get("record", {}), dict):
        return "not-evidence", ""
    csl = csl if isinstance(csl, dict) else {}
    if ev["kind"] == "pdf":
        if not pdfevidence.current(ev):
            return "stale", ""
        fit = pdfevidence.fit_problem(ev, csl)   # (a scan, an unreadable page: "unread")
        if fit in ("cover", "unread", "unchecked"):
            return "unread", ""
        if fit == "generic":
            return "unclear", ""
        if fit:
            return "other-paper", "pdf-other-paper"
        want = "preprint" if rule.kind(csl) == rule.PREPRINT else "published"
        version = str(ev.get("version") or "unknown")
        if version == want:
            return "usable", ""
        if version in ("published", "preprint", "manuscript"):
            return "other-version", "pdf-other-version"
        return "unknown-version", ""
    if not pageevidence.current(ev):
        return "stale", ""   # (a page read by an older parser is never compared, nor settles a hold: review S6)
    if ev.get("quality") == "inconsistent":
        return "inconsistent", ""
    if ev.get("quality") != "ok":
        return "unread", ""
    rec = ev.get("record") or {}
    doi, own = idmod.norm_doi(csl.get("DOI") or ""), idmod.norm_doi(rec.get("doi") or "")
    if not doi or not own or ev.get("titles") != 1:
        return "unclear", ""
    if own != doi or ev.get("fit"):
        return "other-paper", "page-other-paper"
    return "usable", ""


def _ev_fold(s) -> str:
    return re.sub(r"[^a-z0-9]", "", secondindex.fold(s))


def _ev_family(p: dict) -> str:
    """A family name as evidence is compared: particles ("de", "van der") off, accents and case off, letters
    and digits only (a PDF keeps a particle as printed: "de Souza" for the record's "Souza", L3's note 3).
    A group's name with its leading "The" off, printed or not."""
    if p.get("literal"):
        return _ev_fold(re.sub(r"^\s*the\s+", "", str(p["literal"]), flags=re.I))
    words = " ".join(str(x) for x in (p.get("non-dropping-particle"), p.get("dropping-particle"), p.get("family")) if x).split()
    while len(words) > 1 and secondindex.fold(words[0]).strip(".'’") in _PARTICLE_WORDS:
        words = words[1:]
    return _ev_fold(" ".join(words))


def _ev_first_initial(p: dict) -> str:
    g = str(p.get("given") or "").strip()
    letters = _ev_fold(g)[:1] if g else ""
    return letters or _ev_fold(p.get("initials") or "")[:1]


def _ev_authors(csl: dict, rec: dict, lower: bool = False):
    """The record's authors beside the evidence's: True (every name it shows agrees, and the count where
    the evidence knows it), False (another name in a place, a different count of a whole list, names the
    record lacks), None (it shows none, or a name it shows can't be read surely). Family names compared
    folded, particles aside; given names by their first letter only (a PDF prints them as the paper does:
    "Ada B." where the record has "Ada", L3's note 2). A name read in the other order ("Wei Zhang" for
    "Zhang Wei") or with a letter glued on its end (an affiliation's "a"), L3's blind spots: none.
    A list not known to be whole (a page's Highwire tags alone) that is longer or shorter than the record's
    says nothing (None): it may leave names out, or list another kind of contributor (review S2 and fix check
    F2 of L4). lower: the reading for a verdict that can only make a row the person's own tick (a proposal
    the evidence contradicts, the evidence supporting the record): main's, where a longer list differs
    whether known whole or not, and a shorter one agrees on the names it shows."""
    whole = _dicts(csl.get("author"))
    stored = [p for p in whole if not is_others(p)]
    shown = [p for p in rec.get("authors") or [] if isinstance(p, dict)]
    if not stored or not shown:
        return None
    half = len(shown) // 2
    if len(shown) % 2 == 0 and half and shown[:half] == shown[half:]:
        shown = shown[:half]   # (a page that repeats its author block: one list)
    cut = len(stored) < len(whole)
    complete = rec.get("authors_complete") is True
    if not cut and complete and len(stored) != len(shown):
        return False
    if not cut and (complete or lower) and len(shown) > len(stored):
        return False   # (the evidence shows more names than the record holds, and the record isn't cut short)
    for a, b in zip(stored, shown):
        if bool(a.get("literal")) != bool(b.get("literal")):
            return None   # (a group's name beside a person's: not read surely)
        fa, fb = _ev_family(a), _ev_family(b)
        if not fa or not fb:
            return None
        if fa != fb:
            if not a.get("literal") and (_ev_fold(b.get("given")) == fa or (fb.startswith(fa) and len(fb) == len(fa) + 1)):
                return None   # (read in the other order, or an affiliation's letter glued on: L3's blind spots)
            return False
        ia, ib = _ev_first_initial(a), _ev_first_initial(b)
        if ia and ib and ia != ib:
            return False
    if not complete and not lower and len(shown) != len(stored):
        return None   # (the names it shows agree, but a list not known whole of another length says no more)
    return True


def _ev_title(csl: dict, rec: dict):
    forms = [f for f in (rec.get("title_forms") or []) if isinstance(f, str) and f.strip()] or \
        ([rec["title"]] if isinstance(rec.get("title"), str) and rec["title"].strip() else [])
    mine = _s_key(csl.get("title"), True)
    if not mine or not forms:
        return None
    keys = [_s_key(f, True) for f in forms]
    if not any(keys):
        return None
    # (every spelling a hyphen at a line's end allows is one form: the title differs only when none agrees,
    # L3's note 1; a space more or less inside a word, as hyphens are read, is no difference)
    if any(k == mine or k.replace(" ", "") == mine.replace(" ", "") for k in keys if k):
        return True
    # (the record's main title alone on the page, its subtitle set apart: says nothing of the subtitle)
    main = _s_key(re.split(r"\s*[:.?!]\s+|\s+[–—-]\s+", _plain(csl.get("title")), maxsplit=1)[0], True)
    if main and main != mine and main in keys:
        return None
    return False


def _ev_year(csl: dict, rec: dict, reg: dict | None):
    """A year the evidence prints (a citation line's: "year" when its lines agree, L3's note 5) beside the
    record's: False only when it is neither the record's year nor one of the registry's own dates' years
    (an online year, a print year: registry_years); lines that disagree say nothing."""
    y = fmt.year_of(csl)
    if not y or not rec.get("year"):
        return None
    try:
        shown = int(rec["year"])
    except (TypeError, ValueError):
        return None
    if shown == int(y):
        return True
    return None if shown in registry_years(reg) else False


def _ev_doi(csl: dict, rec: dict, reg: dict | None):
    mine, shown = idmod.norm_doi(csl.get("DOI") or ""), idmod.norm_doi(rec.get("doi") or "")
    if not mine or not shown:
        return None
    return shown in {mine, idmod.norm_doi((reg or {}).get("doi") or "")}


def _ev_says(field: str, csl: dict, rec: dict, reg: dict | None, lower: bool = False):
    """Whether evidence (its record) agrees with a detail as a record holds it: True, False (it prints it
    otherwise), None (it says nothing of it, or the record holds none). lower: the reading for a verdict
    that can only lower a row's tick (_ev_authors)."""
    rec = rec if isinstance(rec, dict) else {}
    if field == "title":
        return _ev_title(csl, rec)
    if field == "author":
        return _ev_authors(csl, rec, lower)
    if field == "issued":
        return _ev_year(csl, rec, reg)
    if field in ("volume", "issue"):
        got = _s_num(csl.get(field), rec.get(field))
        return None if got == "missing" else got
    if field in ("page", "article-number"):
        got = _s_pages(csl, rec)   # (a single number after a colon is the article number: _s_pages reads either, L3's note 4)
        return None if got == "missing" else got
    if field == "DOI":
        return _ev_doi(csl, rec, reg)
    return None


def _ev_field(field: str, csl: dict) -> str:
    """The record's field a compared detail is: the pages, or the article number when that is all it has."""
    if field == "page" and not str(csl.get("page") or "").strip() and str(csl.get("article-number") or "").strip():
        return "article-number"
    return field


def _ev_shown(field: str, rec: dict) -> str:
    if field == "title":
        return str(rec.get("title") or "")
    if field == "issued":
        return str(rec.get("year") or "")
    if field == "DOI":
        return str(rec.get("doi") or "")
    return _shown_index(field, rec)


def _stored_shown(field: str, csl: dict) -> str:
    if field == "author":
        return _names_text([p.get("literal") or ", ".join(x for x in (p.get("family"), p.get("given")) if x)
                            for p in _dicts(csl.get("author")) if not is_others(p)])
    if field == "issued":
        return str(fmt.year_of(csl) or "")
    if field in ("page", "article-number"):
        return str(csl.get("page") or csl.get("article-number") or "")
    if field == "title":
        return _plain(csl.get("title"))
    return str(csl.get(field) or "")


def _registry_shown(field: str, reg: dict | None) -> str:
    if not reg:
        return ""
    if field == "DOI":
        return str(reg.get("doi") or "")
    return _shown_registry(field, reg)


def _pdf_capitals(csl: dict, rec: dict) -> list[str]:
    """Words the PDF's title capitalises mid-sentence that the record has in lower case (a proper noun lost:
    "dna" for "DNA", "quercus" for "Quercus"), as "dna → DNA"; only from a title the PDF sets in sentence case
    (not Title Case, not capitals, with a long word in lower case), only a word that isn't the first of a
    sentence, and only where the two titles are the same words (Q12a)."""
    return _pdf_capitals_said(csl, rec) or []


def _pdf_capitals_said(csl: dict, rec: dict) -> list[str] | None:
    """_pdf_capitals, or None when the PDF's title says nothing of capitals (another wording, Title Case,
    capitals, or no long word in lower case): only a title that speaks of them settles a carried capitals
    hold (review S2 of 23 Dec 2026)."""
    stored = _plain(csl.get("title"))
    forms = [f for f in (rec.get("title_forms") or []) if isinstance(f, str)] or ([rec["title"]] if isinstance(rec.get("title"), str) else [])
    st = list(re.finditer(r"[^\W_]+", stored))
    for form in forms:
        plain = _plain(form)
        rt = list(re.finditer(r"[^\W_]+", plain))
        if len(rt) != len(st) or not rt or [secondindex.fold(m.group(0)) for m in rt] != [secondindex.fold(m.group(0)) for m in st]:
            continue
        if _title_cased(plain) or plain.isupper():
            return None
        if not any(m.group(0).islower() and len(m.group(0)) >= 4 and m.group(0).lower() not in _SMALL for m in rt[1:]):
            return None   # (no long word in lower case: nothing shows the PDF's title is in sentence case)
        out = []
        for i, (x, ym) in enumerate(zip(st, rt)):
            y = ym.group(0)
            first = i == 0 or bool(re.search(r"[:.?!]\s*$", plain[: ym.start()]))
            if not first and x.group(0).islower() and not y.islower():
                out.append(f"{x.group(0)} → {y}")
        return out
    return None


def _evidence_check(csl: dict, reg: dict | None, evidence, preprint: bool) -> dict:
    """What evidence says of the record's details (modelled on the copy branch of _second_check: it is read
    for what it DISAGREES on; its agreement confirms nothing): {"items": report["evidence"]'s entries,
    "findings": pdf-differs / page-differs (a detail printed otherwise: kind "registry", the registry may
    be wrong, no value to tick), pdf-title-case (capitals lost: Q12a, a hold, never a row), "notes" (a PDF or
    page of another paper or version: quiet), "supports" (details where usable evidence agrees with the
    record and the registry's value otherwise, read as _ev_authors' lower reading reads a list: its finding
    is marked "evidence_supports", the person's own tick, and nothing else changes), "capitals" (a PDF title
    in sentence case spoke of capitals), "gave": {kind: the record's fields usable evidence of that kind gave
    (a carried PDF hold of that kind and field is then settled afresh)}, "agreed": {(field, (host, how))}
    where a page read now agrees, on the authors only with a list known to be whole (a carried page hold
    made by that route is then settled: review B5 and fix check F2 of L4), "usable": [(item, record)]}."""
    out = {"items": [], "findings": [], "notes": [], "supports": set(), "gave": {}, "usable": [], "capitals": False,
           "agreed": set()}
    items = [e for e in (evidence or []) if isinstance(e, dict)]
    usable = []
    # (a page read more than once: its newest read that learned something (quality "ok") is the page's word,
    # an older one says nothing beside it; read times compared as times, whatever their form: review B5 and
    # its fix check)
    newest: dict = {}
    for ev in items:
        if ev.get("kind") == "page" and pageevidence.current(ev) and ev.get("quality") == "ok":
            src, when = str(ev.get("source") or ""), _parse_time(ev.get("read"))
            if when is not None and (src not in newest or when > newest[src]):
                newest[src] = when
    for ev in items:
        st, note = evidence_usable(ev, csl)
        if st == "usable" and ev["kind"] == "page" and str(ev.get("source") or "") in newest and \
                _parse_time(ev.get("read")) != newest[str(ev.get("source") or "")]:
            st, note = "stale", ""
        entry = {"kind": str(ev.get("kind") or ""), "source": str(ev.get("source") or ""), "how": str(ev.get("how") or ""),
                 "version": str(ev.get("version") or ""), "status": st, "fields": {}}
        if ev.get("reader"):
            entry["reader"] = str(ev["reader"])
        out["items"].append(entry)
        if st == "usable":
            usable.append((ev, entry))
        elif note and not any(n["id"] == note for n in out["notes"]):
            detail = [SIGNS["version-" + str(ev.get("version"))]] if note == "pdf-other-version" and \
                ("version-" + str(ev.get("version"))) in SIGNS else None
            n = _suggestion(note, "DOI", kind="registry")
            if detail:
                n["detail"] = detail
                n["sig"] = _sig(n)
            out["notes"].append(n)
    verdicts, lowers = {}, {}
    for k, (ev, _entry) in enumerate(usable):
        for f in EVIDENCE_FIELDS:
            verdicts[(k, f)] = _ev_says(_ev_field(f, csl), csl, ev.get("record"), reg)
            lowers[(k, f)] = _ev_says(_ev_field(f, csl), csl, ev.get("record"), reg, lower=True) if f == "author" else verdicts[(k, f)]
    # (readers of one page that disagree with each other on a detail say nothing of it)
    pages: dict = {}
    for k, (ev, _entry) in enumerate(usable):
        if ev["kind"] == "page":
            pages.setdefault(str(ev.get("source") or ""), []).append(k)
    for group in pages.values():
        for f in EVIDENCE_FIELDS:
            says = {verdicts[(k, f)] for k in group} - {None}
            lows = {lowers[(k, f)] for k in group} - {None}
            if len(says) > 1 or len(lows) > 1:
                for k in group:
                    verdicts[(k, f)] = lowers[(k, f)] = None
                    usable[k][1]["fields"][f] = "inconsistent"
    reg_csl = None
    if reg:
        reg_csl = _registry_as_csl(reg, preprint)
        if reg.get("doi"):
            reg_csl["DOI"] = reg["doi"]
    for k, (ev, entry) in enumerate(usable):
        rec = ev.get("record") or {}
        kind = ev["kind"]
        for f in EVIDENCE_FIELDS:
            field = _ev_field(f, csl)
            v = verdicts[(k, f)]
            entry["fields"].setdefault(f, "agrees" if v is True else "differs" if v is False else "absent")
            if lowers[(k, f)] is True and reg_csl is not None and _ev_says(field, reg_csl, rec, reg, lower=True) is False:
                out["supports"].add(field)   # (the record as the evidence prints it, the registry otherwise)
            if v is None:
                continue
            out["gave"].setdefault(kind, set()).add(field)
            if v is True and kind == "page" and (f != "author" or rec.get("authors_complete") is True):
                out["agreed"].add((field, _page_route(ev.get("source"), ev.get("how"))))
            if v is False:
                shown_reg = _registry_shown(field, reg)
                f_ = _finding(_EVIDENCE_DIFFERS[kind], field, kind="registry", may_be_wrong=True,
                              values={"label": FIELD_LABELS.get(field, field), "source": _ev_shown(f, rec) or "–",
                                      "stored": _stored_shown(field, csl) or "–", "registry": shown_reg or "–"},
                              stored=_stored_shown(field, csl), registry={"registry": shown_reg, "source": _ev_shown(f, rec),
                                                                          "from": str(ev.get("source") or ""),
                                                                          **({"how": str(ev.get("how") or "")} if kind == "page" else {})})
                f_["evidence"] = kind
                if not any(x["sig"] == f_["sig"] for x in out["findings"]):
                    out["findings"].append(f_)
        if kind == "pdf" and verdicts.get((k, "title")) is True:
            said = _pdf_capitals_said(csl, rec)
            out["capitals"] = out["capitals"] or said is not None   # (a sentence-case title: it speaks of capitals)
            lost = said or []
            if lost:
                entry["fields"]["title"] = "differs"
                f_ = _finding("pdf-title-case", "title", kind="registry", may_be_wrong=True,
                              values={"words": ", ".join(lost[:12]) + (" …" if len(lost) > 12 else "")},
                              stored=_plain(csl.get("title")), registry={"source": str(rec.get("title") or ""), "from": str(ev.get("source") or "")})
                f_["evidence"] = kind
                if not any(x["sig"] == f_["sig"] for x in out["findings"]):
                    out["findings"].append(f_)
        diffs = [v for v in entry["fields"].values() if v == "differs"]
        entry["status"] = "differs" if diffs else ("agrees" if "agrees" in entry["fields"].values() else "says-nothing")
        out["usable"].append((ev, rec))
    return out


def _page_route(source, how) -> tuple[str, str]:
    """A page read's route: its host and how it was read (fetched, the extension)."""
    host = (urllib.parse.urlsplit(str(source or "")).hostname or "").lower()
    return host, str(how or "")


def _page_hold_settled(h: dict, agreed: set) -> bool:
    """Whether a carried page hold is settled: the page that made it (its host, read the same way), read
    again by this parser, now agrees on the held detail. Another site's page, the other route, or a hold
    that doesn't say how its page was read: never (review B5)."""
    reg = h.get("registry") if isinstance(h.get("registry"), dict) else {}
    route = _page_route(reg.get("from"), reg.get("how"))
    return bool(route[0] and route[1]) and (h.get("field"), route) in agreed


def _evidence_doubts(f: dict, csl: dict, usable: list, reg: dict | None) -> list[str]:
    """The kinds of usable evidence that print a detail otherwise than a finding's proposal for it (its row
    is then the person's own tick: tick_why "evidence")."""
    out = []
    for field, value in (f.get("change") or {}).items():
        base = "page" if field == "article-number" else field
        if base not in EVIDENCE_FIELDS:
            continue
        after = {**csl, field: value} if value not in (None, "", [], {}) else {k: v for k, v in csl.items() if k != field}
        for ev, rec in usable:
            if _ev_says(field if field != "article-number" else "page", after, rec, reg, lower=True) is False:
                out.append(ev["kind"])
    return list(dict.fromkeys(out))


def evidence_digest(evidence) -> str:
    """A short digest of the evidence an audit was given (an app keeps it with a report: a kept report is
    not current once the evidence it was made with changed, scope E9); "" for none."""
    items = [e for e in (evidence or []) if isinstance(e, dict)]
    if not items:
        return ""
    keep = ("kind", "source", "parser", "reader", "version", "fit", "quality", "titles", "page_kind", "record")
    blob = sorted(_canon({k: e.get(k) for k in keep}) for e in items)
    return hashlib.sha256(_canon(blob).encode("utf-8")).hexdigest()[:20]


# Holds carried with the reference (evidencehold, Q2a) ----------------------------------------------------

def _held_finding(h: dict) -> dict:
    """A carried hold as its finding again (the same sig as when it was found), "carried": True."""
    if h.get("id") == evidencehold.UNREADABLE:
        f = _finding("evidence-hold-unreadable", "DOI", kind="registry", may_be_wrong=True)
    else:
        f = _finding(h["id"], h["field"], kind="registry", may_be_wrong=True, values=h.get("values") or {},
                     stored=h.get("stored"), registry=h.get("registry"))
        f["evidence"] = h.get("kind")
    f["carried"] = True
    return f


def _hold_of(f: dict) -> dict:
    if f.get("id") == "evidence-hold-unreadable":
        return {"id": evidencehold.UNREADABLE}
    return {"id": f["id"], "field": f["field"], "kind": f.get("evidence") or "", "values": copy.deepcopy(f.get("values") or {}),
            "stored": copy.deepcopy(f.get("stored")), "registry": copy.deepcopy(f.get("registry"))}


def _open_holds(record: dict) -> list[dict]:
    """The holds a record carries that nobody set aside (its findings' sigs not dismissed)."""
    try:
        held = evidencehold.holds(record)
    except Exception:   # noqa: BLE001 (a record of an odd shape: no hold read; the audit says what it can)
        return []
    if not held:
        return []
    gone = {d.get("sig") for d in state_of(record).get("dismissed") or [] if isinstance(d, dict)}
    return [h for h in held if _held_finding(h)["sig"] not in gone]


def held_changes(record: dict, report: dict | None) -> dict:
    """The change to a record's details an audit's report asks for, so its holds travel with it
    (evidencehold.held_changes: {"_archive_evidence_held": record or None}, or {})."""
    return evidencehold.held_changes(record, report)


# Retraction Watch (rules 11, Q10) --------------------------------------------------------------------------

def _retraction_findings(record: dict, reg: dict | None, retraction) -> list[dict]:
    """A retraction or an expression of concern Retraction Watch lists (the app's health.Retractions entry
    for the DOI, {"nature", "date", "notice"}, given as retraction=; a library reference's own
    health.retracted, which the apps write from it, read too): a finding that holds the mark as the
    registry's retraction does, set aside the same way (a paper cited on purpose); none when the registry's
    record already says so."""
    got = []
    for r in (retraction, ((record or {}).get("health") or {}).get("retracted") if is_library_ref(record) else None):
        if isinstance(r, dict) and str(r.get("nature") or "").strip():
            got.append(r)
    if not got:
        return []
    kinds = {str(u.get("type") or "") for u in (reg or {}).get("updates") or [] if isinstance(u, dict)}
    out = []
    for r in got:
        nature = str(r.get("nature") or "").strip().lower()
        fid = "concern-watch" if "concern" in nature else "retracted-watch"
        if fid == "retracted-watch" and kinds & {"retraction", "withdrawal", "removal"}:
            continue
        if fid == "concern-watch" and "expression-of-concern" in kinds:
            continue
        f = _finding(fid, "DOI", values={"date": str(r.get("date") or "?"), "notice": idmod.norm_doi(r.get("notice") or "") or ""},
                     registry={"nature": str(r.get("nature") or ""), "date": str(r.get("date") or ""), "notice": str(r.get("notice") or "")})
        if not any(x["sig"] == f["sig"] for x in out):
            out.append(f)
    if any(f["id"] == "retracted-watch" for f in out):
        out = [f for f in out if f["id"] != "concern-watch"]   # (a retraction wins over a concern: health.parse_retractions)
    return out



# (a registry's own notice, set aside, and the Retraction Watch finding the audit reads as that notice when
# the registry lists it: _retraction_findings makes only the registry's then)
_WATCH_AS_REGISTRY = {"retracted-watch": "retracted", "concern-watch": "concern"}


def retraction_holds(record: dict, retraction) -> list[dict]:
    """The Retraction Watch findings (retracted-watch, concern-watch) an entry of its list (the app's
    health.Retractions entry for the record's DOI, {"nature", "date", "notice"}) gives the record that
    nobody set aside: what holds a mark made before the list had the paper, so an app's count never reads
    it verified until an audit (or a person) has seen it. The same findings, with the same sigs, as an audit
    given retraction= makes. A person's set-aside of the registry's own notice of the same kind counts too
    when the mark rests on it (an audit reads the list's as the registry's when the registry lists it). []
    for no entry, or one of the wrong shape. labapp's status() doesn't read the list: the app asks here."""
    if not isinstance(retraction, dict):
        return []
    found = _retraction_findings(record if isinstance(record, dict) else {}, None, retraction)
    if not found:
        return []
    state = state_of(record)
    dismissed = state["dismissed"]
    gone = {d.get("sig") for d in dismissed}
    # (the registry's own notice, set aside, counts only when the mark rests on that very set-aside (its sig
    # among the mark's "kept"): the registry listed it when the mark was made, for these details, DOI and all;
    # a set-aside made after the mark, or for another DOI's notice, covers nothing (P2 review note 3))
    rests = {str(x) for x in ((state.get("mark") or {}).get("kept") or [])}
    said = {d.get("id") for d in dismissed if d.get("sig") in rests}
    return [f for f in found if f["sig"] not in gone and _WATCH_AS_REGISTRY.get(f["id"]) not in said]

# Italics from the sources' own markup (rules 11, L2: the scope's section 3) ---------------------------------

def _rich_norm(raw: str) -> tuple[str, list, list]:
    """A title's plain text with spaces made single and the ends trimmed (a final full stop off), each
    character's italics, and its place in the plain text _parse_rich gives."""
    plain, _spans, italic = _parse_rich(str(raw or ""))
    text, flags, where = [], [], []
    for i, (c, it) in enumerate(zip(plain, italic)):
        if c.isspace():
            if text and text[-1] == " ":
                continue
            c = " "
        text.append(c)
        flags.append(it)
        where.append(i)
    while text and text[0] == " ":
        text.pop(0), flags.pop(0), where.pop(0)
    while text and text[-1] in (" ", "."):
        text.pop(), flags.pop(), where.pop()
    return "".join(text), flags, where


def _italic_runs(text: str, flags: list) -> list[tuple[int, int]]:
    """The runs of italic characters, trimmed to their words (spaces and stops at their ends off)."""
    out, i, n = [], 0, len(flags)
    while i < n:
        if not flags[i]:
            i += 1
            continue
        j = i
        while j < n and flags[j]:
            j += 1
        a, b = i, j
        while a < b and not text[a].isalnum():
            a += 1
        while b > a and not text[b - 1].isalnum():
            b -= 1
        if a < b:
            out.append((a, b))
        i = j
    return out


def _italic_sources(reg: dict) -> list[tuple[str, str]]:
    """(name, title with its markup) of each answer already fetched (Q6a: no request for this): the
    registry's (Crossref's, with the subtitle it gives as a record joins it), Europe PMC's or PubMed's (the
    second index's record, a copy's too: italics confirm nothing)."""
    out = []
    if reg.get("source") == "crossref":
        for v in _title_variants(reg)[:1] or [_registry_title(reg)]:
            if v:
                out.append(("Crossref", v))   # i18n-ignore (a registry's name)
    got = reg.get("second") if isinstance(reg.get("second"), dict) else {}
    rec = got.get("record") if isinstance(got.get("record"), dict) else None
    if rec is not None:
        if got.get("source") == "europepmc" and rec.get("title"):
            out.append(("Europe PMC", str(rec["title"])))   # i18n-ignore (an index's name)
        elif got.get("source") == "pubmed" and rec.get("title_markup"):
            out.append(("PubMed", str(rec["title_markup"])))   # i18n-ignore (an index's name)
    return out


def _index_italics(csl: dict, reg: dict, plan: dict) -> list[dict]:
    """title-italics-index: words Europe PMC or PubMed set in italics that the record's title doesn't, as one
    suggestion with a wrap proposal (a row only the person ticks: never pre-ticked, never Tick All; it never
    holds a mark, on arrival either: _NOT_A_DIFFERENCE; Q5a). Guards (SCOPE section 3): a span of 1 to 4
    words, never the whole title, never only small words; the source's plain text the record's exactly
    (capitals aside); no letter changed (only <i> put round words the record has upright, wholly); the
    record's own italics never taken out; a span the registry sets in italics is its own finding's
    (title-italics-registry); a span another source with italics of its own sets otherwise (upright, or
    other bounds) is shown, never proposed; italics confirm nothing."""
    raw = str(csl.get("title") or "")
    base = plan.get("base") if isinstance(plan, dict) else None
    if not raw or base != raw:
        return []   # (a title said twice: its own finding first)
    rt, rflags, rwhere = _rich_norm(base)
    if not rt:
        return []
    total = len(re.findall(r"[^\W_]+", rt))
    aligned = []
    for name, marked in _italic_sources(reg):
        st, sflags, _w = _rich_norm(marked)
        if len(st) == len(rt) and st.casefold() == rt.casefold():
            aligned.append((name, sflags, set(_italic_runs(st, sflags))))
    if not aligned:
        return []
    by_span: dict = {}
    for name, sflags, runs in aligned:
        if name == "Crossref":
            continue
        for a, b in runs:
            words = re.findall(r"[^\W_]+", rt[a:b])
            if not 1 <= len(words) <= 4 or len(words) >= total or all(w.lower() in _SMALL for w in words):
                continue
            if (a > 0 and rt[a - 1].isalnum()) or (b < len(rt) and rt[b].isalnum()):
                continue   # (italics inside a word: never)
            if any(rflags[a:b]):
                continue   # (the record has it in italics, wholly or in part: nothing proposed, nothing taken out)
            by_span.setdefault((a, b), []).append(name)
    if not by_span:
        return []
    proposed, conflicting = [], []
    for (a, b), names in sorted(by_span.items()):
        crossref = next((runs for n, _f, runs in aligned if n == "Crossref"), None)
        if crossref is not None and (a, b) in crossref:
            continue   # (the registry's italics: title-italics-registry proposes them)
        others = [runs for n, f, runs in aligned if n not in names and any(f)]
        (conflicting if any((a, b) not in runs for runs in others) else proposed).append((a, b, names))
    if not proposed and not conflicting:
        return []
    shown = [f"{rt[a:b]} ({', '.join(names)})" for a, b, names in proposed + conflicting]
    sources = list(dict.fromkeys(n for _a, _b, names in proposed + conflicting for n in names))
    change = None
    if proposed:
        wraps = [(rwhere[a], rwhere[b - 1] + 1) for a, b, _n in proposed]
        new = _build_title(base, {}, wraps, set())
        if _plain(new) == _plain(base) and new != base:
            change = {"title": new}
    s = _suggestion("title-italics-index", "title", kind="registry", values={"sources": ", ".join(sources), "words": "; ".join(shown)},
                    stored=raw, change=change)
    if conflicting:
        s["detail"] = [SIGNS["italics-conflict"]]
        s["sig"] = _sig(s)
    return [s]


def doi_other_work(record: dict, registry, *, today: _dt.date | None = None) -> list[str]:
    """Why the DOI's registry record looks like another item than the record (SIGNS ids: a notice, a
    review or comment, a yearbook's copy, or two of another journal, title, year, first author, volume
    or pages), or [] when nothing says so. The Review of DOIs found by title shows these at the top of
    the row and asks a second step before a person confirms such a DOI (audit rules 7, 22 Dec 2026)."""
    if registry is None:
        return []
    rep = audit(record, registry, today=today, max_age=None)
    return next((list(f.get("reasons") or []) for f in rep["findings"] if f["id"] == "doi-other-work"), [])


def _confirmations(state: dict, fp: str) -> tuple[set, list]:
    """The details a person has confirmed for the record as it is now (registry-cannot-confirm set
    aside, or approve_by_hand: entries holding the fingerprint they were made at), and those entries."""
    entries = [d for d in state.get("dismissed") or [] if d.get("id") == NEEDS_PERSON and d.get("fingerprint") == fp]
    return {f for d in entries for f in d.get("fields") or []}, entries


def _registry_age(reg: dict | None, now: _dt.datetime) -> float | None:
    """Seconds since the registry answered (None: the answer's time unknown)."""
    t = _parse_time((reg or {}).get("fetched"))
    return None if t is None else (now - t).total_seconds()


def audit(record: dict, registry=None, *, known_italic=None, today: _dt.date | None = None, max_age: float | None = REGISTRY_MAX_AGE,
          now: _dt.datetime | None = None, evidence=None, retraction=None) -> dict:
    """A record's findings (_audit). A registry record that can't be read as one (a cached or
    normalised record of another shape) leaves this record unchecked, as if the registry couldn't
    be asked ("unreachable"); a record that can't be read at all is one blocking finding
    (audit-failed). One record's oddity never stops a list, and never confirms anything (review T6,
    21 Dec 2026). evidence: the reference's evidence items (a PDF's, a publisher's page's: _evidence_check;
    rules 11), compared for what they disagree on, never confirming; retraction: Retraction Watch's entry for
    the DOI ({"nature", "date", "notice"}: health.Retractions.get), held like the registry's retraction."""
    kw = {"known_italic": known_italic, "today": today, "max_age": max_age, "now": now, "evidence": evidence, "retraction": retraction}
    if not isinstance(record, dict):
        return _failed_report(record, {"error": type(record).__name__, "where": "not a record"})   # (review F8)
    try:
        return _audit(record, registry, **kw)
    except Exception as e:   # (a shape no registry or app writes: this record only)
        err = _trace(e)
    if registry is not None and not (isinstance(registry, str) and registry in ("unreachable", "not-found")):
        try:
            rep = _audit(record, "unreachable", **kw)
        except Exception:
            pass
        else:
            # (the record reads, but not beside the registry's: said, with where it failed (review F7))
            rep["registry"]["error"] = err
            rep["findings"].append({**_finding("compare-failed", "DOI", values={"error": _trace_text(err)}), "dismissed": False})
            rep["findings"].sort(key=_sort_key)
            _settle(rep)
            return rep
    return _failed_report(record, err)


def _trace(e: BaseException) -> dict:
    """Where an exception the audit caught was raised ({"error": its class, "where": "function:line"}),
    kept in the report (report["registry"]["error"]) so a fault in the check is never taken for a
    registry that couldn't be asked (review F7, 21 Dec 2026)."""
    tb = traceback.extract_tb(e.__traceback__) if e.__traceback__ else []
    return {"error": type(e).__name__, "where": f"{tb[-1].name}:{tb[-1].lineno}" if tb else ""}


def _trace_text(err: dict | None) -> str:
    err = err or {}
    return " at ".join(x for x in (err.get("error"), err.get("where")) if x)


def _failed_report(record, err: dict | None = None) -> dict:
    """The report of a record that can't be audited: one blocking finding, nothing confirmed, and where
    the audit failed (report["registry"]["error"])."""
    def safely(fn, default):
        try:
            return fn()
        except Exception:
            return default
    report = {"rules": RULES, "fingerprint": safely(lambda: fingerprint(csl_of(record)), ""), "key": safely(lambda: key_of(record), ""),
              "ref": safely(lambda: record.get("id") if is_library_ref(record) else None, None),
              "registry": {"status": "unreachable", "source": None, "doi": None, "fetched": None, "stale": False, "error": err},
              "registry_record": None, "findings": [{**_finding("audit-failed", "type", values={"error": _trace_text(err)}), "dismissed": False}],
              "suggestions": [],
              "checked": {"registry": [], "person": [], "open": ["type"], "unconfirmed": [], "came_with": [], "not_needed": [], "parts": {}},
              "status": safely(lambda: status(record), None)}
    _settle(report)
    return report


def _audit(record: dict, registry=None, *, known_italic=None, today: _dt.date | None = None, max_age: float | None = REGISTRY_MAX_AGE,
           now: _dt.datetime | None = None, evidence=None, retraction=None) -> dict:
    """A record's findings. registry: a registry record (anything normalise() reads), None when the
    registry wasn't asked (the rules only), "not-found" when no registry knows the DOI, or
    "unreachable" when it couldn't be asked. A registry's own answer (Crossref's, DataCite's JSON)
    counts as fetched now; a normalised record carries its "fetched" time (registry_fetcher's), and
    one older than max_age seconds (None: no limit), or of unknown age, can't mark the record.

    The report says which printed details the registry confirms (report["checked"]): every detail a
    style prints must be confirmed by the registry's own value or by a person before the record can
    be marked; those the registry doesn't give make one finding, registry-cannot-confirm, that a
    person settles (dismiss_finding or approve_by_hand: their confirmation holds while the record's
    fingerprint stays the same)."""
    today = today or _today()
    now = now or _utc_now()
    csl = copy.deepcopy(csl_of(record))
    known = {w.lower() for w in known_italic or ()}
    plan = _title_plan(str(csl.get("title") or ""), known, str(csl.get("language") or ""))
    findings = rules(csl, known, today, plan=plan)
    doi = idmod.norm_doi(csl.get("DOI"))
    fp = fingerprint(csl)
    reg = None
    reg_error = None
    reg_suggestions: list[dict] = []
    preprint = rule.kind(csl) == rule.PREPRINT
    if not doi:
        reg_status = "no-doi"
    elif registry is None:
        reg_status = "not-asked"
    elif registry == "unreachable":
        reg_status = "unreachable"
    elif registry == "not-found":
        reg_status = "not-found"
        findings.append(_finding("registry-not-found", "DOI", kind="registry", stored=csl.get("DOI")))
    else:
        raw_answer = not (isinstance(registry, dict) and "date_print" in registry)
        try:
            reg = normalise(registry)
        except Exception as e:   # (an answer that isn't a record: nothing was learned, only this record's check fails)
            reg, reg_status, reg_error = None, "unreachable", _trace(e)
        else:
            if reg is None:
                reg_status = "not-found"
                findings.append(_finding("registry-not-found", "DOI", kind="registry", stored=csl.get("DOI")))
        if reg is not None:
            if raw_answer and not reg.get("fetched") and not isinstance(registry, lookup.RegistryRecord):
                reg["fetched"] = _iso(now)   # (the registry's own answer, handed over as it came)
            title_fixes: dict = {}
            try:
                compared = _compare(csl, reg, today, plan, title_fixes)
            except Exception as e:   # (a record shaped as no registry sends: this record not checked)
                reg, reg_status, compared, reg_error = None, "unreachable", [], _trace(e)
            else:
                reg_status = "checked"
            findings += [f for f in compared if not f.get("suggestion")]
            reg_suggestions = [f for f in compared if f.get("suggestion")]
            if reg is not None:
                _join_title_fixes(findings, csl, plan, title_fixes)
                # (the second index: its findings join the registry's; what it confirms is read below)
                second = _safe_second(csl, reg, preprint, _agreement(csl, reg, preprint))
                findings += second["findings"]
                for f in findings:
                    # (a registry value the second index gives otherwise: the registry may be wrong, its
                    # value never ticked)
                    if f.get("kind") == "registry" and f["field"] in second["registry_doubted"] and f["id"] != "index-differs":
                        f["registry_may_be_wrong"] = True
    if reg_error:
        # (never a silent "couldn't be asked": the finding says the comparison failed, and where (review F7))
        findings.append(_finding("compare-failed", "DOI", values={"error": _trace_text(reg_error)}))
    # (rules 11: a retraction or concern Retraction Watch lists, held like the registry's (Q10))
    findings += _retraction_findings(record, reg, retraction)
    # (rules 11: evidence, read for what it disagrees on: _evidence_check. A detail it prints as the record
    # holds it and the registry otherwise: that registry value's row is the person's own tick (tick_why
    # "evidence"). Its own flag, "evidence_supports", never "registry_may_be_wrong": that one other rules read
    # as the registry's known error (other_work_reasons drops a volume, page, year or journal difference
    # flagged so), and evidence must never take a reason for caution away (review M1 of 23 Dec 2026))
    ev = _evidence_check(csl, reg if reg_status == "checked" else None, evidence, preprint)
    for f in findings:
        if f.get("kind") == "registry" and f["field"] in ev["supports"] and f["id"] not in EVIDENCE_FINDINGS:
            f["evidence_supports"] = True
    findings += ev["findings"]
    # (a hold found from evidence and carried with the reference: open until a person sets it aside, or
    # until usable evidence of its kind gives that detail again (it is then read afresh, above))
    have = {f["sig"] for f in findings}
    carried_items = []
    for h in evidencehold.holds(record):
        if h.get("id") != evidencehold.UNREADABLE and h.get("kind") == "page":
            if _page_hold_settled(h, ev["agreed"]):
                continue   # (a page hold: only its own page, read again now, agreeing (review B5 of L4))
        elif h.get("id") != evidencehold.UNREADABLE and h["field"] in ev["gave"].get(h["kind"], set()) \
                and (h.get("id") != "pdf-title-case" or ev["capitals"]):
            continue   # (a capitals hold: only a PDF title in sentence case speaks of capitals again (review S2))
        cf = _held_finding(h)
        if cf["sig"] not in have:
            findings.append(cf)
            have.add(cf["sig"])
            carried_items.append({"kind": str(h.get("kind") or ""), "source": str((h.get("registry") or {}).get("from") or "")
                                  if isinstance(h.get("registry"), dict) else "", "how": "", "version": "", "status": "carried",
                                  "fields": {h["field"]: "differs"} if h.get("field") else {}})
    findings = _short_proposals(findings, csl, reg)
    another = {f["field"] for f in findings if f["id"] == "short-journal-another"}
    findings = [f for f in findings if not (f["id"] == "short-journal-other" and f["field"] in another)]   # (the registry's says more)
    findings = _merge(findings)
    for f in findings:
        if "DOI" in (f.get("change") or {}) and _replaces_doi(csl, f["change"]["DOI"]):
            f["safe"] = False   # (another DOI in place of the record's own: never pre-ticked, whatever the registry says)
    if any(f["id"] == "journal-abbreviated" for f in findings):   # (the registry's finding, with its full name)
        findings = [f for f in findings if f["id"] != "journal-full-missing"]
    if any(f["id"] in ("authors-et-al", "authors-et-al-short") for f in findings):   # (the registry's, with its full list)
        findings = [f for f in findings if f["id"] != "author-list-incomplete"]
    suggestions = [] if any(f["field"] == "container-title-short" or "container-title-short" in (f.get("change") or {}) for f in findings) \
        else _short_suggestions(csl, reg)
    suggestions = reg_suggestions + suggestions + ev["notes"]
    if reg is not None and reg_status == "checked":
        suggestions += _index_italics(csl, reg, plan)   # (rules 11, L2: the indexes' italics, a note and a row the person ticks)
    found = doifound.unconfirmed(record)
    came = doifound.came_with(record) if found else []
    if found:
        nf = _finding(FOUND_UNCONFIRMED, "DOI", values={"doi": idmod.bare_doi(csl.get("DOI"))}, stored=csl.get("DOI"),
                      detail=[FIELD_LABELS.get(f, f) for f in came])
        nf["came_with"] = list(came)
        nf["found_by"] = str(found.get("by") or "")
        via = found.get("preprint") if isinstance(found.get("preprint"), dict) else None
        if nf["found_by"] == "preprint":
            # (a paper reached through a preprint whose found DOI nobody confirmed: preprints.held_paper;
            # cross-app re-check 2, M1: the same block, in words that name the preprint)
            nf["message"] = MESSAGES[FOUND_VIA_PREPRINT][1]
            nf["values"]["preprint"] = str((via or {}).get("label") or (via or {}).get("key") or "")
            nf["via"] = copy.deepcopy(via) if via else {}
        findings.append(nf)
    state = state_of(record)
    dismissed = {d["sig"]: d for d in state["dismissed"]}
    for f in findings + suggestions:
        d = None if f["id"] == FOUND_UNCONFIRMED else dismissed.get(f["sig"])   # (never set aside: confirm_found_doi)
        if d is None and f["id"] == "index-correction":
            # (a notice set aside while the index went by another name: the same notice, set aside; it takes
            # that set-aside's sig, so putting it back finds it and a mark resting on it names it (n1b))
            d = _notice_set_aside(f, dismissed)
            if d:
                f["sig"] = d["sig"]
        f["dismissed"] = bool(d)
        if d:
            f["dismissed_by"] = {k: d.get(k) for k in ("by", "when", "note") if d.get(k)}
    _name_changes(findings, csl)   # (one proposal per kind from the single names' findings still open)
    for f in findings + suggestions:
        # (a proposal usable evidence prints otherwise: its row is the person's own tick (tick_why "evidence"))
        doubts = _evidence_doubts(f, csl, ev["usable"], reg) if f.get("change") and ev["usable"] else []
        if doubts:
            f["evidence_doubts"] = doubts
    # What the registry confirms, what a person has, what neither has yet
    agreed = _agreement(csl, reg, preprint) if reg_status == "checked" else set()
    forms = form_only(csl, reg, agreed) if reg_status == "checked" else []   # (a mark never hides one: review of 23 Dec 2026)
    # (what the indexes can't confirm as it prints, whatever they say: a person's (audit rules 7))
    limits = index_limits(csl, reg) if reg_status == "checked" else {}
    # (only what the registry and a second index both confirm (audit rules 8): the rest the person's)
    second = _safe_second(csl, reg, preprint, agreed) if reg_status == "checked" else None
    if second is not None:
        for f, why in second["reasons"].items():
            if f in agreed and f not in limits:
                limits[f] = why
        printed = set(printed_fields(csl))
        agreed = {f for f in agreed if f not in printed or f in second["confirmed"]}   # (identifiers: suggestions only, as before)
    agreed -= set(limits)
    confirmed, entries = _confirmations(state, fp)
    checked = {"registry": [], "person": [], "open": [], "unconfirmed": [], "came_with": [],
               "not_needed": [f for f in FINGERPRINT_FIELDS[FINGERPRINT_VERSION] if csl.get(f) not in (None, "", [], {})
                              and f not in printed_fields(csl)], "parts": {}}
    # (the authors name by name: a person setting aside one name's finding confirms that name only)
    names_left = _unsettled_names(csl, reg, findings) if reg_status == "checked" and "author" not in agreed else []

    def by_person(field: str) -> bool:
        if field == "author" and reg_status == "checked":
            return not names_left and any(x["dismissed"] and x["kind"] == "registry" for x in findings if x["field"] == field)
        return any(x["dismissed"] and x["kind"] == "registry" for x in findings if x["field"] == field)

    # (a detail whose registry finding a person set aside is theirs, never the registry's, even where
    # the registry's value agrees in part: its italics, say)
    kept = {f["field"] for f in findings if f["dismissed"] and f["kind"] == "registry" and f["id"] != NEEDS_PERSON}
    for field in printed_fields(csl):
        on = [f for f in findings if f["field"] == field]
        if any(not f["dismissed"] for f in on):
            checked["open"].append(field)
        elif field in agreed and field not in kept:
            checked["registry"].append(field)
        elif by_person(field) or field in confirmed:
            checked["person"].append(field)
        else:
            checked["unconfirmed"].append(field)
    if "issued" in checked["registry"] and _issued_confirmed(csl, reg, preprint) == "year":
        checked["parts"]["issued"] = ["year"]   # (its month or day not the registry's: they don't print for this type)
    if reg_status == "checked":
        needed = [f for f in printed_fields(csl) if f not in agreed and f not in checked["open"] and not by_person(f)]
        remaining = [f for f in needed if f not in confirmed]
        listed = remaining or needed
        if listed:
            nf = _finding(NEEDS_PERSON, listed[0], kind="registry", values={"n": len(listed)},
                          stored={"fields": {f: csl.get(f) for f in listed}, "fingerprint": fp},
                          detail=[FIELD_LABELS.get(f, f) for f in listed])
            nf["fields"] = list(listed)
            nf["fingerprint"] = fp
            why = {f: limits[f] for f in listed if f in limits}
            if why:
                nf["reasons"] = why   # (why the indexes can't confirm these: index_limits)
            if "author" in listed and names_left:
                nf["names"] = {"author": names_left}   # (the authors nobody has confirmed: the rest are)
            nf["dismissed"] = not remaining
            if not remaining and entries:
                last = entries[-1]
                nf["sig"] = last["sig"]
                nf["dismissed_by"] = {k: last.get(k) for k in ("by", "when", "note") if last.get(k)}
            findings.append(nf)
        # Form-only differences on details the registry confirms: quiet notes, never blocking
        for sg in _form_suggestions(forms):
            d = dismissed.get(sg["sig"])
            sg["dismissed"] = bool(d)
            if d:
                sg["dismissed_by"] = {k: d.get(k) for k in ("by", "when", "note") if d.get(k)}
            suggestions.append(sg)
        # Identifiers, and an address the reference doesn't print: said when unconfirmed, never blocking
        loose = [f for f in checked["not_needed"] if (f in IDENTIFIERS or f == "URL") and f not in agreed
                 and not any(x["field"] == f for x in suggestions)]
        if loose:
            sg = _suggestion("identifiers-unconfirmed", loose[0], kind="registry", values={"n": len(loose)},
                             stored={f: csl.get(f) for f in loose})
            sg["detail"] = [FIELD_LABELS.get(f, f) for f in loose]
            sg["fields"] = list(loose)
            sg["sig"] = _sig(sg)
            d = dismissed.get(sg["sig"])
            sg["dismissed"] = bool(d)
            if d:
                sg["dismissed_by"] = {k: d.get(k) for k in ("by", "when", "note") if d.get(k)}
            suggestions.append(sg)
    if found:
        # (the details filled in from the found DOI's own record: the registry agreeing with them proves
        # nothing, nor did a person check them; and the DOI is open until a person confirms it)
        for k in ("registry", "person", "unconfirmed"):
            checked[k] = [f for f in checked[k] if f not in came]
        checked["came_with"] = list(came)
        if "DOI" not in checked["open"]:
            checked["open"].append("DOI")
        checked["parts"] = {f: p for f, p in checked["parts"].items() if f not in came}
    elif doifound.of(record) and "DOI" in checked["registry"]:
        # (a DOI an app found and a person confirmed: the person's, never the registry's alone)
        checked["registry"].remove("DOI")
        checked["person"].append("DOI")
    for f in findings + suggestions:
        _no_doubled_page(f)   # (no repair writes a doubled lone page, by any route (review G1))
    findings.sort(key=_sort_key)
    report = {"rules": RULES, "fingerprint": fp, "key": key_of(record),
              "ref": (record or {}).get("id") if is_library_ref(record) else None,
              "registry": {"status": reg_status, "source": (reg or {}).get("source"), "doi": doi or None,
                           "fetched": (reg or {}).get("fetched"), "stale": False},
              "registry_record": reg, "findings": findings, "suggestions": suggestions, "checked": checked,
              "status": status(record),
              # (audit rules 7: whether the type may be confirmed by the indexes alone; what they can't
              # confirm and why; why the DOI's record may be another item, strong or weak (tick_level reads them))
              "markable_type": markable_type(csl, reg), "limits": limits,
              # (the second index: its status as the audit reads it, "found" only for an independent one; its
              # service, its record's own source and both as a person reads them: "Europe PMC (PubMed)")
              "second": {"status": second["status"], "source": second["source"], "index": second["index"], "name": second["name"]}
              if second is not None else {"status": "not-asked", "source": "", "index": "", "name": ""},
              "other_work": sum(other_work_reasons(csl, reg, findings), []) if reg is not None else [],
              # (whether the registry's record is a back file's (back_file): kept in the report itself, since
              # an app keeps reports without the registry's record (archive's slim_report), and tick_why reads it)
              "back_file": back_file(reg, fmt.year_of(csl)) if reg is not None else None,
              # (details the registry confirms that the record writes in another form: form_only)
              "form_only": forms,
              # (rules 11: what each evidence item said (E7), a digest of what was given (an app's kept report
              # is not current once it changed: E9), and the holds the reference should carry from now on
              # (evidencehold: held_changes); the open ones, fresh and carried)
              "evidence": ev["items"] + carried_items, "evidence_digest": evidence_digest(evidence),
              "held": evidencehold.record_of([_hold_of(f) for f in findings
                                              if (f["id"] in EVIDENCE_FINDINGS or f["id"] == "evidence-hold-unreadable")
                                              and not f["dismissed"]])}
    if reg is not None:
        age = _registry_age(reg, now)
        report["registry"]["stale"] = max_age is not None and (age is None or age > max_age)
    if reg_error:
        report["registry"]["error"] = reg_error
    _settle(report)
    return report


def _settle(report: dict) -> None:
    """The report's counts and what may be done now, from its findings: the registry's status
    ("agreed": no value it gives differs, and no difference was set aside; "differs": a difference is
    open; "differs-kept": every difference it found was set aside by a person, "keep mine": REGISTRY_STATUS),
    "open", "can_mark" (the registry was asked and its answer is fresh, nothing is open: every printed
    detail confirmed, by the registry or by a person; the mark then says which) and "can_approve" (a
    person may approve the record by hand: no registry knows it and only what a person settles is
    open, or the registry was asked and only the details it can't confirm are open)."""
    open_ = [f for f in report["findings"] if not f["dismissed"]]
    report["open"] = len(open_)
    reg = report.get("registry") or {}
    if reg.get("status") in ("checked",) + REGISTRY_ASKED:
        differences = [f for f in report["findings"] if f["kind"] == "registry" and f["id"] != NEEDS_PERSON
                       and f["id"] not in _NOT_A_REGISTRY_DIFFERENCE]
        notes = [f for f in report.get("suggestions") or [] if f.get("kind") == "registry" and f["id"] not in _NOT_A_DIFFERENCE]
        if any(not f["dismissed"] for f in differences):
            reg["status"] = "differs"
        elif differences:
            reg["status"] = "differs-kept"   # (the registry differs; a person kept the record's values: never "agreed")
        elif notes:
            reg["status"] = "agreed-noted"   # (a note of a value it gives otherwise, open or set aside: never "agreed" (F3))
        else:
            reg["status"] = "agreed"
    if reg.get("status") in REGISTRY_STATUS:
        reg["label"] = REGISTRY_STATUS[reg["status"]]
    fresh = not reg.get("stale")
    settled = reg.get("status") in ("agreed", "agreed-noted", "differs-kept")
    blocked = any(f["id"] in NEVER_SETTLED for f in report["findings"])   # (set aside or not: the record must be put right)
    report["can_mark"] = settled and fresh and not open_ and not blocked
    open_ids = {f["id"] for f in open_}
    report["can_approve"] = not blocked and ((reg.get("status") in ("no-doi", "not-found") and open_ids <= set(HAND_SETTLES)) or
                                             (settled and fresh and open_ids == {NEEDS_PERSON}))


def indexes_agree(report: dict | None) -> bool:
    """Whether a report confirms its record by the indexes alone (audit rules 8: "two indexes agree"; it
    was registry_alone): the registry and a second, independent index both confirm every printed
    detail (the second index found the work and agrees), the registry agreed
    ("agreed": never "differs-kept", nor "agreed-noted", where it gives some detail otherwise), the
    record can be marked, every printed detail is the registry's, and nothing was set aside or left to
    a person. The one test for "verified by the registry alone" (an app marking a reference as it
    arrives, a count of such records). It reads the audit under these rules only, never a mark the
    record already holds (one made under earlier rules counts for nothing here)."""
    if not report or not report.get("can_mark") or (report.get("registry") or {}).get("status") != "agreed":
        return False
    second = report.get("second") or {}
    if second.get("status") != "found" or second.get("index") not in secondindex.INDEPENDENT_SOURCES:
        return False   # (one index alone confirms nothing: audit rules 8; nor a copy of its deposit: rules 9)
    checked = report.get("checked") or {}
    if checked.get("person") or checked.get("unconfirmed") or checked.get("open") or checked.get("came_with"):
        return False
    if any(f.get("id") == FOUND_UNCONFIRMED for f in report.get("findings") or []):
        return False   # (a DOI an app found and nobody confirmed: never the registry's alone)
    if not report.get("markable_type", True) or report.get("limits") or report.get("other_work"):
        return False   # (a type, a value or a record the indexes can't confirm alone: audit rules 7)
    # (rules 11, E5: evidence that prints a detail otherwise, a carried hold, Retraction Watch's word: open, the
    # mark can't be made; set aside by a person, the record is no longer the indexes' alone (below))
    return not any(f.get("dismissed") for f in report.get("findings") or []) and \
        not any(s.get("dismissed") for s in report.get("suggestions") or [] if s["id"] not in _NOT_A_DIFFERENCE)


def _short_proposals(findings: list[dict], csl: dict, reg: dict | None) -> list[dict]:
    """The short-name findings with the registry in view: a name that fits the registry's journal is
    no finding; a code or another journal's name gets the registry's short name as its proposal
    (when it can be the journal's), else the journal list's, marked as a suggestion
    ("proposal_from": "registry" | "nlm"; audit_many may replace it with the list's own form). A
    code the registry itself gave is one of the registry's errors: registry_may_be_wrong."""
    out = []
    short = _plain(csl.get("container-title-short"))
    for f in findings:
        if f["id"] not in ("short-journal-junk", "short-journal-other"):
            out.append(f)
            continue
        if f["id"] == "short-journal-other" and reg is not None and _short_fits(short, csl, reg):
            continue
        form = _registry_short(reg, csl)
        f["proposal_from"] = "registry"
        if not form:
            form = journalabbr.abbreviation({"container-title": (reg or {}).get("container") or _plain(csl.get("container-title")),
                                             "ISSN": (reg or {}).get("issn") or csl.get("ISSN")})
            f["proposal_from"] = "nlm"
        if form and form != short:
            f["change"] = {"container-title-short": form}
        else:
            f.pop("change", None)
            f.pop("proposal_from", None)
        if reg is not None and any(_fold(x) == _fold(short) for x in reg.get("container_short") or []):
            f["registry_may_be_wrong"] = True
            f["detail"] = list(dict.fromkeys((f.get("detail") or []) + [SIGNS["registry-short"]]))
        out.append(f)
    return out


def audit_online(record: dict, fetch=None, *, known_italic=None, today: _dt.date | None = None,
                 max_age: float | None = REGISTRY_MAX_AGE, now: _dt.datetime | None = None, stop=None, evidence=None,
                 retraction=None) -> dict:
    """audit() with the registry asked through fetch (registry_fetcher() when None). stop() (when
    given) is asked before every request after the first: True stops (the report then says the
    registry couldn't be asked, or leaves the cited version's DOI unfound). evidence, retraction: audit()'s."""
    fetch = fetch or registry_fetcher()
    doi = idmod.norm_doi(csl_of(record).get("DOI"))
    report = audit(record, _ask(fetch, doi) if doi else None, known_italic=known_italic, today=today, max_age=max_age, now=now,
                   evidence=evidence, retraction=retraction)
    _resolve_concept(report, record, fetch, stop=stop)
    return report


def _version_key(v) -> str:
    return re.sub(r"^v(?=\d)", "", str(v or "").strip().lower())


def _resolve_concept(report: dict, record: dict, fetch, limit: int = MAX_VERSION_WALK, stop=None) -> None:
    """For an all-versions DOI with a version stored: that version's own DOI, asked of the
    registry, as the finding's proposal (the finding keeps its sig, so a dismissal still holds);
    and that version's own record compared for the year it was released. A few requests at most:
    the version DOI capture already found, else one DataCite search (fetch.version_doi), else at
    most `limit` version DOIs asked one by one; stop() (when given) asked before each."""
    csl = csl_of(record)
    reg = report.get("registry_record")
    for f in list(report.get("findings") or []):
        if f["id"] != "doi-concept" or not reg or not csl.get("version"):
            continue
        want = _version_key(csl["version"])
        found = None
        known = reg.get("versions") or {}
        try:
            if known.get("version") and _version_key(reg.get("version")) == want:
                found = idmod.norm_doi(known["version"])   # (capture already found this one)
            elif callable(getattr(fetch, "version_doi", None)):
                if stop is not None and stop():
                    return
                found = fetch.version_doi(reg.get("doi") or csl.get("DOI"), str(csl["version"]))
            else:
                found = find_version_doi(_stopping(fetch, stop), reg, str(csl["version"]), limit=limit)
        except (lookup.LookupFailed, _Stopped):
            found = None
        if not found:
            continue
        f["change"] = {"DOI": found}
        f["values"] = {**f["values"], "found": found}
        try:
            if stop is not None and stop():
                return
            vrec = normalise(fetch(found))
        except (lookup.LookupFailed, _Stopped, ValueError, TypeError, KeyError, AttributeError):
            vrec = None
        if vrec and _version_key(vrec.get("version")) == want:
            extra = _software_year(csl, vrec)
            if extra:
                _add_findings(report, record, [extra])


def _stopping(fetch, stop):
    """fetch, checking stop() before each request."""
    if stop is None:
        return fetch

    def ask(doi):
        if stop():
            raise _Stopped()
        return fetch(doi)
    return ask


def _add_findings(report: dict, record: dict, new: list[dict]) -> None:
    """Findings learned after audit() (the cited version's record, the list's own checks) put into
    its report: dismissals read, the order and the counts made again."""
    if not new:
        return
    dismissed = {d["sig"]: d for d in state_of(record)["dismissed"]}
    have = {(f["id"], f["sig"]) for f in report["findings"]}
    checked = report.get("checked")
    for f in new:
        if (f["id"], f["sig"]) in have:
            continue
        d = dismissed.get(f["sig"])
        f["dismissed"] = bool(d)
        if d:
            f["dismissed_by"] = {k: d.get(k) for k in ("by", "when", "note") if d.get(k)}
        report["findings"].append(f)
        if checked and not f["dismissed"]:
            for k in ("registry", "person", "unconfirmed"):
                if f["field"] in checked.get(k, []):
                    checked[k].remove(f["field"])
                    checked["open"].append(f["field"])
        elif checked and f["kind"] == "registry" and f["id"] != NEEDS_PERSON and f["field"] in checked.get("registry", []):
            checked["registry"].remove(f["field"])   # (a registry difference set aside: the person's)
            checked.setdefault("person", []).append(f["field"])
    report["findings"].sort(key=_sort_key)
    _settle(report)


def _ask(fetch, doi: str):
    """The registry's answer for one DOI: its record, "not-found", or "unreachable" when it couldn't
    be asked or its answer couldn't be read (a sign-in page, a server's error, a malformed record:
    only this record is left unchecked, never the run)."""
    try:
        got = fetch(doi)
    except _Stopped:
        raise
    except (lookup.LookupFailed, ValueError, TypeError, KeyError, AttributeError, IndexError):
        return "unreachable"
    return "not-found" if got is None else got


def learn_italic(records) -> set:
    """Words the records' titles put in italics (lower case): genus names a library already writes
    so, to find them where another title doesn't. Common Latin phrases and English words left out."""
    out = set()
    for r in records or []:
        try:
            csl = csl_of(r) if isinstance(r, dict) and ("csl" in r or "_archive" in r or "_verify" in r) else (r or {})
            title = str(csl.get("title") or "")
        except Exception:   # (a record that can't be read: its own audit says so)
            continue
        for m in re.finditer(r"<(?:i|em)>(.*?)</(?:i|em)>", title, flags=re.S):
            for w in re.findall(r"[A-Za-z]{4,}", _plain(m.group(1))):
                if w.lower() not in _LATIN_PHRASE and not _english(w) and (w[0].isupper() or _GENUS_SUFFIX_LOWER.search(w.lower())):
                    out.add(w.lower())
    return out


LIST_MESSAGES = {
    "short-journal-forms": ("notice", N_("“{journal}” has {n} short forms in this list: {forms}")),
    "journal-name-forms": ("notice", N_("“{journal}” is written {n} ways in this list: {forms}")),
    "doi-duplicate": ("warning", N_("Two references have the DOI {doi}")),
    "url-duplicate": ("warning", N_("Two references have the address {url}")),
}


def _journal_groups(records: list) -> list[dict]:
    """The list's journal articles grouped by journal: records are one journal when they share an
    ISSN, the same name or short name once normalised, or when one's name is an abbreviation that
    names the other's journal (journalabbr.same_journal), and so on through the list (a whole
    connected group, whatever the records' order). [{"title": the group's name (its most used full
    name, ties to the first in sorted order), "members": [{"i", "short", "form", "kind", "container",
    "abbreviated"}] in record order}], groups sorted by title: the same groups and names however the
    list is ordered. form is what prints as the short name (the stored short name, or a journal name
    stored as an abbreviation) and kind "short" | "name" | "missing" | "bad" (a code or another
    journal's name)."""
    entries = []
    for i, r in enumerate(records):
        csl = csl_of(r)
        if str(csl.get("type") or "") not in JOURNAL_TYPES or rule.kind(csl) == rule.PREPRINT:
            continue
        container = _plain(csl.get("container-title"))
        if not container:
            continue
        short = _plain(csl.get("container-title-short"))
        bad = bool(short) and bool(_short_rules(csl))
        issn = set(journalabbr.issns(csl.get("ISSN")))
        names = {journalabbr.normal(container)} | ({journalabbr.normal(short)} if short and not bad else set())
        names.discard("")
        is_abbr = journalabbr.is_abbreviation(container)
        # (only a name that is an abbreviation stands in for the short name: a full name written
        # another way, "G3: Genes|Genomes|Genetics", is a full-name form (journal-name-forms), never
        # a short form)
        abbreviated = "." in container or is_abbr
        if short and not bad:
            kind, form = "short", short
        elif bad:
            kind, form = "bad", ""
        elif abbreviated:
            kind, form = "name", container
        else:
            kind, form = "missing", ""
        entries.append({"i": i, "short": short, "form": form, "kind": kind, "container": container, "abbreviated": is_abbr,
                        "_issn": issn, "_names": names})
    # One group per connected set (union-find over the links: order plays no part)
    parent = list(range(len(entries)))

    def root(x: int) -> int:
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    def join(x: int, y: int) -> None:
        rx, ry = root(x), root(y)
        if rx != ry:
            parent[max(rx, ry)] = min(rx, ry)
    first: dict = {}
    for n, e in enumerate(entries):
        for k in [("issn", x) for x in e["_issn"]] + [("name", x) for x in e["_names"]]:
            if k in first:
                join(first[k], n)
            else:
                first[k] = n
    by_container: dict[str, list[int]] = {}
    for n, e in enumerate(entries):
        by_container.setdefault(e["container"], []).append(n)
    for n in by_container.values():
        for m in n[1:]:
            join(n[0], m)
    containers = sorted(by_container)
    for x, ca in enumerate(containers):
        for cb in containers[x + 1:]:
            if ("." in ca or "." in cb) and journalabbr.same_journal(ca, cb):
                join(by_container[ca][0], by_container[cb][0])
    found: dict[int, list] = {}
    for n, e in enumerate(entries):
        found.setdefault(root(n), []).append({k: v for k, v in e.items() if not k.startswith("_")})
    groups = []
    for members in found.values():
        names = [m["container"] for m in members]
        full = [c for c in names if "." not in c and not journalabbr.is_abbreviation(c)]
        pool = full or names
        title = min(dict.fromkeys(pool), key=lambda c: (-pool.count(c), c))   # (the group named by a full name when it has one)
        groups.append({"title": title, "members": sorted(members, key=lambda m: m["i"])})
    groups.sort(key=lambda g: (g["title"].casefold(), g["title"]))
    return groups


def _name_form(records: list, group: dict) -> tuple[str | None, dict]:
    """The full name a journal should have across the list, as _list_form for short names: the
    spelling its verified records use (the most used among them), else the one most of the list
    uses; None when two are used equally often (among the verified records, or in the list). Also
    {spelling: count} for the report. Names that are abbreviations aren't counted."""
    counts: dict[str, int] = {}
    verified: dict[str, int] = {}
    for m in group["members"]:
        if m["abbreviated"] or not m["container"]:
            continue
        counts[m["container"]] = counts.get(m["container"], 0) + 1
        if is_verified(records[m["i"]]):
            verified[m["container"]] = verified.get(m["container"], 0) + 1
    if not counts:
        return None, counts
    pool = verified or counts
    ranked = sorted(pool.items(), key=lambda kv: (-kv[1], kv[0]))
    if len(ranked) > 1 and ranked[0][1] == ranked[1][1]:
        return None, counts   # (a tie: no proposal)
    return ranked[0][0], counts


def full_journal_names(records: list) -> dict:
    """{index: full name} for each journal article whose journal's name is stored as an abbreviation
    (journalabbr.is_abbreviation) and that the list itself names in full one way only (the same
    journal: a shared ISSN, its abbreviation, its name shortened): an app printing full names uses it,
    and never guesses one. Records whose journal the list names two ways, or never in full, are left
    out (the audit's journal-full-missing finding says so)."""
    out = {}
    for g in _journal_groups(list(records or [])):
        _, counts = _name_form(records, g)
        if len(counts) != 1:
            continue
        full = next(iter(counts))
        for m in g["members"]:
            if m["abbreviated"]:
                out[m["i"]] = full
    return out


def _list_form(records: list, group: dict) -> tuple[str | None, dict]:
    """The short form a journal should have across the list: the one its verified records use (the
    most used among them), else the one most of the list uses; None when two are used equally
    often (among the verified records, or in the list). Also {form key: [exact forms]} for the
    report."""
    by_key: dict[str, list[str]] = {}
    verified: dict[str, int] = {}
    for m in group["members"]:
        if not m["form"]:
            continue
        k = _form_key(m["form"])
        by_key.setdefault(k, []).append(m["form"])
        if is_verified(records[m["i"]]):
            verified[k] = verified.get(k, 0) + 1
    if not by_key:
        return None, by_key
    counts = {k: len(v) for k, v in by_key.items()}
    pool = verified or counts
    ranked = sorted(pool.items(), key=lambda kv: (-kv[1], kv[0]))
    if len(ranked) > 1 and ranked[0][1] == ranked[1][1]:
        return None, by_key   # (a tie: no proposal)
    return _spelling(by_key[ranked[0][0]]), by_key


def _spelling(spellings: list[str]) -> str:
    """The spelling of a form most of the list uses; two used equally (they differ only in full stops
    or spaces): the one with more full stops (ISO 4's way), then the first in sorted order, whatever
    the list's order."""
    return min(dict.fromkeys(spellings), key=lambda x: (-spellings.count(x), -x.count("."), x))


def _doi_of_url(url: str) -> str:
    m = re.match(r"^https?://(?:dx\.)?doi\.org/(10\.\S+)$", str(url or "").strip(), re.I)
    return idmod.norm_doi(urllib.parse.unquote(m.group(1))) if m else ""


def list_checks(records: list, reports: list | None = None) -> list[dict]:
    """The list's own findings (they block no record's mark): one journal with different short forms,
    one DOI or address twice. With the reports, each record also gets what the list says about it:
    the list's short form for its journal (a suggestion, or the proposal of a code's finding), and a
    DOI or address that belongs to another reference in the list (a finding): the reports are
    changed in place (audit_many calls this; an app that audits record by record calls it once at
    the end, with the reports in the records' order)."""
    out = []
    for g in _journal_groups(records):
        # The journal's full name: written more than one way, and abbreviations the list names in full
        name, counts = _name_form(records, g)
        if len(counts) > 1:
            listed = sorted(counts.items(), key=lambda kv: (-kv[1], kv[0]))
            out.append({"id": "journal-name-forms", "severity": "notice", "message": LIST_MESSAGES["journal-name-forms"][1],
                        "values": {"journal": name or listed[0][0], "n": len(counts),
                                   "forms": ", ".join(f"“{k}” ({n})" for k, n in listed), "form": name or ""},
                        "records": sorted(key_of(records[m["i"]]) for m in g["members"]), "proposed": name})
        if reports is not None and name:
            for m in g["members"]:
                if m["i"] >= len(reports):
                    continue
                rep, rec = reports[m["i"]], records[m["i"]]
                if m["abbreviated"]:
                    for f in rep["findings"]:
                        if f["id"] == "journal-full-missing" and not f.get("change"):
                            f["change"] = {"container-title": name}
                            f["proposal_from"] = "list"
                elif m["container"] != name:
                    _add_suggestion(rep, rec, _suggestion("journal-name-list", "container-title",
                                                          values={"form": name, "name": m["container"]}, stored=m["container"],
                                                          change={"container-title": name}, kind="list"))
        form, by_key = _list_form(records, g)
        if len(by_key) > 1:
            listed = sorted(((k, len(v)) for k, v in by_key.items()), key=lambda kv: (-kv[1], kv[0]))
            out.append({"id": "short-journal-forms", "severity": "notice", "message": LIST_MESSAGES["short-journal-forms"][1],
                        "values": {"journal": g["title"], "n": len(by_key),
                                   "forms": ", ".join(f"“{_spelling(by_key[k])}” ({n})" for k, n in listed),
                                   "form": form or ""},
                        "records": sorted(key_of(records[m["i"]]) for m in g["members"]), "proposed": form})
        if reports is None or not form:
            continue
        for m in g["members"]:
            if m["i"] >= len(reports):
                continue
            rep, rec = reports[m["i"]], records[m["i"]]
            if m["kind"] == "bad":
                for f in rep["findings"]:
                    if f["id"] in ("short-journal-junk", "short-journal-other"):
                        f["change"] = {"container-title-short": form}
                        f["proposal_from"] = "list"
            elif m["kind"] in ("short", "name") and _form_key(m["form"]) != _form_key(form):
                _add_suggestion(rep, rec, _suggestion("short-journal-list", "container-title-short",
                                                      values={"form": form, "short": m["form"]}, stored=m["short"] or None,
                                                      change={"container-title-short": form}, kind="list"))
            elif m["kind"] == "missing":
                rep["suggestions"] = [s for s in rep.get("suggestions") or [] if s["id"] != "short-journal-missing"]
                if journalabbr.normal(form) != journalabbr.normal(g["title"]):
                    _add_suggestion(rep, rec, _suggestion("short-journal-missing", "container-title-short",
                                                          values={"form": form, "from": "list"}, change={"container-title-short": form},
                                                          kind="list"))
    dois: dict[str, list] = {}
    urls: dict[str, list] = {}
    for i, r in enumerate(records):
        csl = csl_of(r)
        d = idmod.norm_doi(csl.get("DOI"))
        if d:
            dois.setdefault(d, []).append(i)
        u = str(csl.get("URL") or "").strip().rstrip("/")
        if u and not _doi_of_url(u):
            urls.setdefault(u.lower(), []).append(i)
    for d, idx in sorted(dois.items()):
        if len(idx) > 1:
            out.append({"id": "doi-duplicate", "severity": "warning", "message": LIST_MESSAGES["doi-duplicate"][1],
                        "values": {"doi": d}, "records": sorted(key_of(records[i]) for i in idx)})
    for u, idx in sorted(urls.items()):
        if len(idx) > 1:
            out.append({"id": "url-duplicate", "severity": "warning", "message": LIST_MESSAGES["url-duplicate"][1],
                        "values": {"url": min(str(csl_of(records[i]).get("URL") or "").strip().rstrip("/") for i in idx)},
                        "records": sorted(key_of(records[i]) for i in idx)})
    if reports is not None:
        _copied_identifiers(records, reports, dois)
    return out


_list_checks = list_checks


def _add_suggestion(report: dict, record: dict, s: dict) -> None:
    dismissed = {d["sig"]: d for d in state_of(record)["dismissed"]}
    d = dismissed.get(s["sig"])
    s["dismissed"] = bool(d)
    if d:
        s["dismissed_by"] = {k: d.get(k) for k in ("by", "when", "note") if d.get(k)}
    report.setdefault("suggestions", [])
    report["suggestions"] = [x for x in report["suggestions"] if not (x["id"] == s["id"] and x["field"] == s["field"])] + [s]


def _title_fold(title) -> str:
    """A title as _copied_identifiers compares two references' titles (a title, not an identifier)."""
    return _title_key(title).casefold().rstrip(".")


def _copied_identifiers(records: list, reports: list, dois: dict) -> None:
    """A DOI (or a doi.org address) whose registry record is another reference of the list, or that
    is another reference's own DOI: copied from that reference. (Two references with one DOI and the
    same title are duplicates: doi-duplicate says so.)"""
    titles: dict[str, list[int]] = {}
    for i, r in enumerate(records):
        k = _title_fold(csl_of(r).get("title"))
        if k:
            titles.setdefault(k, []).append(i)
    for i, rep in enumerate(reports):
        csl = csl_of(records[i])
        own = _title_fold(csl.get("title"))
        hits: list[int] = []
        reg = rep.get("registry_record")
        if reg and any(f["id"] in ("title-differs", "doi-other-work") for f in rep["findings"]):
            rk = _title_fold(_registry_title(reg))
            hits = [j for j in titles.get(rk, []) if j != i and rk != own]
        url_doi = _doi_of_url(csl.get("URL"))
        if not hits and url_doi and url_doi != idmod.norm_doi(csl.get("DOI")):
            hits = [j for j in dois.get(url_doi, []) if j != i and _title_fold(csl_of(records[j]).get("title")) != own]
        if hits:
            j = min(hits, key=lambda x: (key_of(records[x]) or "", _canon(csl_of(records[x]))))   # (the same one whatever the order)
            other = csl_of(records[j])
            field = "DOI" if reg and not url_doi else ("URL" if url_doi else "DOI")
            _add_findings(rep, records[i], [_finding("doi-other-record", field, kind="registry" if field == "DOI" else "rule",
                                                     values={"other": _plain(other.get("title")), "key": key_of(records[j])},
                                                     stored=csl.get(field))])


def audit_many(records, fetch=None, *, known_italic=None, today: _dt.date | None = None, progress=None, each=None,
               max_age: float | None = REGISTRY_MAX_AGE, now: _dt.datetime | None = None, evidence_of=None, retraction_of=None) -> dict:
    """Every record audited: one lookup per DOI (fetch None: the rules only), genus names learned
    from the list's own italics, and the list's own checks. progress(done, total) may return False
    to stop: it is asked after each record, and again (with the same numbers) before each further
    request a record needs beyond its first (an all-versions DOI's version: never more than a few),
    so Stop holds between requests; a request under way finishes first. each(index, report) is called as each record's report is ready (before
    the list's own checks add to it). Every DOI, and every version looked for, is asked once in a
    run. Runs where it is called: an app runs it on a worker thread. {"reports", "summary",
    "list_findings", "complete"} ("complete" False when stopped: the reports and the list's checks
    cover the records done). evidence_of(record) -> a list of evidence items, retraction_of(record) -> Retraction
    Watch's entry or None (rules 11: audit()'s evidence and retraction for each record)."""
    records = list(records or [])
    known = learn_italic(records) | {w.lower() for w in known_italic or ()}
    reports = []
    done_n = [0]

    def stop() -> bool:
        return progress is not None and progress(done_n[0], len(records)) is False

    run = _RunCache(fetch, stop) if fetch is not None else None
    stopped = False
    for i, r in enumerate(records):
        try:
            doi = idmod.norm_doi(csl_of(r).get("DOI"))
        except Exception:   # (a record that isn't one: its audit says so, audit-failed (review F8))
            doi = None
        reg = None
        if run is not None and doi:
            run.armed = False   # (Stop was asked just now, after the record before)
            try:
                reg = _ask(run, doi)
            except _Stopped:
                stopped = True
                break
            finally:
                run.armed = True
        extra = {}
        if evidence_of is not None:
            extra["evidence"] = evidence_of(r)
        if retraction_of is not None:
            extra["retraction"] = retraction_of(r)
        rep = audit(r, reg, known_italic=known, today=today, max_age=max_age, now=now, **extra)
        if run is not None:
            try:
                _resolve_concept(rep, r, run, stop=stop)
            except Exception as e:   # (a version's record of an odd shape: the all-versions finding stays, unresolved)
                rep.setdefault("registry", {})["version_error"] = _trace(e)
            stopped = run.stopped
        reports.append(rep)
        done_n[0] = i + 1
        if each is not None:
            each(i, rep)
        if stopped or (progress is not None and progress(i + 1, len(records)) is False):
            break
    done = records[: len(reports)]
    list_findings = list_checks(done, reports)
    return {"reports": reports, "summary": summary(done, reports), "list_findings": list_findings,
            "complete": len(reports) == len(records)}


# The mark ---------------------------------------------------------------------------------------

class NotVerifiable(ValueError):
    """Why a record can't be marked now (English; the apps translate it)."""


def _check_report(record: dict, report: dict) -> None:
    if not report or report.get("fingerprint") != fingerprint(csl_of(record)):
        raise NotVerifiable(N_("The record has changed since it was audited: audit it again"))
    if report.get("rules") != RULES:
        raise NotVerifiable(N_("The record was audited under other rules: audit it again"))   # (review minor, 23 Dec 2026)
    if doifound.unconfirmed(record):   # (read from the record itself: the fingerprint leaves "_" keys out)
        raise NotVerifiable(N_("Its DOI was found by an app and nobody has confirmed it: confirm the DOI first"))


def _check_fresh(report: dict, max_age: float | None, now: _dt.datetime | None) -> None:
    reg = report.get("registry") or {}
    if reg.get("status") not in REGISTRY_ASKED:
        return
    age = _registry_age({"fetched": reg.get("fetched")}, now or _utc_now())
    if reg.get("stale") or (max_age is not None and (age is None or age > max_age)):
        raise NotVerifiable(N_("The registry's answer is too old to mark the record: audit it again"))


def _mark(report: dict, by: str, when: str | None, person: list, note: str = "") -> dict:
    """The mark: who, when, with what, and which printed details the registry confirmed and which a
    person did (the apps show it as it is)."""
    checked = report.get("checked") or {}
    # (a registry difference a person set aside: that detail is theirs, never the registry's)
    kept = [f["field"] for f in report.get("findings") or []
            if f.get("dismissed") and f.get("kind") == "registry" and f.get("id") != NEEDS_PERSON]
    registry = [f for f in checked.get("registry") or [] if f not in kept]
    person = list(dict.fromkeys(list(checked.get("person") or []) + list(person) + kept))
    how = "hand" if not registry else ("audit" if not person else "audit+hand")
    mark = {"v": MARK_FORMAT, "how": how, "by": str(by or ""), "tool": TOOL, "when": when or fmt.now(),
            "fingerprint": report["fingerprint"], "fields": {"registry": registry, "person": person}}
    parts = {f: list(p) for f, p in (checked.get("parts") or {}).items() if f in registry}
    if parts:
        mark["fields"]["parts"] = parts   # ({"issued": ["year"]}: the registry confirmed the year only)
    reg = report.get("registry") or {}
    if reg.get("status") in REGISTRY_ASKED:
        mark["registry"] = {"source": reg.get("source"), "doi": reg.get("doi"), "fetched": reg.get("fetched"),
                            "status": reg.get("status")}
        # (the second index the "registry" fields were confirmed with too: audit rules 8)
        mark["second"] = {k: (report.get("second") or {}).get(k) or "" for k in ("status", "source", "index", "name")}
    if note:
        mark["note"] = str(note)
    evidence = [{k: str(e.get(k) or "") for k in ("kind", "source", "status")} for e in report.get("evidence") or [] if isinstance(e, dict)]
    if evidence:
        mark["evidence"] = evidence   # (rules 11, E7: what evidence the mark was made with; additive, MARK_FORMAT stays 4)
    kept = [f["sig"] for f in report.get("findings") or [] if f.get("dismissed")]
    if kept:
        mark["kept"] = kept
    return mark


def mark_verified(record: dict, report: dict, by: str, when: str | None = None, *, max_age: float | None = REGISTRY_MAX_AGE,
                  now: _dt.datetime | None = None) -> dict:
    """The record marked verified by the audit: allowed only when the registry was asked and agreed,
    its answer is fresh (no older than max_age seconds now), and every printed detail is confirmed
    (by the registry, or by a person: registry-cannot-confirm settled); nothing open. NotVerifiable
    otherwise. The mark says which details the registry confirmed and which a person did ("how":
    "audit" all by the registry, "audit+hand" some by a person)."""
    _check_report(record, report)
    if not report.get("can_mark"):
        raise NotVerifiable(N_("The audit left something open, or the registry wasn't asked"))
    _check_fresh(report, max_age, now)
    state = state_of(record)
    state["mark"] = _mark(report, by, when, [])
    return with_state(record, state)


def approve_by_hand(record: dict, report: dict, by: str, note: str = "", when: str | None = None, *,
                    max_age: float | None = REGISTRY_MAX_AGE, now: _dt.datetime | None = None) -> dict:
    """The record marked verified by a person who checked it against the source: for a record no
    registry knows (no DOI, or a DOI neither registry has, once that finding is dismissed: every
    printed detail is the person's), or one whose registry agrees with all it gives and can't confirm
    the rest (registry-cannot-confirm: the person confirms those details, recorded with who and when
    and held to the record's fingerprint). Every other finding must be fixed or dismissed first."""
    _check_report(record, report)
    if not report.get("can_approve"):
        raise NotVerifiable(N_("Approving by hand is for records no registry can check, once nothing else is open"))
    state = state_of(record)
    stamp = when or fmt.now()
    need = next((f for f in report.get("findings") or [] if f["id"] == NEEDS_PERSON and not f.get("dismissed")), None)
    if need is not None:
        _check_fresh(report, max_age, now)
        state = state_of(_confirm(record, need, by, note, stamp))
        person = list(need.get("fields") or [])
    else:
        person = printed_fields(csl_of(record))
    rep = copy.deepcopy(report)
    if need is not None:
        rep["checked"] = {**(rep.get("checked") or {}), "person": list(dict.fromkeys((rep.get("checked") or {}).get("person", []) + person)),
                          "unconfirmed": []}
        for f in rep["findings"]:
            if f["id"] == NEEDS_PERSON:
                f["dismissed"] = True
    else:
        rep["checked"] = {**(rep.get("checked") or {}), "registry": [], "person": person, "unconfirmed": []}
    state["mark"] = _mark(rep, by, stamp, person, note)
    return with_state(record, state)


def _confirm(record: dict, finding: dict, by: str, note: str, when: str) -> dict:
    """registry-cannot-confirm settled: the person confirms its details for the record as it is now."""
    if finding.get("fingerprint") != fingerprint(csl_of(record)):
        raise NotVerifiable(N_("The record has changed since it was audited: audit it again"))
    state = state_of(record)
    state["dismissed"] = [d for d in state["dismissed"] if not (d.get("id") == NEEDS_PERSON and d.get("fingerprint") != finding["fingerprint"])]
    entry = {"sig": finding["sig"], "id": NEEDS_PERSON, "field": finding.get("field") or "", "by": str(by or ""), "when": when,
             "fields": list(finding.get("fields") or []), "fingerprint": finding["fingerprint"]}
    if note:
        entry["note"] = str(note)
    state["dismissed"] = [d for d in state["dismissed"] if d["sig"] != finding["sig"]] + [entry]
    return with_state(record, state)


def dismiss_finding(record: dict, finding: dict, by: str, note: str = "", when: str | None = None) -> dict:
    """A finding set aside ("keep mine", or a false alarm): it stays dismissed while the values it
    names stay the same. registry-cannot-confirm set aside is a person's confirmation of the details
    it lists, against the source: it holds while the record's fingerprint stays the same."""
    if finding.get("id") == NEEDS_PERSON:
        return _confirm(record, finding, by, note, when or fmt.now())
    if finding.get("id") == FOUND_UNCONFIRMED:
        raise NotVerifiable(N_("A DOI an app found is confirmed by a person, or taken off: it is never set aside"))
    state = state_of(record)
    if any(d["sig"] == finding["sig"] for d in state["dismissed"]):
        return with_state(record, state)
    entry = {"sig": finding["sig"], "id": finding["id"], "field": finding.get("field") or "", "by": str(by or ""), "when": when or fmt.now()}
    if note:
        entry["note"] = str(note)
    state["dismissed"].append(entry)
    return with_state(record, state)


def confirm_found_doi(record: dict, by: str, when: str | None = None, *, legacy=None) -> dict:
    """The record with its found DOI confirmed by a person (by: who checked that the DOI is this paper's,
    when): the record of how the DOI came keeps the confirmation ("confirmed": {"by", "when"}), never
    deleted. The one way to clear doi-found-unconfirmed. legacy: archive's earlier record
    (health.doi_found), written into the details here. NotVerifiable when the DOI wasn't found by an
    app, or no one is named. One already confirmed stays as it was."""
    found = doifound.of(record, legacy)
    if not found:
        raise NotVerifiable(N_("Its DOI wasn't found by an app: there is nothing to confirm"))
    who = str(by or "").strip()
    if not who:
        raise NotVerifiable(N_("Confirming a DOI needs the name of the person who checked it"))
    out = copy.deepcopy(record)
    held = doifound.details(out)
    if doifound.is_confirmed(found):
        held[doifound.DOI_FOUND] = found
        return out
    rec = {k: v for k, v in found.items() if k != "confirmed"}
    rec["confirmed"] = {"by": who, "when": when or fmt.now()}
    held[doifound.DOI_FOUND] = rec
    return out


def undismiss(record: dict, sig: str) -> dict:
    """A dismissal taken back; the mark goes with it (it may have rested on it)."""
    state = state_of(record)
    state["dismissed"] = [d for d in state["dismissed"] if d["sig"] != sig]
    state["mark"] = None
    return with_state(record, state)


def clear_mark(record: dict) -> dict:
    state = state_of(record)
    state["mark"] = None
    return with_state(record, state)


def apply_audit(record: dict, report: dict, by: str, when: str | None = None, *, now: _dt.datetime | None = None) -> dict:
    """What an audit means for the mark: marked when it can be; a mark taken off when a newer audit
    of the record's details finds something open (a hand approval stays while only what a person
    settles is open). A mark made under earlier rules, or whose fingerprint can't be compared with
    the audit's (another version, none, one that can't be read), is taken off too: an audit of these
    details is all there is to go by (review of 22 Dec 2026). A mark made at other details than these
    (status "changed") stays as it is: it already doesn't count. now: the time the registry's answer is
    measured against (mark_verified's; the clock when None)."""
    current = report.get("fingerprint") == fingerprint(csl_of(record))
    if report.get("can_mark") and current:
        try:
            return mark_verified(record, report, by, when, now=now)
        except NotVerifiable:
            return copy.deepcopy(record)   # (the registry's answer has grown too old since: audit again)
    mark = state_of(record)["mark"]
    if not mark or not current:
        return copy.deepcopy(record)
    open_ids = {f["id"] for f in report.get("findings") or [] if not f.get("dismissed")}
    if not (open_ids or (report.get("registry") or {}).get("status") in ("differs", "not-found")):
        return copy.deepcopy(record)
    mfp = str(mark.get("fingerprint") or "")
    comparable = _fingerprint_version(mfp) == _fingerprint_version(report.get("fingerprint")) and not _earlier_rules(mark)
    if comparable and mfp != report.get("fingerprint"):
        return copy.deepcopy(record)   # (marked at other details: "changed")
    if comparable and is_verified(record) and mark.get("how") == "hand" and open_ids <= set(HAND_SETTLES):
        return copy.deepcopy(record)
    return clear_mark(record)


# Repair ---------------------------------------------------------------------------------------

def _no_doubled_page(f: dict) -> None:
    """No repair writes a lone page doubled ("305-305"), by any route: a proposal of one is the lone page, and
    never ticked (review G1 of 23 Dec 2026; fix a)."""
    change = f.get("change") or {}
    for field in ("page", "article-number"):
        v = change.get(field)
        lone = _doubled_page(str(v)) if isinstance(v, str) else ""
        if lone:
            change[field] = lone
            f["safe"] = False


def _rank(f: dict) -> int:
    """Whose proposal leads a field: the registry's (0), a rule's (1), a registry's in doubt (2), a
    suggestion (3)."""
    if f.get("suggestion"):
        return 3
    if f["kind"] == "registry":
        return 2 if f["registry_may_be_wrong"] else 0   # (never evidence_supports: evidence never changes which proposal leads (review M1))
    return 1


def _replaces_doi(csl: dict, value) -> bool:
    """Whether a proposed DOI takes the place of another DOI the record has (a DOI added to a record
    with none, or the same DOI written otherwise, is not)."""
    mine = idmod.norm_doi((csl or {}).get("DOI"))
    return bool(mine) and idmod.norm_doi(value) != mine


def _changes_year(csl: dict, value) -> bool:
    """Whether a proposed "issued" changes the year the reference prints (or takes it out)."""
    parts = value.get("date-parts") if isinstance(value, dict) else None
    new = _year(parts[0]) if isinstance(parts, list) and parts and isinstance(parts[0], list) else None
    return new != fmt.year_of(csl)


def changes_who(before, after) -> bool:
    """Whether a proposed name list (authors, editors…) names other people than the stored one: another
    family name in a place, a name added or taken out, a given name that differs (_given_check); never
    for a list filled in where there was none, a list cut short ("et al.") completed after the names it
    has, or one only written otherwise (initials for given names, full stops, capitals, accents)."""
    whole = _dicts(before)
    a, b = named_people(whole), named_people(_dicts(after))
    if not a:
        return False
    cut = len(a) < len(whole)
    if len(b) < len(a) or (not cut and len(b) != len(a)):
        return True
    if [_family_key(p) for p in a] != [_family_key(p) for p in b[:len(a)]]:
        return True
    return any(_given_check(x.get("given"), y.get("given")) == "differs" for x, y in zip(a, b))


def alone(field: str, stored, proposed) -> bool:
    """A review's row the person ticks on its own, seeing the value before and after: never ticked for
    them and never by Tick All, whatever proposed it (a registry, a rule, a list, a corrections file,
    an AI agent). One that changes which DOI a reference holds (another DOI, one where there was none,
    one taken out, a clean-up that isn't the same DOI: ids.tidy_only), the year it prints (one it had
    changed or taken out), or who one of its authors (or editors…) is (changes_who). Cross-app re-check
    of 22 Dec 2026, S-1: an AI agent's DOI went in through Tick All as the person's own. field: a
    review's key ("issued", "author@2": the field before "@")."""
    base = str(field or "").split("@", 1)[0]
    if base == "DOI":
        return not idmod.tidy_only(stored, proposed)
    if base == "issued":
        # (a year changed, taken out, or put in where there was none: as _changes_year, and as a DOI
        # where there was none; cross-app re-check 2, S3)
        had = fmt.year_of({"issued": stored}) if isinstance(stored, dict) else None
        return had != (fmt.year_of({"issued": proposed}) if isinstance(proposed, dict) else None)
    if isinstance(stored, list) and any(isinstance(p, dict) for p in stored):
        if not named_people(_dicts(stored)):   # (only "et al.": names put in where there were none)
            return bool(named_people(_dicts(proposed)))
        return changes_who(stored, proposed)
    if base in NAME_VARIABLES and not named_people(_dicts(stored)) and named_people(_dicts(proposed)):
        return True   # (a name list put in where there was none: who the authors are, as the person's own tick)
    return False


def repair_proposal(record: dict, report: dict) -> list[dict]:
    """For each field an open finding proposes a value for: {"field", "label", "stored", "proposed"
    (None: take it out), "findings" [sigs], "ids", "safe", "alone" (alone(): ticked only by the person,
    one at a time; never safe), "registry_may_be_wrong", "source"
    ("registry" | "rule" | "list"), "suggestion" (a suggestion, or a proposal from the journal list
    rather than the journal's own form: never pre-ticked), "alternatives"? [{"proposed", "findings",
    "source", "suggestion"}]}. The registry's value leads, then a rule's, then a registry value in
    doubt, then a suggestion; a suggestion makes a row only for a field no finding proposes for."""
    csl = csl_of(record)
    groups: dict[str, list] = {}
    for f in report.get("findings") or []:
        if f.get("dismissed") or not f.get("change"):
            continue
        for field, value in f["change"].items():
            groups.setdefault(field, []).append((f, value))
    # Suggestions only where no finding proposes anything for the field
    for s in report.get("suggestions") or []:
        if s.get("dismissed") or not s.get("change"):
            continue
        for field, value in s["change"].items():
            if field not in groups or all(f.get("suggestion") for f, _v in groups[field]):
                groups.setdefault(field, []).append((s, value))
    rows = []
    for field, items in groups.items():
        # (single names' proposals: the one that may be ticked leads; the one with every name, never ticked, after)
        items.sort(key=lambda fv: (_rank(fv[0]), 0 if fv[0].get("edit") and fv[0]["safe"] else 1))
        options: list[dict] = []
        for f, value in items:
            suggested = bool(f.get("suggestion")) or f.get("proposal_from") == "nlm"
            same = next((o for o in options if o["proposed"] == value), None)
            if field == "DOI" and (_replaces_doi(csl, value) or not idmod.tidy_only(csl.get("DOI"), value)):
                # (no row that changes which DOI a record holds starts ticked: another DOI, a DOI where
                # there was none, a clean-up that isn't the same DOI (ids.tidy_only): review of 22 Dec 2026)
                suggested_safe = False
            elif field == "issued" and _changes_year(csl, value):
                suggested_safe = False   # (a change of the printed year: never pre-ticked, from any finding (review S1a))
            else:
                suggested_safe = True
            if same is None:
                options.append({"proposed": copy.deepcopy(value), "findings": [f["sig"]], "ids": [f["id"]],
                                "safe": f["safe"] and not suggested and suggested_safe,
                                "registry_may_be_wrong": f["registry_may_be_wrong"], "source": f["kind"], "suggestion": suggested})
            else:
                same["findings"].append(f["sig"])
                same["ids"].append(f["id"])
                same["safe"] = same["safe"] and f["safe"] and not suggested and suggested_safe
                same["suggestion"] = same["suggestion"] and suggested
        lead = options[0]
        if lead["proposed"] == csl.get(field) or (lead["proposed"] is None and csl.get(field) in (None, "", [], {})):
            continue
        row = {"field": field, "label": FIELD_LABELS.get(field, field), "stored": copy.deepcopy(csl.get(field)), **lead}
        row["alone"] = alone(field, row["stored"], row["proposed"])   # (the person's own tick only: never Tick All)
        if row["alone"]:
            row["safe"] = False
        row["ids"] = list(dict.fromkeys(i for o in options for i in o["ids"]))
        if len(options) > 1:
            row["alternatives"] = [{k: o[k] for k in ("proposed", "findings", "source", "suggestion")} for o in options[1:]]
        rows.append(row)
    if doifound.unconfirmed(record):
        # (a DOI an app found that nobody has confirmed: its registry's record may be another work's, so
        # none of its values is offered until a person confirms the DOI (audit rules 7, 22 Dec 2026: Apply
        # changed 154 of 197 such records); a rule's row stays, for the person's own tick only)
        rows = [r for r in rows if r["source"] != "registry"]
        for r in rows:
            r["alternatives"] = [a for a in r.get("alternatives") or [] if a.get("source") != "registry"]
            if not r["alternatives"]:
                r.pop("alternatives")
    for r in rows:
        # (the one predicate for both apps: what starts ticked, what Tick All may tick, what only the
        # person's own tick takes: tick_level)
        r["tick"] = tick_level(record, report, r)
        r["safe"] = r["tick"] == "pre"
        r["bulk"] = r["tick"] in ("pre", "bulk")
    return sorted(rows, key=lambda r: FIELD_ORDER.index(r["field"]) if r["field"] in FIELD_ORDER else 99)


# Which rows start ticked, and which Tick All ticks (audit rules 7, 22 Dec 2026) ------------------------

# The journal's findings whose row may be ticked: a full name for an abbreviation of the same name, a
# journal put in where there was none (anything else, another journal, a list's form, the publisher's
# name taken for a journal, a server: the person's own tick)
_JOURNAL_TICKABLE = ("journal-abbreviated", "journal-missing")
# Text fields whose rows may be ticked only when they tidy the text (spaces, invisible characters): any
# other change, of a word, a capital, italics, a dash, is the person's own
_TEXT_FIELDS = ("title", "title-short", "container-title", "collection-title", "event-title", "publisher", "publisher-place")
# Findings whose row takes a stored value out, or changes it, on a house style's ground rather than a fact's
# (rules 11, end-to-end test of 23 Dec 2026): the person's own tick, never pre-ticked or ticked by Tick All
_HOUSE_STYLE = ("pages-server-number",)
_NAME_PARTS_TEXT = ("family", "given", "literal", "suffix", "dropping-particle", "non-dropping-particle")


def _name_form_change(stored, proposed) -> str:
    """How a proposed name list (or one name) differs from the stored one when it changes only a form:
    "characters" (only invisible or no-break characters, spaces as a space: the same names as they print),
    "initials" (only full stops and spaces: "Rio A" and "Rio A.", "J.A." and "J. A.": a house style's choice
    the owner hasn't made, N3), "" (anything more, or not name lists)."""
    a = [stored] if isinstance(stored, dict) else stored
    b = [proposed] if isinstance(proposed, dict) else proposed
    if not isinstance(a, list) or not isinstance(b, list) or len(a) != len(b) or a == b:
        return ""
    if not all(isinstance(p, dict) for p in a + b):
        return ""

    def chars(p):
        return {k: re.sub(r"[\s\u00a0\u202f\u2007]+", " ", _INVISIBLE.sub("", _CONTROL.sub("", str(v)))).strip() if isinstance(v, str) else v
                for k, v in p.items() if v not in (None, "")}

    def form(p):
        return {k: re.sub(r"[\s.]+", "", v) if isinstance(v, str) else v for k, v in chars(p).items()}
    if [chars(x) for x in a] == [chars(y) for y in b]:
        return "characters"
    if [form(x) for x in a] == [form(y) for y in b]:
        return "initials"
    return ""


def _tidy_only_text(stored, proposed) -> bool:
    """Whether a text's proposed value is the stored one tidied only: the same characters once invisible
    characters are taken out and spaces made single."""
    def norm(v):
        t = unicodedata.normalize("NFC", str(v or ""))
        t = _INVISIBLE.sub("", _CONTROL.sub("", t))
        t = re.sub(r"[\s\u00a0\u202f\u2007]+", " ", t)
        return t.strip()
    return isinstance(proposed, str) and norm(stored) == norm(proposed)


def tick_why(record: dict, report: dict, row: dict) -> str:
    """Why a review's row is the person's own tick only (never ticked for them, never by Tick All), or ""
    when it may be ticked: "alone" (it changes which DOI, the year, or who an author is: alone()),
    "doubted" (a registry value in doubt, a suggestion, the journal list's or NLM's form), "found-doi" (the
    record's DOI was found by an app and nobody confirmed it), "other-work" (the DOI's record may be
    another item: other_work_reasons), "type" (a type the indexes don't confirm alone, or the type
    itself), "capitals" (a value in capitals), "text" (a title or name changed beyond spaces: a word, a
    capital, italics), "journal" (another journal's name, a book's or series' title, a back file's name
    of today), "pages" (a range turned into one page or an e-locator); rules 11: "evidence" (a proposal
    from evidence, or one usable evidence prints otherwise), "house-style" (a value taken out or changed
    on a house style's ground: a preprint's number in the pages, only the stops or spaces of a name's
    initials)."""
    csl = csl_of(record)
    field = str(row.get("field") or "").split("@", 1)[0]
    stored, proposed = row.get("stored"), row.get("proposed")
    report = report or {}
    if row.get("alone") or alone(field, stored, proposed):
        return "alone"
    if field in NAME_VARIABLES and _suffix_changed(stored, proposed):
        return "alone"   # (a suffix added, taken off or changed: "Jr", "Sr", "III" say which person it is)
    sigs = set(row.get("findings") or [])
    behind = [f for f in (report.get("findings") or []) + (report.get("suggestions") or []) if f.get("sig") in sigs]
    if any(f.get("evidence_doubts") or f.get("evidence") or f.get("evidence_supports") for f in behind):
        return "evidence"   # (rules 11, E4/E6: a proposal from evidence, one the PDF or the page prints otherwise, or a
                            # registry value it prints otherwise)
    if row.get("registry_may_be_wrong") or row.get("suggestion") or any(f.get("suggestion") or f.get("registry_may_be_wrong")
                                                                          or f.get("proposal_from") in ("list", "nlm") for f in behind):
        return "doubted"
    if doifound.unconfirmed(record) or any(f.get("id") == FOUND_UNCONFIRMED for f in report.get("findings") or []):
        return "found-doi"
    if row.get("source") == "registry" and (report.get("other_work") or any(f.get("id") == "doi-other-work" for f in report.get("findings") or [])):
        return "other-work"
    if set(row.get("ids") or []) & set(_HOUSE_STYLE) or any(f.get("id") in _HOUSE_STYLE for f in behind):
        return "house-style"   # (a value taken out on a house style's ground: a preprint's number in the pages (N5))
    if field == "type" or not markable_type(csl):
        return "type"
    # (capitals: a text's or a name's only; an identifier's letters (a DOI's "QUILL") are no sign)
    texts = [proposed] if isinstance(proposed, str) and field in _TEXT_FIELDS else []
    if (texts and any(_caps_run(t) for t in texts) and not any(_caps_run(t) for t in ([stored] if isinstance(stored, str) else []))) \
            or (field in NAME_VARIABLES and isinstance(proposed, list) and _people_caps(proposed) and not _people_caps(stored)):
        return "capitals"
    if field in _TEXT_FIELDS and field != "container-title" and not _tidy_only_text(stored, proposed):
        return "text"
    if field in NAME_VARIABLES and _name_form_change(stored, proposed) == "initials":
        return "house-style"   # (only the stops or spaces of initials: house style, the owner's to choose (N3))
    if field == "container-title":
        ids = set(row.get("ids") or [])
        if not ids or not ids <= set(_JOURNAL_TICKABLE) or str(csl.get("type") or "") != "article-journal" \
                or _back_file_or_unknown(report, csl):
            return "journal"
    if field in ("page", "article-number"):
        a1, b1 = _pages(str(stored or "")) if isinstance(stored, str) else ("", "")
        a2, b2 = _pages(str(proposed or "")) if isinstance(proposed, str) else ("", "")
        if field == "article-number" or (b1 and not b2) or (isinstance(proposed, str) and re.search(r"[A-Za-z]", proposed)
                                                             and not re.search(r"[A-Za-z]", str(stored or ""))):
            return "pages"
    if field in NAME_VARIABLES and isinstance(proposed, list) and any(_TRAILING_PARTICLE.search(str(p.get("given") or ""))
                                                                      for p in _dicts(proposed)):
        return "text"
    return ""


def _suffix_changed(stored, proposed) -> bool:
    """Whether a list of people's suffixes differ place by place ("Jr" added to the first author)."""
    if not isinstance(stored, list) or not isinstance(proposed, list):
        return False

    def suf(p):
        return re.sub(r"[\s.,]", "", str((p or {}).get("suffix") or "")).lower() if isinstance(p, dict) else ""
    return any(suf(a) != suf(b) for a, b in zip(stored, proposed))


def _back_file_or_unknown(report: dict, csl: dict) -> bool:
    """Whether the report's registry record is a back file's (back_file), or that can't be told: a report
    kept without its registry record (archive keeps them slim) and made before reports said so itself.
    Can't be told: a back file, so the journal's row is the person's (the blocking reading wins)."""
    rec = report.get("registry_record")
    if isinstance(rec, dict):
        return back_file(rec, fmt.year_of(csl))
    if "back_file" in report:
        return bool(report["back_file"])
    return True


def tick_level(record: dict, report: dict, row: dict) -> str:
    """The one predicate both apps use for a review's row (audit rules 7, 22 Dec 2026): "pre" (it starts
    ticked: the engine calls it safe and nothing about it is in doubt), "bulk" (not ticked to start,
    but Tick All may tick it) or "person" (only the person's own tick, one row at a time: tick_why says
    why). Tick All never ticks a row the app itself doubts; no row that changes a year, a DOI or who an
    author is starts ticked or is ticked by Tick All."""
    if tick_why(record, report, row):
        return "person"
    level = "pre" if row.get("safe") and not row.get("suggestion") else "bulk"
    field = str(row.get("field") or "").split("@", 1)[0]
    if level == "pre" and field in NAME_VARIABLES and _name_form_change(row.get("stored"), row.get("proposed")) == "characters":
        return "bulk"   # (only a no-break space or an invisible character in a name: Tick All may tick it, never ticked to start; rules 11)
    return level


def changes_of(rows) -> dict:
    """{field: value} from accepted rows (None: take the field out), as a library's change_csl takes it."""
    return {r["field"]: copy.deepcopy(r["proposed"]) for r in rows or []}


def apply_repair(record: dict, rows) -> dict:
    """A copy of the record with the accepted rows' values (rows from repair_proposal, or
    {field: value}). The mark isn't touched: the changed details no longer match it. A DOI taken in
    place of one an app found that nobody has confirmed (the registry's alias or version DOI, a
    clean-up that isn't the same DOI) takes the record of how it came with it, still unconfirmed
    (doifound.follow: cross-app check of 22 Dec 2026, M1)."""
    changes = rows if isinstance(rows, dict) else changes_of(rows)
    followed = doifound.follow(record, changes)
    moved = None if doifound.DOI_FOUND in changes else followed.get(doifound.DOI_FOUND)
    if moved is not None:
        changes = {k: v for k, v in followed.items() if k != doifound.DOI_FOUND}
    csl = copy.deepcopy(csl_of(record))
    for field, value in changes.items():
        if value in (None, "", [], {}):
            csl.pop(field, None)
        else:
            csl[field] = copy.deepcopy(value)
    out = with_csl(record, csl)
    if moved is not None:
        doifound.details(out)[doifound.DOI_FOUND] = moved   # (a library reference's details, or a document's copy itself)
    return out


# Counts --------------------------------------------------------------------------------------

def summary(records, reports=None, *, status_of=None) -> dict:
    """{"total", "verified", "changed", "earlier_rules", "unverified", "need_checking", "open_findings",
    "line", "attention"} ("verified", "changed", "earlier_rules" and "unverified" add up to "total";
    only "verified" counts: a mark made under earlier rules needs checking): line {"message", "values"} ("124 of 124 verified"); attention the same
    ("3 need checking"), or None when every record is verified. With reports, also "registry" (how
    many reports have each registry status: "differs-kept" is never counted as "agreed") and
    "indexes_agree" (how many the two indexes confirm alone, the registry and a second index: indexes_agree).
    status_of: for an app that knows more than a record holds (Retraction Watch's list: retraction_holds; its
    library's later check), the status it reads a verified record as (None: status()'s); it never makes a
    record verified that status() doesn't (24 Dec 2026)."""
    records = list(records or [])
    states = [status(r) for r in records]
    if status_of is not None:
        # (an app that knows more than a record holds: it may read a verified one otherwise, never the other way)
        states = [(str(status_of(r) or st) if st == "verified" else st) for r, st in zip(records, states)]
    total, verified, changed = len(records), states.count("verified"), states.count("changed")
    earlier = states.count("earlier-rules")
    need = total - verified
    out = {"total": total, "verified": verified, "changed": changed, "earlier_rules": earlier,
           "unverified": total - verified - changed - earlier,
           "doi_unconfirmed": states.count("doi-unconfirmed"),   # (marked, its DOI found and not confirmed: in "unverified")
           "need_checking": need,
           "line": {"message": N_("{verified} of {total} verified"), "values": {"verified": verified, "total": total}},
           "attention": {"message": N_("{n, plural, one {# needs checking} other {# need checking}}"), "values": {"n": need}} if need else None}
    if reports is not None:
        by_sev = {s: 0 for s in SEVERITIES}
        for rep in reports:
            for f in rep.get("findings") or []:
                if not f.get("dismissed"):
                    by_sev[f["severity"]] = by_sev.get(f["severity"], 0) + 1
        out["open_findings"] = by_sev
        out["with_open"] = sum(1 for rep in reports if rep.get("open"))
        statuses: dict[str, int] = {}
        for rep in reports:
            st = (rep.get("registry") or {}).get("status") or "not-asked"
            statuses[st] = statuses.get(st, 0) + 1
        out["registry"] = statuses
        out["indexes_agree"] = sum(1 for rep in reports if indexes_agree(rep))
    return out


# The command line --------------------------------------------------------------------------------

def _read_records(path: str) -> list:
    with open(path, encoding="utf-8") as fh:
        data = json.load(fh)
    if isinstance(data, list):
        return [r for r in data if isinstance(r, dict)]
    if isinstance(data, dict):
        for k in ("references", "items", "refs"):
            if isinstance(data.get(k), list):
                return [r for r in data[k] if isinstance(r, dict)]
        return [data]
    return []


def main(argv=None) -> int:
    """Audit a CSL-JSON file (a list of items, a document's references.json, or one item) and print
    the findings as JSON. Reads the file only; never writes anything."""
    from .. import i18n
    ap = argparse.ArgumentParser(prog="python -m labapp.references.verify", description="Audit the references in a CSL-JSON file.")   # i18n-ignore (developers' tool)
    ap.add_argument("file", help="a CSL-JSON file")
    ap.add_argument("--offline", action="store_true", help="the rules only: ask no registry")
    ap.add_argument("--recorded", metavar="DIR", help="answer from saved Crossref / DataCite responses in DIR, never the network")
    ap.add_argument("--open-only", action="store_true", help="leave dismissed findings out")
    ap.add_argument("--max-age", type=float, metavar="HOURS", default=REGISTRY_MAX_AGE / 3600,
                    help="a registry answer older than this can't mark a record (default 24; 0: no limit)")
    args = ap.parse_args(argv)
    records = _read_records(args.file)
    fetch = None if args.offline else (recorded_fetcher(args.recorded) if args.recorded else registry_fetcher())
    got = audit_many(records, fetch, max_age=args.max_age * 3600 if args.max_age else None)
    for rep in got["reports"]:
        rep.pop("registry_record", None)
        if args.open_only:
            rep["findings"] = [f for f in rep["findings"] if not f.get("dismissed")]
        for f in rep["findings"]:
            f["text"] = i18n.format(f["message"], f["values"])
    for lf in got["list_findings"]:
        lf["text"] = i18n.format(lf["message"], lf["values"])
    s = got["summary"]
    s["text"] = i18n.format(s["line"]["message"], s["line"]["values"])
    json.dump(got, sys.stdout, ensure_ascii=False, indent=2, default=str)
    sys.stdout.write("\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
