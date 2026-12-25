// The callout tool's geometry (mosaic/ui/js/calloutgeom.js), run in Node by test_callout.py.
//
//   node callout_checks.mjs <calloutgeom.js url> cases <how many> <seed>   random callouts, one JSON a line,
//                                                                          for shapely to check
//   node callout_checks.mjs <calloutgeom.js url> leaders <how many> <seed> random leaders, moved a little and back
//   node callout_checks.mjs <calloutgeom.js url> zooms <how many> <seed>   random zooms: circles, ellipses and boxes, turned
//                                                                          and overlapping, as drawn on the page
//   node callout_checks.mjs <calloutgeom.js url> brackets <how many> <seed> random brackets and braces, on one or several things
//                                                                          or a stretch of them, with what goes on from their tips
//   node callout_checks.mjs <calloutgeom.js url> checks                    {check name: true or what's wrong}
//   node callout_checks.mjs <calloutgeom.js url> drawn                     callouts drawn by hand, each {name, before, after:
//                                                                          a page's objects, made} once Make Callout took it over
//   node callout_checks.mjs <calloutgeom.js url> looks                     pages of callouts in every look, for the exports
//   node callout_checks.mjs <calloutgeom.js url> leaderlooks               the same for leaders
//   node callout_checks.mjs <calloutgeom.js url> bracketlooks              the same for brackets and braces
//   node callout_checks.mjs <calloutgeom.js url> cuts                      callouts with parts of their outlines left out: each
//                                                                          {name, items, on, off: page points there's a line at, or not}
//   node callout_checks.mjs <calloutgeom.js url> hand                      brackets and braces drawn by hand, as "drawn"
//   node callout_checks.mjs <calloutgeom.js url> arrows                    arrows drawn by hand, as "drawn"
//   node callout_checks.mjs <calloutgeom.js url> moved                     a page with a callout, its panel moved, its margin changed
const [, , moduleUrl, mode, count, seed] = process.argv;   // (checks: calloutgeom.js is beside callout.js)
const g = await import(moduleUrl), { smoothSegments } = await import(new URL("util.js", moduleUrl).href);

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

if (mode === "cases") {   // (each written as it's made: many together are longer than one string can be)
  const out = { push: (row) => process.stdout.write(`${row}\n`) };
  for (let i = 0; i < Number(count); i++) {
    const turned = i % 4 === 3;
    const s = [() => g.point(0, 0), () => g.box([-R(2, 30), -R(2, 30), R(5, 60), R(5, 60)], pick([0, R(0, 6)]), turned ? R(-180, 180) : 0),
      () => { const r = R(2, 25); return g.oval([-r, -r, 2 * r, 2 * r]); }, () => g.oval([-R(5, 25), -R(5, 25), R(10, 60), R(10, 60)], turned ? R(-180, 180) : 0)][i % 5 === 4 ? 3 : i % 3]();
    const t = i % 7 === 6 ? (() => { const r = R(5, 60); return g.oval([R(-200, 200), R(-200, 200), 2 * r, 2 * r]); })()
      : g.box([R(-200, 200), R(-200, 200), R(10, 150), R(10, 150)], pick([0, R(0, 8), R(0, 40)]), turned ? R(-180, 180) : 0);
    const lines = { shape: ["straight", "straight", "bent", "curved"][Math.floor(i / 11) % 4], run: i % 13 < 9 ? "near" : "outside", bend: R(0.05, 0.95), opening: R(0, 40) };
    if (i % 5 === 1) lines.land = [pick([null, 0, R(0, 0.45)]), pick([null, 1, R(0.55, 1)])];
    if (i % 6 === 1) lines.leave = [pick([null, 0, R(0, 0.45)]), pick([null, 1, R(0.55, 1)])];
    const open = i % 2 === 0, was = pick([null, 0, 1, 2, 3]), b = g.between(s, t, lines, { open, was });
    out.push(JSON.stringify({ i, s, t, lines, open, ok: b.ok, gap: g.apart(s, t).gap, ...(b.ok ? { sides: b.sides,
      paths: b.lines.map((l) => g.samples([["M", ...l.from.p], ...l.way], 24)), touch: b.lines.map((l) => [l.from.p, l.to.p]),
      area: g.samples(g.areaPath(b, s, t), 24), outline: g.samples(g.openPath(b, t), 24),
      near: g.samples([["M", ...b.lines[0].to.p], ...g.walk(t, b.lines[0].to, b.lines[1].to, false)], 24),
      far: g.samples([["M", ...b.lines[0].to.p], ...g.walk(t, b.lines[0].to, b.lines[1].to, true)], 24) } : {}) }));
  }
}

// Random leaders: labels turned or not, square, rounded or round, and what they point at, a place or a thing, with
// the line then moved a little and back
if (mode === "leaders") {
  const { ANGLES, BOW, lead } = await import(new URL("calloutlead.js", moduleUrl).href);
  for (let i = 0; i < Number(count); i++) {
    const turned = i % 3 === 2, rot = turned ? R(-180, 180) : 0, w = R(4, 90), h = R(4, 40), a = R(0, 2 * Math.PI), far = R(5, 160);
    const t = [() => g.box([-w / 2, -h / 2, w, h], 0, rot), () => g.box([-w / 2, -h / 2, w, h], R(0, 8), rot), () => g.oval([-w / 2, -h / 2, w, h], rot), () => g.point(0, 0)][pick([0, 0, 0, 1, 1, 2, 3])]();
    const c = [far * Math.cos(a), far * Math.sin(a)], sw = R(3, 40), sh = R(3, 40), srot = i % 5 === 4 ? R(-180, 180) : 0;
    const s0 = [() => g.point(...c), () => g.point(...c), () => g.box([c[0] - sw / 2, c[1] - sh / 2, sw, sh], pick([0, 3]), srot), () => g.oval([c[0] - sw / 2, c[1] - sh / 2, sw, sh], srot)][i % 4]();
    const s = g.grown(s0, pick([0, 0, R(0, 4)])), gap = pick([0, 1.5, R(0, 6)]);
    const lines = { shape: ["straight", "bent", "curved", "curved"][i % 4 === 0 ? i % 16 >> 2 : Math.floor(rnd() * 4)], ...(rnd() < 0.7 ? { angle: pick(ANGLES) } : { stub: R(0, 30) }), bow: R(0, BOW), ...(rnd() < 0.3 ? { lean: R(0.25, 0.75) } : {}), ...(rnd() < 0.3 ? { way: pick([1, -1]) } : {}) };
    if (lines.stub !== undefined) delete lines.angle;
    const how = { gap, near: rnd() < 0.3, ...(rnd() < 0.3 ? { place: [Math.floor(R(0, 4)), rnd()] } : {}) };
    const b = lead(s, t, lines, how);
    if (!b.ok) { process.stdout.write(`${JSON.stringify({ i, ok: false, s, t, gap })}\n`); continue; }
    const was = { side: b.side, way: b.turn }, again = lead(s, t, lines, { ...how, was }), d = R(0, 2 * Math.PI), by = [0.2 * Math.cos(d), 0.2 * Math.sin(d)];
    const moved = lead({ ...s, c: g.point(s.c[0] + by[0], s.c[1] + by[1]).c }, t, lines, { ...how, was }), back = moved.ok ? lead(s, t, lines, { ...how, was: { side: moved.side, way: moved.turn } }) : null;
    const path = (x) => g.samples([["M", ...x.from], ...x.way], 48);
    process.stdout.write(`${JSON.stringify({ i, ok: true, s, t, lines, how, from: b.from, to: b.to, n: b.n, way: b.way, side: b.side, turn: b.turn, hand: b.hand, fits: b.fits, handle: b.handle, path: path(b),
      again: path(again), moved: moved.ok ? { side: moved.side, turn: moved.turn, path: path(moved) } : null, back: back?.ok ? { side: back.side, turn: back.turn } : null })}\n`);
  }
}

