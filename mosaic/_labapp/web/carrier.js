// The citation carrier, version 1, in JavaScript: the same as labapp/references/carrier.py, byte for
// byte (tests/data/carrier/ is the shared fixture set; tests/test_carrier.py runs both). The spec is
// in carrier.py's docstring and archive's docs/development.md.
//
//   link(citation)          -> "https://matthewwdavis.github.io/archive-web/c#v1=<payload>"
//   decode(url)             -> {id?, i: [items]} | null
//   partXml(data) / parsePart(xml)       the .docx's custom XML part (archiveCitations)
//   citationSdt(inner, n) / bibliographySdt(inner, n)   content controls as Word's XML
//   identityCsl(item, items)             what a library's matcher needs
//   fromZotero(code), paperpileCodes(url)
//   readXml(documentXml, relsXml), readFlat(flatXml), resolve(found, data)
//
// No DOM, no Node modules: it runs in Word's task pane, Google's sidebar and node --test alike.

export const VERSION = 1;
export const BASE = "https://matthewwdavis.github.io/archive-web/c";
export const NAMESPACE = "urn:archive:citations";
export const CITATION_TAG = "archive-citation";
export const BIBLIOGRAPHY_TAG = "archive-bibliography";
export const CITATION_TITLE = "archive citation";
export const BIBLIOGRAPHY_TITLE = "archive bibliography";
export const ITEM_FIELDS = ["k", "a", "lib", "doi", "pmid", "pmcid", "arxiv", "pp", "loc", "lb", "pre", "suf", "f"];
export const FORMS = ["author", "year", "text"];
export const MAX_ITEMS = 200;
export const MAX_FIELD = 2000;
const PAPERPILE = /^https?:\/\/paperpile\.com\/c\/([^/?#]+)\/([^?#/]+)\/?$/;
const LONE = /[\ud800-\udbff](?![\udc00-\udfff])|(?<![\ud800-\udbff])[\udc00-\udfff]/g;

// Canonical JSON ------------------------------------------------------------------------------------

const isObj = (v) => v !== null && typeof v === "object" && !Array.isArray(v);
const nfc = (s) => String(s).replace(LONE, "�").normalize("NFC");

// (Python's str[:n] counts code points, not UTF-16 units)
function cut(s, n) {
  if (s.length <= n) return s;
  const cps = Array.from(s);
  return cps.length <= n ? s : cps.slice(0, n).join("");
}

function text(v) {
  return cut(nfc(v), MAX_FIELD);
}

function str(v) {
  if (typeof v === "number") return Number.isInteger(v) ? String(v) : JSON.stringify(v);
  return String(v);
}

// (Python sorts keys by code point; JavaScript's sort by UTF-16 unit differs above U+FFFF)
function byCodePoint(a, b) {
  const x = Array.from(a);
  const y = Array.from(b);
  for (let i = 0; i < Math.min(x.length, y.length); i++) {
    const d = x[i].codePointAt(0) - y[i].codePointAt(0);
    if (d) return d;
  }
  return x.length - y.length;
}

export function canonicalJson(v) {
  if (v === null || v === undefined) return "null";
  if (typeof v === "boolean") return v ? "true" : "false";
  if (typeof v === "number") return Number.isInteger(v) ? String(v) : JSON.stringify(v);
  if (typeof v === "string") return JSON.stringify(nfc(v));
  if (Array.isArray(v)) return "[" + v.map((x) => canonicalJson(x === undefined ? null : x)).join(",") + "]";
  if (isObj(v)) {
    const keys = Object.keys(v).filter((k) => v[k] !== undefined).map((k) => [nfc(k), k]).sort((a, b) => byCodePoint(a[0], b[0]));
    return "{" + keys.map(([n, k]) => JSON.stringify(n) + ":" + canonicalJson(v[k])).join(",") + "}";
  }
  return JSON.stringify(nfc(String(v)));
}

// The citation ---------------------------------------------------------------------------------------

// The text with its ASCII capitals A-Z in lower case and nothing else changed (labapp's
// ids.ascii_lower): toLowerCase() alone folds characters outside ASCII ("İ" into "i" and a dot)
export function asciiLower(text) {
  return String(text ?? "").replace(/[A-Z]+/g, (run) => run.toLowerCase());
}

// (its ASCII letters in lower case and nothing else folded: the same as carrier.py's norm_doi. The
// prefix's "i" flag, without "u", folds ASCII only)
export function normDoi(doi) {
  let d = String(doi ?? "").trim();
  d = d.replace(/^(?:https?:\/\/(?:dx\.)?doi\.org\/|doi:\s*)/i, "");
  return asciiLower(d.replace(/[.,;)]+$/, "").trim());
}

export function cleanItem(item) {
  if (!isObj(item)) return null;
  const out = {};
  for (const k of ITEM_FIELDS) {
    const v = item[k];
    if (v === null || v === undefined || typeof v === "object" || typeof v === "boolean") continue;
    let s = text(str(v));
    if (k !== "pre" && k !== "suf") s = s.trim();
    if (s) out[k] = s;
  }
  if (!FORMS.includes(out.f)) delete out.f;
  if (out.lb === "page") delete out.lb;
  if ("doi" in out) {
    out.doi = normDoi(out.doi);
    if (!out.doi) delete out.doi;
  }
  if (!["k", "a", "doi", "pmid", "pmcid", "arxiv", "pp"].some((k) => k in out)) return null;
  return out;
}

export function clean(citation) {
  if (!isObj(citation)) return null;
  const list = Array.isArray(citation.i) ? citation.i.slice(0, MAX_ITEMS) : [];
  const items = list.map(cleanItem).filter(Boolean);
  if (!items.length) return null;
  const out = { i: items };
  const cid = citation.id;
  if ((typeof cid === "string" || (typeof cid === "number" && Number.isInteger(cid))) && text(str(cid)).trim()) out.id = text(str(cid)).trim();
  return out;
}

const B64 = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-_";

function b64url(bytes) {
  let out = "";
  for (let i = 0; i < bytes.length; i += 3) {
    const n = (bytes[i] << 16) | ((bytes[i + 1] ?? 0) << 8) | (bytes[i + 2] ?? 0);
    out += B64[(n >> 18) & 63] + B64[(n >> 12) & 63];
    if (i + 1 < bytes.length) out += B64[(n >> 6) & 63];
    if (i + 2 < bytes.length) out += B64[n & 63];
  }
  return out;
}

function unb64url(s) {
  const clean = s.replace(/=+$/, "");
  if (clean.length % 4 === 1) return null;
  const bytes = [];
  let buf = 0;
  let bits = 0;
  for (const ch of clean) {
    const v = B64.indexOf(ch);
    if (v < 0) return null;
    buf = (buf << 6) | v;
    bits += 6;
    if (bits >= 8) {
      bits -= 8;
      bytes.push((buf >> bits) & 255);
    }
  }
  return new Uint8Array(bytes);
}

export function encode(citation) {
  const c = clean(citation);
  if (!c) throw new Error("a citation names at least one paper");
  return b64url(new TextEncoder().encode(canonicalJson(c)));
}

export function link(citation, base = BASE) {
  return `${base}#v${VERSION}=${encode(citation)}`;
}

export function decode(url) {
  let s = String(url ?? "").trim();
  if (s.includes("#")) {
    const at = s.indexOf("#");
    const addr = s.slice(0, at);
    const path = addr.replace(/^[a-z][a-z0-9+.-]*:\/\/[^/]*/i, "").split("?")[0].replace(/\/+$/, "");
    if (!path.endsWith("/c") && path !== "c") return null;
    s = s.slice(at + 1);
  }
  const m = /^v(\d+)=([A-Za-z0-9_\-+/=]+)$/.exec(s);
  if (!m || Number(m[1]) !== VERSION) return null;
  const bytes = unb64url(m[2].replace(/\+/g, "-").replace(/\//g, "_"));
  if (!bytes) return null;
  try {
    return clean(JSON.parse(new TextDecoder("utf-8", { fatal: true }).decode(bytes)));
  } catch {
    return null;
  }
}

export const isLink = (url) => decode(url) !== null;

// The document's part ----------------------------------------------------------------------------------

const NAMED = { amp: "&", lt: "<", gt: ">", quot: '"', apos: "'" };

export function unescapeXml(s) {
  return String(s).replace(/&(#x[0-9A-Fa-f]+|#[0-9]+|amp|lt|gt|quot|apos);/g, (_, e) => {
    if (e in NAMED) return NAMED[e];
    const n = e[1] === "x" || e[1] === "X" ? parseInt(e.slice(2), 16) : parseInt(e.slice(1), 10);
    return n > 0 && n <= 0x10ffff && !(n >= 0xd800 && n <= 0xdfff) ? String.fromCodePoint(n) : "�";
  });
}

const xmlText = (s) => String(s).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");

// How a DOI an app found came (labapp doifound): kept with the DOI as it leaves the app, "confirmed"
// only as true (never who or when); the same as carrier.py's found_outside.
const FOUND = "_archive_doi_found";
const FOUND_KEYS = ["doi", "by", "when", "filled", "confirmed", "preprint"];   // (labapp doifound.KEYS; "preprint": a paper reached through a preprint whose found DOI nobody confirmed)

function decodeFound(raw) {
  if (isObj(raw)) return raw;
  if (typeof raw !== "string" || !raw.trim()) return null;
  const v = raw.trim();
  if (!/^[A-Za-z0-9_-]+=*$/.test(v)) return null;
  const bytes = unb64url(v);
  if (!bytes) return null;
  try {
    const got = JSON.parse(new TextDecoder("utf-8", { fatal: true }).decode(bytes));
    return isObj(got) ? got : null;
  } catch {
    return null;
  }
}

// A value as Python's truth test reads it (carrier.py's `if found.get("confirmed")`): an empty object
// or list, "", 0, false, null say nothing (cross-app check of 22 Dec 2026, m4)
const pyTruthy = (v) => !(v === null || v === undefined || v === false || v === 0 || v === "" || Number.isNaN(v)
  || (Array.isArray(v) && !v.length) || (isObj(v) && !Object.keys(v).length));

export function foundOutside(csl) {
  if (!Object.prototype.hasOwnProperty.call(csl, FOUND)) return csl;
  const out = { ...csl };
  const raw = out[FOUND];
  delete out[FOUND];
  const doi = normDoi(csl.DOI);
  if (!doi) return out;
  const found = decodeFound(raw);
  const empty = raw === null || raw === undefined || raw === "" || (Array.isArray(raw) && !raw.length) || (isObj(raw) && !Object.keys(raw).length);
  if (!empty && !(found && found.doi)) {
    out[FOUND] = { doi: csl.DOI, by: "unreadable" };
  } else if (found && normDoi(found.doi) === doi) {
    const rec = {};
    for (const k of FOUND_KEYS) if (k !== "confirmed" && Object.prototype.hasOwnProperty.call(found, k)) rec[k] = found[k];
    if (pyTruthy(found.confirmed)) rec.confirmed = true;   // (as Python reads it: {}, [], "" and 0 say nothing)
    out[FOUND] = rec;
  }
  return out;
}

// A paper reached only through a preprint whose found DOI nobody confirmed (labapp preprints.held_paper,
// with_held; cross-app re-check 4 of 22 Dec 2026): a page that reads a library as archive's files hold it
// (the web page's .bib, the online add-in) works its hold out as archive does, for a library whose holds
// were never stored (a library this build of archive hasn't opened: a shared library, another synced one).
// A reference here is as the library's file holds it: {id, key, csl, health?, related?}.
const present = (v) => !(v === null || v === undefined || v === "" || (Array.isArray(v) && !v.length) || (isObj(v) && !Object.keys(v).length));
const confirmedByPerson = (rec) => isObj(rec?.confirmed) && !!String(rec.confirmed.by || "").trim() && !!String(rec.confirmed.when || "").trim();
const BY_PREPRINT = "preprint";

// labapp doifound.of: the record of how this DOI came, from the details and the earlier place (legacy:
// health.doi_found), each only while the DOI is that DOI; when both hold one and they disagree, the
// unconfirmed one; a value in the details that can't be read: an unreadable record of the DOI held
export function foundRecord(csl, legacy = null) {
  const doi = normDoi(csl?.DOI || "");
  if (!doi) return null;
  const raw = csl[FOUND];
  const found = decodeFound(raw);
  if (present(raw) && !(found && found.doi)) return { doi: csl.DOI, by: "unreadable" };
  const held = [found, present(legacy) ? decodeFound(legacy) : null].filter((g) => isObj(g) && g.doi && normDoi(g.doi) === doi);
  if (!held.length) return null;
  return JSON.parse(JSON.stringify(held.find((g) => !confirmedByPerson(g)) || held[0]));
}

// labapp preprints.held: a preprint (a library reference, or a folded preprint's entry: its kept "ref")
// whose own DOI an app found and nobody has confirmed: that record, else null
export function heldRecord(item) {
  if (!isObj(item)) return null;
  let csl = item;
  let legacy = null;
  if (isObj(item.csl)) {
    const health = Object.prototype.hasOwnProperty.call(item, "health") ? item.health : item.ref?.health;
    legacy = isObj(health) && isObj(health.doi_found) ? health.doi_found : null;
    csl = item.csl;
  }
  const rec = foundRecord(csl, legacy);
  return rec && !confirmedByPerson(rec) ? rec : null;
}

const ET_AL = /^(?:(?:and\s+)?others|et\.?\s*al\.?|u\.\s*a\.|et\s+coll\.?)$/i;
const isEtAl = (a) => isObj(a) && ET_AL.test([a.given, a.family, a.literal].filter((x) => String(x || "").trim()).join(" ").trim());
function shortLabel(csl) {
  const names = (role) => (Array.isArray(csl?.[role]) ? csl[role] : []).filter((a) => isObj(a) && !isEtAl(a))
    .map((a) => String(a.family || a.literal || a.given || "").trim()).filter(Boolean);
  const role = names("author").length ? "author" : "editor";
  const n = names(role);
  const cut = (Array.isArray(csl?.[role]) ? csl[role] : []).some(isEtAl);
  const who = !n.length ? "" : n.length >= 3 || cut ? `${n[0]} et al.` : n.length === 1 ? n[0] : `${n[0]} & ${n[1]}`;
  const parts = csl?.issued?.["date-parts"];
  let year = Array.isArray(parts) && Array.isArray(parts[0]) && Number.isInteger(Number(parts[0][0])) && parts[0][0] !== "" ? String(parseInt(parts[0][0], 10)) : "";
  if (!year) {
    const m = String(csl?.issued?.literal || csl?.issued?.raw || "").match(/\b(1[5-9]\d\d|20\d\d)\b/);
    year = m ? m[1] : "";
  }
  const label = [who, year].filter(Boolean).join(" ");
  return label || String(csl?.title || "").replace(/<[^>]+>/g, "").trim() || "?";
}

// labapp preprints.own_record: the reference holds a record of how a DOI came of its own (either place)
export function ownRecord(ref) {
  if (!isObj(ref)) return false;
  return present(ref.csl?.[FOUND]) || (isObj(ref.health) && present(ref.health.doi_found));
}

// labapp preprints.held_paper: for a paper linked to (related.preprint_of) or with folded into it
// (related.preprints) a preprint whose found DOI nobody confirmed, the record of how its DOI came
// {doi, by: "preprint", when, filled: {}, preprint: {id, key, doi, label, folded}}; else null.
// byId: the library's references by id (a Map, or an object), the Trash's included
export function heldPaper(ref, byId) {
  if (!isObj(ref)) return null;
  const doi = String(ref.csl?.DOI || "");
  if (!doi.trim()) return null;
  const get = (id) => (byId instanceof Map ? byId.get(id) : isObj(byId) ? byId[id] : null) || null;
  let pre = null;
  let rec = null;
  let folded = false;
  for (const entry of Array.isArray(ref.related?.preprints) ? ref.related.preprints : []) {
    const got = heldRecord(entry);
    if (got) { pre = entry; rec = got; folded = true; break; }
  }
  if (!rec) {
    const pid = ref.related?.preprint_of;
    const other = pid && pid !== ref.id ? get(pid) : null;
    const got = other ? heldRecord(other) : null;
    if (got) { pre = other; rec = got; }
  }
  if (!rec) return null;
  const pcsl = pre.csl || {};
  return { doi, by: BY_PREPRINT, when: String(rec.when || ""), filled: {},
    preprint: { id: pre.id || "", key: pre.key || "", doi: String(pcsl.DOI || ""), label: shortLabel(pcsl), folded } };
}

// labapp preprints.with_held: the reference as it leaves, a held paper with no record of its own given
// heldPaper's record in its details; any other as it is
export function withHeld(ref, byId) {
  if (!isObj(ref) || ownRecord(ref)) return ref;
  const rec = heldPaper(ref, byId);
  return rec ? { ...ref, csl: { ...(ref.csl || {}), [FOUND]: rec } } : ref;
}

export function partData(style = "", locale = "", items = {}, citations = {}) {
  const out = { v: VERSION, style: text(style || ""), locale: text(locale || ""), items: {}, citations: {} };
  for (const [k, csl] of Object.entries(items || {})) {
    if (isObj(csl) && String(k)) out.items[text(k)] = { ...foundOutside(csl), id: text(k) };
  }
  for (const [cid, c] of Object.entries(citations || {})) {
    const cc = clean(c);
    if (cc) {
      cc.id = text(cid);
      out.citations[text(cid)] = cc;
    }
  }
  return out;
}

export function partXml(data) {
  const d = partData(data.style, data.locale, data.items, data.citations);
  return '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
    + `<archiveCitations xmlns="${NAMESPACE}" version="${VERSION}"><data>${xmlText(canonicalJson(d))}</data></archiveCitations>`;
}

export function parsePart(xml) {
  const s = String(xml ?? "");
  if (!/<(?:\w+:)?archiveCitations\b[^>]*\burn:archive:citations\b/.test(s)) return null;
  const m = /<(?:\w+:)?data\b[^>]*>([\s\S]*?)<\/(?:\w+:)?data>/.exec(s);
  if (!m) return null;
  let got;
  try { got = JSON.parse(unescapeXml(m[1])); } catch { return null; }
  if (!isObj(got)) return null;
  return partData(got.style, got.locale, isObj(got.items) ? got.items : {}, isObj(got.citations) ? got.citations : {});
}

export function citationSdt(inner, n) {
  return `<w:sdt><w:sdtPr><w:alias w:val="${CITATION_TITLE}"/><w:tag w:val="${CITATION_TAG}"/><w:id w:val="${Math.trunc(n)}"/>`
    + `</w:sdtPr><w:sdtContent>${inner}</w:sdtContent></w:sdt>`;
}

export function bibliographySdt(inner, n) {
  return `<w:sdt><w:sdtPr><w:alias w:val="${BIBLIOGRAPHY_TITLE}"/><w:tag w:val="${BIBLIOGRAPHY_TAG}"/><w:id w:val="${Math.trunc(n)}"/>`
    + `</w:sdtPr><w:sdtContent>${inner}</w:sdtContent></w:sdt>`;
}

// Items: what each paper is --------------------------------------------------------------------------

export function identityCsl(item, items = {}) {
  items = items || {};
  let full = item.k ? items[item.k] : undefined;
  if (!full && item.doi) full = Object.values(items).find((c) => normDoi(c?.DOI) === item.doi);
  const csl = { ...(full || {}) };
  for (const [k, name] of [["doi", "DOI"], ["pmid", "PMID"], ["pmcid", "PMCID"], ["arxiv", "arxiv"]]) if (item[k]) csl[name] = item[k];
  if (item.a) csl._archive = { id: item.a, ...(item.lib ? { library: item.lib } : {}) };
  if (item.k && !("id" in csl)) csl.id = item.k;
  return csl;
}

// Zotero and Paperpile -------------------------------------------------------------------------------

export function fromZotero(code) {
  const m = /ADDIN\s+ZOTERO_ITEM\s+CSL_CITATION\s+(\{[\s\S]*\})\s*$/.exec(String(code ?? ""));
  if (!m) return [null, {}];
  let data;
  try { data = JSON.parse(m[1]); } catch { return [null, {}]; }
  const items = {};
  const out = [];
  for (const ci of isObj(data) && Array.isArray(data.citationItems) ? data.citationItems : []) {
    if (!isObj(ci)) continue;
    const csl = isObj(ci.itemData) ? ci.itemData : {};
    let zid = "id" in csl ? csl.id : ci.id;
    let uri = ci.uris ?? ci.uri ?? [""];
    uri = Array.isArray(uri) ? (uri.length ? uri[0] : "") : String(uri || "");
    zid = String(zid !== undefined && zid !== null && zid !== "" ? str(zid) : String(uri).split("/").pop());
    const key = zid ? `zotero-${zid}` : "";
    const it = { k: key, doi: csl.DOI, pmid: csl.PMID, pmcid: csl.PMCID, loc: ci.locator, lb: ci.label, pre: ci.prefix, suf: ci.suffix };
    if (ci["suppress-author"]) it.f = "year";
    else if (ci["author-only"]) it.f = "author";
    if (key && Object.keys(csl).length) items[key] = { ...csl, id: key };
    out.push(it);
  }
  return [clean({ i: out }), items];
}

export function paperpileCodes(url) {
  const m = PAPERPILE.exec(String(url ?? "").trim());
  if (!m) return null;
  return m[2].split("+").filter(Boolean).map((c) => `${m[1]}/${c}`);
}

// Reading a Word file's XML ---------------------------------------------------------------------------

const TOKEN = /<[^>]*>|[^<]+/g;
const ATTR = /([\w:.-]+)\s*=\s*"([^"]*)"/g;

function tagName(tag) {
  const m = /^<\/?\s*([\w:.-]+)/.exec(tag);
  return m ? m[1] : "";
}

function attrs(tag) {
  const out = {};
  for (const m of tag.matchAll(ATTR)) out[m[1]] = unescapeXml(m[2]);
  return out;
}

export function relsTargets(relsXml) {
  const out = {};
  for (const m of String(relsXml ?? "").matchAll(/<(?:\w+:)?Relationship\b[^>]*>/g)) {
    const a = attrs(m[0]);
    if (a.Id) out[a.Id] = a.Target ?? "";
  }
  return out;
}

export function readXml(documentXml, relsXml = "") {
  const s = String(documentXml ?? "");
  const targets = relsTargets(relsXml);
  const found = [];
  let bib = null;
  const sdts = [];
  const links = [];
  const fields = [];
  let inT = false;
  let inInstr = false;
  let deleted = 0;
  for (const tok of s.match(TOKEN) || []) {
    if (tok.startsWith("<")) {
      if (tok.startsWith("<?") || tok.startsWith("<!")) continue;
      const name = tagName(tok);
      const closing = tok.startsWith("</");
      const empty = tok.endsWith("/>");
      if (name === "w:del") {
        deleted += closing ? -1 : (empty ? 0 : 1);
      } else if (name === "w:sdt") {
        if (closing) {
          if (sdts.length) {
            const sd = sdts.pop();
            if (sd.tag === CITATION_TAG) {
              found.splice(sd.pos, 0, { source: "control", citation: sd.link ?? null, text: sd.text });
            } else if (sd.tag === BIBLIOGRAPHY_TAG && bib === null) {
              bib = { text: sd.text.trim() };
            }
            for (const up of sdts) up.text += sd.text;
          }
        } else if (!empty) {
          sdts.push({ tag: "", text: "", inPr: false, link: null, pos: found.length });
        }
      } else if (name === "w:sdtPr" && sdts.length) {
        sdts[sdts.length - 1].inPr = !closing && !empty;
      } else if (name === "w:tag" && sdts.length && sdts[sdts.length - 1].inPr) {
        sdts[sdts.length - 1].tag = attrs(tok)["w:val"] ?? "";
      } else if (name === "w:hyperlink") {
        if (closing) {
          if (links.length) linkDone(links.pop(), sdts, found);
        } else if (!empty) {
          const a = attrs(tok);
          const url = a["r:id"] ? (targets[a["r:id"]] ?? "") : "";
          links.push({ url, text: "" });
        }
      } else if (name === "w:fldChar") {
        const kind = attrs(tok)["w:fldCharType"];
        if (kind === "begin") {
          fields.push({ code: "", text: "", part: "code" });
        } else if (kind === "separate" && fields.length) {
          fields[fields.length - 1].part = "result";
          fieldCode(fields[fields.length - 1], links);
        } else if (kind === "end" && fields.length) {
          const fd = fields.pop();
          if (fd.part === "code") fieldCode(fd, links);
          if (fd.hyperlink) {
            const i = links.indexOf(fd.hyperlink);
            if (i >= 0) links.splice(i, 1);
            linkDone(fd.hyperlink, sdts, found);
          } else {
            fieldDone(fd, found);
          }
          for (const up of fields) if (up.part === "result") up.text += fd.text;
        }
      } else if (name === "w:fldSimple") {
        if (!empty && !closing) {
          fields.push({ code: attrs(tok)["w:instr"] ?? "", text: "", part: "result", simple: true });
          fieldCode(fields[fields.length - 1], links);
        } else if (closing && fields.length && fields[fields.length - 1].simple) {
          const fd = fields.pop();
          if (fd.hyperlink) {
            const i = links.indexOf(fd.hyperlink);
            if (i >= 0) links.splice(i, 1);
            linkDone(fd.hyperlink, sdts, found);
          } else {
            fieldDone(fd, found);
          }
        }
      } else if (name === "w:t") {
        inT = !closing && !empty;
      } else if (name === "w:instrText") {
        inInstr = !closing && !empty;
      } else if (name === "w:tab" && !closing && !deleted) {
        addText("\t", sdts, links, fields);
      } else if ((name === "w:br" || name === "w:cr") && !closing && !deleted) {
        addText("\n", sdts, links, fields);
      } else if (name === "w:p" && closing && !deleted) {
        for (const sd of sdts) if (sd.tag === BIBLIOGRAPHY_TAG) sd.text += "\n";
      }
      continue;
    }
    if (deleted) continue;
    if (inT) addText(unescapeXml(tok), sdts, links, fields);
    else if (inInstr && fields.length && fields[fields.length - 1].part === "code") fields[fields.length - 1].code += unescapeXml(tok);
  }
  return { citations: found, bibliography: bib };
}

function addText(t, sdts, links, fields) {
  if (sdts.length) sdts[sdts.length - 1].text += t;
  for (const ln of links) ln.text += t;
  for (const fd of fields) if (fd.part === "result") fd.text += t;
}

function fieldCode(fd, links) {
  const m = /^\s*HYPERLINK\s+"([^"]*)"/.exec(fd.code);
  if (m && !fd.hyperlink) {
    fd.hyperlink = { url: m[1], text: "" };
    links.push(fd.hyperlink);
  }
}

