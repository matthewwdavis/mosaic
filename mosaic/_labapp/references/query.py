"""The search language: what a search box, a saved search and the search builder say, read into a
tree and turned into the index's SQL (index.Index.list uses it; the builder in archive's page
writes and reads the same strings).

    words                 every word somewhere in the details, notes, labels, keys (or the PDFs' text)
    "a phrase"            the words together
    a b                   both (AND is implied; AND may be written)
    a OR b                either (OR in capitals; AND binds tighter: a b OR c is (a b) OR c)
    -a, NOT a             not a
    ( … )                 a group
    author:name  title:word  journal:name  key:name  note:word
                          the words in that part only (quotes for several: author:"van der Berg")
    label:name  folder:name
                          a label / a folder (and the folders inside it) by its name or its start
    type:article          the kind of reference (article finds article-journal too)
    doi:10.1038/…         a DOI, or its start
    year:2019  year:2019..2022  year:2019-2022  year:>2015  year:<=2010
    added:>2026-01-01  added:2026-03  added:2025-01-01..2025-06-30
    cited:>100            cited more than 100 times (only where the counts are known on this computer)
    has:pdf  has:notes  has:doi  has:labels  has:folders
    is:unread  is:read  is:starred  is:preprint  is:retracted  is:published
    in:pdf                the words only in the PDFs' text

The old searches read as before: plain words, phrases, author:, year:, label:, key:, in:pdf and
is:published. A field archive doesn't know ("foo:bar") is searched as words, as it always was.

    tree, problems = parse('author:okafor (drought OR "water stress") -review year:2019..2022')
    problems   ->  [] or [{"code", "text"}] in plain words ("A bracket was opened and not closed.")

The tree: {"op": "and" | "or", "items": [...]}, {"op": "not", "item": …} or a term
{"op": "term", "field": None | "author" | …, "value": str, "quoted": bool}. Reading never fails:
a search with a mistake still searches for what it can, and says what it couldn't read.
"""
from __future__ import annotations

import re
import unicodedata

from ..i18n import _

TEXT_FIELDS = {"author": "authors", "title": "title", "journal": "journal", "key": "keys", "note": "notes", "notes": "notes",
               "abstract": "abstract"}
FIELDS = set(TEXT_FIELDS) | {"label", "folder", "type", "doi", "year", "added", "cited", "has", "is", "in"}
HAS = ("pdf", "notes", "doi", "labels", "folders")
IS = ("unread", "read", "starred", "preprint", "retracted", "published")
TYPE_WORDS = {"paper": "article-journal", "journal": "article-journal", "conference": "paper-conference",
              "preprint": "posted-content", "web": "webpage", "website": "webpage", "software": "software"}
# The facts the app gives (index.Index.facts): is:retracted, is:published, cited:
FACTS = ("retracted", "published", "cited")
PREPRINT_DOIS = ("10.1101/", "10.48550/", "10.21203/rs.", "10.2139/ssrn", "10.20944/preprints")
PREPRINT_WORDS = ("biorxiv", "medrxiv", "arxiv", "research square", "preprints", "ssrn")


def fold(s) -> str:
    s = unicodedata.normalize("NFKD", str(s or "")).encode("ascii", "ignore").decode()
    return s.lower()


def _problem(problems: list, code: str, text: str) -> None:
    if not any(p["code"] == code and p["text"] == text for p in problems):
        problems.append({"code": code, "text": text})


# Reading the words --------------------------------------------------------------------------------

