"""
In-app notifications (Section 3.7.2) and simulated email.
"""
from flask import current_app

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


def send_email(db, to_email, subject, body):
    """The prototype doesn't send real email. It saves the message in the
    `outbox` table (readable at /mailbox.html in development) and prints it.
    To go live, replace this function body with a call to an SMTP server or
    an email API — nothing else in the app has to change."""
    db.execute("INSERT INTO outbox (to_email, subject, body) VALUES (?, ?, ?)",
               (to_email, subject, body))
    if not current_app.config.get("TESTING"):
        print(f"\n--- EMAIL to {to_email} ---\n{subject}\n\n{body}\n---------------------------\n")
