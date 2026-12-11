"""Sends the fall alert e-mail with Gmail (SMTP with TLS)."""

import logging
import os
import smtplib
from email.message import EmailMessage

from dotenv import load_dotenv

from src.dtos.fall_alert import FallAlert
from src.notifications.template import BRAND_NAME, render_fall_alert_email
from src.paths import ENV_FILE
from src.strings import Email

# GMAIL_USER and GMAIL_APP_PASSWORD are read from the .env (project root or next to Vigia.exe)
load_dotenv(ENV_FILE)

logger = logging.getLogger(__name__)

SMTP_HOST = "smtp.gmail.com"
SMTP_PORT = 465   # SSL/TLS port
SMTP_TIMEOUT = 15


class EmailNotifier:
    """Sends the fall alert with Gmail, using an app password (see the README).

    Args:
        email: Who receives the alerts (the e-mail of the caregiver's account).
    """

    def __init__(self, email: str):
        self.email = email
        self.gmail_user = os.getenv("GMAIL_USER", "")
        self.gmail_app_password = os.getenv("GMAIL_APP_PASSWORD", "")

    def send(self, alert: FallAlert) -> bool:
        """Sends the fall alert e-mail, with the capture attached if there is one.

        Args:
            alert: Information about the fall.

        Returns:
            True if Gmail accepted the e-mail, False if it could not be sent (or the Gmail
            account is not set up).
        """
        if not self.gmail_user or not self.gmail_app_password:
            logger.error("GMAIL_USER / GMAIL_APP_PASSWORD are not set: the alert e-mail was not sent")
            return False

        plain_text, html_content = render_fall_alert_email(
            patient_name=alert.patient_name,
            timestamp=alert.timestamp,
            probability=alert.probability,
            medical_info=alert.medical_notes,
            has_attachment=bool(alert.snapshot),
        )

        msg = EmailMessage()
        msg["From"] = f"{Email.SENDER.format(app=BRAND_NAME)} <{self.gmail_user}>"   # must be the Gmail account
        msg["To"] = self.email
        msg["Subject"] = Email.SUBJECT.format(app=BRAND_NAME, patient=alert.patient_name)
        msg.set_content(plain_text)
        msg.add_alternative(html_content, subtype="html")
        if alert.snapshot:
            msg.add_attachment(alert.snapshot, maintype="image", subtype="jpeg", filename=Email.ATTACHMENT_NAME)

        try:
            with smtplib.SMTP_SSL(SMTP_HOST, SMTP_PORT, timeout=SMTP_TIMEOUT) as smtp:
                smtp.login(self.gmail_user, self.gmail_app_password)
                smtp.send_message(msg)
            logger.info("Alert email sent to %s", self.email)
            return True
        except (smtplib.SMTPException, OSError) as err:
            logger.error("Failed to send email to %s via Gmail: %s", self.email, err)
            return False
