import { api } from "../api.js";
import { initPage } from "../layout.js";
import { $, h, handleForm, render } from "../ui.js";

await initPage({ access: "public" });

handleForm($("#forgot-form"), async (data) => {
  const res = await api.post("/api/auth/forgot", data);
  render($("#forgot-form"), h("p", { class: "callout info" }, res.message),
    h("p", { class: "muted" }, "Testing locally? The link is in the ", h("a", { href: "/mailbox.html" }, "test mailbox"), "."));
});
