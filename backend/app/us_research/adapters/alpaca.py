"""Fixed Alpaca Basic historical SIP endpoints, delayed at least 15 minutes.

us_equity alone includes ETFs. Verify type with the existing licensed Massive
reference adapter, then agree on exact ticker, exchange and CIK with SEC.
Issuer names never establish security type. Market data stays on Alpaca.
"""
import re
from datetime import datetime, timedelta
from urllib.parse import quote

from app.core.config import settings
from app.us_research.adapters.calendar import quote_session, select_quote
from app.us_research.adapters.common import ET, UTC, finite_number, result, safe_url, utc
from app.us_research.adapters.massive import ALIASES, MassiveAdapter
from app.us_research.contracts import ResearchError

ASSETS = 'https://paper-api.alpaca.markets/v2/assets/'
DATA = 'https://data.alpaca.markets'
SEC_INDEX = 'https://www.sec.gov/files/company_tickers_exchange.json'
EXCHANGES = {'NYSE': 'XNYS', 'NASDAQ': 'XNAS', 'AMEX': 'XASE', 'ARCA': 'ARCX',
             'NYSEARCA': 'ARCX', 'BATS': 'BATS', 'IEX': 'IEXG'}
SEC_EXCHANGES = {'nyse': 'XNYS', 'nasdaq': 'XNAS', 'amex': 'XASE', 'nyse arca': 'ARCX',
                 'cboe': 'BATS', 'bats': 'BATS', 'iex': 'IEXG'}


