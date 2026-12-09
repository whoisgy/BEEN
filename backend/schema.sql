-- =====================================================================
-- BEEN — Been there, done that
-- Data layer: SQLite schema
--
-- Follows the entities in Section 3.8 of the proposal. Names are written
-- in snake_case (UserID -> user_id) because that is the SQL convention.
--
-- Timestamps: datetime('now', '+8 hours') is the current time in Malaysia
-- (UTC+8). Servers such as Vercel run on UTC, so 'localtime' would be wrong
-- there. Keep this in step with backend/clock.py if you change time zone.
--
-- Three kinds of rule live here, in the database itself, so that no bug
-- in the Python code can break them:
--   * CHECK       — a column may only hold sensible values
--   * UNIQUE      — something may only happen once
--   * FOREIGN KEY — a row may only point at rows that exist
-- =====================================================================

PRAGMA foreign_keys = ON;

-- ---------------------------------------------------------------------
-- Users, roles and accounts
-- ---------------------------------------------------------------------
CREATE TABLE users (
    user_id            INTEGER PRIMARY KEY AUTOINCREMENT,
    full_name          TEXT    NOT NULL,
    email              TEXT    NOT NULL UNIQUE COLLATE NOCASE,
    password_hash      TEXT    NOT NULL,
    email_verified     INTEGER NOT NULL DEFAULT 0 CHECK (email_verified IN (0, 1)),
    profile_image      TEXT,
    programme          TEXT,
    year_of_study      INTEGER CHECK (year_of_study IS NULL OR year_of_study BETWEEN 1 AND 8),
    preferred_language TEXT,
    biography          TEXT,
    account_status     TEXT    NOT NULL DEFAULT 'active'
                               CHECK (account_status IN ('active', 'suspended')),
    created_at         TEXT    NOT NULL DEFAULT (datetime('now', '+8 hours')),
    updated_at         TEXT    NOT NULL DEFAULT (datetime('now', '+8 hours'))
);

CREATE TABLE roles (
    role_id   INTEGER PRIMARY KEY,
    role_name TEXT NOT NULL UNIQUE
);

-- A user can hold several roles (a student can be learner AND tutor).
CREATE TABLE user_roles (
    user_role_id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id      INTEGER NOT NULL REFERENCES users(user_id) ON DELETE CASCADE,
    role_id      INTEGER NOT NULL REFERENCES roles(role_id),
    UNIQUE (user_id, role_id)
);

-- One-time tokens for email verification and password reset.
CREATE TABLE email_tokens (
    token_id   INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id    INTEGER NOT NULL REFERENCES users(user_id) ON DELETE CASCADE,
    token      TEXT    NOT NULL UNIQUE,
    purpose    TEXT    NOT NULL CHECK (purpose IN ('verify', 'reset')),
    expires_at TEXT    NOT NULL,
    used_at    TEXT
);

-- Failed logins, for brute-force protection. Kept in the database (not in
-- memory) because on Vercel each request may run on a different server.
CREATE TABLE login_failures (
    failure_id INTEGER PRIMARY KEY AUTOINCREMENT,
    email      TEXT NOT NULL COLLATE NOCASE,
    created_at TEXT NOT NULL DEFAULT (datetime('now', '+8 hours'))
);
CREATE INDEX ix_login_failures ON login_failures(email, created_at);

-- Profile photos, stored in the database as base64 text. Vercel has no
-- permanent disk, so files saved to a folder would disappear.
CREATE TABLE profile_images (
    user_id    INTEGER PRIMARY KEY REFERENCES users(user_id) ON DELETE CASCADE,
    mime_type  TEXT NOT NULL CHECK (mime_type IN ('image/png', 'image/jpeg')),
    data       TEXT NOT NULL,
    updated_at TEXT NOT NULL DEFAULT (datetime('now', '+8 hours'))
);

