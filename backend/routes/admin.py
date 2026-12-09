"""
Administration (Sections 1.6.3 item 25-26, 3.3.3). Every endpoint here is
@role_required("admin"), and every change is written to admin_actions.
"""
import sqlite3
from collections import defaultdict
from datetime import timedelta

from flask import Blueprint, jsonify, request

from ..clock import local_now, stamp
from ..db import get_db, now, one, rows, transaction
from ..errors import bad_request, conflict, not_found
from ..security import current_user, log_admin_action, role_required
from ..services import credits
from ..services.badges import refresh_tutor_stats
from ..services.notifications import notify
from ..validation import body, choice, integer, text

bp = Blueprint("admin", __name__, url_prefix="/api/admin")


@bp.get("/overview")
@role_required("admin")
def overview():
    db = get_db()
    count = lambda sql, *p: db.execute(sql, p).fetchone()[0]
    stats = {
        "users": count("SELECT COUNT(*) FROM users"),
        "tutors": count("SELECT COUNT(*) FROM tutor_profiles"),
        "verified_users": count("SELECT COUNT(*) FROM users WHERE email_verified = 1"),
        "open_disputes": count("SELECT COUNT(*) FROM disputes WHERE dispute_status <> 'resolved'"),
        "open_reports": count("SELECT COUNT(*) FROM reports WHERE report_status = 'open'"),
        "credits_available": count("SELECT COALESCE(SUM(available_balance), 0) FROM credit_wallets"),
        "credits_reserved": count("SELECT COALESCE(SUM(reserved_balance), 0) FROM credit_wallets"),
        "credits_allocated": count("SELECT COALESCE(SUM(credit_amount), 0) FROM credit_transactions "
                                   "WHERE transaction_type = 'allocation'"),
    }
    by_status = {r["booking_status"]: r["n"] for r in rows(db.execute(
        "SELECT booking_status, COUNT(*) AS n FROM bookings GROUP BY booking_status"))}

    # Performance records (Section 3.10.2): average and 95th-percentile response time per endpoint.
    samples = defaultdict(list)
    errors = defaultdict(int)
    week_ago = stamp(local_now() - timedelta(days=7))
    for r in db.execute("SELECT method, path, status_code, duration_ms FROM request_log "
                        "WHERE created_at >= ?", (week_ago,)):
        key = f'{r["method"]} {r["path"]}'
        samples[key].append(r["duration_ms"])
        errors[key] += r["status_code"] >= 500
    perf = []
    for key, ms in samples.items():
        ms.sort()
        perf.append({"endpoint": key, "requests": len(ms), "avg_ms": round(sum(ms) / len(ms), 1),
                     "p95_ms": round(ms[min(len(ms) - 1, int(len(ms) * 0.95))], 1),
                     "server_errors": errors[key]})
    perf.sort(key=lambda p: -p["requests"])
    total = sum(p["requests"] for p in perf)
    return jsonify(stats=stats, bookings_by_status=by_status, performance=perf[:25],
                   error_rate=round(100 * sum(errors.values()) / total, 2) if total else 0, total_requests=total)


# ------------------------------------------------------------------ users
@bp.get("/users")
@role_required("admin")
def users():
    q = "%" + (request.args.get("q") or "").strip()[:80] + "%"
    result = rows(get_db().execute("""
        SELECT u.user_id, u.full_name, u.email, u.email_verified, u.account_status, u.created_at,
               w.available_balance, w.reserved_balance, tp.verification_status,
               (SELECT GROUP_CONCAT(r.role_name) FROM user_roles ur JOIN roles r ON r.role_id = ur.role_id
                 WHERE ur.user_id = u.user_id) AS roles
        FROM users u LEFT JOIN credit_wallets w ON w.user_id = u.user_id
        LEFT JOIN tutor_profiles tp ON tp.user_id = u.user_id
        WHERE u.full_name LIKE ? OR u.email LIKE ? ORDER BY u.user_id DESC LIMIT 200""", (q, q)))
    return jsonify(result)


