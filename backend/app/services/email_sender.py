"""
app/services/email_sender.py — Abstract email sender + implementations.

Phase MVP-R1.3: email verification for invite-only registration.

Provider selection via EMAIL_PROVIDER env var:
  "fake"     — logs only, never sends real email (default; safe for tests/dev)
  "resend"   — https://resend.com transactional API
  "sendgrid" — SendGrid transactional API
  "smtp"     — SMTP over implicit TLS

Get the configured sender:
  from app.services.email_sender import get_email_sender
  sender = get_email_sender()
  await sender.send_verification(to_email="user@example.com", code="123456")

Never store API keys in code — they come from env/settings only.
"""
from __future__ import annotations

import asyncio
import logging
import smtplib
import ssl
import re
import uuid
from abc import ABC, abstractmethod
from email.message import EmailMessage
from email.utils import formatdate, make_msgid, parseaddr

from app.core.config import settings
from app.services.email_template import verification_content

log = logging.getLogger(__name__)


class EmailSender(ABC):
    """Abstract transactional email sender.

    Implementors must override `send_verification`.
    All methods are async to allow non-blocking HTTP calls.
    """

    @abstractmethod
    async def send_verification(self, to_email: str, code: str) -> None:
        """Send an email verification code to `to_email`.

        Args:
            to_email: recipient address (already normalized/validated)
            code:     6-digit verification code (plaintext)

        Raises:
            RuntimeError: if the underlying provider returns a non-2xx response
        """


# ---------------------------------------------------------------------------
# Fake sender — logs only; used in tests and local dev
# ---------------------------------------------------------------------------

class FakeEmailSender(EmailSender):
    """Never sends real email. Logs the code so manual testing is possible."""

    def __init__(self) -> None:
        self._sent: list[tuple[str, str]] = []   # (to_email, code)

    async def send_verification(self, to_email: str, code: str) -> None:
        self._sent.append((to_email, code))
        log.info('[FakeEmailSender] test verification captured; no email sent')

    @property
    def sent(self) -> list[tuple[str, str]]:
        """All (to_email, code) pairs sent during this instance's lifetime."""
        return list(self._sent)

    def last_code(self, to_email: str) -> str | None:
        """Return the last code sent to `to_email`, or None."""
        for addr, code in reversed(self._sent):
            if addr == to_email:
                return code
        return None


# ---------------------------------------------------------------------------
# Resend provider — https://resend.com
# ---------------------------------------------------------------------------

class ResendEmailSender(EmailSender):
    def __init__(self, api_key: str, from_address: str) -> None:
        self._api_key = api_key
        self._from_address = from_address

    async def send_verification(self, to_email: str, code: str) -> None:
        import httpx  # optional dependency — only installed in production

        subject = "TradingAgents — 邮箱验证码"
        html = (
            f"<p>您的邮箱验证码为：</p>"
            f"<h2 style='letter-spacing:4px'>{code}</h2>"
            f"<p>验证码 10 分钟内有效，请勿泄露给他人。</p>"
        )
        async with httpx.AsyncClient(timeout=10) as client:
            res = await client.post(
                "https://api.resend.com/emails",
                headers={
                    "Authorization": f"Bearer {self._api_key}",
                    "Content-Type": "application/json",
                },
                json={
                    "from": self._from_address,
                    "to": [to_email],
                    "subject": subject,
                    "html": html,
                },
            )
        if res.status_code >= 300:
            raise RuntimeError(f"Resend API returned {res.status_code}")
        log.info("Verification email sent via Resend")


# ---------------------------------------------------------------------------
# SendGrid provider
# ---------------------------------------------------------------------------

class SendGridEmailSender(EmailSender):
    def __init__(self, api_key: str, from_address: str) -> None:
        self._api_key = api_key
        self._from_address = from_address

    async def send_verification(self, to_email: str, code: str) -> None:
        import httpx

        subject = "TradingAgents — 邮箱验证码"
        text = f"您的邮箱验证码为：{code}。验证码 10 分钟内有效，请勿泄露给他人。"
        async with httpx.AsyncClient(timeout=10) as client:
            res = await client.post(
                "https://api.sendgrid.com/v3/mail/send",
                headers={
                    "Authorization": f"Bearer {self._api_key}",
                    "Content-Type": "application/json",
                },
                json={
                    "personalizations": [{"to": [{"email": to_email}]}],
                    "from": {"email": self._from_address},
                    "subject": subject,
                    "content": [{"type": "text/plain", "value": text}],
                },
            )
        if res.status_code >= 300:
            raise RuntimeError(f"SendGrid API returned {res.status_code}")
        log.info("Verification email sent via SendGrid")


