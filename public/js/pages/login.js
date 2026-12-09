import { api } from "../api.js";
import { initPage } from "../layout.js";
import { $, handleForm, params } from "../ui.js";

await initPage({ access: "guest" });

handleForm($("#login-form"), async (data) => {
  await api.post("/api/auth/login", data);
  // Only follow ?next= if it's a path on this site (stops "open redirect" tricks).
  const next = params.get("next");
  location.href = next && next.startsWith("/") && !next.startsWith("//") ? next : "/dashboard.html";
});