def tokens(q: str, problems: list | None = None) -> list[tuple]:
    """The search's pieces: ("(",), (")",), ("OR",), ("AND",), ("NOT",) and ("term", field, value,
    quoted)."""
    problems = [] if problems is None else problems
    out: list[tuple] = []
    s, i, n = str(q or ""), 0, len(str(q or ""))
    while i < n:
        c = s[i]
        if c.isspace():
            i += 1
            continue
        if c == "(":
            out.append(("(",))
            i += 1
            continue
        if c == ")":
            out.append((")",))
            i += 1
            continue
        if c == "-" and i + 1 < n and not s[i + 1].isspace() and s[i + 1] != "-" and (i == 0 or s[i - 1].isspace() or s[i - 1] == "("):
            out.append(("NOT",))
            i += 1
            continue
        if c == '"':
            j = s.find('"', i + 1)
            if j < 0:
                _problem(problems, "quote", _("A quote mark wasn't closed: the rest is searched as a phrase."))
                j = n
            out.append(("term", None, s[i + 1:j], True))
            i = j + 1
            continue
        m = re.match(r"(\w+):", s[i:])
        if m and m.group(1).lower() in FIELDS:
            field = m.group(1).lower()
            i += m.end()
            if i < n and s[i] == '"':
                j = s.find('"', i + 1)
                if j < 0:
                    _problem(problems, "quote", _("A quote mark wasn't closed: the rest is searched as a phrase."))
                    j = n
                out.append(("term", field, s[i + 1:j], True))
                i = j + 1
            else:
                j = i
                while j < n and not s[j].isspace() and s[j] not in "()":
                    j += 1
                out.append(("term", field, s[i:j], False))
                i = j
            continue
        j = i
        while j < n and not s[j].isspace() and s[j] not in '()"':
            j += 1
        word = s[i:j]
        i = j
        if word in ("OR", "AND", "NOT"):
            out.append((word,))
        elif word == "|":
            out.append(("OR",))
        elif word and word != "-":
            m = re.match(r"^(\w+):(.*)$", word)
            if m and m.group(2) and m.group(1).lower() not in ("http", "https", "doi", "urn", "pmid", "arxiv"):
                _problem(problems, "field", _("archive doesn't know “{field}:”, so it looks for the words instead.", field=m.group(1)))
            out.append(("term", None, word, False))
    return out


class _Parser:
    def __init__(self, toks: list, problems: list):
        self.toks, self.at, self.problems = toks, 0, problems

    def peek(self):
        return self.toks[self.at][0] if self.at < len(self.toks) else None

    def take(self):
        tok = self.toks[self.at]
        self.at += 1
        return tok

    def top(self):
        items = []
        while self.peek() is not None:
            if self.peek() == ")":
                self.take()
                _problem(self.problems, "close", _("There's a closing bracket with no opening one; it was left out."))
                continue
            got = self.either()
            if got is not None:
                items.append(got)
        return _join("and", items)

    def either(self):
        items = []
        first = self.both()
        if first is None and self.peek() == "OR":
            _problem(self.problems, "or", _("OR needs words on both sides."))
        if first is not None:
            items.append(first)
        while self.peek() == "OR":
            self.take()
            nxt = self.both()
            if nxt is None:
                _problem(self.problems, "or", _("OR needs words on both sides."))
            else:
                items.append(nxt)
        return _join("or", items)

    def both(self):
        items = []
        while self.peek() not in (None, "OR", ")"):
            if self.peek() == "AND":
                self.take()
                if self.peek() in (None, "OR", ")") or not items:
                    _problem(self.problems, "and", _("AND needs words on both sides."))
                continue
            got = self.unary()
            if got is not None:
                items.append(got)
        return _join("and", items)

    def unary(self):
        if self.peek() == "NOT":
            self.take()
            if self.peek() in (None, "OR", ")", "AND"):
                _problem(self.problems, "not", _("NOT (or -) needs something after it."))
                return None
            got = self.unary()
            return None if got is None else {"op": "not", "item": got}
        if self.peek() == "(":
            self.take()
            got = self.either()
            if self.peek() == ")":
                self.take()
            else:
                _problem(self.problems, "open", _("A bracket was opened and not closed."))
            if got is None:
                _problem(self.problems, "empty", _("There's an empty pair of brackets."))
            return got
        tok = self.take()
        if tok[0] != "term":
            return None
        return {"op": "term", "field": tok[1], "value": tok[2], "quoted": tok[3]}


def _join(op: str, items: list):
    items = [x for x in items if x is not None]
    if not items:
        return None
    if len(items) == 1:
        return items[0]
    flat = []
    for x in items:
        flat.extend(x["items"] if x.get("op") == op else [x])
    return {"op": op, "items": flat}


def parse(q: str) -> tuple[dict | None, list[dict]]:
    """(the tree, or None for an empty search; the problems found, in plain words)."""
    problems: list = []
    toks = tokens(q, problems)
    tree = _Parser(toks, problems).top()
    if tree is not None:
        _check(tree, problems)
    return tree, problems


def problems(q: str) -> list[dict]:
    return parse(q)[1]


# Each field's value -----------------------------------------------------------------------------------

_CMP = re.compile(r"^(>=|<=|>|<|=)?\s*(.*)$")


