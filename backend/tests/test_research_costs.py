"""Shared durable ledger, quota and disable gates; all rates are synthetic."""
import json
import asyncio
import os
import uuid
from datetime import timedelta

import httpx
import pytest
from sqlalchemy import select

from app.core.config import settings
from app.models.research import AnalysisRun, ResearchReport
from app.us_research.contracts import ResearchError
from app.us_research.demo import DemoTools
from app.us_research.repository import now
from app.us_research.worker import run_job
from tests.test_integration_demo import integrated, sign_in


async def job_for(integrated, ticker='AAPL', headers=None):
    client, repo, sender, sessions = integrated
    headers = headers or await sign_in(client, sender)
    response = await client.post('/api/analysis/runs', headers={**headers, 'Idempotency-Key': str(uuid.uuid4())},
                                json={'ticker': ticker, 'disclaimer_version': '2026_11_v1'})
    assert response.status_code == 202
    return await repo.claim(), headers


async def journal(integrated, job):
    async with integrated[3]() as db:
        row = await db.get(ResearchReport, job['id'])
        return row.token_usage_jsonb['calls']


async def test_rate_snapshot_prevents_repricing_in_flight(integrated, monkeypatch):
    _, repo, _, _ = integrated
    job, headers = await job_for(integrated)
    monkeypatch.setattr(settings, 'research_input_usd_per_million', 1.25)
    monkeypatch.setattr(settings, 'research_output_usd_per_million', 5.0)
    monkeypatch.setattr(settings, 'research_llm_model', 'synthetic-priced-model')
    call = await repo.reserve_model(job['id'], job['token'], input_tokens=2000, output_tokens=3000)
    before, = await journal(integrated, job)
    assert before['reserved_micro_usd'] == 17500
    monkeypatch.setattr(settings, 'research_input_usd_per_million', 100)
    monkeypatch.setattr(settings, 'research_output_usd_per_million', 100)
    await repo.settle_model(job['id'], job['token'], call, 1000, 500)
    after, = await journal(integrated, job)
    assert after['actual_micro_usd'] == 3750
    assert after['model'] == 'synthetic-priced-model'
    assert after['input_usd_per_million'] == '1.25'
    assert after['output_usd_per_million'] == '5.0'
    assert after['input_token_limit'] == 2000 and after['output_token_limit'] == 3000
    assert after['reserved_at'] and after['settled_at']


@pytest.mark.parametrize('missing', ['research_input_usd_per_million', 'research_output_usd_per_million'])
async def test_missing_rate_prevents_paid_reservation(integrated, monkeypatch, missing):
    job, _ = await job_for(integrated)
    monkeypatch.setattr(settings, 'research_input_usd_per_million', 1)
    monkeypatch.setattr(settings, 'research_output_usd_per_million', 1)
    monkeypatch.setattr(settings, missing, None)
    with pytest.raises(ResearchError, match='MODEL_RATE_REQUIRED'):
        await integrated[1].reserve_model(job['id'], job['token'])
    assert not await journal(integrated, job)


async def test_settlement_is_idempotent_but_cannot_rewrite_charged_usage(integrated, monkeypatch):
    job, _ = await job_for(integrated)
    repo = integrated[1]
    monkeypatch.setattr(settings, 'research_input_usd_per_million', 1)
    monkeypatch.setattr(settings, 'research_output_usd_per_million', 2)
    call = await repo.reserve_model(job['id'], job['token'])
    await repo.settle_model(job['id'], job['token'], call, 100, 50)
    once = await journal(integrated, job)
    await repo.settle_model(job['id'], job['token'], call, 100, 50)
    assert await journal(integrated, job) == once
    with pytest.raises(ResearchError, match='MODEL_SETTLEMENT_CONFLICT'):
        await repo.settle_model(job['id'], job['token'], call, 1, 1)
    with pytest.raises(ResearchError, match='MODEL_CALL_NOT_FOUND'):
        await repo.settle_model(job['id'], job['token'], 'foreign-call', 1, 1)
    assert await journal(integrated, job) == once


@pytest.mark.parametrize('input_tokens,output_tokens', [(True, 5), (-1, 0), (1, 3001), (10001, 1)])
async def test_invalid_usage_keeps_conservative_reservation(integrated, monkeypatch, input_tokens, output_tokens):
    job, _ = await job_for(integrated)
    monkeypatch.setattr(settings, 'research_input_usd_per_million', 1)
    monkeypatch.setattr(settings, 'research_output_usd_per_million', 1)
    repo = integrated[1]
    call = await repo.reserve_model(job['id'], job['token'])
    with pytest.raises(ResearchError, match='MODEL_USAGE_INVALID'):
        await repo.settle_model(job['id'], job['token'], call, input_tokens, output_tokens)
    assert (await journal(integrated, job))[0]['state'] == 'reserved'


