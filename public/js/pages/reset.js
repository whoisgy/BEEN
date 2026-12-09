import { api } from "../api.js";
import { initPage } from "../layout.js";
import { $, h, handleForm, params, render } from "../ui.js";

await initPage({ access: "public" });

handleForm($("#reset-form"), async (data) => {
  await api.post("/api/auth/reset", { token: params.get("token"), password: data.password });
  render($("#reset-form"), h("p", { class: "callout info" }, "Password changed."),
    h("a", { class: "btn primary", href: "/login.html" }, "Log in"));
});
