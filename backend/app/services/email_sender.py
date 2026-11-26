"""Gửi email. EMAIL_MODE=console: chỉ in ra terminal; EMAIL_MODE=smtp: gửi qua SMTP (Mailpit, Gmail...)."""
import html
import logging
import smtplib
from email.message import EmailMessage
from email.utils import formatdate, make_msgid

from app.core.config import get_settings

logger = logging.getLogger("app.email")
if not logger.handlers:
    _h = logging.StreamHandler()
    _h.setFormatter(logging.Formatter("%(levelname)s [email] %(message)s"))
    logger.addHandler(_h)
    logger.setLevel(logging.INFO)
    logger.propagate = False


def _html(body: str) -> str:
    safe = html.escape(body).replace("\n", "<br>")
    return f"<html><body style='font-family:Arial,sans-serif;line-height:1.5'>{safe}</body></html>"


def send_email(to: str, subject: str, body: str) -> None:
    s = get_settings()
    if s.email_mode == "console":
        logger.info("Gửi tới %s | %s\n%s\n%s", to, subject, "-" * 40, body)
        return

    msg = EmailMessage()
    msg["From"] = s.smtp_from
    msg["To"] = to
    msg["Subject"] = subject
    msg["Date"] = formatdate(localtime=True)
    msg["Message-ID"] = make_msgid()
    msg.set_content(body)
    msg.add_alternative(_html(body), subtype="html")

    with smtplib.SMTP(s.smtp_host, s.smtp_port, timeout=10) as smtp:
        if s.smtp_starttls:
            smtp.starttls()
        if s.smtp_user:
            smtp.login(s.smtp_user, s.smtp_password)
        smtp.send_message(msg)