class AlpacaAdapter:
    def __init__(self, http, cache):
        self.http, self.cache = http, cache

    async def resolve_security(self, ticker):
        if (not settings.research_data_license_confirmed or not settings.alpaca_api_key
                or not settings.alpaca_api_secret or not settings.massive_api_key):
            raise ResearchError('DATA_ACCESS_NOT_CONFIGURED', '真实数据接入尚未配置。', 503, False)
        canonical = ALIASES.get(ticker, ticker)
        # Do not trust v1 identities that were classified from display names.
        key = 'identity:alpaca:v2:massive-cs:' + canonical
        cached = await self.cache.get(key)
        if cached:
            if (not isinstance(cached, dict)
                    or not all(isinstance(cached.get(field), str) and cached[field].strip()
                               for field in ('ticker', 'name', 'exchange', 'cik'))
                    or cached.get('ticker') != canonical or cached.get('market_data_provider') != 'alpaca'
                    or cached.get('security_type') != 'CS' or cached.get('active') is not True
                    or cached.get('security_type_source') != 'massive'
                    or cached.get('exchange') not in EXCHANGES.values()
                    or cached.get('aliases') != sorted(alias for alias, target in ALIASES.items() if target == canonical)
                    or cached.get('currency') != 'USD' or not re.fullmatch(r'[0-9]{10}', cached['cik'])):
                raise ResearchError('IDENTITY_UNAVAILABLE', '股票代码校验服务暂时不可用，请稍后重试。')
            return cached
        try:
            raw = await self.http.get(ASSETS + quote(canonical, safe=''))
            if not isinstance(raw, dict) or raw.get('symbol') != canonical or not isinstance(raw.get('name'), str):
                raise ValueError()
            name = raw['name'].strip()
            if not name:
                raise ValueError()
            if (raw.get('class') != 'us_equity' or raw.get('status') != 'active' or raw.get('tradable') is not True
                    or raw.get('exchange') not in EXCHANGES or raw.get('currency', 'USD') != 'USD'):
                raise ResearchError('UNSUPPORTED_SECURITY', '该证券暂不支持分析。首版仅支持活跃挂牌普通股。', 422, False)
            from app.us_research.cache import massive_limit
            # Fresh reference evidence on each Alpaca identity-cache miss avoids
            # extending the life of an older Massive cache entry by another day.
            reference = await MassiveAdapter(self.http, self.cache).resolve_security(
                canonical, force_refresh=True, provider_limiter=massive_limit)
            index = await self.cache.get('identity:sec:tickers:v1')
            if index is None:
                index = await self.http.get(SEC_INDEX, sec=True)
                if not isinstance(index, dict) or not isinstance(index.get('fields'), list) or not isinstance(index.get('data'), list):
                    raise ValueError()
                await self.cache.set('identity:sec:tickers:v1', index, 86400)
            fields = index['fields']
            if not {'cik', 'ticker', 'exchange'} <= set(fields):
                raise ValueError()
            matches = []
            for row in index['data']:
                if not isinstance(row, list) or len(row) != len(fields):
                    raise ValueError()
                item = dict(zip(fields, row))
                if ALIASES.get(item.get('ticker'), item.get('ticker')) == canonical:
                    matches.append(item)
            if len(matches) != 1:
                raise ValueError()
            cik, exchange = matches[0]['cik'], EXCHANGES[raw['exchange']]
            if (isinstance(cik, bool) or not re.fullmatch(r'[0-9]{1,10}', str(cik))
                    or SEC_EXCHANGES.get(str(matches[0]['exchange']).lower()) != exchange
                    or reference['ticker'] != canonical or reference['exchange'] != exchange
                    or reference['currency'] != 'USD' or reference['cik'] != str(cik).zfill(10)):
                raise ValueError()
            security = {'ticker': canonical, 'name': name, 'exchange': exchange, 'security_type': 'CS',
                        'cik': str(cik).zfill(10), 'active': True, 'currency': 'USD',
                        'market_data_provider': 'alpaca',
                        'security_type_source': 'massive',
                        'aliases': sorted(alias for alias, target in ALIASES.items() if target == canonical)}
            await self.cache.set(key, security, 86400)
            return security
        except ResearchError as exc:
            if exc.code in {'UNSUPPORTED_SECURITY', 'DATA_ACCESS_NOT_CONFIGURED'}:
                raise
            if exc.code == 'PROVIDER_NOT_FOUND':
                raise ResearchError('TICKER_NOT_FOUND', '未找到该股票代码，请检查拼写后重试。', 404, False) from None
            raise ResearchError('IDENTITY_UNAVAILABLE', '股票代码校验服务暂时不可用，请稍后重试。') from None
        except (KeyError, ValueError, TypeError):
            raise ResearchError('IDENTITY_UNAVAILABLE', '股票代码校验服务暂时不可用，请稍后重试。') from None

    def _bars_url(self, security):
        return DATA + '/v2/stocks/' + quote(security['ticker'], safe='') + '/bars'

    @staticmethod
    def _rows(raw, security):
        if (not isinstance(raw, dict) or raw.get('symbol') != security['ticker'] or 'bars' not in raw
                or raw['bars'] is not None and not isinstance(raw['bars'], list)):
            raise ResearchError('PRICE_BASIS_INVALID', '行情证券或拆股调整口径异常。')
        return raw['bars'] or []

    @staticmethod
    def _bar(row):
        if not isinstance(row, dict) or not all(finite_number(row.get(k)) for k in ('o', 'h', 'l', 'c', 'v')):
            return None
        if row['v'] < 0 or not 0 < row['l'] <= min(row['o'], row['c']) <= max(row['o'], row['c']) <= row['h']:
            return None
        try:
            stamp = utc(row['t'])
        except (KeyError, TypeError, ValueError, AttributeError, OverflowError):
            return None
        return {**row, 'stamp': stamp, 't': int(stamp.timestamp() * 1000)}

    async def fetch_price(self, security, now, schedule):
        now = utc(now)
        session = quote_session(now, schedule)
        if session is None:
            return result('missing', 'Alpaca', reason='NO_QUOTE')
        cutoff = now - timedelta(minutes=15)
        url = self._bars_url(security)
        raw = await self.http.get(url, {'timeframe': '1Min', 'start': session[1].isoformat(),
                                       'end': min(cutoff, session[2]).isoformat(), 'feed': 'sip',
                                       'adjustment': 'split', 'sort': 'desc', 'limit': 1000})
        rows = [bar for row in self._rows(raw, security) if (bar := self._bar(row)) is not None]
        data = select_quote(rows, now, schedule)
        if data:
            return result('ok', 'Alpaca', data, as_of=utc(data['as_of']), url=url)
        return result('stale' if rows else 'missing', 'Alpaca', reason='NO_FRESH_QUOTE' if rows else 'NO_QUOTE')

    async def fetch_bars(self, security, now, schedule):
        now = utc(now)
        cutoff = now - timedelta(minutes=15)
        url = self._bars_url(security)
        raw = await self.http.get(url, {'timeframe': '1Day', 'start': (now - timedelta(days=365)).isoformat(),
                                       'end': cutoff.isoformat(), 'feed': 'sip', 'adjustment': 'split',
                                       'sort': 'desc', 'limit': 121})
        completed = {day: closed for day, opened, closed in schedule if closed <= cutoff}
        by_day = {}
        for row in self._rows(raw, security):
            bar = self._bar(row)
            if bar is None:
                continue
            day = bar['stamp'].astimezone(ET).date().isoformat()
            if day not in completed or bar['stamp'] > cutoff:
                continue
            normalized = dict(time=day, open=bar['o'], high=bar['h'], low=bar['l'], close=bar['c'], volume=bar['v'])
            if day in by_day and normalized != by_day[day]:
                raise ResearchError('CONFLICTING_BARS', '日线数据存在冲突。')
            by_day[day] = normalized
        bars = [by_day[day] for day in sorted(by_day)[-120:]]
        return result('ok' if bars else 'missing', 'Alpaca',
                      {'bars': bars, 'adjustment': 'split_adjusted', 'currency': 'USD', 'ticker': security['ticker']},
                      reason=None if bars else 'NO_BARS', as_of=completed[bars[-1]['time']] if bars else None, url=url)

    async def fetch_news(self, security, now):
        cutoff = utc(now) - timedelta(minutes=15)
        raw = await self.http.get(DATA + '/v1beta1/news', {'symbols': security['ticker'],
                                  'start': (cutoff - timedelta(days=7)).isoformat(), 'end': cutoff.isoformat(),
                                  'sort': 'desc', 'limit': 50, 'include_content': 'false'})
        if not isinstance(raw, dict) or not isinstance(raw.get('news'), list):
            raise ResearchError('PROVIDER_INVALID_RESPONSE', '数据接口返回异常。')
        news = []
        for item in raw['news']:
            try:
                published = utc(item['created_at'])
                updated = utc(item.get('updated_at', item['created_at']))
                url = safe_url(item.get('url'))
                symbols = item.get('symbols')
                if (not url or not cutoff - timedelta(days=7) <= published <= updated <= cutoff
                        or not isinstance(symbols, list) or security['ticker'] not in symbols
                        or not all(isinstance(t, str) for t in symbols)
                        or not isinstance(item.get('headline'), str) or not item['headline'].strip()
                        or not isinstance(item.get('summary', ''), str) or not isinstance(item.get('source', ''), str)):
                    continue
                identity = 'alpaca_news_' + str(item['id'])
                if not re.fullmatch(r'[A-Za-z0-9_.:-]{1,200}', identity):
                    continue
                news.append({'id': identity, 'title': item['headline'][:300], 'description': item.get('summary', '')[:1200],
                             'publisher': item.get('source', '')[:200], 'published_at': published.isoformat(),
                             'updated_at': updated.isoformat(), 'url': url, 'related_tickers': symbols})
            except (KeyError, ValueError, TypeError, AttributeError):
                continue
        output, ids, urls = [], set(), set()
        for item in sorted(news, key=lambda n: (n['published_at'], n['id']), reverse=True):
            if item['id'] not in ids and item['url'] not in urls:
                output.append(item); ids.add(item['id']); urls.add(item['url'])
        return result('ok', 'Alpaca', output[:10], reason=None if output else 'NO_NEWS', as_of=cutoff)
