"""Offline matrix, cancellation, budget, evidence freshness and mode boundaries."""
import asyncio
import copy
import itertools
import json
import uuid
from datetime import datetime, timedelta
from types import SimpleNamespace

import httpx
import pytest
from sqlalchemy import select

from app.core.config import settings
from app.models.research import ResearchReport
from app.us_research.agent import NativeModel,analyze
from app.us_research.context_builder import (build_snapshot,build_model_context,cache_reusable,
    collect_modules,context_token_bound,degradation_error,evidence_signature,report_evidence_hash)
from app.us_research.contracts import ModelReport,ResearchError
from app.us_research.demo import DEMO_AS_OF,DemoModel,DemoTools
from app.us_research.runtime_mode import effective_mode
from app.us_research.tools import HttpBudget,LiveTools,result
from app.us_research.worker import run_job
from tests.data_helpers import MemoryCache,filing,submissions,ACC
from tests.test_integration_demo import integrated,sign_in


@pytest.fixture(autouse=True)
def massive_provider(monkeypatch):
    # Preserve the existing Massive evidence matrix; Alpaca has its own matrix.
    monkeypatch.setattr(settings, 'market_data_provider', 'massive')


async def inputs():
    security=await DemoTools().resolve_security('AAPL');security['id']=str(uuid.uuid4())
    return security,await DemoTools().fetch(security,DEMO_AS_OF)


def article(index=0,description='Licensed synthetic text'):
    return {'id':f'news_{index}','title':f'Synthetic item {index}','description':description,
            'publisher':'Synthetic','published_at':(DEMO_AS_OF-timedelta(minutes=index+1)).isoformat(),
            'url':f'https://example.org/synthetic/{index}','related_tickers':['AAPL']}


@pytest.mark.parametrize('quote,bars,fund,news',list(itertools.product(
    ('ok','missing'),('ok','missing'),('ok','missing','unsupported'),('articles','empty','failed'))))
async def test_all_degradation_branches_never_call_model_when_blocked(quote,bars,fund,news):
    security,modules=await inputs()
    if quote!='ok':modules['quote']=result('missing','Demo',reason='NO_QUOTE')
    if bars!='ok':modules['bars']=result('missing','Demo',reason='NO_BARS')
    if fund!='ok':modules['fundamentals']=result('missing','Demo',reason='UNSUPPORTED_FILING_FORM' if fund=='unsupported' else 'NO_CIK')
    if news=='articles':modules['news'].data=[article()]
    elif news=='failed':modules['news']=result('failed','Demo',reason='PROVIDER_TIMEOUT')
    class Tools:
        async def fetch(self,*args):return modules
    model=DemoModel();snapshots=[];reports=[]
    async def save(snapshot,key):snapshots.append(snapshot)
    async def persist(report):reports.append(report)
    async def emit(*args):pass
    blocked=quote!='ok' or (fund!='ok' and news!='articles')
    if blocked:
        with pytest.raises(ResearchError,match='QUOTE_UNAVAILABLE' if quote!='ok' else 'INSUFFICIENT_EVIDENCE'):
            await analyze(security,Tools(),model,emit,persist,save,'matrix',is_demo=True)
        assert model.calls==0 and not reports
    else:
        report=await analyze(security,Tools(),model,emit,persist,save,'matrix',is_demo=True)
        expected='partial' if bars!='ok' or fund!='ok' or news=='failed' else 'completed'
        assert report['status']==expected and model.calls==1
        gaps={gap['module']:gap['reason_code'] for gap in report['data_gaps']}
        assert ('news' in gaps)==(news=='failed')
        if news=='empty':assert '不代表没有相关事件' in report['sections']['catalysts']['markdown']
        if fund=='unsupported':assert gaps['fundamentals']=='UNSUPPORTED_FILING_FORM'
    assert snapshots and snapshots[0]['source_status']['quote']==quote