if (mode === "zooms") {
  const co = await import(new URL("callout.js", moduleUrl).href), out = [];
  const end = (i, x, y, size) => {
    const w = R(0.2, 1) * size, h = pick([w, w, R(0.2, 1) * size]), at = [x - w / 2, y - h / 2, w, h], rot = i % 3 ? 0 : R(-180, 180);
    return pick([() => g.oval(at, rot), () => g.oval([x - w / 2, y - w / 2, w, w]), () => g.box(at, 0, rot), () => g.box(at, R(0, Math.min(w, h) / 2), rot)])();
  };
  for (let i = 0; i < Number(count); i++) {
    const s = end(i, 200, 200, R(6, 60)), far = i % 2 ? R(5, 60) : R(60, 260), a = R(0, 2 * Math.PI), t = end(i + 1, 200 + far * Math.cos(a), 200 + far * Math.sin(a), R(15, 150));
    const kind = s.k === "oval" ? "zoomcircle" : "zoombox", run = pick(["near", "outside"]), look = co.plainLook(kind);
    look.lines.run = run;
    // As a callout draws it: the points on the page, rounded as they're kept
    const c = co.newCallout({ kind, from: { on: [], seen: s }, to: { frame: g.frameOf(t), rot: t.rot } }, look);
    Object.assign(c.callout.to, t.k === "oval" ? { shape: "oval" } : { r: t.r });
    delete c.callout.to.like;
    co.followCallouts([c]);
    const part = (p) => co.partOf(c, p), state = co.calloutState(c, () => null), b = state.b, area = part("area");
    out.push(JSON.stringify({ i, run, s: state.s, t: state.t, ok: b.ok, over: !!b.over, sides: b.sides, gap: g.apart(s, t).gap, ...(b.ok ? {
      lines: ["line1", "line2"].map((k) => part(k).points),
      area: area ? area.path.subpaths.map((q) => g.samples(q.cmds, 24).map(([x, y]) => [x + area.frame[0], y + area.frame[1]])) : [] } : {}) }));
  }
  process.stdout.write(out.join("\n") + "\n");
}

if (mode === "brackets") {
  const co = await import(new URL("callout.js", moduleUrl).href), cb = await import(new URL("calloutbracket.js", moduleUrl).href);
  const thing = (id, x, y, rot) => { const w = R(20, 140), h = R(20, 140); return { id, type: "picture", asset: "a", frame: [x - w / 2, y - h / 2, w, h], rot, flip_h: rnd() < 0.2, flip_v: rnd() < 0.2 }; };
  for (let i = 0; i < Number(count); i++) {
    const rot = i % 3 === 2 ? R(-180, 180) : pick([0, 0, 90, 180, 270]), several = i % 5 === 4, items = several ? [thing("s1", 0, 0, 0), thing("s2", R(-60, 60), R(80, 160), 0)] : [thing("s1", 0, 0, rot)];
    const a = R(0, 2 * Math.PI), far = R(120, 340), goes = pick(["panel", "panel", "panel", "place", "label", "label", "nothing"]), find = (id) => items.find((it) => it.id === id) || null;
    if (goes === "panel") items.push(thing("t", far * Math.cos(a), far * Math.sin(a), i % 4 === 3 ? R(-180, 180) : 0));
    const look = co.plainLook("bracket"), shape = pick(["square", "round", "brace"]), go = pick(["none", "line", "flare"]);
    look.bracket = { shape, go, depth: R(1, 14), ...(rnd() < 0.6 ? { curve: R(0, 14) } : {}), ...(rnd() < 0.2 ? { wide: rnd() < 0.5 } : {}) };
    look.lines = { shape: pick(["straight", "bent", "curved"]), run: "near", bend: R(0.1, 0.9) };
    // What it spans: all of a side, a stretch of what it's on, or of the page
    const how = pick(["side", "side", "stretch", "page"]), p = [R(-60, 60), R(-60, 60)], b = R(0, 2 * Math.PI), long = R(8, 120), q = [p[0] + long * Math.cos(b), p[1] + long * Math.sin(b)], from = { on: how === "page" ? [] : items.filter((it) => it.id !== "t").map((it) => it.id), at: null };
    const c = { from: { ...from } };
    if (how !== "side") cb.setStretch(c, p, q, find);
    const label = goes === "label" ? { id: "words", type: "shape", geom: "rect", textbox: true, frame: [0, 0, R(20, 60), R(8, 20)], rot: 0, stroke: null, fill: null, text: { paragraphs: [{ runs: [{ t: "Scion" }] }], insets: [2, 2, 2, 2] } } : null;
    const side = rnd() < 0.4 ? (how === "side" ? Math.floor(R(0, 4)) : pick([0, 2])) : undefined;
    const g = co.newCallout({ kind: "bracket", from: c.from, to: { ...(goes === "panel" ? { on: ["t"] } : goes === "place" ? { at: [far * Math.cos(a), far * Math.sin(a)] } : {}), side, label } }, look), k = g.callout.bracket;
    k.gap = R(-2, 6);
    if (rnd() < 0.6) k.tip = R(0, 1);
    if (goes === "panel" && rnd() < 0.5) { cb.setWhere(g, pick(["to", "both"]), find); if (rnd() < 0.7) k.to = { span: [R(0, 0.4), R(0.6, 1)], tip: R(0, 1) }; }
    const words = () => [2, 2, 2, 2], all = [...items, g];
    co.followCallouts(all, words);
    const was = JSON.stringify(all);
    co.followCallouts(all, words);
    const st = co.calloutState(g, find), at = (e) => (e ? { ends: e.ends, tip: e.tip, n: e.n, spine: e.spine, share: e.share } : null), part = (name) => co.partOf(g, name);
    process.stdout.write(`${JSON.stringify({ i, how, goes, go, stretch: how === "side" ? null : [p, q], side: side ?? null, bracket: k, still: JSON.stringify(all) === was, ok: st.ok, behind: st.behind, wide: cb.isWide(k), kind: look.lines.shape,
      flipped: st.braces.turned, span: st.end, target: st.t, from: at(st.braces.from), to: at(st.braces.to), brace1: part("brace1"), brace2: part("brace2"),
      label: part("label")?.frame || null, lines: ["line1", "line2"].map(part).filter(Boolean).map((l) => (l.curve ? g_smooth(l.points) : l.points)) })}\n`);
  }
}
function g_smooth(points) { return g.samples([["M", ...points[0]], ...smoothSegments(points).map(([, b, c, d]) => ["C", ...b, ...c, ...d])], 12); }

