"""Approved revocation, administrator fallback and unchanged shared-job scope."""
import asyncio
import time
import uuid

import pytest
from fastapi import HTTPException
from sqlalchemy import func, select

from app.core import database, runtime_reliability
from app.core.config import settings
from app.core.security import create_refresh_token, decode_token
from app.models.user import User
from app.services import email_login
from app.us_research import routes
from app.us_research.worker import run_job
from tests.test_b1_contract import start
from tests.test_integration_demo import integrated, sign_in


async def disable(sessions, uid):
    async with sessions() as db, db.begin():
        (await db.get(User, uuid.UUID(str(uid)))).is_active = False


async def otp(client, sender, email, *, code=None):
    database._redis_client.values.pop(email_login._key(email, None, 'cooldown'), None)
    challenge = await client.post('/api/v1/auth/email/challenge', json={'email': email})
    assert challenge.status_code == 202
    return await client.post('/api/v1/auth/email/verify', json={'email': email,
        'challenge_id': challenge.json()['challenge_id'], 'code': code or sender.last_code(email)})


@pytest.mark.parametrize('path', ['me', 'history', 'run', 'report', 'events', 'replay', 'create', 'refresh'])
async def test_disabled_old_tokens_cannot_use_any_protected_path(integrated, path):
    client, _, sender, sessions = integrated
    headers = await sign_in(client, sender)
    uid = decode_token(headers['Authorization'].split()[1])['sub']
    run = (await start(client, headers)).json()
    assert runtime_reliability.auth_principal_cache.get(uid) is not None
    await disable(sessions, uid)  # Deliberately do NOT invalidate the warm cache.
    url = {'me': '/api/v1/auth/me', 'history': '/api/history',
        'run': '/api/analysis/runs/'+run['run_id'], 'report': '/api/reports/'+run['report_id'],
        'events': '/api/analysis/runs/'+run['run_id']+'/events',
        'replay': '/api/analysis/runs/'+run['run_id']+'/events?after_event_id=1-0'}
    if path == 'create':
        result = await start(client, headers)
    elif path == 'refresh':
        result = await client.post('/api/v1/auth/refresh', json={'refresh_token': create_refresh_token(uid)})
    else:
        result = await client.get(url[path], headers=headers)
    assert result.status_code == 403
    if path == 'refresh':assert result.json()['detail']['error_code'] == 'ACCOUNT_DISABLED'
    else:assert result.json() == {'detail': 'User disabled'}


async def test_open_circuit_cannot_authorize_from_stale_principal(integrated, monkeypatch):
    client, _, sender, _ = integrated
    headers = await sign_in(client, sender)
    assert (await client.get('/api/history', headers=headers)).status_code == 200
    monkeypatch.setattr(runtime_reliability.auth_db_circuit, 'state', 'open')
    monkeypatch.setattr(runtime_reliability.auth_db_circuit, 'opened_at', time.perf_counter())
    rejected = await client.get('/api/history', headers=headers)
    assert rejected.status_code == 503
    assert rejected.json()['detail']['error_code'] == 'AUTH_DATABASE_UNAVAILABLE'


@pytest.mark.parametrize('bound,verified,active', [(True, True, True), (False, True, True),
    (True, False, True), (True, True, False)])
async def test_admin_otp_requires_verified_binding_and_active_account(integrated, monkeypatch, bound, verified, active):
    client, _, sender, sessions = integrated
    headers = await sign_in(client, sender, 'administrator@example.org')
    uid = uuid.UUID(decode_token(headers['Authorization'].split()[1])['sub'])
    async with sessions() as db, db.begin():
        user = await db.get(User, uid)
        user.is_admin = True
        user.is_active = active
        if not bound:user.email_login_address = None
        if not verified:user.email_verified_at = None
    monkeypatch.setattr(settings, 'max_registered_users', 1)
    result = await otp(client, sender, 'administrator@example.org')
    if bound and verified and active:
        assert result.status_code == 200, result.text
        assert decode_token(result.json()['access_token'])['sub'] == str(uid)
        me = await client.get('/api/v1/auth/me', headers={'Authorization': 'Bearer '+result.json()['access_token']})
        assert me.json()['is_admin'] is True
        # Existing accounts may log in above the cap; no new-account exception.
        blocked = await otp(client, sender, 'new-administrator@example.org')
        assert blocked.status_code == 403 and blocked.json()['detail']['error_code'] == 'INVITE_LIMIT_REACHED'
    else:
        assert result.status_code == 403 and result.json()['detail']['error_code'] == 'EMAIL_ACCOUNT_UNAVAILABLE'
    async with sessions() as db:assert await db.scalar(select(func.count()).select_from(User)) == 1


