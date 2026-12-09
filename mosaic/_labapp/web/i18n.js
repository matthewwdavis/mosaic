// Translating the page: t(english, vars) gives the text in the chosen language. The English text is
// the key, so code stays readable and a missing translation is simply the English. labapp/i18n.py's
// _() reads the same catalogs for text Python makes.
//
//   t("Add Note")                                         plain
//   t("Added {name}", { name: ref.label_text })           a placeholder ({x} is put in as it is)
//   t("{n, plural, one {# paper} other {# papers}}", { n })   plurals (ICU-lite): # is n in the language's digits
//   t("{n, plural, =0 {No papers} one {# paper} other {# papers}}", { n })   =N matches a number exactly
//   t("{kind, select, pdf {PDF} other {File}}", { kind })   a choice by a word
//   t("{n, number} references", { n })                    a number written the language's way
//   t("Open", { ctx: "menu" })                            the same English, translated apart by its context
//
// Plural forms come from Intl.PluralRules, so each language's own rules apply (French and Portuguese
// say "0 article" in the singular, Japanese and Chinese have one form); a form the translation
// lacks falls back to its "other". formatNumber / formatDate / formatList use Intl in the chosen
// language. Literal { and } are written '{' and '}' (as ICU does).
//
// A catalog is {"meta": {"language", "status"}, "messages": {"<English>": "<translation>"}}; a key
// with a context is "<context>\u0004<English>" (as gettext). setLanguage(lang, catalog) chooses one;
// "en-XA" is a pseudo-language for layout checks: every letter accented and the text about 35%
// longer, in [brackets], so untranslated, cut off or overflowing text shows at a glance.

const CTX = "\u0004";
export const PSEUDO = "en-XA";

let lang = "en";
let messages = {};
const parsed = new Map();
const listeners = new Set();
const rulesCache = new Map();

// The language in use ("en", "es", "zh-Hans", "en-XA"…)
export function language() {
  return lang;
}

// The tag Intl formats with (the pseudo-language formats as English)
export function intlLanguage(l = lang) {
  return l === PSEUDO ? "en" : l;
}

// Choose the language: its catalog (the whole file or only its messages; none for English and the
// pseudo-language). Listeners hear of it (the window redraws).
export function setLanguage(l, catalog = null) {
  lang = l || "en";
  messages = (catalog && (catalog.messages || catalog)) || {};
  if (typeof messages !== "object") messages = {};
  for (const fn of [...listeners]) {
    try { fn(lang); } catch (e) { console.error("i18n listener", e); }
  }
}

export function onLanguageChange(fn) {
  listeners.add(fn);
  return () => listeners.delete(fn);
}

// The key a catalog keeps a text under
export function keyOf(english, ctx = null) {
  return ctx ? `${ctx}${CTX}${english}` : english;
}

// Whether the chosen language has its own text for this English
export function translated(english, ctx = null) {
  return Object.prototype.hasOwnProperty.call(messages, keyOf(english, ctx));
}

// Marks English to translate later, where it's written before the language is known (a table made
// when the module loads): the text is kept as it is, the catalogs list it, and t(text) shows it.
//   const KINDS = { book: N_("Book") };   …   t(KINDS[kind])
export function N_(english) {
  return english;
}

export function t(english, vars = {}) {
  const v = vars || {};
  const source = String(english ?? "");
  const key = keyOf(source, v.ctx || null);
  const own = Object.prototype.hasOwnProperty.call(messages, key) && typeof messages[key] === "string" && messages[key] ? messages[key] : source;
  try {
    return format(own, v, lang);
  } catch (e) {
    console.error("i18n", source, e);
    return own;
  }
}

// Format a pattern in a language (t() without the catalog)
export function format(pattern, vars = {}, l = lang) {
  const nodes = parse(pattern);
  const out = render(nodes, vars || {}, l, null, l === PSEUDO);
  return l === PSEUDO ? pad(out, literalLength(nodes)) : out;
}

// The plural form of a number in a language: "zero", "one", "two", "few", "many" or "other"
export function pluralCategory(n, l = lang) {
  const tag = intlLanguage(l);
  let rules = rulesCache.get(tag);
  if (!rules) {
    try { rules = new Intl.PluralRules(tag); } catch { rules = new Intl.PluralRules("en"); }
    rulesCache.set(tag, rules);
  }
  return rules.select(Number(n));
}

export function formatNumber(n, opts = {}, l = lang) {
  try { return new Intl.NumberFormat(intlLanguage(l), opts).format(n); } catch { return String(n); }
}

// A date (a Date, an ISO text or a time in milliseconds); opts as Intl.DateTimeFormat's ({dateStyle: "medium"} unless given)
export function formatDate(d, opts = null, l = lang) {
  const date = d instanceof Date ? d : new Date(d);
  if (Number.isNaN(date.getTime())) return String(d ?? "");
  try { return new Intl.DateTimeFormat(intlLanguage(l), opts || { dateStyle: "medium" }).format(date); } catch { return date.toISOString().slice(0, 10); }
}

