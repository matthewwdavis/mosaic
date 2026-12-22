// Object styles: named looks for lines and shapes saved in the figure (doc.object_styles: [{id,
// name, stroke, fill, outline, arrow_start, arrow_end, aspects}], each with only what the object it
// was made from has: a line's style has no fill, a closed shape's no arrowheads). An object using
// one has object_style: id and keeps the look on itself. A change made to one object stays as an
// override: when the style changes, only what still matches the old style follows, field by field
// for the line, fill and outline (colour, width, dashes...), whole for the arrowheads.
//
// Aspects (2026-12-07): a style sets only the aspects ticked for it (ASPECTS: the line's colour,
// transparency, width, dashes, ends and corners; the fill's colour and transparency; the outline's
// colour, width and sides; the arrowheads). aspects: [keys] lists the ticked ones; absent (every
// style before then, and any with all ticked) means all. Applying a style, checking whether an
// object still matches it and following a changed style all go by the ticked aspects only; the
// rest stays as each object has it. The style keeps every value it was made with, ticked or not,
// so an aspect ticked later has a value to give.
import { clone, shapeCatalog } from "./util.js";

export const KEYS = ["stroke", "fill", "outline", "arrow_start", "arrow_end"];
// (absent even_dashes is even dashes: model.py)
const PART_DEFAULTS = { opacity: 1, swatch: null, even_dashes: true, dash: "solid", dash_spacing: 1 };
const same = (a, b) => JSON.stringify(a ?? null) === JSON.stringify(b ?? null);
const samePart = (k, a, b) => JSON.stringify(a ?? PART_DEFAULTS[k] ?? null) === JSON.stringify(b ?? PART_DEFAULTS[k] ?? null);

// The aspects, by group. A part's first aspect (presence) is whether it has one at all ("no
// line", "no fill", "no outline") with every field the others don't name (its colour, swatch,
// gradient...); the others name their fields. The arrowheads go whole.
export const ASPECT_GROUPS = [
  { key: "stroke", name: "Line", aspects: [
    { key: "line_color", short: "colour", name: "Colour", presence: true },
    { key: "line_opacity", short: "transparency", name: "Transparency", fields: ["opacity"] },
    { key: "line_width", short: "width", name: "Width", fields: ["width"] },
    { key: "line_dash", short: "dashes", name: "Dashes", fields: ["dash", "dash_spacing", "even_dashes"] },
    { key: "line_cap", short: "ends", name: "Ends", fields: ["cap"] },
    { key: "line_join", short: "corners", name: "Corners", fields: ["join"] }] },
  { key: "fill", name: "Fill", aspects: [
    { key: "fill_color", short: "colour", name: "Colour or gradient", presence: true },
    { key: "fill_opacity", short: "transparency", name: "Transparency", fields: ["opacity"] }] },
  { key: "outline", name: "Outline", aspects: [
    { key: "outline_color", short: "colour", name: "Colour and transparency", presence: true },
    { key: "outline_width", short: "width", name: "Width", fields: ["width"] },
    { key: "outline_sides", short: "sides", name: "Sides and gaps", fields: ["type"] }] },
  { key: "arrows", name: "Arrowheads", aspects: [
    { key: "arrowheads", short: "arrowheads", name: "Arrowheads at each end", whole: ["arrow_start", "arrow_end"] }] },
];
for (const g of ASPECT_GROUPS) for (const a of g.aspects) { a.group = g; if (!a.whole) a.part = g.key; }
export const ASPECTS = ASPECT_GROUPS.flatMap((g) => g.aspects);
const BY_KEY = new Map(ASPECTS.map((a) => [a.key, a]));
const NAMED = Object.fromEntries(ASPECT_GROUPS.map((g) => [g.key, g.aspects.flatMap((a) => a.fields || [])]));
const partsOf = (asp) => asp.whole || [asp.part];

// The fields one aspect covers in these parts (a presence aspect: all the others don't name)
function fieldsOf(asp, ...vals) {
  if (asp.fields) return asp.fields;
  const named = new Set(NAMED[asp.part]);
  return [...new Set(vals.flatMap((v) => (v && typeof v === "object" ? Object.keys(v) : [])))].filter((k) => !named.has(k));
}

