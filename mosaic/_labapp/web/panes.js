// Panes over the glass (panes.css): the sums a splitter's drag and a layout's widths need once the
// panes stand apart, with a little glass between them and round them. With Glass Off (or no glass)
// each is 0, so an app's own sums are as they were.
//
//   glassPanes(doc)              whether the panes are bubbles now (Liquid Glass on)
//   splitterInset(row, side)     how far a panel at the row's left or right edge stands in from it,
//                                to the middle of the gap beside it: the row's padding on that side
//                                and half the gap (a splitter's drag: the panel's width is the
//                                pointer's distance from the row's edge less this)
//   rowSpacing(row)              the room in a row that no pane has: its padding both sides, the gaps
//                                between the panes shown, and their side margins (a splitter in the
//                                row takes its own room back with negative ones)
// `style` (optional, for tests): the element's computed style, as getComputedStyle gives it.

const px = (v) => parseFloat(v) || 0;   // ("normal", "", undefined: 0)
const computed = (el) => (el.ownerDocument?.defaultView || window).getComputedStyle(el);

export function glassPanes(doc = document) {
  const g = doc?.documentElement?.dataset?.glass;
  return !!g && g !== "off";
}

export function splitterInset(row, side, style = computed) {
  if (!row) return 0;
  const cs = style(row);
  return px(side === "right" ? cs.paddingRight : cs.paddingLeft) + px(cs.columnGap) / 2;
}

export function rowSpacing(row, style = computed) {
  if (!row) return 0;
  const cs = style(row);
  let room = px(cs.paddingLeft) + px(cs.paddingRight), shown = 0;
  for (const child of row.children || []) {
    const c = style(child);
    // (the panes in the row's flow: none hidden, none lying over it)
    if (c.display === "none" || c.position === "absolute" || c.position === "fixed") continue;
    shown += 1;
    room += px(c.marginLeft) + px(c.marginRight);
  }
  return room + px(cs.columnGap) * Math.max(0, shown - 1);
}
