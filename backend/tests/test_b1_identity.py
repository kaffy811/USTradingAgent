"""Offline securities metadata: issuer names never establish security type.

Fixtures model the provider schemas and independently known security categories;
they are not an export of current live Alpaca/Massive responses.
"""
import copy

import httpx
import pytest

from app.core.config import settings
from app.us_research.adapters.alpaca import AlpacaAdapter
from app.us_research.contracts import ResearchError
from app.us_research.tools import HttpBudget
from tests.data_helpers import MemoryCache


async def permit():
    pass


@pytest.fixture
def metadata_access(monkeypatch):
    monkeypatch.setattr(settings, 'research_data_license_confirmed', True)
    monkeypatch.setattr(settings, 'alpaca_api_key', 'offline-alpaca-key')
    monkeypatch.setattr(settings, 'alpaca_api_secret', 'offline-alpaca-secret')
    monkeypatch.setattr(settings, 'massive_api_key', 'offline-reference-key')
    monkeypatch.setattr(settings, 'research_massive_daily_limit', 100)
    monkeypatch.setattr(settings, 'sec_user_agent', 'Offline identity tests contact@example.org')
    monkeypatch.setattr('app.us_research.cache.massive_limit', permit)


def transport_for(ticker, name, kind='CS', *, cik=320193, exchange='XNAS',
                  reference_changes=None, index_changes=None, seen=None):
    canonical = 'BRK.B' if ticker == 'BRK-B' else ticker
    venue = 'NYSE' if exchange == 'XNYS' else 'NASDAQ'
    reference = {'ticker': canonical, 'name': name, 'type': kind, 'active': True,
                 'locale': 'us', 'market': 'stocks', 'currency_name': 'usd',
                 'primary_exchange': exchange, 'cik': str(cik)}
    reference.update(reference_changes or {})
    index = {'cik': cik, 'name': name, 'ticker': 'BRK-B' if canonical == 'BRK.B' else canonical,
             'exchange': 'NYSE' if venue == 'NYSE' else 'Nasdaq'}
    index.update(index_changes or {})
    def handle(request):
        if seen is not None:
            seen.append(request)
        if request.url.host == 'paper-api.alpaca.markets':
            assert request.url.path == '/v2/assets/' + canonical
            assert request.headers['APCA-API-KEY-ID'] == 'offline-alpaca-key'
            assert 'authorization' not in request.headers
            return httpx.Response(200, json={'symbol': canonical, 'name': name, 'class': 'us_equity',
                'exchange': venue, 'status': 'active', 'tradable': True})
        if request.url.host == 'api.massive.com':
            assert request.url.path == '/v3/reference/tickers'
            assert request.url.params['ticker'] == canonical
            assert request.headers['Authorization'] == 'Bearer offline-reference-key'
            assert 'APCA-API-KEY-ID' not in request.headers
            if request.url.params['active'] == 'false':
                return httpx.Response(200, json={'status': 'OK', 'results': []})
            assert request.url.params['active'] == 'true'
            return httpx.Response(200, json={'status': 'OK', 'results': [reference]})
        assert request.url.host == 'www.sec.gov'
        assert request.url.path == '/files/company_tickers_exchange.json'
        assert 'authorization' not in request.headers and 'APCA-API-SECRET-KEY' not in request.headers
        return httpx.Response(200, json={'fields': ['cik', 'name', 'ticker', 'exchange'],
            'data': [[index[k] for k in ['cik', 'name', 'ticker', 'exchange']]]})
    return httpx.MockTransport(handle)


@pytest.mark.parametrize('ticker,name,cik,exchange', [
    ('AAPL', 'Apple Inc.', 320193, 'XNAS'),
    ('NVDA', 'NVIDIA Corporation', 1045810, 'XNAS'),
    ('BRK.B', 'Berkshire Hathaway Inc. Class B', 1067983, 'XNYS'),
    ('BRK-B', 'Berkshire Hathaway Inc. Class B', 1067983, 'XNYS'),
    ('NTRS', 'Northern Trust Corporation', 73124, 'XNAS'),
])
async def test_common_stock_uses_reference_type_not_issuer_name(metadata_access, ticker, name, cik, exchange):
    seen = []
    async with httpx.AsyncClient(transport=transport_for(ticker, name, cik=cik, exchange=exchange, seen=seen)) as client:
        adapter = AlpacaAdapter(HttpBudget(client, sec_limiter=permit), MemoryCache())
        security = await adapter.resolve_security(ticker)
        assert security['ticker'] == ('BRK.B' if ticker == 'BRK-B' else ticker)
        assert security['security_type'] == 'CS' and security['cik'] == str(cik).zfill(10)
        assert security['market_data_provider'] == 'alpaca'
        assert security['security_type_source'] == 'massive'
        assert security['exchange'] == exchange and security['name'] == name
        assert await adapter.resolve_security(ticker) == security
    assert len(seen) == 3, 'Each source is queried once; valid identity cache is reused'


