"""EmailService: abstraction over email delivery. Logs in dev, SMTP in prod."""

import logging
import smtplib
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText

logger = logging.getLogger(__name__)


class EmailService:
    """Send emails via SMTP. Swap to SES/SendGrid by subclassing or replacing."""

    def __init__(
        self,
        host: str,
        port: int,
        username: str,
        password: str,
        from_addr: str,
        *,
        dry_run: bool = False,
    ) -> None:
        self.host = host
        self.port = port
        self.username = username
        self.password = password
        self.from_addr = from_addr
        # dry_run=True: log only, no real SMTP — used when credentials are absent
        self.dry_run = dry_run or not username

    def send_email(self, to: str, subject: str, body: str) -> None:
        """Send an HTML email. Raises on SMTP failure (Celery handles retry).

        Args:
            to: recipient email address
            subject: email subject line
            body: HTML body content
        """
        if self.dry_run:
            logger.info(
                "DRY-RUN email | to=%s | subject=%s | body_len=%d",
                to,
                subject,
                len(body),
            )
            return

        msg = MIMEMultipart("alternative")
        msg["Subject"] = subject
        msg["From"] = self.from_addr
        msg["To"] = to
        msg.attach(MIMEText(body, "html"))

        with smtplib.SMTP(self.host, self.port, timeout=10) as server:
            server.starttls()
            server.login(self.username, self.password)
            server.sendmail(self.from_addr, to, msg.as_string())

        logger.info("Email sent | to=%s | subject=%s", to, subject)
