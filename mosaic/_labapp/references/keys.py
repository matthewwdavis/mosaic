"""Citation keys: the key a reference is cited by ([@Stamler2015-qd]), and the keys it was cited by
before archive (its aliases), so manuscripts written earlier keep resolving.

A new reference's key is FamilyYear-xx, as Paperpile writes keys. It is given once and then stays
(the person may change it; the old key becomes an alias: store.change). The rule is deterministic,
so the same paper gets the same key in every archive library on every device (a document passed
between co-authors keeps resolving):

  Family  the first author's family name (else the first editor's; an organisation's first word),
          accents taken off (NFKD, ASCII), only the letters A-Z a-z kept, the first letter made a
          capital; "Anon" when there is none
  Year    the year issued (date-parts[0][0], else a four-digit year in its literal); "Unknown"
          when there is none
  xx      two lowercase letters from SHA-256 of the paper's identity: its DOI lower-cased (with
          https://doi.org/ or doi: taken off and spaces trimmed), else its title normalised
          (HTML tags taken off, accents taken off, lower case, every run of characters other
          than a-z and 0-9 made one space, trimmed). digest = sha256(identity as UTF-8);
          letters = "abcdefghijklmnopqrstuvwxyz"[digest[0] % 26] + the same of digest[1]
  unique  only when that key is already taken in this library (by another reference's key or
          alias): the letters of sha256(identity + "#1"), then "#2", and so on.

Aliases (aliases_for): the key prose's own citations.make_key gives a reference (li2009fast) and the
one citations.zotero_key gives a Zotero item (li2009fast-ab12), worked out here exactly as prose
does, so a manuscript that cites either still finds the paper; and any keys the reference came with
(origin["keys"]: an importer's "zotero:ABCD1234", Paperpile's citation key).
"""
from __future__ import annotations

import hashlib
import re
import unicodedata

from . import format as fmt

KEY_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_\-:.]{0,99}$")
LETTERS = "abcdefghijklmnopqrstuvwxyz"


def _ascii(s: str) -> str:
    return unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode()


def valid(key: str) -> bool:
    """Whether a key can be cited as [@key]: letters and digits, and - _ : . inside."""
    return bool(KEY_RE.match(str(key or "")))


def _family(csl: dict) -> str:
    people = (csl or {}).get("author") or (csl or {}).get("editor") or []
    first = people[0] if people and isinstance(people[0], dict) else {}
    name = first.get("family") or first.get("literal") or ""
    if first.get("literal") and not first.get("family"):
        name = name.split()[0] if name.split() else ""   # (an organisation: its first word)
    word = re.sub(r"[^A-Za-z]", "", _ascii(name))
    return (word[:1].upper() + word[1:]) if word else "Anon"


def _ident(csl: dict) -> str:
    """What the two letters are made from: the DOI (as compared: lower case, no doi.org), else the title."""
    doi = str((csl or {}).get("DOI") or "").strip().lower()
    doi = re.sub(r"^(?:https?://(?:dx\.)?doi\.org/|doi:\s*)", "", doi)
    if doi:
        return doi
    return normal_title((csl or {}).get("title"))


def normal_title(title) -> str:
    """A title as the key's letters (and matching) compare it."""
    t = _ascii(fmt.plain(title)).lower()
    return re.sub(r"[^a-z0-9]+", " ", t).strip()


def _letters(ident: str, n: int = 0) -> str:
    h = hashlib.sha256(f"{ident}#{n}".encode("utf-8") if n else ident.encode("utf-8")).digest()
    return LETTERS[h[0] % 26] + LETTERS[h[1] % 26]


def base(csl: dict) -> str:
    """FamilyYear, the part before the letters."""
    year = fmt.year_of(csl)
    return f"{_family(csl)}{year if year else 'Unknown'}"


def make(csl: dict, taken=()) -> str:
    """A new key for this reference, not one of `taken` (the library's keys and aliases)."""
    taken = set(taken or ())
    stem, ident = base(csl), _ident(csl)
    for n in range(0, 2000):
        key = f"{stem}-{_letters(ident, n)}"
        if key not in taken:
            return key
    return f"{stem}-{fmt.new_id('ref')[1:7]}"


# The keys prose gives (prose/citations.py, make_key and zotero_key), reproduced exactly

def prose_key(item: dict) -> str:
    """prose's citations.make_key: li2009fast (first author, year, first word of the title)."""
    authors = item.get("author") or item.get("editor") or []
    family = _ascii((authors[0].get("family") or authors[0].get("literal") or "") if authors else "anon")
    year = ""
    issued = item.get("issued", {}).get("date-parts") if isinstance(item.get("issued"), dict) else None
    if issued and issued[0]:
        year = str(issued[0][0])
    words = [w for w in re.findall(r"[A-Za-z]+", _ascii(item.get("title", ""))) if len(w) > 3 and w.lower() not in ("with", "from", "that", "this")]
    key = re.sub(r"[^a-z0-9]", "", f"{family.lower()}{year}{words[0].lower() if words else ''}")
    return key or "ref"


def prose_zotero_key(item: dict) -> str:
    """prose's citations.zotero_key: li2009fast-ab12 (a tag from the DOI, else the title and year)."""
    issued = item.get("issued", {}).get("date-parts") if isinstance(item.get("issued"), dict) else None
    ident = (item.get("DOI") or f"{item.get('title', '')}|{issued[0][0] if issued and issued[0] else ''}").strip().lower()
    return f"{prose_key(item)}-{hashlib.sha1(ident.encode('utf-8')).hexdigest()[:4]}"


def aliases_for(csl: dict, origin: dict | None = None) -> list[str]:
    """The keys this reference may already be cited by: the ones it came with (origin["keys"]),
    then prose's two."""
    out = []
    for k in list((origin or {}).get("keys") or []) + [prose_key(csl or {}), prose_zotero_key(csl or {})]:
        if isinstance(k, str) and k and k not in out:
            out.append(k)
    return out
