"""The index beside a library (SQLite): what the reference list shows, sorted and filtered, and
search over the details, notes, labels and (filled by the PDF reader) the PDFs' text. Made from the
library's files, so it is safe to delete; never synced.

    ix = Index(library)                       # <library>/../index.sqlite (archive's layout), else .git/archive/index.sqlite
    ix.refresh()                              # brought up to date with the files (only those changed are read)
    ix.refresh(["r7k2m9q4x1ab"])              # just these references
    ix.search("author:stamler year:2015-2020 drought", folder=None, label=None, limit=50)
    ix.list(view="all", sort="added", desc=True, query="")   # every row the list shows

Search: words match the title, authors, year, journal, abstract, notes, labels, keys and DOI (the
start of a word is enough: "polyp" finds polyploidy; accents don't matter); "quoted phrases";
author:name; year:2019 or year:2019-2022; label:name; in:pdf (the PDFs' text only); key:name.
Each result says where its words were found ("found": ["title", "notes", "pdf"…]).

Full text (schema 4): a PDF's text is kept by the file's SHA-256, so a PDF attached to several
references (or to several libraries' copies) is read once. archive's text reader (archive/fulltext.py)
fills it; prose only searches it.

    fulltext        (sha, page, text)          FTS5, one row a page (page 1 = the first)
    fulltext_keys   (row, sha)                 each fulltext row's file (the FTS table has no index of its own)
    fulltext_files  (sha, state, pages, chars, annots, error, read)
                                               what reading each file gave: state "text", "scan" (no
                                               text in it: a scanned paper; not read again), "failed"
                                               (couldn't be read; not read again until forget_text)
    ref_files       (ref, sha, attachment, name, role)   the references' PDFs (made from their files)

    ix.texts_wanted()                     the PDFs (sha) attached to references and not read yet
    ix.set_text(sha, pages, state="text") a PDF's text, page by page
    ix.text_state(sha) / ix.text_counts() / ix.forget_text(sha)
    ix.pdf_hits(query, ref_ids)           {ref id: [{"sha", "page", "snippet"}]} where a search's words are
                                          in the PDFs (the snippet's matched words between \x01 and \x02)

Search looks in the PDFs' text for every word, and only there with in:pdf; rows found there carry
"pdf_hit": {"sha", "page", "snippet"} (the first page, for the first 200 such rows).
"""
from __future__ import annotations

import json
import os
import re
import sqlite3
import threading
import unicodedata

from . import format as fmt

SCHEMA = 4
COLUMNS = ("title", "authors", "year", "journal", "abstract", "notes", "labels", "keys", "other")
SORTS = {"added": "added", "year": "year", "title": "title COLLATE NOCASE", "authors": "authors COLLATE NOCASE",
         "journal": "journal COLLATE NOCASE", "modified": "modified", "key": "key COLLATE NOCASE"}
RECENT_DAYS = 30
TEXT_STATES = ("text", "scan", "failed")
HIT_ROWS = 200       # rows of a search whose first PDF hit (page and snippet) is found
SNIP_A, SNIP_B = "\x01", "\x02"   # around a snippet's matched words


def fold(s) -> str:
    """Text as compared: lower case, accents taken off."""
    s = unicodedata.normalize("NFKD", str(s or "")).encode("ascii", "ignore").decode()
    return s.lower()


def default_path(library) -> str:
    parent = os.path.dirname(library.path)
    if os.path.basename(library.path) == "repo":
        return os.path.join(parent, "index.sqlite")
    return os.path.join(library.path, ".git", "archive", "index.sqlite")