-- Every email the app sends (or, with no email service set up, only stores).
-- The test mailbox page (/mailbox.html) reads this table during development;
-- status shows whether a real send worked.
CREATE TABLE outbox (
    email_id   INTEGER PRIMARY KEY AUTOINCREMENT,
    to_email   TEXT NOT NULL,
    subject    TEXT NOT NULL,
    body       TEXT NOT NULL,
    status     TEXT NOT NULL DEFAULT 'stored' CHECK (status IN ('stored', 'sent', 'failed')),
    error      TEXT,
    created_at TEXT NOT NULL DEFAULT (datetime('now', '+8 hours'))
);

-- ---------------------------------------------------------------------
-- Tutors and subjects
-- ---------------------------------------------------------------------
CREATE TABLE tutor_profiles (
    tutor_profile_id         INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id                  INTEGER NOT NULL UNIQUE REFERENCES users(user_id) ON DELETE CASCADE,
    biography                TEXT,
    experience               TEXT,
    credit_rate              INTEGER NOT NULL CHECK (credit_rate BETWEEN 1 AND 500), -- credits per hour
    average_rating           REAL    NOT NULL DEFAULT 0,
    total_reviews            INTEGER NOT NULL DEFAULT 0,
    total_completed_sessions INTEGER NOT NULL DEFAULT 0,
    verification_status      TEXT    NOT NULL DEFAULT 'self_reported'
                                     CHECK (verification_status IN ('self_reported', 'verified')),
    is_listed                INTEGER NOT NULL DEFAULT 1 CHECK (is_listed IN (0, 1)),
    created_at               TEXT    NOT NULL DEFAULT (datetime('now', '+8 hours')),
    updated_at               TEXT    NOT NULL DEFAULT (datetime('now', '+8 hours'))
);

CREATE TABLE subjects (
    subject_id     INTEGER PRIMARY KEY AUTOINCREMENT,
    subject_name   TEXT NOT NULL,
    subject_code   TEXT NOT NULL UNIQUE COLLATE NOCASE,
    description    TEXT,
    subject_status TEXT NOT NULL DEFAULT 'active' CHECK (subject_status IN ('active', 'inactive'))
);

CREATE TABLE tutor_subjects (
    tutor_subject_id INTEGER PRIMARY KEY AUTOINCREMENT,
    tutor_profile_id INTEGER NOT NULL REFERENCES tutor_profiles(tutor_profile_id) ON DELETE CASCADE,
    subject_id       INTEGER NOT NULL REFERENCES subjects(subject_id),
    skill_level      TEXT    NOT NULL DEFAULT 'good'
                             CHECK (skill_level IN ('good', 'strong', 'expert')),
    UNIQUE (tutor_profile_id, subject_id)
);

-- Skills are free-text keywords such as "recursion" or "SQL joins".
CREATE TABLE tutor_skills (
    tutor_skill_id   INTEGER PRIMARY KEY AUTOINCREMENT,
    tutor_profile_id INTEGER NOT NULL REFERENCES tutor_profiles(tutor_profile_id) ON DELETE CASCADE,
    skill            TEXT    NOT NULL,
    UNIQUE (tutor_profile_id, skill)
);

CREATE TABLE tutor_languages (
    tutor_language_id INTEGER PRIMARY KEY AUTOINCREMENT,
    tutor_profile_id  INTEGER NOT NULL REFERENCES tutor_profiles(tutor_profile_id) ON DELETE CASCADE,
    language          TEXT    NOT NULL,
    UNIQUE (tutor_profile_id, language)
);

-- A slot of time a tutor is free. Dates are 'YYYY-MM-DD', times 'HH:MM',
-- so plain text comparison sorts them correctly.
CREATE TABLE availability (
    availability_id     INTEGER PRIMARY KEY AUTOINCREMENT,
    tutor_profile_id    INTEGER NOT NULL REFERENCES tutor_profiles(tutor_profile_id) ON DELETE CASCADE,
    available_date      TEXT    NOT NULL,
    start_time          TEXT    NOT NULL,
    end_time            TEXT    NOT NULL,
    availability_status TEXT    NOT NULL DEFAULT 'open'
                                CHECK (availability_status IN ('open', 'booked', 'removed')),
    CHECK (end_time > start_time)
);

