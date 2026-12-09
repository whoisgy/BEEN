r"""
Booking workflow — the business rules of Section 3.5, 3.6.2 and 3.6.3.

A booking moves through states like a board game piece. It can only move
along the arrows listed in TRANSITIONS; anything else is refused. This is
what stops, e.g., a completed booking going back to pending (Section 3.2.2).

    pending ──accept──> accepted ──confirm (credits reserved)──> confirmed ──complete──> completed
       │  \                │                                       │   \
       │   propose──> change_proposed ──learner accepts──> accepted │    dispute──> disputed ──admin──> resolved
       │                   │                                       │
       └──reject/cancel────┴──────── cancel ───────────────────────┴──cancel (refund or fee)──> cancelled

The route files (routes/bookings.py) only deal with HTTP. Every rule lives
here, so it can be read — and tested — in one place.
"""
import math
import sqlite3
from datetime import datetime, timedelta

from flask import current_app
from ..clock import local_now

from ..db import now, one, rows, transaction
from ..errors import bad_request, conflict, forbidden, not_found
from ..validation import minutes_between, session_start
from . import credits
from .badges import refresh_tutor_stats
from .notifications import notify

TRANSITIONS = {
    "pending":         {"accepted", "rejected", "change_proposed", "cancelled"},
    "change_proposed": {"accepted", "rejected", "cancelled"},
    "accepted":        {"confirmed", "rejected", "cancelled"},
    "confirmed":       {"completed", "cancelled", "disputed"},
    "disputed":        {"resolved"},
    "rejected": set(), "cancelled": set(), "completed": set(), "resolved": set(),
}

OPEN_REQUEST_STATES = ("pending", "change_proposed", "accepted")


# ---------------------------------------------------------------- helpers
def load(db, booking_id):
    b = one(db.execute("""
        SELECT b.*, s.subject_name, s.subject_code,
               lu.full_name AS learner_name, tu.full_name AS tutor_name
        FROM bookings b
        JOIN subjects s ON s.subject_id = b.subject_id
        JOIN users lu ON lu.user_id = b.learner_id
        JOIN users tu ON tu.user_id = b.tutor_id
        WHERE b.booking_id = ?""", (booking_id,)))
    if not b:
        raise not_found("Booking not found.")
    return b


def credits_for(rate_per_hour, minutes):
    """Rate is per hour; round up so a tutor is never paid a fraction of a credit less."""
    return max(1, math.ceil(rate_per_hour * minutes / 60))


def label(b):
    return f'{b["subject_code"]} on {b["session_date"]} at {b["start_time"]}'


def link(b):
    return f'/booking.html?id={b["booking_id"]}'


def set_status(db, b, new_status, note=None):
    """The only place a booking's status changes.

    `WHERE booking_status = ?` (the status we *read*) means: if another request
    changed the booking in the meantime, zero rows update and we refuse,
    instead of silently overwriting their change ("optimistic locking").
    """
    old = b["booking_status"]
    if new_status not in TRANSITIONS[old]:
        raise conflict(f"A {old.replace('_', ' ')} booking can't be changed to {new_status.replace('_', ' ')}.")
    cur = db.execute(
        "UPDATE bookings SET booking_status = ?, status_note = COALESCE(?, status_note), updated_at = ? "
        "WHERE booking_id = ? AND booking_status = ?",
        (new_status, note, now(), b["booking_id"], old))
    if cur.rowcount != 1:
        raise conflict("This booking was just changed by someone else. Refresh the page and try again.")
    b["booking_status"] = new_status


def _require_learner(user, b):
    if user["user_id"] != b["learner_id"]:
        raise forbidden("Only the learner on this booking can do that.")


def _require_tutor(user, b):
    if user["user_id"] != b["tutor_id"]:
        raise forbidden("Only the tutor on this booking can do that.")


def _open_slot(db, availability_id, tutor_user_id=None):
    slot = one(db.execute("""
        SELECT a.*, tp.user_id AS tutor_user_id, tp.credit_rate, tp.is_listed,
               u.account_status, u.full_name AS tutor_name
        FROM availability a
        JOIN tutor_profiles tp ON tp.tutor_profile_id = a.tutor_profile_id
        JOIN users u ON u.user_id = tp.user_id
        WHERE a.availability_id = ?""", (availability_id,)))
    if not slot or (tutor_user_id is not None and slot["tutor_user_id"] != tutor_user_id):
        raise not_found("That time slot doesn't exist.")
    if slot["availability_status"] != "open":
        raise conflict("That time slot is no longer available.")
    if session_start(slot, "available_date", "start_time") <= local_now():
        raise conflict("That time slot has already started.")
    return slot