if (mode === "checks") {
  const co = await import(new URL("callout.js", moduleUrl).href), out = {};
  const check = (name, ok, detail = "") => { out[name] = ok ? true : `failed ${typeof detail === "string" ? detail : JSON.stringify(detail)}`; };
  const near = (a, b, tol = 1e-3) => Math.abs(a - b) <= tol, all = (a, b, tol) => a.length === b.length && a.every((v, i) => near(v, b[i], tol));
  const clone = (o) => JSON.parse(JSON.stringify(o));
  const pic = (id, frame, more = {}) => ({ id, type: "picture", asset: "a", frame, rot: 0, ...more });
  // A photo with a callout from a point on it to a frame round two panels
  const start = (from = { on: ["photo"], at: { k: "point", p: [0.5, 0.5] } }, to = { on: ["p1", "p2"] }, look = undefined, order = "above") => {
    const g = co.newCallout({ from, to }, look), photo = pic("photo", [0, 0, 100, 80]), panels = [pic("p1", [160, 10, 60, 40]), pic("p2", [160, 60, 60, 40])];
    const items = order === "above" ? [photo, g, ...panels] : [...panels, photo, g];
    co.followCallouts(items);
    return { items, g, photo, panels, part: (p) => co.partOf(g, p, items) };
  };
  const move = (it, dx, dy) => { it.frame = [it.frame[0] + dx, it.frame[1] + dy, it.frame[2], it.frame[3]]; };
  const shift = (g, dx, dy) => { co.carryCallout(g, (f) => move(f, dx, dy)); };
  {
    const { items, g, panels, part } = start(), c = g.callout;
    check("a new one: a fade, and a frame and two lines that join", g.items.map((i) => i.part).join() === "area,join" && co.joinOf(g).items.map((i) => i.part).join() === "frame,line1,line2" && co.joinOf(g).fuse === true, g.items.map((i) => i.part));
    check("the frame goes round its panels by the margin", all(c.to.frame, [156, 6, 68, 98]), c.to.frame);
    check("the first is plain: 0.75 pt black, solid", part("line1").stroke.width === 0.75 && part("line1").stroke.color === "#000000" && part("frame").stroke.dash === "solid" && !part("frame").fill);
    check("the lines start at the point", all(part("line1").points[0], [50, 40]) && all(part("line2").points[0], [50, 40]));
    check("the fade goes the way the lines do", part("area").fill.gradient.angle === 0 && part("area").stroke === null);
    const before = JSON.stringify(items);
    co.followCallouts(items);
    check("following again changes nothing", JSON.stringify(items) === before);
    move(panels[1], 10, 20);
    co.followCallouts(items);
    check("the frame follows a panel that moves", all(c.to.frame, [156, 6, 78, 118]) && !c.to.hand, c.to.frame);
    shift(g, 5, 0);
    co.followCallouts(items);
    check("moved by hand, the frame stays there", c.to.hand === true && all(c.to.frame, [161, 6, 78, 118]) && all(part("line1").points[0], [50, 40]), c.to);
    move(panels[1], 10, 20);
    co.followCallouts(items);
    check("and no longer follows", all(c.to.frame, [161, 6, 78, 118]));
    c.to.hand = false; c.set = 1;
    co.followCallouts(items);
    check("told to follow again, it goes round them", all(c.to.frame, [156, 6, 88, 138]) && c.set === undefined, c.to);
    shift(g, 3, 4); panels.forEach((p) => move(p, 3, 4));
    co.followCallouts(items);
    check("moved with its panels, it still follows them", !c.to.hand && all(c.to.frame, [159, 10, 88, 138]) && all(c.to.margin, [4, 4, 4, 4]), c.to);
    part("frame").frame[2] += 6;
    co.followCallouts(items);
    check("its frame resized inside the group is moved by hand too", c.to.hand && all(c.to.frame, [159, 10, 94, 138]), c.to);
  }
  {
    const { items, g, photo, part } = start();
    photo.frame = [0, 0, 50, 40];
    co.followCallouts(items);
    check("the point stays on its place in a picture that's resized", all(part("line1").points[0], [25, 20]));
    photo.crop = [0.25, 0, 0, 0]; photo.frame = [0, 0, 75, 80];
    co.followCallouts(items);
    check("and when it's cropped", all(part("line1").points[0], [25, 40]), part("line1").points[0]);
    delete photo.crop; photo.frame = [0, 0, 100, 80]; photo.rot = 90; g.callout.from.at.p = [1, 0.5];
    co.followCallouts(items);
    check("and when it's turned", all(part("line1").points[0], [50, 90]), part("line1").points[0]);
    items.splice(items.indexOf(photo), 1);
    co.followCallouts(items);
    check("its source deleted, it stays where it was", all(part("line1").points[0], [50, 90]) && co.calloutState(g, (id) => items.find((i) => i.id === id)).missing);
  }
  {
    const { items, g, part } = start(undefined, undefined, { ...co.PLAIN, to: { r: 3, margin: 4, fill: true } });
    check("a frame's fill is in the callout, under its lines, when the panels are over it", g.items[0].part === "fill" && !part("frame").fill && items.length === 4);
  }
  {
    const look = { ...co.PLAIN, to: { r: 3, margin: 4, fill: true } }, { items, g, panels } = start(undefined, undefined, look, "below");
    check("and an object of its own under them when they're not", items[0].callout_of === g.id && items[0].locked && items[0].fill.color === "#ffffff" && g.items[0].part === "area", items.map((i) => i.id));
    items[0].fill.color = "#eeeeee";
    co.followCallouts(items);
    check("which keeps its colour", items[0].fill.color === "#eeeeee" && items.filter((i) => i.callout_of).length === 1);
    items.splice(items.indexOf(g), 1); items.splice(1, 0, g);   // under every panel
    co.followCallouts(items);
    check("and goes back into the callout when it's sent under them", items.length === 4 && g.items[0].part === "fill" && !g.items[0].locked && g.items[0].fill.color === "#eeeeee", items.map((i) => i.id));
    items.push(items.splice(items.indexOf(g), 1)[0]);
    co.followCallouts(items);
    const was = JSON.stringify(items), again = clone(items);
    co.followCallouts(again);
    check("(following again changes nothing there either)", JSON.stringify(again) === was, [was, JSON.stringify(again)]);
    items.splice(items.indexOf(g), 1);
    co.followCallouts(items);
    check("the callout deleted, its frame's fill goes too", items.length === 3 && panels.every((p) => items.includes(p)));
  }
  {
    const { items, g, part } = start(), c = g.callout;
    const line = part("line1").stroke; line.color = "#ff0000"; part("line2").stroke.color = "#ff0000"; part("frame").stroke.color = "#ff0000"; co.joinOf(g).fuse_round = 2;
    c.to.open = true; c.set = 1;
    co.followCallouts(items);
    const open = part("open");
    check("opened, the lines and frame are one path in their colour, with no other object", co.joinOf(g).items.length === 1 && open.stroke.color === "#ff0000" && open.round_joins === 2 && open.path.subpaths.length === 1, co.joinOf(g).items);
    check("whose corners keep the frame's radius", open.path.subpaths[0].cmds.filter((q) => q[0] === "C").length >= 4);
    open.stroke.color = "#00ff00"; c.to.open = false; c.set = 1;
    co.followCallouts(items);
    check("closed again, they have the colour it had", part("line1").stroke.color === "#00ff00" && part("frame").stroke.color === "#00ff00" && co.joinOf(g).fuse_round === 2 && !part("open"));
    c.to.frame = [40, 20, 50, 50]; c.to.hand = true; c.set = 1;
    co.followCallouts(items);
    check("over its source, only its frame is drawn", co.joinOf(g).items.map((i) => i.part).join() === "frame" && !part("area") && !co.calloutState(g, (id) => items.find((i) => i.id === id)).ok);
    c.to.hand = false; c.set = 1;
    co.followCallouts(items);
    check("and all of it again once there's room, looking as it did", co.joinOf(g).items.length === 3 && part("line1").stroke.color === "#00ff00" && !!part("area").fill.gradient && !c.kept, c.kept);
    part("area").fill.gradient.angle = 30;
    co.followCallouts(items);
    c.to.frame = [20, 200, 60, 60]; c.to.hand = true; c.set = 1;
    co.followCallouts(items);
    check("a fade the user turned stays turned by as much as the lines change way", part("area").fill.gradient.angle === 120 && c.area.turn === 30, [part("area").fill.gradient.angle, c.area]);
    const look = co.lookOf(g), g2 = co.newCallout({ from: { on: ["photo"], at: { k: "point", p: [0.1, 0.1] } }, to: { on: ["p1"] } }, look);
    items.push(g2);
    co.followCallouts(items);
    check("a new one looks like the last", co.partOf(g2, "line1").stroke.color === "#00ff00" && co.partOf(g2, "frame").stroke.color === "#00ff00" && co.joinOf(g2).fuse_round === 2 && !g2.callout.kept, g2.callout);
    const list = items, n = list.length, res = co.dissolve(g, list);
    check("ungrouped, it's plain objects, its lines and frame still fused", list.length === n + 1 && res.out.length === 2 && res.out[1].fuse && res.out[1].items.every((i) => !i.part) && !JSON.stringify(res.out).includes("callout"));
  }
  {
    const tick = (id, x) => ({ id, type: "line", points: [[x, 50], [x, 53]], stroke: { ...co.LINE } });
    const g = co.newCallout({ from: { on: ["t1", "t2"] }, to: { frame: [0, 80, 300, 100] } }), items = [tick("t1", 100), tick("t2", 140), g];
    co.followCallouts(items);
    check("from two ticks: a line from the end of each", all(co.partOf(g, "line2").points[0], [100, 53]) && all(co.partOf(g, "line1").points[0], [140, 53]), [co.partOf(g, "line1").points, co.partOf(g, "line2").points]);
    for (const mark of ["bracket", "ticks", "outline"]) { g.callout.from.mark = mark; g.callout.set = 1; co.followCallouts(items); }
    check("a mark round what it starts from", co.partOf(g, "mark").type === "shape" && !co.partOf(g, "mark2"));
  }
  for (const [mark, n] of [["dot", 1], ["ring", 1]]) {
    const { g, part } = start(undefined, undefined, { ...co.PLAIN, from: { mark } });
    const p = part("line1").points[0];
    check(`a ${mark} on a point: the lines start at its edge`, !!part("mark") && Math.hypot(p[0] - 50, p[1] - 40) > 1 && g.items.length === 2 + (mark === "dot" ? n : 0), [p, g.items.length]);
  }
  for (const shape of ["bent", "curved"]) {
    const { g, part } = start(undefined, undefined, { ...co.PLAIN, lines: { shape, run: "near", bend: 0.5, opening: 10 } });
    check(`${shape} lines are lines, ending at the frame`, part("line1").type === "line" && part("line1").points.length > 2 && near(part("line1").points.at(-1)[0], g.callout.to.frame[0], 4), part("line1").points);
  }
  process.stdout.write(JSON.stringify(out));
}

