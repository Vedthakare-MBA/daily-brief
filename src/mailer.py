"""Deliver the brief. Uses the first option whose secrets are set:

1. Gmail SMTP      -> GMAIL_ADDRESS + GMAIL_APP_PASSWORD   (needs 2-step verification on the Google account)
2. Resend          -> RESEND_API_KEY (+ RECIPIENTS = the email you signed up to Resend with)
3. GitHub issue    -> no setup: posts the brief as an issue in this repo; GitHub emails it to you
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


def send(subject: str, html_body: str, text_body: str, markdown_body: str) -> str:
    if os.environ.get("GMAIL_ADDRESS") and os.environ.get("GMAIL_APP_PASSWORD"):
        _gmail(subject, html_body, text_body)
        return "gmail"
    if os.environ.get("RESEND_API_KEY"):
        _resend(subject, html_body, text_body)
        return "resend"
    if os.environ.get("GITHUB_TOKEN") and os.environ.get("GITHUB_REPOSITORY"):
        return f"github issue {_github_issue(subject, markdown_body)}"
    raise RuntimeError("No delivery method configured")
