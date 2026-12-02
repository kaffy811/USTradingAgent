"""Fixed provider calls. No model-controlled URLs or provider routing platform."""
import asyncio
import hashlib
import json
import random
import re
import time
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
import httpx
from urllib.parse import urlsplit
from app.core.config import settings
from app.us_research.contracts import ResearchError, ToolResult
from app.us_research.adapters.common import result, safe_url, finite_number, evidence_hash
from app.us_research.adapters.calendar import sessions, select_quote
from app.us_research.adapters.massive import MassiveAdapter
from app.us_research.adapters.alpaca import AlpacaAdapter, ASSETS
from app.us_research.adapters.sec import SECAdapter, parse_facts, parse_filings, validate_user_agent
from app.us_research.metrics import compute_metrics
from app.us_research.sec_tags import TAGS
from app.us_research.context_builder import collect_modules,evidence_signature

UTC=timezone.utc
_UPPER=str.maketrans('abcdefghijklmnopqrstuvwxyz','ABCDEFGHIJKLMNOPQRSTUVWXYZ')
TICKER=re.compile(r'^[A-Z]{1,5}(?:[.-][A-Z]{1,2})?$')

def normalize_ticker(value):
    ticker=value.strip().translate(_UPPER) if isinstance(value,str) else ''
    if not ticker: raise ResearchError('TICKER_REQUIRED','请输入美股代码，例如 AAPL 或 NVDA。',422,False)
    if ticker.isdigit() or re.search(r'\.(HK|SS|SZ|L|TO)$',ticker):
        raise ResearchError('UNSUPPORTED_MARKET','首版仅支持美国交易所挂牌股票，请输入美股代码。',422,False)
    if len(ticker)>8 or not TICKER.fullmatch(ticker):
        raise ResearchError('INVALID_TICKER_FORMAT','代码格式不正确。请输入 AAPL、NVDA 或 BRK.B 这类代码。',422,False)
    return ticker

def retry_delay(response):
    value=response.headers.get('Retry-After','1')
    try: return max(0,float(value))
    except ValueError:
        try: return max(0,(parsedate_to_datetime(value)-datetime.now(UTC)).total_seconds())
        except (TypeError,ValueError): return 1

class HttpBudget:
    def __init__(self, client, deadline=None, sec_limiter=None, charge=None):
        self.client=client; self.deadline=deadline or time.monotonic()+25
        self.attempts=0; self.sec_limiter=sec_limiter; self.charge=charge;self.provider_limiter=None

    async def get(self,url,params=None,sec=False,*,provider_limiter=None):
        for attempt in range(2):
            remaining=self.deadline-time.monotonic()
            if self.attempts>=12 or remaining<=0: raise ResearchError('UPSTREAM_BUDGET_EXHAUSTED','数据获取预算已用尽。')
            if sec:
                validate_user_agent(settings.sec_user_agent)
                if self.sec_limiter is None: raise ResearchError('SEC_LIMITER_UNAVAILABLE','财报限速服务暂不可用。')
            if self.charge: await self.charge()  # fenced durable counter; includes retries
            remaining=self.deadline-time.monotonic()
            if remaining<=0: raise ResearchError('UPSTREAM_BUDGET_EXHAUSTED','数据获取预算已用尽。')
            self.attempts+=1
            # Rate admission follows durable charging so SQL waits cannot bunch requests.
            limiter=self.sec_limiter if sec else provider_limiter or self.provider_limiter
            if limiter:
                try:
                    async with asyncio.timeout(remaining):await limiter()
                except TimeoutError:
                    raise ResearchError('UPSTREAM_BUDGET_EXHAUSTED','数据获取预算已用尽。') from None
            remaining=self.deadline-time.monotonic()
            if remaining<=0: raise ResearchError('UPSTREAM_BUDGET_EXHAUSTED','数据获取预算已用尽。')
            if sec:
                headers={'User-Agent':settings.sec_user_agent}
            elif urlsplit(url).hostname in {'data.alpaca.markets','paper-api.alpaca.markets'}:
                headers={'APCA-API-KEY-ID':settings.alpaca_api_key,'APCA-API-SECRET-KEY':settings.alpaca_api_secret}
            else:
                headers={'Authorization':f'Bearer {settings.massive_api_key}'}
            try:
                async with asyncio.timeout(min(8,remaining)):
                    response=await self.client.get(url,params=params,headers=headers)
                if response.status_code in (401,403): raise ResearchError('PROVIDER_PERMISSION','数据接口权限暂不可用。',503,False)
                if response.status_code==404 and url.startswith(ASSETS):
                    raise ResearchError('PROVIDER_NOT_FOUND','未找到该股票代码。',404,False)
                transient=response.status_code==429 or response.status_code>=500
                if not transient:
                    response.raise_for_status()
                    return response.json()
                delay=retry_delay(response) if response.status_code==429 else 1+random.random()/4
                code='PROVIDER_RATE_LIMITED' if response.status_code==429 else 'PROVIDER_UNAVAILABLE'
            except (httpx.TransportError,TimeoutError):
                code='PROVIDER_TIMEOUT'; delay=1+random.random()/4
            except (ValueError,httpx.HTTPStatusError):
                raise ResearchError('PROVIDER_INVALID_RESPONSE','数据接口返回异常。') from None
            if attempt or time.monotonic()+delay>=self.deadline: raise ResearchError(code,'数据源暂不可用。')
            await asyncio.sleep(delay)

