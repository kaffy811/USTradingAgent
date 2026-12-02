"""Provider-shaped offline Alpaca fixtures. Never contact data or trading APIs."""
import copy
from datetime import datetime, timedelta
from types import SimpleNamespace

import httpx
import pytest
from sqlalchemy import select

from app.core.config import settings
from app.models.research import ResearchReport
from app.us_research.adapters.alpaca import AlpacaAdapter, ASSETS, DATA, SEC_INDEX
from app.us_research.adapters.calendar import sessions
from app.us_research.context_builder import build_snapshot, cache_reusable
from app.us_research.contracts import ResearchError
from app.us_research.demo import DemoTools, DemoModel
from app.us_research.runtime_mode import effective_mode
from app.us_research.tools import HttpBudget, LiveTools
from app.us_research.agent import analyze
from app.us_research.report_validation import validate_report
from app.us_research.worker import run_job
from tests.data_helpers import CUTOFF, SECURITY, UTC, MemoryCache, filing, submissions, companyfacts, concept, fact
from tests.test_integration_demo import integrated, sign_in


async def permit():
    pass


@pytest.fixture
def alpaca(monkeypatch):
    monkeypatch.setattr(settings, 'market_data_provider', 'alpaca')
    monkeypatch.setattr(settings, 'alpaca_api_key', 'offline-alpaca-id')
    monkeypatch.setattr(settings, 'alpaca_api_secret', 'offline-alpaca-secret')
    monkeypatch.setattr(settings, 'massive_api_key', 'offline-reference-key')
    monkeypatch.setattr(settings, 'research_data_license_confirmed', True)
    monkeypatch.setattr(settings, 'sec_user_agent', 'Offline Tests contact@example.org')
    monkeypatch.setattr('app.us_research.cache.alpaca_limit', permit)
    monkeypatch.setattr('app.us_research.cache.massive_limit', permit)


def asset(**changes):
    return {'symbol': 'AAPL', 'name': 'Synthetic Issuer Common Stock', 'class': 'us_equity',
            'status': 'active', 'tradable': True, 'exchange': 'NASDAQ', **changes}


def sec_index(ticker='AAPL', exchange='Nasdaq', cik=1):
    return {'fields': ['cik', 'name', 'ticker', 'exchange'], 'data': [[cik, 'Synthetic Issuer', ticker, exchange]]}


def reference(ticker='AAPL', exchange='XNAS', kind='CS'):
    return {'status': 'OK', 'results': [{'ticker': ticker, 'name': 'Synthetic Issuer', 'type': kind,
        'active': True, 'locale': 'us', 'market': 'stocks', 'currency_name': 'usd',
        'primary_exchange': exchange, 'cik': '1'}]}


def bar(stamp='2026-11-30T15:44:00Z', **changes):
    return {'t': stamp, 'o': 100, 'h': 102, 'l': 99, 'c': 100, 'v': 123, **changes}


def news(**changes):
    return {'id': 1, 'headline': 'Synthetic disclosure', 'summary': 'Synthetic licensed summary',
            'source': 'Synthetic publisher', 'symbols': ['AAPL'], 'created_at': '2026-11-30T15:40:00Z',
            'updated_at': '2026-11-30T15:40:00Z', 'url': 'https://example.org/news/1', **changes}


def client_for(handle):
    return httpx.AsyncClient(transport=httpx.MockTransport(handle))


