"""Translating text Python makes (menus, notices, errors), with the same catalogs and the same
patterns as the page's labapp/web/i18n.js:

    from ._labapp.i18n import _
    _("Add Note")
    _("Added {name}", name=label)
    _("{n, plural, one {# paper} other {# papers}}", n=count)
    _("Open", ctx="menu")

The English text is the key; a missing translation is the English. A catalog is
``<folder>/<lang>.json`` = ``{"meta": {"language", "status"}, "messages": {"<English>": "<translation>"}}``
(a key with a context is ``"<context>\\u0004<English>"``). The app says where its catalogs are
(``configure(folder)``) and which language to use (``set_language``: a tag, "system", or the
pseudo-language "en-XA" for layout checks).

Plural forms and number formats follow Unicode CLDR as Intl gives them in the page (the rules of the
languages archive is translated into are written here; any other language uses English's); the
labapp tests check both against the same recorded table (tests/data/i18n_intl.json).
"""
from __future__ import annotations

import json
import locale
import math
import os
import re
import threading

CTX = "\u0004"
PSEUDO = "en-XA"

# Plural rules (CLDR) by language: what each says for a number
_ONE_0_1 = {"fr", "pt"}                     # i = 0..1 is "one" (French; Portuguese as Brazil writes it)
_ONE_1 = {"en", "de", "nl", "sv", "da", "nb", "fi", "et", "el", "hu", "tr", "bg"}   # n = 1 (an integer)
_ONE_1_MANY = {"es", "it", "pt-PT", "ca"}   # n = 1; whole millions "many"
_NO_FORMS = {"ja", "zh", "ko", "th", "vi", "id", "ms", "lo", "my", "yue"}
_MANY_MILLIONS = _ONE_0_1 | _ONE_1_MANY

# How numbers are written: (thousands separator, decimal sign, fewest digits before grouping starts)
_NUMBERS = {
    "en": (",", ".", 1), "ja": (",", ".", 1), "zh": (",", ".", 1), "ko": (",", ".", 1),
    "de": (".", ",", 1), "pt": (".", ",", 1), "nl": (".", ",", 1), "da": (".", ",", 1),
    "es": (".", ",", 2), "it": (".", ",", 2), "pt-PT": (" ", ",", 2), "ca": (".", ",", 1),
    "fr": (" ", ",", 1),
}


def _base(lang: str) -> str:
    lang = (lang or "en").replace("_", "-")
    if lang == PSEUDO:
        return "en"
    if lang.lower() in ("pt-pt", "pt-ao", "pt-mz"):
        return "pt-PT"
    return lang.split("-")[0].lower()


def plural_category(n, lang: str = "en") -> str:
    """'one', 'many' or 'other' (the forms these languages have), as Intl.PluralRules says."""
    base = _base(lang)
    try:
        x = abs(float(n))
    except (TypeError, ValueError):
        return "other"
    whole = x == int(x)
    i = int(x)
    if base in _NO_FORMS:
        return "other"
    if base in _ONE_0_1:
        if i in (0, 1):
            return "one"
    elif base in _ONE_1_MANY:
        if x == 1:
            return "one"
    elif x == 1 and whole:
        return "one"
    if base in _MANY_MILLIONS and whole and i != 0 and i % 1000000 == 0:
        return "many"
    return "other"


def format_number(n, lang: str = "en") -> str:
    """A number as the language writes it (up to three decimals, as Intl.NumberFormat's default)."""
    base = _base(lang)
    group, point, least = _NUMBERS.get(base, _NUMBERS["en"])
    try:
        x = float(n)
    except (TypeError, ValueError):
        return str(n)
    if math.isnan(x) or math.isinf(x):
        return str(n)
    neg = x < 0
    text = f"{abs(x):.3f}".rstrip("0").rstrip(".")
    whole, _sep, frac = text.partition(".")
    if len(whole) >= 4 + (least - 1):
        parts = []
        while len(whole) > 3:
            parts.insert(0, whole[-3:])
            whole = whole[:-3]
        parts.insert(0, whole)
        whole = group.join(parts)
    out = whole + (point + frac if frac else "")
    return ("-" if neg else "") + out


# The pattern (ICU-lite, as i18n.js) -----------------------------------------------------------------

_ARG = re.compile(r"\{\s*([A-Za-z_][\w.-]*)\s*(?:,\s*([a-z]+)\s*)?(,|\})")
_BRANCH = re.compile(r"(offset:\s*(\d+)|=?[\w-]+)\s*\{")
_parsed: dict[str, list] = {}


class _Bad(Exception):
    pass


def parse(pattern: str) -> list:
    text = str(pattern or "")
    got = _parsed.get(text)
    if got is not None:
        return got
    try:
        pos = [0]
        got = _nodes(text, pos, False)
        if pos[0] < len(text):
            got = [text]
    except _Bad:
        got = [text]
    if len(_parsed) > 5000:
        _parsed.clear()
    _parsed[text] = got
    return got