@pytest.mark.parametrize('ticker,kind,cik', [('SPY', 'ETF', 884394), ('TSM', 'ADRC', 1046179),
    ('NTRSO', 'PFD', 73124), ('PREF', 'ADRP', 1), ('RIGHT', 'RIGHT', 1), ('WARR', 'WARRANT', 1)])
async def test_excluded_type_does_not_become_common_stock_even_with_positive_name(metadata_access, ticker, kind, cik):
    async with httpx.AsyncClient(transport=transport_for(ticker, 'Misleading Common Stock', kind, cik=cik)) as client:
        with pytest.raises(ResearchError, match='UNSUPPORTED_SECURITY') as error:
            await AlpacaAdapter(HttpBudget(client, sec_limiter=permit), MemoryCache()).resolve_security(ticker)
        assert error.value.status == 422


@pytest.mark.parametrize('reference,index', [
    ({'primary_exchange': 'XNYS'}, {}),
    ({'cik': '1067983'}, {}),
    ({}, {'exchange': 'NYSE'}),
    ({}, {'ticker': 'MSFT'}),
])
async def test_cross_source_identity_must_agree(metadata_access, reference, index):
    async with httpx.AsyncClient(transport=transport_for('AAPL', 'Apple Inc.',
        reference_changes=reference, index_changes=index)) as client:
        with pytest.raises(ResearchError, match='IDENTITY_UNAVAILABLE'):
            await AlpacaAdapter(HttpBudget(client, sec_limiter=permit), MemoryCache()).resolve_security('AAPL')


async def test_same_cik_cannot_substitute_another_share_class(metadata_access):
    async with httpx.AsyncClient(transport=transport_for('BRK.B', 'Berkshire Hathaway Inc. Class B',
        cik=1067983, exchange='XNYS', reference_changes={'ticker': 'BRK.A'})) as client:
        with pytest.raises(ResearchError, match='IDENTITY_UNAVAILABLE'):
            await AlpacaAdapter(HttpBudget(client, sec_limiter=permit), MemoryCache()).resolve_security('BRK.B')


@pytest.mark.parametrize('value', [None, '', 123, True])
async def test_unconfirmed_reference_type_is_unavailable_not_common_stock(metadata_access, value):
    async with httpx.AsyncClient(transport=transport_for('AAPL', 'Apple Inc.', reference_changes={'type': value})) as client:
        with pytest.raises(ResearchError, match='IDENTITY_UNAVAILABLE'):
            await AlpacaAdapter(HttpBudget(client, sec_limiter=permit), MemoryCache()).resolve_security('AAPL')


async def test_no_reference_key_stops_before_any_provider_request(metadata_access, monkeypatch):
    monkeypatch.setattr(settings, 'massive_api_key', '')
    def denied(request):
        raise AssertionError('Missing reference credentials must not issue a request')
    async with httpx.AsyncClient(transport=httpx.MockTransport(denied)) as client:
        with pytest.raises(ResearchError, match='DATA_ACCESS_NOT_CONFIGURED'):
            await AlpacaAdapter(HttpBudget(client, sec_limiter=permit), MemoryCache()).resolve_security('AAPL')


async def test_reference_failure_does_not_fall_back_to_name_or_cache_identity(metadata_access):
    cache = MemoryCache()
    def handle(request):
        if request.url.host == 'paper-api.alpaca.markets':
            return httpx.Response(200, json={'symbol': 'AAPL', 'name': 'Apple Inc. Common Stock',
                'class': 'us_equity', 'exchange': 'NASDAQ', 'status': 'active', 'tradable': True})
        return httpx.Response(403)
    async with httpx.AsyncClient(transport=httpx.MockTransport(handle)) as client:
        with pytest.raises(ResearchError, match='IDENTITY_UNAVAILABLE'):
            await AlpacaAdapter(HttpBudget(client, sec_limiter=permit), cache).resolve_security('AAPL')
    assert not any(key.startswith('identity:alpaca:') for key in cache.values)