async def test_admin_wrong_or_replayed_otp_never_bypasses_verification(integrated):
    client, _, sender, sessions = integrated
    headers = await sign_in(client, sender, 'administrator@example.org')
    uid = uuid.UUID(decode_token(headers['Authorization'].split()[1])['sub'])
    async with sessions() as db, db.begin():(await db.get(User, uid)).is_admin = True
    email = 'administrator@example.org'
    database._redis_client.values.pop(email_login._key(email, None, 'cooldown'), None)
    challenge = await client.post('/api/v1/auth/email/challenge', json={'email': email})
    actual = sender.last_code(email)
    payload = {'email': email, 'challenge_id': challenge.json()['challenge_id'],
        'code': '000000' if actual != '000000' else '111111'}
    bad = await client.post('/api/v1/auth/email/verify', json=payload)
    assert bad.status_code == 401
    payload['code'] = actual
    result = await client.post('/api/v1/auth/email/verify', json=payload)
    assert result.status_code == 200
    assert (await client.post('/api/v1/auth/email/verify', json=payload)).status_code == 401
    # Directly reusing the consumed challenge must remain unauthorized.
    key = email_login._key('administrator@example.org', None, 'code')
    assert await database._redis_client.get(key) is None


async def test_admin_conflicting_email_ownership_is_not_merged(integrated):
    client, _, sender, sessions = integrated
    first = await sign_in(client, sender, 'administrator@example.org')
    uid = uuid.UUID(decode_token(first['Authorization'].split()[1])['sub'])
    second = await sign_in(client, sender, 'other@example.org')
    other = uuid.UUID(decode_token(second['Authorization'].split()[1])['sub'])
    async with sessions() as db, db.begin():
        admin = await db.get(User, uid)
        admin.is_admin = True
        admin.email_login_address = 'bound-administrator@example.org'
        await db.flush()
        (await db.get(User, other)).email_login_address = 'administrator@example.org'
    result = await otp(client, sender, 'administrator@example.org')
    assert result.status_code == 409 and result.json()['detail']['error_code'] == 'ACCOUNT_MIGRATION_REQUIRED'


class Connected:
    async def is_disconnected(self):return False


@pytest.mark.parametrize('mode,missing', [('live', 'massive_api_key'),
    ('live', 'research_massive_daily_limit'), ('demo', 'massive_api_key')])
async def test_live_identity_configuration_cannot_silently_create_demo(integrated, monkeypatch, mode, missing):
    client, _, sender, _ = integrated
    headers = await sign_in(client, sender)
    monkeypatch.setattr(settings, 'research_mode', mode)
    monkeypatch.setattr(settings, 'research_data_license_confirmed', True)
    monkeypatch.setattr(settings, 'market_data_provider', 'alpaca')
    monkeypatch.setattr(settings, 'massive_api_key', 'offline-reference-key')
    monkeypatch.setattr(settings, 'research_massive_daily_limit', 100)
    monkeypatch.setattr(settings, missing, '' if missing.endswith('key') else None)
    if mode == 'live':
        async def forbidden(*args):raise AssertionError('No Demo or provider fallback')
        monkeypatch.setattr(routes.DemoTools, 'resolve_security', forbidden)
    result = await start(client, headers)
    if mode == 'live':
        assert result.status_code == 503 and result.json()['error']['code'] == 'IDENTITY_UNAVAILABLE'
    else:assert result.status_code == 202 and result.json()['is_demo'] is True


