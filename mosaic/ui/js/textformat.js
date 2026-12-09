// Changes to text over all of it or part of it, for the Home tab's Text section (textribbon.js)
// and the properties panel. Part of a text is a range of characters between two positions
// [paragraph, character], counting the characters of each paragraph's runs (a line break is one).

import { fontChoices as listFonts } from "../../labapp/zoombox.js";   // (the font boxes' list, shared: labapp's web/zoombox.js)
import { clone } from "./util.js";

// The sizes the bigger and smaller buttons step through: PowerPoint's, with the half points
// figure text uses
export const SIZES = [4, 4.5, 5, 5.5, 6, 6.5, 7, 7.5, 8, 9, 10, 10.5, 11, 12, 14, 16, 18, 20, 24, 28, 32, 36, 40, 44,
  48, 54, 60, 66, 72, 80, 88, 96];
export function nextSize(size, up) {
  if (up) return SIZES.find((s) => s > size + 1e-9) ?? Math.ceil(size + 1e-9) + 12;
  return [...SIZES].reverse().find((s) => s < size - 1e-9) ?? Math.max(0.5, size - 0.5);
}

const before = (a, b) => a[0] < b[0] || (a[0] === b[0] && a[1] < b[1]);
export const ordered = (r) => (before(r.end, r.start) ? { start: r.end, end: r.start } : r);
export const collapsed = (r) => r.start[0] === r.end[0] && r.start[1] === r.end[1];
export const paraLength = (p) => (p.runs || []).reduce((n, r) => n + (r.t || "").length, 0);

// A paragraph's runs split at characters `from` and `to`; returns the pieces between them
function cut(p, from, to) {
  const runs = [], inside = [];
  let at = 0;
  for (const r of p.runs || []) {
    const t = r.t || "", end = at + t.length;
    if (!t.length) { runs.push(r); continue; }
    const marks = [at, ...[from, to].filter((x) => x > at && x < end), end].sort((a, b) => a - b);
    for (let i = 0; i < marks.length - 1; i++) {
      if (marks[i] === marks[i + 1]) continue;
      const piece = { ...r, t: t.slice(marks[i] - at, marks[i + 1] - at) };
      runs.push(piece);
      if (marks[i] >= from && marks[i + 1] <= to) inside.push(piece);
    }
    at = end;
  }
  p.runs = runs;
  return inside;
}
// Whether two runs have the same settings (their letters aside, in any order)
export function sameSettings(a, b) {
  const key = (r) => JSON.stringify(Object.keys(r).filter((k) => k !== "t" && r[k] !== undefined).sort().map((k) => [k, r[k]]));
  return key(a) === key(b);
}
// Neighbouring runs that look the same become one
function merge(p) {
  const out = [];
  for (const r of p.runs || []) {
    const last = out[out.length - 1];
    if (last && sameSettings(last, r)) last.t += r.t;
    else out.push({ ...r });
  }
  p.runs = out;
}

// Changes a text in place: run(r) for each run in the range (all of them with no range, an empty
// box's empty run too), para(p) for each paragraph it touches, body(text) for the text itself
export function formatText(text, range, { run, para, body } = {}) {
  const ps = text.paragraphs || [];
  const r = range ? ordered(range) : { start: [0, 0], end: [ps.length - 1, Infinity] };
  for (let i = Math.max(r.start[0], 0); i <= r.end[0] && i < ps.length; i++) {
    const p = ps[i];
    if (run) {
      const from = i === r.start[0] ? r.start[1] : 0, to = i === r.end[0] ? Math.min(r.end[1], paraLength(p)) : paraLength(p);
      const hit = range ? (from < to ? cut(p, from, to) : []) : p.runs || [];
      hit.forEach(run);
      merge(p);
    }
    if (para) para(p);
  }
  if (body) body(text);
  return text;
}

// The runs a range covers, as copies (none for a range with nothing in it)
export function runsIn(paragraphs, range) {
  const ps = clone(paragraphs), r = ordered(range), out = [];
  for (let i = Math.max(r.start[0], 0); i <= r.end[0] && i < ps.length; i++) {
    const from = i === r.start[0] ? r.start[1] : 0, to = i === r.end[0] ? r.end[1] : paraLength(ps[i]);
    if (from < to) out.push(...cut(ps[i], from, to));
  }
  return out;
}

// The one value all of them share, or undefined
export function common(values) {
  const keys = values.map((v) => JSON.stringify(v ?? null));
  return keys.length && keys.every((k) => k === keys[0]) ? values[0] : undefined;
}

// Character formatting: what a run shows, with what a run without the setting has
export const LOOK = { font: (r) => r.font || DEFAULT_FONT, size: (r) => r.size ?? 6, bold: (r) => !!r.bold, italic: (r) => !!r.italic,
  underline: (r) => !!r.underline, color: (r) => String(r.color || "#000000").toLowerCase(), baseline: (r) => r.baseline || 0 };
// The look of some runs (those a selection covers, or the caret's): each setting's value, or
// MIXED where they differ (undefined for no runs at all)
export const MIXED = "\u0000mixed";
export function lookOf(runs) {
  const out = {};
  for (const [k, f] of Object.entries(LOOK)) {
    const v = common(runs.map(f));
    out[k] = runs.length ? (v === undefined ? MIXED : v) : undefined;
  }
  return out;
}
// Bold, italic or underline as a switch, as word processors have it: on for all of them unless
// all of them have it already (some with it, some without: on)
export const switchedOn = (runs, key) => !(runs.length && runs.every((r) => !!r[key]));
// Raised or lowered text (base: SUPERSCRIPT or SUBSCRIPT): on unless all of it is already
export const scriptOn = (runs, base) => !(runs.length && runs.every((r) => (r.baseline || 0) === base));
// Whether a switch shows on: true (all of them), "mixed" (some) or false (none)
export function switchState(runs, has) {
  const n = runs.filter(has).length;
  return n && n === runs.length ? true : n ? "mixed" : false;
}
// Sets a run's raised or lowered text (0: neither)
export function setBaseline(r, base) {
  if (base) r.baseline = base;
  else delete r.baseline;
  return r;
}