const shape = (id, geom, frame, more = {}) => ({ id, type: "shape", geom, frame, rot: 0, flip_h: false, flip_v: false, fill: null, stroke: null, ...more });
const stroke = (width = 0.75, more = {}) => ({ color: "#000000", width, dash: "solid", cap: "round", join: "round", opacity: 1, ...more });
const line = (id, points, more = {}) => ({ id, type: "line", points, arrow_start: null, arrow_end: null, stroke: stroke(), ...more });
const plain = (color) => ({ color, opacity: 1 });
const fade = (angle, ...stops) => ({ color: stops[0][1], opacity: 1, gradient: { type: "linear", angle, scaled: false, stops: stops.map(([pos, color, opacity = 1]) => ({ pos, color, opacity })) } });
// (without its file: a picture for what's joined to it, not to see)
const picture = (id, x, y, w, h, more = {}) => ({ id, type: "picture", name: "", asset: "none", frame: [x, y, w, h], rot: 0, flip_h: false, flip_v: false, crop: [0, 0, 0, 0], ...more });
const group = (id, items, more = {}) => ({ id, type: "group", name: "", items, ...more });

// Callouts as people draw them from lines and shapes: what Make Callout takes over
if (mode === "drawn") {
  const co = await import(new URL("callout.js", moduleUrl).href), { takeOver } = await import(new URL("calloutadopt.js", moduleUrl).href), { adoptCallouts } = await import(new URL("calloutzoom.js", moduleUrl).href), out = [];
  const panel = (id, x, y, w, h) => shape(id, "rect", [x, y, w, h], { fill: plain("#cfe3f5") });
  const take = (name, items, ids) => {
    const before = JSON.parse(JSON.stringify(items)), { made, gone } = takeOver(items, adoptCallouts(items, new Set(ids)));
    co.followCallouts(items);
    const was = JSON.stringify(items);
    co.followCallouts(items);
    out.push({ name, before, after: items, gone: [...gone], still: JSON.stringify(items) === was,
      made: made.map((g) => ({ from: g.callout.from, to: g.callout.to, lines: g.callout.lines, parts: g.items.flatMap((it) => [it.part, ...(it.items || []).map((k) => k.part)]) })) });
  };
  const edge = { outline: { color: "#8899aa", width: 0.75, opacity: 1, type: "both_filled" } }, cased = { outline: { color: "#8899aa", width: 0.75, opacity: 1 } };
  // From a point, bent, open into a fused frame whose near side a white shape hides (opened between the lines: an area
  // fill takes no line away)
  take("a bent flare into a frame opened with a white shape", [panel("photo", 10, 60, 90, 90),
    group("g", [shape("frame", "roundRect", [130, 10, 200, 180], { adj: { adj: 0.02 }, stroke: stroke(), fill: plain("#ffffff"), ...edge }),
      shape("fill", "region", [101, 11, 30, 178], { fill: fade(0, [0, "#cccccc"], [1, "#ffffff"]), region: { items: ["cover", "a2", "b2", "a1", "b1"], seed: [0.6, 0.5] } }),
      group("inner", [line("a1", [[126, 112], [130, 188]], cased), line("a2", [[100, 105], [126, 112]], cased), line("b2", [[130, 12], [126, 98]], cased), line("b1", [[100, 105], [126, 98]], cased)], { fuse: true })], { fuse: true, fuse_hide: [["frame", "a1", "b2"]] }),
    shape("cover", "rect", [131.6, 12, 8, 176], { fill: plain("#ffffff") }), panel("p1", 145, 20, 170, 70), panel("p2", 145, 100, 170, 80)], ["g", "cover"]);
  // The same with nothing of the frame left out: it's drawn whole, the fill under it, and so is the callout made of it
  take("a bent flare to a fused frame with a fill between, not opened", [panel("photo", 10, 60, 90, 90),
    group("g", [shape("frame", "roundRect", [130, 10, 200, 180], { adj: { adj: 0.02 }, stroke: stroke(), fill: plain("#ffffff"), ...edge }),
      shape("fill", "region", [101, 11, 30, 178], { fill: fade(0, [0, "#cccccc"], [1, "#ffffff"]), region: { items: ["frame", "a2", "b2", "a1", "b1"], seed: [0.6, 0.5] } }),
      group("inner", [line("a1", [[126, 112], [130, 188]], cased), line("a2", [[100, 105], [126, 112]], cased), line("b2", [[130, 12], [126, 98]], cased), line("b1", [[100, 105], [126, 98]], cased)], { fuse: true })], { fuse: true }),
    panel("p1", 145, 20, 170, 70), panel("p2", 145, 100, 170, 80)], ["g"]);
  // From two ticks, to a frame drawn twice, with a grey fade under
  take("a flare from two ticks to a frame drawn twice", [shape("grey", "custom", [40, 60, 270, 20], { fill: fade(90, [0, "#ffffff"], [0.9, "#cccccc"]),
    path: { subpaths: [{ w: 270, h: 20, cmds: [["M", 95, 0], ["L", 155, 0], ["L", 155, 8], ["L", 268, 20], ["L", 2, 20], ["L", 95, 8], ["Z"]], fill: true, stroke: false }] } }),
  line("t1", [[135, 60], [135, 68]]), line("t2", [[195, 60], [195, 68]]), line("a", [[135, 68], [45, 80]]), line("b", [[195, 68], [305, 80]]),
  shape("f1", "roundRect", [40, 80, 270, 100], { adj: { adj: 0.04 }, stroke: stroke(1), fill: plain("#ffffff") }), panel("p1", 50, 90, 250, 80), shape("f2", "roundRect", [40, 80, 270, 100], { adj: { adj: 0.04 }, stroke: stroke(0.75) })],
  ["grey", "t1", "t2", "a", "b", "f1", "f2"]);
  // From a bracket into a dashed frame, its left end hidden with white shapes back to where the lines land
  take("a flare from a bracket into a dashed frame with its end hidden", [group("g", [shape("frame", "roundRect", [90, 20, 220, 150], { adj: { adj: 0.05 }, stroke: stroke(0.75, { dash: "dash" }) }),
    shape("w1", "rect", [86, 16, 44, 158], { fill: plain("#ffffff") }), line("a", [[130, 20], [102, 60]], { stroke: stroke(0.75, { dash: "dash" }) }), line("b", [[130, 170], [102, 130]], { stroke: stroke(0.75, { dash: "dash" }) }),
    shape("br", "rightBracket", [98, 60, 4, 70], { stroke: stroke() })]), panel("p", 140, 30, 160, 130)], ["g"]);
  // Two at once, to frames one above the other
  take("two flares to frames side by side", [shape("b1", "rightBracket", [60, 20, 3, 60], { stroke: stroke() }), shape("b2", "rightBracket", [40, 110, 3, 70], { stroke: stroke() }),
    shape("f1", "rect", [100, 10, 150, 85], { stroke: stroke() }), shape("f2", "rect", [100, 97, 150, 95], { stroke: stroke() }),
    line("a1", [[63, 20], [100, 10]]), line("a2", [[63, 80], [100, 95]]), line("c1", [[43, 110], [100, 97]]), line("c2", [[43, 180], [100, 192]]), panel("p1", 105, 15, 140, 75), panel("p2", 105, 102, 140, 85)],
  ["b1", "b2", "f1", "f2", "a1", "a2", "c1", "c2"]);
  // Two short lines from a photo's corners to a bracket: no frame at all
  take("lines from a photo to a bracket", [panel("photo", 20, 40, 80, 100), shape("br", "leftBracket", [115, 50, 3, 80], { stroke: stroke() }), line("a", [[100, 40], [115, 50]]), line("b", [[100, 140], [115, 130]])], ["photo", "br", "a", "b"]);
  // Zooms: a circle on a photo to a dashed inner drawing's circle, its lines a little off; and a box, half hidden by white
  const oval = (id, x, y, r, more = {}) => shape(id, "ellipse", [x - r, y - r, 2 * r, 2 * r], { stroke: stroke(), ...more });
  take("a zoom from a circle on a picture", [picture("photo", 10, 20, 150, 120), oval("src", 60, 60, 8, { stroke: stroke(0.75, { dash: "sysDash" }) }), oval("big", 230, 90, 45), panel("p", 210, 70, 40, 40),
    line("a", [[60, 52.3], [228.5, 44.8]]), line("b", [[57.3, 67.2], [212.5, 131.9]])], ["src", "big", "a", "b"]);
  take("a zoom from a box to a box", [picture("photo", 10, 20, 150, 120), shape("src", "roundRect", [40, 50, 16, 14], { adj: { adj: 0.2 }, stroke: stroke() }), shape("big", "roundRect", [190, 20, 120, 100], { adj: { adj: 0.05 }, stroke: stroke() }),
    line("a", [[53.4, 50.2], [193.5, 20.4]]), line("b", [[53.4, 63.8], [193, 119.4]])], ["src", "big", "a", "b"]);
  take("a zoom from a box with an end hidden", [picture("photo", 10, 20, 150, 120), shape("src", "rect", [40, 50, 30, 30], { stroke: stroke() }), shape("cover", "rect", [36, 54, 8, 22], { fill: plain("#ffffff") }), shape("big", "rect", [190, 20, 100, 100], { stroke: stroke() }),
    line("a", [[70, 50], [190, 20]]), line("b", [[70, 80], [190, 120]])], ["src", "cover", "big", "a", "b"]);
  const loose = [panel("p", 10, 10, 60, 60), shape("f", "rect", [100, 10, 60, 60], { stroke: stroke() }), line("a", [[70, 40], [100, 40]]), line("x", [[10, 90], [90, 90]])];
  out.push({ name: "nothing", found: adoptCallouts(loose, new Set(loose.map((it) => it.id))).length });
  process.stdout.write(JSON.stringify(out));
}

