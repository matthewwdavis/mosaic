// Text that shrinks to fit instead of wrapping: the measuring part (fittext.css has the pane's own
// scale, which needs none). Shared by the suite (served as labapp/fittext.js).
//
//   fitPane(pane, {labels, group})   the few labels still too wide at their pane's scale: each made
//        just small enough (those beside it in its row, `group`, with it, so a row matches), no
//        smaller than the least; one that's still too wide is cut off with "…" (its own CSS) and
//        marked data-cut, and its callout or title gives the whole of it. Kept up as the pane changes
//        width and as what's in it changes. {now(), stop()}. keep: labels only marked when they're cut
//        off, never made smaller (a folder's own name, in a list of them); skip: parts whose changes
//        don't matter (a chat's messages)
//   fitRow(row), fitRows(rows)       one scale for a row that must stay a row (a ribbon's tab):
//        --fit and --fit-small set on it; whether it fits at that. A few measurements as a rule, none
//        but the first when it fits
//   setFitLeast(percent), fitLeast() the least the words may get, of their usual size, as the person
//        sets it ("Smallest pane text", FIT_CHOICES, in each app's settings): kept on the page as --fit-least, so
//        the style sheet follows at once and the panes are fitted again; onFitLeast(fn) for what an app
//        fits itself (its ribbon). The app keeps the number with its settings
//   fitScale(need1, needLeast, room, least), shrunk(...): the sums, for tests
//
// Everything is measured first and then written, never by turns: a pane being dragged is fitted once a
// frame, before it's drawn, so nothing jumps, and a pane whose labels all fit is only measured.

export const LEAST = 0.75;         // the least a pane's or row's scale unless the person sets another (--fit-least; fittext.css has it too)
export const LEAST_SMALL = 0.9;    // the least of a row's small words (a ribbon's 10 px names: 9 px)
export const LEAST_PX = 9;         // no label is made smaller than this, unless a least under LEAST is chosen
export const FIT_CHOICES = [100, 95, 90, 85, 80, 75, 70, 65, 60];   // (percent; 100: never smaller)

// A setting as kept (anything but a number: the usual), within the choices
export function fitPercent(v) {
  const n = typeof v === "number" ? v : typeof v === "string" && v.trim() ? Number(v) : NaN;
  return Number.isFinite(n) ? Math.max(60, Math.min(100, Math.round(n))) : LEAST * 100;
}
// What small words and pixels stop at, for a least: as usual from LEAST up (never under the least
// itself), in proportion below it
export const leastSmall = (least, usual = LEAST_SMALL) => Math.max(least, Math.min(usual, usual * least / LEAST));
export const leastPx = (least) => Math.min(LEAST_PX, LEAST_PX * least / LEAST);

const CHANGED = "labapp-fit-least";
export function fitLeast(doc = document) {
  const v = parseFloat(doc.defaultView.getComputedStyle(doc.documentElement).getPropertyValue("--fit-least"));
  return v > 0 && v <= 1 ? v : LEAST;
}
export function setFitLeast(percent, doc = document) {
  const least = fitPercent(percent) / 100, now = fitLeast(doc);
  if (least === now) return;
  doc.documentElement.style.setProperty("--fit-least", String(least));
  doc.dispatchEvent(new Event(CHANGED));
}
export function onFitLeast(fn, doc = document) {
  doc.addEventListener(CHANGED, fn);
  return () => doc.removeEventListener(CHANGED, fn);
}

const round = (x) => Math.floor(x * 1000 + 1e-6) / 1000;

// A row's scale: what it needs at 1 and at the least, and the room there is. What a row needs grows
// with the scale in straight pieces that only get steeper (a button is as wide as its name or as its
// least width, whichever's more), so the straight line between the two is never less than it needs:
// the scale read off that line always fits, and moves smoothly with the room
export function fitScale(need1, needLeast, room, least = LEAST) {
  if (need1 <= room) return 1;
  if (needLeast >= room || need1 <= needLeast) return least;
  return Math.max(least, Math.min(1, round(least + (1 - least) * (room - needLeast) / (need1 - needLeast))));
}

// A label's size: its words' width now, the room for them, its size now (px). {px, cut}: the size
// it has to be, and whether it's cut off even so
export function shrunk(words, room, px, { floor = Math.min(px, Math.max(LEAST_PX, px * LEAST)) } = {}) {
  if (words <= room) return { px, cut: false };
  const want = Math.floor((px * room / words) * 20) / 20;   // (down to 0.05 px, so it's never a hair too wide)
  return want >= floor ? { px: want, cut: false } : { px: floor, cut: true };
}

