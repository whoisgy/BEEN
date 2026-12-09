// =====================================================================
// Messages (Section 3.7.1). Left: conversations. Right: the open thread.
// New messages arrive by polling every 5 seconds — simple and reliable.
// (A later version could use WebSockets for instant delivery.)
// =====================================================================
import { api } from "../api.js";
import { initPage, refreshCounts } from "../layout.js";
import { $, avatar, empty, h, handleForm, params, render, timeAgo } from "../ui.js";

const me = await initPage({ access: "user", verified: true });
if (!me) throw new Error("not verified");
const main = $("main");

let current = params.get("with") ? Number(params.get("with")) : null;
let preferredBooking = params.get("booking");
const list = h("nav", { class: "chat-list", "aria-label": "Conversations" });
const pane = h("section", { class: "chat-main" });

render(main, h("div", { class: "page-head" }, h("h1", {}, "Messages")), h("div", { class: "chat" }, list, pane));

async function loadList() {
  const convos = await api.get("/api/messages");
  if (!current && convos.length && window.innerWidth > 760) current = convos[0].other_id;
  render(list, convos.length ? convos.map((c) => h("a", {
    href: `?with=${c.other_id}`, "aria-current": String(c.other_id === current),
    onclick: (e) => { e.preventDefault(); open(c.other_id); },
  }, avatar(c, "sm"), h("div", { style: "min-width:0;flex:1" },
    h("div", { class: "split" }, h("strong", {}, c.full_name), c.unread ? h("span", { class: "count" }, c.unread) : null),
    h("div", { class: "preview" }, (c.last_from_me ? "You: " : "") + c.last_message))))
    : empty("No conversations yet. Open a tutor's profile and choose Message first."));
}

let lastCount = -1;
async function loadThread(scroll = false) {
  if (!current) { render(pane, empty("Choose a conversation.")); return; }
  const t = await api.get(`/api/messages/${current}`);
  if (!scroll && t.messages.length === lastCount) return;       // nothing new: don't redraw
  lastCount = t.messages.length;

  const body = h("div", { class: "chat-body", "aria-live": "polite" },
    t.messages.length ? t.messages.map((m) => h("div", { class: `bubble${m.sender_id === me.user_id ? " mine" : ""}` },
      m.message_content,
      h("span", { class: "meta" }, timeAgo(m.sent_at), m.subject_code ? `, about ${m.subject_code} booking` : "")))
      : h("p", { class: "muted", style: "margin:auto" }, `Say hello to ${t.other.full_name}. Ask if they can help before booking.`));

  // Linking a message to a booking keeps a record if there's ever a dispute.
  const active = t.bookings.find((b) => String(b.booking_id) === preferredBooking)
    || t.bookings.find((b) => ["pending", "accepted", "confirmed", "change_proposed", "disputed"].includes(b.booking_status));
  const form = h("form", { class: "chat-form" },
    h("p", { class: "form-error", role: "alert", style: "width:100%;margin:0" }),
    h("label", { for: "msg", class: "sr-only" }, "Message"),
    h("textarea", { id: "msg", name: "content", maxlength: 2000, placeholder: "Write a message", required: true }),
    t.bookings.length ? h("select", { name: "booking_id", "aria-label": "Link to booking" },
      h("option", { value: "" }, "Not about a booking"),
      t.bookings.map((b) => h("option", { value: b.booking_id, selected: active && b.booking_id === active.booking_id },
        `${b.subject_code}, ${b.session_date}`))) : null,
    h("button", { class: "btn primary", type: "submit" }, "Send"));

  form.querySelector("textarea").addEventListener("keydown", (e) => {
    if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); form.requestSubmit(); }   // Enter sends, Shift+Enter = new line
  });
  handleForm(form, async (data) => {
    if (!data.content) return;
    await api.post("/api/messages", { receiver_id: current, content: data.content, booking_id: data.booking_id ? Number(data.booking_id) : null });
    await loadThread(true);
    loadList();
  });

  render(pane,
    h("div", { class: "chat-head" }, avatar(t.other, "sm"), h("strong", {}, t.other.full_name),
      t.other.is_tutor ? h("a", { href: `/tutor.html?id=${t.other.user_id}`, class: "btn quiet small", style: "margin-left:auto" }, "Tutor profile") : null),
    body,
    t.can_message ? form : h("p", { class: "muted", style: "padding:12px" }, "You can message tutors, or people you have a booking with."));
  body.scrollTop = body.scrollHeight;
  if (scroll) pane.querySelector("textarea")?.focus();
  refreshCounts();
}

function open(otherId) {
  current = otherId;
  preferredBooking = null;
  lastCount = -1;
  history.replaceState(null, "", `?with=${otherId}`);
  loadList();
  loadThread(true);
}

await loadList();
await loadThread(true);
loadList();     // refresh unread counts now the open thread is read
setInterval(() => { loadThread(); loadList(); }, 5000);