class SmtpEmailSender(EmailSender):
    async def send_verification(self, to_email: str, code: str) -> None:
        message = EmailMessage()
        subject, text, html = verification_content(code)
        message['Subject'] = subject
        message['From'] = settings.email_from
        message['To'] = to_email
        message['Date'] = formatdate(localtime=False)
        message['Message-ID'] = make_msgid(domain=parseaddr(settings.email_from)[1].rpartition('@')[2])
        message.set_content(text)
        message.add_alternative(html, subtype='html')

        def send() -> None:
            with smtplib.SMTP_SSL(settings.email_smtp_host, settings.email_smtp_port,
                                  timeout=10, context=ssl.create_default_context()) as client:
                client.login(settings.email_smtp_username, settings.email_smtp_password)
                client.send_message(message)

        await asyncio.to_thread(send)
        log.info('email_accepted provider=smtp message_id=%s', message['Message-ID'])


class EmailDeliveryError(RuntimeError):
    """Safe error; never include provider bodies, email addresses or credentials."""
    def __init__(self, status: int | None = None, retry_after: int = 0):
        self.status = status
        self.retry_after = retry_after
        super().__init__('Email provider did not confirm acceptance')


class BrevoEmailSender(EmailSender):
    """Always transactional. A 201 means accepted, not inbox delivery.

    Retries belong to the durable worker and reuse its UUID idempotency key.
    An ambiguous timeout is never retried with a fresh key or another provider.
    """
    def __init__(self, api_key: str, from_address: str, *, transport=None):
        if not api_key or '\n' in from_address or '\r' in from_address:
            raise ValueError('Valid email configuration required')
        _, address = parseaddr(from_address)
        if not address or '@' not in address:
            raise ValueError('Valid sender address required')
        self.api_key, self.address, self.transport = api_key, address, transport

    async def send_verification(self, to_email: str, code: str) -> None:
        await self.send(to_email, code, str(uuid.uuid4()))

    async def send(self, to_email: str, code: str, job_id: str) -> str | None:
        import httpx
        uuid.UUID(job_id)
        subject, text, html = verification_content(code)
        payload = {
            'sender': {'email': self.address, 'name': settings.email_from_name},
            'to': [{'email': to_email}], 'subject': subject,
            'textContent': text, 'htmlContent': html, 'tags': ['login-otp'],
            'headers': {'IdempotencyKey': job_id, 'X-Mailin-custom': f'otp_job:{job_id}'},
        }
        try:
            async with httpx.AsyncClient(timeout=10, transport=self.transport, follow_redirects=False, trust_env=False) as client:
                response = await client.post('https://api.brevo.com/v3/smtp/email',
                    headers={'api-key': self.api_key, 'Accept': 'application/json'}, json=payload)
        except httpx.HTTPError:
            log.warning('email_acceptance_unknown provider=brevo job_id=%s', job_id)
            raise EmailDeliveryError() from None
        log.info('email_response provider=brevo status=%s job_id=%s', response.status_code, job_id)
        if response.status_code == 400:
            try:
                if response.json().get('code') == 'duplicate_parameter':
                    # Prior attempt may have succeeded. Do not send again.
                    log.warning('email_already_submitted provider=brevo job_id=%s', job_id)
                    return None
            except (ValueError, AttributeError):
                pass
        if response.status_code != 201:
            retry = response.headers.get('Retry-After', '')
            raise EmailDeliveryError(response.status_code, min(600, int(retry)) if retry.isdigit() else 0)
        try:
            message_id = response.json().get('messageId')
        except (ValueError, AttributeError):
            message_id = None
        if not isinstance(message_id, str) or not re.fullmatch(r'<?[A-Za-z0-9._+@=\-]{1,250}>?', message_id):
            # Accepted with invalid metadata: no retry (could duplicate mail).
            log.warning('email_accepted_missing_id provider=brevo job_id=%s', job_id)
            return None
        log.info('email_accepted provider=brevo status=201 job_id=%s message_id=%s', job_id, message_id)
        return message_id


# ---------------------------------------------------------------------------
# Factory
# ---------------------------------------------------------------------------

def get_email_sender() -> EmailSender:
    """Return the configured EmailSender based on EMAIL_PROVIDER setting."""
    provider = getattr(settings, "email_provider", "fake").lower()

    if provider == 'brevo':
        return BrevoEmailSender(settings.email_api_key or '', settings.email_from)

    if provider == "smtp":
        return SmtpEmailSender()

    if provider == "resend":
        api_key = getattr(settings, "email_api_key", None)
        from_addr = getattr(settings, "email_from", "noreply@tradingagents.ai")
        if not api_key:
            raise RuntimeError("EMAIL_API_KEY must be set when EMAIL_PROVIDER=resend")
        return ResendEmailSender(api_key=api_key, from_address=from_addr)

    if provider == "sendgrid":
        api_key = getattr(settings, "email_api_key", None)
        from_addr = getattr(settings, "email_from", "noreply@tradingagents.ai")
        if not api_key:
            raise RuntimeError("EMAIL_API_KEY must be set when EMAIL_PROVIDER=sendgrid")
        return SendGridEmailSender(api_key=api_key, from_address=from_addr)

    if provider == 'fake':
        return FakeEmailSender()
    raise RuntimeError('Unsupported EMAIL_PROVIDER')