// What an object's look can have: lines and shapes have a line (not area fills) and an outline;
// shapes a fill; lines and open shapes arrowheads
export function takes(it, key) {
  if (it.type !== "line" && it.type !== "shape") return false;
  // (a callout's objects: the fill between its lines is a fill alone, and its frame's fill an object of its own)
  if (it.part === "area" || it.part === "fill") return key === "fill";
  if (it.part && key === "fill") return it.part === "mark" && !it.stroke;
  if (key === "stroke") return it.geom !== "region";
  if (key === "fill") return it.type === "shape";
  if (key === "arrow_start" || key === "arrow_end") return it.type === "line" || it.geom === "custom" || !!shapeCatalog.shapes[it.geom]?.open;
  return true;
}
const takesAspect = (it, asp) => takes(it, partsOf(asp)[0]);

// A style's look, from an object
export function formatOf(it) {
  const f = {};
  for (const k of KEYS) if (takes(it, k)) f[k] = clone(it[k] ?? null);
  return f;
}

// The aspects a style has values for (a line's style no fill's), in order
export function aspectsOf(style) {
  return ASPECTS.filter((a) => partsOf(a).some((k) => k in style));
}
// Whether a style sets this aspect (absent aspects: all)
export function isTicked(style, key) {
  const asp = BY_KEY.get(key);
  return !!asp && partsOf(asp).some((k) => k in style) && (!Array.isArray(style.aspects) || style.aspects.includes(key));
}
export function tickedAspects(style) {
  return aspectsOf(style).filter((a) => isTicked(style, a.key));
}
// A style's aspects set to these keys (only those it has values for): absent when that's all of them
export function setAspects(style, keys) {
  const want = new Set(keys), all = aspectsOf(style);
  const on = all.filter((a) => want.has(a.key)).map((a) => a.key);
  if (on.length === all.length) delete style.aspects;
  else style.aspects = on;
  return style;
}

// One aspect from `src` (a style's look, or an object's) onto `tgt`. A part the target lacks comes
// whole when its presence is given (the line a style gives an object with none brings its width
// too); otherwise only a part already there changes. fillGaps: a part the target lacks comes whole
// for any aspect (a style updated from an object, which has no values of its own to keep)
function takeAspect(tgt, src, asp, fillGaps = false) {
  if (asp.whole) {
    for (const k of asp.whole) tgt[k] = clone(src[k] ?? null);
    return;
  }
  const k = asp.part, a = tgt[k] ?? null, s = src[k] ?? null;
  if (s === null) {
    if (asp.presence) tgt[k] = null;
    return;
  }
  if (a === null) {
    if (asp.presence || fillGaps) tgt[k] = clone(s);
    return;
  }
  const next = { ...a };
  for (const p of fieldsOf(asp, a, s)) {
    if (s[p] === undefined) delete next[p];
    else next[p] = clone(s[p]);
  }
  tgt[k] = next;
}

// Whether two looks agree in one aspect (a field aspect of a part one of them lacks: nothing to
// differ in; its presence aspect says whether they differ there)
function sameAspect(a, s, asp) {
  if (asp.whole) return asp.whole.every((k) => same(a[k], s[k]));
  const x = a[asp.part] ?? null, y = s[asp.part] ?? null;
  if (x === null || y === null) return asp.presence ? x === y : true;
  return fieldsOf(asp, x, y).every((p) => samePart(p, x[p], y[p]));
}

// These aspects of a style onto an object (a group's parts each), the link left as it is
export function applyAspects(it, style, keys) {
  if (it.type === "group") { it.items.forEach((k) => applyAspects(k, style, keys)); return; }
  if (it.type !== "line" && it.type !== "shape") return;
  for (const key of keys) {
    const asp = BY_KEY.get(key);
    if (asp && takesAspect(it, asp) && partsOf(asp).some((k) => k in style)) takeAspect(it, style, asp);
  }
}

// An object takes a style: its ticked aspects (what the object can have); the rest stays its own
export function applyObjectStyle(it, style) {
  if (it.type === "group") { it.items.forEach((k) => applyObjectStyle(k, style)); return; }
  if (it.type !== "line" && it.type !== "shape") return;
  it.object_style = style.id;
  applyAspects(it, style, tickedAspects(style).map((a) => a.key));
}

