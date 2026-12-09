// Scale bars on a turned or flipped picture (mosaic/ui/js/scalebar.js, 2026-12-09), run in Node by
// test_scalebars.py: prints {check name: true or what went wrong}.
//
//   node scalebar_checks.mjs <scalebar.js url> <util.js url>                checks
//   node scalebar_checks.mjs <scalebar.js url> <util.js url> follow <file>  the doc in <file> (JSON)
//                                                                           with its bars followed, printed
const [, , moduleUrl, utilUrl, mode, file] = process.argv;
const sb = await import(moduleUrl);
const { apply, frameMatrix, invert } = await import(utilUrl);

if (mode === "follow") {
  const fs = await import("node:fs");
  const doc = JSON.parse(fs.readFileSync(file, "utf-8"));
  for (const page of doc.pages) sb.followScaleBars(page.items, doc.assets);
  process.stdout.write(JSON.stringify(doc));
  process.exit(0);
}

const out = {};
const check = (name, ok, detail = "") => { out[name] = ok ? true : `failed ${detail}`; };
const near = (a, b, tol = 1e-6) => Math.abs(a - b) <= tol;
const clone = (o) => JSON.parse(JSON.stringify(o));
const assets = { a1: { size_pt: [200, 120] } };

// A picture with a scale and a bar as Add scale bar makes it (5% in from the bottom right corner)
function start(picExtra = {}) {
  const pic = { id: "p1", type: "picture", asset: "a1", frame: [100, 100, 200, 120], scale: { per_pt: 0.5, unit: "µm" }, ...picExtra };
  const bar = { id: "b1", type: "scalebar", picture: "p1", length: 20, unit: "µm", thickness: 2, size: 6, label: "above",
    anchor: { corner: "br", dx: -6, dy: -6, turn: 0 }, frame: [0, 0, 1, 1] };
  const placed = sb.barPlace(bar, pic, assets.a1);
  Object.assign(bar, { frame: placed.frame, label: placed.label }, placed.rot ? { rot: placed.rot } : {});
  const items = [pic, bar];
  sb.followScaleBars(items, assets);
  return items;
}
const follow = (items) => sb.followScaleBars(items, assets);
// The bar's line: its middle on the page, its way along, and the way to its label (above: the frame's -y)
function barLine(bar) {
  const [, , w, h] = bar.frame, t = bar.thickness ?? 2, m = frameMatrix(bar.frame, bar.rot || 0);
  const mid = apply(m, w / 2, bar.label === "above" ? h - t / 2 : t / 2);
  const lin = [m[0], m[1], m[2], m[3], 0, 0];
  return { mid, along: apply(lin, 1, 0), toLabel: apply(lin, 0, bar.label === "above" ? -1 : 1) };
}
// ... in the picture's own space (as if it weren't turned or flipped)
function ownLine(bar, pic) {
  const { mid, along, toLabel } = barLine(bar);
  const m = frameMatrix(pic.frame, pic.rot || 0, pic.flip_h, pic.flip_v), inv = invert([m[0], m[1], m[2], m[3], 0, 0]);
  return { mid: sb.ownPoint(pic, mid), along: apply(inv, ...along), toLabel: apply(inv, ...toLabel) };
}
const readable = (rot) => { const r = ((rot % 360) + 360) % 360; return Math.cos((r * Math.PI) / 180) > 1e-6 || near(r, 270, 1e-6); };
const parallel = (a, b) => near(Math.abs(a[0] * b[0] + a[1] * b[1]), 1, 1e-6);
const same = (a, b) => near(a[0], b[0], 1e-6) && near(a[1], b[1], 1e-6);

// Level bar on a level picture: as before (its outline's corner 6 pt in from the picture's)
{
  const [pic, bar] = start();
  const [x, y, w, h] = bar.frame;
  check("a new bar on a level picture sits 6 pt in from its bottom right corner, level, label above",
    near(x + w, 294) && near(y + h, 214) && !(bar.rot % 360 || 0) && bar.label === "above", JSON.stringify(bar));
  check("its anchor is kept in the picture's own space, with its turn", bar.anchor.turn === 0 && bar.anchor.seen.length === 11
    && near(bar.anchor.dx, -6) && near(bar.anchor.dy, -6), JSON.stringify(bar.anchor));
}

