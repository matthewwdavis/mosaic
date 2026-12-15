"""Spelling: a plain dictionary checker both apps share. No AI, no network: words are looked up in
a dictionary on this computer.

Where a word is looked up (Speller.backend):
- on a Mac, the Mac's own dictionary (mac/spelling.py: NSSpellChecker, the one behind every Mac
  app's red underlines), with the words the person has taught their Mac, in the English chosen;
- on Windows and Linux, and wherever an app asks for it (tests: system=False), the word list
  shipped here, dictionaries/en.txt.gz: SCOWL's words up to size 60, each with the Englishes that
  spell it so (tools/build_spelling_words.py makes it; SCOWL's notice is beside it).

Words learned (Learn Spelling) are kept in one file every app of the suite reads and writes
(learned_path(): the settings folder "mosaic-prose", beside the journals both apps share), one
word a line; on a Mac each is taught to the Mac's dictionary too, so every Mac app knows it (prose's
checker there reads only the Mac's). Ignoring a word is the page's business (for as long as it's
open); nothing here keeps it.

Left alone, as Word leaves them: a word with a digit (SFL1), one in capitals (GATK), one with a
capital inside it (mRNA, DNase), a single letter, a word inside a web or email address, and an SI
unit with its prefix (µm, kDa, nanomolar: units()).

Offsets are UTF-16 code units, as a web page counts a string's characters (an emoji is two).

The page asks through one API method an app mixes in: SpellingApi.spellcheck(action, payload)."""
from __future__ import annotations

import gzip
import os
import re
import sys
import threading
from . import kept as _kept

HERE = os.path.dirname(os.path.abspath(__file__))
WORDS_FILE = os.path.join(HERE, "dictionaries", "en.txt.gz")
# The Englishes offered, as prose's Grammar & Spelling ▸ English has them (its DIALECTS)
LANGUAGES = [("en-US", "English (US)"), ("en-GB", "English (UK)"), ("en-CA", "English (Canada)"), ("en-AU", "English (Australia)")]
DEFAULT_LANGUAGE = "en-US"
# Each English's spellings in the word list (SCOWL's regions: A US, B UK with -ise, Z UK with -ize,
# C Canada, D Australia; SCOWL's Australian list is short at this size, so the UK's too)
REGIONS = {"en-US": "A", "en-GB": "BZ", "en-CA": "C", "en-AU": "DB"}

