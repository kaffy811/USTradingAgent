"""Executable compatibility checks for the B1 supplement; no new wire protocol."""
import json
import uuid

import pytest

from app.core import database, runtime_reliability
from app.models.user import User
from app.services import email_login
from app.us_research.worker import run_job, publish
from tests.test_integration_demo import integrated, sign_in


RUN_KEYS = {'run_id', 'report_id', 'status', 'cache_hit', 'ticker', 'company_name', 'created_at',
            'quota_remaining', 'quota_reset_at', 'module_status', 'error_code', 'expired', 'is_demo'}


async def start(client, headers, ticker='AAPL'):
    return await client.post('/api/analysis/runs', headers={**headers, 'Idempotency-Key': str(uuid.uuid4())},
        json={'ticker': ticker, 'disclaimer_version': '2026_11_v1'})


async def test_public_config_and_email_config_do_not_disclose_private_admission(integrated):
    client, _, _, _ = integrated
    value = (await client.get('/api/config')).json()
    assert set(value) == {'mode', 'disclaimer_version', 'real_data_enabled', 'google_client_id', 'max_registered_users'}
    assert value['mode'] == 'demo' and value['real_data_enabled'] is False
    assert value['disclaimer_version'] == '2026_11_v1'
    email = await client.get('/api/v1/auth/email/config')
    assert email.headers['cache-control'] == 'no-store'
    assert set(email.json()) == {'enabled', 'admission_mode', 'max_registered_users'}
    assert email.json()['admission_mode'] == 'capped_self_service'


async def test_auth_and_research_keep_distinct_compatible_error_envelopes(integrated):
    client, _, sender, _ = integrated
    absent = await client.get('/api/history')
    assert absent.status_code == 401 and isinstance(absent.json()['detail'], str)
    bad_auth = await client.post('/api/auth/google', json={'credential': '', 'extra': 'not-allowed'})
    assert bad_auth.status_code == 422
    assert bad_auth.json() == {'detail': {'error_code': 'INVALID_AUTH_REQUEST',
        'message': '登录请求格式无效，请重新尝试。'}}
    headers = await sign_in(client, sender)
    missing = await client.get('/api/reports/' + str(uuid.uuid4()), headers=headers)
    assert missing.status_code == 404
    assert set(missing.json()) == {'error', 'request_id'}
    assert str(uuid.UUID(missing.json()['request_id'])) == missing.json()['request_id']
    assert missing.json()['error'] == {'code': 'NOT_FOUND', 'message': '记录不存在或无权访问。',
        'retryable': False, 'retry_after_seconds': None}


@pytest.mark.parametrize('body,with_key', [({}, True), ({'ticker': 'AAPL'}, True),
    ({'ticker': None, 'disclaimer_version': '2026_11_v1'}, True),
    ({'ticker': 'AAPL', 'disclaimer_version': '2026_11_v1', 'extra': True}, True),
    ({'ticker': 'AAPL', 'disclaimer_version': '2026_11_v1'}, False)])
async def test_create_required_nonnullable_and_extra_request_rules(integrated, body, with_key):
    client, _, sender, _ = integrated
    headers = await sign_in(client, sender)
    if with_key:
        headers['Idempotency-Key'] = str(uuid.uuid4())
    response = await client.post('/api/analysis/runs', headers=headers, json=body)
    assert response.status_code == 422
    assert response.json()['error']['code'] == 'INVALID_REQUEST'
    assert response.json()['error']['retry_after_seconds'] is None


