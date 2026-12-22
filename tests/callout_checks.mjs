// The callout tool's geometry (mosaic/ui/js/calloutgeom.js), run in Node by test_callout.py.
//
//   node callout_checks.mjs <calloutgeom.js url> cases <how many> <seed>   random callouts, one JSON a line,
//                                                                          for shapely to check
//   node callout_checks.mjs <calloutgeom.js url> checks                    {check name: true or what's wrong}
const [, , moduleUrl, mode, count, seed] = process.argv;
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
