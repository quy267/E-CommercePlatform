"""Unit tests for notification Celery tasks and EmailService."""

import smtplib
from unittest.mock import MagicMock, patch

import pytest

from src.notifications.email_service import EmailService
from src.notifications.tasks import (
    send_order_confirmation,
    send_password_reset,
    send_payment_confirmation,
    send_shipping_notification,
)
from src.notifications.templates import (
    order_confirmation,
    password_reset,
    payment_confirmation,
    shipping_notification,
)


# ---------------------------------------------------------------------------
# EmailService unit tests
# ---------------------------------------------------------------------------


def test_email_service_dry_run_logs_instead_of_sending():
    """When username is empty, EmailService logs and does not call SMTP."""
    svc = EmailService(
        host="smtp.example.com",
        port=587,
        username="",  # empty → dry_run=True automatically
        password="",
        from_addr="noreply@example.com",
    )
    with patch("smtplib.SMTP") as mock_smtp:
        svc.send_email("user@example.com", "Subject", "<p>Body</p>")
        mock_smtp.assert_not_called()


def test_email_service_send_builds_correct_mime():
    """send_email constructs MIMEMultipart and calls SMTP methods."""
    svc = EmailService(
        host="smtp.example.com",
        port=587,
        username="user",
        password="pass",
        from_addr="noreply@example.com",
        dry_run=False,
    )
    # Force dry_run off even though username is set
    svc.dry_run = False

    mock_server = MagicMock()
    mock_smtp_ctx = MagicMock()
    mock_smtp_ctx.__enter__ = MagicMock(return_value=mock_server)
    mock_smtp_ctx.__exit__ = MagicMock(return_value=False)

    with patch("smtplib.SMTP", return_value=mock_smtp_ctx):
        svc.send_email("to@example.com", "Hello", "<p>Hi</p>")

    mock_server.starttls.assert_called_once()
    mock_server.login.assert_called_once_with("user", "pass")
    mock_server.sendmail.assert_called_once()
    call_args = mock_server.sendmail.call_args[0]
    assert call_args[0] == "noreply@example.com"
    assert call_args[1] == "to@example.com"


def test_email_service_raises_on_smtp_error():
    """SMTP failure propagates so Celery can retry."""
    svc = EmailService(
        host="smtp.example.com",
        port=587,
        username="user",
        password="pass",
        from_addr="noreply@example.com",
    )
    svc.dry_run = False

    with patch("smtplib.SMTP", side_effect=smtplib.SMTPException("conn refused")):
        with pytest.raises(smtplib.SMTPException):
            svc.send_email("to@example.com", "Subject", "<p>Body</p>")


# ---------------------------------------------------------------------------
# Template unit tests
# ---------------------------------------------------------------------------


def test_order_confirmation_template_contains_order_id():
    subject, body = order_confirmation("abcd1234efgh", "Alice", "50.00")
    assert "abcd1234" in subject
    assert "abcd1234" in body
    assert "Alice" in body
    assert "50.00" in body


def test_payment_confirmation_template_contains_amount():
    subject, body = payment_confirmation("abcd1234efgh", "Bob", "75.00")
    assert "75.00" in body
    assert "Bob" in body


def test_shipping_notification_template_contains_order_id():
    subject, body = shipping_notification("abcd1234efgh", "Carol")
    assert "abcd1234" in subject
    assert "Carol" in body


def test_password_reset_template_contains_link():
    subject, body = password_reset("Dave", "https://example.com/reset?token=xyz")
    assert "Password Reset" in subject
    assert "https://example.com/reset?token=xyz" in body
    assert "Dave" in body


# ---------------------------------------------------------------------------
# Celery task unit tests (tasks run synchronously via CELERY_TASK_ALWAYS_EAGER)
# ---------------------------------------------------------------------------


