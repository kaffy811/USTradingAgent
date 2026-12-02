"""Brevo transactional receipts: header authentication and replay deduplication."""
import hashlib
import hmac
import json
import logging
import re

from fastapi import APIRouter, HTTPException, Request, Response

from app.core.config import settings
from app.core.database import get_redis
from app.services.email_monitor import alert

router = APIRouter()
log = logging.getLogger(__name__)
EVENTS = {'request', 'delivered', 'deferred', 'hard_bounce', 'soft_bounce', 'blocked', 'spam', 'invalid', 'error'}
FAILURES = EVENTS - {'request', 'delivered'}


@router.post('/api/webhooks/brevo', status_code=204)
async def brevo_receipt(request: Request):
    secret = settings.brevo_webhook_token
    if len(secret) < 32:
        raise HTTPException(404)
    if not hmac.compare_digest(request.headers.get('authorization', '').encode(), ('Bearer ' + secret).encode()):
        raise HTTPException(401)
    raw = bytearray()
    async for chunk in request.stream():
        raw.extend(chunk)
        if len(raw) > 32768:
            raise HTTPException(413)
    try:
        body = json.loads(raw)
        event = body['event']
        event = {'hardBounce': 'hard_bounce', 'softBounce': 'soft_bounce'}.get(event, event)
        message_id = body['message-id']
        stamp = body.get('ts_event', body.get('ts', 0))
        if not isinstance(event, str) or not isinstance(message_id, str) or not re.fullmatch(r'<?[A-Za-z0-9._+@=\-]{1,250}>?', message_id):
            raise ValueError()
        if type(stamp) is not int or stamp < 0:
            raise ValueError()
    except (ValueError, KeyError, TypeError):
        raise HTTPException(400, 'Invalid delivery event') from None
    if event not in EVENTS:
        return Response(status_code=204)
    # Keep event history independent: a late `request` cannot overwrite a bounce
    # or delivered state. Never store the original payload or recipient address.
    digest = hashlib.sha256(message_id.strip('<>').encode()).hexdigest()
    key = f'ta:{settings.app_env}:auth:email:receipt:{digest}:{event}:{stamp}'
    redis = get_redis()
    if redis is None:
        raise HTTPException(503)
    try:
        if await redis.get(key):
            return Response(status_code=204)
        # No early permanent dedup marker: a failed alert must remain retryable.
        if not await redis.set(key + ':lease', '1', nx=True, ex=15):
            raise HTTPException(503)
        try:
            if event in FAILURES:
                await alert(event, digest)
            log.info('email_receipt event=%s message_ref=%s', event, digest[:24])
            await redis.set(key, '1', ex=86400)
        finally:
            await redis.delete(key + ':lease')
    except HTTPException:
        raise
    except Exception:
        log.error('email_receipt_unavailable event=%s message_ref=%s', event, digest[:24])
        raise HTTPException(503) from None
    return Response(status_code=204)
