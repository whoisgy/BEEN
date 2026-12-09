// =====================================================================
// A dispute (Section 3.6.4, Figure 3.1). Both sides add evidence.
// Administrators also see the booking's records and the decision form.
// =====================================================================
import { api } from "../api.js";
import { initPage } from "../layout.js";
import { $, act, fmtLongDay, fmtTime, h, handleForm, openDialog, params, render, timeAgo, toast } from "../ui.js";

const me = await initPage({ access: "user", verified: true });
if (!me) throw new Error("not verified");
const main = $("main");
const id = Number(params.get("id"));

const CATEGORY = { no_show: "Didn't show up", session_incomplete: "Session cut short", quality: "Not what was agreed",
  misconduct: "Inappropriate behaviour", other: "Something else" };
const STATUS = { open: "Waiting for an administrator", under_review: "Being reviewed",
  info_requested: "More information requested", resolved: "Resolved" };

async function load() {
  let d;
  try { d = await api.get(`/api/disputes/${id}`); }
  catch (err) { render(main, h("div", { class: "panel narrow" }, h("h1", {}, "Dispute not available"), h("p", {}, err.message))); return; }
  const b = d.booking;
  const participant = me.user_id === b.learner_id || me.user_id === b.tutor_id;

  const evidenceForm = participant && d.dispute_status !== "resolved" ? h("form", { novalidate: true, style: "margin-top:14px" },
    h("p", { class: "form-error", role: "alert" }),
    h("div", { class: "field" }, h("label", { for: "ev" }, "Add your side"),
      h("textarea", { id: "ev", name: "content", maxlength: 2000, placeholder: "What happened, with times if you can." })),
    h("button", { class: "btn primary", type: "submit" }, "Add to dispute")) : null;
  if (evidenceForm) handleForm(evidenceForm, async (data) => { await api.post(`/api/disputes/${id}/evidence`, data); toast("Added."); load(); });

  render(main,
    h("div", { class: "page-head" }, h("div", {},
      h("p", { class: "muted", style: "margin:0" }, h("a", { href: `/booking.html?id=${b.booking_id}` }, `Booking #${b.booking_id}`), ` / Dispute #${d.dispute_id}`),
      h("h1", { style: "margin:4px 0 0" }, `${b.subject_code} session dispute`)),
      h("span", { class: `status ${d.dispute_status === "resolved" ? "s-resolved" : "s-disputed"}` }, STATUS[d.dispute_status])),
    h("div", { class: "cols" },
      h("div", { class: "stack" },
        d.dispute_status === "resolved" ? h("section", { class: "panel" }, h("h2", {}, "Decision"),
          h("p", {}, d.administrator_decision),
          h("p", { class: "muted" }, `Tutor received ${d.tutor_share}% of the ${b.credit_amount} credits. Resolved ${timeAgo(d.resolved_at)}.`)) : null,
        h("section", { class: "panel" },
          h("h2", {}, `${CATEGORY[d.dispute_category]}`),
          h("p", { class: "muted" }, `Opened by ${d.submitted_by_name}, ${timeAgo(d.created_at)}`),
          h("p", { style: "white-space:pre-wrap" }, d.description),
          h("h3", { style: "margin-top:20px" }, "Evidence"),
          d.evidence.length ? d.evidence.map((e) => h("div", { style: "border-top:1px solid var(--line);padding:10px 0" },
            h("strong", {}, e.full_name), h("span", { class: "muted" }, `  ${timeAgo(e.created_at)}`),
            h("p", { style: "margin:4px 0 0;white-space:pre-wrap" }, e.content))) : h("p", { class: "muted" }, "Nothing added yet."),
          evidenceForm),
        d.viewer_is_admin ? adminPanel(d) : null),
      h("aside", { class: "stack" },
        h("section", { class: "panel" }, h("h2", {}, "Session"),
          h("dl", { class: "kv" },
            h("dt", {}, "Module"), h("dd", {}, b.subject_code),
            h("dt", {}, "When"), h("dd", {}, `${fmtLongDay(b.session_date)}, ${fmtTime(b.start_time)}`),
            h("dt", {}, "Learner"), h("dd", {}, b.learner_name),
            h("dt", {}, "Tutor"), h("dd", {}, b.tutor_name),
            h("dt", {}, "Credits"), h("dd", {}, `${b.credit_amount} ${d.dispute_status === "resolved" ? "" : "(frozen)"}`))),
        h("section", { class: "panel" }, h("h3", {}, "What happens next"),
          h("p", { class: "muted", style: "margin:0" }, "An administrator reads both sides and the booking's records, then decides how the credits are split. Both of you are notified.")))));
}

