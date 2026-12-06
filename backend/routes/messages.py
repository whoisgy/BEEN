"""
Messaging between learners and tutors (Section 3.7.1).

Privacy rule: you can only read conversations you are part of. Messages
can be linked to a booking; administrators see only booking-linked
messages, and only while handling that booking's dispute.
"""
from flask import Blueprint, jsonify

from ..db import get_db, now, one, rows
from ..errors import bad_request, forbidden, not_found
from ..security import current_user, verified_required
from ..validation import body, integer, text

bp = Blueprint("messages", __name__, url_prefix="/api/messages")


def _may_message(db, me, other_id):
    """Spam guard: you can start a conversation with a listed tutor, or with
    anyone you share a booking or an existing conversation with."""
    if one(db.execute("SELECT 1 FROM tutor_profiles WHERE user_id = ? AND is_listed = 1", (other_id,))):
        return True
    if one(db.execute("SELECT 1 FROM bookings WHERE (learner_id = ? AND tutor_id = ?) OR (learner_id = ? AND tutor_id = ?)",
                      (me, other_id, other_id, me))):
        return True
    return bool(one(db.execute("SELECT 1 FROM messages WHERE sender_id = ? AND receiver_id = ?", (other_id, me))))


@bp.get("")
@verified_required
def conversations():
    me = current_user()["user_id"]
    return jsonify(rows(get_db().execute("""
        WITH mine AS (
            SELECT CASE WHEN sender_id = :me THEN receiver_id ELSE sender_id END AS other_id,
                   message_id, message_content, sent_at, sender_id, read_status, receiver_id
            FROM messages WHERE sender_id = :me OR receiver_id = :me)
        SELECT m.other_id, u.full_name, u.profile_image, m.message_content AS last_message, m.sent_at,
               m.sender_id = :me AS last_from_me,
               (SELECT COUNT(*) FROM messages x WHERE x.sender_id = m.other_id AND x.receiver_id = :me
                  AND x.read_status = 0) AS unread
        FROM mine m JOIN users u ON u.user_id = m.other_id
        WHERE m.message_id = (SELECT MAX(message_id) FROM mine m2 WHERE m2.other_id = m.other_id)
        ORDER BY m.message_id DESC""", {"me": me})))


@bp.get("/<int:other_id>")
@verified_required
def thread(other_id):
    db, me = get_db(), current_user()["user_id"]
    other = one(db.execute("SELECT user_id, full_name, profile_image FROM users WHERE user_id = ?", (other_id,)))
    if not other:
        raise not_found("User not found.")
    other["is_tutor"] = bool(one(db.execute(
        "SELECT 1 FROM tutor_profiles WHERE user_id = ? AND is_listed = 1", (other_id,))))
    msgs = rows(db.execute("""
        SELECT m.message_id, m.sender_id, m.message_content, m.sent_at, m.read_status, m.booking_id,
               s.subject_code
        FROM messages m LEFT JOIN bookings b ON b.booking_id = m.booking_id
        LEFT JOIN subjects s ON s.subject_id = b.subject_id
        WHERE (m.sender_id = ? AND m.receiver_id = ?) OR (m.sender_id = ? AND m.receiver_id = ?)
        ORDER BY m.message_id""", (me, other_id, other_id, me)))
    db.execute("UPDATE messages SET read_status = 1 WHERE sender_id = ? AND receiver_id = ? AND read_status = 0",
               (other_id, me))
    shared = rows(db.execute("""
        SELECT b.booking_id, b.session_date, b.booking_status, s.subject_code FROM bookings b
        JOIN subjects s ON s.subject_id = b.subject_id
        WHERE (b.learner_id = ? AND b.tutor_id = ?) OR (b.learner_id = ? AND b.tutor_id = ?)
        ORDER BY b.booking_id DESC""", (me, other_id, other_id, me)))
    return jsonify(other=other, messages=msgs, bookings=shared, can_message=_may_message(db, me, other_id))


@bp.post("")
@verified_required
def send():
    data = body()
    db, me = get_db(), current_user()["user_id"]
    to = integer(data, "receiver_id", "Recipient")
    content = text(data, "content", "Message", max_len=2000)
    booking_id = integer(data, "booking_id", "Booking", required=False)
    if to == me:
        raise bad_request("You can't message yourself.")
    if not one(db.execute("SELECT 1 FROM users WHERE user_id = ? AND account_status = 'active'", (to,))):
        raise not_found("That user isn't available.")
    if not _may_message(db, me, to):
        raise forbidden("You can message tutors, or people you have a booking with.")
    if booking_id is not None and not one(db.execute(
            "SELECT 1 FROM bookings WHERE booking_id = ? AND ((learner_id = ? AND tutor_id = ?) OR (learner_id = ? AND tutor_id = ?))",
            (booking_id, me, to, to, me))):
        raise bad_request("That booking isn't between you two.")
    mid = db.execute("INSERT INTO messages (booking_id, sender_id, receiver_id, message_content, sent_at) "
                     "VALUES (?, ?, ?, ?, ?)", (booking_id, me, to, content, now())).lastrowid
    return jsonify(ok=True, message_id=mid), 201