-- ---------------------------------------------------------------------
-- Bookings
-- ---------------------------------------------------------------------
CREATE TABLE bookings (
    booking_id               INTEGER PRIMARY KEY AUTOINCREMENT,
    learner_id               INTEGER NOT NULL REFERENCES users(user_id),
    tutor_id                 INTEGER NOT NULL REFERENCES users(user_id),
    subject_id               INTEGER NOT NULL REFERENCES subjects(subject_id),
    availability_id          INTEGER NOT NULL REFERENCES availability(availability_id),
    proposed_availability_id INTEGER REFERENCES availability(availability_id),
    learning_request         TEXT    NOT NULL,
    session_date             TEXT    NOT NULL,
    start_time               TEXT    NOT NULL,
    duration_minutes         INTEGER NOT NULL CHECK (duration_minutes > 0),
    session_method           TEXT    NOT NULL CHECK (session_method IN ('in_person', 'online')),
    session_location         TEXT,
    credit_amount            INTEGER NOT NULL CHECK (credit_amount > 0),
    booking_status           TEXT    NOT NULL DEFAULT 'pending'
        CHECK (booking_status IN ('pending', 'change_proposed', 'accepted', 'rejected',
                                  'confirmed', 'completed', 'cancelled', 'disputed', 'resolved')),
    status_note              TEXT,
    cancelled_by             INTEGER REFERENCES users(user_id),
    created_at               TEXT    NOT NULL DEFAULT (datetime('now', '+8 hours')),
    updated_at               TEXT    NOT NULL DEFAULT (datetime('now', '+8 hours')),
    CHECK (learner_id <> tutor_id)          -- you cannot book yourself
);

-- Double-booking guard: a time slot can belong to at most ONE booking
-- that has reached "confirmed" (or any state after it). If two learners
-- try to confirm the same slot at the same moment, the second INSERT/UPDATE
-- fails here even if the Python check somehow missed it.
CREATE UNIQUE INDEX ux_one_confirmed_booking_per_slot
    ON bookings(availability_id)
    WHERE booking_status IN ('confirmed', 'completed', 'disputed', 'resolved');

-- Duplicate-submission guard: the same learner cannot have two open
-- requests for the same slot (e.g. from double-clicking "Send request").
CREATE UNIQUE INDEX ux_one_open_request_per_learner_slot
    ON bookings(availability_id, learner_id)
    WHERE booking_status IN ('pending', 'change_proposed', 'accepted');

CREATE INDEX ix_bookings_learner ON bookings(learner_id, booking_status);
CREATE INDEX ix_bookings_tutor   ON bookings(tutor_id, booking_status);

-- ---------------------------------------------------------------------
-- Simulated credits
-- ---------------------------------------------------------------------
CREATE TABLE credit_wallets (
    wallet_id         INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id           INTEGER NOT NULL UNIQUE REFERENCES users(user_id) ON DELETE CASCADE,
    available_balance INTEGER NOT NULL DEFAULT 0 CHECK (available_balance >= 0),
    reserved_balance  INTEGER NOT NULL DEFAULT 0 CHECK (reserved_balance >= 0),
    updated_at        TEXT    NOT NULL DEFAULT (datetime('now', '+8 hours'))
);

-- Every movement of credits leaves a row here: the audit trail.
CREATE TABLE credit_transactions (
    transaction_id     INTEGER PRIMARY KEY AUTOINCREMENT,
    booking_id         INTEGER REFERENCES bookings(booking_id),
    sender_id          INTEGER REFERENCES users(user_id),
    receiver_id        INTEGER REFERENCES users(user_id),
    credit_amount      INTEGER NOT NULL CHECK (credit_amount > 0),
    transaction_type   TEXT    NOT NULL CHECK (transaction_type IN
        ('allocation', 'reserve', 'transfer', 'refund', 'cancellation_fee')),
    transaction_status TEXT    NOT NULL DEFAULT 'completed'
                               CHECK (transaction_status IN ('completed', 'failed')),
    note               TEXT,
    created_at         TEXT    NOT NULL DEFAULT (datetime('now', '+8 hours'))
);