function adminPanel(d) {
  const b = d.booking;
  if (d.dispute_status === "resolved") return null;
  const share = h("input", { type: "number", name: "tutor_share", min: 1, max: 99, value: 50, id: "share",
    "aria-label": "Tutor's share in percent", style: "width:90px;padding:6px 8px" });
  const form = h("form", { novalidate: true },
    h("p", { class: "form-error", role: "alert" }),
    h("fieldset", { class: "field", style: "border:0;padding:0" }, h("legend", { style: "font-weight:700;margin-bottom:6px" }, "Outcome"),
      h("label", { class: "check" }, h("input", { type: "radio", name: "outcome", value: "learner", checked: true }), `Return all ${b.credit_amount} credits to the learner`),
      h("label", { class: "check" }, h("input", { type: "radio", name: "outcome", value: "tutor" }), `Pay all ${b.credit_amount} credits to the tutor`),
      h("label", { class: "check" }, h("input", { type: "radio", name: "outcome", value: "split" }), "Split: tutor gets ", share, "%")),
    h("div", { class: "field" }, h("label", { for: "decision" }, "Explain the decision to both parties"),
      h("textarea", { id: "decision", name: "decision", maxlength: 1000 })),
    h("button", { class: "btn primary", type: "submit" }, "Resolve dispute"));
  handleForm(form, async (data) => {
    const r = await api.post(`/api/admin/disputes/${d.dispute_id}/resolve`, { ...data, tutor_share: Number(data.tutor_share) });
    toast(`Resolved: ${r.summary}.`);
    function askForInfo(d) {
  const form = h("form", {}, h("h2", {}, "Ask both parties for more information"),
    h("p", { class: "form-error", role: "alert" }),
    h("div", { class: "field" }, h("label", { for: "info-note" }, "What do you need from them?"),
      h("textarea", { id: "info-note", name: "note", maxlength: 500 })),
    h("div", { class: "btn-row" }, h("button", { class: "btn primary", type: "submit" }, "Send request"),
      h("button", { class: "btn quiet", type: "button", onclick: () => dlg.close() }, "Go back")));
  const dlg = openDialog(form);
  handleForm(form, async (data) => {
    await api.post(`/api/admin/disputes/${d.dispute_id}/status`, { status: "info_requested", note: data.note });
    dlg.close();
    toast("Request sent.");
    load();
  });
}

load();
  });

  const records = d.records;
  return h("section", { class: "panel" },
    h("h2", {}, "Administrator"),
    h("div", { class: "btn-row", style: "margin-bottom:16px" },
      d.dispute_status === "open" ? h("button", { class: "btn", type: "button",
        onclick: async (e) => { await act(e.currentTarget, () => api.post(`/api/admin/disputes/${d.dispute_id}/status`, { status: "under_review" }), "Marked as under review."); load(); } },
      "Start review") : null,
      h("button", { class: "btn", type: "button", onclick: () => askForInfo(d) }, "Ask for more information")),
    h("h3", {}, "Booking messages"),
    records.messages.length ? records.messages.map((m) => h("p", { style: "margin:0 0 6px" },
      h("strong", {}, m.full_name), h("span", { class: "muted" }, ` ${m.sent_at}: `), m.message_content))
      : h("p", { class: "muted" }, "No messages linked to this booking."),
    h("h3", { style: "margin-top:16px" }, "Credit record"),
    records.transactions.map((t) => h("p", { class: "muted", style: "margin:0 0 4px" }, `${t.created_at}  ${t.transaction_type}  ${t.credit_amount}  ${t.note || ""}`)),
    h("p", { class: "muted" }, `Learner's request: "${b.learning_request}"`),
    h("h3", { style: "margin-top:16px" }, "Decision"), form);
}

function askForInfo(d) {
  const form = h("form", {}, h("h2", {}, "Ask both parties for more information"),
    h("p", { class: "form-error", role: "alert" }),
    h("div", { class: "field" }, h("label", { for: "info-note" }, "What do you need from them?"),
      h("textarea", { id: "info-note", name: "note", maxlength: 500 })),
    h("div", { class: "btn-row" }, h("button", { class: "btn primary", type: "submit" }, "Send request"),
      h("button", { class: "btn quiet", type: "button", onclick: () => dlg.close() }, "Go back")));
  const dlg = openDialog(form);
  handleForm(form, async (data) => {
    await api.post(`/api/admin/disputes/${d.dispute_id}/status`, { status: "info_requested", note: data.note });
    dlg.close();
    toast("Request sent.");
    load();
  });
}

load();
