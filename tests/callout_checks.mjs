// The callout tool's geometry (mosaic/ui/js/calloutgeom.js), run in Node by test_callout.py.
//
//   node callout_checks.mjs <calloutgeom.js url> cases <how many> <seed>   random callouts, one JSON a line,
//                                                                          for shapely to check
//   node callout_checks.mjs <calloutgeom.js url> checks                    {check name: true or what's wrong}
const [, , moduleUrl, mode, count, seed] = process.argv;   // (checks: calloutgeom.js is beside callout.js)
const g = await import(moduleUrl);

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

if (mode === "cases") {
  const out = [];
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
  process.stdout.write(out.join("\n") + "\n");
}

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
