# Deploying BEEN to Vercel, with real email

This takes about 30 to 45 minutes the first time. You'll end up with a live site at
`https://your-project.vercel.app` that sends real verification and password-reset emails.

## What's different on Vercel, and how BEEN handles it

Vercel doesn't run your app as one long-lived program. Each request may start a fresh copy of it on a
different server, and **nothing written to disk is kept**. Four things in the original prototype relied on a
disk or a single server, so they changed:

| Before (laptop) | Problem on Vercel | Now |
|---|---|---|
| Database file `instance/been.db` | The file would vanish | **Turso**: the same SQLite database, hosted online. `backend/turso.py` talks to it over HTTPS |
| Photos saved in `instance/uploads/` | Files would vanish | Photos stored in the database (`profile_images` table) |
| Failed-login counter kept in memory | Each server has its own memory | Counted in the database (`login_failures` table) |
| Emails only stored in the test mailbox | Nobody receives them | **Gmail** (SMTP) or **Resend** sends them for real |

Also: the `frontend/` folder is now called **`public/`**, because that's the folder Vercel serves
directly, and **`app.py`** is the file Vercel looks for. Servers run on UTC, so `backend/clock.py` keeps every
date and time in Malaysia time.

All of these work on your laptop too. With no settings, BEEN still runs exactly as before on a local file.

---

## What you need

- The project pushed to GitHub (see the earlier steps, or the end of this file for updating it)
- A **Vercel** account: sign up at https://vercel.com with your GitHub account. The free Hobby plan is enough.
- A **Turso** account: https://turso.tech. The free plan (100 databases, 5 GB) is plenty.
- A **Gmail** account with **2-Step Verification** turned on. Consider making a separate Gmail just for BEEN.
- Python on your laptop, with the project's packages installed (`pip install -r requirements-dev.txt`)

---

## Step 1: Create the Turso database

1. Sign in at https://app.turso.tech.
2. Create a new database, for example `been`. When it asks for a location, pick the one closest to
   Malaysia (Singapore, `aws-ap-southeast-1`, if offered).
3. On the database's page, copy the **database URL**. It starts with `libsql://`, e.g.
   `libsql://been-yourname.aws-ap-southeast-1.turso.io`.
4. Create a **database token** (often under "Generate Token" or "Create Token"). Choose read and write
   access. Copy it now: it's a long string starting with `ey...`, and you may not be shown it again.

> **Using the command line instead?** With the Turso CLI: `turso db create been`,
> `turso db show been --url`, `turso db tokens create been`.

## Step 2: Put your settings in a `.env` file

In the project folder, copy `.env.example` to a new file named **`.env`** and fill in:

```ini
BEEN_SECRET_KEY=   (see below)
TURSO_DATABASE_URL=libsql://been-yourname.aws-ap-southeast-1.turso.io
TURSO_AUTH_TOKEN=ey...your token...
```

For `BEEN_SECRET_KEY`, generate a random value:

```bash
python -c "import secrets; print(secrets.token_hex(32))"
```

`.env` is listed in `.gitignore`, so your passwords and tokens never go to GitHub.

## Step 3: Create the tables in Turso

From the project folder:

```bash
python manage.py check
```

You should see `Connected to your TURSO database.` and `No tables yet`. Then pick **one** of these:

```bash
python manage.py seed           # tables + the demo accounts and data (good for a demo)
```

or

```bash
python manage.py init           # empty tables
python manage.py create-admin   # then make your own administrator account
```

Both ask you to type `yes`, because they wipe the database. Seeding over the internet takes around half a
minute. Run `python manage.py check` again to see the row counts.

> ⚠️ While `TURSO_DATABASE_URL` is in your `.env`, `python run.py` and `manage.py` use the **online**
> database. `python run.py --seed` would wipe it. To go back to a local file for development, put a `#`
> in front of the two `TURSO_` lines.

## Step 4: Set up email

### Option A: Gmail (no domain needed, recommended for a student project)

