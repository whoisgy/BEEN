// =====================================================================
// One booking: details, progress, and the buttons for the next step.
//
// The server sends `actions` — the list of things THIS user may do now
// (see available_actions() in backend/routes/bookings.py). This page just
// draws a button for each one. It never decides the rules itself.
// =====================================================================
import { api } from "../api.js";
import { initPage } from "../layout.js";
import {
  $, METHOD_LABELS, act, avatar, fmtLongDay, fmtTime, h, handleForm, openDialog, params,
  parseDate, render, sessionStart, statusPill, timeAgo, toast,
} from "../ui.js";

const me = await initPage({ access: "user", verified: true });
const main = $("main");
const id = Number(params.get("id"));

const TX_LABELS = { reserve: "Held from learner", transfer: "Paid to tutor", refund: "Returned to learner",
  cancellation_fee: "Cancellation fee", allocation: "Allocated" };

async function load() {
  let b;
  try {
    b = await api.get(`/api/bookings/${id}`);
  } catch (err) {
    render(main, h("div", { class: "panel narrow" }, h("h1", {}, "Booking not available"), h("p", {}, err.message)));
    return;
  }
  const iAmLearner = b.viewer_role === "learner";
  const other = iAmLearner
    ? { id: b.tutor_id, name: b.tutor_name, role: "Tutor" }
    : { id: b.learner_id, name: b.learner_name, role: "Learner" };
  const end = new Date(sessionStart(b).getTime() + b.duration_minutes * 60000);

  render(main,
    params.get("sent") ? h("div", { class: "callout info" },
      `Request sent. ${b.tutor_name} will get a notification and can accept, decline or suggest another time.`) : null,
    h("div", { class: "page-head" },
      h("div", {}, h("p", { class: "muted", style: "margin:0" }, h("a", { href: "/bookings.html" }, "Bookings"), ` / #${b.booking_id}`),
        h("h1", { style: "margin:4px 0 0" }, `${b.subject_code} with ${iAmLearner ? b.tutor_name : b.learner_name}`)),
      statusPill(b.booking_status)),
    h("div", { class: "cols" },
      h("div", { class: "stack" },
        actionsPanel(b),
        h("section", { class: "panel" },
          h("h2", {}, "Details"),
          h("dl", { class: "kv" },
            h("dt", {}, "Module"), h("dd", {}, `${b.subject_code} ${b.subject_name}`),
            h("dt", {}, "When"), h("dd", {}, `${fmtLongDay(b.session_date)}, ${fmtTime(b.start_time)} to ${fmtTime(end.toTimeString().slice(0, 5))}`),
            h("dt", {}, "Length"), h("dd", {}, `${b.duration_minutes} minutes`),
            h("dt", {}, "Meeting"), h("dd", {}, METHOD_LABELS[b.session_method] + (b.session_location ? `: ${b.session_location}` : "")),
            h("dt", {}, "Credits"), h("dd", {}, b.credit_amount),
            h("dt", {}, "Learner"), h("dd", {}, b.learner_name),
            h("dt", {}, "Tutor"), h("dd", {}, b.tutor_name)),
          h("h3", { style: "margin-top:18px" }, "What the learner needs"),
          h("p", { style: "white-space:pre-wrap" }, b.learning_request)),
        b.review ? h("section", { class: "panel" }, h("h2", {}, "Review"),
          h("p", { style: "font-size:1.2rem;margin:0" }, "★".repeat(b.review.rating) + "☆".repeat(5 - b.review.rating)),
          b.review.review_text ? h("p", {}, b.review.review_text) : null) : null,
        b.transactions.length ? h("section", { class: "panel" }, h("h2", {}, "Credit record"),
          h("div", { class: "table-wrap" }, h("table", {},
            h("thead", {}, h("tr", {}, h("th", {}, "What"), h("th", {}, "Credits"), h("th", {}, "When"))),
            h("tbody", {}, b.transactions.map((t) => h("tr", {},
              h("td", {}, TX_LABELS[t.transaction_type], t.note ? h("div", { class: "muted" }, t.note) : null),
              h("td", {}, t.credit_amount), h("td", {}, timeAgo(t.created_at)))))))) : null),
      h("aside", { class: "stack" },
        h("section", { class: "panel" },
          h("div", { style: "display:flex;gap:12px;align-items:center" }, avatar({ full_name: other.name }),
            h("div", {}, h("strong", {}, other.name), h("div", { class: "muted" }, other.role))),
          h("div", { class: "btn-row", style: "margin-top:14px" },
            h("a", { class: "btn small", href: `/messages.html?with=${other.id}&booking=${b.booking_id}` }, "Message"),
            !iAmLearner ? null : h("a", { class: "btn quiet small", href: `/tutor.html?id=${b.tutor_id}` }, "Tutor profile"))),
        h("section", { class: "panel" }, h("h2", {}, "Progress"), timeline(b)),
        h("section", { class: "panel" }, h("h3", {}, "Cancellation rules"),
          h("p", { class: "muted", style: "margin:0" },
            `Cancel more than ${b.policy.freeze_hours} hours before the session for a full refund. ` +
            `Inside ${b.policy.freeze_hours} hours, whoever cancels pays ${b.policy.late_fee_percent}% of the session's credits to the other person.`)))));
}

