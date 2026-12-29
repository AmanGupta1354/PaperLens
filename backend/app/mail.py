"""Sends the confirmation and password emails over SMTP, when it's set up."""

import logging
import smtplib
import ssl
from concurrent.futures import ThreadPoolExecutor
from email.message import EmailMessage
from email.utils import formatdate, make_msgid, parseaddr

from .config import Settings

log = logging.getLogger("paperlens.mail")

CONFIRM = """Welcome to PaperLens.

Open this link to confirm your email address. It works for 24 hours:

{link}

If you didn't create an account, ignore this email.
"""
RESET = """Someone asked to reset the password of your PaperLens account.

Open this link to choose a new password. It works for 1 hour:

{link}

If it wasn't you, ignore this email. Your password stays the same.
"""


def confirm_link(settings: Settings, token: str) -> str:
    # The part after # never leaves the browser, so the secret doesn't end up in any server's log.
    return f"{settings.public_url.rstrip('/')}/confirm-email#{token}"


def reset_link(settings: Settings, token: str) -> str:
    return f"{settings.public_url.rstrip('/')}/reset-password#{token}"


class Mailer:
    def __init__(self, settings: Settings):
        self._settings = settings
        self._pool = ThreadPoolExecutor(max_workers=2, thread_name_prefix="mail")

    @property
    def ready(self) -> bool:
        return self._settings.mail_ready

    def send_confirmation(self, to: str, token: str) -> None:
        self._queue(to, "Confirm your email address", CONFIRM.format(link=confirm_link(self._settings, token)))

    def send_reset(self, to: str, token: str) -> None:
        self._queue(to, "Choose a new password", RESET.format(link=reset_link(self._settings, token)))

    def _queue(self, to: str, subject: str, text: str) -> None:
        # In the background, so the answer takes the same time whether the account exists or not.
        self._pool.submit(self._send, to, subject, text)

    def _send(self, to: str, subject: str, text: str) -> None:
        settings = self._settings
        message = EmailMessage()
        sender = settings.mail_from or settings.smtp_user
        message["From"], message["To"], message["Subject"] = sender, to, subject
        # Spam filters distrust an email without these two.
        message["Date"] = formatdate()
        message["Message-ID"] = make_msgid(domain=parseaddr(sender)[1].rpartition("@")[2] or "paperlens")
        message.set_content(text)
        try:
            context = ssl.create_default_context()
            if settings.smtp_port == 465:
                server = smtplib.SMTP_SSL(settings.smtp_host, settings.smtp_port, timeout=20, context=context)
            else:
                server = smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=20)
            with server:
                if settings.smtp_port != 465 and settings.smtp_tls:
                    server.starttls(context=context)
                if settings.smtp_user:
                    server.login(settings.smtp_user, settings.smtp_password.get_secret_value())
                server.send_message(message)
        except (OSError, smtplib.SMTPException) as error:
            # Neither the address nor the link belongs in the log.
            log.error("An email couldn't be sent: %s", type(error).__name__)

    def close(self) -> None:
        self._pool.shutdown(wait=False, cancel_futures=True)
