"""Deterministic data admission, bounded fetches and model context. No LLM I/O."""
import asyncio
import copy
import json
import re
from datetime import datetime, timedelta

from app.us_research.adapters.calendar import sessions, select_quote
from app.us_research.adapters.common import UTC, evidence_hash, finite_number, result, safe_url, utc
from app.us_research.contracts import ResearchError, ToolResult
from app.us_research.metrics import compute_metrics, compute_trend, missing_metric
from app.us_research.sec_tags import RAW_METRICS
from app.us_research.report_validation import check_strings
from app.us_research.prompts import BARS_MISSING,FUNDAMENTALS_MISSING,NEWS_MISSING,NEWS_EMPTY

MODULES = ('quote', 'bars', 'fundamentals', 'news')
TTLS = {'quote': 300, 'bars': 3600, 'fundamentals': 900, 'news': 900}
PLACEHOLDERS = {
    'price_context': BARS_MISSING,
    'fundamentals': FUNDAMENTALS_MISSING,
    'catalysts': NEWS_MISSING,
}
EMPTY_NEWS = NEWS_EMPTY


async def collect_modules(jobs, *, module_timeout=8, total_timeout=25, market_provider='Massive'):
    """Factories return independent ToolResults; timeout never erases completed work."""
    if total_timeout<=0:
        return {name:result('failed','SEC' if name=='fundamentals' else market_provider,reason='FETCH_BUDGET_EXHAUSTED') for name in jobs}
    async def run(name, factory):
        provider = 'SEC' if name == 'fundamentals' else market_provider
        try:
            async with asyncio.timeout(module_timeout):
                value = await factory()
                return ToolResult.model_validate(value)
        except TimeoutError:
            return result('failed', provider, reason='PROVIDER_TIMEOUT')
        except ResearchError as exc:
            return result('failed', provider, reason=exc.code)
        except (KeyError, ValueError, TypeError, IndexError):
            return result('failed', provider, reason='PROVIDER_INVALID_RESPONSE')
        except Exception:
            return result('failed',provider,reason='PROVIDER_UNAVAILABLE')
    tasks = {name: asyncio.create_task(run(name, factory)) for name, factory in jobs.items()}
    try:
        done, pending = await asyncio.wait(tasks.values(), timeout=max(0, total_timeout))
        output = {name: task.result() for name, task in tasks.items() if task in done}
        for task in pending:
            task.cancel()
        await asyncio.gather(*pending, return_exceptions=True)
        for name, task in tasks.items():
            if task in pending:
                output[name] = result('failed', 'SEC' if name == 'fundamentals' else market_provider,
                                      reason='FETCH_BUDGET_EXHAUSTED')
        return output
    finally:
        for task in tasks.values():
            if not task.done():
                task.cancel()
        await asyncio.gather(*tasks.values(), return_exceptions=True)


def valid_identity(security):
    try:check_strings(security)
    except ValueError:return False
    return (security.get('active') is True and security.get('security_type') == 'CS'
            and (security.get('market_data_provider') != 'alpaca' or security.get('security_type_source') == 'massive')
            and security.get('currency') == 'USD'
            and all(isinstance(security.get(k), str) and security[k].strip()
                    for k in ('id', 'ticker', 'name', 'exchange'))
            and bool(re.fullmatch(r'[A-Z]{1,5}(?:[.-][A-Z]{1,2})?', security['ticker'])))


def quote_usable(quote, cutoff, schedule=None):
    try:
        if (not isinstance(quote, dict) or not finite_number(quote.get('price')) or quote['price'] <= 0
                or quote.get('currency') != 'USD' or quote.get('adjustment') != 'split_adjusted'
                or quote.get('price_type') != 'minute_close' or quote.get('source_id') != 'quote'
                or type(quote.get('delay_seconds')) is not int or quote['delay_seconds'] < 900):
            return False
        stamp = utc(quote['as_of'])
        selected = select_quote([{'t': (stamp-timedelta(minutes=1)).timestamp()*1000, 'c': quote['price']}],
                                utc(cutoff), sessions(utc(cutoff)) if schedule is None else schedule,
                                quote['delay_seconds'])
        return selected is not None and selected['session'] == quote['session']
    except (KeyError, ValueError, TypeError, OverflowError):
        return False