def _nodes(s: str, pos: list, in_branch) -> list:
    nodes: list = []
    buf = ""
    while pos[0] < len(s):
        i = pos[0]
        c = s[i]
        nxt = s[i + 1] if i + 1 < len(s) else ""
        if c == "'" and nxt in ("{", "}", "#"):
            end = s.find("'", i + 1)
            if end < 0:
                buf += s[i + 1:]
                pos[0] = len(s)
                break
            buf += s[i + 1:end]
            pos[0] = end + 1
        elif c == "'" and nxt == "'":
            buf += "'"
            pos[0] += 2
        elif c == "{":
            arg = _arg(s, pos)
            if isinstance(arg, str):
                buf += arg
            else:
                if buf:
                    nodes.append(buf)
                    buf = ""
                nodes.append(arg)
        elif c == "}":
            if in_branch:
                break
            buf += c
            pos[0] += 1
        elif c == "#" and in_branch is True:
            if buf:
                nodes.append(buf)
                buf = ""
            nodes.append({"hash": True})
            pos[0] += 1
        else:
            buf += c
            pos[0] += 1
    if buf:
        nodes.append(buf)
    return nodes


def _arg(s: str, pos: list):
    start = pos[0]
    m = _ARG.match(s, start)
    if not m:
        close = s.find("}", start)
        end = len(s) if close < 0 else close + 1
        pos[0] = end
        return s[start:end]
    name, kind, after = m.group(1), m.group(2), m.group(3)
    pos[0] = m.end()
    if after == "}":
        return {"arg": name, "style": kind} if kind else {"arg": name}
    if kind in ("plural", "select", "selectordinal"):
        branches: dict = {}
        offset = 0
        while True:
            while pos[0] < len(s) and s[pos[0]].isspace():
                pos[0] += 1
            if pos[0] < len(s) and s[pos[0]] == "}":
                pos[0] += 1
                break
            b = _BRANCH.match(s, pos[0])
            if not b:
                raise _Bad("bad branch")
            if b.group(2) is not None:
                offset = int(b.group(2))
                pos[0] += len(b.group(1))
                continue
            pos[0] = b.end()
            branches[b.group(1)] = _nodes(s, pos, True if kind != "select" else "select")
            if pos[0] >= len(s) or s[pos[0]] != "}":
                raise _Bad("unclosed branch")
            pos[0] += 1
        return {"arg": name, ("select" if kind == "select" else "plural"): branches, "offset": offset}
    close = s.find("}", pos[0])
    if close < 0:
        raise _Bad("unclosed")
    option = s[pos[0]:close].strip()
    pos[0] = close + 1
    return {"arg": name, "style": kind, "option": option}


_ACCENTS = dict(zip("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ",
                    "åƀçðéƒĝĥîĵķļɱñöþǫŕšţûṽŵẋýžÅƁÇÐÉƑĜĤÎĴĶĻṀÑÖÞǪŔŠŢÛṼŴẊÝŽ"))


def accent(text: str) -> str:
    return "".join(_ACCENTS.get(c, c) for c in str(text))


def _render(nodes: list, values: dict, lang: str, hash_value, pseudo: bool) -> str:
    out = []
    for n in nodes:
        if isinstance(n, str):
            out.append(accent(n) if pseudo else n)
        elif n.get("hash"):
            out.append("#" if hash_value is None else format_number(hash_value, lang))
        elif "plural" in n:
            v = values.get(n["arg"])
            try:
                num = float(v)
            except (TypeError, ValueError):
                out.append("{%s}" % n["arg"])
                continue
            num = num - n.get("offset", 0)
            num = int(num) if num == int(num) else num
            exact = "=%s" % (int(v) if float(v) == int(float(v)) else v)
            branch = n["plural"].get(exact) or n["plural"].get(plural_category(num, lang)) or n["plural"].get("other") or []
            out.append(_render(branch, values, lang, num, pseudo))
        elif "select" in n:
            branch = n["select"].get(str(values.get(n["arg"]))) or n["select"].get("other") or []
            out.append(_render(branch, values, lang, hash_value, pseudo))
        else:
            if n["arg"] not in values:
                out.append("{%s}" % n["arg"])
                continue
            v = values[n["arg"]]
            out.append(format_number(v, lang) if n.get("style") == "number" else str(v if v is not None else ""))
    return "".join(out)


def _literal_length(nodes: list) -> int:
    total = 0
    for n in nodes:
        if isinstance(n, str):
            total += len(n)
        elif "plural" in n or "select" in n:
            total += max([0] + [_literal_length(b) for b in (n.get("plural") or n.get("select")).values()])
        else:
            total += 3
    return total


