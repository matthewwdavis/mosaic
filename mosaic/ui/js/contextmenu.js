// Right-click menus: the commands for what was clicked, each with its shortcut, as in PowerPoint.
// They open with a right-click (Control-click on a Mac), the menu key or Shift+F10; arrow keys
// move, a letter jumps to a command, Enter chooses, Escape closes. A line with ▸ opens more
// commands beside the menu, when pointed at or clicked, or with → or Enter; ← or Escape goes back.

import { h, s } from "./util.js";

let menu = null;
let sub = null;        // a submenu open beside the menu: {el, item: its line in the menu}
let subTimer = null;   // pointing at another line closes the submenu after a moment
let back = null;
let anchor = [0, 0];
let closed = null;     // called once the menu is gone

// At the pointer, opening upwards or leftwards where it would run off the window, and kept inside it
function place() {
  menu.style.maxHeight = `${window.innerHeight - 16}px`;
  const w = menu.offsetWidth, ht = menu.offsetHeight, [x, y] = anchor;
  const left = x + w + 8 > window.innerWidth ? x - w : x, top = y + ht + 8 > window.innerHeight ? y - ht : y;
  menu.style.left = `${Math.max(8, Math.min(left, window.innerWidth - w - 8))}px`;
  menu.style.top = `${Math.max(8, Math.min(top, window.innerHeight - ht - 8))}px`;
}
// A submenu beside its line, its first command level with it: to the right, or to the left where
// there's no room
function placeSub() {
  sub.el.style.maxHeight = `${window.innerHeight - 16}px`;
  const r = sub.item.getBoundingClientRect(), m = menu.getBoundingClientRect(), box = sub.el.getBoundingClientRect();
  const first = sub.el.querySelector(".menu-item")?.getBoundingClientRect();
  const w = box.width, ht = box.height, top = r.top - (first ? first.top - box.top : 0);
  const left = m.right + w + 8 > window.innerWidth ? m.left - w + 2 : m.right - 2;
  sub.el.style.left = `${Math.max(8, Math.min(left, window.innerWidth - w - 8))}px`;
  sub.el.style.top = `${Math.max(8, Math.min(top, window.innerHeight - ht - 8))}px`;
}

// The arrow on a line that opens a submenu (the Objects list's closed-group icon)
function chevron() {
  const svg = s("svg", { viewBox: "0 0 24 24", class: "icon submenu-arrow", "aria-hidden": "true" });
  svg.append(s("path", { d: "M9 6l6 6-6 6" }));
  return svg;
}

// A menu's lines; null and false are left out, and so are lines with nothing on one side
function fill(el, entries) {
  const list = [];
  for (const e of entries.filter(Boolean)) {
    if (e !== "-" || (list.length && list[list.length - 1] !== "-")) list.push(e);
  }
  while (list[list.length - 1] === "-") list.pop();
  for (const e of list) {
    if (e === "-") {
      el.append(h("div", { class: "menu-sep", role: "separator" }));
      continue;
    }
    if (e.heading) {
      el.append(h("div", { class: "menu-heading", role: "presentation" }, e.heading));
      continue;
    }
    if (e.chips) {
      el.append(chipRow(e));
      continue;
    }
    const checkable = e.checked !== undefined;
    const item = h("button", { type: "button", class: "menu-item", tabindex: -1, "data-value": e.value,
      role: checkable ? "menuitemcheckbox" : "menuitem", "aria-checked": checkable ? String(!!e.checked) : null,
      "aria-disabled": e.disabled ? "true" : null, "aria-haspopup": e.items ? "menu" : null,
      "aria-expanded": e.items ? "false" : null, "aria-description": e.tip || null,
      ...(e.tip ? { "data-tip-name": e.label, "data-tip-keys": e.keys || "", "data-tip-desc": e.tip } : {}) },
    h("span", { class: "check", "aria-hidden": "true" }, checkable ? "✓" : ""),
    h("span", { class: "menu-label" },
      e.swatch ? h("span", { class: "chip", style: { background: e.swatch }, "aria-hidden": "true" }) : null,
      e.picture ? h("span", { class: "menu-pic" }, e.picture) : null, e.label,
      e.note ? h("span", { class: "menu-note" }, `: ${e.note}`) : null),
    e.items ? chevron() : e.keys ? h("kbd", {}, e.keys) : h("span"));
    item.addEventListener("click", () => contextMenu.choose(e, item));
    if (e.over) item.addEventListener("focus", () => e.over());
    item.addEventListener("pointermove", () => {
      if (document.activeElement !== item) item.focus({ preventScroll: true });
      contextMenu.hover(e, item);
    });
    el.append(item);
  }
  el.addEventListener("keydown", (ev) => contextMenu.key(ev));
  el.addEventListener("contextmenu", (ev) => ev.preventDefault());
}