def parse_query(q: str) -> dict:
    """A search box's words: {"words", "phrases", "authors", "years": (from, to) | None, "labels",
    "keys", "pdf_only"}."""
    out = {"words": [], "phrases": [], "authors": [], "years": None, "labels": [], "keys": [], "pdf_only": False}
    for m in re.finditer(r'(\w+):"([^"]*)"|(\w+):(\S+)|"([^"]*)"|(\S+)', q or ""):
        field, value = (m.group(1), m.group(2)) if m.group(1) else (m.group(3), m.group(4)) if m.group(3) else (None, None)
        if field:
            f = field.lower()
            if f == "author":
                out["authors"].append(value)
            elif f == "year":
                ym = re.match(r"^(\d{4})?\s*(?:-|–|\.\.)\s*(\d{4})?$", value)
                if ym and (ym.group(1) or ym.group(2)):
                    out["years"] = (int(ym.group(1) or 0), int(ym.group(2) or 9999))
                elif re.match(r"^\d{4}$", value):
                    out["years"] = (int(value), int(value))
            elif f == "label":
                out["labels"].append(value)
            elif f == "key":
                out["keys"].append(value)
            elif f == "in" and value.lower() == "pdf":
                out["pdf_only"] = True
            else:
                out["words"].append(f"{field}:{value}")
        elif m.group(5) is not None:
            if m.group(5).strip():
                out["phrases"].append(m.group(5))
        else:
            out["words"].append(m.group(6))
    return out


def _tokens(text: str) -> list[str]:
    return [t for t in re.findall(r"\w+", fold(text)) if t]


def _fts_term(word: str) -> str:
    toks = _tokens(word)
    return " ".join(f'"{t}"*' for t in toks)


