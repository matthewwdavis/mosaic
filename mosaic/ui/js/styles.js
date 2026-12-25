// Copying one object's look onto others (Copy style / Paste style, the Format Painter): whatever
// the target can take, as with PowerPoint's Format Painter. "No line" and "no fill" are copied too.
// Between two scale bars or two brackets, the whole look; between them and lines and shapes, what
// they have in common: a line's colour and width (a scale bar's colour and thickness), the
// outline, and a label's font, size, bold and italic (from a text box's text too). Pictures copy
// their transparency, border and its outline to pictures.
// A fused group (fuse.js) has the look it's drawn with, and how its outlines are fused goes with it to
// other groups that can fuse. A callout's look (callout.js) goes whole to other callouts, and its line to
// anything else; onto one, a line's look goes to its lines and frame. A title tab's look (tabs.js) goes whole to other
// title tabs, and a frame's to a frame as if it had none.
import { clone, shapeCatalog } from "./util.js";
import { canFuse, filled, fuseLook, fuseMembers, fusedIn, isLine, lineOf, roundOf } from "./fuse.js";
import { isBracket, isCallout, isLeader, lookOf, partOf, wearLook } from "./callout.js";
import { bracketStroke, keepBar, setLabelKey, upgradeItems } from "./brackets.js";
import { changeFrame, dress, frameAlone, isTabbed, tabLook, tabsOf, wearTab } from "./tabs.js";

const RUN_KEYS = ["font", "size", "bold", "italic", "color", "swatch", "underline"];
const PARA_KEYS = ["align", "line_spacing", "space_before", "space_after", "style"];   // with swatch and text style links
const BODY_KEYS = ["anchor_by", "shift"];   // what its words' place goes by, and their shift (wordplace.js)

const takesEnds = (it) => it.type === "line" || it.geom === "custom" || !!shapeCatalog.shapes[it.geom]?.open;
const pick = (o, keys) => Object.fromEntries(keys.filter((k) => o[k] !== undefined).map((k) => [k, clone(o[k])]));
const LABEL_KEYS = ["font", "size", "bold", "italic", "text_style", "gap"];   // a scale bar's or bracket's label
const BAR_KEYS = ["color", "swatch", "thickness", "ends", "opacity", "label"];   // a scale bar's own look
const put = (o, k, v) => { if (v === undefined || v === null) delete o[k]; else o[k] = clone(v); };
// A scale bar's or bracket's outline on a line or shape: round the lines, if it went round them
const lineOutline = (o) => {
  if (!o || o.lines === false) return null;
  const { lines, text, ...rest } = o;   // eslint-disable-line no-unused-vars
  return rest;
};

