import json
import logging
import time
import uuid

import httpx
import pytest

from app.core.config import settings
from app.main import app
from app.services import email_queue, email_monitor
from app.services.email_sender import BrevoEmailSender, EmailDeliveryError, SmtpEmailSender
from app.services.email_template import verification_content
from .test_redis_real import real_redis


@pytest.fixture
def mail_settings(monkeypatch, caplog):
    monkeypatch.setattr(settings, 'email_provider', 'brevo')
    monkeypatch.setattr(settings, 'email_api_key', 'offline-only-key')
    monkeypatch.setattr(settings, 'email_from', 'noreply@mail.example.org')
    monkeypatch.setattr(settings, 'email_alert_webhook_url', '')
    monkeypatch.setattr(settings, 'brevo_webhook_token', 'offline-webhook-test-token-123456789')
    monkeypatch.setattr(settings, 'email_verification_hmac_secret', 'offline-queue-test-secret-1234567890')
    from app.services.email_logging import log
    log.addHandler(caplog.handler)
    yield
    log.removeHandler(caplog.handler)


async def test_brevo_uses_transactional_endpoint_multipart_and_safe_logs(mail_settings, caplog):
    calls = []
    def respond(request):
        calls.append(request)
        return httpx.Response(201, json={'messageId': '<opaque.123@relay.example.org>'})
    sender = BrevoEmailSender('offline-only-key', 'App <noreply@mail.example.org>', transport=httpx.MockTransport(respond))
    job = str(uuid.uuid4())
    with caplog.at_level(logging.INFO):
        assert await sender.send('recipient@example.org', '123456', job) == '<opaque.123@relay.example.org>'
    request = calls[0]
    assert str(request.url) == 'https://api.brevo.com/v3/smtp/email'
    assert request.headers['api-key'] == 'offline-only-key'
    data = json.loads(request.content)
    assert data['sender']['email'] == 'noreply@mail.example.org'
    assert '123456' in data['htmlContent'] and '123456' in data['textContent']
    assert data['headers']['IdempotencyKey'] == job
    assert 'X-Priority' not in data['headers']
    assert 'status=201' in caplog.text and 'opaque.123@relay.example.org' in caplog.text
    assert all(value not in caplog.text for value in ['123456', 'recipient@example.org', 'offline-only-key'])


@pytest.mark.parametrize('status', [301, 400, 401, 403, 429, 500, 503])
async def test_brevo_errors_are_safe_and_not_followed(mail_settings, status, caplog):
    count = 0
    def respond(request):
        nonlocal count
        count += 1
        return httpx.Response(status, json={'message': 'secret recipient@example.org 123456'},
                              headers={'Retry-After': '120', 'Location': 'https://other.invalid/'})
    sender = BrevoEmailSender('private', settings.email_from, transport=httpx.MockTransport(respond))
    with pytest.raises(EmailDeliveryError) as err:
        await sender.send('recipient@example.org', '123456', str(uuid.uuid4()))
    assert err.value.status == status and err.value.retry_after == 120
    assert count == 1 and 'recipient@example.org' not in caplog.text
    assert '123456' not in str(err.value)


async def test_accepted_malformed_metadata_does_not_resend(mail_settings):
    sender = BrevoEmailSender('private', settings.email_from,
        transport=httpx.MockTransport(lambda r: httpx.Response(201, text='bad JSON')))
    assert await sender.send('recipient@example.org', '123456', str(uuid.uuid4())) is None


async def test_timeout_is_ambiguous_and_duplicate_is_not_resent(mail_settings):
    def timeout(request):
        raise httpx.ReadTimeout('secret', request=request)
    sender = BrevoEmailSender('private', settings.email_from, transport=httpx.MockTransport(timeout))
    with pytest.raises(EmailDeliveryError) as err:
        await sender.send('recipient@example.org', '123456', str(uuid.uuid4()))
    assert err.value.status is None
    sender.transport = httpx.MockTransport(lambda r: httpx.Response(400, json={'code': 'duplicate_parameter'}))
    assert await sender.send('recipient@example.org', '123456', str(uuid.uuid4())) is None


def test_template_has_no_images_links_or_tracking_and_rejects_injection():
    subject, text, html = verification_content('012345')
    assert '012345' in text and '012345' in html and '10' in text
    assert all(value not in html.lower() for value in ['<img', '<a ', '<script', 'http:', 'https:'])
    with pytest.raises(ValueError):
        verification_content('<script>')