// Zoom insets as the editor makes them on a picture (asset "a", so many points wide and high), and as callouts: each shape, one
// with a shape of its own, one with no lines; each the page's objects before and after
if (mode === "insets") {
  const co = await import(new URL("callout.js", moduleUrl).href), zc = await import(new URL("calloutzoom.js", moduleUrl).href), { followZooms } = await import(new URL("zoom.js", moduleUrl).href), out = [];
  const assets = { [process.argv[6]]: { size_pt: [Number(count), Number(seed)] } }, orange = (width) => ({ color: "#e69f00", width, dash: "solid", cap: "round", join: "miter", opacity: 1 });
  for (const [name, geom, more = {}] of [["rect", "rect"], ["round", "rect", { rounding: 0.2 }], ["ellipse", "ellipse"], ["circle", "ellipse", { circle: true }], ["own shapes", "ellipse", { own: true }], ["no lines", "rect", { lines: 0 }], ["thick and dashed", "rect", { thick: true }], ["turned", "rect", { rot: 90 }]]) {
    const pic = { ...picture("pic", 20, 30, 120, 120 * (Number(seed) / Number(count))), asset: process.argv[6], rot: more.rot || 0, crop: [0.1, 0, 0.05, 0] };
    const b = shape("box", geom, [50, 40, 30, more.circle ? 30 : 22], { stroke: orange(1), ...(more.rounding ? { rounding: more.rounding } : {}), zoom: { picture: "pic", ...(more.circle ? { circle: true } : {}), ...(more.own ? { own_shapes: true } : {}) } });
    const inset = { ...picture("inset", 170, 34, 110, 90), asset: process.argv[6], inset: { box: "box" }, border: { color: "#e69f00", width: more.thick ? 2.5 : 1, ...(more.thick ? { dash: "dash" } : {}) }, ...(more.own ? { mask: { geom: "rect", rounding: 0.3 } } : {}) };
    const items = [pic, b, ...(more.lines === 0 ? [] : [0, 1].map((which) => line(`l${which}`, [[0, 0], [1, 1]], { stroke: orange(more.thick ? 1.5 : 0.75), zoomline: { box: "box", inset: "inset", which } }))), inset];
    followZooms(items, assets);
    const before = JSON.parse(JSON.stringify(items)), [z, ...rest] = zc.insetsAmong(items, new Set(["box"])), why = zc.whyNot(z), g = why ? null : zc.calloutFromInset(z, items);
    out.push({ name, before, after: items, why, only: !rest.length, kind: g?.callout.kind, to: g?.callout.to, ids: g ? [co.partOf(g, "copy").id, co.partOf(g, "mark").id] : [] });
  }
  process.stdout.write(JSON.stringify(out));
}

