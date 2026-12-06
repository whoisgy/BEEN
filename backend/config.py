"""
Configuration — every setting the app needs, in one place.

Values can be overridden with environment variables, so you never have to
edit code to change, say, the secret key on a real server.
"""
import os

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


class Config:
    # Signs the session cookie. MUST be changed to a long random value in production.
    SECRET_KEY = os.environ.get("BEEN_SECRET_KEY", "dev-only-change-me")

    DATABASE = os.environ.get("BEEN_DATABASE", os.path.join(BASE_DIR, "instance", "been.db"))
    UPLOAD_FOLDER = os.path.join(BASE_DIR, "instance", "uploads")
    MAX_CONTENT_LENGTH = 2 * 1024 * 1024          # reject request bodies over 2 MB

    # Session cookie hardening (see GUIDE.md, "Security").
    SESSION_COOKIE_HTTPONLY = True                # JavaScript cannot read the cookie
    SESSION_COOKIE_SAMESITE = "Lax"               # not sent on cross-site POSTs
    SESSION_COOKIE_SECURE = os.environ.get("BEEN_HTTPS") == "1"   # HTTPS-only when deployed
    PERMANENT_SESSION_LIFETIME = 60 * 60 * 24 * 7  # one week

    # Only allow sign-ups from these email domains. Empty list = any domain.
    # Example for a single-university pilot: ["sunway.edu.my", "imail.sunway.edu.my"]
    ALLOWED_EMAIL_DOMAINS = [d for d in os.environ.get("BEEN_EMAIL_DOMAINS", "").split(",") if d]

    # Show simulated emails at /mailbox.html. Turn OFF on a real server.
    DEV_MAILBOX = os.environ.get("BEEN_DEV_MAILBOX", "1") == "1"

    # Credits given automatically to new accounts. The proposal says an admin
    # allocates credits (1.6.4), so this is 0; raise it for a closed usability test.
    STARTING_CREDITS = int(os.environ.get("BEEN_STARTING_CREDITS", "0"))

    # --- Platform policy (Section 3.6.3) -----------------------------------
    CANCEL_FREEZE_HOURS = 24          # cancelling inside this window costs a fee
    LATE_CANCEL_FEE_PERCENT = 50      # the fee, as a % of the booking's credits
    MIN_SLOT_MINUTES = 15             # "micro" tutoring: short sessions
    MAX_SLOT_MINUTES = 180

    TESTING = False


class TestConfig(Config):
    TESTING = True
    DATABASE = ":memory:"   # replaced with a temp file by the tests
    DEV_MAILBOX = True