def number_range(value: str) -> tuple[float, float] | None:
    """year:/cited: values as (from, to), both ends included; None when it isn't one."""
    v = str(value or "").strip()
    m = re.match(r"^(\d+)?\s*(?:\.\.|–|-)\s*(\d+)?$", v)
    if m and (m.group(1) or m.group(2)):
        lo = int(m.group(1)) if m.group(1) else float("-inf")
        hi = int(m.group(2)) if m.group(2) else float("inf")
        return (lo, hi)
    m = _CMP.match(v)
    if not m or not re.match(r"^\d+$", m.group(2) or ""):
        return None
    x, op = int(m.group(2)), m.group(1) or "="
    return {"=": (x, x), ">": (x + 1, float("inf")), ">=": (x, float("inf")), "<": (float("-inf"), x - 1),
            "<=": (float("-inf"), x)}[op]


_DATE = r"\d{4}(?:-\d{2}(?:-\d{2})?)?"


def date_range(value: str) -> tuple[str, str, str, str] | None:
    """added: values as (op_lo, lo, op_hi, hi): dates as written ("2026", "2026-03", "2026-03-01"),
    compared with that much of the date added."""
    v = str(value or "").strip()
    m = re.match(rf"^({_DATE})?\.\.({_DATE})?$", v)
    if m and (m.group(1) or m.group(2)):
        return (">=", m.group(1) or "", "<=", m.group(2) or "")
    m = re.match(rf"^(>=|<=|>|<|=)?({_DATE})$", v)
    if not m:
        return None
    op, d = m.group(1) or "=", m.group(2)
    if op == "=":
        return (">=", d, "<=", d)
    if op in (">", ">="):
        return (op, d, "", "")
    return ("", "", op, d)


def _check(node: dict, problems: list) -> None:
    """Problems with the fields' values (each is still searched for what it can be)."""
    op = node.get("op")
    if op in ("and", "or"):
        for x in node["items"]:
            _check(x, problems)
        return
    if op == "not":
        _check(node["item"], problems)
        return
    f, v = node.get("field"), str(node.get("value") or "")
    if f in ("year", "cited") and number_range(v) is None:
        _problem(problems, f, _("{field}: wants a number, a range (2019..2022) or a comparison (>2015).", field=f))
    elif f == "added" and date_range(v) is None:
        _problem(problems, "added", _("added: wants a date like 2026-01-01, a month (2026-03), a range (2026-01-01..2026-06-30) or a comparison (>2026-01-01)."))
    elif f == "has" and v.lower() not in HAS:
        _problem(problems, "has", _("has: can be {list}.", list=", ".join(HAS)))
    elif f == "is" and v.lower() not in IS:
        _problem(problems, "is", _("is: can be {list}.", list=", ".join(IS)))
    elif f == "in" and v.lower() != "pdf":
        _problem(problems, "in", _("in: can only be pdf (the words only in the PDFs' text)."))
    elif f and not v.strip():
        _problem(problems, "blank", _("{field}: needs something after it.", field=f))


# Writing a tree back as words (the builder's string) ----------------------------------------------------

def _quote(v: str) -> str:
    v = str(v or "")
    plain = (v and not re.search(r'[\s()"]', v) and v not in ("OR", "AND", "NOT", "|") and not v.startswith("-")
             and not (re.match(r"^(\w+):", v) and re.match(r"^(\w+):", v).group(1).lower() in FIELDS))
    return v if plain else f'"{v}"'


def to_text(node: dict | None, top: bool = True) -> str:
    """A tree written as a search (the shortest form that reads back as the same tree)."""
    if node is None:
        return ""
    op = node.get("op")
    if op == "term":
        f, v = node.get("field"), str(node.get("value") or "")
        if f:
            return f'{f}:"{v}"' if node.get("quoted") or not v or re.search(r'[\s()"]', v) else f"{f}:{v}"
        return f'"{v}"' if node.get("quoted") else _quote(v)
    if op == "not":
        inner = node["item"]
        text = to_text(inner, False)
        return f"-({text})" if inner.get("op") == "and" else f"-{text}"
    parts = [to_text(x, False) for x in node["items"]]
    if op == "and":
        return " ".join(parts)
    text = " OR ".join(parts)
    return text if top else f"({text})"


# Positive words (for "found" and the PDFs' snippets) -----------------------------------------------------