async def test_smtp_compatibility_adds_both_parts_date_and_message_id(mail_settings, monkeypatch, caplog):
    import smtplib
    messages = []
    class OfflineSMTP:
        def __init__(self, *args, **kwargs): pass
        def __enter__(self): return self
        def __exit__(self, *args): pass
        def login(self, *args): pass
        def send_message(self, message): messages.append(message)
    monkeypatch.setattr(smtplib, 'SMTP_SSL', OfflineSMTP)
    with caplog.at_level(logging.INFO):
        await SmtpEmailSender().send_verification('recipient@example.org', '012345')
    message = messages[0]
    assert message['Date'] and message['Message-ID']
    assert message.get_content_type() == 'multipart/alternative'
    assert message.get_body(preferencelist=('plain',)).get_content_type() == 'text/plain'
    assert message.get_body(preferencelist=('html',)).get_content_type() == 'text/html'
    assert '012345' not in caplog.text and 'recipient@example.org' not in caplog.text


async def test_real_outbox_encrypted_stream_reclaim_and_invalidated_code(real_redis, mail_settings, monkeypatch):
    # Isolate each stream without flushing any shared disposable test DB.
    key = 'test:email:' + uuid.uuid4().hex
    monkeypatch.setattr(email_queue, 'stream_key', lambda: key)
    code_key, challenge = key + ':code', uuid.uuid4().hex
    await real_redis.set(code_key, challenge + ':digest:0', ex=600)
    await email_queue.enqueue(real_redis, 'recipient@example.org', '012345', challenge, code_key)
    rows = await real_redis.xrange(key)
    fields = rows[0][1]
    assert all(value not in fields['payload'] for value in ['recipient@example.org', '012345', challenge])
    assert await real_redis.ttl(key) > 0
    await real_redis.xgroup_create(key, 'test', id='0')
    assert await real_redis.xreadgroup('test', 'crashed', {key: '>'}, count=1)
    claimed = await real_redis.xautoclaim(key, 'test', 'replacement', 0, '0-0', count=1)
    assert claimed[1][0][0] == rows[0][0]
    sent = []
    sender = BrevoEmailSender('private', settings.email_from)
    async def capture(email, code, job):
        sent.append((code, job))
        return '<opaque.123@relay.example.org>'
    monkeypatch.setattr(sender, 'send', capture)
    await email_queue.deliver(real_redis, fields, sender=sender)
    assert sent == [('012345', fields['job'])]
    await real_redis.set(code_key, 'newer:code', ex=600)
    await email_queue.deliver(real_redis, fields, sender=sender)
    assert len(sent) == 1
    expired = dict(fields)
    expired['payload'] = email_queue.cipher().encrypt_at_time(b'{}', int(time.time()) - 601).decode()
    await email_queue.deliver(real_redis, expired, sender=sender)
    assert len(sent) == 1
    await real_redis.delete(key, code_key)


async def test_real_retries_reuse_uuid_and_permanent_failure_only_alerts(real_redis, mail_settings, monkeypatch):
    key = 'test:retry:' + uuid.uuid4().hex
    fields = {'job': str(uuid.uuid4()), 'payload': email_queue.cipher().encrypt(json.dumps({
        'email': 'recipient@example.org', 'code': '012345', 'challenge': 'challenge',
        'code_key': key, 'expires': time.time() + 600,
    }).encode()).decode()}
    await real_redis.set(key, 'challenge:digest:0', ex=600)
    sender = BrevoEmailSender('private', settings.email_from)
    calls = []
    async def send(email, code, job):
        calls.append(job)
        raise EmailDeliveryError(503)
    async def no_sleep(seconds):
        pass
    monkeypatch.setattr(sender, 'send', send)
    monkeypatch.setattr(email_queue.asyncio, 'sleep', no_sleep)
    await email_queue.deliver(real_redis, fields, sender=sender)
    assert calls == [fields['job']] * 3
    # A failed-alert recovery never re-sends the failed job.
    await email_queue.deliver(real_redis, fields, sender=sender)
    assert len(calls) == 3
    await real_redis.delete(key)


