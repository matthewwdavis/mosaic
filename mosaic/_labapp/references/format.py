"""The library format: what each file in a library holds, how it is written, and checks that a
file is as it should be. It is fixed: every device and every app of the suite (archive, prose, the
web page) reads these files.

A library is a folder that is also a git repository. Every file is UTF-8 JSON written with sorted
keys, two-space indent and a final newline (dumps), so two devices write the same bytes for the
same content. Unknown fields are kept wherever they are found (a newer version may add some):
nothing here drops a field it doesn't know.

Format 2 (since 2026-12-07; format 1 before: notes inside each reference, "files" a string)
--------------------------------------------------------------------------------------------

    archive.json      {"format": 2, "read_requires": 2, "id": uuid, "name", "kind": "personal" | "shared",
                       "created": ISO,
                       "files"?: {"kind": "lfs" | "branch" | "store",
                                  "store"?: {"type": "folder" | "webdav" | "s3", "label": "<non-secret description>"}},
                       "keys"?: {"pattern": "<citation-key template>"},      (absent: FamilyYear-xx)
                       "upgraded"?: [{"from": 1, "to": 2, "at": ISO, "by": "archive <version>"}],
                       "share_files"?: false, ...}   (false: a shared library shares only details; a personal one
                                                       keeps its PDFs on the computers that have them)
                      (format 1's "files": "lfs" | "branch" reads as {"kind": ...}; credentials never here)
    refs/<id[:2]>/<id>.json
                      one reference: {"format": 2, "id": "r…", "key", "aliases", "csl", "folders", "labels",
                       "attachments": [{"id": "a…", "name", "sha256", "size", "mime", "role": "main" |
                                        "supplement" | "other" | "snapshot", "source", "licence",
                                        "open_access", "share": "auto" | "yes" | "no", "added",
                                        "derived"?: {"ocr": {"sha256", "size", "engine", "languages", "made"}}}],
                       "related": {"preprint_of", "published_as", "see_also": [ref ids] (both ways),
                                   "preprints"?: [...]},
                       "flags", "health" (…, "kind"?: {"is": "preprint" | "paper", "by": "hand", "when"}: what
                                   the person said it is, over what its details say: preprintrule;
                                   "verify"?: {"mark"?, "dismissed"?}: the citation audit's verified
                                   mark and the findings set aside, verify.py),
                       "origin": {"via": "extension" | "identifier" | "pdf" | "manual" |
                                   "import:<source>" | "shared" | "document" | "web" | "phone" |
                                   "feed:<feed id>" | ...}, "added", "added_by", "modified", "deleted"}
                      No "notes" (format 1 kept them here; a format-2 reader that finds some folds them
                      into notes/ at the next checkpoint).
    notes/<id[:2]>/<id>.json
                      one note: {"format": 2, "id": "n…", "title": "", "body": "<Markdown>", "refs": [ref ids],
                       "folders": [], "labels": [], "files": [{"sha256", "size", "name", "mime"}],
                       "origin": {"via": "user" | "annotations" | "agent:<name>" | "import:<source>" | "web"},
                       "by", "created", "modified", "deleted": null | ISO, "conflicts"?: [...]}
                      refs [] a standalone note; [one] a paper's note; several a note on several papers.
                      body: CommonMark + GFM tables and task lists; citations [@key]; links
                      archive://ref/<lib>/<id>, archive://annotation/<lib>/<id>; pictures
                      archive://file/<sha256> (the file in files/, listed in "files").
    annotations/<id[:2]>/<id>.json
                      {"format": 2, "annotations": [{"id": "h…", "type": "highlight" | "underline" | "note" |
                       "area" | "ink" | "text", "attachment": sha256, "page", "rects", "colour", "comment",
                       "by", "created", "modified",
                       ink: "paths": [[[x, y], …], …], "width";   text: "text", "size" (and rects);
                       "target"?: {"kind": "html", "quote": {"exact", "prefix", "suffix"},
                                   "position": {"start", "end"}} | {"kind": "epub", "cfi", "quote"}
                                  (non-PDF attachments; PDF annotations keep page/rects),
                       "note"?: note id (gathered into that note)}]}
    folders.json      {"format": 2, "folders": [{"id": "f…", "name", "parent", "order"}]}
    labels.json       {"format": 2, "labels": [{"id": "l…", "name", "colour"}]}
    dismissed.json    {"format": 2, "dismissed": [{"id": "d…", "doi", "openalex", "title", …}]}: papers the
                      person said Do Not Add to (never suggested again); absent means none
    searches.json     {"format": 2, "searches": [{"id": "q…", "name", "query", "parent": folder id | null,
                       "order", "by", "created"}]}   (query: the search language; the builder edits it)
    feeds.json        {"format": 2, "feeds": [{"id": "w…", "name", "kind": "rss" | "pubmed" | "citing" |
                       "openalex", "source": "<url or query>", "folder": id | null, "labels": [],
                       "paused": false, "by", "created"}]}   (items, read state, last check: device-local)
    exports.json      {"format": 2, "exports": [{"id": "x…", "scope": {"library": true} | {"folder": id} |
                       {"label": id} | {"search": id}, "format": "bibtex" | "biblatex" | "csljson",
                       "keys": "key" | "aliases", "link": {"kind": "gist", "id"} | null}]}
                       (local file paths: device-local)
    mirrors.json      (personal libraries) {"format": 2, "mirrors": [{"id": "m…", "folder": id,
                       "library": "<shared library id>", "pairs": {"<own ref id>": "<shared ref id>"},
                       "carry": {"notes": false, "annotations": false}}]}
    inbox/<id>.json   STAYS format 1 (browser extensions and the web app write it, so every version
                      reads it): {"format": 1, "id": "r…", "captured", "identifiers", "attachment", …,
                      and optional "note", "labels" (ids or names), "files": [{"sha256", "size", "name",
                      "mime", "role", "path"?}]}
    files/<sha[:2]>/<sha256>.<ext>    an attached file (in the repository: Git LFS's small pointer)
    .gitattributes                    files/** filter=lfs diff=lfs merge=lfs -text
    README.md                         two lines saying what this is and not to edit by hand

Ids: 12 characters, lower-case letters and digits, the first saying what it is: r reference,
f folder, l label, n note, a attachment, h annotation, q saved search, w feed, x export,
m mirror (d a dismissed paper, made from its DOI).

Version rules: "format" is the format a library was written in, "read_requires" the lowest format
a reader must know to read it. A reader that knows format N opens a library normally if format <= N;
read-only (no sync) if format > N but read_requires <= N; otherwise it refuses (access()). Every file
written under format 2 carries "format": 2 (inbox/ excepted). upgrade.py brings a format-1 library
to format 2 (deterministic: the same bytes on every device).

Device-local, never in the library: recently read, citation counts, feed items, export file
paths, credentials for other places.
"""
from __future__ import annotations