// Cutting and pasting in a text: paragraphs of runs, positions [paragraph, character] ---------

// The paragraphs a range covers, cut to it, each with its own settings (for copying)
export function sliceText(paragraphs, range) {
  const ps = clone(paragraphs), r = ordered(range), out = [];
  for (let i = Math.max(r.start[0], 0); i <= r.end[0] && i < ps.length; i++) {
    const from = i === r.start[0] ? r.start[1] : 0, to = i === r.end[0] ? Math.min(r.end[1], paraLength(ps[i])) : paraLength(ps[i]);
    const runs = from < to ? cut(ps[i], from, to) : [];
    out.push({ ...ps[i], runs: runs.length ? runs : [{ ...emptyLike(ps[i], from) }] });
  }
  return out;
}
// A run with no letters in the look of the one at character c
function emptyLike(p, c) {
  let at = 0, hit = null;
  for (const r of p.runs || []) {
    hit = hit || r;
    if (c <= at + (r.t || "").length && (r.t || "").length) { hit = r; break; }
    at += (r.t || "").length;
  }
  return { ...(hit || {}), t: "" };
}
// Takes a range out of paragraphs (in place; lines it spans become one). Returns where it was
export function removeRange(paragraphs, range) {
  const r = ordered(range);
  const a = paragraphs[r.start[0]], b = paragraphs[r.end[0]];
  if (!a || !b) return r.start;
  const head = [], tail = [];
  let at = 0;
  for (const run of a.runs || []) {
    const t = run.t || "", end = at + t.length;
    if (at < r.start[1]) head.push({ ...run, t: t.slice(0, Math.max(0, r.start[1] - at)) });
    at = end;
  }
  at = 0;
  for (const run of b.runs || []) {
    const t = run.t || "", end = at + t.length;
    if (end > r.end[1]) tail.push({ ...run, t: t.slice(Math.max(0, r.end[1] - at)) });
    at = end;
  }
  const keep = [...head, ...tail].filter((x) => x.t);
  a.runs = keep.length ? keep : [emptyLike(a, r.start[1])];
  paragraphs.splice(r.start[0] + 1, r.end[0] - r.start[0]);
  merge(a);
  return r.start;
}
// Puts paragraphs (copied: sliceText) in at a position, in place. The first goes into the line
// there, the last takes the rest of that line. Returns the position after them
export function insertText(paragraphs, at, clip) {
  const p = paragraphs[at[0]];
  if (!p || !clip.length) return at;
  const before = [], after = [];
  let pos = 0;
  for (const run of p.runs || []) {
    const t = run.t || "";
    if (pos < at[1]) before.push({ ...run, t: t.slice(0, Math.max(0, at[1] - pos)) });
    if (pos + t.length > at[1]) after.push({ ...run, t: t.slice(Math.max(0, at[1] - pos)) });
    pos += t.length;
  }
  // A line's runs: those with letters, else one without in the first look offered (an empty
  // line keeps its own)
  const fill = (cands) => {
    const t = cands.filter((x) => x.t);
    return t.length ? t : cands.length ? [{ ...cands[0], t: "" }] : [{ t: "" }];
  };
  const lines = clip.map((c) => ({ ...clone(c), runs: clone(c.runs || []) }));
  const last = lines.length - 1, end = [at[0] + last, (last ? 0 : at[1]) + paraLength(lines[last])];
  if (!last) {
    p.runs = fill([...before, ...lines[0].runs, ...after]);
    merge(p);
    return end;
  }
  const rest = { ...p, runs: fill([...lines[last].runs, ...after]) };
  p.runs = fill([...before, ...lines[0].runs]);
  const middle = lines.slice(1, last).map((c) => ({ ...p, ...c, runs: fill(c.runs) }));
  for (const q of [p, ...middle, rest]) merge(q);
  paragraphs.splice(at[0] + 1, 0, ...middle, rest);
  return end;
}
// Plain text as paragraphs of one look (pasted from elsewhere)
export function plainParagraphs(text, look) {
  const settings = { ...look };
  delete settings.t;
  return String(text).replace(/\r\n?/g, "\n").split("\n").map((line) => ({ runs: [{ ...settings, t: line }] }));
}

// Every new text's font. On a computer without it (Windows, Linux) it's drawn with Arial or
// another font with the same letter widths (fonts.py), so it stays a font to choose
export const DEFAULT_FONT = "Helvetica";

// The fonts the font boxes offer: those on this computer, Helvetica, the font now and every font
// the figure's text uses, once each (any case), in alphabetical order (labapp's fontChoices). 7 Dec
// 2026: on Windows and Linux, which have no Helvetica, ▾ listed neither it (the font of every new
// text, ticked nowhere and not to be chosen back) nor the fonts of a figure made on another computer
export function fontChoices(installed, doc, now) {
  const others = [DEFAULT_FONT, now];
  const walk = (items) => {
    for (const it of items || []) {
      others.push(it.font);   // (a label's)
      for (const p of it.text?.paragraphs || []) for (const r of p.runs || []) others.push(r.font);
      walk(it.items);
    }
  };
  for (const pg of doc?.pages || []) walk(pg.items);
  for (const sym of doc?.symbols || []) walk(sym.items);
  return listFonts(installed, others);
}
