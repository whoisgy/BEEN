"""
Tutor discovery (Section 3.4): search, filter, sort, and public tutor profiles.

The search is rule-based (no AI): we build one SQL query from the filters
the learner chose. Every value goes in as a `?` parameter, never pasted into
the SQL string — that's what makes it immune to SQL injection.
"""
from datetime import datetime

from flask import Blueprint, jsonify, request
from ..clock import local_now

from ..db import get_db, one, rows
from ..errors import not_found
from ..security import current_user

bp = Blueprint("tutors", __name__, url_prefix="/api")

SORTS = {
    "rating":       "tp.average_rating DESC, tp.total_reviews DESC",
    "rate":         "tp.credit_rate ASC",
    "availability": "next_slot IS NULL, next_slot ASC",
    "sessions":     "tp.total_completed_sessions DESC",
}


def _like(term):
    """Escape % and _ so a search for '100%' means the text '100%', not a wildcard."""
    return "%" + term.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"


def tutor_details(db, user_id, include_unlisted=False):
    """Everything shown on a tutor's public profile."""
    t = one(db.execute("""
        SELECT u.user_id, u.full_name, u.profile_image, u.programme, u.year_of_study, u.created_at,
               tp.tutor_profile_id, tp.biography, tp.experience, tp.credit_rate, tp.average_rating,
               tp.total_reviews, tp.total_completed_sessions, tp.verification_status, tp.is_listed
        FROM tutor_profiles tp JOIN users u ON u.user_id = tp.user_id
        WHERE u.user_id = ? AND u.account_status = 'active'""", (user_id,)))
    if not t or (not t["is_listed"] and not include_unlisted):
        raise not_found("Tutor not found.")
    pid = t["tutor_profile_id"]
    t["subjects"] = rows(db.execute("""
        SELECT s.subject_id, s.subject_code, s.subject_name, ts.skill_level
        FROM tutor_subjects ts JOIN subjects s ON s.subject_id = ts.subject_id
        WHERE ts.tutor_profile_id = ? AND s.subject_status = 'active' ORDER BY s.subject_code""", (pid,)))
    t["skills"] = [r["skill"] for r in db.execute(
        "SELECT skill FROM tutor_skills WHERE tutor_profile_id = ? ORDER BY skill", (pid,))]
    t["languages"] = [r["language"] for r in db.execute(
        "SELECT language FROM tutor_languages WHERE tutor_profile_id = ? ORDER BY language", (pid,))]
    t["badges"] = rows(db.execute("""
        SELECT b.badge_code, b.badge_name, b.badge_description, b.qualification_rule, tb.awarded_at
        FROM tutor_badges tb JOIN badges b ON b.badge_id = tb.badge_id
        WHERE tb.tutor_id = ? ORDER BY tb.awarded_at""", (user_id,)))
    return t