// "a, b and c" in the language (type "disjunction": "a, b or c")
export function formatList(items, { type = "conjunction" } = {}, l = lang) {
  const list = [...items].map(String);
  try { return new Intl.ListFormat(intlLanguage(l), { style: "long", type }).format(list); } catch { return list.join(", "); }
}

// "3 days ago", "in 2 hours": value and unit as Intl.RelativeTimeFormat's
export function formatRelative(value, unit, l = lang) {
  try { return new Intl.RelativeTimeFormat(intlLanguage(l), { numeric: "auto" }).format(value, unit); } catch { return `${value} ${unit}`; }
}

// A language's own name for itself ("Deutsch", "日本語"), or in another language
export function languageName(tag, inLang = tag) {
  if (tag === PSEUDO) return "Pseudo (en-XA)";   // (for layout checks only: never translated, i18n-ignore)
  try {
    const name = new Intl.DisplayNames([intlLanguage(inLang)], { type: "language" }).of(tag);
    return name ? name.charAt(0).toLocaleUpperCase(intlLanguage(inLang)) + name.slice(1) : tag;
  } catch {
    return tag;
  }
}

// Which language to use: the setting ("system", or a tag), the languages there are catalogs for
// (English always), and the system's preferred languages (navigator.languages)
export function chooseLanguage(setting, available = [], system = null) {
  const have = new Set(["en", ...available]);
  if (setting === PSEUDO) return PSEUDO;
  if (setting && setting !== "system") return pick(setting, have) || "en";
  const wanted = system || (typeof navigator !== "undefined" ? (navigator.languages?.length ? navigator.languages : [navigator.language]) : []);
  for (const w of wanted || []) {
    const got = pick(w, have);
    if (got) return got;
  }
  return "en";
}

function pick(tag, have) {
  if (!tag) return null;
  const t0 = String(tag).replace(/_/g, "-");
  const lower = new Map([...have].map((x) => [x.toLowerCase(), x]));
  const exact = lower.get(t0.toLowerCase());
  if (exact) return exact;
  const parts = t0.split("-");
  const base = parts[0].toLowerCase();
  if (base === "zh") {   // (Chinese by script: zh-CN and zh-SG are Simplified, zh-TW, zh-HK and zh-MO Traditional)
    const traditional = parts.some((p) => /^(hant|tw|hk|mo)$/i.test(p));
    const want = traditional ? "zh-hant" : "zh-hans";
    if (lower.get(want)) return lower.get(want);
  }
  for (let i = parts.length - 1; i > 0; i--) {
    const got = lower.get(parts.slice(0, i).join("-").toLowerCase());
    if (got) return got;
  }
  return lower.get(base) || null;
}

// The pattern ------------------------------------------------------------------------------------

// nodes: a text, {arg, style}, {arg, plural|select: {selector: nodes}}, or {hash: true}
export function parse(pattern) {
  const text = String(pattern ?? "");
  let got = parsed.get(text);
  if (got) return got;
  try {
    const p = { s: text, i: 0 };
    got = parseNodes(p, false);
    if (p.i < text.length) got = [text];
  } catch {
    got = [text];   // (a pattern that doesn't parse is shown as it is)
  }
  if (parsed.size > 5000) parsed.clear();
  parsed.set(text, got);
  return got;
}

function parseNodes(p, inBranch) {
  const nodes = [];
  let buf = "";
  const flush = () => { if (buf) { nodes.push(buf); buf = ""; } };
  while (p.i < p.s.length) {
    const c = p.s[p.i];
    if (c === "'" && (p.s[p.i + 1] === "{" || p.s[p.i + 1] === "}" || p.s[p.i + 1] === "#")) {
      const end = p.s.indexOf("'", p.i + 1);
      if (end < 0) { buf += p.s.slice(p.i + 1); p.i = p.s.length; break; }
      buf += p.s.slice(p.i + 1, end);
      p.i = end + 1;
    } else if (c === "'" && p.s[p.i + 1] === "'") {
      buf += "'";
      p.i += 2;
    } else if (c === "{") {
      const arg = parseArg(p);
      if (typeof arg === "string") buf += arg;
      else { flush(); nodes.push(arg); }
    } else if (c === "}") {
      if (inBranch) break;
      buf += c;
      p.i++;
    } else if (c === "#" && inBranch) {
      flush();
      nodes.push({ hash: true });
      p.i++;
    } else {
      buf += c;
      p.i++;
    }
  }
  flush();
  return nodes;
}

