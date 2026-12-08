// Object styles' aspects (mosaic/ui/js/objectstyles.js), run in Node by test_object_styles.py:
// prints {check name: true/false or what went wrong}
const [, , moduleUrl] = process.argv;
const os = await import(moduleUrl);
const clone = (o) => JSON.parse(JSON.stringify(o));
const out = {};
const check = (name, ok, detail = "") => { out[name] = ok ? true : `failed ${detail}`; };

const line = (id, stroke, extra = {}) => ({ id, type: "line", points: [[0, 0], [10, 0]], arrow_start: null, arrow_end: null, outline: null,
  stroke: { color: "#000000", width: 1, dash: "solid", cap: "round", join: "round", opacity: 1, ...stroke }, ...extra });
const rect = (id, extra = {}) => ({ id, type: "shape", geom: "rect", frame: [0, 0, 10, 10], stroke: { color: "#000000", width: 1 },
  fill: { color: "#ffffff" }, outline: null, ...extra });
const doc = (items, styles) => ({ pages: [{ items }], object_styles: styles });

// A style made from a red 2 pt dashed line, with only the width and dashes ticked
const src = line("a", { color: "#ff0000", width: 2, dash: "dash", swatch: "sw1" });
const st = os.setAspects({ id: "os1", name: "Wide dashed", ...os.formatOf(src) }, ["line_width", "line_dash"]);
check("aspects stored as the ticked keys", JSON.stringify(st.aspects) === '["line_width","line_dash"]', JSON.stringify(st.aspects));
check("a line's style has no fill aspects", !os.aspectsOf(st).some((a) => a.part === "fill") && os.aspectsOf(st).some((a) => a.key === "arrowheads"));

// Applying it with colour unticked keeps the object's colour (and its swatch link)
const b = line("b", { color: "#0000ff", width: 1, swatch: "sw2", cap: "flat" }, { arrow_end: { type: "triangle" } });
os.applyObjectStyle(b, st);
check("apply with colour unticked keeps the colour", b.stroke.color === "#0000ff" && b.stroke.swatch === "sw2", JSON.stringify(b.stroke));
check("apply sets the ticked aspects", b.stroke.width === 2 && b.stroke.dash === "dash" && b.object_style === "os1", JSON.stringify(b.stroke));
check("apply leaves unticked ends and arrowheads", b.stroke.cap === "flat" && b.arrow_end?.type === "triangle", JSON.stringify(b));
check("the object matches the style in what it sets", !os.differs(b, st));
b.stroke.color = "#00ff00";
check("a colour change isn't a difference when colour isn't set", !os.differs(b, st));
b.stroke.width = 3;
check("a width change is", os.differs(b, st));

// An old style (no aspects): everything, as before
const old = { id: "os2", name: "Old", ...os.formatOf(src) };
check("an old style sets every aspect", os.setsAll(old) && os.tickedAspects(old).length === os.aspectsOf(old).length);
const c = line("c", { color: "#0000ff", width: 1, cap: "flat" }, { arrow_end: { type: "triangle" } });
os.applyObjectStyle(c, old);
check("an old style gives its whole look", JSON.stringify(c.stroke) === JSON.stringify(src.stroke) && c.arrow_end === null,
  JSON.stringify(c));
check("setAspects with all ticked leaves no aspects list", !("aspects" in os.setAspects(clone(old), os.aspectsOf(old).map((a) => a.key))));

// No line / no fill belong to the colour aspect
const filled = rect("r1", { fill: { color: "#ff0000", opacity: 0.5 } });
const noFill = { id: "os3", name: "Hollow", ...os.formatOf(rect("r0", { fill: null })) };
os.setAspects(noFill, ["fill_opacity", "line_width"]);
const r2 = clone(filled);
os.applyObjectStyle(r2, noFill);
check("fill transparency alone doesn't take a fill away", r2.fill?.color === "#ff0000" && r2.fill.opacity === 0.5, JSON.stringify(r2.fill));
os.setAspects(noFill, ["fill_color"]);
os.applyObjectStyle(r2, noFill);
check("fill colour ticked: no fill", r2.fill === null);
// A style's line given to an object with none brings the style's line whole
const lined = { id: "os4", name: "Lined", ...os.formatOf(rect("r3", { stroke: { color: "#123456", width: 4 } })) };
os.setAspects(lined, ["line_color"]);
const bare = rect("r4", { stroke: null });
os.applyObjectStyle(bare, lined);
check("a line where there was none comes whole", bare.stroke?.color === "#123456" && bare.stroke.width === 4, JSON.stringify(bare.stroke));
const bare2 = rect("r5", { stroke: null });
os.setAspects(lined, ["line_width"]);
os.applyObjectStyle(bare2, lined);
check("width alone doesn't give a line to an object without one", bare2.stroke === null && !os.differs(bare2, lined));