@bp.post("/users/<int:user_id>/status")
@role_required("admin")
def set_user_status(user_id):
    data = body()
    status = choice(data, "status", "Status", ["active", "suspended"])
    reason = text(data, "reason", "Reason", max_len=300)
    admin = current_user()
    if user_id == admin["user_id"]:
        raise bad_request("You can't suspend your own account.")
    db = get_db()
    with transaction(db):
        if db.execute("UPDATE users SET account_status = ?, updated_at = ? WHERE user_id = ?",
                      (status, now(), user_id)).rowcount != 1:
            raise not_found("User not found.")
        log_admin_action(db, admin["user_id"], f"user_{status}", reason, user_id)
    return jsonify(ok=True)


@bp.post("/users/<int:user_id>/credits")
@role_required("admin")
def allocate_credits(user_id):
    """Section 1.6.4: credits are allocated to test accounts by an administrator."""
    data = body()
    amount = integer(data, "amount", "Amount", min_value=1, max_value=10000)
    note = text(data, "note", "Note", required=False, max_len=200) or "Allocated by administrator"
    db, admin = get_db(), current_user()
    with transaction(db):
        if not one(db.execute("SELECT 1 FROM users WHERE user_id = ?", (user_id,))):
            raise not_found("User not found.")
        credits.allocate(db, user_id, amount, note)
        notify(db, user_id, "credits", f"{amount} credits were added to your wallet.", "/wallet.html")
        log_admin_action(db, admin["user_id"], "credits_allocated", f"{amount} credits: {note}", user_id)
    return jsonify(ok=True)


@bp.post("/users/<int:user_id>/tutor-verification")
@role_required("admin")
def verify_tutor(user_id):
    status = choice(body(), "status", "Status", ["self_reported", "verified"])
    db, admin = get_db(), current_user()
    with transaction(db):
        if db.execute("UPDATE tutor_profiles SET verification_status = ? WHERE user_id = ?",
                      (status, user_id)).rowcount != 1:
            raise not_found("This user has no tutor profile.")
        log_admin_action(db, admin["user_id"], "tutor_verification", f"Set to {status}", user_id)
    return jsonify(ok=True)


# ------------------------------------------------------------------ subjects
@bp.get("/subjects")
@role_required("admin")
def all_subjects():
    return jsonify(rows(get_db().execute("""
        SELECT s.*, (SELECT COUNT(*) FROM tutor_subjects ts WHERE ts.subject_id = s.subject_id) AS tutor_count
        FROM subjects s ORDER BY s.subject_code""")))


def _subject_fields(data):
    return (text(data, "subject_name", "Subject name", max_len=120),
            text(data, "subject_code", "Subject code", max_len=20).upper(),
            text(data, "description", "Description", required=False, max_len=500),
            choice(data, "subject_status", "Status", ["active", "inactive"], required=False) or "active")


@bp.post("/subjects")
@role_required("admin")
def add_subject():
    fields = _subject_fields(body())
    db = get_db()
    with transaction(db):
        try:
            db.execute("INSERT INTO subjects (subject_name, subject_code, description, subject_status) "
                       "VALUES (?, ?, ?, ?)", fields)
        except sqlite3.IntegrityError:
            raise conflict("A subject with that code already exists.")
        log_admin_action(db, current_user()["user_id"], "subject_added", f"{fields[1]} {fields[0]}")
    return jsonify(ok=True), 201


@bp.put("/subjects/<int:subject_id>")
@role_required("admin")
def edit_subject(subject_id):
    fields = _subject_fields(body())
    db = get_db()
    with transaction(db):
        try:
            n = db.execute("UPDATE subjects SET subject_name = ?, subject_code = ?, description = ?, "
                           "subject_status = ? WHERE subject_id = ?", (*fields, subject_id)).rowcount
        except sqlite3.IntegrityError:
            raise conflict("A subject with that code already exists.")
        if n != 1:
            raise not_found("Subject not found.")
        log_admin_action(db, current_user()["user_id"], "subject_edited", f"{fields[1]} ({fields[3]})")
    return jsonify(ok=True)