def format(pattern: str, values: dict | None = None, lang: str = "en") -> str:   # noqa: A001 (as i18n.js's)
    nodes = parse(pattern)
    out = _render(nodes, values or {}, lang, None, lang == PSEUDO)
    if lang == PSEUDO and out:
        extra = max(0, math.ceil(_literal_length(nodes) * 0.35) - 2)
        out = f"[{out}{(' ' + '·' * max(1, extra - 1)) if extra else ''}]"
    return out


# Catalogs and the language in use ----------------------------------------------------------------------

def system_languages() -> list[str]:
    """The system's preferred languages, as far as Python can tell (the page knows better and says so)."""
    out = []
    for var in ("LANGUAGE", "LC_ALL", "LC_MESSAGES", "LANG"):
        for part in (os.environ.get(var) or "").split(":"):
            tag = part.split(".")[0].replace("_", "-")
            if tag and tag not in ("C", "POSIX") and tag not in out:
                out.append(tag)
    try:
        loc = locale.getlocale()[0]
    except ValueError:
        loc = None
    if loc and loc.replace("_", "-") not in out:
        out.append(loc.replace("_", "-"))
    return out


def choose_language(setting: str, available, system=None) -> str:
    """As i18n.js's chooseLanguage: the setting, else the system's first language with a catalog, else English."""
    have = {"en", *available}
    if setting == PSEUDO:
        return PSEUDO
    if setting and setting != "system":
        return _pick(setting, have) or "en"
    for want in (system if system is not None else system_languages()):
        got = _pick(want, have)
        if got:
            return got
    return "en"


def _pick(tag: str, have: set) -> str | None:
    if not tag:
        return None
    lower = {h.lower(): h for h in have}
    tag = tag.replace("_", "-")
    if tag.lower() in lower:
        return lower[tag.lower()]
    parts = tag.split("-")
    base = parts[0].lower()
    if base == "zh":
        trad = any(p.lower() in ("hant", "tw", "hk", "mo") for p in parts)
        want = "zh-hant" if trad else "zh-hans"
        if want in lower:
            return lower[want]
    for i in range(len(parts) - 1, 0, -1):
        cand = "-".join(parts[:i]).lower()
        if cand in lower:
            return lower[cand]
    return lower.get(base)


class Translator:
    """One app's translations: its catalogs' folder and the language in use."""

    def __init__(self, folder: str | None = None):
        self.folder = folder
        self.lang = "en"
        self.messages: dict = {}
        self._lock = threading.Lock()

    def configure(self, folder: str | None) -> None:
        self.folder = folder

    def available(self) -> list[dict]:
        """The catalogs there are: [{"id", "status"}] (English first; the pseudo-language never listed)."""
        out = [{"id": "en", "status": "source"}]
        if not self.folder or not os.path.isdir(self.folder):
            return out
        for name in sorted(os.listdir(self.folder)):
            lang = name[:-5] if name.endswith(".json") else ""
            if not lang or lang in ("en", PSEUDO):
                continue
            meta = (self.catalog(lang) or {}).get("meta") or {}
            out.append({"id": lang, "status": str(meta.get("status") or "")})
        return out

    def catalog(self, lang: str) -> dict | None:
        if not self.folder or not re.fullmatch(r"[A-Za-z]{2,3}(-[A-Za-z0-9]{2,8})*", lang or ""):
            return None
        try:
            with open(os.path.join(self.folder, f"{lang}.json"), encoding="utf-8") as fh:
                data = json.load(fh)
        except (OSError, ValueError):
            return None
        return data if isinstance(data, dict) else None

    def set_language(self, setting: str, system=None) -> str:
        lang = choose_language(setting or "system", [c["id"] for c in self.available()], system)
        cat = self.catalog(lang) if lang not in ("en", PSEUDO) else None
        with self._lock:
            self.lang = lang
            self.messages = dict((cat or {}).get("messages") or {})
        return lang

    def gettext(self, english: str, ctx: str | None = None, **values) -> str:
        key = f"{ctx}{CTX}{english}" if ctx else english
        own = self.messages.get(key)
        pattern = own if isinstance(own, str) and own else english
        try:
            return format(pattern, values, self.lang)
        except Exception:   # noqa: BLE001 (a translation never stops the app)
            return pattern


DEFAULT = Translator()
configure = DEFAULT.configure
set_language = DEFAULT.set_language
available = DEFAULT.available


def _(english: str, ctx: str | None = None, **values) -> str:
    """The text in the language in use (labapp.i18n.DEFAULT; an app sets it up at start)."""
    return DEFAULT.gettext(english, ctx, **values)


def en_(english: str, **values) -> str:
    """The English, formatted, whatever the language in use: for records kept in a library (history
    notes) that every copy and every person reads alike. Not translated, so not in the catalogs."""
    return format(english, values, "en")


def N_(english: str) -> str:
    """Marks English to translate later, where it's written before the language is known (a table made
    when the module loads): kept as it is, listed in the catalogs, shown through _(text)."""
    return english


def language() -> str:
    return DEFAULT.lang
