"""
Accounts: register, verify email, log in/out, reset password (Section 3.3).
"""
import secrets
import time
from collections import defaultdict, deque
from datetime import datetime, timedelta

from flask import Blueprint, current_app, jsonify, request, session
from werkzeug.security import check_password_hash, generate_password_hash

from ..db import get_db, now, one, rows, transaction
from ..errors import ApiError, bad_request, conflict, forbidden
from ..security import current_user, login_required
from ..services.credits import allocate, ensure_wallet
from ..services.notifications import notify, send_email
from ..validation import body, choice, email, password, text

bp = Blueprint("auth", __name__, url_prefix="/api/auth")

# Brute-force protection: at most 5 failed logins per email per 10 minutes.
# (Kept in memory — fine for one server; a real deployment would use Redis.)
_failed_logins = defaultdict(deque)
MAX_FAILS, WINDOW_SECONDS = 5, 600


def _too_many_failures(key):
    q = _failed_logins[key]
    while q and q[0] < time.time() - WINDOW_SECONDS:
        q.popleft()
    return len(q) >= MAX_FAILS


def _issue_token(db, user_id, purpose, minutes):
    token = secrets.token_urlsafe(32)          # unguessable, URL-safe random string
    expires = (datetime.now() + timedelta(minutes=minutes)).strftime("%Y-%m-%d %H:%M:%S")
    db.execute("INSERT INTO email_tokens (user_id, token, purpose, expires_at) VALUES (?, ?, ?, ?)",
               (user_id, token, purpose, expires))
    return token


def _use_token(db, token, purpose):
    """Return the token row if it's valid, and mark it used so it only works once."""
    row = one(db.execute(
        "SELECT * FROM email_tokens WHERE token = ? AND purpose = ? AND used_at IS NULL AND expires_at > ?",
        (token or "", purpose, now())))
    if not row:
        raise bad_request("This link is invalid or has expired. Request a new one.")
    db.execute("UPDATE email_tokens SET used_at = ? WHERE token_id = ?", (now(), row["token_id"]))
    return row


def _send_verification(db, user):
    token = _issue_token(db, user["user_id"], "verify", minutes=60 * 24)
    url = f"{request.host_url}verify.html?token={token}"
    send_email(db, user["email"], "Verify your BEEN account",
               f"Hi {user['full_name']},\n\nConfirm your email address to start using BEEN:\n{url}\n\n"
               "This link works once and expires in 24 hours.")


@bp.post("/register")
def register():
    data = body()
    full_name = text(data, "full_name", "Full name", max_len=100, min_len=2)
    addr = email(data)
    pw = password(data)
    role = choice(data, "role", "Account type", ["learner", "tutor"])

    domains = current_app.config["ALLOWED_EMAIL_DOMAINS"]
    if domains and addr.split("@")[1] not in domains:
        raise bad_request(f"Use your university email ({', '.join('@' + d for d in domains)}).")

    db = get_db()
    with transaction(db):
        if one(db.execute("SELECT 1 FROM users WHERE email = ?", (addr,))):
            raise conflict("An account with this email already exists. Log in instead.")
        # Passwords are never stored. We store a salted, slow hash (scrypt).
        cur = db.execute("INSERT INTO users (full_name, email, password_hash) VALUES (?, ?, ?)",
                         (full_name, addr, generate_password_hash(pw)))
        uid = cur.lastrowid
        db.execute("INSERT INTO user_roles (user_id, role_id) VALUES (?, 1)", (uid,))      # learner
        if role == "tutor":
            db.execute("INSERT INTO user_roles (user_id, role_id) VALUES (?, 2)", (uid,))  # + tutor
        ensure_wallet(db, uid)
        if current_app.config["STARTING_CREDITS"] > 0:
            allocate(db, uid, current_app.config["STARTING_CREDITS"], "Starting credits")
        user = {"user_id": uid, "full_name": full_name, "email": addr}
        _send_verification(db, user)
        notify(db, uid, "welcome", "Welcome to BEEN. Verify your email to start booking.", "/dashboard.html")

    session.clear()                # fresh session: defends against session fixation
    session["user_id"] = uid
    session.permanent = True
    return jsonify(ok=True, user_id=uid), 201