if (mode === "looks") {
  const co = await import(new URL("callout.js", moduleUrl).href), out = [];
  for (const open of [false, true]) for (const dash of ["solid", "sysDash"]) for (const cased of [false, true]) for (const fill of [false, true]) {
    const items = [shape("s", "rect", [40, 90, 30, 40], { fill: plain("#56b4e9") }), shape("p", "rect", [180, 40, 100, 120], { fill: plain("#e69f00") })], look = JSON.parse(JSON.stringify(co.PLAIN));
    const l = { stroke: stroke(0.75, { dash }), ...(cased ? { outline: { color: "#8899aa", width: 0.75, opacity: 1 } } : {}) };
    look.parts = { line1: l, line2: l };
    look.join = { fuse: true, fuse_round: 2 };
    Object.assign(look.to, open ? { open } : {}, fill ? { fill } : {});
    const g = co.newCallout({ from: { on: ["s"] }, to: { on: ["p"] } }, look);
    co.placeCallout(items, g);
    co.followCallouts(items);
    out.push({ open, dash, cased, fill, items });
  }
  // Zooms: from a circle and from a box, to an empty frame and round a panel, the mark with its own line in some
  for (const kind of ["zoomcircle", "zoombox"]) for (const own of [false, true]) {
    const items = [shape("s", "rect", [30, 60, 90, 90], { fill: plain("#56b4e9") }), shape("p", "rect", [180, 40, 100, 120], { fill: plain("#e69f00") })], look = co.plainLook(kind);
    if (own) look.parts.mark = { stroke: stroke(1.5, { color: "#cc3311", dash: "sysDash" }) };
    const g = co.newCallout({ kind, from: { on: ["s"], at: { k: kind === "zoombox" ? "box" : "oval", b: [0.3, 0.3, 0.6, 0.6] } }, to: own ? { on: ["p"] } : { frame: [180, 60, 90, 90] } }, look);
    co.placeCallout(items, g);
    co.followCallouts(items);
    out.push({ open: false, dash: "solid", cased: false, fill: false, zoom: kind, own, items });
  }
  process.stdout.write(JSON.stringify(out));
}

// A callout, then its panel moved, then its margin made wider
// A text box, its letters' insets as the engine measures them
const words = (id, x, y, t, more = {}) => ({ id, type: "shape", geom: "rect", textbox: true, frame: [x, y, 60, 16], rot: 0, stroke: null, fill: null,
  text: { paragraphs: [{ align: "ctr", runs: [{ t, font: "Helvetica", size: 8, color: "#000000" }] }], insets: [4, 3, 4, 3], wrap: true, anchor: "ctr", autofit: "none" }, ...more });
const inside = () => [10, 4, 10, 4];

