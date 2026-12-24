// Title tabs (mosaic/ui/js/tabgeom.js and tabs.js), run in Node by test_tabs.py.
//
//   node tab_checks.mjs <tabgeom.js url> cases <how many> <seed>    random frames with tabs, as drawn by tabgeom: one JSON a
//                                                                   line, for shapely to check
//   node tab_checks.mjs <tabgeom.js url> frames <how many> <seed>   the same through tabs.js: groups on a page, moved, turned,
//                                                                   resized, mirrored and copied, as they'd be in the editor
//   node tab_checks.mjs <tabgeom.js url> checks                     {check name: true or what's wrong}
//   node tab_checks.mjs <tabgeom.js url> looks                      a page of tabs in every look, for the exports
const [, , moduleUrl, mode, count, seed] = process.argv;
const beside = (name) => import(new URL(name, moduleUrl).href);
const tg = await import(moduleUrl), geo = await beside("calloutgeom.js"), T = await beside("tabs.js"), co = await beside("callout.js"), util = await beside("util.js");

// The same numbers every run (mulberry32)
let state = Number(seed || 1) >>> 0;
const rnd = () => {
  state = (state + 0x6d2b79f5) >>> 0;
  let t = state;
  t = Math.imul(t ^ (t >>> 15), t | 1);
  t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
  return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
};
const R = (a, b) => a + (b - a) * rnd();
const pick = (list) => list[Math.floor(rnd() * list.length)];
const clone = (o) => JSON.parse(JSON.stringify(o));
const say = (row) => process.stdout.write(`${JSON.stringify(row)}\n`);

// Points along a path, to a hundred-thousandth of a point, so that one that closes ends exactly where it starts
const points = (cmds, n = 24) => geo.samples(cmds, n).map((p) => p.map((v) => Math.round(v * 1e5) / 1e5)).filter((p, i, all) => !i || p[0] !== all[i - 1][0] || p[1] !== all[i - 1][1]);

if (mode === "cases") for (let i = 0; i < Number(count); i++) {
  const w = R(30, 260), h = R(25, 200), rot = i % 3 === 2 ? R(-180, 180) : pick([0, 0, 90, 180, 270]), at = [R(-50, 50), R(-50, 50)];
  const e = i % 6 === 5 ? geo.oval([...at, w, h], rot) : geo.box([...at, w, h], pick([0, R(0, 6), R(0, Math.min(w, h) / 2)]), rot), tabs = [];
  for (let k = 0, n = 1 + Math.floor(rnd() * 3); k < n; k++) {
    const side = (i + k) % 4, long = side % 2 ? e.h : e.w, wide = R(6, Math.min(60, long * 0.8)), a0 = R(0, long - wide), sit = pick(["out", "out", "across", "in"]), gap = sit !== "across" && rnd() < 0.2 ? R(0.1, 3) : 0, tall = R(5, 14);
    tabs.push({ side, a0, a1: a0 + wide, ...tg.band(e, side, a0, a0 + wide, tall, { sit, gap, over: R(0.1, 0.9) }), r: R(0, 4), round: rnd() < 0.5 ? R(0.2, 4) : 0, sit, gap, tall });
  }
  const drawn = tabs.map((t) => ({ ...tg.tabOn(e, t), between: rnd() < 0.7 })), path = (cmds) => points(cmds), [rim, ...rest] = tg.outline(e, drawn);
  say({ i, e, tabs: tabs.map((t, k) => ({ ...t, on: drawn[k].on, up: !!drawn[k].up, between: drawn[k].between, box: path(drawn[k].box), region: drawn[k].region ? path(drawn[k].region) : null, across: drawn[k].across ? path(drawn[k].across) : null,
    square: [[t.a0, t.lo], [t.a1, t.lo], [t.a1, t.hi], [t.a0, t.hi]].map((q) => tg.sideOf(e, t.side).at(...q)), feet: drawn[k].on ? [drawn[k].a.p, drawn[k].b.p] : null, mid: tg.sideOf(e, t.side).at((t.a0 + t.a1) / 2, (t.lo + t.hi) / 2), n: tg.sideOf(e, t.side).n })), whole: path(tg.whole(e)), rim: path(rim), shut: rim.at(-1)[0] === "Z", shuts: rim.filter(([op]) => op === "M" || op === "Z").length, lines: rest.map(path), open: path(tg.unclosed(rim)) });
}

