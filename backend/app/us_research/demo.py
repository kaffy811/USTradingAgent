"""Fixed, visibly simulated evidence. Never masquerades as current market data."""
from datetime import datetime, timedelta, timezone
from app.us_research.adapters.common import result
from app.us_research.contracts import ResearchError

DEMO_AS_OF=datetime(2026,11,20,21,15,tzinfo=timezone.utc)
class DemoTools:
    async def refresh_evidence(self,security,now):
        from app.us_research.context_builder import evidence_signature
        return {'complete':True,'signature':evidence_signature([],[]),'failures':{},'mode':'demo',
                'security_id':security['id'],'checked_at':datetime.now(timezone.utc).isoformat()}

    async def resolve_security(self,ticker):
        alias={'BRK-B':'BRK.B'}; ticker=alias.get(ticker,ticker)
        names={'AAPL':'Apple Inc.','NVDA':'NVIDIA Corporation','BRK.B':'Berkshire Hathaway Inc.'}
        if ticker not in names: raise ResearchError('TICKER_NOT_FOUND','演示模式仅提供 AAPL、NVDA 和 BRK.B 固定样本。',404,False)
        return {'ticker':ticker,'name':names[ticker],'exchange':'XNYS' if ticker=='BRK.B' else 'XNAS',
                'security_type':'CS','cik':None,'active':True,'aliases':['BRK-B'] if ticker=='BRK.B' else [],'currency':'USD'}

    async def fetch(self,security,now):
        quote={'price':100.0,'currency':'USD','as_of':'2026-11-20T21:00:00+00:00','delay_seconds':900,
               'bar_start':'2026-11-20T20:59:00+00:00','adjustment':'split_adjusted',
               'price_type':'minute_close','source_id':'quote','session':'2026-11-20','session_label':'演示固定快照'}
        bars=[{'time':'2026-11-19','open':98,'high':101,'low':97,'close':99,'volume':1000},
              {'time':'2026-11-20','open':99,'high':102,'low':98,'close':100,'volume':1100}]
        metrics=[{'metric_id':k,'value':v,'unit':'USD','period':{'start':None if k in {'cash','liabilities'} else '2025-01-01','end':'2025-12-31','basis':'instant' if k in {'cash','liabilities'} else 'FY'},
                  'as_of':'2026-02-20T00:00:00+00:00','status':'ok','source_id':'demo_filing'}
                 for k,v in [('revenue',100000000),('net_income',12000000),('cash',20000000),('liabilities',30000000),('operating_cash_flow',16000000)]]
        return {'quote':result('ok','Demo',quote,as_of=DEMO_AS_OF-timedelta(minutes=15)),
                'bars':result('ok','Demo',{'bars':bars,'adjustment':'split_adjusted','currency':'USD','ticker':security['ticker']},as_of=DEMO_AS_OF-timedelta(minutes=15)),
                'fundamentals':result('ok','Demo',{'metrics':metrics,'sources':[{'id':'demo_filing','provider':'Demo','url':None,'as_of':DEMO_AS_OF.isoformat()}],'filings':[]},as_of=DEMO_AS_OF),
                'news':result('ok','Demo',[],reason='NO_NEWS',as_of=DEMO_AS_OF)}

class DemoModel:
    calls=0
    async def repair(self,snapshot,previous_raw,errors):
        self.last_repair_request={'previous_raw_output':previous_raw,'validation_errors':errors}
        return await self.generate(snapshot,repair=True)

    async def generate(self,snapshot,repair=False):
        self.calls+=1
        section=lambda text,refs=[],metrics=[]:{'markdown':text,'evidence_ids':refs,'metric_refs':metrics}
        output={'summary':{'headline':'演示报告：固定样本用于验证研究流程','key_points':[{'text':'这些数据为模拟样本，不能用于投资判断。','evidence_ids':['demo_filing'],'metric_refs':[]}]},
                'sections':{'price_context':section('示例图表展示固定的拆股调整日线，不代表实际行情。',['quote','bars']),
                'fundamentals':section('财务卡展示模拟年度数据，应结合期间和来源阅读。',['demo_filing'],['revenue']),
                'catalysts':section('演示样本未提供新闻。无法据此判断近期事件。'),
                'risks':section('本报告仅用于流程演示，样本不能反映公司的实际经营或市场风险。',['demo_filing'])}}
        if 'sources' in snapshot:
            allowed={s['id'] for s in snapshot['sources']}
            metrics={m['metric_id']:m for m in snapshot['metrics'] if m['status']=='ok'}
            for part in [*output['summary']['key_points'],*output['sections'].values()]:
                part['evidence_ids']=[ref for ref in part['evidence_ids'] if ref in allowed]
                part['metric_refs']=[ref for ref in part['metric_refs'] if ref in metrics
                    and set(metrics[ref].get('evidence_ids') or [metrics[ref]['source_id']])<=set(part['evidence_ids'])]
            if snapshot.get('news'):
                output['sections']['catalysts']=section('演示新闻用于验证来源与时间，不代表真实事件。',
                    [snapshot['news'][0]['id']])
        if 'source_status' in snapshot:
            from app.us_research.context_builder import apply_placeholders
            output=apply_placeholders(output,snapshot)
        return output