def _bars(data, security, cutoff, schedule, is_demo):
    if isinstance(data, dict):
        if (data.get('adjustment') != 'split_adjusted' or data.get('currency') != 'USD'
                or data.get('ticker') != security['ticker']):
            raise ValueError('Invalid bar basis')
        bars = data['bars']
    elif is_demo:  # Read compatibility for existing fixed test/demo snapshots.
        bars = data
    else:
        raise ValueError('Missing bar basis')
    if not isinstance(bars, list) or not bars or len(bars) > 120:
        raise ValueError('No bars')
    completed = {day for day, _, close in schedule if close <= cutoff-timedelta(minutes=15)}
    dates = []
    for bar in bars:
        dates.append(bar['time'])
        if (bar['time'] not in completed or not all(finite_number(bar.get(k)) for k in ('open','high','low','close','volume'))
                or not 0 < bar['low'] <= min(bar['open'],bar['close']) <= max(bar['open'],bar['close']) <= bar['high']
                or bar['volume'] < 0):
            raise ValueError('Invalid bar')
    if dates != sorted(set(dates)):
        raise ValueError('Unordered bars')
    return bars


def normalize_modules(security, modules, cutoff, *, is_demo=False):
    cutoff = utc(cutoff)
    schedule = sessions(cutoff)
    clean = {}
    for name in MODULES:
        provider = 'Demo' if is_demo else 'SEC' if name == 'fundamentals' else ('Alpaca' if security.get('market_data_provider')=='alpaca' else 'Massive')
        try:
            item = ToolResult.model_validate(modules[name]).model_copy(deep=True)
            if item.provider != provider:
                raise ValueError('Mixed execution modes')
            utc(item.fetched_at)
            if item.as_of is not None:
                utc(item.as_of)
        except (KeyError, ValueError, TypeError):
            item = result('failed', provider, reason='PROVIDER_INVALID_RESPONSE')
        if item.status != 'ok':
            # Keep disclosure indexes/limitations for diagnostics, not stale facts.
            if name == 'fundamentals' and isinstance(item.data, dict):
                item.data = {k: item.data[k] for k in ('filings','disclosures','limitations','unsupported_forms')
                             if isinstance(item.data.get(k),list)}
            else:
                item.data = None
            item.reason_code = item.reason_code or ('STALE_DATA' if item.status == 'stale' else 'NO_DATA')
        clean[name] = item
    quote = clean['quote']
    if quote.status == 'ok':
        if not quote_usable(quote.data, cutoff, schedule):
            clean['quote'] = result('failed', quote.provider, reason='QUOTE_INVALID_OR_STALE')
        else:
            quote.as_of = utc(quote.data['as_of'])
    bars = clean['bars']
    if bars.status == 'ok':
        try:
            valid_bars=_bars(bars.data, security, cutoff, schedule, is_demo)
            bars.as_of=next(close for day,_,close in schedule if day==valid_bars[-1]['time'])
        except (KeyError, ValueError, TypeError):
            clean['bars'] = result('missing' if not bars.data else 'failed', bars.provider,
                                   reason='NO_BARS' if not bars.data else 'INVALID_BARS')
    news = clean['news']
    if news.status == 'ok':
        try:
            news_cutoff = cutoff-timedelta(minutes=15) if not is_demo and security.get('market_data_provider')=='alpaca' else cutoff
            if not isinstance(news.data, list):
                raise ValueError('Invalid news container')
            check_strings(news.data)
            ids, urls, articles = set(), set(), []
            for article in news.data:
                if (not safe_url(article.get('url')) or not news_cutoff-timedelta(days=7) <= utc(article['published_at']) <= news_cutoff
                        or not isinstance(article.get('title'),str) or not article['title'].strip()
                        or not isinstance(article.get('description',''),str) or not isinstance(article.get('publisher',''),str)
                        or not re.fullmatch(r'[A-Za-z0-9_.:-]+',article['id'])
                        or article['id'] in {'quote','bars'}):
                    raise ValueError('Invalid news evidence')
                if security.get('market_data_provider')=='alpaca' and utc(article.get('updated_at',article['published_at']))>news_cutoff:
                    raise ValueError('News update is after cutoff')
                if article['id'] not in ids and article['url'] not in urls:
                    ids.add(article['id']); urls.add(article['url'])
                    articles.append({key:value for key,value in article.items() if key!='updated_at'})
            news.data = sorted(articles,key=lambda n:(n['published_at'],n['id']),reverse=True)[:10]
            news.reason_code = None if news.data else 'NO_NEWS'
            news.as_of = news_cutoff
        except (KeyError, ValueError, TypeError):
            clean['news'] = result('failed', news.provider, reason='INVALID_NEWS')
    fund = clean['fundamentals']
    if fund.status == 'ok':
        try:
            if not isinstance(fund.data,dict):
                raise ValueError('Invalid financial container')
            sources = fund.data.get('sources',[])
            ids = [source['id'] for source in sources]
            if (len(ids) != len(set(ids)) or set(ids)&{'quote','bars'}
                    or any(not isinstance(key,str) or not re.fullmatch(r'[A-Za-z0-9_.:-]+',key) for key in ids)):
                raise ValueError('Conflicting financial source')
            sec_documents={}
            if not is_demo:
                for doc in fund.data.get('filings',[]):
                    if (doc.get('form') in {'10-K','10-K/A','10-Q','10-Q/A'}
                            and utc(doc['filed_at'])<=cutoff
                            and re.fullmatch(r'[0-9]{10}-[0-9]{2}-[0-9]{6}',doc['accession'])
                            and re.fullmatch(r'[A-Za-z0-9_.-]+',doc['primary_document'])):
                        url=f'https://www.sec.gov/Archives/edgar/data/{int(security["cik"])}/{doc["accession"].replace("-","")}/{doc["primary_document"]}'
                        sec_documents[url]=utc(doc['filed_at'])
            valid_sources = {s['id'] for s in sources if utc(s['as_of']) <= cutoff
                             and ((is_demo and s.get('provider')=='Demo')
                                  or (not is_demo and s.get('provider')=='SEC'
                                      and safe_url(s.get('url')) in sec_documents
                                      and utc(s['as_of'])==sec_documents[s['url']]))}
            if any(source['id'] not in valid_sources for source in sources):
                raise ValueError('Invalid financial source')
            financial = compute_metrics(fund.data.get('metrics',[]),None,[])[:5]
            for metric in financial:
                if metric['status']=='ok' and (metric['source_id'] not in valid_sources or utc(metric['as_of'])>cutoff):
                    metric.update(missing_metric(metric['metric_id'],'INVALID_FINANCIAL_SOURCE'))
            fund.data['metrics'] = financial
            if not any(m['status']=='ok' and m['value'] is not None for m in financial):
                fund.status='missing';fund.reason_code='NO_USABLE_FACTS'
        except (KeyError, ValueError, TypeError):
            clean['fundamentals'] = result('failed',fund.provider,reason='INVALID_FINANCIAL_DATA')
    if clean['fundamentals'].status=='ok' and clean['news'].status=='ok':
        if {s['id'] for s in clean['fundamentals'].data.get('sources',[])} & {n['id'] for n in clean['news'].data}:
            clean['news']=result('failed',clean['news'].provider,reason='SOURCE_ID_COLLISION')
    return clean