if (mode === "cuts") {
  const co = await import(new URL("callout.js", moduleUrl).href), cut = await import(new URL("calloutcut.js", moduleUrl).href), out = [];
  const dark = { stroke: stroke(1) }, thick = { stroke: stroke(1.5, { cap: "flat", join: "miter" }) }, cased = { stroke: stroke(0.75, { color: "#ffffff" }), outline: { color: "#000000", width: 0.75, opacity: 1 } }, dashed = { stroke: stroke(1, { dash: "dash" }) };
  const add = (name, kind, { rot = 0, at = null, look = dark, own = null, to = {}, from = {}, lines = {}, panel = false, fill = false }) => {
    const items = [shape("s", "rect", [30, 60, 90, 90], { fill: plain("#cfe3f5"), rot }), shape("p", "rect", [190, 40, 100, 120], { fill: plain("#fbe3b5"), rot })], l = co.plainLook(kind);
    l.parts = { line1: look, line2: look, ...(own ? { mark: own, frame: own } : {}) };
    const box = { k: kind === "zoomcircle" ? "oval" : "box", b: [0.3, 0.3, 0.7, 0.7], ...(at || {}) }, made = co.newCallout({ kind, from: { on: ["s"], ...(kind === "flare" ? {} : { at: box }) }, to: panel ? { on: ["p"] } : { frame: [190, 50, 90, 90], rot } }, l), c = made.callout;
    c.from.mark = "outline";
    if (kind === "flare") c.from.gap = 3;
    Object.assign(c.from, from); Object.assign(c.to, to, fill ? { fill: true } : {}); Object.assign(c.lines, lines);
    if (!panel) items.pop();
    co.placeCallout(items, made);
    co.followCallouts(items, inside);
    const was = JSON.stringify(items);
    co.followCallouts(items, inside);
    const find = (id) => items.find((it) => it.id === id), on = [], off = [], o = co.outlinesOf(items.find((it) => it.callout), find);
    for (const [end, { e, choices }] of Object.entries(o)) for (const x of choices) {
      const pts = g_samples([["M", ...x.a.q.p], ...g.walk(e, x.a.q, x.b.q, true)]), long = pts.slice(1).reduce((n, p, i) => n + Math.hypot(p[0] - pts[i][0], p[1] - pts[i][1]), 0), half = long / 2;
      if (long < 5) continue;
      let d = 0, i = 0, l;
      while (d + (l = Math.hypot(pts[i + 1][0] - pts[i][0], pts[i + 1][1] - pts[i][1])) < half) { d += l; i++; }
      (x.off ? off : on).push([...[0, 1].map((k) => pts[i][k] + ((pts[i + 1][k] - pts[i][k]) * (half - d)) / (l || 1)), `${end} ${cut.cutName(e, x.cut)}`]);
    }
    out.push({ name, items, on, off, still: JSON.stringify(items) === was, dashed: look === dashed });
  };
  const g_samples = (cmds) => g.samples(cmds, 24), left = [7, 0, 1], top = [1, 0, 1], right = [3, 0, 1], bottom = [5, 0, 1];
  for (const [look, l] of [["plain", dark], ["thick", thick], ["cased", cased], ["dashed", dashed]]) {
    add(`${look}: a mark without its far side`, "zoombox", { look: l, from: { hide: [left] }, at: { corner: 0.3 } });
    add(`${look}: both open between the lines`, "zoombox", { look: l, from: { open: true }, to: { open: true } });
    add(`${look}: both open, the frame without its top and its far side`, "zoombox", { look: l, from: { open: true }, to: { open: true, hide: [top, right, [2, 0, 1]] }, fill: true });
    add(`${look}: circles, open`, "zoomcircle", { look: l, from: { open: true }, to: { open: true } });
    add(`${look}: a circle without its far quarter, a frame closed without its top`, "zoomcircle", { look: l, from: { hide: [left] }, to: { hide: [top], shape: null, r: 4 } });
    add(`${look}: part of a side`, "flare", { look: l, from: { hide: [[7, 0.2, 0.7]] }, to: { hide: [[3, 0.25, 0.75]] }, panel: true });
    add(`${look}: from where a line lands`, "flare", { look: l, lines: { land: [0.25, 0.7], leave: [0.2, 0.8] }, to: { hide: [[7, 0, "2"]] }, from: { hide: [[3, "2", 1]] } });
    add(`${look}: turned`, "zoombox", { look: l, rot: 24, from: { open: true, hide: [bottom] }, to: { open: true, hide: [bottom] } });
  }
  add("lines of their own", "zoombox", { own: { stroke: stroke(1.5, { color: "#cc3311" }) }, from: { open: true, hide: [top] }, to: { hide: [bottom] } });
  add("bent lines", "zoombox", { lines: { shape: "bent" }, from: { open: true }, to: { open: true, hide: [right] } });
  add("curved lines", "zoombox", { lines: { shape: "curved" }, look: thick, from: { open: true }, to: { open: true, hide: [right] } });
  // On something turned, mirrored or both, a side left out is the thing's own
  for (const [name, more] of [["a quarter turn", { rot: 90 }], ["turned past upright", { rot: 200 }], ["mirrored", { flip_h: true }], ["upside down", { flip_v: true }]]) {
    const items = [shape("s", "rect", [30, 60, 90, 90], { fill: plain("#cfe3f5"), ...more })], c = co.newCallout({ kind: "zoombox", from: { on: ["s"], at: { k: "box", b: [0.1, 0.2, 0.5, 0.9] } }, to: { frame: [190, 50, 90, 90] } }), m = (u, v) => co.ownMatrix(items[0]).reduce((q, x, i) => { q[i % 2] += x * [u, u, v, v, 1, 1][i]; return q; }, [0, 0]);
    c.callout.from.hide = [left, [1, 0, 0.5]];
    co.placeCallout(items, c);
    co.followCallouts(items, inside);
    out.push({ name, items, still: true, on: [[...m(0.5, 0.45), "right"], [...m(0.4, 0.2), "top’s other half"], [...m(0.3, 0.9), "bottom"]], off: [[...m(0.1, 0.55), "left"], [...m(0.2, 0.2), "top’s first half"]] });
  }
  process.stdout.write(JSON.stringify(out));
}

if (mode === "leaderlooks") {   // (every line shape and end mark, cased and not, solid and dashed, a label of its own or a text box beside it)
  const co = await import(new URL("callout.js", moduleUrl).href), out = [];
  const head = (type, size) => ({ type, w: size, len: size });
  for (const shp of ["straight", "bent", "curved"]) for (const cased of [false, true]) for (const [ends, dash] of [[{ arrow_start: head("triangle", "xs") }, "solid"], [{ arrow_start: head("oval", "med"), arrow_end: head("stealth", "sm") }, "solid"], [{}, "sysDash"]]) {
    const own = dash === "solid", items = [shape("s", "rect", [40, 90, 30, 40], { fill: plain("#56b4e9") }), words("t", 200, 40, "Graft union")], look = co.plainLook("leader");
    look.lines = { shape: shp, ...(shp === "bent" ? { angle: 45 } : shp === "curved" ? { bow: 0.2 } : {}) };
    look.parts.line1 = { stroke: stroke(0.75, { color: cased ? "#ffffff" : "#000000", dash }), ...(cased ? { outline: { color: "#000000", width: 0.75, opacity: 1 } } : {}), ...ends };
    if (own) items.pop();
    const g = co.newCallout({ kind: "leader", from: { on: ["s"] }, to: own ? { label: words("t", 200, 40, "Graft union") } : { on: ["t"] } }, look);
    co.placeCallout(items, g);
    co.followCallouts(items, inside);
    out.push({ shape: shp, cased, dash, ends: Object.keys(ends), own, items });
  }
  process.stdout.write(JSON.stringify(out));
}

// (a bracket's callout, on what `from` says, with its key changed)
const bracketOf = (co, br, items, from, to, change, part = null) => {
  const look = co.plainLook("bracket"), g = br.newBracket(from, to, { ...look, parts: part ? { brace1: part, brace2: part, line1: part, line2: part } : {} });
  Object.assign(g.callout.bracket, change);
  co.placeCallout(items, g);
  return g;
};

if (mode === "bracketlooks") {   // (each shape, at either end or both, with what goes on from its tip, cased or dashed, a label or none)
  const co = await import(new URL("callout.js", moduleUrl).href), br = await import(new URL("calloutbracket.js", moduleUrl).href), out = [];
  const cased = { stroke: stroke(0.75, { color: "#ffffff" }), outline: { color: "#000000", width: 0.75, opacity: 1 } };
  for (const shp of ["square", "round", "brace"]) for (const [look, part] of [["plain", null], ["cased", cased], ["dashed", { stroke: stroke(1, { dash: "dash" }) }]]) for (const [go, where] of [["none", "from"], ["line", "both"], ["flare", "from"]]) {
    const items = [shape("a", "rect", [40, 40, 50, 40], { fill: plain("#56b4e9") }), shape("b", "rect", [40, 90, 50, 50], { fill: plain("#009e73") }), shape("p", "rect", [200, 50, 90, 80], { fill: plain("#e69f00") })];
    const label = go === "none", g = bracketOf(co, br, items, { on: ["a", "b"] }, label ? { side: 1, label: words("t", 0, 0, "Clone") } : { on: ["p"] }, { shape: shp, go, where }, part);
    co.followCallouts(items, inside);
    out.push({ shape: shp, look, go, where, label, items });
  }
  process.stdout.write(JSON.stringify(out));
}