@pytest.mark.parametrize('input_tokens,output_tokens', [(True, 5), (-1, 0), (100, 3001)])
async def test_native_invalid_usage_fails_worker_without_repair_or_raw_publication(integrated, monkeypatch, input_tokens, output_tokens):
    from app.us_research.demo import DEMO_AS_OF, DemoModel
    from app.us_research.context_builder import build_snapshot
    from tests.test_model_policy import offline_model
    job, _ = await job_for(integrated)
    snapshot = build_snapshot(job['security'], await DemoTools().fetch(job['security'], DEMO_AS_OF), DEMO_AS_OF, is_demo=True)
    raw = json.dumps(await DemoModel().generate(snapshot))
    response = httpx.Response(200, json={'choices': [{'message': {'content': raw}, 'finish_reason': 'stop'}],
        'usage': {'prompt_tokens': input_tokens, 'completion_tokens': output_tokens}})
    model, requests, _ = offline_model(monkeypatch, [response])
    model.repo, model.rid, model.token = integrated[1], job['id'], job['token']
    monkeypatch.setattr(settings, 'research_input_usd_per_million', 1)
    monkeypatch.setattr(settings, 'research_output_usd_per_million', 1)
    monkeypatch.setattr('app.us_research.worker.DemoModel', lambda: model)
    events = []
    async def publish(rid, event, data): events.append(event)
    monkeypatch.setattr('app.us_research.worker.publish', publish)
    await run_job(job, integrated[1])
    assert len(requests) == 1 and not {'section_ready', 'report_ready'} & set(events)
    async with integrated[3]() as db:
        row = await db.get(ResearchReport, job['id'])
        assert row.status == 'failed' and row.error_code == 'MODEL_USAGE_INVALID' and row.report_jsonb is None
        assert len(row.token_usage_jsonb['calls']) == 1 and row.token_usage_jsonb['calls'][0]['state'] == 'reserved'


@pytest.mark.parametrize('limit', ['money', 'calls'])
async def test_global_stop_counts_reservations_even_when_user_quota_released(integrated, monkeypatch, limit):
    job, headers = await job_for(integrated)
    client, repo, sender, sessions = integrated
    monkeypatch.setattr(settings, 'research_input_usd_per_million', 1)
    monkeypatch.setattr(settings, 'research_output_usd_per_million', 1)
    async with sessions() as db, db.begin():
        row = await db.get(ResearchReport, job['id'])
        row.token_usage_jsonb = {'calls': [dict(id=str(uuid.uuid4()), day=now().date().isoformat(),
            state='reserved', reserved_micro_usd=2000000 if limit == 'money' else 0)
            for _ in range(1 if limit == 'money' else 30)]}
    await repo.finish(job['id'], job['token'], error='SYNTHETIC_FAILURE')
    next_job, _ = await job_for(integrated, 'NVDA', headers=headers)
    with pytest.raises(ResearchError, match='DAILY_BUDGET_REACHED'):
        await repo.reserve_model(next_job['id'], next_job['token'])
    assert not await journal(integrated, next_job)
    assert len(await journal(integrated, job)) == (1 if limit == 'money' else 30)


async def test_unknown_outcome_recovery_never_repeats_paid_call(integrated, monkeypatch):
    job, headers = await job_for(integrated)
    client, repo, _, sessions = integrated
    monkeypatch.setattr(settings, 'research_input_usd_per_million', 1)
    monkeypatch.setattr(settings, 'research_output_usd_per_million', 1)
    await repo.reserve_model(job['id'], job['token'])
    async with sessions() as db, db.begin():
        row = await db.get(ResearchReport, job['id']); row.lease_until = now() - timedelta(seconds=1)
    await repo.recover()
    assert await repo.claim() is None
    async with sessions() as db:
        row = await db.get(ResearchReport, job['id'])
        run = await db.scalar(select(AnalysisRun).where(AnalysisRun.report_id == row.id))
        assert row.status == 'failed' and row.error_code == 'CALL_OUTCOME_UNKNOWN'
        assert run.quota_state == 'released'
        assert row.token_usage_jsonb['calls'][0]['state'] == 'reserved'