1. Go to https://myaccount.google.com/security and make sure **2-Step Verification** is on.
2. Go to https://myaccount.google.com/apppasswords, enter a name such as `BEEN`, and create it.
3. Google shows a 16-character **App Password** once. Copy it (the spaces don't matter).
4. Add to `.env`:

```ini
BEEN_EMAIL_BACKEND=smtp
BEEN_EMAIL_FROM=BEEN <your.address@gmail.com>
SMTP_HOST=smtp.gmail.com
SMTP_PORT=587
SMTP_USERNAME=your.address@gmail.com
SMTP_PASSWORD=abcdefghijklmnop
```

`BEEN_EMAIL_FROM` must use the same Gmail address. Gmail allows about 500 emails a day.

### Option B: Resend (if you own a domain)

Resend is an email API that's built for apps. Its free plan sends 3,000 emails a month, but **to email
anyone other than yourself you must verify a domain you own** in the Resend dashboard (it gives you DNS
records to add). Then:

```ini
BEEN_EMAIL_BACKEND=resend
BEEN_EMAIL_FROM=BEEN <no-reply@yourdomain.com>
RESEND_API_KEY=re_...
```

### Test email from your laptop first

```bash
python run.py
```

Open http://127.0.0.1:5000, register with **a different email address** from the one sending, and check
that inbox (and spam). Then run:

```bash
python manage.py emails
```

It shows each email's status: `sent`, or `failed` with the reason. Fix email problems here before
deploying: it's much quicker than redeploying.

## Step 5: Push the code to GitHub

```bash
git add .
git commit -m "Prepare BEEN for Vercel: Turso, real email"
git push
```

Check on GitHub that `.env` is **not** in the file list.

## Step 6: Import the project into Vercel

1. Go to https://vercel.com/new and **import** your BEEN repository.
2. **Framework preset:** Vercel should detect **Flask** from `app.py`. If it shows "Other", that's fine too.
   Leave the build and output settings empty.
3. Open **Environment Variables** and add each line from your `.env` (name on the left, value on the
   right). At minimum:

   | Name | Value |
   |---|---|
   | `BEEN_SECRET_KEY` | your random string |
   | `TURSO_DATABASE_URL` | `libsql://...` |
   | `TURSO_AUTH_TOKEN` | your token |
   | `BEEN_EMAIL_BACKEND` | `smtp` (or `resend`) |
   | `BEEN_EMAIL_FROM` | `BEEN <your.address@gmail.com>` |
   | `SMTP_HOST` | `smtp.gmail.com` |
   | `SMTP_PORT` | `587` |
   | `SMTP_USERNAME` | your Gmail address |
   | `SMTP_PASSWORD` | the App Password |

   Tip: you can paste the whole contents of `.env` into the first Name box and Vercel splits it into variables.

4. Click **Deploy**. After a minute you get an address like `https://been-abc123.vercel.app`.

## Step 7: Finish the setup

1. **Set the site address for email links.** In Vercel go to your project's Settings, then
   Environment Variables, and add `BEEN_APP_URL` = your production address, e.g. `https://been.vercel.app`
   (no slash at the end). Without it, links are built from whatever address the visitor used, which can be a
   long preview URL.
2. **Put the server near the database.** In Settings, find the **Functions** section and set the function
   region to **Singapore (sin1)**, the same area as your Turso database. Every database query is a network
   trip, so being close makes pages noticeably faster.
3. **Redeploy** so the new settings apply: Deployments, open the latest one, menu, Redeploy.

## Step 8: Test it live

1. Open your site. Log in with a demo account (if you seeded) or your admin account.
2. Log out, register with a real email address you can check, and open the verification email. Look in
   spam the first time: messages from a fresh Gmail account often land there.
3. Click the link. The page should say **Email verified**.
4. Try **Forgot your password?** as well.
5. As admin, give your new account credits (Admin, Users, Add credits) and try a booking.

The test mailbox page is turned off on Vercel, because it would show everyone's links to anyone. To see
email results, run `python manage.py emails` on your laptop: it reads the same Turso database.

---

## When something goes wrong

Start with the logs: open your project in Vercel and go to the **Logs** tab. Python errors and messages such
as `Email to ... failed` appear there.

| What you see | Likely cause | Fix |
|---|---|---|
| Every page shows a Vercel error, and the log says `Set BEEN_SECRET_KEY` | Variable missing | Add it in Settings, Environment Variables, then redeploy |
| The log says `Set TURSO_DATABASE_URL and TURSO_AUTH_TOKEN` | Database variables missing | Add both, redeploy |
| `Turso returned HTTP 401` | Wrong or expired token | Create a new token, update the variable, redeploy |
| `no such table: users` | Tables never created | Run Step 3 with the same URL and token |
| Pages load but have no styling | Static files not found | Check the folder is named `public/` and is pushed to GitHub |
| Email status `failed`, error mentions `534` or `535` | Gmail refused the login | Use an **App Password**, not your normal password; check 2-Step Verification is on |
| Resend error `You can only send testing emails to your own email address` | No verified domain | Verify a domain in Resend, or use Gmail |
| Email links start with `http://` or a preview address | `BEEN_APP_URL` not set | Set it (Step 7) |
| You're logged out after every deploy | `BEEN_SECRET_KEY` changed | Keep the same value for good |
| Variables set but ignored | Set for the wrong environment | Tick **Production** (and Preview if you use it) when adding variables |
| The first request after a while is slow | Cold start: Vercel starting a fresh copy | Normal on the free plan |

## Updating the live site

Every `git push` to your main branch redeploys automatically. If you change `schema.sql`, the live
database won't change by itself: either run `python manage.py seed` / `init` again (this deletes data), or
run the new `ALTER TABLE`/`CREATE TABLE` statements yourself in the Turso dashboard's SQL shell.

## Limits worth knowing

- **Vercel Hobby** is free for personal, non-commercial projects. A university project is fine.
- **Gmail** sends about 500 emails a day, and new accounts may land in spam. For a real launch, use a
  domain with Resend or a similar service.
- **Turso free plan**: 100 databases, 5 GB storage, plenty for this project.
- **Messaging** still checks for new messages every 5 seconds. Each check is a short request, which is
  fine for a demo group but adds up with many users.