WORD_RE = re.compile(r"[^\W_]+(?:['’][^\W_]+)*")
ADDRESS_RE = re.compile(r"\b(?:https?://|www\.)\S+|[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
POSSESSIVE = re.compile(r"['’]s$")


def language_of(language: str | None) -> str:
    """One of LANGUAGES: "en_GB" and "en-gb" are en-GB; anything else (none, "en", "fr") US English."""
    lang = str(language or "").replace("_", "-")
    for code, _ in LANGUAGES:
        if lang.lower() == code.lower():
            return code
    return DEFAULT_LANGUAGE


# ---------------------------------------------------------------------------------------------
# Words in a text, and the ones left alone

def utf16_index(text: str) -> list[int] | None:
    """Each character's place in UTF-16 code units (and one past the end), or None when every
    character is one unit (nothing to convert)."""
    if all(ord(c) < 0x10000 for c in text):
        return None
    out, n = [], 0
    for c in text:
        out.append(n)
        n += 2 if ord(c) >= 0x10000 else 1
    out.append(n)
    return out


def words(text: str) -> list[tuple[int, int, str]]:
    """The words in a text: (start, end, word), in characters. Letters and digits, with an
    apostrophe inside (didn't, cell’s); a hyphen or a slash parts words (well-known: two)."""
    return [(m.start(), m.end(), m.group()) for m in WORD_RE.finditer(text or "")]


def addresses(text: str) -> list[tuple[int, int]]:
    return [(m.start(), m.end()) for m in ADDRESS_RE.finditer(text or "")]


def left_alone(word: str) -> bool:
    """A word no spelling checker flags: a digit in it, a single letter, all capitals, a capital
    inside it, or an SI unit."""
    w = POSSESSIVE.sub("", word)
    if len(w) < 2 or any(c.isdigit() for c in w):
        return True
    if w.isupper():
        return True
    if any(c.isupper() for c in w[1:]):
        return True
    return w in _units()


_UNITS: set[str] | None = None


def units() -> dict[str, int]:
    """Every SI prefix with every unit: symbols as written (µmol, kDa, nM), names any case
    (micromole, nanomolar, kilobases). (prose/scidict.py's part 3 has the same list.)"""
    prefixes = {"Y": "yotta", "Z": "zetta", "E": "exa", "P": "peta", "T": "tera", "G": "giga", "M": "mega", "k": "kilo", "h": "hecto",
                "da": "deca", "d": "deci", "c": "centi", "m": "milli", "µ": "micro", "μ": "micro", "u": "micro", "n": "nano", "p": "pico",
                "f": "femto", "a": "atto", "z": "zepto", "y": "yocto"}
    symbols = ["m", "g", "L", "l", "mol", "M", "s", "Hz", "Da", "bp", "b", "Pa", "J", "W", "V", "A", "K", "N", "Bq", "Gy", "Sv", "lx", "lm",
               "cd", "eV", "cal", "S", "F", "C", "T", "Wb", "H", "Ω", "ohm", "kat", "t", "rad", "sr", "bar", "Torr"]
    names = ["meter", "metre", "gram", "gramme", "liter", "litre", "mole", "molar", "molarity", "second", "hertz", "dalton", "base",
             "basepair", "pascal", "joule", "watt", "volt", "ampere", "amp", "kelvin", "newton", "becquerel", "gray", "sievert", "lux",
             "lumen", "candela", "electronvolt", "calorie", "siemens", "farad", "coulomb", "tesla", "weber", "henry", "ohm", "katal",
             "tonne", "radian", "steradian", "bar"]
    out: dict[str, int] = {}
    for sym, name in prefixes.items():
        for u in symbols:
            out[sym + u] = 5
        for u in names:
            w = name + u
            out[w] = 5
            out[w + ("es" if w.endswith(("s", "x", "z", "ch", "sh")) else "s")] = 3
    for w in ["rpm", "ppm", "ppb", "ppt", "mmHg", "kcal", "kJ", "kWh", "mAh", "dpi", "pH", "pKa", "Kd", "Ki", "IC", "EC",
              "molality", "molal", "osmolar", "osmolarity", "osmolality", "normality", "centimorgan", "centimorgans", "cM", "Mbp", "Gbp", "kbp",
              "bp", "kb", "Mb", "Gb", "nt", "aa", "kDa", "min", "hr", "hrs", "sec", "mL", "µL", "μL", "ul"]:
        out[w] = 5
    return out


def _units() -> set[str]:
    global _UNITS
    if _UNITS is None:
        _UNITS = set(units())
    return _UNITS


def matches(word: str, entry: str) -> bool:
    """A lowercase entry matches any case (receive, Receive, RECEIVE); one with capitals only as
    written, or in capitals throughout (London, LONDON; not london)."""
    return entry == word or (entry.islower() and entry == word.lower()) or (word.isupper() and entry.upper() == word)


# ---------------------------------------------------------------------------------------------
# Damerau-Levenshtein distance (as prose/scidict.py's), for suggestions

def distance(a: str, b: str, cap: int = 3) -> int:
    """Damerau-Levenshtein distance (a swap of neighbours is one), stopped at cap."""
    if abs(len(a) - len(b)) >= cap:
        return cap
    prev2, prev = None, list(range(len(b) + 1))
    for i in range(1, len(a) + 1):
        cur = [i] + [0] * len(b)
        for j in range(1, len(b) + 1):
            cost = 0 if a[i - 1] == b[j - 1] else 1
            cur[j] = min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + cost)
            if prev2 is not None and i > 1 and j > 1 and a[i - 1] == b[j - 2] and a[i - 2] == b[j - 1]:
                cur[j] = min(cur[j], prev2[j - 2] + 1)
        if min(cur) >= cap:
            return cap
        prev2, prev = prev, cur
    return min(prev[-1], cap)


LETTERS = "abcdefghijklmnopqrstuvwxyz'"