async def test_assets_exact_share_class_sec_cik_and_credentials_not_leaked(alpaca):
    requests = []
    def handle(request):
        requests.append(request)
        if request.url.host == 'www.sec.gov':
            assert str(request.url) == SEC_INDEX
            assert request.headers['user-agent'] == settings.sec_user_agent
            assert not any(k in request.headers for k in ['APCA-API-KEY-ID', 'APCA-API-SECRET-KEY', 'Authorization'])
            return httpx.Response(200, json=sec_index())
        if request.url.host == 'api.massive.com':
            assert request.headers['Authorization'] == 'Bearer offline-reference-key'
            assert 'APCA-API-KEY-ID' not in request.headers
            return httpx.Response(200, json=reference())
        assert str(request.url) == ASSETS+'AAPL'
        assert request.headers['APCA-API-KEY-ID'] == 'offline-alpaca-id'
        assert request.headers['APCA-API-SECRET-KEY'] == 'offline-alpaca-secret'
        assert 'authorization' not in request.headers
        return httpx.Response(200, json=asset())
    async with client_for(handle) as client:
        adapter = AlpacaAdapter(HttpBudget(client, sec_limiter=permit), MemoryCache())
        security = await adapter.resolve_security('AAPL')
        assert security['cik'] == '0000000001' and security['security_type'] == 'CS'
        assert security['exchange'] == 'XNAS' and security['market_data_provider'] == 'alpaca'
        assert await adapter.resolve_security('AAPL') == security and len(requests) == 3
    assert 'offline-alpaca-secret' not in str(security)


@pytest.mark.parametrize('change,kind', [
    ({'tradable': False}, 'CS'), ({'tradable': 'true'}, 'CS'), ({'class': 'crypto'}, 'CS'),
    ({'status': 'inactive'}, 'CS'), ({'exchange': 'OTC'}, 'CS'),
    ({'name': 'Synthetic ETF Trust'}, 'ETF'), ({'name': 'Synthetic American Depositary Shares'}, 'ADRC'),
    ({'name': 'Synthetic Preferred Stock'}, 'PFD'), ({'name': 'Ambiguous Issuer Name'}, None),
    ({'currency': 'EUR'}, 'CS'), ({'name': 'Synthetic Fund Common Shares'}, 'CEF'),
    ({'name': 'Synthetic Trust Common Shares of Beneficial Interest'}, 'ETF'),
])
async def test_rejects_etfs_adrs_and_unconfirmed_common_stock(alpaca, change, kind):
    async with client_for(lambda r: httpx.Response(200, json=reference(kind=kind)
        if r.url.host == 'api.massive.com' else asset(**change))) as client:
        with pytest.raises(ResearchError, match='IDENTITY_UNAVAILABLE' if kind is None else 'UNSUPPORTED_SECURITY'):
            await AlpacaAdapter(HttpBudget(client), MemoryCache()).resolve_security('AAPL')


@pytest.mark.parametrize('index', [sec_index(ticker='MSFT'), sec_index(exchange='NYSE'),
                                      {'fields': ['ticker'], 'data': [['AAPL']]}, {'fields': [], 'data': []}])
async def test_identity_mapping_must_be_exact_and_complete(alpaca, index):
    async with client_for(lambda r: httpx.Response(200, json=index if r.url.host=='www.sec.gov'
        else reference() if r.url.host=='api.massive.com' else asset())) as client:
        with pytest.raises(ResearchError, match='IDENTITY_UNAVAILABLE'):
            await AlpacaAdapter(HttpBudget(client, sec_limiter=permit), MemoryCache()).resolve_security('AAPL')


async def test_brb_alias_is_explicit_not_generic_punctuation_replacement(alpaca):
    def handle(request):
        if request.url.host=='www.sec.gov':
            return httpx.Response(200, json=sec_index(ticker='BRK-B', exchange='NYSE'))
        if request.url.host=='api.massive.com':
            return httpx.Response(200, json=reference(ticker='BRK.B', exchange='XNYS'))
        assert request.url.path.endswith('/BRK.B')
        return httpx.Response(200, json=asset(symbol='BRK.B', exchange='NYSE'))
    async with client_for(handle) as client:
        security = await AlpacaAdapter(HttpBudget(client, sec_limiter=permit), MemoryCache()).resolve_security('BRK-B')
        assert security['ticker']=='BRK.B' and security['aliases']==['BRK-B']


