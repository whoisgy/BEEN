// =====================================================================
// Profile and settings: personal details, photo, password, and the tutor
// profile (which is also how a learner becomes a tutor).
// =====================================================================
import { api } from "../api.js";
import { initPage } from "../layout.js";
import { $, TICK, avatar, h, handleForm, params, render, toast } from "../ui.js";

const me = await initPage({ access: "user" });
const main = $("main");
const [subjects, badges] = await Promise.all([api.get("/api/subjects"), api.get("/api/badges")]);
const tutor = me.tutor;

const input = (name, label, attrs = {}, hint = null) => h("div", { class: "field" },
  h("label", { for: `p-${name}` }, label),
  attrs.tag === "textarea"
    ? h("textarea", { id: `p-${name}`, name, ...attrs, tag: null }, attrs.value || "")
    : h("input", { id: `p-${name}`, name, type: "text", ...attrs }),
  hint ? h("p", { class: "hint" }, hint) : null);

// ------------------------------------------------------------------ account
const accountForm = h("form", { novalidate: true },
  h("p", { class: "form-error", role: "alert" }),
  h("div", { class: "grid-2" },
    input("full_name", "Full name", { value: me.full_name, autocomplete: "name" }),
    input("programme", "Programme", { value: me.programme || "", placeholder: "BSc Computer Science" }),
    input("year_of_study", "Year of study", { type: "number", min: 1, max: 8, value: me.year_of_study || "" }),
    input("preferred_language", "Preferred language", { value: me.preferred_language || "" })),
  input("biography", "About you", { tag: "textarea", maxlength: 600, value: me.biography || "" }, "Tutors see this when you send a request."),
  h("button", { class: "btn primary", type: "submit" }, "Save details"));
handleForm(accountForm, async (data) => { await api.put("/api/me", data); toast("Details saved."); });

const photoInput = h("input", { type: "file", accept: "image/png,image/jpeg", id: "p-photo", class: "sr-only" });
photoInput.addEventListener("change", async () => {
  const fd = new FormData();
  fd.append("image", photoInput.files[0]);
  try { await api.upload("/api/me/avatar", fd); location.reload(); } catch (err) { toast(err.message, true); }
});

const pwForm = h("form", { novalidate: true },
  h("p", { class: "form-error", role: "alert" }),
  h("div", { class: "grid-2" },
    input("current_password", "Current password", { type: "password", autocomplete: "current-password" }),
    input("new_password", "New password", { type: "password", autocomplete: "new-password" })),
  h("button", { class: "btn", type: "submit" }, "Change password"));
handleForm(pwForm, async (data, form) => { await api.post("/api/auth/change-password", data); form.reset(); toast("Password changed."); });

