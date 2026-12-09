// Landing page: the module checklist on the right is live data from /api/subjects.
import { api } from "../api.js";
import { initPage } from "../layout.js";
import { $, h, codeChip, plural, render } from "../ui.js";

await initPage({ access: "public" });

const subjects = await api.get("/api/subjects");
const withTutors = subjects.filter((s) => s.tutor_count > 0).sort((a, b) => b.tutor_count - a.tutor_count);
render($("#module-list"), withTutors.slice(0, 7).map((s) =>
  h("a", { href: `/search.html?subject_id=${s.subject_id}` },
    codeChip(s),
    h("span", {}, s.subject_name),
    h("span", { class: "who" }, `${plural(s.tutor_count, "tutor")} been there`))));
