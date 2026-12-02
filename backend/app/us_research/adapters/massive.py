"""One licensed provider, fixed endpoints and a reviewed alias allowlist."""
import re
from datetime import datetime, timedelta
from urllib.parse import quote

from app.core.config import settings
from app.us_research.adapters.calendar import quote_session, select_quote
from app.us_research.adapters.common import ET, UTC, finite_number, result, safe_url, utc
from app.us_research.contracts import ResearchError

# A candidate is only accepted after the canonical security is verified upstream.
# No global punctuation replacement and no CIK-based share-class merging.
ALIASES = {'BRK-B': 'BRK.B'}
EXCHANGES = {'XNYS', 'XNAS', 'XASE', 'ARCX', 'BATS', 'IEXG'}


def validate_aggregates(raw, ticker):
    if (not isinstance(raw, dict) or raw.get('ticker') != ticker or raw.get('adjusted') is not True
            or not isinstance(raw.get('results', []), list)):
        raise ResearchError('PRICE_BASIS_INVALID', '行情证券或拆股调整口径异常。')
    return raw.get('results', [])


class MassiveAdapter:
    def __init__(self, http, cache):
        self.http, self.cache = http, cache

    async def resolve_security(self, ticker, *, force_refresh=False, provider_limiter=None):
        if not settings.research_data_license_confirmed or not settings.massive_api_key:
            raise ResearchError('DATA_ACCESS_NOT_CONFIGURED', '真实数据接入尚未配置。', 503, False)
        canonical = ALIASES.get(ticker, ticker)
        hit = None if force_refresh else await self.cache.get(f'identity:{canonical}')
        if hit:
            if hit.get('_not_found'):
                raise ResearchError('TICKER_NOT_FOUND', '未找到该股票代码，请检查拼写后重试。', 404, False)
            return self._security(hit, normalized=True)
        try:
            options = {'provider_limiter': provider_limiter} if provider_limiter is not None else {}
            raw = await self.http.get('https://api.massive.com/v3/reference/tickers',
                                     {'ticker': canonical, 'market': 'stocks', 'active': 'true', 'limit': 10}, **options)
            if (not isinstance(raw, dict) or raw.get('status') not in {None,'OK'}
                    or ('results' not in raw and raw.get('status')!='OK')
                    or not isinstance(raw.get('results', []), list)
                    or not all(isinstance(item, dict) for item in raw.get('results', []))):
                raise ValueError('Invalid identity response')
            matches = [item for item in raw.get('results', []) if item.get('ticker') == canonical]
            if not matches:
                inactive = await self.http.get('https://api.massive.com/v3/reference/tickers',
                                              {'ticker': canonical, 'market': 'stocks', 'active': 'false', 'limit': 10}, **options)
                if (not isinstance(inactive,dict) or inactive.get('status') not in {None,'OK'}
                        or ('results' not in inactive and inactive.get('status')!='OK')
                        or not isinstance(inactive.get('results',[]),list)
                        or not all(isinstance(item, dict) for item in inactive.get('results', []))):
                    raise ValueError('Invalid inactive identity response')
                if any(item.get('ticker') == canonical for item in inactive.get('results', [])):
                    raise ResearchError('UNSUPPORTED_SECURITY', '该证券暂不支持分析。首版仅支持活跃挂牌普通股。', 422, False)
                await self.cache.set(f'identity:{canonical}', {'_not_found': True}, 300)
                raise ResearchError('TICKER_NOT_FOUND', '未找到该股票代码，请检查拼写后重试。', 404, False)
            if len(matches) != 1:
                raise ValueError('Ambiguous identity')
            security = self._security(matches[0])
            await self.cache.set(f'identity:{canonical}', security, 86400)
            return security
        except ResearchError as exc:
            if exc.code in {'TICKER_NOT_FOUND', 'UNSUPPORTED_SECURITY', 'DATA_ACCESS_NOT_CONFIGURED'}:
                raise
            raise ResearchError('IDENTITY_UNAVAILABLE', '股票代码校验服务暂时不可用，请稍后重试。') from None
        except (KeyError, TypeError, ValueError):
            raise ResearchError('IDENTITY_UNAVAILABLE', '股票代码校验服务暂时不可用，请稍后重试。') from None

    @staticmethod
    def _security(item, normalized=False):
        kind = item.get('security_type') if normalized else item.get('type')
        exchange = item.get('exchange') if normalized else item.get('primary_exchange')
        currency = item.get('currency') if normalized else item.get('currency_name')
        if (not all(isinstance(value,str) and value for value in (kind,exchange,currency,item.get('ticker'),item.get('name')))
                or not isinstance(item.get('active'),bool)
                or (not normalized and not all(isinstance(item.get(key),str) and item[key] for key in ('locale','market')))):
            raise ValueError('Incomplete identity metadata')
        if (item.get('active') is not True or kind != 'CS' or exchange not in EXCHANGES
                or (not normalized and (item.get('locale') != 'us' or item.get('market') != 'stocks'))
                or not isinstance(currency, str) or currency.upper() != 'USD'):
            raise ResearchError('UNSUPPORTED_SECURITY', '该证券暂不支持分析。首版仅支持活跃挂牌普通股。', 422, False)
        ticker, name, cik = item['ticker'], item['name'], item.get('cik')
        if cik=='':cik=None
        if not isinstance(name, str) or not name.strip():
            raise ValueError('Missing issuer name')
        if cik is not None and not re.fullmatch(r'[0-9]{1,10}', str(cik)):
            raise ValueError('Invalid CIK')
        return {'ticker': ticker, 'name': name, 'exchange': exchange, 'security_type': kind,
                'cik': str(cik).zfill(10) if cik is not None else None, 'active': True, 'currency': 'USD',
                'aliases': sorted(alias for alias, target in ALIASES.items() if target == ticker),
                'market_data_provider': 'massive'}

    async def fetch_price(self, security, cutoff, schedule):
        session = quote_session(cutoff, schedule)
        if session is None:
            return result('missing', 'Massive', reason='NO_QUOTE')
        day = session[0]
        raw = await self.http.get(f'https://api.massive.com/v2/aggs/ticker/{quote(security["ticker"], safe="")}'
                                  f'/range/1/minute/{day}/{day}',
                                  {'adjusted': 'true', 'sort': 'desc', 'limit': 50000})
        rows = validate_aggregates(raw, security['ticker'])
        data = select_quote(rows, cutoff, schedule)
        if data:
            return result('ok', 'Massive', data, as_of=utc(data['as_of']))
        # Existing regular-session bars which cannot pass freshness are stale evidence.
        state = 'stale' if rows else 'missing'
        return result(state, 'Massive', reason='NO_FRESH_QUOTE' if rows else 'NO_QUOTE')

    async def fetch_bars(self, security, cutoff, schedule):
        raw = await self.http.get(f'https://api.massive.com/v2/aggs/ticker/{quote(security["ticker"], safe="")}'
                                  f'/range/1/day/{(cutoff - timedelta(days=365)).date()}/{cutoff.date()}',
                                  {'adjusted': 'true', 'sort': 'asc', 'limit': 500})
        rows = validate_aggregates(raw, security['ticker'])
        completed = {day: closed for day, _, closed in schedule
                     if closed <= cutoff - timedelta(minutes=15)}
        by_day = {}
        for row in rows:
            try:
                if not all(finite_number(row.get(key)) for key in ('o', 'h', 'l', 'c', 'v', 't')):
                    continue
                day = datetime.fromtimestamp(row['t'] / 1000, UTC).astimezone(ET).date().isoformat()
                if (day not in completed or row['v'] < 0 or not
                        0 < row['l'] <= min(row['o'], row['c']) <= max(row['o'], row['c']) <= row['h']):
                    continue
                bar = dict(time=day, open=row['o'], high=row['h'], low=row['l'], close=row['c'], volume=row['v'])
                if day in by_day and by_day[day] != bar:
                    raise ResearchError('CONFLICTING_BARS', '日线数据存在冲突。')
                by_day[day] = bar
            except (OverflowError, OSError, TypeError, ValueError):
                continue
        bars = [by_day[day] for day in sorted(by_day)[-120:]]
        data = {'bars': bars, 'adjustment': 'split_adjusted', 'currency': 'USD', 'ticker': security['ticker']}
        return result('ok' if bars else 'missing', 'Massive', data, reason=None if bars else 'NO_BARS',
                      as_of=completed[bars[-1]['time']] if bars else None)

    async def fetch_news(self, security, cutoff):
        raw = await self.http.get('https://api.massive.com/v2/reference/news',
                                 {'ticker': security['ticker'], 'published_utc.gte': (cutoff - timedelta(days=7)).isoformat(),
                                  'published_utc.lte': cutoff.isoformat(), 'sort': 'published_utc', 'order': 'desc', 'limit': 10})
        data = []
        for item in raw.get('results', []):
            try:
                url = safe_url(item.get('article_url'))
                published = utc(item['published_utc'])
                tickers = item.get('tickers', [])
                if (not url or not cutoff - timedelta(days=7) <= published <= cutoff
                        or security['ticker'] not in tickers or not isinstance(item.get('title'), str)):
                    continue
                identity = 'news_' + str(item['id'])
                if not re.fullmatch(r'[A-Za-z0-9_.:-]+', identity):
                    continue
                data.append({'id': identity, 'title': item['title'][:300],
                             'description': (item.get('description') or '')[:1200],
                             'publisher': item.get('publisher', {}).get('name', ''),
                             'published_at': published.isoformat(), 'url': url, 'related_tickers': tickers})
            except (KeyError, TypeError, ValueError):
                continue
        unique, seen_ids, seen_urls = [], set(), set()
        for item in sorted(data, key=lambda n: (n['published_at'], n['id']), reverse=True):
            if item['id'] in seen_ids or item['url'] in seen_urls:
                continue
            unique.append(item); seen_ids.add(item['id']); seen_urls.add(item['url'])
        return result('ok', 'Massive', unique[:10], as_of=cutoff, reason=None if unique else 'NO_NEWS')
