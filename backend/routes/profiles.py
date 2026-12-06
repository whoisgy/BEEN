"""
"My account": learner profile, tutor profile, profile picture (Sections 3.3.1, 3.3.2).
"""
import os
import secrets

from flask import Blueprint, current_app, jsonify, request

from ..db import get_db, now, one, rows, transaction
from ..errors import bad_request, forbidden
from ..security import current_user, has_role, login_required, verified_required
from ..services.credits import get_wallet
from ..validation import body, choice, integer, string_list, text
from .tutors import tutor_details

bp = Blueprint("profiles", __name__, url_prefix="/api/me")

IMAGE_SIGNATURES = {b"\x89PNG": "png", b"\xff\xd8\xff": "jpg"}


def _public_user(u):
    """Never send password_hash to the browser."""
    keys = ("user_id", "full_name", "email", "email_verified", "profile_image", "programme",
            "year_of_study", "preferred_language", "biography", "account_status", "created_at", "roles")
    return {k: u.get(k) for k in keys}


@bp.get("")
def me():
    user = current_user()
    if not user:
        return jsonify(user=None)
    db = get_db()
    data = _public_user(user)
    data["wallet"] = get_wallet(db, user["user_id"])
    data["tutor"] = None
    if one(db.execute("SELECT 1 FROM tutor_profiles WHERE user_id = ?", (user["user_id"],))):
        data["tutor"] = tutor_details(db, user["user_id"], include_unlisted=True)
    return jsonify(user=data)


@bp.get("/summary")
@login_required
def summary():
    """Small, cheap request the navigation bar polls for unread counts."""
    db, uid = get_db(), current_user()["user_id"]
    n = db.execute("SELECT COUNT(*) FROM notifications WHERE user_id = ? AND read_status = 0", (uid,)).fetchone()[0]
    m = db.execute("SELECT COUNT(*) FROM messages WHERE receiver_id = ? AND read_status = 0", (uid,)).fetchone()[0]
    return jsonify(unread_notifications=n, unread_messages=m)


@bp.put("")
@login_required
def update_me():
    data = body()
    user = current_user()
    fields = {
        "full_name": text(data, "full_name", "Full name", max_len=100, min_len=2),
        "programme": text(data, "programme", "Programme", required=False, max_len=120),
        "year_of_study": integer(data, "year_of_study", "Year of study", required=False, min_value=1, max_value=8),
        "preferred_language": text(data, "preferred_language", "Preferred language", required=False, max_len=40),
        "biography": text(data, "biography", "About you", required=False, max_len=600),
    }
    get_db().execute(
        "UPDATE users SET full_name = ?, programme = ?, year_of_study = ?, preferred_language = ?, "
        "biography = ?, updated_at = ? WHERE user_id = ?",
        (*fields.values(), now(), user["user_id"]))
    return jsonify(ok=True)


@bp.post("/avatar")
@login_required
def upload_avatar():
    f = request.files.get("image")
    if not f:
        raise bad_request("Choose an image to upload.")
    head = f.stream.read(8)
    f.stream.seek(0)
    ext = next((e for sig, e in IMAGE_SIGNATURES.items() if head.startswith(sig)), None)
    # Check the file's actual bytes, not its name: renaming virus.exe to cat.png doesn't fool this.
    if not ext:
        raise bad_request("Upload a PNG or JPEG image.")
    uid = current_user()["user_id"]
    name = f"u{uid}_{secrets.token_hex(6)}.{ext}"     # our own random name, never the user's filename
    f.save(os.path.join(current_app.config["UPLOAD_FOLDER"], name))
    get_db().execute("UPDATE users SET profile_image = ?, updated_at = ? WHERE user_id = ?",
                     (f"/uploads/{name}", now(), uid))
    return jsonify(ok=True, profile_image=f"/uploads/{name}")


@bp.put("/tutor")
@verified_required
def save_tutor_profile():
    """Create or update the tutor profile. Also how a learner becomes a tutor."""
    data = body()
    user = current_user()
    bio = text(data, "biography", "Tutor introduction", max_len=1000, min_len=20)
    experience = text(data, "experience", "Experience", required=False, max_len=600)
    rate = integer(data, "credit_rate", "Credit rate", min_value=1, max_value=500)
    listed = 1 if data.get("is_listed", True) else 0
    skills = string_list(data, "skills", "Skills")
    languages = string_list(data, "languages", "Languages", max_items=8, max_len=40)
    subj = data.get("subjects") or []
    if not isinstance(subj, list) or not subj:
        raise bad_request("Add at least one subject you can tutor.")
    if not languages:
        raise bad_request("Add at least one language you tutor in.")

    db = get_db()
    with transaction(db):
        valid_ids = {r["subject_id"] for r in rows(db.execute(
            "SELECT subject_id FROM subjects WHERE subject_status = 'active'"))}
        clean_subjects = {}
        for s in subj[:15]:
            sid = integer(s, "subject_id", "Subject")
            if sid not in valid_ids:
                raise bad_request("One of the subjects isn't available.")
            clean_subjects[sid] = choice(s, "skill_level", "Skill level", ["good", "strong", "expert"])

        existing = one(db.execute("SELECT tutor_profile_id FROM tutor_profiles WHERE user_id = ?",
                                  (user["user_id"],)))
        if existing:
            pid = existing["tutor_profile_id"]
            db.execute("UPDATE tutor_profiles SET biography = ?, experience = ?, credit_rate = ?, is_listed = ?, "
                       "updated_at = ? WHERE tutor_profile_id = ?", (bio, experience, rate, listed, now(), pid))
        else:
            pid = db.execute("INSERT INTO tutor_profiles (user_id, biography, experience, credit_rate, is_listed) "
                             "VALUES (?, ?, ?, ?, ?)", (user["user_id"], bio, experience, rate, listed)).lastrowid
            db.execute("INSERT OR IGNORE INTO user_roles (user_id, role_id) VALUES (?, 2)", (user["user_id"],))

        # Replace the lists: delete the old rows, insert the new ones.
        db.execute("DELETE FROM tutor_subjects WHERE tutor_profile_id = ?", (pid,))
        db.executemany("INSERT INTO tutor_subjects (tutor_profile_id, subject_id, skill_level) VALUES (?, ?, ?)",
                       [(pid, sid, lvl) for sid, lvl in clean_subjects.items()])
        db.execute("DELETE FROM tutor_skills WHERE tutor_profile_id = ?", (pid,))
        db.executemany("INSERT INTO tutor_skills (tutor_profile_id, skill) VALUES (?, ?)",
                       [(pid, s) for s in skills])
        db.execute("DELETE FROM tutor_languages WHERE tutor_profile_id = ?", (pid,))
        db.executemany("INSERT INTO tutor_languages (tutor_profile_id, language) VALUES (?, ?)",
                       [(pid, lang) for lang in languages])
    return jsonify(ok=True)