def evidence_signature(filings, news):
    """Disclosure/news content identity, independent of polling/fetch timestamps."""
    filings = [{k: row.get(k) for k in ('form','accession','filed_at','report_date','primary_document')}
               for row in filings]
    news = [{key:value for key,value in row.items() if key!='updated_at'} for row in news]
    return {'filings_hash':evidence_hash(sorted(filings,key=lambda row:(row['filed_at'],row['accession']))),
            'news_hash':evidence_hash(sorted(news,key=lambda row:(row['published_at'],row['id'])))}


def snapshot_signature(snapshot):
    filings = (snapshot.get('tool_results',{}).get('fundamentals',{}).get('data') or {}).get('filings',[])
    return evidence_signature(filings,snapshot.get('news',[]))


def cache_reusable(snapshot,proof,security_id,mode,now):
    try:
        security=snapshot.get('security',{})
        if (mode=='live' and security.get('market_data_provider')=='alpaca'
                and security.get('security_type_source')!='massive'):
            return False
        if (mode=='live' and proof and proof.get('market_data_provider','massive') !=
                snapshot.get('security',{}).get('market_data_provider','massive')):
            return False
        if (not proof or not proof.get('complete') or proof['mode']!=mode or proof['security_id']!=security_id
                or bool(snapshot['is_demo'])!=(mode=='demo')
                or not timedelta(0)<=utc(now)-utc(proof['checked_at'])<=timedelta(seconds=25)
                or proof['signature']!=snapshot_signature(snapshot)):
            return False
        # A successful probe cannot certify that failed bars/facts have recovered.
        states=snapshot['source_status']
        if states['bars']!='ok' or states['news']!='ok' or states['fundamentals'] in {'failed','stale'}:
            return False
        cutoff=utc(snapshot['analysis_as_of']) if mode=='demo' else utc(now)
        return quote_usable(snapshot['quote'],cutoff)
    except (KeyError,ValueError,TypeError,ResearchError):
        return False


