// =====================================================================
// ui.js — small helpers shared by every page.
//
// The most important one is h(): it builds DOM elements safely.
// User-written text (names, bios, messages) is always inserted with
// textContent, never innerHTML, so a review containing
// "<script>steal()</script>" shows up as harmless text. That is our
// protection against cross-site scripting (XSS).
// =====================================================================

/**
 * h("a", {href: "/x", class: "btn"}, "Click me", childElement)
 * - attrs starting with "on" become event listeners (onclick: fn)
 * - strings become text nodes (safe)
 * - null/false children are skipped, arrays are flattened
 */
export function h(tag, attrs = {}, ...children) {
  const el = document.createElement(tag);
  for (const [key, value] of Object.entries(attrs || {})) {
    if (value === null || value === undefined || value === false) continue;
    if (key.startsWith("on") && typeof value === "function") {
      el.addEventListener(key.slice(2).toLowerCase(), value);
    } else if (key === "class") {
      el.className = value;
    } else if (key === "dataset") {
      Object.assign(el.dataset, value);
    } else if (value === true) {
      el.setAttribute(key, "");
    } else {
      el.setAttribute(key, value);
    }
  }
  for (const child of children.flat(Infinity)) {
    if (child === null || child === undefined || child === false) continue;
    el.append(child instanceof Node ? child : document.createTextNode(String(child)));
  }
  return el;
}

export const $ = (sel, root = document) => root.querySelector(sel);
export const $$ = (sel, root = document) => [...root.querySelectorAll(sel)];

/** Replace everything inside `container` with the given nodes. */
export function render(container, ...nodes) {
  container.replaceChildren(...nodes.flat(Infinity).filter(Boolean));
}

export const params = new URLSearchParams(location.search);

// --------------------------------------------------------------- formatting
const DAY = new Intl.DateTimeFormat("en-MY", { weekday: "short", day: "numeric", month: "short" });
const LONG = new Intl.DateTimeFormat("en-MY", { weekday: "long", day: "numeric", month: "long", year: "numeric" });

export function parseDate(s) {           // "2026-12-06" or "2026-12-06 14:00[:00]"
  const [d, t = "00:00"] = s.split(" ");
  const [y, m, day] = d.split("-").map(Number);
  const [hh, mm] = t.split(":").map(Number);
  return new Date(y, m - 1, day, hh, mm);
}
export const fmtDay = (s) => DAY.format(parseDate(s));
export const fmtLongDay = (s) => LONG.format(parseDate(s));
export function fmtTime(hhmm) {
  const [h, m] = hhmm.split(":").map(Number);
  const suffix = h >= 12 ? "pm" : "am";
  return `${((h + 11) % 12) + 1}${m ? ":" + String(m).padStart(2, "0") : ""}${suffix}`;
}
export function timeAgo(s) {
  const secs = (Date.now() - parseDate(s).getTime()) / 1000;
  if (secs < 60) return "just now";
  if (secs < 3600) return `${Math.floor(secs / 60)} min ago`;
  if (secs < 86400) return `${Math.floor(secs / 3600)} h ago`;
  if (secs < 7 * 86400) return `${Math.floor(secs / 86400)} d ago`;
  return fmtDay(s);
}
export const plural = (n, word) => `${n} ${word}${n === 1 ? "" : "s"}`;

export const STATUS_LABELS = {
  pending: "Waiting for tutor",
  change_proposed: "New time proposed",
  accepted: "Accepted",
  rejected: "Declined",
  confirmed: "Confirmed",
  completed: "Completed",
  cancelled: "Cancelled",
  disputed: "In dispute",
  resolved: "Resolved",
};
export const statusPill = (s) => h("span", { class: `status s-${s}` }, STATUS_LABELS[s] || s);

export const METHOD_LABELS = { in_person: "In person", online: "Online" };
export const LEVEL_LABELS = { good: "Good", strong: "Strong", expert: "Expert" };

// --------------------------------------------------------------- small components
export function avatar(person, size = "") {
  const name = person.full_name || "?";
  if (person.profile_image) {
    return h("img", { class: `avatar ${size}`, src: person.profile_image, alt: "" });
  }
  const initials = name.split(/\s+/).map((w) => w[0]).slice(0, 2).join("").toUpperCase();
  return h("span", { class: `avatar ${size}`, "aria-hidden": "true" }, initials);
}

