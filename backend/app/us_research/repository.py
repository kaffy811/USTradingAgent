"""Short SQLAlchemy transactions. Never hold a session during provider calls."""
import hashlib
import uuid
from datetime import datetime, timedelta, timezone
from decimal import Decimal, ROUND_CEILING
from sqlalchemy import delete, func, null, or_, select, update
from jsonschema.exceptions import ValidationError as SchemaValidationError
from app.core.database import AsyncSessionLocal
from app.core.config import settings
from app.models.user import User
from app.models.stock_master import StockMaster
from app.models.research import AnalysisRun, ResearchReport
from app.us_research.contracts import DISCLAIMER_VERSION, ResearchError
from app.us_research.report_validation import public_report,validate_report
from app.us_research.runtime_mode import effective_mode
from app.us_research.model_budget import MONTHLY_LIMIT_MICRO_USD, month_key, month_committed, validate_usage_link, actual_cost
from app.us_research.context_builder import cache_reusable,evidence_signature

ACTIVE=('queued','fetching','analyzing','validating')
DONE=('completed','partial','failed')
def now(): return datetime.now(timezone.utc)
def aware(dt): return dt.replace(tzinfo=timezone.utc) if dt and dt.tzinfo is None else dt
def lock_key(value): return int.from_bytes(hashlib.sha256(value.encode()).digest()[:8],'big',signed=True)
async def lock(db,value):
    if db.bind.dialect.name=='postgresql': await db.execute(select(func.pg_advisory_xact_lock(lock_key(value))))

def provider_clause(security, mode):
    if mode == 'demo':
        return True
    provider = security.get('market_data_provider', settings.market_data_provider)
    clause=func.coalesce(ResearchReport.data_snapshot_jsonb['security']['market_data_provider'].as_string(), 'massive') == provider
    if provider=='alpaca':
        clause=clause & (ResearchReport.data_snapshot_jsonb['security']['security_type_source'].as_string()=='massive')
    return clause