function timeline(b) {
  const s = b.booking_status;
  if (s === "cancelled" || s === "rejected") {
    return h("div", {}, h("p", {}, s === "cancelled" ? "This booking was cancelled." : "This request was declined."),
      b.status_note ? h("p", { class: "muted" }, b.status_note) : null);
  }
  const started = sessionStart(b) <= new Date();
  const labels = ["Requested", "Tutor accepted", "Confirmed, credits held", "Session time",
    s === "resolved" ? "Settled by an administrator" : s === "disputed" ? "Waiting on the dispute" : "Credits paid to tutor"];
  // How many steps are finished. The step right after them is "now".
  const doneCount = {
    pending: 1, change_proposed: 1, accepted: 2, confirmed: started ? 4 : 3, disputed: 4, completed: 5, resolved: 5,
  }[s];
  return h("div", {},
    h("ol", { class: "timeline" }, labels.map((label, i) =>
      h("li", { class: i < doneCount ? "done" : i === doneCount ? "now" : "" }, label))),
    b.status_note ? h("p", { class: "muted", style: "margin:6px 0 0" }, b.status_note) : null);
}

// ------------------------------------------------------------------ actions
function actionsPanel(b) {
  const a = b.actions;
  const buttons = [];
  const run = (label, fn, cls = "btn") => h("button", { class: cls, type: "button",
    onclick: async (e) => { await act(e.currentTarget, fn); load(); } }, label);

  if (a.includes("accept")) buttons.push(run("Accept request", () => api.post(`/api/bookings/${id}/accept`), "btn primary"));
  if (a.includes("propose")) buttons.push(h("button", { class: "btn", type: "button", onclick: () => proposeDialog(b) }, "Suggest another time"));
  if (a.includes("reject")) buttons.push(h("button", { class: "btn danger", type: "button", onclick: () => reasonDialog("Decline this request?", "Decline", `/api/bookings/${id}/reject`) }, "Decline"));
  if (a.includes("accept_proposal")) buttons.push(run("Accept new time", () => api.post(`/api/bookings/${id}/proposal`, { accept: true }), "btn primary"));
  if (a.includes("decline_proposal")) buttons.push(run("Decline new time", () => api.post(`/api/bookings/${id}/proposal`, { accept: false }), "btn danger"));
  if (a.includes("confirm")) buttons.push(h("button", { class: "btn primary", type: "button", onclick: () => confirmDialog(b) }, `Confirm and hold ${b.credit_amount} credits`));
  if (a.includes("complete")) buttons.push(h("button", { class: "btn primary", type: "button", onclick: () => completeDialog(b) }, "Confirm the session happened"));
  if (a.includes("review")) buttons.push(h("button", { class: "btn primary", type: "button", onclick: () => reviewDialog(b) }, "Rate this session"));
  if (a.includes("dispute")) buttons.push(h("button", { class: "btn danger", type: "button", onclick: () => disputeDialog(b) }, "Report a problem"));
  if (a.includes("cancel")) buttons.push(h("button", { class: "btn danger", type: "button", onclick: () => cancelDialog(b) }, "Cancel booking"));
  if (b.dispute) buttons.push(h("a", { class: "btn", href: `/dispute.html?id=${b.dispute.dispute_id}` }, "Open the dispute"));

  const hint = {
    pending: b.viewer_role === "tutor" ? "This learner is waiting for your answer." : "Waiting for the tutor to answer.",
    change_proposed: b.proposed_slot
      ? `New time suggested: ${fmtLongDay(b.proposed_slot.available_date)}, ${fmtTime(b.proposed_slot.start_time)} to ${fmtTime(b.proposed_slot.end_time)}.`
      : "The tutor suggested a new time.",
    accepted: b.viewer_role === "learner" ? "The tutor accepted. Confirm to hold your credits and lock in the time." : "Waiting for the learner to confirm.",
    confirmed: sessionStart(b) <= new Date()
      ? (b.viewer_role === "learner" ? "Did the session happen? Confirm it to pay the tutor, or report a problem." : "Waiting for the learner to confirm the session happened.")
      : "You're booked. Credits are held until the session is done.",
    disputed: "Credits are frozen while an administrator reviews this.",
  }[b.booking_status];

  if (!buttons.length && !hint) return null;
  return h("section", { class: "panel" },
    hint ? h("p", { class: buttons.length ? "callout" : "muted", style: "margin-top:0" }, hint) : null,
    h("div", { class: "btn-row" }, buttons));
}

