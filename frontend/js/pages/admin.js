// =====================================================================
// Administration: overview + performance, users, disputes, reports,
// reviews, modules and the activity log. One tab per area; the tab name
// lives in the URL hash (#users) so a refresh keeps you on the same tab.
// =====================================================================
import { api } from "../api.js";
import { initPage } from "../layout.js";
import { $, act, empty, fmtDay, h, handleForm, openDialog, render, timeAgo, toast } from "../ui.js";

const me = await initPage({ access: "user", role: "admin" });
if (!me) throw new Error("no access");
const main = $("main");

const TABS = { overview: "Overview", disputes: "Disputes", reports: "Reports", users: "Users",
  reviews: "Reviews", modules: "Modules", log: "Activity log" };
let tab = location.hash.slice(1) in TABS ? location.hash.slice(1) : "overview";
const panel = h("div");

const table = (headers, rowsData) => h("div", { class: "panel table-wrap", style: "padding:0" },
  h("table", {}, h("thead", {}, h("tr", {}, headers.map((x) => h("th", {}, x)))), h("tbody", {}, rowsData)));
const stat = (label, value) => h("div", { class: "stat" }, h("span", { class: "num" }, value), h("span", { class: "muted" }, label));

function formDialog(title, fields, submitLabel, onSubmit) {
  const form = h("form", {}, h("h2", {}, title), h("p", { class: "form-error", role: "alert" }), fields,
    h("div", { class: "btn-row" }, h("button", { class: "btn primary", type: "submit" }, submitLabel),
      h("button", { class: "btn quiet", type: "button", onclick: () => dlg.close() }, "Go back")));
  const dlg = openDialog(form);
  handleForm(form, async (data) => { await onSubmit(data); dlg.close(); show(); });
}
const field = (name, label, el) => h("div", { class: "field" }, h("label", { for: `x-${name}` }, label), el);

