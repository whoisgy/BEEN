"""
Authentication (who are you?) and authorisation (what may you do?).

How login works
---------------
After a correct password, we store the user's id in Flask's `session`.
Flask puts the session in a cookie that is *signed* with SECRET_KEY, so the
browser can carry it but cannot change it. Every later request sends the
cookie back, and `current_user()` looks the user up again.

Role-based access control (Section 3.3.3)
-----------------------------------------
Route functions are wrapped in decorators:

    @login_required             — any logged-in, active user
    @verified_required          — ... whose email is verified
    @role_required("admin")     — ... who holds the given role
"""
from functools import wraps

from flask import g, session

from .db import get_db, one
from .errors import forbidden, unauthorised


def current_user():
    """The logged-in user as a dict (with a `roles` list), or None. Cached per request."""
    if "user" in g:
        return g.user
    user = None
    uid = session.get("user_id")
    if uid is not None:
        db = get_db()
        user = one(db.execute("SELECT * FROM users WHERE user_id = ?", (uid,)))
        if user:
            user["roles"] = [r["role_name"] for r in db.execute(
                "SELECT r.role_name FROM user_roles ur JOIN roles r ON r.role_id = ur.role_id "
                "WHERE ur.user_id = ?", (uid,))]
            # A suspended user is logged out on their next request.
            if user["account_status"] != "active":
                session.clear()
                user = None
    g.user = user
    return user


def has_role(user, role):
    return user is not None and role in user["roles"]


def login_required(view):
    @wraps(view)
    def wrapper(*args, **kwargs):
        if current_user() is None:
            raise unauthorised()
        return view(*args, **kwargs)
    return wrapper


def verified_required(view):
    """Unverified accounts have limited access (Section 3.3)."""
    @wraps(view)
    def wrapper(*args, **kwargs):
        user = current_user()
        if user is None:
            raise unauthorised()
        if not user["email_verified"]:
            raise forbidden("Verify your email address first. Check your inbox for the link.")
        return view(*args, **kwargs)
    return wrapper


def role_required(role):
    def decorator(view):
        @wraps(view)
        def wrapper(*args, **kwargs):
            user = current_user()
            if user is None:
                raise unauthorised()
            if not has_role(user, role):
                raise forbidden()
            return view(*args, **kwargs)
        return wrapper
    return decorator


def log_admin_action(db, admin_id, action_type, description, target_user_id=None):
    """Every admin decision is recorded in admin_actions, for accountability."""
    db.execute(
        "INSERT INTO admin_actions (administrator_id, target_user_id, action_type, description) "
        "VALUES (?, ?, ?, ?)", (admin_id, target_user_id, action_type, description))
