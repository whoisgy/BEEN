import { api } from "../api.js";
import { getSite, initPage } from "../layout.js";
import { $, h, handleForm, render } from "../ui.js";

await initPage({ access: "public" });

handleForm($("#forgot-form"), async (data) => {
  const res = await api.post("/api/auth/forgot", data);
  render($("#forgot-form"), h("p", { class: "callout info" }, res.message),
    getSite().dev_mailbox
      ? h("p", { class: "muted" }, "Testing locally? The link is in the ", h("a", { href: "/mailbox.html" }, "test mailbox"), ".")
      : h("p", { class: "muted" }, "Check your spam folder if it doesn't arrive in a few minutes."));
});
