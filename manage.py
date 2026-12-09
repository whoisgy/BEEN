"""
Database chores, run from your laptop. They use the same settings as the app,
so with TURSO_DATABASE_URL and TURSO_AUTH_TOKEN in your .env file they act on
your Turso database (the one Vercel uses).

    python manage.py check          test the connection and show table counts
    python manage.py init           create EMPTY tables (deletes everything!)
    python manage.py seed           create tables with the demo data (deletes everything!)
    python manage.py create-admin   add an administrator account (asks for details)
    python manage.py add-credits EMAIL AMOUNT    give credits to an account
    python manage.py emails         show the last 10 emails and whether they were sent
"""
import getpass
import sys

from backend import create_app
from backend.db import connect_app_db, init_db, is_remote, transaction
from backend.services import credits

app = create_app()
cfg = app.config
where = "your TURSO database" if is_remote(cfg["DATABASE"]) else cfg["DATABASE"]


def confirm_wipe():
    answer = input(f"This deletes ALL data in {where}. Type 'yes' to continue: ")
    if answer.strip().lower() != "yes":
        sys.exit("Cancelled.")


def check():
    db = connect_app_db(app)
    tables = [r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type = 'table' "
                                       "AND name NOT LIKE 'sqlite_%' ORDER BY name").fetchall()]
    print(f"Connected to {where}.")
    if not tables:
        print("No tables yet. Run: python manage.py init   (or seed)")
    for t in tables:
        print(f"  {t:<22} {db.execute(f'SELECT COUNT(*) FROM {t}').fetchone()[0]} rows")
    db.close()


def create_admin():
    from werkzeug.security import generate_password_hash
    name = input("Full name: ").strip()
    email = input("Email: ").strip().lower()
    pw = getpass.getpass("Password (8+ characters, a letter and a number): ")
    if len(pw) < 8:
        sys.exit("Password too short.")
    db = connect_app_db(app)
    with transaction(db):
        uid = db.execute("INSERT INTO users (full_name, email, password_hash, email_verified) VALUES (?, ?, ?, 1)",
                         (name, email, generate_password_hash(pw))).lastrowid
        db.execute("INSERT INTO user_roles (user_id, role_id) VALUES (?, 1), (?, 3)", (uid, uid))
        db.execute("INSERT INTO credit_wallets (user_id) VALUES (?)", (uid,))
    db.close()
    print(f"Administrator {email} created.")


def add_credits(email, amount):
    db = connect_app_db(app)
    row = db.execute("SELECT user_id FROM users WHERE email = ?", (email.lower(),)).fetchone()
    if not row:
        sys.exit("No account with that email.")
    with app.app_context(), transaction(db):
        credits.allocate(db, row[0], int(amount), "Allocated from the command line")
    db.close()
    print(f"Gave {amount} credits to {email}.")


def emails():
    db = connect_app_db(app)
    rows = db.execute("SELECT created_at, to_email, subject, status, error FROM outbox "
                      "ORDER BY email_id DESC LIMIT 10").fetchall()
    if not rows:
        print("No emails yet.")
    for r in rows:
        print(f"{r[0]}  {r[3]:<7} {r[1]:<30} {r[2]}")
        if r[4]:
            print(f"      error: {r[4]}")
    db.close()


if __name__ == "__main__":
    import os
    command = sys.argv[1] if len(sys.argv) > 1 else ""
    if command not in ("init", "seed", "") and not is_remote(cfg["DATABASE"]) and not os.path.exists(cfg["DATABASE"]):
        sys.exit(f"No database at {cfg['DATABASE']} yet. Run: python manage.py seed   (or init)")
    if command == "check":
        check()
    elif command == "init":
        confirm_wipe()
        init_db(cfg["DATABASE"], cfg["DATABASE_AUTH_TOKEN"])
        print(f"Created empty tables in {where}. Next: python manage.py create-admin")
    elif command == "seed":
        confirm_wipe()
        from backend.seed import seed
        seed(app)
    elif command == "create-admin":
        create_admin()
    elif command == "emails":
        emails()
    elif command == "add-credits" and len(sys.argv) == 4:
        add_credits(sys.argv[2], sys.argv[3])
    else:
        print(__doc__)
