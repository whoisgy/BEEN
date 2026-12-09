# BEEN: the step-by-step guide

This guide explains every part of BEEN: what each file does, why it is built that way, and how it maps to
your proposal. Read it with the code open beside it. Each step builds on the one before, the same order
you would build the project from scratch.

**Contents**

1. [Run it first](#1-run-it-first)
2. [The big picture](#2-the-big-picture)
3. [Folder structure](#3-folder-structure)
4. [Step 1: the database (data layer)](#4-step-1-the-database-data-layer)
5. [Step 2: the backend skeleton](#5-step-2-the-backend-skeleton)
6. [Step 3: accounts and login](#6-step-3-accounts-and-login)
7. [Step 4: profiles and tutor search](#7-step-4-profiles-and-tutor-search)
8. [Step 5: availability](#8-step-5-availability)
9. [Step 6: the booking state machine](#9-step-6-the-booking-state-machine)
10. [Step 7: credits](#10-step-7-credits)
11. [Step 8: cancellations](#11-step-8-cancellations)
12. [Step 9: disputes](#12-step-9-disputes)
13. [Step 10: messages, notifications, reviews, badges, reports](#13-step-10-messages-notifications-reviews-badges-reports)
14. [Step 11: administration and performance records](#14-step-11-administration-and-performance-records)
15. [Step 12: the frontend](#15-step-12-the-frontend)
16. [One click, traced end to end](#16-one-click-traced-end-to-end)
17. [Security](#17-security)
18. [Testing](#18-testing)
19. [Decisions the proposal left open](#19-decisions-the-proposal-left-open)
20. [Going further](#20-going-further)
21. [API reference](#21-api-reference)
22. [Running on Vercel: what changed and why](#22-running-on-vercel-what-changed-and-why)

> **Deploying?** Follow [DEPLOY.md](DEPLOY.md) for the click-by-click steps. Section 22 below explains the
> code changes that make Vercel work.

---

## 1. Run it first

Use the site for ten minutes before reading code. Everything below is easier once you've clicked through it.

```bash
pip install -r requirements-dev.txt # installs Flask (and pytest)
python run.py --seed                # creates instance/been.db with demo data, starts the server
```

Open <http://127.0.0.1:5000>. A good tour:

1. Log in as **daniel@been.test** / `Password123`. On Home you'll see "Accept or decline" highlighted. Open it and accept Arjun's request.
2. Log out, log in as **arjun@been.test**. The same booking now says "Confirm to hold credits". Confirm it, then open **Credits** and watch 20 credits move from Available to Held.
3. Log in as **mei@been.test**. Her session with Hafiz was yesterday, so she sees "Confirm it happened". Confirm, then rate it.
4. Log in as **admin@been.test** / `Admin12345`. Go to Admin, Disputes, open the dispute and resolve it with a split.
5. Register a brand-new account. Open the **Test mailbox** (account menu) and click the verification link.

---

## 2. The big picture

Your proposal (Section 3.2) describes a **three-layer architecture**. The code follows it exactly:

```
┌──────────────────────────── PRESENTATION LAYER ────────────────────────────┐
│  public/     HTML pages + CSS + JavaScript, running in the user's browser   │
│              Talks to the backend only through fetch() calls to /api/...   │
└───────────────────────────────────┬────────────────────────────────────────┘
                                    │  HTTP + JSON
┌───────────────────────────────────▼──── APPLICATION LAYER ─────────────────┐
│  backend/routes/     one file per feature: receives requests, checks who   │
│                      is asking, validates input, returns JSON               │
│  backend/services/   the business rules: booking states, credit movement,  │
│                      badges, notifications                                  │
│  backend/security.py, validation.py, errors.py   shared helpers            │
└───────────────────────────────────┬────────────────────────────────────────┘
                                    │  SQL
┌───────────────────────────────────▼──── DATA LAYER ────────────────────────┐
│  backend/schema.sql  tables + constraints   been.db file, or Turso online  │
└────────────────────────────────────────────────────────────────────────────┘
```

### Frontend vs backend, in one paragraph

The **frontend** is everything the browser downloads and runs: HTML (structure), CSS (looks), JavaScript
(behaviour). It has no secrets and can't be trusted, because the user controls their own browser. The
**backend** is the Python program on the server. It owns the database, knows who is logged in, and enforces
every rule. The two talk through an **API**: the frontend sends a request like `POST /api/bookings/12/confirm`,
and the backend replies with JSON like `{"booking_status": "confirmed", ...}` or `{"error": "Not enough credits."}`.

### Why these technologies

| Choice | Why |
|---|---|
| **Python + Flask** | Small, readable, easy to explain in a viva. A route is just a function with a decorator. |
| **SQLite** | A whole database in one file, built into Python. Supports real transactions and constraints, which your credit logic needs (3.9 "database-transaction support"). Swap to PostgreSQL later with few changes. |
| **Plain JavaScript modules** | No React, no build step, nothing hidden. Every line that runs in the browser is in `public/js/`. |
| **Multi-page site** | Each page is one HTML file plus one script. Easy to find what you're looking for. |

---

## 3. Folder structure

```
BEEN/
├── run.py                    Start the server on your laptop (and seed demo data)
├── app.py                    Entry point Vercel looks for (just builds the app)
├── manage.py                 Database chores: check, init, seed, create-admin, emails
├── requirements.txt          Packages the live site needs: Flask, tzdata
├── requirements-dev.txt      ...plus pytest, for your laptop
├── .env.example              Template for your settings (copy to .env)
├── README.md                 Quick start
├── GUIDE.md                  This file
├── DEPLOY.md                 Step-by-step: Vercel + Turso + Gmail
│
├── backend/                  APPLICATION + DATA LAYER
│   ├── __init__.py           create_app(): builds the Flask app, hooks, error handlers
│   ├── config.py             All settings and policy numbers (fees, freeze window...)
│   ├── schema.sql            Every table, constraint and index
│   ├── db.py                 Database connection + transaction() helper
│   ├── turso.py              sqlite3-lookalike client for a Turso database over HTTPS
│   ├── clock.py              The time, always in Malaysia time (servers run on UTC)
│   ├── env.py                Reads your .env file
│   ├── errors.py             ApiError: "fail with this message and this status"
│   ├── security.py           Sessions, current_user(), @login_required, @role_required
│   ├── validation.py         Checks for user input (text, numbers, emails, dates)
│   ├── seed.py               Demo data
│   ├── services/             BUSINESS RULES (no HTTP here)
│   │   ├── bookings.py       Booking state machine: request, accept, confirm, cancel, complete
│   │   ├── credits.py        Wallet: reserve, settle (transfer/refund), allocate
│   │   ├── badges.py         Tutor stats + badge rules
│   │   ├── notifications.py  notify(): in-app notifications
│   │   └── email.py          send_email(): store, or send via Gmail SMTP / Resend
│   └── routes/               HTTP ENDPOINTS (/api/...)
│       ├── auth.py           register, login, verify email, reset password
│       ├── profiles.py       /api/me: my details, tutor profile, photo
│       ├── tutors.py         search, public tutor profile, subjects
│       ├── availability.py   tutor's free times
│       ├── bookings.py       booking endpoints (thin wrappers over services/bookings.py)
│       ├── wallet.py         balances + history
│       ├── messages.py       conversations
│       ├── notifications.py  list + mark read
│       ├── reviews.py        rate a completed session
│       ├── disputes.py       open, add evidence, admin resolve
│       ├── reports.py        report a user or review
│       └── admin.py          users, credits, modules, moderation, stats
│
├── public/                   PRESENTATION LAYER (named public/ because Vercel serves this folder)
│   ├── *.html                One file per page (index, search, tutor, booking, ...)
│   ├── css/styles.css        All styling, with design tokens at the top
│   ├── img/favicon.svg
│   └── js/
│       ├── api.js            The only code that calls the backend
│       ├── ui.js             h() element builder, formatting, toasts, dialogs
│       ├── layout.js         Header, footer, access rules, unread counts
│       └── pages/*.js        One script per page
│
├── tests/
│   ├── test_functional.py    37 tests mirroring Table 3.10.1, plus deployment features
│   └── fake_turso.py         Pretend Turso server, so tests can run through turso.py
└── instance/                 Created at runtime on your laptop: been.db
```

**Rule of thumb for finding code:** if it's about *what the user sees*, look in `public/`. If it's
about *what is allowed*, look in `backend/services/`. If it's about *which URL does what*, look in
`backend/routes/`.

---

## 4. Step 1: the database (data layer)

Open `backend/schema.sql`. Start here because every other layer is shaped by the data.

### 4.1 Tables and your ERD

Each table matches an entity in Section 3.8. Names are converted to SQL style (`UserID` becomes `user_id`).

| Proposal entity | Table | Notes |
|---|---|---|
| User | `users` | `email` is `UNIQUE COLLATE NOCASE`, so `Mei@x` and `mei@x` count as the same |
| Role, UserRole | `roles`, `user_roles` | Many-to-many: one user can be learner **and** tutor (Section 2.2's reciprocal idea) |
| TutorProfile | `tutor_profiles` | One per tutor (`user_id UNIQUE`). `credit_rate` is credits **per hour** |
| Subject | `subjects` | `subject_code UNIQUE` |
| Tutor Subject | `tutor_subjects` | Which modules a tutor teaches, with a level |
| Tutor Language | `tutor_languages` | |
| *(new)* | `tutor_skills` | Section 3.3.2 lists "Skills" but the ERD had no table for them |
| Availability | `availability` | One row = one bookable slot |
| Booking | `bookings` | Plus `availability_id` (which slot) and `proposed_availability_id` (for "propose a change") |
| Credit Wallet | `credit_wallets` | `available_balance` and `reserved_balance` |
| Credit Transaction | `credit_transactions` | The audit trail of every credit movement |
| Message, Notification | `messages`, `notifications` | |
| Review | `reviews` | `booking_id UNIQUE`: one review per booking |
| Dispute | `disputes` | Plus `tutor_share` (the % the tutor got) |
| *(new)* | `dispute_evidence` | Figure 3.1 has "Submit evidence" from both sides |
| Report, Badge, Tutor Badge, Administrative Action | `reports`, `badges`, `tutor_badges`, `admin_actions` | |
| *(new)* | `email_tokens`, `outbox` | Verification/reset links, and a record of every email |
| *(new)* | `login_failures`, `profile_images` | Brute-force counter and photos, kept in the database for Vercel (Section 22) |
| *(new)* | `request_log` | "Basic platform activity and performance records" (1.6.3 item 26) |

### 4.2 Letting the database enforce the rules

This is the most important idea in the data layer. Code has bugs; constraints don't forget. The schema
uses three tools:

**`CHECK`** limits what a column can hold:

```sql
available_balance INTEGER NOT NULL DEFAULT 0 CHECK (available_balance >= 0),
rating            INTEGER NOT NULL CHECK (rating BETWEEN 1 AND 5),
CHECK (learner_id <> tutor_id)          -- you cannot book yourself
```

If any code ever tried to make a balance negative, SQLite refuses and the whole transaction is undone.

**`UNIQUE`** says something can only exist once. The clever ones are *partial* unique indexes, which only
apply to some rows:

```sql
-- One slot can have at most one booking that reached "confirmed" or later.
CREATE UNIQUE INDEX ux_one_confirmed_booking_per_slot
    ON bookings(availability_id)
    WHERE booking_status IN ('confirmed', 'completed', 'disputed', 'resolved');

-- Credits for a booking can only be transferred once.
CREATE UNIQUE INDEX ux_one_transfer_per_booking
    ON credit_transactions(booking_id) WHERE transaction_type = 'transfer';
```

These directly implement two sentences of your proposal: *"The system must prevent two confirmed bookings
from using the same tutor time slot"* (3.5) and *"credits should not be transferred twice for the same
session"* (3.2.2). Several learners may still have *pending* requests for the same slot; only confirmation is
exclusive.

**`FOREIGN KEY` (`REFERENCES`)** means a booking can't point at a user or subject that doesn't exist.
SQLite only enforces this when `PRAGMA foreign_keys = ON`, which `db.py` runs on every connection.

### 4.3 Dates and times as text

Dates are stored as `'2026-12-09'` and times as `'14:00'`. In this format, alphabetical order *is*
chronological order, so `WHERE available_date > '2026-12-06'` just works. Timestamps use
`'YYYY-MM-DD HH:MM:SS'` in local time (`datetime('now', 'localtime')`).

### 4.4 `db.py`: connections and transactions

```python
def get_db():
    if "db" not in g:
        g.db = connect(current_app.config["DATABASE"])
    return g.db
```

`g` is Flask's per-request storage. The first time a request needs the database it opens a connection;
`close_db` closes it when the request finishes.

`row_factory = sqlite3.Row` lets you write `row["email"]` instead of `row[2]`. The helpers `one()` and
`rows()` turn results into plain dicts so Flask can send them as JSON.

The key function:

```python
@contextmanager
def transaction(db):
    db.execute("BEGIN IMMEDIATE")
    try:
        yield db
    except BaseException:
        db.execute("ROLLBACK")
        raise
    else:
        db.execute("COMMIT")
```

Used like this:

```python
with transaction(db):
    credits.reserve(db, b)        # move credits
    db.execute("UPDATE availability SET availability_status = 'booked' ...")
    set_status(db, b, "confirmed")
```

If **anything** inside the block raises an error, every change is undone (`ROLLBACK`). Either all of it
happens or none of it does. That is Section 3.6.2's requirement: *"all balance changes succeed or fail together."*

`BEGIN IMMEDIATE` grabs the write lock at the start. Without it, two requests could both read "slot is
open" before either writes "booked". With it, the second request waits until the first finishes, then sees
the slot is taken.

---

## 5. Step 2: the backend skeleton

### 5.1 `run.py` and `create_app()`

`run.py` calls `create_app()` from `backend/__init__.py`. This "application factory" pattern means tests
can build a separate app with a different database (see `tests/`).

`create_app()` does four things:

1. **Serves the frontend.** `Flask(__name__, static_folder=PUBLIC_DIR, static_url_path="")` means a
   request for `/search.html` returns `public/search.html`. On your laptop the same server delivers both the
   pages and the API. On Vercel, its CDN serves `public/` directly and Flask only handles `/api/...`.
2. **Registers blueprints.** Each file in `routes/` defines `bp = Blueprint(..., url_prefix="/api/...")`.
   Registering them adds all their URLs to the app.
3. **Adds hooks** that run on every request:
   - `before_request`: starts a timer and checks the CSRF header (see [Security](#17-security)).
   - `after_request`: logs the request's duration to `request_log` and adds security headers.
   - `teardown_appcontext(close_db)`: closes the database connection.
4. **Adds error handlers.** Any `ApiError` becomes `{"error": "..."}` with the right status code.
   Any unexpected crash becomes a generic 500 message: the details are logged on the server but never shown
   to users.

### 5.2 `errors.py`

```python
raise ApiError(409, "That time slot is no longer available.")
```

anywhere in the backend sends that message straight to the user. Status codes used:

| Code | Meaning | Example |
|---|---|---|
| 400 | Bad input | "Password must be at least 8 characters." |
| 401 | Not logged in | |
| 403 | Logged in but not allowed | Learner opening `/api/admin/...` |
| 404 | Doesn't exist | |
| 409 | Conflicts with the current state | Confirming a slot someone just booked |
| 429 | Too many attempts | Six wrong passwords |

### 5.3 `security.py`: who are you, and what may you do?

**Sessions.** After login, `session["user_id"] = user["user_id"]`. Flask stores the session in a cookie
**signed** with `SECRET_KEY`. The browser holds it but can't edit it: changing the id breaks the signature.

**`current_user()`** reads the id from the session, loads the user and their roles, and caches it in `g`
for the rest of the request. If an admin suspended the account, it clears the session, so suspension takes
effect on the user's very next click.

**Decorators** implement role-based access control (3.3.3):

```python
@bp.post("/<int:booking_id>/confirm")
@verified_required                 # logged in AND email verified, otherwise 401/403
def confirm(booking_id): ...

@bp.get("/overview")
@role_required("admin")            # only admins
def overview(): ...
```

A decorator wraps the function: the check runs first, and the real function only runs if it passes.

Roles are only half of authorisation. The other half is **ownership**: a learner may view *their*
bookings, not everyone's. That's checked inside functions, e.g. `if user["user_id"] not in (b["learner_id"], b["tutor_id"]): raise forbidden()`.

### 5.4 `validation.py`: never trust the browser

The frontend checks forms for quick feedback, but anyone can skip the frontend and send requests directly.
So every endpoint validates again:

```python
full_name = text(data, "full_name", "Full name", max_len=100, min_len=2)
rate      = integer(data, "credit_rate", "Credit rate", min_value=1, max_value=500)
method    = choice(data, "session_method", "Session method", ["in_person", "online"])
```

Each helper either returns a clean value or raises a 400 with a message a human can act on.

### 5.5 `config.py`

All tunable numbers live here: the 24-hour freeze window, the 50% late fee, slot length limits, allowed
email domains, whether the test mailbox is on. Your policy can change without touching logic. Settings can
also come from environment variables, e.g. `BEEN_EMAIL_DOMAINS=sunway.edu.my,imail.sunway.edu.my`.

---

## 6. Step 3: accounts and login

File: `backend/routes/auth.py`. Frontend: `register.html`, `login.html`, `verify.html`, `forgot.html`, `reset.html`.

### Register (`POST /api/auth/register`)

1. Validate name, email, password (8+ chars, a letter and a number) and account type.
2. If `ALLOWED_EMAIL_DOMAINS` is set, reject other domains ("authentic or university email", 1.6.3).
3. Inside one transaction: insert the user with `generate_password_hash(pw)`, give them the `learner` role
   (and `tutor` if chosen), create their wallet, create a verification token and "email" it.
4. Log them in.

**Password hashing.** The database never stores the password. `generate_password_hash` uses **scrypt**, a
deliberately slow algorithm with a random **salt**. Even two users with the same password get different
hashes, and an attacker who steals the database can't reverse them quickly. `check_password_hash` re-hashes
the attempt and compares.

### Verify email

`_issue_token` makes a random 43-character token with `secrets.token_urlsafe(32)` and stores it with an
expiry. The email link is `/verify.html?token=...`. That page's script posts the token to
`/api/auth/verify`, which `_use_token` checks (right purpose, not used, not expired) and marks used, so the
link works once.

Unverified users can log in and look around, but `@verified_required` blocks booking, messaging and
tutoring ("Unverified accounts will have limited access", 3.3).

### Email

`services/email.py → send_email()` always records the email in the `outbox` table, and then, depending on
`BEEN_EMAIL_BACKEND`:

- `outbox` (default): sends nothing and prints it to the terminal. `/mailbox.html` shows the outbox so you can
  click links while testing.
- `smtp`: sends through an SMTP server such as Gmail, using Python's built-in `smtplib`.
- `resend`: sends through Resend's HTTP API with `urllib`.

Two design points. The email is sent **after** the database transaction commits, so a slow mail server never
keeps the database locked. And a failed send **doesn't undo the sign-up**: the account is created, the
outbox row is marked `failed` with the reason, and the user sees "Send the link again". Setup steps are in
DEPLOY.md.

### Login (`POST /api/auth/login`)

- Same error for "no such email" and "wrong password", so the form can't be used to discover who has an account.
- After 5 failures for one email within 10 minutes, it answers 429 (brute-force protection). Failures are
  counted in the `login_failures` table rather than in memory, because on Vercel each request may run on a
  different server.
- `session.clear()` before setting the new user id prevents **session fixation**.

### Forgot / reset password

`/forgot` always answers "If that email has an account, a reset link is on its way", whether or not the
account exists. The reset token expires after 30 minutes and works once.

---

## 7. Step 4: profiles and tutor search

### 7.1 `/api/me` (`routes/profiles.py`)

`GET /api/me` is the first call every page makes. It returns the user (never `password_hash`; see
`_public_user`), their roles, wallet and tutor profile if they have one. `null` means logged out.

**Becoming a tutor** is `PUT /api/me/tutor`. If no tutor profile exists it creates one and adds the
`tutor` role; otherwise it updates. Subjects, skills and languages are replaced as whole lists (delete old
rows, insert new ones) inside a transaction. That's simpler than working out which individual rows changed.

**Profile photo upload** checks the file's first bytes ("magic numbers") to confirm it's really a PNG or
JPEG, not just named like one. It's stored in the `profile_images` table as base64 text and served from
`/api/users/<id>/photo`, because Vercel has no permanent disk to save files on.

### 7.2 Search (`GET /api/tutors`, `routes/tutors.py → search()`)

This implements the 7 steps in Section 3.4. The query is built from pieces:

```python
sql = ["SELECT ... FROM tutor_profiles tp JOIN users u ... WHERE u.account_status = 'active' AND ..."]
p = {}
if q:
    sql.append("AND (u.full_name LIKE :q ESCAPE '\\' OR EXISTS (...subject...) OR EXISTS (...skill...))")
    p["q"] = _like(q)
if a.get("language"):
    sql.append("AND EXISTS (SELECT 1 FROM tutor_languages tl WHERE ... AND tl.language = :language)")
    p["language"] = a["language"]
...
sql.append("ORDER BY " + SORTS.get(a.get("sort"), SORTS["rating"]))
```

Three things to notice:

1. **Parameters, never string pasting.** User input goes in `p` and is referenced as `:q`. SQLite treats
   it purely as data, so `' OR 1=1 --` is searched for literally (there's a test for this). This is the
   defence against **SQL injection**.
2. **`EXISTS (SELECT 1 ...)`** asks "does at least one matching row exist?" It's how you filter on a
   one-to-many relationship (a tutor has many subjects) without duplicating the tutor in the results.
3. **Sorting is chosen from a fixed dictionary** (`SORTS`). User input never becomes SQL text.

The `next_slot` subquery finds each tutor's earliest open future slot. It powers both the "Has free
times" filter and "Soonest free" sort.

Hidden from results: suspended users, unverified emails, tutors who unticked "Show me in search results",
and yourself.

**Fair to new tutors (3.4):** the card shows "New tutor" or "3 sessions, no reviews yet" instead of a
zero rating, and the "Rating" filter only applies to tutors who have reviews.

---

## 8. Step 5: availability

File: `routes/availability.py`. Page: `availability.html` ("My hours").

A tutor adds a slot with a date, start and end, optionally repeated weekly for up to 12 weeks. The server checks:

- 15 to 180 minutes long (micro-tutoring; set in `config.py`)
- in the future
- no overlap with the tutor's other slots. Two ranges overlap when each starts before the other ends:
  `start_time < new_end AND end_time > new_start`

Slot states: `open` → `booked` (when a booking is confirmed) → back to `open` if that booking is cancelled.
A tutor can remove (`removed`) only open slots; booked ones must be cancelled through the booking so the
credit rules apply.

---

## 9. Step 6: the booking state machine

File: `backend/services/bookings.py`. **This is the heart of BEEN.** Read it slowly.

### 9.1 States and allowed moves

```
pending ──accept──► accepted ──confirm (credits reserved)──► confirmed ──complete──► completed
   │  ╲                 │                                      │    ╲
   │   propose──► change_proposed ──learner agrees──► accepted │     dispute──► disputed ──admin──► resolved
   │                    │                                      │
   └─reject/cancel──────┴───────────── cancel ─────────────────┴──cancel (refund or fee)──► cancelled
```

In code it's a dictionary:

```python
TRANSITIONS = {
    "pending":         {"accepted", "rejected", "change_proposed", "cancelled"},
    "change_proposed": {"accepted", "rejected", "cancelled"},
    "accepted":        {"confirmed", "rejected", "cancelled"},
    "confirmed":       {"completed", "cancelled", "disputed"},
    "disputed":        {"resolved"},
    "rejected": set(), "cancelled": set(), "completed": set(), "resolved": set(),
}
```

The final four have no exits. That is how *"a completed booking should not return to a pending state"*
(3.2.2) is guaranteed.

### 9.2 `set_status()`: the only door

Every status change goes through one function:

```python
def set_status(db, b, new_status, note=None):
    old = b["booking_status"]
    if new_status not in TRANSITIONS[old]:
        raise conflict(...)
    cur = db.execute("UPDATE bookings SET booking_status = ? ... WHERE booking_id = ? AND booking_status = ?",
                     (new_status, ..., b["booking_id"], old))
    if cur.rowcount != 1:
        raise conflict("This booking was just changed by someone else. Refresh the page and try again.")
```

`AND booking_status = ?` is **optimistic locking**. Suppose the tutor clicks "Decline" at the same moment
the learner clicks "Cancel". Both loaded the booking as `pending`. The first `UPDATE` matches and changes it.
The second finds no row that is still `pending`, so `rowcount` is 0, and it refuses instead of silently
overwriting.

### 9.3 Each step, mapped to Section 3.5

| Proposal step | Function | What it does |
|---|---|---|
| 1-5. Learner picks tutor, time, subject, request | `create_request()` | Re-checks the slot is open and in the future, the tutor teaches that subject and is active. Calculates credits = ⌈rate × minutes / 60⌉. Inserts `pending`. Notifies the tutor. |
| 6-7. Tutor accepts, rejects or proposes a change | `accept()`, `reject()`, `propose_change()` | `propose_change` stores the tutor's other slot in `proposed_availability_id` |
| 8. Learner confirms any proposed change | `respond_to_proposal()` | Agreeing swaps in the new slot and recalculates credits; declining cancels |
| 9-11. Reserve credits, confirm, lock slot | `confirm()` | See below |
| Completion | `complete()` | Learner confirms after the start time; credits transferred |

### 9.4 `confirm()` line by line

```python
with transaction(db):                                   # all or nothing
    b = load(db, booking_id)
    _require_learner(learner, b)                        # only this booking's learner
    if b["booking_status"] != "accepted": raise ...
    _open_slot(db, b["availability_id"])                # "Availability will be checked again
                                                        #  immediately before confirmation" (3.5)
    credits.reserve(db, b)                              # raises "Not enough credits" if short
    db.execute("UPDATE availability SET availability_status = 'booked' ...")
    set_status(db, b, "confirmed", ...)
    # other learners who requested this slot are rejected and notified
    notify(...)
```

**Three layers stop double-booking:**

1. `_open_slot()` checks the slot is still `open`.
2. `BEGIN IMMEDIATE` means two confirmations can't run at the same time.
3. The `ux_one_confirmed_booking_per_slot` index refuses a second confirmed booking even if 1 and 2 had a bug.

### 9.5 Why services and routes are separate

`routes/bookings.py` is short. Each endpoint reads input and calls a service:

```python
@bp.post("/<int:booking_id>/confirm")
@verified_required
def confirm(booking_id):
    return jsonify(svc.confirm(get_db(), current_user(), booking_id))
```

Keeping rules out of the HTTP layer means `seed.py` can create bookings through the same functions, tests
can check rules in isolation, and if you ever add a mobile app the rules don't move.

### 9.6 `available_actions()`: the server tells the page which buttons to show

`GET /api/bookings/<id>` includes `"actions": ["confirm", "cancel"]`. The booking page just draws those
buttons. The browser never decides what's allowed, and when a button is pressed the service checks
everything again anyway.

---

## 10. Step 7: credits

File: `backend/services/credits.py`. Page: `wallet.html` ("Credits").

### 10.1 Two balances

Each wallet has `available_balance` (spendable) and `reserved_balance` (held for confirmed sessions). Credits
can only be allocated by an admin (1.6.4). They can't be bought, withdrawn or converted. The Top up and
Withdraw buttons are visible but disabled, labelled as a future phase (3.6 lists them; 1.6.4 and 1.6.6 rule
them out for now).

### 10.2 A worked example

Say Arjun has 200 available. Daniel charges 20 credits/hour. Arjun books 60 minutes, so 20 credits.

| Event | Function | Arjun available | Arjun held | Daniel available | Transaction row |
|---|---|---|---|---|---|
| Start | | 200 | 0 | 200 | |
| Arjun confirms | `reserve()` | **180** | **20** | 200 | `reserve 20` |
| Session done, Arjun confirms | `settle(b, 20, 0)` | 180 | **0** | **220** | `transfer 20` |
| *or* cancelled > 24h before | `settle(b, 0, 20)` | **200** | **0** | 200 | `refund 20` |
| *or* admin splits 50% | `settle(b, 10, 10)` | **190** | **0** | **210** | `transfer 10`, `refund 10` |

### 10.3 How each update stays safe

```python
cur = db.execute(
    "UPDATE credit_wallets SET available_balance = available_balance - ?, reserved_balance = reserved_balance + ? "
    "WHERE user_id = ? AND available_balance >= ?", (amount, amount, learner, amount))
if cur.rowcount != 1:
    raise conflict(f"Not enough credits. This session needs {amount} credits.")
```

- `available_balance - ?` is calculated **inside** the database, not read into Python, changed and written
  back. That avoids "lost updates" when two things happen at once.
- `AND available_balance >= ?` is the guard. If the learner can't afford it, no row matches and we raise,
  which rolls back the whole transaction.

**`settle(db, booking, to_tutor, to_learner)`** is one function for every way a booking can end. It first
checks `to_tutor + to_learner == amount`, so credits can't be created or lost by a typo.

### 10.4 A built-in audit

Credits only ever move *between* wallets. So **total allocated = total available + total held**, always.
The admin Overview shows this check ("balanced"), and `test_transaction_history_matches_wallets` tests it
(Section 3.10.3: "Transaction history corresponds with wallet balances").

---

## 11. Step 8: cancellations

`services/bookings.py → cancel()`, using `CANCEL_FREEZE_HOURS = 24` and `LATE_CANCEL_FEE_PERCENT = 50`.

| Booking state when cancelled | Result |
|---|---|
| pending, change proposed, accepted | Cancelled. No credits were held, so nothing moves. |
| confirmed, more than 24 h before | Full refund to the learner |
| confirmed, within 24 h, **learner** cancels | 50% to the tutor as a cancellation fee, 50% refunded |
| confirmed, within 24 h, **tutor** cancels | Full refund **plus** the tutor pays the learner a 50% fee from their own available credits (only what they have, so balances never go negative) |
| session already started | Refused: confirm completion or open a dispute instead |

The slot reopens so someone else can book it. The other party is notified with the exact outcome.

---

## 12. Step 9: disputes

File: `routes/disputes.py`. Pages: `booking.html` ("Report a problem") and `dispute.html`.

1. **Open** (`POST /api/bookings/<id>/dispute`): a learner or tutor, on a confirmed booking whose start time
   has passed. A category and description are required. The booking becomes `disputed`. **Credits are
   frozen** simply by leaving them in `reserved_balance`: a disputed booking can't be completed or cancelled,
   so nothing can move them.
2. **Evidence**: both sides add statements (Figure 3.1's "Submit evidence").
3. **Admin review**: Start review → `under_review`; Ask for more information → `info_requested` and both parties are notified.
4. **Resolve**: the admin picks all to the learner, all to the tutor, or a split, and writes an explanation.
   `settle()` moves the credits, the booking becomes `resolved`, both parties are notified, and the decision
   is recorded in `admin_actions`.

**Privacy:** the admin sees only the records needed (2.7): messages *linked to this booking* and its credit
transactions. Not the parties' other conversations.

---

## 13. Step 10: messages, notifications, reviews, badges, reports

### Messages (`routes/messages.py`, `messages.html`)

- A message has a sender, receiver, optional `booking_id`, content (max 2000 characters) and read status.
- **Spam guard** `_may_message()`: you can start a conversation with a listed tutor, or with someone you
  share a booking or conversation with.
- **Privacy:** `GET /api/messages/<other_id>` only returns messages where *you* are sender or receiver.
- The conversation list uses a SQL `WITH` clause (a named subquery) to pick the latest message per person.
- The page **polls** every 5 seconds for new messages. Simple and reliable; WebSockets would be the upgrade.
- When a booking exists, the message form preselects it, so messages are linked for any future dispute.

### Notifications (`services/notifications.py`)

`notify(db, user_id, type, text, link)` inserts a row. It's called inside the same transaction as the
event, so a notification is only saved if the event itself succeeded. The header polls
`/api/me/summary` every 20 seconds to update the unread counters.

### Reviews (`routes/reviews.py`)

The four checks in Section 3.7.3 are commented in the code: the reviewer was the learner, the booking is
completed, no review exists yet (also enforced by `reviews.booking_id UNIQUE`), and the content passes
validation. Then `refresh_tutor_stats()` recalculates the average.

### Badges (`services/badges.py`)

Section 2.5 says badges must use "transparent and measurable rules". Each rule is one line:

```python
RULES = {
    "first_session": lambda s: s["completed"] >= 1,
    "regular":       lambda s: s["completed"] >= 5,
    "veteran":       lambda s: s["completed"] >= 20,
    "well_rated":    lambda s: s["reviews"] >= 3 and s["rating"] >= 4.5,
    "versatile":     lambda s: s["subjects"] >= 3,
}
```

The same rules are shown to users on the profile page. `refresh_tutor_stats()` **recounts** from bookings
and reviews instead of doing `count + 1`, so the numbers can't drift from reality.

### Reports (`routes/reports.py`)

Anyone verified can report a user or a review. Admins resolve or dismiss with a note, optionally hiding the
review. Hidden reviews stop counting towards the average.

---

## 14. Step 11: administration and performance records

File: `routes/admin.py`. Page: `admin.html`. Every endpoint is `@role_required("admin")`, and every change
calls `log_admin_action()`, viewable under Activity log.

| Tab | What admins can do |
|---|---|
| Overview | Counts, credit balance check, bookings by status, **performance table** |
| Disputes | List and open disputes |
| Reports | Resolve or dismiss reports, hide reviews |
| Users | Search, add credits, verify tutors, suspend or reactivate |
| Reviews | Hide or show any review |
| Modules | Add and edit subjects, deactivate old ones |
| Activity log | Every admin action, who did it and when |

Admin accounts can't be created by public sign-up (3.3). Make one by giving a user the `admin` role in the
database, as `seed.py` does.

**Tutor verification.** Tutors start as "Self-reported profile", with a note that the university hasn't
checked their details (3.3.2). An admin can mark them "Verified by BEEN".

**Performance records.** `after_request` in `backend/__init__.py` writes every API call's method, route,
status code and duration to `request_log`. The Overview shows average and **p95** (95% of requests were faster
than this) per endpoint, and the server error rate. This gives you real numbers for Section 3.10.2. Every
response also carries an `X-Response-Time-ms` header, visible in browser dev tools under Network.

---

## 15. Step 12: the frontend

### 15.1 How a page loads

Every HTML file has the same skeleton:

```html
<header id="site-header"></header>
<main id="app"><p class="loading">Loading…</p></main>
<footer id="site-footer"></footer>
<script type="module" src="/js/pages/search.js"></script>
```

`type="module"` lets scripts `import` from each other and allows top-level `await`. The page script then:

1. `await initPage({ access: "user" })` in `layout.js`: fetches `/api/me`, draws the header, redirects if needed, returns the user.
2. Fetches its own data with `api.get(...)`.
3. Builds the page with `h()` and puts it in `<main>`.

Form pages (login, register, forgot, reset) keep their forms in the HTML, because they're static. Pages
whose content depends on data are built in JavaScript.

### 15.2 `api.js`: one door to the backend

```js
const tutors = await api.get("/api/tutors?q=python");
await api.post(`/api/bookings/${id}/confirm`);
```

It sends the session cookie, adds the `X-Requested-With: BEEN` header (CSRF guard), turns JSON into objects,
and if the server returns an error it **throws** an `ApiError` whose `.message` is the server's sentence.
Pages catch it and show it. All error wording lives in the backend.

### 15.3 `ui.js`: building HTML safely with `h()`

```js
h("a", { class: "btn", href: "/search.html" }, "Find a tutor")
// → <a class="btn" href="/search.html">Find a tutor</a>

h("p", {}, review.review_text)    // review text inserted as TEXT, never as HTML
```

`h()` always inserts strings with `document.createTextNode`. If a review contains
`<script>alert(1)</script>`, it appears as those characters on screen and never runs. That is the defence
against **cross-site scripting (XSS)**. The codebase never puts user data into `innerHTML`.

Other helpers: `render(container, ...nodes)` replaces a container's contents; `handleForm(form, fn)`
disables the submit button while working (stopping double submissions, 3.10.3) and shows errors;
`act(button, fn)` does the same for single buttons; `openDialog()` uses the native `<dialog>` element,
which handles focus and Escape for you.

### 15.4 `layout.js`: header, access rules, counters

`initPage` options:

| Option | Meaning | Used by |
|---|---|---|
| `access: "public"` | Anyone | landing, search, tutor profile |
| `access: "guest"` | Logged out only | login, register |
| `access: "user"` | Must be logged in | dashboard, bookings, wallet... |
| `verified: true` | Email must be verified | messages, booking, dispute, availability |
| `role: "admin"` | Admin only | admin |

These redirects are **convenience, not security**. Someone could delete them in dev tools and would still be
stopped by the backend.

### 15.5 Reading one page: `search.js`

1. Loads subjects and languages for the filter dropdowns.
2. Builds the filter form, pre-filled from the address bar (`?q=...&language=...`).
3. On every input event it waits 250 ms (**debouncing**, so typing "recursion" sends one request, not nine),
   then turns the form into a query string, puts it in the address bar with `history.replaceState` (so
   searches can be bookmarked and shared), and calls `/api/tutors`.
4. `requestNo` ignores slow answers that arrive after newer ones.
5. Draws a `tutorCard()` for each result.

Every other page follows this same shape. `booking.js` is the most involved: it draws one button per
server-provided action, and each button opens a dialog that explains the consequence (e.g. the exact
cancellation fee) before calling the API.

### 15.6 The design (`css/styles.css`)

The look comes from the brand name: **lecture notes**. Blue-ink text on cool paper, a yellow highlighter
for the one thing that needs your attention, and module codes drawn as ticked checklist items, because the
tutor has *been there, done that*.

- **Design tokens** at the top (`--ink`, `--pen`, `--marker`...) are CSS variables. Change one and the whole site follows.
- **Highlighter = your turn.** Yellow is used only for the logo and for things waiting on *you*: unread
  counts and "Confirm to hold credits"-style tags. It keeps one consistent meaning.
- **Typefaces:** Bricolage Grotesque for headings, Atkinson Hyperlegible for body text (designed for
  readability, an accessibility choice). Without internet they fall back to system fonts.
- **Accessibility:** visible focus outlines, labels on every input, `aria-live` regions for changing
  content, `prefers-reduced-motion` respected, layouts that collapse to one column on phones.

---

## 16. One click, traced end to end

Arjun presses **Confirm and hold 20 credits** on booking 12.

```
BROWSER  booking.js → confirmDialog() → user presses "Confirm and hold credits"
         handleForm disables the button, calls
         api.post("/api/bookings/12/confirm")
         → fetch POST, cookie: session=..., header X-Requested-With: BEEN
──────── network ────────
FLASK    before_request: start timer; header present ✓
         URL matched → routes/bookings.py confirm(12)
         @verified_required → current_user() reads session → Arjun, verified ✓
         svc.confirm(db, Arjun, 12)
SERVICE  BEGIN IMMEDIATE
           load booking 12                    status 'accepted' ✓, Arjun is learner ✓
           _open_slot()                       slot still open and in the future ✓
           credits.reserve()                  UPDATE wallet ... WHERE available >= 20 → 1 row ✓
                                              INSERT credit_transactions 'reserve'
           UPDATE availability → 'booked'
           set_status('confirmed')            UPDATE ... WHERE status = 'accepted' → 1 row ✓
           reject other requests for this slot, notify them
           notify Daniel, notify Arjun
         COMMIT
FLASK    jsonify(booking) → 200
         after_request: INSERT request_log (POST, /api/bookings/<int:booking_id>/confirm, 200, 6.3 ms)
──────── network ────────
BROWSER  api.post resolves → dialog closes → toast "Confirmed. Credits are held." → load() redraws the page
         Arjun's Home now shows the session under "Coming up"; Daniel's notification count goes up within 20 s
```

If Arjun had only 5 credits, `reserve()` raises `ApiError(409, "Not enough credits...")`, the transaction
rolls back (nothing changed at all), the error handler returns `{"error": "..."}`, `api.js` throws, and
`handleForm` shows the sentence in red inside the dialog.

---

## 17. Security

Mapped to your review checklist in Section 3.10.4:

| Item | How BEEN handles it | Where |
|---|---|---|
| Password hashing | scrypt with salt via `generate_password_hash` | `routes/auth.py` |
| Email verification | One-time, expiring random tokens | `routes/auth.py` |
| Authentication | Signed session cookie; `HttpOnly`, `SameSite=Lax`, `Secure` on HTTPS | `config.py`, `security.py` |
| Role-based authorisation | `@login_required`, `@verified_required`, `@role_required` | `security.py` |
| Session management | `session.clear()` on login and logout; suspended users logged out on next request | `auth.py`, `security.py` |
| Input validation | Every field checked server-side | `validation.py` |
| Unauthorised record access | Ownership checks on bookings, messages, disputes, notifications | each route |
| Injection | Parameterised SQL everywhere; `LIKE` wildcards escaped; sort options whitelisted | all SQL |
| XSS | `h()` inserts text only; `X-Content-Type-Options: nosniff` | `ui.js`, `__init__.py` |
| CSRF | Custom header required on every state change, plus `SameSite=Lax` cookies | `__init__.py`, `api.js` |
| Secure error handling | Generic 500 message; details only in server logs | `__init__.py` |
| Admin restrictions | Admin can't suspend themselves; all actions logged; only booking-linked messages visible in disputes | `admin.py`, `disputes.py` |
| Brute force | 5 failed logins per email per 10 min, counted in the database | `auth.py` |
| Clickjacking | `X-Frame-Options: DENY` | `__init__.py` |
| File upload | Type checked by content, 400 KB limit, stored in the database (no file paths involved) | `profiles.py`, `config.py` |
| Secrets | Read from environment variables / `.env`, never committed; app refuses to start on Vercel with the default secret key | `config.py`, `__init__.py` |
| Open redirect | `?next=` only followed if it's a local path | `login.js` |

**Before deploying for real:** set `BEEN_SECRET_KEY` to a long random value and keep the test mailbox off
(it shows every email to anyone). On Vercel both are enforced automatically: the app won't start with the
default key, the mailbox is off unless `BEEN_DEV_MAILBOX=1`, and session cookies are HTTPS-only.

---

## 18. Testing

```bash
python -m pytest -v
```

To run the same tests through the Turso client (`backend/turso.py`) instead of a local file:

```bash
BEEN_TEST_DB=turso python -m pytest -v
```

This starts `tests/fake_turso.py`, a pretend Turso server that speaks the same HTTP protocol but stores data
in a local file. If all tests pass both ways, the Turso client behaves exactly like `sqlite3` for everything
BEEN does.

`tests/test_functional.py` gives each test a fresh copy of the demo database. The tests map to Table 3.10.1:

| Proposal test case | Test function |
|---|---|
| Register using valid information | `test_register_with_valid_information` |
| Register using an existing email | `test_register_with_existing_email_is_rejected` |
| Log in using correct credentials | `test_login_with_correct_credentials` |
| Log in using an incorrect password | `test_login_with_incorrect_password_is_rejected` |
| Learner accesses an administrator function | `test_learner_cannot_use_admin_function` |
| Search by subject | `test_search_by_subject` |
| Filter by availability | `test_filter_by_availability` |
| Book an available time | `test_book_an_available_time` |
| Book an unavailable time | `test_book_an_unavailable_time_is_rejected` |
| Confirm without sufficient credits | `test_confirm_without_sufficient_credits_is_prevented` |
| Confirm with sufficient credits | `test_confirm_with_sufficient_credits_reserves_them` |
| Attempt duplicate credit reservation | `test_duplicate_credit_reservation_is_prevented` |
| Complete a session | `test_complete_session_transfers_credits_once` |
| Cancel a booking | `test_cancel_early_gives_full_refund`, `test_late_cancel_by_learner_pays_fee` |
| Submit a dispute | `test_submit_dispute_keeps_credits_frozen` |
| Review an incomplete booking | `test_review_incomplete_booking_is_rejected` |
| Submit a duplicate review | `test_duplicate_review_is_rejected` |
| Administrator resolves a dispute | `test_admin_resolves_dispute` |

Extra tests cover reliability (3.10.3) and security (3.10.4): two learners confirming the same slot,
duplicate requests, completed bookings that can't go back, SQL injection in search, missing CSRF header,
password hashing, an outsider opening someone else's booking, email verification tokens working only once,
and the credit audit.

**Time travel in tests.** Some rules depend on the clock ("can't complete before the session"). Instead of
waiting, `move_to_past()` edits the booking's date in the test database.

**For performance testing (3.10.2)**, run the app, use it (or script requests), then read Admin →
Overview. For concurrent users, a tool like Locust can fire many requests while you watch p95 and errors.

---

## 19. Decisions the proposal left open

These are choices I made where the proposal was silent or ambiguous. Mention them in your report, or change
them: most are one line in `config.py`.

| Topic | Decision | Why |
|---|---|---|
| Credit rate unit | **Per hour**; a session costs ⌈rate × minutes / 60⌉ | Works for 15-minute and 2-hour slots alike |
| Late-cancel fee | **50%** within 24 h (`config.py`) | 3.6.3 says there is a fee but not how much |
| Tutor late cancel | Learner gets a full refund **and** the fee, paid from the tutor's available credits | The learner shouldn't lose out when the tutor cancels |
| When credits are held | When the **learner confirms** after the tutor accepts | Section 3.5's text. Figure 3.1 shows "hold credit" before the tutor decides; I followed the text so credits aren't locked for requests that get declined |
| Who confirms completion | The **learner**, after the start time | Figure 3.1 ("Student: mark session as complete"). Auto-release after a timeout would be a good addition |
| When disputes can open | After the session's start time | Before that, cancelling is the right tool |
| Booking vs transaction states | Split: booking statuses (pending…resolved) and transaction types (reserve, transfer, refund, cancellation_fee, allocation) | 3.6.1 mixes both in one list; separating them keeps each table's meaning clear |
| Admin and messages | Admins see only messages linked to a disputed booking | 2.7: access "limited to information required" |
| Deposit / withdraw | Shown, disabled, labelled "future phase" | 3.6 lists them; 1.6.4 and 1.6.6 exclude them |
| Starting credits | 0; admins allocate. `BEEN_STARTING_CREDITS=100` gives new accounts credits for usability testing | 1.6.4 |
| Email | Stored in the outbox by default; real sending via Gmail SMTP or Resend when configured | Works offline for development, and for real once deployed |
| Extra tables | `tutor_skills`, `dispute_evidence`, `email_tokens`, `outbox`, `request_log` | Needed by features the proposal describes but the ERD didn't include |
| "Session" step | No in-app session room; meeting place or link is a booking field | 1.6.5: sessions happen in person or on an external platform |

---

## 20. Going further

**Exercises** (good for learning the code):

1. Change the late fee to 30%. Which file? Which test needs updating?
2. Add a "Punctual" badge for tutors with 10 sessions and no disputes. Add a row to `badges` in
   `schema.sql` and a rule in `badges.py`.
3. Add a "Session method" filter to search. You'll touch `search.js` and `tutors.py`, but not the database.
4. Let tutors mark a session as delivered, and auto-complete it if the learner doesn't respond in 48 hours.
5. Show a learner's booking count on the tutor's view of a request.

**Future work** your proposal already lists: real payments (replace `credits.allocate` with a payment
webhook), built-in video, calendar sync, AI tutor recommendations, mobile apps, multi-university support.
Larger scale would mean PostgreSQL (the SQL is mostly portable), file storage such as Vercel Blob for
photos, and WebSockets for messages.

---

## 21. API reference

All endpoints return JSON. Errors are `{"error": "message"}`. State-changing requests need the
`X-Requested-With: BEEN` header.

| Method | Path | Who | Purpose |
|---|---|---|---|
| POST | `/api/auth/register` | anyone | Create account |
| POST | `/api/auth/login` · `/logout` | anyone | Start / end session |
| POST | `/api/auth/verify` | anyone with token | Verify email |
| POST | `/api/auth/resend-verification` | user | New verification link |
| POST | `/api/auth/forgot` · `/reset` | anyone | Password reset |
| POST | `/api/auth/change-password` | user | Change password |
| GET | `/api/auth/dev-outbox` | anyone (dev only) | Stored emails |
| GET | `/api/users/<id>/photo` | anyone | Profile photo |
| GET | `/api/me` | anyone | Current user, or `null` |
| PUT | `/api/me` | user | Update details |
| GET | `/api/me/summary` | user | Unread counts |
| POST | `/api/me/avatar` | user | Upload photo |
| PUT | `/api/me/tutor` | verified | Create/update tutor profile |
| GET, POST | `/api/me/availability` | tutor | List / add slots |
| DELETE | `/api/me/availability/<id>` | tutor | Remove an open slot |
| GET | `/api/tutors?q&subject_id&language&max_rate&min_rating&min_sessions&available_on&available_only&sort` | anyone | Search |
| GET | `/api/tutors/<id>` · `/availability` | anyone | Profile, open slots |
| GET | `/api/subjects` · `/api/languages` · `/api/badges` | anyone | Reference data |
| POST | `/api/bookings` | verified | Request a session |
| GET | `/api/bookings?as=learner\|tutor` | user | My bookings |
| GET | `/api/bookings/<id>` | participant/admin | Detail + allowed actions |
| POST | `/api/bookings/<id>/accept` · `/reject` · `/propose` | tutor | Respond to request |
| POST | `/api/bookings/<id>/proposal` | learner | Accept/decline new time |
| POST | `/api/bookings/<id>/confirm` | learner | Confirm, reserve credits |
| POST | `/api/bookings/<id>/cancel` | participant | Cancel (policy applies) |
| POST | `/api/bookings/<id>/complete` | learner | Confirm session happened |
| POST | `/api/bookings/<id>/review` | learner | Rate completed session |
| POST | `/api/bookings/<id>/dispute` | participant | Open dispute |
| GET | `/api/disputes/<id>` | participant/admin | Dispute detail |
| POST | `/api/disputes/<id>/evidence` | participant | Add evidence |
| GET | `/api/wallet` | user | Balances + history |
| GET, POST | `/api/messages` | verified | Conversations / send |
| GET | `/api/messages/<user_id>` | verified | Thread (marks read) |
| GET | `/api/notifications` | user | List |
| POST | `/api/notifications/read-all` · `/<id>/read` | user | Mark read |
| POST | `/api/reports` | verified | Report user or review |
| GET | `/api/admin/overview` | admin | Stats + performance |
| GET | `/api/admin/users` | admin | Search users |
| POST | `/api/admin/users/<id>/status` · `/credits` · `/tutor-verification` | admin | Manage user |
| GET, POST, PUT | `/api/admin/subjects[/<id>]` | admin | Manage modules |
| GET | `/api/admin/disputes` · `/reports` · `/reviews` · `/actions` | admin | Lists |
| POST | `/api/admin/disputes/<id>/status` · `/resolve` | admin | Handle dispute |
| POST | `/api/admin/reports/<id>` | admin | Resolve report |
| POST | `/api/admin/reviews/<id>/status` | admin | Hide/show review |


---

## 22. Running on Vercel: what changed and why

On your laptop, BEEN is one program that runs continuously and keeps its data in `instance/been.db`. Vercel
works differently: it runs your Flask app as a **serverless function**. Each request may start a fresh copy
of the app on any of several servers, the copy is thrown away later, and **nothing written to disk
survives**. Everything below follows from that.

### 22.1 Where Vercel finds things

- **`app.py`** at the top of the project contains `app = create_app()`. Vercel looks for exactly that: a file
  called `app.py` with a variable called `app`.
- **`public/`** is served straight from Vercel's CDN (a network of fast file servers), without running
  Python at all. That's why the frontend folder was renamed. Requests the CDN can't answer, like `/api/...`,
  go to Flask.
- **`requirements.txt`** lists only what the live site needs (Flask, tzdata). pytest moved to
  `requirements-dev.txt`. `.vercelignore` keeps tests and local files out of the upload.

### 22.2 The database: `turso.py`

A SQLite file can't live on Vercel, so the data moves to **Turso**, which hosts SQLite databases online. The
SQL, the schema and every constraint stay identical. Only the connection changes.

`db.connect()` looks at the `DATABASE` setting. A file path gives a normal `sqlite3` connection. A
`libsql://...` URL gives a `TursoConnection` from `backend/turso.py`. That class copies the parts of
`sqlite3` that BEEN uses (`execute`, `executemany`, `executescript`, `fetchone`, `fetchall`, `rowcount`,
`lastrowid`, and rows you read with `row["column"]`), so **no other file had to change**.

How it works inside:

1. `execute(sql, params)` turns the query into JSON and sends it with `POST {url}/v2/pipeline`. Values
   carry their type: `{"type": "integer", "value": "42"}`. Integers travel as strings so very large numbers
   don't lose precision.
2. Turso replies with the column names, rows and `affected_row_count`. The class wraps them in `Row` and
   `Cursor` objects that behave like `sqlite3`'s.
3. **Transactions across HTTP requests.** Each reply includes a **baton**, a ticket for "the same database
   connection". The client sends the latest baton with every request, so `BEGIN IMMEDIATE`, the credit
   updates and `COMMIT` all run on one connection, and `with transaction(db):` keeps its all-or-nothing
   guarantee.
4. Errors come back as `sqlite3.IntegrityError` or `sqlite3.OperationalError`, so code like
   `except sqlite3.IntegrityError:` (catching a duplicate review) works unchanged.

The cost: every query is a network round trip of a few milliseconds instead of a file read. That's why
DEPLOY.md asks you to put the Vercel function in the same region as the database.

### 22.3 Time zones: `clock.py`

Vercel's servers run on UTC, eight hours behind Malaysia. If the code asked the server for the time, a 2pm
session would look like it started at 6am, and the 24-hour cancellation rule would be off by eight hours.
Every `datetime.now()` became `local_now()` from `clock.py`, which always answers in `Asia/Kuala_Lumpur`.
The defaults in `schema.sql` use `datetime('now', '+8 hours')` for the same reason (Malaysia has no daylight
saving, so the offset never changes).

### 22.4 Anything that used memory or disk

| Feature | Before | Now | Why |
|---|---|---|---|
| Failed-login counter | Python dictionary in memory | `login_failures` table | Each server copy has its own memory, so a counter in memory could be dodged |
| Profile photos | Files in `instance/uploads/` | `profile_images` table, served by `/api/users/<id>/photo` | Files disappear on Vercel |
| Email | Stored only | Sent via SMTP or Resend, and recorded with its status | Real users need real email |

### 22.5 Settings from the environment

All settings are read from **environment variables** in `config.py`. On your laptop they come from a
`.env` file, which `env.py` loads before `config.py` runs. On Vercel you enter them in the project settings.
Secrets (database token, email password, secret key) are never in the code or on GitHub.

`config.py` also checks `VERCEL=1`, which Vercel sets automatically, and switches to safe defaults there:
HTTPS-only cookies, test mailbox off, and Flask's static folder off. `create_app()` refuses to start on
Vercel without a real secret key or a Turso database, so a missing setting fails loudly instead of quietly
running insecurely. `ProxyFix` makes Flask trust Vercel's forwarded headers, so generated links say
`https://`.

### 22.6 Commands for the online database: `manage.py`

`manage.py` uses the same settings as the app, so with your Turso details in `.env` it works on the live
database from your laptop: `check` shows table counts, `seed`/`init` create the tables, `create-admin` adds
an administrator, `add-credits` gives an account credits, and `emails` shows whether recent emails were
sent or why they failed.
