import { api } from "../api.js";
import { initPage } from "../layout.js";
import { $, handleForm } from "../ui.js";

await initPage({ access: "guest" });

handleForm($("#register-form"), async (data) => {
  // Quick checks in the browser for instant feedback. The server checks again.
  if (data.full_name.length < 2) throw new Error("Enter your full name.");
  if (!/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(data.email)) throw new Error("Enter a valid email address.");
  if (data.password.length < 8 || !/[A-Za-z]/.test(data.password) || !/\d/.test(data.password)) {
    throw new Error("Password must be at least 8 characters, with a letter and a number.");
  }
  const res = await api.post("/api/auth/register", data);
  const emailFlag = res.email_sent ? "" : "&email=failed";
  location.href = data.role === "tutor" ? `/profile.html?welcome=tutor${emailFlag}#tutor` : `/dashboard.html?welcome=1${emailFlag}`;
});