@pytest.mark.parametrize('module,state',list(itertools.product(('bars','fundamentals','news'),('missing','stale','failed'))))
async def test_non_ok_payload_never_leaks_into_current_evidence(module,state):
    security,modules=await inputs()
    modules[module].status=state;modules[module].reason_code='SYNTHETIC_GAP'
    snapshot=build_snapshot(security,modules,DEMO_AS_OF,is_demo=True)
    assert snapshot['source_status'][module]==state
    assert {'module':module,'reason_code':'SYNTHETIC_GAP'} in snapshot['data_gaps']
    if module=='bars':assert snapshot['price_bars']==[] and snapshot['metrics'][-1]['value'] is None
    if module=='fundamentals':assert all(m['value'] is None for m in snapshot['metrics'][:5])
    if module=='news':assert snapshot['news']==[]


@pytest.mark.parametrize('change',[{'price':True},{'price':float('nan')},{'adjustment':'unadjusted'},
                                  {'as_of':'2026-11-20T21:15:00+00:00'},{'session':'2026-11-19'}])
async def test_invalid_quote_is_blocked_before_llm(change):
    security,modules=await inputs();modules['quote'].data.update(change)
    snapshot=build_snapshot(security,modules,DEMO_AS_OF,is_demo=True)
    assert degradation_error(snapshot).code=='QUOTE_UNAVAILABLE'
    assert snapshot['quote'] is None


async def test_identity_gate_and_mixed_mode_gate():
    security,modules=await inputs();security['active']=False
    class DenyTools:
        async def fetch(self,*args):raise AssertionError('Identity must be checked first')
    async def ignore(*args):pass
    with pytest.raises(ResearchError,match='IDENTITY_UNAVAILABLE'):
        await analyze(security,DenyTools(),DemoModel(),ignore,ignore,ignore,'identity',is_demo=True)
    security['active']=True;modules['quote'].provider='Massive'
    snapshot=build_snapshot(security,modules,DEMO_AS_OF,is_demo=True)
    assert degradation_error(snapshot).code=='QUOTE_UNAVAILABLE'


@pytest.mark.parametrize('total,module_budget,reason',[(1,0.01,'PROVIDER_TIMEOUT'),(0.01,1,'FETCH_BUDGET_EXHAUSTED')])
async def test_hanging_source_keeps_other_completed_modules(total,module_budget,reason):
    security,modules=await inputs();cancelled=[]
    async def hanging():
        try:await asyncio.Event().wait()
        finally:cancelled.append(True)
    async def ready(name):return modules[name]
    jobs={name:(hanging if name=='news' else lambda n=name:ready(n)) for name in modules}
    collected=await collect_modules(jobs,module_timeout=module_budget,total_timeout=total)
    assert collected['news'].status=='failed' and collected['news'].reason_code==reason
    assert cancelled==[True]
    for name in ('quote','bars','fundamentals'):assert collected[name].data==modules[name].data


async def test_live_tools_hang_preserves_legal_financial_snapshot(monkeypatch):
    security,modules=await inputs();security['cik']=None
    cache=MemoryCache()
    async with httpx.AsyncClient(transport=httpx.MockTransport(lambda r: (_ for _ in ()).throw(AssertionError('No HTTP expected')))) as client:
        tools=LiveTools(HttpBudget(client),cache,module_timeout=0.01)
        tools.probe_failures={'fundamentals':'PROVIDER_TIMEOUT','news':'PROVIDER_TIMEOUT'}
        await cache.set(f'news:v2:{security["id"]}:{int(DEMO_AS_OF.timestamp())//900}',
            modules['news'].model_copy(update={'provider':'Massive'}).model_dump(mode='json'),900)
        force=[]
        async def price(*args):return modules['quote'].model_copy(update={'provider':'Massive'})
        async def bars(*args):return modules['bars'].model_copy(update={'provider':'Massive'})
        async def fund(*args,**kwargs):
            force.append(kwargs['force_refresh'])
            return modules['fundamentals'].model_copy(update={'provider':'SEC'})
        async def hanging(*args):await asyncio.Event().wait()
        monkeypatch.setattr(tools.massive,'fetch_price',price);monkeypatch.setattr(tools.massive,'fetch_bars',bars)
        monkeypatch.setattr(tools.sec,'fetch_financials',fund);monkeypatch.setattr(tools.massive,'fetch_news',hanging)
        output=await tools.fetch(security,DEMO_AS_OF)
    assert output['news'].reason_code=='PROVIDER_TIMEOUT'
    assert force==[True]
    assert output['quote'].data and output['fundamentals'].data['metrics'][0]['value'] is not None