@pytest.fixture(autouse=True)
def celery_eager(settings_override):
    """Force Celery tasks to run synchronously in tests."""
    from src.infra.celery_app import celery_app

    celery_app.conf.update(task_always_eager=True, task_eager_propagates=True)
    yield
    celery_app.conf.update(task_always_eager=False)


@pytest.fixture()
def settings_override():
    """Provide test-safe settings values."""
    yield


def test_send_order_confirmation_calls_email_service():
    """Task calls EmailService.send_email with subject and body for the order."""
    with patch(
        "src.notifications.tasks._get_email_service"
    ) as mock_factory:
        mock_svc = MagicMock()
        mock_factory.return_value = mock_svc

        send_order_confirmation.delay(
            order_id="order-id-12345",
            user_email="buyer@example.com",
            user_name="Alice",
            total="99.99",
        )

        mock_svc.send_email.assert_called_once()
        to, subject, body = mock_svc.send_email.call_args[0]
        assert to == "buyer@example.com"
        assert "order-id" in subject.lower() or "order-id"[:8] in subject
        assert "Alice" in body
        assert "99.99" in body


def test_send_payment_confirmation_calls_email_service():
    """Task calls EmailService with payment amount included."""
    with patch("src.notifications.tasks._get_email_service") as mock_factory:
        mock_svc = MagicMock()
        mock_factory.return_value = mock_svc

        send_payment_confirmation.delay(
            order_id="order-id-67890",
            user_email="payer@example.com",
            user_name="Bob",
            amount="49.50",
        )

        mock_svc.send_email.assert_called_once()
        _, _, body = mock_svc.send_email.call_args[0]
        assert "49.50" in body
        assert "Bob" in body


def test_send_shipping_notification_calls_email_service():
    """Task calls EmailService with shipping subject."""
    with patch("src.notifications.tasks._get_email_service") as mock_factory:
        mock_svc = MagicMock()
        mock_factory.return_value = mock_svc

        send_shipping_notification.delay(
            order_id="order-id-11111",
            user_email="shipto@example.com",
            user_name="Carol",
        )

        mock_svc.send_email.assert_called_once()
        to, subject, body = mock_svc.send_email.call_args[0]
        assert to == "shipto@example.com"
        assert "Carol" in body


def test_send_password_reset_builds_correct_link():
    """Task constructs reset link from FRONTEND_URL + token."""
    with patch("src.notifications.tasks._get_email_service") as mock_factory:
        mock_svc = MagicMock()
        mock_factory.return_value = mock_svc

        with patch("src.notifications.tasks.settings", create=True) as mock_settings_mod:
            # Patch the settings import inside the task's local scope
            pass

        # Patch at the config level instead
        with patch("src.core.config.settings") as _:
            pass

        # Use the real settings but with FRONTEND_URL patched via module attr
        import src.notifications.tasks as tasks_module
        original = None
        try:
            from src.core.config import settings as real_settings
            original = real_settings.FRONTEND_URL
            real_settings.FRONTEND_URL = "https://shop.example.com"

            send_password_reset.delay(
                user_id="user-42",
                user_email="reset@example.com",
                user_name="Dave",
                reset_token="tok-abc123",
            )

            mock_svc.send_email.assert_called_once()
            _, _, body = mock_svc.send_email.call_args[0]
            assert "tok-abc123" in body
            assert "Dave" in body
            assert "https://shop.example.com" in body
        finally:
            if original is not None:
                real_settings.FRONTEND_URL = original


def test_send_order_confirmation_retries_on_smtp_failure():
    """Task raises Retry when EmailService raises an exception."""
    from celery.exceptions import Retry

    with patch("src.notifications.tasks._get_email_service") as mock_factory:
        mock_svc = MagicMock()
        mock_svc.send_email.side_effect = smtplib.SMTPException("connection failed")
        mock_factory.return_value = mock_svc

        with pytest.raises((Retry, smtplib.SMTPException)):
            send_order_confirmation.delay(
                order_id="order-retry-test",
                user_email="fail@example.com",
                user_name="Eve",
                total="10.00",
            )
