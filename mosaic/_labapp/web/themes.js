// The Settings gallery of interface themes, shared by the apps (labapp themes.py has the list):
// each theme a small picture of the app's window in its colours, in groups (the app's own, the
// RStudio favourites, Crops, Science); choosing one applies it at once. "Match the system" (first)
// switches between a day theme and a night theme as the system goes light or dark; the two lists
// under the gallery choose them. Arrow keys move through the themes and choose as they go (a radio
// group). Served to each app's page as labapp/themes.js and labapp/themes.css by server.py.
//
//   const el = themeGallery({
//     themes,                       // [{id, name, group, dark, colors}] (themes.catalog())
//     groups: { archive: "archive", RStudio: "RStudio favourites", Crops: "Crops", Science: "Science" },
//     prefs: () => app.prefs,       // {theme, theme_day, theme_night} as they are now
//     save: (changes) => app.setPrefs(changes),   // a promise; the gallery marks the choice after it
//     preview: (colors, x, w) => [...],   // a theme's picture (SVG elements in a 72 x 44 box), or the default
//     overlay: (colors) => [...],   // drawn over a whole tile (mosaic: the white page), optional
//     announce: (words) => {},      // for screen readers, optional
//     hint: "Themes colour the interface only…",  // under the gallery, optional
//   });
//   el.refresh();                   // mark the theme chosen elsewhere (a menu)
//
// The tiles keep the class names mosaic has always had (.theme-gallery, .theme-tile[data-theme-id],
// #pref-theme-day, #pref-theme-night), so its own styles and self-test keep working.

import { t } from "./i18n.js";

const NS = "http://www.w3.org/2000/svg";

export function svg(tag, attrs = {}) {
  const el = document.createElementNS(NS, tag);
  for (const [k, v] of Object.entries(attrs)) el.setAttribute(k, String(v));
  return el;
}

function el(tag, attrs = {}, ...kids) {
  const e = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) {
    if (v === undefined || v === null || v === false) continue;
    if (k === "class") e.className = v;
    else e.setAttribute(k, v === true ? "" : String(v));
  }
  for (const kid of kids.flat()) if (kid !== null && kid !== undefined && kid !== false) e.append(kid instanceof Node ? kid : String(kid));
  return e;
}

// The picture when an app gives none: a title bar with its button, a side pane with three lines,
// and the window's own colour around them
export function defaultPreview(c, x = 0, w = 72) {
  return [
    svg("rect", { x, width: w, height: 44, fill: c.bg }),
    svg("rect", { x, width: w, height: 9, fill: c.panel }),
    svg("rect", { x: x + w - 18, y: 2.5, width: 14, height: 4, rx: 2, fill: c.accent }),
    svg("rect", { x, y: 9, width: Math.min(14, w), height: 35, fill: c.panel2 || c.panel }),
    svg("rect", { x: x + 3, y: 13, width: Math.min(8, w - 3), height: 2, fill: c.text }),
    svg("rect", { x: x + 3, y: 18, width: Math.min(6, w - 3), height: 2, fill: c.muted }),
    svg("rect", { x: x + 3, y: 23, width: Math.min(8, w - 3), height: 2, fill: c.text }),
  ];
}

// The theme in use: the chosen one, or the day or night theme under Match the system
export function themeInUse(prefs, systemDark) {
  const t = prefs?.theme || "system";
  if (t !== "system") return t;
  return systemDark ? prefs?.theme_night || "dark" : prefs?.theme_day || "light";
}