export function stars(rating, count) {
  if (!count) return h("span", { class: "muted" }, "No reviews yet");
  return h("span", { class: "stars" }, h("span", { class: "star", "aria-hidden": "true" }, "★"), " ",
    Number(rating).toFixed(1), h("span", { class: "muted" }, ` (${count})`));
}

export const codeChip = (s, plain = false) =>
  h("span", { class: `code${plain ? " plain" : ""}`, title: s.subject_name }, s.subject_code);

export const TICK = () => {
  const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  svg.setAttribute("viewBox", "0 0 16 16");
  svg.setAttribute("aria-hidden", "true");
  svg.innerHTML = '<path d="M2 8.5l4 4 8-9" fill="none" stroke="currentColor" stroke-width="2.6" stroke-linecap="round" stroke-linejoin="round"/>';
  return svg;
};

export function empty(message, action) {
  return h("div", { class: "empty" }, h("p", {}, message), action || null);
}

export function loading() {
  return h("p", { class: "loading" }, "Loading…");
}

// --------------------------------------------------------------- feedback
let toastTimer;
export function toast(message, isError = false) {
  let el = $(".toast");
  if (!el) {
    el = h("div", { class: "toast", role: "status", "aria-live": "polite" });
    document.body.append(el);
  }
  el.textContent = message;
  el.classList.toggle("error", isError);
  el.classList.add("show");
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => el.classList.remove("show"), 3500);
}

/** Read a <form> into a plain object: {fieldName: value}. */
export function formData(form) {
  const data = {};
  for (const [k, v] of new FormData(form).entries()) data[k] = typeof v === "string" ? v.trim() : v;
  return data;
}

/**
 * Wire a form to an async submit handler: disables the button while
 * working (prevents double submissions) and shows errors in .form-error.
 */
export function handleForm(form, onSubmit) {
  let errorBox = $(".form-error", form);
  if (!errorBox) {
    errorBox = h("p", { class: "form-error", role: "alert" });
    form.prepend(errorBox);
  }
  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    const button = $("button[type=submit]", form);
    errorBox.textContent = "";
    if (button) button.disabled = true;
    try {
      await onSubmit(formData(form), form);
    } catch (err) {
      errorBox.textContent = err.message;
    } finally {
      if (button) button.disabled = false;
    }
  });
}

/** Run an action from a button, with the same protections. */
export async function act(button, fn, successMessage) {
  button.disabled = true;
  try {
    const result = await fn();
    if (successMessage) toast(successMessage);
    return result;
  } catch (err) {
    toast(err.message, true);
    throw err;
  } finally {
    button.disabled = false;
  }
}

/** A modal dialog built from content; resolves when closed. */
export function openDialog(...content) {
  const dlg = h("dialog", {}, ...content);
  document.body.append(dlg);
  dlg.addEventListener("close", () => dlg.remove());
  dlg.showModal();
  return dlg;
}

// --------------------------------------------------------------- bookings
export const sessionStart = (b) => parseDate(`${b.session_date} ${b.start_time}`);

/** What (if anything) this booking is waiting for YOU to do. Shown with the highlighter. */
export function bookingTodo(b, myRole) {
  const started = sessionStart(b) <= new Date();
  if (myRole === "tutor" && b.booking_status === "pending") return "Accept or decline";
  if (myRole === "learner") {
    if (b.booking_status === "accepted") return "Confirm to hold credits";
    if (b.booking_status === "change_proposed") return "Reply to new time";
    if (b.booking_status === "confirmed" && started) return "Confirm it happened";
  }
  return null;
}

/** One booking as a list row: date block, subject, other person, status. */
export function bookingRow(b, myRole) {
  const d = parseDate(b.session_date);
  const other = myRole === "tutor" ? b.learner_name : b.tutor_name;
  const todo = bookingTodo(b, myRole);
  return h("a", { class: "row", href: `/booking.html?id=${b.booking_id}` },
    h("div", { class: "when" }, h("span", { class: "d" }, d.getDate()),
      h("span", { class: "m" }, d.toLocaleString("en-MY", { month: "short" }))),
    h("div", { class: "grow" },
      h("div", { class: "title" }, `${b.subject_code} with ${other}`),
      h("div", { class: "muted" }, `${fmtTime(b.start_time)}, ${b.duration_minutes} min, ${METHOD_LABELS[b.session_method]}, ${b.credit_amount} credits`)),
    todo ? h("span", { class: "todo" }, todo) : null,
    statusPill(b.booking_status));
}