-- "Credits should not be reserved or transferred twice for the same
-- session" (Section 3.2.2) — enforced by the database:
CREATE UNIQUE INDEX ux_one_reserve_per_booking
    ON credit_transactions(booking_id) WHERE transaction_type = 'reserve';
CREATE UNIQUE INDEX ux_one_transfer_per_booking
    ON credit_transactions(booking_id) WHERE transaction_type = 'transfer';

-- ---------------------------------------------------------------------
-- Communication
-- ---------------------------------------------------------------------
CREATE TABLE messages (
    message_id      INTEGER PRIMARY KEY AUTOINCREMENT,
    booking_id      INTEGER REFERENCES bookings(booking_id),
    sender_id       INTEGER NOT NULL REFERENCES users(user_id),
    receiver_id     INTEGER NOT NULL REFERENCES users(user_id),
    message_content TEXT    NOT NULL CHECK (length(message_content) BETWEEN 1 AND 2000),
    sent_at         TEXT    NOT NULL DEFAULT (datetime('now', '+8 hours')),
    read_status     INTEGER NOT NULL DEFAULT 0 CHECK (read_status IN (0, 1)),
    CHECK (sender_id <> receiver_id)
);
CREATE INDEX ix_messages_pair ON messages(sender_id, receiver_id, sent_at);

CREATE TABLE notifications (
    notification_id   INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id           INTEGER NOT NULL REFERENCES users(user_id) ON DELETE CASCADE,
    notification_type TEXT    NOT NULL,
    notification_text TEXT    NOT NULL,
    link              TEXT,
    read_status       INTEGER NOT NULL DEFAULT 0 CHECK (read_status IN (0, 1)),
    created_at        TEXT    NOT NULL DEFAULT (datetime('now', '+8 hours'))
);
CREATE INDEX ix_notifications_user ON notifications(user_id, read_status);

-- ---------------------------------------------------------------------
-- Feedback, disputes and moderation
-- ---------------------------------------------------------------------
CREATE TABLE reviews (
    review_id           INTEGER PRIMARY KEY AUTOINCREMENT,
    booking_id          INTEGER NOT NULL UNIQUE REFERENCES bookings(booking_id), -- one review per booking
    learner_id          INTEGER NOT NULL REFERENCES users(user_id),
    tutor_id            INTEGER NOT NULL REFERENCES users(user_id),
    rating              INTEGER NOT NULL CHECK (rating BETWEEN 1 AND 5),
    review_text         TEXT,
    feedback_categories TEXT,   -- comma-separated, e.g. "clear,patient"
    review_status       TEXT    NOT NULL DEFAULT 'visible' CHECK (review_status IN ('visible', 'hidden')),
    created_at          TEXT    NOT NULL DEFAULT (datetime('now', '+8 hours'))
);

CREATE TABLE disputes (
    dispute_id             INTEGER PRIMARY KEY AUTOINCREMENT,
    booking_id             INTEGER NOT NULL UNIQUE REFERENCES bookings(booking_id),
    submitted_by           INTEGER NOT NULL REFERENCES users(user_id),
    dispute_category       TEXT    NOT NULL CHECK (dispute_category IN
        ('no_show', 'session_incomplete', 'quality', 'misconduct', 'other')),
    description            TEXT    NOT NULL,
    dispute_status         TEXT    NOT NULL DEFAULT 'open'
        CHECK (dispute_status IN ('open', 'under_review', 'info_requested', 'resolved')),
    administrator_id       INTEGER REFERENCES users(user_id),
    administrator_decision TEXT,
    tutor_share            INTEGER CHECK (tutor_share IS NULL OR tutor_share BETWEEN 0 AND 100),
    created_at             TEXT    NOT NULL DEFAULT (datetime('now', '+8 hours')),
    resolved_at            TEXT
);

