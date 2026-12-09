"""
Booking endpoints. These are thin: check who's asking, read the input,
call services/bookings.py, and return JSON. The rules live in the service.
"""
from datetime import datetime

from flask import Blueprint, current_app, jsonify, request
from ..clock import local_now

from ..db import get_db, one, rows
from ..errors import forbidden
from ..security import current_user, has_role, login_required, verified_required
from ..services import bookings as svc
from ..validation import body, choice, integer, session_start, text

bp = Blueprint("bookings", __name__, url_prefix="/api/bookings")


def available_actions(user, b, has_review):
    """Which buttons this user should see. The frontend just draws them;
    the service functions check every rule again when a button is pressed."""
    me = user["user_id"]
    is_learner, is_tutor = me == b["learner_id"], me == b["tutor_id"]
    started = local_now() >= session_start(b)
    s = b["booking_status"]
    acts = []
    if is_tutor and s == "pending":
        acts += ["accept", "propose", "reject"]
    if is_tutor and s == "change_proposed":
        acts += ["reject"]
    if is_learner and s == "change_proposed":
        acts += ["accept_proposal", "decline_proposal"]
    if is_learner and s == "accepted":
        acts += ["confirm"]
    if (is_learner or is_tutor) and (s in ("pending", "accepted") or (s == "confirmed" and not started)):
        acts += ["cancel"]
    if is_learner and s == "confirmed" and started:
        acts += ["complete"]
    if (is_learner or is_tutor) and s == "confirmed" and started:
        acts += ["dispute"]
    if is_learner and s == "completed" and not has_review:
        acts += ["review"]
    return acts


@bp.post("")
@verified_required
def create():
    data = body()
    b = svc.create_request(
        get_db(), current_user(),
        availability_id=integer(data, "availability_id", "Time slot"),
        subject_id=integer(data, "subject_id", "Subject"),
        learning_request=text(data, "learning_request", "What you need help with", max_len=1000, min_len=10),
        session_method=choice(data, "session_method", "Session method", ["in_person", "online"]),
        session_location=text(data, "session_location", "Place or link", required=False, max_len=200))
    return jsonify(b), 201


@bp.get("")
@login_required
def my_bookings():
    """?as=learner or ?as=tutor"""
    uid = current_user()["user_id"]
    column = "tutor_id" if request.args.get("as") == "tutor" else "learner_id"
    return jsonify(rows(get_db().execute(f"""
        SELECT b.booking_id, b.booking_status, b.session_date, b.start_time, b.duration_minutes,
               b.credit_amount, b.session_method, b.learning_request, b.updated_at,
               s.subject_code, s.subject_name,
               lu.full_name AS learner_name, tu.full_name AS tutor_name, b.learner_id, b.tutor_id
        FROM bookings b JOIN subjects s ON s.subject_id = b.subject_id
        JOIN users lu ON lu.user_id = b.learner_id JOIN users tu ON tu.user_id = b.tutor_id
        WHERE b.{column} = ?
        ORDER BY CASE WHEN b.booking_status IN ('pending','change_proposed','accepted','confirmed','disputed')
                      THEN 0 ELSE 1 END, b.session_date DESC, b.start_time DESC""", (uid,))))


@bp.get("/<int:booking_id>")
@login_required
def detail(booking_id):
    db, user = get_db(), current_user()
    b = svc.load(db, booking_id)
    if user["user_id"] not in (b["learner_id"], b["tutor_id"]) and not has_role(user, "admin"):
        raise forbidden()
    review = one(db.execute("SELECT * FROM reviews WHERE booking_id = ?", (booking_id,)))
    b["review"] = review
    b["dispute"] = one(db.execute("SELECT dispute_id, dispute_status FROM disputes WHERE booking_id = ?",
                                  (booking_id,)))
    b["transactions"] = rows(db.execute(
        "SELECT transaction_type, credit_amount, note, created_at, sender_id, receiver_id "
        "FROM credit_transactions WHERE booking_id = ? ORDER BY transaction_id", (booking_id,)))
    b["proposed_slot"] = one(db.execute(
        "SELECT available_date, start_time, end_time FROM availability WHERE availability_id = ?",
        (b["proposed_availability_id"],))) if b["proposed_availability_id"] else None
    b["actions"] = available_actions(user, b, review is not None)
    b["policy"] = {"freeze_hours": current_app.config["CANCEL_FREEZE_HOURS"],
                   "late_fee_percent": current_app.config["LATE_CANCEL_FEE_PERCENT"]}
    b["viewer_role"] = ("learner" if user["user_id"] == b["learner_id"]
                        else "tutor" if user["user_id"] == b["tutor_id"] else "admin")
    return jsonify(b)


@bp.post("/<int:booking_id>/accept")
@verified_required
def accept(booking_id):
    return jsonify(svc.accept(get_db(), current_user(), booking_id))


@bp.post("/<int:booking_id>/reject")
@verified_required
def reject(booking_id):
    reason = text(body(), "reason", "Reason", required=False, max_len=300)
    return jsonify(svc.reject(get_db(), current_user(), booking_id, reason))


@bp.post("/<int:booking_id>/propose")
@verified_required
def propose(booking_id):
    slot = integer(body(), "availability_id", "New time slot")
    return jsonify(svc.propose_change(get_db(), current_user(), booking_id, slot))


@bp.post("/<int:booking_id>/proposal")
@verified_required
def respond(booking_id):
    agree = bool(body().get("accept"))
    return jsonify(svc.respond_to_proposal(get_db(), current_user(), booking_id, agree))


@bp.post("/<int:booking_id>/confirm")
@verified_required
def confirm(booking_id):
    return jsonify(svc.confirm(get_db(), current_user(), booking_id))


@bp.post("/<int:booking_id>/cancel")
@verified_required
def cancel(booking_id):
    reason = text(body(), "reason", "Reason", required=False, max_len=300)
    b, outcome = svc.cancel(get_db(), current_user(), booking_id, reason)
    return jsonify(booking=b, outcome=outcome)


@bp.post("/<int:booking_id>/complete")
@verified_required
def complete(booking_id):
    return jsonify(svc.complete(get_db(), current_user(), booking_id))