// An object's style; a group's is its first part's that has one, or a fused group's the look it's drawn
// with: {fuse: whether it's fused, its Round joins, whether its lines keep their colours, and their
// look (null: it has none)} beside that, for other groups
export function styleOf(it) {
  if (it.tab) {   // (its line, where it isn't the frame's; its words)
    const { tab, stroke, outline, ...rest } = it, { fill, text } = styleOf(rest);   // eslint-disable-line no-unused-vars
    return { ...(tab.join === false ? { stroke: clone(stroke ?? null), outline: clone(outline ?? null) } : {}), fill, ...(text ? { text } : {}), tab: tabLook(it) };
  }
  if (isTabbed(it)) return styleOf(frameAlone(it));
  if (isCallout(it)) {
    const line = partOf(it, "line1") || partOf(it, "open") || partOf(it, "frame") || partOf(it, "brace1") || partOf(it, "brace2");
    return { ...(line ? { stroke: clone(line.stroke), outline: clone(line.outline ?? null) } : {}), ...(line && isLeader(it) ? { arrow_start: clone(line.arrow_start ?? null), arrow_end: clone(line.arrow_end ?? null) } : {}), callout: lookOf(it) };
  }
  if (it.type === "group") {
    const parts = fusedIn(it), first = it.items.map(styleOf).find(Boolean) || null;
    if (!parts) return first && canFuse(it) ? { ...first, fuse: { on: false } } : first;
    const { edge, fill } = fuseLook(parts, it), line = parts.findLast(isLine), words = parts.map(styleOf).find((st) => st.text);
    return { object_style: null, stroke: clone(lineOf(edge) ?? null), outline: clone(edge?.outline ?? null), fill: clone(fill?.fill ?? null),
      ...(words ? { text: words.text } : {}),
      fuse: { on: true, round: roundOf(it), colors: !!it.fuse_colors, dashes: it.fuse_dashes === "joins" ? "joins" : !!it.fuse_dashes,
        ownLines: !!it.fuse_lines, ownFills: !!it.fuse_fills,
        hide: byIndex(it.fuse_hide, parts), lines: line ? { stroke: pick(line.stroke, LINE_KEYS), outline: clone(line.outline ?? null) } : null } };
  }
  if (it.type === "scalebar") {
    return { kind: "scalebar", bar: pick(it, BAR_KEYS), label: pick(it, LABEL_KEYS), outline: clone(it.outline ?? null),
      stroke: { color: it.color || "#ffffff", width: it.thickness ?? 2, ...(it.swatch ? { swatch: it.swatch } : {}) }, partial: true };
  }
  if (it.type === "bracket") {
    return { kind: "bracket", stroke: clone(bracketStroke(it)), outline: clone(it.outline ?? null), label: pick(it, LABEL_KEYS) };
  }
  if (it.type === "picture") return { opacity: it.opacity ?? 1, border: clone(it.border ?? null), outline: clone(it.outline ?? null) };
  const st = { object_style: it.object_style ?? null };   // with its object style's link
  if (it.geom !== "region") st.stroke = clone(it.stroke ?? null);   // an area fill has no line to copy
  st.outline = clone(it.outline ?? null);
  if (it.type === "shape") {
    st.fill = clone(it.fill ?? null);
    if (it.geom !== "region") st.rounding = it.rounding || 0;
    if (it.geom === "custom") st.round_joins = it.round_joins || 0;
    const para = it.text?.paragraphs?.find((p) => p.runs?.length);
    if (para) st.text = { run: pick(para.runs[0], RUN_KEYS), para: pick(para, PARA_KEYS), body: pick(it.text, BODY_KEYS) };
  }
  if (takesEnds(it)) {
    st.arrow_start = clone(it.arrow_start ?? null);
    st.arrow_end = clone(it.arrow_end ?? null);
  }
  return st;
}

// Paints a style onto an object (a group's parts each)
export function applyStyle(it, st) {
  if (st.tab && it.type === "group" && tabsOf(it).length) return tabsOf(it).forEach((x) => wearTab(it, x, st.tab));
  if (isTabbed(it)) return changeFrame(it, (base) => applyStyle(base, st));
  if (it.type === "scalebar") return onScaleBar(it, st);
  if (it.type === "bracket") return onBracket(it, st);
  if (isCallout(it)) return onCallout(it, st);
  if (it.type === "group") {
    if (st.fuse?.on && canFuse(it)) return fuseLike(it, st);
    it.items.forEach((k) => applyStyle(k, st));
    if (st.fuse && canFuse(it)) delete it.fuse;
    return;
  }
  if (it.type === "picture") {
    if (st.opacity !== undefined) it.opacity = st.opacity;
    if (st.border !== undefined) {   // (from another picture)
      put(it, "border", st.border);
      put(it, "outline", st.border ? st.outline : null);
    }
    return;
  }
  if (st.kind) {   // a scale bar's or bracket's look on a line or shape: line colour and width, outline
    if (st.stroke && it.geom !== "region") {
      it.stroke = st.partial ? { color: "#000000", width: 1, dash: "solid", cap: "flat", join: "round", opacity: 1, ...(it.stroke || {}),
        ...clone(st.stroke) } : clone(st.stroke);
    }
    if (st.outline !== undefined) it.outline = lineOutline(st.outline);
    return;
  }
  if (st.object_style !== undefined) {
    if (st.object_style) it.object_style = st.object_style;
    else delete it.object_style;
  }
  // A line keeps its own line rather than vanish; an area fill has none
  if (st.stroke !== undefined && it.geom !== "region" && (st.stroke || it.type !== "line")) it.stroke = clone(st.stroke);
  if (st.outline !== undefined) it.outline = clone(st.outline);
  if (it.type === "shape") {
    if (st.fill !== undefined) it.fill = clone(st.fill);
    if (st.rounding !== undefined && shapeCatalog.shapes[it.geom]?.corners) {
      if (st.rounding) it.rounding = st.rounding;
      else delete it.rounding;
    }
    if (st.round_joins !== undefined && it.geom === "custom") {
      if (st.round_joins) it.round_joins = st.round_joins;
      else delete it.round_joins;
    }
    if (st.text) {
      if (st.text.body && it.text) for (const k of BODY_KEYS) put(it.text, k, st.text.body[k]);   // (a style from before has none: they stay)
      for (const p of it.text?.paragraphs || []) {
        for (const k of PARA_KEYS) {
          if (k in st.text.para) p[k] = clone(st.text.para[k]);
          else delete p[k];
        }
        for (const r of p.runs || []) {
          for (const k of RUN_KEYS) {
            if (k in st.text.run) r[k] = clone(st.text.run[k]);
            else delete r[k];
          }
        }
      }
    }
  }
  if (st.arrow_start !== undefined && takesEnds(it)) {
    it.arrow_start = clone(st.arrow_start);
    it.arrow_end = clone(st.arrow_end);
  }
}

