// History's Combine window (app.historyCombine: another draft from File ▸ History…, or a copy from
// File ▸ Combine with a Copy…): what comes in from the other side, then each thing changed on both
// sides, one per row, with a small picture of it on each side (the side's page, drawn by the engine
// and cropped round the object's box: figuresides.py) and a choice, this figure's by default.
// Resolves to the choices ({key: "theirs"} for each "Use the other's") or null (Cancel: nothing changes).
import { rpc } from "./api.js";
import { h } from "./util.js";

const BASE = location.pathname.replace(/ui\/[^/]*$/, "");   // (as api.js's: the engine's URLs)
const PW = 150, PH = 96;   // a preview's box, in CSS pixels
const KIND = {
  "changed in both": "Changed in both",
  "changed here, deleted there": "Changed here, deleted in the other",
  "deleted here, changed there": "Deleted here, changed in the other",
};

// What comes in, in a sentence ("2 objects changed and 1 added; 1 page added; the title")
export function summaryText(s, conflicts = 0) {
  if (!s) return "";
  const n = (k, one, many = `${one}s`) => `${k} ${k === 1 ? one : many}`;
  const parts = [];
  const o = s.objects || {}, p = s.pages || {};
  const objs = [o.changed && `${n(o.changed, "object")} changed`, o.added && `${o.changed ? o.added : n(o.added, "object")} added`,
    o.removed && `${o.changed || o.added ? o.removed : n(o.removed, "object")} removed`].filter(Boolean);
  if (objs.length) parts.push(objs.length > 1 ? `${objs.slice(0, -1).join(", ")} and ${objs.at(-1)}` : objs[0]);
  const pages = [p.added && `${n(p.added, "page")} added`, p.removed && `${n(p.removed, "page")} removed`,
    p.changed && (p.changed === 1 ? "1 page's settings changed" : `${p.changed} pages' settings changed`),
    p.moved && "the pages' order"].filter(Boolean);
  parts.push(...pages);
  if (s.pictures) parts.push(`${n(s.pictures, "picture")} updated`);
  for (const k of s.settings || []) parts.push(k === "title" ? "the title" : k.replace(/_/g, " "));
  if (!parts.length) {
    return conflicts ? "Nothing else comes in." : "Nothing comes in: this figure already has every change made there.";
  }
  return `What comes in: ${parts.join("; ")}.`;
}