def positive(node: dict | None, neg: bool = False, out: dict | None = None) -> dict:
    """The words, phrases and author names the search looks for (not those after NOT), as the
    index's older parse_query gave them, and in:pdf."""
    out = out if out is not None else {"words": [], "phrases": [], "authors": [], "keys": [], "pdf_only": False}
    if node is None:
        return out
    op = node.get("op")
    if op in ("and", "or"):
        for x in node["items"]:
            positive(x, neg, out)
    elif op == "not":
        positive(node["item"], not neg, out)
    else:
        f, v = node.get("field"), node.get("value") or ""
        if f == "in" and str(v).lower() == "pdf":
            out["pdf_only"] = True
        elif neg:
            pass
        elif f is None:
            (out["phrases"] if node.get("quoted") else out["words"]).append(v)
        elif f == "author":
            out["authors"].append(v)
        elif f == "key":
            out["keys"].append(v)
    return out


def needs(node: dict | None) -> set:
    """The facts a tree asks the app for ("retracted", "published", "cited")."""
    if node is None:
        return set()
    op = node.get("op")
    if op in ("and", "or"):
        return set().union(*(needs(x) for x in node["items"]))
    if op == "not":
        return needs(node["item"])
    f, v = node.get("field"), str(node.get("value") or "").lower()
    if f == "is" and v in ("retracted", "published"):
        return {v}
    if f == "cited":
        return {"cited"}
    return set()


# Into SQL (over the index's refs table) --------------------------------------------------------------------

# Chinese, Japanese and Korean are written without spaces, so SQLite's tokenizer would take a whole run
# ("量子计算机") as one word, and fold() drops these letters altogether. The index also keeps each run as
# its pairs of characters ("量子 子计 计算 算机") and its last character; a search's run becomes its pairs
# (one character: that character as a word's start), so any part of a run is found.
CJK = re.compile("[\u3040-\u30ff\u31f0-\u31ff\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff\uac00-\ud7af\uff66-\uff9f]+")


def cjk_grams(text: str, query: bool = False) -> list[str]:
    """The pairs of characters of the text's CJK runs (as indexed: and each run's last character; as
    searched: a one-character run alone)."""
    out = []
    for run in CJK.findall(str(text or "")):
        if len(run) == 1:
            out.append(run)
            continue
        out += [run[i:i + 2] for i in range(len(run) - 1)]
        if not query:
            out.append(run[-1])
    return out


def _tok(text: str) -> list[str]:
    return [t for t in re.findall(r"\w+", fold(text)) if t] + cjk_grams(text, query=True)


def fts_term(word: str) -> str:
    return " ".join(f'"{t}"*' for t in _tok(word))


def fts_phrase(text: str) -> str:
    toks = _tok(text)
    return f'"{" ".join(toks)}"' if toks else ""


