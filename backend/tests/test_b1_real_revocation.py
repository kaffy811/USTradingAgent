"""Measure revocation with real PostgreSQL/Redis, using no external provider."""
import asyncio
import os
import time
import uuid
from datetime import datetime, timezone
from urllib.parse import urlsplit

import httpx
import pytest
from redis.asyncio import Redis
from sqlalchemy import text
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.core import database, runtime_reliability
from app.core.config import settings
from app.core.database import Base, get_db
from app.core.security import decode_token
from app.models.research import AnalysisRun, ResearchReport
from app.models.stock_master import StockMaster
from app.models.user import User
from app.services import email_login
from app.services.email_sender import FakeEmailSender
from app.us_research import routes
from app.us_research.repository import Repository
from app.us_research.worker import run_job
from tests.test_integration_demo import sign_in


@pytest.mark.postgres
async def test_real_pg_redis_revocation_closes_sse_and_preserves_shared_job(monkeypatch, record_property):
    url, redis_url = os.environ.get('US_TEST_DATABASE_URL'), os.environ.get('US_TEST_REDIS_URL')
    if not url or not redis_url:
        pytest.skip('Real B1 revocation requires disposable PostgreSQL and Redis')
    parsed, redis_parsed = make_url(url), urlsplit(redis_url)
    assert parsed.host in {'127.0.0.1', 'localhost', 'postgres'} and parsed.database.endswith('_test')
    assert redis_parsed.hostname in {'127.0.0.1', 'localhost', 'redis'} and redis_parsed.path == '/15'
    schema = 'b1_revocation_' + uuid.uuid4().hex
    engine = create_async_engine(url, execution_options={'schema_translate_map': {None: schema}})
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    redis = Redis.from_url(redis_url, decode_responses=True)
    sender, repo = FakeEmailSender(), Repository(sessions)
    from app.main import app
    old_overrides = dict(app.dependency_overrides)
    task = None
    try:
        assert await redis.ping()
        async with engine.begin() as connection:
            await connection.execute(text('CREATE SCHEMA ' + schema))
            await connection.run_sync(lambda sync: Base.metadata.create_all(sync, tables=[
                User.__table__, StockMaster.__table__, ResearchReport.__table__, AnalysisRun.__table__]))
        monkeypatch.setattr(database, '_redis_client', redis)
        monkeypatch.setattr(runtime_reliability, 'AsyncSessionLocal', sessions)
        runtime_reliability.auth_principal_cache._items.clear()
        runtime_reliability.auth_db_circuit.record_success()
        monkeypatch.setattr(email_login, 'get_email_sender', lambda: sender)
        monkeypatch.setattr(routes, 'repo', repo)
        monkeypatch.setattr(settings, 'email_login_enabled', True)
        monkeypatch.setattr(settings, 'email_delivery_mode', 'inline')
        monkeypatch.setattr(settings, 'research_mode', 'demo')
        monkeypatch.setattr(settings, 'email_verification_hmac_secret', 'isolated-b1-test-hmac-secret-not-a-production-secret')
        async def db_override():
            async with sessions() as db:
                yield db
        app.dependency_overrides[get_db] = db_override
        # An existing administrator must still request and consume a fresh OTP.
        email = uuid.uuid4().hex + '@example.org'
        async with sessions() as db, db.begin():
            db.add(User(username='b1_admin_' + uuid.uuid4().hex[:20], email=email,
                        hashed_password='unused-test-fixture', is_admin=True, is_active=True,
                        email_login_address=email, email_verified_at=datetime.now(timezone.utc)))
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url='http://test') as client:
            first = await sign_in(client, sender, email)
            me = await client.get('/api/v1/auth/me', headers=first)
            assert me.status_code == 200 and me.json()['is_admin'] is True
            uid = decode_token(first['Authorization'].split()[1])['sub']
            second = await sign_in(client, sender, uuid.uuid4().hex + '@example.org')
            async def start(headers):
                response = await client.post('/api/analysis/runs', headers={
                    **headers, 'Idempotency-Key': str(uuid.uuid4())},
                    json={'ticker': 'AAPL', 'disclaimer_version': '2026_11_v1'})
                assert response.status_code == 202
                return response.json()
            a, b = await start(first), await start(second)
            assert a['report_id'] == b['report_id']
            principal = await runtime_reliability.load_auth_principal(uid, force_db=True)
            class Connected:
                async def is_disconnected(self):
                    return False
            response = await routes.events(uuid.UUID(a['run_id']), Connected(), user=principal)
            snapshot_sent, sent_frames = asyncio.Event(), []
            async def send(message):
                body = message.get('body', b'')
                if body:
                    sent_frames.append(body)
                    if body.startswith(b'event: snapshot\n'):
                        snapshot_sent.set()
            # Use the production response sender, real monotonic time and the
            # unmodified 10s/5s deadlines. No accelerated clock or fake Redis.
            task = asyncio.create_task(response.stream_response(send))
            await asyncio.wait_for(snapshot_sent.wait(), timeout=10)
            async with sessions() as db, db.begin():
                (await db.get(User, uuid.UUID(uid))).is_active = False
            revoked_at, frame_count = time.monotonic(), len(sent_frames)
            assert (await client.get('/api/history', headers=first)).status_code == 403
            assert (await client.get('/api/analysis/runs/' + a['run_id'] +
                                     '/events?after_event_id=1-0', headers=first)).status_code == 403
            await asyncio.wait_for(task, timeout=29)
            elapsed = time.monotonic() - revoked_at
            assert elapsed < 30
            assert len(sent_frames) == frame_count  # No post-revocation push.
            record_property('revocation_seconds', round(elapsed, 3))
            record_property('services', 'real_postgresql_and_redis')
            job = await repo.claim()
            assert job is not None
            await run_job(job, repo)
            other = await client.get('/api/analysis/runs/' + b['run_id'], headers=second)
            assert other.status_code == 200 and other.json()['status'] == 'completed'
    finally:
        if task is not None and not task.done():
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)
        app.dependency_overrides.clear()
        app.dependency_overrides.update(old_overrides)
        runtime_reliability.auth_principal_cache._items.clear()
        await redis.aclose()
        async with engine.begin() as connection:
            await connection.execute(text('DROP SCHEMA IF EXISTS ' + schema + ' CASCADE'))
        await engine.dispose()
