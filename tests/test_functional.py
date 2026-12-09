"""
Functional tests — one test per row of Table 3.10.1 in the proposal,
plus the reliability checks of Section 3.10.3.

Run from the project folder:
    python -m pytest -v                       against a local SQLite file
    BEEN_TEST_DB=turso python -m pytest -v    through the Turso client (backend/turso.py),
                                              talking to the pretend server in fake_turso.py
    (Windows PowerShell: $env:BEEN_TEST_DB="turso"; python -m pytest -v)

Each test gets a brand-new database seeded with the demo data, so tests
never affect each other (or your real database).
"""
import os
import uuid
from datetime import timedelta

import pytest

from backend import create_app
from backend.clock import local_now, local_today
from backend.config import TestConfig
from backend.db import connect
from backend.seed import seed

HEADERS = {"X-Requested-With": "BEEN"}
USE_TURSO = os.environ.get("BEEN_TEST_DB") == "turso"


@pytest.fixture(scope="session")
def fake_turso(tmp_path_factory):
    from tests.fake_turso import FakeTurso
    server = FakeTurso(str(tmp_path_factory.mktemp("turso")))
    yield server
    server.stop()


@pytest.fixture
def app(tmp_path, request):
    if USE_TURSO:
        server = request.getfixturevalue("fake_turso")
        app = create_app(TestConfig, DATABASE=server.url(uuid.uuid4().hex), DATABASE_AUTH_TOKEN=server.token)
    else:
        app = create_app(TestConfig, DATABASE=str(tmp_path / "test.db"))
    seed(app)
    return app


@pytest.fixture
def db(app):
    conn = connect(app.config["DATABASE"], app.config["DATABASE_AUTH_TOKEN"])
    yield conn
    conn.close()


class Client:
    """A logged-in browser stand-in with short helpers."""

    def __init__(self, app, email=None, password="Password123"):
        self.c = app.test_client()
        if email:
            r = self.post("/api/auth/login", email=email, password=password)
            assert r.status_code == 200, r.json

    def get(self, url):
        return self.c.get(url)

    def post(self, url, **data):
        return self.c.post(url, json=data, headers=HEADERS)


def uid(db, email):
    return db.execute("SELECT user_id FROM users WHERE email = ?", (email,)).fetchone()[0]


def open_slot(db, tutor_email, days_ahead=5, start="13:00", end="14:00"):
    """Create a fresh open slot for a tutor and return its id."""
    pid = db.execute("SELECT tutor_profile_id FROM tutor_profiles tp JOIN users u ON u.user_id = tp.user_id "
                     "WHERE u.email = ?", (tutor_email,)).fetchone()[0]
    d = (local_today() + timedelta(days=days_ahead)).isoformat()
    return db.execute("INSERT INTO availability (tutor_profile_id, available_date, start_time, end_time) "
                      "VALUES (?, ?, ?, ?)", (pid, d, start, end)).lastrowid


def subject(db, code):
    return db.execute("SELECT subject_id FROM subjects WHERE subject_code = ?", (code,)).fetchone()[0]


def wallet(db, email):
    return tuple(db.execute("SELECT available_balance, reserved_balance FROM credit_wallets WHERE user_id = ?",
                            (uid(db, email),)).fetchone())


def request_booking(learner, db, slot, code="PRG1001"):
    return learner.post("/api/bookings", availability_id=slot, subject_id=subject(db, code),
                        learning_request="Please explain recursion with examples.", session_method="online")


def confirmed_booking(app, db, learner_email="arjun@been.test", days_ahead=5):
    """learner requests -> Daniel accepts -> learner confirms. Returns (learner, tutor, booking_id)."""
    learner, tutor = Client(app, learner_email), Client(app, "daniel@been.test")
    bid = request_booking(learner, db, open_slot(db, "daniel@been.test", days_ahead)).json["booking_id"]
    assert tutor.post(f"/api/bookings/{bid}/accept").status_code == 200
    assert learner.post(f"/api/bookings/{bid}/confirm").status_code == 200
    return learner, tutor, bid


def move_to_past(db, bid):
    """Pretend the session time has passed."""
    db.execute("UPDATE bookings SET session_date = ? WHERE booking_id = ?",
               ((local_today() - timedelta(days=1)).isoformat(), bid))


# ------------------------------------------------------------------ accounts
def test_register_with_valid_information(app):
    r = Client(app).post("/api/auth/register", full_name="New Student", email="new@been.test",
                         password="abcdef12", role="learner")
    assert r.status_code == 201


def test_register_with_existing_email_is_rejected(app):
    r = Client(app).post("/api/auth/register", full_name="Copy", email="MEI@been.test",
                         password="abcdef12", role="learner")
    assert r.status_code == 409


