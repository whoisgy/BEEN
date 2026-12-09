"""
Dispute management (Section 3.6.4 and Figure 3.1).

    learner or tutor opens a dispute  ->  booking becomes "disputed", credits stay reserved (frozen)
    both sides can add evidence
    admin: open -> under_review (-> info_requested) -> resolved
    on resolution the reserved credits are split as the admin decides
"""
import sqlite3
from datetime import datetime

from flask import Blueprint, jsonify
from ..clock import local_now

from ..db import get_db, now, one, rows, transaction
from ..errors import bad_request, conflict, forbidden, not_found
from ..security import current_user, has_role, log_admin_action, role_required, verified_required
from ..services import bookings as booking_svc
from ..services import credits
from ..services.badges import refresh_tutor_stats
from ..services.notifications import notify, notify_admins
from ..validation import body, choice, integer, session_start, text

bp = Blueprint("disputes", __name__, url_prefix="/api")

CATEGORIES = ["no_show", "session_incomplete", "quality", "misconduct", "other"]


def _load(db, dispute_id):
    d = one(db.execute("SELECT * FROM disputes WHERE dispute_id = ?", (dispute_id,)))
    if not d:
        raise not_found("Dispute not found.")
    return d


@bp.post("/bookings/<int:booking_id>/dispute")
@verified_required
def open_dispute(booking_id):
    data = body()
    category = choice(data, "category", "Category", CATEGORIES)
    description = text(data, "description", "What happened", max_len=2000, min_len=20)
    db, user = get_db(), current_user()
    with transaction(db):
        b = booking_svc.load(db, booking_id)
        if user["user_id"] not in (b["learner_id"], b["tutor_id"]):
            raise forbidden()
        if b["booking_status"] != "confirmed":
            raise conflict("You can only dispute a confirmed session.")
        if local_now() < session_start(b):
            raise conflict("You can open a dispute once the session time has started. To call it off, cancel instead.")
        try:
            did = db.execute("INSERT INTO disputes (booking_id, submitted_by, dispute_category, description) "
                             "VALUES (?, ?, ?, ?)", (booking_id, user["user_id"], category, description)).lastrowid
        except sqlite3.IntegrityError:
            raise conflict("This booking already has a dispute.")
        # Credits are not touched: they simply stay in the learner's reserved
        # balance. "disputed" bookings can't be completed or cancelled, so the
        # credits are frozen until an administrator resolves the dispute.
        booking_svc.set_status(db, b, "disputed", "Disputed. Credits are frozen until an administrator decides.")
        other = b["tutor_id"] if user["user_id"] == b["learner_id"] else b["learner_id"]
        notify(db, other, "dispute", f'{user["full_name"]} opened a dispute about {booking_svc.label(b)}. '
               "Add your side of the story.", f"/dispute.html?id={did}")
        notify_admins(db, "dispute", f"New dispute #{did} on booking #{booking_id}.", f"/dispute.html?id={did}")
    return jsonify(ok=True, dispute_id=did), 201


@bp.get("/disputes/<int:dispute_id>")
@verified_required
def view(dispute_id):
    db, user = get_db(), current_user()
    d = _load(db, dispute_id)
    b = booking_svc.load(db, d["booking_id"])
    is_admin = has_role(user, "admin")
    if user["user_id"] not in (b["learner_id"], b["tutor_id"]) and not is_admin:
        raise forbidden()
    d["booking"] = b
    d["submitted_by_name"] = b["learner_name"] if d["submitted_by"] == b["learner_id"] else b["tutor_name"]
    d["evidence"] = rows(db.execute("""
        SELECT e.content, e.created_at, e.user_id, u.full_name FROM dispute_evidence e
        JOIN users u ON u.user_id = e.user_id WHERE e.dispute_id = ? ORDER BY e.evidence_id""", (dispute_id,)))
    d["viewer_is_admin"] = is_admin
    if is_admin:
        # "Relevant platform records" — only what's needed to decide (Section 2.7).
        d["records"] = {
            "messages": rows(db.execute("""
                SELECT m.sender_id, u.full_name, m.message_content, m.sent_at FROM messages m
                JOIN users u ON u.user_id = m.sender_id WHERE m.booking_id = ? ORDER BY m.message_id""",
                (d["booking_id"],))),
            "transactions": rows(db.execute(
                "SELECT transaction_type, credit_amount, note, created_at FROM credit_transactions "
                "WHERE booking_id = ? ORDER BY transaction_id", (d["booking_id"],))),
        }
    return jsonify(d)


