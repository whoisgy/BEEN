# BEEN: been there, done that

A peer-to-peer micro-tutoring website for university students. Learners book short sessions with
students who have already done the module. The site handles discovery, booking, messaging, simulated
credits, reviews and disputes.

**New here? Read [GUIDE.md](GUIDE.md).** It walks through the whole project step by step.

## Run it

You need Python 3.10 or newer.

```bash
cd BEEN
python -m venv .venv
# Windows:      .venv\Scripts\activate
# macOS/Linux:  source .venv/bin/activate
pip install -r requirements.txt
python run.py --seed
```

Open <http://127.0.0.1:5000>.

| Account | Password | What to try |
|---|---|---|
| `mei@been.test` | `Password123` | Learner: confirm yesterday's session happened, then rate it |
| `arjun@been.test` | `Password123` | Learner with a pending request and an open dispute |
| `aisyah@been.test` | `Password123` | Learner whose request was accepted: confirm it |
| `daniel@been.test` | `Password123` | Tutor: accept Arjun's request, edit your hours |
| `admin@been.test` | `Admin12345` | Admin: resolve the dispute, add credits, see performance |

Emails (verification, password reset) are not really sent. They appear at
<http://127.0.0.1:5000/mailbox.html> and in the terminal.

`python run.py` (without `--seed`) keeps your existing data. `python run.py --seed` resets it.

## Test it

```bash
python -m pytest -v
```

33 tests, matching Table 3.10.1 of the proposal.

## Stack

Python 3 + Flask (backend), SQLite (database), plain HTML, CSS and JavaScript modules (frontend). No build step.
