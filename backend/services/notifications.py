"""
In-app notifications (Section 3.7.2). Email lives in services/email.py.
"""
from ..db import rows


def notify(db, user_id, notification_type, text, link=None):
    db.execute(
        "INSERT INTO notifications (user_id, notification_type, notification_text, link) "
        "VALUES (?, ?, ?, ?)", (user_id, notification_type, text, link))


def notify_admins(db, notification_type, text, link=None):
    admins = rows(db.execute(
        "SELECT ur.user_id FROM user_roles ur JOIN roles r ON r.role_id = ur.role_id "
        "WHERE r.role_name = 'admin'"))
    for a in admins:
        notify(db, a["user_id"], notification_type, text, link)