async def test_quota_cache_idempotency_and_failure_are_separate_from_vendor_fees(integrated, monkeypatch):
    job, headers = await job_for(integrated)
    client, repo, _, sessions = integrated
    # Isolate the persisted daily quota from the separate five/minute ingress limit.
    async def permit(*args): pass
    monkeypatch.setattr('app.us_research.routes.request_limit', permit)
    await run_job(job, repo)
    async def create(ticker, key=None):
        return await client.post('/api/analysis/runs', headers={**headers, 'Idempotency-Key': key or str(uuid.uuid4())},
                                 json={'ticker': ticker, 'disclaimer_version': '2026_11_v1'})
    cached = await create('AAPL')
    assert cached.status_code == 200 and cached.json()['cache_hit'] and cached.json()['quota_remaining'] == 2
    for ticker in ['NVDA', 'BRK.B']:
        key = str(uuid.uuid4()); first = await create(ticker, key)
        assert first.status_code == 202
        assert (await create(ticker, key)).json()['run_id'] == first.json()['run_id']
        await run_job(await repo.claim(), repo)
    # Expire completed cache only; three settled quota entries must remain.
    async with sessions() as db, db.begin():
        for row in await db.scalars(select(ResearchReport)):
            row.expires_at = now() - timedelta(seconds=1)
    rejected = await create('AAPL')
    assert rejected.status_code == 429 and rejected.json()['error']['code'] == 'QUOTA_EXCEEDED'
    async with sessions() as db:
        assert len(list(await db.scalars(select(AnalysisRun).where(AnalysisRun.quota_state == 'settled')))) == 3
        assert all(not row.token_usage_jsonb['calls'] for row in await db.scalars(select(ResearchReport)))


async def test_disabling_live_mode_blocks_queued_live_job_before_http(integrated, monkeypatch):
    job, headers = await job_for(integrated)
    client, repo, _, sessions = integrated
    job['mode'] = 'live'
    assert settings.research_mode == 'demo'
    await run_job(job, repo)
    async with sessions() as db:
        row = await db.get(ResearchReport, job['id'])
        assert row.error_code == 'LIVE_MODE_UNAVAILABLE' and row.status == 'failed'
        assert row.upstream_attempt_count == 0 and not row.token_usage_jsonb['calls']


async def test_receipt_and_rounding_survive_rate_change_and_two_call_cap(integrated, monkeypatch):
    job, _ = await job_for(integrated)
    repo = integrated[1]
    monkeypatch.setattr(settings, 'research_input_usd_per_million', .1)
    monkeypatch.setattr(settings, 'research_output_usd_per_million', .2)
    for _ in range(2):
        call = await repo.reserve_model(job['id'], job['token'])
        await repo.settle_model(job['id'], job['token'], call, 1, 1,
                               {'provider_request_id': 'req_synthetic', 'response_model': 'synthetic-model'})
    with pytest.raises(ResearchError, match='MODEL_ATTEMPTS_EXHAUSTED'):
        await repo.reserve_model(job['id'], job['token'])
    calls = await journal(integrated, job)
    assert len(calls) == 2 and sum(c['actual_micro_usd'] for c in calls) == 2
    assert all(c['provider_request_id'] == 'req_synthetic' for c in calls)


async def test_queued_model_change_cannot_charge_an_unlabelled_model(integrated, monkeypatch):
    job, _ = await job_for(integrated)
    job.update(mode='live', model_version='synthetic-previous-model')
    for key, value in dict(research_mode='live', research_llm_model='synthetic-new-model',
            research_llm_api_key='synthetic', market_data_provider='alpaca',
            alpaca_api_key='synthetic', alpaca_api_secret='synthetic', massive_api_key='synthetic-reference',
            research_data_license_confirmed=True).items():
        monkeypatch.setattr(settings, key, value)
    await run_job(job, integrated[1])
    async with integrated[3]() as db:
        row = await db.get(ResearchReport, job['id'])
        assert row.error_code == 'LIVE_MODEL_CHANGED' and row.status == 'failed'
        assert not row.token_usage_jsonb['calls'] and row.upstream_attempt_count == 0


@pytest.mark.parametrize('change', ['disable', 'model'])
async def test_stop_or_model_change_blocks_a_new_repair_reservation(integrated, monkeypatch, change):
    job, _ = await job_for(integrated)
    for key, value in dict(research_mode='live', research_llm_model='synthetic-priced-model',
            research_llm_api_key='synthetic', market_data_provider='alpaca',
            alpaca_api_key='synthetic', alpaca_api_secret='synthetic', massive_api_key='synthetic-reference', research_data_license_confirmed=True,
            research_input_usd_per_million=1, research_output_usd_per_million=1).items():
        monkeypatch.setattr(settings, key, value)
    async with integrated[3]() as db, db.begin():
        row = await db.get(ResearchReport, job['id']); row.model_version = 'synthetic-priced-model'
    await integrated[1].reserve_model(job['id'], job['token'])
    monkeypatch.setattr(settings, 'research_mode' if change == 'disable' else 'research_llm_model',
                        'demo' if change == 'disable' else 'different-model')
    with pytest.raises(ResearchError, match='LIVE_MODE_UNAVAILABLE' if change == 'disable' else 'LIVE_MODEL_CHANGED'):
        await integrated[1].reserve_model(job['id'], job['token'])
    assert len(await journal(integrated, job)) == 1