const setVar = (el, k, v) => { if (el.style.getPropertyValue(k) !== v) { if (v) el.style.setProperty(k, v); else el.style.removeProperty(k); } };
function scaleRow(row, s, small) {
  setVar(row, "--fit", s === 1 ? "" : `calc(${s} * var(--fit-unit))`);
  setVar(row, "--fit-small", s === 1 ? "" : `calc(${Math.max(small, s)} * var(--fit-unit))`);
}

// What a row's children need side by side: their widths and side margins, its gaps and padding (a row
// that wraps, or whose children don't shrink, so each is as wide as it wants to be)
export function rowNeed(row) {
  const cs = getComputedStyle(row), px = (v) => parseFloat(v) || 0;
  let need = px(cs.paddingLeft) + px(cs.paddingRight) + px(cs.borderLeftWidth) + px(cs.borderRightWidth), n = 0;
  for (const c of row.children) {
    if (!c.getClientRects().length) continue;
    const k = getComputedStyle(c);
    if (k.position === "absolute" || k.position === "fixed") continue;
    // (a spacer that takes what's left needs nothing)
    need += (parseFloat(k.flexGrow) > 0 ? 0 : c.getBoundingClientRect().width) + px(k.marginLeft) + px(k.marginRight);
    n += 1;
  }
  return need + px(cs.columnGap) * Math.max(0, n - 1);
}

// How much wider than its room a row may be and still fit: nothing for one that wraps, as the browser
// puts its last child on a second line for a sixty-fourth of a pixel (22 Dec 2026: half a pixel was
// let through, and at a few widths a ribbon's tab took two lines); half a pixel, too little to
// see, for one that doesn't
const spare = (row) => (getComputedStyle(row).flexWrap === "nowrap" ? 0.5 : 0.001);
const STEPS = 200;   // the scales tried when the sums' own is too large: 1/200 apart

// Rows fitted, together (a ribbon's tabs, the hidden ones too): [{scale, fits}]. need(row): what it
// needs at its scale now; room(row): what it has. All are measured at once at each step, so it's the
// same few layouts for one row or ten. A row whose app has it give way further when it doesn't fit
// (icons alone) keeps the least scale while it does, so its words don't grow and shrink again as the
// window narrows. A row said to fit was measured at its scale, and does
export function fitRows(rows, { need = rowNeed, room = (r) => r.getBoundingClientRect().width } = {}) {
  const its = [...rows].map((row) => ({ row, scale: 1, fits: true }));
  const doc = its[0]?.row.ownerDocument, least = doc ? fitLeast(doc) : LEAST, small = leastSmall(least);
  for (const it of its) scaleRow(it.row, 1, small);
  for (const it of its) { it.has = room(it.row) + spare(it.row); it.need1 = need(it.row); }
  let left = its.filter((it) => it.has >= 1 && it.need1 > it.has);
  for (const it of left) scaleRow(it.row, it.scale = least, small);
  for (const it of left) { it.least = need(it.row); it.fits = it.least <= it.has; }
  left = left.filter((it) => it.fits);
  for (const it of left) scaleRow(it.row, it.scale = Math.max(least, Math.floor(fitScale(it.need1, it.least, it.has, least) * STEPS) / STEPS), small);
  // (letters don't get narrower exactly as they get smaller: the Mac's own font spaces small ones out a
  // little, and Linux draws each on whole pixels, so a row can need as much at one size as at a larger
  // one. So a scale is measured, and one still too large goes down the steps to the first that fits, the
  // least at worst, which was measured above. The steps are the same at every width, so a row made
  // narrower never has its words grow)
  while ((left = left.filter((it) => it.scale > least && need(it.row) > it.has)).length) {
    for (const it of left) scaleRow(it.row, it.scale = Math.max(least, Math.round(it.scale * STEPS - 1) / STEPS), small);
  }
  return its.map(({ scale, fits }) => ({ scale, fits }));
}
export const fitRow = (row, opts) => fitRows([row], opts)[0];