async def test_empty_and_invalid_success_are_distinct_from_source_failure():
    security,modules=await inputs()
    snapshot=build_snapshot(security,modules,DEMO_AS_OF,is_demo=True)
    assert snapshot['source_status']['news']=='ok' and not snapshot['data_gaps']
    modules['news'].data=None
    snapshot=build_snapshot(security,modules,DEMO_AS_OF,is_demo=True)
    assert snapshot['source_status']['news']=='failed' and snapshot['data_gaps'][0]['reason_code']=='INVALID_NEWS'
    modules['news'].data=[article()];modules['fundamentals'].data['metrics']=[]
    snapshot=build_snapshot(security,modules,DEMO_AS_OF,is_demo=True)
    assert snapshot['source_status']['fundamentals']=='missing' and degradation_error(snapshot) is None


async def test_budget_trims_text_but_preserves_every_metric_and_source():
    security,modules=await inputs();modules['news'].data=[article(i,'长新闻摘要'*10000) for i in range(10)]
    snapshot=build_snapshot(security,modules,DEMO_AS_OF,is_demo=True);before=copy.deepcopy(snapshot)
    schema=ModelReport.model_json_schema()
    data,user,meta=build_model_context(snapshot,'Qualitative research only',schema)
    assert meta['input_token_bound']==context_token_bound('Qualitative research only',user,schema)<=10000
    assert meta['trimmed'] and data['sources']==snapshot['sources'] and data['metrics']==snapshot['metrics']
    assert data['price_trend']==snapshot['price_trend'] and data['data_gaps']==[]
    assert snapshot==before and 'price_bars' not in data
    assert all(ref in {s['id'] for s in data['sources']} for m in data['metrics'] for ref in m.get('evidence_ids',[]))


async def test_budget_exact_boundary_and_core_overflow_do_not_remove_metadata():
    security,modules=await inputs();snapshot=build_snapshot(security,modules,DEMO_AS_OF,is_demo=True)
    _,_,meta=build_model_context(snapshot,'x',{})
    assert build_model_context(snapshot,'x',{},limit=meta['input_token_bound'])[2]['input_token_bound']==meta['input_token_bound']
    with pytest.raises(ResearchError,match='INPUT_TOO_LARGE'):
        build_model_context(snapshot,'x',{},limit=meta['input_token_bound']-1)
    snapshot['security']['name']='核心元数据'*10000
    with pytest.raises(ResearchError,match='INPUT_TOO_LARGE'):
        build_model_context(snapshot,'x',{},limit=999999)


async def test_native_input_overflow_stops_before_fee_reservation(monkeypatch):
    security,modules=await inputs();snapshot=build_snapshot(security,modules,DEMO_AS_OF,is_demo=True)
    snapshot['security']['name']='核心'*10000
    monkeypatch.setattr(settings,'research_llm_api_key','offline-placeholder');monkeypatch.setattr(settings,'research_llm_model','offline')
    async def permit():pass
    monkeypatch.setattr('app.us_research.cache.require_redis',permit)
    class Budget:
        async def reserve_model(self,*args,**kwargs):raise AssertionError('No reservation')
        async def record_context(self,*args):raise AssertionError('No model context should be recorded')
    with pytest.raises(ResearchError,match='INPUT_TOO_LARGE'):
        await NativeModel(Budget(),'report','lease').generate(snapshot)