-- "Submit evidence" from both sides (Figure 3.1).
CREATE TABLE dispute_evidence (
    evidence_id INTEGER PRIMARY KEY AUTOINCREMENT,
    dispute_id  INTEGER NOT NULL REFERENCES disputes(dispute_id) ON DELETE CASCADE,
    user_id     INTEGER NOT NULL REFERENCES users(user_id),
    content     TEXT    NOT NULL,
    created_at  TEXT    NOT NULL DEFAULT (datetime('now', '+8 hours'))
);

CREATE TABLE reports (
    report_id       INTEGER PRIMARY KEY AUTOINCREMENT,
    submitted_by    INTEGER NOT NULL REFERENCES users(user_id),
    reported_user   INTEGER REFERENCES users(user_id),
    review_id       INTEGER REFERENCES reviews(review_id),
    report_type     TEXT    NOT NULL CHECK (report_type IN ('user', 'review')),
    description     TEXT    NOT NULL,
    report_status   TEXT    NOT NULL DEFAULT 'open' CHECK (report_status IN ('open', 'resolved', 'dismissed')),
    resolution_note TEXT,
    created_at      TEXT    NOT NULL DEFAULT (datetime('now', '+8 hours')),
    resolved_at     TEXT
);

CREATE TABLE badges (
    badge_id           INTEGER PRIMARY KEY AUTOINCREMENT,
    badge_code         TEXT NOT NULL UNIQUE,
    badge_name         TEXT NOT NULL,
    badge_description  TEXT NOT NULL,
    qualification_rule TEXT NOT NULL   -- human-readable; the logic is in services/badges.py
);

CREATE TABLE tutor_badges (
    tutor_badge_id INTEGER PRIMARY KEY AUTOINCREMENT,
    tutor_id       INTEGER NOT NULL REFERENCES users(user_id) ON DELETE CASCADE,
    badge_id       INTEGER NOT NULL REFERENCES badges(badge_id),
    awarded_at     TEXT    NOT NULL DEFAULT (datetime('now', '+8 hours')),
    UNIQUE (tutor_id, badge_id)
);

CREATE TABLE admin_actions (
    action_id        INTEGER PRIMARY KEY AUTOINCREMENT,
    administrator_id INTEGER NOT NULL REFERENCES users(user_id),
    target_user_id   INTEGER REFERENCES users(user_id),
    action_type      TEXT    NOT NULL,
    description      TEXT    NOT NULL,
    created_at       TEXT    NOT NULL DEFAULT (datetime('now', '+8 hours'))
);

-- "Basic platform activity and performance records" (1.6.3, item 26).
-- One row per API request: how long it took and whether it failed.
CREATE TABLE request_log (
    log_id      INTEGER PRIMARY KEY AUTOINCREMENT,
    method      TEXT    NOT NULL,
    path        TEXT    NOT NULL,
    status_code INTEGER NOT NULL,
    duration_ms REAL    NOT NULL,
    created_at  TEXT    NOT NULL DEFAULT (datetime('now', '+8 hours'))
);

-- ---------------------------------------------------------------------
-- Fixed reference data
-- ---------------------------------------------------------------------
INSERT INTO roles (role_id, role_name) VALUES (1, 'learner'), (2, 'tutor'), (3, 'admin');

INSERT INTO badges (badge_code, badge_name, badge_description, qualification_rule) VALUES
 ('first_session', 'First session',   'Completed a first tutoring session',          'Completed sessions >= 1'),
 ('regular',       'Regular',         'Completed five tutoring sessions',             'Completed sessions >= 5'),
 ('veteran',       'Been there',      'Completed twenty tutoring sessions',           'Completed sessions >= 20'),
 ('well_rated',    'Well rated',      'Kept an average of 4.5 or more',               'Average rating >= 4.5 with at least 3 visible reviews'),
 ('versatile',     'Versatile',       'Taught three or more different subjects',      'Completed sessions in >= 3 distinct subjects');