def test_register_with_weak_password_is_rejected(app):
    r = Client(app).post("/api/auth/register", full_name="Weak", email="weak@been.test", password="short", role="learner")
    assert r.status_code == 400


def test_email_verification_flow(app, db):
    c = Client(app)
    c.post("/api/auth/register", full_name="Verify Me", email="v@been.test", password="abcdef12", role="learner")
    assert c.get("/api/me").json["user"]["email_verified"] == 0
    # unverified accounts have limited access
    assert c.get("/api/messages").status_code == 403
    token = db.execute("SELECT token FROM email_tokens WHERE purpose = 'verify' ORDER BY token_id DESC").fetchone()[0]
    assert c.post("/api/auth/verify", token=token).status_code == 200
    assert c.get("/api/me").json["user"]["email_verified"] == 1
    assert c.post("/api/auth/verify", token=token).status_code == 400      # a token works only once


def test_login_with_correct_credentials(app):
    c = Client(app, "mei@been.test")
    assert c.get("/api/me").json["user"]["email"] == "mei@been.test"


def test_login_with_incorrect_password_is_rejected(app):
    r = Client(app).post("/api/auth/login", email="mei@been.test", password="wrong-password1")
    assert r.status_code == 401


def test_password_is_hashed(db):
    h = db.execute("SELECT password_hash FROM users WHERE email = 'mei@been.test'").fetchone()[0]
    assert "Password123" not in h and h.startswith("scrypt:")


def test_learner_cannot_use_admin_function(app):
    assert Client(app, "mei@been.test").get("/api/admin/overview").status_code == 403


def test_state_change_without_csrf_header_is_rejected(app):
    c = Client(app, "mei@been.test")
    assert c.c.post("/api/notifications/read-all", json={}).status_code == 403


# ------------------------------------------------------------------ discovery
def test_search_by_subject(app, db):
    r = Client(app).get(f"/api/tutors?subject_id={subject(db, 'MTH1002')}")
    assert [t["full_name"] for t in r.json] == ["Priya Raman"]


def test_search_by_keyword_matches_skill_and_code(app):
    assert [t["full_name"] for t in Client(app).get("/api/tutors?q=recursion").json] == ["Daniel Wong"]
    assert "Hafiz Rahman" in [t["full_name"] for t in Client(app).get("/api/tutors?q=dbs2004").json]


def test_search_input_is_not_sql(app):
    r = Client(app).get("/api/tutors?q=' OR 1=1 --")
    assert r.status_code == 200 and r.json == []


def test_filter_by_availability(app, db):
    day = (local_today() + timedelta(days=30)).isoformat()
    assert Client(app).get(f"/api/tutors?available_on={day}").json == []
    open_slot(db, "priya@been.test", days_ahead=30)
    assert [t["full_name"] for t in Client(app).get(f"/api/tutors?available_on={day}").json] == ["Priya Raman"]


# ------------------------------------------------------------------ booking
def test_book_an_available_time(app, db):
    r = request_booking(Client(app, "arjun@been.test"), db, open_slot(db, "daniel@been.test"))
    assert r.status_code == 201 and r.json["booking_status"] == "pending"


def test_book_an_unavailable_time_is_rejected(app, db):
    slot = open_slot(db, "daniel@been.test")
    db.execute("UPDATE availability SET availability_status = 'booked' WHERE availability_id = ?", (slot,))
    assert request_booking(Client(app, "arjun@been.test"), db, slot).status_code == 409


def test_duplicate_request_is_rejected(app, db):
    learner, slot = Client(app, "arjun@been.test"), open_slot(db, "daniel@been.test")
    assert request_booking(learner, db, slot).status_code == 201
    assert request_booking(learner, db, slot).status_code == 409


def test_confirm_without_sufficient_credits_is_prevented(app, db):
    db.execute("UPDATE credit_wallets SET available_balance = 5 WHERE user_id = ?", (uid(db, "arjun@been.test"),))
    before = wallet(db, "arjun@been.test")
    learner, tutor = Client(app, "arjun@been.test"), Client(app, "daniel@been.test")
    bid = request_booking(learner, db, open_slot(db, "daniel@been.test")).json["booking_id"]
    tutor.post(f"/api/bookings/{bid}/accept")
    r = learner.post(f"/api/bookings/{bid}/confirm")
    assert r.status_code == 409 and "Not enough credits" in r.json["error"]
    assert wallet(db, "arjun@been.test") == before      # nothing moved


def test_confirm_with_sufficient_credits_reserves_them(app, db):
    before = wallet(db, "arjun@been.test")
    confirmed_booking(app, db)
    after = wallet(db, "arjun@been.test")
    assert after[0] == before[0] - 20 and after[1] == before[1] + 20


