"""Email body templates — f-string based, no Jinja (YAGNI for MVP)."""

from html import escape
from urllib.parse import quote


def order_confirmation(order_id: str, user_name: str, total: str) -> tuple[str, str]:
    """Returns (subject, html_body) for order confirmation email."""
    safe_name = escape(user_name)
    safe_total = escape(total)
    safe_id = escape(order_id[:8])
    subject = f"Order Confirmed #{safe_id}"
    body = (
        f"<h1>Order Confirmed</h1>"
        f"<p>Hi {safe_name},</p>"
        f"<p>Your order <strong>#{safe_id}</strong> for <strong>${safe_total}</strong> has been placed successfully.</p>"
        f"<p>We'll notify you when it ships.</p>"
    )
    return subject, body


def payment_confirmation(order_id: str, user_name: str, amount: str) -> tuple[str, str]:
    """Returns (subject, html_body) for payment confirmation email."""
    safe_name = escape(user_name)
    safe_amount = escape(amount)
    safe_id = escape(order_id[:8])
    subject = f"Payment Received for Order #{safe_id}"
    body = (
        f"<h1>Payment Confirmed</h1>"
        f"<p>Hi {safe_name},</p>"
        f"<p>We received your payment of <strong>${safe_amount}</strong> for order <strong>#{safe_id}</strong>.</p>"
        f"<p>Your order is now being processed.</p>"
    )
    return subject, body


def shipping_notification(order_id: str, user_name: str) -> tuple[str, str]:
    """Returns (subject, html_body) for shipping notification email."""
    safe_name = escape(user_name)
    safe_id = escape(order_id[:8])
    subject = f"Your Order #{safe_id} Has Shipped!"
    body = (
        f"<h1>Order Shipped</h1>"
        f"<p>Hi {safe_name},</p>"
        f"<p>Great news! Your order <strong>#{safe_id}</strong> is on its way.</p>"
        f"<p>You'll receive it soon.</p>"
    )
    return subject, body


def password_reset(user_name: str, reset_link: str) -> tuple[str, str]:
    """Returns (subject, html_body) for password reset email."""
    safe_name = escape(user_name)
    safe_link = quote(reset_link, safe=":/?&=")
    subject = "Password Reset Request"
    body = (
        f"<h1>Password Reset</h1>"
        f"<p>Hi {safe_name},</p>"
        f"<p>We received a request to reset your password. Click the link below to proceed:</p>"
        f'<p><a href="{safe_link}">Reset my password</a></p>'
        f"<p>If you did not request this, you can safely ignore this email.</p>"
        f"<p>This link expires in 1 hour.</p>"
    )
    return subject, body