function linkDone(ln, sdts, found) {
  const c = decode(ln.url);
  if (c) {
    const own = [...sdts].reverse().find((sd) => sd.tag === CITATION_TAG);
    if (own) {
      if (!own.link) own.link = c;
      return;
    }
    found.push({ source: "link", citation: c, text: ln.text });
    return;
  }
  const codes = paperpileCodes(ln.url);
  if (codes && codes.length) found.push({ source: "paperpile", citation: null, codes, url: ln.url, text: ln.text });
}

function fieldDone(fd, found) {
  if (!fd.code.includes("ZOTERO_ITEM")) return;
  const [c, items] = fromZotero(fd.code.trim());
  if (c) found.push({ source: "zotero", citation: c, items, text: fd.text });
}

export function flatParts(flatXml) {
  const out = {};
  for (const m of String(flatXml ?? "").matchAll(/<pkg:part\b([^>]*)>([\s\S]*?)<\/pkg:part>/g)) {
    const a = attrs(m[1]);
    const d = /<pkg:xmlData>([\s\S]*)<\/pkg:xmlData>/.exec(m[2]);
    if (a["pkg:name"] && d) out[a["pkg:name"].replace(/^\/+/, "")] = d[1];
  }
  return out;
}

export function readFlat(flatXml) {
  const parts = flatParts(flatXml);
  return readXml(parts["word/document.xml"] ?? "", parts["word/_rels/document.xml.rels"] ?? "");
}

export function resolve(found, data = null) {
  const items = { ...((data && data.items) || {}) };
  const out = [];
  for (const f of (found && found.citations) || []) {
    const c = f.citation;
    if (f.source === "paperpile") {
      out.push({ source: "paperpile", text: f.text ?? "", codes: f.codes || [], citation: null, papers: [] });
      continue;
    }
    if (!c) continue;
    const own = { ...items, ...(f.items || {}) };
    out.push({ source: f.source, text: f.text ?? "", citation: c, papers: c.i.map((it) => ({ item: it, csl: identityCsl(it, own) })) });
  }
  return out;
}
