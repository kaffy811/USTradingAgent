from datetime import datetime, timedelta

import httpx
import pytest

from app.core.config import settings
from app.us_research.adapters.calendar import sessions
from app.us_research.adapters.massive import MassiveAdapter
from app.us_research.contracts import ResearchError
from app.us_research.tools import HttpBudget, LiveTools
from tests.data_helpers import CUTOFF, SECURITY, UTC, MemoryCache, millis,companyfacts,concept,fact,filing,submissions


@pytest.fixture(autouse=True)
def massive_provider(monkeypatch):
    # These regressions explicitly exercise Massive; the application default is Alpaca.
    monkeypatch.setattr(settings, 'market_data_provider', 'massive')


@pytest.fixture
def licensed(monkeypatch):
    monkeypatch.setattr(settings, 'research_data_license_confirmed', True)
    monkeypatch.setattr(settings, 'massive_api_key', 'offline-placeholder')


def identity(ticker='BRK.B', **changes):
    return dict({'ticker': ticker, 'name': 'Synthetic issuer', 'locale': 'us', 'market': 'stocks',
                 'type': 'CS', 'active': True, 'primary_exchange': 'XNYS', 'currency_name': 'usd', 'cik': '1'}, **changes)


async def test_alias_is_explicit_and_confirmed_upstream(licensed):
    requests = []
    def handle(request):
        requests.append(request)
        assert request.url.params['ticker'] == 'BRK.B'
        assert request.url.params['market'] == 'stocks' and request.url.params['active'] == 'true'
        return httpx.Response(200, json={'results': [identity()]})
    async with httpx.AsyncClient(transport=httpx.MockTransport(handle)) as client:
        adapter = MassiveAdapter(HttpBudget(client), MemoryCache())
        result = await adapter.resolve_security('BRK-B')
        assert result['ticker'] == 'BRK.B' and result['aliases'] == ['BRK-B']
        assert result['cik'] == '0000000001'
        assert await adapter.resolve_security('BRK.B') == result and len(requests) == 1


@pytest.mark.parametrize('change', [{'type': 'ETF'}, {'type': 'ADRC'}, {'active': False},
                                  {'primary_exchange': 'OTCM'}, {'currency_name': 'eur'}, {'locale': 'gb'}])
async def test_scope_rejected_before_task_creation(licensed, change):
    async with httpx.AsyncClient(transport=httpx.MockTransport(lambda r: httpx.Response(200, json={'results': [identity(**change)]}))) as client:
        with pytest.raises(ResearchError, match='UNSUPPORTED_SECURITY'):
            await MassiveAdapter(HttpBudget(client), MemoryCache()).resolve_security('BRK.B')


async def test_valid_security_without_cik_is_not_invalid_ticker(licensed):
    async with httpx.AsyncClient(transport=httpx.MockTransport(lambda r:httpx.Response(200,json={'results':[identity(cik='')]}))) as client:
        security=await MassiveAdapter(HttpBudget(client),MemoryCache()).resolve_security('BRK.B')
        assert security['cik'] is None and security['active']


async def test_no_key_has_no_external_request(monkeypatch):
    monkeypatch.setattr(settings, 'massive_api_key', '')
    def deny(request):
        raise AssertionError('Must not contact provider')
    async with httpx.AsyncClient(transport=httpx.MockTransport(deny)) as client:
        with pytest.raises(ResearchError, match='DATA_ACCESS_NOT_CONFIGURED'):
            await MassiveAdapter(HttpBudget(client), MemoryCache()).resolve_security('AAPL')


@pytest.mark.parametrize('raw',[{}, {'status':'ERROR'}, {'results':None}])
async def test_invalid_identity_is_not_reported_as_unknown_ticker(licensed,raw):
    async with httpx.AsyncClient(transport=httpx.MockTransport(lambda r:httpx.Response(200,json=raw))) as client:
        with pytest.raises(ResearchError,match='IDENTITY_UNAVAILABLE'):
            await MassiveAdapter(HttpBudget(client),MemoryCache()).resolve_security('AAPL')


