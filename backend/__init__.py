"""
The application factory: `create_app()` builds and wires up the Flask app.

Request lifecycle (what happens on every request):

    browser ──HTTP──> before_request  (start timer, CSRF header check)
                  ──> route function  (in routes/*.py — validates input,
                                       calls services/*.py, returns JSON)
                  ──> after_request   (log duration + status to request_log)
                  ──> teardown        (close the DB connection)
    browser <──JSON──

Anything that raises ApiError becomes {"error": "..."} with the right status.
"""
import os
import time

from .env import load_dotenv

load_dotenv()   # must run before config.py is imported (it reads the environment)

from flask import Flask, g, jsonify, redirect, request, send_from_directory  # noqa: E402
from werkzeug.exceptions import HTTPException  # noqa: E402
from werkzeug.middleware.proxy_fix import ProxyFix  # noqa: E402

from .config import BASE_DIR, ON_VERCEL, Config  # noqa: E402
from .db import close_db, get_db  # noqa: E402
from .errors import ApiError  # noqa: E402

# The frontend lives in public/ because that's the folder Vercel serves
# straight from its CDN. Locally, Flask serves the same folder.
PUBLIC_DIR = os.path.join(BASE_DIR, "public")


def create_app(config_object=Config, **overrides):
    # Locally: static_url_path="" serves public/search.html at /search.html.
    # On Vercel the CDN serves public/ before requests reach Flask, and Vercel
    # asks apps not to use Flask's static folder, so we switch it off there.
    app = Flask(__name__, static_folder=None if ON_VERCEL else PUBLIC_DIR, static_url_path="")
    app.config.from_object(config_object)
    app.config.update(overrides)

    if ON_VERCEL and app.config["SECRET_KEY"] == "dev-only-change-me":
        raise RuntimeError("Set BEEN_SECRET_KEY in Vercel's environment variables before deploying.")
    if ON_VERCEL and not app.config["DATABASE"].startswith(("libsql://", "https://")):
        raise RuntimeError("Set TURSO_DATABASE_URL and TURSO_AUTH_TOKEN in Vercel. "
                           "A SQLite file can't be kept on Vercel.")
    if ON_VERCEL:
        # Vercel sits in front of the app as a proxy. ProxyFix makes Flask
        # believe the X-Forwarded-Proto/Host headers, so links say https://.
        app.wsgi_app = ProxyFix(app.wsgi_app, x_proto=1, x_host=1)

    # ---------------------------------------------------------------- routes
    from .routes import (admin, auth, availability, bookings, disputes, messages,
                         notifications, profiles, reports, reviews, tutors, wallet)
    for module in (auth, profiles, tutors, availability, bookings, wallet, messages,
                   notifications, reviews, disputes, reports, admin):
        app.register_blueprint(module.bp)
    app.register_blueprint(profiles.images_bp)

    @app.get("/")
    def index():
        if os.path.exists(os.path.join(PUBLIC_DIR, "index.html")):
            return send_from_directory(PUBLIC_DIR, "index.html")
        return redirect("/index.html")      # on Vercel the CDN has the file

    # ---------------------------------------------------------------- hooks
    @app.before_request
    def before():
        g.started = time.perf_counter()
        # CSRF protection: every state-changing API call must carry a custom
        # header. A malicious site can make your browser send a form POST to
        # us, but it cannot add custom headers without our permission (CORS).
        if request.path.startswith("/api/") and request.method not in ("GET", "HEAD", "OPTIONS"):
            if request.headers.get("X-Requested-With") != "BEEN":
                raise ApiError(403, "Missing request header.")

    @app.after_request
    def after(response):
        if request.path.startswith("/api/") and "started" in g:
            ms = (time.perf_counter() - g.started) * 1000
            response.headers["X-Response-Time-ms"] = f"{ms:.1f}"
            try:  # performance record — never let logging break a request
                get_db().execute(
                    "INSERT INTO request_log (method, path, status_code, duration_ms) VALUES (?, ?, ?, ?)",
                    (request.method, request.url_rule.rule if request.url_rule else request.path,
                     response.status_code, round(ms, 2)))
            except Exception:
                pass
        # Basic security headers
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "same-origin"
        return response

    app.teardown_appcontext(close_db)

    # ---------------------------------------------------------------- errors
    @app.errorhandler(ApiError)
    def api_error(e):
        return jsonify(error=e.message), e.status

    @app.errorhandler(HTTPException)
    def http_error(e):
        if request.path.startswith("/api/"):
            return jsonify(error=e.description or e.name), e.code
        if e.code == 404:
            if os.path.exists(os.path.join(PUBLIC_DIR, "404.html")):
                return send_from_directory(PUBLIC_DIR, "404.html"), 404
            return redirect("/404.html")
        return e

    @app.errorhandler(Exception)
    def unexpected(e):
        # Secure error handling: log the details on the server, show the
        # user nothing that would help an attacker (no stack traces).
        app.logger.exception("Unhandled error")
        return jsonify(error="Something went wrong on our side. Try again."), 500

    # ---------------------------------------------------------------- CLI
    @app.cli.command("init-db")
    def init_db_command():
        """flask --app run init-db : create an empty database."""
        from .db import init_db
        init_db(app.config["DATABASE"], app.config["DATABASE_AUTH_TOKEN"])
        print("Created", app.config["DATABASE"])

    @app.cli.command("seed")
    def seed_command():
        """flask --app run seed : recreate the database with demo data."""
        from .seed import seed
        seed(app)

    return app
