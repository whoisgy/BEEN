"""
Notifications list and read status (Section 3.7.2).
"""
from flask import Blueprint, jsonify

from ..db import get_db, rows
from ..security import current_user, login_required

bp = Blueprint("notifications", __name__, url_prefix="/api/notifications")


@bp.get("")
@login_required
def list_notifications():
    return jsonify(rows(get_db().execute(
        "SELECT * FROM notifications WHERE user_id = ? ORDER BY notification_id DESC LIMIT 100",
        (current_user()["user_id"],))))


@bp.post("/read-all")
@login_required
def read_all():
    get_db().execute("UPDATE notifications SET read_status = 1 WHERE user_id = ?", (current_user()["user_id"],))
    return jsonify(ok=True)


@bp.post("/<int:notification_id>/read")
@login_required
def read_one(notification_id):
    # `AND user_id = ?` — you can only mark YOUR notifications as read.
    get_db().execute("UPDATE notifications SET read_status = 1 WHERE notification_id = ? AND user_id = ?",
                     (notification_id, current_user()["user_id"]))
    return jsonify(ok=True)
