// The text being typed in a box (canvas.js's editor) as HTML, and back as paragraphs of runs
// (textformat.js). One model: the runs. The editor shows them as a div per paragraph (data-para:
// the paragraph's own settings) holding a span per run (data-run: all the run's settings; its
// style: runCss, the look they give). Formatting never changes the HTML itself: a change goes into
// the runs and the editor is filled again from them (canvas.retype), so the browser's own editing
// commands (execCommand bold and the like, which took a span's look off and left its data-run
// saying bold: 7 Dec 2026, bold coming back when typing ended) are never used. Typing is left to
// the browser, which may still add elements of its own (the look of a deleted selection kept for
// what's typed next, a word dragged); reading back, each letter takes its run's settings, corrected
// to the look it is shown with (computed style). What's committed is what was seen.
//
// Elements marked data-decor (marks drawn over words, such as spelling underlines) are not text's
// look: reading passes through them.

import { sameSettings } from "./textformat.js";
import { h } from "./util.js";

// Raised and lowered text: its baseline as a fraction of the text size (PowerPoint's defaults),
// drawn at 2/3 of the size (textlayout.py's SCRIPT_SCALE)
export const SUPERSCRIPT = 0.3, SUBSCRIPT = -0.25, SCRIPT_SCALE = 2 / 3;
// What a run with no settings looks like (textlayout.py's DEFAULT_RUN)
export const BASE_LOOK = { font: "Helvetica", size: 6 };
// A run's look in the editor: the settings that show while typing
export const SHOWN_KEYS = ["font", "size", "bold", "italic", "underline", "color", "baseline"];
const ZWSP = /\u200b/g;