export function themeGallery({ themes: given = [], groups: titles = {}, prefs, save, preview = defaultPreview, overlay = null, announce = null, hint = "" } = {}) {
  // (names and group titles in the language in use, drawn each time: an app that got them in English
  // before the language was chosen still shows them translated; a name already translated, or an
  // editor theme's own name, stays as it is)
  const themes = given.map((x) => ({ ...x, name: t(x.name) }));
  const groups = Object.fromEntries(Object.entries(titles).map(([k, v]) => [k, t(v)]));
  const byId = Object.fromEntries(themes.map((t) => [t.id, t]));
  const now = () => (typeof prefs === "function" ? prefs() : prefs) || {};
  const order = Object.keys(groups);
  const tiles = [];
  const tile = (id, name, parts) => {
    const pic = svg("svg", { viewBox: "0 0 72 44", "aria-hidden": "true" });
    pic.append(...parts);
    const b = el("button", { type: "button", class: "theme-tile", role: "radio", "data-theme-id": id, tabindex: -1, "aria-checked": "false" },
      pic, el("span", {}, name));
    b.addEventListener("click", () => choose(id));
    tiles.push(b);
    return b;
  };
  const whole = (c) => [...preview(c, 0, 72), ...(overlay ? overlay(c) : [])];
  const day = el("select", { id: "pref-theme-day" }), night = el("select", { id: "pref-theme-night" });
  for (const [sel, key] of [[day, "theme_day"], [night, "theme_night"]]) {
    for (const g of order) {
      const og = el("optgroup", { label: groups[g] });
      og.append(...themes.filter((t) => t.group === g).map((t) => el("option", { value: t.id }, t.name)));
      if (og.childElementCount) sel.append(og);
    }
    sel.value = now()[key] || (key === "theme_day" ? "light" : "dark");
    sel.addEventListener("change", () => { Promise.resolve(save({ [key]: sel.value })).then(() => mark()); });
  }
  const dayNight = el("div", { class: "theme-daynight" },
    el("div", { class: "field" }, el("label", { for: "pref-theme-day" }, t("By day")), day),
    el("div", { class: "field" }, el("label", { for: "pref-theme-night" }, t("At night")), night));
  const systemPreview = () => {
    const d = byId[day.value] || byId.light, n = byId[night.value] || byId.dark;
    if (!d || !n) return [];
    return [...preview(d.colors, 0, 36), ...preview(n.colors, 36, 36), ...(overlay ? overlay(d.colors) : [])];
  };
  const mark = () => {
    const p = now();
    const cur = p.theme || "system";
    day.value = p.theme_day || "light";
    night.value = p.theme_night || "dark";
    for (const b of tiles) {
      const on = b.dataset.themeId === cur;
      b.setAttribute("aria-checked", on ? "true" : "false");
      b.tabIndex = on ? 0 : -1;
    }
    dayNight.hidden = cur !== "system";
    const sys = tiles.find((b) => b.dataset.themeId === "system")?.querySelector("svg");
    if (sys) sys.replaceChildren(...systemPreview());
  };
  const choose = (id, focus = false) => {
    Promise.resolve(save({ theme: id })).then(() => mark());
    if (focus) tiles.find((b) => b.dataset.themeId === id)?.focus();
    announce?.(id === "system" ? t("Theme: match the system") : t("Theme: {name}", { name: String(byId[id]?.name) }));
  };
  const gallery = el("div", { class: "theme-gallery", role: "radiogroup", "aria-label": t("Theme") });
  order.forEach((g, i) => {
    const own = themes.filter((t) => t.group === g);
    if (!own.length) return;
    const grid = el("div", { class: "theme-grid" });
    if (i === 0) grid.append(tile("system", t("Match the system"), systemPreview()));
    grid.append(...own.map((t) => tile(t.id, t.name, whole(t.colors))));
    gallery.append(el("h3", { class: "theme-group" }, groups[g]), grid);
  });
  gallery.addEventListener("keydown", (e) => {
    const i = tiles.indexOf(document.activeElement);
    const step = { ArrowRight: 1, ArrowDown: 1, ArrowLeft: -1, ArrowUp: -1 }[e.key];
    if (i < 0 || !step) return;
    e.preventDefault();
    choose(tiles[(i + step + tiles.length) % tiles.length].dataset.themeId, true);
  });
  mark();
  const box = el("div", { class: "theme-chooser" }, gallery, dayNight, hint ? el("p", { class: "hint" }, hint) : "");
  box.refresh = mark;
  return box;
}
