// =====================================================================
// Find a tutor (Section 3.4).
// The filter form's values are turned into a query string and sent to
// GET /api/tutors. The same query string is put in the address bar, so a
// search can be bookmarked or shared.
// =====================================================================
import { api } from "../api.js";
import { initPage } from "../layout.js";
import { $, avatar, codeChip, empty, fmtDay, fmtTime, h, loading, plural, render, stars } from "../ui.js";

await initPage({ access: "public" });
const main = $("main");

const [subjects, languages] = await Promise.all([api.get("/api/subjects"), api.get("/api/languages")]);
const url = new URLSearchParams(location.search);

const select = (name, label, options, value) => h("div", { class: "field" },
  h("label", { for: `f-${name}` }, label),
  h("select", { id: `f-${name}`, name },
    options.map(([v, text]) => h("option", { value: v, selected: String(v) === String(value ?? "") }, text))));

const form = h("form", { class: "panel filters", role: "search", "aria-label": "Filter tutors" },
  h("div", { class: "field" }, h("label", { for: "f-q" }, "Search"),
    h("input", { id: "f-q", name: "q", type: "search", value: url.get("q") || "", placeholder: "Code, skill or name" })),
  select("subject_id", "Module", [["", "Any module"], ...subjects.map((s) => [s.subject_id, `${s.subject_code} ${s.subject_name}`])], url.get("subject_id")),
  select("language", "Language", [["", "Any language"], ...languages.map((l) => [l, l])], url.get("language")),
  h("div", { class: "field" }, h("label", { for: "f-max_rate" }, "Max credits per hour"),
    h("input", { id: "f-max_rate", name: "max_rate", type: "number", min: 1, value: url.get("max_rate") || "" })),
  select("min_rating", "Rating", [["", "Any rating"], ["3", "3 and up"], ["4", "4 and up"], ["4.5", "4.5 and up"]], url.get("min_rating")),
  select("min_sessions", "Experience", [["", "Any"], ["1", "1+ sessions"], ["5", "5+ sessions"], ["20", "20+ sessions"]], url.get("min_sessions")),
  h("div", { class: "field" }, h("label", { for: "f-available_on" }, "Free on"),
    h("input", { id: "f-available_on", name: "available_on", type: "date", value: url.get("available_on") || "" })),
  h("label", { class: "check field" }, h("input", { type: "checkbox", name: "available_only", value: "1", checked: url.get("available_only") === "1" }),
    "Has free times"),
  h("button", { type: "reset", class: "btn quiet small" }, "Clear filters"));

const sort = select("sort", "Sort by", [["rating", "Highest rated"], ["rate", "Lowest rate"],
  ["availability", "Soonest free"], ["sessions", "Most sessions"]], url.get("sort") || "rating");
sort.style.margin = "0";
sort.style.minWidth = "180px";
const results = h("div", { "aria-live": "polite" });
const count = h("p", { class: "muted" });

render(main,
  h("div", { class: "page-head" }, h("div", {}, h("h1", {}, "Find a tutor"), count), sort),
  h("div", { class: "search-layout" }, form, results));

function tutorCard(t) {
  const sessions = t.total_completed_sessions;
  return h("a", { class: "tutor-card", href: `/tutor.html?id=${t.user_id}` },
    avatar(t),
    h("div", {},
      h("h3", {}, t.full_name),
      h("div", { class: "facts" },
        stars(t.average_rating, t.total_reviews),
        // No reviews is not the same as bad reviews (Section 3.4): show sessions instead.
        h("span", {}, sessions ? plural(sessions, "session") : "New tutor"),
        t.programme ? h("span", {}, `${t.programme}${t.year_of_study ? `, year ${t.year_of_study}` : ""}`) : null),
      h("p", { class: "bio" }, t.biography || ""),
      h("div", { class: "codes" }, t.subjects.map((s) => codeChip(s)),
        t.languages.map((l) => h("span", { class: "tag" }, l)))),
    h("div", { class: "price" },
      h("span", { class: "num" }, t.credit_rate), h("div", { class: "muted" }, "credits / hour"),
      h("div", { class: "muted", style: "margin-top:10px" },
        t.next_slot ? `Free ${fmtDay(t.next_slot)}, ${fmtTime(t.next_slot.split(" ")[1])}` : "No free times")));
}

let timer, requestNo = 0;
async function search() {
  const fd = new FormData(form);
  fd.set("sort", $("#f-sort").value);
  const qs = new URLSearchParams([...fd.entries()].filter(([, v]) => v !== ""));
  history.replaceState(null, "", `?${qs}`);
  const mine = ++requestNo;                 // ignore answers that arrive out of order
  render(results, loading());
  try {
    const tutors = await api.get(`/api/tutors?${qs}`);
    if (mine !== requestNo) return;
    count.textContent = `${plural(tutors.length, "tutor")} found`;
    render(results, tutors.length ? tutors.map(tutorCard)
      : h("div", { class: "panel" }, empty("No tutors match these filters. Try removing one.")));
  } catch (err) {
    render(results, empty(err.message));
  }
}

form.addEventListener("input", () => { clearTimeout(timer); timer = setTimeout(search, 250); });  // debounce typing
form.addEventListener("submit", (e) => { e.preventDefault(); search(); });
form.addEventListener("reset", () => setTimeout(search));
$("#f-sort").addEventListener("change", search);
search();
