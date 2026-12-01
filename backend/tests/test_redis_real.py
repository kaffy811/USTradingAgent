"""Acceptance against a real, explicitly selected disposable Redis database."""
import asyncio
import json
import os
import uuid
from datetime import datetime, timezone
from urllib.parse import urlsplit

import pytest
import pytest_asyncio
from fastapi import HTTPException
from redis.asyncio import Redis

from app.core import database
from app.core.config import settings
from app.services import email_login
from app.services.email_sender import FakeEmailSender
from app.us_research import cache
from app.us_research.contracts import ResearchError
from app.us_research.worker import publish,sec_limit


@pytest_asyncio.fixture
async def real_redis(monkeypatch):
    url = os.environ.get('US_TEST_REDIS_URL')
    if not url:
        pytest.skip('US_TEST_REDIS_URL not configured; real Redis NOT validated')
    parsed = urlsplit(url)
    assert parsed.hostname in {'127.0.0.1', 'localhost', 'redis'}
    assert parsed.path == '/15', 'Use a dedicated disposable Redis DB 15'
    client = Redis.from_url(url, decode_responses=True)
    assert await client.ping()
    monkeypatch.setattr(database, '_redis_client', client)
    yield client
    await client.aclose()


@pytest.mark.asyncio
async def test_real_lua_user_and_ip_limits_are_atomic(real_redis, monkeypatch):
    class Clock(datetime):
        @classmethod
        def now(cls, tz=None):
            return datetime(2026, 11, 30, 12, 30, 10, tzinfo=timezone.utc)
    monkeypatch.setattr(cache, 'datetime', Clock)
    identity, ip = uuid.uuid4(), uuid.uuid4().hex
    results = await asyncio.gather(
        *(cache.request_limit(identity, ip) for _ in range(12)),
        return_exceptions=True,
    )
    assert sum(r is None for r in results) == 5
    errors = [r for r in results if isinstance(r, ResearchError)]
    assert len(errors) == 7 and all(e.status == 429 and e.retry_after > 0 for e in errors)
    shared_ip = uuid.uuid4().hex
    results = await asyncio.gather(
        *(cache.request_limit(uuid.uuid4(), shared_ip) for _ in range(25)),
        return_exceptions=True,
    )
    assert sum(r is None for r in results) == 20
    assert sum(isinstance(r, ResearchError) and r.status == 429 for r in results) == 5


@pytest.mark.asyncio
async def test_real_stream_replays_only_events_after_cursor(real_redis):
    report_id = uuid.uuid4()
    await publish(report_id, 'queued', None)
    first = await real_redis.xrange(f'us:events:{report_id}')
    assert len(first) == 1
    await publish(report_id, 'fetching', {'quote': 'ok'})
    replay = await real_redis.xread({f'us:events:{report_id}': first[0][0]}, count=10)
    entries = replay[0][1]
    assert len(entries) == 1 and entries[0][1]['event'] == 'fetching'
    payload = json.loads(entries[0][1]['data'])
    assert payload['sequence'] == 2 and payload['module_status']['quote'] == 'ok'
    assert await real_redis.ttl(f'us:events:{report_id}') > 0


@pytest.mark.asyncio
async def test_real_email_code_is_consumed_once_under_race(real_redis, monkeypatch):
    sender = FakeEmailSender()
    monkeypatch.setattr(settings, 'email_login_admission_mode', 'self_service')
    monkeypatch.setattr(settings, 'email_verification_hmac_secret', 'isolated-redis-verification-key-only-12345678')
    monkeypatch.setattr(email_login, 'get_email_sender', lambda: sender)
    email = uuid.uuid4().hex + '@example.org'
    ip = uuid.uuid4().hex
    challenge = await email_login.send_challenge(email, ip)
    code = sender.last_code(email)
    results = await asyncio.gather(
        email_login.consume_challenge(email, challenge, code, ip),
        email_login.consume_challenge(email, challenge, code, ip),
        return_exceptions=True,
    )
    assert sum(r is None for r in results) == 1
    assert sum(isinstance(r, HTTPException) and r.status_code == 401 for r in results) == 1


async def test_real_sec_lua_enforces_global_rolling_window(real_redis):
    import time
    await real_redis.delete('us:sec:window:v2')
    started=time.monotonic()
    await asyncio.gather(*(sec_limit(real_redis) for _ in range(8)))
    assert time.monotonic()-started>=0.9
    assert await real_redis.zcard('us:sec:window:v2')<=5
    assert 0<await real_redis.pttl('us:sec:window:v2')<=2000
