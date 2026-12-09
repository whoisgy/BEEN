"""
Tutor availability (Section 3.5): tutors publish the times they're free.
"""
from datetime import date, datetime, timedelta

from flask import Blueprint, current_app, jsonify
from ..clock import local_now, local_today

from ..db import get_db, one, rows, transaction
from ..errors import bad_request, conflict, forbidden, not_found
from ..security import current_user, verified_required
from ..services.notifications import notify
from ..validation import body, hhmm, integer, iso_date, minutes_between

bp = Blueprint("availability", __name__, url_prefix="/api/me/availability")


def _profile_id(db, user_id):
    row = one(db.execute("SELECT tutor_profile_id FROM tutor_profiles WHERE user_id = ?", (user_id,)))
    if not row:
        raise forbidden("Set up your tutor profile first.")
    return row["tutor_profile_id"]


@bp.get("")
@verified_required
def list_slots():
    db = get_db()
    pid = _profile_id(db, current_user()["user_id"])
    today = local_today().isoformat()
    return jsonify(rows(db.execute("""
        SELECT a.*, b.booking_id, b.booking_status, u.full_name AS learner_name
        FROM availability a
        LEFT JOIN bookings b ON b.availability_id = a.availability_id
             AND b.booking_status IN ('confirmed', 'completed', 'disputed', 'resolved')
        LEFT JOIN users u ON u.user_id = b.learner_id
        WHERE a.tutor_profile_id = ? AND a.availability_status <> 'removed' AND a.available_date >= ?
        ORDER BY a.available_date, a.start_time""", (pid, today))))


@bp.post("")
@verified_required
def add_slots():
    """Add one slot, optionally repeated weekly (handy for a regular free period)."""
    data = body()
    cfg = current_app.config
    first = date.fromisoformat(iso_date(data.get("date")))
    start = hhmm(data.get("start_time"), "Start time")
    end = hhmm(data.get("end_time"), "End time")
    weeks = integer(data, "repeat_weeks", "Repeat", required=False, min_value=1, max_value=12) or 1

    length = minutes_between(start, end)
    if length < cfg["MIN_SLOT_MINUTES"] or length > cfg["MAX_SLOT_MINUTES"]:
        raise bad_request(f"A slot must be {cfg['MIN_SLOT_MINUTES']} to {cfg['MAX_SLOT_MINUTES']} minutes long.")
    if datetime.combine(first, datetime.strptime(start, "%H:%M").time()) <= local_now():
        raise bad_request("Pick a time in the future.")

    db = get_db()
    pid = _profile_id(db, current_user()["user_id"])
    created = []
    with transaction(db):
        for w in range(weeks):
            d = (first + timedelta(weeks=w)).isoformat()
            # Two time ranges overlap when each starts before the other ends.
            clash = one(db.execute("""
                SELECT start_time, end_time FROM availability
                WHERE tutor_profile_id = ? AND available_date = ? AND availability_status <> 'removed'
                  AND start_time < ? AND end_time > ?""", (pid, d, end, start)))
            if clash:
                raise conflict(f"On {d} this overlaps your slot {clash['start_time']}-{clash['end_time']}.")
            created.append(db.execute(
                "INSERT INTO availability (tutor_profile_id, available_date, start_time, end_time) "
                "VALUES (?, ?, ?, ?)", (pid, d, start, end)).lastrowid)
    return jsonify(ok=True, created=created), 201


@bp.delete("/<int:availability_id>")
@verified_required
def remove_slot(availability_id):
    db = get_db()
    pid = _profile_id(db, current_user()["user_id"])
    with transaction(db):
        slot = one(db.execute("SELECT * FROM availability WHERE availability_id = ? AND tutor_profile_id = ?",
                              (availability_id, pid)))
        if not slot:
            raise not_found("Slot not found.")
        if slot["availability_status"] != "open":
            raise conflict("This slot is booked. Cancel the booking instead.")
        db.execute("UPDATE availability SET availability_status = 'removed' WHERE availability_id = ?",
                   (availability_id,))
        # Learners who had only *requested* this slot are told it's gone.
        for b in rows(db.execute("SELECT booking_id, learner_id FROM bookings WHERE availability_id = ? "
                                 "AND booking_status IN ('pending', 'accepted')", (availability_id,))):
            db.execute("UPDATE bookings SET booking_status = 'rejected', status_note = "
                       "'The tutor removed this time slot.' WHERE booking_id = ?", (b["booking_id"],))
            notify(db, b["learner_id"], "booking_rejected", "A tutor removed a time slot you requested.",
                   f"/booking.html?id={b['booking_id']}")
    return jsonify(ok=True)