import copy
import datetime as _dt
import hashlib
import json
import os
import re
import secrets
import uuid

from .. import kept
from ..i18n import N_, _

FORMAT = 2              # the format this code writes (and the newest it reads)
READ_REQUIRES = 2       # what a reader must know to read a library this code writes
INBOX_FORMAT = 1        # inbox/ stays format 1: extensions and older apps write and read it
FORMATS = (1, 2)        # the formats this code reads (and writes: a format-1 library is written as format 1
                        # until it is upgraded; upgrade.py)
NEWER = N_("This library was updated by a newer version of archive. Update archive to open it.")   # (shown through _())
READ_ONLY = N_("This library was updated by a newer version of archive. Update archive to change it.")
ID_CHARS = "abcdefghijklmnopqrstuvwxyz0123456789"
ID_LEN = 12
# What each kind of id starts with: references, folders, labels, notes, attachments, annotations, saved
# searches, feeds, exports, mirrors
PREFIX = {"ref": "r", "folder": "f", "label": "l", "note": "n", "attachment": "a", "annotation": "h",
          "search": "q", "feed": "w", "export": "x", "mirror": "m"}
DISMISSED_PREFIX = "d"   # (a dismissed paper's id is made from its DOI or another stable id, not drawn at random)
ID_RE = re.compile(r"^[a-z][a-z0-9]{11}$")
SHA_RE = re.compile(r"^[0-9a-f]{64}$")
TIME_RE = re.compile(r"^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ$")

KINDS = ("personal", "shared")
ROLES = ("main", "supplement", "other", "snapshot")
SHARE = ("auto", "yes", "no")
VIA = ("extension", "identifier", "pdf", "manual", "import:zotero", "import:paperpile", "shared", "document", "web", "phone")
VIA_PREFIXES = ("import:", "feed:")   # (origin.via stays open-ended: these and anything a newer version adds)
ANNOTATION_TYPES = ("highlight", "underline", "note", "area", "ink", "text")
TARGET_KINDS = ("html", "epub")
FILES_KINDS = ("lfs", "branch", "store")
STORE_TYPES = ("folder", "webdav", "s3")
NOTE_VIA = ("user", "annotations", "web")
NOTE_VIA_PREFIXES = ("agent:", "import:")
FEED_KINDS = ("rss", "pubmed", "citing", "openalex")
EXPORT_FORMATS = ("bibtex", "biblatex", "csljson")
EXPORT_KEYS = ("key", "aliases")
# The library's lists of things with ids, one file each (format 2): {name: (file, id kind)}
COLLECTIONS = {"searches": ("searches.json", "search"), "feeds": ("feeds.json", "feed"),
               "exports": ("exports.json", "export"), "mirrors": ("mirrors.json", "mirror")}
# The labels' colours (a label may hold any CSS colour; these are the ones offered)
COLOURS = ("red", "orange", "yellow", "green", "teal", "blue", "purple", "pink", "grey")

GITATTRIBUTES = "files/** filter=lfs diff=lfs merge=lfs -text\n"
README = ("This folder is an archive library: references, notes and attached files kept by the archive app.\n"
          "Please don't edit these files by hand; open the library in archive instead.\n")
LFS_POINTER = "version https://git-lfs.github.com/spec/v1\noid sha256:{sha}\nsize {size}\n"


# Writing and reading ---------------------------------------------------------------------------

def dumps(obj) -> str:
    """The one way a library file is written: sorted keys, two-space indent, a final newline,
    characters as they are (UTF-8)."""
    return json.dumps(obj, sort_keys=True, indent=2, ensure_ascii=False) + "\n"