function dialogForm(title, fields, submitLabel, onSubmit, intro = null) {
  const form = h("form", {}, h("h2", {}, title), intro, h("p", { class: "form-error", role: "alert" }), fields,
    h("div", { class: "btn-row" }, h("button", { class: "btn primary", type: "submit" }, submitLabel),
      h("button", { class: "btn quiet", type: "button", onclick: () => dlg.close() }, "Go back")));
  const dlg = openDialog(form);
  handleForm(form, async (data) => { await onSubmit(data); dlg.close(); load(); });
  return dlg;
}

function reasonDialog(title, label, url) {
  dialogForm(title, h("div", { class: "field" }, h("label", { for: "d-reason" }, "Reason (optional)"),
    h("textarea", { id: "d-reason", name: "reason", maxlength: 300 })), label,
    async (data) => { await api.post(url, data); toast("Request declined."); });
}

function confirmDialog(b) {
  dialogForm("Confirm this session?",
    h("p", {}, `${b.credit_amount} credits move from your available balance to "held". The tutor gets them after you confirm the session happened.`),
    "Confirm and hold credits",
    async () => { await api.post(`/api/bookings/${id}/confirm`); toast("Confirmed. Credits are held."); });
}

function completeDialog(b) {
  dialogForm("Did the session happen?",
    h("p", {}, `${b.credit_amount} credits will be paid to ${b.tutor_name}. This can't be undone. If something went wrong, go back and report a problem instead.`),
    "Yes, pay the tutor",
    async () => { await api.post(`/api/bookings/${id}/complete`); toast("Session completed. Credits paid."); });
}

function cancelDialog(b) {
  let warning = "Nothing has been charged, so there's no fee.";
  if (b.booking_status === "confirmed") {
    const hoursLeft = (sessionStart(b) - new Date()) / 3600000;
    const fee = Math.ceil(b.credit_amount * b.policy.late_fee_percent / 100);
    warning = hoursLeft >= b.policy.freeze_hours
      ? `It's more than ${b.policy.freeze_hours} hours before the session, so all ${b.credit_amount} credits go back to the learner.`
      : `It's less than ${b.policy.freeze_hours} hours before the session. You'll pay a ${fee}-credit late cancellation fee.`;
  }
  dialogForm("Cancel this booking?", [h("p", { class: "callout" }, warning),
    h("div", { class: "field" }, h("label", { for: "c-reason" }, "Reason (optional)"),
      h("textarea", { id: "c-reason", name: "reason", maxlength: 300 }))],
  "Cancel booking", async (data) => { const r = await api.post(`/api/bookings/${id}/cancel`, data); toast(r.outcome); });
}