class LiveTools:
    """Compatibility facade; adapters retain internal metadata in tool snapshots."""
    def __init__(self, http, cache, calendar=sessions, *, module_timeout=8, fetch_timeout=25):
        from app.us_research.cache import massive_limit, alpaca_limit
        self.http, self.cache, self.calendar = http, cache, calendar
        self.provider = settings.market_data_provider
        self.label = 'Alpaca' if self.provider == 'alpaca' else 'Massive'
        self.http.provider_limiter = alpaca_limit if self.provider == 'alpaca' else massive_limit
        self.massive = MassiveAdapter(http, cache)
        self.market = AlpacaAdapter(http, cache) if self.provider == 'alpaca' else self.massive
        self.sec = SECAdapter(http, cache)
        self.module_timeout,self.fetch_timeout=module_timeout,fetch_timeout
        self.probe_failures={}

    async def resolve_security(self, ticker):
        return await self.market.resolve_security(ticker)

    def cache_key(self, kind, sid, bucket):
        # Preserve the established Massive namespace; Alpaca never reads it.
        prefix = kind+':v2:' if self.provider == 'massive' else kind+':v3:alpaca:'
        return f'{prefix}{sid}:{bucket}'

    async def fetch(self, security, now):
        schedule = self.calendar(now)
        sid = str(security['id'])
        # Versioned keys prevent old unverified adapter payloads from bypassing checks.
        minute = int((now-timedelta(minutes=15)).timestamp())//60
        completed = next((d for d,o,c in reversed(schedule) if c<=now-timedelta(minutes=15)), 'none')
        async def cached(key, ttl, fetch, refresh=False):
            hit = None if refresh else await self.cache.get(key)
            if hit:
                return ToolResult.model_validate(hit)
            value = await fetch()
            if value.status in {'ok', 'missing'}:
                await self.cache.set(key, value.model_dump(mode='json'), ttl)
            return value
        jobs = {
            'quote': lambda:cached(self.cache_key('quote',sid,minute), 300,
                            lambda: self.market.fetch_price(security, now, schedule)),
            'bars': lambda:cached(self.cache_key('bars',sid,completed)+':split', 3600,
                           lambda: self.market.fetch_bars(security, now, schedule)),
            'fundamentals': lambda:self.sec.fetch_financials(security, now,force_refresh='fundamentals' in self.probe_failures),
            'news': lambda:cached(self.cache_key('news',sid,int((now-timedelta(minutes=15) if self.provider=='alpaca' else now).timestamp())//900), 900,
                           lambda: self.market.fetch_news(security, now),refresh='news' in self.probe_failures),
        }
        modules=await collect_modules(jobs,module_timeout=self.module_timeout,
            total_timeout=min(self.fetch_timeout,max(0,self.http.deadline-time.monotonic())),market_provider=self.label)
        # A takeover can read a later snapshot from the same news cache bucket.
        news=modules['news']
        if news.status=='ok':
            from app.us_research.adapters.common import utc
            upper=now-timedelta(minutes=15) if self.provider=='alpaca' else now
            news.data=[item for item in (news.data or [])
                       if upper-timedelta(days=7)<=utc(item['published_at'])<=upper
                       and (self.provider!='alpaca' or utc(item.get('updated_at',item['published_at']))<=upper)]
            news.as_of=upper
            news.reason_code=None if news.data else 'NO_NEWS'
        return modules

    async def refresh_evidence(self,security,now):
        """Fresh lightweight index/news checks before reuse, never a cached 'no change'."""
        async def filings():
            cik=security.get('cik')
            if not cik:return result('ok','SEC',[],reason='NO_CIK',as_of=now)
            validate_user_agent(settings.sec_user_agent)
            if not re.fullmatch(r'[0-9]{10}',cik):raise ValueError('Invalid CIK')
            raw=await self.http.get(f'https://data.sec.gov/submissions/CIK{cik}.json',sec=True)
            if not isinstance(raw.get('filings',{}).get('recent',{}).get('form'),list):
                raise ValueError('Invalid submissions index')
            if raw.get('cik') is not None and str(raw['cik']).zfill(10)!=cik:raise ValueError('SEC issuer mismatch')
            data=parse_filings(raw,now)
            await self.cache.set(f'filings:v1:{cik}',raw,900)
            return result('ok','SEC',data,as_of=now)
        async def news():
            value=await self.market.fetch_news(security,now)
            if value.status=='ok':
                upper=now-timedelta(minutes=15) if self.provider=='alpaca' else now
                await self.cache.set(self.cache_key('news',security['id'],int(upper.timestamp())//900),value.model_dump(mode='json'),900)
            return value
        checked=await collect_modules({'fundamentals':filings,'news':news},module_timeout=self.module_timeout,
                                      total_timeout=max(0,self.http.deadline-time.monotonic()),market_provider=self.label)
        failures={k:v.reason_code for k,v in checked.items() if v.status!='ok'}
        self.probe_failures=failures
        signature=evidence_signature(checked['fundamentals'].data or [],checked['news'].data or []) if not failures else None
        return {'complete':not failures,'signature':signature,'failures':failures,'mode':'live',
                'security_id':security['id'],'checked_at':datetime.now(UTC).isoformat(),'market_data_provider':self.provider}
