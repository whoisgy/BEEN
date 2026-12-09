r"""
Simulated credit wallet — the money logic (Sections 1.6.4 and 3.6).

Every wallet has two numbers:
    available_balance  — credits the user can spend
    reserved_balance   — credits locked for confirmed bookings ("held in escrow")

Credit lifecycle for one booking:

    learner.available --reserve()--> learner.reserved --settle()--> tutor.available   (transfer)
                                                              \--> learner.available (refund)

IMPORTANT: these functions do NOT open a transaction themselves. The caller
wraps the whole business operation (change booking status + move credits +
notify) in `with transaction(db):`, so it all commits or rolls back as one.

Each UPDATE has a guard in its WHERE clause, e.g. `AND available_balance >= ?`.
If the guard fails, zero rows change; we check `rowcount` and raise an error,
which rolls the whole transaction back. The CHECK (>= 0) constraints in the
schema are a second safety net underneath this.
"""
from ..db import now, one
from ..errors import ApiError, conflict


def ensure_wallet(db, user_id):
    db.execute("INSERT OR IGNORE INTO credit_wallets (user_id) VALUES (?)", (user_id,))


def get_wallet(db, user_id):
    ensure_wallet(db, user_id)
    return one(db.execute(
        "SELECT available_balance, reserved_balance, updated_at FROM credit_wallets WHERE user_id = ?",
        (user_id,)))


def _record(db, booking_id, sender_id, receiver_id, amount, tx_type, note=None):
    db.execute(
        "INSERT INTO credit_transactions "
        "(booking_id, sender_id, receiver_id, credit_amount, transaction_type, note) "
        "VALUES (?, ?, ?, ?, ?, ?)",
        (booking_id, sender_id, receiver_id, amount, tx_type, note))


def _add_available(db, user_id, amount):
    ensure_wallet(db, user_id)
    db.execute(
        "UPDATE credit_wallets SET available_balance = available_balance + ?, updated_at = ? "
        "WHERE user_id = ?", (amount, now(), user_id))


def allocate(db, user_id, amount, note="Allocated by administrator"):
    """Admin gives simulated credits to a (test) account. Credits cannot be bought."""
    if amount <= 0:
        raise ApiError(400, "Amount must be positive.")
    _add_available(db, user_id, amount)
    _record(db, None, None, user_id, amount, "allocation", note)


def reserve(db, booking):
    """Move the booking's credits from the learner's available to reserved balance."""
    amount, learner = booking["credit_amount"], booking["learner_id"]
    ensure_wallet(db, learner)
    cur = db.execute(
        "UPDATE credit_wallets "
        "SET available_balance = available_balance - ?, reserved_balance = reserved_balance + ?, updated_at = ? "
        "WHERE user_id = ? AND available_balance >= ?",
        (amount, amount, now(), learner, amount))
    if cur.rowcount != 1:
        raise conflict(f"Not enough credits. This session needs {amount} credits.")
    # The unique index ux_one_reserve_per_booking makes a second reserve for
    # the same booking fail here with IntegrityError — no double reservation.
    _record(db, booking["booking_id"], learner, None, amount, "reserve", "Held for confirmed booking")


def settle(db, booking, to_tutor, to_learner, tutor_tx_type="transfer", note=None):
    """Release the booking's reserved credits: part to the tutor, the rest back to the learner.

    Used for: completion (all to tutor), cancellation (refund, or fee),
    and dispute resolution (any split the administrator decides).
    """
    amount = booking["credit_amount"]
    if to_tutor < 0 or to_learner < 0 or to_tutor + to_learner != amount:
        raise ApiError(500, "Credit split does not add up.")
    learner, tutor = booking["learner_id"], booking["tutor_id"]

    cur = db.execute(
        "UPDATE credit_wallets SET reserved_balance = reserved_balance - ?, updated_at = ? "
        "WHERE user_id = ? AND reserved_balance >= ?",
        (amount, now(), learner, amount))
    if cur.rowcount != 1:
        raise conflict("Reserved credits for this booking could not be found.")

    if to_tutor:
        _add_available(db, tutor, to_tutor)
        _record(db, booking["booking_id"], learner, tutor, to_tutor, tutor_tx_type, note)
    if to_learner:
        _add_available(db, learner, to_learner)
        _record(db, booking["booking_id"], None, learner, to_learner, "refund", note)


def charge_tutor_penalty(db, booking, fee, note):
    """A tutor who cancels late pays a fee to the learner, taken from the tutor's available credits.

    If the tutor doesn't have enough, they pay what they have (balances never go negative).
    Returns the amount actually charged.
    """
    tutor, learner = booking["tutor_id"], booking["learner_id"]
    wallet = get_wallet(db, tutor)
    charged = min(fee, wallet["available_balance"])
    if charged > 0:
        db.execute(
            "UPDATE credit_wallets SET available_balance = available_balance - ?, updated_at = ? "
            "WHERE user_id = ?", (charged, now(), tutor))
        _add_available(db, learner, charged)
        _record(db, booking["booking_id"], tutor, learner, charged, "cancellation_fee", note)
    return charged