# ---------------------------------------------------------------- 1. request
def create_request(db, learner, availability_id, subject_id, learning_request,
                   session_method, session_location=None):
    with transaction(db):
        slot = _open_slot(db, availability_id)
        tutor_id = slot["tutor_user_id"]
        if tutor_id == learner["user_id"]:
            raise bad_request("You can't book yourself.")
        if slot["account_status"] != "active" or not slot["is_listed"]:
            raise conflict("This tutor isn't taking bookings right now.")
        teaches = one(db.execute("""
            SELECT s.subject_code FROM tutor_subjects ts
            JOIN tutor_profiles tp ON tp.tutor_profile_id = ts.tutor_profile_id
            JOIN subjects s ON s.subject_id = ts.subject_id
            WHERE tp.user_id = ? AND ts.subject_id = ? AND s.subject_status = 'active'""",
            (tutor_id, subject_id)))
        if not teaches:
            raise bad_request("This tutor doesn't offer that subject.")

        minutes = minutes_between(slot["start_time"], slot["end_time"])
        amount = credits_for(slot["credit_rate"], minutes)
        try:
            cur = db.execute("""
                INSERT INTO bookings (learner_id, tutor_id, subject_id, availability_id, learning_request,
                    session_date, start_time, duration_minutes, session_method, session_location, credit_amount)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (learner["user_id"], tutor_id, subject_id, availability_id, learning_request,
                 slot["available_date"], slot["start_time"], minutes, session_method,
                 session_location, amount))
        except sqlite3.IntegrityError:  # blocked by ux_one_open_request_per_learner_slot
            raise conflict("You already have a request for this time slot.")
        b = load(db, cur.lastrowid)
        notify(db, tutor_id, "booking_request",
               f'{learner["full_name"]} requested a session: {label(b)}.', link(b))
    return b


# ---------------------------------------------------------------- 2. tutor responds
def accept(db, tutor, booking_id):
    with transaction(db):
        b = load(db, booking_id)
        _require_tutor(tutor, b)
        if b["booking_status"] != "pending":
            raise conflict("Only pending requests can be accepted.")
        set_status(db, b, "accepted", "Accepted by tutor. Waiting for the learner to confirm.")
        notify(db, b["learner_id"], "booking_accepted",
               f'{b["tutor_name"]} accepted your request for {label(b)}. Confirm it to reserve your credits.',
               link(b))
    return b


def reject(db, tutor, booking_id, reason=None):
    with transaction(db):
        b = load(db, booking_id)
        _require_tutor(tutor, b)
        if b["booking_status"] not in ("pending", "change_proposed"):
            raise conflict("Only requests that haven't been accepted can be declined.")
        set_status(db, b, "rejected", reason or "Declined by tutor.")
        notify(db, b["learner_id"], "booking_rejected",
               f'{b["tutor_name"]} declined your request for {label(b)}.', link(b))
    return b


def propose_change(db, tutor, booking_id, new_availability_id):
    with transaction(db):
        b = load(db, booking_id)
        _require_tutor(tutor, b)
        if b["booking_status"] != "pending":
            raise conflict("You can only propose a new time for a pending request.")
        slot = _open_slot(db, new_availability_id, tutor_user_id=tutor["user_id"])
        if slot["availability_id"] == b["availability_id"]:
            raise bad_request("Pick a different time slot.")
        db.execute("UPDATE bookings SET proposed_availability_id = ? WHERE booking_id = ?",
                   (new_availability_id, booking_id))
        set_status(db, b, "change_proposed",
                   f'Tutor proposed {slot["available_date"]} {slot["start_time"]}-{slot["end_time"]}.')
        notify(db, b["learner_id"], "booking_change",
               f'{b["tutor_name"]} proposed a new time for your {b["subject_code"]} session.', link(b))
    return load(db, booking_id)


def respond_to_proposal(db, learner, booking_id, agree):
    with transaction(db):
        b = load(db, booking_id)
        _require_learner(learner, b)
        if b["booking_status"] != "change_proposed":
            raise conflict("There's no proposed change to respond to.")
        if not agree:
            set_status(db, b, "cancelled", "Learner declined the proposed time.")
            db.execute("UPDATE bookings SET cancelled_by = ? WHERE booking_id = ?",
                       (learner["user_id"], booking_id))
            notify(db, b["tutor_id"], "booking_change",
                   f'{b["learner_name"]} declined your proposed time for {b["subject_code"]}.', link(b))
            return load(db, booking_id)

        slot = _open_slot(db, b["proposed_availability_id"], tutor_user_id=b["tutor_id"])
        minutes = minutes_between(slot["start_time"], slot["end_time"])
        db.execute("""
            UPDATE bookings SET availability_id = ?, proposed_availability_id = NULL,
                   session_date = ?, start_time = ?, duration_minutes = ?, credit_amount = ?
            WHERE booking_id = ?""",
            (slot["availability_id"], slot["available_date"], slot["start_time"], minutes,
             credits_for(slot["credit_rate"], minutes), booking_id))
        set_status(db, b, "accepted", "New time agreed. Waiting for the learner to confirm.")
        b = load(db, booking_id)
        notify(db, b["tutor_id"], "booking_change",
               f'{b["learner_name"]} agreed to the new time: {label(b)}.', link(b))
    return b


# ---------------------------------------------------------------- 3. learner confirms
def confirm(db, learner, booking_id):
    """Steps 9-11 of Section 3.5: re-check the slot, reserve credits, lock the slot."""
    with transaction(db):
        b = load(db, booking_id)
        _require_learner(learner, b)
        if b["booking_status"] != "accepted":
            raise conflict("Only accepted bookings can be confirmed.")
        _open_slot(db, b["availability_id"])           # availability checked AGAIN, right before confirming
        credits.reserve(db, b)                          # raises if the learner can't afford it
        db.execute("UPDATE availability SET availability_status = 'booked' WHERE availability_id = ?",
                   (b["availability_id"],))
        set_status(db, b, "confirmed", "Confirmed. Credits are reserved until the session is complete.")

        # Anyone else who requested this slot is told it's gone.
        others = rows(db.execute(
            f"SELECT booking_id, learner_id FROM bookings WHERE availability_id = ? AND booking_id <> ? "
            f"AND booking_status IN {OPEN_REQUEST_STATES}", (b["availability_id"], booking_id)))
        for o in others:
            db.execute("UPDATE bookings SET booking_status = 'rejected', status_note = ?, updated_at = ? "
                       "WHERE booking_id = ?", ("This time was booked by another learner.", now(), o["booking_id"]))
            notify(db, o["learner_id"], "booking_rejected",
                   f'The {b["subject_code"]} slot on {b["session_date"]} was booked by someone else.',
                   f'/booking.html?id={o["booking_id"]}')

        notify(db, b["tutor_id"], "booking_confirmed",
               f'{b["learner_name"]} confirmed {label(b)}. {b["credit_amount"]} credits are reserved.', link(b))
        notify(db, b["learner_id"], "credits_reserved",
               f'{b["credit_amount"]} credits reserved for {label(b)}.', "/wallet.html")
    return b


# ---------------------------------------------------------------- 4. cancel
def cancel(db, user, booking_id, reason=None):
    """Cancellation policy (Section 3.6.3), with the numbers set in config.py."""
    cfg = current_app.config
    with transaction(db):
        b = load(db, booking_id)
        if user["user_id"] not in (b["learner_id"], b["tutor_id"]):
            raise forbidden()
        by_learner = user["user_id"] == b["learner_id"]
        other = b["tutor_id"] if by_learner else b["learner_id"]
        who = b["learner_name"] if by_learner else b["tutor_name"]
        outcome = "No credits were involved."

        if b["booking_status"] == "confirmed":
            start = session_start(b)
            if local_now() >= start:
                raise conflict("This session has already started. Confirm completion or open a dispute instead.")
            amount = b["credit_amount"]
            if start - local_now() >= timedelta(hours=cfg["CANCEL_FREEZE_HOURS"]):
                credits.settle(db, b, 0, amount, note="Cancelled before the freeze window: full refund")
                outcome = f"All {amount} credits were returned to the learner."
            else:
                fee = math.ceil(amount * cfg["LATE_CANCEL_FEE_PERCENT"] / 100)
                if by_learner:
                    credits.settle(db, b, fee, amount - fee, tutor_tx_type="cancellation_fee",
                                   note="Late cancellation by learner")
                    outcome = f"Late cancellation: {fee} credits went to the tutor, {amount - fee} were returned."
                else:
                    credits.settle(db, b, 0, amount, note="Cancelled by tutor: full refund")
                    paid = credits.charge_tutor_penalty(db, b, fee, "Late cancellation by tutor")
                    outcome = f"Full refund to the learner, plus a {paid}-credit late-cancellation fee paid by the tutor."
            # The slot can be booked again.
            db.execute("UPDATE availability SET availability_status = 'open' WHERE availability_id = ?",
                       (b["availability_id"],))
        elif b["booking_status"] not in ("pending", "change_proposed", "accepted"):
            raise conflict("This booking can no longer be cancelled.")

        note = f"Cancelled by {'learner' if by_learner else 'tutor'}. {outcome}"
        if reason:
            note += f" Reason: {reason}"
        set_status(db, b, "cancelled", note)
        db.execute("UPDATE bookings SET cancelled_by = ? WHERE booking_id = ?", (user["user_id"], booking_id))
        notify(db, other, "booking_cancelled", f"{who} cancelled {label(b)}. {outcome}", link(b))
    return load(db, booking_id), outcome


# ---------------------------------------------------------------- 5. complete
def complete(db, learner, booking_id):
    """Learner confirms the session happened -> credits transferred exactly once (Section 3.6.2)."""
    with transaction(db):
        b = load(db, booking_id)
        _require_learner(learner, b)
        if b["booking_status"] != "confirmed":
            raise conflict("Only confirmed sessions can be marked complete.")
        if local_now() < session_start(b):
            raise conflict("You can confirm completion once the session has started.")
        credits.settle(db, b, b["credit_amount"], 0, note="Session completed")
        set_status(db, b, "completed", "Completed. Credits were transferred to the tutor.")
        refresh_tutor_stats(db, b["tutor_id"])
        notify(db, b["tutor_id"], "session_completed",
               f'{b["learner_name"]} confirmed {label(b)}. {b["credit_amount"]} credits were added to your wallet.',
               link(b))
    return b