async function proposeDialog(b) {
  const slots = (await api.get(`/api/tutors/${me.user_id}/availability`)).filter((s) => s.availability_id !== b.availability_id);
  if (!slots.length) { toast("Add more free times on the My hours page first.", true); return; }
  dialogForm("Suggest another time",
    h("div", { class: "field" }, h("label", { for: "p-slot" }, "Your free times"),
      h("select", { id: "p-slot", name: "availability_id" }, slots.map((s) =>
        h("option", { value: s.availability_id }, `${fmtLongDay(s.available_date)}, ${fmtTime(s.start_time)} to ${fmtTime(s.end_time)}`)))),
    "Send suggestion",
    async (data) => { await api.post(`/api/bookings/${id}/propose`, { availability_id: Number(data.availability_id) }); toast("Suggestion sent."); });
}

function disputeDialog(b) {
  const form = h("form", {}, h("h2", {}, "Report a problem with this session"),
    h("p", {}, "The credits stay frozen until an administrator decides. Both of you can add your side."),
    h("p", { class: "form-error", role: "alert" }),
    h("div", { class: "field" }, h("label", { for: "x-cat" }, "What happened?"),
      h("select", { id: "x-cat", name: "category" },
        [["no_show", "They didn't show up"], ["session_incomplete", "The session was cut short"],
         ["quality", "The session wasn't what was agreed"], ["misconduct", "Inappropriate behaviour"], ["other", "Something else"]]
          .map(([v, l]) => h("option", { value: v }, l)))),
    h("div", { class: "field" }, h("label", { for: "x-desc" }, "Describe it"),
      h("textarea", { id: "x-desc", name: "description", maxlength: 2000, required: true }),
      h("p", { class: "hint" }, "Include times and what was said. At least 20 characters.")),
    h("div", { class: "btn-row" }, h("button", { class: "btn danger", type: "submit" }, "Open dispute"),
      h("button", { class: "btn quiet", type: "button", onclick: () => dlg.close() }, "Go back")));
  const dlg = openDialog(form);
  handleForm(form, async (data) => {
    const r = await api.post(`/api/bookings/${id}/dispute`, data);
    location.href = `/dispute.html?id=${r.dispute_id}`;
  });
}

function reviewDialog(b) {
  let rating = 0;
  const starButtons = [1, 2, 3, 4, 5].map((n) => h("button", { type: "button", "aria-label": `${n} star${n > 1 ? "s" : ""}`,
    onclick: () => { rating = n; starButtons.forEach((s, i) => s.classList.toggle("on", i < n)); } }, "★"));
  const cats = [["clear", "Clear explanations"], ["patient", "Patient"], ["prepared", "Well prepared"],
    ["punctual", "On time"], ["friendly", "Friendly"], ["good_examples", "Good examples"]];
  const form = h("form", {}, h("h2", {}, `Rate your session with ${b.tutor_name}`),
    h("p", { class: "form-error", role: "alert" }),
    h("div", { class: "field" }, h("span", { style: "font-weight:700" }, "Rating"), h("div", { class: "rating-input" }, starButtons)),
    h("div", { class: "field" }, h("span", { style: "font-weight:700;display:block;margin-bottom:6px" }, "What went well? (optional)"),
      h("div", { class: "tags" }, cats.map(([v, l]) => h("label", { class: "check tag" }, h("input", { type: "checkbox", name: "categories", value: v }), l)))),
    h("div", { class: "field" }, h("label", { for: "rv-text" }, "Review (optional)"),
      h("textarea", { id: "rv-text", name: "review_text", maxlength: 1000 })),
    h("div", { class: "btn-row" }, h("button", { class: "btn primary", type: "submit" }, "Post review"),
      h("button", { class: "btn quiet", type: "button", onclick: () => dlg.close() }, "Go back")));
  const dlg = openDialog(form);
  handleForm(form, async (data) => {
    if (!rating) throw new Error("Choose a star rating.");
    const categories = [...form.querySelectorAll("input[name=categories]:checked")].map((c) => c.value);
    await api.post(`/api/bookings/${id}/review`, { rating, review_text: data.review_text, categories });
    dlg.close();
    toast("Review posted.");
    load();
  });
}

load();