// The window. got: history_combine_start's answer
export function combineWindow(panels, got) {
  return new Promise((resolve) => {
    const choice = new Map(got.conflicts.map((c) => [c.key, "mine"]));
    const theirsWord = got.theirs.copy ? `“${got.theirs.name}”` : `the draft “${got.theirs.name}”`;
    const when = new Date(got.base.t * 1000).toLocaleString(undefined, { dateStyle: "medium", timeStyle: "short" });
    const boxes = new Map();   // "side/page" -> Promise<{size, boxes}>
    const boxesOf = (side, page) => {
      const k = `${side}/${page}`;
      if (!boxes.has(k)) boxes.set(k, rpc("history_side_boxes", got.token, side, page).catch(() => null));
      return boxes.get(k);
    };
    const seen = typeof IntersectionObserver === "function"
      ? new IntersectionObserver((els) => { for (const e of els) if (e.isIntersecting) { seen.unobserve(e.target); e.target._draw?.(); } })
      : null;

    // A small picture of the conflict on one side: the object cropped from its page (its box
    // outlined), a whole page, or a style's or setting's value in words
    function preview(c, side) {
      const el = h("div", { class: "combine-preview", "data-side": side });
      if (c.text) { el.append(h("span", { class: "combine-words" }, c.text[side])); return el; }
      const page = c.page[side];
      if (page == null) { el.append(h("span", { class: "combine-words" }, side === "mine" ? "Not in this figure" : "Not in the other")); return el; }
      const id = c.what === "page" ? null : c.item?.[side] || (c.what === "object" ? c.id : null);
      if (c.what === "object" && !id) { el.append(h("span", { class: "combine-words" }, "Deleted")); return el; }
      el._draw = async () => {
        const info = got.sides[side]?.pages?.[page];
        const at = id ? await boxesOf(side, page) : null;
        const [pw, ph] = at?.size || [info?.width || 1, info?.height || 1];
        let r = [0, 0, pw, ph];
        const b = id ? at?.boxes?.[id] : null;
        if (b) {
          const pad = Math.max(6, 0.2 * Math.max(b[2] - b[0], b[3] - b[1]));
          r = [b[0] - pad, b[1] - pad, b[2] + pad, b[3] + pad];
        }
        const s = Math.min(PW / (r[2] - r[0]), PH / (r[3] - r[1]));
        const ox = (PW - (r[2] - r[0]) * s) / 2 - r[0] * s, oy = (PH - (r[3] - r[1]) * s) / 2 - r[1] * s;
        const px = Math.min(1920, Math.ceil(pw * s * (window.devicePixelRatio || 1)));
        // (sized by width and height, never scaled with a transform: WebKit blurs those when zoomed)
        const img = h("img", { alt: "", src: `${BASE}sides/${got.token}/${side}/${page}?w=${px}`,
          style: { width: `${pw * s}px`, height: `${ph * s}px`, left: `${ox}px`, top: `${oy}px` } });
        el.replaceChildren(img);
        if (b) {
          el.append(h("span", { class: "combine-outline", style: {
            left: `${ox + b[0] * s}px`, top: `${oy + b[1] * s}px`, width: `${(b[2] - b[0]) * s}px`, height: `${(b[3] - b[1]) * s}px` } }));
        }
      };
      if (seen) seen.observe(el); else el._draw();
      return el;
    }

    const rows = got.conflicts.map((c, i) => {
      const name = `combine-${i}`;
      const pick = (side, label) => {
        const input = h("input", { type: "radio", name, value: side, checked: side === "mine" });
        input.addEventListener("change", () => { if (input.checked) { choice.set(c.key, side); row.dataset.choice = side; } });
        return h("label", { class: "combine-pick" }, input, h("span", {}, label));
      };
      const mine = pick("mine", "Keep this figure's"), theirs = pick("theirs", "Use the other's");
      const side = (which, label, radio) => {
        const p = preview(c, which);
        p.addEventListener("click", () => { const r = radio.querySelector("input"); r.checked = true; r.dispatchEvent(new Event("change")); });
        return h("div", { class: "combine-side" }, h("div", { class: "combine-side-label" }, label), p, radio);
      };
      const row = h("li", { class: "combine-row", "data-key": c.key, "data-choice": "mine" },
        h("div", { class: "combine-what" }, h("b", {}, c.name), h("span", { class: "hint" }, KIND[c.kind] || c.kind)),
        h("div", { class: "combine-sides" }, side("mine", "This figure", mine), side("theirs", got.theirs.copy ? got.theirs.name : "The other draft", theirs)));
      return row;
    });

    const all = (side) => {
      for (const r of rows) {
        const input = r.querySelector(`input[value=${side}]`);
        input.checked = true;
        input.dispatchEvent(new Event("change"));
      }
    };
    const n = got.conflicts.length;
    const body = h("div", { class: "combine-body" },
      h("p", {}, `Brings the changes made in ${theirsWord} since ${when} into this figure.`),
      h("p", { class: "combine-summary" }, summaryText(got.summary, n)),
      n ? h("div", { class: "combine-conflicts" },
        h("div", { class: "combine-head" },
          h("b", {}, n === 1 ? "Changed in both: 1" : `Changed in both: ${n}`),
          h("span", { class: "hint" }, "For each, keep this figure's or use the other's."),
          n > 1 ? h("span", { class: "combine-all" },
            h("button", { type: "button", class: "btn small", title: "Keep this figure's for every one listed", onclick: () => all("mine") }, "Keep All of This Figure's"),
            h("button", { type: "button", class: "btn small", title: "Use the other's for every one listed", onclick: () => all("theirs") }, "Use All of the Other's")) : null),
        h("ul", { class: "combine-list" }, ...rows)) : null,
      h("p", { class: "hint" }, "Undo Combine (in File ▸ History… and the status bar) puts the figure back as it was."));
    let answer = null;
    const go = h("button", { type: "button", class: "btn primary", title: "Bring the changes in, as chosen, and save the figure" }, "Combine");
    const dlg = panels.dialog("Combine", body, [go]);
    dlg.classList.add("combine-dialog");
    go.addEventListener("click", () => {
      answer = Object.fromEntries([...choice].filter(([, v]) => v === "theirs"));
      dlg.close();
    });
    dlg.addEventListener("close", () => { seen?.disconnect(); resolve(answer); });
  });
}