def edits1(w: str) -> set[str]:
    splits = [(w[:i], w[i:]) for i in range(len(w) + 1)]
    return ({a + b[1:] for a, b in splits if b} | {a + b[1] + b[0] + b[2:] for a, b in splits if len(b) > 1}
            | {a + c + b[1:] for a, b in splits if b for c in LETTERS} | {a + c + b for a, b in splits for c in LETTERS})


def shaped(word: str, entry: str) -> str:
    """A suggestion in the misspelled word's case: Recieve -> Receive, RECIEVE -> RECEIVE (an entry
    with capitals of its own as written)."""
    if not entry.islower():
        return entry
    if word.isupper() and len(word) > 1:
        return entry.upper()
    if word[:1].isupper():
        return entry[:1].upper() + entry[1:]
    return entry


# ---------------------------------------------------------------------------------------------
# The word list

class WordList:
    """dictionaries/en.txt.gz, read once: each word with its SCOWL size (smaller: commoner) and the
    Englishes that spell it so."""

    def __init__(self, path: str = WORDS_FILE):
        self.path = path
        self.by_low: dict[str, list[tuple[str, int, str]]] = {}
        with gzip.open(path, "rt", encoding="utf-8") as fh:
            for line in fh:
                if line.startswith("#"):
                    continue
                word, size, regions = (line.rstrip("\n").split("\t") + ["", ""])[:3]
                self.by_low.setdefault(word.lower(), []).append((word, int(size or 60), regions))

    def __len__(self) -> int:
        return sum(len(v) for v in self.by_low.values())

    @staticmethod
    def _in(regions: str, want: str) -> bool:
        return not regions or any(r in regions for r in want)

    def entries(self, low: str, language: str) -> list[tuple[str, int]]:
        want = REGIONS[language_of(language)]
        return [(w, s) for w, s, r in self.by_low.get(low, ()) if self._in(r, want)]

    def known(self, word: str, language: str = DEFAULT_LANGUAGE) -> bool:
        word = word.replace("’", "'")   # (the list's apostrophes are straight: didn’t is didn't)
        for form in dict.fromkeys([word, POSSESSIVE.sub("", word)]):
            if any(matches(form, w) for w, _ in self.entries(form.lower(), language)):
                return True
        return False

    def suggest(self, word: str, language: str = DEFAULT_LANGUAGE, limit: int = 6) -> list[str]:
        """The nearest words: one change away (a letter left out, added, changed, or two swapped),
        then two; the commoner first. In the word's own case."""
        curly = "’" in word
        word = word.replace("’", "'")
        low = word.lower()
        found: dict[str, tuple] = {}

        # (nearest first; then two letters swapped, then those with the same first letter and
        # length, as a slip of the fingers leaves them; then the commoner)
        def take(cands, d):
            for c in cands:
                for w, size in self.entries(c, language):
                    s = shaped(word, w)
                    swapped = len(c) == len(low) and sorted(c) == sorted(low)   # (teh: the)
                    key = (d, not swapped, c[:1] != low[:1], abs(len(c) - len(low)), size)
                    if s != word and (s not in found or found[s] > key):
                        found[s] = key
        one = edits1(low)
        take(one, 1)
        if len(found) < limit and len(low) <= 20:
            take({e2 for e1 in one for e2 in edits1(e1) if e2 in self.by_low}, 2)
        ranked = sorted(found.items(), key=lambda kv: (kv[1], kv[0]))
        return [w.replace("'", "’") if curly else w for w, _ in ranked[:limit]]


_WORDLIST: WordList | None = None
_wordlist_lock = threading.Lock()


def wordlist() -> WordList:
    global _WORDLIST
    with _wordlist_lock:
        if _WORDLIST is None:
            _WORDLIST = WordList()
        return _WORDLIST


# ---------------------------------------------------------------------------------------------
# Words learned, shared by the apps

def learned_path() -> str:
    """The one file of learned words every app of the suite reads (LABAPP_SPELLING_WORDS: somewhere
    else, for tests)."""
    from . import platform
    return os.environ.get("LABAPP_SPELLING_WORDS") or os.path.join(platform.settings_dir("mosaic-prose"), "spelling", "learned-words.txt")