// ------------------------------------------------------------------ tutor
function tutorSection() {
  if (!me.email_verified) {
    return h("p", { class: "callout" }, "Verify your email before setting up a tutor profile.");
  }
  const mine = Object.fromEntries((tutor?.subjects || []).map((s) => [s.subject_id, s.skill_level]));
  const subjectRows = subjects.map((s) => {
    const box = h("input", { type: "checkbox", name: "subject", value: s.subject_id, checked: s.subject_id in mine });
    const level = h("select", { "aria-label": `Your level in ${s.subject_code}`, "data-level": s.subject_id },
      [["good", "Good"], ["strong", "Strong"], ["expert", "Expert"]].map(([v, l]) =>
        h("option", { value: v, selected: mine[s.subject_id] === v }, l)));
    return h("div", { class: "split", style: "padding:8px 0;border-bottom:1px dashed var(--line)" },
      h("label", { class: "check", style: "margin:0" }, box, h("span", { class: "code plain" }, s.subject_code), s.subject_name), level);
  });

  const form = h("form", { novalidate: true },
    h("p", { class: "form-error", role: "alert" }),
    input("t-bio", "Introduce yourself", { tag: "textarea", name: "biography", maxlength: 1000, value: tutor?.biography || "" },
      "How you got through these modules and how you like to explain things. At least 20 characters."),
    input("t-exp", "Tutoring or related experience (optional)", { name: "experience", value: tutor?.experience || "" }),
    h("div", { class: "grid-2" },
      input("t-rate", "Credits per hour", { name: "credit_rate", type: "number", min: 1, max: 500, value: tutor?.credit_rate || 15 },
        "A 30-minute session costs half this."),
      input("t-langs", "Languages you tutor in", { name: "languages", value: (tutor?.languages || [me.preferred_language || "English"]).join(", ") },
        "Separate with commas.")),
    input("t-skills", "Skills and topics", { name: "skills", value: (tutor?.skills || []).join(", "), placeholder: "Recursion, SQL joins, Figma" },
      "Learners can search for these. Separate with commas."),
    h("fieldset", { class: "field", style: "border:0;padding:0" }, h("legend", { style: "font-weight:700;margin-bottom:6px" }, "Modules you've done and can tutor"),
      subjectRows),
    h("label", { class: "check field" }, h("input", { type: "checkbox", name: "is_listed", checked: tutor ? !!tutor.is_listed : true }),
      "Show me in search results"),
    h("p", { class: "muted" }, "Your profile says these details are self-reported unless an administrator verifies them."),
    h("button", { class: "btn primary", type: "submit" }, tutor ? "Save tutor profile" : "Start tutoring"));

  handleForm(form, async (data) => {
    const chosen = [...form.querySelectorAll("input[name=subject]:checked")].map((c) => ({
      subject_id: Number(c.value), skill_level: form.querySelector(`[data-level="${c.value}"]`).value }));
    const list = (s) => (s || "").split(",").map((x) => x.trim()).filter(Boolean);
    await api.put("/api/me/tutor", {
      biography: data.biography, experience: data.experience, credit_rate: Number(data.credit_rate),
      languages: list(data.languages), skills: list(data.skills), subjects: chosen,
      is_listed: form.querySelector("input[name=is_listed]").checked,
    });
    if (!tutor) { location.href = "/availability.html?new=1"; return; }
    toast("Tutor profile saved.");
  });
  return form;
}

const earned = new Set((tutor?.badges || []).map((b) => b.badge_code));

render(main,
  h("div", { class: "page-head" }, h("h1", {}, "Profile and settings")),
  h("div", { class: "cols" },
    h("div", { class: "stack" },
      h("section", { class: "panel" }, h("h2", {}, "Your details"), accountForm),
      h("section", { class: "panel", id: "tutor" },
        h("h2", {}, tutor ? "Tutor profile" : "Become a tutor"),
        params.get("welcome") === "tutor" ? h("p", { class: "callout" }, params.get("email") === "failed"
          ? "Your account is ready, but we couldn't send the verification email. Use \"Send the link again\" at the top, then fill this in."
          : "Verify your email, then fill this in to start tutoring.") : null,
        !tutor ? h("p", { class: "muted" }, "Done a module? Help someone who's stuck on it, and earn credits you can spend on your own sessions.") : null,
        tutorSection()),
      h("section", { class: "panel" }, h("h2", {}, "Password"), pwForm)),
    h("aside", { class: "stack" },
      h("section", { class: "panel", style: "text-align:center" }, avatar(me, "lg"),
        h("p", { style: "margin:10px auto 6px" }, h("strong", {}, me.full_name)),
        h("p", { class: "muted" }, me.email, h("br"), me.email_verified ? "Email verified" : "Email not verified"),
        h("label", { for: "p-photo", class: "btn small", style: "cursor:pointer" }, "Change photo"), photoInput,
        h("p", { class: "muted", style: "margin:8px auto 0" }, "PNG or JPEG, under 400 KB")),
      h("section", { class: "panel" }, h("h2", {}, "Tutor badges"),
        h("p", { class: "muted" }, "Earned automatically by these rules."),
        h("ul", { style: "list-style:none;padding:0;margin:0" }, badges.map((b) =>
          h("li", { style: `padding:8px 0;border-top:1px solid var(--line);${earned.has(b.badge_code) ? "" : "opacity:.55"}` },
            h("span", { class: "badge-item" }, earned.has(b.badge_code) ? TICK() : null, b.badge_name),
            h("div", { class: "muted", style: "margin-top:4px" }, b.qualification_rule))))))));

if (location.hash === "#tutor") $("#tutor").scrollIntoView();