def test_two_learners_cannot_confirm_the_same_slot(app, db):
    a, m, tutor = Client(app, "arjun@been.test"), Client(app, "aisyah@been.test"), Client(app, "daniel@been.test")
    slot = open_slot(db, "daniel@been.test")
    b1 = request_booking(a, db, slot).json["booking_id"]
    b2 = request_booking(m, db, slot).json["booking_id"]
    tutor.post(f"/api/bookings/{b1}/accept")
    tutor.post(f"/api/bookings/{b2}/accept")
    assert a.post(f"/api/bookings/{b1}/confirm").status_code == 200
    assert m.post(f"/api/bookings/{b2}/confirm").status_code == 409


def test_duplicate_credit_reservation_is_prevented(app, db):
    learner, _, bid = confirmed_booking(app, db)
    assert learner.post(f"/api/bookings/{bid}/confirm").status_code == 409
    n = db.execute("SELECT COUNT(*) FROM credit_transactions WHERE booking_id = ? AND transaction_type = 'reserve'",
                   (bid,)).fetchone()[0]
    assert n == 1


def test_complete_session_transfers_credits_once(app, db):
    learner, _, bid = confirmed_booking(app, db)
    tutor_before = wallet(db, "daniel@been.test")[0]
    move_to_past(db, bid)
    assert learner.post(f"/api/bookings/{bid}/complete").status_code == 200
    assert learner.post(f"/api/bookings/{bid}/complete").status_code == 409     # second time refused
    assert wallet(db, "daniel@been.test")[0] == tutor_before + 20
    assert db.execute("SELECT COUNT(*) FROM credit_transactions WHERE booking_id = ? AND transaction_type = 'transfer'",
                      (bid,)).fetchone()[0] == 1


def test_cannot_complete_before_session(app, db):
    learner, _, bid = confirmed_booking(app, db)
    assert learner.post(f"/api/bookings/{bid}/complete").status_code == 409


def test_completed_booking_cannot_go_back(app, db):
    learner, tutor, bid = confirmed_booking(app, db)
    move_to_past(db, bid)
    learner.post(f"/api/bookings/{bid}/complete")
    assert tutor.post(f"/api/bookings/{bid}/accept").status_code == 409
    assert learner.post(f"/api/bookings/{bid}/cancel").status_code == 409


def test_cancel_early_gives_full_refund(app, db):
    before = wallet(db, "arjun@been.test")
    learner, _, bid = confirmed_booking(app, db, days_ahead=5)
    r = learner.post(f"/api/bookings/{bid}/cancel")
    assert r.status_code == 200 and r.json["booking"]["booking_status"] == "cancelled"
    assert wallet(db, "arjun@been.test") == before


def test_late_cancel_by_learner_pays_fee(app, db):
    before = wallet(db, "arjun@been.test")
    tutor_before = wallet(db, "daniel@been.test")[0]
    learner, _, bid = confirmed_booking(app, db)
    # move the session to ~2 hours from now: inside the 24-hour freeze window
    soon = local_now() + timedelta(hours=2)
    db.execute("UPDATE bookings SET session_date = ?, start_time = ? WHERE booking_id = ?",
               (soon.date().isoformat(), soon.strftime("%H:%M"), bid))
    learner.post(f"/api/bookings/{bid}/cancel")
    assert wallet(db, "arjun@been.test") == (before[0] - 10, before[1])    # 50% of 20
    assert wallet(db, "daniel@been.test")[0] == tutor_before + 10


def test_submit_dispute_keeps_credits_frozen(app, db):
    learner, tutor, bid = confirmed_booking(app, db)
    move_to_past(db, bid)
    r = learner.post(f"/api/bookings/{bid}/dispute", category="no_show",
                     description="The tutor did not show up at the agreed place.")
    assert r.status_code == 201
    assert wallet(db, "arjun@been.test")[1] >= 20                    # still reserved
    assert learner.post(f"/api/bookings/{bid}/complete").status_code == 409
    assert tutor.post(f"/api/bookings/{bid}/cancel").status_code == 409


def test_admin_resolves_dispute(app, db):
    learner, _, bid = confirmed_booking(app, db)
    move_to_past(db, bid)
    did = learner.post(f"/api/bookings/{bid}/dispute", category="quality",
                       description="Only half of the agreed topics were covered.").json["dispute_id"]
    before = wallet(db, "arjun@been.test")
    tutor_before = wallet(db, "daniel@been.test")[0]
    admin = Client(app, "admin@been.test", "Admin12345")
    r = admin.post(f"/api/admin/disputes/{did}/resolve", outcome="split", tutor_share=50,
                   decision="Half the session took place, so the credits are split.")
    assert r.status_code == 200
    assert wallet(db, "arjun@been.test") == (before[0] + 10, before[1] - 20)
    assert wallet(db, "daniel@been.test")[0] == tutor_before + 10
    assert db.execute("SELECT booking_status FROM bookings WHERE booking_id = ?", (bid,)).fetchone()[0] == "resolved"
    assert admin.post(f"/api/admin/disputes/{did}/resolve", outcome="tutor",
                      decision="Trying to resolve a second time.").status_code == 409


