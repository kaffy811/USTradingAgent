"""Fixed provider calls. No model-controlled URLs or provider routing platform."""
import asyncio
import hashlib
import json
import math
import random
import re
import time
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from urllib.parse import quote, urlsplit
from zoneinfo import ZoneInfo
import httpx
from app.core.config import settings
from app.us_research.contracts import ResearchError, ToolResult

UTC=timezone.utc
ET=ZoneInfo('America/New_York')
_UPPER=str.maketrans('abcdefghijklmnopqrstuvwxyz','ABCDEFGHIJKLMNOPQRSTUVWXYZ')
TICKER=re.compile(r'^[A-Z]{1,5}(?:[.-][A-Z]{1,2})?$')
TAGS={
    'revenue':['RevenueFromContractWithCustomerExcludingAssessedTax','Revenues','SalesRevenueNet'],
    'net_income':['NetIncomeLoss'], 'cash':['CashAndCashEquivalentsAtCarryingValue'],
    'liabilities':['Liabilities'], 'operating_cash_flow':['NetCashProvidedByUsedInOperatingActivities'],
}

def normalize_ticker(value):
    ticker=value.strip().translate(_UPPER) if isinstance(value,str) else ''
    if not ticker: raise ResearchError('TICKER_REQUIRED','请输入美股代码，例如 AAPL 或 NVDA。',422,False)
    if ticker.isdigit() or re.search(r'\.(HK|SS|SZ|L|TO)$',ticker):
        raise ResearchError('UNSUPPORTED_MARKET','首版仅支持美国交易所挂牌股票，请输入美股代码。',422,False)
    if len(ticker)>8 or not TICKER.fullmatch(ticker):
        raise ResearchError('INVALID_TICKER_FORMAT','代码格式不正确。请输入 AAPL、NVDA 或 BRK.B 这类代码。',422,False)
    return ticker

def safe_url(value):
    if not isinstance(value,str): return None
    p=urlsplit(value)
    return value if p.scheme in {'http','https'} and p.hostname and not p.username and not p.password else None

def finite_number(value):
    return isinstance(value,(int,float)) and not isinstance(value,bool) and math.isfinite(value)

def result(status, provider, data=None, reason=None, as_of=None, url=None):
    return ToolResult(status=status,provider=provider,data=data,reason_code=reason,as_of=as_of,
                      fetched_at=datetime.now(UTC),source_url=safe_url(url))

def evidence_hash(data):
    # Transport fetch times do not change the public evidence identity.
    def clean(x):
        if isinstance(x,dict): return {k:clean(v) for k,v in sorted(x.items()) if k!='fetched_at'}
        if isinstance(x,list): return [clean(v) for v in x]
        return x
    return hashlib.sha256(json.dumps(clean(data),sort_keys=True,default=str,separators=(',',':')).encode()).hexdigest()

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

    async def get(self,url,params=None,sec=False):
        for attempt in range(2):
            remaining=self.deadline-time.monotonic()
            if self.attempts>=12 or remaining<=0: raise ResearchError('UPSTREAM_BUDGET_EXHAUSTED','数据获取预算已用尽。')
            if sec:
                if self.sec_limiter is None: raise ResearchError('SEC_LIMITER_UNAVAILABLE','财报限速服务暂不可用。')
                await self.sec_limiter()
            elif self.provider_limiter:
                await self.provider_limiter()
            if self.charge: await self.charge()  # fenced durable counter; includes retries
            self.attempts+=1
            headers={'User-Agent':settings.sec_user_agent} if sec else {'Authorization':f'Bearer {settings.massive_api_key}'}
            try:
                async with asyncio.timeout(min(8,remaining)):
                    response=await self.client.get(url,params=params,headers=headers)
                if response.status_code in (401,403): raise ResearchError('PROVIDER_PERMISSION','数据接口权限暂不可用。',503,False)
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

def sessions(now):
    # Exchange calendar owns DST, holidays and early closes; never weekday guesses.
    try:
        import exchange_calendars as xcals
        cal=xcals.get_calendar('XNYS')
        frame=cal.schedule.loc[(now-timedelta(days=400)).date().isoformat():now.date().isoformat()]
        return [(str(i.date()),r['open'].to_pydatetime().astimezone(UTC),r['close'].to_pydatetime().astimezone(UTC)) for i,r in frame.iterrows()]
    except (ImportError,KeyError,ValueError) as exc:
        raise ResearchError('CALENDAR_UNAVAILABLE','交易日历暂不可用。') from exc

