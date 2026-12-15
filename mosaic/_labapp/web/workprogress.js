// Progress for work that may take a while, in the status bar: a slim bar that shows only once the work
// has gone on for a second (under a second nothing shows, so nothing flashes), with the file's name,
// the stage it's at ("Drawing with mosaic…"), "2 of 3" when there are several, and a Cancel; when it
// finishes, a short confirmation ("Added main_figures.mff") that fades. Shared by the apps (labapp/web,
// served to each app's page as labapp/workprogress.js and workprogress.css). prose's first use: adding
// figures (9 Dec 2026, Matthew: "embedding mff files takes a long time … so that people know it is
// happening and that it worked").
//
// The bar is a real progressbar (role, aria-valuenow, aria-valuetext with the stage) and a polite live
// region says when it starts, each new file and the end. Indeterminate (fraction null) only when how far
// it has got isn't known. With reduced motion asked for, nothing slides or fades (workprogress.css).
//
//   const work = workProgress(statusBar, { onCancel: () => stopIt() });
//   work.update({ name: "main_figures.mff", step: "Drawing with mosaic", fraction: 0.4, k: 0, n: 1 });
//   work.pause(); … a dialog … work.resume();
//   work.finish("Added main_figures.mff");   // or work.close() (cancelled, failed: said elsewhere)

import { t } from "./i18n.js";

export const SHOW_AFTER = 1000;   // ms of work before anything shows
export const CONFIRM_FOR = 4000;  // ms the confirmation stays before it fades

// The words beside the bar: {name, detail}; detail is the stage, then "2 of 3" with several files
export function workWords({ name = "", step = "", k = 0, n = 1 } = {}) {
  const parts = [];
  if (step) parts.push(/[…:.]$/.test(step) ? step : `${step}…`);
  if (n > 1) parts.push(t("{k} of {n}", { k: Math.min(k, n - 1) + 1, n }));
  return { name: String(name || ""), detail: parts.join(" · ") };
}

// The bar's percentage (0 to 100, whole), or null when how far isn't known
export function workPercent(fraction) {
  if (fraction == null || !Number.isFinite(Number(fraction))) return null;
  return Math.max(0, Math.min(100, Math.round(Number(fraction) * 100)));
}

// The progress in host (the status bar). opts: delay (ms before it shows), onCancel (no Cancel button
// without it), label (the bar's name for screen readers), timers ({setTimeout, clearTimeout}: tests'),
// doc (the document to make it in)
export function workProgress(host, opts = {}) {
  const delay = opts.delay ?? SHOW_AFTER;
  const timers = opts.timers || globalThis;
  const doc = opts.doc || host.ownerDocument || globalThis.document;
  const el = doc.createElement("div");
  el.className = "labapp-work";
  el.hidden = true;
  const name = doc.createElement("span");
  name.className = "labapp-work-name";
  const detail = doc.createElement("span");
  detail.className = "labapp-work-step";
  const bar = doc.createElement("div");
  bar.className = "labapp-work-bar";
  bar.setAttribute("role", "progressbar");
  bar.setAttribute("aria-label", opts.label || t("Progress"));
  bar.setAttribute("aria-valuemin", "0");
  bar.setAttribute("aria-valuemax", "100");
  const fill = doc.createElement("div");
  fill.className = "labapp-work-fill";
  bar.append(fill);
  el.append(name, detail, bar);
  let cancel = null;
  if (opts.onCancel) {
    cancel = doc.createElement("button");
    cancel.type = "button";
    cancel.className = "labapp-work-cancel";
    cancel.textContent = t("Cancel");
    cancel.addEventListener("click", () => {
      if (cancel.disabled) return;
      cancel.disabled = true;
      cancel.textContent = t("Cancelling…");
      opts.onCancel();
    });
    el.append(cancel);
  }
  // (said to screen readers: when it starts, each new file, the end; not every percent)
  const live = doc.createElement("span");
  live.className = "labapp-work-live";
  live.setAttribute("aria-live", "polite");
  live.setAttribute("role", "status");
  host.append(el, live);

  let state = { name: "", step: "", fraction: null, k: 0, n: 1 };
  let shown = false, paused = false, ended = false, timer = null, said = "";
  const say = (text) => { if (text && text !== said) { said = text; live.textContent = text; } };
  const draw = () => {
    const words = workWords(state);
    name.textContent = words.name;
    detail.textContent = words.detail;
    const pct = workPercent(state.fraction);
    el.classList.toggle("indeterminate", pct == null);
    fill.style.width = pct == null ? "" : `${pct}%`;
    if (pct == null) bar.removeAttribute("aria-valuenow"); else bar.setAttribute("aria-valuenow", String(pct));
    bar.setAttribute("aria-valuetext", [words.detail, pct == null ? "" : `${pct}%`].filter(Boolean).join(" "));
  };
  // (the label and the file: "Adding figures: main_figures.mff, 2 of 3")
  const announce = () => {
    const what = [opts.label, state.name].filter(Boolean).join(": ") || t("Working");
    say(state.n > 1 ? `${what}, ${t("{k} of {n}", { k: Math.min(state.k, state.n - 1) + 1, n: state.n })}` : what);
  };
  const show = () => {
    if (ended || paused || shown) return;
    shown = true;
    draw();
    el.hidden = false;
    announce();
  };
  const arm = () => { timers.clearTimeout(timer); timer = timers.setTimeout(show, delay); };
  arm();

  const handle = {
    el,
    get shown() { return shown && !el.hidden; },
    get everShown() { return shown; },
    update(next = {}) {
      if (ended) return;
      const k0 = state.k, name0 = state.name;
      state = { ...state, ...next };
      if (shown) {
        draw();
        if (state.k !== k0 || state.name !== name0) announce();
      }
    },
    // (hidden while a dialog asks something: the page picker); resume shows it again, or keeps
    // waiting out the second if it hadn't shown yet
    pause() {
      if (ended) return;
      paused = true;
      timers.clearTimeout(timer);
      el.hidden = true;
    },
    resume() {
      if (ended || !paused) return;
      paused = false;
      if (shown) { draw(); el.hidden = false; } else arm();
    },
    // Done: a confirmation that fades, if the bar showed; nothing otherwise. true if it showed
    finish(message) {
      if (ended) return shown;
      ended = true;
      timers.clearTimeout(timer);
      if (!shown || !message) { el.remove(); timers.setTimeout(() => live.remove(), 50); return shown; }
      el.classList.remove("indeterminate");
      el.classList.add("done");
      name.textContent = message;
      detail.textContent = "";
      fill.style.width = "100%";
      bar.setAttribute("aria-valuenow", "100");
      if (cancel) cancel.remove();
      el.hidden = false;
      say(message);
      timers.setTimeout(() => el.classList.add("fading"), CONFIRM_FOR);
      timers.setTimeout(() => { el.remove(); live.remove(); }, CONFIRM_FOR + 600);
      return true;
    },
    // Ended without a confirmation (cancelled; failed, said by the app)
    close() {
      if (ended) return;
      ended = true;
      timers.clearTimeout(timer);
      el.remove();
      timers.setTimeout(() => live.remove(), 50);
    },
  };
  return handle;
}