@pytest.mark.parametrize('event', ['hard_bounce', 'soft_bounce', 'blocked', 'spam', 'delivered'])
async def test_real_webhook_auth_replay_and_no_private_payload(real_redis, mail_settings, event, caplog, monkeypatch):
    alerts = []
    from app.routers import email_webhooks
    async def capture(event, ref): alerts.append((event, ref))
    monkeypatch.setattr(email_webhooks, 'alert', capture)
    payload = {'event': event, 'message-id': '<' + uuid.uuid4().hex + '@relay.example.org>',
               'email': 'recipient@example.org', 'reason': 'private diagnostics', 'ts_event': 1796180000}
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url='http://test') as client:
        assert (await client.post('/api/webhooks/brevo', json=payload)).status_code == 401
        headers = {'Authorization': 'Bearer ' + settings.brevo_webhook_token}
        with caplog.at_level(logging.INFO):
            for _ in range(2):
                assert (await client.post('/api/webhooks/brevo', json=payload, headers=headers)).status_code == 204
        assert len(alerts) == (0 if event == 'delivered' else 1)
        assert 'recipient@example.org' not in caplog.text and 'private diagnostics' not in caplog.text
        assert (await client.post('/api/webhooks/brevo', content=b'x' * 32769, headers=headers)).status_code == 413


async def test_webhook_disabled_by_default_and_alert_url_fails_closed(mail_settings, monkeypatch):
    monkeypatch.setattr(settings, 'brevo_webhook_token', '')
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url='http://test') as client:
        assert (await client.post('/api/webhooks/brevo', json={})).status_code == 404
    monkeypatch.setattr(settings, 'email_alert_webhook_url', 'http://invalid.example.org/')
    with pytest.raises(RuntimeError): await email_monitor.alert('blocked', 'opaque')


async def test_real_cooldown_rejections_do_not_spend_ip_send_budget(real_redis, mail_settings, monkeypatch):
    from fastapi import HTTPException
    from app.services import email_login
    from app.services.email_sender import FakeEmailSender
    sender = FakeEmailSender()
    monkeypatch.setattr(email_login, 'get_email_sender', lambda: sender)
    monkeypatch.setattr(settings, 'email_ip_send_hourly_limit', 2)
    identity = uuid.uuid4().hex
    await email_login.send_challenge(identity + '@example.org', identity)
    for _ in range(3):
        with pytest.raises(HTTPException) as err:
            await email_login.send_challenge(identity + '@example.org', identity)
        assert err.value.status_code == 429 and int(err.value.headers['Retry-After']) <= 60
    await email_login.send_challenge(identity + 'second@example.org', identity)
    assert len(sender.sent) == 2
    with pytest.raises(HTTPException) as err:
        await email_login.send_challenge(identity + 'third@example.org', identity)
    assert err.value.status_code == 429


async def test_external_alert_contains_only_opaque_metadata_and_redacts_url(mail_settings, monkeypatch, caplog):
    receiver = 'https://alerts.example.org/private-receiver-token'
    monkeypatch.setattr(settings, 'email_alert_webhook_url', receiver)
    calls = []
    def respond(request):
        calls.append(json.loads(request.content))
        return httpx.Response(204)
    client_class = httpx.AsyncClient
    monkeypatch.setattr(httpx, 'AsyncClient', lambda **kwargs: client_class(transport=httpx.MockTransport(respond), **kwargs))
    with caplog.at_level(logging.INFO):
        await email_monitor.alert('blocked', 'opaque-message-id')
    assert set(calls[0]) == {'service', 'event', 'reference'}
    assert calls[0]['event'] == 'blocked'
    assert len(calls[0]['reference']) == 24
    assert 'private-receiver-token' not in caplog.text


async def test_real_stream_group_recreated_after_expiry_or_restore(real_redis, mail_settings, monkeypatch):
    key = 'test:group:' + uuid.uuid4().hex
    monkeypatch.setattr(email_queue, 'stream_key', lambda: key)
    await email_queue.ensure_group(real_redis)
    await email_queue.ensure_group(real_redis)
    await real_redis.delete(key)
    await email_queue.ensure_group(real_redis)
    await real_redis.xadd(key, {'job': 'opaque'})
    rows = await real_redis.xreadgroup(email_queue.GROUP, 'restored', {key: '>'}, count=1)
    assert rows[0][1][0][1] == {'job': 'opaque'}
    await real_redis.delete(key)