export function fitPane(pane, { labels, group = null, skip = null, keep = null } = {}) {
  if (!pane) return { now() {}, stop() {} };
  const doc = pane.ownerDocument, win = doc.defaultView;
  let done = [];   // the labels made smaller last time
  const words = (el) => el.textContent.replace(/\s+/g, " ").trim();
  const now = () => {
    for (const el of done) {
      el.style.fontSize = "";
      if (el.hasAttribute("data-cut")) {
        el.removeAttribute("data-cut");
        if (el.dataset.cutTitle) { delete el.dataset.cutTitle; el.removeAttribute("title"); }
      }
    }
    done = [];
    if (!pane.clientWidth) return;   // (not shown: fitted when it is)
    // Measured, every label that's too wide and how much smaller it has to be; then written. Again (three
    // times at most) for one that's still a hair too wide, as the system's font spaces its letters out as
    // it gets smaller. The others in a label's row (group) go as small as it, so a row matches
    const range = pane.ownerDocument.createRange();
    const look = (el) => {
      const cs = win.getComputedStyle(el), px = (k) => parseFloat(cs[k]) || 0;
      range.selectNodeContents(el);   // (its words' own width, to a fraction of a pixel, whatever of them is cut off)
      return { size: px("fontSize"), words: range.getBoundingClientRect().width,
        room: el.getBoundingClientRect().width - px("paddingLeft") - px("paddingRight") - px("borderLeftWidth") - px("borderRightWidth") };
    };
    // The least is of a label's usual size, not of the size its pane's scale has it at already: that
    // is read with the scale off (once, and only when a label is too wide)
    const least = fitLeast(doc), usual = new Map();
    const usualSizes = (els) => {
      const ask = els.filter((el) => !usual.has(el));
      if (!ask.length) return;
      const own = pane.style.getPropertyValue("--fit-least");
      const at = ask.map((el) => el.style.fontSize);
      for (const el of ask) el.style.fontSize = "";
      pane.style.setProperty("--fit-least", "1");
      for (const el of ask) usual.set(el, parseFloat(win.getComputedStyle(el).fontSize) || 0);
      if (own) pane.style.setProperty("--fit-least", own); else pane.style.removeProperty("--fit-least");
      ask.forEach((el, i) => { el.style.fontSize = at[i]; });
    };
    const floorOf = (el, first) => Math.min(first, Math.max(leastPx(least), usual.get(el) * least));
    const was = new Map();
    let list = [...pane.querySelectorAll(labels)].filter((el) => el.clientWidth);
    for (let pass = 0; pass < 3 && list.length; pass++) {
      const wide = [], rows = new Map();
      const over = list.map((el) => ({ el, ...look(el) })).filter((x) => x.words > x.room + 0.05);
      usualSizes(over.map((x) => x.el));
      for (const { el, size, words: w, room } of over) {
        const first = was.get(el) ?? size, got = shrunk(w, room, size, { floor: keep && el.matches(keep) ? size : floorOf(el, first) });
        wide.push({ el, first, size, k: got.px / first, cut: got.cut });
        const row = group && el.closest(group);
        if (row) rows.set(row, Math.min(rows.get(row) ?? 1, got.px / first));
      }
      for (const [row, k] of rows) {
        for (const el of row.querySelectorAll(labels)) {
          if (!el.clientWidth || el.closest(group) !== row) continue;
          const it = wide.find((x) => x.el === el);
          if (it) it.k = Math.min(it.k, k);
          else { const size = look(el).size, first = was.get(el) ?? size; if (size > first * k + 0.01) wide.push({ el, first, size, k, cut: false }); }
        }
      }
      usualSizes(wide.map((x) => x.el));   // (the others in its row too)
      for (const { el, first, k, cut } of wide) {
        was.set(el, first);
        el.style.fontSize = `${Math.min(first, Math.max(keep && el.matches(keep) ? leastPx(least) : floorOf(el, first), first * k))}px`;
        if (!cut || el.hasAttribute("data-cut")) continue;
        el.setAttribute("data-cut", "");
        if (!el.hasAttribute("title") && !el.closest("[title]")) { el.dataset.cutTitle = "1"; el.setAttribute("title", words(el)); }
      }
      list = wide.filter((w) => !w.cut).map((w) => w.el);
    }
    done = [...was.keys()];
  };
  const seen = typeof MutationObserver === "function" ? new MutationObserver((list) => {
    if (skip && list.every((m) => (m.target.nodeType === 1 ? m.target : m.target.parentElement)?.closest(skip))) return;
    now();
  }) : null;
  // (what's in it changed, or a part shown or folded away; not the styles written here)
  seen?.observe(pane, { childList: true, subtree: true, characterData: true, attributes: true, attributeFilter: ["hidden", "open"] });
  let width = 0;
  const sized = typeof ResizeObserver === "function" ? new ResizeObserver(() => {
    if (Math.abs(pane.clientWidth - width) < 0.5) return;
    width = pane.clientWidth;
    now();
  }) : null;
  sized?.observe(pane);
  win.addEventListener("resize", now);
  const unset = onFitLeast(now, doc);
  now();
  return { now, stop() { seen?.disconnect(); sized?.disconnect(); win.removeEventListener("resize", now); unset(); } };
}