// A page's frame with tabs, as the editor makes one
let made = 0;
const shape = (frame, more = {}) => ({ id: `b${++made}`, type: "shape", geom: "rect", frame, rot: 0, fill: null, stroke: { color: "#2A6EBB", width: 0.75 }, ...more });
const picture = (frame, more = {}) => ({ id: `p${++made}`, type: "picture", asset: "a", frame, rot: 0, border: { color: "#000000", width: 0.75 }, ...more });
const words = (it, [w, h]) => { const [l, t, r, b] = T.insetsOf(it); it.frame = [it.frame[0], it.frame[1], w + l + r, h + t + b]; };   // (as the engine measures them)
function tabbed(items, base, tabs, rows = null) {
  items.push(base);
  const g = T.wrap(items, base), line = T.frameLine(g);
  if (rows) g.tabs.rows = rows;
  for (const t of tabs) {
    const look = T.firstLook(line);
    Object.assign(look.tab, t.tab || {});
    if (t.fill !== undefined) { look.tab.fill = "own"; look.fill = t.fill; }
    const it = T.addTab(g, co.endOf(base), look, { side: t.side || 0, words: t.words || "Title" });
    if (t.at !== undefined) it.tab.at = t.at;
    words(it, t.size || [t.words?.length * 3 || 14, 7.34]);
  }
  return g;
}

if (mode === "frames") {
  const cv = await beside("canvas.js").catch(() => null);
  for (let i = 0; i < Number(count); i++) {
    const w = R(40, 260), h = R(30, 200), rot = i % 3 === 2 ? R(-180, 180) : pick([0, 0, 90, 270]), frame = [R(0, 200), R(0, 200), w, h], items = [];
    const base = pick([() => shape(frame, { rot, rounding: R(0, 0.4), fill: pick([null, { color: "#FFEEDD" }]) }), () => shape(frame, { rot, geom: "ellipse" }), () => picture(frame, { rot, flip_h: rnd() < 0.3 })])();
    if (rnd() < 0.4) base.outline = { color: "#000000", width: R(0.2, 1), type: pick(["outside", "both", "both_filled", "inside"]) };
    const was = clone(base), sides = [0, 1, 2, 3].slice(0, 1 + (i % 4)), list = [];
    for (const side of sides) for (let k = 0; k < pick([1, 1, 2, 3]); k++) list.push({ side, at: rnd(), size: [R(5, 20), R(5, 8)], tab: { sit: pick(["out", "out", "across", "in"]), gap: rnd() < 0.15 ? 2 : undefined, join: rnd() < 0.25 ? false : undefined, between: rnd() < 0.3 ? false : undefined, round: rnd() < 0.3 ? 2 : undefined, r: pick([0.8, "frame"]), reads: side % 2 ? pick([undefined, "up", "down", "level"]) : undefined, fill: pick([undefined, 0.5]) } });
    const rows = rnd() < 0.4 ? { "0 out": { how: pick(["even", "pack"]), gap: 2, same: rnd() < 0.5 } } : null, g = tabbed(items, base, list, rows);
    T.followTabs(items);
    const once = JSON.stringify(items);
    T.followTabs(items);
    const still = JSON.stringify(items) === once, e = co.endOf(T.tabBase?.(g) || util.tabBase(g));
    const look = (it) => { const m = util.frameMatrix(it.frame, it.rot || 0), all = it.geom === "custom" ? it.path.subpaths.flatMap((s) => s.cmds) : null; const [, , W, H] = it.frame, on = (p) => util.apply(m, ...p); return { corners: [[0, 0], [W, 0], [W, H], [0, H]].map(on), outline: all ? points(all, 16).map(on) : null }; };
    const tabs = T.tabsOf(g).map((it) => { const m = util.frameMatrix(it.frame, it.rot || 0), [l, t, r, b] = T.insetsOf(it), [, , W, H] = it.frame; return { tab: clone(it.tab), rot: it.rot, size: [W, H], ...look(it), n: tg.sideOf(e, T.sideOf(it.tab)).n, mid: tg.sideOf(e, T.sideOf(it.tab)).to([it.frame[0] + W / 2, it.frame[1] + H / 2]), long: tg.sideOf(e, T.sideOf(it.tab)).long, words: [[l, t], [W - r, t], [W - r, H - b], [l, H - b]].map((p) => util.apply(m, ...p)) }; });
    const back = clone(items), alone = T.untab(back, back, back[0]).base;
    // Its frame's line taken off again and put back is as it was
    say({ i, still, e, base: was, edge: !!T.edgeOf(g), rim: T.edgeOf(g) ? look(T.edgeOf(g)).outline : null, tabs, back: alone, left: back.length });
  }
  void cv;
}

