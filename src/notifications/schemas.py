"""Email message schema for notifications."""

from dataclasses import dataclass


@dataclass
class EmailMessage:
    """Represents an outbound email message."""

    to: str
    subject: str
    body: str