class Repository:
    def __init__(self,sessions=AsyncSessionLocal): self.sessions=sessions

    async def security(self,data,*,mode=None):
        mode=mode or effective_mode()
        if mode != 'demo':
            data={**data,'market_data_provider':data.get('market_data_provider',settings.market_data_provider)}
        source='demo' if mode=='demo' else data['market_data_provider']
        async with self.sessions() as db, db.begin():
            await lock(db,'us:security:'+data['ticker'])
            stock=await db.scalar(select(StockMaster).where(StockMaster.market=='US',StockMaster.symbol==data['ticker']).with_for_update())
            if not stock:
                stock=StockMaster(id=uuid.uuid4(),market='US',symbol=data['ticker'],name=data['name'],exchange=data['exchange'],asset_type='stock',status='active',source=source)
                db.add(stock)
            elif mode=='demo' and stock.source!='demo':
                # A fixture may reuse the persistent security ID, never replace real metadata.
                return {**data,'id':str(stock.id)}
            stock.source=source
            stock.aliases=sorted(set((stock.aliases or [])+data['aliases']));stock.cik=data.get('cik');stock.security_type=data['security_type'];stock.verified_at=now()
            stock.name=data['name'];stock.exchange=data['exchange']
            await db.flush()
            return {**data,'id':str(stock.id)}

    async def aliases(self,ticker):
        async with self.sessions() as db:
            stocks=(await db.scalars(select(StockMaster).where(StockMaster.market=='US'))).all()
            for s in stocks:
                if ticker in (s.aliases or []) and s.verified_at and aware(s.verified_at)>now()-timedelta(days=1): return s.symbol
        return ticker

    async def replay(self,user_id,key,fingerprint):
        async with self.sessions() as db:
            run=await db.scalar(select(AnalysisRun).where(AnalysisRun.user_id==user_id,AnalysisRun.idempotency_key==key))
            if run:
                if run.request_fingerprint!=fingerprint: raise ResearchError('IDEMPOTENCY_CONFLICT','同一请求标识不能用于不同内容。',409,False)
                return run.id

    async def cache_candidate(self,security,*,mode=None):
        mode=mode or effective_mode()
        model='demo-v1' if mode=='demo' else settings.research_llm_model
        async with self.sessions() as db:
            row=await db.scalar(select(ResearchReport).where(
                ResearchReport.security_id==uuid.UUID(security['id']),ResearchReport.status.in_(('completed','partial')),
                ResearchReport.model_version==model,ResearchReport.prompt_version==settings.research_prompt_version,
                ResearchReport.schema_version==settings.research_schema_version,ResearchReport.expires_at>now(),
                provider_clause(security,mode),
                ResearchReport.retain_until>now(),ResearchReport.report_jsonb.is_not(None))
                .order_by(ResearchReport.expires_at.desc()).limit(1))
            return str(row.id) if row else None

    async def create(self,user_id,key,fingerprint,security,upstream_attempts=0,*,mode=None,cache_proof=None,cache_report_id=None):
        t=now();mode=mode or effective_mode();model='demo-v1' if mode=='demo' else settings.research_llm_model
        if mode=='demo' and cache_proof is None:
            cache_proof={'complete':True,'signature':evidence_signature([],[]),'mode':'demo',
                         'security_id':security['id'],'checked_at':t.isoformat(),'failures':{}}
        # Stable admission bucket only coalesces work; final key includes evidence.
        provider='demo' if mode=='demo' else security.get('market_data_provider',settings.market_data_provider)
        identity_policy=':massive-cs-v2' if provider=='alpaca' else ''
        admission=f'{mode}:{provider}{identity_policy}:{security["id"]}:{int(t.timestamp())//900}:{model}:{settings.research_prompt_version}:{settings.research_schema_version}'
        async with self.sessions() as db, db.begin():
            user=await db.scalar(select(User).where(User.id==user_id).with_for_update())
            if not user or not user.is_active or user.email_verified_at is None:
                raise ResearchError('VERIFIED_EMAIL_REQUIRED','请先完成邮箱验证。',403,False)
            if user.accepted_disclaimer_version!=DISCLAIMER_VERSION:
                # Request version was validated by the API; acceptance is explicit.
                user.accepted_disclaimer_version=DISCLAIMER_VERSION;user.accepted_disclaimer_at=t
            old=await db.scalar(select(AnalysisRun).where(AnalysisRun.user_id==user_id,AnalysisRun.idempotency_key==key))
            if old:
                if old.request_fingerprint!=fingerprint: raise ResearchError('IDEMPOTENCY_CONFLICT','请求内容冲突。',409,False)
                return old.id
            own=await db.scalar(select(AnalysisRun).join(ResearchReport).where(AnalysisRun.user_id==user_id,ResearchReport.status.in_(ACTIVE)))
            if own and own.ticker!=security['ticker']:
                raise ResearchError('ANALYSIS_IN_PROGRESS','已有分析正在进行，请稍后重试。',409,True)
            await lock(db,'us:admission:'+admission)
            t=now()
            report=await db.scalar(select(ResearchReport).where(
                ResearchReport.security_id==uuid.UUID(security['id']),ResearchReport.status.in_(('completed','partial')),
                ResearchReport.model_version==model,ResearchReport.prompt_version==settings.research_prompt_version,
                ResearchReport.schema_version==settings.research_schema_version,
                provider_clause(security,mode),
                ResearchReport.expires_at>t,ResearchReport.retain_until>t,
                ResearchReport.report_jsonb.is_not(None)).order_by(ResearchReport.expires_at.desc()).limit(1))
            if report and ((cache_report_id is not None and str(report.id)!=str(cache_report_id))
                           or aware(report.expires_at)<=now() or aware(report.retain_until)<=now()
                           or not cache_reusable(report.data_snapshot_jsonb,cache_proof,security['id'],mode,now())):
                report=None
            hit=report is not None
            if not report:
                report=await db.scalar(select(ResearchReport).where(ResearchReport.admission_key==admission,ResearchReport.status.in_(ACTIVE)))
            payer=report is None
            if payer:
                count=await db.scalar(select(func.count()).select_from(AnalysisRun).where(AnalysisRun.user_id==user_id,AnalysisRun.quota_date==t.date(),AnalysisRun.quota_state.in_(('reserved','settled'))))
                if count>=3: raise ResearchError('QUOTA_EXCEEDED','今日生成额度已用完，请明天再试。',429,False,int(((t+timedelta(days=1)).replace(hour=0,minute=0,second=0,microsecond=0)-t).total_seconds()))
                report=ResearchReport(id=uuid.uuid4(),security_id=uuid.UUID(security['id']),admission_key=admission,
                    status='queued',model_version=model,prompt_version=settings.research_prompt_version,schema_version=settings.research_schema_version,
                    retain_until=t+timedelta(hours=settings.research_retention_hours),
                    data_snapshot_jsonb={'security':security,'mode':mode,'probe_failures':(cache_proof or {}).get('failures',{})},
                    upstream_attempt_count=upstream_attempts)
                db.add(report);await db.flush()
            run=AnalysisRun(id=uuid.uuid4(),user_id=user_id,report_id=report.id,idempotency_key=key,request_fingerprint=fingerprint,
                ticker=security['ticker'],company_name=security['name'],cache_hit=hit,quota_state='reserved' if payer else 'not_charged',
                quota_date=t.date() if payer else None,retain_until=t+timedelta(days=30))
            db.add(run);await db.flush();return run.id

    async def read_run(self,user_id,run_id):
        async with self.sessions() as db:
            row=(await db.execute(select(AnalysisRun,ResearchReport).join(ResearchReport).where(AnalysisRun.id==run_id,AnalysisRun.user_id==user_id,AnalysisRun.retain_until>now()))).first()
            if not row: raise ResearchError('NOT_FOUND','记录不存在或无权访问。',404,False)
            run,report=row
            try: validate_usage_link(report)
            except (ValueError, KeyError, TypeError, ArithmeticError):
                raise ResearchError('REPORT_INVALID','报告未通过数据校验，请稍后重试。',503,False) from None
            count=await db.scalar(select(func.count()).select_from(AnalysisRun).where(AnalysisRun.user_id==user_id,AnalysisRun.quota_date==now().date(),AnalysisRun.quota_state.in_(('reserved','settled'))))
            expired=aware(report.retain_until)<=now() or (report.status in ('completed','partial') and report.report_jsonb is None)
            output=None
            if not expired and report.report_jsonb is not None:
                try: output=public_report(report.report_jsonb,report.data_snapshot_jsonb)
                except (SchemaValidationError,ValueError,KeyError,TypeError):
                    raise ResearchError('REPORT_INVALID','报告未通过数据校验，请稍后重试。',503,False) from None
            return {'run_id':str(run.id),'report_id':str(report.id),'status':report.status,'cache_hit':run.cache_hit,
                    'ticker':run.ticker,'company_name':run.company_name,'created_at':run.created_at.isoformat(),
                    'quota_remaining':max(0,3-count),'quota_reset_at':(now()+timedelta(days=1)).replace(hour=0,minute=0,second=0,microsecond=0).isoformat(),
                    'module_status':report.source_status_jsonb or {},'error_code':report.error_code,
                    'expired':expired,'is_demo':report.model_version=='demo-v1',
                    'snapshot':None if expired else report.data_snapshot_jsonb,
                    'report':output}

    async def history(self,user_id,cursor=None,limit=20):
        async with self.sessions() as db:
            query=select(AnalysisRun.id).where(AnalysisRun.user_id==user_id,AnalysisRun.retain_until>now())
            if cursor:
                try:
                    timestamp,rid=cursor.rsplit('|',1); dt=datetime.fromisoformat(timestamp);uid=uuid.UUID(rid)
                except ValueError: raise ResearchError('INVALID_CURSOR','分页参数无效。',422,False)
                from sqlalchemy import or_,and_
                query=query.where(or_(AnalysisRun.created_at<dt,and_(AnalysisRun.created_at==dt,AnalysisRun.id<uid)))
            ids=list(await db.scalars(query.order_by(AnalysisRun.created_at.desc(),AnalysisRun.id.desc()).limit(limit+1)))
        items=[]
        for rid in ids[:limit]:
            row=await self.read_run(user_id,rid)
            items.append({k:v for k,v in row.items() if k not in {'snapshot','report','module_status'}})
        next_cursor=f'{items[-1]["created_at"]}|{items[-1]["run_id"]}' if len(ids)>limit else None
        return {'items':items,'next_cursor':next_cursor}

    async def claim(self):
        async with self.sessions() as db, db.begin():
            row=await db.scalar(select(ResearchReport).where(ResearchReport.status=='queued').order_by(ResearchReport.created_at).with_for_update(skip_locked=True).limit(1))
            if not row: return None
            t=now()
            if (row.started_at is None and t>aware(row.created_at)+timedelta(seconds=60)) or (row.started_at is not None and aware(row.deadline_at)<=t):
                row.status='failed';row.error_code='QUEUE_TIMEOUT';row.finished_at=t
                await self._settle(db,row.id,False);return None
            row.status='fetching';row.attempt+=1;row.lease_token=uuid.uuid4();row.lease_until=t+timedelta(seconds=45)
            if row.started_at is None:
                row.started_at=t;row.deadline_at=min(t+timedelta(seconds=120),aware(row.created_at)+timedelta(seconds=180))
            snapshot=dict(row.data_snapshot_jsonb)
            if 'analysis_as_of' not in snapshot:
                from app.us_research.demo import DEMO_AS_OF
                snapshot['analysis_as_of']=(DEMO_AS_OF if row.model_version=='demo-v1' else aware(row.started_at)).isoformat()
                row.data_snapshot_jsonb=snapshot
            await db.flush()
            return {'id':row.id,'token':row.lease_token,'deadline':aware(row.deadline_at),'security':snapshot['security'],
                    'analysis_as_of':snapshot['analysis_as_of'],'attempts':row.upstream_attempt_count,
                    'model_version':row.model_version,
                    'mode':snapshot.get('mode','demo' if row.model_version=='demo-v1' else 'live'),
                    'probe_failures':snapshot.get('probe_failures',{})}

    async def _current(self,db,rid,token,check_deadline=True):
        row=await db.scalar(select(ResearchReport).where(ResearchReport.id==rid).with_for_update())
        if not row or row.lease_token!=token or row.status not in ACTIVE or not row.lease_until or aware(row.lease_until)<=now() or (check_deadline and aware(row.deadline_at)<=now()):
            raise ResearchError('LEASE_LOST','任务执行租约已失效。')
        return row

    async def renew(self,rid,token):
        async with self.sessions() as db, db.begin():
            row=await self._current(db,rid,token);row.lease_until=now()+timedelta(seconds=45)

    async def stage(self,rid,token,stage):
        async with self.sessions() as db, db.begin():
            row=await self._current(db,rid,token);row.status=stage

    async def charge_http(self,rid,token):
        async with self.sessions() as db, db.begin():
            row=await self._current(db,rid,token)
            if row.upstream_attempt_count>=12: raise ResearchError('UPSTREAM_BUDGET_EXHAUSTED','数据获取预算已用尽。')
            row.upstream_attempt_count+=1

    async def snapshot(self,rid,token,snapshot,key):
        async with self.sessions() as db, db.begin():
            await lock(db,'us:evidence:'+key)
            row=await self._current(db,rid,token)
            if snapshot['analysis_as_of']!=row.data_snapshot_jsonb.get('analysis_as_of'):
                raise ResearchError('CUTOFF_CHANGED','任务分析截止时间不可变更。',503,False)
            if bool(snapshot['is_demo'])!=(row.data_snapshot_jsonb.get('mode','demo' if row.model_version=='demo-v1' else 'live')=='demo'):
                raise ResearchError('MODE_CHANGED','任务运行模式不可变更。',503,False)
            other=await db.scalar(select(ResearchReport).where(ResearchReport.id!=rid,ResearchReport.cache_key==key,
                ResearchReport.retain_until>now(),(ResearchReport.status.in_(ACTIVE))|((ResearchReport.status.in_(('completed','partial')))&(ResearchReport.expires_at>now()))).limit(1))
            if other:
                await db.execute(update(AnalysisRun).where(AnalysisRun.report_id==rid,AnalysisRun.quota_state=='reserved').values(quota_state='released'))
                await db.execute(update(AnalysisRun).where(AnalysisRun.report_id==rid).values(report_id=other.id,cache_hit=other.status in ('completed','partial')))
                row.status='failed';row.finished_at=now();row.error_code='TASK_MERGED'
                return other.id
            snapshot={**snapshot,'mode':row.data_snapshot_jsonb.get('mode','demo' if row.model_version=='demo-v1' else 'live'),
                      'probe_failures':row.data_snapshot_jsonb.get('probe_failures',{})}
            row.cache_key=key;row.data_snapshot_jsonb=snapshot;row.source_status_jsonb=snapshot['source_status'];return None

    async def record_context(self,rid,token,metadata):
        async with self.sessions() as db,db.begin():
            row=await self._current(db,rid,token)
            snapshot=dict(row.data_snapshot_jsonb)
            snapshot['context_budget']=[*snapshot.get('context_budget',[]),metadata]
            row.data_snapshot_jsonb=snapshot

    async def _settle(self,db,rid,success):
        await db.execute(update(AnalysisRun).where(AnalysisRun.report_id==rid,AnalysisRun.quota_state=='reserved').values(quota_state='settled' if success else 'released'))

    async def finish(self,rid,token,report=None,error=None):
        async with self.sessions() as db, db.begin():
            row=await self._current(db,rid,token,check_deadline=report is not None)
            if report is not None:
                validate_report(report,row.data_snapshot_jsonb)
                if report['report_id']!=str(row.id): raise ValueError('Report identity mismatch')
            calls=[dict(c,repair_hold_micro_usd=0) for c in row.token_usage_jsonb.get('calls',[])]
            row.token_usage_jsonb={'calls':calls}
            if report and row.model_version!='demo-v1':
                from types import SimpleNamespace
                validate_usage_link(SimpleNamespace(model_version=row.model_version,status=report['status'],token_usage_jsonb=row.token_usage_jsonb))
            row.status=report['status'] if report else 'failed';row.finished_at=now();row.error_code=error
            if report:
                row.report_jsonb=report
                row.expires_at=min(now()+timedelta(seconds=300),aware(row.retain_until),datetime.fromisoformat(row.data_snapshot_jsonb['cache_valid_until']))
            await self._settle(db,rid,report is not None)

    async def reserve_model(self,rid,token,input_tokens=10000,output_tokens=3000,*,reserve_repair=False):
        ratein=settings.research_input_usd_per_million;rateout=settings.research_output_usd_per_million
        import math
        if (ratein is None or rateout is None or not all(math.isfinite(r) and r>=0 for r in (ratein,rateout))):
            raise ResearchError('MODEL_RATE_REQUIRED','模型费率尚未配置。',503,False)
        if (type(input_tokens) is not int or type(output_tokens) is not int
                or not 0<input_tokens<=10000 or not 0<output_tokens<=3000):
            raise ResearchError('MODEL_TOKEN_BUDGET_INVALID','模型令牌预算无效。',503,False)
        # One USD/million tokens equals one micro-USD/token. Freeze the rates
        # with the call so restarts/configuration edits cannot reprice its usage.
        bound_rate=settings.research_input_reserve_usd_per_million
        bound_rate=ratein if bound_rate is None else bound_rate
        if not math.isfinite(bound_rate) or bound_rate<ratein:
            raise ResearchError('MODEL_RATE_REQUIRED','费用预留费率无效。',503,False)
        cached_rate=settings.research_cached_input_usd_per_million
        if cached_rate is not None and (not math.isfinite(cached_rate) or not 0<=cached_rate<=ratein):
            raise ResearchError('MODEL_RATE_REQUIRED','缓存费率无效。',503,False)
        rates=(Decimal(str(bound_rate)),Decimal(str(rateout)))
        estimate=int((input_tokens*rates[0]+output_tokens*rates[1]).to_integral_value(rounding=ROUND_CEILING))
        t=now();day=t.date().isoformat()
        async with self.sessions() as db, db.begin():
            await lock(db,'us:daily-model-budget')
            t=now();day=t.date().isoformat()
            row=await self._current(db,rid,token)
            if row.model_version!='demo-v1':
                if effective_mode()!='live':
                    raise ResearchError('LIVE_MODE_UNAVAILABLE','真实模式配置已不可用，请重新创建分析。',503,False)
                if row.model_version!=settings.research_llm_model:
                    raise ResearchError('LIVE_MODEL_CHANGED','模型配置已变更，请重新创建分析。',503,False)
            journals=(await db.scalars(select(ResearchReport.token_usage_jsonb))).all()
            all_calls=[c for j in journals for c in j.get('calls',[])]
            calls=[c for c in all_calls if c['day']==day]
            prior=[dict(c) for c in row.token_usage_jsonb.get('calls',[])]
            if any(c['state']=='reserved' for c in prior):
                raise ResearchError('CALL_OUTCOME_UNKNOWN','模型调用结果待核对。',503,False)
            held=sum(c.get('repair_hold_micro_usd',0) for c in prior)
            repair_hold=int((10000*rates[0]+3000*rates[1]).to_integral_value(rounding=ROUND_CEILING)) if reserve_repair and not prior else 0
            monthly=month_committed(all_calls,t)-held+estimate+repair_hold
            if monthly>MONTHLY_LIMIT_MICRO_USD:
                raise ResearchError('DAILY_BUDGET_REACHED','项目月度模型预算已用完。')
            if len(row.token_usage_jsonb.get('calls',[]))>=2: raise ResearchError('MODEL_ATTEMPTS_EXHAUSTED','模型调用次数已用完。')
            if len(calls)>=30 or sum((c['reserved_micro_usd'] if c['state']=='reserved' else c['actual_micro_usd'])+c.get('repair_hold_micro_usd',0) for c in calls)-sum(c.get('repair_hold_micro_usd',0) for c in prior if c['day']==day)+estimate+repair_hold>2000000:
                raise ResearchError('DAILY_BUDGET_REACHED','今日分析预算已用完。')
            for c in prior: c['repair_hold_micro_usd']=0
            call={'id':str(uuid.uuid4()),'day':day,'billing_month':month_key(t),'billing_timezone':'UTC','repair_hold_micro_usd':repair_hold,'state':'reserved','reserved_micro_usd':estimate,
                  'model':settings.research_llm_model,'input_usd_per_million':str(ratein),
                  'cached_input_usd_per_million':str(settings.research_cached_input_usd_per_million) if settings.research_cached_input_usd_per_million is not None else None,
                  'input_reserve_usd_per_million':str(bound_rate),
                  'output_usd_per_million':str(rateout),'input_token_limit':input_tokens,
                  'output_token_limit':output_tokens,'reserved_at':t.isoformat()}
            row.token_usage_jsonb={'calls':[*prior,call]}
            return call['id']

    async def settle_model(self,rid,token,call_id,input_tokens,output_tokens,receipt=None):
        async with self.sessions() as db, db.begin():
            row=await self._current(db,rid,token)
            calls=[dict(c) for c in row.token_usage_jsonb['calls']]
            c=next((c for c in calls if c['id']==call_id),None)
            if c is None:
                raise ResearchError('MODEL_CALL_NOT_FOUND','模型费用记录不存在。',503,False)
            if (type(input_tokens) is not int or type(output_tokens) is not int
                    or not 0<=input_tokens<=c.get('input_token_limit',10000)
                    or not 0<=output_tokens<=c.get('output_token_limit',3000)):
                raise ResearchError('MODEL_USAGE_INVALID','模型用量超出已预留边界，需核对账单。',503,False)
            if c['state']=='settled':
                if (c['input_tokens'],c['output_tokens'])!=(input_tokens,output_tokens) or (receipt and c.get('provider_usage')!=(receipt or {}).get('provider_usage')):
                    raise ResearchError('MODEL_SETTLEMENT_CONFLICT','模型用量结算冲突。',503,False)
                return
            # Legacy unknown calls remain conservatively reserved. Never guess
            # which rates were in effect before rate snapshots existed.
            if 'input_usd_per_million' not in c or 'output_usd_per_million' not in c:
                raise ResearchError('MODEL_RATE_SNAPSHOT_REQUIRED','历史模型调用缺少费率快照，需人工核账。',503,False)
            try:
                actual=actual_cost(c,input_tokens,output_tokens,(receipt or {}).get('provider_usage'))
            except (ValueError,KeyError,TypeError):
                raise ResearchError('MODEL_USAGE_INVALID','模型用量或费率需核对账单。',503,False) from None
            if actual>c['reserved_micro_usd']:
                raise ResearchError('MODEL_USAGE_INVALID','实际费用超过预留，需核对账单。',503,False)
            c.update(state='settled',input_tokens=input_tokens,output_tokens=output_tokens,
                     actual_micro_usd=actual,settled_at=now().isoformat())
            if receipt:
                usage=receipt.get('provider_usage')
                if isinstance(usage,dict):
                    import json
                    if len(json.dumps(usage))>8192: raise ValueError('Oversize provider usage')
                    c['provider_usage']=usage
                import re
                for key in ('provider_request_id','response_model'):
                    value=receipt.get(key)
                    if isinstance(value,str) and re.fullmatch(r'[A-Za-z0-9_.:-]{1,160}',value):
                        c[key]=value
            row.token_usage_jsonb={'calls':calls}

    async def recover(self):
        async with self.sessions() as db, db.begin():
            rows=(await db.scalars(select(ResearchReport).where(ResearchReport.status.in_(ACTIVE)).with_for_update(skip_locked=True))).all()
            for row in rows:
                t=now(); queued=row.status=='queued'
                expired=((aware(row.deadline_at)<=t) if row.started_at is not None else
                         (t>aware(row.created_at)+timedelta(seconds=60))) if queued else aware(row.lease_until)<=t
                if not expired: continue
                # Unknown external model calls are never repeated after a takeover.
                uncertain=any(c['state']=='reserved' for c in row.token_usage_jsonb.get('calls',[]))
                if not queued and row.attempt<2 and aware(row.deadline_at)>t+timedelta(seconds=10) and not uncertain:
                    row.status='queued';row.lease_token=None;row.lease_until=None
                    # A resumed task retains its original execution deadline.
                else:
                    row.token_usage_jsonb={'calls':[dict(c,repair_hold_micro_usd=0) for c in row.token_usage_jsonb.get('calls',[])]}
                    row.status='failed';row.finished_at=t;row.error_code='CALL_OUTCOME_UNKNOWN' if uncertain else 'TASK_TIMEOUT'
                    await self._settle(db,row.id,False)

    async def cleanup(self,limit=100):
        """Erase licensed content on time; retain only history and cost metadata.

        Cost journals survive content expiry and are never deleted while they
        can contribute to today's persistent model budget. Batches bound locks.
        """
        t=now()
        async with self.sessions() as db, db.begin():
            await lock(db,'us:daily-model-budget')
            rows=(await db.scalars(select(ResearchReport).where(
                ResearchReport.status.in_(DONE),ResearchReport.retain_until<=t,
                or_(ResearchReport.data_snapshot_jsonb.is_not(None),ResearchReport.report_jsonb.is_not(None),
                    ResearchReport.source_status_jsonb.is_not(None)))
                .order_by(ResearchReport.retain_until).limit(limit).with_for_update(skip_locked=True))).all()
            scrubbed=[row.id for row in rows]
            for row in rows:
                row.data_snapshot_jsonb=null();row.report_jsonb=null();row.source_status_jsonb=null()
                row.cache_key=None;row.expires_at=None
            # A current-day quota entry cannot disappear, even with a bad clock
            # or a shortened history retention value.
            expired_runs=select(AnalysisRun.id).where(AnalysisRun.retain_until<=t,
                or_(AnalysisRun.quota_date.is_(None),AnalysisRun.quota_date<t.date())).limit(limit)
            await db.execute(delete(AnalysisRun).where(AnalysisRun.id.in_(expired_runs)))
            orphaned=select(ResearchReport.id).where(ResearchReport.status.in_(DONE),
                ResearchReport.retain_until<=t,ResearchReport.created_at<t-timedelta(days=2),
                ~select(AnalysisRun.id).where(AnalysisRun.report_id==ResearchReport.id).exists(),
                ResearchReport.token_usage_jsonb=={'calls':[]}).limit(limit)
            await db.execute(delete(ResearchReport).where(ResearchReport.id.in_(orphaned)))
            return scrubbed