const views = {
  async overview() {
    const o = await api.get("/api/admin/overview");
    const s = o.stats;
    return [
      h("div", { class: "stat-grid" },
        stat("users", s.users), stat("tutors", s.tutors), stat("open disputes", s.open_disputes),
        stat("open reports", s.open_reports), stat("credits available", s.credits_available),
        stat("credits held", s.credits_reserved)),
      h("p", { class: "muted" }, `Credits allocated in total: ${s.credits_allocated}. Available + held should equal this, `,
        "because credits only move between wallets: ",
        h("strong", {}, s.credits_available + s.credits_reserved === s.credits_allocated ? "balanced." : "MISMATCH, investigate.")),
      h("h2", { style: "margin-top:24px" }, "Bookings by status"),
      h("div", { class: "tags", style: "margin-bottom:24px" }, Object.entries(o.bookings_by_status).map(([k, v]) => h("span", { class: "tag" }, `${k}: ${v}`))),
      h("h2", {}, "Performance, last 7 days"),
      h("p", { class: "muted" }, `${o.total_requests} API requests, ${o.error_rate}% server errors. p95 = 95% of requests were faster than this.`),
      o.performance.length ? table(["Endpoint", "Requests", "Average", "p95", "Errors"], o.performance.map((p) => h("tr", {},
        h("td", {}, h("code", {}, p.endpoint)), h("td", {}, p.requests), h("td", {}, `${p.avg_ms} ms`), h("td", {}, `${p.p95_ms} ms`), h("td", {}, p.server_errors))))
        : empty("No requests logged yet."),
    ];
  },

  async disputes() {
    const list = await api.get("/api/admin/disputes");
    return list.length ? table(["#", "Session", "People", "Category", "Status", ""], list.map((d) => h("tr", {},
      h("td", {}, d.dispute_id), h("td", {}, `${d.subject_code}, ${d.credit_amount} credits`),
      h("td", {}, `${d.learner_name} (learner), ${d.tutor_name} (tutor)`), h("td", {}, d.dispute_category.replace("_", " ")),
      h("td", {}, d.dispute_status.replace("_", " ")), h("td", {}, h("a", { class: "btn small", href: `/dispute.html?id=${d.dispute_id}` }, "Open")))))
      : h("div", { class: "panel" }, empty("No disputes."));
  },

  async reports() {
    const list = await api.get("/api/admin/reports");
    return list.length ? table(["#", "About", "Reason", "From", "Status", ""], list.map((r) => h("tr", {},
      h("td", {}, r.report_id),
      h("td", {}, r.report_type === "review" ? [`Review by ${r.reported_name}`, h("div", { class: "muted" }, `"${r.review_text || ""}" (${r.rating}★, ${r.review_status})`)] : r.reported_name),
      h("td", {}, r.description), h("td", {}, r.submitted_by_name),
      h("td", {}, r.report_status, r.resolution_note ? h("div", { class: "muted" }, r.resolution_note) : null),
      h("td", {}, r.report_status === "open" ? h("button", { class: "btn small", type: "button", onclick: () => formDialog(`Handle report #${r.report_id}`, [
        field("status", "Outcome", h("select", { id: "x-status", name: "status" }, h("option", { value: "resolved" }, "Resolved: action taken"), h("option", { value: "dismissed" }, "Dismissed: no action needed"))),
        r.review_id ? h("label", { class: "check field" }, h("input", { type: "checkbox", name: "hide_review", value: "1" }), "Hide the review") : null,
        field("note", "Note (sent to the reporter)", h("textarea", { id: "x-note", name: "note", maxlength: 500 }))],
      "Save", (data) => api.post(`/api/admin/reports/${r.report_id}`, { ...data, hide_review: data.hide_review === "1" })) }, "Handle") : null))))
      : h("div", { class: "panel" }, empty("No reports."));
  },

  async users() {
    const search = h("input", { type: "search", placeholder: "Search name or email", "aria-label": "Search users" });
    const box = h("div");
    const load = async () => {
      const users = await api.get(`/api/admin/users?q=${encodeURIComponent(search.value)}`);
      render(box, table(["User", "Roles", "Credits", "Status", ""], users.map((u) => h("tr", {},
        h("td", {}, h("strong", {}, u.full_name), h("div", { class: "muted" }, u.email, u.email_verified ? "" : " (unverified)")),
        h("td", {}, (u.roles || "").replaceAll(",", ", "), u.verification_status ? h("div", { class: "muted" }, `tutor: ${u.verification_status.replace("_", " ")}`) : null),
        h("td", {}, `${u.available_balance ?? 0} + ${u.reserved_balance ?? 0} held`),
        h("td", {}, u.account_status),
        h("td", {}, h("div", { class: "btn-row" },
          h("button", { class: "btn small", type: "button", onclick: () => formDialog(`Add credits for ${u.full_name}`, [
            field("amount", "Credits", h("input", { id: "x-amount", name: "amount", type: "number", min: 1, value: 100 })),
            field("note", "Note", h("input", { id: "x-note", name: "note", type: "text", value: "Test allocation" }))],
          "Add credits", (d) => api.post(`/api/admin/users/${u.user_id}/credits`, { ...d, amount: Number(d.amount) })) }, "Add credits"),
          u.verification_status ? h("button", { class: "btn small", type: "button", onclick: async (e) => {
            await act(e.currentTarget, () => api.post(`/api/admin/users/${u.user_id}/tutor-verification`,
              { status: u.verification_status === "verified" ? "self_reported" : "verified" }), "Updated."); load();
          } }, u.verification_status === "verified" ? "Unverify tutor" : "Verify tutor") : null,
          u.user_id !== me.user_id ? h("button", { class: `btn small ${u.account_status === "active" ? "danger" : ""}`, type: "button", onclick: () => formDialog(
            `${u.account_status === "active" ? "Suspend" : "Reactivate"} ${u.full_name}?`,
            field("reason", "Reason (kept in the activity log)", h("textarea", { id: "x-reason", name: "reason", maxlength: 300 })),
            u.account_status === "active" ? "Suspend" : "Reactivate",
            (d) => api.post(`/api/admin/users/${u.user_id}/status`, { ...d, status: u.account_status === "active" ? "suspended" : "active" })) },
          u.account_status === "active" ? "Suspend" : "Reactivate") : null))))));
    };
    let t;
    search.addEventListener("input", () => { clearTimeout(t); t = setTimeout(load, 250); });
    load();
    return [h("div", { style: "max-width:360px;margin-bottom:14px" }, search), box];
  },

  async reviews() {
    const list = await api.get("/api/admin/reviews");
    return table(["Review", "Tutor", "Status", ""], list.map((r) => h("tr", {},
      h("td", {}, `${"★".repeat(r.rating)} `, r.review_text || h("span", { class: "muted" }, "(no text)"), h("div", { class: "muted" }, `by ${r.learner_name}, ${fmtDay(r.created_at)}`)),
      h("td", {}, r.tutor_name), h("td", {}, r.review_status),
      h("td", {}, h("button", { class: "btn small", type: "button", onclick: async (e) => {
        await act(e.currentTarget, () => api.post(`/api/admin/reviews/${r.review_id}/status`, { status: r.review_status === "visible" ? "hidden" : "visible" }), "Updated.");
        show();
      } }, r.review_status === "visible" ? "Hide" : "Show")))));
  },

  async modules() {
    const list = await api.get("/api/admin/subjects");
    const editor = (s = {}) => formDialog(s.subject_id ? `Edit ${s.subject_code}` : "Add a module", [
      h("div", { class: "grid-2" },
        field("code", "Code", h("input", { id: "x-code", name: "subject_code", type: "text", value: s.subject_code || "" })),
        field("status", "Status", h("select", { id: "x-status", name: "subject_status" },
          ["active", "inactive"].map((v) => h("option", { value: v, selected: s.subject_status === v }, v))))),
      field("name", "Name", h("input", { id: "x-name", name: "subject_name", type: "text", value: s.subject_name || "" })),
      field("desc", "Description", h("textarea", { id: "x-desc", name: "description" }, s.description || ""))],
    "Save", (d) => s.subject_id ? api.put(`/api/admin/subjects/${s.subject_id}`, d) : api.post("/api/admin/subjects", d));
    return [h("div", { class: "btn-row", style: "margin-bottom:14px" }, h("button", { class: "btn primary", type: "button", onclick: () => editor() }, "Add a module")),
      table(["Code", "Name", "Tutors", "Status", ""], list.map((s) => h("tr", {},
        h("td", {}, h("span", { class: "code plain" }, s.subject_code)), h("td", {}, s.subject_name),
        h("td", {}, s.tutor_count), h("td", {}, s.subject_status),
        h("td", {}, h("button", { class: "btn small", type: "button", onclick: () => editor(s) }, "Edit")))))];
  },

  async log() {
    const list = await api.get("/api/admin/actions");
    return list.length ? table(["When", "Admin", "Action", "Details"], list.map((a) => h("tr", {},
      h("td", {}, timeAgo(a.created_at)), h("td", {}, a.admin_name),
      h("td", {}, a.action_type.replaceAll("_", " ")), h("td", {}, a.description, a.target_name ? h("div", { class: "muted" }, `User: ${a.target_name}`) : null))))
      : h("div", { class: "panel" }, empty("No admin actions yet."));
  },
};

async function show() {
  history.replaceState(null, "", `#${tab}`);
  render(main,
    h("div", { class: "page-head" }, h("h1", {}, "Administration")),
    h("div", { class: "tabs", role: "tablist" }, Object.entries(TABS).map(([key, label]) =>
      h("button", { type: "button", role: "tab", "aria-selected": String(key === tab), onclick: () => { tab = key; show(); } }, label))),
    panel);
  render(panel, h("p", { class: "loading" }, "Loading…"));
  try { render(panel, await views[tab]()); } catch (err) { render(panel, empty(err.message)); toast(err.message, true); }
}
show();
