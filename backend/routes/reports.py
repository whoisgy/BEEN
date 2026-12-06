"""
Reporting a user or a review to the administrators (Section 2.7).
"""
from flask import Blueprint, jsonify

from ..db import get_db, one, transaction
from ..errors import bad_request, not_found
from ..security import current_user, verified_required
from ..services.notifications import notify_admins
from ..validation import body, choice, integer, text

bp = Blueprint("reports", __name__, url_prefix="/api/reports")


@bp.post("")
@verified_required
def create_report():
    data = body()
    kind = choice(data, "report_type", "Report type", ["user", "review"])
    description = text(data, "description", "Reason", max_len=1000, min_len=10)
    db, me = get_db(), current_user()["user_id"]
    review_id, reported = None, None
    if kind == "review":
        review_id = integer(data, "review_id", "Review")
        r = one(db.execute("SELECT learner_id FROM reviews WHERE review_id = ?", (review_id,)))
        if not r:
            raise not_found("Review not found.")
        reported = r["learner_id"]
    else:
        reported = integer(data, "reported_user", "User")
        if not one(db.execute("SELECT 1 FROM users WHERE user_id = ?", (reported,))):
            raise not_found("User not found.")
    if reported == me:
        raise bad_request("You can't report yourself.")
    with transaction(db):
        rid = db.execute("INSERT INTO reports (submitted_by, reported_user, review_id, report_type, description) "
                         "VALUES (?, ?, ?, ?, ?)", (me, reported, review_id, kind, description)).lastrowid
        notify_admins(db, "report", f"New {kind} report #{rid}.", "/admin.html#reports")
    return jsonify(ok=True, message="Thanks. An administrator will look at this."), 201