@pytest.mark.parametrize('change',['metric','trend','news'])
async def test_context_rejects_missing_reference_metadata(change):
    security,modules=await inputs();snapshot=build_snapshot(security,modules,DEMO_AS_OF,is_demo=True)
    if change=='metric':snapshot['sources']=[s for s in snapshot['sources'] if s['id']!='demo_filing']
    elif change=='trend':snapshot['price_trend']['evidence_ids']=['unknown']
    else:snapshot['news']=[article()]
    with pytest.raises(ResearchError,match='CONTEXT_INVALID'):build_model_context(snapshot,'x',{})


async def test_invalid_external_unicode_degrades_only_news():
    security,modules=await inputs();modules['news'].data=[article(description='bad\ud800')]
    snapshot=build_snapshot(security,modules,DEMO_AS_OF,is_demo=True)
    assert snapshot['source_status']['news']=='failed'
    assert snapshot['source_status']['fundamentals']=='ok' and degradation_error(snapshot) is None


async def test_demo_never_admits_live_financial_sources():
    security,modules=await inputs();modules['fundamentals'].data['sources'][0]['provider']='SEC'
    snapshot=build_snapshot(security,modules,DEMO_AS_OF,is_demo=True)
    assert snapshot['source_status']['fundamentals']=='failed'
    assert degradation_error(snapshot).code=='INSUFFICIENT_EVIDENCE'


async def test_unverified_sec_url_degrades_before_llm():
    security,modules=await inputs();security['cik']='0000000001'
    for name in ('quote','bars','news'):modules[name].provider='Massive'
    modules['fundamentals'].provider='SEC'
    modules['fundamentals'].data['sources'][0].update(provider='SEC',url='https://example.org/fake-sec')
    modules['news'].data=[article()]
    snapshot=build_snapshot(security,modules,DEMO_AS_OF,is_demo=False)
    assert snapshot['source_status']['fundamentals']=='failed' and degradation_error(snapshot) is None
    assert all(s['provider']!='SEC' for s in snapshot['sources'])


async def test_report_hash_ignores_polling_and_cutoff_but_tracks_evidence():
    security,modules=await inputs();snapshot=build_snapshot(security,modules,DEMO_AS_OF,is_demo=True)
    other=copy.deepcopy(snapshot);other['analysis_as_of']='2026-11-20T21:16:00Z'
    other['tool_results']['fundamentals']['as_of']='2026-11-20T21:16:00Z'
    assert report_evidence_hash(snapshot)==report_evidence_hash(other)
    other['tool_results']['fundamentals']['data']['filings']=[filing()]
    assert report_evidence_hash(snapshot)!=report_evidence_hash(other)


@pytest.mark.parametrize('missing',['massive_api_key','research_llm_api_key','research_llm_model','research_data_license_confirmed',None])
def test_one_effective_mode_for_missing_credentials(missing):
    values={'research_mode':'live','massive_api_key':'offline','research_llm_api_key':'offline',
            'research_llm_model':'offline','research_data_license_confirmed':True}
    if missing:values[missing]=False if missing=='research_data_license_confirmed' else ''
    assert effective_mode(SimpleNamespace(**values))==('live' if missing is None else 'demo')
    values['research_mode']='demo'
    assert effective_mode(SimpleNamespace(**values))=='demo'


async def completed_run(integrated):
    client,repo,sender,db_sessions=integrated;headers=await sign_in(client,sender)
    headers['Idempotency-Key']=str(uuid.uuid4())
    run=(await client.post('/api/analysis/runs',headers=headers,json={'ticker':'AAPL','disclaimer_version':'2026_11_v1'})).json()
    await run_job(await repo.claim(),repo)
    async with db_sessions() as db:
        row=await db.get(ResearchReport,uuid.UUID(run['report_id']))
        return headers,run,copy.deepcopy(row.report_jsonb),copy.deepcopy(row.data_snapshot_jsonb)