// Turned and flipped: the bar keeps its place and its way on the picture, its text read the right way up
const CASES = [["turned 90°", { rot: 90 }], ["turned 180°", { rot: 180 }], ["turned 270°", { rot: 270 }], ["turned 30°", { rot: 30 }],
  ["turned 200°", { rot: 200 }], ["flipped across", { flip_h: true }], ["flipped up and down", { flip_v: true }],
  ["flipped both ways", { flip_h: true, flip_v: true }], ["turned 90° and flipped", { rot: 90, flip_h: true }],
  ["turned 315° and flipped up and down", { rot: 315, flip_v: true }]];
for (const [name, change] of CASES) {
  const items = start(), [pic, bar] = items, before = ownLine(bar, pic), was = clone(bar);
  Object.assign(pic, change);
  follow(items);
  const now = ownLine(bar, pic);
  check(`${name}: the bar stays at the same place on the picture`, same(now.mid, before.mid), JSON.stringify([before.mid, now.mid]));
  check(`${name}: the bar lies along the picture as it did`, parallel(now.along, before.along), JSON.stringify([before.along, now.along]));
  check(`${name}: its label stays on the same side of it on the picture`, same(now.toLabel, before.toLabel), JSON.stringify([before.toLabel, now.toLabel, bar.label]));
  check(`${name}: its text reads the right way up`, readable(bar.rot ?? 0), `${bar.rot}`);
  check(`${name}: its length and size are unchanged`, near(bar.frame[2], was.frame[2]) && near(bar.frame[3], was.frame[3]), JSON.stringify([was.frame, bar.frame]));
  const once = clone(bar);
  follow(items);
  follow(items);
  check(`${name}: following again changes nothing`, once.frame.every((v, i) => near(v, bar.frame[i], 1e-9)) && once.rot === bar.rot
    && once.label === bar.label, JSON.stringify([once, bar]));
  for (const k of ["rot", "flip_h", "flip_v"]) delete pic[k];
  follow(items);
  check(`${name}: turned back, the bar is back as it was`, was.frame.every((v, i) => near(v, bar.frame[i])) && !((bar.rot ?? 0) % 360)
    && bar.label === was.label, JSON.stringify([was, bar]));
}

// Turned again and again, followed once each time (as the editor does: one follow per change)
{
  const items = start(), [pic, bar] = items, before = ownLine(bar, pic);
  const steps = [{ rot: 90 }, { rot: 180 }, { rot: 270 }, { rot: 270, flip_h: true }, { rot: 300, flip_h: true }, { rot: 120, flip_h: true, flip_v: true }, { rot: 0 }];
  for (const st of steps) {
    for (const k of ["rot", "flip_h", "flip_v"]) delete pic[k];
    Object.assign(pic, st);
    follow(items);
    const now = ownLine(bar, pic), name = JSON.stringify(st);
    check(`turned step by step, at ${name}: the bar at its place, its label on the same side, the right way up`,
      same(now.mid, before.mid) && same(now.toLabel, before.toLabel) && readable(bar.rot ?? 0), JSON.stringify([before, now, bar.rot, bar.label]));
  }
}

// Beside its label: left and right swap where the picture's flip or turn needs it
{
  const items = start(), [pic, bar] = items;
  sb.setLabelSide(bar, "right", pic);
  follow(items);
  const before = ownLine(bar, pic), endBefore = sb.ownPoint(pic, apply(frameMatrix(bar.frame, bar.rot || 0), bar.frame[2], bar.frame[3] / 2));
  pic.flip_h = true;
  follow(items);
  const endNow = sb.ownPoint(pic, apply(frameMatrix(bar.frame, bar.rot || 0), bar.label === "right" ? bar.frame[2] : 0, bar.frame[3] / 2));
  check("flipped across, a label right of the bar goes to its left, on the same end of it on the picture",
    bar.label === "left" && readable(bar.rot ?? 0) && same(endNow, endBefore) && near(ownLine(bar, pic).mid[1], before.mid[1]),
    JSON.stringify([bar.label, bar.rot, endBefore, endNow]));
}