# ------------------------------------------------------------------ reviews
def test_review_incomplete_booking_is_rejected(app, db):
    learner, _, bid = confirmed_booking(app, db)
    assert learner.post(f"/api/bookings/{bid}/review", rating=5).status_code == 409


def test_duplicate_review_is_rejected(app, db):
    learner, _, bid = confirmed_booking(app, db)
    move_to_past(db, bid)
    learner.post(f"/api/bookings/{bid}/complete")
    assert learner.post(f"/api/bookings/{bid}/review", rating=4, review_text="Good").status_code == 201
    assert learner.post(f"/api/bookings/{bid}/review", rating=1).status_code == 409


def test_only_the_learner_can_review(app, db):
    learner, tutor, bid = confirmed_booking(app, db)
    move_to_past(db, bid)
    learner.post(f"/api/bookings/{bid}/complete")
    assert tutor.post(f"/api/bookings/{bid}/review", rating=5).status_code == 403


# ------------------------------------------------------------------ privacy + reliability
def test_outsider_cannot_read_booking(app, db):
    _, _, bid = confirmed_booking(app, db)
    assert Client(app, "mei@been.test").get(f"/api/bookings/{bid}").status_code == 403


def test_transaction_history_matches_wallets(app, db):
    """Section 3.10.3: every credit ever allocated is somewhere — available or reserved."""
    learner, _, bid = confirmed_booking(app, db)
    move_to_past(db, bid)
    learner.post(f"/api/bookings/{bid}/complete")
    allocated = db.execute("SELECT SUM(credit_amount) FROM credit_transactions WHERE transaction_type = 'allocation'").fetchone()[0]
    held = db.execute("SELECT SUM(available_balance + reserved_balance) FROM credit_wallets").fetchone()[0]
    assert allocated == held


def test_message_content_is_stored_as_text(app, db):
    c = Client(app, "mei@been.test")
    payload = "<script>alert('x')</script>"
    assert c.post("/api/messages", receiver_id=uid(db, "daniel@been.test"), content=payload).status_code == 201
    msgs = c.get(f"/api/messages/{uid(db, 'daniel@been.test')}").json["messages"]
    assert msgs[-1]["message_content"] == payload     # stored as-is; the frontend renders it as text


# ------------------------------------------------------------------ deployment features
def test_login_lockout_after_five_failures(app):
    c = Client(app)
    for _ in range(5):
        assert c.post("/api/auth/login", email="mei@been.test", password="wrong-pass1").status_code == 401
    r = c.post("/api/auth/login", email="mei@been.test", password="Password123")
    assert r.status_code == 429          # even the right password is refused for 10 minutes


def test_profile_photo_is_stored_in_database(app, db):
    import io
    c = Client(app, "mei@been.test")
    png = b"\x89PNG\r\n\x1a\n" + b"0" * 100
    r = c.c.post("/api/me/avatar", data={"image": (io.BytesIO(png), "me.png")},
                 headers=HEADERS, content_type="multipart/form-data")
    assert r.status_code == 200
    photo = c.get(r.json["profile_image"])
    assert photo.status_code == 200 and photo.data == png and photo.mimetype == "image/png"
    bad = c.c.post("/api/me/avatar", data={"image": (io.BytesIO(b"not an image"), "x.png")},
                   headers=HEADERS, content_type="multipart/form-data")
    assert bad.status_code == 400


def test_failed_email_does_not_block_signup(app, db, monkeypatch):
    from backend.services import email as email_service

    def broken(*args):
        raise OSError("SMTP server unreachable")
    monkeypatch.setattr(email_service, "_send_smtp", broken)
    app.config.update(EMAIL_BACKEND="smtp")
    r = Client(app).post("/api/auth/register", full_name="Mail Fail", email="fail@been.test",
                         password="abcdef12", role="learner")
    assert r.status_code == 201 and r.json["email_sent"] is False
    status, error = db.execute("SELECT status, error FROM outbox ORDER BY email_id DESC").fetchone()
    assert status == "failed" and "unreachable" in error


def test_email_links_use_configured_site_address(app, db):
    app.config.update(APP_URL="https://been-demo.vercel.app")
    Client(app).post("/api/auth/forgot", email="mei@been.test")
    body = db.execute("SELECT body FROM outbox ORDER BY email_id DESC").fetchone()[0]
    assert "https://been-demo.vercel.app/reset.html?token=" in body
