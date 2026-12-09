"""
Sending email for real.

Which service is used depends on BEEN_EMAIL_BACKEND:

  outbox  (default) Don't send. Store the email in the `outbox` table and print
          it. Good for development: open /mailbox.html to click the links.
  smtp    Send through any SMTP server. With Gmail: SMTP_HOST=smtp.gmail.com,
          SMTP_PORT=587, SMTP_USERNAME=your Gmail address, SMTP_PASSWORD=a Gmail
          *App Password* (needs 2-Step Verification). Works without owning a
          domain. Gmail allows about 500 emails a day.
  resend  Send through Resend's HTTP API (RESEND_API_KEY). To email anyone you
          must verify a domain you own in Resend; without one, Resend only
          delivers to your own address.

Every email is also recorded in the outbox table with status sent/failed,
so you can see what went wrong.

IMPORTANT: call send_email() OUTSIDE `with transaction(db):`. Sending can
take a second or two, and the database shouldn't stay locked while we wait
for Gmail. The routes in auth.py commit first, then send.
"""
import html
import json
import smtplib
import ssl
import urllib.error
import urllib.request
from email.message import EmailMessage
from email.utils import parseaddr

from flask import current_app


def _html_version(body):
    """A simple HTML copy of the plain-text email, with links clickable."""
    parts = []
    for line in body.split("\n"):
        safe = html.escape(line)
        if line.startswith(("http://", "https://")):
            safe = (f'<a href="{safe}" style="display:inline-block;background:#2747d8;color:#fff;'
                    f'padding:10px 16px;border-radius:6px;text-decoration:none;font-weight:bold">Open link</a>'
                    f'<br><span style="color:#5a6681;font-size:12px">{safe}</span>')
        parts.append(safe)
    return ('<div style="font-family:Arial,sans-serif;font-size:15px;line-height:1.5;color:#17213b">'
            + "<br>".join(parts) + "</div>")


def _send_smtp(cfg, to, subject, body):
    msg = EmailMessage()
    msg["From"] = cfg["EMAIL_FROM"]
    msg["To"] = to
    msg["Subject"] = subject
    msg.set_content(body)
    msg.add_alternative(_html_version(body), subtype="html")

    context = ssl.create_default_context()
    if cfg["SMTP_PORT"] == 465:          # implicit TLS
        with smtplib.SMTP_SSL(cfg["SMTP_HOST"], 465, timeout=10, context=context) as s:
            s.login(cfg["SMTP_USERNAME"], cfg["SMTP_PASSWORD"])
            s.send_message(msg)
    else:                                # 587: plain connection upgraded with STARTTLS
        with smtplib.SMTP(cfg["SMTP_HOST"], cfg["SMTP_PORT"], timeout=10) as s:
            s.starttls(context=context)
            s.login(cfg["SMTP_USERNAME"], cfg["SMTP_PASSWORD"])
            s.send_message(msg)


def _send_resend(cfg, to, subject, body):
    payload = json.dumps({"from": cfg["EMAIL_FROM"], "to": [to], "subject": subject,
                          "text": body, "html": _html_version(body)}).encode()
    req = urllib.request.Request("https://api.resend.com/emails", data=payload, method="POST", headers={
        "Authorization": f"Bearer {cfg['RESEND_API_KEY']}",
        "Content-Type": "application/json",
        "User-Agent": "BEEN/1.0",
    })
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            resp.read()
    except urllib.error.HTTPError as e:
        raise RuntimeError(f"Resend said {e.code}: {e.read()[:300].decode('utf-8', 'replace')}") from None


def send_email(db, to_email, subject, body):
    """Send (or store) one email. Returns True if it was sent or stored, False if sending failed.
    Never raises: a broken email service shouldn't break sign-up."""
    cfg = current_app.config
    backend = cfg["EMAIL_BACKEND"]
    status, error = "stored", None

    if backend in ("smtp", "resend"):
        try:
            if not parseaddr(to_email)[1]:
                raise ValueError("Invalid recipient address")
            (_send_smtp if backend == "smtp" else _send_resend)(cfg, to_email, subject, body)
            status = "sent"
        except Exception as e:   # log it, record it, carry on
            status, error = "failed", str(e)[:500]
            current_app.logger.error("Email to %s failed: %s", to_email, error)
    elif not cfg.get("TESTING"):
        print(f"\n--- EMAIL to {to_email} ---\n{subject}\n\n{body}\n---------------------------\n")

    db.execute("INSERT INTO outbox (to_email, subject, body, status, error) VALUES (?, ?, ?, ?, ?)",
               (to_email, subject, body, status, error))
    return status != "failed"
