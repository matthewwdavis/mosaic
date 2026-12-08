// The self-test's spelling part (selftest.js: ?only=spelling, and in the whole run): prose's spell
// checker in mosaic (spelling.js; labapp's web/spelling.js and spelling.py). A misspelled word is
// underlined while a text box is typed in, without anything put into the text; a right-click's guess
// replaces it and its formatting stays; Learn keeps the word in the learned-words file prose reads
// too; Ignore; the switch takes the underlines away; Check Spelling goes through every text in the
// figure; Settings ▸ Spelling; exports are the same with the underlines showing or not.
// h: the self-test's helpers {check, until, wait, settle, out, info, shot} (shot(name): with
// &shots=1, the page waits there for a picture to be taken: document.body.dataset.spellshot)
import { rpc } from "./api.js";
import { canvas } from "./canvas.js";
import { panels } from "./panels.js";
import { replaceInRuns, spelling } from "./spelling.js";
import { textRibbon } from "./textribbon.js";
import { store } from "./store.js";
import { isMac } from "./util.js";
import { EditableSpelling, HIGHLIGHT, highlightsWork, readText } from "../../labapp/spelling.js";

const look = { font: "Helvetica", size: 12, bold: true, italic: false, color: "#336699", kern: true };
const box = (id, x, y, text, extra = {}) => ({ id, type: "shape", geom: "rect", textbox: true, frame: [x, y, 220, 40], rot: 0, flip_h: false, flip_v: false,
  stroke: null, fill: null, text: { paragraphs: [{ align: "l", runs: [{ t: text, ...look }] }], insets: [7.2, 3.6, 7.2, 3.6], wrap: true, anchor: "t", autofit: "none" },
  ...extra });

