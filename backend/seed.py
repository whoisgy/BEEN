"""
Demo data, so the site has something in it the moment you start it.

Run:  python run.py --seed      (wipes and recreates instance/been.db)

All accounts use the password  Password123  except the admin (Admin12345).
Dates are relative to *today*, so the demo always has upcoming sessions.
"""
from datetime import date, datetime, timedelta

from werkzeug.security import generate_password_hash
from .clock import local_now, local_today, stamp

from .db import get_db, init_db
from .services import bookings as svc
from .services import credits
from .services.badges import refresh_tutor_stats

SUBJECTS = [
    ("PRG1001", "Programming Principles", "Python basics: variables, loops, functions, files."),
    ("DSA2001", "Data Structures and Algorithms", "Lists, stacks, trees, graphs, sorting, Big-O."),
    ("MTH1002", "Discrete Mathematics", "Logic, sets, proofs, combinatorics, graphs."),
    ("STA1003", "Statistics for Computing", "Probability, distributions, hypothesis testing."),
    ("WEB2003", "Web Development", "HTML, CSS, JavaScript, HTTP, REST APIs."),
    ("DBS2004", "Database Systems", "ER modelling, normalisation, SQL, transactions."),
    ("NET2005", "Computer Networks", "OSI and TCP/IP, routing, subnetting, sockets."),
    ("HCI3001", "Human-Computer Interaction", "User research, prototyping, usability testing."),
    ("ACC1001", "Financial Accounting", "Double entry, ledgers, financial statements."),
    ("ENG1001", "Academic English", "Essay structure, referencing, academic tone."),
]

PEOPLE = [
    # name, email, roles, programme, year, language
    ("BEEN Admin",     "admin@been.test",  ["learner", "admin"], None, None, "English"),
    ("Tan Mei Ling",   "mei@been.test",    ["learner"], "BSc Computer Science", 1, "English"),
    ("Arjun Nair",     "arjun@been.test",  ["learner"], "BSc Software Engineering", 1, "English"),
    ("Nurul Aisyah",   "aisyah@been.test", ["learner"], "BSc Information Technology", 2, "Malay"),
    ("Daniel Wong",    "daniel@been.test", ["learner", "tutor"], "BSc Computer Science", 3, "English"),
    ("Priya Raman",    "priya@been.test",  ["learner", "tutor"], "BSc Data Analytics", 3, "English"),
    ("Hafiz Rahman",   "hafiz@been.test",  ["learner", "tutor"], "BSc Information Technology", 3, "Malay"),
    ("Chloe Lim",      "chloe@been.test",  ["learner", "tutor"], "BA Interactive Design", 2, "English"),
    ("Farid Iskandar", "farid@been.test",  ["learner", "tutor"], "BSc Computer Networking", 4, "Malay"),
    ("Sophie Kaur",    "sophie@been.test", ["learner", "tutor"], "BA English Studies", 2, "English"),
]