// A row of colour chips (the colour menus' "This figure" and "Recent", colourtools.js): each a
// line of the menu to the keys too (← → along the row, ↓ ↑ off it), its name and what it is in its
// callout (labapp's tips.js), the colour the field has ticked
function chipRow(e) {
  const row = h("div", { class: "menu-chips", role: "group", "aria-label": e.label });
  for (const c of e.chips) {
    const b = h("button", { type: "button", class: "menu-item menu-chip", tabindex: -1, role: "menuitemradio",
      "aria-checked": String(!!c.checked), "aria-label": `${c.name}${c.desc ? `: ${c.desc}` : ""}`,
      "data-tip-name": c.name, "data-tip-desc": c.desc || "", "data-colour": c.color, style: { backgroundColor: c.color } },
    h("span", { class: "menu-label visually-hidden" }, c.name));
    b.addEventListener("click", () => { contextMenu.close(); e.run(c.color); });
    b.addEventListener("pointermove", () => { if (document.activeElement !== b) b.focus({ preventScroll: true }); });
    row.append(b);
  }
  return row;
}

export const contextMenu = {
  get open() { return !!menu; },
  // entries: { label, keys, run, disabled, checked, swatch (a colour chip), picture (an element
  // before the label), note (why it's greyed out, after it), tip (its callout), value, items (a
  // submenu's entries, instead of run), over (called as it's pointed at, or come to with the keys) },
  // "-" for a line between groups or { heading } over a group.
  // opts: label (the menu's name), focusChecked (start on the ticked line: a picture menu), closed
  // (called when the menu goes, before a chosen command runs)
  show(entries, x, y, returnFocus = document.activeElement, opts = {}) {
    this.close(false);
    back = returnFocus;
    closed = opts.closed || null;
    menu = h("div", { class: "popup-menu context-menu", role: "menu", "aria-label": opts.label || "Commands" });
    fill(menu, entries);
    document.body.append(menu);
    anchor = [x, y];
    place();
    const start = (opts.focusChecked && this.items().find((b) => b.getAttribute("aria-checked") === "true")) || this.items()[0];
    start?.focus({ preventScroll: true });
    start?.scrollIntoView({ block: "nearest" });
  },
  items(el = menu) { return el ? [...el.querySelectorAll(".menu-item")] : []; },
  choose(e, item) {
    if (e.disabled) return;
    if (e.items) {
      this.openSub(e, item, true);
      return;
    }
    this.close();
    e.run();
  },
  // The pointer over a line: a submenu's line opens it; another line in the menu closes it
  // after a moment, so it stays open while the pointer crosses other lines on the way to it
  hover(e, item) {
    clearTimeout(subTimer);
    if (!sub || sub.item === item || sub.el.contains(item)) {
      if (!sub && e.items && !e.disabled) this.openSub(e, item, false);
      return;
    }
    subTimer = setTimeout(() => {
      this.closeSub(false);
      if (e.items && !e.disabled && item.isConnected) this.openSub(e, item, false);
    }, 250);
  },
  openSub(e, item, focusFirst) {
    if (sub?.item !== item) {
      this.closeSub(false);
      const el = h("div", { class: "popup-menu context-menu submenu", role: "menu", "aria-label": e.label });
      fill(el, e.items);
      el.addEventListener("pointermove", () => clearTimeout(subTimer));   // (between its lines too)
      document.body.append(el);
      sub = { el, item };
      item.setAttribute("aria-expanded", "true");
      placeSub();
    }
    if (focusFirst) this.items(sub.el)[0]?.focus({ preventScroll: true });
  },
  closeSub(refocus) {
    clearTimeout(subTimer);
    if (!sub) return;
    sub.el.remove();
    sub.item.setAttribute("aria-expanded", "false");
    if (refocus) sub.item.focus({ preventScroll: true });
    sub = null;
  },
  close(refocus = true) {
    if (!menu) return;
    this.closeSub(false);
    menu.remove();
    menu = null;
    closed?.();
    closed = null;
    if (refocus && back?.isConnected) back.focus({ preventScroll: true });
    back = null;
  },
  key(ev) {
    ev.stopPropagation();
    const inSub = !!sub?.el.contains(ev.target);
    const items = this.items(inSub ? sub.el : menu), i = items.indexOf(document.activeElement), n = items.length;
    // (moving on in the menu closes a submenu that pointing opened)
    const go = (j) => { ev.preventDefault(); if (!inSub) this.closeSub(false); items[(j + n) % n]?.focus(); };
    // In a row of colour chips: ← → along it, ↓ ↑ to the lines after and before it
    const row = items[i]?.classList.contains("menu-chip") ? items[i].parentElement : null;
    if (row && (ev.key === "ArrowLeft" || ev.key === "ArrowRight")) return go(i + (ev.key === "ArrowRight" ? 1 : -1));
    if (row && ev.key === "ArrowDown") return go(Math.max(items.findIndex((b, k) => k > i && b.parentElement !== row), 0));
    if (row && ev.key === "ArrowUp") return go(items.findIndex((b) => b.parentElement === row) - 1);
    if (inSub && (ev.key === "Escape" || ev.key === "ArrowLeft")) {
      ev.preventDefault();
      this.closeSub(true);
    } else if (ev.key === "Escape" || ev.key === "Tab" || ev.key === "ContextMenu" || (ev.key === "F10" && ev.shiftKey)) {
      ev.preventDefault();
      this.close();
    } else if (ev.key === "ArrowDown") go(i + 1);
    else if (ev.key === "ArrowUp") go(i < 0 ? n - 1 : i - 1);
    else if (ev.key === "Home") go(0);
    else if (ev.key === "End") go(n - 1);
    else if (ev.key === "Enter" || ev.key === " " || (ev.key === "ArrowRight" && items[i]?.getAttribute("aria-haspopup"))) {
      ev.preventDefault();
      if (i >= 0) items[i].click();
    } else if (ev.key.length === 1 && !ev.metaKey && !ev.ctrlKey && !ev.altKey) {
      // A letter jumps to the next command starting with it
      const ch = ev.key.toLowerCase();
      for (let k = 1; k <= n; k++) {
        const b = items[(i + k + n) % n];
        if (b.querySelector(".menu-label").textContent.toLowerCase().startsWith(ch)) {
          if (!inSub) this.closeSub(false);
          b.focus();
          break;
        }
      }
    }
  },
};

// A press outside the menus or leaving the window closes them; resizing the window keeps them inside it
document.addEventListener("pointerdown", (e) => {
  if (menu && !menu.contains(e.target) && !sub?.el.contains(e.target)) contextMenu.close(false);
}, true);
window.addEventListener("blur", () => contextMenu.close(false));
window.addEventListener("resize", () => {
  if (menu) place();
  if (sub) placeSub();
});
