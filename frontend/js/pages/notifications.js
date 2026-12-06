// Notifications (Section 3.7.2). Clicking one marks it read and follows its link.
import { api } from "../api.js";
import { initPage, refreshCounts } from "../layout.js";
import { $, act, empty, h, render, timeAgo } from "../ui.js";

await initPage({ access: "user" });
const main = $("main");

async function load() {
  const items = await api.get("/api/notifications");
  const unread = items.filter((n) => !n.read_status).length;
  render(main,
    h("div", { class: "page-head" }, h("div", {}, h("h1", {}, "Notifications"),
      h("p", { class: "muted" }, unread ? `${unread} unread` : "All read")),
      unread ? h("button", { class: "btn small", type: "button",
        onclick: async (e) => { await act(e.currentTarget, () => api.post("/api/notifications/read-all")); refreshCounts(); load(); } },
      "Mark all as read") : null),
    items.length ? h("div", { class: "list" }, items.map((n) => h("a", {
      class: `row${n.read_status ? "" : " unread"}`, href: n.link || "#",
      onclick: async (e) => {
        if (!n.read_status) { e.preventDefault(); await api.post(`/api/notifications/${n.notification_id}/read`); location.href = n.link || location.href; }
      },
    }, h("div", { class: "grow" }, h("div", {}, n.notification_text), h("div", { class: "muted" }, timeAgo(n.created_at))))))
      : h("div", { class: "list" }, empty("Nothing yet. Booking updates will show up here.")));
}
load();
