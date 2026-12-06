"""
Input validation — never trust what the browser sends.

The frontend also checks forms, but a user can bypass the frontend
entirely (with curl, or the browser dev tools). So every rule that matters
is checked again here, on the server.
"""
import re
from datetime import date, datetime

from flask import request

from .errors import bad_request

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
TIME_RE = re.compile(r"^([01]\d|2[0-3]):[0-5]\d$")


def body():
    """The JSON body of the request, or {} if there isn't one."""
    data = request.get_json(silent=True)
    if data is None:
        return {}
    if not isinstance(data, dict):
        raise bad_request("Send a JSON object.")
    return data


def text(data, field, label, required=True, max_len=500, min_len=1):
    value = data.get(field)
    if value is None or (isinstance(value, str) and value.strip() == ""):
        if required:
            raise bad_request(f"{label} is required.")
        return None
    if not isinstance(value, str):
        raise bad_request(f"{label} must be text.")
    value = value.strip()
    if len(value) < min_len:
        raise bad_request(f"{label} must be at least {min_len} characters.")
    if len(value) > max_len:
        raise bad_request(f"{label} must be {max_len} characters or fewer.")
    return value


def integer(data, field, label, required=True, min_value=None, max_value=None):
    value = data.get(field)
    if value is None or value == "":
        if required:
            raise bad_request(f"{label} is required.")
        return None
    try:
        value = int(value)
    except (TypeError, ValueError):
        raise bad_request(f"{label} must be a whole number.")
    if min_value is not None and value < min_value:
        raise bad_request(f"{label} must be at least {min_value}.")
    if max_value is not None and value > max_value:
        raise bad_request(f"{label} must be at most {max_value}.")
    return value


def choice(data, field, label, options, required=True):
    value = data.get(field)
    if value in (None, ""):
        if required:
            raise bad_request(f"{label} is required.")
        return None
    if value not in options:
        raise bad_request(f"{label} must be one of: {', '.join(options)}.")
    return value


def email(data, field="email"):
    value = text(data, field, "Email", max_len=254).lower()
    if not EMAIL_RE.match(value):
        raise bad_request("Enter a valid email address.")
    return value


def password(data, field="password"):
    value = data.get(field)
    if not isinstance(value, str) or len(value) < 8:
        raise bad_request("Password must be at least 8 characters.")
    if len(value) > 128:
        raise bad_request("Password must be 128 characters or fewer.")
    if not (re.search(r"[A-Za-z]", value) and re.search(r"\d", value)):
        raise bad_request("Password must contain at least one letter and one number.")
    return value


def iso_date(value, label="Date"):
    try:
        return date.fromisoformat(str(value)).isoformat()
    except ValueError:
        raise bad_request(f"{label} must be in YYYY-MM-DD format.")


def hhmm(value, label="Time"):
    if not isinstance(value, str) or not TIME_RE.match(value):
        raise bad_request(f"{label} must be in HH:MM format.")
    return value


def string_list(data, field, label, max_items=20, max_len=60):
    values = data.get(field) or []
    if not isinstance(values, list):
        raise bad_request(f"{label} must be a list.")
    cleaned = []
    for v in values[:max_items]:
        if not isinstance(v, str):
            raise bad_request(f"{label} must contain text only.")
        v = v.strip()
        if v and len(v) <= max_len and v.lower() not in (c.lower() for c in cleaned):
            cleaned.append(v)
    return cleaned


def session_start(booking_or_slot, date_key="session_date", time_key="start_time"):
    return datetime.strptime(f"{booking_or_slot[date_key]} {booking_or_slot[time_key]}", "%Y-%m-%d %H:%M")


def minutes_between(start, end):
    s = datetime.strptime(start, "%H:%M")
    e = datetime.strptime(end, "%H:%M")
    return int((e - s).total_seconds() // 60)