if (mode === "checks") {
  const J = (v) => JSON.stringify(v);
  const out = {}, check = (name, ok, detail = "") => { out[name] = ok ? true : `failed ${typeof detail === "string" ? detail : JSON.stringify(detail)}`; };
  const near = (a, b, tol = 1e-3) => Math.abs(a - b) <= tol, all = (a, b, tol) => a.length === b.length && a.every((v, i) => near(v, b[i], tol));
  const same = (a, b) => T.alike(a, b), page = (...list) => { const items = []; const g = tabbed(items, ...list); T.followTabs(items); return { items, g, base: util.tabBase(g), tabs: T.tabsOf(g) }; };
  {
    const { g, base, tabs: [t] } = page(shape([100, 100, 120, 60]), [{ words: "Control", size: [23.344, 7.341] }]), [x, y, w, h] = t.frame;
    check("a tab sits outside on the edge, in the middle of the top", near(y + h, 100) && near(x + w / 2, 160), t.frame);
    check("it's as big as its words with room round them", near(w, 23.344 + 2 * T.PAD[0], 1e-3) && near(h, 7.341 + 2 * T.PAD[1], 1e-3), [w, h]);
    check("the frame's line is on the outline round both", base.stroke === null && T.edgeOf(g).stroke.color === "#2A6EBB" && t.stroke === null);
    check("the objects are the frame, the tab, and the outline over them", g.items.map((it) => it.part || (it.tab ? "tab" : "?")).join() === "base,tab,edge", g.items.map((it) => it.part));
    check("its box is its frame's", all(util.itemBBox(g), [100, 100, 220, 160]), util.itemBBox(g));
  }
  {   // following its frame
    const { items, g, base, tabs: [t] } = page(shape([100, 100, 120, 60]), [{}]), gap = () => { const s = tg.sideOf(co.endOf(base), 0), m = [t.frame[0] + t.frame[2] / 2, t.frame[1] + t.frame[3] / 2], [a, v] = s.to(m); return [a / s.long, v - t.frame[3] / 2]; };
    base.frame = [130, 90, 200, 40];
    T.followTabs(items);
    check("it stays on a frame moved and resized", all(gap(), [0.5, 0]), gap());
    base.rot = 37;
    T.followTabs(items);
    check("and on one turned, turned with it", all(gap(), [0.5, 0]) && near(t.rot, 37) && near(g.rot, 37), [gap(), t.rot]);
    base.rot = 0;
    const w = t.frame[2];
    words(t, [40, 7.34]);
    T.followTabs(items);
    check("longer words make it wider, still in the middle", near(t.frame[2] - w, 26) && all(gap(), [0.5, 0]), [t.frame, w]);
    delete base.rot;
  }
  {   // its line, changed in either place
    const line = { stroke: { color: "#CC0000", width: 0.5 }, outline: { color: "#000000", width: 0.25, type: "outside" } };
    const { items, g, base, tabs: [t] } = page(shape([0, 0, 100, 50], { ...clone(line), fill: { color: "#FFFFFF" } }), [{}]);
    check("an outline outside a filled frame is only outside on the path round it", T.edgeOf(g).outline.type === "outside_only", T.edgeOf(g).outline);
    check("the frame's line reads as it was given", same(T.frameLine(g), line), T.frameLine(g));
    T.edgeOf(g).stroke.color = "#00CC00";
    T.followTabs(items);
    check("a line given to the outline is the frame's", T.frameLine(g).stroke.color === "#00CC00");
    base.stroke = { color: "#0000CC", width: 1 };
    base.outline = undefined;
    delete base.outline;
    T.followTabs(items);
    check("and one given to the frame itself is on the outline", T.edgeOf(g).stroke.color === "#0000CC" && !T.edgeOf(g).outline && base.stroke === null, T.edgeOf(g));
    t.fill = { color: "#ABCDEF" };
    T.followTabs(items);
    check("a fill given to a tab is its own", t.tab.fill === "own" && t.fill.color === "#ABCDEF", t.tab);
    base.fill = { color: "#123456" };
    T.followTabs(items);
    check("which the frame's fill doesn't change", t.fill.color === "#ABCDEF");
    t.tab.fill = 0.5;
    T.dress(g, t);
    T.followTabs(items);
    check("a tab in the line's colour follows it", t.fill.color === "#0000CC" && t.fill.opacity === 0.5, t.fill);
    t.tab.join = false;
    T.followTabs(items);
    check("not joined, a tab has the frame's line round it, and the frame its own", same(t.stroke, { color: "#0000CC", width: 1 }) && base.stroke.color === "#0000CC" && !T.edgeOf(g), [t.stroke, base.stroke]);
    t.stroke.width = 0.25;
    T.followTabs(items);
    base.stroke.color = "#777777";
    T.followTabs(items);
    check("a line given to such a tab is its own", t.stroke.width === 0.25 && t.stroke.color === "#0000CC" && t.tab.line.stroke.width === 0.25, t.tab);
  }
  {   // several
    const three = [{ words: "Wildtype" }, { words: "I" }, { words: "Rescue" }], { items, g, tabs } = page(shape([0, 0, 120, 60]), three, { "0 out": { how: "even", same: true } }), mid = () => T.tabsOf(g).map((it) => it.frame[0] + it.frame[2] / 2);
    check("tabs spaced evenly are each in the middle of a third", all(mid(), [20, 60, 100]), mid());
    check("as wide as the widest", new Set(tabs.map((it) => it.frame[2])).size === 1, tabs.map((it) => it.frame[2]));
    check("a narrow one's words stay in its middle", near(T.insetsOf(tabs[1])[0], T.insetsOf(tabs[1])[2]) && T.insetsOf(tabs[1])[0] > T.PAD[0]);
    T.putTab(g, tabs[2], 0);
    T.followTabs(items);
    check("put first, one is first", T.tabsOf(g).map((it) => it.id).join() === [tabs[2], tabs[0], tabs[1]].map((it) => it.id).join() && near(tabs[2].frame[0] + tabs[2].frame[2] / 2, 20));
    g.tabs.rows = { "0 out": { how: "pack", gap: 0, at: 0 } };
    T.followTabs(items);
    const list = T.tabsOf(g);
    check("in a row they're next to one another from the end", near(list[0].frame[0], 0) && near(list[1].frame[0], list[0].frame[0] + list[0].frame[2]) && near(list[2].frame[0], list[1].frame[0] + list[1].frame[2]), list.map((it) => it.frame));
    g.tabs.rows = {};
    for (const it of list) it.tab.at = 0.5;
    T.followTabs(items);
    const apart = list.map((it) => it.frame).slice(1).map((f, k) => f[0] - list[k].frame[0] - list[k].frame[2]);
    check("at one place they keep a point apart, about it", apart.every((v) => near(v, T.APART)) && near((list[0].frame[0] + list[2].frame[0] + list[2].frame[2]) / 2, 60, 6), apart);
  }
  {   // mirrored
    const { items, g, base, tabs } = page(shape([0, 0, 120, 60]), [{ at: 0.1, words: "A" }, { at: 0.4, words: "B" }, { side: 1, words: "C", at: 0.2 }]), was = tabs.map((it) => [...it.frame]);
    T.mirrorTabs(g, 0);
    T.followTabs(items);
    check("mirrored left to right, each tab is as far from the other end", tabs.slice(0, 2).every((it, k) => near(it.frame[0], 120 - was[k][0] - was[k][2])) && T.sideOf(tabs[2].tab) === 3 && near(tabs[2].frame[1], was[2][1]), tabs.map((it) => it.frame));
    T.mirrorTabs(g, 0);
    T.followTabs(items);
    check("and back again", tabs.every((it, k) => all(it.frame, was[k], 2e-3)), [was, tabs.map((it) => it.frame)]);
    T.mirrorTabs(g, 1);
    T.followTabs(items);
    check("top to bottom, one on top is below", T.sideOf(tabs[0].tab) === 2 && near(tabs[0].frame[1], 60) && near(tabs[0].frame[0], was[0][0]), tabs[0].frame);
    void base;
  }
  {   // taken apart
    const before = shape([0, 0, 120, 60], { fill: { color: "#EEEEEE" }, outline: { color: "#000000", width: 0.3 }, rounding: 0.2 }), was = clone(before), { items, g } = page(before, [{}, { side: 2 }]);
    items.push({ id: "l", type: "line", points: [[0, 0], [9, 9]], start_link: { item: g.id, side: 0 } }, { id: "a", type: "shape", geom: "rect", textbox: true, frame: [0, 0, 5, 5], attach: { to: g.id } });
    const copy = clone(items);
    T.untab(items, items, g);
    check("with its tabs taken off, a frame is as it was", same(items[0], was), items[0]);
    check("a line's end and a label that were on it are still", items[1].start_link.item === was.id && items[2].attach.to === was.id, items.slice(1));
    const { out: plain } = T.dissolveTabs(copy, copy, copy[0]);
    check("released, they're ordinary objects: no tabs or parts among them", !JSON.stringify(plain).match(/"(tab|tabs|part)":/) && plain.length === 4, plain);
    const lone = page(shape([0, 0, 120, 60]), [{}]);
    T.dissolveTabs(lone.items, lone.items, lone.g);
    check("an empty frame released is its outline and the words", lone.items.length === 2 && lone.items.some((it) => it.id === lone.base.id && it.geom === "custom" && it.stroke) && lone.items.some((it) => it.textbox && it.geom === "rect" && !it.path), lone.items);
    const none = page(shape([0, 0, 120, 60]), [{}]);
    none.g.items = none.g.items.filter((it) => !it.tab);
    T.followTabs(none.items);
    check("its last tab deleted, a frame is itself again", none.items.length === 1 && none.items[0].type === "shape" && none.items[0].stroke.width === 0.75 && !none.items[0].part, none.items);
    const gone = page(shape([0, 0, 120, 60]), [{}]);
    gone.g.items = gone.g.items.filter((it) => it.part !== "base");
    T.followTabs(gone.items);
    check("its frame deleted, what's left is a plain group", gone.g.type === "group" && !gone.g.tabs && !JSON.stringify(gone.g).includes('"tab"'), gone.g);
  }
  {   // round other objects
    const pics = [picture([20, 20, 40, 30]), picture([70, 25, 40, 30])], items = clone(pics), base = shape([0, 0, 1, 1], { rounding: 0 }), g = tabbed(items, base, [{}]);
    Object.assign(g.tabs, { on: pics.map((p) => p.id), margin: [4, 4, 4, 4] });
    T.followTabs(items);
    check("a frame made for its tabs is round what it's for", all(base.frame, [16, 16, 98, 43]), base.frame);
    items[0].frame[0] -= 10;
    T.followTabs(items);
    check("and goes with that", all(base.frame, [6, 16, 108, 43]), base.frame);
    base.frame = [0, 0, 150, 90];
    T.followTabs(items);
    items[1].frame[1] += 10;
    T.followTabs(items);
    check("made larger by hand, it follows with more room inside", all(base.frame, [0, 0, 150, 100]) && !g.tabs.hand, base.frame);
    base.frame = [200, 0, 150, 90];
    T.followTabs(items);
    items[1].frame[1] += 10;
    T.followTabs(items);
    check("put somewhere else by hand, it stays there", all(base.frame, [200, 0, 150, 90]) && g.tabs.hand, base.frame);
  }
  {   // finding a place, and putting one where it's dragged
    const { g, base, tabs: [first] } = page(shape([0, 0, 120, 60]), [{}]), e = co.endOf(base), second = T.newTab(T.firstLook());
    check("a second tab goes to the end, clear of the first", T.roomFor(g, e, second, 0) === 1 && T.roomFor(g, e, second, 2) === 0.5, T.roomFor(g, e, second, 0));
    check("a first one clear of a panel's letter", T.roomFor({ type: "group", items: [], tabs: {} }, e, second, 0, [[55, -10, 65, -1]]) === 1);
    check("the nearest side is the one a tab's dragged by", T.nearSide(e, [119, 30]).side === 1 && T.nearSide(e, [60, 66]).side === 2 && near(T.nearSide(e, [60, -9]).away, 9));
    check("it keeps its side until another's clearly nearer", T.nearSide(e, [118, 3], 0, 4).side === 0 && T.nearSide(e, [122, 25], 0, 4).side === 1);
    const at = T.placeOn(e, first, 0, [30, -4]);
    first.tab.at = at.at;
    T.followTabs([g]);
    check("dropped at a place, it's there", near(first.frame[0] + first.frame[2] / 2, 30), first.frame);
    const under = T.placeOn(e, first, 2, [30, 70]);
    Object.assign(first.tab, { side: 2, at: under.at });
    T.followTabs([g]);
    check("and on the bottom", near(first.frame[0] + first.frame[2] / 2, 30) && near(first.frame[1], 60), first.frame);
  }
  {   // scaled with text and lines
    const { items, g, base, tabs: [t] } = page(shape([0, 0, 120, 60]), [{ tab: { join: false, line: { stroke: { color: "#000000", width: 0.5 } }, round: 1 } }]);
    T.scaleTab(t.tab, (v) => v * 2);
    T.scaleRows(g.tabs, (v) => v * 2);
    check("its sizes scale with text and lines", near(t.tab.r, 2 * T.RADIUS) && t.tab.pad[0] === 2 * T.PAD[0] && t.tab.line.stroke.width === 1 && t.tab.round === 2, t.tab);
    void items; void base;
  }
  {   // looks
    const { items, g, tabs: [a, b] } = page(shape([0, 0, 120, 60]), [{ words: "One", tab: { r: 2, round: 1.5, fill: 0.5 } }, { side: 2, words: "Two" }]);
    b.text.paragraphs[0].runs = [{ ...b.text.paragraphs[0].runs[0], t: "Tw", color: "#FF0000" }, { ...b.text.paragraphs[0].runs[0], t: "o", italic: true }];
    a.text.paragraphs[0].runs[0].size = 5;
    T.wearTab(g, b, T.tabLook(a));
    T.followTabs(items);
    check("one matched to another looks like it, with its own words, side and italics", b.tab.r === 2 && b.tab.fill === 0.5 && T.sideOf(b.tab) === 2 && b.text.paragraphs[0].runs.map((r) => r.t).join("|") === "Tw|o" && b.text.paragraphs[0].runs[1].italic && !b.text.paragraphs[0].runs[0].italic && b.text.paragraphs[0].runs.every((r) => r.size === 5 && r.color === "#000000"), b);
  }
  {   // its words in it (2026-12-24, wordplace.js): by their capitals, aligned in room to spare, shifted, carried with its look
    const W = await beside("wordplace.js"), B = await beside("brackets.js");
    const { items, g, tabs: [t, u] } = page(shape([0, 0, 160, 60]), [{ words: "Wildtype" }, { side: 2, words: "Clone" }]);
    check("a new tab's words go by their capitals, with as much room above as below", t.text.anchor_by === "caps" && near(t.tab.pad[1], t.tab.pad[3], 1e-9) && near(T.insetsOf(t)[1], T.insetsOf(t)[3], 1e-9), [t.text, t.tab.pad]);
    const size = t.frame.slice(2);
    W.setShift(t.text, [0.6, -0.25]);
    T.followTabs(items);
    const once = JSON.stringify(items);
    T.followTabs(items);
    check("shifted, its words don't change its size, and following it again changes nothing", all(t.frame.slice(2), size, 1e-9) && JSON.stringify(items) === once && J(t.text.shift) === J([0.6, -0.25]), [t.frame, size]);
    W.setShift(t.text, [0, 0]);
    check("shifted back to nothing, it says nothing", t.text.shift === undefined, t.text);
    const room = (x) => { const [l, a, r, b] = T.insetsOf(x), p = x.tab.pad; return [l - p[0], a - p[1], r - p[2], b - p[3]].map((v) => Math.round(v * 1e4) / 1e4); };
    Object.assign(t.tab, { w: t.frame[2] + 10, h: t.frame[3] + 4 });
    for (const [align, anchor, want] of [["l", "t", [0, 0, 10, 4]], ["ctr", "ctr", [5, 2, 5, 2]], ["r", "b", [10, 4, 0, 0]], ["l", "b", [0, 4, 10, 0]]]) {
      t.text.paragraphs[0].align = align; t.text.anchor = anchor;
      T.followTabs(items);
      const first = JSON.stringify(items);
      T.followTabs(items);
      check(`wider and taller than its words, aligned ${align} ${anchor}, the room to spare is on the other side, and stays so`, all(room(t), want, 1e-3) && JSON.stringify(items) === first, room(t));
    }
    delete t.tab.w; delete t.tab.h; t.text.paragraphs[0].align = "ctr"; t.text.anchor = "ctr";
    // Its look, for the next and for Match: where its words are goes with it, not its words
    W.setBy(t.text, "ink", true); W.setShift(t.text, [0, -0.5]); t.text.anchor = "t"; t.text.paragraphs[0].align = "l";
    T.wearTab(g, u, T.tabLook(t));
    check("matched, another's words go by the same, shifted the same, aligned the same, keeping their own words", u.text.anchor_by === "ink" && J(u.text.shift) === J([0, -0.5]) && u.text.anchor === "t" && u.text.paragraphs[0].align === "l" && u.text.paragraphs[0].runs[0].t === "Clone", u.text);
    const next = T.newTab(T.tabLook(t), { words: "Next" });
    check("and the next tab", next.text.anchor_by === "ink" && J(next.text.shift) === J([0, -0.5]) && next.text.anchor === "t", next.text);
    W.setShift(t.text, [0, 0]); T.wearTab(g, u, T.tabLook(t));
    check("one with no shift takes another's off", u.text.shift === undefined, u.text);
    W.setBy(t.text, "line", true);
    check("by the line box, a tab says so", t.text.anchor_by === "line", t.text);
    const plain = { text: { anchor_by: "caps" } };
    W.setBy(plain.text, "line");
    check("and an ordinary shape says nothing", plain.text.anchor_by === undefined, plain.text);
    // Tabs from before: by their capitals, the room below that lifted their words the same as above, the box its size
    const old = (pad, more = {}) => ({ id: "o", type: "shape", geom: "rect", frame: [10, 10, 40, 9.2], rot: 0, tab: { side: 0, at: 0.5, pad: [...pad] },
      text: { paragraphs: [{ align: "ctr", runs: [{ t: "Old", font: "Helvetica", size: 6 }] }], insets: [...pad], wrap: false, anchor: "ctr", autofit: "shape" }, ...more });
    const was = old([2.7, 0.56, 2.7, 1.04]), frame = [...was.frame];
    B.upgradeItems([{ id: "g", type: "group", tabs: { away: [old([2.7, 0.56, 2.7, 1.04], { id: "away" })] }, items: [was] }]);
    check("a tab from before goes by its capitals, as much room above as below, its box the size it was", was.text.anchor_by === "caps" && all(was.tab.pad, [2.7, 0.8, 2.7, 0.8], 1e-9) && all(was.text.insets, [2.7, 0.8, 2.7, 0.8], 1e-9) && all(was.frame, frame, 0), [was.tab, was.text]);
    const asked = old([2.7, 0.5, 2.7, 3]);
    B.upgradeItems([asked]);
    check("one given much more room below keeps it", asked.text.anchor_by === "caps" && all(asked.tab.pad, [2.7, 0.5, 2.7, 3], 0), asked.tab);
    const said = old([2.7, 0.56, 2.7, 1.04]); said.text.anchor_by = "line";
    B.upgradeItems([said]);
    check("one that says what it goes by is left as it is, and so is a shape that isn't a tab", said.text.anchor_by === "line" && all(said.tab.pad, [2.7, 0.56, 2.7, 1.04], 0), said);
    const box = { id: "b", type: "shape", geom: "rect", frame: [0, 0, 10, 10], rot: 0, text: { paragraphs: [], insets: [7.2, 3.6, 7.2, 3.6], anchor: "ctr" } }, boxWas = J(box);
    B.upgradeItems([box]);
    check("a shape that isn't a tab isn't changed", J(box) === boxWas, box);
    const away = [{ id: "g2", type: "group", tabs: { away: [old([2.7, 0.56, 2.7, 1.04], { id: "w" })] }, items: [] }];
    B.upgradeItems(away);
    check("nor is a tab waiting for its callout's frame left out", away[0].tabs.away[0].text.anchor_by === "caps" && near(away[0].tabs.away[0].tab.pad[1], 0.8, 1e-9), away[0].tabs.away[0]);
    const look = W.upgradeLook({ tab: { r: 0.8, pad: [2.7, 0.56, 2.7, 1.04] }, text: { run: { size: 6 }, para: {} } });
    check("a look remembered from before, too", look.text.body.anchor_by === "caps" && all(look.tab.pad, [2.7, 0.8, 2.7, 0.8], 1e-9), look);
    check("in words", W.shiftWords([0.3, -0.1]) === "0.3 pt right, 0.1 pt up" && W.shiftWords([0, 0]) === "in their place" && J(W.asRead(90, 0, 1).map((v) => Math.round(v * 1e9) / 1e9)) === J([1, 0]), [W.shiftWords([0.3, -0.1]), W.asRead(90, 0, 1)]);
  }
  for (const [name, r] of [["a square frame", 0], ["a rounded one", 0.3]]) {   // where frame and tab are in a fused group, the tab is a closed shape
    const items = [], g = tabbed(items, shape([0, 0, 120, 60], { rounding: r }), [{ words: "Fused" }]), outer = { id: "f", type: "group", fuse: true, items: [g, shape([40, 30, 200, 10])] };
    T.followTabs([outer]);
    const [t] = T.tabsOf(g);
    check(`in a fused group, ${name} and its tab are closed shapes that fuse with the rest`, !T.edgeOf(g) && t.stroke?.width === 0.75 && util.tabBase(g).stroke?.width === 0.75 && (t.geom === "rect" || t.path.subpaths[0].cmds.at(-1)[0] === "Z"), g.items);
  }
  console.log(JSON.stringify(out));
}