@pytest.mark.parametrize('status,code', [(404,'TICKER_NOT_FOUND'), (401,'IDENTITY_UNAVAILABLE'), (403,'IDENTITY_UNAVAILABLE')])
async def test_asset_errors_are_not_success_or_fabricated_identity(alpaca, status, code):
    async with client_for(lambda r: httpx.Response(status)) as client:
        with pytest.raises(ResearchError, match=code):
            await AlpacaAdapter(HttpBudget(client), MemoryCache()).resolve_security('AAPL')


async def test_no_keys_or_license_means_no_external_request(alpaca, monkeypatch):
    def denied(request): raise AssertionError('No external request without configuration')
    for field in ['alpaca_api_key', 'alpaca_api_secret', 'massive_api_key', 'research_data_license_confirmed']:
        with monkeypatch.context() as patch:
            patch.setattr(settings, field, False if field.endswith('confirmed') else '')
            async with client_for(denied) as client:
                with pytest.raises(ResearchError, match='DATA_ACCESS_NOT_CONFIGURED'):
                    await AlpacaAdapter(HttpBudget(client), MemoryCache()).resolve_security('AAPL')


async def test_quote_is_completed_delayed_minute_not_latest_or_extended_hours(alpaca):
    def handle(request):
        assert request.url.path == '/v2/stocks/AAPL/bars'
        params=request.url.params
        assert params['timeframe']=='1Min' and params['feed']=='sip' and params['adjustment']=='split'
        assert datetime.fromisoformat(params['end']) == CUTOFF-timedelta(minutes=15)
        return httpx.Response(200, json={'symbol':'AAPL','bars':[
            bar(), bar('2026-11-30T15:45:00Z',c=101), bar('2026-11-30T15:59:00Z',c=102),
            bar('2026-11-30T14:00:00Z',c=102)]})
    async with client_for(handle) as client:
        result=await AlpacaAdapter(HttpBudget(client),MemoryCache()).fetch_price(SECURITY,CUTOFF,sessions(CUTOFF))
    assert result.status=='ok' and result.data['price']==100
    assert result.data['as_of']=='2026-11-30T15:45:00+00:00' and result.data['delay_seconds']==900
    assert result.data['adjustment']=='split_adjusted' and result.provider=='Alpaca'


async def test_early_close_weekend_and_unadjusted_rejected(alpaca):
    now=datetime(2026,11,29,12,tzinfo=UTC)
    def handle(request):
        assert request.url.params['end']=='2026-11-27T18:00:00+00:00'
        return httpx.Response(200,json={'symbol':'AAPL','bars':[bar('2026-11-27T17:59:00Z')]})
    async with client_for(handle) as client:
        result=await AlpacaAdapter(HttpBudget(client),MemoryCache()).fetch_price(SECURITY,now,sessions(now))
        assert result.status=='ok' and result.data['session_label']=='上一交易时段数据'


async def test_daily_at_most_120_complete_split_adjusted_and_sorted(alpaca):
    now=datetime(2026,11,30,21,5,tzinfo=UTC)
    schedule=sessions(now)
    rows=[bar(opened.isoformat()) for day,opened,closed in schedule[-150:]]
    def handle(request):
        assert request.url.params['timeframe']=='1Day' and request.url.params['sort']=='desc'
        assert request.url.params['adjustment']=='split' and request.url.params['feed']=='sip'
        assert datetime.fromisoformat(request.url.params['end'])==now-timedelta(minutes=15)
        return httpx.Response(200,json={'symbol':'AAPL','bars':list(reversed(rows)), 'next_page_token':'bounded-history-not-followed'})
    async with client_for(handle) as client:
        result=await AlpacaAdapter(HttpBudget(client),MemoryCache()).fetch_bars(SECURITY,now,schedule)
    assert len(result.data['bars'])==120 and result.data['bars'][-1]['time']=='2026-11-27'
    assert [b['time'] for b in result.data['bars']]==sorted(b['time'] for b in result.data['bars'])
    assert result.data['adjustment']=='split_adjusted'