def test_default_configuration_has_no_live_access():
    from app.core.config import Settings
    config=Settings(database_url='postgresql+asyncpg://offline:offline@localhost/test',
                    secret_key='offline-test-signing-key',_env_file=None)
    assert config.research_mode=='demo' and not config.research_data_license_confirmed
    assert not config.massive_api_key and not config.research_llm_api_key


@pytest.mark.parametrize('raw', [{'ticker': 'MSFT', 'adjusted': True}, {'ticker': 'AAPL', 'adjusted': False}, {'ticker': 'AAPL'}])
async def test_wrong_security_or_split_basis_blocks_quote(raw):
    async with httpx.AsyncClient(transport=httpx.MockTransport(lambda r: httpx.Response(200, json=raw))) as client:
        with pytest.raises(ResearchError, match='PRICE_BASIS_INVALID'):
            await MassiveAdapter(HttpBudget(client), MemoryCache()).fetch_price(SECURITY, CUTOFF, sessions(CUTOFF))


async def test_minute_request_and_closed_session_fallback():
    now = datetime(2026, 11, 29, 12, tzinfo=UTC)
    def handle(request):
        assert '/2026-11-27/2026-11-27' in request.url.path
        assert request.url.params['adjusted'] == 'true'
        return httpx.Response(200, json={'ticker': 'AAPL', 'adjusted': True,
            'results': [{'t': millis('2026-11-27T17:59:00+00:00'), 'c': 100}]})
    async with httpx.AsyncClient(transport=httpx.MockTransport(handle)) as client:
        quote = await MassiveAdapter(HttpBudget(client), MemoryCache()).fetch_price(SECURITY, now, sessions(now))
        assert quote.status == 'ok' and quote.data['adjustment'] == 'split_adjusted'
        assert quote.data['session_label'] == '上一交易时段数据'


async def test_daily_bars_sorted_bounded_and_delay_complete():
    now = datetime(2026, 11, 30, 21, 5, tzinfo=UTC)
    schedule = sessions(now)
    rows = [{'t': int(o.timestamp()*1000), 'o': 100, 'h': 102, 'l': 99, 'c': 101, 'v': 1.5}
            for _, o, _ in schedule[-160:]]
    rows.reverse()
    async with httpx.AsyncClient(transport=httpx.MockTransport(lambda r: httpx.Response(200, json={'ticker': 'AAPL', 'adjusted': True, 'results': rows}))) as client:
        bars = await MassiveAdapter(HttpBudget(client), MemoryCache()).fetch_bars(SECURITY, now, schedule)
        assert len(bars.data['bars']) == 120
        assert bars.data['bars'][-1]['time'] == '2026-11-27'
        assert bars.data['adjustment'] == 'split_adjusted'
        assert [bar['time'] for bar in bars.data['bars']] == sorted(bar['time'] for bar in bars.data['bars'])
        assert bars.data['bars'][0]['volume'] == 1.5


async def test_live_facade_runs_provider_code_without_network(licensed, monkeypatch):
    monkeypatch.setattr(settings, 'research_massive_daily_limit', 100)
    async def permit(): pass
    monkeypatch.setattr('app.us_research.cache.massive_limit', permit)
    def handle(request):
        if '/reference/news' in request.url.path:
            return httpx.Response(200, json={'results': []})
        row = {'t': millis('2026-11-30T15:44:00+00:00'), 'c': 100}
        if '/day/' in request.url.path:
            row = {'t': millis('2026-11-27T05:00:00+00:00'), 'o': 98, 'h': 100, 'l': 97, 'c': 99, 'v': 1000}
        return httpx.Response(200, json={'ticker': 'AAPL', 'adjusted': True, 'results': [row]})
    async with httpx.AsyncClient(transport=httpx.MockTransport(handle)) as client:
        modules = await LiveTools(HttpBudget(client), MemoryCache()).fetch({**SECURITY, 'cik': None}, CUTOFF)
        assert modules['quote'].status == modules['bars'].status == modules['news'].status == 'ok'
        assert modules['fundamentals'].reason_code == 'NO_CIK'


