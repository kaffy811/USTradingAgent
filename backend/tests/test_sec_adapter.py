import asyncio
from datetime import datetime, timedelta

import httpx
import pytest

from app.core.config import settings
from app.us_research.adapters.sec import SECAdapter, parse_filings, validate_user_agent
from app.us_research.contracts import ResearchError
from app.us_research.tools import HttpBudget
from app.us_research.worker import sec_limit
from tests.data_helpers import ACC, CUTOFF, SECURITY, UTC, MemoryCache, companyfacts, concept, fact, filing, submissions
from tests.test_integration_demo import integrated,sign_in


@pytest.mark.parametrize('value', ['', 'contact@example.org', 'App', 'App @', 'App\r\nInjected: x a@b.org'])
def test_user_agent_requires_application_and_contact(value):
    with pytest.raises(ResearchError, match='SEC_USER_AGENT_REQUIRED'):
        validate_user_agent(value)


@pytest.mark.parametrize('value', ['USTradingAgent/1.0 contact@example.org', 'US Research <contact@example.org>'])
def test_user_agent_valid(value):
    assert validate_user_agent(value) == value


def test_8k_is_only_index_and_future_amendment_is_excluded():
    index = filing(form='8-K')
    future = filing(accession='0000000001-26-000002', form='10-Q/A', stamp='2026-12-01T12:00:00+00:00')
    items = parse_filings(submissions(index, future), CUTOFF)
    assert len(items) == 1 and items[0]['form'] == '8-K' and items[0]['index_only']
    assert 'event' not in items[0] and 'description' not in items[0]


def test_missing_acceptance_waits_until_et_day_end():
    raw = submissions(filing(stamp='2026-11-30T12:00:00+00:00'))
    raw['filings']['recent']['acceptanceDateTime'] = [None]
    assert parse_filings(raw, datetime(2026, 12, 1, 0, tzinfo=UTC)) == []
    assert len(parse_filings(raw, datetime(2026, 12, 1, 5, tzinfo=UTC))) == 1


async def test_sec_requests_have_ua_and_all_pass_limiter(monkeypatch):
    monkeypatch.setattr(settings, 'sec_user_agent', 'USTradingAgent/1.0 contact@example.org')
    limits, requests = [], []
    async def limiter(): limits.append(True)
    def handle(request):
        requests.append(request)
        assert request.headers['User-Agent'] == settings.sec_user_agent
        assert 'authorization' not in request.headers
        data = submissions(filing()) if '/submissions/' in request.url.path else companyfacts({'Revenues': concept(fact())})
        return httpx.Response(200, json=data)
    async with httpx.AsyncClient(transport=httpx.MockTransport(handle)) as client:
        adapter = SECAdapter(HttpBudget(client, sec_limiter=limiter), MemoryCache())
        data = await adapter.fetch_financials(SECURITY, CUTOFF)
        assert data.status == 'ok' and len(limits) == len(requests) == 2
        assert data.data['metrics'][0]['value'] == 100
        assert '/000000000126000001/synthetic.htm' in data.data['sources'][0]['url']
        await adapter.fetch_financials(SECURITY, CUTOFF)
        assert len(requests) == 2


async def test_unsupported_forms_return_explicit_limitation_without_facts_request(monkeypatch):
    monkeypatch.setattr(settings, 'sec_user_agent', 'App contact@example.org')
    async def limiter(): pass
    def handle(request):
        assert '/submissions/' in request.url.path
        return httpx.Response(200, json=submissions(filing(form='20-F'), filing(accession='0000000001-26-000002', form='6-K')))
    async with httpx.AsyncClient(transport=httpx.MockTransport(handle)) as client:
        data = await SECAdapter(HttpBudget(client, sec_limiter=limiter), MemoryCache()).fetch_financials(SECURITY, CUTOFF)
        assert data.status == 'missing' and data.reason_code == 'UNSUPPORTED_FILING_FORM'
        assert data.data['unsupported_forms'] == ['20-F', '6-K']
        assert all(metric['value'] is None for metric in data.data['metrics'])


