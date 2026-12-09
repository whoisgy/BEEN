// Opened from the link in the verification email: /verify.html?token=...
import { api } from "../api.js";
import { initPage } from "../layout.js";
import { $, h, params, render } from "../ui.js";

await initPage({ access: "public" });
const main = $("main");
try {
  await api.post("/api/auth/verify", { token: params.get("token") });
  render(main, h("div", { class: "panel narrow" }, h("h1", {}, "Email verified"),
    h("p", {}, "You can now book sessions, message tutors and set up a tutor profile."),
    h("a", { class: "btn primary", href: "/dashboard.html" }, "Go to your dashboard")));
} catch (err) {
  render(main, h("div", { class: "panel narrow" }, h("h1", {}, "That link didn't work"),
    h("p", {}, err.message), h("a", { class: "btn", href: "/dashboard.html" }, "Go to your dashboard")));
}