@pytest.mark.parametrize('rows', [['invalid-item'], [None], [42]])
async def test_malformed_reference_rows_fail_as_identity_unavailable(metadata_access, rows):
    def handle(request):
        if request.url.host == 'paper-api.alpaca.markets':
            return httpx.Response(200, json={'symbol': 'AAPL', 'name': 'Apple Inc.',
                'class': 'us_equity', 'exchange': 'NASDAQ', 'status': 'active', 'tradable': True})
        return httpx.Response(200, json={'status': 'OK', 'results': rows})
    async with httpx.AsyncClient(transport=httpx.MockTransport(handle)) as client:
        with pytest.raises(ResearchError, match='IDENTITY_UNAVAILABLE'):
            await AlpacaAdapter(HttpBudget(client, sec_limiter=permit), MemoryCache()).resolve_security('AAPL')


async def test_legacy_name_based_cache_cannot_bypass_type_verification(metadata_access):
    cache = MemoryCache()
    cache.values['identity:alpaca:v1:AAPL'] = {'ticker': 'AAPL', 'security_type': 'CS',
        'currency': 'USD', 'active': True, 'cik': '0000320193', 'market_data_provider': 'alpaca'}
    async with httpx.AsyncClient(transport=transport_for('AAPL', 'Apple Inc.', 'ETF')) as client:
        with pytest.raises(ResearchError, match='UNSUPPORTED_SECURITY'):
            await AlpacaAdapter(HttpBudget(client, sec_limiter=permit), cache).resolve_security('AAPL')


async def test_older_reference_cache_is_not_reused_for_a_new_identity(metadata_access):
    cache = MemoryCache()
    cache.values['identity:AAPL'] = {'ticker': 'AAPL', 'name': 'Apple Inc.', 'exchange': 'XNAS',
        'security_type': 'CS', 'cik': '0000320193', 'currency': 'USD', 'active': True, 'aliases': []}
    async with httpx.AsyncClient(transport=transport_for('AAPL', 'Apple Inc.', 'ETF')) as client:
        with pytest.raises(ResearchError, match='UNSUPPORTED_SECURITY'):
            await AlpacaAdapter(HttpBudget(client, sec_limiter=permit), cache).resolve_security('AAPL')


async def test_reference_requests_cannot_exceed_the_shared_attempt_budget(metadata_access):
    seen = []
    async with httpx.AsyncClient(transport=transport_for('AAPL', 'Apple Inc.', seen=seen)) as client:
        http = HttpBudget(client, sec_limiter=permit)
        http.attempts = 11
        with pytest.raises(ResearchError, match='IDENTITY_UNAVAILABLE'):
            await AlpacaAdapter(http, MemoryCache()).resolve_security('AAPL')
    assert http.attempts == 12 and len(seen) == 1


async def test_alpaca_and_reference_requests_use_separate_limits_in_one_budget(metadata_access, monkeypatch):
    limits = []
    async def reference_limit(): limits.append('massive')
    async def alpaca_limit(): limits.append('alpaca')
    monkeypatch.setattr('app.us_research.cache.massive_limit', reference_limit)
    async with httpx.AsyncClient(transport=transport_for('AAPL', 'Apple Inc.')) as client:
        http = HttpBudget(client, sec_limiter=permit)
        http.provider_limiter = alpaca_limit
        await AlpacaAdapter(http, MemoryCache()).resolve_security('AAPL')
    assert http.attempts == 3
    assert limits == ['alpaca', 'massive']


@pytest.mark.parametrize('mutation', [
    lambda value: ['wrong-shape'],
    lambda value: {**value, 'cik': None},
    lambda value: {**value, 'cik': 320193},
    lambda value: {**value, 'name': ''},
    lambda value: {**value, 'exchange': 'OTC'},
    lambda value: {**value, 'aliases': ['MSFT']},
])
async def test_invalid_identity_cache_fails_safely(metadata_access, mutation):
    cache = MemoryCache()
    async with httpx.AsyncClient(transport=transport_for('AAPL', 'Apple Inc.')) as client:
        adapter = AlpacaAdapter(HttpBudget(client, sec_limiter=permit), cache)
        await adapter.resolve_security('AAPL')
        key = next(key for key in cache.values if key.startswith('identity:alpaca:'))
        cache.values[key] = mutation(copy.deepcopy(cache.values[key]))
        with pytest.raises(ResearchError, match='IDENTITY_UNAVAILABLE'):
            await adapter.resolve_security('AAPL')