async def test_legacy_unknown_call_cannot_be_repriced_from_new_settings(integrated, monkeypatch):
    job, _ = await job_for(integrated)
    repo, sessions = integrated[1], integrated[3]
    monkeypatch.setattr(settings, 'research_input_usd_per_million', 1)
    monkeypatch.setattr(settings, 'research_output_usd_per_million', 1)
    async with sessions() as db, db.begin():
        row = await db.get(ResearchReport, job['id'])
        row.token_usage_jsonb = {'calls': [{'id': 'legacy', 'day': now().date().isoformat(),
                                          'state': 'reserved', 'reserved_micro_usd': 13000}]}
    with pytest.raises(ResearchError, match='MODEL_RATE_SNAPSHOT_REQUIRED'):
        await repo.settle_model(job['id'], job['token'], 'legacy', 100, 100)
    assert (await journal(integrated, job))[0]['state'] == 'reserved'


@pytest.mark.postgres
@pytest.mark.parametrize('limit', ['money', 'calls', 'month'])
async def test_real_pg_last_global_budget_slot_is_atomic(monkeypatch, limit):
    """A private random schema; never clear or migrate the public test schema."""
    from sqlalchemy import text
    from sqlalchemy.engine import make_url
    from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker
    from app.models.user import User
    from app.models.stock_master import StockMaster
    from app.us_research.repository import Repository
    url = os.environ.get('US_TEST_DATABASE_URL')
    if not url: pytest.skip('Real model-budget race requires disposable US_TEST_DATABASE_URL')
    parsed = make_url(url)
    assert parsed.host in {'127.0.0.1', 'localhost', 'postgres'} and parsed.database.endswith('_test')
    schema = 'research_cost_' + uuid.uuid4().hex
    engine = create_async_engine(url, execution_options={'schema_translate_map': {None: schema}})
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    repo = Repository(sessions)
    monkeypatch.setattr(settings, 'research_input_usd_per_million', 40 if limit in ('money','month') else 0)
    monkeypatch.setattr(settings, 'research_output_usd_per_million', 0)
    try:
        async with engine.begin() as conn:
            await conn.execute(text('CREATE SCHEMA '+schema))
            for table in [User.__table__, StockMaster.__table__, ResearchReport.__table__, AnalysisRun.__table__]:
                await conn.run_sync(table.create)
        users = [uuid.uuid4() for _ in range(3)]
        async with sessions() as db, db.begin():
            db.add_all([User(id=uid, username='budget_'+str(i), email=f'budget{i}@example.org', hashed_password='unused',
                        email_verified_at=now(), is_active=True, is_admin=False) for i, uid in enumerate(users)])
        jobs = []
        for uid, ticker in zip(users, ['AAPL', 'NVDA', 'BRK.B']):
            security = await repo.security(await DemoTools().resolve_security(ticker), mode='demo')
            await repo.create(uid, uuid.uuid4(), 'synthetic', security, mode='demo')
            jobs.append(await repo.claim())
        seed = jobs.pop()
        async with sessions() as db, db.begin():
            row = await db.get(ResearchReport, seed['id'])
            row.token_usage_jsonb = {'calls': [dict(id=str(uuid.uuid4()), day=now().date().isoformat(),
                state='reserved', reserved_micro_usd=1500000 if limit == 'money' else 0)
                for _ in range(1 if limit == 'money' else 29)]}
        if limit=='month':
            async with sessions() as db,db.begin():
                row=await db.get(ResearchReport,seed['id'])
                row.token_usage_jsonb={'calls':[dict(id=str(uuid.uuid4()),day=now().date().replace(day=1).isoformat(),billing_month=now().strftime('%Y-%m'),state='settled',actual_micro_usd=49_500_000,reserved_micro_usd=0)]}
        async def reserve(job):
            try:
                return await repo.reserve_model(job['id'], job['token'])
            except ResearchError as exc:
                assert exc.code == 'DAILY_BUDGET_REACHED'
                return None
        results = await asyncio.gather(*(reserve(job) for job in jobs))
        assert sum(result is not None for result in results) == 1
        async with sessions() as db:
            calls = [c for row in await db.scalars(select(ResearchReport)) for c in row.token_usage_jsonb['calls']]
            assert len(calls) == (2 if limit in ('money','month') else 30)
            assert sum(c['reserved_micro_usd'] for c in calls) <= 2000000
    finally:
        async with engine.begin() as conn:
            await conn.execute(text('DROP SCHEMA IF EXISTS '+schema+' CASCADE'))
        await engine.dispose()