if (mode === "arrows" || mode === "hand") {
  const { takeOver } = await import(new URL("calloutadopt.js", moduleUrl).href), { adoptCallouts } = await import(new URL("calloutzoom.js", moduleUrl).href), co = await import(new URL("callout.js", moduleUrl).href), out = [];
  const cased = { stroke: stroke(0.75, { color: "#ffffff" }), outline: { color: "#000000", width: 0.75, opacity: 1 } }, xs = { type: "triangle", w: "xs", len: "xs" };
  const arc = (id, frame, rot, a, b, more) => shape(id, "arc", frame, { rot, adj: { adj1: a, adj2: b }, fill: null, arrow_start: xs, ...cased, ...more });
  const take = (name, items, ids) => {
    const before = JSON.parse(JSON.stringify(items)), { made, gone } = takeOver(items, adoptCallouts(items, new Set(ids), inside));
    co.followCallouts(items, inside);
    const was = JSON.stringify(items);
    co.followCallouts(items, inside);
    out.push({ name, before, after: items, gone: [...gone], still: JSON.stringify(items) === was, made: made.map((g) => ({ kind: g.callout.kind, from: g.callout.from, to: g.callout.to, lines: g.callout.lines, parts: g.items.map((it) => it.part) })) });
  };
  const plant = (more = {}) => shape("plant", "rect", [20, 100, 60, 80], { fill: plain("#cfe3f5"), ...more });
  if (mode === "hand") {
    const rows = () => [20, 60, 100].map((y, i) => shape(`r${i}`, "rect", [30, y, 80, 30], { fill: plain("#56b4e9") })), hand = (id, geom, frame, more) => shape(id, geom, frame, { stroke: stroke(1), fill: null, ...more });
    take("a square bracket beside rows", [...rows(), hand("x", "rightBracket", [114, 20, 4, 110], { adj: { adj: 0 } })], ["x"]);
    take("a left bracket", [...rows(), hand("x", "leftBracket", [22, 20, 5, 70])], ["x"]);
    take("a brace turned under them, cased", [...rows(), hand("x", "rightBrace", [66, 94, 8, 80], { rot: 90, adj: { adj1: 0.5, adj2: 0.3 }, stroke: stroke(0.75, { color: "#ffffff" }), outline: { color: "#000000", width: 0.75, opacity: 1 } })], ["x"]);
    take("a brace mirrored, its tip off the middle", [...rows(), hand("x", "rightBrace", [20, 20, 7, 110], { flip_h: true, flip_v: true, adj: { adj1: 0.3, adj2: 0.7 } })], ["x"]);
    take("a dashed one at an angle, by itself", [hand("x", "rightBracket", [100, 40, 12, 90], { rot: 33, stroke: stroke(1.5, { dash: "dash" }), adj: { adj: 0.5 } })], ["x"]);
    take("a brace and its words", [...rows(), hand("x", "rightBrace", [113, 20, 7, 110]), words("t", 114, 67, "Clone")], ["x", "t"]);
    take("a bracket, the line from its middle and its words", [...rows(), hand("x", "rightBracket", [114, 20, 4, 110], { adj: { adj: 0 } }), line("l", [[118.4, 76], [150, 90]]), words("t", 141, 82, "Clone", { frame: [141, 82, 60, 16] })], ["x", "l", "t"]);
    take("a brace and words in a box", [...rows(), hand("x", "rightBrace", [113, 20, 7, 110]), { id: "b", type: "group", name: "", items: [shape("bx", "rect", [126, 62, 50, 26], { fill: plain("#eeeeee") }), words("t", 121, 67, "Clone")] }], ["x", "b"]);
    take("a brace, a box and its words", [...rows(), hand("x", "rightBrace", [113, 20, 7, 110]), shape("bx", "rect", [126, 62, 50, 26], { fill: plain("#eeeeee") }), words("t", 121, 67, "Clone")], ["x", "bx", "t"]);
    take("a brace and a box with words of its own", [...rows(), hand("x", "rightBrace", [113, 20, 7, 110]), { ...shape("bx", "rect", [126, 62, 50, 26], { fill: plain("#eeeeee") }), text: words("t", 0, 0, "Clone").text }], ["x", "bx"]);
    take("a significance bracket", [...rows(), { id: "x", type: "bracket", frame: [30, 4, 60, 12], rot: 0, stroke: stroke(0.75), label: "***", size: 8, font: "Helvetica" }], ["x"]);
    process.stdout.write(JSON.stringify(out));
    process.exit(0);
  }
  take("a curve from words to a drawing", [plant(), words("t", 118, 58, "Graft union"), arc("x", [84, 70, 150, 100], 0, 185, 235)], ["x"]);
  take("an ellipse's curve, turned and mirrored", [plant({ frame: [20, 100, 66, 80] }), words("t", 112, 126, "Scion"), arc("x", [84, 78, 90, 50], 25, 200, 280, { flip_v: true })], ["x"]);
  take("a straight arrow from words", [plant(), words("t", 160, 60, "Node"), line("x", [[84, 120], [168, 74]], { arrow_start: { type: "triangle", w: "sm", len: "sm" } })], ["x"]);
  take("an arrow from words and their box in a group", [plant(), { id: "t", type: "group", name: "", items: [shape("bx", "rect", [160, 58, 46, 22], { fill: plain("#eeeeee"), stroke: stroke(0.75) }), words("w", 166, 61, "Node")] }, line("x", [[84, 120], [158, 74]], { arrow_start: { type: "triangle", w: "sm", len: "sm" } })], ["x"]);
  take("an arrow from a box with words of its own", [plant(), { ...shape("t", "rect", [160, 58, 46, 22], { fill: plain("#eeeeee"), stroke: stroke(0.75) }), text: words("w", 0, 0, "Node").text }, line("x", [[84, 120], [158, 74]], { arrow_start: { type: "triangle", w: "sm", len: "sm" } })], ["x"]);
  take("an elbow with a dot", [plant(), words("t", 160, 60, "Bud"), line("x", [[80, 128], [120, 68], [168, 68]], { arrow_start: { type: "oval", w: "med", len: "med" } })], ["x"]);
  take("an arrow with its head at its other end", [plant(), words("t", 160, 60, "Leaf"), line("x", [[168, 68], [80, 120]], { arrow_end: { type: "stealth", w: "med", len: "med" } })], ["x"]);
  take("an arrow between nothing", [arc("x", [84, 70, 150, 100], 0, 200, 280)], ["x"]);
  take("nearly a circle", [plant(), arc("x", [84, 70, 60, 60], 0, 20, 340)], ["x"]);
  process.stdout.write(JSON.stringify(out));
}

if (mode === "moved") {
  const co = await import(new URL("callout.js", moduleUrl).href), items = [shape("s", "rect", [40, 90, 30, 40], { fill: plain("#56b4e9") }), shape("p", "rect", [180, 40, 100, 120], { fill: plain("#e69f00") })];
  const g = co.newCallout({ from: { on: ["s"] }, to: { on: ["p"] } });
  co.placeCallout(items, g);
  const say = () => { co.followCallouts(items); process.stdout.write(`${JSON.stringify(items)}\n`); };
  say();
  items.at(-1).frame[0] += 20;
  say();
  Object.assign(g.callout.to, { margin: [9, 9, 9, 9] });
  g.callout.set = 1;
  say();
}