@pytest.mark.parametrize('phase', ['replay', 'compact', 'batch', 'idle'])
async def test_open_sse_stops_within_30_seconds_without_failing_shared_job(integrated, monkeypatch, phase):
    client, repo, sender, sessions = integrated
    first = await sign_in(client, sender)
    second = await sign_in(client, sender, 'other@example.org')
    uid = decode_token(first['Authorization'].split()[1])['sub']
    a, b = (await start(client, first)).json(), (await start(client, second)).json()
    assert a['report_id'] == b['report_id']
    if phase == 'compact':await run_job(await repo.claim(), repo)
    principal = await runtime_reliability.load_auth_principal(uid, force_db=True)
    clock = [0.0]
    monkeypatch.setattr(routes, 'monotonic', lambda: clock[0])
    async def xread(*args, **kwargs):
        if phase != 'batch':
            await disable(sessions, uid)
            clock[0] = 11.0
        if phase in {'compact', 'idle'}:return []
        return [('stream', [('1-0', {'event': 'analyzing', 'data': '{}'}),
                            ('2-0', {'event': 'section_ready', 'data': '{}'})])]
    monkeypatch.setattr(database._redis_client, 'xread', xread)
    response = await routes.events(uuid.UUID(a['run_id']), Connected(), after_event_id='0-0', user=principal)
    iterator = response.body_iterator
    assert (await anext(iterator)).startswith('event: snapshot\n')
    if phase == 'batch':
        assert (await anext(iterator)).startswith('id: 1-0\n')
        await disable(sessions, uid)
        clock[0] = 11.0
    with pytest.raises(StopAsyncIteration):
        await asyncio.wait_for(anext(iterator), timeout=1)
    assert clock[0] < 30
    if phase != 'compact':await run_job(await repo.claim(), repo)
    other = await client.get('/api/analysis/runs/'+b['run_id'], headers=second)
    assert other.status_code == 200 and other.json()['status'] == 'completed'
    denied = await client.get('/api/analysis/runs/'+a['run_id']+'/events?after_event_id=1-0', headers=first)
    assert denied.status_code == 403


@pytest.mark.parametrize('failure', ['unavailable', 'timeout', 'expired_token'])
async def test_open_sse_fails_closed_when_auth_cannot_be_revalidated(integrated, monkeypatch, failure):
    client, _, sender, _ = integrated
    headers = await sign_in(client, sender)
    run = (await start(client, headers)).json()
    uid = decode_token(headers['Authorization'].split()[1])['sub']
    principal = await runtime_reliability.load_auth_principal(uid, force_db=True)
    clock = [0.0]
    monkeypatch.setattr(routes, 'monotonic', lambda: clock[0])
    response = await routes.events(uuid.UUID(run['run_id']), Connected(), user=principal)
    iterator = response.body_iterator
    assert 'event: snapshot' in await anext(iterator)
    clock[0] = 11.0
    async def unavailable(*args, **kwargs):
        if failure == 'timeout':await asyncio.Event().wait()
        raise runtime_reliability.auth_db_unavailable_exception()
    monkeypatch.setattr(routes, 'load_auth_principal', unavailable)
    monkeypatch.setattr(routes, 'STREAM_IO_TIMEOUT', .01)
    if failure == 'expired_token':principal.token_exp = 0
    with pytest.raises(StopAsyncIteration):await asyncio.wait_for(anext(iterator), timeout=1)


async def test_stalled_sse_receiver_is_closed_without_new_event(integrated, monkeypatch):
    client, _, sender, _ = integrated
    headers = await sign_in(client, sender)
    run = (await start(client, headers)).json()
    principal = await runtime_reliability.load_auth_principal(decode_token(headers['Authorization'].split()[1])['sub'], force_db=True)
    response = await routes.events(uuid.UUID(run['run_id']), Connected(), user=principal)
    monkeypatch.setattr(routes, 'STREAM_IO_TIMEOUT', .01)
    messages = []
    async def send(message):
        if message['type'] == 'http.response.body' and message.get('more_body'):
            await asyncio.Event().wait()
        messages.append(message)
    await asyncio.wait_for(response.stream_response(send), timeout=1)
    assert messages[-1] == {'type': 'http.response.body', 'body': b'', 'more_body': False}