TUTORS = {
    "daniel@been.test": dict(
        rate=20, langs=["English", "Mandarin", "Cantonese"],
        subjects=[("PRG1001", "expert"), ("DSA2001", "strong"), ("WEB2003", "strong")],
        skills=["Python", "Recursion", "Debugging", "JavaScript"],
        bio="I took PRG1001 and DSA2001 in my first year and got stuck on recursion for weeks before it "
            "clicked. I explain with small worked examples and let you drive the keyboard.",
        exp="Peer mentor for first-year programming labs, two semesters.",
        times=[("10:00", "11:00"), ("16:00", "16:30")]),
    "priya@been.test": dict(
        rate=15, langs=["English", "Tamil"],
        subjects=[("MTH1002", "expert"), ("STA1003", "strong")],
        skills=["Proofs", "Probability", "Excel", "R"],
        bio="Discrete maths looks scary until you see the patterns. I'll help you set up proofs step by "
            "step and practise past-year style questions.",
        exp="Maths drop-in helper at the library, one year.",
        times=[("14:00", "15:00"), ("19:00", "19:45")]),
    "hafiz@been.test": dict(
        rate=18, langs=["English", "Malay"],
        subjects=[("DBS2004", "expert"), ("WEB2003", "good"), ("NET2005", "good")],
        skills=["SQL joins", "Normalisation", "ERD", "Flask"],
        bio="Databases are my thing. Bring your ERD or the query that won't work and we'll fix it together.",
        exp="Built the database for a student club's event system.",
        times=[("11:00", "12:00"), ("20:00", "21:00")]),
    "chloe@been.test": dict(
        rate=12, langs=["English", "Mandarin"],
        subjects=[("HCI3001", "strong"), ("ENG1001", "good")],
        skills=["Figma", "Usability testing", "Personas", "Report writing"],
        bio="Design student who loves HCI. I can review your wireframes, help plan a usability test, "
            "or tighten up your report.",
        exp=None,
        times=[("13:00", "13:30"), ("17:00", "18:00")]),
    "farid@been.test": dict(
        rate=25, langs=["English", "Malay"],
        subjects=[("NET2005", "expert"), ("PRG1001", "good")],
        skills=["Subnetting", "Packet Tracer", "Wireshark"],
        bio="Final-year networking student. Subnetting in ten minutes flat, promise.",
        exp="CCNA certified. Lab assistant for Computer Networks.",
        times=[("09:00", "10:00")]),
    "sophie@been.test": dict(
        rate=10, langs=["English", "Punjabi"],
        subjects=[("ENG1001", "strong")],
        skills=["Essay structure", "APA referencing", "Paraphrasing"],
        bio="New to tutoring! I can help you plan essays, fix referencing and make your writing sound academic.",
        exp=None,
        times=[("15:00", "15:30")]),
}

REVIEWS = [
    (5, "Finally understand recursion. Daniel drew the call stack and it clicked.", "clear,good_examples"),
    (5, "Patient and well prepared, brought practice questions.", "patient,prepared"),
    (4, "Helpful, ran a little over time but worth it.", "clear"),
    (5, "Saved my assignment. Explained joins with our own tables.", "clear,good_examples"),
    (5, "Great at breaking proofs into steps.", "patient,clear"),
    (4, "Good session, would book again.", "friendly"),
]


