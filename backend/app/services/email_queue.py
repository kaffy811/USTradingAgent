"""Opt-in Redis Stream outbox. No schema migration or plaintext OTP at rest.

Run `python -m app.services.email_queue` in a separate worker. Redis must use
AOF persistence. At-least-once delivery uses the same Brevo idempotency UUID.
Never fail over after an ambiguous acceptance; never send an expired/replaced
or consumed challenge. No claims of exactly-once inbox delivery.
"""
import asyncio
import base64
import hashlib
import hmac
import json
import logging
import time
import uuid

from cryptography.fernet import Fernet, InvalidToken
from redis.exceptions import ResponseError

from app.core.config import settings
from app.core.database import connect_redis, close_redis, get_redis
from app.services.email_sender import BrevoEmailSender, EmailDeliveryError, get_email_sender
from app.services.email_monitor import alert

from app.services.email_logging import log
GROUP = 'otp-mailer-v1'


def stream_key():
    return f'ta:{settings.app_env}:auth:email:outbox'


def cipher():
    secret = settings.email_verification_hmac_secret.encode()
    if len(secret) < 32:
        raise RuntimeError('Email sign-in secret is not configured')
    # Domain separation: this derived key is never used to verify challenges.
    key = hmac.new(secret, b'ustradingagents-email-outbox-v1', hashlib.sha256).digest()
    return Fernet(base64.urlsafe_b64encode(key))


async def enqueue(redis, email, code, challenge, code_key):
    if settings.email_provider != 'brevo':
        raise RuntimeError('Queued delivery requires EMAIL_PROVIDER=brevo')
    # Validate credentials/sender before accepting a job; never silently use fake.
    get_email_sender()
    job_id = str(uuid.uuid4())
    token = cipher().encrypt(json.dumps({
        'email': email, 'code': code, 'challenge': challenge,
        'code_key': code_key, 'expires': time.time() + 600,
    }).encode()).decode()
    async with redis.pipeline(transaction=True) as pipe:
        pipe.xadd(stream_key(), {'job': job_id, 'payload': token})
        pipe.expire(stream_key(), 86400)
        await pipe.execute()
    log.info('email_queued job_id=%s', job_id)


async def deliver(redis, fields, *, sender=None):
    job_id = fields['job']
    uuid.UUID(job_id)
    failure_key = f'{stream_key()}:failed:{job_id}'
    if await redis.get(failure_key):
        await alert('send_failed', job_id)
        return
    try:
        payload = json.loads(cipher().decrypt(fields['payload'].encode(), ttl=600))
    except (InvalidToken, ValueError, KeyError):
        log.warning('email_discarded reason=expired_or_invalid job_id=%s', job_id)
        return
    sender = sender or get_email_sender()
    if not isinstance(sender, BrevoEmailSender):
        raise RuntimeError('Queued delivery requires Brevo')
    for attempt in range(3):
        current = await redis.get(payload['code_key'])
        if time.time() >= payload['expires'] or not current or not current.startswith(payload['challenge'] + ':'):
            log.info('email_discarded reason=challenge_inactive job_id=%s', job_id)
            return
        try:
            message_id = await sender.send(payload['email'], payload['code'], job_id)
            if message_id:
                digest = hashlib.sha256(message_id.strip('<>').encode()).hexdigest()
                await redis.set(f'{stream_key()}:message:{digest}', job_id, ex=86400)
            return
        except EmailDeliveryError as exc:
            # Acknowledged permanent failure: no retry, no alternate provider.
            transient = exc.status is None or exc.status == 429 or (exc.status and exc.status >= 500)
            delay = max(exc.retry_after, 2 ** (attempt + 1))
            if not transient or attempt == 2 or delay > 30 or time.time() + delay + 10 >= payload['expires']:
                log.error('email_delivery_failed job_id=%s status=%s attempts=%s', job_id, exc.status, attempt + 1)
                await redis.set(failure_key, '1', ex=86400)
                await alert('send_failed', job_id)
                return
            # Reuse UUID within Brevo's 30-minute idempotency window.
            await asyncio.sleep(delay)


async def ensure_group(redis):
    try:
        await redis.xgroup_create(stream_key(), GROUP, id='0', mkstream=True)
    except ResponseError as exc:
        if 'BUSYGROUP' not in str(exc):
            raise


async def run():
    if settings.email_delivery_mode != 'queue' or settings.email_provider != 'brevo':
        raise RuntimeError('Mailer requires EMAIL_DELIVERY_MODE=queue and EMAIL_PROVIDER=brevo')
    get_email_sender()
    cipher()
    await connect_redis()
    redis = get_redis()
    consumer = str(uuid.uuid4())
    try:
        await ensure_group(redis)
        while True:
            try:
                # A crashed worker's pending job is reclaimed after its bounded
                # HTTP/retry window; the same encrypted payload/UUID is reused.
                claimed = await redis.xautoclaim(stream_key(), GROUP, consumer, 120000, '0-0', count=1)
                entries = claimed[1]
                if not entries:
                    rows = await redis.xreadgroup(GROUP, consumer, {stream_key(): '>'}, count=1, block=500)
                    entries = rows[0][1] if rows else []
                for entry_id, fields in entries:
                    await deliver(redis, fields)
                    async with redis.pipeline(transaction=True) as pipe:
                        pipe.xack(stream_key(), GROUP, entry_id)
                        pipe.xdel(stream_key(), entry_id)
                        await pipe.execute()
            except asyncio.CancelledError:
                raise
            except ResponseError as exc:
                # An idle stream expires after a day; a restored/flushed Redis
                # may also lose its group. Recreate it instead of failing until
                # the mailer is manually restarted. Expired OTPs remain invalid.
                if 'NOGROUP' in str(exc):
                    await ensure_group(redis)
                else:
                    log.error('email_worker_redis_error pending_jobs_retained=true')
                    await asyncio.sleep(2)
            except Exception:
                # No exception bodies/tracebacks: providers may include secrets.
                log.error('email_worker_unavailable pending_jobs_retained=true')
                await asyncio.sleep(2)
    finally:
        await close_redis()


if __name__ == '__main__':
    logging.basicConfig(level=logging.INFO)
    asyncio.run(run())