# ------------------------------------------------------------------ disputes / reports / reviews
@bp.get("/disputes")
@role_required("admin")
def disputes():
    return jsonify(rows(get_db().execute("""
        SELECT d.dispute_id, d.booking_id, d.dispute_category, d.dispute_status, d.created_at, d.resolved_at,
               b.credit_amount, s.subject_code, lu.full_name AS learner_name, tu.full_name AS tutor_name
        FROM disputes d JOIN bookings b ON b.booking_id = d.booking_id
        JOIN subjects s ON s.subject_id = b.subject_id
        JOIN users lu ON lu.user_id = b.learner_id JOIN users tu ON tu.user_id = b.tutor_id
        ORDER BY d.dispute_status = 'resolved', d.dispute_id DESC""")))


@bp.get("/reports")
@role_required("admin")
def reports():
    return jsonify(rows(get_db().execute("""
        SELECT r.*, su.full_name AS submitted_by_name, ru.full_name AS reported_name,
               rv.review_text, rv.rating, rv.review_status
        FROM reports r JOIN users su ON su.user_id = r.submitted_by
        LEFT JOIN users ru ON ru.user_id = r.reported_user
        LEFT JOIN reviews rv ON rv.review_id = r.review_id
        ORDER BY r.report_status <> 'open', r.report_id DESC""")))


@bp.post("/reports/<int:report_id>")
@role_required("admin")
def handle_report(report_id):
    data = body()
    status = choice(data, "status", "Status", ["resolved", "dismissed"])
    note = text(data, "note", "Note", max_len=500)
    hide_review = bool(data.get("hide_review"))
    db, admin = get_db(), current_user()
    with transaction(db):
        r = one(db.execute("SELECT * FROM reports WHERE report_id = ?", (report_id,)))
        if not r:
            raise not_found("Report not found.")
        db.execute("UPDATE reports SET report_status = ?, resolution_note = ?, resolved_at = ? WHERE report_id = ?",
                   (status, note, now(), report_id))
        if hide_review and r["review_id"]:
            _set_review_status(db, r["review_id"], "hidden")
        notify(db, r["submitted_by"], "report", f"Your report #{report_id} was {status}: {note}")
        log_admin_action(db, admin["user_id"], f"report_{status}", f"Report #{report_id}: {note}", r["reported_user"])
    return jsonify(ok=True)


def _set_review_status(db, review_id, status):
    r = one(db.execute("SELECT tutor_id FROM reviews WHERE review_id = ?", (review_id,)))
    if not r:
        raise not_found("Review not found.")
    db.execute("UPDATE reviews SET review_status = ? WHERE review_id = ?", (status, review_id))
    refresh_tutor_stats(db, r["tutor_id"])    # hidden reviews don't count towards the average


@bp.get("/reviews")
@role_required("admin")
def reviews():
    return jsonify(rows(get_db().execute("""
        SELECT r.review_id, r.rating, r.review_text, r.review_status, r.created_at,
               lu.full_name AS learner_name, tu.full_name AS tutor_name
        FROM reviews r JOIN users lu ON lu.user_id = r.learner_id JOIN users tu ON tu.user_id = r.tutor_id
        ORDER BY r.review_id DESC LIMIT 200""")))


@bp.post("/reviews/<int:review_id>/status")
@role_required("admin")
def review_status(review_id):
    status = choice(body(), "status", "Status", ["visible", "hidden"])
    db = get_db()
    with transaction(db):
        _set_review_status(db, review_id, status)
        log_admin_action(db, current_user()["user_id"], f"review_{status}", f"Review #{review_id}")
    return jsonify(ok=True)


@bp.get("/actions")
@role_required("admin")
def actions():
    return jsonify(rows(get_db().execute("""
        SELECT a.*, au.full_name AS admin_name, tu.full_name AS target_name
        FROM admin_actions a JOIN users au ON au.user_id = a.administrator_id
        LEFT JOIN users tu ON tu.user_id = a.target_user_id
        ORDER BY a.action_id DESC LIMIT 200""")))
