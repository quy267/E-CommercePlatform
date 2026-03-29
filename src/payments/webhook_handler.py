"""Stripe webhook signature verification and event parsing."""

import stripe
from fastapi import HTTPException


def verify_and_parse_webhook(
    payload: bytes, sig_header: str | None, webhook_secret: str
) -> stripe.Event:
    """Verify Stripe signature and parse event. Raises HTTP 400 on invalid sig."""
    if not sig_header:
        raise HTTPException(status_code=400, detail="Missing Stripe-Signature header")
    try:
        return stripe.Webhook.construct_event(payload, sig_header, webhook_secret)
    except stripe.error.SignatureVerificationError:
        raise HTTPException(status_code=400, detail="Invalid webhook signature")
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid webhook payload")
