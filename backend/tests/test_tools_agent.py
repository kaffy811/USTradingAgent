import asyncio
import copy
import uuid
from datetime import datetime,timedelta,timezone
import httpx
import pytest
from app.us_research.agent import analyze,validate_model
from app.us_research.contracts import ResearchError
from app.us_research.demo import DemoTools,DemoModel,DEMO_AS_OF
from app.us_research.tools import normalize_ticker,select_quote,parse_facts,parse_filings,compute_metrics,evidence_hash,HttpBudget,result

@pytest.mark.parametrize('value,want',[(' aapl ','AAPL'),('brk.b','BRK.B'),('brk-b','BRK-B')])
def test_ticker(value,want):assert normalize_ticker(value)==want

@pytest.mark.parametrize('value,code',[('','TICKER_REQUIRED'),('600519','UNSUPPORTED_MARKET'),('0700.HK','UNSUPPORTED_MARKET'),('ß','INVALID_TICKER_FORMAT'),('AAPL;DROP','INVALID_TICKER_FORMAT')])
def test_invalid_ticker(value,code):
    with pytest.raises(ResearchError) as err:normalize_ticker(value)
    assert err.value.code==code

def test_quote_respects_early_close_delay_and_regular_session():
    opened=datetime(2026,11,27,14,30,tzinfo=timezone.utc);closed=opened+timedelta(hours=3,minutes=30)
    schedule=[('2026-11-27',opened,closed)]
    rows=[{'t':int((closed-timedelta(minutes=1)).timestamp()*1000),'c':100}, {'t':int(closed.timestamp()*1000),'c':999}]
    q=select_quote(rows,closed+timedelta(minutes=20),schedule)
    assert q['price']==100 and q['session_label']=='上一交易时段数据'
    assert select_quote(rows,opened+timedelta(minutes=30),schedule) is None

def test_sec_period_and_filing_time_are_not_invented():
    cutoff=DEMO_AS_OF
    raw={'filings':{'recent':{'form':['10-K','10-Q'],'accessionNumber':['0000000001-26-000001','0000000001-26-000002'],
        'primaryDocument':['annual.htm','future.htm'],'filingDate':['2026-02-20','2026-11-21'],'reportDate':['2025-12-31','2026-09-30'],
        'acceptanceDateTime':['2026-02-20T13:00:00Z','2026-11-21T13:00:00Z']}}}
    filings=parse_filings(raw,cutoff);assert len(filings)==1
    fact={'start':'2025-01-01','end':'2025-12-31','val':100,'accn':filings[0]['accession'],'form':'10-K'}
    facts={'facts':{'us-gaap':{'Revenues':{'units':{'USD':[fact]}}}}}
    data=parse_facts(facts,filings,'0000000001',cutoff)
    assert data['metrics'][0]['value']==100
    assert next(m for m in data['metrics'] if m['metric_id']=='cash')['value'] is None
    assert '/000000000126000001/annual.htm' in data['sources'][0]['url']

def test_do_not_mix_quarter_and_ytd():
    a={'metric_id':'revenue','value':100,'unit':'USD','period':{'start':'2026-01-01','end':'2026-09-30','basis':'YTD'},'as_of':'2026-11-01','source_id':'s'}
    b={**a,'metric_id':'net_income','value':10,'period':{'start':'2026-07-01','end':'2026-09-30','basis':'Q'}}
    margin=next(m for m in compute_metrics([a,b],None,[]) if m['metric_id']=='profit_margin')
    assert margin['value'] is None and margin['status']=='missing'

async def perform(tools=None,model=None,persist_error=False):
    events=[];saved=[]
    async def emit(stage,data):events.append(stage)
    async def persist(report):
        if persist_error:raise RuntimeError('database unavailable')
        saved.append(report);events.append('persisted')
    async def snapshot(data,key):return None
    security=await DemoTools().resolve_security('AAPL');security['id']=str(uuid.uuid4())
    report=await analyze(security,tools or DemoTools(),model or DemoModel(),emit,persist,snapshot,uuid.uuid4(),is_demo=True)
    return report,events,saved

@pytest.mark.asyncio
async def test_fixed_demo_and_publish_only_after_commit():
    report,events,saved=await perform()
    assert 'is_demo' not in report and report['quote']['price']==100
    assert events.index('persisted')<events.index('section_ready')<events.index('report_ready')
    assert report['analysis_as_of']==DEMO_AS_OF.isoformat()

@pytest.mark.asyncio
async def test_news_failure_degrades_independently():
    class NewsFailure(DemoTools):
        async def fetch(self,s,n):
            modules=await super().fetch(s,n);modules['news']=result('failed','Demo',reason='PROVIDER_TIMEOUT');return modules
    report,_,_=await perform(NewsFailure())
    assert report['status']=='partial' and report['metrics']
    assert report['data_gaps']==[{'module':'news','reason_code':'PROVIDER_TIMEOUT'}]

@pytest.mark.asyncio
@pytest.mark.parametrize('missing',['quote','both'])
async def test_insufficient_data_never_calls_model(missing):
    model=DemoModel()
    class Missing(DemoTools):
        async def fetch(self,s,n):
            modules=await super().fetch(s,n)
            modules['quote' if missing=='quote' else 'fundamentals']=result('missing','Demo',reason='MISSING')
            return modules
    with pytest.raises(ResearchError):await perform(Missing(),model)
    assert model.calls==0

@pytest.mark.asyncio
async def test_repair_once_and_reject_invented_evidence():
    class BadFirst(DemoModel):
        async def generate(self,s,repair=False):
            data=await super().generate(s,repair)
            if not repair:data['sections']['fundamentals']['evidence_ids']=['invented']
            return data
    model=BadFirst();await perform(model=model);assert model.calls==2
    class AlwaysBad(DemoModel):
        async def generate(self,s,repair=False):
            data=await super().generate(s,repair);data['summary']['headline']='目标价 999';return data
    model=AlwaysBad()
    with pytest.raises(ResearchError) as err:await perform(model=model)
    assert err.value.code=='OUTPUT_INVALID' and model.calls==2

@pytest.mark.asyncio
async def test_persistence_failure_cannot_publish_success():
    events=[]
    async def emit(stage,data):events.append(stage)
    async def persist(report):raise RuntimeError('write failure')
    async def snapshot(data,key):pass
    security=await DemoTools().resolve_security('AAPL');security['id']=str(uuid.uuid4())
    with pytest.raises(RuntimeError):await analyze(security,DemoTools(),DemoModel(),emit,persist,snapshot,uuid.uuid4(),is_demo=True)
    assert 'report_ready' not in events and 'section_ready' not in events

@pytest.mark.asyncio
async def test_permission_failure_does_not_retry():
    requests=[]
    def handle(request):requests.append(request);return httpx.Response(403,json={})
    async with httpx.AsyncClient(transport=httpx.MockTransport(handle)) as client:
        with pytest.raises(ResearchError) as err:await HttpBudget(client).get('https://api.massive.com/example')
    assert err.value.code=='PROVIDER_PERMISSION' and len(requests)==1

def test_evidence_hash_ignores_transport_time():
    assert evidence_hash({'data':1,'fetched_at':'a'})==evidence_hash({'data':1,'fetched_at':'b'})