// The look an object would have with a style (for pictures of the choices), the object untouched
export function lookWith(it, style) {
  const look = { type: it.type, geom: it.geom };
  for (const k of KEYS) look[k] = clone(it[k] ?? null);
  if (style) applyAspects(look, style, tickedAspects(style).map((a) => a.key));
  delete look.type;
  delete look.geom;
  return look;
}

// Whether an object differs from its style in any aspect the style sets
export function differs(it, style) {
  return tickedAspects(style).some((asp) => takesAspect(it, asp) && !sameAspect(it, style, asp));
}

// A style takes an object's look in the aspects it sets ("Update the style to match"); the others
// keep their values. A part the style didn't have comes whole, with its aspects ticked
export function takeLook(style, it) {
  const f = formatOf(it), keep = tickedAspects(style).map((a) => a.key);
  const fresh = KEYS.filter((k) => k in f && !(k in style));
  for (const k of fresh) style[k] = clone(f[k]);
  for (const asp of ASPECTS) {
    if (!keep.includes(asp.key) || !partsOf(asp).every((k) => k in f)) continue;
    takeAspect(style, f, asp, true);
  }
  if (Array.isArray(style.aspects)) {
    const added = ASPECTS.filter((a) => partsOf(a).some((k) => fresh.includes(k))).map((a) => a.key);
    setAspects(style, [...keep, ...added]);
  }
  return style;
}

// Every line and shape in the figure, symbols' objects included
export function styledObjects(doc) {
  const out = [];
  const walk = (items) => items.forEach((it) => { if (it.type === "group") walk(it.items); else out.push(it); });
  for (const pg of doc.pages || []) walk(pg.items);
  for (const sym of doc.symbols || []) walk(sym.items);
  return out;
}

// A style changed from `old` to `neu`: in the objects using it, what still matched the old style
// follows, field by field within the aspects the style sets; overrides and the rest stay
export function restyle(doc, old, neu) {
  const asps = tickedAspects(neu);
  for (const it of styledObjects(doc)) {
    if (it.object_style !== old.id) continue;
    for (const asp of asps) {
      if (!takesAspect(it, asp)) continue;
      if (asp.whole) {
        for (const k of asp.whole) if ((k in old || k in neu) && same(it[k], old[k])) it[k] = clone(neu[k] ?? null);
        continue;
      }
      const k = asp.part, a = it[k] ?? null, o = old[k] ?? null, n = neu[k] ?? null;
      const mine = asps.filter((x) => x.part === k);   // (this part's aspects the style sets)
      if (a === null || o === null || n === null) {
        // Having a part or not follows if the object had it as the old style did, in all it sets
        if (asp.presence) {
          if (a === null || o === null ? a === o : mine.every((x) => sameAspect({ [k]: a }, { [k]: o }, x))) it[k] = clone(n);
        } else if (!mine.some((x) => x.presence) && a !== null && n !== null) takeAspect(it, neu, asp);   // (no old values to have kept to)
        continue;
      }
      const next = { ...a };
      for (const p of fieldsOf(asp, a, o, n)) {
        if (!samePart(p, a[p], o[p])) continue;
        if (n[p] === undefined) delete next[p];
        else next[p] = clone(n[p]);
      }
      it[k] = next;
    }
  }
}

// What a style sets, by group: [{group, all (every aspect of the group it has), shorts}] for the
// groups with any ticked
export function aspectSummary(style) {
  const have = aspectsOf(style);
  return ASPECT_GROUPS.map((g) => {
    const mine = have.filter((a) => a.group === g), on = mine.filter((a) => isTicked(style, a.key));
    return { group: g, all: on.length === mine.length, shorts: on.map((a) => a.short) };
  }).filter((x) => x.shorts.length);
}
const list = (words) => (words.length < 2 ? words.join("") : `${words.slice(0, -1).join(", ")} and ${words[words.length - 1]}`);
// "line width and dashes; fill": what a style sets, in words
export function aspectWords(style) {
  return aspectSummary(style).map(({ group, all, shorts }) => (group.key === "arrows" ? "arrowheads"
    : all ? group.name.toLowerCase() : `${group.name.toLowerCase()} ${list(shorts)}`)).join("; ");
}
// Whether a style sets everything it has
export const setsAll = (style) => tickedAspects(style).length === aspectsOf(style).length;

