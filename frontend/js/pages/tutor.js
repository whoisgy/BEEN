// =====================================================================
// A tutor's public profile + the booking form (Sections 3.3.2 and 3.5).
// =====================================================================
import { api } from "../api.js";
import { initPage } from "../layout.js";
import {
  $, $$, LEVEL_LABELS, TICK, act, avatar, codeChip, empty, fmtLongDay, fmtTime, h, handleForm,
  openDialog, params, plural, render, stars, timeAgo, toast,
} from "../ui.js";

const me = await initPage({ access: "public" });
const main = $("main");
const id = Number(params.get("id"));

let t, slots;
try {
  [t, slots] = await Promise.all([api.get(`/api/tutors/${id}`), api.get(`/api/tutors/${id}/availability`)]);
} catch (err) {
  render(main, h("div", { class: "panel narrow" }, h("h1", {}, "Tutor not found"), h("p", {}, err.message),
    h("a", { class: "btn", href: "/search.html" }, "Back to search")));
  throw err;
}
document.title = `${t.full_name} | BEEN`;

const CATEGORY_LABELS = { clear: "Clear explanations", patient: "Patient", prepared: "Well prepared",
  punctual: "On time", friendly: "Friendly", good_examples: "Good examples" };

// ------------------------------------------------------------------ profile column
const profile = h("div", { class: "stack" },
  h("section", { class: "panel" },
    h("div", { style: "display:flex;gap:18px;align-items:center;flex-wrap:wrap" },
      avatar(t, "lg"),
      h("div", {},
        h("h1", { style: "margin:0" }, t.full_name),
        h("p", { class: "muted", style: "margin:2px 0 6px" },
          [t.programme, t.year_of_study ? `Year ${t.year_of_study}` : null].filter(Boolean).join(", ")),
        h("div", { class: "facts" }, stars(t.average_rating, t.total_reviews),
          h("span", {}, t.total_completed_sessions ? plural(t.total_completed_sessions, "completed session") : "New tutor"),
          h("span", {}, t.verification_status === "verified" ? "Verified by BEEN" : "Self-reported profile")))),
    h("h2", { style: "margin-top:22px" }, "About"),
    h("p", { style: "white-space:pre-wrap" }, t.biography),
    t.experience ? [h("h3", {}, "Experience"), h("p", {}, t.experience)] : null,
    h("h3", {}, "Modules"),
    h("div", { class: "codes" }, t.subjects.map((s) =>
      h("span", { style: "display:inline-flex;gap:6px;align-items:center;margin-right:10px" }, codeChip(s),
        h("span", { class: "muted" }, `${s.subject_name}, ${LEVEL_LABELS[s.skill_level]}`)))),
    t.skills.length ? [h("h3", { style: "margin-top:16px" }, "Skills"), h("div", { class: "tags" }, t.skills.map((s) => h("span", { class: "tag" }, s)))] : null,
    h("h3", { style: "margin-top:16px" }, "Languages"),
    h("div", { class: "tags" }, t.languages.map((l) => h("span", { class: "tag" }, l))),
    t.verification_status !== "verified" ? h("p", { class: "muted", style: "margin-top:16px" },
      "Modules and experience are written by the tutor and haven't been checked by the university.") : null),

  t.badges.length ? h("section", { class: "panel" }, h("h2", {}, "Badges"),
    h("div", { class: "badge-list" }, t.badges.map((b) =>
      h("span", { class: "badge-item", title: `${b.badge_description}. Rule: ${b.qualification_rule}` }, TICK(), b.badge_name)))) : null,

  h("section", { class: "panel" },
    h("h2", {}, `Reviews (${t.reviews.length})`),
    t.reviews.length ? t.reviews.map((r) => h("article", { style: "border-top:1px solid var(--line);padding:14px 0" },
      h("div", { class: "split" },
        h("strong", {}, "★".repeat(r.rating) + "☆".repeat(5 - r.rating), " ", h("span", { class: "muted" }, `${r.learner_name}, ${r.subject_code}`)),
        h("span", { class: "muted" }, timeAgo(r.created_at))),
      r.review_text ? h("p", { style: "margin:6px 0" }, r.review_text) : null,
      r.feedback_categories ? h("div", { class: "tags" }, r.feedback_categories.split(",").filter(Boolean)
        .map((c) => h("span", { class: "tag" }, CATEGORY_LABELS[c] || c))) : null,
      me && me.user_id !== t.user_id ? h("button", { class: "btn quiet small", type: "button",
        onclick: () => reportDialog({ report_type: "review", review_id: r.review_id }, "Report this review") }, "Report") : null))
      : h("p", { class: "muted" }, t.total_completed_sessions
        ? "This tutor has completed sessions but no reviews yet."
        : "No reviews yet. Everyone starts somewhere.")));