// At a "{": an argument, or the text as it was when it isn't one ({url} with nothing after the name stays an argument)
function parseArg(p) {
  const start = p.i;
  const m = /^\{\s*([A-Za-z_][\w.-]*)\s*(?:,\s*([a-z]+)\s*)?(,|\})/.exec(p.s.slice(p.i));
  if (!m) {
    const close = p.s.indexOf("}", p.i);
    const end = close < 0 ? p.s.length : close + 1;
    p.i = end;
    return p.s.slice(start, end);
  }
  const [all, name, kind, after] = m;
  p.i += all.length;
  if (after === "}") return kind ? { arg: name, style: kind } : { arg: name };
  if (kind === "plural" || kind === "select" || kind === "selectordinal") {
    const branches = {};
    let offset = 0;
    for (;;) {
      while (/\s/.test(p.s[p.i] || "")) p.i++;
      if (p.s[p.i] === "}") { p.i++; break; }
      const sel = /^(offset:\s*(\d+)|=?[\w-]+)\s*\{/.exec(p.s.slice(p.i));
      if (!sel) throw new Error("bad branch");
      if (sel[2] !== undefined) { offset = Number(sel[2]); p.i += sel[1].length; while (/\s/.test(p.s[p.i] || "")) p.i++; continue; }
      p.i += sel[0].length;
      branches[sel[1]] = parseNodes(p, kind !== "select" ? true : "select");
      if (p.s[p.i] !== "}") throw new Error("unclosed branch");
      p.i++;
    }
    return { arg: name, [kind === "select" ? "select" : "plural"]: branches, offset, ordinal: kind === "selectordinal" };
  }
  // {n, number, …} / {d, date, short}: the style word to the closing brace
  const close = p.s.indexOf("}", p.i);
  if (close < 0) throw new Error("unclosed");
  const style = p.s.slice(p.i, close).trim();
  p.i = close + 1;
  return { arg: name, style: kind, option: style };
}

function render(nodes, vars, l, hashValue, pseudo) {
  let out = "";
  for (const n of nodes) {
    if (typeof n === "string") out += pseudo ? accent(n) : n;
    else if (n.hash) out += hashValue === null ? "#" : formatNumber(hashValue, {}, l);
    else if (n.plural) {
      const v = vars[n.arg];
      if (v === undefined || v === null || Number.isNaN(Number(v))) { out += `{${n.arg}}`; continue; }
      const num = Number(v);
      let cat = "other";
      try {
        cat = n.ordinal ? new Intl.PluralRules(intlLanguage(l), { type: "ordinal" }).select(num - n.offset) : pluralCategory(num - n.offset, l);
      } catch { cat = "other"; }
      const branch = n.plural[`=${num}`] || n.plural[cat] || n.plural.other || [];
      out += render(branch, vars, l, num - n.offset, pseudo);
    } else if (n.select) {
      const v = vars[n.arg];
      const branch = n.select[String(v)] || n.select.other || [];
      out += render(branch, vars, l, hashValue, pseudo);
    } else {
      const v = vars[n.arg];
      if (v === undefined) { out += `{${n.arg}}`; continue; }
      if (n.style === "number") out += formatNumber(Number(v), n.option === "percent" ? { style: "percent" } : n.option === "integer" ? { maximumFractionDigits: 0 } : {}, l);
      else if (n.style === "date") out += formatDate(v, n.option ? { dateStyle: n.option } : null, l);
      else out += String(v ?? "");
    }
  }
  return out;
}

// The pseudo-language --------------------------------------------------------------------------------

const ACCENTS = {
  a: "å", b: "ƀ", c: "ç", d: "ð", e: "é", f: "ƒ", g: "ĝ", h: "ĥ", i: "î", j: "ĵ", k: "ķ", l: "ļ", m: "ɱ",
  n: "ñ", o: "ö", p: "þ", q: "ǫ", r: "ŕ", s: "š", t: "ţ", u: "û", v: "ṽ", w: "ŵ", x: "ẋ", y: "ý", z: "ž",
  A: "Å", B: "Ɓ", C: "Ç", D: "Ð", E: "É", F: "Ƒ", G: "Ĝ", H: "Ĥ", I: "Î", J: "Ĵ", K: "Ķ", L: "Ļ", M: "Ṁ",
  N: "Ñ", O: "Ö", P: "Þ", Q: "Ǫ", R: "Ŕ", S: "Š", T: "Ţ", U: "Û", V: "Ṽ", W: "Ŵ", X: "Ẋ", Y: "Ý", Z: "Ž",
};

export function accent(text) {
  return String(text).replace(/[A-Za-z]/g, (c) => ACCENTS[c] || c);
}

function literalLength(nodes) {
  let n = 0;
  for (const x of nodes) {
    if (typeof x === "string") n += x.length;
    else if (x.plural || x.select) n += Math.max(0, ...Object.values(x.plural || x.select).map(literalLength));
    else n += 3;
  }
  return n;
}

// About 35% longer than the English, in brackets
function pad(text, length) {
  if (!text) return text;
  const extra = Math.max(0, Math.ceil(length * 0.35) - 2);
  return `[${text}${extra ? ` ${"·".repeat(Math.max(1, extra - 1))}` : ""}]`;
}

export function _resetForTests() {
  lang = "en";
  messages = {};
  parsed.clear();
  listeners.clear();
}