@pytest.mark.parametrize('raw', [{'symbol':'MSFT','bars':[]}, {}, {'symbol':'AAPL','bars':{}}, {'symbol':'AAPL','bars':[bar(v=-1)]}])
async def test_malformed_bars_never_create_zero_or_wrong_ticker_quotes(alpaca,raw):
    async with client_for(lambda r:httpx.Response(200,json=raw)) as client:
        adapter=AlpacaAdapter(HttpBudget(client),MemoryCache())
        if raw.get('bars') and isinstance(raw['bars'],list):
            assert (await adapter.fetch_price(SECURITY,CUTOFF,sessions(CUTOFF))).status=='missing'
        else:
            with pytest.raises(ResearchError,match='PRICE_BASIS_INVALID'):
                await adapter.fetch_price(SECURITY,CUTOFF,sessions(CUTOFF))


async def test_conflicting_daily_bar_is_rejected(alpaca):
    async with client_for(lambda r:httpx.Response(200,json={'symbol':'AAPL','bars':[
            bar('2026-11-27T05:00:00Z'),bar('2026-11-27T05:00:00Z',c=101)]})) as client:
        with pytest.raises(ResearchError,match='CONFLICTING_BARS'):
            await AlpacaAdapter(HttpBudget(client),MemoryCache()).fetch_bars(SECURITY,CUTOFF,sessions(CUTOFF))


async def test_news_normalization_cutoff_duplicates_and_no_credential_urls(alpaca):
    def handle(request):
        assert request.url.path=='/v1beta1/news' and request.url.params['symbols']=='AAPL'
        assert datetime.fromisoformat(request.url.params['end'])==CUTOFF-timedelta(minutes=15)
        return httpx.Response(200,json={'news':[
            news(),news(),news(id=2,url='https://example.org/news/1'),
            news(id=3,created_at='2026-11-30T15:59:00Z',updated_at='2026-11-30T15:59:00Z'),
            news(id=4,updated_at='2026-11-30T15:59:00Z'),news(id=5,symbols=['MSFT']),
            news(id=6,url='https://example.org/news/secret?alpaca_api_secret=hidden')]})
    async with client_for(handle) as client:
        result=await AlpacaAdapter(HttpBudget(client),MemoryCache()).fetch_news(SECURITY,CUTOFF)
    assert result.status=='ok' and len(result.data)==1 and result.data[0]['publisher']=='Synthetic publisher'
    assert result.data[0]['id'].startswith('alpaca_news_') and result.as_of==CUTOFF-timedelta(minutes=15)


@pytest.mark.parametrize('missing',['alpaca_api_key','alpaca_api_secret','massive_api_key','research_llm_api_key','research_llm_model','research_data_license_confirmed',None])
def test_live_mode_requires_selected_provider_both_keys_and_model(missing):
    config={'market_data_provider':'alpaca','research_mode':'live','research_data_license_confirmed':True,
            'alpaca_api_key':'offline','alpaca_api_secret':'offline','massive_api_key':'offline-reference',
            'research_llm_api_key':'offline','research_llm_model':'offline'}
    if missing:config[missing]=False if missing.endswith('confirmed') else ''
    assert effective_mode(SimpleNamespace(**config))==('live' if missing is None else 'demo')


