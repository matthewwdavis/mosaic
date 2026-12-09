"""The library format: what each file in a library holds, how it is written, and checks that a
file is as it should be. It is fixed: every device and both apps (archive, prose) read these files.

A library is a folder that is also a git repository. Every file is UTF-8 JSON written with sorted
keys, two-space indent and a final newline (dumps), so two devices write the same bytes for the
same content.

    archive.json                      the library: format, id, name, kind, created (and "files": "lfs" | "branch")
    refs/<id[:2]>/<id>.json           one reference
    annotations/<id[:2]>/<id>.json    highlights and margin notes on that reference's PDFs
    folders.json                      {"format": 1, "folders": [{"id", "name", "parent", "order"}]}
    labels.json                       {"format": 1, "labels": [{"id", "name", "colour"}]}
    dismissed.json                    {"format": 1, "dismissed": [{"id", "doi", "openalex", "title", …}]}: papers the
                                      person said Do Not Add to (never suggested again); absent means none
    inbox/<id>.json                   a paper a browser extension wrote straight to GitHub, not yet looked up
    files/<sha[:2]>/<sha256>.<ext>    an attached file (in the repository: Git LFS's small pointer)
    .gitattributes                    files/** filter=lfs diff=lfs merge=lfs -text
    README.md                         two lines saying what this is and not to edit by hand

Unknown fields are kept wherever they are found (a newer version may add some): nothing here drops
a field it doesn't know.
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

FORMAT = 1
ID_CHARS = "abcdefghijklmnopqrstuvwxyz0123456789"
ID_LEN = 12
# What each kind of id starts with: references, folders, labels, notes, attachments, annotations
PREFIX = {"ref": "r", "folder": "f", "label": "l", "note": "n", "attachment": "a", "annotation": "h"}
DISMISSED_PREFIX = "d"   # (a dismissed paper's id is made from its DOI or another stable id, not drawn at random)
ID_RE = re.compile(r"^[a-z][a-z0-9]{11}$")
SHA_RE = re.compile(r"^[0-9a-f]{64}$")
TIME_RE = re.compile(r"^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ$")

KINDS = ("personal", "shared")
ROLES = ("main", "supplement", "other")
SHARE = ("auto", "yes", "no")
VIA = ("extension", "identifier", "pdf", "manual", "import:zotero", "import:paperpile", "shared", "document")
ANNOTATION_TYPES = ("highlight", "underline", "note", "area")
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
            os.remove(tmp)


def read_json(path: str, default=None):
    """A library file's content; `default` when it isn't there (or isn't JSON)."""
    try:
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return copy.deepcopy(default)


def now() -> str:
    """The time now, as the format writes times: UTC, ISO 8601, to the second (2026-12-02T18:04:11Z)."""
    return _dt.datetime.now(_dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def new_id(kind: str = "ref") -> str:
    """A new id: 12 characters, lowercase letters and digits, random, starting with the kind's
    letter (r, f, l, n, a, h)."""
    return PREFIX[kind] + "".join(secrets.choice(ID_CHARS) for _ in range(ID_LEN - 1))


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


def ref_id_of(path: str) -> str | None:
    """The reference a library path belongs to (refs/ or annotations/), else None."""
    m = re.match(r"^(?:refs|annotations)/[a-z0-9]{2}/([a-z][a-z0-9]{11})\.json$", path.replace(os.sep, "/"))
    return m.group(1) if m else None


def lfs_pointer(sha256: str, size: int) -> str:
    """Git LFS's pointer for a file: what the repository holds in its place."""
    return LFS_POINTER.format(sha=sha256, size=int(size))


# New files -------------------------------------------------------------------------------------

def new_library(name: str, kind: str = "personal", files: str | None = None, library_id: str | None = None) -> dict:
    meta = {"format": FORMAT, "id": library_id or str(uuid.uuid4()), "name": name, "kind": kind, "created": now()}
    if files:
        meta["files"] = files
    return meta


def empty_folders() -> dict:
    return {"format": FORMAT, "folders": []}


def empty_labels() -> dict:
    return {"format": FORMAT, "labels": []}


def empty_annotations() -> dict:
    return {"format": FORMAT, "annotations": []}


def empty_dismissed() -> dict:
    return {"format": FORMAT, "dismissed": []}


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
    d = str(doi or "").strip()
    d = re.sub(r"^(?:https?://(?:dx\.)?doi\.org/|doi:\s*)", "", d, flags=re.I)
    return d.rstrip(".,;)").strip().lower()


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
        raise ValueError("A paper to put away needs a DOI, an OpenAlex id, a shared library's reference or a Semantic Scholar id")
    digest = int(hashlib.sha256(first.encode("utf-8")).hexdigest(), 16)
    tail = ""
    for _ in range(ID_LEN - 1):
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
    t = now()
    return {"id": new_id("note"), "text": text, "by": by or "", "created": t, "modified": t}


def new_attachment(name: str, sha256: str, size: int, mime: str = "application/pdf", role: str = "main",
                   source: str = "user", licence: str = "unknown", open_access: bool = False, share: str = "auto") -> dict:
    return {"id": new_id("attachment"), "name": name, "sha256": sha256, "size": int(size), "mime": mime, "role": role,
            "source": source, "licence": licence, "open_access": bool(open_access), "share": share, "added": now()}


# Checks ----------------------------------------------------------------------------------------

def _is_time(v) -> bool:
    return isinstance(v, str) and bool(TIME_RE.match(v))


def validate_library(meta: dict) -> list[str]:
    errs = []
    if not isinstance(meta, dict):
        return ["archive.json isn't an object"]
    if meta.get("format") != FORMAT:
        errs.append(f"archive.json: format {meta.get('format')!r}, not {FORMAT}")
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
    if "files" in meta and meta["files"] not in ("lfs", "branch"):
        errs.append(f"archive.json: files {meta['files']!r}")
    return errs


def validate_ref(ref: dict) -> list[str]:
    """What is wrong with a reference file, in words (empty: nothing)."""
    if not isinstance(ref, dict):
        return ["not an object"]
    errs = []
    rid = ref.get("id")
    if ref.get("format") != FORMAT:
        errs.append(f"format {ref.get('format')!r}")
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
    for n in ref.get("notes") or []:
        if not (isinstance(n, dict) and str(n.get("id", "")).startswith("n") and isinstance(n.get("text"), str)):
            errs.append("a note")
    for a in ref.get("attachments") or []:
        if not (isinstance(a, dict) and str(a.get("id", "")).startswith("a") and SHA_RE.match(str(a.get("sha256", "")))):
            errs.append("an attachment")
        elif a.get("role", "main") not in ROLES or a.get("share", "auto") not in SHARE:
            errs.append("an attachment's role or share")
    if not isinstance(ref.get("flags"), dict):
        errs.append("flags")
    for k in ("added", "modified"):
        if not _is_time(ref.get(k)):
            errs.append(f"{k} isn't a time")
    if ref.get("deleted") is not None and not _is_time(ref.get("deleted")):
        errs.append("deleted isn't a time or null")
    return errs


def validate_folders(data: dict) -> list[str]:
    if not isinstance(data, dict) or data.get("format") != FORMAT or not isinstance(data.get("folders"), list):
        return ["folders.json isn't {format, folders}"]
    errs, ids = [], set()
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
    if not isinstance(data, dict) or data.get("format") != FORMAT or not isinstance(data.get("labels"), list):
        return ["labels.json isn't {format, labels}"]
    return [f"a label: {lb!r}" for lb in data["labels"]
            if not (isinstance(lb, dict) and ID_RE.match(str(lb.get("id", ""))) and lb["id"].startswith("l") and isinstance(lb.get("name"), str))]


def validate_annotations(data: dict) -> list[str]:
    if not isinstance(data, dict) or data.get("format") != FORMAT or not isinstance(data.get("annotations"), list):
        return ["isn't {format, annotations}"]
    errs = []
    for a in data["annotations"]:
        if not (isinstance(a, dict) and str(a.get("id", "")).startswith("h") and a.get("type") in ANNOTATION_TYPES
                and isinstance(a.get("page"), int) and isinstance(a.get("rects", []), list)):
            errs.append(f"an annotation: {a!r}"[:200])
    return errs


def validate_dismissed(data: dict) -> list[str]:
    if not isinstance(data, dict) or data.get("format") != FORMAT or not isinstance(data.get("dismissed"), list):
        return ["dismissed.json isn't {format, dismissed}"]
    return [f"a dismissed paper: {d!r}"[:200] for d in data["dismissed"]
            if not (isinstance(d, dict) and ID_RE.match(str(d.get("id", ""))) and d["id"].startswith("d") and dismissed_keys(d))]


def validate_inbox(data: dict) -> list[str]:
    if not isinstance(data, dict) or data.get("format") != FORMAT:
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
    return errs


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


def names_of(csl: dict, role: str = "author") -> list[str]:
    """Each author's family name (or an organisation's whole name)."""
    out = []
    for a in (csl or {}).get(role) or []:
        if isinstance(a, dict):
            out.append(str(a.get("family") or a.get("literal") or a.get("given") or "").strip())
    return [n for n in out if n]


def authors_short(csl: dict) -> str:
    """"Stamler", "Stamler & Monroe", "Stamler et al." (editors when there are no authors)."""
    names = names_of(csl) or names_of(csl, "editor")
    if not names:
        return ""
    if len(names) == 1:
        return names[0]
    if len(names) == 2:
        return f"{names[0]} & {names[1]}"
    return f"{names[0]} et al."


def plain(text) -> str:
    """CSL's rich text (<i>…</i>) as plain text."""
    import html
    return html.unescape(re.sub(r"<[^>]+>", "", str(text or ""))).strip()
