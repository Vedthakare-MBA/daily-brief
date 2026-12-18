"""Email delivery. Uses the first option whose secrets are set:

1. Gmail SMTP      -> GMAIL_ADDRESS + GMAIL_APP_PASSWORD   (needs 2-step verification on the Google account)
2. Resend          -> RESEND_API_KEY (+ RECIPIENTS = the email you signed up to Resend with)
Telegram is handled in telegram.py. If neither Telegram nor email is set up, the brief is
posted as a GitHub issue in this repo, and GitHub emails it to you.
"""
from __future__ import annotations

import os
import smtplib
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText

import requests


def _recipients(default: str = "") -> list[str]:
    return [r.strip() for r in (os.environ.get("RECIPIENTS") or default).split(",") if r.strip()]


def _gmail(subject, html_body, text_body):
    sender = os.environ["GMAIL_ADDRESS"]
    to = _recipients(sender)
    msg = MIMEMultipart("alternative")
    msg["Subject"], msg["From"], msg["To"] = subject, f"Daily Brief <{sender}>", ", ".join(to)
    msg.attach(MIMEText(text_body, "plain", "utf-8"))
    msg.attach(MIMEText(html_body, "html", "utf-8"))
    with smtplib.SMTP_SSL("smtp.gmail.com", 465, timeout=60) as smtp:
        smtp.login(sender, os.environ["GMAIL_APP_PASSWORD"])
        smtp.sendmail(sender, to, msg.as_string())


def _resend(subject, html_body, text_body):
    to = _recipients()
    if not to:
        raise RuntimeError("Set the RECIPIENTS secret to the email you used to sign up for Resend")
    r = requests.post(
        "https://api.resend.com/emails",
        headers={"Authorization": f"Bearer {os.environ['RESEND_API_KEY']}"},
        json={"from": os.environ.get("RESEND_FROM") or "Daily Brief <onboarding@resend.dev>",
              "to": to, "subject": subject, "html": html_body, "text": text_body},
        timeout=60,
    )
    r.raise_for_status()


def _github_issue(subject, markdown_body):
    repo, token = os.environ["GITHUB_REPOSITORY"], os.environ["GITHUB_TOKEN"]
    r = requests.post(
        f"https://api.github.com/repos/{repo}/issues",
        headers={"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json"},
        json={"title": subject, "body": markdown_body[:65000]},
        timeout=60,
    )
    r.raise_for_status()
    return r.json().get("html_url")


def send_email(subject: str, html_body: str, text_body: str) -> str | None:
    """Send via Gmail or Resend if configured; return the method used, or None if neither is set up."""
    if os.environ.get("GMAIL_ADDRESS") and os.environ.get("GMAIL_APP_PASSWORD"):
        _gmail(subject, html_body, text_body)
        return "gmail"
    if os.environ.get("RESEND_API_KEY"):
        _resend(subject, html_body, text_body)
        return "resend"
    return None


def post_issue(subject: str, markdown_body: str) -> str:
    return f"github issue {_github_issue(subject, markdown_body)}"
