"""Email (SMTP) and Telegram alerts configured only via environment variables."""
from __future__ import annotations

import os
import smtplib
from email.message import EmailMessage

import httpx
from loguru import logger


def send_email(subject: str, body: str) -> bool:
    h, to = os.getenv("SMTP_HOST"), os.getenv("ALERT_EMAIL_TO")
    if not (h and to):
        return False
    m = EmailMessage(); m["Subject"], m["From"], m["To"] = subject, os.getenv("SMTP_USER", "mse-quant"), to
    m.set_content(body)
    with smtplib.SMTP(h, int(os.getenv("SMTP_PORT", "587")), timeout=20) as s:
        s.starttls()
        if os.getenv("SMTP_USER"):
            s.login(os.environ["SMTP_USER"], os.getenv("SMTP_PASSWORD", ""))
        s.send_message(m)
    return True

def send_telegram(text: str) -> bool:
    tok, chat = os.getenv("TELEGRAM_BOT_TOKEN"), os.getenv("TELEGRAM_CHAT_ID")
    if not (tok and chat):
        return False
    r = httpx.post(f"https://api.telegram.org/bot{tok}/sendMessage", json={"chat_id": chat, "text": text}, timeout=15)
    return r.status_code == 200

def alert(subject: str, body: str) -> dict:
    out = {}
    for name, fn in (("email", lambda: send_email(subject, body)), ("telegram", lambda: send_telegram(f"{subject}\n{body}"))):
        try:
            out[name] = fn()
        except Exception as e:  # alert failure must never crash the pipeline
            logger.error("alert channel {} failed: {}", name, type(e).__name__)
            out[name] = False
    return out