// Updating the style from an object: only what it sets; objects using it follow there, keeping
// their own changes
const s5 = os.setAspects({ id: "os5", name: "W", ...os.formatOf(line("x", { color: "#ff0000", width: 2 })) }, ["line_width", "line_dash"]);
const u1 = line("u1", { color: "#00ff00", width: 2 }, { object_style: "os5" });
const u2 = line("u2", { color: "#0000ff", width: 5 }, { object_style: "os5" });   // width changed by hand
const d5 = doc([u1, u2], [s5]);
const before = clone(s5);
os.takeLook(s5, line("m", { color: "#abcdef", width: 3, dash: "sysDot" }));
os.restyle(d5, before, s5);
check("update the style takes only what it sets", s5.stroke.width === 3 && s5.stroke.dash === "sysDot" && s5.stroke.color === "#ff0000",
  JSON.stringify(s5.stroke));
check("objects using it follow in what it sets", u1.stroke.width === 3 && u1.stroke.dash === "sysDot" && u1.stroke.color === "#00ff00",
  JSON.stringify(u1.stroke));
check("an object changed by hand keeps that change", u2.stroke.width === 5 && u2.stroke.dash === "sysDot" && u2.stroke.color === "#0000ff",
  JSON.stringify(u2.stroke));

// Old styles' follow-the-style behaviour, unchanged: field by field, whole arrowheads
const s6 = { id: "os6", name: "All", ...os.formatOf(line("y", { color: "#ff0000", width: 2 })) };
const v1 = line("v1", { color: "#ff0000", width: 3 }, { object_style: "os6" });
const d6 = doc([v1], [s6]);
const b6 = clone(s6);
os.takeLook(s6, line("n", { color: "#0000ff", width: 2 }, { arrow_end: { type: "stealth" } }));
os.restyle(d6, b6, s6);
check("an old style: colour and arrowheads follow, the width changed by hand stays",
  v1.stroke.color === "#0000ff" && v1.stroke.width === 3 && v1.arrow_end?.type === "stealth" && !("aspects" in s6), JSON.stringify(v1));

// Aspects ticked later go to the objects using the style (main.setObjectStyleAspects does this
// with applyAspects); unticked ones stay
const s7 = os.setAspects({ id: "os7", name: "L", ...os.formatOf(line("z", { color: "#ff0000", width: 2 })) }, ["line_width"]);
const w1 = line("w1", { color: "#00ff00", width: 2 }, { object_style: "os7" });
const was = new Set(os.tickedAspects(s7).map((a) => a.key));
os.setAspects(s7, ["line_width", "line_color"]);
os.applyAspects(w1, s7, os.tickedAspects(s7).map((a) => a.key).filter((k) => !was.has(k)));
check("an aspect ticked later goes to the objects", w1.stroke.color === "#ff0000" && w1.stroke.width === 2, JSON.stringify(w1.stroke));

// Pictures and words
const look = os.lookWith(line("p", { color: "#00ff00", width: 1 }), st);
check("lookWith: the object's look with what the style sets", look.stroke.color === "#00ff00" && look.stroke.width === 2, JSON.stringify(look));
check("aspectWords", os.aspectWords(st) === "line width and dashes", os.aspectWords(st));
check("aspectValue", os.aspectValue(st, "line_width") === "2 pt" && os.aspectValue(st, "line_dash") === "Dash"
  && os.aspectValue(st, "line_color", (id) => (id === "sw1" ? "Red" : null)) === "Red (#FF0000)", os.aspectValue(st, "line_color"));
check("isTicked of a part the style hasn't is false", !os.isTicked(st, "fill_color"));
// Groups take a style part by part
const g = { id: "g", type: "group", items: [line("g1", { color: "#0000ff" }), rect("g2")] };
os.applyObjectStyle(g, st);
check("a group's parts each take the style", g.items.every((x) => x.stroke.width === 2 && x.object_style === "os1") && g.items[0].stroke.color === "#0000ff");
console.log(JSON.stringify(out));