class LearnedWords:
    """Words learned, one a line, in a file another app may change at any moment: read again when it
    has changed, and changed under a lock (oslock), written whole and moved into place."""

    def __init__(self, path: str | None = None):
        self.path = path or learned_path()
        self._seen: tuple | None = None
        self._words: list[str] = []
        self._lock = threading.Lock()

    def words(self) -> list[str]:
        try:
            st = os.stat(self.path)
            key = (st.st_mtime_ns, st.st_size)
        except OSError:
            return []
        with self._lock:
            if key != self._seen:
                try:
                    with open(self.path, encoding="utf-8") as fh:
                        self._words = list(dict.fromkeys(w.strip() for w in fh if w.strip() and not w.startswith("#")))
                except OSError:
                    self._words = []
                self._seen = key
            return list(self._words)

    def has(self, word: str) -> bool:
        forms = {word, POSSESSIVE.sub("", word)}
        return any(matches(f, w) for w in self.words() for f in forms)

    def _change(self, fn) -> list[str]:
        from . import oslock
        os.makedirs(os.path.dirname(self.path) or ".", exist_ok=True)
        lock_path = self.path + ".lock"
        fd = os.open(lock_path, os.O_RDWR | os.O_CREAT, 0o644)
        try:
            import time
            for _ in range(200):   # (another app writing: a moment)
                if oslock.try_lock(fd):
                    break
                time.sleep(0.01)
            self._seen = None
            now = fn(self.words())
            tmp = f"{self.path}.{os.getpid()}.tmp"
            with open(tmp, "w", encoding="utf-8", newline="\n") as fh:   # (the same file on every system: no \r\n on Windows)
                fh.write("".join(f"{w}\n" for w in sorted(dict.fromkeys(now), key=lambda w: (w.lower(), w))))
            _kept.replace(tmp, self.path)   # (Windows: tried again while another app reads the list)
            self._seen = None
            return self.words()
        finally:
            oslock.unlock(fd)
            os.close(fd)

    def learn(self, word: str) -> list[str]:
        word = clean_word(word)
        return self._change(lambda have: have + ([word] if word and word not in have else []))

    def forget(self, word: str) -> list[str]:
        return self._change(lambda have: [w for w in have if w != word])


def clean_word(word: str) -> str:
    """A word as it's learned: no spaces round it, no possessive 's (cell's: cell)."""
    w = str(word or "").strip()
    return POSSESSIVE.sub("", w) if len(w) > 3 else w


# ---------------------------------------------------------------------------------------------
# The checker

