// Credit wallet: balances and every credit movement (Section 3.6).
import { api } from "../api.js";
import { initPage } from "../layout.js";
import { $, empty, fmtDay, h, render } from "../ui.js";

await initPage({ access: "user" });
const main = $("main");
const { wallet, transactions } = await api.get("/api/wallet");

const LABELS = {
  allocation: "Credits added", reserve: "Held for a booking", transfer: "Session payment",
  refund: "Returned to you", cancellation_fee: "Cancellation fee",
};
const sign = { in: "+", out: "−", held: "" };

render(main,
  h("div", { class: "page-head" }, h("div", {}, h("h1", {}, "Credits"),
    h("p", { class: "muted" }, "Credits are simulated for this prototype. They can't be bought, withdrawn or swapped for money."))),
  h("div", { class: "balances" },
    h("section", { class: "panel balance" }, h("h2", {}, "Available"), h("span", { class: "num" }, wallet.available_balance),
      h("p", { class: "muted", style: "margin:0" }, "Ready to spend on sessions.")),
    h("section", { class: "panel balance" }, h("h2", {}, "Held"), h("span", { class: "num" }, wallet.reserved_balance),
      h("p", { class: "muted", style: "margin:0" }, "Held for confirmed sessions until they're done."))),
  h("div", { class: "btn-row", style: "margin:16px 0 28px" },
    h("button", { class: "btn", type: "button", disabled: true, title: "Coming in a future phase" }, "Top up"),
    h("button", { class: "btn", type: "button", disabled: true, title: "Coming in a future phase" }, "Withdraw"),
    h("span", { class: "muted" }, "Top-ups and withdrawals come with real payments in a later phase. For now an administrator adds credits.")),
  h("h2", {}, "History"),
  transactions.length ? h("div", { class: "panel table-wrap", style: "padding:0" }, h("table", {},
    h("thead", {}, h("tr", {}, h("th", {}, "Date"), h("th", {}, "What"), h("th", {}, "Booking"), h("th", { style: "text-align:right" }, "Credits"))),
    h("tbody", {}, transactions.map((t) => h("tr", {},
      h("td", {}, fmtDay(t.created_at)),
      h("td", {}, LABELS[t.transaction_type], t.note ? h("div", { class: "muted" }, t.note) : null),
      h("td", {}, t.booking_id ? h("a", { href: `/booking.html?id=${t.booking_id}` }, `${t.subject_code} #${t.booking_id}`) : ""),
      h("td", { style: "text-align:right" }, h("span", { class: `amount ${t.direction}` },
        sign[t.direction] + t.credit_amount, t.direction === "held" ? " held" : "")))))))
    : h("div", { class: "panel" }, empty("No credit activity yet.")));
