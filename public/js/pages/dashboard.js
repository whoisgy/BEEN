// Home for logged-in users: what needs doing, what's coming up, credits.
import { api } from "../api.js";
import { initPage } from "../layout.js";
import { $, bookingRow, bookingTodo, empty, h, params, render, sessionStart, stars } from "../ui.js";

const me = await initPage({ access: "user" });
const main = $("main");

const [asLearner, asTutor] = await Promise.all([
  api.get("/api/bookings?as=learner"),
  me.tutor ? api.get("/api/bookings?as=tutor") : Promise.resolve([]),
]);
const all = [...asLearner.map((b) => [b, "learner"]), ...asTutor.map((b) => [b, "tutor"])];
const todo = all.filter(([b, role]) => bookingTodo(b, role));
const upcoming = all
  .filter(([b]) => b.booking_status === "confirmed" && sessionStart(b) > new Date())
  .sort(([a], [b]) => sessionStart(a) - sessionStart(b));


render(main,
  params.get("welcome") ? h("div", { class: "callout" }, params.get("email") === "failed"
    ? "Welcome to BEEN. Your account is ready, but we couldn't send the verification email. Use \"Send the link again\" above."
    : "Welcome to BEEN. Check your email for the verification link, then find a tutor for whatever you're stuck on.") : null,
  h("div", { class: "page-head" },
    h("div", {}, h("h1", {}, `Hi, ${me.full_name}`),
      h("p", { class: "muted" }, todo.length ? `${todo.length} thing${todo.length > 1 ? "s" : ""} need${todo.length > 1 ? "" : "s"} you.` : "You're all caught up.")),
    h("a", { class: "btn primary", href: "/search.html" }, "Find a tutor")),
  h("div", { class: "cols" },
    h("div", { class: "stack" },
      todo.length ? h("section", {}, h("h2", {}, "Needs you"),
        h("div", { class: "list" }, todo.map(([b, role]) => bookingRow(b, role)))) : null,
      h("section", {}, h("h2", {}, "Coming up"),
        upcoming.length
          ? h("div", { class: "list" }, upcoming.map(([b, role]) => bookingRow(b, role)))
          : h("div", { class: "list" }, empty("No confirmed sessions coming up.",
              h("a", { class: "btn", href: "/search.html" }, "Find a tutor"))))),
    h("aside", { class: "stack" },
      h("section", { class: "panel" },
        h("h2", {}, "Credits"),
        h("p", { style: "margin:0" }, h("strong", { style: "font-size:1.6rem" }, me.wallet.available_balance), " available"),
        h("p", { class: "muted" }, `${me.wallet.reserved_balance} held for confirmed sessions`),
        h("a", { href: "/wallet.html" }, "See credit history")),
      me.tutor
        ? h("section", { class: "panel" },
            h("h2", {}, "Your tutoring"),
            h("p", {}, stars(me.tutor.average_rating, me.tutor.total_reviews)),
            h("p", { class: "muted" }, `${me.tutor.total_completed_sessions} completed sessions, ${me.tutor.credit_rate} credits per hour`),
            h("div", { class: "btn-row" },
              h("a", { class: "btn small", href: "/availability.html" }, "Edit my hours"),
              h("a", { class: "btn quiet small", href: `/tutor.html?id=${me.user_id}` }, "Public profile")))
        : h("section", { class: "panel" },
            h("h2", {}, "Done a module?"),
            h("p", { class: "muted" }, "Tutor it. Set your own rate and hours."),
            h("a", { class: "btn small", href: "/profile.html#tutor" }, "Become a tutor")))));