@pytest.mark.parametrize('change',['filings','news','probe_failed'])
async def test_cache_change_invalidates_reuse_without_mutating_history(integrated,monkeypatch,change):
    client,repo,_,db_sessions=integrated;headers,run,old_report,old_snapshot=await completed_run(integrated)
    original=DemoTools.refresh_evidence
    async def refreshed(self,security,now):
        proof=await original(self,security,now)
        if change=='probe_failed':proof.update(complete=False,failures={'fundamentals':'PROVIDER_TIMEOUT'})
        else:proof['signature'][change+'_hash']='changed'
        return proof
    monkeypatch.setattr(DemoTools,'refresh_evidence',refreshed)
    headers['Idempotency-Key']=str(uuid.uuid4())
    response=await client.post('/api/analysis/runs',headers=headers,json={'ticker':'AAPL','disclaimer_version':'2026_11_v1'})
    assert response.status_code==202 and not response.json()['cache_hit']
    assert response.json()['report_id']!=run['report_id'] and response.json()['quota_remaining']==1
    async with db_sessions() as db:
        row=await db.get(ResearchReport,uuid.UUID(run['report_id']))
        assert row.report_jsonb==old_report and row.data_snapshot_jsonb==old_snapshot
    historical=(await client.get('/api/reports/'+run['report_id'],headers=headers)).json()
    assert historical==old_report


async def test_missing_keys_select_demo_for_ui_admission_and_worker(integrated,monkeypatch):
    client,repo,_,_=integrated
    monkeypatch.setattr(settings,'research_mode','live');monkeypatch.setattr(settings,'research_data_license_confirmed',True)
    monkeypatch.setattr(settings,'massive_api_key','offline-placeholder');monkeypatch.setattr(settings,'research_llm_api_key','')
    config=(await client.get('/api/config')).json()
    assert config['mode']=='demo' and not config['real_data_enabled']
    headers,run,report,snapshot=await completed_run(integrated)
    assert report['status']=='completed' and snapshot['mode']=='demo' and snapshot['is_demo']
    assert all(v['provider']=='Demo' for v in snapshot['tool_results'].values())
    assert (await client.get('/api/analysis/runs/'+run['run_id'],headers=headers)).json()['is_demo']


@pytest.mark.parametrize('changed',['filings','news'])
async def test_live_probe_fetches_fresh_metadata_and_detects_change(monkeypatch,changed):
    from app.us_research.adapters.sec import parse_filings
    security,modules=await inputs();security['cik']='0000000001'
    monkeypatch.setattr(settings,'sec_user_agent','App contact@example.org')
    async def permit():pass
    monkeypatch.setattr('app.us_research.cache.massive_limit',permit)
    state={'changed':False};requests=[];cache=MemoryCache()
    await cache.set('filings:v1:0000000001',{'stale':'must not be read by probe'},900)
    def handle(request):
        requests.append(request.url.path)
        if '/submissions/' in request.url.path:
            docs=[filing()]
            if state['changed'] and changed=='filings':
                docs.append(filing(accession='0000000001-26-000002',stamp='2026-11-19T12:00:00+00:00',form='8-K'))
            return httpx.Response(200,json=submissions(*docs))
        return httpx.Response(200,json={'results':[{'id':'0','title':'Updated' if state['changed'] and changed=='news' else 'Original',
            'description':'Synthetic','publisher':{'name':'Synthetic'},'tickers':['AAPL'],
            'published_utc':article()['published_at'],'article_url':article()['url']}]})
    async with httpx.AsyncClient(transport=httpx.MockTransport(handle)) as client:
        tools=LiveTools(HttpBudget(client,sec_limiter=permit),cache)
        first=await tools.refresh_evidence(security,DEMO_AS_OF)
        for name in ('quote','bars','news'):modules[name].provider='Massive'
        modules['fundamentals'].provider='SEC'
        source={'id':'sec_'+ACC,'provider':'SEC','as_of':filing()['filed_at'],
                'url':'https://www.sec.gov/Archives/edgar/data/1/'+ACC.replace('-','')+'/synthetic.htm'}
        modules['fundamentals'].data['sources']=[source]
        modules['fundamentals'].data['filings']=parse_filings(submissions(filing()),DEMO_AS_OF)
        for metric in modules['fundamentals'].data['metrics']:
            metric.update(source_id=source['id'],as_of=source['as_of'])
        modules['news'].data=cache.values[f'news:v2:{security["id"]}:{int(DEMO_AS_OF.timestamp())//900}']['data']
        snapshot=build_snapshot(security,modules,DEMO_AS_OF,is_demo=False)
        fixed_first={**first,'checked_at':DEMO_AS_OF.isoformat()}
        assert cache_reusable(snapshot,fixed_first,security['id'],'live',DEMO_AS_OF)
        state['changed']=True
        second=await tools.refresh_evidence(security,DEMO_AS_OF)
    assert len(requests)==4 and second['complete']
    assert first['signature']!=second['signature']
    assert not cache_reusable(snapshot,{**second,'checked_at':DEMO_AS_OF.isoformat()},security['id'],'live',DEMO_AS_OF)


