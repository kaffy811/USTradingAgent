"""Shared assertions run on SQLite offline and on real migrated PostgreSQL."""
import uuid
from datetime import timedelta
import pytest
from sqlalchemy import select
from app.core.config import settings
from app.models.research import AnalysisRun, ResearchReport
from app.us_research.contracts import ResearchError
from app.us_research.repository import now
from app.us_research.worker import run_job


async def exercise_lifecycle(repo, user_id, security, monkeypatch):
    first = await repo.claim()
    assert first
    async with repo.sessions() as db, db.begin():
        row = await db.get(ResearchReport, first['id'])
        row.created_at = now() - timedelta(seconds=70)
        row.started_at = now() - timedelta(seconds=50)
        row.lease_until = now() - timedelta(seconds=1)
    await repo.recover()
    await repo.recover()  # Resumed work must not hit the first-queue 60s limit.
    second = await repo.claim()
    assert second and second['id'] == first['id'] and second['token'] != first['token']
    assert second['analysis_as_of'] == first['analysis_as_of']
    assert second['deadline'] == first['deadline']
    with pytest.raises(ResearchError, match='LEASE_LOST'):
        await repo.finish(first['id'], first['token'], error='STALE_WORKER')
    await run_job(second, repo)
    async with repo.sessions() as db:
        row = await db.get(ResearchReport, first['id'])
        assert row.status == 'completed' and row.attempt == 2
    async with repo.sessions() as db, db.begin():
        row = await db.get(ResearchReport, first['id'])
        row.retain_until = now() - timedelta(seconds=1)
        row.expires_at = now() - timedelta(seconds=2)
        row.token_usage_jsonb = {'calls': [{'id': str(uuid.uuid4()), 'day': now().date().isoformat(),
            'state': 'reserved', 'reserved_micro_usd': 2000000}]}
    assert first['id'] in await repo.cleanup()
    assert not await repo.cleanup()  # SQL NULLs, not repeatedly selected JSON nulls.
    async with repo.sessions() as db:
        row = await db.get(ResearchReport, first['id'])
        assert row.report_jsonb is None and row.data_snapshot_jsonb is None and row.source_status_jsonb is None
        assert len(row.token_usage_jsonb['calls']) == 1
        run = await db.scalar(select(AnalysisRun).where(AnalysisRun.report_id == first['id'], AnalysisRun.user_id == user_id))
        run_id = run.id
    state = await repo.read_run(user_id, run_id)
    assert state['expired'] and state['report'] is None and state['snapshot'] is None
    assert (await repo.history(user_id))['items']

    # An expired report's journal still consumes today's budget.
    await repo.create(user_id, uuid.uuid4(), 'new-generation', security)
    third = await repo.claim()
    monkeypatch.setattr(settings, 'research_input_usd_per_million', 1)
    monkeypatch.setattr(settings, 'research_output_usd_per_million', 1)
    with pytest.raises(ResearchError) as budget:
        await repo.reserve_model(third['id'], third['token'])
    assert budget.value.code == 'DAILY_BUDGET_REACHED'
    await repo.finish(third['id'], third['token'], error='ISOLATED_FAILURE')

    # Once history and cost accounting are old, remove orphaned records only.
    async with repo.sessions() as db, db.begin():
        row = await db.get(ResearchReport, first['id'])
        row.created_at = now() - timedelta(days=31)
        row.token_usage_jsonb = {'calls': []}
        runs = (await db.scalars(select(AnalysisRun).where(AnalysisRun.report_id == row.id))).all()
        for run in runs:
            run.retain_until = now() - timedelta(days=1)
            if run.quota_date: run.quota_date = (now() - timedelta(days=31)).date()
    await repo.cleanup()
    async with repo.sessions() as db:
        assert await db.get(ResearchReport, first['id']) is None
        assert await db.get(AnalysisRun, run_id) is None


async def exercise_unknown_outcome(repo, user_id, security):
    run_id = await repo.create(user_id, uuid.uuid4(), 'unknown-outcome', security)
    job = await repo.claim()
    async with repo.sessions() as db, db.begin():
        row = await db.get(ResearchReport, job['id'])
        row.token_usage_jsonb = {'calls': [{'id': str(uuid.uuid4()), 'day': now().date().isoformat(),
            'state': 'reserved', 'reserved_micro_usd': 1000000}]}
        row.lease_until = now() - timedelta(seconds=1)
    await repo.recover()
    state = await repo.read_run(user_id, run_id)
    assert state['status'] == 'failed' and state['error_code'] == 'CALL_OUTCOME_UNKNOWN'
    async with repo.sessions() as db:
        row = await db.get(ResearchReport, job['id'])
        run = await db.get(AnalysisRun, run_id)
        assert run.quota_state == 'released' and row.token_usage_jsonb['calls'][0]['state'] == 'reserved'
    assert await repo.claim() is None
