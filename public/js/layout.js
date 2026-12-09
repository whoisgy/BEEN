// =====================================================================
// layout.js — the shared header, footer and page access rules.
//
// Every page script starts with:
//     const me = await initPage({ access: "user" });
// which (1) asks the backend who is logged in, (2) draws the header,
// (3) redirects if this page isn't allowed for this visitor, and
// (4) returns the current user (or null).
//
// NOTE: these redirects are for convenience only. Real protection is on
// the server — every API endpoint checks the session itself.
// =====================================================================
import { api } from "./api.js";
import { $, h, TICK, avatar, toast } from "./ui.js";

let currentUser = null;
let site = { dev_mailbox: false };   // facts about this deployment, from /api/me

/**
 * access: "public"  — anyone
 *         "guest"   — logged-out visitors only (login, register)
 *         "user"    — must be logged in
 * verified: true    — must also have a verified email
 * role: "admin"     — must hold this role
 */
export async function initPage({ access = "public", verified = false, role = null } = {}) {
  let me = null;
  try {
    const res = await api.get("/api/me");
    me = res.user;
    site = res.site || site;
  } catch {
    /* server down: render as logged out */
  }
  currentUser = me;

  if (access === "guest" && me) return redirect("/dashboard.html");
  if (access === "user" && !me) return redirect(`/login.html?next=${encodeURIComponent(location.pathname + location.search)}`);

  renderHeader(me);
  renderFooter();

  const main = $("main");
  if (me && verified && !me.email_verified) {
    main.replaceChildren(h("div", { class: "panel narrow" },
      h("h1", {}, "Verify your email first"),
      h("p", {}, `We sent a link to ${me.email}. Open it to start booking sessions, messaging tutors and tutoring. Check your spam folder if you can't see it.`),
      resendButton()));
    return null;
  }
  if (role && !(me && me.roles.includes(role))) {
    main.replaceChildren(h("div", { class: "panel narrow" },
      h("h1", {}, "You don't have access to this page"), h("a", { href: "/dashboard.html", class: "btn" }, "Go to your dashboard")));
    return null;
  }
  if (me) {
    refreshCounts();
    setInterval(refreshCounts, 20000);   // light polling for new messages/notifications
  }
  return me;
}

export const getUser = () => currentUser;
export const getSite = () => site;
export const isTutor = (me) => !!(me && me.tutor);

function redirect(url) {
  location.replace(url);
  return new Promise(() => {});          // never resolves: stops the page script
}

function link(href, label, extra = null) {
  const here = location.pathname === href || (href === "/dashboard.html" && location.pathname === "/");
  return h("a", { href, "aria-current": here ? "page" : null }, label, extra);
}

function resendButton() {
  return h("button", {
    class: "btn small", type: "button",
    onclick: async (e) => {
      e.target.disabled = true;
      try { toast((await api.post("/api/auth/resend-verification")).message); }
      catch (err) { toast(err.message, true); }
      finally { e.target.disabled = false; }
    },
  }, "Send the link again");
}

function renderHeader(me) {
  const header = $("#site-header");
  const wordmark = h("a", { class: "wordmark", href: me ? "/dashboard.html" : "/", "aria-label": "BEEN home" },
    h("span", {}, "BEEN"), TICK());

  const nav = h("nav", { class: "nav", id: "main-nav", "aria-label": "Main" });
  const right = h("div", { class: "nav-right" });

  if (me) {
    nav.append(...[
      link("/dashboard.html", "Home"),
      link("/search.html", "Find a tutor"),
      link("/bookings.html", "Bookings"),
      link("/messages.html", "Messages", h("span", { class: "count", id: "msg-count" })),
      link("/wallet.html", "Credits"),
      me.tutor ? link("/availability.html", "My hours")
        : me.roles.includes("admin") ? null : link("/profile.html#tutor", "Become a tutor"),
      me.roles.includes("admin") ? link("/admin.html", "Admin") : null,
    ].filter(Boolean));
    const panel = h("div", { class: "menu-panel", id: "user-menu" },
      h("div", { class: "who" }, h("strong", {}, me.full_name), h("div", { class: "muted" }, me.email)),
      h("a", { href: "/profile.html" }, "Profile and settings"),
      me.tutor ? h("a", { href: `/tutor.html?id=${me.user_id}` }, "See my public profile") : null,
      h("a", { href: "/notifications.html" }, "Notifications"),
      site.dev_mailbox ? h("a", { href: "/mailbox.html" }, "Test mailbox") : null,
      h("button", {
        type: "button",
        onclick: async () => { await api.post("/api/auth/logout"); location.href = "/"; },
      }, "Log out"));
    const menuButton = h("button", {
      type: "button", "aria-haspopup": "true", "aria-expanded": "false", "aria-controls": "user-menu",
      "aria-label": "Account menu",
      onclick: (e) => {
        const open = panel.classList.toggle("open");
        e.currentTarget.setAttribute("aria-expanded", String(open));
      },
    }, avatar(me, "sm"));
    document.addEventListener("click", (e) => { if (!e.target.closest(".menu")) panel.classList.remove("open"); });
    right.append(
      h("a", { href: "/notifications.html", class: "btn quiet small", "aria-label": "Notifications" },
        "Notifications", h("span", { class: "count", id: "notif-count" })),
      h("div", { class: "menu" }, menuButton, panel));
  } else {
    nav.append(link("/search.html", "Find a tutor"));
    right.append(
      h("a", { href: "/login.html", class: "btn quiet" }, "Log in"),
      h("a", { href: "/register.html", class: "btn primary small" }, "Sign up"));
  }

  const toggle = h("button", {
    class: "btn small nav-toggle", type: "button", "aria-controls": "main-nav", "aria-expanded": "false",
    onclick: (e) => e.currentTarget.setAttribute("aria-expanded", String(nav.classList.toggle("open"))),
  }, "Menu");

  header.className = "site-header";
  header.replaceChildren(h("div", { class: "bar" }, wordmark, toggle, nav, right));

  if (me && !me.email_verified) {
    header.after(h("div", { class: "verify-banner", role: "status" },
      h("div", { class: "bar" },
        h("span", {}, "Verify your email to book sessions and message tutors."),
        resendButton(),
        site.dev_mailbox ? h("a", { href: "/mailbox.html" }, "Open the test mailbox") : null)));
  }
}

function renderFooter() {
  const footer = $("#site-footer");
  if (!footer) return;
  footer.className = "site-footer";
  footer.replaceChildren(h("p", {}, "BEEN: been there, done that. Peer micro-tutoring prototype. ",
    "Credits are simulated and have no cash value."));
}

export async function refreshCounts() {
  try {
    const s = await api.get("/api/me/summary");
    for (const [id, n] of [["msg-count", s.unread_messages], ["notif-count", s.unread_notifications]]) {
      const el = document.getElementById(id);
      if (el) { el.textContent = n || ""; el.dataset.n = n; }
    }
  } catch { /* ignore */ }
}