export async function spellingChecks(app, h) {
  const { until, wait, settle, out, info } = h;
  // (details without double quotes: the headless run reads the console's lines up to one)
  const check = (ok, name, detail = "") => h.check(ok, name, String(detail).replace(/"/g, "'"));
  const shot = h.shot || (async () => {});
  const ed = canvas.editor;
  const words = () => spelling.underlines.issues.map((i) => i.word);
  const drawn = () => (highlightsWork() ? CSS.highlights.get(HIGHLIGHT)?.size || 0 : document.querySelectorAll(".labapp-spelling-layer > i").length);
  const caretAtEnd = () => {
    const r = document.createRange();
    r.selectNodeContents(ed.lastElementChild || ed);
    r.collapse(false);
    getSelection().removeAllRanges();
    getSelection().addRange(r);
  };
  const rightClick = async (word) => {
    const issue = spelling.underlines.issues.find((i) => i.word === word);
    if (!issue) return null;
    const r = issue.range.getClientRects()[0];
    ed.dispatchEvent(new MouseEvent("contextmenu", { clientX: (r.left + r.right) / 2, clientY: (r.top + r.bottom) / 2, bubbles: true, cancelable: true, button: 2 }));
    await until(() => document.querySelector(".context-menu"), 4000);
    return document.querySelector(".context-menu");
  };
  const choose = (menu, label) => [...(menu?.querySelectorAll(".menu-item") || [])].find((b) => b.querySelector(".menu-label")?.textContent === label)?.click();
  const learnedFile = async (path) => { try { return new TextDecoder().decode(Uint8Array.from(atob(await rpc("selftest_read", path)), (c) => c.charCodeAt(0))); } catch (e) { return `(${e.message})`; } };

  const about = await rpc("spellcheck", "info");
  info.spellingBackend = about.backend;
  info.spellingDrawn = highlightsWork() ? "highlight" : "layer";
  check(app.prefs.spelling === true && app.prefs.spelling_language === "en-US", "spelling while typing is on by default, in US English",
    `${app.prefs.spelling} ${app.prefs.spelling_language}`);
  check(about.backend === (isMac ? "mac" : "words") && /spelling[\\/]learned-words\.txt$/.test(about.store),
    "words are looked up on this computer (the Mac's dictionary on a Mac, the word list elsewhere); learned words go in the shared file",
    JSON.stringify(about));
  const edit = app.menuSpec().find((m) => m.title === "Edit").items;
  const item = (t) => edit.find((i) => i && i.title === t);
  check(item("Check Spelling…")?.keys === (isMac ? "⌘⌥L" : "F7") && item("Check Spelling While Typing")?.check === true,
    "Edit has Check Spelling… (⌥⌘L; F7 off the Mac) and Check Spelling While Typing, ticked", JSON.stringify(edit.slice(-2)));
  check(document.querySelector('#rpanel-view [data-cmd="checkSpelling"]') && document.querySelector('#rpanel-view [data-cmd="toggleSpelling"]')?.getAttribute("aria-pressed") === "true",
    "the View tab has Check Spelling and the switch, pressed");

  // A text box typed in: its misspelled words underlined, nothing put into the text --------------
  store.setDoc(await rpc("new_document"));
  store.update("Spelling text", (d) => d.pages[0].items.push(box("spA", 60, 60, "We recieve teh ")));
  store.update("Spelling text", (d) => { d.pages[0].items[0].text.paragraphs[0].runs.push({ t: "samples", ...look, bold: false, italic: true }); });
  canvas.setZoom(2, ...canvas.toScreen(170, 80));
  await settle();
  const looks = (runs) => JSON.stringify(runs.map((r) => Object.keys(look).map((k) => r[k])));
  const runsBefore = looks(store.item("spA").text.paragraphs[0].runs);
  canvas.startEdit("spA");
  const html0 = ed.innerHTML;
  await until(() => words().length === 2, 5000);
  check(words().join() === "recieve,teh" && drawn() === 2, "misspelled words are underlined while a text box is typed in",
    `${words().join()} (${drawn()} drawn, ${info.spellingDrawn})`);
  check(ed.innerHTML === html0 && !ed.querySelector("[class*=spell]"), "and nothing is put into the text being typed (the editor's own HTML is as it was)");
  caretAtEnd();   // (the text as typed in, not all selected as when typing starts)
  await shot("underlines");
  // The word being typed isn't underlined until you move on
  caretAtEnd();
  document.execCommand("insertText", false, " wrng");
  await wait(900);
  check(!words().includes("wrng") && words().includes("recieve"), "the word being typed isn't underlined yet", words().join());
  document.execCommand("insertText", false, " ");
  await until(() => words().includes("wrng"), 4000);
  check(words().includes("wrng"), "and is once you move on from it", words().join());

  // The right-click menu: guesses, Learn, Ignore ---------------------------------------------------
  let menu = await rightClick("recieve");
  const labels = [...(menu?.querySelectorAll(".menu-item .menu-label") || [])].map((x) => x.textContent);
  check(labels[0] === "receive" && labels.includes("Learn Spelling") && labels.includes("Ignore Spelling"),
    "a right-click on an underlined word: its guesses, Learn Spelling and Ignore Spelling", labels.join(" | "));
  await shot("menu");
  choose(menu, "receive");
  await until(() => !words().includes("recieve") && readText(ed).text.startsWith("We receive"), 3000);
  check(readText(ed).text.startsWith("We receive teh samples") && !words().includes("recieve"), "a guess chosen replaces the word as if typed",
    JSON.stringify(readText(ed).text));
  menu = await rightClick("teh");
  choose(menu, "Ignore Spelling");
  await until(() => !words().includes("teh"), 3000);
  check(!words().includes("teh"), "Ignore Spelling: not underlined again in this window", words().join());
  caretAtEnd();
  document.execCommand("insertText", false, "Zorbleflux ");
  await until(() => words().includes("Zorbleflux"), 4000);
  menu = await rightClick("Zorbleflux");
  choose(menu, "Learn Spelling");
  await until(() => !words().includes("Zorbleflux"), 4000);
  const learned = await rpc("spellcheck", "learned");
  const file = await learnedFile(about.store);
  check(!words().includes("Zorbleflux") && learned.includes("Zorbleflux") && file.split("\n").includes("Zorbleflux"),
    "Learn Spelling: no longer underlined, and kept in the learned-words file prose reads too", `${learned} / ${JSON.stringify(file)}`);
  const fresh = await rpc("spellcheck", "check", { texts: ["Zorbleflux recieve"], language: "en-US" });
  check(JSON.stringify(fresh) === "[[[11,18]]]", "a learned word is known to any later check (as prose's checker reads the same file)", JSON.stringify(fresh));

  // Typing ends: what goes into the figure is what was typed, its runs' formatting as it was ------------
  canvas.commitEdit();
  await settle();
  const after = store.item("spA").text.paragraphs[0].runs;
  check(after.map((r) => r.t).join("") === "We receive teh samples wrng Zorbleflux "
    && looks(after) === runsBefore,
  "the text that goes into the figure is what was typed, each run with its own formatting", JSON.stringify(after));
  check(drawn() === 0 && spelling.underlines.issues.length === 0, "the underlines go when typing ends");

  // With the text model (textformat.js, richtext.js) -------------------------------------------
  // The underlines are never read as text; a change from the ribbon fills the editor again from the
  // runs, and the underlines are found again; a look waiting at the caret (its zero-width marker)
  // doesn't split a word; a guess keeps its run's look; Check Spelling's change is the model's
  const runsSaid = (ps) => ps.map((p) => p.runs.filter((r) => r.t).map((r) => `${r.t}${r.bold ? "/B" : ""}${r.italic ? "/I" : ""}`).join("|")).join("¶");
  const plainLook = { ...look, bold: false };
  store.update("Spelling text", (d) => d.pages[0].items.push({ ...box("spB", 60, 60, ""), text: { ...box("spB", 0, 0, "").text,
    paragraphs: [{ align: "l", runs: [{ t: "Thsi quick ", ...plainLook }, { t: "brwn", ...plainLook, italic: true }, { t: " fox", ...plainLook }] }] } }));
  await settle();
  canvas.startEdit("spB");
  const modelBare = JSON.stringify(canvas.editorModel());
  await until(() => words().join() === "Thsi,brwn", 5000);
  check(words().join() === "Thsi,brwn" && JSON.stringify(canvas.editorModel()) === modelBare,
    "model: the underlines aren't read as text (the editor's runs the same with them showing)", `${words().join()} ${runsSaid(canvas.editorModel())}`);
  canvas.setEditorRange({ start: [0, 5], end: [0, 10] });
  textRibbon.toggle("bold");
  const refilled = runsSaid(canvas.editorModel());
  await until(() => words().join() === "Thsi,brwn" && spelling.underlines.issues.every((i) => ed.contains(i.range.startContainer) && i.range.toString() === i.word) && drawn() === 2, 4000);
  check(refilled === "Thsi |quick/B| |brwn/I| fox" && words().join() === "Thsi,brwn" && drawn() === 2
    && spelling.underlines.issues.every((i) => ed.contains(i.range.startContainer) && i.range.toString() === i.word),
  "model: bold from the ribbon fills the editor again from the runs, and the underlines are drawn again on its new words",
  `${refilled} / ${words().join()} (${drawn()} drawn)`);
  // A look changed at the caret in the middle of a word, then typing: one word, not underlined
  canvas.setEditorRange({ start: [0, 19], end: [0, 19] });
  document.execCommand("insertText", false, " Hel");
  textRibbon.toggle("bold");
  document.execCommand("insertText", false, "lo ");
  const marked = readText(ed).text.includes("​");
  await wait(900);
  await until(() => !spelling.underlines.timer, 3000);
  check(marked && !words().includes("Hel") && !words().includes("lo") && words().join() === "Thsi,brwn",
    "model: a look waiting at the caret (its marker in the editor) doesn't split the word typed around it", `${marked} ${words().join()}`);
  // A guess for a word in an italic run: the word replaced, still italic, the runs around it as they were
  const brwn = spelling.underlines.issues.find((i) => i.word === "brwn");
  const r0 = brwn?.range.getClientRects()[0];
  await spelling.showMenu(brwn, r0?.left || 0, r0?.bottom || 0);
  choose(document.querySelector(".context-menu"), "brown");
  await until(() => readText(ed).text.includes("brown"), 3000);
  const afterGuess = runsSaid(canvas.editorModel());
  check(afterGuess === "Thsi |quick/B| |brown/I| fox Hel|lo /B", "model: a guess chosen keeps its run's look (italic), the other runs as they were", afterGuess);
  canvas.commitEdit();
  await settle();
  check(runsSaid(store.item("spB").text.paragraphs) === afterGuess, "and the figure gets the runs as they were shown", runsSaid(store.item("spB").text.paragraphs));
  // The see-through layer (where there's no highlight API): outside the editor, never read as text
  canvas.startEdit("spB");
  const bare = JSON.stringify(canvas.editorModel());
  const layered = new EditableSpelling(ed, spelling.checker, { overlay: true, active: () => !!canvas.editing });
  layered.soon(0);
  await until(() => layered.issues.length > 0 && document.querySelector(".labapp-spelling-layer > i"), 4000);
  const layer = document.querySelector(".labapp-spelling-layer");
  check(layer && !ed.contains(layer) && layered.issues.map((i) => i.word).join() === "Thsi" && JSON.stringify(canvas.editorModel()) === bare,
    "model: the see-through layer's underlines are outside the editor, and its runs are the same with them", `${layered.issues.map((i) => i.word)}`);
  layered.detach();
  canvas.commitEdit();
  await settle();
  // Check Spelling's change: through the model, the new letters in the first replaced letter's look
  const said = (runs) => runs.map((r) => `${r.t}${r.bold ? "/B" : ""}${r.italic ? "/I" : ""}`).join("|");
  const rr = (runs, a, b, t) => { const x = JSON.parse(JSON.stringify(runs)); replaceInRuns(x, a, b, t); return said(x); };
  const cases = [
    rr([{ t: "Hel", bold: true }, { t: "lo wrld" }], 6, 10, "world"),
    rr([{ t: "wo", bold: true }, { t: "rdd x" }], 0, 5, "word"),
    rr([{ t: "a " }, { t: "teh", italic: true }, { t: " b" }], 2, 5, "the"),
    rr([{ t: "teh" }], 0, 3, "the"),
  ];
  check(cases.join(" ; ") === "Hel/B|lo world ; word/B| x ; a |the/I| b ; the",
    "Check Spelling's change goes through the text model: each run keeps its look, a word across two takes the first's", cases.join(" ; "));

  // The switch --------------------------------------------------------------------------------
  canvas.startEdit("spA");
  await until(() => words().includes("wrng"), 4000);
  await app.run("toggleSpelling");
  await wait(100);
  check(app.prefs.spelling === false && drawn() === 0 && words().length === 0 && app.menuChecks().toggleSpelling === false
    && document.querySelector('#rpanel-view [data-cmd="toggleSpelling"]')?.getAttribute("aria-pressed") === "false",
  "switched off (Edit ▸ Check Spelling While Typing): the underlines go, the menu's tick and the ribbon's button follow", `${words()} ${drawn()}`);
  caretAtEnd();
  document.execCommand("insertText", false, "recieve ");
  await wait(900);
  check(words().length === 0 && drawn() === 0, "and typing a misspelled word draws none");
  await app.run("toggleSpelling");
  await until(() => words().includes("recieve"), 4000);
  check(app.prefs.spelling === true && words().includes("recieve"), "switched back on: underlined again", words().join());

  // Exports: the same with the underlines showing or not ------------------------------------------
  canvas.commitEdit();
  await settle();
  if (out) {
    // (the same figure both times: typing ended, then started again in the same box with nothing typed)
    const opts = { formats: ["svg", "pdf"], dpi: 150, transparent: true, pages: [0], doc_path: null };
    canvas.startEdit("spA");
    await until(() => words().includes("recieve"), 4000);
    const shown = drawn();
    const on = await rpc("export", store.doc, { base: `${out}/spelling_underlined`, ...opts });
    canvas.commitEdit();
    await app.savePrefs({ spelling: false });
    const off = await rpc("export", store.doc, { base: `${out}/spelling_off`, ...opts });
    await app.savePrefs({ spelling: true });
    const read = async (f) => atob(await rpc("selftest_read", f));
    const [svgOn, svgOff] = [await read(on.files.find((f) => f.endsWith(".svg"))), await read(off.files.find((f) => f.endsWith(".svg")))];
    check(shown > 0 && svgOn === svgOff && !/wavy|e0322b|highlight|spelling/i.test(svgOn) && /receive/.test(svgOn),
      "an export made while the underlines show is the same as one without them (the figure has none)", `${shown} shown; ${svgOn.length} vs ${svgOff.length} bytes`);
  }

  // Settings ▸ English: the dictionary's own English ------------------------------------------------
  const en = await rpc("spellcheck", "check", { texts: ["colour"], language: "en-US" });
  const gb = await rpc("spellcheck", "check", { texts: ["colour"], language: "en-GB" });
  check(en[0].length === 1 && gb[0].length === 0, "the English chosen: colour is right in UK English, not in US English", JSON.stringify([en, gb]));

  // Check Spelling: every text in the figure ----------------------------------------------------------
  store.setDoc(await rpc("new_document"));
  store.update("Texts", (d) => {
    const pg = d.pages[0];
    pg.alt = "The figur in short";
    pg.items.push(box("tTop", 40, 40, "Teh first box"));
    pg.items.push({ id: "brk", type: "bracket", frame: [40, 120, 120, 20], label: "signficant", dir: "up", size: 6, font: "Helvetica",
      stroke: { color: "#000000", width: 0.5, dash: "solid", cap: "round", join: "miter", opacity: 1 } });
    pg.items.push({ ...box("lab", 300, 40, "a"), attach: { to: "none", corner: "tl", dx: 0, dy: 0 } });
    pg.items.push({ ...box("altShape", 40, 200, "fine words"), alt: "A descripton of it" });
    d.pages.push({ ...JSON.parse(JSON.stringify(pg)), id: "pg2", name: "Page 2", alt: undefined,
      items: [box("p2a", 40, 40, "Secnd page recieve"), box("p2b", 40, 120, "recieve again")] });
    d.symbols = [{ id: "symS", name: "Key", size: [100, 40], items: [box("symText", 0, 0, "Symbl text")] }];
  });
  store.setPage(0);
  await settle();
  const seen = [];
  const dlg = await app.run("checkSpelling").then(() => document.querySelector("dialog.spelling-dialog[open]"));
  const parts = spelling.panel?.parts;
  const wordNow = () => (/“(.+)”/.exec(parts?.status.textContent || "") || [])[1] || null;
  const step = async (action, to = null) => {
    const w = wordNow();
    seen.push(w);
    if (to !== null) parts.field.value = to;
    parts[`${action}Btn`].click();
    // (the next word shown and its guesses in: the buttons work again)
    await until(() => (wordNow() !== w && !parts.changeBtn.disabled) || /done/.test(parts.status.textContent), 6000);
  };
  await until(() => wordNow() && !parts.changeBtn.disabled, 6000);
  check(dlg && parts && wordNow() === "figur", "Check Spelling starts with the first misspelled word (the figure's description)",
    parts?.status.textContent);
  await shot("check");
  await step("change", "figure");
  check(wordNow() === "Teh" && store.selection.join() === "tTop", "then a text box's, its object selected", `${wordNow()} ${store.selection}`);
  await step("ignore");
  check(wordNow() === "signficant" && store.selection.join() === "brk", "then a bracket's label", `${wordNow()} ${store.selection}`);
  await step("change", "significant");
  check(wordNow() === "descripton", "panel label “a” left alone; then a description for screen readers", wordNow());
  await step("learn");
  check(wordNow() === "Secnd" && store.pageIndex === 1, "then page 2's text, the page shown", `${wordNow()} page ${store.pageIndex}`);
  await step("ignoreAll");
  check(wordNow() === "recieve", "Ignore All: on to the next misspelled word", wordNow());
  await step("changeAll", "receive");
  check(wordNow() === "Symbl", "Change All changes the word everywhere after it; then the symbols' own text", wordNow());
  await step("ignore");
  check(/done/.test(parts.status.textContent), "and it says when it's done", parts.status.textContent);
  check(seen.join() === "figur,Teh,signficant,descripton,Secnd,recieve,Symbl", "every text in the figure, in reading order, page by page", seen.join());
  const d = store.doc;
  check(d.pages[0].alt === "The figure in short" && d.pages[0].items.find((i) => i.id === "brk").label === "significant"
    && d.pages[0].items.find((i) => i.id === "tTop").text.paragraphs[0].runs[0].t === "Teh first box"
    && d.pages[1].items.map((i) => i.text.paragraphs[0].runs[0].t).join("|") === "Secnd page receive|receive again"
    && d.pages[1].items[0].text.paragraphs[0].runs[0].bold === true,
  "its changes are in the figure (Change, Change All; Ignore leaves the word), formatting kept",
  JSON.stringify([d.pages[0].alt, d.pages[1].items.map((i) => i.text.paragraphs[0].runs[0].t)]));
  dlg?.close();
  const undoneTo = JSON.stringify(store.doc.pages[1].items[1].text);
  store.undo();
  check(JSON.stringify(store.doc.pages[1].items[1].text) !== undoneTo && /recieve again/.test(JSON.stringify(store.doc.pages[1].items[1].text)),
    "each change is an ordinary edit: Undo takes it back");

  // Settings ▸ Spelling: the switch, the English, the words learned (Forget) ------------------------------
  const prefs = panels.preferencesDialog();
  const fs = prefs.querySelector(".spelling-settings");
  await until(() => fs?.querySelectorAll(".spelling-forget").length >= 2, 4000);
  const listed = [...(fs?.querySelectorAll(".spelling-learned li span") || [])].map((s) => s.textContent);
  check(fs && fs.querySelector("#pref-spelling").checked && fs.querySelector("#pref-spelling-language").value === "en-US"
    && listed.includes("Zorbleflux") && listed.includes("descripton"), "Settings ▸ Spelling: the switch, the English and the words learned", listed.join());
  fs.scrollIntoView({ block: "center" });
  await shot("settings");
  const lang = fs.querySelector("#pref-spelling-language");
  lang.value = "en-GB";
  lang.dispatchEvent(new Event("change"));
  await until(() => app.prefs.spelling_language === "en-GB", 3000);
  check(app.prefs.spelling_language === "en-GB", "the English is chosen there", app.prefs.spelling_language);
  for (const b of [...fs.querySelectorAll(".spelling-forget")]) b.click();
  await until(() => !fs.querySelector(".spelling-forget"), 4000);
  check((await rpc("spellcheck", "learned")).length === 0 && !/Zorbleflux/.test(await learnedFile(about.store)), "Forget takes a learned word out again");
  await app.savePrefs({ spelling_language: "en-US" });
  prefs.close();
  store.setPage(0);
  canvas.fit();
}