@pytest.mark.parametrize('status,expected', [(403, 'PROVIDER_PERMISSION'), (429, 'PROVIDER_RATE_LIMITED')])
async def test_sec_permission_and_retry_budget(monkeypatch, status, expected):
    monkeypatch.setattr(settings, 'sec_user_agent', 'App contact@example.org')
    requests = []
    async def limiter(): pass
    def handle(request):
        requests.append(request)
        return httpx.Response(status, headers={'Retry-After': '600'})
    async with httpx.AsyncClient(transport=httpx.MockTransport(handle)) as client:
        with pytest.raises(ResearchError, match=expected):
            await HttpBudget(client, sec_limiter=limiter).get('https://data.sec.gov/submissions/CIK0000000001.json', sec=True)
    assert len(requests) == 1


async def test_limiter_wait_cannot_outlive_http_budget(monkeypatch):
    monkeypatch.setattr(settings, 'sec_user_agent', 'App contact@example.org')
    async def slow(): await asyncio.sleep(1)
    def deny(request): raise AssertionError('Request must not start after deadline')
    import time
    async with httpx.AsyncClient(transport=httpx.MockTransport(deny)) as client:
        with pytest.raises(ResearchError, match='UPSTREAM_BUDGET_EXHAUSTED'):
            await HttpBudget(client, deadline=time.monotonic()+0.01, sec_limiter=slow).get('https://data.sec.gov/test', sec=True)


async def test_sliding_window_is_shared_across_callers_and_fails_closed():
    class WindowRedis:
        def __init__(self): self.now = 0; self.slots = []; self.accepted = []
        async def eval(self, script, count, key, member):
            assert "redis.call('TIME')" in script and key == 'us:sec:window:v2'
            self.slots = [stamp for stamp in self.slots if stamp > self.now-1000000]
            if len(self.slots) == 5:
                return self.slots[0]+1000000-self.now
            self.slots.append(self.now); self.accepted.append(self.now)
            return 0
        async def sleep(self, seconds): self.now += round(seconds*1000000)
    redis = WindowRedis()
    await asyncio.gather(*(sec_limit(redis, sleep=redis.sleep) for _ in range(16)))
    for stamp in redis.accepted:
        assert sum(stamp-1000000 < x <= stamp for x in redis.accepted) <= 5
    class Broken:
        async def eval(self, *args): raise ConnectionError()
    with pytest.raises(ResearchError, match='SEC_LIMITER_UNAVAILABLE'):
        await sec_limit(Broken())


async def test_takeover_preserves_cutoff_and_worker_passes_it_to_analyze(integrated,monkeypatch):
    import uuid
    from sqlalchemy import select
    from app.models.research import ResearchReport
    from app.us_research import worker
    from app.us_research.repository import now
    client,repo,sender,db_sessions=integrated
    headers=await sign_in(client,sender)
    headers['Idempotency-Key']=str(uuid.uuid4())
    await client.post('/api/analysis/runs',headers=headers,json={'ticker':'AAPL','disclaimer_version':'2026_11_v1'})
    first=await repo.claim()
    async with db_sessions() as db,db.begin():
        row=await db.get(ResearchReport,first['id'])
        row.lease_until=now()-timedelta(seconds=1)
    await repo.recover()
    second=await repo.claim()
    assert first['analysis_as_of']==second['analysis_as_of']
    assert first['deadline']==second['deadline'] and first['token']!=second['token']
    original=worker.analyze;seen=[]
    async def capture(*args,**kwargs):
        seen.append(kwargs['analysis_as_of'])
        return await original(*args,**kwargs)
    monkeypatch.setattr(worker,'analyze',capture)
    await worker.run_job(second,repo)
    async with db_sessions() as db:
        row=await db.get(ResearchReport,first['id'])
        assert row.status=='completed'
        assert row.report_jsonb['analysis_as_of']==first['analysis_as_of']
    assert seen==[first['analysis_as_of']]