def select_quote(rows, now, schedule):
    cutoff=now-timedelta(seconds=900)
    eligible=[s for s in schedule if s[1]+timedelta(minutes=1)<=cutoff]
    if not eligible: return None
    date,opened,closed=eligible[-1]
    choices=[]
    for row in rows:
        start=datetime.fromtimestamp(row['t']/1000,UTC); end=start+timedelta(minutes=1)
        if opened<=start and end<=min(closed,cutoff) and finite_number(row.get('c')) and row['c']>0:
            choices.append((end,row['c']))
    if not choices: return None
    end,price=max(choices)
    current=next((s for s in schedule if s[1]<=now<s[2]),None)
    if current and now>=current[1]+timedelta(minutes=16) and (now-end).total_seconds()>1500: return None
    if not current and end<closed-timedelta(minutes=25): return None
    return {'price':price,'currency':'USD','as_of':end.isoformat(),'delay_seconds':900,
            'price_type':'minute_close','source_id':'quote','session':date,
            'session_label':'正常交易时段延迟数据' if current and current[0]==date else '上一交易时段数据'}

def parse_filings(raw, cutoff):
    recent=raw.get('filings',{}).get('recent',{}); out=[]
    for i,form in enumerate(recent.get('form',[])):
        if form not in {'10-K','10-Q','10-K/A','10-Q/A','8-K','8-K/A'}: continue
        try:
            # When acceptance time is absent, wait until filing day's end: conservative.
            accepted=(recent.get('acceptanceDateTime') or [None]*len(recent['form']))[i]
            filed=datetime.fromisoformat(accepted.replace('Z','+00:00')) if accepted else datetime.fromisoformat(recent['filingDate'][i]).replace(tzinfo=UTC)+timedelta(days=1)
            if filed.tzinfo is None: filed=filed.replace(tzinfo=UTC)
            accession=recent['accessionNumber'][i]; document=recent['primaryDocument'][i]
            if filed>cutoff or not re.fullmatch(r'\d{10}-\d{2}-\d{6}',accession): continue
            if not re.fullmatch(r'[A-Za-z0-9_.-]+',document): continue
            out.append({'form':form,'accession':accession,'filed_at':filed.isoformat(),
                        'report_date':recent['reportDate'][i],'primary_document':document})
        except (KeyError,IndexError,TypeError,ValueError): continue
    return out

def parse_facts(raw, filings, cik, cutoff):
    documents={x['accession']:x for x in filings if x['form']!='8-K' and not x['form'].startswith('8-K')}
    gaap=raw.get('facts',{}).get('us-gaap',{}); metrics=[]; sources={}
    for metric_id,tags in TAGS.items():
        candidates=[]
        for tag in tags:
            for fact in gaap.get(tag,{}).get('units',{}).get('USD',[]):
                doc=documents.get(fact.get('accn'))
                if not doc or fact.get('form') not in {'10-K','10-Q','10-K/A','10-Q/A'}: continue
                try:
                    end=datetime.fromisoformat(fact['end']).replace(tzinfo=UTC)
                    if end>cutoff or not finite_number(fact.get('val')): continue
                    start=fact.get('start')
                    if metric_id not in {'cash','liabilities'} and not start: continue
                    if metric_id in {'cash','liabilities'} and start: continue
                    days=(end.date()-datetime.fromisoformat(start).date()).days if start else 0
                    basis='instant' if not start else 'Q' if days<=100 else 'FY' if 330<=days<=380 else 'YTD'
                    source_id='sec_'+fact['accn']
                    metric={'metric_id':metric_id,'value':fact['val'],'unit':'USD',
                            'period':{'start':start,'end':fact['end'],'basis':basis},
                            'as_of':doc['filed_at'],'status':'ok','source_id':source_id,'tag':tag}
                    candidates.append(metric)
                    sources[source_id]={'id':source_id,'provider':'SEC','as_of':doc['filed_at'],
                        'url':f'https://www.sec.gov/Archives/edgar/data/{int(cik)}/{fact["accn"].replace("-","")}/{doc["primary_document"]}'}
                except (ValueError,TypeError,KeyError): continue
        if candidates:
            metrics.append(max(candidates,key=lambda m:(m['period']['end'],m['as_of'],m['period']['basis']=='Q')))
        else:
            metrics.append({'metric_id':metric_id,'value':None,'unit':'USD','period':None,'as_of':None,'status':'missing','source_id':None})
    used={m['source_id'] for m in metrics if m['source_id']}
    return {'metrics':metrics,'sources':[sources[x] for x in sorted(used)]}

