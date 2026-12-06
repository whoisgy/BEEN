"""
Tutor statistics and achievement badges (Section 2.5: badges "must be awarded
using transparent and measurable rules rather than subjective decisions").

Each rule below is a plain function of numbers we can count in the database.
The same rule text is stored in badges.qualification_rule, so the website
can show users exactly how each badge is earned.
"""
from ..db import one, rows
from .notifications import notify

# A dispute resolved fully in the tutor's favour counts as a completed session.
COMPLETED_SQL = """
    SELECT COUNT(*) AS n, COUNT(DISTINCT b.subject_id) AS subjects
    FROM bookings b LEFT JOIN disputes d ON d.booking_id = b.booking_id
    WHERE b.tutor_id = ?
      AND (b.booking_status = 'completed'
           OR (b.booking_status = 'resolved' AND d.tutor_share = 100))
"""

RULES = {
    "first_session": lambda s: s["completed"] >= 1,
    "regular":       lambda s: s["completed"] >= 5,
    "veteran":       lambda s: s["completed"] >= 20,
    "well_rated":    lambda s: s["reviews"] >= 3 and s["rating"] >= 4.5,
    "versatile":     lambda s: s["subjects"] >= 3,
}


def refresh_tutor_stats(db, tutor_user_id):
    """Recalculate a tutor's counters from the source data, then award badges.

    We *recalculate* rather than doing `count = count + 1`, so the numbers can
    never drift away from the real bookings and reviews.
    """
    c = one(db.execute(COMPLETED_SQL, (tutor_user_id,)))
    r = one(db.execute(
        "SELECT COUNT(*) AS n, COALESCE(AVG(rating), 0) AS avg FROM reviews "
        "WHERE tutor_id = ? AND review_status = 'visible'", (tutor_user_id,)))
    stats = {"completed": c["n"], "subjects": c["subjects"],
             "reviews": r["n"], "rating": round(r["avg"], 2)}
    db.execute(
        "UPDATE tutor_profiles SET total_completed_sessions = ?, average_rating = ?, total_reviews = ? "
        "WHERE user_id = ?", (stats["completed"], stats["rating"], stats["reviews"], tutor_user_id))
    award_badges(db, tutor_user_id, stats)
    return stats


def award_badges(db, tutor_user_id, stats):
    owned = {r["badge_code"] for r in rows(db.execute(
        "SELECT b.badge_code FROM tutor_badges tb JOIN badges b ON b.badge_id = tb.badge_id "
        "WHERE tb.tutor_id = ?", (tutor_user_id,)))}
    for badge in rows(db.execute("SELECT badge_id, badge_code, badge_name FROM badges")):
        rule = RULES.get(badge["badge_code"])
        if rule and badge["badge_code"] not in owned and rule(stats):
            db.execute("INSERT INTO tutor_badges (tutor_id, badge_id) VALUES (?, ?)",
                       (tutor_user_id, badge["badge_id"]))
            notify(db, tutor_user_id, "badge", f'You earned the "{badge["badge_name"]}" badge.',
                   "/profile.html")
