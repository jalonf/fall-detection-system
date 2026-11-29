"""Tests of the fall-alert e-mail (`src/notifications/`), with the SMTP server mocked.

No test connects to Gmail: `smtplib.SMTP_SSL` is replaced by a mock in every test.
"""

import smtplib
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from src.dtos.fall_alert import FallAlert
from src.notifications import email_notifier
from src.notifications.email_notifier import EmailNotifier
from src.notifications.template import render_fall_alert_email
from src.strings import Email

JPEG = b"\xff\xd8\xff\xe0fake-jpeg-bytes\xff\xd9"
ALERT = FallAlert(patient_name="María", medical_notes="Vértigo", probability=0.87,
                  timestamp="29/11/2026 10:15:00", snapshot=JPEG)


@pytest.fixture
def smtp(monkeypatch):
    """Gmail credentials set and `SMTP_SSL` mocked.

    Returns:
        `open`: the mocked `SMTP_SSL` class; `conn`: the connection it gives inside the `with`.
    """
    monkeypatch.setenv("GMAIL_USER", "alerts@example.com")
    monkeypatch.setenv("GMAIL_APP_PASSWORD", "app-password")
    smtp_ssl = MagicMock(name="SMTP_SSL")
    monkeypatch.setattr(email_notifier.smtplib, "SMTP_SSL", smtp_ssl)
    return SimpleNamespace(open=smtp_ssl, conn=smtp_ssl.return_value.__enter__.return_value)


def _sent_message(smtp):
    smtp.conn.send_message.assert_called_once()
    return smtp.conn.send_message.call_args.args[0]


def test_send_builds_and_sends_the_message(smtp):
    """The e-mail goes to the caregiver, from the Gmail account, through Gmail over TLS."""
    assert EmailNotifier("ana@example.com").send(ALERT) is True

    smtp.open.assert_called_once_with(email_notifier.SMTP_HOST, email_notifier.SMTP_PORT,
                                      timeout=email_notifier.SMTP_TIMEOUT)
    smtp.conn.login.assert_called_once_with("alerts@example.com", "app-password")
    msg = _sent_message(smtp)
    assert msg["To"] == "ana@example.com"
    assert "<alerts@example.com>" in msg["From"]
    assert "María" in msg["Subject"]


def test_message_has_plain_text_and_html_bodies(smtp):
    """The message carries a plain-text and an HTML body with the fall details."""
    EmailNotifier("ana@example.com").send(ALERT)
    msg = _sent_message(smtp)
    plain = msg.get_body(preferencelist=("plain",)).get_content()
    html = msg.get_body(preferencelist=("html",)).get_content()
    for body in (plain, html):
        assert "María" in body
        assert "87.0%" in body
        assert "29/11/2026 10:15:00" in body


def test_capture_is_attached_as_jpeg(smtp):
    """The capture of the fall is attached as a JPEG image, byte for byte."""
    EmailNotifier("ana@example.com").send(ALERT)
    attachments = list(_sent_message(smtp).iter_attachments())
    assert len(attachments) == 1
    assert attachments[0].get_content_type() == "image/jpeg"
    assert attachments[0].get_filename() == Email.ATTACHMENT_NAME
    assert attachments[0].get_content() == JPEG


def test_no_attachment_without_a_capture(smtp):
    """Without a capture the e-mail is still sent, with no attachment."""
    alert = FallAlert(patient_name="María", medical_notes="N/A", probability=0.7, timestamp="now")
    assert EmailNotifier("ana@example.com").send(alert) is True
    assert list(_sent_message(smtp).iter_attachments()) == []


@pytest.mark.parametrize(
    "error",
    [smtplib.SMTPAuthenticationError(535, b"bad credentials"),
     smtplib.SMTPServerDisconnected("gone"),
     OSError("network unreachable")],
    ids=["auth", "disconnected", "network"],
)
def test_smtp_error_returns_false(smtp, error):
    """An SMTP or network error is not raised: `send` returns False."""
    smtp.conn.send_message.side_effect = error
    assert EmailNotifier("ana@example.com").send(ALERT) is False


@pytest.mark.parametrize("missing", ["GMAIL_USER", "GMAIL_APP_PASSWORD"])
def test_missing_credentials_return_false_without_connecting(smtp, monkeypatch, missing):
    """Without the Gmail credentials nothing is sent and no connection is opened."""
    monkeypatch.delenv(missing)
    assert EmailNotifier("ana@example.com").send(ALERT) is False
    smtp.open.assert_not_called()


def test_template_escapes_user_text_in_html():
    """Names and notes typed by users are escaped in the HTML body."""
    _, html = render_fall_alert_email("<script>x</script>", "now", 0.5, "a & b\nc")
    assert "<script>x</script>" not in html
    assert "&lt;script&gt;" in html
    assert "a &amp; b<br>c" in html


@pytest.mark.parametrize(("probability", "shown"), [(-0.2, "0.0%"), (1.7, "100.0%")])
def test_template_clamps_the_confidence(probability, shown):
    """The confidence shown is kept between 0 % and 100 %."""
    plain, _ = render_fall_alert_email("María", "now", probability, "N/A")
    assert shown in plain