// The CSS for a run at k px per point. A run without a colour takes the editor's (black, or a
// bracket's line colour)
export function runCss(r, k) {
  const fam = String(r.font || "Helvetica").replace(/["\\]/g, "\\$&"), size = r.size ?? 6, base = r.baseline || 0;
  return { fontFamily: `"${fam}", Helvetica, Arial, sans-serif`, fontWeight: r.bold ? "700" : "400",
    fontStyle: r.italic ? "italic" : "normal", textDecoration: r.underline ? "underline" : "none",
    color: r.color || "", fontSize: `${size * (base ? SCRIPT_SCALE : 1) * k}px`,
    verticalAlign: base ? `${base * size * k}px` : "baseline" };
}
// A run's span: its settings (all but its letters) and its look
export function runSpan(r, text, k, extra = {}) {
  const look = { ...r };
  delete look.t;
  return h("span", { "data-run": JSON.stringify(look), ...extra, style: runCss(r, k) }, text);
}
// The editor filled with a text's paragraphs. An empty line keeps its run's settings (data-base)
export function fillEditor(root, text, k) {
  root.replaceChildren(...(text.paragraphs || []).map((p) => {
    const own = { ...p };
    delete own.runs;
    delete own.align;
    const runs = (p.runs || []).filter((r) => r.t !== undefined);
    const first = { ...(runs[0] || {}) };
    delete first.t;
    const div = h("div", { "data-para": JSON.stringify(own), "data-base": JSON.stringify(first),
      style: { textAlign: { l: "left", ctr: "center", r: "right" }[p.align || "l"] } });
    if (!runs.length || runs.every((r) => !r.t)) div.append(h("br"));
    for (const r of runs) {
      String(r.t).split("\n").forEach((part, i) => {
        if (i) div.append(h("br"));
        if (part) div.append(runSpan(r, part, k));
      });
    }
    return div;
  }));
}
// Every run's look again at another zoom (k px per point)
export function restyle(root, k) {
  for (const span of root.querySelectorAll("span[data-run]")) Object.assign(span.style, runCss(JSON.parse(span.dataset.run), k));
}
// Whether the editor holds only what fillEditor makes (and typing into its spans): divs of run
// spans, line breaks and text
export function canonical(root) {
  for (const n of root.childNodes) {
    if (n.nodeType === 3 && n.textContent) return false;
    if (n.nodeType !== 1) continue;
    if (n.tagName !== "DIV" || !n.dataset.para) return false;
    for (const c of n.childNodes) {
      if (c.nodeType === 3 ? !!c.textContent : c.nodeType === 1 && c.tagName !== "BR" && !(c.tagName === "SPAN" && c.dataset.run
        && [...c.childNodes].every((x) => x.nodeType === 3 || x.tagName === "BR"))) return false;
    }
  }
  return true;
}

// Colours as #rrggbb (computed styles give rgb())
export function hexOf(css) {
  const m = /rgba?\(\s*([\d.]+)[,\s]+([\d.]+)[,\s]+([\d.]+)/.exec(css || "");
  if (!m) return /^#[0-9a-f]{6}$/i.test(css || "") ? css.toLowerCase() : null;
  return `#${m.slice(1, 4).map((v) => Math.round(Number(v)).toString(16).padStart(2, "0")).join("")}`;
}
// A font list's first font ("Arial Narrow", Helvetica, sans-serif → Arial Narrow)
export function firstFamily(css) {
  const m = /^\s*(?:"((?:[^"\\]|\\.)*)"|'((?:[^'\\]|\\.)*)'|([^,]*))/.exec(css || "");
  return ((m && (m[1] ?? m[2] ?? m[3])) || "").replace(/\\(.)/g, "$1").trim();
}
const weightOf = (w) => (w === "bold" || w === "bolder" ? 700 : w === "normal" || w === "lighter" ? 400 : Number(w) || 400);
const round2 = (v) => Math.round(v * 100) / 100;

// Reads the editor's text back. k: px per point, as filled. Returns {paragraphs, pieces, blocks}:
// pieces[p] lists each text node and counted break with the character it starts at, and blocks
// gives the paragraph each of the editor's own children is in (for toPosition and toPoint).
// Zero-width spaces (a caret's look waiting to be typed: canvas.pendingStyle) aren't text
export function readEditor(root, oldText, k) {
  const firstRun = oldText?.paragraphs?.find((p) => p.runs?.length)?.runs?.[0] || BASE_LOOK;
  const looks = makeLooks(root, k);
  const paragraphs = [], pieces = [], blocks = new Map();
  const tops = [...root.childNodes].filter((n) => n.nodeType === 1 || (n.nodeType === 3 && n.textContent));
  const groups = [];
  let loose = [];
  for (const n of tops) {
    if (n.nodeType === 1 && ["DIV", "P"].includes(n.tagName)) {
      if (loose.length) { groups.push({ block: null, nodes: loose }); loose = []; }
      groups.push({ block: n, nodes: [...n.childNodes] });
    } else loose.push(n);
  }
  if (loose.length) groups.push({ block: null, nodes: loose });
  groups.forEach(({ block, nodes }, pi) => {
    for (const n of block ? [block] : nodes) blocks.set(n, pi);
    const oldP = oldText?.paragraphs?.[pi] || oldText?.paragraphs?.[oldText.paragraphs.length - 1] || {};
    const base = baseOf(block, firstRun);
    const runs = [], here = [];
    let at = 0;
    const walk = (node) => {
      if (node.nodeType === 3) {
        const t = node.textContent.replace(ZWSP, "").replace(/\u00a0/g, " ");
        here.push({ node, at, len: t.length });
        if (t) { runs.push({ ...looks(node.parentNode, base), t }); at += t.length; }
        return;
      }
      if (node.nodeType !== 1) return;
      if (node.tagName === "BR") {
        if (node.nextSibling || node.previousSibling) {
          here.push({ node, at, len: 1, br: true });
          runs.push({ t: "\n", br: true });
          at += 1;
        }
        return;
      }
      for (const c of node.childNodes) walk(c);
    };
    for (const n of nodes) walk(n);
    // A line break has no look of its own: the letters' before it (else after it)
    runs.forEach((r, i) => {
      if (!r.br) return;
      const near = runs.slice(0, i).reverse().find((x) => !x.br) || runs.slice(i + 1).find((x) => !x.br) || base;
      runs[i] = { ...near, t: "\n" };
    });
    // Neighbours with the same settings become one run
    const merged = [];
    for (const r of runs) {
      const last = merged[merged.length - 1];
      if (last && sameSettings(last, r)) last.t += r.t;
      else merged.push({ ...r });
    }
    // A line's own settings (fillEditor), which a new line made with Enter copies; else the old
    // paragraph's in its place
    const own = block?.dataset.para ? JSON.parse(block.dataset.para) : { ...oldP };
    delete own.runs;
    const align = block ? { left: "l", center: "ctr", right: "r" }[block.style.textAlign] : null;
    paragraphs.push({ ...own, align: align || own.align || "l", runs: merged.length ? merged : [{ ...base, t: "" }] });
    pieces.push(here);
  });
  if (!paragraphs.length) {
    const base = baseOf(null, firstRun);
    paragraphs.push({ align: "l", runs: [{ ...base, t: "" }] });
    pieces.push([]);
  }
  return { paragraphs, pieces, blocks };
}

// What letters outside any run have underneath what they show: their line's first run's (an empty
// line's own: data-base), else the text's first run's
export function baseOf(line, firstRun) {
  const base = line?.dataset?.base ? JSON.parse(line.dataset.base) : { ...(firstRun || BASE_LOOK) };
  delete base.t;
  return base;
}
// The look typing takes at a point (el: caretElement), as shown
export function lookAt(root, el, oldText, k) {
  let line = el;
  while (line && line.parentNode !== root) line = line.parentNode;
  const look = makeLooks(root, k)(el, baseOf(line, oldText?.paragraphs?.find((p) => p.runs?.length)?.runs?.[0]));
  delete look.t;
  return look;
}

// looks(el, base): the settings of the letters directly in el: the nearest run span's (data-run)
// over base, each shown setting corrected to the look el gives them. Remembered per element
export function makeLooks(root, k) {
  const memo = new Map();
  const rootColor = hexOf(getComputedStyle(root).color) || "#000000";
  const looks = (el, base) => {
    while (el && el !== root && el.dataset?.decor !== undefined) el = el.parentNode;   // (marks over words)
    if (!el || el.nodeType !== 1) el = root;
    const key = el === root || !root.contains(el) ? null : el;
    if (key && memo.has(key)) return { ...memo.get(key) };
    // What the run says it is
    // (a run's settings are all in its data-run: the base only for letters outside any run)
    const chain = [];
    for (let n = el; n && n !== root; n = n.parentNode) if (n.dataset?.run) chain.unshift(JSON.parse(n.dataset.run));
    const r = chain.length ? Object.assign({}, ...chain) : { ...base };
    delete r.t;
    // What it shows
    const cs = getComputedStyle(el);
    const bold = weightOf(cs.fontWeight) >= 600, italic = /italic|oblique/.test(cs.fontStyle);
    if (bold !== !!r.bold) r.bold = bold;
    if (italic !== !!r.italic) r.italic = italic;
    let underline = false, raised = 0;
    for (let n = el; n && n !== root.parentNode; n = n.parentNode) {
      if (n.nodeType !== 1 || n.dataset?.decor !== undefined) continue;
      const s = n === el ? cs : getComputedStyle(n);
      if (/underline/.test(s.textDecorationLine || s.textDecoration || "")) underline = true;
      if (!raised && n !== root && s.verticalAlign && s.verticalAlign !== "baseline") {
        // (a run span's own rise is its baseline; anything else raised or lowered is super- or subscript)
        if (n.dataset?.run) raised = Math.sign(JSON.parse(n.dataset.run).baseline || 0) || 0;
        else raised = /super|text-top|top/.test(s.verticalAlign) || parseFloat(s.verticalAlign) > 0 ? 1
          : /sub|text-bottom|bottom/.test(s.verticalAlign) || parseFloat(s.verticalAlign) < 0 ? -1 : 0;
      }
    }
    if (underline !== !!r.underline) r.underline = underline;
    if (raised !== Math.sign(r.baseline || 0)) {
      if (raised) r.baseline = raised > 0 ? SUPERSCRIPT : SUBSCRIPT;
      else delete r.baseline;
    }
    const scale = r.baseline ? SCRIPT_SCALE : 1, px = parseFloat(cs.fontSize);
    if (k > 0 && px > 0) {
      const want = (r.size ?? 6) * scale * k;
      if (Math.abs(px - want) > 0.01 + want * 0.002) r.size = round2(px / (k * scale));
    }
    const fam = firstFamily(cs.fontFamily);
    if (fam && fam.toLowerCase() !== String(r.font || "Helvetica").toLowerCase()) r.font = fam;
    const colour = hexOf(cs.color);
    if (colour && colour !== String(r.color || rootColor).toLowerCase()) {
      r.color = colour;
      delete r.swatch;   // (a colour of its own now, not the swatch's)
    }
    if (key) memo.set(key, { ...r });
    return r;
  };
  return looks;
}

// A point in the editor (a node and an offset in it) as a position [paragraph, character]
export function toPosition({ pieces, blocks }, root, node, offset) {
  let top = node === root ? root.childNodes[Math.min(offset, root.childNodes.length - 1)] : node;
  while (top && top.parentNode !== root) top = top.parentNode;
  const p = blocks.get(top) ?? pieces.length - 1, here = pieces[p] || [];
  if (node.nodeType === 3) {
    const piece = here.find((x) => x.node === node);
    if (piece) return [p, piece.at + node.textContent.slice(0, offset).replace(ZWSP, "").length];
  }
  // Between nodes: where the first piece of text at or after it starts, else the paragraph's end
  const point = document.createRange();
  point.setStart(node, offset);
  for (const x of here) if (point.comparePoint(x.node, 0) >= 0) return [p, x.at];
  const last = here[here.length - 1];
  return [p, last ? last.at + last.len : 0];
}
// A position [paragraph, character] as a point in the editor: in the text it falls in (at the end
// of the text before it, where two meet), before a break, or at the end of an empty line
export function toPoint({ pieces, blocks }, [p, c]) {
  const here = pieces[p] || [];
  for (const x of here) {
    if (x.br) {
      if (c <= x.at) return [x.node.parentNode, [...x.node.parentNode.childNodes].indexOf(x.node)];
    } else if (c <= x.at + x.len && x.len) {
      const raw = x.node.textContent;
      let i = 0;
      for (let seen = 0; i < raw.length && seen < c - x.at; i++) if (raw[i] !== "\u200b") seen++;
      return [x.node, i];
    }
  }
  const last = here[here.length - 1];
  if (last && !last.br) return [last.node, last.node.textContent.length];
  if (last) return [last.node.parentNode, [...last.node.parentNode.childNodes].indexOf(last.node) + 1];
  const block = [...blocks].find(([, i]) => i === p)?.[0];
  return block ? [block, 0] : [blocks.keys().next().value || document.body, 0];
}

// The element whose look typing at a collapsed range takes: the text's before the caret (else
// after it), as the browser types into it
export function caretElement(root, range) {
  const inmost = (n, last) => {
    while (n && n.nodeType === 1 && n.tagName !== "BR" && n.childNodes.length) n = last ? n.lastChild : n.firstChild;
    return n;
  };
  let node = range.startContainer;
  if (node.nodeType === 1) node = inmost(node.childNodes[range.startOffset - 1], true) || inmost(node.childNodes[range.startOffset], false) || node;
  const el = node.nodeType === 1 && node.tagName !== "BR" ? node : node.parentNode;
  return root.contains(el) ? el : root;
}

// A marker for what's typed next at a collapsed range: a span of that look holding a zero-width
// space, put between runs (the run the caret is in split there: inside it, its underline would
// carry on under the marker). One already there and still empty takes the new look. Returns the
// marker; the caret goes inside it, after the space
export function placeMarker(root, range, look, k) {
  let at = range.startContainer.nodeType === 3 ? range.startContainer.parentNode : range.startContainer;
  let marker = at.closest?.("span[data-pending]");
  if (marker && !root.contains(marker)) marker = null;
  if (marker && marker.textContent.replace(ZWSP, "")) marker = null;   // typed into already: a new one for what follows
  if (!marker) {
    // The line the caret is in (one made when there's none)
    let line = range.startContainer;
    while (line && line.parentNode !== root && line !== root) line = line.parentNode;
    if (!line || line === root) {
      line = h("div", { "data-para": "{}" });
      root.append(line);
      range = document.createRange();
      range.setStart(line, 0);
    }
    marker = runSpan(look, "\u200b", k, { "data-pending": "" });
    // An empty line's placeholder break goes: the marker holds it open now
    if (line.childNodes.length === 1 && line.firstChild.nodeName === "BR") {
      line.firstChild.remove();
      line.append(marker);
    } else {
      // Split whatever the caret is inside, up to the line, at the caret
      let top = range.startContainer;
      while (top && top.parentNode !== line && top !== line) top = top.parentNode;
      if (!top || top === line) {
        line.insertBefore(marker, line.childNodes[range.startOffset] || null);
      } else if (top.nodeType === 3) {
        const offset = range.startContainer === top ? range.startOffset : 0;
        const tail = offset > 0 && offset < top.length ? top.splitText(offset) : offset === 0 ? top : null;
        line.insertBefore(marker, tail || top.nextSibling);
      } else {
        const rest = document.createRange();
        rest.setStart(range.startContainer, range.startOffset);
        rest.setEndAfter(top);
        const tail = rest.extractContents();   // (the end of top, in a copy of it and its insides)
        const after = top.nextSibling;
        line.insertBefore(marker, after);
        const hasText = (n) => !!(n && n.textContent.replace(ZWSP, ""));
        for (const n of [...tail.childNodes]) if (hasText(n) || n.nodeName === "BR" || n.querySelector?.("br")) line.insertBefore(n, after);
        if (!hasText(top) && !top.querySelector?.("br")) top.remove();
      }
    }
  }
  const settings = { ...look };
  delete settings.t;
  marker.dataset.run = JSON.stringify(settings);
  Object.assign(marker.style, runCss(look, k));
  return marker;
}