@bp.post("/disputes/<int:dispute_id>/evidence")
@verified_required
def add_evidence(dispute_id):
    content = text(body(), "content", "Evidence", max_len=2000, min_len=5)
    db, user = get_db(), current_user()
    d = _load(db, dispute_id)
    b = booking_svc.load(db, d["booking_id"])
    if user["user_id"] not in (b["learner_id"], b["tutor_id"]):
        raise forbidden()
    if d["dispute_status"] == "resolved":
        raise conflict("This dispute is already resolved.")
    with transaction(db):
        db.execute("INSERT INTO dispute_evidence (dispute_id, user_id, content) VALUES (?, ?, ?)",
                   (dispute_id, user["user_id"], content))
        if d["administrator_id"]:
            notify(db, d["administrator_id"], "dispute", f"New evidence on dispute #{dispute_id}.",
                   f"/dispute.html?id={dispute_id}")
    return jsonify(ok=True), 201


# ------------------------------------------------------------------ admin
@bp.post("/admin/disputes/<int:dispute_id>/status")
@role_required("admin")
def set_status(dispute_id):
    """Take the case (under_review) or ask the parties for more information."""
    data = body()
    status = choice(data, "status", "Status", ["under_review", "info_requested"])
    note = text(data, "note", "Note to both parties", required=(status == "info_requested"), max_len=500)
    db, admin = get_db(), current_user()
    with transaction(db):
        d = _load(db, dispute_id)
        if d["dispute_status"] == "resolved":
            raise conflict("This dispute is already resolved.")
        db.execute("UPDATE disputes SET dispute_status = ?, administrator_id = ? WHERE dispute_id = ?",
                   (status, admin["user_id"], dispute_id))
        b = booking_svc.load(db, d["booking_id"])
        msg = (f"An administrator is reviewing dispute #{dispute_id}." if status == "under_review"
               else f"More information needed on dispute #{dispute_id}: {note}")
        for uid in (b["learner_id"], b["tutor_id"]):
            notify(db, uid, "dispute", msg, f"/dispute.html?id={dispute_id}")
        log_admin_action(db, admin["user_id"], "dispute_" + status, f"Dispute #{dispute_id}: {note or status}")
    return jsonify(ok=True)


@bp.post("/admin/disputes/<int:dispute_id>/resolve")
@role_required("admin")
def resolve(dispute_id):
    data = body()
    outcome = choice(data, "outcome", "Outcome", ["learner", "tutor", "split"])
    decision = text(data, "decision", "Decision explanation", max_len=1000, min_len=10)
    share = {"learner": 0, "tutor": 100}.get(outcome)
    if outcome == "split":
        share = integer(data, "tutor_share", "Tutor's share (%)", min_value=1, max_value=99)

    db, admin = get_db(), current_user()
    with transaction(db):
        d = _load(db, dispute_id)
        if d["dispute_status"] == "resolved":
            raise conflict("This dispute is already resolved.")
        b = booking_svc.load(db, d["booking_id"])
        to_tutor = round(b["credit_amount"] * share / 100)
        credits.settle(db, b, to_tutor, b["credit_amount"] - to_tutor, note=f"Dispute #{dispute_id} resolved")
        booking_svc.set_status(db, b, "resolved", f"Dispute resolved: {decision}")
        db.execute("""UPDATE disputes SET dispute_status = 'resolved', administrator_id = ?,
                      administrator_decision = ?, tutor_share = ?, resolved_at = ? WHERE dispute_id = ?""",
                   (admin["user_id"], decision, share, now(), dispute_id))
        refresh_tutor_stats(db, b["tutor_id"])
        summary = f"{to_tutor} credits to the tutor, {b['credit_amount'] - to_tutor} returned to the learner"
        for uid in (b["learner_id"], b["tutor_id"]):
            notify(db, uid, "dispute", f"Dispute #{dispute_id} resolved: {summary}.", f"/dispute.html?id={dispute_id}")
        log_admin_action(db, admin["user_id"], "dispute_resolved",
                         f"Dispute #{dispute_id}: {summary}. {decision}", b["learner_id"])
    return jsonify(ok=True, summary=summary)
