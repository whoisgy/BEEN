"""
Ratings and reviews (Section 3.7.3). Only the learner of a completed
booking can review it, once.
"""
import sqlite3

from flask import Blueprint, jsonify

from ..db import get_db, transaction
from ..errors import bad_request, conflict, forbidden
from ..security import current_user, verified_required
from ..services import bookings as booking_svc
from ..services.badges import refresh_tutor_stats
from ..services.notifications import notify
from ..validation import body, integer, string_list, text

bp = Blueprint("reviews", __name__, url_prefix="/api")

FEEDBACK_CATEGORIES = {"clear", "patient", "prepared", "punctual", "friendly", "good_examples"}


@bp.post("/bookings/<int:booking_id>/review")
@verified_required
def create_review(booking_id):
    data = body()
    rating = integer(data, "rating", "Rating", min_value=1, max_value=5)
    review_text = text(data, "review_text", "Review", required=False, max_len=1000)
    cats = [c for c in string_list(data, "categories", "Feedback") if c in FEEDBACK_CATEGORIES]
    db, user = get_db(), current_user()
    with transaction(db):
        b = booking_svc.load(db, booking_id)
        # The four checks from Section 3.7.3:
        if b["learner_id"] != user["user_id"]:                       # 1. reviewer was the learner
            raise forbidden("Only the learner on this booking can review it.")
        if b["booking_status"] != "completed":                         # 2. booking was completed
            raise conflict("You can review a session once it's completed.")
        try:                                                           # 3. not reviewed already
            db.execute("""INSERT INTO reviews (booking_id, learner_id, tutor_id, rating, review_text, feedback_categories)
                          VALUES (?, ?, ?, ?, ?, ?)""",
                       (booking_id, user["user_id"], b["tutor_id"], rating, review_text, ",".join(cats)))
        except sqlite3.IntegrityError:                                 # (reviews.booking_id is UNIQUE)
            raise conflict("You've already reviewed this session.")
        refresh_tutor_stats(db, b["tutor_id"])                         # update average + badges
        notify(db, b["tutor_id"], "review", f'{user["full_name"]} left a {rating}-star review.',
               f'/tutor.html?id={b["tutor_id"]}')
    return jsonify(ok=True), 201
