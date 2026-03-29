"""Celery tasks for asynchronous email notifications."""

import logging

from src.infra.celery_app import celery_app
from src.notifications.email_service import EmailService
from src.notifications.templates import (
    order_confirmation,
    password_reset,
    payment_confirmation,
    shipping_notification,
)

logger = logging.getLogger(__name__)


def _get_email_service() -> EmailService:
    """Build EmailService from settings. Deferred import avoids circular imports."""
    from src.core.config import settings

    return EmailService(
        host=settings.SMTP_HOST,
        port=settings.SMTP_PORT,
        username=settings.SMTP_USER,
        password=settings.SMTP_PASSWORD,
        from_addr=settings.EMAIL_FROM,
    )


@celery_app.task(
    bind=True,
    max_retries=3,
    default_retry_delay=60,
    retry_backoff=True,
    name="notifications.send_order_confirmation",
)
def send_order_confirmation(self, order_id: str, user_email: str, user_name: str, total: str) -> None:
    """Send order confirmation email.

    Args:
        order_id: string representation of the order ID
        user_email: recipient email address
        user_name: recipient display name
        total: formatted order total (e.g. "25.00")
    """
    try:
        subject, body = order_confirmation(order_id, user_name, total)
        _get_email_service().send_email(user_email, subject, body)
        logger.info("Order confirmation sent for order %s to %s", order_id, user_email)
    except Exception as exc:
        logger.warning("send_order_confirmation failed for order %s: %s", order_id, exc)
        raise self.retry(exc=exc)


@celery_app.task(
    bind=True,
    max_retries=3,
    default_retry_delay=60,
    retry_backoff=True,
    name="notifications.send_payment_confirmation",
)
def send_payment_confirmation(self, order_id: str, user_email: str, user_name: str, amount: str) -> None:
    """Send payment confirmation email.

    Args:
        order_id: string representation of the order ID
        user_email: recipient email address
        user_name: recipient display name
        amount: formatted payment amount (e.g. "25.00")
    """
    try:
        subject, body = payment_confirmation(order_id, user_name, amount)
        _get_email_service().send_email(user_email, subject, body)
        logger.info("Payment confirmation sent for order %s to %s", order_id, user_email)
    except Exception as exc:
        logger.warning("send_payment_confirmation failed for order %s: %s", order_id, exc)
        raise self.retry(exc=exc)


@celery_app.task(
    bind=True,
    max_retries=3,
    default_retry_delay=60,
    retry_backoff=True,
    name="notifications.send_shipping_notification",
)
def send_shipping_notification(self, order_id: str, user_email: str, user_name: str) -> None:
    """Send shipping notification email.

    Args:
        order_id: string representation of the order ID
        user_email: recipient email address
        user_name: recipient display name
    """
    try:
        subject, body = shipping_notification(order_id, user_name)
        _get_email_service().send_email(user_email, subject, body)
        logger.info("Shipping notification sent for order %s to %s", order_id, user_email)
    except Exception as exc:
        logger.warning("send_shipping_notification failed for order %s: %s", order_id, exc)
        raise self.retry(exc=exc)


@celery_app.task(
    bind=True,
    max_retries=3,
    default_retry_delay=60,
    retry_backoff=True,
    name="notifications.send_password_reset",
)
def send_password_reset(self, user_id: str, user_email: str, user_name: str, reset_token: str) -> None:
    """Send password reset email.

    Args:
        user_id: string representation of the user ID (for logging)
        user_email: recipient email address
        user_name: recipient display name
        reset_token: the one-time reset token to embed in the reset link
    """
    try:
        from src.core.config import settings

        reset_link = f"{settings.FRONTEND_URL}/reset-password?token={reset_token}"
        subject, body = password_reset(user_name, reset_link)
        _get_email_service().send_email(user_email, subject, body)
        logger.info("Password reset email sent to user %s", user_id)
    except Exception as exc:
        logger.warning("send_password_reset failed for user %s: %s", user_id, exc)
        raise self.retry(exc=exc)