// (the Style tab's names for dashes: inspector.js)
const DASH_NAMES = { solid: "Solid", sysDot: "Round dot", sysDash: "Short dash", dash: "Dash", dashDot: "Dash dot", lgDash: "Long dash",
  lgDashDot: "Long dash dot", lgDashDotDot: "Long dash dot dot", dot: "Dot" };
// "1 pt line, filled": a style's look in words (what it sets)
export function describeLook(st) {
  const on = (k) => isTicked(st, k), parts = [];
  if ("stroke" in st) {
    if (on("line_color") && !st.stroke) parts.push("no line");
    else if (st.stroke && (on("line_width") || on("line_dash"))) {
      const d = st.stroke.dash, dash = on("line_dash") && d && d !== "solid" ? `${(DASH_NAMES[d] || "dashed").toLowerCase()} ` : "";
      if (on("line_width") || dash) parts.push(`${on("line_width") ? `${+(st.stroke.width ?? 1).toFixed(2)} pt ` : ""}${dash}line`);
    }
  }
  if ("fill" in st && on("fill_color")) parts.push(st.fill ? (st.fill.gradient ? "gradient fill" : "filled") : "no fill");
  if (on("outline_color") && st.outline?.width) parts.push("outlined");
  if (on("arrowheads") && (st.arrow_end || st.arrow_start)) parts.push("arrowheads");
  return parts.join(", ");
}

// One aspect's value in a style, in words (for the tick boxes)
const CAPS = { round: "Round", flat: "Flat", square: "Square" }, JOINS = { round: "Round", miter: "Sharp", bevel: "Bevelled" };
const HEAD_NAMES = { triangle: "triangle", stealth: "stealth", arrow: "open arrow", oval: "circle", diamond: "diamond", bar: "bar",
  half: "half arrow", open_circle: "open circle", open_triangle: "open triangle" };
const pct = (op) => `${Math.round((1 - (op ?? 1)) * 100)}% transparent`;
const num = (v) => +(+v).toFixed(2);
export function aspectValue(style, key, swatchName = () => null) {
  const asp = BY_KEY.get(key);
  if (asp.whole) {
    const head = (h) => (h ? HEAD_NAMES[h.type] || h.type : "none");
    return `Start: ${head(style.arrow_start)}; end: ${head(style.arrow_end)}`;
  }
  const v = style[asp.part];
  const none = { stroke: "No line", fill: "No fill", outline: "No outline" }[asp.part];
  if (!v) return asp.presence ? none : `(${none.toLowerCase()})`;
  const colour = (c, sw) => (sw && swatchName(sw) ? `${swatchName(sw)} (${(c || "").toUpperCase()})` : (c || "#000000").toUpperCase());
  switch (key) {
    case "line_color": return colour(v.color, v.swatch);
    case "line_opacity": case "fill_opacity": return pct(v.opacity);
    case "line_width": return `${num(v.width ?? 1)} pt`;
    case "line_dash": {
      const name = typeof v.dash === "string" ? DASH_NAMES[v.dash] || v.dash : "Custom";
      return v.dash && v.dash !== "solid" && (v.dash_spacing ?? 1) !== 1 ? `${name}, spacing ${Math.round(v.dash_spacing * 100)}%` : name;
    }
    case "line_cap": return CAPS[v.cap || "flat"] || v.cap;
    case "line_join": return JOINS[v.join || "round"] || v.join;
    case "fill_color": return v.gradient ? `${v.gradient.type === "radial" ? "Radial" : "Linear"} gradient` : colour(v.color, v.swatch);
    case "outline_color": return `${colour(v.color, v.swatch)}${(v.opacity ?? 1) < 1 ? `, ${pct(v.opacity)}` : ""}`;
    case "outline_width": return `${num(v.width ?? 1)} pt`;
    case "outline_sides": return { outside: "Outside", inside: "Inside", both: "Both sides", both_filled: "Both sides",
      outside_only: "Outside", left: "Left side", right: "Right side" }[(v.type || "outside").replace(/_gaps$/, "")] || v.type;
    default: return "";
  }
}
// The colour an aspect shows as a chip beside its value, if any
export function aspectColour(style, key) {
  if (key === "line_color") return style.stroke?.color || null;
  if (key === "fill_color") return style.fill && !style.fill.gradient ? style.fill.color || null : null;
  if (key === "outline_color") return style.outline?.color || null;
  return null;
}