class Index:
    def __init__(self, library, path: str | None = None):
        self.library = library
        self.path = path or default_path(library)
        os.makedirs(os.path.dirname(self.path), exist_ok=True)
        self._lock = threading.RLock()
        self.db = sqlite3.connect(self.path, check_same_thread=False, timeout=15)
        self.db.row_factory = sqlite3.Row
        try:
            self.db.execute("PRAGMA journal_mode=WAL")
        except sqlite3.DatabaseError:
            pass
        self._setup()

    def close(self) -> None:
        with self._lock:
            self.db.close()

    # The tables --------------------------------------------------------------------------------

    def _setup(self) -> None:
        with self._lock, self.db:
            self.db.execute("CREATE TABLE IF NOT EXISTS meta (k TEXT PRIMARY KEY, v TEXT)")
            row = self.db.execute("SELECT v FROM meta WHERE k = 'schema'").fetchone()
            if row is None or int(row["v"]) != SCHEMA:
                for t in ("refs", "ref_folders", "ref_labels", "aliases", "search", "fulltext", "fulltext_keys", "fulltext_files", "ref_files"):
                    self.db.execute(f"DROP TABLE IF EXISTS {t}")
                self.db.execute("DELETE FROM meta")
            self.db.executescript("""
                CREATE TABLE IF NOT EXISTS refs (id TEXT PRIMARY KEY, key TEXT, title TEXT, authors TEXT, year INTEGER,
                    journal TEXT, type TEXT, doi TEXT, added TEXT, modified TEXT, deleted TEXT, pdf INTEGER, starred INTEGER,
                    read INTEGER, folders TEXT, labels TEXT, notes INTEGER, conflicts INTEGER, stamp TEXT);
                CREATE INDEX IF NOT EXISTS refs_key ON refs(key);
                CREATE INDEX IF NOT EXISTS refs_added ON refs(added);
                CREATE TABLE IF NOT EXISTS ref_folders (ref TEXT, folder TEXT);
                CREATE INDEX IF NOT EXISTS ref_folders_f ON ref_folders(folder);
                CREATE INDEX IF NOT EXISTS ref_folders_r ON ref_folders(ref);
                CREATE TABLE IF NOT EXISTS ref_labels (ref TEXT, label TEXT);
                CREATE INDEX IF NOT EXISTS ref_labels_l ON ref_labels(label);
                CREATE INDEX IF NOT EXISTS ref_labels_r ON ref_labels(ref);
                CREATE TABLE IF NOT EXISTS aliases (alias TEXT, ref TEXT);
                CREATE INDEX IF NOT EXISTS aliases_a ON aliases(alias);
                CREATE INDEX IF NOT EXISTS aliases_r ON aliases(ref);
                CREATE TABLE IF NOT EXISTS fulltext_keys (row INTEGER PRIMARY KEY, sha TEXT);
                CREATE INDEX IF NOT EXISTS fulltext_keys_sha ON fulltext_keys(sha);
                CREATE TABLE IF NOT EXISTS fulltext_files (sha TEXT PRIMARY KEY, state TEXT, pages INTEGER, chars INTEGER,
                    annots INTEGER, error TEXT, read TEXT);
                CREATE TABLE IF NOT EXISTS ref_files (ref TEXT, sha TEXT, attachment TEXT, name TEXT, role TEXT);
                CREATE INDEX IF NOT EXISTS ref_files_r ON ref_files(ref);
                CREATE INDEX IF NOT EXISTS ref_files_s ON ref_files(sha);
            """)
            self.db.execute("CREATE VIRTUAL TABLE IF NOT EXISTS search USING fts5(id UNINDEXED, title, authors, year, journal, "
                            "abstract, notes, labels, keys, other, tokenize = 'unicode61 remove_diacritics 2')")
            self.db.execute("CREATE VIRTUAL TABLE IF NOT EXISTS fulltext USING fts5(sha UNINDEXED, page UNINDEXED, text, "
                            "tokenize = 'unicode61 remove_diacritics 2')")
            self.db.execute("INSERT OR REPLACE INTO meta (k, v) VALUES ('schema', ?)", (str(SCHEMA),))

    # Bringing it up to date ------------------------------------------------------------------------

    def _stamps(self) -> dict:
        """{id: "mtime_ns:size"} of every reference file."""
        out = {}
        root = os.path.join(self.library.path, "refs")
        try:
            buckets = list(os.scandir(root))
        except OSError:
            return out
        for b in buckets:
            if not b.is_dir():
                continue
            for e in os.scandir(b.path):
                if e.name.endswith(".json") and fmt.ID_RE.match(e.name[:-5]):
                    st = e.stat()
                    out[e.name[:-5]] = f"{st.st_mtime_ns}:{st.st_size}"
        return out

    def _label_names(self) -> dict:
        return {lb["id"]: lb.get("name", "") for lb in self.library.labels()}

    def refresh(self, changed_ids=None) -> dict:
        """The index brought up to date with the files: every file whose stamp changed (or only
        these ids). {"changed", "removed"} counts."""
        with self._lock:
            labels = self._label_names()
            labels_stamp = json.dumps(labels, sort_keys=True)
            row = self.db.execute("SELECT v FROM meta WHERE k = 'labels'").fetchone()
            relabel = row is None or row["v"] != labels_stamp
            if changed_ids is None:
                stamps = self._stamps()
                known = {r["id"]: r["stamp"] for r in self.db.execute("SELECT id, stamp FROM refs")}
                todo = [i for i, s in stamps.items() if known.get(i) != s]
                gone = [i for i in known if i not in stamps]
            else:
                todo, gone = [], []
                for i in changed_ids:
                    p = os.path.join(self.library.path, *fmt.ref_path(i).split("/"))
                    (todo if os.path.exists(p) else gone).append(i)
                stamps = None
            with self.db:
                for i in gone:
                    self._drop(i)
                # (the files read on several threads: opening each is most of the time, and macOS's
                # file checks make a first open slow; 20,000 references: about 20 s on one, 5 on eight)
                if len(todo) > 200:
                    from concurrent.futures import ThreadPoolExecutor
                    with ThreadPoolExecutor(8) as pool:
                        got = dict(zip(todo, pool.map(self.library.get, todo)))
                else:
                    got = None
                for i in todo:
                    ref = got[i] if got is not None else self.library.get(i)
                    if ref is None:
                        self._drop(i)
                        continue
                    if stamps is None:
                        try:
                            st = os.stat(os.path.join(self.library.path, *fmt.ref_path(i).split("/")))
                            stamp = f"{st.st_mtime_ns}:{st.st_size}"
                        except OSError:
                            stamp = ""
                    else:
                        stamp = stamps[i]
                    self._put(ref, labels, stamp)
                if relabel and (row is not None):
                    for r in self.db.execute("SELECT rowid, labels FROM refs WHERE labels != '[]'").fetchall():
                        names = " ".join(labels.get(x, "") for x in json.loads(r["labels"] or "[]"))
                        self.db.execute("UPDATE search SET labels = ? WHERE rowid = ?", (names, r["rowid"]))
                self.db.execute("INSERT OR REPLACE INTO meta (k, v) VALUES ('labels', ?)", (labels_stamp,))
            return {"changed": len(todo), "removed": len(gone)}

    def rebuild(self) -> dict:
        with self._lock, self.db:
            for t in ("refs", "ref_folders", "ref_labels", "aliases", "search", "ref_files"):
                self.db.execute(f"DELETE FROM {t}")
            self.db.execute("DELETE FROM meta WHERE k = 'labels'")
        return self.refresh()

    def _drop(self, i: str) -> None:
        # (the search table's row is the refs row's rowid: an FTS table has no index on id, and
        # finding a row there by id would read the whole table, for each reference changed)
        row = self.db.execute("SELECT rowid FROM refs WHERE id = ?", (i,)).fetchone()
        if row is None:
            return
        self.db.execute("DELETE FROM search WHERE rowid = ?", (row[0],))
        for t, col in (("refs", "id"), ("ref_folders", "ref"), ("ref_labels", "ref"), ("aliases", "ref"), ("ref_files", "ref")):
            self.db.execute(f"DELETE FROM {t} WHERE {col} = ?", (i,))

    def _put(self, ref: dict, labels: dict, stamp: str) -> None:
        i, csl = ref["id"], ref.get("csl") or {}
        self._drop(i)
        authors_all = []
        for role in ("author", "editor"):
            for a in csl.get(role) or []:
                if isinstance(a, dict):
                    authors_all.append(" ".join(str(a.get(k) or "") for k in ("given", "non-dropping-particle", "family", "literal")))
        year = fmt.year_of(csl)
        pdf = any(a.get("mime") == "application/pdf" for a in ref.get("attachments") or [])
        title = fmt.plain(csl.get("title"))
        journal = fmt.plain(csl.get("container-title") or csl.get("publisher") or "")
        cur = self.db.execute("INSERT INTO refs (id, key, title, authors, year, journal, type, doi, added, modified, deleted, pdf, starred, "
                        "read, folders, labels, notes, conflicts, stamp) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                        (i, ref.get("key"), title, fmt.authors_short(csl), year, journal, csl.get("type") or "",
                         str(csl.get("DOI") or ""), ref.get("added"), ref.get("modified"), ref.get("deleted"), int(pdf),
                         int(bool((ref.get("flags") or {}).get("starred"))), int(bool((ref.get("flags") or {}).get("read"))),
                         json.dumps(ref.get("folders") or []), json.dumps(ref.get("labels") or []), len(ref.get("notes") or []),
                         len(ref.get("conflicts") or []), stamp))
        self.db.executemany("INSERT INTO ref_folders (ref, folder) VALUES (?, ?)", [(i, f) for f in ref.get("folders") or []])
        self.db.executemany("INSERT INTO ref_labels (ref, label) VALUES (?, ?)", [(i, lb) for lb in ref.get("labels") or []])
        self.db.executemany("INSERT INTO aliases (alias, ref) VALUES (?, ?)",
                            [(k, i) for k in [ref.get("key"), *(ref.get("aliases") or [])] if k])
        self.db.executemany("INSERT INTO ref_files (ref, sha, attachment, name, role) VALUES (?, ?, ?, ?, ?)",
                            [(i, a["sha256"], a.get("id"), a.get("name") or "", a.get("role") or "")
                             for a in ref.get("attachments") or [] if a.get("mime") == "application/pdf" and fmt.SHA_RE.match(str(a.get("sha256") or ""))])
        other = " ".join(str(csl.get(k) or "") for k in ("DOI", "PMID", "PMCID", "ISBN", "volume", "page", "publisher",
                                                          "container-title-short", "keyword"))
        self.db.execute("INSERT INTO search (rowid, id, title, authors, year, journal, abstract, notes, labels, keys, other) "
                        "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                        (cur.lastrowid, i, title, " ".join(authors_all), str(year or ""), journal, fmt.plain(csl.get("abstract")),
                         " ".join(str(n.get("text") or "") for n in ref.get("notes") or []),
                         " ".join(labels.get(x, "") for x in ref.get("labels") or []),
                         " ".join([ref.get("key") or "", *(ref.get("aliases") or [])]), other))

    # Full text (archive's text reader fills it) -----------------------------------------------------

    def _drop_text(self, sha: str) -> None:
        old = [r[0] for r in self.db.execute("SELECT row FROM fulltext_keys WHERE sha = ?", (sha,))]
        for k in range(0, len(old), 500):
            chunk = old[k:k + 500]
            marks = ",".join("?" * len(chunk))
            self.db.execute(f"DELETE FROM fulltext WHERE rowid IN ({marks})", chunk)
            self.db.execute(f"DELETE FROM fulltext_keys WHERE row IN ({marks})", chunk)
        self.db.execute("DELETE FROM fulltext_files WHERE sha = ?", (sha,))

    def set_text(self, sha: str, pages: list[str], state: str = "text", error: str = "", annots: int = 0) -> None:
        """A PDF's text, page by page (pages[0] is page 1), and what reading it gave (state: "text",
        "scan": no text to speak of, "failed": it couldn't be read). Either way it isn't read again."""
        if state not in TEXT_STATES:
            raise ValueError(f"not a state: {state}")
        import datetime as dt
        when = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        pages = [str(t or "") for t in pages or []]
        with self._lock, self.db:
            self._drop_text(sha)
            for n, t in enumerate(pages):
                if t.strip():
                    cur = self.db.execute("INSERT INTO fulltext (sha, page, text) VALUES (?, ?, ?)", (sha, n + 1, t))
                    self.db.execute("INSERT INTO fulltext_keys (row, sha) VALUES (?, ?)", (cur.lastrowid, sha))
            self.db.execute("INSERT INTO fulltext_files (sha, state, pages, chars, annots, error, read) VALUES (?, ?, ?, ?, ?, ?, ?)",
                            (sha, state, len(pages), sum(len(t.strip()) for t in pages), int(annots or 0), error or "", when))

    def forget_text(self, sha: str) -> None:
        """A PDF's text taken out, so it is read again (Try Again on one that failed)."""
        with self._lock, self.db:
            self._drop_text(sha)

    def text_state(self, sha: str) -> dict | None:
        """What reading a PDF gave: {"state", "pages", "chars", "annots", "error", "read"}, or None (not read yet)."""
        with self._lock:
            r = self.db.execute("SELECT * FROM fulltext_files WHERE sha = ?", (sha,)).fetchone()
            return {k: r[k] for k in ("state", "pages", "chars", "annots", "error", "read")} if r else None

    def texts_wanted(self, limit: int | None = None) -> list[str]:
        """The PDFs attached to references (not in the Trash first) whose text hasn't been read."""
        with self._lock:
            sql = ("SELECT f.sha, MIN(r.deleted IS NOT NULL) AS trashed, MAX(r.added) AS added FROM ref_files f JOIN refs r ON r.id = f.ref "
                   "WHERE f.sha NOT IN (SELECT sha FROM fulltext_files) GROUP BY f.sha ORDER BY trashed, added DESC"
                   + (f" LIMIT {int(limit)}" if limit else ""))
            return [r[0] for r in self.db.execute(sql)]

    def text_counts(self) -> dict:
        """How many PDFs there are and how many have been read: {"pdfs", "text", "scan", "failed", "waiting"}."""
        with self._lock:
            pdfs = self.db.execute("SELECT COUNT(DISTINCT sha) FROM ref_files").fetchone()[0]
            got = dict(self.db.execute("SELECT state, COUNT(*) FROM fulltext_files WHERE sha IN (SELECT sha FROM ref_files) GROUP BY state").fetchall())
        out = {"pdfs": pdfs, **{s: int(got.get(s, 0)) for s in TEXT_STATES}}
        out["waiting"] = max(0, pdfs - sum(out[s] for s in TEXT_STATES))
        return out

    def files_of(self, ref_id: str) -> list[dict]:
        """A reference's PDFs as the index knows them, with what reading each gave."""
        with self._lock:
            rows = self.db.execute("SELECT f.sha, f.attachment, f.name, f.role, t.state, t.pages, t.chars, t.annots, t.error "
                                   "FROM ref_files f LEFT JOIN fulltext_files t ON t.sha = f.sha WHERE f.ref = ?", (ref_id,)).fetchall()
            return [dict(r) for r in rows]

    def _text_expr(self, query: str) -> str | None:
        parsed = parse_query(query)
        terms = [_fts_term(w) for w in parsed["words"]] + [f'"{" ".join(_tokens(p))}"' for p in parsed["phrases"] if _tokens(p)]
        terms = [t for t in terms if t and t != '""']
        return " AND ".join(terms) if terms else None

    def _hits(self, expr: str, shas: list[str], per_sha: int = 3) -> dict:
        """{sha: [{"page", "snippet"}]} (pages in order) for these files."""
        out: dict = {}
        for k in range(0, len(shas), 400):
            chunk = shas[k:k + 400]
            sql = (f"SELECT sha, page, snippet(fulltext, 2, ?, ?, '…', 12) AS snip FROM fulltext WHERE fulltext MATCH ? "
                   f"AND sha IN ({','.join('?' * len(chunk))})")
            try:
                rows = self.db.execute(sql, (SNIP_A, SNIP_B, expr, *chunk)).fetchall()
            except sqlite3.OperationalError:
                return out
            for r in rows:
                out.setdefault(r["sha"], []).append({"page": int(r["page"]), "snippet": r["snip"]})
        for sha in out:
            out[sha] = sorted(out[sha], key=lambda h: h["page"])[:per_sha]
        return out

    def pdf_hits(self, query: str, ref_ids: list[str], per_file: int = 3) -> dict:
        """Where a search's words are in these references' PDFs: {ref id: [{"sha", "attachment",
        "name", "page", "snippet"}]} (each file's first pages with them, the main file first)."""
        expr = self._text_expr(query)
        if not expr or not ref_ids:
            return {}
        with self._lock:
            return self._pdf_hits_expr(expr, list(ref_ids), per_file)

    def _pdf_hits_expr(self, expr: str, ref_ids: list[str], per_file: int = 3) -> dict:
        files = []
        for k in range(0, len(ref_ids), 400):
            chunk = ref_ids[k:k + 400]
            files += [dict(r) for r in self.db.execute(
                f"SELECT ref, sha, attachment, name, role FROM ref_files WHERE ref IN ({','.join('?' * len(chunk))})", chunk)]
        hits = self._hits(expr, sorted({f["sha"] for f in files}), per_file)
        out: dict = {}
        for f in sorted(files, key=lambda f: (f["role"] != "main", f["name"])):
            for hit in hits.get(f["sha"], []):
                out.setdefault(f["ref"], []).append({"sha": f["sha"], "attachment": f["attachment"], "name": f["name"], **hit})
        return out

    # (what the reader called these before schema 4: a reference's attachment by id or by sha)
    def _sha_for(self, ref_id: str, attachment: str) -> str:
        if fmt.SHA_RE.match(str(attachment or "")):
            return attachment
        row = self.db.execute("SELECT sha FROM ref_files WHERE ref = ? AND attachment = ?", (ref_id, attachment)).fetchone()
        if row is None:
            raise KeyError(f"no PDF {attachment} on {ref_id}")
        return row[0]

    def set_fulltext(self, ref_id: str, attachment: str, pages: list[str]) -> None:
        """A PDF's text (attachment: its id or its sha), as set_text."""
        with self._lock, self.db:
            sha = self._sha_for(ref_id, attachment)
            if self.db.execute("SELECT 1 FROM ref_files WHERE ref = ? AND sha = ?", (ref_id, sha)).fetchone() is None:
                self.db.execute("INSERT INTO ref_files (ref, sha, attachment, name, role) VALUES (?, ?, ?, '', '')", (ref_id, sha, attachment))
        self.set_text(sha, pages)

    def has_fulltext(self, ref_id: str, attachment: str) -> bool:
        with self._lock:
            try:
                sha = self._sha_for(ref_id, attachment)
            except KeyError:
                return False
            return self.db.execute("SELECT 1 FROM fulltext_files WHERE sha = ?", (sha,)).fetchone() is not None

    # Asking it ------------------------------------------------------------------------------------

    def by_key(self, key: str) -> str | None:
        """The id of the reference with this key (or alias): its own key first."""
        with self._lock:
            row = self.db.execute("SELECT id FROM refs WHERE key = ? LIMIT 1", (key,)).fetchone()
            if row is None:
                row = self.db.execute("SELECT ref AS id FROM aliases WHERE alias = ? LIMIT 1", (key,)).fetchone()
            return row["id"] if row else None

    def count(self, deleted: bool = False) -> int:
        with self._lock:
            return self.db.execute(f"SELECT COUNT(*) FROM refs WHERE deleted IS {'NOT ' if deleted else ''}NULL").fetchone()[0]

    def brief(self) -> list[dict]:
        """Every reference not in the Trash as {"id", "title", "authors", "year", "journal", "type", "doi",
        "modified"}: quick at 20,000 (no folders, labels or search), for checks over the whole library."""
        with self._lock:
            return [dict(r) for r in self.db.execute(
                "SELECT id, title, authors, year, journal, type, doi, modified FROM refs WHERE deleted IS NULL")]

    def counts(self) -> dict:
        """How many references each view and folder and label has (what the left pane shows)."""
        import datetime as dt
        since = (dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=RECENT_DAYS)).strftime("%Y-%m-%dT%H:%M:%SZ")
        with self._lock:
            q = lambda sql, *a: self.db.execute(sql, a).fetchone()[0]   # noqa: E731
            out = {"all": q("SELECT COUNT(*) FROM refs WHERE deleted IS NULL"),
                   "recent": q("SELECT COUNT(*) FROM refs WHERE deleted IS NULL AND added >= ?", since),
                   "unfiled": q("SELECT COUNT(*) FROM refs WHERE deleted IS NULL AND folders = '[]'"),
                   "starred": q("SELECT COUNT(*) FROM refs WHERE deleted IS NULL AND starred = 1"),
                   "trash": q("SELECT COUNT(*) FROM refs WHERE deleted IS NOT NULL"),
                   "conflicts": q("SELECT COUNT(*) FROM refs WHERE deleted IS NULL AND conflicts > 0"),
                   "folders": {r[0]: r[1] for r in self.db.execute(
                       "SELECT folder, COUNT(*) FROM ref_folders JOIN refs ON refs.id = ref_folders.ref WHERE refs.deleted IS NULL GROUP BY folder")},
                   "labels": {r[0]: r[1] for r in self.db.execute(
                       "SELECT label, COUNT(*) FROM ref_labels JOIN refs ON refs.id = ref_labels.ref WHERE refs.deleted IS NULL GROUP BY label")}}
        return out

    def _match_ids(self, parsed: dict) -> tuple[set | None, set]:
        """The ids the words match (None: no words to match), and those matched in PDFs' text."""
        terms = [_fts_term(w) for w in parsed["words"]] + [f'"{" ".join(_tokens(p))}"' for p in parsed["phrases"] if _tokens(p)]
        terms = [t for t in terms if t and t != '""']
        authors = [_fts_term(a) for a in parsed["authors"] if _tokens(a)]
        keys = [_fts_term(k) for k in parsed["keys"] if _tokens(k)]
        in_pdf: set = set()
        if not terms and not authors and not keys:
            return None, in_pdf
        ids = None
        if terms:
            expr = " AND ".join(terms)
            if not parsed["pdf_only"]:
                ids = {r[0] for r in self.db.execute("SELECT id FROM search WHERE search MATCH ?", (expr,))}
            try:
                in_pdf = {r[0] for r in self.db.execute("SELECT DISTINCT ref FROM ref_files WHERE sha IN "
                                                        "(SELECT sha FROM fulltext WHERE fulltext MATCH ?)", (expr,))}
            except sqlite3.OperationalError:
                in_pdf = set()
            ids = in_pdf if parsed["pdf_only"] else (ids | in_pdf)
        for col, ts in (("authors", authors), ("keys", keys)):
            if ts:
                got = {r[0] for r in self.db.execute("SELECT id FROM search WHERE search MATCH ?",
                                                     (" AND ".join(f"{col} : ({t})" for t in ts),))}
                ids = got if ids is None else ids & got
        return ids, in_pdf

    def list(self, view: str = "all", folder: str | None = None, label: str | None = None, sort: str = "added",
             desc: bool = True, query: str = "", limit: int | None = None) -> list[dict]:
        """The rows the list shows: a view ("all", "recent", "unfiled", "starred", "trash",
        "conflicts"), optionally one folder's or label's references, matching the search words."""
        import datetime as dt
        parsed = parse_query(query)
        where, args = ["deleted IS NOT NULL" if view == "trash" else "deleted IS NULL"], []
        if view == "recent":
            where.append("added >= ?")
            args.append((dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=RECENT_DAYS)).strftime("%Y-%m-%dT%H:%M:%SZ"))
        elif view == "unfiled":
            where.append("folders = '[]'")
        elif view == "starred":
            where.append("starred = 1")
        elif view == "conflicts":
            where.append("conflicts > 0")
        if folder:
            where.append("id IN (SELECT ref FROM ref_folders WHERE folder = ?)")
            args.append(folder)
        if label:
            where.append("id IN (SELECT ref FROM ref_labels WHERE label = ?)")
            args.append(label)
        if parsed["years"]:
            where.append("year BETWEEN ? AND ?")
            args += list(parsed["years"])
        if parsed["labels"]:
            names = {fold(n) for n in parsed["labels"]}
            wanted = [lb["id"] for lb in self.library.labels() if fold(lb.get("name")) in names or any(fold(lb.get("name")).startswith(n) for n in names)]
            where.append(f"id IN (SELECT ref FROM ref_labels WHERE label IN ({','.join('?' * len(wanted)) or 'NULL'}))")
            args += wanted
        with self._lock:
            ids, in_pdf = self._match_ids(parsed)
            if ids is not None:
                self.db.execute("CREATE TEMP TABLE IF NOT EXISTS hits (id TEXT PRIMARY KEY)")
                self.db.execute("DELETE FROM hits")
                self.db.executemany("INSERT OR IGNORE INTO hits (id) VALUES (?)", [(i,) for i in ids])
                where.append("id IN (SELECT id FROM hits)")
            order = SORTS.get(sort, "added")
            sql = (f"SELECT * FROM refs WHERE {' AND '.join(where)} ORDER BY {order} {'DESC' if desc else 'ASC'}, id"
                   + (f" LIMIT {int(limit)}" if limit else ""))
            rows = [self._summary(r) for r in self.db.execute(sql, args)]
            if ids is not None and rows:
                self._where_found(rows, parsed, in_pdf)
        return rows

    def search(self, query: str, folder: str | None = None, label: str | None = None, limit: int = 50) -> list[dict]:
        """The references matching a search (best-first by when added), as summaries with "found"."""
        return self.list(view="all", folder=folder, label=label, query=query, limit=limit)

    @staticmethod
    def _summary(r) -> dict:
        return {"id": r["id"], "key": r["key"], "title": r["title"], "authors": r["authors"], "year": r["year"],
                "journal": r["journal"], "type": r["type"], "doi": r["doi"], "added": r["added"], "modified": r["modified"],
                "deleted": r["deleted"], "pdf": bool(r["pdf"]), "starred": bool(r["starred"]), "read": bool(r["read"]),
                "folders": json.loads(r["folders"] or "[]"), "labels": json.loads(r["labels"] or "[]"), "notes": r["notes"],
                "conflicts": r["conflicts"]}

    def _where_found(self, rows: list[dict], parsed: dict, in_pdf: set, most: int = 500) -> None:
        """Each row's "found": the columns its words were found in (for the first `most` rows)."""
        toks = [t for w in parsed["words"] + parsed["phrases"] for t in _tokens(w)]
        by_id = {r["id"]: r for r in rows[:most]}
        ids = list(by_id)
        for start in range(0, len(ids), 900):
            chunk = ids[start:start + 900]
            for s in self.db.execute(f"SELECT * FROM search WHERE rowid IN (SELECT rowid FROM refs WHERE id IN ({','.join('?' * len(chunk))}))", chunk):
                found = []
                for col in COLUMNS:
                    words = set(_tokens(s[col]))
                    if any(w.startswith(t) for t in toks for w in words):
                        found.append("details" if col == "other" else col)
                if parsed["authors"] and "authors" not in found:
                    found.append("authors")
                if s["id"] in in_pdf:
                    found.append("pdf")
                by_id[s["id"]]["found"] = found
        # The first page each of the first rows found in a PDF has the words on, and the words around them
        pdf_rows = [r["id"] for r in rows if r["id"] in in_pdf][:HIT_ROWS]
        expr = self._text_expr(" ".join([*parsed["words"], *(f'"{p}"' for p in parsed["phrases"])]))
        if pdf_rows and expr:
            row_of = {r["id"]: r for r in rows if r["id"] in in_pdf}
            for ref_id, hits in self._pdf_hits_expr(expr, pdf_rows, 1).items():
                if ref_id in row_of and hits:
                    row_of[ref_id]["pdf_hit"] = {k: hits[0][k] for k in ("sha", "page", "snippet")}