@bp.post("/login")
def login():
    data = body()
    addr = (data.get("email") or "").strip().lower()
    pw = data.get("password") or ""
    if _too_many_failures(addr):
        raise ApiError(429, "Too many failed attempts. Wait 10 minutes and try again.")

    db = get_db()
    user = one(db.execute("SELECT * FROM users WHERE email = ?", (addr,)))
    # Same message whether the email or the password was wrong, so attackers
    # can't use this form to find out who has an account.
    if not user or not check_password_hash(user["password_hash"], pw):
        _failed_logins[addr].append(time.time())
        raise ApiError(401, "Email or password is incorrect.")
    if user["account_status"] != "active":
        raise forbidden("This account is suspended. Contact the BEEN team.")

    _failed_logins.pop(addr, None)
    session.clear()
    session["user_id"] = user["user_id"]
    session.permanent = True
    return jsonify(ok=True)


@bp.post("/logout")
def logout():
    session.clear()
    return jsonify(ok=True)


@bp.post("/verify")
def verify():
    db = get_db()
    with transaction(db):
        row = _use_token(db, body().get("token"), "verify")
        db.execute("UPDATE users SET email_verified = 1, updated_at = ? WHERE user_id = ?",
                   (now(), row["user_id"]))
    return jsonify(ok=True)


@bp.post("/resend-verification")
@login_required
def resend_verification():
    user = current_user()
    if user["email_verified"]:
        return jsonify(ok=True, message="Your email is already verified.")
    db = get_db()
    with transaction(db):
        _send_verification(db, user)
    return jsonify(ok=True, message="We sent a new verification link.")


@bp.post("/forgot")
def forgot():
    addr = (body().get("email") or "").strip().lower()
    db = get_db()
    user = one(db.execute("SELECT * FROM users WHERE email = ? AND account_status = 'active'", (addr,)))
    if user:
        with transaction(db):
            token = _issue_token(db, user["user_id"], "reset", minutes=30)
            send_email(db, addr, "Reset your BEEN password",
                       f"Hi {user['full_name']},\n\nSet a new password here:\n"
                       f"{request.host_url}reset.html?token={token}\n\n"
                       "This link works once and expires in 30 minutes. If you didn't ask for it, ignore this email.")
    # Always the same answer, so this can't be used to discover accounts.
    return jsonify(ok=True, message="If that email has an account, a reset link is on its way.")


@bp.post("/reset")
def reset():
    data = body()
    pw = password(data)
    db = get_db()
    with transaction(db):
        row = _use_token(db, data.get("token"), "reset")
        db.execute("UPDATE users SET password_hash = ?, updated_at = ? WHERE user_id = ?",
                   (generate_password_hash(pw), now(), row["user_id"]))
    session.clear()
    return jsonify(ok=True)


@bp.post("/change-password")
@login_required
def change_password():
    data = body()
    user = current_user()
    if not check_password_hash(user["password_hash"], data.get("current_password") or ""):
        raise bad_request("Your current password is incorrect.")
    pw = password(data, "new_password")
    get_db().execute("UPDATE users SET password_hash = ?, updated_at = ? WHERE user_id = ?",
                     (generate_password_hash(pw), now(), user["user_id"]))
    return jsonify(ok=True)


# Development only: read the simulated emails.
@bp.get("/dev-outbox")
def dev_outbox():
    if not current_app.config["DEV_MAILBOX"]:
        raise forbidden("The development mailbox is turned off.")
    return jsonify(rows(get_db().execute("SELECT * FROM outbox ORDER BY email_id DESC LIMIT 50")))