async def test_probe_failure_never_certifies_old_cache(monkeypatch):
    security,_=await inputs();security['cik']='0000000001'
    monkeypatch.setattr(settings,'sec_user_agent','App contact@example.org')
    async def permit():pass
    monkeypatch.setattr('app.us_research.cache.massive_limit',permit)
    async with httpx.AsyncClient(transport=httpx.MockTransport(lambda r:httpx.Response(403))) as client:
        proof=await LiveTools(HttpBudget(client,sec_limiter=permit),MemoryCache()).refresh_evidence(security,DEMO_AS_OF)
    assert not proof['complete'] and proof['signature'] is None
    assert proof['failures']=={'fundamentals':'PROVIDER_PERMISSION','news':'PROVIDER_PERMISSION'}


async def test_queued_demo_does_not_turn_live_when_configuration_changes(integrated,monkeypatch):
    client,repo,sender,db_sessions=integrated;headers=await sign_in(client,sender)
    headers['Idempotency-Key']=str(uuid.uuid4())
    run=(await client.post('/api/analysis/runs',headers=headers,json={'ticker':'AAPL','disclaimer_version':'2026_11_v1'})).json()
    job=await repo.claim();assert job['mode']=='demo'
    for key,value in {'research_mode':'live','research_data_license_confirmed':True,'massive_api_key':'offline',
                      'research_llm_api_key':'offline','research_llm_model':'offline'}.items():
        monkeypatch.setattr(settings,key,value)
    assert effective_mode()=='live'
    await run_job(job,repo)
    async with db_sessions() as db:
        row=await db.get(ResearchReport,uuid.UUID(run['report_id']))
        assert row.status=='completed' and row.data_snapshot_jsonb['is_demo']
        assert all(t['provider']=='Demo' for t in row.data_snapshot_jsonb['tool_results'].values())


async def test_live_task_configuration_loss_fails_without_demo_substitution(integrated,monkeypatch):
    client,repo,sender,_=integrated;headers=await sign_in(client,sender)
    user=(await client.get('/api/v1/auth/me',headers=headers)).json()['id']
    security=await repo.security(await DemoTools().resolve_security('AAPL'))
    monkeypatch.setattr(settings,'research_llm_model','offline')
    run=await repo.create(uuid.UUID(user),uuid.uuid4(),'frozen-live',security,mode='live')
    job=await repo.claim();assert job['mode']=='live' and effective_mode()=='demo'
    await run_job(job,repo)
    state=await repo.read_run(uuid.UUID(user),run)
    assert state['status']=='failed' and state['error_code']=='LIVE_MODE_UNAVAILABLE' and not state['is_demo']


async def test_demo_fallback_does_not_overwrite_verified_live_security(integrated):
    from app.models.stock_master import StockMaster
    _,repo,_,db_sessions=integrated
    data=await DemoTools().resolve_security('AAPL')
    actual=await repo.security({**data,'name':'Verified synthetic issuer','cik':'0000000001'},mode='live')
    demo=await repo.security(data,mode='demo')
    assert demo['id']==actual['id'] and demo['cik'] is None
    async with db_sessions() as db:
        row=await db.get(StockMaster,uuid.UUID(actual['id']))
        assert row.name=='Verified synthetic issuer' and row.cik=='0000000001' and row.source=='massive'