class Speller:
    """What the page asks. system: the Mac's own dictionary where there is one (None: on a Mac);
    False, the word list everywhere. teach_system: Learn teaches the Mac's dictionary too (off for
    tests, which mustn't change the person's own). learned: the learned words' file."""

    def __init__(self, system: bool | None = None, teach_system: bool = True, learned: str | None = None):
        if system is None:
            system = sys.platform == "darwin"
        if system and sys.platform == "darwin":
            try:
                from .mac import spelling as _mac   # noqa: F401 (AppKit there)
                import AppKit   # noqa: F401
            except ImportError:
                system = False
        else:
            system = False
        self.system = bool(system)
        self.teach_system = teach_system and self.system
        self.learned = LearnedWords(learned)

    @property
    def backend(self) -> str:
        return "mac" if self.system else "words"

    def info(self) -> dict:
        return {"backend": self.backend, "languages": [list(x) for x in LANGUAGES], "default": DEFAULT_LANGUAGE,
                "learned": len(self.learned.words()), "store": self.learned.path}

    def _flagged(self, text: str, start: int, end: int, spans: list) -> bool:
        """Whether a word the dictionary hasn't is shown as misspelled (left alone otherwise)."""
        word = text[start:end]
        if left_alone(word) or self.learned.has(word):
            return False
        return not any(a <= start and end <= b for a, b in spans)

    def check(self, texts: list[str], language: str | None = None) -> list[list[list[int]]]:
        """The misspelled words in each text: [[start, end], ...] each, in UTF-16 code units."""
        language = language_of(language)
        texts = [str(t or "") for t in texts]
        out: list[list[list[int]]] = []
        raw = None
        if self.system:
            from .mac import spelling as mac
            try:
                raw = mac.check(texts, language)
            except Exception:   # noqa: BLE001 (the Mac's not answering: the word list instead)
                raw = None
        wl = wordlist() if raw is None else None
        for k, text in enumerate(texts):
            idx = utf16_index(text)
            spans = addresses(text)
            found = []
            if raw is not None:
                # (the Mac's ranges are UTF-16: back to characters for the rules, then out again)
                back = {u: i for i, u in enumerate(idx)} if idx else None
                for a, b in raw[k]:
                    s, e = (back.get(a), back.get(b)) if back else (a, b)
                    if s is None or e is None:
                        continue
                    if self._flagged(text, s, e, spans):
                        found.append([a, b])
            else:
                for s, e, w in words(text):
                    if not wl.known(w, language) and self._flagged(text, s, e, spans):
                        found.append([idx[s], idx[e]] if idx else [s, e])
            out.append(found)
        return out

    def suggest(self, word: str, language: str | None = None) -> dict:
        """{"misspelled", "guesses"} for one word: the dictionary's answer (the Mac's, or the word
        list's), and the learned words near it first (one or two letters off)."""
        language = language_of(language)
        word = str(word or "").strip()
        if not word or left_alone(word) or self.learned.has(word):
            return {"misspelled": False, "guesses": []}
        got = None
        if self.system:
            from .mac import spelling as mac
            try:
                got = mac.spelling(word, language)
            except Exception:   # noqa: BLE001
                got = None
        if got is None:
            wl = wordlist()
            got = {"misspelled": not wl.known(word, language), "guesses": []}
            if got["misspelled"]:
                got["guesses"] = wl.suggest(word, language)
        if got["misspelled"]:
            near = sorted((distance(word.lower(), w.lower()), w) for w in self.learned.words() if abs(len(w) - len(word)) <= 2)
            mine = [shaped(word, w) for d, w in near if d <= 2]
            got["guesses"] = list(dict.fromkeys(mine + list(got["guesses"])))[:6]
        return got

    def learn(self, word: str) -> list[str]:
        """Into the shared learned words (and the Mac's dictionary, on a Mac): the list now."""
        word = clean_word(word)
        if not word:
            return self.learned.words()
        have = self.learned.learn(word)
        if self.teach_system:
            from .mac import spelling as mac
            try:
                mac.learn(word)
            except Exception:   # noqa: BLE001 (the shared list has it: the Mac's own is a courtesy)
                pass
        return have

    def forget(self, word: str) -> list[str]:
        have = self.learned.forget(word)
        if self.teach_system:
            from .mac import spelling as mac
            try:
                mac.unlearn(word)
            except Exception:   # noqa: BLE001
                pass
        return have


# ---------------------------------------------------------------------------------------------
# The API method an app mixes in

class SpellingApi:
    """Mixed into an app's Api (class Api(SpellingApi, ...)): the page's one method for spelling,
    spellcheck(action, payload). An app can say where things are by overriding _spelling_options()
    ({"system", "teach_system", "learned"}: Speller's), e.g. a test copy's own learned-words file
    and no teaching the Mac.

    actions: info -> Speller.info(); check {texts, language} -> [[[start, end], ...], ...];
    suggest {word, language} -> {misspelled, guesses}; learn {word} / forget {word} -> the learned
    words now; learned -> the learned words."""

    def _spelling_options(self) -> dict:
        return {}

    def _speller(self) -> Speller:
        sp = getattr(self, "_spelling_speller", None)
        if sp is None:
            sp = Speller(**self._spelling_options())
            self._spelling_speller = sp
        return sp

    def spellcheck(self, action: str, payload: dict | None = None):
        p = payload or {}
        sp = self._speller()
        if action == "info":
            return sp.info()
        if action == "check":
            return sp.check(list(p.get("texts") or []), p.get("language"))
        if action == "suggest":
            return sp.suggest(str(p.get("word") or ""), p.get("language"))
        if action == "learn":
            return sp.learn(str(p.get("word") or ""))
        if action == "forget":
            return sp.forget(str(p.get("word") or ""))
        if action == "learned":
            return sp.learned.words()
        raise ValueError(f"spellcheck: no action {action!r}")
