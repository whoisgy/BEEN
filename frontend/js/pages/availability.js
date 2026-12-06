// Tutor availability (Section 3.5): add free times, see which are booked, remove open ones.
import { api } from "../api.js";
import { initPage } from "../layout.js";
import { $, act, empty, fmtLongDay, fmtTime, h, handleForm, params, render, toast } from "../ui.js";

const me = await initPage({ access: "user", verified: true });
if (!me) throw new Error("not verified");
const main = $("main");

if (!me.tutor) {
  render(main, h("div", { class: "panel narrow" }, h("h1", {}, "Set up your tutor profile first"),
    h("a", { class: "btn primary", href: "/profile.html#tutor" }, "Become a tutor")));
  throw new Error("not a tutor");
}

const tomorrow = new Date(Date.now() + 86400000).toISOString().slice(0, 10);
const form = h("form", { class: "panel", novalidate: true },
  h("h2", {}, "Add a free time"),
  h("p", { class: "form-error", role: "alert" }),
  h("div", { class: "field" }, h("label", { for: "a-date" }, "Date"), h("input", { id: "a-date", name: "date", type: "date", value: tomorrow, min: new Date().toISOString().slice(0, 10) })),
  h("div", { class: "grid-2" },
    h("div", { class: "field" }, h("label", { for: "a-start" }, "From"), h("input", { id: "a-start", name: "start_time", type: "time", value: "14:00", step: 900 })),
    h("div", { class: "field" }, h("label", { for: "a-end" }, "To"), h("input", { id: "a-end", name: "end_time", type: "time", value: "15:00", step: 900 }))),
  h("div", { class: "field" }, h("label", { for: "a-repeat" }, "Repeat"),
    h("select", { id: "a-repeat", name: "repeat_weeks" },
      [[1, "Just this date"], [2, "Same time for 2 weeks"], [4, "Same time for 4 weeks"], [8, "Same time for 8 weeks"]]
        .map(([v, l]) => h("option", { value: v }, l)))),
  h("p", { class: "hint" }, "Each free time is one session, 15 minutes to 3 hours. Short slots suit quick questions."),
  h("button", { class: "btn primary", type: "submit" }, "Add free time"));

handleForm(form, async (data) => {
  const r = await api.post("/api/me/availability", { ...data, repeat_weeks: Number(data.repeat_weeks) });
  toast(`Added ${r.created.length} free time${r.created.length > 1 ? "s" : ""}.`);
  loadSlots();
});

const listBox = h("div");
render(main,
  params.get("new") ? h("div", { class: "callout" }, "You're a tutor now. Add some free times so learners can book you.") : null,
  h("div", { class: "page-head" }, h("div", {}, h("h1", {}, "My hours"),
    h("p", { class: "muted" }, `${me.tutor.credit_rate} credits per hour. Learners see your open times on your profile.`)),
    h("a", { class: "btn", href: `/tutor.html?id=${me.user_id}` }, "See my public profile")),
  h("div", { class: "cols" }, listBox, h("aside", {}, form)));

async function loadSlots() {
  const slots = await api.get("/api/me/availability");
  const byDay = {};
  for (const s of slots) (byDay[s.available_date] ||= []).push(s);
  render(listBox, slots.length ? Object.entries(byDay).map(([day, list]) => h("section", { style: "margin-bottom:18px" },
    h("h2", { style: "font-size:1.05rem" }, fmtLongDay(day)),
    h("div", { class: "list" }, list.map((s) => h("div", { class: "row" },
      h("div", { class: "grow" }, h("div", { class: "title" }, `${fmtTime(s.start_time)} to ${fmtTime(s.end_time)}`),
        h("div", { class: "muted" }, s.availability_status === "open" ? "Open" : `Booked by ${s.learner_name || "a learner"}`)),
      s.booking_id ? h("a", { class: "btn small", href: `/booking.html?id=${s.booking_id}` }, "View booking")
        : h("button", { class: "btn small danger", type: "button",
            onclick: async (e) => { await act(e.currentTarget, () => api.del(`/api/me/availability/${s.availability_id}`), "Free time removed."); loadSlots(); } },
          "Remove"))))))
    : h("div", { class: "list" }, empty("No upcoming free times. Add one to get booked.")));
}
loadSlots();