@bp.get("/tutors")
def search():
    a = request.args
    db = get_db()
    today = local_now().strftime("%Y-%m-%d")
    nowhm = local_now().strftime("%H:%M")

    # Subquery: each tutor's earliest open future slot (used for filter + sort).
    sql = ["""
        SELECT u.user_id, u.full_name, u.profile_image, u.programme, u.year_of_study,
               tp.tutor_profile_id, tp.biography, tp.credit_rate, tp.average_rating, tp.total_reviews,
               tp.total_completed_sessions, tp.verification_status,
               (SELECT MIN(av.available_date || ' ' || av.start_time) FROM availability av
                 WHERE av.tutor_profile_id = tp.tutor_profile_id AND av.availability_status = 'open'
                   AND (av.available_date > :today OR (av.available_date = :today AND av.start_time > :nowhm))
               ) AS next_slot
        FROM tutor_profiles tp
        JOIN users u ON u.user_id = tp.user_id
        WHERE u.account_status = 'active' AND u.email_verified = 1 AND tp.is_listed = 1
    """]
    p = {"today": today, "nowhm": nowhm}

    q = (a.get("q") or "").strip()[:100]
    if q:  # keyword: tutor name, subject name/code, or skill
        sql.append("""AND (u.full_name LIKE :q ESCAPE '\\'
            OR EXISTS (SELECT 1 FROM tutor_subjects ts JOIN subjects s ON s.subject_id = ts.subject_id
                       WHERE ts.tutor_profile_id = tp.tutor_profile_id AND s.subject_status = 'active'
                         AND (s.subject_name LIKE :q ESCAPE '\\' OR s.subject_code LIKE :q ESCAPE '\\'))
            OR EXISTS (SELECT 1 FROM tutor_skills sk WHERE sk.tutor_profile_id = tp.tutor_profile_id
                         AND sk.skill LIKE :q ESCAPE '\\'))""")
        p["q"] = _like(q)
    if a.get("subject_id", "").isdigit():
        sql.append("AND EXISTS (SELECT 1 FROM tutor_subjects ts WHERE ts.tutor_profile_id = tp.tutor_profile_id "
                   "AND ts.subject_id = :subject_id)")
        p["subject_id"] = int(a["subject_id"])
    if a.get("skill"):
        sql.append("AND EXISTS (SELECT 1 FROM tutor_skills sk WHERE sk.tutor_profile_id = tp.tutor_profile_id "
                   "AND sk.skill LIKE :skill ESCAPE '\\')")
        p["skill"] = _like(a["skill"].strip()[:60])
    if a.get("language"):
        sql.append("AND EXISTS (SELECT 1 FROM tutor_languages tl WHERE tl.tutor_profile_id = tp.tutor_profile_id "
                   "AND tl.language = :language)")
        p["language"] = a["language"]
    if a.get("max_rate", "").isdigit():
        sql.append("AND tp.credit_rate <= :max_rate")
        p["max_rate"] = int(a["max_rate"])
    if a.get("min_rating"):
        try:
            p["min_rating"] = float(a["min_rating"])
            sql.append("AND tp.average_rating >= :min_rating AND tp.total_reviews > 0")
        except ValueError:
            pass
    if a.get("min_sessions", "").isdigit():
        sql.append("AND tp.total_completed_sessions >= :min_sessions")
        p["min_sessions"] = int(a["min_sessions"])
    if a.get("available_on"):
        sql.append("""AND EXISTS (SELECT 1 FROM availability av WHERE av.tutor_profile_id = tp.tutor_profile_id
                      AND av.availability_status = 'open' AND av.available_date = :available_on
                      AND (av.available_date > :today OR av.start_time > :nowhm))""")
        p["available_on"] = a["available_on"][:10]
    elif a.get("available_only") == "1":
        sql.append("AND next_slot IS NOT NULL")

    me = current_user()
    if me:  # don't show yourself in your own search results
        sql.append("AND u.user_id <> :me")
        p["me"] = me["user_id"]

    sql.append("ORDER BY " + SORTS.get(a.get("sort"), SORTS["rating"]) + ", u.full_name LIMIT 60")
    results = rows(db.execute("\n".join(sql), p))

    # Attach subjects, languages and badge count to each result card.
    for t in results:
        pid = t["tutor_profile_id"]
        t["subjects"] = rows(db.execute(
            "SELECT s.subject_id, s.subject_code, s.subject_name FROM tutor_subjects ts "
            "JOIN subjects s ON s.subject_id = ts.subject_id WHERE ts.tutor_profile_id = ? "
            "AND s.subject_status = 'active' ORDER BY s.subject_code", (pid,)))
        t["languages"] = [r["language"] for r in db.execute(
            "SELECT language FROM tutor_languages WHERE tutor_profile_id = ? ORDER BY language", (pid,))]
        t["badge_count"] = db.execute("SELECT COUNT(*) FROM tutor_badges WHERE tutor_id = ?",
                                      (t["user_id"],)).fetchone()[0]
    return jsonify(results)


@bp.get("/tutors/<int:user_id>")
def profile(user_id):
    db = get_db()
    t = tutor_details(db, user_id)
    t["reviews"] = rows(db.execute("""
        SELECT r.review_id, r.rating, r.review_text, r.feedback_categories, r.created_at,
               u.full_name AS learner_name, s.subject_code
        FROM reviews r JOIN users u ON u.user_id = r.learner_id
        JOIN bookings b ON b.booking_id = r.booking_id JOIN subjects s ON s.subject_id = b.subject_id
        WHERE r.tutor_id = ? AND r.review_status = 'visible' ORDER BY r.created_at DESC LIMIT 30""",
        (user_id,)))
    return jsonify(t)


@bp.get("/tutors/<int:user_id>/availability")
def open_slots(user_id):
    db = get_db()
    today = local_now().strftime("%Y-%m-%d")
    nowhm = local_now().strftime("%H:%M")
    return jsonify(rows(db.execute("""
        SELECT a.availability_id, a.available_date, a.start_time, a.end_time
        FROM availability a JOIN tutor_profiles tp ON tp.tutor_profile_id = a.tutor_profile_id
        WHERE tp.user_id = ? AND a.availability_status = 'open'
          AND (a.available_date > ? OR (a.available_date = ? AND a.start_time > ?))
        ORDER BY a.available_date, a.start_time LIMIT 100""", (user_id, today, today, nowhm))))


@bp.get("/subjects")
def subjects():
    return jsonify(rows(get_db().execute("""
        SELECT s.subject_id, s.subject_code, s.subject_name, s.description,
               (SELECT COUNT(*) FROM tutor_subjects ts
                  JOIN tutor_profiles tp ON tp.tutor_profile_id = ts.tutor_profile_id
                  JOIN users u ON u.user_id = tp.user_id
                 WHERE ts.subject_id = s.subject_id AND tp.is_listed = 1
                   AND u.account_status = 'active' AND u.email_verified = 1) AS tutor_count
        FROM subjects s WHERE s.subject_status = 'active' ORDER BY s.subject_code""")))


@bp.get("/languages")
def languages():
    return jsonify([r[0] for r in get_db().execute(
        "SELECT DISTINCT language FROM tutor_languages ORDER BY language")])


@bp.get("/badges")
def badges():
    return jsonify(rows(get_db().execute(
        "SELECT badge_code, badge_name, badge_description, qualification_rule FROM badges ORDER BY badge_id")))
