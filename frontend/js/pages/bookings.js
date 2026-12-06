// My bookings: as a learner and (if I tutor) as a tutor, split into active and past.
import { api } from "../api.js";
import { initPage } from "../layout.js";
import { $, bookingRow, empty, h, render } from "../ui.js";

const me = await initPage({ access: "user" });
const main = $("main");
const ACTIVE = ["pending", "change_proposed", "accepted", "confirmed", "disputed"];

let role = location.hash === "#tutor" && me.tutor ? "tutor" : "learner";
const body = h("div");

function tabs() {
  const tab = (value, label) => h("button", {
    role: "tab", type: "button", "aria-selected": String(role === value),
    onclick: () => { role = value; history.replaceState(null, "", `#${value}`); load(); },
  }, label);
  return h("div", { class: "tabs", role: "tablist" }, tab("learner", "Sessions I booked"), me.tutor ? tab("tutor", "Sessions I teach") : null);
}

async function load() {
  render(main, h("div", { class: "page-head" }, h("h1", {}, "Bookings")), tabs(), body);
  const list = await api.get(`/api/bookings?as=${role}`);
  const active = list.filter((b) => ACTIVE.includes(b.booking_status));
  const past = list.filter((b) => !ACTIVE.includes(b.booking_status));
  render(body,
    h("h2", {}, "Active"),
    active.length ? h("div", { class: "list" }, active.map((b) => bookingRow(b, role)))
      : h("div", { class: "list" }, empty(role === "learner" ? "No active bookings." : "No requests right now.",
          role === "learner" ? h("a", { class: "btn", href: "/search.html" }, "Find a tutor") : null)),
    h("h2", { style: "margin-top:28px" }, "Past"),
    past.length ? h("div", { class: "list" }, past.map((b) => bookingRow(b, role)))
      : h("div", { class: "list" }, empty("Nothing here yet.")));
}
load();
