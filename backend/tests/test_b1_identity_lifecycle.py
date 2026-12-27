"""The new security-type proof cannot be bypassed by old durable state."""
import copy
import uuid

import pytest
from sqlalchemy import select

from app.core.config import settings
from app.models.research import ResearchReport
from app.us_research.context_builder import build_snapshot, cache_reusable, snapshot_signature, valid_identity
from app.us_research.demo import DemoTools, DEMO_AS_OF
from app.us_research.repository import now
from app.us_research.worker import run_job
from tests.test_b1_identity import metadata_access
from tests.test_integration_demo import integrated, sign_in


async def live_fixture(integrated, monkeypatch):
    client, repo, sender, sessions = integrated
    headers = await sign_in(client, sender)
    uid = uuid.UUID((await client.get('/api/v1/auth/me', headers=headers)).json()['id'])
    monkeypatch.setattr(settings, 'research_mode', 'live')
    monkeypatch.setattr(settings, 'market_data_provider', 'alpaca')
    monkeypatch.setattr(settings, 'research_llm_model', 'offline-lifecycle-model')
    monkeypatch.setattr(settings, 'research_llm_api_key', 'offline-lifecycle-key')
    raw = {**await DemoTools().resolve_security('AAPL'), 'cik': '0000320193',
        'market_data_provider': 'alpaca', 'security_type_source': 'massive'}
    return uid, await repo.security(raw, mode='live')


@pytest.mark.parametrize('source', [None, 'alpaca', 'massive'])
async def test_old_report_evidence_cannot_certify_a_new_live_cache_hit(source):
    security = {**await DemoTools().resolve_security('AAPL'), 'id': str(uuid.uuid4())}
    snapshot = build_snapshot(security, await DemoTools().fetch(security, DEMO_AS_OF), DEMO_AS_OF, is_demo=True)
    snapshot['is_demo'] = False
    snapshot['security']['market_data_provider'] = 'alpaca'
    if source is not None:
        snapshot['security']['security_type_source'] = source
    proof = {'complete': True, 'mode': 'live', 'security_id': security['id'],
        'market_data_provider': 'alpaca', 'checked_at': DEMO_AS_OF.isoformat(),
        'signature': snapshot_signature(snapshot)}
    assert cache_reusable(snapshot, proof, security['id'], 'live', DEMO_AS_OF) is (source == 'massive')


async def test_new_analysis_identity_rejects_old_alpaca_proof():
    security = {**await DemoTools().resolve_security('AAPL'), 'id': str(uuid.uuid4()),
        'market_data_provider': 'alpaca'}
    assert not valid_identity(security)
    assert valid_identity({**security, 'security_type_source': 'massive'})


async def test_old_queue_stops_before_model_or_provider_calls(integrated, metadata_access, monkeypatch):
    _, repo, _, sessions = integrated
    uid, security = await live_fixture(integrated, monkeypatch)
    rid = await repo.create(uid, uuid.uuid4(), 'legacy-queue', security, mode='live')
    async with sessions() as db, db.begin():
        report = await db.scalar(select(ResearchReport))
        snapshot = copy.deepcopy(report.data_snapshot_jsonb)
        snapshot['security'].pop('security_type_source')
        report.data_snapshot_jsonb = snapshot
    def forbidden_model(*args):
        raise AssertionError('An old identity must be rejected before model initialization')
    monkeypatch.setattr('app.us_research.worker.NativeModel', forbidden_model)
    await run_job(await repo.claim(), repo)
    state = await repo.read_run(uid, rid)
    assert state['status'] == 'failed' and state['error_code'] == 'IDENTITY_UNAVAILABLE'
    assert state['quota_remaining'] == 3 and state['report'] is None


async def test_new_request_does_not_coalesce_with_legacy_admission_key(integrated, metadata_access, monkeypatch):
    _, repo, _, sessions = integrated
    uid, security = await live_fixture(integrated, monkeypatch)
    old = await repo.create(uid, uuid.uuid4(), 'legacy-admission', security, mode='live')
    async with sessions() as db, db.begin():
        report = await db.scalar(select(ResearchReport))
        report.admission_key = (f'live:alpaca:{security["id"]}:{int(now().timestamp())//900}:'
            f'{settings.research_llm_model}:{settings.research_prompt_version}:{settings.research_schema_version}')
        snapshot = copy.deepcopy(report.data_snapshot_jsonb)
        snapshot['security'].pop('security_type_source')
        report.data_snapshot_jsonb = snapshot
    new = await repo.create(uid, uuid.uuid4(), 'new-admission', security, mode='live')
    before, after = await repo.read_run(uid, old), await repo.read_run(uid, new)
    assert before['report_id'] != after['report_id'] and after['cache_hit'] is False


async def test_old_report_remains_readable_but_is_not_a_new_cache_candidate(integrated, metadata_access, monkeypatch):
    client, repo, sender, sessions = integrated
    headers = await sign_in(client, sender)
    uid = uuid.UUID((await client.get('/api/v1/auth/me', headers=headers)).json()['id'])
    run = (await client.post('/api/analysis/runs', headers={**headers, 'Idempotency-Key': str(uuid.uuid4())},
        json={'ticker': 'AAPL', 'disclaimer_version': '2026_11_v1'})).json()
    await run_job(await repo.claim(), repo)
    security_id = (await repo.read_run(uid, uuid.UUID(run['run_id'])))['snapshot']['security']['id']
    monkeypatch.setattr(settings, 'research_llm_model', 'offline-lifecycle-model')
    async with sessions() as db, db.begin():
        report = await db.get(ResearchReport, uuid.UUID(run['report_id']))
        report.model_version = 'offline-lifecycle-model'
        # Synthetic old live report retains linked usage evidence.
        from tests.test_monthly_model_budget import receipt_call
        report.token_usage_jsonb={'calls':[receipt_call(model='offline-lifecycle-model')]}
        snapshot = copy.deepcopy(report.data_snapshot_jsonb)
        snapshot['security']['market_data_provider'] = 'alpaca'
        report.data_snapshot_jsonb = snapshot
    security = {'id': security_id, 'market_data_provider': 'alpaca', 'security_type_source': 'massive'}
    assert await repo.cache_candidate(security, mode='live') is None
    readable = await repo.read_run(uid, uuid.UUID(run['run_id']))
    assert readable['report'] is not None and len(readable['report']) == 16