// Resized while turned: the length follows the picture, the outline keeping its place from the corner
{
  const items = start({ rot: 90 }), [pic, bar] = items;
  const ownBox = () => {
    const [, , w, h] = bar.frame, m = frameMatrix(bar.frame, bar.rot || 0);
    const pts = [[0, 0], [w, 0], [w, h], [0, h]].map(([u, v]) => sb.ownPoint(pic, apply(m, u, v)));
    return [Math.max(...pts.map((p) => p[0])) - (pic.frame[0] + pic.frame[2]), Math.max(...pts.map((p) => p[1])) - (pic.frame[1] + pic.frame[3])];
  };
  const off0 = ownBox(), len0 = bar.frame[2];
  pic.frame = [pic.frame[0], pic.frame[1], pic.frame[2] * 1.5, pic.frame[3] * 1.5];
  follow(items);
  check("a turned picture made bigger: its bar's length follows, its outline as far from the picture's own corner",
    near(bar.frame[2], len0 * 1.5) && near(ownBox()[0], off0[0]) && near(ownBox()[1], off0[1]), JSON.stringify([off0, ownBox()]));
}

// Added to a picture already turned: along its own bottom edge, the label towards its middle
{
  const [pic, bar] = start({ rot: 90 });
  const own = ownLine(bar, pic);
  check("a bar added to a turned picture lies along its own bottom edge, the label towards its middle, the text upright",
    parallel(own.along, [1, 0]) && near(own.toLabel[1], -1) && own.mid[1] > pic.frame[1] + pic.frame[3] / 2 && readable(bar.rot ?? 0),
    JSON.stringify([own, bar.rot, bar.label]));
}

// Moved on its own: stays where it's put, and from there follows
{
  const items = start({ rot: 90 }), [pic, bar] = items;
  bar.frame = [bar.frame[0] + 5, bar.frame[1] - 3, bar.frame[2], bar.frame[3]];
  const put = clone(bar.frame);
  follow(items);
  check("a bar moved on its own on a turned picture stays where it's put", put.every((v, i) => near(v, bar.frame[i])), JSON.stringify([put, bar.frame]));
  const before = ownLine(bar, pic);
  pic.rot = 180;
  follow(items);
  check("and turns with the picture from there", same(ownLine(bar, pic).mid, before.mid), JSON.stringify([before.mid, ownLine(bar, pic).mid]));
}

// Turned by hand on a level picture: the bar keeps any angle it's given, upside down too
{
  const items = start(), [, bar] = items;
  for (const r of [90, 180, 33]) {
    bar.rot = r;
    follow(items);
    check(`a bar turned to ${r}° on its own keeps that turn`, bar.rot === r && bar.label === "above", JSON.stringify(bar));
  }
}

// Picture and bar turned together (a selection turned as a whole): the bar moves once
{
  const items = start(), [pic, bar] = items, pivot = [150, 300];
  const turnAbout = (frame, d) => {
    const [x, y, w, h] = frame, c = [x + w / 2 - pivot[0], y + h / 2 - pivot[1]], r = (d * Math.PI) / 180;
    const n = [pivot[0] + c[0] * Math.cos(r) - c[1] * Math.sin(r), pivot[1] + c[0] * Math.sin(r) + c[1] * Math.cos(r)];
    return [n[0] - w / 2, n[1] - h / 2, w, h];
  };
  pic.frame = turnAbout(pic.frame, 90);
  pic.rot = 90;
  bar.frame = turnAbout(bar.frame, 90);
  bar.rot = 90;
  const together = clone(bar);
  follow(items);
  check("a bar turned together with its picture isn't turned again", together.frame.every((v, i) => near(v, bar.frame[i])) && bar.rot === 90
    && bar.label === together.label, JSON.stringify([together, bar]));
}

// A bar from before 2026-12-09 on a turned picture (anchor without turn, seen without the turn and
// flips): it stays where it is, and follows from then on
{
  const items = start(), [pic, bar] = items;
  pic.rot = 90;
  pic.flip_v = true;
  bar.frame = [150, 150, bar.frame[2], bar.frame[3]];
  bar.anchor = { corner: "br", dx: -6, dy: -6, seen: [...pic.frame, 0, 0, 0, 0] };
  const old = clone(bar.frame);
  follow(items);
  check("a bar from before on a turned picture stays where it is", old.every((v, i) => near(v, bar.frame[i])) && bar.anchor.turn !== undefined
    && bar.anchor.mirror === true, JSON.stringify(bar));
  const before = ownLine(bar, pic);
  pic.rot = 180;
  follow(items);
  check("and from then on turns with its picture", same(ownLine(bar, pic).mid, before.mid) && same(ownLine(bar, pic).toLabel, before.toLabel),
    JSON.stringify([before, ownLine(bar, pic)]));
}

process.stdout.write(JSON.stringify(out));