// ------------------------------------------------------------------ booking column
function bookingPanel() {
  if (!me) {
    return h("section", { class: "panel" }, h("h2", {}, "Book a session"),
      h("p", {}, `${t.credit_rate} credits per hour.`),
      h("a", { class: "btn primary", href: `/login.html?next=${encodeURIComponent(location.pathname + location.search)}` }, "Log in to book"));
  }
  if (me.user_id === t.user_id) {
    return h("section", { class: "panel" }, h("h2", {}, "This is your profile"),
      h("div", { class: "btn-row" }, h("a", { class: "btn", href: "/profile.html#tutor" }, "Edit profile"),
        h("a", { class: "btn", href: "/availability.html" }, "Edit hours")));
  }

  // Group the open slots by day.
  const byDay = {};
  for (const s of slots) (byDay[s.available_date] ||= []).push(s);
  let chosen = null;
  const cost = h("p", { class: "muted", id: "cost" }, "Pick a time to see the cost.");

  const minutes = (s) => { const [a, b] = [s.start_time, s.end_time].map((x) => x.split(":").map(Number)); return (b[0] * 60 + b[1]) - (a[0] * 60 + a[1]); };
  const pick = (slot, button) => {
    chosen = slot;
    $$(".slot", form).forEach((b) => b.setAttribute("aria-pressed", "false"));
    button.setAttribute("aria-pressed", "true");
    const m = minutes(slot);
    const credits = Math.max(1, Math.ceil(t.credit_rate * m / 60));   // same formula as the server
    cost.textContent = `${m} minutes = ${credits} credits. You have ${me.wallet.available_balance} available.`;
    cost.style.color = credits > me.wallet.available_balance ? "var(--bad)" : "";
  };

  const form = h("form", { novalidate: true },
    h("p", { class: "form-error", role: "alert" }),
    h("h3", {}, "1. Pick a time"),
    slots.length ? h("div", { class: "slot-days" }, Object.entries(byDay).map(([day, list]) =>
      h("div", { class: "slot-day" }, h("h3", {}, fmtLongDay(day)),
        h("div", { class: "slots" }, list.map((s) => {
          const b = h("button", { type: "button", class: "slot", "aria-pressed": "false" },
            `${fmtTime(s.start_time)} to ${fmtTime(s.end_time)}`);
          b.addEventListener("click", () => pick(s, b));
          return b;
        })))))
      : h("p", { class: "muted" }, "No free times right now. Message the tutor to ask."),
    cost,
    h("h3", { style: "margin-top:18px" }, "2. Tell them what you need"),
    h("div", { class: "field" }, h("label", { for: "b-subject" }, "Module"),
      h("select", { id: "b-subject", name: "subject_id" }, t.subjects.map((s) =>
        h("option", { value: s.subject_id }, `${s.subject_code} ${s.subject_name}`)))),
    h("div", { class: "field" }, h("label", { for: "b-request" }, "What are you stuck on?"),
      h("textarea", { id: "b-request", name: "learning_request", maxlength: 1000,
        placeholder: "E.g. I don't get how recursion returns values. I have Lab 4 question 3." }),
      h("p", { class: "hint" }, "Tutors help you understand. They won't do assessed work for you.")),
    h("div", { class: "field" }, h("span", { style: "font-weight:700;display:block;margin-bottom:6px" }, "How do you want to meet?"),
      h("label", { class: "check" }, h("input", { type: "radio", name: "session_method", value: "in_person", checked: true }), "In person"),
      h("label", { class: "check" }, h("input", { type: "radio", name: "session_method", value: "online" }), "Online")),
    h("div", { class: "field" }, h("label", { for: "b-loc" }, "Where, or which video link? (optional)"),
      h("input", { id: "b-loc", name: "session_location", type: "text", maxlength: 200 })),
    h("button", { class: "btn primary", type: "submit", disabled: !slots.length }, "Send request"),
    h("p", { class: "muted", style: "margin-top:10px" }, "Nothing is charged yet. Credits are only held once the tutor accepts and you confirm."));

  handleForm(form, async (data) => {
    if (!chosen) throw new Error("Pick a time first.");
    if ((data.learning_request || "").length < 10) throw new Error("Describe what you need help with (at least 10 characters).");
    const b = await api.post("/api/bookings", { ...data, availability_id: chosen.availability_id, subject_id: Number(data.subject_id) });
    location.href = `/booking.html?id=${b.booking_id}&sent=1`;
  });

  return h("section", { class: "panel" },
    h("div", { class: "split" }, h("h2", { style: "margin:0" }, "Book a session"),
      h("span", {}, h("strong", { style: "font-size:1.3rem" }, t.credit_rate), " credits / hour")),
    h("div", { class: "btn-row", style: "margin:12px 0 18px" },
      h("a", { class: "btn small", href: `/messages.html?with=${t.user_id}` }, "Message first"),
      h("button", { class: "btn quiet small", type: "button",
        onclick: () => reportDialog({ report_type: "user", reported_user: t.user_id }, `Report ${t.full_name}`) }, "Report")),
    me.email_verified ? form : h("p", { class: "callout" }, "Verify your email to book sessions."));
}

function reportDialog(payload, title) {
  const form = h("form", { method: "dialog" },
    h("h2", {}, title),
    h("p", { class: "form-error", role: "alert" }),
    h("div", { class: "field" }, h("label", { for: "r-desc" }, "What's wrong?"),
      h("textarea", { id: "r-desc", name: "description", required: true, maxlength: 1000 })),
    h("div", { class: "btn-row" }, h("button", { class: "btn primary", type: "submit" }, "Send report"),
      h("button", { class: "btn quiet", type: "button", onclick: () => dlg.close() }, "Cancel")));
  const dlg = openDialog(form);
  handleForm(form, async (data) => {
    const res = await api.post("/api/reports", { ...payload, ...data });
    dlg.close();
    toast(res.message);
  });
}

render(main, h("div", { class: "cols" }, profile, h("aside", {}, bookingPanel())));
