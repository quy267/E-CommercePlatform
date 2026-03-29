"""Email body templates — f-string based, no Jinja (YAGNI for MVP)."""


def order_confirmation(order_id: str, user_name: str, total: str) -> tuple[str, str]:
    """Returns (subject, html_body) for order confirmation email."""
    subject = f"Order Confirmed #{order_id[:8]}"
    body = (
        f"<h1>Order Confirmed</h1>"
        f"<p>Hi {user_name},</p>"
        f"<p>Your order <strong>#{order_id[:8]}</strong> for <strong>${total}</strong> has been placed successfully.</p>"
        f"<p>We'll notify you when it ships.</p>"
    )
    return subject, body


def payment_confirmation(order_id: str, user_name: str, amount: str) -> tuple[str, str]:
    """Returns (subject, html_body) for payment confirmation email."""
    subject = f"Payment Received for Order #{order_id[:8]}"
    body = (
        f"<h1>Payment Confirmed</h1>"
        f"<p>Hi {user_name},</p>"
        f"<p>We received your payment of <strong>${amount}</strong> for order <strong>#{order_id[:8]}</strong>.</p>"
        f"<p>Your order is now being processed.</p>"
    )
    return subject, body


def shipping_notification(order_id: str, user_name: str) -> tuple[str, str]:
    """Returns (subject, html_body) for shipping notification email."""
    subject = f"Your Order #{order_id[:8]} Has Shipped!"
    body = (
        f"<h1>Order Shipped</h1>"
        f"<p>Hi {user_name},</p>"
        f"<p>Great news! Your order <strong>#{order_id[:8]}</strong> is on its way.</p>"
        f"<p>You'll receive it soon.</p>"
    )
    return subject, body


def password_reset(user_name: str, reset_link: str) -> tuple[str, str]:
    """Returns (subject, html_body) for password reset email."""
    subject = "Password Reset Request"
    body = (
        f"<h1>Password Reset</h1>"
        f"<p>Hi {user_name},</p>"
        f"<p>We received a request to reset your password. Click the link below to proceed:</p>"
        f"<p><a href='{reset_link}'>Reset my password</a></p>"
        f"<p>If you did not request this, you can safely ignore this email.</p>"
        f"<p>This link expires in 1 hour.</p>"
    )
    return subject, body
