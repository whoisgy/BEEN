"""
The app's clock.

Your laptop is set to Malaysia time, but servers (including Vercel) run on
UTC, eight hours behind. If the code used the server's clock, a session at
2pm would look like it started at 6am, and "cancel 24 hours before" would be
off by eight hours.

So every part of BEEN asks THIS module for the time, and it always answers
in the platform's own time zone (Asia/Kuala_Lumpur unless BEEN_TIMEZONE says
otherwise). The database defaults in schema.sql use the same offset (+8 hours;
Malaysia has no daylight saving, so the offset never changes).
"""
import os
from datetime import datetime
from zoneinfo import ZoneInfo

TIMEZONE = ZoneInfo(os.environ.get("BEEN_TIMEZONE", "Asia/Kuala_Lumpur"))


def local_now():
    """Current time in the platform's time zone, without tzinfo attached
    (so it compares cleanly with the plain date/time strings in the database)."""
    return datetime.now(TIMEZONE).replace(tzinfo=None)


def local_today():
    return local_now().date()


def stamp(dt=None):
    """'YYYY-MM-DD HH:MM:SS' — the timestamp format used in every table."""
    return (dt or local_now()).strftime("%Y-%m-%d %H:%M:%S")