async def test_later_news_cache_is_refiltered_for_frozen_earlier_cutoff(licensed,monkeypatch):
    async def permit():pass
    monkeypatch.setattr('app.us_research.cache.massive_limit',permit)
    def handle(request):
        if '/reference/news' in request.url.path:
            return httpx.Response(200,json={'results':[{'id':'synthetic','title':'Synthetic disclosure',
                'published_utc':'2026-11-30T16:02:00Z','tickers':['AAPL'],
                'article_url':'https://example.org/synthetic','publisher':{'name':'Synthetic'}}]})
        row={'t':millis('2026-11-30T15:44:00+00:00'),'c':100}
        if '/day/' in request.url.path:
            row={'t':millis('2026-11-27T05:00:00+00:00'),'o':98,'h':100,'l':97,'c':99,'v':1}
        return httpx.Response(200,json={'ticker':'AAPL','adjusted':True,'results':[row]})
    async with httpx.AsyncClient(transport=httpx.MockTransport(handle)) as client:
        tools=LiveTools(HttpBudget(client),MemoryCache())
        security={**SECURITY,'cik':None}
        later=await tools.fetch(security,CUTOFF+timedelta(minutes=5))
        assert len(later['news'].data)==1
        earlier=await tools.fetch(security,CUTOFF)
        assert earlier['news'].data==[] and earlier['news'].reason_code=='NO_NEWS'
        assert earlier['news'].as_of==CUTOFF


async def test_offline_real_adapters_produce_valid_complete_report(licensed,monkeypatch):
    from app.us_research.agent import analyze
    from app.us_research.demo import DemoModel
    from app.us_research.report_validation import validate_report
    monkeypatch.setattr(settings,'sec_user_agent','App contact@example.org')
    async def permit():pass
    monkeypatch.setattr('app.us_research.cache.massive_limit',permit)
    def handle(request):
        path=request.url.path
        if '/submissions/' in path:return httpx.Response(200,json=submissions(filing()))
        if '/companyfacts/' in path:
            return httpx.Response(200,json=companyfacts({
                'Revenues':concept(fact(100)), 'NetIncomeLoss':concept(fact(10)),
                'CashAndCashEquivalentsAtCarryingValue':concept(fact(20,start=None)),
                'Liabilities':concept(fact(30,start=None)),
                'NetCashProvidedByUsedInOperatingActivities':concept(fact(15,start='2026-01-01'))}))
        if '/reference/news' in path:return httpx.Response(200,json={'results':[]})
        row={'t':millis('2026-11-30T15:44:00+00:00'),'c':100}
        if '/day/' in path:
            row={'t':millis('2026-11-27T05:00:00+00:00'),'o':98,'h':100,'l':97,'c':99,'v':1000}
        return httpx.Response(200,json={'ticker':'AAPL','adjusted':True,'results':[row]})
    class Model(DemoModel):
        async def generate(self,snapshot,repair=False):
            payload=await super().generate(snapshot,repair)
            for part in [*payload['summary']['key_points'],*payload['sections'].values()]:
                part['evidence_ids']=['sec_0000000001-26-000001' if key=='demo_filing' else key for key in part['evidence_ids']]
            payload['sections']['fundamentals'].update(evidence_ids=['sec_0000000001-26-000001'],metric_refs=['revenue'])
            return payload
    saved=[];snapshots=[];events=[]
    async def snapshot(data,key):snapshots.append(data)
    async def persist(report):saved.append(report)
    async def emit(stage,data):events.append(stage)
    async with httpx.AsyncClient(transport=httpx.MockTransport(handle)) as client:
        report=await analyze({**SECURITY,'name':'Synthetic','exchange':'XNAS','active':True,'security_type':'CS'},
            LiveTools(HttpBudget(client,sec_limiter=permit),MemoryCache()),Model(),emit,persist,snapshot,
            'offline_report',analysis_as_of=CUTOFF)
    assert report['status']=='completed' and len(report['metrics'])==7 and len(saved)==1
    assert report['analysis_as_of']==CUTOFF.isoformat()
    validate_report(report,snapshots[0])
    snapshots[0]['quote']['adjustment']='unadjusted'
    with pytest.raises(ValueError,match='SPLIT_BASIS'):
        validate_report(report,snapshots[0])