async def test_alpaca_full_pipeline_preserves_sec_contract_and_provider_names(alpaca):
    def handle(request):
        path=request.url.path
        if request.url.host=='api.massive.com':return httpx.Response(200,json=reference())
        if path.startswith('/v2/assets/'):return httpx.Response(200,json=asset())
        if str(request.url)==SEC_INDEX:return httpx.Response(200,json=sec_index())
        if '/submissions/' in path:return httpx.Response(200,json=submissions(filing()))
        if '/companyfacts/' in path:return httpx.Response(200,json=companyfacts({
            'Revenues':concept(fact(100)), 'NetIncomeLoss':concept(fact(10)),
            'CashAndCashEquivalentsAtCarryingValue':concept(fact(20,start=None)),
            'Liabilities':concept(fact(30,start=None)),
            'NetCashProvidedByUsedInOperatingActivities':concept(fact(15,start='2026-01-01'))}))
        if path=='/v1beta1/news':return httpx.Response(200,json={'news':[news()]})
        return httpx.Response(200,json={'symbol':'AAPL','bars':[
            bar('2026-11-27T05:00:00Z',o=98,h=100,l=97,c=99) if request.url.params['timeframe']=='1Day' else bar()]})
    saved=[];snapshots=[]
    class Model(DemoModel):
        async def generate(self,snapshot,repair=False):
            payload=await super().generate(snapshot,repair)
            source='sec_0000000001-26-000001'
            for part in [*payload['summary']['key_points'],*payload['sections'].values()]:
                part['evidence_ids']=[source if key=='demo_filing' else key for key in part['evidence_ids']]
            payload['sections']['fundamentals'].update(evidence_ids=[source],metric_refs=['revenue'])
            return payload
    async def emit(*args):pass
    async def persist(report):saved.append(report)
    async def snapshot(data,key):snapshots.append(data)
    async with client_for(handle) as client:
        tools=LiveTools(HttpBudget(client,sec_limiter=permit),MemoryCache())
        security={**await tools.resolve_security('AAPL'),'id':SECURITY['id']}
        report=await analyze(security,tools,Model(),emit,persist,snapshot,'offline_alpaca',analysis_as_of=CUTOFF)
    assert report['status']=='completed' and len(report['metrics'])==7 and len(saved)==1
    assert {s['provider'] for s in report['sources']}=={'SEC','Alpaca'}
    assert set(report['security'])=={'id','ticker','name','exchange','currency'}
    assert snapshots[0]['security']['security_type_source']=='massive'
    validate_report(report,snapshots[0])


async def test_cached_news_updated_after_an_earlier_cutoff_is_not_reused(alpaca):
    def handle(request):
        if request.url.path=='/v1beta1/news':
            return httpx.Response(200,json={'news':[news(updated_at='2026-11-30T15:49:00Z')]})
        return httpx.Response(200,json={'symbol':'AAPL','bars':[
            bar('2026-11-27T05:00:00Z') if request.url.params['timeframe']=='1Day' else bar()]})
    async with client_for(handle) as client:
        tools=LiveTools(HttpBudget(client),MemoryCache())
        security={**SECURITY,'cik':None,'market_data_provider':'alpaca'}
        later=await tools.fetch(security,CUTOFF+timedelta(minutes=5))
        assert len(later['news'].data)==1
        earlier=await tools.fetch(security,CUTOFF)
        assert earlier['news'].data==[] and earlier['news'].as_of==CUTOFF-timedelta(minutes=15)


async def test_task_cannot_silently_change_market_provider(integrated,alpaca,monkeypatch):
    client,repo,sender,_=integrated
    headers=await sign_in(client,sender)
    from uuid import UUID,uuid4
    user=(await client.get('/api/v1/auth/me',headers=headers)).json()['id']
    security=await repo.security({**await DemoTools().resolve_security('AAPL'),'market_data_provider':'massive'},mode='live')
    monkeypatch.setattr(settings,'research_mode','live');monkeypatch.setattr(settings,'research_llm_model','offline')
    monkeypatch.setattr(settings,'research_llm_api_key','offline')
    rid=await repo.create(UUID(user),uuid4(),'provider-change',security,mode='live')
    await run_job(await repo.claim(),repo)
    state=await repo.read_run(UUID(user),rid)
    assert state['error_code']=='LIVE_DATA_PROVIDER_CHANGED' and not state['is_demo']