def compute_metrics(metrics, quote_data, bars):
    values={m['metric_id']:m for m in metrics}
    revenue,profit=values.get('revenue'),values.get('net_income')
    derived=[]
    if revenue and profit and revenue['value'] not in (None,0) and profit['value'] is not None and revenue['period']==profit['period'] and revenue['unit']==profit['unit']:
        derived.append({'metric_id':'profit_margin','value':profit['value']/revenue['value'],
            'unit':'ratio','period':revenue['period'],'as_of':max(revenue['as_of'],profit['as_of']),
            'status':'ok','source_id':revenue['source_id'],'evidence_ids':list({revenue['source_id'],profit['source_id']})})
    if quote_data and bars:
        previous=[b for b in bars if b['time']<quote_data['session']]
        if previous and previous[-1]['close']>0:
            derived.append({'metric_id':'price_change','value':quote_data['price']/previous[-1]['close']-1,
                'unit':'ratio','period':{'start':previous[-1]['time'],'end':quote_data['session'],'basis':'session'},
                'as_of':quote_data['as_of'],'status':'ok','source_id':'quote','evidence_ids':['quote','bars']})
    return metrics+derived

class LiveTools:
    def __init__(self, http, cache, calendar=sessions):
        from app.us_research.cache import massive_limit
        self.http=http; self.cache=cache; self.calendar=calendar
        self.http.provider_limiter=massive_limit

    async def resolve_security(self,ticker):
        if not settings.research_data_license_confirmed or not settings.massive_api_key:
            raise ResearchError('DATA_ACCESS_NOT_CONFIGURED','真实数据接入尚未配置。',503,False)
        cached=await self.cache.get(f'identity:{ticker}')
        if cached:
            if cached.get('_not_found'):raise ResearchError('TICKER_NOT_FOUND','未找到该股票代码，请检查拼写后重试。',404,False)
            return cached
        try:
            raw=await self.http.get('https://api.massive.com/v3/reference/tickers',{'ticker':ticker,'market':'stocks','active':'true','limit':10})
            matches=[x for x in raw.get('results',[]) if x.get('ticker')==ticker]
            if not matches:
                inactive=await self.http.get('https://api.massive.com/v3/reference/tickers',{'ticker':ticker,'market':'stocks','active':'false','limit':10})
                if inactive.get('results'): raise ResearchError('UNSUPPORTED_SECURITY','该证券暂不支持分析。首版仅支持活跃挂牌普通股。',422,False)
                await self.cache.set(f'identity:{ticker}',{'_not_found':True},300)
                raise ResearchError('TICKER_NOT_FOUND','未找到该股票代码，请检查拼写后重试。',404,False)
            s=matches[0]
            if not isinstance(s.get('currency_name'),str) or not s['currency_name']:
                raise ResearchError('IDENTITY_UNAVAILABLE','股票代码校验服务暂时不可用，请稍后重试。')
            if s.get('locale')!='us' or not s.get('active') or s.get('type') not in {'CS','ADRC'} or s.get('primary_exchange') not in {'XNYS','XNAS','XASE','ARCX','BATS','IEXG'}:
                raise ResearchError('UNSUPPORTED_SECURITY','该证券暂不支持分析。首版仅支持活跃挂牌普通股。',422,False)
            data={'ticker':s['ticker'],'name':s['name'],'exchange':s['primary_exchange'],'security_type':s['type'],
                  'cik':str(s['cik']).zfill(10) if s.get('cik') else None,'aliases':[],'active':True,'currency':s['currency_name'].upper()}
            await self.cache.set(f'identity:{ticker}',data,86400)
            return data
        except ResearchError as exc:
            if exc.code in {'TICKER_NOT_FOUND','UNSUPPORTED_SECURITY','DATA_ACCESS_NOT_CONFIGURED'}: raise
            raise ResearchError('IDENTITY_UNAVAILABLE','股票代码校验服务暂时不可用，请稍后重试。') from None

    async def fetch(self,security,now):
        ticker=security['ticker']; sid=str(security['id']); cik=security.get('cik')
        schedule=self.calendar(now)
        bucket=int(now.timestamp())//900
        async def cached(key,ttl,fn,provider):
            hit=await self.cache.get(key)
            if hit: return ToolResult.model_validate(hit)
            try:
                value=await fn()
            except ResearchError as exc:
                return result('failed',provider,reason=exc.code)
            if value.status in {'ok','missing'}: await self.cache.set(key,value.model_dump(mode='json'),ttl)
            return value
        async def price():
            eligible=[s for s in schedule if s[1]<=now-timedelta(minutes=16)]
            if not eligible: return result('missing','Massive',reason='NO_QUOTE')
            day=eligible[-1][0]
            raw=await self.http.get(f'https://api.massive.com/v2/aggs/ticker/{quote(ticker,safe="")}/range/1/minute/{day}/{day}',{'adjusted':'true','sort':'desc','limit':50000})
            data=select_quote(raw.get('results',[]),now,schedule)
            if data:data['currency']=security['currency']
            return result('ok','Massive',data,as_of=datetime.fromisoformat(data['as_of'])) if data else result('missing','Massive',reason='NO_VALID_QUOTE')
        async def bars():
            raw=await self.http.get(f'https://api.massive.com/v2/aggs/ticker/{quote(ticker,safe="")}/range/1/day/{(now-timedelta(days=365)).date()}/{now.date()}',{'adjusted':'true','sort':'asc','limit':500})
            completed={d for d,o,c in schedule if c<=now}
            data=[]
            for b in raw.get('results',[]):
                day=datetime.fromtimestamp(b['t']/1000,UTC).astimezone(ET).date().isoformat()
                if day in completed and all(finite_number(b.get(k)) for k in ['o','h','l','c','v']) and 0<b['l']<=min(b['o'],b['c'])<=max(b['o'],b['c'])<=b['h'] and b['v']>=0:
                    data.append(dict(time=day,open=b['o'],high=b['h'],low=b['l'],close=b['c'],volume=b['v']))
            return result('ok' if data else 'missing','Massive',data[-120:],reason=None if data else 'NO_BARS',as_of=now)
        async def financials():
            if not cik: return result('missing','SEC',reason='NO_CIK')
            if not settings.sec_user_agent or '@' not in settings.sec_user_agent: return result('failed','SEC',reason='SEC_USER_AGENT_REQUIRED')
            filings_hit=await self.cache.get(f'filings:v1:{cik}')
            filings_raw=filings_hit if filings_hit else await self.http.get(f'https://data.sec.gov/submissions/CIK{cik}.json',sec=True)
            if not filings_hit: await self.cache.set(f'filings:v1:{cik}',filings_raw,900)
            filings=parse_filings(filings_raw,now)
            revision=evidence_hash(filings)
            facts=await self.cache.get(f'facts:v1:{cik}:{revision}')
            if facts is None:
                facts=await self.http.get(f'https://data.sec.gov/api/xbrl/companyfacts/CIK{cik}.json',sec=True)
                await self.cache.set(f'facts:v1:{cik}:{revision}',facts,86400)
            data=parse_facts(facts,filings,cik,now)
            ok=any(m['value'] is not None for m in data['metrics'])
            data['filings']=filings
            return result('ok' if ok else 'missing','SEC',data,reason=None if ok else 'UNSUPPORTED_OR_MISSING_FACTS',as_of=now)
        async def news():
            raw=await self.http.get('https://api.massive.com/v2/reference/news',{'ticker':ticker,'published_utc.gte':(now-timedelta(days=7)).isoformat(),'published_utc.lte':now.isoformat(),'sort':'published_utc','order':'desc','limit':10})
            data=[]; seen=set()
            for n in raw.get('results',[]):
                url=safe_url(n.get('article_url'))
                if not url or url in seen: continue
                published=datetime.fromisoformat(n['published_utc'].replace('Z','+00:00'))
                if not now-timedelta(days=7)<=published<=now: continue
                seen.add(url)
                data.append({'id':'news_'+str(n['id']),'title':n['title'][:300], 'description':n.get('description','')[:1200],
                             'publisher':n.get('publisher',{}).get('name',''),'published_at':published.isoformat(),'url':url})
            return result('ok','Massive',data,as_of=now,reason=None if data else 'NO_NEWS')
        cutoff_minute=int((now-timedelta(minutes=15)).timestamp())//60
        last_session=next((d for d,o,c in reversed(schedule) if c<=now),'none')
        jobs={
            'quote':cached(f'quote:v1:{sid}:{cutoff_minute}',300,price,'Massive'),
            'bars':cached(f'bars:v1:{sid}:{last_session}:split',3600,bars,'Massive'),
            'fundamentals':financials(),
            'news':cached(f'news:v1:{sid}:{bucket}',900,news,'Massive'),
        }
        async def guarded(name,job):
            try: return await job
            except ResearchError as exc: return result('failed','SEC' if name=='fundamentals' else 'Massive',reason=exc.code)
            except (KeyError,ValueError,TypeError): return result('failed','SEC' if name=='fundamentals' else 'Massive',reason='PROVIDER_INVALID_RESPONSE')
        return dict(zip(jobs,await asyncio.gather(*(guarded(k,v) for k,v in jobs.items()))))
