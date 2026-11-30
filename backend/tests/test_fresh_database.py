"""Independent empty database -> real Alembic upgrade -> original email login."""
import asyncio
import io
import os
from pathlib import Path
import uuid

from alembic import command
from alembic.config import Config
from alembic.script import ScriptDirectory
import httpx
import pytest
from redis.asyncio import Redis
from sqlalchemy import inspect, text
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from app.core import database, runtime_reliability
from app.core.config import settings
from app.core.database import get_db
from app.services import email_login
from app.services.email_sender import FakeEmailSender


def fresh_config():
    return Config(str(Path(__file__).resolve().parents[1] / 'alembic.fresh.ini'))


def test_fresh_offline_sql_has_only_four_business_tables_and_own_lineage():
    config = fresh_config()
    assert ScriptDirectory.from_config(config).get_heads() == ['us_fresh_20261130_01']
    config.output_buffer = io.StringIO()
    command.upgrade(config, 'head', sql=True)
    sql = config.output_buffer.getvalue()
    for table in ('app_users', 'stock_master', 'research_reports', 'analysis_runs'):
        assert f'CREATE TABLE {table}' in sql
    assert sql.count('CREATE TABLE ') == 5  # includes Alembic's own version table
    assert 'j4e5f6g7h8i9' not in sql and 'vector' not in sql


@pytest.mark.postgres
def test_empty_postgres_migrates_without_stamp_and_email_login_works(monkeypatch):
    url = os.environ.get('US_FRESH_DATABASE_URL')
    if not url:
        pytest.skip('US_FRESH_DATABASE_URL not configured; empty database acceptance NOT run')
    parsed = make_url(url)
    assert parsed.host in {'localhost', '127.0.0.1', 'postgres'} and parsed.database.endswith('_test')
    assert url != os.environ.get('US_TEST_DATABASE_URL'), 'Use separate fresh/legacy acceptance databases'
    monkeypatch.setattr(settings, 'database_url', url)

    async def empty():
        engine = create_async_engine(url)
        async with engine.connect() as conn:
            assert not await conn.run_sync(lambda sync: inspect(sync).get_table_names(schema='public'))
        await engine.dispose()
    asyncio.run(empty())
    # Deliberately no create_all, fixture table creation, or command.stamp.
    command.upgrade(fresh_config(), 'head')
    command.upgrade(fresh_config(), 'head')  # routine deployment reruns are safe

    async def verify():
        engine = create_async_engine(url)
        sessions = async_sessionmaker(engine, expire_on_commit=False)
        redis = Redis.from_url(os.environ['US_TEST_REDIS_URL'], decode_responses=True)
        sender = FakeEmailSender()
        monkeypatch.setattr(database, '_redis_client', redis)
        monkeypatch.setattr(runtime_reliability, 'AsyncSessionLocal', sessions)
        runtime_reliability.auth_principal_cache._items.clear()
        monkeypatch.setattr(email_login, 'get_email_sender', lambda: sender)
        monkeypatch.setattr(settings, 'email_login_enabled', True)
        monkeypatch.setattr(settings, 'email_login_admission_mode', 'self_service')
        monkeypatch.setattr(settings, 'email_verification_hmac_secret', 'fresh-login-hmac-key-for-isolated-tests-only-123456')
        from app.main import app
        async def db_override():
            async with sessions() as db: yield db
        app.dependency_overrides[get_db] = db_override
        try:
            async with engine.connect() as conn:
                assert set(await conn.run_sync(lambda sync: inspect(sync).get_table_names(schema='public'))) == {
                    'alembic_version', 'app_users', 'stock_master', 'research_reports', 'analysis_runs'}
                assert await conn.scalar(text('SELECT version_num FROM alembic_version')) == 'us_fresh_20261130_01'
            email = uuid.uuid4().hex + '@example.org'
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url='http://test') as client:
                challenge = await client.post('/api/v1/auth/email/challenge', json={'email': email})
                assert challenge.status_code == 202
                verified = await client.post('/api/v1/auth/email/verify', json={
                    'email': email, 'challenge_id': challenge.json()['challenge_id'], 'code': sender.last_code(email)})
                assert verified.status_code == 200
                headers = {'Authorization': 'Bearer ' + verified.json()['access_token']}
                me = await client.get('/api/v1/auth/me', headers=headers)
                assert me.status_code == 200 and me.json()['email_verified'] is True
        finally:
            app.dependency_overrides.clear()
            await redis.aclose()
            await engine.dispose()
    asyncio.run(verify())