class Compiler:
    """A tree as a SQL condition over the index's refs table: compile(tree) -> (sql, args) or None
    (everything). ctx: {"folders": [{"id","name","parent"}], "labels": [{"id","name"}], "pdf_only": bool,
    "fulltext": bool (the PDFs' text is there to search)}."""

    def __init__(self, ctx: dict):
        self.ctx = ctx

    def compile(self, node):
        if node is None:
            return None
        op = node["op"]
        if op == "not":
            got = self.compile(node["item"])
            return None if got is None else (f"NOT ({got[0]})", got[1])
        if op == "or":
            parts = [self.compile(x) for x in node["items"]]
            if any(p is None for p in parts):
                return None
            return ("(" + " OR ".join(p[0] for p in parts) + ")", [a for p in parts for a in p[1]])
        if op == "and":
            # (plain words side by side are one match, as searches always were: all of them in the
            # details, or all of them on one page of a PDF)
            plain = [x for x in node["items"] if x["op"] == "term" and x.get("field") is None]
            rest = [x for x in node["items"] if not (x["op"] == "term" and x.get("field") is None)]
            parts = [self._text(plain)] if plain else []
            parts += [self.compile(x) for x in rest]
            parts = [p for p in parts if p is not None]
            if not parts:
                return None
            return ("(" + " AND ".join(p[0] for p in parts) + ")", [a for p in parts for a in p[1]])
        if node.get("field") is None:
            return self._text([node])
        return self._field(node)

    def _text(self, terms: list):
        exprs = [fts_phrase(t["value"]) if t.get("quoted") else fts_term(t["value"]) for t in terms]
        exprs = [e for e in exprs if e]
        if not exprs:
            return None
        expr = " AND ".join(exprs)
        pdf = "id IN (SELECT ref FROM ref_files WHERE sha IN (SELECT sha FROM fulltext WHERE fulltext MATCH ?))"
        if self.ctx.get("pdf_only"):
            return (pdf, [expr])
        details = "rowid IN (SELECT rowid FROM search WHERE search MATCH ?)"
        if not self.ctx.get("fulltext", True):
            return (details, [expr])
        return (f"({details} OR {pdf})", [expr, expr])

    def _field(self, node: dict):
        f, v = node["field"], str(node.get("value") or "").strip()
        low = fold(v)
        if f in TEXT_FIELDS:
            e = fts_phrase(v) if node.get("quoted") and " " in v.strip() else fts_term(v)
            if not e:
                return None
            if f == "author" and node.get("quoted"):
                e = fts_term(v)
            return ("rowid IN (SELECT rowid FROM search WHERE search MATCH ?)", [f"{TEXT_FIELDS[f]} : ({e})"])
        if f == "label":
            ids = [lb["id"] for lb in self.ctx.get("labels") or [] if fold(lb.get("name")) == low or fold(lb.get("name")).startswith(low)]
            return (f"id IN (SELECT ref FROM ref_labels WHERE label IN ({','.join('?' * len(ids)) or 'NULL'}))", ids)
        if f == "folder":
            folders = self.ctx.get("folders") or []
            hit = {x["id"] for x in folders if fold(x.get("name")) == low or fold(x.get("name")).startswith(low) or x.get("id") == v}
            kids: dict = {}
            for x in folders:
                kids.setdefault(x.get("parent"), []).append(x["id"])
            todo = list(hit)
            while todo:
                for k in kids.get(todo.pop(), []):
                    if k not in hit:
                        hit.add(k)
                        todo.append(k)
            ids = sorted(hit)
            return (f"id IN (SELECT ref FROM ref_folders WHERE folder IN ({','.join('?' * len(ids)) or 'NULL'}))", ids)
        if f == "type":
            t = TYPE_WORDS.get(low, low)
            return ("(type = ? OR type LIKE ?)", [t, f"{t}-%"])
        if f == "doi":
            d = re.sub(r"^(https?://(dx\.)?doi\.org/|doi:)", "", low)
            return ("(lower(doi) = ? OR lower(doi) LIKE ?)", [d, d.replace("%", "") + "%"]) if d else None
        if f == "year":
            r = number_range(v)
            if r is None:
                return None
            return self._between("year", r)
        if f == "cited":
            r = number_range(v)
            if r is None:
                return None
            inner = self._between("n", r)
            return (f"id IN (SELECT id FROM fact_cited WHERE {inner[0]})", inner[1])
        if f == "added":
            r = date_range(v)
            if r is None:
                return None
            op_lo, lo, op_hi, hi = r
            conds, args = ["added IS NOT NULL"], []
            if lo:
                conds.append(f"substr(added, 1, {len(lo)}) {op_lo} ?")
                args.append(lo)
            if hi:
                conds.append(f"substr(added, 1, {len(hi)}) {op_hi} ?")
                args.append(hi)
            return ("(" + " AND ".join(conds) + ")", args)
        if f == "has":
            sql = {"pdf": "pdf = 1", "notes": "notes > 0", "doi": "(doi IS NOT NULL AND doi != '')", "labels": "labels != '[]'",
                   "folders": "folders != '[]'"}.get(low)
            return (sql, []) if sql else None
        if f == "is":
            if low in ("retracted", "published"):
                return (f"id IN (SELECT id FROM fact_{low})", [])
            if low == "preprint":
                dois = " OR ".join("lower(doi) LIKE ?" for _p in PREPRINT_DOIS)
                words = " OR ".join("lower(journal) LIKE ?" for _w in PREPRINT_WORDS)
                return (f"(type = 'posted-content' OR {dois} OR {words})", [p + "%" for p in PREPRINT_DOIS] + [f"%{w}%" for w in PREPRINT_WORDS])
            sql = {"unread": "read = 0", "read": "read = 1", "starred": "starred = 1"}.get(low)
            return (sql, []) if sql else None
        if f == "in":
            return None
        return self._text([{**node, "field": None}])

    @staticmethod
    def _between(col: str, r: tuple):
        lo, hi = r
        if lo == float("-inf") and hi == float("inf"):
            return (f"{col} IS NOT NULL", [])
        if lo == float("-inf"):
            return (f"{col} <= ?", [hi])
        if hi == float("inf"):
            return (f"{col} >= ?", [lo])
        return (f"{col} BETWEEN ? AND ?", [lo, hi])