def report_evidence_hash(snapshot):
    # Cutoff buckets belong in the report key; polling times never become evidence.
    data = {k:snapshot[k] for k in ('security','quote','price_bars','metrics','news','sources',
                                  'source_status','data_gaps','price_trend','is_demo')}
    data['disclosure_news'] = snapshot_signature(snapshot)
    return evidence_hash(data)


def build_snapshot(security, modules, cutoff, *, is_demo=False):
    cutoff = utc(cutoff)
    clean = normalize_modules(security,modules,cutoff,is_demo=is_demo)
    quote,fund,news,bars = (clean[k] for k in ('quote','fundamentals','news','bars'))
    bars_data = _bars(bars.data,security,cutoff,sessions(cutoff),is_demo) if bars.status=='ok' else []
    financial = (fund.data or {}).get('metrics',[]) if fund.status=='ok' else []
    metrics = compute_metrics(financial,quote.data,bars_data)
    sources = []
    if quote.status=='ok':
        sources.append({'id':'quote','provider':quote.provider,'url':quote.source_url,'as_of':quote.as_of.isoformat()})
    if bars.status=='ok':
        sources.append({'id':'bars','provider':bars.provider,'url':bars.source_url,'as_of':bars.as_of.isoformat()})
    if fund.status=='ok':sources.extend(fund.data.get('sources',[]))
    if news.status=='ok':
        sources.extend({'id':n['id'],'provider':news.provider,'url':n['url'],'as_of':n['published_at']} for n in news.data)
    states={'identity':'ok' if valid_identity(security) else 'failed',**{k:v.status for k,v in clean.items()}}
    gaps=[{'module':k,'reason_code':v.reason_code or 'NO_DATA'} for k,v in clean.items() if v.status!='ok']
    # A module gap already explains unavailable raw metrics; never invent derived gaps.
    if fund.status=='ok':
        gaps.extend({'module':'fundamentals:'+m['metric_id'],'reason_code':m.get('reason_code') or 'NO_STANDARD_TAG'}
                    for m in metrics if m['metric_id'] in RAW_METRICS and m['status']!='ok')
    snapshot={'security':copy.deepcopy(security),'analysis_as_of':cutoff.isoformat(),'quote':quote.data,
              'price_bars':bars_data,'metrics':metrics,'news':news.data if news.status=='ok' else [],
              'sources':sources,'source_status':states,'data_gaps':gaps,
              'price_trend':compute_trend(bars_data,cutoff),'is_demo':is_demo,
              'tool_results':{k:v.model_dump(mode='json') for k,v in clean.items()}}
    snapshot['evidence_signature']=snapshot_signature(snapshot)
    snapshot['cache_valid_until']=min(v.fetched_at+timedelta(seconds=TTLS[k]) for k,v in clean.items()).isoformat()
    return snapshot


def degradation_error(snapshot):
    states=snapshot['source_status']
    if states['identity']!='ok':
        return ResearchError('IDENTITY_UNAVAILABLE','股票代码校验服务暂时不可用，请稍后重试。')
    if states['quote']!='ok':
        return ResearchError('QUOTE_UNAVAILABLE','行情暂不可用，无法生成新的研究报告。可查看历史快照。')
    financial = states['fundamentals']=='ok' and any(m['metric_id'] in RAW_METRICS and m['status']=='ok'
                                                    and m['value'] is not None for m in snapshot['metrics'])
    if not financial and not (states['news']=='ok' and snapshot['news']):
        return ResearchError('INSUFFICIENT_EVIDENCE','有效资料不足，暂时无法生成研究报告。')
    return None


def apply_placeholders(output,snapshot):
    output=copy.deepcopy(output)
    for module,chapter in (('bars','price_context'),('fundamentals','fundamentals'),('news','catalysts')):
        text=PLACEHOLDERS[chapter] if snapshot['source_status'][module]!='ok' else None
        if module=='news' and snapshot['source_status']['news']=='ok' and not snapshot['news']:
            text=EMPTY_NEWS
        if text:
            output['sections'][chapter]={'markdown':text,'evidence_ids':[],'metric_refs':[]}
    return output