if (mode === "again") {   // (a figure from a file, its first page's tabs drawn again)
  const { readFileSync } = await import("node:fs"), doc = JSON.parse(readFileSync(count, "utf8"));
  T.followTabs(doc.pages[0].items);
  console.log(JSON.stringify(doc));
}
if (mode === "looks") {
  const items = [], looks = [{}, { round: 2 }, { between: false }, { join: false }, { sit: "across" }, { sit: "in" }, { gap: 1.5 }, { fill: 0.5 }];
  const lines = [{}, { outline: { color: "#000000", width: 0.35, type: "both" } }, { stroke: { color: "#AA3333", width: 1, dash: "dash" } }, { fill: { color: "#FFF1C9" }, outline: { color: "#000000", width: 0.35 } }];
  lines.forEach((line, row) => looks.forEach((look, col) => tabbed(items, shape([20 + col * 80, 30 + row * 60, 60, 34], { rounding: 0.15, rot: row === 2 ? 10 : 0, ...clone(line) }), [{ words: "Mutant", size: [16.673, 7.341], tab: look }, { side: 1 + (col % 3), words: "I", size: [1.7, 7.341], tab: look }])));
  T.followTabs(items);
  console.log(JSON.stringify({ version: 1, meta: {}, assets: {}, pages: [{ width: 670, height: 280, items }] }));
}
