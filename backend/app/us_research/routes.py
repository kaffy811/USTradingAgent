"""Minimal integration routes for the Step 2 demo acceptance path."""
import hashlib
import hmac
import json
import re
import time
import uuid
from datetime import datetime,timezone
from fastapi import APIRouter,Depends,Header,Query,Request,Response
from fastapi.responses import JSONResponse,StreamingResponse
from pydantic import BaseModel,ConfigDict
import httpx
from app.core.config import settings
from app.dependencies import get_current_user
from app.us_research.cache import RedisCache,request_limit
from app.us_research.contracts import DISCLAIMER_VERSION,ResearchError,STAGES
from app.us_research.demo import DemoTools
from app.us_research.repository import Repository,DONE
from app.us_research.tools import HttpBudget,LiveTools,normalize_ticker
from app.services.auth_rate_limit import client_ip
from app.us_research.runtime_mode import effective_mode

router=APIRouter();repo=Repository()
class CreateRun(BaseModel):
    model_config=ConfigDict(extra='forbid')
    ticker:str
    disclaimer_version:str

@router.get('/api/config')
async def config():
    mode=effective_mode()
    return {'mode':mode,'disclaimer_version':DISCLAIMER_VERSION,'real_data_enabled':mode=='live',
            'google_client_id':(settings.google_client_id or '').strip() or None,
            'max_registered_users':settings.max_registered_users}

@router.post('/api/analysis/runs')
async def create_run(body:CreateRun,request:Request,user=Depends(get_current_user),idempotency_key:uuid.UUID=Header()):
    if body.disclaimer_version!=DISCLAIMER_VERSION: raise ResearchError('DISCLAIMER_REQUIRED','请阅读并确认最新声明。',409,False)
    ip=hmac.new(settings.secret_key.encode(),client_ip(request).encode(),hashlib.sha256).hexdigest()
    await request_limit(user.id,ip)
    ticker=normalize_ticker(body.ticker)
    fingerprint=hashlib.sha256(f'{ticker}:{body.disclaimer_version}'.encode()).hexdigest()
    run_id=await repo.replay(user.id,idempotency_key,fingerprint)
    if not run_id:
        mode=effective_mode()
        ticker=await repo.aliases(ticker)
        async with httpx.AsyncClient() as client:
            from app.us_research.worker import sec_limit
            http=HttpBudget(client,sec_limiter=sec_limit)
            tools=DemoTools() if mode=='demo' else LiveTools(http,RedisCache())
            security=await repo.security(await tools.resolve_security(ticker),mode=mode)
            candidate=await repo.cache_candidate(security,mode=mode)
            proof=await tools.refresh_evidence(security,datetime.now(timezone.utc)) if candidate else None
            run_id=await repo.create(user.id,idempotency_key,fingerprint,security,http.attempts,
                mode=mode,cache_proof=proof,cache_report_id=candidate)
    data=await repo.read_run(user.id,run_id)
    return JSONResponse({k:v for k,v in data.items() if k not in {'snapshot','report'}},status_code=200 if data['status'] in DONE else 202)

@router.get('/api/analysis/runs/{run_id}')
async def get_run(run_id:uuid.UUID,user=Depends(get_current_user)):
    return await repo.read_run(user.id,run_id)

@router.get('/api/reports/{report_id}')
async def get_report(report_id:uuid.UUID,user=Depends(get_current_user)):
    from sqlalchemy import select
    from app.models.research import AnalysisRun
    async with repo.sessions() as db:
        rid=await db.scalar(select(AnalysisRun.id).where(AnalysisRun.report_id==report_id,AnalysisRun.user_id==user.id,AnalysisRun.retain_until>datetime.now(timezone.utc)).limit(1))
    if not rid: raise ResearchError('NOT_FOUND','记录不存在或无权访问。',404,False)
    data=await repo.read_run(user.id,rid)
    if data['expired']: raise ResearchError('REPORT_EXPIRED','记录已过期。',410,False)
    if not data['report']: raise ResearchError('REPORT_NOT_READY','报告尚未完成。',409,True)
    return data['report']

@router.get('/api/history')
async def history(cursor:str|None=None,limit:int=Query(20,ge=1,le=50),user=Depends(get_current_user)):
    return await repo.history(user.id,cursor,limit)

@router.get('/api/analysis/runs/{run_id}/events')
async def events(run_id:uuid.UUID,request:Request,after_event_id:str='0-0',user=Depends(get_current_user)):
    if not re.fullmatch(r'\d+-\d+',after_event_id): raise ResearchError('INVALID_EVENT_ID','事件游标无效。',422,False)
    current=await repo.read_run(user.id,run_id)
    async def stream():
        from app.core.database import get_redis
        last=after_event_id;rid=current['report_id'];heartbeat=time.monotonic()
        # Snapshot always permits recovery even when the Redis stream has expired.
        yield 'event: snapshot\ndata: '+json.dumps({k:v for k,v in current.items() if k not in {'snapshot','report'}},ensure_ascii=False)+'\n\n'
        while not await request.is_disconnected():
            state=await repo.read_run(user.id,run_id)
            if state['report_id']!=rid: rid=state['report_id'];last='0-0'
            redis=get_redis()
            try: messages=await redis.xread({f'us:events:{rid}':last},count=30,block=1000) if redis else []
            except Exception: messages=[]
            for _,entries in messages:
                for eid,entry in entries:
                    last=eid
                    yield f'id: {eid}\nevent: {entry["event"]}\ndata: {entry["data"]}\n\n'
            if state['status'] in DONE:
                event='failed' if state['status']=='failed' else 'expired' if state['expired'] else 'report_ready'
                yield f'event: {event}\ndata: '+json.dumps({'report_id':rid,'status':state['status']})+'\n\n';return
            if time.monotonic()-heartbeat>=15:
                yield ': heartbeat\n\n';heartbeat=time.monotonic()
            if not messages:
                import asyncio
                await asyncio.sleep(.5)
    return StreamingResponse(stream(),media_type='text/event-stream',headers={'Cache-Control':'no-store','X-Accel-Buffering':'no'})
