// Development helper: shows the simulated emails stored in the `outbox` table.
import { api } from "../api.js";
import { initPage } from "../layout.js";
import { $, empty, h, render, timeAgo } from "../ui.js";

await initPage({ access: "public" });
const main = $("main");
const head = h("div", { class: "page-head" }, h("div", {},
  h("h1", {}, "Test mailbox"),
  h("p", { class: "muted" }, "The prototype doesn't send real email. Verification and password links appear here instead.")));
try {
  const mails = await api.get("/api/auth/dev-outbox");
  // Turn URLs in the email body into clickable links (built safely with h()).
  const linkify = (text) => text.split(/(https?:\/\/\S+)/g).map((part) =>
    /^https?:\/\//.test(part) ? h("a", { href: part }, part) : part);
  render(main, head, mails.length ? mails.map((m) => h("article", { class: "panel" },
    h("div", { class: "split" }, h("h2", {}, m.subject), h("span", { class: "muted" }, timeAgo(m.created_at))),
    h("p", { class: "muted" }, `To: ${m.to_email}`),
    h("p", { style: "white-space:pre-wrap" }, linkify(m.body)))) : empty("No emails yet."));
} catch (err) {
  render(main, head, empty(err.message));
}
