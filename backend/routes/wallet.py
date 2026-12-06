"""
Credit wallet: balances and transaction history (Section 3.6).
"""
from flask import Blueprint, jsonify

from ..db import get_db, rows
from ..security import current_user, login_required
from ..services.credits import get_wallet

bp = Blueprint("wallet", __name__, url_prefix="/api/wallet")


@bp.get("")
@login_required
def wallet():
    db, uid = get_db(), current_user()["user_id"]
    history = rows(db.execute("""
        SELECT t.transaction_id, t.booking_id, t.credit_amount, t.transaction_type, t.note, t.created_at,
               t.sender_id, t.receiver_id, s.subject_code
        FROM credit_transactions t
        LEFT JOIN bookings b ON b.booking_id = t.booking_id
        LEFT JOIN subjects s ON s.subject_id = b.subject_id
        WHERE t.sender_id = ? OR t.receiver_id = ?
        ORDER BY t.transaction_id DESC LIMIT 200""", (uid, uid)))
    # From this user's point of view: did their balance go up, down, or move to "reserved"?
    for t in history:
        if t["transaction_type"] == "reserve":
            t["direction"] = "held"
        elif t["receiver_id"] == uid:
            t["direction"] = "in"
        else:
            t["direction"] = "out"
    return jsonify(wallet=get_wallet(db, uid), transactions=history)