async def test_run_envelope_pending_completed_and_private_report_projection(integrated):
    client, repo, sender, _ = integrated
    headers = await sign_in(client, sender)
    created = await start(client, headers)
    assert created.status_code == 202 and set(created.json()) == RUN_KEYS
    run = created.json()
    assert run['report_id'] is not None and run['error_code'] is None
    assert run['quota_remaining'] == 2 and run['module_status'] == {}
    pending = (await client.get('/api/analysis/runs/' + run['run_id'], headers=headers)).json()
    assert set(pending) == RUN_KEYS | {'snapshot', 'report'}
    assert pending['report'] is None and isinstance(pending['snapshot']['security'], dict)
    assert pending['snapshot']['mode'] == 'demo'
    not_ready = await client.get('/api/reports/' + run['report_id'], headers=headers)
    assert not_ready.status_code == 409 and not_ready.json()['error']['code'] == 'REPORT_NOT_READY'
    await run_job(await repo.claim(), repo)
    ready = (await client.get('/api/analysis/runs/' + run['run_id'], headers=headers)).json()
    assert set(ready) == RUN_KEYS | {'snapshot', 'report'}
    assert ready['status'] == 'completed'
    assert ready['module_status'] == dict.fromkeys(['identity', 'quote', 'bars', 'fundamentals', 'news'], 'ok')
    report = await client.get('/api/reports/' + run['report_id'], headers=headers)
    assert report.status_code == 200 and report.json() == ready['report']
    assert len(report.json()) == 16 and 'is_demo' not in report.json()
    cached = await start(client, headers)
    assert cached.status_code == 200 and cached.json()['cache_hit'] is True
    assert cached.json()['quota_remaining'] == 2


async def test_history_fields_cursor_and_user_bound_report_access(integrated):
    client, repo, sender, _ = integrated
    owner = await sign_in(client, sender)
    first = (await start(client, owner)).json()
    second = (await start(client, owner)).json()
    assert first['report_id'] == second['report_id'] and second['cache_hit'] is False
    page = (await client.get('/api/history?limit=1', headers=owner)).json()
    assert set(page) == {'items', 'next_cursor'} and len(page['items']) == 1
    assert set(page['items'][0]) == RUN_KEYS - {'module_status'}
    assert page['next_cursor'] is not None
    other = await sign_in(client, sender, 'other@example.org')
    assert (await client.get('/api/history', headers=other)).json() == {'items': [], 'next_cursor': None}
    for path in ['/api/analysis/runs/' + first['run_id'], '/api/reports/' + first['report_id'],
                 '/api/analysis/runs/' + first['run_id'] + '/events']:
        denied = await client.get(path, headers=other)
        assert denied.status_code == 404 and denied.json()['error']['code'] == 'NOT_FOUND'
    next_page = (await client.get('/api/history', params={'limit': 1, 'cursor': page['next_cursor']}, headers=owner)).json()
    assert len(next_page['items']) == 1 and next_page['next_cursor'] is None
    assert next_page['items'][0]['run_id'] != page['items'][0]['run_id']
    # Shared report access is legitimate only after this user has their own run.
    joined = (await start(client, other)).json()
    assert joined['run_id'] not in {first['run_id'], second['run_id']}
    await run_job(await repo.claim(), repo)
    assert (await client.get('/api/reports/' + joined['report_id'], headers=other)).status_code == 200


@pytest.mark.parametrize('query', ['limit=0', 'limit=51', 'cursor=invalid'])
async def test_history_query_errors_are_research_errors(integrated, query):
    client, _, sender, _ = integrated
    headers = await sign_in(client, sender)
    response = await client.get('/api/history?' + query, headers=headers)
    assert response.status_code == 422 and set(response.json()) == {'error', 'request_id'}
    assert response.json()['error']['code'] == ('INVALID_CURSOR' if query.startswith('cursor') else 'INVALID_REQUEST')