def seed(app):
    path = app.config["DATABASE"]
    init_db(path, app.config.get("DATABASE_AUTH_TOKEN"))
    with app.app_context():
        db = get_db()
        ids, subj, slots = {}, {}, {}
        for code, name, desc in SUBJECTS:
            subj[code] = db.execute("INSERT INTO subjects (subject_code, subject_name, description) VALUES (?, ?, ?)",
                                    (code, name, desc)).lastrowid

        for name, email, roles, prog, year, lang in PEOPLE:
            pw = "Admin12345" if "admin" in roles else "Password123"
            uid = db.execute("""INSERT INTO users (full_name, email, password_hash, email_verified, programme,
                                 year_of_study, preferred_language) VALUES (?, ?, ?, 1, ?, ?, ?)""",
                             (name, email, generate_password_hash(pw), prog, year, lang)).lastrowid
            ids[email] = uid
            for r in roles:
                db.execute("INSERT INTO user_roles (user_id, role_id) SELECT ?, role_id FROM roles WHERE role_name = ?",
                           (uid, r))
            credits.ensure_wallet(db, uid)
            if email != "admin@been.test":
                credits.allocate(db, uid, 200, "Starting credits for the pilot")

        today = local_today()
        db.execute("UPDATE credit_transactions SET created_at = ? WHERE transaction_type = 'allocation'",
                   ((today - timedelta(days=30)).isoformat() + " 09:00:00",))
        for email, t in TUTORS.items():
            pid = db.execute("INSERT INTO tutor_profiles (user_id, biography, experience, credit_rate) VALUES (?, ?, ?, ?)",
                             (ids[email], t["bio"], t["exp"], t["rate"])).lastrowid
            for code, level in t["subjects"]:
                db.execute("INSERT INTO tutor_subjects (tutor_profile_id, subject_id, skill_level) VALUES (?, ?, ?)",
                           (pid, subj[code], level))
            for s in t["skills"]:
                db.execute("INSERT INTO tutor_skills (tutor_profile_id, skill) VALUES (?, ?)", (pid, s))
            for lang in t["langs"]:
                db.execute("INSERT INTO tutor_languages (tutor_profile_id, language) VALUES (?, ?)", (pid, lang))
            # Open slots for the next two weeks (every other day, offset per tutor).
            slots[email] = []
            offset = len(slots) % 2
            for d in range(1, 15):
                if (d + offset) % 2:
                    continue
                for start, end in t["times"]:
                    slots[email].append(db.execute(
                        "INSERT INTO availability (tutor_profile_id, available_date, start_time, end_time) VALUES (?, ?, ?, ?)",
                        (pid, (today + timedelta(days=d)).isoformat(), start, end)).lastrowid)

        def past_booking(learner, tutor, code, days_ago, start, minutes, request, complete=True):
            """A session that already happened (bypasses the 'must be in the future' rule on purpose)."""
            pid = db.execute("SELECT tutor_profile_id, credit_rate FROM tutor_profiles WHERE user_id = ?",
                             (ids[tutor],)).fetchone()
            d = (today - timedelta(days=days_ago)).isoformat()
            end = (datetime.strptime(start, "%H:%M") + timedelta(minutes=minutes)).strftime("%H:%M")
            aid = db.execute("INSERT INTO availability (tutor_profile_id, available_date, start_time, end_time, "
                             "availability_status) VALUES (?, ?, ?, ?, 'booked')", (pid[0], d, start, end)).lastrowid
            bid = db.execute("""INSERT INTO bookings (learner_id, tutor_id, subject_id, availability_id, learning_request,
                    session_date, start_time, duration_minutes, session_method, session_location, credit_amount,
                    booking_status, status_note) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'in_person', 'Library level 2', ?,
                    'confirmed', 'Confirmed. Credits are reserved until the session is complete.')""",
                    (ids[learner], ids[tutor], subj[code], aid, request, d, start, minutes,
                     svc.credits_for(pid[1], minutes))).lastrowid
            b = svc.load(db, bid)
            credits.reserve(db, b)
            if complete:
                credits.settle(db, b, b["credit_amount"], 0, note="Session completed")
                db.execute("UPDATE bookings SET booking_status = 'completed', status_note = "
                           "'Completed. Credits were transferred to the tutor.' WHERE booking_id = ?", (bid,))
            # Backdate the records so the history looks real.
            db.execute("UPDATE credit_transactions SET created_at = ? WHERE booking_id = ? AND transaction_type = 'reserve'",
                       (f"{(today - timedelta(days=days_ago + 2)).isoformat()} 20:00:00", bid))
            db.execute("UPDATE credit_transactions SET created_at = ? WHERE booking_id = ? AND transaction_type <> 'reserve'",
                   (f"{d} {end}:00", bid))
            db.execute("UPDATE bookings SET created_at = ?, updated_at = ? WHERE booking_id = ?",
                       (f"{d} 08:00:00", f"{d} {end}:00", bid))
            return bid

        history = [
            ("mei@been.test", "daniel@been.test", "PRG1001", 20, "Stuck on recursive functions for Lab 4."),
            ("arjun@been.test", "daniel@been.test", "DSA2001", 16, "Need help understanding linked lists."),
            ("mei@been.test", "daniel@been.test", "PRG1001", 12, "File handling and exceptions before the quiz."),
            ("mei@been.test", "hafiz@been.test", "DBS2004", 10, "Normalising my assignment schema to 3NF."),
            ("aisyah@been.test", "priya@been.test", "MTH1002", 9, "Proof by induction practice."),
            ("arjun@been.test", "priya@been.test", "STA1003", 6, "Hypothesis testing past-year questions."),
            ("aisyah@been.test", "daniel@been.test", "WEB2003", 5, "Fetch API and promises in JavaScript."),
            ("arjun@been.test", "chloe@been.test", "HCI3001", 4, "Planning a usability test for our prototype."),
        ]
        reviewed = []
        for i, (lrn, tut, code, ago, req) in enumerate(history):
            bid = past_booking(lrn, tut, code, ago, "14:00", 60, req)
            if i < len(REVIEWS):
                rating, text, cats = REVIEWS[i]
                db.execute("INSERT INTO reviews (booking_id, learner_id, tutor_id, rating, review_text, "
                           "feedback_categories, created_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
                           (bid, ids[lrn], ids[tut], rating, text, cats,
                            (today - timedelta(days=ago - 1)).isoformat() + " 10:00:00"))
            reviewed.append(tut)

        # Waiting for Mei to confirm completion (session was yesterday).
        past_booking("mei@been.test", "hafiz@been.test", "DBS2004", 1, "11:00", 60,
                     "Writing SQL queries with GROUP BY and HAVING.", complete=False)

        # An open dispute (for the admin demo).
        disputed = past_booking("arjun@been.test", "farid@been.test", "NET2005", 2, "09:00", 60,
                                "Subnetting practice for the midterm.", complete=False)
        db.execute("UPDATE bookings SET booking_status = 'disputed', status_note = "
                   "'Disputed. Credits are frozen until an administrator decides.' WHERE booking_id = ?", (disputed,))
        did = db.execute("INSERT INTO disputes (booking_id, submitted_by, dispute_category, description) VALUES "
                         "(?, ?, 'no_show', ?)", (disputed, ids["arjun@been.test"],
                         "I waited at the library for 30 minutes and the tutor didn't come or reply to messages.")).lastrowid
        db.execute("UPDATE disputes SET created_at = ? WHERE dispute_id = ?",
                   ((today - timedelta(days=2)).isoformat() + " 10:15:00", did))
        db.execute("INSERT INTO dispute_evidence (dispute_id, user_id, content, created_at) VALUES (?, ?, ?, ?)",
                   (did, ids["farid@been.test"], "I was at Library level 3, not level 2. I messaged at 9:05.",
                    (today - timedelta(days=1)).isoformat() + " 18:40:00"))
        db.execute("INSERT INTO messages (booking_id, sender_id, receiver_id, message_content, sent_at) VALUES "
                   "(?, ?, ?, ?, ?)", (disputed, ids["farid@been.test"], ids["arjun@been.test"],
                   "I'm here at the library, where are you?",
                   (today - timedelta(days=2)).isoformat() + " 09:05:00"))

        for t in set(reviewed) | {"farid@been.test"}:
            refresh_tutor_stats(db, ids[t])

        # Current activity, created through the real service functions.
        user = lambda e: {"user_id": ids[e], "full_name": next(p[0] for p in PEOPLE if p[1] == e)}
        # Mei: confirmed upcoming session with Daniel.
        b = svc.create_request(db, user("mei@been.test"), slots["daniel@been.test"][2], subj["DSA2001"],
                               "Binary search trees: insertion and deletion. I have the lecture slides ready.",
                               "online", "Google Meet link to follow")
        svc.accept(db, user("daniel@been.test"), b["booking_id"])
        svc.confirm(db, user("mei@been.test"), b["booking_id"])
        # Arjun: pending request waiting for Daniel.
        svc.create_request(db, user("arjun@been.test"), slots["daniel@been.test"][4], subj["PRG1001"],
                           "Can you go through list comprehensions and dictionaries with me?", "in_person",
                           "Library level 2")
        # Aisyah: Priya accepted, Aisyah still needs to confirm.
        b = svc.create_request(db, user("aisyah@been.test"), slots["priya@been.test"][1], subj["MTH1002"],
                               "Graph theory questions from tutorial 7.", "in_person", "Learning commons")
        svc.accept(db, user("priya@been.test"), b["booking_id"])

        for sender, receiver, text in [
            ("mei@been.test", "daniel@been.test", "Hi Daniel! Are you okay doing BSTs online? I'm off campus that day."),
            ("daniel@been.test", "mei@been.test", "Sure, online works. Bring one deletion example you found confusing."),
            ("mei@been.test", "daniel@been.test", "Will do, thanks!"),
        ]:
            db.execute("INSERT INTO messages (sender_id, receiver_id, message_content, read_status, sent_at) "
                       "VALUES (?, ?, ?, ?, ?)",
                       (ids[sender], ids[receiver], text, 1 if receiver == "daniel@been.test" else 0,
                        stamp(local_now() - timedelta(hours=3))))
    print("Seeded", "the Turso database" if path.startswith(("libsql", "http")) else path)
    print("Log in as mei@been.test / Password123 (learner), daniel@been.test / Password123 (tutor),")
    print("or admin@been.test / Admin12345 (administrator).")
