"""Privacy-safe delivery alerts. Configure an operator-owned HTTPS receiver."""
import hashlib
import logging
from urllib.parse import urlsplit

import httpx

from app.core.config import settings

from app.services.email_logging import log


class _HideAlertURL(logging.Filter):
    def filter(self, record):
        url = settings.email_alert_webhook_url
        if url and url in record.getMessage():
            record.msg, record.args = 'Email alert receiver HTTP request (URL redacted)', ()
        return True


# httpx's INFO request log otherwise exposes token-bearing receiver URL paths.
logging.getLogger('httpx').addFilter(_HideAlertURL())


async def alert(event: str, reference: str):
    # Only a fixed event enum and opaque digest are sent, never recipient/reason,
    # headers, message content, OTP, subject, provider token or raw webhook body.
    reference = hashlib.sha256(reference.encode()).hexdigest()[:24]
    log.error('email_alert event=%s reference=%s', event, reference)
    url = settings.email_alert_webhook_url
    if not url:
        return  # Log alert only; external notification needs operator setup.
    parsed = urlsplit(url)
    if parsed.scheme != 'https' or not parsed.hostname or parsed.username or parsed.password or parsed.fragment:
        raise RuntimeError('Alert receiver must be an HTTPS URL without userinfo')
    try:
        async with httpx.AsyncClient(timeout=5, follow_redirects=False, trust_env=False) as client:
            response = await client.post(url, json={'service': 'email-otp', 'event': event, 'reference': reference})
        if not 200 <= response.status_code < 300:
            raise RuntimeError('Alert receiver unavailable')
    except httpx.HTTPError:
        raise RuntimeError('Alert receiver unavailable') from None