// Onto a title tab of a group: another's look, or what a shape or a text box has that one can take: its fill, its words'
// look and, on one that isn't joined to its frame, its line
export function applyToTab(g, it, st) {
  if (st.tab) return wearTab(g, it, st.tab);
  const { geom, path, rounding, stroke, outline } = it, had = clone(it.fill ?? null), by = it.text?.anchor_by;
  applyStyle(it, st);
  if (it.text && st.text?.body?.anchor_by === undefined && by !== undefined) it.text.anchor_by = by;   // (one going by the line box doesn't make the tab's words do)
  for (const [k, v] of Object.entries({ geom, path, rounding, ...(it.tab.join === false && st.stroke !== undefined ? {} : { stroke, outline }) })) if (v === undefined) delete it[k]; else it[k] = v;
  for (const k of ["object_style", "round_joins", "arrow_start", "arrow_end"]) delete it[k];
  if (it.tab.join === false && st.stroke !== undefined) it.tab.line = { ...(it.stroke ? { stroke: clone(it.stroke) } : {}), ...(it.outline ? { outline: clone(it.outline) } : {}) };
  if (st.fill !== undefined && JSON.stringify(had) !== JSON.stringify(it.fill ?? null)) it.tab.fill = "own";
  return dress(g, it);
}

// Onto a callout: another's look, or a line's on its lines and frame
function onCallout(g, st) {
  const sort = (kind) => (isLeader(kind) || isBracket(kind) ? kind : "flare");
  if (st.callout && sort(g.callout.kind) === sort(st.callout.kind || "flare")) return wearLook(g, st.callout);   // (a leader, a bracket and the others share their lines' look)
  const outline = st.kind ? lineOutline(st.outline) : st.outline;
  for (const name of ["frame", "open", "line1", "line2", "mark", "mark2", "brace1", "brace2"]) {
    const it = partOf(g, name);
    if (!it?.stroke) continue;
    if (st.stroke) it.stroke = { ...(st.partial ? it.stroke : {}), ...clone(st.stroke) };
    if (isLeader(g) && name === "line1" && !st.callout && st.arrow_start !== undefined) Object.assign(it, { arrow_start: clone(st.arrow_start), arrow_end: clone(st.arrow_end) });
    if (outline !== undefined) it.outline = outline && { ...clone(outline), ...(name === "frame" ? { type: "both_filled" } : {}) };
  }
}