async def test_disabled_account_rejected_after_principal_cache_invalidation(integrated):
    client, _, sender, sessions = integrated
    headers = await sign_in(client, sender)
    user_id = (await client.get('/api/v1/auth/me', headers=headers)).json()['id']
    async with sessions() as db, db.begin():
        user = await db.get(User, uuid.UUID(user_id))
        user.is_active = False
    runtime_reliability.auth_principal_cache.invalidate(user_id)
    denied = await client.get('/api/history', headers=headers)
    assert denied.status_code == 403 and denied.json()['detail'] == 'User disabled'
    database._redis_client.values.pop(email_login._key('learner@example.org', None, 'cooldown'), None)
    challenge = await client.post('/api/v1/auth/email/challenge', json={'email': 'learner@example.org'})
    rejected_login = await client.post('/api/v1/auth/email/verify', json={'email': 'learner@example.org',
        'challenge_id': challenge.json()['challenge_id'], 'code': sender.last_code('learner@example.org')})
    assert rejected_login.status_code == 403
    assert rejected_login.json()['detail']['error_code'] == 'EMAIL_ACCOUNT_UNAVAILABLE'


async def test_sse_id_exceptions_query_replay_and_at_least_once_terminal(integrated, monkeypatch):
    client, repo, sender, _ = integrated
    headers = await sign_in(client, sender)
    run = (await start(client, headers)).json()
    await run_job(await repo.claim(), repo)
    cursors = []
    async def xread(streams, **kwargs):
        cursors.append(next(iter(streams.values())))
        return [(next(iter(streams)), [('77-1', {'event': 'report_ready', 'data': json.dumps({
            'sequence': 8, 'stage': 'report_ready', 'message': '', 'module_status': None,
            'report_id': run['report_id'], 'status': 'completed'})})])]
    monkeypatch.setattr(database._redis_client, 'xread', xread)
    response = await client.get('/api/analysis/runs/' + run['run_id'] + '/events',
        headers={**headers, 'Last-Event-ID': '42-0'})
    assert response.status_code == 200 and response.headers['content-type'].startswith('text/event-stream')
    assert response.headers['cache-control'] == 'no-store' and response.headers['x-accel-buffering'] == 'no'
    assert cursors == ['0-0']
    frames = response.text.strip().split('\n\n')
    assert frames[0].startswith('event: snapshot\n') and 'sequence' not in frames[0]
    assert response.text.count('event: report_ready\n') == 2
    assert frames[1].startswith('id: 77-1\nevent: report_ready\n')
    assert json.loads(frames[-1].split('data: ')[1]) == {'report_id': run['report_id'], 'status': 'completed'}
    await client.get('/api/analysis/runs/' + run['run_id'] + '/events?after_event_id=42-0', headers=headers)
    assert cursors[-1] == '42-0'
    invalid = await client.get('/api/analysis/runs/' + run['run_id'] + '/events?after_event_id=abc', headers=headers)
    assert invalid.status_code == 422 and invalid.json()['error']['code'] == 'INVALID_EVENT_ID'


async def test_sse_expired_redis_still_uses_durable_snapshot_and_terminal(integrated, monkeypatch):
    client, repo, sender, _ = integrated
    headers = await sign_in(client, sender)
    run = (await start(client, headers)).json()
    await run_job(await repo.claim(), repo)
    monkeypatch.setattr(database, '_redis_client', None)
    response = await client.get('/api/analysis/runs/' + run['run_id'] + '/events?after_event_id=99-0', headers=headers)
    assert response.status_code == 200
    assert 'event: snapshot\n' in response.text and 'event: report_ready\n' in response.text
    assert 'id:' not in response.text and 'sequence' not in response.text


async def test_failed_event_keeps_legacy_nested_error_code(integrated, monkeypatch):
    entries = []
    async def xadd(key, fields, **kwargs):
        entries.append(fields)
        return '77-2'
    monkeypatch.setattr(database._redis_client, 'xadd', xadd)
    await publish(uuid.uuid4(), 'failed', {'error_code': 'MODEL_TIMEOUT'})
    payload = json.loads(entries[0]['data'])
    assert set(payload) == {'sequence', 'stage', 'message', 'module_status', 'report_id'}
    assert payload['module_status'] == {'error_code': 'MODEL_TIMEOUT'}
    assert payload['stage'] == 'failed' and payload['message'] == '分析未完成，请稍后重试。'