def write_json(path: str, obj) -> None:
    """Write a library file in place, never half written (a temporary file beside it, then moved)."""
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    tmp = f"{path}.{uuid.uuid4().hex[:8]}.tmp"
    try:
        with open(tmp, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(dumps(obj))
        kept.replace(tmp, path)   # (on Windows, tried again while someone has the file open)
    finally:
        if os.path.exists(tmp):
            kept.remove(tmp)


def read_json(path: str, default=None):
    """A library file's content; `default` when it isn't there (or isn't JSON). On Windows a file
    being moved into place by another program just then is waited for (kept.read_bytes)."""
    try:
        return json.loads(kept.read_bytes(path).decode("utf-8"))
    except (OSError, ValueError):
        return copy.deepcopy(default)


def now() -> str:
    """The time now, as the format writes times: UTC, ISO 8601, to the second (2026-12-02T18:04:11Z)."""
    return _dt.datetime.now(_dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def new_id(kind: str = "ref") -> str:
    """A new id: 12 characters, lowercase letters and digits, random, starting with the kind's
    letter (r, f, l, n, a, h, q, w, x, m)."""
    return PREFIX[kind] + "".join(secrets.choice(ID_CHARS) for _i in range(ID_LEN - 1))


def hashed_id(prefix: str, text: str) -> str:
    """An id made from text (the same on every device): the prefix and 11 characters of its SHA-256."""
    digest = int(hashlib.sha256(text.encode("utf-8")).hexdigest(), 16)
    tail = ""
    for _i in range(ID_LEN - 1):
        digest, r = divmod(digest, len(ID_CHARS))
        tail += ID_CHARS[r]
    return prefix + tail


# Versions --------------------------------------------------------------------------------------

def _int(v, default: int) -> int:
    return v if isinstance(v, int) and not isinstance(v, bool) else default


def format_of(meta: dict | None) -> int:
    """The format a library was written in (1 when archive.json doesn't say: the first libraries)."""
    return _int((meta or {}).get("format"), 1)


def access(meta: dict | None, knows: int = FORMAT) -> str:
    """What a reader that knows format `knows` may do with a library: "write" (format <= knows),
    "read-only" (newer, but its read_requires <= knows: open it, never change or sync it) or
    "refused" (NEWER: update the app to open it)."""
    f = format_of(meta)
    if f <= knows:
        return "write"
    return "read-only" if _int((meta or {}).get("read_requires"), f) <= knows else "refused"


def files_kind(meta: dict | None) -> str:
    """Where a library's attached files are kept: "lfs" (the default), "branch" or "store"
    (format 1 wrote the kind as a string, format 2 as {"kind": …})."""
    got = (meta or {}).get("files")
    if isinstance(got, dict):
        got = got.get("kind")
    return got if isinstance(got, str) and got else "lfs"


def files_value(kind: str | dict | None, fmt_version: int = FORMAT):
    """archive.json's "files" as a format writes it: a string in format 1, {"kind": …} in format 2."""
    if isinstance(kind, dict):
        return kind if fmt_version >= 2 else kind.get("kind") or "lfs"
    return {"kind": kind} if fmt_version >= 2 else kind


# Where things are ------------------------------------------------------------------------------

def ref_path(ref_id: str) -> str:
    """A reference's file, relative to the library (with "/")."""
    return f"refs/{ref_id[:2]}/{ref_id}.json"


def annotations_path(ref_id: str) -> str:
    return f"annotations/{ref_id[:2]}/{ref_id}.json"


def inbox_path(ref_id: str) -> str:
    return f"inbox/{ref_id}.json"


def file_path(sha256: str, ext: str) -> str:
    """An attached file's place in the library: files/<sha[:2]>/<sha256>.<ext> (ext without its dot)."""
    ext = (ext or "bin").lstrip(".").lower()
    return f"files/{sha256[:2]}/{sha256}.{ext}"


def note_path(note_id: str) -> str:
    """A note's file (format 2), relative to the library."""
    return f"notes/{note_id[:2]}/{note_id}.json"


def collection_path(name: str) -> str:
    """searches.json, feeds.json, exports.json, mirrors.json."""
    return COLLECTIONS[name][0]


def ref_id_of(path: str) -> str | None:
    """The reference a library path belongs to (refs/ or annotations/), else None."""
    m = re.match(r"^(?:refs|annotations)/[a-z0-9]{2}/([a-z][a-z0-9]{11})\.json$", path.replace(os.sep, "/"))
    return m.group(1) if m else None


def note_id_of(path: str) -> str | None:
    """The note a library path is (notes/), else None."""
    m = re.match(r"^notes/[a-z0-9]{2}/(n[a-z0-9]{11})\.json$", path.replace(os.sep, "/"))
    return m.group(1) if m else None


def lfs_pointer(sha256: str, size: int) -> str:
    """Git LFS's pointer for a file: what the repository holds in its place."""
    return LFS_POINTER.format(sha=sha256, size=int(size))


# New files -------------------------------------------------------------------------------------

def new_library(name: str, kind: str = "personal", files: str | dict | None = None, library_id: str | None = None,
                version: int = FORMAT) -> dict:
    """A new library's archive.json (version: the format to write it in; 1 only for tests and the
    upgrade's fixtures)."""
    meta = {"format": version, "id": library_id or str(uuid.uuid4()), "name": name, "kind": kind, "created": now()}
    if version >= 2:
        meta["read_requires"] = READ_REQUIRES
    if files:
        meta["files"] = files_value(files, version)
    return meta


def empty_folders(version: int = FORMAT) -> dict:
    return {"format": version, "folders": []}


def empty_labels(version: int = FORMAT) -> dict:
    return {"format": version, "labels": []}


def empty_annotations(version: int = FORMAT) -> dict:
    return {"format": version, "annotations": []}


def empty_dismissed(version: int = FORMAT) -> dict:
    return {"format": version, "dismissed": []}


def empty_collection(name: str) -> dict:
    """An empty searches.json, feeds.json, exports.json or mirrors.json."""
    COLLECTIONS[name]   # (a KeyError for a name that isn't one)
    return {"format": FORMAT, name: []}


# Papers not to suggest (dismissed.json) ---------------------------------------------------------------
#
# A paper the person said Do Not Add to, wherever archive suggests papers they don't have. Each entry
# names the paper by the ids that don't change: its DOI (lower case, without doi.org), its OpenAlex
# work id ("W123…"), for a paper suggested from a shared library that reference
# ("<library id>/<reference id>"), and for a paper only Semantic Scholar knows its Semantic Scholar
# paper id ("s2", added 2026-12-06: present only when known, so older entries are unchanged); with
# the title, authors, year and journal to show in Settings, and when and by whom. Its id is made from
# the first of those ids in that order ("d" and 11 characters of a hash), so the same paper put away
# on two devices is one entry when they sync. (An older copy reading an entry it has no id for, one
# with only "s2", keeps it as it is and matches nothing with it.)
#
#   {"id": "d…", "doi": "10.…" | "", "openalex": "W…" | "", "ref": "<library>/<id>" | "",
#    "s2"?: "<Semantic Scholar paper id>",
#    "title": "…", "authors": "…", "year": 2019 | null, "journal": "…", "dismissed": "<ISO>", "by": "…",
#    and "url" where it had a web address of its own}

DISMISSED_IDS = ("doi", "openalex", "ref", "s2")   # (the order an entry's id is made in: s2 last)


def norm_doi(doi) -> str:
    """A DOI as compared: lower case in its ASCII letters only (ids.ascii_lower: the Kelvin sign is
    no "k"), without doi.org or "doi:" and trailing punctuation."""
    from .ids import ascii_lower
    d = str(doi or "").strip()
    d = re.sub(r"^(?:https?://(?:dx\.)?doi\.org/|doi:\s*)", "", d, flags=re.I | re.A)
    return ascii_lower(d.rstrip(".,;)").strip())


def norm_openalex(w) -> str:
    """"https://openalex.org/W123", "w123" or "W123" as "W123" ("" for anything else)."""
    w = str(w or "").strip().rsplit("/", 1)[-1].upper()
    return w if re.fullmatch(r"W\d+", w) else ""


def norm_s2(sid) -> str:
    """A Semantic Scholar paper id: "s2:abc…", a semanticscholar.org/paper/… address or the id itself,
    as the id in lower case ("" for anything else)."""
    sid = str(sid or "").strip()
    if sid.lower().startswith("s2:"):
        sid = sid[3:]
    sid = sid.split("?", 1)[0].rstrip("/").rsplit("/", 1)[-1].lower()
    return sid if re.fullmatch(r"[0-9a-z]{1,64}", sid) else ""


def _s2_of(entry: dict) -> str:
    """A paper's Semantic Scholar id: its "s2", or a work id "s2:…" (the map names works only Semantic
    Scholar knows so)."""
    got = norm_s2(entry.get("s2"))
    if got:
        return got
    for field in ("w", "openalex"):
        v = str(entry.get(field) or "").strip()
        if v.lower().startswith("s2:"):
            return norm_s2(v)
    return ""


def dismissed_keys(entry: dict) -> set[str]:
    """The stable ids a paper (a dismissed entry, or a suggestion with "doi" / "openalex" or "w" /
    "ref" or "library" + "ref", "s2" or a work id "s2:…") is known by: {"doi:…", "openalex:W…",
    "ref:<library>/<id>", "s2:…"}."""
    entry = entry or {}
    out = set()
    doi = norm_doi(entry.get("doi"))
    if doi:
        out.add(f"doi:{doi}")
    w = norm_openalex(entry.get("openalex") or entry.get("w"))
    if w:
        out.add(f"openalex:{w}")
    ref = str(entry.get("ref") or "").strip()
    if ref and "/" not in ref and entry.get("library"):
        ref = f"{entry['library']}/{ref}"
    if "/" in ref:
        out.add(f"ref:{ref}")
    s2 = _s2_of(entry)
    if s2:
        out.add(f"s2:{s2}")
    return out


def dismissed_id(entry: dict) -> str:
    """An entry's id, the same for the same paper on every device: from its DOI, else its OpenAlex
    id, else its shared-library reference, else its Semantic Scholar id."""
    keys = dismissed_keys(entry)
    first = next((k for kind in DISMISSED_IDS for k in sorted(keys) if k.startswith(kind + ":")), "")
    if not first:
        raise ValueError(_("A paper to put away needs a DOI, an OpenAlex id, a shared library's reference or a Semantic Scholar id"))
    digest = int(hashlib.sha256(first.encode("utf-8")).hexdigest(), 16)
    tail = ""
    for _i in range(ID_LEN - 1):
        digest, r = divmod(digest, len(ID_CHARS))
        tail += ID_CHARS[r]
    return DISMISSED_PREFIX + tail


def new_dismissed(item: dict, by: str = "") -> dict:
    """A dismissed.json entry for a suggested paper (its "doi", "openalex" or "w", "ref"/"library",
    "s2" (or a work id "s2:…"), "title", "authors", "year", "journal")."""
    item = item or {}
    ref = str(item.get("ref") or "")
    if ref and "/" not in ref and item.get("library"):
        ref = f"{item['library']}/{ref}"
    year = item.get("year")
    try:
        year = int(year) if year not in (None, "") else None
    except (TypeError, ValueError):
        year = None
    entry = {"doi": norm_doi(item.get("doi")), "openalex": norm_openalex(item.get("openalex") or item.get("w")),
             "ref": ref if "/" in ref else "", "title": str(item.get("title") or ""), "authors": str(item.get("authors") or ""),
             "year": year, "journal": str(item.get("journal") or ""), "dismissed": now(), "by": by or ""}
    s2 = _s2_of(item)
    if s2:
        entry["s2"] = s2   # (only when known: entries without one keep the shape they always had)
    url = str(item.get("url") or "").strip()
    if url.lower().startswith(("https://", "http://")):
        entry["url"] = url   # (where Open in Browser went for it: an open-access copy or its web page when there's no DOI)
    entry["id"] = dismissed_id(entry)
    return entry


def ref_defaults() -> dict:
    """Every field a reference has, empty (the format's order of things; dumps sorts them)."""
    return {"format": FORMAT, "id": "", "key": "", "aliases": [], "csl": {}, "folders": [], "labels": [], "notes": [],
            "attachments": [], "related": {"preprint_of": None, "published_as": None},
            "flags": {"starred": False, "read": False}, "health": {"retracted": None, "checked": None},
            "origin": {"via": "manual"}, "added": "", "added_by": "", "modified": "", "deleted": None}


def new_ref(csl: dict, ref_id: str | None = None, by: str = "", **fields) -> dict:
    """A new reference around a CSL item (its "id" field, if any, isn't kept in csl: a reference's
    citation key is its own `key`)."""
    ref = ref_defaults()
    t = now()
    ref.update({"id": ref_id or new_id("ref"), "csl": clean_csl(csl), "added": t, "modified": t, "added_by": by or ""})
    for k, v in fields.items():
        if k in ("flags", "related", "health") and isinstance(v, dict):
            ref[k] = {**ref[k], **v}
        else:
            ref[k] = copy.deepcopy(v)
    return ref


def normalise_ref(ref: dict) -> dict:
    """A reference read from a file, with any field it lacks filled in (unknown fields kept)."""
    out = ref_defaults()
    for k, v in (ref or {}).items():
        if k in ("flags", "related", "health") and isinstance(v, dict):
            out[k] = {**out[k], **v}
        else:
            out[k] = v
    return out


def clean_csl(csl: dict) -> dict:
    """A CSL item as a reference keeps it: no "id" (the key is the reference's own), empty values
    left out, unknown CSL fields kept as found."""
    out = {}
    for k, v in (csl or {}).items():
        if k == "id" or v in (None, "", [], {}):
            continue
        out[k] = copy.deepcopy(v)
    return out


def new_note(text: str, by: str = "") -> dict:
    """A note as format 1 kept it inside a reference ({"id", "text", "by", "created", "modified"}):
    what a format-1 library is still written with, and the shape store.get()'s "notes" view gives."""
    t = now()
    return {"id": new_id("note"), "text": text, "by": by or "", "created": t, "modified": t}


def note_defaults() -> dict:
    """Every field a note (notes/<id[:2]>/<id>.json, format 2) has, empty."""
    return {"format": FORMAT, "id": "", "title": "", "body": "", "refs": [], "folders": [], "labels": [], "files": [],
            "origin": {"via": "user"}, "by": "", "created": "", "modified": "", "deleted": None}


def make_note(body: str = "", refs=(), by: str = "", title: str = "", via: str = "user", note_id: str | None = None,
              **fields) -> dict:
    """A new note (format 2): its body in Markdown, the references it is on (none: a standalone note)."""
    note = note_defaults()
    t = now()
    note.update({"id": note_id or new_id("note"), "title": str(title or ""), "body": str(body or ""),
                 "refs": list(dict.fromkeys(refs or [])), "origin": {"via": via or "user"}, "by": by or "",
                 "created": t, "modified": t})
    for k, v in fields.items():
        note[k] = copy.deepcopy(v)
    return note


def normalise_note(note: dict) -> dict:
    """A note read from a file, with any field it lacks filled in (unknown fields kept)."""
    out = note_defaults()
    for k, v in (note or {}).items():
        out[k] = v
    return out


def note_from_legacy(old: dict, ref_id: str) -> dict:
    """A format-1 note (inside a reference) as a format-2 note file on that reference: its id, text
    (as the body), by, created and modified kept, and any other field it had."""
    note = note_defaults()
    for k, v in (old or {}).items():
        if k != "text":
            note[k] = copy.deepcopy(v)
    note["format"] = FORMAT
    note["body"] = str((old or {}).get("text") or "")
    note["refs"] = [ref_id]
    for k in ("by", "created", "modified"):
        note[k] = str(note.get(k) or "")
    note["deleted"] = None
    return note


def note_view(note: dict) -> dict:
    """A note as store.get()'s "notes" list shows it (format 1's shape, which the window reads, plus
    the format-2 fields): "text" is the body."""
    out = {k: copy.deepcopy(v) for k, v in note.items() if k not in ("format",)}
    out["text"] = note.get("body") or ""
    return out


def new_attachment(name: str, sha256: str, size: int, mime: str = "application/pdf", role: str = "main",
                   source: str = "user", licence: str = "unknown", open_access: bool = False, share: str = "auto") -> dict:
    return {"id": new_id("attachment"), "name": name, "sha256": sha256, "size": int(size), "mime": mime, "role": role,
            "source": source, "licence": licence, "open_access": bool(open_access), "share": share, "added": now()}


# Checks ----------------------------------------------------------------------------------------
#
# Each says what is wrong with a file, in words (an empty list: nothing). They accept format 1 and
# format 2 files (a library is written in its own format until it is upgraded), and say so of a newer one.

def _is_time(v) -> bool:
    return isinstance(v, str) and bool(TIME_RE.match(v))


def _is_id(v, prefix: str) -> bool:
    return isinstance(v, str) and bool(ID_RE.match(v)) and v.startswith(prefix)


def _is_num(v) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def _format_errs(data: dict, what: str, allowed=FORMATS) -> list[str]:
    f = data.get("format")
    return [] if f in allowed else [f"{what}: format {f!r}" + (" (newer than this version knows)" if _int(f, 0) > FORMAT else "")]


def _ids_list(v, prefix: str) -> bool:
    return isinstance(v, list) and all(_is_id(x, prefix) for x in v)


def valid_via(via) -> bool:
    """A reference's origin.via: one of VIA, or import:… / feed:… (open-ended: a newer version may add more)."""
    return isinstance(via, str) and bool(via) and (via in VIA or via.startswith(VIA_PREFIXES) or bool(re.match(r"^[a-z][a-z0-9:_.-]*$", via)))


def validate_library(meta: dict) -> list[str]:
    errs = []
    if not isinstance(meta, dict):
        return ["archive.json isn't an object"]
    f = meta.get("format")
    if f not in FORMATS:
        errs.append(f"archive.json: format {f!r}" + (" (newer than this version knows)" if _int(f, 0) > FORMAT else f", not {FORMAT}"))
    try:
        uuid.UUID(str(meta.get("id")))
    except ValueError:
        errs.append("archive.json: id isn't a uuid")
    if not isinstance(meta.get("name"), str) or not meta.get("name"):
        errs.append("archive.json: no name")
    if meta.get("kind") not in KINDS:
        errs.append(f"archive.json: kind {meta.get('kind')!r}")
    if not _is_time(meta.get("created")):
        errs.append("archive.json: created isn't a time")
    files = meta.get("files")
    if f == 1 or "files" not in meta:
        if "files" in meta and files not in ("lfs", "branch"):
            errs.append(f"archive.json: files {files!r}")
    elif not (isinstance(files, dict) and files.get("kind") in FILES_KINDS):
        errs.append(f"archive.json: files {files!r}")
    elif "store" in files:
        st = files["store"]
        if not (isinstance(st, dict) and st.get("type") in STORE_TYPES and isinstance(st.get("label", ""), str)):
            errs.append("archive.json: files.store")
    if f == 2:
        rr = meta.get("read_requires")
        if not (_int(rr, 0) >= 1 and rr <= f):
            errs.append(f"archive.json: read_requires {rr!r}")
        if "keys" in meta and not (isinstance(meta["keys"], dict) and isinstance(meta["keys"].get("pattern", ""), str)):
            errs.append("archive.json: keys")
        up = meta.get("upgraded", [])
        if not (isinstance(up, list) and all(isinstance(u, dict) and _int(u.get("from"), 0) >= 1 and _int(u.get("to"), 0) > u["from"]
                                              and _is_time(u.get("at")) and isinstance(u.get("by"), str) for u in up)):
            errs.append("archive.json: upgraded")
    return errs


def _attachment_errs(a) -> list[str]:
    if not (isinstance(a, dict) and str(a.get("id", "")).startswith("a") and SHA_RE.match(str(a.get("sha256", "")))):
        return ["an attachment"]
    errs = []
    if a.get("role", "main") not in ROLES or a.get("share", "auto") not in SHARE:
        errs.append("an attachment's role or share")
    if "derived" in a:
        d = a["derived"]
        if not isinstance(d, dict):
            errs.append("an attachment's derived")
        elif "ocr" in d:
            o = d["ocr"]
            if not (isinstance(o, dict) and SHA_RE.match(str(o.get("sha256", ""))) and _is_num(o.get("size"))
                    and isinstance(o.get("engine", ""), str) and isinstance(o.get("languages", []), list)
                    and (o.get("made") is None or _is_time(o.get("made")))):
                errs.append("an attachment's OCR copy")
    return errs


def validate_ref(ref: dict) -> list[str]:
    """What is wrong with a reference file, in words (empty: nothing)."""
    if not isinstance(ref, dict):
        return ["not an object"]
    errs = [e.replace("reference: ", "") for e in _format_errs(ref, "reference")]
    rid = ref.get("id")
    if not (isinstance(rid, str) and ID_RE.match(rid) and rid.startswith("r")):
        errs.append(f"id {rid!r}")
    if not isinstance(ref.get("key"), str) or not ref.get("key"):
        errs.append("no key")
    if not isinstance(ref.get("aliases"), list) or not all(isinstance(a, str) for a in ref.get("aliases", [])):
        errs.append("aliases")
    if not isinstance(ref.get("csl"), dict):
        errs.append("csl isn't an object")
    for name, prefix in (("folders", "f"), ("labels", "l")):
        v = ref.get(name)
        if not isinstance(v, list) or not all(isinstance(x, str) and x.startswith(prefix) for x in v):
            errs.append(name)
    # (notes: inside the reference in format 1; in format 2 a list here is store.get()'s view of the
    # note files, or what an older copy wrote, folded into notes/ at the next checkpoint)
    for n in ref.get("notes") or []:
        if not (isinstance(n, dict) and str(n.get("id", "")).startswith("n") and isinstance(n.get("text", n.get("body")), str)):
            errs.append("a note")
    for a in ref.get("attachments") or []:
        errs += _attachment_errs(a)
    related = ref.get("related")
    if related is not None:
        if not isinstance(related, dict):
            errs.append("related")
        else:
            for k in ("preprint_of", "published_as"):
                if related.get(k) is not None and not _is_id(related.get(k), "r"):
                    errs.append(f"related.{k}")
            if "see_also" in related and not _ids_list(related["see_also"], "r"):
                errs.append("related.see_also")
    via = (ref.get("origin") or {}).get("via") if isinstance(ref.get("origin"), dict) else None
    if via is not None and not valid_via(via):
        errs.append("origin.via")
    if not isinstance(ref.get("flags"), dict):
        errs.append("flags")
    for k in ("added", "modified"):
        if not _is_time(ref.get(k)):
            errs.append(f"{k} isn't a time")
    if ref.get("deleted") is not None and not _is_time(ref.get("deleted")):
        errs.append("deleted isn't a time or null")
    return errs


def valid_note_via(via) -> bool:
    return isinstance(via, str) and (via in NOTE_VIA or (via.startswith(NOTE_VIA_PREFIXES) and len(via) > 6))


def validate_note(note: dict) -> list[str]:
    """A note file (notes/<id[:2]>/<id>.json, format 2)."""
    if not isinstance(note, dict):
        return ["not an object"]
    errs = _format_errs(note, "note", (2,))
    if not _is_id(note.get("id"), "n"):
        errs.append(f"id {note.get('id')!r}")
    for k in ("title", "body", "by"):
        if not isinstance(note.get(k), str):
            errs.append(k)
    for name, prefix in (("refs", "r"), ("folders", "f"), ("labels", "l")):
        if not _ids_list(note.get(name), prefix):
            errs.append(name)
    files = note.get("files")
    if not (isinstance(files, list) and all(isinstance(x, dict) and SHA_RE.match(str(x.get("sha256", ""))) and _is_num(x.get("size", 0))
                                            for x in files)):
        errs.append("files")
    origin = note.get("origin")
    if not (isinstance(origin, dict) and valid_note_via(origin.get("via"))):
        errs.append("origin")
    for k in ("created", "modified"):
        if not _is_time(note.get(k)):
            errs.append(f"{k} isn't a time")
    if note.get("deleted") is not None and not _is_time(note.get("deleted")):
        errs.append("deleted isn't a time or null")
    if "conflicts" in note and not isinstance(note["conflicts"], list):
        errs.append("conflicts")
    return errs


def _doc_errs(data, name: str, what: str, allowed=FORMATS) -> list[str]:
    if not isinstance(data, dict) or not isinstance(data.get(name), list):
        return [f"{what} isn't {{format, {name}}}"]
    return _format_errs(data, what, allowed)


def validate_folders(data: dict) -> list[str]:
    errs = _doc_errs(data, "folders", "folders.json")
    if not isinstance(data, dict) or not isinstance(data.get("folders"), list):
        return errs
    ids = set()
    for f in data["folders"]:
        if not (isinstance(f, dict) and ID_RE.match(str(f.get("id", ""))) and f["id"].startswith("f") and isinstance(f.get("name"), str)):
            errs.append(f"a folder: {f!r}")
            continue
        ids.add(f["id"])
    for f in data["folders"]:
        if isinstance(f, dict) and f.get("parent") is not None and f.get("parent") not in ids:
            errs.append(f"folder {f.get('id')}: parent {f.get('parent')} isn't a folder")
    return errs


def validate_labels(data: dict) -> list[str]:
    errs = _doc_errs(data, "labels", "labels.json")
    if not isinstance(data, dict) or not isinstance(data.get("labels"), list):
        return errs
    return errs + [f"a label: {lb!r}" for lb in data["labels"]
                   if not (isinstance(lb, dict) and ID_RE.match(str(lb.get("id", ""))) and lb["id"].startswith("l") and isinstance(lb.get("name"), str))]


def _point_list(path) -> bool:
    return isinstance(path, list) and all(isinstance(p, (list, tuple)) and len(p) == 2 and all(_is_num(c) for c in p) for p in path)


def _target_errs(target) -> list[str]:
    if not isinstance(target, dict) or target.get("kind") not in TARGET_KINDS:
        return ["target"]
    quote = target.get("quote")
    if not (isinstance(quote, dict) and isinstance(quote.get("exact"), str)
            and all(isinstance(quote.get(k, ""), str) for k in ("prefix", "suffix"))):
        return ["target.quote"]
    if target["kind"] == "html":
        pos = target.get("position")
        if pos is not None and not (isinstance(pos, dict) and _int(pos.get("start"), -1) >= 0 and _int(pos.get("end"), -1) >= pos["start"]):
            return ["target.position"]
    elif not (isinstance(target.get("cfi"), str) and target["cfi"]):
        return ["target.cfi"]
    return []


def annotation_errors(a) -> list[str]:
    """What is wrong with one annotation (in an annotations file's list)."""
    if not (isinstance(a, dict) and str(a.get("id", "")).startswith("h") and a.get("type") in ANNOTATION_TYPES):
        return ["id or type"]
    errs = []
    if "target" in a:
        errs += _target_errs(a["target"])
    elif not isinstance(a.get("page"), int):
        errs.append("page")
    if not isinstance(a.get("rects", []), list):
        errs.append("rects")
    if a["type"] == "ink":
        if not (isinstance(a.get("paths"), list) and a["paths"] and all(_point_list(p) and p for p in a["paths"])):
            errs.append("paths")
        if not (_is_num(a.get("width")) and a["width"] > 0):
            errs.append("width")
    elif a["type"] == "text":
        if not isinstance(a.get("text"), str):
            errs.append("text")
        if not (_is_num(a.get("size")) and a["size"] > 0):
            errs.append("size")
        if not a.get("rects"):
            errs.append("rects")
    if "note" in a and a["note"] is not None and not _is_id(a["note"], "n"):
        errs.append("note")
    return errs


def validate_annotations(data: dict) -> list[str]:
    errs = _doc_errs(data, "annotations", "annotations")
    if not isinstance(data, dict) or not isinstance(data.get("annotations"), list):
        return errs
    for a in data["annotations"]:
        got = annotation_errors(a)
        if got:
            errs.append(f"an annotation ({', '.join(got)}): {a!r}"[:200])
    return errs


def validate_dismissed(data: dict) -> list[str]:
    errs = _doc_errs(data, "dismissed", "dismissed.json")
    if not isinstance(data, dict) or not isinstance(data.get("dismissed"), list):
        return errs
    return errs + [f"a dismissed paper: {d!r}"[:200] for d in data["dismissed"]
                   if not (isinstance(d, dict) and ID_RE.match(str(d.get("id", ""))) and d["id"].startswith("d") and dismissed_keys(d))]


def _search_errs(q) -> list[str]:
    if not (isinstance(q, dict) and _is_id(q.get("id"), "q") and isinstance(q.get("name"), str) and q.get("name")
            and isinstance(q.get("query"), str)):
        return ["id, name or query"]
    errs = []
    if q.get("parent") is not None and not _is_id(q.get("parent"), "f"):
        errs.append("parent")
    if "order" in q and not _is_num(q["order"]):
        errs.append("order")
    if "created" in q and not _is_time(q["created"]):
        errs.append("created")
    return errs


def _feed_errs(w) -> list[str]:
    if not (isinstance(w, dict) and _is_id(w.get("id"), "w") and isinstance(w.get("name"), str) and w.get("kind") in FEED_KINDS
            and isinstance(w.get("source"), str) and w.get("source")):
        return ["id, name, kind or source"]
    errs = []
    if w.get("folder") is not None and not _is_id(w.get("folder"), "f"):
        errs.append("folder")
    if not _ids_list(w.get("labels", []), "l"):
        errs.append("labels")
    if not isinstance(w.get("paused", False), bool):
        errs.append("paused")
    if "created" in w and not _is_time(w["created"]):
        errs.append("created")
    return errs


def _export_errs(x) -> list[str]:
    if not (isinstance(x, dict) and _is_id(x.get("id"), "x")):
        return ["id"]
    errs = []
    scope = x.get("scope")
    ok_scope = isinstance(scope, dict) and len(scope) == 1 and (
        scope.get("library") is True or _is_id(scope.get("folder"), "f") or _is_id(scope.get("label"), "l") or _is_id(scope.get("search"), "q"))
    if not ok_scope:
        errs.append("scope")
    if x.get("format") not in EXPORT_FORMATS:
        errs.append("format")
    if x.get("keys", "key") not in EXPORT_KEYS:
        errs.append("keys")
    link = x.get("link")
    if link is not None and not (isinstance(link, dict) and link.get("kind") == "gist" and isinstance(link.get("id"), str) and link["id"]):
        errs.append("link")
    return errs


def _mirror_errs(m) -> list[str]:
    if not (isinstance(m, dict) and _is_id(m.get("id"), "m") and _is_id(m.get("folder"), "f")):
        return ["id or folder"]
    errs = []
    try:
        uuid.UUID(str(m.get("library")))
    except ValueError:
        errs.append("library")
    pairs = m.get("pairs", {})
    if not (isinstance(pairs, dict) and all(_is_id(k, "r") and _is_id(v, "r") for k, v in pairs.items())):
        errs.append("pairs")
    carry = m.get("carry", {})
    if not (isinstance(carry, dict) and all(isinstance(carry.get(k, False), bool) for k in ("notes", "annotations"))):
        errs.append("carry")
    return errs


_ITEM_ERRS = {"searches": _search_errs, "feeds": _feed_errs, "exports": _export_errs, "mirrors": _mirror_errs}


def validate_collection(name: str, data: dict) -> list[str]:
    """searches.json, feeds.json, exports.json or mirrors.json (format 2 only)."""
    what = COLLECTIONS[name][0]
    errs = _doc_errs(data, name, what, (2,))
    if not isinstance(data, dict) or not isinstance(data.get(name), list):
        return errs
    seen = set()
    for item in data[name]:
        got = _ITEM_ERRS[name](item)
        if not got and item["id"] in seen:
            got = ["the same id twice"]
        if got:
            errs.append(f"{what}: an entry ({', '.join(got)}): {item!r}"[:200])
        elif isinstance(item, dict):
            seen.add(item["id"])
    return errs


def validate_searches(data: dict) -> list[str]:
    return validate_collection("searches", data)


def validate_feeds(data: dict) -> list[str]:
    return validate_collection("feeds", data)


def validate_exports(data: dict) -> list[str]:
    return validate_collection("exports", data)


def validate_mirrors(data: dict) -> list[str]:
    return validate_collection("mirrors", data)


def validate_inbox(data: dict) -> list[str]:
    """An inbox paper (inbox/<id>.json: format 1 always; format 2 apps read its optional "note",
    "labels" (ids or names) and "files")."""
    if not isinstance(data, dict) or _int(data.get("format"), 0) not in FORMATS:
        return ["isn't {format: 1, ...}"]
    errs = []
    if not (ID_RE.match(str(data.get("id", ""))) and data["id"].startswith("r")):
        errs.append("id")
    if not _is_time(data.get("captured")):
        errs.append("captured")
    if not isinstance(data.get("identifiers", {}), dict):
        errs.append("identifiers")
    att = data.get("attachment")
    if att is not None and not (isinstance(att, dict) and SHA_RE.match(str(att.get("sha256", "")))):
        errs.append("attachment")
    if "note" in data and not isinstance(data["note"], str):
        errs.append("note")
    if "labels" in data and not (isinstance(data["labels"], list) and all(isinstance(x, str) for x in data["labels"])):
        errs.append("labels")
    files = data.get("files")
    if files is not None and not (isinstance(files, list) and all(
            isinstance(x, dict) and SHA_RE.match(str(x.get("sha256", ""))) and (x.get("path") is None or (
                isinstance(x.get("path"), str) and x["path"].startswith("inbox/files/") and ".." not in x["path"]))
            for x in files)):
        errs.append("files")
    return errs


VALIDATORS = {"archive.json": validate_library, "folders.json": validate_folders, "labels.json": validate_labels,
              "dismissed.json": validate_dismissed, "searches.json": validate_searches, "feeds.json": validate_feeds,
              "exports.json": validate_exports, "mirrors.json": validate_mirrors}


def validate_path(rel: str, data) -> list[str]:
    """Check any library file by its path (refs/, notes/, annotations/, inbox/ or a top-level file);
    [] for a path the format has nothing to say about."""
    rel = rel.replace(os.sep, "/")
    if rel in VALIDATORS:
        return VALIDATORS[rel](data)
    if rel.startswith("refs/"):
        return validate_ref(data)
    if rel.startswith("notes/"):
        return validate_note(data)
    if rel.startswith("annotations/"):
        return validate_annotations(data)
    if rel.startswith("inbox/") and rel.count("/") == 1:
        return validate_inbox(data)
    return []


# Small helpers on a reference's CSL item ------------------------------------------------------------

def year_of(csl: dict) -> int | None:
    issued = (csl or {}).get("issued")
    if isinstance(issued, dict):
        parts = issued.get("date-parts")
        try:
            return int(parts[0][0])
        except (TypeError, ValueError, IndexError):
            pass
        m = re.search(r"\b(1[5-9]\d\d|20\d\d)\b", str(issued.get("literal") or issued.get("raw") or ""))
        if m:
            return int(m.group(1))
    return None


# The spellings of the marker: "others", "and others", "et al." (and its misspellings "et. al.", "et
# al.,", "et al…"), "et al. Others" (BibTeX "Others, et al."), and the same in German, French and
# Spanish ("u. a.", "et coll.", "y col."): review N6, T8, 21 Dec 2026
ET_AL_PATTERN = (r"(?:(?:et\s+al\.?\s+)?others|and\s+others|et(?:\.\s*|\s+)al(?:\.|…)?,?|u\.\s?a\.|et\s+coll\.|"
                 r"y\s+cols?\.)")
_ET_AL_WORDS = re.compile(rf"^{ET_AL_PATTERN}$", re.I)
_NAME_PARTS = ("literal", "given", "dropping-particle", "non-dropping-particle", "family", "suffix")


def is_et_al(a) -> bool:
    """A name that only says the list is cut short: exactly "others", "and others", "et al." or "et
    al" (BibTeX's "and others"; the CSL marker is {"literal": "others"}) or one of the few other
    spellings of it in ET_AL_PATTERN ("et. al.", "u. a.", "et coll."), any capitals, held whole in
    one part or split across given and family ({"given": "et", "family": "al."}, {"given": "and",
    "family": "Others"}) with the given part in lower case: a capitalised given name is a person's
    ({"given": "Et", "family": "Al"}). A real name with these letters ("Other", {"given": "Al",
    "family": "Other"}, {"given": "Ann", "family": "Others"}) is a name. The one test every module
    uses (tidy, verify, exchange, keys, this module): review N6, 21 Dec 2026."""
    if not isinstance(a, dict):
        return False
    parts = [str(a.get(k) or "").strip() for k in _NAME_PARTS]
    parts = [p for p in parts if p]
    if not parts:
        return False
    if len(parts) > 1 and str(a.get("given") or "").strip() != str(a.get("given") or "").strip().lower():
        return False
    return bool(_ET_AL_WORDS.match(" ".join(parts)))


def _et_al_marker(a: dict) -> bool:
    """The marker a name list cut short holds (is_et_al: {"literal": "others"}, or a spelling of it)."""
    return is_et_al(a)


def names_of(csl: dict, role: str = "author") -> list[str]:
    """Each author's family name (or an organisation's whole name); the "cut short" marker is no name."""
    out = []
    for a in (csl or {}).get(role) or []:
        if isinstance(a, dict) and not _et_al_marker(a):
            out.append(str(a.get("family") or a.get("literal") or a.get("given") or "").strip())
    return [n for n in out if n]


def cut_short(csl: dict, role: str = "author") -> bool:
    """The name list holds the "cut short" marker (last, as CSL keeps it, or anywhere): more names than it has."""
    people = [a for a in (csl or {}).get(role) or [] if isinstance(a, dict)]
    return any(_et_al_marker(p) for p in people)


def authors_short(csl: dict) -> str:
    """"Smith", "Smith & Jones", "Smith et al." (editors when there are no authors). A list cut short
    is "et al." however few names it has ("Smith et al.")."""
    role = "author" if names_of(csl) else "editor"
    names = names_of(csl, role)
    if not names:
        return ""
    if len(names) >= 3 or cut_short(csl, role):
        return f"{names[0]} et al."
    if len(names) == 1:
        return names[0]
    return f"{names[0]} & {names[1]}"


def plain(text) -> str:
    """CSL's rich text (<i>…</i>) as plain text."""
    import html
    return html.unescape(re.sub(r"<[^>]+>", "", str(text or ""))).strip()
