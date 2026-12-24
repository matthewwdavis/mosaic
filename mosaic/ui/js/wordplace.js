// Where a shape's words go in it (2026-12-24, the author's choices): top, middle or bottom (text.anchor) by what
// "Line up by" says (text.anchor_by): the line box, as PowerPoint places them (absent, "line"); the capitals ("caps":
// from their top to the baseline, letters that hang below left out, so words of one size share a baseline); or the
// ink ("ink": the letters as drawn). Then shifted by text.shift, [right, down] in points as the words read. The engine
// lays them out so (textlayout.py), and PowerPoint gets insets that put them there. Title tabs go by the capitals; every
// other shape and text box by the line box unless it's changed, so nothing made before moves. No imports: brackets.js
// takes upgradeWords from here when a figure opens.

export const BY = [["caps", "Capitals"], ["ink", "Ink"], ["line", "Line box"]];
export const BY_TIP = "What top, middle and bottom go by. Capitals: from the capitals’ top to the baseline, so y, g and p hang below and words of one size share a baseline. Ink: the letters as drawn. Line box: the whole line, as PowerPoint places it";
export const LIFT = 0.04;   // how far up title tabs put their words before 2026-12-24, of their size, by more room below than above
const r4 = (v) => Math.round(v * 1e4) / 1e4 || 0;

export const byOf = (text) => (["caps", "ink"].includes(text?.anchor_by) ? text.anchor_by : "line");
export const shiftOf = (text) => (Array.isArray(text?.shift) && text.shift.length === 2 ? text.shift.map((v) => +v || 0) : [0, 0]);
// tab: a title tab says "line" too, so it isn't taken for one from before (upgradeWords)
export function setBy(text, by, tab = false) {
  if (by === "line" && !tab) delete text.anchor_by; else text.anchor_by = by;
}
export function setShift(text, [dx, dy]) {
  const s = [r4(dx), r4(dy)];
  if (s.every((v) => !v)) delete text.shift; else text.shift = s;
}
// A shift in words: "0.3 pt right, 0.1 pt up" (as the words read), or that they're in their place
export function shiftWords([dx, dy]) {
  const say = (v, plus, minus) => (Math.abs(v) < 5e-5 ? null : `${String(Math.round(Math.abs(v) * 100) / 100)} pt ${v > 0 ? plus : minus}`);
  const bits = [say(dx, "right", "left"), say(-dy, "up", "down")].filter(Boolean);
  return bits.length ? bits.join(", ") : "in their place";
}
// A move on the page (dx, dy) as one along the words of a shape turned by rot degrees: [right, down] as they read
export function asRead(rot, dx, dy) {
  const a = (-(rot || 0) * Math.PI) / 180;
  return [dx * Math.cos(a) - dy * Math.sin(a), dx * Math.sin(a) + dy * Math.cos(a)].map((v) => (Math.abs(v) < 1e-9 ? 0 : v));
}

// Title tabs from before their words went by their capitals: by them now (the author's choice), with the room below
// that lifted them made the same as above. Their box stays its size; only the words move. As brackets are, when a
// figure opens or is pasted, and not counted as a change to it
export function upgradeWords(it) {
  for (const x of it?.tabs?.away || []) upgradeWords(x);
  if (!it?.tab || !it.text || it.text.anchor_by !== undefined) return;
  it.text.anchor_by = "caps";
  const sizes = (it.text.paragraphs || []).flatMap((p) => (p.runs || []).map((r) => r.size ?? 6)), d = lifted(it.tab.pad, Math.max(6, ...sizes));
  if (!d) return;
  it.tab.pad = [it.tab.pad[0], r4(it.tab.pad[1] + d), it.tab.pad[2], r4(it.tab.pad[3] - d)];
  const ins = it.text.insets;
  if (Array.isArray(ins) && ins.length === 4) it.text.insets = [ins[0], r4(ins[1] + d), ins[2], r4(ins[3] - d)];
}
// A tab's look from before (remembered for the next one): the same
export function upgradeLook(look) {
  if (!look?.text || look.text.body?.anchor_by !== undefined) return look;
  look.text.body = { ...(look.text.body || {}), anchor_by: "caps" };
  const d = lifted(look.tab?.pad, look.text.run?.size ?? 6);
  if (d) look.tab.pad = [look.tab.pad[0], r4(look.tab.pad[1] + d), look.tab.pad[2], r4(look.tab.pad[3] - d)];
  return look;
}
// How much more room below than above lifted a tab's words (half of it), where that's no more than twice what a first
// tab was given (LIFT of the size): a larger difference was asked for, and stays
function lifted(pad, size) {
  if (!Array.isArray(pad) || pad.length !== 4) return 0;
  const d = (pad[3] - pad[1]) / 2;
  return d > 1e-4 && d <= 2 * LIFT * size + 0.002 ? d : 0;
}

// The room a title tab has round its words beyond what they need (more: [across, up and down], each side's), put
// where its words are aligned: all on the right of words on the left, and so on. [left, top, right, bottom]
export function spareRoom(text, more) {
  const al = text?.paragraphs?.[0]?.align || "l", an = text?.anchor || "t", x = 2 * Math.max(more[0], 0), y = 2 * Math.max(more[1], 0);
  const sx = al === "ctr" ? 0.5 : al === "r" ? 1 : 0, sy = an === "ctr" ? 0.5 : an === "b" ? 1 : 0;
  return [x * sx, y * sy, x * (1 - sx), y * (1 - sy)];
}
