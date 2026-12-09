"""
Accounts: register, verify email, log in/out, reset password (Section 3.3).
"""
import secrets
from datetime import timedelta

from flask import Blueprint, current_app, jsonify, request, session
from werkzeug.security import check_password_hash, generate_password_hash

from ..clock import local_now, stamp
from ..db import get_db, now, one, rows, transaction
from ..errors import ApiError, bad_request, conflict, forbidden
from ..security import current_user, login_required
from ..services.credits import allocate, ensure_wallet
from ..services.email import send_email
from ..services.notifications import notify
from ..validation import body, choice, email, password, text

bp = Blueprint("auth", __name__, url_prefix="/api/auth")

# Brute-force protection: at most 5 failed logins per email per 10 minutes.
# Counted in the database (login_failures), so it works even when each
# request runs on a different server, as on Vercel.
MAX_FAILS, WINDOW_MINUTES = 5, 10


def _too_many_failures(db, addr):
    since = stamp(local_now() - timedelta(minutes=WINDOW_MINUTES))
    n = db.execute("SELECT COUNT(*) FROM login_failures WHERE email = ? AND created_at > ?",
                   (addr, since)).fetchone()[0]
    return n >= MAX_FAILS


def _site_url():
    """Public address for links in emails: BEEN_APP_URL if set, else this request's address."""
    return current_app.config["APP_URL"] or request.host_url.rstrip("/")


def _issue_token(db, user_id, purpose, minutes):
    token = secrets.token_urlsafe(32)          # unguessable, URL-safe random string
    expires = (local_now() + timedelta(minutes=minutes)).strftime("%Y-%m-%d %H:%M:%S")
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


def _email_verification(db, user, token):
    """Send the verification email. Call AFTER the transaction has committed."""
    return send_email(db, user["email"], "Verify your BEEN account",
                      f"Hi {user['full_name']},\n\nConfirm your email address to start using BEEN:\n\n"
                      f"{_site_url()}/verify.html?token={token}\n\n"
                      "This link works once and expires in 24 hours. "
                      "If you didn't sign up for BEEN, you can ignore this email.")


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
        token = _issue_token(db, uid, "verify", minutes=60 * 24)
        notify(db, uid, "welcome", "Welcome to BEEN. Verify your email to start booking.", "/dashboard.html")

    # The account is saved. Now send the email (outside the transaction).
    sent = _email_verification(db, {"user_id": uid, "full_name": full_name, "email": addr}, token)

    session.clear()                # fresh session: defends against session fixation
    session["user_id"] = uid
    session.permanent = True
    return jsonify(ok=True, user_id=uid, email_sent=sent), 201


@bp.post("/login")
def login():
    data = body()
    addr = (data.get("email") or "").strip().lower()
    pw = data.get("password") or ""
    db = get_db()
    if _too_many_failures(db, addr):
        raise ApiError(429, "Too many failed attempts. Wait 10 minutes and try again.")

    user = one(db.execute("SELECT * FROM users WHERE email = ?", (addr,)))
    # Same message whether the email or the password was wrong, so attackers
    # can't use this form to find out who has an account.
    if not user or not check_password_hash(user["password_hash"], pw):
        db.execute("INSERT INTO login_failures (email, created_at) VALUES (?, ?)", (addr, now()))
        raise ApiError(401, "Email or password is incorrect.")
    if user["account_status"] != "active":
        raise forbidden("This account is suspended. Contact the BEEN team.")

    db.execute("DELETE FROM login_failures WHERE email = ?", (addr,))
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
    token = _issue_token(db, user["user_id"], "verify", minutes=60 * 24)
    if not _email_verification(db, user, token):
        raise ApiError(502, "We couldn't send the email just now. Try again in a minute.")
    return jsonify(ok=True, message="We sent a new verification link.")


@bp.post("/forgot")
def forgot():
    addr = (body().get("email") or "").strip().lower()
    db = get_db()
    user = one(db.execute("SELECT * FROM users WHERE email = ? AND account_status = 'active'", (addr,)))
    if user:
        token = _issue_token(db, user["user_id"], "reset", minutes=30)
        send_email(db, addr, "Reset your BEEN password",
                   f"Hi {user['full_name']},\n\nSet a new password here:\n\n"
                   f"{_site_url()}/reset.html?token={token}\n\n"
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


# Development only: read the stored emails. Off on Vercel unless BEEN_DEV_MAILBOX=1.
@bp.get("/dev-outbox")
def dev_outbox():
    if not current_app.config["DEV_MAILBOX"]:
        raise forbidden("The development mailbox is turned off.")
    return jsonify(rows(get_db().execute("SELECT * FROM outbox ORDER BY email_id DESC LIMIT 50")))
