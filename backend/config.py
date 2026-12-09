"""
Configuration — every setting the app needs, in one place.

Settings come from environment variables, so the same code runs on your
laptop and on Vercel; only the variables change. On your laptop you can put
them in a file called .env (see .env.example). On Vercel you set them in
Project Settings -> Environment Variables.
"""
import os

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# Vercel sets VERCEL=1 in every deployment. We use it to pick safe defaults.
ON_VERCEL = os.environ.get("VERCEL") == "1"


def _flag(name, default):
    return os.environ.get(name, "1" if default else "0") == "1"


class Config:
    # Signs the session cookie. On Vercel the app refuses to start without a real one.
    SECRET_KEY = os.environ.get("BEEN_SECRET_KEY", "dev-only-change-me")

    # Database: a local SQLite file by default, or Turso when TURSO_DATABASE_URL is set.
    DATABASE = os.environ.get("TURSO_DATABASE_URL") or os.environ.get(
        "BEEN_DATABASE", os.path.join(BASE_DIR, "instance", "been.db"))
    DATABASE_AUTH_TOKEN = os.environ.get("TURSO_AUTH_TOKEN")

    MAX_CONTENT_LENGTH = 2 * 1024 * 1024          # reject request bodies over 2 MB
    MAX_AVATAR_BYTES = 400 * 1024                 # profile photos are stored in the database

    # The site's public address, used in email links, e.g. https://been.vercel.app
    # If empty, the address of the current request is used.
    APP_URL = os.environ.get("BEEN_APP_URL", "").rstrip("/")

    # Session cookie hardening (see GUIDE.md, "Security").
    SESSION_COOKIE_HTTPONLY = True                # JavaScript cannot read the cookie
    SESSION_COOKIE_SAMESITE = "Lax"               # not sent on cross-site POSTs
    SESSION_COOKIE_SECURE = _flag("BEEN_HTTPS", ON_VERCEL)   # HTTPS-only when deployed
    PERMANENT_SESSION_LIFETIME = 60 * 60 * 24 * 7  # one week

    # Only allow sign-ups from these email domains. Empty = any domain.
    # Example for a single-university pilot: sunway.edu.my,imail.sunway.edu.my
    ALLOWED_EMAIL_DOMAINS = [d.strip() for d in os.environ.get("BEEN_EMAIL_DOMAINS", "").split(",") if d.strip()]

    # Show stored emails at /mailbox.html. On by default locally, OFF on Vercel
    # (it shows every user's verification links to anyone).
    DEV_MAILBOX = _flag("BEEN_DEV_MAILBOX", not ON_VERCEL)

    # --- Email (see services/email.py) ---------------------------------------
    # "outbox" = don't send, just store (default)  |  "smtp"  |  "resend"
    EMAIL_BACKEND = os.environ.get("BEEN_EMAIL_BACKEND", "outbox")
    EMAIL_FROM = os.environ.get("BEEN_EMAIL_FROM", "BEEN <no-reply@been.test>")
    SMTP_HOST = os.environ.get("SMTP_HOST", "smtp.gmail.com")
    SMTP_PORT = int(os.environ.get("SMTP_PORT", "587"))
    SMTP_USERNAME = os.environ.get("SMTP_USERNAME", "")
    SMTP_PASSWORD = os.environ.get("SMTP_PASSWORD", "")
    RESEND_API_KEY = os.environ.get("RESEND_API_KEY", "")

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
    DATABASE_AUTH_TOKEN = None
    DEV_MAILBOX = True
    EMAIL_BACKEND = "outbox"
    SESSION_COOKIE_SECURE = False

