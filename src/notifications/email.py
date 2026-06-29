"""Daily run email notifications."""

from __future__ import annotations

import logging
import smtplib
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText

from src.config.settings import Settings

logger = logging.getLogger("sta_leads.notifications.email")


def _sheet_url(settings: Settings) -> str:
    return f"https://docs.google.com/spreadsheets/d/{settings.sta_leads_spreadsheet_id}/edit"


def build_daily_update_email(
    settings: Settings,
    *,
    net_new_count: int,
    related_count: int,
    run_date: str,
) -> tuple[str, str, str]:
    url = _sheet_url(settings)
    subject = f"STA Daily Leads updated — {run_date} ({net_new_count} new leads)"
    text = (
        f"Good morning,\n\n"
        f"The STA Daily Leads sheet was updated on {run_date}.\n\n"
        f"Net-new leads appended: {net_new_count}\n"
        f"Related entities logged: {related_count}\n\n"
        f"Open the sheet: {url}\n\n"
        f"— STA Leads automation"
    )
    html = (
        f"<p>Good morning,</p>"
        f"<p>The <strong>STA Daily Leads</strong> sheet was updated on {run_date}.</p>"
        f"<ul>"
        f"<li>Net-new leads appended: <strong>{net_new_count}</strong></li>"
        f"<li>Related entities logged: <strong>{related_count}</strong></li>"
        f"</ul>"
        f'<p><a href="{url}">Open STA Daily Leads spreadsheet</a></p>'
        f"<p>— STA Leads automation</p>"
    )
    return subject, text, html


def send_daily_update_email(
    settings: Settings,
    *,
    net_new_count: int,
    related_count: int,
    run_date: str,
) -> bool:
    if not settings.notify_email_enabled:
        logger.info("Email notifications disabled (NOTIFY_EMAIL_ENABLED=false)")
        return False

    recipients = settings.notify_email_recipients
    if not recipients:
        logger.warning("No NOTIFY_EMAIL_RECIPIENTS configured; skipping email")
        return False

    if not settings.smtp_user or not settings.smtp_password:
        logger.warning(
            "SMTP credentials missing (SMTP_USER / SMTP_PASSWORD); skipping email. "
            "See SETUP.md for Gmail app password setup."
        )
        return False

    subject, text, html = build_daily_update_email(
        settings,
        net_new_count=net_new_count,
        related_count=related_count,
        run_date=run_date,
    )

    msg = MIMEMultipart("alternative")
    msg["Subject"] = subject
    msg["From"] = settings.notify_email_from or settings.smtp_user
    msg["To"] = ", ".join(recipients)
    msg.attach(MIMEText(text, "plain"))
    msg.attach(MIMEText(html, "html"))

    try:
        with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=30) as server:
            server.starttls()
            server.login(settings.smtp_user, settings.smtp_password)
            server.sendmail(msg["From"], recipients, msg.as_string())
        logger.info("Sent daily update email to %s", ", ".join(recipients))
        return True
    except Exception as exc:
        logger.error("Failed to send daily update email: %s", exc)
        return False
