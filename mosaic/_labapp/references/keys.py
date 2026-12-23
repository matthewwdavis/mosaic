"""Citation keys: the key a reference is cited by ([@Smith2015-qd]), and the keys it was cited by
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

Patterns (a library may choose another way of making keys: archive.json "keys": {"pattern"}; absent:
FamilyYear-xx as above). A pattern is a template of tokens in square brackets and the characters a
key may hold (letters, digits, - _ : .), made for new references only (remake() for chosen ones):

  [auth]        the first author's family name as in FamilyYear-xx (Müller: Muller; "Anon" when none)
  [auth.lower]  the same in lower case (muller)
  [year]        the year issued ("" when none)
  [title]       the title's first significant word (articles, prepositions and words of fewer than
                three letters skipped; accents taken off), first letter a capital (Fast)
  [title.lower] the same in lower case (fast)
  [xx]          the two letters of FamilyYear-xx (from the DOI, else the title)

  PRESETS       FamilyYear-xx "[auth][year]-[xx]" (today's), familyyear "[auth.lower][year]",
                FamilyYearTitleword "[auth][year][title]", and Better BibTeX's
                auth.lower + year + shorttitle(1,1) "[auth.lower][year][title]"

A pattern's key already taken in the library: with [xx], the next letters as above; without, a
lowercase suffix a, b, … z, aa, ab, … (Smith2019, Smith2019a, Smith2019b). Same paper, same pattern,
same keys taken: same key, on every device. A template that gives nothing a key can be (no letters
at all) falls back to FamilyYear-xx.

Aliases (aliases_for): the key prose's own citations.make_key gives a reference (li2009fast) and the
one citations.zotero_key gives a Zotero item (li2009fast-ab12), worked out here exactly as prose
does, so a manuscript that cites either still finds the paper; and any keys the reference came with
(origin["keys"]: an importer's "zotero:ABCD1234", Paperpile's citation key).
"""
from __future__ import annotations

import hashlib
import re
import unicodedata

from ..i18n import N_, _
from . import format as fmt
from .ids import ascii_lower

KEY_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_\-:.]{0,99}$")
LETTERS = "abcdefghijklmnopqrstuvwxyz"


def _ascii(s: str) -> str:
    return unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode()


def valid(key: str) -> bool:
    """Whether a key can be cited as [@key]: letters and digits, and - _ : . inside."""
    return bool(KEY_RE.match(str(key or "")))


def _family(csl: dict) -> str:
    people = (csl or {}).get("author") or (csl or {}).get("editor") or []
    people = [p for p in people if isinstance(p, dict) and not fmt.is_et_al(p)]   # (a "cut short" marker is no one)
    first = people[0] if people else {}
    name = first.get("family") or first.get("literal") or ""
    if first.get("literal") and not first.get("family"):
        name = name.split()[0] if name.split() else ""   # (an organisation: its first word)
    word = re.sub(r"[^A-Za-z]", "", _ascii(name))
    return (word[:1].upper() + word[1:]) if word else "Anon"


def _ident(csl: dict) -> str:
    """What the two letters are made from: the DOI (as compared: lower case, no doi.org), else the title."""
    doi = ascii_lower(str((csl or {}).get("DOI") or "").strip())   # (ASCII letters only in lower case, as every DOI is compared)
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


# Patterns ---------------------------------------------------------------------------------------------

DEFAULT_PATTERN = "[auth][year]-[xx]"
# (id, template, what the person sees: English, shown through _()) in the order Settings lists them
PRESETS = [
    ("FamilyYear-xx", DEFAULT_PATTERN, N_("Family name, year and two letters (Smith2015-qd)")),
    ("familyyear", "[auth.lower][year]", N_("family name and year, lower case (smith2015)")),
    ("FamilyYearTitleword", "[auth][year][title]", N_("Family name, year and the title's first word (Smith2015Leaf)")),
    ("betterbibtex", "[auth.lower][year][title]", N_("As Better BibTeX's auth.lower + year + shorttitle(1,1) (smith2015Leaf)")),
]
TOKENS = ("auth", "auth.lower", "year", "title", "title.lower", "xx")
_TOKEN_RE = re.compile(r"\[([a-z.]+)\]")
_LITERAL_RE = re.compile(r"^[A-Za-z0-9_\-:.]*$")
STOP_WORDS = frozenset("a an the of on in and for to with from by at as is are or its into via about towards toward "
                       "under over between through using without within de la le les des der die das und".split())