def context_token_bound(system,user,schema):
    # Tokens see decoded message strings, not the extra JSON escaping on the wire.
    # Byte-BPE is bounded by UTF-8 bytes; schema/roles/framing get a 1024-token reserve.
    schema_bytes=json.dumps(schema,ensure_ascii=False,separators=(',',':')).encode('utf-8')
    return len(system.encode('utf-8'))+len(user.encode('utf-8'))+len(schema_bytes)+1024


def build_model_context(snapshot,system,schema,*,limit=10000,repair_context=None):
    limit=min(limit,10000)
    keys=('security','analysis_as_of','quote','metrics','sources','news','source_status','data_gaps','price_trend')
    data=copy.deepcopy({k:snapshot[k] for k in keys if k in snapshot})
    states=snapshot.get('source_status',{})
    data['section_placeholders']={chapter:PLACEHOLDERS[chapter] for module,chapter in
        (('bars','price_context'),('fundamentals','fundamentals'),('news','catalysts'))
        if states.get(module) not in {None,'ok'}}
    if states.get('news')=='ok' and not snapshot.get('news'):
        data['section_placeholders']['catalysts']=NEWS_EMPTY
    if repair_context is not None:
        # Preserve the exact previous response and complete error list. Never truncate it.
        check_strings(repair_context)
        data['structure_repair']=copy.deepcopy(repair_context)
    sources={s['id'] for s in data.get('sources',[])}
    if len(sources)!=len(data.get('sources',[])):
        raise ResearchError('CONTEXT_INVALID','上下文来源标识重复。',503,False)
    for metric in data.get('metrics',[]):
        if metric.get('source_id') and (metric['source_id'] not in sources or
                not set(metric.get('evidence_ids') or [metric['source_id']])<=sources):
            raise ResearchError('CONTEXT_INVALID','上下文指标来源不完整。',503,False)
    if not set(data.get('price_trend',{}).get('evidence_ids',[]))<=sources:
        raise ResearchError('CONTEXT_INVALID','上下文趋势来源不完整。',503,False)
    news=data.get('news',[])
    data['news']=[{k:n[k] for k in ('id','title','description','publisher') if k in n}
                  for n in sorted(news,key=lambda n:(n.get('published_at',''),n['id']),reverse=True)]
    if any(n['id'] not in sources for n in news):
        raise ResearchError('CONTEXT_INVALID','上下文新闻来源不完整。',503,False)
    changes=[]
    def encode():
        visible={article['id'] for article in data['news']}
        data['context_scope']={'metadata_only_news_ids':sorted(n['id'] for n in news if n['id'] not in visible),
            'rule':'仅依据已保留正文作事件描述；来源元数据不代表事件正文，裁剪不代表源缺失。'}
        return json.dumps(data,ensure_ascii=False,separators=(',',':'),allow_nan=False)
    def fits():return context_token_bound(system,encode(),schema)<=limit
    for field,caps in (('description',(800,400,160,0)),('title',(200,120,80))):
        for cap in caps:
            for article in reversed(data['news']):
                if fits():break
                text=article.get(field,'')
                if len(text)>cap:
                    article[field]=text[:cap]
                    changes.append({'id':article['id'],'field':field,'from':len(text),'to':cap})
    has_financial=any(m.get('metric_id') in RAW_METRICS and m.get('status')=='ok' for m in data.get('metrics',[]))
    minimum=0 if has_financial else min(1,len(data['news']))
    while not fits() and len(data['news'])>minimum:
        removed=data['news'].pop()
        changes.append({'id':removed['id'],'field':'article','from':1,'to':0})
    user=encode()
    bound=context_token_bound(system,user,schema)
    if bound>limit:
        raise ResearchError('INPUT_TOO_LARGE','可分析资料超过输入预算。',503,False)
    metadata={'input_token_bound':bound,'limit':limit,'method':'decoded_utf8_bytes_schema_protocol_1024',
              'trimmed':changes,'visible_news_ids':[n['id'] for n in data['news']],
              'source_ids':sorted(sources),'metric_ids':[m['metric_id'] for m in data.get('metrics',[])]}
    metadata['repair']=repair_context is not None
    if repair_context is not None:
        metadata['validation_error_codes']=sorted({e['code'] for e in repair_context['validation_errors']})
    return data,user,metadata