// A group fused as another is, with its look: its shapes take the line round that one and its fill,
// one with no fill staying open unless none has any, and its lines that one's lines' outline and,
// unless they keep their own, colour (with none there, a line in the old line's colour has the new
// one's). Each line keeps its thickness, dashes and arrowheads, and a shape with nothing else its
// line. A picture's border takes the line as a shape's does (it keeps its border where there's no line
// to take, so it stays in the outline), and the outline round it; it has no fill to take. Whose look it
// has is Automatic again
const LINE_KEYS = ["color", "swatch", "opacity"];
// What's left out of a fused group's line (fuse_hide), by its objects' places among them rather than their
// ids, to give another group: the same parts of its objects there, where they're the same kind of object
const kindOf = (it) => (isLine(it) ? "line" : "closed");
function byIndex(hide, parts) {
  if (!hide?.length) return null;
  const at = (v) => (typeof v === "string" ? { i: parts.findIndex((p) => p.id === v) } : v);
  const out = hide.map(([id, a, b]) => [parts.findIndex((p) => p.id === id), at(a), at(b)])
    .filter(([i, a, b]) => i >= 0 && a?.i !== -1 && b?.i !== -1).map(([i, a, b]) => [{ i, kind: kindOf(parts[i]) }, a, b]);
  return out.length ? out : null;
}
function fromIndex(hide, parts) {
  const id = (v) => (v && typeof v === "object" ? parts[v.i]?.id : v);
  const out = hide.filter(([m, a, b]) => parts[m.i] && kindOf(parts[m.i]) === m.kind && id(a) !== undefined && id(b) !== undefined)
    .map(([m, a, b]) => [parts[m.i].id, id(a), id(b)]);
  return out.length ? out : null;
}
function fuseLike(g, st) {
  const { round, colors, dashes, hide, lines, ownLines, ownFills } = st.fuse;
  g.fuse = true;
  put(g, "fuse_round", round || null);
  put(g, "fuse_colors", colors || null);
  if (dashes) g.fuse_dashes = dashes === "joins" ? "joins" : true; else if (g.fuse_dashes) g.fuse_dashes = false;   // (unticked, it stays so: main.fuseDashes)
  for (const [key, on] of [["fuse_lines", ownLines], ["fuse_fills", ownFills]]) if (on) g[key] = true; else if (g[key]) g[key] = false;   // (and main.fuseOwn)
  delete g.fuse_line;
  delete g.fuse_fill;
  const parts = fuseMembers(g.items), shapes = parts.filter((it) => !isLine(it)), before = lineOf(fuseLook(parts).edge)?.color;
  put(g, "fuse_hide", hide?.length ? fromIndex(hide, parts) : null);
  const open = !shapes.some(filled), now = lines?.stroke || (st.stroke && pick(st.stroke, LINE_KEYS));
  const last = shapes.findLast((it) => it.type !== "picture");
  for (const it of shapes) {
    if (it.type === "picture") {
      if (!st.stroke) continue;
      it.border = { ...clone(st.stroke), ...(it.border?.fade ? { fade: true } : {}) };
      put(it, "outline", clone(st.outline));
      continue;
    }
    delete it.object_style;
    if (!st.fill || filled(it) || (open && it === last)) it.fill = clone(st.fill);
    if (st.stroke || filled(it)) it.stroke = clone(st.stroke);
    it.outline = clone(st.outline);
  }
  for (const it of parts.filter(isLine)) {
    delete it.object_style;
    if (lines) it.outline = clone(lines.outline);
    if (!now || colors || (!lines && it.stroke.color !== before)) continue;
    const { swatch, ...rest } = it.stroke;   // eslint-disable-line no-unused-vars
    it.stroke = { ...rest, ...clone(now) };
  }
}

// A label's look from a style: a scale bar's or bracket's whole, or a text box's font, size, bold
// and italic
function labelOf(st) {
  if (st.label) return { whole: true, look: st.label };
  const run = st.text?.run;
  return run ? { whole: false, look: pick(run, ["font", "size", "bold", "italic"]) } : null;
}
function putLabel(it, st) {
  const lab = labelOf(st);
  if (!lab) return;
  for (const k of lab.whole ? LABEL_KEYS : Object.keys(lab.look)) {
    if (["font", "size", "bold", "italic"].includes(k)) setLabelKey(it, k, lab.look[k] ?? null);   // (a rich label's letters too)
    else put(it, k, lab.look[k]);
  }
}
// Onto a scale bar: another's whole look, or a line's colour and width as its colour and thickness
function onScaleBar(it, st) {
  if (st.kind === "scalebar") for (const k of BAR_KEYS) put(it, k, st.bar[k]);
  else if (st.stroke) {
    it.color = st.stroke.color;
    put(it, "swatch", st.stroke.swatch);
    it.thickness = st.stroke.width;
  }
  if (st.outline !== undefined) it.outline = clone(st.outline);
  putLabel(it, st);
}
// Onto a bracket (its bar staying put): another's whole look, or a line's (it keeps a line)
function onBracket(it, st) {
  upgradeItems([it]);
  keepBar(it, (b) => {
    if (st.stroke) b.stroke = st.partial ? { ...b.stroke, ...clone(st.stroke) } : clone(st.stroke);
    if (st.outline !== undefined) b.outline = clone(st.outline);
    putLabel(b, st);
  });
}