def pattern_of(meta: dict | None) -> str:
    """The library's key pattern (archive.json "keys": {"pattern"}), else the default."""
    p = ((meta or {}).get("keys") or {}).get("pattern") if isinstance((meta or {}).get("keys"), dict) else None
    return p if isinstance(p, str) and p.strip() else DEFAULT_PATTERN


def preset_template(name_or_template: str) -> str:
    """A preset's template by its id, or the text itself (a custom template)."""
    for pid, tmpl, _words in PRESETS:
        if name_or_template == pid:
            return tmpl
    return str(name_or_template or "").strip()


def pattern_problem(pattern: str) -> str | None:
    """Why a template can't be used (in words: English marked N_, for the caller to show through _()), or None when it can."""
    p = str(pattern or "").strip()
    if not p:
        return N_("A pattern needs at least one part in brackets, such as [auth]")
    toks = _TOKEN_RE.findall(p)
    unknown = [x for x in toks if x not in TOKENS]
    if unknown:
        return _("[{part}] isn't a part a key can be made from (use {parts})", part=unknown[0], parts=", ".join("[" + t + "]" for t in TOKENS))
    if not toks:
        return N_("A pattern needs at least one part in brackets, such as [auth]")
    rest = _TOKEN_RE.sub("", p)
    if not _LITERAL_RE.match(rest):
        return N_("Between the parts, a key may only have letters, digits and - _ : .")
    if not (p[:1].isalnum() or p.startswith("[")):
        return N_("A key must start with a letter or digit")
    return None


def _title_word(csl: dict) -> str:
    words = re.findall(r"[A-Za-z0-9]+", _ascii(fmt.plain((csl or {}).get("title"))))
    for w in words:
        if len(w) >= 3 and w.lower() not in STOP_WORDS:
            return w[:1].upper() + w[1:].lower()
    return ""


def render(pattern: str, csl: dict) -> str:
    """The template filled in for this paper (before making it unique), "" when it gives nothing."""
    pattern = preset_template(pattern)
    ident = None

    def part(m):
        nonlocal ident
        tok = m.group(1)
        if tok == "auth":
            return _family(csl)
        if tok == "auth.lower":
            return _family(csl).lower()
        if tok == "year":
            y = fmt.year_of(csl)
            return str(y) if y else ""
        if tok == "title":
            return _title_word(csl)
        if tok == "title.lower":
            return _title_word(csl).lower()
        if tok == "xx":
            ident = _ident(csl) if ident is None else ident
            return _letters(ident)
        return ""
    out = _TOKEN_RE.sub(part, pattern)
    out = re.sub(r"[^A-Za-z0-9_\-:.]", "", out)[:90]
    out = re.sub(r"^[^A-Za-z0-9]+", "", out)
    return out if valid(out) else ""


def _suffix(n: int) -> str:
    """1 → a, 26 → z, 27 → aa (Better BibTeX's way of making a key unique)."""
    s = ""
    while n > 0:
        n, r = divmod(n - 1, 26)
        s = LETTERS[r] + s
    return s


def make_with(pattern: str | None, csl: dict, taken=()) -> str:
    """A new key by a pattern (None or the default: make()), not one of `taken`."""
    tmpl = preset_template(pattern) if pattern else DEFAULT_PATTERN
    if tmpl == DEFAULT_PATTERN or pattern_problem(tmpl):
        return make(csl, taken)
    taken = set(taken or ())
    if "[xx]" in tmpl:
        ident = _ident(csl)
        for n in range(0, 2000):
            got = _TOKEN_RE.sub(lambda m: _letters(ident, n) if m.group(1) == "xx" else f"[{m.group(1)}]", tmpl)
            key = render(got, csl)
            if not key:
                return make(csl, taken)
            if key not in taken:
                return key
        return make(csl, taken)
    key = render(tmpl, csl)
    if not key:
        return make(csl, taken)
    if key not in taken:
        return key
    for n in range(1, 20000):
        cand = key + _suffix(n)
        if cand not in taken:
            return cand
    return f"{key}-{fmt.new_id('ref')[1:7]}"


def example(pattern: str, csl: dict | None = None) -> str:
    """What a pattern makes, for the live example in Settings (a made-up paper when none is given)."""
    csl = csl or {"author": [{"family": "Smith", "given": "Jane"}], "issued": {"date-parts": [[2015]]},
                  "title": "Leaf shape in coastal grasses",   # i18n-ignore (a made-up paper: its key is the example)
                  "DOI": "10.5555/example.2015"}
    return make_with(pattern, csl)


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
